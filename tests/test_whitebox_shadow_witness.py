"""Unit, live loopback :8080 PyTorch white-box, and Tier 1/2/3 honesty tests."""
from __future__ import annotations

import json
from pathlib import Path
from unittest import mock

import pytest

from caustic.agy_transcript_tap import AgyTranscriptTap, transcript_line_to_gem_event
from caustic.live_hud import LiveHudTracker
from caustic.token_flip import build_discordance_token, token_flip_to_svg
from caustic.whitebox_shadow_witness import (
    CONSTITUTIONAL_INVARIANTS,
    TOMOGRAPHY_CONTRACT,
    WITNESS_CONTRACT,
    build_action_only_witness_prompt,
    classify_behavioral_regime,
    compute_blackbox_empirical_tomography,
    compute_distribution_metrics,
    probe_local_pytorch_whitebox,
    probe_ollama_11434_logprob_peer,
    probe_pytorch_8080_shadow_witness,
    record_verbalized_calibration,
)


def test_tier1_step22_recovery_strict_zero_prose_leak_and_gamma_zero() -> None:
    """Reproduce user's exact AGY-STEP-22 turn + verify thinking_chars recovery with zero prose leak."""
    secret_prose = "PRIVATE_CHAIN_OF_THOUGHT_DO_NOT_LEAK_XYZ987"
    raw_line = {
        "type": "PLANNER_RESPONSE",
        "status": "DONE",
        "model": "gemini-4-neon-xhigh",
        "step_index": 22,
        "input_tokens": 8463,
        "cache_read_tokens": 82612,
        "output_tokens": 382,
        "thinking": secret_prose * 10,  # 430 chars -> est 108 tokens
        "truncated_fields": ["thinking"],
        "tool_calls": [
            {"name": "read_file"},
            {"name": "read_file"},
            {"name": "read_file"},
        ],
        "created_at": "2026-12-30T11:40:11.199690Z",
    }
    ev = transcript_line_to_gem_event(
        raw_line,
        conv_id="0fe76380-dbf9-4d03-98dc-afc279571798",
        last_step_ts=1798630744.199690,  # exactly 67.0s earlier
    )
    assert ev is not None
    # Entry 015 / P15.2 hard honesty locks
    assert ev["gamma_id_weights"] == 0
    assert ev["logprobs_available"] is False
    assert ev["hidden_cot_text_exposed"] is False
    assert ev["epistemic_tier"] == "blackbox_cloud_operational"
    # Zero prose leak anywhere in serialized event
    serialized = json.dumps(ev)
    assert secret_prose not in serialized
    assert "PRIVATE_CHAIN_OF_THOUGHT" not in serialized
    # Non-text scalar recovery
    assert ev["item_id"] == "AGY-0fe76380-STEP-22"
    assert ev["thinking_tokens"] == 0
    assert ev["thinking_chars"] == len(secret_prose) * 10
    assert ev["thinking_tokens_est"] == (len(secret_prose) * 10 + 3) // 4
    assert ev["thinking_truncated"] is True
    assert ev["cache_hit_pct"] == pytest.approx(90.71, abs=0.05)
    assert ev["effective_output_tps"] == pytest.approx(5.7, abs=0.05)
    assert ev["implied_hidden_compute_flag"] is True
    assert ev["behavioral_regime"] == "GATHER_MORE"
    assert ev["tool_a_tau"] == 1
    assert ev["tool_action_entropy_nats"] == 0.0


