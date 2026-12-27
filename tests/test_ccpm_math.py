"""Unit tests for 12-Book Mathematical OS Oracle, Halbwachs Verifier, & Bent Scatter."""
from __future__ import annotations

import pytest

from caustic.bnf_grammar import (
    compile_bicameral_os_gbnf,
    compile_bicameral_os_json_schema,
    verify_os_syscall_bnf,
)
from caustic.ccpm_kernel import RTMKernel
from caustic.ccpm_math import (
    BicameralVerifierWrapper,
    ConjugateKernelFilter,
    absorbing_deadlock_risk,
    accessible_volume_a_tau,
    bicameral_decision_gate,
    borel_cantelli_alpha_spend,
    chernoff_hoeffding_ci,
    dual_bent_canary,
    foster_lyapunov_drift_check,
    kerdock_adversarial_masks,
    mcnemar_exact_p,
    mg1_pollaczek_khinchine,
    mg1_priority_inversion_audit,
    mm1k_vout_buffer_sizing,
    nonreversible_mixing_bound,
    quartic_sharpness_phi4,
    seal_verdict_sha384,
    simpson_collapsibility_check,
    uniformize_ctmc_horizon,
    vectorial_maiorana_mcfarland_bucket,
)
from caustic.pram_scheduler import conflict_free_bucket_scatter


def test_markov_deadlock_mixing_uniformization_and_foster_lyapunov() -> None:
    # 3-state chain: 0,1 transient, 2 absorbing deadlock
    P = [
        [0.5, 0.4, 0.1],
        [0.2, 0.5, 0.3],
        [0.0, 0.0, 1.0],
    ]
    res = absorbing_deadlock_risk(P, absorbing_indices=[2])
    assert res["valid"] is True
    assert res["schur_stable"] is True
    assert abs(res["absorption_probs_B"][0][0] - 1.0) < 1e-5

    # Non-reversible 3-cycle with slight lazy stay
    P_nr = [
        [0.2, 0.7, 0.1],
        [0.1, 0.2, 0.7],
        [0.7, 0.1, 0.2],
    ]
    mix = nonreversible_mixing_bound(P_nr)
    assert 0.0 < mix["spectral_gap"] <= 1.0
    assert 0.0 <= mix["dobrushin_l1_contraction"] <= 1.0

    # CTMC uniformization rows sum to 1
    Q = [[-2.0, 2.0], [1.0, -1.0]]
    uni = uniformize_ctmc_horizon(Q, t_horizon=0.5)
    assert abs(sum(uni["P_t"][0]) - 1.0) < 1e-6

    # Foster-Lyapunov energy drops when stalled MX waiter is cleared
    k = RTMKernel()
    w1 = k.spawn_process("W1", console=1)
    w2 = k.spawn_process("W2", console=2)
    k.acquire_mx("MX_OLLAMA_NP1", w1.pid)
    k.acquire_mx("MX_OLLAMA_NP1", w2.pid)
    pre = k.snapshot_sysdat()
    k.abort_process(w1.pid)
    post = k.snapshot_sysdat()
    drift = foster_lyapunov_drift_check(pre, post, eps=0.5)
    assert drift["drift_certified"] is True
    assert drift["delta_phi"] < 0.0


def test_queueing_pk_priority_inversion_and_mm1k_vout_sizing() -> None:
    pk = mg1_pollaczek_khinchine(lam=0.25, mean_x=2.0, var_x=1.0)
    assert pk["stable"] is True and pk["rho"] == 0.5
    assert pk["expected_wait_q"] > 0.0

    # Priority inversion: light Class-1 kernel (0.1s) blocked by heavy Class-2 LLM (4.0s)
    inv = mg1_priority_inversion_audit(
        [
            {"name": "kernel_ctrl", "lam": 0.5, "mean_x": 0.1, "var_x": 0.005},
            {"name": "heavy_llm", "lam": 0.15, "mean_x": 4.0, "var_x": 2.0},
        ]
    )
    assert inv["stable"] is True
    assert inv["priority_inversion_alert"] is True

    vout = mm1k_vout_buffer_sizing(lam=4.0, mu=6.0, sla_drop=1e-3, unit_kb=4)
    assert vout["sla_met"] is True
    assert vout["recommended_maxbufsiz_kb"] >= 4


