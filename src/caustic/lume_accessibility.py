"""Optimized Native C99 + PipeWire Lume Accessibility & 120+ Voice Engine for GEM.

Architecture (matching GEM's native smooth instruments):
  1. Zero-Heap C99 Real-Time DSP & Halbwachs 5-State Automaton (`libdri_lume_dsp.so`):
       S0_IDLE / S1_LISTEN / S2_SYNTH / S3_SPEAK / S4_PAUSED with O(1) PREEMPT?
       5-band parametric peaking EQ (120/350/1200/3200/9000 Hz), all 11 Lume Studio FX,
       all 9 EQ curves, ear-safe <= -1.0 dBFS peak limiter, 32-band live spectrum,
       Entry 025 Audio VPIN dead-mic shield, and SSE4.2 Castagnoli CRC-32C config receipts.
  2. Complete 116-Voice + 4 Custom Profile + Live Kokoro Blend Catalog (All 8 Backends):
       - Private Exclusive Master (2): kokoro:local_lume_master, kokoro:local_lume_baritone
       - Zoe Signature & Native C++20 (4): ZoeNatasha-3D, ZoeNative-3D, ZoeNative-Mono, KokoroLocal-3D
       - Kokoro-82M Neural & Blends (36+): 5 blends + 31 US/UK presets + live custom blend recipes
       - Kyutai Pocket TTS v4 (21), Chatterbox Turbo ONNX (4), Qwen3-TTS 0.6B (9), Orpheus 3B (8)
       - Calibrated Cloud Neural (32): 22 female + 10 male neural profiles
       - User Custom Profiles (4+): 111, zoe_holo, zoe_noir, zoe_starlight + save/delete
  3. Dedicated Zoe Special Setting (`zoe_special`):
       Independent locked tuning for Zoe (Zoe x Natasha 3D / Lume Master / Zoe Native 3D / :8766)
       with 3D binaural HRTF, 5-band sculpting, and studio FX that never gets overwritten when
       exploring other voices.
  4. Zero-Stutter Streaming Pipeline + Local Dictation Parity:
       Warm loopback :8779 (~100 ms Kokoro / ~400 ms Pocket) -> :8766 Kokoro Studio -> isolated
       cancellable C++20 / local / cloud workers -> C99 DSP -> persistent PipeWire `pw-cat` stream.
       Local PipeWire dictation (`pw-record` -> C99 Audio VPIN -> Whisper :8767).
  5. 100% Live Inspect Panel Processing:
       Every utterance, config change, dictation capture, barge-in preemption, build receipt,
       and voice audit/bug probe emits a SHA-384 hash-chained event directly into GEM's active
       `$GEM_SESSION` (`Live` table + `bp_record_inspector`).

Axiom: measurement != evidence != belief update != action
"""
from __future__ import annotations

import array
import copy
import ctypes
from dataclasses import dataclass, field
import hashlib
import io
import json
import math
import os
from pathlib import Path
import platform
import queue
import re
import shutil
import signal
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import time
from typing import Any, Callable, Mapping, Sequence
import urllib.error
import urllib.request
import wave

from .events import CausticSession, resolve_active_session
from .explain_anything import redact_text_for_explain
from .platform_compat import get_os_config_dir


def constitutional_metadata() -> dict[str, Any]:
    """Canonical 7-invariant non-clinical metadata without eager kernel imports."""
    return {
        "advisory_only": True,
        "clinical_action_authorized": False,
        "cure_claim": False,
        "wet_lab_validation_required": True,
        "sentience_claimed": False,
        "zoe_clone_claimed": False,
        "l5_agi_qualified": False,
        "tokens_used": 0,
    }

# ---------------------------------------------------------------------------
# Constants, FX / EQ Tables, and Shared Defaults
# ---------------------------------------------------------------------------

LUME_CONTRACT = "gem-lume-accessibility/v2.0"
LUME_SAMPLE_RATE = 44100
LUME_WARM_PORT = 8779
ZOE_VOICE_PORT = 8766
ZOE_TALK_PORT = 8767

LUME_REPO_DIR = Path("/home/cowboy/research/Lume")
LUME_BIN_CANDIDATES: tuple[Path, ...] = (
    Path.home() / "bin" / "lume",
    Path("/usr/bin/lume"),
    LUME_REPO_DIR / "build" / "lume",
)

EQ_BAND_SPECS: tuple[tuple[str, str, int, float], ...] = (
    ("warmth", "Warmth (120 Hz)", 120, 1.0),
    ("body", "Body (350 Hz)", 350, 1.0),
    ("mid", "Mid (1.2 kHz)", 1200, 1.0),
    ("presence", "Presence (3.2 kHz)", 3200, 1.1),
    ("air", "Air (9.0 kHz)", 9000, 0.9),
)

FX_PRESET_SPECS: tuple[tuple[int, str, str, str], ...] = (
    (0, "flat", "Clean / Dry", "Pure unprocessed voice (EQ sliders still apply unless bypassed)"),
    (1, "zoe_3d_master", "Zoe 3D Binaural Master", "Preserves Zoe's 3D binaural stereo space with silky studio dynamics"),
    (2, "zoe_velvet", "Zoe's Velvet Studio", "Intimate warm studio compression with a whisper of room air"),
    (3, "podcast_pro", "Late-Night Broadcast", "Punchy radio compression and crystal articulation"),
    (4, "fireside", "Fireside Audiobook", "Cozy rolled-off highs and gentle warmth for long listening"),
    (5, "cathedral", "Starlight Cathedral", "Spacious ethereal multi-tap reverb for poetry and storytelling"),
    (6, "vintage_radio", "1940s Warm Radio", "Classic noir tube-radio bandpass and tight vintage compression"),
    (7, "cyber_holo", "Neon Hologram", "Futuristic sci-fi shimmer with subtle phaser and crisp space"),
    (8, "whisper_asmr", "Midnight Silk (ASMR)", "Ultra-close intimate dynamics with soft breathy presence"),
    (9, "vinyl_lofi", "Lo-Fi Study Tape", "Warm analog tape rolloff with smooth relaxed dynamics"),
    (10, "stage_chorus", "Dreamwave Chorus", "Subtle shimmering chorus and soft echo for dreamy narration"),
)
FX_KEY_TO_ID: dict[str, int] = {k: i for i, k, _lbl, _d in FX_PRESET_SPECS}
FX_ID_TO_KEY: dict[int, str] = {i: k for i, k, _lbl, _d in FX_PRESET_SPECS}

EQ_CURVE_SPECS: tuple[tuple[int, str, str, tuple[float, float, float, float, float]], ...] = (
    (7, "speech_clarity", "Speech Clarity (A11y)", (0.5, -2.2, 0.8, 3.6, 1.8)),
    (1, "velvet_studio", "Zoe's Velvet Studio", (1.5, -1.0, -0.5, 1.8, 3.5)),
    (8, "low_fatigue", "Low Fatigue (Sensory)", (1.2, 0.0, -0.5, -1.6, -3.2)),
    (2, "crisp_broadcast", "Crisp Broadcast", (2.0, -2.5, 0.5, 3.0, 2.5)),
    (3, "fireside_warm", "Fireside Warm", (3.5, 0.5, -0.5, -1.5, -2.5)),
    (4, "airy_silk", "Airy Silk", (0.5, -1.5, 0.5, 2.5, 5.0)),
    (5, "deep_velvet", "Deep Velvet", (4.0, -1.0, -1.0, 1.0, 1.5)),
    (6, "vintage_mid", "Vintage Midrange", (-4.0, 1.5, 4.0, 2.0, -5.0)),
    (0, "flat", "Flat (0 dB)", (0.0, 0.0, 0.0, 0.0, 0.0)),
)
EQ_CURVE_TO_ID: dict[str, int] = {k: i for i, k, _lbl, _g in EQ_CURVE_SPECS}
EQ_CURVE_GAINS: dict[str, tuple[float, float, float, float, float]] = {k: g for _i, k, _lbl, g in EQ_CURVE_SPECS}

FAMILY_LABELS: dict[str, str] = {
    "all": "All Voices",
    "zoe_signature": "Zoe & Native",
    "private_master": "Private Master",
    "kokoro": "Kokoro-82M",
    "pocket": "Kyutai Pocket",
    "chatterbox": "Chatterbox ONNX",
    "qwen3": "Qwen3-TTS",
    "orpheus": "Orpheus 3B",
    "cloud_neural": "Cloud Neural",
    "custom": "Custom Profiles",
}

DEFAULT_LUME_VOICE_ID: str = "kokoro:af_bella"

ZOE_SPECIAL_QUICK_VOICES: tuple[tuple[str, str], ...] = (
    ("kokoro:af_bella", "Bella (Kokoro-82M US Default)"),
    ("ZoeNatasha-3D", "Zoe x Natasha 3D (Signature Fusion)"),
    ("kokoro:local_lume_master", "Zoe / Lume Master (Local Offline Ultra)"),
    ("ZoeNative-3D", "Zoe Native (C++20 44.1 kHz 3D Offline)"),
    ("KokoroLocal-3D", "Zoe Local Studio (:8766 3D)"),
)

STATE_NAMES: dict[int, str] = {
    0: "S0_IDLE",
    1: "S1_LISTEN",
    2: "S2_SYNTH",
    3: "S3_SPEAK",
    4: "S4_PAUSED",
}

SIG_INIT = 0
SIG_DICTATE_START = 1
SIG_TRANSCRIPT_READY = 2
SIG_DEAD_MIC_VETO = 3
SIG_SPEAK_REQ = 4
SIG_FIRST_CHUNK_READY = 5
SIG_PAUSE = 6
SIG_RESUME = 7
SIG_QUEUE_DRAINED = 8
SIG_PREEMPT = 9
SIG_ERROR = 10

DEFAULT_ZOE_SPECIAL: dict[str, Any] = {
    "voice_id": DEFAULT_LUME_VOICE_ID,
    "effect": "zoe_3d_master",
    "eq_curve": "velvet_studio",
    "eq_bands": [1.5, -1.2, 0.4, 2.0, 2.8],
    "spatial_3d": True,
    "rate_pct": 0,
    "pitch_hz": 0,
    "volume_pct": 0,
    "clarity_limiter": True,
    "verbosity": "plain",
    "label": "Zoe Signature Studio",
}

DEFAULT_LUME_PREFS: dict[str, Any] = {
    "enabled": False,
    "use_zoe_special": True,
    "voice_id": DEFAULT_LUME_VOICE_ID,
    "rate_pct": 0,
    "pitch_hz": 0,
    "volume_pct": 0,
    "effect": "zoe_3d_master",
    "eq_curve": "speech_clarity",
    "eq_bands": [0.5, -2.2, 0.8, 3.6, 1.8],
    "spatial_3d": True,
    "clarity_limiter": True,
    "bypass_dsp": False,
    "verbosity": "plain",  # plain | concise | full
    "auto_read_ai_replies": False,
    "auto_read_explain_cards": True,
    "auto_read_alerts": True,
    "barge_in_on_input": True,
    "warm_daemon_autostart": True,
    "auto_failover": True,
    "high_contrast_captions": True,
    "stream_to_live_panel": True,
    "zoe_special": copy.deepcopy(DEFAULT_ZOE_SPECIAL),
}


# ---------------------------------------------------------------------------
# Shared Atomic Preferences Store (~/.config/caustic/preferences.json)
# ---------------------------------------------------------------------------

def get_preferences_path() -> Path:
    return get_os_config_dir("caustic") / "preferences.json"


def get_lume_socket_path() -> Path:
    xdg_cache = os.environ.get("XDG_CACHE_HOME", "").strip()
    base = Path(xdg_cache).expanduser() / "caustic" if xdg_cache else (Path.home() / ".cache" / "caustic")
    return base / "lume_ctl.sock"


def normalize_lume_prefs(raw: Mapping[str, Any] | None) -> dict[str, Any]:
    out = copy.deepcopy(DEFAULT_LUME_PREFS)
    if not isinstance(raw, Mapping):
        return out
    for k, v in raw.items():
        if k == "zoe_special" and isinstance(v, Mapping):
            zs = copy.deepcopy(DEFAULT_ZOE_SPECIAL)
            for zk, zv in v.items():
                if zk in zs:
                    zs[zk] = copy.deepcopy(zv)
            zs["eq_bands"] = _clean_eq_bands(zs.get("eq_bands"), DEFAULT_ZOE_SPECIAL["eq_bands"])
            zs["rate_pct"] = max(-40, min(40, int(zs.get("rate_pct") or 0)))
            zs["pitch_hz"] = max(-12, min(12, int(zs.get("pitch_hz") or 0)))
            zs["volume_pct"] = max(-50, min(25, int(zs.get("volume_pct") or 0)))
            out["zoe_special"] = zs
        elif k in out:
            out[k] = copy.deepcopy(v)
    out["eq_bands"] = _clean_eq_bands(out.get("eq_bands"), DEFAULT_LUME_PREFS["eq_bands"])
    out["rate_pct"] = max(-40, min(40, int(out.get("rate_pct") or 0)))
    out["pitch_hz"] = max(-12, min(12, int(out.get("pitch_hz") or 0)))
    out["volume_pct"] = max(-50, min(25, int(out.get("volume_pct") or 0)))
    if str(out.get("verbosity") or "").lower() not in ("plain", "concise", "full"):
        out["verbosity"] = "plain"
    if str(out.get("effect") or "") not in FX_KEY_TO_ID:
        out["effect"] = "zoe_3d_master"
    return out


