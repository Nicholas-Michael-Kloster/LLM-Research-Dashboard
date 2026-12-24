"""Handbook of Differential Entropy (9781466583177) Operators for Operational Metacognition.

Pure Python 3 standard-library implementation with zero third-party dependencies.
Implements:
  - Continuous Layer-Cake Superlevel Integral recovering differential entropy h(X)
  - Vasicek m-spacing finite-sample differential entropy estimator (Ch. 6.1)
  - Chapter 5 Scale-Invariant Gaussian Entropy-Variance Efficiency eta_Gauss in (0, 1]
  - Section 4.17 / Appendix 7.4 Mixed-Gaussian Bimodality Excess L(alpha) in [0, 1] bits
  - Section 6.2 Gaussian Mutual Information I(X; Y)
  - Section 6.3 Eq. (6.53) Linearized Time-Delayed Transfer Entropy (TDTE)
  - Section 6.3.2.1 Method of Surrogate Data exact-valid (count+1)/(M+1) coupling test

Constitutional Axiom:
  measurement != evidence != belief update != action
"""
from __future__ import annotations

import math
import random
from typing import Any, Sequence

from .engine import _validate_finite

_SQRT_2PI_E = math.sqrt(2.0 * math.pi * math.e)
_LN2 = math.log(2.0)


def continuous_layer_cake_entropy(
    superlevel_measure_fn: Any,
    p_max: float,
    *,
    n_grid: int = 4000,
) -> dict[str, float]:
    """Evaluate h(X) = -int_0^{p_max} (1 + ln(tau)) A_tau^{cont}(p) d(tau) via log-spaced quadrature.

    Uses change of variable tau = p_max * exp(-t) so the integrable log singularity at tau -> 0+
    maps smoothly onto t in (0, T_max).
    """
    pm = _validate_finite(p_max, "p_max")
    if pm <= 0.0 or n_grid < 100:
        raise ValueError("Require p_max > 0 and n_grid >= 100")

    t_max = 28.0
    dt = t_max / n_grid
    total = 0.0
    for i in range(n_grid):
        t = (i + 0.5) * dt
        tau = pm * math.exp(-t)
        a_tau = float(superlevel_measure_fn(tau))
        if a_tau < 0.0:
            raise ValueError("Superlevel measure A_tau(p) must be non-negative")
        # d(tau) = -p_max * exp(-t) dt = -tau dt
        total += -(1.0 + math.log(tau)) * a_tau * tau * dt

    return {
        "h_nats": round(total, 6),
        "h_bits": round(total / _LN2, 6),
        "typical_set_volume_nats": round(math.exp(min(700.0, total)), 6),
    }


