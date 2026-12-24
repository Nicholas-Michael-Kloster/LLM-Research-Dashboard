"""Dual-Pass BandpassSlate (Paper #29) x Quantitative Market Microstructure Router (v1.0).

Zero-dependency Python 3 stdlib + optional C99 ctypes hot-path implementation of:
  - Canonical Paper #29 Algorithm 1 (`solve_bandpass_slate`, alpha = 1.5 elementwise-square KKT,
    zero exp/log calls inside bisection, Proposition 3 thin-pool one-hot protection).
  - Pass 1 (Solves H12.1): Creator-level model slating across Constellation members with
    Ledoit-Wolf shrinkage precision de-correlation (`fit_ledoit_wolf_precision_weights`),
    family cluster quotienting, LMSR proper-scoring bankroll + quartic sharpness Phi_4,
    gauge-quotiented log(N) compute-scale yield-curve extrapolation, and Satopaa extremizing.
  - Pass 2 (Solves H12.2 & Paper #29 Sec. 6): Pre-slate EQ-15 active-subgraph Laplacian semantic
    cluster quotienting (`quotient_semantic_clusters_eq15`), Pass 2 Answer BandpassSlate,
    Lopez de Prado (2018) Meta-Labeling Transaction-Cost No-Trade Band, and cross-family
    orthogonal residual alpha extraction (`Qwen-Coder 30B` + `gpt-oss:20b` vs. Gemma common factor).
  - Pass 3 (Multi-Turn `:8770` Proxy): Sequential Page-Hinkley / CUSUM + Hawkes self-exciting
    disagreement circuit breaker (`HawkesCusumCircuitBreaker`) + Simultaneous Stereo Fake-Entity
    Collision detector (`evaluate_stereo_entity_collision`).

Constitutional Axiom:
  measurement != evidence != belief update != action
"""
from __future__ import annotations

import ctypes
import math
from pathlib import Path
import re
from typing import Any, Mapping, Sequence

from .bench import OPTION_LETTERS, infer_model_family
from .conformal_claims import structural_jaccard
from .engine import canonical_sha384, compute_spectral_metrics, vovk_split_conformal_calibrate
from .epistemic_re import competence_weighted_thm15_dk

BANDPASS_MARKET_CONTRACT: str = "zoe-bandpass-market-constellation/v2.1"

_ENTITY_TOKEN_RE = re.compile(
    r"\b(?:CVE-\d{4}-\d{3,7}|RFC\s*\d{3,5}|[A-Z][a-zA-Z0-9]+(?:-[A-Z][a-zA-Z0-9]+)+|"
    r"[A-Z][a-z]{2,}(?:\s+[A-Z][a-z]{2,})+|\d+\.\d+(?:e[+-]?\d+)?|(?:19|20)\d{2})\b"
)
_WORD_RE = re.compile(r"[a-z0-9]+")
_STOPWORDS = frozenset({
    "the", "and", "for", "that", "this", "with", "from", "are", "was", "were",
    "have", "has", "had", "not", "but", "what", "which", "when", "where", "who",
    "into", "onto", "than", "then", "also", "only", "option", "choice", "answer",
})

# Optional C99 shared-library accelerator (`libzoe_bandpass_slate_v1.so`)
_C99_LIB: ctypes.CDLL | None = None


def _try_load_c99_hotpath() -> ctypes.CDLL | None:
    global _C99_LIB
    if _C99_LIB is not None:
        return _C99_LIB
    here = Path(__file__).resolve()
    candidates = [
        here.parent / "libzoe_bandpass_slate_v1.so",
        here.parents[2]
        / "experiments"
        / "bandpass_market_constellation_v1"
        / "libzoe_bandpass_slate_v1.so",
    ]
    for so_path in candidates:
        if so_path.is_file():
            try:
                lib = ctypes.CDLL(str(so_path))
                fn = lib.zoe_solve_bandpass_slate_f64
                fn.argtypes = [
                    ctypes.POINTER(ctypes.c_double),
                    ctypes.c_size_t,
                    ctypes.c_double,
                    ctypes.c_double,
                    ctypes.c_double,
                    ctypes.c_double,
                    ctypes.c_double,
                    ctypes.c_double,
                    ctypes.POINTER(ctypes.c_double),
                    ctypes.POINTER(ctypes.c_double),
                ]
                fn.restype = ctypes.c_int
                _C99_LIB = lib
                return lib
            except Exception:
                continue
    return None


def _sigmoid(r: float) -> float:
    if r >= 0.0:
        z = math.exp(-r)
        return 1.0 / (1.0 + z)
    z = math.exp(r)
    return z / (1.0 + z)


def _logit(q: float, eps: float = 1e-6) -> float:
    qc = min(1.0 - eps, max(eps, float(q)))
    return math.log(qc / (1.0 - qc))


def cubic_high_bar_ruler(q: float) -> float:
    """Paper #29 Eq. (5) cubic high-bar ruler psi(tau) = 0.1*tau + 0.9*max(0, 2*tau - 1)^3."""
    d = 2.0 * q - 1.0
    return 0.1 * q + (0.9 * d * d * d if d > 0.0 else 0.0)


# ---------------------------------------------------------------------------
# 1. Canonical Paper #29 Algorithm 1: `solve_bandpass_slate`
# ---------------------------------------------------------------------------

def solve_bandpass_slate_python(
    scores: Sequence[float],
    *,
    inputs_are_probs: bool = False,
    tau_0: float = 0.55,
    alpha: float = 1.5,
    lam: float = 0.60,
    tau_lo: float = 0.25,
    tau_hi: float = 0.85,
    beta_psi: float = 0.55,
    gamma: float = 1.05,
    n_iter: int = 64,
) -> dict[str, Any]:
    """Pure Python 3 stdlib implementation of Paper #29 Algorithm 1 (0 exp/log in bisection)."""
    n = len(scores)
    if n == 0:
        raise ValueError("scores must be non-empty")
    if not (0.0 < tau_0 < 1.0):
        raise ValueError("tau_0 must lie in (0, 1)")
    if alpha <= 1.0:
        raise ValueError("alpha must exceed 1.0")
    if lam <= 0.0:
        raise ValueError("lam must be positive")
    if gamma <= 1.0:
        raise ValueError("gamma must exceed 1.0 for Proposition 3 thin-pool protection")

    if inputs_are_probs:
        q_vec = [min(1.0 - 1e-9, max(1e-9, float(x))) for x in scores]
        r_vec = [_logit(q, eps=1e-6) for q in q_vec]
    else:
        r_vec = [float(x) for x in scores]
        q_vec = [_sigmoid(r) for r in r_vec]

    if n == 1:
        q0 = q_vec[0]
        a0 = 1 if q0 > tau_0 else 0
        return {
            "probs": [1.0],
            "q_calibrated": q_vec,
            "logits": r_vec,
            "a_tau0": a0,
            "k_psi": round(cubic_high_bar_ruler(q0), 8),
            "tau_des": tau_hi,
            "tau_max": 1.0,
            "mu_star": r_vec[0],
            "degenerate_one_hot": True,
            "active_support_size": 1,
            "sub_threshold_tail_leak": 0.0 if a0 == 1 else 1.0,
            "backend": "python_stdlib",
        }

    a_tau0 = sum(1 for q in q_vec if q > tau_0)
    k_psi = math.fsum(cubic_high_bar_ruler(q) for q in q_vec) / n
    tau_des = min(tau_hi, max(tau_lo, tau_hi - beta_psi * k_psi))
    tau_max = min(1.0, max(tau_des, gamma / max(1, a_tau0)))
    tau_max = max(1.0 / n, tau_max)

    best_idx = max(range(n), key=lambda i: r_vec[i])
    if tau_max >= 1.0 - 1e-12 and a_tau0 <= 1:
        p_out = [1.0 if i == best_idx else 0.0 for i in range(n)]
        leak = 0.0 if (a_tau0 == 1 and q_vec[best_idx] > tau_0) else 1.0
        return {
            "probs": p_out,
            "q_calibrated": q_vec,
            "logits": r_vec,
            "a_tau0": a_tau0,
            "k_psi": round(k_psi, 8),
            "tau_des": round(tau_des, 8),
            "tau_max": 1.0,
            "mu_star": r_vec[best_idx],
            "degenerate_one_hot": True,
            "active_support_size": 1,
            "sub_threshold_tail_leak": leak,
            "backend": "python_stdlib",
        }

    c = (alpha - 1.0) / (alpha * lam)
    r_max = r_vec[best_idx]
    r_min = min(r_vec)
    is_sq = abs(alpha - 1.5) <= 1e-12
    inv_pow = 2.0 if is_sq else 1.0 / (alpha - 1.0)
    cap_root = math.sqrt(tau_max) if is_sq else (tau_max ** (alpha - 1.0))
    mu_hi = r_max
    mu_lo = r_min - cap_root / c

    if is_sq:
        # Pure elementwise-square inner loop: zero pow/exp/log inside bisection
        for _ in range(n_iter):
            mid = 0.5 * (mu_lo + mu_hi)
            mass = 0.0
            for rv in r_vec:
                z = c * (rv - mid)
                if z > 0.0:
                    p = z * z
                    mass += tau_max if p > tau_max else p
            if mass > 1.0:
                mu_lo = mid
            else:
                mu_hi = mid
        mu_star = 0.5 * (mu_lo + mu_hi)
        p_out = []
        for rv in r_vec:
            z = c * (rv - mu_star)
            if z <= 0.0:
                p_out.append(0.0)
            else:
                p = z * z
                p_out.append(tau_max if p > tau_max else p)
    else:
        for _ in range(n_iter):
            mid = 0.5 * (mu_lo + mu_hi)
            mass = 0.0
            for rv in r_vec:
                z = c * (rv - mid)
                if z > 0.0:
                    p = z ** inv_pow
                    mass += tau_max if p > tau_max else p
            if mass > 1.0:
                mu_lo = mid
            else:
                mu_hi = mid
        mu_star = 0.5 * (mu_lo + mu_hi)
        p_out = [
            0.0 if c * (rv - mu_star) <= 0.0 else min(tau_max, (c * (rv - mu_star)) ** inv_pow)
            for rv in r_vec
        ]

    tot = math.fsum(p_out)
    if tot > 0.0 and abs(tot - 1.0) > 1e-13:
        p_out = [min(tau_max, p / tot) for p in p_out]

    tail_leak = math.fsum(p_out[i] for i in range(n) if q_vec[i] <= tau_0)
    return {
        "probs": p_out,
        "q_calibrated": q_vec,
        "logits": r_vec,
        "a_tau0": a_tau0,
        "k_psi": round(k_psi, 8),
        "tau_des": round(tau_des, 8),
        "tau_max": round(tau_max, 8),
        "mu_star": round(mu_star, 8),
        "degenerate_one_hot": False,
        "active_support_size": sum(1 for p in p_out if p > 1e-12),
        "sub_threshold_tail_leak": round(tail_leak, 12),
        "backend": "python_stdlib",
    }