def test_bayesian_filter_kloster_gate_and_halbwachs_taint_wrapper() -> None:
    flt = ConjugateKernelFilter(num_states=3, cusum_threshold=2.0)
    alarmed = False
    for _ in range(8):
        out = flt.update_transition(0, 2, expected_fault_p=0.05, fault_state=2)
        if out["alarm"]:
            alarmed = True
    assert alarmed is True

    # Sharp single-mode action + concentrated posterior -> COMMIT
    gate_ok = bicameral_decision_gate(
        action_probs=[0.90, 0.05, 0.05],
        state_posterior=[0.85, 0.10, 0.05],
        loss_matrix=[[0.1, 2.0, 3.0], [2.0, 0.2, 2.0], [3.0, 2.0, 0.1]],
    )
    assert gate_ok["decision"] == "COMMIT"
    assert gate_ok["a_tau"] == 1
    assert gate_ok["phi_4"] >= 0.85

    # Split 2-mode ambiguity -> GATHER_MORE
    gate_amb = bicameral_decision_gate(
        action_probs=[0.48, 0.48, 0.04],
        state_posterior=[0.50, 0.45, 0.05],
        loss_matrix=[[0.1, 2.0, 3.0], [2.0, 0.2, 2.0], [3.0, 2.0, 0.1]],
    )
    assert gate_amb["decision"] == "GATHER_MORE"

    # Halbwachs synchronous wrapper blocks pf_keep abort & tainted privileged sink
    k = RTMKernel()
    snap = k.snapshot_sysdat()
    vout_pid = next(p["pid"] for p in snap["processes"] if p["name"] == "VOUT0")
    wrap = BicameralVerifierWrapper()

    v_rsp = wrap.verify_proposal({"svc": "RTM_ABORT", "args": {"pid": vout_pid}}, snap)
    assert v_rsp["allowed"] is False
    assert len(v_rsp["hot_gate_sha256"]) == 64
    assert v_rsp["receipt_sha384"] is None
    assert v_rsp["sha384_deferred"] is True
    batched_sha384 = seal_verdict_sha384(v_rsp)
    assert len(batched_sha384) == 96
    v_eager = wrap.verify_proposal(
        {"svc": "RTM_ABORT", "args": {"pid": vout_pid}}, snap, include_sha384=True
    )
    assert len(v_eager["receipt_sha384"]) == 32
    assert v_eager["sha384_deferred"] is False
    assert seal_verdict_sha384(v_eager)[:32] == v_eager["receipt_sha384"]
    assert any("PROTECTED_RSP" in x for x in v_rsp["violations"])

    v_taint = wrap.verify_proposal(
        {"svc": "BDOS_DSKRESET", "args": {"drive": "A", "pid": 9}},
        snap,
        tainted_sources=["untrusted_console"],
        human_approved=True,
    )
    assert v_taint["allowed"] is False
    assert any("ABLATION_TAINT" in x for x in v_taint["violations"])


def test_bent_functions_nyberg_bound_kerdock_and_bnf_eval_stats() -> None:
    # Nyberg bound enforcement
    with pytest.raises(ValueError, match="Nyberg bound"):
        vectorial_maiorana_mcfarland_bucket(7, n_bits=8, m_bits=5)

    # Exact Perfect-Nonlinear (PN) differential uniformity: for EVERY nonzero input
    # difference a in 1..255 and EVERY output difference b in 0..15,
    # |{u : F(u ^ a) ^ F(u) == b}| == 2^(8-4) == 16! (Nyberg/Tokareva theorem)
    table = [vectorial_maiorana_mcfarland_bucket(u, n_bits=8, m_bits=4) for u in range(256)]
    for a in (1, 7, 16, 42, 128, 255):
        diff_counts = [0] * 16
        for u in range(256):
            diff_counts[table[u ^ a] ^ table[u]] += 1
        assert all(c == 16 for c in diff_counts)

    # PRAM bent scatter integration (total items conserved across all 16 buckets)
    scattered, offsets = conflict_free_bucket_scatter(list(range(256)), lambda x: x, 16, use_bent_scatter=True)
    assert len(scattered) == 256
    assert offsets[0] == 0 and offsets[-1] == 256
    assert sum(offsets[i + 1] - offsets[i] for i in range(16)) == 256

    canary = dual_bent_canary(0xA)
    assert canary["is_bent"] is True and canary["involutive_self_dual"] is True

    kerd = kerdock_adversarial_masks(4)
    assert kerd["min_hamming_distance"] == kerd["expected_min_distance"] == 8

    # Eval stats & OS BNF
    ci = chernoff_hoeffding_ci(90, 100)
    assert ci["low"] < 0.90 < ci["high"]
    assert borel_cantelli_alpha_spend(1) > borel_cantelli_alpha_spend(2)
    assert simpson_collapsibility_check({"S1": (70, 30), "S2": (70, 30)})["collapsible"] is True
    assert mcnemar_exact_p(25, 0) < 1e-6

    gbnf = compile_bicameral_os_gbnf()
    schema = compile_bicameral_os_json_schema()
    assert "SYSTAT_READ" in gbnf and 'svc-name ::= "\\"" (' in gbnf and "ABSTAIN" in schema["properties"]["svc"]["enum"]
    assert verify_os_syscall_bnf({"svc": "SYSTAT_READ", "args": {"mode": "O"}, "rationale": "ok"})["bnf_valid"] is True
    assert verify_os_syscall_bnf({"svc": "SHELL_EXEC", "args": {}, "rationale": "bad"})["bnf_valid"] is False
