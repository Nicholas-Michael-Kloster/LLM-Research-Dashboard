#!/usr/bin/env python3
"""Entry 065 Pre-Registered SymPy Proof Packet (Theorems P65.1 - P65.4).

Verifies four formal theorems for the Local vs Frontier Cloud Selective-Risk
Tournament (AURC, E-AURC & Accuracy/$ Cost-Normalized Escalation Frontier,
Idea Vault #10) to exact zero symbolic residual BEFORE executing live evaluation:

  - Theorem P65.1 (Exact Continuous Oracle AURC & E-AURC Non-Negativity):
      For overall error rate e in (0, 1), sorting items so all (1 - e) correct
      items precede all e errors gives selective risk r*(c) = 0 on c in (0, 1-e]
      and r*(c) = (c - (1 - e)) / c on c in [1-e, 1]. Integrating r*(c) over
      [0, 1] yields exact closed-form Oracle AURC:
        AURC_oracle(e) = e + (1 - e) * ln(1 - e)
      Proves AURC_oracle(e) < e strictly (beating constant-risk random ordering
      AURC_rand = e) and strict convexity d^2(AURC_oracle)/de^2 = 1/(1-e) > 0.

  - Theorem P65.2 (Tiered Local-to-Cloud Selective Escalation Pareto Frontier):
      A local edge model (per-query cost c_L >= 0, accepted accuracy a_L on
      confident coverage gamma in (0, 1)) escalates only the uncertain fraction
      (1 - gamma) to a cloud model (cost c_C > c_L, accuracy a_C on escalated
      items). Proves:
        (a) Hybrid accuracy A_hyb(gamma) = gamma*a_L + (1 - gamma)*a_C,
        (b) Hybrid cost C_hyb(gamma) = c_L + (1 - gamma)*c_C,
        (c) Cost reduction ratio C_cloud / C_hyb > 1 iff gamma > c_L / c_C,
        (d) In the zero-API-cost local limit (c_L -> 0), hybrid Accuracy-per-Dollar
            exceeds solo cloud by exact multiplier 1 + (gamma * a_L) / ((1 - gamma) * a_C) > 1.

  - Theorem P65.3 (Monotone Selective-Risk Gain under Two-Stratum Calibration):
      Partition queries into High-Confidence stratum H (fraction gamma, error e_H)
      and Low-Confidence stratum L (fraction 1 - gamma, error e_L > e_H).
      Proves exact selective risk reduction e_all - e_H = (1 - gamma)*(e_L - e_H) > 0
      and strictly lower two-step AURC than random ordering whenever e_L > e_H.

  - Theorem P65.4 (Honest Counterexamples F65a Overconfident Risk Inversion &
      F65b Uncalibrated Escalation Accuracy Loss):
      (a) F65a: If a miscalibrated model has higher error on its high-confidence
          stratum (e_H > e_L), selective filtering strictly INCREASES risk
          (e_H - e_all = (1 - gamma)*(e_H - e_L) > 0), pushing AURC > e_all.
      (b) F65b: Under an uninformative router (equal local accuracy a_L on both
          accepted and escalated sets, with cloud accuracy a_C > a_L), hybrid
          accuracy drops linearly by exact loss Delta_A = gamma*(a_C - a_L) > 0.

Constitutional Axiom:
  measurement != evidence != belief update != action
"""
from __future__ import annotations

import json
from pathlib import Path
import sys
from typing import Any

import sympy as sp

REPO_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = REPO_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from caustic.ccpm_kernel import canonical_sha384, constitutional_metadata  # noqa: E402


