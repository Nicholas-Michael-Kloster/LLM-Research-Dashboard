"""Comprehensive tests for FlexOS Pillars 11-12, Archive Catalog, and Ephemeral KVM/SASID Helpers."""
from __future__ import annotations

import json
import pathlib
import tempfile
import pytest

from caustic.dri_c99_mirror import DriC99LockstepMirror
from caustic.flexos_drivers import (
    A_DEVLOCK,
    A_NODESCT,
    DRI_ERR_FULL,
    DRI_ERR_INVALID,
    DRI_OK,
    DriverManager,
    DriverRequestBlock,
)
from caustic.flexos_kvm_lab import (
    FLEXOS_DEBUG_IMAGES,
    FLEXOS_SYM_MEMBERS,
    load_flex386_sym_table,
    prepare_ephemeral_dri50_debug_floppy,
    reconcile_com0_output_with_sym,
)
from caustic.flexos_pillars_11_12 import (
    DRI_DR_ACCESS_EXEC,
    DRI_DR_ACCESS_READ,
    DRI_DR_ACCESS_WRITE,
    DRI_ERR_LOCK_CONFLICT,
    DRI_ERR_NET_CONFAIL,
    DRI_ERR_NET_LNAMESET,
    DRI_ERR_NET_MOREDATA,
    DRI_ERR_NET_NO_OIP,
    DRI_ERR_NET_REQTMO,
    DRI_ERR_SM_REMOTE_DENIED,
    DRI_ERR_SUBDRV_PERMANENT,
    DRI_ERR_UNOWNED_MX,
    DRI_ERR_V86_PRIV_TRAP,
    DRI_ERR_V86_RANGE_FAULT,
    DRI_ERR_WM_FULL,
    DRI_NET_NOIP_MAX,
    DRI_NET_OIP_BYTES,
    DRI_SUBDRV_FLAG_NEEDSD,
    DRI_SUBDRV_REMOVABLE,
    DRI_SUBDRV_UNINSTALL,
    DRI_V86_MAX_ADDR,
    DRI_WM_MAX_WINDOWS,
    DrKind,
    DrLen,
    FlexOSNetV86Engine,
    FlexSpooler,
    FlexWindowManager,
    MultiportSerialDriver,
    SubdrvInstat,
    V86Op,
    verify_flexos_net_v86_c99_lockstep,
)


def test_pillar11_12_c99_vs_python_1000_ops_lockstep() -> None:
    res = verify_flexos_net_v86_c99_lockstep(ops=1000, seed=20261227)
    assert res["ok"] is True
    assert res["divergences"] == 0
    assert res["ops_tested"] == 1000
    assert res["sm_remote_denials"] > 0
    assert res["v86_exgate_traps"] > 0
    assert res["v86_range_faults"] > 0
    assert res["noip_peak"] <= DRI_NET_NOIP_MAX
    assert res["noip_peak_bytes"] <= DRI_NET_NOIP_MAX * DRI_NET_OIP_BYTES
    assert res["constitutional"]["advisory_only"] is True

    # Verify mirror delegation also achieves 0 divergences
    mirror = DriC99LockstepMirror()
    m_res = mirror.verify_flexos_net_v86_lockstep(ops=250, seed=20261227)
    assert m_res["ok"] is True and m_res["divergences"] == 0


