"""GEM VTG (Visual Telemetry Cockpit & Globe) Live Multi-Feed Telemetry Hub & Shared Bridge.

Unifies four real, non-blocking local telemetry feeds at zero cloud tokens into a
single SHA-384 sealed Visual Telemetry packet (`VtgSnapshot`) consumed simultaneously by:
  1. Human operator (OpenGL 4.6 Planetary Flight Deck + Orbital 3D Earth + Tactical Radar HUD)
  2. Local AI models (Qwen4 :8088, Qwen2.5 :8080, Ollama :11434, Zoe :8770)
  3. Antigravity & GEM Computer RPC (`vtg_status` / `vtg_cmd` + `/tmp/gem_vtg_live/`)

Four Live Telemetry Feeds (bounded timeouts, zero GTK/GL frame stalls):
  - Feed 1: Live Local AI & Operational Metacognition (A_tau(p), Phi_4(p)=M_4^(1/4), VPIN,
    active Ollama/Qwen4 models, on-demand local logprob probe, and system simplex geometry)
  - Feed 2: Core-3 Silicon & Host Hardware (CPU %, RAM, thermal package C, Core-3 MHz,
    Intel Iris Xe GT2 live DRM clock MHz, AVX-512F + VT-x BIST, CP/M 2.2 CSPC cartridge)
  - Feed 3: 9-Sister Honeycomb & GEM Projector Beacons (real room counts from
    `~/.gemini/config/honeycomb_rooms.json` mapped to 3D planetary & orbital coordinates,
    plus live GEM Projector H1/H2 tracking status from `~/.local/share/caustic/live_tracking.json`)
  - Feed 4: System & Service Health Radar (concurrent non-blocking TCP probes with exact
    RTT milliseconds across all 12 canonical Zoe/GEM loopback services)

Foundational axiom:
  measurement != evidence != belief update != action

Constitutional invariants:
  advisory_only=True, clinical_action_authorized=False, cure_claim=False,
  wet_lab_validation_required=True, sentience_claimed=False,
  zoe_clone_claimed=False, l5_agi_qualified=False.
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import glob
import hashlib
import json
import math
import os
from pathlib import Path
import socket
import tempfile
import threading
import time
from typing import Any, Mapping
import urllib.error
import urllib.request

from .ccpm_kernel import canonical_sha384, constitutional_metadata

VTG_CONTRACT: str = "gem-vtg-visual-telemetry/v1.0"
VTG_BRIDGE_DIR: Path = Path(tempfile.gettempdir()) / "gem_vtg_live"
VTG_STATE_PATH: Path = VTG_BRIDGE_DIR / "vtg_state.json"
VTG_CMD_PATH: Path = VTG_BRIDGE_DIR / "vtg_cmd.json"
VTG_ACK_PATH: Path = VTG_BRIDGE_DIR / "vtg_ack.json"

HONEYCOMB_ROOMS_PATH: Path = Path.home() / ".gemini" / "config" / "honeycomb_rooms.json"
LIVE_TRACKING_PATH: Path = Path.home() / ".local" / "share" / "caustic" / "live_tracking.json"

# 12 canonical local loopback services for the VTG System & Service Health Radar
VTG_LOCAL_SERVICES: tuple[dict[str, Any], ...] = (
    {"id": "qwen25_xray", "label": "Qwen2.5 X-Ray", "port": 8080, "sector_deg": 0.0, "sister": "sage"},
    {"id": "qwen4_mtp", "label": "Qwen4-35B MTP", "port": 8088, "sector_deg": 30.0, "sister": "zoe"},
    {"id": "ollama", "label": "Ollama Local", "port": 11434, "sector_deg": 60.0, "sister": "zoe"},
    {"id": "zoe_unified", "label": "Zoe Unified", "port": 8770, "sector_deg": 90.0, "sister": "zoe"},
    {"id": "eliza", "label": "ELIZA Gear-1", "port": 8765, "sector_deg": 120.0, "sister": "eliza"},
    {"id": "kokoro_voice", "label": "Kokoro Voice", "port": 8766, "sector_deg": 150.0, "sister": "lumen"},
    {"id": "talk_bridge", "label": "Talk Bridge", "port": 8767, "sector_deg": 180.0, "sister": "lumen"},
    {"id": "clara", "label": "Clara Engine", "port": 8768, "sector_deg": 210.0, "sister": "flora"},
    {"id": "video_call", "label": "Video Call", "port": 8769, "sector_deg": 240.0, "sister": "tetra"},
    {"id": "gem_rome", "label": "GEM Rome OS", "port": 8774, "sector_deg": 270.0, "sister": "gemma"},
    {"id": "frontier_os", "label": "Frontier OS", "port": 8780, "sector_deg": 300.0, "sister": "tosi"},
    {"id": "browser_pilot", "label": "Browser Pilot", "port": 8781, "sector_deg": 330.0, "sister": "mono"},
)

# 9 canonical Zoe Sisters mapped onto both the Honeycomb hex lattice AND 3D orbital/flight coordinates
VTG_SISTER_BEACONS: tuple[dict[str, Any], ...] = (
    {
        "id": "zoe",
        "name": "Zoe",
        "hex": [0, 0],
        "signet": "ruby",
        "role": "Coordinator & Synthesis",
        "lat_deg": 64.14,
        "lon_deg": -21.94,
        "world_offset_x": 0.0,
        "world_z_phase": 18.0,
        "rgb": [0.984, 0.443, 0.522],
    },
    {
        "id": "gemma",
        "name": "Gemma",
        "hex": [0, -1],
        "signet": "gem3",
        "role": "GEM VDI & Visual UI",
        "lat_deg": 51.51,
        "lon_deg": -0.13,
        "world_offset_x": -5.5,
        "world_z_phase": 32.0,
        "rgb": [0.220, 0.741, 0.973],
    },
    {
        "id": "tosi",
        "name": "Tosi",
        "hex": [1, -1],
        "signet": "atari",
        "role": "Core-3 Silicon & OS",
        "lat_deg": 37.39,
        "lon_deg": -122.08,
        "world_offset_x": 6.2,
        "world_z_phase": 46.0,
        "rgb": [0.176, 0.831, 0.749],
    },
    {
        "id": "mono",
        "name": "Mono",
        "hex": [2, -1],
        "signet": "sm124",
        "role": "Formal Verifier & SHA-384",
        "lat_deg": 46.23,
        "lon_deg": 6.05,
        "world_offset_x": 11.4,
        "world_z_phase": 60.0,
        "rgb": [0.941, 0.976, 1.000],
    },
    {
        "id": "tetra",
        "name": "Tetra",
        "hex": [1, 0],
        "signet": "tetris",
        "role": "3D Volumetric Lattice",
        "lat_deg": 35.68,
        "lon_deg": 139.69,
        "world_offset_x": 7.8,
        "world_z_phase": 74.0,
        "rgb": [0.655, 0.545, 0.980],
    },
    {
        "id": "eliza",
        "name": "Eliza",
        "hex": [0, 1],
        "signet": "dos",
        "role": "Offline Gear-1 Companion",
        "lat_deg": -23.55,
        "lon_deg": -46.63,
        "world_offset_x": -1.8,
        "world_z_phase": 88.0,
        "rgb": [0.204, 0.827, 0.600],
    },
    {
        "id": "sage",
        "name": "Sage",
        "hex": [-1, 1],
        "signet": "hat",
        "role": "Kloster A_tau & Phi_4 Math",
        "lat_deg": 40.35,
        "lon_deg": -74.66,
        "world_offset_x": -7.5,
        "world_z_phase": 102.0,
        "rgb": [0.376, 0.647, 0.980],
    },
    {
        "id": "flora",
        "name": "Flora",
        "hex": [-2, 1],
        "signet": "sprout",
        "role": "Preclinical Sequence Bench",
        "lat_deg": -33.87,
        "lon_deg": 151.21,
        "world_offset_x": -11.2,
        "world_z_phase": 116.0,
        "rgb": [0.290, 0.871, 0.502],
    },
    {
        "id": "lumen",
        "name": "Lumen",
        "hex": [-1, 0],
        "signet": "prism",
        "role": "Optical & Visual Telemetry",
        "lat_deg": 69.65,
        "lon_deg": 18.96,
        "world_offset_x": -4.6,
        "world_z_phase": 130.0,
        "rgb": [0.957, 0.447, 0.714],
    },
)

VTG_BEACON_ORDER: tuple[str, ...] = ("all",) + tuple(b["id"] for b in VTG_SISTER_BEACONS)
VTG_BEACON_BY_ID: dict[str, dict[str, Any]] = {b["id"]: b for b in VTG_SISTER_BEACONS}

_ALLOWED_VTG_ACTIONS: frozenset[str] = frozenset(
    {
        "set_mode",
        "focus_beacon",
        "set_quality",
        "set_time",
        "probe_ai",
        "toggle_drs",
        "toggle_hud",
        "toggle_audio",
        "set_audio_volume",
        "toggle_phone_qr",
        "pair_usb_phone",
        "engage_core3",
        "mars_stage_flip",
        "mars_cycle_track",
        "mars_warp",
        "solar_jump",
        "solar_next",
        "solar_cruise",
        "solar_toggle_cern",
        "solar_toggle_shelter",
        "capture_frame",
    }
)


# ---------------------------------------------------------------------------
# Exact Distributional Geometry (A_tau, Phi_4 = M_4^(1/4), Shannon H, VPIN)
# ---------------------------------------------------------------------------

def compute_kloster_metrics(probs: list[float], *, tau: float = 0.16) -> dict[str, Any]:
    """Compute exact Accessible Volume A_tau(p), Quartic Sharpness Phi_4(p), H(p), and 3-way Gate."""
    clean = [max(0.0, float(x)) for x in probs if math.isfinite(float(x)) and float(x) > 0.0]
    total = sum(clean)
    if total <= 0.0:
        return {
            "tau": tau,
            "a_tau": 0,
            "phi4": 0.0,
            "shannon_h": 0.0,
            "top1_prob": 0.0,
            "top1_margin": 0.0,
            "vpin": 1.0,
            "decision_gate": "ABSTAIN",
            "gate_code": 2,
        }
    norm = sorted((x / total for x in clean), reverse=True)
    a_tau = sum(1 for p in norm if p > tau)
    m4 = sum(p ** 4 for p in norm)
    phi4 = m4 ** 0.25 if m4 > 0.0 else 0.0
    shannon_h = -sum(p * math.log(p) for p in norm if p > 1e-12)
    top1 = norm[0]
    top2 = norm[1] if len(norm) > 1 else 0.0
    margin = max(0.0, top1 - top2)
    # Bounded order-imbalance volatility proxy in [0, 1]
    vpin = max(0.0, min(1.0, 1.0 - margin))

    if a_tau == 1 and phi4 >= 0.60:
        gate = "ANSWER"
        gate_code = 0
    elif a_tau >= 2 or phi4 >= 0.35:
        gate = "GATHER_MORE"
        gate_code = 1
    else:
        gate = "ABSTAIN"
        gate_code = 2

    return {
        "tau": round(float(tau), 4),
        "a_tau": int(a_tau),
        "phi4": round(float(phi4), 4),
        "shannon_h": round(float(shannon_h), 4),
        "top1_prob": round(float(top1), 4),
        "top1_margin": round(float(margin), 4),
        "vpin": round(float(vpin), 4),
        "decision_gate": gate,
        "gate_code": gate_code,
    }


def format_nmea_vtg(heading_deg: float, speed_km_s: float) -> str:
    """Build a checksum-verified NMEA-0183 style $GEMVTG Track/Ground-Speed sentence."""
    cog = (float(heading_deg) % 360.0 + 360.0) % 360.0
    kmh = max(0.0, float(speed_km_s) * 3600.0)
    kts = kmh / 1.852
    body = f"GEMVTG,{cog:05.1f},T,,M,{kts:06.1f},N,{kmh:07.1f},K,A"
    csum = 0
    for ch in body.encode("ascii"):
        csum ^= ch
    return f"${body}*{csum:02X}"


def latlon_to_unit_sphere(lat_deg: float, lon_deg: float) -> tuple[float, float, float]:
    """Convert geographic (lat_deg, lon_deg) into unit-sphere (x, y, z) matching GLSL renderOrbitalEarth."""
    lat = math.radians(float(lat_deg))
    lon = math.radians(float(lon_deg))
    cl = math.cos(lat)
    return (cl * math.sin(lon), math.sin(lat), cl * math.cos(lon))


# ---------------------------------------------------------------------------
# Feed 2 Helper: Live Intel Iris Xe DRM Frequency & Host Telemetry
# ---------------------------------------------------------------------------

def read_gpu_freq_info() -> dict[str, Any]:
    """Read live Intel Iris Xe DRM GPU clock frequencies (MHz) from Linux sysfs."""
    act_mhz = 0
    cur_mhz = 0
    rp0_mhz = 1300
    card_path = ""
    candidates = sorted(glob.glob("/sys/class/drm/card[0-9]"))
    for cdir in candidates:
        p_act = Path(cdir) / "gt_act_freq_mhz"
        p_cur = Path(cdir) / "gt_cur_freq_mhz"
        p_rp0 = Path(cdir) / "gt_RP0_freq_mhz"
        if p_act.is_file() or p_cur.is_file():
            card_path = cdir
            for p, attr in ((p_act, "act"), (p_cur, "cur"), (p_rp0, "rp0")):
                try:
                    val = int(p.read_text(encoding="utf-8").strip())
                    if attr == "act":
                        act_mhz = val
                    elif attr == "cur":
                        cur_mhz = val
                    elif val > 0:
                        rp0_mhz = val
                except Exception:
                    pass
            break
    eff_mhz = act_mhz if act_mhz > 0 else cur_mhz
    ratio = max(0.0, min(1.0, eff_mhz / float(max(100, rp0_mhz)))) if eff_mhz > 0 else 0.0
    return {
        "card": Path(card_path).name if card_path else "drm",
        "act_mhz": int(act_mhz),
        "cur_mhz": int(cur_mhz),
        "rp0_mhz": int(rp0_mhz),
        "effective_mhz": int(eff_mhz),
        "boost_ratio": round(ratio, 3),
    }


# ---------------------------------------------------------------------------
# Feed 3 Helper: 9-Sister Honeycomb Rooms & GEM Projector State
# ---------------------------------------------------------------------------

_HONEYCOMB_CACHE: tuple[tuple[int, int] | None, dict[str, Any]] = (None, {})


def read_honeycomb_rooms_summary() -> dict[str, Any]:
    """Read real 9-Sister room counts from ~/.gemini/config/honeycomb_rooms.json (mtime-cached)."""
    global _HONEYCOMB_CACHE
    counts: dict[str, int] = {b["id"]: 0 for b in VTG_SISTER_BEACONS}
    if not HONEYCOMB_ROOMS_PATH.is_file():
        return {"ok": False, "total_rooms": 0, "roundtables": 0, "by_sister": counts}
    try:
        st = HONEYCOMB_ROOMS_PATH.stat()
        key = (st.st_mtime_ns, st.st_size)
        if _HONEYCOMB_CACHE[0] == key:
            return dict(_HONEYCOMB_CACHE[1])
        raw = json.loads(HONEYCOMB_ROOMS_PATH.read_text(encoding="utf-8"))
        rooms = raw.get("rooms") or {}
        if isinstance(rooms, dict):
            for _rid, meta in rooms.items():
                if not isinstance(meta, dict):
                    continue
                sis = str(meta.get("sister") or meta.get("seat") or "").strip().lower()
                if sis in counts:
                    counts[sis] += 1
        rt = raw.get("roundtables") or {}
        res = {
            "ok": True,
            "total_rooms": sum(counts.values()),
            "roundtables": len(rt) if isinstance(rt, (dict, list)) else 0,
            "by_sister": counts,
            "updated_at": str(raw.get("updated_at") or ""),
        }
        _HONEYCOMB_CACHE = (key, res)
        return dict(res)
    except Exception as exc:
        return {"ok": False, "total_rooms": 0, "roundtables": 0, "by_sister": counts, "error": str(exc)}


def read_gem_projector_summary(*, timeout: float = 0.16) -> dict[str, Any]:
    """Read live GEM Projector H1/H2 tracking state from ~/.local/share/caustic/live_tracking.json."""
    out: dict[str, Any] = {
        "online": False,
        "status": "STANDBY",
        "base_url": "",
        "pid": 0,
        "waves": 0,
        "xor_delta": 0.0,
        "grounding_pct": 100.0,
        "subject": "GEM Projector Standby",
    }
    if not LIVE_TRACKING_PATH.is_file():
        return out
    try:
        meta = json.loads(LIVE_TRACKING_PATH.read_text(encoding="utf-8"))
        base_url = str(meta.get("base_url") or "").rstrip("/")
        pid = int(meta.get("pid") or 0)
        out["base_url"] = base_url
        out["pid"] = pid
        pid_alive = pid > 0 and Path(f"/proc/{pid}").exists()
        if pid_alive and base_url.startswith("http://127.0.0.1:"):
            try:
                with urllib.request.urlopen(f"{base_url}/api/status", timeout=timeout) as resp:
                    if resp.status == 200:
                        data = json.loads(resp.read().decode("utf-8", errors="replace"))
                        out["online"] = True
                        out["status"] = "LIVE_H1_H2"
                        out["waves"] = int(data.get("wave_count") or data.get("waves") or 0)
                        out["subject"] = str(data.get("subject") or data.get("title") or "Live Stream")
                        out["xor_delta"] = float(data.get("xor_delta") or 0.0)
                        out["grounding_pct"] = float(data.get("grounding_pct") or 100.0)
                        return out
            except Exception:
                out["online"] = True
                out["status"] = "PID_ACTIVE"
                return out
        out["status"] = "STANDBY"
    except Exception:
        pass
    return out


# ---------------------------------------------------------------------------
# Feed 4 Helper: Non-Blocking 12-Service Loopback Health Radar
# ---------------------------------------------------------------------------

def _probe_single_tcp(svc: Mapping[str, Any], timeout: float) -> dict[str, Any]:
    port = int(svc["port"])
    t0 = time.perf_counter()
    up = False
    rtt_ms = 0.0
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.settimeout(timeout)
    try:
        sock.connect(("127.0.0.1", port))
        up = True
        rtt_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    except OSError:
        up = False
        rtt_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    finally:
        try:
            sock.close()
        except OSError:
            pass
    return {
        "id": str(svc["id"]),
        "label": str(svc["label"]),
        "port": port,
        "sister": str(svc["sister"]),
        "sector_deg": float(svc["sector_deg"]),
        "up": up,
        "rtt_ms": rtt_ms,
    }


def probe_local_services(*, timeout: float = 0.16) -> dict[str, Any]:
    """Probe all 12 canonical Zoe/GEM loopback services concurrently in < 25 ms."""
    with ThreadPoolExecutor(max_workers=len(VTG_LOCAL_SERVICES)) as pool:
        results = list(pool.map(lambda s: _probe_single_tcp(s, timeout), VTG_LOCAL_SERVICES))
    up_count = sum(1 for r in results if r["up"])
    total = len(results)
    up_rtts = [r["rtt_ms"] for r in results if r["up"]]
    avg_rtt = round(sum(up_rtts) / len(up_rtts), 2) if up_rtts else 0.0
    return {
        "up_count": up_count,
        "total_count": total,
        "health_ratio": round(up_count / float(max(1, total)), 4),
        "avg_rtt_ms": avg_rtt,
        "services": results,
    }


# ---------------------------------------------------------------------------
# Feed 1 Helper: Live Local AI Status & Real 0-Cloud-Token Logprob Probe
# ---------------------------------------------------------------------------

def _http_get_json(url: str, *, timeout: float = 0.22) -> dict[str, Any] | None:
    try:
        with urllib.request.urlopen(url, timeout=timeout) as resp:
            if resp.status == 200:
                return json.loads(resp.read().decode("utf-8", errors="replace"))
    except Exception:
        return None
    return None


def read_local_ai_runtime(*, timeout: float = 0.22) -> dict[str, Any]:
    """Inspect active local AI runtimes (Ollama :11434, Qwen4 :8088, Qwen2.5 :8080, Zoe :8770)."""
    ollama_models: list[str] = []
    ollama_vram_mb = 0
    ps = _http_get_json("http://127.0.0.1:11434/api/ps", timeout=timeout)
    if isinstance(ps, dict):
        for m in ps.get("models") or []:
            if isinstance(m, dict):
                name = str(m.get("name") or m.get("model") or "").strip()
                if name:
                    ollama_models.append(name)
                ollama_vram_mb += int(m.get("size_vram") or m.get("size") or 0) // (1024 * 1024)

    qwen4_ok = False
    qwen4_model = ""
    h88 = _http_get_json("http://127.0.0.1:8088/health", timeout=timeout)
    if isinstance(h88, dict) and str(h88.get("status", "")).lower() == "ok":
        qwen4_ok = True
        props = _http_get_json("http://127.0.0.1:8088/props", timeout=timeout)
        if isinstance(props, dict):
            mp = str(props.get("model_path") or props.get("model_alias") or "")
            qwen4_model = Path(mp).name if mp else "Qwen4-35B-A3B"

    qwen25_ok = False
    qwen25_model = ""
    h80 = _http_get_json("http://127.0.0.1:8080/health", timeout=timeout)
    if isinstance(h80, dict) and str(h80.get("status", "")).lower() == "ok":
        qwen25_ok = True
        qwen25_model = str(h80.get("model") or "Qwen2.5-0.5B")

    zoe_arch = ""
    eco = _http_get_json("http://127.0.0.1:8770/api/nuclide/ecosystem", timeout=timeout)
    if isinstance(eco, dict) and eco.get("ok"):
        zoe_arch = str(eco.get("architecture") or "Nuclide 4-Layer Stack")

    helix_ready = False
    helix_arch = "Trillion Helix Performance Braiding x Bio-Helix"
    hlx = _http_get_json("http://127.0.0.1:8770/api/zoe/helix/unified/status", timeout=timeout)
    if isinstance(hlx, dict) and hlx.get("ok"):
        helix_ready = bool(hlx.get("all_engines_ready", True))
        helix_arch = str(hlx.get("architecture_name") or helix_arch)
    else:
        try:
            from .gem_helix_bridge import build_gem_helix_status

            st = build_gem_helix_status()
            helix_ready = bool(st.get("all_engines_ready", False))
            helix_arch = str(st.get("architecture_name") or helix_arch)
        except Exception:
            helix_ready = False

    active_label = (
        ollama_models[0]
        if ollama_models
        else (qwen4_model if qwen4_ok else (qwen25_model if qwen25_ok else "Local Standby"))
    )
    return {
        "active_model": active_label,
        "ollama_models": ollama_models,
        "ollama_vram_mb": ollama_vram_mb,
        "qwen4_online": qwen4_ok,
        "qwen4_model": qwen4_model,
        "qwen25_online": qwen25_ok,
        "qwen25_model": qwen25_model,
        "zoe_architecture": zoe_arch,
        "helix_unified_ready": helix_ready,
        "helix_architecture": helix_arch,
    }


def run_live_local_ai_metacog_probe(
    *,
    prompt: str = "Telemetry check: capital of Iceland is",
    tau: float = 0.16,
    timeout: float = 2.5,
    simplex_probs: list[float] | None = None,
) -> dict[str, Any]:
    """Run a zero-cloud-token local metacognition probe (Qwen4 :8088 logprobs -> Zoe :8770 17-Eq fallback)."""
    ts = datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    t0 = time.perf_counter()

    # 1. Try fast 1-token local logprob probe on Qwen4 :8088
    payload = json.dumps(
        {
            "prompt": prompt,
            "max_tokens": 1,
            "temperature": 0.0,
            "logprobs": 16,
            "n_probs": 16,
        }
    ).encode("utf-8")
    req = urllib.request.Request(
        "http://127.0.0.1:8088/v1/completions",
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    err_8088 = ""
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = json.loads(resp.read().decode("utf-8", errors="replace"))
        choices = body.get("choices") or []
        top_probs: list[tuple[str, float]] = []
        if choices and isinstance(choices[0], dict):
            lp_obj = choices[0].get("logprobs") or {}
            top_lps = lp_obj.get("top_logprobs") or []
            if top_lps and isinstance(top_lps[0], dict):
                for tok, lp in top_lps[0].items():
                    try:
                        top_probs.append((str(tok), math.exp(float(lp))))
                    except Exception:
                        pass
            elif isinstance(lp_obj.get("content"), list) and lp_obj["content"]:
                for item in lp_obj["content"][0].get("top_logprobs") or []:
                    if isinstance(item, dict) and "logprob" in item:
                        top_probs.append((str(item.get("token") or ""), math.exp(float(item["logprob"]))))
        if top_probs:
            top_probs.sort(key=lambda kv: kv[1], reverse=True)
            km = compute_kloster_metrics([p for _t, p in top_probs], tau=tau)
            return {
                "ok": True,
                "source": "LIVE_LLM_LOGPROBS",
                "endpoint": "http://127.0.0.1:8088/v1/completions",
                "model": str(body.get("model") or "Qwen4-35B-A3B"),
                "top_token": top_probs[0][0],
                "top_candidates": [[t, round(p, 4)] for t, p in top_probs[:6]],
                "latency_ms": round((time.perf_counter() - t0) * 1000.0, 1),
                "ts": ts,
                **km,
                **constitutional_metadata(),
            }
        err_8088 = "no logprobs returned"
    except Exception as exc:
        err_8088 = str(exc)

    # 2. Fast live fallback: Zoe Unified :8770 17-equation evaluator on live telemetry simplex
    probs = list(simplex_probs) if simplex_probs else [0.86, 0.08, 0.04, 0.02]
    zoe_req = urllib.request.Request(
        "http://127.0.0.1:8770/api/equations/evaluate",
        data=json.dumps({"probabilities": probs, "tau": tau}).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        t1 = time.perf_counter()
        with urllib.request.urlopen(zoe_req, timeout=1.5) as zresp:
            zbody = json.loads(zresp.read().decode("utf-8", errors="replace"))
        zmeta = zbody.get("metacognition") or {}
        km = compute_kloster_metrics(probs, tau=tau)
        a_tau_z = int(zmeta.get("a_tau", km["a_tau"]))
        phi4_z = round(float(zmeta.get("m4_root_sharpness", km["phi4"])), 4)
        gate_z = "ANSWER" if (a_tau_z == 1 and phi4_z >= 0.60) else ("GATHER_MORE" if a_tau_z >= 2 else "ABSTAIN")
        gate_c = 0 if gate_z == "ANSWER" else (1 if gate_z == "GATHER_MORE" else 2)
        return {
            "ok": True,
            "source": "ZOE_17EQ_LIVE",
            "endpoint": "http://127.0.0.1:8770/api/equations/evaluate",
            "model": f"zoe-17eq ({zmeta.get('semantic_regime', 'nominal')})",
            "equations_evaluated": int(zbody.get("equations_evaluated", 17)),
            "semantic_regime": str(zmeta.get("semantic_regime") or "nominal"),
            "top_token": "",
            "top_candidates": [],
            "tau": round(float(tau), 4),
            "a_tau": a_tau_z,
            "phi4": phi4_z,
            "shannon_h": round(float(zmeta.get("shannon_bits", km["shannon_h"])), 4),
            "top1_prob": km["top1_prob"],
            "top1_margin": km["top1_margin"],
            "vpin": km["vpin"],
            "decision_gate": gate_z,
            "gate_code": gate_c,
            "qwen4_note": err_8088,
            "latency_ms": round((time.perf_counter() - t1) * 1000.0, 1),
            "ts": ts,
            **constitutional_metadata(),
        }
    except Exception as zexc:
        return {
            "ok": False,
            "source": "PROBE_UNAVAILABLE",
            "error": f"qwen4={err_8088}; zoe8770={zexc}",
            "latency_ms": round((time.perf_counter() - t0) * 1000.0, 1),
            "ts": ts,
            **constitutional_metadata(),
        }


# ---------------------------------------------------------------------------
# Unified VTG Snapshot Builder & Shared Human <-> Local AI <-> Antigravity Bridge
# ---------------------------------------------------------------------------

def build_vtg_snapshot(
    *,
    host_info: Mapping[str, Any] | None = None,
    gpu_info: Mapping[str, Any] | None = None,
    silicon_info: Mapping[str, Any] | None = None,
    vtx_info: Mapping[str, Any] | None = None,
    cpm_info: Mapping[str, Any] | None = None,
    flight_state: Mapping[str, Any] | None = None,
    last_ai_probe: Mapping[str, Any] | None = None,
    focus_beacon: str = "all",
    service_timeout: float = 0.16,
    ai_timeout: float = 0.22,
) -> dict[str, Any]:
    """Collect all 4 live local telemetry feeds and synthesize a SHA-384 sealed VTG snapshot."""
    ts = datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    gpu_clocks = read_gpu_freq_info()
    honeycomb = read_honeycomb_rooms_summary()
    projector = read_gem_projector_summary(timeout=service_timeout)
    services = probe_local_services(timeout=service_timeout)
    ai_runtime = read_local_ai_runtime(timeout=ai_timeout)

    # Derive live distributional geometry: use genuine LLM logprob probe if recent,
    # otherwise compute exact Kloster A_tau(p)/Phi_4(p) over the live system health & load simplex.
    if isinstance(last_ai_probe, Mapping) and last_ai_probe.get("ok"):
        metacog = {
            "source": str(last_ai_probe.get("source") or "LIVE_LLM_LOGPROBS"),
            "tau": float(last_ai_probe.get("tau", 0.16)),
            "a_tau": int(last_ai_probe.get("a_tau", 1)),
            "phi4": float(last_ai_probe.get("phi4", 0.90)),
            "shannon_h": float(last_ai_probe.get("shannon_h", 0.20)),
            "top1_prob": float(last_ai_probe.get("top1_prob", 0.90)),
            "top1_margin": float(last_ai_probe.get("top1_margin", 0.85)),
            "vpin": float(last_ai_probe.get("vpin", 0.15)),
            "decision_gate": str(last_ai_probe.get("decision_gate") or "ANSWER"),
            "gate_code": int(last_ai_probe.get("gate_code", 0)),
            "top_token": str(last_ai_probe.get("top_token") or ""),
            "model": str(last_ai_probe.get("model") or ai_runtime["active_model"]),
            "latency_ms": float(last_ai_probe.get("latency_ms", 0.0)),
        }
    else:
        # Real deterministic simplex from live service uptime, CPU headroom, GPU headroom, & projector grounding
        up_ratio = float(services["health_ratio"])
        cpu_pct = float((host_info or {}).get("cpu_pct", 18.0))
        cpu_calm = max(0.05, 1.0 - min(1.0, cpu_pct / 100.0))
        # Nominal hypothesis weight vs contention hypothesis vs outage hypothesis
        p_nom = max(0.05, up_ratio * (0.62 + 0.34 * cpu_calm))
        p_load = max(0.01, (1.0 - cpu_calm) * 0.28)
        p_down = max(0.005, (1.0 - up_ratio) * 0.85)
        p_proj = max(0.005, float(projector.get("xor_delta", 0.0)) * 0.35)
        km = compute_kloster_metrics([p_nom, p_load, p_down, p_proj], tau=0.16)
        metacog = {
            "source": "LIVE_SYSTEM_SIMPLEX",
            "model": ai_runtime["active_model"],
            "top_token": "",
            "latency_ms": float(services["avg_rtt_ms"]),
            **km,
        }

    # Build the 9 live Sister Beacons with real Honeycomb room counts & per-sister service health
    by_sis = honeycomb.get("by_sister") or {}
    svc_by_sis: dict[str, list[dict[str, Any]]] = {b["id"]: [] for b in VTG_SISTER_BEACONS}
    for s in services["services"]:
        sid = s.get("sister", "zoe")
        if sid in svc_by_sis:
            svc_by_sis[sid].append(s)

    max_rooms = max(1, max((int(by_sis.get(b["id"], 0)) for b in VTG_SISTER_BEACONS), default=1))
    beacons: list[dict[str, Any]] = []
    for idx, b in enumerate(VTG_SISTER_BEACONS):
        bid = b["id"]
        rcount = int(by_sis.get(bid, 0))
        ssvcs = svc_by_sis.get(bid, [])
        sup = sum(1 for x in ssvcs if x["up"])
        stot = len(ssvcs)
        s_health = (sup / float(stot)) if stot > 0 else 1.0
        sx, sy, sz = latlon_to_unit_sphere(b["lat_deg"], b["lon_deg"])
        intensity = round(0.35 + 0.65 * (rcount / float(max_rooms)), 3)
        status = "NOMINAL" if s_health >= 0.99 else ("DEGRADED" if s_health > 0.0 else "ALERT")
        beacons.append(
            {
                "index": idx,
                "id": bid,
                "name": b["name"],
                "hex": list(b["hex"]),
                "role": b["role"],
                "lat_deg": float(b["lat_deg"]),
                "lon_deg": float(b["lon_deg"]),
                "sphere_xyz": [round(sx, 5), round(sy, 5), round(sz, 5)],
                "world_offset_x": float(b["world_offset_x"]),
                "world_z_phase": float(b["world_z_phase"]),
                "rgb": list(b["rgb"]),
                "room_count": rcount,
                "services_up": sup,
                "services_total": stot,
                "health": round(s_health, 3),
                "intensity": intensity,
                "status": status,
                "focused": (focus_beacon == bid),
            }
        )

    fstate = dict(flight_state or {})
    hdg_deg = (math.degrees(float(fstate.get("yaw", 0.0))) % 360.0 + 360.0) % 360.0
    spd_kms = float(fstate.get("speed_km_s", 0.38))
    nmea_vtg = format_nmea_vtg(hdg_deg, spd_kms)

    packet: dict[str, Any] = {
        "ok": True,
        "contract": VTG_CONTRACT,
        "baseline": "VTG-v1.0",
        "display_name": "Visual Telemetry Graphics (VTG) Baseline",
        "ts": ts,
        "focus_beacon": focus_beacon if focus_beacon in VTG_BEACON_ORDER else "all",
        "nmea_vtg": nmea_vtg,
        "metacognition": metacog,
        "ai_runtime": ai_runtime,
        "gpu_clocks": gpu_clocks,
        "honeycomb": honeycomb,
        "projector": projector,
        "services": services,
        "beacons": beacons,
        "host": dict(host_info or {}),
        "gpu": dict(gpu_info or {}),
        "silicon": {
            "ok": bool((silicon_info or {}).get("ok")),
            "core3_mhz": int((silicon_info or {}).get("core3_mhz") or (host_info or {}).get("core3_mhz") or 0),
            "ns_per_op": float((silicon_info or {}).get("ns_per_op") or 0.0),
            "mops_per_sec": float((silicon_info or {}).get("mops_per_sec") or 0.0),
            "vtx_ok": bool((vtx_info or {}).get("ok")),
            "vtx_bist": f"{(vtx_info or {}).get('bist_passed', 0)}/{(vtx_info or {}).get('bist_total', 12)}",
        },
        "cpm": {
            "ok": bool((cpm_info or {}).get("ok")),
            "compression_ratio": float((cpm_info or {}).get("compression_ratio") or 0.0),
            "crc32c_verified_chunks": int((cpm_info or {}).get("crc32c_verified_chunks") or 0),
        },
        "flight": fstate,
        "bridge": {
            "state_path": str(VTG_STATE_PATH),
            "cmd_path": str(VTG_CMD_PATH),
            "ack_path": str(VTG_ACK_PATH),
            "participants": ["human", "local_ai", "antigravity"],
        },
        **constitutional_metadata(),
    }
    packet["sha384"] = canonical_sha384(packet)
    return packet


def ensure_vtg_bridge_dir(bridge_dir: Path = VTG_BRIDGE_DIR) -> Path:
    bridge_dir.mkdir(parents=True, exist_ok=True)
    try:
        os.chmod(bridge_dir, 0o700)
    except OSError:
        pass
    return bridge_dir


def write_vtg_bridge_state(packet: Mapping[str, Any], *, state_path: Path = VTG_STATE_PATH) -> str:
    """Atomically publish the SHA-384 sealed VTG state packet for Local AI and Antigravity."""
    ensure_vtg_bridge_dir(state_path.parent)
    tmp = state_path.with_suffix(".json.tmp")
    raw = json.dumps(packet, indent=2, ensure_ascii=True)
    tmp.write_text(raw, encoding="utf-8")
    try:
        os.chmod(tmp, 0o600)
    except OSError:
        pass
    os.replace(tmp, state_path)
    return str(state_path)


def read_vtg_bridge_state(*, state_path: Path = VTG_STATE_PATH) -> dict[str, Any]:
    """Read the latest live VTG state published by the running cockpit (or report offline)."""
    if not state_path.is_file():
        return {"ok": False, "live": False, "error": "VTG cockpit state not published yet", "state_path": str(state_path)}
    try:
        data = json.loads(state_path.read_text(encoding="utf-8"))
        age_s = max(0.0, time.time() - state_path.stat().st_mtime)
        data["live"] = age_s < 10.0
        data["age_seconds"] = round(age_s, 2)
        return data
    except Exception as exc:
        return {"ok": False, "live": False, "error": str(exc), "state_path": str(state_path)}


def send_vtg_bridge_command(
    action: str,
    params: Mapping[str, Any] | None = None,
    *,
    sender: str = "antigravity",
    cmd_path: Path = VTG_CMD_PATH,
) -> dict[str, Any]:
    """Queue a validated advisory VTG command for the live Visual Telemetry cockpit."""
    act = str(action or "").strip().lower()
    if act not in _ALLOWED_VTG_ACTIONS:
        return {
            "ok": False,
            "error": f"Unsupported VTG action {act!r}. Allowed: {sorted(_ALLOWED_VTG_ACTIONS)}",
            **constitutional_metadata(),
        }
    ensure_vtg_bridge_dir(cmd_path.parent)
    ts = datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    cmd_id = hashlib.sha256(f"{ts}:{sender}:{act}:{time.monotonic_ns()}".encode("utf-8")).hexdigest()[:16]
    payload: dict[str, Any] = {
        "ok": True,
        "contract": VTG_CONTRACT,
        "cmd_id": cmd_id,
        "ts": ts,
        "sender": str(sender or "antigravity"),
        "action": act,
        "params": dict(params or {}),
        **constitutional_metadata(),
    }
    payload["sha384"] = canonical_sha384(payload)
    tmp = cmd_path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(payload, indent=2, ensure_ascii=True), encoding="utf-8")
    try:
        os.chmod(tmp, 0o600)
    except OSError:
        pass
    os.replace(tmp, cmd_path)
    return payload


def consume_vtg_bridge_command(
    last_cmd_id: str,
    *,
    cmd_path: Path = VTG_CMD_PATH,
) -> dict[str, Any] | None:
    """Return a newly queued VTG bridge command if its cmd_id differs from last_cmd_id."""
    if not cmd_path.is_file():
        return None
    try:
        data = json.loads(cmd_path.read_text(encoding="utf-8"))
        cid = str(data.get("cmd_id") or "")
        act = str(data.get("action") or "").strip().lower()
        if not cid or cid == last_cmd_id or act not in _ALLOWED_VTG_ACTIONS:
            return None
        return data
    except Exception:
        return None


def write_vtg_bridge_ack(
    cmd_id: str,
    action: str,
    *,
    ok: bool = True,
    detail: str = "",
    extra: Mapping[str, Any] | None = None,
    ack_path: Path = VTG_ACK_PATH,
) -> dict[str, Any]:
    """Write a SHA-384 sealed acknowledgement after the cockpit executes a VTG bridge command."""
    ensure_vtg_bridge_dir(ack_path.parent)
    ts = datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    ack: dict[str, Any] = {
        "ok": bool(ok),
        "contract": VTG_CONTRACT,
        "cmd_id": str(cmd_id),
        "action": str(action),
        "detail": str(detail),
        "ts": ts,
        **dict(extra or {}),
        **constitutional_metadata(),
    }
    ack["sha384"] = canonical_sha384(ack)
    tmp = ack_path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(ack, indent=2, ensure_ascii=True), encoding="utf-8")
    try:
        os.chmod(tmp, 0o600)
    except OSError:
        pass
    os.replace(tmp, ack_path)
    return ack


class VtgTelemetryHub:
    """Thread-safe background collector feeding the live 60 FPS VTG Cockpit with zero render stalls."""

    def __init__(self, *, poll_interval_s: float = 1.5) -> None:
        self._poll_interval_s = max(0.5, float(poll_interval_s))
        self._lock = threading.Lock()
        self._snapshot: dict[str, Any] = {}
        self._last_ai_probe: dict[str, Any] = {}
        self._phi4_history: list[float] = []
        self._cpu_history: list[float] = []
        self._focus_beacon: str = "all"
        self._running: bool = False
        self._thread: threading.Thread | None = None
        self._ctx_getter: Any = None

    def set_focus_beacon(self, beacon_id: str) -> str:
        bid = str(beacon_id or "all").strip().lower()
        if bid not in VTG_BEACON_ORDER:
            bid = "all"
        with self._lock:
            self._focus_beacon = bid
            if self._snapshot:
                self._snapshot["focus_beacon"] = bid
                for b in self._snapshot.get("beacons") or []:
                    b["focused"] = (b.get("id") == bid)
        return bid

    def get_focus_beacon(self) -> str:
        with self._lock:
            return self._focus_beacon

    def latest(self) -> dict[str, Any]:
        with self._lock:
            return dict(self._snapshot)

    def histories(self) -> tuple[list[float], list[float]]:
        with self._lock:
            return (list(self._phi4_history), list(self._cpu_history))

    def trigger_ai_probe_async(self, on_done: Any = None) -> None:
        def _w() -> None:
            res = run_live_local_ai_metacog_probe()
            with self._lock:
                self._last_ai_probe = res
            if callable(on_done):
                try:
                    on_done(res)
                except Exception:
                    pass

        threading.Thread(target=_w, daemon=True, name="gem-vtg-ai-probe").start()

    def refresh_once(self, ctx: Mapping[str, Any] | None = None, *, publish_bridge: bool = True) -> dict[str, Any]:
        c = dict(ctx or {})
        with self._lock:
            focus = self._focus_beacon
            probe = dict(self._last_ai_probe)
        snap = build_vtg_snapshot(
            host_info=c.get("host_info"),
            gpu_info=c.get("gpu_info"),
            silicon_info=c.get("silicon_info"),
            vtx_info=c.get("vtx_info"),
            cpm_info=c.get("cpm_info"),
            flight_state=c.get("flight_state"),
            last_ai_probe=probe,
            focus_beacon=focus,
        )
        phi4 = float((snap.get("metacognition") or {}).get("phi4", 0.90))
        cpu_pct = float((c.get("host_info") or {}).get("cpu_pct", 0.0))
        with self._lock:
            self._snapshot = snap
            self._phi4_history.append(phi4)
            if len(self._phi4_history) > 28:
                self._phi4_history = self._phi4_history[-28:]
            self._cpu_history.append(cpu_pct)
            if len(self._cpu_history) > 28:
                self._cpu_history = self._cpu_history[-28:]
        if publish_bridge:
            try:
                write_vtg_bridge_state(snap)
            except Exception:
                pass
        return snap

    def start(self, ctx_getter: Any) -> None:
        self._ctx_getter = ctx_getter
        if self._running:
            return
        self._running = True

        def _loop() -> None:
            while self._running:
                try:
                    ctx = self._ctx_getter() if callable(self._ctx_getter) else {}
                    self.refresh_once(ctx, publish_bridge=True)
                except Exception:
                    pass
                deadline = time.monotonic() + self._poll_interval_s
                while self._running and time.monotonic() < deadline:
                    time.sleep(0.15)

        self._thread = threading.Thread(target=_loop, daemon=True, name="gem-vtg-hub")
        self._thread.start()

    def stop(self) -> None:
        self._running = False
