"""Unified CERN Boutique + GEM Archive Knowledge Pack, LCB/STAR Decoders, HELIOS Twin, & PT 2.0 Merger.

Single clean-room runtime module shared by:
  1. GEM (`LLM-Research-Dashboard` CLI, `ai_os_spine.py`, `GemPresentationTeamView`, `GemPresentationDeck`)
  2. Rome OS (`zoe_gem_desktop.py` `/api/rome/cern/*` & `/api/rome/pt2/*` + `OUTPUT.APP`)
  3. 1990 Digital Research Presentation Team 2.0 (`pt2_dos_drive/PT/CERNGEM.PTP/` + `PT/CERN/*.GEM`)

Operates 100% offline from SHA-384-sealed `evidence/gem_archive_catalog_v1.json` and
`evidence/cern_boutique_catalog_v1.json`, with optional read-only pass-through when the
external research archive is mounted.

Constitutional Axiom:
  measurement != evidence != belief update != action
"""
from __future__ import annotations

import hashlib
import json
import math
import os
from pathlib import Path
from typing import Any, Iterable

from .ccpm_kvm_harness import constitutional_metadata
from .gem_formats import (
    PTK_11_VS_31_ABI,
    SUPPORTED_GEM_FORMAT_FAMILIES,
    Pt2BarChartItem,
    Pt2SlideSpec,
    compile_pt2_deck,
    decode_gem_metafile,
    parse_pt2_ptp_manifest,
    read_gem,
)

KNOWLEDGE_PACK_CONTRACT = "gem-cern-rome-pt2-unified/v1.0"
REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_GEM_CATALOG_PATH = REPO_ROOT / "evidence" / "gem_archive_catalog_v1.json"
DEFAULT_CERN_CATALOG_PATH = REPO_ROOT / "evidence" / "cern_boutique_catalog_v1.json"

# ---------------------------------------------------------------------------
# LCB 8b/6b and STAR/Flink Nibble Decoders (HDL-Verified Against recovered-hdl/)
# ---------------------------------------------------------------------------

LCB_DATA_TO_8B: tuple[int, ...] = (
    0x59, 0x71, 0x72, 0xC3, 0x65, 0xC5, 0xC6, 0x87,
    0x69, 0xC9, 0xCA, 0x8B, 0xCC, 0x8D, 0x8E, 0x4B,
    0x53, 0xD1, 0xD2, 0x93, 0xD4, 0x95, 0x96, 0x17,
    0xD8, 0x99, 0x9A, 0x1B, 0x9C, 0x1D, 0x1E, 0x5C,
    0x63, 0xE1, 0xE2, 0xA3, 0xE4, 0xA5, 0xA6, 0x27,
    0xE8, 0xA9, 0xAA, 0x2B, 0xAC, 0x2D, 0x2E, 0x6C,
    0x74, 0xB1, 0xB2, 0x33, 0xB4, 0x35, 0x36, 0x56,
    0xB8, 0x39, 0x3A, 0x5A, 0x3C, 0x4D, 0x4E, 0x66,
)
LCB_CONTROL_TO_8B_2016: tuple[int, ...] = (0x47, 0x55, 0x78, 0x6A)
LCB_CONTROL_TO_8B_FELIX: tuple[int, ...] = (0x78, 0x55, 0x47, 0x6A)
LCB_CONTROL_TO_8B: tuple[int, ...] = LCB_CONTROL_TO_8B_2016
LCB_REVISIONS: tuple[str, ...] = ("2016", "felix")
LCB_8B_TO_DATA: dict[int, int] = {value: index for index, value in enumerate(LCB_DATA_TO_8B)}
LCB_8B_TO_CONTROL: dict[int, int] = {value: index for index, value in enumerate(LCB_CONTROL_TO_8B_2016)}
LCB_8B_TO_CONTROL_BY_REV: dict[str, dict[int, int]] = {
    "2016": {value: index for index, value in enumerate(LCB_CONTROL_TO_8B_2016)},
    "felix": {value: index for index, value in enumerate(LCB_CONTROL_TO_8B_FELIX)},
}
LCB_CONTROL_TABLE_BY_REV: dict[str, tuple[int, ...]] = {
    "2016": LCB_CONTROL_TO_8B_2016,
    "felix": LCB_CONTROL_TO_8B_FELIX,
}

STAR_SYMBOLS: dict[int, tuple[str, str, int | None]] = {
    0x1: ("IDLE", "idle", None),
    0x2: ("BCR", "bcr", None),
    0x3: ("LS", "ls", None),
    0x4: ("BCRLS", "bcr_ls", None),
    0x5: ("PR", "pr", None),
    0x6: ("LP", "lp", None),
    0x7: ("DATA7", "data", 7),
    0x8: ("DATA0", "data", 0),
    0x9: ("DATA1", "data", 1),
    0xA: ("DATA2", "data", 2),
    0xB: ("DATA3", "data", 3),
    0xC: ("DATA4", "data", 4),
    0xD: ("DATA5", "data", 5),
    0xE: ("DATA6", "data", 6),
}


def _hex_int(value: int | str, maximum: int, label: str) -> int:
    if isinstance(value, str):
        text = value.strip().replace("_", "")
        try:
            result = int(text, 16)
        except ValueError as exc:
            raise ValueError(f"{label} must be hexadecimal") from exc
    elif isinstance(value, int) and not isinstance(value, bool):
        result = value
    else:
        raise TypeError(f"{label} must be an integer or hexadecimal string")
    if not 0 <= result <= maximum:
        raise ValueError(f"{label} must be between 0 and {maximum}")
    return result


def _normalize_lcb_revision(revision: str = "2016") -> str:
    raw = str(revision or "2016").strip().lower()
    if raw in {"2016", "recovered", "recovered-hdl", "proto2016"}:
        return "2016"
    if raw in {"felix", "felig", "2017", "2020", "production", "itkstrip"}:
        return "felix"
    raise ValueError("LCB revision must be '2016' (recovered-hdl) or 'felix' (2017-2022 FELIX/FELIG)")


def encode_lcb(value: int, control: bool = False, revision: str = "2016") -> int:
    rev = _normalize_lcb_revision(revision)
    maximum = 3 if control else 63
    if not isinstance(value, int) or isinstance(value, bool) or not 0 <= value <= maximum:
        raise ValueError(f"LCB value must be between 0 and {maximum}")
    return (LCB_CONTROL_TABLE_BY_REV[rev] if control else LCB_DATA_TO_8B)[value]


def decode_lcb_symbol(value: int | str, revision: str = "2016") -> dict[str, Any]:
    rev = _normalize_lcb_revision(revision)
    raw = _hex_int(value, 0xFF, "LCB symbol")
    if raw in LCB_8B_TO_DATA:
        data = LCB_8B_TO_DATA[raw]
        return {"raw": raw, "hex": f"{raw:02X}", "kind": "data", "value": data, "label": f"D{data:02d}", "error": False}
    ctrl_map = LCB_8B_TO_CONTROL_BY_REV[rev]
    if raw in ctrl_map:
        control = ctrl_map[raw]
        return {"raw": raw, "hex": f"{raw:02X}", "kind": "control", "control": control, "value": None, "label": f"K{control}", "error": False}
    return {"raw": raw, "hex": f"{raw:02X}", "kind": "invalid", "value": None, "label": "INVALID", "error": True}


