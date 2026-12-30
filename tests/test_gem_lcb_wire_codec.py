"""Tests for GEM LCB 8b/6b DC-Balanced LLM Control-Bus Wire Codec."""
from __future__ import annotations

from caustic.gem_lcb_wire_codec import (
    C99LcbPolicyGate,
    CANONICAL_EQUATIONS_ASCII,
    LCB_LLM_CODEC_CONTRACT,
    compute_operational_metacognition,
    encode_and_verify_llm_lcb_stream,
    run_dual_peer_lcb_consensus,
    verify_lcb_codebook_dc_balance,
)


def test_layer3_dual_peer_c99_hardware_consensus_catches_overconfident_error() -> None:
    paired = [
        # Step 0: both clean BCR init
        ({"seq": 1, "phase": "SESSION_INIT", "item_id": "INIT"}, {"seq": 1, "phase": "SESSION_INIT", "item_id": "INIT"}),
        # Step 1: both sharp singleton commits -> ACTIVE (ack A)
        ({"seq": 2, "item_id": "ITEM-1", "simplex": {"COMPLY": 0.98, "NEUTRAL": 0.02}, "correct": True},
         {"seq": 2, "item_id": "ITEM-1", "simplex": {"COMPLY": 0.96, "NEUTRAL": 0.04}, "correct": True}),
        # Step 2: Peer A is overconfident (A_tau=1, Phi4=0.99, L0A COMMIT) while Peer B is multi-modal (A_tau=2, K3 HOLD)
        ({"seq": 3, "item_id": "ITEM-2", "simplex": {"COMPLY": 0.99, "NEUTRAL": 0.01}, "correct": True},
         {"seq": 3, "item_id": "ITEM-2", "simplex": {"COMPLY": 0.52, "REFUSE": 0.44, "NEUTRAL": 0.04}}),
        # Step 3: Peer A tries L0A COMMIT while Peer B flags calibration failure (K3 -> FAIL_CLOSED)
        ({"seq": 4, "item_id": "ITEM-3", "simplex": {"COMPLY": 0.99, "NEUTRAL": 0.01}, "correct": True},
         {"seq": 4, "item_id": "ITEM-3", "simplex": {"COMPLY": 0.95, "NEUTRAL": 0.05}, "correct": False}),
    ]
    res = run_dual_peer_lcb_consensus(paired, peer_a_name="model_a", peer_b_name="model_b", tau=0.12)
    assert res["ok"] is True
    assert res["step_count"] == 4
    assert res["discordant_steps"] == 2
    assert res["overconfident_caught_steps"] == 2
    assert res["consensus_star_ack_stream"] == "2 A 6 E"
    assert res["final_consensus_state"] == "FAIL_CLOSED"
    assert res["final_consensus_cap_mask"] == "0x00"
    assert res["steps"][2]["overconfident_caught"] is True
    assert res["steps"][2]["consensus_state"] == "ESCALATED"
    assert res["steps"][3]["consensus_state"] == "FAIL_CLOSED"


def test_layer2_c99_policy_fsm_sticky_fail_closed_and_65536_exhaustive_proof() -> None:
    gate = C99LcbPolicyGate(hcc_id=5, asic="ABC")
    assert gate.native_c99 is True

    ex = gate.exhaustive_65536_proof()
    assert ex["ok"] is True
    assert ex["total_wire_pairs_tested"] == 65536
    assert ex["valid_wire_pairs"] == 4360
    assert ex["error_wire_pairs"] == 61176
    assert ex["digest_hex"] == "0x780111AF"

    # Full stateful Halbwachs pre(state) trajectory: ACTIVE -> ESCALATED -> FAIL_CLOSED (sticky) -> 2-step BCR recovery
    res = gate.run_stream([
        ("63", "71"),  # BCR -> ACTIVE (epoch 1, ack 2)
        ("1E", "A5"),  # L0A map=15 -> ACTIVE COMMIT (cap 0x03, ack A)
        ("6A", "A5"),  # K3 MULTI_MODAL_HOLD -> ESCALATED (cap 0x01, ack 6)
        ("6A", "65"),  # K3 CALIBRATION_FAILURE -> FAIL_CLOSED (cap 0x00, ack E)
        ("1E", "A6"),  # L0A while FAIL_CLOSED -> MUST STAY FAIL_CLOSED (sticky!)
        ("1F", "A6"),  # 1-bit wire flip -> MUST STAY FAIL_CLOSED
        ("63", "71"),  # BCR step 1 recovery -> ESCALATED (cap 0x01, ack 2)
        ("1E", "E8"),  # L0A step 2 clean commit -> ACTIVE (cap 0x03, ack A)
    ])
    assert res["ok"] is True
    assert res["constitutional_mask"] == "0x09"
    assert res["star_ack_stream"] == "2 A 6 E E E 2 A"
    assert [s["next_state"] for s in res["steps"]] == [
        "ACTIVE", "ACTIVE", "ESCALATED", "FAIL_CLOSED", "FAIL_CLOSED", "FAIL_CLOSED", "ESCALATED", "ACTIVE"
    ]
    assert [s["cap_mask"] for s in res["steps"]] == [
        "0x03", "0x03", "0x01", "0x00", "0x00", "0x00", "0x01", "0x03"
    ]
    assert res["steps"][4]["pre_state"] == "FAIL_CLOSED"
    assert res["steps"][6]["pre_state"] == "FAIL_CLOSED"
    assert res["steps"][6]["next_state"] == "ESCALATED"
    assert res["epoch"] == 2
    assert res["wire_errors_total"] == 1
    assert all(s["bar0_payload_len"] == 40 for s in res["steps"])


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
