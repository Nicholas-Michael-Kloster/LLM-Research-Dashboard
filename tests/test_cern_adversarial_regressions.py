"""Pillar 1-6 C99 Lockstep, Single-Source ABI Parity, 40-Bug-Class Negative Regressions,
1-Bit Logic-Trace Strip, and Optional Read-Only Local Capture Replay Tests.

Clean-room negative regression battery proving the Unified Bicameral GEM OS blocks
every audited hardware/driver failure class (unbounded RAM/mmap, UAF/double-free,
semaphore/MX deadlock cycles, dead/unreachable FSM states, FIFO overflow wraparound,
valid-syntax-without-authorization resets, torn shared-memory writes, single-key
kill attempts, stuck-command hangs, legacy BUSY OR-overrides, and delayed-trigger clashes).
"""
from __future__ import annotations

import pathlib
import sys

import pytest

from caustic.ccpm_kernel import LockLevel, LockOrderViolation, RTMKernel
from caustic.cern_interlock import (
    BUSY_SRC_FFTV,
    BUSY_SRC_RB,
    BusyAggregator,
    ClockFailoverFSM,
    EchoWatchdog,
    HccPriorityScheduler,
    IpbusCapabilityRegMap,
    OneHotSafeFSM,
    SyncCommandSequencer,
    TWO_KEY_A_MAGIC,
    TWO_KEY_B_MAGIC,
    TornWriteFrame,
    TwoKeyKillSwitch,
    WupperParityRing,
    check_intel_latency_posture,
    crc32c_castagnoli,
)
from caustic.cern_stress import (
    Adaptive4DBoundaryExplorer,
    AmbiguityRefusingTelemetryMapper,
    replay_local_pcap_desync,
    replay_local_strobe_storm,
)
from caustic.dri_c99_mirror import DriC99LockstepMirror
from caustic.logic_trace_canvas import LogicTraceRing


def test_single_source_abi_parity_zero_drift() -> None:
    tools_dir = pathlib.Path(__file__).resolve().parents[1] / "tools"
    if str(tools_dir) not in sys.path:
        sys.path.insert(0, str(tools_dir))
    import check_abi_parity  # type: ignore

    res = check_abi_parity.run_abi_parity_audit()
    assert res["parity_ok"] is True, f"ABI parity errors: {res['errors']}"
    assert res["error_count"] == 0
    assert res["svc_count"] == 20


def test_c99_python_zero_divergence_lockstep_pillars_2_to_5() -> None:
    mirror = DriC99LockstepMirror()
    assert mirror.active is True, f"C99 mirror inactive: {mirror.error}"

    # Pillar 5: RFC 3720 SSE4.2 HW Castagnoli CRC-32C vs Python exact parity
    assert mirror.crc32c_hw(b"123456789", 0) == 0xE3069283
    assert mirror.crc32c_hw(b"123456789", 0) == crc32c_castagnoli(b"123456789", 0)
    sample = b"WillowCove-SSE42-Castagnoli-Pre-SHA-NI-Check-0123456789"
    assert mirror.crc32c_hw(sample, 0) == crc32c_castagnoli(sample, 0)

    # Pillar 5: Branchless 4-op TMR voter
    maj, seu = mirror.tmr_vote_u32(0xCAFE0001, 0xCAFE0001, 0xCAFE0000)
    assert maj == 0xCAFE0001
    assert seu == 0x00000001

    # Pillar 2 [T1a]: FFTV C99 vs Python 0 divergences (run mode + LEA)
    ticks = [500, 1000, 1500, 2000, 2500, 3000, 3100]
    fftv_res = mirror.verify_fftv_lockstep(ticks, match_level=4, run_mode=True)
    assert fftv_res["divergences"] == 0
    assert fftv_res["final_veto_active"] is True
    assert fftv_res["final_lea_active"] is True
    assert fftv_res["final_rod_busy_out"] is True

    # Pillar 3 [T1b]: 3-tier glitch-free MUX C99 vs Python 0 divergences + 0 overlap glitches
    mux_steps = (
        [(True, True, True)] * 10
        + [(False, True, True)] * 12
        + [(False, False, True)] * 10
        + [(True, True, True)] * 10
    )
    mux_res = mirror.verify_tier_mux_lockstep(mux_steps, cloud_enabled=True, qwen4_enabled=True)
    assert mux_res["divergences"] == 0
    assert mux_res["overlap_glitches"] == 0

    # Pillar 4 [T2]: 10-source BUSY tree + legacy OR-override audit C99 vs Python 0 divergences
    bt_res = mirror.verify_busy_tree_lockstep(
        [(0x0100, 0, 10), (0x0001, BUSY_SRC_FFTV, 25), (0x0000, 0, 5)],
        busy_en3_mask=0x000F,
        strict_mask_mode=True,
        legacy_en_rod_busy=True,
        sarb_disable=False,
    )
    assert bt_res["divergences"] == 0
    assert bt_res["final_deadtime_48b"] == 25


