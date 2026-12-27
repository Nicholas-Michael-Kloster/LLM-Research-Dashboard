"""Comprehensive tests for Digital Research FlexOS 286/386 Pillars 8-10 and Core-0 KVM support."""
from __future__ import annotations

import pathlib
import pytest

from caustic.ccpm_kernel import (
    DEFINE_MAX_DEPTH,
    OpenMode,
    PCP_ATTR,
    PCP_CHAR,
    PCP_EXT,
    RTMKernel,
    RWEDMask,
)
from caustic.flexos_drivers import (
    A_DEVLOCK,
    A_NODESCT,
    A_TEMP,
    DHF_DSYNC,
    DRI_ERR_ASR_CANNOT_WAIT,
    DRI_ERR_EVENT_CANCELLED,
    DRI_ERR_EVENT_NOCANCEL,
    DRI_ERR_NEXTASR_REQUIRED,
    DRI_ERR_WX_VIOLATION,
    DRI_EV_NOCANCEL,
    DRI_MRANGE_E_ERR,
    DRI_MRANGE_RD_ONLY,
    DRI_MRANGE_SYS_SPC,
    DRI_OK,
    DRI_RING_PL0,
    DRI_RING_PL3,
    DRI_SEG_CODE,
    DRI_SEG_DATA,
    DRI_SEG_EXEC,
    DRI_SEG_MLOCK,
    DRI_SEG_READ,
    DRI_SEG_WRITE,
    DriverHeader,
    DriverManager,
    DriverRequestBlock,
    FlexOSAsyncEngine,
    PipeManager,
    Rect,
    decode_nd_rpc,
    encode_nd_rpc,
    rc_clip_list,
    rc_intersect,
    verify_flexos_c99_lockstep,
)


def test_pillar8_c99_vs_python_1000_ops_lockstep() -> None:
    res = verify_flexos_c99_lockstep(ops=1000, seed=20261227)
    assert res["ok"] is True
    assert res["divergences"] == 0
    assert res["ops_tested"] == 1000
    assert res["asrs_executed"] > 0
    assert res["wx_violations_blocked"] > 0
    assert res["mrange_faults_blocked"] > 0
    assert res["constitutional"]["advisory_only"] is True


def test_pillar8_nextasr_chain_and_wait_rejection() -> None:
    eng = FlexOSAsyncEngine()
    rc, m0 = eng.ev_alloc(1, swi_vector=9)
    assert rc == DRI_OK and m0 == 1
    rc, m1 = eng.ev_alloc(1, flags=DRI_EV_NOCANCEL)
    assert rc == DRI_OK and m1 == 2

    wait_rc_in_asr = [0]

    def cb(e: FlexOSAsyncEngine, entry) -> None:
        if entry.fn_id == 10:
            wait_rc_in_asr[0], _ = e.ev_wait_mask(1, m0)
            assert e.nextasr(5, 11, allow_terminal=True) == DRI_OK

    assert eng.doasr_evb(5, 10, allow_terminal=False) == DRI_OK
    assert eng.dispatch_drain_asrs(cb) == 2
    assert wait_rc_in_asr[0] == DRI_ERR_ASR_CANNOT_WAIT
    assert eng.exec_log == [10, 11]
    assert eng.asrs_chained == 1

    # Missing nextasr triggers DRI_ERR_NEXTASR_REQUIRED
    assert eng.doasr_evb(5, 20, allow_terminal=False) == DRI_OK
    assert eng.dispatch_drain_asrs() == DRI_ERR_NEXTASR_REQUIRED
    assert eng.nextasr_faults == 1

    # EV_NOCANCEL blocks cancellation while cancelable arm preempts cleanly
    crc, cmask = eng.ev_cancel_mask(1, m1)
    assert crc == DRI_ERR_EVENT_NOCANCEL and cmask == 0
    crc2, cmask2 = eng.ev_cancel_mask(1, m0 | m1)
    assert crc2 == DRI_OK and cmask2 == m0
    rrc, rval = eng.ev_return(1, 0)
    assert rrc == DRI_OK and rval == DRI_ERR_EVENT_CANCELLED


