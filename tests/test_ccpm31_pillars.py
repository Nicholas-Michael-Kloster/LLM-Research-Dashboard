"""Comprehensive tests for Concurrent CP/M 3.1 + Windows Pillars (C1-C3) and Core-0 KVM Proofs."""
from __future__ import annotations

import pathlib
import tempfile
import zipfile

import pytest

from caustic.ccpm_kernel import (
    BDOSErrorMode,
    BDOSPasswordMode,
    OpenMode,
    RTMKernel,
)
from caustic.ccpm_kvm_harness import (
    CCPM31_DEFAULT_IMAGES,
    build_ccpm31_window_serial_enclave_floppy,
    probe_realmode_kvm_host,
    run_ccpm31_kvm_boot_proof,
    unpack_imd_bytes_to_raw,
)
from caustic.ccpm31_windows import (
    CCPM31XiosEngine,
    CmdGroupDescriptor,
    CmdHeader,
    DRI_CMD_FLAG_8087_OPT,
    DRI_CMD_FLAG_8087_REQ,
    DRI_CMD_GTYPE_CODE,
    DRI_CMD_GTYPE_DATA,
    DRI_CMD_GTYPE_SHARED_CODE,
    DRI_ERR_BCB_DIRTY_DIR,
    DRI_ERR_GFX_SWITCH_LOCKED,
    DRI_ERR_MEDIA_CHANGED,
    DRI_ERR_NDP_ABSENT,
    DRI_ERR_NDP_ORDER_FAULT,
    DRI_ERR_NDP_SEVERE_ABORT,
    DRI_ERR_SER_MX_UNOWNED,
    DRI_ERR_SER_PROTO_INVALID,
    DRI_ERR_SHARE_8080_FORBIDDEN,
    DRI_ERR_UNOWNED_MX,
    DRI_ERR_WIN_SEM_BUSY,
    DRI_ERR_XIOS_ESC_DENIED,
    DRI_OK,
    chset_apply,
    verify_ccpm31_c99_lockstep,
)


def test_ccpm31_c99_vs_python_1000_ops_lockstep() -> None:
    res = verify_ccpm31_c99_lockstep(ops=1000, seed=20261227)
    assert res["ok"] is True
    assert res["divergences"] == 0
    assert res["ops_tested"] == 1000
    assert res["esc_allowed"] > 0
    assert res["esc_denied"] > 0
    assert res["ndp_severe_aborts"] > 0
    assert res["ndp_order_faults"] > 0
    assert res["shared_hits"] > 0
    assert res["datbcb_seq_reuses"] > 0
    assert res["media_changes_detected"] > 0
    assert len(res["receipt_sha384"]) == 96
    assert res["constitutional"]["advisory_only"] is True
    assert res["constitutional"]["clinical_action_authorized"] is False


