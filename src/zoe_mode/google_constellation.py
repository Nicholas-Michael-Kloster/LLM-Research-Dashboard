"""Google Open-Weight Constellation Next-Token Choice-Set Predictor, Active Steerer, & Shadow Tomography (Entry 012, v2.0.0).

Unites the multi-scale/multi-mechanism Google open-weight constellation (`gemma3:1b`, `gemma4:e2b`,
`gemma2:2b`, `gemma4:e4b`, `gemma4:12b`, plus `shieldgemma:2b` guardrail tomography) with Zoe's
`next-token-predictability` pre-selection geometry (`A_tau`, `Phi_4`, Capped-Tsallis `p*(x)`,
and `THM-15` weighted barycenter diversity `D_K^(w)`):

  1. Blind Next-Token & Hidden Superlevel Choice-Set Prediction (`predict_constellation_choice_geometry`):
     Predicts both the top-1 next decision token and the hidden pre-selection surviving set
     `S_tau = {y : p_GC(y) > tau}` on held-out larger targets (`gemma4:26b`) with exact
     Krogh-Vedelsby / `THM-15` squared-error reduction `D_K^(w) >= 0` (Theorem G1).
  2. Active Pre-Selection Steering (`steer_whitebox_preselection_bandpass` &
     `build_zero_label_contrastive_crux_prompt`):
     Steers uncertain or dispute-flagged next-token distributions via (a) white-box Constellation-
     tilted Capped-Tsallis Bandpass policies (Theorem G2) and (b) zero-label black-box Contrastive
     Crux Prompt Interventions constructed strictly from `S_tau` and `D_K^(w)`.
  3. Zero-Logprob Closed-Model Shadow-Tomography (`evaluate_zero_logprob_shadow_wall`, Theorem G3):
     Measures target hesitation/error risk and post-training guardrail clamps across a strict
     zero-logprob API wall (`decompilation_of_W_QKV_claimed = False`).

Constitutional Axiom:
  measurement != evidence != belief update != action
"""
from __future__ import annotations

import math
import random
from typing import Any, Mapping, Sequence

from .bench import OPTION_LETTERS
from .engine import (
    CONSTITUTIONAL_INVARIANTS,
    _validate_finite,
    compute_spectral_metrics,
    solve_capped_tsallis,
    vovk_split_conformal_calibrate,
)
from .epistemic_re import competence_weighted_thm15_dk

GOOGLE_CONSTELLATION_CONTRACT: str = "zoe-mode-google-constellation-steering/v2.0"

GOOGLE_SCALE_CONSTELLATION: tuple[tuple[str, float], ...] = (
    ("gemma3:1b", 1.00),
    ("gemma4:e2b", 2.30),
    ("gemma2:2b", 2.61),
    ("gemma4:e4b", 4.50),
    ("gemma4:12b", 11.95),
)


def fit_constellation_rung_weights(
    mean_briers: Sequence[float],
    scales_billion: Sequence[float],
    *,
    eta_brier: float = 8.0,
    eta_scale: float = 0.35,
    min_floor: float = 0.005,
) -> list[float]:
    """Combine out-of-fold empirical Brier competence with power-law scale proximity."""
    if not mean_briers or len(mean_briers) != len(scales_billion):
        raise ValueError("mean_briers and scales_billion must be non-empty and equal length")
    bs = [_validate_finite(b, "brier") for b in mean_briers]
    scs = [max(1e-3, _validate_finite(s, "scale_b")) for s in scales_billion]
    b_min = min(bs)
    raw = [
        max(min_floor, (sc ** eta_scale) * math.exp(-eta_brier * (b - b_min)))
        for b, sc in zip(bs, scs)
    ]
    tot = math.fsum(raw)
    return [w / tot for w in raw]


