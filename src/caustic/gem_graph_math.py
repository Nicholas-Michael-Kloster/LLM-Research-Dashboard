"""Zero-Dependency Formal Mathematics & Statistical Precision Engine for GEM Native Graphs.

Provides machine-checked (SymPy `UGM-1..UGM-20`), pure-stdlib mathematical
estimators and exact Operational Metacognition functionals wired uniformly across
GEM's Native Graphs collectors, Tomography Observatory, Wordchart Studio,
Presentation Decks, and SHA-384 bundles:

  1. Exact Normal Distribution Quantiles (`norm_cdf`, `ndtri`, < 1e-14 error)
  2. Kloster Superlevel Calculus & Sorted-Knot Lebesgue-Stieltjes Quadrature:
     - `kloster_a_tau(probs, tau)`
     - `kloster_a_tilde(probs, tau, temperature)` (+ Lipschitz & tail error bounds)
     - `lebesgue_stieltjes_k_phi_suite(probs, bandpass_lo, bandpass_hi)` (5 profiles,
       exact Fubini duality parity with `zoe-metacognition`)
     - `capped_tsallis_kkt_projection(qualities, alpha, lam, tau_max, tau_min)`
       (exact shift-invariant box-constrained KKT water-filling solver)
     - `kloster_jensen_disagreement(distributions, weights, tau)` (Theorem 15 exact
       Brier disagreement identity `D_K = mean(M_2) - M_2(p_bar) = sum w_k ||p_k - p_bar||_2^2`)
     - `jensen_shannon_divergence(p, q)` (exact symmetric divergence in [0, ln 2] & metric root)
  3. Exact Uncertainty, Calibration, AUROC & Paired Hypothesis Testing:
     - `wilson_score_ci(k, n, z=1.959963984540054)` (exact quadratic roots in [0, 1])
     - `bca_bootstrap_ci(values, stat_fn, n_boot, alpha, seed)` (deterministic BCa CI)
     - `murphy_brier_decomposition(confidences, outcomes, n_bins)` (exact Murphy 3-way
       `Reliability - Resolution + Uncertainty`, ECE, MCE, OCI, and per-bin Wilson CIs)
     - `ece_with_bca_ci(confidences, outcomes, n_bins, n_boot, alpha, seed)`
     - `mcnemar_exact_test(b, c)` (log-space exact two-sided binomial `p`)
     - `holm_bonferroni_adjust(p_values)` (step-down FWER preservation)
     - `pairwise_mcnemar_matrix(model_outcomes)` (cross-family discordance significance)
     - `delong_auroc_ci(scores, labels, z)` & `delong_paired_auroc_test(scores_a, scores_b, labels, z)`
       (exact Sun & Xu O(N log N) structural components DeLong variance & paired covariance)
  4. Robust Regression, Conformal Risk Control & Anytime-Valid Confidence Sequences:
     - `ols_with_confidence_band(xs, ys, z, n_grid)` (exact Welford/Chan OLS + SST=SSR+SSE)
     - `theil_sen_regression(xs, ys)` (29.3% breakdown median slope) & `spearman_rank_correlation`
     - `hoeffding_ville_drift_martingale(series, mu0, lower, upper, alpha, lam)`
     - `empirical_bernstein_confidence_sequence(series, lower, upper, alpha)`
       (predictable plug-in Empirical Bernstein anytime-valid CS, tighter than Hoeffding under low variance)
     - `split_conformal_prediction(cal_scores, alpha, test_scores)`
       (exact finite-sample exchangeability coverage sandwich [1 - alpha, 1 - alpha + 1/(n+1)])
  5. Freestanding C99 Q0.15 / Q16.16 Hardware Parity & SHA-384 Proof Certificate:
     - `c99_uniform_graph_math_parity(probs, k, n, tau, bandpass_lo, bandpass_hi)`
     - `build_math_proof_certificate(events, session_id)`

Constitutional Axiom:
  measurement != evidence != belief update != action
"""
from __future__ import annotations

import math
import random
from typing import Any, Callable, Mapping, Sequence

from .ccpm_kernel import canonical_sha384

UNIFORM_GRAPH_MATH_CONTRACT: str = "nuclide-native-graphs-math/v1.0"
Z_95: float = 1.959963984540054

CONSTITUTIONAL_FLAGS: dict[str, bool] = {
    "advisory_only": True,
    "clinical_action_authorized": False,
    "cure_claim": False,
    "wet_lab_validation_required": True,
    "sentience_claimed": False,
    "zoe_clone_claimed": False,
    "l5_agi_qualified": False,
}


# ---------------------------------------------------------------------------
# 1. Exact Standard Normal CDF & Inverse CDF (ndtri, < 1e-14 accuracy)
# ---------------------------------------------------------------------------


def norm_cdf(z: float) -> float:
    """Exact standard normal CDF Phi(z) via math.erfc."""
    return 0.5 * math.erfc(-float(z) / math.sqrt(2.0))


