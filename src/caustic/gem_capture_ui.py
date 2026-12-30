"""Native GTK3 GEM Capture Studio UI (Embedded OS Canvas View + Standalone HUD).

Adheres strictly to GEM's theme-neutral GTK3 CSS contract (zero `background-color`
overrides, translucent Nuclide Blue -> Pink optical accents, zero U+2014 em dashes).
Provides live PipeWire on-device audio + microphone mixing, real-time stereo dB
meters, Wayland ScreenCast portal picker with optional selection recall, crash-safe
MP4/MKV/WebM/M4A/WAV output, and SHA-384 immutable capture receipts.
"""
from __future__ import annotations

import os
from pathlib import Path
import shutil
import signal
import subprocess
import threading
from typing import Any, Callable

from .gem_capture import (
    CAPTURE_APP_ID,
    CAPTURE_FPS_CHOICES,
    CAPTURE_QUALITIES,
    DEFAULT_OUTPUT_DIR,
    AudioMeterMonitor,
    CaptureLedger,
    GemCaptureConfig,
    GemCaptureEngine,
    PipeWireAudioInventory,
    db_to_meter_fraction,
    discover_pipewire_audio,
    load_capture_state,
    save_capture_state,
)

# Strictly theme-neutral GTK3 CSS: zero background-color and zero opaque hex surfaces.
GEM_CAPTURE_CSS: str = """
.gem-cap-card {
  border-radius: 12px;
  border: 1px solid rgba(59, 130, 246, 0.24);
  background-image: linear-gradient(155deg, rgba(37, 99, 235, 0.06), rgba(236, 72, 153, 0.04));
  padding: 12px 14px;
}
.gem-cap-card-audio {
  border-radius: 12px;
  border: 1px solid rgba(236, 72, 153, 0.26);
  background-image: linear-gradient(155deg, rgba(236, 72, 153, 0.05), rgba(37, 99, 235, 0.05));
  padding: 12px 14px;
}
.gem-cap-section-title {
  font-size: 11px;
  font-weight: 700;
  letter-spacing: 0.9px;
  color: #60A5FA;
}
.gem-cap-section-title-pink {
  font-size: 11px;
  font-weight: 700;
  letter-spacing: 0.9px;
  color: #F472B6;
}
.gem-cap-pill {
  border-radius: 999px;
  padding: 3px 10px;
  font-size: 11px;
  font-weight: 700;
  letter-spacing: 0.7px;
  border: 1px solid rgba(59, 130, 246, 0.40);
  background-image: linear-gradient(90deg, rgba(37, 99, 235, 0.18), rgba(59, 130, 246, 0.12));
  color: #93C5FD;
}
.gem-cap-pill-rec {
  border-radius: 999px;
  padding: 3px 10px;
  font-size: 11px;
  font-weight: 800;
  letter-spacing: 0.8px;
  border: 1px solid rgba(236, 72, 153, 0.75);
  background-image: linear-gradient(90deg, rgba(236, 72, 153, 0.34), rgba(219, 39, 119, 0.24));
  color: #FBCFE8;
}
.gem-cap-pill-busy {
  border-radius: 999px;
  padding: 3px 10px;
  font-size: 11px;
  font-weight: 700;
  letter-spacing: 0.7px;
  border: 1px solid rgba(245, 158, 11, 0.55);
  background-image: linear-gradient(90deg, rgba(245, 158, 11, 0.20), rgba(236, 72, 153, 0.12));
  color: #FDE68A;
}
.gem-cap-rec-btn {
  border-radius: 10px;
  padding: 9px 20px;
  font-weight: 700;
  font-size: 13px;
  border: 1px solid rgba(59, 130, 246, 0.55);
  background-image: linear-gradient(90deg, rgba(37, 99, 235, 0.32), rgba(236, 72, 153, 0.26));
}
.gem-cap-rec-btn:hover {
  border-color: rgba(236, 72, 153, 0.82);
  background-image: linear-gradient(90deg, rgba(37, 99, 235, 0.44), rgba(236, 72, 153, 0.38));
}
.gem-cap-stop-btn {
  border-radius: 10px;
  padding: 9px 20px;
  font-weight: 800;
  font-size: 13px;
  border: 1px solid rgba(236, 72, 153, 0.90);
  background-image: linear-gradient(90deg, rgba(236, 72, 153, 0.48), rgba(190, 24, 93, 0.42));
}
.gem-cap-timer {
  font-family: monospace;
  font-size: 18px;
  font-weight: 700;
  letter-spacing: 1px;
}
.gem-cap-meter trough {
  min-height: 8px;
  border-radius: 4px;
}
.gem-cap-meter progress {
  min-height: 8px;
  border-radius: 4px;
  background-image: linear-gradient(90deg, #2563EB 0%, #3B82F6 55%, #EC4899 100%);
}
.gem-cap-db {
  font-family: monospace;
  font-size: 11px;
  opacity: 0.85;
}
.gem-cap-row {
  border-radius: 8px;
  border: 1px solid rgba(148, 163, 184, 0.16);
  padding: 7px 10px;
}
.gem-cap-badge-ok {
  font-size: 11px;
  font-weight: 700;
  color: #60A5FA;
}
.gem-cap-badge-warn {
  font-size: 11px;
  font-weight: 700;
  color: #F472B6;
}
.gem-cap-mono {
  font-family: monospace;
  font-size: 11px;
  opacity: 0.78;
}
"""


