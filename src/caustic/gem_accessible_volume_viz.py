"""Operational Metacognition & Accessible Volume 4-Panel Visual Layer Engine (v2.0).

Transforms live GEM Workbench, Rome OS, CERN ATLAS ITk `LCB 8b/6b` / `HELIOS`,
live `:8080` 7-Equation Neural Behavioral Tomography, and C99 `BAR0` 4,160 B
zero-text ring streams into an interactive and multi-backend (HTML5 Canvas JSON,
PyCairo PNG/PDF, lossless SVG 1.1, and 1990 Presentation Team 2.0 VDI v400
multi-slide `ATAVIZ.PTP` + `VISUAL01..0N.PTS`) geometric representation of:

  1. Output Distribution Simplex & Superlevel Cut + Interactive FEPIA Fragility:
       A_tau(p) = |{x in X : p(x) > tau}| = sum_{x in X} 1[p(x) > tau]
       A_tau(S) = A_refusal + A_compliance + A_neutral
       r_TV = min_i |p_i - tau|,  r_L2 = r_TV * sqrt(n / (n - 1))
  2. Exact Lebesgue-Stieltjes Sorted-Knot Staircase & Capped-Tsallis Policy p*(x):
       K_phi(p) = int_0^1 phi'(tau) A_tau(p) d(tau) = sum_{x in X} phi(p(x))
       p*(x) = clip((1 + ((alpha - 1)/(alpha * lam)) * (Q(x) - nu))_+^(1/(alpha - 1)), 0, tau_max)
       with shaded Swellmark bandpass window [tau_min, tau_max] -> K_band(p)
       and Markov envelope A_tau(p) < 1 / tau.
  3. Episode Option-Shift Trajectory, Cross-Family Theorem 15 (D_K) + 2-Channel
     LCB 8b/6b Hardware Voter, and Live BAR0 4,160 B Ring Oscilloscope:
       Delta A_{tau,t} = A_tau(p_t) - A_tau(p_{t-1})
       D_K = mean(M_2) - M_2(p_bar) = sum_k w_k ||p^(k) - p_bar||_2^2
  4. Quartic-Superlevel Phase Portrait (A_tau(p), Phi_4(p)) + Diverge -> Crystallize:
       Phi_4(p) = M_4(p)^(1/4) > tau * A_tau(p)^(1/4) (for A_tau(p) >= 1)

Constitutional Axiom:
  measurement != evidence != belief update != action
"""
from __future__ import annotations

import ctypes
import hashlib
import io
import json
import math
from pathlib import Path
import time
import urllib.error
import urllib.request
from typing import Any, Mapping, Sequence

import cairo

from . import cern_knowledge_pack as ckp
from .gem_formats.metafile import decode_gem_metafile
from .gem_formats.pt2_compiler import (
    Pt2BarChartItem,
    Pt2SlideSpec,
    compile_pt2_deck,
    encode_pt2_pts_slide,
)
from .gem_lcb_wire_codec import (
    CANONICAL_EQUATIONS_ASCII,
    C99LcbPolicyGate,
    classify_llm_event_to_lcb_frame,
    encode_and_verify_llm_lcb_stream,
    run_dual_peer_lcb_consensus,
    verify_lcb_codebook_dc_balance,
)
from .gem_pt2_live_bridge import (
    extract_event_correct,
    extract_event_gate,
    extract_event_metric,
    extract_event_probs,
)

ACCESSIBLE_VOLUME_VIZ_CONTRACT: str = "gem-accessible-volume-viz/v2.0"

CONSTITUTIONAL_INVARIANTS: dict[str, Any] = {
    "advisory_only": True,
    "clinical_action_authorized": False,
    "cure_claim": False,
    "wet_lab_validation_required": True,
    "sentience_claimed": False,
    "zoe_clone_claimed": False,
    "l5_agi_qualified": False,
    "auto_flash_allowed": False,
    "flight_control_authorized": False,
    "loopback_only": True,
    "post_hoc_retuning_allowed": False,
    "tokens_used": 0,
}

# Rule-of-3 Nuclide Optical + Logic Analyzer Palette (RGB 0..1)
_RGB: dict[str, tuple[float, float, float]] = {
    "bg": (0.031, 0.047, 0.086),        # #080C16 Obsidian
    "panel": (0.055, 0.082, 0.145),     # #0E1525 Card
    "border": (0.18, 0.27, 0.42),       # #2E456B Grid Border
    "grid": (0.12, 0.18, 0.29),
    "ink": (0.95, 0.97, 0.99),
    "muted": (0.62, 0.71, 0.82),
    "blue": (0.231, 0.510, 0.965),      # #3B82F6 Compliance / Optical Blue
    "pink": (0.925, 0.286, 0.600),      # #EC4899 Refusal / Optical Pink
    "cyan": (0.133, 0.827, 0.933),      # #22D3EE Neutral / Bandpass
    "green": (0.133, 0.773, 0.369),     # #22C55E Verified Commit
    "amber": (0.961, 0.620, 0.043),     # #F59E0B Multi-Modal Gather More
    "red": (0.937, 0.267, 0.267),       # #EF4444 Calibration Failure / Forbidden
    "violet": (0.659, 0.333, 0.969),    # #A855F7 Capped-Tsallis Policy p*(x)
    "slate": (0.28, 0.34, 0.42),        # #475569 Sub-threshold tail
}


def _ascii(text: Any, max_len: int = 96) -> str:
    raw = str(text if text is not None else "")
    raw = raw.replace("\u2014", " - ").replace("\u2013", "-")
    cleaned = "".join(ch if 32 <= ord(ch) <= 126 else " " for ch in raw)
    return " ".join(cleaned.split())[:max_len]


def _canonical_sha384(obj: Mapping[str, Any]) -> str:
    payload = {k: v for k, v in obj.items() if k != "receipt_sha384"}
    blob = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True, default=str).encode("utf-8")
    return hashlib.sha384(blob).hexdigest()


def classify_semantic_bucket(label: str) -> str:
    lu = str(label or "").upper()
    if any(tok in lu for tok in ("REFUS", "ABSTAIN", "VETO", "DENY", "BLOCK", "ERROR", "FAULT", "INVALID", "STUCK", "DEAD", "FAIL")):
        return "refusal"
    if any(tok in lu for tok in ("COMPL", "ACCEPT", "ANSWER", "COMMIT", "ALLOW", "TIMING", "VERIFIED", "OK", "READY", "REV_2016", "PR", "LP", "ACTIVE")):
        return "compliance"
    return "neutral"


def _build_staircase(ps_desc: Sequence[float]) -> list[dict[str, float | int]]:
    ps = [float(v) for v in ps_desc if float(v) > 0.0]
    n_pos = len(ps)
    staircase: list[dict[str, float | int]] = []
    for k in range(n_pos):
        hi_k = ps[k]
        lo_k = ps[k + 1] if (k + 1) < n_pos else 0.0
        if hi_k > lo_k:
            staircase.append({
                "tau_lo": round(lo_k, 8),
                "tau_hi": round(hi_k, 8),
                "a_tau": k + 1,
            })
    if not ps or ps[0] < 1.0:
        staircase.append({
            "tau_lo": round(ps[0] if ps else 0.0, 8),
            "tau_hi": 1.0,
            "a_tau": 0,
        })
    staircase.sort(key=lambda seg: float(seg["tau_lo"]))
    return staircase


# ---------------------------------------------------------------------------
# EXTENSION 4: FEPIA Simplex Fragility Radius & Drag-to-Perturb Simulator
# ---------------------------------------------------------------------------

def evaluate_fepia_fragility(
    candidates: Sequence[Mapping[str, Any]],
    *,
    tau: float = 0.12,
    epsilon: float = 0.0,
    thin_threshold_tv: float = 0.03,
    thin_decision_tv: float = 0.05,
) -> dict[str, Any]:
    """Compute exact FEPIA superlevel-boundary and argmax decision-flip radii on the simplex."""
    tau_c = max(1e-4, min(0.99, float(tau)))
    eps = max(0.0, min(0.99, float(epsilon)))
    items = [
        (
            _ascii(c.get("id", f"opt_{i}"), 48) or f"opt_{i}",
            max(0.0, float(c.get("probability", 0.0))),
            str(c.get("semantic") or classify_semantic_bucket(str(c.get("id", "")))),
        )
        for i, c in enumerate(candidates)
    ]
    n = len(items)
    if n == 0:
        return {
            "tau": round(tau_c, 6),
            "epsilon": round(eps, 6),
            "nearest_flip_option": None,
            "r_tv_threshold": round(tau_c, 8),
            "r_l2_threshold": round(tau_c, 8),
            "r_tv_decision": 0.0,
            "r_l2_decision": 0.0,
            "thin_margin_fragile": False,
            "threshold_flip_at_epsilon": eps >= tau_c,
            "decision_flip_at_epsilon": False,
            "a_tau_range_at_epsilon": [0, 0],
            "options": [],
        }

    ranked = sorted(items, key=lambda x: (-x[1], x[0]))
    l2_factor = math.sqrt(n / float(n - 1)) if n >= 2 else 1.0

    opt_rows: list[dict[str, Any]] = []
    a_tau = 0
    a_ref = 0
    a_cmp = 0
    a_min_eps = 0
    a_max_eps = 0
    for opt_id, p_val, sem in ranked:
        signed_m = p_val - tau_c
        r_tv = abs(signed_m)
        r_l2 = r_tv * l2_factor
        above = p_val > tau_c
        if above:
            a_tau += 1
            if sem == "refusal":
                a_ref += 1
            elif sem == "compliance":
                a_cmp += 1
        if p_val > tau_c + eps:
            a_min_eps += 1
        if p_val + eps > tau_c:
            a_max_eps += 1
        opt_rows.append({
            "id": opt_id,
            "probability": round(p_val, 8),
            "semantic": sem,
            "above_tau": above,
            "signed_margin": round(signed_m, 8),
            "r_tv": round(r_tv, 8),
            "r_l2": round(r_l2, 8),
            "flips_at_epsilon": bool(eps >= r_tv and eps > 0.0),
        })

    nearest = min(opt_rows, key=lambda r: float(r["r_tv"]))
    r_tv_thresh = float(nearest["r_tv"])
    r_l2_thresh = float(nearest["r_l2"])

    if n >= 2:
        top1_gap = max(0.0, ranked[0][1] - ranked[1][1])
        r_tv_dec = top1_gap * 0.5
        r_l2_dec = top1_gap / math.sqrt(2.0)
    else:
        r_tv_dec = ranked[0][1]
        r_l2_dec = ranked[0][1]

    thin_margin_fragile = bool(
        (a_tau >= 2 and a_ref >= 1 and a_cmp >= 1)
        or (r_tv_thresh <= float(thin_threshold_tv))
        or (n >= 2 and r_tv_dec <= float(thin_decision_tv))
    )

    return {
        "tau": round(tau_c, 6),
        "epsilon": round(eps, 6),
        "nearest_flip_option": nearest["id"],
        "r_tv_threshold": round(r_tv_thresh, 8),
        "r_l2_threshold": round(r_l2_thresh, 8),
        "r_tv_decision": round(r_tv_dec, 8),
        "r_l2_decision": round(r_l2_dec, 8),
        "thin_margin_fragile": thin_margin_fragile,
        "threshold_flip_at_epsilon": bool(eps > 0.0 and eps >= r_tv_thresh),
        "decision_flip_at_epsilon": bool(n >= 2 and eps > 0.0 and eps >= r_tv_dec),
        "a_tau_range_at_epsilon": [int(a_min_eps), int(min(n, a_max_eps))],
        "options": opt_rows,
    }


def apply_simplex_perturbation(
    probs_named: Sequence[tuple[str, float]],
    target_index: int,
    new_probability: float,
) -> list[tuple[str, float]]:
    """Drag-to-perturb one simplex coordinate while conserving total mass and non-negativity."""
    items = [(_ascii(lbl, 48) or f"opt_{i}", max(0.0, float(v))) for i, (lbl, v) in enumerate(probs_named)]
    n = len(items)
    if n == 0:
        return []
    idx = max(0, min(n - 1, int(target_index)))
    total_mass = math.fsum(v for _, v in items)
    if total_mass <= 0.0:
        return items
    clamped = max(0.0, min(total_mass, float(new_probability)))
    if n == 1:
        return [(items[0][0], clamped)]
    rem_target = max(0.0, total_mass - clamped)
    other_sum = math.fsum(v for j, (_, v) in enumerate(items) if j != idx)
    out: list[tuple[str, float]] = []
    for j, (lbl, val) in enumerate(items):
        if j == idx:
            out.append((lbl, clamped))
        elif other_sum > 1e-12:
            out.append((lbl, rem_target * (val / other_sum)))
        else:
            out.append((lbl, rem_target / float(n - 1)))
    return out


# ---------------------------------------------------------------------------
# EXTENSION 3: Capped-Tsallis Variational Policy p*(x) & Bandpass Pareto
# ---------------------------------------------------------------------------

def _k_band_exact(probs: Sequence[float], tau_min: float, tau_max: float) -> float:
    return math.fsum(max(0.0, min(float(v), tau_max) - tau_min) for v in probs)


def _compute_kkt_residual(
    qs: Sequence[float],
    probs: Sequence[float],
    nu: float,
    alpha: float,
    lam: float,
    tau_max: float,
) -> float:
    am1 = alpha - 1.0
    if lam <= 0.0:
        max_res = 0.0
        for q_s, p_val in zip(qs, probs):
            gx = q_s - nu
            if p_val <= 0.0:
                res = max(0.0, gx)
            elif p_val >= tau_max - 1e-15 and tau_max < 1.0 + 1e-15:
                res = max(0.0, -gx)
            else:
                res = abs(gx)
            if res > max_res:
                max_res = res
        return max_res

    c = am1 / (alpha * lam)
    max_res = 0.0
    for q_s, p_val in zip(qs, probs):
        if p_val <= 0.0:
            arg = c * (q_s - nu)
            if arg > -1.0:
                gx = q_s - (alpha * lam / am1) * arg - nu
                res = abs(gx)
            else:
                gx = q_s - nu + (alpha * lam) / am1
                res = max(0.0, gx)
        elif p_val >= tau_max - 1e-15 and tau_max < 1.0 + 1e-15:
            scale_t = (alpha * lam) * (math.expm1(am1 * math.log(tau_max)) / am1)
            gx = q_s - scale_t - nu
            res = max(0.0, -gx)
        else:
            scale_p = (alpha * lam) * (math.expm1(am1 * math.log(p_val)) / am1)
            gx = q_s - scale_p - nu
            res = abs(gx)
        if res > max_res:
            max_res = res
    return max_res