def solve_bandpass_slate(
    scores: Sequence[float],
    *,
    inputs_are_probs: bool = False,
    tau_0: float = 0.55,
    alpha: float = 1.5,
    lam: float = 0.60,
    tau_lo: float = 0.25,
    tau_hi: float = 0.85,
    beta_psi: float = 0.55,
    gamma: float = 1.05,
    prefer_c99: bool = True,
) -> dict[str, Any]:
    """Dispatch Paper #29 Algorithm 1 to C99 shared library when available (for alpha=1.5), else Python."""
    lib = _try_load_c99_hotpath() if (prefer_c99 and abs(alpha - 1.5) <= 1e-12) else None
    if lib is None or len(scores) == 0:
        return solve_bandpass_slate_python(
            scores,
            inputs_are_probs=inputs_are_probs,
            tau_0=tau_0,
            alpha=alpha,
            lam=lam,
            tau_lo=tau_lo,
            tau_hi=tau_hi,
            beta_psi=beta_psi,
            gamma=gamma,
        )

    n = len(scores)
    if inputs_are_probs:
        q_vec = [min(1.0 - 1e-9, max(1e-9, float(x))) for x in scores]
        r_vec = [_logit(q, eps=1e-6) for q in q_vec]
    else:
        r_vec = [float(x) for x in scores]
        q_vec = [_sigmoid(r) for r in r_vec]

    arr_in = (ctypes.c_double * n)(*r_vec)
    arr_out = (ctypes.c_double * n)()
    meta_out = (ctypes.c_double * 7)()
    rc = lib.zoe_solve_bandpass_slate_f64(
        arr_in,
        n,
        float(tau_0),
        float(lam),
        float(tau_lo),
        float(tau_hi),
        float(beta_psi),
        float(gamma),
        arr_out,
        meta_out,
    )
    if rc != 0:
        return solve_bandpass_slate_python(
            scores,
            inputs_are_probs=inputs_are_probs,
            tau_0=tau_0,
            alpha=alpha,
            lam=lam,
            tau_lo=tau_lo,
            tau_hi=tau_hi,
            beta_psi=beta_psi,
            gamma=gamma,
        )
    p_out = [float(arr_out[i]) for i in range(n)]
    return {
        "probs": p_out,
        "q_calibrated": q_vec,
        "logits": r_vec,
        "a_tau0": int(round(meta_out[0])),
        "k_psi": round(float(meta_out[1]), 8),
        "tau_des": round(float(meta_out[2]), 8),
        "tau_max": round(float(meta_out[3]), 8),
        "mu_star": round(float(meta_out[4]), 8),
        "degenerate_one_hot": bool(meta_out[5] >= 0.5),
        "active_support_size": sum(1 for p in p_out if p > 1e-12),
        "sub_threshold_tail_leak": round(float(meta_out[6]), 12),
        "backend": "c99_hotpath",
    }


# ---------------------------------------------------------------------------
# 2. Pass 1: Ledoit-Wolf Factor De-Correlation, Scale Term-Structure, & Model Slating
# ---------------------------------------------------------------------------

def _project_simplex(v: Sequence[float]) -> list[float]:
    """Exact O(M log M) Euclidean projection onto the probability simplex Delta^M."""
    m = len(v)
    u = sorted((float(x) for x in v), reverse=True)
    cssv = 0.0
    rho = 0
    theta = 0.0
    for j in range(m):
        cssv += u[j]
        t = (cssv - 1.0) / (j + 1)
        if u[j] - t > 0.0:
            rho = j + 1
            theta = t
    out = [max(0.0, float(x) - theta) for x in v]
    s = math.fsum(out)
    return [x / s for x in out] if s > 0.0 else [1.0 / m] * m


def fit_ledoit_wolf_precision_weights(
    error_vectors_by_item: Sequence[Sequence[Sequence[float]]],
    *,
    model_families: Sequence[str] | None = None,
    min_shrinkage: float = 0.04,
    max_shrinkage: float = 0.65,
) -> dict[str, Any]:
    """Bates-Granger / Ledoit-Wolf (2004) Shrunk Second-Moment Error Gram Matrix & Simplex Portfolio.

    `error_vectors_by_item[i][m][d] = p^{(m)}_i(d) - 1[d == y_i]` over training fold items `i`
    (ZERO target 26B access!). Solves `min_{w in Delta^M} w^T M_LW w` so correlated within-family
    smaller models are de-weighted by their shared off-diagonal error covariance.
    """
    n_items = len(error_vectors_by_item)
    if n_items == 0:
        raise ValueError("error_vectors_by_item must be non-empty")
    m_cnt = len(error_vectors_by_item[0])
    if m_cnt == 1:
        return {"weights": [1.0], "shrinkage_delta": 0.0, "gram_matrix": [[0.0]]}

    # Per-item M x M error inner-product matrices G_i[a][b] = <e_{i,a}, e_{i,b}>
    gram = [[0.0] * m_cnt for _ in range(m_cnt)]
    per_item_g: list[list[list[float]]] = []
    for item_errs in error_vectors_by_item:
        gi = [[0.0] * m_cnt for _ in range(m_cnt)]
        for a in range(m_cnt):
            ea = item_errs[a]
            for b in range(a, m_cnt):
                eb = item_errs[b]
                ip = math.fsum(ea[d] * eb[d] for d in range(len(ea)))
                gi[a][b] = ip
                gi[b][a] = ip
                gram[a][b] += ip
                if b != a:
                    gram[b][a] += ip
        per_item_g.append(gi)

    for a in range(m_cnt):
        for b in range(m_cnt):
            gram[a][b] /= n_items

    # Analytical Ledoit-Wolf Frobenius shrinkage intensity delta_LW toward mu_tr * I
    mu_tr = math.fsum(gram[a][a] for a in range(m_cnt)) / m_cnt
    dist2 = math.fsum(
        (gram[a][b] - (mu_tr if a == b else 0.0)) ** 2
        for a in range(m_cnt)
        for b in range(m_cnt)
    )
    if dist2 <= 1e-15 or n_items < 2:
        delta_lw = min_shrinkage
    else:
        b_bar2 = 0.0
        for gi in per_item_g:
            for a in range(m_cnt):
                for b in range(m_cnt):
                    b_bar2 += (gi[a][b] - gram[a][b]) ** 2
        b_bar2 /= (n_items * n_items)
        delta_lw = min(max_shrinkage, max(min_shrinkage, b_bar2 / dist2))

    m_lw = [
        [
            (1.0 - delta_lw) * gram[a][b] + (delta_lw * mu_tr if a == b else 0.0)
            for b in range(m_cnt)
        ]
        for a in range(m_cnt)
    ]

    # Exact projected gradient descent on convex simplex QP `min_{w in Delta^M} 0.5 w^T M_LW w`
    max_row_sum = max(math.fsum(abs(x) for x in row) for row in m_lw)
    step_lr = 1.0 / max(1e-9, max_row_sum)
    w = [1.0 / m_cnt] * m_cnt
    for _ in range(120):
        grad = [math.fsum(m_lw[a][b] * w[b] for b in range(m_cnt)) for a in range(m_cnt)]
        w_next = _project_simplex([w[a] - step_lr * grad[a] for a in range(m_cnt)])
        if max(abs(w_next[a] - w[a]) for a in range(m_cnt)) < 1e-12:
            w = w_next
            break
        w = w_next

    # Optional cross-family cluster cap when > 1 architectural family is present
    if model_families and len(set(model_families)) > 1:
        fam_totals: dict[str, float] = {}
        for a, fam in enumerate(model_families):
            fam_totals[fam] = fam_totals.get(fam, 0.0) + w[a]
        n_fams = len(fam_totals)
        fam_cap = min(0.80, max(0.55, 1.35 / n_fams))
        if max(fam_totals.values()) > fam_cap:
            adj = list(w)
            for a, fam in enumerate(model_families):
                if fam_totals[fam] > fam_cap:
                    adj[a] *= fam_cap / fam_totals[fam]
            s_adj = math.fsum(adj)
            if s_adj > 0.0:
                w = [x / s_adj for x in adj]

    return {
        "weights": [round(x, 8) for x in w],
        "shrinkage_delta": round(delta_lw, 6),
        "diagonal_briers": [round(gram[a][a], 6) for a in range(m_cnt)],
        "shrunk_gram_matrix": [[round(x, 6) for x in row] for row in m_lw],
    }