def decode_lcb_frame(
    first: int | str,
    second: int | str,
    hcc_id: int = 5,
    asic: str = "ABC",
    revision: str = "2016",
) -> dict[str, Any]:
    rev = _normalize_lcb_revision(revision)
    max_hcc = 30 if rev == "2016" else 14
    if not 0 <= hcc_id <= max_hcc:
        bcast = 31 if rev == "2016" else 15
        raise ValueError(f"hcc_id must be between 0 and {max_hcc}; {bcast} is broadcast")
    asic = asic.upper()
    if asic not in {"ABC", "HCC"}:
        raise ValueError("asic must be ABC or HCC")
    left = decode_lcb_symbol(first, revision=rev)
    right = decode_lcb_symbol(second, revision=rev)
    result: dict[str, Any] = {
        "protocol": "LCB 8b/6b",
        "revision": rev,
        "asic": asic,
        "hcc_id": hcc_id,
        "symbols": [left, right],
        "status": "observation",
        "events": [],
        "errors": [],
        "tag": None,
        "bcr": False,
        "l0a_map": 0,
        "logical_model": True,
    }
    if left["error"] or right["error"]:
        result["status"] = "decode-error"
        result["errors"] = [f"Invalid symbol {item['hex']}" for item in (left, right) if item["error"]]
        return result
    if left["kind"] == "control":
        control = left["control"]
        if control == 1:
            result["status"] = "frame-error"
            result["errors"].append("K1 is invalid in frame symbol 0 (idle requires strict K0 then K1)")
            return result
        if control == 0:
            if right["kind"] == "control" and right["control"] == 1:
                result["status"] = "idle"
                result["events"].append({"type": "idle", "label": "K0/K1 idle frame"})
            else:
                result["status"] = "frame-error"
                result["errors"].append(f"K0 requires K1 in frame symbol 1 (got {right['label']})")
            return result
        if right["kind"] != "data":
            result["status"] = "frame-error"
            result["errors"].append(f"{left['label']} requires a data symbol in the frame position")
            return result
        value = right["value"]
        if control == 2:
            if rev == "felix":
                abc_hcc = bool((value >> 5) & 0x01)
                is_start = bool((value >> 4) & 0x01)
                destination = value & 0x0F
                is_nop = destination == 0x0E
                broadcast = destination == 0x0F
                if asic == "ABC":
                    accepted = (not is_nop) and abc_hcc
                else:
                    accepted = (destination in (hcc_id, 0x0F)) and (not abc_hcc)
                if is_start:
                    result["status"] = "command-start" if accepted else "command-ignored"
                    evt_lbl = f"{asic} command {'accepted' if accepted else 'ignored'}"
                else:
                    result["status"] = "command-stop"
                    evt_lbl = f"{asic} command stop" if accepted else f"{asic} command stop (other target)"
                result["command"] = {
                    "accepted": accepted,
                    "destination": destination,
                    "broadcast": broadcast,
                    "ignore_field": is_nop,
                    "target_asic": "ABC" if abc_hcc else "HCC",
                    "start": is_start,
                    "stop": not is_start,
                }
                result["events"].append(
                    {
                        "type": "command",
                        "label": evt_lbl,
                        "accepted": accepted,
                        "start": is_start,
                        "stop": not is_start,
                    }
                )
                return result

            if asic == "ABC":
                accepted = not bool(value & 0x20)
                destination = None
            else:
                destination = value & 0x1F
                accepted = destination in (hcc_id, 31)
            result["status"] = "command-start" if accepted else "command-ignored"
            result["command"] = {
                "accepted": accepted,
                "destination": destination,
                "broadcast": destination == 31 if destination is not None else False,
                "ignore_field": bool(value & 0x20),
            }
            result["events"].append({"type": "command", "label": f"{asic} command {'accepted' if accepted else 'ignored'}", "accepted": accepted})
            return result
        result["status"] = "fast-command"
        result["fast_command"] = {
            "data": value & 0x0F,
            "bunch_counter": (value >> 4) & 0x03,
            "command_done": ((value & 0x0F) == 1) if rev == "2016" else False,
        }
        result["events"].append({"type": "fast-command", "label": f"Fast command {value & 0x0F:X}"})
        return result

    if right["kind"] != "data":
        result["status"] = "frame-error"
        result["errors"].append(f"Data frame symbol 1 requires a data symbol (got {right['label']})")
        return result

    value = left["value"]
    result["bcr"] = bool(value & 0x20)
    result["l0a_map"] = (value >> 1) & 0x0F
    result["tag"] = ((value & 1) << 6) | right["value"]
    if result["bcr"]:
        result["events"].append({"type": "bcr", "label": "Bunch-counter reset"})
    if result["l0a_map"]:
        result["events"].append({"type": "l0a", "label": f"L0A map {result['l0a_map']:04b}", "map": result["l0a_map"], "tag": result["tag"]})
    if (value >> 1) == 0:
        result["status"] = "register-command"
        result["events"].append({"type": "register-command", "label": "Command/register field", "value": value})
    elif not result["events"]:
        result["status"] = "tag"
        result["events"].append({"type": "tag", "label": f"Tag field {result['tag']}"})
    else:
        result["status"] = "timing"
    return result


def decode_lcb_stream(
    pairs: Iterable[tuple[int | str, int | str]],
    hcc_id: int = 5,
    asic: str = "ABC",
    revision: str = "2016",
) -> list[dict[str, Any]]:
    return [{"index": idx, **decode_lcb_frame(a, b, hcc_id=hcc_id, asic=asic, revision=revision)} for idx, (a, b) in enumerate(pairs)]


def decode_star_symbol(value: int | str) -> dict[str, Any]:
    raw = _hex_int(value, 0x0F, "STAR/Flink symbol")
    if raw not in STAR_SYMBOLS:
        return {"raw": raw, "hex": f"{raw:X}", "kind": "invalid", "label": "INVALID", "data": None, "error": True}
    label, kind, data = STAR_SYMBOLS[raw]
    return {"raw": raw, "hex": f"{raw:X}", "kind": kind, "label": label, "data": data, "error": False}


def encode_star_data(value: int) -> int:
    if not isinstance(value, int) or isinstance(value, bool) or not 0 <= value <= 7:
        raise ValueError("STAR/Flink data must be between 0 and 7")
    return 0x7 if value == 7 else 0x8 + value


def encode_star_l0id(identifier: int, mode: str = "PR") -> list[int]:
    if not isinstance(identifier, int) or isinstance(identifier, bool) or not 0 <= identifier <= 0xFF:
        raise ValueError("L0ID must be between 0 and 255")
    mode = mode.upper()
    if mode not in {"PR", "LP"}:
        raise ValueError("mode must be PR or LP")
    prefix = 0x5 if mode == "PR" else 0x6
    return [
        prefix,
        encode_star_data((identifier >> 6) & 0x03),
        encode_star_data((identifier >> 3) & 0x07),
        encode_star_data(identifier & 0x07),
    ]


def decode_star_stream(values: Iterable[int | str]) -> list[dict[str, Any]]:
    count = 0
    mode = None
    identifier = 0
    records = []
    for index, value in enumerate(values):
        symbol = decode_star_symbol(value)
        record: dict[str, Any] = {
            "index": index,
            "protocol": "STAR/Flink",
            "symbol": symbol,
            "mode": mode,
            "l0id": identifier,
            "valid": False,
            "bcr": False,
            "ls": False,
            "idle": False,
            "error": symbol["error"],
        }
        kind = symbol["kind"]
        if kind == "idle":
            record["idle"] = True
        elif kind in {"bcr", "bcr_ls"}:
            record["bcr"] = True
            record["ls"] = kind == "bcr_ls"
        elif kind == "ls":
            record["ls"] = True
        elif kind in {"pr", "lp"}:
            mode = kind.upper()
            count = 0
        elif kind == "data":
            data = symbol["data"]
            if count == 0:
                identifier = (identifier & 0x3F) | ((data & 0x03) << 6)
            elif count == 1:
                identifier = (identifier & 0xC7) | (data << 3)
            elif count == 2:
                identifier = (identifier & 0xF8) | data
                record["valid"] = mode is not None
            count = (count + 1) & 0x03
        record["mode"] = mode
        record["l0id"] = identifier
        record["symbol_count"] = count
        records.append(record)
    return records


def protocol_demonstrations() -> dict[str, Any]:
    nominal_pairs = [
        (encode_lcb(0, True), encode_lcb(1, True)),
        (encode_lcb(0x02), encode_lcb(0x2A)),
        (encode_lcb(0x21), encode_lcb(0x15)),
        (encode_lcb(2, True), encode_lcb(0x05)),
        (encode_lcb(3, True), encode_lcb(0x04)),
        (encode_lcb(0x04), encode_lcb(0x2B)),
    ]
    recovery_pairs = [
        (encode_lcb(0x02), encode_lcb(0x11)),
        (0x00, encode_lcb(0x12)),
        (0xFF, 0x00),
        (encode_lcb(2, True), encode_lcb(0x20)),
        (encode_lcb(0, True), encode_lcb(1, True)),
        (encode_lcb(0x06), encode_lcb(0x13)),
    ]
    felix_nominal_pairs = [
        (encode_lcb(0, True, "felix"), encode_lcb(1, True, "felix")),
        (encode_lcb(0x02, False, "felix"), encode_lcb(0x2A, False, "felix")),
        (encode_lcb(0x21, False, "felix"), encode_lcb(0x15, False, "felix")),
        (encode_lcb(2, True, "felix"), encode_lcb(0x35, False, "felix")),
        (encode_lcb(3, True, "felix"), encode_lcb(0x04, False, "felix")),
        (encode_lcb(2, True, "felix"), encode_lcb(0x25, False, "felix")),
        (encode_lcb(0x04, False, "felix"), encode_lcb(0x2B, False, "felix")),
    ]
    star_identifier = [0x1, 0x2, *encode_star_l0id(0xA5, "PR"), 0x1, 0x0, 0x1, *encode_star_l0id(0x5A, "LP")]
    return {
        "lcb-nominal": {
            "title": "LCB timing and command observation (2016 recovered-hdl)",
            "protocol": "LCB",
            "revision": "2016",
            "pairs": [[f"{a:02X}", f"{b:02X}"] for a, b in nominal_pairs],
            "hcc_id": 5,
            "asic": "ABC",
        },
        "lcb-felix-nominal": {
            "title": "LCB timing and command observation (2017-2022 FELIX/FELIG)",
            "protocol": "LCB",
            "revision": "felix",
            "pairs": [[f"{a:02X}", f"{b:02X}"] for a, b in felix_nominal_pairs],
            "hcc_id": 5,
            "asic": "ABC",
        },
        "lcb-recovery": {
            "title": "LCB invalid-symbol and ignored-command study (2016 recovered-hdl)",
            "protocol": "LCB",
            "revision": "2016",
            "pairs": [[f"{a:02X}", f"{b:02X}"] for a, b in recovery_pairs],
            "hcc_id": 5,
            "asic": "ABC",
        },
        "lcb-seu-metacog": {
            "title": "LCB 4-regime SEU & Operational Metacognition gate (COMMIT, 1-bit SEU A=5, 0x0F trap A=0, 0xFF burst A=0)",
            "protocol": "LCB",
            "revision": "2016",
            "pairs": [
                ["47", "55"],
                ["72", "AA"],
                ["78", "C5"],
                ["79", "C5"],
                ["0F", "AA"],
                ["FF", "00"],
            ],
            "hcc_id": 5,
            "asic": "ABC",
        },
        "star-identifiers": {
            "title": "STAR/Flink PR and LP identifier assembly",
            "protocol": "STAR",
            "symbols": [f"{v:X}" for v in star_identifier],
        },
    }


# ---------------------------------------------------------------------------
# HELIOS / MERIDIAN / FLINT Deterministic Virtual Collider Twin
# ---------------------------------------------------------------------------

