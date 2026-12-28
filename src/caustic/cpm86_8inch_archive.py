"""Clean-Room 8-inch SSSD CP/M-86 IMD Archive Reader, DRI Header Verifier, & Ephemeral PC Floppy Builder.

Pure Python stdlib clean-room tooling for inspecting read-only IBM 3740 8-inch SSSD
ImageDisk (`.IMD`) distributions (77 tracks x 26 sectors x 128 bytes, skew=6, 2 reserved
tracks, 1024-byte blocks, 64 directory entries) such as Digital Research Concurrent CP/M-86
Version 2.0 (Serial #1025-0000-000206, 4/8/83), verifying 128-byte DRI `.CMD`/`.CON`/`.RSP`
segment headers and Intel 8086 HEX (`.H86`) checksums, and writing ephemeral IBM PC
512-byte-sector CP/M-86 floppies strictly outside git repositories.

Safety & Copyright Invariants:
  - Source `.IMD` archives remain strictly read-only.
  - Zero copyrighted disk bytes are ever written inside any git repository
    (`assert_not_inside_git_repo` enforced on every write path).
  - Audit manifests record hashes, filenames, sizes, and structural segment geometry only.
  - All 7 non-clinical constitutional invariants preserved.
"""
from __future__ import annotations

import hashlib
import json
import os
import pathlib
import struct
from typing import Any, Mapping

from .ccpm_kernel import constitutional_metadata
from .ccpm20_xios import parse_genccpm_in

ARCHIVE_CONTRACT = "gem-cpm86-8inch-archive/v1.0"

_GEM_ARCHIVE_BASE = os.environ.get("GEM_ARCHIVE_ROOT", "").strip()
DEFAULT_CCPM20_8INCH_DIR = (
    pathlib.Path(_GEM_ARCHIVE_BASE).expanduser() / "DigitalResearch" / "Concurrent_CPM-86_2.0_8inch_SSSD"
    if _GEM_ARCHIVE_BASE
    else pathlib.Path.home() / ".local" / "share" / "gem-bicameral-os" / "archives" / "Concurrent_CPM-86_2.0_8inch_SSSD"
)

# Canonical IBM 3740 8-inch SSSD CP/M logical-to-physical skew-6 table (sectors 1..26)
STANDARD_8INCH_SKEW6: tuple[int, ...] = (
    1, 7, 13, 19, 25, 5, 11, 17, 23, 3, 9, 15, 21,
    2, 8, 14, 20, 26, 6, 12, 18, 24, 4, 10, 16, 22,
)

DRI_SEG_TYPE_NAMES: dict[int, str] = {
    1: "CODE",
    2: "DATA",
    3: "EXTRA",
    4: "STACK",
    5: "AUX1",
    6: "AUX2",
    7: "AUX3",
    8: "AUX4",
    9: "SHCODE",
}

# Standard IBM PC CP/M-86 floppy geometry profiles (512-byte physical sectors, offset=1 track)
PC_CPM86_FLOPPY_PROFILES: dict[int, dict[str, int]] = {
    160: {
        "cyls": 40,
        "heads": 1,
        "sectors_per_track": 8,
        "sector_bytes": 512,
        "reserved_tracks": 1,
        "block_bytes": 1024,
        "dir_entries": 64,
        "dir_blocks": 2,
        "dsm": 155,
        "ptr_bytes": 1,  # 8-bit block pointers (dsm < 256)
    },
    320: {
        "cyls": 40,
        "heads": 2,
        "sectors_per_track": 8,
        "sector_bytes": 512,
        "reserved_tracks": 1,
        "block_bytes": 2048,
        "dir_entries": 64,
        "dir_blocks": 1,
        "dsm": 157,
        "ptr_bytes": 1,
    },
    360: {
        "cyls": 40,
        "heads": 2,
        "sectors_per_track": 9,
        "sector_bytes": 512,
        "reserved_tracks": 1,
        "block_bytes": 2048,
        "dir_entries": 64,
        "dir_blocks": 1,
        "dsm": 177,
        "ptr_bytes": 1,
    },
}


