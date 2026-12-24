"""Scientific Evaluation, Held-Out Calibration (Venn-Abers & Platt/Temp), and Statistical Significance.

Pure Python 3 standard-library implementation with zero required third-party dependencies.
Implements:
  - Strictly proper scoring rules: Brier Score, Negative Log-Likelihood (NLL)
  - Calibration diagnostics: ECE, MCE, and full reliability diagram bin tables
  - Selective prediction ranking: AURC, Oracle AURC, and Excess AURC (E-AURC)
  - Exact Pool-Adjacent-Violators Algorithm (PAVA) isotonic regression
  - Vovk & Petej Inductive Venn-Abers Predictor (IVAP): calibrated [p0, p1], p_VA, epistemic width
  - Held-out Platt / Temperature logistic calibration over gauge-quotiented log-odds
  - Leak-free K-fold out-of-fold blind calibration evaluator
  - Exact two-sided binomial McNemar's paired test and continuity-corrected chi-squared
  - Deterministic percentile bootstrap 95% confidence intervals and paired difference tests

Constitutional Axiom:
  measurement != evidence != belief update != action
"""
from __future__ import annotations

import math
import random
from typing import Any, Callable, Sequence

from .engine import _validate_finite


def _clamp_prob(p: float, eps: float = 1e-12) -> float:
    return min(1.0 - eps, max(eps, _validate_finite(p, "prob")))


def brier_score(probs: Sequence[float], labels: Sequence[int]) -> float:
    """Strictly proper quadratic Brier score (1/n) sum (p_i - y_i)^2."""
    n = len(probs)
    if n == 0 or len(labels) != n:
        raise ValueError("probs and labels must be non-empty and equal length")
    return math.fsum((_validate_finite(p, "p") - float(y)) ** 2 for p, y in zip(probs, labels)) / n


def negative_log_likelihood(probs: Sequence[float], labels: Sequence[int], eps: float = 1e-12) -> float:
    """Strictly proper binary Negative Log-Likelihood (cross-entropy loss)."""
    n = len(probs)
    if n == 0 or len(labels) != n:
        raise ValueError("probs and labels must be non-empty and equal length")
    total = 0.0
    for p, y in zip(probs, labels):
        pc = _clamp_prob(p, eps=eps)
        total += -(math.log(pc) if y else math.log(1.0 - pc))
    return total / n


def expected_calibration_error(
    probs: Sequence[float],
    labels: Sequence[int],
    *,
    n_bins: int = 10,
) -> dict[str, Any]:
    """Compute ECE, MCE, and per-bin reliability diagram table."""
    n = len(probs)
    if n == 0 or len(labels) != n or n_bins < 1:
        raise ValueError("Require non-empty equal-length probs/labels and n_bins >= 1")
    ps = [_validate_finite(p, "p") for p in probs]
    ys = [int(y) for y in labels]
    ece = 0.0
    mce = 0.0
    bins_out: list[dict[str, Any]] = []
    for b in range(n_bins):
        lo = b / n_bins
        hi = (b + 1) / n_bins
        idxs = [
            i for i, p in enumerate(ps)
            if (p >= lo and (p <= hi if b == n_bins - 1 else p < hi))
        ]
        if not idxs:
            bins_out.append({
                "bin_lo": round(lo, 4),
                "bin_hi": round(hi, 4),
                "count": 0,
                "mean_conf": None,
                "empirical_acc": None,
                "abs_gap": None,
            })
            continue
        mc = math.fsum(ps[i] for i in idxs) / len(idxs)
        ea = math.fsum(ys[i] for i in idxs) / len(idxs)
        gap = abs(ea - mc)
        ece += (len(idxs) / n) * gap
        if gap > mce:
            mce = gap
        bins_out.append({
            "bin_lo": round(lo, 4),
            "bin_hi": round(hi, 4),
            "count": len(idxs),
            "mean_conf": round(mc, 6),
            "empirical_acc": round(ea, 6),
            "abs_gap": round(gap, 6),
        })
    return {
        "ece": round(ece, 6),
        "mce": round(mce, 6),
        "n_bins": n_bins,
        "reliability_bins": bins_out,
    }


def aurc_and_excess_aurc(confidences: Sequence[float], errors: Sequence[int]) -> dict[str, float]:
    """Compute AURC, Oracle AURC, and Excess AURC (E-AURC = AURC - Oracle AURC).

    Separates base model capability (oracle_aurc) from uncertainty ranking quality (e_aurc).
    """
    n = len(confidences)
    if n == 0 or len(errors) != n:
        raise ValueError("confidences and errors must be non-empty and equal length")
    paired = sorted(
        zip((_validate_finite(c, "conf") for c in confidences), (int(e) for e in errors)),
        key=lambda t: (-t[0], t[1]),
    )
    cum_err = 0
    risks = []
    for idx, (_, err) in enumerate(paired, 1):
        cum_err += err
        risks.append(cum_err / idx)
    aurc = math.fsum(risks) / n

    # Exact oracle ordering puts all 0-error items first, all 1-error items last
    n_err = sum(int(e) for e in errors)
    n_ok = n - n_err
    oracle_risks = [0.0] * n_ok + [(k - n_ok) / k for k in range(n_ok + 1, n + 1)]
    oracle_aurc = math.fsum(oracle_risks) / n
    e_aurc = max(0.0, aurc - oracle_aurc)
    return {
        "aurc": round(aurc, 6),
        "oracle_aurc": round(oracle_aurc, 6),
        "e_aurc": round(e_aurc, 6),
        "overall_error_rate": round(n_err / n, 6),
    }