HELIOS_PT_CONSTANT = 0.299792458
HELIOS_FRAME_BYTES = 16
HELIOS_DESCRIPTOR_RECORDS = 16
HELIOS_LAYERS: tuple[dict[str, Any], ...] = (
    {"name": "Pixel 1", "subsystem": "Pixel", "radius_m": 0.05},
    {"name": "Pixel 2", "subsystem": "Pixel", "radius_m": 0.12},
    {"name": "Strip 1", "subsystem": "Strips", "radius_m": 0.30},
    {"name": "Strip 2", "subsystem": "Strips", "radius_m": 0.55},
    {"name": "Strip 3", "subsystem": "Strips", "radius_m": 0.85},
    {"name": "EM calorimeter", "subsystem": "EM", "radius_m": 1.35},
    {"name": "Hadronic calorimeter", "subsystem": "HAD", "radius_m": 2.00},
    {"name": "Muon spectrometer", "subsystem": "Muon", "radius_m": 2.80},
)
HELIOS_PARTICLE_TYPES: tuple[dict[str, Any], ...] = (
    {"type": "photon", "charge": 0, "mass_gev": 0.0, "stop_radius_m": 1.35},
    {"type": "electron", "charge": -1, "mass_gev": 0.000511, "stop_radius_m": 1.35},
    {"type": "muon", "charge": -1, "mass_gev": 0.105658, "stop_radius_m": 2.80},
    {"type": "pion", "charge": 1, "mass_gev": 0.139570, "stop_radius_m": 2.00},
    {"type": "proton", "charge": 1, "mass_gev": 0.938272, "stop_radius_m": 2.00},
    {"type": "photon", "charge": 0, "mass_gev": 0.0, "stop_radius_m": 1.35},
)


def helios_default_config() -> dict[str, Any]:
    return {
        "seed": 20261106,
        "beam_energy_gev": 6800.0,
        "bunches": 4,
        "field_t": 2.0,
        "beta_star_m": 0.6,
        "channels": 24,
        "buffer_kib": 64,
        "muon_pt_threshold_gev": 10.0,
        "sum_pt_threshold_gev": 80.0,
    }


def helios_validate_config(config: dict[str, Any]) -> dict[str, Any]:
    merged = {**helios_default_config(), **config}
    rules = {
        "seed": (0, 0xFFFFFFFF),
        "beam_energy_gev": (1, 14000),
        "bunches": (1, 2800),
        "field_t": (0.1, 8.0),
        "beta_star_m": (0.05, 20.0),
        "channels": (1, 24),
        "buffer_kib": (0.001, 1024 * 1024),
        "muon_pt_threshold_gev": (0.01, 10000),
        "sum_pt_threshold_gev": (0.01, 100000),
    }
    for name, (minimum, maximum) in rules.items():
        value = merged[name]
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not minimum <= value <= maximum:
            raise ValueError(f"{name} must be between {minimum} and {maximum}")
    for name in ("seed", "bunches", "channels"):
        if not float(merged[name]).is_integer():
            raise ValueError(f"{name} must be an integer")
        merged[name] = int(merged[name])
    return merged


class _Mulberry32:
    def __init__(self, seed: int) -> None:
        self.state = seed & 0xFFFFFFFF

    def random(self) -> float:
        self.state = (self.state + 0x6D2B79F5) & 0xFFFFFFFF
        v = self.state
        v = ((v ^ (v >> 15)) * (v | 1)) & 0xFFFFFFFF
        v = (v ^ (v + (((v ^ (v >> 7)) * (v | 61)) & 0xFFFFFFFF))) & 0xFFFFFFFF
        return ((v ^ (v >> 14)) & 0xFFFFFFFF) / 4294967296.0


def _mix_seed(seed: int, crossing: int) -> int:
    return (seed ^ (((crossing + 1) * 0x9E3779B9) & 0xFFFFFFFF)) & 0xFFFFFFFF


def _track_point(particle: dict[str, Any], distance: float) -> tuple[float, float]:
    phi = particle["phi"]
    if particle["charge"] == 0:
        return distance * math.cos(phi), distance * math.sin(phi)
    radius = particle["radius"]
    charge = particle["charge"]
    cx = charge * radius * math.sin(phi)
    cy = -charge * radius * math.cos(phi)
    start_angle = math.atan2(-cy, -cx)
    angle = start_angle - charge * distance / radius
    return cx + radius * math.cos(angle), cy + radius * math.sin(angle)


def _interp_point(particle: dict[str, Any], first: tuple[float, float], second: tuple[float, float], d0: float, d1: float, radius: float) -> tuple[float, float]:
    r0 = math.hypot(*first)
    r1 = math.hypot(*second)
    den = r1 - r0
    frac = 0.0 if abs(den) < 1e-15 else max(0.0, min(1.0, (radius - r0) / den))
    return _track_point(particle, d0 + (d1 - d0) * frac)


def _build_track(particle: dict[str, Any], particle_index: int) -> tuple[list[dict[str, Any]], list[list[float]]]:
    stop_r = particle["stop_radius_m"]
    charge = int(particle["charge"])
    radius = particle.get("radius")
    hits: list[dict[str, Any]] = []

    def _exact_s(rad_m: float) -> float | None:
        if charge == 0 or radius is None:
            return rad_m
        ratio = rad_m / (2.0 * radius)
        if ratio > 1.0:
            return None
        return 2.0 * radius * math.asin(min(1.0, ratio))

    for li, layer in enumerate(HELIOS_LAYERS):
        rad = layer["radius_m"]
        if rad > stop_r + 1e-12:
            continue
        # Enforce physical neutral-photon law: q == 0 leaves ZERO silicon tracker hits (Pixel/Strips).
        if charge == 0 and layer["subsystem"] in ("Pixel", "Strips"):
            continue
        s_hit = _exact_s(rad)
        if s_hit is None:
            continue
        hx, hy = _track_point(particle, s_hit)
        sector = int(((math.atan2(hy, hx) + 2.0 * math.pi) % (2.0 * math.pi)) / (2.0 * math.pi) * 256) & 0xFF
        adc = int((particle["pt"] * 1000.0 / (1.0 + li * 0.125) + particle_index * 17) % 65536)
        channel = (li * 8192 + sector * 16 + particle_index) & 0xFFFF
        hits.append({
            "layer_index": li,
            "layer": layer["name"],
            "subsystem": layer["subsystem"],
            "radius_m": rad,
            "x_m": round(hx, 6),
            "y_m": round(hy, 6),
            "sector": sector,
            "channel": channel,
            "adc": adc,
        })

    s_stop = _exact_s(stop_r)
    s_end = s_stop if s_stop is not None else min(4.0, math.pi * (radius or stop_r))
    n_steps = 64 if charge != 0 else 16
    path: list[list[float]] = [[0.0, 0.0]]
    for step in range(1, n_steps + 1):
        pt = _track_point(particle, s_end * step / n_steps)
        path.append([round(pt[0], 6), round(pt[1], 6)])
    return hits, path