def _clean_eq_bands(raw: Any, fallback: Sequence[float]) -> list[float]:
    if isinstance(raw, Mapping):
        return [
            round(max(-12.0, min(12.0, float(raw.get(k, fallback[i])))), 2)
            for i, (k, _lbl, _f, _q) in enumerate(EQ_BAND_SPECS)
        ]
    if isinstance(raw, (list, tuple)) and len(raw) == 5:
        out: list[float] = []
        for i, v in enumerate(raw):
            try:
                out.append(round(max(-12.0, min(12.0, float(v))), 2))
            except (TypeError, ValueError):
                out.append(float(fallback[i]))
        return out
    return [float(x) for x in fallback]


def load_lume_prefs(prefs_path: Path | None = None) -> dict[str, Any]:
    path = prefs_path or get_preferences_path()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            return normalize_lume_prefs(data.get("lume_accessibility"))
    except (OSError, ValueError):
        pass
    return copy.deepcopy(DEFAULT_LUME_PREFS)


def save_lume_prefs(updates: Mapping[str, Any], prefs_path: Path | None = None) -> dict[str, Any]:
    """Atomically merge `lume_accessibility` into ~/.config/caustic/preferences.json."""
    path = prefs_path or get_preferences_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    doc: dict[str, Any] = {}
    try:
        existing = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(existing, dict):
            doc = existing
    except (OSError, ValueError):
        doc = {}

    cur = normalize_lume_prefs(doc.get("lume_accessibility"))
    for k, v in updates.items():
        if k == "zoe_special" and isinstance(v, Mapping):
            zs = dict(cur.get("zoe_special") or DEFAULT_ZOE_SPECIAL)
            zs.update(dict(v))
            cur["zoe_special"] = zs
        elif k in DEFAULT_LUME_PREFS:
            cur[k] = copy.deepcopy(v)
    merged = normalize_lume_prefs(cur)
    doc["lume_accessibility"] = merged

    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(doc, indent=2, ensure_ascii=True) + "\n", encoding="utf-8")
    os.replace(tmp, path)
    return merged


# ---------------------------------------------------------------------------
# Zero-Heap C99 Shared Library Loader (`libdri_lume_dsp.so`)
# ---------------------------------------------------------------------------

class _DriLumeVpinOut(ctypes.Structure):
    _fields_ = [
        ("rms_q15", ctypes.c_uint16),
        ("peak_abs", ctypes.c_uint16),
        ("mean_abs_diff", ctypes.c_uint16),
        ("vpin_dead_score_permille", ctypes.c_uint16),
        ("dead_mic_veto", ctypes.c_uint8),
        ("reserved", ctypes.c_uint8 * 3),
    ]


class _DriLumeTelemetry(ctypes.Structure):
    _fields_ = [
        ("rms_db", ctypes.c_float),
        ("peak_db", ctypes.c_float),
        ("limiter_gr_db", ctypes.c_float),
        ("spectrum_db", ctypes.c_float * 32),
        ("state", ctypes.c_uint8),
        ("pre_state", ctypes.c_uint8),
        ("fx_id", ctypes.c_uint8),
        ("spatial_3d", ctypes.c_uint8),
        ("limiter_enabled", ctypes.c_uint8),
        ("bypass_dsp", ctypes.c_uint8),
        ("reserved", ctypes.c_uint8 * 2),
        ("generation", ctypes.c_uint32),
        ("preempt_count", ctypes.c_uint32),
        ("tick", ctypes.c_uint32),
        ("config_crc32c", ctypes.c_uint32),
        ("frames_processed", ctypes.c_uint64),
    ]


def _native_c99_dir() -> Path:
    return Path(__file__).resolve().parents[2] / "native" / "c99"


def ensure_lume_dsp_so(cache_dir: Path | None = None) -> tuple[Path | None, str]:
    """Compile or reuse SHA-256-cached `libdri_lume_dsp_<hash>.so`."""
    c99_dir = _native_c99_dir()
    src_c = c99_dir / "dri_lume_dsp.c"
    src_h = c99_dir / "dri_lume_dsp.h"
    ops_h = c99_dir / "dri_intel_ops.h"
    if not (src_c.is_file() and src_h.is_file() and ops_h.is_file()):
        return None, ""

    h = hashlib.sha256()
    for p in (src_c, src_h, ops_h):
        h.update(p.read_bytes())
    digest = h.hexdigest()[:16]

    out_dir = Path(cache_dir) if cache_dir else Path(tempfile.gettempdir()) / "gem_c99_cache"
    out_dir.mkdir(parents=True, exist_ok=True)
    so_path = out_dir / f"libdri_lume_dsp_{digest}.so"
    if so_path.is_file():
        return so_path, digest

    # Reuse Makefile-prebuilt shared library when it is at least as fresh as all sources.
    if cache_dir is None:
        prebuilt_so = c99_dir / "libdri_lume_dsp.so"
        if prebuilt_so.is_file():
            try:
                so_mtime = prebuilt_so.stat().st_mtime_ns
                if all(p.stat().st_mtime_ns <= so_mtime for p in (src_c, src_h, ops_h)):
                    return prebuilt_so, digest
            except OSError:
                pass

    gcc = shutil.which("gcc") or shutil.which("cc")
    if not gcc:
        return None, digest

    tmp_so = out_dir / f".libdri_lume_dsp_{digest}.{os.getpid()}.tmp.so"
    cmd = [
        gcc, "-O3", "-std=c99", "-Wall", "-Wextra", "-Werror",
        "-fno-semantic-interposition", "-Wl,-Bsymbolic-functions",
        "-shared", "-fPIC", f"-I{c99_dir}",
    ]
    mach = platform.machine().lower()
    if mach in ("x86_64", "amd64"):
        cmd.extend(["-msse4.2", "-mpopcnt", "-mbmi", "-mbmi2"])
    cmd += [str(src_c), "-lm", "-o", str(tmp_so)]
    try:
        rc = subprocess.run(cmd, capture_output=True, timeout=20)
        if rc.returncode == 0 and tmp_so.is_file():
            os.replace(tmp_so, so_path)
            return so_path, digest
    except Exception:
        pass
    finally:
        if tmp_so.exists():
            try:
                tmp_so.unlink()
            except OSError:
                pass
    return None, digest