def test_pillar_c1_method3_window_semaphore_gsx_and_esc_firewall() -> None:
    eng = CCPM31XiosEngine()
    assert eng.top_vc() == 0

    # Method-3 vs_mxsemaphore blocks concurrent resize/window ops while held
    assert eng.wm_lock_sem(0, pid=4) == DRI_OK
    assert eng.wm_lock_sem(0, pid=5) == DRI_ERR_WIN_SEM_BUSY
    assert eng.io_new_window(0, 2, 4, 15, 60) == DRI_ERR_WIN_SEM_BUSY
    assert eng.wm_unlock_sem(0, pid=5) == DRI_ERR_UNOWNED_MX
    assert eng.wm_unlock_sem(0, pid=4) == DRI_OK

    # Resize, full toggle, and restore old corners
    assert eng.io_new_window(0, 2, 4, 15, 60) == DRI_OK
    assert eng.vcs[0].is_full == 0
    assert eng.io_full(0) == DRI_OK and eng.vcs[0].is_full == 1
    assert eng.io_full(0) == DRI_OK and eng.vcs[0].top == 2 and eng.vcs[0].right == 60

    # GSX IO_SCREEN: background request blocks until promoted to foreground
    assert eng.io_screen(1, 1) == 1
    assert eng.vcs[1].gfx_wait_fg == 1
    assert eng.io_switch(1) == DRI_OK
    assert eng.top_vc() == 1 and eng.vcs[1].gfx_mode == 1 and eng.vcs[1].gfx_wait_fg == 0

    # While foreground VC1 is in graphics mode, screen switch is locked & statline suppressed
    assert eng.io_switch(0) == DRI_ERR_GFX_SWITCH_LOCKED
    assert eng.io_nstatline(b"STATUS LINE TEST") == DRI_OK
    assert eng.statline_suppressed_gfx == 1 and eng.statline_updates == 0

    assert eng.io_screen(1, 0) == DRI_OK
    assert eng.io_switch(0) == DRI_OK

    # 10-byte ESC ! firewall: allows exact 9 documented codes, rejects disk/BIOS backdoors
    good_disp = bytes([0x1B, ord("!"), 24, 0, 0, 0, 1, 0, 0, 0])
    bad_write = bytes([0x1B, ord("!"), 11, 0, 0, 0, 0, 0, 0, 0])
    bad_int13 = bytes([0x1B, ord("!"), 36, 0, 0, 0, 0, 0, 0, 0])
    assert eng.exec_escape(good_disp) == DRI_OK
    assert eng.vcs[0].display_mode == 1
    assert eng.exec_escape(bad_write) == DRI_ERR_XIOS_ESC_DENIED
    assert eng.exec_escape(bad_int13) == DRI_ERR_XIOS_ESC_DENIED
    assert eng.esc_allowed_count == 1 and eng.esc_denied_count == 2


def test_pillar_c1_queue_driven_serial_17byte_and_handshakes() -> None:
    eng = CCPM31XiosEngine()
    assert eng.serial[0].io_base == 0x03F8
    assert eng.serial[1].io_base == 0x02F8
    # Defaults from 4007-1010 p. 2-4: RX=<none> (0x00), TX=DTR/DSR+XON/XOFF (0x05)
    assert eng.serial[0].rx_proto == 0x00
    assert eng.serial[0].tx_proto == 0x05

    ctrl_rx = bytes([0xFE, 0x07]) + b"\x00" * 15
    assert eng.ser_write_out_msg(0, pid=1, raw17=ctrl_rx) == DRI_ERR_SER_MX_UNOWNED
    assert eng.ser_acquire_mx(0, pid=1) == DRI_OK
    assert eng.ser_acquire_mx(0, pid=2) == DRI_ERR_SER_MX_UNOWNED
    assert eng.ser_write_out_msg(0, pid=1, raw17=ctrl_rx) == DRI_OK
    assert eng.serial[0].rx_proto == 0x07

    # All 8 protocol combos valid; >= 0x08 rejected
    for proto in range(8):
        assert eng.ser_write_out_msg(0, pid=1, raw17=bytes([0xFF, proto]) + b"\x00" * 15) == DRI_OK
    assert eng.ser_write_out_msg(0, pid=1, raw17=bytes([0xFF, 0x08]) + b"\x00" * 15) == DRI_ERR_SER_PROTO_INVALID
    assert eng.ser_write_out_msg(0, pid=1, raw17=bytes([0xFF, 0x07]) + b"\x00" * 15) == DRI_OK

    # High watermark (48B) drops DTR/RTS and emits XOFF; emptying ring restores & emits XON
    for i in range(48):
        assert eng.ser_isr_rx_byte(0, 65 + (i % 26)) == DRI_OK
    assert eng.serial[0].dtr_out == 0 and eng.serial[0].rts_out == 0 and eng.serial[0].xoff_sent == 1
    assert eng.ser_input_rsp_step(0) == 16
    assert eng.ser_input_rsp_step(0) == 16
    assert eng.ser_input_rsp_step(0) == 16
    assert eng.serial[0].dtr_out == 1 and eng.serial[0].rts_out == 1 and eng.serial[0].xoff_sent == 0
    assert eng.serial[0].xoff_emitted == 1 and eng.serial[0].xon_emitted == 1
    rc, msg = eng.ser_read_in_msg(0, pid=1)
    assert rc == DRI_OK and msg is not None and msg[0] == 16

    # TX stalls cleanly on peer XOFF or DSR=0 or CTS=0 without dropping data
    data17 = bytes([5]) + b"HELLO" + b"\x00" * 11
    assert eng.ser_write_out_msg(0, pid=1, raw17=data17) == DRI_OK
    eng.ser_set_modem_lines(0, dsr_in=1, cts_in=0, peer_xoff=0)
    assert eng.ser_output_rsp_step(0) == 0 and eng.serial[0].tx_stalls == 1
    eng.ser_set_modem_lines(0, dsr_in=1, cts_in=1, peer_xoff=0)
    assert eng.ser_output_rsp_step(0) == 5 and eng.serial[0].tx_bytes_sent == 5