def test_flexnet_loclname_sockets_noip_cap_and_moredata() -> None:
    eng = FlexOSNetV86Engine()
    # Write-once LOCLNAME
    assert eng.net_set_loclname("fcc_node0") == DRI_OK
    assert eng.loclname == "FCC_NODE0"
    assert eng.net_set_loclname("other_node") == DRI_ERR_NET_LNAMESET
    assert eng.lnameset_rejections == 1

    # Well-known sockets present
    assert eng.net_lookup_socket("DRIRQSTR") == 0
    assert eng.net_lookup_socket("DRISRVR") == 1
    assert eng.net_lookup_socket("DRINAMES") == 2

    # Connect without listener fails
    rc, _ = eng.net_connect(1, 4, "DRISRVR")
    assert rc == DRI_ERR_NET_CONFAIL

    # Await + Connect + DG_SEND + chunked DG_RECEIVE (E_MOREDATA) + E_REQTMO
    rc, srv_c = eng.net_await_connect(1, "DRISRVR")
    assert rc == DRI_OK
    rc, cli_c = eng.net_connect(2, 4, "DRISRVR")
    assert rc == DRI_OK
    rc_tmo, _ = eng.net_dg_receive(srv_c, 8, timeout_if_empty=True)
    assert rc_tmo == DRI_ERR_NET_REQTMO

    assert eng.net_dg_send(cli_c, b"ABCDEFGHIJKLMNOP") == DRI_OK
    rc1, b1 = eng.net_dg_receive(srv_c, 6)
    rc2, b2 = eng.net_dg_receive(srv_c, 6)
    rc3, b3 = eng.net_dg_receive(srv_c, 6)
    assert rc1 == DRI_ERR_NET_MOREDATA and b1 == b"ABCDEF"
    assert rc2 == DRI_ERR_NET_MOREDATA and b2 == b"GHIJKL"
    assert rc3 == DRI_OK and b3 == b"MNOP"

    assert eng.net_cancel(cli_c) == DRI_OK
    assert eng.net_disconnect(srv_c) == DRI_OK
    assert eng.noip_active == 0

    # Bounded NOIP pool cap (32 * 128 B = 4096 B)
    for _ in range(DRI_NET_NOIP_MAX):
        assert eng.net_oip_reserve() == DRI_OK
    assert eng.net_oip_memory_bytes() == DRI_NET_NOIP_MAX * DRI_NET_OIP_BYTES
    assert eng.net_oip_reserve() == DRI_ERR_NET_NO_OIP
    assert eng.noip_rejections == 1
    for _ in range(DRI_NET_NOIP_MAX):
        assert eng.net_oip_release() == DRI_OK
    assert eng.noip_active == 0


def test_sm_hard_mid_zero_locality_firewall_and_semaphore() -> None:
    eng = FlexOSNetV86Engine()
    # Any mid != 0 must fail with DRI_ERR_SM_REMOTE_DENIED
    rc, _ = eng.sm_create(mid=1, pid=1, name="SHARED0", size=64)
    assert rc == DRI_ERR_SM_REMOTE_DENIED
    rc, sm_id = eng.sm_create(mid=0, pid=1, name="SHARED0", size=64, security=0x088F)
    assert rc == DRI_OK
    assert eng.sm_open(mid=4, pid=2, name="SHARED0")[0] == DRI_ERR_SM_REMOTE_DENIED
    assert eng.sm_get(mid=2, sm_id=sm_id)[0] == DRI_ERR_SM_REMOTE_DENIED
    assert eng.sm_write(mid=3, pid=1, sm_id=sm_id, offset=0, data=b"X") == DRI_ERR_SM_REMOTE_DENIED
    assert eng.sm_read(mid=3, pid=1, sm_id=sm_id, offset=0, length=1)[0] == DRI_ERR_SM_REMOTE_DENIED
    assert eng.sm_lock(mid=5, pid=1, sm_id=sm_id) == DRI_ERR_SM_REMOTE_DENIED
    assert eng.sm_unlock(mid=5, pid=1, sm_id=sm_id) == DRI_ERR_SM_REMOTE_DENIED
    assert eng.sm_close(mid=5, pid=1, sm_id=sm_id) == DRI_ERR_SM_REMOTE_DENIED
    assert eng.sm_delete(mid=5, sm_id=sm_id) == DRI_ERR_SM_REMOTE_DENIED
    assert eng.sm_remote_denials == 9

    # Local open, semaphore exclusivity, read/write, deferred delete
    rc, sm_id2 = eng.sm_open(mid=0, pid=2, name="SHARED0")
    assert rc == DRI_OK and sm_id2 == sm_id
    assert eng.sm_lock(0, 1, sm_id) == DRI_OK
    assert eng.sm_write(0, 2, sm_id, 0, b"BLOCKED") == DRI_ERR_LOCK_CONFLICT
    assert eng.sm_write(0, 1, sm_id, 4, b"LOCAL_OK") == DRI_OK
    assert eng.sm_unlock(0, 2, sm_id) == DRI_ERR_UNOWNED_MX
    assert eng.sm_unlock(0, 1, sm_id) == DRI_OK
    rrc, rdata = eng.sm_read(0, 2, sm_id, 4, 8)
    assert rrc == DRI_OK and rdata == b"LOCAL_OK"
    assert eng.sm_delete(0, sm_id) == DRI_OK
    assert eng.sm_active_count == 1
    assert eng.sm_close(0, 1, sm_id) == DRI_OK
    assert eng.sm_close(0, 2, sm_id) == DRI_OK
    assert eng.sm_active_count == 0