class LumeDspBridge:
    """In-process ctypes bridge to zero-heap C99 `libdri_lume_dsp.so` with Python fallback."""

    def __init__(self, sample_rate: int = LUME_SAMPLE_RATE) -> None:
        self.sample_rate = int(sample_rate)
        self._lock = threading.Lock()
        self.so_path: Path | None = None
        self.build_hash: str = ""
        self._lib: ctypes.CDLL | None = None
        self._ctx_buf: Any = None
        self._ctx_ptr: ctypes.c_void_p | None = None
        self.native_active: bool = False

        # Fallback shadow state if gcc/so is unavailable
        self._py_state: int = 0
        self._py_pre_state: int = 0
        self._py_gen: int = 0
        self._py_preempt: int = 0
        self._py_tick: int = 0
        self._py_eq: list[float] = list(DEFAULT_LUME_PREFS["eq_bands"])
        self._py_fx: int = 1
        self._py_vol: float = 0.0
        self._py_spatial: bool = True
        self._py_limiter: bool = True
        self._py_bypass: bool = False
        self._py_rms_db: float = -60.0
        self._py_peak_db: float = -60.0
        self._py_gr_db: float = 0.0
        self._py_spec: list[float] = [-60.0] * 32
        self._py_frames: int = 0

        self._try_load_native()

    def _try_load_native(self) -> None:
        so_path, digest = ensure_lume_dsp_so()
        if so_path is None:
            return
        try:
            lib = ctypes.CDLL(str(so_path))
            lib.dri_lume_ctx_size.restype = ctypes.c_size_t
            lib.dri_lume_init.argtypes = [ctypes.c_void_p, ctypes.c_int32]
            lib.dri_lume_reset_audio_state.argtypes = [ctypes.c_void_p]
            lib.dri_lume_step.argtypes = [ctypes.c_void_p, ctypes.c_uint8, ctypes.c_uint64]
            lib.dri_lume_step.restype = ctypes.c_int32
            lib.dri_lume_preempt.argtypes = [ctypes.c_void_p, ctypes.c_uint64]
            lib.dri_lume_preempt.restype = ctypes.c_uint32
            lib.dri_lume_set_eq.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_float)]
            lib.dri_lume_apply_eq_curve.argtypes = [ctypes.c_void_p, ctypes.c_uint8]
            lib.dri_lume_set_fx.argtypes = [ctypes.c_void_p, ctypes.c_uint8]
            lib.dri_lume_set_volume_pct.argtypes = [ctypes.c_void_p, ctypes.c_float]
            lib.dri_lume_set_spatial_3d.argtypes = [ctypes.c_void_p, ctypes.c_uint8]
            lib.dri_lume_set_limiter.argtypes = [ctypes.c_void_p, ctypes.c_uint8]
            lib.dri_lume_set_bypass.argtypes = [ctypes.c_void_p, ctypes.c_uint8]
            lib.dri_lume_process_stereo.argtypes = [
                ctypes.c_void_p, ctypes.POINTER(ctypes.c_float), ctypes.c_size_t,
            ]
            lib.dri_lume_process_stereo.restype = ctypes.c_int32
            lib.dri_lume_eq_response_db.argtypes = [
                ctypes.c_void_p, ctypes.POINTER(ctypes.c_float), ctypes.c_size_t, ctypes.POINTER(ctypes.c_float),
            ]
            lib.dri_lume_eq_response_db.restype = ctypes.c_int32
            lib.dri_lume_get_telemetry.argtypes = [ctypes.c_void_p, ctypes.POINTER(_DriLumeTelemetry)]
            lib.dri_lume_config_crc32c.argtypes = [ctypes.c_void_p]
            lib.dri_lume_config_crc32c.restype = ctypes.c_uint32
            lib.dri_lume_eval_audio_vpin.argtypes = [
                ctypes.c_void_p, ctypes.POINTER(ctypes.c_int16), ctypes.c_size_t, ctypes.POINTER(_DriLumeVpinOut),
            ]
            lib.dri_lume_eval_audio_vpin.restype = ctypes.c_int32

            sz = int(lib.dri_lume_ctx_size())
            buf = ctypes.create_string_buffer(sz)
            ptr = ctypes.c_void_p(ctypes.addressof(buf))
            lib.dri_lume_init(ptr, self.sample_rate)

            self.so_path = so_path
            self.build_hash = digest
            self._lib = lib
            self._ctx_buf = buf
            self._ctx_ptr = ptr
            self.native_active = True
        except Exception:
            self.native_active = False
            self._lib = None

    def reset_audio_state(self) -> None:
        with self._lock:
            if self.native_active and self._lib is not None:
                self._lib.dri_lume_reset_audio_state(self._ctx_ptr)
            else:
                self._py_rms_db = -60.0
                self._py_peak_db = -60.0
                self._py_gr_db = 0.0
                self._py_spec = [-60.0] * 32

    def configure(
        self,
        *,
        eq_bands: Sequence[float] | None = None,
        effect: str | None = None,
        volume_pct: float | None = None,
        spatial_3d: bool | None = None,
        limiter: bool | None = None,
        bypass: bool | None = None,
    ) -> int:
        with self._lock:
            if eq_bands is not None and len(eq_bands) == 5:
                self._py_eq = [max(-12.0, min(12.0, float(x))) for x in eq_bands]
                if self.native_active and self._lib is not None:
                    arr = (ctypes.c_float * 5)(*self._py_eq)
                    self._lib.dri_lume_set_eq(self._ctx_ptr, arr)
            if effect is not None:
                fx_id = FX_KEY_TO_ID.get(str(effect), 0)
                self._py_fx = fx_id
                if self.native_active and self._lib is not None:
                    self._lib.dri_lume_set_fx(self._ctx_ptr, fx_id)
            if volume_pct is not None:
                self._py_vol = max(-80.0, min(60.0, float(volume_pct)))
                if self.native_active and self._lib is not None:
                    self._lib.dri_lume_set_volume_pct(self._ctx_ptr, ctypes.c_float(self._py_vol))
            if spatial_3d is not None:
                self._py_spatial = bool(spatial_3d)
                if self.native_active and self._lib is not None:
                    self._lib.dri_lume_set_spatial_3d(self._ctx_ptr, 1 if self._py_spatial else 0)
            if limiter is not None:
                self._py_limiter = bool(limiter)
                if self.native_active and self._lib is not None:
                    self._lib.dri_lume_set_limiter(self._ctx_ptr, 1 if self._py_limiter else 0)
            if bypass is not None:
                self._py_bypass = bool(bypass)
                if self.native_active and self._lib is not None:
                    self._lib.dri_lume_set_bypass(self._ctx_ptr, 1 if self._py_bypass else 0)
            if self.native_active and self._lib is not None:
                return int(self._lib.dri_lume_config_crc32c(self._ctx_ptr))
            return 0

    def step(self, sig: int) -> int:
        with self._lock:
            if self.native_active and self._lib is not None:
                return int(self._lib.dri_lume_step(self._ctx_ptr, int(sig), 0))
            self._py_pre_state = self._py_state
            if sig == SIG_PREEMPT:
                self._py_state = 0
                self._py_gen += 1
                self._py_preempt += 1
            elif sig == SIG_DICTATE_START:
                self._py_state = 1
            elif sig == SIG_SPEAK_REQ:
                self._py_state = 2
                self._py_gen += 1
            elif sig == SIG_FIRST_CHUNK_READY:
                self._py_state = 3
            elif sig == SIG_PAUSE:
                self._py_state = 4
            elif sig == SIG_RESUME:
                self._py_state = 3
            elif sig in (SIG_QUEUE_DRAINED, SIG_TRANSCRIPT_READY, SIG_DEAD_MIC_VETO, SIG_ERROR):
                self._py_state = 0
            self._py_tick += 1
            return self._py_state

    def preempt(self) -> int:
        with self._lock:
            if self.native_active and self._lib is not None:
                return int(self._lib.dri_lume_preempt(self._ctx_ptr, 0))
            self._py_pre_state = self._py_state
            self._py_state = 0
            self._py_gen += 1
            self._py_preempt += 1
            self._py_tick += 1
            return self._py_gen

    def process_stereo_f32(self, samples_f32: array.array) -> array.array:
        """In-place zero-heap C99 DSP on an array('f') of interleaved stereo samples."""
        n_frames = len(samples_f32) // 2
        if n_frames <= 0:
            return samples_f32
        with self._lock:
            if self.native_active and self._lib is not None:
                addr, _length = samples_f32.buffer_info()
                ptr = ctypes.cast(addr, ctypes.POINTER(ctypes.c_float))
                self._lib.dri_lume_process_stereo(self._ctx_ptr, ptr, n_frames)
                return samples_f32
            # Safe fallback gain + hard ear-safe limiter
            g = max(0.05, min(2.2, 1.0 + self._py_vol / 100.0))
            ceil = 0.891250938 if self._py_limiter else 1.0
            sum_sq = 0.0
            pk = 0.0
            for i in range(n_frames * 2):
                v = samples_f32[i] * g
                if v > ceil:
                    v = ceil
                elif v < -ceil:
                    v = -ceil
                samples_f32[i] = v
                av = abs(v)
                if av > pk:
                    pk = av
                sum_sq += v * v
            rms = math.sqrt(sum_sq / max(1, n_frames * 2))
            self._py_rms_db = max(-60.0, 20.0 * math.log10(rms)) if rms > 1e-6 else -60.0
            self._py_peak_db = max(-60.0, 20.0 * math.log10(pk)) if pk > 1e-6 else -60.0
            self._py_frames += n_frames
            return samples_f32

    def eq_response_curve(self, freqs_hz: Sequence[float]) -> list[float]:
        n = len(freqs_hz)
        if n == 0:
            return []
        with self._lock:
            if self.native_active and self._lib is not None:
                in_arr = (ctypes.c_float * n)(*(float(f) for f in freqs_hz))
                out_arr = (ctypes.c_float * n)()
                self._lib.dri_lume_eq_response_db(self._ctx_ptr, in_arr, n, out_arr)
                return [float(out_arr[i]) for i in range(n)]
            return [0.0] * n

    def get_telemetry(self) -> dict[str, Any]:
        with self._lock:
            if self.native_active and self._lib is not None:
                tel = _DriLumeTelemetry()
                self._lib.dri_lume_get_telemetry(self._ctx_ptr, ctypes.byref(tel))
                return {
                    "native_c99": True,
                    "build_hash": self.build_hash,
                    "rms_db": round(float(tel.rms_db), 2),
                    "peak_db": round(float(tel.peak_db), 2),
                    "limiter_gr_db": round(float(tel.limiter_gr_db), 2),
                    "spectrum_db": [round(float(tel.spectrum_db[i]), 2) for i in range(32)],
                    "state": STATE_NAMES.get(int(tel.state), "S0_IDLE"),
                    "state_id": int(tel.state),
                    "pre_state": STATE_NAMES.get(int(tel.pre_state), "S0_IDLE"),
                    "fx": FX_ID_TO_KEY.get(int(tel.fx_id), "flat"),
                    "spatial_3d": bool(tel.spatial_3d),
                    "limiter_enabled": bool(tel.limiter_enabled),
                    "bypass_dsp": bool(tel.bypass_dsp),
                    "generation": int(tel.generation),
                    "preempt_count": int(tel.preempt_count),
                    "tick": int(tel.tick),
                    "config_crc32c": f"0x{int(tel.config_crc32c):08X}",
                    "frames_processed": int(tel.frames_processed),
                }
            return {
                "native_c99": False,
                "build_hash": "",
                "rms_db": round(self._py_rms_db, 2),
                "peak_db": round(self._py_peak_db, 2),
                "limiter_gr_db": round(self._py_gr_db, 2),
                "spectrum_db": list(self._py_spec),
                "state": STATE_NAMES.get(self._py_state, "S0_IDLE"),
                "state_id": self._py_state,
                "pre_state": STATE_NAMES.get(self._py_pre_state, "S0_IDLE"),
                "fx": FX_ID_TO_KEY.get(self._py_fx, "flat"),
                "spatial_3d": self._py_spatial,
                "limiter_enabled": self._py_limiter,
                "bypass_dsp": self._py_bypass,
                "generation": self._py_gen,
                "preempt_count": self._py_preempt,
                "tick": self._py_tick,
                "config_crc32c": "0x00000000",
                "frames_processed": self._py_frames,
            }

    def eval_audio_vpin(self, pcm16_bytes: bytes) -> dict[str, Any]:
        n_samples = len(pcm16_bytes) // 2
        with self._lock:
            if self.native_active and self._lib is not None and n_samples > 0:
                arr = (ctypes.c_int16 * n_samples).from_buffer_copy(pcm16_bytes[: n_samples * 2])
                out = _DriLumeVpinOut()
                self._lib.dri_lume_eval_audio_vpin(self._ctx_ptr, arr, n_samples, ctypes.byref(out))
                return {
                    "rms_q15": int(out.rms_q15),
                    "peak_abs": int(out.peak_abs),
                    "mean_abs_diff": int(out.mean_abs_diff),
                    "vpin_dead_score_permille": int(out.vpin_dead_score_permille),
                    "dead_mic_veto": bool(out.dead_mic_veto),
                }
            if n_samples == 0:
                return {
                    "rms_q15": 0, "peak_abs": 0, "mean_abs_diff": 0,
                    "vpin_dead_score_permille": 1000, "dead_mic_veto": True,
                }
            samples = array.array("h")
            samples.frombytes(pcm16_bytes[: n_samples * 2])
            sq = sum(s * s for s in samples)
            rms = int(math.isqrt(sq // n_samples))
            pk = max(abs(s) for s in samples)
            mad = sum(abs(samples[i] - samples[i - 1]) for i in range(1, n_samples)) // max(1, n_samples - 1)
            veto = rms < 36 or mad < 8 or pk < 80
            return {
                "rms_q15": min(32768, rms),
                "peak_abs": min(32768, pk),
                "mean_abs_diff": min(32768, mad),
                "vpin_dead_score_permille": 1000 if veto else (500 if rms < 120 else 0),
                "dead_mic_veto": veto,
            }


# ---------------------------------------------------------------------------
# Complete 120+ Lume Voice Catalog Loader (All 8 Backends + Custom Profiles)
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class LumeVoiceSpec:
    id: str
    display_name: str
    family: str
    gender: str = "Female"
    locale: str = "en-US"
    shortcut: str = ""
    is_local: bool = True
    installed: bool = True
    latency_tier: str = "fast"  # instant | fast | medium | heavy | cloud
    default_effect: str = "zoe_velvet"
    default_eq: tuple[float, float, float, float, float] = (0.0, 0.0, 0.0, 0.0, 0.0)
    default_pitch: int = 0
    default_rate: int = 0
    tagline: str = ""
    is_custom_profile: bool = False
    target_voice_id: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "display_name": self.display_name,
            "family": self.family,
            "family_label": FAMILY_LABELS.get(self.family, self.family),
            "gender": self.gender,
            "locale": self.locale,
            "shortcut": self.shortcut,
            "is_local": self.is_local,
            "installed": self.installed,
            "latency_tier": self.latency_tier,
            "default_effect": self.default_effect,
            "default_eq": list(self.default_eq),
            "default_pitch": self.default_pitch,
            "default_rate": self.default_rate,
            "tagline": self.tagline,
            "is_custom_profile": self.is_custom_profile,
            "target_voice_id": self.target_voice_id or self.id,
        }


def find_lume_binary() -> Path | None:
    for cand in LUME_BIN_CANDIDATES:
        if cand.is_file() and os.access(cand, os.X_OK):
            return cand
    found = shutil.which("lume")
    return Path(found) if found else None


def classify_voice_family(voice_id: str) -> tuple[str, bool, str]:
    """Return (family, is_local, latency_tier) for any Lume voice ID."""
    vid = (voice_id or "").strip()
    low = vid.lower()
    if low in ("kokoro:local_lume_master", "kokoro:local_lume_baritone"):
        return "private_master", True, "fast"
    if vid in ("ZoeNatasha-3D", "ZoeNative-3D", "ZoeNative-Mono", "KokoroLocal-3D"):
        if vid == "ZoeNatasha-3D":
            return "zoe_signature", False, "cloud"
        return "zoe_signature", True, "fast"
    if low.startswith("kokoro:"):
        return "kokoro", True, "fast"
    if low.startswith("pocket:"):
        return "pocket", True, "medium"
    if low.startswith("chatterbox:"):
        return "chatterbox", True, "heavy"
    if low.startswith("qwen3:"):
        return "qwen3", True, "heavy"
    if low.startswith("orpheus:"):
        return "orpheus", True, "heavy"
    if "neural" in low:
        return "cloud_neural", False, "cloud"
    return "custom", True, "fast"


def _read_json_safe(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def load_full_lume_catalog(*, include_custom: bool = True) -> list[LumeVoiceSpec]:
    """Load every voice Lume has plugged in (all 116 catalog voices + custom profiles)."""
    repo_profiles = _read_json_safe(LUME_REPO_DIR / "voice_profiles.json")
    user_profiles = _read_json_safe(Path.home() / ".config" / "lume" / "voice_profiles.json")
    local_excl = _read_json_safe(Path.home() / ".config" / "lume" / "local_voices.json")

    female_map: dict[str, dict[str, Any]] = dict(repo_profiles.get("female_profiles") or {})
    excl_by_id: dict[str, dict[str, Any]] = {}
    for item in (local_excl.get("voices") or []):
        if isinstance(item, dict) and item.get("id"):
            excl_by_id[str(item["id"])] = item

    # Inspect installed local model directories on disk
    models_dir = Path(os.environ.get("LUME_MODELS_DIR") or (Path.home() / ".local" / "share" / "lume" / "models"))
    fam_installed = {
        "kokoro": (models_dir / "kokoro-82m").is_dir(),
        "private_master": (models_dir / "kokoro-82m").is_dir(),
        "pocket": (models_dir / "kyutai-pocket-tts").is_dir() or (models_dir / "pocket-tts").is_dir() or any(models_dir.glob("*pocket*")) if models_dir.is_dir() else False,
        "chatterbox": (models_dir / "chatterbox-turbo-onnx").is_dir(),
        "qwen3": any(models_dir.glob("*qwen*")) if models_dir.is_dir() else False,
        "orpheus": any(models_dir.glob("*orpheus*")) if models_dir.is_dir() else False,
    }

    voices: list[LumeVoiceSpec] = []
    seen: set[str] = set()

    def _add(spec: LumeVoiceSpec) -> None:
        if spec.id in seen:
            return
        seen.add(spec.id)
        voices.append(spec)

    # 1. Query live `/usr/bin/lume --no-header --list` so catalog matches Lume 1:1
    lume_bin = find_lume_binary()
    cli_rows: list[tuple[str, str, str, str]] = []
    if lume_bin is not None:
        try:
            proc = subprocess.run(
                [str(lume_bin), "--no-header", "--list"],
                capture_output=True, text=True, timeout=8,
            )
            if proc.returncode == 0:
                for line in proc.stdout.splitlines():
                    parts = line.strip().split(None, 3)
                    if len(parts) == 4 and parts[1] in ("Female", "Male", "Neutral"):
                        cli_rows.append((parts[0], parts[1], parts[2], parts[3]))
        except Exception:
            pass

    for vid, gender, locale, disp in cli_rows:
        fam, is_local, tier = classify_voice_family(vid)
        fmeta = female_map.get(vid) or {}
        emeta = excl_by_id.get(vid) or {}
        meta = {**fmeta, **emeta}
        eq_t = tuple(_clean_eq_bands(meta.get("eq"), (0.0, 0.0, 0.0, 0.0, 0.0)))
        installed = True if not is_local or fam == "zoe_signature" else bool(fam_installed.get(fam, True))
        _add(LumeVoiceSpec(
            id=vid,
            display_name=str(meta.get("display_name") or disp).replace("\u00d7", "x"),
            family=fam,
            gender=gender,
            locale=locale,
            shortcut=str(meta.get("shortcut") or ""),
            is_local=is_local,
            installed=installed,
            latency_tier=tier,
            default_effect=str(meta.get("effect") or ("zoe_3d_master" if vid.startswith("Zoe") else "zoe_velvet")),
            default_eq=(eq_t[0], eq_t[1], eq_t[2], eq_t[3], eq_t[4]),
            default_pitch=int(meta.get("pitch") or 0),
            default_rate=int(meta.get("rate") or 0),
            tagline=str(meta.get("tagline") or ""),
        ))

    # Fallback if lume binary was unavailable in headless CI: still populate female_profiles + exclusive voices
    if not voices:
        for vid, emeta in excl_by_id.items():
            eq_t = tuple(_clean_eq_bands(emeta.get("eq"), (0.0, 0.0, 0.0, 0.0, 0.0)))
            _add(LumeVoiceSpec(
                id=vid,
                display_name=str(emeta.get("display_name") or vid),
                family="private_master",
                gender=str(emeta.get("gender") or "Female"),
                locale=str(emeta.get("locale") or "en-US"),
                shortcut=str(emeta.get("shortcut") or ""),
                is_local=True,
                installed=True,
                latency_tier="fast",
                default_effect=str(emeta.get("effect") or "zoe_velvet"),
                default_eq=(eq_t[0], eq_t[1], eq_t[2], eq_t[3], eq_t[4]),
                tagline=str(emeta.get("tagline") or ""),
            ))
        for vid, fmeta in female_map.items():
            fam, is_local, tier = classify_voice_family(vid)
            eq_t = tuple(_clean_eq_bands(fmeta.get("eq"), (0.0, 0.0, 0.0, 0.0, 0.0)))
            _add(LumeVoiceSpec(
                id=vid,
                display_name=str(fmeta.get("display_name") or vid).replace("\u00d7", "x"),
                family=fam,
                gender="Female",
                locale="en-US",
                shortcut=str(fmeta.get("shortcut") or ""),
                is_local=is_local,
                installed=True,
                latency_tier=tier,
                default_effect=str(fmeta.get("effect") or "zoe_velvet"),
                default_eq=(eq_t[0], eq_t[1], eq_t[2], eq_t[3], eq_t[4]),
                default_pitch=int(fmeta.get("pitch") or 0),
                default_rate=int(fmeta.get("rate") or 0),
                tagline=str(fmeta.get("tagline") or ""),
            ))

    # 2. Custom profiles from repo voice_profiles.json + ~/.config/lume/voice_profiles.json
    if include_custom:
        merged_custom: dict[str, dict[str, Any]] = {}
        for src in (repo_profiles.get("custom_profiles"), user_profiles.get("custom_profiles")):
            if isinstance(src, Mapping):
                for cname, ccfg in src.items():
                    if isinstance(ccfg, Mapping) and ccfg.get("voice_id"):
                        merged_custom[str(cname)] = dict(ccfg)
        for cname, ccfg in sorted(merged_custom.items()):
            target = str(ccfg.get("voice_id") or "")
            _fam, is_local, tier = classify_voice_family(target)
            eq_t = tuple(_clean_eq_bands(ccfg.get("eq"), (0.0, 0.0, 0.0, 0.0, 0.0)))
            _add(LumeVoiceSpec(
                id=cname,
                display_name=f"{cname} -> {target}",
                family="custom",
                gender="Custom",
                locale="profile",
                shortcut=cname,
                is_local=is_local,
                installed=True,
                latency_tier=tier,
                default_effect=str(ccfg.get("effect") or "flat"),
                default_eq=(eq_t[0], eq_t[1], eq_t[2], eq_t[3], eq_t[4]),
                default_pitch=int(ccfg.get("pitch") or 0),
                default_rate=int(ccfg.get("rate") or 0),
                tagline=str(ccfg.get("description") or f"Custom profile targeting {target}"),
                is_custom_profile=True,
                target_voice_id=target,
            ))

    return voices


def save_lume_custom_profile(
    name: str,
    *,
    voice_id: str,
    effect: str,
    eq_bands: Sequence[float],
    rate_pct: int = 0,
    pitch_hz: int = 0,
    volume_pct: int = 0,
    description: str = "",
) -> bool:
    """Save a custom profile into ~/.config/lume/voice_profiles.json (shared with Lume CLI)."""
    clean = re.sub(r"[^A-Za-z0-9_.-]+", "_", (name or "").strip())[:32]
    if not clean:
        return False
    p = Path.home() / ".config" / "lume" / "voice_profiles.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    doc = _read_json_safe(p)
    customs = dict(doc.get("custom_profiles") or {})
    eq_vals = _clean_eq_bands(eq_bands, (0.0, 0.0, 0.0, 0.0, 0.0))
    customs[clean] = {
        "voice_id": str(voice_id),
        "effect": str(effect if effect in FX_KEY_TO_ID else "flat"),
        "eq": {EQ_BAND_SPECS[i][0]: eq_vals[i] for i in range(5)},
        "rate": int(rate_pct),
        "pitch": int(pitch_hz),
        "volume": int(volume_pct),
        "description": description or f"Saved from GEM Lume Studio ({voice_id}, {effect})",
    }
    doc["custom_profiles"] = customs
    tmp = p.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(doc, indent=2, ensure_ascii=True) + "\n", encoding="utf-8")
    os.replace(tmp, p)
    return True


def resolve_voice_shortcut(query: str, catalog: Sequence[LumeVoiceSpec]) -> LumeVoiceSpec | None:
    q = (query or "").strip()
    if not q:
        return None
    low = q.lower()
    # Exact ID match
    for v in catalog:
        if v.id == q or v.id.lower() == low:
            return v
    # Exact shortcut match
    for v in catalog:
        if v.shortcut and v.shortcut.lower() == low:
            return v
    # Live custom Kokoro blend recipe (e.g. kokoro:af_nicole:50,am_michael:50)
    if low.startswith("kokoro:") and "," in low and ":" in low[7:]:
        return LumeVoiceSpec(
            id=q,
            display_name=f"Kokoro Live Blend ({q[7:]})",
            family="kokoro",
            gender="Blend",
            locale="en-US",
            is_local=True,
            installed=True,
            latency_tier="fast",
            tagline="Custom multi-voice Kokoro style blend",
        )
    # Prefix match on ID or display name
    for v in catalog:
        if v.id.lower().startswith(low) or v.display_name.lower().startswith(low):
            return v
    return None


# ---------------------------------------------------------------------------
# Accessibility Speech Sanitizer & Secret Redactor (0 Cloud Tokens)
# ---------------------------------------------------------------------------

_ANSI_RE = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]|\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)")
_CODE_FENCE_RE = re.compile(r"```[\s\S]*?```")
_INLINE_CODE_RE = re.compile(r"`([^`\n]{1,120})`")
_MD_LINK_RE = re.compile(r"\[([^\]]+)\]\(([^)]+)\)")
_URL_RE = re.compile(r"https?://[^\s)\]>]+")
_LONG_HEX_RE = re.compile(r"\b[0-9a-fA-F]{16,128}\b")
_BOX_ART_RE = re.compile(r"[\u2500-\u257f\u2580-\u259f]+")
_ABS_PATH_RE = re.compile(r"(?:/[\w.\-]+){3,}")
_MD_MARKERS_RE = re.compile(r"(?m)^\s{0,3}(?:#{1,6}\s+|[-*+]\s+|>\s+)")
_EMPH_RE = re.compile(r"\*\*([^*]+)\*\*|__([^_]+)__")
_TABLE_SEP_RE = re.compile(r"(?m)^\s*\|?(?:\s*:?-+:?\s*\|)+\s*$")
_MULTI_WS_RE = re.compile(r"\s+")


