"""Verification suite for Unified THPB x Bio-Helix integration inside GEM Workbench."""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

from caustic.cli import main as cli_main
from caustic.gem_helix_bridge import (
    NATIVE_C99_DIR,
    build_gem_helix_status,
    evaluate_bio_helix_cooperation,
    run_gem_helix_probe,
)
from caustic.gem_help import HelpKnowledgeBase, audit_help_corpus
from caustic.gem_mcp_server import GEM_MCP_TOOLS, GemMcpServer, list_mcp_tools
from caustic.gem_vtg_telemetry import read_local_ai_runtime


def test_makefile_helix_builds_all_three_c99_engines() -> None:
    mk = NATIVE_C99_DIR / "Makefile.helix"
    assert mk.is_file()
    proc = subprocess.run(
        ["make", "-C", str(NATIVE_C99_DIR), "-f", "Makefile.helix", "all"],
        capture_output=True,
        text=True,
        timeout=90,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
    st = build_gem_helix_status()
    assert st["ok"] is True
    assert st["all_engines_ready"] is True
    assert st["theorems_proved"] == "B1-B48 (48/48 SymPy)"
    assert st["constitutional"]["advisory_only"] is True
    assert st["constitutional"]["clinical_action_authorized"] is False


def test_bio_helix_cooperation_gate_and_f20_counterexample() -> None:
    # Healthy orthogonal quaternary ensemble
    ok_res = evaluate_bio_helix_cooperation(
        stimulus=12.0,
        theta=2.0,
        hill_s=0.90,
        hill_k=0.50,
        peer_cosines=[0.0, 0.0, 0.0],
        num_helpers=4,
        error_corr_rho=0.0,
        loop_gain=0.25,
    )
    assert ok_res["ok"] is True
    assert ok_res["regime"] == "COOPERATIVE_QUATERNARY_RECRUIT"
    assert abs(ok_res["canalization_var_ratio"] - 0.25) < 1e-6
    assert ok_res["f20_correlated_collapse_warning"] is False
    assert ok_res["f20_hill_chatter_warning"] is False
    assert len(ok_res["receipt_sha384"]) == 96

    # Counterexample F20: correlated clones + supercritical Hill chatter
    f20_res = evaluate_bio_helix_cooperation(
        stimulus=12.0,
        theta=2.0,
        hill_s=0.90,
        hill_k=0.50,
        peer_cosines=[0.99, 0.99, 0.99],
        num_helpers=4,
        error_corr_rho=0.95,
        loop_gain=1.2,
    )
    assert f20_res["regime"] == "F20_GUARD_DAMP_OR_DIVERSIFY"
    assert f20_res["f20_correlated_collapse_warning"] is True
    assert f20_res["f20_hill_chatter_warning"] is True
    assert f20_res["clone_suppression_ratio"] < 0.20


def test_unified_fast_c99_probe_and_mcp_tool() -> None:
    res = run_gem_helix_probe(mode="unified_fast", threads=4)
    assert res["ok"] is True
    assert res["thpb"]["ok"] is True
    assert res["bio_helix"]["ok"] is True
    assert res["cooperation"]["ok"] is True
    assert len(res["receipt_sha384"]) == 96

    tool_names = [t["name"] for t in list_mcp_tools()]
    assert "gem_helix_probe" in tool_names
    assert len(GEM_MCP_TOOLS) == 22

    srv = GemMcpServer()
    reply = srv.handle_message(
        {
            "jsonrpc": "2.0",
            "id": 42,
            "method": "tools/call",
            "params": {"name": "gem_helix_probe", "arguments": {"mode": "cooperation"}},
        }
    )
    assert reply is not None
    payload = json.loads(reply["result"]["content"][0]["text"])
    assert payload["ok"] is True
    assert payload["regime"] == "COOPERATIVE_QUATERNARY_RECRUIT"


def test_cli_helix_and_bio_helix_subcommands(capsys) -> None:
    assert cli_main(["helix", "--status", "--json"]) == 0
    out1 = json.loads(capsys.readouterr().out)
    assert out1["ok"] is True
    assert out1["specs"]["bio_helix_1layer_experts"] == 1_000_000_000_000

    assert cli_main(["bio-helix", "--mode", "cooperation", "--json"]) == 0
    out2 = json.loads(capsys.readouterr().out)
    assert out2["ok"] is True
    assert out2["regime"] == "COOPERATIVE_QUATERNARY_RECRUIT"


def test_vtg_telemetry_and_help_topic_audit() -> None:
    rt = read_local_ai_runtime(timeout=0.15)
    assert "helix_unified_ready" in rt
    assert "Trillion Helix" in rt["helix_architecture"]

    audit = audit_help_corpus()
    assert audit["ok"] is True, audit
    assert not audit["broken_links"]
    assert not audit["em_dash_hits"]
    assert not audit["forbidden_term_hits"]
    topic = HelpKnowledgeBase().get_topic("trillion-helix-bio-helix")
    assert topic is not None
    assert topic.category_id == "diagnostics"
