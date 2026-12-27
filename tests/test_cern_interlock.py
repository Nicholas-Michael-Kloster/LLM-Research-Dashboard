"""Unit tests for all 10 clean-room CERN LHC-DAQ & TIM hardware-reliability primitives."""
from __future__ import annotations

import pytest

from caustic.cern_interlock import (
    BusyAggregator,
    CernInterlockSupervisor,
    ClockFailoverFSM,
    Ds2401Identity,
    IpbusCapabilityRegMap,
    LcbFastBypassChannel,
    OneHotSafeFSM,
    PostMortemFreezeRing,
    ResonantTriggerVeto,
    SyncCommandSequencer,
    TripleModularVoter,
    WupperParityRing,
    WupperReorderBuffer,
    XoffMonitor,
    crc20_lcb,
    decode_6b8b,
    encode_6b8b,
)


def test_triple_modular_voter_bits_and_symbols() -> None:
    u = TripleModularVoter.vote_bits(1, 1, 1)
    assert u["majority"] == 1 and u["seu"] is False and u["unanimous"] is True
    f = TripleModularVoter.vote_bits(1, 0, 1)
    assert f["majority"] == 1 and f["seu"] is True and f["faulty_lane"] == "B"

    s_ok = TripleModularVoter.vote_symbols("VC_MODE", "VC_MODE", "SYSTAT_READ")
    assert s_ok["majority"] == "VC_MODE" and s_ok["seu"] is True and s_ok["faulty_voter"] == "silicon"
    s_split = TripleModularVoter.vote_symbols("VC_MODE", "RTM_ABORT", "SYSTAT_READ")
    assert s_split["split_3way"] is True and s_split["majority"] == "ABSTAIN" and s_split["seu"] is True


def test_one_hot_safe_fsm_enforces_popcount_and_recovers_fail_closed() -> None:
    fsm = OneHotSafeFSM()
    assert fsm.verify_one_hot() is True and fsm.state_name == "IDLE"
    assert fsm.step("PROPOSE")["ok"] is True
    assert fsm.step("GATE")["ok"] is True
    # Illegal jump GATE -> EXEC directly must reset to IDLE
    bad = fsm.step("EXEC")
    assert bad["ok"] is False and bad["fault_reset"] is True and fsm.state_name == "IDLE"
    # Corrupted multi-hot state (e.g. SEU bit-flip) must fail-closed to IDLE
    fsm.inject_raw_state_for_test(0b000110)
    assert fsm.verify_one_hot() is False
    rec = fsm.step("PROPOSE")
    assert rec["fault_reset"] is True and fsm.state_name == "IDLE" and fsm.verify_one_hot() is True


def test_wupper_parity_ring_xoff_and_post_mortem_freeze() -> None:
    ring: WupperParityRing[int] = WupperParityRing(capacity=4)
    assert ring.is_empty and not ring.is_full
    for i in range(4):
        assert ring.push(i) is True
    assert ring.is_full and ring.push(99) is False
    assert [ring.pop() for _ in range(4)] == [0, 1, 2, 3]
    assert ring.is_empty

    xoff = XoffMonitor(thresh_assert_free=2, thresh_negate_free=5)
    assert xoff.sample(6)["xoff_active"] is False
    assert xoff.sample(2)["xoff_active"] is True
    # Hysteresis band: free=4 stays asserted until >= 5
    assert xoff.sample(4)["xoff_active"] is True
    assert xoff.sample(5)["xoff_active"] is False
    assert xoff.xoff_count == 1 and xoff.peak_duration == 2

    pm = PostMortemFreezeRing(capacity=8)
    assert pm.record({"ev": 1}) is True
    snap = pm.trigger_freeze("SEU_TRIP")
    assert snap["frozen"] is True and len(snap["frozen_sha384"]) == 32
    assert pm.record({"ev": 2}) is False


def test_wupper_reorder_buffer_retires_in_order() -> None:
    rob: WupperReorderBuffer[str] = WupperReorderBuffer(max_tags=4)
    t0 = rob.allocate_tag()
    t1 = rob.allocate_tag()
    t2 = rob.allocate_tag()
    # Out-of-order completions buffer until head t0 arrives
    assert rob.complete(t2, "C") == []
    assert rob.complete(t1, "B") == []
    retired = rob.complete(t0, "A")
    assert retired == [(t0, "A"), (t1, "B"), (t2, "C")]
    assert rob.outstanding_count == 0