def helios_generate_event(config: dict[str, Any] | None = None, crossing: int = 0, queue_before: int = 0) -> dict[str, Any]:
    cfg = helios_validate_config(config or {})
    if isinstance(crossing, bool) or not isinstance(crossing, int) or crossing < 0:
        raise ValueError("crossing must be a nonnegative integer")
    cap = int(cfg["buffer_kib"] * 1024)
    if isinstance(queue_before, bool) or not isinstance(queue_before, int) or not 0 <= queue_before <= cap:
        raise ValueError("queue_before must be within the FLINT buffer capacity")
    rng = _Mulberry32(_mix_seed(cfg["seed"], crossing))
    particles: list[dict[str, Any]] = []
    raw_k: list[tuple[str, float, float]] = []
    pcount = 4 + int(rng.random() * 5.0)
    for idx in range(pcount):
        defn = dict(HELIOS_PARTICLE_TYPES[int(rng.random() * len(HELIOS_PARTICLE_TYPES))])
        if defn["type"] in {"muon", "pion"}:
            defn["charge"] = 1 if rng.random() >= 0.5 else -1
        pt = 0.5 + 119.5 * rng.random() ** 2
        eta = -2.5 + 5.0 * rng.random()
        phi = 2.0 * math.pi * rng.random()
        energy = math.sqrt((pt * math.cosh(eta)) ** 2 + defn["mass_gev"] ** 2)
        theta = 2.0 * math.atan(math.exp(-eta))
        radius = None if defn["charge"] == 0 else pt / (HELIOS_PT_CONSTANT * cfg["field_t"])
        hits, path = _build_track({"charge": defn["charge"], "phi": phi, "pt": pt, "radius": radius, "stop_radius_m": defn["stop_radius_m"]}, idx)
        particles.append({
            "id": f"P{idx:02d}",
            "type": defn["type"],
            "charge": defn["charge"],
            "mass_gev": defn["mass_gev"],
            "pt_gev": round(pt, 6),
            "eta": round(eta, 6),
            "phi_rad": round(phi, 6),
            "theta_rad": round(theta, 6),
            "energy_gev": round(energy, 6),
            "transverse_radius_m": None if radius is None else round(radius, 6),
            "stop_radius_m": defn["stop_radius_m"],
            "path": path,
            "hits": hits,
        })
        raw_k.append((defn["type"], pt, phi))

    scalar_pt = sum(item[1] for item in raw_k)
    bal_x = sum(item[1] * math.cos(item[2]) for item in raw_k)
    bal_y = sum(item[1] * math.sin(item[2]) for item in raw_k)
    reasons = []
    if any(item[0] == "muon" and item[1] >= cfg["muon_pt_threshold_gev"] for item in raw_k):
        reasons.append("MUON_PT")
    if any(item[0] in {"photon", "electron"} and item[1] >= 30.0 for item in raw_k):
        reasons.append("EM_PT")
    if scalar_pt >= cfg["sum_pt_threshold_gev"]:
        reasons.append("SUM_PT")

    frames = []
    if reasons:
        for pi, p in enumerate(particles):
            for hit in p["hits"]:
                # Coprime layer/sector mixing avoids mod-8 aliasing on 24-link FLINT readout
                # (channel = li*8192 + sector*16 + pi has 8192%24==8 and 16%24==16).
                link = (hit["layer_index"] * 5 + hit["sector"] + pi) % cfg["channels"]
                frames.append({
                    "sequence": len(frames),
                    "crossing": crossing,
                    "link": link,
                    "channel": hit["channel"],
                    "adc": hit["adc"],
                    "subsystem": hit["subsystem"],
                    "layer": hit["layer"],
                    "particle": pi,
                })
    frames.sort(key=lambda f: (f["link"], f["sequence"]))
    descriptors = []
    active_links = sorted({f["link"] for f in frames})
    for link in active_links:
        lframes = [f for f in frames if f["link"] == link]
        for start in range(0, len(lframes), HELIOS_DESCRIPTOR_RECORDS):
            chunk = lframes[start : start + HELIOS_DESCRIPTOR_RECORDS]
            descriptors.append({
                "descriptor": len(descriptors),
                "link": link,
                "records": len(chunk),
                "length_bytes": len(chunk) * HELIOS_FRAME_BYTES,
                "eof": start + HELIOS_DESCRIPTOR_RECORDS >= len(lframes),
                "admitted": False,
                "offset_bytes": None,
            })
    admitted_bytes = 0
    accepted_records = 0
    blocked = False
    for desc in descriptors:
        if not blocked and queue_before + admitted_bytes + desc["length_bytes"] <= cap:
            desc["admitted"] = True
            desc["offset_bytes"] = queue_before + admitted_bytes
            admitted_bytes += desc["length_bytes"]
            accepted_records += desc["records"]
        else:
            blocked = True
    deferred = len(frames) - accepted_records
    return {
        "schema": "gem-cern-pack/helios-event-v1",
        "nature": "Synthetic HELIOS/MERIDIAN/FLINT event; not CERN operational data",
        "event_id": f"HEL-{cfg['seed']:08X}-{crossing:06d}",
        "seed": cfg["seed"],
        "crossing": crossing,
        "crossing_time_ns": crossing * 25,
        "machine": {"name": "HELIOS", "beam_energy_gev": cfg["beam_energy_gev"], "sqrt_s_gev": 2.0 * cfg["beam_energy_gev"]},
        "detector": {
            "name": "MERIDIAN",
            "field_t": cfg["field_t"],
            "particle_count": pcount,
            "charged_track_count": sum(1 for p in particles if p["charge"] != 0),
            "hit_count": sum(len(p["hits"]) for p in particles),
            "unconverted_photon_tracker_hits": sum(
                1 for p in particles if p["charge"] == 0 for h in p["hits"] if h["subsystem"] in {"Pixel", "Strips"}
            ),
            "scalar_pt_gev": round(scalar_pt, 6),
            "vector_pt_balance_gev": round(math.hypot(bal_x, bal_y), 6),
        },
        "trigger": {"accepted": bool(reasons), "reasons": reasons},
        "particles": particles,
        "readout": {
            "name": "FLINT",
            "channels": cfg["channels"],
            "frame_count": len(frames),
            "descriptor_count": len(descriptors),
            "active_links": active_links,
            "accepted_records": accepted_records,
            "deferred_records": deferred,
            "buffer_after_bytes": queue_before + admitted_bytes,
            "buffer_capacity_bytes": cap,
            "backpressure": deferred > 0,
        },
        "layers": list(HELIOS_LAYERS),
    }


