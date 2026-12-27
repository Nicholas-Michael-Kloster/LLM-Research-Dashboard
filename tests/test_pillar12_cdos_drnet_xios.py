"""Comprehensive tests for Pillar 12: Concurrent DOS 386 / XM / MGE, DR NET Mesh,
XIOS System Builder's Kit, Dual-Personality Kernel, and Archival cdos386 KVM Proof.
"""
from __future__ import annotations

import pathlib
import tempfile
import zipfile

import pytest

from caustic.ccpm_kernel import ExecPersonality, RTMKernel
from caustic.ccpm_kvm_harness import (
    CONCURRENT_DOS_DEFAULT_IMAGES,
    build_cleanroom_realmode_enclave_floppy,
    probe_realmode_kvm_host,
    run_concurrent_dos_kvm_boot_proof,
    unpack_imd_bytes_to_raw,
)
from caustic.cdos_runtime import (
    CDOS_RUNTIME_CONTRACT,
    ConditionalBatchProcessor,
    ConcurrentDosVmm,
    DRI_EEMS_BANK_BYTES,
    DRI_EEMS_FRAME_SLOTS,
    DRI_EEMS_MAX_BANKS,
    DRI_EEMS_MAX_BOARDS,
    DRI_ERR_DRNET_AUTH,
    DRI_ERR_EEMS_BANK_FAULT,
    DRI_ERR_PERSONALITY_DENIED,
    DRI_ERR_V86_PAGE_FAULT,
    DRI_ERR_V86_TASK_LIMIT,
    DRI_MGE_MAX_WORKSTATIONS,
    DRI_OK,
    DRI_PERS_DOS_V86_VAL,
    DRI_PERS_MGE_GFX_VAL,
    DRI_PERS_NATIVE_VAL,
    DRI_REG_CDOS_MMU_CTL_ACTIVE_TASK_CNT_MASK,
    DRI_REG_CDOS_MMU_CTL_ACTIVE_TASK_CNT_SHIFT,
    DRI_REG_CDOS_MMU_CTL_MGE_ACTIVE_MASK_MASK,
    DRI_REG_CDOS_MMU_CTL_MGE_ACTIVE_MASK_SHIFT,
    DRI_REG_CDOS_MMU_CTL_PAGE_FAULT_CNT_MASK,
    DRI_REG_CDOS_MMU_CTL_PAGE_FAULT_CNT_SHIFT,
    DRI_REG_CDOS_MMU_CTL_PERS_MODE_MASK,
    DRI_REG_CDOS_MMU_CTL_PERS_MODE_SHIFT,
    DRI_V86_MAX_PAGES,
    DRI_V86_MAX_TASKS,
    DRI_V86_PAGE_BYTES,
    DRI_V86_PTE_PRESENT,
    DRI_V86_PTE_USER,
    DRI_V86_PTE_WRITE,
    DualPathTranslator,
    verify_cdos_vmm_c99_lockstep,
)
from caustic.dr_net_mesh import (
    DRNET_CONTRACT,
    DRNET_FN_PING,
    DRNET_FN_PRIV_EXEC,
    DRNET_FN_SYSTAT_PEER,
    DRI_ERR_LOCK_CONFLICT,
    DrNetMesh,
    DrNetNode,
)
from caustic.flexos_drivers import DRI_ERR_FULL, Rect
from caustic.xios_sbk import (
    XIOS_SBK_CONTRACT,
    MgeWorkstationHub,
    XiosDriverVtable,
    probe_default_xios_profile,
    sbk_validate_profile,
)


def test_pillar12_c99_vs_python_1000_ops_lockstep() -> None:
    res = verify_cdos_vmm_c99_lockstep(ops=1000, seed=20261227)
    assert res["contract"] == CDOS_RUNTIME_CONTRACT
    assert res["ok"] is True
    assert res["divergences"] == 0
    assert res["ops_tested"] == 1000
    assert res["tasks_allocated"] > 0
    assert res["context_switches"] > 0
    assert res["page_faults_blocked"] > 0
    assert res["bank_faults_blocked"] > 0
    assert res["personality_denials"] > 0
    assert res["constitutional"]["advisory_only"] is True
    assert res["constitutional"]["clinical_action_authorized"] is False