def test_removable_subdriver_instat_lifecycle() -> None:
    eng = FlexOSNetV86Engine()
    rc, root = eng.subdrv_install("SERIAL", -1, DRI_SUBDRV_FLAG_NEEDSD | DRI_SUBDRV_REMOVABLE, 0)
    assert rc == DRI_OK and eng.subdrvs[root].instat == int(SubdrvInstat.NEEDSD)
    rc, rem = eng.subdrv_install("ARNET", root, DRI_SUBDRV_REMOVABLE, 1)
    assert rc == DRI_OK and eng.subdrvs[root].instat == int(SubdrvInstat.RMOWNED)
    assert eng.subdrvs[rem].instat == int(SubdrvInstat.DVROWNED)
    rc, perm = eng.subdrv_install("CONS", root, 0, 0)
    assert rc == DRI_OK

    # Permanent subdriver (bit 5 clear) cannot be uninstalled
    assert eng.subdrv_uninstall(perm, DRI_SUBDRV_UNINSTALL) == DRI_ERR_SUBDRV_PERMANENT
    # Missing bit-10 SUBDRIVE flag fails
    assert eng.subdrv_uninstall(rem, 0) == DRI_ERR_INVALID
    # OPT transition and clean removable uninstall
    assert eng.subdrv_set_state(rem, int(SubdrvInstat.OPT)) == DRI_OK
    assert eng.subdrv_uninstall(rem, DRI_SUBDRV_UNINSTALL) == DRI_OK
    assert eng.subdrvs[rem].instat == int(SubdrvInstat.NOTINSTALLED)
    # Parent with active child still blocked
    assert eng.subdrv_uninstall(root, DRI_SUBDRV_UNINSTALL) == DRI_ERR_LOCK_CONFLICT


def test_v86_cpl3_iopl_mrange_and_dr0_to_dr7() -> None:
    eng = FlexOSNetV86Engine()
    # Counterexample E4: IOPL=3 or CPL!=3 blocked
    assert eng.v86_enter(3, 3) == DRI_ERR_V86_PRIV_TRAP
    assert eng.v86_enter(0, 0) == DRI_ERR_V86_PRIV_TRAP
    assert eng.v86_enter(3, 0) == DRI_OK

    # Sensitive opcodes trap to EXGATE
    assert eng.v86_exec_op(int(V86Op.NOP))[0] == DRI_OK
    for op in (V86Op.CLI, V86Op.STI, V86Op.IN, V86Op.OUT, V86Op.INT, V86Op.PUSHF, V86Op.POPF):
        rc, _ = eng.v86_exec_op(int(op), 0x3F8)
        assert rc == DRI_ERR_V86_PRIV_TRAP
    # POPF cannot raise IOPL
    assert eng.v86.iopl == 0

    # MRANGE_V86 exact [0, 0x10FFEF] boundary
    assert eng.v86_mrange(0, 0x1000) == DRI_OK
    assert eng.v86_mrange(DRI_V86_MAX_ADDR, 1) == DRI_OK
    assert eng.v86_mrange(DRI_V86_MAX_ADDR, 2) == DRI_ERR_V86_RANGE_FAULT
    assert eng.v86_mrange(DRI_V86_MAX_ADDR + 1, 1) == DRI_ERR_V86_RANGE_FAULT

    # DR0-DR3/DR6/DR7 watchpoints
    assert eng.v86_dr_set(0, 0x0200, int(DrKind.DB_EXE), int(DrLen.DB_WORD), True) == DRI_ERR_INVALID
    assert eng.v86_dr_set(0, 0x0200, int(DrKind.DB_EXE), int(DrLen.DB_BYTE), True) == DRI_OK
    assert eng.v86_dr_set(1, 0x2278, int(DrKind.DB_WRT), int(DrLen.DB_WORD), True) == DRI_OK
    assert eng.v86_dr_set(2, 0xA5A2, int(DrKind.DB_RW), int(DrLen.DB_LONG), True) == DRI_OK

    assert eng.v86_dr_check(0x0200, 1, DRI_DR_ACCESS_EXEC) == (DRI_OK, 0x1)
    assert eng.v86_dr_check(0x2279, 1, DRI_DR_ACCESS_WRITE) == (DRI_OK, 0x2)
    assert eng.v86_dr_check(0x2279, 1, DRI_DR_ACCESS_READ) == (DRI_OK, 0x0)
    assert eng.v86_dr_check(0xA5A5, 1, DRI_DR_ACCESS_READ) == (DRI_OK, 0x4)
    assert (eng.v86.dr6 & 0xF) == 0x4