def test_pillar_c2_8087_1984_bug_vs_fixed_and_cmd_chset_shared_lru() -> None:
    eng = CCPM31XiosEngine(ticks_per_sec=60, npcns=4, mbcbp=4)
    assert eng.ndp_assign_owner(12) == DRI_OK

    # Step-7 guard: enabling interrupts before FLDENV rejected
    rc_ord, ab_ord = eng.ndp_handle_exception(0x0001, sti_before_fldenv=True)
    assert rc_ord == DRI_ERR_NDP_ORDER_FAULT and ab_ord == -1

    # Authentic 1984 Listing 3-3/E-1 bug: combined IE(0x01)|PE(0x20)=0x21 or ZE(0x04)|DE(0x02)=0x06
    rc_bug1, ab_bug1 = eng.ndp_handle_exception(0x0021, legacy_dri_bug_mode=True)
    rc_bug2, ab_bug2 = eng.ndp_handle_exception(0x0006, legacy_dri_bug_mode=True)
    assert rc_bug1 == DRI_OK and ab_bug1 == -1
    assert rc_bug2 == DRI_OK and ab_bug2 == -1
    assert eng.ndp_legacy_bug_swallows == 2

    # Fixed default predicate checks severe IE|ZE FIRST -> aborts OWNER_8087 PID 12
    rc_fix, ab_fix = eng.ndp_handle_exception(0x0021, legacy_dri_bug_mode=False)
    assert rc_fix == DRI_ERR_NDP_SEVERE_ABORT and ab_fix == 12 and eng.ndp_owner_pid == -1

    # CMD 128-byte header + CHSET validation
    hdr_8080 = CmdHeader(groups=[CmdGroupDescriptor(g_type=DRI_CMD_GTYPE_CODE, g_length=0x80)])
    assert hdr_8080.memory_model == "8080"
    assert chset_apply(hdr_8080, share=True)["code"] == DRI_ERR_SHARE_8080_FORBIDDEN

    hdr_small = CmdHeader(
        groups=[
            CmdGroupDescriptor(g_type=DRI_CMD_GTYPE_CODE, g_length=0x80, g_min=0x80, g_max=0x100),
            CmdGroupDescriptor(g_type=DRI_CMD_GTYPE_DATA, g_length=0x40, g_min=0x40, g_max=0x80),
        ]
    )
    res_ch = chset_apply(hdr_small, share=True, ndp_mode="REQUIRED")
    assert res_ch["ok"] is True and res_ch["shared_code"] is True and res_ch["requires_8087"] is True
    raw128 = hdr_small.pack()
    assert len(raw128) == 128
    roundtrip = CmdHeader.unpack(raw128)
    assert roundtrip.is_shared_code and roundtrip.requires_8087 and roundtrip.memory_model == "SMALL"

    # Shared-Code LRU cache hit, release, and drive-reset purge
    rc_s1, s1 = eng.shared_code_load(0x42, 0, 256, DRI_CMD_GTYPE_SHARED_CODE, 1, DRI_CMD_FLAG_8087_OPT)
    rc_s2, s2 = eng.shared_code_load(0x42, 0, 256, DRI_CMD_GTYPE_SHARED_CODE, 1, DRI_CMD_FLAG_8087_OPT)
    assert rc_s1 == DRI_OK and rc_s2 == DRI_OK and s1 == s2 and eng.shared_hits == 1
    assert eng.shared_code_release(s1) == DRI_OK
    assert eng.shared_code_release(s1) == DRI_OK
    assert eng.shared_code_purge_drive(0) == 1

    # Missing 8087 rejects bit-5 required binary
    eng.ndp_set_present(0)
    rc_no87, _ = eng.shared_code_load(0x99, 0, 64, DRI_CMD_GTYPE_CODE, 1, DRI_CMD_FLAG_8087_REQ)
    assert rc_no87 == DRI_ERR_NDP_ABSENT

    # DEV_POLL / IO_POLL & 60 Hz CLOCK.RSP 4-console rotation
    assert eng.poll_register(7, 2) == DRI_OK
    assert eng.poll_step(1 << 2) == [7]
    rotated: list[int] = []
    for _ in range(240):
        f1, f2, pc = eng.tick_step(1)
        assert f1 == 1
        if f2:
            rotated.append(pc)
    assert rotated == [0, 1, 2, 3]


