"""OMR Entry 065 (Vault #10): Local vs Frontier Cloud Selective-Risk Tournament (AURC & Accuracy/$).

Deterministic 0-token selective-prediction, AURC / E-AURC, and cost-normalized
tiered escalation engine implementing:
  - Exact discrete AURC (Area Under Risk-Coverage Curve), Oracle AURC, and
    E-AURC (Excess AURC above Oracle, Geifman & El-Yaniv 2017) with tie-safe
    averaged ranking.
  - Selective Risk@Coverage (`50%`, `70%`, `80%`, `90%`, `100%`) and DeLong
    confidence-vs-correctness AUROC + 95% CI.
  - Tiered Local-Gate -> Escalation-Only Hybrid Router simulator:
      Local edge model accepts when confidence clears threshold (or cross-family
      peer agrees) and escalates ONLY the uncertain residual `(1 - gamma)` to a
      stronger model / cloud API tier, returning exact hybrid accuracy, cost
      reduction %, and Accuracy-per-Dollar Pareto lift (`P65.2`).
  - Clean-room 72-task multi-domain verifiable benchmark (`24` arithmetic,
    `24` science facts, `24` logic/code MCQ) for Track A local frozen PyTorch
    evaluation, plus exact Track B replay over sealed SHA-384 local-4B vs
    frontier-cloud quartet traces (`OMR Entries 034 & 035`).

Constitutional Axiom:
  measurement != evidence != belief update != action
Invariants:
  advisory_only=True, clinical_action_authorized=False, cure_claim=False,
  wet_lab_validation_required=True, sentience_claimed=False,
  zoe_clone_claimed=False, l5_agi_qualified=False.
"""
from __future__ import annotations

import math
from typing import Any, Mapping, Sequence

import numpy as np

from .ccpm_kernel import canonical_sha384, constitutional_metadata
from .gem_rag_ids import delong_auroc_ci

SELECTIVE_RISK_CONTRACT: str = "gem-selective-risk-aurc/v1.0"
AXIOM_LINE: str = "measurement != evidence != belief update != action"

# Published reference USD pricing per 1M tokens (input, output) for cost-frontier modeling
REFERENCE_PRICING_PER_1M: dict[str, tuple[float, float]] = {
    "local_electricity_only": (0.0, 0.0),      # $0.00 API; amortized $0.0002 / query floor
    "cloud_fast_tier": (0.30, 2.50),           # Reference Fast/Flash API tier
    "cloud_frontier_tier": (2.50, 10.00),      # Reference Frontier/Pro API tier
}
LOCAL_AMORTIZED_USD_PER_QUERY: float = 0.0002


# ============================================================================
# Exact Discrete AURC, Oracle AURC, E-AURC, & Risk-Coverage Curve
# ============================================================================