def test_flex_window_manager_6_windows_and_preemptive_message_window() -> None:
    wm = FlexWindowManager()
    ids = []
    for i in range(DRI_WM_MAX_WINDOWS):
        r = wm.create_window(f"TERM{i}", owner_pid=i + 1)
        assert r["ok"] is True
        ids.append(r["win_id"])
    # 7th window rejected with DRI_ERR_WM_FULL
    full = wm.create_window("OVERFLOW", owner_pid=9)
    assert full["ok"] is False and full["code"] == DRI_ERR_WM_FULL

    # Cyclic NEXT / PREV wrapping
    assert wm.active_win_id == 5
    assert wm.next_window() == 0
    assert wm.prev_window() == 5

    # Write 3-plane VFRAME provenance to active window
    wres = wm.write_window(5, 1, 2, "FLEXOS_OK", attr=0x1F, ext_meta={"a_tau": 1, "phi_4": 0.98})
    assert wres["ok"] is True

    # Background window 1 raises preemptive cross-window MessageWindow
    mres = wm.post_message(1, "NOIP_LIMIT", "Pool at 31/32 slots", severity="WARN", ext_meta={"taint": 0})
    assert mres["ok"] is True and mres["preempted_focus"] is True and mres["preempted_win_id"] == 5

    comp1 = wm.compose_to_vframe()
    assert any(l.startswith("message_window:") for l in comp1["layers"])
    assert "status_window" in comp1["layers"]

    # Defer MessageWindow to StatusWindow -> focus returns to window 5, StatusWindow shows DEFERRED:1
    dres = wm.defer_message()
    assert dres["ok"] is True and dres["deferred_count"] == 1 and dres["restored_win_id"] == 5
    assert "DEFERRED:1" in wm.status_window.last_bar_text

    # Recall deferred alert and acknowledge cleanly
    rec = wm.recall_deferred_message()
    assert rec["ok"] is True and rec["deferred_count"] == 0
    ack = wm.acknowledge_message()
    assert ack["ok"] is True and ack["active_win_id"] == 5


