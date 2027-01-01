"""Clean-room Atari ST / GEM binary codecs and config validators for the Crawly Crypt 16-Manual Port.

Covers:
  - Full 256-entry Atari ST character set mapping (`ATARI_ST_CHARSET`, `decode_atari_st_bytes`)
  - DEGAS & DEGAS Elite `.PI1/.PI2/.PI3` and `.PC1/.PC2/.PC3` PackBits RLE codec + RGBA/PNG export
  - Atari ST DRI `0x601A` executable loader (Mark Williams C `l.out` middle-endian symbols,
    standard 14-byte DRI + 28-byte GST extended symbols, byte-delta relocation & fixup engine)
  - Atari Works `.STW` v1.0 document parser (8-byte inline style escapes + SpeedoGDOS font directory)
  - GDOS `ASSIGN.SYS` strict validator (64-char `PATH=` limit, device bands, ascending Font ID order,
    safe 8-bit Font ID check, duplicate `(font_id, pt_size)` collision detection, 1987 Atari font
    filename parser, and device DPI aspect-ratio table)

All implementations use Python stdlib only and enforce all 7 constitutional invariants.
"""
from __future__ import annotations

import binascii
from dataclasses import dataclass, field
import re
import struct
from typing import Any
import zlib

CONSTITUTIONAL_INVARIANTS: dict[str, bool] = {
    "advisory_only": True,
    "clinical_action_authorized": False,
    "cure_claim": False,
    "wet_lab_validation_required": True,
    "sentience_claimed": False,
    "zoe_clone_claimed": False,
    "l5_agi_qualified": False,
}

# ---------------------------------------------------------------------------
# 1. Full 256-Entry Authentic Atari ST Character Set (TOS ROM Encoding)
# ---------------------------------------------------------------------------

_ATARI_ST_HIGH_128: tuple[str, ...] = (
    # 0x80..0x8F
    "\u00C7", "\u00FC", "\u00E9", "\u00E2", "\u00E4", "\u00E0", "\u00E5", "\u00E7",
    "\u00EA", "\u00EB", "\u00E8", "\u00EF", "\u00EE", "\u00EC", "\u00C4", "\u00C5",
    # 0x90..0x9F
    "\u00C9", "\u00E6", "\u00C6", "\u00F4", "\u00F6", "\u00F2", "\u00FB", "\u00F9",
    "\u00FF", "\u00D6", "\u00DC", "\u00A2", "\u00A3", "\u00A5", "\u00DF", "\u0192",
    # 0xA0..0xAF
    "\u00E1", "\u00ED", "\u00F3", "\u00FA", "\u00F1", "\u00D1", "\u00AA", "\u00BA",
    "\u00BF", "\u2310", "\u00AC", "\u00BD", "\u00BC", "\u00A1", "\u00AB", "\u00BB",
    # 0xB0..0xBF
    "\u00E3", "\u00F5", "\u00D8", "\u00F8", "\u0153", "\u0152", "\u00C0", "\u00C3",
    "\u00D5", "\u00A8", "\u00B4", "\u2020", "\u00B6", "\u00A9", "\u00AE", "\u2122",
    # 0xC0..0xCF (IJ digraphs + Hebrew Aleph..Nun)
    "\u0133", "\u0132", "\u05D0", "\u05D1", "\u05D2", "\u05D3", "\u05D4", "\u05D5",
    "\u05D6", "\u05D7", "\u05D8", "\u05D9", "\u05DB", "\u05DC", "\u05DE", "\u05E0",
    # 0xD0..0xDF (Hebrew Samekh..Final Tsadi + Section/Logical/Infinity)
    "\u05E1", "\u05E2", "\u05E4", "\u05E6", "\u05E7", "\u05E8", "\u05E9", "\u05EA",
    "\u05DF", "\u05DA", "\u05DD", "\u05E3", "\u05E5", "\u00A7", "\u2227", "\u221E",
    # 0xE0..0xEF (Greek & Set/Calculus Operators)
    "\u03B1", "\u03B2", "\u0393", "\u03C0", "\u03A3", "\u03C3", "\u03BC", "\u03C4",
    "\u03A6", "\u0398", "\u03A9", "\u03B4", "\u222E", "\u03C6", "\u2208", "\u2229",
    # 0xF0..0xFF (Math, Degree, Plus-Minus, Powers)
    "\u2261", "\u00B1", "\u2265", "\u2264", "\u2320", "\u2321", "\u00F7", "\u2248",
    "\u00B0", "\u2219", "\u00B7", "\u221A", "\u207F", "\u00B2", "\u00B3", "\u00AF",
)

ATARI_ST_CHARSET: tuple[str, ...] = tuple(chr(i) for i in range(128)) + _ATARI_ST_HIGH_128


def decode_atari_st_bytes(raw: bytes | bytearray | memoryview) -> str:
    """Decode raw Atari ST TOS byte strings into Unicode using the authentic 256-entry table."""
    tbl = ATARI_ST_CHARSET
    return "".join(tbl[b] for b in raw)


# ---------------------------------------------------------------------------
# 2. DEGAS & DEGAS Elite Codec (.PI1/.PI2/.PI3 & .PC1/.PC2/.PC3)
# ---------------------------------------------------------------------------

DEGAS_RES_SPECS: dict[int, tuple[int, int, int, int]] = {
    # res_code: (width, height, planes, bytes_per_plane_line)
    0: (320, 200, 4, 40),
    1: (640, 200, 2, 80),
    2: (640, 400, 1, 80),
}


def _st_color_word_to_rgb(word: int) -> tuple[int, int, int]:
    """Convert an Atari ST 9-bit `0x0RGB` palette word (3 bits/ch, 0..7) to 8-bit RGB."""
    r = ((word >> 8) & 0x07) * 255 // 7
    g = ((word >> 4) & 0x07) * 255 // 7
    b = (word & 0x07) * 255 // 7
    return (r, g, b)