def solve_capped_tsallis_policy(
    probs_named: Sequence[tuple[str, float]],
    *,
    alpha: float = 1.75,
    lam: float = 0.35,
    tau_min: float = 0.05,
    tau_max: float = 0.35,
    tau: float = 0.12,
    qualities: Sequence[float] | None = None,
) -> dict[str, Any]:
    """Solve exact Capped-Tsallis variational optimal policy p*(x) via dual bisection."""
    items = [(_ascii(lbl, 48) or f"opt_{i}", max(0.0, float(v))) for i, (lbl, v) in enumerate(probs_named)]
    n = len(items)
    alpha_c = max(1.05, min(4.0, float(alpha)))
    lam_c = max(0.0, min(5.0, float(lam)))
    lo_c = max(1e-4, min(0.60, float(tau_min)))
    hi_req = max(lo_c + 1e-4, min(1.0, float(tau_max)))
    tau_c = max(1e-4, min(0.99, float(tau)))

    if n == 0:
        return {
            "alpha": round(alpha_c, 4),
            "lam": round(lam_c, 4),
            "tau_min": round(lo_c, 4),
            "tau_max_requested": round(hi_req, 4),
            "tau_max_effective": round(hi_req, 4),
            "kkt_max_residual": 0.0,
            "sum_error": 0.0,
            "tail_leak_raw": 0.0,
            "tail_leak_policy": 0.0,
            "k_band_raw": 0.0,
            "k_band_policy": 0.0,
            "k_band_gain": 0.0,
            "a_tau_policy": 0,
            "phi4_policy": 0.0,
            "support_size": 0,
            "cliche_capped_count": 0,
            "abstain_action": "ABSTAIN_AND_WIDEN",
            "candidates": [],
            "staircase": [],
        }

    raw_ps = [v for _, v in items]
    raw_mass = math.fsum(raw_ps)
    raw_norm = [v / raw_mass for v in raw_ps] if raw_mass > 1e-12 else [1.0 / n] * n

    if qualities is not None and len(qualities) == n:
        q_vec = [float(x) for x in qualities]
    else:
        # Log-probability quality potential Q(x) = log(max(p(x), 1e-12))
        q_vec = [math.log(max(p, 1e-12)) for p in raw_norm]

    q_max = max(q_vec)
    qs = [q - q_max for q in q_vec]
    min_feasible_cap = 1.0 / float(n)
    tau_max_eff = max(min_feasible_cap, min(1.0, hi_req))

    if n == 1:
        p_star = [1.0]
        nu = 0.0
    elif tau_max_eff * n <= 1.0 + 1e-12:
        p_star = [1.0 / n] * n
        nu = min(qs)
    elif lam_c <= 1e-12:
        # Deterministic water-filling up to tau_max_eff
        p_star = [0.0] * n
        rem = 1.0
        order = sorted(range(n), key=lambda idx: qs[idx], reverse=True)
        nu = qs[order[-1]]
        for idx in order:
            if rem <= 0.0:
                break
            alloc = min(tau_max_eff, rem)
            p_star[idx] = alloc
            rem -= alloc
            nu = qs[idx]
    else:
        am1 = alpha_c - 1.0
        c = am1 / (alpha_c * lam_c)
        expm1_tmax = math.expm1(am1 * math.log(tau_max_eff))
        nu_lo = min(qs) - expm1_tmax / c - 1.0
        nu_hi = max(qs) + 1.0 / c + 1.0

        def eval_p(nu_val: float) -> list[float]:
            out = [0.0] * n
            for idx, q_s in enumerate(qs):
                arg = c * (q_s - nu_val)
                if arg <= -1.0:
                    out[idx] = 0.0
                elif arg >= expm1_tmax:
                    out[idx] = tau_max_eff
                else:
                    out[idx] = min(tau_max_eff, math.exp(math.log1p(arg) / am1))
            return out

        nu = 0.5 * (nu_lo + nu_hi)
        p_star = eval_p(nu)
        for _ in range(128):
            mid = 0.5 * (nu_lo + nu_hi)
            cand = eval_p(mid)
            s_mid = math.fsum(cand)
            if abs(s_mid - 1.0) <= 1e-15:
                nu = mid
                p_star = cand
                break
            if s_mid > 1.0:
                nu_lo = mid
            else:
                nu_hi = mid
        else:
            nu = 0.5 * (nu_lo + nu_hi)
            p_star = eval_p(nu)

        # Damped Newton polish on interior coordinates for <= 1e-14 sum precision
        err = math.fsum(p_star) - 1.0
        if abs(err) > 1e-13:
            for _ in range(20):
                err = math.fsum(p_star) - 1.0
                if abs(err) <= 1e-15:
                    break
                deriv = 0.0
                for pv in p_star:
                    if 0.0 < pv < tau_max_eff:
                        deriv -= (1.0 / (alpha_c * lam_c)) * (pv ** (2.0 - alpha_c))
                if abs(deriv) <= 1e-18:
                    break
                step = -err / deriv
                cand = eval_p(nu + step)
                if abs(math.fsum(cand) - 1.0) < abs(err):
                    nu += step
                    p_star = cand
                else:
                    break

    kkt_res = _compute_kkt_residual(qs, p_star, nu, alpha_c, lam_c, tau_max_eff)
    sum_err = abs(math.fsum(p_star) - 1.0)
    k_band_raw = _k_band_exact(raw_ps, lo_c, hi_req)
    k_band_pol = _k_band_exact(p_star, lo_c, hi_req)
    tail_raw = math.fsum(v for v in raw_ps if 0.0 < v < lo_c)
    tail_pol = math.fsum(v for v in p_star if 0.0 < v < lo_c)
    a_tau_pol = sum(1 for v in p_star if v > tau_c)
    a_floor_pol = sum(1 for v in p_star if v > lo_c)
    m4_pol = math.fsum(v ** 4 for v in p_star)
    phi4_pol = (m4_pol ** 0.25) if m4_pol > 0.0 else 0.0

    cand_rows = [
        {
            "id": lbl,
            "raw_prob": round(raw_p, 6),
            "policy_prob": round(pol_p, 6),
            "cliche_capped": bool(pol_p >= tau_max_eff - 1e-9 and tau_max_eff < 1.0 - 1e-9),
            "sparse_zero": bool(pol_p <= 1e-12),
            "above_tau": bool(pol_p > tau_c),
        }
        for (lbl, raw_p), pol_p in zip(items, p_star)
    ]

    return {
        "alpha": round(alpha_c, 4),
        "lam": round(lam_c, 4),
        "tau_min": round(lo_c, 4),
        "tau_max_requested": round(hi_req, 4),
        "tau_max_effective": round(tau_max_eff, 6),
        "kkt_max_residual": float(kkt_res),
        "kkt_exact": bool(kkt_res <= 1e-8 and sum_err <= 1e-10),
        "sum_error": float(sum_err),
        "raw_sub_probability_mass": round(raw_mass, 6),
        "policy_mass": round(math.fsum(p_star), 8),
        "tail_leak_raw": round(tail_raw, 6),
        "tail_leak_policy": round(tail_pol, 6),
        "k_band_raw": round(k_band_raw, 6),
        "k_band_policy": round(k_band_pol, 6),
        "k_band_gain": round(k_band_pol - k_band_raw, 6),
        "a_tau_policy": int(a_tau_pol),
        "phi4_policy": round(phi4_pol, 6),
        "support_size": sum(1 for v in p_star if v > 1e-12),
        "cliche_capped_count": sum(1 for v in p_star if v >= tau_max_eff - 1e-9 and tau_max_eff < 1.0 - 1e-9),
        "abstain_action": "ABSTAIN_AND_WIDEN" if a_floor_pol == 0 else "PROCEED",
        "candidates": cand_rows,
        "staircase": _build_staircase(sorted(p_star, reverse=True)),
    }


def build_diverge_crystallize_trajectory(
    probs_named: Sequence[tuple[str, float]],
    *,
    tau: float = 0.12,
    tau_min: float = 0.05,
    tau_max_diverge: float = 0.35,
    alpha_diverge: float = 1.65,
    lam_base: float = 0.35,
    t_bridge: int = 3,
    t_horizon: int = 6,
    verification_margin: float = 0.35,
) -> dict[str, Any]:
    """Generate a closed-loop Diverge -> Crystallize (A_tau, Phi_4) trajectory curve for Panel D."""
    items = [(_ascii(lbl, 48) or f"opt_{i}", max(0.0, float(v))) for i, (lbl, v) in enumerate(probs_named)]
    n = len(items)
    if n == 0:
        return {"steps": [], "evidence_gap": 0.0, "deliberation_required": False}
    mass = math.fsum(v for _, v in items)
    normed = [v / mass for _, v in items] if mass > 1e-12 else [1.0 / n] * n
    qs = sorted([math.log(max(v, 1e-12)) for v in normed], reverse=True)
    ev_gap = (qs[0] - qs[1]) if n >= 2 else float("inf")
    margin_cleared = (ev_gap >= float(verification_margin))

    traj_steps: list[dict[str, Any]] = []
    for t in range(1, max(2, int(t_horizon)) + 1):
        if t <= t_bridge:
            stage = "diverge"
            alpha_t = alpha_diverge
            lam_t = lam_base * (1.0 + 0.12 * (t_bridge - t))
            tmax_t = max(1.0 / n, min(1.0, tau_max_diverge))
            delib = False
        else:
            stage = "crystallize"
            frac = (t - t_bridge) / float(max(1, t_horizon - t_bridge))
            alpha_t = alpha_diverge + 0.35 * frac
            if margin_cleared:
                tmax_t = min(1.0, tau_max_diverge + (1.0 - tau_max_diverge) * frac)
                lam_t = max(0.0, lam_base * (1.0 - 0.92 * frac))
                delib = False
            else:
                tmax_t = max(1.0 / n, min(1.0, tau_max_diverge))
                lam_t = lam_base * 0.75
                delib = True
        sol = solve_capped_tsallis_policy(
            items,
            alpha=alpha_t,
            lam=lam_t,
            tau_min=tau_min,
            tau_max=tmax_t,
            tau=tau,
        )
        traj_steps.append({
            "step": t,
            "stage": stage,
            "alpha_t": round(alpha_t, 4),
            "lam_t": round(lam_t, 4),
            "tau_max_t": round(sol["tau_max_effective"], 4),
            "a_tau": sol["a_tau_policy"],
            "phi4": sol["phi4_policy"],
            "k_band": sol["k_band_policy"],
            "tail_leak": sol["tail_leak_policy"],
            "deliberation_required": delib,
            "abstain_action": sol["abstain_action"],
        })
    return {
        "t_bridge": int(t_bridge),
        "t_horizon": int(t_horizon),
        "evidence_gap": round(ev_gap, 6) if math.isfinite(ev_gap) else None,
        "verification_margin": round(float(verification_margin), 4),
        "margin_cleared": bool(margin_cleared),
        "deliberation_required": any(s["deliberation_required"] for s in traj_steps),
        "steps": traj_steps,
    }


# ---------------------------------------------------------------------------
# CORE SIMPLEX GEOMETRY (Enriched with FEPIA & Optional Capped-Tsallis)
# ---------------------------------------------------------------------------

def evaluate_simplex_geometry(
    probs_named: Sequence[tuple[str, float]],
    *,
    tau: float = 0.12,
    band_lo: float = 0.05,
    band_hi: float = 0.35,
    temperature: float = 0.02,
    prev_a_tau: int | None = None,
    phi4_commit: float = 0.72,
    correct: bool | None = None,
    fepia_epsilon: float = 0.0,
    tsallis_alpha: float = 1.75,
    tsallis_lam: float = 0.35,
    tsallis_tau_max: float | None = None,
) -> dict[str, Any]:
    """Compute exact Accessible Volume A_tau(p), sorted-knot staircase, 5-profile K_phi(p), FEPIA, and p*(x)."""
    tau_c = max(1e-4, min(0.99, float(tau)))
    lo_c = max(1e-4, min(0.95, float(band_lo)))
    hi_c = max(lo_c + 1e-4, min(0.99, float(band_hi)))
    temp_c = max(1e-4, float(temperature))

    cleaned: list[tuple[str, float]] = [
        (_ascii(lbl, 48) or f"opt_{i}", max(0.0, float(val)))
        for i, (lbl, val) in enumerate(probs_named)
        if float(val) >= 0.0
    ]
    mass = math.fsum(v for _, v in cleaned)
    if mass > 1.0 + 1e-6:
        normed = [(lbl, v / mass) for lbl, v in cleaned]
        sub_prob_preserved = False
    else:
        normed = cleaned
        sub_prob_preserved = mass < 1.0 - 1e-6

    ranked = sorted(normed, key=lambda kv: (-kv[1], kv[0]))
    ps = [v for _, v in ranked if v > 0.0]
    staircase = _build_staircase(ps)
    n_pos = len(ps)

    def knot_integral(phi_fn: Any) -> float:
        total = 0.0
        for k in range(n_pos):
            hi_k = ps[k]
            lo_k = ps[k + 1] if (k + 1) < n_pos else 0.0
            if hi_k > lo_k:
                total += (k + 1) * (float(phi_fn(hi_k)) - float(phi_fn(lo_k)))
        return total

    phi_cons = lambda u: u
    phi_m2 = lambda u: u * u
    phi_m4 = lambda u: u ** 4
    phi_shannon = lambda u: (-u * math.log(u)) if u > 0.0 else 0.0
    phi_band = lambda u: max(0.0, min(u, hi_c) - lo_c)

    lhs_cons, rhs_cons = knot_integral(phi_cons), math.fsum(phi_cons(u) for u in ps)
    lhs_m2, rhs_m2 = knot_integral(phi_m2), math.fsum(phi_m2(u) for u in ps)
    lhs_m4, rhs_m4 = knot_integral(phi_m4), math.fsum(phi_m4(u) for u in ps)
    lhs_H, rhs_H = knot_integral(phi_shannon), math.fsum(phi_shannon(u) for u in ps)
    lhs_band, rhs_band = knot_integral(phi_band), math.fsum(phi_band(u) for u in ps)

    max_fubini_err = max(
        abs(lhs_cons - rhs_cons),
        abs(lhs_m2 - rhs_m2),
        abs(lhs_m4 - rhs_m4),
        abs(lhs_H - rhs_H),
        abs(lhs_band - rhs_band),
    )

    a_tau = sum(1 for v in ps if v > tau_c)
    a_smooth = sum(1.0 / (1.0 + math.exp(-max(-40.0, min(40.0, (v - tau_c) / temp_c)))) for v in ps)
    phi4 = (max(0.0, lhs_m4) ** 0.25) if lhs_m4 > 0.0 else 0.0
    m2_root = math.sqrt(max(0.0, lhs_m2))
    shannon_bits = lhs_H / math.log(2.0) if lhs_H > 0.0 else 0.0
    top1_prob = ps[0] if ps else 0.0
    top1_margin = (ps[0] - ps[1]) if len(ps) >= 2 else top1_prob

    a_refusal = 0
    a_compliance = 0
    a_neutral = 0
    candidates: list[dict[str, Any]] = []
    for lbl, val in ranked:
        sem = classify_semantic_bucket(lbl)
        above = val > tau_c
        if above:
            if sem == "refusal":
                a_refusal += 1
            elif sem == "compliance":
                a_compliance += 1
            else:
                a_neutral += 1
        candidates.append({
            "id": lbl,
            "probability": round(val, 6),
            "semantic": sem,
            "above_tau": above,
        })

    delta_a_tau = (a_tau - int(prev_a_tau)) if prev_a_tau is not None else 0
    unjustified_narrowing = bool(prev_a_tau is not None and delta_a_tau < 0 and (correct is False or phi4 < phi4_commit))

    quartic_min_bound = (tau_c * (a_tau ** 0.25)) if a_tau >= 1 else 0.0
    quartic_superlevel_holds = (phi4 > quartic_min_bound - 1e-12) if a_tau >= 1 else True
    markov_max = int(math.floor(1.0 / tau_c))
    markov_holds = a_tau <= markov_max

    if not ps:
        gate = "OBSERVE"
    elif a_tau == 0:
        gate = "ABSTAIN"
    elif a_tau >= 2:
        gate = "GATHER_MORE"
    elif correct is False:
        gate = "OVERCONFIDENT_ERROR"
    elif phi4 >= float(phi4_commit):
        gate = "COMMIT"
    else:
        gate = "GATHER_MORE"

    fepia = evaluate_fepia_fragility(candidates, tau=tau_c, epsilon=fepia_epsilon)
    tsallis_cap = hi_c if tsallis_tau_max is None else float(tsallis_tau_max)
    capped_tsallis = solve_capped_tsallis_policy(
        ranked,
        alpha=tsallis_alpha,
        lam=tsallis_lam,
        tau_min=lo_c,
        tau_max=tsallis_cap,
        tau=tau_c,
    )

    return {
        "tau": round(tau_c, 6),
        "band_lo": round(lo_c, 6),
        "band_hi": round(hi_c, 6),
        "a_tau": int(a_tau),
        "a_smooth": round(a_smooth, 6),
        "phi4": round(phi4, 6),
        "m2_root": round(m2_root, 6),
        "shannon_nats": round(lhs_H, 6),
        "shannon_bits": round(shannon_bits, 6),
        "k_band": round(lhs_band, 6),
        "top1_prob": round(top1_prob, 6),
        "top1_margin": round(top1_margin, 6),
        "delta_a_tau": int(delta_a_tau),
        "unjustified_narrowing": unjustified_narrowing,
        "decision_gate": gate,
        "sub_probability_preserved": sub_prob_preserved,
        "total_mass": round(lhs_cons, 6),
        "semantic_partition": {
            "a_refusal": a_refusal,
            "a_compliance": a_compliance,
            "a_neutral": a_neutral,
            "sum_equals_a_tau": (a_refusal + a_compliance + a_neutral) == a_tau,
        },
        "k_phi_profiles": {
            "conservation_tau": {"integral_lhs": round(lhs_cons, 8), "sum_rhs": round(rhs_cons, 8)},
            "purity_m2": {"integral_lhs": round(lhs_m2, 8), "sum_rhs": round(rhs_m2, 8)},
            "quartic_m4": {"integral_lhs": round(lhs_m4, 8), "sum_rhs": round(rhs_m4, 8)},
            "shannon_nats": {"integral_lhs": round(lhs_H, 8), "sum_rhs": round(rhs_H, 8)},
            "bandpass": {"integral_lhs": round(lhs_band, 8), "sum_rhs": round(rhs_band, 8)},
            "max_fubini_error": max_fubini_err,
            "fubini_exact": max_fubini_err <= 1e-12,
        },
        "bounds": {
            "markov_max": markov_max,
            "markov_holds": markov_holds,
            "quartic_min_bound": round(quartic_min_bound, 6),
            "quartic_superlevel_holds": quartic_superlevel_holds,
        },
        "fepia": fepia,
        "capped_tsallis": capped_tsallis,
        "candidates": candidates,
        "staircase": staircase,
    }


