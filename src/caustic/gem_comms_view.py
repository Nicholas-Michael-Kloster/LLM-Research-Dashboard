"""Grounded Loopback Voice & Video Room Surface for GEM (`GemCommsView`).

Connects GEM natively to local loopback voice, video, and audio-synthesis bridges
using strictly standard network and Linux multimedia transport:

  - Loopback-only HTTP / WebRTC / PipeWire / V4L2 transport (`127.0.0.1` / `localhost` / `[::1]`).
  - Lazy O(0)-boot WebKit2GTK mounting: zero WebViews created at GEM startup.
  - Strict Sister Mono Media & Navigation Firewall:
      * Grants `UserMediaPermissionRequest` and `DeviceInfoPermissionRequest` ONLY
        when the active WebView origin is strictly loopback; denies all other origins.
      * Blocks any non-loopback navigation and routes external URLs to GEM's isolated Browser.
  - Real Linux Hardware Controls & Telemetry (zero fabricated metrics):
      * PipeWire / PulseAudio microphone & speaker volume + 1-click Mic Mute toggle.
      * V4L2 `/dev/video*` camera inventory with kernel sysfs device names.
      * Live health probes against local Voice (`:8767`), Video (`:8769`), and Studio (`:8766`).
  - Presentation Team '87 Theme-Neutral CSS: zero `background-color`, zero hardcoded dark hexes.

Axiom: measurement != evidence != belief update != action
"""
from __future__ import annotations

from dataclasses import dataclass
import glob
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import threading
import time
from typing import Any, Callable, Mapping
from urllib.parse import urlparse
import urllib.request

from .ccpm_kernel import canonical_sha384, constitutional_metadata

COMMS_CONTRACT: str = "gem-comms-room/v1.0"
DEFAULT_TALK_BRINGUP_BIN: Path = Path.home() / "bin" / "talk-to-zoe"
_LOOPBACK_HOSTS: frozenset[str] = frozenset({"127.0.0.1", "localhost", "::1", "[::1]"})


@dataclass(frozen=True)
class CommsChannelSpec:
    """Declarative specification for one local loopback audio/video channel."""

    id: str
    label: str
    port: int
    role_cue: str
    description: str
    probe_path: str = "/api/status"
    accent: str = "blue"

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.port}/"

    @property
    def probe_url(self) -> str:
        path = self.probe_path if self.probe_path.startswith("/") else f"/{self.probe_path}"
        return f"http://127.0.0.1:{self.port}{path}"


COMMS_CHANNELS: tuple[CommsChannelSpec, ...] = (
    CommsChannelSpec(
        id="voice",
        label="Voice",
        port=8767,
        role_cue="ASR + Talk :8767",
        description="Loopback voice conversation bridge over local Whisper ASR and PipeWire audio.",
        probe_path="/api/status",
        accent="blue",
    ),
    CommsChannelSpec(
        id="video",
        label="Video",
        port=8769,
        role_cue="Camera Call :8769",
        description="Loopback live video call over local V4L2 webcam, PipeWire mic, and WebKit media stream.",
        probe_path="/",
        accent="pink",
    ),
    CommsChannelSpec(
        id="studio",
        label="Studio",
        port=8766,
        role_cue="Kokoro TTS :8766",
        description="Loopback local Kokoro speech synthesizer and acoustic voice instrument studio.",
        probe_path="/api/status",
        accent="blue",
    ),
)

COMMS_CHANNEL_BY_ID: dict[str, CommsChannelSpec] = {c.id: c for c in COMMS_CHANNELS}


# Strict theme-neutral Presentation Team '87 CSS (zero `background-color`, zero dark surface hexes)
COMMS_CSS: str = """
.gem-comms-root {
    padding: 0;
}
.gem-comms-bar {
    padding: 6px 10px;
    border-bottom: 1px solid alpha(@theme_fg_color, 0.12);
    background: alpha(@theme_fg_color, 0.028);
}
.gem-comms-chan-btn {
    padding: 5px 12px;
    min-height: 30px;
    border-radius: 8px;
    border: 1px solid alpha(@theme_fg_color, 0.13);
    border-bottom: 2px solid transparent;
    background: transparent;
    background-image: none;
    box-shadow: none;
    font-size: 12px;
    font-weight: 500;
}
.gem-comms-chan-btn:hover {
    background: alpha(@theme_fg_color, 0.08);
    border-color: alpha(@theme_fg_color, 0.24);
}
.gem-comms-chan-active-blue {
    background: alpha(#3B82F6, 0.14);
    border-color: alpha(#60A5FA, 0.55);
    border-bottom: 2px solid #60A5FA;
    font-weight: 700;
}
.gem-comms-chan-active-pink {
    background: alpha(#EC4899, 0.14);
    border-color: alpha(#F472B6, 0.55);
    border-bottom: 2px solid #F472B6;
    font-weight: 700;
}
.gem-comms-action-btn {
    padding: 4px 10px;
    min-height: 28px;
    border-radius: 7px;
    border: 1px solid alpha(@theme_fg_color, 0.14);
    background: alpha(@theme_fg_color, 0.045);
    background-image: none;
    box-shadow: none;
    font-size: 11.5px;
    font-weight: 600;
}
.gem-comms-action-btn:hover {
    background: alpha(@theme_fg_color, 0.11);
    border-color: alpha(@theme_fg_color, 0.28);
}
.gem-comms-mic-live {
    border-color: alpha(#60A5FA, 0.48);
    background: alpha(#3B82F6, 0.14);
}
.gem-comms-mic-muted {
    border-color: alpha(#F472B6, 0.55);
    background: alpha(#EC4899, 0.16);
}
.gem-comms-kpi-strip {
    padding: 8px 10px 4px 10px;
}
.gem-comms-deck {
    padding: 10px 12px 14px 12px;
}
.gem-comms-card {
    padding: 12px 15px;
    border-radius: 12px;
    border: 1px solid alpha(@theme_fg_color, 0.11);
    border-left: 2px solid alpha(#60A5FA, 0.72);
    background: alpha(@theme_fg_color, 0.032);
}
.gem-comms-card-pink {
    border-left: 2px solid alpha(#F472B6, 0.72);
}
.gem-comms-card-slate {
    border-left: 2px solid alpha(@theme_fg_color, 0.34);
}
.gem-comms-card-title {
    font-size: 13px;
    font-weight: 700;
}
.gem-comms-card-sub {
    font-size: 11.5px;
    opacity: 0.74;
}
.gem-comms-card-meta {
    font-family: monospace;
    font-size: 11px;
    opacity: 0.80;
}
.gem-comms-badge {
    padding: 2px 8px;
    border-radius: 6px;
    font-size: 10.5px;
    font-weight: 700;
    letter-spacing: 0.05em;
    border: 1px solid alpha(@theme_fg_color, 0.18);
    background: alpha(@theme_fg_color, 0.06);
}
.gem-comms-badge-online {
    border-color: alpha(#60A5FA, 0.48);
    background: alpha(#3B82F6, 0.16);
}
.gem-comms-badge-offline {
    border-color: alpha(#F472B6, 0.48);
    background: alpha(#EC4899, 0.14);
}
"""