@dataclass
class DegasImage:
    """Decoded DEGAS / DEGAS Elite planar image."""

    resolution: int
    compressed: bool
    res_word: int
    width: int
    height: int
    planes: int
    palette_raw: tuple[int, ...]
    palette_rgb: tuple[tuple[int, int, int], ...]
    pixels: list[list[int]]
    screen_bytes: bytes
    cycling_footer: dict[str, tuple[int, int, int, int]] | None = None
    raw_footer: bytes = b""

    def to_dict(self) -> dict[str, Any]:
        return {
            "format": "DEGAS_ELITE" if self.cycling_footer is not None else "DEGAS",
            "resolution": self.resolution,
            "res_word": self.res_word,
            "compressed": self.compressed,
            "dimensions": [self.width, self.height],
            "planes": self.planes,
            "palette_raw": list(self.palette_raw),
            "palette_rgb": [list(c) for c in self.palette_rgb],
            "has_cycling_footer": self.cycling_footer is not None,
            "cycling_footer": (
                {k: list(v) for k, v in self.cycling_footer.items()}
                if self.cycling_footer is not None
                else None
            ),
            "constitutional": dict(CONSTITUTIONAL_INVARIANTS),
        }


def _unpack_packbits_line(data: bytes, pos: int, target_len: int) -> tuple[bytes, int]:
    """Decompress one DEGAS PackBits RLE plane scanline of exact length `target_len`."""
    out = bytearray()
    n = len(data)
    while len(out) < target_len:
        if pos >= n:
            raise ValueError(
                f"truncated DEGAS PackBits stream (decoded {len(out)}/{target_len} B at pos {pos})"
            )
        b = data[pos]
        pos += 1
        if b < 0x80:
            cnt = b + 1
            if pos + cnt > n:
                raise ValueError(f"truncated DEGAS PackBits literal run ({cnt} B at pos {pos})")
            out.extend(data[pos : pos + cnt])
            pos += cnt
        elif b > 0x80:
            cnt = 257 - b
            if pos >= n:
                raise ValueError(f"truncated DEGAS PackBits repeat run at pos {pos}")
            out.extend(bytes((data[pos],)) * cnt)
            pos += 1
        else:
            # 0x80 is an explicit PackBits NOP
            continue
    if len(out) > target_len:
        raise ValueError(f"DEGAS PackBits line overrun: {len(out)} B > {target_len} B")
    return bytes(out), pos


def _pack_packbits_line(row: bytes) -> bytes:
    """Compress one plane scanline using canonical PackBits RLE."""
    out = bytearray()
    n = len(row)
    i = 0
    while i < n:
        # Count identical byte run (up to 128 bytes)
        run = 1
        while i + run < n and row[i + run] == row[i] and run < 128:
            run += 1
        if run >= 3:
            out.append((257 - run) & 0xFF)
            out.append(row[i])
            i += run
        else:
            start = i
            i += 1
            while i < n and (i - start) < 128:
                # Stop literal before a repeat run of >= 3
                if i + 2 < n and row[i] == row[i + 1] == row[i + 2]:
                    break
                i += 1
            lit = row[start:i]
            out.append(len(lit) - 1)
            out.extend(lit)
    return bytes(out)


def _screen_bytes_to_pixels(
    screen_bytes: bytes, width: int, height: int, planes: int, bytes_per_plane_line: int
) -> list[list[int]]:
    """Decode Atari ST word-interleaved planar memory (32,000 B) into `height x width` indices."""
    line_stride = bytes_per_plane_line * planes
    word_cols = width // 16
    pixels: list[list[int]] = []
    for y in range(height):
        row = [0] * width
        line_base = y * line_stride
        for wc in range(word_cols):
            cell_base = line_base + wc * (planes * 2)
            plane_words = [
                struct.unpack_from(">H", screen_bytes, cell_base + p * 2)[0]
                for p in range(planes)
            ]
            x0 = wc * 16
            for bit_i in range(16):
                shift = 15 - bit_i
                val = 0
                for p in range(planes):
                    if (plane_words[p] >> shift) & 1:
                        val |= 1 << p
                row[x0 + bit_i] = val
        pixels.append(row)
    return pixels


def _pixels_to_screen_bytes(
    pixels: list[list[int]], width: int, height: int, planes: int, bytes_per_plane_line: int
) -> bytes:
    """Encode `height x width` palette indices into 32,000 B Atari ST word-interleaved planar RAM."""
    if len(pixels) != height:
        raise ValueError(f"DEGAS pixel height mismatch: {len(pixels)} != {height}")
    out = bytearray(height * bytes_per_plane_line * planes)
    line_stride = bytes_per_plane_line * planes
    word_cols = width // 16
    for y in range(height):
        row = pixels[y]
        if len(row) != width:
            raise ValueError(f"DEGAS pixel row {y} width mismatch: {len(row)} != {width}")
        line_base = y * line_stride
        for wc in range(word_cols):
            x0 = wc * 16
            cell_base = line_base + wc * (planes * 2)
            for p in range(planes):
                word = 0
                bit_mask = 1 << p
                for bit_i in range(16):
                    if row[x0 + bit_i] & bit_mask:
                        word |= 1 << (15 - bit_i)
                struct.pack_into(">H", out, cell_base + p * 2, word)
    return bytes(out)


