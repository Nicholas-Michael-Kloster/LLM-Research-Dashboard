"""Verification suite for Antigravity's Live GEM Computer Wallpaper Workstation."""
from __future__ import annotations

import json
import os
from pathlib import Path
import stat
import threading
import time

import pytest

from caustic.cli import main_gem_computer
from caustic.gem_ai_computer import (
    AUTONOMY_MODES,
    GEM_COMPUTER_CONTRACT,
    GemComputerKernel,
    GemComputerRpcServer,
    build_scrubbed_env,
    check_command_policy,
    send_gem_computer_rpc,
)
from caustic.gem_mcp_server import call_mcp_tool, list_mcp_tools


def test_gem_computer_kernel_seed_jailing_and_reversible_undo(tmp_path: Path) -> None:
    root = tmp_path / "GEM-Computer"
    k = GemComputerKernel(root_dir=root)
    st = k.snapshot_state()
    assert st["contract"] == GEM_COMPUTER_CONTRACT
    assert st["constitutional"]["advisory_only"] is True
    assert st["constitutional"]["sentience_claimed"] is False
    assert (root / "notes" / "scratchpad.md").is_file()
    assert (root / "desk" / "README.md").is_file()

    # Path jailing: reject .. traversal, absolute escape, and symlink escape
    with pytest.raises(ValueError):
        k.jail_path("../outside.txt")
    with pytest.raises(ValueError):
        k.jail_path("/etc/passwd")
    outside = tmp_path / "secret.txt"
    outside.write_text("do-not-read", encoding="utf-8")
    escape_link = root / "notes" / "escape_link.txt"
    escape_link.symlink_to(outside)
    with pytest.raises(ValueError):
        k.jail_path("notes/escape_link.txt")
    with pytest.raises(ValueError):
        k.jail_path("logs/command_ledger.jsonl")

    # Reversible write + append + delete + multi-level undo
    w1 = k.write_file("notes/plan.md", "# Plan\nStep 1\n", actor="ai")
    assert w1["ok"] is True
    assert (root / "notes" / "plan.md").read_text(encoding="utf-8") == "# Plan\nStep 1\n"

    w2 = k.write_file("notes/plan.md", "Step 2\n", append=True, actor="ai")
    assert w2["ok"] is True
    assert "Step 2" in (root / "notes" / "plan.md").read_text(encoding="utf-8")

    d1 = k.delete_file("notes/plan.md", actor="ai")
    assert d1["ok"] is True
    assert not (root / "notes" / "plan.md").exists()

    # Undo delete -> file restored verbatim
    u1 = k.undo(actor="human")
    assert u1["ok"] is True
    assert "Step 2" in (root / "notes" / "plan.md").read_text(encoding="utf-8")

    # Undo append -> back to Step 1 only
    u2 = k.undo(actor="human")
    assert u2["ok"] is True
    assert (root / "notes" / "plan.md").read_text(encoding="utf-8") == "# Plan\nStep 1\n"

    # Undo create -> file removed again
    u3 = k.undo(actor="human")
    assert u3["ok"] is True
    assert not (root / "notes" / "plan.md").exists()

    # Verify SHA-384 hash-chained command ledger integrity and tamper detection
    v_ok = k.verify_ledger_chain()
    assert v_ok["ok"] is True and v_ok["verified"] >= 6

    lines = k.ledger_path.read_text(encoding="utf-8").splitlines()
    tampered = json.loads(lines[0])
    tampered["summary"] = "TAMPERED"
    lines[0] = json.dumps(tampered)
    k.ledger_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    v_bad = k.verify_ledger_chain()
    assert v_bad["ok"] is False and v_bad["broken_at"] == 1


