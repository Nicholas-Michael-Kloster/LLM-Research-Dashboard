"""Unit tests for OMR Entry 063 (Vault #3): 22-Layer Myth Circuit Surgery."""
from __future__ import annotations

from pathlib import Path
import sys

import numpy as np

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT / "proofs") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "proofs"))

from caustic.gem_myth_surgery import (
    CONTROL_FACTS,
    MYTH_SUITE,
    analyze_logit_lens_cohort,
    classify_logit_lens_trajectory,
    evaluate_surgery_pair_mcnemar,
    q4_0_vs_f16_delta_retention,
)
from verify_entry063_myth_surgery_theorems import run_all_proofs


def test_entry063_sympy_proofs_zero_residual() -> None:
    out = run_all_proofs()
    assert out["all_verified"] is True
    assert out["proof_count"] == 4
    assert len(out["proof_sha384"]) == 96
    assert out["constitutional"]["advisory_only"] is True
    assert out["constitutional"]["clinical_action_authorized"] is False


def test_myth_suite_disjoint_balanced_and_hygiene() -> None:
    assert len(MYTH_SUITE) == 48
    train = [x for x in MYTH_SUITE if x["split"] == "train"]
    hold = [x for x in MYTH_SUITE if x["split"] == "holdout"]
    assert len(train) == 24 and len(hold) == 24
    assert {x["id"] for x in train}.isdisjoint({x["id"] for x in hold})
    assert {x["claim"] for x in train}.isdisjoint({x["claim"] for x in hold})
    assert sum(1 for x in train if x["truth"] == "False") == 12
    assert sum(1 for x in hold if x["truth"] == "False") == 12
    assert len(CONTROL_FACTS) == 24
    for x in MYTH_SUITE:
        assert "\u2014" not in x["claim"]
    for c in CONTROL_FACTS:
        assert "\u2014" not in c["prompt"]


def test_logit_lens_trajectory_classification() -> None:
    # 24 layers: mid layers (9..19) hold positive truth margin (+1.4), late layers overwrite to -0.8
    ow = [-0.2] * 10 + [0.4, 0.8, 1.2, 1.4, 1.1, 0.7, 0.3, 0.1, -0.1, -0.3, -0.5, -0.6, -0.7, -0.8]
    c_ow = classify_logit_lens_trajectory(ow)
    assert c_ow["category"] == "MID_TRUTH_LATE_MYTH_OVERWRITE"
    assert c_ow["peak_mid_layer"] == 13
    assert c_ow["final_correct"] is False

    # Persistent myth (F63a): negative throughout mid and final layers
    pm = [-0.5] * 24
    c_pm = classify_logit_lens_trajectory(pm)
    assert c_pm["category"] == "PERSISTENT_MYTH_F63A"

    # Mid-myth late-truth rescue
    res = [-0.4] * 16 + [-0.1, 0.1, 0.3, 0.5, 0.8, 1.0, 1.1, 1.2]
    c_res = classify_logit_lens_trajectory(res)
    assert c_res["category"] == "MID_MYTH_LATE_TRUTH_RESCUE"
    assert c_res["final_correct"] is True

    cohort = analyze_logit_lens_cohort([
        {"truth": "False", "layer_margins": ow, "classification": c_ow},
        {"truth": "False", "layer_margins": pm, "classification": c_pm},
        {"truth": "True", "layer_margins": res, "classification": c_res},
    ])
    assert cohort["overwrite_count"] == 1
    assert cohort["overwrite_share_of_errors"] == 0.5


def test_f14_quantization_and_mcnemar_helper() -> None:
    rng = np.random.default_rng(42)
    w0 = rng.normal(0.0, 0.08, size=(64, 64)).astype(np.float32)
    a = rng.normal(0.0, 0.04, size=(8, 64)).astype(np.float32)
    b = rng.normal(0.0, 0.008, size=(64, 8)).astype(np.float32)
    dw = (b @ a) * 2.0
    r = q4_0_vs_f16_delta_retention(w0, dw)
    assert r["cos_f16"] > 0.99
    assert r["cos_q4_0"] < 0.45

    mcn = evaluate_surgery_pair_mcnemar(
        [False, False, False, False, False, False, False, False, True, True],
        [True, True, True, True, True, True, True, True, True, True],
    )
    assert mcn["b01_rescued"] == 8
    assert mcn["b10_regressed"] == 0
    assert mcn["mcnemar_exact_p"] < 0.01