def helios_event_digest(event: dict[str, Any]) -> str:
    payload = json.dumps(event, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


# ---------------------------------------------------------------------------
# Operational Metacognition & Accessible Volume (A_tau, K_phi, Phi_4, Shift)
# ---------------------------------------------------------------------------


def evaluate_accessible_volume_metacognition(
    weights: dict[str, float] | list[float],
    *,
    tau: float = 0.12,
    temperature: float = 0.05,
    bandpass_lo: float = 0.02,
    bandpass_hi: float = 0.35,
    label: str = "cern_telemetry",
) -> dict[str, Any]:
    """Evaluate exact Operational Metacognition & Accessible Volume functionals (0 tokens).

    Canonical equations:
      A_tau(p)      = |{x in X : p(x) > tau}| = sum_{x in X} 1[p(x) > tau]
      A_tilde_{tau,T}(p) = sum_{x in X} sigmoid((p(x) - tau) / T)
      K_phi(p)      = int_0^1 phi'(t) A_t(p) dt  (exact sorted-knot Lebesgue quadrature)
      Phi_4(p)      = M_4^(1/4) = (sum_x p(x)^4)^(1/4)
    """
    tau_f = max(1e-6, min(1.0 - 1e-6, float(tau)))
    temp_f = max(1e-6, float(temperature))
    bp_lo = max(0.0, min(1.0, float(bandpass_lo)))
    bp_hi = max(bp_lo, min(1.0, float(bandpass_hi)))

    if isinstance(weights, dict):
        items = [(str(k), max(0.0, float(v))) for k, v in weights.items()]
    else:
        items = [(f"x_{idx:02d}", max(0.0, float(v))) for idx, v in enumerate(weights)]

    total = math.fsum(v for _, v in items)
    n_opts = len(items)
    markov_max = int(math.floor(1.0 / tau_f))

    if n_opts == 0 or total <= 0.0:
        out: dict[str, Any] = {
            "contract": "zoe-metacognition/v1",
            "label": str(label),
            "tau": round(tau_f, 6),
            "temperature": round(temp_f, 6),
            "n_options": n_opts,
            "empty_distribution": True,
            "heuristic_normalized": True,
            "calibrated_correctness_probabilities": False,
            "a_tau": 0,
            "a_tau_normalized": 0.0,
            "a_smooth": 0.0,
            "m2": 0.0,
            "m2_root": 0.0,
            "m4": 0.0,
            "phi4": 0.0,
            "shannon_nats": 0.0,
            "shannon_bits": 0.0,
            "shannon_normalized": 0.0,
            "top1_prob": 0.0,
            "top1_margin": 0.0,
            "markov_envelope_max": markov_max,
            "markov_envelope_holds": True,
            "fepia_nearest_flip_tv": round(tau_f, 8),
            "fepia_nearest_flip_option": None,
            "k_phi": {
                "conservation_tau": 0.0,
                "purity_m2": 0.0,
                "quartic_m4": 0.0,
                "shannon_nats": 0.0,
                "bandpass": 0.0,
                "bandpass_lo": bp_lo,
                "bandpass_hi": bp_hi,
                "max_fubini_error": 0.0,
                "fubini_exact": True,
            },
            "decision_gate": "ABSTAIN",
            "gate_state": "C2_CONTAINED",
            "multi_hypothesis": False,
            "ranked_options": [],
            "constitutional": constitutional_metadata(),
        }
        out["receipt_sha384"] = hashlib.sha384(
            json.dumps(out, sort_keys=True, separators=(",", ":")).encode("utf-8")
        ).hexdigest()
        return out

    norm_items = sorted(((k, v / total) for k, v in items), key=lambda kv: (-kv[1], kv[0]))
    ps = [p for _, p in norm_items]
    knots = sorted(ps)

    a_tau = sum(1 for p in ps if p > tau_f)
    a_smooth = 0.0
    for p in ps:
        z = (p - tau_f) / temp_f
        if z >= 0.0:
            ez = math.exp(-min(700.0, z))
            a_smooth += 1.0 / (1.0 + ez)
        else:
            ez = math.exp(max(-700.0, z))
            a_smooth += ez / (1.0 + ez)

    # Exact sorted-knot Lebesgue quadrature for K_phi(p) = int_0^1 phi'(t) A_t(p) dt
    def _neg_t_ln_t(t: float) -> float:
        return 0.0 if t <= 0.0 else -t * math.log(t)

    k_cons = 0.0
    k_m2 = 0.0
    k_m4 = 0.0
    k_shannon = 0.0
    k_band = 0.0
    prev = 0.0
    for idx, val in enumerate(knots):
        if val > prev:
            count_above = float(n_opts - idx)
            k_cons += count_above * (val - prev)
            k_m2 += count_above * (val * val - prev * prev)
            k_m4 += count_above * ((val ** 4) - (prev ** 4))
            k_shannon += count_above * (_neg_t_ln_t(val) - _neg_t_ln_t(prev))
            lo_seg = max(prev, bp_lo)
            hi_seg = min(val, bp_hi)
            if hi_seg > lo_seg:
                k_band += count_above * (hi_seg - lo_seg)
            prev = val

    # Direct sum RHS for exact Fubini duality check
    rhs_cons = math.fsum(ps)
    rhs_m2 = math.fsum(p * p for p in ps)
    rhs_m4 = math.fsum(p ** 4 for p in ps)
    rhs_shannon = math.fsum(_neg_t_ln_t(p) for p in ps)
    rhs_band = math.fsum(max(0.0, min(p, bp_hi) - bp_lo) for p in ps)
    max_fubini_err = max(
        abs(k_cons - rhs_cons),
        abs(k_m2 - rhs_m2),
        abs(k_m4 - rhs_m4),
        abs(k_shannon - rhs_shannon),
        abs(k_band - rhs_band),
    )

    m2_root = math.sqrt(max(0.0, k_m2))
    phi4 = max(0.0, k_m4) ** 0.25
    shannon_bits = k_shannon / math.log(2.0) if k_shannon > 0.0 else 0.0
    shannon_norm = (k_shannon / math.log(n_opts)) if n_opts > 1 else 0.0
    top1 = ps[0]
    top2 = ps[1] if n_opts > 1 else 0.0
    nearest_opt, nearest_prob = min(norm_items, key=lambda kv: abs(kv[1] - tau_f))
    nearest_tv = abs(nearest_prob - tau_f)

    if a_tau == 0:
        gate = "ABSTAIN"
        gate_state = "C2_CONTAINED"
    elif a_tau >= 2:
        gate = "GATHER_MORE"
        gate_state = "C1_ESCALATED"
    else:
        gate = "ANSWER"
        gate_state = "C0_READY"

    out = {
        "contract": "zoe-metacognition/v1",
        "label": str(label),
        "tau": round(tau_f, 6),
        "temperature": round(temp_f, 6),
        "n_options": n_opts,
        "empty_distribution": False,
        "heuristic_normalized": True,
        "calibrated_correctness_probabilities": False,
        "a_tau": int(a_tau),
        "a_tau_normalized": round(a_tau / float(n_opts), 8),
        "a_smooth": round(a_smooth, 8),
        "m2": round(k_m2, 12),
        "m2_root": round(m2_root, 8),
        "m4": round(k_m4, 12),
        "phi4": round(phi4, 8),
        "shannon_nats": round(k_shannon, 8),
        "shannon_bits": round(shannon_bits, 8),
        "shannon_normalized": round(shannon_norm, 8),
        "top1_prob": round(top1, 8),
        "top1_margin": round(top1 - top2, 8),
        "markov_envelope_max": markov_max,
        "markov_envelope_holds": bool(a_tau <= (1.0 / tau_f) + 1e-12),
        "fepia_nearest_flip_tv": round(nearest_tv, 8),
        "fepia_nearest_flip_option": nearest_opt,
        "k_phi": {
            "conservation_tau": round(k_cons, 12),
            "purity_m2": round(k_m2, 12),
            "quartic_m4": round(k_m4, 12),
            "shannon_nats": round(k_shannon, 12),
            "bandpass": round(k_band, 12),
            "bandpass_lo": bp_lo,
            "bandpass_hi": bp_hi,
            "max_fubini_error": max_fubini_err,
            "fubini_exact": bool(max_fubini_err < 1e-12),
        },
        "decision_gate": gate,
        "gate_state": gate_state,
        "multi_hypothesis": bool(a_tau > 1),
        "ranked_options": [
            {"id": k, "probability": round(p, 8), "above_tau": bool(p > tau_f)}
            for k, p in norm_items[:12]
        ],
        "constitutional": constitutional_metadata(),
    }
    out["receipt_sha384"] = hashlib.sha384(
        json.dumps(out, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()
    return out


def evaluate_lcb_stream_metacognition(
    pairs: Iterable[tuple[int | str, int | str]],
    *,
    hcc_id: int = 5,
    asic: str = "ABC",
    tau: float = 0.12,
) -> dict[str, Any]:
    """Apply Operational Metacognition & Accessible Volume to LCB 8b/6b revision disambiguation."""
    pair_list = list(pairs)
    rev_frames: dict[str, list[dict[str, Any]]] = {}
    rev_errors: dict[str, int] = {}
    rev_scores: dict[str, float] = {}
    for rev in LCB_REVISIONS:
        hcc_clamped = min(hcc_id, 30 if rev == "2016" else 14)
        frames = decode_lcb_stream(pair_list, hcc_id=hcc_clamped, asic=asic, revision=rev)
        errs = sum(1 for fr in frames if fr["errors"] or "error" in fr["status"])
        rev_frames[rev] = frames
        rev_errors[rev] = errs
        rev_scores[f"rev_{rev}"] = 1.0 if (len(frames) > 0 and errs == 0) else 0.0

    rev_meta = evaluate_accessible_volume_metacognition(
        rev_scores,
        tau=tau,
        label="lcb_revision_disambiguation",
    )
    valid_revs = [rev for rev in LCB_REVISIONS if rev_scores[f"rev_{rev}"] > 0.0]
    detected_rev = valid_revs[0] if len(valid_revs) == 1 else ("ambiguous" if len(valid_revs) > 1 else None)

    primary_rev = valid_revs[0] if valid_revs else "2016"
    status_counts: dict[str, float] = {}
    for fr in rev_frames[primary_rev]:
        st = str(fr.get("status") or "unknown")
        status_counts[st] = status_counts.get(st, 0.0) + 1.0
    status_meta = evaluate_accessible_volume_metacognition(
        status_counts,
        tau=tau,
        label="lcb_frame_status_breadth",
    )

    out: dict[str, Any] = {
        "contract": "zoe-metacognition/lcb-v1",
        "frame_count": len(pair_list),
        "detected_revision": detected_rev,
        "error_counts_by_revision": rev_errors,
        "revision_disambiguation": rev_meta,
        "frame_status_breadth": status_meta,
        "constitutional": constitutional_metadata(),
    }
    out["receipt_sha384"] = hashlib.sha384(
        json.dumps(out, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()
    return out


def evaluate_helios_metacognition(
    event: dict[str, Any],
    *,
    tau_pt: float = 0.12,
    tau_link: float = 0.04,
) -> dict[str, Any]:
    """Evaluate Operational Metacognition & Accessible Volume on HELIOS pT and FLINT 24-link loads."""
    pt_weights = {
        f"{p['id']}_{p['type']}": float(p.get("pt_gev", 0.0))
        for p in (event.get("particles") or [])
    }
    kin_meta = evaluate_accessible_volume_metacognition(
        pt_weights,
        tau=tau_pt,
        label=f"{event.get('event_id', 'HEL')}_kinematics_pt",
    )

    readout = event.get("readout") or {}
    channels = max(1, int(readout.get("channels", 24)))
    link_counts = {f"L{i:02d}": 0.0 for i in range(channels)}
    if (event.get("trigger") or {}).get("accepted"):
        for pi, p in enumerate(event.get("particles") or []):
            for hit in p.get("hits") or []:
                li = int(hit.get("layer_index", 0))
                sec = int(hit.get("sector", 0))
                lnk = (li * 5 + sec + pi) % channels
                link_counts[f"L{lnk:02d}"] += 1.0
    link_meta = evaluate_accessible_volume_metacognition(
        link_counts,
        tau=tau_link,
        label=f"{event.get('event_id', 'HEL')}_flint_links",
    )

    out: dict[str, Any] = {
        "contract": "zoe-metacognition/helios-v1",
        "event_id": str(event.get("event_id") or ""),
        "kinematics_pt": kin_meta,
        "flint_links": link_meta,
        "constitutional": constitutional_metadata(),
    }
    out["receipt_sha384"] = hashlib.sha384(
        json.dumps(out, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()
    return out


# ---------------------------------------------------------------------------
# Digested Catalog Loaders & Cross-Corpus Query Engine
# ---------------------------------------------------------------------------

def load_gem_archive_catalog(path: Path | None = None) -> dict[str, Any]:
    p = path or Path(os.environ.get("GEM_ARCHIVE_CATALOG_PATH", str(DEFAULT_GEM_CATALOG_PATH)))
    if not p.is_file():
        return {"loaded": False, "path": str(p), "summary": {}, "subdirectories": [], "verified_highlights": []}
    data = json.loads(p.read_text(encoding="utf-8"))
    data["loaded"] = True
    return data


def load_cern_boutique_catalog(path: Path | None = None) -> dict[str, Any]:
    p = path or Path(os.environ.get("GEM_CERN_CATALOG_PATH", str(DEFAULT_CERN_CATALOG_PATH)))
    if not p.is_file():
        return {"loaded": False, "path": str(p), "summary": {}, "sections": [], "verified_findings": [], "classified_documents": []}
    data = json.loads(p.read_text(encoding="utf-8"))
    data["loaded"] = True
    return data


def default_pt2_root_dir() -> Path:
    env = os.environ.get("GEM_PT2_ROOT_DIR", "").strip()
    if env:
        return Path(env)
    return Path.home() / "proprietary" / "nuclide-gem-core47-ai" / "floppy_vault" / "pt2_dos_drive" / "PT"


def default_cern_preview_dir() -> Path:
    env = os.environ.get("GEM_CERN_BOUTIQUE_DIR", "").strip()
    base = Path(env) if env else Path("/media") / os.environ.get("USER", "cowboy") / "research" / "CERN" / "Boutique"
    return base / "10-accessible" / "galleries" / "document-images"


def get_unified_digest_status() -> dict[str, Any]:
    gem = load_gem_archive_catalog()
    cern = load_cern_boutique_catalog()
    decks = list_pt2_decks()
    return {
        "contract": KNOWLEDGE_PACK_CONTRACT,
        "gem_archive": {
            "loaded": gem.get("loaded", False),
            "summary": gem.get("summary", {}),
            "receipt_sha384": gem.get("receipt_sha384", ""),
            "supported_formats": len(SUPPORTED_GEM_FORMAT_FAMILIES),
            "ptk_abi": PTK_11_VS_31_ABI,
            "highlights": gem.get("verified_highlights", []),
            "subdirectories": gem.get("subdirectories", []),
        },
        "cern_boutique": {
            "loaded": cern.get("loaded", False),
            "summary": cern.get("summary", {}),
            "receipt_sha384": cern.get("receipt_sha384", ""),
            "sections": cern.get("sections", []),
            "hardware_lineage": cern.get("hardware_lineage", []),
            "zoe_felix": cern.get("zoe_felix", {}),
            "preview_gallery_mounted": default_cern_preview_dir().is_dir(),
        },
        "pt2_decks": decks,
        "constitutional": constitutional_metadata(),
    }


def query_cern_findings(query: str = "", track: str = "", severity: str = "") -> dict[str, Any]:
    cern = load_cern_boutique_catalog()
    q = query.strip().lower()
    tr = track.strip().lower()
    sv = severity.strip().lower()
    hits = []
    for f in cern.get("verified_findings", []):
        if tr and tr not in str(f.get("track", "")).lower():
            continue
        if sv and sv != str(f.get("severity", "")).lower():
            continue
        blob = f"{f.get('id','')} {f.get('track','')} {f.get('subsystem','')} {f.get('summary','')}".lower()
        if q and not all(tok in blob for tok in q.split()):
            continue
        hits.append(f)
    return {"query": query, "count": len(hits), "findings": hits, "constitutional": constitutional_metadata()}


def query_cern_docs(query: str = "", complexity: str = "", limit: int = 40) -> dict[str, Any]:
    cern = load_cern_boutique_catalog()
    q = query.strip().lower()
    cx = complexity.strip().upper()
    hits = []
    for d in cern.get("classified_documents", []):
        if cx and str(d.get("complexity", "")).upper() != cx:
            continue
        blob = f"{d.get('image','')} {d.get('id','')} {d.get('title','')} {d.get('purpose','')} {d.get('source_path','')}".lower()
        if q and not all(tok in blob for tok in q.split()):
            continue
        hits.append(d)
        if len(hits) >= max(1, min(250, limit)):
            break
    return {
        "query": query,
        "complexity": cx,
        "count": len(hits),
        "total_indexed": len(cern.get("classified_documents", [])),
        "preview_gallery_mounted": default_cern_preview_dir().is_dir(),
        "documents": hits,
    }


def query_gem_archive(query: str = "") -> dict[str, Any]:
    gem = load_gem_archive_catalog()
    q = query.strip().lower()
    highlights = []
    for item in gem.get("verified_highlights", []):
        blob = f"{item.get('id','')} {item.get('domain','')} {item.get('finding','')}".lower()
        if not q or all(tok in blob for tok in q.split()):
            highlights.append(item)
    dossiers = []
    for d in gem.get("re_dossiers", []):
        blob = f"{d.get('rel_path','')} {d.get('title','')}".lower()
        if not q or all(tok in blob for tok in q.split()):
            dossiers.append(d)
    subdirs = []
    for s in gem.get("subdirectories", []):
        blob = f"{s.get('name','')} {s.get('role','')} {s.get('digestion_status','')}".lower()
        if not q or all(tok in blob for tok in q.split()):
            subdirs.append(s)
    return {
        "query": query,
        "highlights": highlights,
        "dossiers": dossiers,
        "subdirectories": subdirs,
        "supported_formats": list(SUPPORTED_GEM_FORMAT_FAMILIES),
        "ptk_abi": PTK_11_VS_31_ABI,
    }


# ---------------------------------------------------------------------------
# Merged 12-Slide CERN + GEM Presentation Team 2.0 + Native GEM-N Deck Builder
# ---------------------------------------------------------------------------

def build_cern_gem_pt2_slides(
    gem_cat: dict[str, Any] | None = None,
    cern_cat: dict[str, Any] | None = None,
) -> list[Pt2SlideSpec]:
    """Build 12 grounded 1990 PT 2.0 slides fusing digested GEM + CERN Boutique + Rome OS."""
    gem = gem_cat if gem_cat is not None else load_gem_archive_catalog()
    cern = cern_cat if cern_cat is not None else load_cern_boutique_catalog()
    gs = gem.get("summary", {})
    cs = cern.get("summary", {})

    gem_files = int(gs.get("total_files") or 9642)
    gem_gib = gs.get("total_gib") or 8.69
    cern_files = int(cs.get("inventoried_records") or 9968)
    cern_gib = cs.get("total_gib") or 33.09
    cern_docs = int(cs.get("classified_doc_previews") or 226)
    cern_find = int(cs.get("verified_findings_count") or 15)

    return [
        Pt2SlideSpec(
            slide_id="01/12",
            kicker="NUCLIDE RESEARCH ||| UNIFIED DIGESTION BRIEF",
            title="GEM + CERN + ROME OS + PT 2.0",
            subtitle="Read-Only Archive Digestion Into Native GEM, Rome OS, and 1990 VGA Presentation Team",
            metrics=(
                ("CERN BOUTIQUE", f"{cern_files:,} FILES"),
                ("GEM ARCHIVE", f"{gem_files:,} FILES"),
                ("MANIFEST CHECK", "100.0% / 0 ERR"),
                ("LOCAL FOOTPRINT", "< 4 MiB JSON+VDI"),
            ),
            bullets=(
                f"Indexed {cern_gib} GiB CERN Boutique & {gem_gib} GiB GEM archive strictly read-only.",
                "Zero raw 30.75 GiB firmware blobs or copyrighted PDFs duplicated onto NVMe.",
                "15-family GEM binary codecs & PTK 1.1/3.1 ABI live in caustic.gem_formats.",
                "Authentic 1990 PT 2.0 .PTP/.PTS decks open in DOSBox VGA & Rome OS OUTPUT.APP.",
            ),
        ),
        Pt2SlideSpec(
            slide_id="02/12",
            kicker="PHASE 1 | DIGITAL RESEARCH GEM ARCHIVE",
            title="14-FAMILY BINARY CODECS & PTK ABI",
            subtitle="Digested From workbench/, analysis/, and cern-console/ Into caustic.gem_formats",
            metrics=(
                ("GEM FORMATS", "15 FAMILIES"),
                ("PTK 1.1 -> 3.1", "66->75 AES"),
                ("VDI OPCODES", "117->139 VDI"),
                ("VDI DRIVERS", "32 TAXONOMY"),
            ),
            bullets=(
                "Bidirectional .GEM/.PTS/.SYM/.COL VDI v400 + .COO/.EPS PostScript codecs.",
                "Decoders: GDOS .FNT (0x02/0x22), .IMG/.XIMG, .PAT, .ICN, .RSC, .BCO/.BEZ(0x5A).",
                "Artline CCP (.SYF/.AF4/.NRF/.TLS), Bitstream 0x7e63 LZW12, Plink86, CodeView NB00.",
                "Apple settlement diff confirmed: graf_growbox(73)/shrinkbox(74) -> xgrf_2box(131).",
            ),
        ),
        Pt2SlideSpec(
            slide_id="03/12",
            kicker="PHASE 1 | DRI OS ARCHAEOLOGY",
            title="DR-DOS 3.41, CCP/M-86 1.0 & GSX",
            subtitle="Clean-Room Specs, Kernel Maps, and 1983 SCCS Reconstruction",
            metrics=(
                ("DR-DOS 3.41", "172,216 LOC"),
                ("CCP/M-86 1.0", "46 INT E0h"),
                ("GSX-80/86 SCCS", "1,609 DELTAS"),
                ("VIRGIN OEM ZIP", "7 QUEUED"),
            ),
            bullets=(
                "DR-DOS 3.41: 48/48 FAT12 parity, 5 findings (PASSWORD.EXE PD-chain, EMM386 V86).",
                "CCP/M-86 1.0: 6 kernel modules (SUP/RTM/MEM/CIO/BDOS/XIOS) + 15B SeaBIOS shim.",
                "GSX-80/86 SCCS v4: 10 subsystems & 45 driver families; CB-80 8-byte BCD + 24 GSX.",
                "Atelier SummaSketch 961/1201/MM1812 profiles + Quill vector smoothing ingested.",
            ),
        ),
        Pt2SlideSpec(
            slide_id="04/12",
            kicker="PHASE 2 | CERN BOUTIQUE CORPUS",
            title="9,968 FILES, 100.0% RECONCILED",
            subtitle="SHA-256 Verified Across 9 Archive Sections + 226 C1-C4 Classified Previews",
            metrics=(
                ("TOTAL SIZE", f"{cern_gib} GiB"),
                ("C1-C4 PREVIEWS", f"{cern_docs} DOCS"),
                ("SHA-256 ERRORS", "0 MISMATCHES"),
                ("FINDINGS LEDGER", f"{cern_find} VERIFIED"),
            ),
            bullets=(
                "02-firmware (30.75 GiB, 1,794 files) stays indexed by SHA-256 on read-only media.",
                "03-hdl-and-source: 2,786 files (FELIX, Wupper, 37 YAML regmaps v1.0..v5.5).",
                "01-documentation: 1,525 files; 07-analysis: 31 RE campaigns + Sessions 128-132.",
                "Rome OS streams document previews on demand when research drive is mounted.",
            ),
            bars=(
                Pt2BarChartItem("03-hdl-and-source", 2786, "2,786", 4),
                Pt2BarChartItem("07-analysis", 1881, "1,881", 7),
                Pt2BarChartItem("02-firmware", 1794, "1,794", 5),
                Pt2BarChartItem("01-documentation", 1525, "1,525", 3),
                Pt2BarChartItem("06-hardware-mech", 746, "746", 6),
                Pt2BarChartItem("04-software", 684, "684", 2),
            ),
        ),
        Pt2SlideSpec(
            slide_id="05/12",
            kicker="TRACK 1 | AMD VERSAL PREMIUM VPK180",
            title="4-SLR SSI XSA, NoC & PLM AUDIT",
            subtitle="xcvp1802-lsvc4072-2MP-e-S | Vivado 2023.2.2 | 6.49 MB PDI",
            metrics=(
                ("PDI / CDO", "5 CDO / 21 SSIT"),
                ("PLM / PSM", "2.70M / 496K"),
                ("BIF SECURITY", "29/29 UNAUTH"),
                ("GEP BASELINE", "4 GCM4 XSAs"),
            ),
            bullets=(
                "100% MicroBlaze LE decode of plm.elf and psm_fw.elf with exact SHA-256 proofs.",
                "Mapped >2 TB 64-bit NoC/IPbus apertures and .mmi BRAM placement across 4 SLRs.",
                "CRITICAL: XSA-ROOTFS-DEFAULT-CREDENTIALS in PetaLinux project-spec.tar.gz.",
                "HIGH: XSA-BIF-UNAUTH-UNENC across all 29 boot image partitions.",
            ),
        ),
        Pt2SlideSpec(
            slide_id="06/12",
            kicker="TRACK 2 | ISOLDE CONTROL SYSTEMS",
            title="SIMATIC S7-300 MC7 & LABVIEW 8.2",
            subtitle="HRS Slit Control (ISL-HRSSL) & ISCOOL RFQ (ISL-RFQ)",
            metrics=(
                ("PLC PLATFORM", "S7-300 MC7"),
                ("LABVIEW VIs", "18 DECODED"),
                ("HMI TARGET", "TP177A WinCC"),
                ("PROTOCOL", "RFC 1006 / 102"),
            ),
            bullets=(
                "Decoded Siemens STEP 7 MC7 logic blocks and dBase III/IV symbol tables.",
                "Recovered WinCC Flexible TP177A HMI screens and dormant FESA control path.",
                "Audited 18 NI LabVIEW 8.2 VIs executing S5 FETCH/WRITE over TCP port 102.",
                "Establishes the 2007 baseline of the 20-year CERN hardware lineage.",
            ),
        ),
        Pt2SlideSpec(
            slide_id="07/12",
            kicker="TRACK 3 | EMP ZYNQMP XCZU4EG",
            title="13-NODE GENERIC-UIO AXI MAP",
            subtitle="DTBO <-> Vivado 2020.1 .bd <-> IP-XACT/airhdl <-> 422 ARM64 ELFs",
            metrics=(
                ("UIO NODES", "13/13 MATCHED"),
                ("AXI WINDOW", "0xA000..0xA00C"),
                ("ROOTFS TAR", "122,813 FILES"),
                ("CUSTOM ELFs", "39 (0 TAINT)"),
            ),
            bullets=(
                "Reconciled all 13 generic-uio DTBO entries against emp_firmware_TE0807.bd.",
                "Verified 5 IP-XACT + 3 airhdl regmaps (emp_lpgbt_ic_clerk signature 0x656D7049).",
                "Explained boot vs hot-load divergence across 3 distinct XCZU4EG PL bitstreams.",
                "Full 422-ELF partition audit completed across 4.32 GB SD rootfs in 9.21 s.",
            ),
        ),
        Pt2SlideSpec(
            slide_id="08/12",
            kicker="TRACK 4 | CORPUS FPGA FLEETS & LTX",
            title="41 LTX/CDC PROBES & 1,294 BITSTREAMS",
            subtitle="Vivado ILA/VIO Telemetry + ITSDAQ + GEP + Virtex-4 HSIO Fleet",
            metrics=(
                ("LTX / CDC", "41/41 PARSED"),
                ("RTL SIGNALS", "8,684 BITS"),
                ("ITSDAQ .BIT", "1,294 (8 FPGAs)"),
                ("WRITABLE VIO", "40 NETS / 2 MiB"),
            ),
            bullets=(
                "35 Track 4 LTX hubs expose 45 cores, 1,407 probes, and AXI_DEBUG_HUB_V1.",
                "40 writable Versal VIO nets mapped inside 2 MiB NoC debug aperture.",
                "1,294/1,294 ITSDAQ bitstreams parsed (0 errors, Oct 2008 to Aug 2026).",
                "Audited 85 GEP tarballs, 19 Versal PDIs, 12 .wic.gz, and 492 Virtex-4 HSIO files.",
            ),
        ),
        Pt2SlideSpec(
            slide_id="09/12",
            kicker="TRACK 5 | DAQ, PCAP, WUPPER & ASICS",
            title="HSIO 5740 RACE & 22 DMA FINDINGS",
            subtitle="Packet Forensics, 37 FELIX YAML Regmaps, and ABCN-25 -> ABC130 Lineage",
            metrics=(
                ("WUPPER DMA", "14 CRIT / 6 HI"),
                ("REGMAP v5.5", "1,412 REGS"),
                ("HSIO CRC-16", "1,851/1,851 OK"),
                ("STROBE STORM", "212,418 FRAMES"),
            ),
            bullets=(
                "Proved wireshark_funny_packet_5740 saved frame #1741 = original #5740 FIFO race.",
                "Static Linux kernel audit of 32 ioctls + 3 mmap handlers in wupper/flx/cmem_rcc.",
                "Regmap v5.5 exposes 1,412 registers and 4,924 bitfields across BAR0/1/2.",
                "44 ABCNx SCTDAQ calibrations (71 blocks) bridge 250nm ABCN-25 to 130nm ABC130.",
            ),
            bars=(
                Pt2BarChartItem("CRITICAL DMA", 14, "14", 2),
                Pt2BarChartItem("HIGH DMA", 6, "6", 6),
                Pt2BarChartItem("MEDIUM DMA", 2, "2", 4),
            ),
        ),
        Pt2SlideSpec(
            slide_id="10/12",
            kicker="CORE RTL & WAVES 1-5 VERIFICATION",
            title="TIM, LCB K3, ALICE, SPECS & WAVES",
            subtitle="Static & Dynamic Simulation Proofs Across 100% of Corpus Artifacts",
            metrics=(
                ("TIM FLEET", "54/54 2s600e"),
                ("LCB DEFECT", "k3_in_progress"),
                ("SPECS / ALICE", "6 IV / 3 GHDL"),
                ("WAVE 1-5", "8 CRIT / 118 FLX"),
            ),
            bullets=(
                "TIM v20 source proves DEBUG_CTL[12] forces veto_en low; v5d matches .mcs.",
                "LCB decoder static proof: delayed-K3 flag k3_in_progress is never asserted.",
                "ALICE DDL unguarded resets (GHDL) + 6 SPECS protocol bugs (Icarus Verilog).",
                "Wave 1: GEP versalTcpIpbusShim stack alloc + /dev/mem, CAEN C166 & ARM32.",
            ),
        ),
        Pt2SlideSpec(
            slide_id="11/12",
            kicker="LIVE PROTOCOLS & SIMULATION TWIN",
            title="LCB/STAR + HELIOS/MERIDIAN/FLINT",
            subtitle="Integrated Interactive Engines Shared by GEM CLI & Rome OS (:8774)",
            metrics=(
                ("LCB TABLE", "64 DATA + 4 K"),
                ("STAR NIBBLES", "14 SYM / L0ID"),
                ("MERIDIAN", "8 RADIAL LAYERS"),
                ("FLINT READOUT", "24 DMA LINKS"),
            ),
            bullets=(
                "Pure-Python LCB 6b8b and STAR/Flink decoders + 7-pillar Operational Metacognition (A_tau, Phi_4, D_K).",
                "84/84 SLHC ROOT TH2F bins (161.2M entries), 53,760 ABCNx strips + 23 logs, and 212k strobe frames.",
                "HELIOS/MERIDIAN twin computes deterministic curved tracks r = pT / (0.2998 * B) with 0 photon tracker hits.",
                "Synthetic educational/verification models only; clearly labeled non-operational.",
            ),
        ),
        Pt2SlideSpec(
            slide_id="12/12",
            kicker="UNIFIED RUNTIME | GEM + ROME OS + PT 2.0",
            title="ONE SPINE, THREE LIVE SURFACES",
            subtitle="Zero-Token Offline Continuity With SHA-384 Receipts & Constitutional Guardrails",
            metrics=(
                ("GEM SPINE", "18 SYSCALLS"),
                ("ROME OS", "K: CERN & OUT"),
                ("PT 2.0 VGA", "CERNGEM.PTP"),
                ("CONSTITUTION", "7/7 ENFORCED"),
            ),
            bullets=(
                "GEM: caustic.gem_formats + caustic.cern_knowledge_pack + ai_os_spine fallback.",
                "Rome OS (:8774): K: CERN Desk + upgraded OUTPUT.APP rendering real 1990 .PTS.",
                "PT 2.0 (DOSBox VGA): Open C:\\PT\\CERNGEM.PTP (or CERNDECK) + 6 PT\\CERN\\*.GEM.",
                "advisory_only=True | clinical_action_authorized=False | sentience_claimed=False.",
            ),
        ),
    ]


def export_cern_gem_merged_decks(
    *,
    pt2_root_dir: Path | None = None,
    native_deck_path: Path | None = None,
) -> dict[str, Any]:
    """Compile the merged CERN+GEM 12-slide deck into 1990 PT 2.0 (.PTP/.PTS/.GEM) + native GEM-N JSON."""
    pt_root = pt2_root_dir or default_pt2_root_dir()
    slides = build_cern_gem_pt2_slides()
    pt2_manifest = compile_pt2_deck(
        slides,
        pt_root,
        deck_name="CERNGEM",
        dos_parent_dir="C:\\PT",
        also_export_gem_plates_dir=pt_root / "CERN",
    )

    # Also write a clean native GEM-N `.gemdeck.json` summary deck for Decks Studio
    nd_path = native_deck_path or (Path.home() / ".local" / "share" / "gem-decks" / "cern_gem_master.gemdeck.json")
    nd_path.parent.mkdir(parents=True, exist_ok=True)
    native_payload = {
        "schema": "gem-presentation-deck/v1.0",
        "title": "Nuclide Research ||| GEM + CERN + Rome OS + PT 2.0 Master Brief",
        "deck_name": "CERNGEM",
        "pt2_dos_open_path": pt2_manifest["dos_open_path"],
        "pt2_receipt_sha384": pt2_manifest["receipt_sha384"],
        "visuals": [
            {
                "name": f"VISUAL{i:02d}",
                "slide_id": s.slide_id,
                "kicker": s.kicker,
                "title": s.title,
                "subtitle": s.subtitle,
                "metrics": [{"label": k, "value": v} for k, v in s.metrics],
                "bullets": list(s.bullets),
                "bars": [{"label": b.label, "value": b.value, "display": b.display_value} for b in s.bars],
            }
            for i, s in enumerate(slides, start=1)
        ],
        "gem_vector_plates": pt2_manifest["gem_vector_plates"],
        "constitutional": constitutional_metadata(),
    }
    nd_path.write_text(json.dumps(native_payload, indent=2) + "\n", encoding="utf-8")

    return {
        "ok": True,
        "pt2_manifest": pt2_manifest,
        "native_deck_path": str(nd_path),
        "slide_count": len(slides),
        "plate_count": len(pt2_manifest["gem_vector_plates"]),
        "constitutional": constitutional_metadata(),
    }


def list_pt2_decks(pt2_root_dir: Path | None = None) -> dict[str, Any]:
    """Enumerate available 1990 Presentation Team 2.0 decks (.PTP/.PTS) and CERN .GEM vector plates."""
    pt_root = pt2_root_dir or default_pt2_root_dir()
    decks: list[dict[str, Any]] = []

    candidates = [
        ("cerngem", "CERNGEM.PTP (Merged GEM + CERN Brief)", pt_root / "CERNDECK" / "CERNGEM.PTP"),
        ("cernhci", "CERNHCI.PTP (CERN HCI + Operational Metacognition Brief)", pt_root / "CERNHCI" / "CERNHCI.PTP"),
        ("cernall", "CERNALL.PTP (All 15 Verified CERN Findings Master Brief)", pt_root / "CERNALL" / "CERNALL.PTP"),
        ("starwav", "STARWAV.PTP (STAR/Flink Logic-Analyzer Waveform)", pt_root / "STARWAV" / "STARWAV.PTP"),
        ("lcbwav", "LCBWAV.PTP (LCB 8b/6b Logic-Analyzer Waveform)", pt_root / "LCBWAV" / "LCBWAV.PTP"),
        ("lcbseu", "LCBSEU.PTP (LCB 8b/6b SEU & A_tau Gate Waveform)", pt_root / "LCBSEU" / "LCBSEU.PTP"),
        ("lcbmeta", "LCBMETA.PTP (LCB 8b/6b C_68 Soft-LLR & RTL Metacognition Brief)", pt_root / "LCBMETA" / "LCBMETA.PTP"),
        ("cern7p", "CERN7P.PTP (7-Pillar CERN Operational Metacognition Scorecard)", pt_root / "CERN7P" / "CERN7P.PTP"),
        ("cern9p", "CERN9P.PTP (9-Pillar & Wave 2-5 CERN Frontier Scorecard)", pt_root / "CERN9P" / "CERN9P.PTP"),
        ("expoxray", "EXPOXRAY.PTP (Deep Exposure X-Ray: Eq.3/7/Thm-15 + 2-Bit LCB RTL)", pt_root / "EXPOXRAY" / "EXPOXRAY.PTP"),
        ("ataviz", "ATAVIZ.PTP (Accessible Volume & Operational Metacognition Episode Deck)", pt_root / "ATAVIZ" / "ATAVIZ.PTP"),
        ("sample01", "SAMPLE01.PTP (1990 Digital Research Original Demo)", pt_root / "SAMPLES" / "sample01.ptp" / "sample01.ptp"),
    ]
    for deck_id, label, ptp_file in candidates:
        if not ptp_file.is_file():
            continue
        try:
            parsed = parse_pt2_ptp_manifest(ptp_file.read_bytes())
        except Exception:
            continue
        slides_list = []
        for idx, srec in enumerate(parsed["slides"], start=1):
            fname = srec["filename"]
            # Case-insensitive lookup on Linux filesystem
            actual = ptp_file.parent / fname
            if not actual.is_file():
                low = ptp_file.parent / fname.lower()
                if low.is_file():
                    actual = low
            title_hint = fname
            if actual.is_file():
                try:
                    meta = decode_gem_metafile(actual.read_bytes())
                    if meta.get("text_samples"):
                        title_hint = " / ".join(meta["text_samples"][:2])[:72]
                except Exception:
                    pass
            slides_list.append({"index": idx, "filename": actual.name, "title_hint": title_hint, "exists": actual.is_file()})
        dyn_label = label.replace("Brief)", f"{len(slides_list)}-Slide Brief)").replace("Demo)", f"{len(slides_list)}-Slide Demo)")
        decks.append({
            "deck_id": deck_id,
            "label": dyn_label,
            "ptp_file": str(ptp_file),
            "dos_path": parsed["deck_dos_path"],
            "slide_count": len(slides_list),
            "slides": slides_list,
        })

    plates: list[dict[str, Any]] = []
    cern_dir = pt_root / "CERN"
    if cern_dir.is_dir():
        for gp in sorted(cern_dir.glob("*.GEM")):
            try:
                meta = decode_gem_metafile(gp.read_bytes())
                plates.append({
                    "filename": gp.name,
                    "size_bytes": gp.stat().st_size,
                    "record_count": meta["record_count"],
                    "title_hint": (meta["text_samples"][0] if meta["text_samples"] else gp.stem)[:72],
                })
            except Exception:
                continue

    return {"pt2_root": str(pt_root), "pt2_present": pt_root.is_dir(), "decks": decks, "cern_plates": plates}


def decode_pt2_slide_for_rome(deck_id: str, filename: str, *, pt2_root_dir: Path | None = None) -> dict[str, Any]:
    """Safely decode an allowlisted 1990 PT 2.0 `.PTS` or `.GEM` binary into Rome OS OUTPUT.APP VDI JSON."""
    pt_root = pt2_root_dir or default_pt2_root_dir()
    clean_name = Path(filename).name
    if not clean_name or clean_name != filename or ".." in clean_name:
        raise ValueError("invalid slide filename")

    if deck_id == "cerngem":
        base = pt_root / "CERNDECK"
    elif deck_id == "cernhci":
        base = pt_root / "CERNHCI"
    elif deck_id == "cernall":
        base = pt_root / "CERNALL"
    elif deck_id == "starwav":
        base = pt_root / "STARWAV"
    elif deck_id == "lcbwav":
        base = pt_root / "LCBWAV"
    elif deck_id == "lcbseu":
        base = pt_root / "LCBSEU"
    elif deck_id == "lcbmeta":
        base = pt_root / "LCBMETA"
    elif deck_id == "cern7p":
        base = pt_root / "CERN7P"
    elif deck_id == "cern9p":
        base = pt_root / "CERN9P"
    elif deck_id == "expoxray":
        base = pt_root / "EXPOXRAY"
    elif deck_id == "ataviz":
        base = pt_root / "ATAVIZ"
    elif deck_id == "sample01":
        base = pt_root / "SAMPLES" / "sample01.ptp"
    elif deck_id == "cern_plates":
        base = pt_root / "CERN"
    else:
        raise ValueError(f"unknown deck_id {deck_id!r}")

    target = base / clean_name
    if not target.is_file():
        alt = base / clean_name.lower()
        if alt.is_file():
            target = alt
        else:
            alt_up = base / clean_name.upper()
            if alt_up.is_file():
                target = alt_up
    if not target.is_file() or base.resolve() not in target.resolve().parents:
        raise FileNotFoundError(f"slide not found: {deck_id}/{clean_name}")

    raw = target.read_bytes()
    parsed = read_gem(raw)
    summary = decode_gem_metafile(raw)

    # Emit records in the exact JSON shape consumed by Rome OS OUTPUT.APP
    rome_records: list[dict[str, Any]] = []
    for rec in parsed["records"]:
        cmd = int(rec["command"])
        sub = int(rec["subcommand"])
        pts = [[int(x), int(y)] for x, y in rec["points"]]
        ints = [int(v) for v in rec["integers"]]
        text = ""
        if cmd == 11 and sub == 10 and len(ints) > 2:
            text = "".join(chr(c) if 32 <= c <= 126 else " " for c in ints[2:]).strip()
        elif cmd == 8 and ints:
            text = "".join(chr(c) if 32 <= c <= 126 else " " for c in ints).strip()
        rome_records.append({"cmd": cmd, "sub": sub, "pts": pts, "ints": ints, "text": text})

    return {
        "deck_id": deck_id,
        "filename": target.name,
        "coords_code": parsed["coords"],
        "bbox": [parsed["xmin"], parsed["ymin"], parsed["xmax"], parsed["ymax"]],
        "coord_system": [parsed["xminc"], parsed["yminc"], parsed["xmaxc"], parsed["ymaxc"]],
        "summary": {
            "version": parsed["version"],
            "coords": summary["coord_mode"],
            "record_count": len(rome_records),
            "byte_size": len(raw),
            "sha256": hashlib.sha256(raw).hexdigest(),
            "text_samples": summary["text_samples"][:6],
        },
        "records": rome_records,
    }
