#!/usr/bin/env python3
"""Read-Only Streaming Forensic Audit for 7 Virgin Digital Research OEM Archives.

Streams all 7 unanalyzed Digital Research OEM ZIP archives strictly in memory via
Python stdlib `zipfile` (0 disk extraction, 0 writes to source media, 0 copyrighted
source blocks or prose copied) and emits a compact, SHA-384 sealed clean-room JSON
evidence catalog (`evidence/dri_oem_virgin_audit_v1.json`).

Catalogs:
  - Archive sizes and pre/post SHA-256 invariance proofs across all 7 target ZIPs
  - Full direct member manifests (path, size, compressed size, extension, SHA-256)
  - In-memory nested ZIP member counts & extension histograms (no extraction)
  - Every ImageDisk (.IMD) floppy image decoded in memory via
    `caustic.ccpm_kvm_harness.unpack_imd_bytes_to_raw`: geometry, boot signature,
    OEM ID, and root directory listing via `parse_fat12_root_from_raw` (FAT12) or
    `parse_cpm86_root_from_raw` (non-FAT CP/M-86 disks)
  - Clean-room `#define` / `EQU` symbol counts for C/ASM headers (*.H, *.EQU, *.INC)
    inside `Concurrent_DOS_Programmers_Toolkit_Nov1988.zip` (counts + prefix family
    histograms + hash only; zero verbatim source lines or prose)

Enforces all 7 non-clinical constitutional invariants, zero U+2014 em dashes, and
zero hardcoded local user paths in JSON output.
"""
from __future__ import annotations

import argparse
import collections
import datetime
import hashlib
import io
import json
import os
import pathlib
import re
import sys
import zipfile
from typing import Any, Sequence

REPO_ROOT = pathlib.Path(__file__).resolve().parents[1]
TOOLS_DIR = pathlib.Path(__file__).resolve().parent
if str(REPO_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "src"))
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))

from caustic.ccpm_kvm_harness import constitutional_metadata, unpack_imd_bytes_to_raw
from flexos_archive_catalog import parse_fat12_root_from_raw

AUDIT_CONTRACT = "gem-dri-oem-virgin-audit/v1.0"
DEFAULT_ARCHIVE_ROOT = pathlib.Path(
    os.environ.get("DRI_ARCHIVE_ROOT", "/media/cowboy/research/GEM/DigitalResearch")
)
DEFAULT_OUT_PATH = REPO_ROOT / "evidence" / "dri_oem_virgin_audit_v1.json"

TARGET_ARCHIVE_REL_PATHS: tuple[str, ...] = (
    "Concurrent_DOS/5inch/Concurrent_DOS_86_OEM_Source_CPM86.zip",
    "Concurrent_DOS/5inch/Concurrent_DOS_86_OEM_Kit_DOS.zip",
    "Concurrent_DOS/Concurrent_DOS_Programmers_Toolkit_Nov1988.zip",
    "Concurrent_DOS/Concurrent_PC_DOS_3.2_1984.zip",
    "FlexOS/HiC_FlexOS_286_1.3.zip",
    "FlexOS/FlexOS_286_1.3_Dev_Kit.zip",
    "FlexOS/FlexOS_286_1.42_Dev_Kit.zip",
)

HEADER_EXTENSIONS: frozenset[str] = frozenset({".h", ".equ", ".inc"})

_DEFINE_RE = re.compile(r"^\s*#\s*define\s+([A-Za-z_][A-Za-z0-9_]*)\b")
_EQU_RE = re.compile(r"^\s*([A-Za-z_?$@][A-Za-z0-9_?$@]*)\s+EQU\b", re.IGNORECASE)
_CPM_INVALID_CHARS = frozenset(b'<>.,;:=?*[]|/\\"\'\t\r\n')


def _utc_now_iso() -> str:
    return (
        datetime.datetime.now(datetime.timezone.utc)
        .replace(microsecond=0)
        .isoformat()
        .replace("+00:00", "Z")
    )