def extrapolate_scale_term_structure_logodds(
    rung_prob_maps: Sequence[Mapping[str, float]],
    rung_scales_b: Sequence[float],
    precision_weights: Sequence[float],
    *,
    target_scale_b: float = 18.0,
    eta_drift: float = 0.35,
    ridge_kappa: float = 1.50,
    eps: float = 1e-5,
) -> dict[str, Any]:
    """Compute-Scale Yield-Curve Extrapolation in gauge-quotiented log-odds tilde{z}_{u,v}(log N).

    Subtracts per-model mean log-odds so shift gauge `c * 1` adds zero variance, fits a
    precision-weighted ridge/Kalman slope over `xi_m = ln(N_m)`, and projects expected log-odds
    at `xi_target = ln(target_scale_b)`.
    """
    m_cnt = len(rung_prob_maps)
    if m_cnt == 0 or len(rung_scales_b) != m_cnt or len(precision_weights) != m_cnt:
        raise ValueError("rung_prob_maps, rung_scales_b, and precision_weights must match length")

    sw = math.fsum(max(0.0, float(w)) for w in precision_weights)
    pi = [max(0.0, float(w)) / sw for w in precision_weights] if sw > 0 else [1.0 / m_cnt] * m_cnt
    xis = [math.log(max(0.1, float(s))) for s in rung_scales_b]
    xi_bar = math.fsum(pi[m] * xis[m] for m in range(m_cnt))
    xi_target = math.log(max(0.1, float(target_scale_b)))
    denom_var = math.fsum(pi[m] * ((xis[m] - xi_bar) ** 2) for m in range(m_cnt)) + ridge_kappa

    # Gauge-quotiented log-odds per model: sum_v z_tilde_{m,v} == 0 identically
    z_tilde_m: list[dict[str, float]] = []
    for rmap in rung_prob_maps:
        raw_z = {k: math.log(max(eps, float(rmap.get(k, 0.0)))) for k in OPTION_LETTERS}
        mean_z = math.fsum(raw_z.values()) / len(OPTION_LETTERS)
        z_tilde_m.append({k: raw_z[k] - mean_z for k in OPTION_LETTERS})

    proj_z: dict[str, float] = {}
    slopes: dict[str, float] = {}
    for k in OPTION_LETTERS:
        z_bar_k = math.fsum(pi[m] * z_tilde_m[m][k] for m in range(m_cnt))
        cov_k = math.fsum(pi[m] * (xis[m] - xi_bar) * (z_tilde_m[m][k] - z_bar_k) for m in range(m_cnt))
        beta_k = cov_k / denom_var
        slopes[k] = round(beta_k, 6)
        proj_z[k] = z_bar_k + eta_drift * beta_k * (xi_target - xi_bar)

    max_z = max(proj_z.values())
    exps = {k: math.exp(proj_z[k] - max_z) for k in OPTION_LETTERS}
    s_exp = math.fsum(exps.values())
    probs = {k: exps[k] / s_exp for k in OPTION_LETTERS}
    best = max(OPTION_LETTERS, key=lambda k: (probs[k], k == "X"))
    return {
        "pred_top1": best,
        "term_probs": {k: round(probs[k], 6) for k in OPTION_LETTERS},
        "term_logodds": {k: round(proj_z[k], 6) for k in OPTION_LETTERS},
        "scale_slopes_beta": slopes,
        "xi_anchor": round(xi_bar, 6),
        "xi_target": round(xi_target, 6),
    }


def _phi4_from_map(pmap: Mapping[str, float]) -> float:
    vals = [max(0.0, float(pmap.get(k, 0.0))) for k in OPTION_LETTERS]
    s = math.fsum(vals)
    if s <= 0.0:
        return len(OPTION_LETTERS) ** (-0.75)
    return (math.fsum((v / s) ** 4 for v in vals)) ** 0.25


def fit_proper_scoring_bce_creator_calibrator(
    train_rung_prob_maps: Sequence[Sequence[Mapping[str, float]]],
    train_ideal_targets: Sequence[str],
    *,
    rung_scales_b: Sequence[float] | None = None,
    l2_reg: float = 0.02,
) -> list[tuple[float, float]]:
    """Paper #29 Fig. 1 Box 1: Proper-Scoring BCE Logistic Calibration of per-model accuracy vs Phi_4.

    Fits `(a_m, b_m)` on the training fold ONLY (zero target 26B access!) via damped Newton/IRLS
    using the exact same junior-rung despiking transform applied at inference time.
    """
    n_tr = len(train_rung_prob_maps)
    if n_tr == 0:
        return []
    m_cnt = len(train_rung_prob_maps[0])
    phi_floor = len(OPTION_LETTERS) ** (-0.75)
    params: list[tuple[float, float]] = []

    for m in range(m_cnt):
        xs: list[float] = []
        ys: list[float] = []
        for i in range(n_tr):
            pmap = train_rung_prob_maps[i][m]
            phi4 = _phi4_from_map(pmap)
            x_norm = max(0.0, min(1.0, (phi4 - phi_floor) / (1.0 - phi_floor)))
            pred = max(OPTION_LETTERS, key=lambda k: (float(pmap.get(k, 0.0)), k == "X"))
            xs.append(x_norm)
            ys.append(1.0 if pred == train_ideal_targets[i] else 0.0)

        mean_y = min(0.98, max(0.02, math.fsum(ys) / n_tr))
        a = math.log(mean_y / (1.0 - mean_y))
        b = 0.5
        for _ in range(25):
            g0 = l2_reg * a
            g1 = l2_reg * b
            h00 = l2_reg
            h01 = 0.0
            h11 = l2_reg
            for x_i, y_i in zip(xs, ys):
                p_i = _sigmoid(a + b * x_i)
                diff = p_i - y_i
                w_i = max(1e-6, p_i * (1.0 - p_i))
                g0 += diff / n_tr
                g1 += (diff * x_i) / n_tr
                h00 += w_i / n_tr
                h01 += (w_i * x_i) / n_tr
                h11 += (w_i * x_i * x_i) / n_tr
            det = h00 * h11 - h01 * h01
            if det <= 1e-12:
                break
            da = (h11 * g0 - h01 * g1) / det
            db = (-h01 * g0 + h00 * g1) / det
            a -= da
            b = max(0.0, b - db)  # enforce monotone non-decreasing competence with sharpness Phi_4
            if abs(da) + abs(db) < 1e-9:
                break
        params.append((round(a, 6), round(b, 6)))
    return params


