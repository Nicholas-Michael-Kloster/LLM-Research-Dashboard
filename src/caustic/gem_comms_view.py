"""AI-Native Synchronous Multimodal Voice & Video Cockpit for GEM (`GemCommsView` v2.0).

Built from scratch for both AI-agent programmatic/visual operation and human real-time
co-piloting over strictly grounded local loopback transport:

  1. Halbwachs 4-State Synchronous Turn Automaton (`CommsTurnAutomaton`):
       S0_IDLE -> S1_LISTEN -> S2_THINK -> S3_SPEAK -> S0_IDLE
       with O(1) unconditional `PREEMPT?` barge-in from any active state back to `S0_IDLE`
       (cancelling live audio playback or mic capture immediately) and delayed `pre(state)`.
  2. Pure-Cairo Presentation Team '87 Optical Signal Strip (`CommsAutomatonCanvas`):
       Renders the symmetric 4-state Mealy diagram, live PCM RMS waveform bars extracted
       from real WAV audio frames, and live Kloster `A_tau(p)` / `Phi_4(p)` / `K_band` metrics.
  3. Zero-DOM AI-Native Cockpit (Default `"cockpit"` Mode):
       - Structured SHA-384 Turn Ledger (Human / AI / System rows with epistemic telemetry).
       - Direct Loopback Talk (`:8767/api/talk`), Direct Kokoro Speak (`:8766/api/perform`),
         and Push-to-Talk PipeWire Mic Record (`pw-record` -> `:8767/api/listen` Whisper ASR).
       - Deterministic 0-Token AI Packet (`export_ai_packet()`) + 1-click Copy AI Packet.
       - Full AT-SPI (`ATK`) ID map (`gem-comms:*`) across every interactive control.
  4. Loopback-Locked Web Live (`"live"`) & Hardware Deck (`"deck"`) Modes:
       - Lazy O(0)-boot WebKit2GTK mounting for Voice (`:8767`), Video (`:8769`), Studio (`:8766`).
       - Sister Mono Origin-Pinned Media & Navigation Firewall (`127.0.0.1` / `localhost` / `[::1]`
         ONLY for `UserMediaPermissionRequest` and `DeviceInfoPermissionRequest`).
       - Real PipeWire (`wpctl` / `pactl`) mute + volume and V4L2 (`/dev/video*`) inventory.
  5. Theme-Neutral CSS: zero `background-color`, zero hardcoded dark hexes, zero U+2014 dashes.

Axiom: measurement != evidence != belief update != action
"""
from __future__ import annotations

from dataclasses import dataclass, field
import glob
import io
import json
import math
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import tempfile
import threading
import time
from typing import Any, Callable, Mapping
from urllib.parse import urljoin, urlparse
import urllib.request
import wave

import cairo

from .ccpm_kernel import canonical_sha384, constitutional_metadata

COMMS_CONTRACT: str = "gem-comms-room/v2.0"
DEFAULT_TALK_BRINGUP_BIN: Path = Path.home() / "bin" / "talk-to-zoe"
_LOOPBACK_HOSTS: frozenset[str] = frozenset({"127.0.0.1", "localhost", "::1", "[::1]"})

AUTOMATON_STATES: tuple[str, ...] = ("S0_IDLE", "S1_LISTEN", "S2_THINK", "S3_SPEAK")
AUTOMATON_LABELS: dict[str, str] = {
    "S0_IDLE": "IDLE",
    "S1_LISTEN": "LISTEN",
    "S2_THINK": "THINK",
    "S3_SPEAK": "SPEAK",
}
DEFAULT_VOICES: tuple[str, ...] = ("zoe1-neural", "zoe", "zoe-native", "zoe-body", "zoe-chip")


