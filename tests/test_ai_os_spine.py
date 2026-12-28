"""Tests for GEM's AI-Native Kildall-FlexOS Unified OS Spine & Primary-Source FTS5 Oracle."""
from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from caustic.ai_os_spine import (
    AI_OS_SPINE_CONTRACT,
    AI_SYSCALL_SPECS,
    DEFAULT_CERN_INVENTORY_PATH,
    DEFAULT_CORPUS_FTS_PATH,
    GemAiOsSpine,
    inspect_cern_boutique_status,
    inspect_dri_archive_status,
    query_cern_boutique,
    query_dri_corpus,
)
from caustic.ccpm_kernel import RWEDMask
from caustic.flexos_drivers import DRI_ERR_REDUCED_ACCESS
from caustic.flexos_pillars_11_12 import DRI_ERR_SM_REMOTE_DENIED
from caustic.gem_os_shell import GEM_APP_BY_ID


def test_ai_os_spine_syscalls_flexos_capabilities_and_locality_wall() -> None:
    routed_apps: list[str] = []
    routed_rome: list[tuple[str, str | None]] = []

    spine = GemAiOsSpine(
        get_app_by_id=lambda: GEM_APP_BY_ID,
        on_open_app=lambda aid: routed_apps.append(aid),
        on_open_rome_workspace=lambda ws, sid: (routed_rome.append((ws, sid)), {"workspace": ws})[1],
    )

    # 1. Self-describing ABI table (14 syscalls across DRI + FlexOS + CERN + FELIX + IBM TIMI + Spatial)
    abi = spine.dispatch("SYS_ABI", pid=1)
    assert abi["ok"] is True
    assert abi["contract"] == AI_OS_SPINE_CONTRACT
    assert len(abi["data"]["syscalls"]) == len(AI_SYSCALL_SPECS) == 14
    assert abi["constitutional"]["advisory_only"] is True
    assert len(abi["receipt_sha384"]) == 96

    # 2. FlexOS T1/T2 Bounded 64-slot ASR + 31-bit EVB submit & Halbwachs preemption
    sub = spine.dispatch("F_ASR_SUBMIT", {"label": "eval-batch", "priority": 160}, pid=1)
    assert sub["ok"] is True
    assert sub["data"]["pending_asrs"] == 1
    ev_mask = int(sub["data"]["ev_mask"])
    assert ev_mask > 0

    pre = spine.dispatch("F_ASR_PREEMPT", {"ev_mask": ev_mask, "drain": True}, pid=1)
    assert pre["ok"] is True
    assert pre["data"]["pending_asrs"] == 0

    # 3. FlexOS T5 sm: Shared Memory local write/read + hard mid!=0 remote firewall
    w = spine.dispatch("F_SM_LOCAL", {"op": "write", "slot": "scratch0", "data": "kildall-ai", "mid": 0}, pid=1)
    assert w["ok"] is True
    r = spine.dispatch("F_SM_LOCAL", {"op": "read", "slot": "scratch0", "mid": 0}, pid=1)
    assert r["ok"] is True
    assert r["data"]["text"] == "kildall-ai"

    denied_remote = spine.dispatch("F_SM_LOCAL", {"op": "read", "slot": "scratch0", "mid": 7}, pid=1)
    assert denied_remote["ok"] is False
    assert denied_remote["retcode"] == DRI_ERR_SM_REMOTE_DENIED

    # 4. Kloster A_tau=1 S_INTENT routing into Rome OS & GEM Apps
    it_rome = spine.dispatch("S_INTENT", {"goal": "open pixel7 in rome os", "auto_commit": True}, pid=1)
    assert it_rome["ok"] is True
    assert it_rome["data"]["executed"] is True
    assert routed_rome == [("pixel7", None)]

    it_app = spine.dispatch("S_INTENT", {"goal": "browser", "auto_commit": True}, pid=1)
    assert it_app["ok"] is True
    assert it_app["data"]["executed"] is True
    assert routed_apps == ["browser"]

    # 5. FlexOS T3 A_REDUCE deflationary monotonicity: drop write/exec -> cannot execute or re-escalate
    red = spine.dispatch("F_REDUCE", {"keep_mask": int(RWEDMask.OWNER_R)}, pid=2)
    assert red["ok"] is True
    assert red["data"]["new_rwed_hex"] == f"0x{int(RWEDMask.OWNER_R):04x}"
    assert red["data"]["monotone_non_escalating"] is True

    # Attempting to re-grant OWNER_ALL via F_REDUCE must stay strictly capped at OWNER_R
    red2 = spine.dispatch("F_REDUCE", {"keep_mask": int(RWEDMask.OWNER_ALL)}, pid=2)
    assert red2["data"]["new_rwed_hex"] == f"0x{int(RWEDMask.OWNER_R):04x}"

    # PID 2 can still read P_SYSTAT, but is denied R_WORKSPACE (requires OWNER_E)
    assert spine.dispatch("P_SYSTAT", pid=2)["ok"] is True
    denied_exec = spine.dispatch("R_WORKSPACE", {"workspace": "gemz"}, pid=2)
    assert denied_exec["ok"] is False
    assert denied_exec["retcode"] == DRI_ERR_REDUCED_ACCESS

    # 6. CERN LHC-DAQ Interlock: OneHotSafeFSM, TMR 3-way SEU vote, Wupper Reorder, PostMortem freeze
    ci = spine.dispatch("C_INTERLOCK", {"op": "status"}, pid=1)
    assert ci["ok"] is True
    assert ci["data"]["fsm_one_hot_ok"] is True
    assert ci["data"]["freeze_ring"]["frozen"] is True  # tripped automatically on prior denial

    tmr = spine.dispatch("C_INTERLOCK", {"op": "tmr_vote", "a": "COMMIT", "b": "COMMIT", "c": "ABSTAIN"}, pid=1)
    assert tmr["ok"] is True
    assert tmr["data"]["tmr_vote"]["majority"] == "COMMIT"
    assert tmr["data"]["tmr_vote"]["seu"] is True
    assert tmr["data"]["tmr_vote"]["faulty_voter"] == "silicon"

    t0 = spine.dispatch("C_INTERLOCK", {"op": "reorder_alloc"}, pid=1)["data"]["tag"]
    t1 = spine.dispatch("C_INTERLOCK", {"op": "reorder_alloc"}, pid=1)["data"]["tag"]
    # Out-of-order completion of t1 waits until t0 retires first
    r_early = spine.dispatch("C_INTERLOCK", {"op": "reorder_complete", "tag": t1, "payload": {"step": 2}}, pid=1)
    assert r_early["data"]["retired"] == []
    r_flush = spine.dispatch("C_INTERLOCK", {"op": "reorder_complete", "tag": t0, "payload": {"step": 1}}, pid=1)
    assert [x["tag"] for x in r_flush["data"]["retired"]] == [t0, t1]

    cleared = spine.dispatch("C_INTERLOCK", {"op": "freeze_clear"}, pid=1)
    assert cleared["data"]["freeze_ring"]["frozen"] is False

    # 7. CERN ATLAS FELIX E-Link Streaming: FIRST -> MIDDLE -> LAST reassembly + OUTOFBAND priority
    assert spine.dispatch("F_ELINK", {"op": "send", "elink": 10, "chunk_type": "FIRST", "payload": "GEM-"}, pid=1)["data"]["completed"] is False
    assert spine.dispatch("F_ELINK", {"op": "send", "elink": 10, "chunk_type": "MIDDLE", "payload": "FELIX-"}, pid=1)["data"]["completed"] is False
    last_r = spine.dispatch("F_ELINK", {"op": "send", "elink": 10, "chunk_type": "LAST", "payload": "OK"}, pid=1)
    assert last_r["data"]["completed"] is True
    # Inject out-of-band preempt on same channel -> must pop ahead of bulk data
    oob_r = spine.dispatch("F_ELINK", {"op": "send", "elink": 10, "chunk_type": "OUTOFBAND", "payload": "PREEMPT"}, pid=1)
    assert oob_r["data"]["out_of_band"] is True
    pop1 = spine.dispatch("F_ELINK", {"op": "recv", "elink": 10}, pid=1)["data"]["message"]
    pop2 = spine.dispatch("F_ELINK", {"op": "recv", "elink": 10}, pid=1)["data"]["message"]
    assert pop1["chunk_type"] == "OUTOFBAND" and pop1["text"] == "PREEMPT"
    assert pop2["text"] == "GEM-FELIX-OK"

    # 8. IBM AS/400 TIMI Typed Object Store: immutable *PROOF rejects illegal mutation method
    objs = spine.dispatch("I_OBJECT", {"op": "list"}, pid=1)
    assert objs["ok"] is True
    assert any(o["name"] == "SPATIAL_9LAWS" and o["immutable"] is True for o in objs["data"]["objects"])
    assert spine.dispatch("I_OBJECT", {"op": "invoke", "name": "SPATIAL_9LAWS", "method": "verify"}, pid=1)["ok"] is True
    bad_op = spine.dispatch("I_OBJECT", {"op": "invoke", "name": "SPATIAL_9LAWS", "method": "delete"}, pid=1)
    assert bad_op["ok"] is False
    assert bad_op["retcode"] == DRI_ERR_REDUCED_ACCESS