def isotonic_pava_fit(scores: Sequence[float], labels: Sequence[float]) -> list[tuple[float, float, float]]:
    """Exact Pool-Adjacent-Violators Algorithm (PAVA) for non-decreasing isotonic regression.

    Returns a sorted list of blocks: (x_min, x_max, y_hat).
    """
    n = len(scores)
    if n == 0 or len(labels) != n:
        raise ValueError("scores and labels must be non-empty and equal length")
    pts = sorted(zip((_validate_finite(s, "s") for s in scores), (_validate_finite(y, "y") for y in labels)), key=lambda t: t[0])

    # Group identical x values first so ties receive identical isotonic level
    grouped: list[list[float]] = []  # [x_min, x_max, sum_y, weight]
    for x, y in pts:
        if grouped and grouped[-1][1] == x:
            grouped[-1][2] += y
            grouped[-1][3] += 1.0
        else:
            grouped.append([x, x, y, 1.0])

    # Pool adjacent violators until block means are monotonically non-decreasing
    blocks: list[list[float]] = []
    for blk in grouped:
        blocks.append(blk)
        while len(blocks) >= 2:
            prev = blocks[-2]
            curr = blocks[-1]
            if (prev[2] / prev[3]) > (curr[2] / curr[3]):
                prev[1] = curr[1]
                prev[2] += curr[2]
                prev[3] += curr[3]
                blocks.pop()
            else:
                break

    return [(b[0], b[1], b[2] / b[3]) for b in blocks]


def _pava_eval(blocks: Sequence[tuple[float, float, float]], x: float) -> float:
    """Evaluate fitted PAVA step function at score x (linear interpolation between blocks)."""
    if x <= blocks[0][1]:
        return blocks[0][2]
    if x >= blocks[-1][0]:
        return blocks[-1][2]
    for i in range(len(blocks)):
        lo, hi, val = blocks[i]
        if lo <= x <= hi:
            return val
        if i + 1 < len(blocks) and hi < x < blocks[i + 1][0]:
            # Midpoint/linear interpolation between adjacent blocks
            x0, x1 = hi, blocks[i + 1][0]
            y0, y1 = val, blocks[i + 1][2]
            return y0 + (y1 - y0) * ((x - x0) / (x1 - x0))
    return blocks[-1][2]


def venn_abers_predict(
    cal_scores: Sequence[float],
    cal_labels: Sequence[int],
    test_score: float,
) -> dict[str, float]:
    """Vovk & Petej Inductive Venn-Abers Predictor (IVAP) with finite-sample calibration guarantee.

    Fits two exact PAVA isotonic curves appending (test_score, 0) -> p0 and (test_score, 1) -> p1.
    Returns [p0, p1], minimax point probability p_va = p1 / (1 - p0 + p1), and width p1 - p0.
    """
    s_test = _validate_finite(test_score, "test_score")
    cs = [_validate_finite(s, "s") for s in cal_scores]
    cy = [float(int(y)) for y in cal_labels]
    if len(cs) == 0 or len(cs) != len(cy):
        raise ValueError("cal_scores and cal_labels must be non-empty and equal length")

    b0 = isotonic_pava_fit(cs + [s_test], cy + [0.0])
    b1 = isotonic_pava_fit(cs + [s_test], cy + [1.0])
    p0 = _pava_eval(b0, s_test)
    p1 = _pava_eval(b1, s_test)
    if p0 > p1:
        p0, p1 = p1, p0
    denom = 1.0 - p0 + p1
    p_va = (p1 / denom) if denom > 0.0 else 0.5
    return {
        "p0": round(p0, 6),
        "p1": round(p1, 6),
        "p_va": round(p_va, 6),
        "epistemic_width": round(max(0.0, p1 - p0), 6),
    }


def _logit(p: float, eps: float = 1e-6) -> float:
    pc = _clamp_prob(p, eps=eps)
    return math.log(pc / (1.0 - pc))


def _sigmoid(z: float) -> float:
    if z >= 0.0:
        return 1.0 / (1.0 + math.exp(-z))
    ez = math.exp(z)
    return ez / (1.0 + ez)


def platt_temperature_fit(
    cal_probs: Sequence[float],
    cal_labels: Sequence[int],
    *,
    l2_reg: float = 1e-3,
    max_iter: int = 80,
) -> dict[str, float]:
    """Fit held-out Platt / Temperature logistic calibration sigma(a * logit(p) + b) via Newton-Raphson."""
    n = len(cal_probs)
    if n < 2 or len(cal_labels) != n:
        raise ValueError("Require >= 2 equal-length calibration probs and labels")
    xs = [_logit(p) for p in cal_probs]
    ys = [float(int(y)) for y in cal_labels]

    a, b = 1.0, 0.0
    for _ in range(max_iter):
        g_a = l2_reg * (a - 1.0)
        g_b = l2_reg * b
        h_aa = l2_reg
        h_ab = 0.0
        h_bb = l2_reg
        for x, y in zip(xs, ys):
            q = _sigmoid(a * x + b)
            diff = q - y
            w = max(1e-9, q * (1.0 - q))
            g_a += diff * x / n
            g_b += diff / n
            h_aa += w * x * x / n
            h_ab += w * x / n
            h_bb += w / n
        det = h_aa * h_bb - h_ab * h_ab
        if abs(det) < 1e-15:
            break
        da = -(h_bb * g_a - h_ab * g_b) / det
        db = -(-h_ab * g_a + h_aa * g_b) / det
        # Backtracking line search on regularized NLL
        cur_loss = (
            math.fsum(
                -(math.log(_clamp_prob(_sigmoid(a * x + b))) if y else math.log(_clamp_prob(1.0 - _sigmoid(a * x + b))))
                for x, y in zip(xs, ys)
            )
            / n
            + 0.5 * l2_reg * ((a - 1.0) ** 2 + b * b)
        )
        step = 1.0
        while step > 1e-6:
            na, nb = a + step * da, b + step * db
            new_loss = (
                math.fsum(
                    -(math.log(_clamp_prob(_sigmoid(na * x + nb))) if y else math.log(_clamp_prob(1.0 - _sigmoid(na * x + nb))))
                    for x, y in zip(xs, ys)
                )
                / n
                + 0.5 * l2_reg * ((na - 1.0) ** 2 + nb * nb)
            )
            if new_loss <= cur_loss + 1e-12:
                a, b = na, nb
                break
            step *= 0.5
        if max(abs(step * da), abs(step * db)) < 1e-9:
            break

    inv_temp = max(1e-6, a)
    return {
        "slope_a": round(a, 6),
        "intercept_b": round(b, 6),
        "effective_temperature": round(1.0 / inv_temp, 6) if a > 0 else float("inf"),
    }