@dataclass(frozen=True)
class CommsChannelSpec:
    """Declarative specification for one local loopback audio/video bridge."""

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
        description="Loopback voice turn bridge over local Whisper ASR, 17-Eq telemetry, and PipeWire audio.",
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
    padding: 5px 11px;
    min-height: 29px;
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
.gem-comms-primary-btn {
    padding: 5px 13px;
    min-height: 30px;
    border-radius: 8px;
    border: 1px solid alpha(#60A5FA, 0.58);
    background: alpha(#3B82F6, 0.18);
    background-image: none;
    box-shadow: none;
    font-size: 12px;
    font-weight: 700;
}
.gem-comms-primary-btn:hover {
    background: alpha(#3B82F6, 0.28);
    border-color: #60A5FA;
}
.gem-comms-preempt-btn {
    padding: 4px 10px;
    min-height: 28px;
    border-radius: 7px;
    border: 1px solid alpha(#F472B6, 0.52);
    background: alpha(#EC4899, 0.14);
    background-image: none;
    box-shadow: none;
    font-size: 11.5px;
    font-weight: 700;
}
.gem-comms-preempt-btn:hover {
    background: alpha(#EC4899, 0.24);
    border-color: #F472B6;
}
.gem-comms-mic-live {
    border-color: alpha(#60A5FA, 0.48);
    background: alpha(#3B82F6, 0.14);
}
.gem-comms-mic-muted {
    border-color: alpha(#F472B6, 0.55);
    background: alpha(#EC4899, 0.16);
}
.gem-comms-signal-frame {
    margin: 8px 10px 4px 10px;
    padding: 4px 6px;
    border-radius: 12px;
    border: 1px solid alpha(@theme_fg_color, 0.11);
    border-left: 2px solid alpha(#60A5FA, 0.72);
    background: alpha(@theme_fg_color, 0.025);
}
.gem-comms-kpi-strip {
    padding: 4px 10px 4px 10px;
}
.gem-comms-deck {
    padding: 8px 10px 12px 10px;
}
.gem-comms-card {
    padding: 11px 14px;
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
.gem-comms-turn-row {
    padding: 9px 12px;
    border-radius: 10px;
    border: 1px solid alpha(@theme_fg_color, 0.10);
    border-left: 2px solid alpha(#60A5FA, 0.65);
    background: alpha(@theme_fg_color, 0.028);
}
.gem-comms-turn-ai {
    border-left: 2px solid alpha(#F472B6, 0.72);
}
.gem-comms-turn-sys {
    border-left: 2px solid alpha(@theme_fg_color, 0.34);
}
.gem-comms-card-title {
    font-size: 13px;
    font-weight: 700;
}
.gem-comms-card-sub {
    font-size: 11.5px;
    opacity: 0.76;
}
.gem-comms-card-meta {
    font-family: monospace;
    font-size: 10.5px;
    opacity: 0.76;
}
.gem-comms-badge {
    padding: 2px 7px;
    border-radius: 6px;
    font-size: 10px;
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
.gem-comms-composer {
    padding: 8px 10px 10px 10px;
    border-top: 1px solid alpha(@theme_fg_color, 0.11);
    background: alpha(@theme_fg_color, 0.025);
}
.gem-comms-entry {
    border-radius: 9px;
    padding: 6px 10px;
    min-height: 32px;
    border: 1px solid alpha(@theme_fg_color, 0.14);
    background: alpha(@theme_fg_color, 0.05);
    background-image: none;
    box-shadow: none;
}
.gem-comms-entry:focus {
    border-color: alpha(#60A5FA, 0.62);
}
"""


# ---------------------------------------------------------------------------
# Pure-Python Halbwachs 4-State Synchronous Turn Automaton & Signal Helpers
# ---------------------------------------------------------------------------

class CommsTurnAutomaton:
    """Loop-free Halbwachs Mealy turn controller for AI-native voice/video turns.

    States: S0_IDLE, S1_LISTEN, S2_THINK, S3_SPEAK
    Signals: MIC_RECORD, PROMPT_SUBMIT, TRANSCRIPT_READY, REPLY_READY,
             AUDIO_START, AUDIO_DONE, PREEMPT, ERROR
    Invariant: `PREEMPT` unconditionally resets any state to `S0_IDLE` in O(1).
    """

    def __init__(self) -> None:
        self.state: str = "S0_IDLE"
        self.prev_state: str = "S0_IDLE"
        self.tick: int = 0
        self.preempt_count: int = 0
        self.last_signal: str = "INIT"
        self.last_transition_ts: float = time.time()

    def allowed_signals(self) -> tuple[str, ...]:
        if self.state == "S0_IDLE":
            return ("MIC_RECORD", "PROMPT_SUBMIT", "AUDIO_START")
        if self.state == "S1_LISTEN":
            return ("TRANSCRIPT_READY", "PREEMPT", "ERROR")
        if self.state == "S2_THINK":
            return ("REPLY_READY", "AUDIO_START", "PREEMPT", "ERROR")
        return ("AUDIO_DONE", "PREEMPT", "ERROR")

    def step(self, signal: str) -> dict[str, Any]:
        sig = str(signal or "").strip().upper()
        pre = self.state
        nxt = pre
        if sig == "PREEMPT":
            nxt = "S0_IDLE"
            if pre != "S0_IDLE":
                self.preempt_count += 1
        elif sig == "ERROR":
            nxt = "S0_IDLE"
        elif sig == "MIC_RECORD" and pre == "S0_IDLE":
            nxt = "S1_LISTEN"
        elif sig == "TRANSCRIPT_READY" and pre == "S1_LISTEN":
            nxt = "S2_THINK"
        elif sig == "PROMPT_SUBMIT" and pre in ("S0_IDLE", "S1_LISTEN"):
            nxt = "S2_THINK"
        elif sig == "AUDIO_START" and pre in ("S0_IDLE", "S2_THINK"):
            nxt = "S3_SPEAK"
        elif sig == "REPLY_READY" and pre == "S2_THINK":
            nxt = "S0_IDLE"
        elif sig == "AUDIO_DONE" and pre == "S3_SPEAK":
            nxt = "S0_IDLE"

        self.prev_state = pre
        self.state = nxt
        self.tick += 1
        self.last_signal = sig
        self.last_transition_ts = time.time()
        return self.to_dict()

    def to_dict(self) -> dict[str, Any]:
        return {
            "state": self.state,
            "label": AUTOMATON_LABELS.get(self.state, self.state),
            "prev_state": self.prev_state,
            "tick": self.tick,
            "preempt_count": self.preempt_count,
            "last_signal": self.last_signal,
            "allowed_signals": list(self.allowed_signals()),
            "preemptible": self.state != "S0_IDLE",
        }


@dataclass
class CommsTurnRecord:
    """One structured, SHA-384 sealed multimodal conversation turn."""

    seq: int
    role: str  # "HUMAN" | "AI" | "SYSTEM"
    text: str
    mode: str = "talk"
    voice: str = "zoe1-neural"
    a_tau: int | None = None
    phi_4: float | None = None
    k_band: float | None = None
    equations_wired: int = 0
    latency_ms: int = 0
    audio_url: str = ""
    ts: float = field(default_factory=time.time)
    receipt_sha384: str = ""

    def __post_init__(self) -> None:
        if not self.receipt_sha384:
            self.receipt_sha384 = canonical_sha384({
                "seq": self.seq,
                "role": self.role,
                "text": self.text,
                "mode": self.mode,
                "voice": self.voice,
                "a_tau": self.a_tau,
                "phi_4": self.phi_4,
                "k_band": self.k_band,
                "latency_ms": self.latency_ms,
            })

    def to_dict(self) -> dict[str, Any]:
        return {
            "seq": self.seq,
            "role": self.role,
            "text": self.text,
            "mode": self.mode,
            "voice": self.voice,
            "a_tau": self.a_tau,
            "phi_4": self.phi_4,
            "k_band": self.k_band,
            "equations_wired": self.equations_wired,
            "latency_ms": self.latency_ms,
            "audio_url": self.audio_url,
            "ts": round(self.ts, 3),
            "receipt_sha384": self.receipt_sha384,
        }


def extract_wav_envelope(wav_bytes: bytes, *, bars: int = 24) -> list[float]:
    """Extract normalized [0.08, 1.0] RMS energy bars directly from real PCM WAV frames."""
    n_bars = max(4, min(64, int(bars)))
    if not wav_bytes:
        return [0.12] * n_bars
    try:
        with wave.open(io.BytesIO(wav_bytes), "rb") as wf:
            sampwidth = wf.getsampwidth()
            n_frames = wf.getnframes()
            n_ch = max(1, wf.getnchannels())
            if sampwidth != 2 or n_frames <= 0:
                return [0.15] * n_bars
            raw = wf.readframes(min(n_frames, 24000 * 30))
        total_samples = len(raw) // 2
        if total_samples < n_bars:
            return [0.15] * n_bars
        samples = struct.unpack(f"<{total_samples}h", raw[: total_samples * 2])
        mono = samples[::n_ch] if n_ch > 1 else samples
        chunk = max(1, len(mono) // n_bars)
        rms_vals: list[float] = []
        for idx in range(n_bars):
            seg = mono[idx * chunk : (idx + 1) * chunk]
            if not seg:
                rms_vals.append(0.0)
                continue
            stride = max(1, len(seg) // 128)
            sub = seg[::stride]
            mean_sq = sum(v * v for v in sub) / max(1, len(sub))
            rms_vals.append(math.sqrt(mean_sq) / 32768.0)
        peak = max(rms_vals) if rms_vals else 0.0
        if peak <= 1e-6:
            return [0.12] * n_bars
        return [round(max(0.08, min(1.0, v / peak)), 3) for v in rms_vals]
    except Exception:
        return [0.14] * n_bars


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


def _loopback_post_json(url: str, body: Mapping[str, Any], *, timeout: float = 45.0) -> dict[str, Any]:
    """POST JSON strictly to a loopback endpoint and return parsed JSON object."""
    if not is_loopback_comms_url(url):
        raise ValueError(f"Blocked non-loopback comms endpoint: {url}")
    data = json.dumps(dict(body)).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=data,
        headers={"Content-Type": "application/json", "Accept": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read().decode("utf-8", errors="replace")
    parsed = json.loads(raw)
    return dict(parsed) if isinstance(parsed, Mapping) else {"ok": False, "raw": raw}


def dispatch_loopback_talk(
    text: str,
    *,
    voice: str = "zoe1-neural",
    gear: str = "gear2",
    direct_speak: bool = False,
    timeout: float = 45.0,
) -> dict[str, Any]:
    """Execute one loopback voice turn via `:8767/api/talk` or direct TTS via `:8766/api/perform`."""
    clean = str(text or "").strip()
    if not clean:
        return {"ok": False, "error": "Empty prompt text"}
    t0 = time.monotonic()
    if direct_speak:
        url = "http://127.0.0.1:8766/api/perform"
        res = _loopback_post_json(
            url,
            {"voice": str(voice or "zoe1-neural"), "text": clean, "respond": False},
            timeout=timeout,
        )
        audio_rel = str(res.get("audio_url") or "").strip()
        audio_full = urljoin("http://127.0.0.1:8766/", audio_rel) if audio_rel else ""
        if audio_full and not is_loopback_comms_url(audio_full):
            audio_full = ""
        return {
            "ok": True,
            "mode": "direct_speak",
            "reply": clean,
            "voice": str(res.get("voice") or voice),
            "audio_url": audio_full,
            "a_tau": 1,
            "phi_4": 1.0,
            "k_band": None,
            "equations_wired": 0,
            "latency_ms": int(round((time.monotonic() - t0) * 1000)),
        }

    url = "http://127.0.0.1:8767/api/talk"
    res = _loopback_post_json(
        url,
        {"text": clean, "voice": str(voice or "zoe1-neural"), "gear": str(gear or "gear2"), "spatial_3d": False},
        timeout=timeout,
    )
    audio_rel = str(res.get("audio_url") or "").strip()
    audio_full = urljoin("http://127.0.0.1:8766/", audio_rel) if audio_rel.startswith("/") else audio_rel
    if audio_full and not is_loopback_comms_url(audio_full):
        audio_full = ""
    meta = res.get("metacognition") if isinstance(res.get("metacognition"), Mapping) else {}
    kkt = res.get("bandpass_kkt") if isinstance(res.get("bandpass_kkt"), Mapping) else {}
    a_tau_val = meta.get("a_tau")
    phi4_val = meta.get("phi_4", meta.get("m4_quartic"))
    k_band_val = kkt.get("k_band")
    return {
        "ok": bool(res.get("ok", True)),
        "mode": str(res.get("mode") or "talk_8767"),
        "reply": str(res.get("reply") or res.get("spoken_reply") or ""),
        "voice": str(res.get("voice") or voice),
        "audio_url": audio_full,
        "a_tau": int(a_tau_val) if isinstance(a_tau_val, (int, float)) else None,
        "phi_4": round(float(phi4_val), 3) if isinstance(phi4_val, (int, float)) else None,
        "k_band": round(float(k_band_val), 3) if isinstance(k_band_val, (int, float)) else None,
        "equations_wired": int(res.get("equations_wired") or 0),
        "latency_ms": int(round((time.monotonic() - t0) * 1000)),
    }


def transcribe_loopback_wav(wav_bytes: bytes, *, timeout: float = 20.0) -> dict[str, Any]:
    """Send raw local WAV bytes to loopback Whisper ASR (`:8767/api/listen`)."""
    url = "http://127.0.0.1:8767/api/listen"
    if not wav_bytes:
        return {"ok": False, "text": "", "error": "No audio bytes captured"}
    req = urllib.request.Request(
        url,
        data=wav_bytes,
        headers={"Content-Type": "audio/wav", "Accept": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read().decode("utf-8", errors="replace")
    parsed = json.loads(raw)
    if isinstance(parsed, Mapping):
        txt = str(parsed.get("text") or parsed.get("transcript") or "").strip()
        return {"ok": bool(txt), "text": txt, "raw": dict(parsed)}
    return {"ok": False, "text": "", "error": "Invalid Whisper response"}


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


# ---------------------------------------------------------------------------
# Pure-Cairo Presentation Team '87 Halbwachs Automaton & Signal Strip
# ---------------------------------------------------------------------------

def render_comms_automaton_strip(
    cr: cairo.Context,
    w: float,
    h: float,
    *,
    state: str = "S0_IDLE",
    envelope: list[float] | None = None,
    a_tau: int | None = None,
    phi_4: float | None = None,
    k_band: float | None = None,
    latency_ms: int = 0,
    preempt_count: int = 0,
    theme: Mapping[str, tuple[float, float, float]] | None = None,
) -> None:
    """Render Halbwachs 4-state synchronous turn diagram + live RMS waveform bars in Cairo."""
    if w <= 12 or h <= 12:
        return
    th = theme or {}
    ink = th.get("ink", (0.91, 0.93, 0.96))
    muted = th.get("muted", (0.56, 0.60, 0.68))
    blue = (0.376, 0.647, 0.980)   # #60A5FA
    pink = (0.957, 0.447, 0.714)   # #F472B6

    # Split canvas symmetrically: Left 56% Halbwachs 4-state Mealy diagram, Right 44% Optical Signal Bars
    split_x = max(210.0, w * 0.56)
    cr.set_source_rgba(*ink, 0.10)
    cr.set_line_width(1.0)
    cr.move_to(split_x, 8.0)
    cr.line_to(split_x, h - 8.0)
    cr.stroke()

    # Left: 4 symmetric circles IDLE -> LISTEN -> THINK -> SPEAK
    cr.select_font_face("monospace", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
    cr.set_font_size(8.8)
    cr.set_source_rgba(*muted, 0.85)
    cr.move_to(8.0, 12.0)
    cr.show_text(f"HALBWACHS TURN AUTOMATON  ·  PREEMPTS={preempt_count}")

    cy = h * 0.52
    r = min(13.5, max(9.5, (h - 32.0) * 0.34))
    pad_l = 24.0
    pad_r = 22.0
    span_x = max(80.0, split_x - pad_l - pad_r)
    xs = [pad_l + span_x * i / 3.0 for i in range(4)]

    # Forward arrows between adjacent circles
    for i in range(3):
        x0 = xs[i] + r + 2.0
        x1 = xs[i + 1] - r - 3.0
        if x1 > x0 + 4.0:
            cr.set_source_rgba(*ink, 0.28)
            cr.set_line_width(1.0)
            cr.move_to(x0, cy)
            cr.line_to(x1, cy)
            cr.stroke()
            cr.move_to(x1, cy)
            cr.line_to(x1 - 4.0, cy - 2.6)
            cr.line_to(x1 - 4.0, cy + 2.6)
            cr.close_path()
            cr.fill()

    # Preempt return arc underneath (SPEAK -> IDLE)
    arc_y = min(h - 6.0, cy + r + 9.0)
    cr.set_source_rgba(*pink, 0.42 if state != "S0_IDLE" else 0.18)
    cr.set_line_width(0.9)
    cr.set_dash([3.0, 2.5])
    cr.move_to(xs[3], cy + r + 1.0)
    cr.curve_to(xs[3], arc_y + 4.0, xs[0], arc_y + 4.0, xs[0], cy + r + 2.0)
    cr.stroke()
    cr.set_dash([])
    cr.set_font_size(7.6)
    cr.set_source_rgba(*pink, 0.72 if state != "S0_IDLE" else 0.36)
    cr.move_to((xs[0] + xs[3]) * 0.5 - 24.0, arc_y + 3.0)
    cr.show_text("PREEMPT!")

    # Draw 4 state nodes
    for idx, st_id in enumerate(AUTOMATON_STATES):
        cx = xs[idx]
        active = st_id == state
        accent = pink if st_id in ("S1_LISTEN", "S3_SPEAK") else blue
        if active:
            cr.set_source_rgba(*accent, 0.22)
            cr.arc(cx, cy, r + 3.5, 0.0, 2.0 * math.pi)
            cr.fill()
            cr.set_source_rgba(*accent, 0.95)
            cr.set_line_width(1.7)
        else:
            cr.set_source_rgba(*ink, 0.28)
            cr.set_line_width(1.0)
        cr.arc(cx, cy, r, 0.0, 2.0 * math.pi)
        cr.stroke()

        lbl = AUTOMATON_LABELS[st_id]
        cr.set_font_size(7.0 if w < 620 else 8.0)
        ext = cr.text_extents(lbl)
        cr.set_source_rgba(*(ink if active else muted), 0.98 if active else 0.76)
        cr.move_to(cx - ext.width * 0.5 - ext.x_bearing, cy + ext.height * 0.5 - 0.5)
        cr.show_text(lbl)

    # Right: Real Optical Envelope Waveform + Kloster Epistemic Readout
    rx = split_x + 12.0
    rw = max(40.0, w - rx - 10.0)
    a_txt = str(a_tau) if a_tau is not None else "--"
    p_txt = f"{phi_4:.2f}" if isinstance(phi_4, (int, float)) else "--"
    k_txt = f" K={k_band:.2f}" if isinstance(k_band, (int, float)) else ""
    ms_txt = f" {latency_ms}ms" if latency_ms > 0 else ""
    header_txt = f"A_tau={a_txt}  Phi_4={p_txt}{k_txt}{ms_txt}"
    cr.set_font_size(8.6)
    cr.set_source_rgba(*blue, 0.92)
    cr.move_to(rx, 12.0)
    cr.show_text(header_txt)

    bars = envelope if envelope else [0.12] * 24
    n_b = len(bars)
    bar_area_y = 20.0
    bar_area_h = max(16.0, h - 28.0)
    mid_y = bar_area_y + bar_area_h * 0.5
    slot_w = rw / max(1, n_b)
    bw = max(2.0, slot_w * 0.58)
    for i, amp in enumerate(bars):
        a = max(0.08, min(1.0, float(amp)))
        bh = max(2.0, bar_area_h * a)
        bx = rx + i * slot_w + (slot_w - bw) * 0.5
        t = i / max(1, n_b - 1)
        col = (
            blue[0] * (1.0 - t) + pink[0] * t,
            blue[1] * (1.0 - t) + pink[1] * t,
            blue[2] * (1.0 - t) + pink[2] * t,
        )
        alpha = 0.88 if state in ("S1_LISTEN", "S3_SPEAK") else (0.55 if state == "S2_THINK" else 0.28)
        cr.set_source_rgba(*col, alpha)
        cr.rectangle(bx, mid_y - bh * 0.5, bw, bh)
        cr.fill()


@dataclass
class CommsRoomSnapshot:
    """Compact machine-readable state snapshot exported into GEM's Spatial Scene Graph."""

    active_channel: str = "voice"
    view_mode: str = "cockpit"
    mounted: bool = False
    webkit_available: bool = False
    channels_online: int = 0
    channels_total: int = len(COMMS_CHANNELS)
    mic_muted: bool | None = None
    camera_count: int = 0
    automaton_state: str = "S0_IDLE"
    turn_count: int = 0
    preempt_count: int = 0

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
            "automaton_state": self.automaton_state,
            "turn_count": self.turn_count,
            "preempt_count": self.preempt_count,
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


# ---------------------------------------------------------------------------
# Main AI-Native Multimodal Cockpit (`GemCommsView` v2.0)
# ---------------------------------------------------------------------------

class GemCommsView:
    """AI-Native Synchronous Voice & Video Room embedded cleanly inside GEM."""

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
        talk_fn: Callable[..., dict[str, Any]] | None = None,
    ) -> None:
        import gi

        gi.require_version("Gtk", "3.0")
        from gi.repository import Gdk, GLib, Gtk, Pango  # noqa: E402

        self._Gtk = Gtk
        self._Gdk = Gdk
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
        self._talk_fn = talk_fn or dispatch_loopback_talk

        self.automaton = CommsTurnAutomaton()
        self.turns: list[CommsTurnRecord] = []
        self._envelope: list[float] = [0.12] * 24
        self._latest_metrics: dict[str, Any] = {
            "a_tau": None,
            "phi_4": None,
            "k_band": None,
            "equations_wired": 0,
            "latency_ms": 0,
        }
        self._active_channel = "voice"
        self._view_mode = "cockpit"  # "cockpit" | "live" | "deck"
        self._webview: Any | None = None
        self._loaded_channel: str | None = None
        self._last_probe: dict[str, Any] = {}
        self._probe_in_flight = False
        self._last_probe_ts = 0.0
        self._active_proc: subprocess.Popen[Any] | None = None
        self._active_turn_token = 0
        self._destroyed = False

        self.widget = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self.widget.get_style_context().add_class("gem-comms-root")
        self.widget.connect("destroy", self._on_destroy)

        # ---- Top Single-Row Mode + Hardware Bar (Rule of 3 Views: AI Cockpit | Web Live | Hardware) ----
        bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        bar.get_style_context().add_class("gem-comms-bar")
        self.bar = bar

        self._mode_buttons: dict[str, Any] = {}
        for mid, mlbl, mtip in (
            ("cockpit", "Cockpit", "Zero-DOM Halbwachs automaton, structured turns, direct voice & mic loop"),
            ("live", "Web", "Loopback-locked WebKit2GTK Voice (:8767), Video (:8769), or Studio (:8766)"),
            ("deck", "Hardware", "PipeWire audio, V4L2 camera inventory, and local loopback bridge health"),
        ):
            mb = Gtk.Button(label=mlbl)
            mb.set_relief(Gtk.ReliefStyle.NONE)
            mb.set_can_focus(False)
            mb.get_style_context().add_class("gem-comms-chan-btn")
            mb.set_tooltip_text(mtip)
            self._set_a11y(mb, f"gem-comms:mode-{mid}", mtip)
            mb.connect("clicked", lambda _b, m=mid: self.toggle_view_mode(m))
            bar.pack_start(mb, False, False, 0)
            self._mode_buttons[mid] = mb

        self.mic_btn = Gtk.Button(label="Mic --")
        self.mic_btn.set_relief(Gtk.ReliefStyle.NONE)
        self.mic_btn.set_can_focus(False)
        self.mic_btn.get_style_context().add_class("gem-comms-action-btn")
        self.mic_btn.set_tooltip_text("Toggle local PipeWire default microphone mute")
        self._set_a11y(self.mic_btn, "gem-comms:mic-toggle", "Toggle local microphone mute")
        self.mic_btn.connect("clicked", lambda *_: self.toggle_mic_async())

        self.preempt_btn = Gtk.Button(label="Preempt")
        self.preempt_btn.set_relief(Gtk.ReliefStyle.NONE)
        self.preempt_btn.set_can_focus(False)
        self.preempt_btn.get_style_context().add_class("gem-comms-preempt-btn")
        self.preempt_btn.set_tooltip_text("Instant Halbwachs barge-in: stop active audio playback or recording and reset to S0_IDLE")
        self._set_a11y(self.preempt_btn, "gem-comms:preempt", "Immediately preempt active turn or audio playback")
        self.preempt_btn.connect("clicked", lambda *_: self.preempt())

        # Keep compatibility reference `mode_btn` and `popout_btn`
        self.mode_btn = self._mode_buttons["live"]
        self.popout_btn = Gtk.Button(label="Pop Out")
        self.popout_btn.set_relief(Gtk.ReliefStyle.NONE)
        self.popout_btn.set_can_focus(False)
        self.popout_btn.get_style_context().add_class("gem-comms-action-btn")
        self.popout_btn.set_tooltip_text("Open active loopback channel in a standalone Browser window")
        self._set_a11y(self.popout_btn, "gem-comms:popout", "Pop out current Voice/Video channel")
        self.popout_btn.connect("clicked", lambda *_: self.popout_current_channel())

        bar.pack_end(self.preempt_btn, False, False, 0)
        bar.pack_end(self.mic_btn, False, False, 0)
        self.widget.pack_start(bar, False, False, 0)

        # ---- Pure-Cairo Halbwachs 4-State Automaton & Real Audio Envelope Strip ----
        sig_frame = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        sig_frame.get_style_context().add_class("gem-comms-signal-frame")
        self.signal_canvas = Gtk.DrawingArea()
        self.signal_canvas.set_size_request(240, 72)
        self.signal_canvas.connect("draw", self._on_draw_signal_strip)
        self._set_a11y(self.signal_canvas, "gem-comms:automaton", "Halbwachs 4-state turn automaton and live audio envelope")
        sig_frame.pack_start(self.signal_canvas, True, True, 0)
        self.widget.pack_start(sig_frame, False, False, 0)

        # ---- 4-Tile Machine-Readable Telemetry Bar ----
        self.kpi_strip = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.kpi_strip.set_homogeneous(True)
        self.kpi_strip.get_style_context().add_class("gem-comms-kpi-strip")
        self._set_a11y(self.kpi_strip, "gem-comms:kpis", "Turn state, microphone, camera, and loopback bridge metrics")
        self._kpi_labels: dict[str, Any] = {}
        for k_id, k_lbl, k_default in (
            ("state", "TURN STATE", "S0_IDLE"),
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

        # ---- Main 3-Mode Viewport Stack: AI Cockpit | Web Live | Hardware ----
        self.stack = Gtk.Stack()
        self.stack.set_hhomogeneous(False)
        self.stack.set_vhomogeneous(False)
        self.stack.set_transition_type(Gtk.StackTransitionType.CROSSFADE)
        self.stack.set_transition_duration(90)

        self._cockpit_box = self._build_ai_cockpit_page()
        self._live_page = self._build_web_live_page()
        self._deck_scroll = self._build_hardware_deck_page()

        self.stack.add_named(self._cockpit_box, "cockpit")
        self.stack.add_named(self._live_page, "live")
        self.stack.add_named(self._deck_scroll, "deck")
        self.stack.set_visible_child_name("cockpit")
        self.widget.pack_start(self.stack, True, True, 0)

        self._sync_mode_buttons()
        self._sync_channel_buttons()
        self._render_channel_cards({})
        self._render_turns()

    # ---- Page Builders ----

    def _build_ai_cockpit_page(self) -> Any:
        Gtk, Pango = self._Gtk, self._Pango
        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)

        # Scrollable structured SHA-384 turn ledger
        sc = Gtk.ScrolledWindow()
        sc.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        sc.set_min_content_width(0)
        self._turns_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self._turns_box.get_style_context().add_class("gem-comms-deck")
        self._set_a11y(self._turns_box, "gem-comms:transcript", "Structured SHA-384 voice and AI turn ledger")
        sc.add(self._turns_box)
        self._turns_scroll = sc
        root.pack_start(sc, True, True, 0)

        # AI-Native Multimodal Command Composer
        comp = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        comp.get_style_context().add_class("gem-comms-composer")

        cfg_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self.route_combo = Gtk.ComboBoxText()
        self.route_combo.append("talk", "Talk :8767")
        self.route_combo.append("direct_speak", "Speak :8766")
        self.route_combo.set_active_id("talk")
        self._set_a11y(self.route_combo, "gem-comms:route", "Select Talk Bridge LLM+Voice or Direct Kokoro TTS")

        self.voice_combo = Gtk.ComboBoxText()
        for v in DEFAULT_VOICES:
            self.voice_combo.append(v, v)
        self.voice_combo.set_active_id("zoe1-neural")
        self._set_a11y(self.voice_combo, "gem-comms:voice-select", "Select local synthetic voice preset")

        self.speak_check = Gtk.CheckButton(label="Audio")
        self.speak_check.set_active(True)
        self.speak_check.set_can_focus(False)
        self._set_a11y(self.speak_check, "gem-comms:speak-toggle", "Play synthesized audio through PipeWire speakers")

        cfg_row.pack_start(self.route_combo, False, False, 0)
        cfg_row.pack_start(self.voice_combo, False, False, 0)
        cfg_row.pack_end(self.speak_check, False, False, 0)
        comp.pack_start(cfg_row, False, False, 0)

        input_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self.prompt_entry = Gtk.Entry()
        self.prompt_entry.set_width_chars(12)
        self.prompt_entry.set_placeholder_text("Send turn to local AI or speak directly (Enter)...")
        self.prompt_entry.get_style_context().add_class("gem-comms-entry")
        self._set_a11y(self.prompt_entry, "gem-comms:prompt", "Multimodal voice and text command input")
        self.prompt_entry.connect("activate", lambda *_: self._on_send_clicked())

        self.send_btn = Gtk.Button(label="Send")
        self.send_btn.set_relief(Gtk.ReliefStyle.NONE)
        self.send_btn.set_can_focus(False)
        self.send_btn.get_style_context().add_class("gem-comms-primary-btn")
        self._set_a11y(self.send_btn, "gem-comms:send", "Dispatch turn to loopback Talk or Speak bridge")
        self.send_btn.connect("clicked", lambda *_: self._on_send_clicked())

        input_row.pack_start(self.prompt_entry, True, True, 0)
        input_row.pack_end(self.send_btn, False, False, 0)
        comp.pack_start(input_row, False, False, 0)

        util_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self.rec_btn = Gtk.Button(label="Rec 4s")
        self.rec_btn.set_relief(Gtk.ReliefStyle.NONE)
        self.rec_btn.set_can_focus(False)
        self.rec_btn.get_style_context().add_class("gem-comms-action-btn")
        self.rec_btn.set_tooltip_text("Capture 4s PipeWire mic audio -> local Whisper ASR (:8767/api/listen) -> AI turn")
        self._set_a11y(self.rec_btn, "gem-comms:rec-mic", "Record 4 seconds of microphone audio for local Whisper ASR")
        self.rec_btn.connect("clicked", lambda *_: self.record_and_transcribe_async(seconds=4.0))

        self.video_jump_btn = Gtk.Button(label="Video")
        self.video_jump_btn.set_relief(Gtk.ReliefStyle.NONE)
        self.video_jump_btn.set_can_focus(False)
        self.video_jump_btn.get_style_context().add_class("gem-comms-action-btn")
        self.video_jump_btn.set_tooltip_text("Open live loopback Video Call (:8769) with V4L2 camera permission")
        self._set_a11y(self.video_jump_btn, "gem-comms:open-video", "Jump to loopback Video Call room on port 8769")
        self.video_jump_btn.connect("clicked", lambda *_: self.open_channel("video", show_live=True))

        self.copy_packet_btn = Gtk.Button(label="AI JSON")
        self.copy_packet_btn.set_relief(Gtk.ReliefStyle.NONE)
        self.copy_packet_btn.set_can_focus(False)
        self.copy_packet_btn.get_style_context().add_class("gem-comms-action-btn")
        self.copy_packet_btn.set_tooltip_text("Copy deterministic SHA-384 JSON state & action schema for external AI agents")
        self._set_a11y(self.copy_packet_btn, "gem-comms:copy-packet", "Copy machine-readable AI Comms JSON packet to clipboard")
        self.copy_packet_btn.connect("clicked", lambda *_: self.copy_ai_packet_to_clipboard())

        self.clear_turns_btn = Gtk.Button(label="Clear")
        self.clear_turns_btn.set_relief(Gtk.ReliefStyle.NONE)
        self.clear_turns_btn.set_can_focus(False)
        self.clear_turns_btn.get_style_context().add_class("gem-comms-action-btn")
        self._set_a11y(self.clear_turns_btn, "gem-comms:clear", "Clear visible turn ledger")
        self.clear_turns_btn.connect("clicked", lambda *_: self.clear_turns())

        self._status_lbl = Gtk.Label(label="Ready · 127.0.0.1", xalign=1)
        self._status_lbl.set_ellipsize(Pango.EllipsizeMode.END)
        self._status_lbl.set_max_width_chars(18)
        self._status_lbl.get_style_context().add_class("gem-comms-card-meta")

        util_row.pack_start(self.rec_btn, False, False, 0)
        util_row.pack_start(self.video_jump_btn, False, False, 0)
        util_row.pack_start(self.copy_packet_btn, False, False, 0)
        util_row.pack_start(self.clear_turns_btn, False, False, 0)
        util_row.pack_end(self._status_lbl, True, True, 0)
        comp.pack_start(util_row, False, False, 0)

        root.pack_end(comp, False, False, 0)
        return root

    def _build_web_live_page(self) -> Any:
        Gtk = self._Gtk
        page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)

        ch_bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        ch_bar.get_style_context().add_class("gem-comms-bar")
        self._chan_buttons: dict[str, Any] = {}
        for ch in COMMS_CHANNELS:
            btn = Gtk.Button(label=f"{ch.label} :{ch.port}")
            btn.set_relief(Gtk.ReliefStyle.NONE)
            btn.set_can_focus(False)
            btn.get_style_context().add_class("gem-comms-chan-btn")
            btn.set_tooltip_text(f"{ch.label} ({ch.role_cue}): {ch.description}")
            self._set_a11y(btn, f"gem-comms:{ch.id}", f"Switch Web Live room to {ch.label} ({ch.role_cue})")
            btn.connect("clicked", lambda _b, cid=ch.id: self.open_channel(cid, show_live=True))
            ch_bar.pack_start(btn, False, False, 0)
            self._chan_buttons[ch.id] = btn
        ch_bar.pack_end(self.popout_btn, False, False, 0)
        page.pack_start(ch_bar, False, False, 0)

        self._live_host = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self._live_placeholder = Gtk.Label(
            label="Loopback WebKit2GTK Voice/Video Room mounts lazily on first Web Live view (0 ms startup overhead)."
        )
        self._live_placeholder.set_line_wrap(True)
        self._live_placeholder.set_max_width_chars(42)
        self._live_placeholder.set_halign(Gtk.Align.CENTER)
        self._live_placeholder.set_valign(Gtk.Align.CENTER)
        self._live_host.pack_start(self._live_placeholder, True, True, 0)
        page.pack_start(self._live_host, True, True, 0)
        return page

    def _build_hardware_deck_page(self) -> Any:
        Gtk, Pango = self._Gtk, self._Pango
        sc = Gtk.ScrolledWindow()
        sc.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        sc.set_min_content_width(0)
        self._deck_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        self._deck_box.get_style_context().add_class("gem-comms-deck")
        sc.add(self._deck_box)

        hw_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        hw_card.get_style_context().add_class("gem-comms-card")
        hw_top = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        hw_lhs = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        hw_kicker = Gtk.Label(label="LOCAL LOOPBACK TRANSPORT  ·  FIREWALL ACTIVE", xalign=0)
        hw_kicker.set_ellipsize(Pango.EllipsizeMode.END)
        hw_kicker.set_max_width_chars(36)
        hw_kicker.get_style_context().add_class("gem-draft-kicker")
        hw_title = Gtk.Label(label="Hardware & Loopback Bridge Deck", xalign=0)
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
            label="Standard local HTTP / WebRTC / PipeWire / V4L2 transport. Media permissions are strictly gated to 127.0.0.1.",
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

        self._cards_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self._deck_box.pack_start(self._cards_box, False, False, 0)
        return sc

    # ---- Lifecycle & Helpers ----

    def _on_destroy(self, *_args: Any) -> None:
        self._destroyed = True
        self._kill_active_proc()

    @staticmethod
    def _set_a11y(widget: Any, name: str, description: str) -> None:
        try:
            acc = widget.get_accessible()
            if acc is not None:
                acc.set_name(name)
                acc.set_description(description)
        except Exception:
            pass

    def _set_local_status(self, msg: str) -> None:
        if hasattr(self, "_status_lbl"):
            self._status_lbl.set_text(str(msg))
        if self._on_status is not None:
            try:
                self._on_status(str(msg))
            except Exception:
                pass

    def _emit_event(self, phase: str, details: Mapping[str, Any]) -> None:
        if self._on_log_event is None:
            return
        try:
            payload = {
                "phase": phase,
                "model": "gem-comms-room-v2",
                "action": "OK",
                "comms_channel": self._active_channel,
                "automaton_state": self.automaton.state,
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

    def _kill_active_proc(self) -> None:
        proc = self._active_proc
        self._active_proc = None
        if proc is not None and proc.poll() is None:
            try:
                proc.terminate()
                proc.wait(timeout=0.35)
            except Exception:
                try:
                    proc.kill()
                except Exception:
                    pass

    def _sync_mode_buttons(self) -> None:
        for mid, btn in self._mode_buttons.items():
            sc = btn.get_style_context()
            sc.remove_class("gem-comms-chan-active-blue")
            sc.remove_class("gem-comms-chan-active-pink")
            if mid == self._view_mode:
                sc.add_class("gem-comms-chan-active-pink" if mid == "live" else "gem-comms-chan-active-blue")

    def _sync_channel_buttons(self) -> None:
        for cid, btn in self._chan_buttons.items():
            sc = btn.get_style_context()
            sc.remove_class("gem-comms-chan-active-blue")
            sc.remove_class("gem-comms-chan-active-pink")
            if cid == self._active_channel:
                ch = COMMS_CHANNEL_BY_ID[cid]
                sc.add_class("gem-comms-chan-active-pink" if ch.accent == "pink" else "gem-comms-chan-active-blue")

    def _on_draw_signal_strip(self, widget: Any, cr: cairo.Context) -> bool:
        alloc = widget.get_allocation()
        sc = widget.get_style_context()
        ok_fg, fg = sc.lookup_color("theme_fg_color")
        ok_bg, bg = sc.lookup_color("theme_bg_color")
        ink = (fg.red, fg.green, fg.blue) if ok_fg else (0.91, 0.93, 0.96)
        bg_c = (bg.red, bg.green, bg.blue) if ok_bg else (0.11, 0.12, 0.14)
        muted = tuple(0.58 * i + 0.42 * b for i, b in zip(ink, bg_c))
        render_comms_automaton_strip(
            cr,
            float(alloc.width),
            float(alloc.height),
            state=self.automaton.state,
            envelope=self._envelope,
            a_tau=self._latest_metrics.get("a_tau"),
            phi_4=self._latest_metrics.get("phi_4"),
            k_band=self._latest_metrics.get("k_band"),
            latency_ms=int(self._latest_metrics.get("latency_ms") or 0),
            preempt_count=self.automaton.preempt_count,
            theme={"ink": ink, "muted": muted, "bg": bg_c},
        )
        return False

    def _step_automaton(self, signal: str) -> dict[str, Any]:
        snap = self.automaton.step(signal)
        self._kpi_labels["state"].set_text(snap["state"])
        self.signal_canvas.queue_draw()
        self._notify_state()
        return snap

    # ---- AI-Native Turn Pipeline & Preemption ----

    def preempt(self) -> dict[str, Any]:
        """Instant Halbwachs barge-in: abort audio playback/recording and reset to S0_IDLE."""
        self._active_turn_token += 1
        self._kill_active_proc()
        self._envelope = [0.12] * 24
        snap = self._step_automaton("PREEMPT")
        self._set_local_status(f"Preempted -> S0_IDLE (total preempts: {self.automaton.preempt_count})")
        self._emit_event("COMMS_PREEMPTED", {"preempt_count": self.automaton.preempt_count})
        return snap

    def clear_turns(self) -> None:
        self.turns.clear()
        self._envelope = [0.12] * 24
        self._latest_metrics = {"a_tau": None, "phi_4": None, "k_band": None, "equations_wired": 0, "latency_ms": 0}
        self._render_turns()
        self.signal_canvas.queue_draw()
        self._set_local_status("Cleared visible turn ledger.")

    def _append_turn(self, rec: CommsTurnRecord) -> None:
        self.turns.append(rec)
        if len(self.turns) > 50:
            self.turns = self.turns[-50:]
        self._render_turns()
        self._emit_event("COMMS_TURN", rec.to_dict())

    def _render_turns(self) -> None:
        Gtk, Pango = self._Gtk, self._Pango
        for child in list(self._turns_box.get_children()):
            self._turns_box.remove(child)

        if not self.turns:
            empty = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
            empty.get_style_context().add_class("gem-comms-card")
            kicker = Gtk.Label(label="AI-NATIVE MULTIMODAL COCKPIT  ·  0-DOM CONTRACT", xalign=0)
            kicker.get_style_context().add_class("gem-draft-kicker")
            title = Gtk.Label(label="Ready for Synchronous Voice & Text Turns", xalign=0)
            title.get_style_context().add_class("gem-comms-card-title")
            sub = Gtk.Label(
                label="Type below, press Rec 4s Mic (local Whisper ASR), or call send_turn() programmatically. Every turn carries A_tau / Phi_4 / K_band telemetry, instant Preempt barge-in, and a SHA-384 receipt.",
                xalign=0,
            )
            sub.set_line_wrap(True)
            sub.set_max_width_chars(46)
            sub.get_style_context().add_class("gem-comms-card-sub")
            empty.pack_start(kicker, False, False, 0)
            empty.pack_start(title, False, False, 0)
            empty.pack_start(sub, False, False, 0)
            self._turns_box.pack_start(empty, False, False, 0)
            self._turns_box.show_all()
            return

        for rec in self.turns[-16:]:
            row = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
            row.get_style_context().add_class("gem-comms-turn-row")
            if rec.role == "AI":
                row.get_style_context().add_class("gem-comms-turn-ai")
            elif rec.role == "SYSTEM":
                row.get_style_context().add_class("gem-comms-turn-sys")

            hdr = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            badge = Gtk.Label(label=f"#{rec.seq:02d} {rec.role}", xalign=0)
            badge.get_style_context().add_class("gem-comms-badge")
            badge.get_style_context().add_class("gem-comms-badge-online" if rec.role == "HUMAN" else "gem-comms-badge-offline")
            hdr.pack_start(badge, False, False, 0)

            meta_parts: list[str] = [rec.mode]
            if rec.a_tau is not None:
                meta_parts.append(f"A_tau={rec.a_tau}")
            if rec.phi_4 is not None:
                meta_parts.append(f"Phi_4={rec.phi_4:.2f}")
            if rec.k_band is not None:
                meta_parts.append(f"K={rec.k_band:.2f}")
            if rec.latency_ms > 0:
                meta_parts.append(f"{rec.latency_ms}ms")
            meta_parts.append(f"sha384:{rec.receipt_sha384[:10]}")
            mlbl = Gtk.Label(label=" · ".join(meta_parts), xalign=1)
            mlbl.set_ellipsize(Pango.EllipsizeMode.END)
            mlbl.set_max_width_chars(28)
            mlbl.get_style_context().add_class("gem-comms-card-meta")
            hdr.pack_end(mlbl, True, True, 0)

            body = Gtk.Label(label=rec.text, xalign=0)
            body.set_line_wrap(True)
            body.set_max_width_chars(46)
            body.set_selectable(True)
            body.set_can_focus(False)
            row.pack_start(hdr, False, False, 0)
            row.pack_start(body, False, False, 0)
            self._turns_box.pack_start(row, False, False, 0)
        self._turns_box.show_all()

    def _on_send_clicked(self) -> None:
        text = str(self.prompt_entry.get_text() or "").strip()
        if not text:
            return
        self.prompt_entry.set_text("")
        direct = self.route_combo.get_active_id() == "direct_speak"
        voice = str(self.voice_combo.get_active_id() or "zoe1-neural")
        speak = bool(self.speak_check.get_active())
        self.send_turn(text, voice=voice, direct_speak=direct, play_audio=speak)

    def send_turn(
        self,
        text: str,
        *,
        voice: str = "zoe1-neural",
        direct_speak: bool = False,
        play_audio: bool = True,
    ) -> int:
        """Dispatch a structured turn asynchronously with Halbwachs state tracking & preemption."""
        clean = str(text or "").strip()
        if not clean:
            return 0
        self._active_turn_token += 1
        token = self._active_turn_token
        self._kill_active_proc()

        seq = len(self.turns) + 1
        self._append_turn(
            CommsTurnRecord(
                seq=seq,
                role="HUMAN",
                text=clean,
                mode="direct_speak" if direct_speak else "talk",
                voice=voice,
            )
        )
        if self.automaton.state != "S0_IDLE":
            self._step_automaton("PREEMPT")
        self._step_automaton("PROMPT_SUBMIT")
        self._set_local_status("S2_THINK · Dispatching loopback voice turn...")

        def _worker() -> None:
            try:
                res = self._talk_fn(clean, voice=voice, direct_speak=direct_speak)
            except Exception as exc:
                res = {"ok": False, "error": str(exc)}
            if self._destroyed or token != self._active_turn_token:
                return
            wav_bytes = b""
            env = [0.12] * 24
            audio_url = str(res.get("audio_url") or "").strip()
            if play_audio and audio_url and is_loopback_comms_url(audio_url):
                try:
                    with urllib.request.urlopen(audio_url, timeout=15.0) as resp:
                        wav_bytes = resp.read()
                    env = extract_wav_envelope(wav_bytes, bars=24)
                except Exception:
                    wav_bytes = b""
            if self._destroyed or token != self._active_turn_token:
                return
            self._GLib.idle_add(self._on_turn_response, token, res, wav_bytes, env, play_audio)

        threading.Thread(target=_worker, name="gem-comms-turn", daemon=True).start()
        return seq

    def _on_turn_response(
        self,
        token: int,
        res: Mapping[str, Any],
        wav_bytes: bytes,
        envelope: list[float],
        play_audio: bool,
    ) -> bool:
        if self._destroyed or token != self._active_turn_token:
            return False
        if not res.get("ok"):
            self._append_turn(
                CommsTurnRecord(
                    seq=len(self.turns) + 1,
                    role="SYSTEM",
                    text=f"Loopback error: {res.get('error') or 'bridge unavailable'}",
                    mode="error",
                )
            )
            self._step_automaton("ERROR")
            self._set_local_status("Bridge error -> returned cleanly to S0_IDLE")
            return False

        self._latest_metrics = {
            "a_tau": res.get("a_tau"),
            "phi_4": res.get("phi_4"),
            "k_band": res.get("k_band"),
            "equations_wired": int(res.get("equations_wired") or 0),
            "latency_ms": int(res.get("latency_ms") or 0),
        }
        self._envelope = list(envelope)
        rec = CommsTurnRecord(
            seq=len(self.turns) + 1,
            role="AI",
            text=str(res.get("reply") or "(empty reply)"),
            mode=str(res.get("mode") or "talk"),
            voice=str(res.get("voice") or "zoe1-neural"),
            a_tau=res.get("a_tau"),
            phi_4=res.get("phi_4"),
            k_band=res.get("k_band"),
            equations_wired=int(res.get("equations_wired") or 0),
            latency_ms=int(res.get("latency_ms") or 0),
            audio_url=str(res.get("audio_url") or ""),
        )
        self._append_turn(rec)

        if play_audio and wav_bytes:
            self._step_automaton("AUDIO_START")
            self._set_local_status(f"S3_SPEAK · Playing {rec.voice} via PipeWire (click Preempt to stop)")
            self._play_wav_async(token, wav_bytes)
        else:
            self._step_automaton("REPLY_READY")
            self._set_local_status(f"Turn #{rec.seq} sealed ({rec.latency_ms}ms)")
        return False

    def _play_wav_async(self, token: int, wav_bytes: bytes) -> None:
        def _worker() -> None:
            tmp_path: str | None = None
            try:
                with tempfile.NamedTemporaryFile(prefix="gem_comms_", suffix=".wav", delete=False) as tf:
                    tf.write(wav_bytes)
                    tmp_path = tf.name
                player = shutil.which("pw-play") or shutil.which("paplay") or shutil.which("aplay")
                if player and token == self._active_turn_token and not self._destroyed:
                    proc = subprocess.Popen(
                        [player, tmp_path],
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                    )
                    self._active_proc = proc
                    proc.wait()
            except Exception:
                pass
            finally:
                if tmp_path:
                    try:
                        os.unlink(tmp_path)
                    except OSError:
                        pass
                if not self._destroyed and token == self._active_turn_token:
                    self._GLib.idle_add(self._on_audio_finished, token)

        threading.Thread(target=_worker, name="gem-comms-play", daemon=True).start()

    def _on_audio_finished(self, token: int) -> bool:
        if self._destroyed or token != self._active_turn_token:
            return False
        self._active_proc = None
        self._step_automaton("AUDIO_DONE")
        self._set_local_status("S0_IDLE · Audio playback complete")
        return False

    def record_and_transcribe_async(self, *, seconds: float = 4.0) -> None:
        """Capture local PipeWire mic WAV and transcribe via local Whisper ASR (:8767/api/listen)."""
        self._active_turn_token += 1
        token = self._active_turn_token
        self._kill_active_proc()
        if self.automaton.state != "S0_IDLE":
            self._step_automaton("PREEMPT")
        self._step_automaton("MIC_RECORD")
        self._envelope = [0.25 + 0.55 * abs(math.sin(i * 0.45)) for i in range(24)]
        self.signal_canvas.queue_draw()
        self._set_local_status(f"S1_LISTEN · Recording PipeWire mic ({seconds:.0f}s)...")

        def _worker() -> None:
            tmp_path: str | None = None
            try:
                with tempfile.NamedTemporaryFile(prefix="gem_mic_", suffix=".wav", delete=False) as tf:
                    tmp_path = tf.name
                rec_cmd: list[str] | None = None
                if shutil.which("pw-record"):
                    rec_cmd = [str(shutil.which("pw-record")), "--rate=16000", "--channels=1", "--format=s16", tmp_path]
                elif shutil.which("arecord"):
                    rec_cmd = [str(shutil.which("arecord")), "-q", "-f", "S16_LE", "-r", "16000", "-c", "1", "-d", str(max(1, int(seconds))), tmp_path]
                if not rec_cmd:
                    raise RuntimeError("Neither pw-record nor arecord available")
                proc = subprocess.Popen(rec_cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                self._active_proc = proc
                t_end = time.monotonic() + max(1.0, float(seconds))
                while time.monotonic() < t_end and token == self._active_turn_token and not self._destroyed:
                    if proc.poll() is not None:
                        break
                    time.sleep(0.05)
                if proc.poll() is None:
                    proc.terminate()
                    try:
                        proc.wait(timeout=1.0)
                    except Exception:
                        proc.kill()
                self._active_proc = None
                if token != self._active_turn_token or self._destroyed:
                    return
                wav_bytes = Path(tmp_path).read_bytes() if tmp_path and Path(tmp_path).is_file() else b""
                env = extract_wav_envelope(wav_bytes, bars=24)
                asr = transcribe_loopback_wav(wav_bytes)
                self._GLib.idle_add(self._on_asr_complete, token, asr, env)
            except Exception as exc:
                if not self._destroyed and token == self._active_turn_token:
                    self._GLib.idle_add(self._on_asr_complete, token, {"ok": False, "text": "", "error": str(exc)}, [0.12] * 24)
            finally:
                if tmp_path:
                    try:
                        os.unlink(tmp_path)
                    except OSError:
                        pass

        threading.Thread(target=_worker, name="gem-comms-rec", daemon=True).start()

    def _on_asr_complete(self, token: int, asr: Mapping[str, Any], env: list[float]) -> bool:
        if self._destroyed or token != self._active_turn_token:
            return False
        self._envelope = list(env)
        txt = str(asr.get("text") or "").strip()
        if not txt:
            self._step_automaton("ERROR")
            err = str(asr.get("error") or "No speech detected")
            self._set_local_status(f"Mic ASR: {err}")
            return False
        direct = self.route_combo.get_active_id() == "direct_speak"
        voice = str(self.voice_combo.get_active_id() or "zoe1-neural")
        speak = bool(self.speak_check.get_active())
        self.send_turn(txt, voice=voice, direct_speak=direct, play_audio=speak)
        return False

    # ---- Deterministic Zero-Token AI Packet ----

    def export_ai_packet(self) -> dict[str, Any]:
        """Export one atomic, SHA-384 signed machine-readable state & action packet for AI agents."""
        packet: dict[str, Any] = {
            "contract": COMMS_CONTRACT,
            "transport": "loopback_http_webrtc",
            "loopback_only": True,
            "view_mode": self._view_mode,
            "active_channel": self._active_channel,
            "automaton": self.automaton.to_dict(),
            "latest_metrics": dict(self._latest_metrics),
            "hardware": {
                "audio": dict(self._last_probe.get("audio") or {}) if isinstance(self._last_probe, Mapping) else {},
                "cameras": list(self._last_probe.get("cameras") or []) if isinstance(self._last_probe, Mapping) else [],
                "channels_online": int(self._last_probe.get("channels_online") or 0) if isinstance(self._last_probe, Mapping) else 0,
                "channels_total": len(COMMS_CHANNELS),
            },
            "recent_turns": [t.to_dict() for t in self.turns[-10:]],
            "valid_actions": [
                {"action": "SEND_TURN", "args": {"text": "str", "voice": "str", "direct_speak": "bool", "play_audio": "bool"}, "atk": "gem-comms:send"},
                {"action": "RECORD_MIC", "args": {"seconds": "float"}, "atk": "gem-comms:rec-mic"},
                {"action": "PREEMPT", "args": {}, "atk": "gem-comms:preempt"},
                {"action": "TOGGLE_MIC", "args": {}, "atk": "gem-comms:mic-toggle"},
                {"action": "OPEN_CHANNEL", "args": {"channel": "voice|video|studio", "show_live": "bool"}, "atk": "gem-comms:video"},
                {"action": "SWITCH_MODE", "args": {"mode": "cockpit|live|deck"}, "atk": "gem-comms:mode-cockpit"},
            ],
            "atk_map": {
                "mode_cockpit": "gem-comms:mode-cockpit",
                "mode_live": "gem-comms:mode-live",
                "mode_hardware": "gem-comms:mode-deck",
                "prompt": "gem-comms:prompt",
                "send": "gem-comms:send",
                "preempt": "gem-comms:preempt",
                "rec_mic": "gem-comms:rec-mic",
                "mic_toggle": "gem-comms:mic-toggle",
                "copy_packet": "gem-comms:copy-packet",
                "voice_channel": "gem-comms:voice",
                "video_channel": "gem-comms:video",
                "studio_channel": "gem-comms:studio",
            },
            "constitutional": constitutional_metadata(),
        }
        packet["receipt_sha384"] = canonical_sha384(packet)
        return packet

    def copy_ai_packet_to_clipboard(self) -> dict[str, Any]:
        pkt = self.export_ai_packet()
        try:
            cb = self._Gtk.Clipboard.get(self._Gdk.SELECTION_CLIPBOARD)
            cb.set_text(json.dumps(pkt, indent=2), -1)
        except Exception:
            pass
        self._set_local_status(f"Copied AI Packet (sha384:{pkt['receipt_sha384'][:12]})")
        self._emit_event("COMMS_AI_PACKET_COPIED", {"receipt_sha384": pkt["receipt_sha384"]})
        return pkt

    # ---- WebKit2GTK Loopback Firewall & Hardware Controls ----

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
        self._set_local_status(f"Loopback firewall routed external URL to isolated Browser: {uri}")
        return True

    def open_channel(self, channel: str = "voice", *, show_live: bool = False) -> dict[str, Any]:
        """Select a local loopback channel; defaults to zero-DOM AI Cockpit unless `show_live=True`."""
        cid = normalize_comms_channel(channel)
        ch = COMMS_CHANNEL_BY_ID[cid]
        self._active_channel = cid
        self._sync_channel_buttons()

        mounted_live = False
        if show_live and self._ensure_webview():
            mounted_live = True
            self._view_mode = "live"
            self.stack.set_visible_child_name("live")
            if self._loaded_channel != cid:
                self._loaded_channel = cid
                try:
                    self._webview.load_uri(ch.url)
                except Exception:
                    pass
        else:
            self._view_mode = "cockpit"
            self.stack.set_visible_child_name("cockpit")

        self._sync_mode_buttons()
        self.probe_async(force=False)
        self._emit_event("COMMS_CHANNEL_OPENED", {"channel": cid, "url": ch.url, "mounted_live": mounted_live})
        self._set_local_status(f"Comms -> {ch.label} ({ch.role_cue})")
        self._notify_state()
        return self.snapshot().to_dict()

    def toggle_view_mode(self, mode: str | None = None) -> str:
        """Switch cleanly between AI Cockpit (`cockpit`), Web Live (`live`), and Hardware Deck (`deck`)."""
        order = ("cockpit", "live", "deck")
        if mode is None:
            idx = order.index(self._view_mode) if self._view_mode in order else 0
            want = order[(idx + 1) % len(order)]
        else:
            want = str(mode).strip().lower()
            if want not in order:
                want = "cockpit"

        if want == "live" and self._ensure_webview():
            self._view_mode = "live"
            self.stack.set_visible_child_name("live")
            if self._loaded_channel != self._active_channel:
                ch = COMMS_CHANNEL_BY_ID[self._active_channel]
                self._loaded_channel = self._active_channel
                try:
                    self._webview.load_uri(ch.url)
                except Exception:
                    pass
        elif want == "deck":
            self._view_mode = "deck"
            self.stack.set_visible_child_name("deck")
            self.probe_async(force=True)
        else:
            self._view_mode = "cockpit"
            self.stack.set_visible_child_name("cockpit")
            self.probe_async(force=False)

        self._sync_mode_buttons()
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
        m_txt = "MUTED" if audio.get("mic_muted") else "LIVE"
        self._set_local_status(f"PipeWire microphone -> {m_txt}")
        self._notify_state()
        return False

    def _on_bringup_clicked(self) -> None:
        res = start_local_comms_stack()
        if res.get("ok"):
            self._set_local_status(f"Starting local loopback comms stack (PID {res.get('pid')})...")
            self._emit_event("COMMS_STACK_BRINGUP", {"pid": res.get("pid")})
            self._GLib.timeout_add(2200, lambda: (self.probe_async(force=True), False)[1])
        else:
            self._set_local_status(str(res.get("error") or "Unable to start local comms stack"))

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
            open_btn = Gtk.Button(label="Open Web")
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
            automaton_state=self.automaton.state,
            turn_count=len(self.turns),
            preempt_count=self.automaton.preempt_count,
        )
