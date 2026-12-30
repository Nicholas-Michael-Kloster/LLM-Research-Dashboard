"""Tests for Read-Only DRI OEM Virgin Archive Streaming Forensic Audit & SHA-384 Catalog."""
from __future__ import annotations

import hashlib
import io
import json
import pathlib
import struct
import sys
import tempfile
import zipfile

import pytest

REPO_ROOT = pathlib.Path(__file__).resolve().parents[1]
TOOLS_DIR = REPO_ROOT / "tools"
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))

import dri_oem_virgin_audit as audit_mod  # noqa: E402

CATALOG_PATH = REPO_ROOT / "evidence" / "dri_oem_virgin_audit_v1.json"

REQUIRED_CONSTITUTIONAL_INVARIANTS: dict[str, bool] = {
    "advisory_only": True,
    "clinical_action_authorized": False,
    "cure_claim": False,
    "wet_lab_validation_required": True,
    "sentience_claimed": False,
    "zoe_clone_claimed": False,
    "l5_agi_qualified": False,
}


def _pack_raw_to_synthetic_imd(
    raw: bytes,
    *,
    cyls: int,
    heads: int,
    spt: int,
    sector_bytes: int = 512,
    header: str = "IMD 1.18: Synthetic Clean-Room Floppy",
) -> bytes:
    """Encode a linear (cyl, head, sector 1..spt) raw disk image into ImageDisk (.IMD) bytes."""
    scode_map = {128: 0, 256: 1, 512: 2, 1024: 3}
    scode = scode_map[sector_bytes]
    out = bytearray(header.encode("ascii") + b"\r\n\x1a")
    pos = 0
    for c in range(cyls):
        for h in range(heads):
            out.extend([5, c, h, spt, scode])
            out.extend(range(1, spt + 1))
            for _ in range(spt):
                sec = raw[pos : pos + sector_bytes]
                pos += sector_bytes
                if len(set(sec)) == 1:
                    out.extend([2, sec[0]])
                else:
                    out.append(1)
                    out.extend(sec)
    return bytes(out)


def _make_synthetic_fat12_raw(
    *,
    oem_id: bytes = b"DRI_SYN ",
    volume_label: bytes = b"SYN_VOL    ",
    files: list[tuple[str, int, bool]] | None = None,
    boot_sig: bytes = b"\x55\xaa",
) -> bytes:
    """Build a minimal 360 KiB (40x2x9x512) FAT12 floppy image in memory."""
    bps, spc, rsvd, nfats, root_ents, tot16, media, spf = 512, 2, 1, 2, 112, 720, 0xFD, 2
    img = bytearray(tot16 * bps)
    img[0:3] = b"\xeb\x3c\x90"
    img[3:11] = oem_id[:8].ljust(8, b" ")
    struct.pack_into("<HBHBHHBH", img, 11, bps, spc, rsvd, nfats, root_ents, tot16, media, spf)
    img[510:512] = boot_sig

    root_off = (rsvd + nfats * spf) * bps
    slot = 0
    # Volume label record
    vol_rec = bytearray(32)
    vol_rec[0:11] = volume_label[:11].ljust(11, b" ")
    vol_rec[11] = 0x08
    img[root_off + slot * 32 : root_off + (slot + 1) * 32] = vol_rec
    slot += 1

    for name, fsize, is_dir in files or []:
        rec = bytearray(32)
        if "." in name:
            stem, ext = name.split(".", 1)
        else:
            stem, ext = name, ""
        rec[0:8] = stem.upper()[:8].ljust(8, " ").encode("ascii")
        rec[8:11] = ext.upper()[:3].ljust(3, " ").encode("ascii")
        rec[11] = 0x10 if is_dir else 0x20
        struct.pack_into("<I", rec, 28, fsize)
        img[root_off + slot * 32 : root_off + (slot + 1) * 32] = rec
        slot += 1
    return bytes(img)