def platt_temperature_apply(probs: Sequence[float], slope_a: float, intercept_b: float) -> list[float]:
    """Apply fitted Platt / Temperature scaling sigma(a * logit(p) + b) to blind test probabilities."""
    return [_sigmoid(slope_a * _logit(p) + intercept_b) for p in probs]


def kfold_out_of_fold_calibrate(
    raw_probs: Sequence[float],
    labels: Sequence[int],
    *,
    method: str = "venn_abers",
    n_folds: int = 5,
    seed: int = 20261222,
) -> dict[str, Any]:
    """Strict leak-free K-fold out-of-fold blind probability calibration.

    Every prediction p_cal[i] is generated strictly from a calibrator trained on the
    other K - 1 folds without ever accessing label[i].
    """
    n = len(raw_probs)
    if n < n_folds or len(labels) != n or n_folds < 2:
        raise ValueError("Require len(raw_probs) == len(labels) >= n_folds >= 2")
    idxs = list(range(n))
    rng = random.Random(seed)
    rng.shuffle(idxs)
    folds = [idxs[f::n_folds] for f in range(n_folds)]

    cal_out = [0.0] * n
    widths: list[float] = []
    for f in range(n_folds):
        test_set = set(folds[f])
        train_idx = [i for i in range(n) if i not in test_set]
        tr_p = [raw_probs[i] for i in train_idx]
        tr_y = [labels[i] for i in train_idx]

        if method == "venn_abers":
            for ti in folds[f]:
                va = venn_abers_predict(tr_p, tr_y, raw_probs[ti])
                cal_out[ti] = va["p_va"]
                widths.append(va["epistemic_width"])
        elif method == "platt":
            fit = platt_temperature_fit(tr_p, tr_y)
            preds = platt_temperature_apply([raw_probs[ti] for ti in folds[f]], fit["slope_a"], fit["intercept_b"])
            for ti, pv in zip(folds[f], preds):
                cal_out[ti] = pv
        else:
            raise ValueError(f"Unsupported calibration method: {method!r}")

    raw_ece = expected_calibration_error(raw_probs, labels)
    cal_ece = expected_calibration_error(cal_out, labels)
    return {
        "method": method,
        "n_folds": n_folds,
        "leak_free_out_of_fold": True,
        "raw_ece": raw_ece["ece"],
        "calibrated_ece": cal_ece["ece"],
        "ece_reduction_pct": round(100.0 * (raw_ece["ece"] - cal_ece["ece"]) / max(raw_ece["ece"], 1e-12), 2),
        "raw_brier": round(brier_score(raw_probs, labels), 6),
        "calibrated_brier": round(brier_score(cal_out, labels), 6),
        "raw_nll": round(negative_log_likelihood(raw_probs, labels), 6),
        "calibrated_nll": round(negative_log_likelihood(cal_out, labels), 6),
        "mean_va_epistemic_width": round(math.fsum(widths) / len(widths), 6) if widths else None,
        "calibrated_probs": [round(x, 6) for x in cal_out],
        "reliability_bins": cal_ece["reliability_bins"],
    }


def mcnemar_exact_test(correct_a: Sequence[int], correct_b: Sequence[int]) -> dict[str, Any]:
    """Exact two-sided binomial McNemar's paired test + continuity-corrected chi-squared."""
    n = len(correct_a)
    if n == 0 or len(correct_b) != n:
        raise ValueError("correct_a and correct_b must be non-empty and equal length")
    n11 = n10 = n01 = n00 = 0
    for a, b in zip(correct_a, correct_b):
        ia, ib = int(bool(a)), int(bool(b))
        if ia == 1 and ib == 1:
            n11 += 1
        elif ia == 1 and ib == 0:
            n10 += 1
        elif ia == 0 and ib == 1:
            n01 += 1
        else:
            n00 += 1
    m = n10 + n01
    if m == 0:
        p_exact = 1.0
        chi2 = 0.0
    else:
        k = min(n10, n01)
        # Exact two-sided binomial sum 2 * sum_{j=0}^k C(m, j) * 0.5^m
        tail = math.fsum(math.comb(m, j) for j in range(k + 1)) * (0.5**m)
        p_exact = min(1.0, 2.0 * tail)
        chi2 = ((abs(n10 - n01) - 1.0) ** 2) / m if abs(n10 - n01) >= 1 else 0.0
    return {
        "n_total": n,
        "n11_both_right": n11,
        "n00_both_wrong": n00,
        "n10_only_a_right": n10,
        "n01_only_b_right": n01,
        "discordant_pairs": m,
        "p_value_exact_two_sided": round(p_exact, 8),
        "chi2_continuity_corrected": round(chi2, 6),
        "significant_at_005": bool(p_exact < 0.05),
        "b_better_than_a": bool(n01 > n10),
    }


