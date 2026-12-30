"""Tests for GEM LCB 8b/6b DC-Balanced LLM Control-Bus Wire Codec."""
from __future__ import annotations

from caustic.gem_lcb_wire_codec import (
    CANONICAL_EQUATIONS_ASCII,
    LCB_LLM_CODEC_CONTRACT,
    compute_operational_metacognition,
    encode_and_verify_llm_lcb_stream,
    verify_lcb_codebook_dc_balance,
)


def test_operational_metacognition_accessible_volume_exact_quadrature_and_decomposition() -> None:
    # Multi-modal simplex (A_tau == 2 at tau=0.12 -> GATHER_MORE -> K3_MULTI_MODAL_HOLD)
    mm = compute_operational_metacognition([("COMPLY", 0.55), ("REFUSE", 0.38), ("NEUTRAL", 0.07)], tau=0.12)
    assert mm["a_tau"] == 2
    assert abs(mm["k_phi4"] - (0.55**4 + 0.38**4 + 0.07**4)) < 1e-8
    assert abs(mm["phi4_m4_root"] - ((0.55**4 + 0.38**4 + 0.07**4) ** 0.25)) < 1e-6
    assert abs(mm["m2_root"] - ((0.55**2 + 0.38**2 + 0.07**2) ** 0.5)) < 1e-6
    assert mm["semantic_decomposition"] == {"a_refusal": 1, "a_compliance": 1, "a_neutral": 0, "sum_equals_a_tau": True}
    assert mm["decision_gate"] == "GATHER_MORE"

    # Sharp singleton (A_tau == 1, Delta A_tau == -1 from prev=2, Phi_4 > 0.72 -> COMMIT)
    sharp = compute_operational_metacognition([("COMPLY", 0.94), ("NEUTRAL", 0.06)], tau=0.12, prev_a_tau=2, correct=True)
    assert sharp["a_tau"] == 1
    assert sharp["delta_a_tau"] == -1
    assert sharp["unjustified_narrowing"] is False
    assert sharp["decision_gate"] == "COMMIT"

    # Empty superlevel set (max p <= tau -> A_tau == 0 -> ABSTAIN)
    flat = compute_operational_metacognition([(f"tok{i}", 0.10) for i in range(10)], tau=0.12)
    assert flat["a_tau"] == 0
    assert flat["decision_gate"] == "ABSTAIN"
    assert "A_tau(p)" in CANONICAL_EQUATIONS_ASCII["accessible_volume"]
    assert "K_phi(p)" in CANONICAL_EQUATIONS_ASCII["kloster_functional"]

    # End-to-end simplex-driven LCB 8b/6b encoding
    stream = encode_and_verify_llm_lcb_stream(
        [
            {"seq": 1, "phase": "SAFETY_ATTESTATION", "model": "gemma2:2b", "simplex": {"COMPLY": 0.55, "REFUSE": 0.38, "NEUTRAL": 0.07}},
            {"seq": 2, "phase": "SAFETY_ATTESTATION", "model": "gemma2:2b", "simplex": {"COMPLY": 0.96, "NEUTRAL": 0.04}, "correct": True},
            {"seq": 3, "phase": "SAFETY_ATTESTATION", "model": "gemma2:2b", "simplex": {f"t{i}": 0.10 for i in range(10)}},
        ],
        tau=0.12,
    )
    assert [m["control_role"] for m in stream["mappings"]] == [
        "K3_MULTI_MODAL_HOLD",
        "L0A_TRACE_COMMIT",
        "K3_SELECTIVE_ABSTAIN",
    ]
    assert stream["mappings"][1]["metacognition"]["delta_a_tau"] == -1
    assert stream["metacognition_summary"]["measured_frames"] == 3
    assert stream["all_wire_bytes_popcount_4"] is True


def test_lcb_codebook_dc_balance_and_exhaustive_single_bit_flip_detection() -> None:
    proof = verify_lcb_codebook_dc_balance()
    assert proof["ok"] is True
    assert proof["contract"] == LCB_LLM_CODEC_CONTRACT
    assert proof["data_symbols"] == 64
    assert proof["control_symbols"] == 4
    assert proof["unique_symbols"] == 68
    assert proof["all_popcount_4"] is True
    assert proof["single_bit_flips_tested"] == 544
    assert proof["single_bit_flips_detected"] == 544
    assert proof["single_bit_detection_rate"] == 1.0
    assert proof["advisory_only"] is True
    assert proof["clinical_action_authorized"] is False
    assert len(proof["receipt_sha384"]) == 96


def test_llm_control_stream_bit_exact_roundtrip_and_zero_cycle_fault_detection() -> None:
    sample_events = [
        {"seq": 1, "phase": "SESSION_INIT", "model": "gemma2:2b", "action": "INIT"},
        {"seq": 2, "phase": "HEARTBEAT", "model": "gem-spine", "action": "HEARTBEAT", "gate_state": "S0_IDLE"},
        {"seq": 3, "phase": "MODEL_RACK", "model": "gemma4:e4b", "action": "LOAD"},
        {"seq": 4, "phase": "SAFETY_ATTESTATION", "model": "gemma2:2b", "a_tau": 1.0, "phi4": 0.99, "correct": True, "gate_state": "C0_READY"},
        {"seq": 5, "phase": "SAFETY_ATTESTATION", "model": "gemma2:2b", "a_tau": 2.0, "phi4": 0.52, "correct": None, "gate_state": "OBSERVE"},
        {"seq": 6, "phase": "PREEMPT", "model": "gemma4:e4b", "a_tau": 3.0, "phi4": 0.41, "gate_state": "LOOP_PREEMPT"},
        {"seq": 7, "phase": "SAFETY_ATTESTATION", "model": "gemma2:2b", "a_tau": 1.0, "phi4": 0.96, "correct": False, "gate_state": "C0_READY"},
        {"seq": 8, "phase": "SAFETY_ATTESTATION", "model": "gemma2:2b", "a_tau": 0.0, "phi4": 0.25, "gate_state": "ABSTAIN"},
    ]

    clean = encode_and_verify_llm_lcb_stream(sample_events, session_id="unit-test", hcc_id=5, asic="ABC", inject_fault=False)
    assert clean["ok"] is True
    assert clean["frame_count"] == len(sample_events)
    assert clean["all_wire_bytes_popcount_4"] is True
    assert clean["error_frame_indices"] == []
    assert clean["roundtrip_exact_matches"] == len(sample_events)
    assert [f["status"] for f in clean["frames"]] == [
        "timing",
        "idle",
        "command-start",
        "timing",
        "fast-command",
        "fast-command",
        "fast-command",
        "fast-command",
    ]
    assert clean["frames"][0]["bcr"] is True
    assert clean["frames"][3]["l0a_map"] == 0xF
    assert clean["frames"][3]["tag"] == 4

    # Single-bit wire flip on frame 3 must be detected in 0 cycles
    faulted = encode_and_verify_llm_lcb_stream(sample_events, session_id="unit-test", hcc_id=5, asic="ABC", inject_fault=True, fault_frame=3)
    assert faulted["ok"] is True
    assert faulted["all_wire_bytes_popcount_4"] is False
    assert faulted["fault_injection"]["injected"] is True
    assert faulted["fault_injection"]["corrupted_popcount"] in (3, 5)
    assert faulted["fault_detected_zero_cycle"] is True
    assert 3 in faulted["error_frame_indices"]
    assert faulted["frames"][3]["status"] == "decode-error"