def is_loopback_comms_url(url: str) -> bool:
    """Return True strictly for loopback HTTP(S) URLs permitted inside GEM Comms."""
    raw = str(url or "").strip()
    if not raw:
        return False
    try:
        parsed = urlparse(raw)
    except ValueError:
        return False
    if parsed.scheme.lower() not in ("http", "https"):
        return False
    host = (parsed.hostname or "").strip().lower()
    return host in _LOOPBACK_HOSTS


def normalize_comms_channel(channel: str | None) -> str:
    """Normalize any channel alias to one of the 3 canonical loopback channels."""
    raw = str(channel or "voice").strip().lower()
    aliases = {
        "talk": "voice",
        "mic": "voice",
        "audio": "voice",
        "whisper": "voice",
        "call": "voice",
        "facetime": "video",
        "cam": "video",
        "camera": "video",
        "webcam": "video",
        "kokoro": "studio",
        "tts": "studio",
        "synth": "studio",
        "voice_studio": "studio",
    }
    key = aliases.get(raw, raw)
    return key if key in COMMS_CHANNEL_BY_ID else "voice"


def _parse_wpctl_volume(output: str) -> tuple[float | None, bool | None]:
    """Parse `wpctl get-volume` stdout such as 'Volume: 0.53 [MUTED]'."""
    txt = str(output or "").strip()
    if not txt:
        return None, None
    m = re.search(r"Volume:\s*([0-9]+(?:\.[0-9]+)?)", txt)
    vol = round(float(m.group(1)), 3) if m else None
    muted = "[MUTED]" in txt.upper()
    return vol, muted


def probe_pipewire_audio(*, timeout: float = 0.8) -> dict[str, Any]:
    """Probe local PipeWire (or PulseAudio fallback) default mic and speaker state."""
    out: dict[str, Any] = {
        "backend": "unavailable",
        "mic_available": False,
        "mic_volume": None,
        "mic_muted": None,
        "sink_available": False,
        "sink_volume": None,
        "sink_muted": None,
    }
    wpctl = shutil.which("wpctl")
    if wpctl:
        try:
            src = subprocess.run(
                [wpctl, "get-volume", "@DEFAULT_AUDIO_SOURCE@"],
                capture_output=True,
                text=True,
                timeout=timeout,
                check=False,
            )
            snk = subprocess.run(
                [wpctl, "get-volume", "@DEFAULT_AUDIO_SINK@"],
                capture_output=True,
                text=True,
                timeout=timeout,
                check=False,
            )
            if src.returncode == 0:
                vol, muted = _parse_wpctl_volume(src.stdout)
                out["backend"] = "pipewire"
                out["mic_available"] = True
                out["mic_volume"] = vol
                out["mic_muted"] = muted
            if snk.returncode == 0:
                vol, muted = _parse_wpctl_volume(snk.stdout)
                out["backend"] = "pipewire"
                out["sink_available"] = True
                out["sink_volume"] = vol
                out["sink_muted"] = muted
            if out["backend"] == "pipewire":
                return out
        except Exception:
            pass

    pactl = shutil.which("pactl")
    if pactl:
        try:
            sm = subprocess.run(
                [pactl, "get-source-mute", "@DEFAULT_SOURCE@"],
                capture_output=True,
                text=True,
                timeout=timeout,
                check=False,
            )
            if sm.returncode == 0:
                out["backend"] = "pulseaudio"
                out["mic_available"] = True
                out["mic_muted"] = "yes" in sm.stdout.lower()
            sv = subprocess.run(
                [pactl, "get-sink-mute", "@DEFAULT_SINK@"],
                capture_output=True,
                text=True,
                timeout=timeout,
                check=False,
            )
            if sv.returncode == 0:
                out["backend"] = "pulseaudio"
                out["sink_available"] = True
                out["sink_muted"] = "yes" in sv.stdout.lower()
        except Exception:
            pass
    return out


