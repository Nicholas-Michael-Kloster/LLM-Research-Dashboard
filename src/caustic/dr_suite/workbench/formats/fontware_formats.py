#!/usr/bin/env python3
"""Decoders for Bitstream Fontware 1.0/1.2 outline, character-set, and descriptor formats.

Covers:
  - .BCO (Bitstream Compressed Outline: 'F1' signature, format version 'C2.3', font ID,
          typeface name, copyright notice, character directory)
  - .BEZ (Bitstream Bezier outline block, e.g. cq0648.bez)
  - .CSD (Bitstream Character Set Definition: '$CSD' signature, description, 256-slot table)
  - .TDF / .DDF / .FDF (Typeface, Device, and Font Format key=value descriptors)
  - .'87 (Bitstream copyright/banner text file)
"""
from __future__ import annotations

import re
import struct
from pathlib import Path


def decode_bco(data: bytes) -> dict:
    if len(data) < 256 or data[:2] != b"F1":
        raise ValueError("not a Bitstream .BCO file (expected 'F1' signature)")
    hdr_words, ver_flag, rec_hdr = struct.unpack_from("<3H", data, 2)
    fmt_ver = data[8:16].decode("ascii", "replace").strip("\x00 ")
    # Extract readable ASCII metadata blocks from header (first 512 bytes)
    head = data[:512]
    font_id = data[16:20].decode("ascii", "replace").strip("\x00 ")
    strings = [
        m.group().decode("ascii", "ignore").strip()
        for m in re.finditer(rb"[ -~]{4,80}", head)
    ]
    # Bitstream BCO stores a 4-byte 'F2' or record-tagged directory after header
    f2_off = data.find(b"F2", 16)
    char_dir_off = data.find(b"\x00\x00", 256)
    # Count outline record markers or estimate glyph table span
    return {
        "format": "BITSTREAM_BCO",
        "size": len(data),
        "signature": "F1",
        "header_words_raw": [hdr_words, ver_flag, rec_hdr],
        "format_version": fmt_ver,
        "font_id_code": font_id,
        "typeface_name": strings[1] if len(strings) > 1 else (strings[0] if strings else ""),
        "header_strings": strings[:8],
        "has_f2_marker": f2_off != -1,
        "f2_offset": f2_off if f2_off != -1 else None,
        "first_nul_pair_after_256": char_dir_off if char_dir_off != -1 else None,
    }


def decode_bez(data: bytes) -> dict:
    if len(data) < 32:
        raise ValueError(f"truncated .BEZ file ({len(data)} B)")
    # Bitstream .BEZ begins with a 16-bit header word (0x0018 = 24) and XOR-obfuscated
    # ASCII header! Notice `5a 5b 6a 6c 6e 62 ...` XOR 0x5A = `00 01 30 36 34 38` ("0648"!)
    hdr_word = struct.unpack_from("<H", data, 0)[0]
    # Check XOR key candidates against ASCII digits/letters in bytes 2..64
    best_key = None
    best_ascii = ""
    for key in range(256):
        dec = bytes(b ^ key for b in data[2:82])
        printable = sum(1 for b in dec if 32 <= b < 127 or b in (0, 10, 13))
        if printable >= 60 and (b"Bitstream" in dec or b"0648" in dec or b"Transitional" in dec or b"C2." in dec):
            best_key = key
            best_ascii = "".join(chr(b) if 32 <= b < 127 else "." for b in dec)
            break
    if best_key is None:
        # Try 0x5A specifically (empirical probe showed 5a^0x5a=0, 6a^0x5a='0', 6c^0x5a='6', 6e^0x5a='4', 62^0x5a='8')
        dec5a = bytes(b ^ 0x5A for b in data[2:128])
        best_key = 0x5A
        best_ascii = "".join(chr(b) if 32 <= b < 127 else "." for b in dec5a)
    return {
        "format": "BITSTREAM_BEZ",
        "size": len(data),
        "header_word": hdr_word,
        "xor_key_hex": f"0x{best_key:02x}",
        "decoded_header_preview": best_ascii[:100],
    }


def decode_csd(data: bytes) -> dict:
    if len(data) < 64 or data[:4] != b"$CSD":
        raise ValueError("not a Bitstream $CSD file")
    desc = data[4:68].split(b"\x00", 1)[0].decode("ascii", "replace").strip()
    # Remaining bytes are 256 u16 Bitstream character IDs (512 B) after 68-byte header -> 68 + 512 = 580 B!
    mapping_bytes = len(data) - 68
    slot_count = mapping_bytes // 2
    slots = struct.unpack_from(f"<{slot_count}H", data, 68) if slot_count > 0 else ()
    mapped = sum(1 for v in slots if v != 0 and v != 0xFFFF)
    return {
        "format": "BITSTREAM_CSD",
        "size": len(data),
        "description": desc,
        "header_bytes": 68,
        "slot_count": slot_count,
        "mapped_glyphs": mapped,
        "sample_first_10_ids": list(slots[:10]),
    }


def decode_kv_descriptor(data: bytes, fmt_name: str) -> dict:
    text = data.decode("ascii", "replace")
    kv: dict[str, str] = {}
    lines = [ln.strip() for ln in text.splitlines() if ln.strip() and not ln.strip().startswith(";")]
    for ln in lines:
        if "=" in ln:
            k, v = ln.split("=", 1)
            kv[k.strip().lower()] = v.strip()
    return {
        "format": fmt_name,
        "size": len(data),
        "line_count": len(lines),
        "keys": kv,
    }
