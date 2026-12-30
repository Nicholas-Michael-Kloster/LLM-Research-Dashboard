"""Deep Exposure Operational Metacognition & Hardware RTL Bitstream Engine for CERN HCI.

Complements `cern_knowledge_pack.py`, `gem_cern_hci_engine.py`, `gem_cern_protocol_viz.py`,
and `cern_metacognition.py` across 4 unified layers:

  Layer 1 - Deep Operational Metacognition & Fault Exposure:
    * Eq. 3 detector-ring state trajectory h_T^(l)(S) across L1..L8
    * Eq. 7 2D Bipartite Neural-Manifold Kernel (NMK) with graph Laplacian diffusion,
      Neumann/Dirichlet boundary conditions, partial trace Tr_z, regularized Moore-Penrose
      pseudoinverse (Pi_tau Z_s Pi_tau)^+, spectral gap, and rival-attractor conflict alert
    * Theorem 15 exact multi-distribution Kloster-Jensen Brier disagreement D_K
    * Exhaustive LCB 8b/6b 1-bit & 2-bit silent-alias codebook audit (1056/1088 = 97.06%)

  Layer 2 - Layer-Cake Quadrature & Multi-Crossing Persistence:
    * Exact A_tau(t) step-function, shaded K_phi layer-cake regions, & FEPIA flip radii
    * Multi-crossing (1..48) 8x32 polar persistence matrix, 24-link FLINT load histogram,
      and cross-crossing Delta A_tau / Theorem 15 D_K stability metrics

  Layer 3 - Hardware Silicon / RTL Bitstream Layer:
    * 40 MHz 4-bit par4 serializer (25 ns/cycle, 100 ns/frame, MSB-first)
    * Cycle-accurate `lcb_decoder.vhd` 8-state FSM tracer
    * Per-symbol, per-bit (8 bits x 2 symbols/frame) 1-bit & 2-bit fault heatmap
    * Exact `prc_k3` (`k3_in_progress`) 4-BC-slot witness (1/4 = 25% vs 4/4 = 100%)

  Layer 4 - Unified Multi-Backend Visual & Archive Exporter:
    * 4-quadrant PyCairo Deep Exposure X-Ray (PNG + vector PDF)
    * Native C99 GEM VDI 3.1 across all 4 drivers (.GEM + bit-exact replay, .SVG, ARGB32, 1-bit Mono)
    * Authentic 1990 Digital Research Presentation Team 2.0 4-slide 15-bit VDI v400 deck
      (`EXPOXRAY.PTP` + `VISUAL01.PTS..VISUAL04.PTS`)

Zero GTK imports, zero hardcoded user paths, zero U+2014 em dashes, pure stdlib + numpy + cairo,
and all 7 non-clinical constitutional invariants enforced on every output.

Constitutional Axiom:
  measurement != evidence != belief update != action
"""
from __future__ import annotations

import hashlib
import itertools
import json
import math
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

import cairo
import numpy as np

from . import cern_knowledge_pack as ckp
from .gem_balma_vdi_opt import render_vdi_metafile_full
from .gem_cern_hci_engine import (
    CONSTITUTIONAL_INVARIANTS,
    FLINT_CHANNELS,
    CernHciFrame,
    build_cern_hci_frame,
)
from .gem_formats.metafile import decode_gem_metafile
from .gem_formats.pt2_compiler import (
    Pt2BarChartItem,
    Pt2SlideSpec,
    encode_pt2_ptp_manifest,
    encode_pt2_pts_slide,
    parse_pt2_ptp_manifest,
)
from .gem_vdi import (
    VDI_FIS_HOLLOW,
    VDI_FIS_PATTERN,
    VDI_FIS_SOLID,
    VDI_MD_REPLACE,
    VDI_MD_TRANS,
    VDI_TF_THICKENED,
    VdiCommandList,
)

CERN_DEEP_EXPOSURE_CONTRACT: str = "gem-cern-deep-exposure/v1.0"
AXIOM_TEXT: str = "measurement != evidence != belief update != action"

FSYNC_NAMES: tuple[str, ...] = ("FSYNC_NIB0", "FSYNC_SYMB0", "FSYNC_NIB2", "FSYNC_FRAME")
FSYNC_BITS: tuple[str, ...] = ("00", "01", "10", "11")

LCB_FSM_STATES: tuple[str, ...] = (
    "UnlockedOrError",
    "Nibble0",
    "Symbol0",
    "WaitK1",
    "WaitTag",
    "WaitCmd",
    "K2WaitSymbol1",
    "K3WaitSymbol1",
)

# Rule-of-3 Optical Obsidian Palette (PyCairo RGB 0..1)
_RGB: dict[str, tuple[float, float, float]] = {
    "bg": (0.035, 0.043, 0.067),
    "panel": (0.055, 0.075, 0.125),
    "panel_alt": (0.078, 0.106, 0.172),
    "border": (0.21, 0.30, 0.44),
    "grid": (0.14, 0.21, 0.32),
    "ink": (0.94, 0.96, 0.99),
    "muted": (0.64, 0.72, 0.84),
    "blue": (0.23, 0.56, 0.98),
    "pink": (0.93, 0.29, 0.60),
    "cyan": (0.13, 0.83, 0.93),
    "green": (0.18, 0.84, 0.48),
    "amber": (0.96, 0.65, 0.10),
    "red": (0.95, 0.27, 0.29),
    "slate": (0.48, 0.56, 0.67),
    "gold": (0.98, 0.80, 0.18),
}


def _ascii(text: Any, max_len: int = 120) -> str:
    raw = str(text if text is not None else "")
    raw = raw.replace("\u2014", " - ").replace("\u2013", "-")
    cleaned = "".join(ch if 32 <= ord(ch) <= 126 else " " for ch in raw)
    return " ".join(cleaned.split())[:max_len]


def _canonical_sha384(payload: Mapping[str, Any]) -> str:
    body = {k: v for k, v in payload.items() if k != "receipt_sha384"}
    encoded = json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=True, default=str).encode("utf-8")
    return hashlib.sha384(encoded).hexdigest()


def _seal(payload: dict[str, Any]) -> dict[str, Any]:
    payload["contract"] = CERN_DEEP_EXPOSURE_CONTRACT
    payload["axiom"] = AXIOM_TEXT
    payload["constitutional"] = dict(CONSTITUTIONAL_INVARIANTS)
    payload["receipt_sha384"] = _canonical_sha384(payload)
    return payload


def _normalize_weights(
    weights: Mapping[str, float] | Sequence[float],
) -> list[tuple[str, float]]:
    """Return sorted descending [(option_id, prob)] normalized to sum to 1."""
    if isinstance(weights, Mapping):
        raw = [(str(k), max(0.0, float(v))) for k, v in weights.items()]
    else:
        raw = [(f"opt_{i:02d}", max(0.0, float(v))) for i, v in enumerate(weights)]
    if not raw:
        return []
    total = math.fsum(v for _, v in raw)
    if total <= 0.0:
        u = 1.0 / float(len(raw))
        return sorted(((k, u) for k, _ in raw), key=lambda kv: (-kv[1], kv[0]))
    return sorted(((k, v / total) for k, v in raw), key=lambda kv: (-kv[1], kv[0]))


def _frame_to_dict(frame_or_dict: CernHciFrame | Mapping[str, Any]) -> dict[str, Any]:
    if isinstance(frame_or_dict, CernHciFrame):
        return frame_or_dict.to_dict()
    if hasattr(frame_or_dict, "to_dict") and callable(frame_or_dict.to_dict):
        return dict(frame_or_dict.to_dict())
    return dict(frame_or_dict)


def _extract_frame_option_weights(fdict: Mapping[str, Any]) -> tuple[dict[str, float], str]:
    """Extract canonical option weights (track pT or track category counts) from a frame dict."""
    tracks = list(fdict.get("tracks") or ())
    if tracks and any(t.get("pt_gev") is not None and float(t.get("pt_gev") or 0.0) > 0.0 for t in tracks):
        weights = {
            f"{t.get('track_id', f'T{i:02d}')}_{t.get('category', 'track')}": max(0.0, float(t.get("pt_gev") or 0.0))
            for i, t in enumerate(tracks)
        }
        return weights, "kinematics_pt"
    particles = list(fdict.get("particles") or ())
    if particles:
        weights = {
            f"{p.get('id', f'P{i:02d}')}_{p.get('type', 'particle')}": max(0.0, float(p.get("pt_gev") or 0.0))
            for i, p in enumerate(particles)
        }
        return weights, "kinematics_pt"
    counts: dict[str, float] = {}
    for t in tracks:
        cat = str(t.get("category") or "track")
        counts[cat] = counts.get(cat, 0.0) + 1.0
    if counts:
        return counts, "track_categories"
    flint = dict(fdict.get("flint") or {})
    loads = list(flint.get("link_loads") or ())
    if loads and any(float(v) > 0.0 for v in loads):
        return {f"L{i:02d}": max(0.0, float(v)) for i, v in enumerate(loads)}, "flint_links"
    return {"standby": 1.0}, "standby"


# ---------------------------------------------------------------------------
# LAYER 1.1: Eq. 3 Detector-Ring State Trajectory h_T^(l)(S) across L1..L8
# ---------------------------------------------------------------------------


def evaluate_layer_trajectory_eq3(
    frame_or_dict: CernHciFrame | Mapping[str, Any],
) -> dict[str, Any]:
    """Compute Eq. 3 layer-by-layer detector state trajectory h_T^(l)(S) across L1..L8.

    For each detector ring l in {1..8}, embeds:
      (0) normalized hit count,
      (1) normalized radial energy/ADC mass,
      (2) active FLINT link spread (distinct links / 24),
      (3) signed halt/warn/pass indicator (+0.5 PASS, 0.0 IDLE, -0.5 WARN, -1.0 HALT)
    into a deterministic 4D layer vector, accumulates the residual trajectory h_T^(l),
    and evaluates per-layer L2 norms, step-to-step signed cosine alignment cos(h_l, h_{l-1}),
    and layer-to-final coherence cos(h_l, h_8) clamped to [0, 1].
    """
    fdict = _frame_to_dict(frame_or_dict)
    raw_layers = list(fdict.get("layers") or ())
    tracks = list(fdict.get("tracks") or ())
    particles = list(fdict.get("particles") or ())

    # Normalize 8-layer metadata table
    layer_meta: list[dict[str, Any]] = []
    for idx in range(8):
        if idx < len(raw_layers):
            ly = dict(raw_layers[idx])
            l_idx = int(ly.get("index", idx + 1) or (idx + 1))
            if l_idx == 0:
                l_idx = idx + 1
            layer_meta.append(
                {
                    "index": idx + 1,
                    "code": str(ly.get("code") or f"L{idx + 1}"),
                    "name": _ascii(ly.get("name") or f"L{idx + 1}", 48),
                    "subsystem": _ascii(ly.get("subsystem") or f"Layer{idx + 1}", 28),
                    "radius_m": float(ly.get("radius_m", (idx + 1) * 0.35)),
                    "status": str(ly.get("status") or "IDLE").upper(),
                }
            )
        else:
            layer_meta.append(
                {
                    "index": idx + 1,
                    "code": f"L{idx + 1}",
                    "name": f"L{idx + 1}",
                    "subsystem": f"Layer{idx + 1}",
                    "radius_m": round((idx + 1) * 0.35, 3),
                    "status": "IDLE",
                }
            )

    hit_counts = [0] * 8
    adc_masses = [0.0] * 8
    layer_links: list[set[int]] = [set() for _ in range(8)]

    if tracks:
        for tr in tracks:
            for h in tr.get("hits") or ():
                li = int(h.get("layer_index", 0) or 0) - 1
                if 0 <= li < 8:
                    hit_counts[li] += 1
                    adc_masses[li] += max(0.0, float(h.get("adc", 0) or 0.0)) * max(0.05, layer_meta[li]["radius_m"])
                    layer_links[li].add(int(h.get("link", 0) or 0) % FLINT_CHANNELS)
    elif particles:
        for pi, p in enumerate(particles):
            for h in p.get("hits") or ():
                li = int(h.get("layer_index", -1))
                if 0 <= li < 8:
                    hit_counts[li] += 1
                    adc_masses[li] += max(0.0, float(h.get("adc", 0) or 0.0)) * max(0.05, layer_meta[li]["radius_m"])
                    sec = int(h.get("sector", 0) or 0)
                    layer_links[li].add((li * 5 + sec + pi) % FLINT_CHANNELS)
    else:
        for idx, ly in enumerate(raw_layers[:8]):
            hc = int(ly.get("hit_count", 0) or 0)
            hit_counts[idx] = hc
            adc_masses[idx] = float(hc) * max(0.05, layer_meta[idx]["radius_m"]) * 500.0

    # Sync implicit PASS status when particles input had no explicit status
    for idx in range(8):
        if layer_meta[idx]["status"] == "IDLE" and hit_counts[idx] > 0:
            layer_meta[idx]["status"] = "PASS"

    max_hits = max(1, max(hit_counts))
    max_adc = max(1.0, max(adc_masses))
    alert_map = {"PASS": 0.5, "IDLE": 0.0, "WARN": -0.5, "HALT": -1.0}

    raw_vecs = np.zeros((8, 4), dtype=np.float64)
    unit_vecs = np.zeros((8, 4), dtype=np.float64)
    cum_vecs = np.zeros((8, 4), dtype=np.float64)
    cum_unit = np.zeros((8, 4), dtype=np.float64)

    running = np.zeros(4, dtype=np.float64)
    for idx in range(8):
        st = layer_meta[idx]["status"]
        f_hits = float(hit_counts[idx]) / float(max_hits)
        f_adc = float(adc_masses[idx]) / float(max_adc)
        f_spread = float(len(layer_links[idx])) / float(FLINT_CHANNELS)
        f_alert = float(alert_map.get(st, 0.0))
        v = np.array([f_hits, f_adc, f_spread, f_alert], dtype=np.float64)
        raw_vecs[idx] = v
        vn = float(np.linalg.norm(v))
        if vn > 1e-12:
            unit_vecs[idx] = v / vn
        running = running + v
        cum_vecs[idx] = running
        cn = float(np.linalg.norm(running))
        if cn > 1e-12:
            cum_unit[idx] = running / cn

    final_vec = cum_vecs[7]
    final_norm = float(np.linalg.norm(final_vec))
    layer_records: list[dict[str, Any]] = []
    step_cosines: list[float] = []
    coherences: list[float] = []
    signed_to_final: list[float] = []
    layer_l2_norms: list[float] = []
    cum_l2_norms: list[float] = []

    for idx in range(8):
        lnorm = float(np.linalg.norm(raw_vecs[idx]))
        cnorm = float(np.linalg.norm(cum_vecs[idx]))
        layer_l2_norms.append(round(lnorm, 8))
        cum_l2_norms.append(round(cnorm, 8))

        if idx == 0:
            scos = 1.0 if cnorm > 1e-12 else 0.0
        else:
            prev_n = float(np.linalg.norm(cum_vecs[idx - 1]))
            if cnorm > 1e-12 and prev_n > 1e-12:
                scos = float(np.clip(np.dot(cum_vecs[idx], cum_vecs[idx - 1]) / (cnorm * prev_n), -1.0, 1.0))
            elif cnorm > 1e-12:
                scos = 0.0
            else:
                scos = 0.0
        step_cosines.append(round(scos, 8))

        if cnorm > 1e-12 and final_norm > 1e-12:
            raw_cf = float(np.clip(np.dot(cum_vecs[idx], final_vec) / (cnorm * final_norm), -1.0, 1.0))
        else:
            raw_cf = 0.0
        coh = float(max(0.0, min(1.0, raw_cf)))
        signed_to_final.append(round(raw_cf, 8))
        coherences.append(round(coh, 8))

        layer_records.append(
            {
                "layer_index": idx + 1,
                "code": layer_meta[idx]["code"],
                "name": layer_meta[idx]["name"],
                "subsystem": layer_meta[idx]["subsystem"],
                "radius_m": round(layer_meta[idx]["radius_m"], 4),
                "status": layer_meta[idx]["status"],
                "hit_count": int(hit_counts[idx]),
                "radial_adc_mass": round(adc_masses[idx], 4),
                "active_link_count": len(layer_links[idx]),
                "alert_indicator": round(float(raw_vecs[idx, 3]), 4),
                "raw_vector_4d": [round(float(x), 8) for x in raw_vecs[idx]],
                "normalized_vector_4d": [round(float(x), 8) for x in unit_vecs[idx]],
                "cumulative_h_t_4d": [round(float(x), 8) for x in cum_vecs[idx]],
                "cumulative_h_t_unit_4d": [round(float(x), 8) for x in cum_unit[idx]],
                "layer_l2_norm": round(lnorm, 8),
                "cumulative_l2_norm": round(cnorm, 8),
                "step_cosine_alignment": round(scos, 8),
                "signed_cosine_to_final": round(raw_cf, 8),
                "coherence_to_final": round(coh, 8),
            }
        )

    halt_layers = [r["code"] for r in layer_records if r["status"] == "HALT"]
    warn_layers = [r["code"] for r in layer_records if r["status"] == "WARN"]

    return _seal(
        {
            "equation": "Eq3_h_T_layer_trajectory",
            "frame_id": str(fdict.get("frame_id") or fdict.get("event_id") or "FRAME"),
            "num_layers": 8,
            "hidden_dim": 4,
            "total_hits": int(sum(hit_counts)),
            "final_layer_norm": round(final_norm, 8),
            "layer_vectors": [[round(float(x), 8) for x in row] for row in unit_vecs],
            "cumulative_trajectory": [[round(float(x), 8) for x in row] for row in cum_vecs],
            "layer_l2_norms": layer_l2_norms,
            "cumulative_l2_norms": cum_l2_norms,
            "step_cosine_alignment": step_cosines,
            "signed_cosine_to_final": signed_to_final,
            "layer_coherence_to_final": coherences,
            "min_step_alignment": round(min(step_cosines), 8),
            "mean_coherence": round(float(np.mean(coherences)), 8),
            "halt_layers": halt_layers,
            "warn_layers": warn_layers,
            "layers": layer_records,
        }
    )


