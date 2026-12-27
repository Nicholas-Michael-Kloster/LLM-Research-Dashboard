"""Tests for Clean-Room Concurrent CP/M-86 2.0 (8-inch SSSD OEM Kit) XIOS Pillar."""
from __future__ import annotations

import struct

from caustic.ccpm20_xios import (
    CCPM20XiosEngine,
    CCPM20_XIOS_CONTRACT,
    DRI_CCB_CSM_BUFFERED,
    DRI_CCB_CSM_CTRLP,
    DRI_CCB_CSM_NOSWITCH,
    DRI_DMA_PHASE_BOUNCE_SPAN,
    DRI_DMA_PHASE_DIRECT_POST,
    DRI_DMA_PHASE_DIRECT_PRE,
    DRI_ERR_CCPM_HDR_INVALID,
    DRI_ERR_CCPM_MEM_LOW,
    DRI_ERR_CCPM_SEG_OVERLAP,
    DRI_ERR_DISK_RETRY_EXHAUSTED,
    DRI_ERR_DMA_64K_SPAN_UNBOUND,
    DRI_ERR_GFX_SWITCH_LOCKED,
    DRI_ERR_ISR_ILLEGAL_OS_CALL,
    DRI_ERR_ISR_STACK_CANARY,
    DRI_ERR_MDISK_ABSENT,
    DRI_ERR_STATLINE_BUSY,
    DRI_ERR_XIOS_ILL_FUNC,
    DRI_OK,
    DRI_XIOS20_FLAG_BELL,
    DRI_XIOS20_FLAG_FDC,
    DRI_XIOS20_FLAG_KEY,
    DRI_XIOS20_FLAG_MIN,
    DRI_XIOS20_FLAG_SEC,
    DRI_XIOS20_FLAG_TICK,
    DRI_XIOS20_ISR_EXIT_DISPATCHER,
    DRI_XIOS20_ISR_EXIT_IRET,
    DRI_XIOS20_ISR_KEYBOARD,
    DRI_XIOS20_ISR_OP_DEV_SETFLAG,
    DRI_XIOS20_ISR_TICK,
    EchoRspQueue,
    format_genccpm_in,
    parse_genccpm_in,
    verify_ccpm20_xios_c99_lockstep,
)
from caustic.ccpm_kernel import RTMKernel


def test_xios20_isr_two_entrypoint_and_canary_guards() -> None:
    eng = CCPM20XiosEngine(avail_mem_kb=256, mdisk_banks=2)
    assert eng.check_canaries() == DRI_OK
    assert eng.dispatch(14) == DRI_ERR_XIOS_ILL_FUNC

    # Outer TICK ISR + nested KEYBOARD ISR -> inner exits IRET, outer exits DISPATCHER
    assert eng.isr_enter(DRI_XIOS20_ISR_TICK) == DRI_OK
    assert eng.isr_os_call(141, 0) == DRI_ERR_ISR_ILLEGAL_OS_CALL
    assert eng.illegal_isr_calls == 1
    assert eng.isr_os_call(DRI_XIOS20_ISR_OP_DEV_SETFLAG, DRI_XIOS20_FLAG_TICK) == DRI_OK

    eng.kb_wait = 1
    rc_k, act_k = eng.i_keyboard(0x1E)
    assert rc_k == DRI_OK and act_k == DRI_XIOS20_ISR_EXIT_IRET
    assert eng.kb_wait == 0 and eng.flag_sets[DRI_XIOS20_FLAG_KEY] == 1

    # Second key while kb_wait==0 buffers without spuriously firing key_flag
    rc_k2, act_k2 = eng.i_keyboard(0x30)
    assert rc_k2 == DRI_OK and act_k2 == DRI_XIOS20_ISR_EXIT_IRET
    assert eng.flag_sets[DRI_XIOS20_FLAG_KEY] == 1

    rc_o, act_o = eng.isr_exit(DRI_XIOS20_ISR_TICK)
    assert rc_o == DRI_OK and act_o == DRI_XIOS20_ISR_EXIT_DISPATCHER

    # Background bell ignored; foreground bell fires bell_flag after duration ticks
    assert eng.emit_bell(1, 4) == DRI_OK
    assert eng.bg_bells_dropped == 1 and eng.bell_ticks == 0
    assert eng.emit_bell(0, 2) == DRI_OK
    assert eng.i_tick() == (DRI_OK, DRI_XIOS20_ISR_EXIT_DISPATCHER)
    assert eng.flag_sets[DRI_XIOS20_FLAG_BELL] == 0
    assert eng.i_tick() == (DRI_OK, DRI_XIOS20_ISR_EXIT_DISPATCHER)
    assert eng.flag_sets[DRI_XIOS20_FLAG_BELL] == 1

    # 58 more ticks complete 60 Hz second without tick_flag when tick_enabled==0
    prev_tick = eng.flag_sets[DRI_XIOS20_FLAG_TICK]
    for _ in range(58):
        eng.i_tick()
    assert eng.flag_sets[DRI_XIOS20_FLAG_SEC] == 1
    assert eng.flag_sets[DRI_XIOS20_FLAG_TICK] == prev_tick

    # FDC + unexpected IRQ
    assert eng.i_disk() == (DRI_OK, DRI_XIOS20_ISR_EXIT_DISPATCHER)
    assert eng.flag_sets[DRI_XIOS20_FLAG_FDC] == 1
    assert eng.i_unexpected() == (DRI_OK, DRI_XIOS20_ISR_EXIT_DISPATCHER)
    assert eng.unexpected_irqs == 1

    # Stack canary tamper detection
    eng.stack_disk[-1] = 0xBEEF
    assert eng.check_canaries() == DRI_ERR_ISR_STACK_CANARY
    assert eng.isr_enter(DRI_XIOS20_ISR_KEYBOARD) == DRI_ERR_ISR_STACK_CANARY