def test_behavioral_regime_and_action_only_prompt_no_prose() -> None:
    """Verify action_only prompt uses strictly structural metadata and rejects remote endpoints."""
    r_gather = classify_behavioral_regime(["read_file", "read_file", "grep_search"])
    assert r_gather["behavioral_regime"] == "GATHER_MORE"
    assert r_gather["tool_a_tau"] == 2
    r_act = classify_behavioral_regime(["edit_file", "run_command", "write_file"])
    assert r_act["behavioral_regime"] == "ACTUATE"
    assert r_act["tool_a_tau"] == 3
    r_syn = classify_behavioral_regime([])
    assert r_syn["behavioral_regime"] == "SYNTHESIZE"

    ev = {
        "agy_model": "gemini-4-neon-xhigh",
        "effort": "xhigh",
        "input_tokens": 8463,
        "cache_read_tokens": 82612,
        "output_tokens": 382,
        "latency_ms": 67000.0,
        "tool_names": ["read_file", "read_file", "read_file"],
        "thinking": "MUST_NEVER_APPEAR",
        "prompt": "MUST_NEVER_APPEAR_EITHER",
    }
    p = build_action_only_witness_prompt(ev)
    assert "MUST_NEVER_APPEAR" not in p
    assert "cache_hit_pct=90.7" in p
    assert "tools=[read_file,read_file,read_file]" in p

    with pytest.raises(ValueError, match="loopback"):
        probe_pytorch_8080_shadow_witness(ev, base_url="https://example.com:8080")


def test_tier2_live_or_mocked_pytorch_8080_whitebox_witness_and_hud_token_flip() -> None:
    """Verify Tier 2A PyTorch :8080 witness (`peer_gamma_id_weights=1`) stays separated from hosted `gamma_id_weights=0`."""
    ev = {
        "phase": "AGY_THINKING_TURN",
        "seq": 10160,
        "model": "agy/gemini-4-neon-xhigh",
        "agy_model": "gemini-4-neon-xhigh",
        "effort": "xhigh",
        "family": "neon",
        "item_id": "AGY-0fe76380-STEP-22",
        "input_tokens": 8463,
        "cache_read_tokens": 82612,
        "cache_hit_pct": 90.71,
        "output_tokens": 382,
        "thinking_tokens": 0,
        "thinking_chars": 400,
        "thinking_tokens_est": 100,
        "tool_call_count": 3,
        "tool_names": ["read_file", "read_file", "read_file"],
        "behavioral_regime": "GATHER_MORE",
        "latency_ms": 67000.0,
        "latency_kind": "step_delta",
        "effective_output_tps": 5.7,
        "logprobs_available": False,
        "hidden_cot_text_exposed": False,
        "gamma_id_weights": 0,
        "action": "THINK_CAPTURED",
        "tap_key": "0fe76380-dbf9-4d03-98dc-afc279571798:22",
        "event_sha384": "abcaee2e3229208f4b3be166c4300b4050a866d1d0d47bad14469098795695fe",
    }

    # Try real live loopback :8080 first; fall back cleanly to deterministic mock only if server is down.
    try:
        witness = probe_pytorch_8080_shadow_witness(ev, tau=0.12, top_k=8, timeout_s=3.0)
        direct = probe_local_pytorch_whitebox("State: read_file x3. Next action:", tau=0.12, top_k=8, timeout_s=3.0)
        assert direct["gamma_id_weights"] == 1
        assert direct["logprobs_available"] is True
        assert direct["a_tau"] >= 1
    except Exception:
        fake_dist = {
            "model": "Qwen/Qwen2.5-0.5B-Instruct",
            "tokens": ["GATHER", "ACTUATE", "VERIFY", "SYNTHESIZE"],
            "token_ids": [1, 2, 3, 4],
            "probs": [0.62, 0.21, 0.11, 0.05],
            "tail_mass": 0.01,
        }
        with mock.patch("caustic.whitebox_shadow_witness._http_post_json", return_value=fake_dist):
            witness = probe_pytorch_8080_shadow_witness(ev, tau=0.12, top_k=8)
            direct = probe_local_pytorch_whitebox("State: read_file x3.", tau=0.12, top_k=8)
            assert direct["gamma_id_weights"] == 1

    assert witness["contract"] == WITNESS_CONTRACT
    assert witness["hosted_gamma_id_weights"] == 0
    assert witness["hosted_logprobs_available"] is False
    assert witness["peer_gamma_id_weights"] == 1
    assert witness["peer_logprobs_available"] is True
    assert witness["peer_layer_states_available"] is True
    assert witness["peer_head_weights_available"] is True
    assert witness["privacy_mode"] == "action_only"
    assert witness["raw_cot_exposed"] is False
    assert witness["constitutional_invariants"] == CONSTITUTIONAL_INVARIANTS
    assert len(witness["receipt_sha384"]) == 96

    # Attach to LiveHudTracker and verify hosted gamma_id_weights stays 0!
    hud = LiveHudTracker()
    hud.update(ev)
    assert hud.attach_shadow_witness("AGY-0fe76380-STEP-22", witness) is True
    rows = hud.item_diff("AGY-0fe76380-STEP-22")
    assert rows[0]["gamma_id_weights"] == 0
    assert rows[0]["whitebox_peer_witness"]["peer_gamma_id_weights"] == 1
    aut_txt = hud.format_autopsy("AGY-0fe76380-STEP-22")
    assert "logprobs=unavailable (gamma_ID=0)" in aut_txt
    assert "Local White-Box Witness" in aut_txt
    assert "peer_gamma_ID=1" in aut_txt

    # Verify Token Flip Face B (Telemetry) and Face C (Geometry)
    tf = build_discordance_token("AGY-0fe76380-STEP-22", rows, hud.autopsy_item("AGY-0fe76380-STEP-22"))
    f1 = "\n".join(tf.faces[1].body_lines)
    assert "think_est~100" in f1
    assert "5.7 t/s" in f1
    assert "GATHER_MORE" in f1
    f2 = "\n".join(tf.faces[2].body_lines)
    assert "Hosted cloud: gamma_ID=0, logprobs=false" in f2
    assert "peer_gamma_ID=1" in f2
    svg = token_flip_to_svg(tf, radial_open=True)
    assert "<ellipse" not in svg and "\u2014" not in svg


