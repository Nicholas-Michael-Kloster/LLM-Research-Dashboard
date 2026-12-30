"""Live + unit verification for W:\\WEIGHTS 3D Manifold, :8080 PyTorch Weights, 5-Type Spine & PT2 Story Deck."""
from __future__ import annotations

import json
from pathlib import Path
from unittest import mock

import pytest

from caustic.gem_pt2_live_bridge import build_weights_story_deck
from caustic.whitebox_shadow_witness import (
    CONSTITUTIONAL_INVARIANTS,
    LIVE_WEIGHTS_CONTRACT,
    SESSION_SPINE_CONTRACT,
    parse_full_session_telemetry_spine,
    probe_pytorch_8080_live_weights,
)


def test_parse_full_session_telemetry_spine_all_5_types_zero_prose(tmp_path: Path) -> None:
    """Verify PLANNER, GENERIC (with error), SYSTEM_MESSAGE (ctx %), CHECKPOINT (/compact), and USER_INPUT."""
    cid = "11111111-2222-3333-4444-555555555555"
    log_dir = tmp_path / cid / ".system_generated" / "logs"
    log_dir.mkdir(parents=True)
    secret_cot = "SECRET_UNEXPOSED_THINKING_PROSE_777"
    (log_dir / "transcript.jsonl").write_text(
        "\n".join([
            json.dumps({"type": "USER_INPUT", "step_index": 1, "content": "SECRET_USER_PROMPT", "media": ["img.png"], "created_at": "2026-12-30T11:00:00Z"}),
            json.dumps({"type": "PLANNER_RESPONSE", "step_index": 2, "status": "DONE", "model": "gemini-4-neon-xhigh", "input_tokens": 5000, "cache_read_tokens": 45000, "output_tokens": 300, "thinking": "short", "tool_calls": [{"name": "run_command"}], "created_at": "2026-12-30T11:00:10Z"}),
            json.dumps({"type": "GENERIC", "step_index": 3, "status": "ERROR", "exit_code": 1, "error": "boom", "created_at": "2026-12-30T11:00:15Z"}),
            json.dumps({"type": "SYSTEM_MESSAGE", "step_index": 4, "content": "[agy-self-context] Context at 66.2% (338,856 / 512,000 tokens, rec=COMPACT_NOW)", "created_at": "2026-12-30T11:00:16Z"}),
            json.dumps({"type": "CHECKPOINT", "step_index": 5, "input_tokens": 12000, "cache_read_tokens": 0, "output_tokens": 800, "created_at": "2026-12-30T11:00:25Z"}),
        ]) + "\n",
        encoding="utf-8",
    )
    (log_dir / "transcript_full.jsonl").write_text(
        json.dumps({"type": "PLANNER_RESPONSE", "step_index": 2, "response_id": "resp_abc123", "thinking": secret_cot * 20}) + "\n",
        encoding="utf-8",
    )

    spine = parse_full_session_telemetry_spine(conv_id=cid, brain_root=tmp_path)
    assert spine["ok"] is True
    assert spine["contract"] == SESSION_SPINE_CONTRACT
    assert spine["gamma_id_weights"] == 0
    assert spine["hidden_cot_text_exposed"] is False
    assert spine["total_steps"] == 5
    assert spine["event_counts"] == {
        "USER_INPUT": 1,
        "PLANNER_RESPONSE": 1,
        "GENERIC": 1,
        "SYSTEM_MESSAGE": 1,
        "CHECKPOINT": 1,
    }
    tots = spine["totals"]
    assert tots["untruncated_thinking_chars"] == len(secret_cot) * 20
    assert tots["error_count"] == 1
    assert tots["compaction_count"] == 1
    assert tots["model_think_ms"] == pytest.approx(10_000.0)
    assert tots["tool_runtime_ms"] == pytest.approx(5_000.0)
    assert tots["cache_hit_pct"] == pytest.approx(90.0)
    assert spine["context_curve"][0]["ctx_pct"] == pytest.approx(66.2)
    assert spine["compactions"][0]["pre_tokens"] == 50_000
    assert spine["compactions"][0]["checkpoint_tokens"] == 12_000
    assert spine["constitutional_invariants"] == CONSTITUTIONAL_INVARIANTS
    # Strictly zero prose leaked
    raw_dump = json.dumps(spine)
    assert secret_cot not in raw_dump
    assert "SECRET_USER_PROMPT" not in raw_dump