def test_pillar12_vmm_255_tasks_v86_isolation_and_eems_save_restore() -> None:
    # Verify exact ABI constants
    assert DRI_V86_MAX_TASKS == 255
    assert DRI_V86_MAX_PAGES == 256
    assert DRI_V86_PAGE_BYTES == 4096
    assert DRI_EEMS_MAX_BOARDS == 4
    assert DRI_EEMS_MAX_BANKS == 512
    assert DRI_EEMS_FRAME_SLOTS == 4
    assert DRI_EEMS_BANK_BYTES == 16384
    assert DRI_MGE_MAX_WORKSTATIONS == 5

    vmm = ConcurrentDosVmm()
    # Fill all 255 task slots, verify 256th fails with DRI_ERR_V86_TASK_LIMIT
    for idx in range(DRI_V86_MAX_TASKS):
        rc, tid = vmm.task_alloc(idx % 3)
        assert rc == DRI_OK and tid == idx
    assert vmm.task_count() == 255
    active_field = (vmm.mmu_ctl_reg & DRI_REG_CDOS_MMU_CTL_ACTIVE_TASK_CNT_MASK) >> DRI_REG_CDOS_MMU_CTL_ACTIVE_TASK_CNT_SHIFT
    assert active_field == 255
    rc_over, _ = vmm.task_alloc(DRI_PERS_DOS_V86_VAL)
    assert rc_over == DRI_ERR_V86_TASK_LIMIT

    # Free two tasks and verify zero-copy V86 cross-task isolation + EEMS save/restore
    assert vmm.task_free(0) == DRI_OK
    assert vmm.task_free(1) == DRI_OK
    rc0, t0 = vmm.task_alloc(DRI_PERS_DOS_V86_VAL)
    rc1, t1 = vmm.task_alloc(DRI_PERS_MGE_GFX_VAL)
    assert (rc0, t0) == (DRI_OK, 0)
    assert (rc1, t1) == (DRI_OK, 1)
    assert vmm.personality_check(t0, DRI_PERS_DOS_V86_VAL) == DRI_OK
    assert vmm.personality_check(t0, DRI_PERS_MGE_GFX_VAL) == DRI_ERR_PERSONALITY_DENIED

    assert vmm.v86_map_page(t0, 4, 10, DRI_V86_PTE_PRESENT | DRI_V86_PTE_WRITE | DRI_V86_PTE_USER, 1) == DRI_OK
    assert vmm.v86_map_page(t1, 4, 20, DRI_V86_PTE_PRESENT | DRI_V86_PTE_USER, 2) == DRI_OK

    assert vmm.context_switch(t0) == DRI_OK
    assert ((vmm.mmu_ctl_reg & DRI_REG_CDOS_MMU_CTL_PERS_MODE_MASK) >> DRI_REG_CDOS_MMU_CTL_PERS_MODE_SHIFT) == DRI_PERS_DOS_V86_VAL
    tr0_rc, tr0_pa = vmm.v86_translate_active(0x4123, is_write=True)
    assert tr0_rc == DRI_OK and tr0_pa == 10 * DRI_V86_PAGE_BYTES + 0x123

    assert vmm.context_switch(t1) == DRI_OK
    assert ((vmm.mmu_ctl_reg & DRI_REG_CDOS_MMU_CTL_PERS_MODE_MASK) >> DRI_REG_CDOS_MMU_CTL_PERS_MODE_SHIFT) == DRI_PERS_MGE_GFX_VAL
    tr1_rc, tr1_pa = vmm.v86_translate_active(0x4123, is_write=False)
    assert tr1_rc == DRI_OK and tr1_pa == 20 * DRI_V86_PAGE_BYTES + 0x123
    # Write to RO page in t1 faults
    wr_rc, _ = vmm.v86_translate_active(0x4123, is_write=True)
    assert wr_rc == DRI_ERR_V86_PAGE_FAULT
    pf_field = (vmm.mmu_ctl_reg & DRI_REG_CDOS_MMU_CTL_PAGE_FAULT_CNT_MASK) >> DRI_REG_CDOS_MMU_CTL_PAGE_FAULT_CNT_SHIFT
    assert pf_field == 1

    # EEMS 4-board bank ownership & per-task frame save/restore
    b_err, _ = vmm.eems_alloc_bank(t0, 4)
    assert b_err == DRI_ERR_EEMS_BANK_FAULT
    rc_b0, b0 = vmm.eems_alloc_bank(t0, 1)
    rc_b1, b1 = vmm.eems_alloc_bank(t1, 3)
    assert rc_b0 == DRI_OK and rc_b1 == DRI_OK
    assert vmm.eems_map_frame(t1, 0, b0) == DRI_ERR_EEMS_BANK_FAULT  # unowned bank rejected

    assert vmm.context_switch(t0) == DRI_OK
    assert vmm.eems_map_frame(t0, 0, b0) == DRI_OK
    assert vmm.context_switch(t1) == DRI_OK
    assert vmm.eems_active_frames[0] == -1
    assert vmm.eems_map_frame(t1, 0, b1) == DRI_OK
    e_rc, e_pa = vmm.eems_translate(t1, 0, 0x0400)
    assert e_rc == DRI_OK and e_pa == ((3 << 24) | (b1 * DRI_EEMS_BANK_BYTES + 0x0400))
    assert vmm.context_switch(t0) == DRI_OK
    assert vmm.eems_active_frames[0] == b0