def _make_synthetic_cpm86_raw(*, capacity_kb: int = 320, serpentine: bool = True) -> bytes:
    """Build a synthetic 160K or 320K non-FAT CP/M-86 floppy image in memory."""
    if capacity_kb == 160:
        cyls, heads, spt = 40, 1, 8
        dir_off = 1 * spt * 512
        img = bytearray([0xE5] * (cyls * heads * spt * 512))
        img[0:8] = bytes.fromhex("fa8cc88ed88ed0bc")
        img[510:512] = b"\xe5\x01"
        # Single 1024B-block file HELLO.CMD (EXM=0, blocks [2, 3], rc=12 -> 1536 B)
        ent = bytearray(32)
        ent[0] = 0
        ent[1:9] = b"HELLO   "
        ent[9:12] = b"CMD"
        ent[12] = 0
        ent[15] = 12
        ent[16] = 2
        ent[17] = 3
        img[dir_off : dir_off + 32] = ent
        return bytes(img)

    # 320 KiB DS 8-sector (40x2x8x512 = 327680 B, 2048 B blocks, EXM=1, DSM=157)
    cyls, heads, spt = 40, 2, 8
    track_bytes = spt * 512
    dir_off = (2 * track_bytes) if serpentine else (1 * track_bytes)
    img = bytearray([0xE5] * (cyls * heads * track_bytes))
    img[0:8] = bytes.fromhex("fa8cc88ed88ed0bc")
    img[510:512] = b"\xe5\x01"

    # Multi-extent file CCPM.SYS: ext 0 (ex=1, rc=128, 16 blocks 1..16) + ext 1 (ex=2, rc=10, 1 block 17)
    # Total records = 256 + 10 = 266 -> 34048 bytes
    e0 = bytearray(32)
    e0[0] = 0
    e0[1:9] = b"CCPM    "
    e0[9:12] = b"SYS"
    e0[12] = 1
    e0[15] = 128
    for i in range(16):
        e0[16 + i] = i + 1
    img[dir_off : dir_off + 32] = e0

    e1 = bytearray(32)
    e1[0] = 0
    e1[1:9] = b"CCPM    "
    e1[9:12] = b"SYS"
    e1[12] = 2
    e1[15] = 10
    e1[16] = 17
    img[dir_off + 32 : dir_off + 64] = e1

    # File allocated at block 156 (valid on serpentine 1-reserved-track 320K DS with 158 blocks!)
    e2 = bytearray(32)
    e2[0] = 0
    e2[1:9] = b"LASTBLK "
    e2[9:12] = bytes([ord("B") | 0x80, ord("A") | 0x80, ord("T")])  # RO + SYS attribute bits set
    e2[12] = 0
    e2[15] = 2
    e2[16] = 156
    img[dir_off + 64 : dir_off + 96] = e2
    return bytes(img)