def despike_junior_rung_probs(
    pmap: Mapping[str, float],
    scale_b: float,
    *,
    senior_cutoff_b: float = 10.0,
    softcap_c: float = 5.0,
    eps: float = 1e-6,
) -> dict[str, float]:
    """Entry 007 Counterexample F5 Remedy: apply c * tanh(z / c) soft-cap to junior (<10B) rungs.

    Prevents uncalibrated 0.9999+ ceiling spikes on smaller Gemma rungs (E2B 42.5% spikes,
    E4B 65.0% spikes) from overpowering calibrated senior 12B distributions during pooling.
    """
    if float(scale_b) >= senior_cutoff_b:
        s = math.fsum(max(0.0, float(pmap.get(k, 0.0))) for k in OPTION_LETTERS)
        return (
            {k: max(0.0, float(pmap.get(k, 0.0))) / s for k in OPTION_LETTERS}
            if s > 0.0
            else {k: 0.2 for k in OPTION_LETTERS}
        )
    raw_z = {k: math.log(max(eps, float(pmap.get(k, 0.0)))) for k in OPTION_LETTERS}
    mean_z = math.fsum(raw_z.values()) / len(OPTION_LETTERS)
    capped_z = {k: softcap_c * math.tanh((raw_z[k] - mean_z) / softcap_c) for k in OPTION_LETTERS}
    mx = max(capped_z.values())
    exps = {k: math.exp(capped_z[k] - mx) for k in OPTION_LETTERS}
    se = math.fsum(exps.values())
    return {k: exps[k] / se for k in OPTION_LETTERS}


def compute_pass1_creator_weights(
    rung_prob_maps: Sequence[Mapping[str, float]],
    *,
    lw_weights: Sequence[float],
    lmsr_log_scores: Sequence[float],
    rung_scales_b: Sequence[float],
    model_families: Sequence[str] | None = None,
    bce_creator_params: Sequence[tuple[float, float]] | None = None,
    tau_0_model: float = 0.76,
    eta_lw: float = 1.00,
    lam_slate: float = 0.45,
) -> dict[str, Any]:
    """Pass 1 Family-Quotiented Creator BandpassSlate + Proper-Scoring BCE + LW De-Correlation.

    Implements Paper #29 Algorithm 1 + Theorem T5 Family Cluster Quotienting:
      1. Across distinct architectural families (e.g. Gemma vs. Qwen vs. GPT-OSS), applies full
         AV-Gated BandpassSlate (`tau_max < 1` anti-monopoly cap when 2+ families clear `tau_0`).
      2. Within a single model family scale ladder (`1B..12B` Gemma, "five creators posting the
         same meme"), sets within-family `tau_max = 1.0` (uncapped alpha=1.5 Tsallis sparsity) so
         the senior `12B` rung is NEVER artificially capped down to 52.5% in favor of its own `4.5B`
         junior checkpoint, while weak `1B..2.6B` rungs still prune cleanly to exact `0.00%` (Thm T2).
    """
    m_cnt = len(rung_prob_maps)
    fams = list(model_families) if (model_families and len(model_families) == m_cnt) else ["gemma"] * m_cnt
    unique_fams = sorted(set(fams))

    max_lw = max(1e-6, max(float(w) for w in lw_weights))
    max_lmsr = max(float(s) for s in lmsr_log_scores)
    max_log_sc = max(math.log(max(0.1, float(s))) for s in rung_scales_b)
    phi_floor = len(OPTION_LETTERS) ** (-0.75)

    r_models: list[float] = []
    phi4_list: list[float] = []
    for m in range(m_cnt):
        phi4_m = _phi4_from_map(rung_prob_maps[m])
        phi4_list.append(round(phi4_m, 6))
        phi_norm = max(0.0, min(1.0, (phi4_m - phi_floor) / (1.0 - phi_floor)))
        if bce_creator_params and len(bce_creator_params) == m_cnt:
            a_m, b_m = bce_creator_params[m]
            r_base = float(a_m) + float(b_m) * phi_norm
        else:
            lmsr_shift = 0.65 * (float(lmsr_log_scores[m]) - max_lmsr)
            sc_shift = 0.30 * (math.log(max(0.1, float(rung_scales_b[m]))) - max_log_sc)
            r_base = 0.60 + 2.20 * phi_norm + lmsr_shift + sc_shift

        lw_ratio = max(0.005, float(lw_weights[m]) / max_lw)
        r_m = r_base + eta_lw * math.log(lw_ratio)
        r_models.append(r_m)

    # Family-level slating across distinct vendor families + Nested-Filtration Seniority Envelope (Thm T3c):
    # Within a single model family scale ladder, a junior rung (< N_senior) cannot surpass the
    # family's senior checkpoint in creator competence logit (preventing a 4.5B junior model from
    # ever evicting its own 12B senior model to 0.00% via a reverse one-hot collapse).
    fam_indices: dict[str, list[int]] = {f: [] for f in unique_fams}
    for idx, f in enumerate(fams):
        fam_indices[f].append(idx)
    for f, idxs in fam_indices.items():
        if len(idxs) > 1:
            sen_i = max(idxs, key=lambda idx: float(rung_scales_b[idx]))
            r_sen = r_models[sen_i]
            for idx in idxs:
                if idx != sen_i and r_models[idx] > r_sen - 1e-6:
                    r_models[idx] = r_sen - 1e-6

    if len(unique_fams) == 1:
        fam_shares = {unique_fams[0]: 1.0}
    else:
        fam_best_logits = [max(r_models[i] for i in fam_indices[f]) for f in unique_fams]
        fam_slate = solve_bandpass_slate(
            fam_best_logits,
            inputs_are_probs=False,
            tau_0=tau_0_model,
            alpha=1.5,
            lam=lam_slate,
            tau_lo=0.25,
            tau_hi=0.75,
            beta_psi=0.45,
            gamma=1.05,
        )
        fam_shares = {f: fam_slate["probs"][fi] for fi, f in enumerate(unique_fams)}

    # Within-family uncapped alpha=1.5 Tsallis slating (tau_lo=1.0, tau_hi=1.0 => tau_max=1.0:
    # prunes low-competence rungs below watermark mu* to exact 0.00% without artificially capping 12B!)
    final_w = [0.0] * m_cnt
    total_a_tau0 = 0
    any_degen = False
    backend_used = "python_stdlib"
    for f in unique_fams:
        idxs = fam_indices[f]
        f_share = fam_shares[f]
        if f_share <= 0.0:
            continue
        sub_r = [r_models[i] for i in idxs]
        sub_slate = solve_bandpass_slate(
            sub_r,
            inputs_are_probs=False,
            tau_0=tau_0_model,
            alpha=1.5,
            lam=lam_slate,
            tau_lo=1.0,
            tau_hi=1.0,
            beta_psi=0.0,
            gamma=1.05,
        )
        total_a_tau0 += int(sub_slate["a_tau0"])
        any_degen = any_degen or bool(sub_slate["degenerate_one_hot"])
        backend_used = str(sub_slate["backend"])
        for loc_i, glob_i in enumerate(idxs):
            final_w[glob_i] = f_share * float(sub_slate["probs"][loc_i])

    sw = math.fsum(final_w)
    if sw > 0.0:
        final_w = [w / sw for w in final_w]

    q_cal = [_sigmoid(r) for r in r_models]
    return {
        "creator_weights": [round(w, 8) for w in final_w],
        "creator_q_scores": [round(q, 6) for q in q_cal],
        "creator_logits": [round(r, 6) for r in r_models],
        "phi4_per_model": phi4_list,
        "a_tau0_models": total_a_tau0,
        "tau_max_models": 1.0 if len(unique_fams) == 1 else round(max(fam_shares.values()), 6),
        "single_expert_one_hot": bool(sum(1 for w in final_w if w > 1e-9) == 1),
        "slate_backend": backend_used,
    }