def test_pillar_c3_bcb_door_xfcb_sfcb_errmode_and_multisec() -> None:
    # 1. DIRBCB / DATBCB + XIOS.DOOR / DPH.MF / CSV in CCPM31XiosEngine
    eng = CCPM31XiosEngine(mbcbp=2)
    eng.drive_set_csv(0, 0x12345678)
    assert eng.bcb_access(1, 0, 0, 1, 1, 0, 0xAA)[0] == DRI_ERR_BCB_DIRTY_DIR
    assert eng.bcb_access(1, 0, 0, 1, 0, 0, 0xAA)[0] == DRI_OK
    rc1, slot1 = eng.bcb_access(0, 0, 10, 1, 1, 1, 0xBB)
    rc2, slot2 = eng.bcb_access(0, 0, 11, 1, 1, 1, 0xBC)
    assert rc1 == DRI_OK and rc2 == DRI_OK and slot1 == slot2 and eng.datbcb_seq_reuses == 1
    assert eng.door_open_irq(0) == DRI_OK
    assert eng.bcb_access(0, 0, 20, 1, 0, 0, 0xCC)[0] == DRI_ERR_MEDIA_CHANGED
    assert eng.door_verify_media(0, 0x99999999) == DRI_ERR_MEDIA_CHANGED
    assert eng.drive_ro[0] == 1

    # 2. BDOS 3.1 Directory Label, XFCB 3-tier passwords, inherited F_PASSWD, SFCB, F_ERRMODE, F_MULTISEC
    k = RTMKernel()
    parent = k.spawn_process("TMP0", console=0)
    k.bdos.set_dir_label("A", passwords_enabled=True, create_stamp=True, access_stamp=True, update_stamp=True)
    k.bdos.initdir_sfcb("A")
    k.bdos.set_default_password(parent.pid, "SECRET84")
    child = k.spawn_process("APP1", console=0, parent_pid=parent.pid)
    other = k.spawn_process("INTRUDER", console=1)
    k.bdos.set_error_mode(other.pid, BDOSErrorMode.RETURN_DISPLAY)

    # Create file and protect with READ-mode XFCB password
    op0 = k.bdos.open_file(drive="A", path="VAULT.DAT", pid=parent.pid, console=0, program="TMP0", mode=OpenMode.UNLOCKED)
    assert op0["ok"] is True and op0["fcb_checksum"]
    st_create = k.bdos.get_sfcb_stamps("VAULT.DAT")
    assert st_create is not None and st_create["stamp_kind"] == "CREATE"
    pw_res = k.bdos.set_file_password("A", "VAULT.DAT", BDOSPasswordMode.READ, "SECRET84", pid=parent.pid)
    assert pw_res["ok"] is True and pw_res["xfcb_byte0"] == 0x10

    # Unauthorized process blocked with F_ERRMODE RETURN_DISPLAY (AL=0xFF, AH=0x07, terminate=False)
    denied = k.bdos.open_file(drive="A", path="VAULT.DAT", pid=other.pid, console=1, program="INTRUDER", mode=OpenMode.READ_ONLY)
    assert denied["ok"] is False and denied["al"] == 0xFF and denied["ah"] == 0x07
    assert denied["terminate_process"] is False
    assert "Password Error" in denied["console_message"]

    # Child process inherits parent default password and opens cleanly; ACCESS stamp overwrites CREATE
    op_child = k.bdos.open_file(drive="A", path="VAULT.DAT", pid=child.pid, console=0, program="APP1", mode=OpenMode.UNLOCKED)
    assert op_child["ok"] is True
    st_acc = k.bdos.get_sfcb_stamps("VAULT.DAT")
    assert st_acc is not None and st_acc["stamp_kind"] == "ACCESS"

    # Partial close (F5'=1) preserves handle and FCB checksum; F_MULTISEC reports partial count in AH
    pclose = k.bdos.close_file(op_child["handle_id"], partial=True)
    assert pclose["ok"] is True and pclose["still_open"] is True
    assert k.bdos.verify_fcb_checksum(op_child["handle_id"])["ok"] is True
    k.bdos.set_multisec_count(child.pid, 4)
    ms_err = k.bdos.multisec_write(op_child["handle_id"], 0, ["r0", "r1", "r2", "r3"], pid=child.pid, fail_at_index=2)
    assert ms_err["ok"] is False and ms_err["al"] == 0x03 and ms_err["ah"] == 2

    # User-0 SYS (T2') auto-Read-Only fallback for nonzero user
    k.bdos.mark_user0_sys_file("SYSUTIL.CMD")
    op_sys = k.bdos.open_file(drive="A", path="SYSUTIL.CMD", pid=other.pid, console=1, program="USR3", mode=OpenMode.LOCKED, user_num=3)
    assert op_sys["ok"] is True and op_sys["mode"] == OpenMode.READ_ONLY.value and op_sys["sys_ro_fallback"] is True

    # DOOR media-change purges open handles and invalidates FCB checksums
    mc = k.bdos.handle_door_media_change("A")
    assert mc["drive_ro"] is True and mc["purged_open_handles"] >= 2
    assert k.bdos.verify_fcb_checksum(op_child["handle_id"])["ok"] is False