def test_pillar9_rwed_wmex_bitorder_reduce_devlock_and_99_define() -> None:
    # Exact FlexOS wmex.h:640-651 bit order: OWNER[3:0] | GROUP[7:4] | WORLD[11:8]
    assert int(RWEDMask.OWNER_D) == 0x0001
    assert int(RWEDMask.OWNER_E) == 0x0002
    assert int(RWEDMask.OWNER_W) == 0x0004
    assert int(RWEDMask.OWNER_R) == 0x0008
    assert int(RWEDMask.GROUP_R) == 0x0080
    assert int(RWEDMask.WORLD_R) == 0x0800
    assert int(RWEDMask.DEFAULT_RW) == 0x088F

    k = RTMKernel()
    k.bdos.define_prefix("APP:", "SYS:")
    k.bdos.define_prefix("APP:", "TMP:", pid=7)  # PROCDEF overrides SYSDEF
    assert k.bdos.resolve_define("APP:trace.log") == "A:0/trace.log"
    assert k.bdos.resolve_define("APP:trace.log", pid=7) == "B:0/trace.log"
    assert k.bdos.resolve_define("APP:trace.log", pid=7, literal=True) == "APP:trace.log"

    # 99-level DEFINE loop detection
    k.bdos.define_prefix("LOOPA:", "LOOPB:")
    k.bdos.define_prefix("LOOPB:", "LOOPA:")
    with pytest.raises(RecursionError, match="DRI_ERR_DEFINE_DEPTH"):
        k.bdos.resolve_define("LOOPA:x", max_depth=DEFINE_MAX_DEPTH)

    # A_REDUCE monotonic downward capability attenuation + F_DEVLOCK
    res = k.bdos.open_file(
        drive="A",
        path="APP:ledger.db",
        pid=1,
        console=0,
        program="GATE",
        mode=OpenMode.UNLOCKED,
        reduced_access=int(RWEDMask.OWNER_R | RWEDMask.OWNER_W),
        devlock=True,
    )
    assert res["ok"] is True
    hid = res["handle_id"]
    # Widening fails; narrowing succeeds
    assert k.bdos.reduce_handle_access(hid, int(RWEDMask.OWNER_ALL))["ok"] is False
    assert k.bdos.reduce_handle_access(hid, int(RWEDMask.OWNER_R))["ok"] is True

    # Different PID blocked by DEVLOCK
    res2 = k.bdos.open_file(
        drive="A", path="APP:ledger.db", pid=2, console=1, program="OTHER", mode=OpenMode.READ_ONLY
    )
    assert res2["ok"] is False and res2["error"] == "DEVLOCK_CONFLICT"

    # MemoryManager W^X + 2-ring mrange() + MLOCK bound to Draughts square
    with pytest.raises(PermissionError, match="WX_VIOLATION"):
        k.mem.alloc(1, 64, label="bad_wx", seg_kind="CODE", perms=0x07)
    code_seg = k.mem.alloc(1, 128, label="king_code", seg_kind="CODE", ring=3, mlock=True, draughts_sq=1)
    sys_seg = k.mem.alloc(0, 128, label="pl0_gate", seg_kind="DATA", ring=0, mlock=True, draughts_sq=5)
    assert k.mem.mrange_check(3, code_seg.alloc_id, want_exec=True) == k.mem.MRANGE_RD_ONLY
    assert k.mem.mrange_check(3, code_seg.alloc_id, want_write=True) == k.mem.MRANGE_E_ERR
    assert k.mem.mrange_check(3, sys_seg.alloc_id) == k.mem.MRANGE_E_ERR
    assert k.mem.mrange_check(0, sys_seg.alloc_id, want_write=True) == k.mem.MRANGE_SYS_SPC