def _format_mmss(seconds: float) -> str:
    total = max(0, int(seconds))
    h, rem = divmod(total, 3600)
    m, s = divmod(rem, 60)
    if h > 0:
        return f"{h:02d}:{m:02d}:{s:02d}"
    return f"{m:02d}:{s:02d}"


def _format_size(num_bytes: int) -> str:
    n = float(max(0, int(num_bytes)))
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024.0 or unit == "GB":
            return f"{n:.1f} {unit}" if unit != "B" else f"{int(n)} B"
        n /= 1024.0
    return f"{n:.1f} GB"


class GemCaptureView:
    """Native GTK3 GEM Capture Studio view (embeddable in GEM OS Canvas or standalone)."""

    def __init__(
        self,
        *,
        on_status: Callable[[str], None] | None = None,
        on_popout: Callable[[], None] | None = None,
        on_log_event: Callable[[dict[str, Any]], None] | None = None,
        ledger: CaptureLedger | None = None,
    ) -> None:
        import gi

        gi.require_version("Gtk", "3.0")
        from gi.repository import GLib, Gtk

        self._Gtk = Gtk
        self._GLib = GLib
        self._on_status = on_status or (lambda _m: None)
        self._on_popout = on_popout
        self._on_log_event = on_log_event
        self.ledger = ledger or CaptureLedger()

        self._inventory: PipeWireAudioInventory = PipeWireAudioInventory()
        self._countdown_left: int = 0
        self._countdown_tid: int = 0
        self._timer_tid: int = 0
        self._desk_db: float = -60.0
        self._mic_db: float = -60.0

        self.engine = GemCaptureEngine(
            on_state_change=self._on_engine_state,
            on_level=self._on_audio_level,
            on_finished=self._on_recording_finished,
            on_error=self._on_engine_error,
            ledger=self.ledger,
        )
        self.meter_monitor = AudioMeterMonitor(on_level=self._on_audio_level)

        self._prefs = load_capture_state()
        self._output_dir = str(self._prefs.get("output_dir") or DEFAULT_OUTPUT_DIR)

        self.widget = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        self.widget.set_margin_top(12)
        self.widget.set_margin_bottom(12)
        self.widget.set_margin_start(14)
        self.widget.set_margin_end(14)

        self._build_header()
        self._build_controls_grid()
        self._build_action_bar()
        self._build_recent_ledger()

        # Populate instant default choices and probe PipeWire audio asynchronously
        # so standalone and embedded GEM Capture opens in < 10 ms instead of blocking on pw-dump.
        self._apply_inventory(self._inventory, emit_status=False)
        self.refresh_devices_async()
        self.refresh_recent()
        self._sync_ui_sensitivity()

    def _build_header(self) -> None:
        Gtk = self._Gtk
        hdr = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        title = Gtk.Label(label="GEM CAPTURE  ·  WAYLAND + PIPEWIRE STUDIO", xalign=0)
        title.get_style_context().add_class("gem-cap-section-title")
        hdr.pack_start(title, False, False, 0)

        self.state_pill = Gtk.Label(label="READY")
        self.state_pill.get_style_context().add_class("gem-cap-pill")
        hdr.pack_start(self.state_pill, False, False, 4)

        spacer = Gtk.Box()
        hdr.pack_start(spacer, True, True, 0)

        self.monitor_btn = Gtk.ToggleButton(label="Monitor Levels")
        self.monitor_btn.set_tooltip_text("Live-test desktop & microphone PipeWire audio meters before recording")
        self.monitor_btn.connect("toggled", self._on_monitor_toggled)
        hdr.pack_start(self.monitor_btn, False, False, 0)

        refresh_btn = Gtk.Button(label="Refresh Audio")
        refresh_btn.set_tooltip_text("Rescan PipeWire sinks, microphones, and active audio apps")
        refresh_btn.connect("clicked", lambda *_: self.refresh_devices())
        hdr.pack_start(refresh_btn, False, False, 0)

        folder_btn = Gtk.Button(label="Open Folder")
        folder_btn.set_tooltip_text(f"Open capture directory ({self._output_dir})")
        folder_btn.connect("clicked", lambda *_: self._open_path(self._output_dir))
        hdr.pack_start(folder_btn, False, False, 0)

        if self._on_popout is not None:
            pop_btn = Gtk.Button(label="Pop-Out HUD")
            pop_btn.set_tooltip_text("Open standalone GEM Capture floating window")
            pop_btn.connect("clicked", lambda *_: self._on_popout and self._on_popout())
            hdr.pack_start(pop_btn, False, False, 0)

        self.widget.pack_start(hdr, False, False, 0)

    def _build_controls_grid(self) -> None:
        Gtk = self._Gtk
        cols = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        cols.set_homogeneous(True)

        # ---- Left Card: Video & Container ----
        v_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        v_card.get_style_context().add_class("gem-cap-card")
        v_title = Gtk.Label(label="CAPTURE TARGET & FORMAT", xalign=0)
        v_title.get_style_context().add_class("gem-cap-section-title")
        v_card.pack_start(v_title, False, False, 0)

        v_grid = Gtk.Grid(column_spacing=10, row_spacing=7)
        v_card.pack_start(v_grid, True, True, 0)

        v_grid.attach(Gtk.Label(label="Target", xalign=0), 0, 0, 1, 1)
        self.target_combo = Gtk.ComboBoxText()
        for tid, label in (
            ("both", "Screen or Window (Wayland Picker)"),
            ("monitor", "Monitor Only"),
            ("window", "Single Window Only"),
            ("audio_only", "Audio Only (No Video)"),
        ):
            self.target_combo.append(tid, label)
        self.target_combo.set_active_id("both")
        self.target_combo.set_hexpand(True)
        self.target_combo.connect("changed", lambda *_: self._on_target_changed())
        v_grid.attach(self.target_combo, 1, 0, 1, 1)

        v_grid.attach(Gtk.Label(label="Format", xalign=0), 0, 1, 1, 1)
        self.fmt_combo = Gtk.ComboBoxText()
        for fid, label in (
            ("mp4", "MP4 (H.264 + AAC · Universal)"),
            ("mkv", "MKV (H.264 + Opus)"),
            ("webm", "WebM (VP8 + Opus)"),
            ("m4a", "M4A (Audio Only · AAC)"),
            ("wav", "WAV (Audio Only · Lossless)"),
        ):
            self.fmt_combo.append(fid, label)
        self.fmt_combo.set_active_id(str(self._prefs.get("fmt") or "mp4"))
        self.fmt_combo.set_hexpand(True)
        self.fmt_combo.connect("changed", lambda *_: self._sync_ui_sensitivity())
        v_grid.attach(self.fmt_combo, 1, 1, 1, 1)

        v_grid.attach(Gtk.Label(label="FPS / Quality", xalign=0), 0, 2, 1, 1)
        fq_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self.fps_combo = Gtk.ComboBoxText()
        for fps in CAPTURE_FPS_CHOICES:
            self.fps_combo.append(str(fps), f"{fps} FPS")
        self.fps_combo.set_active_id(str(self._prefs.get("fps") or "30"))
        fq_row.pack_start(self.fps_combo, False, False, 0)

        self.quality_combo = Gtk.ComboBoxText()
        for qid, qmeta in CAPTURE_QUALITIES.items():
            self.quality_combo.append(qid, qmeta["label"])
        self.quality_combo.set_active_id(str(self._prefs.get("quality") or "high"))
        fq_row.pack_start(self.quality_combo, True, True, 0)
        v_grid.attach(fq_row, 1, 2, 1, 1)

        v_grid.attach(Gtk.Label(label="Countdown", xalign=0), 0, 3, 1, 1)
        self.countdown_combo = Gtk.ComboBoxText()
        for sec, label in (("0", "Immediate (0s)"), ("3", "3 seconds"), ("5", "5 seconds")):
            self.countdown_combo.append(sec, label)
        self.countdown_combo.set_active_id(str(self._prefs.get("countdown") or "0"))
        v_grid.attach(self.countdown_combo, 1, 3, 1, 1)

        toggles = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        self.cursor_check = Gtk.CheckButton(label="Show cursor")
        self.cursor_check.set_active(bool(self._prefs.get("show_cursor", True)))
        toggles.pack_start(self.cursor_check, False, False, 0)

        self.remember_check = Gtk.CheckButton(label="Reuse last screen")
        self.remember_check.set_active(bool(self._prefs.get("remember_selection", False)))
        self.remember_check.set_tooltip_text("Uses xdg-desktop-portal restore token so the next start skips the picker")
        toggles.pack_start(self.remember_check, False, False, 0)
        v_card.pack_start(toggles, False, False, 2)

        # ---- Right Card: PipeWire On-Device Audio + Mic Mixer ----
        a_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        a_card.get_style_context().add_class("gem-cap-card-audio")
        a_title = Gtk.Label(label="ON-DEVICE AUDIO & MICROPHONE (PIPEWIRE)", xalign=0)
        a_title.get_style_context().add_class("gem-cap-section-title-pink")
        a_card.pack_start(a_title, False, False, 0)

        # Desktop / On-Device Audio row
        desk_hdr = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.desktop_switch = Gtk.Switch()
        self.desktop_switch.set_active(bool(self._prefs.get("desktop_audio", True)))
        self.desktop_switch.connect("notify::active", lambda *_: self._on_audio_toggle_changed())
        desk_hdr.pack_start(self.desktop_switch, False, False, 0)
        desk_lbl = Gtk.Label(label="On-Device Audio (Computer Sound)", xalign=0)
        desk_hdr.pack_start(desk_lbl, True, True, 0)
        self.desk_db_label = Gtk.Label(label="-inf dB")
        self.desk_db_label.get_style_context().add_class("gem-cap-db")
        desk_hdr.pack_start(self.desk_db_label, False, False, 0)
        a_card.pack_start(desk_hdr, False, False, 0)

        self.desktop_device_combo = Gtk.ComboBoxText()
        self.desktop_device_combo.set_hexpand(True)
        self.desktop_device_combo.connect("changed", lambda *_: self._restart_monitor_if_active())
        a_card.pack_start(self.desktop_device_combo, False, False, 0)

        desk_ctrl = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.desk_gain_scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0.0, 1.5, 0.05)
        self.desk_gain_scale.set_value(float(self._prefs.get("desktop_gain", 1.0)))
        self.desk_gain_scale.set_draw_value(False)
        self.desk_gain_scale.set_size_request(110, -1)
        self.desk_gain_scale.connect("value-changed", self._on_desk_gain_changed)
        desk_ctrl.pack_start(self.desk_gain_scale, False, False, 0)
        self.desk_meter = Gtk.ProgressBar()
        self.desk_meter.get_style_context().add_class("gem-cap-meter")
        self.desk_meter.set_valign(Gtk.Align.CENTER)
        desk_ctrl.pack_start(self.desk_meter, True, True, 0)
        a_card.pack_start(desk_ctrl, False, False, 0)

        a_card.pack_start(Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL), False, False, 2)

        # Microphone row
        mic_hdr = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.mic_switch = Gtk.Switch()
        self.mic_switch.set_active(bool(self._prefs.get("mic_audio", False)))
        self.mic_switch.connect("notify::active", lambda *_: self._on_audio_toggle_changed())
        mic_hdr.pack_start(self.mic_switch, False, False, 0)
        mic_lbl = Gtk.Label(label="Microphone (Mix Voice)", xalign=0)
        mic_hdr.pack_start(mic_lbl, True, True, 0)
        self.mic_db_label = Gtk.Label(label="-inf dB")
        self.mic_db_label.get_style_context().add_class("gem-cap-db")
        mic_hdr.pack_start(self.mic_db_label, False, False, 0)
        a_card.pack_start(mic_hdr, False, False, 0)

        self.mic_device_combo = Gtk.ComboBoxText()
        self.mic_device_combo.set_hexpand(True)
        self.mic_device_combo.connect("changed", lambda *_: self._restart_monitor_if_active())
        a_card.pack_start(self.mic_device_combo, False, False, 0)

        mic_ctrl = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.mic_gain_scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0.0, 1.5, 0.05)
        self.mic_gain_scale.set_value(float(self._prefs.get("mic_gain", 1.0)))
        self.mic_gain_scale.set_draw_value(False)
        self.mic_gain_scale.set_size_request(110, -1)
        self.mic_gain_scale.connect("value-changed", self._on_mic_gain_changed)
        mic_ctrl.pack_start(self.mic_gain_scale, False, False, 0)
        self.mic_meter = Gtk.ProgressBar()
        self.mic_meter.get_style_context().add_class("gem-cap-meter")
        self.mic_meter.set_valign(Gtk.Align.CENTER)
        mic_ctrl.pack_start(self.mic_meter, True, True, 0)
        a_card.pack_start(mic_ctrl, False, False, 0)

        cols.pack_start(v_card, True, True, 0)
        cols.pack_start(a_card, True, True, 0)
        self.widget.pack_start(cols, False, False, 0)

    def _build_action_bar(self) -> None:
        Gtk = self._Gtk
        bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        bar.get_style_context().add_class("gem-cap-card")

        self.rec_btn = Gtk.Button(label="Start Recording")
        self.rec_btn.get_style_context().add_class("gem-cap-rec-btn")
        self.rec_btn.connect("clicked", lambda *_: self.toggle_recording())
        bar.pack_start(self.rec_btn, False, False, 0)

        self.timer_label = Gtk.Label(label="00:00")
        self.timer_label.get_style_context().add_class("gem-cap-timer")
        bar.pack_start(self.timer_label, False, False, 4)

        self.status_label = Gtk.Label(label="Ready. On-device PipeWire audio enabled.", xalign=0)
        self.status_label.set_ellipsize(3)  # Pango.EllipsizeMode.END
        bar.pack_start(self.status_label, True, True, 0)

        self.widget.pack_start(bar, False, False, 0)

    def _build_recent_ledger(self) -> None:
        Gtk = self._Gtk
        hdr = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        lbl = Gtk.Label(label="RECENT CAPTURES  ·  IMMUTABLE RECORD (SHA-384)", xalign=0)
        lbl.get_style_context().add_class("gem-cap-section-title")
        hdr.pack_start(lbl, True, True, 0)

        self.dir_label = Gtk.Label(label=self._output_dir, xalign=1)
        self.dir_label.get_style_context().add_class("gem-cap-mono")
        hdr.pack_start(self.dir_label, False, False, 0)
        self.widget.pack_start(hdr, False, False, 0)

        sc = Gtk.ScrolledWindow()
        sc.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        sc.set_min_content_height(140)
        sc.set_vexpand(True)

        self.recent_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        sc.add(self.recent_box)
        self.widget.pack_start(sc, True, True, 0)

    def _apply_inventory(self, inv: PipeWireAudioInventory, *, emit_status: bool = True) -> PipeWireAudioInventory:
        self._inventory = inv

        prev_desk = self.desktop_device_combo.get_active_id() or str(self._prefs.get("desktop_device") or "default")
        prev_mic = self.mic_device_combo.get_active_id() or str(self._prefs.get("mic_device") or "default")

        self.desktop_device_combo.remove_all()
        def_sink_desc = next((s.description for s in inv.sinks if s.is_default), inv.default_sink_name or "Active Output")
        self.desktop_device_combo.append("default", f"Default Output (Auto-Follow · {def_sink_desc})")
        for sink in inv.sinks:
            self.desktop_device_combo.append(sink.selector_id, f"Output: {sink.display_label}")
        for app in inv.apps:
            self.desktop_device_combo.append(app.selector_id, app.display_label)
        if not self.desktop_device_combo.set_active_id(prev_desk):
            self.desktop_device_combo.set_active_id("default")

        self.mic_device_combo.remove_all()
        def_src_desc = next((s.description for s in inv.sources if s.is_default), inv.default_source_name or "Active Mic")
        self.mic_device_combo.append("default", f"Default Microphone (Auto-Follow · {def_src_desc})")
        for src in inv.sources:
            self.mic_device_combo.append(src.selector_id, f"Mic: {src.display_label}")
        if not self.mic_device_combo.set_active_id(prev_mic):
            self.mic_device_combo.set_active_id("default")

        if emit_status:
            if inv.pipewire_active:
                self._set_status(
                    f"PipeWire live: {len(inv.sinks)} output(s), {len(inv.sources)} mic(s), {len(inv.apps)} app stream(s)."
                )
            else:
                self._set_status(f"PipeWire warning: {inv.error or 'unavailable'}")
        return inv

    def refresh_devices_async(self) -> None:
        """Probe PipeWire sinks/sources on a worker thread and update dropdowns via GLib.idle_add."""
        if getattr(self, "_probing_devices", False):
            return
        self._probing_devices = True

        def _worker() -> None:
            try:
                inv = discover_pipewire_audio()
            except Exception as exc:
                inv = PipeWireAudioInventory(pipewire_active=False, error=str(exc))

            def _apply() -> bool:
                self._probing_devices = False
                try:
                    self._apply_inventory(inv, emit_status=True)
                except Exception:
                    pass
                return False

            self._GLib.idle_add(_apply)

        threading.Thread(target=_worker, name="gem-capture-pw-probe", daemon=True).start()

    def refresh_devices(self) -> PipeWireAudioInventory:
        """Reload PipeWire sinks, microphones, and live audio apps into dropdowns."""
        inv = discover_pipewire_audio()
        return self._apply_inventory(inv, emit_status=True)

    def refresh_recent(self) -> None:
        Gtk = self._Gtk
        for child in list(self.recent_box.get_children()):
            self.recent_box.remove(child)
        rows = self.ledger.list_recent(limit=15)
        if not rows:
            empty = Gtk.Label(
                label="No captures yet. Press Start Recording to capture screen + on-device PipeWire audio.",
                xalign=0,
            )
            empty.get_style_context().add_class("gem-cap-mono")
            self.recent_box.pack_start(empty, False, False, 4)
            self.recent_box.show_all()
            return

        for rec in rows:
            row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            row.get_style_context().add_class("gem-cap-row")
            path_str = str(rec.get("path") or "")
            fname = str(rec.get("filename") or Path(path_str).name)
            dur = float(rec.get("duration_s") or 0.0)
            size_s = _format_size(int(rec.get("size_bytes") or 0))
            w = int(rec.get("width") or 0)
            h = int(rec.get("height") or 0)
            res_s = f"{w}x{h}" if (w and h) else "Audio"
            sha = str(rec.get("sha384") or "")[:12]

            info_col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
            top_lbl = Gtk.Label(label=f"{fname}   ({res_s} · {dur:.1f}s · {size_s})", xalign=0)
            top_lbl.set_ellipsize(3)
            info_col.pack_start(top_lbl, False, False, 0)

            meta_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            if rec.get("has_audio"):
                mdb = rec.get("audio_mean_db")
                if rec.get("audio_active") and isinstance(mdb, (int, float)):
                    aud_lbl = Gtk.Label(label=f"Audio OK ({mdb:.1f} dB)", xalign=0)
                    aud_lbl.get_style_context().add_class("gem-cap-badge-ok")
                elif isinstance(mdb, (int, float)):
                    aud_lbl = Gtk.Label(label=f"Audio Track Present (Quiet {mdb:.1f} dB)", xalign=0)
                    aud_lbl.get_style_context().add_class("gem-cap-badge-warn")
                else:
                    aud_lbl = Gtk.Label(label="Audio OK", xalign=0)
                    aud_lbl.get_style_context().add_class("gem-cap-badge-ok")
            else:
                aud_lbl = Gtk.Label(label="Video Only", xalign=0)
                aud_lbl.get_style_context().add_class("gem-cap-mono")
            meta_row.pack_start(aud_lbl, False, False, 0)

            if sha:
                sha_lbl = Gtk.Label(label=f"sha384:{sha}", xalign=0)
                sha_lbl.get_style_context().add_class("gem-cap-mono")
                meta_row.pack_start(sha_lbl, False, False, 0)
            info_col.pack_start(meta_row, False, False, 0)
            row.pack_start(info_col, True, True, 0)

            play_btn = Gtk.Button(label="Play")
            play_btn.set_sensitive(bool(path_str and Path(path_str).exists()))
            play_btn.connect("clicked", lambda _b, p=path_str: self._open_path(p))
            row.pack_start(play_btn, False, False, 0)

            copy_btn = Gtk.Button(label="Copy Path")
            copy_btn.connect("clicked", lambda _b, p=path_str: self._copy_text(p))
            row.pack_start(copy_btn, False, False, 0)

            self.recent_box.pack_start(row, False, False, 0)
        self.recent_box.show_all()

    def build_config(self) -> GemCaptureConfig:
        target_id = self.target_combo.get_active_id() or "both"
        fmt_id = self.fmt_combo.get_active_id() or "mp4"
        audio_only = (target_id == "audio_only") or (fmt_id in ("m4a", "wav"))
        source_types = 1 if target_id == "monitor" else (2 if target_id == "window" else 3)
        cfg = GemCaptureConfig(
            output_dir=self._output_dir,
            fmt=fmt_id,
            fps=int(self.fps_combo.get_active_id() or "30"),
            quality=self.quality_combo.get_active_id() or "high",
            audio_only=audio_only,
            desktop_audio=bool(self.desktop_switch.get_active()),
            desktop_device=self.desktop_device_combo.get_active_id() or "default",
            desktop_gain=float(self.desk_gain_scale.get_value()),
            mic_audio=bool(self.mic_switch.get_active()),
            mic_device=self.mic_device_combo.get_active_id() or "default",
            mic_gain=float(self.mic_gain_scale.get_value()),
            show_cursor=bool(self.cursor_check.get_active()),
            source_types=source_types,
            remember_selection=bool(self.remember_check.get_active()),
            countdown_seconds=int(self.countdown_combo.get_active_id() or "0"),
        )
        self._save_prefs(cfg)
        return cfg

    def _save_prefs(self, cfg: GemCaptureConfig) -> None:
        state = load_capture_state()
        state.update(
            {
                "output_dir": cfg.output_dir,
                "fmt": cfg.fmt,
                "fps": cfg.fps,
                "quality": cfg.quality,
                "desktop_audio": cfg.desktop_audio,
                "desktop_device": cfg.desktop_device,
                "desktop_gain": cfg.desktop_gain,
                "mic_audio": cfg.mic_audio,
                "mic_device": cfg.mic_device,
                "mic_gain": cfg.mic_gain,
                "show_cursor": cfg.show_cursor,
                "remember_selection": cfg.remember_selection,
                "countdown": cfg.countdown_seconds,
            }
        )
        try:
            save_capture_state(state)
        except OSError:
            pass

    def toggle_recording(self) -> None:
        if self._countdown_tid:
            self._cancel_countdown()
            return
        if self.engine.state == "RECORDING":
            self.engine.stop()
            return
        if self.engine.state != "IDLE":
            return

        if self.monitor_btn.get_active():
            self.monitor_btn.set_active(False)
        else:
            self.meter_monitor.stop()

        cfg = self.build_config()
        if cfg.countdown_seconds > 0:
            self._start_countdown(cfg)
        else:
            self.engine.start_async(cfg)

    def _start_countdown(self, cfg: GemCaptureConfig) -> None:
        self._countdown_left = cfg.countdown_seconds
        self._update_pill("STARTING", "gem-cap-pill-busy")
        self.rec_btn.set_label(f"Cancel ({self._countdown_left}s)")
        self._set_status(f"Starting recording in {self._countdown_left}s...")

        def _tick() -> bool:
            self._countdown_left -= 1
            if self._countdown_left > 0:
                self.rec_btn.set_label(f"Cancel ({self._countdown_left}s)")
                self._set_status(f"Starting recording in {self._countdown_left}s...")
                return True
            self._countdown_tid = 0
            self.engine.start_async(cfg)
            return False

        self._countdown_tid = self._GLib.timeout_add_seconds(1, _tick)

    def _cancel_countdown(self) -> None:
        if self._countdown_tid:
            self._GLib.source_remove(self._countdown_tid)
            self._countdown_tid = 0
        self._countdown_left = 0
        self._update_pill("READY", "gem-cap-pill")
        self.rec_btn.set_label("Start Recording")
        self._set_status("Countdown cancelled.")
        self._sync_ui_sensitivity()

    def _on_target_changed(self) -> None:
        tid = self.target_combo.get_active_id() or "both"
        fid = self.fmt_combo.get_active_id() or "mp4"
        if tid == "audio_only" and fid not in ("m4a", "wav"):
            self.fmt_combo.set_active_id("m4a")
        elif tid != "audio_only" and fid in ("m4a", "wav"):
            self.fmt_combo.set_active_id("mp4")
        self._sync_ui_sensitivity()

    def _on_audio_toggle_changed(self) -> None:
        self._sync_ui_sensitivity()
        self._restart_monitor_if_active()

    def _on_desk_gain_changed(self, scale: Any) -> None:
        val = float(scale.get_value())
        self.engine.set_live_gain("desktop", val)
        self.meter_monitor.set_gain("desktop", val)

    def _on_mic_gain_changed(self, scale: Any) -> None:
        val = float(scale.get_value())
        self.engine.set_live_gain("mic", val)
        self.meter_monitor.set_gain("mic", val)

    def _on_monitor_toggled(self, btn: Any) -> None:
        if btn.get_active():
            if self.engine.state != "IDLE":
                btn.set_active(False)
                return
            ok = self.meter_monitor.start(
                desktop_audio=bool(self.desktop_switch.get_active()),
                desktop_device=self.desktop_device_combo.get_active_id() or "default",
                desktop_gain=float(self.desk_gain_scale.get_value()),
                mic_audio=bool(self.mic_switch.get_active()),
                mic_device=self.mic_device_combo.get_active_id() or "default",
                mic_gain=float(self.mic_gain_scale.get_value()),
            )
            if ok:
                self._set_status("Live PipeWire level monitor active (not recording).")
            else:
                btn.set_active(False)
                self._set_status("Enable On-Device Audio or Microphone to monitor levels.")
        else:
            self.meter_monitor.stop()
            self._reset_meters()
            if self.engine.state == "IDLE":
                self._set_status("Level monitor stopped.")

    def _restart_monitor_if_active(self) -> None:
        if self.monitor_btn.get_active() and self.engine.state == "IDLE":
            self.meter_monitor.start(
                desktop_audio=bool(self.desktop_switch.get_active()),
                desktop_device=self.desktop_device_combo.get_active_id() or "default",
                desktop_gain=float(self.desk_gain_scale.get_value()),
                mic_audio=bool(self.mic_switch.get_active()),
                mic_device=self.mic_device_combo.get_active_id() or "default",
                mic_gain=float(self.mic_gain_scale.get_value()),
            )

    def _reset_meters(self) -> None:
        self._desk_db = -60.0
        self._mic_db = -60.0
        self.desk_meter.set_fraction(0.0)
        self.mic_meter.set_fraction(0.0)
        self.desk_db_label.set_text("-inf dB")
        self.mic_db_label.set_text("-inf dB")

    def _on_audio_level(self, channel: str, db: float) -> None:
        frac = db_to_meter_fraction(db)
        lbl = f"{db:5.1f} dB" if db > -85.0 else "-inf dB"
        if channel == "desktop":
            self._desk_db = db
            self.desk_meter.set_fraction(frac)
            self.desk_db_label.set_text(lbl)
        else:
            self._mic_db = db
            self.mic_meter.set_fraction(frac)
            self.mic_db_label.set_text(lbl)

    def _update_pill(self, text: str, css_class: str) -> None:
        ctx = self.state_pill.get_style_context()
        for cls in ("gem-cap-pill", "gem-cap-pill-rec", "gem-cap-pill-busy"):
            ctx.remove_class(cls)
        ctx.add_class(css_class)
        self.state_pill.set_text(text)

    def _on_engine_state(self, state: str, detail: str) -> None:
        btn_ctx = self.rec_btn.get_style_context()
        if state == "PICKING":
            self._update_pill("PICK SCREEN", "gem-cap-pill-busy")
            self.rec_btn.set_label("Waiting for Picker...")
            self.rec_btn.set_sensitive(False)
        elif state == "RECORDING":
            self._update_pill("REC LIVE", "gem-cap-pill-rec")
            btn_ctx.remove_class("gem-cap-rec-btn")
            btn_ctx.add_class("gem-cap-stop-btn")
            self.rec_btn.set_label("Stop & Finalize")
            self.rec_btn.set_sensitive(True)
            self._start_timer()
        elif state == "FINALIZING":
            self._update_pill("FINALIZING", "gem-cap-pill-busy")
            self.rec_btn.set_label("Finalizing MP4...")
            self.rec_btn.set_sensitive(False)
            self._stop_timer()
        else:
            self._update_pill("READY", "gem-cap-pill")
            btn_ctx.remove_class("gem-cap-stop-btn")
            btn_ctx.add_class("gem-cap-rec-btn")
            self.rec_btn.set_label("Start Recording")
            self.rec_btn.set_sensitive(True)
            self._stop_timer()
            self.timer_label.set_text("00:00")
            self._reset_meters()

        self._sync_ui_sensitivity()
        if detail:
            self._set_status(detail)

    def _on_recording_finished(self, receipt: dict[str, Any]) -> None:
        self.refresh_recent()
        if self._on_log_event is not None:
            try:
                self._on_log_event({"phase": "gem_capture_complete", **receipt})
            except Exception:
                pass

    def _on_engine_error(self, message: str) -> None:
        self._set_status(f"Error: {message}")

    def _start_timer(self) -> None:
        self._stop_timer()

        def _tick() -> bool:
            if self.engine.state != "RECORDING":
                self._timer_tid = 0
                return False
            self.timer_label.set_text(_format_mmss(self.engine.elapsed_seconds))
            return True

        self._timer_tid = self._GLib.timeout_add(250, _tick)

    def _stop_timer(self) -> None:
        if self._timer_tid:
            self._GLib.source_remove(self._timer_tid)
            self._timer_tid = 0

    def _sync_ui_sensitivity(self) -> None:
        idle = self.engine.state == "IDLE" and not self._countdown_tid
        is_audio_only = (self.target_combo.get_active_id() == "audio_only") or (
            self.fmt_combo.get_active_id() in ("m4a", "wav")
        )
        self.target_combo.set_sensitive(idle)
        self.fmt_combo.set_sensitive(idle)
        self.fps_combo.set_sensitive(idle and not is_audio_only)
        self.quality_combo.set_sensitive(idle and not is_audio_only)
        self.countdown_combo.set_sensitive(idle)
        self.cursor_check.set_sensitive(idle and not is_audio_only)
        self.remember_check.set_sensitive(idle and not is_audio_only)
        self.desktop_switch.set_sensitive(idle)
        self.desktop_device_combo.set_sensitive(idle and self.desktop_switch.get_active())
        self.mic_switch.set_sensitive(idle)
        self.mic_device_combo.set_sensitive(idle and self.mic_switch.get_active())
        self.monitor_btn.set_sensitive(idle)

    def _set_status(self, text: str) -> None:
        self.status_label.set_text(text)
        self._on_status(text)

    def _open_path(self, target: str) -> None:
        p = Path(target).expanduser()
        if not p.exists():
            p.mkdir(parents=True, exist_ok=True)
        opener = shutil.which("xdg-open")
        if opener:
            subprocess.Popen([opener, str(p)], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def _copy_text(self, text: str) -> None:
        from gi.repository import Gdk, Gtk

        cb = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)
        cb.set_text(text, -1)
        self._set_status(f"Copied path: {Path(text).name}")

    def shutdown(self) -> None:
        """Stop level monitor or active recording gracefully on close."""
        self._cancel_countdown()
        self.meter_monitor.stop()
        if self.engine.state == "RECORDING":
            self.engine.stop()