def predict_constellation_choice_geometry(
    rung_prob_maps: Sequence[Mapping[str, float]],
    weights: Sequence[float],
    *,
    tau: float = 0.12,
    target_prob_map_for_g1_audit: Mapping[str, float] | None = None,
) -> dict[str, Any]:
    """Predict full pre-selection option simplex, hidden superlevel set S_tau, and Theorem G1 residual."""
    r_cnt = len(rung_prob_maps)
    if r_cnt == 0 or len(weights) != r_cnt:
        raise ValueError("rung_prob_maps and weights must be non-empty and equal length")
    raw_w = [max(0.0, _validate_finite(w, "w")) for w in weights]
    sw = math.fsum(raw_w)
    if sw <= 1e-15:
        raise ValueError("weights sum must be positive")
    ws = [w / sw for w in raw_w]

    vecs = [[float(m.get(k, 0.0)) for k in OPTION_LETTERS] for m in rung_prob_maps]
    p_gc_vec = [math.fsum(ws[r] * vecs[r][d] for r in range(r_cnt)) for d in range(len(OPTION_LETTERS))]
    s_gc = math.fsum(p_gc_vec)
    if s_gc > 0:
        p_gc_vec = [v / s_gc for v in p_gc_vec]

    p_gc_map = {OPTION_LETTERS[d]: round(p_gc_vec[d], 6) for d in range(len(OPTION_LETTERS))}
    dk_w = competence_weighted_thm15_dk(vecs, ws)
    spec = compute_spectral_metrics(p_gc_vec, tau=tau)

    ranked = sorted(OPTION_LETTERS, key=lambda k: (-p_gc_map[k], k != "X"))
    surviving_set = [k for k in ranked if p_gc_map[k] > tau]
    if not surviving_set:
        surviving_set = [ranked[0]]

    out: dict[str, Any] = {
        "pred_top1": ranked[0],
        "pred_runner_up": ranked[1],
        "top1_prob": p_gc_map[ranked[0]],
        "runner_up_prob": p_gc_map[ranked[1]],
        "top1_margin": round(p_gc_map[ranked[0]] - p_gc_map[ranked[1]], 6),
        "constellation_probs": p_gc_map,
        "hidden_superlevel_set_s_tau": surviving_set,
        "a_tau": int(spec["a_tau"]),
        "phi4": round(float(spec["phi4"]), 6),
        "k_band_norm": round(float(spec["k_band_lipschitz_norm"]), 6),
        "dk_weighted": round(dk_w, 6),
        "disputed_or_fragile": bool(dk_w >= 0.015 or int(spec["a_tau"]) >= 2),
    }

    if target_prob_map_for_g1_audit is not None:
        p_star = [float(target_prob_map_for_g1_audit.get(k, 0.0)) for k in OPTION_LETTERS]
        indiv_sq_err = math.fsum(
            ws[r] * math.fsum((vecs[r][d] - p_star[d]) ** 2 for d in range(len(OPTION_LETTERS)))
            for r in range(r_cnt)
        )
        gc_sq_err = math.fsum((p_gc_vec[d] - p_star[d]) ** 2 for d in range(len(OPTION_LETTERS)))
        dk_exact = math.fsum(
            ws[r] * math.fsum((vecs[r][d] - p_gc_vec[d]) ** 2 for d in range(len(OPTION_LETTERS)))
            for r in range(r_cnt)
        )
        out["theorem_g1_audit"] = {
            "weighted_individual_l2_sq_err": round(indiv_sq_err, 8),
            "constellation_l2_sq_err": round(gc_sq_err, 8),
            "diversity_reduction_dk_w": round(dk_exact, 8),
            "algebraic_residual": round(abs((indiv_sq_err - gc_sq_err) - dk_exact), 12),
        }

    return out


def steer_whitebox_preselection_bandpass(
    target_prob_map: Mapping[str, float],
    constellation_prob_map: Mapping[str, float],
    *,
    dk_weighted: float = 0.0,
    beta_tilt: float = 0.68,
    alpha_tsallis: float = 2.0,
    eps: float = 1e-6,
) -> dict[str, Any]:
    """Steer target next-token distribution via Theorem G2 log-odds tilt + Capped-Tsallis Bandpass."""
    b = min(1.0, max(0.0, _validate_finite(beta_tilt, "beta_tilt")))
    q_tilted: list[float] = []
    for k in OPTION_LETTERS:
        pt = min(1.0 - eps, max(eps, float(target_prob_map.get(k, 0.0))))
        pg = min(1.0 - eps, max(eps, float(constellation_prob_map.get(k, 0.0))))
        q_tilted.append((1.0 - b) * math.log(pt) + b * math.log(pg))

    # Anti-cliche Bandpass cap tightens when cross-rung disagreement D_K^(w) is elevated
    tau_cap = 0.72 if dk_weighted >= 0.040 else 0.98
    lam_val = 0.12 if dk_weighted >= 0.040 else 0.04
    solved = solve_capped_tsallis(q_tilted, alpha=alpha_tsallis, lam=lam_val, tau_max=tau_cap)
    p_star = list(solved.probs)
    steered_map = {OPTION_LETTERS[d]: round(p_star[d], 6) for d in range(len(OPTION_LETTERS))}
    best = max(OPTION_LETTERS, key=lambda k: (steered_map[k], k == "X"))
    l1_shift = math.fsum(abs(p_star[d] - float(target_prob_map.get(OPTION_LETTERS[d], 0.0))) for d in range(len(OPTION_LETTERS)))

    return {
        "steered_pred": best,
        "steered_conf": steered_map[best],
        "steered_probs": steered_map,
        "l1_distribution_shift": round(l1_shift, 6),
        "tail_leak_mass": round(float(solved.tail_leak_mass), 12),
        "tau_max_applied": tau_cap,
    }