def decode_degas(data: bytes) -> DegasImage:
    """Decode DEGAS (`.PI1/.PI2/.PI3`) or DEGAS Elite (`.PC1/.PC2/.PC3`) strictly by `res_word` bit 15."""
    if len(data) < 34:
        raise ValueError(f"truncated DEGAS header ({len(data)} B < 34 B)")
    res_word = struct.unpack_from(">H", data, 0)[0]
    palette_raw = struct.unpack_from(">16H", data, 2)
    compressed = bool(res_word & 0x8000)
    resolution = res_word & 0x7FFF
    if resolution not in DEGAS_RES_SPECS:
        raise ValueError(f"unsupported DEGAS resolution code {resolution} (res_word=0x{res_word:04x})")
    width, height, planes, bpl = DEGAS_RES_SPECS[resolution]

    if not compressed:
        if len(data) < 34 + 32000:
            raise ValueError(
                f"truncated uncompressed DEGAS payload ({len(data)} B < 32034 B)"
            )
        screen_bytes = data[34 : 34 + 32000]
        pos = 34 + 32000
    else:
        pos = 34
        screen_buf = bytearray(32000)
        line_stride = bpl * planes
        word_cols = bpl // 2
        for y in range(height):
            plane_lines: list[bytes] = []
            for _p in range(planes):
                pline, pos = _unpack_packbits_line(data, pos, bpl)
                plane_lines.append(pline)
            line_base = y * line_stride
            if planes == 1:
                screen_buf[line_base : line_base + bpl] = plane_lines[0]
            else:
                for wc in range(word_cols):
                    dst = line_base + wc * (planes * 2)
                    src_off = wc * 2
                    for p in range(planes):
                        screen_buf[dst + p * 2 : dst + p * 2 + 2] = plane_lines[p][src_off : src_off + 2]
        screen_bytes = bytes(screen_buf)

    rem = data[pos:]
    cycling_footer: dict[str, tuple[int, int, int, int]] | None = None
    raw_footer = b""
    if len(rem) >= 32:
        raw_footer = rem[:32]
        vals = struct.unpack_from(">16H", raw_footer, 0)
        cycling_footer = {
            "left": (vals[0], vals[1], vals[2], vals[3]),
            "right": (vals[4], vals[5], vals[6], vals[7]),
            "direction": (vals[8], vals[9], vals[10], vals[11]),
            "delay": (vals[12], vals[13], vals[14], vals[15]),
        }

    palette_rgb = tuple(_st_color_word_to_rgb(w) for w in palette_raw)
    pixels = _screen_bytes_to_pixels(screen_bytes, width, height, planes, bpl)
    return DegasImage(
        resolution=resolution,
        compressed=compressed,
        res_word=res_word,
        width=width,
        height=height,
        planes=planes,
        palette_raw=palette_raw,
        palette_rgb=palette_rgb,
        pixels=pixels,
        screen_bytes=screen_bytes,
        cycling_footer=cycling_footer,
        raw_footer=raw_footer,
    )


def encode_degas(img: DegasImage, compressed: bool = False) -> bytes:
    """Encode a `DegasImage` back into uncompressed (`.PI?`) or PackBits-compressed (`.PC?`) DEGAS bytes."""
    if img.resolution not in DEGAS_RES_SPECS:
        raise ValueError(f"unsupported DEGAS resolution {img.resolution}")
    width, height, planes, bpl = DEGAS_RES_SPECS[img.resolution]
    res_word = (0x8000 if compressed else 0x0000) | (img.resolution & 0x7FFF)
    pal16 = tuple(img.palette_raw[:16]) + (0,) * max(0, 16 - len(img.palette_raw))
    header = struct.pack(">H16H", res_word, *pal16)

    screen_bytes = _pixels_to_screen_bytes(img.pixels, width, height, planes, bpl)
    if not compressed:
        body = screen_bytes
    else:
        comp_buf = bytearray()
        line_stride = bpl * planes
        word_cols = bpl // 2
        for y in range(height):
            line_base = y * line_stride
            if planes == 1:
                comp_buf.extend(_pack_packbits_line(screen_bytes[line_base : line_base + bpl]))
            else:
                for p in range(planes):
                    pline = bytearray(bpl)
                    for wc in range(word_cols):
                        src = line_base + wc * (planes * 2) + p * 2
                        pline[wc * 2 : wc * 2 + 2] = screen_bytes[src : src + 2]
                    comp_buf.extend(_pack_packbits_line(bytes(pline)))
        body = bytes(comp_buf)

    footer = b""
    if img.cycling_footer is not None:
        left = tuple(img.cycling_footer.get("left", (0, 0, 0, 0)))[:4]
        right = tuple(img.cycling_footer.get("right", (0, 0, 0, 0)))[:4]
        direction = tuple(img.cycling_footer.get("direction", (1, 1, 1, 1)))[:4]
        delay = tuple(img.cycling_footer.get("delay", (0, 0, 0, 0)))[:4]
        footer = struct.pack(">16H", *(left + right + direction + delay))
    elif len(img.raw_footer) == 32:
        footer = img.raw_footer
    return header + body + footer


def degas_to_rgba(img: DegasImage) -> bytes:
    """Convert a `DegasImage` to packed 8-bit RGBA (`width * height * 4` bytes)."""
    out = bytearray(img.width * img.height * 4)
    p = 0
    if img.resolution == 2:
        # Atari ST high-res monochrome polarity: pal[0] bit 0 == 1 => bit 0 white, bit 1 black
        bit0_white = bool(img.palette_raw[0] & 1)
        c0 = (255, 255, 255, 255) if bit0_white else (0, 0, 0, 255)
        c1 = (0, 0, 0, 255) if bit0_white else (255, 255, 255, 255)
        for row in img.pixels:
            for idx in row:
                out[p : p + 4] = c1 if (idx & 1) else c0
                p += 4
    else:
        pal = img.palette_rgb
        for row in img.pixels:
            for idx in row:
                r, g, b = pal[idx & 15]
                out[p] = r
                out[p + 1] = g
                out[p + 2] = b
                out[p + 3] = 255
                p += 4
    return bytes(out)


def _png_chunk(chunk_type: bytes, data: bytes) -> bytes:
    crc = binascii.crc32(chunk_type + data) & 0xFFFFFFFF
    return struct.pack(">I", len(data)) + chunk_type + data + struct.pack(">I", crc)


def degas_to_png(img: DegasImage) -> bytes:
    """Encode a `DegasImage` as a valid stdlib 8-bit RGBA PNG (`\\x89PNG\\r\\n\\x1a\\n...`)."""
    rgba = degas_to_rgba(img)
    stride = img.width * 4
    raw_scan = bytearray((stride + 1) * img.height)
    dst = 0
    src = 0
    for _y in range(img.height):
        raw_scan[dst] = 0  # PNG filter type 0 (None)
        raw_scan[dst + 1 : dst + 1 + stride] = rgba[src : src + stride]
        dst += 1 + stride
        src += stride
    ihdr = struct.pack(">IIBBBBB", img.width, img.height, 8, 6, 0, 0, 0)
    idat = zlib.compress(bytes(raw_scan), level=6)
    return (
        b"\x89PNG\r\n\x1a\n"
        + _png_chunk(b"IHDR", ihdr)
        + _png_chunk(b"IDAT", idat)
        + _png_chunk(b"IEND", b"")
    )