def bootstrap_ci(
    items: Sequence[Any],
    metric_fn: Callable[[list[Any]], float],
    *,
    n_boot: int = 2000,
    alpha: float = 0.05,
    seed: int = 20261222,
) -> dict[str, float]:
    """Deterministic percentile bootstrap confidence interval for any scalar statistic."""
    n = len(items)
    if n < 2 or n_boot < 50 or not (0.0 < alpha < 1.0):
        raise ValueError("Require len(items) >= 2, n_boot >= 50, and 0 < alpha < 1")
    point = float(metric_fn(list(items)))
    rng = random.Random(seed)
    boots = []
    for _ in range(n_boot):
        sample = [items[rng.randrange(n)] for _ in range(n)]
        boots.append(float(metric_fn(sample)))
    boots.sort()
    lo_idx = max(0, int(math.floor((alpha / 2.0) * n_boot)))
    hi_idx = min(n_boot - 1, int(math.ceil((1.0 - alpha / 2.0) * n_boot)) - 1)
    se = math.sqrt(math.fsum((x - point) ** 2 for x in boots) / max(1, n_boot - 1))
    return {
        "point": round(point, 6),
        "ci_low": round(boots[lo_idx], 6),
        "ci_high": round(boots[hi_idx], 6),
        "std_err": round(se, 6),
        "alpha": alpha,
        "n_boot": n_boot,
    }


def paired_bootstrap_diff_test(
    paired_items: Sequence[tuple[Any, Any]],
    metric_fn: Callable[[list[Any]], float],
    *,
    n_boot: int = 2000,
    alpha: float = 0.05,
    seed: int = 20261222,
) -> dict[str, Any]:
    """Paired bootstrap CI and two-sided p-value on delta = metric(B) - metric(A)."""
    n = len(paired_items)
    if n < 2 or n_boot < 50:
        raise ValueError("Require len(paired_items) >= 2 and n_boot >= 50")
    a_all = [p[0] for p in paired_items]
    b_all = [p[1] for p in paired_items]
    delta_obs = float(metric_fn(b_all)) - float(metric_fn(a_all))
    rng = random.Random(seed)
    deltas = []
    ge_zero = 0
    le_zero = 0
    for _ in range(n_boot):
        idxs = [rng.randrange(n) for _ in range(n)]
        da = [a_all[i] for i in idxs]
        db = [b_all[i] for i in idxs]
        d = float(metric_fn(db)) - float(metric_fn(da))
        deltas.append(d)
        if d >= 0.0:
            ge_zero += 1
        if d <= 0.0:
            le_zero += 1
    deltas.sort()
    lo_idx = max(0, int(math.floor((alpha / 2.0) * n_boot)))
    hi_idx = min(n_boot - 1, int(math.ceil((1.0 - alpha / 2.0) * n_boot)) - 1)
    # Two-sided bootstrap p-value from zero-crossing mass
    p_two = min(1.0, 2.0 * min(ge_zero, le_zero) / n_boot)
    return {
        "delta_b_minus_a": round(delta_obs, 6),
        "ci_low": round(deltas[lo_idx], 6),
        "ci_high": round(deltas[hi_idx], 6),
        "p_value_two_sided": round(p_two, 6),
        "significant_at_005": bool(deltas[lo_idx] > 0.0 or deltas[hi_idx] < 0.0),
        "n_boot": n_boot,
    }


# ---------------------------------------------------------------------------
# v1.3.0 Statistical Rigor (Clopper-Pearson, BH/Holm FDR, BCa Bootstrap,
#        Murphy Brier Decomposition, Geifman-El-Yaniv SGR, Venn-Abers p0 Gate)
# ---------------------------------------------------------------------------

def _binomial_cdf_le(k: int, n: int, p: float) -> float:
    """Exact P(Bin(n, p) <= k) in log-space to avoid overflow for large n."""
    if k < 0:
        return 0.0
    if k >= n:
        return 1.0
    if p <= 0.0:
        return 1.0
    if p >= 1.0:
        return 0.0
    lp = math.log(p)
    lq = math.log(1.0 - p)
    lgamma_n1 = math.lgamma(n + 1)
    terms = []
    for j in range(k + 1):
        log_pmf = lgamma_n1 - math.lgamma(j + 1) - math.lgamma(n - j + 1) + j * lp + (n - j) * lq
        if log_pmf > -740.0:
            terms.append(math.exp(log_pmf))
    return min(1.0, math.fsum(terms))


def _binomial_sf_ge(k: int, n: int, p: float) -> float:
    """Exact P(Bin(n, p) >= k)."""
    if k <= 0:
        return 1.0
    if k > n:
        return 0.0
    return min(1.0, max(0.0, 1.0 - _binomial_cdf_le(k - 1, n, p)))


