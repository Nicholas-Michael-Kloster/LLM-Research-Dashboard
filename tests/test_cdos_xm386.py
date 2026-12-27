"""Tests for Pillar 11: Concurrent DOS XM 6.0 / Concurrent DOS 386 2.0-3.0."""
from __future__ import annotations

import pathlib
import zipfile

import pytest

from caustic.cdos_xm386 import (
    CDOS386_DEFAULT_IMAGES,
    ConfiddDriveAllocator,
    ConcurrentDos386Engine,
    DRI_CDOS_ERR_CHSET_PIFED,
    DRI_CDOS_ERR_EMM_QUOTA,
    DRI_CDOS_ERR_IOPB_TRAP,
    DRI_CDOS_ERR_MP_RESERVED,
    DRI_CDOS_ERR_MWD_LOCKED,
    DRI_CDOS_ERR_PCMODE_BRACKET,
    DRI_CDOS_ERR_PCMODE_DETACHED,
    DRI_CDOS_ERR_RO_WRITE_FAULT,
    DRI_CDOS_ERR_SPOOL_OWNED,
    DRI_CDOS_MWD_LOCK_FULL,
    DRI_CDOS_MWD_LOCK_VERBATIM,
    DRI_CDOS_PAGE_RESERVED,
    DRI_CHSET_BANK,
    DRI_CHSET_SUSPEND,
    DRI_ERR_INVALID,
    DRI_OK,
    DRI_PIFED_PORT_COM1,
    SpoolState,
    parse_config_cpl,
    run_cdos386_kvm_boot_proof,
    verify_cdos386_c99_lockstep,
)
from caustic.ccpm_kvm_harness import unpack_imd_bytes_to_raw


def test_c99_python_lockstep_1000_ops() -> None:
    res = verify_cdos386_c99_lockstep(ops=1000, seed=20261227)
    assert res["ok"] is True
    assert res["divergences"] == 0
    assert res["constitutional"]["advisory_only"] is True
    assert res["constitutional"]["clinical_action_authorized"] is False


def test_mwd_mpad_emm_interceptor_and_abort_reclaim() -> None:
    eng = ConcurrentDos386Engine(128)
    assert eng.mp_reserve_range(0, 16) == DRI_OK
    assert eng.mp_table[0] == DRI_CDOS_PAGE_RESERVED

    rc, mwd_open = eng.mwd_register(0xD000, 0x1000, 0, 0)
    assert rc == DRI_OK and eng.mwd_attach(mwd_open) == DRI_OK
    _, mwd_v = eng.mwd_register(0xE000, 0x1000, 0, DRI_CDOS_MWD_LOCK_VERBATIM)
    _, mwd_f = eng.mwd_register(0xC000, 0x0400, 0, DRI_CDOS_MWD_LOCK_FULL)
    assert eng.mwd_attach(mwd_v) == DRI_CDOS_ERR_MWD_LOCKED
    assert eng.mwd_attach(mwd_f) == DRI_CDOS_ERR_MWD_LOCKED

    # Zeroed START/LENGTH discriminator between MEM and INT 67h Interceptor
    assert eng.io_mpalloc(1, 0, 0x400, 4)[0] == DRI_ERR_INVALID
    rc1, mem_id = eng.io_mpalloc(1, 0x4000, 0x1000, 8, nobank=False)
    rc2, emm_id = eng.emm_intercept_alloc(1, 0x55, 10)
    rc3, pin_id = eng.io_mpalloc(1, 0x5000, 0x0800, 4, nobank=True)
    assert (rc1, rc2, rc3) == (DRI_OK, DRI_OK, DRI_OK)
    assert eng.emm_intercept_close(1, mem_id) == DRI_ERR_INVALID
    assert eng.io_mpfree(1, emm_id) == DRI_ERR_INVALID

    # IO_MPSAVE skips PSF_NOBANK pinned pages
    assert eng.io_mpsave(1) == (DRI_OK, 2)
    assert eng.io_mprestore(1) == (DRI_OK, 2)

    # LIM_MAXSIZE quota (64 pages; pid 1 has 22 -> +43 fails)
    assert eng.emm_intercept_alloc(1, 0x56, 43)[0] == DRI_CDOS_ERR_EMM_QUOTA

    # Atomic abort reclamation frees all 22 pages while leaving reserved 0..15 untouched
    assert eng.abort_reclaim_pid(1) == 22
    assert eng.pid_page_count(1) == 0
    assert eng.mp_table[0] == DRI_CDOS_PAGE_RESERVED


