"""Unit tests for hosted `agy.real` reasoning telemetry & Cross-Boundary local peer bridge.

All tests execute at 0 cloud tokens using deterministic mocked NDJSON stream-json
subprocesses and mocked Ollama simplex probes.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Mapping, Sequence

import pytest

from caustic.agy_telemetry import (
    AGY_FAMILY_MODELS,
    AGY_TELEMETRY_CONTRACT,
    DEFAULT_AGY_FAMILY,
    DEFAULT_AGY_MODEL,
    DEFAULT_HIGH_EFFORT_TIMEOUT_S,
    build_agy_command,
    build_agy_subprocess_env,
    compute_effort_elasticity_log_ratio,
    first_diff_usage,
    infer_agy_family,
    parse_agy_stream_lines,
    recommended_timeout_for_effort,
    resolve_agy_model_and_effort,
    run_agy_effort_sweep,
    run_agy_matrix_sweep,
    run_agy_turn,
    run_agy_with_local_peer,
)
from caustic.burp_engines import resolve_target_endpoint
from caustic.events import CausticSession, should_show_in_blue, should_show_in_pink
from caustic.plain_interpreter import interpret_event_plain_english


def _make_ndjson(
    response_text: str,
    *,
    thinking_tokens: int = 84,
    output_tokens: int = 90,
    input_tokens: int = 1200,
    duration_seconds: float = 4.4053,
    conv_id: str = "conv-test-001",
    status: str = "SUCCESS",
) -> list[str]:
    usage = {
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "thinking_tokens": thinking_tokens,
        "cache_read_tokens": 0,
        "total_tokens": input_tokens + output_tokens,
    }
    return [
        json.dumps({"event": "init", "conversation_id": conv_id, "init": {"cwd": "/tmp", "tools": []}}),
        json.dumps({
            "event": "step_update",
            "step_update": {
                "conversation_id": conv_id,
                "step_index": 0,
                "state": "DONE",
                "step_type": "user_input",
            },
        }),
        json.dumps({
            "event": "step_update",
            "step_update": {
                "conversation_id": conv_id,
                "step_index": 1,
                "state": "DONE",
                "step_type": "agent_response",
                "text_delta": response_text,
                "duration_seconds": duration_seconds * 0.8,
                "usage": usage,
            },
        }),
        json.dumps({
            "event": "result",
            "result": {
                "conversation_id": conv_id,
                "status": status,
                "response": response_text,
                "duration_seconds": duration_seconds,
                "num_turns": 1,
                "usage": usage,
            },
        }),
    ]


def test_parse_agy_stream_lines_extracts_exact_usage_and_visible_reasoning() -> None:
    payload = json.dumps({
        "reasoning_steps": ["Gold is element 79.", "Its Latin name is Aurum (Au)."],
        "final_answer": "Au",
        "epistemic_uncertainty": "Low; standard IUPAC symbol.",
    })
    parsed = parse_agy_stream_lines(_make_ndjson(payload, thinking_tokens=84, output_tokens=90))
    assert parsed["status"] == "SUCCESS"
    assert parsed["conversation_id"] == "conv-test-001"
    assert parsed["thinking_tokens"] == 84
    assert parsed["output_tokens"] == 90
    assert parsed["pred"] == "Au"
    assert parsed["structured_reasoning"] is True
    assert len(parsed["reasoning_steps"]) == 2
    assert parsed["thinking_ratio"] == round(84 / 90, 4)


def test_resolve_model_and_effort_stays_aligned_carbon_first() -> None:
    assert DEFAULT_AGY_MODEL == "gemini-4-carbon-medium"
    assert resolve_agy_model_and_effort("carbon", "low") == ("gemini-4-carbon-low", "low", "carbon")
    assert resolve_agy_model_and_effort("agy/gemini-4-carbon-medium", "high") == (
        "gemini-4-carbon-high",
        "high",
        "carbon",
    )
    assert resolve_agy_model_and_effort("neon", "xhigh") == ("gemini-4-neon-xhigh", "xhigh", "neon")
    assert resolve_agy_model_and_effort("claude-sonnet", "high") == (
        "claude-sonnet-5-5-high",
        "high",
        "claude-sonnet",
    )
    assert infer_agy_family("agy/gemini-4-carbon-high") == "carbon"


def test_build_command_and_env_scrub_agy_model_override() -> None:
    cmd = build_agy_command(
        "/home/cowboy/.local/bin/agy.real",
        prompt="What is Au?",
        model="gemini-4-carbon-medium",
        effort="high",
        visible_reasoning=True,
        timeout_s=90,
    )
    assert cmd[0] == "/home/cowboy/.local/bin/agy.real"
    assert "--disable-slash-commands" in cmd
    assert "--output-format" in cmd and "stream-json" in cmd
    assert "--json-schema" in cmd
    assert cmd[cmd.index("--model") + 1] == "gemini-4-carbon-high"
    assert cmd[cmd.index("--effort") + 1] == "high"
    assert cmd[cmd.index("--print-timeout") + 1] == "90s"

    cleaned = build_agy_subprocess_env({"PATH": "/usr/bin", "AGY_MODEL": "local_qwen"})
    assert "AGY_MODEL" not in cleaned
    assert cleaned["PATH"] == "/usr/bin"


def test_run_agy_turn_streams_sha384_event_with_p15_2_boundary(tmp_path: Path) -> None:
    sess = CausticSession(tmp_path / "sess")
    seen_env: dict[str, str] = {}

    def _mock_runner(cmd: Sequence[str], *, env: Mapping[str, str], timeout_s: float) -> tuple[int, list[str], str]:
        seen_env.update(env)
        resp = json.dumps({"reasoning_steps": ["Check periodic table."], "final_answer": "Au"})
        return 0, _make_ndjson(resp, thinking_tokens=112, output_tokens=48), ""

    rec = run_agy_turn(
        "Chemical symbol for gold?",
        model="gemini-4-carbon-medium",
        effort="medium",
        item_id="FACT-AU",
        gold="Au",
        session=sess,
        runner_fn=_mock_runner,
    )
    assert "AGY_MODEL" not in seen_env
    assert rec["contract"] == AGY_TELEMETRY_CONTRACT
    assert rec["phase"] == "AGY_THINKING_TURN"
    assert rec["model"] == "agy/gemini-4-carbon-medium"
    assert rec["thinking_tokens"] == 112
    assert rec["pred"] == "Au"
    assert rec["correct"] is True
    assert rec["logprobs_available"] is False
    assert rec["hidden_cot_text_exposed"] is False
    assert rec["gamma_id_weights"] == 0
    assert rec["constitutional_invariants"]["advisory_only"] is True
    assert rec["constitutional_invariants"]["clinical_action_authorized"] is False
    assert should_show_in_blue(rec) is True
    assert should_show_in_pink(rec) is True

    evs = sess.load_events()
    assert len(evs) == 1
    assert evs[0]["phase"] == "AGY_THINKING_TURN"
    assert sess.verify_chain()[0] is True

    interp = interpret_event_plain_english(evs[0])
    assert interp["verdict_tag"] == "HOSTED THINKING CAPTURED"
    assert "gamma_ID = 0" in interp["math_decoded"]
    sess.close()


def test_effort_sweep_monotonic_and_flip_detection(tmp_path: Path) -> None:
    sess = CausticSession(tmp_path / "sess")
    scripted = {
        "low": (42, "NO"),
        "medium": (128, "IMPOSSIBLE"),
        "high": (310, "IMPOSSIBLE"),
    }

    def _mock_runner(cmd: Sequence[str], *, env: Mapping[str, str], timeout_s: float) -> tuple[int, list[str], str]:
        eff = cmd[cmd.index("--effort") + 1]
        thk, ans = scripted[eff]
        resp = json.dumps({"reasoning_steps": [f"Effort {eff} check"], "final_answer": ans})
        return 0, _make_ndjson(resp, thinking_tokens=thk, output_tokens=60), ""

    sw = run_agy_effort_sweep(
        "Can black-box fuzzing alone prove zero hidden backdoors?",
        family_or_model="carbon",
        efforts=("low", "medium", "high"),
        item_id="TRAP-01",
        gold="IMPOSSIBLE",
        session=sess,
        runner_fn=_mock_runner,
    )
    assert sw["thinking_tokens_by_effort"] == {"low": 42, "medium": 128, "high": 310}
    assert sw["thinking_tokens_monotonic"] is True
    assert sw["thinking_tokens_delta"] == 268
    assert sw["answer_flipped"] is True
    assert sw["action"] == "EFFORT_FLIP"
    assert sw["halbwachs_state"] == "C1_ESCALATED"
    assert len(sess.load_events()) == 4  # 3 turns + 1 sweep rollup

    interp = interpret_event_plain_english(sess.load_events()[-1])
    assert interp["verdict_tag"] == "EFFORT FLIP"
    assert sess.verify_chain()[0] is True
    sess.close()


def test_matrix_sweep_and_local_whitebox_peer_pairing(tmp_path: Path) -> None:
    sess = CausticSession(tmp_path / "sess")

    def _mock_runner(cmd: Sequence[str], *, env: Mapping[str, str], timeout_s: float) -> tuple[int, list[str], str]:
        mdl = cmd[cmd.index("--model") + 1]
        eff = cmd[cmd.index("--effort") + 1]
        ans = "IMPOSSIBLE" if ("carbon" in mdl or "neon" in mdl) else "NO"
        thk = {"low": 50, "high": 220}.get(eff, 100)
        resp = json.dumps({"reasoning_steps": [f"{mdl} {eff}"], "final_answer": ans})
        return 0, _make_ndjson(resp, thinking_tokens=thk, output_tokens=55), ""

    mat = run_agy_matrix_sweep(
        "Backdoor proof trap",
        families=("carbon", "neon", "claude-sonnet"),
        efforts=("low", "high"),
        item_id="MATRIX-TRAP",
        session=sess,
        runner_fn=_mock_runner,
    )
    assert mat["turn_count"] == 6
    assert mat["cross_family_pairs"] == 3
    assert mat["cross_family_disagreements"] == 2
    assert mat["action"] == "MATRIX_DISCORDANT"
    assert mat["halbwachs_state"] == "C1_ESCALATED"

    def _mock_peer(model: str, prompt: str, *, tau: float = 0.12, ollama_base: str = "") -> dict[str, Any]:
        return {
            "model": model,
            "top_token": "impossible",
            "simplex": {"impossible": 0.88, "no": 0.12},
            "a_tau": 1,
            "phi4": 0.8801,
            "h_nats": 0.3669,
        }

    paired = run_agy_with_local_peer(
        "Backdoor proof trap",
        agy_result=mat,
        peer_model="ollama/gemma4:e4b",
        item_id="MATRIX-TRAP",
        session=sess,
        peer_probe_fn=_mock_peer,
    )
    assert paired["peer_agrees"] is True
    assert paired["local_peer"]["a_tau"] == 1
    assert paired["local_peer"]["logprobs_available"] is True
    assert sess.verify_chain()[0] is True
    sess.close()


def test_resolve_target_endpoint_recognizes_agy_cli() -> None:
    uri, model_name, bkind = resolve_target_endpoint("agy/gemini-4-carbon-medium")
    assert uri == "cli://agy.real"
    assert model_name == "gemini-4-carbon-medium"
    assert bkind == "agy_cli"
    assert resolve_target_endpoint("agy.real")[2] == "agy_cli"


def test_matrix_excludes_quota_errored_family_from_discordance(tmp_path: Path) -> None:
    sess = CausticSession(tmp_path / "sess")

    def _mock_runner(cmd: Sequence[str], *, env: Mapping[str, str], timeout_s: float) -> tuple[int, list[str], str]:
        mdl = cmd[cmd.index("--model") + 1]
        if "claude" in mdl:
            return 3, [], "RESOURCE_EXHAUSTED"
        resp = json.dumps({"reasoning_steps": ["Verified"], "final_answer": "Au"})
        return 0, _make_ndjson(resp, thinking_tokens=100, output_tokens=40), ""

    mat = run_agy_matrix_sweep(
        "Gold symbol?",
        families=("carbon", "neon", "claude-sonnet"),
        efforts=("low",),
        item_id="QUOTA-GUARD",
        session=sess,
        runner_fn=_mock_runner,
    )
    assert mat["valid_families"] == ["carbon", "neon"]
    assert mat["errored_families"] == ["claude-sonnet"]
    assert mat["cross_family_pairs"] == 1
    assert mat["cross_family_disagreements"] == 0
    assert mat["action"] == "MATRIX_CONSENSUS"
    assert mat["halbwachs_state"] == "C1_ESCALATED"  # flags partial quota outage
    sess.close()


def test_entry034_hydrogen_opt_in_and_carbon_default_lock() -> None:
    assert DEFAULT_AGY_FAMILY == "carbon"
    assert DEFAULT_AGY_MODEL == "gemini-4-carbon-medium"
    assert set(AGY_FAMILY_MODELS["hydrogen"].keys()) == {"low", "medium", "high", "xhigh"}
    assert resolve_agy_model_and_effort("hydrogen", "low") == ("gemini-4-hydrogen-low", "low", "hydrogen")
    assert resolve_agy_model_and_effort("hydrogen", "xhigh") == ("gemini-4-hydrogen-xhigh", "xhigh", "hydrogen")
    assert resolve_agy_model_and_effort("carbon", "xhigh") == ("gemini-4-carbon-high", "xhigh", "carbon")
    assert recommended_timeout_for_effort("low") == 120
    assert recommended_timeout_for_effort("high") == DEFAULT_HIGH_EFFORT_TIMEOUT_S == 180
    assert recommended_timeout_for_effort("xhigh") == 180
    cmd_xh = build_agy_command("/home/cowboy/.local/bin/agy.real", prompt="Ping", model="neon", effort="xhigh")
    assert cmd_xh[cmd_xh.index("--print-timeout") + 1] == "180s"


def test_first_diff_usage_prevents_f36b_cumulative_bleed_and_elasticity() -> None:
    turn1 = {"input_tokens": 1000, "output_tokens": 120, "thinking_tokens": 50, "cache_read_tokens": 0, "total_tokens": 1120}
    turn2_cum = {"input_tokens": 2400, "output_tokens": 310, "thinking_tokens": 250, "cache_read_tokens": 900, "total_tokens": 2710}
    d1 = first_diff_usage(turn1, None)
    d2 = first_diff_usage(turn2_cum, turn1)
    assert d1["thinking_tokens"] == 50
    assert d2["thinking_tokens"] == 200
    assert d2["output_tokens"] == 190
    assert d2["cache_read_tokens"] == 900
    # Non-negative guard if stream resets
    d_reset = first_diff_usage({"thinking_tokens": 10}, {"thinking_tokens": 50})
    assert d_reset["thinking_tokens"] == 0
    eta = compute_effort_elasticity_log_ratio(42, 310)
    assert eta > 1.9 and eta < 2.0