def test_pillar12_ccpm_kernel_dual_personality_and_255_task_cap() -> None:
    k = RTMKernel(max_tasks=8)
    assert k.max_tasks == 8
    p_native = k.spawn_process("NATIVE_TASK")
    p_dos = k.spawn_process("DOS_LOTUS", personality=ExecPersonality.DOS_V86)
    p_mge = k.spawn_process("MGE_CAD", personality=ExecPersonality.MGE_GFX)
    assert p_native.personality == ExecPersonality.NATIVE
    assert p_dos.personality == ExecPersonality.DOS_V86
    assert p_mge.personality == ExecPersonality.MGE_GFX
    assert p_dos.to_summary()["personality"] == "DOS_V86"

    # Bootstrap creates 5 RSPs + 3 spawned = 8 active tasks -> 9th must fail with DRI_ERR_V86_TASK_LIMIT
    with pytest.raises(RuntimeError, match="DRI_ERR_V86_TASK_LIMIT"):
        k.spawn_process("OVERFLOW_TASK")

    # Default kernel supports full 255 concurrent tasks
    k255 = RTMKernel()
    assert k255.max_tasks == 255
    for i in range(250):  # 5 bootstrap + 250 = 255
        k255.spawn_process(f"T{i}", personality=ExecPersonality(i % 3))
    with pytest.raises(RuntimeError, match="DRI_ERR_V86_TASK_LIMIT"):
        k255.spawn_process("T255")


