#!/usr/bin/env python3
"""Decoder for Digital Research GEM GDOS Bitmap Font files (.FNT/.VGA/.EGA/.CGA/.ELQ/.EPS).

Standard 88-byte GEM GDOS font header (little-endian on PC GEM):
  0x00 u16 font_id
  0x02 u16 point_size
  0x04 char[32] face_name (NUL-padded ASCII)
  0x24 u16 first_ade (first ASCII character index)
  0x26 u16 last_ade
  0x28 u16 top, ascent, half, descent, bottom (5 * u16)
  0x32 u16 max_char_width, max_cell_width
  0x36 u16 left_offset, right_offset
  0x3A u16 thicken, ul_size, lighten, skew
  0x42 u16 flags (bit0=system, bit1=horiz_off, bit2=byte_swap/big_endian, bit3=mono)
  0x44 u32 horiz_table_off
  0x48 u32 char_off_table_off
  0x4C u32 font_data_off
  0x50 u16 form_width (bytes per raster row)
  0x52 u16 form_height (raster rows)
  0x54 u32 next_font_ptr
"""
from __future__ import annotations

import struct
from pathlib import Path

FLAG_BITS = {
    0x01: "SYSTEM_FONT",
    0x02: "HORIZ_OFFSET_TABLE",
    0x04: "BIG_ENDIAN_FORM",
    0x08: "MONOSPACE",
    0x10: "EXTENDED_HEADER",
    0x20: "COMPRESSED_BITMAP",
}


def decode_gem_font(data: bytes) -> dict:
    if len(data) < 88:
        raise ValueError(f"truncated GEM font ({len(data)} B < 88 B)")
    font_id, point_size = struct.unpack_from("<HH", data, 0)
    raw_name = data[4:36]
    name = raw_name.split(b"\x00", 1)[0].decode("ascii", "replace").strip()
    (first_ade, last_ade, top, ascent, half, descent, bottom,
     max_char_w, max_cell_w, left_off, right_off,
     thicken, ul_size, lighten, skew, flags) = struct.unpack_from("<16H", data, 36)
    horiz_off, char_off, font_data_off = struct.unpack_from("<3I", data, 68)
    form_width, form_height = struct.unpack_from("<HH", data, 80)

    if last_ade < first_ade or last_ade > 512:
        raise ValueError(f"invalid ADE range {first_ade}..{last_ade}")

    glyph_count = last_ade - first_ade + 1
    expected_cot_bytes = (glyph_count + 1) * 2
    expected_bitmap_bytes = form_width * form_height
    compressed = bool(flags & 0x20)
    cot_valid = (char_off + expected_cot_bytes <= len(data))
    bitmap_valid = (font_data_off < len(data)) if compressed else (font_data_off + expected_bitmap_bytes <= len(data))

    min_adv = max_adv = None
    if cot_valid:
        offs = struct.unpack_from(f"<{glyph_count + 1}H", data, char_off)
        widths = [offs[i + 1] - offs[i] for i in range(glyph_count) if offs[i + 1] >= offs[i]]
        if widths:
            min_adv = min(widths)
            max_adv = max(widths)

    return {
        "format": "GEM_GDOS_FONT",
        "size": len(data),
        "font_id": font_id,
        "point_size": point_size,
        "face_name": name,
        "first_ade": first_ade,
        "last_ade": last_ade,
        "glyph_count": glyph_count,
        "metrics": {
            "top": top, "ascent": ascent, "half": half, "descent": descent, "bottom": bottom,
            "max_char_w": max_char_w, "max_cell_w": max_cell_w,
            "min_glyph_advance": min_adv, "max_glyph_advance": max_adv,
        },
        "flags_raw": flags,
        "flags": [lbl for bit, lbl in FLAG_BITS.items() if flags & bit],
        "horiz_table_off": horiz_off,
        "char_off_table_off": char_off,
        "font_data_off": font_data_off,
        "form_width": form_width,
        "form_height": form_height,
        "bitmap_bytes": expected_bitmap_bytes,
        "compressed_bitmap": compressed,
        "compressed_payload_bytes": max(0, len(data) - font_data_off) if compressed else None,
        "char_table_in_bounds": cot_valid,
        "bitmap_in_bounds": bitmap_valid,
    }


def decode_file(path: Path) -> dict:
    res = decode_gem_font(path.read_bytes())
    res["file"] = str(path)
    return res