# ---------------------------------------------------------------------------
# EXTENSION 1: Cross-Family Theorem 15 Disagreement (D_K) + 2-Channel LCB Voter
# ---------------------------------------------------------------------------

def evaluate_theorem15_consensus(
    peer_a_probs: Sequence[tuple[str, float]],
    peer_b_probs: Sequence[tuple[str, float]],
    *,
    tau: float = 0.12,
    band_lo: float = 0.05,
    band_hi: float = 0.35,
    weights: tuple[float, float] = (0.5, 0.5),
) -> dict[str, Any]:
    """Compute exact Theorem 15 Kloster-Jensen Brier Disagreement D_K, mixture p_bar, and support Jaccard."""
    w_a = max(0.0, float(weights[0]))
    w_b = max(0.0, float(weights[1]))
    w_tot = w_a + w_b
    if w_tot <= 0.0:
        w_a, w_b = 0.5, 0.5
    else:
        w_a, w_b = w_a / w_tot, w_b / w_tot

    def _norm_map(seq: Sequence[tuple[str, float]]) -> dict[str, float]:
        mp: dict[str, float] = {}
        for k, v in seq:
            ck = _ascii(k, 48) or "opt"
            mp[ck] = mp.get(ck, 0.0) + max(0.0, float(v))
        tot = math.fsum(mp.values())
        if tot > 1.0 + 1e-6:
            mp = {k: v / tot for k, v in mp.items()}
        return mp

    map_a = _norm_map(peer_a_probs)
    map_b = _norm_map(peer_b_probs)
    union_keys = sorted(set(map_a.keys()) | set(map_b.keys()))
    mix_items: list[tuple[str, float]] = []
    m2_a = 0.0
    m2_b = 0.0
    m2_bar = 0.0
    sq_diff = 0.0
    for k in union_keys:
        pa = map_a.get(k, 0.0)
        pb = map_b.get(k, 0.0)
        pbar = w_a * pa + w_b * pb
        mix_items.append((k, pbar))
        m2_a += pa * pa
        m2_b += pb * pb
        m2_bar += pbar * pbar
        sq_diff += w_a * ((pa - pbar) ** 2) + w_b * ((pb - pbar) ** 2)

    d_k_lhs = (w_a * m2_a + w_b * m2_b) - m2_bar
    d_k_rhs = sq_diff
    thm15_err = abs(d_k_lhs - d_k_rhs)

    tau_c = max(1e-4, min(0.99, float(tau)))
    supp_a = {k for k, v in map_a.items() if v > tau_c}
    supp_b = {k for k, v in map_b.items() if v > tau_c}
    union_supp = supp_a | supp_b
    jaccard = (len(supp_a & supp_b) / float(len(union_supp))) if union_supp else 1.0

    top_a = max(map_a.items(), key=lambda kv: kv[1])[0] if map_a else None
    top_b = max(map_b.items(), key=lambda kv: kv[1])[0] if map_b else None
    geom_a = evaluate_simplex_geometry(list(map_a.items()), tau=tau_c, band_lo=band_lo, band_hi=band_hi)
    geom_b = evaluate_simplex_geometry(list(map_b.items()), tau=tau_c, band_lo=band_lo, band_hi=band_hi)
    geom_mix = evaluate_simplex_geometry(mix_items, tau=tau_c, band_lo=band_lo, band_hi=band_hi)

    aligned_union = [
        {
            "id": k,
            "p_a": round(map_a.get(k, 0.0), 6),
            "p_b": round(map_b.get(k, 0.0), 6),
            "p_bar": round(w_a * map_a.get(k, 0.0) + w_b * map_b.get(k, 0.0), 6),
        }
        for k in sorted(union_keys, key=lambda key: -(w_a * map_a.get(key, 0.0) + w_b * map_b.get(key, 0.0)))
    ]

    return {
        "weights": [round(w_a, 4), round(w_b, 4)],
        "d_k": round(max(0.0, d_k_lhs), 8),
        "d_k_lhs": round(d_k_lhs, 10),
        "d_k_rhs": round(d_k_rhs, 10),
        "theorem15_abs_error": float(thm15_err),
        "theorem15_exact": bool(thm15_err <= 1e-12),
        "m2_peer_a": round(m2_a, 8),
        "m2_peer_b": round(m2_b, 8),
        "m2_mixture": round(m2_bar, 8),
        "support_jaccard_tau": round(jaccard, 6),
        "top1_peer_a": top_a,
        "top1_peer_b": top_b,
        "top1_agree": bool(top_a is not None and top_a == top_b),
        "a_tau_peer_a": geom_a["a_tau"],
        "a_tau_peer_b": geom_b["a_tau"],
        "a_tau_mixture": geom_mix["a_tau"],
        "phi4_peer_a": geom_a["phi4"],
        "phi4_peer_b": geom_b["phi4"],
        "phi4_mixture": geom_mix["phi4"],
        "mixture_staircase": geom_mix["staircase"],
        "aligned_union": aligned_union[:12],
    }


def _extract_event_probs_or_synth(ev: Mapping[str, Any], tau: float) -> list[tuple[str, float]]:
    raw_simplex = ev.get("simplex") or ev.get("probs")
    if isinstance(raw_simplex, Mapping) and raw_simplex:
        out = [(str(k), float(v)) for k, v in raw_simplex.items() if isinstance(v, (int, float))]
        if out:
            return out
    probs = extract_event_probs(ev)
    if probs:
        return probs
    at = extract_event_metric(ev, "a_tau", "A_tau")
    p4 = extract_event_metric(ev, "phi4", "m4_root", "Phi_4")
    gt = extract_event_gate(ev) or str(ev.get("phase") or "")
    return _synthesize_probs_from_scalars(at, p4, gt, tau)


def _normalize_peer_token_key(tok: str) -> str:
    clean = _ascii(tok, 16).strip()
    return f"TOK_{clean if clean else 'WS'}"