def launch_standalone_capture_window(*, auto_record: bool = False) -> int:
    """Launch standalone GEM Capture Studio GTK3 window (`com.nuclide.gem.capture`)."""
    import gi

    gi.require_version("Gtk", "3.0")
    gi.require_version("Gdk", "3.0")
    from gi.repository import Gdk, GLib, Gtk

    from .capture_icon import render_gem_capture_icon_pixbuf

    GLib.set_prgname(CAPTURE_APP_ID)
    GLib.set_application_name("GEM Capture")

    settings = Gtk.Settings.get_default()
    if settings is not None:
        settings.set_property("gtk-application-prefer-dark-theme", True)

    css_provider = Gtk.CssProvider()
    css_provider.load_from_data(GEM_CAPTURE_CSS.encode("utf-8"))
    screen = Gdk.Screen.get_default()
    if screen is not None:
        Gtk.StyleContext.add_provider_for_screen(
            screen,
            css_provider,
            Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION,
        )

    win = Gtk.Window(title="GEM Capture  ·  Nuclide Research |||")
    win.set_default_size(820, 560)
    win.set_wmclass(CAPTURE_APP_ID, CAPTURE_APP_ID)
    win.set_role(CAPTURE_APP_ID)
    try:
        win.set_icon(render_gem_capture_icon_pixbuf(48))
    except Exception:
        pass

    closing_after_stop = {"pending": False}

    view = GemCaptureView()

    orig_fin = view.engine._on_finished

    def _on_fin_check(rec: dict[str, Any]) -> None:
        orig_fin(rec)
        if closing_after_stop["pending"]:
            Gtk.main_quit()

    view.engine._on_finished = _on_fin_check

    def _on_delete(_w: Any, _ev: Any) -> bool:
        view.meter_monitor.stop()
        if view.engine.state == "RECORDING":
            closing_after_stop["pending"] = True
            view.engine.stop()
            return True  # wait for graceful EOS finalize before closing
        Gtk.main_quit()
        return False

    win.connect("delete-event", _on_delete)
    win.add(view.widget)
    win.show_all()

    def _on_unix_sig() -> bool:
        if view.engine.state == "RECORDING":
            view.engine.stop()
        else:
            view.meter_monitor.stop()
            Gtk.main_quit()
        return True

    try:
        GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGINT, _on_unix_sig)
        GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGTERM, _on_unix_sig)
    except Exception:
        pass

    if auto_record:
        GLib.idle_add(lambda: (view.toggle_recording(), False)[1])

    Gtk.main()
    return 0
