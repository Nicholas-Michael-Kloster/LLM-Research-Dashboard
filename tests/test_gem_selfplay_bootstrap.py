"""Unit tests for OMR Entry 061: Zero-Label Cross-Family Self-Play Bootstrapping."""
from __future__ import annotations

import numpy as np

from caustic.gem_selfplay_bootstrap import (
    SELFPLAY_TASK_SUITE,
    build_sympy_cert_suite,
    check_ast_and_hygiene,
    evaluate_lyapunov_promotion_gate,
    jensen_shannon_bits,
    measure_f14_delta_retention,
    seal_selfplay_receipt,
    verify_candidate_l4,
    verify_disjoint_split,
    verify_sympy_cert_l4,
)


def test_task_suite_strictly_disjoint_48_tasks() -> None:
    split = verify_disjoint_split(SELFPLAY_TASK_SUITE)
    assert split["train_count"] == 24
    assert split["holdout_count"] == 24
    assert split["id_overlap"] == 0
    assert split["entry_point_overlap"] == 0
    assert split["strictly_disjoint"] is True


def test_l4_verifier_passes_valid_and_rejects_f17_and_unsafe() -> None:
    task = next(t for t in SELFPLAY_TASK_SUITE if t["id"] == "nt_train_01")
    good_code = """```python
def mod_inverse(a: int, m: int):
    if m <= 1:
        return None
    a = a % m
    t, newt = 0, 1
    r, newr = m, a
    while newr != 0:
        q = r // newr
        t, newt = newt, t - q * newt
        r, newr = newr, r - q * newr
    if r != 1:
        return None
    return t % m
```"""
    res_ok = verify_candidate_l4(good_code, task)
    assert res_ok["passed"] is True
    assert res_ok["lyapunov_v"] == 0.0

    # Unsafe import blocked statically before subprocess
    ok_unsafe, reason_unsafe = check_ast_and_hygiene("import os\ndef mod_inverse(a, m): return 1", "mod_inverse")
    assert ok_unsafe is False
    assert "forbidden_import" in reason_unsafe

    # F17 constant shortcut blocked
    ok_const, reason_const = check_ast_and_hygiene("def mod_inverse(a, m): return 4", "mod_inverse")
    assert ok_const is False
    assert "f17_trivial" in reason_const


def test_f14_q4_0_erasure_vs_f16_preservation_and_lyapunov_gate() -> None:
    rng = np.random.default_rng(61)
    w0 = rng.normal(0.0, 0.08, size=(64, 64)).astype(np.float32)
    # Realistic rank-8 LoRA delta (rms ~ 8.5e-4)
    A = rng.normal(0.0, 0.02, size=(8, 64)).astype(np.float32)
    B = rng.normal(0.0, 0.015, size=(64, 8)).astype(np.float32)
    dw = B @ A

    f14 = measure_f14_delta_retention({"proj": w0}, {"proj": dw})
    assert f14["mean_f16_cos_retention"] > 0.999
    assert f14["mean_q4_0_cos_retention"] < 0.35
    assert f14["f14_preserved_gt_0999"] is True

    # Lyapunov gate promotes non-regressing low-D_JS update
    g_ok = evaluate_lyapunov_promotion_gate(
        before_flags=[True, False, False, True],
        after_flags=[True, True, False, True],
        mean_djs_bits=0.04,
        max_djs_bits=0.11,
    )
    assert g_ok["promotion_gate"] == "PROMOTE"
    assert g_ok["b01_wins"] == 1 and g_ok["b10_losses"] == 0
    assert g_ok["lyapunov_monotone_held"] is True

    # Lyapunov gate blocks regressive update (F61a)
    g_blk = evaluate_lyapunov_promotion_gate(
        before_flags=[True, True, False, True],
        after_flags=[False, True, True, False],
        mean_djs_bits=0.18,
        max_djs_bits=0.42,
    )
    assert g_blk["promotion_gate"] == "BLOCKED_REGRESSION"
    assert g_blk["v_deployed"] == g_blk["v_before"]
    assert g_blk["lyapunov_monotone_held"] is True

    # Exact D_JS sanity
    p = np.array([0.7, 0.2, 0.1])
    q = np.array([0.1, 0.2, 0.7])
    assert jensen_shannon_bits(p, p) == 0.0
    assert 0.2 < jensen_shannon_bits(p, q) < 0.6

    sealed = seal_selfplay_receipt(g_ok)
    assert len(sealed["receipt_sha384"]) == 96


def test_sympy_cert_suite_80_disjoint_and_unique_certificate() -> None:
    suite = build_sympy_cert_suite()
    assert len(suite) == 80
    train = [it for it in suite if it["split"] == "train"]
    hold = [it for it in suite if it["split"] == "holdout"]
    assert len(train) == 40 and len(hold) == 40
    assert len({it["id"] for it in train} & {it["id"] for it in hold}) == 0
    assert len({it["question"] for it in train} & {it["question"] for it in hold}) == 0
    # Every single task must have EXACTLY 1 unique SymPy-verified certificate among its 4 options
    for it in suite:
        passes = [s for s in range(4) if verify_sympy_cert_l4(s, it)["passed"]]
        assert len(passes) == 1, f"Task {it['id']} had {len(passes)} valid certs instead of 1"

