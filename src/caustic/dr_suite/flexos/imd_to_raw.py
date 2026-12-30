#!/usr/bin/env python3
"""Pure-Python Dave Dunfield .IMD (ImageDisk) to raw .IMG floppy converter.

Strictly private local Track B utility under /media/cowboy/research/GEM/flexos-lab/.
Reads original archives under /media/cowboy/research/GEM/DigitalResearch/ in strict
read-only mode and writes verified raw floppy images under flexos-lab/images/.

Implements the full Dave Dunfield ImageDisk (.IMD) specification:
  - ASCII header comment terminated by 0x1A
  - Per-track header: mode, cyl, head (with 0x80 cyl-map and 0x40 head-map flags),
    nsec, ssize (128 << ssize, plus 0xFF extended variable sector sizes)
  - Sector numbering map (with de-interleaving into canonical C-H-S linear order)
  - All 9 sector data record types:
      0x00: unavailable (0 payload bytes; filled with fill_byte)
      0x01 / 0x03 / 0x05 / 0x07: normal / deleted / error raw sector data
      0x02 / 0x04 / 0x06 / 0x08: compressed single-byte sector fill
"""

from __future__ import annotations

import argparse
from collections import Counter
from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import struct
import sys
from typing import Any
import zipfile

DRI_ROOT = Path("/media/cowboy/research/GEM/DigitalResearch")
LAB_ROOT = Path("/media/cowboy/research/GEM/flexos-lab")
IMAGES_DIR = LAB_ROOT / "images"

# Canonical Track B floppy targets
TRACK_B_TARGETS: tuple[dict[str, Any], ...] = (
    {
        "name": "BOOT",
        "os_label": "FlexOS 286 1.31 Boot Floppy",
        "zip_path": DRI_ROOT / "FlexOS" / "FlexOS_286_1.31_198704.zip",
        "zip_member": "FlexOS_286_1.31_198704/BOOT.IMD",
        "output_img": IMAGES_DIR / "BOOT.IMG",
        "expected_cyls": 80,
        "expected_heads": 2,
        "expected_spt": 15,
        "expected_sec_size": 512,
        "expected_bytes": 1_228_800,
        "expect_boot_sig": True,
        "expected_oem": "FLEX286 ",
    },
    {
        "name": "131DEV1",
        "os_label": "FlexOS 286 1.31 Development Disk 1",
        "zip_path": DRI_ROOT / "FlexOS" / "FlexOS_286_1.31_198704.zip",
        "zip_member": "FlexOS_286_1.31_198704/131DEV1.IMD",
        "output_img": IMAGES_DIR / "131DEV1.IMG",
        "expected_cyls": 80,
        "expected_heads": 2,
        "expected_spt": 15,
        "expected_sec_size": 512,
        "expected_bytes": 1_228_800,
        "expect_boot_sig": True,
        "expected_oem": "FLEX286 ",
    },
    {
        "name": "386PTK1",
        "os_label": "FlexOS 386 1.4 Programmers Toolkit Disk 1",
        "zip_path": DRI_ROOT / "FlexOS" / "FlexOS_386_1.4_beta.zip",
        "zip_member": "FlexOS_386_1.4_beta/PTK_198804/386PTK1.IMD",
        "output_img": IMAGES_DIR / "386PTK1.IMG",
        "expected_cyls": 80,
        "expected_heads": 2,
        "expected_spt": 15,
        "expected_sec_size": 512,
        "expected_bytes": 1_228_800,
        "expect_boot_sig": True,
        "expected_oem": "FLEX286 ",
    },
    {
        "name": "C38630_1",
        "os_label": "Concurrent DOS 386 3.0 System Disk 1",
        "zip_path": DRI_ROOT / "Concurrent_DOS" / "3inch" / "Concurrent_DOS_386_3.0.zip",
        "zip_member": "Concurrent_DOS_386_3.0/C38630_1.IMD",
        "output_img": IMAGES_DIR / "C38630_1.IMG",
        "expected_cyls": 80,
        "expected_heads": 2,
        "expected_spt": 9,
        "expected_sec_size": 512,
        "expected_bytes": 737_280,
        # Authentic 1989 DR Concurrent DOS 386 floppy boot sector runs x86 print-loop code
        # through byte 511 (0xeb 0xf2) without trailing 0x55 0xaa; verified via 0xeb jump +
        # FAT12 BPB + OEM "DIGITAL " + "CCPM    SYS" loader string.
        "expect_boot_sig": False,
        "expected_oem": "DIGITAL ",
    },
)

