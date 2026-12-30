"""End-to-end verification tests for GEM Reactor (C99 freestanding + Linux epoll + compositor)."""
from __future__ import annotations

import ctypes
import json
from pathlib import Path
import subprocess
import sys

from caustic.gem_reactor import (
    GEM_CQE_PREEMPTED,
    GEM_CQE_WM_REDRAW,
    GEM_FSM_S0_IDLE,
    GEM_REACTOR_CONST_MASK,
    GemCqe,
    GemSqe,
    GemEpollLoop,
    NativeGemReactor,
    SleepMs,
    WaitIpc,
    Yield0,
    render_gem_reactor_plate_cairo,
    run_gem_reactor_proof_suite,
)


def test_c99_abi_parity_and_constitutional_mask() -> None:
    assert ctypes.sizeof(GemSqe) == 32
    assert ctypes.sizeof(GemCqe) == 16
    r = NativeGemReactor()
    assert r.constitutional_mask == GEM_REACTOR_CONST_MASK
    assert r.sizeof_bytes >= 8000
    assert r.state.fsm_state == GEM_FSM_S0_IDLE


def test_full_6_pillar_live_linux_epoll_and_freestanding_proof(tmp_path: Path) -> None:
    rep = run_gem_reactor_proof_suite(ring_ops=5000)
    assert rep["ok"] is True
    assert rep["all_6_pillars_pass"] is True
    assert len(rep["receipt_sha384"]) == 96
    assert rep["constitutional"]["advisory_only"] is True
    assert rep["constitutional"]["clinical_action_authorized"] is False

    p = rep["pillars"]
    assert p["1_os_multiplexer_epoll"]["pipes_verified"] == 4
    assert p["2_single_thread_event_loop"]["ipc_received"] == 4701
    assert p["2_single_thread_event_loop"]["budget_violations"] == 0
    assert p["3_zero_delay_yield0"]["exact_round_robin"] is True
    assert p["4_disjoint_compositor"]["pairwise_overlaps"] == 0
    assert p["4_disjoint_compositor"]["visible_area_px"] == 649960
    assert p["5_fixed_wire_ring_sqe_cqe"]["sqe_dropped"] == 0
    assert p["5_fixed_wire_ring_sqe_cqe"]["cqe_dropped"] == 0
    assert p["6_freestanding_rtos_fsm"]["libc_imports"] == 0
    assert p["6_freestanding_rtos_fsm"]["heap_bytes"] == 0

    # Render live PyCairo telemetry plate and verify non-empty PNG
    png_path = render_gem_reactor_plate_cairo(rep, tmp_path / "reactor_proof.png", width=1280, height=720)
    assert png_path.is_file() and png_path.stat().st_size > 20_000


def test_cooperative_timer_ipc_and_o1_preemption() -> None:
    loop = GemEpollLoop(budget_us=16000)
    trace: list[str] = []

    def _t_timer():
        trace.append("timer_start")
        yield SleepMs(2.0)
        trace.append("timer_done")
        return "T_OK"

    def _t_ipc():
        trace.append("ipc_wait")
        msg = yield WaitIpc()
        trace.append(f"ipc_{msg}")
        return msg

    def _t_kick(dst: int):
        yield Yield0()
        loop.send_ipc(dst, 1986)
        return True

    try:
        tid1 = loop.spawn(_t_timer(), priority=90)
        tid2 = loop.spawn(_t_ipc(), priority=80)
        loop.spawn(_t_kick(tid2), priority=85)
        res = loop.run_until_complete(max_ticks=500, timeout_s=2.0)
        assert res[tid1] == "T_OK"
        assert res[tid2] == 1986
        assert "ipc_1986" in trace and "timer_done" in trace

        # O(1) preemption returns FSM directly to S0_IDLE with CQE receipt
        loop.reactor.preempt(reason_tag=0x1234)
        assert loop.reactor.state.fsm_state == GEM_FSM_S0_IDLE
        cqe = loop.reactor.pop_cqe()
        assert cqe is not None and cqe["opcode"] == GEM_CQE_PREEMPTED
    finally:
        loop.close()


def test_cli_reactor_bench_json_and_png(tmp_path: Path) -> None:
    out_dir = tmp_path / "cli_reactor"
    proc = subprocess.run(
        [
            sys.executable, "-m", "caustic.cli", "reactor", "bench",
            "--ring-ops", "2000", "--out", str(out_dir), "--json",
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    doc = json.loads(proc.stdout)
    assert doc["ok"] is True
    assert doc["all_6_pillars_pass"] is True
    assert Path(doc["plate_png"]).is_file()
    assert Path(doc["receipt_json"]).is_file()