def toggle_pipewire_mic_mute(*, timeout: float = 0.8) -> dict[str, Any]:
    """Toggle local PipeWire/PulseAudio microphone mute and return refreshed state."""
    wpctl = shutil.which("wpctl")
    toggled = False
    if wpctl:
        try:
            r = subprocess.run(
                [wpctl, "set-mute", "@DEFAULT_AUDIO_SOURCE@", "toggle"],
                capture_output=True,
                text=True,
                timeout=timeout,
                check=False,
            )
            toggled = r.returncode == 0
        except Exception:
            toggled = False
    elif shutil.which("pactl"):
        try:
            r = subprocess.run(
                [str(shutil.which("pactl")), "set-source-mute", "@DEFAULT_SOURCE@", "toggle"],
                capture_output=True,
                text=True,
                timeout=timeout,
                check=False,
            )
            toggled = r.returncode == 0
        except Exception:
            toggled = False
    audio = probe_pipewire_audio(timeout=timeout)
    return {"ok": toggled, "audio": audio}


def probe_video_devices(dev_root: str = "/dev") -> list[dict[str, Any]]:
    """Enumerate readable V4L2 camera devices under `/dev/video*`."""
    pattern = os.path.join(dev_root, "video*")
    devices: list[dict[str, Any]] = []
    for path in sorted(glob.glob(pattern)):
        name = os.path.basename(path)
        if not re.fullmatch(r"video[0-9]+", name):
            continue
        sys_name_path = Path(f"/sys/class/video4linux/{name}/name")
        label = name
        try:
            if sys_name_path.is_file():
                raw = sys_name_path.read_text(encoding="utf-8", errors="replace").strip()
                if raw:
                    label = raw
        except OSError:
            pass
        devices.append(
            {
                "device": path,
                "name": name,
                "label": label,
                "readable": bool(os.access(path, os.R_OK)),
            }
        )
    return devices


def probe_comms_status(
    *,
    channels: tuple[CommsChannelSpec, ...] = COMMS_CHANNELS,
    timeout: float = 0.65,
    probe_hardware: bool = True,
) -> dict[str, Any]:
    """Probe local loopback voice/video bridges and optional Linux audio/video hardware."""
    channel_rows: list[dict[str, Any]] = []
    online_count = 0
    for ch in channels:
        row: dict[str, Any] = {
            "id": ch.id,
            "label": ch.label,
            "port": ch.port,
            "url": ch.url,
            "role_cue": ch.role_cue,
            "online": False,
            "http_status": 0,
            "detail": "",
        }
        try:
            req = urllib.request.Request(
                ch.probe_url,
                headers={"Accept": "application/json, text/html"},
                method="GET",
            )
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                code = int(getattr(resp, "status", 200) or 200)
                body = resp.read(2048).decode("utf-8", errors="replace")
                row["http_status"] = code
                row["online"] = 200 <= code < 400
                if body.lstrip().startswith("{"):
                    try:
                        parsed = json.loads(body)
                        if isinstance(parsed, Mapping):
                            if parsed.get("whisper_model"):
                                row["detail"] = f"Whisper {parsed['whisper_model']}"
                            elif parsed.get("voice"):
                                row["detail"] = f"Voice {parsed['voice']}"
                            elif parsed.get("ok") is True:
                                row["detail"] = "HTTP 200 OK"
                    except Exception:
                        pass
                if not row["detail"] and row["online"]:
                    row["detail"] = f"HTTP {code} Loopback"
        except Exception as exc:
            row["detail"] = str(exc)[:80]
        if row["online"]:
            online_count += 1
        channel_rows.append(row)

    audio = probe_pipewire_audio() if probe_hardware else {
        "backend": "skipped",
        "mic_available": False,
        "mic_volume": None,
        "mic_muted": None,
        "sink_available": False,
        "sink_volume": None,
        "sink_muted": None,
    }
    cameras = probe_video_devices() if probe_hardware else []

    payload: dict[str, Any] = {
        "ok": online_count > 0,
        "contract": COMMS_CONTRACT,
        "transport": "loopback_http_webrtc",
        "loopback_only": True,
        "channels_online": online_count,
        "channels_total": len(channel_rows),
        "channels": channel_rows,
        "audio": audio,
        "cameras": cameras,
        "constitutional": constitutional_metadata(),
    }
    payload["receipt_sha384"] = canonical_sha384(payload)
    return payload


