"""Tests for Track D: Native Intel VT-x Real-Mode KVM/QEMU CP/M-86 Harness."""
from __future__ import annotations

import os
import pathlib
import tempfile

import pytest

from caustic.ccpm_kvm_harness import (
    KVM_HARNESS_CONTRACT,
    RealModeGuestConfig,
    RealModeKvmGuest,
    build_cleanroom_realmode_enclave_floppy,
    constitutional_metadata,
    decode_vga_text_words,
    parse_cpu_mode_from_registers,
    probe_realmode_kvm_host,
    run_cleanroom_realmode_boot_proof,
    run_realmode_boot_proof,
    text_to_qmp_key_sequences,
    unpack_image_to_ephemeral_raw,
    unpack_imd_bytes_to_raw,
    validate_realmode_qemu_cmd,
)

CCPM10_IMD = pathlib.Path(
    "/media/cowboy/research/GEM/DigitalResearch/Concurrent_CPM-86_1.0/Concurrent_CPM-86_1.0_1.IMD"
)
CCPM20_8INCH_IMD = pathlib.Path(
    "/media/cowboy/research/GEM/DigitalResearch/Concurrent_CPM-86_2.0_8inch_SSSD/concurrent_cpm86_2.0_1.IMD"
)
CDOS32_ZIP = pathlib.Path(
    "/media/cowboy/research/GEM/DigitalResearch/Concurrent_DOS/Concurrent_PC_DOS_3.2_1984.zip"
)


def _make_synthetic_imd(cyls: int = 40, heads: int = 1, nsec: int = 8, fill: int = 0x41) -> bytes:
    out = bytearray(b"IMD 1.18: Synthetic Clean-Room Test Disk\r\n\x1a")
    for c in range(cyls):
        for h in range(heads):
            # mode=4, cyl=c, head=h, nsec=nsec, scode=2 (512B)
            out.extend([4, c, h, nsec, 2])
            out.extend(range(1, nsec + 1))
            for s in range(nsec):
                if c == 0 and h == 0 and s == 0:
                    # Type 1: raw 512B boot sector signature
                    out.append(1)
                    boot = bytearray([0x90] * 510) + bytearray([0x55, 0xAA])
                    out.extend(boot)
                else:
                    # Type 2: RLE compressed sector
                    out.extend([2, fill])
    return bytes(out)


def test_constitutional_and_host_probe() -> None:
    meta = constitutional_metadata()
    assert meta["advisory_only"] is True
    assert meta["clinical_action_authorized"] is False
    assert meta["cure_claim"] is False
    assert meta["wet_lab_validation_required"] is True
    assert meta["sentience_claimed"] is False
    assert meta["zoe_clone_claimed"] is False
    assert meta["l5_agi_qualified"] is False
    assert meta["auto_flash_allowed"] is False
    assert meta["host_disk_access"] == "BLOCKED"
    assert meta["volatile_ram_only"] is True

    host = probe_realmode_kvm_host()
    assert host["contract"] == KVM_HARNESS_CONTRACT
    assert "cpu_flags" in host
    assert "realmode_kvm_ready" in host
    assert host["l2_geometry"]["recommended_resctrl_kvm_mask"] == "0x0ffff"
    assert host["l2_geometry"]["recommended_resctrl_host_mask"] == "0xf0000"
    expected_resctrl = bool(
        os.path.ismount("/sys/fs/resctrl") and os.path.isdir("/sys/fs/resctrl/info")
    )
    assert host["l2_geometry"]["resctrl_mounted"] is expected_resctrl
    assert isinstance(host["l2_geometry"]["resctrl_l2_cbm_mask"], str)
    assert isinstance(host["hugepages_2m"]["hugetlbfs_writable"], bool)
    if not host["hugepages_2m"]["hugetlbfs_writable"]:
        assert host["hugepages_2m"]["ready_for_16mb_guest"] is False
    assert host["isa_split"]["sha_ni_accelerates_sha384"] is False
    assert host["isa_split"]["recommended_chamber2_weights"] == "INT8_Q8_0_BASE_PLUS_F16_LORA"