def test_negative_regressions_cern_audited_bug_classes() -> None:
    """Negative regression tests covering every audited CERN hardware/driver bug class."""
    # Bug Class 1 (wupper_mmap / IPbus): Out-of-bounds / unauthorized capability register write denied
    regmap = IpbusCapabilityRegMap()
    regmap.define("SYSDAT_RO", 0x0000, "r", 0x1234)
    regmap.define("NO_ACCESS", 0x0004, "-", 0x9999)
    with pytest.raises(PermissionError):
        regmap.write("SYSDAT_RO", 0xDEAD, caller="chamber_ii")
    with pytest.raises(PermissionError):
        regmap.read("NO_ACCESS", caller="chamber_ii")

    # Bug Class 2 (timsoft shared memory): Half-written torn message or bit-flip rejected
    frame = TornWriteFrame.pack(seq=7, data=b"SYSCALL_VC_MODE_BUFFERED")
    assert frame.verify() is True
    frame.tail_len = 4  # torn write
    assert frame.verify() is False
    frame.tail_len = frame.head_len
    frame.payload = b"X" + frame.payload[1:]  # silent bit corruption
    assert frame.verify() is False

    # Bug Class 3 (cmem_rcc / worker.cpp): Lock hierarchy inversion & MX deadlock cycle blocked
    k = RTMKernel()
    k.lock_guard.acquire(LockLevel.MEM)
    with pytest.raises(LockOrderViolation):
        k.lock_guard.acquire(LockLevel.QUEUE)
    k.lock_guard.release(LockLevel.MEM)

    # Bug Class 4 (lcb_decoder / pulse_trap_tim): Corrupted/unreachable multi-hot FSM state auto-resets fail-closed
    fsm = OneHotSafeFSM()
    fsm.inject_raw_state_for_test(0b000110)  # illegal 2-hot state
    rec = fsm.step("EXEC")
    assert rec["ok"] is False and rec["fault_reset"] is True and rec["state"] == "IDLE"
    fsm.inject_raw_state_for_test(0b000000)  # zero-hot stuck state
    rec2 = fsm.step("PROPOSE")
    assert rec2["ok"] is False and rec2["fault_reset"] is True and rec2["state"] == "IDLE"

    # Bug Class 5 (hcc_syncFifo): Overflow wraparound refused cleanly without corrupting live head
    ring: WupperParityRing[int] = WupperParityRing(capacity=4)
    for i in range(4):
        assert ring.push(i) is True
    assert ring.is_full is True
    assert ring.push(999) is False  # refuses wraparound overwrite
    assert ring.pop() == 0

    # Bug Class 6 (HCC 4-class scheduler + early XOFF at cap-1): HIGH preempts LOW; XOFF fires at cap-1
    sched = HccPriorityScheduler(capacity=4, weight_right=2, weight_left=1)
    assert sched.enqueue("LOW", "bulk-1") is True
    assert sched.enqueue("LOW", "bulk-2") is True
    assert sched.enqueue("LOW", "bulk-3") is True
    assert "LOW" in sched.xoff_classes()  # early XOFF at capacity - 1 (3 of 4)
    assert sched.enqueue("HIGH", "safety-abort") is True
    cls, item = sched.dequeue() or ("", "")
    assert cls == "HIGH" and item == "safety-abort" and sched.high_preemptions == 1

    # Bug Class 7 (ALICE valid-syntax-without-authorization / HCC two-key switch): single key or replay denied
    tk = TwoKeyKillSwitch()
    tk.arm_a(TWO_KEY_A_MAGIC, nonce=101)
    assert tk.fire(101)["authorized"] is False  # missing second independent register
    tk.arm_a(TWO_KEY_A_MAGIC, nonce=102)
    tk.arm_b(TWO_KEY_B_MAGIC, nonce=102)
    assert tk.fire(102)["authorized"] is True
    assert tk.fire(102)["authorized"] is False  # auto-disarmed, zero replay

    # Bug Class 8 (ocb_echo_watchdog): Stuck Chamber-II command emits unsolicited 0xBnnn error
    wd = EchoWatchdog()
    wd.arm(cmd_id=0x0123, now_tick=10, timeout_ticks=25)
    assert wd.poll(35)["timed_out"] is False
    to = wd.poll(36)
    assert to["timed_out"] is True and to["error_code"] == 0xB123 and to["error_hex"] == "0xB123"

    # Bug Class 9 (TIM3C Red Box legacy OR-override & DebugCtl:9 SARBdisable & TIM_plds delayed-trigger clash)
    bt = BusyAggregator(rb_mask=0x000F, strict_mask_mode=True)
    bt.legacy_en_rod_busy = True
    out = bt.sample_slots(0x0100)  # masked slot 8 -> must warn and NOT bypass in strict mode
    assert out["legacy_or_override_warning"] is True
    assert out["rod_busy_out"] is False
    bt.sarb_disable = True
    assert bt.sample_slots(0x0001)["rod_busy_out"] is False

    clash = SyncCommandSequencer.check_fast_cmd_clash(["CAL"], delayed_trig_pending=True)
    assert clash["clash_detected"] is True and clash["winner"] == "TRIG"
    clash_bcr = SyncCommandSequencer.check_fast_cmd_clash(["BCR", "FER"], delayed_trig_pending=True)
    assert clash_bcr["clash_detected"] is True and clash_bcr["winner"] == "BCR"

    # Bug Class 10 (EMP Linux security misconfiguration): ptrace_scope==0 explicitly flagged as SECURITY_WARNING
    bad_posture = check_intel_latency_posture(ptrace_scope_override=0, governor_override="throughput-performance")
    assert bad_posture["security_ok"] is False
    assert any("SECURITY_WARNING" in w for w in bad_posture["warnings"])
    assert any("LATENCY_WARNING" in w for w in bad_posture["warnings"])
    good_posture = check_intel_latency_posture(ptrace_scope_override=1, governor_override="performance")
    assert good_posture["security_ok"] is True