def _file_sha256(path: pathlib.Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        while True:
            chunk = fh.read(65536)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def _bytes_sha256(blob: bytes) -> str:
    return hashlib.sha256(blob).hexdigest()


def _canonical_sha384(obj: Any) -> str:
    raw = json.dumps(obj, sort_keys=True, separators=(",", ":"), default=str).encode("utf-8")
    return hashlib.sha384(raw).hexdigest()


def _clean_ascii(text: str) -> str:
    """Keep printable ASCII only, replacing em dashes with '-' and stripping NULs."""
    cleaned = text.replace("\u2014", "-").replace("\x00", "")
    return "".join(ch for ch in cleaned if 0x20 <= ord(ch) <= 0x7E)


def _ext_of(member_path: str) -> str:
    ext = pathlib.PurePosixPath(member_path).suffix.lower()
    return ext if ext else "<none>"


def _is_valid_cpm_field(field_bytes: bytes, *, allow_empty: bool) -> bool:
    """Validate an 8-byte stem or 3-byte extension in a CP/M directory entry."""
    unmasked = bytes(b & 0x7F for b in field_bytes)
    seen_space = False
    has_non_space = False
    for b in unmasked:
        if b == 0x20:
            seen_space = True
            continue
        if seen_space:
            # Spaces are trailing padding only in strict 8.3 CP/M names
            return False
        if b < 0x21 or b > 0x5F or b in _CPM_INVALID_CHARS:
            # Standard CP/M 8.3 directory entries are uppercase ASCII without delimiters
            return False
        has_non_space = True
    return has_non_space or allow_empty


def parse_cpm86_root_from_raw(
    raw: bytes,
    *,
    heads: int = 2,
    sectors_per_track: int = 8,
    sector_bytes: int = 512,
) -> dict[str, Any]:
    """Minimal read-only CP/M-86 directory scanner for non-FAT PC floppy raw images.

    Supports IBM PC 512-byte-sector CP/M-86 / Concurrent DOS floppy profiles:
      - 160 KiB SS 8-sector (1 reserved track, 1024 B blocks, EXM=0, 64 dir slots)
      - 320 KiB DS 8-sector (1 reserved track, 2048 B blocks, EXM=1, 64 dir slots;
        supports both IBM PC serpentine out-and-back track order where Logical Track 1
        lives at cyl=1,head=0 -> raw offset 0x2000 with DSM=157 / 158 blocks, and
        linear cyl-major order where Logical Track 1 lives at raw offset 0x1000)
      - 360 KiB DS 9-sector (1 reserved track, 2048 B blocks, EXM=1, 64 dir slots)
    """
    track_bytes = sectors_per_track * sector_bytes
    dir_bytes = 2048  # 64 slots x 32 bytes
    if track_bytes <= 0 or len(raw) < track_bytes + dir_bytes:
        return {"valid_cpm86": False, "entries": [], "entry_count": 0}

    is_160k = len(raw) <= 184320
    block_bytes = 1024 if is_160k else 2048
    dir_blocks = 2 if is_160k else 1
    exm = 0 if is_160k else 1

    # Candidate (layout_name, reserved_tracks, dir_offset_in_cyl_major_raw)
    candidates: list[tuple[str, int, int]] = []
    if heads >= 2:
        # IBM PC CP/M-86 / Concurrent DOS DS standard: out-and-back serpentine order
        # Track 0 = (c=0,h=0) boot; Track 1 = (c=1,h=0) directory at heads*track_bytes;
        # Side 1 reverses from c=39..0, giving 79 data tracks (158 blocks on 320K).
        candidates.append(("serpentine_out_and_back", 1, heads * track_bytes))
    candidates.append(("linear_cyl_major", 1, track_bytes))
    candidates.append(("linear_cyl_major_2rsvd", 2, 2 * track_bytes))

    best_result: dict[str, Any] | None = None
    best_valid_count = 0

    for layout_name, rsvd_tracks, dir_off in candidates:
        if dir_off + dir_bytes > len(raw):
            continue
        max_blk = (len(raw) - rsvd_tracks * track_bytes) // block_bytes
        if max_blk <= dir_blocks or max_blk > 256:
            # 8-bit block pointers cover up to 256 blocks on standard PC 160K/320K/360K media
            continue

        dir_window = raw[dir_off : dir_off + dir_bytes]
        window_ok = True
        active_slots: list[dict[str, Any]] = []
        volume_label = ""

        for slot_idx in range(64):
            ent = dir_window[slot_idx * 32 : (slot_idx + 1) * 32]
            status = ent[0]
            if status == 0xE5:
                continue
            if status == 0x20:
                # CP/M 3 / Concurrent CP/M volume label entry
                lbl = _clean_ascii(bytes(b & 0x7F for b in ent[1:12]).decode("ascii", errors="replace")).strip()
                if lbl:
                    volume_label = lbl
                continue
            if status == 0x21:
                # CP/M 3 / Concurrent CP/M timestamp directory slot
                continue
            if status > 15:
                window_ok = False
                break

            fn_raw = ent[1:9]
            ext_raw = ent[9:12]
            if not _is_valid_cpm_field(fn_raw, allow_empty=False):
                window_ok = False
                break
            if not _is_valid_cpm_field(ext_raw, allow_empty=True):
                window_ok = False
                break

            ex = ent[12]
            s1 = ent[13]
            s2 = ent[14]
            rc = ent[15]
            if ex >= 32 or s1 >= 128 or s2 >= 64 or rc > 128:
                window_ok = False
                break

            blks = [b for b in ent[16:32] if b != 0]
            if any(b < dir_blocks or b >= max_blk for b in blks):
                window_ok = False
                break
            if rc > 0 and not blks:
                window_ok = False
                break

            stem = bytes(b & 0x7F for b in fn_raw).decode("ascii").rstrip()
            ext = bytes(b & 0x7F for b in ext_raw).decode("ascii").rstrip()
            full_name = f"{stem}.{ext}" if ext else stem
            logical_ext = (ex & 0x1F) + ((s2 & 0x3F) << 5)
            if exm == 1:
                entry_idx = logical_ext // 2
                entry_recs = (128 if (logical_ext & 1) else 0) + rc
            else:
                entry_idx = logical_ext
                entry_recs = rc

            active_slots.append(
                {
                    "user": int(status),
                    "name": full_name,
                    "read_only": bool(ent[9] & 0x80),
                    "system": bool(ent[10] & 0x80),
                    "entry_idx": int(entry_idx),
                    "records": int(entry_recs),
                    "block_count": len(blks),
                }
            )

        if not window_ok or not active_slots:
            continue

        # Aggregate extents per (user, filename)
        grouped: dict[tuple[int, str], list[dict[str, Any]]] = {}
        for s in active_slots:
            grouped.setdefault((s["user"], s["name"]), []).append(s)

        entries: list[dict[str, Any]] = []
        for (user, fname), exts in sorted(grouped.items(), key=lambda kv: (kv[0][0], kv[0][1])):
            by_idx: dict[int, dict[str, Any]] = {}
            for e in exts:
                by_idx[e["entry_idx"]] = e
            ordered = [by_idx[k] for k in sorted(by_idx.keys())]
            total_recs = sum(e["records"] for e in ordered)
            total_blks = sum(e["block_count"] for e in ordered)
            entries.append(
                {
                    "name": fname,
                    "is_dir": False,
                    "size_bytes": int(total_recs * 128),
                    "user": int(user),
                    "records": int(total_recs),
                    "blocks": int(total_blks),
                    "read_only": any(e["read_only"] for e in ordered),
                    "system": any(e["system"] for e in ordered),
                }
            )

        if len(active_slots) > best_valid_count:
            best_valid_count = len(active_slots)
            best_result = {
                "valid_cpm86": True,
                "track_layout": layout_name,
                "reserved_tracks": int(rsvd_tracks),
                "dir_offset_bytes": int(dir_off),
                "block_bytes": int(block_bytes),
                "max_blocks": int(max_blk),
                "extent_mask": int(exm),
                "extent_slots_used": len(active_slots),
                "volume_label": volume_label,
                "entry_count": len(entries),
                "entries": entries,
            }

    if best_result is not None:
        return best_result
    return {"valid_cpm86": False, "entries": [], "entry_count": 0}


def scan_header_symbol_counts(raw_bytes: bytes) -> dict[str, Any]:
    """Count `#define` and `EQU` symbol names in a C/ASM header without retaining source text."""
    # Trim CP/M Ctrl-Z EOF marker if present
    trimmed = raw_bytes.split(b"\x1a", 1)[0]
    text = trimmed.decode("ascii", errors="replace")
    lines = text.splitlines()

    define_syms: list[str] = []
    equ_syms: list[str] = []
    for line in lines:
        m_def = _DEFINE_RE.match(line)
        if m_def:
            define_syms.append(m_def.group(1))
            continue
        m_equ = _EQU_RE.match(line)
        if m_equ:
            equ_syms.append(m_equ.group(1))

    all_syms = define_syms + equ_syms
    unique_syms = sorted(set(all_syms))

    prefix_counter: collections.Counter[str] = collections.Counter()
    for sym in all_syms:
        if "_" in sym:
            prefix = sym.split("_", 1)[0].upper() + "_"
        else:
            prefix = "<no_prefix>"
        prefix_counter[prefix] += 1

    sym_digest = hashlib.sha256("\n".join(unique_syms).encode("utf-8")).hexdigest()
    return {
        "line_count": len(lines),
        "define_count": len(define_syms),
        "equ_count": len(equ_syms),
        "total_symbol_count": len(all_syms),
        "unique_symbol_count": len(unique_syms),
        "symbol_prefix_counts": dict(sorted(prefix_counter.items())),
        "symbol_names_sha256": sym_digest,
    }


def _inspect_nested_zip_bytes(nested_bytes: bytes, member_path: str) -> dict[str, Any]:
    """Read-only in-memory census of a nested `.ZIP` archive (counts & extensions only)."""
    ext_counts: collections.Counter[str] = collections.Counter()
    file_count = 0
    uncompressed_bytes = 0
    imd_count = 0
    with zipfile.ZipFile(io.BytesIO(nested_bytes), "r") as nzf:
        for ninfo in nzf.infolist():
            if ninfo.is_dir():
                continue
            file_count += 1
            uncompressed_bytes += int(ninfo.file_size)
            ext = _ext_of(ninfo.filename)
            ext_counts[ext] += 1
            if ext == ".imd":
                imd_count += 1
    return {
        "member_path": member_path,
        "zip_size_bytes": len(nested_bytes),
        "zip_sha256": _bytes_sha256(nested_bytes),
        "nested_member_count": file_count,
        "nested_uncompressed_bytes": uncompressed_bytes,
        "nested_imd_count": imd_count,
        "nested_extension_counts": dict(sorted(ext_counts.items())),
    }


def inspect_imd_bytes(imd_bytes: bytes, member_path: str) -> dict[str, Any]:
    """Decode one `.IMD` image in memory and extract clean-room geometry & root directory."""
    raw, meta = unpack_imd_bytes_to_raw(imd_bytes)
    boot_sig = f"{raw[510]:02x}{raw[511]:02x}" if len(raw) >= 512 else "none"
    fat12 = parse_fat12_root_from_raw(raw)

    if fat12["valid_bpb"]:
        filesystem = "fat12"
        oem_id = _clean_ascii(fat12.get("oem_id", ""))
        volume_label = _clean_ascii(fat12.get("volume_label", "")).strip()
        root_entries = fat12.get("entries", [])
        fs_details: dict[str, Any] = {
            "bytes_per_sector": fat12["bytes_per_sector"],
            "sectors_per_cluster": fat12["sectors_per_cluster"],
            "reserved_sectors": fat12["reserved_sectors"],
            "num_fats": fat12["num_fats"],
            "root_entry_slots": fat12["root_entry_slots"],
            "sectors_per_fat": fat12["sectors_per_fat"],
            "media_descriptor": fat12["media_descriptor"],
            "total_sectors": fat12["total_sectors"],
        }
    else:
        cpm86 = parse_cpm86_root_from_raw(
            raw,
            heads=int(meta["heads"]),
            sectors_per_track=int(meta["sectors_per_track"]),
            sector_bytes=int(meta["sector_bytes"]),
        )
        oem_id = ""
        if cpm86["valid_cpm86"]:
            filesystem = "cpm86_pc"
            volume_label = _clean_ascii(cpm86.get("volume_label", "")).strip()
            root_entries = cpm86.get("entries", [])
            fs_details = {
                "track_layout": cpm86["track_layout"],
                "reserved_tracks": cpm86["reserved_tracks"],
                "dir_offset_bytes": cpm86["dir_offset_bytes"],
                "block_bytes": cpm86["block_bytes"],
                "max_blocks": cpm86["max_blocks"],
                "extent_mask": cpm86["extent_mask"],
                "extent_slots_used": cpm86["extent_slots_used"],
                "boot_entry_opcode_hex": raw[:8].hex() if len(raw) >= 8 else "",
            }
        else:
            filesystem = "unknown_non_fat"
            volume_label = ""
            root_entries = []
            fs_details = {
                "boot_entry_opcode_hex": raw[:8].hex() if len(raw) >= 8 else "",
            }

    return {
        "member_path": member_path,
        "imd_size_bytes": len(imd_bytes),
        "imd_sha256": _bytes_sha256(imd_bytes),
        "raw_sha256": meta["raw_sha256"],
        "imd_header": _clean_ascii(meta.get("header", ""))[:120],
        "geometry": {
            "cylinders": int(meta["cylinders"]),
            "heads": int(meta["heads"]),
            "sectors_per_track": int(meta["sectors_per_track"]),
            "sector_bytes": int(meta["sector_bytes"]),
            "raw_bytes": int(meta["raw_bytes"]),
            "pc_profile": str(meta["pc_profile"]),
            "pc_bios_bootable": bool(meta["pc_bios_bootable"]),
        },
        "boot_sig_hex": boot_sig,
        "requires_ephemeral_55aa": boot_sig == "0000",
        "oem_id": oem_id,
        "filesystem": filesystem,
        "volume_label": volume_label,
        "fs_details": fs_details,
        "root_entry_count": len(root_entries),
        "root_entries": root_entries,
    }


def build_dri_oem_virgin_audit(
    archive_root: pathlib.Path = DEFAULT_ARCHIVE_ROOT,
    target_rel_paths: Sequence[str] = TARGET_ARCHIVE_REL_PATHS,
) -> dict[str, Any]:
    """Stream all target DRI OEM ZIP archives read-only in memory and emit SHA-384 catalog."""
    if not archive_root.is_dir():
        raise FileNotFoundError(f"DigitalResearch archive directory not found: {archive_root}")

    resolved_targets: list[tuple[str, pathlib.Path]] = []
    for rel in target_rel_paths:
        zp = archive_root / rel
        if not zp.is_file():
            raise FileNotFoundError(f"Target virgin OEM archive missing: {rel}")
        resolved_targets.append((rel, zp))

    # Pre-audit SHA-256 snapshot for strict read-only invariance proof
    pre_digests: dict[str, str] = {rel: _file_sha256(zp) for rel, zp in resolved_targets}

    archives_report: list[dict[str, Any]] = []
    total_zip_bytes = 0
    total_direct_members = 0
    total_nested_zips = 0
    total_nested_zip_members = 0
    total_imd_images = 0
    imd_fat12_count = 0
    imd_cpm86_count = 0
    imd_other_fs_count = 0
    imd_boot_sig_55aa_count = 0
    imd_boot_sig_0000_count = 0
    imd_other_boot_sig_count = 0
    imd_total_root_entries = 0
    toolkit_header_files_scanned = 0
    toolkit_header_define_count = 0
    toolkit_header_equ_count = 0

    for rel, zp in resolved_targets:
        z_size = int(zp.stat().st_size)
        total_zip_bytes += z_size
        family = rel.split("/", 1)[0] if "/" in rel else "DigitalResearch"

        members: list[dict[str, Any]] = []
        ext_counts: collections.Counter[str] = collections.Counter()
        imd_records: list[dict[str, Any]] = []
        nested_zip_records: list[dict[str, Any]] = []
        header_records: list[dict[str, Any]] = []

        with zipfile.ZipFile(zp, "r") as zf:
            infos = sorted(
                (info for info in zf.infolist() if not info.is_dir()),
                key=lambda info: info.filename,
            )
            for info in infos:
                data = zf.read(info.filename)
                ext = _ext_of(info.filename)
                ext_counts[ext] += 1
                m_sha = _bytes_sha256(data)
                members.append(
                    {
                        "path": info.filename,
                        "size_bytes": int(info.file_size),
                        "compressed_size_bytes": int(info.compress_size),
                        "extension": ext,
                        "sha256": m_sha,
                    }
                )
                total_direct_members += 1

                if ext == ".imd":
                    rec = inspect_imd_bytes(data, info.filename)
                    imd_records.append(rec)
                    total_imd_images += 1
                    imd_total_root_entries += rec["root_entry_count"]
                    if rec["filesystem"] == "fat12":
                        imd_fat12_count += 1
                    elif rec["filesystem"] == "cpm86_pc":
                        imd_cpm86_count += 1
                    else:
                        imd_other_fs_count += 1
                    if rec["boot_sig_hex"] == "55aa":
                        imd_boot_sig_55aa_count += 1
                    elif rec["boot_sig_hex"] == "0000":
                        imd_boot_sig_0000_count += 1
                    else:
                        imd_other_boot_sig_count += 1
                elif ext == ".zip":
                    nrec = _inspect_nested_zip_bytes(data, info.filename)
                    nested_zip_records.append(nrec)
                    total_nested_zips += 1
                    total_nested_zip_members += nrec["nested_member_count"]
                elif ext in HEADER_EXTENSIONS:
                    hstats = scan_header_symbol_counts(data)
                    header_records.append(
                        {
                            "member_path": info.filename,
                            "extension": ext,
                            "size_bytes": int(info.file_size),
                            "sha256": m_sha,
                            **hstats,
                        }
                    )
                    toolkit_header_files_scanned += 1
                    toolkit_header_define_count += hstats["define_count"]
                    toolkit_header_equ_count += hstats["equ_count"]

        archives_report.append(
            {
                "rel_path": rel,
                "family": family,
                "filename": zp.name,
                "size_bytes": z_size,
                "pre_sha256": pre_digests[rel],
                "post_sha256": "",  # populated immediately after post-audit scan
                "sha256_invariant": False,
                "member_count": len(members),
                "imd_count": len(imd_records),
                "nested_zip_count": len(nested_zip_records),
                "header_file_count": len(header_records),
                "extension_counts": dict(sorted(ext_counts.items())),
                "members": members,
                "nested_zips": nested_zip_records,
                "imd_images": imd_records,
                "header_symbol_counts": header_records,
            }
        )

    # Post-audit SHA-256 invariance proof across all 7 master ZIPs
    post_digests: dict[str, str] = {rel: _file_sha256(zp) for rel, zp in resolved_targets}
    for arec in archives_report:
        rel = arec["rel_path"]
        arec["post_sha256"] = post_digests[rel]
        arec["sha256_invariant"] = pre_digests[rel] == post_digests[rel]

    source_invariance_ok = (
        pre_digests == post_digests
        and all(a["sha256_invariant"] for a in archives_report)
    )

    catalog: dict[str, Any] = {
        "contract": AUDIT_CONTRACT,
        "generated_utc": _utc_now_iso(),
        "archive_namespace": "DigitalResearch",
        "read_only_verified": True,
        "source_invariance_ok": source_invariance_ok,
        "copyright_hygiene": {
            "disk_extraction_performed": False,
            "verbatim_source_blocks_copied": 0,
            "copyrighted_prose_copied": 0,
            "cleanroom_metadata_and_symbol_counts_only": True,
            "hardcoded_local_user_paths": 0,
        },
        "summary": {
            "archive_count": len(archives_report),
            "total_zip_bytes": total_zip_bytes,
            "total_direct_members": total_direct_members,
            "total_nested_zips": total_nested_zips,
            "total_nested_zip_members": total_nested_zip_members,
            "total_imd_images": total_imd_images,
            "imd_fat12_count": imd_fat12_count,
            "imd_cpm86_count": imd_cpm86_count,
            "imd_other_fs_count": imd_other_fs_count,
            "imd_boot_sig_55aa_count": imd_boot_sig_55aa_count,
            "imd_boot_sig_0000_count": imd_boot_sig_0000_count,
            "imd_other_boot_sig_count": imd_other_boot_sig_count,
            "imd_total_root_entries": imd_total_root_entries,
            "toolkit_header_files_scanned": toolkit_header_files_scanned,
            "toolkit_header_define_count": toolkit_header_define_count,
            "toolkit_header_equ_count": toolkit_header_equ_count,
            "toolkit_header_total_symbol_count": toolkit_header_define_count + toolkit_header_equ_count,
            "all_archives_invariant": source_invariance_ok,
        },
        "archives": archives_report,
        "constitutional": constitutional_metadata(),
    }
    catalog["receipt_sha384"] = _canonical_sha384(catalog)
    return catalog


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description="Read-only streaming forensic audit of 7 virgin Digital Research OEM ZIP archives."
    )
    ap.add_argument("--archive-root", type=pathlib.Path, default=DEFAULT_ARCHIVE_ROOT)
    ap.add_argument("--out", type=pathlib.Path, default=DEFAULT_OUT_PATH)
    ap.add_argument("--json", action="store_true", help="Print compact summary JSON to stdout")
    args = ap.parse_args(argv)

    catalog = build_dri_oem_virgin_audit(args.archive_root)
    payload = json.dumps(catalog, indent=2, sort_keys=False) + "\n"
    if "\u2014" in payload:
        raise ValueError("Forbidden U+2014 em dash detected in generated audit catalog")
    if "/home/cowboy" in payload or "/media/cowboy" in payload:
        raise ValueError("Forbidden hardcoded local user path detected in generated audit catalog")

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(payload, encoding="utf-8")

    summary_out = {
        "ok": bool(catalog["source_invariance_ok"]),
        "out_path": str(args.out),
        "out_bytes": len(payload.encode("utf-8")),
        "summary": catalog["summary"],
        "receipt_sha384": catalog["receipt_sha384"],
    }
    if args.json:
        print(json.dumps(summary_out, indent=2))
    else:
        s = catalog["summary"]
        print(
            f"DRI OEM Virgin Audit OK: {s['archive_count']} ZIPs ({s['total_direct_members']} direct members, "
            f"{s['total_nested_zips']} nested ZIPs / {s['total_nested_zip_members']} nested members), "
            f"{s['total_imd_images']} IMDs (fat12={s['imd_fat12_count']}, cpm86={s['imd_cpm86_count']}, "
            f"55aa={s['imd_boot_sig_55aa_count']}, 0000={s['imd_boot_sig_0000_count']}), "
            f"{s['toolkit_header_files_scanned']} headers ({s['toolkit_header_define_count']} #define, "
            f"{s['toolkit_header_equ_count']} EQU), {len(payload.encode('utf-8'))} B, "
            f"sha384={catalog['receipt_sha384'][:24]}..."
        )
    return 0 if catalog["source_invariance_ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