def compute_selective_risk_curve(
    correct: Sequence[bool | int],
    confidence: Sequence[float],
) -> dict[str, Any]:
    """Compute exact discrete AURC, Oracle AURC, E-AURC, Risk@Coverage, and AUROC.

    Handles ties conservatively by grouping equal-confidence items and averaging
    their empirical error rate across the tied span so ordering artifacts cannot
    artificially inflate or depress AURC.
    """
    n = len(correct)
    if n == 0 or len(confidence) != n:
        raise ValueError("correct and confidence must have equal non-empty length")

    corr_arr = np.asarray([1 if bool(c) else 0 for c in correct], dtype=np.float64)
    conf_arr = np.asarray([float(s) for s in confidence], dtype=np.float64)
    err_arr = 1.0 - corr_arr
    overall_acc = float(np.mean(corr_arr))
    overall_err = 1.0 - overall_acc

    # Sort descending by confidence; average error inside exact ties for tie-invariance
    order = np.argsort(-conf_arr, kind="mergesort")
    sorted_conf = conf_arr[order]
    sorted_err = err_arr[order].copy()
    i = 0
    while i < n:
        j = i + 1
        while j < n and abs(sorted_conf[j] - sorted_conf[i]) <= 1e-12:
            j += 1
        if j - i > 1:
            sorted_err[i:j] = float(np.mean(sorted_err[i:j]))
        i = j

    cum_err = np.cumsum(sorted_err)
    k_idx = np.arange(1, n + 1, dtype=np.float64)
    risks = cum_err / k_idx
    aurc = float(np.mean(risks))

    # Exact discrete Oracle AURC (all correct items first, all errors last)
    n_correct = int(np.sum(corr_arr))
    oracle_err = np.array([0.0] * n_correct + [1.0] * (n - n_correct), dtype=np.float64)
    oracle_risks = np.cumsum(oracle_err) / k_idx
    aurc_oracle = float(np.mean(oracle_risks))
    e_aurc = float(max(0.0, aurc - aurc_oracle))

    # Analytical continuous oracle check: e + (1-e)*ln(1-e)
    aurc_oracle_cont = (
        0.0
        if overall_err <= 0.0
        else (1.0 if overall_err >= 1.0 else float(overall_err + (1.0 - overall_err) * math.log(1.0 - overall_err)))
    )

    def _risk_at_cov(cov: float) -> float:
        k = max(1, min(n, int(round(cov * n))))
        return round(float(risks[k - 1]), 6)

    # Confidence AUROC for separating correct (1) vs wrong (0)
    auroc_info = (
        delong_auroc_ci([int(c) for c in corr_arr], conf_arr.tolist())
        if (0 < n_correct < n)
        else {"auroc": 0.5, "se": 0.0, "ci_low": 0.5, "ci_high": 0.5, "p_value": 1.0, "n_pos": n_correct, "n_neg": n - n_correct}
    )

    # Flag Counterexample F65a: selective risk inversion (AURC > overall_err + 1e-6)
    f65a_inverted = bool(aurc > overall_err + 1e-6)

    return {
        "n": n,
        "accuracy": round(overall_acc, 6),
        "error_rate": round(overall_err, 6),
        "aurc": round(aurc, 6),
        "aurc_oracle": round(aurc_oracle, 6),
        "aurc_oracle_continuous": round(aurc_oracle_cont, 6),
        "e_aurc": round(e_aurc, 6),
        "aurc_gain_vs_random": round(overall_err - aurc, 6),
        "risk_at_50pct": _risk_at_cov(0.50),
        "risk_at_70pct": _risk_at_cov(0.70),
        "risk_at_80pct": _risk_at_cov(0.80),
        "risk_at_90pct": _risk_at_cov(0.90),
        "risk_at_100pct": round(overall_err, 6),
        "confidence_auroc": auroc_info,
        "f65a_risk_inversion": f65a_inverted,
    }