def test_generated_catalog_schema_sha384_invariance_and_hygiene() -> None:
    assert CATALOG_PATH.is_file(), f"Expected sealed catalog at {CATALOG_PATH}"
    raw_text = CATALOG_PATH.read_text(encoding="utf-8")
    raw_bytes = raw_text.encode("utf-8")

    # Size ceiling (< 300 KB) and strict hygiene
    assert len(raw_bytes) < 300_000
    assert "\u2014" not in raw_text
    assert "\ufffd" not in raw_text
    assert "/home/cowboy" not in raw_text
    assert "/media/cowboy" not in raw_text

    # Zero raw proprietary source blocks or C/ASM directives
    for forbidden in ("#define", " EQU ", "/*", "*/", "typedef ", "struct ", "All rights reserved"):
        assert forbidden.lower() not in raw_text.lower(), f"Forbidden token {forbidden!r} found in catalog"

    cat = json.loads(raw_text)
    assert cat["contract"] == audit_mod.AUDIT_CONTRACT
    assert cat["archive_namespace"] == "DigitalResearch"
    assert cat["read_only_verified"] is True
    assert cat["source_invariance_ok"] is True

    # Constitutional invariants (all 7)
    for k, expected in REQUIRED_CONSTITUTIONAL_INVARIANTS.items():
        assert cat["constitutional"][k] is expected

    # Copyright hygiene block
    ch = cat["copyright_hygiene"]
    assert ch["disk_extraction_performed"] is False
    assert ch["verbatim_source_blocks_copied"] == 0
    assert ch["copyrighted_prose_copied"] == 0
    assert ch["cleanroom_metadata_and_symbol_counts_only"] is True
    assert ch["hardcoded_local_user_paths"] == 0

    # SHA-384 seal verification
    receipt = cat["receipt_sha384"]
    assert isinstance(receipt, str) and len(receipt) == 96
    body = {k: v for k, v in cat.items() if k != "receipt_sha384"}
    assert audit_mod._canonical_sha384(body) == receipt

    # Summary counts
    s = cat["summary"]
    assert s["archive_count"] == 7
    assert s["all_archives_invariant"] is True
    assert s["total_direct_members"] == 131
    assert s["total_nested_zips"] == 27
    assert s["total_nested_zip_members"] == 1118
    assert s["total_imd_images"] == 35
    assert s["imd_fat12_count"] == 33
    assert s["imd_cpm86_count"] == 2
    assert s["imd_other_fs_count"] == 0
    assert s["imd_boot_sig_55aa_count"] == 16
    assert s["imd_boot_sig_0000_count"] == 17
    assert s["imd_other_boot_sig_count"] == 2
    assert s["imd_total_root_entries"] == 627
    assert s["toolkit_header_files_scanned"] == 7
    assert s["toolkit_header_define_count"] == 246
    assert s["toolkit_header_equ_count"] == 198
    assert s["toolkit_header_total_symbol_count"] == 444

    # Per-archive invariants
    rel_paths = [a["rel_path"] for a in cat["archives"]]
    assert tuple(rel_paths) == audit_mod.TARGET_ARCHIVE_REL_PATHS
    for arec in cat["archives"]:
        assert arec["size_bytes"] > 0
        assert len(arec["pre_sha256"]) == 64
        assert arec["pre_sha256"] == arec["post_sha256"]
        assert arec["sha256_invariant"] is True
        assert arec["member_count"] == len(arec["members"])
        assert arec["imd_count"] == len(arec["imd_images"])
        assert arec["nested_zip_count"] == len(arec["nested_zips"])
        for m in arec["members"]:
            assert len(m["sha256"]) == 64
            assert m["size_bytes"] >= 0
            assert isinstance(m["extension"], str) and len(m["extension"]) > 0
        for imd in arec["imd_images"]:
            geom = imd["geometry"]
            assert geom["cylinders"] > 0 and geom["heads"] > 0
            assert geom["sectors_per_track"] > 0 and geom["sector_bytes"] > 0
            assert imd["filesystem"] in ("fat12", "cpm86_pc")
            assert imd["root_entry_count"] == len(imd["root_entries"])

    # Verify both CP/M-86 320K startup disks decoded cleanly
    cpm_imds = [
        imd
        for a in cat["archives"]
        for imd in a["imd_images"]
        if imd["filesystem"] == "cpm86_pc"
    ]
    assert len(cpm_imds) == 2
    by_member = {imd["member_path"]: imd for imd in cpm_imds}
    oem_disk = by_member["Concurrent_DOS_86_OEM_Kit_DOS/41OEM_01.IMD"]
    cdos32_disk = by_member["Concurrent_PC_DOS_3.2_1984/CDOS_3.2_1.IMD"]
    assert oem_disk["fs_details"]["track_layout"] == "serpentine_out_and_back"
    assert oem_disk["root_entry_count"] == 28
    assert {e["name"]: e["size_bytes"] for e in oem_disk["root_entries"]}["CCPM.SYS"] == 147968
    assert {e["name"]: e["size_bytes"] for e in oem_disk["root_entries"]}["HDDOSSUB.BAT"] == 256
    assert cdos32_disk["fs_details"]["track_layout"] == "serpentine_out_and_back"
    assert cdos32_disk["root_entry_count"] == 28
    assert {e["name"]: e["size_bytes"] for e in cdos32_disk["root_entries"]}["CCPM.SYS"] == 129536

    # Verify Nov 1988 Toolkit header counts
    ptk_archive = next(
        a for a in cat["archives"] if a["filename"] == "Concurrent_DOS_Programmers_Toolkit_Nov1988.zip"
    )
    hdr_by_name = {pathlib.PurePosixPath(h["member_path"]).name: h for h in ptk_archive["header_symbol_counts"]}
    assert hdr_by_name["CCPM.H"]["define_count"] == 141
    assert hdr_by_name["CCPM.EQU"]["equ_count"] == 130
    assert hdr_by_name["FDOSERR.H"]["define_count"] == 43
    assert hdr_by_name["FDOSERR.EQU"]["equ_count"] == 68
    assert hdr_by_name["PORTAB.H"]["define_count"] == 51
    assert hdr_by_name["QUEBIND.H"]["define_count"] == 11
    assert hdr_by_name["QUELIB.H"]["total_symbol_count"] == 0


def test_tool_script_hygiene_no_disk_extraction_and_no_em_dash() -> None:
    tool_src = (TOOLS_DIR / "dri_oem_virgin_audit.py").read_text(encoding="utf-8")
    assert "\u2014" not in tool_src
    assert ".extract(" not in tool_src
    assert ".extractall(" not in tool_src


