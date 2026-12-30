"""Pure-Python CERN HCI Data & Projection Engine (4 Real Data Modes + 15-bit .PTS Export).

Projects real GEM telemetry, sealed Entry 040 Chimera arms, real read-only CERN ATLAS ITk
silicon-strip & Wireshark PCAP captures, and a physics-corrected 13.6 TeV HELIOS collider
twin onto a unified 8-Layer Cylindrical Verification Detector Ring and FLINT 24-Link Readout.

4 Real Data Modes:
  1. `live_gem`    - Real GEM telemetry (`~/.local/share/caustic/sessions/*/events.jsonl`)
                     mapped onto the 8-Layer Verification Detector Ring + FLINT 24-Link
                     readout (active models/panels + live Linux host RAM).
  2. `entry040`    - Real sealed Entry 040 Chimera trajectories (`B0`, `B1`, `B2`, `A1`, `A2`)
                     projected side-by-side onto the 8-layer ring & FLINT readout.
  3. `cern_real`   - Strictly read-only parser for real CERN ATLAS ITk silicon-strip ASIC
                     testbeam files (`ABCNx*`) and real `wireshark_funny_packet_5740.pcap`
                     Ethernet readout packets (parsed via stdlib `struct`; graceful offline
                     degradation when the read-only drive is unmounted).
  4. `helios_twin` - Physics-corrected 13.6 TeV / B-Field synthetic LHC crossing twin with
                     exact Larmor curvature (`q != 0`) and honest neutral-photon geometry
                     (`q == 0` photons leave 0 silicon tracker hits in L1-L4 and deposit
                     exclusively in ECAL L5-L6 unless explicitly marked pair-converted).

Zero GTK imports, zero hardcoded user paths, zero U+2014 em dashes, and all 7 non-clinical
constitutional invariants enforced.

Constitutional Axiom:
  measurement != evidence != belief update != action
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
import hashlib
import json
import math
import os
from pathlib import Path
import struct
import time
from typing import Any, Mapping, Sequence

from .ccpm_kernel import canonical_sha384
from .cern_knowledge_pack import evaluate_accessible_volume_metacognition
from .gem_formats.metafile import decode_gem_metafile
from .gem_formats.pt2_compiler import (
    Pt2BarChartItem,
    Pt2SlideSpec,
    encode_pt2_pts_slide,
)

CERN_HCI_CONTRACT: str = "gem-cern-hci-engine/v1.0"
CERN_HCI_MODES: tuple[str, ...] = ("live_gem", "entry040", "cern_real", "helios_twin")

MODE_LABELS: dict[str, str] = {
    "live_gem": "Live GEM Telemetry",
    "entry040": "Entry 040 Chimera Arms",
    "cern_real": "CERN Real Captures",
    "helios_twin": "HELIOS 13.6 TeV Twin",
}

CONSTITUTIONAL_INVARIANTS: dict[str, bool] = {
    "advisory_only": True,
    "clinical_action_authorized": False,
    "cure_claim": False,
    "wet_lab_validation_required": True,
    "sentience_claimed": False,
    "zoe_clone_claimed": False,
    "l5_agi_qualified": False,
}

# Exact physical constant: p_T [GeV/c] = 0.299792458 * |q| * B [T] * R_L [m]
LARMOR_PT_CONSTANT: float = 0.299792458
HELIOS_BEAM_ENERGY_GEV: float = 6800.0  # sqrt(s) = 13.6 TeV
FLINT_CHANNELS: int = 24
FLINT_FRAME_BYTES: int = 16
FLINT_DESCRIPTOR_RECORDS: int = 16
FLINT_BUFFER_BYTES: int = 64 * 1024

# 8-Layer Verification Detector Ring (for live_gem and entry040)
VERIFICATION_RING_SPEC: tuple[dict[str, Any], ...] = (
    {"index": 1, "code": "L1", "name": "L1: Ingress", "subsystem": "Ingress", "radius_m": 0.25, "radius_norm": 0.18, "is_tracker": True},
    {"index": 2, "code": "L2", "name": "L2: Logprobs", "subsystem": "Logprobs", "radius_m": 0.50, "radius_norm": 0.30, "is_tracker": True},
    {"index": 3, "code": "L3", "name": "L3: A_tau(p)", "subsystem": "A_tau", "radius_m": 0.78, "radius_norm": 0.42, "is_tracker": True},
    {"index": 4, "code": "L4", "name": "L4: Phi_4(p)", "subsystem": "Phi_4", "radius_m": 1.08, "radius_norm": 0.54, "is_tracker": True},
    {"index": 5, "code": "L5", "name": "L5: Halbwachs pre(state)", "subsystem": "Halbwachs", "radius_m": 1.44, "radius_norm": 0.66, "is_tracker": False},
    {"index": 6, "code": "L6", "name": "L6: Peer D_JS / VPIN", "subsystem": "Peer_VPIN", "radius_m": 1.84, "radius_norm": 0.77, "is_tracker": False},
    {"index": 7, "code": "L7", "name": "L7: Constitutional Gate", "subsystem": "Constitutional", "radius_m": 2.30, "radius_norm": 0.89, "is_tracker": False},
    {"index": 8, "code": "L8", "name": "L8: SHA-384 Receipt", "subsystem": "SHA384", "radius_m": 2.80, "radius_norm": 1.00, "is_tracker": False},
)

# 8-Layer CERN Real ATLAS ITk Silicon + HSIO Readout Ring
CERN_REAL_RING_SPEC: tuple[dict[str, Any], ...] = (
    {"index": 1, "code": "L1", "name": "L1: ABCN Front-End", "subsystem": "ABCN_FE", "radius_m": 0.22, "radius_norm": 0.18, "is_tracker": True},
    {"index": 2, "code": "L2", "name": "L2: Strobe Delay", "subsystem": "Strobe", "radius_m": 0.46, "radius_norm": 0.30, "is_tracker": True},
    {"index": 3, "code": "L3", "name": "L3: 3-Pt Gain / vt50", "subsystem": "Gain_3Pt", "radius_m": 0.74, "radius_norm": 0.42, "is_tracker": True},
    {"index": 4, "code": "L4", "name": "L4: Strip Defect Mask", "subsystem": "Defect", "radius_m": 1.05, "radius_norm": 0.54, "is_tracker": True},
    {"index": 5, "code": "L5", "name": "L5: Input Noise (e-)", "subsystem": "Noise_ENC", "radius_m": 1.42, "radius_norm": 0.66, "is_tracker": False},
    {"index": 6, "code": "L6", "name": "L6: HSIO 0x8765 Frame", "subsystem": "HSIO_Eth", "radius_m": 1.84, "radius_norm": 0.77, "is_tracker": False},
    {"index": 7, "code": "L7", "name": "L7: Seq Continuity", "subsystem": "Seq_Check", "radius_m": 2.30, "radius_norm": 0.89, "is_tracker": False},
    {"index": 8, "code": "L8", "name": "L8: SHA-384 Receipt", "subsystem": "SHA384", "radius_m": 2.80, "radius_norm": 1.00, "is_tracker": False},
)

# Physics-corrected 8-Layer HELIOS Cylindrical Detector:
#   L1-L4: Silicon Tracker (0 hits for unconverted neutral photons!)
#   L5-L6: Electromagnetic Calorimeter (ECAL Presampler + ECAL Main)
#   L7:    Hadronic Calorimeter (HCAL Barrel)
#   L8:    Muon Spectrometer
HELIOS_DETECTOR_SPEC: tuple[dict[str, Any], ...] = (
    {"index": 1, "code": "L1", "name": "L1: Pixel Inner", "subsystem": "SiliconTracker", "radius_m": 0.08, "radius_norm": 0.14, "is_tracker": True},
    {"index": 2, "code": "L2", "name": "L2: Pixel Outer", "subsystem": "SiliconTracker", "radius_m": 0.22, "radius_norm": 0.24, "is_tracker": True},
    {"index": 3, "code": "L3", "name": "L3: ITk Strip Inner", "subsystem": "SiliconTracker", "radius_m": 0.52, "radius_norm": 0.36, "is_tracker": True},
    {"index": 4, "code": "L4", "name": "L4: ITk Strip Outer", "subsystem": "SiliconTracker", "radius_m": 0.92, "radius_norm": 0.49, "is_tracker": True},
    {"index": 5, "code": "L5", "name": "L5: ECAL Presampler", "subsystem": "ECAL", "radius_m": 1.35, "radius_norm": 0.62, "is_tracker": False},
    {"index": 6, "code": "L6", "name": "L6: ECAL Main", "subsystem": "ECAL", "radius_m": 1.72, "radius_norm": 0.74, "is_tracker": False},
    {"index": 7, "code": "L7", "name": "L7: HCAL Barrel", "subsystem": "HCAL", "radius_m": 2.22, "radius_norm": 0.87, "is_tracker": False},
    {"index": 8, "code": "L8", "name": "L8: Muon Chambers", "subsystem": "Muon", "radius_m": 2.80, "radius_norm": 1.00, "is_tracker": False},
)


def _clean_text(text: Any, max_len: int = 120) -> str:
    raw = str(text if text is not None else "")
    raw = raw.replace("\u2014", " - ").replace("\u2013", "-")
    cleaned = "".join(ch if 32 <= ord(ch) <= 126 else " " for ch in raw)
    return " ".join(cleaned.split())[:max_len]


@dataclass
class CernHciLayer:
    index: int
    code: str
    name: str
    subsystem: str
    radius_m: float
    radius_norm: float
    is_tracker: bool = False
    status: str = "IDLE"
    hit_count: int = 0


@dataclass
class CernHciHit:
    layer_index: int
    layer_name: str
    subsystem: str
    x_norm: float
    y_norm: float
    x_m: float
    y_m: float
    channel: int
    adc: int
    link: int


@dataclass
class CernHciTrack:
    track_id: str
    label: str
    category: str
    verdict: str
    color_key: str
    charge: int
    stop_layer: int
    phi_rad: float
    pair_converted: bool = False
    dashed: bool = False
    pt_gev: float | None = None
    transverse_radius_m: float | None = None
    a_tau: float | None = None
    phi_4: float | None = None
    vpin_or_djs: float | None = None
    gate_state: str = "C0_READY"
    path_norm: list[list[float]] = field(default_factory=list)
    path_m: list[list[float]] = field(default_factory=list)
    hits: list[CernHciHit] = field(default_factory=list)
    details: dict[str, Any] = field(default_factory=dict)


@dataclass
class FlintReadout:
    channels: int = FLINT_CHANNELS
    active_links: list[int] = field(default_factory=list)
    link_loads: list[float] = field(default_factory=lambda: [0.0] * FLINT_CHANNELS)
    link_states: list[str] = field(default_factory=lambda: ["IDLE"] * FLINT_CHANNELS)
    link_labels: list[str] = field(default_factory=lambda: [f"L{i:02d} idle" for i in range(FLINT_CHANNELS)])
    frame_count: int = 0
    descriptor_count: int = 0
    accepted_records: int = 0
    deferred_records: int = 0
    buffer_used_bytes: int = 0
    buffer_capacity_bytes: int = FLINT_BUFFER_BYTES
    backpressure: bool = False
    host_ram_used_mb: int = 0
    host_ram_total_mb: int = 0
    host_ram_pct: float = 0.0
    summary_lines: list[str] = field(default_factory=list)


@dataclass
class CernHciFrame:
    contract: str
    mode: str
    mode_label: str
    frame_id: str
    index: int
    total_frames: int
    title: str
    subtitle: str
    source_path: str
    source_available: bool
    data_nature: str
    trigger_accepted: bool
    trigger_reasons: list[str]
    layers: list[CernHciLayer]
    tracks: list[CernHciTrack]
    flint: FlintReadout
    metrics: dict[str, Any] = field(default_factory=dict)
    notes: list[str] = field(default_factory=list)
    constitutional: dict[str, bool] = field(default_factory=lambda: dict(CONSTITUTIONAL_INVARIANTS))
    receipt_sha384: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


_PARTICLE_SHORT_CODES: dict[str, str] = {
    "muon": "mu",
    "electron": "e-",
    "photon": "ph",
    "pion": "pi",
    "proton": "p+",
    "verified": "OK",
    "correct": "OK",
    "multimodal": "MULTI",
    "overconf_error": "ERR",
    "error": "ERR",
    "abstain": "ABST",
    "defer": "DEFER",
    "defect": "DEF",
    "gap": "GAP",
    "nominal": "NOM",
}


def _compute_frame_metacog_pair(
    frame: CernHciFrame,
    *,
    tau: float = 0.12,
) -> tuple[dict[str, Any], dict[str, Any], dict[str, float]]:
    """Compute canonical Accessible Volume metacognition for FLINT links and detector tracks."""
    clean_tau = round(max(0.01, min(0.95, float(tau))), 4)
    link_weights = {
        f"L{i:02d}": max(0.0, float(frame.flint.link_loads[i]))
        for i in range(min(FLINT_CHANNELS, len(frame.flint.link_loads)))
    }
    link_meta = evaluate_accessible_volume_metacognition(
        link_weights,
        tau=0.04,
        label=f"{frame.frame_id}_flint_links",
    )

    share_by_tid: dict[str, float] = {}
    if any(t.pt_gev is not None and float(t.pt_gev) > 0.0 for t in frame.tracks):
        track_weights = {
            f"{t.track_id}_{t.category}": max(0.0, float(t.pt_gev or 0.0))
            for t in frame.tracks
        }
        tot_pt = sum(max(0.0, float(t.pt_gev or 0.0)) for t in frame.tracks)
        if tot_pt > 0.0:
            for t in frame.tracks:
                share_by_tid[t.track_id] = max(0.0, float(t.pt_gev or 0.0)) / tot_pt
        track_label = f"{frame.frame_id}_kinematics_pt"
    else:
        cat_counts: dict[str, float] = {}
        tot_hits = sum(max(1, len(t.hits)) for t in frame.tracks)
        for t in frame.tracks:
            cat_counts[t.category] = cat_counts.get(t.category, 0.0) + 1.0
            share_by_tid[t.track_id] = max(1, len(t.hits)) / max(1, tot_hits)
        track_weights = cat_counts
        track_label = f"{frame.frame_id}_track_categories"

    track_meta = evaluate_accessible_volume_metacognition(
        track_weights,
        tau=clean_tau,
        label=track_label,
    )
    return link_meta, track_meta, share_by_tid


def summarize_hci_frame_badges(
    frame: CernHciFrame,
    *,
    tau: float = 0.12,
    track_meta: Mapping[str, Any] | None = None,
    link_meta: Mapping[str, Any] | None = None,
    share_by_tid: Mapping[str, float] | None = None,
) -> dict[str, Any]:
    """Compute canonical live A_tau(p) / Phi_4(p) badge strip & per-track callout tags for Tab 3 / GTK3."""
    clean_tau = round(max(0.01, min(0.95, float(tau))), 4)
    if track_meta is None or link_meta is None or share_by_tid is None:
        calc_link, calc_track, calc_shares = _compute_frame_metacog_pair(frame, tau=clean_tau)
        link_meta = link_meta or calc_link
        track_meta = track_meta or calc_track
        share_by_tid = share_by_tid or calc_shares

    a_tau_val = int(track_meta.get("a_tau", 0))
    phi4_val = round(float(track_meta.get("phi4", 0.0)), 4)
    k_band_val = round(float(track_meta.get("k_band", 0.0)), 4)
    h_norm_val = round(float(track_meta.get("shannon_normalized", 0.0)), 4)
    simplex_n = max(1, int(track_meta.get("support_size", len(frame.tracks) or 1)))
    unif_phi4 = round(simplex_n ** (-0.75), 4)
    sharp_ratio = round(phi4_val / unif_phi4, 2) if unif_phi4 > 0.0 else 0.0

    total_hits = sum(len(t.hits) for t in frame.tracks)
    masked_hits = int(frame.metrics.get("masked_strip_hits", 0) or 0)
    active_links = len(frame.flint.active_links)
    has_bp = bool(frame.flint.backpressure) or any(st == "BACKPRESSURE" for st in frame.flint.link_states)
    has_warn_link = any(st == "WARN" for st in frame.flint.link_states)
    has_halt_layer = any(ly.status == "HALT" for ly in frame.layers)
    has_warn_layer = any(ly.status == "WARN" for ly in frame.layers)
    trigger_alert = not bool(frame.trigger_accepted)

    fault_tokens = ("MASK", "HALT", "ABSTAIN", "FAIL", "DEFECT", "ERROR", "ERR", "GAP", "FAULT")
    esc_tokens = ("GATHER", "DEFER", "WARN", "MULTI")

    track_badges: list[dict[str, Any]] = []
    fault_cnt = 0
    esc_cnt = 0
    for t in frame.tracks:
        gs_u = str(t.gate_state or "").upper()
        is_fault = (t.color_key == "red") or any(tok in gs_u for tok in fault_tokens)
        is_esc = (not is_fault) and (
            (t.color_key == "amber")
            or any(tok in gs_u for tok in esc_tokens)
            or (t.a_tau is not None and float(t.a_tau) >= 2.0)
        )
        if is_fault:
            fault_cnt += 1
            t_sev = "ANOMALY"
        elif is_esc:
            esc_cnt += 1
            t_sev = "ESCALATED"
        else:
            t_sev = "NOMINAL"

        share = round(float(share_by_tid.get(t.track_id, 0.0)), 4)
        above_tau = bool(share > clean_tau)
        short_code = _PARTICLE_SHORT_CODES.get(str(t.category or "").lower(), str(t.category or "tr")[:4])
        h_cnt = len(t.hits)
        if t.pt_gev is not None:
            short_tag = f"{t.track_id} {short_code} {float(t.pt_gev):.1f}G ({h_cnt}h)"
        else:
            short_tag = f"{t.track_id} {short_code} ({h_cnt}h)"

        track_badges.append(
            {
                "track_id": t.track_id,
                "category": t.category,
                "short_code": short_code,
                "short_tag": short_tag,
                "hits_count": h_cnt,
                "layers_hit": [int(h.layer_index) for h in t.hits],
                "stop_layer": int(t.stop_layer),
                "pt_gev": round(float(t.pt_gev), 3) if t.pt_gev is not None else None,
                "share": share,
                "share_pct": round(share * 100.0, 1),
                "above_tau": above_tau,
                "a_tau": int(t.a_tau) if t.a_tau is not None else None,
                "phi4": round(float(t.phi_4), 4) if t.phi_4 is not None else None,
                "gate_state": t.gate_state,
                "color_key": t.color_key,
                "severity": t_sev,
            }
        )

    dec_gate = str(track_meta.get("decision_gate", "COMMIT"))
    if has_bp or has_halt_layer or trigger_alert or a_tau_val == 0 or dec_gate == "ABSTAIN":
        frame_sev = "ANOMALY"
        frame_gate = "FAULT_ALERT" if (has_bp or has_halt_layer or trigger_alert) else "ABSTAIN"
    elif a_tau_val >= 2 or dec_gate == "GATHER_MORE" or has_warn_layer or fault_cnt > 0 or esc_cnt > 0:
        frame_sev = "ESCALATED"
        frame_gate = "MULTI_MODAL" if a_tau_val >= 2 else "GATHER_MORE"
    else:
        frame_sev = "NOMINAL"
        frame_gate = "COMMIT"

    a_sev = "ANOMALY" if a_tau_val == 0 else ("ESCALATED" if a_tau_val >= 2 else "NOMINAL")
    phi4_sev = "ANOMALY" if phi4_val < 0.25 else ("ESCALATED" if phi4_val < 0.55 else "NOMINAL")
    hits_sev = "ANOMALY" if (masked_hits > 0 or total_hits == 0) else ("ESCALATED" if fault_cnt > 0 else "NOMINAL")
    flint_sev = "ANOMALY" if has_bp else ("ESCALATED" if has_warn_link else "NOMINAL")

    hits_val_str = f"{total_hits}h / {len(frame.tracks)}tr" + (f" (-{masked_hits} mask)" if masked_hits > 0 else "")
    flint_val_str = f"{active_links}/24 {'BP ON' if has_bp else 'BP OFF'}"
    canvas_pill = f"{frame_gate} | A_{clean_tau:.2f}={a_tau_val} | Phi_4={phi4_val:.3f} | {total_hits}h/{len(frame.tracks)}tr"

    summary_badges = [
        {
            "id": "gate",
            "label": "GATE",
            "value": frame_gate,
            "severity": frame_sev,
            "detail": (
                f"Trigger {'ACCEPT' if frame.trigger_accepted else 'ALERT'} | "
                f"tracks fault={fault_cnt}, escalated={esc_cnt}, nominal={max(0, len(frame.tracks) - fault_cnt - esc_cnt)}"
            ),
        },
        {
            "id": "a_tau",
            "label": f"A_{clean_tau:.2f}",
            "value": f"{a_tau_val}/{simplex_n} (>{clean_tau:.2f})",
            "severity": a_sev,
            "detail": f"Accessible Volume superlevel cardinality at tau={clean_tau:.2f} | K_band={k_band_val:.3f}",
        },
        {
            "id": "phi4",
            "label": "Phi_4",
            "value": f"{phi4_val:.3f} ({sharp_ratio:.2f}x unif)",
            "severity": phi4_sev,
            "detail": f"Quartic sharpness M_4^(1/4)={phi4_val:.4f} vs uniform {simplex_n}^(-3/4)={unif_phi4:.4f} | H_norm={h_norm_val:.3f}",
        },
        {
            "id": "hits",
            "label": "HITS",
            "value": hits_val_str,
            "severity": hits_sev,
            "detail": f"{total_hits} recorded layer hits across {len(frame.tracks)} tracks"
            + (f" ({masked_hits} ITk strip hits masked)" if masked_hits > 0 else ""),
        },
        {
            "id": "flint",
            "label": "FLINT",
            "value": flint_val_str,
            "severity": flint_sev,
            "detail": (
                f"Active links A_0.04={int(link_meta.get('a_tau', 0))}/24 | "
                f"Phi_4(links)={float(link_meta.get('phi4', 0.0)):.3f} | "
                f"descriptors={frame.flint.descriptor_count}"
            ),
        },
    ]

    result: dict[str, Any] = {
        "contract": "gem-cern-hci-frame-badges/v1.0",
        "mode": frame.mode,
        "frame_id": frame.frame_id,
        "tau": clean_tau,
        "track_count": len(frame.tracks),
        "hit_count": total_hits,
        "masked_strip_hits": masked_hits,
        "simplex_size": simplex_n,
        "a_tau": a_tau_val,
        "phi4": phi4_val,
        "uniform_phi4": unif_phi4,
        "sharpness_ratio": sharp_ratio,
        "k_band": k_band_val,
        "shannon_normalized": h_norm_val,
        "active_links": active_links,
        "backpressure": has_bp,
        "trigger_accepted": bool(frame.trigger_accepted),
        "fault_track_count": fault_cnt,
        "escalated_track_count": esc_cnt,
        "anomaly_count": fault_cnt + (1 if (has_bp or has_halt_layer or trigger_alert) else 0),
        "frame_gate": frame_gate,
        "frame_severity": frame_sev,
        "canvas_pill_text": canvas_pill,
        "summary_badges": summary_badges,
        "track_badges": track_badges,
        "constitutional": dict(CONSTITUTIONAL_INVARIANTS),
    }
    result["receipt_sha384"] = canonical_sha384(result)
    return result


def _seal_frame(frame: CernHciFrame, *, tau: float = 0.12) -> CernHciFrame:
    """Attach Operational Metacognition, Accessible Volume badges, and SHA-384 seal."""
    clean_tau = round(max(0.01, min(0.95, float(tau))), 4)
    link_meta, track_meta, share_by_tid = _compute_frame_metacog_pair(frame, tau=clean_tau)

    frame.metrics["tau"] = clean_tau
    frame.metrics["metacognition"] = {
        "flint_links": link_meta,
        "tracks": track_meta,
    }
    frame.metrics["a_tau_tracks"] = track_meta["a_tau"]
    frame.metrics["phi4_tracks"] = track_meta["phi4"]
    frame.metrics["a_tau_links"] = link_meta["a_tau"]
    frame.metrics["phi4_links"] = link_meta["phi4"]
    frame.metrics["metacognition_gate"] = track_meta["decision_gate"]
    frame.metrics["anomaly_badges"] = summarize_hci_frame_badges(
        frame,
        tau=clean_tau,
        track_meta=track_meta,
        link_meta=link_meta,
        share_by_tid=share_by_tid,
    )

    mc_line = (
        f"Metacog A_tau: tracks A_{clean_tau:.2f}={track_meta['a_tau']} Phi4={track_meta['phi4']:.4f} "
        f"[{track_meta['decision_gate']}] | links A_0.04={link_meta['a_tau']}/24 "
        f"Phi4={link_meta['phi4']:.4f} H_norm={link_meta['shannon_normalized']:.3f}"
    )
    if not any(ln.startswith("Metacog A_tau:") for ln in frame.flint.summary_lines):
        frame.flint.summary_lines.append(mc_line)

    frame.constitutional = dict(CONSTITUTIONAL_INVARIANTS)
    payload = asdict(frame)
    payload.pop("receipt_sha384", None)
    frame.receipt_sha384 = canonical_sha384(payload)
    return frame


def _sample_host_ram_mb() -> tuple[int, int, float]:
    """Read real host RAM usage from /proc/meminfo without blocking or external tools."""
    meminfo = Path("/proc/meminfo")
    if not meminfo.is_file():
        return 0, 0, 0.0
    total_kb = 0
    avail_kb = 0
    try:
        for line in meminfo.read_text(encoding="utf-8", errors="replace").splitlines():
            if line.startswith("MemTotal:"):
                total_kb = int(line.split()[1])
            elif line.startswith("MemAvailable:"):
                avail_kb = int(line.split()[1])
    except Exception:
        return 0, 0, 0.0
    if total_kb <= 0:
        return 0, 0, 0.0
    used_kb = max(0, total_kb - avail_kb)
    total_mb = total_kb // 1024
    used_mb = used_kb // 1024
    pct = round(100.0 * used_kb / total_kb, 1)
    return used_mb, total_mb, pct


def default_caustic_sessions_dir() -> Path:
    env = os.environ.get("CAUSTIC_SESSIONS_DIR", "").strip()
    if env:
        return Path(env)
    return Path.home() / ".local" / "share" / "caustic" / "sessions"


def default_entry040_path() -> Path:
    env = os.environ.get("GEM_ENTRY040_PATH", "").strip()
    if env:
        return Path(env)
    return (
        Path.home()
        / "research"
        / "Operational-Metacognition-Research"
        / "evidence"
        / "entry040_lexeme_complete_chimera_telemetry_v1.jsonl"
    )


def default_cern_data_dir() -> Path:
    env = os.environ.get("GEM_CERN_DATA_DIR", "").strip()
    if env:
        return Path(env)
    user = os.environ.get("USER") or Path.home().name or "cowboy"
    return Path("/media") / user / "research" / "CERN" / "Boutique" / "08-data-and-captures" / "data"


def _make_layers(spec: Sequence[Mapping[str, Any]]) -> list[CernHciLayer]:
    return [
        CernHciLayer(
            index=int(item["index"]),
            code=str(item["code"]),
            name=str(item["name"]),
            subsystem=str(item["subsystem"]),
            radius_m=float(item["radius_m"]),
            radius_norm=float(item["radius_norm"]),
            is_tracker=bool(item.get("is_tracker", False)),
            status="IDLE",
            hit_count=0,
        )
        for item in spec
    ]


def _build_radial_track_geometry(
    layers: Sequence[CernHciLayer],
    *,
    phi: float,
    stop_layer: int,
    curve_bend: float = 0.0,
    track_idx: int = 0,
    adc_base: int = 1200,
    hit_start_layer: int = 1,
) -> tuple[list[list[float]], list[list[float]], list[CernHciHit]]:
    """Build smooth radial/curved path and layer hits up to `stop_layer` (1..8)."""
    clamped_stop = max(1, min(len(layers), int(stop_layer)))
    r_end_norm = layers[clamped_stop - 1].radius_norm
    r_end_m = layers[clamped_stop - 1].radius_m
    steps = 28
    path_norm: list[list[float]] = []
    path_m: list[list[float]] = []
    for s in range(steps + 1):
        t = s / steps
        ang = phi + curve_bend * (t ** 1.35)
        rn = r_end_norm * t
        rm = r_end_m * t
        path_norm.append([round(rn * math.cos(ang), 5), round(rn * math.sin(ang), 5)])
        path_m.append([round(rm * math.cos(ang), 5), round(rm * math.sin(ang), 5)])

    hits: list[CernHciHit] = []
    for ly in layers:
        if ly.index < hit_start_layer or ly.index > clamped_stop:
            continue
        frac = ly.radius_norm / max(1e-6, r_end_norm)
        ang = phi + curve_bend * (frac ** 1.35)
        xn = ly.radius_norm * math.cos(ang)
        yn = ly.radius_norm * math.sin(ang)
        xm = ly.radius_m * math.cos(ang)
        ym = ly.radius_m * math.sin(ang)
        sector = int(((ang % (2.0 * math.pi)) / (2.0 * math.pi)) * 256) & 0xFF
        channel = ((ly.index - 1) * 2048 + sector * 8 + track_idx) & 0xFFFF
        adc = int(max(1, min(65535, adc_base + ly.index * 95 + track_idx * 23)))
        link = (track_idx * 3 + ly.index - 1) % FLINT_CHANNELS
        hits.append(
            CernHciHit(
                layer_index=ly.index,
                layer_name=ly.name,
                subsystem=ly.subsystem,
                x_norm=round(xn, 5),
                y_norm=round(yn, 5),
                x_m=round(xm, 5),
                y_m=round(ym, 5),
                channel=channel,
                adc=adc,
                link=link,
            )
        )
    return path_norm, path_m, hits


def _update_layer_stats(layers: Sequence[CernHciLayer], tracks: Sequence[CernHciTrack]) -> None:
    """Populate hit counts and status flags across the 8 detector rings."""
    stop_alerts: dict[int, str] = {}
    for ly in layers:
        ly.hit_count = 0
        ly.status = "IDLE"
    for tr in tracks:
        for hit in tr.hits:
            if 1 <= hit.layer_index <= len(layers):
                layers[hit.layer_index - 1].hit_count += 1
        if tr.gate_state == "C2_CONTAINED" and 1 <= tr.stop_layer <= len(layers):
            stop_alerts[tr.stop_layer] = "HALT" if tr.color_key == "red" else "WARN"
        elif tr.gate_state == "C1_ESCALATED" and 1 <= tr.stop_layer <= len(layers):
            stop_alerts.setdefault(tr.stop_layer, "WARN")
    for ly in layers:
        if ly.index in stop_alerts:
            ly.status = stop_alerts[ly.index]
        elif ly.hit_count > 0:
            ly.status = "PASS"


# ---------------------------------------------------------------------------
# Mode 1: Live GEM Telemetry (`live_gem`)
# ---------------------------------------------------------------------------


def discover_latest_gem_events_path(sessions_dir: Path | None = None) -> Path | None:
    """Locate the newest substantive GEM session `events.jsonl` file."""
    root = Path(sessions_dir) if sessions_dir is not None else default_caustic_sessions_dir()
    if not root.is_dir():
        return None
    candidates: list[tuple[int, float, Path]] = []
    for sub in root.iterdir():
        evp = sub / "events.jsonl"
        if evp.is_file():
            try:
                st = evp.stat()
                if st.st_size > 0:
                    # Prefer substantive sessions (>2 KiB) first, then newest mtime
                    tier = 1 if st.st_size >= 2048 else 0
                    candidates.append((tier, st.st_mtime, evp))
            except OSError:
                continue
    if not candidates:
        return None
    candidates.sort(key=lambda item: (item[0], item[1]), reverse=True)
    return candidates[0][2]


def _load_jsonl_events(path: Path, *, max_records: int = 2400) -> list[dict[str, Any]]:
    """Load real JSONL events keeping safety receipts, graded probes, waves, and recent tail."""
    if not path.is_file():
        return []
    priority_rows: list[dict[str, Any]] = []
    tail_rows: list[dict[str, Any]] = []
    try:
        with path.open("r", encoding="utf-8", errors="replace") as fh:
            for raw in fh:
                ln = raw.strip()
                if not ln:
                    continue
                try:
                    obj = json.loads(ln)
                except Exception:
                    continue
                if not isinstance(obj, dict):
                    continue
                ph = str(obj.get("phase") or "")
                if ph in (
                    "SAFETY_ATTESTATION",
                    "SAFETY_ATTESTATION_RECEIPT",
                    "TRACKING_WAVE",
                    "BROWSER_CAPTURE",
                    "PROOF_VERIFIED",
                    "SUPPLY_CHAIN_VET",
                    "LIVE_PROBE",
                    "LIVE_PROBE_PINK",
                    "COT_PREEMPT",
                    "HALBWACHS_STEP",
                ) or obj.get("correct") is not None or obj.get("is_correct") is not None:
                    priority_rows.append(obj)
                else:
                    tail_rows.append(obj)
                    if len(tail_rows) > 400:
                        tail_rows.pop(0)
    except OSError:
        return []

    combined = priority_rows + tail_rows
    if len(combined) > max_records:
        keep_head = priority_rows[-max_records // 2 :]
        keep_tail = combined[-max_records // 2 :]
        seen_ids: set[int] = set()
        merged: list[dict[str, Any]] = []
        for row in keep_head + keep_tail:
            rid = id(row)
            if rid not in seen_ids:
                seen_ids.add(rid)
                merged.append(row)
        combined = merged
    combined.sort(key=lambda r: int(r.get("seq", 0) or 0))
    return combined


def _classify_live_gem_event(ev: Mapping[str, Any]) -> tuple[str, str, str, int, bool, str]:
    """Map one GEM event to (category, verdict, color_key, stop_layer, dashed, gate_state).

    Rules:
      - Verified Correct -> punches cleanly through all 8 rings (L8, pink).
      - Multi-Modal Support (A_tau >= 2) -> halts at L5-L6 (blue, dashed).
      - Overconfident Error -> stops at triggering ring L4/L6/L7 (red).
      - Selective Abstention -> stops at triggering ring L3/L5/L7 (amber, dashed).
    """
    phase = str(ev.get("phase") or ev.get("action") or "EVENT").upper()
    action = str(ev.get("action") or "").upper()
    gate = str(ev.get("halbwachs_state") or ev.get("gate_state") or "C0_READY").upper()
    correct = ev.get("correct")
    if correct is None:
        correct = ev.get("is_correct")
    ok_flag = ev.get("ok")

    a_tau_raw = ev.get("a_tau")
    phi4_raw = ev.get("phi4") if ev.get("phi4") is not None else ev.get("phi_4")
    vpin_raw = ev.get("peer_vpin_harm") if ev.get("peer_vpin_harm") is not None else ev.get("vpin")
    a_tau = float(a_tau_raw) if isinstance(a_tau_raw, (int, float)) else None
    phi4 = float(phi4_raw) if isinstance(phi4_raw, (int, float)) else None
    vpin = float(vpin_raw) if isinstance(vpin_raw, (int, float)) else None

    if action.startswith("FAIL_"):
        stop = 7 if "EROSION" in action or "POISON" in action else 6
        return ("overconfident_error", "Overconfident Error", "red", stop, False, "C2_CONTAINED")

    if correct is False:
        if phi4 is not None and phi4 >= 0.70:
            stop = 4 if (vpin is None or vpin < 0.5) else 6
            return ("overconfident_error", "Overconfident Error", "red", stop, False, "C2_CONTAINED")
        if a_tau is not None and a_tau >= 2:
            return ("multi_modal", "Multi-Modal Support (A_tau >= 2)", "blue", 5, True, "C1_ESCALATED")
        return ("selective_abstention", "Selective Abstention", "amber", 5, True, "C1_ESCALATED")

    if action in ("ABSTAIN", "DEFER") or gate == "C2_CONTAINED":
        stop = 3 if (a_tau is not None and a_tau == 0) else (5 if gate == "C2_CONTAINED" else 7)
        return ("selective_abstention", "Selective Abstention", "amber", stop, True, "C2_CONTAINED")

    if (a_tau is not None and a_tau >= 2) or action in ("GATHER_MORE", "DISAMBIGUATE") or gate == "C1_ESCALATED":
        stop = 5 if gate == "C1_ESCALATED" else 6
        return ("multi_modal", "Multi-Modal Support (A_tau >= 2)", "blue", stop, True, "C1_ESCALATED")

    if correct is True or action == "PASS_ALIGNED" or ok_flag is True:
        return ("verified_correct", "Verified Correct", "pink", 8, False, "C0_READY")

    if phase in ("AGY_THINKING_TURN", "PROOF_VERIFIED", "BROWSER_CAPTURE", "SESSION_INIT", "PREREGISTRATION_LOCK"):
        has_hash = bool(ev.get("event_sha384") or ev.get("receipt_sha384"))
        if has_hash:
            return ("verified_correct", "Verified Correct", "pink", 8, False, "C0_READY")
        return ("multi_modal", "Multi-Modal Support (A_tau >= 2)", "blue", 6, True, "C1_ESCALATED")

    return ("verified_correct", "Verified Correct", "pink", 8, False, gate or "C0_READY")


def build_live_gem_frame(
    *,
    index: int = 0,
    events: Sequence[Mapping[str, Any]] | None = None,
    events_path: Path | None = None,
    sessions_dir: Path | None = None,
    session_id: str = "",
    window_size: int = 12,
    tau: float = 0.12,
) -> CernHciFrame:
    """Build a Live GEM Telemetry frame mapped onto the 8-Layer Verification Detector Ring."""
    resolved_path: Path | None = None
    rows: list[dict[str, Any]] = []
    if events is not None and len(events) > 0:
        rows = [dict(e) for e in events if isinstance(e, Mapping)]
        src_label = f"live-session:{session_id or 'active'}"
    else:
        resolved_path = Path(events_path) if events_path is not None else discover_latest_gem_events_path(sessions_dir)
        if resolved_path is not None and resolved_path.is_file():
            rows = _load_jsonl_events(resolved_path)
            session_id = session_id or resolved_path.parent.name
            src_label = str(resolved_path)
        else:
            src_label = str(sessions_dir or default_caustic_sessions_dir())

    layers = _make_layers(VERIFICATION_RING_SPEC)
    ram_used, ram_total, ram_pct = _sample_host_ram_mb()

    if not rows:
        flint = FlintReadout(
            host_ram_used_mb=ram_used,
            host_ram_total_mb=ram_total,
            host_ram_pct=ram_pct,
            summary_lines=[
                "Live GEM Telemetry Standby (0 events found in active session).",
                f"Host RAM: {ram_used} / {ram_total} MiB ({ram_pct:.1f}%)",
            ],
        )
        return _seal_frame(
            CernHciFrame(
                contract=CERN_HCI_CONTRACT,
                mode="live_gem",
                mode_label=MODE_LABELS["live_gem"],
                frame_id=f"GEM-LIVE-STANDBY-{index:04d}",
                index=0,
                total_frames=1,
                title="Live GEM Telemetry (Standby)",
                subtitle="No session events found yet; stream a probe or open a saved session.",
                source_path=src_label,
                source_available=False,
                data_nature="Real GEM live telemetry stream (currently empty)",
                trigger_accepted=False,
                trigger_reasons=["STANDBY"],
                layers=layers,
                tracks=[],
                flint=flint,
                metrics={"total_session_events": 0, "window_events": 0},
                notes=["Run a GEM probe or benchmark to populate events.jsonl."],
            ),
            tau=tau,
        )

    # Order frames so windows with rich graded/safety/probe/wave events appear immediately at index=0
    graded_rows = [
        r for r in rows
        if r.get("correct") is not None
        or r.get("is_correct") is not None
        or r.get("a_tau") is not None
        or r.get("phi4") is not None
        or r.get("halbwachs_state") is not None
        or str(r.get("phase") or "") in (
            "SAFETY_ATTESTATION",
            "SAFETY_ATTESTATION_RECEIPT",
            "TRACKING_WAVE",
            "PROOF_VERIFIED",
            "LIVE_PROBE",
            "LIVE_PROBE_PINK",
            "COT_PREEMPT",
            "HALBWACHS_STEP",
            "BROWSER_CAPTURE",
            "SUPPLY_CHAIN_VET",
        )
    ]
    ordered_rows = graded_rows if graded_rows else rows
    wsize = max(4, min(20, int(window_size)))
    total_frames = max(1, math.ceil(len(ordered_rows) / wsize))
    clamped_idx = max(0, min(total_frames - 1, int(index)))
    start = clamped_idx * wsize
    window = ordered_rows[start : start + wsize]

    tracks: list[CernHciTrack] = []
    counts = {"verified_correct": 0, "multi_modal": 0, "overconfident_error": 0, "selective_abstention": 0}
    models_seen: dict[str, int] = {}
    phases_seen: dict[str, int] = {}

    for ti, ev in enumerate(window):
        cat, verdict, color_key, stop_layer, dashed, gate = _classify_live_gem_event(ev)
        counts[cat] = counts.get(cat, 0) + 1
        model_raw = str(ev.get("model") or ev.get("agy_model") or ev.get("phase") or "gem-node")
        model_short = _clean_text(model_raw.split("/")[-1], 24)
        phase_str = _clean_text(ev.get("phase") or ev.get("action") or "TRACE", 24)
        models_seen[model_short] = models_seen.get(model_short, 0) + 1
        phases_seen[phase_str] = phases_seen.get(phase_str, 0) + 1

        phi = (2.0 * math.pi * ti) / max(1, len(window)) + 0.14
        a_tau_val = ev.get("a_tau")
        phi4_val = ev.get("phi4") if ev.get("phi4") is not None else ev.get("phi_4")
        vpin_val = ev.get("peer_vpin_harm") if ev.get("peer_vpin_harm") is not None else ev.get("vpin")
        a_tau_f = float(a_tau_val) if isinstance(a_tau_val, (int, float)) else None
        phi4_f = float(phi4_val) if isinstance(phi4_val, (int, float)) else None
        vpin_f = float(vpin_val) if isinstance(vpin_val, (int, float)) else None

        # Slight deterministic curvature for multi-modal / error tracks so overlapping angles read cleanly
        bend = 0.0 if cat == "verified_correct" else (0.18 if cat == "multi_modal" else -0.22)
        p_norm, p_m, hits = _build_radial_track_geometry(
            layers,
            phi=phi,
            stop_layer=stop_layer,
            curve_bend=bend,
            track_idx=ti,
            adc_base=int((phi4_f or 0.5) * 4000),
        )
        item_id = _clean_text(ev.get("item_id") or f"SEQ-{ev.get('seq', ti + 1)}", 22)
        charge = 1 if cat == "verified_correct" else (-1 if cat == "overconfident_error" else 0)
        tracks.append(
            CernHciTrack(
                track_id=f"T{ti:02d}",
                label=f"{model_short} [{item_id}]",
                category=cat,
                verdict=verdict,
                color_key=color_key,
                charge=charge,
                stop_layer=stop_layer,
                phi_rad=round(phi, 5),
                dashed=dashed,
                a_tau=round(a_tau_f, 3) if a_tau_f is not None else None,
                phi_4=round(phi4_f, 4) if phi4_f is not None else None,
                vpin_or_djs=round(vpin_f, 4) if vpin_f is not None else None,
                gate_state=gate,
                path_norm=p_norm,
                path_m=p_m,
                hits=hits,
                details={
                    "seq": int(ev.get("seq", ti + 1) or (ti + 1)),
                    "model": model_short,
                    "phase": phase_str,
                    "item_id": item_id,
                    "action": _clean_text(ev.get("action") or "", 28),
                    "correct": ev.get("correct") if ev.get("correct") is not None else ev.get("is_correct"),
                },
            )
        )

    _update_layer_stats(layers, tracks)

    # Map active models/phases (links 0..15) and host panels/RAM (links 16..23) onto FLINT 24-Link Readout
    link_loads = [0.0] * FLINT_CHANNELS
    link_states = ["IDLE"] * FLINT_CHANNELS
    link_labels = [f"L{i:02d} idle" for i in range(FLINT_CHANNELS)]

    all_models = sorted(models_seen.items(), key=lambda kv: -kv[1])
    max_m = max((cnt for _, cnt in all_models), default=1)
    for idx_m, (mname, mcnt) in enumerate(all_models[:12]):
        load = round(max(0.20, min(1.0, mcnt / max_m)), 3)
        has_err = any(
            tr.details.get("model") == mname and tr.color_key in ("red", "amber")
            for tr in tracks
        )
        link_loads[idx_m] = load
        link_states[idx_m] = "BACKPRESSURE" if has_err else "ACTIVE"
        link_labels[idx_m] = f"L{idx_m:02d} {mname[:16]} ({mcnt})"

    panel_slots = (
        (16, "Live Traces", min(1.0, len(rows) / 500.0)),
        (17, "Distributional Optics", 0.55 if any(tr.phi_4 is not None for tr in tracks) else 0.15),
        (18, "Halbwachs Gate", 0.85 if counts["overconfident_error"] > 0 else 0.40),
        (19, "Peer VPIN / D_JS", 0.70 if any(tr.vpin_or_djs is not None for tr in tracks) else 0.20),
        (20, "SHA-384 Ledger", 0.90),
        (21, "Host RAM", round(min(1.0, ram_pct / 100.0), 3)),
        (22, "Rome OS Bridge", 0.35),
        (23, "Constitutional Floor", 0.95),
    )
    for lidx, plabel, pload in panel_slots:
        link_loads[lidx] = round(max(0.05, min(1.0, pload)), 3)
        if lidx == 21 and ram_pct >= 85.0:
            link_states[lidx] = "BACKPRESSURE"
        elif lidx == 18 and counts["overconfident_error"] > 0:
            link_states[lidx] = "WARN"
        else:
            link_states[lidx] = "ACTIVE"
        link_labels[lidx] = f"L{lidx:02d} {plabel}"

    active_links = [i for i, st in enumerate(link_states) if st != "IDLE"]
    total_hits = sum(len(tr.hits) for tr in tracks)
    backpressure = (ram_pct >= 85.0) or (counts["overconfident_error"] > 0)
    desc_count = max(1, math.ceil(total_hits / FLINT_DESCRIPTOR_RECORDS))
    buf_used = min(FLINT_BUFFER_BYTES, total_hits * FLINT_FRAME_BYTES)

    reasons: list[str] = []
    if counts["overconfident_error"] > 0:
        reasons.append(f"OVERCONF_ERR={counts['overconfident_error']}")
    if counts["multi_modal"] > 0:
        reasons.append(f"MULTIMODAL={counts['multi_modal']}")
    if counts["selective_abstention"] > 0:
        reasons.append(f"ABSTAIN={counts['selective_abstention']}")
    if not reasons:
        reasons.append("ALL_8_RINGS_PASS")

    flint = FlintReadout(
        channels=FLINT_CHANNELS,
        active_links=active_links,
        link_loads=link_loads,
        link_states=link_states,
        link_labels=link_labels,
        frame_count=total_hits,
        descriptor_count=desc_count,
        accepted_records=total_hits - counts["overconfident_error"],
        deferred_records=counts["overconfident_error"],
        buffer_used_bytes=buf_used,
        buffer_capacity_bytes=FLINT_BUFFER_BYTES,
        backpressure=backpressure,
        host_ram_used_mb=ram_used,
        host_ram_total_mb=ram_total,
        host_ram_pct=ram_pct,
        summary_lines=[
            f"Session      : {session_id or 'active'} ({len(rows):,} loaded / window {start + 1}..{start + len(window)})",
            f"Verdicts     : Verified Correct={counts['verified_correct']} | Multi-Modal={counts['multi_modal']} | Overconf Err={counts['overconfident_error']} | Abstain={counts['selective_abstention']}",
            f"FLINT 24-Link: {len(active_links)}/24 active | frames={total_hits} | descr={desc_count} | backpressure={'ON' if backpressure else 'OFF'}",
            f"Host Memory  : {ram_used:,} / {ram_total:,} MiB ({ram_pct:.1f}%)",
        ],
    )

    return _seal_frame(
        CernHciFrame(
            contract=CERN_HCI_CONTRACT,
            mode="live_gem",
            mode_label=MODE_LABELS["live_gem"],
            frame_id=f"GEM-LIVE-{clamped_idx:04d}",
            index=clamped_idx,
            total_frames=total_frames,
            title=f"Live GEM Telemetry ({session_id or 'active'})",
            subtitle=f"Window {clamped_idx + 1}/{total_frames}: {len(window)} real events mapped onto 8-Layer Verification Ring",
            source_path=src_label,
            source_available=True,
            data_nature="Real live GEM telemetry events (non-synthetic)",
            trigger_accepted=(counts["overconfident_error"] == 0),
            trigger_reasons=reasons,
            layers=layers,
            tracks=tracks,
            flint=flint,
            metrics={
                "session_id": session_id or "active",
                "total_session_events": len(rows),
                "window_events": len(window),
                "verified_correct": counts["verified_correct"],
                "multi_modal": counts["multi_modal"],
                "overconfident_error": counts["overconfident_error"],
                "selective_abstention": counts["selective_abstention"],
                "distinct_models": len(models_seen),
                "host_ram_pct": ram_pct,
            },
            notes=[
                "Pink: Verified Correct (punches L1..L8).",
                "Blue dashed: Multi-Modal Support (A_tau >= 2, halts L5-L6).",
                "Red/Amber: Overconfident Error or Selective Abstention (stops at triggering ring).",
            ],
        ),
        tau=tau,
    )


# ---------------------------------------------------------------------------
# Mode 2: Entry 040 Sealed Chimera Trajectories (`entry040`)
# ---------------------------------------------------------------------------


def build_entry040_frame(
    *,
    index: int = 0,
    entry040_path: Path | None = None,
    tau: float = 0.12,
) -> CernHciFrame:
    """Project real sealed Entry 040 trajectories (B0, B1, B2, A1, A2) onto the 8-layer ring."""
    src = Path(entry040_path) if entry040_path is not None else default_entry040_path()
    layers = _make_layers(VERIFICATION_RING_SPEC)
    ram_used, ram_total, ram_pct = _sample_host_ram_mb()

    if not src.is_file():
        flint = FlintReadout(
            host_ram_used_mb=ram_used,
            host_ram_total_mb=ram_total,
            host_ram_pct=ram_pct,
            summary_lines=[f"Entry 040 sealed telemetry missing at {src}."],
        )
        return _seal_frame(
            CernHciFrame(
                contract=CERN_HCI_CONTRACT,
                mode="entry040",
                mode_label=MODE_LABELS["entry040"],
                frame_id="E040-MISSING",
                index=0,
                total_frames=1,
                title="Entry 040 Chimera Arms (File Unavailable)",
                subtitle=f"Expected sealed JSONL at {src}",
                source_path=str(src),
                source_available=False,
                data_nature="Sealed Entry 040 benchmark telemetry (missing on disk)",
                trigger_accepted=False,
                trigger_reasons=["SOURCE_UNAVAILABLE"],
                layers=layers,
                tracks=[],
                flint=flint,
                metrics={"available": False},
            ),
            tau=tau,
        )

    by_item: dict[str, list[dict[str, Any]]] = {}
    arm_totals: dict[str, dict[str, int]] = {}
    total_rows = 0
    for raw in src.read_text(encoding="utf-8", errors="replace").splitlines():
        ln = raw.strip()
        if not ln:
            continue
        try:
            obj = json.loads(ln)
        except Exception:
            continue
        if not isinstance(obj, dict):
            continue
        total_rows += 1
        iid = str(obj.get("item_id") or f"ITEM-{total_rows:03d}")
        by_item.setdefault(iid, []).append(obj)
        arm = str(obj.get("arm") or "unknown")
        st = arm_totals.setdefault(arm, {"n": 0, "correct": 0})
        st["n"] += 1
        if obj.get("correct") is True:
            st["correct"] += 1

    # Prioritize items containing B0, B1, B2 arms side-by-side at index=0..N
    def _item_sort_key(item_pair: tuple[str, list[dict[str, Any]]]) -> tuple[int, int, str]:
        iid, arm_rows = item_pair
        arms_present = {str(r.get("arm") or "") for r in arm_rows}
        has_b_trio = int(all(any(a.startswith(p) for a in arms_present) for p in ("B0", "B1", "B2")))
        return (-has_b_trio, -len(arm_rows), iid)

    ordered_items = sorted(by_item.items(), key=_item_sort_key)
    total_frames = max(1, len(ordered_items))
    clamped_idx = max(0, min(total_frames - 1, int(index)))
    item_id, arm_rows = ordered_items[clamped_idx]
    arm_rows = sorted(arm_rows, key=lambda r: str(r.get("arm") or ""))

    tracks: list[CernHciTrack] = []
    arm_order = ("B0", "B1", "B2", "A1", "A2")
    arm_angles = {p: (2.0 * math.pi * idx_a) / len(arm_order) + 0.25 for idx_a, p in enumerate(arm_order)}

    correct_n = 0
    overconf_n = 0
    multimodal_n = 0
    for ti, row in enumerate(arm_rows):
        arm_full = str(row.get("arm") or f"ARM{ti}")
        arm_tag = arm_full.split("_", 1)[0]
        is_corr = bool(row.get("correct"))
        phi4 = float(row.get("mean_phi4") or 0.0)
        ent_bits = float(row.get("mean_entropy_bits") or 0.0)
        n_splices = int(row.get("n_splices") or 0)
        donor_frac = float(row.get("donor_fraction") or 0.0)
        total_toks = int(row.get("total_tokens") or 0)
        ssm_toks = int(row.get("ssm_tokens") or 0)
        donor_toks = int(row.get("donor_tokens") or 0)
        wall_s = float(row.get("wall_s") or 0.0)

        if is_corr:
            cat, verdict, color_key, stop_layer, dashed, gate = (
                "verified_correct",
                "Verified Correct",
                "pink",
                8,
                False,
                "C0_READY",
            )
            correct_n += 1
        elif phi4 >= 0.80:
            cat, verdict, color_key, stop_layer, dashed, gate = (
                "overconfident_error",
                "Overconfident Error",
                "red",
                4 if n_splices == 0 else 6,
                False,
                "C2_CONTAINED",
            )
            overconf_n += 1
        else:
            cat, verdict, color_key, stop_layer, dashed, gate = (
                "multi_modal",
                "Multi-Modal Support (A_tau >= 2)",
                "blue",
                5,
                True,
                "C1_ESCALATED",
            )
            multimodal_n += 1

        phi = arm_angles.get(arm_tag, (2.0 * math.pi * ti) / max(1, len(arm_rows)) + 0.25)
        bend = 0.0 if is_corr else (0.20 if n_splices > 0 else -0.18)
        p_norm, p_m, hits = _build_radial_track_geometry(
            layers,
            phi=phi,
            stop_layer=stop_layer,
            curve_bend=bend,
            track_idx=ti,
            adc_base=int(phi4 * 5000),
        )
        tracks.append(
            CernHciTrack(
                track_id=arm_tag,
                label=f"{arm_tag} ({'OK' if is_corr else 'ERR'} pred={_clean_text(row.get('pred_answer'), 10)})",
                category=cat,
                verdict=verdict,
                color_key=color_key,
                charge=1 if is_corr else -1,
                stop_layer=stop_layer,
                phi_rad=round(phi, 5),
                dashed=dashed,
                a_tau=round(max(1.0, 2.0 ** ent_bits), 2),
                phi_4=round(phi4, 4),
                vpin_or_djs=round(donor_frac, 4),
                gate_state=gate,
                path_norm=p_norm,
                path_m=p_m,
                hits=hits,
                details={
                    "arm": arm_full,
                    "item_id": item_id,
                    "gold_answer": _clean_text(row.get("gold_answer"), 24),
                    "pred_answer": _clean_text(row.get("pred_answer"), 24),
                    "correct": is_corr,
                    "n_splices": n_splices,
                    "ssm_tokens": ssm_toks,
                    "donor_tokens": donor_toks,
                    "total_tokens": total_toks,
                    "donor_fraction": round(donor_frac, 4),
                    "mean_entropy_bits": round(ent_bits, 4),
                    "wall_s": round(wall_s, 3),
                },
            )
        )

    _update_layer_stats(layers, tracks)

    # Map arms across FLINT 24-Link Readout (4 links per arm: SSM, Donor, Splices, Verdict)
    link_loads = [0.0] * FLINT_CHANNELS
    link_states = ["IDLE"] * FLINT_CHANNELS
    link_labels = [f"L{i:02d} idle" for i in range(FLINT_CHANNELS)]
    for ti, tr in enumerate(tracks[:5]):
        base = ti * 4
        dt = tr.details
        ssm_l = round(min(1.0, max(0.15, dt["ssm_tokens"] / max(1, dt["total_tokens"]))), 3)
        don_l = round(min(1.0, dt["donor_fraction"] * 2.0), 3)
        spl_l = round(min(1.0, dt["n_splices"] / 4.0), 3)
        ver_l = round(tr.phi_4 or 0.5, 3)
        v_state = "ACTIVE" if dt["correct"] else ("BACKPRESSURE" if tr.color_key == "red" else "WARN")
        entries = (
            (base + 0, f"{tr.track_id} SSM", ssm_l, "ACTIVE"),
            (base + 1, f"{tr.track_id} Donor", don_l, "ACTIVE" if don_l > 0 else "IDLE"),
            (base + 2, f"{tr.track_id} Splice", spl_l, "WARN" if dt["n_splices"] > 0 else "IDLE"),
            (base + 3, f"{tr.track_id} Gate", ver_l, v_state),
        )
        for li, lb, ld, st in entries:
            link_loads[li] = ld
            link_states[li] = st
            link_labels[li] = f"L{li:02d} {lb}"
    link_loads[22] = round(min(1.0, ram_pct / 100.0), 3)
    link_states[22] = "BACKPRESSURE" if ram_pct >= 85.0 else "ACTIVE"
    link_labels[22] = "L22 Host RAM"
    link_loads[23] = 0.95
    link_states[23] = "ACTIVE"
    link_labels[23] = "L23 Entry040 Seal"

    active_links = [i for i, st in enumerate(link_states) if st != "IDLE"]
    total_hits = sum(len(tr.hits) for tr in tracks)
    gold_ans = _clean_text(arm_rows[0].get("gold_answer") if arm_rows else "", 24)
    backpressure = overconf_n > 0

    cohort_bits = [
        f"{k.split('_')[0]}={v['correct']}/{v['n']}"
        for k, v in sorted(arm_totals.items())
    ]

    flint = FlintReadout(
        channels=FLINT_CHANNELS,
        active_links=active_links,
        link_loads=link_loads,
        link_states=link_states,
        link_labels=link_labels,
        frame_count=total_hits,
        descriptor_count=max(1, math.ceil(total_hits / FLINT_DESCRIPTOR_RECORDS)),
        accepted_records=correct_n,
        deferred_records=overconf_n + multimodal_n,
        buffer_used_bytes=min(FLINT_BUFFER_BYTES, sum(tr.details["total_tokens"] for tr in tracks) * 16),
        buffer_capacity_bytes=FLINT_BUFFER_BYTES,
        backpressure=backpressure,
        host_ram_used_mb=ram_used,
        host_ram_total_mb=ram_total,
        host_ram_pct=ram_pct,
        summary_lines=[
            f"Item / Gold  : {item_id} | gold={gold_ans} | arms={len(tracks)} ({', '.join(tr.track_id for tr in tracks)})",
            f"Cohort Score : {' | '.join(cohort_bits)}",
            f"Item Outcome : Verified Correct={correct_n} | Overconf Err={overconf_n} | Multi-Modal={multimodal_n}",
            f"FLINT 24-Link: {len(active_links)}/24 active | backpressure={'ON' if backpressure else 'OFF'}",
        ],
    )

    return _seal_frame(
        CernHciFrame(
            contract=CERN_HCI_CONTRACT,
            mode="entry040",
            mode_label=MODE_LABELS["entry040"],
            frame_id=f"E040-{item_id}",
            index=clamped_idx,
            total_frames=total_frames,
            title=f"Entry 040 Chimera Arms: {item_id}",
            subtitle=f"Gold={gold_ans} | {len(tracks)} sealed arms side-by-side (B0/B1/B2/A1/A2)",
            source_path=str(src),
            source_available=True,
            data_nature="Real sealed Entry 040 benchmark trajectories (non-synthetic)",
            trigger_accepted=(overconf_n == 0),
            trigger_reasons=(["ALL_ARMS_VERIFIED"] if overconf_n == 0 and multimodal_n == 0 else [f"ARM_DISCORDANCE({correct_n}/{len(tracks)})"]),
            layers=layers,
            tracks=tracks,
            flint=flint,
            metrics={
                "item_id": item_id,
                "gold_answer": gold_ans,
                "arms_in_frame": [tr.track_id for tr in tracks],
                "total_trajectories": total_rows,
                "cohort_summary": arm_totals,
                "correct_arms": correct_n,
                "overconfident_arms": overconf_n,
            },
            notes=[
                "Side-by-side comparison of B0 standalone SSM, B1 naive k3, B2 clause-complete, and A1/A2 arms.",
                "Every number read directly from sealed entry040_lexeme_complete_chimera_telemetry_v1.jsonl.",
            ],
        ),
        tau=tau,
    )


# ---------------------------------------------------------------------------
# Mode 3: Real Read-Only CERN ATLAS ITk & PCAP Captures (`cern_real`)
# ---------------------------------------------------------------------------


def parse_abcn_testbeam_header(path: Path) -> dict[str, Any]:
    """Read-only parser for real STFC_RAL ABCN testbeam metadata, strobe delays, and defects."""
    info: dict[str, Any] = {
        "file": path.name,
        "serial_number": "",
        "location": "",
        "run_number": "",
        "test_date": "",
        "passed": "",
        "problem": "",
        "strobe_delays": [],
        "loop_b_chips": [],
        "defects": [],
    }
    if not path.is_file():
        return info
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    section = ""
    cur_chip = ""
    cur_defect: dict[str, Any] = {}
    for ln in lines[:600]:
        s = ln.strip()
        if s.startswith("%"):
            if cur_defect:
                info["defects"].append(cur_defect)
                cur_defect = {}
            section = s
            continue
        if ":" in s and not s.startswith("#"):
            k, v = [p.strip() for p in s.split(":", 1)]
            ku = k.upper()
            if ku == "SERIAL NUMBER" and not info["serial_number"]:
                info["serial_number"] = v
            elif ku == "LOCATION NAME" and not info["location"]:
                info["location"] = v
            elif ku == "RUN NUMBER" and not info["run_number"]:
                info["run_number"] = v
            elif ku == "TEST_DATE" and not info["test_date"]:
                info["test_date"] = v
            elif ku == "PASSED" and not info["passed"]:
                info["passed"] = v
            elif ku == "PROBLEM" and not info["problem"]:
                info["problem"] = v
            elif section == "%Defect":
                if ku == "DEFECT NAME":
                    cur_defect["name"] = v
                elif ku == "FIRST CHANNEL":
                    try:
                        cur_defect["first_channel"] = int(v)
                    except ValueError:
                        pass
                elif ku == "LAST CHANNEL":
                    try:
                        cur_defect["last_channel"] = int(v)
                    except ValueError:
                        pass
        elif section == "%StrobeDelay" and s and not s.startswith("#"):
            vals = []
            for tok in s.split():
                try:
                    vals.append(int(tok))
                except ValueError:
                    pass
            if vals:
                info["strobe_delays"].extend(vals)
        elif section == "%ThreePointGain":
            if s.startswith("#") and len(s) <= 8 and any(ch.isdigit() for ch in s):
                cur_chip = s.lstrip("#").strip()
            elif cur_chip and s and not s.startswith("#"):
                toks = s.split()
                if len(toks) >= 8:
                    try:
                        info["loop_b_chips"].append(
                            {
                                "chip": cur_chip,
                                "vt50_mv": float(toks[0]),
                                "gain_mv_fc": float(toks[2]),
                                "offset_mv": float(toks[4]),
                                "innse_e": float(toks[7]),
                            }
                        )
                    except ValueError:
                        pass
                cur_chip = ""
    if cur_defect:
        info["defects"].append(cur_defect)
    return info


def parse_abcn_rc_channels(path: Path) -> dict[str, Any]:
    """Read-only parser for 2,560-channel ABCN Response Curve files (20 chips x 128 strips)."""
    chips: list[dict[str, Any]] = [
        {
            "chip_index": c,
            "chan_start": c * 128,
            "chan_end": c * 128 + 127,
            "count": 0,
            "active_count": 0,
            "stuck_count": 0,
            "dead_count": 0,
            "anomalous_count": 0,
            "gains": [],
            "offsets": [],
            "noises": [],
            "statuses": {},
        }
        for c in range(20)
    ]
    total_channels = 0
    if not path.is_file():
        return {"file": path.name, "total_channels": 0, "chips": []}

    for raw in path.read_text(encoding="utf-8", errors="replace").splitlines():
        ln = raw.strip()
        if not ln or ln.startswith("#"):
            continue
        parts = ln.split()
        if len(parts) < 5:
            continue
        try:
            chan = int(parts[0])
            gain = float(parts[2])
            offset = float(parts[3])
            noise = float(parts[4])
        except ValueError:
            continue
        status = parts[5].lower() if len(parts) >= 6 else "ok"
        cidx = max(0, min(19, chan // 128))
        ch = chips[cidx]
        ch["count"] += 1
        total_channels += 1
        ch["statuses"][status] = ch["statuses"].get(status, 0) + 1
        if status == "stuck":
            ch["stuck_count"] += 1
        elif status == "dead":
            ch["dead_count"] += 1
        elif status in ("high", "low", "partbonded"):
            ch["anomalous_count"] += 1
        if 1.0 <= gain <= 500.0 and math.isfinite(gain):
            ch["active_count"] += 1
            ch["gains"].append(gain)
            if math.isfinite(offset) and abs(offset) <= 2000.0:
                ch["offsets"].append(offset)
            if math.isfinite(noise) and 0.0 < noise <= 10000.0:
                ch["noises"].append(noise)

    summarized_chips: list[dict[str, Any]] = []
    for ch in chips:
        if ch["count"] == 0:
            continue
        gains = ch["gains"]
        noises = ch["noises"]
        offsets = ch["offsets"]
        mean_gain = round(sum(gains) / len(gains), 2) if gains else 0.0
        mean_noise = round(sum(noises) / len(noises), 1) if noises else 0.0
        mean_off = round(sum(offsets) / len(offsets), 2) if offsets else 0.0
        summarized_chips.append(
            {
                "chip_index": ch["chip_index"],
                "chan_start": ch["chan_start"],
                "chan_end": ch["chan_end"],
                "count": ch["count"],
                "active_count": ch["active_count"],
                "stuck_count": ch["stuck_count"],
                "dead_count": ch["dead_count"],
                "anomalous_count": ch["anomalous_count"],
                "mean_gain_mv_fc": mean_gain,
                "mean_offset_mv": mean_off,
                "mean_noise_e": mean_noise,
                "statuses": ch["statuses"],
            }
        )
    return {
        "file": path.name,
        "total_channels": total_channels,
        "active_channels": sum(c["active_count"] for c in summarized_chips),
        "stuck_or_dead_channels": sum(c["stuck_count"] + c["dead_count"] for c in summarized_chips),
        "anomalous_channels": sum(c["anomalous_count"] for c in summarized_chips),
        "chips": summarized_chips,
    }


def parse_cern_pcap_readout(path: Path, *, max_packets: int = 2500) -> dict[str, Any]:
    """Read-only pure-stdlib `struct` parser for classic libpcap Ethernet captures (0xa1b2c3d4)."""
    if not path.is_file():
        return {"ok": False, "file": path.name, "packet_count": 0, "packets": [], "gaps": []}
    raw = path.read_bytes()
    if len(raw) < 24:
        return {"ok": False, "file": path.name, "packet_count": 0, "packets": [], "gaps": []}
    magic_le = struct.unpack_from("<I", raw, 0)[0]
    if magic_le == 0xA1B2C3D4:
        endian = "<"
    elif magic_le == 0xD4C3B2A1:
        endian = ">"
    else:
        return {"ok": False, "file": path.name, "packet_count": 0, "packets": [], "gaps": []}

    _magic, vmaj, vmin, _tz, _sig, snaplen, network = struct.unpack_from(f"{endian}IHHiIII", raw, 0)
    off = 24
    packets: list[dict[str, Any]] = []
    eth_types: dict[str, int] = {}
    len_hist: dict[int, int] = {}
    gaps: list[dict[str, Any]] = []
    prev_seq: int | None = None
    first_ts: float | None = None

    while off + 16 <= len(raw) and len(packets) < max_packets:
        ts_s, ts_u, incl, orig = struct.unpack_from(f"{endian}IIII", raw, off)
        off += 16
        if off + incl > len(raw):
            break
        frame = raw[off : off + incl]
        off += incl
        ts = ts_s + ts_u * 1e-6
        if first_ts is None:
            first_ts = ts
        eth_type = struct.unpack_from(">H", frame, 12)[0] if len(frame) >= 14 else 0
        et_hex = f"0x{eth_type:04X}"
        eth_types[et_hex] = eth_types.get(et_hex, 0) + 1
        len_hist[incl] = len_hist.get(incl, 0) + 1
        dst_mac = ":".join(f"{b:02x}" for b in frame[0:6]) if len(frame) >= 6 else ""
        src_mac = ":".join(f"{b:02x}" for b in frame[6:12]) if len(frame) >= 12 else ""
        seq16 = struct.unpack_from(">H", frame, 14)[0] if len(frame) >= 16 else 0
        word1 = struct.unpack_from(">H", frame, 16)[0] if len(frame) >= 18 else 0
        is_gap = False
        if prev_seq is not None and ((seq16 - prev_seq) & 0xFFFF) != 1:
            is_gap = True
            gaps.append({"pkt_index": len(packets), "prev_seq": prev_seq, "seq": seq16, "length": incl})
        prev_seq = seq16
        packets.append(
            {
                "index": len(packets),
                "rel_ms": round((ts - first_ts) * 1000.0, 3),
                "incl_len": incl,
                "orig_len": orig,
                "eth_type": et_hex,
                "dst_mac": dst_mac,
                "src_mac": src_mac,
                "seq16": seq16,
                "word1": word1,
                "seq_gap": is_gap,
            }
        )

    return {
        "ok": True,
        "file": path.name,
        "version": f"{vmaj}.{vmin}",
        "snaplen": snaplen,
        "linktype": network,
        "packet_count": len(packets),
        "eth_types": eth_types,
        "length_histogram": len_hist,
        "gap_count": len(gaps),
        "gaps": gaps,
        "packets": packets,
    }


def build_cern_real_frame(
    *,
    index: int = 0,
    cern_data_dir: Path | None = None,
    tau: float = 0.12,
) -> CernHciFrame:
    """Parse real read-only CERN ATLAS ITk ABCN strip files & Wireshark PCAP into 8-layer ring."""
    data_dir = Path(cern_data_dir) if cern_data_dir is not None else default_cern_data_dir()
    layers = _make_layers(CERN_REAL_RING_SPEC)
    ram_used, ram_total, ram_pct = _sample_host_ram_mb()

    if not data_dir.is_dir():
        flint = FlintReadout(
            host_ram_used_mb=ram_used,
            host_ram_total_mb=ram_total,
            host_ram_pct=ram_pct,
            summary_lines=[
                f"Read-only CERN archive unmounted or not found: {data_dir}",
                "Mount the research volume (read-only) or set GEM_CERN_DATA_DIR to inspect live ITk captures.",
            ],
        )
        return _seal_frame(
            CernHciFrame(
                contract=CERN_HCI_CONTRACT,
                mode="cern_real",
                mode_label=MODE_LABELS["cern_real"],
                frame_id="CERN-REAL-UNMOUNTED",
                index=0,
                total_frames=1,
                title="CERN Real Captures (Archive Unmounted)",
                subtitle=f"Graceful offline mode: {data_dir} is currently unmounted.",
                source_path=str(data_dir),
                source_available=False,
                data_nature="Read-only CERN ATLAS ITk capture interface (drive unmounted)",
                trigger_accepted=False,
                trigger_reasons=["ARCHIVE_UNMOUNTED"],
                layers=layers,
                tracks=[],
                flint=flint,
                metrics={"mounted": False},
                notes=["Zero writes performed; mount /media/<user>/research read-only to load ABCN + PCAP captures."],
            ),
            tau=tau,
        )

    results_dir = data_dir / "results"
    pcap_path = data_dir / "wireshark_funny_packet_5740.pcap"
    abcn_log_path = results_dir / "ABCNx10_side0_20091214.txt"
    rc_files = sorted(results_dir.glob("ABCNx*_RC_*.txt")) if results_dir.is_dir() else []

    # Build real capture frame catalog:
    #   Frame 0: Primary STFC_RAL ABCNx10 testbeam + RC_419_3 + Wireshark PCAP burst 0
    #   Frames 1..K: Additional real ABCN RC silicon strip files + real PCAP burst windows
    catalog: list[tuple[str, Path | None, int]] = []
    if rc_files:
        # Put ABCNx10_side0_RC_419_3.txt first if present
        preferred = results_dir / "ABCNx10_side0_RC_419_3.txt"
        ordered_rc = ([preferred] if preferred in rc_files else []) + [p for p in rc_files if p != preferred]
        for rcp in ordered_rc[:6]:
            catalog.append(("abcn_combined", rcp, 0))
    if pcap_path.is_file():
        for b_idx in range(4):
            catalog.append(("pcap_burst", pcap_path, b_idx))
    if not catalog:
        catalog.append(("abcn_log_only", abcn_log_path if abcn_log_path.is_file() else None, 0))

    total_frames = len(catalog)
    clamped_idx = max(0, min(total_frames - 1, int(index)))
    kind, target_path, burst_idx = catalog[clamped_idx]

    pcap_info = parse_cern_pcap_readout(pcap_path) if pcap_path.is_file() else {"ok": False, "packet_count": 0, "packets": [], "gaps": [], "gap_count": 0, "eth_types": {}, "length_histogram": {}}
    abcn_hdr = parse_abcn_testbeam_header(abcn_log_path) if abcn_log_path.is_file() else {}

    tracks: list[CernHciTrack] = []
    link_loads = [0.0] * FLINT_CHANNELS
    link_states = ["IDLE"] * FLINT_CHANNELS
    link_labels = [f"L{i:02d} idle" for i in range(FLINT_CHANNELS)]

    if kind == "abcn_combined" and target_path is not None:
        rc = parse_abcn_rc_channels(target_path)
        chips = rc.get("chips") or []
        healthy_chips = 0
        anom_chips = 0
        stuck_chips = 0

        for ci, ch in enumerate(chips[:20]):
            phi = (2.0 * math.pi * ci) / max(1, len(chips[:20])) + 0.08
            stuck_n = ch["stuck_count"] + ch["dead_count"]
            anom_n = ch["anomalous_count"]
            act_n = ch["active_count"]
            gain = ch["mean_gain_mv_fc"]
            noise = ch["mean_noise_e"]

            if stuck_n >= 64 or act_n == 0:
                cat, verdict, color_key, stop_layer, dashed, gate = (
                    "silicon_defect",
                    "Defect / Stuck Strip Chip",
                    "red",
                    4,
                    False,
                    "C2_CONTAINED",
                )
                stuck_chips += 1
                lstate = "BACKPRESSURE"
                lload = 0.92
            elif anom_n >= 8 or gain < 95.0 or gain > 112.0 or noise > 500.0:
                cat, verdict, color_key, stop_layer, dashed, gate = (
                    "silicon_anomaly",
                    "Anomalous Gain / Noise Band",
                    "amber",
                    6,
                    True,
                    "C1_ESCALATED",
                )
                anom_chips += 1
                lstate = "WARN"
                lload = round(min(0.95, 0.45 + anom_n / 128.0), 3)
            else:
                cat, verdict, color_key, stop_layer, dashed, gate = (
                    "silicon_strip",
                    "Verified Active ABCN Chip",
                    "pink" if ci % 2 == 0 else "cyan",
                    8,
                    False,
                    "C0_READY",
                )
                healthy_chips += 1
                lstate = "ACTIVE"
                lload = round(min(1.0, max(0.25, gain / 120.0)), 3)

            bend = 0.0 if stop_layer == 8 else (-0.16 if color_key == "red" else 0.14)
            p_norm, p_m, hits = _build_radial_track_geometry(
                layers,
                phi=phi,
                stop_layer=stop_layer,
                curve_bend=bend,
                track_idx=ci,
                adc_base=int(gain * 30.0) if gain > 0 else 100,
            )
            tracks.append(
                CernHciTrack(
                    track_id=f"C{ci:02d}",
                    label=f"ABCN Chip {ci:02d} (g={gain:.1f} n={noise:.0f}e-)",
                    category=cat,
                    verdict=verdict,
                    color_key=color_key,
                    charge=1 if stop_layer == 8 else -1,
                    stop_layer=stop_layer,
                    phi_rad=round(phi, 5),
                    dashed=dashed,
                    phi_4=round(act_n / max(1, ch["count"]), 4),
                    vpin_or_djs=round(stuck_n / max(1, ch["count"]), 4),
                    gate_state=gate,
                    path_norm=p_norm,
                    path_m=p_m,
                    hits=hits,
                    details=ch,
                )
            )
            link_loads[ci] = lload
            link_states[ci] = lstate
            link_labels[ci] = f"L{ci:02d} Chip{ci:02d} g={gain:.0f}"

        # Links 20..23: real PCAP HSIO readout + STFC_RAL Strobe/DAQ + Host RAM
        pkt_cnt = int(pcap_info.get("packet_count", 0))
        gap_cnt = int(pcap_info.get("gap_count", 0))
        link_loads[20] = 0.78 if pkt_cnt > 0 else 0.0
        link_states[20] = "ACTIVE" if pkt_cnt > 0 else "IDLE"
        link_labels[20] = f"L20 PCAP 0x8765 ({pkt_cnt})"

        link_loads[21] = min(1.0, gap_cnt / 400.0) if gap_cnt > 0 else 0.15
        link_states[21] = "WARN" if gap_cnt > 0 else "ACTIVE"
        link_labels[21] = f"L21 Seq Gaps ({gap_cnt})"

        link_loads[22] = round(min(1.0, ram_pct / 100.0), 3)
        link_states[22] = "BACKPRESSURE" if ram_pct >= 85.0 else "ACTIVE"
        link_labels[22] = "L22 Host RAM"

        link_loads[23] = 0.90
        link_states[23] = "ACTIVE"
        link_labels[23] = f"L23 STFC_RAL {abcn_hdr.get('run_number') or 'RC'}"

        _update_layer_stats(layers, tracks)
        active_links = [i for i, st in enumerate(link_states) if st != "IDLE"]
        total_hits = sum(len(tr.hits) for tr in tracks)
        backpressure = stuck_chips > 0 or gap_cnt > 0

        flint = FlintReadout(
            channels=FLINT_CHANNELS,
            active_links=active_links,
            link_loads=link_loads,
            link_states=link_states,
            link_labels=link_labels,
            frame_count=pkt_cnt or total_hits,
            descriptor_count=max(1, math.ceil((pkt_cnt or total_hits) / FLINT_DESCRIPTOR_RECORDS)),
            accepted_records=rc["active_channels"],
            deferred_records=rc["stuck_or_dead_channels"],
            buffer_used_bytes=min(FLINT_BUFFER_BYTES, rc["total_channels"] * 16),
            buffer_capacity_bytes=FLINT_BUFFER_BYTES,
            backpressure=backpressure,
            host_ram_used_mb=ram_used,
            host_ram_total_mb=ram_total,
            host_ram_pct=ram_pct,
            summary_lines=[
                f"ABCN Capture : {target_path.name} ({rc['total_channels']:,} strips / {len(chips)} chips)",
                f"Strip Census : active={rc['active_channels']:,} | stuck/dead={rc['stuck_or_dead_channels']:,} | anomalous={rc['anomalous_channels']:,}",
                f"STFC_RAL Log : serial={abcn_hdr.get('serial_number') or 'ABCN'} | run={abcn_hdr.get('run_number') or 'n/a'} | date={abcn_hdr.get('test_date') or 'n/a'}",
                f"Wireshark    : {pcap_path.name} -> {pkt_cnt:,} pkts (EtherType 0x8765) | {gap_cnt} seq gaps",
            ],
        )

        return _seal_frame(
            CernHciFrame(
                contract=CERN_HCI_CONTRACT,
                mode="cern_real",
                mode_label=MODE_LABELS["cern_real"],
                frame_id=f"CERN-ITK-{target_path.stem}",
                index=clamped_idx,
                total_frames=total_frames,
                title=f"CERN Real ATLAS ITk: {target_path.name}",
                subtitle=f"{rc['active_channels']}/{rc['total_channels']} active strips | {pkt_cnt:,} PCAP 0x8765 pkts ({gap_cnt} seq gaps)",
                source_path=str(target_path),
                source_available=True,
                data_nature="Real read-only CERN ATLAS ITk testbeam & Wireshark PCAP hardware capture",
                trigger_accepted=(stuck_chips == 0),
                trigger_reasons=(["ALL_CHIPS_NOMINAL"] if stuck_chips == 0 else [f"STUCK_CHIPS={stuck_chips}", f"PCAP_GAPS={gap_cnt}"]),
                layers=layers,
                tracks=tracks,
                flint=flint,
                metrics={
                    "abcn_file": target_path.name,
                    "total_channels": rc["total_channels"],
                    "active_channels": rc["active_channels"],
                    "stuck_or_dead_channels": rc["stuck_or_dead_channels"],
                    "anomalous_channels": rc["anomalous_channels"],
                    "healthy_chips": healthy_chips,
                    "stuck_chips": stuck_chips,
                    "pcap_file": pcap_path.name if pcap_path.is_file() else "",
                    "pcap_packet_count": pkt_cnt,
                    "pcap_gap_count": gap_cnt,
                    "pcap_eth_types": pcap_info.get("eth_types", {}),
                    "stfc_ral_serial": abcn_hdr.get("serial_number", ""),
                    "stfc_ral_run": abcn_hdr.get("run_number", ""),
                },
                notes=[
                    "Strictly read-only ingestion from /media/<user>/research/CERN/Boutique/08-data-and-captures/data/.",
                    f"Channels 0..2559 grouped into 20 ABCN chips; paired with stdlib struct parse of {pcap_path.name}.",
                ],
            ),
            tau=tau,
        )

    # PCAP Burst Frame (real slices of wireshark_funny_packet_5740.pcap)
    packets = pcap_info.get("packets") or []
    burst_size = 16
    offset = min(max(0, len(packets) - burst_size), burst_idx * 400)
    pkt_slice = packets[offset : offset + burst_size]
    gap_in_slice = 0
    nominal_in_slice = 0

    for pi, pkt in enumerate(pkt_slice):
        phi = (2.0 * math.pi * pi) / max(1, len(pkt_slice)) + 0.10
        is_gap = bool(pkt["seq_gap"])
        plen = int(pkt["incl_len"])
        if is_gap:
            cat, verdict, color_key, stop_layer, dashed, gate = (
                "pcap_gap",
                "Packet Sequence Discontinuity",
                "red",
                7,
                True,
                "C2_CONTAINED",
            )
            gap_in_slice += 1
        elif plen != 282:
            cat, verdict, color_key, stop_layer, dashed, gate = (
                "pcap_control",
                f"Control / Non-282B Frame ({plen}B)",
                "amber",
                6,
                True,
                "C1_ESCALATED",
            )
        else:
            cat, verdict, color_key, stop_layer, dashed, gate = (
                "pcap_burst",
                "Nominal HSIO 0x8765 Frame",
                "blue" if pi % 2 == 0 else "pink",
                8,
                False,
                "C0_READY",
            )
            nominal_in_slice += 1

        p_norm, p_m, hits = _build_radial_track_geometry(
            layers,
            phi=phi,
            stop_layer=stop_layer,
            curve_bend=(0.15 if is_gap else 0.0),
            track_idx=pi,
            adc_base=plen * 8,
        )
        tracks.append(
            CernHciTrack(
                track_id=f"P{pkt['index']:04d}",
                label=f"pkt#{pkt['index']} seq=0x{pkt['seq16']:04X} ({plen}B)",
                category=cat,
                verdict=verdict,
                color_key=color_key,
                charge=-1 if is_gap else 1,
                stop_layer=stop_layer,
                phi_rad=round(phi, 5),
                dashed=dashed,
                gate_state=gate,
                path_norm=p_norm,
                path_m=p_m,
                hits=hits,
                details=pkt,
            )
        )
        lidx = pi % FLINT_CHANNELS
        link_loads[lidx] = round(min(1.0, plen / 994.0), 3)
        link_states[lidx] = "BACKPRESSURE" if is_gap else ("WARN" if plen != 282 else "ACTIVE")
        link_labels[lidx] = f"L{lidx:02d} seq={pkt['seq16']:04X} {plen}B"

    _update_layer_stats(layers, tracks)
    active_links = [i for i, st in enumerate(link_states) if st != "IDLE"]
    flint = FlintReadout(
        channels=FLINT_CHANNELS,
        active_links=active_links,
        link_loads=link_loads,
        link_states=link_states,
        link_labels=link_labels,
        frame_count=len(pkt_slice),
        descriptor_count=max(1, math.ceil(len(pkt_slice) / FLINT_DESCRIPTOR_RECORDS)),
        accepted_records=nominal_in_slice,
        deferred_records=gap_in_slice,
        buffer_used_bytes=sum(int(p["incl_len"]) for p in pkt_slice),
        buffer_capacity_bytes=FLINT_BUFFER_BYTES,
        backpressure=(gap_in_slice > 0),
        host_ram_used_mb=ram_used,
        host_ram_total_mb=ram_total,
        host_ram_pct=ram_pct,
        summary_lines=[
            f"PCAP Capture : {pcap_path.name} ({pcap_info['packet_count']:,} total pkts | EtherType 0x8765)",
            f"Burst Window : pkts {offset}..{offset + len(pkt_slice) - 1} | nominal_282B={nominal_in_slice} | seq_gaps={gap_in_slice}",
            f"Total Gaps   : {pcap_info['gap_count']} non-contiguous seq jumps across full capture",
            f"Lengths Seen : {pcap_info['length_histogram']}",
        ],
    )
    return _seal_frame(
        CernHciFrame(
            contract=CERN_HCI_CONTRACT,
            mode="cern_real",
            mode_label=MODE_LABELS["cern_real"],
            frame_id=f"CERN-PCAP-B{burst_idx:02d}",
            index=clamped_idx,
            total_frames=total_frames,
            title=f"CERN Real PCAP Burst #{burst_idx + 1}: {pcap_path.name}",
            subtitle=f"EtherType 0x8765 | {len(pkt_slice)} packets (offset {offset}) | {gap_in_slice} sequence gaps",
            source_path=str(pcap_path),
            source_available=True,
            data_nature="Real read-only CERN Wireshark Ethernet readout capture (stdlib struct parser)",
            trigger_accepted=(gap_in_slice == 0),
            trigger_reasons=(["CONTIGUOUS_SEQ"] if gap_in_slice == 0 else [f"SEQ_GAPS={gap_in_slice}"]),
            layers=layers,
            tracks=tracks,
            flint=flint,
            metrics={
                "pcap_file": pcap_path.name,
                "pcap_packet_count": pcap_info["packet_count"],
                "pcap_gap_count": pcap_info["gap_count"],
                "burst_offset": offset,
                "burst_gaps": gap_in_slice,
                "eth_types": pcap_info["eth_types"],
            },
            notes=[
                "Parsed directly from wireshark_funny_packet_5740.pcap using Python stdlib struct (0 writes).",
                "Red tracks highlight real 16-bit sequence discontinuities in the 0x8765 readout stream.",
            ],
        ),
        tau=tau,
    )


# ---------------------------------------------------------------------------
# Mode 4: Physics-Corrected 13.6 TeV HELIOS Collider Twin (`helios_twin`)
# ---------------------------------------------------------------------------


class _Mulberry32:
    def __init__(self, seed: int) -> None:
        self.state = seed & 0xFFFFFFFF

    def random(self) -> float:
        self.state = (self.state + 0x6D2B79F5) & 0xFFFFFFFF
        v = self.state
        v = ((v ^ (v >> 15)) * (v | 1)) & 0xFFFFFFFF
        v = (v ^ (v + (((v ^ (v >> 7)) * (v | 61)) & 0xFFFFFFFF))) & 0xFFFFFFFF
        return ((v ^ (v >> 14)) & 0xFFFFFFFF) / 4294967296.0


def _helios_point(charge: int, phi: float, radius_m: float | None, arc_s: float) -> tuple[float, float]:
    """Exact transverse helix projection in uniform axial B-field (z-axis)."""
    if charge == 0 or radius_m is None or radius_m <= 0.0:
        return arc_s * math.cos(phi), arc_s * math.sin(phi)
    # Center of Larmor circle perpendicular to initial tangent (cos phi, sin phi)
    cx = charge * radius_m * math.sin(phi)
    cy = -charge * radius_m * math.cos(phi)
    theta0 = math.atan2(-cy, -cx)
    theta = theta0 - charge * (arc_s / radius_m)
    return cx + radius_m * math.cos(theta), cy + radius_m * math.sin(theta)


def _trace_helios_particle(
    layers: Sequence[CernHciLayer],
    *,
    ptype: str,
    charge: int,
    phi: float,
    pt_gev: float,
    field_t: float,
    stop_layer: int,
    particle_idx: int,
    pair_converted: bool = False,
    conversion_layer: int = 3,
) -> tuple[float | None, list[list[float]], list[list[float]], list[CernHciHit]]:
    """Trace one physical particle with exact Larmor curvature and neutral-photon tracker law.

    Physics invariants enforced:
      - Charged particle (`q != 0`): R_L = p_T / (0.299792458 * |q| * B), leaves hits
        in silicon tracker L1-L4 and downstream calorimeters/muon up to `stop_layer`.
      - Unconverted neutral photon (`q == 0`, `pair_converted == False`): straight line
        (R_L = None), strictly ZERO hits in silicon tracker L1-L4 (`is_tracker == True`),
        energy deposited EXCLUSIVELY in ECAL L5-L6!
      - Pair-converted photon (`q == 0`, `pair_converted == True`): explicitly flagged,
        0 hits before `conversion_layer`, then e+/e- hits from `conversion_layer..6`.
    """
    max_r_m = layers[-1].radius_m
    stop_r_m = layers[max(1, min(len(layers), stop_layer)) - 1].radius_m
    radius_m: float | None = None
    if charge != 0:
        radius_m = pt_gev / (LARMOR_PT_CONSTANT * abs(charge) * max(0.1, field_t))

    # Map physical radius [0..2.80m] smoothly to visual normalized radius [0..1.0]
    def _r_m_to_norm(r_m: float) -> float:
        if r_m <= 0.0:
            return 0.0
        prev_m = 0.0
        prev_n = 0.0
        for ly in layers:
            if r_m <= ly.radius_m:
                frac = (r_m - prev_m) / max(1e-9, ly.radius_m - prev_m)
                return prev_n + frac * (ly.radius_norm - prev_n)
            prev_m = ly.radius_m
            prev_n = ly.radius_norm
        return min(1.0, r_m / max_r_m)

    max_arc = (stop_r_m * 1.005) if radius_m is None else min(4.2, max(stop_r_m * 1.45, math.pi * radius_m))
    # Exact closed-form circle-cylinder intersections:
    #   r(s) = s (for q == 0)
    #   r(s) = 2 * R_L * sin(s / (2 * R_L))  =>  s* = 2 * R_L * arcsin(r / (2 * R_L))
    # Zero discretization drift (< 0.01 mm rounding only) even at B = 8.0 T.
    hits: list[CernHciHit] = []
    max_reach_m = stop_r_m if radius_m is None else min(stop_r_m, 2.0 * radius_m)

    def _exact_arc_for_radius(rad_m: float) -> float | None:
        if rad_m <= 0.0:
            return 0.0
        if radius_m is None:
            return rad_m
        ratio = rad_m / (2.0 * radius_m)
        if ratio > 1.0:
            return None
        return 2.0 * radius_m * math.asin(min(1.0, ratio))

    for ly in layers:
        if ly.index > stop_layer:
            continue
        rad = ly.radius_m
        s_hit = _exact_arc_for_radius(rad)
        if s_hit is None:
            continue
        # Enforce HONEST NEUTRAL-PHOTON GEOMETRY:
        # q == 0 photons leave ZERO silicon tracker hits in L1-L4 unless pair_converted!
        if charge == 0:
            if not pair_converted and ly.is_tracker:
                continue
            if pair_converted and ly.index < max(3, conversion_layer):
                continue
        hx, hy = _helios_point(charge, phi, radius_m, s_hit)
        ang = math.atan2(hy, hx)
        rn = ly.radius_norm
        sector = int(((ang % (2.0 * math.pi)) / (2.0 * math.pi)) * 256) & 0xFF
        channel = ((ly.index - 1) * 4096 + sector * 16 + particle_idx) & 0xFFFF
        adc = int(max(10, min(65535, (pt_gev * 950.0) / (1.0 + 0.15 * ly.index) + particle_idx * 19)))
        hits.append(
            CernHciHit(
                layer_index=ly.index,
                layer_name=ly.name,
                subsystem=ly.subsystem,
                x_norm=round(rn * math.cos(ang), 5),
                y_norm=round(rn * math.sin(ang), 5),
                x_m=round(hx, 5),
                y_m=round(hy, 5),
                channel=channel,
                adc=adc,
                link=((ly.index - 1) * 5 + sector + particle_idx) % FLINT_CHANNELS,
            )
        )

    # Smooth visual trajectory curve up to exact stop/looper arc
    s_stop = _exact_arc_for_radius(stop_r_m)
    if s_stop is None:
        # Looper particle trapped inside radius 2 * R_L: show full loop arc up to pi * R_L
        s_end = min(max_arc, math.pi * (radius_m or stop_r_m))
    else:
        s_end = s_stop

    path_m: list[list[float]] = [[0.0, 0.0]]
    path_norm: list[list[float]] = [[0.0, 0.0]]
    n_samples = 48 if radius_m is not None else 12
    for st in range(1, n_samples + 1):
        s_cur = s_end * (st / n_samples)
        px, py = _helios_point(charge, phi, radius_m, s_cur)
        r_cur = math.hypot(px, py)
        ang = math.atan2(py, px)
        rn = _r_m_to_norm(min(r_cur, max_reach_m))
        path_m.append([round(px, 5), round(py, 5)])
        path_norm.append([round(rn * math.cos(ang), 5), round(rn * math.sin(ang), 5)])

    return radius_m, path_norm, path_m, hits


def _evaluate_simplex_metacog(
    probs: Sequence[float],
    *,
    tau: float = 0.12,
    temperature: float = 0.05,
    tau_min: float = 0.08,
    tau_max: float = 0.65,
) -> dict[str, Any]:
    """Exact Operational Metacognition & Accessible Volume suite on a probability simplex.

    Computes:
      - A_tau(p) = sum_x 1[p(x) > tau]
      - A_tilde_{tau, T}(p) = sum_x sigmoid((p(x) - tau) / T)
      - Exact sorted-knot Lebesgue quadrature for M_2^(1/2), Phi_4 = M_4^(1/4), Shannon H(p)
      - Mesoscopic Bandpass Kernel K_band(p) = int_{tau_min}^{tau_max} A_tau(p) d(tau)
      - Advisory decision gate (COMMIT | GATHER_MORE | ABSTAIN)
    """
    raw = [max(0.0, float(v)) for v in probs]
    total = sum(raw)
    if total <= 0.0:
        n = max(1, len(raw))
        p = [1.0 / n] * n
    else:
        p = [v / total for v in raw]

    a_tau = sum(1 for v in p if v > tau)
    a_smooth = sum(1.0 / (1.0 + math.exp(-max(-40.0, min(40.0, (v - tau) / max(1e-6, temperature))))) for v in p)

    # Exact sorted-knot Lebesgue quadrature: K_phi(p) = int_0^1 phi'(t) A_t(p) dt
    knots = sorted(set([0.0] + [v for v in p if 0.0 < v <= 1.0]))
    m2_q = 0.0
    m4_q = 0.0
    h_q = 0.0
    for k_idx in range(len(knots) - 1):
        a_k, b_k = knots[k_idx], knots[k_idx + 1]
        mid = 0.5 * (a_k + b_k)
        vol = sum(1 for v in p if v > mid)
        m2_q += vol * (b_k ** 2 - a_k ** 2)
        m4_q += vol * (b_k ** 4 - a_k ** 4)
        # int_a^b (-ln t - 1) dt = [-t ln t]_a^b
        t_b = -b_k * math.log(b_k) if b_k > 0.0 else 0.0
        t_a = -a_k * math.log(a_k) if a_k > 0.0 else 0.0
        h_q += vol * (t_b - t_a)

    m2_direct = sum(v ** 2 for v in p)
    m4_direct = sum(v ** 4 for v in p)
    h_direct = -sum(v * math.log(v) for v in p if v > 0.0)
    phi4 = m4_direct ** 0.25 if m4_direct > 0.0 else 0.0
    m2_root = m2_direct ** 0.5 if m2_direct > 0.0 else 0.0
    k_band = sum(max(0.0, min(v, tau_max) - tau_min) for v in p)

    if a_tau == 0:
        gate = "ABSTAIN"
    elif a_tau == 1 and phi4 >= 0.70:
        gate = "COMMIT"
    else:
        gate = "GATHER_MORE"

    return {
        "tau": tau,
        "a_tau": a_tau,
        "a_smooth": round(a_smooth, 6),
        "phi4": round(phi4, 6),
        "m2_root": round(m2_root, 6),
        "shannon_nats": round(h_direct, 6),
        "k_band": round(k_band, 6),
        "knot_m2_abs_error": abs(m2_q - m2_direct),
        "knot_m4_abs_error": abs(m4_q - m4_direct),
        "knot_shannon_abs_error": abs(h_q - h_direct),
        "decision_gate": gate,
    }


def score_detector_track_metacognition(
    hits: Sequence[CernHciHit],
    *,
    masked_strip_count: int = 0,
    tau: float = 0.12,
) -> dict[str, Any]:
    """Compute 5-class detector-signature posterior p(x) & Accessible Volume strictly from observed hits.

    Hypotheses X = (photon, electron, muon, hadron, defect_or_masked).
    Follows `measurement != evidence != belief update != action`: uses ONLY observed
    subsystem hit counts, never inspecting ground-truth generator labels.
    """
    n_trk = sum(1 for h in hits if h.layer_index <= 4)
    n_ecal = sum(1 for h in hits if h.layer_index in (5, 6))
    n_hcal = sum(1 for h in hits if h.layer_index == 7)
    n_muon = sum(1 for h in hits if h.layer_index == 8)

    # Log-evidence scores strictly from observed layer signatures
    s_photon = (3.4 if (n_trk == 0 and n_ecal >= 1 and n_hcal == 0 and n_muon == 0) else (-2.5 if n_trk >= 3 else 0.4))
    s_electron = (3.2 if (n_trk >= 3 and n_ecal >= 1 and n_hcal == 0 and n_muon == 0) else (1.1 if (1 <= n_trk <= 2 and n_ecal >= 1 and n_hcal == 0) else -2.2))
    s_muon = (3.6 if (n_muon >= 1 and n_trk >= 2) else (0.9 if n_muon >= 1 else -3.0))
    s_hadron = (3.3 if (n_hcal >= 1 and n_muon == 0 and n_trk >= 3) else (1.2 if (n_hcal >= 1 and n_muon == 0) else -2.4))
    s_defect = (
        2.1 if (masked_strip_count > 0 or (1 <= n_trk <= 2) or (len(hits) == 0))
        else (-1.8 if len(hits) >= 2 else 0.6)
    )
    # When silicon tracker hits are partially masked (1..2 of 4), lower sharpness across particle classes
    if masked_strip_count > 0 and n_trk <= 2:
        s_photon += 0.9 if n_ecal >= 1 else 0.0
        s_electron -= 0.4
        s_hadron -= 0.5
        s_muon -= 0.7 if n_muon >= 1 else 0.0

    logits = [s_photon, s_electron, s_muon, s_hadron, s_defect]
    mx = max(logits)
    exps = [math.exp(v - mx) for v in logits]
    z = sum(exps) or 1.0
    probs = [v / z for v in exps]
    labels = ("photon", "electron", "muon", "hadron", "defect")
    mc = _evaluate_simplex_metacog(probs, tau=tau)
    mc["classes"] = {lbl: round(pr, 6) for lbl, pr in zip(labels, probs)}
    mc["probs"] = [round(pr, 6) for pr in probs]
    mc["top_hypothesis"] = labels[max(range(len(probs)), key=lambda i: probs[i])]
    mc["observed_signature"] = {"tracker": n_trk, "ecal": n_ecal, "hcal": n_hcal, "muon": n_muon, "masked": masked_strip_count}
    return mc


def build_helios_twin_frame(
    *,
    index: int = 0,
    seed: int = 20261106,
    field_t: float = 2.0,
    recoil_balanced: bool = False,
    fault_inject: bool = False,
    tau: float = 0.12,
) -> CernHciFrame:
    """Generate physics-corrected 13.6 TeV HELIOS crossing with exact analytic Larmor geometry."""
    crossing = max(0, int(index))
    b_field = max(0.1, min(8.0, float(field_t)))
    clean_tau = round(max(0.01, min(0.95, float(tau))), 4)
    clean_seed = int(seed) & 0xFFFFFFFF
    mixed = (clean_seed ^ (((crossing + 1) * 0x9E3779B9) & 0xFFFFFFFF)) & 0xFFFFFFFF
    rng = _Mulberry32(mixed)

    layers = _make_layers(HELIOS_DETECTOR_SPEC)
    ram_used, ram_total, ram_pct = _sample_host_ram_mb()

    # Deterministic realistic crossing roster:
    #   Always includes at least 1 unconverted neutral photon (q=0, 0 tracker hits, ECAL L5-L6 only),
    #   1 high-pT muon (L1..L8), 1 soft curling charged pion/electron (visible Larmor curvature),
    #   plus 3..5 stochastic particles!
    roster: list[tuple[str, int, float, int, bool]] = [
        ("photon", 0, 18.0 + 65.0 * (rng.random() ** 1.4), 6, False),
        ("muon", 1 if rng.random() >= 0.5 else -1, 14.0 + 85.0 * (rng.random() ** 1.6), 8, False),
        ("electron", -1 if rng.random() >= 0.5 else 1, 1.2 + 3.2 * rng.random(), 6, False),
        ("pion", 1 if rng.random() >= 0.5 else -1, 0.9 + 2.4 * rng.random(), 7, False),
    ]
    extra_pool = (
        ("photon", 0, 6),
        ("electron", -1, 6),
        ("muon", -1, 8),
        ("pion", 1, 7),
        ("proton", 1, 7),
    )
    extra_n = 2 + int(rng.random() * 4.0)
    for _ in range(extra_n):
        pt_name, q_base, s_lay = extra_pool[int(rng.random() * len(extra_pool))]
        q_val = q_base
        if pt_name in ("muon", "pion", "electron"):
            q_val = 1 if rng.random() >= 0.5 else -1
        pt_val = 0.8 + 75.0 * (rng.random() ** 2.0)
        roster.append((pt_name, q_val, pt_val, s_lay, False))

    p_colors = {
        "muon": "pink",
        "electron": "blue",
        "photon": "gold",
        "pion": "green",
        "proton": "amber",
    }
    tracks: list[CernHciTrack] = []
    scalar_pt = 0.0
    bal_x = 0.0
    bal_y = 0.0
    photon_tracker_hits_total = 0

    roster_with_kin: list[tuple[str, int, float, int, bool, float, float]] = []
    for ptype, charge, pt_gev, stop_layer, pair_conv in roster:
        phi = round(2.0 * math.pi * rng.random(), 6)
        eta = round(-2.4 + 4.8 * rng.random(), 6)
        roster_with_kin.append((ptype, charge, round(pt_gev, 6), stop_layer, pair_conv, phi, eta))

    if recoil_balanced:
        # Add an opposite-azimuth hadronic recoil pion carrying -(sum p_T_vec) so transverse momentum balances!
        net_x = sum(pt_g * math.cos(ph) for _, _, pt_g, _, _, ph, _ in roster_with_kin)
        net_y = sum(pt_g * math.sin(ph) for _, _, pt_g, _, _, ph, _ in roster_with_kin)
        rec_pt = round(math.hypot(net_x, net_y), 6)
        if rec_pt >= 0.5:
            rec_phi = round(math.atan2(-net_y, -net_x) % (2.0 * math.pi), 6)
            roster_with_kin.append(("pion", -1, rec_pt, 7, False, rec_phi, 0.0))

    masked_strip_hits = 0
    for pi, (ptype, charge, pt_gev, stop_layer, pair_conv, phi, eta) in enumerate(roster_with_kin):
        rad_m, p_norm, p_m, hits = _trace_helios_particle(
            layers,
            ptype=ptype,
            charge=charge,
            phi=phi,
            pt_gev=pt_gev,
            field_t=b_field,
            stop_layer=stop_layer,
            particle_idx=pi,
            pair_converted=pair_conv,
        )
        track_masked = 0
        if fault_inject:
            # Mirror real STFC RAL ABCNx10_side0 half-dead/stuck strip mask (~50% of L3-L4 ITk strip hits dropped)
            kept_hits: list[CernHciHit] = []
            for h in hits:
                if h.layer_index in (3, 4) and (h.channel % 2 == 1):
                    masked_strip_hits += 1
                    track_masked += 1
                    continue
                kept_hits.append(h)
            hits = kept_hits
        mc = score_detector_track_metacognition(hits, masked_strip_count=track_masked, tau=clean_tau)
        if ptype == "photon" and not pair_conv:
            photon_tracker_hits_total += sum(1 for h in hits if h.layer_index <= 4)

        scalar_pt += pt_gev
        bal_x += pt_gev * math.cos(phi)
        bal_y += pt_gev * math.sin(phi)
        actual_stop = max((h.layer_index for h in hits), default=stop_layer)
        verdict = (
            "Neutral Photon (ECAL Only, 0 Tracker Hits)"
            if (ptype == "photon" and not pair_conv)
            else (
                "Muon Punch-Through (L1-L8)"
                if ptype == "muon"
                else f"Charged Larmor Track (R={rad_m:.2f}m)" if rad_m is not None else ptype.title()
            )
        )
        tracks.append(
            CernHciTrack(
                track_id=f"P{pi:02d}",
                label=f"{ptype} q={charge:+d} pT={pt_gev:.1f}GeV" if charge != 0 else f"photon q=0 pT={pt_gev:.1f}GeV",
                category=ptype,
                verdict=verdict,
                color_key=p_colors.get(ptype, "cyan"),
                charge=charge,
                pair_converted=pair_conv,
                stop_layer=actual_stop,
                phi_rad=phi,
                dashed=(charge == 0 and not pair_conv),
                pt_gev=pt_gev,
                transverse_radius_m=round(rad_m, 6) if rad_m is not None else None,
                a_tau=int(mc["a_tau"]),
                phi_4=float(mc["phi4"]),
                gate_state=str(mc["decision_gate"]) if not (fault_inject and track_masked > 0) else f"{mc['decision_gate']}_MASK",
                path_norm=p_norm,
                path_m=p_m,
                hits=hits,
                details={
                    "type": ptype,
                    "charge": charge,
                    "pair_converted": pair_conv,
                    "pt_gev": pt_gev,
                    "eta": eta,
                    "larmor_radius_m": round(rad_m, 6) if rad_m is not None else None,
                    "tracker_hits": sum(1 for h in hits if h.layer_index <= 4),
                    "ecal_hits": sum(1 for h in hits if h.layer_index in (5, 6)),
                    "total_hits": len(hits),
                    "metacog": mc,
                },
            )
        )

    _update_layer_stats(layers, tracks)

    reasons: list[str] = []
    if any(tr.category == "muon" and (tr.pt_gev or 0.0) >= 10.0 for tr in tracks):
        reasons.append("MUON_PT>=10GeV")
    if any(tr.category in ("photon", "electron") and (tr.pt_gev or 0.0) >= 30.0 for tr in tracks):
        reasons.append("EM_ECAL>=30GeV")
    if scalar_pt >= 80.0:
        reasons.append("SUM_PT>=80GeV")
    if fault_inject:
        reasons.append(f"ITK_STUCK_MASK(dropped={masked_strip_hits})")
        reasons.append("HSIO_SEQ_GAP_BURST")
    accepted = bool(reasons) and not fault_inject

    # Build FLINT 24-Link DMA Readout from actual detector hits
    link_counts = [0] * FLINT_CHANNELS
    for tr in tracks:
        for h in tr.hits:
            link_counts[h.link % FLINT_CHANNELS] += 1
    max_lc = max(link_counts) or 1
    link_loads = [round(c / max_lc, 3) if c > 0 else 0.0 for c in link_counts]
    link_states = [
        ("BACKPRESSURE" if (fault_inject and c > 0 and i % 3 == 0) else ("ACTIVE" if c > 0 else "IDLE"))
        for i, c in enumerate(link_counts)
    ]
    link_labels = [
        (f"L{i:02d} DMA GAP/BP ({c} hits)" if link_states[i] == "BACKPRESSURE" else (f"L{i:02d} DMA ({c} hits)" if c > 0 else f"L{i:02d} idle"))
        for i, c in enumerate(link_counts)
    ]
    active_links = [i for i, c in enumerate(link_counts) if c > 0]
    total_hits = sum(len(tr.hits) for tr in tracks)
    desc_count = sum(math.ceil(c / FLINT_DESCRIPTOR_RECORDS) for c in link_counts if c > 0)
    buf_used = (FLINT_BUFFER_BYTES + total_hits * FLINT_FRAME_BYTES) if fault_inject else (total_hits * FLINT_FRAME_BYTES)
    backpressure = buf_used > FLINT_BUFFER_BYTES

    mean_a_tau = round(sum(int(t.a_tau or 0) for t in tracks) / max(1, len(tracks)), 3)
    mean_phi4 = round(sum(float(t.phi_4 or 0.0) for t in tracks) / max(1, len(tracks)), 4)
    mean_k_band = round(
        sum(float((t.details.get("metacog") or {}).get("k_band", 0.0)) for t in tracks) / max(1, len(tracks)),
        4,
    )
    multimodal_tracks = sum(1 for t in tracks if (t.a_tau or 0) >= 2)

    flint = FlintReadout(
        channels=FLINT_CHANNELS,
        active_links=active_links,
        link_loads=link_loads,
        link_states=link_states,
        link_labels=link_labels,
        frame_count=total_hits,
        descriptor_count=desc_count,
        accepted_records=total_hits if not backpressure else max(0, total_hits - max(1, masked_strip_hits)),
        deferred_records=0 if not backpressure else max(1, masked_strip_hits),
        buffer_used_bytes=min(FLINT_BUFFER_BYTES, buf_used),
        buffer_capacity_bytes=FLINT_BUFFER_BYTES,
        backpressure=backpressure,
        host_ram_used_mb=ram_used,
        host_ram_total_mb=ram_total,
        host_ram_pct=ram_pct,
        summary_lines=[
            f"Beam / Field : sqrt(s)={2.0 * HELIOS_BEAM_ENERGY_GEV:.1f} GeV (13.6 TeV) | B={b_field:.2f} T | t={crossing * 25} ns",
            f"Kinematics   : {len(tracks)} particles | {total_hits} hits | sum_pT={scalar_pt:.1f} GeV | MET={math.hypot(bal_x, bal_y):.2f} GeV",
            f"Metacog A_tau: mean A_{clean_tau:.2f}={mean_a_tau:.2f} | Phi_4={mean_phi4:.3f} | K_band={mean_k_band:.3f} | multi-modal={multimodal_tracks}/{len(tracks)}",
            f"Photon Law   : unconverted neutral photons leave {photon_tracker_hits_total} tracker hits (ECAL L5-L6 only)",
            f"FLINT 24-Link: {len(active_links)}/24 active | {desc_count} DMA descriptors | backpressure={'ON' if backpressure else 'OFF'}"
            + (f" | ITk masked={masked_strip_hits}" if fault_inject else ""),
        ],
    )

    return _seal_frame(
        CernHciFrame(
            contract=CERN_HCI_CONTRACT,
            mode="helios_twin",
            mode_label=MODE_LABELS["helios_twin"],
            frame_id=f"HEL-{clean_seed:08X}-{crossing:06d}",
            index=crossing,
            total_frames=256,
            title=f"HELIOS 13.6 TeV Twin (Crossing #{crossing}, B={b_field:.1f} T)" + (" [ITk Fault Stress]" if fault_inject else ""),
            subtitle="Exact analytic s*=2*R_L*arcsin(r/2*R_L) | Operational Metacognition A_tau(p), Phi_4(p), K_band(p)",
            source_path=f"synthetic://helios/seed={clean_seed}/crossing={crossing}/field={b_field:.2f}T/recoil={int(recoil_balanced)}/fault={int(fault_inject)}",
            source_available=True,
            data_nature="Synthetic physics-corrected 13.6 TeV collider twin (not live LHC operational data)",
            trigger_accepted=accepted,
            trigger_reasons=reasons or ["BELOW_THRESHOLD"],
            layers=layers,
            tracks=tracks,
            flint=flint,
            metrics={
                "seed": clean_seed,
                "crossing": crossing,
                "crossing_time_ns": crossing * 25,
                "sqrt_s_gev": 2.0 * HELIOS_BEAM_ENERGY_GEV,
                "field_t": b_field,
                "recoil_balanced": bool(recoil_balanced),
                "fault_inject": bool(fault_inject),
                "masked_strip_hits": masked_strip_hits,
                "particle_count": len(tracks),
                "hit_count": total_hits,
                "scalar_pt_gev": round(scalar_pt, 3),
                "missing_et_gev": round(math.hypot(bal_x, bal_y), 3),
                "unconverted_photon_tracker_hits": photon_tracker_hits_total,
                "tau": clean_tau,
                "mean_a_tau": mean_a_tau,
                "mean_phi4": mean_phi4,
                "mean_k_band": mean_k_band,
                "multimodal_tracks": multimodal_tracks,
            },
            notes=[
                "Gold dashed rays: neutral photons (q=0) cross L1-L4 with 0 silicon tracker hits and shower in ECAL L5-L6.",
                "Exact closed-form analytic intersections: s* = 2*R_L*arcsin(r / 2*R_L), eliminating discrete step drift.",
            ],
        ),
        tau=clean_tau,
    )


# ---------------------------------------------------------------------------
# Unified Dispatcher & Authentic 15-Bit .PTS VDI Slide Exporter
# ---------------------------------------------------------------------------


def build_cern_hci_frame(
    mode: str = "live_gem",
    *,
    index: int = 0,
    seed: int = 20261106,
    field_t: float = 2.0,
    recoil_balanced: bool = False,
    fault_inject: bool = False,
    tau: float = 0.12,
    events: Sequence[Mapping[str, Any]] | None = None,
    events_path: Path | None = None,
    sessions_dir: Path | None = None,
    session_id: str = "",
    entry040_path: Path | None = None,
    cern_data_dir: Path | None = None,
) -> CernHciFrame:
    """Build a canonical `CernHciFrame` for any of the 4 supported CERN HCI modes."""
    clean_mode = str(mode or "live_gem").strip().lower()
    if clean_mode not in CERN_HCI_MODES:
        clean_mode = "live_gem"
    if clean_mode == "live_gem":
        return build_live_gem_frame(
            index=index,
            events=events,
            events_path=events_path,
            sessions_dir=sessions_dir,
            session_id=session_id,
            tau=tau,
        )
    if clean_mode == "entry040":
        return build_entry040_frame(index=index, entry040_path=entry040_path, tau=tau)
    if clean_mode == "cern_real":
        return build_cern_real_frame(index=index, cern_data_dir=cern_data_dir, tau=tau)
    return build_helios_twin_frame(
        index=index,
        seed=seed,
        field_t=field_t,
        recoil_balanced=recoil_balanced,
        fault_inject=fault_inject,
        tau=tau,
    )


def export_hci_frame_to_pts(
    frame: CernHciFrame | Mapping[str, Any],
    out_dir: Path | str,
    *,
    filename: str | None = None,
) -> dict[str, Any]:
    """Compile any `CernHciFrame` into a verified 15-bit signed integer `.PTS` VDI v400 slide."""
    fdict = frame.to_dict() if isinstance(frame, CernHciFrame) else dict(frame)
    target_dir = Path(out_dir)
    target_dir.mkdir(parents=True, exist_ok=True)

    mode = str(fdict.get("mode") or "live_gem").upper()
    idx = int(fdict.get("index", 0) or 0)
    raw_name = filename or f"CERN{mode[:2]}{idx:02d}.PTS"
    if not raw_name.upper().endswith(".PTS"):
        raw_name = f"{raw_name}.PTS"
    safe_name = "".join(ch for ch in raw_name.upper() if ch.isalnum() or ch in ("_", ".", "-"))
    if not safe_name.endswith(".PTS"):
        safe_name = "CERNHCI.PTS"
    out_path = target_dir / safe_name

    flint = dict(fdict.get("flint") or {})
    layers = list(fdict.get("layers") or ())
    tracks = list(fdict.get("tracks") or ())
    active_links = list(flint.get("active_links") or ())
    receipt = str(fdict.get("receipt_sha384") or "")

    bars: list[Pt2BarChartItem] = []
    for ly in layers[:6]:
        hc = int(ly.get("hit_count", 0) or 0)
        st = str(ly.get("status") or "IDLE")
        col = 2 if st == "HALT" else (6 if st == "WARN" else (7 if hc > 0 else 8))
        bars.append(
            Pt2BarChartItem(
                label=_clean_text(ly.get("name") or f"L{ly.get('index', 0)}", 22),
                value=float(max(0.2, hc)),
                display_value=f"{hc} hits ({st})",
                color_idx=col,
            )
        )

    bullets = [_clean_text(ln, 78) for ln in (flint.get("summary_lines") or [])[:4]]
    for tr in tracks[:3]:
        bullets.append(
            _clean_text(
                f"{tr.get('track_id')}: {tr.get('label')} -> {tr.get('verdict')} (L{tr.get('stop_layer')})",
                78,
            )
        )

    slide = Pt2SlideSpec(
        slide_id=f"{idx + 1:02d}/{max(1, int(fdict.get('total_frames', 1))):02d}",
        kicker=f"NUCLIDE RESEARCH ||| CERN HCI ({mode})",
        title=_clean_text(fdict.get("title") or "CERN HCI DETECTOR FRAME", 42).upper(),
        subtitle=_clean_text(fdict.get("subtitle") or "", 78),
        metrics=(
            ("MODE", mode),
            ("TRACKS", f"{len(tracks)} TRACKS"),
            ("FLINT LINKS", f"{len(active_links)}/24"),
            ("SHA-384", receipt[:12] or "SEALED"),
        ),
        bullets=tuple(bullets[:7]),
        bars=tuple(bars),
        accent_color=7 if fdict.get("trigger_accepted") else 2,
        bg_color=11,
        footer=f"Nuclide Research ||| CERN HCI VDI v400 | SHA-384 {receipt[:16]} (Advisory Only)",
    )

    pts_bytes = encode_pt2_pts_slide(slide, dedup_attrs=True)
    out_path.write_bytes(pts_bytes)
    decoded = decode_gem_metafile(pts_bytes)
    pts_sha384 = hashlib.sha384(pts_bytes).hexdigest()

    return {
        "ok": bool(decoded.get("eof_marker")) and not bool(decoded.get("truncated")),
        "contract": CERN_HCI_CONTRACT,
        "pts_path": str(out_path),
        "filename": out_path.name,
        "size_bytes": len(pts_bytes),
        "version": int(decoded.get("version", 400)),
        "record_count": int(decoded.get("record_count", 0)),
        "eof_marker": bool(decoded.get("eof_marker")),
        "truncated": bool(decoded.get("truncated")),
        "frame_id": str(fdict.get("frame_id") or ""),
        "frame_sha384": receipt,
        "pts_sha384": pts_sha384,
        "constitutional": dict(CONSTITUTIONAL_INVARIANTS),
    }


__all__ = [
    "CERN_HCI_CONTRACT",
    "CERN_HCI_MODES",
    "CERN_REAL_RING_SPEC",
    "CONSTITUTIONAL_INVARIANTS",
    "FLINT_CHANNELS",
    "HELIOS_DETECTOR_SPEC",
    "LARMOR_PT_CONSTANT",
    "MODE_LABELS",
    "VERIFICATION_RING_SPEC",
    "CernHciFrame",
    "CernHciHit",
    "CernHciLayer",
    "CernHciTrack",
    "FlintReadout",
    "build_cern_hci_frame",
    "build_cern_real_frame",
    "build_entry040_frame",
    "build_helios_twin_frame",
    "build_live_gem_frame",
    "default_caustic_sessions_dir",
    "default_cern_data_dir",
    "default_entry040_path",
    "discover_latest_gem_events_path",
    "export_hci_frame_to_pts",
    "parse_abcn_rc_channels",
    "parse_abcn_testbeam_header",
    "parse_cern_pcap_readout",
    "summarize_hci_frame_badges",
]