def test_imd_decoder_and_git_repo_guard() -> None:
    imd = _make_synthetic_imd(cyls=40, heads=1, nsec=8)
    raw, meta = unpack_imd_bytes_to_raw(imd)
    assert len(raw) == 163840
    assert raw[510:512] == b"\x55\xAA"
    assert meta["pc_profile"] == "160KB_5.25_SS_8SEC"
    assert meta["pc_bios_bootable"] is True

    with tempfile.TemporaryDirectory(prefix="gem_imd_test_") as td:
        td_path = pathlib.Path(td)
        src_imd = td_path / "test.imd"
        src_imd.write_bytes(imd)
        dst_img = td_path / "out.img"
        res = unpack_image_to_ephemeral_raw(src_imd, dst_img)
        assert dst_img.is_file()
        assert res["raw_bytes"] == 163840

    # Refuse unpacking into a git repository (portable relative path, zero host hardcodes)
    repo_dst = pathlib.Path(__file__).resolve().parents[1] / "should_never_exist.img"
    with pytest.raises(ValueError, match="git repository"):
        unpack_image_to_ephemeral_raw(pathlib.Path(__file__), repo_dst)


def test_qemu_command_safety_firewall() -> None:
    with tempfile.TemporaryDirectory(prefix="gem_kvm_fw_") as td:
        eph = pathlib.Path(td)
        img = eph / "floppy_a.img"
        img.write_bytes(b"\x00" * 163840)

        safe_cmd = [
            "taskset",
            "-c",
            "0",
            "qemu-system-i386",
            "-machine",
            "pc",
            "-enable-kvm",
            "-m",
            "16M",
            "-drive",
            f"format=raw,file={img},if=floppy,readonly=on",
            "-nic",
            "none",
            "-no-reboot",
            "-snapshot",
        ]
        validate_realmode_qemu_cmd(safe_cmd, eph)

        # Reject host NVMe device
        bad_nvme = list(safe_cmd)
        bad_nvme[bad_nvme.index(f"format=raw,file={img},if=floppy,readonly=on")] = (
            "format=raw,file=/dev/nvme0n1,readonly=on"
        )
        with pytest.raises(ValueError, match="Host device/boot path forbidden"):
            validate_realmode_qemu_cmd(bad_nvme, eph)

        # Reject /boot path
        bad_boot = list(safe_cmd)
        bad_boot[bad_boot.index(f"format=raw,file={img},if=floppy,readonly=on")] = (
            "format=raw,file=/boot/vmlinuz,readonly=on"
        )
        with pytest.raises(ValueError, match="Host device/boot path forbidden"):
            validate_realmode_qemu_cmd(bad_boot, eph)

        # Reject symlink escape outside ephemeral dir
        escape_link = eph / "escape.img"
        escape_link.symlink_to("/etc/passwd")
        bad_sym = list(safe_cmd)
        bad_sym[bad_sym.index(f"format=raw,file={img},if=floppy,readonly=on")] = (
            f"format=raw,file={escape_link},if=floppy,readonly=on"
        )
        with pytest.raises(ValueError, match="escapes sandbox"):
            validate_realmode_qemu_cmd(bad_sym, eph)

        # Reject missing -snapshot or missing -nic none
        no_snap = [x for x in safe_cmd if x != "-snapshot"]
        with pytest.raises(ValueError, match="-snapshot"):
            validate_realmode_qemu_cmd(no_snap, eph)

        # Reject -hda legacy writable disk
        with pytest.raises(ValueError, match="Forbidden writable/host disk flag"):
            validate_realmode_qemu_cmd(safe_cmd + ["-hda", str(img)], eph)

        # Allow 2 MiB hugetlbfs memory-backend-file on /dev/hugepages
        hp_cmd = list(safe_cmd)
        hp_cmd[hp_cmd.index("-machine") + 1] = "pc,memory-backend=mem0"
        hp_cmd.extend(
            [
                "-object",
                "memory-backend-file,id=mem0,size=16M,mem-path=/dev/hugepages,share=off,prealloc=on",
            ]
        )
        validate_realmode_qemu_cmd(hp_cmd, eph)

        # Reject -object mem-path targeting host block device or host filesystem
        bad_obj_nvme = list(safe_cmd) + [
            "-object",
            "memory-backend-file,id=mem0,size=16M,mem-path=/dev/nvme0n1",
        ]
        with pytest.raises(ValueError, match="Host device/boot path forbidden"):
            validate_realmode_qemu_cmd(bad_obj_nvme, eph)

        bad_obj_etc = list(safe_cmd) + [
            "-object",
            "memory-backend-file,id=mem0,size=16M,mem-path=/etc/passwd",
        ]
        with pytest.raises(ValueError, match="outside ephemeral sandbox"):
            validate_realmode_qemu_cmd(bad_obj_etc, eph)