def test_synthetic_fat12_and_cpm86_imd_helpers() -> None:
    # 1. Synthetic FAT12 360K IMD
    fat_raw = _make_synthetic_fat12_raw(
        oem_id=b"DRI_SYN ",
        volume_label=b"SYN_DISK   ",
        files=[("KERNEL.SYS", 4096, False), ("TOOLS", 0, True)],
        boot_sig=b"\x55\xaa",
    )
    fat_imd = _pack_raw_to_synthetic_imd(fat_raw, cyls=40, heads=2, spt=9, sector_bytes=512)
    fat_rec = audit_mod.inspect_imd_bytes(fat_imd, "synth/FAT360.IMD")
    assert fat_rec["filesystem"] == "fat12"
    assert fat_rec["geometry"]["pc_profile"] == "360KB_5.25_DS_9SEC"
    assert fat_rec["boot_sig_hex"] == "55aa"
    assert fat_rec["requires_ephemeral_55aa"] is False
    assert fat_rec["oem_id"] == "DRI_SYN "
    assert fat_rec["volume_label"] == "SYN_DISK"
    assert fat_rec["root_entry_count"] == 2
    assert fat_rec["root_entries"][0] == {"name": "KERNEL.SYS", "is_dir": False, "size_bytes": 4096}
    assert fat_rec["root_entries"][1] == {"name": "TOOLS", "is_dir": True, "size_bytes": 0}

    # 2. Synthetic 320K DS serpentine CP/M-86 IMD (multi-extent + block 156)
    cpm320_raw = _make_synthetic_cpm86_raw(capacity_kb=320, serpentine=True)
    cpm320_imd = _pack_raw_to_synthetic_imd(cpm320_raw, cyls=40, heads=2, spt=8, sector_bytes=512)
    cpm320_rec = audit_mod.inspect_imd_bytes(cpm320_imd, "synth/CPM320.IMD")
    assert cpm320_rec["filesystem"] == "cpm86_pc"
    assert cpm320_rec["geometry"]["pc_profile"] == "320KB_5.25_DS_8SEC"
    assert cpm320_rec["oem_id"] == ""
    assert cpm320_rec["fs_details"]["track_layout"] == "serpentine_out_and_back"
    assert cpm320_rec["fs_details"]["max_blocks"] == 158
    entries320 = {e["name"]: e for e in cpm320_rec["root_entries"]}
    assert entries320["CCPM.SYS"]["size_bytes"] == 266 * 128
    assert entries320["LASTBLK.BAT"]["size_bytes"] == 256
    assert entries320["LASTBLK.BAT"]["read_only"] is True
    assert entries320["LASTBLK.BAT"]["system"] is True

    # 3. Synthetic 160K SS linear CP/M-86 IMD (EXM=0, 1024B blocks)
    cpm160_raw = _make_synthetic_cpm86_raw(capacity_kb=160, serpentine=False)
    cpm160_imd = _pack_raw_to_synthetic_imd(cpm160_raw, cyls=40, heads=1, spt=8, sector_bytes=512)
    cpm160_rec = audit_mod.inspect_imd_bytes(cpm160_imd, "synth/CPM160.IMD")
    assert cpm160_rec["filesystem"] == "cpm86_pc"
    assert cpm160_rec["geometry"]["pc_profile"] == "160KB_5.25_SS_8SEC"
    assert cpm160_rec["fs_details"]["track_layout"] == "linear_cyl_major"
    assert cpm160_rec["root_entries"][0]["name"] == "HELLO.CMD"
    assert cpm160_rec["root_entries"][0]["size_bytes"] == 1536

    # 4. Non-FAT / non-CP/M random payload must not false-positive
    junk_raw = bytes([0xAA]) * (40 * 1 * 8 * 512)
    junk_cpm = audit_mod.parse_cpm86_root_from_raw(junk_raw, heads=1, sectors_per_track=8, sector_bytes=512)
    assert junk_cpm["valid_cpm86"] is False
    assert junk_cpm["entry_count"] == 0