def test_dma_64k_bounce_splitting_and_two_tier_recovery() -> None:
    # Mid-sector straddle across 0x10000: 0x0FD0:0x0000 -> 1 direct, 1 bounce, 6 direct
    rc, plan = CCPM20XiosEngine.plan_dma_transfer(0x0FD0, 0x0000, 8, 512)
    assert rc == DRI_OK and plan is not None
    assert plan.crossed_64k is True
    assert len(plan.chunks) == 3
    assert plan.chunks[0].phase == DRI_DMA_PHASE_DIRECT_PRE and plan.chunks[0].sector_count == 1
    assert plan.chunks[1].phase == DRI_DMA_PHASE_BOUNCE_SPAN and plan.chunks[1].uses_bounce is True
    assert plan.chunks[2].phase == DRI_DMA_PHASE_DIRECT_POST and plan.chunks[2].sector_count == 6
    for ch in plan.chunks:
        if not ch.uses_bounce:
            assert (ch.phys_addr20 & 0xFFFF) + ch.byte_len <= 65536

    # Reject transfers exceeding a single 64 KiB DMA page window
    rc_big, _ = CCPM20XiosEngine.plan_dma_transfer(0x1000, 0x0000, 200, 512)
    assert rc_big == DRI_ERR_DMA_64K_SPAN_UNBOUND

    # 2-tier retry x recalibrate recovery
    eng = CCPM20XiosEngine()
    calls = {"n": 0}

    def flaky_fdc(_chunk, _is_write, _att, _recal) -> int:
        calls["n"] += 1
        return DRI_OK if calls["n"] > 4 else DRI_ERR_DISK_RETRY_EXHAUSTED

    rc_io, st = eng.disk_io_recover(0x0FD0, 0x0000, 8, flaky_fdc, retry_max=3, recal_max=3)
    assert rc_io == DRI_OK
    assert eng.disk_busy == 0
    assert st["recals_used"] == 1
    assert st["bounce_sectors"] == 1
    assert st["direct_sectors"] == 7

    # Persistent failure exhausts retries and always clears disk_busy
    rc_fail, st_fail = eng.disk_io_recover(
        0x1000, 0x0000, 2, lambda *_: DRI_ERR_DISK_RETRY_EXHAUSTED, retry_max=2, recal_max=2
    )
    assert rc_fail == DRI_ERR_DISK_RETRY_EXHAUSTED
    assert eng.disk_busy == 0 and st_fail["phys_calls"] == 4


