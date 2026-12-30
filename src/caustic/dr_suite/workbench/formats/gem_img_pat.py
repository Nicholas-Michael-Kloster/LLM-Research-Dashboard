#!/usr/bin/env python3
"""Decoders for GEM Bit-Image Rasters (.IMG), Paint 2.0 Patterns (.PAT), and Desktop Icons (.ICN).

1. .IMG (big-endian GEM Bit-Image / XIMG):
   0x00 u16 version (= 1)
   0x02 u16 header_words (>= 8)
   0x04 u16 planes (1, 4, 8)
   0x06 u16 pattern_len (bytes per pattern run, typically 2)
   0x08 u16 pixel_w_um, pixel_h_um
   0x0C u16 scan_w (pixels), scan_h (scanlines)
   Optional XIMG extension at offset 16: 'XIMG' + u16 palette_model + RGB triples.
   Followed by plane-interleaved RLE scanlines (vertical repeat 00 00 FF count,
   bit string 80 count data, pattern run 00 count pat, solid run b0).

2. .PAT (GEM Paint 2.0 pattern banks):
   Fixed 2,688-byte pattern banks (42 patterns * 64 B or 84 * 32 B of 16x16 mono/4-plane tiles).

3. .ICN (GEM Desktop Icon files: DESKHI.ICN, DESKLO.ICN, IMAGDRI.ICN):
   PC GEM icon set containing header/mask/data bitmaps (32x32 or 32x16 icons) and/or
   ICONBLK arrays (DESKHI.ICN begins with word count/size header; DESKLO.ICN begins
   with raw ICONBLK/bitmask entries).
"""
from __future__ import annotations

import struct
from pathlib import Path


def _decode_img_rle(data: bytes, start: int, scan_w: int, scan_h: int,
                    planes: int, pat_len: int) -> dict:
    row_bytes = (scan_w + 7) // 8
    pos = start
    n = len(data)
    lines_decoded = 0
    errors = 0

    while lines_decoded < scan_h and pos < n:
        vrep = 1
        if pos + 4 <= n and data[pos] == 0x00 and data[pos + 1] == 0x00 and data[pos + 2] == 0xFF:
            vrep = data[pos + 3]
            pos += 4
        for _plane in range(planes):
            col = 0
            while col < row_bytes and pos < n:
                b = data[pos]
                pos += 1
                if b == 0x00:
                    if pos >= n:
                        errors += 1
                        break
                    cnt = data[pos]
                    pos += 1
                    if cnt == 0:
                        # unexpected nested vertical repeat
                        if pos + 2 <= n and data[pos] == 0xFF:
                            pos += 2
                        continue
                    pos += pat_len
                    col += cnt * pat_len
                elif b == 0x80:
                    if pos >= n:
                        errors += 1
                        break
                    cnt = data[pos]
                    pos += 1
                    pos += cnt
                    col += cnt
                else:
                    cnt = b & 0x7F
                    col += cnt
            if col != row_bytes:
                errors += 1
        lines_decoded += vrep

    return {
        "row_bytes": row_bytes,
        "lines_decoded": lines_decoded,
        "expected_lines": scan_h,
        "complete": (lines_decoded == scan_h and errors == 0),
        "rle_errors": errors,
        "bytes_consumed": pos - start,
        "trailing_bytes": max(0, n - pos),
    }


def decode_gem_img(data: bytes) -> dict:
    if len(data) < 16:
        raise ValueError(f"truncated GEM IMG ({len(data)} B < 16 B)")
    ver, hwords, planes, pat_len, pw, ph, sw, sh = struct.unpack_from(">8H", data, 0)
    if ver != 1 or hwords < 8 or hwords * 2 > len(data):
        raise ValueError(f"invalid GEM IMG header ver={ver} hwords={hwords}")
    is_ximg = (hwords >= 11 and data[16:20] == b"XIMG")
    rle = _decode_img_rle(data, hwords * 2, sw, sh, planes, pat_len)
    return {
        "format": "GEM_XIMG" if is_ximg else "GEM_IMG",
        "size": len(data),
        "version": ver,
        "header_words": hwords,
        "planes": planes,
        "pattern_len": pat_len,
        "pixel_size_um": [pw, ph],
        "dimensions": [sw, sh],
        "rle": rle,
    }


def decode_gem_pat(data: bytes) -> dict:
    if not data:
        raise ValueError("empty GEM PAT file")
    # GEM Paint 2.0 stores 2688-byte banks (84 * 32B = 16x16 1-bit patterns, or 42 * 64B)
    tile32_count = len(data) // 32
    non_empty_32 = sum(
        1 for i in range(tile32_count)
        if any(b not in (0x00, 0xFF) for b in data[i * 32:(i + 1) * 32])
    )
    all_ones_32 = sum(
        1 for i in range(tile32_count)
        if all(b == 0xFF for b in data[i * 32:(i + 1) * 32])
    )
    all_zeros_32 = sum(
        1 for i in range(tile32_count)
        if all(b == 0x00 for b in data[i * 32:(i + 1) * 32])
    )
    return {
        "format": "GEM_PAT",
        "size": len(data),
        "divisible_by_32": (len(data) % 32 == 0),
        "divisible_by_64": (len(data) % 64 == 0),
        "tiles_32b": tile32_count,
        "textured_tiles_32b": non_empty_32,
        "all_ff_tiles_32b": all_ones_32,
        "all_00_tiles_32b": all_zeros_32,
    }


def decode_gem_icn(data: bytes) -> dict:
    if len(data) < 32:
        raise ValueError(f"truncated GEM ICN ({len(data)} B)")
    # Check whether it is a standard GEM .RSC-embedded icon file (DESKHI/DESKLO in GEM/3
    # start with either a 2-word icon-count/version prefix or raw ICONBLK table, whereas
    # IMAGDRI.ICN or GEM 1.1 DESK*.ICN start with 32-byte/64-byte icon bitmaps or RSC header).
    w = struct.unpack_from("<8H", data, 0)
    is_rsc_like = (len(data) >= 36 and w[0] in (0, 1) and struct.unpack_from("<H", data, 34)[0] == len(data))
    # Count standard 32x32 mono mask+data icon pairs (256 B each) or 32x16 pairs (128 B each)
    # Also extract printable icon labels if any exist
    import re
    labels = [
        m.group().decode("ascii", "ignore")
        for m in re.finditer(rb"[A-Z][A-Za-z0-9_.\- ]{2,20}", data)
    ]
    # Deduplicate preserving order
    seen = set()
    uniq_labels = []
    for s in labels:
        s2 = s.strip()
        if s2 and s2 not in seen:
            seen.add(s2)
            uniq_labels.append(s2)
    return {
        "format": "GEM_ICN",
        "size": len(data),
        "header_words_hex": [f"{x:04x}" for x in w],
        "approx_32x32_pairs": len(data) // 256,
        "approx_32x16_pairs": len(data) // 128,
        "rsc_like": is_rsc_like,
        "embedded_labels": uniq_labels[:16],
    }