def test_dri_and_cern_primary_corpus_oracles_and_offline_fallback(tmp_path: Path) -> None:
    # Offline fallbacks when drive paths do not exist
    offline = query_dri_corpus("INT E0", fts_path=tmp_path / "missing.sqlite")
    assert offline["ok"] is False
    assert offline["drive_mounted"] is False
    assert offline["tokens_used"] == 0

    cern_offline = query_cern_boutique("wupper", inventory_path=tmp_path / "missing.jsonl")
    assert cern_offline["ok"] is False
    assert cern_offline["drive_mounted"] is False
    assert cern_offline["tokens_used"] == 0

    # Live read-only FTS5 check when /media/cowboy/research/GEM is mounted
    if DEFAULT_CORPUS_FTS_PATH.is_file():
        st = inspect_dri_archive_status()
        assert st["drive_mounted"] is True
        assert st["documents"] >= 200
        assert st["pages"] >= 10000
        res = query_dri_corpus("TRAP #2", family="cpm-68k", limit=3)
        assert res["ok"] is True
        assert res["hit_count"] >= 1
        assert res["tokens_used"] == 0

    # Live read-only CERN Boutique check when /media/cowboy/research/CERN/Boutique is mounted
    if DEFAULT_CERN_INVENTORY_PATH.is_file():
        cst = inspect_cern_boutique_status()
        assert cst["drive_mounted"] is True
        assert cst["regular_files"] >= 9000
        assert cst["sha256_mismatches"] == 0
        cres = query_cern_boutique("tim", limit=3)
        assert cres["ok"] is True
        assert cres["hit_count"] >= 1
        assert cres["tokens_used"] == 0