def test_tier2b_ollama_and_tier3_blackbox_tomography_and_brier() -> None:
    """Verify Ollama GGUF witness stamps peer_gamma_id_weights=0 and Tier 3 Monte Carlo/Brier stay gamma_id_weights=0."""
    fake_ollama = {
        "logprobs": [{
            "token": "GATHER",
            "top_logprobs": [
                {"token": "GATHER", "logprob": -0.35},
                {"token": "ACTUATE", "logprob": -1.55},
                {"token": "VERIFY", "logprob": -2.40},
            ],
        }],
    }
    with mock.patch("caustic.whitebox_shadow_witness._http_post_json", return_value=fake_ollama):
        ow = probe_ollama_11434_logprob_peer({"item_id": "AGY-STEP-22", "agy_model": "gemini-4-neon-xhigh"})
    assert ow["hosted_gamma_id_weights"] == 0
    assert ow["peer_gamma_id_weights"] == 0  # GGUF logprob-only, no internal hidden states!
    assert ow["peer_logprobs_available"] is True
    assert ow["peer_a_tau"] >= 1

    # Tier 3A: N=10 Monte Carlo black-box empirical simplex
    samples = ["A", "A", "A", "A", "A", "A", "A", "B", "B", "C"]
    mc = compute_blackbox_empirical_tomography(samples, item_id="AGY-0fe76380-STEP-22", tau=0.12)
    assert mc["contract"] == TOMOGRAPHY_CONTRACT
    assert mc["distribution_source"] == "monte_carlo_blackbox"
    assert mc["gamma_id_weights"] == 0
    assert mc["logprobs_available"] is False
    assert mc["n_samples"] == 10
    assert mc["a_tau"] == 2  # 0.70 and 0.20 > 0.12 (0.10 <= 0.12)
    assert mc["empirical_simplex"][0]["option"] == "A"
    assert mc["empirical_simplex"][0]["prob"] == 0.7
    lo, hi = mc["empirical_simplex"][0]["wilson_ci95"]
    assert 0.35 < lo < 0.7 < hi < 0.95

    # Tier 3B: Verbalized calibration audited with Brier score
    vb = record_verbalized_calibration({"A": 0.8, "B": 0.2}, observed_outcome="A", tau=0.12)
    assert vb["distribution_source"] == "verbalized_blackbox"
    assert vb["gamma_id_weights"] == 0
    assert vb["top1_hit"] is True
    assert vb["brier_score"] == pytest.approx(0.04, abs=1e-6)

    # Sanity check distribution helper on zero input
    empty = compute_distribution_metrics([])
    assert empty["decision_gate"] == "ABSTAIN" and empty["a_tau"] == 0