def clopper_pearson_binomial_ci(
    k_events: int,
    n_trials: int,
    *,
    alpha: float = 0.05,
) -> dict[str, Any]:
    """Exact finite-sample Clopper-Pearson binomial confidence interval (two-sided + one-sided upper).

    Eliminates the degenerate [0, 0] percentile bootstrap artifact when k_events == 0.
    """
    if n_trials < 1 or not (0 <= k_events <= n_trials) or not (0.0 < alpha < 1.0):
        raise ValueError("Require n_trials >= 1, 0 <= k_events <= n_trials, and 0 < alpha < 1")

    # Two-sided lower bound: P(Bin(n, p_lo) >= k) = alpha / 2
    if k_events == 0:
        p_lo = 0.0
    else:
        lo, hi = 0.0, 1.0
        for _ in range(80):
            mid = 0.5 * (lo + hi)
            if _binomial_sf_ge(k_events, n_trials, mid) < alpha / 2.0:
                lo = mid
            else:
                hi = mid
        p_lo = 0.5 * (lo + hi)

    # Two-sided upper bound: P(Bin(n, p_hi) <= k) = alpha / 2
    if k_events == n_trials:
        p_hi = 1.0
        p_hi_one = 1.0
    else:
        lo, hi = 0.0, 1.0
        for _ in range(80):
            mid = 0.5 * (lo + hi)
            if _binomial_cdf_le(k_events, n_trials, mid) > alpha / 2.0:
                lo = mid
            else:
                hi = mid
        p_hi = 0.5 * (lo + hi)

        # One-sided upper bound (Geifman-El-Yaniv Lemma 3.1): P(Bin(n, p) <= k) = alpha
        lo1, hi1 = 0.0, 1.0
        for _ in range(80):
            mid = 0.5 * (lo1 + hi1)
            if _binomial_cdf_le(k_events, n_trials, mid) > alpha:
                lo1 = mid
            else:
                hi1 = mid
        p_hi_one = 0.5 * (lo1 + hi1)

    return {
        "k_events": k_events,
        "n_trials": n_trials,
        "point_rate": round(k_events / n_trials, 6),
        "ci_low_two_sided": round(p_lo, 6),
        "ci_high_two_sided": round(p_hi, 6),
        "upper_bound_one_sided": round(p_hi_one, 6),
        "alpha": alpha,
    }


def multiple_testing_correction(
    p_values: dict[str, float],
    *,
    alpha: float = 0.05,
) -> dict[str, Any]:
    """Benjamini-Hochberg (FDR) and Holm-Bonferroni (FWER) multiple-testing adjustment."""
    if not p_values:
        raise ValueError("p_values must be non-empty")
    m = len(p_values)
    ordered = sorted(((k, _validate_finite(v, k)) for k, v in p_values.items()), key=lambda t: t[1])

    # Holm-Bonferroni step-down FWER adjustment
    holm_adj: dict[str, float] = {}
    running_max = 0.0
    for rank_idx, (k, pv) in enumerate(ordered):
        mult = m - rank_idx
        val = min(1.0, pv * mult)
        running_max = max(running_max, val)
        holm_adj[k] = round(running_max, 8)

    # Benjamini-Hochberg step-up FDR q-values
    bh_raw = [0.0] * m
    running_min = 1.0
    for i in range(m - 1, -1, -1):
        rank = i + 1
        val = min(1.0, ordered[i][1] * m / rank)
        running_min = min(running_min, val)
        bh_raw[i] = running_min
    bh_adj = {ordered[i][0]: round(bh_raw[i], 8) for i in range(m)}

    rows = []
    for k, pv in ordered:
        rows.append({
            "test": k,
            "raw_p": round(pv, 8),
            "bh_fdr_q": bh_adj[k],
            "survives_bh_fdr": bool(bh_adj[k] < alpha),
            "holm_fwer_p": holm_adj[k],
            "survives_holm_fwer": bool(holm_adj[k] < alpha),
        })
    return {
        "m_tests": m,
        "alpha": alpha,
        "bh_fdr_rejections": sum(1 for r in rows if r["survives_bh_fdr"]),
        "holm_fwer_rejections": sum(1 for r in rows if r["survives_holm_fwer"]),
        "results": rows,
    }


def brier_murphy_decomposition(
    probs: Sequence[float],
    labels: Sequence[int],
    *,
    n_bins: int = 10,
) -> dict[str, float]:
    """Gneiting & Raftery (2007) / Murphy (1973) exact Brier score decomposition.

    Brier_binned = Reliability (miscalibration) - Resolution (sharpness/discrimination) + Uncertainty (base variance).
    Verifies that calibration reduces Reliability without collapsing Resolution.
    """
    n = len(probs)
    if n == 0 or len(labels) != n or n_bins < 1:
        raise ValueError("Require non-empty equal-length probs/labels and n_bins >= 1")
    ps = [_validate_finite(p, "p") for p in probs]
    ys = [float(int(y)) for y in labels]
    y_bar = math.fsum(ys) / n
    uncertainty = y_bar * (1.0 - y_bar)

    reliability = 0.0
    resolution = 0.0
    within_bin_brier_terms = []
    for b in range(n_bins):
        lo = b / n_bins
        hi = (b + 1) / n_bins
        idxs = [i for i, p in enumerate(ps) if (p >= lo and (p <= hi if b == n_bins - 1 else p < hi))]
        if not idxs:
            continue
        nk = len(idxs)
        p_k = math.fsum(ps[i] for i in idxs) / nk
        o_k = math.fsum(ys[i] for i in idxs) / nk
        reliability += (nk / n) * ((p_k - o_k) ** 2)
        resolution += (nk / n) * ((o_k - y_bar) ** 2)
        for i in idxs:
            within_bin_brier_terms.append((p_k - ys[i]) ** 2)

    brier_binned = math.fsum(within_bin_brier_terms) / n
    brier_exact = brier_score(ps, [int(y) for y in ys])
    identity_residual = abs(brier_binned - (reliability - resolution + uncertainty))
    brier_skill_score = 1.0 - (brier_exact / uncertainty) if uncertainty > 1e-12 else 0.0
    return {
        "brier_exact": round(brier_exact, 6),
        "brier_binned": round(brier_binned, 6),
        "reliability": round(reliability, 6),
        "resolution": round(resolution, 6),
        "uncertainty": round(uncertainty, 6),
        "murphy_identity_residual": identity_residual,
        "brier_skill_score": round(brier_skill_score, 6),
    }