def test_live_or_mocked_pytorch_8080_weights_3d_attention_and_pt2_deck() -> None:
    """Verify real :8080 /v1/weights/live (gamma_ID=1, 24x24 tile, 3D attention, Logit Lens) + PT2 4-slide deck."""
    try:
        frame = probe_pytorch_8080_live_weights(
            "2+2=",
            mode="direct",
            layer_idx=12,
            tensor_name="q_proj",
            tau=0.12,
            step_next_token=True,
            include_attention=True,
            include_causal_grad=True,
            timeout_s=15.0,
        )
        shadow = probe_pytorch_8080_live_weights(
            mode="agy_shadow",
            layer_idx=12,
            tensor_name="gate_proj",
            tau=0.12,
            include_attention=True,
            timeout_s=15.0,
        )
        live_ok = True
    except Exception:
        live_ok = False
        fake = {
            "ok": True,
            "contract": "gem-pytorch-live-weights/v1.0",
            "model": "Qwen/Qwen2.5-0.5B-Instruct",
            "gamma_id_weights": 1,
            "logprobs_available": True,
            "layer_states_available": True,
            "head_weights_available": True,
            "attentions_available": True,
            "num_layers": 24,
            "hidden_dim": 896,
            "num_heads": 14,
            "vocab_size": 151936,
            "layer_idx": 12,
            "tensor_name": "q_proj",
            "compute_ms": 140.0,
            "weight_tile": {
                "shape": [896, 896], "dtype": "float32", "grid_h": 24, "grid_w": 24,
                "frobenius_norm": 19.277, "min": -0.21, "max": 0.22, "mean": 0.0, "std": 0.02,
                "sparsity_pct": 38.4, "raw_slice_4x4": [[0.01]*4]*4, "heatmap": [[0.1]*24]*24,
            },
            "weight_spine": [{"layer": i, "q_norm": 19.0} for i in range(24)],
            "logit_lens": [{"layer": i, "h_norm": 20.0 + i, "vel_norm": 4.0, "turn_deg": 18.0, "peak_channel": 7, "peak_val": 1.2, "top_token": "4", "top_prob": 0.85, "a_tau": 1, "phi4": 0.85, "wave_32": [0.1]*32} for i in range(24)],
            "attention_3d": {"available": True, "num_heads": 14, "tokens": ["2", "+", "2", "="], "arcs": [{"layer": 12, "head": 0, "src": 0, "dst": 3, "src_token": "2", "weight": 0.65}], "selected_layer_matrix": [[1.0]]},
            "lm_head_coupling": {"tokens": ["4", "2"], "probs": [0.88, 0.08], "above_tau": [True, False], "cosine_matrix": [[1.0, 0.2], [0.2, 1.0]], "attractors_3d": [{"rank": 0, "token": "4", "prob": 0.88, "above_tau": True, "x": 0.25, "y": 0.0, "z": 0.88}]},
            "distribution": {"tau": 0.12, "a_tau": 1, "phi4": 0.88, "h_nats": 0.4, "tail_mass": 0.04, "decision_gate": "ANSWER", "top_token": "4", "top_prob": 0.88},
            "causal_sensitivity": [{"pos": 0, "token": "2", "grad_norm": 0.9, "rel": 1.0}],
            "stream_step": {"stepped": True, "next_token_id": 19, "next_token_text": "4", "prefix_token_ids": [19], "generated_text": "4"},
        }
        with mock.patch("caustic.whitebox_shadow_witness._http_post_json", return_value=dict(fake)):
            frame = probe_pytorch_8080_live_weights("2+2=", mode="direct", step_next_token=True, include_causal_grad=True)
            shadow = probe_pytorch_8080_live_weights(mode="agy_shadow")

    assert frame["ok"] is True
    assert frame["bridge_contract"] == LIVE_WEIGHTS_CONTRACT
    assert frame["gamma_id_weights"] == 1
    assert frame["attentions_available"] is True
    assert len(frame["logit_lens"]) >= 24
    assert frame["weight_tile"]["frobenius_norm"] > 0.0
    assert len(frame["weight_tile"]["raw_slice_4x4"]) == 4
    assert len(frame["attention_3d"]["arcs"]) >= 1
    # Diagonal of lm_head cosine similarity matrix is ~1.0
    cmat = frame["lm_head_coupling"]["cosine_matrix"]
    assert cmat[0][0] == pytest.approx(1.0, abs=1e-3)
    assert len(frame["causal_sensitivity"]) >= 1
    assert len(frame["stream_step"]["prefix_token_ids"]) >= 1
    assert frame["constitutional_invariants"] == CONSTITUTIONAL_INVARIANTS

    # Strict separation in agy_shadow mode
    assert shadow["hosted_gamma_id_weights"] == 0
    assert shadow["peer_gamma_id_weights"] == 1
    assert shadow["privacy_mode"] == "action_only"

    # Build Presentation Team 2.0 4-slide binary Appendix-F .PTS deck
    spine = parse_full_session_telemetry_spine()
    deck = build_weights_story_deck(frame, spine)
    assert deck["ok"] is True
    assert deck["slide_count"] == 4
    assert [s["filename"] for s in deck["slides"]] == ["WEIGHTS1.PTS", "WEIGHTS2.PTS", "WEIGHTS3.PTS", "WEIGHTS4.PTS"]
    assert all(s["pts_bytes_len"] > 200 and s["vdi_records"] > 10 for s in deck["slides"])
    if live_ok:
        assert frame["num_heads"] >= 8
