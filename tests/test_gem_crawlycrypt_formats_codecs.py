"""Comprehensive synthetic + real-archive verification suite for Track 4A Crawly Crypt Atari/GEM Codecs.

Covers:
  - Full 256-entry Atari ST charset (`ATARI_ST_CHARSET`, `decode_atari_st_bytes`)
  - DEGAS & DEGAS Elite `.PI1..PI3` / `.PC1..PC3` codec + RGBA/PNG export + round-trip
  - Atari ST DRI `0x601A` executable loader (MWC `l.out` middle-endian, DRI/GST symbols, relocation)
  - Atari Works `.STW` v1.0 parser + SpeedoGDOS font directory
  - GDOS `ASSIGN.SYS` strict validator (PATH > 64, device bands, ascending Font ID, duplicate (ID, pt), 1987 Atari FNT)
  - Big-endian / little-endian auto-detecting `.RSC` parser + `decode_rsrc_obfix`
  - GEM `.IMG` + `XIMG` RGB1000 palette decoder (`decode_gem_img_pixels`, `decode_gem_img_rgba`)
  - 1st Word `.DOC` full parser (rulers, tab stops, style runs, soft hyphen rejoin, Atari ST high bytes)
  - `DESKTOP.INF` full TOS 1.x parser (`#a..#P`, `#E` dclick 5..7 hazard, bottom-most open `#W`, reverse-order matcher)
"""
from __future__ import annotations

import binascii
from pathlib import Path
import re
import struct
import zlib

import pytest

from caustic.gem_formats import (
    ASSIGN_SYS_DEVICE_DPI,
    ATARI_CONSTITUTIONAL_INVARIANTS,
    ATARI_ST_CHARSET,
    AssignSysConfig,
    AtariWorksDoc,
    DegasImage,
    DriExecutable,
    GemRsc,
    classify_gdos_device_band,
    compile_gem_rsc,
    decode_1stword,
    decode_atari_st_bytes,
    decode_atari_works_stw,
    decode_degas,
    decode_desktop_inf,
    decode_dri_prg,
    decode_gem_artifact,
    decode_gem_img,
    decode_gem_img_pixels,
    decode_gem_img_rgba,
    decode_gem_rsc,
    decode_rsrc_obfix,
    degas_to_png,
    degas_to_rgba,
    encode_degas,
    encode_gem_img_rle,
    match_desktop_inf_action,
    parse_assign_sys,
    parse_atari_font_filename,
    relocate_dri_prg,
)
from caustic.gem_formats.atari_formats import CONSTITUTIONAL_INVARIANTS

REPO_ROOT = Path(__file__).resolve().parents[1]
ARCHIVE_ROOT = Path(
    "/home/cowboy/Music/GEM/Books/Online_Manuals/Professional_GEM/crawlycrypt1/program/books"
)
HAS_ARCHIVE = ARCHIVE_ROOT.is_dir()

OWNED_FILES = (
    REPO_ROOT / "src" / "caustic" / "gem_formats" / "atari_formats.py",
    REPO_ROOT / "src" / "caustic" / "gem_formats" / "rasters_and_fonts.py",
    REPO_ROOT / "src" / "caustic" / "gem_formats" / "interchange.py",
    REPO_ROOT / "src" / "caustic" / "gem_formats" / "app_and_fontware.py",
    REPO_ROOT / "src" / "caustic" / "gem_formats" / "__init__.py",
    Path(__file__).resolve(),
)


def _validate_png(png_bytes: bytes, expected_w: int, expected_h: int) -> None:
    """Validate PNG signature, chunk CRCs, IHDR dimensions, and zlib-decompressed RGBA length."""
    assert png_bytes[:8] == b"\x89PNG\r\n\x1a\n"
    pos = 8
    chunks: dict[bytes, list[bytes]] = {}
    while pos + 12 <= len(png_bytes):
        length = struct.unpack_from(">I", png_bytes, pos)[0]
        ctype = png_bytes[pos + 4 : pos + 8]
        cdata = png_bytes[pos + 8 : pos + 8 + length]
        crc = struct.unpack_from(">I", png_bytes, pos + 8 + length)[0]
        assert (binascii.crc32(ctype + cdata) & 0xFFFFFFFF) == crc
        chunks.setdefault(ctype, []).append(cdata)
        pos += 12 + length
    assert pos == len(png_bytes)
    assert b"IHDR" in chunks and b"IDAT" in chunks and b"IEND" in chunks
    w, h, depth, ctype_png, comp, filt, inter = struct.unpack(">IIBBBBB", chunks[b"IHDR"][0])
    assert (w, h, depth, ctype_png, comp, filt, inter) == (expected_w, expected_h, 8, 6, 0, 0, 0)
    raw = zlib.decompress(b"".join(chunks[b"IDAT"]))
    assert len(raw) == expected_h * (1 + expected_w * 4)