def _canonical_sha384(obj: Any) -> str:
    payload = json.dumps(obj, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha384(payload).hexdigest()


def assert_not_inside_git_repo(dst_path: pathlib.Path) -> None:
    """Refuse writing unpacked disk images inside any git working tree."""
    resolved = dst_path.resolve(strict=False)
    for parent in (resolved.parent, *resolved.parent.parents):
        if (parent / ".git").exists():
            raise ValueError(
                f"Refusing to write floppy/archive artifact inside git repository ({parent}): {dst_path}"
            )


def read_imd_tracks(imd_bytes: bytes) -> tuple[dict[tuple[int, int], tuple[int, dict[int, bytes]]], dict[str, Any]]:
    """Decode Dave Dunfield ImageDisk (`.IMD`) track records preserving physical sector IDs."""
    eof_idx = imd_bytes.find(b"\x1a")
    if eof_idx < 0:
        raise ValueError("Invalid IMD image: missing 0x1A header terminator")
    header = imd_bytes[:eof_idx].decode("ascii", errors="replace").strip()
    pos = eof_idx + 1

    tracks: dict[tuple[int, int], tuple[int, dict[int, bytes]]] = {}
    cyls: set[int] = set()
    heads: set[int] = set()
    nsecs: set[int] = set()
    ssizes: set[int] = set()
    modes: set[int] = set()

    while pos + 5 <= len(imd_bytes):
        mode, cyl, head_raw, nsec, scode = imd_bytes[pos : pos + 5]
        pos += 5
        has_cm = bool(head_raw & 0x80)
        has_hm = bool(head_raw & 0x40)
        head = head_raw & 0x3F
        if scode > 6:
            raise ValueError(f"Unsupported IMD sector size code {scode}")
        ssize = 128 << scode
        smap = list(imd_bytes[pos : pos + nsec])
        pos += nsec
        if has_cm:
            pos += nsec
        if has_hm:
            pos += nsec

        secs: dict[int, bytes] = {}
        for sid in smap:
            if pos >= len(imd_bytes):
                raise ValueError(f"Truncated IMD sector record at ({cyl},{head})")
            stype = imd_bytes[pos]
            pos += 1
            if stype == 0:
                secs[sid] = bytes([0xE5]) * ssize
            elif stype in (1, 3, 5, 7):
                if pos + ssize > len(imd_bytes):
                    raise ValueError(f"Truncated raw sector ({cyl},{head},{sid})")
                secs[sid] = imd_bytes[pos : pos + ssize]
                pos += ssize
            elif stype in (2, 4, 6, 8):
                if pos >= len(imd_bytes):
                    raise ValueError(f"Truncated RLE sector ({cyl},{head},{sid})")
                secs[sid] = bytes([imd_bytes[pos]]) * ssize
                pos += 1
            else:
                raise ValueError(f"Unknown IMD sector record type {stype}")
        tracks[(cyl, head)] = (ssize, secs)
        cyls.add(cyl)
        heads.add(head)
        nsecs.add(nsec)
        ssizes.add(ssize)
        modes.add(mode)

    if not tracks:
        raise ValueError("IMD image contained zero tracks")

    meta = {
        "header": header.replace("\r\n", " | ").replace("\n", " | "),
        "track_count": len(tracks),
        "cylinders": max(cyls) + 1,
        "heads": max(heads) + 1,
        "sectors_per_track": max(nsecs),
        "sector_bytes": max(ssizes),
        "modes": sorted(modes),
        "is_8inch_sssd": bool(
            len(tracks) == 77 and max(heads) == 0 and max(nsecs) == 26 and max(ssizes) == 128
        ),
    }
    return tracks, meta


def _split_cpm_name(name: str) -> tuple[bytes, bytes]:
    clean = name.strip().upper()
    if "." in clean:
        stem, ext = clean.split(".", 1)
    else:
        stem, ext = clean, ""
    return stem[:8].ljust(8).encode("ascii"), ext[:3].ljust(3).encode("ascii")


def make_synthetic_8inch_sssd_imd(
    files: Mapping[str, bytes],
    *,
    header_comment: str = "IMD 1.18: Clean-Room Synthetic 8-inch SSSD Test Disk",
) -> bytes:
    """Build a valid IBM 3740 8-inch SSSD (77x26x128B, skew=6) `.IMD` image in memory."""
    # Logical data area: tracks 2..76 = 75 tracks * 26 sectors = 1950 sectors = 243 blocks (1024B)
    logical_sectors: list[bytes] = [bytes([0xE5]) * 128 for _ in range(75 * 26)]
    dir_entries = bytearray([0xE5] * 2048)  # 64 entries x 32 bytes (blocks 0, 1)
    next_blk = 2
    dir_slot = 0

    for fname in sorted(files.keys()):
        payload = bytes(files[fname])
        stem_b, ext_b = _split_cpm_name(fname)
        # Pad payload to 128-byte CP/M records
        rec_count = max(1, (len(payload) + 127) // 128) if len(payload) > 0 else 0
        padded = payload.ljust(rec_count * 128, b"\x1a")
        blk_count = (rec_count + 7) // 8
        allocated: list[int] = []
        for _ in range(blk_count):
            if next_blk >= 243:
                raise ValueError("Synthetic 8-inch SSSD capacity exceeded (241 data blocks max)")
            allocated.append(next_blk)
            next_blk += 1

        # Write file records into allocated 1024-byte blocks (8 sectors/block)
        for bi, blk in enumerate(allocated):
            for s in range(8):
                rec_idx = bi * 8 + s
                if rec_idx < rec_count:
                    logical_sectors[blk * 8 + s] = padded[rec_idx * 128 : (rec_idx + 1) * 128]

        # Emit directory extent records (up to 16 blocks = 128 records per extent)
        ext_num = 0
        rem_recs = rec_count
        blk_pos = 0
        while True:
            if dir_slot >= 64:
                raise ValueError("Synthetic 8-inch SSSD directory full (64 entries max)")
            chunk_blks = allocated[blk_pos : blk_pos + 16]
            chunk_recs = min(128, rem_recs)
            ent = bytearray(32)
            ent[0] = 0  # user 0
            ent[1:9] = stem_b
            ent[9:12] = ext_b
            ent[12] = ext_num & 0x1F
            ent[14] = (ext_num >> 5) & 0x3F
            ent[15] = chunk_recs
            for j, blk_id in enumerate(chunk_blks):
                ent[16 + j] = blk_id
            dir_entries[dir_slot * 32 : (dir_slot + 1) * 32] = ent
            dir_slot += 1
            blk_pos += len(chunk_blks)
            rem_recs = max(0, rem_recs - chunk_recs)
            ext_num += 1
            if blk_pos >= len(allocated):
                break

    for s in range(16):
        logical_sectors[s] = bytes(dir_entries[s * 128 : (s + 1) * 128])

    out = bytearray(header_comment.encode("ascii") + b"\r\n\x1a")
    for cyl in range(77):
        # Mode 0 = 500 kbps FM (8-inch SSSD), head 0, 26 sectors, scode 0 (128B)
        out.extend([0, cyl, 0, 26, 0])
        out.extend(range(1, 27))
        phys_map: dict[int, bytes] = {}
        if cyl < 2:
            for sid in range(1, 27):
                phys_map[sid] = bytes([0xE5]) * 128
        else:
            base_lsec = (cyl - 2) * 26
            for lidx, phys_sid in enumerate(STANDARD_8INCH_SKEW6):
                phys_map[phys_sid] = logical_sectors[base_lsec + lidx]
        for sid in range(1, 27):
            sec = phys_map[sid]
            if len(set(sec)) == 1:
                out.extend([2, sec[0]])
            else:
                out.append(1)
                out.extend(sec)
    return bytes(out)


def extract_cpm86_8inch_files(imd_bytes: bytes) -> tuple[dict[str, bytes], dict[str, Any]]:
    """Extract all CP/M-86 files from a read-only 8-inch SSSD `.IMD` image in memory."""
    tracks, meta = read_imd_tracks(imd_bytes)
    if not meta["is_8inch_sssd"]:
        raise ValueError(f"Expected 8-inch SSSD (77x26x128B) IMD geometry, got {meta}")

    def lsec(n: int) -> bytes:
        tr = 2 + (n // 26)
        phys = STANDARD_8INCH_SKEW6[n % 26]
        return tracks[(tr, 0)][1][phys]

    dir_raw = b"".join(lsec(i) for i in range(16))
    extents_map: dict[str, list[tuple[int, int, list[int]]]] = {}
    dir_entries_used = 0
    for i in range(0, len(dir_raw), 32):
        ent = dir_raw[i : i + 32]
        user = ent[0]
        if user >= 32:
            continue
        dir_entries_used += 1
        fn = bytes(b & 0x7F for b in ent[1:9]).decode("ascii", errors="replace").strip()
        ext = bytes(b & 0x7F for b in ent[9:12]).decode("ascii", errors="replace").strip()
        name = f"{fn}.{ext}" if ext else fn
        ex = (ent[12] & 0x1F) + ((ent[14] & 0x3F) << 5)
        rc = ent[15]
        blks = [b for b in ent[16:32] if b != 0]
        extents_map.setdefault(name, []).append((ex, rc, blks))

    files: dict[str, bytes] = {}
    for name, exts in sorted(extents_map.items()):
        exts.sort(key=lambda t: t[0])
        out = bytearray()
        for _ex, rc, blks in exts:
            rem = rc
            for blk in blks:
                for s in range(8):
                    if rem <= 0:
                        break
                    out.extend(lsec(blk * 8 + s))
                    rem -= 1
        files[name] = bytes(out)

    meta["file_count"] = len(files)
    meta["dir_entries_used"] = dir_entries_used
    return files, meta


def parse_dri_cmd_header(blob: bytes) -> dict[str, Any]:
    """Decode a 128-byte Digital Research `.CMD`/`.CON`/`.RSP`/`.SYS` segment header."""
    if len(blob) < 128:
        raise ValueError(f"DRI CMD header requires >= 128 bytes, got {len(blob)}")
    hdr = blob[:128]
    groups: list[dict[str, Any]] = []
    expected_payload = 0
    for g in range(8):
        gtype, glen, gbase, gmin, gmax = struct.unpack_from("<BHHHH", hdr, g * 9)
        if gtype == 0:
            continue
        groups.append(
            {
                "index": g,
                "type_id": gtype,
                "type_name": DRI_SEG_TYPE_NAMES.get(gtype, f"TYPE_{gtype}"),
                "len_paras": glen,
                "len_bytes": glen * 16,
                "abs_seg": gbase,
                "min_bytes": gmin * 16,
                "max_bytes": gmax * 16,
            }
        )
        expected_payload += glen * 16
    return {
        "group_count": len(groups),
        "groups": groups,
        "expected_payload_bytes": expected_payload,
        "actual_file_bytes": len(blob),
        "payload_fits": (128 + expected_payload) <= len(blob),
        "program_flags_byte": hdr[0x7F],
    }


def parse_intel_hex86(hex_text: str) -> dict[str, Any]:
    """Pure-stdlib Intel 8086 / DRI `.H86` HEX decoder with strict per-line checksum validation."""
    records = 0
    seg_base = 0
    start_cs = 0
    start_ip = 0
    eof_seen = False
    mem: dict[int, int] = {}
    record_types: dict[str, int] = {}

    for lineno, raw in enumerate(hex_text.splitlines(), start=1):
        line = raw.strip()
        if not line or line == "\x1a":
            continue
        if not line.startswith(":"):
            raise ValueError(f"Line {lineno}: missing ':' Intel HEX prefix")
        raw_bytes = bytes.fromhex(line[1:])
        if len(raw_bytes) < 5:
            raise ValueError(f"Line {lineno}: truncated Intel HEX record")
        if (sum(raw_bytes) & 0xFF) != 0:
            raise ValueError(f"Line {lineno}: Intel HEX checksum mismatch")

        bc = raw_bytes[0]
        addr = (raw_bytes[1] << 8) | raw_bytes[2]
        rtype = raw_bytes[3]
        data = raw_bytes[4 : 4 + bc]
        if len(data) != bc:
            raise ValueError(f"Line {lineno}: byte count mismatch")

        rkey = f"0x{rtype:02x}"
        record_types[rkey] = record_types.get(rkey, 0) + 1
        records += 1

        if rtype in (0x00, 0x81, 0x82, 0x83, 0x84):
            # 0x00 standard data; 0x81..0x84 DRI ASM86 CODE/DATA/EXTRA/STACK records
            base = (seg_base << 4) + addr
            for i, b in enumerate(data):
                mem[base + i] = b
        elif rtype == 0x01:
            eof_seen = True
            break
        elif rtype == 0x02 and bc == 2:
            seg_base = (data[0] << 8) | data[1]
        elif rtype == 0x03 and bc == 4:
            start_cs = (data[0] << 8) | data[1]
            start_ip = (data[2] << 8) | data[3]

    if not eof_seen:
        raise ValueError("Intel HEX stream missing 0x01 EOF record")

    min_addr = min(mem.keys()) if mem else 0
    max_addr = max(mem.keys()) if mem else 0
    span = (max_addr - min_addr + 1) if mem else 0
    blob = bytearray(span)
    for addr_k, val in mem.items():
        blob[addr_k - min_addr] = val

    return {
        "records": records,
        "record_types": record_types,
        "min_addr": min_addr,
        "max_addr": max_addr,
        "byte_span": span,
        "start_cs": start_cs,
        "start_ip": start_ip,
        "image_bytes": bytes(blob),
        "image_sha256": hashlib.sha256(bytes(blob)).hexdigest(),
    }


def build_ephemeral_cpm86_pc_floppy(
    files: Mapping[str, bytes],
    dst_img: pathlib.Path,
    *,
    track0_bytes: bytes | None = None,
    capacity_kb: int = 160,
) -> dict[str, Any]:
    """Build a standard IBM PC 512B-sector CP/M-86 floppy image strictly outside git repos."""
    assert_not_inside_git_repo(dst_img)
    if capacity_kb not in PC_CPM86_FLOPPY_PROFILES:
        raise ValueError(f"Unsupported CP/M-86 PC floppy capacity: {capacity_kb} KiB")
    prof = PC_CPM86_FLOPPY_PROFILES[capacity_kb]
    total_tracks = prof["cyls"] * prof["heads"]
    track_bytes = prof["sectors_per_track"] * prof["sector_bytes"]
    total_bytes = total_tracks * track_bytes
    res_bytes = prof["reserved_tracks"] * track_bytes
    blk_bytes = prof["block_bytes"]
    dir_bytes = prof["dir_entries"] * 32
    max_blks = prof["dsm"] + 1

    img = bytearray([0xE5] * total_bytes)
    if track0_bytes is not None:
        if len(track0_bytes) > res_bytes:
            raise ValueError(f"Track 0 payload ({len(track0_bytes)} B) exceeds reserved area ({res_bytes} B)")
        img[: len(track0_bytes)] = track0_bytes

    dir_buf = bytearray([0xE5] * dir_bytes)
    next_blk = prof["dir_blocks"]
    dir_slot = 0
    recs_per_blk = blk_bytes // 128
    # Extent capacity: EXM=0 for 1K blocks (16K/extent = 128 recs), EXM=1 for 2K blocks (32K/extent = 256 recs)
    exm = 0 if blk_bytes == 1024 else 1

    written_files: list[dict[str, Any]] = []
    for fname in sorted(files.keys()):
        payload = bytes(files[fname])
        stem_b, ext_b = _split_cpm_name(fname)
        rec_count = (len(payload) + 127) // 128
        padded = payload.ljust(rec_count * 128, b"\x1a")
        blk_count = (rec_count + recs_per_blk - 1) // recs_per_blk if rec_count > 0 else 0
        allocated: list[int] = []
        for _ in range(blk_count):
            if next_blk >= max_blks:
                raise ValueError(
                    f"CP/M-86 {capacity_kb} KiB floppy out of space writing {fname} (max {max_blks} blocks)"
                )
            allocated.append(next_blk)
            next_blk += 1

        for bi, blk_id in enumerate(allocated):
            off = res_bytes + blk_id * blk_bytes
            chunk = padded[bi * blk_bytes : (bi + 1) * blk_bytes]
            img[off : off + len(chunk)] = chunk

        # Emit directory extents (16 8-bit block pointers per directory entry)
        ext_idx = 0
        blk_pos = 0
        rem_recs = rec_count
        while True:
            if dir_slot >= prof["dir_entries"]:
                raise ValueError(f"CP/M-86 directory full ({prof['dir_entries']} entries)")
            chunk_blks = allocated[blk_pos : blk_pos + 16]
            max_recs_entry = 128 * (exm + 1)
            entry_recs = min(max_recs_entry, rem_recs)
            if exm == 0:
                ex_low = ext_idx & 0x1F
                ex_high = (ext_idx >> 5) & 0x3F
                rc_byte = entry_recs
            else:
                # 2 KiB block extent spans 2 logical 16 KiB extents (0..256 recs)
                sub_ext = 1 if entry_recs > 128 else 0
                logical_ext = ext_idx * 2 + sub_ext
                ex_low = logical_ext & 0x1F
                ex_high = (logical_ext >> 5) & 0x3F
                rc_byte = entry_recs - 128 if entry_recs > 128 else entry_recs

            ent = bytearray(32)
            ent[0] = 0
            ent[1:9] = stem_b
            ent[9:12] = ext_b
            ent[12] = ex_low
            ent[14] = ex_high
            ent[15] = rc_byte
            for j, bid in enumerate(chunk_blks):
                ent[16 + j] = bid & 0xFF
            dir_buf[dir_slot * 32 : (dir_slot + 1) * 32] = ent
            dir_slot += 1
            blk_pos += len(chunk_blks)
            rem_recs = max(0, rem_recs - entry_recs)
            ext_idx += 1
            if blk_pos >= len(allocated):
                break

        written_files.append({"name": fname.upper(), "bytes": len(payload), "blocks": len(allocated)})

    img[res_bytes : res_bytes + dir_bytes] = dir_buf
    dst_img.parent.mkdir(parents=True, exist_ok=True)
    dst_img.write_bytes(bytes(img))
    return {
        "path": str(dst_img),
        "capacity_kb": capacity_kb,
        "total_bytes": total_bytes,
        "blocks_used": next_blk,
        "blocks_free": max_blks - next_blk,
        "file_count": len(written_files),
        "files": written_files,
        "sha256": hashlib.sha256(bytes(img)).hexdigest(),
    }


def read_cpm86_pc_floppy_files(raw_img: bytes, *, capacity_kb: int = 160) -> dict[str, bytes]:
    """Read back files from a standard IBM PC 512B-sector CP/M-86 raw floppy image."""
    if capacity_kb not in PC_CPM86_FLOPPY_PROFILES:
        raise ValueError(f"Unsupported capacity: {capacity_kb}")
    prof = PC_CPM86_FLOPPY_PROFILES[capacity_kb]
    res_bytes = prof["reserved_tracks"] * prof["sectors_per_track"] * prof["sector_bytes"]
    blk_bytes = prof["block_bytes"]
    dir_bytes = prof["dir_entries"] * 32
    exm = 0 if blk_bytes == 1024 else 1

    dir_raw = raw_img[res_bytes : res_bytes + dir_bytes]
    extents_map: dict[str, list[tuple[int, int, list[int]]]] = {}
    for i in range(0, len(dir_raw), 32):
        ent = dir_raw[i : i + 32]
        if ent[0] >= 32:
            continue
        fn = bytes(b & 0x7F for b in ent[1:9]).decode("ascii", errors="replace").strip()
        ext = bytes(b & 0x7F for b in ent[9:12]).decode("ascii", errors="replace").strip()
        name = f"{fn}.{ext}" if ext else fn
        ex = (ent[12] & 0x1F) + ((ent[14] & 0x3F) << 5)
        rc = ent[15]
        if exm == 1:
            entry_idx = ex // 2
            total_recs = (128 if (ex & 1) else 0) + rc
        else:
            entry_idx = ex
            total_recs = rc
        blks = [b for b in ent[16:32] if b != 0]
        extents_map.setdefault(name, []).append((entry_idx, total_recs, blks))

    out_files: dict[str, bytes] = {}
    for name, exts in sorted(extents_map.items()):
        exts.sort(key=lambda t: t[0])
        buf = bytearray()
        for _idx, recs, blks in exts:
            rem_bytes = recs * 128
            for blk_id in blks:
                if rem_bytes <= 0:
                    break
                off = res_bytes + blk_id * blk_bytes
                take = min(blk_bytes, rem_bytes)
                buf.extend(raw_img[off : off + take])
                rem_bytes -= take
        out_files[name] = bytes(buf)
    return out_files


def audit_ccpm20_8inch_distribution(
    archive_dir: str | pathlib.Path | None = None,
) -> dict[str, Any]:
    """Read-only forensic audit of the 3-disk Concurrent CP/M-86 2.0 8-inch SSSD distribution."""
    root = pathlib.Path(archive_dir) if archive_dir is not None else DEFAULT_CCPM20_8INCH_DIR
    if not root.is_dir():
        return {
            "contract": ARCHIVE_CONTRACT,
            "ok": False,
            "archive_dir": str(root),
            "error": "Archive directory not mounted",
            "constitutional": constitutional_metadata(),
        }

    disk_names = [
        "concurrent_cpm86_2.0_1.IMD",
        "concurrent_cpm86_2.0_2.IMD",
        "concurrent_cpm86_2.0_3.IMD",
    ]
    jpg_names = [
        "concurrent_cpm86_2.0_1.jpg",
        "concurrent_cpm86_2.0_2.jpg",
        "concurrent_cpm86_2.0_3.jpg",
    ]

    disks_report: list[dict[str, Any]] = []
    total_files = 0
    con_sysdat_sizes: dict[str, int] = {}
    genccpm_parsed: dict[str, Any] | None = None
    lbdos_hex_info: dict[str, Any] | None = None
    header_errors: list[str] = []

    for dname in disk_names:
        dpath = root / dname
        if not dpath.is_file():
            return {
                "contract": ARCHIVE_CONTRACT,
                "ok": False,
                "archive_dir": str(root),
                "error": f"Missing expected IMD disk: {dname}",
                "constitutional": constitutional_metadata(),
            }
        raw_imd = dpath.read_bytes()
        files, meta = extract_cpm86_8inch_files(raw_imd)
        total_files += len(files)

        file_entries: list[dict[str, Any]] = []
        for fname, blob in sorted(files.items()):
            entry: dict[str, Any] = {
                "name": fname,
                "bytes": len(blob),
                "sha256": hashlib.sha256(blob).hexdigest()[:24],
            }
            if fname.endswith((".CMD", ".CON", ".RSP")):
                hdr = parse_dri_cmd_header(blob)
                entry["dri_groups"] = [
                    {
                        "type": g["type_name"],
                        "len_bytes": g["len_bytes"],
                        "abs_seg": f"0x{g['abs_seg']:04x}",
                    }
                    for g in hdr["groups"]
                ]
                entry["payload_fits"] = hdr["payload_fits"]
                if not hdr["payload_fits"]:
                    header_errors.append(f"{dname}:{fname}:payload_overflow")
                if fname.endswith(".CON"):
                    for g in hdr["groups"]:
                        if g["type_name"] == "DATA":
                            con_sysdat_sizes[fname] = g["len_bytes"]
            elif fname == "GENCCPM.IN":
                genccpm_parsed = parse_genccpm_in(blob.split(b"\x1a")[0].decode("ascii", errors="replace"))
            elif fname == "LBDOS.H86":
                hx = parse_intel_hex86(blob.split(b"\x1a")[0].decode("ascii", errors="replace"))
                lbdos_hex_info = {
                    "records": hx["records"],
                    "record_types": hx["record_types"],
                    "min_addr": f"0x{hx['min_addr']:04x}",
                    "max_addr": f"0x{hx['max_addr']:04x}",
                    "byte_span": hx["byte_span"],
                    "image_sha256": hx["image_sha256"][:24],
                }
            file_entries.append(entry)

        disks_report.append(
            {
                "disk": dname,
                "imd_bytes": len(raw_imd),
                "imd_sha256": hashlib.sha256(raw_imd).hexdigest()[:24],
                "geometry": {
                    "tracks": meta["track_count"],
                    "sectors_per_track": meta["sectors_per_track"],
                    "sector_bytes": meta["sector_bytes"],
                    "is_8inch_sssd": meta["is_8inch_sssd"],
                },
                "file_count": len(files),
                "files": file_entries,
            }
        )

    scans_present = [
        {"file": j, "bytes": (root / j).stat().st_size}
        for j in jpg_names
        if (root / j).is_file()
    ]
    sysdat_uniform_3072 = (
        len(con_sysdat_sizes) == 6 and all(sz == 3072 for sz in con_sysdat_sizes.values())
    )
    ok = bool(
        len(disks_report) == 3
        and total_files == 44
        and len(header_errors) == 0
        and sysdat_uniform_3072
        and genccpm_parsed is not None
        and lbdos_hex_info is not None
    )

    report: dict[str, Any] = {
        "contract": ARCHIVE_CONTRACT,
        "ok": ok,
        "archive_dir": str(root),
        "total_files": total_files,
        "label_scans": scans_present,
        "con_sysdat_bytes": con_sysdat_sizes,
        "sysdat_uniform_3072": sysdat_uniform_3072,
        "genccpm_in": genccpm_parsed,
        "lbdos_h86": lbdos_hex_info,
        "header_errors": header_errors,
        "disks": disks_report,
        "constitutional": constitutional_metadata(),
    }
    report["receipt_sha384"] = _canonical_sha384(report)
    return report