def test_vga_and_register_decoders_and_key_sequences() -> None:
    # Encode "A>SYSTAT" at 0xB8000 with attribute 0x07
    msg = "A>SYSTAT"
    words = [f"0x07{ord(c):02x}" for c in msg]
    hmp = "00000000000b8000: " + " ".join(words) + "\n"
    lines = decode_vga_text_words(hmp)
    assert lines[0] == "A>SYSTAT"

    # Encode Row-24 IBM MDA IO_STATLINE at 0xB0F00 (offset 1920 words)
    mda_words = ["0x0720"] * 1920 + [f"0x70{ord(c):02x}" for c in "Console=0 TMP"]
    hmp_mda = "00000000000b0000: " + " ".join(mda_words) + "\n"
    mda_lines = decode_vga_text_words(hmp_mda)
    assert mda_lines[24] == "Console=0 TMP"

    regs = "EAX=00000000 EIP=00007c00 EFL=00000246 CS =0000 CR0=00000010 CR2=00000000"
    parsed = parse_cpu_mode_from_registers(regs)
    assert parsed["real_mode_16bit_active"] is True
    assert parsed["pe_protected_mode"] is False
    assert parsed["cs_hex"] == "0x0000"

    seqs = text_to_qmp_key_sequences("SYSTAT\n")
    assert seqs[0] == ["shift", "s"]
    assert seqs[-1] == ["ret"]


def test_eight_inch_sssd_honestly_flagged_non_pc_bios() -> None:
    if not CCPM20_8INCH_IMD.is_file():
        pytest.skip("8-inch SSSD IMD archive not mounted")
    _, meta = unpack_imd_bytes_to_raw(CCPM20_8INCH_IMD.read_bytes())
    assert meta["sector_bytes"] == 128
    assert meta["pc_bios_bootable"] is False


def test_live_kvm_realmode_boot_proof_on_intel_silicon() -> None:
    host = probe_realmode_kvm_host()
    if not host["realmode_kvm_ready"]:
        pytest.skip("Intel VT-x Unrestricted Guest KVM not available")
    if not CCPM10_IMD.is_file():
        pytest.skip("Concurrent_CPM-86_1.0_1.IMD not present")

    with tempfile.TemporaryDirectory(prefix="gem_kvm_proof_") as td:
        ppm_out = pathlib.Path(td) / "ccpm86_boot.ppm"
        report = run_realmode_boot_proof(
            CCPM10_IMD,
            boot_wait_s=2.5,
            pin_core0=True,
            screendump_path=ppm_out,
            post_boot_command="DIR\n",
            execute_authorized=False,  # advisory dry-run default
        )
        assert report["ok"] is True
        assert report["host_boot_proof"]["unchanged"] is True
        assert report["cpu_mode"]["real_mode_16bit_active"] is True
        assert report["screen_final"]["non_empty_lines"] > 0
        assert report["command_action"]["executed"] is False
        assert report["framebuffer"]["non_blank"] is True
        assert len(report["receipt_sha384"]) == 96


def test_cleanroom_realmode_enclave_boot_reproducible() -> None:
    """Bit-for-bit clean-room 512B 8086 Real-Mode boot proof requiring zero proprietary .IMD files."""
    img1, meta1 = build_cleanroom_realmode_enclave_floppy()
    img2, meta2 = build_cleanroom_realmode_enclave_floppy()
    assert img1 == img2
    assert len(img1) == 163840
    assert img1[510:512] == b"\x55\xAA"
    assert meta1["floppy_sha384"] == meta2["floppy_sha384"]

    host = probe_realmode_kvm_host()
    if not (host["qemu_system_i386"] or host["qemu_system_x86_64"]):
        pytest.skip("QEMU x86 binary not installed")

    rep = run_cleanroom_realmode_boot_proof(boot_wait_s=1.2)
    assert rep["ok"] is True
    assert rep["host_boot_proof"]["unchanged"] is True
    assert rep["cpu_mode"]["real_mode_16bit_active"] is True
    assert rep["vga_banner_matched"] is True
    assert rep["com1_banner_matched"] is True
    assert rep["framebuffer"]["non_blank"] is True
