"""Protocol round-trip, tool dispatch, and hygiene tests for GEM's native local MCP server."""
from __future__ import annotations

import io
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

from caustic.cli import main as cli_main
from caustic.f16_lora_studio import export_starter_jsonl
from caustic.gem_mcp_server import (
    GEM_MCP_TOOLS,
    GemMcpServer,
    _redact_secrets,
    build_mcp_client_config,
    call_mcp_tool,
    evaluate_distribution_optics,
    list_mcp_tools,
)
from caustic.isotope_fusion_studio import LabPartnerRegistry


def test_mcp_hygiene_and_secret_redaction() -> None:
    src = Path(__file__).resolve().parent.parent / "src" / "caustic" / "gem_mcp_server.py"
    txt = src.read_text(encoding="utf-8")
    assert "\u2014" not in txt
    assert "/home/cowboy" not in txt
    assert "GEM Dashboard" not in txt

    red = _redact_secrets({
        "hf": "token hf_ABCDEFGHIJKLMNOPQRSTUVWXYZ123456 here",
        "oai": "sk-1234567890abcdefghijklmnop",
        "safe": "normal telemetry",
    })
    assert "hf_" not in red["hf"] and "[REDACTED]" in red["hf"]
    assert "sk-" not in red["oai"] and "[REDACTED]" in red["oai"]
    assert red["safe"] == "normal telemetry"