def _pack_me32(val: int) -> bytes:
    """Encode Mark Williams C middle-endian uint32."""
    return struct.pack("<HH", (val >> 16) & 0xFFFF, val & 0xFFFF)


# ===========================================================================
# 0. Constitutional Invariants, Zero Em Dashes & 256-Entry Atari ST Charset
# ===========================================================================


def test_constitutional_invariants_and_zero_em_dashes() -> None:
    expected = {
        "advisory_only": True,
        "clinical_action_authorized": False,
        "cure_claim": False,
        "wet_lab_validation_required": True,
        "sentience_claimed": False,
        "zoe_clone_claimed": False,
        "l5_agi_qualified": False,
    }
    assert CONSTITUTIONAL_INVARIANTS == expected
    assert ATARI_CONSTITUTIONAL_INVARIANTS == expected
    for fp in OWNED_FILES:
        txt = fp.read_text(encoding="utf-8")
        assert "\u2014" not in txt, f"Forbidden U+2014 em dash in {fp.name}"


def test_atari_st_charset_256_entries_and_verified_chars() -> None:
    assert len(ATARI_ST_CHARSET) == 256
    for code in range(0x20, 0x7F):
        assert ATARI_ST_CHARSET[code] == chr(code)
    assert decode_atari_st_bytes(b"\x82\x88\x98\xbe\x9e\x9c\xa8\xf8\xf1") == "\u00e9\u00ea\u00ff\u00ae\u00df\u00a3\u00bf\u00b0\u00b1"
    assert decode_atari_st_bytes(b"Queensr\x98che & Atari\xbe") == "Queensr\u00ffche & Atari\u00ae"
    # Verify 0xE0..0xEF Greek / math and 0xB0..0xDF accents / Hebrew / math symbols
    assert ATARI_ST_CHARSET[0xE0] == "\u03b1"
    assert ATARI_ST_CHARSET[0xE3] == "\u03c0"
    assert ATARI_ST_CHARSET[0xE4] == "\u03a3"
    assert ATARI_ST_CHARSET[0xEA] == "\u03a9"
    assert ATARI_ST_CHARSET[0xDF] == "\u221e"
    assert ATARI_ST_CHARSET[0xBD] == "\u00a9"
    assert ATARI_ST_CHARSET[0xBF] == "\u2122"


# ===========================================================================
# 1. Synthetic DEGAS / DEGAS Elite Codec Tests
# ===========================================================================