def test_iopb_ro_pcmode_chset_and_pifed() -> None:
    eng = ConcurrentDos386Engine(64)
    assert eng.iopb_set_trap(0x3F8, True) == DRI_OK
    assert eng.iopb_set_trap(0x3D4, True) == DRI_OK
    assert eng.iopb_check_port(0x3F8) == DRI_CDOS_ERR_IOPB_TRAP
    assert eng.iopb_scan_word(0x3C0 >> 6) == [0x3D4, 0x3F8]

    assert eng.ro_add_range(0xF0000, 0x10000)[0] == DRI_OK
    assert eng.ro_check_write(0xF1000, 16) == DRI_CDOS_ERR_RO_WRITE_FAULT
    assert eng.ro_check_write(0xE0000, 0x10000) == DRI_OK

    # Sec. 7.6 PCMODE bracketing + permanent console-detach ban
    eng.proc_set_cpm_state(2, open_cpm_files=1, multisec_cnt=4, errmode=0x00, is_foreground=True)
    assert eng.pcmode_call_int21(2) == DRI_CDOS_ERR_PCMODE_BRACKET
    eng.proc_set_cpm_state(2, open_cpm_files=1, multisec_cnt=1, errmode=0xFF, is_foreground=True)
    assert eng.pcmode_call_int21(2) == DRI_OK
    assert eng.procs[2].pcmode_clobbered is True
    assert eng.pcmode_restore_cpm(2, 4, 0x00) == DRI_OK
    assert eng.proc_detach_console(2) == DRI_OK
    assert eng.pcmode_call_int21(2) == DRI_CDOS_ERR_PCMODE_DETACHED

    # PIFED COM1 requires BANK=OFF; Simple Serial requires Screen mode 0
    eng.proc_configure(3, False, DRI_CHSET_BANK, 5, DRI_PIFED_PORT_COM1, False)
    assert eng.validate_policy(3, False) == DRI_CDOS_ERR_CHSET_PIFED
    eng.proc_configure(3, False, 0, 5, DRI_PIFED_PORT_COM1, False)
    assert eng.validate_policy(3, False) == DRI_OK
    eng.proc_configure(4, False, 0, 3, 0, True)
    assert eng.validate_policy(4, False) == DRI_CDOS_ERR_CHSET_PIFED


def test_cspool_config_cpl_and_confidd_drive_assignment() -> None:
    cfg = parse_config_cpl(
        """
        TIME_OUT 15
        FORMFEED 12
        DEFAULT_PRIORITY 5
        NOFEED_JOBS WS VP END_LIST
        JOB_PRIORITY SC 1 WS 3 END_LIST
        NOT_PRINTER 3 4 END_LIST
        CLEAR_SCREEN 27 69 0
        HOME_CURSOR 27 69 0
        """
    )
    assert cfg["TIME_OUT"] == 15
    assert cfg["JOB_PRIORITY"] == {"SC": 1, "WS": 3}
    assert cfg["not_printer_mask"] == ((1 << 3) | (1 << 4))

    eng = ConcurrentDos386Engine(64)
    eng.spool_configure(cfg["not_printer_mask"], cfg["TIME_OUT"], cfg["DEFAULT_PRIORITY"])
    assert eng.spool_start() == DRI_OK
    assert eng.spool_check_direct_attach(0) == DRI_CDOS_ERR_SPOOL_OWNED
    assert eng.spool_check_direct_attach(3) == DRI_OK

    _, j1 = eng.spool_open_job(1, 0, 5, 512)
    _, j2 = eng.spool_open_job(2, 0, 9, 512)
    _, j3 = eng.spool_open_job(3, 0, 2, 512)
    assert eng.spool_close_job(j1) == DRI_OK
    assert eng.spool_set_priority(j2, 1) == DRI_OK
    assert eng.spool_tick(15) == 2
    assert eng.spool_complete_active(j1) == DRI_OK
    assert eng.jobs[eng._find_job(j2)].state == SpoolState.ACTIVE
    assert eng.jobs[eng._find_job(j3)].state == SpoolState.QUEUED

    # CONFIDD Sec. 9.2 gap-fill drive assignment (A:, C:, D: -> 4-unit gets B:, E:, F:, G:)
    alloc = ConfiddDriveAllocator(("A", "C", "D"))
    alloc.lastdrive = "P"
    e1 = alloc.install_driver("DEVICE", "QUAD4.SYS", init_nbrunits=4)
    assert e1.assigned_drives == ("B:", "E:", "F:", "G:")
    e2 = alloc.install_driver("DEVICE", "NEXT.SYS", init_nbrunits=1)
    assert e2.assigned_drives == ("H:",)
    e3 = alloc.install_driver("INSTALL", r"C:\NOVELL\IPX.COM")
    assert e3.non_banked_global is True
    assert alloc.first_network_drive() == "Q:"
    with pytest.raises(ValueError):
        alloc.install_driver("DEVICE", "BADCON.SYS", char_device_name="CON")

    snap = eng.snapshot()
    assert len(snap["receipt_sha384"]) == 96
    assert snap["constitutional"]["advisory_only"] is True


def test_cdos386_imd_geometry_when_archive_mounted() -> None:
    src = CDOS386_DEFAULT_IMAGES["cdos386_30"]
    zip_path, member = src.split("::", 1)
    if not pathlib.Path(zip_path).is_file():
        pytest.skip("Optional local Digital Research archive not mounted")
    with zipfile.ZipFile(zip_path) as zf:
        raw, meta = unpack_imd_bytes_to_raw(zf.read(member))
    assert len(raw) == 737280
    assert meta["pc_profile"] == "720KB_3.5_DD_9SEC"
    assert meta["pc_bios_bootable"] is True