NORMAL_RECORD_TYPES = {0x01, 0x03, 0x05, 0x07}
COMPRESSED_RECORD_TYPES = {0x02, 0x04, 0x06, 0x08}


@dataclass(frozen=True)
class ImdConversionResult:
    header_line: str
    tracks_parsed: int
    cylinders: int
    heads: int
    sectors_per_track: int
    sector_size: int
    raw_bytes: bytes
    record_type_counts: dict[str, int]
    boot_sig_hex: str
    has_boot_sig_55aa: bool
    oem_id: str
    sha256: str


def convert_imd_bytes(
    imd_data: bytes,
    *,
    force_cyls: int | None = None,
    force_heads: int | None = None,
    force_spt: int | None = None,
    fill_byte: int = 0x00,
) -> ImdConversionResult:
    """Parse Dave Dunfield .IMD bytes and emit linear C-H-S raw floppy .IMG bytes."""
    if not imd_data.startswith(b"IMD "):
        raise ValueError("Invalid IMD signature (expected leading 'IMD ')")

    try:
        eof_pos = imd_data.index(0x1A)
    except ValueError as exc:
        raise ValueError("Missing 0x1A header terminator in IMD stream") from exc

    header_text = imd_data[:eof_pos].decode("latin1", errors="replace").strip()
    header_line = header_text.splitlines()[0] if header_text else "IMD"

    pos = eof_pos + 1
    total_len = len(imd_data)
    tracks: dict[tuple[int, int], dict[int, bytes]] = {}
    record_counts: Counter[int] = Counter()
    max_cyl = -1
    max_head = -1
    max_spt = 0
    common_sec_size: int | None = None
    tracks_parsed = 0

    while pos < total_len:
        if pos + 5 > total_len:
            raise ValueError(f"Truncated IMD track header at byte offset {pos}")
        mode, cyl, head_raw, nsec, ssize = imd_data[pos : pos + 5]
        pos += 5
        _ = mode  # Mode preserved for validation (0..5)
        if mode > 5:
            raise ValueError(f"Unsupported IMD mode byte {mode} at cyl={cyl}")

        has_cyl_map = bool(head_raw & 0x80)
        has_head_map = bool(head_raw & 0x40)
        head = head_raw & 0x3F

        max_cyl = max(max_cyl, cyl)
        max_head = max(max_head, head)
        tracks_parsed += 1

        if nsec == 0:
            tracks[(cyl, head)] = {}
            continue

        if pos + nsec > total_len:
            raise ValueError(f"Truncated sector numbering map at cyl={cyl} head={head}")
        sec_map = list(imd_data[pos : pos + nsec])
        pos += nsec

        if has_cyl_map:
            if pos + nsec > total_len:
                raise ValueError(f"Truncated sector cylinder map at cyl={cyl} head={head}")
            pos += nsec

        if has_head_map:
            if pos + nsec > total_len:
                raise ValueError(f"Truncated sector head map at cyl={cyl} head={head}")
            pos += nsec

        if ssize == 0xFF:
            if pos + (2 * nsec) > total_len:
                raise ValueError(f"Truncated extended sector size table at cyl={cyl} head={head}")
            sec_sizes = list(struct.unpack_from(f"<{nsec}H", imd_data, pos))
            pos += 2 * nsec
        elif ssize <= 6:
            sec_sizes = [128 << ssize] * nsec
        else:
            raise ValueError(f"Invalid IMD sector size code {ssize} at cyl={cyl} head={head}")

        if common_sec_size is None and sec_sizes:
            common_sec_size = sec_sizes[0]

        max_spt = max(max_spt, nsec, max(sec_map))
        track_sectors: dict[int, bytes] = {}

        for idx, sec_id in enumerate(sec_map):
            if pos >= total_len:
                raise ValueError(
                    f"Truncated sector data record at cyl={cyl} head={head} sec={sec_id}"
                )
            rtype = imd_data[pos]
            pos += 1
            record_counts[rtype] += 1
            sz = sec_sizes[idx]

            if rtype == 0x00:
                payload = bytes([fill_byte]) * sz
            elif rtype in NORMAL_RECORD_TYPES:
                if pos + sz > total_len:
                    raise ValueError(
                        f"Truncated raw sector payload at cyl={cyl} head={head} sec={sec_id}"
                    )
                payload = imd_data[pos : pos + sz]
                pos += sz
            elif rtype in COMPRESSED_RECORD_TYPES:
                if pos + 1 > total_len:
                    raise ValueError(
                        f"Truncated compressed sector fill byte at cyl={cyl} head={head} sec={sec_id}"
                    )
                bval = imd_data[pos]
                pos += 1
                payload = bytes([bval]) * sz
            else:
                raise ValueError(
                    f"Unknown IMD sector record type 0x{rtype:02x} at cyl={cyl} head={head} sec={sec_id}"
                )

            track_sectors[sec_id] = payload

        tracks[(cyl, head)] = track_sectors

    if common_sec_size is None or tracks_parsed == 0:
        raise ValueError("No valid tracks parsed from IMD stream")

    num_cyls = force_cyls if force_cyls is not None else (max_cyl + 1)
    num_heads = force_heads if force_heads is not None else (max_head + 1)
    spt = force_spt if force_spt is not None else max_spt
    empty_sector = bytes([fill_byte]) * common_sec_size

    out = bytearray(num_cyls * num_heads * spt * common_sec_size)
    offset = 0
    for c in range(num_cyls):
        for h in range(num_heads):
            tmap = tracks.get((c, h), {})
            for sec_id in range(1, spt + 1):
                sec_bytes = tmap.get(sec_id, empty_sector)
                if len(sec_bytes) != common_sec_size:
                    raise ValueError(
                        f"Variable sector size {len(sec_bytes)} != {common_sec_size} at C={c} H={h} S={sec_id}"
                    )
                out[offset : offset + common_sec_size] = sec_bytes
                offset += common_sec_size

    raw_bytes = bytes(out)
    boot_sig = raw_bytes[510:512] if len(raw_bytes) >= 512 else b""
    oem_raw = raw_bytes[3:11] if len(raw_bytes) >= 11 else b""
    oem_id = "".join(chr(b) if 32 <= b < 127 else "." for b in oem_raw)

    return ImdConversionResult(
        header_line=header_line,
        tracks_parsed=tracks_parsed,
        cylinders=num_cyls,
        heads=num_heads,
        sectors_per_track=spt,
        sector_size=common_sec_size,
        raw_bytes=raw_bytes,
        record_type_counts={f"0x{k:02x}": v for k, v in sorted(record_counts.items())},
        boot_sig_hex=boot_sig.hex(),
        has_boot_sig_55aa=(boot_sig == b"\x55\xaa"),
        oem_id=oem_id,
        sha256=hashlib.sha256(raw_bytes).hexdigest(),
    )