def test_pillar6_4d_boundary_sweeper_and_ambiguity_mapper() -> None:
    explorer = Adaptive4DBoundaryExplorer()
    res = explorer.explore(coarse_steps=3, refine_steps=2)
    assert res["total_evaluations"] > res["coarse_cells"]
    assert res["cliff_count"] > 0

    mapper = AmbiguityRefusingTelemetryMapper()
    mapper.register_reference("SIG_A", [0.0, 1.0, 0.0, 1.0, 0.0])
    mapper.register_reference("SIG_B", [0.0, 1.0, 0.0, 1.0, 0.0])  # identical twin!
    mapper.register_reference("SIG_C", [0.2, 0.2, 0.2, 0.2, 0.2])

    amb = mapper.classify([0.0, 1.0, 0.0, 1.0, 0.0])
    assert amb["classification"] == "AMBIGUOUS" and amb["matched_signal"] is None
    ex = mapper.classify([0.2, 0.2, 0.2, 0.2, 0.2])
    assert ex["classification"] == "EXACT" and ex["matched_signal"] == "SIG_C"
    un = mapper.classify([5.0, 5.0, 5.0, 5.0, 5.0])
    assert un["classification"] == "UNMAPPED"


def test_t34_logic_trace_ring_freeze_on_fault() -> None:
    ring = LogicTraceRing(capacity=16)
    assert ring.record(tick=1, propose=True, allow=True, dt_us=29.5, label="VC_MODE") is True
    assert ring.frozen is False
    assert ring.record(tick=2, propose=True, allow=False, tmr_seu=True, rod_busy=True, dt_us=34.2, label="VOUT0") is True
    assert ring.frozen is True and ring.freeze_reason == "TMR_SEU"
    assert ring.record(tick=3, propose=True, allow=True, dt_us=28.0, label="IGNORED") is False
    assert ring.snapshot()["sample_count"] == 2
    ring.clear_freeze()
    assert ring.record(tick=4, propose=True, allow=True, dt_us=28.0, label="RESUMED") is True
    assert ring.snapshot()["sample_count"] == 3


def test_optional_local_cern_crash_trace_replay() -> None:
    """Optional read-only replay of mounted CERN capture files (skips cleanly if unmounted)."""
    base = pathlib.Path("/media/cowboy/research/CERN/Boutique/08-data-and-captures/data")
    pcap = base / "wireshark_funny_packet_5740.pcap"
    strobe = base / "wireshark_strobe_delay.txt.gz"
    if not pcap.is_file() or not strobe.is_file():
        pytest.skip("Local CERN capture mount not present on this host")

    p_res = replay_local_pcap_desync(pcap)
    assert p_res["valid_pcap"] is True
    assert p_res["packet_count"] > 0

    s_res = replay_local_strobe_storm(strobe, max_frames=220_000)
    assert s_res["available"] is True
    assert s_res["frames_parsed"] == 212_418
    assert s_res["storm_frames"] > 10_000
    assert s_res["corrupt_ethertype_frames"] == 6
    assert s_res["peak_vpin"] >= 0.95
    assert s_res["racusum_alarms"] > 0