def differential_entropy_vasicek(
    values: Sequence[float],
    *,
    m: int | None = None,
    jitter_eps: float = 0.0,
    seed: int = 20261222,
) -> dict[str, Any]:
    """Vasicek (1976) / Handbook Ch. 6.1 order-statistic m-spacing differential entropy estimator.

    Returns estimated h(X) in nats and bits, typical-set volume exp(h(X)), sample std,
    and Chapter 5 scale-invariant Gaussian Entropy-Variance Efficiency eta_Gauss in (0, 1].
    """
    n = len(values)
    if n < 8:
        raise ValueError("Require at least 8 samples for Vasicek differential entropy estimation")
    vals = [_validate_finite(v, "v") for v in values]
    if jitter_eps > 0.0:
        rng = random.Random(seed)
        vals = [v + rng.uniform(-jitter_eps, jitter_eps) for v in vals]

    xs = sorted(vals)
    m_use = m if m is not None else max(1, min(n // 2 - 1, int(round(math.sqrt(n)))))
    if not (1 <= m_use < n // 2):
        raise ValueError(f"Spacing m must satisfy 1 <= m < n/2 (got m={m_use}, n={n})")

    mean_x = math.fsum(xs) / n
    var_x = math.fsum((x - mean_x) ** 2 for x in xs) / max(1, n - 1)
    std_x = math.sqrt(max(0.0, var_x))

    # Vasicek spacing estimator with boundary clamping X_{(1)} / X_{(n)}
    # and tiny tie floor to avoid log(0) on discrete ties (tracks tie fraction transparently)
    min_pos_span = min((xs[i + 1] - xs[i] for i in range(n - 1) if xs[i + 1] > xs[i]), default=1e-9)
    tie_floor = max(1e-12, 0.25 * min_pos_span)
    zero_spans = 0
    terms = []
    for i in range(n):
        lo = max(0, i - m_use)
        hi = min(n - 1, i + m_use)
        span = xs[hi] - xs[lo]
        if span <= 1e-15:
            zero_spans += 1
            span = tie_floor
        terms.append(math.log((n / (2.0 * m_use)) * span))

    h_nats = math.fsum(terms) / n
    h_bits = h_nats / _LN2
    v_typ = math.exp(min(700.0, max(-700.0, h_nats)))
    h_gauss_nats = (0.5 * math.log(2.0 * math.pi * math.e * var_x)) if var_x > 1e-18 else float("-inf")
    eta_gauss = (v_typ / (std_x * _SQRT_2PI_E)) if std_x > 1e-12 else 0.0
    negentropy_nats = max(0.0, h_gauss_nats - h_nats) if math.isfinite(h_gauss_nats) else 0.0

    return {
        "n": n,
        "m_spacing": m_use,
        "h_nats": round(h_nats, 6),
        "h_bits": round(h_bits, 6),
        "typical_set_volume": round(v_typ, 6),
        "sample_mean": round(mean_x, 6),
        "sample_std": round(std_x, 6),
        "gaussian_max_h_nats": round(h_gauss_nats, 6) if math.isfinite(h_gauss_nats) else None,
        "negentropy_nats": round(negentropy_nats, 6),
        "eta_gauss_efficiency": round(min(1.0, max(0.0, eta_gauss)), 6),
        "zero_span_fraction": round(zero_spans / n, 4),
    }


def mixed_gaussian_bimodality_L(
    alpha: float,
    *,
    n_grid: int = 800,
) -> dict[str, float]:
    """Section 4.17 / Appendix 7.4 exact Mixed-Gaussian excess entropy L(alpha) in [0, 1] bits.

    For symmetric two-component Gaussian mixture 0.5*N(-mu, sigma^2) + 0.5*N(+mu, sigma^2)
    with separation alpha = |mu| / sigma:
      h_MG = 0.5 * log2(2*pi*e*sigma^2) + L(alpha)
      L(alpha) = 1 - E_{Z ~ N(0,1)}[ log2(1 + exp(-2*alpha*(alpha + Z))) ]
    Also returns Chapter 5 variance-normalized efficiency eta_Gauss = 2^{L(alpha)} / sqrt(1 + alpha^2).
    """
    a = abs(_validate_finite(alpha, "alpha"))
    if a == 0.0:
        return {
            "alpha": 0.0,
            "L_bits": 0.0,
            "L_nats": 0.0,
            "eta_gauss_efficiency": 1.0,
            "bimodal_regime": "unimodal_collapsed",
        }

    z_max = 9.0
    dz = (2.0 * z_max) / n_grid
    inv_sqrt_2pi = 1.0 / math.sqrt(2.0 * math.pi)
    expect = 0.0
    for i in range(n_grid):
        z = -z_max + (i + 0.5) * dz
        pdf = inv_sqrt_2pi * math.exp(-0.5 * z * z)
        arg = -2.0 * a * (a + z)
        if arg > 50.0:
            log2_term = arg / _LN2
        elif arg < -50.0:
            log2_term = math.exp(arg) / _LN2
        else:
            log2_term = math.log1p(math.exp(arg)) / _LN2
        expect += pdf * log2_term * dz

    l_bits = min(1.0, max(0.0, 1.0 - expect))
    eta = (2.0**l_bits) / math.sqrt(1.0 + a * a)
    regime = "unimodal_collapsed" if l_bits < 0.15 else ("transitional_shoulder" if l_bits < 0.85 else "separated_bimodal")
    return {
        "alpha": round(a, 6),
        "L_bits": round(l_bits, 6),
        "L_nats": round(l_bits * _LN2, 6),
        "eta_gauss_efficiency": round(eta, 6),
        "bimodal_regime": regime,
    }


def _pearson_corr(xs: Sequence[float], ys: Sequence[float]) -> float:
    n = len(xs)
    if n < 2 or len(ys) != n:
        return 0.0
    mx = math.fsum(xs) / n
    my = math.fsum(ys) / n
    dx = [x - mx for x in xs]
    dy = [y - my for y in ys]
    vx = math.fsum(a * a for a in dx)
    vy = math.fsum(b * b for b in dy)
    if vx <= 1e-18 or vy <= 1e-18:
        return 0.0
    r = math.fsum(a * b for a, b in zip(dx, dy)) / math.sqrt(vx * vy)
    return max(-0.999999, min(0.999999, r))


def gaussian_mutual_information(xs: Sequence[float], ys: Sequence[float]) -> dict[str, float]:
    """Section 6.2 / Example 7 exact Gaussian Mutual Information I(X; Y) = -0.5 * log2(1 - rho^2)."""
    if len(xs) < 3 or len(ys) != len(xs):
        raise ValueError("Require equal-length sequences with n >= 3")
    rho = _pearson_corr([_validate_finite(x, "x") for x in xs], [_validate_finite(y, "y") for y in ys])
    mi_bits = max(0.0, -0.5 * math.log(max(1e-15, 1.0 - rho * rho), 2.0))
    return {
        "n": len(xs),
        "pearson_rho": round(rho, 6),
        "mi_bits": round(mi_bits, 6),
        "mi_nats": round(mi_bits * _LN2, 6),
    }


def gaussian_tdte_eq653(
    source_j: Sequence[float],
    target_i: Sequence[float],
    *,
    lag: int = 1,
) -> dict[str, float]:
    """Section 6.3 Eq. (6.53) Linearized Time-Delayed Transfer Entropy TE_{j -> i}(lag).

    Measures directed information flow from source_j(t) to target_i(t + lag) beyond
    target_i(t)'s own first-order Markov autocorrelation r_ii.
    Guaranteed TE >= 0 via SymPy-verified identity num - den == (r_lag - r_ii * r_tau)^2.
    """
    n = len(source_j)
    if n < lag + 4 or len(target_i) != n or lag < 1:
        raise ValueError("Require equal-length series with n >= lag + 4 and lag >= 1")
    xj = [_validate_finite(v, "xj") for v in source_j]
    xi = [_validate_finite(v, "xi") for v in target_i]

    # Align windows: xi_prev = xi[t], xi_next = xi[t + lag], xj_prev = xj[t]
    xi_prev = xi[:-lag]
    xi_next = xi[lag:]
    xj_prev = xj[:-lag]

    r_ii = _pearson_corr(xi_prev, xi_next)
    r_tau = _pearson_corr(xi_prev, xj_prev)
    r_lag = _pearson_corr(xi_next, xj_prev)

    num = (1.0 - r_ii * r_ii) * (1.0 - r_tau * r_tau)
    den = 1.0 - r_tau * r_tau - r_lag * r_lag - r_ii * r_ii + 2.0 * r_ii * r_tau * r_lag
    den = max(1e-15, den)
    ratio = max(1.0, num / den)
    te_bits = 0.5 * math.log(ratio, 2.0)

    return {
        "n_aligned": len(xi_prev),
        "lag": lag,
        "rho_ii": round(r_ii, 6),
        "rho_ij_sync": round(r_tau, 6),
        "rho_ij_lag": round(r_lag, 6),
        "te_bits": round(te_bits, 6),
        "te_nats": round(te_bits * _LN2, 6),
    }


def surrogate_transfer_entropy_test(
    source_j: Sequence[float],
    target_i: Sequence[float],
    *,
    lag: int = 1,
    n_surrogates: int = 1000,
    seed: int = 20261222,
) -> dict[str, Any]:
    """Section 6.3.2.1 Method of Surrogate Data + Chihara-Hesterberg (count+1)/(M+1) TE significance test.

    Circularly time-shifts source_j (preserving source autocorrelation while destroying true
    cross-series causal alignment) to test H0: zero directed information transfer j -> i.
    """
    obs = gaussian_tdte_eq653(source_j, target_i, lag=lag)
    n = len(source_j)
    if n_surrogates < 50:
        raise ValueError("Require n_surrogates >= 50")

    xj = list(source_j)
    xi = list(target_i)
    rng = random.Random(seed)
    surr_vals: list[float] = []
    ge_count = 0
    obs_te = obs["te_bits"]

    # Exclude trivial shift 0; draw circular shifts in [1, n - 1]
    for _ in range(n_surrogates):
        shift = rng.randrange(1, n)
        xj_shift = xj[shift:] + xj[:shift]
        te_s = gaussian_tdte_eq653(xj_shift, xi, lag=lag)["te_bits"]
        surr_vals.append(te_s)
        if te_s >= obs_te - 1e-12:
            ge_count += 1

    surr_vals.sort()
    p_val = (ge_count + 1) / (n_surrogates + 1)
    p95_null = surr_vals[min(n_surrogates - 1, int(math.floor(0.95 * n_surrogates)))]
    return {
        **obs,
        "n_surrogates": n_surrogates,
        "surrogate_null_mean_bits": round(math.fsum(surr_vals) / n_surrogates, 6),
        "surrogate_null_p95_bits": round(p95_null, 6),
        "p_value_add_one": round(p_val, 6),
        "directed_coupling_detected": bool(p_val < 0.05),
    }