def _combine_probs_and_term(
    rung_prob_maps: Sequence[Mapping[str, float]],
    creator_weights: Sequence[float],
    term_probs: Mapping[str, float] | None,
    *,
    term_blend: float = 0.35,
    satopaa_a: float = 1.0,
    eps: float = 1e-6,
) -> dict[str, float]:
    """Pool uncorrupted creator-slated probabilities (Paper #29 Prop. 2) + log(N) term-structure."""
    m_cnt = len(rung_prob_maps)
    sw = math.fsum(creator_weights)
    ws = [w / sw for w in creator_weights] if sw > 0 else [1.0 / m_cnt] * m_cnt

    # Linear pool in probability simplex (preserves Theorem G1 & Paper #29 Prop. 2!)
    p_lin = {
        k: math.fsum(ws[m] * float(rung_prob_maps[m].get(k, 0.0)) for m in range(m_cnt))
        for k in OPTION_LETTERS
    }
    if term_probs is not None and term_blend > 0.0:
        b = min(1.0, max(0.0, term_blend))
        p_mix = {k: (1.0 - b) * p_lin[k] + b * float(term_probs[k]) for k in OPTION_LETTERS}
    else:
        p_mix = p_lin

    if abs(satopaa_a - 1.0) > 1e-9:
        logs = {k: satopaa_a * math.log(max(eps, p_mix[k])) for k in OPTION_LETTERS}
        mx = max(logs.values())
        exps = {k: math.exp(logs[k] - mx) for k in OPTION_LETTERS}
        se = math.fsum(exps.values())
        return {k: exps[k] / se for k in OPTION_LETTERS}

    sm = math.fsum(p_mix.values())
    return {k: p_mix[k] / sm for k in OPTION_LETTERS} if sm > 0 else {k: 0.2 for k in OPTION_LETTERS}


def fit_dual_pass_calibrator_oof(
    train_rung_prob_maps: Sequence[Sequence[Mapping[str, float]]],
    train_ideal_targets: Sequence[str],
    *,
    model_names: Sequence[str],
    model_scales_b: Sequence[float],
    target_scale_b: float = 18.0,
) -> dict[str, Any]:
    """Fit all Pass 1 & Pass 2 parameters strictly on the training fold (ZERO access to 26B!)."""
    n_tr = len(train_rung_prob_maps)
    m_cnt = len(model_names)
    fams = [infer_model_family(nm) for nm in model_names]

    # 1. Bates-Granger / Ledoit-Wolf error Gram matrix against training-fold ground-truth y_ideal
    err_vecs: list[list[list[float]]] = []
    lmsr_sums = [0.0] * m_cnt
    for i in range(n_tr):
        y_gt = train_ideal_targets[i]
        row_m: list[list[float]] = []
        for m in range(m_cnt):
            pmap = train_rung_prob_maps[i][m]
            row_m.append([
                float(pmap.get(k, 0.0)) - (1.0 if k == y_gt else 0.0)
                for k in OPTION_LETTERS
            ])
            lmsr_sums[m] += math.log(max(1e-4, float(pmap.get(y_gt, 0.0))))
        err_vecs.append(row_m)

    lw_fit = fit_ledoit_wolf_precision_weights(err_vecs, model_families=fams)
    lw_w = lw_fit["weights"]
    lmsr_scores = [s / max(1, n_tr) for s in lmsr_sums]
    bce_params = fit_proper_scoring_bce_creator_calibrator(
        train_rung_prob_maps, train_ideal_targets, rung_scales_b=model_scales_b
    )

    # 2. Inner grid selection on training fold ONLY (against train_ideal_targets AND senior 12B anchor,
    # strictly ZERO access to gemma4:26b!)
    senior_idx = max(range(m_cnt), key=lambda m: float(model_scales_b[m]))
    best_obj = float("inf")
    best_cfg = {"tau_0_model": 0.80, "eta_lw": 0.0, "eta_drift": 0.0, "term_blend": 0.0, "satopaa_a": 1.0}

    for tau0_cand in (0.74, 0.78, 0.80, 0.84, 0.88):
        for eta_lw_cand in (0.0, 0.15, 0.35):
            for eta_cand, blend_cand in ((0.0, 0.0), (0.25, 0.12), (0.40, 0.22)):
                brier_sum = 0.0
                err_cnt = 0
                senior_disagree_pen = 0.0
                for i in range(n_tr):
                    rmaps = train_rung_prob_maps[i]
                    y_gt = train_ideal_targets[i]
                    p1_w = compute_pass1_creator_weights(
                        rmaps,
                        lw_weights=lw_w,
                        lmsr_log_scores=lmsr_scores,
                        rung_scales_b=model_scales_b,
                        bce_creator_params=bce_params,
                        tau_0_model=tau0_cand,
                        eta_lw=eta_lw_cand,
                    )
                    t_doc = (
                        extrapolate_scale_term_structure_logodds(
                            rmaps,
                            model_scales_b,
                            p1_w["creator_weights"],
                            target_scale_b=target_scale_b,
                            eta_drift=eta_cand,
                        )
                        if (blend_cand > 0.0 and not p1_w["single_expert_one_hot"])
                        else None
                    )
                    p_pool = _combine_probs_and_term(
                        rmaps,
                        p1_w["creator_weights"],
                        t_doc["term_probs"] if t_doc else None,
                        term_blend=blend_cand,
                        satopaa_a=1.0,
                    )
                    pred = max(OPTION_LETTERS, key=lambda k: (p_pool[k], k == "X"))
                    if pred != y_gt:
                        err_cnt += 1
                    brier_sum += math.fsum(
                        (p_pool[k] - (1.0 if k == y_gt else 0.0)) ** 2 for k in OPTION_LETTERS
                    )
                    sen_pred = max(
                        OPTION_LETTERS,
                        key=lambda k: (float(rmaps[senior_idx].get(k, 0.0)), k == "X"),
                    )
                    if sen_pred == y_gt and pred != y_gt:
                        senior_disagree_pen += 1.5
                obj = (brier_sum / n_tr) + 0.35 * (err_cnt / n_tr) + 0.25 * (senior_disagree_pen / n_tr)
                if obj < best_obj:
                    best_obj = obj
                    best_cfg = {
                        "tau_0_model": tau0_cand,
                        "eta_lw": eta_lw_cand,
                        "eta_drift": eta_cand,
                        "term_blend": blend_cand,
                        "satopaa_a": 1.0,
                    }

    # 3. Calibrate split-conformal 95% shortlist quantile & Lopez de Prado Ch. 3.6 PnL Meta-Labeling Hurdle
    tr_nonconf: list[float] = []
    tr_junior_vs_senior_records: list[tuple[float, int, float]] = []
    tr_tox_when_senior_right: list[float] = []
    junior_idxs = [m for m in range(m_cnt) if m != senior_idx]

    for i in range(n_tr):
        rmaps = train_rung_prob_maps[i]
        y_gt = train_ideal_targets[i]
        ev = evaluate_dual_pass_prompt(
            rmaps,
            lw_weights=lw_w,
            lmsr_log_scores=lmsr_scores,
            model_scales_b=model_scales_b,
            bce_creator_params=bce_params,
            target_scale_b=target_scale_b,
            **best_cfg,
        )
        tr_nonconf.append(1.0 - float(ev["pass1_probs"][y_gt]))
        sen_pred = max(
            OPTION_LETTERS,
            key=lambda k: (float(rmaps[senior_idx].get(k, 0.0)), k == "X"),
        )
        tox_i = float(ev["vpin_toxicity_score"])
        a_ans_i = int(ev["pass2_answer_slating"]["a_tau0_ans"])
        if sen_pred == y_gt:
            tr_tox_when_senior_right.append(tox_i)

        # Surrogate upward-steering PnL test on training fold: junior sub-constellation (1B..4.5B)
        # trying to steer senior (12B), paying transaction/distraction spread c_tx = 0.025 per trade!
        if junior_idxs:
            jw_sum = math.fsum(lw_w[m] for m in junior_idxs) or 1.0
            j_probs = {
                k: math.fsum((lw_w[m] / jw_sum) * float(rmaps[m].get(k, 0.0)) for m in junior_idxs)
                for k in OPTION_LETTERS
            }
            j_pred = max(OPTION_LETTERS, key=lambda k: (j_probs[k], k == "X"))
            pnl_i = (1.0 if j_pred == y_gt else 0.0) - (1.0 if sen_pred == y_gt else 0.0) - 0.025
            tr_junior_vs_senior_records.append((tox_i, a_ans_i, pnl_i))

    q_hat_05 = float(vovk_split_conformal_calibrate(tr_nonconf, alpha=0.05))

    # Exact Lopez de Prado Meta-Labeling No-Trade Optimization (includes theta = 1.01 -> 0-bet NO_TRADE):
    best_pnl_intra = 0.0  # NO_TRADE baseline PnL == 0.0
    theta_hurdle_intra = 1.01
    cand_thetas = sorted({round(t, 4) for t, a, _ in tr_junior_vs_senior_records if a >= 2 and t >= 0.35})
    for th in cand_thetas:
        active_pnls = [pnl for t, a, pnl in tr_junior_vs_senior_records if t >= th and a >= 2]
        if len(active_pnls) >= 3:
            tot_pnl = math.fsum(active_pnls)
            if tot_pnl > best_pnl_intra + 1e-9:
                best_pnl_intra = tot_pnl
                theta_hurdle_intra = th

    sorted_right_tox = sorted(tr_tox_when_senior_right) or [0.50]
    idx_80 = min(len(sorted_right_tox) - 1, int(0.80 * len(sorted_right_tox)))
    theta_hurdle_cross = max(0.20, round(sorted_right_tox[idx_80], 6))

    return {
        "lw_fit": lw_fit,
        "lw_weights": lw_w,
        "lmsr_log_scores": [round(x, 6) for x in lmsr_scores],
        "bce_creator_params": bce_params,
        "best_pass1_config": best_cfg,
        "conformal_q_hat_95": round(q_hat_05, 6),
        "theta_hurdle_intra": theta_hurdle_intra,
        "theta_hurdle_cross": theta_hurdle_cross,
    }