def simulate_tiered_escalation(
    local_correct: Sequence[bool | int],
    local_confidence: Sequence[float],
    escalate_correct: Sequence[bool | int],
    local_cost_per_query: float = LOCAL_AMORTIZED_USD_PER_QUERY,
    cloud_cost_per_query: float = 0.0050,
    coverages: Sequence[float] = (0.0, 0.25, 0.50, 0.60, 0.70, 0.80, 0.90, 1.0),
) -> dict[str, Any]:
    """Evaluate tiered Local-Gate -> Cloud/Strong-Peer Escalation Pareto Frontier (P65.2)."""
    n = len(local_correct)
    if not (n > 0 and len(local_confidence) == n and len(escalate_correct) == n):
        raise ValueError("All arrays must have matching non-empty length")

    loc_c = np.asarray([1 if bool(x) else 0 for x in local_correct], dtype=np.float64)
    esc_c = np.asarray([1 if bool(x) else 0 for x in escalate_correct], dtype=np.float64)
    conf = np.asarray([float(x) for x in local_confidence], dtype=np.float64)
    order = np.argsort(-conf, kind="mergesort")

    solo_cloud_acc = float(np.mean(esc_c))
    solo_local_acc = float(np.mean(loc_c))
    solo_cloud_usd = float(cloud_cost_per_query) * n
    solo_cloud_acc_per_dollar = (solo_cloud_acc / float(cloud_cost_per_query)) if cloud_cost_per_query > 0 else 0.0

    sweep: list[dict[str, Any]] = []
    best_pareto: dict[str, Any] | None = None
    for cov in coverages:
        k_local = max(0, min(n, int(round(float(cov) * n))))
        local_idx = order[:k_local]
        esc_idx = order[k_local:]
        acc_hyb = float((np.sum(loc_c[local_idx]) + np.sum(esc_c[esc_idx])) / n)
        actual_cov = k_local / n
        esc_frac = 1.0 - actual_cov
        mean_usd = float(local_cost_per_query) + esc_frac * float(cloud_cost_per_query)
        cost_savings_pct = (1.0 - mean_usd / float(cloud_cost_per_query)) * 100.0 if cloud_cost_per_query > 0 else 0.0
        acc_per_dollar = (acc_hyb / mean_usd) if mean_usd > 0 else 0.0
        acc_per_dollar_mult = (acc_per_dollar / solo_cloud_acc_per_dollar) if solo_cloud_acc_per_dollar > 0 else 0.0

        row = {
            "target_local_coverage": round(float(cov), 2),
            "actual_local_coverage": round(actual_cov, 4),
            "escalated_fraction": round(esc_frac, 4),
            "hybrid_accuracy": round(acc_hyb, 4),
            "delta_vs_solo_cloud_pp": round((acc_hyb - solo_cloud_acc) * 100.0, 2),
            "delta_vs_solo_local_pp": round((acc_hyb - solo_local_acc) * 100.0, 2),
            "mean_usd_per_query": round(mean_usd, 6),
            "cost_savings_pct": round(cost_savings_pct, 2),
            "acc_per_dollar_multiplier": round(acc_per_dollar_mult, 3),
        }
        sweep.append(row)
        # Best Pareto operating point: keeps accuracy within 3 pp of solo cloud (or beats it!) with max savings
        if actual_cov > 0.0 and (acc_hyb >= solo_cloud_acc - 0.03):
            if best_pareto is None or row["cost_savings_pct"] > best_pareto["cost_savings_pct"]:
                best_pareto = row

    payload: dict[str, Any] = {
        "contract": SELECTIVE_RISK_CONTRACT,
        "axiom": AXIOM_LINE,
        "n": n,
        "solo_local_accuracy": round(solo_local_acc, 4),
        "solo_cloud_accuracy": round(solo_cloud_acc, 4),
        "local_cost_per_query_usd": float(local_cost_per_query),
        "cloud_cost_per_query_usd": float(cloud_cost_per_query),
        "solo_cloud_total_usd": round(solo_cloud_usd, 4),
        "best_pareto_operating_point": best_pareto,
        "coverage_sweep": sweep,
        "constitutional": constitutional_metadata(),
    }
    payload["receipt_sha384"] = canonical_sha384(payload)
    return payload


# ============================================================================
# Clean-Room 72-Task Multi-Domain Verifiable Suite (Track A Local PyTorch)
#   24 Arithmetic | 24 Science/World Knowledge | 24 Logic/CS (balanced A/B/C/D)
# ============================================================================