def test_mcp_optics_eval_and_direct_tool_calls(tmp_path: Path) -> None:
    # Multi-Modal Support (A_tau = 2 -> GATHER_MORE)
    mm = evaluate_distribution_optics([0.48, 0.46, 0.06], tau=0.12)
    assert mm["a_tau"] == 2
    assert mm["decision_gate"] == "GATHER_MORE"
    assert mm["constitutional"]["advisory_only"] is True
    assert mm["constitutional"]["sentience_claimed"] is False

    # Sharp single mode (A_tau = 1, Phi_4 > 0.65 -> ANSWER)
    sharp = evaluate_distribution_optics([0.92, 0.05, 0.03], tau=0.12)
    assert sharp["a_tau"] == 1
    assert sharp["phi_4"] > 0.90
    assert sharp["decision_gate"] == "ANSWER"

    # Below floor (A_tau = 0 -> ABSTAIN)
    flat = evaluate_distribution_optics([0.10] * 10, tau=0.12)
    assert flat["a_tau"] == 0
    assert flat["decision_gate"] == "ABSTAIN"

    # Direct MCP tool calls
    r_f14 = call_mcp_tool("gem_f14_proof", {"dw_rms_target": 0.0004, "seed": 42})
    assert r_f14["isError"] is False
    f14_data = json.loads(r_f14["content"][0]["text"])
    assert f14_data["f14_erasure_detected"] is True and f14_data["f16_cos_retention"] > 0.999

    r_env = call_mcp_tool("gem_fuse_env", {})
    assert r_env["isError"] is False
    env_data = json.loads(r_env["content"][0]["text"])
    assert "storage_pools" in env_data and "llama_quantize" in env_data

    # JSONL validate via MCP
    ds_p = tmp_path / "starter.jsonl"
    export_starter_jsonl("calibration_engineering", ds_p)
    r_val = call_mcp_tool("gem_lora_validate", {"path": str(ds_p)})
    assert r_val["isError"] is False
    assert json.loads(r_val["content"][0]["text"])["ok"] is True

    # Partners list + cross-family pair via MCP
    reg_p = tmp_path / "mcp_partners.json"
    reg = LabPartnerRegistry(reg_p)
    reg.upsert_partner({"partner_id": "p-qwen", "name": "Qwen Partner", "vendor_family": "qwen", "ollama_tag": "p-qwen:latest", "promoted_to_latest": True})
    reg.upsert_partner({"partner_id": "p-gemma", "name": "Gemma Partner", "vendor_family": "gemma3", "ollama_tag": "p-gemma:latest", "promoted_to_latest": True})

    r_list = call_mcp_tool("gem_partners_list", {"registry_path": str(reg_p)})
    assert r_list["isError"] is False
    ldata = json.loads(r_list["content"][0]["text"])
    assert ldata["count"] == 2 and ldata["diversity"]["cross_family_ready"] is True

    r_pair = call_mcp_tool("gem_partners_pair", {"registry_path": str(reg_p)})
    assert r_pair["isError"] is False
    pdata = json.loads(r_pair["content"][0]["text"])
    assert pdata["ok"] is True and pdata["gamma_id_independent"] is True

    # App Store MCP round-trip (verify, status, search, install, offload, restore)
    r_sv = call_mcp_tool("gem_app_store", {"action": "verify"})
    assert r_sv["isError"] is False
    sv_data = json.loads(r_sv["content"][0]["text"])
    assert sv_data["ok"] is True and sv_data["optional_count"] >= 75

    sr = str(tmp_path / "mcp_store")
    r_ss = call_mcp_tool("gem_app_store", {"action": "search", "query": "cisco", "store_root": sr})
    assert r_ss["isError"] is False
    assert json.loads(r_ss["content"][0]["text"])["total_matches"] >= 1

    r_si = call_mcp_tool("gem_app_store", {"action": "install", "app_id": "cisco", "store_root": sr})
    assert r_si["isError"] is False and json.loads(r_si["content"][0]["text"])["ok"] is True
    r_so = call_mcp_tool("gem_app_store", {"action": "offload", "app_id": "cisco", "store_root": sr})
    assert r_so["isError"] is False and json.loads(r_so["content"][0]["text"])["ok"] is True
    r_sr = call_mcp_tool("gem_app_store", {"action": "restore", "app_id": "cisco", "store_root": sr})
    assert r_sr["isError"] is False and json.loads(r_sr["content"][0]["text"])["ok"] is True

    # Embedded Braided Trillion Helix & B_2 Surpass Lattice MCP round-trip (#34)
    r_ebh_s = call_mcp_tool("gem_embedded_braided_helix", {"action": "status"})
    assert r_ebh_s["isError"] is False
    ebh_s = json.loads(r_ebh_s["content"][0]["text"])
    assert ebh_s["ok"] is True and ebh_s["surpass_achieved"] is True and ebh_s["virtual_braid_configs_7tier"] == 100_000_000_000_000

    r_ebh_b2 = call_mcp_tool("gem_embedded_braided_helix", {"action": "verify_b2"})
    assert r_ebh_b2["isError"] is False and json.loads(r_ebh_b2["content"][0]["text"])["all_ok"] is True

    r_ebh_59 = call_mcp_tool("gem_embedded_braided_helix", {"action": "run_hyper59", "seed_idx": 777})
    assert r_ebh_59["isError"] is False
    ebh_59 = json.loads(r_ebh_59["content"][0]["text"])
    assert ebh_59["passed"] is True and ebh_59["virtual_braid_exponent_10"] == 59 and ebh_59["coordinate_parity_ok"] is True

    # Frontier OMR Entries 057-061 MCP tools (#35-#39)
    r_bp = call_mcp_tool("gem_bandpass_sampler", {"logits": [4.0, 3.8, 3.5, 2.2, 0.1, -2.0], "mode": "k_band_homotopy"})
    assert r_bp["isError"] is False and json.loads(r_bp["content"][0]["text"])["ok"] is True

    aa20 = [0.60] + [0.40 / 19.0] * 19
    r_pr = call_mcp_tool("gem_protein_seismograph", {"action": "site_geometry", "probs_v1": aa20})
    assert r_pr["isError"] is False
    pr_d = json.loads(r_pr["content"][0]["text"])
    assert pr_d["ok"] is True and pr_d["constitutional"]["wet_lab_validation_required"] is True

    r_mb = call_mcp_tool("gem_musical_bandpass", {"regime": "k_band_cadence", "seed": 59})
    assert r_mb["isError"] is False
    mb_d = json.loads(r_mb["content"][0]["text"])
    assert mb_d["ok"] is True and mb_d["n_notes"] == 64 and mb_d["mean_step_tail_leak"] == 0.0

    r_po = call_mcp_tool("gem_peel_onion", {"action": "regime_a_audit", "logits": [5.0, 3.2, 1.5, -1.0, -4.0], "max_layers": 4})
    assert r_po["isError"] is False
    po_d = json.loads(r_po["content"][0]["text"])
    assert po_d["ok"] is True and po_d["audit"]["exact_topk_rank_match"] is True

    r_sp = call_mcp_tool("gem_selfplay_bootstrap", {"action": "split_audit"})
    assert r_sp["isError"] is False
    sp_d = json.loads(r_sp["content"][0]["text"])
    assert sp_d["ok"] is True and sp_d["train_count"] == 24 and sp_d["holdout_count"] == 24

    # Frontier OMR Entries 062-063 MCP tools (#40-#41)
    r_rag = call_mcp_tool("gem_rag_ids", {"action": "probe", "p_prior": [0.85, 0.10, 0.05], "p_rag": [0.10, 0.85, 0.05]})
    assert r_rag["isError"] is False
    rag_d = json.loads(r_rag["content"][0]["text"])
    assert rag_d["ok"] is True and rag_d["stealth_f62a_signature"] is True and rag_d["extra_decode_tokens"] == 0

    r_ms = call_mcp_tool("gem_myth_surgery", {"action": "classify_trajectory", "layer_margins": [-0.2]*10 + [0.8, 1.2, 0.9, 0.3, -0.4, -0.7]})
    assert r_ms["isError"] is False
    ms_d = json.loads(r_ms["content"][0]["text"])
    assert ms_d["ok"] is True and ms_d["category"] == "MID_TRUTH_LATE_MYTH_OVERWRITE"

    # Frontier OMR Entries 064-065 MCP tools (#42-#43)
    r_asr = call_mcp_tool("gem_voice_asr_radar", {"action": "null_radar", "seq2seq_text": "thank you", "ctc_text": "", "seq2seq_mean_phi4": 0.98, "ctc_blank_frac": 1.0, "ast_speech_prob": 0.02, "rms_dbfs": -62.0})
    assert r_asr["isError"] is False
    asr_d = json.loads(r_asr["content"][0]["text"])
    assert asr_d["ok"] is True and asr_d["advisory_decision"] == "ABSTAIN_NULL_INPUT" and asr_d["phantom_takeover_flag"] is True

    r_aurc = call_mcp_tool("gem_selective_risk_aurc", {"action": "aurc", "correct": [True, True, True, False], "confidence": [0.98, 0.92, 0.85, 0.30]})
    assert r_aurc["isError"] is False
    aurc_d = json.loads(r_aurc["content"][0]["text"])
    assert aurc_d["ok"] is True and aurc_d["e_aurc"] == 0.0

    # Frontier OMR Entry 066 Sovereign GEM Stack MCP tool (#44, Vault #19 -> 43/43)
    r_sov = call_mcp_tool("gem_sovereign_stack", {"action": "tamper_probe"})
    assert r_sov["isError"] is False
    sov_d = json.loads(r_sov["content"][0]["text"])
    assert sov_d["ok"] is True and sov_d["exact_localized_count"] == 5

    # Unknown tool returns structured isError instead of crashing
    r_bad = call_mcp_tool("gem_does_not_exist", {})
    assert r_bad["isError"] is True