def start_local_comms_stack(*, bringup_bin: Path | None = None) -> dict[str, Any]:
    """Start local loopback voice/video services via `/home/cowboy/bin/talk-to-zoe` without external traffic."""
    exe = Path(bringup_bin) if bringup_bin is not None else DEFAULT_TALK_BRINGUP_BIN
    if not exe.is_file():
        return {
            "ok": False,
            "error": f"Local comms bring-up helper not found at {exe}",
            "loopback_only": True,
        }
    try:
        proc = subprocess.Popen(
            [str(exe), "--no-open-app", "--skip-live-llm"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
        return {
            "ok": True,
            "pid": int(proc.pid),
            "script": str(exe),
            "loopback_only": True,
        }
    except OSError as exc:
        return {
            "ok": False,
            "error": str(exc),
            "loopback_only": True,
        }


def _webkit2_module() -> Any | None:
    """Import WebKit2 lazily without crashing headless or minimal GTK environments."""
    try:
        import gi

        for ver in ("4.1", "4.0"):
            try:
                gi.require_version("WebKit2", ver)
                from gi.repository import WebKit2  # type: ignore[import-not-found]

                return WebKit2
            except (ImportError, ValueError):
                continue
    except Exception:
        return None
    return None


@dataclass
class CommsRoomSnapshot:
    """Compact machine-readable state snapshot exported into GEM's Spatial Scene Graph."""

    active_channel: str = "voice"
    view_mode: str = "deck"
    mounted: bool = False
    webkit_available: bool = False
    channels_online: int = 0
    channels_total: int = len(COMMS_CHANNELS)
    mic_muted: bool | None = None
    camera_count: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "contract": COMMS_CONTRACT,
            "transport": "loopback_http_webrtc",
            "loopback_only": True,
            "active_channel": self.active_channel,
            "view_mode": self.view_mode,
            "mounted": self.mounted,
            "webkit_available": self.webkit_available,
            "channels_online": self.channels_online,
            "channels_total": self.channels_total,
            "mic_muted": self.mic_muted,
            "camera_count": self.camera_count,
            "channels": [
                {
                    "id": ch.id,
                    "label": ch.label,
                    "port": ch.port,
                    "url": ch.url,
                    "role_cue": ch.role_cue,
                    "atk_name": f"gem-comms:{ch.id}",
                    "active": ch.id == self.active_channel,
                }
                for ch in COMMS_CHANNELS
            ],
            "constitutional": constitutional_metadata(),
        }


class GemCommsView:
    """Native full-panel Loopback Voice & Video Room surface embedded cleanly inside GEM."""

    def __init__(
        self,
        *,
        on_log_event: Callable[[dict[str, Any]], None] | None = None,
        on_status: Callable[[str], None] | None = None,
        on_open_external_url: Callable[[str], Any] | None = None,
        on_popout_url: Callable[[str], Any] | None = None,
        on_state_changed: Callable[[], None] | None = None,
        enable_webkit: bool = True,
        probe_fn: Callable[..., dict[str, Any]] | None = None,
        mic_toggle_fn: Callable[..., dict[str, Any]] | None = None,
    ) -> None:
        import gi

        gi.require_version("Gtk", "3.0")
        from gi.repository import GLib, Gtk, Pango  # noqa: E402

        self._Gtk = Gtk
        self._GLib = GLib
        self._Pango = Pango
        self._on_log_event = on_log_event
        self._on_status = on_status
        self._on_open_external_url = on_open_external_url
        self._on_popout_url = on_popout_url
        self._on_state_changed = on_state_changed
        self._enable_webkit = bool(enable_webkit)
        self._probe_fn = probe_fn or probe_comms_status
        self._mic_toggle_fn = mic_toggle_fn or toggle_pipewire_mic_mute

        self._active_channel = "voice"
        self._view_mode = "deck"
        self._webview: Any | None = None
        self._loaded_channel: str | None = None
        self._last_probe: dict[str, Any] = {}
        self._probe_in_flight = False
        self._last_probe_ts = 0.0
        self._destroyed = False

        self.widget = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self.widget.get_style_context().add_class("gem-comms-root")
        self.widget.connect("destroy", self._on_destroy)

        # ---- Top Single-Row Channel & Hardware Control Bar ----
        bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        bar.get_style_context().add_class("gem-comms-bar")
        self.bar = bar

        self._chan_buttons: dict[str, Any] = {}
        for ch in COMMS_CHANNELS:
            btn = Gtk.Button(label=ch.label)
            btn.set_relief(Gtk.ReliefStyle.NONE)
            btn.set_can_focus(False)
            btn.get_style_context().add_class("gem-comms-chan-btn")
            btn.set_tooltip_text(f"{ch.label} ({ch.role_cue}): {ch.description}")
            self._set_a11y(btn, f"gem-comms:{ch.id}", f"Switch Comms room to {ch.label} ({ch.role_cue})")
            btn.connect("clicked", lambda _b, cid=ch.id: self.open_channel(cid))
            bar.pack_start(btn, False, False, 0)
            self._chan_buttons[ch.id] = btn

        self.mic_btn = Gtk.Button(label="Mic --")
        self.mic_btn.set_relief(Gtk.ReliefStyle.NONE)
        self.mic_btn.set_can_focus(False)
        self.mic_btn.get_style_context().add_class("gem-comms-action-btn")
        self.mic_btn.set_tooltip_text("Toggle local PipeWire default microphone mute")
        self._set_a11y(self.mic_btn, "gem-comms:mic-toggle", "Toggle local microphone mute")
        self.mic_btn.connect("clicked", lambda *_: self.toggle_mic_async())

        self.mode_btn = Gtk.Button(label="Live")
        self.mode_btn.set_relief(Gtk.ReliefStyle.NONE)
        self.mode_btn.set_can_focus(False)
        self.mode_btn.get_style_context().add_class("gem-comms-action-btn")
        self.mode_btn.set_tooltip_text("Switch between Embedded Loopback Voice/Video Room and Control Deck")
        self._set_a11y(self.mode_btn, "gem-comms:toggle-mode", "Toggle Live Voice/Video Room vs Control Deck")
        self.mode_btn.connect("clicked", lambda *_: self.toggle_view_mode())

        self.popout_btn = Gtk.Button(label="Pop Out")
        self.popout_btn.set_relief(Gtk.ReliefStyle.NONE)
        self.popout_btn.set_can_focus(False)
        self.popout_btn.get_style_context().add_class("gem-comms-action-btn")
        self.popout_btn.set_tooltip_text("Open active loopback channel in a standalone Browser window")
        self._set_a11y(self.popout_btn, "gem-comms:popout", "Pop out current Voice/Video channel")
        self.popout_btn.connect("clicked", lambda *_: self.popout_current_channel())

        bar.pack_end(self.popout_btn, False, False, 0)
        bar.pack_end(self.mode_btn, False, False, 0)
        bar.pack_end(self.mic_btn, False, False, 0)
        self.widget.pack_start(bar, False, False, 0)

        # ---- 4-Tile Presentation Team '87 Hardware & Transport KPI Strip ----
        self.kpi_strip = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.kpi_strip.set_homogeneous(True)
        self.kpi_strip.get_style_context().add_class("gem-comms-kpi-strip")
        self._set_a11y(self.kpi_strip, "gem-comms:kpis", "Loopback transport, microphone, camera, and bridge metrics")
        self._kpi_labels: dict[str, Any] = {}
        for k_id, k_lbl, k_default in (
            ("transport", "TRANSPORT", "127.0.0.1"),
            ("mic", "MICROPHONE", "Probing..."),
            ("camera", "CAMERA", "Probing..."),
            ("bridges", "BRIDGES", "0/3 Ready"),
        ):
            kt = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
            kt.get_style_context().add_class("gem-kpi-tile")
            kl = Gtk.Label(label=k_lbl, xalign=0)
            kl.set_ellipsize(Pango.EllipsizeMode.END)
            kl.set_max_width_chars(12)
            kl.get_style_context().add_class("gem-kpi-label")
            kv = Gtk.Label(label=k_default, xalign=0)
            kv.set_ellipsize(Pango.EllipsizeMode.END)
            kv.set_max_width_chars(14)
            kv.get_style_context().add_class("gem-kpi-value")
            kt.pack_start(kl, False, False, 0)
            kt.pack_start(kv, False, False, 0)
            self.kpi_strip.pack_start(kt, True, True, 0)
            self._kpi_labels[k_id] = kv
        self.widget.pack_start(self.kpi_strip, False, False, 0)

        # ---- Viewport Stack: Lazy Loopback WebKit2GTK Room vs Native Control Deck ----
        self.stack = Gtk.Stack()
        self.stack.set_transition_type(Gtk.StackTransitionType.CROSSFADE)
        self.stack.set_transition_duration(110)

        self._live_host = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self._live_placeholder = Gtk.Label(
            label="Loopback Voice & Video Room mounts lazily on first live view (0 ms startup overhead)."
        )
        self._live_placeholder.set_halign(Gtk.Align.CENTER)
        self._live_placeholder.set_valign(Gtk.Align.CENTER)
        self._live_host.pack_start(self._live_placeholder, True, True, 0)

        self._deck_scroll = Gtk.ScrolledWindow()
        self._deck_scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self._deck_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        self._deck_box.get_style_context().add_class("gem-comms-deck")
        self._deck_scroll.add(self._deck_box)

        # Deck Header / Hardware & Loopback Policy Card
        hw_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        hw_card.get_style_context().add_class("gem-comms-card")
        hw_top = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        hw_lhs = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        hw_kicker = Gtk.Label(label="LOCAL LOOPBACK TRANSPORT  ·  FIREWALL ACTIVE", xalign=0)
        hw_kicker.set_ellipsize(Pango.EllipsizeMode.END)
        hw_kicker.set_max_width_chars(34)
        hw_kicker.get_style_context().add_class("gem-draft-kicker")
        hw_title = Gtk.Label(label="Voice & Video Control Deck", xalign=0)
        hw_title.get_style_context().add_class("gem-comms-card-title")
        hw_lhs.pack_start(hw_kicker, False, False, 0)
        hw_lhs.pack_start(hw_title, False, False, 0)

        self.refresh_btn = Gtk.Button(label="Refresh")
        self.refresh_btn.set_relief(Gtk.ReliefStyle.NONE)
        self.refresh_btn.set_can_focus(False)
        self.refresh_btn.set_valign(Gtk.Align.CENTER)
        self.refresh_btn.get_style_context().add_class("gem-comms-action-btn")
        self._set_a11y(self.refresh_btn, "gem-comms:refresh", "Probe loopback bridges, PipeWire audio, and V4L2 cameras")
        self.refresh_btn.connect("clicked", lambda *_: self.probe_async(force=True))

        self.bringup_btn = Gtk.Button(label="Start Local Stack")
        self.bringup_btn.set_relief(Gtk.ReliefStyle.NONE)
        self.bringup_btn.set_can_focus(False)
        self.bringup_btn.set_valign(Gtk.Align.CENTER)
        self.bringup_btn.get_style_context().add_class("gem-comms-action-btn")
        self.bringup_btn.set_no_show_all(True)
        self.bringup_btn.set_visible(False)
        self._set_a11y(self.bringup_btn, "gem-comms:bringup", "Start local loopback voice and video bridges")
        self.bringup_btn.connect("clicked", lambda *_: self._on_bringup_clicked())

        hw_top.pack_start(hw_lhs, True, True, 0)
        hw_top.pack_end(self.refresh_btn, False, False, 0)
        hw_top.pack_end(self.bringup_btn, False, False, 0)
        hw_card.pack_start(hw_top, False, False, 0)

        self._hw_summary_lbl = Gtk.Label(
            label="Standard local HTTP / WebRTC / PipeWire / V4L2 room. Media permissions are strictly gated to 127.0.0.1.",
            xalign=0,
        )
        self._hw_summary_lbl.set_line_wrap(True)
        self._hw_summary_lbl.set_max_width_chars(48)
        self._hw_summary_lbl.get_style_context().add_class("gem-comms-card-sub")
        hw_card.pack_start(self._hw_summary_lbl, False, False, 0)

        self._hw_devices_lbl = Gtk.Label(label="Devices: probing PipeWire and /dev/video*...", xalign=0)
        self._hw_devices_lbl.set_ellipsize(Pango.EllipsizeMode.END)
        self._hw_devices_lbl.set_max_width_chars(48)
        self._hw_devices_lbl.get_style_context().add_class("gem-comms-card-meta")
        hw_card.pack_start(self._hw_devices_lbl, False, False, 0)
        self._deck_box.pack_start(hw_card, False, False, 0)

        # Channel Cards container (3 grounded bridges: Voice :8767, Video :8769, Studio :8766)
        self._cards_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self._deck_box.pack_start(self._cards_box, False, False, 0)

        self.stack.add_named(self._live_host, "live")
        self.stack.add_named(self._deck_scroll, "deck")
        self.stack.set_visible_child_name("deck")
        self.widget.pack_start(self.stack, True, True, 0)

        self._sync_channel_buttons()
        self._render_channel_cards({})

    def _on_destroy(self, *_args: Any) -> None:
        self._destroyed = True

    @staticmethod
    def _set_a11y(widget: Any, name: str, description: str) -> None:
        try:
            acc = widget.get_accessible()
            if acc is not None:
                acc.set_name(name)
                acc.set_description(description)
        except Exception:
            pass

    def _emit_event(self, phase: str, details: Mapping[str, Any]) -> None:
        if self._on_log_event is None:
            return
        try:
            payload = {
                "phase": phase,
                "model": "gem-comms-room",
                "action": "OK",
                "comms_channel": self._active_channel,
                "loopback_only": True,
                **dict(details),
            }
            payload["receipt_sha384"] = canonical_sha384(payload)
            self._on_log_event(payload)
        except Exception:
            pass

    def _notify_state(self) -> None:
        if self._on_state_changed is not None:
            try:
                self._on_state_changed()
            except Exception:
                pass

    def _sync_channel_buttons(self) -> None:
        for cid, btn in self._chan_buttons.items():
            sc = btn.get_style_context()
            sc.remove_class("gem-comms-chan-active-blue")
            sc.remove_class("gem-comms-chan-active-pink")
            if cid == self._active_channel:
                ch = COMMS_CHANNEL_BY_ID[cid]
                sc.add_class("gem-comms-chan-active-pink" if ch.accent == "pink" else "gem-comms-chan-active-blue")

    def _ensure_webview(self) -> bool:
        """Lazily construct a loopback-locked WebKit2.WebView with media-stream permissions."""
        if self._webview is not None:
            return True
        if not self._enable_webkit:
            return False
        WK = _webkit2_module()
        if WK is None:
            return False
        try:
            ctx = WK.WebContext.new_ephemeral()
            wv = WK.WebView.new_with_context(ctx)
            settings = wv.get_settings()
            if hasattr(settings, "set_enable_javascript"):
                settings.set_enable_javascript(True)
            if hasattr(settings, "set_enable_media_stream"):
                settings.set_enable_media_stream(True)
            if hasattr(settings, "set_enable_webaudio"):
                settings.set_enable_webaudio(True)
            if hasattr(settings, "set_enable_mediasource"):
                settings.set_enable_mediasource(True)
            if hasattr(settings, "set_enable_developer_extras"):
                settings.set_enable_developer_extras(False)
            if hasattr(settings, "set_allow_file_access_from_file_urls"):
                settings.set_allow_file_access_from_file_urls(False)
            if hasattr(settings, "set_allow_universal_access_from_file_urls"):
                settings.set_allow_universal_access_from_file_urls(False)
            wv.connect("decide-policy", self._on_decide_policy, WK)
            wv.connect("permission-request", self._on_permission_request, WK)
            self._set_a11y(wv, "gem-comms:viewport", "Loopback-locked GEM Voice and Video Room viewport")
            for child in list(self._live_host.get_children()):
                self._live_host.remove(child)
            self._live_host.pack_start(wv, True, True, 0)
            self._live_host.show_all()
            self._webview = wv
            self._emit_event("COMMS_VIEWPORT_MOUNTED", {"webkit": True, "channel": self._active_channel})
            return True
        except Exception:
            self._webview = None
            return False

    def _on_permission_request(self, wv: Any, request: Any, WK: Any) -> bool:
        """Sister Mono Media Gate: grant mic/camera access strictly to loopback origins only."""
        try:
            uri = str(wv.get_uri() or "")
            allowed_types = tuple(
                cls
                for cls in (
                    getattr(WK, "UserMediaPermissionRequest", None),
                    getattr(WK, "DeviceInfoPermissionRequest", None),
                )
                if cls is not None
            )
            if is_loopback_comms_url(uri) and allowed_types and isinstance(request, allowed_types):
                request.allow()
                self._emit_event("COMMS_MEDIA_GRANTED", {"uri": uri, "loopback_only": True})
                return True
        except Exception:
            pass
        try:
            request.deny()
        except Exception:
            pass
        return True

    def _on_decide_policy(self, _wv: Any, decision: Any, decision_type: Any, WK: Any) -> bool:
        """Sister Mono Loopback Firewall: block any non-loopback navigation inside Comms."""
        if decision_type not in (WK.PolicyDecisionType.NAVIGATION_ACTION, WK.PolicyDecisionType.NEW_WINDOW_ACTION):
            return False
        try:
            nav = decision.get_navigation_action()
            req = nav.get_request() if nav is not None else None
            uri = str(req.get_uri() or "") if req is not None else ""
        except Exception:
            uri = ""
        if not uri or uri.startswith("about:") or is_loopback_comms_url(uri):
            if decision_type == WK.PolicyDecisionType.NEW_WINDOW_ACTION and is_loopback_comms_url(uri):
                decision.ignore()
                if self._on_popout_url is not None:
                    self._on_popout_url(uri)
                return True
            return False
        decision.ignore()
        if self._on_open_external_url is not None:
            self._on_open_external_url(uri)
        if self._on_status is not None:
            self._on_status(f"Loopback firewall routed external URL to isolated Browser: {uri}")
        return True

    def open_channel(self, channel: str = "voice", *, show_live: bool = True) -> dict[str, Any]:
        """Select a local loopback voice/video channel and optionally mount the live room."""
        cid = normalize_comms_channel(channel)
        ch = COMMS_CHANNEL_BY_ID[cid]
        self._active_channel = cid
        self._sync_channel_buttons()

        mounted_live = False
        if show_live and self._ensure_webview():
            mounted_live = True
            self._view_mode = "live"
            self.stack.set_visible_child_name("live")
            self.mode_btn.set_label("Deck")
            if self._loaded_channel != cid:
                self._loaded_channel = cid
                try:
                    self._webview.load_uri(ch.url)
                except Exception:
                    pass
        else:
            self._view_mode = "deck"
            self.stack.set_visible_child_name("deck")
            self.mode_btn.set_label("Live")

        self.probe_async(force=False)
        self._emit_event("COMMS_CHANNEL_OPENED", {"channel": cid, "url": ch.url, "mounted_live": mounted_live})
        if self._on_status is not None:
            self._on_status(f"Comms -> {ch.label} ({ch.role_cue})")
        self._notify_state()
        return self.snapshot().to_dict()

    def toggle_view_mode(self, mode: str | None = None) -> str:
        """Toggle cleanly between Embedded Loopback Live Room and Native GTK Control Deck."""
        want = str(mode or ("deck" if self._view_mode == "live" else "live")).strip().lower()
        if want == "live" and self._ensure_webview():
            self._view_mode = "live"
            self.stack.set_visible_child_name("live")
            self.mode_btn.set_label("Deck")
            if self._loaded_channel != self._active_channel:
                ch = COMMS_CHANNEL_BY_ID[self._active_channel]
                self._loaded_channel = self._active_channel
                try:
                    self._webview.load_uri(ch.url)
                except Exception:
                    pass
        else:
            self._view_mode = "deck"
            self.stack.set_visible_child_name("deck")
            self.mode_btn.set_label("Live")
            self.probe_async(force=True)
        self._notify_state()
        return self._view_mode

    def popout_current_channel(self) -> str:
        """Open the active loopback channel URL in GEM's standalone Browser window."""
        ch = COMMS_CHANNEL_BY_ID[self._active_channel]
        if self._on_popout_url is not None:
            self._on_popout_url(ch.url)
        elif self._on_open_external_url is not None:
            self._on_open_external_url(ch.url)
        self._emit_event("COMMS_POPOUT", {"channel": ch.id, "url": ch.url})
        return ch.url

    def toggle_mic_async(self) -> None:
        """Toggle PipeWire microphone mute off the GTK main thread."""
        def _worker() -> None:
            res = self._mic_toggle_fn()
            if not self._destroyed:
                self._GLib.idle_add(self._apply_mic_result, res)

        threading.Thread(target=_worker, name="gem-comms-mic", daemon=True).start()

    def _apply_mic_result(self, res: Mapping[str, Any]) -> bool:
        if self._destroyed:
            return False
        audio = dict(res.get("audio") or {})
        if isinstance(self._last_probe, dict):
            self._last_probe["audio"] = audio
        self._apply_audio_ui(audio)
        self._emit_event("COMMS_MIC_TOGGLED", {"ok": bool(res.get("ok")), "mic_muted": audio.get("mic_muted")})
        if self._on_status is not None:
            m_txt = "MUTED" if audio.get("mic_muted") else "LIVE"
            self._on_status(f"PipeWire microphone -> {m_txt}")
        self._notify_state()
        return False

    def _on_bringup_clicked(self) -> None:
        res = start_local_comms_stack()
        if res.get("ok"):
            if self._on_status is not None:
                self._on_status(f"Starting local loopback comms stack (PID {res.get('pid')})...")
            self._emit_event("COMMS_STACK_BRINGUP", {"pid": res.get("pid")})
            self._GLib.timeout_add(2200, lambda: (self.probe_async(force=True), False)[1])
        elif self._on_status is not None:
            self._on_status(str(res.get("error") or "Unable to start local comms stack"))

    def probe_async(self, *, force: bool = False) -> None:
        """Probe local bridges and Linux audio/video devices off the GTK main thread."""
        now = time.monotonic()
        if self._probe_in_flight:
            return
        if not force and (now - self._last_probe_ts) < 3.0 and self._last_probe:
            return
        self._probe_in_flight = True

        def _worker() -> None:
            try:
                data = self._probe_fn()
            except Exception as exc:
                data = {
                    "ok": False,
                    "channels_online": 0,
                    "channels_total": len(COMMS_CHANNELS),
                    "channels": [],
                    "audio": {},
                    "cameras": [],
                    "error": str(exc),
                }
            if not self._destroyed:
                self._GLib.idle_add(self._apply_probe_result, data)

        threading.Thread(target=_worker, name="gem-comms-probe", daemon=True).start()

    def _apply_audio_ui(self, audio: Mapping[str, Any]) -> None:
        avail = bool(audio.get("mic_available"))
        muted = audio.get("mic_muted")
        vol = audio.get("mic_volume")
        sc = self.mic_btn.get_style_context()
        sc.remove_class("gem-comms-mic-live")
        sc.remove_class("gem-comms-mic-muted")
        if avail:
            pct = f"{int(round(float(vol) * 100))}%" if isinstance(vol, (int, float)) else ""
            if muted:
                self.mic_btn.set_label("Mic MUTED")
                sc.add_class("gem-comms-mic-muted")
                self._kpi_labels["mic"].set_text(f"MUTED {pct}".strip())
            else:
                self.mic_btn.set_label(f"Mic {pct or 'LIVE'}")
                sc.add_class("gem-comms-mic-live")
                self._kpi_labels["mic"].set_text(f"LIVE {pct}".strip())
        else:
            self.mic_btn.set_label("Mic N/A")
            self._kpi_labels["mic"].set_text("Unavailable")

    def _apply_probe_result(self, data: Mapping[str, Any]) -> bool:
        self._probe_in_flight = False
        self._last_probe_ts = time.monotonic()
        if self._destroyed:
            return False
        self._last_probe = dict(data or {})
        online = int(data.get("channels_online") or 0)
        total = int(data.get("channels_total") or len(COMMS_CHANNELS))
        self._kpi_labels["bridges"].set_text(f"{online}/{total} Online")

        audio = dict(data.get("audio") or {})
        self._apply_audio_ui(audio)

        cams = list(data.get("cameras") or [])
        readable_cams = [c for c in cams if c.get("readable")]
        if readable_cams:
            first_lbl = str(readable_cams[0].get("name") or "video0")
            self._kpi_labels["camera"].set_text(f"{len(readable_cams)} V4L2 ({first_lbl})")
        elif cams:
            self._kpi_labels["camera"].set_text(f"{len(cams)} locked")
        else:
            self._kpi_labels["camera"].set_text("No V4L2")

        cam_names = ", ".join(f"{c.get('device')} ({c.get('label')})" for c in cams[:2]) or "none detected"
        backend = str(audio.get("backend") or "unavailable")
        sink_v = audio.get("sink_volume")
        sink_s = f"{int(round(float(sink_v) * 100))}%" if isinstance(sink_v, (int, float)) else "--"
        self._hw_devices_lbl.set_text(f"Audio: {backend} (speaker {sink_s})  |  Video: {cam_names}")
        self.bringup_btn.set_visible(online < total and DEFAULT_TALK_BRINGUP_BIN.is_file())
        self._render_channel_cards(data)
        self._notify_state()
        return False

    def _render_channel_cards(self, data: Mapping[str, Any]) -> None:
        Gtk = self._Gtk
        for child in list(self._cards_box.get_children()):
            self._cards_box.remove(child)
        by_id = {str(r.get("id")): r for r in (data.get("channels") or []) if isinstance(r, Mapping)}
        for ch in COMMS_CHANNELS:
            info = by_id.get(ch.id, {})
            online = bool(info.get("online"))
            detail = str(info.get("detail") or ("Loopback ready" if online else "Not probed yet"))

            card = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
            card.get_style_context().add_class("gem-comms-card")
            if ch.accent == "pink":
                card.get_style_context().add_class("gem-comms-card-pink")

            lhs = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
            top = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            title = Gtk.Label(label=f"{ch.label}  ·  127.0.0.1:{ch.port}", xalign=0)
            title.get_style_context().add_class("gem-comms-card-title")
            badge = Gtk.Label(label="ONLINE" if online else "STANDBY", xalign=0.5)
            badge.get_style_context().add_class("gem-comms-badge")
            badge.get_style_context().add_class("gem-comms-badge-online" if online else "gem-comms-badge-offline")
            top.pack_start(title, False, False, 0)
            top.pack_start(badge, False, False, 0)

            desc = Gtk.Label(label=ch.description, xalign=0)
            desc.set_line_wrap(True)
            desc.set_max_width_chars(42)
            desc.get_style_context().add_class("gem-comms-card-sub")

            meta = Gtk.Label(label=f"{ch.role_cue}  |  {detail}", xalign=0)
            meta.set_ellipsize(self._Pango.EllipsizeMode.END)
            meta.set_max_width_chars(40)
            meta.get_style_context().add_class("gem-comms-card-meta")

            lhs.pack_start(top, False, False, 0)
            lhs.pack_start(desc, False, False, 0)
            lhs.pack_start(meta, False, False, 0)

            rhs = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
            rhs.set_valign(Gtk.Align.CENTER)
            open_btn = Gtk.Button(label="Open Live")
            open_btn.set_relief(Gtk.ReliefStyle.NONE)
            open_btn.set_can_focus(False)
            open_btn.get_style_context().add_class("gem-comms-action-btn")
            open_btn.connect("clicked", lambda _b, cid=ch.id: self.open_channel(cid, show_live=True))
            rhs.pack_start(open_btn, False, False, 0)

            card.pack_start(lhs, True, True, 0)
            card.pack_end(rhs, False, False, 0)
            self._cards_box.pack_start(card, False, False, 0)
        self._cards_box.show_all()

    def snapshot(self) -> CommsRoomSnapshot:
        """Return compact machine-readable state for GEM's AI Spatial Scene Graph."""
        audio = self._last_probe.get("audio") if isinstance(self._last_probe, Mapping) else {}
        cams = self._last_probe.get("cameras") if isinstance(self._last_probe, Mapping) else []
        return CommsRoomSnapshot(
            active_channel=self._active_channel,
            view_mode=self._view_mode,
            mounted=self._webview is not None,
            webkit_available=_webkit2_module() is not None,
            channels_online=int(self._last_probe.get("channels_online") or 0) if isinstance(self._last_probe, Mapping) else 0,
            channels_total=len(COMMS_CHANNELS),
            mic_muted=audio.get("mic_muted") if isinstance(audio, Mapping) else None,
            camera_count=len(cams) if isinstance(cams, list) else 0,
        )