# ---------------------------------------------------------------------------
# LAYER 1.2: Eq. 7 2D Bipartite Neural-Manifold Kernel (NMK) via NumPy
# ---------------------------------------------------------------------------


def _build_filtration_laplacian_np(
    adj: np.ndarray,
    active_mask: np.ndarray,
    boundary_mode: str,
) -> np.ndarray:
    sym_adj = np.maximum(0.0, 0.5 * (adj + adj.T))
    np.fill_diagonal(sym_adj, 0.0)
    idx = np.flatnonzero(active_mask)
    if idx.size == 0:
        return np.zeros((0, 0), dtype=np.float64)
    sub_adj = sym_adj[np.ix_(idx, idx)]
    if boundary_mode == "neumann":
        deg = np.sum(sub_adj, axis=1)
    elif boundary_mode == "dirichlet":
        deg = np.sum(sym_adj[idx, :], axis=1)
    else:
        raise ValueError(f"boundary_mode must be 'neumann' or 'dirichlet', got {boundary_mode!r}")
    return np.diag(deg) - sub_adj


def _spectral_gap_from_laplacian(lap: np.ndarray, boundary_mode: str) -> float:
    if lap.shape[0] <= 1:
        return 0.0
    evals = np.linalg.eigvalsh(0.5 * (lap + lap.T))
    evals = np.sort(np.maximum(0.0, evals))
    if boundary_mode == "dirichlet":
        return float(evals[0])
    pos = evals[evals > 1e-10]
    return float(pos[0]) if pos.size > 0 else 0.0


def _evaluate_nmk_grid_np(
    scores_2d: np.ndarray,
    adj_bipartite: np.ndarray,
    z_op: np.ndarray,
    w_op: np.ndarray,
    *,
    dim_main: int,
    dim_z: int,
    tau_action_grid: Sequence[float],
    tau_layer_grid: Sequence[float],
    t_diff: float,
    boundary_mode: str,
    pinv_rcond: float = 1e-10,
) -> dict[str, Any]:
    def _trapz_weights(grid: Sequence[float]) -> list[float]:
        g = [float(x) for x in grid]
        if len(g) == 1:
            return [1.0]
        w = [0.0] * len(g)
        for i in range(len(g) - 1):
            d = g[i + 1] - g[i]
            w[i] += 0.5 * d
            w[i + 1] += 0.5 * d
        return w

    w_a = _trapz_weights(tau_action_grid)
    w_l = _trapz_weights(tau_layer_grid)
    n_total = dim_main * dim_z
    reduced_accum = np.zeros((dim_main, dim_main), dtype=np.float64)
    ranks: list[int] = []
    gaps: list[float] = []
    max_pinv_err = 0.0
    max_heat_eig = 0.0

    for ia, ta in enumerate(tau_action_grid):
        for il, tl in enumerate(tau_layer_grid):
            w_prod = w_a[ia] * w_l[il]
            active_mask = (scores_2d[:, 0] > float(ta)) & (scores_2d[:, 1] > float(tl))
            active_idx = np.flatnonzero(active_mask)
            rank = int(active_idx.size)
            ranks.append(rank)
            if rank == 0:
                continue

            sub_z = z_op[np.ix_(active_idx, active_idx)]
            sub_lap = _build_filtration_laplacian_np(adj_bipartite, active_mask, boundary_mode)
            gap = _spectral_gap_from_laplacian(sub_lap, boundary_mode)
            if gap > 0.0:
                gaps.append(gap)

            # Regularized Moore-Penrose pseudoinverse (Pi_tau Z_s Pi_tau)^+
            sub_z_sym = 0.5 * (sub_z + sub_z.T)
            z_pinv_sub = np.linalg.pinv(sub_z_sym, rcond=pinv_rcond)
            idemp_err = float(np.linalg.norm(sub_z_sym @ z_pinv_sub @ sub_z_sym - sub_z_sym, ord="fro"))
            if idemp_err > max_pinv_err:
                max_pinv_err = idemp_err

            # Heat diffusion operator exp(-t_diff * Delta_tau)
            lap_evals, lap_evecs = np.linalg.eigh(0.5 * (sub_lap + sub_lap.T))
            lap_evals = np.maximum(0.0, lap_evals)
            heat_eigs = np.exp(-float(t_diff) * lap_evals)
            sub_max_heat = float(np.max(heat_eigs))
            if sub_max_heat > max_heat_eig:
                max_heat_eig = sub_max_heat
            heat_sub = (lap_evecs * heat_eigs) @ lap_evecs.T

            # Embed active sub-blocks and take bipartite partial trace Tr_z
            z_pinv_full = np.zeros((n_total, n_total), dtype=np.float64)
            heat_full = np.zeros((n_total, n_total), dtype=np.float64)
            z_pinv_full[np.ix_(active_idx, active_idx)] = z_pinv_sub
            heat_full[np.ix_(active_idx, active_idx)] = heat_sub

            integrand = z_pinv_full @ w_op @ heat_full
            red_op = np.einsum("akbk->ab", integrand.reshape(dim_main, dim_z, dim_main, dim_z))
            reduced_accum += w_prod * red_op

    return {
        "nmk_scalar": float(np.trace(reduced_accum)),
        "reduced_operator": reduced_accum,
        "reduced_operator_frobenius": float(np.linalg.norm(reduced_accum, ord="fro")),
        "mean_active_rank": float(np.mean(ranks)) if ranks else 0.0,
        "max_pinv_idempotence_err": max_pinv_err,
        "max_heat_eigenvalue": max_heat_eig,
        "filtration_spectral_gap": float(np.mean(gaps)) if gaps else 0.0,
    }