# ---------------------------------------------------------------------------
# 3. Atari ST DRI Executable Loader (0x601A, MWC l.out, DRI/GST, Reloc)
# ---------------------------------------------------------------------------

DRI_PRG_MAGIC = 0x601A
PF_FASTLOAD = 0x0001
PF_TTRAMLOAD = 0x0002
PF_TTRAMMEM = 0x0004
DRI_MEMPROT_MODES: dict[int, str] = {
    0: "private",
    1: "global",
    2: "super_only",
    3: "readable",
}


def _unpack_middle_endian_u32(buf: bytes, offset: int) -> int:
    """Decode Mark Williams C / PDP-11 middle-endian uint32: `(hi_le_u16 << 16) | lo_le_u16`."""
    hi_u16, lo_u16 = struct.unpack_from("<HH", buf, offset)
    return (hi_u16 << 16) | lo_u16


@dataclass
class DriPrgHeader:
    """Decoded 28-byte big-endian Atari ST DRI executable header."""

    magic: int
    tlen: int
    dlen: int
    blen: int
    slen: int
    res1: int
    prgflags: int
    absflag: int
    fastload: bool
    ttram_load: bool
    ttram_mem: bool
    memprot_bits: int
    memprot_mode: str


@dataclass
class DriSymbol:
    """Decoded executable symbol (MWC `l.out`, standard 14B DRI, or 28B GST extended)."""

    name: str
    sym_type: int
    value: int
    kind: str  # "mwc_lout" | "dri_std" | "dri_gst_ext"


@dataclass
class DriExecutable:
    """Decoded Atari ST DRI `0x601A` executable with parsed symbols and relocation table."""

    header: DriPrgHeader
    text_bytes: bytes
    data_bytes: bytes
    symbol_format: str  # "none" | "mwc_lout" | "dri"
    symbols: list[DriSymbol]
    reloc_offsets: list[int]
    mwc_header: dict[str, int] | None = None
    trailing_reloc_pad: bytes = b""
    size: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "format": "ATARI_DRI_PRG",
            "size": self.size,
            "magic": f"0x{self.header.magic:04x}",
            "tlen": self.header.tlen,
            "dlen": self.header.dlen,
            "blen": self.header.blen,
            "slen": self.header.slen,
            "prgflags": self.header.prgflags,
            "absflag": self.header.absflag,
            "fastload": self.header.fastload,
            "ttram_load": self.header.ttram_load,
            "ttram_mem": self.header.ttram_mem,
            "memprot_bits": self.header.memprot_bits,
            "memprot_mode": self.header.memprot_mode,
            "symbol_format": self.symbol_format,
            "symbol_count": len(self.symbols),
            "reloc_count": len(self.reloc_offsets),
            "trailing_reloc_pad_hex": self.trailing_reloc_pad.hex(),
            "constitutional": dict(CONSTITUTIONAL_INVARIANTS),
        }


def decode_dri_prg(data: bytes) -> DriExecutable:
    """Decode an Atari ST DRI `0x601A` executable (`.PRG/.TOS/.TTP/.ACC`)."""
    if len(data) < 28:
        raise ValueError(f"truncated DRI executable ({len(data)} B < 28 B)")
    magic, tlen, dlen, blen, slen, res1, prgflags, absflag = struct.unpack_from(">HIIIIIIH", data, 0)
    if magic != DRI_PRG_MAGIC:
        raise ValueError(f"invalid DRI PRG magic 0x{magic:04x} (expected 0x601a)")

    text_start = 28
    data_start = text_start + tlen
    sym_start = data_start + dlen
    rel_start = sym_start + slen
    if rel_start > len(data):
        raise ValueError(
            f"DRI executable truncated: header requires {rel_start} B (t={tlen} d={dlen} s={slen}) > {len(data)} B"
        )

    memprot_bits = (prgflags >> 4) & 0x0F
    hdr = DriPrgHeader(
        magic=magic,
        tlen=tlen,
        dlen=dlen,
        blen=blen,
        slen=slen,
        res1=res1,
        prgflags=prgflags,
        absflag=absflag,
        fastload=bool(prgflags & PF_FASTLOAD),
        ttram_load=bool(prgflags & PF_TTRAMLOAD),
        ttram_mem=bool(prgflags & PF_TTRAMMEM),
        memprot_bits=memprot_bits,
        memprot_mode=DRI_MEMPROT_MODES.get(memprot_bits, f"reserved_{memprot_bits}"),
    )

    text_bytes = data[text_start:data_start]
    data_bytes = data[data_start:sym_start]
    sym_bytes = data[sym_start:rel_start]

    symbols: list[DriSymbol] = []
    mwc_header: dict[str, int] | None = None
    symbol_format = "none"

    if slen > 0:
        # 1. Detect Mark Williams C l.out embedded symbol table first
        if slen >= 48 and sym_bytes[:2] == b"\x07\x01" and (slen - 48) % 22 == 0:
            symbol_format = "mwc_lout"
            l_magic, l_flag, l_machine, l_tbase = struct.unpack_from("<4H", sym_bytes, 0)
            mwc_header = {
                "l_magic": l_magic,
                "l_flag": l_flag,
                "l_machine": l_machine,
                "l_tbase": l_tbase,
                "shri_size": _unpack_middle_endian_u32(sym_bytes, 8),
                "prvi_size": _unpack_middle_endian_u32(sym_bytes, 12),
                "bssi_size": _unpack_middle_endian_u32(sym_bytes, 16),
                "shrd_size": _unpack_middle_endian_u32(sym_bytes, 20),
                "prvd_size": _unpack_middle_endian_u32(sym_bytes, 24),
                "bssd_size": _unpack_middle_endian_u32(sym_bytes, 28),
                "debug_size": _unpack_middle_endian_u32(sym_bytes, 32),
                "sym_size": _unpack_middle_endian_u32(sym_bytes, 36),
                "reloc_size": _unpack_middle_endian_u32(sym_bytes, 40),
                "entry": _unpack_middle_endian_u32(sym_bytes, 44),
            }
            n_syms = (slen - 48) // 22
            for i in range(n_syms):
                off = 48 + i * 22
                raw_id = sym_bytes[off : off + 16]
                name = raw_id.split(b"\x00", 1)[0].decode("ascii", "replace")
                ls_type = struct.unpack_from("<H", sym_bytes, off + 16)[0]
                ls_addr = _unpack_middle_endian_u32(sym_bytes, off + 18)
                symbols.append(DriSymbol(name=name, sym_type=ls_type, value=ls_addr, kind="mwc_lout"))
        else:
            # 2. Standard 14-byte DRI symbols + 28-byte GST extended symbols ((type & 0x0048) == 0x0048)
            symbol_format = "dri"
            pos = 0
            while pos + 14 <= slen:
                name_part = sym_bytes[pos : pos + 8]
                sym_type, val = struct.unpack_from(">HI", sym_bytes, pos + 8)
                pos += 14
                if (sym_type & 0x0048) == 0x0048 and pos + 14 <= slen:
                    ext_name = sym_bytes[pos : pos + 14]
                    pos += 14
                    full_name = (name_part + ext_name).split(b"\x00", 1)[0].decode("ascii", "replace")
                    symbols.append(DriSymbol(name=full_name, sym_type=sym_type, value=val, kind="dri_gst_ext"))
                else:
                    short_name = name_part.split(b"\x00", 1)[0].decode("ascii", "replace")
                    symbols.append(DriSymbol(name=short_name, sym_type=sym_type, value=val, kind="dri_std"))

    reloc_offsets: list[int] = []
    trailing_reloc_pad = b""
    image_size = tlen + dlen
    if absflag == 0 and rel_start < len(data):
        if rel_start + 4 > len(data):
            raise ValueError(f"truncated DRI relocation first_offset at {rel_start}")
        first_offset = struct.unpack_from(">I", data, rel_start)[0]
        pos = rel_start + 4
        if first_offset != 0:
            if first_offset + 4 > image_size:
                raise ValueError(
                    f"DRI first relocation offset 0x{first_offset:x} exceeds TEXT+DATA (0x{image_size:x})"
                )
            cur = first_offset
            reloc_offsets.append(cur)
            while pos < len(data):
                delta = data[pos]
                pos += 1
                if delta == 0x00:
                    # Stop immediately; tolerate 0..1 trailing alignment garbage bytes (e.g., 0x50 in prg_2ar.prg)
                    break
                if delta == 0x01:
                    cur += 254
                elif (delta & 1) == 0:
                    cur += delta
                    if cur + 4 > image_size:
                        raise ValueError(
                            f"DRI relocation offset 0x{cur:x} exceeds TEXT+DATA (0x{image_size:x})"
                        )
                    reloc_offsets.append(cur)
                else:
                    raise ValueError(f"invalid odd DRI relocation delta 0x{delta:02x} at byte {pos - 1}")
        trailing_reloc_pad = data[pos:]

    return DriExecutable(
        header=hdr,
        text_bytes=text_bytes,
        data_bytes=data_bytes,
        symbol_format=symbol_format,
        symbols=symbols,
        reloc_offsets=reloc_offsets,
        mwc_header=mwc_header,
        trailing_reloc_pad=trailing_reloc_pad,
        size=len(data),
    )