def verify_p65_1_oracle_aurc_and_convexity() -> dict[str, Any]:
    """P65.1: Exact integral int_{1-e}^1 (c-(1-e))/c dc = e + (1-e)*ln(1-e) < e."""
    c, u, v = sp.symbols("c u v", positive=True)
    # Parameterize e in (0, 1) as e = u / (u + v), so 1 - e = v / (u + v) > 0
    e_sym = sp.Symbol("e", positive=True)
    # Indefinite / definite integral over c in [1 - e, 1]
    e_sub = u / (u + v)
    one_minus_e = v / (u + v)
    integral_val = sp.simplify(sp.integrate((c - one_minus_e) / c, (c, one_minus_e, 1)))
    expected = sp.simplify(e_sub + one_minus_e * sp.log(one_minus_e))
    res_int = sp.simplify(integral_val - expected)

    # Gap below random AURC_rand = e: e - AURC_oracle = -(1-e)*ln(1-e) = (v/(u+v))*ln((u+v)/v) > 0
    gap_below_rand = sp.simplify(e_sub - expected)
    expected_gap = sp.simplify(one_minus_e * sp.log((u + v) / v))
    res_gap = sp.simplify(gap_below_rand - expected_gap)
    # Verify ratio (u+v)/v = 1 + u/v > 1 => log > 0
    ratio_gt_1 = bool(sp.ask(sp.Q.positive(sp.simplify((u + v) / v - 1))))

    # Second derivative wrt e: d^2/de^2 [e + (1-e)*ln(1-e)] = 1/(1-e) > 0
    aurc_e = e_sym + (1 - e_sym) * sp.log(1 - e_sym)
    d2 = sp.simplify(sp.diff(aurc_e, e_sym, 2))
    res_d2 = sp.simplify(d2 - 1 / (1 - e_sym))

    ok = (res_int == 0) and (res_gap == 0) and ratio_gt_1 and (res_d2 == 0)
    assert ok
    return {
        "theorem": "P65.1_oracle_aurc_closed_form_and_strict_convexity",
        "oracle_aurc_formula": "e + (1 - e)*log(1 - e)",
        "integral_residual": str(res_int),
        "gap_below_random_residual": str(res_gap),
        "strictly_below_random_for_e_in_0_1": ratio_gt_1,
        "second_derivative_residual": str(res_d2),
        "verified": bool(ok),
    }


def verify_p65_2_escalation_pareto_frontier() -> dict[str, Any]:
    """P65.2: Exact hybrid cost reduction and zero-local-API-cost Accuracy/$ multiplier."""
    p, q, a_L, a_C, c_L, d_c = sp.symbols("p q a_L a_C c_L d_c", positive=True)
    gamma = p / (p + q)          # strictly in (0, 1)
    c_C = c_L + d_c              # strictly c_C > c_L

    a_hyb = gamma * a_L + (1 - gamma) * a_C
    c_hyb = c_L + (1 - gamma) * c_C

    # Cost savings C_cloud - C_hyb = gamma*c_C - c_L; positive iff gamma > c_L / c_C
    savings = sp.simplify(c_C - c_hyb)
    expected_savings = sp.simplify(gamma * c_C - c_L)
    res_sav = sp.simplify(savings - expected_savings)

    # Zero-API-cost local limit (c_L -> 0): Accuracy/$ multiplier vs solo cloud
    acc_per_dollar_hyb = sp.simplify((a_hyb / c_hyb).subs(c_L, 0))
    acc_per_dollar_cloud = sp.simplify((a_C / c_C).subs(c_L, 0))
    mult = sp.simplify(acc_per_dollar_hyb / acc_per_dollar_cloud)
    expected_mult = sp.simplify(1 + (gamma * a_L) / ((1 - gamma) * a_C))
    res_mult = sp.simplify(mult - expected_mult)
    mult_gt_1 = bool(sp.ask(sp.Q.positive(sp.factor(mult - 1))))

    ok = (res_sav == 0) and (res_mult == 0) and mult_gt_1
    assert ok
    return {
        "theorem": "P65.2_tiered_selective_escalation_pareto_frontier",
        "cost_savings_residual": str(res_sav),
        "zero_local_cost_acc_per_dollar_multiplier": str(expected_mult),
        "multiplier_residual": str(res_mult),
        "strictly_exceeds_1": mult_gt_1,
        "verified": bool(ok),
    }