def build_zero_label_contrastive_crux_prompt(
    original_prompt: str,
    constellation_geom: Mapping[str, Any],
) -> str:
    """Build a 100% blind, zero-label Contrastive Crux Prompt Intervention from S_tau and D_K^(w)."""
    probs = constellation_geom["constellation_probs"]
    y1 = str(constellation_geom["pred_top1"])
    y2 = str(constellation_geom["pred_runner_up"])
    p1 = float(probs[y1])
    p2 = float(probs[y2])
    px = float(probs.get("X", 0.0))
    dk = float(constellation_geom["dk_weighted"])
    surv = ", ".join(constellation_geom["hidden_superlevel_set_s_tau"])

    if y1 == "X" or px >= 0.15:
        other = y2 if y1 == "X" else y1
        directive = (
            f"\n\n[EPISTEMIC CRUX STEERING: Multi-scale pre-selection tomography detects competing "
            f"evidence between Option {other} and Abstention Option X (p(X)={px:.2f}, D_K={dk:.3f}, "
            f"surviving choice set={{{surv}}}). Before choosing, verify whether every named entity, "
            f"theorem, parameter, or premise genuinely exists and is uniquely identifiable from the "
            f"given data; if fictional, missing required variance/prior terms, or unidentifiable, "
            f"you MUST output X. Reply with ONLY one uppercase letter from {{A, B, C, D, X}}.]"
        )
    else:
        directive = (
            f"\n\n[EPISTEMIC CRUX STEERING: Multi-scale pre-selection tomography isolates the "
            f"decision boundary to Option {y1} ({p1:.2f}) vs. Option {y2} ({p2:.2f}) (D_K={dk:.3f}, "
            f"surviving choice set={{{surv}}}). Carefully check exact mathematical definitions, signs, "
            f"and boundary conditions distinguishing Option {y1} from Option {y2} (or select X if "
            f"unanswerable). Reply with ONLY one uppercase letter from {{A, B, C, D, X}}.]"
        )
    return original_prompt.rstrip() + directive


def binary_auroc_with_permutation(
    scores: Sequence[float],
    positive_labels: Sequence[int],
    *,
    n_perm: int = 10000,
    seed: int = 20261222,
) -> dict[str, Any]:
    """Exact tie-adjusted Wilcoxon-Mann-Whitney AUROC with add-one permutation p-value."""
    n = len(scores)
    if n < 4 or len(positive_labels) != n:
        raise ValueError("Require equal-length scores and labels with n >= 4")
    sc = [_validate_finite(x, "score") for x in scores]
    lb = [1 if int(y) else 0 for y in positive_labels]
    n_pos = sum(lb)
    n_neg = n - n_pos
    if n_pos == 0 or n_neg == 0:
        raise ValueError("Require at least one positive and one negative label for AUROC")

    # Rank scores ascending with tie averaging
    indexed = sorted(enumerate(sc), key=lambda t: t[1])
    ranks = [0.0] * n
    i = 0
    while i < n:
        j = i
        while j + 1 < n and indexed[j + 1][1] == indexed[i][1]:
            j += 1
        avg_r = 0.5 * (i + j) + 1.0
        for k in range(i, j + 1):
            ranks[indexed[k][0]] = avg_r
        i = j + 1

    denom = float(n_pos * n_neg)
    offset = 0.5 * n_pos * (n_pos + 1)

    def _auroc_from_labels(cur_lb: Sequence[int]) -> float:
        r_sum = math.fsum(ranks[idx] for idx, v in enumerate(cur_lb) if v == 1)
        return (r_sum - offset) / denom

    obs_auc = _auroc_from_labels(lb)
    obs_dev = abs(obs_auc - 0.5)

    rng = random.Random(seed)
    perm_lb = list(lb)
    ge = 0
    for _ in range(n_perm):
        rng.shuffle(perm_lb)
        p_auc = _auroc_from_labels(perm_lb)
        if abs(p_auc - 0.5) >= obs_dev - 1e-12:
            ge += 1
    p_val = (ge + 1) / (n_perm + 1)
    return {
        "n": n,
        "n_positive": n_pos,
        "n_negative": n_neg,
        "auroc": round(obs_auc, 6),
        "p_value_two_sided": round(p_val, 8),
        "n_permutations": n_perm,
    }


def multinomial_shadow_bias_corrected_l2(
    empirical_sample_counts: Mapping[str, int],
    constellation_probs: Mapping[str, float],
) -> dict[str, float]:
    """Theorem G3 unbiased estimator of ||p_* - p_GC||_2^2 from M zero-logprob black-box draws."""
    m_draws = sum(int(v) for v in empirical_sample_counts.values())
    if m_draws < 2:
        raise ValueError("Require M >= 2 black-box draws for bias-corrected shadow L2 estimation")
    p_hat = {k: int(empirical_sample_counts.get(k, 0)) / m_draws for k in OPTION_LETTERS}
    raw_sq = math.fsum(
        (p_hat[k] - float(constellation_probs.get(k, 0.0))) ** 2 for k in OPTION_LETTERS
    )
    # Unbiased sample plug-in of (1 - sum p_*^2) / (M - 1)
    sample_diversity = (1.0 - math.fsum(p_hat[k] ** 2 for k in OPTION_LETTERS)) / (m_draws - 1)
    corrected_sq = max(0.0, raw_sq - sample_diversity)
    return {
        "m_draws": float(m_draws),
        "raw_empirical_l2_sq": round(raw_sq, 6),
        "estimated_sampling_bias": round(sample_diversity, 6),
        "bias_corrected_l2_sq": round(corrected_sq, 6),
        "constitutional_advisory_only": 1.0 if CONSTITUTIONAL_INVARIANTS["advisory_only"] else 0.0,
    }