def test_pillar10_drivers_pipe_peek_vframe_rclib_and_nd_rpc() -> None:
    dm = DriverManager()
    # Halbwachs gate blocks unauthorized driver install
    denied = dm.s_install("rogue:", "UNTRUSTED", DriverHeader(name="rogue:"), halbwachs_allowed=False)
    assert denied["ok"] is False and denied["error"] == "HALBWACHS_INSTALL_DENIED"

    installed = dm.install_default_silicon_lanes()
    assert len(installed) == 5
    g = dm.dispatch("vulkan0:", "get", DriverRequestBlock(unitno=0, pid=1, flags=A_DEVLOCK))
    assert g["ok"] is True and g["endpoint"] == "http://127.0.0.1:8094"
    # Second PID blocked on write by A_DEVLOCK
    blocked = dm.dispatch("vulkan0:", "write", DriverRequestBlock(unitno=0, pid=2, payload={"x": 1}))
    assert blocked["ok"] is False and blocked["error"] == "DEVLOCK_CONFLICT"

    # pi: Pipe RM A_NODESCT non-destructive peek + A_TEMP delete-on-last-close
    pm = PipeManager()
    assert pm.create("tokens", flags=A_TEMP, pid=1)["ok"] is True
    assert pm.write("tokens", 1, {"tok": "SY", "phi4": 0.97})["depth"] == 1
    peek = pm.read("tokens", 2, flags=A_NODESCT)
    assert peek["status"] == "PEEK_OK" and peek["non_destructive"] is True and peek["depth"] == 1
    rd = pm.read("tokens", 1)
    assert rd["status"] == "READ_OK" and rd["depth"] == 0
    assert pm.close("tokens", 1)["deleted"] is True
    assert "pi:tokens" not in pm.pipes

    # 3-plane VFRAME taint & A_tau/Phi_4 provenance preservation + KCTRL/GIVE + wildcard LOOKUP
    k = RTMKernel()
    k.spawn_process("GEM_GATE", console=0)
    k.vc.vframe_alter(
        0, 2, 4, text="ALLOW", attr=0x1F, ext_meta={"taint": 0x0, "a_tau": 1, "phi_4": 0.99}
    )
    cp = k.vc.vframe_copy(0, 1, src_row=2, src_col=4, rows=1, cols=5, dst_row=0, dst_col=0, plane_mask=PCP_CHAR | PCP_ATTR | PCP_EXT)
    assert cp["cells_copied"] == 5 and cp["ext_cells_copied"] == 5
    assert k.consoles[1].vframe_ext[(0, 0)]["phi_4"] == 0.99 if hasattr(k, "consoles") else k.vc.consoles[1].vframe_ext[(0, 0)]["phi_4"] == 0.99
    assert k.vc.kctrl_give(0, 1)["owner_pid"] == 1
    lk = k.flexos_lookup("PROCESS", "GEM_*")
    assert lk["ok"] is True and lk["count"] == 1

    # GEM/3 rclib rect algebra & CP/NET Phase-2 RPC
    clipped = rc_clip_list(Rect(0, 0, 100, 100), [Rect(50, 50, 100, 100), Rect(200, 200, 10, 10)])
    assert clipped == [Rect(50, 50, 50, 50)]
    assert rc_intersect(Rect(0, 0, 10, 10), Rect(20, 20, 10, 10)) is None

    frame_b = encode_nd_rpc(dest_node=3, src_node=0, func_code=0x1C, payload={"svc": "SYSTAT_READ"})
    decoded = decode_nd_rpc(frame_b)
    assert decoded.dest_node == 3 and decoded.payload["svc"] == "SYSTAT_READ"
    with pytest.raises(ValueError, match="ND_RPC_INTEGRITY_MISMATCH"):
        decode_nd_rpc(frame_b.replace(b"SYSTAT_READ", b"TAMPERED___"))


def test_flexos_archive_imd_headers_decode_when_present() -> None:
    from caustic.ccpm_kvm_harness import FLEXOS_DEFAULT_IMAGES, unpack_imd_bytes_to_raw
    import zipfile

    zip_spec = FLEXOS_DEFAULT_IMAGES["flexos386"]
    zpath_str, member = zip_spec.split("::", 1)
    zpath = pathlib.Path(zpath_str)
    if not zpath.is_file():
        pytest.skip("Optional archival FlexOS 386 zip not mounted on this host")
    with zipfile.ZipFile(zpath, "r") as zf:
        raw, meta = unpack_imd_bytes_to_raw(zf.read(member))
    assert len(raw) == 1228800
    assert meta["pc_bios_bootable"] is True
    assert meta["pc_profile"] == "1.2MB_5.25_HD_15SEC"