def geifman_el_yaniv_sgr_bound(
    confidences: Sequence[float],
    errors: Sequence[int],
    *,
    target_risk: float = 0.15,
    delta: float = 0.05,
) -> dict[str, Any]:
    """Geifman & El-Yaniv (2017, Algorithm 1: Selection with Guaranteed Risk / SGR).

    Finds the maximum empirical coverage k / n whose exact Clopper-Pearson upper
    selective-risk bound B*(r_hat, delta / ceil(log2(n)), k) is <= target_risk.
    """
    n = len(confidences)
    if n < 2 or len(errors) != n:
        raise ValueError("Require equal-length confidences and errors with n >= 2")
    if not (0.0 < target_risk < 1.0) or not (0.0 < delta < 1.0):
        raise ValueError("Require target_risk and delta strictly in (0, 1)")

    paired = sorted(
        zip((_validate_finite(c, "c") for c in confidences), (int(e) for e in errors)),
        key=lambda t: (-t[0], t[1]),
    )
    # Union-bound correction across binary-search threshold grid of size ceil(log2(n))
    n_grid = max(1, int(math.ceil(math.log2(n))))
    delta_adj = delta / n_grid

    best_k = 0
    best_bound = 1.0
    best_emp_risk = 1.0
    best_thresh = float("inf")

    cum_err = 0
    for k, (conf, err) in enumerate(paired, 1):
        cum_err += err
        cp = clopper_pearson_binomial_ci(cum_err, k, alpha=delta_adj)
        ub = cp["upper_bound_one_sided"]
        if ub <= target_risk:
            best_k = k
            best_bound = ub
            best_emp_risk = cum_err / k
            best_thresh = conf

    return {
        "target_risk": target_risk,
        "delta": delta,
        "delta_union_adjusted": round(delta_adj, 6),
        "guaranteed_feasible": bool(best_k > 0),
        "max_guaranteed_coverage": round(best_k / n, 6),
        "accepted_count": best_k,
        "n_total": n,
        "empirical_selective_risk": round(best_emp_risk, 6) if best_k > 0 else None,
        "clopper_pearson_upper_risk_bound": round(best_bound, 6) if best_k > 0 else None,
        "confidence_threshold": round(best_thresh, 6) if best_k > 0 else None,
    }


def _norm_cdf(z: float) -> float:
    return 0.5 * (1.0 + math.erf(z / math.sqrt(2.0)))


def _norm_ppf(p: float) -> float:
    """Inverse standard normal CDF via bisection (exact to 1e-12, zero external deps)."""
    if not (0.0 < p < 1.0):
        raise ValueError("p must lie strictly in (0, 1)")
    lo, hi = -10.0, 10.0
    for _ in range(80):
        mid = 0.5 * (lo + hi)
        if _norm_cdf(mid) < p:
            lo = mid
        else:
            hi = mid
    return 0.5 * (lo + hi)


def bca_bootstrap_ci(
    items: Sequence[Any],
    metric_fn: Callable[[list[Any]], float],
    *,
    n_boot: int = 2000,
    alpha: float = 0.05,
    seed: int = 20261222,
) -> dict[str, float]:
    """Efron & Hastie (Ch. 11) Bias-Corrected and Accelerated (BCa) bootstrap confidence interval."""
    n = len(items)
    if n < 3 or n_boot < 100 or not (0.0 < alpha < 1.0):
        raise ValueError("Require len(items) >= 3, n_boot >= 100, and 0 < alpha < 1")
    arr = list(items)
    theta_hat = float(metric_fn(arr))

    rng = random.Random(seed)
    boots = sorted(float(metric_fn([arr[rng.randrange(n)] for _ in range(n)])) for _ in range(n_boot))

    # Bias-correction factor z0
    prop_less = sum(1 for b in boots if b < theta_hat) / n_boot
    prop_less = min(1.0 - 0.5 / n_boot, max(0.5 / n_boot, prop_less))
    z0 = _norm_ppf(prop_less)

    # Acceleration factor a_hat via leave-one-out jackknife
    jack = [float(metric_fn(arr[:i] + arr[i + 1 :])) for i in range(n)]
    j_mean = math.fsum(jack) / n
    diffs = [j_mean - jv for jv in jack]
    num = math.fsum(d**3 for d in diffs)
    den = 6.0 * (math.fsum(d * d for d in diffs) ** 1.5)
    a_hat = (num / den) if den > 1e-18 else 0.0

    def adj_prob(z_a: float) -> float:
        denom = 1.0 - a_hat * (z0 + z_a)
        if abs(denom) < 1e-9:
            return _norm_cdf(z_a)
        return _norm_cdf(z0 + (z0 + z_a) / denom)

    a1 = min(1.0 - 1.0 / n_boot, max(0.0, adj_prob(_norm_ppf(alpha / 2.0))))
    a2 = min(1.0 - 1.0 / n_boot, max(0.0, adj_prob(_norm_ppf(1.0 - alpha / 2.0))))
    lo_idx = min(n_boot - 1, max(0, int(math.floor(a1 * n_boot))))
    hi_idx = min(n_boot - 1, max(0, int(math.ceil(a2 * n_boot)) - 1))
    return {
        "point": round(theta_hat, 6),
        "ci_low_bca": round(boots[lo_idx], 6),
        "ci_high_bca": round(boots[hi_idx], 6),
        "bias_z0": round(z0, 6),
        "acceleration_a": round(a_hat, 6),
        "alpha": alpha,
        "n_boot": n_boot,
    }


