#!/usr/bin/env python3
"""Decoder for Digital Research GEM VDI Metafiles (.GEM and Graph .SYM).

Standard GEM VDI Metafile binary layout (little-endian 16-bit signed/unsigned words):
  Header:
    word[0] = 0xFFFF (signature)
    word[1] = header_words (typically 12..24 words -> 24..48 bytes)
    word[2] = version (e.g. 101 = v1.01, 310 = v3.10)
    word[3] = ndc_flag (0 = NDC 0..32767, 2 = RC raster coordinates)
    word[4..7] = bounding box (xmin, ymin, xmax, ymax) (signed i16)
    word[8..9] = page width, height (0.1 mm)
    word[10..13] = coordinate system (llx, lly, urx, ury)
    word[14] = bit_image_flag (when header_words >= 15)
  Records (starting at header_words * 2):
    word[0] = opcode (0xFFFF = EOF)
    word[1] = nptsin  (number of (x,y) point pairs -> 2*nptsin words)
    word[2] = nintin  (number of intin words)
    word[3] = subopcode (GDP / escape ID)
    followed by 2*nptsin + nintin 16-bit words.
"""
from __future__ import annotations

import collections
import struct
from pathlib import Path

VDI_META_OPCODES = {
    1: "v_opnwk", 2: "v_clswk", 3: "v_clrwk", 4: "v_updwk", 5: "v_escape",
    6: "v_pline", 7: "v_pmarker", 8: "v_gtext", 9: "v_fillarea", 10: "v_cellarray",
    11: "v_gdp", 12: "vst_height", 13: "vst_rotation", 14: "vs_color",
    15: "vsl_type", 16: "vsl_width", 17: "vsl_color", 18: "vsm_type",
    19: "vsm_height", 20: "vsm_color", 21: "vst_font", 22: "vst_color",
    23: "vsf_interior", 24: "vsf_style", 25: "vsf_color", 26: "vsf_perimeter",
    32: "vswr_mode", 39: "vst_alignment", 104: "vsf_perimeter", 106: "vst_effects",
    107: "vst_point", 108: "vsl_ends", 112: "vsf_udpat", 113: "vsl_udsty",
    114: "vr_recfl", 129: "vs_clip", 133: "v_bez_on_off",
}

ESCAPE_SUBOPCODES = {
    23: "v_bit_image", 98: "v_meta_extents", 99: "v_write_meta",
    101: "vm_filename", 102: "v_fontinit",
}


def decode_gem_metafile(data: bytes) -> dict:
    if len(data) < 24:
        raise ValueError(f"truncated GEM metafile ({len(data)} B < 24 B)")
    sig, hwords = struct.unpack_from("<HH", data, 0)
    if sig != 0xFFFF:
        raise ValueError(f"invalid GEM metafile signature {sig:#06x} (expected 0xffff)")
    if hwords < 12 or hwords * 2 > len(data):
        raise ValueError(f"invalid GEM metafile header word count {hwords}")

    hdr_u = struct.unpack_from(f"<{hwords}H", data, 0)
    hdr_s = struct.unpack_from(f"<{hwords}h", data, 0)
    version = hdr_u[2]
    ndc_flag = hdr_u[3]
    bbox = list(hdr_s[4:8]) if hwords >= 8 else []
    page_mm10 = list(hdr_u[8:10]) if hwords >= 10 else []
    coord_sys = list(hdr_s[10:14]) if hwords >= 14 else []
    bit_image_flag = hdr_u[14] if hwords >= 15 else 0

    pos = hwords * 2
    rec_count = 0
    op_hist: collections.Counter[str] = collections.Counter()
    esc_hist: collections.Counter[str] = collections.Counter()
    text_samples: list[str] = []
    eof_marker = False
    truncated = False

    while pos + 2 <= len(data):
        op = struct.unpack_from("<H", data, pos)[0]
        if op == 0xFFFF:
            eof_marker = True
            pos += 2
            break
        if pos + 8 > len(data):
            truncated = True
            break
        op, nptsin, nintin, subop = struct.unpack_from("<4H", data, pos)
        payload_bytes = (2 * nptsin + nintin) * 2
        next_pos = pos + 8 + payload_bytes
        if next_pos > len(data):
            truncated = True
            break
        op_name = VDI_META_OPCODES.get(op, f"op_{op}")
        op_hist[op_name] += 1
        if op == 5:
            esc_hist[ESCAPE_SUBOPCODES.get(subop, f"esc_{subop}")] += 1
        elif op == 8 and nintin > 0 and len(text_samples) < 8:
            intin_off = pos + 8 + 4 * nptsin
            chars = struct.unpack_from(f"<{nintin}H", data, intin_off)
            txt = "".join(chr(c) for c in chars if 32 <= c < 127).strip()
            if txt:
                text_samples.append(txt[:64])
        rec_count += 1
        pos = next_pos

    return {
        "format": "GEM_METAFILE",
        "size": len(data),
        "header_words": hwords,
        "version": version,
        "coord_mode": "NDC" if ndc_flag == 0 else ("RC" if ndc_flag == 2 else f"mode_{ndc_flag}"),
        "ndc_flag": ndc_flag,
        "bbox": bbox,
        "page_mm_tenths": page_mm10,
        "coord_system": coord_sys,
        "bit_image_flag": bit_image_flag,
        "record_count": rec_count,
        "eof_marker": eof_marker,
        "truncated": truncated,
        "trailing_bytes": max(0, len(data) - pos),
        "top_opcodes": dict(op_hist.most_common(10)),
        "escapes": dict(esc_hist.most_common(10)),
        "text_samples": text_samples,
    }


def decode_file(path: Path) -> dict:
    res = decode_gem_metafile(path.read_bytes())
    res["file"] = str(path)
    return res