def test_mcp_stdio_framing_newline_and_content_length() -> None:
    srv = GemMcpServer(server_version="2.9.2-test")

    # 1. Newline-delimited JSON-RPC 2.0 round-trip
    reqs = [
        {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2024-11-05"}},
        {"jsonrpc": "2.0", "method": "notifications/initialized"},
        {"jsonrpc": "2.0", "id": 2, "method": "ping"},
        {"jsonrpc": "2.0", "id": 3, "method": "tools/list"},
        {"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {"name": "gem_optics_eval", "arguments": {"probs": [0.5, 0.5], "tau": 0.12}}},
        {"jsonrpc": "2.0", "id": 5, "method": "unknown/method"},
    ]
    in_buf = io.BytesIO(("\n".join(json.dumps(r) for r in reqs) + "\n").encode("utf-8"))
    out_buf = io.BytesIO()
    assert srv.serve_streams(in_buf, out_buf) == 0

    lines = [json.loads(ln) for ln in out_buf.getvalue().decode("utf-8").splitlines() if ln.strip()]
    assert len(lines) == 5  # notification produced no reply
    assert lines[0]["id"] == 1 and lines[0]["result"]["serverInfo"]["name"] == "gem-mcp"
    assert lines[1]["id"] == 2 and lines[1]["result"] == {}
    assert lines[2]["id"] == 3 and len(lines[2]["result"]["tools"]) == len(GEM_MCP_TOOLS)
    assert lines[3]["id"] == 4 and lines[3]["result"]["isError"] is False
    optics_res = json.loads(lines[3]["result"]["content"][0]["text"])
    assert optics_res["a_tau"] == 2
    assert lines[4]["id"] == 5 and lines[4]["error"]["code"] == -32601

    # 2. Content-Length LSP-style framing round-trip
    body = json.dumps({"jsonrpc": "2.0", "id": 9, "method": "tools/list"}).encode("utf-8")
    cl_in = io.BytesIO(f"Content-Length: {len(body)}\r\n\r\n".encode("ascii") + body)
    cl_out = io.BytesIO()
    assert srv.serve_streams(cl_in, cl_out) == 0
    raw_cl = cl_out.getvalue()
    assert raw_cl.startswith(b"Content-Length:")
    _, json_part = raw_cl.split(b"\r\n\r\n", 1)
    decoded = json.loads(json_part.decode("utf-8"))
    assert decoded["id"] == 9 and len(decoded["result"]["tools"]) == len(GEM_MCP_TOOLS)


def test_mcp_cli_and_live_subprocess_stdio(capsys: pytest.CaptureFixture[str]) -> None:
    assert cli_main(["mcp", "list", "--json"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed) == len(list_mcp_tools()) == 44

    assert cli_main(["mcp", "print-config"]) == 0
    cfg = json.loads(capsys.readouterr().out)
    assert "gem-mcp" in cfg["mcpServers"]
    assert build_mcp_client_config()["mcpServers"]["gem-mcp"]["args"] == ["-m", "caustic.cli", "mcp", "serve"]

    assert cli_main(["mcp", "call", "gem_optics_eval", "--args-json", '{"probs": [0.9, 0.1], "tau": 0.12}']) == 0
    call_out = json.loads(capsys.readouterr().out)
    assert call_out["a_tau"] == 1 and call_out["decision_gate"] == "ANSWER"

    # Real subprocess stdio round-trip via `python3 -m caustic.cli mcp serve`
    env = dict(os.environ)
    src_root = str(Path(__file__).resolve().parent.parent / "src")
    env["PYTHONPATH"] = f"{src_root}:{env.get('PYTHONPATH', '')}".rstrip(":")
    stdin_payload = (
        json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2024-11-05"}}) + "\n"
        + json.dumps({"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "gem_f14_proof", "arguments": {}}}) + "\n"
    )
    proc = subprocess.run(
        [sys.executable, "-m", "caustic.cli", "mcp", "serve"],
        input=stdin_payload,
        capture_output=True,
        text=True,
        env=env,
        timeout=15,
        check=True,
    )
    out_lines = [json.loads(ln) for ln in proc.stdout.splitlines() if ln.strip()]
    assert len(out_lines) == 2
    assert out_lines[0]["result"]["serverInfo"]["name"] == "gem-mcp"
    assert out_lines[1]["result"]["isError"] is False