def test_synthetic_header_symbol_counter_cleanroom() -> None:
    sample_h = (
        b"/* comment with #define IGNORED_COMMENT 1 */\r\n"
        b"#define F_OPEN 15\r\n"
        b"  # define F_CLOSE 16\r\n"
        b"#define F_OPEN 15\r\n"
        b"#define PLAIN 0\r\n"
        b"\x1a#define AFTER_EOF_IGNORED 99\r\n"
    )
    h_res = audit_mod.scan_header_symbol_counts(sample_h)
    assert h_res["define_count"] == 4
    assert h_res["equ_count"] == 0
    assert h_res["total_symbol_count"] == 4
    assert h_res["unique_symbol_count"] == 3
    assert h_res["symbol_prefix_counts"] == {"<no_prefix>": 1, "F_": 3}
    assert len(h_res["symbol_names_sha256"]) == 64
    serialized = json.dumps(h_res)
    assert "IGNORED_COMMENT" not in serialized
    assert "AFTER_EOF_IGNORED" not in serialized
    assert "#define" not in serialized

    sample_inc = (
        b"; comment line with FAKE EQU 1\r\n"
        b"Q_MAKE EQU 134\r\n"
        b"  Q_OPEN equ 135\r\n"
        b"ED_OK  EQU 0\r\n"
    )
    inc_res = audit_mod.scan_header_symbol_counts(sample_inc)
    assert inc_res["define_count"] == 0
    assert inc_res["equ_count"] == 3
    assert inc_res["unique_symbol_count"] == 3
    assert inc_res["symbol_prefix_counts"] == {"ED_": 1, "Q_": 2}


def test_synthetic_end_to_end_audit_invariance_and_zero_extraction() -> None:
    with tempfile.TemporaryDirectory(prefix="dri_virgin_synth_") as td:
        root = pathlib.Path(td)
        z_rel = "Synthetic/OEM_Synth.zip"
        z_path = root / z_rel
        z_path.parent.mkdir(parents=True, exist_ok=True)

        nested_buf = io.BytesIO()
        with zipfile.ZipFile(nested_buf, "w", compression=zipfile.ZIP_DEFLATED) as nzf:
            nzf.writestr("sub/XIOS.A86", b"; synthetic asm\n")
            nzf.writestr("sub/MEM.CON", b"\x00" * 64)

        fat_imd = _pack_raw_to_synthetic_imd(
            _make_synthetic_fat12_raw(files=[("TEST.CMD", 512, False)], boot_sig=b"\x00\x00"),
            cyls=40,
            heads=2,
            spt=9,
        )
        cpm_imd = _pack_raw_to_synthetic_imd(
            _make_synthetic_cpm86_raw(capacity_kb=320, serpentine=True),
            cyls=40,
            heads=2,
            spt=8,
        )

        with zipfile.ZipFile(z_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("OEM/DISK1.IMD", fat_imd)
            zf.writestr("OEM/DISK2.IMD", cpm_imd)
            zf.writestr("OEM/NESTED.ZIP", nested_buf.getvalue())
            zf.writestr("OEM/INCLUDE/API.H", b"#define S_SYSDAT 154\n#define S_DELAY 141\n")
            zf.writestr("OEM/INCLUDE/API.INC", b"S_SYSDAT EQU 154\n")

        before_files = sorted(str(p.relative_to(root)) for p in root.rglob("*"))
        cat = audit_mod.build_dri_oem_virgin_audit(root, target_rel_paths=(z_rel,))
        after_files = sorted(str(p.relative_to(root)) for p in root.rglob("*"))

        assert before_files == after_files  # strict zero disk extraction
        assert cat["source_invariance_ok"] is True
        assert cat["summary"]["archive_count"] == 1
        assert cat["summary"]["total_imd_images"] == 2
        assert cat["summary"]["imd_fat12_count"] == 1
        assert cat["summary"]["imd_cpm86_count"] == 1
        assert cat["summary"]["imd_boot_sig_0000_count"] == 1
        assert cat["summary"]["total_nested_zips"] == 1
        assert cat["summary"]["total_nested_zip_members"] == 2
        assert cat["summary"]["toolkit_header_files_scanned"] == 2
        assert cat["summary"]["toolkit_header_define_count"] == 2
        assert cat["summary"]["toolkit_header_equ_count"] == 1

        payload = json.dumps(cat, indent=2)
        assert "\u2014" not in payload
        assert "/home/cowboy" not in payload
        assert "/media/cowboy" not in payload
        body = {k: v for k, v in cat.items() if k != "receipt_sha384"}
        assert audit_mod._canonical_sha384(body) == cat["receipt_sha384"]


def test_live_mounted_archives_match_sealed_sha256_invariance() -> None:
    if not audit_mod.DEFAULT_ARCHIVE_ROOT.is_dir():
        pytest.skip("Optional DigitalResearch archive mount not present on this host")
    cat = json.loads(CATALOG_PATH.read_text(encoding="utf-8"))
    for arec in cat["archives"]:
        zp = audit_mod.DEFAULT_ARCHIVE_ROOT / arec["rel_path"]
        assert zp.is_file(), f"Mounted archive missing: {arec['rel_path']}"
        live_sha = hashlib.sha256(zp.read_bytes()).hexdigest()
        assert live_sha == arec["pre_sha256"] == arec["post_sha256"]