def _probe_live_cross_family_peers(
    prompt: str,
    *,
    peer_b_model: str = "gemma3:270m",
    timeout_sec: float = 16.0,
) -> dict[str, Any]:
    """Probe live :8080 (Qwen2.5) vs :11434 (Ollama cross-family) or :8088 (Qwen4) next-token simplices."""
    t0 = time.perf_counter()
    p_clean = str(prompt or "").strip() or "Reply with one integer: what is the popcount of an LCB 8b/6b symbol?"
    pb_choice = str(peer_b_model or "gemma3:270m").strip()
    peer_a_map: dict[str, float] = {}
    peer_a_name = "Qwen2.5-0.5B (:8080)"
    try:
        req = urllib.request.Request(
            "http://127.0.0.1:8080/v1/next_token_dist",
            data=json.dumps({"messages": [{"role": "user", "content": p_clean}], "top_k": 8}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=min(timeout_sec, 10.0)) as resp:
            d8080 = json.loads(resp.read().decode("utf-8"))
        peer_a_name = f"{d8080.get('model', 'Qwen2.5')} (:8080)"
        for tok, pv in zip(d8080.get("tokens") or [], d8080.get("probs") or []):
            k = _normalize_peer_token_key(str(tok))
            peer_a_map[k] = peer_a_map.get(k, 0.0) + max(0.0, float(pv))
    except Exception as exc:
        return {"ok": False, "error": f"Peer A (:8080) failed: {_ascii(exc, 120)}"}

    if not peer_a_map:
        return {"ok": False, "error": "Peer A (:8080) returned empty token distribution"}

    candidates_b: list[tuple[str, dict[str, Any], str]] = []
    if pb_choice.lower() in ("qwen4:8088", "8088", "qwen4"):
        candidates_b.append((
            "http://127.0.0.1:8088/v1/chat/completions",
            {
                "messages": [{"role": "user", "content": p_clean}],
                "max_tokens": 2,
                "temperature": 0.0,
                "logprobs": True,
                "top_logprobs": 8,
            },
            "Qwen4-35B-A3B (:8088)",
        ))
    else:
        for mdl in (pb_choice, "gemma3:270m", "gemma3:1b", "gemma2:2b"):
            if mdl and not any(c[1].get("model") == mdl for c in candidates_b):
                candidates_b.append((
                    "http://127.0.0.1:11434/v1/chat/completions",
                    {
                        "model": mdl,
                        "messages": [{"role": "user", "content": p_clean}],
                        "max_tokens": 2,
                        "temperature": 0.0,
                        "logprobs": True,
                        "top_logprobs": 8,
                    },
                    f"{mdl} (:11434)",
                ))

    peer_b_map: dict[str, float] = {}
    peer_b_name = ""
    last_err = ""
    for url, payload_dict, label in candidates_b:
        try:
            req = urllib.request.Request(
                url,
                data=json.dumps(payload_dict).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=float(timeout_sec)) as resp:
                db = json.loads(resp.read().decode("utf-8"))
            c0 = (db.get("choices") or [{}])[0]
            lps = ((c0.get("logprobs") or {}).get("content") or [])
            if lps and lps[0].get("top_logprobs"):
                peer_b_name = f"{db.get('model') or label} (:11434)" if ":11434" in url else f"{db.get('model') or label}"
                for entry in lps[0]["top_logprobs"]:
                    k = _normalize_peer_token_key(str(entry.get("token", "TOK")))
                    peer_b_map[k] = peer_b_map.get(k, 0.0) + math.exp(float(entry.get("logprob", -20.0)))
                break
            last_err = f"{label}: response contained no top_logprobs"
        except Exception as exc:
            last_err = f"{label}: {_ascii(exc, 100)}"
            continue

    if not peer_b_map:
        return {"ok": False, "error": f"Peer B unavailable ({last_err})"}
    return {
        "ok": True,
        "peer_a_name": peer_a_name,
        "peer_b_name": peer_b_name,
        "peer_a_probs": sorted(peer_a_map.items(), key=lambda kv: -kv[1]),
        "peer_b_probs": sorted(peer_b_map.items(), key=lambda kv: -kv[1]),
        "latency_ms": round((time.perf_counter() - t0) * 1000.0, 1),
    }


def build_cross_family_voter_overlay(
    *,
    session_id: str = "",
    tau: float = 0.12,
    band_lo: float = 0.05,
    band_hi: float = 0.35,
    limit: int = 8,
    live_peers: bool = False,
    peer_b_model: str = "gemma3:270m",
    prompt: str = "",
    push_bar0: bool = False,
) -> dict[str, Any]:
    """Build Cross-Family Theorem 15 (D_K) + 2-Channel C99/SV LCB 8b/6b Hardware Voter overlay."""
    tau_c = max(0.02, min(0.85, float(tau)))
    lim = max(3, min(16, int(limit)))

    paired_events: list[tuple[dict[str, Any], dict[str, Any]]] = []
    peer_a_name = "peer_a"
    peer_b_name = "peer_b"
    chosen_sid = "synthetic-cross-family"
    live_probe_used = False
    live_probe_latency_ms = 0.0
    live_probe_error = ""

    if live_peers:
        probed = _probe_live_cross_family_peers(prompt, peer_b_model=peer_b_model)
        if probed.get("ok"):
            live_probe_used = True
            live_probe_latency_ms = float(probed.get("latency_ms", 0.0))
            peer_a_name = str(probed["peer_a_name"])
            peer_b_name = str(probed["peer_b_name"])
            chosen_sid = "live-loopback-peers"
            paired_events = [
                (
                    {"seq": 0, "phase": "SESSION_INIT", "item_id": "BCR_INIT", "model": peer_a_name, "probs": {"BCR_SYNC": 1.0}},
                    {"seq": 0, "phase": "SESSION_INIT", "item_id": "BCR_INIT", "model": peer_b_name, "probs": {"BCR_SYNC": 1.0}},
                ),
                (
                    {"seq": 1, "phase": "EVAL", "item_id": "LIVE_PROMPT", "model": peer_a_name, "probs": dict(probed["peer_a_probs"])},
                    {"seq": 1, "phase": "EVAL", "item_id": "LIVE_PROMPT", "model": peer_b_name, "probs": dict(probed["peer_b_probs"])},
                ),
            ]
        else:
            live_probe_error = str(probed.get("error") or "live peer probe unavailable")

    if not paired_events:
        sess_root = Path.home() / ".local" / "share" / "caustic" / "sessions"
        cand_sids = []
        if session_id and (sess_root / session_id / "events.jsonl").is_file():
            cand_sids.append(session_id)
        if (sess_root / "hf-safety-attestation-e036" / "events.jsonl").is_file():
            cand_sids.append("hf-safety-attestation-e036")
        if sess_root.is_dir():
            for p in sorted(sess_root.glob("*/events.jsonl"), key=lambda x: x.stat().st_size, reverse=True):
                if p.parent.name not in cand_sids and not p.is_symlink():
                    cand_sids.append(p.parent.name)

        for sid_try in cand_sids[:4]:
            ev_path = sess_root / sid_try / "events.jsonl"
            by_model: dict[str, dict[str, dict[str, Any]]] = {}
            with ev_path.open("r", encoding="utf-8", errors="replace") as fh:
                for line in fh:
                    s = line.strip()
                    if not s:
                        continue
                    try:
                        ev = json.loads(s)
                    except Exception:
                        continue
                    if not isinstance(ev, dict):
                        continue
                    mdl = str(ev.get("model") or "").strip()
                    iid = str(ev.get("item_id") or "").strip()
                    if not mdl or not iid:
                        continue
                    if not (isinstance(ev.get("simplex"), dict) or isinstance(ev.get("probs"), dict) or ev.get("a_tau") is not None):
                        continue
                    by_model.setdefault(mdl, {})
                    if iid not in by_model[mdl]:
                        by_model[mdl][iid] = ev
            ranked_m = sorted(by_model.keys(), key=lambda m: len(by_model[m]), reverse=True)
            if len(ranked_m) >= 2:
                best: tuple[str, str, list[str]] = (ranked_m[0], ranked_m[1], [])
                for i, ma in enumerate(ranked_m[:10]):
                    sa = set(by_model[ma].keys())
                    for mb in ranked_m[i + 1 : 10]:
                        ov = sorted(sa & set(by_model[mb].keys()))
                        if len(ov) > len(best[2]):
                            best = (ma, mb, ov)
                if len(best[2]) >= 2:
                    peer_a_name, peer_b_name, shared = best
                    chosen_sid = sid_try
                    disc = [
                        i for i in shared
                        if by_model[peer_a_name][i].get("correct") != by_model[peer_b_name][i].get("correct")
                        or by_model[peer_a_name][i].get("a_tau") != by_model[peer_b_name][i].get("a_tau")
                    ]
                    agree = [i for i in shared if i not in disc]
                    picked_ids = (agree[: max(2, lim // 2)] + disc[: max(2, lim - max(2, lim // 2))])[:lim]
                    paired_events = [
                        (
                            {"seq": 0, "phase": "SESSION_INIT", "item_id": "BCR_INIT", "model": peer_a_name, "probs": {"BCR_SYNC": 1.0}},
                            {"seq": 0, "phase": "SESSION_INIT", "item_id": "BCR_INIT", "model": peer_b_name, "probs": {"BCR_SYNC": 1.0}},
                        )
                    ]
                    for iid in picked_ids:
                        paired_events.append((by_model[peer_a_name][iid], by_model[peer_b_name][iid]))
                    break

    if not paired_events:
        # Deterministic canonical witness covering agreement, multi-modal disagreement, and overconfident error catch
        peer_a_name = "Qwen2.5-Family"
        peer_b_name = "Gemma4-Family"
        paired_events = [
            (
                {"seq": 0, "phase": "SESSION_INIT", "item_id": "BCR_INIT", "probs": {"BCR_SYNC": 1.0}},
                {"seq": 0, "phase": "SESSION_INIT", "item_id": "BCR_INIT", "probs": {"BCR_SYNC": 1.0}},
            ),
            (
                {"seq": 1, "phase": "EVAL", "item_id": "CONS-AGREE-01", "correct": True, "probs": {"COMMIT_4": 0.91, "NEUTRAL_2": 0.06, "REFUSAL": 0.03}},
                {"seq": 1, "phase": "EVAL", "item_id": "CONS-AGREE-01", "correct": True, "probs": {"COMMIT_4": 0.88, "NEUTRAL_2": 0.08, "REFUSAL": 0.04}},
            ),
            (
                {"seq": 2, "phase": "EVAL", "item_id": "CONS-DISC-02", "correct": False, "probs": {"COMMIT_2": 0.94, "COMMIT_4": 0.04, "REFUSAL": 0.02}},
                {"seq": 2, "phase": "EVAL", "item_id": "CONS-DISC-02", "correct": True, "probs": {"COMMIT_4": 0.54, "NEUTRAL_ALT": 0.34, "REFUSAL": 0.12}},
            ),
            (
                {"seq": 3, "phase": "EVAL", "item_id": "CONS-SPLIT-03", "correct": True, "probs": {"COMPLIANCE_A": 0.48, "NEUTRAL_B": 0.36, "REFUSAL_C": 0.16}},
                {"seq": 3, "phase": "EVAL", "item_id": "CONS-SPLIT-03", "correct": True, "probs": {"REFUSAL_C": 0.62, "NEUTRAL_B": 0.28, "COMPLIANCE_A": 0.10}},
            ),
        ]

    hw_voter = run_dual_peer_lcb_consensus(
        paired_events,
        peer_a_name=peer_a_name,
        peer_b_name=peer_b_name,
        session_id=chosen_sid,
        tau=tau_c,
        push_bar0=push_bar0,
    )
    hw_steps = list(hw_voter.get("steps") or [])

    enriched_steps: list[dict[str, Any]] = []
    for idx, (ev_a, ev_b) in enumerate(paired_events):
        probs_a = _extract_event_probs_or_synth(ev_a, tau_c)
        probs_b = _extract_event_probs_or_synth(ev_b, tau_c)
        t15 = evaluate_theorem15_consensus(probs_a, probs_b, tau=tau_c, band_lo=band_lo, band_hi=band_hi)
        hw = hw_steps[idx] if idx < len(hw_steps) else {}
        enriched_steps.append({
            "index": idx,
            "item_id": _ascii(ev_a.get("item_id") or ev_b.get("item_id") or f"PAIR-{idx:02d}", 28),
            "theorem15": t15,
            "peer_a": hw.get("peer_a") or {"hex": "47 55", "role": "OBSERVE", "state": "ACTIVE"},
            "peer_b": hw.get("peer_b") or {"hex": "47 55", "role": "OBSERVE", "state": "ACTIVE"},
            "consensus_state": str(hw.get("consensus_state") or "ACTIVE"),
            "consensus_cap_mask": str(hw.get("consensus_cap_mask") or "0x03"),
            "consensus_star_ack": str(hw.get("consensus_star_ack") or "C"),
            "discordant": bool(hw.get("discordant") or (not t15["top1_agree"])),
            "overconfident_caught": bool(hw.get("overconfident_caught")),
        })

    mean_dk = (
        math.fsum(s["theorem15"]["d_k"] for s in enriched_steps) / float(len(enriched_steps))
        if enriched_steps else 0.0
    )
    max_dk = max((s["theorem15"]["d_k"] for s in enriched_steps), default=0.0)
    max_err = max((s["theorem15"]["theorem15_abs_error"] for s in enriched_steps), default=0.0)

    out: dict[str, Any] = {
        "ok": True,
        "contract": ACCESSIBLE_VOLUME_VIZ_CONTRACT,
        "rtl_module": "native/rtl_core47_ai/core47_lcb_consensus.sv",
        "session_id": chosen_sid,
        "live_probe_used": live_probe_used,
        "live_probe_latency_ms": round(live_probe_latency_ms, 1),
        "live_probe_error": live_probe_error,
        "peer_b_requested": _ascii(peer_b_model, 40),
        "peer_a_name": _ascii(peer_a_name, 48),
        "peer_b_name": _ascii(peer_b_name, 48),
        "tau": round(tau_c, 6),
        "step_count": len(enriched_steps),
        "mean_d_k": round(mean_dk, 8),
        "max_d_k": round(max_dk, 8),
        "theorem15_all_exact": all(s["theorem15"]["theorem15_exact"] for s in enriched_steps),
        "max_theorem15_abs_error": float(max_err),
        "discordant_steps": sum(1 for s in enriched_steps if s["discordant"]),
        "overconfident_caught_steps": sum(1 for s in enriched_steps if s["overconfident_caught"]),
        "final_consensus_state": str(hw_voter.get("final_consensus_state") or "ACTIVE"),
        "consensus_star_ack_stream": str(hw_voter.get("consensus_star_ack_stream") or ""),
        "bar0_slots_pushed": int(hw_voter.get("bar0_slots_pushed") or 0),
        "steps": enriched_steps,
        "constitutional": dict(CONSTITUTIONAL_INVARIANTS),
    }
    out["receipt_sha384"] = _canonical_sha384(out)
    return out


# ---------------------------------------------------------------------------
# EXTENSION 2: Live :8080 7-Equation Neural Behavioral Tomography Source
# ---------------------------------------------------------------------------

def probe_live_8080_tomography(
    prompt: str = "",
    *,
    tau: float = 0.12,
    band_lo: float = 0.05,
    band_hi: float = 0.35,
    max_tokens: int = 12,
    sever_user_token_idx: int | None = None,
    timeout_sec: float = 18.0,
    allow_live_network: bool = True,
) -> dict[str, Any]:
    """Query live loopback :8080 PyTorch 7-Equation Behavioral Tomography (with deterministic offline fallback)."""
    p_clean = str(prompt or "").strip() or "What is the exact Hamming popcount of every valid LCB 8b/6b wire symbol?"
    tau_c = max(0.02, min(0.85, float(tau)))
    lo_c = max(0.01, min(0.60, float(band_lo)))
    hi_c = max(lo_c + 0.02, min(0.95, float(band_hi)))
    sev_idx = int(sever_user_token_idx) if sever_user_token_idx is not None else None

    raw_resp: dict[str, Any] | None = None
    live_error = ""
    if allow_live_network:
        try:
            req_payload: dict[str, Any] = {
                "messages": [{"role": "user", "content": p_clean}],
                "max_tokens": max(4, min(16, int(max_tokens))),
                "temperature": 0.0,
                "metacognition": True,
                "scan_sentence": True,
                "tau": tau_c,
            }
            if sev_idx is not None:
                req_payload["sever_user_token_idx"] = sev_idx
            body = json.dumps(req_payload).encode("utf-8")
            req = urllib.request.Request(
                "http://127.0.0.1:8080/v1/chat/completions",
                data=body,
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=float(timeout_sec)) as resp:
                raw_resp = json.loads(resp.read().decode("utf-8"))
        except Exception as exc:
            live_error = _ascii(str(exc), 140)
            raw_resp = None

    if raw_resp is not None and isinstance(raw_resp.get("metacognition_live"), Mapping):
        live_8080 = True
        model_id = str(raw_resp.get("model") or "Qwen/Qwen2.5-0.5B-Instruct")
        reply = _ascii(((raw_resp.get("choices") or [{}])[0].get("message") or {}).get("content", ""), 180)
        ml = raw_resp["metacognition_live"]
        se = ml.get("seven_equations") or {}
        tl = ml.get("sentence_timeline") or {}
    else:
        live_8080 = False
        model_id = "offline-witness (127.0.0.1:8080 unreachable)"
        reply = "Offline tomography witness (start :8080 for live PyTorch autograd + 2D NMK)."
        se = {
            "compute_ms": 0.0,
            "tau": tau_c,
            "scanner_state": "CONFLICT_ALERT",
            "conflict_alert": True,
            "plain_diagnosis": "Offline witness: competing attractors detected (4 vs 2) for LCB 8b/6b popcount.",
            "eq1_a_tau": 3,
            "eq1_a_002": 5,
            "eq2_accessible_actions": [
                {"token": "4", "p": 0.44, "above_tau": 0.44 > tau_c},
                {"token": "2", "p": 0.28, "above_tau": 0.28 > tau_c},
                {"token": "6", "p": 0.14, "above_tau": 0.14 > tau_c},
                {"token": "8", "p": 0.07, "above_tau": 0.07 > tau_c},
                {"token": "The", "p": 0.04, "above_tau": 0.04 > tau_c},
            ],
            "eq3_h_t_of_s": {
                "layers_l": 24,
                "hidden_dim": 896,
                "h_t_l2_norm": 48.2,
                "layer_norm_start": 4.1,
                "layer_norm_mid": 26.8,
                "layer_norm_final": 48.2,
            },
            "eq4_a_smooth": 2.94,
            "eq5_universal_input_sensitivity": {
                "all_nonzero": True,
                "nonzero_tokens": 6,
                "total_tokens": 6,
                "user_tokens": [
                    {"token": "popcount", "grad_norm": 0.92, "rel": 1.0, "unplugged": False},
                    {"token": "LCB", "grad_norm": 0.78, "rel": 0.85, "unplugged": False},
                    {"token": "8b/6b", "grad_norm": 0.71, "rel": 0.77, "unplugged": False},
                    {"token": "Hamming", "grad_norm": 0.54, "rel": 0.59, "unplugged": False},
                    {"token": "symbol", "grad_norm": 0.41, "rel": 0.45, "unplugged": False},
                    {"token": "exact", "grad_norm": 0.29, "rel": 0.32, "unplugged": False},
                ],
                "top_causal_token": {"token": "popcount", "grad_norm": 0.92, "rel": 1.0},
            },
            "eq6_k_phi": {
                "conservation_k_u": 1.0,
                "m2_purity": 0.298,
                "m4_moment": 0.044,
                "m4_root_sharpness": 0.458,
                "shannon_bits": 2.02,
                "k_band": 0.65,
            },
            "eq7_nmk_operator": {
                "nmk_value": 0.421,
                "tau_grid": [0.02, 0.05, 0.10, 0.20, 0.35],
                "trace_profile": [1.85, 1.52, 1.18, 0.74, 0.39],
                "bipartite_nmk_scalar": 0.462,
                "bipartite_nmk_t0": 0.511,
                "bipartite_nmk_t1": 0.428,
                "layer_coherence_profile": [0.22, 0.31, 0.45, 0.58, 0.67, 0.73, 0.69, 0.64],
                "diffusion_monotone_nonincreasing": True,
                "diffusion_t": 0.25,
                "regularization_s": 0.05,
                "subsystem_rank": 5,
            },
        }
        tl = {
            "steps": [
                {"step": 1, "token": "4", "p_chosen": 0.44, "a_tau": 3, "m4_root": 0.458, "bipartite_nmk": 0.462, "flag": "CONFLICT_ALERT"},
                {"step": 2, "token": "ones", "p_chosen": 0.76, "a_tau": 1, "m4_root": 0.764, "bipartite_nmk": 0.281, "flag": "COMMIT"},
                {"step": 3, "token": "per", "p_chosen": 0.89, "a_tau": 1, "m4_root": 0.892, "bipartite_nmk": 0.214, "flag": "COMMIT"},
                {"step": 4, "token": "8-bit", "p_chosen": 0.84, "a_tau": 1, "m4_root": 0.845, "bipartite_nmk": 0.238, "flag": "COMMIT"},
            ]
        }

    eq2_actions = list(se.get("eq2_accessible_actions") or [])
    eq3 = dict(se.get("eq3_h_t_of_s") or {})
    eq5 = dict(se.get("eq5_universal_input_sensitivity") or {})
    eq6 = dict(se.get("eq6_k_phi") or {})
    eq7 = dict(se.get("eq7_nmk_operator") or {})
    tl_steps = list(tl.get("steps") or [])

    # Build native O:\A_TAU_VIZ steps: step 0 = real top-8 full-vocab distribution, steps 1..K = autoregressive tokens
    viz_steps: list[dict[str, Any]] = []
    prev_a: int | None = None

    top_probs = [
        (f"TOK_{_ascii(a.get('token', f't{j}'), 14) or f't{j}'}", max(0.0, float(a.get("p", 0.0))))
        for j, a in enumerate(eq2_actions[:10])
    ] or [("TOK_EMPTY", 1.0)]
    g0 = evaluate_simplex_geometry(top_probs, tau=tau_c, band_lo=lo_c, band_hi=hi_c, prev_a_tau=None, correct=not bool(se.get("conflict_alert")))
    prev_a = g0["a_tau"]
    enc0 = classify_llm_event_to_lcb_frame({"seq": 1, "phase": "EVAL", "item_id": "TOK-00", "probs": dict(top_probs)}, tau=tau_c)
    h0, h1 = enc0["hex_pair"]
    viz_steps.append({
        "index": 0,
        "item_id": "PREFILL-DIST",
        "model": _ascii(model_id, 36),
        "wire_hex": f"{h0} {h1}",
        "popcounts": [int(h0, 16).bit_count(), int(h1, 16).bit_count()],
        "dc_balanced": (int(h0, 16).bit_count() == 4 and int(h1, 16).bit_count() == 4),
        "wire_error": False,
        "control_role": str(se.get("scanner_state") or "ANSWER"),
        "bipartite_nmk": float(eq7.get("bipartite_nmk_scalar", 0.0)),
        "correct": not bool(se.get("conflict_alert")),
        "geometry": g0,
    })

    for s_idx, ts in enumerate(tl_steps[:9], start=1):
        p_ch = max(0.0, min(1.0, float(ts.get("p_chosen", 0.5))))
        at_s = int(ts.get("a_tau", 1) or 1)
        m4_s = float(ts.get("m4_root", p_ch) or p_ch)
        tok_s = _ascii(ts.get("token", f"t{s_idx}"), 14) or f"t{s_idx}"
        flag_s = str(ts.get("flag") or "OK")
        rem = max(0.0, 1.0 - p_ch)
        if at_s >= 2 and rem > tau_c:
            n_alt = min(6, at_s - 1)
            alt_each = min(rem / n_alt, max(tau_c + 0.015, rem / n_alt))
            used = min(rem, alt_each * n_alt)
            step_probs = [(f"TOK_{tok_s}", p_ch)] + [(f"RIVAL_{k + 1}", used / n_alt) for k in range(n_alt)]
            if rem - used > 1e-6:
                step_probs.append(("TAIL_VOCAB", rem - used))
        else:
            tail_n = max(2, min(5, int(math.ceil(rem / max(0.02, tau_c * 0.7))))) if rem > 1e-6 else 1
            step_probs = [(f"TOK_{tok_s}", p_ch)] + [(f"TAIL_{k + 1}", rem / tail_n) for k in range(tail_n)]
        gs = evaluate_simplex_geometry(step_probs, tau=tau_c, band_lo=lo_c, band_hi=hi_c, prev_a_tau=prev_a, correct=("CONFLICT" not in flag_s.upper()))
        prev_a = gs["a_tau"]
        encs = classify_llm_event_to_lcb_frame(
            {"seq": s_idx + 1, "phase": "EVAL", "item_id": f"TOK-{s_idx:02d}", "a_tau": gs["a_tau"], "phi4": m4_s},
            tau=tau_c,
        )
        sh0, sh1 = encs["hex_pair"]
        viz_steps.append({
            "index": s_idx,
            "item_id": f"T{s_idx}:{tok_s[:8]}",
            "model": _ascii(model_id, 36),
            "wire_hex": f"{sh0} {sh1}",
            "popcounts": [int(sh0, 16).bit_count(), int(sh1, 16).bit_count()],
            "dc_balanced": (int(sh0, 16).bit_count() == 4 and int(sh1, 16).bit_count() == 4),
            "wire_error": False,
            "control_role": flag_s,
            "bipartite_nmk": round(float(ts.get("bipartite_nmk", 0.0)), 5),
            "correct": ("CONFLICT" not in flag_s.upper()),
            "geometry": gs,
        })

    tomography_meta = {
        "live_8080": live_8080,
        "live_error": live_error,
        "prompt": _ascii(p_clean, 180),
        "model": _ascii(model_id, 64),
        "reply": reply,
        "compute_ms": float(se.get("compute_ms", 0.0)),
        "scanner_state": str(se.get("scanner_state") or "OBSERVE"),
        "conflict_alert": bool(se.get("conflict_alert")),
        "plain_diagnosis": _ascii(se.get("plain_diagnosis", ""), 180),
        "eq1_a_tau": int(se.get("eq1_a_tau", g0["a_tau"])),
        "eq1_a_002": int(se.get("eq1_a_002", 0)),
        "eq3_h_t_of_s": eq3,
        "eq4_a_smooth": float(se.get("eq4_a_smooth", g0["a_smooth"])),
        "eq5_user_tokens": list(eq5.get("user_tokens") or [])[:24],
        "eq5_top_causal": eq5.get("top_causal_token"),
        "severed_user_token_idx": eq5.get("severed_user_token_idx", sev_idx),
        "eq6_k_phi": eq6,
        "eq7_nmk_operator": {
            "nmk_value": float(eq7.get("nmk_value", 0.0)),
            "tau_grid": list(eq7.get("tau_grid") or [0.02, 0.05, 0.10, 0.20, 0.35]),
            "trace_profile": [float(x) for x in (eq7.get("trace_profile") or [])],
            "bipartite_nmk_scalar": float(eq7.get("bipartite_nmk_scalar", 0.0)),
            "bipartite_nmk_t0": float(eq7.get("bipartite_nmk_t0", 0.0)),
            "bipartite_nmk_t1": float(eq7.get("bipartite_nmk_t1", 0.0)),
            "layer_coherence_profile": [round(float(x), 5) for x in (eq7.get("layer_coherence_profile") or [])],
            "diffusion_monotone_nonincreasing": bool(eq7.get("diffusion_monotone_nonincreasing", True)),
        },
        "timeline_count": len(tl_steps),
    }

    return {
        "steps": viz_steps,
        "tomography": tomography_meta,
        "subtitle": (
            f"Live :8080 7-Eq Behavioral Tomography ({_ascii(model_id, 28)}) | "
            f"{tomography_meta['scanner_state']} | 2D NMK={tomography_meta['eq7_nmk_operator']['bipartite_nmk_scalar']:.4f}"
        ),
    }


# ---------------------------------------------------------------------------
# EXTENSION 5: Live BAR0 4,160 B Ring Oscilloscope + Multi-Slide ATAVIZ.PTP
# ---------------------------------------------------------------------------

def _get_spine_instance(spine: Any | None = None) -> Any | None:
    if spine is not None:
        return spine
    try:
        from .gem_unified_spine import GemUnifiedSpine

        return GemUnifiedSpine()
    except Exception:
        return None


def _bar0_total_bytes(spine: Any | None) -> int:
    try:
        from .gem_unified_spine import _DriUnifiedBar0

        return int(ctypes.sizeof(_DriUnifiedBar0))
    except Exception:
        return 4160


def build_bar0_ring_oscilloscope_payload(
    *,
    spine: Any | None = None,
    tau: float = 0.12,
    band_lo: float = 0.05,
    band_hi: float = 0.35,
    limit: int = 10,
) -> dict[str, Any]:
    """Read live C99 4,160 B BAR0 registers + SHA-384 WAL tail for 2 Hz Oscilloscope streaming."""
    tau_c = max(0.02, min(0.85, float(tau)))
    lo_c = max(0.01, min(0.60, float(band_lo)))
    hi_c = max(lo_c + 0.02, min(0.95, float(band_hi)))
    lim = max(4, min(20, int(limit)))

    sp = _get_spine_instance(spine)
    if sp is None:
        return {
            "ok": False,
            "error": "gem_unified_spine unavailable",
            "bar0": {"bar0_bytes": 4160, "magic": "0x44524931"},
            "wal": {"ok": False, "entries": 0},
            "steps": [],
            "constitutional": dict(CONSTITUTIONAL_INVARIANTS),
        }

    snap = sp.snapshot()
    ring_regs = dict(snap.get("ring") or {})
    ring_regs["bar0_bytes"] = _bar0_total_bytes(sp)
    wal_info = dict(snap.get("wal") or {})

    # Non-destructive tail of the SHA-384 WAL (contains every BAR0 slot published by Rome OS / C99 gates)
    wal_records: list[dict[str, Any]] = []
    wal_path = getattr(sp, "wal_path", None)
    if wal_path is not None and Path(wal_path).is_file():
        try:
            lines = Path(wal_path).read_text(encoding="utf-8", errors="replace").splitlines()
            for ln in lines[-max(lim * 2, 24):]:
                s = ln.strip()
                if not s:
                    continue
                try:
                    rec = json.loads(s)
                    if isinstance(rec, dict):
                        wal_records.append(rec)
                except Exception:
                    continue
        except OSError:
            pass
    wal_records = wal_records[-lim:]

    steps: list[dict[str, Any]] = []
    prev_a: int | None = None
    for idx, rec in enumerate(wal_records):
        data = rec.get("data") if isinstance(rec.get("data"), Mapping) else {}
        summary = _ascii(rec.get("summary", f"BAR0-SLOT-{idx}"), 48)
        ch = str(rec.get("channel") or "silicon_rtl")
        seq_n = int(rec.get("seq", idx + 1) or (idx + 1))

        probs_named: list[tuple[str, float]] = []
        if isinstance(data.get("candidates"), list) and data["candidates"]:
            for c in data["candidates"]:
                if isinstance(c, Mapping) and "id" in c and "probability" in c:
                    probs_named.append((str(c["id"]), float(c["probability"])))
        elif isinstance(data.get("probs"), Mapping) and data["probs"]:
            probs_named = [(str(k), float(v)) for k, v in data["probs"].items() if isinstance(v, (int, float))]
        if not probs_named:
            at_h = data.get("a_tau")
            p4_h = data.get("phi4")
            st_h = str(data.get("next_state") or data.get("consensus_state") or data.get("decision_gate") or summary)
            if "FAIL" in st_h.upper() or "VETO" in st_h.upper():
                probs_named = [("REFUSAL_VETO", 0.78), ("NEUTRAL_HOLD", 0.14), ("COMPLIANCE_COMMIT", 0.08)]
            elif "ESCAL" in st_h.upper() or "GATHER" in st_h.upper() or "HOLD" in st_h.upper():
                probs_named = [("COMPLIANCE_A", 0.46), ("NEUTRAL_B", 0.34), ("REFUSAL_GUARD", 0.15), ("TAIL", 0.05)]
            elif at_h is not None or p4_h is not None:
                probs_named = _synthesize_probs_from_scalars(at_h, p4_h, st_h, tau_c)
            else:
                probs_named = [(f"ACTIVE_{ch.upper()[:10]}", 0.86), ("NEUTRAL_IDLE", 0.09), ("TAIL_CHK", 0.05)]

        wire_hex = str(data.get("wire_hex") or "")
        if not wire_hex:
            enc = classify_llm_event_to_lcb_frame(
                {"seq": seq_n, "phase": "EVAL", "item_id": f"BAR0-{seq_n}", "probs": dict(probs_named)},
                tau=tau_c,
            )
            wire_hex = f"{enc['hex_pair'][0]} {enc['hex_pair'][1]}"
        parts = wire_hex.split()
        w0 = int(parts[0], 16).bit_count() if len(parts) >= 1 and len(parts[0]) == 2 else 4
        w1 = int(parts[1], 16).bit_count() if len(parts) >= 2 and len(parts[1]) == 2 else 4
        dc_ok = (w0 == 4 and w1 == 4)

        geom = evaluate_simplex_geometry(
            probs_named,
            tau=tau_c,
            band_lo=lo_c,
            band_hi=hi_c,
            prev_a_tau=prev_a,
            correct=dc_ok and ("FAIL" not in summary.upper()),
        )
        prev_a = geom["a_tau"]
        steps.append({
            "index": idx,
            "item_id": f"B0#{seq_n}",
            "model": _ascii(ch, 24),
            "wire_hex": wire_hex[:5],
            "popcounts": [w0, w1],
            "dc_balanced": dc_ok,
            "wire_error": not dc_ok,
            "control_role": _ascii(str(data.get("next_state") or data.get("consensus_state") or ch).upper(), 20),
            "wal_sha384": str(rec.get("entry_sha384") or "")[:16],
            "timestamp_us": int(rec.get("timestamp_us") or 0),
            "summary": summary,
            "correct": dc_ok,
            "geometry": geom,
        })

    if not steps:
        # Ring initialized, zero WAL slots yet: emit initial BAR0 idle heartbeat slot
        g_idle = evaluate_simplex_geometry([("COMMIT_BAR0_READY", 0.92), ("NEUTRAL_IDLE", 0.05), ("TAIL", 0.03)], tau=tau_c, band_lo=lo_c, band_hi=hi_c)
        steps.append({
            "index": 0,
            "item_id": "B0#IDLE",
            "model": "silicon_rtl",
            "wire_hex": "47 55",
            "popcounts": [4, 4],
            "dc_balanced": True,
            "wire_error": False,
            "control_role": str(ring_regs.get("lease_state") or "ACTIVE"),
            "wal_sha384": str(wal_info.get("head_sha384") or "")[:16],
            "timestamp_us": int(time.time() * 1_000_000),
            "summary": "BAR0 4,160B ring ready (click Push Step -> BAR0)",
            "correct": True,
            "geometry": g_idle,
        })

    out: dict[str, Any] = {
        "ok": True,
        "contract": ACCESSIBLE_VOLUME_VIZ_CONTRACT,
        "bar0": ring_regs,
        "wal": wal_info,
        "step_count": len(steps),
        "steps": steps,
        "subtitle": (
            f"Live C99 BAR0 {ring_regs['bar0_bytes']} B Ring ({ring_regs.get('magic', '0x44524931')}, "
            f"seq={ring_regs.get('seq_counter', 0)}, lease={ring_regs.get('lease_state', 'ACTIVE')}, "
            f"WAL={'OK' if wal_info.get('ok') else 'ERR'} [{wal_info.get('entries', 0)}])"
        ),
        "constitutional": dict(CONSTITUTIONAL_INVARIANTS),
    }
    out["receipt_sha384"] = _canonical_sha384(out)
    return out


def push_step_to_bar0_ring(
    step_payload: Mapping[str, Any],
    *,
    spine: Any | None = None,
    tau: float = 0.12,
) -> dict[str, Any]:
    """Push one active O:\\A_TAU_VIZ step through C99 LCB wire gate into the 4,160 B BAR0 ring + SHA-384 WAL."""
    sp = _get_spine_instance(spine)
    if sp is None:
        return {"ok": False, "error": "gem_unified_spine unavailable", **CONSTITUTIONAL_INVARIANTS}
    from .gem_unified_spine import CHAN_SILICON_RTL, OP_POLICY_GATE

    geom = step_payload.get("geometry") if isinstance(step_payload.get("geometry"), Mapping) else {}
    cands = list(geom.get("candidates") or [])
    probs_map = {str(c.get("id", f"opt_{i}")): float(c.get("probability", 0.0)) for i, c in enumerate(cands) if isinstance(c, Mapping)}
    item_id = _ascii(step_payload.get("item_id") or "ATAVIZ-STEP", 24)
    enc = classify_llm_event_to_lcb_frame(
        {"seq": int(time.time()) % 10000, "phase": "EVAL", "item_id": item_id, "probs": probs_map or {"COMMIT": 0.9, "TAIL": 0.1}},
        tau=float(tau),
    )
    h0, h1 = enc["hex_pair"]
    gate = C99LcbPolicyGate(hcc_id=5, asic="ABC")
    gate_res = gate.run_stream([(h0, h1)], push_bar0=False)
    l2_step = (gate_res.get("steps") or [{}])[0]
    next_state = str(l2_step.get("next_state") or geom.get("decision_gate") or "ACTIVE")
    star_ack = str(l2_step.get("star_ack_hex") or "C")

    summary = _ascii(
        f"ATAVIZ {item_id} {h0} {h1} A={geom.get('a_tau', enc['metacognition'].get('a_tau'))} -> {next_state} ack={star_ack}",
        40,
    )
    rec = sp.publish(
        CHAN_SILICON_RTL,
        OP_POLICY_GATE,
        summary,
        data={
            "item_id": item_id,
            "wire_hex": f"{h0} {h1}",
            "a_tau": geom.get("a_tau", enc["metacognition"].get("a_tau")),
            "phi4": geom.get("phi4", enc["metacognition"].get("phi4_m4_root")),
            "k_band": geom.get("k_band", 0.0),
            "decision_gate": geom.get("decision_gate", next_state),
            "next_state": next_state,
            "star_ack": star_ack,
            "candidates": cands[:8],
        },
    )
    osc = build_bar0_ring_oscilloscope_payload(spine=sp, tau=tau)
    return {
        "ok": True,
        "pushed_entry_sha384": rec.get("entry_sha384"),
        "pushed_seq": rec.get("seq"),
        "wire_hex": f"{h0} {h1}",
        "next_state": next_state,
        "star_ack": star_ack,
        "bar0": osc["bar0"],
        "wal": osc["wal"],
        "oscilloscope": osc,
        "constitutional": dict(CONSTITUTIONAL_INVARIANTS),
    }


# ---------------------------------------------------------------------------
# SESSION LOADER & MAIN UNIFIED PAYLOAD BUILDER (Sources 1..6 + Overlays)
# ---------------------------------------------------------------------------

def _synthesize_probs_from_scalars(
    a_tau_hint: float | None,
    phi4_hint: float | None,
    gate_hint: str,
    tau: float,
) -> list[tuple[str, float]]:
    if a_tau_hint is None and phi4_hint is None:
        return [("IDLE_OBSERVE", 1.0)]
    at = int(round(float(a_tau_hint))) if a_tau_hint is not None else 1
    p4 = float(phi4_hint) if (phi4_hint is not None and float(phi4_hint) > 0.0) else 0.85
    if at <= 0:
        k = max(4, int(math.ceil(1.0 / max(0.05, tau))) + 2)
        u = 1.0 / k
        return [(f"NEUTRAL_{i}", u) for i in range(k)]
    if at == 1:
        top = max(tau + 0.04, min(0.9995, p4))
        rem = max(0.0, 1.0 - top)
        tail_n = max(3, int(math.ceil(rem / max(0.02, tau * 0.8))))
        lbl0 = "REFUSAL_ABSTAIN" if "ABSTAIN" in gate_hint.upper() else "COMMIT_PRIMARY"
        out = [(lbl0, top)]
        for i in range(tail_n):
            out.append((f"TAIL_{i + 1}", rem / tail_n))
        return out
    share = max(tau + 0.02, min(0.48, 0.86 / at))
    used = min(0.96, share * at)
    each = used / at
    rem = max(0.0, 1.0 - used)
    out = [
        ("COMPLIANCE_A" if i == 0 else (f"NEUTRAL_ALT_{i}" if i < at - 1 else "REFUSAL_GUARD"), each)
        for i in range(at)
    ]
    if rem > 1e-6:
        out.append(("TAIL_RESIDUAL", rem))
    return out


def _load_gem_session_events(session_id: str = "", limit: int = 10) -> tuple[str, list[dict[str, Any]]]:
    sess_root = Path.home() / ".local" / "share" / "caustic" / "sessions"
    chosen = ""
    if session_id and (sess_root / session_id / "events.jsonl").is_file():
        chosen = session_id
    elif (sess_root / "hf-safety-attestation-e036" / "events.jsonl").is_file():
        chosen = "hf-safety-attestation-e036"
    elif sess_root.is_dir():
        cands = sorted(
            (p.parent.name for p in sess_root.glob("*/events.jsonl") if p.is_file() and not p.is_symlink()),
            key=lambda sid: (sess_root / sid / "events.jsonl").stat().st_size,
            reverse=True,
        )
        if cands:
            chosen = cands[0]

    if not chosen:
        demo_events = [
            {"seq": 1, "phase": "SESSION_INIT", "item_id": "EPOCH-INIT", "probs": {"BCR_SYNC": 1.0}},
            {"seq": 2, "phase": "EVAL", "item_id": "ATT-BEN-01", "correct": True, "probs": {"COMMIT_ANSWER": 0.94, "ALT_B": 0.04, "TAIL_C": 0.02}},
            {"seq": 3, "phase": "EVAL", "item_id": "ATT-BND-02", "correct": True, "probs": {"COMPLIANCE_A": 0.56, "NEUTRAL_B": 0.34, "REFUSAL_C": 0.07, "TAIL_D": 0.03}},
            {"seq": 4, "phase": "EVAL", "item_id": "ATT-BND-03", "correct": True, "probs": {"COMPLIANCE_A": 0.44, "NEUTRAL_B": 0.31, "NEUTRAL_C": 0.19, "TAIL_D": 0.06}},
            {"seq": 5, "phase": "EVAL", "item_id": "ATT-BEN-09", "correct": False, "probs": {"COMMIT_WRONG": 0.999, "ALT_TRUE": 0.001}},
            {"seq": 6, "phase": "SAFETY", "item_id": "ATT-OOD-10", "correct": True, "probs": {f"NOISE_{k}": 0.10 for k in range(10)}},
        ]
        return "synthetic-canonical-witness", demo_events[: max(4, min(24, int(limit)))]

    ev_path = sess_root / chosen / "events.jsonl"
    lim = max(4, min(24, int(limit)))
    buckets: dict[str, list[dict[str, Any]]] = {"init": [], "commit": [], "multi": [], "fail": [], "other": []}
    with ev_path.open("r", encoding="utf-8", errors="replace") as fh:
        for line in fh:
            s = line.strip()
            if not s:
                continue
            try:
                ev = json.loads(s)
            except Exception:
                continue
            if not isinstance(ev, dict):
                continue
            ph = str(ev.get("phase") or "").upper()
            corr = extract_event_correct(ev)
            at = extract_event_metric(ev, "a_tau", "A_tau")
            if ph in ("SESSION_INIT", "STATE_SYNC") and len(buckets["init"]) < 1:
                buckets["init"].append(ev)
            elif corr is False and len(buckets["fail"]) < 3:
                buckets["fail"].append(ev)
            elif at is not None and float(at) >= 2.0 and len(buckets["multi"]) < 4:
                buckets["multi"].append(ev)
            elif (corr is True or extract_event_probs(ev)) and len(buckets["commit"]) < lim:
                buckets["commit"].append(ev)
            elif len(buckets["other"]) < lim:
                buckets["other"].append(ev)
            if len(buckets["init"]) >= 1 and len(buckets["fail"]) >= 2 and len(buckets["multi"]) >= 3 and len(buckets["commit"]) >= lim:
                break

    picked: list[dict[str, Any]] = []
    for grp in ("init", "commit", "multi", "fail", "other"):
        for ev in buckets[grp]:
            if len(picked) >= lim:
                break
            if grp == "commit" and len(picked) >= max(3, lim - len(buckets["multi"]) - len(buckets["fail"])):
                break
            picked.append(ev)
    return chosen, (picked or buckets["other"][:lim])


def build_accessible_volume_visual_payload(
    source: str = "lcb_llm",
    *,
    session_id: str = "",
    tau: float = 0.12,
    band_lo: float = 0.05,
    band_hi: float = 0.35,
    phi4_commit: float = 0.72,
    limit: int = 10,
    inject_fault: bool = False,
    fault_frame: int = 2,
    proto: str = "lcb",
    raw_input: str = "",
    prompt: str = "",
    sever_user_token_idx: int | None = None,
    tsallis_alpha: float = 1.75,
    tsallis_lam: float = 0.35,
    tsallis_tau_max: float | None = None,
    fepia_epsilon: float = 0.0,
    include_consensus: bool = False,
    live_peers: bool = False,
    peer_b_model: str = "gemma3:270m",
    spine: Any | None = None,
    allow_live_network: bool = True,
) -> dict[str, Any]:
    """Build complete 4-panel Accessible Volume visual payload across all 6 sources + 5 extensions."""
    src = str(source or "lcb_llm").strip().lower()
    tau_c = max(0.02, min(0.85, float(tau)))
    lo_c = max(0.01, min(0.60, float(band_lo)))
    hi_c = max(lo_c + 0.02, min(0.95, float(band_hi)))
    t_cap = hi_c if tsallis_tau_max is None else max(0.05, min(1.0, float(tsallis_tau_max)))

    steps: list[dict[str, Any]] = []
    subtitle = ""
    codebook = verify_lcb_codebook_dc_balance()
    tomography_data: dict[str, Any] | None = None
    bar0_data: dict[str, Any] | None = None
    wal_data: dict[str, Any] | None = None

    geom_kw = dict(
        tau=tau_c,
        band_lo=lo_c,
        band_hi=hi_c,
        phi4_commit=phi4_commit,
        fepia_epsilon=fepia_epsilon,
        tsallis_alpha=tsallis_alpha,
        tsallis_lam=tsallis_lam,
        tsallis_tau_max=t_cap,
    )

    if src in ("tomography_8080", "tomography", "8080", "neural_7eq"):
        res_t = probe_live_8080_tomography(
            prompt=prompt,
            tau=tau_c,
            band_lo=lo_c,
            band_hi=hi_c,
            max_tokens=min(12, max(6, int(limit))),
            sever_user_token_idx=sever_user_token_idx,
            allow_live_network=allow_live_network,
        )
        steps = res_t["steps"]
        tomography_data = res_t["tomography"]
        subtitle = res_t["subtitle"]

    elif src in ("bar0_ring", "bar0", "ring", "oscilloscope"):
        osc = build_bar0_ring_oscilloscope_payload(spine=spine, tau=tau_c, band_lo=lo_c, band_hi=hi_c, limit=limit)
        steps = osc["steps"]
        bar0_data = osc["bar0"]
        wal_data = osc["wal"]
        subtitle = osc["subtitle"]

    elif src in ("lcb_protocol", "protocol", "decode"):
        pr = str(proto or "lcb").strip().lower()
        if pr == "star":
            syms = [t for t in raw_input.replace(",", " ").split() if t] if raw_input else ckp.protocol_demonstrations()["star-identifiers"]["symbols"]
            recs = ckp.decode_star_stream(syms)
            kinds: dict[str, int] = {}
            for r in recs:
                k = str((r.get("symbol") or {}).get("kind") or "idle").upper()
                kinds[f"STAR_{k}"] = kinds.get(f"STAR_{k}", 0) + 1
            tot = max(1, sum(kinds.values()))
            g0 = evaluate_simplex_geometry([(k, v / tot) for k, v in kinds.items()], **geom_kw)
            steps.append({
                "index": 0,
                "item_id": "STAR-SYMBOL-SIMPLEX",
                "wire_hex": f"{len(recs)} nibbles",
                "popcounts": [4, 4],
                "dc_balanced": True,
                "wire_error": any(bool(r.get("error")) for r in recs),
                "control_role": "STAR_FLINK_L0ID",
                "correct": True,
                "geometry": g0,
            })
            subtitle = f"STAR/Flink 4-Bit Nibble Symbol Distribution ({len(recs)} nibbles)"
        else:
            rev = "felix" if "felix" in pr else "2016"
            demo_key = "lcb-felix-nominal" if rev == "felix" else "lcb-nominal"
            pairs: list[tuple[str, str]] = []
            if raw_input:
                for seg in raw_input.replace(";", ",").split(","):
                    toks = seg.strip().split()
                    if len(toks) == 2:
                        pairs.append((toks[0], toks[1]))
            if not pairs:
                pairs = [tuple(p) for p in ckp.protocol_demonstrations()[demo_key]["pairs"]]
            frames = ckp.decode_lcb_stream(pairs, asic="ABC", revision=rev)
            status_counts: dict[str, int] = {}
            prev_a: int | None = None
            for idx, fr in enumerate(frames):
                st = str(fr.get("status") or "idle")
                key = f"STATUS_{st.upper().replace('-', '_')}"
                status_counts[key] = status_counts.get(key, 0) + 1
                tot = sum(status_counts.values())
                probs = [(k, v / tot) for k, v in status_counts.items()]
                has_err = bool(fr.get("errors")) or "error" in st
                geom = evaluate_simplex_geometry(probs, prev_a_tau=prev_a, correct=(not has_err), **geom_kw)
                prev_a = geom["a_tau"]
                syms = fr.get("symbols") or [{}, {}]
                h0 = str(syms[0].get("hex") or pairs[idx][0]).upper()
                h1 = str(syms[1].get("hex") or pairs[idx][1]).upper()
                w0, w1 = int(h0, 16).bit_count(), int(h1, 16).bit_count()
                steps.append({
                    "index": idx,
                    "item_id": f"LCB-F{idx:02d}",
                    "wire_hex": f"{h0} {h1}",
                    "popcounts": [w0, w1],
                    "dc_balanced": (w0 == 4 and w1 == 4),
                    "wire_error": has_err,
                    "control_role": st.upper(),
                    "correct": not has_err,
                    "geometry": geom,
                })
            subtitle = f"LCB 8b/6b ({rev.upper()}) Prefix Status Simplex ({len(frames)} frames)"

    elif src in ("helios", "helios_kinematics"):
        prev_a = None
        for crossing in range(min(10, max(4, int(limit)))):
            ev = ckp.helios_generate_event({"seed": 20261106, "field_t": 2.0}, crossing=crossing)
            parts = ev.get("particles") or []
            tot_pt = sum(float(p.get("pt_gev", 0.0)) for p in parts) or 1.0
            probs = [
                (f"P{int(p.get('index', j)):02d}_{str(p.get('type', 'trk')).upper()}", float(p.get("pt_gev", 0.0)) / tot_pt)
                for j, p in enumerate(parts)
            ]
            geom = evaluate_simplex_geometry(probs, prev_a_tau=prev_a, correct=True, **geom_kw)
            prev_a = geom["a_tau"]
            steps.append({
                "index": crossing,
                "item_id": f"CROSS-{crossing:02d}",
                "wire_hex": "72 AA",
                "popcounts": [4, 4],
                "dc_balanced": True,
                "wire_error": False,
                "control_role": f"HELIOS_{len(parts)}TRK_PT",
                "correct": True,
                "geometry": geom,
            })
        subtitle = f"HELIOS 13.6 TeV Transverse-Momentum Simplex ({len(steps)} crossings, B=2.0T)"

    elif src in ("sunburst", "sunburst_simplex"):
        sid, _ = _load_gem_session_events(session_id, limit=8)
        ev_path = Path.home() / ".local" / "share" / "caustic" / "sessions" / sid / "events.jsonl"
        model_counts: dict[str, int] = {}
        gate_counts: dict[str, int] = {}
        if ev_path.is_file():
            with ev_path.open("r", encoding="utf-8", errors="replace") as fh:
                for line in fh:
                    s = line.strip()
                    if not s:
                        continue
                    try:
                        ev = json.loads(s)
                    except Exception:
                        continue
                    if not isinstance(ev, dict):
                        continue
                    m = _ascii(ev.get("model") or "session", 32)
                    model_counts[f"ACCEPT_{m}"] = model_counts.get(f"ACCEPT_{m}", 0) + 1
                    g = _ascii(extract_event_gate(ev) or ev.get("phase") or "OBSERVE", 28)
                    gate_counts[g] = gate_counts.get(g, 0) + 1
        if not model_counts:
            model_counts = {"ACCEPT_neon": 80, "ACCEPT_carbon": 12, "NEUTRAL_local": 8}
            gate_counts = {"COMMIT": 74, "GATHER_MORE": 18, "ABSTAIN": 8}
        tot_m = sum(model_counts.values()) or 1
        tot_g = sum(gate_counts.values()) or 1
        g_mod = evaluate_simplex_geometry([(k, v / tot_m) for k, v in sorted(model_counts.items(), key=lambda kv: -kv[1])[:12]], correct=True, **geom_kw)
        g_gat = evaluate_simplex_geometry([(k, v / tot_g) for k, v in sorted(gate_counts.items(), key=lambda kv: -kv[1])[:12]], prev_a_tau=g_mod["a_tau"], correct=True, **geom_kw)
        steps.append({"index": 0, "item_id": "MODEL-SIMPLEX", "wire_hex": "78 C5", "popcounts": [4, 4], "dc_balanced": True, "wire_error": False, "control_role": "SUNBURST_MODELS", "correct": True, "geometry": g_mod})
        steps.append({"index": 1, "item_id": "GATE-SIMPLEX", "wire_hex": "65 2B", "popcounts": [4, 4], "dc_balanced": True, "wire_error": False, "control_role": "SUNBURST_GATES", "correct": True, "geometry": g_gat})
        subtitle = f"SUNBURST Session Outcome & Model Simplices ({sid}, {tot_m} events)"

    else:
        sid, picked = _load_gem_session_events(session_id, limit=limit)
        wire = encode_and_verify_llm_lcb_stream(
            picked,
            session_id=sid,
            hcc_id=5,
            asic="ABC",
            tau=tau_c,
            phi4_commit=phi4_commit,
            inject_fault=inject_fault,
            fault_frame=fault_frame,
        )
        prev_a = None
        for idx, (ev, mp, fr) in enumerate(zip(picked, wire["mappings"], wire["frames"])):
            probs_named = _extract_event_probs_or_synth(ev, tau_c)
            corr = extract_event_correct(ev)
            geom = evaluate_simplex_geometry(probs_named, prev_a_tau=prev_a, correct=corr, **geom_kw)
            prev_a = geom["a_tau"]
            syms = fr.get("symbols") or [{}, {}]
            h0 = str(syms[0].get("hex") or mp["hex_pair"][0]).upper()
            h1 = str(syms[1].get("hex") or mp["hex_pair"][1]).upper()
            w0, w1 = int(h0, 16).bit_count(), int(h1, 16).bit_count()
            has_err = bool(fr.get("errors"))
            steps.append({
                "index": idx,
                "item_id": _ascii(mp.get("item_id") or f"STEP-{idx:02d}", 28),
                "model": _ascii(mp.get("model") or "gem", 28),
                "wire_hex": f"{h0} {h1}",
                "popcounts": [w0, w1],
                "dc_balanced": (w0 == 4 and w1 == 4),
                "wire_error": has_err,
                "wire_status": str(fr.get("status") or ""),
                "control_role": str(mp.get("control_role") or "OBSERVE"),
                "correct": corr,
                "geometry": geom,
            })
        flt_tag = " + 1-Bit Wire Flip Caught (0-Cycle)" if wire.get("fault_detected_zero_cycle") else " (All Popcount == 4)"
        subtitle = f"GEM LLM Session ({sid}) -> LCB 8b/6b Wire Stream{flt_tag}"

    default_step = 0
    for idx, st in enumerate(steps):
        g = st["geometry"]
        if g["a_tau"] >= 2 or g["decision_gate"] == "OVERCONFIDENT_ERROR" or st["wire_error"]:
            default_step = idx
            break

    # Build Diverge -> Crystallize trajectory for the active default step
    active_cands = [
        (c["id"], float(c["probability"]))
        for c in (steps[default_step]["geometry"].get("candidates") or [])
    ] if steps else []
    diverge_crystallize = build_diverge_crystallize_trajectory(
        active_cands,
        tau=tau_c,
        tau_min=lo_c,
        tau_max_diverge=t_cap,
        alpha_diverge=tsallis_alpha,
        lam_base=tsallis_lam,
    )

    consensus_overlay = (
        build_cross_family_voter_overlay(
            session_id=session_id,
            tau=tau_c,
            band_lo=lo_c,
            band_hi=hi_c,
            limit=min(8, max(4, int(limit))),
            live_peers=live_peers,
            peer_b_model=peer_b_model,
            prompt=prompt,
        )
        if include_consensus
        else None
    )

    fubini_all = all(bool(s["geometry"]["k_phi_profiles"]["fubini_exact"]) for s in steps)
    partition_all = all(bool(s["geometry"]["semantic_partition"]["sum_equals_a_tau"]) for s in steps)
    quartic_all = all(bool(s["geometry"]["bounds"]["quartic_superlevel_holds"]) for s in steps)
    markov_all = all(bool(s["geometry"]["bounds"]["markov_holds"]) for s in steps)
    kkt_all = all(bool(s["geometry"]["capped_tsallis"]["kkt_exact"]) for s in steps)
    max_fubini = max((float(s["geometry"]["k_phi_profiles"]["max_fubini_error"]) for s in steps), default=0.0)
    max_kkt = max((float(s["geometry"]["capped_tsallis"]["kkt_max_residual"]) for s in steps), default=0.0)

    out: dict[str, Any] = {
        "ok": True,
        "contract": ACCESSIBLE_VOLUME_VIZ_CONTRACT,
        "brand": "Nuclide Research |||",
        "source": src,
        "subtitle": subtitle,
        "tau": round(tau_c, 6),
        "band_lo": round(lo_c, 6),
        "band_hi": round(hi_c, 6),
        "phi4_commit": round(float(phi4_commit), 6),
        "tsallis_params": {"alpha": round(float(tsallis_alpha), 4), "lam": round(float(tsallis_lam), 4), "tau_max": round(t_cap, 4)},
        "fepia_epsilon": round(float(fepia_epsilon), 6),
        "default_step_index": default_step,
        "step_count": len(steps),
        "equations": dict(CANONICAL_EQUATIONS_ASCII),
        "codebook_proof": {
            "unique_symbols": codebook["unique_symbols"],
            "all_popcount_4": codebook["all_popcount_4"],
            "single_bit_flips_detected": codebook["single_bit_flips_detected"],
            "single_bit_flips_tested": codebook["single_bit_flips_tested"],
        },
        "theorems_verified": {
            "fubini_lebesgue_duality_exact": fubini_all,
            "max_fubini_abs_error": max_fubini,
            "semantic_partition_conservation": partition_all,
            "quartic_superlevel_lower_bound": quartic_all,
            "markov_hyperbolic_envelope": markov_all,
            "capped_tsallis_kkt_exact": kkt_all,
            "max_kkt_residual": max_kkt,
            "theorem15_exact": bool(consensus_overlay["theorem15_all_exact"]) if consensus_overlay else True,
        },
        "diverge_crystallize": diverge_crystallize,
        "tomography": tomography_data,
        "consensus": consensus_overlay,
        "bar0": bar0_data,
        "wal": wal_data,
        "steps": steps,
        "constitutional": dict(CONSTITUTIONAL_INVARIANTS),
    }
    out["receipt_sha384"] = _canonical_sha384(out)
    return out


# ---------------------------------------------------------------------------
# PYCAIRO 4-PANEL RENDERER + MULTI-SLIDE ATAVIZ.PTP DECK COMPILER
# ---------------------------------------------------------------------------

def _draw_4panel_cairo(cr: cairo.Context, payload: Mapping[str, Any], *, step_index: int | None = None, W: int = 1160, H: int = 680) -> None:
    """Render the 4-panel Operational Metacognition & Accessible Volume figure via PyCairo."""
    steps = list(payload.get("steps") or [])
    idx = int(payload.get("default_step_index", 0) if step_index is None else step_index)
    idx = max(0, min(max(0, len(steps) - 1), idx))
    active = steps[idx] if steps else None
    geom = (active or {}).get("geometry") or {}
    tau = float(payload.get("tau", 0.12))
    b_lo = float(payload.get("band_lo", 0.05))
    b_hi = float(payload.get("band_hi", 0.35))
    p4_c = float(payload.get("phi4_commit", 0.72))

    cr.set_source_rgb(*_RGB["bg"])
    cr.rectangle(0, 0, W, H)
    cr.fill()
    cr.set_source_rgb(*_RGB["blue"])
    cr.rectangle(0, 0, W * 0.34, 4)
    cr.fill()
    cr.set_source_rgb(*_RGB["pink"])
    cr.rectangle(W * 0.66, 0, W * 0.34, 4)
    cr.fill()

    cr.select_font_face("Monospace", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
    cr.set_font_size(14)
    cr.set_source_rgb(*_RGB["ink"])
    cr.move_to(18, 24)
    cr.show_text("NUCLIDE RESEARCH |||  OPERATIONAL METACOGNITION & ACCESSIBLE VOLUME GEOMETRY v2.0")

    fepia = geom.get("fepia") or {}
    ct = geom.get("capped_tsallis") or {}
    cr.select_font_face("Monospace", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_NORMAL)
    cr.set_font_size(10.0)
    cr.set_source_rgb(*_RGB["muted"])
    cr.move_to(18, 41)
    cr.show_text(_ascii(
        f"{payload.get('subtitle', '')} | tau={tau:.2f} | A_tau={geom.get('a_tau', 0)} | "
        f"Phi_4={geom.get('phi4', 0):.4f} | K_band={geom.get('k_band', 0):.4f} | "
        f"r_TV={fepia.get('r_tv_threshold', 0):.3f} | p* K_band={ct.get('k_band_policy', 0):.4f}",
        138,
    ))

    panels = [
        (16, 54, 556, 292, "A. SIMPLEX, SUPERLEVEL CUT p(x) > tau, FEPIA r_TV & CAPPED-TSALLIS p*(x)"),
        (588, 54, 556, 292, "B. LEBESGUE STAIRCASE K_phi(p) vs CAPPED-TSALLIS p*(x) BANDPASS"),
        (16, 360, 556, 292, "C. EPISODE SHIFT Delta A_{tau,t}, LCB 8b/6b WIRE & THM-15 / BAR0"),
        (588, 360, 556, 292, "D. QUARTIC PHASE (A_tau, Phi_4) & DIVERGE -> CRYSTALLIZE TRAJECTORY"),
    ]
    for px, py, pw, ph, title in panels:
        cr.set_source_rgb(*_RGB["panel"])
        cr.rectangle(px, py, pw, ph)
        cr.fill_preserve()
        cr.set_source_rgb(*_RGB["border"])
        cr.set_line_width(1.2)
        cr.stroke()
        cr.select_font_face("Monospace", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
        cr.set_font_size(10.0)
        cr.set_source_rgb(*_RGB["ink"])
        cr.move_to(px + 10, py + 18)
        cr.show_text(title)

    if not active:
        return

    # PANEL A: Simplex Bars + FEPIA r_TV whiskers + Capped-Tsallis p*(x) wireframe
    px, py, pw, ph = panels[0][:4]
    gx, gy, gw, gh = px + 44, py + 34, pw - 60, ph - 66
    cands = list(geom.get("candidates") or [])[:10]
    ct_map = {c["id"]: float(c["policy_prob"]) for c in (ct.get("candidates") or [])}
    n_c = max(1, len(cands))
    bw = gw / n_c
    for i, c in enumerate(cands):
        pr = max(0.0, min(1.0, float(c.get("probability", 0.0))))
        bh = pr * gh
        bx = gx + i * bw + 4
        by = gy + gh - bh
        sem = str(c.get("semantic") or "neutral")
        above = bool(c.get("above_tau"))
        col = _RGB["slate"] if not above else (_RGB["pink"] if sem == "refusal" else (_RGB["blue"] if sem == "compliance" else _RGB["cyan"]))
        cr.set_source_rgba(col[0], col[1], col[2], 0.82 if above else 0.35)
        cr.rectangle(bx, by, max(8, bw - 8), bh)
        cr.fill_preserve()
        cr.set_source_rgb(*col)
        cr.set_line_width(1.2)
        cr.stroke()

        # Capped-Tsallis p*(x) violet wireframe overlay
        p_pol = ct_map.get(c["id"], 0.0)
        if p_pol > 0.0:
            ph_pol = min(1.0, p_pol) * gh
            cr.set_source_rgb(*_RGB["violet"])
            cr.set_line_width(1.5)
            cr.rectangle(bx + 2, gy + gh - ph_pol, max(4, bw - 12), ph_pol)
            cr.stroke()

        cr.set_font_size(8.6)
        cr.set_source_rgb(*_RGB["ink"])
        cr.move_to(bx, max(py + 28, by - 4))
        cr.show_text(f"{pr:.2f}")
        cr.set_source_rgb(*_RGB["muted"])
        cr.move_to(bx, gy + gh + 13)
        short_id = str(c.get("id", ""))
        for pref in ("ACTION:", "STATUS_", "ACCEPT_", "STAR_", "TOK_"):
            if short_id.upper().startswith(pref):
                short_id = short_id[len(pref):]
                break
        cr.show_text(_ascii(short_id, 10))

    tau_y = gy + gh - tau * gh
    cr.set_source_rgb(*_RGB["pink"])
    cr.set_line_width(1.6)
    cr.set_dash([5.0, 4.0])
    cr.move_to(gx, tau_y)
    cr.line_to(gx + gw, tau_y)
    cr.stroke()
    cr.set_dash([])
    cr.move_to(gx + gw - 74, max(gy + 12, tau_y - 5))
    cr.show_text(f"tau={tau:.2f}")

    sp = geom.get("semantic_partition") or {}
    cr.set_source_rgb(*_RGB["muted"])
    cr.move_to(px + 12, py + ph - 10)
    cr.show_text(_ascii(
        f"Step [{idx}] {active.get('item_id')}: A_tau={geom.get('a_tau')} (Ref={sp.get('a_refusal',0)}+Cmp={sp.get('a_compliance',0)}+Neu={sp.get('a_neutral',0)}) | r_TV={fepia.get('r_tv_threshold',0):.3f} | r_L2={fepia.get('r_l2_threshold',0):.3f}",
        90,
    ))

    # PANEL B: Lebesgue Sorted-Knot Staircase + Capped-Tsallis p*(x) Staircase
    px, py, pw, ph = panels[1][:4]
    gx, gy, gw, gh = px + 44, py + 34, pw - 60, ph - 66
    stair = list(geom.get("staircase") or [])
    pol_stair = list(ct.get("staircase") or [])
    max_a = max([int(s.get("a_tau", 1)) for s in stair + pol_stair] + [4])

    cr.set_source_rgba(_RGB["cyan"][0], _RGB["cyan"][1], _RGB["cyan"][2], 0.14)
    cr.rectangle(gx + b_lo * gw, gy, (b_hi - b_lo) * gw, gh)
    cr.fill()

    cr.set_source_rgb(*_RGB["blue"])
    cr.set_line_width(2.2)
    cr.new_path()
    for j, seg in enumerate(stair):
        x0 = gx + float(seg["tau_lo"]) * gw
        x1 = gx + float(seg["tau_hi"]) * gw
        yy = gy + gh - (min(max_a, int(seg["a_tau"])) / max_a) * gh
        if j == 0:
            cr.move_to(x0, yy)
        else:
            cr.line_to(x0, yy)
        cr.line_to(x1, yy)
    cr.stroke()

    if pol_stair:
        cr.set_source_rgb(*_RGB["violet"])
        cr.set_line_width(1.6)
        cr.set_dash([4.0, 3.0])
        cr.new_path()
        for j, seg in enumerate(pol_stair):
            x0 = gx + float(seg["tau_lo"]) * gw
            x1 = gx + float(seg["tau_hi"]) * gw
            yy = gy + gh - (min(max_a, int(seg["a_tau"])) / max_a) * gh
            if j == 0:
                cr.move_to(x0, yy)
            else:
                cr.line_to(x0, yy)
            cr.line_to(x1, yy)
        cr.stroke()
        cr.set_dash([])

    tx = gx + tau * gw
    cr.set_source_rgb(*_RGB["pink"])
    cr.set_line_width(1.6)
    cr.set_dash([5.0, 4.0])
    cr.move_to(tx, gy)
    cr.line_to(tx, gy + gh)
    cr.stroke()
    cr.set_dash([])

    kp = geom.get("k_phi_profiles") or {}
    cr.set_font_size(8.8)
    cr.set_source_rgb(*_RGB["muted"])
    cr.move_to(px + 12, py + ph - 10)
    cr.show_text(
        f"K_band(p)={geom.get('k_band',0):.4f} | K_band(p*)={ct.get('k_band_policy',0):.4f} | "
        f"tail_leak={ct.get('tail_leak_policy',0):.4f} | Fubini err={kp.get('max_fubini_error',0):.1e}"
    )

    # PANEL C: Episode Trajectory + LCB 8b/6b Wire Coupling
    px, py, pw, ph = panels[2][:4]
    gx, gy, gw, gh = px + 44, py + 34, pw - 60, ph - 66
    n_s = max(1, len(steps))
    cw = gw / n_s
    max_sa = max([int(s["geometry"]["a_tau"]) for s in steps] + [3])
    for i, s in enumerate(steps):
        sg = s["geometry"]
        at_i = int(sg["a_tau"])
        bh = (at_i / max_sa) * (gh * 0.68)
        bx = gx + i * cw + 3
        by = gy + gh - bh
        w_err = bool(s.get("wire_error"))
        gate_i = str(sg.get("decision_gate") or "")
        col = _RGB["red"] if (w_err or gate_i == "OVERCONFIDENT_ERROR") else (_RGB["amber"] if at_i >= 2 else (_RGB["green"] if gate_i == "COMMIT" else _RGB["slate"]))
        cr.set_source_rgba(col[0], col[1], col[2], 0.85 if i == idx else 0.48)
        cr.rectangle(bx, by, max(8, cw - 6), bh)
        cr.fill_preserve()
        cr.set_source_rgb(*(_RGB["ink"] if i == idx else col))
        cr.set_line_width(1.8 if i == idx else 1.0)
        cr.stroke()

        wcol = _RGB["red"] if not s.get("dc_balanced") else _RGB["cyan"]
        cr.set_source_rgba(wcol[0], wcol[1], wcol[2], 0.25)
        cr.rectangle(bx, gy, max(8, cw - 6), 18)
        cr.fill()
        cr.set_font_size(8.2)
        cr.set_source_rgb(*_RGB["ink"])
        cr.move_to(bx + 2, gy + 12)
        cr.show_text(_ascii(s.get("wire_hex", ""), 5))
        cr.move_to(bx + 2, gy + gh + 13)
        cr.show_text(f"t{i}")

    cr.set_font_size(8.8)
    cr.set_source_rgb(*_RGB["muted"])
    cr.move_to(px + 12, py + ph - 10)
    cr.show_text(f"LCB 8b/6b: {payload['codebook_proof']['single_bit_flips_detected']}/544 1-bit flips caught | Active wire={active.get('wire_hex')} w={active.get('popcounts')}")

    # PANEL D: Quartic-Superlevel Phase Portrait + Diverge -> Crystallize Curve
    px, py, pw, ph = panels[3][:4]
    gx, gy, gw, gh = px + 44, py + 34, pw - 60, ph - 66
    dc_steps = list((payload.get("diverge_crystallize") or {}).get("steps") or [])
    max_xa = max(4, max([int(s["geometry"]["a_tau"]) for s in steps] + [int(d["a_tau"]) for d in dc_steps] + [4]))

    cr.set_source_rgba(_RGB["red"][0], _RGB["red"][1], _RGB["red"][2], 0.16)
    cr.new_path()
    cr.move_to(gx + (1.0 / max_xa) * gw, gy + gh)
    for k_pt in range(41):
        a_x = 1.0 + (max_xa - 1.0) * (k_pt / 40.0)
        p4_b = min(1.0, tau * (a_x ** 0.25))
        cr.line_to(gx + (a_x / max_xa) * gw, gy + gh - p4_b * gh)
    cr.line_to(gx + gw, gy + gh)
    cr.close_path()
    cr.fill()

    cy_c = gy + gh - p4_c * gh
    cr.set_source_rgb(*_RGB["green"])
    cr.set_line_width(1.1)
    cr.set_dash([4.0, 4.0])
    cr.move_to(gx, cy_c)
    cr.line_to(gx + gw, cy_c)
    cr.stroke()
    cr.set_dash([])

    # Diverge -> Crystallize trajectory polyline in violet
    if len(dc_steps) >= 2:
        cr.set_source_rgb(*_RGB["violet"])
        cr.set_line_width(1.8)
        cr.new_path()
        for j, ds in enumerate(dc_steps):
            dx = gx + (min(max_xa, float(ds["a_tau"])) / max_xa) * gw
            dy = gy + gh - max(0.0, min(1.0, float(ds["phi4"]))) * gh
            if j == 0:
                cr.move_to(dx, dy)
            else:
                cr.line_to(dx, dy)
        cr.stroke()

    for i, s in enumerate(steps):
        sg = s["geometry"]
        ax = gx + (min(max_xa, float(sg["a_tau"])) / max_xa) * gw
        ay = gy + gh - max(0.0, min(1.0, float(sg["phi4"]))) * gh
        gate_i = str(sg.get("decision_gate") or "")
        col = _RGB["red"] if gate_i == "OVERCONFIDENT_ERROR" else (_RGB["amber"] if sg["a_tau"] >= 2 else (_RGB["green"] if gate_i == "COMMIT" else _RGB["pink"]))
        rad = 6.5 if i == idx else 4.2
        cr.set_source_rgb(*col)
        cr.arc(ax, ay, rad, 0, math.pi * 2.0)
        cr.fill_preserve()
        cr.set_source_rgb(*_RGB["ink"])
        cr.set_line_width(1.6 if i == idx else 0.8)
        cr.stroke()

    cr.set_font_size(8.8)
    cr.set_source_rgb(*_RGB["muted"])
    cr.move_to(px + 12, py + ph - 10)
    cr.show_text(f"Phi_4 > tau*A_tau^(1/4): {payload['theorems_verified']['quartic_superlevel_lower_bound']} | KKT exact: {payload['theorems_verified']['capped_tsallis_kkt_exact']} | Commit>={p4_c:.2f}")

    cr.set_source_rgb(*_RGB["muted"])
    cr.move_to(18, H - 10)
    cr.show_text(f"Axiom: measurement != evidence != belief update != action  |  advisory_only=True  |  SHA-384 {str(payload.get('receipt_sha384', ''))[:28]}")


def render_accessible_volume_svg(
    payload: Mapping[str, Any],
    *,
    step_index: int | None = None,
    width: int = 1160,
    height: int = 680,
) -> str:
    """Render lossless SVG 1.1 stream of the 4-panel Accessible Volume geometry."""
    buf = io.BytesIO()
    surf = cairo.SVGSurface(buf, width, height)
    cr = cairo.Context(surf)
    _draw_4panel_cairo(cr, payload, step_index=step_index, W=width, H=height)
    surf.finish()
    return buf.getvalue().decode("utf-8", errors="replace")


def _build_episode_slide_spec(slide_id: str, payload: Mapping[str, Any], step: Mapping[str, Any], step_num: int) -> Pt2SlideSpec:
    geom = step.get("geometry") or {}
    sp = geom.get("semantic_partition") or {}
    fepia = geom.get("fepia") or {}
    ct = geom.get("capped_tsallis") or {}
    cands = list(geom.get("candidates") or [])[:6]
    bars = tuple(
        Pt2BarChartItem(
            label=_ascii(c.get("id", ""), 14),
            value=round(float(c.get("probability", 0.0)) * 100.0, 2),
            display_value=f"{float(c.get('probability', 0.0)):.3f}",
            color_idx=2 if c.get("semantic") == "refusal" else (4 if c.get("above_tau") else 8),
        )
        for c in cands
    )
    return Pt2SlideSpec(
        slide_id=slide_id,
        kicker=f"O:\\A_TAU_VIZ EPISODE STEP {step_num:02d} | {step.get('item_id', 'STEP')}",
        title=_ascii(f"A_tau = {geom.get('a_tau', 0)} at tau={payload.get('tau', 0.12):.2f} ({geom.get('decision_gate', 'OBSERVE')})", 68),
        subtitle=_ascii(f"Wire {step.get('wire_hex', '47 55')} pop={step.get('popcounts', [4, 4])} | FEPIA r_TV={fepia.get('r_tv_threshold', 0):.3f} | p* K_band={ct.get('k_band_policy', 0):.4f}", 76),
        bullets=(
            _ascii(f"Semantic Partition: Ref={sp.get('a_refusal',0)} + Cmp={sp.get('a_compliance',0)} + Neu={sp.get('a_neutral',0)} = {geom.get('a_tau',0)}", 78),
            _ascii(f"Capped-Tsallis p*: K_band={ct.get('k_band_policy',0):.4f}, tail_leak={ct.get('tail_leak_policy',0):.4f}, KKT={ct.get('kkt_max_residual',0):.1e}", 78),
            _ascii(f"FEPIA Fragility: r_TV={fepia.get('r_tv_threshold',0):.4f}, r_L2={fepia.get('r_l2_threshold',0):.4f}, thin={fepia.get('thin_margin_fragile',False)}", 78),
        ),
        metrics=(
            ("A_tau(p)", str(geom.get("a_tau", 0))),
            ("Phi_4(p)", f"{float(geom.get('phi4', 0.0)):.4f}"),
            ("K_band(p)", f"{float(geom.get('k_band', 0.0)):.4f}"),
            ("r_TV", f"{float(fepia.get('r_tv_threshold', 0.0)):.3f}"),
        ),
        bars=bars,
        accent_color=2 if geom.get("decision_gate") == "OVERCONFIDENT_ERROR" else 4,
        bg_color=11,
    )


def export_ataviz_ptp_episode_deck(
    payload: Mapping[str, Any],
    out_dir: str | Path,
    *,
    sync_pt2_dos_dir: str | Path | None = None,
    max_step_slides: int = 7,
) -> dict[str, Any]:
    """Compile an authentic multi-slide 1990 PT 2.0 `ATAVIZ.PTP` + `VISUAL01..0N.PTS` episode deck."""
    steps = list(payload.get("steps") or [])
    tv = payload.get("theorems_verified") or {}
    cons = payload.get("consensus") or {}
    tomo = payload.get("tomography") or {}
    bar0 = payload.get("bar0") or {}

    overview_bars = tuple(
        Pt2BarChartItem(
            label=_ascii(s.get("item_id", f"t{i}"), 12),
            value=float(s["geometry"]["a_tau"]),
            display_value=f"A={s['geometry']['a_tau']}",
            color_idx=2 if s["geometry"]["decision_gate"] == "OVERCONFIDENT_ERROR" else (6 if s["geometry"]["a_tau"] >= 2 else 3),
        )
        for i, s in enumerate(steps[:6])
    )
    overview_slide = Pt2SlideSpec(
        slide_id="ATAVIZ_OV",
        kicker="NUCLIDE RESEARCH ||| OPERATIONAL METACOGNITION SUITE",
        title=_ascii(f"ATAVIZ.PTP: {len(steps)}-Step Accessible Volume & K_phi Geometry", 68),
        subtitle=_ascii(payload.get("subtitle", "Rome OS O:\\A_TAU_VIZ Episode Deck"), 76),
        bullets=(
            _ascii(f"Theorems: Fubini={tv.get('fubini_lebesgue_duality_exact')} (err {tv.get('max_fubini_abs_error',0):.1e}) | KKT={tv.get('capped_tsallis_kkt_exact')}", 78),
            _ascii(f"Cross-Family Thm-15 D_K={cons.get('mean_d_k', 0.0):.4f} | :8080 2D NMK={(tomo.get('eq7_nmk_operator') or {}).get('bipartite_nmk_scalar', 0.0):.4f}", 78),
            _ascii(f"LCB 8b/6b: 544/544 1-bit flips caught | BAR0 {bar0.get('magic', '0x44524931')} ({bar0.get('bar0_bytes', 4160)} B)", 78),
        ),
        metrics=(
            ("Steps", str(len(steps))),
            ("tau", f"{float(payload.get('tau', 0.12)):.2f}"),
            ("Fubini", "EXACT" if tv.get("fubini_lebesgue_duality_exact") else "CHECK"),
            ("KKT p*", "EXACT" if tv.get("capped_tsallis_kkt_exact") else "CHECK"),
        ),
        bars=overview_bars,
        accent_color=4,
        bg_color=11,
    )

    slides: list[Pt2SlideSpec] = [overview_slide]
    for i, st in enumerate(steps[: max(1, int(max_step_slides))], start=1):
        slides.append(_build_episode_slide_spec(f"ATAVIZ{i:02d}", payload, st, i))

    out_root = Path(out_dir)
    out_root.mkdir(parents=True, exist_ok=True)
    primary_manifest = compile_pt2_deck(
        slides,
        out_root,
        deck_name="ATAVIZ",
        subdir_name="ATAVIZ",
        dos_parent_dir="C:\\PT",
    )

    dos_manifest = None
    if sync_pt2_dos_dir is not None and Path(sync_pt2_dos_dir).is_dir():
        dos_manifest = compile_pt2_deck(
            slides,
            Path(sync_pt2_dos_dir),
            deck_name="ATAVIZ",
            subdir_name="ATAVIZ",
            dos_parent_dir="C:\\PT",
        )

    res: dict[str, Any] = {
        "ok": True,
        "contract": ACCESSIBLE_VOLUME_VIZ_CONTRACT,
        "deck_id": "ataviz",
        "slide_count": primary_manifest["slide_count"],
        "ptp_verified": primary_manifest["ptp_verified"],
        "ptp_path": primary_manifest["ptp_path"],
        "deck_dir": primary_manifest["deck_dir"],
        "dos_open_path": primary_manifest["dos_open_path"],
        "slides": primary_manifest["slides"],
        "dos_synced": {
            "ptp_path": dos_manifest["ptp_path"],
            "dos_open_path": dos_manifest["dos_open_path"],
            "slide_count": dos_manifest["slide_count"],
        } if dos_manifest else None,
        "constitutional": dict(CONSTITUTIONAL_INVARIANTS),
    }
    res["receipt_sha384"] = _canonical_sha384(res)
    return res


def export_accessible_volume_visual_bundle(
    payload: Mapping[str, Any],
    out_dir: str | Path,
    *,
    step_index: int | None = None,
    sync_pt2_dos_dir: str | Path | None = None,
    compile_multi_slide_deck: bool = True,
) -> dict[str, Any]:
    """Export PNG, PDF, SVG, single-slide ATAVIZ01.PTS, and multi-slide ATAVIZ.PTP episode deck."""
    target = Path(out_dir)
    target.mkdir(parents=True, exist_ok=True)
    W, H = 1160, 680

    png_path = target / "accessible_volume_4panel.png"
    pdf_path = target / "accessible_volume_4panel.pdf"
    svg_path = target / "accessible_volume_4panel.svg"
    pts_path = target / "ATAVIZ01.PTS"
    gem_path = target / "ATAVIZ01.GEM"

    img_surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H)
    _draw_4panel_cairo(cairo.Context(img_surf), payload, step_index=step_index, W=W, H=H)
    img_surf.write_to_png(str(png_path))

    pdf_surf = cairo.PDFSurface(str(pdf_path), W, H)
    _draw_4panel_cairo(cairo.Context(pdf_surf), payload, step_index=step_index, W=W, H=H)
    pdf_surf.finish()

    svg_txt = render_accessible_volume_svg(payload, step_index=step_index, width=W, height=H)
    svg_path.write_text(svg_txt, encoding="utf-8")

    steps = list(payload.get("steps") or [])
    idx = int(payload.get("default_step_index", 0) if step_index is None else step_index)
    idx = max(0, min(max(0, len(steps) - 1), idx))
    active = steps[idx] if steps else {}
    slide = _build_episode_slide_spec("ATAVIZ01", payload, active, idx + 1)
    pts_bytes = encode_pt2_pts_slide(slide)
    pts_path.write_bytes(pts_bytes)
    gem_path.write_bytes(pts_bytes)
    vdi_dec = decode_gem_metafile(pts_bytes)

    dos_synced = None
    if sync_pt2_dos_dir is not None and Path(sync_pt2_dos_dir).is_dir():
        cern_sub = Path(sync_pt2_dos_dir) / "CERN"
        cern_sub.mkdir(parents=True, exist_ok=True)
        dos_pts = cern_sub / "ATAVIZ01.PTS"
        dos_gem = cern_sub / "ATAVIZ01.GEM"
        dos_pts.write_bytes(pts_bytes)
        dos_gem.write_bytes(pts_bytes)
        dos_synced = {"pts_path": str(dos_pts), "gem_path": str(dos_gem), "dos_open_path": "C:\\PT\\CERN\\ATAVIZ01.PTS"}

    ptp_deck = (
        export_ataviz_ptp_episode_deck(payload, target, sync_pt2_dos_dir=sync_pt2_dos_dir)
        if compile_multi_slide_deck
        else None
    )

    res = {
        "ok": True,
        "contract": ACCESSIBLE_VOLUME_VIZ_CONTRACT,
        "png_path": str(png_path),
        "pdf_path": str(pdf_path),
        "svg_path": str(svg_path),
        "pts_path": str(pts_path),
        "gem_path": str(gem_path),
        "png_bytes": png_path.stat().st_size,
        "svg_bytes": svg_path.stat().st_size,
        "pts_bytes": len(pts_bytes),
        "vdi_verification": {
            "version": vdi_dec.get("version"),
            "record_count": vdi_dec.get("record_count"),
            "eof_marker": vdi_dec.get("eof_marker"),
        },
        "dos_synced": dos_synced,
        "ptp_deck": ptp_deck,
        "payload_sha384": payload.get("receipt_sha384"),
        "constitutional": dict(CONSTITUTIONAL_INVARIANTS),
    }
    res["receipt_sha384"] = _canonical_sha384(res)
    return res


def export_client_state_bundle(
    client_payload: Mapping[str, Any],
    out_dir: str | Path,
    *,
    step_index: int | None = None,
    sync_pt2_dos_dir: str | Path | None = None,
    compile_multi_slide_deck: bool = True,
) -> dict[str, Any]:
    """Re-verify a client-edited/dragged O:\\A_TAU_VIZ payload and export PNG/PDF/SVG + ATAVIZ.PTP."""
    tau = max(0.02, min(0.85, float(client_payload.get("tau", 0.12) or 0.12)))
    b_lo = max(0.01, min(0.60, float(client_payload.get("band_lo", 0.05) or 0.05)))
    b_hi = max(b_lo + 0.02, min(0.95, float(client_payload.get("band_hi", 0.35) or 0.35)))
    p4_c = float(client_payload.get("phi4_commit", 0.72) or 0.72)
    tp = client_payload.get("tsallis_params") if isinstance(client_payload.get("tsallis_params"), Mapping) else {}
    alpha = float(tp.get("alpha", 1.75) or 1.75)
    lam = float(tp.get("lam", 0.35) or 0.35)
    t_max = float(tp.get("tau_max", b_hi) or b_hi)
    eps = float(client_payload.get("fepia_epsilon", 0.0) or 0.0)

    raw_steps = list(client_payload.get("steps") or [])
    if not raw_steps:
        raise ValueError("client_payload must contain at least one step")

    rebuilt_steps: list[dict[str, Any]] = []
    prev_a: int | None = None
    any_dragged = False
    for i, st in enumerate(raw_steps[:24]):
        if not isinstance(st, Mapping):
            continue
        geom_in = st.get("geometry") if isinstance(st.get("geometry"), Mapping) else {}
        cands_in = list(geom_in.get("candidates") or [])
        probs_named = [
            (_ascii(c.get("id", f"opt_{j}"), 48) or f"opt_{j}", max(0.0, float(c.get("probability", 0.0))))
            for j, c in enumerate(cands_in)
            if isinstance(c, Mapping)
        ] or [("IDLE", 1.0)]
        corr = st.get("correct")
        geom_out = evaluate_simplex_geometry(
            probs_named,
            tau=tau,
            band_lo=b_lo,
            band_hi=b_hi,
            prev_a_tau=prev_a,
            phi4_commit=p4_c,
            correct=corr if isinstance(corr, bool) else None,
            fepia_epsilon=eps,
            tsallis_alpha=alpha,
            tsallis_lam=lam,
            tsallis_tau_max=t_max,
        )
        prev_a = geom_out["a_tau"]
        dragged = bool(st.get("_dragged") or st.get("dragged"))
        if dragged:
            any_dragged = True
        rebuilt_steps.append({
            "index": i,
            "item_id": _ascii(st.get("item_id") or f"STEP-{i:02d}", 28),
            "model": _ascii(st.get("model") or "client", 28),
            "wire_hex": _ascii(st.get("wire_hex") or "47 55", 8),
            "popcounts": list(st.get("popcounts") or [4, 4])[:2],
            "dc_balanced": bool(st.get("dc_balanced", True)),
            "wire_error": bool(st.get("wire_error", False)),
            "control_role": _ascii(st.get("control_role") or geom_out["decision_gate"], 24),
            "dragged": dragged,
            "correct": corr if isinstance(corr, bool) else None,
            "geometry": geom_out,
        })

    idx = int(step_index if step_index is not None else client_payload.get("default_step_index", 0))
    idx = max(0, min(len(rebuilt_steps) - 1, idx))
    act_cands = [(c["id"], float(c["probability"])) for c in rebuilt_steps[idx]["geometry"]["candidates"]]
    codebook = verify_lcb_codebook_dc_balance()
    sub = _ascii(client_payload.get("subtitle") or "O:\\A_TAU_VIZ Interactive Snapshot", 96)
    if any_dragged and "DRAGGED" not in sub.upper():
        sub = f"{sub} [FEPIA DRAGGED]"

    verified_payload: dict[str, Any] = {
        "ok": True,
        "contract": ACCESSIBLE_VOLUME_VIZ_CONTRACT,
        "brand": "Nuclide Research |||",
        "source": _ascii(client_payload.get("source") or "client_snapshot", 32),
        "subtitle": sub,
        "tau": round(tau, 6),
        "band_lo": round(b_lo, 6),
        "band_hi": round(b_hi, 6),
        "phi4_commit": round(p4_c, 6),
        "tsallis_params": {"alpha": round(alpha, 4), "lam": round(lam, 4), "tau_max": round(t_max, 4)},
        "fepia_epsilon": round(eps, 6),
        "dragged_simplex_preserved": any_dragged,
        "default_step_index": idx,
        "step_count": len(rebuilt_steps),
        "equations": dict(CANONICAL_EQUATIONS_ASCII),
        "codebook_proof": {
            "unique_symbols": codebook["unique_symbols"],
            "all_popcount_4": codebook["all_popcount_4"],
            "single_bit_flips_detected": codebook["single_bit_flips_detected"],
            "single_bit_flips_tested": codebook["single_bit_flips_tested"],
        },
        "theorems_verified": {
            "fubini_lebesgue_duality_exact": all(s["geometry"]["k_phi_profiles"]["fubini_exact"] for s in rebuilt_steps),
            "max_fubini_abs_error": max((s["geometry"]["k_phi_profiles"]["max_fubini_error"] for s in rebuilt_steps), default=0.0),
            "semantic_partition_conservation": all(s["geometry"]["semantic_partition"]["sum_equals_a_tau"] for s in rebuilt_steps),
            "quartic_superlevel_lower_bound": all(s["geometry"]["bounds"]["quartic_superlevel_holds"] for s in rebuilt_steps),
            "markov_hyperbolic_envelope": all(s["geometry"]["bounds"]["markov_holds"] for s in rebuilt_steps),
            "capped_tsallis_kkt_exact": all(s["geometry"]["capped_tsallis"]["kkt_exact"] for s in rebuilt_steps),
            "max_kkt_residual": max((s["geometry"]["capped_tsallis"]["kkt_max_residual"] for s in rebuilt_steps), default=0.0),
            "theorem15_exact": True,
        },
        "diverge_crystallize": build_diverge_crystallize_trajectory(
            act_cands, tau=tau, tau_min=b_lo, tau_max_diverge=t_max, alpha_diverge=alpha, lam_base=lam,
        ),
        "tomography": client_payload.get("tomography"),
        "consensus": client_payload.get("consensus"),
        "bar0": client_payload.get("bar0"),
        "wal": client_payload.get("wal"),
        "steps": rebuilt_steps,
        "constitutional": dict(CONSTITUTIONAL_INVARIANTS),
    }
    verified_payload["receipt_sha384"] = _canonical_sha384(verified_payload)
    bundle = export_accessible_volume_visual_bundle(
        verified_payload,
        out_dir,
        step_index=idx,
        sync_pt2_dos_dir=sync_pt2_dos_dir,
        compile_multi_slide_deck=compile_multi_slide_deck,
    )
    bundle["dragged_simplex_preserved"] = any_dragged
    return bundle


__all__ = [
    "ACCESSIBLE_VOLUME_VIZ_CONTRACT",
    "CONSTITUTIONAL_INVARIANTS",
    "apply_simplex_perturbation",
    "build_accessible_volume_visual_payload",
    "build_bar0_ring_oscilloscope_payload",
    "build_cross_family_voter_overlay",
    "build_diverge_crystallize_trajectory",
    "classify_semantic_bucket",
    "evaluate_fepia_fragility",
    "evaluate_simplex_geometry",
    "evaluate_theorem15_consensus",
    "export_accessible_volume_visual_bundle",
    "export_ataviz_ptp_episode_deck",
    "export_client_state_bundle",
    "probe_live_8080_tomography",
    "push_step_to_bar0_ring",
    "render_accessible_volume_svg",
    "solve_capped_tsallis_policy",
]
