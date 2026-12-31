"""Native Ubuntu-style #5 Sound Settings Panel for GEM OS (GTK 3 + PipeWire wpctl).

Matches modern Ubuntu / libadwaita Sound Settings layout and behavior:
  - Centered `Sound` header
  - `Output` boxed-list group: Output Device selector (`wpctl set-default`),
    Output Volume slider + mute button + live percentage (with 100% mark and
    optional 150% ceiling when Over-Amplification is active), and Test Speakers
  - `Input` boxed-list group: Input Device selector (`wpctl set-default`) and
    Input Volume slider + mic mute button + live percentage
  - `Sounds` boxed-list group: `Volume Levels >` slide-in sub-page for per-app
    PipeWire playback streams, `Over-Amplification` switch, and `Alert Sound`
    switch (`org.gnome.desktop.sound`)

All `wpctl` and `gsettings` operations run asynchronously on daemon threads and
remain strictly guarded under PYTEST_CURRENT_TEST / GEM_NO_EXTERNAL_LAUNCH=1.
Zero U+2014 em dashes.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import os
import re
import shutil
import subprocess
import threading
from typing import Any, Callable

from .gem_settings_adw import (
    make_action_row,
    make_boxed_group,
    make_clamp_bin,
    make_icon_button,
    make_page_header,
    make_section_header,
    make_switch_row,
    make_symbolic_icon,
    populate_boxed_group,
)


def _in_test_runner() -> bool:
    return bool(os.environ.get("PYTEST_CURRENT_TEST") or os.environ.get("GEM_NO_EXTERNAL_LAUNCH") == "1")


def _run_cmd(argv: list[str], *, timeout: float = 3.0) -> tuple[int, str, str]:
    if _in_test_runner():
        return (0, "", "")
    exe = shutil.which(argv[0]) if argv else None
    if not exe:
        return (127, "", f"{argv[0]} not found")
    try:
        proc = subprocess.run(
            [exe, *argv[1:]],
            capture_output=True,
            text=True,
            errors="replace",
            timeout=timeout,
            check=False,
        )
        return (int(proc.returncode), (proc.stdout or "").strip(), (proc.stderr or "").strip())
    except subprocess.TimeoutExpired:
        return (124, "", "Command timed out")
    except Exception as exc:
        return (1, "", str(exc))


# ---------------------------------------------------------------------------
# Pure-Python PipeWire (`wpctl`) parsers & helpers (100% unit-testable)
# ---------------------------------------------------------------------------

_NODE_LINE_RE = re.compile(
    r"^[\s│├└─]*(\*)?\s*(\d+)\.\s+(.+?)(?:\s+\[vol:\s*([0-9.]+)(\s+MUTED)?\])?\s*$"
)
_VOL_OUT_RE = re.compile(r"Volume:\s*([0-9.]+)(\s+\[MUTED\])?", re.IGNORECASE)


@dataclass
class AudioEndpoint:
    node_id: int
    name: str
    short_name: str
    volume: float = 1.0
    muted: bool = False
    is_default: bool = False


@dataclass
class AudioStream:
    node_id: int
    app_name: str
    volume: float = 1.0
    muted: bool = False
    is_playback: bool = True


@dataclass
class SoundSnapshot:
    sinks: list[AudioEndpoint] = field(default_factory=list)
    sources: list[AudioEndpoint] = field(default_factory=list)
    streams: list[AudioStream] = field(default_factory=list)
    output_volume: float = 0.65
    output_muted: bool = False
    input_volume: float = 0.70
    input_muted: bool = False
    over_amplification: bool = False
    event_sounds: bool = True
    wpctl_available: bool = True


def volume_icon_name(volume: float, muted: bool) -> str:
    if muted or volume <= 0.005:
        return "audio-volume-muted-symbolic"
    if volume >= 0.66:
        return "audio-volume-high-symbolic"
    if volume >= 0.33:
        return "audio-volume-medium-symbolic"
    return "audio-volume-low-symbolic"


def mic_icon_name(volume: float, muted: bool) -> str:
    if muted or volume <= 0.005:
        return "microphone-sensitivity-muted-symbolic"
    return "audio-input-microphone-symbolic"


def shorten_device_labels(names: list[str]) -> list[str]:
    """Trim redundant shared chipset prefixes (e.g. '500 Series Chipset ... (HD Audio) ') cleanly."""
    if not names:
        return []
    cleaned = [str(n or "").strip() for n in names]
    # Remove noisy ALSA hardware wrapper when a clean port suffix follows '(HD Audio) '
    out: list[str] = []
    for n in cleaned:
        m = re.search(r"\(HD Audio\)\s+(.+)$", n)
        if m and len(m.group(1).strip()) >= 4:
            out.append(m.group(1).strip())
            continue
        m2 = re.search(r"Built-in Audio\s+(.+)$", n)
        if m2 and len(m2.group(1).strip()) >= 4:
            out.append(m2.group(1).strip())
            continue
        out.append(n)
    return out


def parse_wpctl_volume(raw: str) -> tuple[float, bool]:
    """Parse `wpctl get-volume <target>` (`Volume: 0.66 [MUTED]`)."""
    m = _VOL_OUT_RE.search(str(raw or ""))
    if not m:
        return (1.0, False)
    try:
        vol = max(0.0, min(1.5, float(m.group(1))))
    except ValueError:
        vol = 1.0
    muted = bool(m.group(2))
    return (vol, muted)


def parse_wpctl_status(raw: str) -> tuple[list[AudioEndpoint], list[AudioEndpoint], list[AudioStream]]:
    """Parse the Audio section of `wpctl status` into Sinks, Sources, and Playback Streams."""
    sinks_raw: list[tuple[int, str, float, bool, bool]] = []
    sources_raw: list[tuple[int, str, float, bool, bool]] = []
    streams: list[AudioStream] = []

    section = ""
    sub = ""
    cur_stream_id: int | None = None
    cur_stream_name: str = ""
    cur_stream_is_playback = False

    def _flush_stream() -> None:
        nonlocal cur_stream_id, cur_stream_name, cur_stream_is_playback
        if cur_stream_id is not None and cur_stream_name and cur_stream_is_playback:
            streams.append(AudioStream(node_id=cur_stream_id, app_name=cur_stream_name, is_playback=True))
        cur_stream_id = None
        cur_stream_name = ""
        cur_stream_is_playback = False

    for line in str(raw or "").splitlines():
        stripped = line.strip()
        if not line.startswith(" ") and stripped in ("Audio", "Video", "Settings"):
            _flush_stream()
            section = stripped
            sub = ""
            continue
        if section != "Audio":
            continue

        if "├─ Sinks:" in line or "└─ Sinks:" in line:
            _flush_stream()
            sub = "sinks"
            continue
        if "├─ Sources:" in line or "└─ Sources:" in line:
            _flush_stream()
            sub = "sources"
            continue
        if "├─ Streams:" in line or "└─ Streams:" in line:
            _flush_stream()
            sub = "streams"
            continue
        if any(tok in line for tok in ("├─ Devices:", "└─ Devices:", "├─ Filters:", "└─ Filters:")):
            _flush_stream()
            sub = ""
            continue

        if sub in ("sinks", "sources"):
            m = _NODE_LINE_RE.match(line)
            if not m:
                continue
            is_def = bool(m.group(1))
            nid = int(m.group(2))
            name = m.group(3).strip()
            vol = float(m.group(4)) if m.group(4) else 1.0
            muted = bool(m.group(5))
            rec = (nid, name, vol, muted, is_def)
            if sub == "sinks":
                sinks_raw.append(rec)
            else:
                sources_raw.append(rec)
        elif sub == "streams":
            # Stream header line sits at ~7-10 leading spaces (e.g. `       107. Brave`)
            # Child port lines sit deeper (~12+ spaces) with `>` (playback) or `<` (capture)
            if ">" in line and cur_stream_id is not None:
                cur_stream_is_playback = True
                continue
            if "<" in line:
                continue
            m = _NODE_LINE_RE.match(line)
            if m:
                leading = len(line) - len(line.lstrip(" "))
                if leading <= 10:
                    _flush_stream()
                    cur_stream_id = int(m.group(2))
                    cur_stream_name = m.group(3).strip()
                    cur_stream_is_playback = False

    _flush_stream()

    sink_shorts = shorten_device_labels([r[1] for r in sinks_raw])
    sinks = [
        AudioEndpoint(node_id=r[0], name=r[1], short_name=sh, volume=r[2], muted=r[3], is_default=r[4])
        for r, sh in zip(sinks_raw, sink_shorts)
    ]
    src_shorts = shorten_device_labels([r[1] for r in sources_raw])
    sources = [
        AudioEndpoint(node_id=r[0], name=r[1], short_name=sh, volume=r[2], muted=r[3], is_default=r[4])
        for r, sh in zip(sources_raw, src_shorts)
    ]
    return sinks, sources, streams


# ---------------------------------------------------------------------------
# Live PipeWire (`wpctl`) + gsettings probes & controls (test-guarded)
# ---------------------------------------------------------------------------


def _gsettings_get(schema: str, key: str) -> str:
    rc, out, _ = _run_cmd(["gsettings", "get", schema, key], timeout=1.5)
    return out if rc == 0 else ""


def _gsettings_set(schema: str, key: str, value: str) -> tuple[bool, str]:
    if _in_test_runner():
        return (True, "Updated (test guarded).")
    rc, out, err = _run_cmd(["gsettings", "set", schema, key, value], timeout=2.0)
    return (rc == 0, err or out or "Updated.")


def probe_sound_snapshot() -> SoundSnapshot:
    """Gather live PipeWire sinks, sources, playback streams, and GNOME sound prefs."""
    if _in_test_runner():
        return SoundSnapshot(
            sinks=[AudioEndpoint(node_id=68, name="Built-in Speaker", short_name="Speaker", volume=0.66, muted=False, is_default=True)],
            sources=[AudioEndpoint(node_id=70, name="Digital Microphone", short_name="Digital Microphone", volume=0.70, muted=False, is_default=True)],
            streams=[],
            output_volume=0.66,
            output_muted=False,
            input_volume=0.70,
            input_muted=False,
            over_amplification=False,
            event_sounds=True,
            wpctl_available=True,
        )

    wp_ok = bool(shutil.which("wpctl"))
    sinks: list[AudioEndpoint] = []
    sources: list[AudioEndpoint] = []
    streams: list[AudioStream] = []
    out_vol, out_muted = 0.65, False
    in_vol, in_muted = 0.70, False

    if wp_ok:
        _, st_out, _ = _run_cmd(["wpctl", "status"], timeout=2.5)
        sinks, sources, streams = parse_wpctl_status(st_out)

        _, ov_out, _ = _run_cmd(["wpctl", "get-volume", "@DEFAULT_AUDIO_SINK@"], timeout=1.5)
        if ov_out:
            out_vol, out_muted = parse_wpctl_volume(ov_out)
        elif sinks:
            d = next((s for s in sinks if s.is_default), sinks[0])
            out_vol, out_muted = d.volume, d.muted

        _, iv_out, _ = _run_cmd(["wpctl", "get-volume", "@DEFAULT_AUDIO_SOURCE@"], timeout=1.5)
        if iv_out:
            in_vol, in_muted = parse_wpctl_volume(iv_out)
        elif sources:
            d = next((s for s in sources if s.is_default), sources[0])
            in_vol, in_muted = d.volume, d.muted

        for st in streams[:12]:
            _, sv_out, _ = _run_cmd(["wpctl", "get-volume", str(st.node_id)], timeout=1.2)
            if sv_out:
                st.volume, st.muted = parse_wpctl_volume(sv_out)

    over_amp = _gsettings_get("org.gnome.desktop.sound", "allow-volume-above-100-percent").strip().lower() == "true"
    ev_sounds = _gsettings_get("org.gnome.desktop.sound", "event-sounds").strip().lower() != "false"

    return SoundSnapshot(
        sinks=sinks,
        sources=sources,
        streams=streams,
        output_volume=out_vol,
        output_muted=out_muted,
        input_volume=in_vol,
        input_muted=in_muted,
        over_amplification=over_amp,
        event_sounds=ev_sounds,
        wpctl_available=wp_ok,
    )


def set_default_audio_node(node_id: int) -> tuple[bool, str]:
    rc, out, err = _run_cmd(["wpctl", "set-default", str(int(node_id))], timeout=2.5)
    return (rc == 0, err or out or "Default device updated.")


def set_audio_volume(target: str, fraction: float, *, max_limit: float = 1.5) -> tuple[bool, str]:
    val = max(0.0, min(float(max_limit), float(fraction)))
    rc, out, err = _run_cmd(["wpctl", "set-volume", str(target), f"{val:.2f}"], timeout=2.0)
    return (rc == 0, err or out or "Volume updated.")


def set_audio_mute(target: str, muted: bool) -> tuple[bool, str]:
    rc, out, err = _run_cmd(["wpctl", "set-mute", str(target), "1" if muted else "0"], timeout=2.0)
    return (rc == 0, err or out or "Mute updated.")


def play_speaker_test(channel: str) -> tuple[bool, str]:
    """Play a brief non-blocking test sound on left or right speaker (test-guarded)."""
    if _in_test_runner():
        return (True, f"Test {channel} (test guarded).")
    ch_id = "front-left" if channel == "left" else "front-right"
    wav_candidates = (
        f"/usr/share/sounds/freedesktop/stereo/audio-channel-{ch_id}.oga",
        "/usr/share/sounds/freedesktop/stereo/bell.oga",
    )
    if shutil.which("canberra-gtk-play"):
        rc, out, err = _run_cmd(["canberra-gtk-play", "-i", f"audio-channel-{ch_id}"], timeout=4.0)
        if rc == 0:
            return (True, f"Played {channel} channel test.")
    if shutil.which("pw-play"):
        for p in wav_candidates:
            if os.path.isfile(p):
                rc, out, err = _run_cmd(["pw-play", p], timeout=4.0)
                if rc == 0:
                    return (True, f"Played {channel} test tone.")
    return (False, "Audio test utility not found on host.")


# ---------------------------------------------------------------------------
# Native GTK 3 Ubuntu-Style Sound Panel
# ---------------------------------------------------------------------------


class UbuntuSoundSettingsPanel:
    """Full native Ubuntu-style #5 Sound Settings panel with Volume Levels sub-page."""

    def __init__(self, *, pin_button: Any | None = None) -> None:
        import gi

        gi.require_version("Gtk", "3.0")
        from gi.repository import GLib, Gtk

        self._Gtk = Gtk
        self._GLib = GLib
        self._destroyed = False
        self._suppress = False
        self._busy_probe = False
        self._snapshot = SoundSnapshot()

        self.widget = Gtk.Stack()
        self.widget.set_transition_type(Gtk.StackTransitionType.SLIDE_LEFT_RIGHT)
        self.widget.set_transition_duration(140)
        self.widget.set_hhomogeneous(False)
        self.widget.set_vhomogeneous(False)
        self.widget.connect("destroy", self._on_destroy)

        # ---- Main Page ("main") ----
        main_outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self._hdr, _, _ = make_page_header("Sound", "", pin_button=pin_button)
        main_outer.pack_start(self._hdr, False, False, 0)

        sw = Gtk.ScrolledWindow()
        sw.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        content.set_margin_top(6)
        content.set_margin_bottom(28)

        # Inline status banner
        self._banner = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self._banner.set_margin_bottom(10)
        self._banner.get_style_context().add_class("gem-adw-status-banner")
        self._banner_lbl = Gtk.Label(label="", xalign=0)
        self._banner_lbl.set_line_wrap(True)
        self._banner_dismiss = make_icon_button("window-close-symbolic", tooltip="Dismiss", on_click=self._clear_banner, size=13)
        self._banner.pack_start(self._banner_lbl, True, True, 0)
        self._banner.pack_end(self._banner_dismiss, False, False, 0)
        self._banner.set_no_show_all(True)
        self._banner.hide()
        content.pack_start(self._banner, False, False, 0)

        # Section 1: Output
        out_hdr = make_section_header("Output")
        out_hdr.set_margin_top(2)
        content.pack_start(out_hdr, False, False, 0)

        self._out_combo = Gtk.ComboBoxText()
        self._out_combo.connect("changed", self._on_output_device_changed)

        self._out_mute_btn = make_icon_button(
            "audio-volume-high-symbolic",
            tooltip="Mute / Unmute Output",
            on_click=self._on_output_mute_clicked,
            size=16,
            accessible_name="gem-sound:output-mute",
        )
        self._out_scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0.0, 100.0, 1.0)
        self._out_scale.set_draw_value(False)
        self._out_scale.set_hexpand(True)
        self._out_scale.connect("value-changed", self._on_output_volume_changed)
        self._out_pct_lbl = Gtk.Label(label="65%", xalign=1)
        self._out_pct_lbl.set_size_request(46, -1)
        self._out_pct_lbl.get_style_context().add_class("gem-adw-row-val")

        out_vol_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        out_vol_row.get_style_context().add_class("gem-adw-row")
        out_vol_row.pack_start(self._out_mute_btn, False, False, 0)
        out_vol_row.pack_start(self._out_scale, True, True, 0)
        out_vol_row.pack_end(self._out_pct_lbl, False, False, 0)

        test_btn = Gtk.Button(label="Test")
        test_btn.set_can_focus(False)
        test_btn.get_style_context().add_class("gem-adw-pill-btn")
        test_btn.connect("clicked", lambda *_: self._open_test_speakers_dialog())

        self._output_group = make_boxed_group(
            (
                make_action_row("Output Device", suffix=self._out_combo),
                out_vol_row,
                make_action_row("Test Speakers", "Verify left and right stereo output", suffix=test_btn),
            )
        )
        content.pack_start(self._output_group, False, False, 0)

        # Section 2: Input
        in_hdr = make_section_header("Input")
        content.pack_start(in_hdr, False, False, 0)

        self._in_combo = Gtk.ComboBoxText()
        self._in_combo.connect("changed", self._on_input_device_changed)

        self._in_mute_btn = make_icon_button(
            "audio-input-microphone-symbolic",
            tooltip="Mute / Unmute Microphone",
            on_click=self._on_input_mute_clicked,
            size=16,
            accessible_name="gem-sound:input-mute",
        )
        self._in_scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0.0, 100.0, 1.0)
        self._in_scale.set_draw_value(False)
        self._in_scale.set_hexpand(True)
        self._in_scale.connect("value-changed", self._on_input_volume_changed)
        self._in_pct_lbl = Gtk.Label(label="70%", xalign=1)
        self._in_pct_lbl.set_size_request(46, -1)
        self._in_pct_lbl.get_style_context().add_class("gem-adw-row-val")

        in_vol_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        in_vol_row.get_style_context().add_class("gem-adw-row")
        in_vol_row.pack_start(self._in_mute_btn, False, False, 0)
        in_vol_row.pack_start(self._in_scale, True, True, 0)
        in_vol_row.pack_end(self._in_pct_lbl, False, False, 0)

        self._input_group = make_boxed_group(
            (
                make_action_row("Input Device", suffix=self._in_combo),
                in_vol_row,
            )
        )
        content.pack_start(self._input_group, False, False, 0)

        # Section 3: Sounds (Volume Levels, Over-Amplification, Alert Sound)
        snd_hdr = make_section_header("Sounds")
        content.pack_start(snd_hdr, False, False, 0)

        self._streams_val_lbl = Gtk.Label(label="0 active", xalign=1)
        self._streams_val_lbl.get_style_context().add_class("gem-adw-row-val")
        self._levels_row = make_action_row(
            "Volume Levels",
            "Adjust individual application playback volumes",
            suffix=self._streams_val_lbl,
            show_chevron=True,
            on_click=self._open_volume_levels_subpage,
        )
        self._overamp_row, self._overamp_switch = make_switch_row(
            "Over-Amplification",
            "Allows raising the volume above 100%, which can result in a loss of audio quality",
            active=False,
            on_toggled=self._on_overamp_toggled,
        )
        self._alert_row, self._alert_switch = make_switch_row(
            "Alert Sound",
            "Play desktop notification and alert sounds",
            active=True,
            on_toggled=self._on_alert_toggled,
        )
        self._sounds_group = make_boxed_group((self._levels_row, self._overamp_row, self._alert_row))
        content.pack_start(self._sounds_group, False, False, 0)

        sw.add(make_clamp_bin(content, max_width=600, margin_h=24))
        main_outer.pack_start(sw, True, True, 0)
        self.widget.add_named(main_outer, "main")

        # ---- Volume Levels Sub-Page ("levels") ----
        lv_outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        lv_back = make_icon_button(
            "go-previous-symbolic",
            tooltip="Back to Sound",
            on_click=self._back_to_main,
            size=16,
            accessible_name="gem-sound:levels-back",
        )
        lv_hdr, _, self._levels_sub_lbl = make_page_header("Volume Levels", "Active application streams", back_button=lv_back)
        lv_outer.pack_start(lv_hdr, False, False, 0)

        lv_sw = Gtk.ScrolledWindow()
        lv_sw.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        lv_content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        lv_content.set_margin_top(8)
        lv_content.set_margin_bottom(28)
        self._streams_group = make_boxed_group(())
        lv_content.pack_start(self._streams_group, False, False, 0)
        lv_sw.add(make_clamp_bin(lv_content, max_width=600, margin_h=24))
        lv_outer.pack_start(lv_sw, True, True, 0)
        self.widget.add_named(lv_outer, "levels")

        self.widget.set_visible_child_name("main")
        self._render_snapshot(self._snapshot)

    def _on_destroy(self, *_args: Any) -> None:
        self._destroyed = True

    def _parent_window(self) -> Any | None:
        top = self.widget.get_toplevel()
        return top if isinstance(top, self._Gtk.Window) else None

    def _set_banner(self, message: str, *, is_error: bool = False) -> None:
        txt = str(message or "").strip()
        if not txt:
            self._banner.hide()
            return
        self._banner_lbl.set_text(txt)
        sc = self._banner.get_style_context()
        sc.add_class("gem-adw-status-err") if is_error else sc.remove_class("gem-adw-status-err")
        self._banner.set_no_show_all(False)
        self._banner.show_all()

    def _clear_banner(self) -> None:
        self._set_banner("", is_error=False)

    def _run_async(self, fn: Callable[[], Any], on_done: Callable[[Any], None]) -> None:
        if _in_test_runner():
            res = fn()
            if not self._destroyed:
                on_done(res)
            return

        def _worker() -> None:
            try:
                res = fn()
            except Exception as exc:
                res = exc

            def _finish() -> bool:
                if not self._destroyed:
                    on_done(res)
                return False

            self._GLib.idle_add(_finish)

        threading.Thread(target=_worker, daemon=True, name="gem-sound-worker").start()

    # ---- Public sync / test injection ----

    def refresh(self) -> None:
        if self._busy_probe:
            return
        self._busy_probe = True

        def _done(res: Any) -> None:
            self._busy_probe = False
            if isinstance(res, SoundSnapshot):
                self._snapshot = res
                self._render_snapshot(res)
            elif isinstance(res, Exception):
                self._set_banner(f"Audio probe error: {res}", is_error=True)

        self._run_async(probe_sound_snapshot, _done)

    def apply_snapshot_for_test(self, snapshot: SoundSnapshot) -> None:
        self._snapshot = snapshot
        self._render_snapshot(snapshot)

    # ---- Rendering ----

    def _render_snapshot(self, snap: SoundSnapshot) -> None:
        Gtk = self._Gtk
        self._suppress = True
        try:
            # Output devices
            self._out_combo.remove_all()
            if snap.sinks:
                def_id = None
                for sk in snap.sinks:
                    self._out_combo.append(str(sk.node_id), sk.short_name)
                    if sk.is_default:
                        def_id = str(sk.node_id)
                self._out_combo.set_active_id(def_id or str(snap.sinks[0].node_id))
                self._out_combo.set_sensitive(True)
            else:
                self._out_combo.append("none", "No Output Devices")
                self._out_combo.set_active(0)
                self._out_combo.set_sensitive(False)

            # Output volume + over-amplification ceiling
            max_pct = 150.0 if snap.over_amplification else 100.0
            self._out_scale.set_range(0.0, max_pct)
            self._out_scale.clear_marks()
            if snap.over_amplification:
                self._out_scale.add_mark(100.0, Gtk.PositionType.BOTTOM, None)
            out_pct = max(0.0, min(max_pct, round(snap.output_volume * 100.0)))
            self._out_scale.set_value(out_pct)
            self._out_pct_lbl.set_text("Muted" if snap.output_muted else f"{int(out_pct)}%")
            self._out_mute_btn.set_image(make_symbolic_icon(volume_icon_name(snap.output_volume, snap.output_muted), size=16))

            # Input devices
            self._in_combo.remove_all()
            if snap.sources:
                def_src = None
                for sc in snap.sources:
                    self._in_combo.append(str(sc.node_id), sc.short_name)
                    if sc.is_default:
                        def_src = str(sc.node_id)
                self._in_combo.set_active_id(def_src or str(snap.sources[0].node_id))
                self._in_combo.set_sensitive(True)
            else:
                self._in_combo.append("none", "No Input Devices")
                self._in_combo.set_active(0)
                self._in_combo.set_sensitive(False)

            in_pct = max(0.0, min(100.0, round(snap.input_volume * 100.0)))
            self._in_scale.set_value(in_pct)
            self._in_pct_lbl.set_text("Muted" if snap.input_muted else f"{int(in_pct)}%")
            self._in_mute_btn.set_image(make_symbolic_icon(mic_icon_name(snap.input_volume, snap.input_muted), size=16))

            # Sounds section
            cnt = len(snap.streams)
            self._streams_val_lbl.set_text(f"{cnt} active")
            self._overamp_switch.set_active(bool(snap.over_amplification))
            self._alert_switch.set_active(bool(snap.event_sounds))

            self._render_streams_subpage(snap)
        finally:
            self._suppress = False

    def _render_streams_subpage(self, snap: SoundSnapshot) -> None:
        Gtk = self._Gtk
        cnt = len(snap.streams)
        self._levels_sub_lbl.set_text(f"{cnt} active playback stream" + ("" if cnt == 1 else "s"))
        if not snap.streams:
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
            box.set_halign(Gtk.Align.CENTER)
            box.get_style_context().add_class("gem-adw-empty-box")
            tl = Gtk.Label(label="No Active Audio Streams")
            tl.get_style_context().add_class("gem-adw-empty-title")
            sl = Gtk.Label(label="Applications playing audio will appear here with per-app volume sliders.")
            sl.set_line_wrap(True)
            sl.set_justify(Gtk.Justification.CENTER)
            sl.get_style_context().add_class("gem-adw-empty-sub")
            box.pack_start(tl, False, False, 0)
            box.pack_start(sl, False, False, 0)
            populate_boxed_group(self._streams_group, (box,))
            return

        rows: list[Any] = []
        for st in snap.streams:
            ctrl = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            ctrl.set_size_request(260, -1)
            mbtn = make_icon_button(
                volume_icon_name(st.volume, st.muted),
                tooltip=f"Mute / Unmute {st.app_name}",
                size=15,
            )
            sc = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0.0, 100.0, 1.0)
            sc.set_draw_value(False)
            sc.set_hexpand(True)
            sc.set_value(max(0.0, min(100.0, round(st.volume * 100.0))))
            plbl = Gtk.Label(label="Muted" if st.muted else f"{int(round(st.volume * 100.0))}%", xalign=1)
            plbl.set_size_request(44, -1)
            plbl.get_style_context().add_class("gem-adw-row-val")

            def _on_sc(w: Any, s: AudioStream = st, lbl: Any = plbl) -> None:
                if self._suppress:
                    return
                pct = float(w.get_value())
                s.volume = pct / 100.0
                lbl.set_text("Muted" if s.muted else f"{int(round(pct))}%")
                self._run_async(lambda: set_audio_volume(str(s.node_id), s.volume, max_limit=1.0), lambda _r: None)

            def _on_mb(_w: Any, s: AudioStream = st, btn: Any = mbtn, lbl: Any = plbl) -> None:
                s.muted = not s.muted
                btn.set_image(make_symbolic_icon(volume_icon_name(s.volume, s.muted), size=15))
                lbl.set_text("Muted" if s.muted else f"{int(round(s.volume * 100.0))}%")
                self._run_async(lambda: set_audio_mute(str(s.node_id), s.muted), lambda _r: None)

            sc.connect("value-changed", _on_sc)
            mbtn.connect("clicked", _on_mb)
            ctrl.pack_start(mbtn, False, False, 0)
            ctrl.pack_start(sc, True, True, 0)
            ctrl.pack_end(plbl, False, False, 0)
            rows.append(make_action_row(st.app_name, suffix=ctrl))
        populate_boxed_group(self._streams_group, rows)

    # ---- Handlers ----

    def _on_output_device_changed(self, combo: Any) -> None:
        if self._suppress:
            return
        cid = combo.get_active_id()
        if not cid or cid == "none":
            return
        self._run_async(lambda: set_default_audio_node(int(cid)), lambda _r: self.refresh())

    def _on_output_volume_changed(self, scale: Any) -> None:
        if self._suppress:
            return
        pct = float(scale.get_value())
        frac = pct / 100.0
        self._snapshot.output_volume = frac
        if frac > 0.0 and self._snapshot.output_muted:
            self._snapshot.output_muted = False
            self._run_async(lambda: set_audio_mute("@DEFAULT_AUDIO_SINK@", False), lambda _r: None)
        self._out_pct_lbl.set_text(f"{int(round(pct))}%")
        self._out_mute_btn.set_image(make_symbolic_icon(volume_icon_name(frac, self._snapshot.output_muted), size=16))
        max_lim = 1.5 if self._snapshot.over_amplification else 1.0
        self._run_async(lambda: set_audio_volume("@DEFAULT_AUDIO_SINK@", frac, max_limit=max_lim), lambda _r: None)

    def _on_output_mute_clicked(self) -> None:
        self._snapshot.output_muted = not self._snapshot.output_muted
        m = self._snapshot.output_muted
        pct = int(round(self._snapshot.output_volume * 100.0))
        self._out_pct_lbl.set_text("Muted" if m else f"{pct}%")
        self._out_mute_btn.set_image(make_symbolic_icon(volume_icon_name(self._snapshot.output_volume, m), size=16))
        self._run_async(lambda: set_audio_mute("@DEFAULT_AUDIO_SINK@", m), lambda _r: None)

    def _on_input_device_changed(self, combo: Any) -> None:
        if self._suppress:
            return
        cid = combo.get_active_id()
        if not cid or cid == "none":
            return
        self._run_async(lambda: set_default_audio_node(int(cid)), lambda _r: self.refresh())

    def _on_input_volume_changed(self, scale: Any) -> None:
        if self._suppress:
            return
        pct = float(scale.get_value())
        frac = pct / 100.0
        self._snapshot.input_volume = frac
        self._in_pct_lbl.set_text("Muted" if self._snapshot.input_muted else f"{int(round(pct))}%")
        self._in_mute_btn.set_image(make_symbolic_icon(mic_icon_name(frac, self._snapshot.input_muted), size=16))
        self._run_async(lambda: set_audio_volume("@DEFAULT_AUDIO_SOURCE@", frac, max_limit=1.0), lambda _r: None)

    def _on_input_mute_clicked(self) -> None:
        self._snapshot.input_muted = not self._snapshot.input_muted
        m = self._snapshot.input_muted
        pct = int(round(self._snapshot.input_volume * 100.0))
        self._in_pct_lbl.set_text("Muted" if m else f"{pct}%")
        self._in_mute_btn.set_image(make_symbolic_icon(mic_icon_name(self._snapshot.input_volume, m), size=16))
        self._run_async(lambda: set_audio_mute("@DEFAULT_AUDIO_SOURCE@", m), lambda _r: None)

    def _on_overamp_toggled(self, active: bool) -> None:
        if self._suppress:
            return
        self._snapshot.over_amplification = bool(active)
        if not active and self._snapshot.output_volume > 1.0:
            self._snapshot.output_volume = 1.0
            self._run_async(lambda: set_audio_volume("@DEFAULT_AUDIO_SINK@", 1.0, max_limit=1.0), lambda _r: None)
        self._render_snapshot(self._snapshot)
        self._run_async(
            lambda: _gsettings_set("org.gnome.desktop.sound", "allow-volume-above-100-percent", "true" if active else "false"),
            lambda _r: None,
        )

    def _on_alert_toggled(self, active: bool) -> None:
        if self._suppress:
            return
        self._snapshot.event_sounds = bool(active)
        self._run_async(
            lambda: _gsettings_set("org.gnome.desktop.sound", "event-sounds", "true" if active else "false"),
            lambda _r: None,
        )

    def _open_volume_levels_subpage(self) -> None:
        self._render_streams_subpage(self._snapshot)
        self.widget.set_visible_child_name("levels")

    def _back_to_main(self) -> None:
        self.widget.set_visible_child_name("main")

    def _open_test_speakers_dialog(self) -> None:
        Gtk = self._Gtk
        dlg = Gtk.Dialog(title="Test Speakers", transient_for=self._parent_window(), modal=True)
        dlg.set_default_size(380, -1)
        dlg.set_resizable(False)
        area = dlg.get_content_area()
        area.set_border_width(18)
        area.set_spacing(12)

        sub = Gtk.Label(label="Click a speaker channel to play a brief stereo test tone.", xalign=0)
        sub.set_line_wrap(True)
        sub.get_style_context().add_class("gem-adw-row-sub")
        area.pack_start(sub, False, False, 0)

        st_lbl = Gtk.Label(label="", xalign=0.5)
        st_lbl.get_style_context().add_class("gem-adw-row-sub")

        def _test(ch: str) -> None:
            st_lbl.set_text(f"Testing {ch.capitalize()} channel...")

            def _done(res: Any) -> None:
                if dlg.get_visible():
                    ok, msg = res if isinstance(res, tuple) else (False, str(res))
                    st_lbl.set_text(msg)

            self._run_async(lambda: play_speaker_test(ch), _done)

        ch_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        ch_row.set_homogeneous(True)
        l_btn = Gtk.Button(label="Front Left")
        l_btn.get_style_context().add_class("gem-adw-pill-btn")
        l_btn.connect("clicked", lambda *_: _test("left"))
        r_btn = Gtk.Button(label="Front Right")
        r_btn.get_style_context().add_class("gem-adw-pill-btn")
        r_btn.connect("clicked", lambda *_: _test("right"))
        ch_row.pack_start(l_btn, True, True, 0)
        ch_row.pack_start(r_btn, True, True, 0)
        area.pack_start(ch_row, False, False, 0)
        area.pack_start(st_lbl, False, False, 0)

        close_b = Gtk.Button(label="Close")
        close_b.set_halign(Gtk.Align.END)
        close_b.get_style_context().add_class("gem-adw-pill-btn")
        close_b.connect("clicked", lambda *_: dlg.destroy())
        area.pack_start(close_b, False, False, 4)
        dlg.show_all()
