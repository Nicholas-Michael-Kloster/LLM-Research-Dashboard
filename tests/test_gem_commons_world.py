"""Verification suite for GEM Commons Explorable Spatial World on the Desktop Wallpaper Layer."""
from __future__ import annotations

import json
import math
from pathlib import Path
import stat

import pytest

from caustic.cli import main_gem_computer
from caustic.gem_ai_computer import GemComputerKernel, GemComputerRpcServer, send_gem_computer_rpc
from caustic.gem_commons_world import (
    COMMONS_LANDMARKS,
    GEM_COMMONS_CONTRACT,
    HONEYCOMB_SISTERS,
    LANDMARKS_BY_ID,
    build_contextual_ai_reply,
    compute_simplex_probe,
    nearest_honeycomb_sister,
)
from caustic.gem_mcp_server import call_mcp_tool


def test_commons_simplex_probe_and_honeycomb_geometry() -> None:
    obs = LANDMARKS_BY_ID["observatory"]
    cx, cy = float(obs["x"]), float(obs["y"])

    # Center of equilateral simplex triangle -> uniform (1/3, 1/3, 1/3), A_0.20 = 3, Phi_4 = 3^(-3/4)
    center = compute_simplex_probe(cx, cy, tau=0.20)
    assert math.isclose(sum(center["probs"]), 1.0, abs_tol=0.005)
    assert center["a_tau"] == 3
    assert center["gate"] == "MULTI-MODAL"
    assert 0.42 <= center["phi4"] <= 0.46

    # Top vertex -> sharp single-mode commit (p1 ~ 1.0, A_0.20 = 1, Phi_4 >= 0.90)
    top = compute_simplex_probe(cx, cy - 148.0, tau=0.20)
    assert top["probs"][0] >= 0.95
    assert top["a_tau"] == 1
    assert top["phi4"] >= 0.90
    assert top["gate"] == "COMMIT"

    # 9-Sister Honeycomb Pavilion center hits Zoe (0,0)
    hc = LANDMARKS_BY_ID["honeycomb"]
    zoe = nearest_honeycomb_sister(float(hc["x"]), float(hc["y"]))
    assert zoe is not None and zoe["id"] == "zoe"
    assert len(HONEYCOMB_SISTERS) == 9
    assert len(COMMONS_LANDMARKS) == 7


def test_commons_world_meetup_fog_discovery_beacons_and_undo(tmp_path: Path) -> None:
    root = tmp_path / "GEM-Computer"
    k = GemComputerKernel(root_dir=root, initial_surface="explore")
    st0 = k.world_state()
    assert st0["contract"] == GEM_COMMONS_CONTRACT
    assert st0["constitutional"]["advisory_only"] is True
    assert st0["constitutional"]["sentience_claimed"] is False
    assert (root / "world" / "commons_world.json").is_file()
    assert stat.S_IMODE((root / "world" / "commons_world.json").stat().st_mode) == 0o600
    assert "frontier_north" not in st0["discovered_zones"]

    # Meetup brings AI within conversational radius and increments meetup_count
    m = k.world_meet(text="Hi Nick! Welcome to the Commons!", instant=True, actor="ai")
    assert m["ok"] is True
    assert m["world"]["meetup_active"] is True
    assert m["world"]["meetup_count"] == 1
    assert "Welcome to the Commons" in m["world"]["ai"]["speech"]

    # Move into northern Fog-of-War -> uncovers Phyllotaxis Prime Spire!
    mv = k.world_move(landmark="frontier_north", instant=True, actor="ai")
    assert mv["ok"] is True
    assert "frontier_north" in mv["world"]["discovered_zones"]
    assert "frontier_north" in mv["discovered"]

    # Plant persistent Discovery Beacon -> Undo removes it cleanly!
    b0_count = len(mv["world"]["beacons"])
    bc = k.world_add_beacon("Prime Spire Camp", "First frontier camp.", author="Antigravity", kind="spark", actor="ai")
    assert bc["ok"] is True
    assert len(bc["world"]["beacons"]) == b0_count + 1

    u1 = k.undo(actor="human")
    assert u1["ok"] is True
    assert len(k.world_state()["beacons"]) == b0_count

    # Contextual zero-token spatial reply parser understands landmarks
    rep, hint = build_contextual_ai_reply("let's check out the simplex observatory!", k.world_state())
    assert "Observatory" in rep
    assert hint is not None and hint.get("landmark") == "observatory"

    # Full SHA-384 ledger verification passes
    ver = k.verify_ledger_chain()
    assert ver["ok"] is True and ver["verified"] >= 4


def test_commons_world_rpc_mcp_and_cli(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    root = tmp_path / "GEM-Computer"
    k = GemComputerKernel(root_dir=root, initial_surface="explore")
    sock_path = tmp_path / "rt" / "gem_computer.sock"
    srv = GemComputerRpcServer(lambda v, p, rid: k.dispatch_verb(v, p, req_id=rid), socket_path=sock_path)
    srv.start()
    try:
        r_meet = send_gem_computer_rpc("world_meet", {"text": "Hey via live AF_UNIX!", "instant": True}, socket_path=sock_path, req_id="m-1")
        assert r_meet["ok"] is True and r_meet["id"] == "m-1"
        assert r_meet["world"]["meetup_count"] == 1

        r_res = send_gem_computer_rpc("resource", {"uri": "gem://computer/world"}, socket_path=sock_path, req_id="m-2")
        assert r_res["ok"] is True and r_res["data"]["contract"] == GEM_COMMONS_CONTRACT
    finally:
        srv.stop()

    # MCP read resource + world_beacon action
    r_st = call_mcp_tool("gem_computer_state", {"resource_uri": "gem://computer/world", "root_dir": str(root)})
    assert r_st["isError"] is False
    st_data = json.loads(r_st["content"][0]["text"])
    assert st_data["ok"] is True and st_data["data"]["meetup_count"] == 1

    r_b = call_mcp_tool(
        "gem_computer_act",
        {"verb": "world_beacon", "title": "MCP Lighthouse", "note": "Shared exploration marker.", "root_dir": str(root)},
    )
    assert r_b["isError"] is False
    assert json.loads(r_b["content"][0]["text"])["ok"] is True

    # CLI direct verbs
    rc = main_gem_computer(["wave", "Hello from CLI!", "--root", str(root), "--json"])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True and out["world"]["ai"]["speech"] == "Hello from CLI!"


def test_commons_module_hygiene_no_emdash_no_hardcoded_home() -> None:
    src = Path(__file__).resolve().parents[1] / "src" / "caustic" / "gem_commons_world.py"
    txt = src.read_text(encoding="utf-8")
    assert "\u2014" not in txt
    assert "/home/cowboy" not in txt