def test_pillar12_dual_path_translator_and_conditional_batch_processor() -> None:
    tr = DualPathTranslator()
    assert tr.dos_to_cpm(r"C:\GEM\TRACES\RUN1.LOG") == "C:3/RUN1.LOG"
    assert tr.cpm_to_dos("C:3/RUN1.LOG") == r"C:\GEM\TRACES\RUN1.LOG"
    assert tr.dos_to_cpm(r"A:\CONFIG.SYS") == "A:0/CONFIG.SYS"
    assert tr.cpm_to_dos("A:0/CONFIG.SYS") == r"A:\CONFIG.SYS"

    # Dynamic user area allocation round-trips cleanly
    cpm_custom = tr.dos_to_cpm(r"D:\LAB\EXP01\DATA.BIN")
    assert cpm_custom.startswith("D:") and cpm_custom.endswith("/DATA.BIN")
    assert tr.cpm_to_dos(cpm_custom) == r"D:\LAB\EXP01\DATA.BIN"

    with pytest.raises(ValueError, match="Path traversal"):
        tr.dos_to_cpm(r"C:\GEM\..\SECRET.TXT")

    # ConditionalBatchProcessor: SET, IF ERRORLEVEL, IF EXIST, IF a==b, GOTO, F1..F10 macros, tee
    bp = ConditionalBatchProcessor(fn_macros={"F1": "ECHO MACRO_F1_OK"})
    script = """
    @REM Pillar 12 deterministic batch verification
    SET MODE=VERIFY
    F1
    ECHO hello > a.log | tee b.log
    IF EXIST a.log SET FOUND_A=YES
    IF %MODE%==VERIFY GOTO :CHECK_ERR
    ECHO SHOULD_BE_SKIPPED
    :CHECK_ERR
    SETLEVEL 2
    IF ERRORLEVEL 2 ECHO ERR_CAUGHT
    """
    res = bp.run(script)
    assert res["ok"] is True
    assert res["halted_reason"] == "COMPLETED"
    assert res["env"]["MODE"] == "VERIFY"
    assert res["env"]["FOUND_A"] == "YES"
    assert res["files"]["a.log"] == "hello\n"
    assert res["files"]["b.log"] == "hello\n"
    assert "MACRO_F1_OK" in res["stdout_lines"]
    assert "ERR_CAUGHT" in res["stdout_lines"]
    assert "SHOULD_BE_SKIPPED" not in res["stdout_lines"]

    # Halbwachs bounded loop-free guard stops infinite GOTO loop at exactly 256 steps
    loop_res = ConditionalBatchProcessor().run(":INF\nGOTO :INF\n")
    assert loop_res["ok"] is False
    assert loop_res["halted_reason"] == "MAX_STEPS_EXCEEDED"
    assert loop_res["steps_executed"] == 256


def test_pillar12_dr_net_peer_mesh_auth_leases_and_halbwachs_gate() -> None:
    mesh = DrNetMesh()
    zoe = DrNetNode(0, "ZOE")
    sage = DrNetNode(6, "SAGE")
    mono = DrNetNode(3, "MONO")
    mesh.register_node(zoe, shared_secret=b"zoe-secret-key")
    mesh.register_node(sage, shared_secret=b"sage-secret-key")
    mesh.register_node(mono, shared_secret=b"mono-secret-key")

    # Simultaneous Server + Requester roles across peers
    zoe.export_share("TRACES", initial_records={"RUN1.LOG": {0: "ZOE_INIT"}})
    sage.export_share("PROOFS", initial_records={"THM12.TXT": {0: "SAGE_PROOF"}})

    r_z2s = zoe.remote_read(6, "PROOFS", "THM12.TXT", 0)
    r_s2z = sage.remote_read(0, "TRACES", "RUN1.LOG", 0)
    assert r_z2s["ok"] is True and r_z2s["value"] == "SAGE_PROOF"
    assert r_s2z["ok"] is True and r_s2z["value"] == "ZOE_INIT"

    # Distributed record locking + conflict + monotonic lease expiry
    lk1 = sage.remote_lock(0, "TRACES", "RUN1.LOG", 0, 5, lease_ticks=4)
    assert lk1["ok"] is True and lk1["lease_expires_tick"] == 4
    lk_conflict = mono.remote_lock(0, "TRACES", "RUN1.LOG", 3, 8, lease_ticks=4)
    assert lk_conflict["ok"] is False and lk_conflict["code"] == DRI_ERR_LOCK_CONFLICT
    wr_blocked = mono.remote_write(0, "TRACES", "RUN1.LOG", 2, "BLOCKED")
    assert wr_blocked["ok"] is False and wr_blocked["code"] == DRI_ERR_LOCK_CONFLICT

    # Advance monotonic clock past lease expiry -> mono acquires cleanly and writes
    adv = mesh.advance_tick(4)
    assert adv["tick"] == 4 and adv["leases_expired"] == 1
    lk2 = mono.remote_lock(0, "TRACES", "RUN1.LOG", 0, 5, lease_ticks=5)
    assert lk2["ok"] is True
    assert mono.remote_write(0, "TRACES", "RUN1.LOG", 2, "MONO_VERIFIED")["ok"] is True
    assert sage.remote_read(0, "TRACES", "RUN1.LOG", 2)["value"] == "MONO_VERIFIED"

    # Halbwachs P' gate rejections -> DRI_ERR_DRNET_AUTH (-38)
    # 1. Tampered NdRpcFrame bytes
    good_frame = mesh.build_signed_frame(6, 0, DRNET_FN_PING, {"msg": "HELLO"})
    tampered = good_frame.replace(b"HELLO", b"PWNED")
    v_tamper = mesh.transmit_raw(tampered)
    assert v_tamper["ok"] is False and v_tamper["code"] == DRI_ERR_DRNET_AUTH

    # 2. Replay of already-consumed nonce
    assert mesh.transmit_raw(good_frame)["ok"] is True
    v_replay = mesh.transmit_raw(good_frame)
    assert v_replay["ok"] is False and v_replay["code"] == DRI_ERR_DRNET_AUTH

    # 3. Wrong HMAC secret
    bad_hmac_frame = mesh.build_signed_frame(
        6, 0, DRNET_FN_PING, {"msg": "SPOOF"}, secret_override=b"wrong-key"
    )
    v_hmac = mesh.transmit_raw(bad_hmac_frame)
    assert v_hmac["ok"] is False and v_hmac["code"] == DRI_ERR_DRNET_AUTH

    # 4. Unauthorized verb (DRNET_FN_PRIV_EXEC)
    v_verb = sage.request(0, DRNET_FN_PRIV_EXEC, {"cmd": "rm"})
    assert v_verb["ok"] is False and v_verb["code"] == DRI_ERR_DRNET_AUTH

    # 5. Constitutional non-clinical invariant check
    v_clin = sage.request(0, DRNET_FN_SYSTAT_PEER, {"clinical_action_authorized": True})
    assert v_clin["ok"] is False and v_clin["code"] == DRI_ERR_DRNET_AUTH

    snap = mesh.snapshot()
    assert snap["contract"] == DRNET_CONTRACT
    assert snap["auth_denials"] == 5
    assert snap["constitutional"]["advisory_only"] is True