def kfold_venn_abers_pessimistic_gate(
    raw_probs: Sequence[float],
    labels: Sequence[int],
    *,
    p0_commit_floor: float = 0.72,
    max_epistemic_width: float = 0.15,
    n_folds: int = 5,
    seed: int = 20261222,
) -> dict[str, Any]:
    """Vovk & Petej (2014) blind 5-fold pessimistic lower-bound Venn-Abers commit/abstain gate.

    Commits ONLY when the pessimistic lower calibrated probability p0 >= p0_commit_floor
    AND the calibration epistemic interval width (p1 - p0) <= max_epistemic_width.
    """
    n = len(raw_probs)
    if n < n_folds or len(labels) != n:
        raise ValueError("Require len(raw_probs) == len(labels) >= n_folds")
    idxs = list(range(n))
    rng = random.Random(seed)
    rng.shuffle(idxs)
    folds = [idxs[f::n_folds] for f in range(n_folds)]

    decisions: list[dict[str, Any]] = [{} for _ in range(n)]
    for f in range(n_folds):
        test_set = set(folds[f])
        tr_p = [raw_probs[i] for i in range(n) if i not in test_set]
        tr_y = [labels[i] for i in range(n) if i not in test_set]
        for ti in folds[f]:
            va = venn_abers_predict(tr_p, tr_y, raw_probs[ti])
            commit = (va["p0"] >= p0_commit_floor) and (va["epistemic_width"] <= max_epistemic_width)
            decisions[ti] = {
                "commit": commit,
                "p0": va["p0"],
                "p1": va["p1"],
                "p_va": va["p_va"],
                "width": va["epistemic_width"],
                "label": int(labels[ti]),
            }

    committed = [d for d in decisions if d["commit"]]
    n_comm = len(committed)
    n_err = sum(1 for d in committed if d["label"] == 0)
    sel_acc = (n_comm - n_err) / n_comm if n_comm > 0 else 0.0
    cp = clopper_pearson_binomial_ci(n_err, n_comm, alpha=0.05) if n_comm > 0 else None
    return {
        "p0_commit_floor": p0_commit_floor,
        "max_epistemic_width": max_epistemic_width,
        "n_total": n,
        "committed_count": n_comm,
        "coverage": round(n_comm / n, 6),
        "committed_selective_accuracy": round(sel_acc, 6),
        "committed_error_rate": round(n_err / n_comm, 6) if n_comm > 0 else None,
        "committed_error_clopper_pearson_95": cp,
    }


# ---------------------------------------------------------------------------
# v1.3.1 Resampling & Nonparametric Rigor
#        (Chihara & Hesterberg Ch. 3.3.1-3.3.2; Kvam & Vidakovic Ch. 5 & 7)
# ---------------------------------------------------------------------------

def paired_permutation_test(
    values_a: Sequence[float],
    values_b: Sequence[float],
    *,
    n_perm: int = 10000,
    seed: int = 20261222,
) -> dict[str, Any]:
    """Exact-valid paired sign-flip permutation test on mean(B - A) (Chihara & Hesterberg Ch. 3.3.1-3.3.2).

    Uses exact exhaustive 2^n enumeration when n <= 14; otherwise Monte Carlo sign-flips
    with the Chihara-Hesterberg / Phipson-Smyth (count + 1) / (M + 1) exact-valid p-value
    so finite-sample Type-I error never violates alpha and p never artificially hits 0.
    """
    n = len(values_a)
    if n < 1 or len(values_b) != n:
        raise ValueError("values_a and values_b must be non-empty and equal length")
    if n_perm < 100:
        raise ValueError("n_perm must be >= 100")

    diffs = [_validate_finite(b, "b") - _validate_finite(a, "a") for a, b in zip(values_a, values_b)]
    obs_mean = math.fsum(diffs) / n
    obs_abs = abs(obs_mean)
    tol = 1e-12

    if n <= 14:
        total = 1 << n
        ge_count = 0
        for mask in range(total):
            s = math.fsum(d if ((mask >> i) & 1) else -d for i, d in enumerate(diffs))
            if abs(s / n) >= obs_abs - tol:
                ge_count += 1
        p_two = ge_count / total
        mode = "exact_exhaustive"
        effective_m = total
    else:
        rng = random.Random(seed)
        ge_count = 0
        for _ in range(n_perm):
            s = math.fsum(d if rng.getrandbits(1) else -d for d in diffs)
            if abs(s / n) >= obs_abs - tol:
                ge_count += 1
        # Chihara & Hesterberg Ch. 3.3.1 add-one rule: (count + 1) / (M + 1)
        p_two = (ge_count + 1) / (n_perm + 1)
        mode = "monte_carlo_add_one"
        effective_m = n_perm

    return {
        "n_pairs": n,
        "mean_diff_b_minus_a": round(obs_mean, 6),
        "p_value_two_sided": round(min(1.0, p_two), 8),
        "significant_at_005": bool(p_two < 0.05),
        "mode": mode,
        "n_permutations": effective_m,
    }