def verify_all_targets() -> dict[str, Any]:
    """Extract and convert all four Track B IMD targets and verify geometries."""
    IMAGES_DIR.mkdir(parents=True, exist_ok=True)
    results: list[dict[str, Any]] = []
    all_ok = True

    for spec in TRACK_B_TARGETS:
        zip_path: Path = spec["zip_path"]
        member: str = spec["zip_member"]
        out_path: Path = spec["output_img"]
        if not zip_path.is_file():
            raise FileNotFoundError(f"Source archive missing: {zip_path}")

        with zipfile.ZipFile(zip_path, "r") as zf:
            imd_bytes = zf.read(member)

        conv = convert_imd_bytes(
            imd_bytes,
            force_cyls=spec["expected_cyls"],
            force_heads=spec["expected_heads"],
            force_spt=spec["expected_spt"],
        )
        out_path.write_bytes(conv.raw_bytes)

        size_ok = len(conv.raw_bytes) == spec["expected_bytes"]
        geom_ok = (
            conv.cylinders == spec["expected_cyls"]
            and conv.heads == spec["expected_heads"]
            and conv.sectors_per_track == spec["expected_spt"]
            and conv.sector_size == spec["expected_sec_size"]
        )
        sig_ok = (not spec["expect_boot_sig"]) or conv.has_boot_sig_55aa
        oem_ok = conv.oem_id == spec["expected_oem"]
        boot_jmp_ok = len(conv.raw_bytes) >= 3 and conv.raw_bytes[0] in (0xEB, 0xE9)
        passed = size_ok and geom_ok and sig_ok and oem_ok and boot_jmp_ok
        if not passed:
            all_ok = False

        results.append(
            {
                "name": spec["name"],
                "os_label": spec["os_label"],
                "source_zip": str(zip_path),
                "source_member": member,
                "output_img": str(out_path),
                "imd_header": conv.header_line,
                "tracks_parsed": conv.tracks_parsed,
                "geometry": f"{conv.cylinders}x{conv.heads}x{conv.sectors_per_track}x{conv.sector_size}",
                "bytes": len(conv.raw_bytes),
                "expected_bytes": spec["expected_bytes"],
                "size_ok": size_ok,
                "geom_ok": geom_ok,
                "boot_sig_hex": conv.boot_sig_hex,
                "has_boot_sig_55aa": conv.has_boot_sig_55aa,
                "expect_boot_sig": spec["expect_boot_sig"],
                "sig_ok": sig_ok,
                "oem_id": conv.oem_id,
                "record_type_counts": conv.record_type_counts,
                "sha256": conv.sha256,
                "passed": passed,
            }
        )

    manifest = {
        "tool": "imd_to_raw.py",
        "all_passed": all_ok,
        "images": results,
    }
    (IMAGES_DIR / "manifest.json").write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8"
    )
    return manifest


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Pure-Python Dave Dunfield .IMD to raw .IMG floppy image converter."
    )
    parser.add_argument(
        "--verify-all",
        action="store_true",
        help="Extract, convert, and verify all four Track B FlexOS / CDOS386 images.",
    )
    parser.add_argument("--input", type=Path, help="Single input .IMD file path.")
    parser.add_argument("--output", type=Path, help="Single output .IMG file path.")
    parser.add_argument("--json", action="store_true", help="Emit JSON output.")
    args = parser.parse_args(argv)

    if args.verify_all:
        manifest = verify_all_targets()
        if args.json:
            print(json.dumps(manifest, indent=2))
        else:
            print("=== Track B IMD -> Raw IMG Conversion & Verification ===")
            for rec in manifest["images"]:
                status = "PASS" if rec["passed"] else "FAIL"
                print(
                    f"[{status}] {rec['name']:10s} | {rec['bytes']:>9,d} B | "
                    f"{rec['geometry']:13s} | boot_sig=0x{rec['boot_sig_hex']} "
                    f"(55aa={rec['has_boot_sig_55aa']}) | oem={rec['oem_id']!r} | "
                    f"sha256={rec['sha256'][:16]}..."
                )
            print(f"Overall: {'PASS (4/4 verified)' if manifest['all_passed'] else 'FAIL'}")
        return 0 if manifest["all_passed"] else 1

    if args.input and args.output:
        conv = convert_imd_bytes(args.input.read_bytes())
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_bytes(conv.raw_bytes)
        out_info = {
            "input": str(args.input),
            "output": str(args.output),
            "bytes": len(conv.raw_bytes),
            "geometry": f"{conv.cylinders}x{conv.heads}x{conv.sectors_per_track}x{conv.sector_size}",
            "boot_sig_hex": conv.boot_sig_hex,
            "has_boot_sig_55aa": conv.has_boot_sig_55aa,
            "sha256": conv.sha256,
        }
        print(json.dumps(out_info, indent=2))
        return 0

    parser.print_help()
    return 2


if __name__ == "__main__":
    sys.exit(main())