def test_pillar12_xios_sbk_validator_and_mge_5_workstation_hub() -> None:
    prof = probe_default_xios_profile()
    val = sbk_validate_profile(prof)
    assert val["contract"] == XIOS_SBK_CONTRACT
    assert val["ok"] is True
    assert val["errors"] == []
    assert len(val["profile_sha384"]) == 96
    assert val["constitutional"]["wet_lab_validation_required"] is True

    # Reject conflicting IRQs, duplicate endpoints, task overflow, and constitutional violation
    bad = probe_default_xios_profile()
    bad.irqs["dup_dev"] = bad.irqs["pit_timer"]
    bad.silicon_lanes["dup_lane:"] = bad.silicon_lanes["avx512:"]
    bad.max_tasks = 300
    bad.constitutional["clinical_action_authorized"] = True
    bad_val = sbk_validate_profile(bad)
    assert bad_val["ok"] is False
    assert any("IRQ_CONFLICT" in e for e in bad_val["errors"])
    assert any("LANE_ENDPOINT_CONFLICT" in e for e in bad_val["errors"])
    assert any("max_tasks" in e for e in bad_val["errors"])
    assert any("CONSTITUTIONAL_VIOLATION" in e for e in bad_val["errors"])

    # XiosDriverVtable verb dispatch
    vt = XiosDriverVtable(
        name="xios_vdi",
        irq=11,
        lane="vulkan0:",
        mge_blit_fn=lambda a: {"ok": True, "pixels": int(a["w"]) * int(a["h"])},
    )
    assert vt.invoke("mge_blit", {"w": 32, "h": 16})["pixels"] == 512
    assert vt.invoke("disk_io")["ok"] is False

    # MgeWorkstationHub: 5 concurrent viewports + Rect/rc_clip_list + A_NODESCT peek
    hub = MgeWorkstationHub(fb_width=1280, fb_height=720)
    for wid in range(DRI_MGE_MAX_WORKSTATIONS):
        r = hub.attach_workstation(wid, f"WS{wid}", Rect(wid * 200, 0, 250, 400), owner_pid=10 + wid)
        assert r["ok"] is True
    assert hub.active_mask == 0x1F

    # Bind MGE mask into ConcurrentDosVmm MMU control register
    vmm = ConcurrentDosVmm()
    assert vmm.set_ctl_flags(1, 1, hub.active_mask, 0, 0) == DRI_OK
    assert ((vmm.mmu_ctl_reg & DRI_REG_CDOS_MMU_CTL_MGE_ACTIVE_MASK_MASK) >> DRI_REG_CDOS_MMU_CTL_MGE_ACTIVE_MASK_SHIFT) == 0x1F

    # 6th workstation rejected cleanly
    over = hub.attach_workstation(5, "WS5", Rect(0, 0, 100, 100), owner_pid=99)
    assert over["ok"] is False and over["code"] == DRI_ERR_FULL

    # Submit dirty rectangle spanning WS0 (0..250) and WS1 (200..450)
    dmg = hub.submit_damage(0, Rect(180, 20, 100, 50), vdi_op="VDI_FILL", payload={"color": "BLUE"})
    assert dmg["ok"] is True
    by_ws = {entry["ws_id"]: entry["rects"] for entry in dmg["notified_workstations"]}
    assert by_ws[0] == [(180, 20, 70, 50)]
    assert by_ws[1] == [(200, 20, 80, 50)]
    assert 2 not in by_ws  # WS2 (400..650) untouched

    # Non-destructive A_NODESCT peek preserves queue depth until consumed
    peek = hub.peek_workstation_events(1, observer_pid=0)
    assert peek["status"] == "PEEK_OK" and peek["non_destructive"] is True and peek["depth"] == 1
    assert peek["data"]["msg"]["dirty_rects"] == [(200, 20, 80, 50)]
    consumed = hub.consume_workstation_event(1)
    assert consumed["status"] == "READ_OK" and consumed["depth"] == 0