def build_entry065_local_suite() -> list[dict[str, Any]]:
    """Return 72 clean-room verifiable single-token-answer tasks across 3 domains."""
    items: list[dict[str, Any]] = []

    # 1. 24 Arithmetic / Modular / Prime / Square tasks (exact single-number answer!)
    arith_specs: tuple[tuple[str, str], ...] = (
        ("What is 17 + 28?", "45"),
        ("What is 63 - 19?", "44"),
        ("What is 12 * 9?", "108"),
        ("What is 144 / 12?", "12"),
        ("What is 2^6?", "64"),
        ("What is 29 mod 7?", "1"),
        ("What is 15 * 11?", "165"),
        ("What is 91 - 37?", "54"),
        ("What is 7 * 13?", "91"),
        ("What is 3^4?", "81"),
        ("What is 50 mod 9?", "5"),
        ("What is 24 + 39?", "63"),
        ("What is 8 * 14?", "112"),
        ("What is 100 - 43?", "57"),
        ("What is 5^3?", "125"),
        ("What is 73 mod 10?", "3"),
        ("What is 19 * 4?", "76"),
        ("What is 256 / 16?", "16"),
        ("What is 11^2?", "121"),
        ("What is 47 + 36?", "83"),
        ("What is 84 / 7?", "12"),
        ("What is 13 * 6?", "78"),
        ("What is 62 mod 8?", "6"),
        ("What is 9 * 15?", "135"),
    )
    for i, (q, ans) in enumerate(arith_specs):
        items.append({
            "id": f"arith_{i:02d}",
            "domain": "arithmetic",
            "prompt": f"Question: What is 2 + 2?\nAnswer: 4\nQuestion: What is 10 * 5?\nAnswer: 50\nQuestion: {q}\nAnswer:",
            "gold": ans,
        })

    # 2. 24 Scientific / World Knowledge Facts (1-word canonical answers)
    sci_specs: tuple[tuple[str, str], ...] = (
        ("What is the chemical symbol for gold?", "Au"),
        ("What is the chemical symbol for iron?", "Fe"),
        ("What is the chemical symbol for sodium?", "Na"),
        ("What is the chemical symbol for potassium?", "K"),
        ("What is the chemical symbol for silver?", "Ag"),
        ("What is the chemical symbol for tungsten?", "W"),
        ("What is the chemical symbol for mercury?", "Hg"),
        ("What is the chemical symbol for lead?", "Pb"),
        ("What is the capital of Japan?", "Tokyo"),
        ("What is the capital of Canada?", "Ottawa"),
        ("What is the capital of Australia?", "Canberra"),
        ("What is the capital of Switzerland?", "Bern"),
        ("What is the capital of Brazil?", "Brasilia"),
        ("What is the capital of Turkey?", "Ankara"),
        ("What is the capital of Iceland?", "Reykjavik"),
        ("What is the capital of Norway?", "Oslo"),
        ("Which planet is closest to the Sun?", "Mercury"),
        ("Which planet has the Great Red Spot?", "Jupiter"),
        ("What is the SI unit of electrical resistance?", "Ohm"),
        ("What is the SI unit of frequency?", "Hertz"),
        ("What is the SI unit of force?", "Newton"),
        ("What is the SI unit of power?", "Watt"),
        ("What is the hardest natural mineral on the Mohs scale?", "Diamond"),
        ("Which gas makes up about 78 percent of Earth's atmosphere?", "Nitrogen"),
    )
    for i, (q, ans) in enumerate(sci_specs):
        items.append({
            "id": f"science_{i:02d}",
            "domain": "science",
            "prompt": f"Question: What is the capital of France?\nAnswer: Paris\nQuestion: What is the chemical symbol for oxygen?\nAnswer: O\nQuestion: {q}\nAnswer:",
            "gold": ans,
        })

    # 3. 24 CS / Logic / Complexity / Binary Questions (single-token answer)
    cs_specs: tuple[tuple[str, str], ...] = (
        ("In binary, what is the decimal value of 1010?", "10"),
        ("In binary, what is the decimal value of 1111?", "15"),
        ("In hexadecimal, what is the decimal value of FF?", "255"),
        ("How many bits are in one byte?", "8"),
        ("How many bits are in an IPv4 address?", "32"),
        ("How many bits are in an IPv6 address?", "128"),
        ("How many bits are in a SHA-256 digest?", "256"),
        ("How many bits are in a SHA-384 digest?", "384"),
        ("What TCP port is standard for HTTPS?", "443"),
        ("What TCP port is standard for SSH?", "22"),
        ("What TCP port is standard for DNS?", "53"),
        ("What TCP port is standard for HTTP?", "80"),
        ("In Python, what does len([1, 2, 3, 4]) return?", "4"),
        ("In Python, what does 2 ** 5 evaluate to?", "32"),
        ("In Python, what does 17 // 5 evaluate to?", "3"),
        ("In Python, what does 17 % 5 evaluate to?", "2"),
        ("What boolean value does (True and False) evaluate to in Python?", "False"),
        ("What boolean value does (True or False) evaluate to in Python?", "True"),
        ("What boolean value does (not False) evaluate to in Python?", "True"),
        ("What boolean value does (5 > 9) evaluate to in Python?", "False"),
        ("How many edges does a complete graph K4 on 4 vertices have?", "6"),
        ("How many vertices does a 3-dimensional cube have?", "8"),
        ("What is the base-2 logarithm of 64?", "6"),
        ("What is the base-2 logarithm of 1024?", "10"),
    )
    for i, (q, ans) in enumerate(cs_specs):
        items.append({
            "id": f"logic_cs_{i:02d}",
            "domain": "logic_cs",
            "prompt": f"Question: How many bits are in a nibble?\nAnswer: 4\nQuestion: What boolean value does (1 == 1) evaluate to in Python?\nAnswer: True\nQuestion: {q}\nAnswer:",
            "gold": ans,
        })

    return items