def test_lcb_6b8b_crc20_ds2401_and_fast_bypass_preemption() -> None:
    for v in range(64):
        sym = encode_6b8b(v)
        assert bin(sym).count("1") == 4
        assert decode_6b8b(sym) == v
        # Any single-bit flip breaks 4-of-8 weight and raises ValueError
        with pytest.raises(ValueError):
            decode_6b8b(sym ^ 1)

    c1 = crc20_lcb(b"BICAMERAL_OS")
    c2 = crc20_lcb(b"BICAMERAL_OT")
    assert 0 <= c1 <= 0xFFFFF and c1 != c2

    ident = Ds2401Identity.build(b"\x01\x02\x03\x04\x05\x06")
    assert ident.verify() is True and len(ident.hex_rom()) == 16
    bad_ident = Ds2401Identity(ident.family_code, ident.uid_bytes, ident.crc8 ^ 0xFF)
    assert bad_ident.verify() is False

    ch = LcbFastBypassChannel()
    ch.enqueue_slow(5, b"slow1")
    ch.enqueue_slow(6, b"slow2")
    ch.inject_fast_bypass(1, b"ABORT")
    first = ch.pop_next()
    assert first is not None and first["lane"] == "FAST_BYPASS" and first["opcode6"] == 1 and first["crc20_valid"]
    second = ch.pop_next()
    assert second is not None and second["lane"] == "SLOW_CBUS" and second["opcode6"] == 5


def test_ipbus_capability_regmap_enforces_ro_and_lockout() -> None:
    rm = IpbusCapabilityRegMap()
    rm.define("SYSDAT", 0x0, "r", 42)
    rm.define("LOCKOUT", 0x4, "-", 1)
    assert rm.read("SYSDAT") == 42
    with pytest.raises(PermissionError):
        rm.write("SYSDAT", 99)
    with pytest.raises(PermissionError):
        rm.read("LOCKOUT")
    with pytest.raises(PermissionError):
        rm.write("LOCKOUT", 0)


def test_tim_clock_failover_busy_aggregator_fftv_and_sync_sequencer() -> None:
    # 7. ClockFailoverFSM: primary TTC -> <=3-tick auto failover -> >4-tick fault -> auto-recover
    clk = ClockFailoverFSM()
    clk.ttc_enabled = True
    r_ok = clk.step(ttc_clk_on=True, ttc_ready=True, qpll_locked=True)
    assert r_ok["active_clock"] == "TTCCLK" and r_ok["tim_ok"] is True
    for _ in range(3):
        r_fail = clk.step(ttc_clk_on=False, ttc_ready=False, qpll_locked=False)
    assert r_fail["active_clock"] == "INTCLK" and r_fail["failover_count"] == 1
    clk.step(ttc_clk_on=False)
    r_fault = clk.step(ttc_clk_on=False)
    assert r_fault["clock_fault"] is True and r_fault["tim_ok"] is False
    r_rec = clk.step(ttc_clk_on=True, ttc_ready=True, qpll_locked=True)
    assert r_rec["tim_ok"] is True and r_rec["active_clock"] == "TTCCLK"

    # 8. BusyAggregator: masked slot bypass & dual 48-bit deadtime
    busy = BusyAggregator(rb_mask=0x00FF)
    s_masked = busy.sample_slots(0x0100)  # bit 8 masked off
    assert s_masked["rod_busy_out"] is False
    s_hit = busy.sample_slots(0x0004, fftv_veto_on=True, ticks=100)
    assert s_hit["rod_busy_out"] is True and s_hit["overall_deadtime_48b"] == 100 and s_hit["fftv_deadtime_48b"] == 100

    # 9. ResonantTriggerVeto (FFTV + 2 us LEA + dual-lock disable)
    fftv = ResonantTriggerVeto(match_level=4, run_mode=True)
    fftv.software_disable = True
    assert fftv.disabled is False  # Hardware jumper still armed!
    t = 0
    res = {}
    for _ in range(6):
        t += 1000  # 40 kHz periodic inside [85, 2666); hits match_level=4 on 6th trigger
        res = fftv.observe_trigger(t)
    assert res["veto_active"] is True and res["lea_active"] is False and res["assert_rod_busy_out"] is True
    # Trigger persisting > 2 us (80 ticks) after veto triggers LEA hard lockout
    lea = fftv.observe_trigger(t + 120)
    assert lea["lea_active"] is True and lea["blocked"] is True and lea["assert_rod_busy_out"] is True and lea["tim_ok"] is False
    # Cannot clear LEA before 1 ms veto expires
    assert fftv.clear_lea(t + 500) is False
    assert fftv.clear_lea(t + 45000) is True and fftv.lea_active is False

    # 10. SyncCommandSequencer: lockout, 64-event FIFO, and >50 ns latency rejection
    seq = SyncCommandSequencer()
    assert seq.issue("L1A", 10, measured_latency_ns=29.0)["ok"] is True
    assert seq.issue("L1A", 11)["ok"] is False  # 3-tick protocol deadtime lockout
    assert seq.issue("L1A", 15, measured_latency_ns=62.0)["ok"] is False  # exceeds 50 ns budget
    assert seq.issue("BCR", 20)["bcr_stagger_clks"] == 6

    sup = CernInterlockSupervisor()
    st = sup.status()
    assert st["ds2401_valid"] is True and st["fsm_one_hot_ok"] is True and st["tim_ok"] is True