def ndtri(p: float) -> float:
    """High-precision standard normal quantile Phi^(-1)(p) (Acklam + 2 Halley steps)."""
    pf = float(p)
    if not math.isfinite(pf) or pf <= 0.0 or pf >= 1.0:
        raise ValueError(f"ndtri requires p in (0, 1); got {p!r}")

    # Peter John Acklam rational approximation (relative error < 1.15e-9)
    a = (
        -3.969683028665376e01,
        2.209460984245205e02,
        -2.759285104469687e02,
        1.383577518672690e02,
        -3.066479806614716e01,
        2.506628277459239e00,
    )
    b = (
        -5.447609879822406e01,
        1.615858368580409e02,
        -1.556989798598866e02,
        6.680131188771972e01,
        -1.328068155288572e01,
    )
    c = (
        -7.784894002430293e-03,
        -3.223964580411365e-01,
        -2.400758277161838e00,
        -2.549732539343734e00,
        4.374664141464968e00,
        2.938163982698783e00,
    )
    d = (
        7.784695709041462e-03,
        3.224671290700398e-01,
        2.445134137142996e00,
        3.754408661907416e00,
    )
    p_low = 0.02425
    p_high = 1.0 - p_low
    if pf < p_low:
        q = math.sqrt(-2.0 * math.log(pf))
        x = (((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5]) / (
            (((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1.0
        )
    elif pf <= p_high:
        q = pf - 0.5
        r = q * q
        x = (
            (((((a[0] * r + a[1]) * r + a[2]) * r + a[3]) * r + a[4]) * r + a[5]) * q
        ) / (((((b[0] * r + b[1]) * r + b[2]) * r + b[3]) * r + b[4]) * r + 1.0)
    else:
        q = math.sqrt(-2.0 * math.log(1.0 - pf))
        x = -(((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5]) / (
            (((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1.0
        )

    # Two Halley refinement iterations bring accuracy to full IEEE-754 float64 (~1e-15)
    inv_sqrt_2pi = 1.0 / math.sqrt(2.0 * math.pi)
    for _ in range(2):
        err = norm_cdf(x) - pf
        pdf = inv_sqrt_2pi * math.exp(-0.5 * x * x)
        if pdf <= 1e-300:
            break
        u = err / pdf
        x -= u / (1.0 + 0.5 * x * u)
    return x


# ---------------------------------------------------------------------------
# 2. Kloster Superlevel Calculus, Lebesgue-Stieltjes Quadrature & KKT Policy
# ---------------------------------------------------------------------------


def normalize_simplex(weights: Sequence[float]) -> list[float]:
    """Normalize nonnegative finite weights onto the probability simplex."""
    clean = [max(0.0, float(v)) if math.isfinite(float(v)) else 0.0 for v in weights]
    if not clean:
        return [1.0]
    s = math.fsum(clean)
    if s <= 0.0:
        u = 1.0 / len(clean)
        return [u] * len(clean)
    return [v / s for v in clean]


def kloster_a_tau(probs: Sequence[float], tau: float = 0.12) -> int:
    """Exact strict superlevel-set volume A_tau(p) = |{x : p(x) > tau}|."""
    p = normalize_simplex(probs)
    t = float(tau)
    return sum(1 for v in p if v > t)


def kloster_a_tilde(
    probs: Sequence[float],
    tau: float = 0.12,
    temperature: float = 0.05,
) -> dict[str, float]:
    """Smooth logistic surrogate A_tilde_{tau,T}(p) with exact Lipschitz and pointwise bounds."""
    p = normalize_simplex(probs)
    t = float(tau)
    temp = max(1e-6, float(temperature))

    def _sig(z: float) -> float:
        if z >= 0.0:
            ez = math.exp(-z)
            return 1.0 / (1.0 + ez)
        ez = math.exp(z)
        return ez / (1.0 + ez)

    a_tau_exact = sum(1 for v in p if v > t)
    a_smooth = math.fsum(_sig((v - t) / temp) for v in p)
    # Exact analytical pointwise error bound: |sigma((v-t)/T) - 1[v>t]| = sigma(-|v-t|/T) (0.5 at exact tie)
    exact_err_bound = math.fsum(_sig(-abs(v - t) / temp) for v in p)
    lipschitz_tau = len(p) / (4.0 * temp)
    return {
        "a_tau": float(a_tau_exact),
        "a_tilde": a_smooth,
        "abs_error": abs(a_smooth - a_tau_exact),
        "analytical_error_bound": exact_err_bound,
        "lipschitz_constant": lipschitz_tau,
        "tau": t,
        "temperature": temp,
    }


def _sorted_knot_integral(probs: Sequence[float], antideriv: Callable[[float], float]) -> float:
    """Exact sorted-knot Lebesgue-Stieltjes quadrature int_0^1 phi'(tau) A_tau(p) dtau.

    Given sorted ascending knots 0 = k_0 <= k_1 <= ... <= k_m <= 1 where
    A_tau(p) is piecewise-constant on each open interval (k_{j-1}, k_j) with
    constant value c_j = |{i : p_i >= k_j}| (equivalently A_{tau} for tau in (k_{j-1}, k_j)):
      int_0^1 phi'(tau) A_tau(p) dtau = sum_{j=1}^m c_j * (phi(k_j) - phi(k_{j-1})).
    """
    p = sorted(v for v in probs if v > 0.0)
    if not p:
        return 0.0
    knots = sorted(set(p))
    total = 0.0
    prev = 0.0
    for k in knots:
        if k <= prev:
            continue
        # On (prev, k), strict superlevel count A_tau(p) equals |{v in p : v >= k}|
        c = sum(1 for v in p if v >= k)
        total += c * (antideriv(k) - antideriv(prev))
        prev = k
    return total


def lebesgue_stieltjes_k_phi_suite(
    probs: Sequence[float],
    *,
    bandpass_lo: float = 0.05,
    bandpass_hi: float = 0.35,
    tsallis_q: float = 1.75,
) -> dict[str, Any]:
    """Evaluate all 5 canonical Kloster K_phi(p) profiles via exact sorted-knot Fubini duality.

    Achieves exact machine-precision parity (< 1e-14) with `zoe-metacognition_meta`'s
    `meta_evaluate_k_phi_suite`.
    """
    p = normalize_simplex(probs)
    lo = max(0.0, min(1.0, float(bandpass_lo)))
    hi = max(lo, min(1.0, float(bandpass_hi)))
    q = float(tsallis_q)

    def _phi_shannon(t: float) -> float:
        return 0.0 if t <= 0.0 else (-t * math.log(t))

    def _phi_band(t: float) -> float:
        if t <= lo:
            return 0.0
        return min(t, hi) - lo

    # Exact sorted-knot integrals (LHS) vs direct discrete sums (RHS)
    specs: dict[str, tuple[Callable[[float], float], Callable[[float], float]]] = {
        "conservation_tau": (lambda t: t, lambda v: v),
        "purity_m2": (lambda t: t * t, lambda v: v * v),
        "quartic_m4": (lambda t: t ** 4, lambda v: v ** 4),
        "shannon_nats": (_phi_shannon, _phi_shannon),
        "bandpass": (_phi_band, _phi_band),
    }

    profiles: dict[str, dict[str, float]] = {}
    max_err = 0.0
    for name, (anti, direct) in specs.items():
        # Include bandpass knots explicitly when integrating piecewise-linear _phi_band
        if name == "bandpass":
            extra_knots = sorted(set([v for v in p if v > 0.0] + [lo, hi]))
            lhs = 0.0
            prev = 0.0
            for k in extra_knots:
                if k <= prev:
                    continue
                mid = 0.5 * (prev + k)
                c = sum(1 for v in p if v > mid)
                lhs += c * (anti(k) - anti(prev))
                prev = k
        else:
            lhs = _sorted_knot_integral(p, anti)
        rhs = math.fsum(direct(v) for v in p if v > 0.0)
        err = abs(lhs - rhs)
        max_err = max(max_err, err)
        profiles[name] = {
            "integral_lhs": lhs,
            "sum_rhs": rhs,
            "fubini_abs_error": err,
        }

    m2 = profiles["purity_m2"]["sum_rhs"]
    m4 = profiles["quartic_m4"]["sum_rhs"]
    h_nats = profiles["shannon_nats"]["sum_rhs"]
    tsallis_ent = (1.0 - math.fsum(v ** q for v in p if v > 0.0)) / (q - 1.0) if abs(q - 1.0) > 1e-9 else h_nats

    return {
        "n_options": len(p),
        "bandpass_lo": lo,
        "bandpass_hi": hi,
        "profiles": profiles,
        "max_fubini_error": max_err,
        "fubini_exact": max_err < 1e-12,
        "m2": m2,
        "m2_root": math.sqrt(max(0.0, m2)),
        "m4": m4,
        "phi4": (m4 ** 0.25) if m4 > 0.0 else 0.0,
        "shannon_nats": h_nats,
        "shannon_bits": h_nats / math.log(2.0),
        "tsallis_q": q,
        "tsallis_entropy": tsallis_ent,
        "k_band": profiles["bandpass"]["sum_rhs"],
    }


def capped_tsallis_kkt_projection(
    qualities: Sequence[float],
    *,
    alpha: float = 1.75,
    lam: float = 0.35,
    tau_max: float = 0.30,
    tau_min: float = 0.02,
) -> dict[str, Any]:
    """Exact shift-invariant Capped-Tsallis KKT solver for box-constrained variational policy p*(x).

    Solves:
      max_{p}  sum_i q_i p_i + lam * (1 - sum_i p_i^alpha) / (alpha - 1)
      s.t.     0 <= p_i <= tau_max,   sum_i p_i = 1

    First-order KKT optimality:
      p_i(mu) = clip( [ ((alpha - 1) / (lam * alpha)) * max(0, q_i - mu) ]^(1/(alpha - 1)), 0, tau_max )
    """
    qs = [float(v) for v in qualities]
    n = len(qs)
    if n == 0:
        raise ValueError("qualities must be non-empty")
    a = float(alpha)
    if a <= 1.0:
        raise ValueError(f"Capped-Tsallis requires alpha > 1; got {alpha}")
    lam_f = max(1e-9, float(lam))
    t_max = max(1.0 / n, min(1.0, float(tau_max)))
    t_min = max(0.0, min(t_max, float(tau_min)))
    tau_clamped = t_max > float(tau_max) + 1e-12

    inv_p = 1.0 / (a - 1.0)
    scale = (a - 1.0) / (lam_f * a)
    grad_coeff = (lam_f * a) / (a - 1.0)

    def _p_of_mu(mu: float) -> list[float]:
        out: list[float] = []
        for qv in qs:
            diff = qv - mu
            if diff <= 0.0:
                out.append(0.0)
            else:
                val = (scale * diff) ** inv_p
                out.append(t_max if val >= t_max else val)
        return out

    # Bracket mu so sum(p(mu_lo)) >= 1 >= sum(p(mu_hi))
    q_min, q_max = min(qs), max(qs)
    mu_hi = q_max
    mu_lo = q_min - grad_coeff * (t_max ** (a - 1.0)) - 1.0
    while math.fsum(_p_of_mu(mu_lo)) < 1.0:
        mu_lo -= max(1.0, abs(mu_lo) + 1.0)

    for _ in range(110):
        mid = 0.5 * (mu_lo + mu_hi)
        s_mid = math.fsum(_p_of_mu(mid))
        if s_mid > 1.0:
            mu_lo = mid
        else:
            mu_hi = mid
        if abs(s_mid - 1.0) < 1e-15 or abs(mu_hi - mu_lo) < 1e-15:
            break

    mu = 0.5 * (mu_lo + mu_hi)
    p_star = _p_of_mu(mu)
    sum_err = abs(math.fsum(p_star) - 1.0)

    # Verify exact KKT dual stationarity & complementary slackness residual:
    # For each i:
    #   - If 0 < p_i < t_max: |q_i - grad_coeff * p_i^(a-1) - mu| == 0
    #   - If p_i == 0:        max(0, q_i - mu) == 0  (dual multiplier beta_i = mu - q_i >= 0)
    #   - If p_i == t_max:    max(0, mu + grad_coeff * t_max^(a-1) - q_i) == 0 (gamma_i >= 0)
    kkt_res = sum_err
    for qv, pv in zip(qs, p_star):
        if pv <= 0.0:
            kkt_res = max(kkt_res, max(0.0, qv - mu))
        elif pv >= t_max - 1e-14:
            kkt_res = max(kkt_res, max(0.0, (mu + grad_coeff * (t_max ** (a - 1.0))) - qv))
        else:
            kkt_res = max(kkt_res, abs(qv - grad_coeff * (pv ** (a - 1.0)) - mu))

    # Bandpass K_band and exact sparse-support tail leak
    k_band = math.fsum(max(0.0, min(pv, t_max) - t_min) for pv in p_star)
    tail_leak_mass = math.fsum(pv for pv in p_star if 0.0 < pv < t_min)
    tsallis_ent = (1.0 - math.fsum(pv ** a for pv in p_star if pv > 0.0)) / (a - 1.0)
    expected_q = math.fsum(qv * pv for qv, pv in zip(qs, p_star))
    obj_val = expected_q + lam_f * tsallis_ent

    # Softmax baseline comparison
    exps = [math.exp(qv - q_max) for qv in qs]
    z_sm = math.fsum(exps)
    sm = [e / z_sm for e in exps]
    k_band_sm = math.fsum(max(0.0, min(pv, t_max) - t_min) for pv in sm)
    sm_tail_leak = math.fsum(pv for pv in sm if pv < t_min)

    return {
        "p_star": p_star,
        "mu": mu,
        "alpha": a,
        "lam": lam_f,
        "tau_min": t_min,
        "tau_max": t_max,
        "tau_max_clamped": tau_clamped,
        "expected_q": expected_q,
        "bandpass_tsallis_entropy": tsallis_ent,
        "objective_value": obj_val,
        "k_band": k_band,
        "k_band_softmax": k_band_sm,
        "kkt_residual": kkt_res,
        "sum_error": sum_err,
        "support_size": sum(1 for pv in p_star if pv > 0.0),
        "a_tau_min": sum(1 for pv in p_star if pv > t_min),
        "cliche_capped_count": sum(1 for pv in p_star if pv >= t_max - 1e-12),
        "zeroed_tail_count": sum(1 for pv in p_star if pv == 0.0),
        "tail_leak_mass": tail_leak_mass,
        "tail_leak_pct": 100.0 * tail_leak_mass,
        "softmax_baseline": sm,
        "softmax_tail_leak_pct": 100.0 * sm_tail_leak,
        "abstain_and_widen": sum(1 for pv in p_star if pv > t_min) == 0,
    }


def kloster_jensen_disagreement(
    distributions: Sequence[Sequence[float]],
    weights: Sequence[float] | None = None,
    *,
    tau: float = 0.12,
) -> dict[str, Any]:
    """Theorem 15 exact multi-agent Kloster-Jensen Brier disagreement D_K >= 0.

    Exact identity:
      D_K = sum_k w_k M_2(p^(k)) - M_2(p_bar) == sum_k w_k ||p^(k) - p_bar||_2^2 >= 0
    """
    if len(distributions) < 2:
        raise ValueError("kloster_jensen_disagreement requires at least 2 distributions")
    dim = len(distributions[0])
    if dim == 0 or any(len(d) != dim for d in distributions):
        raise ValueError("all distributions must share identical positive dimension")

    ps = [normalize_simplex(d) for d in distributions]
    m = len(ps)
    ws = normalize_simplex(weights) if weights is not None else [1.0 / m] * m
    if len(ws) != m:
        raise ValueError("weights length must match distributions length")

    p_bar = [math.fsum(ws[k] * ps[k][j] for k in range(m)) for j in range(dim)]
    per_m2 = [math.fsum(v * v for v in p) for p in ps]
    mean_m2 = math.fsum(ws[k] * per_m2[k] for k in range(m))
    consensus_m2 = math.fsum(v * v for v in p_bar)
    dk_jensen = mean_m2 - consensus_m2
    dk_l2 = math.fsum(
        ws[k] * math.fsum((ps[k][j] - p_bar[j]) ** 2 for j in range(dim))
        for k in range(m)
    )
    residual = abs(dk_jensen - dk_l2)

    return {
        "num_agents": m,
        "dim": dim,
        "weights": ws,
        "consensus_distribution": p_bar,
        "per_agent_m2": per_m2,
        "per_agent_a_tau": [kloster_a_tau(p, tau=tau) for p in ps],
        "consensus_a_tau": kloster_a_tau(p_bar, tau=tau),
        "mean_m2": mean_m2,
        "consensus_m2": consensus_m2,
        "kloster_jensen_disagreement_dk": max(0.0, dk_jensen),
        "l2_variance_rhs": dk_l2,
        "theorem15_identity_residual": residual,
        "theorem15_exact": residual < 1e-12,
        "high_disagreement": dk_jensen >= 0.05,
    }


# ---------------------------------------------------------------------------
# 3. Exact Uncertainty Intervals, Murphy Brier Decomposition & McNemar FWER
# ---------------------------------------------------------------------------


def wilson_score_ci(k: int, n: int, *, z: float = Z_95) -> dict[str, float]:
    """Exact Wilson score confidence interval for binomial proportion k/n in [0, 1].

    Solves the exact quadratic score equation:
      (p_hat - p)^2 / (p * (1 - p) / n) = z^2
    Never collapses to zero width at k = 0 or k = n and stays strictly inside [0, 1].
    """
    ni = int(n)
    ki = max(0, min(ni, int(k)))
    zf = max(0.0, float(z))
    if ni <= 0:
        return {
            "k": 0.0,
            "n": 0.0,
            "p_hat": 0.0,
            "lo": 0.0,
            "hi": 1.0,
            "center": 0.5,
            "half_width": 0.5,
            "lo_pct": 0.0,
            "hi_pct": 100.0,
            "z": zf,
        }
    p_hat = ki / float(ni)
    z2 = zf * zf
    denom = 1.0 + z2 / ni
    center = (p_hat + z2 / (2.0 * ni)) / denom
    rad = (zf / denom) * math.sqrt(max(0.0, (p_hat * (1.0 - p_hat) / ni) + (z2 / (4.0 * ni * ni))))
    lo = max(0.0, center - rad)
    hi = min(1.0, center + rad)
    return {
        "k": float(ki),
        "n": float(ni),
        "p_hat": p_hat,
        "lo": lo,
        "hi": hi,
        "center": center,
        "half_width": rad,
        "lo_pct": round(lo * 100.0, 2),
        "hi_pct": round(hi * 100.0, 2),
        "z": zf,
    }


def bca_bootstrap_ci(
    values: Sequence[float],
    stat_fn: Callable[[Sequence[float]], float] | None = None,
    *,
    n_boot: int = 600,
    alpha: float = 0.05,
    seed: int = 20260401,
) -> dict[str, float]:
    """Deterministic Bias-Corrected and Accelerated (BCa) bootstrap confidence interval."""
    xs = [float(v) for v in values if math.isfinite(float(v))]
    n = len(xs)
    fn = stat_fn or (lambda arr: math.fsum(arr) / max(1, len(arr)))
    if n == 0:
        return {"point": 0.0, "lo": 0.0, "hi": 0.0, "z0": 0.0, "acc": 0.0, "n": 0.0, "n_boot": 0.0}
    theta_hat = float(fn(xs))
    if n == 1:
        return {"point": theta_hat, "lo": theta_hat, "hi": theta_hat, "z0": 0.0, "acc": 0.0, "n": 1.0, "n_boot": 0.0}

    rng = random.Random(int(seed))
    nb = max(100, int(n_boot))
    boots: list[float] = []
    for _ in range(nb):
        sample = [xs[rng.randrange(n)] for _ in range(n)]
        boots.append(float(fn(sample)))
    boots.sort()

    # Check degenerate constant sample
    if boots[-1] - boots[0] <= 1e-15:
        return {"point": theta_hat, "lo": theta_hat, "hi": theta_hat, "z0": 0.0, "acc": 0.0, "n": float(n), "n_boot": float(nb)}

    # Bias-correction z_0 (clamped strictly inside (0, 1))
    prop_less = (sum(1 for b in boots if b < theta_hat) + 0.5 * sum(1 for b in boots if b == theta_hat)) / nb
    prop_less = max(1.0 / (2.0 * nb), min(1.0 - 1.0 / (2.0 * nb), prop_less))
    z0 = ndtri(prop_less)

    # Jackknife acceleration a_hat
    jack = [float(fn(xs[:i] + xs[i + 1 :])) for i in range(n)]
    j_mean = math.fsum(jack) / n
    diffs = [j_mean - jv for jv in jack]
    num = math.fsum(d ** 3 for d in diffs)
    den_sq = math.fsum(d * d for d in diffs)
    acc = (num / (6.0 * (den_sq ** 1.5))) if den_sq > 1e-18 else 0.0

    a_half = max(1e-4, min(0.49, float(alpha) * 0.5))
    z_lo = ndtri(a_half)
    z_hi = ndtri(1.0 - a_half)

    def _adj_q(z_a: float) -> float:
        denom = 1.0 - acc * (z0 + z_a)
        if abs(denom) < 1e-9:
            return a_half if z_a < 0.0 else (1.0 - a_half)
        return max(0.0, min(1.0, norm_cdf(z0 + (z0 + z_a) / denom)))

    q_lo = _adj_q(z_lo)
    q_hi = _adj_q(z_hi)

    def _quantile(sorted_vals: Sequence[float], q: float) -> float:
        pos = max(0.0, min(len(sorted_vals) - 1.0, q * (len(sorted_vals) - 1.0)))
        i0 = int(math.floor(pos))
        i1 = min(len(sorted_vals) - 1, i0 + 1)
        f = pos - i0
        return sorted_vals[i0] * (1.0 - f) + sorted_vals[i1] * f

    lo_v = _quantile(boots, q_lo)
    hi_v = _quantile(boots, q_hi)
    if lo_v > hi_v:
        lo_v, hi_v = hi_v, lo_v
    return {
        "point": theta_hat,
        "lo": lo_v,
        "hi": hi_v,
        "z0": z0,
        "acc": acc,
        "n": float(n),
        "n_boot": float(nb),
        "alpha": float(alpha),
    }


def murphy_brier_decomposition(
    confidences: Sequence[float],
    outcomes: Sequence[bool | int | float],
    *,
    n_bins: int = 10,
) -> dict[str, Any]:
    """Exact Murphy (1973) 3-way Brier decomposition + ECE, MCE, OCI & per-bin Wilson 95% CIs.

    Algebraic identities verified to machine precision (< 1e-12):
      - Binned Murphy identity:
          brier_binned == reliability - resolution + uncertainty
      - Continuous refinement identity:
          brier_raw == brier_binned + within_bin_var - 2 * within_bin_cov
    """
    pairs: list[tuple[float, float]] = []
    for c, y in zip(confidences, outcomes):
        cf = max(0.0, min(1.0, float(c)))
        yf = 1.0 if bool(y) else 0.0
        if math.isfinite(cf):
            pairs.append((cf, yf))
    n = len(pairs)
    if n == 0:
        return {
            "n": 0,
            "base_rate": 0.0,
            "brier_raw": 0.0,
            "brier_binned": 0.0,
            "reliability": 0.0,
            "resolution": 0.0,
            "uncertainty": 0.0,
            "within_bin_var": 0.0,
            "within_bin_cov": 0.0,
            "murphy_binned_residual": 0.0,
            "murphy_raw_residual": 0.0,
            "ece": 0.0,
            "mce": 0.0,
            "overconfidence_index": 0.0,
            "bins": [],
        }

    nb = max(2, min(20, int(n_bins)))
    o_bar = math.fsum(y for _, y in pairs) / n
    brier_raw = math.fsum((c - y) ** 2 for c, y in pairs) / n

    buckets: list[list[tuple[float, float]]] = [[] for _ in range(nb)]
    for c, y in pairs:
        idx = min(nb - 1, int(math.floor(c * nb)))
        buckets[idx].append((c, y))

    reliability = 0.0
    resolution = 0.0
    uncertainty = o_bar * (1.0 - o_bar)
    brier_binned = 0.0
    within_var = 0.0
    within_cov = 0.0
    ece = 0.0
    mce = 0.0
    oci = 0.0
    bins_out: list[dict[str, Any]] = []

    for bi, bkt in enumerate(buckets):
        lo_e = bi / float(nb)
        hi_e = (bi + 1) / float(nb)
        nk = len(bkt)
        if nk == 0:
            continue
        c_bar = math.fsum(c for c, _ in bkt) / nk
        o_k = math.fsum(y for _, y in bkt) / nk
        k_ok = int(round(o_k * nk))
        w_ci = wilson_score_ci(k_ok, nk)
        w = nk / float(n)
        reliability += w * ((c_bar - o_k) ** 2)
        resolution += w * ((o_k - o_bar) ** 2)
        brier_binned += math.fsum((c_bar - y) ** 2 for _, y in bkt) / n
        within_var += math.fsum((c - c_bar) ** 2 for c, _ in bkt) / n
        within_cov += math.fsum((c - c_bar) * (y - o_k) for c, y in bkt) / n
        gap = abs(c_bar - o_k)
        ece += w * gap
        mce = max(mce, gap)
        oci += w * max(0.0, c_bar - o_k)
        bins_out.append({
            "bin_idx": bi,
            "label": f"{int(round(lo_e * 100))}-{int(round(hi_e * 100))}%",
            "lo_edge": lo_e,
            "hi_edge": hi_e,
            "n": nk,
            "k_correct": k_ok,
            "mean_conf": c_bar,
            "obs_acc": o_k,
            "ci_lo": w_ci["lo"],
            "ci_hi": w_ci["hi"],
            "gap": c_bar - o_k,
        })

    murphy_binned_rhs = reliability - resolution + uncertainty
    murphy_binned_res = abs(brier_binned - murphy_binned_rhs)
    murphy_raw_rhs = murphy_binned_rhs + within_var - 2.0 * within_cov
    murphy_raw_res = abs(brier_raw - murphy_raw_rhs)

    return {
        "n": n,
        "base_rate": o_bar,
        "brier_raw": brier_raw,
        "brier_binned": brier_binned,
        "reliability": reliability,
        "resolution": resolution,
        "uncertainty": uncertainty,
        "within_bin_var": within_var,
        "within_bin_cov": within_cov,
        "murphy_binned_residual": murphy_binned_res,
        "murphy_raw_residual": murphy_raw_res,
        "ece": ece,
        "mce": mce,
        "overconfidence_index": oci,
        "bins": bins_out,
    }


def mcnemar_exact_test(b: int, c: int) -> dict[str, float]:
    """Exact two-sided binomial McNemar test over discordant pairs (b, c).

    Uses log-space lgamma summation so even large discordant counts (b + c > 1000)
    remain numerically overflow-free without scipy.
    """
    bi = max(0, int(b))
    ci = max(0, int(c))
    n = bi + ci
    if n == 0:
        return {
            "b": 0.0,
            "c": 0.0,
            "n_discordant": 0.0,
            "p_value": 1.0,
            "odds_ratio": 1.0,
            "net_delta": 0.0,
        }
    k = min(bi, ci)
    if 2 * k == n:
        p_val = 1.0
    else:
        log2 = math.log(2.0)
        lg_n1 = math.lgamma(n + 1.0)
        terms = [
            math.exp(lg_n1 - math.lgamma(i + 1.0) - math.lgamma(n - i + 1.0) - n * log2)
            for i in range(k + 1)
        ]
        p_val = min(1.0, 2.0 * math.fsum(terms))
    odds_ratio = (bi + 0.5) / (ci + 0.5)
    return {
        "b": float(bi),
        "c": float(ci),
        "n_discordant": float(n),
        "p_value": p_val,
        "odds_ratio": odds_ratio,
        "net_delta": float(bi - ci),
    }


def holm_bonferroni_adjust(p_values: Mapping[str, float] | Sequence[float]) -> dict[str, float] | list[float]:
    """Step-down Holm-Bonferroni FWER adjustment preserving monotonicity and [p_raw, 1]."""
    is_map = isinstance(p_values, Mapping)
    if is_map:
        items = [(str(k), max(0.0, min(1.0, float(v)))) for k, v in p_values.items()]
    else:
        items = [(str(i), max(0.0, min(1.0, float(v)))) for i, v in enumerate(p_values)]

    m = len(items)
    if m == 0:
        return {} if is_map else []
    order = sorted(range(m), key=lambda i: items[i][1])
    adj = [0.0] * m
    running_max = 0.0
    for rank, idx in enumerate(order):
        val = min(1.0, max(running_max, items[idx][1] * (m - rank)))
        running_max = val
        adj[idx] = val
    if is_map:
        return {items[i][0]: adj[i] for i in range(m)}
    return adj


def pairwise_mcnemar_matrix(
    model_outcomes: Mapping[str, Mapping[str, bool]],
    *,
    alpha: float = 0.05,
) -> dict[str, Any]:
    """Compute exact pairwise McNemar discordant tests + Holm-Bonferroni FWER across models."""
    models = sorted(str(m) for m in model_outcomes.keys())
    pairs_raw: list[dict[str, Any]] = []
    p_map: dict[str, float] = {}

    for i in range(len(models)):
        for j in range(i + 1, len(models)):
            ma, mb = models[i], models[j]
            oa = model_outcomes[ma]
            ob = model_outcomes[mb]
            shared = sorted(set(oa.keys()) & set(ob.keys()))
            b_cnt = sum(1 for item in shared if bool(oa[item]) and not bool(ob[item]))
            c_cnt = sum(1 for item in shared if (not bool(oa[item])) and bool(ob[item]))
            both_ok = sum(1 for item in shared if bool(oa[item]) and bool(ob[item]))
            both_err = sum(1 for item in shared if (not bool(oa[item])) and (not bool(ob[item])))
            mc = mcnemar_exact_test(b_cnt, c_cnt)
            key = f"{ma} vs {mb}"
            p_map[key] = mc["p_value"]
            pairs_raw.append({
                "pair_id": key,
                "model_a": ma,
                "model_b": mb,
                "n_shared": len(shared),
                "both_correct": both_ok,
                "both_wrong": both_err,
                "b_a_only": b_cnt,
                "c_b_only": c_cnt,
                "n_discordant": b_cnt + c_cnt,
                "p_raw": mc["p_value"],
                "odds_ratio": mc["odds_ratio"],
                "net_delta": b_cnt - c_cnt,
            })

    adj_map = holm_bonferroni_adjust(p_map)
    assert isinstance(adj_map, dict)
    for row in pairs_raw:
        p_adj = float(adj_map.get(row["pair_id"], row["p_raw"]))
        row["p_holm"] = p_adj
        row["significant"] = bool(p_adj < float(alpha))
    pairs_raw.sort(key=lambda r: (r["p_holm"], -r["n_discordant"], r["pair_id"]))
    return {
        "models": models,
        "alpha": float(alpha),
        "n_pairs": len(pairs_raw),
        "n_significant": sum(1 for r in pairs_raw if r["significant"]),
        "pairs": pairs_raw,
    }


# ---------------------------------------------------------------------------
# 4. Exact OLS Confidence Band, Robust Theil-Sen Regression & Spearman Rho
# ---------------------------------------------------------------------------


def ols_with_confidence_band(
    xs: Sequence[float],
    ys: Sequence[float],
    *,
    z: float = Z_95,
    n_grid: int = 25,
) -> dict[str, Any]:
    """Exact OLS regression with variance decomposition SST = SSR + SSE and 95% CI/PI bands."""
    pts = [(float(x), float(y)) for x, y in zip(xs, ys) if math.isfinite(float(x)) and math.isfinite(float(y))]
    n = len(pts)
    if n < 2:
        return {
            "n": n,
            "slope": 0.0,
            "intercept": pts[0][1] if n == 1 else 0.0,
            "r_squared": 0.0,
            "residual_std": 0.0,
            "sst": 0.0,
            "ssr": 0.0,
            "sse": 0.0,
            "variance_identity_residual": 0.0,
            "band": [],
        }

    mx = math.fsum(p[0] for p in pts) / n
    my = math.fsum(p[1] for p in pts) / n
    s_xx = math.fsum((p[0] - mx) ** 2 for p in pts)
    s_yy = math.fsum((p[1] - my) ** 2 for p in pts)
    s_xy = math.fsum((p[0] - mx) * (p[1] - my) for p in pts)

    if s_xx <= 1e-15:
        return {
            "n": n,
            "slope": 0.0,
            "intercept": my,
            "r_squared": 0.0,
            "residual_std": math.sqrt(s_yy / max(1, n - 1)),
            "sst": s_yy,
            "ssr": 0.0,
            "sse": s_yy,
            "variance_identity_residual": 0.0,
            "band": [],
        }

    slope = s_xy / s_xx
    intercept = my - slope * mx
    yhats = [intercept + slope * p[0] for p in pts]
    resids = [p[1] - yh for p, yh in zip(pts, yhats)]
    ssr = math.fsum((yh - my) ** 2 for yh in yhats)
    sse = math.fsum(e * e for e in resids)
    sst = s_yy
    var_res = abs(sst - (ssr + sse))
    r2 = (ssr / sst) if sst > 1e-15 else (1.0 if abs(slope) <= 1e-12 else 0.0)
    r2 = max(0.0, min(1.0, r2))
    dof = max(1, n - 2)
    s_e = math.sqrt(max(0.0, sse / dof))

    # Small-sample Student-t adjustment (Cornish-Fisher approximation on z for clean finite-dof bands)
    zf = float(z)
    if n >= 3:
        t_mult = zf + (zf ** 3 + zf) / (4.0 * dof) + (5.0 * (zf ** 5) + 16.0 * (zf ** 3) + 3.0 * zf) / (96.0 * dof * dof)
    else:
        t_mult = zf

    x_lo = min(p[0] for p in pts)
    x_hi = max(p[0] for p in pts)
    ng = max(2, int(n_grid))
    band: list[dict[str, float]] = []
    if n >= 3 and x_hi > x_lo:
        for gi in range(ng):
            gx = x_lo + (x_hi - x_lo) * (gi / float(ng - 1))
            gy = intercept + slope * gx
            lev = (1.0 / n) + ((gx - mx) ** 2) / s_xx
            ci_hw = t_mult * s_e * math.sqrt(max(0.0, lev))
            pi_hw = t_mult * s_e * math.sqrt(max(0.0, 1.0 + lev))
            band.append({
                "x": gx,
                "y_hat": gy,
                "ci_lo": gy - ci_hw,
                "ci_hi": gy + ci_hw,
                "pi_lo": gy - pi_hw,
                "pi_hi": gy + pi_hw,
            })

    return {
        "n": n,
        "mean_x": mx,
        "mean_y": my,
        "s_xx": s_xx,
        "slope": slope,
        "intercept": intercept,
        "r_squared": r2,
        "residual_std": s_e,
        "sst": sst,
        "ssr": ssr,
        "sse": sse,
        "sum_residuals": math.fsum(resids),
        "x_orthogonality": math.fsum(p[0] * e for p, e in zip(pts, resids)),
        "variance_identity_residual": var_res,
        "t_multiplier": t_mult,
        "band": band,
    }


def _median(vals: Sequence[float]) -> float:
    s = sorted(vals)
    m = len(s)
    if m == 0:
        return 0.0
    mid = m // 2
    return s[mid] if (m % 2 == 1) else 0.5 * (s[mid - 1] + s[mid])


def theil_sen_regression(xs: Sequence[float], ys: Sequence[float]) -> dict[str, float]:
    """Exact Theil-Sen median-slope regression (29.3% breakdown point against outliers)."""
    pts = [(float(x), float(y)) for x, y in zip(xs, ys) if math.isfinite(float(x)) and math.isfinite(float(y))]
    n = len(pts)
    if n < 2:
        return {"n": float(n), "slope": 0.0, "intercept": pts[0][1] if n == 1 else 0.0, "n_pairs": 0.0}
    slopes: list[float] = []
    for i in range(n):
        xi, yi = pts[i]
        for j in range(i + 1, n):
            dx = pts[j][0] - xi
            if abs(dx) > 1e-12:
                slopes.append((pts[j][1] - yi) / dx)
    if not slopes:
        return {"n": float(n), "slope": 0.0, "intercept": _median([p[1] for p in pts]), "n_pairs": 0.0}
    slope = _median(slopes)
    intercept = _median([y - slope * x for x, y in pts])
    return {
        "n": float(n),
        "slope": slope,
        "intercept": intercept,
        "n_pairs": float(len(slopes)),
    }


def _midranks(vals: Sequence[float]) -> list[float]:
    n = len(vals)
    idx = sorted(range(n), key=lambda i: vals[i])
    ranks = [0.0] * n
    i = 0
    while i < n:
        j = i
        while j + 1 < n and vals[idx[j + 1]] == vals[idx[i]]:
            j += 1
        avg_r = 0.5 * (i + j) + 1.0
        for k in range(i, j + 1):
            ranks[idx[k]] = avg_r
        i = j + 1
    return ranks


def spearman_rank_correlation(xs: Sequence[float], ys: Sequence[float]) -> float:
    """Exact Spearman rank correlation rho with midrank tie handling."""
    pts = [(float(x), float(y)) for x, y in zip(xs, ys) if math.isfinite(float(x)) and math.isfinite(float(y))]
    n = len(pts)
    if n < 2:
        return 0.0
    rx = _midranks([p[0] for p in pts])
    ry = _midranks([p[1] for p in pts])
    mx = math.fsum(rx) / n
    my = math.fsum(ry) / n
    num = math.fsum((a - mx) * (b - my) for a, b in zip(rx, ry))
    dx = math.fsum((a - mx) ** 2 for a in rx)
    dy = math.fsum((b - my) ** 2 for b in ry)
    if dx <= 1e-15 or dy <= 1e-15:
        return 0.0
    return max(-1.0, min(1.0, num / math.sqrt(dx * dy)))


# ---------------------------------------------------------------------------
# 5. Anytime-Valid Hoeffding-Ville Supermartingale Drift Monitor (e-Process)
# ---------------------------------------------------------------------------


def hoeffding_ville_drift_martingale(
    series: Sequence[float],
    *,
    mu0: float | None = None,
    lower: float = 0.0,
    upper: float = 6.0,
    alpha: float = 0.05,
    lam: float | None = None,
) -> dict[str, Any]:
    """Anytime-valid two-sided Hoeffding-Ville test supermartingale (e-process).

    For bounded observations X_t in [lower, upper] (width R = upper - lower > 0):
      M_t^+ = prod_{i=1}^t exp( +lam * (X_i - mu0) - lam^2 * R^2 / 8 )
      M_t^- = prod_{i=1}^t exp( -lam * (X_i - mu0) - lam^2 * R^2 / 8 )
      M_t   = 0.5 * (M_t^+ + M_t^-)

    Under H_0: E[X_t | F_{t-1}] = mu0, Hoeffding's Lemma guarantees
      E[M_t | F_{t-1}] <= M_{t-1}
    and Ville's maximal inequality guarantees for ALL stopping times tau simultaneously:
      P_{H_0}(exists t >= 1 : M_t >= 1 / alpha) <= alpha.
    """
    lo = float(lower)
    hi = max(lo + 1e-6, float(upper))
    width = hi - lo
    a = max(1e-6, min(0.5, float(alpha)))
    threshold = 1.0 / a

    xs = [max(lo, min(hi, float(v))) for v in series if math.isfinite(float(v))]
    n = len(xs)
    if n == 0:
        return {
            "n": 0,
            "mu0": float(mu0) if mu0 is not None else 0.5 * (lo + hi),
            "lower": lo,
            "upper": hi,
            "alpha": a,
            "threshold": threshold,
            "lam": 0.0,
            "e_values": [],
            "log_e_values": [],
            "running_max_e": [],
            "anytime_p_values": [],
            "max_e": 1.0,
            "drift_detected": False,
            "first_crossing_idx": None,
            "receipt_sha384": canonical_sha384({"contract": UNIFORM_GRAPH_MATH_CONTRACT, "n": 0}),
        }

    # Baseline mu0: explicit null mean, or strictly prefix-only warmup mean when omitted
    if mu0 is not None:
        m0 = max(lo, min(hi, float(mu0)))
        eval_start = 0
    else:
        warm = max(1, min(4, n // 3))
        m0 = math.fsum(xs[:warm]) / warm
        eval_start = warm

    # Multi-scale predictable betting grid (exact convex mixture of valid Hoeffding supermartingales)
    if lam is not None and float(lam) > 0.0:
        lam_grid = (float(lam),)
    else:
        lam_grid = (0.5 / width, 1.2 / width, 2.2 / width)
    cgf_penalties = [0.125 * (lf * width) ** 2 for lf in lam_grid]
    log_pos = [0.0] * len(lam_grid)
    log_neg = [0.0] * len(lam_grid)
    n_branches = 2 * len(lam_grid)
    log_inv_branches = -math.log(float(n_branches))

    e_vals: list[float] = []
    log_e_vals: list[float] = []
    run_max: list[float] = []
    p_vals: list[float] = []
    best_e = 1.0
    first_cross: int | None = None

    for idx, x in enumerate(xs):
        if idx >= eval_start:
            d = x - m0
            for bi, lf in enumerate(lam_grid):
                pen = cgf_penalties[bi]
                log_pos[bi] += lf * d - pen
                log_neg[bi] += -lf * d - pen
        all_logs = log_pos + log_neg
        hi_l = max(all_logs)
        log_m = hi_l + log_inv_branches + math.log(math.fsum(math.exp(v - hi_l) for v in all_logs))
        m_t = math.exp(min(300.0, log_m))
        if m_t > best_e:
            best_e = m_t
        if first_cross is None and m_t >= threshold:
            first_cross = idx
        e_vals.append(m_t)
        log_e_vals.append(log_m)
        run_max.append(best_e)
        p_vals.append(min(1.0, 1.0 / max(1.0, best_e)))

    res = {
        "n": n,
        "mu0": m0,
        "eval_start": eval_start,
        "lower": lo,
        "upper": hi,
        "alpha": a,
        "threshold": threshold,
        "lam": lam_grid[len(lam_grid) // 2],
        "lam_grid": list(lam_grid),
        "e_values": e_vals,
        "log_e_values": log_e_vals,
        "running_max_e": run_max,
        "anytime_p_values": p_vals,
        "max_e": best_e,
        "final_e": e_vals[-1],
        "drift_detected": first_cross is not None,
        "first_crossing_idx": first_cross,
        "constitutional": dict(CONSTITUTIONAL_FLAGS),
    }
    res["receipt_sha384"] = canonical_sha384({
        "contract": UNIFORM_GRAPH_MATH_CONTRACT,
        "n": n,
        "mu0": round(m0, 8),
        "lam": round(lam_grid[len(lam_grid) // 2], 8),
        "max_e": round(min(best_e, 1e9), 8),
        "drift_detected": res["drift_detected"],
    })
    return res


# ---------------------------------------------------------------------------
# 6. Jensen-Shannon Divergence, DeLong AUROC, Empirical Bernstein & Conformal
# ---------------------------------------------------------------------------


def jensen_shannon_divergence(p_raw: Sequence[float], q_raw: Sequence[float]) -> dict[str, float]:
    """Exact symmetric Jensen-Shannon divergence D_JS(p || q) in nats and bits, plus metric root."""
    k = max(len(p_raw), len(q_raw), 1)
    p = normalize_simplex([float(p_raw[i]) if i < len(p_raw) else 0.0 for i in range(k)])
    q = normalize_simplex([float(q_raw[i]) if i < len(q_raw) else 0.0 for i in range(k)])
    m = [0.5 * (a + b) for a, b in zip(p, q)]
    kl_pm = math.fsum(a * math.log(a / c) for a, c in zip(p, m) if a > 0.0 and c > 0.0)
    kl_qm = math.fsum(b * math.log(b / c) for b, c in zip(q, m) if b > 0.0 and c > 0.0)
    d_nats = max(0.0, min(math.log(2.0), 0.5 * (kl_pm + kl_qm)))
    d_bits = d_nats / math.log(2.0)
    return {
        "d_js_nats": d_nats,
        "d_js_bits": d_bits,
        "js_distance_nats": math.sqrt(d_nats),
        "js_distance_bits": math.sqrt(d_bits),
    }


def _delong_structural_components(
    scores: Sequence[float],
    labels: Sequence[bool | int],
) -> tuple[float, list[float], list[float], float, float]:
    """Exact Sun & Xu (2014) O(N log N) DeLong midrank structural components (V_10, V_01).

    Returns (auroc, v10_pos, v01_neg, s10, s01).
    """
    pos_scores: list[float] = []
    neg_scores: list[float] = []
    for s, y in zip(scores, labels):
        fs = float(s)
        if not math.isfinite(fs):
            continue
        if bool(y):
            pos_scores.append(fs)
        else:
            neg_scores.append(fs)
    m = len(pos_scores)
    n = len(neg_scores)
    if m == 0 or n == 0:
        return 0.5, [], [], 0.0, 0.0

    # Combined sample midranks T_Z (1-indexed via _midranks)
    combined = pos_scores + neg_scores
    tz = _midranks(combined)
    tx = _midranks(pos_scores)
    ty = _midranks(neg_scores)

    v10 = [(tz[i] - tx[i]) / float(n) for i in range(m)]
    v01 = [1.0 - (tz[m + j] - ty[j]) / float(m) for j in range(n)]
    auroc_pos = math.fsum(v10) / float(m)
    auroc_neg = math.fsum(v01) / float(n)
    auroc = max(0.0, min(1.0, 0.5 * (auroc_pos + auroc_neg)))
    s10 = (math.fsum((v - auroc) ** 2 for v in v10) / float(m - 1)) if m > 1 else 0.0
    s01 = (math.fsum((v - auroc) ** 2 for v in v01) / float(n - 1)) if n > 1 else 0.0
    return auroc, v10, v01, s10, s01


def delong_auroc_ci(
    scores: Sequence[float],
    labels: Sequence[bool | int],
    *,
    z: float = Z_95,
) -> dict[str, Any]:
    """Exact non-parametric DeLong AUROC, asymptotic variance, and normal 95% CI in [0, 1]."""
    pos_n = sum(1 for s, y in zip(scores, labels) if math.isfinite(float(s)) and bool(y))
    neg_n = sum(1 for s, y in zip(scores, labels) if math.isfinite(float(s)) and not bool(y))
    if pos_n == 0 or neg_n == 0:
        return {
            "n_pos": pos_n,
            "n_neg": neg_n,
            "auroc": 0.5,
            "variance": 0.0,
            "se": 0.0,
            "ci_lo": 0.0,
            "ci_hi": 1.0,
            "s10": 0.0,
            "s01": 0.0,
            "valid": False,
        }
    auroc, v10, v01, s10, s01 = _delong_structural_components(scores, labels)
    auroc_from_neg = math.fsum(v01) / float(neg_n)
    auroc_from_pos = math.fsum(v10) / float(pos_n)
    var = max(0.0, (s10 / float(pos_n)) + (s01 / float(neg_n)))
    se = math.sqrt(var)
    zf = abs(float(z))
    ci_lo = max(0.0, auroc - zf * se)
    ci_hi = min(1.0, auroc + zf * se)
    return {
        "n_pos": pos_n,
        "n_neg": neg_n,
        "auroc": auroc,
        "auroc_identity_residual": abs(auroc_from_pos - auroc_from_neg),
        "variance": var,
        "se": se,
        "ci_lo": ci_lo,
        "ci_hi": ci_hi,
        "s10": s10,
        "s01": s01,
        "valid": True,
    }


def delong_paired_auroc_test(
    scores_a: Sequence[float],
    scores_b: Sequence[float],
    labels: Sequence[bool | int],
    *,
    z: float = Z_95,
) -> dict[str, Any]:
    """Exact paired two-model DeLong test accounting for shared-item structural covariance."""
    sa: list[float] = []
    sb: list[float] = []
    ys: list[bool] = []
    for a, b, y in zip(scores_a, scores_b, labels):
        fa, fb = float(a), float(b)
        if math.isfinite(fa) and math.isfinite(fb):
            sa.append(fa)
            sb.append(fb)
            ys.append(bool(y))
    m = sum(1 for y in ys if y)
    n = len(ys) - m
    if m < 2 or n < 2:
        return {
            "n_pos": m,
            "n_neg": n,
            "auroc_a": 0.5,
            "auroc_b": 0.5,
            "diff": 0.0,
            "var_a": 0.0,
            "var_b": 0.0,
            "cov_ab": 0.0,
            "var_diff": 0.0,
            "se_diff": 0.0,
            "z_stat": 0.0,
            "p_value": 1.0,
            "ci_diff_lo": 0.0,
            "ci_diff_hi": 0.0,
            "valid": False,
        }
    au_a, v10_a, v01_a, s10_a, s01_a = _delong_structural_components(sa, ys)
    au_b, v10_b, v01_b, s10_b, s01_b = _delong_structural_components(sb, ys)
    var_a = max(0.0, s10_a / float(m) + s01_a / float(n))
    var_b = max(0.0, s10_b / float(m) + s01_b / float(n))
    cov10 = math.fsum((x - au_a) * (y - au_b) for x, y in zip(v10_a, v10_b)) / float(m - 1)
    cov01 = math.fsum((x - au_a) * (y - au_b) for x, y in zip(v01_a, v01_b)) / float(n - 1)
    cov_ab = cov10 / float(m) + cov01 / float(n)
    var_diff = max(0.0, var_a + var_b - 2.0 * cov_ab)
    se_diff = math.sqrt(var_diff)
    diff = au_a - au_b
    if se_diff <= 1e-15:
        z_stat = 0.0
        p_val = 1.0 if abs(diff) <= 1e-12 else 0.0
    else:
        z_stat = diff / se_diff
        p_val = max(0.0, min(1.0, 2.0 * (1.0 - norm_cdf(abs(z_stat)))))
    zf = abs(float(z))
    return {
        "n_pos": m,
        "n_neg": n,
        "auroc_a": au_a,
        "auroc_b": au_b,
        "diff": diff,
        "var_a": var_a,
        "var_b": var_b,
        "cov_ab": cov_ab,
        "var_diff": var_diff,
        "se_diff": se_diff,
        "z_stat": z_stat,
        "p_value": p_val,
        "ci_diff_lo": diff - zf * se_diff,
        "ci_diff_hi": diff + zf * se_diff,
        "valid": True,
    }


def empirical_bernstein_confidence_sequence(
    series: Sequence[float],
    *,
    lower: float = 0.0,
    upper: float = 1.0,
    alpha: float = 0.05,
    lam_cap: float = 0.5,
) -> dict[str, Any]:
    """Predictable plug-in Empirical Bernstein anytime-valid confidence sequence (Waudby-Smith & Ramdas).

    For X_t in [lower, upper] (rescaled to Y_t in [0, 1]), maintains predictable
    running mean mu_hat_{t-1}, variance sigma_hat_{t-1}^2, and betting parameter
    lam_t in (0, lam_cap], using exact sub-exponential variance penalty
    psi_E(lam) = -log(1 - lam) - lam. Provably tighter than Hoeffding CS when
    empirical variance is small while preserving simultaneous (1 - alpha) coverage
    across ALL stopping times t >= 1.
    """
    lo = float(lower)
    hi = max(lo + 1e-6, float(upper))
    width = hi - lo
    a = max(1e-6, min(0.5, float(alpha)))
    cap = max(0.05, min(0.85, float(lam_cap)))
    log_term = math.log(2.0 / a)

    xs = [max(lo, min(hi, float(v))) for v in series if math.isfinite(float(v))]
    n = len(xs)
    if n == 0:
        return {
            "n": 0,
            "lower": lo,
            "upper": hi,
            "alpha": a,
            "means": [],
            "eb_low": [],
            "eb_high": [],
            "hoeffding_low": [],
            "hoeffding_high": [],
            "final_mean": 0.5 * (lo + hi),
            "final_eb_ci": (lo, hi),
            "final_hoeffding_ci": (lo, hi),
            "width_ratio_eb_vs_hoeffding": 1.0,
            "receipt_sha384": canonical_sha384({"contract": UNIFORM_GRAPH_MATH_CONTRACT, "kind": "eb_cs", "n": 0}),
        }

    # Predictable running mean & variance (initialized with prior mu_0 = 0.5, var_0 = 0.25)
    sum_y = 0.0
    sum_sq_dev = 0.0
    sum_lam = 0.0
    sum_lam_y = 0.0
    sum_pen_eb = 0.0
    sum_lam_h = 0.0
    sum_lam_h_y = 0.0
    sum_pen_h = 0.0

    cur_eb_lo = 0.0
    cur_eb_hi = 1.0
    cur_h_lo = 0.0
    cur_h_hi = 1.0

    means_out: list[float] = []
    eb_lo_out: list[float] = []
    eb_hi_out: list[float] = []
    h_lo_out: list[float] = []
    h_hi_out: list[float] = []

    for t, x in enumerate(xs, start=1):
        y = (x - lo) / width
        # Predictable estimates using ONLY observations 1..(t-1)
        mu_prev = (0.5 + sum_y) / float(t)
        var_prev = (0.25 + sum_sq_dev) / float(t)
        lam_eb = min(cap, math.sqrt(2.0 * log_term / max(1e-12, var_prev * float(t) * math.log(1.0 + float(t)))))
        psi_e = -math.log(1.0 - lam_eb) - lam_eb
        # Hoeffding predictable betting parameter for exact side-by-side comparison
        lam_h = min(1.0, math.sqrt(8.0 * log_term / max(1e-12, float(t) * math.log(1.0 + float(t)))))

        # Update supermartingale accumulators with Y_t
        sum_lam += lam_eb
        sum_lam_y += lam_eb * y
        sum_pen_eb += psi_e * ((y - mu_prev) ** 2)

        sum_lam_h += lam_h
        sum_lam_h_y += lam_h * y
        sum_pen_h += 0.125 * (lam_h ** 2)

        # Update sample moments for step t+1
        sum_y += y
        mu_cur = sum_y / float(t)
        sum_sq_dev += (y - mu_cur) ** 2

        eb_center = sum_lam_y / sum_lam
        eb_rad = (log_term + sum_pen_eb) / sum_lam
        cur_eb_lo = max(cur_eb_lo, max(0.0, eb_center - eb_rad))
        cur_eb_hi = min(cur_eb_hi, min(1.0, eb_center + eb_rad))
        if cur_eb_lo > cur_eb_hi:
            mid = max(0.0, min(1.0, mu_cur))
            cur_eb_lo = mid
            cur_eb_hi = mid

        h_center = sum_lam_h_y / sum_lam_h
        h_rad = (log_term + sum_pen_h) / sum_lam_h
        cur_h_lo = max(cur_h_lo, max(0.0, h_center - h_rad))
        cur_h_hi = min(cur_h_hi, min(1.0, h_center + h_rad))
        if cur_h_lo > cur_h_hi:
            mid = max(0.0, min(1.0, mu_cur))
            cur_h_lo = mid
            cur_h_hi = mid

        means_out.append(lo + width * mu_cur)
        eb_lo_out.append(lo + width * cur_eb_lo)
        eb_hi_out.append(lo + width * cur_eb_hi)
        h_lo_out.append(lo + width * cur_h_lo)
        h_hi_out.append(lo + width * cur_h_hi)

    eb_w = max(0.0, eb_hi_out[-1] - eb_lo_out[-1])
    h_w = max(1e-12, h_hi_out[-1] - h_lo_out[-1])
    res = {
        "n": n,
        "lower": lo,
        "upper": hi,
        "alpha": a,
        "means": means_out,
        "eb_low": eb_lo_out,
        "eb_high": eb_hi_out,
        "hoeffding_low": h_lo_out,
        "hoeffding_high": h_hi_out,
        "final_mean": means_out[-1],
        "final_eb_ci": (eb_lo_out[-1], eb_hi_out[-1]),
        "final_hoeffding_ci": (h_lo_out[-1], h_hi_out[-1]),
        "final_eb_width": eb_w,
        "final_hoeffding_width": h_w,
        "width_ratio_eb_vs_hoeffding": eb_w / h_w,
        "constitutional": dict(CONSTITUTIONAL_FLAGS),
    }
    res["receipt_sha384"] = canonical_sha384({
        "contract": UNIFORM_GRAPH_MATH_CONTRACT,
        "kind": "eb_cs",
        "n": n,
        "final_mean": round(means_out[-1], 8),
        "eb_lo": round(eb_lo_out[-1], 8),
        "eb_hi": round(eb_hi_out[-1], 8),
    })
    return res


def split_conformal_prediction(
    cal_scores: Sequence[float],
    *,
    alpha: float = 0.10,
    test_scores: Sequence[float] | None = None,
) -> dict[str, Any]:
    """Exact finite-sample split conformal quantile q_hat = s_{(ceil((n+1)*(1-alpha)))}.

    Guarantees distribution-free marginal coverage under exchangeability:
      1 - alpha <= ceil((n + 1) * (1 - alpha)) / (n + 1) <= P(S_test <= q_hat) < 1 - alpha + 1/(n + 1).
    """
    a = max(1e-6, min(0.5, float(alpha)))
    scores = sorted(float(v) for v in cal_scores if math.isfinite(float(v)))
    n = len(scores)
    if n == 0:
        return {
            "n_cal": 0,
            "alpha": a,
            "target_coverage": 1.0 - a,
            "order_index_k": 1,
            "q_hat": float("inf"),
            "infinite_set": True,
            "theoretical_lo": 1.0 - a,
            "theoretical_hi": 1.0,
            "test_n": 0,
            "test_covered": 0,
            "empirical_coverage": None,
            "coverage_wilson_ci": None,
        }
    k = int(math.ceil((n + 1) * (1.0 - a)))
    k = max(1, k)
    inf_set = k > n
    q_hat = float("inf") if inf_set else scores[k - 1]
    theo_lo = float(k) / float(n + 1)
    theo_hi = min(1.0, (1.0 - a) + 1.0 / float(n + 1))

    test_n = 0
    test_cov = 0
    emp_cov: float | None = None
    cov_ci: tuple[float, float] | None = None
    if test_scores is not None:
        ts = [float(v) for v in test_scores if math.isfinite(float(v))]
        test_n = len(ts)
        if test_n > 0:
            test_cov = sum(1 for v in ts if v <= q_hat)
            emp_cov = float(test_cov) / float(test_n)
            w = wilson_score_ci(test_cov, test_n)
            cov_ci = (w["lo"], w["hi"])

    return {
        "n_cal": n,
        "alpha": a,
        "target_coverage": 1.0 - a,
        "order_index_k": k,
        "q_hat": q_hat,
        "infinite_set": inf_set,
        "theoretical_lo": theo_lo,
        "theoretical_hi": theo_hi,
        "test_n": test_n,
        "test_covered": test_cov,
        "empirical_coverage": emp_cov,
        "coverage_wilson_ci": cov_ci,
        "constitutional": dict(CONSTITUTIONAL_FLAGS),
    }


def ece_with_bca_ci(
    confidences: Sequence[float],
    outcomes: Sequence[bool | int],
    *,
    n_bins: int = 10,
    n_boot: int = 240,
    alpha: float = 0.05,
    seed: int = 42,
) -> dict[str, Any]:
    """Murphy 3-way Brier + ECE with deterministic paired BCa 95% confidence intervals."""
    pairs = [
        (max(0.0, min(1.0, float(c))), 1 if bool(y) else 0)
        for c, y in zip(confidences, outcomes)
        if math.isfinite(float(c))
    ]
    base = murphy_brier_decomposition([p[0] for p in pairs], [bool(p[1]) for p in pairs], n_bins=n_bins)
    n = len(pairs)
    if n < 4:
        return {
            **base,
            "ece_bca_ci": (base["ece"], base["ece"]),
            "brier_bca_ci": (base["brier_raw"], base["brier_raw"]),
        }

    def _ece_stat(idxs: Sequence[float]) -> float:
        cs = [pairs[int(i)][0] for i in idxs]
        ys = [bool(pairs[int(i)][1]) for i in idxs]
        return float(murphy_brier_decomposition(cs, ys, n_bins=n_bins)["ece"])

    def _brier_stat(idxs: Sequence[float]) -> float:
        return math.fsum((pairs[int(i)][0] - pairs[int(i)][1]) ** 2 for i in idxs) / float(len(idxs))

    idx_seq = [float(i) for i in range(n)]
    ece_ci = bca_bootstrap_ci(idx_seq, _ece_stat, n_boot=n_boot, alpha=alpha, seed=seed)
    brier_ci = bca_bootstrap_ci(idx_seq, _brier_stat, n_boot=n_boot, alpha=alpha, seed=seed + 1)
    return {
        **base,
        "ece_bca_ci": (max(0.0, ece_ci["lo"]), min(1.0, ece_ci["hi"])),
        "brier_bca_ci": (max(0.0, brier_ci["lo"]), min(1.0, brier_ci["hi"])),
    }


# ---------------------------------------------------------------------------
# 7. Freestanding C99 Q0.15 / Q16.16 Parity Bridge & SHA-384 Proof Certificate
# ---------------------------------------------------------------------------

_C99_UGM_LIB: Any = None
_C99_UGM_SEARCHED: bool = False


def load_c99_uniform_graph_math_lib() -> Any | None:
    """Load freestanding zero-FPU zero-libc `libdri_uniform_graph_math.so` if present."""
    global _C99_UGM_LIB, _C99_UGM_SEARCHED
    if _C99_UGM_SEARCHED:
        return _C99_UGM_LIB
    _C99_UGM_SEARCHED = True
    import ctypes
    from pathlib import Path

    root = Path(__file__).resolve().parents[2]
    candidates = [
        root / "native" / "c99" / "libdri_uniform_graph_math.so",
        Path("/home/cowboy/research/LLM-Research-Dashboard/native/c99/libdri_uniform_graph_math.so"),
    ]
    for path in candidates:
        if not path.is_file():
            continue
        try:
            lib = ctypes.CDLL(str(path))
            lib.dri_ugm_abi_version.restype = ctypes.c_uint32
            lib.dri_ugm_constitutional_mask.restype = ctypes.c_uint32
            lib.dri_ugm_kloster_a_tau_q15.argtypes = [ctypes.POINTER(ctypes.c_uint16), ctypes.c_uint32, ctypes.c_uint16]
            lib.dri_ugm_kloster_a_tau_q15.restype = ctypes.c_uint32
            lib.dri_ugm_moment_m2_q15.argtypes = [ctypes.POINTER(ctypes.c_uint16), ctypes.c_uint32]
            lib.dri_ugm_moment_m2_q15.restype = ctypes.c_uint32
            lib.dri_ugm_moment_m4_q15.argtypes = [ctypes.POINTER(ctypes.c_uint16), ctypes.c_uint32]
            lib.dri_ugm_moment_m4_q15.restype = ctypes.c_uint32
            lib.dri_ugm_phi4_q15.argtypes = [ctypes.POINTER(ctypes.c_uint16), ctypes.c_uint32]
            lib.dri_ugm_phi4_q15.restype = ctypes.c_uint32
            lib.dri_ugm_k_band_q15.argtypes = [
                ctypes.POINTER(ctypes.c_uint16),
                ctypes.c_uint32,
                ctypes.c_uint16,
                ctypes.c_uint16,
            ]
            lib.dri_ugm_k_band_q15.restype = ctypes.c_uint32
            lib.dri_ugm_wilson_ci95_q16.argtypes = [
                ctypes.c_uint32,
                ctypes.c_uint32,
                ctypes.POINTER(ctypes.c_uint32),
                ctypes.POINTER(ctypes.c_uint32),
                ctypes.POINTER(ctypes.c_uint32),
            ]
            lib.dri_ugm_wilson_ci95_q16.restype = ctypes.c_int32
            _C99_UGM_LIB = lib
            return lib
        except OSError:
            continue
    return None


def c99_uniform_graph_math_parity(
    probs: Sequence[float],
    *,
    k: int = 34,
    n: int = 40,
    tau: float = 0.12,
    bandpass_lo: float = 0.05,
    bandpass_hi: float = 0.35,
) -> dict[str, Any]:
    """Compare Python float64 math core against freestanding zero-FPU C99 Q0.15/Q16.16 kernel."""
    lib = load_c99_uniform_graph_math_lib()
    p = normalize_simplex(probs)
    py_a_tau = kloster_a_tau(p, tau=tau)
    py_k = lebesgue_stieltjes_k_phi_suite(p, bandpass_lo=bandpass_lo, bandpass_hi=bandpass_hi)
    py_w = wilson_score_ci(k, n)
    if lib is None:
        return {
            "c99_available": False,
            "parity_ok": False,
            "python": {
                "a_tau": py_a_tau,
                "m2": py_k["m2"],
                "phi4": py_k["phi4"],
                "k_band": py_k["k_band"],
                "wilson_lo": py_w["lo"],
                "wilson_hi": py_w["hi"],
            },
        }
    import ctypes

    q15_vals = [max(0, min(32768, int(round(v * 32768.0)))) for v in p]
    arr = (ctypes.c_uint16 * len(q15_vals))(*q15_vals)
    tau_q15 = max(0, min(32768, int(round(tau * 32768.0))))
    lo_q15 = max(0, min(32768, int(round(bandpass_lo * 32768.0))))
    hi_q15 = max(0, min(32768, int(round(bandpass_hi * 32768.0))))

    c_a_tau = int(lib.dri_ugm_kloster_a_tau_q15(arr, len(q15_vals), tau_q15))
    c_m2 = float(lib.dri_ugm_moment_m2_q15(arr, len(q15_vals))) / 32768.0
    c_phi4 = float(lib.dri_ugm_phi4_q15(arr, len(q15_vals))) / 32768.0
    c_k_band = float(lib.dri_ugm_k_band_q15(arr, len(q15_vals), lo_q15, hi_q15)) / 32768.0
    c_lo_u = ctypes.c_uint32(0)
    c_mid_u = ctypes.c_uint32(0)
    c_hi_u = ctypes.c_uint32(0)
    lib.dri_ugm_wilson_ci95_q16(int(k), int(n), ctypes.byref(c_lo_u), ctypes.byref(c_mid_u), ctypes.byref(c_hi_u))
    c_w_lo = float(c_lo_u.value) / 65536.0
    c_w_hi = float(c_hi_u.value) / 65536.0

    deltas = {
        "a_tau_diff": abs(c_a_tau - py_a_tau),
        "m2_err": abs(c_m2 - py_k["m2"]),
        "phi4_err": abs(c_phi4 - py_k["phi4"]),
        "k_band_err": abs(c_k_band - py_k["k_band"]),
        "wilson_lo_err": abs(c_w_lo - py_w["lo"]),
        "wilson_hi_err": abs(c_w_hi - py_w["hi"]),
    }
    max_cont_err = max(deltas["m2_err"], deltas["phi4_err"], deltas["k_band_err"], deltas["wilson_lo_err"], deltas["wilson_hi_err"])
    return {
        "c99_available": True,
        "abi_version": int(lib.dri_ugm_abi_version()),
        "constitutional_mask": int(lib.dri_ugm_constitutional_mask()),
        "parity_ok": bool(deltas["a_tau_diff"] == 0 and max_cont_err <= 2.5e-3),
        "max_continuous_error": max_cont_err,
        "deltas": deltas,
        "c99": {
            "a_tau": c_a_tau,
            "m2": c_m2,
            "phi4": c_phi4,
            "k_band": c_k_band,
            "wilson_lo": c_w_lo,
            "wilson_hi": c_w_hi,
        },
        "python": {
            "a_tau": py_a_tau,
            "m2": py_k["m2"],
            "phi4": py_k["phi4"],
            "k_band": py_k["k_band"],
            "wilson_lo": py_w["lo"],
            "wilson_hi": py_w["hi"],
        },
    }


_CACHED_SYMPY_CERT: dict[str, Any] | None = None


def build_math_proof_certificate(
    events: Sequence[Mapping[str, Any]] | None = None,
    *,
    session_id: str = "live",
    run_sympy: bool = True,
) -> dict[str, Any]:
    """Build a deterministic SHA-384 sealed Math Proof Certificate (SymPy UGM-1..UGM-20 + C99 parity)."""
    global _CACHED_SYMPY_CERT
    sympy_report: dict[str, Any] | None = None
    if run_sympy:
        if _CACHED_SYMPY_CERT is None:
            try:
                import importlib.util
                from pathlib import Path

                proof_path = Path(__file__).resolve().parents[2] / "proofs" / "verify_uniform_graph_math_theorems.py"
                if proof_path.is_file():
                    spec = importlib.util.spec_from_file_location("_ugm_sympy_proofs", proof_path)
                    if spec and spec.loader:
                        mod = importlib.util.module_from_spec(spec)
                        spec.loader.exec_module(mod)
                        _CACHED_SYMPY_CERT = mod.run_all_proofs()
            except Exception as exc:
                sympy_report = {"all_proved": False, "n_theorems": 0, "n_proved": 0, "error": str(exc)}
        if sympy_report is None:
            sympy_report = _CACHED_SYMPY_CERT or {"all_proved": False, "n_theorems": 0, "n_proved": 0}

    c99_parity = c99_uniform_graph_math_parity([0.54, 0.24, 0.13, 0.06, 0.03], k=34, n=40)

    confs: list[float] = []
    outs: list[bool] = []
    for ev in (events or ()):
        if not isinstance(ev, Mapping) or not isinstance(ev.get("correct"), bool):
            continue
        p4 = ev.get("phi4") if ev.get("phi4") is not None else ev.get("phi_4")
        if isinstance(p4, (int, float)) and math.isfinite(float(p4)):
            v = float(p4)
            if v > 1.0:
                v /= 100.0
            confs.append(max(0.0, min(1.0, v)))
            outs.append(bool(ev["correct"]))

    live_stats: dict[str, Any] = {"n_graded": len(confs)}
    if len(confs) >= 4:
        mb = murphy_brier_decomposition(confs, outs, n_bins=8)
        dl = delong_auroc_ci(confs, outs)
        res_scores = [abs((1.0 if y else 0.0) - c) for c, y in zip(confs, outs)]
        sc = split_conformal_prediction(res_scores, alpha=0.10)
        eb = empirical_bernstein_confidence_sequence([1.0 if y else 0.0 for y in outs], lower=0.0, upper=1.0, alpha=0.05)
        live_stats.update({
            "ece": round(mb["ece"], 6),
            "brier_raw": round(mb["brier_raw"], 6),
            "murphy_binned_residual": mb["murphy_binned_residual"],
            "delong_auroc": round(dl["auroc"], 6) if dl["valid"] else None,
            "delong_ci95": [round(dl["ci_lo"], 4), round(dl["ci_hi"], 4)] if dl["valid"] else None,
            "conformal_q90": round(sc["q_hat"], 6) if not sc["infinite_set"] else None,
            "eb_acc_ci95": [round(eb["final_eb_ci"][0], 4), round(eb["final_eb_ci"][1], 4)],
            "eb_vs_hoeffding_ratio": round(eb["width_ratio_eb_vs_hoeffding"], 4),
        })

    cert: dict[str, Any] = {
        "contract": UNIFORM_GRAPH_MATH_CONTRACT,
        "session_id": str(session_id or "live"),
        "sympy": {
            "all_proved": bool((sympy_report or {}).get("all_proved", False)),
            "n_theorems": int((sympy_report or {}).get("n_theorems", 0)),
            "n_proved": int((sympy_report or {}).get("n_proved", 0)),
            "sympy_version": str((sympy_report or {}).get("sympy_version") or "unavailable"),
            "receipt_sha384": str((sympy_report or {}).get("receipt_sha384") or ""),
            "theorems": list((sympy_report or {}).get("theorems") or ()),
        },
        "c99_fixed_point_parity": c99_parity,
        "live_session_math": live_stats,
        "constitutional": dict(CONSTITUTIONAL_FLAGS),
    }
    cert["certificate_sha384"] = canonical_sha384(cert)
    return cert