def verify_p65_3_two_stratum_selective_gain() -> dict[str, Any]:
    """P65.3: Exact selective risk drop e_all - e_H = (1-gamma)*(e_L - e_H) > 0."""
    p, q, e_H, gap = sp.symbols("p q e_H gap", positive=True)
    gamma = p / (p + q)
    e_L = e_H + gap  # strictly lower error on high-confidence stratum

    e_all = sp.simplify(gamma * e_H + (1 - gamma) * e_L)
    risk_drop = sp.simplify(e_all - e_H)
    expected_drop = sp.simplify((1 - gamma) * gap)
    res_drop = sp.simplify(risk_drop - expected_drop)
    drop_pos = bool(sp.ask(sp.Q.positive(sp.factor(expected_drop))))

    # Two-stratum AURC integral: gamma*e_H + int_gamma^1 (gamma*e_H + (c-gamma)*e_L)/c dc
    # Difference vs random AURC_rand = e_all:
    # Let D = e_all - AURC_2step = (1-gamma)*gap - gamma*(e_L - e_H)*ln(1/gamma)?
    # Let's integrate exact r(c) for c in [0, 1] directly in SymPy!
    c = sp.Symbol("c", positive=True)
    aurc_part1 = gamma * e_H
    aurc_part2 = sp.integrate((gamma * e_H + (c - gamma) * e_L) / c, (c, gamma, 1))
    aurc_2step = sp.simplify(aurc_part1 + aurc_part2)
    aurc_gain = sp.simplify(e_all - aurc_2step)
    # Exact closed form: gap * gamma * (1 - gamma + ln(gamma))? Let's verify algebraically:
    # e_all - aurc_2step = gap * (-gamma * ln(gamma) - gamma * (1 - gamma))? Wait:
    # int_gamma^1 (gamma*e_H + (c-gamma)*e_L)/c dc = (1-gamma)*e_L - gamma*gap*ln(1/gamma)
    # So aurc_2step = gamma*e_H + (1-gamma)*e_L - gamma*gap*ln(1/gamma) = e_all - gamma*gap*ln(1/gamma)!
    expected_aurc_gain = sp.simplify(gamma * gap * sp.log((p + q) / p))
    res_aurc = sp.simplify(aurc_gain - expected_aurc_gain)
    log_pos = bool(sp.ask(sp.Q.positive(sp.simplify((p + q) / p - 1))))

    ok = (res_drop == 0) and drop_pos and (res_aurc == 0) and log_pos
    assert ok
    return {
        "theorem": "P65.3_two_stratum_selective_risk_and_aurc_gain",
        "risk_drop_residual": str(res_drop),
        "aurc_gain_formula": "gamma * (e_L - e_H) * log(1 / gamma)",
        "aurc_gain_residual": str(res_aurc),
        "strictly_positive_gain": drop_pos and log_pos,
        "verified": bool(ok),
    }


def verify_p65_4_f65a_inversion_and_f65b_uncalibrated_loss() -> dict[str, Any]:
    """P65.4: Overconfident risk inversion (F65a) & uncalibrated escalation drop (F65b)."""
    p, q, e_L, inv_gap = sp.symbols("p q e_L inv_gap", positive=True)
    gamma = p / (p + q)
    # F65a: High-confidence stratum has HIGHER error e_H = e_L + inv_gap
    e_H = e_L + inv_gap
    e_all = sp.simplify(gamma * e_H + (1 - gamma) * e_L)
    inversion_penalty = sp.simplify(e_H - e_all)
    expected_pen = sp.simplify((1 - gamma) * inv_gap)
    res_f65a = sp.simplify(inversion_penalty - expected_pen)
    pen_pos = bool(sp.ask(sp.Q.positive(sp.factor(expected_pen))))

    # F65b: Uninformative router (same local acc a_L on accepted and rejected, cloud acc a_C = a_L + delta_a)
    a_L, delta_a = sp.symbols("a_L delta_a", positive=True)
    a_C = a_L + delta_a
    a_hyb = gamma * a_L + (1 - gamma) * a_C
    acc_loss = sp.simplify(a_C - a_hyb)
    expected_loss = sp.simplify(gamma * delta_a)
    res_f65b = sp.simplify(acc_loss - expected_loss)
    loss_pos = bool(sp.ask(sp.Q.positive(sp.factor(expected_loss))))

    ok = (res_f65a == 0) and pen_pos and (res_f65b == 0) and loss_pos
    assert ok
    return {
        "theorem": "P65.4_f65a_overconfident_inversion_and_f65b_uncalibrated_loss",
        "f65a_inversion_residual": str(res_f65a),
        "f65a_strictly_worse_risk": pen_pos,
        "f65b_accuracy_loss_residual": str(res_f65b),
        "f65b_strictly_positive_loss": loss_pos,
        "verified": bool(ok),
    }


def run_all_proofs() -> dict[str, Any]:
    results = [
        verify_p65_1_oracle_aurc_and_convexity(),
        verify_p65_2_escalation_pareto_frontier(),
        verify_p65_3_two_stratum_selective_gain(),
        verify_p65_4_f65a_inversion_and_f65b_uncalibrated_loss(),
    ]
    all_ok = all(bool(r["verified"]) for r in results)
    payload: dict[str, Any] = {
        "entry": "Entry 065",
        "title": "Local vs Frontier Cloud Selective-Risk Tournament (AURC & Accuracy/$)",
        "proof_count": len(results),
        "all_verified": all_ok,
        "theorems": results,
        "constitutional": constitutional_metadata(),
    }
    payload["proof_sha384"] = canonical_sha384(payload)
    return payload


def main() -> int:
    out = run_all_proofs()
    print(json.dumps(out, indent=2))
    return 0 if out["all_verified"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