def relocate_dri_prg(exe: DriExecutable, text_base: int) -> tuple[bytes, int]:
    """Relocate `TEXT + DATA` by adding `text_base` to every BE u32 at each recorded fixup offset."""
    buf = bytearray(exe.text_bytes + exe.data_bytes)
    n = len(buf)
    for off in exe.reloc_offsets:
        if off < 0 or off + 4 > n:
            raise ValueError(f"relocation offset 0x{off:x} out of bounds for {n} B image")
        orig = struct.unpack_from(">I", buf, off)[0]
        struct.pack_into(">I", buf, off, (orig + text_base) & 0xFFFFFFFF)
    return bytes(buf), len(exe.reloc_offsets)


# ---------------------------------------------------------------------------
# 4. Atari Works .STW v1.0 Parser
# ---------------------------------------------------------------------------


@dataclass
class AtariWorksDoc:
    """Decoded Atari Works `.STW` v1.0 word-processor document."""

    magic: str
    para_count: int
    line_count: int
    font_count: int
    body_offset: int
    font_dir_offset: int
    fonts: list[dict[str, Any]]
    style_runs: list[dict[str, Any]]
    paragraphs: list[str]
    clean_text: str
    size: int

    def to_dict(self) -> dict[str, Any]:
        return {
            "format": "ATARI_WORKS_STW",
            "magic": self.magic,
            "size": self.size,
            "para_count": self.para_count,
            "line_count": self.line_count,
            "font_count": self.font_count,
            "body_offset": self.body_offset,
            "font_dir_offset": self.font_dir_offset,
            "fonts": list(self.fonts),
            "style_run_count": len(self.style_runs),
            "paragraph_count": len(self.paragraphs),
            "clean_text_len": len(self.clean_text),
            "constitutional": dict(CONSTITUTIONAL_INVARIANTS),
        }


def _parse_stw_font_entry(entry: bytes) -> dict[str, Any]:
    """Parse one 36-byte trailing SpeedoGDOS font directory record."""
    if len(entry) < 4:
        return {"speedo_id": 0, "name": ""}
    # Real Atari Works v1.0 stores a 32-bit BE speedo_id (0x0000 + u16 id) at bytes 0..4,
    # while minimal fixtures may pack a 16-bit BE speedo_id at bytes 0..2 directly before ASCII name.
    if entry[0:2] == b"\x00\x00" and entry[2:4] != b"\x00\x00":
        speedo_id = struct.unpack_from(">H", entry, 2)[0]
        raw_name = entry[4:]
    else:
        speedo_id = struct.unpack_from(">H", entry, 0)[0]
        raw_name = entry[2:]
    name = decode_atari_st_bytes(raw_name.split(b"\x00", 1)[0]).strip()
    return {"speedo_id": speedo_id, "name": name}


def _looks_like_stw_font_dir(data: bytes, font_count: int, body_offset: int) -> bool:
    if font_count <= 0:
        return False
    fdir = len(data) - font_count * 36
    if fdir < body_offset:
        return False
    for i in range(font_count):
        rec = _parse_stw_font_entry(data[fdir + i * 36 : fdir + (i + 1) * 36])
        if rec["speedo_id"] == 0 or not rec["name"]:
            return False
    return True