def test_mfl_trim_mdisk_statline_loader_and_kernel_wiring() -> None:
    eng = CCPM20XiosEngine(avail_mem_kb=256, mdisk_banks=3)
    assert eng.io_seldsk(12) == (DRI_OK, 191)
    eng.probe_mdisk(0)
    assert eng.io_seldsk(12) == (DRI_ERR_MDISK_ABSENT, 0)
    eng.probe_mdisk(2)
    assert eng.io_seldsk(12) == (DRI_OK, 127) and eng.mdisk_scrub_byte == 0xE5

    for p in (0x1000, 0x2000, 0x3000, 0x4000):
        assert eng.add_md(p, 0x1000) == DRI_OK
    rc_t, trimmed, recycled = eng.mfl_trim(192)
    assert rc_t == DRI_OK and trimmed == 2 and recycled == 2
    assert eng.mfl_count + eng.mdul_count == len(eng.mds)

    # csm_noswitch lock + statline + BCD TOD midnight rollover
    eng.ccbs[0].state |= DRI_CCB_CSM_NOSWITCH | DRI_CCB_CSM_CTRLP | DRI_CCB_CSM_BUFFERED
    eng.ccbs[0].mimic_list = 1
    assert eng.io_switch(1) == DRI_ERR_GFX_SWITCH_LOCKED
    eng.open_vec = (1 << 0) | (1 << 12)
    eng.tod_hour_bcd, eng.tod_min_bcd, eng.tod_sec_bcd = 0x23, 0x59, 0x59
    day0 = eng.tod_day
    assert eng.clock_rsp_step() == DRI_OK
    assert eng.tod_day == day0 + 1 and eng.flag_sets[DRI_XIOS20_FLAG_MIN] == 1
    rc_s, line = eng.statline_update(0)
    assert rc_s == DRI_OK and "Console=0" in line and "Mimic=L1" in line and "Open:AM" in line and "00:00:00" in line

    # Special line locks out normal update until 0xFFFF restore
    assert eng.statline_update(1, "SPECIAL STATUS")[0] == DRI_OK
    assert eng.statline_update(0)[0] == DRI_ERR_STATLINE_BUSY
    assert eng.statline_update(0xFFFF)[0] == DRI_OK

    # Restored LOAD.A86 128B CCPM.SYS header verifier
    hdr = bytearray(128)
    struct.pack_into("<BHHHH", hdr, 0, 1, 0x0800, 0x1008, 0x0800, 0)
    struct.pack_into("<BHHHH", hdr, 9, 2, 0x0400, 0x1808, 0x0400, 0)
    assert CCPM20XiosEngine.validate_ccpm_sys_header(bytes(hdr), avail_mem_kb=160)[0] == DRI_OK
    assert CCPM20XiosEngine.validate_ccpm_sys_header(bytes(hdr), avail_mem_kb=128)[0] == DRI_ERR_CCPM_MEM_LOW
    assert CCPM20XiosEngine.validate_ccpm_sys_header(bytes(hdr), avail_mem_kb=256, loader_seg=0x1800)[0] == DRI_ERR_CCPM_SEG_OVERLAP
    struct.pack_into("<H", hdr, 12, 0x1900)
    assert CCPM20XiosEngine.validate_ccpm_sys_header(bytes(hdr), avail_mem_kb=256)[0] == DRI_ERR_CCPM_HDR_INVALID

    # GENCCPM.IN round-trip & RTMKernel wiring
    sample_in = (
        "OSLABEL\r\nConcurrent CP/M-86 Version 2.0 4/8/83\r\n\r\n"
        "DELETESYS\r\nSYSPARAMS\r\nsysdrive=A: tmpdrive=A: cmdlogging=on osstart=1008\r\n\r\n"
        "MEMORY\r\ndelete=* add=2000,6000,200\r\n\r\nDISKBUFFERS\r\nA:\r\n8\r\nhashing\r\n\r\nRSPS\r\n\r\nGENSYS\r\n"
    )
    parsed = parse_genccpm_in(sample_in)
    assert parsed["sysparams"]["osstart"] == "1008"
    assert parse_genccpm_in(format_genccpm_in(parsed))["sysparams"]["cmdlogging"] == "on"

    k = RTMKernel()
    k.vc.consoles[0].csm_ctrlP = True
    k.vc.consoles[0].c_mimic = 1
    sl = k.vc.render_status_line(open_vec=0x1001, tod_hhmmss="12:34:56")
    assert len(sl) == 80 and "Console=0" in sl and "Mimic=L1" in sl and "Open:AM" in sl and "12:34:56" in sl
    res_imp = k.batch.import_genccpm_in(sample_in)
    assert res_imp["ok"] is True and res_imp["genccpm_in"]["gensys"] is True

    # EchoRspQueue contract
    echo = EchoRspQueue()
    assert echo.q_write(2, "HELLO CCPM20") is True
    step = echo.step()
    assert step == {"console": 2, "echoed": "HELLO CCPM20", "detached": True}
    assert echo.attached_console is None


def test_c99_python_lockstep_differential_verifier() -> None:
    res = verify_ccpm20_xios_c99_lockstep(seed=1983, ops=250)
    assert res["contract"] == CCPM20_XIOS_CONTRACT
    assert res["ok"] is True
    assert res["mismatch_count"] == 0
    assert res["ops_executed"] == 250
    assert len(res["receipt_sha384"]) == 96
    assert res["constitutional"]["advisory_only"] is True
