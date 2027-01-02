"""Unit tests for OMR Entry 065 (Vault #10): Selective-Risk AURC & Accuracy/$ Tournament."""
from __future__ import annotations

from pathlib import Path
import sys

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT / "proofs") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "proofs"))

from caustic.gem_selective_risk_aurc import (
    build_entry065_local_suite,
    compute_selective_risk_curve,
    simulate_tiered_escalation,
)
from verify_entry065_selective_risk_aurc_theorems import run_all_proofs


def test_entry065_sympy_proofs_zero_residual() -> None:
    out = run_all_proofs()
    assert out["all_verified"] is True
    assert out["proof_count"] == 4
    assert len(out["proof_sha384"]) == 96
    assert out["constitutional"]["advisory_only"] is True
    assert out["constitutional"]["clinical_action_authorized"] is False


def test_aurc_oracle_e_aurc_and_f65a_inversion() -> None:
    # Perfect confidence separation: E-AURC == 0.0 identically
    perfect = compute_selective_risk_curve(
        correct=[True, True, True, True, False, False],
        confidence=[0.99, 0.95, 0.90, 0.85, 0.40, 0.20],
    )
    assert perfect["e_aurc"] == 0.0
    assert perfect["aurc"] == perfect["aurc_oracle"]
    assert perfect["aurc"] < perfect["error_rate"]
    assert perfect["f65a_risk_inversion"] is False
    assert perfect["confidence_auroc"]["auroc"] == 1.0

    # Counterexample F65a: inverted overconfident wrong predictions push AURC > error_rate
    inv = compute_selective_risk_curve(
        correct=[False, False, True, True, True, True],
        confidence=[0.99, 0.95, 0.40, 0.35, 0.30, 0.20],
    )
    assert inv["f65a_risk_inversion"] is True
    assert inv["aurc"] > inv["error_rate"]


def test_tiered_escalation_pareto_dominance() -> None:
    # Local gets 6/10 right (all high conf); cloud gets 9/10 right -> 60% local saves ~56% cost at same accuracy!
    loc_ok = [True, True, True, True, True, True, False, False, False, False]
    loc_conf = [0.98, 0.96, 0.94, 0.92, 0.90, 0.88, 0.42, 0.35, 0.30, 0.22]
    cld_ok = [True, True, True, True, True, True, True, True, True, False]
    sim = simulate_tiered_escalation(loc_ok, loc_conf, cld_ok, local_cost_per_query=0.0002, cloud_cost_per_query=0.0050)
    bp = sim["best_pareto_operating_point"]
    assert bp is not None
    assert bp["hybrid_accuracy"] == 0.9
    assert bp["cost_savings_pct"] >= 50.0
    assert bp["acc_per_dollar_multiplier"] > 2.0


def test_entry065_suite_hygiene() -> None:
    suite = build_entry065_local_suite()
    assert len(suite) == 72
    assert len({x["id"] for x in suite}) == 72
    for x in suite:
        assert "\u2014" not in x["prompt"]
        assert "\u2014" not in x["gold"]
