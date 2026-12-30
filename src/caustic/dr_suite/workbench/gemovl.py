#!/usr/bin/env python3
"""Static Phoenix Plink86 / Plink86-Plus overlay splitter and CodeView NB00 inspector.

Parses the Plink86 overlay manager control block referenced by the entry prologue
(cli; mov di,es; mov si,ss; mov cx,sp; mov dx,<ctl_seg>; mov es,dx) across
overlay-linked Digital Research GEM .APP binaries, splits out the root image
and every individual overlay code/data segment (plus per-overlay relocation
tables), and emits overlay-map.json.

Also detects trailing Microsoft CodeView NB00/NB02 debug symbol overlays (such
as toolkit/bindings/instlib.app).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import struct
from pathlib import Path

PLINK_PROLOGUE = b"\xfa\x8c\xc7\x8c\xd6\x8b\xcc\xba"


def _cstr(buf: bytes, off: int, maxlen: int = 64) -> str:
    if off < 0 or off >= len(buf):
        return ""
    end = buf.find(b"\x00", off, min(len(buf), off + maxlen))
    if end == -1:
        end = min(len(buf), off + maxlen)
    return buf[off:end].decode("ascii", "replace")


def parse_plink86(data: bytes) -> dict | None:
    if len(data) < 0x40 or data[:2] != b"MZ":
        return None
    (cblp, cp, crlc, cparhdr, minalloc, maxalloc, ss, sp, csum,
     ip, cs_reg, lfarlc, ovno) = struct.unpack_from("<13H", data, 2)
    hdr = cparhdr * 16
    img_end = cp * 512 - (512 - cblp if cblp else 0)
    if len(data) <= img_end:
        return None
    ep = hdr + (cs_reg << 4) + ip
    if data[ep:ep + 8] != PLINK_PROLOGUE:
        return None

    ctl_seg = struct.unpack_from("<H", data, ep + 8)[0]
    ctl_off = hdr + (ctl_seg << 4)
    if ctl_off + 24 > len(data):
        return None

    w0, w1, w2 = struct.unpack_from("<3H", data, ctl_off)
    # Plink86 v1 header = 4 bytes: (ovl_mgr_seg, max_end_seg)
    # Plink86-Plus header = 6 bytes: (ovl_mgr_seg, 0x0000, max_end_seg)
    if w1 == 0x0000 and w2 > w0:
        variant = "Plink86-Plus"
        hdr_len = 6
        max_end_seg = w2
    else:
        variant = "Plink86"
        hdr_len = 4
        max_end_seg = w1

    entries = []
    pos = ctl_off + hdr_len
    idx = 0
    while pos + 2 <= len(data):
        first_word = struct.unpack_from("<H", data, pos)[0]
        if first_word == 0xFFFF:
            break
        if pos + 16 > len(data):
            break
        (flags_parent, reloc_count, load_start, load_end,
         fname_off, file_para_lo, file_para_hi, para_len) = struct.unpack_from("<8H", data, pos)
        file_para = file_para_lo | (file_para_hi << 16)
        file_off = file_para << 4
        byte_len = para_len << 4
        reloc_bytes = reloc_count * 4
        # Plink86 stores per-overlay relocation table right before the segment payload
        # when file_off points to the relocation table (or payload starts at file_off + reloc_paras*16).
        # Verify whether load_end - load_start == para_len:
        expected_paras = (load_end - load_start) & 0xFFFF
        fname = _cstr(data, ctl_off + fname_off)
        # Check if payload + relocs fits inside file
        reloc_off = file_off
        payload_off = file_off
        # Determine if relocations precede payload (Plink86-Plus / Plink86 with reloc_count > 0)
        if reloc_count > 0 and file_off + byte_len <= len(data):
            # In Plink86, relocations sit in the first reloc_count*4 bytes at file_off,
            # followed by the para_len*16 payload (next entry starts at ceil((file_off + reloc_bytes)/16) + para_len).
            reloc_padded = ((reloc_bytes + 15) // 16) * 16
            if file_off + reloc_padded + byte_len <= len(data):
                payload_off = file_off + reloc_padded
        entries.append({
            "index": idx,
            "flags_parent": flags_parent,
            "resident_flag": bool(flags_parent & 0x4000),
            "parent_area": flags_parent & 0x3FFF,
            "reloc_count": reloc_count,
            "load_start_seg": load_start,
            "load_end_seg": load_end,
            "para_len": para_len,
            "para_len_matches_span": (expected_paras == para_len),
            "byte_len": byte_len,
            "fname_off": fname_off,
            "overlay_file": fname,
            "file_para": file_para,
            "file_off": file_off,
            "reloc_off": reloc_off if reloc_count > 0 else None,
            "payload_off": payload_off,
        })
        pos += 16
        idx += 1

    # Count Plink86 call thunks following the filename block (9a <off16> <mgr_seg16>)
    thunk_pat = b"\x9a" + struct.pack("<H", ip - 0x2a if variant == "Plink86" else 0)
    # Better: count `9a ?? ?? <mgr_seg_lo> <mgr_seg_hi>` between pos and img_end
    mgr_lo = w0 & 0xFF
    mgr_hi = (w0 >> 8) & 0xFF
    thunk_count = 0
    scan = data[pos:img_end]
    for i in range(len(scan) - 5):
        if scan[i] == 0x9A and scan[i + 3] == mgr_lo and scan[i + 4] == mgr_hi:
            thunk_count += 1

    return {
        "kind": variant,
        "file_size": len(data),
        "mz_hdr_bytes": hdr,
        "root_img_end": img_end,
        "root_size": img_end - hdr,
        "overlay_region_bytes": len(data) - img_end,
        "entry_cs": cs_reg,
        "entry_ip": ip,
        "ctl_seg": ctl_seg,
        "ctl_file_off": ctl_off,
        "ovl_mgr_seg": w0,
        "max_end_seg": max_end_seg,
        "overlay_count": len(entries),
        "thunk_call_sites_in_ctl": thunk_count,
        "overlays": entries,
    }


def parse_codeview_overlay(data: bytes) -> dict | None:
    if len(data) < 0x40 or data[:2] != b"MZ":
        return None
    cblp, cp, _, cparhdr = struct.unpack_from("<4H", data, 2)
    img_end = cp * 512 - (512 - cblp if cblp else 0)
    if len(data) <= img_end + 8:
        return None
    ovl = data[img_end:]
    sig = ovl[:4]
    if sig not in (b"NB00", b"NB02", b"NB04", b"NB05"):
        return None
    # Extract printable module/symbol names from CodeView section
    import re
    mods = sorted(set(
        m.group().decode("ascii", "ignore")
        for m in re.finditer(rb"[A-Za-z0-9_]{2,20}\.(?:OBJ|C|ASM|LIB)", ovl)
    ))
    return {
        "kind": f"CodeView_{sig.decode('ascii')}",
        "file_size": len(data),
        "mz_hdr_bytes": cparhdr * 16,
        "root_img_end": img_end,
        "overlay_region_bytes": len(ovl),
        "signature": sig.decode("ascii"),
        "modules_referenced": mods,
    }


def split_overlays(src: Path, outdir: Path) -> dict:
    outdir.mkdir(parents=True, exist_ok=True)
    data = src.read_bytes()
    sha = hashlib.sha256(data).hexdigest()

    plink = parse_plink86(data)
    if plink is not None:
        root_bytes = data[plink["mz_hdr_bytes"]:plink["root_img_end"]]
        root_path = outdir / f"{src.stem}.root.bin"
        root_path.write_bytes(root_bytes)
        plink["input"] = str(src)
        plink["input_sha256"] = sha
        plink["root_file"] = str(root_path)
        plink["root_sha256"] = hashlib.sha256(root_bytes).hexdigest()

        for ov in plink["overlays"]:
            start = ov["payload_off"]
            end = min(len(data), start + ov["byte_len"])
            seg_bytes = data[start:end]
            ov_path = outdir / f"{src.stem}.ovl_{ov['index']:02d}.bin"
            ov_path.write_bytes(seg_bytes)
            ov["out_file"] = str(ov_path)
            ov["actual_bytes"] = len(seg_bytes)
            ov["sha256"] = hashlib.sha256(seg_bytes).hexdigest()
            # Count standard 16-bit C function prologues (`push bp; mov bp, sp` = 55 8b ec)
            ov["c_prologue_count"] = seg_bytes.count(b"\x55\x8b\xec")

        (outdir / "overlay-map.json").write_text(json.dumps(plink, indent=2), encoding="utf-8")
        return plink

    cv = parse_codeview_overlay(data)
    if cv is not None:
        cv["input"] = str(src)
        cv["input_sha256"] = sha
        ovl_path = outdir / f"{src.stem}.codeview.bin"
        ovl_path.write_bytes(data[cv["root_img_end"]:])
        cv["codeview_file"] = str(ovl_path)
        (outdir / "overlay-map.json").write_text(json.dumps(cv, indent=2), encoding="utf-8")
        return cv

    raise ValueError(f"{src}: neither Plink86 nor CodeView overlay detected")


def main() -> int:
    ap = argparse.ArgumentParser(description="Split Plink86/Plink86-Plus or CodeView overlays from MZ binaries.")
    ap.add_argument("src", type=Path)
    ap.add_argument("outdir", type=Path)
    args = ap.parse_args()

    res = split_overlays(args.src, args.outdir)
    summary = {k: v for k, v in res.items() if k != "overlays"}
    if "overlays" in res:
        summary["overlays_brief"] = [
            {
                "idx": o["index"],
                "load": f"{o['load_start_seg']:#x}..{o['load_end_seg']:#x}",
                "bytes": o["actual_bytes"],
                "relocs": o["reloc_count"],
                "match": o["para_len_matches_span"],
                "c_prologues": o["c_prologue_count"],
                "file": o["overlay_file"],
            }
            for o in res["overlays"]
        ]
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