@pytest.mark.skipif(not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")), reason="no display server")
def test_gtk_window_wires_ai_os_spine_and_ipc_syscall(tmp_path: Path) -> None:
    import gi

    gi.require_version("Gtk", "3.0")
    from gi.repository import Gtk

    if not Gtk.init_check()[0]:
        pytest.skip("GTK could not initialize")

    os.environ["CAUSTIC_DISABLE_AGY_TAP"] = "1"
    cfg_dir = tmp_path / "caustic_cfg"
    cfg_dir.mkdir()
    old_cfg = os.environ.get("CAUSTIC_CONFIG_DIR")
    os.environ["CAUSTIC_CONFIG_DIR"] = str(cfg_dir)

    from caustic.events import CausticSession
    from caustic.gtk_app import CausticWindow, pump

    sess = CausticSession(session_dir=tmp_path / "sessions" / "ai-spine-test")
    win = CausticWindow(sess, embed_terminal=False)
    try:
        win.gem_rome_os_view._enable_webkit = False
        win.show_all()
        pump(until=lambda: win.bp_panel.get_allocated_width() > 20, timeout=2.0)

        out_path = tmp_path / "syscall_res.json"
        win._handle_ipc_command({
            "action": "AI_SYSCALL",
            "payload": {
                "syscall": "SYS_ABI",
                "pid": 1,
                "args": {},
                "out_path": str(out_path),
            },
        })
        res = json.loads(out_path.read_text(encoding="utf-8"))
        assert res["ok"] is True
        assert res["syscall"] == "SYS_ABI"
        assert len(res["data"]["syscalls"]) == 14

        sg = win.export_spatial_scene_graph()
        assert sg["ai_os_spine"]["contract"] == AI_OS_SPINE_CONTRACT
        assert sg["ai_os_spine"]["syscalls_available"] == 14
        assert sg["ai_os_spine"]["flexos_async"]["bounded_t1_ok"] is True
        assert sg["ai_os_spine"]["cern_interlock"]["fsm_one_hot_ok"] is True
        assert sg["ai_os_spine"]["felix_elink_bus"]["ring_capacity"] == 128
        assert sg["ai_os_spine"]["timi_object_store"]["object_count"] >= 4
    finally:
        win.destroy()
        pump(until=lambda: False, timeout=0.05)
        if old_cfg is None:
            os.environ.pop("CAUSTIC_CONFIG_DIR", None)
        else:
            os.environ["CAUSTIC_CONFIG_DIR"] = old_cfg