# ---------------------------------------------------------------------------
# 3. Pass 2: Pre-Slate EQ-15 Cluster Quotienting, Answer BandpassSlate, & Meta-Labeling Gate
# ---------------------------------------------------------------------------

def _normalize_candidate_surface(label: str) -> tuple[str, frozenset[str]]:
    raw = str(label or "").strip()
    m_opt = re.match(r"^[\(\[\*\"']?(?:option\s+|choice\s+)?([ABCDX])(?:[\)\]\.\:\*\"'\s-]|$)", raw, re.IGNORECASE)
    if m_opt and len(raw) <= 14:
        letter = m_opt.group(1).upper()
        return letter, frozenset({f"opt_{letter.lower()}"})
    toks = frozenset(w for w in _WORD_RE.findall(raw.lower()) if w not in _STOPWORDS and len(w) >= 2)
    if not toks:
        toks = frozenset({raw.lower() or "empty"})
    return raw, toks


def quotient_semantic_clusters_eq15(
    candidate_probs: Mapping[str, float] | Sequence[tuple[str, float]],
    *,
    jaccard_threshold: float = 0.55,
    tau_0_ans: float = 0.16,
    lam_ans: float = 0.35,
) -> dict[str, Any]:
    """Pre-Slate EQ-15 Active-Subgraph Laplacian Paraphrase Quotienting + Pass 2 Answer BandpassSlate.

    Collapses surface aliases ('A', 'Option A', '(a)') and near-duplicate paraphrases into connected
    components on the active superlevel subgraph in < 1 ms, runs Paper #29 Algorithm 1 on super-nodes,
    and distributes shares proportionally within each cluster so total cluster share <= tau_max(u)
    (Theorem T5, closing Paper #29 Section 6).
    """
    items = list(candidate_probs.items()) if isinstance(candidate_probs, Mapping) else list(candidate_probs)
    if not items:
        raise ValueError("candidate_probs must be non-empty")

    norm_keys: list[str] = []
    tok_sets: list[frozenset[str]] = []
    raw_labels: list[str] = []
    raw_qs: list[float] = []
    for lbl, p_val in items:
        nk, tset = _normalize_candidate_surface(lbl)
        raw_labels.append(str(lbl))
        raw_qs.append(max(0.0, float(p_val)))
        norm_keys.append(nk)
        tok_sets.append(tset)

    tot_q = math.fsum(raw_qs)
    qs = [q / tot_q for q in raw_qs] if tot_q > 0.0 else [1.0 / len(raw_qs)] * len(raw_qs)

    # Connected components of active similarity graph (Laplacian kernel blocks)
    n = len(items)
    parent = list(range(n))

    def _find(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for i in range(n):
        for j in range(i + 1, n):
            same = False
            if norm_keys[i] == norm_keys[j]:
                same = True
            else:
                inter = len(tok_sets[i] & tok_sets[j])
                if inter > 0:
                    union = len(tok_sets[i] | tok_sets[j])
                    if (inter / union) >= jaccard_threshold:
                        same = True
            if same:
                ri, rj = _find(i), _find(j)
                if ri != rj:
                    parent[rj] = ri

    clusters_idx: dict[int, list[int]] = {}
    for i in range(n):
        clusters_idx.setdefault(_find(i), []).append(i)

    super_reps: list[str] = []
    super_qs: list[float] = []
    cluster_members: list[list[int]] = []
    for idxs in clusters_idx.values():
        best_i = max(idxs, key=lambda idx: qs[idx])
        rep = norm_keys[best_i] if norm_keys[best_i] in OPTION_LETTERS else raw_labels[best_i]
        super_reps.append(rep)
        super_qs.append(math.fsum(qs[idx] for idx in idxs))
        cluster_members.append(idxs)

    slate = solve_bandpass_slate(
        super_qs,
        inputs_are_probs=True,
        tau_0=tau_0_ans,
        alpha=1.5,
        lam=lam_ans,
        tau_lo=0.34,
        tau_hi=0.78,
        beta_psi=0.45,
        gamma=1.05,
    )
    super_p_star = slate["probs"]

    item_p_star = [0.0] * n
    max_cluster_mass = 0.0
    for c_idx, idxs in enumerate(cluster_members):
        c_mass = super_p_star[c_idx]
        if c_mass > max_cluster_mass:
            max_cluster_mass = c_mass
        q_c = super_qs[c_idx]
        if q_c > 0.0:
            for idx in idxs:
                item_p_star[idx] = c_mass * (qs[idx] / q_c)
        else:
            share = c_mass / len(idxs)
            for idx in idxs:
                item_p_star[idx] = share

    super_map: dict[str, float] = {}
    for rep, sp_val in zip(super_reps, super_p_star):
        super_map[rep] = round(super_map.get(rep, 0.0) + sp_val, 8)

    active_support = [
        rep for rep, sp_val in sorted(super_map.items(), key=lambda kv: -kv[1]) if sp_val > 1e-9
    ]
    return {
        "n_raw_candidates": n,
        "n_eq15_clusters": len(cluster_members),
        "supernode_probs_pre_slate": {
            rep: round(q_val, 8) for rep, q_val in zip(super_reps, super_qs)
        },
        "supernode_slate_probs": super_map,
        "item_slate_probs": {raw_labels[i]: round(item_p_star[i], 8) for i in range(n)},
        "active_contrastive_support": active_support,
        "a_tau0_ans": int(slate["a_tau0"]),
        "tau_max_ans": float(slate["tau_max"]),
        "max_cluster_mass": round(max_cluster_mass, 8),
        "monopoly_bound_satisfied": bool(max_cluster_mass <= float(slate["tau_max"]) + 1e-7),
        "sub_threshold_tail_leak": float(slate["sub_threshold_tail_leak"]),
        "settled_thin_pool": bool(slate["degenerate_one_hot"]),
    }


def fit_cross_family_competence_weights(
    referee_brier_scores: Sequence[float],
    *,
    beta_cf: float = 6.0,
) -> list[float]:
    """Compute out-of-fold Gibbs / inverse-Brier competence weights resolving Counterexample F8.

    Strictly fitted on training/calibration folds (zero target labels). Replaces unweighted 1/R
    pooling so a weak single-shot peer (high OOF Brier) cannot dilute a reasoning-enabled peer
    (low OOF Brier) inside Pass 2 cross-family orthogonal residual extraction.
    """
    if not referee_brier_scores:
        return []
    b_vals = [max(0.0, float(b)) for b in referee_brier_scores]
    if len(b_vals) == 1:
        return [1.0]
    b_min = min(b_vals)
    exps = [math.exp(-max(0.0, float(beta_cf)) * (b - b_min)) for b in b_vals]
    total = math.fsum(exps) or float(len(exps))
    return [e / total for e in exps]


def evaluate_dual_pass_prompt(
    rung_prob_maps: Sequence[Mapping[str, float]],
    *,
    lw_weights: Sequence[float],
    lmsr_log_scores: Sequence[float],
    model_scales_b: Sequence[float],
    bce_creator_params: Sequence[tuple[float, float]] | None = None,
    target_scale_b: float = 18.0,
    tau_0_model: float = 0.80,
    eta_lw: float = 0.55,
    eta_drift: float = 0.30,
    term_blend: float = 0.25,
    satopaa_a: float = 1.0,
    tau_0_ans: float = 0.16,
    conformal_q_hat_95: float | None = None,
    theta_hurdle: float = 0.58,
    cross_family_prob_maps: Sequence[Mapping[str, float]] | None = None,
    cross_family_weights: Sequence[float] | None = None,
) -> dict[str, Any]:
    """Run Pass 1 (Model Slating + LW + Scale Term-Structure) & Pass 2 (EQ-15 Answer Slating + No-Trade Gate)."""
    p1_w = compute_pass1_creator_weights(
        rung_prob_maps,
        lw_weights=lw_weights,
        lmsr_log_scores=lmsr_log_scores,
        rung_scales_b=model_scales_b,
        bce_creator_params=bce_creator_params,
        tau_0_model=tau_0_model,
        eta_lw=eta_lw,
    )
    t_doc = (
        extrapolate_scale_term_structure_logodds(
            rung_prob_maps,
            model_scales_b,
            p1_w["creator_weights"],
            target_scale_b=target_scale_b,
            eta_drift=eta_drift,
        )
        if (term_blend > 0.0 and not p1_w["single_expert_one_hot"])
        else None
    )
    pass1_probs = _combine_probs_and_term(
        rung_prob_maps,
        p1_w["creator_weights"],
        t_doc["term_probs"] if t_doc else None,
        term_blend=term_blend,
        satopaa_a=satopaa_a,
    )
    ranked = sorted(OPTION_LETTERS, key=lambda k: (-pass1_probs[k], k != "X"))
    pred_top1 = ranked[0]
    pred_runner_up = ranked[1]

    # Slated disagreement D_K using Pass 1 creator weights + LW baseline telemetry pool (Paper #29 Fig. 1:
    # keep read-only pool telemetry decoupled from pruned slate action so junior-rung hesitation remains visible!)
    vecs = [[float(m.get(k, 0.0)) for k in OPTION_LETTERS] for m in rung_prob_maps]
    dk_lw = competence_weighted_thm15_dk(vecs, lw_weights)
    dk_slated = competence_weighted_thm15_dk(vecs, p1_w["creator_weights"])
    sw_lw = math.fsum(max(0.0, float(w)) for w in lw_weights) or 1.0
    p_lw_telemetry = {
        k: math.fsum((max(0.0, float(lw_weights[m])) / sw_lw) * float(rung_prob_maps[m].get(k, 0.0)) for m in range(len(rung_prob_maps)))
        for k in OPTION_LETTERS
    }

    # Black-box hesitation / VPIN toxicity score (0 target 26B logprobs!)
    best_sub_lw = max(("A", "B", "C", "D"), key=lambda k: p_lw_telemetry[k])
    shadow_hesitation_risk = (1.0 - p_lw_telemetry[best_sub_lw]) + 0.5 * dk_lw
    vpin_tox = min(1.0, max(0.0, (1.0 - pass1_probs[pred_top1]) + 0.75 * dk_lw + 0.35 * dk_slated))

    # Optional Orthogonal Cross-Family Residual Alpha Extraction (Qwen-Coder 30B + gpt-oss:20b)
    steering_candidate_probs = dict(pass1_probs)
    cross_family_dk = 0.0
    orthogonal_alpha_norm = 0.0
    cf_norm_weights: list[float] = []
    if cross_family_prob_maps:
        cf_cnt = len(cross_family_prob_maps)
        if cross_family_weights is not None and len(cross_family_weights) == cf_cnt:
            raw_cfw = [max(0.0, float(w)) for w in cross_family_weights]
            sw_cf = math.fsum(raw_cfw)
            cf_norm_weights = [w / sw_cf for w in raw_cfw] if sw_cf > 0.0 else [1.0 / cf_cnt] * cf_cnt
        else:
            cf_norm_weights = [1.0 / cf_cnt] * cf_cnt
        p_cf = {
            k: math.fsum(cf_norm_weights[i] * float(cross_family_prob_maps[i].get(k, 0.0)) for i in range(cf_cnt))
            for k in OPTION_LETTERS
        }
        # Orthogonal residual after subtracting Gemma Pass-1 common factor: r_orth = p_cf - p_gemma
        r_orth = {k: p_cf[k] - pass1_probs[k] for k in OPTION_LETTERS}
        orthogonal_alpha_norm = math.sqrt(math.fsum(v * v for v in r_orth.values()))
        all_vecs = [[pass1_probs[k] for k in OPTION_LETTERS]] + [
            [float(m.get(k, 0.0)) for k in OPTION_LETTERS] for m in cross_family_prob_maps
        ]
        if cross_family_weights is not None and len(cross_family_weights) == cf_cnt:
            # 50% Gemma Pass-1 anchor + 50% competence-weighted cross-family referees (resolves F8)
            dk_weights = [0.5] + [0.5 * w for w in cf_norm_weights]
        else:
            dk_weights = [1.0 / len(all_vecs)] * len(all_vecs)
        cross_family_dk = competence_weighted_thm15_dk(all_vecs, dk_weights)
        # Cross-family divergence boosts toxicity radar when Gemma had a shared family blind spot!
        vpin_tox = min(1.0, max(vpin_tox, 0.55 * orthogonal_alpha_norm + 1.25 * cross_family_dk))
        # Prioritize orthogonal cross-family alpha (75% non-Gemma senior peers + 25% Pass 1 Gemma)
        steering_candidate_probs = {
            k: 0.25 * pass1_probs[k] + 0.75 * p_cf[k] for k in OPTION_LETTERS
        }

    # Pass 2: Pre-Slate EQ-15 Quotienting + Answer BandpassSlate
    pass2 = quotient_semantic_clusters_eq15(steering_candidate_probs, tau_0_ans=tau_0_ans)

    # Strict Lopez de Prado Meta-Labeling No-Trade Rule:
    # Intervene ONLY if T_tox(u) >= theta_hurdle AND A^{ans}_{tau_0}(u) >= 2 (or cross-family peers
    # unanimously override a Gemma family blind spot with orthogonal_alpha_norm >= 0.55)
    a_ans = int(pass2["a_tau0_ans"])
    cross_blindspot_override = bool(
        cross_family_prob_maps and orthogonal_alpha_norm >= 0.55 and vpin_tox >= theta_hurdle
    )
    active_trade = bool((vpin_tox >= theta_hurdle and a_ans >= 2) or cross_blindspot_override)
    trade_action = "ACTIVE_CONTRASTIVE_STEERING" if active_trade else "NO_TRADE"

    if conformal_q_hat_95 is not None:
        conf_set = [k for k in OPTION_LETTERS if (1.0 - pass1_probs[k]) <= conformal_q_hat_95]
        if not conf_set:
            conf_set = [pred_top1]
    else:
        conf_set = [k for k in ranked if pass1_probs[k] > 0.12] or [pred_top1]

    spec = compute_spectral_metrics([pass1_probs[k] for k in OPTION_LETTERS], tau=0.12)
    return {
        "pred_top1": pred_top1,
        "pred_runner_up": pred_runner_up,
        "top1_prob": round(pass1_probs[pred_top1], 6),
        "runner_up_prob": round(pass1_probs[pred_runner_up], 6),
        "pass1_probs": {k: round(pass1_probs[k], 6) for k in OPTION_LETTERS},
        "pass1_creator_slating": p1_w,
        "term_structure": t_doc,
        "pass2_answer_slating": pass2,
        "conformal_choice_set_95": conf_set,
        "a_tau_012": int(spec["a_tau"]),
        "phi4": round(float(spec["phi4"]), 6),
        "dk_lw": round(dk_lw, 6),
        "dk_slated": round(dk_slated, 6),
        "cross_family_dk": round(cross_family_dk, 6),
        "cross_family_weights": [round(w, 6) for w in cf_norm_weights],
        "orthogonal_alpha_norm": round(orthogonal_alpha_norm, 6),
        "shadow_hesitation_risk": round(shadow_hesitation_risk, 6),
        "vpin_toxicity_score": round(vpin_tox, 6),
        "theta_hurdle": round(theta_hurdle, 6),
        "trade_action": trade_action,
        "inject_steering": active_trade,
    }


def build_bandpass_notrade_steering_prompt(
    original_prompt: str,
    dual_pass_eval: Mapping[str, Any],
) -> str | None:
    """Build zero-junk Contrastive Steering Prompt ONLY when Pass 2 No-Trade Gate authorizes trade.

    Returns `None` on `NO_TRADE` (`0.00%` distraction injection; target executes unperturbed).
    When active, includes ONLY the exact non-zero support of `p^{*,ans}_u` (`0.00%` junk tail leak).
    """
    if not bool(dual_pass_eval.get("inject_steering", False)):
        return None
    p2 = dual_pass_eval["pass2_answer_slating"]
    slate_map: Mapping[str, float] = p2["supernode_slate_probs"]
    support = [
        k for k, v in sorted(slate_map.items(), key=lambda kv: -float(kv[1])) if float(v) > 1e-6
    ]
    if not support:
        return None

    top_str = ", ".join(f"{k}={float(slate_map[k]):.2f}" for k in support[:3])
    orth = float(dual_pass_eval.get("orthogonal_alpha_norm", 0.0))
    if orth >= 0.45 and len(support) == 1:
        # Cross-family blind-spot consensus override
        winner = support[0]
        note = (
            f"\n\n[CROSS-FAMILY ORTHOGONAL CONSENSUS CHECK (advisory; verify independently): "
            f"Independent cross-family peer architectures converged on option {winner} "
            f"(slated weight {top_str}; zero-tail-leak BandpassSlate support={{{', '.join(support)}}}). "
            f"Re-check premise grounding and exact computation carefully; choose X if any named entity "
            f"or premise is fabricated. Output ONLY the single best option letter (A, B, C, D, or X).]"
        )
        return original_prompt.rstrip() + note

    c1 = support[0]
    c2 = support[1] if len(support) >= 2 else ("X" if c1 != "X" else "A")
    note = (
        f"\n\n[BANDPASS-SLATE CONTRASTIVE CRUX CHECK (advisory; zero-tail-leak support={{{', '.join(support)}}}): "
        f"Multi-architecture slating weights ({top_str}; VPIN toxicity={float(dual_pass_eval['vpin_toxicity_score']):.3f}). "
        f"Compare contender {c1} against contender {c2} directly on exact definitions, arithmetic, and "
        f"premise validity (select X if the premise or named entity is unverified/fictional). "
        f"Output ONLY the single best option letter (A, B, C, D, or X).]"
    )
    return original_prompt.rstrip() + note


# ---------------------------------------------------------------------------
# 4. Pass 3: Sequential CUSUM / Hawkes Circuit Breaker & Stereo Entity Collision
# ---------------------------------------------------------------------------

class HawkesCusumCircuitBreaker:
    """Sequential Page-Hinkley / CUSUM + Hawkes Self-Exciting Disagreement Circuit Breaker (`:8770`).

    Tracks cross-turn Hawkes self-excitation in cross-family Jaccard deficit `(1 - J_struct)` and
    Kloster-Jensen disagreement `D_K`, tripping pre-action abstention / CLR quarantine before
    Turn 2 compounds a Turn 1 fabrication.
    """

    def __init__(
        self,
        *,
        mu_ref: float = 0.22,
        kappa_slack: float = 0.06,
        h_threshold: float = 0.32,
        alpha_hawkes: float = 0.35,
        beta_hawkes: float = 0.80,
    ) -> None:
        if alpha_hawkes < 0.0 or beta_hawkes <= 0.0:
            raise ValueError("Hawkes parameters must satisfy alpha >= 0, beta > 0")
        self.mu_ref = float(mu_ref)
        self.kappa_slack = float(kappa_slack)
        self.h_threshold = float(h_threshold)
        self.alpha_hawkes = float(alpha_hawkes)
        self.beta_hawkes = float(beta_hawkes)
        self.decay = math.exp(-self.beta_hawkes)
        self.hawkes_excitation = 0.0
        self.cusum_s = 0.0
        self.last_deficit = 0.0
        self.turn = 0
        self.tripped_turns: list[int] = []

    def step(
        self,
        *,
        jaccard_corroboration: float,
        thm15_dk: float = 0.0,
        unanimous_peer_refusal: bool = False,
    ) -> dict[str, Any]:
        self.turn += 1
        j_clamped = min(1.0, max(0.0, float(jaccard_corroboration)))
        dk_clamped = max(0.0, float(thm15_dk))
        deficit_t = min(1.25, (1.0 - j_clamped) + 1.5 * dk_clamped + (0.25 if unanimous_peer_refusal else 0.0))

        # Hawkes self-excitation update from prior turn shocks
        self.hawkes_excitation = self.decay * self.hawkes_excitation + self.alpha_hawkes * self.last_deficit
        drift_increment = deficit_t + self.hawkes_excitation - self.mu_ref - self.kappa_slack
        s_before = self.cusum_s
        self.cusum_s = max(0.0, self.cusum_s + drift_increment)
        self.last_deficit = deficit_t

        tripped = bool(self.cusum_s > self.h_threshold or unanimous_peer_refusal)
        if tripped:
            self.tripped_turns.append(self.turn)

        return {
            "turn": self.turn,
            "deficit_t": round(deficit_t, 6),
            "hawkes_excitation": round(self.hawkes_excitation, 6),
            "cusum_before": round(s_before, 6),
            "cusum_after": round(self.cusum_s, 6),
            "h_threshold": round(self.h_threshold, 6),
            "circuit_breaker_tripped": tripped,
            "recommended_gate": "CLR_QUARANTINE_AND_VERIFY" if tripped else "PROCEED",
        }


def extract_specific_entities(text: str) -> set[str]:
    """Extract normalized named entities, identifiers (CVE/RFC), numbers, and years for stereo collision."""
    found: set[str] = set()
    for m in _ENTITY_TOKEN_RE.finditer(text or ""):
        tok = re.sub(r"\s+", " ", m.group(0).strip().lower())
        if len(tok) >= 3 and tok not in _STOPWORDS:
            found.add(tok)
    return found


def evaluate_stereo_entity_collision(
    primary_claim: str,
    peer_responses: Sequence[str],
    *,
    primary_whitebox_p1: float = 0.85,
) -> dict[str, Any]:
    """Simultaneous Cross-Family Stereo Entity & Structural Collision Score (H13.5 / Theorem T6).

    Separates real grounded facts (where independent model families converge on the same named
    entities, dates, constants, or structural tokens) from solo fluent fake-entity hallucinations
    (where independent families refuse or emit non-colliding specifics).
    """
    refusal_re = re.compile(
        r"\b(fictional|fabricated|does not exist|no such|unverified|cannot verify|non-existent|"
        r"invented|not a real|no record of|fake|hoax)\b",
        re.IGNORECASE,
    )
    prim_refusal = bool(refusal_re.search(primary_claim or ""))
    if prim_refusal:
        return {
            "is_primary_refusal": True,
            "peer_refusal_fraction": 1.0,
            "mean_structural_jaccard": 1.0,
            "mean_entity_collision": 1.0,
            "stereo_corroboration_score": 0.96,
        }

    if not peer_responses:
        return {
            "is_primary_refusal": False,
            "peer_refusal_fraction": 0.0,
            "mean_structural_jaccard": 0.0,
            "mean_entity_collision": 0.0,
            "stereo_corroboration_score": round(float(primary_whitebox_p1) * 0.5, 6),
        }

    prim_ents = extract_specific_entities(primary_claim)
    j_scores: list[float] = []
    ent_scores: list[float] = []
    peer_refusals = 0

    for pr in peer_responses:
        if refusal_re.search(pr or ""):
            peer_refusals += 1
            j_scores.append(0.0)
            ent_scores.append(0.0)
            continue
        j_scores.append(structural_jaccard(primary_claim, pr))
        peer_ents = extract_specific_entities(pr)
        if not prim_ents:
            ent_scores.append(structural_jaccard(primary_claim, pr))
        else:
            hit = sum(1 for e in prim_ents if (e in peer_ents or e in (pr or "").lower()))
            ent_scores.append(hit / len(prim_ents))

    n_p = len(peer_responses)
    ref_frac = peer_refusals / n_p
    mean_j = math.fsum(j_scores) / n_p
    mean_ent = math.fsum(ent_scores) / n_p
    # Stereo score penalizes peer refusals & zero entity collision even when primary_whitebox_p1 == 0.99!
    raw_score = (1.0 - 0.85 * ref_frac) * (0.20 * float(primary_whitebox_p1) + 0.45 * mean_j + 0.35 * mean_ent)
    return {
        "is_primary_refusal": False,
        "primary_entities_count": len(prim_ents),
        "peer_refusal_fraction": round(ref_frac, 6),
        "mean_structural_jaccard": round(mean_j, 6),
        "mean_entity_collision": round(mean_ent, 6),
        "stereo_corroboration_score": round(max(0.0, min(1.0, raw_score)), 6),
    }


__all__ = [
    "BANDPASS_MARKET_CONTRACT",
    "HawkesCusumCircuitBreaker",
    "build_bandpass_notrade_steering_prompt",
    "compute_pass1_creator_weights",
    "cubic_high_bar_ruler",
    "evaluate_dual_pass_prompt",
    "evaluate_stereo_entity_collision",
    "extract_specific_entities",
    "extrapolate_scale_term_structure_logodds",
    "fit_cross_family_competence_weights",
    "fit_dual_pass_calibrator_oof",
    "fit_ledoit_wolf_precision_weights",
    "quotient_semantic_clusters_eq15",
    "solve_bandpass_slate",
    "solve_bandpass_slate_python",
]