def test_pillar_c3_cleanroom_method3_enclave_and_cdos32_imd() -> None:
    img1, meta1 = build_ccpm31_window_serial_enclave_floppy()
    img2, meta2 = build_ccpm31_window_serial_enclave_floppy()
    assert img1 == img2 and len(img1) == 163840 and img1[510:512] == b"\x55\xAA"
    assert meta1["floppy_sha384"] == meta2["floppy_sha384"]
    assert meta1["code_bytes"] < 510

    host = probe_realmode_kvm_host()
    if host["qemu_system_i386"] or host["qemu_system_x86_64"]:
        rep = run_ccpm31_kvm_boot_proof(variant="enclave-m3", boot_wait_s=1.2)
        assert rep["ok"] is True
        assert rep["cpu_mode"]["real_mode_16bit_active"] is True
        assert rep["host_boot_proof"]["unchanged"] is True
        assert rep["method3_win0_matched"] is True
        assert rep["method3_win1_matched"] is True
        assert rep["io_nstatline_row24_matched"] is True
        assert rep["ser0_frame17_matched"] is True
        assert len(rep["receipt_sha384"]) == 96

    # Optional archival Concurrent PC DOS 3.2 (1984) .IMD geometry check
    zip_spec = CCPM31_DEFAULT_IMAGES["cdos32"]
    zpath_str, member = zip_spec.split("::", 1)
    zpath = pathlib.Path(zpath_str)
    if zpath.is_file():
        with zipfile.ZipFile(zpath, "r") as zf:
            raw, meta = unpack_imd_bytes_to_raw(zf.read(member))
        assert len(raw) == 327680
        assert meta["pc_bios_bootable"] is True
        assert meta["pc_profile"] == "320KB_5.25_DS_8SEC"