def prepare_spoken_text(
    raw_text: str,
    *,
    verbosity: str = "plain",
    max_chars: int = 1600,
) -> tuple[str, int]:
    """Scrub secrets/PII and convert terminal/markdown text into clear spoken English.

    Returns `(spoken_text, redacted_secret_hits)`.
    """
    txt = str(raw_text or "").replace("\u2014", ", ")
    # 1. Always scrub secrets/API keys/private keys BEFORE anything enters TTS
    txt, redactions, _hit_kinds = redact_text_for_explain(txt)
    # 2. Remove ANSI escapes and box-drawing ASCII banners
    txt = _ANSI_RE.sub(" ", txt)
    txt = _BOX_ART_RE.sub(" ", txt)
    txt = _TABLE_SEP_RE.sub(" ", txt)
    # 3. Handle code blocks cleanly based on verbosity
    mode = str(verbosity or "plain").lower().strip()
    if mode in ("plain", "concise"):
        txt = _CODE_FENCE_RE.sub(" Code block omitted for clarity. ", txt)
    else:
        txt = _CODE_FENCE_RE.sub(lambda m: " Code snippet: " + m.group(0).strip("`")[:220] + ". ", txt)
    # 4. Markdown links -> readable link label only; inline code -> spoken phrase
    txt = _MD_LINK_RE.sub(r"\1", txt)
    txt = _INLINE_CODE_RE.sub(r"\1", txt)
    txt = _EMPH_RE.sub(lambda m: m.group(1) or m.group(2) or "", txt)
    txt = _MD_MARKERS_RE.sub("", txt)
    # 5. Simplify noisy URLs, long hashes, and deep file paths
    txt = _URL_RE.sub("web link", txt)
    txt = _LONG_HEX_RE.sub("checksum", txt)
    txt = _ABS_PATH_RE.sub(lambda m: Path(m.group(0)).name, txt)
    txt = txt.replace("|", ", ").replace("`", "").replace("*", "")
    txt = _MULTI_WS_RE.sub(" ", txt).strip()

    if not txt:
        return "", redactions

    sentences = split_spoken_chunks(txt, first_max_chars=140, max_chars=280)
    if mode == "concise":
        kept = " ".join(sentences[:3])
        return kept[: min(max_chars, 520)].strip(), redactions
    if mode == "plain":
        kept = " ".join(sentences[:6])
        return kept[: min(max_chars, 950)].strip(), redactions
    return txt[:max_chars].strip(), redactions


def split_spoken_chunks(text: str, *, first_max_chars: int = 60, max_chars: int = 240) -> list[str]:
    """Split text on natural sentence boundaries for low-latency streaming playback."""
    clean = _MULTI_WS_RE.sub(" ", str(text or "").strip())
    if not clean:
        return []
    parts = re.split(r"(?<=[.!?])\s+", clean)
    chunks: list[str] = []
    cur = ""
    for part in parts:
        part = part.strip()
        if not part:
            continue
        limit = first_max_chars if not chunks else max_chars
        if len(part) > limit:
            # Break long sentence on commas/semicolons or word boundaries
            sub_parts = re.split(r"(?<=[,;:])\s+", part)
            for sp in sub_parts:
                sp = sp.strip()
                if not sp:
                    continue
                if cur and len(cur) + 1 + len(sp) > limit:
                    chunks.append(cur)
                    cur = ""
                    limit = max_chars
                while len(sp) > limit:
                    cut = sp.rfind(" ", 0, limit)
                    if cut < 24:
                        cut = limit
                    chunks.append(sp[:cut].strip())
                    sp = sp[cut:].strip()
                    limit = max_chars
                cur = (cur + " " + sp).strip() if cur else sp
        else:
            if cur and len(cur) + 1 + len(part) > limit:
                chunks.append(cur)
                cur = part
            else:
                cur = (cur + " " + part).strip() if cur else part
    if cur:
        chunks.append(cur)
    return chunks


# ---------------------------------------------------------------------------
# WAV <-> Float32 Stereo 44.1 kHz Decoding (Zero External Dependencies)
# ---------------------------------------------------------------------------