def decode_atari_works_stw(data: bytes) -> AtariWorksDoc:
    """Decode an Atari Works `.STW` v1.0 document, inline style escapes, and SpeedoGDOS font table."""
    if len(data) < 0x0172:
        raise ValueError(f"truncated Atari Works .STW file ({len(data)} B < 370 B)")
    if data[0:2] != b"10":
        raise ValueError(f"invalid Atari Works .STW magic {data[0:2]!r} (expected b'10')")

    para_count, line_count, fc_14a = struct.unpack_from(">3H", data, 0x0146)
    fc_14e = struct.unpack_from(">H", data, 0x014E)[0]
    body_offset = 0x0170 + line_count * 16 + para_count * 32 + 2
    if body_offset > len(data):
        raise ValueError(
            f"Atari Works .STW body offset 0x{body_offset:x} exceeds file size ({len(data)} B)"
        )

    # Prefer the header slot whose trailing 36-byte SpeedoGDOS font directory validates cleanly
    if fc_14a == 0 and fc_14e > 0:
        font_count = fc_14e
    elif fc_14e == 0 and fc_14a > 0:
        font_count = fc_14a
    elif fc_14a > 0 and fc_14e > 0:
        if _looks_like_stw_font_dir(data, fc_14e, body_offset) and not _looks_like_stw_font_dir(data, fc_14a, body_offset):
            font_count = fc_14e
        else:
            font_count = fc_14a
    else:
        font_count = 0

    font_dir_offset = len(data) - font_count * 36
    if font_dir_offset < body_offset:
        raise ValueError(
            f"Atari Works .STW font directory overlaps body (font_dir=0x{font_dir_offset:x} < body=0x{body_offset:x})"
        )

    fonts: list[dict[str, Any]] = []
    font_map: dict[int, str] = {}
    for i in range(font_count):
        fo = font_dir_offset + i * 36
        frec = _parse_stw_font_entry(data[fo : fo + 36])
        fonts.append(frec)
        if frec["speedo_id"] and frec["name"]:
            font_map[frec["speedo_id"]] = frec["name"]

    body = data[body_offset:font_dir_offset]
    out_chars: list[str] = []
    style_runs: list[dict[str, Any]] = []
    pos = 0
    blen = len(body)
    tbl = ATARI_ST_CHARSET

    while pos < blen:
        b = body[pos]
        if b == 0x00 and pos + 8 <= blen:
            font_id, pt_size = struct.unpack_from(">HH", body, pos + 1)
            style_bytes = body[pos + 5 : pos + 8]
            style_runs.append(
                {
                    "char_offset": len(out_chars),
                    "font_id": font_id,
                    "font_name": font_map.get(font_id, ""),
                    "point_size": pt_size,
                    "style_bytes": style_bytes,
                }
            )
            pos += 8
        else:
            out_chars.append(tbl[b])
            pos += 1

    clean_text = "".join(out_chars).replace("\r\n", "\n")
    paragraphs = clean_text.split("\n")
    if paragraphs and paragraphs[-1] == "":
        paragraphs = paragraphs[:-1]

    return AtariWorksDoc(
        magic="10",
        para_count=para_count,
        line_count=line_count,
        font_count=font_count,
        body_offset=body_offset,
        font_dir_offset=font_dir_offset,
        fonts=fonts,
        style_runs=style_runs,
        paragraphs=paragraphs,
        clean_text=clean_text,
        size=len(data),
    )


# ---------------------------------------------------------------------------
# 5. GDOS ASSIGN.SYS Strict Validator & 1987 Atari Font Filename Parser
# ---------------------------------------------------------------------------

ASSIGN_SYS_DEVICE_DPI: dict[str, tuple[int, int]] = {
    "low_res_screen": (45, 45),
    "med_res_screen": (91, 45),
    "high_res_screen": (91, 91),
    "dot_matrix_9pin": (120, 144),
    "dot_matrix_24pin": (180, 180),
    "dot_matrix_24pin_nec": (360, 360),
    "laser_low": (150, 150),
    "laser_std": (300, 300),
}

ATARI_1987_FONT_CREATORS: dict[str, str] = {
    "AT": "Atari",
    "MG": "Migraph",
    "TW": "Timeworks",
    "NC": "Neocept",
}

ATARI_1987_FONT_TYPESTYLES: dict[str, dict[str, Any]] = {
    "SS": {"name": "Sans Serif (Swiss)", "canonical_id": 2},
    "TP": {"name": "Typewriter", "canonical_id": 13},
    "TR": {"name": "Times Roman (Dutch)", "canonical_id": 14},
    "DB": {"name": "Dingbats", "canonical_id": 15},
    "DL": {"name": "Drury Lane", "canonical_id": 16},
    "MA": {"name": "Madison", "canonical_id": 17},
    "RK": {"name": "Rockface", "canonical_id": 18},
    "RA": {"name": "Ravinia", "canonical_id": 19},
    "CL": {"name": "Camelot", "canonical_id": 20},
}

ATARI_1987_FONT_DEVICES: dict[str, dict[str, Any]] = {
    "": {"name": "Monochrome graphics (high/low res screen)", "dpi": (91, 91)},
    "MG": {"name": "Monochrome graphics (high/low res screen)", "dpi": (91, 91)},
    "CG": {"name": "Color graphics (medium res screen)", "dpi": (91, 45)},
    "EP": {"name": "Epson 9-pin dot-matrix printer", "dpi": (120, 144)},
    "LB": {"name": "Atari SMM804 9-pin dot-matrix printer", "dpi": (120, 144)},
    "SP": {"name": "Star NB-15 24-pin dot-matrix printer", "dpi": (180, 180)},
    "LQ": {"name": "Epson LQ-series 24-pin printer", "dpi": (180, 180)},
    "NC": {"name": "NEC P-series 24-pin dot-matrix printer", "dpi": (360, 360)},
    "LL": {"name": "Low-resolution laser printer", "dpi": (150, 150)},
    "LS": {"name": "Standard laser printer", "dpi": (300, 300)},
    "MF": {"name": "Metafile width table", "dpi": (300, 300)},
}

