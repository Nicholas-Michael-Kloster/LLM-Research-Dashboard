"""Tests for 8-inch SSSD CP/M-86 Archive Reader, DRI Header Parser, & MDA/160K KVM Proofs."""
from __future__ import annotations

import pathlib
import struct
import tempfile

import pytest

from caustic.ccpm_kvm_harness import (
    build_cleanroom_mda_realmode_floppy,
    probe_realmode_kvm_host,
    run_ccpm20_8inch_build_and_boot_proof,
    run_cleanroom_mda_boot_proof,
)
from caustic.cpm86_8inch_archive import (
    ARCHIVE_CONTRACT,
    DEFAULT_CCPM20_8INCH_DIR,
    assert_not_inside_git_repo,
    audit_ccpm20_8inch_distribution,
    build_ephemeral_cpm86_pc_floppy,
    extract_cpm86_8inch_files,
    make_synthetic_8inch_sssd_imd,
    parse_dri_cmd_header,
    parse_intel_hex86,
    read_cpm86_pc_floppy_files,
)


def _make_intel_hex_line(addr: int, rtype: int, data: bytes) -> str:
    raw = bytes([len(data), (addr >> 8) & 0xFF, addr & 0xFF, rtype]) + data
    chk = (-sum(raw)) & 0xFF
    return ":" + (raw + bytes([chk])).hex().upper()


def test_synthetic_8inch_sssd_imd_roundtrip_and_dri_header() -> None:
    # Build synthetic 128B DRI .CON header + payload (CODE 32B + DATA 3072B)
    con_hdr = bytearray(128)
    struct.pack_into("<BHHHH", con_hdr, 0, 1, 2, 0, 2, 0)
    struct.pack_into("<BHHHH", con_hdr, 9, 2, 192, 0, 192, 0)  # 192 * 16 = 3072 B SYSDAT
    con_blob = bytes(con_hdr) + (b"\x90" * 32) + (b"\x00" * 3072)

    parsed_hdr = parse_dri_cmd_header(con_blob)
    assert parsed_hdr["group_count"] == 2
    assert parsed_hdr["groups"][0]["type_name"] == "CODE"
    assert parsed_hdr["groups"][1]["len_bytes"] == 3072
    assert parsed_hdr["payload_fits"] is True

    sample_files = {
        "HELLO.TXT": b"Concurrent CP/M-86 clean-room test\r\n\x1a",
        "SUP.CON": con_blob,
    }
    imd = make_synthetic_8inch_sssd_imd(sample_files)
    extracted, meta = extract_cpm86_8inch_files(imd)
    assert meta["is_8inch_sssd"] is True
    assert meta["file_count"] == 2
    assert extracted["HELLO.TXT"].startswith(b"Concurrent CP/M-86 clean-room test")
    assert extracted["SUP.CON"][: len(con_blob)] == con_blob


def test_intel_hex86_decoder_and_checksum_rejection() -> None:
    l1 = _make_intel_hex_line(0x0000, 0x81, b"\xE9\x05\x00\x90")
    l2 = _make_intel_hex_line(0x0004, 0x82, b"DRI!")
    eof = _make_intel_hex_line(0x0000, 0x01, b"")
    res = parse_intel_hex86("\n".join([l1, l2, eof]))
    assert res["records"] == 3
    assert res["byte_span"] == 8
    assert res["image_bytes"] == b"\xE9\x05\x00\x90DRI!"

    # Corrupt checksum byte -> must reject
    bad = l1[:-2] + "00"
    with pytest.raises(ValueError, match="checksum"):
        parse_intel_hex86("\n".join([bad, eof]))


def test_ephemeral_pc_floppy_builder_roundtrip_and_git_guard() -> None:
    repo_dst = pathlib.Path(__file__).resolve().parents[1] / "forbidden_floppy.img"
    with pytest.raises(ValueError, match="git repository"):
        assert_not_inside_git_repo(repo_dst)

    files = {
        "GENCCPM.IN": b"OSLABEL\r\nClean-Room Test\r\nGENSYS\r\n",
        "TEST.CMD": bytes([0x5A]) * 4096,
    }
    with tempfile.TemporaryDirectory(prefix="gem_pc160_test_") as td:
        for cap in (160, 320):
            img_p = pathlib.Path(td) / f"pc_{cap}.img"
            meta = build_ephemeral_cpm86_pc_floppy(files, img_p, track0_bytes=b"\x90" * 512, capacity_kb=cap)
            assert meta["capacity_kb"] == cap
            assert meta["file_count"] == 2
            back = read_cpm86_pc_floppy_files(img_p.read_bytes(), capacity_kb=cap)
            assert back["GENCCPM.IN"][: len(files["GENCCPM.IN"])] == files["GENCCPM.IN"]
            assert back["TEST.CMD"][: len(files["TEST.CMD"])] == files["TEST.CMD"]


def test_cleanroom_mda_0xb0000_realmode_boot_proof() -> None:
    img1, meta1 = build_cleanroom_mda_realmode_floppy()
    img2, meta2 = build_cleanroom_mda_realmode_floppy()
    assert img1 == img2
    assert len(img1) == 163840 and img1[510:512] == b"\x55\xAA"
    assert meta1["floppy_sha384"] == meta2["floppy_sha384"]

    host = probe_realmode_kvm_host()
    if not (host["qemu_system_i386"] or host["qemu_system_x86_64"]):
        pytest.skip("QEMU x86 binary not installed")

    rep = run_cleanroom_mda_boot_proof(boot_wait_s=1.3)
    assert rep["ok"] is True
    assert rep["cpu_mode"]["real_mode_16bit_active"] is True
    assert rep["mda_banner_matched"] is True
    assert rep["mda_row24_statline_matched"] is True
    assert rep["vga_banner_matched"] is True
    assert rep["com1_banner_matched"] is True
    assert rep["host_boot_proof"]["unchanged"] is True


def test_live_mounted_ccpm20_8inch_audit_and_160k_kvm_proof() -> None:
    if not DEFAULT_CCPM20_8INCH_DIR.is_dir():
        pytest.skip("Concurrent_CPM-86_2.0_8inch_SSSD archive not mounted")

    audit = audit_ccpm20_8inch_distribution(DEFAULT_CCPM20_8INCH_DIR)
    assert audit["contract"] == ARCHIVE_CONTRACT
    assert audit["ok"] is True
    assert audit["total_files"] == 44
    assert audit["sysdat_uniform_3072"] is True
    assert audit["lbdos_h86"]["records"] == 87
    assert audit["header_errors"] == []

    host = probe_realmode_kvm_host()
    if not host["realmode_kvm_ready"]:
        pytest.skip("Intel VT-x Unrestricted Guest KVM not available")

    rep = run_ccpm20_8inch_build_and_boot_proof(DEFAULT_CCPM20_8INCH_DIR, boot_wait_s=1.3)
    assert rep["ok"] is True
    assert rep["stage_reached"] == "stage3_kvm_boot_verified"
    assert rep["stage2_ephemeral_160k_floppy"]["roundtrip_verified"] is True
    assert rep["stage2_ephemeral_160k_floppy"]["sys_header_rc"] == 0
    assert rep["stage3_kvm_boot"]["mda_banner_matched"] is True
    assert rep["stage3_kvm_boot"]["mda_row24_statline_matched"] is True
    assert rep["stage3_kvm_boot"]["host_boot_proof"]["unchanged"] is True