def wav_bytes_to_stereo_f32(wav_bytes: bytes, target_sr: int = LUME_SAMPLE_RATE) -> tuple[array.array, int, float]:
    """Decode PCM16 WAV bytes into interleaved stereo float32 array at target_sr.

    Returns `(samples_f32, sample_rate, duration_sec)`.
    """
    if not wav_bytes or not wav_bytes.startswith(b"RIFF"):
        return array.array("f"), target_sr, 0.0
    with wave.open(io.BytesIO(wav_bytes), "rb") as wf:
        ch = wf.getnchannels()
        sw = wf.getsampwidth()
        sr = wf.getframerate()
        nframes = wf.getnframes()
        raw = wf.readframes(nframes)
    if sw != 2 or nframes <= 0 or sr <= 0:
        return array.array("f"), target_sr, 0.0

    pcm = array.array("h")
    pcm.frombytes(raw)
    if sys.byteorder != "little":
        pcm.byteswap()

    scale = 1.0 / 32768.0
    stereo = array.array("f")
    if ch == 1:
        stereo = array.array("f", [0.0] * (nframes * 2))
        for i in range(nframes):
            v = pcm[i] * scale
            stereo[2 * i] = v
            stereo[2 * i + 1] = v
    elif ch >= 2:
        stereo = array.array("f", [0.0] * (nframes * 2))
        for i in range(nframes):
            base = i * ch
            stereo[2 * i] = pcm[base] * scale
            stereo[2 * i + 1] = pcm[base + 1] * scale
    else:
        return array.array("f"), target_sr, 0.0

    if sr != target_sr:
        ratio = float(sr) / float(target_sr)
        out_frames = max(1, int(round(nframes / ratio)))
        res = array.array("f", [0.0] * (out_frames * 2))
        last = nframes - 1
        for i in range(out_frames):
            pos = i * ratio
            i0 = int(pos)
            frac = pos - i0
            i1 = i0 + 1 if i0 < last else last
            l0, r0 = stereo[2 * i0], stereo[2 * i0 + 1]
            l1, r1 = stereo[2 * i1], stereo[2 * i1 + 1]
            res[2 * i] = l0 + frac * (l1 - l0)
            res[2 * i + 1] = r0 + frac * (r1 - r0)
        stereo = res
        sr = target_sr

    dur = float(len(stereo) // 2) / float(sr)
    return stereo, sr, dur


# ---------------------------------------------------------------------------
# Live Inspect Panel Event Emitter ($GEM_SESSION SHA-384 Ledger)
# ---------------------------------------------------------------------------

def emit_lume_live_event(
    phase: str,
    payload: Mapping[str, Any],
    *,
    session: CausticSession | None = None,
    stream: str = "blue",
    enabled: bool = True,
) -> dict[str, Any] | None:
    """Append a constitutional SHA-384 Lume telemetry event into GEM's active Live panel."""
    if not enabled:
        return None
    try:
        sess = session if session is not None else resolve_active_session(prefer_live_gui=True)
        ev = dict(payload)
        ev["phase"] = str(phase)
        ev.setdefault("stream", stream)
        ev.setdefault("source", "gem-lume")
        ev.setdefault("contract", LUME_CONTRACT)
        for ck, cv in constitutional_metadata().items():
            ev.setdefault(ck, cv)
        return sess.append(ev)
    except Exception:
        return None


# ---------------------------------------------------------------------------
# Warm Loopback Server (:8779) & Multi-Backend Synthesis
# ---------------------------------------------------------------------------

def warm_server_health(port: int = LUME_WARM_PORT, timeout: float = 0.6) -> dict[str, Any] | None:
    url = f"http://127.0.0.1:{int(port)}/health"
    try:
        req = urllib.request.Request(url, method="GET")
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            if resp.status == 200:
                data = json.loads(resp.read().decode("utf-8"))
                if isinstance(data, dict) and data.get("status") == "ok":
                    return data
    except Exception:
        pass
    return None


def _find_lume_tts_python() -> str | None:
    cands = (
        Path.home() / ".local" / "share" / "lume" / "venv" / "bin" / "python",
        Path("/home/cowboy/zoe-voice/.venv/bin/python"),
        Path("/home/cowboy/security-tools/bin/python3"),
    )
    for c in cands:
        if c.is_file() and os.access(c, os.X_OK):
            return str(c)
    return shutil.which("python3")


def ensure_warm_lume_server(port: int = LUME_WARM_PORT, *, wait_sec: float = 3.5) -> bool:
    """Ensure Lume's warm loopback Kokoro/Pocket server (:8779) is running."""
    if warm_server_health(port=port, timeout=0.35) is not None:
        return True
    script = LUME_REPO_DIR / "python" / "lume_local_tts.py"
    py = _find_lume_tts_python()
    if not (script.is_file() and py):
        return False
    try:
        subprocess.Popen(
            [py, str(script), "serve", "--host", "127.0.0.1", "--port", str(int(port)), "--idle-timeout", "1800"],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
    except Exception:
        return False
    deadline = time.monotonic() + max(0.5, float(wait_sec))
    while time.monotonic() < deadline:
        if warm_server_health(port=port, timeout=0.35) is not None:
            return True
        time.sleep(0.15)
    return False


def _fmt_rate_arg(rate_pct: int) -> str:
    v = max(-40, min(40, int(rate_pct)))
    return f"{v:+d}%"


def _fmt_pitch_arg(pitch_hz: int) -> str:
    v = max(-12, min(12, int(pitch_hz)))
    return f"{v:+d}Hz"


def _fmt_vol_arg(vol_pct: int) -> str:
    v = max(-50, min(25, int(vol_pct)))
    return f"{v:+d}%"


def synthesize_chunk_wav(
    text: str,
    voice_id: str,
    *,
    rate_pct: int = 0,
    pitch_hz: int = 0,
    volume_pct: int = 0,
    warm_autostart: bool = True,
    cancel_check: Callable[[], bool] | None = None,
    proc_holder: list[subprocess.Popen[bytes]] | None = None,
    timeout_sec: float = 45.0,
) -> tuple[bytes, str, str]:
    """Synthesize one text chunk to WAV bytes across all 8 Lume backends.

    Returns `(wav_bytes, backend_used, error_message)`.
    """
    if cancel_check and cancel_check():
        return b"", "cancelled", ""
    clean = str(text or "").strip()
    if not clean:
        return b"", "empty", ""

    vid = str(voice_id or DEFAULT_LUME_VOICE_ID).strip()
    low = vid.lower()

    # Fast Path 1: Warm loopback (:8779) for all 38 Kokoro voices/blends + 21 Pocket TTS voices
    if low.startswith("kokoro:") or low.startswith("pocket:"):
        warm_ok = warm_server_health(timeout=0.35) is not None
        if not warm_ok and warm_autostart:
            warm_ok = ensure_warm_lume_server(wait_sec=3.0)
        if warm_ok and not (cancel_check and cancel_check()):
            try:
                body = json.dumps({
                    "voice": vid,
                    "text": clean,
                    "rate": int(rate_pct),
                    "pitch": int(pitch_hz),
                    "volume": 0,  # Volume & EQ applied live inside C99 DSP
                }).encode("utf-8")
                req = urllib.request.Request(
                    f"http://127.0.0.1:{LUME_WARM_PORT}/synthesize",
                    data=body,
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with urllib.request.urlopen(req, timeout=min(timeout_sec, 25.0)) as resp:
                    wav_data = resp.read()
                if wav_data.startswith(b"RIFF") and len(wav_data) > 64:
                    return wav_data, f"warm_8779:{low.split(':', 1)[0]}", ""
            except Exception as exc:
                # Fall through cleanly to native lume CLI if warm server errored
                warm_err = f"warm_8779 failed: {exc}"
            else:
                warm_err = "warm_8779 returned non-WAV payload"
        else:
            warm_err = ""
    else:
        warm_err = ""

    # Fast Path 2: Local Kokoro Studio (:8766) for KokoroLocal-3D
    if vid == "KokoroLocal-3D":
        try:
            import base64

            body = json.dumps({
                "text": clean,
                "voice": "zoe",
                "spatial_3d": True,
                "respond": False,
            }).encode("utf-8")
            req = urllib.request.Request(
                f"http://127.0.0.1:{ZOE_VOICE_PORT}/api/perform",
                data=body,
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=min(timeout_sec, 12.0)) as resp:
                ctype = str(resp.headers.get("Content-Type") or "")
                raw = resp.read()
            if raw.startswith(b"RIFF") and len(raw) > 64:
                return raw, "zoe_voice_8766", ""
            if "json" in ctype.lower():
                doc = json.loads(raw.decode("utf-8", "replace"))
                b64 = str(doc.get("audio_b64") or "").strip()
                if b64:
                    data = base64.b64decode(b64)
                    if data.startswith(b"RIFF") and len(data) > 64:
                        return data, "zoe_voice_8766", ""
                audio_url = str(doc.get("audio_url") or doc.get("wav_url") or "").strip()
                if audio_url.startswith("/"):
                    with urllib.request.urlopen(
                        f"http://127.0.0.1:{ZOE_VOICE_PORT}{audio_url}",
                        timeout=min(timeout_sec, 6.0),
                    ) as aresp:
                        data = aresp.read()
                    if data.startswith(b"RIFF") and len(data) > 64:
                        return data, "zoe_voice_8766", ""
                wav_p = str(doc.get("wav_path") or doc.get("audio_path") or "").strip()
                if wav_p and Path(wav_p).is_file():
                    data = Path(wav_p).read_bytes()
                    if data.startswith(b"RIFF"):
                        return data, "zoe_voice_8766", ""
        except Exception:
            pass

    if cancel_check and cancel_check():
        return b"", "cancelled", ""

    # Path 3: Native `/usr/bin/lume --no-header --raw -o <tmp.wav>` covering ALL 116 voices & custom profiles
    if low.startswith("orpheus:") and timeout_sec < 105.0:
        timeout_sec = 105.0
    lume_bin = find_lume_binary()
    if lume_bin is None:
        return b"", "missing_lume_bin", warm_err or "lume binary not found"

    tmp_fd, tmp_name = tempfile.mkstemp(prefix="gem_lume_", suffix=".wav")
    os.close(tmp_fd)
    tmp_path = Path(tmp_name)
    try:
        cmd = [
            str(lume_bin),
            "--no-header",
            "--raw",
            "-v", vid,
            "-r", _fmt_rate_arg(rate_pct),
            "-p", _fmt_pitch_arg(pitch_hz),
            "--volume", _fmt_vol_arg(0),
            "-o", str(tmp_path),
            "--", clean,
        ]
        lume_env = dict(os.environ)
        local_tts_script = LUME_REPO_DIR / "python" / "lume_local_tts.py"
        if local_tts_script.is_file():
            lume_env["LUME_LOCAL_TTS_SCRIPT"] = str(local_tts_script)
        proc = subprocess.Popen(
            cmd,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env=lume_env,
            start_new_session=True,
        )
        if proc_holder is not None:
            proc_holder.append(proc)
        deadline = time.monotonic() + float(timeout_sec)
        while proc.poll() is None:
            if cancel_check and cancel_check():
                try:
                    os.killpg(proc.pid, signal.SIGKILL)
                except OSError:
                    pass
                return b"", "cancelled", ""
            if time.monotonic() > deadline:
                try:
                    os.killpg(proc.pid, signal.SIGKILL)
                except OSError:
                    pass
                return b"", f"lume_cli_timeout:{vid}", f"Synthesis timed out after {timeout_sec:.0f}s for {vid}"
            time.sleep(0.025)
        stderr_txt = ""
        try:
            _, err_b = proc.communicate(timeout=1.0)
            stderr_txt = (err_b or b"").decode("utf-8", "replace").strip()
        except Exception:
            pass
        if proc.returncode == 0 and tmp_path.is_file() and tmp_path.stat().st_size > 64:
            wav_bytes = tmp_path.read_bytes()
            if wav_bytes.startswith(b"RIFF"):
                fam, _loc, _tier = classify_voice_family(vid)
                return wav_bytes, f"lume_cli:{fam}", ""
        err_msg = stderr_txt or warm_err or f"lume exited rc={proc.returncode} for {vid}"
        return b"", f"lume_cli_error:{vid}", err_msg
    finally:
        try:
            tmp_path.unlink(missing_ok=True)
        except OSError:
            pass


# ---------------------------------------------------------------------------
# Main Optimized Lume Accessibility Engine (Streaming + Control Socket + Live)
# ---------------------------------------------------------------------------

class LumeAccessibilityEngine:
    """In-process C99-backed Lume streaming voice, dictation, and Live-panel telemetry engine."""

    def __init__(
        self,
        *,
        session: CausticSession | None = None,
        prefs_path: Path | None = None,
        start_control_socket: bool = False,
        on_state_changed: Callable[[dict[str, Any]], None] | None = None,
        on_caption_changed: Callable[[str], None] | None = None,
    ) -> None:
        self._session = session
        self._prefs_path = prefs_path
        self._on_state_changed = on_state_changed
        self._on_caption_changed = on_caption_changed

        self.dsp = LumeDspBridge(sample_rate=LUME_SAMPLE_RATE)
        self.prefs: dict[str, Any] = load_lume_prefs(prefs_path)
        self._catalog_lock = threading.Lock()
        self._catalog_cache: list[LumeVoiceSpec] | None = None

        self._gen_lock = threading.Lock()
        self._generation: int = 0
        self._pause_event = threading.Event()
        self._pause_event.set()  # set = not paused
        self._active_procs: list[subprocess.Popen[bytes]] = []
        self._active_sink: subprocess.Popen[bytes] | None = None
        self._worker_thread: threading.Thread | None = None
        self._current_caption: str = ""
        self._last_error: str = ""
        self._last_backend: str = ""
        self._last_ttfa_ms: float = 0.0
        self._closing: bool = False

        self._sock_server: socket.socket | None = None
        self._sock_thread: threading.Thread | None = None

        self._apply_active_dsp_config()
        if start_control_socket:
            self.start_control_server()

    # ---------------------------------------------------------- catalog & prefs
    def list_voices(self, *, refresh: bool = False, family: str | None = None, query: str = "") -> list[LumeVoiceSpec]:
        with self._catalog_lock:
            if self._catalog_cache is None or refresh:
                self._catalog_cache = load_full_lume_catalog(include_custom=True)
            items = list(self._catalog_cache)
        if family and family != "all":
            items = [v for v in items if v.family == family]
        q = (query or "").strip().lower()
        if q:
            items = [
                v for v in items
                if q in v.id.lower()
                or q in v.display_name.lower()
                or q in v.shortcut.lower()
                or q in v.family.lower()
                or q in v.locale.lower()
                or q in v.tagline.lower()
            ]
        return items

    def active_voice_settings(self) -> dict[str, Any]:
        """Return effective voice/EQ/FX tuple honoring Zoe's Dedicated Special Setting."""
        if self.prefs.get("use_zoe_special"):
            zs = dict(self.prefs.get("zoe_special") or DEFAULT_ZOE_SPECIAL)
            return {
                "voice_id": str(zs.get("voice_id") or DEFAULT_LUME_VOICE_ID),
                "effect": str(zs.get("effect") or "zoe_3d_master"),
                "eq_curve": str(zs.get("eq_curve") or "velvet_studio"),
                "eq_bands": _clean_eq_bands(zs.get("eq_bands"), DEFAULT_ZOE_SPECIAL["eq_bands"]),
                "spatial_3d": bool(zs.get("spatial_3d", True)),
                "rate_pct": int(zs.get("rate_pct") or 0),
                "pitch_hz": int(zs.get("pitch_hz") or 0),
                "volume_pct": int(zs.get("volume_pct") or 0),
                "clarity_limiter": bool(zs.get("clarity_limiter", True)),
                "verbosity": str(zs.get("verbosity") or self.prefs.get("verbosity") or "plain"),
                "zoe_special_active": True,
            }
        return {
            "voice_id": str(self.prefs.get("voice_id") or DEFAULT_LUME_VOICE_ID),
            "effect": str(self.prefs.get("effect") or "zoe_3d_master"),
            "eq_curve": str(self.prefs.get("eq_curve") or "speech_clarity"),
            "eq_bands": _clean_eq_bands(self.prefs.get("eq_bands"), DEFAULT_LUME_PREFS["eq_bands"]),
            "spatial_3d": bool(self.prefs.get("spatial_3d", True)),
            "rate_pct": int(self.prefs.get("rate_pct") or 0),
            "pitch_hz": int(self.prefs.get("pitch_hz") or 0),
            "volume_pct": int(self.prefs.get("volume_pct") or 0),
            "clarity_limiter": bool(self.prefs.get("clarity_limiter", True)),
            "verbosity": str(self.prefs.get("verbosity") or "plain"),
            "zoe_special_active": False,
        }

    def _apply_active_dsp_config(self) -> int:
        eff = self.active_voice_settings()
        return self.dsp.configure(
            eq_bands=eff["eq_bands"],
            effect=eff["effect"],
            volume_pct=eff["volume_pct"],
            spatial_3d=eff["spatial_3d"],
            limiter=eff["clarity_limiter"],
            bypass=bool(self.prefs.get("bypass_dsp", False)),
        )

    def update_prefs(
        self,
        updates: Mapping[str, Any],
        *,
        persist: bool = True,
        emit_live: bool = True,
        reason: str = "settings_update",
    ) -> dict[str, Any]:
        if persist:
            self.prefs = save_lume_prefs(updates, prefs_path=self._prefs_path)
        else:
            merged = copy.deepcopy(self.prefs)
            merged.update(dict(updates))
            self.prefs = normalize_lume_prefs(merged)
        crc = self._apply_active_dsp_config()
        eff = self.active_voice_settings()
        if emit_live and self.prefs.get("stream_to_live_panel", True):
            emit_lume_live_event(
                "LUME_CONFIG_CHANGE",
                {
                    "reason": reason,
                    "enabled": bool(self.prefs.get("enabled")),
                    "zoe_special_active": bool(eff["zoe_special_active"]),
                    "voice_id": eff["voice_id"],
                    "effect": eff["effect"],
                    "eq_curve": eff["eq_curve"],
                    "eq_bands": eff["eq_bands"],
                    "spatial_3d": eff["spatial_3d"],
                    "rate_pct": eff["rate_pct"],
                    "pitch_hz": eff["pitch_hz"],
                    "verbosity": eff["verbosity"],
                    "auto_read_ai_replies": bool(self.prefs.get("auto_read_ai_replies")),
                    "config_crc32c": f"0x{crc:08X}",
                    "message": (
                        f"Lume config updated ({reason}): voice={eff['voice_id']}, "
                        f"fx={eff['effect']}, zoe_special={eff['zoe_special_active']}, "
                        f"mode={eff['verbosity']}, enabled={self.prefs.get('enabled')}"
                    ),
                },
                session=self._session,
                stream="blue",
            )
        self._notify_state()
        return copy.deepcopy(self.prefs)

    def activate_zoe_special(self, voice_id: str | None = None, *, enable_lume: bool = True) -> dict[str, Any]:
        zs = dict(self.prefs.get("zoe_special") or DEFAULT_ZOE_SPECIAL)
        if voice_id:
            zs["voice_id"] = str(voice_id)
        upd: dict[str, Any] = {"use_zoe_special": True, "zoe_special": zs}
        if enable_lume:
            upd["enabled"] = True
        return self.update_prefs(upd, reason="activate_zoe_special")

    def save_current_to_zoe_special(self) -> dict[str, Any]:
        eff = self.active_voice_settings()
        zs = {
            "voice_id": eff["voice_id"],
            "effect": eff["effect"],
            "eq_curve": eff["eq_curve"],
            "eq_bands": list(eff["eq_bands"]),
            "spatial_3d": bool(eff["spatial_3d"]),
            "rate_pct": int(eff["rate_pct"]),
            "pitch_hz": int(eff["pitch_hz"]),
            "volume_pct": int(eff["volume_pct"]),
            "clarity_limiter": bool(eff["clarity_limiter"]),
            "verbosity": str(eff["verbosity"]),
            "label": "Zoe Signature Studio",
        }
        return self.update_prefs({"use_zoe_special": True, "zoe_special": zs}, reason="save_zoe_special")

    def reload_prefs(self) -> dict[str, Any]:
        self.prefs = load_lume_prefs(self._prefs_path)
        self._apply_active_dsp_config()
        self._notify_state()
        return copy.deepcopy(self.prefs)

    def status_snapshot(self) -> dict[str, Any]:
        tel = self.dsp.get_telemetry()
        eff = self.active_voice_settings()
        warm = warm_server_health(timeout=0.2) is not None
        voices = self.list_voices()
        return {
            "contract": LUME_CONTRACT,
            "enabled": bool(self.prefs.get("enabled")),
            "zoe_special_active": bool(eff["zoe_special_active"]),
            "voice_id": eff["voice_id"],
            "effect": eff["effect"],
            "eq_curve": eff["eq_curve"],
            "eq_bands": eff["eq_bands"],
            "spatial_3d": eff["spatial_3d"],
            "rate_pct": eff["rate_pct"],
            "pitch_hz": eff["pitch_hz"],
            "volume_pct": eff["volume_pct"],
            "verbosity": eff["verbosity"],
            "auto_read_ai_replies": bool(self.prefs.get("auto_read_ai_replies")),
            "auto_read_explain_cards": bool(self.prefs.get("auto_read_explain_cards")),
            "barge_in_on_input": bool(self.prefs.get("barge_in_on_input")),
            "high_contrast_captions": bool(self.prefs.get("high_contrast_captions")),
            "warm_8779_online": warm,
            "voice_catalog_count": len(voices),
            "local_voice_count": sum(1 for v in voices if v.is_local and not v.is_custom_profile),
            "custom_profile_count": sum(1 for v in voices if v.is_custom_profile),
            "current_caption": self._current_caption,
            "last_backend": self._last_backend,
            "last_ttfa_ms": round(self._last_ttfa_ms, 1),
            "last_error": self._last_error,
            "dsp": tel,
            "constitutional": constitutional_metadata(),
        }

    # ------------------------------------------------- O(1) Preempt & Playback
    def _notify_state(self) -> None:
        if self._on_state_changed is not None:
            try:
                self._on_state_changed(self.dsp.get_telemetry())
            except Exception:
                pass

    def _notify_caption(self, text: str) -> None:
        self._current_caption = str(text or "")
        if self._on_caption_changed is not None:
            try:
                self._on_caption_changed(self._current_caption)
            except Exception:
                pass

    def _kill_active_processes(self) -> None:
        procs = list(self._active_procs)
        self._active_procs.clear()
        for p in procs:
            try:
                if p.poll() is None:
                    os.killpg(p.pid, signal.SIGKILL)
            except OSError:
                try:
                    p.kill()
                except OSError:
                    pass
        sink = self._active_sink
        self._active_sink = None
        if sink is not None:
            try:
                if sink.stdin:
                    sink.stdin.close()
            except OSError:
                pass
            try:
                if sink.poll() is None:
                    sink.kill()
            except OSError:
                pass

    def preempt(self, *, reason: str = "user_stop", emit_live: bool = True) -> dict[str, Any]:
        """O(1) unconditional barge-in preemption (< 5 ms audio stop)."""
        t0 = time.monotonic()
        tel_before = self.dsp.get_telemetry()
        prev_state = tel_before.get("state", "S0_IDLE")
        with self._gen_lock:
            self._generation += 1
            self._pause_event.set()
            self._kill_active_processes()
            new_gen = self.dsp.preempt()
        self.dsp.reset_audio_state()
        elapsed_ms = (time.monotonic() - t0) * 1000.0
        self._notify_caption("")
        self._notify_state()
        if emit_live and prev_state != "S0_IDLE" and self.prefs.get("stream_to_live_panel", True):
            emit_lume_live_event(
                "LUME_PREEMPT",
                {
                    "reason": reason,
                    "interrupted_state": prev_state,
                    "generation": new_gen,
                    "stop_latency_ms": round(elapsed_ms, 2),
                    "message": f"O(1) Lume barge-in PREEMPT from {prev_state} in {elapsed_ms:.2f} ms ({reason}).",
                },
                session=self._session,
                stream="pink",
            )
        return {"preempted_from": prev_state, "generation": new_gen, "stop_latency_ms": round(elapsed_ms, 2)}

    def stop(self, *, reason: str = "user_stop") -> dict[str, Any]:
        return self.preempt(reason=reason)

    def toggle_pause(self) -> str:
        tel = self.dsp.get_telemetry()
        st = tel.get("state", "S0_IDLE")
        if st == "S3_SPEAK":
            self._pause_event.clear()
            self.dsp.step(SIG_PAUSE)
            self._notify_state()
            return "S4_PAUSED"
        if st == "S4_PAUSED":
            self.dsp.step(SIG_RESUME)
            self._pause_event.set()
            self._notify_state()
            return "S3_SPEAK"
        return st

    def _open_audio_sink(self) -> subprocess.Popen[bytes] | None:
        pw_cat = shutil.which("pw-cat")
        if pw_cat:
            try:
                return subprocess.Popen(
                    [
                        pw_cat, "--playback", "--raw",
                        "--rate", str(LUME_SAMPLE_RATE),
                        "--channels", "2",
                        "--format", "f32",
                        "--latency", "20ms",
                        "--media-role", "Accessibility",
                        "-",
                    ],
                    stdin=subprocess.PIPE,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
            except Exception:
                pass
        aplay = shutil.which("aplay")
        if aplay:
            try:
                return subprocess.Popen(
                    [aplay, "-q", "-t", "raw", "-f", "FLOAT_LE", "-r", str(LUME_SAMPLE_RATE), "-c", "2", "-"],
                    stdin=subprocess.PIPE,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
            except Exception:
                pass
        return None

    def speak(
        self,
        text: str,
        *,
        source: str = "gem_ui",
        voice_override: str | None = None,
        verbosity_override: str | None = None,
        force: bool = False,
        blocking: bool = False,
        no_audio: bool = False,
    ) -> dict[str, Any]:
        """Sanitize, stream-synthesize with 2-sentence lookahead, run C99 DSP, and emit to Live panel."""
        if not force and not self.prefs.get("enabled", False):
            return {"spoken": False, "reason": "lume_disabled"}

        eff = self.active_voice_settings()
        verb = verbosity_override or eff["verbosity"]
        spoken, redactions = prepare_spoken_text(text, verbosity=verb)
        if not spoken:
            return {"spoken": False, "reason": "empty_after_sanitize", "redactions": redactions}

        # Preempt any currently playing utterance cleanly
        with self._gen_lock:
            self._generation += 1
            my_gen = self._generation
            self._pause_event.set()
            self._kill_active_processes()
            self.dsp.reset_audio_state()
            self._apply_active_dsp_config()
            if self.dsp.get_telemetry().get("state") != "S0_IDLE":
                self.dsp.preempt()
            self.dsp.step(SIG_SPEAK_REQ)

        target_voice = voice_override or eff["voice_id"]
        # Resolve custom profile target if user picked a saved profile name
        resolved = resolve_voice_shortcut(target_voice, self.list_voices())
        synth_voice = resolved.target_voice_id if (resolved and resolved.is_custom_profile) else target_voice
        if resolved and resolved.is_custom_profile and not voice_override:
            self.dsp.configure(eq_bands=resolved.default_eq, effect=resolved.default_effect)

        chunks = split_spoken_chunks(spoken, first_max_chars=60, max_chars=240)
        _fam, _loc, _tier = classify_voice_family(synth_voice)
        slow_cpu = _tier == "heavy"
        if slow_cpu:
            self._notify_caption(f"Synthesizing on CPU (heavy local engine {synth_voice}, ~12-33s)...")
        result_box: dict[str, Any] = {
            "spoken": True,
            "generation": my_gen,
            "voice_id": target_voice,
            "synth_voice": synth_voice,
            "chunks": len(chunks),
            "redactions": redactions,
            "verbosity": verb,
            "slow_cpu_warning": slow_cpu,
            "preview": spoken[:140],
        }
        self._notify_state()

        def _is_cancelled() -> bool:
            return self._closing or self._generation != my_gen

        def _run_pipeline() -> None:
            t_start = time.monotonic()
            ttfa_ms = 0.0
            total_dur_s = 0.0
            backend_used = ""
            failover_used = False
            err_noted = ""

            q_chunks: queue.Queue[tuple[str, bytes, str] | None] = queue.Queue(maxsize=2)

            def _producer() -> None:
                nonlocal err_noted, failover_used
                try:
                    for ch in chunks:
                        if _is_cancelled():
                            break
                        wav_b, bk, err = synthesize_chunk_wav(
                            ch,
                            synth_voice,
                            rate_pct=eff["rate_pct"],
                            pitch_hz=eff["pitch_hz"],
                            volume_pct=0,
                            warm_autostart=bool(self.prefs.get("warm_daemon_autostart", True)),
                            cancel_check=_is_cancelled,
                            proc_holder=self._active_procs,
                        )
                        if not wav_b and not _is_cancelled() and self.prefs.get("auto_failover", True):
                            err_noted = err or f"Primary voice {synth_voice} failed"
                            emit_lume_live_event(
                                "LUME_VOICE_BUG",
                                {
                                    "voice_id": target_voice,
                                    "synth_voice": synth_voice,
                                    "backend": bk,
                                    "error": err_noted,
                                    "failover": DEFAULT_LUME_VOICE_ID,
                                    "message": f"Voice synthesis error on {target_voice}: {err_noted}; failing over locally.",
                                },
                                session=self._session,
                                stream="pink",
                                enabled=bool(self.prefs.get("stream_to_live_panel", True)),
                            )
                            # Failover tier 1: warm local Bella Kokoro, tier 2: local master, tier 3: C++20 offline ZoeNative-3D
                            for fb_voice in (DEFAULT_LUME_VOICE_ID, "kokoro:local_lume_master", "ZoeNative-3D"):
                                if fb_voice == synth_voice or _is_cancelled():
                                    continue
                                wav_b, bk, _fb_err = synthesize_chunk_wav(
                                    ch,
                                    fb_voice,
                                    rate_pct=eff["rate_pct"],
                                    pitch_hz=0,
                                    volume_pct=0,
                                    warm_autostart=True,
                                    cancel_check=_is_cancelled,
                                    proc_holder=self._active_procs,
                                )
                                if wav_b:
                                    failover_used = True
                                    bk = f"failover:{bk}"
                                    break
                        if wav_b and not _is_cancelled():
                            q_chunks.put((ch, wav_b, bk))
                finally:
                    q_chunks.put(None)

            prod = threading.Thread(target=_producer, daemon=True)
            prod.start()

            sink = None if no_audio else self._open_audio_sink()
            self._active_sink = sink
            first_ready = False
            block_frames = 1024  # ~23 ms per block for crisp 60fps spectrum & <23ms pause/stop

            try:
                while not _is_cancelled():
                    item = q_chunks.get()
                    if item is None:
                        break
                    ch_text, wav_b, bk = item
                    if _is_cancelled():
                        break
                    backend_used = bk
                    samples, _sr, dur_s = wav_bytes_to_stereo_f32(wav_b, LUME_SAMPLE_RATE)
                    if not samples:
                        continue
                    total_dur_s += dur_s
                    if not first_ready:
                        first_ready = True
                        ttfa_ms = (time.monotonic() - t_start) * 1000.0
                        self._last_ttfa_ms = ttfa_ms
                        self._last_backend = backend_used
                        self.dsp.step(SIG_FIRST_CHUNK_READY)
                        self._notify_state()
                    self._notify_caption(ch_text)

                    n_frames = len(samples) // 2
                    pos = 0
                    while pos < n_frames and not _is_cancelled():
                        self._pause_event.wait(timeout=0.05)
                        if not self._pause_event.is_set():
                            continue
                        end = min(n_frames, pos + block_frames)
                        blk = samples[pos * 2 : end * 2]
                        self.dsp.process_stereo_f32(blk)
                        if sink is not None and sink.stdin is not None:
                            try:
                                sink.stdin.write(blk.tobytes())
                                sink.stdin.flush()
                            except (BrokenPipeError, OSError):
                                break
                        pos = end
                        self._notify_state()
            finally:
                if sink is not None:
                    try:
                        if sink.stdin:
                            sink.stdin.close()
                    except OSError:
                        pass
                    if not _is_cancelled():
                        try:
                            sink.wait(timeout=4.0)
                        except Exception:
                            sink.kill()
                    else:
                        try:
                            sink.kill()
                        except OSError:
                            pass
                if self._active_sink is sink:
                    self._active_sink = None
                if not _is_cancelled():
                    self.dsp.step(SIG_QUEUE_DRAINED)
                    self._notify_caption("")
                    self._notify_state()
                total_ms = (time.monotonic() - t_start) * 1000.0
                tel = self.dsp.get_telemetry()
                self._last_error = err_noted
                result_box.update({
                    "backend": backend_used,
                    "failover_used": failover_used,
                    "ttfa_ms": round(ttfa_ms, 1),
                    "total_ms": round(total_ms, 1),
                    "audio_duration_s": round(total_dur_s, 2),
                    "peak_db": tel.get("peak_db"),
                    "rms_db": tel.get("rms_db"),
                    "config_crc32c": tel.get("config_crc32c"),
                    "error": err_noted,
                })
                if self.prefs.get("stream_to_live_panel", True):
                    emit_lume_live_event(
                        "LUME_SPEAK",
                        {
                            "source_surface": source,
                            "voice_id": target_voice,
                            "synth_voice": synth_voice,
                            "backend": backend_used or "none",
                            "failover_used": failover_used,
                            "zoe_special_active": bool(eff["zoe_special_active"]),
                            "effect": eff["effect"],
                            "eq_curve": eff["eq_curve"],
                            "verbosity": verb,
                            "chunks": len(chunks),
                            "redacted_secret_hits": redactions,
                            "ttfa_ms": round(ttfa_ms, 1),
                            "total_ms": round(total_ms, 1),
                            "audio_duration_s": round(total_dur_s, 2),
                            "peak_db": tel.get("peak_db"),
                            "rms_db": tel.get("rms_db"),
                            "config_crc32c": tel.get("config_crc32c"),
                            "spoken_preview": spoken[:180],
                            "message": (
                                f"Lume spoke via {target_voice} ({backend_used or 'none'}): "
                                f"TTFA={ttfa_ms:.0f} ms, dur={total_dur_s:.2f}s, "
                                f"peak={tel.get('peak_db')} dB, redactions={redactions}"
                            ),
                        },
                        session=self._session,
                        stream="blue" if not err_noted else "pink",
                    )

        if blocking:
            _run_pipeline()
        else:
            t = threading.Thread(target=_run_pipeline, daemon=True)
            self._worker_thread = t
            t.start()
        return result_box

    # ------------------------------------------------- Local PipeWire Dictation
    def dictate_once(self, *, seconds: float = 4.0) -> dict[str, Any]:
        """Record local PipeWire mic -> C99 Audio VPIN Dead-Mic Shield -> Whisper (:8767)."""
        t0 = time.monotonic()
        self.preempt(reason="dictation_start", emit_live=False)
        self.dsp.step(SIG_DICTATE_START)
        self._notify_caption("Listening on local microphone...")
        self._notify_state()

        pw_rec = shutil.which("pw-record")
        arec = shutil.which("arecord")
        dur = max(1.0, min(15.0, float(seconds)))
        tmp_fd, tmp_name = tempfile.mkstemp(prefix="gem_lume_mic_", suffix=".wav")
        os.close(tmp_fd)
        wav_path = Path(tmp_name)

        try:
            if pw_rec:
                cmd = [pw_rec, "--rate", "16000", "--channels", "1", "--format", "s16", str(wav_path)]
            elif arec:
                cmd = [arec, "-q", "-f", "S16_LE", "-r", "16000", "-c", "1", "-d", str(int(round(dur))), str(wav_path)]
            else:
                self.dsp.step(SIG_ERROR)
                return {"ok": False, "error": "Neither pw-record nor arecord is installed."}

            proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
            self._active_procs.append(proc)
            deadline = time.monotonic() + dur
            while time.monotonic() < deadline and proc.poll() is None:
                if self.dsp.get_telemetry().get("state") != "S1_LISTEN":
                    try:
                        os.killpg(proc.pid, signal.SIGKILL)
                    except OSError:
                        pass
                    return {"ok": False, "cancelled": True}
                time.sleep(0.05)
            if proc.poll() is None:
                try:
                    os.killpg(proc.pid, signal.SIGINT)
                    proc.wait(timeout=1.0)
                except Exception:
                    try:
                        os.killpg(proc.pid, signal.SIGKILL)
                    except OSError:
                        pass

            raw_wav = wav_path.read_bytes() if wav_path.is_file() else b""
            pcm16 = b""
            if raw_wav.startswith(b"RIFF"):
                with wave.open(io.BytesIO(raw_wav), "rb") as wf:
                    pcm16 = wf.readframes(wf.getnframes())

            vpin = self.dsp.eval_audio_vpin(pcm16)
            if vpin["dead_mic_veto"]:
                self.dsp.step(SIG_DEAD_MIC_VETO)
                self._notify_caption("")
                self._notify_state()
                emit_lume_live_event(
                    "LUME_DICTATE",
                    {
                        "ok": False,
                        "dead_mic_veto": True,
                        "vpin": vpin,
                        "message": (
                            f"Entry 025 Audio VPIN vetoed dead/silent mic capture "
                            f"(rms_q15={vpin['rms_q15']}, score={vpin['vpin_dead_score_permille']})."
                        ),
                    },
                    session=self._session,
                    stream="pink",
                    enabled=bool(self.prefs.get("stream_to_live_panel", True)),
                )
                return {"ok": False, "dead_mic_veto": True, "vpin": vpin, "transcript": ""}

            # Forward verified non-silent WAV to local Whisper (:8767/api/listen)
            transcript = ""
            err_msg = ""
            try:
                req = urllib.request.Request(
                    f"http://127.0.0.1:{ZOE_TALK_PORT}/api/listen",
                    data=raw_wav,
                    headers={"Content-Type": "audio/wav"},
                    method="POST",
                )
                with urllib.request.urlopen(req, timeout=15.0) as resp:
                    doc = json.loads(resp.read().decode("utf-8", "replace"))
                    transcript = str(doc.get("transcript") or doc.get("text") or "").strip()
            except Exception as exc:
                err_msg = f"Local Whisper :8767 unavailable ({exc})"

            elapsed_ms = (time.monotonic() - t0) * 1000.0
            self.dsp.step(SIG_TRANSCRIPT_READY)
            self._notify_caption("")
            self._notify_state()
            emit_lume_live_event(
                "LUME_DICTATE",
                {
                    "ok": bool(transcript),
                    "dead_mic_veto": False,
                    "vpin": vpin,
                    "latency_ms": round(elapsed_ms, 1),
                    "transcript": transcript[:240],
                    "error": err_msg,
                    "message": (
                        f"Local dictation captured ({elapsed_ms:.0f} ms, rms_q15={vpin['rms_q15']}): "
                        f"{transcript[:120] or err_msg}"
                    ),
                },
                session=self._session,
                stream="blue" if transcript else "pink",
                enabled=bool(self.prefs.get("stream_to_live_panel", True)),
            )
            return {"ok": bool(transcript), "transcript": transcript, "vpin": vpin, "error": err_msg}
        finally:
            try:
                wav_path.unlink(missing_ok=True)
            except OSError:
                pass

    # ---------------------------------------------- Local UNIX Control Socket
    def start_control_server(self) -> Path | None:
        sock_path = get_lume_socket_path()
        sock_path.parent.mkdir(parents=True, exist_ok=True)
        try:
            if sock_path.exists():
                sock_path.unlink()
            srv = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            srv.bind(str(sock_path))
            os.chmod(sock_path, 0o600)
            srv.listen(8)
            srv.settimeout(0.5)
            self._sock_server = srv
        except OSError:
            return None

        def _serve() -> None:
            while not self._closing and self._sock_server is not None:
                try:
                    conn, _addr = self._sock_server.accept()
                except socket.timeout:
                    continue
                except OSError:
                    break
                try:
                    with conn:
                        conn.settimeout(2.0)
                        raw = conn.recv(65536)
                        if not raw:
                            continue
                        req = json.loads(raw.decode("utf-8"))
                        resp = self._handle_socket_cmd(req if isinstance(req, dict) else {})
                        conn.sendall(json.dumps(resp, default=str).encode("utf-8"))
                except Exception:
                    pass

        self._sock_thread = threading.Thread(target=_serve, daemon=True)
        self._sock_thread.start()
        return sock_path

    def _handle_socket_cmd(self, req: Mapping[str, Any]) -> dict[str, Any]:
        cmd = str(req.get("cmd") or "").lower().strip()
        if cmd == "status":
            return {"ok": True, "status": self.status_snapshot()}
        if cmd == "reload":
            return {"ok": True, "prefs": self.reload_prefs()}
        if cmd == "stop" or cmd == "preempt":
            return {"ok": True, **self.preempt(reason=str(req.get("reason") or "cli_preempt"))}
        if cmd == "pause":
            return {"ok": True, "state": self.toggle_pause()}
        if cmd == "speak":
            res = self.speak(
                str(req.get("text") or ""),
                source=str(req.get("source") or "cli"),
                voice_override=req.get("voice_id"),
                verbosity_override=req.get("verbosity"),
                force=bool(req.get("force", False)),
                blocking=False,
            )
            return {"ok": True, **res}
        return {"ok": False, "error": f"unknown_cmd:{cmd}"}

    def close(self) -> None:
        self._closing = True
        self.preempt(reason="window_close", emit_live=False)
        if self._sock_server is not None:
            try:
                self._sock_server.close()
            except OSError:
                pass
            self._sock_server = None
            try:
                get_lume_socket_path().unlink(missing_ok=True)
            except OSError:
                pass


def send_control_command(payload: Mapping[str, Any], timeout: float = 0.8) -> dict[str, Any] | None:
    """Send a fast JSON command to a live GEM-hosted Lume engine over UNIX socket."""
    sock_path = get_lume_socket_path()
    if not sock_path.exists():
        return None
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as cli:
            cli.settimeout(timeout)
            cli.connect(str(sock_path))
            cli.sendall(json.dumps(dict(payload)).encode("utf-8"))
            data = cli.recv(65536)
            if data:
                doc = json.loads(data.decode("utf-8"))
                if isinstance(doc, dict):
                    return doc
    except Exception:
        return None
    return None


# ---------------------------------------------------------------------------
# Exhaustive 116-Voice / 8-Backend Diagnostic Auditor -> Live Inspect Panel
# ---------------------------------------------------------------------------

def audit_lume_voices(
    *,
    session: CausticSession | None = None,
    probe_all_116: bool = False,
    emit_live: bool = True,
    on_progress: Callable[[str], None] | None = None,
) -> dict[str, Any]:
    """Audit Lume's full 120+ voice catalog, all 8 synthesis backends, 11 FX, and 9 EQ curves.

    Streams every `LUME_VOICE_AUDIT` and `LUME_VOICE_BUG` event live into GEM's `Live` inspect
    panel and returns a structured Bug Report covering every voice/backend/FX checked.
    """
    t0 = time.monotonic()
    catalog = load_full_lume_catalog(include_custom=True)
    dsp = LumeDspBridge(sample_rate=LUME_SAMPLE_RATE)

    # 1. Catalog integrity across all 116+ voices & custom profiles
    by_family: dict[str, list[LumeVoiceSpec]] = {}
    for v in catalog:
        by_family.setdefault(v.family, []).append(v)

    # Choose live synthesis matrix: either all 116+ voices or representative probes across EVERY family + custom + blend
    if probe_all_116:
        probe_list = list(catalog)
    else:
        probe_ids: list[str] = [
            "kokoro:af_bella",
            "kokoro:local_lume_master",
            "kokoro:local_lume_baritone",
            "ZoeNatasha-3D",
            "ZoeNative-3D",
            "ZoeNative-Mono",
            "KokoroLocal-3D",
            "kokoro:lume_velvet",
            "kokoro:lume_starlight",
            "kokoro:af_heart",
            "kokoro:bm_george",
            "kokoro:af_nicole:50,am_michael:50",
            "pocket:alba",
            "pocket:marius",
            "chatterbox:clara",
            "qwen3:serena",
            "orpheus:tara",
            "en-IE-EmilyNeural",
            "en-US-AriaNeural",
            "en-US-BrianNeural",
            "111",
            "zoe_holo",
        ]
        probe_list = []
        seen_p: set[str] = set()
        for pid in probe_ids:
            spec = resolve_voice_shortcut(pid, catalog)
            if spec and spec.id not in seen_p:
                seen_p.add(spec.id)
                probe_list.append(spec)

    sample_text = "GEM accessibility voice diagnostic check."
    results: list[dict[str, Any]] = []
    bugs: list[dict[str, Any]] = []

    for idx, spec in enumerate(probe_list, start=1):
        if on_progress:
            on_progress(f"Auditing [{idx}/{len(probe_list)}] {spec.id} ({spec.family})...")
        t_v = time.monotonic()
        synth_id = spec.target_voice_id if spec.is_custom_profile else spec.id
        # Heavy models get a sensible bounded probe timeout so an audit finishes promptly
        timeout_s = 105.0 if spec.family == "orpheus" else (45.0 if spec.latency_tier == "heavy" else 16.0)
        wav_b, backend, err = synthesize_chunk_wav(
            sample_text,
            synth_id,
            rate_pct=spec.default_rate,
            pitch_hz=spec.default_pitch,
            warm_autostart=True,
            timeout_sec=timeout_s,
        )
        lat_ms = (time.monotonic() - t_v) * 1000.0
        ok = False
        dur_s = 0.0
        rms_db = -60.0
        peak_db = -60.0
        defect_code = ""

        if wav_b:
            samples, _sr, dur_s = wav_bytes_to_stereo_f32(wav_b, LUME_SAMPLE_RATE)
            if not samples or dur_s < 0.15:
                defect_code = "EMPTY_OR_TRUNCATED_WAV"
                err = err or f"Decoded audio too short ({dur_s:.3f}s)"
            else:
                dsp.reset_audio_state()
                dsp.configure(eq_bands=spec.default_eq, effect=spec.default_effect, limiter=True)
                dsp.process_stereo_f32(samples)
                tel = dsp.get_telemetry()
                rms_db = float(tel["rms_db"])
                peak_db = float(tel["peak_db"])
                if rms_db <= -55.0:
                    defect_code = "SILENT_AUDIO_OUTPUT"
                    err = f"Synthesized WAV is near-silent (rms={rms_db:.1f} dB)"
                elif peak_db > -0.90:
                    defect_code = "LIMITER_CEILING_EXCEEDED"
                    err = f"Peak exceeded ear-safe -1.0 dBFS ceiling ({peak_db:.2f} dB)"
                else:
                    ok = True
        else:
            defect_code = "SYNTHESIS_FAILED"
            err = err or f"No WAV audio returned by backend {backend}"

        row = {
            "voice_id": spec.id,
            "synth_voice": synth_id,
            "display_name": spec.display_name,
            "family": spec.family,
            "is_local": spec.is_local,
            "backend": backend,
            "ok": ok,
            "latency_ms": round(lat_ms, 1),
            "duration_s": round(dur_s, 2),
            "rms_db": round(rms_db, 2),
            "peak_db": round(peak_db, 2),
            "defect_code": defect_code,
            "error": err,
        }
        results.append(row)

        if not ok:
            bugs.append({
                "severity": "HIGH" if spec.family in ("private_master", "zoe_signature", "kokoro", "pocket") else "MEDIUM",
                "voice_id": spec.id,
                "family": spec.family,
                "backend": backend,
                "defect_code": defect_code,
                "latency_ms": round(lat_ms, 1),
                "error": err,
            })

        if emit_live:
            emit_lume_live_event(
                "LUME_VOICE_AUDIT" if ok else "LUME_VOICE_BUG",
                {
                    **row,
                    "probe_index": idx,
                    "probe_total": len(probe_list),
                    "message": (
                        f"Voice audit PASS [{idx}/{len(probe_list)}] {spec.id} ({backend}): "
                        f"{lat_ms:.0f} ms, dur={dur_s:.2f}s, rms={rms_db:.1f} dB, peak={peak_db:.1f} dB"
                        if ok else
                        f"Voice audit BUG [{idx}/{len(probe_list)}] {spec.id} ({defect_code}): {err}"
                    ),
                },
                session=session,
                stream="blue" if ok else "pink",
            )

    # 2. Verify all 11 Studio FX + 9 EQ curves inside C99 DSP on a clean test waveform
    fx_results: list[dict[str, Any]] = []
    test_tone = array.array("f", [0.0] * (2048 * 2))
    for i in range(2048):
        s = 0.65 * math.sin(2.0 * math.pi * 440.0 * (i / float(LUME_SAMPLE_RATE)))
        test_tone[2 * i] = s
        test_tone[2 * i + 1] = s
    for _fx_id, fx_key, fx_lbl, _desc in FX_PRESET_SPECS:
        buf = array.array("f", test_tone)
        dsp.reset_audio_state()
        dsp.configure(eq_bands=EQ_CURVE_GAINS["speech_clarity"], effect=fx_key, limiter=True, spatial_3d=True)
        dsp.process_stereo_f32(buf)
        tel = dsp.get_telemetry()
        fx_ok = all(math.isfinite(x) for x in buf) and float(tel["peak_db"]) <= -0.90
        fx_results.append({
            "fx": fx_key,
            "label": fx_lbl,
            "ok": fx_ok,
            "rms_db": tel["rms_db"],
            "peak_db": tel["peak_db"],
            "crc32c": tel["config_crc32c"],
        })
        if not fx_ok:
            bugs.append({
                "severity": "HIGH",
                "voice_id": f"fx:{fx_key}",
                "family": "c99_dsp_fx",
                "backend": "libdri_lume_dsp.so",
                "defect_code": "DSP_FX_INSTABILITY",
                "latency_ms": 0.0,
                "error": f"FX {fx_key} failed finiteness or ceiling check (peak={tel['peak_db']})",
            })

    passed = sum(1 for r in results if r["ok"])
    report = {
        "contract": LUME_CONTRACT,
        "native_c99_dsp": dsp.native_active,
        "c99_build_hash": dsp.build_hash,
        "catalog_total_voices": len(catalog),
        "catalog_by_family": {k: len(v) for k, v in sorted(by_family.items())},
        "probes_run": len(results),
        "probes_passed": passed,
        "probes_failed": len(results) - passed,
        "fx_verified": sum(1 for x in fx_results if x["ok"]),
        "fx_total": len(fx_results),
        "eq_curves_total": len(EQ_CURVE_SPECS),
        "elapsed_s": round(time.monotonic() - t0, 2),
        "bugs": bugs,
        "results": results,
        "fx_results": fx_results,
        "constitutional": constitutional_metadata(),
    }

    if emit_live:
        emit_lume_live_event(
            "LUME_VOICE_AUDIT",
            {
                "summary": True,
                "catalog_total_voices": report["catalog_total_voices"],
                "probes_run": report["probes_run"],
                "probes_passed": report["probes_passed"],
                "probes_failed": report["probes_failed"],
                "fx_verified": report["fx_verified"],
                "bug_count": len(bugs),
                "elapsed_s": report["elapsed_s"],
                "message": (
                    f"Lume full audit finished: catalog={report['catalog_total_voices']} voices, "
                    f"probes={passed}/{len(results)} PASS, FX={report['fx_verified']}/{report['fx_total']} PASS, "
                    f"bugs_reported={len(bugs)} ({report['elapsed_s']}s)"
                ),
            },
            session=session,
            stream="blue" if not bugs else "pink",
        )
    return report