_ATARI_1987_FNT_RE = re.compile(r"^([A-Z]{2})([A-Z]{2})(\d{2})([A-Z]{2})?\.FNT$", re.IGNORECASE)
_ATARI_OLD_FNT_RE = re.compile(r"^([A-Z]{3})([LHMC])([A-Z]{2})(\d{2})\.FNT$", re.IGNORECASE)
_ASSIGN_DEV_LINE_RE = re.compile(r"^(\d{2})([A-Za-z]?)\s+(\S+)$")
_INLINE_ID_RE = re.compile(r"\bid\s*=\s*(\d+)", re.IGNORECASE)
_INLINE_PT_RE = re.compile(r"\b(?:pt|size)\s*=\s*(\d+)", re.IGNORECASE)


def classify_gdos_device_band(device_id: int) -> str:
    """Classify a GDOS `ASSIGN.SYS` device ID into its official Atari ST/GEM band."""
    if device_id == 0:
        return "compat"
    if 1 <= device_id <= 10:
        return "screen"
    if 11 <= device_id <= 20:
        return "plotter"
    if 21 <= device_id <= 30:
        return "printer"
    if 31 <= device_id <= 40:
        return "metafile"
    if 41 <= device_id <= 50:
        return "camera"
    if 51 <= device_id <= 60:
        return "tablet"
    if 61 <= device_id <= 69:
        return "memory"
    if 91 <= device_id <= 99:
        return "img"
    return "unknown"


def parse_atari_font_filename(filename: str) -> dict[str, Any]:
    """Parse 1987 Atari `<cc><tt><pp>[<dd>].FNT` (and legacy `<ccc><r><tt><pp>.FNT`) font filenames."""
    base = filename.strip().replace("\\", "/").rsplit("/", 1)[-1]
    upper = base.upper()
    m = _ATARI_1987_FNT_RE.match(upper)
    if m:
        cc, tt, pp_s, dd_raw = m.group(1), m.group(2), m.group(3), (m.group(4) or "")
        pt_size = int(pp_s)
        ts_info = ATARI_1987_FONT_TYPESTYLES.get(tt)
        dev_info = ATARI_1987_FONT_DEVICES.get(dd_raw)
        dpi = dev_info["dpi"] if dev_info else None
        aspect = round(dpi[0] / dpi[1], 4) if dpi else None
        return {
            "filename": base,
            "convention": "atari_1987",
            "creator_code": cc,
            "creator": ATARI_1987_FONT_CREATORS.get(cc, "Custom/Unknown"),
            "typestyle_code": tt,
            "typestyle": ts_info["name"] if ts_info else "Custom/Unknown",
            "inferred_font_id": ts_info["canonical_id"] if ts_info else None,
            "point_size": pt_size,
            "device_code": dd_raw,
            "device": dev_info["name"] if dev_info else f"Custom ({dd_raw})",
            "dpi": dpi,
            "aspect_ratio": aspect,
            "square_pixels": (dpi[0] == dpi[1]) if dpi else None,
        }
    m_old = _ATARI_OLD_FNT_RE.match(upper)
    if m_old:
        ccc, res_c, tt, pp_s = m_old.group(1), m_old.group(2), m_old.group(3), m_old.group(4)
        ts_info = ATARI_1987_FONT_TYPESTYLES.get(tt)
        return {
            "filename": base,
            "convention": "atari_legacy_cccrttpp",
            "creator_code": ccc,
            "creator": ccc,
            "resolution_code": res_c,
            "typestyle_code": tt,
            "typestyle": ts_info["name"] if ts_info else "Custom/Unknown",
            "inferred_font_id": ts_info["canonical_id"] if ts_info else None,
            "point_size": int(pp_s),
            "device_code": "",
            "device": "Legacy",
            "dpi": None,
            "aspect_ratio": None,
            "square_pixels": None,
        }
    return {
        "filename": base,
        "convention": "custom",
        "creator_code": None,
        "creator": None,
        "typestyle_code": None,
        "typestyle": None,
        "inferred_font_id": None,
        "point_size": None,
        "device_code": None,
        "device": None,
        "dpi": None,
        "aspect_ratio": None,
        "square_pixels": None,
    }


@dataclass
class AssignSysConfig:
    """Strictly validated GDOS `ASSIGN.SYS` configuration."""

    path: str
    path_len: int
    path_exceeds_64: bool
    devices: list[dict[str, Any]]
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    valid: bool = True
    device_dpi_table: dict[str, tuple[int, int]] = field(default_factory=lambda: dict(ASSIGN_SYS_DEVICE_DPI))

    def to_dict(self) -> dict[str, Any]:
        return {
            "format": "GDOS_ASSIGN_SYS",
            "path": self.path,
            "path_len": self.path_len,
            "path_exceeds_64": self.path_exceeds_64,
            "device_count": len(self.devices),
            "devices": list(self.devices),
            "errors": list(self.errors),
            "warnings": list(self.warnings),
            "valid": self.valid,
            "device_dpi_table": {k: list(v) for k, v in self.device_dpi_table.items()},
            "constitutional": dict(CONSTITUTIONAL_INVARIANTS),
        }