def wilcoxon_signed_rank_test(
    values_a: Sequence[float],
    values_b: Sequence[float],
    *,
    zero_tol: float = 1e-12,
) -> dict[str, Any]:
    """Kvam & Vidakovic (Ch. 7) matched-pair Wilcoxon signed-rank test with tie adjustment.

    Discards zero differences (|d_i| <= zero_tol), assigns midranks to tied |d_i|,
    computes W+, W-, rank-biserial effect size r_rb = (W+ - W-) / (W+ + W-), and
    exact two-sided p-value (for n_nonzero <= 14 without ties) or tie- and
    continuity-corrected normal p-value.
    """
    n_total = len(values_a)
    if n_total < 1 or len(values_b) != n_total:
        raise ValueError("values_a and values_b must be non-empty and equal length")

    nz = []
    for a, b in zip(values_a, values_b):
        d = _validate_finite(b, "b") - _validate_finite(a, "a")
        if abs(d) > zero_tol:
            nz.append((abs(d), 1 if d > 0.0 else -1))

    n = len(nz)
    if n == 0:
        return {
            "n_total": n_total,
            "n_nonzero": 0,
            "w_plus": 0.0,
            "w_minus": 0.0,
            "z_stat": 0.0,
            "p_value_two_sided": 1.0,
            "rank_biserial_r": 0.0,
            "significant_at_005": False,
            "method": "all_zeros",
        }

    nz.sort(key=lambda t: t[0])
    # Assign average midranks to tied |d|
    ranks = [0.0] * n
    tie_sizes: list[int] = []
    i = 0
    while i < n:
        j = i + 1
        while j < n and abs(nz[j][0] - nz[i][0]) <= zero_tol:
            j += 1
        avg_rank = 0.5 * ((i + 1) + j)
        for k in range(i, j):
            ranks[k] = avg_rank
        if j - i > 1:
            tie_sizes.append(j - i)
        i = j

    w_plus = math.fsum(r for r, (_, sgn) in zip(ranks, nz) if sgn > 0)
    w_minus = math.fsum(r for r, (_, sgn) in zip(ranks, nz) if sgn < 0)
    total_rank_sum = w_plus + w_minus
    r_rb = (w_plus - w_minus) / total_rank_sum if total_rank_sum > 0.0 else 0.0

    mean_w = n * (n + 1) / 4.0
    tie_corr = math.fsum(t * (t * t - 1) for t in tie_sizes) / 48.0
    var_w = max(0.0, n * (n + 1) * (2 * n + 1) / 24.0 - tie_corr)

    if n <= 14 and not tie_sizes:
        # Exact enumeration over all 2^n sign assignments
        total = 1 << n
        obs_dev = abs(w_plus - mean_w)
        ge = 0
        for mask in range(total):
            wp = math.fsum(ranks[k] for k in range(n) if (mask >> k) & 1)
            if abs(wp - mean_w) >= obs_dev - 1e-12:
                ge += 1
        p_two = min(1.0, ge / total)
        z_val = (w_plus - mean_w) / math.sqrt(var_w) if var_w > 0.0 else 0.0
        method = "exact_signed_rank"
    else:
        if var_w <= 1e-18:
            z_val = 0.0
            p_two = 1.0
        else:
            dev = abs(w_plus - mean_w)
            z_mag = max(0.0, dev - 0.5) / math.sqrt(var_w)
            z_val = math.copysign(z_mag, w_plus - mean_w)
            p_two = min(1.0, 2.0 * (1.0 - _norm_cdf(z_mag)))
        method = "normal_tie_continuity_corrected"

    return {
        "n_total": n_total,
        "n_nonzero": n,
        "w_plus": round(w_plus, 4),
        "w_minus": round(w_minus, 4),
        "z_stat": round(z_val, 6),
        "p_value_two_sided": round(p_two, 8),
        "rank_biserial_r": round(r_rb, 6),
        "significant_at_005": bool(p_two < 0.05),
        "method": method,
    }


def order_statistic_quantile_ci(
    values: Sequence[float],
    *,
    q: float = 0.5,
    alpha: float = 0.05,
) -> dict[str, Any]:
    """Kvam & Vidakovic (Ch. 5) exact distribution-free order-statistic CI for population quantile xi_q.

    Finds 1-indexed order indices (r, s) such that exact binomial coverage
    P(X_(r) <= xi_q <= X_(s)) = P(r <= Bin(n, q) <= s - 1) >= 1 - alpha.
    """
    n = len(values)
    if n < 2 or not (0.0 < q < 1.0) or not (0.0 < alpha < 1.0):
        raise ValueError("Require len(values) >= 2, 0 < q < 1, and 0 < alpha < 1")

    xs = sorted(_validate_finite(v, "v") for v in values)
    # Linear-interpolated sample quantile point estimate
    pos = q * (n - 1)
    lo_i = int(math.floor(pos))
    hi_i = min(n - 1, lo_i + 1)
    frac = pos - lo_i
    point_q = xs[lo_i] + frac * (xs[hi_i] - xs[lo_i])

    # Largest 1-indexed r with P(Bin(n, q) <= r - 1) <= alpha / 2
    r = 1
    for cand_r in range(1, n + 1):
        if _binomial_cdf_le(cand_r - 1, n, q) <= alpha / 2.0:
            r = cand_r
        else:
            break

    # Smallest 1-indexed s with P(Bin(n, q) >= s) <= alpha / 2
    s = n
    for cand_s in range(n, 0, -1):
        if _binomial_sf_ge(cand_s, n, q) <= alpha / 2.0:
            s = cand_s
        else:
            break

    if r > s:
        r, s = 1, n

    # Exact achieved coverage P(r <= Bin(n, q) <= s - 1) = CDF(s - 1) - CDF(r - 1)
    achieved = max(0.0, _binomial_cdf_le(s - 1, n, q) - _binomial_cdf_le(r - 1, n, q))
    return {
        "n": n,
        "q": q,
        "point_quantile": round(point_q, 6),
        "order_index_low_1based": r,
        "order_index_high_1based": s,
        "ci_low": round(xs[r - 1], 6),
        "ci_high": round(xs[s - 1], 6),
        "exact_achieved_coverage": round(achieved, 6),
        "target_coverage": round(1.0 - alpha, 6),
        "meets_target_coverage": bool(achieved >= 1.0 - alpha - 1e-12),
    }