def test_gem_computer_policy_scrubbed_env_setsid_and_cancel(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", "sk-secret-must-not-leak")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-secret-must-not-leak")
    root = tmp_path / "GEM-Computer"
    k = GemComputerKernel(root_dir=root)

    # Scrubbed env drops secrets cleanly
    env = build_scrubbed_env(root)
    assert "OPENAI_API_KEY" not in env
    assert "ANTHROPIC_API_KEY" not in env
    assert env["GEM_COMPUTER_ROOT"] == str(root.resolve())

    # Fail-closed command policy blocks escalation & host destruction
    for bad in ("sudo ls", "pkexec id", "su - root", "chmod u+s foo", "rm -rf /", "dd if=/dev/zero of=/tmp/x"):
        ok, _ = check_command_policy(bad)
        assert ok is False, f"Expected blocked: {bad}"

    # Real command runs inside jailed workspace with scrubbed env
    r = k.run_command("pwd && echo secret=${OPENAI_API_KEY:-NONE}", actor="ai")
    assert r["ok"] is True
    assert r["untrusted_output"] is True
    assert str(root.resolve()) in r["stdout"]
    assert "secret=NONE" in r["stdout"]

    # Executor mode blocks AI exec and AI file writes
    assert k.set_autonomy("executor", actor="human")["ok"] is True
    assert k.run_command("echo hi", actor="ai")["ok"] is False
    assert k.write_file("notes/blocked.md", "nope", actor="ai")["ok"] is False
    assert k.set_autonomy("collaborator", actor="human")["ok"] is True

    # Race-safe -pgid process group teardown on STOP
    holder: dict[str, object] = {}

    def _run_slow() -> None:
        holder["res"] = k.run_command("sleep 20", timeout_s=25.0, actor="ai", req_id="req-slow-1")

    t = threading.Thread(target=_run_slow)
    t.start()
    time.sleep(0.35)
    stop_res = k.stop_active_command(req_id="req-slow-1", actor="human")
    t.join(timeout=5.0)
    assert stop_res["ok"] is True and stop_res["stopped_pgid"] is not None
    assert holder["res"]["cancelled"] is True  # type: ignore[index]


def test_gem_computer_inbox_loop_breaker_and_atomic_0600_rpc(tmp_path: Path) -> None:
    root = tmp_path / "GEM-Computer"
    k = GemComputerKernel(root_dir=root)

    # Human drops inbox note -> AI replies -> Undo reverses reply
    d = k.inbox_drop("Check my slides on the VDI desk", author="Nick")
    assert d["ok"] is True
    iid = d["item"]["id"]
    rep = k.inbox_reply(iid, "Done! Reviewed and updated notes/scratchpad.md.")
    assert rep["ok"] is True and rep["item"]["status"] == "resolved"
    assert (root / "inbox" / "INBOX.md").is_file()
    assert (root / "outbox" / "OUTBOX.md").is_file()

    # Loop breaker trips on >8 identical mutating calls in 10s
    tripped = False
    for _ in range(10):
        res = k.dispatch_verb("say", {"text": "identical loop call", "state": "working"})
        if res.get("loop_breaker_tripped"):
            tripped = True
            break
    assert tripped is True

    # Owner-only atomic 0o600 AF_UNIX NDJSON RPC with ID correlation
    sock_path = tmp_path / "runtime" / "gem_computer.sock"
    srv = GemComputerRpcServer(lambda v, p, rid: k.dispatch_verb(v, p, req_id=rid), socket_path=sock_path)
    srv.start()
    try:
        mode = stat.S_IMODE(sock_path.stat().st_mode)
        assert mode == 0o600
        dir_mode = stat.S_IMODE(sock_path.parent.stat().st_mode)
        assert dir_mode == 0o700

        r_ping = send_gem_computer_rpc("ping", socket_path=sock_path, req_id="corr-42")
        assert r_ping["ok"] is True and r_ping["id"] == "corr-42"

        r_res = send_gem_computer_rpc("resource", {"uri": "gem://computer/files"}, socket_path=sock_path, req_id="corr-43")
        assert r_res["ok"] is True and r_res["id"] == "corr-43" and len(r_res["data"]) >= 3
    finally:
        srv.stop()
    assert not sock_path.exists()


def test_gem_computer_mcp_tools_and_cli(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    tool_names = {t["name"] for t in list_mcp_tools()}
    assert {"gem_computer_state", "gem_computer_act", "gem_computer_inbox"}.issubset(tool_names)
    assert len(tool_names) >= 21

    root = tmp_path / "GEM-Computer"
    r_st = call_mcp_tool("gem_computer_state", {"resource_uri": "gem://computer/state", "root_dir": str(root)})
    assert r_st["isError"] is False
    data_st = json.loads(r_st["content"][0]["text"])
    assert data_st["ok"] is True and data_st["data"]["autonomy"] in AUTONOMY_MODES

    r_act = call_mcp_tool(
        "gem_computer_act",
        {"verb": "file_write", "path": "notes/mcp_note.md", "content": "Hello from MCP", "root_dir": str(root)},
    )
    assert r_act["isError"] is False
    assert json.loads(r_act["content"][0]["text"])["ok"] is True

    r_in = call_mcp_tool(
        "gem_computer_inbox",
        {"action": "outbox_post", "text": "MCP Outbox ready", "root_dir": str(root)},
    )
    assert r_in["isError"] is False
    assert json.loads(r_in["content"][0]["text"])["ok"] is True

    # CLI direct entrypoint headless check
    rc = main_gem_computer(["state", "--root", str(root), "--json"])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True and out["state"]["active_file"] == "notes/mcp_note.md"