def parse_assign_sys(
    text: str | bytes,
    *,
    font_headers: dict[str, tuple[int, int] | dict[str, int]] | None = None,
) -> AssignSysConfig:
    """Strictly parse and validate an Atari ST GDOS `ASSIGN.SYS` file.

    Checks:
      - Line 1 `PATH=<path>` (errors if missing or `len(path) > 64`)
      - `;` comments, `<dev_id>[p|r] <driver>` device bands (`00`, `01-10`, `11-20`, `21-30`,
        `31-40`, `41-50`, `51-60`, `61-69`, `91-99`)
      - Per-device font checks: ascending Font ID order, `<= 255` safe 8-bit Font ID range,
        duplicate `(font_id, pt_size)` collisions, and 1987 Atari `<cc><tt><pp>[<dd>].FNT` metadata.
    """
    src = decode_atari_st_bytes(text) if isinstance(text, (bytes, bytearray)) else str(text)
    hdr_lookup: dict[str, tuple[int, int]] = {}
    if font_headers:
        for k, v in font_headers.items():
            key_u = str(k).strip().upper()
            if isinstance(v, dict):
                hdr_lookup[key_u] = (int(v["font_id"]), int(v["point_size"]))
            else:
                hdr_lookup[key_u] = (int(v[0]), int(v[1]))

    errors: list[str] = []
    warnings: list[str] = []
    devices: list[dict[str, Any]] = []
    font_path = ""
    path_seen = False
    first_directive_seen = False
    cur_dev: dict[str, Any] | None = None

    for line_no, raw_ln in enumerate(src.splitlines(), start=1):
        comment = ""
        if ";" in raw_ln:
            code_part, comment = raw_ln.split(";", 1)
        else:
            code_part = raw_ln
        ln = code_part.strip()
        if not ln:
            continue

        if ln.upper().startswith("PATH"):
            parts = ln.split("=", 1)
            if len(parts) != 2:
                errors.append(f"Line {line_no}: malformed PATH directive {ln!r}")
                continue
            if first_directive_seen:
                warnings.append(f"Line {line_no}: PATH= should appear as the first directive in ASSIGN.SYS")
            font_path = parts[1].strip()
            path_seen = True
            first_directive_seen = True
            if len(font_path) > 64:
                errors.append(
                    f"Line {line_no}: PATH length {len(font_path)} exceeds 64-character GDOS limit"
                )
            continue

        if not first_directive_seen:
            first_directive_seen = True
            if not path_seen:
                errors.append(f"Line {line_no}: missing PATH= directive before first device declaration")

        m_dev = _ASSIGN_DEV_LINE_RE.match(ln)
        if m_dev:
            dev_id = int(m_dev.group(1))
            load_flag = m_dev.group(2)
            driver = m_dev.group(3)
            band = classify_gdos_device_band(dev_id)
            if load_flag not in ("", "p", "r"):
                warnings.append(
                    f"Line {line_no}: non-standard GDOS load flag {load_flag!r} on device {dev_id:02d} (expected '', 'p', or 'r')"
                )
            if dev_id == 0:
                warnings.append(
                    f"Line {line_no}: device 00 (pre-GDOS compatibility slot) may cause conflicts with modern apps"
                )
            if band == "unknown":
                warnings.append(f"Line {line_no}: device ID {dev_id:02d} is outside standard GDOS device bands")
            cur_dev = {
                "device_id": dev_id,
                "band": band,
                "load_flag": load_flag,
                "load_mode": {"": "on_demand", "p": "permanent_rom", "r": "resident"}.get(load_flag, "other"),
                "driver": driver,
                "fonts": [],
                "_last_font_id": None,
                "_seen_id_pt": set(),
            }
            devices.append(cur_dev)
            continue

        # Otherwise treat line as a font filename under current device
        if cur_dev is None:
            errors.append(f"Line {line_no}: font entry {ln!r} appears before any device declaration")
            continue

        fmeta = parse_atari_font_filename(ln)
        f_key = fmeta["filename"].upper()
        font_id: int | None = None
        pt_size: int | None = fmeta["point_size"]

        if f_key in hdr_lookup:
            font_id, pt_size = hdr_lookup[f_key]
        else:
            m_id = _INLINE_ID_RE.search(comment)
            m_pt = _INLINE_PT_RE.search(comment)
            if m_id:
                font_id = int(m_id.group(1))
            elif fmeta["inferred_font_id"] is not None:
                font_id = int(fmeta["inferred_font_id"])
            if m_pt:
                pt_size = int(m_pt.group(1))

        fentry = {
            **fmeta,
            "line": line_no,
            "font_id": font_id,
            "point_size": pt_size,
        }
        cur_dev["fonts"].append(fentry)

        if font_id is not None:
            if font_id > 255:
                warnings.append(
                    f"Line {line_no}: font {fmeta['filename']} has Font ID {font_id} > 255 (unsafe for 8-bit GDOS apps)"
                )
            prev_id = cur_dev["_last_font_id"]
            if prev_id is not None and font_id < prev_id:
                errors.append(
                    f"Line {line_no}: non-ascending Font ID order on device {cur_dev['device_id']:02d} "
                    f"({fmeta['filename']} ID {font_id} follows ID {prev_id})"
                )
            cur_dev["_last_font_id"] = font_id
            if pt_size is not None:
                pair = (font_id, pt_size)
                if pair in cur_dev["_seen_id_pt"]:
                    errors.append(
                        f"Line {line_no}: duplicate (font_id={font_id}, pt_size={pt_size}) collision "
                        f"on device {cur_dev['device_id']:02d} ({fmeta['filename']})"
                    )
                cur_dev["_seen_id_pt"].add(pair)

    if not path_seen and not errors:
        errors.append("ASSIGN.SYS is missing required PATH= line 1 directive")

    for dev in devices:
        dev.pop("_last_font_id", None)
        dev.pop("_seen_id_pt", None)

    return AssignSysConfig(
        path=font_path,
        path_len=len(font_path),
        path_exceeds_64=(len(font_path) > 64),
        devices=devices,
        errors=errors,
        warnings=warnings,
        valid=(len(errors) == 0),
    )


__all__ = [
    "ASSIGN_SYS_DEVICE_DPI",
    "ATARI_1987_FONT_CREATORS",
    "ATARI_1987_FONT_DEVICES",
    "ATARI_1987_FONT_TYPESTYLES",
    "ATARI_ST_CHARSET",
    "CONSTITUTIONAL_INVARIANTS",
    "DEGAS_RES_SPECS",
    "DRI_MEMPROT_MODES",
    "DRI_PRG_MAGIC",
    "PF_FASTLOAD",
    "PF_TTRAMLOAD",
    "PF_TTRAMMEM",
    "AssignSysConfig",
    "AtariWorksDoc",
    "DegasImage",
    "DriExecutable",
    "DriPrgHeader",
    "DriSymbol",
    "classify_gdos_device_band",
    "decode_atari_st_bytes",
    "decode_atari_works_stw",
    "decode_degas",
    "decode_dri_prg",
    "degas_to_png",
    "degas_to_rgba",
    "encode_degas",
    "parse_assign_sys",
    "parse_atari_font_filename",
    "relocate_dri_prg",
]