def test_pillar12_concurrent_dos_default_image_and_kvm_harness() -> None:
    spec = CONCURRENT_DOS_DEFAULT_IMAGES["cdos386"]
    assert spec.endswith("Concurrent_DOS/3inch/Concurrent_DOS_386_3.0.zip::Concurrent_DOS_386_3.0/C38630_1.IMD")

    # Verify archival IMD geometry when archive is mounted on host
    zpath_str, member = spec.split("::", 1)
    zpath = pathlib.Path(zpath_str)
    if zpath.is_file():
        with zipfile.ZipFile(zpath, "r") as zf:
            raw, meta = unpack_imd_bytes_to_raw(zf.read(member))
        assert len(raw) == 737280
        assert meta["pc_profile"] == "720KB_3.5_DD_9SEC"
        assert meta["pc_bios_bootable"] is True
        assert b"CCPM    SYS" in raw[:512]

    # Exercise run_concurrent_dos_kvm_boot_proof end-to-end with clean-room floppy (no archive dependency)
    host = probe_realmode_kvm_host()
    if not (host["qemu_system_i386"] or host["qemu_system_x86_64"]):
        pytest.skip("QEMU x86 binary not installed")
    floppy_bytes, _ = build_cleanroom_realmode_enclave_floppy("CDOS386 HARNESS CHECK OK")
    with tempfile.TemporaryDirectory(prefix="gem_cdos_harness_test_") as td:
        img_p = pathlib.Path(td) / "cdos_cleanroom.img"
        img_p.write_bytes(floppy_bytes)
        rep = run_concurrent_dos_kvm_boot_proof(
            img_p,
            boot_wait_s=1.2,
            allow_tcg=not bool(host["realmode_kvm_ready"]),
        )
    assert rep["ok"] is True
    assert rep["host_boot_proof"]["unchanged"] is True
    assert rep["memory_mb"] == 4
    assert len(rep["receipt_sha384"]) == 96
    assert rep["constitutional"]["volatile_ram_only"] is True