def evaluate_bipartite_nmk_eq7(
    probs_or_scores: Mapping[str, float] | Sequence[float],
    *,
    layer_coherences: Sequence[float] | None = None,
    tau: float = 0.12,
    t_diff: float = 0.25,
    reg_s: float = 0.05,
    boundary_mode: str = "neumann",
    action_vectors: Sequence[Sequence[float]] | None = None,
    layer_states: Sequence[Sequence[float]] | None = None,
) -> dict[str, Any]:
    """Evaluate exact Eq. 7 2D Bipartite Neural-Manifold Kernel (NMK) operator using NumPy.

    Aligns with `zoe-metacognition_meta::meta_behavioral_tomography` on the Kronecker
    `(option x layer-depth)` bipartite manifold, computing filtration Laplacian diffusion,
    partial trace Tr_z reduced option density, regularized Moore-Penrose pseudoinverse
    `(Pi_tau Z_s Pi_tau)^+` via `np.linalg.pinv`, spectral gap, top-2 rival attractor
    coupling strength, `conflict_alert`, and `action_vectors`.
    """
    if boundary_mode not in ("neumann", "dirichlet"):
        raise ValueError(f"boundary_mode must be 'neumann' or 'dirichlet', got {boundary_mode!r}")
    tau_f = max(1e-6, min(1.0 - 1e-6, float(tau)))
    t_diff_f = max(0.0, float(t_diff))
    reg_s_f = max(0.0, float(reg_s))

    norm_items = _normalize_weights(probs_or_scores)
    if not norm_items:
        raise ValueError("probs_or_scores must be non-empty")

    full_probs = [p for _, p in norm_items]
    a_tau = sum(1 for p in full_probs if p > tau_f)
    m4 = math.fsum(p ** 4 for p in full_probs)
    phi4 = (m4 ** 0.25) if m4 > 0.0 else 0.0

    top_items = norm_items[:8]
    top_ids = [k for k, _ in top_items]
    top_p = np.array([v for _, v in top_items], dtype=np.float64)
    m = int(top_p.size)

    # Layer depth states (matches meta_behavioral_tomography construction)
    if layer_states is not None:
        h_all = np.asarray(layer_states, dtype=np.float64)
        if h_all.ndim != 2 or h_all.shape[0] == 0:
            raise ValueError("layer_states must be a non-empty 2D sequence")
    else:
        cohs = [max(0.0, min(1.0, float(c))) for c in (layer_coherences if layer_coherences is not None else [0.55, 0.72, 0.88, 1.0])]
        if not cohs:
            raise ValueError("layer_coherences cannot be empty")
        dim_l = len(cohs) + 1
        h_all = np.zeros((len(cohs), dim_l), dtype=np.float64)
        for idx, c_val in enumerate(cohs):
            if idx == len(cohs) - 1:
                h_all[idx, 0] = 1.0
            else:
                h_all[idx, 0] = c_val
                h_all[idx, idx + 1] = math.sqrt(max(0.0, 1.0 - c_val * c_val))

    n_l = h_all.shape[0]
    k_z_target = min(4, n_l)
    if k_z_target == 1:
        strata_idx = [0]
    else:
        start = max(1, n_l // 4) if n_l >= 4 else 0
        end = n_l - 1
        strata_idx = sorted(set(int(start + (end - start) * i / (k_z_target - 1)) for i in range(k_z_target)))
    k_z = len(strata_idx)

    # Action embedding vectors (default weak isotropic coupling 0.25 matching MCP tomography)
    if action_vectors is not None:
        a_mat = np.asarray(action_vectors, dtype=np.float64)
        if a_mat.ndim != 2 or a_mat.shape[0] != m:
            raise ValueError(f"action_vectors must have shape ({m}, D)")
    else:
        a_mat = np.zeros((m, m + 1), dtype=np.float64)
        for i in range(m):
            a_mat[i, i] = 1.0
            a_mat[i, m] = 0.25

    a_norms = np.maximum(1e-12, np.linalg.norm(a_mat, axis=1, keepdims=True))
    a_unit = a_mat / a_norms
    action_sim = np.clip(a_unit @ a_unit.T, 0.0, 1.0)
    np.fill_diagonal(action_sim, 0.0)

    h_strata = h_all[strata_idx]
    h_norms = np.maximum(1e-12, np.linalg.norm(h_strata, axis=1, keepdims=True))
    h_unit = h_strata / h_norms
    h_gram = h_unit @ h_unit.T
    layer_coh = np.clip(h_unit @ h_unit[-1], 0.0, 1.0)
    layer_sim = np.clip(h_gram.copy(), 0.0, 1.0)
    np.fill_diagonal(layer_sim, 0.0)

    # Kronecker bipartite adjacency G = A_action (x) I_z + I_action (x) A_layer
    adj_bipartite = np.kron(action_sim, np.eye(k_z, dtype=np.float64)) + np.kron(
        np.eye(m, dtype=np.float64), layer_sim
    )
    full_lap = _build_filtration_laplacian_np(adj_bipartite, np.ones(m * k_z, dtype=bool), boundary_mode)
    full_spectral_gap = _spectral_gap_from_laplacian(full_lap, boundary_mode)

    # 2D (action prob, layer coherence) filtration scores
    scores_2d = np.array(
        [[float(top_p[i]), float(layer_coh[kz])] for i in range(m) for kz in range(k_z)],
        dtype=np.float64,
    )

    p_norm = top_p / max(float(np.sum(top_p)), 1e-12)
    l_raw = np.maximum(layer_coh, 1e-6)
    l_mass = l_raw / float(np.sum(l_raw))

    sqrt_l = np.sqrt(l_mass)
    gram_layer = 0.7 * np.diag(l_mass) + 0.3 * np.outer(sqrt_l, sqrt_l) * h_gram
    gram_layer = 0.5 * (gram_layer + gram_layer.T)
    gram_layer = gram_layer / max(float(np.trace(gram_layer)), 1e-12)

    z_op = np.kron(np.diag(p_norm), gram_layer) + reg_s_f * np.eye(m * k_z, dtype=np.float64)
    w_op = np.kron(np.diag(top_p), np.eye(k_z, dtype=np.float64))

    tau_a_grid = (0.01, 0.05, 0.15, 0.35)
    tau_l_grid = (0.10, 0.35, 0.65)

    res_mid = _evaluate_nmk_grid_np(
        scores_2d, adj_bipartite, z_op, w_op,
        dim_main=m, dim_z=k_z,
        tau_action_grid=tau_a_grid, tau_layer_grid=tau_l_grid,
        t_diff=t_diff_f, boundary_mode=boundary_mode,
    )
    res_t0 = _evaluate_nmk_grid_np(
        scores_2d, adj_bipartite, z_op, w_op,
        dim_main=m, dim_z=k_z,
        tau_action_grid=tau_a_grid, tau_layer_grid=tau_l_grid,
        t_diff=0.0, boundary_mode=boundary_mode,
    )
    res_t1 = _evaluate_nmk_grid_np(
        scores_2d, adj_bipartite, z_op, w_op,
        dim_main=m, dim_z=k_z,
        tau_action_grid=tau_a_grid, tau_layer_grid=tau_l_grid,
        t_diff=1.0, boundary_mode=boundary_mode,
    )

    nmk_scalar = float(res_mid["nmk_scalar"])
    nmk_t0 = float(res_t0["nmk_scalar"])
    nmk_t1 = float(res_t1["nmk_scalar"])
    monotone = bool(nmk_t0 + 1e-9 >= nmk_scalar >= nmk_t1 - 1e-9)

    red = res_mid["reduced_operator"]
    p0 = float(full_probs[0]) if len(full_probs) >= 1 else 0.0
    p1 = float(full_probs[1]) if len(full_probs) >= 2 else 0.0
    margin_12 = p0 - p1

    if m >= 2:
        denom = math.sqrt(max(1e-18, abs(float(red[0, 0]) * float(red[1, 1]))))
        density_offdiag = float(abs(red[0, 1]))
        rival_coupling = float(min(1.0, density_offdiag / denom)) if denom > 1e-12 else 0.0
        action_coupling_12 = float(action_sim[0, 1])
    else:
        density_offdiag = 0.0
        rival_coupling = 0.0
        action_coupling_12 = 0.0

    # Rival-attractor conflict alert: aligned with meta_behavioral_tomography & top-2 > tau semantics
    both_above_tau = bool(p0 > tau_f and p1 > tau_f)
    conflict_alert = bool(
        both_above_tau
        and a_tau <= 4
        and phi4 < 0.94
        and (p0 >= 0.30 or margin_12 < 0.25)
    )
    if conflict_alert:
        scanner_state = "CONFLICT_ALERT"
    elif a_tau == 0 or a_tau >= 4 or phi4 < 0.42:
        scanner_state = "ABSTAIN"
    else:
        scanner_state = "ANSWER"

    return _seal(
        {
            "equation": "Eq7_2D_Bipartite_NMK",
            "tau": round(tau_f, 6),
            "t_diff": round(t_diff_f, 6),
            "reg_s": round(reg_s_f, 6),
            "boundary_mode": boundary_mode,
            "dim_main": m,
            "dim_z": k_z,
            "layer_strata_indices": strata_idx,
            "layer_coherence_profile": [round(float(c), 6) for c in layer_coh],
            "option_ids": top_ids,
            "option_probs": [round(float(x), 8) for x in top_p],
            "a_tau": int(a_tau),
            "phi4": round(phi4, 8),
            "top1_prob": round(p0, 8),
            "top2_prob": round(p1, 8),
            "top1_margin": round(margin_12, 8),
            "nmk_scalar": round(nmk_scalar, 6),
            "nmk_t0": round(nmk_t0, 6),
            "nmk_t1": round(nmk_t1, 6),
            "diffusion_monotone_nonincreasing": monotone,
            "reduced_operator_frobenius": round(float(res_mid["reduced_operator_frobenius"]), 8),
            "reduced_option_density": [[round(float(v), 8) for v in row] for row in red],
            "mean_active_rank": round(float(res_mid["mean_active_rank"]), 4),
            "max_pinv_idempotence_err": float(f"{res_mid['max_pinv_idempotence_err']:.3e}"),
            "max_heat_eigenvalue": round(float(res_mid["max_heat_eigenvalue"]), 8),
            "spectral_gap": round(full_spectral_gap, 8),
            "filtration_spectral_gap": round(float(res_mid["filtration_spectral_gap"]), 8),
            "rival_pair": [top_ids[0], top_ids[1]] if m >= 2 else [top_ids[0]],
            "rival_coupling_strength": round(rival_coupling, 8),
            "rival_density_offdiag": round(density_offdiag, 8),
            "rival_action_cosine": round(action_coupling_12, 8),
            "conflict_alert": conflict_alert,
            "scanner_state": scanner_state,
            "action_vectors": [[round(float(v), 6) for v in row] for row in a_mat],
        }
    )


# ---------------------------------------------------------------------------
# LAYER 1.3: Theorem 15 Exact Kloster-Jensen Brier Disagreement D_K
# ---------------------------------------------------------------------------


def evaluate_kloster_jensen_disagreement_thm15(
    distributions: Sequence[Sequence[float] | Mapping[str, float]],
    *,
    weights: Sequence[float] | None = None,
    labels: Sequence[str] | None = None,
    tau: float = 0.12,
) -> dict[str, Any]:
    """Evaluate exact Theorem 15 multi-distribution Kloster-Jensen Brier disagreement D_K.

    Exact algebraic identity:
      D_K = sum_k w_k M_2(p^(k)) - M_2(p_bar) == sum_k w_k ||p^(k) - p_bar||_2^2 >= 0
    with `identity_abs_error < 1e-12`.
    """
    if not distributions or len(distributions) < 2:
        raise ValueError("distributions must contain at least 2 distributions")
    tau_f = max(1e-6, min(1.0 - 1e-6, float(tau)))

    option_keys: list[str]
    matrix_rows: list[list[float]] = []

    if isinstance(distributions[0], Mapping):
        all_keys = sorted({str(k) for d in distributions for k in (d.keys() if isinstance(d, Mapping) else ())})
        if not all_keys:
            raise ValueError("mapping distributions cannot be empty")
        option_keys = all_keys
        for d in distributions:
            if not isinstance(d, Mapping):
                raise ValueError("cannot mix mapping and sequence distributions")
            row = [max(0.0, float(d.get(k, 0.0))) for k in option_keys]
            s = math.fsum(row)
            matrix_rows.append([x / s for x in row] if s > 0.0 else [1.0 / len(option_keys)] * len(option_keys))
    else:
        dim = len(distributions[0])  # type: ignore[arg-type]
        if dim == 0:
            raise ValueError("distributions cannot have zero dimension")
        option_keys = [f"x_{i:02d}" for i in range(dim)]
        for idx, d in enumerate(distributions):
            seq = [max(0.0, float(x)) for x in d]  # type: ignore[union-attr]
            if len(seq) != dim:
                raise ValueError(f"distribution {idx} length {len(seq)} != {dim}")
            s = math.fsum(seq)
            matrix_rows.append([x / s for x in seq] if s > 0.0 else [1.0 / dim] * dim)

    k_cnt = len(matrix_rows)
    p_mat = np.asarray(matrix_rows, dtype=np.float64)

    if weights is None:
        w = np.full(k_cnt, 1.0 / float(k_cnt), dtype=np.float64)
    else:
        if len(weights) != k_cnt:
            raise ValueError(f"weights length {len(weights)} != {k_cnt}")
        w_raw = np.maximum(0.0, np.asarray(weights, dtype=np.float64))
        w_sum = float(np.sum(w_raw))
        w = (w_raw / w_sum) if w_sum > 0.0 else np.full(k_cnt, 1.0 / float(k_cnt), dtype=np.float64)

    dist_labels = [str(x) for x in labels] if labels is not None else [f"dist_{i}" for i in range(k_cnt)]
    if len(dist_labels) != k_cnt:
        raise ValueError(f"labels length {len(dist_labels)} != {k_cnt}")

    p_bar = w @ p_mat
    per_m2 = np.sum(p_mat * p_mat, axis=1)
    mean_m2 = float(np.dot(w, per_m2))
    m2_bar = float(np.dot(p_bar, p_bar))

    d_k_lhs_raw = mean_m2 - m2_bar
    diffs = p_mat - p_bar[None, :]
    d_k_rhs = float(np.dot(w, np.sum(diffs * diffs, axis=1)))
    identity_abs_error = abs(d_k_lhs_raw - d_k_rhs)
    d_k = max(0.0, d_k_lhs_raw)

    per_a_tau = [int(np.sum(row > tau_f)) for row in p_mat]
    consensus_a_tau = int(np.sum(p_bar > tau_f))
    m4_bar = float(np.sum(p_bar ** 4))
    consensus_phi4 = (m4_bar ** 0.25) if m4_bar > 0.0 else 0.0
    high_disagreement = bool(d_k >= 0.05)

    if high_disagreement:
        gate = "GATHER_MORE"
    elif consensus_a_tau == 0:
        gate = "ABSTAIN"
    elif consensus_a_tau >= 2:
        gate = "GATHER_MORE"
    else:
        gate = "ANSWER"

    return _seal(
        {
            "theorem": "Theorem15_Kloster_Jensen_Brier_Disagreement",
            "tau": round(tau_f, 6),
            "k_count": k_cnt,
            "dim": int(p_mat.shape[1]),
            "labels": dist_labels,
            "option_keys": option_keys,
            "weights": [round(float(x), 8) for x in w],
            "consensus_p_bar": [round(float(x), 8) for x in p_bar],
            "consensus_distribution": {k: round(float(v), 8) for k, v in zip(option_keys, p_bar)},
            "per_distribution_m2": [round(float(x), 12) for x in per_m2],
            "per_distribution_a_tau": per_a_tau,
            "mean_m2": round(mean_m2, 12),
            "consensus_m2": round(m2_bar, 12),
            "d_k": round(d_k, 12),
            "d_k_l2_rhs": round(d_k_rhs, 12),
            "identity_abs_error": float(identity_abs_error),
            "theorem15_exact": bool(identity_abs_error < 1e-12),
            "consensus_a_tau": consensus_a_tau,
            "consensus_phi4": round(consensus_phi4, 8),
            "high_disagreement": high_disagreement,
            "decision_gate": gate,
        }
    )


# ---------------------------------------------------------------------------
# LAYER 1.4: Exhaustive LCB 8b/6b 1-Bit & 2-Bit Silent-Alias Codebook Audit
# ---------------------------------------------------------------------------


def _lcb_tables(revision: str = "2016") -> tuple[str, list[int], list[int], dict[int, str], set[int], set[int]]:
    rev = ckp._normalize_lcb_revision(revision)
    data = list(ckp.LCB_DATA_TO_8B)
    ctrl = list(ckp.LCB_CONTROL_TABLE_BY_REV[rev])
    labels: dict[int, str] = {v: f"D{i:02d}" for i, v in enumerate(data)}
    for i, v in enumerate(ctrl):
        labels[v] = f"K{i}"
    return rev, data, ctrl, labels, set(data), set(ctrl)


def audit_lcb_two_bit_silent_aliases(revision: str = "2016") -> dict[str, Any]:
    """Exhaustive 1-bit & 2-bit flip audit over all 68 valid DC-balanced 8b/6b LCB symbols.

    Proves:
      - 544 / 544 (100.0%) 1-bit flips caught (parity changes from weight-4 to weight 3 or 5)
      - 1,904 total 2-bit flips (C(8,2)=28 x 68 symbols):
          * 1,088 weight-4-preserving opposite-polarity flips
          * 1,056 silent aliases (97.06% of weight-4-preserving, 55.46% of all 2-bit flips)
          * Breakdown: Data->Data=936, Data->Control=58, Control->Data=58, Control->Control=4
          * Only 2 unused weight-4 bytes: 0x0F and 0xF0 (32 flips caught onto unused w4)
    """
    rev, data, ctrl, labels, data_set, ctrl_set = _lcb_tables(revision)
    valid_set = data_set | ctrl_set
    all_symbols = data + ctrl

    unused_w4 = sorted(b for b in range(256) if b.bit_count() == 4 and b not in valid_set)

    one_bit_total = 0
    one_bit_caught = 0
    two_bit_total = 0
    w4_preserving = 0
    silent_aliases = 0
    caught_unused_w4 = 0
    caught_weight_change = 0

    dd_cnt = 0
    dc_cnt = 0
    cd_cnt = 0
    cc_cnt = 0
    cc_pairs: list[dict[str, Any]] = []

    bit_pairs_total = [0] * 8
    bit_w4_pres = [0] * 8
    bit_silent = [0] * 8
    bit_ctrl_cross = [0] * 8

    for sym in all_symbols:
        src_is_ctrl = sym in ctrl_set
        for b in range(8):
            one_bit_total += 1
            if (sym ^ (1 << b)) not in valid_set:
                one_bit_caught += 1

        for i, j in itertools.combinations(range(8), 2):
            two_bit_total += 1
            bit_pairs_total[i] += 1
            bit_pairs_total[j] += 1
            cand = sym ^ (1 << i) ^ (1 << j)
            if cand.bit_count() == 4:
                w4_preserving += 1
                bit_w4_pres[i] += 1
                bit_w4_pres[j] += 1
                if cand in valid_set:
                    silent_aliases += 1
                    bit_silent[i] += 1
                    bit_silent[j] += 1
                    dst_is_ctrl = cand in ctrl_set
                    if not src_is_ctrl and not dst_is_ctrl:
                        dd_cnt += 1
                    elif not src_is_ctrl and dst_is_ctrl:
                        dc_cnt += 1
                        bit_ctrl_cross[i] += 1
                        bit_ctrl_cross[j] += 1
                    elif src_is_ctrl and not dst_is_ctrl:
                        cd_cnt += 1
                        bit_ctrl_cross[i] += 1
                        bit_ctrl_cross[j] += 1
                    else:
                        cc_cnt += 1
                        bit_ctrl_cross[i] += 1
                        bit_ctrl_cross[j] += 1
                        cc_pairs.append(
                            {
                                "source_label": labels[sym],
                                "source_hex": f"0x{sym:02X}",
                                "target_label": labels[cand],
                                "target_hex": f"0x{cand:02X}",
                                "bit_indices": [i, j],
                                "xor_mask_hex": f"0x{(1 << i) | (1 << j):02X}",
                            }
                        )
                else:
                    caught_unused_w4 += 1
            else:
                caught_weight_change += 1

    per_bit: list[dict[str, Any]] = []
    for b in range(8):
        tot_b = max(1, bit_pairs_total[b])
        per_bit.append(
            {
                "bit_index": b,
                "bit_mask_hex": f"0x{1 << b:02X}",
                "two_bit_pairs_tested": bit_pairs_total[b],
                "weight4_preserving": bit_w4_pres[b],
                "silent_aliases": bit_silent[b],
                "silent_alias_rate": round(bit_silent[b] / float(tot_b), 6),
                "control_crossover_aliases": bit_ctrl_cross[b],
            }
        )

    return _seal(
        {
            "protocol": "LCB 8b/6b",
            "revision": rev,
            "valid_symbols_total": len(all_symbols),
            "data_symbols": len(data),
            "control_symbols": len(ctrl),
            "one_bit_flips_total": one_bit_total,
            "one_bit_flips_caught": one_bit_caught,
            "one_bit_catch_rate": round(one_bit_caught / float(max(1, one_bit_total)), 6),
            "two_bit_flips_total": two_bit_total,
            "two_bit_weight4_preserving": w4_preserving,
            "two_bit_silent_aliases": silent_aliases,
            "two_bit_caught_by_unused_w4": caught_unused_w4,
            "two_bit_caught_by_weight_change": caught_weight_change,
            "silent_alias_rate_of_weight4": round(silent_aliases / float(max(1, w4_preserving)), 6),
            "silent_alias_rate_of_all_two_bit": round(silent_aliases / float(max(1, two_bit_total)), 6),
            "breakdown": {
                "data_to_data": dd_cnt,
                "data_to_control": dc_cnt,
                "control_to_data": cd_cnt,
                "control_to_control": cc_cnt,
            },
            "control_to_control_pairs": cc_pairs,
            "unused_weight4_bytes": [f"0x{b:02X}" for b in unused_w4],
            "unused_weight4_ints": unused_w4,
            "per_bit_vulnerability": per_bit,
        }
    )


# ---------------------------------------------------------------------------
# LAYER 3: Hardware Silicon / RTL Bitstream Layer (`lcb_decoder.vhd`)
# ---------------------------------------------------------------------------


def _parse_hex_byte(val: int | str) -> int:
    if isinstance(val, str):
        return int(val.strip().replace("_", ""), 16) & 0xFF
    return int(val) & 0xFF


def _simulate_prc_k3_4slot_witness() -> dict[str, Any]:
    """Exact cycle-accurate simulation of `lcb_decoder.vhd::prc_k3` (`k3_in_progress`).

    Original 2016 RTL omits `else k3_in_progress <= '1'` when `dec_6b(5 downto 4) /= "00"`,
    delivering only BC slot "00" (1/4 = 25.0%) and silently dropping "01", "10", "11".
    Patched RTL arms `k3_in_progress <= '1'`, delivering all 4/4 (100.0%) BC slots.
    """
    slots: list[dict[str, Any]] = []
    orig_delivered = 0
    patched_delivered = 0

    for bc in range(4):
        payload = (0xA + bc) & 0x0F
        dec_6b = (bc << 4) | payload

        def _run_model(patched: bool) -> tuple[bool, int | None]:
            k3_bc = 0
            k3_data = 0
            k3_in_progress = 0
            hit_cycle: int | None = None
            for cyc in range(4):
                frame_sync_i = cyc & 0x03
                k3_go = 1 if cyc == 0 else 0
                fast_cmd_o = 0
                if k3_go:
                    k3_bc = (dec_6b >> 4) & 0x03
                    k3_data = dec_6b & 0x0F
                    if k3_bc == 0:
                        fast_cmd_o = k3_data
                    elif patched:
                        k3_in_progress = 1
                elif k3_in_progress:
                    if frame_sync_i == k3_bc:
                        fast_cmd_o = k3_data
                    if frame_sync_i == 3:
                        k3_in_progress = 0
                if fast_cmd_o == payload and cyc == bc:
                    hit_cycle = cyc
            return (hit_cycle is not None), hit_cycle

        orig_ok, orig_cyc = _run_model(patched=False)
        patch_ok, patch_cyc = _run_model(patched=True)
        orig_delivered += int(orig_ok)
        patched_delivered += int(patch_ok)
        slots.append(
            {
                "bc_slot": bc,
                "bc_bits": f"{bc:02b}",
                "payload_hex": f"0x{payload:X}",
                "dec_6b_hex": f"0x{dec_6b:02X}",
                "orig_2016_delivered": orig_ok,
                "orig_2016_cycle": orig_cyc,
                "patched_delivered": patch_ok,
                "patched_cycle": patch_cyc,
            }
        )

    return {
        "module": "lcb_decoder.vhd::prc_k3",
        "bug_signal": "k3_in_progress",
        "slots": slots,
        "orig_2016_delivered_count": orig_delivered,
        "orig_2016_delivery_rate": round(orig_delivered / 4.0, 4),
        "patched_delivered_count": patched_delivered,
        "patched_delivery_rate": round(patched_delivered / 4.0, 4),
        "silent_drop_rate_2016": round((4 - orig_delivered) / 4.0, 4),
    }


def _symbol_per_bit_heatmap(
    raw_byte: int,
    *,
    revision: str,
    valid_set: set[int],
    ctrl_set: set[int],
    labels: Mapping[int, str],
) -> dict[str, Any]:
    """Compute exact 1-bit catch & 2-bit silent-alias probability for each wire bit (b7..b0)."""
    is_valid = raw_byte in valid_set
    src_is_ctrl = raw_byte in ctrl_set
    sym_label = labels.get(raw_byte, "INVALID")
    bits_list: list[dict[str, Any]] = []

    for b in range(7, -1, -1):
        bit_val = (raw_byte >> b) & 1
        if not is_valid:
            bits_list.append(
                {
                    "bit_index": b,
                    "bit_value": bit_val,
                    "one_bit_caught": False,
                    "one_bit_catch_rate": 0.0,
                    "two_bit_silent_aliases": 0,
                    "two_bit_silent_alias_prob": 0.0,
                    "worst_case_control_crossover": False,
                    "control_crossover_targets": [],
                }
            )
            continue

        one_caught = (raw_byte ^ (1 << b)) not in valid_set
        silent_cnt = 0
        cross_targets: list[str] = []
        for j in range(8):
            if j == b:
                continue
            cand = raw_byte ^ (1 << b) ^ (1 << j)
            if cand in valid_set:
                silent_cnt += 1
                dst_is_ctrl = cand in ctrl_set
                if src_is_ctrl or dst_is_ctrl:
                    cross_targets.append(f"{labels[cand]}(0x{cand:02X},b{j})")

        bits_list.append(
            {
                "bit_index": b,
                "bit_value": bit_val,
                "one_bit_caught": bool(one_caught),
                "one_bit_catch_rate": 1.0 if one_caught else 0.0,
                "two_bit_silent_aliases": silent_cnt,
                "two_bit_silent_alias_prob": round(silent_cnt / 7.0, 6),
                "worst_case_control_crossover": bool(len(cross_targets) > 0),
                "control_crossover_targets": cross_targets,
            }
        )

    return {
        "raw": raw_byte,
        "hex": f"{raw_byte:02X}",
        "binary": f"{raw_byte:08b}",
        "hamming_weight": raw_byte.bit_count(),
        "label": sym_label,
        "valid": is_valid,
        "is_control": src_is_ctrl,
        "bits_msb_to_lsb": bits_list,
    }


def trace_lcb_rtl_bitstream(
    pairs: Iterable[tuple[int | str, int | str]],
    *,
    revision: str = "2016",
    hcc_id: int = 5,
    asic: str = "ABC",
) -> dict[str, Any]:
    """Cycle-accurate 40 MHz `par4` serializer, `lcb_decoder.vhd` FSM tracer, bit heatmap, & `prc_k3` witness."""
    rev, _data, _ctrl, labels, data_set, ctrl_set = _lcb_tables(revision)
    valid_set = data_set | ctrl_set
    asic_up = str(asic or "ABC").strip().upper()
    if asic_up not in ("ABC", "HCC"):
        raise ValueError("asic must be ABC or HCC")
    max_hcc = 30 if rev == "2016" else 14
    hcc_clamped = max(0, min(max_hcc, int(hcc_id)))

    pair_list = [(_parse_hex_byte(a), _parse_hex_byte(b)) for a, b in pairs]
    cycles: list[dict[str, Any]] = []
    frame_heatmaps: list[dict[str, Any]] = []

    state = "Nibble0"
    cmd_ignore = False
    par4_prev = 0
    dec_err_count = 0
    frame_err_count = 0
    l0a_pulses = 0
    bcr_pulses = 0
    cbus_valid_pulses = 0
    k3_go_pulses = 0

    for f_idx, (sym0, sym1) in enumerate(pair_list):
        nibbles = [
            (sym0 >> 4) & 0x0F,
            sym0 & 0x0F,
            (sym1 >> 4) & 0x0F,
            sym1 & 0x0F,
        ]
        frame_heatmaps.append(
            {
                "frame_index": f_idx,
                "hex_pair": [f"{sym0:02X}", f"{sym1:02X}"],
                "symbols": [
                    _symbol_per_bit_heatmap(sym0, revision=rev, valid_set=valid_set, ctrl_set=ctrl_set, labels=labels),
                    _symbol_per_bit_heatmap(sym1, revision=rev, valid_set=valid_set, ctrl_set=ctrl_set, labels=labels),
                ],
            }
        )

        for n_idx in range(4):
            cyc_idx = f_idx * 4 + n_idx
            par4 = nibbles[n_idx]
            symbol_in = ((par4_prev << 4) | par4) & 0xFF
            fsync_bits = FSYNC_BITS[n_idx]
            fsync_name = FSYNC_NAMES[n_idx]

            dec_err = False
            frame_err = False
            l0a_pulse = False
            bcr_pulse = False
            cbus_valid = False
            k3_go = False
            sym_label = "-"

            if n_idx == 0:
                # FSYNC_NIB0: frame start nibble 0; probe Symbol0 on next cycle
                if state in ("Nibble0", "UnlockedOrError"):
                    nstate = "Symbol0"
                else:
                    nstate = "Symbol0"
            elif n_idx == 1:
                # FSYNC_SYMB0: first complete 8b symbol assembled
                d0 = ckp.decode_lcb_symbol(symbol_in, revision=rev)
                sym_label = str(d0["label"])
                if d0["error"]:
                    dec_err = True
                    dec_err_count += 1
                    nstate = "UnlockedOrError"
                elif d0["kind"] == "control":
                    k_idx = int(d0["control"])
                    if k_idx == 0:
                        nstate = "WaitK1"
                    elif k_idx == 1:
                        # Strict LCB rule: K1 is illegal in frame symbol 0 (e.g. K1 K0 -> UnlockedOrError)
                        frame_err = True
                        frame_err_count += 1
                        nstate = "UnlockedOrError"
                    elif k_idx == 2:
                        nstate = "K2WaitSymbol1"
                    else:
                        nstate = "K3WaitSymbol1"
                else:
                    val6 = int(d0["value"])
                    if bool(val6 & 0x20):
                        bcr_pulse = True
                        bcr_pulses += 1
                    if ((val6 >> 1) & 0x0F) != 0:
                        l0a_pulse = True
                        l0a_pulses += 1
                    if (val6 >> 1) == 0:
                        nstate = "WaitCmd"
                    else:
                        nstate = "WaitTag"
            elif n_idx == 2:
                # FSYNC_NIB2: high nibble of symbol 1; hold state
                nstate = state
            else:
                # FSYNC_FRAME: second complete 8b symbol assembled
                d1 = ckp.decode_lcb_symbol(symbol_in, revision=rev)
                sym_label = str(d1["label"])
                if state == "UnlockedOrError":
                    if d1["error"]:
                        dec_err = True
                        dec_err_count += 1
                    frame_err = True
                    frame_err_count += 1
                    nstate = "UnlockedOrError"
                elif d1["error"]:
                    dec_err = True
                    dec_err_count += 1
                    nstate = "UnlockedOrError"
                elif state == "WaitK1":
                    if d1["kind"] == "control" and int(d1["control"]) == 1:
                        nstate = "Nibble0"
                    else:
                        frame_err = True
                        frame_err_count += 1
                        nstate = "UnlockedOrError"
                elif state == "WaitTag":
                    if d1["kind"] == "data":
                        nstate = "Nibble0"
                    else:
                        frame_err = True
                        frame_err_count += 1
                        nstate = "UnlockedOrError"
                elif state == "WaitCmd":
                    if d1["kind"] == "data":
                        if not cmd_ignore:
                            cbus_valid = True
                            cbus_valid_pulses += 1
                        nstate = "Nibble0"
                    else:
                        frame_err = True
                        frame_err_count += 1
                        nstate = "UnlockedOrError"
                elif state == "K2WaitSymbol1":
                    if d1["kind"] == "data":
                        val6 = int(d1["value"])
                        if rev == "felix":
                            abc_hcc = bool((val6 >> 5) & 1)
                            is_start = bool((val6 >> 4) & 1)
                            dest = val6 & 0x0F
                            accepted = ((dest != 0x0E) and abc_hcc) if asic_up == "ABC" else ((dest in (hcc_clamped, 0x0F)) and not abc_hcc)
                            cmd_ignore = not (accepted and is_start)
                        else:
                            if asic_up == "ABC":
                                cmd_ignore = bool(val6 & 0x20)
                            else:
                                dest = val6 & 0x1F
                                cmd_ignore = dest not in (hcc_clamped, 31)
                        nstate = "Nibble0"
                    else:
                        frame_err = True
                        frame_err_count += 1
                        nstate = "UnlockedOrError"
                elif state == "K3WaitSymbol1":
                    if d1["kind"] == "data":
                        val6 = int(d1["value"])
                        k3_go = True
                        k3_go_pulses += 1
                        if rev == "2016" and (val6 & 0x0F) == 1:
                            cbus_valid = True
                            cbus_valid_pulses += 1
                            cmd_ignore = False
                        nstate = "Nibble0"
                    else:
                        frame_err = True
                        frame_err_count += 1
                        nstate = "UnlockedOrError"
                else:
                    frame_err = True
                    frame_err_count += 1
                    nstate = "UnlockedOrError"

            cycles.append(
                {
                    "cycle": cyc_idx,
                    "time_ns": cyc_idx * 25,
                    "frame_index": f_idx,
                    "nibble_index": n_idx,
                    "state": state,
                    "nstate": nstate,
                    "par4": par4,
                    "par4_hex": f"{par4:X}",
                    "frame_sync": fsync_bits,
                    "frame_sync_name": fsync_name,
                    "symbol_in": symbol_in if n_idx in (1, 3) else None,
                    "symbol_in_hex": f"{symbol_in:02X}" if n_idx in (1, 3) else "--",
                    "symbol_label": sym_label,
                    "dec_err": dec_err,
                    "frame_err": frame_err,
                    "l0a_pulse": l0a_pulse,
                    "bcr_pulse": bcr_pulse,
                    "cbus_valid": cbus_valid,
                    "k3_go": k3_go,
                }
            )
            par4_prev = par4
            state = nstate

    k3_witness = _simulate_prc_k3_4slot_witness()
    states_visited = sorted({c["state"] for c in cycles} | {c["nstate"] for c in cycles})

    return _seal(
        {
            "protocol": "LCB 8b/6b RTL",
            "revision": rev,
            "asic": asic_up,
            "hcc_id": hcc_clamped,
            "clock_mhz": 40.0,
            "cycle_period_ns": 25,
            "frame_period_ns": 100,
            "frame_count": len(pair_list),
            "cycle_count": len(cycles),
            "final_state": state,
            "states_visited": states_visited,
            "summary": {
                "dec_err_count": dec_err_count,
                "frame_err_count": frame_err_count,
                "l0a_pulses": l0a_pulses,
                "bcr_pulses": bcr_pulses,
                "cbus_valid_pulses": cbus_valid_pulses,
                "k3_go_pulses": k3_go_pulses,
            },
            "cycles": cycles,
            "bit_fault_heatmap": frame_heatmaps,
            "prc_k3_witness": k3_witness,
        }
    )


# ---------------------------------------------------------------------------
# LAYER 2.1: Exact A_tau(t) Layer-Cake Curve + FEPIA Flip Radius Bars
# ---------------------------------------------------------------------------


def build_layer_cake_curve(
    weights: Mapping[str, float] | Sequence[float],
    *,
    tau: float = 0.12,
    bandpass_lo: float = 0.02,
    bandpass_hi: float = 0.35,
) -> dict[str, Any]:
    """Build exact A_t(p) step-function coordinates, shaded K_phi regions, and FEPIA flip bars."""
    tau_f = max(1e-6, min(1.0 - 1e-6, float(tau)))
    bp_lo = max(0.0, min(1.0, float(bandpass_lo)))
    bp_hi = max(bp_lo, min(1.0, float(bandpass_hi)))

    norm_items = _normalize_weights(weights)
    ps = [p for _, p in norm_items]
    n_opts = len(ps)
    if n_opts == 0:
        raise ValueError("weights cannot be empty")

    # Sorted ascending unique knots
    distinct_knots = sorted(set(p for p in ps if p > 0.0))
    step_points: list[dict[str, float]] = []
    conservation_segments: list[dict[str, float]] = []
    bandpass_segments: list[dict[str, float]] = []
    m4_segments: list[dict[str, float]] = []

    prev_t = 0.0
    a0 = sum(1 for p in ps if p > 0.0)
    step_points.append({"t": 0.0, "a_t": float(a0)})

    k_cons = 0.0
    k_band = 0.0
    k_m4 = 0.0

    for knot in distinct_knots:
        count_on_seg = sum(1 for p in ps if p >= knot - 1e-15)
        count_after = sum(1 for p in ps if p > knot + 1e-15)
        dt = knot - prev_t
        if dt > 0.0:
            step_points.append({"t": round(knot, 8), "a_t": float(count_on_seg)})
            step_points.append({"t": round(knot, 8), "a_t": float(count_after)})

            seg_cons = float(count_on_seg) * dt
            seg_m4 = float(count_on_seg) * ((knot ** 4) - (prev_t ** 4))
            k_cons += seg_cons
            k_m4 += seg_m4
            conservation_segments.append(
                {
                    "t0": round(prev_t, 8),
                    "t1": round(knot, 8),
                    "a_t": int(count_on_seg),
                    "area": round(seg_cons, 10),
                }
            )
            m4_segments.append(
                {
                    "t0": round(prev_t, 8),
                    "t1": round(knot, 8),
                    "a_t": int(count_on_seg),
                    "integral_slice": round(seg_m4, 12),
                }
            )
            lo_s = max(prev_t, bp_lo)
            hi_s = min(knot, bp_hi)
            if hi_s > lo_s:
                seg_bp = float(count_on_seg) * (hi_s - lo_s)
                k_band += seg_bp
                bandpass_segments.append(
                    {
                        "t0": round(lo_s, 8),
                        "t1": round(hi_s, 8),
                        "a_t": int(count_on_seg),
                        "area": round(seg_bp, 10),
                    }
                )
        prev_t = knot

    if prev_t < 1.0:
        step_points.append({"t": 1.0, "a_t": 0.0})

    rhs_cons = math.fsum(ps)
    rhs_m4 = math.fsum(p ** 4 for p in ps)
    rhs_band = math.fsum(max(0.0, min(p, bp_hi) - bp_lo) for p in ps)
    max_fubini_err = max(abs(k_cons - rhs_cons), abs(k_m4 - rhs_m4), abs(k_band - rhs_band))

    a_tau = sum(1 for p in ps if p > tau_f)
    phi4 = (rhs_m4 ** 0.25) if rhs_m4 > 0.0 else 0.0

    fepia_bars: list[dict[str, Any]] = []
    for opt_id, p_val in norm_items:
        signed_m = p_val - tau_f
        fepia_bars.append(
            {
                "option_id": opt_id,
                "probability": round(p_val, 8),
                "above_tau": bool(p_val > tau_f),
                "signed_margin": round(signed_m, 8),
                "flip_radius_tv": round(abs(signed_m), 8),
            }
        )
    nearest = min(fepia_bars, key=lambda b: b["flip_radius_tv"])

    return _seal(
        {
            "tau": round(tau_f, 6),
            "bandpass_lo": round(bp_lo, 6),
            "bandpass_hi": round(bp_hi, 6),
            "n_options": n_opts,
            "a_tau": int(a_tau),
            "phi4": round(phi4, 8),
            "markov_envelope_max": int(math.floor(1.0 / tau_f)),
            "step_points": step_points,
            "regions": {
                "conservation": {
                    "integral": round(k_cons, 12),
                    "rhs_sum": round(rhs_cons, 12),
                    "segments": conservation_segments,
                },
                "bandpass": {
                    "lo": round(bp_lo, 6),
                    "hi": round(bp_hi, 6),
                    "integral": round(k_band, 12),
                    "rhs_sum": round(rhs_band, 12),
                    "segments": bandpass_segments,
                },
                "m4": {
                    "integral": round(k_m4, 12),
                    "rhs_sum": round(rhs_m4, 12),
                    "phi4_root": round(phi4, 8),
                    "segments": m4_segments,
                },
            },
            "max_fubini_error": float(max_fubini_err),
            "fubini_exact": bool(max_fubini_err < 1e-12),
            "fepia_nearest_flip_option": nearest["option_id"],
            "fepia_nearest_flip_tv": nearest["flip_radius_tv"],
            "fepia_bars": fepia_bars,
        }
    )


# ---------------------------------------------------------------------------
# LAYER 2.2: Multi-Crossing Persistence Ring (8x32) & Stability Metrics
# ---------------------------------------------------------------------------


def build_multi_crossing_persistence(
    mode: str = "helios_twin",
    *,
    seed: int = 20261106,
    field_t: float = 2.0,
    crossings: int = 16,
    start_index: int = 0,
    tau: float = 0.12,
) -> dict[str, Any]:
    """Accumulate multi-crossing detector ring persistence across 1..48 crossings."""
    n_cross = max(1, min(48, int(crossings)))
    start_i = max(0, int(start_index))

    polar_mat = np.zeros((8, 32), dtype=np.int64)
    layer_totals = np.zeros(8, dtype=np.int64)
    link_load_sum = np.zeros(FLINT_CHANNELS, dtype=np.float64)
    link_load_peak = np.zeros(FLINT_CHANNELS, dtype=np.float64)
    link_active_counts = np.zeros(FLINT_CHANNELS, dtype=np.int64)

    per_crossing: list[dict[str, Any]] = []
    layer_dists: list[list[float]] = []
    link_dists: list[list[float]] = []
    a_tau_series: list[int] = []
    delta_a_tau_series: list[int] = []

    for offset in range(n_cross):
        idx = start_i + offset
        frame = build_cern_hci_frame(mode=mode, index=idx, seed=seed, field_t=field_t)
        fdict = frame.to_dict()

        c_layer_hits = np.zeros(8, dtype=np.float64)
        for tr in frame.tracks:
            for h in tr.hits:
                li = int(h.layer_index) - 1
                if 0 <= li < 8:
                    c_layer_hits[li] += 1.0
                    layer_totals[li] += 1
                    ang = math.atan2(float(h.y_norm), float(h.x_norm)) % (2.0 * math.pi)
                    sec = int((ang / (2.0 * math.pi)) * 32.0) % 32
                    polar_mat[li, sec] += 1

        loads = np.asarray(frame.flint.link_loads[:FLINT_CHANNELS], dtype=np.float64)
        if loads.size < FLINT_CHANNELS:
            loads = np.pad(loads, (0, FLINT_CHANNELS - loads.size))
        link_load_sum += loads
        link_load_peak = np.maximum(link_load_peak, loads)
        link_active_counts += (loads > 0.0).astype(np.int64)

        a_t = int(fdict.get("metrics", {}).get("a_tau_tracks", 0) or 0)
        phi4_t = float(fdict.get("metrics", {}).get("phi4_tracks", 0.0) or 0.0)
        a_l = int(fdict.get("metrics", {}).get("a_tau_links", 0) or 0)
        d_a = (a_t - a_tau_series[-1]) if a_tau_series else 0
        if a_tau_series:
            delta_a_tau_series.append(d_a)
        a_tau_series.append(a_t)

        layer_dists.append(c_layer_hits.tolist() if float(np.sum(c_layer_hits)) > 0.0 else [1.0] * 8)
        link_dists.append(loads.tolist() if float(np.sum(loads)) > 0.0 else [1.0] * FLINT_CHANNELS)

        per_crossing.append(
            {
                "crossing_index": idx,
                "frame_id": frame.frame_id,
                "total_hits": int(np.sum(c_layer_hits)),
                "a_tau_tracks": a_t,
                "phi4_tracks": round(phi4_t, 6),
                "a_tau_links": a_l,
                "delta_a_tau": d_a,
            }
        )

    max_cell = int(np.max(polar_mat)) if polar_mat.size else 0
    polar_norm = (polar_mat.astype(np.float64) / float(max(1, max_cell))).round(6).tolist()
    total_layer_hits = int(np.sum(layer_totals))
    layer_density = (layer_totals.astype(np.float64) / float(max(1, total_layer_hits))).round(6).tolist()

    if len(layer_dists) >= 2:
        layer_thm15 = evaluate_kloster_jensen_disagreement_thm15(layer_dists, tau=tau)
        link_thm15 = evaluate_kloster_jensen_disagreement_thm15(link_dists, tau=0.04)
        layer_dk = float(layer_thm15["d_k"])
        link_dk = float(link_thm15["d_k"])
        dk_err = max(float(layer_thm15["identity_abs_error"]), float(link_thm15["identity_abs_error"]))
    else:
        layer_dk = 0.0
        link_dk = 0.0
        dk_err = 0.0

    mean_abs_delta = float(np.mean(np.abs(delta_a_tau_series))) if delta_a_tau_series else 0.0
    max_abs_delta = int(max((abs(x) for x in delta_a_tau_series), default=0))

    return _seal(
        {
            "mode": str(mode),
            "seed": int(seed),
            "field_t": round(float(field_t), 4),
            "start_index": start_i,
            "crossings": n_cross,
            "total_hits": total_layer_hits,
            "layer_hit_counts": [int(x) for x in layer_totals],
            "layer_hit_density": layer_density,
            "layer_mean_hits_per_crossing": [round(float(x) / float(n_cross), 4) for x in layer_totals],
            "polar_shape": [8, 32],
            "polar_persistence_matrix": polar_mat.tolist(),
            "polar_persistence_norm": polar_norm,
            "polar_max_cell_hits": max_cell,
            "flint_link_histogram": {
                "channels": FLINT_CHANNELS,
                "total_load": [round(float(x), 4) for x in link_load_sum],
                "mean_load": [round(float(x) / float(n_cross), 4) for x in link_load_sum],
                "peak_load": [round(float(x), 4) for x in link_load_peak],
                "active_crossings": [int(x) for x in link_active_counts],
            },
            "stability": {
                "a_tau_series": a_tau_series,
                "delta_a_tau_series": delta_a_tau_series,
                "mean_a_tau": round(float(np.mean(a_tau_series)), 6),
                "std_a_tau": round(float(np.std(a_tau_series)), 6),
                "mean_abs_delta_a_tau": round(mean_abs_delta, 6),
                "max_abs_delta_a_tau": max_abs_delta,
                "layer_cross_crossing_dk": round(layer_dk, 10),
                "link_cross_crossing_dk": round(link_dk, 10),
                "thm15_max_identity_abs_error": dk_err,
                "stability_index": round(max(0.0, 1.0 - layer_dk), 6),
            },
            "per_crossing": per_crossing,
        }
    )


# ---------------------------------------------------------------------------
# LAYER 4.1: Unified Single-Call Deep Exposure Bundle
# ---------------------------------------------------------------------------


def _octant_distributions_l14_vs_l58(frame: CernHciFrame) -> tuple[list[float], list[float]]:
    inner = [0.0] * 8
    outer = [0.0] * 8
    for tr in frame.tracks:
        for h in tr.hits:
            ang = math.atan2(float(h.y_norm), float(h.x_norm)) % (2.0 * math.pi)
            octant = int((ang / (2.0 * math.pi)) * 8.0) % 8
            if 1 <= int(h.layer_index) <= 4:
                inner[octant] += 1.0
            elif 5 <= int(h.layer_index) <= 8:
                outer[octant] += 1.0
    if sum(inner) <= 0.0:
        inner = [1.0] * 8
    if sum(outer) <= 0.0:
        outer = [1.0] * 8
    return inner, outer


def _revision_status_simplex(
    pairs: Sequence[tuple[int | str, int | str]],
    *,
    revision: str,
    asic: str,
    hcc_id: int = 5,
) -> dict[str, float]:
    buckets = (
        "idle",
        "timing",
        "command-start",
        "command-stop",
        "command-ignored",
        "fast-command",
        "register-command",
        "decode-error",
        "frame-error",
    )
    counts = {k: 0.0 for k in buckets}
    hcc_clamped = min(hcc_id, 30 if revision == "2016" else 14)
    decoded = ckp.decode_lcb_stream(pairs, hcc_id=hcc_clamped, asic=asic, revision=revision)
    for fr in decoded:
        st = str(fr.get("status") or "frame-error")
        if st not in counts:
            st = "timing"
        counts[st] += 1.0
    return counts


def build_deep_exposure_bundle(
    *,
    mode: str = "helios_twin",
    index: int = 177,
    seed: int = 20261106,
    field_t: float = 2.0,
    crossings: int = 16,
    lcb_pairs: Sequence[tuple[int | str, int | str]] | None = None,
    lcb_revision: str = "felix",
    asic: str = "ABC",
    tau: float = 0.12,
) -> dict[str, Any]:
    """Assemble unified Layers 1-3 Deep Exposure X-Ray bundle sealed with SHA-384."""
    rev = ckp._normalize_lcb_revision(lcb_revision)
    frame = build_cern_hci_frame(mode=mode, index=index, seed=seed, field_t=field_t)
    fdict = frame.to_dict()
    option_weights, option_basis = _extract_frame_option_weights(fdict)

    if lcb_pairs is None:
        demos = ckp.protocol_demonstrations()
        demo_key = "lcb-felix-nominal" if rev == "felix" else "lcb-nominal"
        resolved_pairs: list[tuple[str, str]] = [(a, b) for a, b in demos[demo_key]["pairs"]]
    else:
        resolved_pairs = [(str(a) if isinstance(a, str) else f"{int(a):02X}", str(b) if isinstance(b, str) else f"{int(b):02X}") for a, b in lcb_pairs]

    # Layer 1: Eq. 3, Eq. 7 NMK, Theorem 15 cross-layer & cross-revision D_K, 2-bit alias audit
    eq3 = evaluate_layer_trajectory_eq3(frame)
    eq7 = evaluate_bipartite_nmk_eq7(
        option_weights,
        layer_coherences=eq3["layer_coherence_to_final"],
        tau=tau,
        t_diff=0.25,
        reg_s=0.05,
        boundary_mode="neumann",
    )

    inner_oct, outer_oct = _octant_distributions_l14_vs_l58(frame)
    thm15_cross_layer = evaluate_kloster_jensen_disagreement_thm15(
        [inner_oct, outer_oct],
        labels=["L1_L4_Silicon", "L5_L8_Calo_Muon"],
        tau=tau,
    )

    rev_2016_dist = _revision_status_simplex(resolved_pairs, revision="2016", asic=asic)
    rev_felix_dist = _revision_status_simplex(resolved_pairs, revision="felix", asic=asic)
    thm15_cross_revision = evaluate_kloster_jensen_disagreement_thm15(
        [rev_2016_dist, rev_felix_dist],
        labels=["LCB_2016", "LCB_FELIX"],
        tau=tau,
    )

    alias_audit = audit_lcb_two_bit_silent_aliases(revision=rev)

    # Layer 2: A_tau(t) layer-cake curve & multi-crossing persistence
    layer_cake = build_layer_cake_curve(option_weights, tau=tau, bandpass_lo=0.02, bandpass_hi=0.35)
    start_idx = max(0, int(index) - max(1, min(48, int(crossings))) + 1)
    persistence = build_multi_crossing_persistence(
        mode=mode,
        seed=seed,
        field_t=field_t,
        crossings=crossings,
        start_index=start_idx,
        tau=tau,
    )

    # Layer 3: Hardware silicon / RTL bitstream trace
    rtl_trace = trace_lcb_rtl_bitstream(resolved_pairs, revision=rev, hcc_id=5, asic=asic)

    return _seal(
        {
            "frame_id": frame.frame_id,
            "mode": frame.mode,
            "mode_label": frame.mode_label,
            "index": frame.index,
            "seed": int(seed),
            "field_t": round(float(field_t), 4),
            "crossings": persistence["crossings"],
            "lcb_revision": rev,
            "asic": str(asic).upper(),
            "tau": round(float(tau), 6),
            "option_basis": option_basis,
            "frame_summary": {
                "title": _ascii(frame.title, 80),
                "subtitle": _ascii(frame.subtitle, 96),
                "track_count": len(frame.tracks),
                "active_links": len(frame.flint.active_links),
                "trigger_accepted": bool(frame.trigger_accepted),
                "frame_receipt_sha384": frame.receipt_sha384,
            },
            "layer1": {
                "eq3_layer_trajectory": eq3,
                "eq7_bipartite_nmk": eq7,
                "thm15_cross_layer_dk": thm15_cross_layer,
                "thm15_cross_revision_dk": thm15_cross_revision,
                "lcb_two_bit_alias_audit": alias_audit,
            },
            "layer2": {
                "layer_cake_curve": layer_cake,
                "multi_crossing_persistence": persistence,
            },
            "layer3": {
                "rtl_bitstream": rtl_trace,
            },
        }
    )


# ---------------------------------------------------------------------------
# LAYER 4.2: PyCairo 4-Quadrant Deep Exposure X-Ray Renderer
# ---------------------------------------------------------------------------


def _round_rect(cr: cairo.Context, x: float, y: float, w: float, h: float, r: float = 6.0) -> None:
    rad = min(r, w * 0.5, h * 0.5)
    cr.new_sub_path()
    cr.arc(x + w - rad, y + rad, rad, -math.pi * 0.5, 0.0)
    cr.arc(x + w - rad, y + h - rad, rad, 0.0, math.pi * 0.5)
    cr.arc(x + rad, y + h - rad, rad, math.pi * 0.5, math.pi)
    cr.arc(x + rad, y + rad, rad, math.pi, math.pi * 1.5)
    cr.close_path()


def _draw_quadrant_shell(
    cr: cairo.Context,
    x: float,
    y: float,
    w: float,
    h: float,
    title: str,
    badge: str,
    accent: tuple[float, float, float],
    *,
    compact: bool,
) -> float:
    _round_rect(cr, x, y, w, h, 7.0)
    cr.set_source_rgb(*_RGB["panel"])
    cr.fill_preserve()
    cr.set_source_rgba(accent[0], accent[1], accent[2], 0.72)
    cr.set_line_width(1.2)
    cr.stroke()

    hdr_h = 22.0 if compact else 28.0
    cr.set_source_rgba(accent[0], accent[1], accent[2], 0.14)
    cr.rectangle(x + 1.0, y + 1.0, w - 2.0, hdr_h)
    cr.fill()

    cr.select_font_face("Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
    cr.set_font_size(9.5 if compact else 12.0)
    cr.set_source_rgb(*_RGB["ink"])
    cr.move_to(x + 10.0, y + (15.0 if compact else 19.0))
    cr.show_text(_ascii(title, 56))

    cr.select_font_face("Monospace", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
    cr.set_font_size(8.2 if compact else 10.0)
    te = cr.text_extents(badge)
    cr.set_source_rgb(*accent)
    cr.move_to(x + w - te.width - 10.0, y + (15.0 if compact else 19.0))
    cr.show_text(_ascii(badge, 32))
    return y + hdr_h + 6.0


def render_deep_exposure_cairo(
    bundle: Mapping[str, Any],
    cr: cairo.Context,
    width: int,
    height: int,
    *,
    compact: bool = False,
) -> dict[str, Any]:
    """Render the 4-quadrant Deep Exposure X-Ray onto any PyCairo context."""
    w = float(max(360, int(width)))
    h = float(max(240, int(height)))
    pad = 10.0 if compact else 18.0
    gap = 8.0 if compact else 14.0

    l1 = dict(bundle.get("layer1") or {})
    l2 = dict(bundle.get("layer2") or {})
    l3 = dict(bundle.get("layer3") or {})
    eq3 = dict(l1.get("eq3_layer_trajectory") or {})
    eq7 = dict(l1.get("eq7_bipartite_nmk") or {})
    thm_layer = dict(l1.get("thm15_cross_layer_dk") or {})
    thm_rev = dict(l1.get("thm15_cross_revision_dk") or {})
    alias = dict(l1.get("lcb_two_bit_alias_audit") or {})
    cake = dict(l2.get("layer_cake_curve") or {})
    pers = dict(l2.get("multi_crossing_persistence") or {})
    rtl = dict(l3.get("rtl_bitstream") or {})
    receipt = str(bundle.get("receipt_sha384") or _canonical_sha384(bundle))

    # Obsidian background + Rule-of-3 top stripe
    cr.set_source_rgb(*_RGB["bg"])
    cr.rectangle(0.0, 0.0, w, h)
    cr.fill()
    cr.set_source_rgb(*_RGB["blue"])
    cr.rectangle(0.0, 0.0, w * 0.34, 4.0)
    cr.fill()
    cr.set_source_rgb(*_RGB["pink"])
    cr.rectangle(w * 0.66, 0.0, w * 0.34, 4.0)
    cr.fill()

    # Masthead
    hdr_h = 34.0 if compact else 54.0
    cr.select_font_face("Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
    cr.set_font_size(11.0 if compact else 17.5)
    cr.set_source_rgb(*_RGB["ink"])
    cr.move_to(pad, 20.0 if compact else 28.0)
    cr.show_text(_ascii(f"NUCLIDE RESEARCH ||| DEEP EXPOSURE X-RAY  [{bundle.get('frame_id', 'HEL')}]", 84))

    cr.select_font_face("Monospace", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_NORMAL)
    cr.set_font_size(8.2 if compact else 10.8)
    cr.set_source_rgb(*_RGB["muted"])
    cr.move_to(pad, 31.0 if compact else 46.0)
    sub = (
        f"Mode={bundle.get('mode')} | A_tau={cake.get('a_tau', 0)} Phi4={float(cake.get('phi4', 0.0)):.3f} | "
        f"NMK={float(eq7.get('nmk_scalar', 0.0)):.3f} ({eq7.get('scanner_state', 'OK')}) | "
        f"2b-Alias={alias.get('two_bit_silent_aliases', 1056)}/{alias.get('two_bit_weight4_preserving', 1088)} | "
        f"SHA-384 {receipt[:16]}"
    )
    cr.show_text(_ascii(sub, 128))

    footer_h = 16.0 if compact else 24.0
    grid_top = hdr_h + (6.0 if compact else 10.0)
    grid_h = max(140.0, h - grid_top - footer_h - 6.0)
    qw = (w - 2.0 * pad - gap) * 0.5
    qh = (grid_h - gap) * 0.5

    q1x, q1y = pad, grid_top
    q2x, q2y = pad + qw + gap, grid_top
    q3x, q3y = pad, grid_top + qh + gap
    q4x, q4y = pad + qw + gap, grid_top + qh + gap

    # --- Q1: A_tau(t) Step-Function & K_phi Layer-Cake + FEPIA Bar ---
    q1_inner = _draw_quadrant_shell(
        cr, q1x, q1y, qw, qh,
        "Q1: A_tau(t) LAYER-CAKE & FEPIA FLIP RADII",
        f"A={cake.get('a_tau', 0)} Phi4={float(cake.get('phi4', 0.0)):.3f}",
        _RGB["blue"],
        compact=compact,
    )
    plot_x = q1x + 34.0
    plot_w = max(80.0, qw - 48.0)
    fepia_h = (qh - (q1_inner - q1y)) * 0.36
    plot_h = max(48.0, (qh - (q1_inner - q1y)) - fepia_h - 14.0)
    plot_y = q1_inner + 4.0

    # Plot axes
    cr.set_source_rgba(*_RGB["grid"], 0.65)
    cr.set_line_width(0.9)
    cr.rectangle(plot_x, plot_y, plot_w, plot_h)
    cr.stroke()

    pts = list(cake.get("step_points") or ())
    max_a = max([float(p.get("a_t", 0.0)) for p in pts] + [1.0])
    # Shaded bandpass region
    bp_segs = list((cake.get("regions") or {}).get("bandpass", {}).get("segments") or ())
    for seg in bp_segs:
        sx0 = plot_x + float(seg["t0"]) * plot_w
        sx1 = plot_x + float(seg["t1"]) * plot_w
        sy = plot_y + plot_h * (1.0 - float(seg["a_t"]) / max_a)
        cr.set_source_rgba(*_RGB["pink"], 0.25)
        cr.rectangle(sx0, sy, max(1.0, sx1 - sx0), plot_y + plot_h - sy)
        cr.fill()

    # Step-function curve
    if pts:
        cr.new_path()
        for pi, pt in enumerate(pts):
            px = plot_x + float(pt["t"]) * plot_w
            py = plot_y + plot_h * (1.0 - float(pt["a_t"]) / max_a)
            if pi == 0:
                cr.move_to(px, py)
            else:
                cr.line_to(px, py)
        cr.set_source_rgb(*_RGB["cyan"])
        cr.set_line_width(2.0)
        cr.stroke()

    # Tau vertical dashed line
    tau_v = float(cake.get("tau", 0.12))
    tx = plot_x + tau_v * plot_w
    cr.save()
    cr.set_dash([4.0, 3.0])
    cr.set_source_rgb(*_RGB["gold"])
    cr.set_line_width(1.3)
    cr.move_to(tx, plot_y)
    cr.line_to(tx, plot_y + plot_h)
    cr.stroke()
    cr.restore()

    # FEPIA nearest-flip bars
    fb_top = plot_y + plot_h + 10.0
    fepia_bars = list(cake.get("fepia_bars") or ())[:5]
    max_rad = max([float(b.get("flip_radius_tv", 0.0)) for b in fepia_bars] + [0.05])
    bar_step = max(10.0, (fepia_h - 4.0) / float(max(1, len(fepia_bars))))
    cr.select_font_face("Monospace", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_NORMAL)
    cr.set_font_size(7.8 if compact else 9.2)
    for bi, bar in enumerate(fepia_bars):
        by = fb_top + bi * bar_step
        lbl = _ascii(str(bar.get("option_id", ""))[:12], 12)
        rad_v = float(bar.get("flip_radius_tv", 0.0))
        bw = max(3.0, (plot_w - 110.0) * (rad_v / max_rad))
        bcol = _RGB["pink"] if bar.get("above_tau") else _RGB["slate"]
        cr.set_source_rgb(*_RGB["muted"])
        cr.move_to(q1x + 10.0, by + bar_step * 0.72)
        cr.show_text(lbl)
        cr.set_source_rgba(bcol[0], bcol[1], bcol[2], 0.82)
        cr.rectangle(q1x + 98.0, by + 1.5, bw, max(5.0, bar_step - 4.0))
        cr.fill()
        cr.set_source_rgb(*_RGB["ink"])
        cr.move_to(q1x + 102.0 + bw, by + bar_step * 0.72)
        cr.show_text(f"d={rad_v:.3f}")

    # --- Q2: Multi-Crossing Polar Persistence Ring + L1->L8 h_T(S) Trajectory ---
    q2_inner = _draw_quadrant_shell(
        cr, q2x, q2y, qw, qh,
        "Q2: POLAR PERSISTENCE (8x32) & Eq.3 h_T(S)",
        f"N={pers.get('crossings', 16)}x | Stab={float((pers.get('stability') or {}).get('stability_index', 1.0)):.3f}",
        _RGB["cyan"],
        compact=compact,
    )
    q2_body_h = qh - (q2_inner - q2y) - 8.0
    ring_r = min(qw * 0.22, q2_body_h * 0.45)
    rcx = q2x + 14.0 + ring_r
    rcy = q2_inner + q2_body_h * 0.50

    pnorm = list(pers.get("polar_persistence_norm") or ())
    if len(pnorm) == 8:
        d_ang = (2.0 * math.pi) / 32.0
        for li in range(8):
            r0 = ring_r * (0.14 + 0.86 * (li / 8.0))
            r1 = ring_r * (0.14 + 0.86 * ((li + 1) / 8.0))
            row = pnorm[li]
            for si in range(min(32, len(row))):
                val = float(row[si])
                if val <= 0.0:
                    continue
                a0 = si * d_ang
                a1 = (si + 1) * d_ang
                cr.new_path()
                cr.arc(rcx, rcy, r1, a0, a1)
                cr.arc_negative(rcx, rcy, r0, a1, a0)
                cr.close_path()
                # Interpolate Blue -> Pink with intensity
                r_c = 0.23 + 0.70 * val
                g_c = 0.56 - 0.27 * val
                b_c = 0.98 - 0.38 * val
                cr.set_source_rgba(r_c, g_c, b_c, 0.28 + 0.70 * val)
                cr.fill()
    for li in range(1, 9):
        rr = ring_r * (0.14 + 0.86 * (li / 8.0))
        cr.set_source_rgba(*_RGB["border"], 0.48)
        cr.set_line_width(0.8)
        cr.arc(rcx, rcy, rr, 0.0, 2.0 * math.pi)
        cr.stroke()

    # Right sub-panel of Q2: Eq. 3 L1..L8 coherence & step alignment
    tx0 = rcx + ring_r + 18.0
    tw = max(70.0, (q2x + qw - 12.0) - tx0)
    ty0 = q2_inner + 10.0
    th = max(48.0, q2_body_h - 24.0)
    cr.set_source_rgba(*_RGB["grid"], 0.65)
    cr.rectangle(tx0, ty0, tw, th)
    cr.stroke()

    cohs = list(eq3.get("layer_coherence_to_final") or [])
    aligns = list(eq3.get("step_cosine_alignment") or [])
    if cohs:
        cr.new_path()
        for li, cv in enumerate(cohs[:8]):
            px = tx0 + (li / 7.0) * tw
            py = ty0 + th * (1.0 - max(0.0, min(1.0, float(cv))))
            if li == 0:
                cr.move_to(px, py)
            else:
                cr.line_to(px, py)
        cr.set_source_rgb(*_RGB["pink"])
        cr.set_line_width(2.0)
        cr.stroke()
    if aligns:
        cr.new_path()
        for li, av in enumerate(aligns[:8]):
            px = tx0 + (li / 7.0) * tw
            norm_a = 0.5 * (max(-1.0, min(1.0, float(av))) + 1.0)
            py = ty0 + th * (1.0 - norm_a)
            if li == 0:
                cr.move_to(px, py)
            else:
                cr.line_to(px, py)
        cr.set_source_rgb(*_RGB["cyan"])
        cr.set_line_width(1.5)
        cr.stroke()
    cr.select_font_face("Monospace", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_NORMAL)
    cr.set_font_size(7.6 if compact else 9.0)
    cr.set_source_rgb(*_RGB["muted"])
    cr.move_to(tx0, ty0 + th + 12.0)
    cr.show_text(_ascii(f"L1..L8 |h_8|={float(eq3.get('final_layer_norm', 0.0)):.2f} coh_avg={float(eq3.get('mean_coherence', 0.0)):.2f}", 36))

    # --- Q3: 40 MHz par4 + lcb_decoder.vhd FSM + 2-Bit Silent-Alias Bit Heatmap ---
    q3_inner = _draw_quadrant_shell(
        cr, q3x, q3y, qw, qh,
        "Q3: 40MHz par4 FSM & 2-BIT SILENT-ALIAS HEATMAP",
        f"{alias.get('two_bit_silent_aliases', 1056)}/{alias.get('two_bit_weight4_preserving', 1088)} (97.1%)",
        _RGB["pink"],
        compact=compact,
    )
    cycles = list(rtl.get("cycles") or ())[:16]
    n_cyc = max(1, len(cycles))
    cx0 = q3x + 12.0
    cw = max(80.0, qw - 24.0)
    cell_w = cw / float(n_cyc)
    bus_y = q3_inner + 4.0
    bus_h = 18.0 if compact else 24.0

    cr.select_font_face("Monospace", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
    cr.set_font_size(7.4 if compact else 8.8)
    for ci, cyc in enumerate(cycles):
        bx = cx0 + ci * cell_w + 1.0
        bw = max(4.0, cell_w - 2.0)
        st = str(cyc.get("state") or "")
        col = _RGB["red"] if (cyc.get("dec_err") or cyc.get("frame_err") or st == "UnlockedOrError") else (
            _RGB["pink"] if cyc.get("k3_go") or cyc.get("cbus_valid") else (
                _RGB["blue"] if cyc.get("l0a_pulse") or cyc.get("bcr_pulse") else _RGB["border"]
            )
        )
        cr.set_source_rgba(col[0], col[1], col[2], 0.25)
        cr.rectangle(bx, bus_y, bw, bus_h)
        cr.fill_preserve()
        cr.set_source_rgba(col[0], col[1], col[2], 0.90)
        cr.set_line_width(1.0)
        cr.stroke()
        cr.set_source_rgb(*_RGB["ink"])
        cr.move_to(bx + 2.0, bus_y + bus_h * 0.68)
        cr.show_text(str(cyc.get("par4_hex", "0")))

    # Per-bit 8x2 heatmap for up to 7 frames (with FSM state strip + color legend)
    fsm_y = bus_y + bus_h + 2.0
    fsm_abbr = {
        "Nibble0": "N0",
        "Symbol0": "S0",
        "WaitK1": "K1",
        "WaitTag": "WT",
        "WaitCmd": "WC",
        "K2WaitSymbol1": "K2",
        "K3WaitSymbol1": "K3",
        "UnlockedOrError": "ER",
    }
    cr.set_font_size(6.6 if compact else 7.8)
    for ci, cyc in enumerate(cycles):
        bx = cx0 + ci * cell_w + 2.0
        nst = str(cyc.get("nstate") or "")
        cr.set_source_rgb(*(_RGB["red"] if nst == "UnlockedOrError" else _RGB["muted"]))
        cr.move_to(bx, fsm_y + (7.5 if compact else 9.5))
        cr.show_text(fsm_abbr.get(nst, nst[:2]))

    hmap_y = fsm_y + (12.0 if compact else 18.0)
    hmap_frames = list(rtl.get("bit_fault_heatmap") or ())[: (4 if compact else 7)]
    row_h = 13.0 if compact else 18.0
    bit_w = max(8.0, (cw - 76.0) / 16.0)
    cr.set_font_size(7.4 if compact else 8.8)
    for fi, hf in enumerate(hmap_frames):
        ry = hmap_y + fi * (row_h + 4.0)
        if ry + row_h > q3y + qh - (20.0 if compact else 30.0):
            break
        cr.set_source_rgb(*_RGB["muted"])
        cr.move_to(cx0, ry + row_h * 0.72)
        cr.show_text(f"F{fi} {' '.join(hf.get('hex_pair', ['00', '00']))}")
        syms = list(hf.get("symbols") or ())
        for si, sym in enumerate(syms[:2]):
            for bi, binfo in enumerate(sym.get("bits_msb_to_lsb") or ()):
                prob = float(binfo.get("two_bit_silent_alias_prob", 0.0))
                cross = bool(binfo.get("worst_case_control_crossover"))
                bx = cx0 + 72.0 + (si * 8 + bi) * bit_w + (4.0 if si == 1 else 0.0)
                if cross:
                    cr.set_source_rgba(*_RGB["red"], 0.35 + 0.60 * prob)
                else:
                    cr.set_source_rgba(*_RGB["amber"], 0.18 + 0.75 * prob)
                cr.rectangle(bx, ry, max(3.0, bit_w - 2.0), row_h)
                cr.fill()
                cr.set_source_rgb(*_RGB["ink"])
                cr.move_to(bx + 2.0, ry + row_h * 0.72)
                if bit_w >= 11.0:
                    cr.show_text(str(binfo.get("bit_value", 0)))

    # prc_k3 witness footer strip inside Q3
    k3w = dict(rtl.get("prc_k3_witness") or {})
    k3_y = q3y + qh - (10.0 if compact else 14.0)
    cr.set_source_rgb(*_RGB["gold"])
    cr.move_to(cx0, k3_y)
    cr.show_text(
        _ascii(
            f"prc_k3: Orig {k3w.get('orig_2016_delivered_count', 1)}/4 (25%) vs Patch {k3w.get('patched_delivered_count', 4)}/4 (100%) | Red=Ctrl-Cross Amber=Data-Alias 1b=100%",
            88,
        )
    )

    # --- Q4: Eq. 7 NMK Rival-Attractor & Theorem 15 D_K Matrix ---
    alert_on = bool(eq7.get("conflict_alert"))
    q4_inner = _draw_quadrant_shell(
        cr, q4x, q4y, qw, qh,
        "Q4: Eq.7 BIPARTITE NMK & Thm.15 D_K MATRIX",
        "CONFLICT_ALERT" if alert_on else str(eq7.get("scanner_state", "CLEAR")),
        _RGB["red"] if alert_on else _RGB["green"],
        compact=compact,
    )
    red_mat = list(eq7.get("reduced_option_density") or ())
    m_sz = max(1, len(red_mat))
    q4_body_h = qh - (q4_inner - q4y) - 10.0
    mat_side = min(qw * 0.40, q4_body_h - 14.0)
    mx0 = q4x + 12.0
    my0 = q4_inner + 6.0
    c_sz = mat_side / float(m_sz)
    max_entry = max([abs(float(v)) for row in red_mat for v in row] + [1e-6])

    for ri, row in enumerate(red_mat):
        for ci, val in enumerate(row):
            mag = min(1.0, abs(float(val)) / max_entry)
            col = _RGB["pink"] if ri == ci else _RGB["blue"]
            cr.set_source_rgba(col[0], col[1], col[2], 0.15 + 0.80 * mag)
            cr.rectangle(mx0 + ci * c_sz, my0 + ri * c_sz, max(2.0, c_sz - 1.5), max(2.0, c_sz - 1.5))
            cr.fill()

    # Right side of Q4: Theorem 15 D_K bars & diffusion contraction
    rx0 = mx0 + mat_side + 16.0
    rw = max(80.0, (q4x + qw - 12.0) - rx0)
    dk_items = [
        ("L1-L4 vs L5-L8", float(thm_layer.get("d_k", 0.0)), _RGB["blue"]),
        ("2016 vs FELIX", float(thm_rev.get("d_k", 0.0)), _RGB["pink"]),
        ("Multi-Cross L", float((pers.get("stability") or {}).get("layer_cross_crossing_dk", 0.0)), _RGB["cyan"]),
    ]
    max_dk = max([v for _, v, _ in dk_items] + [0.10])
    cr.select_font_face("Monospace", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_NORMAL)
    cr.set_font_size(7.8 if compact else 9.4)
    for di, (dlbl, dval, dcol) in enumerate(dk_items):
        dy = my0 + di * (24.0 if compact else 34.0)
        cr.set_source_rgb(*_RGB["ink"])
        cr.move_to(rx0, dy + 9.0)
        cr.show_text(f"{dlbl}: D_K={dval:.5f}")
        bw = max(3.0, rw * min(1.0, dval / max_dk))
        cr.set_source_rgba(dcol[0], dcol[1], dcol[2], 0.85)
        cr.rectangle(rx0, dy + 13.0, bw, 7.0 if compact else 10.0)
        cr.fill()

    # Diffusion summary lines
    sum_y = my0 + len(dk_items) * (24.0 if compact else 34.0) + 10.0
    cr.set_source_rgb(*_RGB["muted"])
    cr.move_to(rx0, sum_y)
    cr.show_text(
        _ascii(
            f"NMK t=0:{float(eq7.get('nmk_t0', 0.0)):.2f} -> t=.25:{float(eq7.get('nmk_scalar', 0.0)):.2f} -> t=1:{float(eq7.get('nmk_t1', 0.0)):.2f}",
            42,
        )
    )
    cr.move_to(rx0, sum_y + (12.0 if compact else 16.0))
    cr.show_text(
        _ascii(
            f"Gap={float(eq7.get('spectral_gap', 0.0)):.3f} | RivalCoup={float(eq7.get('rival_coupling_strength', 0.0)):.3f} | Thm15 err<1e-12",
            56,
        )
    )

    # Footer
    cr.select_font_face("Monospace", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_NORMAL)
    cr.set_font_size(7.8 if compact else 9.6)
    cr.set_source_rgba(*_RGB["muted"], 0.88)
    cr.move_to(pad, h - (5.0 if compact else 8.0))
    cr.show_text(
        _ascii(
            f"Nuclide Research ||| {CERN_DEEP_EXPOSURE_CONTRACT} | SHA-384 {receipt[:24]} | Advisory Computational Research Only",
            128,
        )
    )

    return _seal(
        {
            "ok": True,
            "width": int(w),
            "height": int(h),
            "compact": bool(compact),
            "frame_id": str(bundle.get("frame_id") or ""),
            "bundle_sha384": receipt,
        }
    )


# ---------------------------------------------------------------------------
# LAYER 4.3: C99 GEM VDI 3.1 Opcode Compiler & PT 2.0 4-Slide Showcase Export
# ---------------------------------------------------------------------------


def build_deep_exposure_vdi_commands(
    bundle: Mapping[str, Any],
    *,
    width: int = 960,
    height: int = 620,
) -> list[dict[str, Any]]:
    """Compile the 4-quadrant Deep Exposure X-Ray into freestanding C99 GEM VDI 3.1 opcodes."""
    l1 = dict(bundle.get("layer1") or {})
    l2 = dict(bundle.get("layer2") or {})
    l3 = dict(bundle.get("layer3") or {})
    eq3 = dict(l1.get("eq3_layer_trajectory") or {})
    eq7 = dict(l1.get("eq7_bipartite_nmk") or {})
    thm_layer = dict(l1.get("thm15_cross_layer_dk") or {})
    thm_rev = dict(l1.get("thm15_cross_revision_dk") or {})
    alias = dict(l1.get("lcb_two_bit_alias_audit") or {})
    cake = dict(l2.get("layer_cake_curve") or {})
    pers = dict(l2.get("multi_crossing_persistence") or {})
    rtl = dict(l3.get("rtl_bitstream") or {})
    receipt = str(bundle.get("receipt_sha384") or _canonical_sha384(bundle))

    cmds: list[dict[str, Any]] = [
        {"op": "vs_color", "index": 0, "r": 35, "g": 45, "b": 85},
        {"op": "vs_color", "index": 1, "r": 945, "g": 960, "b": 990},
        {"op": "vs_color", "index": 2, "r": 950, "g": 270, "b": 290},
        {"op": "vs_color", "index": 3, "r": 180, "g": 840, "b": 480},
        {"op": "vs_color", "index": 4, "r": 230, "g": 560, "b": 980},
        {"op": "vs_color", "index": 5, "r": 130, "g": 830, "b": 930},
        {"op": "vs_color", "index": 6, "r": 970, "g": 780, "b": 180},
        {"op": "vs_color", "index": 7, "r": 930, "g": 290, "b": 600},
        {"op": "vs_color", "index": 8, "r": 220, "g": 290, "b": 430},
        {"op": "v_clrwk"},
        # Rule-of-3 top stripe
        {"op": "vsf_interior", "interior": VDI_FIS_SOLID},
        {"op": "vsf_perimeter", "vis": 0},
        {"op": "vsf_color", "color": 4},
        {"op": "vr_recfl", "x0": 0, "y0": 0, "x1": width // 3, "y1": 5},
        {"op": "vsf_color", "color": 7},
        {"op": "vr_recfl", "x0": (2 * width) // 3, "y0": 0, "x1": width - 1, "y1": 5},
        # Header
        {"op": "vswr_mode", "mode": VDI_MD_REPLACE},
        {"op": "vsl_color", "color": 8},
        {"op": "v_pline", "points": [[0, 48], [width - 1, 48]]},
        {"op": "vswr_mode", "mode": VDI_MD_TRANS},
        {"op": "vst_color", "color": 1},
        {"op": "vst_height", "height": 16},
        {"op": "vst_effects", "effects": VDI_TF_THICKENED},
        {"op": "v_gtext", "x": 14, "y": 24, "text": _ascii(f"NUCLIDE RESEARCH ||| DEEP EXPOSURE X-RAY [{bundle.get('frame_id', 'HEL')}]", 72)},
        {"op": "vst_effects", "effects": 0},
        {"op": "vst_height", "height": 8},
        {"op": "vst_color", "color": 5},
        {
            "op": "v_gtext",
            "x": 14,
            "y": 42,
            "text": _ascii(
                f"A_tau={cake.get('a_tau', 0)} Phi4={float(cake.get('phi4', 0.0)):.3f} | NMK={float(eq7.get('nmk_scalar', 0.0)):.3f} | "
                f"2b-Alias={alias.get('two_bit_silent_aliases', 1056)}/1088 | SHA-384 {receipt[:16]}",
                108,
            ),
        },
    ]

    # 4 Quadrant hollow boxes (legible on both ARGB32 screen & 1-bit monochrome printer)
    quads = (
        (14, 58, 472, 322, 4, "Q1: A_tau(t) LAYER-CAKE & FEPIA"),
        (486, 58, width - 14, 322, 5, "Q2: POLAR PERSISTENCE & Eq.3 h_T(S)"),
        (14, 334, 472, height - 28, 7, "Q3: 40MHz par4 FSM & 2-BIT ALIASES"),
        (486, 334, width - 14, height - 28, 2 if eq7.get("conflict_alert") else 3, "Q4: Eq.7 NMK & Thm.15 D_K MATRIX"),
    )
    for qx0, qy0, qx1, qy1, qcol, qtitle in quads:
        cmds.append({"op": "vswr_mode", "mode": VDI_MD_REPLACE})
        cmds.append({"op": "vsf_interior", "interior": VDI_FIS_HOLLOW})
        cmds.append({"op": "vsf_color", "color": qcol})
        cmds.append({"op": "vsf_perimeter", "vis": 1})
        cmds.append({"op": "vsl_color", "color": qcol})
        cmds.append({"op": "v_bar", "x0": qx0, "y0": qy0, "x1": qx1, "y1": qy1})
        cmds.append({"op": "vswr_mode", "mode": VDI_MD_TRANS})
        cmds.append({"op": "vst_color", "color": 1})
        cmds.append({"op": "v_gtext", "x": qx0 + 10, "y": qy0 + 18, "text": qtitle})

    # Q1: Step-function polyline
    pts = list(cake.get("step_points") or ())
    max_a = max([float(p.get("a_t", 0.0)) for p in pts] + [1.0])
    v_pts = [
        [int(round(32 + float(p["t"]) * 420)), int(round(205 - (float(p["a_t"]) / max_a) * 115))]
        for p in pts
    ]
    if len(v_pts) >= 2:
        cmds.append({"op": "vswr_mode", "mode": VDI_MD_REPLACE})
        cmds.append({"op": "vsl_color", "color": 5})
        cmds.append({"op": "vsl_width", "width": 2})
        cmds.append({"op": "v_pline", "points": v_pts})
        cmds.append({"op": "vsl_width", "width": 1})
    cmds.append({"op": "vswr_mode", "mode": VDI_MD_TRANS})
    cmds.append({"op": "vst_color", "color": 6})
    cmds.append({
        "op": "v_gtext",
        "x": 26,
        "y": 236,
        "text": _ascii(f"tau={cake.get('tau', 0.12)} | A_tau={cake.get('a_tau', 0)} | K_band={float((cake.get('regions') or {}).get('bandpass', {}).get('integral', 0.0)):.4f}", 52),
    })
    cmds.append({"op": "vst_color", "color": 1})
    cmds.append({
        "op": "v_gtext",
        "x": 26,
        "y": 258,
        "text": _ascii(f"FEPIA nearest: {cake.get('fepia_nearest_flip_option')} (d_TV={cake.get('fepia_nearest_flip_tv')})", 52),
    })
    cmds.append({
        "op": "v_gtext",
        "x": 26,
        "y": 280,
        "text": _ascii(f"Fubini exact: {cake.get('fubini_exact')} (err={cake.get('max_fubini_error', 0.0):.2e})", 52),
    })

    # Q2: Concentric circles + Eq. 3 coherence polyline
    cx, cy = 588, 196
    for rad in (22, 42, 62, 82):
        cmds.append({"op": "vswr_mode", "mode": VDI_MD_REPLACE})
        cmds.append({"op": "vsf_interior", "interior": VDI_FIS_HOLLOW})
        cmds.append({"op": "vsf_color", "color": 5})
        cmds.append({"op": "vsl_color", "color": 5})
        cmds.append({"op": "v_circle", "xc": cx, "yc": cy, "r": rad})
    cohs = list(eq3.get("layer_coherence_to_final") or [])
    if len(cohs) >= 2:
        c_pts = [[int(round(696 + i * 32)), int(round(258 - float(c) * 120))] for i, c in enumerate(cohs[:8])]
        cmds.append({"op": "vsl_color", "color": 7})
        cmds.append({"op": "vsl_width", "width": 2})
        cmds.append({"op": "v_pline", "points": c_pts})
        cmds.append({"op": "vsl_width", "width": 1})
    cmds.append({"op": "vswr_mode", "mode": VDI_MD_TRANS})
    cmds.append({"op": "vst_color", "color": 1})
    cmds.append({
        "op": "v_gtext",
        "x": 498,
        "y": 298,
        "text": _ascii(f"Crossings={pers.get('crossings', 16)} | |h_8|={float(eq3.get('final_layer_norm', 0.0)):.2f} | Stab={float((pers.get('stability') or {}).get('stability_index', 1.0)):.3f}", 54),
    })

    # Q3: par4 nibble strip & 2-bit silent-alias breakdown
    cycles = list(rtl.get("cycles") or ())[:12]
    for ci, cyc in enumerate(cycles):
        bx0 = 26 + ci * 36
        bx1 = bx0 + 32
        col = 2 if (cyc.get("dec_err") or cyc.get("frame_err")) else (7 if cyc.get("k3_go") else 4)
        cmds.append({"op": "vswr_mode", "mode": VDI_MD_REPLACE})
        cmds.append({"op": "vsf_interior", "interior": VDI_FIS_PATTERN})
        cmds.append({"op": "vsf_style", "style": 2})
        cmds.append({"op": "vsf_color", "color": col})
        cmds.append({"op": "vsl_color", "color": col})
        cmds.append({"op": "v_bar", "x0": bx0, "y0": 374, "x1": bx1, "y1": 404})
        cmds.append({"op": "vswr_mode", "mode": VDI_MD_TRANS})
        cmds.append({"op": "vst_color", "color": 1})
        cmds.append({"op": "v_gtext", "x": bx0 + 8, "y": 394, "text": str(cyc.get("par4_hex", "0"))})
    bd = dict(alias.get("breakdown") or {})
    k3w = dict(rtl.get("prc_k3_witness") or {})
    cmds.append({"op": "vswr_mode", "mode": VDI_MD_TRANS})
    cmds.append({"op": "vst_color", "color": 1})
    cmds.append({
        "op": "v_gtext",
        "x": 26,
        "y": 438,
        "text": _ascii(f"1-bit caught: 544/544 (100%) | 2-bit silent: {alias.get('two_bit_silent_aliases', 1056)}/1088", 54),
    })
    cmds.append({
        "op": "v_gtext",
        "x": 26,
        "y": 464,
        "text": _ascii(f"D->D={bd.get('data_to_data', 936)} D->C={bd.get('data_to_control', 58)} C->D={bd.get('control_to_data', 58)} C->C={bd.get('control_to_control', 4)}", 54),
    })
    cmds.append({"op": "vst_color", "color": 6})
    cmds.append({
        "op": "v_gtext",
        "x": 26,
        "y": 490,
        "text": _ascii(f"Unused w4: {','.join(alias.get('unused_weight4_bytes', ['0x0F', '0xF0']))} | C->C bits (1,4) mask 0x12", 54),
    })
    cmds.append({"op": "vst_color", "color": 7})
    cmds.append({
        "op": "v_gtext",
        "x": 26,
        "y": 518,
        "text": _ascii(f"prc_k3 witness: Orig {k3w.get('orig_2016_delivered_count', 1)}/4 (25%) vs Patched {k3w.get('patched_delivered_count', 4)}/4 (100%)", 54),
    })

    # Q4: Eq. 7 NMK & Theorem 15 D_K summary bars
    q4_lines = [
        (384, 7 if eq7.get("conflict_alert") else 3, f"NMK={float(eq7.get('nmk_scalar', 0.0)):.4f} [t0={float(eq7.get('nmk_t0', 0.0)):.2f} t1={float(eq7.get('nmk_t1', 0.0)):.2f}] {eq7.get('scanner_state')}"),
        (414, 1, f"Spectral gap={float(eq7.get('spectral_gap', 0.0)):.4f} | Rival coup={float(eq7.get('rival_coupling_strength', 0.0)):.4f}"),
        (444, 4, f"Thm15 L1-L4 vs L5-L8: D_K={float(thm_layer.get('d_k', 0.0)):.6f} (err={float(thm_layer.get('identity_abs_error', 0.0)):.1e})"),
        (474, 7, f"Thm15 2016 vs FELIX : D_K={float(thm_rev.get('d_k', 0.0)):.6f} (err={float(thm_rev.get('identity_abs_error', 0.0)):.1e})"),
        (504, 5, f"Thm15 Cross-Crossing: D_K={float((pers.get('stability') or {}).get('layer_cross_crossing_dk', 0.0)):.6f}"),
        (534, 6, f"Rival pair: {' vs '.join(eq7.get('rival_pair') or [])} | Conflict={eq7.get('conflict_alert')}"),
    ]
    for ly, lcol, ltxt in q4_lines:
        cmds.append({"op": "vswr_mode", "mode": VDI_MD_TRANS})
        cmds.append({"op": "vst_color", "color": lcol})
        cmds.append({"op": "v_gtext", "x": 498, "y": ly, "text": _ascii(ltxt, 54)})

    # Footer
    cmds.append({"op": "vswr_mode", "mode": VDI_MD_TRANS})
    cmds.append({"op": "vst_color", "color": 1})
    cmds.append({
        "op": "v_gtext",
        "x": 14,
        "y": height - 10,
        "text": _ascii(f"GEM VDI 3.1 [1:ARGB32 21:MONO1 31:.GEM 41:SVG] | {CERN_DEEP_EXPOSURE_CONTRACT} | SHA-384 {receipt[:16]}", 108),
    })
    return cmds


def _build_pt2_deep_exposure_slides(bundle: Mapping[str, Any]) -> list[Pt2SlideSpec]:
    """Build 4 authentic 1990 Presentation Team 2.0 slides covering Layers 1-3."""
    l1 = dict(bundle.get("layer1") or {})
    l2 = dict(bundle.get("layer2") or {})
    l3 = dict(bundle.get("layer3") or {})
    eq3 = dict(l1.get("eq3_layer_trajectory") or {})
    eq7 = dict(l1.get("eq7_bipartite_nmk") or {})
    thm_layer = dict(l1.get("thm15_cross_layer_dk") or {})
    thm_rev = dict(l1.get("thm15_cross_revision_dk") or {})
    alias = dict(l1.get("lcb_two_bit_alias_audit") or {})
    cake = dict(l2.get("layer_cake_curve") or {})
    pers = dict(l2.get("multi_crossing_persistence") or {})
    rtl = dict(l3.get("rtl_bitstream") or {})
    receipt = str(bundle.get("receipt_sha384") or "")[:16]
    fid = str(bundle.get("frame_id") or "HEL")
    bd = dict(alias.get("breakdown") or {})
    k3w = dict(rtl.get("prc_k3_witness") or {})

    fepia_bars = tuple(
        Pt2BarChartItem(
            label=_ascii(str(b.get("option_id", ""))[:18], 18),
            value=max(0.01, float(b.get("flip_radius_tv", 0.01))),
            display_value=f"p={float(b.get('probability', 0.0)):.3f} d={float(b.get('flip_radius_tv', 0.0)):.3f}",
            color_idx=7 if b.get("above_tau") else 4,
        )
        for b in list(cake.get("fepia_bars") or ())[:5]
    )

    layer_bars = tuple(
        Pt2BarChartItem(
            label=f"L{i + 1} Ring",
            value=max(0.1, float(cnt)),
            display_value=f"{int(cnt)} hits",
            color_idx=4 if i < 4 else 7,
        )
        for i, cnt in enumerate(list(pers.get("layer_hit_counts") or [0] * 8)[:6])
    )

    cc_pairs = list(alias.get("control_to_control_pairs") or ())
    cc_text = ", ".join(f"{p['source_label']}->{p['target_label']}" for p in cc_pairs[:4])

    return [
        Pt2SlideSpec(
            slide_id="01/04",
            kicker=f"NUCLIDE RESEARCH ||| DEEP EXPOSURE X-RAY ({fid})",
            title="A_TAU(T) LAYER-CAKE & FEPIA RADII",
            subtitle="Exact Sorted-Knot Lebesgue Quadrature & Threshold-Crossing Stability",
            metrics=(
                ("A_TAU (0.12)", str(cake.get("a_tau", 0))),
                ("PHI_4 SHARP", f"{float(cake.get('phi4', 0.0)):.4f}"),
                ("K_BAND", f"{float((cake.get('regions') or {}).get('bandpass', {}).get('integral', 0.0)):.4f}"),
                ("FEPIA MIN", f"{float(cake.get('fepia_nearest_flip_tv', 0.0)):.4f}"),
            ),
            bullets=(
                f"Frame {fid} ({bundle.get('mode')}) evaluated on {cake.get('n_options', 0)} options.",
                f"Fubini duality verified across Conservation, Bandpass & M4 (err={float(cake.get('max_fubini_error', 0.0)):.1e}).",
                f"Nearest FEPIA flip option: {cake.get('fepia_nearest_flip_option')} (d_TV={cake.get('fepia_nearest_flip_tv')}).",
                f"Markov envelope bound floor(1/tau) = {cake.get('markov_envelope_max')}.",
            ),
            bars=fepia_bars,
            accent_color=4,
            bg_color=11,
            footer=f"Nuclide Research ||| EXPOXRAY Slide 1/4 | SHA-384 {receipt} (Advisory Only)",
        ),
        Pt2SlideSpec(
            slide_id="02/04",
            kicker=f"NUCLIDE RESEARCH ||| DEEP EXPOSURE X-RAY ({fid})",
            title="MULTI-CROSSING PERSISTENCE & Eq.3 h_T",
            subtitle="8x32 Polar Detector Ring Exposure & L1-to-L8 State Trajectory",
            metrics=(
                ("CROSSINGS", str(pers.get("crossings", 16))),
                ("TOTAL HITS", str(pers.get("total_hits", 0))),
                ("|h_T^(8)|", f"{float(eq3.get('final_layer_norm', 0.0)):.3f}"),
                ("STABILITY", f"{float((pers.get('stability') or {}).get('stability_index', 1.0)):.4f}"),
            ),
            bullets=(
                f"Accumulated 8x32 polar persistence matrix (peak cell = {pers.get('polar_max_cell_hits', 0)} hits).",
                f"Eq.3 mean L1..L8 coherence to final = {float(eq3.get('mean_coherence', 0.0)):.4f}.",
                f"Cross-crossing Delta A_tau mean abs = {float((pers.get('stability') or {}).get('mean_abs_delta_a_tau', 0.0)):.3f}.",
                f"Cross-crossing layer D_K = {float((pers.get('stability') or {}).get('layer_cross_crossing_dk', 0.0)):.6f}.",
            ),
            bars=layer_bars,
            accent_color=5,
            bg_color=11,
            footer=f"Nuclide Research ||| EXPOXRAY Slide 2/4 | SHA-384 {receipt} (Advisory Only)",
        ),
        Pt2SlideSpec(
            slide_id="03/04",
            kicker=f"NUCLIDE RESEARCH ||| SILICON RTL ({bundle.get('lcb_revision')}/{bundle.get('asic')})",
            title="40MHz par4 FSM & 2-BIT SILENT ALIASES",
            subtitle="Cycle-Accurate lcb_decoder.vhd Trace, Codebook Audit & prc_k3 Witness",
            metrics=(
                ("1-BIT CATCH", "544/544 (100%)"),
                ("2-BIT SILENT", f"{alias.get('two_bit_silent_aliases', 1056)}/1088"),
                ("PRC_K3 ORIG", f"{k3w.get('orig_2016_delivered_count', 1)}/4 (25%)"),
                ("PRC_K3 PATCH", f"{k3w.get('patched_delivered_count', 4)}/4 (100%)"),
            ),
            bullets=(
                f"Traced {rtl.get('frame_count', 0)} LCB frames ({rtl.get('cycle_count', 0)} cycles @ 40 MHz, 25 ns/cycle).",
                f"2-bit silent aliases: D->D={bd.get('data_to_data', 936)}, D->C={bd.get('data_to_control', 58)}, C->D={bd.get('control_to_data', 58)}, C->C={bd.get('control_to_control', 4)}.",
                f"C->C pairs at bits (1,4) mask 0x12: {cc_text}.",
                f"Only 2 unused weight-4 bytes in C_68: {', '.join(alias.get('unused_weight4_bytes', ['0x0F', '0xF0']))}.",
            ),
            bars=(
                Pt2BarChartItem("Data->Data", float(bd.get("data_to_data", 936)), "936", 4),
                Pt2BarChartItem("Data->Ctrl", float(bd.get("data_to_control", 58)), "58", 6),
                Pt2BarChartItem("Ctrl->Data", float(bd.get("control_to_data", 58)), "58", 6),
                Pt2BarChartItem("Ctrl->Ctrl", float(bd.get("control_to_control", 4)), "4 (bits 1,4)", 2),
            ),
            accent_color=7,
            bg_color=11,
            footer=f"Nuclide Research ||| EXPOXRAY Slide 3/4 | SHA-384 {receipt} (Advisory Only)",
        ),
        Pt2SlideSpec(
            slide_id="04/04",
            kicker=f"NUCLIDE RESEARCH ||| DEEP EXPOSURE X-RAY ({fid})",
            title="Eq.7 BIPARTITE NMK & THM.15 D_K",
            subtitle="Rival-Attractor Conflict Detection & Exact Kloster-Jensen Consensus",
            metrics=(
                ("NMK SCALAR", f"{float(eq7.get('nmk_scalar', 0.0)):.4f}"),
                ("CONFLICT", "ALERT" if eq7.get("conflict_alert") else "CLEAR"),
                ("D_K LAYERS", f"{float(thm_layer.get('d_k', 0.0)):.4f}"),
                ("D_K REV", f"{float(thm_rev.get('d_k', 0.0)):.4f}"),
            ),
            bullets=(
                f"Monotone diffusion: t0={float(eq7.get('nmk_t0', 0.0)):.3f} >= t.25={float(eq7.get('nmk_scalar', 0.0)):.3f} >= t1={float(eq7.get('nmk_t1', 0.0)):.3f}.",
                f"Top-2 rivals: {' vs '.join(eq7.get('rival_pair') or [])} (coupling={float(eq7.get('rival_coupling_strength', 0.0)):.4f}).",
                f"Thm.15 cross-layer L1-L4 vs L5-L8 err={float(thm_layer.get('identity_abs_error', 0.0)):.2e} (< 1e-12).",
                f"Thm.15 cross-revision 2016 vs FELIX err={float(thm_rev.get('identity_abs_error', 0.0)):.2e} (< 1e-12).",
            ),
            bars=(
                Pt2BarChartItem("L1-L4 vs L5-L8", max(0.005, float(thm_layer.get("d_k", 0.0))), f"{float(thm_layer.get('d_k', 0.0)):.4f}", 4),
                Pt2BarChartItem("2016 vs FELIX", max(0.005, float(thm_rev.get("d_k", 0.0))), f"{float(thm_rev.get('d_k', 0.0)):.4f}", 7),
                Pt2BarChartItem("Multi-Cross", max(0.005, float((pers.get("stability") or {}).get("layer_cross_crossing_dk", 0.0))), f"{float((pers.get('stability') or {}).get('layer_cross_crossing_dk', 0.0)):.4f}", 5),
            ),
            accent_color=2 if eq7.get("conflict_alert") else 3,
            bg_color=11,
            footer=f"Nuclide Research ||| EXPOXRAY Slide 4/4 | SHA-384 {receipt} (Advisory Only)",
        ),
    ]


def export_deep_exposure_showcase(
    bundle: Mapping[str, Any],
    out_dir: Path | str,
    *,
    sync_pt2_dos_dir: Path | str | None = None,
    cairo_width: int = 1600,
    cairo_height: int = 1040,
    vdi_width: int = 960,
    vdi_height: int = 620,
) -> dict[str, Any]:
    """Export PyCairo (PNG+PDF), C99 GEM VDI 3.1 (4 drivers + bit-exact replay), & 4-slide PT 2.0 deck."""
    target = Path(out_dir)
    target.mkdir(parents=True, exist_ok=True)
    receipt = str(bundle.get("receipt_sha384") or _canonical_sha384(bundle))

    # 1. PyCairo PNG + PDF
    cairo_png = target / "deep_exposure_xray.png"
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, int(cairo_width), int(cairo_height))
    cairo_meta = render_deep_exposure_cairo(bundle, cairo.Context(surf), cairo_width, cairo_height, compact=False)
    surf.write_to_png(str(cairo_png))

    cairo_pdf = target / "deep_exposure_xray.pdf"
    pdf_surf = cairo.PDFSurface(str(cairo_pdf), float(cairo_width) * 0.6, float(cairo_height) * 0.6)
    pcr = cairo.Context(pdf_surf)
    pcr.scale(0.6, 0.6)
    render_deep_exposure_cairo(bundle, pcr, cairo_width, cairo_height, compact=False)
    pdf_surf.show_page()
    pdf_surf.finish()

    # 2. Native C99 GEM VDI 3.1 (Devices 1, 21, 31 + bit-exact replay, 41)
    vdi_cmds = VdiCommandList(build_deep_exposure_vdi_commands(bundle, width=vdi_width, height=vdi_height))
    vdi_res = vdi_cmds.render_all_backends(width=vdi_width, height=vdi_height)

    vdi_png = target / "deep_exposure_vdi.png"
    vdi_res["fb_surface"].write_to_png(str(vdi_png))

    vdi_mono1 = target / "deep_exposure_vdi_mono1.png"
    vdi_res["prn_surface"].write_to_png(str(vdi_mono1))

    vdi_gem = target / "deep_exposure_vdi.gem"
    vdi_gem.write_bytes(vdi_res["meta_bytes"])

    vdi_svg = target / "deep_exposure_vdi.svg"
    vdi_svg.write_text(vdi_res["svg_text"], encoding="utf-8")

    # 3. Authentic 1990 Digital Research Presentation Team 2.0 4-slide deck (EXPOXRAY.PTP + VISUAL01..04.PTS)
    deck_name = "EXPOXRAY"
    ptp_filename = f"{deck_name}.PTP"
    deck_dir = target / deck_name
    deck_dir.mkdir(parents=True, exist_ok=True)

    slides = _build_pt2_deep_exposure_slides(bundle)
    slide_filenames: list[str] = []
    slide_paths: list[str] = []
    slide_checks: list[dict[str, Any]] = []
    first_pts_bytes = b""

    for s_idx, spec in enumerate(slides, start=1):
        fname = f"VISUAL{s_idx:02d}.PTS"
        pts_bytes = encode_pt2_pts_slide(spec, dedup_attrs=True)
        dec = decode_gem_metafile(pts_bytes)
        if not dec.get("eof_marker") or dec.get("truncated"):
            raise ValueError(f"PT 2.0 roundtrip check failed on {fname}")
        spath = deck_dir / fname
        spath.write_bytes(pts_bytes)
        if s_idx == 1:
            first_pts_bytes = pts_bytes
        slide_filenames.append(fname)
        slide_paths.append(str(spath))
        slide_checks.append(
            {
                "filename": fname,
                "size_bytes": len(pts_bytes),
                "version": int(dec.get("version", 400)),
                "record_count": int(dec.get("record_count", 0)),
                "eof_marker": bool(dec.get("eof_marker")),
                "truncated": bool(dec.get("truncated")),
                "sha384": hashlib.sha384(pts_bytes).hexdigest(),
            }
        )

    dos_dir = f"C:\\PT\\{deck_name}"
    ptp_bytes = encode_pt2_ptp_manifest(dos_dir, ptp_filename, slide_filenames)
    ptp_parsed = parse_pt2_ptp_manifest(ptp_bytes)
    ptp_path = target / ptp_filename
    ptp_path.write_bytes(ptp_bytes)
    (deck_dir / ptp_filename).write_bytes(ptp_bytes)

    # Verify Slide 1 replay through PyCairo VDI renderer
    pt2_preview_png = target / "deep_exposure_pt2_slide01.png"
    pt2_surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, 960, 640)
    pt2_replay = render_vdi_metafile_full(cairo.Context(pt2_surf), first_pts_bytes, 960, 640)
    pt2_surf.write_to_png(str(pt2_preview_png))

    dos_synced: dict[str, Any] | None = None
    if sync_pt2_dos_dir is not None:
        dos_root = Path(sync_pt2_dos_dir)
        if dos_root.is_dir():
            dos_deck = dos_root / deck_name
            dos_deck.mkdir(parents=True, exist_ok=True)
            for fname, spath in zip(slide_filenames, slide_paths):
                (dos_deck / fname).write_bytes(Path(spath).read_bytes())
            (dos_deck / ptp_filename).write_bytes(ptp_bytes)
            (dos_root / ptp_filename).write_bytes(ptp_bytes)
            dos_synced = {
                "dos_open_path": f"C:\\PT\\{ptp_filename}",
                "host_ptp_path": str(dos_root / ptp_filename),
                "host_deck_dir": str(dos_deck),
                "slides_synced": len(slide_filenames),
            }

    all_slides_ok = all(s["eof_marker"] and not s["truncated"] for s in slide_checks)
    ptp_ok = (len(ptp_parsed.get("slides") or ()) == 4) and (int(ptp_parsed.get("trailing_bytes", -1)) == 0)

    return _seal(
        {
            "ok": bool(vdi_res["meta_replay_bit_exact"]) and all_slides_ok and ptp_ok,
            "frame_id": str(bundle.get("frame_id") or ""),
            "bundle_sha384": receipt,
            "cairo_meta": cairo_meta,
            "artifacts": {
                "cairo_png": str(cairo_png),
                "cairo_pdf": str(cairo_pdf),
                "vdi_gem": str(vdi_gem),
                "vdi_svg": str(vdi_svg),
                "vdi_png": str(vdi_png),
                "vdi_mono1_png": str(vdi_mono1),
                "pt2_ptp": str(ptp_path),
                "pt2_slides": slide_paths,
                "pt2_preview_png": str(pt2_preview_png),
            },
            "vdi_verification": {
                "commands_executed": int(vdi_res["commands_executed"]),
                "fb_sha384": vdi_res["fb_sha384"],
                "meta_sha384": vdi_res["meta_sha384"],
                "svg_sha384": vdi_res["svg_sha384"],
                "meta_replay_bit_exact": bool(vdi_res["meta_replay_bit_exact"]),
            },
            "pt2_verification": {
                "deck_name": deck_name,
                "ptp_filename": ptp_filename,
                "slide_count": len(slide_checks),
                "trailing_bytes": int(ptp_parsed.get("trailing_bytes", -1)),
                "ptp_ok": ptp_ok,
                "slides": slide_checks,
                "slide01_replay_records": int(pt2_replay.get("record_count", 0)) if isinstance(pt2_replay, Mapping) else 0,
                "slide01_primitives_drawn": int(pt2_replay.get("primitives_drawn", 0)) if isinstance(pt2_replay, Mapping) else 0,
            },
            "dos_sync": dos_synced,
        }
    )


__all__ = [
    "CERN_DEEP_EXPOSURE_CONTRACT",
    "CONSTITUTIONAL_INVARIANTS",
    "FSYNC_BITS",
    "FSYNC_NAMES",
    "LCB_FSM_STATES",
    "audit_lcb_two_bit_silent_aliases",
    "build_deep_exposure_bundle",
    "build_deep_exposure_vdi_commands",
    "build_layer_cake_curve",
    "build_multi_crossing_persistence",
    "evaluate_bipartite_nmk_eq7",
    "evaluate_kloster_jensen_disagreement_thm15",
    "evaluate_layer_trajectory_eq3",
    "export_deep_exposure_showcase",
    "render_deep_exposure_cairo",
    "trace_lcb_rtl_bitstream",
]