def test_flex_spooler_and_arnet_8port_via_driver_manager() -> None:
    dm = DriverManager()
    sp = FlexSpooler(max_jobs=3, max_job_bytes=128)
    assert sp.register(dm)["ok"] is True

    # Submit 3 jobs via DriverManager write verb, 4th rejects with DRI_ERR_FULL
    for i in range(3):
        r = dm.dispatch("spl:", "write", DriverRequestBlock(unitno=0, pid=i + 1, payload=f"JOB_{i}".encode()))
        assert r["ok"] is True
    r_full = dm.dispatch("spl:", "write", DriverRequestBlock(unitno=0, pid=4, payload=b"OVERFLOW"))
    assert r_full["ok"] is False and r_full["code"] == DRI_ERR_FULL

    # A_NODESCT peek leaves queue depth untouched
    pk = dm.dispatch("spl:", "read", DriverRequestBlock(unitno=0, pid=1, flags=A_NODESCT))
    assert pk["non_destructive"] is True and len(pk["queue"]) == 3

    # Hold job 1 -> despooler skips held job and prints job 2
    assert sp.hold_job(1) is True
    d1 = dm.dispatch("spl:", "read", DriverRequestBlock(unitno=0, pid=1))
    assert d1["status"] == "DESPOOLED" and d1["job_id"] == 2
    assert sp.release_job(1) is True
    fl = dm.dispatch("spl:", "flush", DriverRequestBlock(unitno=0, pid=1))
    assert fl["drained"] == 2 and len(sp.completed) == 3

    # ARNET 8-port multiport serial driver via DriverManager
    arnet = MultiportSerialDriver()
    inst = arnet.register(dm)
    assert inst["ok"] is True and inst["init"]["ports"] == 8
    assert dm.dispatch("arnet:", "set", DriverRequestBlock(unitno=7, pid=1, payload={"baud": 19200, "parity": "E"}))["ok"] is True
    assert dm.dispatch("arnet:", "write", DriverRequestBlock(unitno=7, pid=1, flags=A_DEVLOCK, payload=b"ATZ\r"))["written"] == 4
    # Second PID blocked by A_DEVLOCK
    assert dm.dispatch("arnet:", "write", DriverRequestBlock(unitno=7, pid=2, payload=b"X"))["ok"] is False
    # Loopback TX -> RX via special verb, A_NODESCT peek, then destructive read
    assert dm.dispatch("arnet:", "special", DriverRequestBlock(unitno=7, pid=1))["loopback_moved"] == 4
    r_pk = dm.dispatch("arnet:", "read", DriverRequestBlock(unitno=7, pid=1, flags=A_NODESCT, bufsiz=4))
    assert r_pk["non_destructive"] is True and r_pk["data"] == b"ATZ\r" and r_pk["remaining"] == 4
    r_rd = dm.dispatch("arnet:", "read", DriverRequestBlock(unitno=7, pid=1, bufsiz=4))
    assert r_rd["data"] == b"ATZ\r" and r_rd["remaining"] == 0


def test_archive_catalog_schema_and_ephemeral_debug_disk_helper() -> None:
    repo_root = pathlib.Path(__file__).resolve().parents[1]
    cat_path = repo_root / "evidence" / "flexos_archive_catalog_v1.json"
    if cat_path.is_file():
        cat = json.loads(cat_path.read_text(encoding="utf-8"))
        assert cat["read_only_verified"] is True
        assert cat["source_invariance_ok"] is True
        assert cat["summary"]["master_zip_count"] == 5
        assert cat["summary"]["imd_count"] == 23
        assert cat["summary"]["imd_boot_sig_55aa_count"] == 20
        assert cat["summary"]["imd_boot_sig_0000_count"] == 3
        assert cat["summary"]["pdf_count"] == 44
        assert cat["summary"]["pdf_total_pages"] == 4186
        assert len(cat["receipt_sha384"]) == 96
        assert cat["constitutional"]["advisory_only"] is True

    # Test ephemeral DRI 5.0 0x0000 -> 0x55AA helper + FLEX386.SYM parser when archive mounted
    spec = FLEXOS_DEBUG_IMAGES["386sbk5"]
    zpath = pathlib.Path(spec.split("::", 1)[0])
    if not zpath.is_file():
        pytest.skip("Optional archival FlexOS 386 zip not mounted on this host")

    with tempfile.TemporaryDirectory(prefix="test_flexos_dri50_") as td:
        dst = pathlib.Path(td) / "386sbk5_ephemeral.img"
        meta = prepare_ephemeral_dri50_debug_floppy(spec, dst)
        assert meta["orig_boot_sig_hex"] == "0000"
        assert meta["patched_boot_sig_hex"] == "55aa"
        assert meta["boot_sig_patched"] is True
        assert meta["oem_id"].startswith("DRI 5.0")
        raw = dst.read_bytes()
        assert raw[510:512] == b"\x55\xaa"

    # Must refuse writing inside a git repository
    with pytest.raises(ValueError, match="git repository"):
        prepare_ephemeral_dri50_debug_floppy(spec, repo_root / "forbidden_ephemeral.img")

    sym_zip, sym_member = FLEXOS_SYM_MEMBERS["386sbk5"]
    sym = load_flex386_sym_table(sym_zip, sym_member)
    assert sym["loaded"] is True
    assert sym["symbol_count"] == 2554
    assert sym["by_name"]["SYSPD"]["addr_hex"] == "0x0200"
    rec = reconcile_com0_output_with_sym("AX=0200 BX=2278", sym)
    assert rec["com0_matched_addr_count"] >= 2
    assert rec["key_kernel_symbols"]["SYSPD"] == "0x0200"
