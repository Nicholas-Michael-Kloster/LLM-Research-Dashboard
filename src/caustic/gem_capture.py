"""GEM Capture: Native Wayland + PipeWire Screen & On-Device Audio Recorder.

Captures screen/window video via `org.freedesktop.portal.ScreenCast` (PipeWire)
muxed cleanly in real time with on-device desktop audio (PipeWire sink monitor
with automatic default-output following, explicit sink pinning, or per-app audio
isolation) plus optional microphone mixing, live stereo dB metering, crash-safe
fragmented MP4/MKV/WebM/M4A output, and SHA-384 immutable capture receipts.

9-Sister Honeycomb Council:
  Coordinator: Zoe (0, 0) | Lead: Tosi (1, -1) | Support: Lumen (-1, 0) | Verifier: Mono (2, -1)

Axiom: measurement != evidence != belief update != action
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
import datetime as _dt
import hashlib
import json
import math
import os
from pathlib import Path
import re
import secrets
import shutil
import signal
import subprocess
import threading
import time
from typing import Any, Callable, Mapping, Sequence

CAPTURE_CONTRACT: str = "gem-capture/v1.0"
CAPTURE_APP_ID: str = "com.nuclide.gem.capture"

DEFAULT_OUTPUT_DIR: Path = Path.home() / "Videos" / "GEM-Captures"
DEFAULT_DATA_DIR: Path = Path.home() / ".local" / "share" / "gem-capture"
DEFAULT_LEDGER_PATH: Path = DEFAULT_DATA_DIR / "recordings.jsonl"
DEFAULT_ACTIVE_PATH: Path = DEFAULT_DATA_DIR / "active.json"
DEFAULT_STATE_PATH: Path = Path.home() / ".config" / "gem-capture" / "state.json"

CONSTITUTIONAL_INVARIANTS: dict[str, bool] = {
    "advisory_only": True,
    "clinical_action_authorized": False,
    "cure_claim": False,
    "wet_lab_validation_required": True,
    "sentience_claimed": False,
    "zoe_clone_claimed": False,
    "l5_agi_qualified": False,
}

CAPTURE_FORMATS: tuple[str, ...] = ("mp4", "mkv", "webm", "m4a", "wav")
CAPTURE_QUALITIES: dict[str, dict[str, Any]] = {
    "standard": {"label": "Standard (4 Mbps)", "bitrate_kbps": 4000, "x264_preset": "veryfast"},
    "high": {"label": "High (8 Mbps)", "bitrate_kbps": 8000, "x264_preset": "veryfast"},
    "studio": {"label": "Studio (14 Mbps)", "bitrate_kbps": 14000, "x264_preset": "fast"},
}
CAPTURE_FPS_CHOICES: tuple[int, ...] = (24, 30, 60)

PORTAL_BUS_NAME = "org.freedesktop.portal.Desktop"
PORTAL_OBJECT_PATH = "/org/freedesktop/portal/desktop"
PORTAL_SCREENCAST_IFACE = "org.freedesktop.portal.ScreenCast"
PORTAL_REQUEST_IFACE = "org.freedesktop.portal.Request"
PORTAL_SESSION_IFACE = "org.freedesktop.portal.Session"

_SAFE_TOKEN_RE = re.compile(r"[^A-Za-z0-9._:@/-]+")
_VOLUME_MEAN_RE = re.compile(r"mean_volume:\s*(-?[0-9]+(?:\.[0-9]+)?)\s*dB")
_VOLUME_MAX_RE = re.compile(r"max_volume:\s*(-?[0-9]+(?:\.[0-9]+)?)\s*dB")


def _utc_now_iso() -> str:
    return _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _sanitize_pw_identifier(value: str) -> str:
    cleaned = _SAFE_TOKEN_RE.sub("", str(value or "").strip())
    return cleaned


def _escape_gst_string(value: str) -> str:
    return str(value).replace("\\", "\\\\").replace('"', '\\"')


def send_desktop_notification(title: str, body: str, *, urgency: str = "normal") -> bool:
    """Fire a non-blocking GNOME desktop notification when running interactively."""
    if os.environ.get("PYTEST_CURRENT_TEST") or os.environ.get("GEM_CAPTURE_NO_NOTIFY"):
        return False
    if not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
        return False
    exe = shutil.which("notify-send")
    if not exe:
        return False
    try:
        subprocess.Popen(
            [
                exe,
                "-a",
                "GEM Capture",
                "-i",
                CAPTURE_APP_ID,
                "-u",
                urgency,
                str(title),
                str(body),
            ],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        return True
    except OSError:
        return False


def install_gnome_capture_hotkey(
    *,
    binding: str = "<Ctrl><Shift><Alt>g",
    command: str = "",
    name: str = "GEM Capture Toggle",
    slot_path: str = "/org/gnome/settings-daemon/plugins/media-keys/custom-keybindings/gem-capture/",
) -> dict[str, Any]:
    """Register or update a non-destructive GNOME custom keyboard shortcut for GEM Capture."""
    if not shutil.which("gsettings"):
        return {"ok": False, "error": "gsettings not available"}
    cmd = command or (shutil.which("gem-capture") or str(Path.home() / "bin" / "gem-capture")) + " toggle"
    base_schema = "org.gnome.settings-daemon.plugins.media-keys"
    item_schema = f"{base_schema}.custom-keybinding:{slot_path}"
    try:
        cur_res = subprocess.run(
            ["gsettings", "get", base_schema, "custom-keybindings"],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=5,
            check=True,
        )
        raw = cur_res.stdout.strip()
        existing = re.findall(r"'([^']+)'", raw)
        if slot_path not in existing:
            existing.append(slot_path)
        gvar = "[" + ", ".join(f"'{p}'" for p in existing) + "]"
        for args in (
            ["gsettings", "set", item_schema, "name", name],
            ["gsettings", "set", item_schema, "command", cmd],
            ["gsettings", "set", item_schema, "binding", binding],
            ["gsettings", "set", base_schema, "custom-keybindings", gvar],
        ):
            subprocess.run(args, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=5, check=True)
        return {"ok": True, "name": name, "binding": binding, "command": cmd, "slot_path": slot_path}
    except (OSError, subprocess.SubprocessError) as exc:
        return {"ok": False, "error": str(exc)}


@dataclass(frozen=True)
class AudioEndpoint:
    """Single PipeWire audio sink, source, or active playback stream."""

    kind: str  # "sink" | "source" | "app"
    node_id: int
    node_name: str
    description: str
    is_default: bool = False
    serial: str = ""
    application_name: str = ""

    @property
    def selector_id(self) -> str:
        if self.kind == "app":
            return f"app:{self.node_name}"
        return self.node_name

    @property
    def display_label(self) -> str:
        if self.kind == "app":
            app_lbl = self.application_name or self.description or self.node_name
            return f"App: {app_lbl}"
        tag = " (Default)" if self.is_default else ""
        return f"{self.description or self.node_name}{tag}"


@dataclass
class PipeWireAudioInventory:
    """Snapshot of active PipeWire output sinks, microphones, and audio apps."""

    sinks: list[AudioEndpoint] = field(default_factory=list)
    sources: list[AudioEndpoint] = field(default_factory=list)
    apps: list[AudioEndpoint] = field(default_factory=list)
    default_sink_name: str = ""
    default_source_name: str = ""
    pipewire_active: bool = False
    error: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "pipewire_active": self.pipewire_active,
            "default_sink_name": self.default_sink_name,
            "default_source_name": self.default_source_name,
            "sinks": [asdict(s) for s in self.sinks],
            "sources": [asdict(s) for s in self.sources],
            "apps": [asdict(a) for a in self.apps],
            "error": self.error,
        }


def _inspect_wpctl_default_node_name(target: str) -> str:
    if not shutil.which("wpctl"):
        return ""
    try:
        res = subprocess.run(
            ["wpctl", "inspect", target],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=3,
        )
        if res.returncode != 0:
            return ""
        for line in res.stdout.splitlines():
            m = re.search(r'node\.name\s*=\s*"([^"]+)"', line)
            if m:
                return m.group(1).strip()
    except (OSError, subprocess.SubprocessError):
        return ""
    return ""


def parse_pw_dump_inventory(
    objects: Sequence[Mapping[str, Any]],
    *,
    default_sink_name: str = "",
    default_source_name: str = "",
) -> PipeWireAudioInventory:
    """Parse raw `pw-dump` JSON objects into structured sinks, sources, and apps."""
    sinks: list[AudioEndpoint] = []
    sources: list[AudioEndpoint] = []
    apps: list[AudioEndpoint] = []
    seen_apps: set[str] = set()

    for obj in objects:
        if not isinstance(obj, Mapping):
            continue
        info = obj.get("info")
        if not isinstance(info, Mapping):
            continue
        props = info.get("props")
        if not isinstance(props, Mapping):
            continue
        media_class = str(props.get("media.class", "") or "")
        node_name = str(props.get("node.name", "") or "").strip()
        if not node_name:
            continue
        node_id = int(obj.get("id", 0) or 0)
        desc = str(
            props.get("node.description")
            or props.get("node.nick")
            or props.get("application.name")
            or node_name
        ).strip()
        serial = str(props.get("object.serial", "") or "")

        if media_class == "Audio/Sink":
            sinks.append(
                AudioEndpoint(
                    kind="sink",
                    node_id=node_id,
                    node_name=node_name,
                    description=desc,
                    is_default=(bool(default_sink_name) and node_name == default_sink_name),
                    serial=serial,
                )
            )
        elif media_class == "Audio/Source":
            sources.append(
                AudioEndpoint(
                    kind="source",
                    node_id=node_id,
                    node_name=node_name,
                    description=desc,
                    is_default=(bool(default_source_name) and node_name == default_source_name),
                    serial=serial,
                )
            )
        elif media_class == "Stream/Output/Audio":
            app_name = str(props.get("application.name") or desc).strip()
            if node_name.startswith("gem_capture_"):
                continue
            if node_name in seen_apps:
                continue
            seen_apps.add(node_name)
            apps.append(
                AudioEndpoint(
                    kind="app",
                    node_id=node_id,
                    node_name=node_name,
                    description=desc,
                    serial=serial,
                    application_name=app_name,
                )
            )

    sinks.sort(key=lambda e: (not e.is_default, e.description.lower()))
    sources.sort(key=lambda e: (not e.is_default, e.description.lower()))
    apps.sort(key=lambda e: e.display_label.lower())
    return PipeWireAudioInventory(
        sinks=sinks,
        sources=sources,
        apps=apps,
        default_sink_name=default_sink_name,
        default_source_name=default_source_name,
        pipewire_active=True,
    )


def discover_pipewire_audio() -> PipeWireAudioInventory:
    """Query live PipeWire sinks, microphones, and playback streams."""
    if not shutil.which("pw-dump"):
        return PipeWireAudioInventory(pipewire_active=False, error="pw-dump not found in PATH")
    try:
        res = subprocess.run(
            ["pw-dump"],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=4,
        )
        if res.returncode != 0:
            return PipeWireAudioInventory(
                pipewire_active=False,
                error=(res.stderr or "pw-dump failed").strip(),
            )
        raw = json.loads(res.stdout or "[]")
        def_sink = _inspect_wpctl_default_node_name("@DEFAULT_AUDIO_SINK@")
        def_src = _inspect_wpctl_default_node_name("@DEFAULT_AUDIO_SOURCE@")
        return parse_pw_dump_inventory(
            raw,
            default_sink_name=def_sink,
            default_source_name=def_src,
        )
    except (OSError, subprocess.SubprocessError, json.JSONDecodeError) as exc:
        return PipeWireAudioInventory(pipewire_active=False, error=str(exc))


@dataclass
class GemCaptureConfig:
    """Complete configuration for a GEM Capture recording session."""

    output_path: str = ""
    output_dir: str = str(DEFAULT_OUTPUT_DIR)
    fmt: str = "mp4"  # mp4 | mkv | webm | m4a | wav
    fps: int = 30
    quality: str = "high"  # standard | high | studio
    audio_only: bool = False
    desktop_audio: bool = True
    desktop_device: str = "default"  # "default" | <sink node.name> | "app:<node.name>"
    desktop_gain: float = 1.0
    mic_audio: bool = False
    mic_device: str = "default"  # "default" | <source node.name>
    mic_gain: float = 1.0
    show_cursor: bool = True
    source_types: int = 3  # 1=Monitor, 2=Window, 3=Monitor|Window
    remember_selection: bool = False
    countdown_seconds: int = 0
    max_width: int = 0  # 0 = native capture resolution
    test_pattern: bool = False  # Synthetic video source (for headless verification/CI)
    verify_after_stop: bool = True

    def normalized(self) -> "GemCaptureConfig":
        fmt = str(self.fmt or "mp4").lower().lstrip(".")
        if fmt not in CAPTURE_FORMATS:
            fmt = "mp4"
        audio_only = bool(self.audio_only) or fmt in ("m4a", "wav")
        if audio_only and fmt not in ("m4a", "wav"):
            fmt = "m4a"
        fps = int(self.fps or 30)
        if fps < 5 or fps > 120:
            fps = 30
        quality = str(self.quality or "high").lower()
        if quality not in CAPTURE_QUALITIES:
            quality = "high"
        out_dir = Path(self.output_dir or DEFAULT_OUTPUT_DIR).expanduser()
        out_path = str(self.output_path or "").strip()
        if not out_path:
            stamp = _dt.datetime.now().strftime("%Y%m%d-%H%M%S")
            prefix = "gem-audio" if audio_only else "gem-capture"
            out_path = str(out_dir / f"{prefix}-{stamp}.{fmt}")
        else:
            p = Path(out_path).expanduser()
            if not p.suffix:
                p = p.with_suffix(f".{fmt}")
            out_path = str(p)
        desktop_gain = max(0.0, min(2.0, float(self.desktop_gain)))
        mic_gain = max(0.0, min(2.0, float(self.mic_gain)))
        return GemCaptureConfig(
            output_path=out_path,
            output_dir=str(Path(out_path).parent),
            fmt=fmt,
            fps=fps,
            quality=quality,
            audio_only=audio_only,
            desktop_audio=bool(self.desktop_audio),
            desktop_device=str(self.desktop_device or "default").strip() or "default",
            desktop_gain=desktop_gain,
            mic_audio=bool(self.mic_audio),
            mic_device=str(self.mic_device or "default").strip() or "default",
            mic_gain=mic_gain,
            show_cursor=bool(self.show_cursor),
            source_types=int(self.source_types or 3) & 7 or 3,
            remember_selection=bool(self.remember_selection),
            countdown_seconds=max(0, min(10, int(self.countdown_seconds or 0))),
            max_width=max(0, int(self.max_width or 0)),
            test_pattern=bool(self.test_pattern),
            verify_after_stop=bool(self.verify_after_stop),
        )


def load_capture_state(state_path: Path | None = None) -> dict[str, Any]:
    path = Path(state_path) if state_path else DEFAULT_STATE_PATH
    try:
        if path.exists():
            data = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return data
    except (OSError, json.JSONDecodeError):
        pass
    return {}


def save_capture_state(data: Mapping[str, Any], state_path: Path | None = None) -> None:
    path = Path(state_path) if state_path else DEFAULT_STATE_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(dict(data), indent=2, sort_keys=True) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def _desktop_audio_src_fragment(device: str) -> str:
    dev = (device or "default").strip()
    if dev == "default" or not dev:
        return (
            'pipewiresrc name=desk_src do-timestamp=true '
            'stream-properties="props,stream.capture.sink=true,'
            'media.class=Stream/Input/Audio,node.name=gem_capture_desktop"'
        )
    if dev.startswith("app:"):
        target = _sanitize_pw_identifier(dev[4:])
        return (
            f'pipewiresrc name=desk_src do-timestamp=true target-object="{_escape_gst_string(target)}" '
            'stream-properties="props,media.class=Stream/Input/Audio,node.name=gem_capture_app"'
        )
    clean_sink = _sanitize_pw_identifier(dev)
    monitor = clean_sink if clean_sink.endswith(".monitor") else f"{clean_sink}.monitor"
    return f'pulsesrc name=desk_src device="{_escape_gst_string(monitor)}" do-timestamp=true'


def _mic_audio_src_fragment(device: str) -> str:
    dev = (device or "default").strip()
    if dev == "default" or not dev:
        return (
            'pipewiresrc name=mic_src do-timestamp=true '
            'stream-properties="props,media.class=Stream/Input/Audio,node.name=gem_capture_mic"'
        )
    clean_src = _sanitize_pw_identifier(dev)
    return f'pulsesrc name=mic_src device="{_escape_gst_string(clean_src)}" do-timestamp=true'


def build_pipeline_description(
    config: GemCaptureConfig,
    *,
    pw_fd: int | None = None,
    pw_node_id: int | None = None,
) -> str:
    """Build deterministic GStreamer 1.0 launch string for video + PipeWire audio."""
    cfg = config.normalized()
    out_loc = _escape_gst_string(cfg.output_path)
    q = CAPTURE_QUALITIES[cfg.quality]
    has_audio = cfg.desktop_audio or cfg.mic_audio or cfg.audio_only
    parts: list[str] = []

    # 1. Muxer / File sink
    if cfg.fmt == "mp4" or cfg.fmt == "m4a":
        parts.append(
            f'mp4mux name=mux fragment-duration=500 fragment-mode=first-moov-then-finalise '
            f'! filesink name=file_sink location="{out_loc}"'
        )
    elif cfg.fmt == "mkv":
        parts.append(f'matroskamux name=mux ! filesink name=file_sink location="{out_loc}"')
    elif cfg.fmt == "webm":
        parts.append(f'webmmux name=mux ! filesink name=file_sink location="{out_loc}"')
    elif cfg.fmt == "wav":
        parts.append(f'wavenc name=mux ! filesink name=file_sink location="{out_loc}"')

    # 2. Video branch (unless audio-only)
    if not cfg.audio_only:
        if cfg.test_pattern:
            vid_src = (
                f"videotestsrc name=vid_src is-live=true pattern=smpte "
                f"! video/x-raw,width=1280,height=720,framerate={cfg.fps}/1"
            )
        else:
            if pw_fd is None or pw_node_id is None:
                raise ValueError("Portal PipeWire fd and node_id are required unless test_pattern=True or audio_only=True")
            vid_src = (
                f"pipewiresrc name=vid_src fd={int(pw_fd)} path={int(pw_node_id)} "
                f"do-timestamp=true keepalive-time=1000"
            )

        scale_stage = ""
        if cfg.max_width > 0:
            scale_stage = f"! videoscale ! video/x-raw,width={cfg.max_width},pixel-aspect-ratio=1/1 "

        if cfg.fmt == "webm":
            bps = int(q["bitrate_kbps"]) * 1000
            enc = f"vp8enc name=vid_enc deadline=1 cpu-used=4 target-bitrate={bps} threads=4"
        else:
            keyint = max(30, cfg.fps * 2)
            enc = (
                f"x264enc name=vid_enc speed-preset={q['x264_preset']} tune=zerolatency "
                f"bitrate={int(q['bitrate_kbps'])} key-int-max={keyint} "
                f"! video/x-h264,profile=main ! h264parse"
            )

        parts.append(
            f"{vid_src} ! videoconvert {scale_stage}"
            f"! videorate ! video/x-raw,format=I420,framerate={cfg.fps}/1 "
            f"! queue name=vid_q max-size-buffers=0 max-size-time=2000000000 leaky=downstream "
            f"! {enc} ! queue ! mux."
        )

    # 3. Audio branch (real-time PipeWire sink monitor + optional mic via live audiomixer)
    if has_audio:
        if cfg.fmt == "wav":
            aud_enc = "audioconvert ! audio/x-raw,format=S16LE,rate=48000,channels=2 ! queue ! mux."
        elif cfg.fmt in ("mkv", "webm"):
            aud_enc = "opusenc name=aud_enc bitrate=128000 ! queue ! mux."
        else:
            aac_bps = 256000 if cfg.audio_only else 192000
            aud_enc = f"avenc_aac name=aud_enc bitrate={aac_bps} ! aacparse ! queue ! mux."

        parts.append(
            "audiomixer name=audio_mix latency=100000000 force-live=true "
            "! audioconvert ! audioresample ! audio/x-raw,rate=48000,channels=2 "
            f"! {aud_enc}"
        )
        # Silent clock anchor keeps the audio timeline continuous even when no app is playing audio.
        parts.append(
            "audiotestsrc name=audio_clock is-live=true wave=silence "
            "! audio/x-raw,rate=48000,channels=2 ! queue ! audio_mix."
        )

        if cfg.desktop_audio or (cfg.audio_only and not cfg.mic_audio):
            desk_src = _desktop_audio_src_fragment(cfg.desktop_device)
            parts.append(
                f"{desk_src} ! audioconvert ! audioresample ! audio/x-raw,rate=48000,channels=2 "
                f"! volume name=desk_vol volume={cfg.desktop_gain:.2f} "
                f"! level name=desk_lvl interval=100000000 post-messages=true "
                f"! queue leaky=downstream ! audio_mix."
            )

        if cfg.mic_audio:
            mic_src = _mic_audio_src_fragment(cfg.mic_device)
            parts.append(
                f"{mic_src} ! audioconvert ! audioresample ! audio/x-raw,rate=48000,channels=2 "
                f"! volume name=mic_vol volume={cfg.mic_gain:.2f} "
                f"! level name=mic_lvl interval=100000000 post-messages=true "
                f"! queue leaky=downstream ! audio_mix."
            )

    return " ".join(parts)


def build_audio_meter_pipeline(
    *,
    desktop_audio: bool = True,
    desktop_device: str = "default",
    desktop_gain: float = 1.0,
    mic_audio: bool = False,
    mic_device: str = "default",
    mic_gain: float = 1.0,
) -> str:
    """Build lightweight live stereo dB preview pipeline (writes nowhere; meters only)."""
    parts: list[str] = []
    if desktop_audio:
        desk_src = _desktop_audio_src_fragment(desktop_device)
        parts.append(
            f"{desk_src} ! audioconvert ! audioresample ! audio/x-raw,rate=48000,channels=2 "
            f"! volume name=desk_vol volume={max(0.0, min(2.0, float(desktop_gain))):.2f} "
            f"! level name=desk_lvl interval=100000000 post-messages=true "
            f"! fakesink sync=false"
        )
    if mic_audio:
        mic_src = _mic_audio_src_fragment(mic_device)
        parts.append(
            f"{mic_src} ! audioconvert ! audioresample ! audio/x-raw,rate=48000,channels=2 "
            f"! volume name=mic_vol volume={max(0.0, min(2.0, float(mic_gain))):.2f} "
            f"! level name=mic_lvl interval=100000000 post-messages=true "
            f"! fakesink sync=false"
        )
    return " ".join(parts)


def db_to_meter_fraction(db_value: float, floor_db: float = -60.0) -> float:
    """Map decibel RMS value in [floor_db, 0] to normalized UI bar fraction [0.0, 1.0]."""
    if not math.isfinite(db_value) or db_value <= floor_db:
        return 0.0
    if db_value >= 0.0:
        return 1.0
    return max(0.0, min(1.0, (db_value - floor_db) / abs(floor_db)))


def compute_sha384(path: Path) -> str:
    h = hashlib.sha384()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def verify_recording(file_path: str | Path, *, run_volumedetect: bool = True) -> dict[str, Any]:
    """Audit a finished recording using ffprobe + ffmpeg volumedetect + SHA-384."""
    p = Path(file_path).expanduser()
    if not p.exists():
        return {"ok": False, "path": str(p), "error": "Recording file not found"}

    size_bytes = p.stat().st_size
    sha384 = compute_sha384(p) if size_bytes > 0 else ""
    result: dict[str, Any] = {
        "ok": size_bytes > 0,
        "path": str(p),
        "filename": p.name,
        "size_bytes": size_bytes,
        "sha384": sha384,
        "duration_s": 0.0,
        "has_video": False,
        "has_audio": False,
        "video_codec": "",
        "audio_codec": "",
        "width": 0,
        "height": 0,
        "audio_sample_rate": 0,
        "audio_channels": 0,
        "audio_mean_db": None,
        "audio_max_db": None,
        "audio_active": False,
        "verified_at": _utc_now_iso(),
        "constitutional": dict(CONSTITUTIONAL_INVARIANTS),
    }

    if shutil.which("ffprobe") and size_bytes > 0:
        try:
            probe = subprocess.run(
                [
                    "ffprobe",
                    "-v",
                    "quiet",
                    "-print_format",
                    "json",
                    "-show_streams",
                    "-show_format",
                    str(p),
                ],
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                timeout=10,
            )
            if probe.returncode == 0:
                meta = json.loads(probe.stdout or "{}")
                fmt = meta.get("format") or {}
                if fmt.get("duration"):
                    result["duration_s"] = round(float(fmt["duration"]), 2)
                for st in meta.get("streams") or []:
                    ctype = st.get("codec_type")
                    if ctype == "video":
                        result["has_video"] = True
                        result["video_codec"] = str(st.get("codec_name") or "")
                        result["width"] = int(st.get("width") or 0)
                        result["height"] = int(st.get("height") or 0)
                        if not result["duration_s"] and st.get("duration"):
                            result["duration_s"] = round(float(st["duration"]), 2)
                    elif ctype == "audio":
                        result["has_audio"] = True
                        result["audio_codec"] = str(st.get("codec_name") or "")
                        result["audio_sample_rate"] = int(st.get("sample_rate") or 0)
                        result["audio_channels"] = int(st.get("channels") or 0)
                        if not result["duration_s"] and st.get("duration"):
                            result["duration_s"] = round(float(st["duration"]), 2)
        except (OSError, subprocess.SubprocessError, ValueError, json.JSONDecodeError) as exc:
            result["probe_error"] = str(exc)

    if run_volumedetect and result["has_audio"] and shutil.which("ffmpeg"):
        try:
            vd = subprocess.run(
                [
                    "ffmpeg",
                    "-hide_banner",
                    "-i",
                    str(p),
                    "-vn",
                    "-af",
                    "volumedetect",
                    "-f",
                    "null",
                    "-",
                ],
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                timeout=20,
            )
            m_mean = _VOLUME_MEAN_RE.search(vd.stderr or "")
            m_max = _VOLUME_MAX_RE.search(vd.stderr or "")
            if m_mean:
                result["audio_mean_db"] = float(m_mean.group(1))
            if m_max:
                result["audio_max_db"] = float(m_max.group(1))
            if result["audio_max_db"] is not None:
                result["audio_active"] = result["audio_max_db"] > -75.0
        except (OSError, subprocess.SubprocessError, ValueError) as exc:
            result["volumedetect_error"] = str(exc)

    return result


class CaptureLedger:
    """Append-only SHA-384 JSONL ledger of completed GEM Capture recordings."""

    def __init__(self, path: Path | None = None) -> None:
        self.path = Path(path) if path else DEFAULT_LEDGER_PATH

    def append(self, receipt: Mapping[str, Any]) -> dict[str, Any]:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        record = {
            "contract": CAPTURE_CONTRACT,
            "recorded_at": receipt.get("verified_at") or _utc_now_iso(),
            **dict(receipt),
        }
        with self.path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(record, sort_keys=True) + "\n")
        return record

    def list_recent(self, limit: int = 25) -> list[dict[str, Any]]:
        if not self.path.exists():
            return []
        rows: list[dict[str, Any]] = []
        try:
            for line in self.path.read_text(encoding="utf-8").splitlines():
                line = line.strip()
                if not line:
                    continue
                try:
                    item = json.loads(line)
                    if isinstance(item, dict):
                        rows.append(item)
                except json.JSONDecodeError:
                    continue
        except OSError:
            return []
        rows.reverse()
        return rows[: max(1, int(limit))]


def write_active_session_file(info: Mapping[str, Any], path: Path | None = None) -> None:
    target = Path(path) if path else DEFAULT_ACTIVE_PATH
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_suffix(".tmp")
    tmp.write_text(json.dumps(dict(info), indent=2, sort_keys=True) + "\n", encoding="utf-8")
    os.replace(tmp, target)


def read_active_session_file(path: Path | None = None) -> dict[str, Any] | None:
    target = Path(path) if path else DEFAULT_ACTIVE_PATH
    if not target.exists():
        return None
    try:
        data = json.loads(target.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            return None
        pid = int(data.get("pid") or 0)
        if pid > 0:
            try:
                os.kill(pid, 0)
            except OSError:
                target.unlink(missing_ok=True)
                return None
        return data
    except (OSError, ValueError, json.JSONDecodeError):
        return None


def clear_active_session_file(path: Path | None = None) -> None:
    target = Path(path) if path else DEFAULT_ACTIVE_PATH
    try:
        target.unlink(missing_ok=True)
    except OSError:
        pass


def stop_active_recording(timeout_s: float = 8.0, path: Path | None = None) -> dict[str, Any]:
    """Signal any active GEM Capture process with SIGINT for graceful EOS finalize."""
    active = read_active_session_file(path)
    if not active:
        return {"ok": False, "stopped": False, "reason": "No active GEM Capture recording found."}
    pid = int(active.get("pid") or 0)
    if pid <= 0:
        clear_active_session_file(path)
        return {"ok": False, "stopped": False, "reason": "Invalid active recording PID."}
    try:
        os.kill(pid, signal.SIGINT)
    except OSError as exc:
        clear_active_session_file(path)
        return {"ok": False, "stopped": False, "reason": str(exc)}
    deadline = time.monotonic() + max(1.0, float(timeout_s))
    while time.monotonic() < deadline:
        if read_active_session_file(path) is None:
            return {
                "ok": True,
                "stopped": True,
                "pid": pid,
                "output_path": active.get("output_path", ""),
            }
        time.sleep(0.15)
    return {
        "ok": True,
        "stopped": False,
        "pid": pid,
        "output_path": active.get("output_path", ""),
        "note": "SIGINT sent; recording is still finalizing.",
    }


@dataclass
class PortalStreamGrant:
    """Active xdg-desktop-portal ScreenCast PipeWire grant."""

    session_handle: str
    pw_fd: int
    node_id: int
    stream_properties: dict[str, Any] = field(default_factory=dict)
    restore_token: str = ""


class WaylandPortalScreenCast:
    """Async/sync Gio.DBus client for `org.freedesktop.portal.ScreenCast`."""

    def __init__(self) -> None:
        self._bus: Any = None
        self._session_handle: str = ""
        self._pw_fd: int | None = None
        self._sub_ids: list[int] = []

    def _ensure_bus(self) -> Any:
        from gi.repository import Gio

        if self._bus is None:
            self._bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        return self._bus

    def _request_path(self, token: str) -> str:
        bus = self._ensure_bus()
        unique = bus.get_unique_name().lstrip(":").replace(".", "_")
        return f"/org/freedesktop/portal/desktop/request/{unique}/{token}"

    def _subscribe_once(self, req_path: str, callback: Callable[[int, dict[str, Any]], None]) -> int:
        from gi.repository import Gio

        bus = self._ensure_bus()
        sub_holder: list[int] = []

        def _on_signal(_conn: Any, _sender: Any, _obj: Any, _iface: Any, _sig: Any, params: Any) -> None:
            if sub_holder:
                sid = sub_holder[0]
                try:
                    bus.signal_unsubscribe(sid)
                except Exception:
                    pass
                if sid in self._sub_ids:
                    self._sub_ids.remove(sid)
            unpacked = params.unpack()
            response_code = int(unpacked[0])
            results = dict(unpacked[1]) if len(unpacked) > 1 and isinstance(unpacked[1], Mapping) else {}
            callback(response_code, results)

        sid = bus.signal_subscribe(
            PORTAL_BUS_NAME,
            PORTAL_REQUEST_IFACE,
            "Response",
            req_path,
            None,
            Gio.DBusSignalFlags.NO_MATCH_RULE,
            _on_signal,
        )
        sub_holder.append(sid)
        self._sub_ids.append(sid)
        return sid

    def acquire_async(
        self,
        *,
        source_types: int = 3,
        show_cursor: bool = True,
        remember_selection: bool = False,
        restore_token: str = "",
        parent_window: str = "",
        on_ready: Callable[[PortalStreamGrant], None],
        on_cancelled: Callable[[str], None],
        on_error: Callable[[str], None],
    ) -> None:
        """Negotiate CreateSession -> SelectSources -> Start -> OpenPipeWireRemote."""
        from gi.repository import Gio, GLib

        try:
            bus = self._ensure_bus()
        except Exception as exc:
            on_error(f"Session D-Bus unavailable: {exc}")
            return

        tok1 = f"gemcap_{secrets.token_hex(6)}"
        ses_tok = f"gemcap_ses_{secrets.token_hex(6)}"
        req1 = self._request_path(tok1)

        def _after_start(code: int, results: dict[str, Any]) -> None:
            if code != 0:
                self.close()
                on_cancelled("Screen selection cancelled.")
                return
            streams = results.get("streams") or []
            if not streams:
                self.close()
                on_error("Portal returned zero PipeWire video streams.")
                return
            first = streams[0]
            node_id = int(first[0])
            props = dict(first[1]) if len(first) > 1 and isinstance(first[1], Mapping) else {}
            new_token = str(results.get("restore_token") or "")
            try:
                variant, fd_list = bus.call_with_unix_fd_list_sync(
                    PORTAL_BUS_NAME,
                    PORTAL_OBJECT_PATH,
                    PORTAL_SCREENCAST_IFACE,
                    "OpenPipeWireRemote",
                    GLib.Variant("(oa{sv})", (self._session_handle, {})),
                    GLib.VariantType("(h)"),
                    Gio.DBusCallFlags.NONE,
                    15000,
                    None,
                    None,
                )
                fd_index = int(variant.unpack()[0])
                fds = fd_list.steal_fds() if fd_list is not None else []
                if fd_index >= len(fds):
                    raise RuntimeError("Portal OpenPipeWireRemote did not provide a valid file descriptor.")
                pw_fd = int(fds[fd_index])
                for idx, extra_fd in enumerate(fds):
                    if idx != fd_index:
                        try:
                            os.close(extra_fd)
                        except OSError:
                            pass
                self._pw_fd = pw_fd
                on_ready(
                    PortalStreamGrant(
                        session_handle=self._session_handle,
                        pw_fd=pw_fd,
                        node_id=node_id,
                        stream_properties=props,
                        restore_token=new_token,
                    )
                )
            except Exception as exc:
                self.close()
                on_error(f"OpenPipeWireRemote failed: {exc}")

        def _after_select(code: int, _results: dict[str, Any]) -> None:
            if code != 0:
                self.close()
                on_cancelled("Source configuration cancelled.")
                return
            tok3 = f"gemcap_{secrets.token_hex(6)}"
            req3 = self._request_path(tok3)
            self._subscribe_once(req3, _after_start)
            opts3 = {"handle_token": GLib.Variant("s", tok3)}
            try:
                bus.call_sync(
                    PORTAL_BUS_NAME,
                    PORTAL_OBJECT_PATH,
                    PORTAL_SCREENCAST_IFACE,
                    "Start",
                    GLib.Variant("(osa{sv})", (self._session_handle, str(parent_window or ""), opts3)),
                    None,
                    Gio.DBusCallFlags.NONE,
                    15000,
                    None,
                )
            except Exception as exc:
                self.close()
                on_error(f"Portal Start failed: {exc}")

        def _after_create(code: int, results: dict[str, Any]) -> None:
            if code != 0:
                on_cancelled("Portal session creation cancelled.")
                return
            self._session_handle = str(results.get("session_handle") or "")
            if not self._session_handle:
                on_error("Portal CreateSession returned empty session_handle.")
                return
            tok2 = f"gemcap_{secrets.token_hex(6)}"
            req2 = self._request_path(tok2)
            self._subscribe_once(req2, _after_select)
            opts2: dict[str, Any] = {
                "handle_token": GLib.Variant("s", tok2),
                "types": GLib.Variant("u", int(source_types or 3)),
                "multiple": GLib.Variant("b", False),
                "cursor_mode": GLib.Variant("u", 2 if show_cursor else 1),
            }
            if remember_selection:
                opts2["persist_mode"] = GLib.Variant("u", 2)
                if restore_token:
                    opts2["restore_token"] = GLib.Variant("s", restore_token)
            try:
                bus.call_sync(
                    PORTAL_BUS_NAME,
                    PORTAL_OBJECT_PATH,
                    PORTAL_SCREENCAST_IFACE,
                    "SelectSources",
                    GLib.Variant("(oa{sv})", (self._session_handle, opts2)),
                    None,
                    Gio.DBusCallFlags.NONE,
                    15000,
                    None,
                )
            except Exception as exc:
                self.close()
                on_error(f"Portal SelectSources failed: {exc}")

        self._subscribe_once(req1, _after_create)
        opts1 = {
            "handle_token": GLib.Variant("s", tok1),
            "session_handle_token": GLib.Variant("s", ses_tok),
        }
        try:
            bus.call_sync(
                PORTAL_BUS_NAME,
                PORTAL_OBJECT_PATH,
                PORTAL_SCREENCAST_IFACE,
                "CreateSession",
                GLib.Variant("(a{sv})", (opts1,)),
                None,
                Gio.DBusCallFlags.NONE,
                15000,
                None,
            )
        except Exception as exc:
            self.close()
            on_error(f"Portal CreateSession failed: {exc}")

    def acquire_sync(
        self,
        *,
        source_types: int = 3,
        show_cursor: bool = True,
        remember_selection: bool = False,
        restore_token: str = "",
        timeout_s: float = 120.0,
    ) -> PortalStreamGrant:
        """Blocking wrapper around `acquire_async` for CLI invocations."""
        from gi.repository import GLib

        loop = GLib.MainLoop()
        outcome: dict[str, Any] = {}

        def _ready(grant: PortalStreamGrant) -> None:
            outcome["grant"] = grant
            loop.quit()

        def _cancel(msg: str) -> None:
            outcome["cancelled"] = msg
            loop.quit()

        def _err(msg: str) -> None:
            outcome["error"] = msg
            loop.quit()

        def _timeout() -> bool:
            outcome["error"] = "Timed out waiting for Wayland screen picker."
            loop.quit()
            return False

        tid = GLib.timeout_add_seconds(max(5, int(timeout_s)), _timeout)
        self.acquire_async(
            source_types=source_types,
            show_cursor=show_cursor,
            remember_selection=remember_selection,
            restore_token=restore_token,
            on_ready=_ready,
            on_cancelled=_cancel,
            on_error=_err,
        )
        loop.run()
        GLib.source_remove(tid)
        if "grant" in outcome:
            return outcome["grant"]
        if "cancelled" in outcome:
            raise InterruptedError(outcome["cancelled"])
        raise RuntimeError(outcome.get("error", "Unknown portal failure"))

    def close(self) -> None:
        from gi.repository import Gio

        if self._bus is not None:
            for sid in list(self._sub_ids):
                try:
                    self._bus.signal_unsubscribe(sid)
                except Exception:
                    pass
            self._sub_ids.clear()
            if self._session_handle:
                try:
                    self._bus.call_sync(
                        PORTAL_BUS_NAME,
                        self._session_handle,
                        PORTAL_SESSION_IFACE,
                        "Close",
                        None,
                        None,
                        Gio.DBusCallFlags.NONE,
                        3000,
                        None,
                    )
                except Exception:
                    pass
        self._session_handle = ""
        if self._pw_fd is not None:
            try:
                os.close(self._pw_fd)
            except OSError:
                pass
            self._pw_fd = None


class AudioMeterMonitor:
    """Lightweight pre-record live PipeWire stereo level monitor (writes nothing)."""

    def __init__(self, on_level: Callable[[str, float], None]) -> None:
        self._on_level = on_level
        self._pipeline: Any = None
        self._bus: Any = None
        self._watch_connected = False

    @property
    def active(self) -> bool:
        return self._pipeline is not None

    def start(
        self,
        *,
        desktop_audio: bool,
        desktop_device: str,
        desktop_gain: float,
        mic_audio: bool,
        mic_device: str,
        mic_gain: float,
    ) -> bool:
        self.stop()
        pipe_str = build_audio_meter_pipeline(
            desktop_audio=desktop_audio,
            desktop_device=desktop_device,
            desktop_gain=desktop_gain,
            mic_audio=mic_audio,
            mic_device=mic_device,
            mic_gain=mic_gain,
        )
        if not pipe_str:
            return False
        import gi

        gi.require_version("Gst", "1.0")
        from gi.repository import Gst

        Gst.init(None)
        pipe = Gst.parse_launch(pipe_str)
        bus = pipe.get_bus()
        bus.add_signal_watch()
        bus.connect("message::element", self._on_bus_element)
        self._pipeline = pipe
        self._bus = bus
        self._watch_connected = True
        pipe.set_state(Gst.State.PLAYING)
        return True

    def _on_bus_element(self, _bus: Any, msg: Any) -> None:
        src = msg.src
        if not src:
            return
        name = src.get_name()
        if name not in ("desk_lvl", "mic_lvl"):
            return
        st = msg.get_structure()
        if not st or not st.has_field("rms"):
            return
        vals = st.get_value("rms")
        if not vals:
            return
        db = max(float(v) for v in vals)
        channel = "desktop" if name == "desk_lvl" else "mic"
        self._on_level(channel, db)

    def set_gain(self, channel: str, gain: float) -> None:
        if self._pipeline is None:
            return
        elem_name = "desk_vol" if channel == "desktop" else "mic_vol"
        elem = self._pipeline.get_by_name(elem_name)
        if elem is not None:
            elem.set_property("volume", max(0.0, min(2.0, float(gain))))

    def stop(self) -> None:
        if self._bus is not None and self._watch_connected:
            try:
                self._bus.remove_signal_watch()
            except Exception:
                pass
        self._watch_connected = False
        self._bus = None
        if self._pipeline is not None:
            try:
                from gi.repository import Gst

                self._pipeline.set_state(Gst.State.NULL)
            except Exception:
                pass
            self._pipeline = None


class GemCaptureEngine:
    """Event-driven GStreamer + Wayland Portal + PipeWire recording controller."""

    def __init__(
        self,
        *,
        on_state_change: Callable[[str, str], None] | None = None,
        on_level: Callable[[str, float], None] | None = None,
        on_finished: Callable[[dict[str, Any]], None] | None = None,
        on_error: Callable[[str], None] | None = None,
        ledger: CaptureLedger | None = None,
        state_path: Path | None = None,
        active_path: Path | None = None,
    ) -> None:
        self._on_state_change = on_state_change or (lambda _s, _m: None)
        self._on_level = on_level or (lambda _ch, _db: None)
        self._on_finished = on_finished or (lambda _r: None)
        self._on_error = on_error or (lambda _e: None)
        self.ledger = ledger or CaptureLedger()
        self.state_path = state_path or DEFAULT_STATE_PATH
        self.active_path = active_path or DEFAULT_ACTIVE_PATH

        self.state: str = "IDLE"  # IDLE | PICKING | RECORDING | FINALIZING
        self.config: GemCaptureConfig | None = None
        self.started_monotonic: float = 0.0
        self.last_receipt: dict[str, Any] | None = None

        self._portal: WaylandPortalScreenCast | None = None
        self._pipeline: Any = None
        self._bus: Any = None
        self._eos_watchdog_id: int = 0
        self._stopping: bool = False

    def _set_state(self, new_state: str, detail: str = "") -> None:
        self.state = new_state
        self._on_state_change(new_state, detail)

    @property
    def elapsed_seconds(self) -> float:
        if self.state in ("RECORDING", "FINALIZING") and self.started_monotonic > 0:
            return max(0.0, time.monotonic() - self.started_monotonic)
        return 0.0

    def start_async(self, config: GemCaptureConfig) -> None:
        """Start recording asynchronously on the active GLib main loop."""
        if self.state != "IDLE":
            self._on_error(f"Recorder is busy ({self.state}).")
            return
        cfg = config.normalized()
        self.config = cfg
        Path(cfg.output_path).parent.mkdir(parents=True, exist_ok=True)
        self._stopping = False

        if cfg.audio_only or cfg.test_pattern:
            self._launch_pipeline(cfg, pw_fd=None, pw_node_id=None)
            return

        self._set_state("PICKING", "Select a screen or window in the Wayland picker...")
        saved = load_capture_state(self.state_path)
        restore_tok = str(saved.get("restore_token") or "") if cfg.remember_selection else ""
        self._portal = WaylandPortalScreenCast()

        def _on_ready(grant: PortalStreamGrant) -> None:
            if cfg.remember_selection and grant.restore_token:
                saved["restore_token"] = grant.restore_token
                try:
                    save_capture_state(saved, self.state_path)
                except OSError:
                    pass
            self._launch_pipeline(cfg, pw_fd=grant.pw_fd, pw_node_id=grant.node_id)

        def _on_cancel(msg: str) -> None:
            self._cleanup_portal()
            self._set_state("IDLE", msg)

        def _on_err(msg: str) -> None:
            self._cleanup_portal()
            self._set_state("IDLE", msg)
            self._on_error(msg)

        self._portal.acquire_async(
            source_types=cfg.source_types,
            show_cursor=cfg.show_cursor,
            remember_selection=cfg.remember_selection,
            restore_token=restore_tok,
            on_ready=_on_ready,
            on_cancelled=_on_cancel,
            on_error=_on_err,
        )

    def _launch_pipeline(
        self,
        cfg: GemCaptureConfig,
        *,
        pw_fd: int | None,
        pw_node_id: int | None,
    ) -> None:
        import gi

        gi.require_version("Gst", "1.0")
        from gi.repository import Gst

        Gst.init(None)
        try:
            desc = build_pipeline_description(cfg, pw_fd=pw_fd, pw_node_id=pw_node_id)
            pipe = Gst.parse_launch(desc)
        except Exception as exc:
            self._cleanup_portal()
            self._set_state("IDLE", f"Pipeline error: {exc}")
            self._on_error(f"GStreamer pipeline build failed: {exc}")
            return

        bus = pipe.get_bus()
        bus.add_signal_watch()
        bus.connect("message::eos", self._on_bus_eos)
        bus.connect("message::error", self._on_bus_error)
        bus.connect("message::element", self._on_bus_element)

        self._pipeline = pipe
        self._bus = bus
        self.started_monotonic = time.monotonic()
        ret = pipe.set_state(Gst.State.PLAYING)
        if ret == Gst.StateChangeReturn.FAILURE:
            self._teardown_pipeline()
            self._cleanup_portal()
            self._set_state("IDLE", "Failed to start GStreamer recording pipeline.")
            self._on_error("GStreamer refused to transition to PLAYING.")
            return

        write_active_session_file(
            {
                "pid": os.getpid(),
                "output_path": cfg.output_path,
                "started_at": _utc_now_iso(),
                "format": cfg.fmt,
                "desktop_audio": cfg.desktop_audio,
                "mic_audio": cfg.mic_audio,
                "audio_only": cfg.audio_only,
            },
            self.active_path,
        )
        mode_lbl = "Audio-only" if cfg.audio_only else f"{cfg.fps} FPS"
        aud_lbl = "Desktop + Mic" if (cfg.desktop_audio and cfg.mic_audio) else (
            "Desktop Audio" if cfg.desktop_audio else ("Mic Only" if cfg.mic_audio else "Video Only")
        )
        self._set_state("RECORDING", f"Recording {mode_lbl} ({aud_lbl}) -> {Path(cfg.output_path).name}")
        if not cfg.test_pattern:
            send_desktop_notification(
                "GEM Capture Recording",
                f"{mode_lbl} · {aud_lbl} -> {Path(cfg.output_path).name}",
            )

    def set_live_gain(self, channel: str, gain: float) -> None:
        """Adjust desktop or microphone volume seamlessly mid-recording."""
        if self._pipeline is None:
            return
        elem_name = "desk_vol" if channel == "desktop" else "mic_vol"
        elem = self._pipeline.get_by_name(elem_name)
        if elem is not None:
            elem.set_property("volume", max(0.0, min(2.0, float(gain))))

    def stop(self) -> None:
        """Request graceful EOS finalization so MP4/MKV/WebM headers flush cleanly."""
        if self.state != "RECORDING" or self._stopping:
            return
        self._stopping = True
        self._set_state("FINALIZING", "Flushing media streams and finalizing container...")
        from gi.repository import GLib, Gst

        if self._pipeline is not None:
            self._pipeline.send_event(Gst.Event.new_eos())
            self._eos_watchdog_id = GLib.timeout_add_seconds(5, self._on_eos_timeout)
        else:
            self._complete_stop()

    def _on_eos_timeout(self) -> bool:
        self._eos_watchdog_id = 0
        self._complete_stop()
        return False

    def _on_bus_eos(self, _bus: Any, _msg: Any) -> None:
        self._complete_stop()

    def _on_bus_error(self, _bus: Any, msg: Any) -> None:
        err, dbg = msg.parse_error()
        text = f"{err} ({dbg})" if dbg else str(err)
        self._teardown_pipeline()
        self._cleanup_portal()
        clear_active_session_file(self.active_path)
        self._set_state("IDLE", f"Recording error: {err}")
        self._on_error(text)

    def _on_bus_element(self, _bus: Any, msg: Any) -> None:
        src = msg.src
        if not src:
            return
        name = src.get_name()
        if name not in ("desk_lvl", "mic_lvl"):
            return
        st = msg.get_structure()
        if not st or not st.has_field("rms"):
            return
        vals = st.get_value("rms")
        if not vals:
            return
        db = max(float(v) for v in vals)
        channel = "desktop" if name == "desk_lvl" else "mic"
        self._on_level(channel, db)

    def _teardown_pipeline(self) -> None:
        from gi.repository import GLib, Gst

        if self._eos_watchdog_id:
            try:
                GLib.source_remove(self._eos_watchdog_id)
            except Exception:
                pass
            self._eos_watchdog_id = 0
        if self._bus is not None:
            try:
                self._bus.remove_signal_watch()
            except Exception:
                pass
            self._bus = None
        if self._pipeline is not None:
            try:
                self._pipeline.set_state(Gst.State.NULL)
            except Exception:
                pass
            self._pipeline = None

    def _cleanup_portal(self) -> None:
        if self._portal is not None:
            try:
                self._portal.close()
            except Exception:
                pass
            self._portal = None

    def _complete_stop(self) -> None:
        cfg = self.config
        self._teardown_pipeline()
        self._cleanup_portal()
        clear_active_session_file(self.active_path)
        if cfg is None:
            self._set_state("IDLE", "Stopped.")
            return

        out_path = cfg.output_path
        verify_flag = cfg.verify_after_stop

        def _audit_worker() -> None:
            if verify_flag:
                receipt = verify_recording(out_path, run_volumedetect=True)
            else:
                p = Path(out_path)
                receipt = {
                    "ok": p.exists() and p.stat().st_size > 0,
                    "path": str(p),
                    "filename": p.name,
                    "size_bytes": p.stat().st_size if p.exists() else 0,
                    "sha384": compute_sha384(p) if p.exists() else "",
                    "verified_at": _utc_now_iso(),
                    "constitutional": dict(CONSTITUTIONAL_INVARIANTS),
                }
            receipt["desktop_audio_enabled"] = cfg.desktop_audio
            receipt["mic_audio_enabled"] = cfg.mic_audio
            receipt["desktop_device"] = cfg.desktop_device
            receipt["mic_device"] = cfg.mic_device
            receipt["format"] = cfg.fmt
            saved_row = self.ledger.append(receipt)
            self.last_receipt = saved_row

            from gi.repository import GLib

            def _deliver() -> bool:
                dur = saved_row.get("duration_s", 0.0)
                aud = ""
                if saved_row.get("has_audio"):
                    mdb = saved_row.get("audio_mean_db")
                    aud = f" | Audio {mdb:.1f} dB" if isinstance(mdb, (int, float)) else " | Audio OK"
                self._set_state("IDLE", f"Saved {Path(out_path).name} ({dur:.1f}s{aud})")
                if not cfg.test_pattern:
                    send_desktop_notification(
                        "GEM Capture Saved",
                        f"{Path(out_path).name} ({dur:.1f}s{aud})",
                    )
                self._on_finished(saved_row)
                return False

            GLib.idle_add(_deliver)

        threading.Thread(target=_audit_worker, daemon=True, name="gem-capture-audit").start()

    def record_blocking(self, config: GemCaptureConfig, *, duration_s: float = 0.0) -> dict[str, Any]:
        """Run a full capture session synchronously for CLI usage (SIGINT stops cleanly)."""
        from gi.repository import GLib

        loop = GLib.MainLoop()
        result_box: dict[str, Any] = {}

        orig_fin = self._on_finished
        orig_err = self._on_error
        orig_state = self._on_state_change

        def _fin(receipt: dict[str, Any]) -> None:
            orig_fin(receipt)
            result_box["receipt"] = receipt
            loop.quit()

        def _err(msg: str) -> None:
            orig_err(msg)
            result_box["error"] = msg
            loop.quit()

        def _st(state: str, detail: str) -> None:
            orig_state(state, detail)
            if state == "IDLE" and "cancelled" in detail.lower():
                result_box["cancelled"] = detail
                loop.quit()
            elif state == "RECORDING" and duration_s > 0:
                GLib.timeout_add(int(duration_s * 1000), lambda: (self.stop(), False)[1])

        self._on_finished = _fin
        self._on_error = _err
        self._on_state_change = _st

        prev_int = signal.getsignal(signal.SIGINT)
        prev_term = signal.getsignal(signal.SIGTERM)

        def _handle_sig(_signum: int, _frame: Any) -> None:
            GLib.idle_add(self.stop)

        try:
            signal.signal(signal.SIGINT, _handle_sig)
            signal.signal(signal.SIGTERM, _handle_sig)
            GLib.idle_add(lambda: (self.start_async(config), False)[1])
            loop.run()
        finally:
            signal.signal(signal.SIGINT, prev_int)
            signal.signal(signal.SIGTERM, prev_term)
            self._on_finished = orig_fin
            self._on_error = orig_err
            self._on_state_change = orig_state

        if "receipt" in result_box:
            return result_box["receipt"]
        if "cancelled" in result_box:
            return {"ok": False, "cancelled": True, "detail": result_box["cancelled"]}
        return {"ok": False, "error": result_box.get("error", "Capture aborted")}