def test_degas_low_med_high_roundtrip_packbits_nop_mono_polarity_and_png() -> None:
    # Low-res 320x200x4 with DEGAS Elite 32-byte color-cycling footer
    pal_raw = tuple(
        ((i & 7) << 8) | (((i * 2) & 7) << 4) | (((i * 3) & 7))
        for i in range(16)
    )
    pixels_low = [[(x // 16 + y) % 16 for x in range(320)] for y in range(200)]
    footer = {
        "left": (0, 4, 8, 12),
        "right": (3, 7, 11, 15),
        "direction": (0, 1, 2, 1),
        "delay": (128, 64, 32, 0),
    }
    img_low = DegasImage(
        resolution=0,
        compressed=False,
        res_word=0x0000,
        width=320,
        height=200,
        planes=4,
        palette_raw=pal_raw,
        palette_rgb=tuple(
            (((w >> 8) & 7) * 255 // 7, ((w >> 4) & 7) * 255 // 7, (w & 7) * 255 // 7)
            for w in pal_raw
        ),
        pixels=pixels_low,
        screen_bytes=b"",
        cycling_footer=footer,
    )
    pi1 = encode_degas(img_low, compressed=False)
    pc1 = encode_degas(img_low, compressed=True)
    assert len(pi1) == 34 + 32000 + 32
    assert struct.unpack_from(">H", pi1, 0)[0] == 0x0000
    assert struct.unpack_from(">H", pc1, 0)[0] == 0x8000
    dec_pi1 = decode_degas(pi1)
    dec_pc1 = decode_degas(pc1)
    assert dec_pi1.pixels == pixels_low
    assert dec_pc1.pixels == pixels_low
    assert dec_pc1.compressed is True
    assert dec_pc1.cycling_footer == footer
    _validate_png(degas_to_png(dec_pc1), 320, 200)

    # Med-res 640x200x2 compressed roundtrip
    pixels_med = [[(x + y) % 4 for x in range(640)] for y in range(200)]
    img_med = DegasImage(
        resolution=1, compressed=False, res_word=0x0001, width=640, height=200, planes=2,
        palette_raw=pal_raw, palette_rgb=img_low.palette_rgb, pixels=pixels_med, screen_bytes=b"",
    )
    dec_pc2 = decode_degas(encode_degas(img_med, compressed=True))
    assert dec_pc2.resolution == 1 and dec_pc2.pixels == pixels_med

    # High-res 640x400x1 mono polarity: pal[0] & 1 == 1 vs 0 + PackBits 0x80 NOP
    hdr_norm = struct.pack(">H16H", 0x8002, 0x0777, *([0] * 15))
    # One compressed scanline = 0x80 (NOP) + repeat 80 bytes of 0x80 (leftmost bit=1, rest=0)
    line_rle = bytes([0x80, 257 - 80, 0x80])
    pc3_nop = hdr_norm + line_rle * 400
    dec_hi = decode_degas(pc3_nop)
    assert dec_hi.width == 640 and dec_hi.height == 400 and dec_hi.planes == 1
    assert dec_hi.pixels[0][0] == 1 and dec_hi.pixels[0][1] == 0
    rgba_norm = degas_to_rgba(dec_hi)
    # pal[0]=0x0777 (bit 0 == 1): pixel 1 -> black, pixel 0 -> white
    assert tuple(rgba_norm[0:4]) == (0, 0, 0, 255)
    assert tuple(rgba_norm[4:8]) == (255, 255, 255, 255)

    # Inverted mono polarity (pal[0] = 0x0000 -> bit 0 == 0)
    hdr_inv = struct.pack(">H16H", 0x8002, 0x0000, *([0] * 15))
    dec_inv = decode_degas(hdr_inv + line_rle * 400)
    rgba_inv = degas_to_rgba(dec_inv)
    assert tuple(rgba_inv[0:4]) == (255, 255, 255, 255)
    assert tuple(rgba_inv[4:8]) == (0, 0, 0, 255)

    # Dispatch strictly on res_word bit 15, NOT filename extension (.pc3 with res_word=0x0002)
    uncomp_pi3 = struct.pack(">H16H", 0x0002, 0x0777, *([0] * 15)) + bytes(32000)
    art = decode_gem_artifact(uncomp_pi3, filename_hint="fake_uncompressed.pc3")
    assert art["compressed"] is False and art["res_word"] == 0x0002


# ===========================================================================
# 2. Synthetic DRI 0x601A Executable Loader Tests
# ===========================================================================


def test_dri_prg_flags_dri_gst_mwc_symbols_and_relocation_with_pad() -> None:
    # Build synthetic TEXT (300 B) + DATA (16 B) with 3 relocatable BE u32 pointers:
    # offsets 0x04, 0x08 (+4), and 0x10C (+260 => 0x01 + 0x06)
    text = bytearray(300)
    data = bytearray(16)
    struct.pack_into(">I", text, 0x04, 0x00000020)
    struct.pack_into(">I", text, 0x08, 0x00000100)
    struct.pack_into(">I", text, 0x10C, 0x0000012C)

    # Standard 14B DRI symbol + 28B GST extended symbol ((type & 0x0048) == 0x0048)
    sym_std = struct.pack(">8sHI", b"_main\x00\x00\x00", 0xA200, 0x00000000)
    sym_gst = struct.pack(">8sHI14s", b"long_sym", 0xA248, 0x00000040, b"_extended_nm\x00\x00")
    syms = sym_std + sym_gst

    # Relocation stream + trailing alignment garbage byte 0x50
    reloc = struct.pack(">I", 0x04) + bytes([0x04, 0x01, 0x06, 0x00, 0x50])
    prgflags = 0x0007 | (0x02 << 4)  # FASTLOAD | TTRAMLOAD | TTRAMMEM | memprot=super_only
    hdr = struct.pack(">HIIIIIIH", 0x601A, len(text), len(data), 1024, len(syms), 0, prgflags, 0)
    exe = decode_dri_prg(hdr + bytes(text) + bytes(data) + syms + reloc)

    assert exe.header.fastload is True
    assert exe.header.ttram_load is True
    assert exe.header.ttram_mem is True
    assert exe.header.memprot_bits == 2 and exe.header.memprot_mode == "super_only"
    assert exe.symbol_format == "dri" and len(exe.symbols) == 2
    assert exe.symbols[0].name == "_main" and exe.symbols[0].kind == "dri_std"
    assert exe.symbols[1].name == "long_sym_extended_nm" and exe.symbols[1].kind == "dri_gst_ext"
    assert exe.reloc_offsets == [0x04, 0x08, 0x10C]
    assert exe.trailing_reloc_pad == b"\x50"

    relocated, count = relocate_dri_prg(exe, 0x00040000)
    assert count == 3
    assert struct.unpack_from(">I", relocated, 0x04)[0] == 0x00040020
    assert struct.unpack_from(">I", relocated, 0x08)[0] == 0x00040100
    assert struct.unpack_from(">I", relocated, 0x10C)[0] == 0x0004012C

    # Synthetic Mark Williams C l.out symbol table (48B header + 2 * 22B ldsym)
    mwc_hdr = struct.pack("<4H", 0x0107, 0x0110, 10, 48) + b"".join(
        _pack_me32(v) for v in (len(text), 0, 0, 0, len(data), 64, 0, 44, 0, 0)
    )
    assert len(mwc_hdr) == 48
    mwc_s1 = b"mwc_entry_\x00\x00\x00\x00\x00\x00" + struct.pack("<H", 0x0010) + _pack_me32(0x00010020)
    mwc_s2 = b"mwc_bss_\x00\x00\x00\x00\x00\x00\x00\x00" + struct.pack("<H", 0x0005) + _pack_me32(0x00020080)
    mwc_syms = mwc_hdr + mwc_s1 + mwc_s2
    hdr_mwc = struct.pack(">HIIIIIIH", 0x601A, len(text), len(data), 64, len(mwc_syms), 0, 0x0, 0)
    exe_mwc = decode_dri_prg(hdr_mwc + bytes(text) + bytes(data) + mwc_syms + struct.pack(">I", 0))
    assert exe_mwc.symbol_format == "mwc_lout" and len(exe_mwc.symbols) == 2
    assert exe_mwc.symbols[0].name == "mwc_entry_" and exe_mwc.symbols[0].value == 0x00010020
    assert exe_mwc.symbols[1].name == "mwc_bss_" and exe_mwc.symbols[1].value == 0x00020080
    assert exe_mwc.reloc_offsets == []


# ===========================================================================
# 3. Synthetic Atari Works .STW v1.0 & GDOS ASSIGN.SYS Validator Tests
# ===========================================================================


def test_atari_works_stw_synthetic_both_header_layouts() -> None:
    para_cnt, line_cnt, font_cnt = 2, 3, 2
    hdr = bytearray(0x0170)
    hdr[0:2] = b"10"
    struct.pack_into(">3H", hdr, 0x0146, para_cnt, line_cnt, font_cnt)
    tables = bytes(line_cnt * 16 + para_cnt * 32 + 2)
    style_esc = b"\x00" + struct.pack(">HH", 5013, 12) + b"\x00\x00\x00"
    body = b"Atari\xbe Works " + style_esc + b"Caf\x82\nSecond line.\n"
    f1 = (struct.pack(">H", 5013) + b"Dutch 801 Bold\x00").ljust(36, b"\x00")
    f2 = (b"\x00\x00" + struct.pack(">H", 5756) + b"VAG Rounded\x00").ljust(36, b"\x00")
    doc = decode_atari_works_stw(bytes(hdr) + tables + body + f1 + f2)
    assert isinstance(doc, AtariWorksDoc)
    assert doc.magic == "10" and doc.font_count == 2
    assert [f["speedo_id"] for f in doc.fonts] == [5013, 5756]
    assert [f["name"] for f in doc.fonts] == ["Dutch 801 Bold", "VAG Rounded"]
    assert doc.clean_text == "Atari\u00ae Works Caf\u00e9\nSecond line.\n"
    assert doc.paragraphs == ["Atari\u00ae Works Caf\u00e9", "Second line."]
    assert len(doc.style_runs) == 1 and doc.style_runs[0]["font_name"] == "Dutch 801 Bold"


def test_assign_sys_strict_validator_rules() -> None:
    # 1. Valid multi-band ASSIGN.SYS with ascending font IDs & 1987 Atari filenames
    ok_txt = """PATH=C:\\GDOS.SYS
; Device bands test
01p SCREEN.SYS
ATSS10.FNT
ATSS12.FNT
ATTP10.FNT
ATTR12.FNT
11 PLOTTER.SYS
21 FX80.SYS
ATSS10EP.FNT
31r META.SYS
41 CAMERA.SYS
51 TABLET.SYS
61 MEMORY.SYS
91 IMG.SYS
"""
    cfg = parse_assign_sys(ok_txt)
    assert isinstance(cfg, AssignSysConfig)
    assert cfg.valid is True and cfg.path_exceeds_64 is False
    assert [d["band"] for d in cfg.devices] == [
        "screen", "plotter", "printer", "metafile", "camera", "tablet", "memory", "img"
    ]
    assert classify_gdos_device_band(0) == "compat"
    f_ep = parse_atari_font_filename("ATSS10EP.FNT")
    assert f_ep["creator"] == "Atari" and f_ep["point_size"] == 10 and f_ep["dpi"] == (120, 144)
    assert f_ep["square_pixels"] is False
    assert ASSIGN_SYS_DEVICE_DPI["dot_matrix_9pin"] == (120, 144)
    assert ASSIGN_SYS_DEVICE_DPI["laser_std"] == (300, 300)

    # 2. PATH > 64 error
    long_path = "C:\\" + "A" * 65
    cfg_long = parse_assign_sys(f"PATH={long_path}\n01p SCREEN.SYS\n")
    assert cfg_long.path_exceeds_64 is True and cfg_long.valid is False
    assert any("64-character" in e for e in cfg_long.errors)

    # 3. Non-ascending Font ID check + safe 8-bit (> 255) warning + duplicate (font_id, pt_size) collision
    bad_fonts = """PATH=C:\\GDOS.SYS
00p SCREEN.SYS
ATTR10.FNT
ATSS10.FNT
TWSS10.FNT
CUSTOM.FNT ; id=300 pt=12
"""
    cfg_bad = parse_assign_sys(bad_fonts)
    assert cfg_bad.valid is False
    assert any("non-ascending" in e for e in cfg_bad.errors)
    assert any("duplicate (font_id=2, pt_size=10)" in e for e in cfg_bad.errors)
    assert any("> 255" in w for w in cfg_bad.warnings)
    assert any("device 00" in w for w in cfg_bad.warnings)

    # Also verify explicit font_headers override
    cfg_hdrs = parse_assign_sys(
        "PATH=C:\\GEMSYS\n01p SCREEN.SYS\nF1.FNT\nF2.FNT\nF3.FNT\n",
        font_headers={"F1.FNT": (20, 10), "F2.FNT": (10, 10), "F3.FNT": (10, 10)},
    )
    assert cfg_hdrs.valid is False
    assert any("non-ascending" in e for e in cfg_hdrs.errors)
    assert any("duplicate (font_id=10, pt_size=10)" in e for e in cfg_hdrs.errors)


# ===========================================================================
# 4. Synthetic Auto-Endian .RSC, XIMG RGB1000, 1st Word & DESKTOP.INF Tests
# ===========================================================================


def test_rsc_autodetect_le_and_be_plus_rsrc_obfix() -> None:
    # Little-endian PC GEM roundtrip still works identically
    le_compiled = compile_gem_rsc(
        {
            "trees": [
                {
                    "name": "DLG",
                    "objects": [
                        {"name": "ROOT", "type": "G_BOX", "x": 0, "y": 0, "w": 40, "h": 12},
                        {"name": "OK", "type": "G_BUTTON", "parent": 0, "text": "OK", "x": 4, "y": 8, "w": 8, "h": 2},
                    ],
                }
            ],
            "free_strings": ["Hello LE"],
        }
    )
    dec_le = decode_gem_rsc(le_compiled["rsc_bytes"])
    assert dec_le["endianness"] == "<" and dec_le["nobs"] == 2
    assert dec_le["trees"][0]["objects"][1]["text"] == "OK"

    # Synthetic big-endian Atari ST .RSC with 2-byte RCS 1.x EOF padding artifact
    str_pool = b"MENU\x00\x00"
    off_str = 36
    off_obj = off_str + len(str_pool)
    obj0 = struct.pack(">6HI4H", 0xFFFF, 1, 1, 20, 0, 0, 0, 0, 0, 0x0050, 0x0201)
    obj1 = struct.pack(">6HI4H", 0, 0xFFFF, 0xFFFF, 28, 0x20, 0, off_str, 0x0102, 0xFF03, 0x0004, 0x0001)
    off_tr = off_obj + 48
    trindex = struct.pack(">I", off_obj)
    rssize = off_tr + 4
    be_hdr = struct.pack(
        ">18H",
        0, off_obj, off_obj, off_obj, off_obj, off_tr, off_str, off_obj, off_tr, off_tr,
        2, 1, 0, 0, 0, 0, 0, rssize,
    )
    be_rsc = be_hdr + str_pool + obj0 + obj1 + trindex + b"\x00\x00"  # +2B EOF artifact
    r = GemRsc(be_rsc)
    assert r.endianness == ">"
    dec_be = decode_gem_rsc(be_rsc)
    assert dec_be["endianness"] == ">" and dec_be["eof_padding_bytes"] == 2
    assert dec_be["trees"][0]["objects"][1]["text"] == "MENU"
    assert decode_rsrc_obfix(dec_be["trees"][0]["objects"][0]["h"]) == (1, 2)
    assert decode_rsrc_obfix(dec_be["trees"][0]["objects"][1]["y"]) == (3, -1)


def test_ximg_rgb1000_palette_and_non_replicated_img_scanlines() -> None:
    # Build 2-plane 8x4 XIMG with RGB1000 palette (4 colors) and NO 00 00 FF vertical repeat lines
    pixels = [
        [0, 1, 2, 3, 0, 1, 2, 3],
        [3, 2, 1, 0, 3, 2, 1, 0],
        [1, 1, 2, 2, 3, 3, 0, 0],
        [2, 2, 3, 3, 0, 0, 1, 1],
    ]
    # Header: 8 base words + 3 XIMG words ("XIMG" + col_model=0) + 12 palette words (4 * 3 RGB1000) = 23 words
    hwords = 23
    pal_1000 = [
        (1000, 0, 0),      # 0 -> red (255, 0, 0)
        (0, 1000, 0),      # 1 -> green (0, 255, 0)
        (0, 0, 1000),      # 2 -> blue (0, 0, 255)
        (500, 500, 1000),  # 3 -> (127, 127, 255)
    ]
    hdr = bytearray(struct.pack(">8H4sH", 1, hwords, 2, 2, 85, 85, 8, 4, b"XIMG", 0))
    for r1000, g1000, b1000 in pal_1000:
        hdr.extend(struct.pack(">3H", r1000, g1000, b1000))
    assert len(hdr) == hwords * 2

    # Encode each scanline as direct 1-byte literal per plane (no vrep markers at all)
    body = bytearray()
    for y in range(4):
        for pl in range(2):
            b = 0
            for x in range(8):
                if (pixels[y][x] >> pl) & 1:
                    b |= 0x80 >> x
            body.extend((0x80, 1, b))
    ximg_bytes = bytes(hdr) + bytes(body)

    dec_meta = decode_gem_img(ximg_bytes)
    assert dec_meta["format"] == "GEM_XIMG" and dec_meta["rle"]["complete"] is True
    dec_px = decode_gem_img_pixels(ximg_bytes)
    assert dec_px["pixels"] == pixels and dec_px["is_ximg"] is True
    assert dec_px["palette_rgb"] == [(255, 0, 0), (0, 255, 0), (0, 0, 255), (127, 127, 255)]
    dec_rgba = decode_gem_img_rgba(ximg_bytes)
    rgba = dec_rgba["rgba"]
    assert len(rgba) == 8 * 4 * 4
    assert tuple(rgba[0:4]) == (255, 0, 0, 255)
    assert tuple(rgba[4:8]) == (0, 255, 0, 255)
    assert tuple(rgba[8:12]) == (0, 0, 255, 255)
    assert tuple(rgba[12:16]) == (127, 127, 255, 255)


def test_1stword_synthetic_rulers_tabs_styles_soft_hyphens_and_atari_charset() -> None:
    doc_bytes = (
        b"\x1f02200000000801\r\n"
        b"\x1f1Header\x1f\x1f\r\n"
        b"\x1f2Footer\x1f\x1f\r\n"
        b"\x1f9[....\x7f....\x7f....]0\r\n"
        b"\x1b\x81Bold\x1b\x84Italic\x1b\x80\x1eQueensr\x98che\x18decre\x19\r\nmented\x1cend.\r\n"
    )
    dec = decode_1stword(doc_bytes)
    assert dec["ruler_count"] == 4
    assert dec["tab_stops"] == [4, 9]
    assert dec["soft_hyphens_joined"] == 1
    assert "Queensr\u00ffche decremented end." in dec["clean_text"]
    assert any("bold" in r["styles"] and r["text"] == "Bold" for r in dec["style_runs"])
    assert any("italic" in r["styles"] and r["text"] == "Italic" for r in dec["style_runs"])


def test_desktop_inf_full_grammar_dclick_hazard_active_window_and_reverse_matcher() -> None:
    sample_inf = """#a000100
#b000000
#c7770007000600070055200505552220770557075055507703111103
#d
#E FD 03
#W 00 00 0A 03 28 16 08 A:\\*.*@
#W 00 01 14 05 28 13 08 A:\\SRC\\*.C@
#W 00 00 1E 07 27 11 00 @
#M 00 01 00 FF A DRIVE A@ @
#T 00 06 02 FF   TRASH@ @
#F FF 04   @ *.*@
#D FF 01   @ *.*@
#G 03 FF   *.APP@ @
#G 03 FF   *.PRG@ @
#F 03 04   *.TOS@ @
#P 03 04   *.TTP@ @
#P 03 04   D:\\FASTBAS.PRG@ *.BSC@
"""
    parsed = decode_desktop_inf(sample_inf.encode("ascii"))
    assert parsed["rs232_config"] == "000100"
    assert len(parsed["palette_rgb"]) == 16
    assert parsed["keyboard_config"] == "3111103"
    # 0xFD = 1111_1101 -> text view, sort=type, confirm_deletes=True, confirm_copies=True, dclick=5 (HAZARD!)
    prefs = parsed["preferences"]
    assert prefs["view_mode"] == "text"
    assert prefs["sort_mode"] == "type"
    assert prefs["confirm_deletes"] is True and prefs["confirm_copies"] is True
    assert prefs["dclick_rate"] == 5
    assert prefs["dclick_mouse_disabled_hazard"] is True
    assert parsed["dclick_mouse_disabled_hazard"] is True
    assert prefs["resolution"] == "high"
    # Bottom-most open window is index 1 (index 2 has open_flag 0x00)
    assert parsed["active_window_index"] == 1
    assert len(parsed["drives"]) == 1 and parsed["drives"][0]["drive"] == "A"
    assert len(parsed["trash_icons"]) == 1 and parsed["trash_icons"][0]["label"] == "TRASH"

    # Reverse-order matcher checks
    m_bsc = match_desktop_inf_action(parsed, "DEMO.BSC")
    assert m_bsc is not None and m_bsc["action"] == "launch_with_arg"
    assert m_bsc["executable"] == "D:\\FASTBAS.PRG" and m_bsc["takes_parameters"] is True

    m_prg = match_desktop_inf_action(parsed, "IMGSHOW.PRG")
    assert m_prg is not None and m_prg["action"] == "execute" and m_prg["is_gem"] is True

    m_txt = match_desktop_inf_action(parsed, "NOTES.TXT")
    assert m_txt is not None and m_txt["action"] == "show_print_cancel"

    m_dir = match_desktop_inf_action(parsed, "FOLDER", is_directory=True)
    assert m_dir is not None and m_dir["action"] == "open_folder"

    # Verify dclick in 0..4 is NOT a hazard, and a bottom wildcard rule shadows *.PRG
    override_inf = sample_inf.replace("#E FD 03", "#E C4 02") + "#P 03 04   D:\\DUMP.TTP@ *.*@\n"
    p2 = decode_desktop_inf(override_inf.encode("ascii"))
    assert p2["preferences"]["dclick_rate"] == 4 and p2["dclick_mouse_disabled_hazard"] is False
    assert p2["preferences"]["resolution"] == "medium"
    m_shadow = match_desktop_inf_action(p2, "IMGSHOW.PRG")
    assert m_shadow is not None and m_shadow["executable"] == "D:\\DUMP.TTP"


# ===========================================================================
# 5. Conditional Real-Archive Crawly Crypt Verification Suite
# ===========================================================================


@pytest.mark.skipif(not HAS_ARCHIVE, reason="Crawly Crypt archive not mounted on this host")
def test_archive_degas_2_pi3_and_7_pc3_plus_png_and_roundtrip() -> None:
    pi3_files = sorted((ARCHIVE_ROOT / "68k_crib").glob("*.pi3"))
    pc3_files = sorted((ARCHIVE_ROOT / "alw2").rglob("*.pc3"))
    assert len(pi3_files) == 2
    assert len(pc3_files) == 7

    for p in pi3_files:
        img = decode_degas(p.read_bytes())
        assert img.resolution == 2 and img.compressed is False and (img.width, img.height) == (640, 400)
        _validate_png(degas_to_png(img), 640, 400)
        rt = decode_degas(encode_degas(img, compressed=True))
        assert rt.pixels == img.pixels

    compressed_with_footer = 0
    for p in pc3_files:
        img = decode_degas(p.read_bytes())
        assert img.resolution == 2 and (img.width, img.height) == (640, 400)
        if p.name == "chp4.pc3":
            # Explicitly verify chp4.pc3 is uncompressed 0x0002 despite .pc3 filename extension!
            assert img.res_word == 0x0002 and img.compressed is False
        else:
            assert img.res_word == 0x8002 and img.compressed is True
            assert img.cycling_footer is not None and len(img.raw_footer) == 32
            compressed_with_footer += 1
        _validate_png(degas_to_png(img), 640, 400)
        rt_uncomp = decode_degas(encode_degas(img, compressed=False))
        rt_comp = decode_degas(encode_degas(img, compressed=True))
        assert rt_uncomp.pixels == img.pixels and rt_comp.pixels == img.pixels
    assert compressed_with_footer == 6


@pytest.mark.skipif(not HAS_ARCHIVE, reason="Crawly Crypt archive not mounted on this host")
def test_archive_49_dri_executables_mwc_symbols_flags_and_relocation() -> None:
    prgs = [
        p
        for p in sorted(ARCHIVE_ROOT.rglob("*"))
        if p.is_file() and p.stat().st_size >= 28 and p.read_bytes()[:2] == b"\x60\x1a"
    ]
    assert len(prgs) == 49

    seen_names: set[str] = set()
    for p in prgs:
        exe = decode_dri_prg(p.read_bytes())
        assert isinstance(exe, DriExecutable) and exe.header.magic == 0x601A
        seen_names.add(p.name)
        if p.name == "imgshow.prg":
            assert exe.symbol_format == "mwc_lout"
            assert len(exe.symbols) == 284
            assert exe.mwc_header is not None and exe.mwc_header["l_magic"] == 0x0107
            relocated, n_fix = relocate_dri_prg(exe, 0x00020000)
            assert n_fix == len(exe.reloc_offsets) and n_fix > 500
            off0 = exe.reloc_offsets[0]
            orig_u32 = struct.unpack_from(">I", exe.text_bytes + exe.data_bytes, off0)[0]
            new_u32 = struct.unpack_from(">I", relocated, off0)[0]
            assert new_u32 == (orig_u32 + 0x00020000) & 0xFFFFFFFF
        elif p.name == "df.ttp":
            assert exe.header.prgflags == 0x7
            assert exe.header.fastload and exe.header.ttram_load and exe.header.ttram_mem
            _rel, n_fix = relocate_dri_prg(exe, 0x00010000)
            assert n_fix == len(exe.reloc_offsets) and n_fix > 0
        elif p.name == "prg_2ar.prg":
            assert exe.trailing_reloc_pad == b"\x50"
            assert len(exe.reloc_offsets) >= 2
            _rel, n_fix = relocate_dri_prg(exe, 0x00030000)
            assert n_fix == len(exe.reloc_offsets)
    assert {"imgshow.prg", "df.ttp", "prg_2ar.prg"} <= seen_names


@pytest.mark.skipif(not HAS_ARCHIVE, reason="Crawly Crypt archive not mounted on this host")
def test_archive_57_arp_pix_gem_img_including_odd_widths() -> None:
    imgs = sorted((ARCHIVE_ROOT / "68k_book" / "arp_pix").glob("*.img"))
    assert len(imgs) == 57
    checked_fig10_1 = False
    for p in imgs:
        raw = p.read_bytes()
        meta = decode_gem_img(raw)
        assert meta["rle"]["complete"] is True, f"Incomplete RLE in {p.name}"
        px = decode_gem_img_pixels(raw)
        rgba = decode_gem_img_rgba(raw)
        w, h = px["width"], px["height"]
        assert len(px["pixels"]) == h and len(px["pixels"][0]) == w
        assert len(rgba["rgba"]) == w * h * 4
        if p.name == "fig10_1.img":
            assert (w, h) == (471, 312)
            checked_fig10_1 = True
    assert checked_fig10_1 is True


@pytest.mark.skipif(not HAS_ARCHIVE, reason="Crawly Crypt archive not mounted on this host")
def test_archive_2_big_endian_rsc_files() -> None:
    menu_b = (ARCHIVE_ROOT / "alw2" / "chap3" / "menu.rsc").read_bytes()
    menu = decode_gem_rsc(menu_b)
    assert menu["endianness"] == ">"
    assert menu["nobs"] == 32 and menu["eof_padding_bytes"] == 2
    assert len(menu["trees"][0]["objects"]) == 32
    # Object 1 has packed rsrc_obfix coordinate 0x0201 -> (1 char, +2 px)
    assert menu["trees"][0]["objects"][1]["h"] == 0x0201
    assert decode_rsrc_obfix(menu["trees"][0]["objects"][1]["h"]) == (1, 2)

    sample_b = (ARCHIVE_ROOT / "alw2" / "chap4" / "sample.rsc").read_bytes()
    sample = decode_gem_rsc(sample_b)
    assert sample["endianness"] == ">"
    assert sample["nobs"] == 21 and sample["nted"] == 5 and sample["nib"] == 2
    assert sample["iconblk_count"] == 2
    assert len(sample["trees"][0]["objects"]) == 21


@pytest.mark.skipif(not HAS_ARCHIVE, reason="Crawly Crypt archive not mounted on this host")
def test_archive_11_1stword_docs() -> None:
    docs = sorted((ARCHIVE_ROOT / "mc68ktu2").glob("*.doc"))
    assert len(docs) == 11
    for p in docs:
        dec = decode_1stword(p.read_bytes())
        assert dec["format"] == "GEM_1STWORD_DOC" and len(dec["clean_text"]) > 100
        if p.name == "mc680002.doc":
            assert dec["soft_hyphens_joined"] >= 1
            assert "decremented" in dec["clean_text"]
        elif p.name == "mc680007.doc":
            assert "Queensr\u00ffche" in dec["clean_text"]
        elif p.name == "m68000.doc":
            assert len(dec["tab_stops"]) >= 10


@pytest.mark.skipif(not HAS_ARCHIVE, reason="Crawly Crypt archive not mounted on this host")
def test_archive_errata1_stw_matches_txt_word_stream_and_7_speedo_fonts() -> None:
    stw_doc = decode_atari_works_stw((ARCHIVE_ROOT / "errata1" / "errata1.stw").read_bytes())
    txt_clean = decode_atari_st_bytes((ARCHIVE_ROOT / "errata1" / "errata1.txt").read_bytes())

    assert stw_doc.font_count == 7 and len(stw_doc.fonts) == 7
    assert "\u00ae" in stw_doc.clean_text  # Atari® Compendium (0xBE)
    assert len(stw_doc.style_runs) > 300

    stw_words = re.findall(r"[A-Za-z0-9]+", stw_doc.clean_text)
    txt_words = re.findall(r"[A-Za-z0-9]+", txt_clean)
    assert stw_words == txt_words and len(stw_words) == 2230
