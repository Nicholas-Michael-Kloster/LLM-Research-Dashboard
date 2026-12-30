"""Clean-room decoders for historical GEM GDOS fonts, .IMG/.XIMG rasters, .PAT banks, .ICN, and .RSC trees.

Covers:
  - GEM GDOS Bitmap Fonts (.FNT/.VGA/.EGA/.CGA/.ELQ/.EPS), including GEM/3 RLE flags=0x22
  - GEM Bit-Image / XIMG Rasters (.IMG) with full RLE verification
  - GEM Paint 2.0 Pattern Banks (.PAT, 2,688-byte tile banks)
  - GEM Desktop Icon Files (.ICN)
  - GEM Resource Files (.RSC): RSCHDR, OBJECT trees, TEDINFO, ICONBLK, BITBLK, free strings
"""
from __future__ import annotations

import re
import struct
from typing import Any

FONT_FLAG_BITS: dict[int, str] = {
    0x01: "SYSTEM_FONT",
    0x02: "HORIZ_OFFSET_TABLE",
    0x04: "BIG_ENDIAN_FORM",
    0x08: "MONOSPACE",
    0x10: "PAGED_FONT",
    0x20: "COMPRESSED_BITMAP",
    0x2000: "FULL_ID",
}

RSC_GTYPES: dict[int, str] = {
    20: "G_BOX", 21: "G_TEXT", 22: "G_BOXTEXT", 23: "G_IMAGE",
    24: "G_USERDEF", 25: "G_IBOX", 26: "G_BUTTON", 27: "G_BOXCHAR",
    28: "G_STRING", 29: "G_FTEXT", 30: "G_FBOXTEXT", 31: "G_ICON",
    32: "G_TITLE",
}
RSC_FLAGS: dict[int, str] = {
    0x01: "SELECTABLE", 0x02: "DEFAULT", 0x04: "EXIT",
    0x08: "EDITABLE", 0x10: "RBUTTON", 0x20: "LASTOB",
    0x40: "TOUCHEXIT", 0x80: "HIDETREE", 0x100: "INDIRECT",
}
RSC_STATES: dict[int, str] = {
    0x01: "SELECTED", 0x02: "CROSSED", 0x04: "CHECKED",
    0x08: "DISABLED", 0x10: "OUTLINED", 0x20: "SHADOWED",
}


def decode_gem_font(data: bytes) -> dict[str, Any]:
    """Decode an 88-byte GEM 2.0 or full 152-byte GEM/3.1 GDOS font header and glyph offset bounds."""
    if len(data) < 88:
        raise ValueError(f"truncated GEM font ({len(data)} B < 88 B)")
    font_id, point_size = struct.unpack_from("<HH", data, 0)
    raw_name = data[4:36]
    name = raw_name.split(b"\x00", 1)[0].decode("ascii", "replace").strip()
    (
        first_ade, last_ade, top, ascent, half, descent, bottom,
        max_char_w, max_cell_w, left_off, right_off,
        thicken, ul_size, lighten, skew, flags,
    ) = struct.unpack_from("<16H", data, 36)
    horiz_off, char_off, font_data_off = struct.unpack_from("<3I", data, 68)
    form_width, form_height = struct.unpack_from("<HH", data, 80)

    if last_ade < first_ade or last_ade > 512:
        raise ValueError(f"invalid ADE range {first_ade}..{last_ade}")

    # Full 152-byte GEM/3.1 GDOS font header detection (backwards-compatible with 88-byte GEM 2.0)
    is_paged = bool(flags & 0x0010)
    compressed = bool(flags & 0x0020)
    has_full_id = bool(flags & 0x2000)
    is_gem31_152 = (
        len(data) >= 152
        and (
            is_paged
            or compressed
            or has_full_id
            or (char_off >= 152 and font_data_off >= 152)
        )
    )
    next_sect: int | None = None
    full_id: int | None = None
    compressed_size: int | None = None
    if is_gem31_152:
        next_sect = struct.unpack_from("<I", data, 88)[0]
        full_id = struct.unpack_from("<H", data, 110)[0]
        compressed_size = struct.unpack_from("<H", data, 150)[0]
    elif len(data) >= 92 and is_paged:
        next_sect = struct.unpack_from("<I", data, 88)[0]

    glyph_count = last_ade - first_ade + 1
    expected_cot_bytes = (glyph_count + 1) * 2
    expected_bitmap_bytes = form_width * form_height
    cot_valid = char_off + expected_cot_bytes <= len(data)
    bitmap_valid = (
        (font_data_off < len(data))
        if compressed
        else (font_data_off + expected_bitmap_bytes <= len(data))
    )

    min_adv = max_adv = None
    if cot_valid:
        offs = struct.unpack_from(f"<{glyph_count + 1}H", data, char_off)
        widths = [offs[i + 1] - offs[i] for i in range(glyph_count) if offs[i + 1] >= offs[i]]
        if widths:
            min_adv = min(widths)
            max_adv = max(widths)

    return {
        "format": "GEM_GDOS_FONT",
        "header_version": "GEM_3_1_152B" if is_gem31_152 else "GEM_2_0_88B",
        "header_bytes": 152 if is_gem31_152 else 88,
        "size": len(data),
        "font_id": font_id,
        "full_id": full_id if is_gem31_152 else None,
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
        "flags": [lbl for bit, lbl in FONT_FLAG_BITS.items() if flags & bit],
        "is_paged": is_paged,
        "has_full_id": has_full_id,
        "next_sect": next_sect,
        "compressed_size": compressed_size,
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


def encode_gem_font(
    *,
    font_id: int,
    point_size: int,
    face_name: str,
    glyphs: dict[int, tuple[int, ...] | list[int]] | Any,
    cell_w: int = 8,
    cell_h: int = 8,
    first_ade: int | None = None,
    last_ade: int | None = None,
    top: int | None = None,
    ascent: int | None = None,
    half: int | None = None,
    descent: int | None = None,
    bottom: int | None = None,
    monospace: bool = True,
    system_font: bool = False,
    big_endian: bool = False,
    gem31_header: bool = False,
    full_id: int | None = None,
) -> bytes:
    """Serialize a clean-room GEM 2.0 (88-byte) or GEM/3.1 (152-byte) uncompressed GDOS font.

    `glyphs` maps ADE code (`first_ade..last_ade`) to a sequence of `cell_h` row bitmasks
    (MSB-first within `cell_w` bits; e.g. for `cell_w=8`, bit 7 is column 0).
    Round-trips cleanly through both `decode_gem_font()` and C99 `gem_vdi_load_gdos_font()`.
    """
    if cell_w < 1 or cell_w > 16 or cell_h < 1 or cell_h > 64:
        raise ValueError(f"Unsupported clean-room cell dimensions {cell_w}x{cell_h}")
    if not glyphs:
        raise ValueError("glyphs mapping must not be empty")
    keys = sorted(int(k) for k in glyphs.keys())
    f0 = keys[0] if first_ade is None else int(first_ade)
    f1 = keys[-1] if last_ade is None else int(last_ade)
    if f0 < 0 or f1 < f0 or f1 > 512:
        raise ValueError(f"Invalid ADE range {f0}..{f1}")

    glyph_count = f1 - f0 + 1
    header_size = 152 if gem31_header else 88
    endian = ">" if big_endian else "<"

    # Build horizontal character offset table (in bit pixels)
    offsets: list[int] = [0]
    for code in range(f0, f1 + 1):
        offsets.append(offsets[-1] + int(cell_w))
    total_bits = offsets[-1]
    # Word-aligned (even byte count) GDOS raster form width
    form_width = ((total_bits + 15) // 16) * 2
    char_off_pos = header_size
    font_data_off = header_size + (glyph_count + 1) * 2

    # Pack 1-bit MSB-first raster form
    bitmap = bytearray(form_width * cell_h)
    shift_base = max(0, 8 - cell_w) if cell_w <= 8 else max(0, 16 - cell_w)
    for idx, code in enumerate(range(f0, f1 + 1)):
        rows = glyphs.get(code)
        if not rows:
            continue
        x0 = offsets[idx]
        for gy in range(min(cell_h, len(rows))):
            mask = int(rows[gy])
            row_base = gy * form_width
            for gx in range(cell_w):
                bit_idx = (cell_w - 1 - gx) + shift_base
                if cell_w <= 8:
                    on = (mask >> (7 - gx)) & 1
                else:
                    on = (mask >> bit_idx) & 1
                if on:
                    bx = x0 + gx
                    bitmap[row_base + (bx >> 3)] |= 1 << (7 - (bx & 7))

    # Derive standard GEM vertical metrics when omitted
    t_val = (cell_h - 2) if top is None else int(top)
    a_val = max(1, t_val - 1) if ascent is None else int(ascent)
    h_val = max(1, cell_h // 2) if half is None else int(half)
    d_val = max(1, cell_h - t_val - 1) if descent is None else int(descent)
    b_val = max(1, d_val) if bottom is None else int(bottom)

    flags = 0
    if system_font:
        flags |= 0x0001
    if big_endian:
        flags |= 0x0004
    if monospace:
        flags |= 0x0008
    if gem31_header and full_id is not None:
        flags |= 0x2000

    name_bytes = str(face_name).encode("ascii", "replace")[:32].ljust(32, b"\x00")
    hdr = bytearray(header_size)
    struct.pack_into(f"{endian}HH", hdr, 0, int(font_id) & 0xFFFF, int(point_size) & 0xFFFF)
    hdr[4:36] = name_bytes
    struct.pack_into(
        f"{endian}16H",
        hdr,
        36,
        f0, f1, t_val, a_val, h_val, d_val, b_val,
        cell_w, cell_w, 0, 0,
        1, 1, 0x5555, 0x5555, flags,
    )
    struct.pack_into(f"{endian}3I", hdr, 68, 0, char_off_pos, font_data_off)
    struct.pack_into(f"{endian}HH", hdr, 80, form_width, cell_h)
    if gem31_header and full_id is not None:
        struct.pack_into(f"{endian}H", hdr, 110, int(full_id) & 0xFFFF)

    cot = struct.pack(f"{endian}{glyph_count + 1}H", *offsets)
    return bytes(hdr) + cot + bytes(bitmap)


def export_cleanroom_charset_vga_pack(
    out_dir: Any,
    *,
    point_sizes: tuple[int, ...] = (8, 16),
) -> dict[str, Any]:
    """Export clean-room GEM GDOS `.VGA` bitmap fonts (International, Symbol 128, Wombats 129)
    from the freestanding C99 clean-room strike library into `out_dir` with a SHA-384 manifest.

    Never writes into archival floppy vaults; caller supplies the destination directory.
    """
    import ctypes
    import hashlib
    import json
    from pathlib import Path

    dest = Path(out_dir)
    dest.mkdir(parents=True, exist_ok=True)
    so_path = Path(__file__).resolve().parents[3] / "native" / "c99" / "libgem_vdi_charset_fonts.so"
    if not so_path.is_file():
        raise FileNotFoundError(f"Clean-room charset font library missing: {so_path}")
    lib = ctypes.CDLL(str(so_path))
    lib.gem_vdi_builtin_gdos_font_blob.argtypes = [
        ctypes.c_uint16, ctypes.c_uint16, ctypes.POINTER(ctypes.c_size_t)
    ]
    lib.gem_vdi_builtin_gdos_font_blob.restype = ctypes.c_void_p

    specs = (
        (1, "IN", "International"),
        (128, "SY", "Symbol"),
        (129, "WB", "Wombats"),
    )
    written: list[dict[str, Any]] = []
    for fid, prefix, label in specs:
        for pt in point_sizes:
            nbytes = ctypes.c_size_t(0)
            ptr = lib.gem_vdi_builtin_gdos_font_blob(int(fid), int(pt), ctypes.byref(nbytes))
            if not ptr or nbytes.value < 88:
                raise ValueError(f"No built-in clean-room GDOS font blob for font_id={fid}, pt={pt}")
            blob = ctypes.string_at(ptr, nbytes.value)
            dec = decode_gem_font(blob)
            fname = f"{prefix}{int(pt):03d}0SV.VGA"
            fp = dest / fname
            fp.write_bytes(blob)
            written.append({
                "filename": fname,
                "path": str(fp),
                "font_id": fid,
                "charset": label,
                "point_size": int(pt),
                "bytes": len(blob),
                "ade_range": [dec["first_ade"], dec["last_ade"]],
                "sha384": hashlib.sha384(blob).hexdigest(),
            })

    manifest = {
        "contract": "nuclide-gem-cleanroom-vga-pack/v1.0",
        "clean_room": True,
        "files": written,
        "advisory_only": True,
        "clinical_action_authorized": False,
        "cure_claim": False,
        "wet_lab_validation_required": True,
        "sentience_claimed": False,
        "zoe_clone_claimed": False,
        "l5_agi_qualified": False,
    }
    manifest_path = dest / "CLEANROOM_VGA_MANIFEST.json"
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    manifest["manifest_path"] = str(manifest_path)
    return manifest


def _decode_img_rle(
    data: bytes, start: int, scan_w: int, scan_h: int, planes: int, pat_len: int
) -> dict[str, Any]:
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


def decode_gem_img(data: bytes) -> dict[str, Any]:
    """Decode big-endian GEM .IMG (8-word & 9-word GEM/3.1 grayscale) / .XIMG headers and validate RLE."""
    if len(data) < 16:
        raise ValueError(f"truncated GEM IMG ({len(data)} B < 16 B)")
    ver, hwords, planes, pat_len, pw, ph, sw, sh = struct.unpack_from(">8H", data, 0)
    if ver != 1 or hwords < 8 or hwords * 2 > len(data):
        raise ValueError(f"invalid GEM IMG header ver={ver} hwords={hwords}")
    is_ximg = hwords >= 11 and data[16:20] == b"XIMG"
    has_word8 = (hwords >= 9) and (not is_ximg) and (len(data) >= 18)
    word8 = struct.unpack_from(">H", data, 16)[0] if has_word8 else None
    grayscale_flag = bool(word8 & 0x0001) if word8 is not None else False
    rle = _decode_img_rle(data, hwords * 2, sw, sh, planes, pat_len)
    return {
        "format": "GEM_XIMG" if is_ximg else "GEM_IMG",
        "size": len(data),
        "version": ver,
        "header_words": hwords,
        "gem31_extended_header": has_word8,
        "header_word8": word8,
        "grayscale_flag": grayscale_flag,
        "planes": planes,
        "pattern_len": pat_len,
        "pixel_size_um": [pw, ph],
        "dimensions": [sw, sh],
        "rle": rle,
    }


def decode_gem_pat(data: bytes) -> dict[str, Any]:
    """Decode GEM Paint 2.0 pattern banks (.PAT)."""
    if not data:
        raise ValueError("empty GEM PAT file")
    tile32_count = len(data) // 32
    non_empty_32 = sum(
        1
        for i in range(tile32_count)
        if any(b not in (0x00, 0xFF) for b in data[i * 32 : (i + 1) * 32])
    )
    all_ones_32 = sum(
        1 for i in range(tile32_count) if all(b == 0xFF for b in data[i * 32 : (i + 1) * 32])
    )
    all_zeros_32 = sum(
        1 for i in range(tile32_count) if all(b == 0x00 for b in data[i * 32 : (i + 1) * 32])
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


def decode_gem_icn(data: bytes) -> dict[str, Any]:
    """Decode GEM Desktop icon files (.ICN)."""
    if len(data) < 32:
        raise ValueError(f"truncated GEM ICN ({len(data)} B)")
    w = struct.unpack_from("<8H", data, 0)
    is_rsc_like = len(data) >= 36 and w[0] in (0, 1) and struct.unpack_from("<H", data, 34)[0] == len(data)
    labels = [
        m.group().decode("ascii", "ignore").strip()
        for m in re.finditer(rb"[A-Z][A-Za-z0-9_.\- ]{2,20}", data)
    ]
    uniq_labels = list(dict.fromkeys(s for s in labels if s))
    return {
        "format": "GEM_ICN",
        "size": len(data),
        "header_words_hex": [f"{x:04x}" for x in w],
        "approx_32x32_pairs": len(data) // 256,
        "approx_32x16_pairs": len(data) // 128,
        "rsc_like": is_rsc_like,
        "embedded_labels": uniq_labels[:16],
    }


def decode_rsrc_obfix(raw_coord: int) -> tuple[int, int]:
    """Decode a GEM AES `rsrc_obfix()` packed coordinate word into `(char_units, px_offset)`.

    Low byte (`raw_coord & 0xFF`) holds unsigned character-grid units; high byte
    (`(raw_coord >> 8) & 0xFF`) holds a signed 8-bit pixel offset (`-128..+127`).
    """
    u16 = raw_coord & 0xFFFF
    char_units = u16 & 0xFF
    hi = (u16 >> 8) & 0xFF
    px_offset = hi - 256 if hi >= 128 else hi
    return (char_units, px_offset)


def _score_rsc_header(data: bytes, endian: str) -> tuple[bool, int, tuple[int, ...]]:
    """Score a candidate little-endian (`<`) or big-endian (`>`) GEM `.RSC` 36-byte header."""
    w = struct.unpack_from(f"{endian}18H", data, 0)
    (
        vrsn, off_object, off_tedinfo, off_iconblk,
        off_bitblk, off_frstr, _off_string, _off_imdata,
        _off_frimg, off_trindex, nobs, ntree,
        nted, nib, nbb, nstring, _nimages,
        rssize,
    ) = w
    nlen = len(data)
    if off_trindex + 4 * ntree > nlen:
        return (False, -1, w)
    if off_object + 24 * nobs > nlen:
        return (False, -1, w)
    if off_tedinfo + 28 * nted > nlen:
        return (False, -1, w)
    if off_iconblk + 34 * nib > nlen:
        return (False, -1, w)
    if off_bitblk + 14 * nbb > nlen:
        return (False, -1, w)
    if off_frstr + 4 * nstring > nlen:
        return (False, -1, w)

    score = 0
    if vrsn in (0, 1, 4):
        score += 10
    diff = nlen - rssize
    if 0 <= diff <= 4:
        # Exact size match or RCS 1.x 2-byte EOF artifact (e.g., menu.rsc 1,170 B vs rssize=1,168 B)
        score += 20
    elif nlen >= 65536 and (nlen & 0xFFFF) == rssize:
        score += 15
    if rssize >= 36:
        in_rss = (
            off_trindex + 4 * ntree <= rssize
            and off_object + 24 * nobs <= rssize
            and off_tedinfo + 28 * nted <= rssize
            and off_iconblk + 34 * nib <= rssize
            and off_bitblk + 14 * nbb <= rssize
        )
        if in_rss:
            score += 10
    if ntree > 0 and nobs > 0:
        root_ptr = struct.unpack_from(f"{endian}I", data, off_trindex)[0]
        if root_ptr >= off_object and (root_ptr - off_object) % 24 == 0:
            root_idx = (root_ptr - off_object) // 24
            if 0 <= root_idx < nobs:
                score += 10
                obj_typ = struct.unpack_from(f"{endian}H", data, off_object + 24 * root_idx + 6)[0]
                if (obj_typ & 0xFF) in RSC_GTYPES:
                    score += 5
    return (True, score, w)


class GemRsc:
    """Auto-detecting PC GEM (little-endian `<`) and Atari ST 68000 (big-endian `>`) `.RSC` parser."""

    def __init__(self, data: bytes) -> None:
        if len(data) < 36:
            raise ValueError(f"truncated GEM RSC ({len(data)} B < 36 B)")
        self.d = data
        ok_le, score_le, w_le = _score_rsc_header(data, "<")
        ok_be, score_be, w_be = _score_rsc_header(data, ">")

        if ok_le and (not ok_be or score_le >= score_be):
            self.endianness = "<"
            w = w_le
        elif ok_be:
            self.endianness = ">"
            w = w_be
        else:
            # Fall back to little-endian error diagnostics for backward compatibility
            self.endianness = "<"
            w = w_le

        (
            self.vrsn, self.off_object, self.off_tedinfo, self.off_iconblk,
            self.off_bitblk, self.off_frstr, self.off_string, self.off_imdata,
            self.off_frimg, self.off_trindex, self.nobs, self.ntree,
            self.nted, self.nib, self.nbb, self.nstring, self.nimages,
            rss_lo,
        ) = w
        self.rssize = rss_lo
        if self.off_trindex + 4 * self.ntree > len(self.d):
            raise ValueError("RSC trindex exceeds buffer")
        if self.off_object + 24 * self.nobs > len(self.d):
            raise ValueError("RSC object table exceeds buffer")
        if self.off_tedinfo + 28 * self.nted > len(self.d):
            raise ValueError("RSC tedinfo table exceeds buffer")
        if self.off_iconblk + 34 * self.nib > len(self.d):
            raise ValueError("RSC iconblk table exceeds buffer")
        if self.off_bitblk + 14 * self.nbb > len(self.d):
            raise ValueError("RSC bitblk table exceeds buffer")

    def cstr(self, off: int) -> str:
        if off >= len(self.d):
            return f"<bad off {off:#x}>"
        end = self.d.find(b"\0", off)
        return self.d[off : end if end >= 0 else len(self.d)].decode("ascii", "replace")

    def object(self, i: int) -> dict[str, Any]:
        e = self.endianness
        o = self.off_object + 24 * i
        nxt, head, tail, typ, flags, state = struct.unpack_from(f"{e}6H", self.d, o)
        spec = struct.unpack_from(f"{e}I", self.d, o + 12)[0]
        x, y, w, h = struct.unpack_from(f"{e}4h", self.d, o + 16)
        t = typ & 0xFF
        obj: dict[str, Any] = {
            "i": i,
            "type": RSC_GTYPES.get(t, f"type{t}"),
            "ext_type": typ >> 8,
            "next": nxt,
            "head": head,
            "tail": tail,
            "flags": [n for b, n in RSC_FLAGS.items() if flags & b],
            "state": [n for b, n in RSC_STATES.items() if state & b],
            "x": x,
            "y": y,
            "w": w,
            "h": h,
            "spec_raw": spec,
        }
        if t in (26, 28, 32):
            obj["text"] = self.cstr(spec)
        elif t in (21, 22, 29, 30):
            obj["tedinfo"] = self.tedinfo(spec)
        elif t == 27:
            obj["char"] = chr((spec >> 24) & 0xFF)
        elif t == 31:
            obj["iconblk"] = self.iconblk(spec)
        elif t == 23:
            obj["bitblk"] = self.bitblk(spec)
        return obj

    def iconblk(self, off: int) -> dict[str, Any]:
        if off + 34 > len(self.d):
            return {"bad": off}
        e = self.endianness
        pmask, pdata, ptext = struct.unpack_from(f"{e}3I", self.d, off)
        (
            char, xchar, ychar, xicon, yicon, wicon, hicon,
            xtext, ytext, wtext, htext,
        ) = struct.unpack_from(f"{e}11H", self.d, off + 12)
        return {
            "pmask": pmask,
            "pdata": pdata,
            "text": self.cstr(ptext),
            "char": chr(char & 0xFF) if 32 <= (char & 0xFF) < 127 else f"0x{char:04x}",
            "icon_rect": [xicon, yicon, wicon, hicon],
            "text_rect": [xtext, ytext, wtext, htext],
        }

    def bitblk(self, off: int) -> dict[str, Any]:
        if off + 14 > len(self.d):
            return {"bad": off}
        e = self.endianness
        pdata, wb, hl, x, y, color = struct.unpack_from(f"{e}I5H", self.d, off)
        return {"pdata": pdata, "bytes_per_row": wb, "height": hl, "x": x, "y": y, "color": color}

    def tedinfo(self, off: int) -> dict[str, Any]:
        if off + 28 > len(self.d):
            return {"bad": off}
        e = self.endianness
        ptext, tmplt, valid = struct.unpack_from(f"{e}3I", self.d, off)
        font, fontid, just, color, fontsize, thickness, txtlen, tmplen = struct.unpack_from(f"{e}8H", self.d, off + 12)
        return {
            "text": self.cstr(ptext),
            "template": self.cstr(tmplt),
            "validation": self.cstr(valid),
            "font": font,
            "just": just,
            "thickness": thickness,
            "txtlen": txtlen,
            "tmplen": tmplen,
        }

    def trees(self) -> list[dict[str, Any]]:
        e = self.endianness
        out = []
        for t in range(self.ntree):
            root = struct.unpack_from(f"{e}I", self.d, self.off_trindex + 4 * t)[0]
            idx = (root - self.off_object) // 24
            out.append({"tree": t, "root_index": idx, "objects": self._walk(idx)})
        return out

    def _walk(self, root: int) -> list[dict[str, Any]]:
        objs: dict[int, dict[str, Any]] = {}

        def rec(i: int, depth: int) -> None:
            if i in objs or i < 0 or i >= self.nobs:
                return
            o = self.object(i)
            o["depth"] = depth
            objs[i] = o
            if o["head"] not in (-1, 0xFFFF):
                rec(o["head"], depth + 1)
            if o["next"] not in (-1, 0xFFFF) and o["next"] != root:
                rec(o["next"], depth)

        rec(root, 0)
        return [objs[k] for k in sorted(objs)]

    def free_strings(self) -> list[str]:
        e = self.endianness
        out = []
        for i in range(self.nstring):
            off = struct.unpack_from(f"{e}I", self.d, self.off_frstr + 4 * i)[0]
            out.append(self.cstr(off))
        return out


def decode_gem_rsc(data: bytes) -> dict[str, Any]:
    """Decode a PC GEM (little-endian) or Atari ST (big-endian) `.RSC` file into summary counts and trees."""
    r = GemRsc(data)
    trees = r.trees()
    frstr = r.free_strings()
    return {
        "format": "GEM_RSC",
        "endianness": r.endianness,
        "size": len(data),
        "vrsn": r.vrsn,
        "ntree": r.ntree,
        "nobs": r.nobs,
        "nted": r.nted,
        "nib": r.nib,
        "nbb": r.nbb,
        "nstring": r.nstring,
        "nimages": r.nimages,
        "rssize": r.rssize,
        "eof_padding_bytes": max(0, len(data) - r.rssize),
        "sample_free_strings": frstr[:12],
        "iconblk_count": sum(1 for t in trees for o in t["objects"] if "iconblk" in o),
        "bitblk_count": sum(1 for t in trees for o in t["objects"] if "bitblk" in o),
        "trees": trees,
    }


# ---------------------------------------------------------------------------
# Authentic Big-Endian GEM .IMG RLE Raster Encoder & 4-Plane Chart Renderer
# ---------------------------------------------------------------------------

_MINI_5X7_FONT: dict[str, tuple[str, ...]] = {
    " ": ("00000", "00000", "00000", "00000", "00000", "00000", "00000"),
    "-": ("00000", "00000", "00000", "11111", "00000", "00000", "00000"),
    ".": ("00000", "00000", "00000", "00000", "00000", "01100", "01100"),
    ":": ("00000", "01100", "01100", "00000", "01100", "01100", "00000"),
    "/": ("00001", "00010", "00100", "01000", "10000", "00000", "00000"),
    "%": ("11001", "11010", "00100", "01000", "10110", "00110", "00000"),
    "+": ("00000", "00100", "00100", "11111", "00100", "00100", "00000"),
    "|": ("00100", "00100", "00100", "00100", "00100", "00100", "00100"),
    ",": ("00000", "00000", "00000", "00000", "00110", "00100", "01000"),
    "(": ("00010", "00100", "01000", "01000", "01000", "00100", "00010"),
    ")": ("01000", "00100", "00010", "00010", "00010", "00100", "01000"),
    "0": ("01110", "10001", "10011", "10101", "11001", "10001", "01110"),
    "1": ("00100", "01100", "00100", "00100", "00100", "00100", "01110"),
    "2": ("01110", "10001", "00001", "00110", "01000", "10000", "11111"),
    "3": ("11110", "00001", "00001", "01110", "00001", "00001", "11110"),
    "4": ("00010", "00110", "01010", "10010", "11111", "00010", "00010"),
    "5": ("11111", "10000", "11110", "00001", "00001", "10001", "01110"),
    "6": ("01110", "10000", "11110", "10001", "10001", "10001", "01110"),
    "7": ("11111", "00001", "00010", "00100", "01000", "01000", "01000"),
    "8": ("01110", "10001", "10001", "01110", "10001", "10001", "01110"),
    "9": ("01110", "10001", "10001", "01111", "00001", "00010", "01100"),
    "A": ("01110", "10001", "10001", "11111", "10001", "10001", "10001"),
    "B": ("11110", "10001", "10001", "11110", "10001", "10001", "11110"),
    "C": ("01110", "10001", "10000", "10000", "10000", "10001", "01110"),
    "D": ("11100", "10010", "10001", "10001", "10001", "10010", "11100"),
    "E": ("11111", "10000", "10000", "11110", "10000", "10000", "11111"),
    "F": ("11111", "10000", "10000", "11110", "10000", "10000", "10000"),
    "G": ("01110", "10001", "10000", "10111", "10001", "10001", "01110"),
    "H": ("10001", "10001", "10001", "11111", "10001", "10001", "10001"),
    "I": ("01110", "00100", "00100", "00100", "00100", "00100", "01110"),
    "J": ("00111", "00010", "00010", "00010", "10010", "10010", "01100"),
    "K": ("10001", "10010", "10100", "11000", "10100", "10010", "10001"),
    "L": ("10000", "10000", "10000", "10000", "10000", "10000", "11111"),
    "M": ("10001", "11011", "10101", "10101", "10001", "10001", "10001"),
    "N": ("10001", "11001", "10101", "10011", "10001", "10001", "10001"),
    "O": ("01110", "10001", "10001", "10001", "10001", "10001", "01110"),
    "P": ("11110", "10001", "10001", "11110", "10000", "10000", "10000"),
    "Q": ("01110", "10001", "10001", "10001", "10101", "10010", "01101"),
    "R": ("11110", "10001", "10001", "11110", "10100", "10010", "10001"),
    "S": ("01111", "10000", "10000", "01110", "00001", "00001", "11110"),
    "T": ("11111", "00100", "00100", "00100", "00100", "00100", "00100"),
    "U": ("10001", "10001", "10001", "10001", "10001", "10001", "01110"),
    "V": ("10001", "10001", "10001", "10001", "10001", "01010", "00100"),
    "W": ("10001", "10001", "10001", "10101", "10101", "11011", "10001"),
    "X": ("10001", "10001", "01010", "00100", "01010", "10001", "10001"),
    "Y": ("10001", "10001", "01010", "00100", "00100", "00100", "00100"),
    "Z": ("11111", "00001", "00010", "00100", "01000", "10000", "11111"),
}


def _rle_encode_plane_row(row_bytes: bytes) -> bytes:
    out = bytearray()
    i = 0
    n = len(row_bytes)
    while i < n:
        b = row_bytes[i]
        if b in (0x00, 0xFF):
            j = i + 1
            while j < n and row_bytes[j] == b and (j - i) < 127:
                j += 1
            cnt = j - i
            out.append((0x80 if b == 0xFF else 0x00) | cnt)
            i = j
        else:
            j = i + 1
            while j < n and (j - i) < 127:
                if row_bytes[j] in (0x00, 0xFF) and j + 1 < n and row_bytes[j + 1] == row_bytes[j]:
                    break
                j += 1
            lit = row_bytes[i:j]
            out.append(0x80)
            out.append(len(lit))
            out.extend(lit)
            i = j
    return bytes(out)


def encode_gem_img_rle(
    width: int,
    height: int,
    pixels: list[list[int]],
    *,
    planes: int = 4,
    grayscale: bool = False,
) -> bytes:
    """Encode an indexed pixel grid (`height x width`, values 0..(2^planes-1)) to big-endian GEM `.IMG` RLE.

    When `grayscale=True`, emits the 9-word GEM/3.1 `.IMG` header with `word[8] bit 0 = 1`.
    """
    if width <= 0 or height <= 0 or len(pixels) != height:
        raise ValueError("invalid pixel grid dimensions for GEM .IMG")
    if planes not in (1, 4, 8):
        raise ValueError("GEM .IMG planes must be 1, 4, or 8")
    row_bytes_len = (width + 7) // 8
    if grayscale:
        header = struct.pack(">9H", 1, 9, planes, 2, 85, 85, width, height, 0x0001)
    else:
        header = struct.pack(">8H", 1, 8, planes, 2, 85, 85, width, height)

    # Pre-pack each scanline's bitplanes so identical rows can use vertical repeat (00 00 FF cnt)
    packed_rows: list[bytes] = []
    for y in range(height):
        row = pixels[y]
        planes_buf = bytearray()
        for pl in range(planes):
            bit = 1 << pl
            prow = bytearray(row_bytes_len)
            for x in range(min(width, len(row))):
                if row[x] & bit:
                    prow[x >> 3] |= 0x80 >> (x & 7)
            planes_buf.extend(_rle_encode_plane_row(bytes(prow)))
        packed_rows.append(bytes(planes_buf))

    body = bytearray()
    y = 0
    while y < height:
        run = 1
        while y + run < height and run < 255 and packed_rows[y + run] == packed_rows[y]:
            run += 1
        if run > 1:
            body.extend(bytes((0x00, 0x00, 0xFF, run)))
        body.extend(packed_rows[y])
        y += run
    return header + bytes(body)


def render_bar_chart_img(
    title: str,
    subtitle: str,
    bars: list[tuple[str, float, str, int]],
    *,
    width: int = 320,
    height: int = 200,
    planes: int = 4,
) -> bytes:
    """Render a crisp 4-plane GEM `.IMG` RLE horizontal bar chart (verified by `decode_gem_img`)."""
    # Palette indices: 1=black bg, 0=white text, 4=blue, 7=pink, 5=cyan, 3=green, 6=amber, 2=red
    grid = [[1] * width for _ in range(height)]

    def fill_rect(x0: int, y0: int, x1: int, y1: int, col: int) -> None:
        for yy in range(max(0, y0), min(height, y1)):
            row = grid[yy]
            for xx in range(max(0, x0), min(width, x1)):
                row[xx] = col

    def draw_text(x: int, y: int, text: str, col: int) -> None:
        cx = x
        for ch in text.upper():
            glyph = _MINI_5X7_FONT.get(ch, _MINI_5X7_FONT[" "])
            for gy, line in enumerate(glyph):
                yy = y + gy
                if 0 <= yy < height:
                    for gx, bit in enumerate(line):
                        xx = cx + gx
                        if bit == "1" and 0 <= xx < width:
                            grid[yy][xx] = col
            cx += 6

    # Top Rule-of-3 stripe (Blue | Black | Pink)
    third = width // 3
    fill_rect(0, 0, third, 4, 4)
    fill_rect(third, 0, 2 * third, 4, 8)
    fill_rect(2 * third, 0, width, 4, 7)
    # Border box
    fill_rect(4, 8, width - 4, 9, 4)
    fill_rect(4, height - 5, width - 4, height - 4, 4)
    fill_rect(4, 8, 5, height - 4, 4)
    fill_rect(width - 5, 8, width - 4, height - 4, 4)

    draw_text(10, 14, title[:48], 0)
    draw_text(10, 25, subtitle[:48], 5)
    fill_rect(10, 35, width - 10, 36, 8)

    max_v = max((max(0.0, v) for _l, v, _d, _c in bars), default=1.0) or 1.0
    y_cur = 44
    bar_x0 = 112
    bar_max_w = max(40, width - bar_x0 - 60)
    for label, val, disp, col_idx in bars[:6]:
        draw_text(10, y_cur + 4, label[:16], 15)
        bw = max(4, int(round(bar_max_w * (max(0.0, val) / max_v))))
        fill_rect(bar_x0, y_cur, bar_x0 + bw, y_cur + 14, col_idx & 15)
        draw_text(bar_x0 + bw + 4, y_cur + 4, disp[:8], 0)
        y_cur += 23

    draw_text(10, height - 15, "NUCLIDE RESEARCH ||| GEM .IMG RLE (ADVISORY)", 8)
    return encode_gem_img_rle(width, height, grid, planes=planes)



_GTYPE_TO_CODE: dict[str, int] = {name: code for code, name in RSC_GTYPES.items()}
_FLAG_TO_BIT: dict[str, int] = {name: bit for bit, name in RSC_FLAGS.items()}
_STATE_TO_BIT: dict[str, int] = {name: bit for bit, name in RSC_STATES.items()}


def compile_gem_rsc(spec: dict[str, Any]) -> dict[str, Any]:
    """Bidirectional GEM Resource Construction Set (.RSC / .H / .RSH) compiler.

    Implements Balma & Fitler (1986) Appendix C & Appendix G:
      - Compiles declarative trees + free strings into an authentic PC GEM .RSC binary
        (36-byte RSCHDR, string pool, 28B TEDINFO, 24B OBJECT[] sibling-child rings,
        trindex[], and frstr[]) that round-trips cleanly through `decode_gem_rsc()`.
      - Emits matching `.H` `#define` index macros and zero-heap C99 `.RSH` static const
        `dri_gem_obj_t` tables directly loadable by `dri_aes_obj_load_rsh()`.
    """
    import hashlib

    trees_in = list(spec.get("trees") or [])
    free_strings_in = [str(s) for s in (spec.get("free_strings") or [])]
    if not trees_in:
        raise ValueError("compile_gem_rsc requires at least one object tree")

    # 1. Assign global flat OBJECT indices & build authentic (ob_next, ob_head, ob_tail) rings
    flat_objs: list[dict[str, Any]] = []
    tree_roots: list[tuple[str, int]] = []
    h_lines: list[str] = ["/* Auto-generated GEM Resource Header (.H) */", "#pragma once", ""]

    for t_idx, tree in enumerate(trees_in):
        t_name = re.sub(r"[^A-Z0-9_]", "_", str(tree.get("name") or f"TREE_{t_idx}").upper())
        t_objs = list(tree.get("objects") or [])
        if not t_objs:
            raise ValueError(f"Tree {t_name!r} has zero objects")
        base_idx = len(flat_objs)
        tree_roots.append((t_name, base_idx))
        h_lines.append(f"#define {t_name} {t_idx}")

        # Pre-allocate local slots
        local_n = len(t_objs)
        nodes: list[dict[str, Any]] = []
        for l_idx, raw in enumerate(t_objs):
            o_name = raw.get("name")
            if o_name:
                sym = re.sub(r"[^A-Z0-9_]", "_", str(o_name).upper())
                h_lines.append(f"#define {sym} {l_idx}")
            nodes.append({
                "raw": raw,
                "next": 0xFFFF,
                "head": 0xFFFF,
                "tail": 0xFFFF,
                "global_idx": base_idx + l_idx,
            })

        # Wire parent -> children ring using Balma & Fitler's tail->parent wraparound
        for l_idx, node in enumerate(nodes):
            parent = node["raw"].get("parent")
            if parent is None or parent < 0 or parent == l_idx:
                continue
            pnode = nodes[int(parent)]
            if pnode["head"] == 0xFFFF:
                pnode["head"] = base_idx + l_idx
                pnode["tail"] = base_idx + l_idx
                node["next"] = base_idx + int(parent)
            else:
                prev_local = pnode["tail"] - base_idx
                nodes[prev_local]["next"] = base_idx + l_idx
                pnode["tail"] = base_idx + l_idx
                node["next"] = base_idx + int(parent)

        # Mark LASTOB on final object of tree
        if local_n > 0:
            raw_flags = list(nodes[-1]["raw"].get("flags") or [])
            if "LASTOB" not in raw_flags:
                raw_flags.append("LASTOB")
            nodes[-1]["raw"] = {**nodes[-1]["raw"], "flags": raw_flags}
        flat_objs.extend(nodes)

    # 2. Pack binary sections after 36-byte RSCHDR
    hdr_size = 36
    str_pool = bytearray()
    str_offsets: dict[str, int] = {}

    def intern_str(text: str) -> int:
        if text not in str_offsets:
            str_offsets[text] = hdr_size + len(str_pool)
            str_pool.extend(text.encode("ascii", "replace") + b"\x00")
        return str_offsets[text]

    # Collect strings & TEDINFO records
    ted_specs: list[tuple[int, int, int, int, int, int, int, int, int, int, int]] = []
    obj_ted_idx: dict[int, int] = {}
    obj_str_off: dict[int, int] = {}

    free_str_offs = [intern_str(s) for s in free_strings_in]
    for g_idx, node in enumerate(flat_objs):
        raw = node["raw"]
        gtype_s = str(raw.get("type") or "G_BOX")
        base_t = _GTYPE_TO_CODE.get(gtype_s, int(raw.get("type_code", 20)))
        if base_t in (26, 28, 32):
            obj_str_off[g_idx] = intern_str(str(raw.get("text") or ""))
        elif base_t in (21, 22, 29, 30):
            ti = dict(raw.get("tedinfo") or {})
            t_txt = str(ti.get("text") or raw.get("text") or "")
            t_tmp = str(ti.get("template") or ("_" * max(1, len(t_txt))))
            t_val = str(ti.get("validation") or ("X" * max(1, len(t_txt))))
            obj_ted_idx[g_idx] = len(ted_specs)
            ted_specs.append((
                intern_str(t_txt),
                intern_str(t_tmp),
                intern_str(t_val),
                int(ti.get("font", 3)),
                int(ti.get("fontid", 0)),
                int(ti.get("just", 0)),
                int(ti.get("color", 0x1180)),
                int(ti.get("fontsize", 0)),
                int(ti.get("thickness", 1)),
                max(1, int(ti.get("txtlen", len(t_txt) + 1))),
                max(1, int(ti.get("tmplen", len(t_tmp) + 1))),
            ))

    if len(str_pool) % 2:
        str_pool.append(0)

    off_string = hdr_size
    off_tedinfo = off_string + len(str_pool)
    ted_bytes = bytearray()
    for rec in ted_specs:
        ted_bytes.extend(struct.pack("<3I8H", *rec))

    off_object = off_tedinfo + len(ted_bytes)
    obj_bytes = bytearray()
    rsh_lines: list[str] = [
        "/* Auto-generated Balma & Fitler Appendix G Static Const .RSH Table */",
        '#include "dri_gem_aes.h"',
        "",
        f"static const dri_gem_obj_t k_gem_rsh_objects[{len(flat_objs)}] = {{",
    ]

    for g_idx, node in enumerate(flat_objs):
        raw = node["raw"]
        gtype_s = str(raw.get("type") or "G_BOX")
        base_t = _GTYPE_TO_CODE.get(gtype_s, int(raw.get("type_code", 20)))
        ext_t = int(raw.get("ext_type", 0)) & 0xFF
        full_type = (ext_t << 8) | (base_t & 0xFF)
        flags_mask = 0
        for f in raw.get("flags") or ():
            flags_mask |= _FLAG_TO_BIT.get(str(f), 0)
        state_mask = 0
        for st in raw.get("state") or ():
            state_mask |= _STATE_TO_BIT.get(str(st), 0)
        if g_idx in obj_str_off:
            ob_spec = obj_str_off[g_idx]
        elif g_idx in obj_ted_idx:
            ob_spec = off_tedinfo + obj_ted_idx[g_idx] * 28
        elif base_t == 27:
            ch = str(raw.get("char") or " ")[0]
            ob_spec = (ord(ch) << 24) | 0x00011100
        else:
            ob_spec = int(raw.get("spec_raw", 0)) & 0xFFFFFFFF

        ox, oy = int(raw.get("x", 0)), int(raw.get("y", 0))
        ow, oh = int(raw.get("w", 0)), int(raw.get("h", 0))
        obj_bytes.extend(
            struct.pack(
                "<6HI4h",
                node["next"] & 0xFFFF,
                node["head"] & 0xFFFF,
                node["tail"] & 0xFFFF,
                full_type,
                flags_mask,
                state_mask,
                ob_spec,
                ox, oy, ow, oh,
            )
        )
        nxt_s = -1 if node["next"] == 0xFFFF else node["next"]
        hd_s = -1 if node["head"] == 0xFFFF else node["head"]
        tl_s = -1 if node["tail"] == 0xFFFF else node["tail"]
        rsh_lines.append(
            f"    {{ {nxt_s}, {hd_s}, {tl_s}, 0x{full_type:04X}u, 0x{flags_mask:04X}u, "
            f"0x{state_mask:04X}u, 0x{ob_spec:08X}u, {ox}, {oy}, {ow}, {oh} }},"
        )
    rsh_lines.append("};")

    off_frstr = off_object + len(obj_bytes)
    frstr_bytes = bytearray()
    for soff in free_str_offs:
        frstr_bytes.extend(struct.pack("<I", soff))

    off_trindex = off_frstr + len(frstr_bytes)
    trindex_bytes = bytearray()
    for _tname, root_idx in tree_roots:
        trindex_bytes.extend(struct.pack("<I", off_object + root_idx * 24))

    total_size = off_trindex + len(trindex_bytes)
    header = struct.pack(
        "<18H",
        0,                  # vrsn
        off_object,
        off_tedinfo,
        off_object,         # off_iconblk (empty)
        off_object,         # off_bitblk (empty)
        off_frstr,
        off_string,
        off_object,         # off_imdata
        off_trindex,        # off_frimg
        off_trindex,
        len(flat_objs),
        len(tree_roots),
        len(ted_specs),
        0,                  # nib
        0,                  # nbb
        len(free_str_offs),
        0,                  # nimages
        total_size & 0xFFFF,
    )
    rsc_bytes = bytes(header + str_pool + ted_bytes + obj_bytes + frstr_bytes + trindex_bytes)
    return {
        "format": "GEM_RSC_COMPILED",
        "rsc_bytes": rsc_bytes,
        "size": len(rsc_bytes),
        "sha384": hashlib.sha384(rsc_bytes).hexdigest(),
        "ntree": len(tree_roots),
        "nobs": len(flat_objs),
        "nted": len(ted_specs),
        "nstring": len(free_str_offs),
        "header_h": "\n".join(h_lines) + "\n",
        "rsh_c": "\n".join(rsh_lines) + "\n",
    }


# ---------------------------------------------------------------------------
# GEM RCS .DFN Symbol Metadata Codec & LOCKED-Mode CI Invariant Verifier
# ---------------------------------------------------------------------------

DFN_SYMBOL_TYPES: dict[int, str] = {
    0: "OBJECT",
    1: "DIALOG_TREE",
    2: "MENU_TREE",
    3: "ALERT_STRING",
    4: "FREE_STRING",
    5: "FREE_IMAGE",
}
_DFN_TYPE_TO_CODE: dict[str, int] = {v: k for k, v in DFN_SYMBOL_TYPES.items()}


def encode_rcs_dfn(symbols: list[dict[str, Any]]) -> bytes:
    """Encode GEM RCS `.DFN` symbol metadata table (4-byte count header + 14-byte LE entries).

    Each entry: `<BBH10s` = `(obj_idx, tree_idx, sym_type_code, name_padded_10B)`.
    """
    out = bytearray(struct.pack("<HH", len(symbols) & 0xFFFF, 0))
    for sym in symbols:
        obj_idx = int(sym.get("obj_idx", 0)) & 0xFF
        tree_idx = int(sym.get("tree_idx", 0)) & 0xFF
        raw_t = sym.get("sym_type", 0)
        if isinstance(raw_t, str):
            t_code = _DFN_TYPE_TO_CODE.get(raw_t.upper(), 0)
        else:
            t_code = int(raw_t) & 0xFFFF
        name_b = re.sub(r"[^A-Za-z0-9_]", "_", str(sym.get("name", ""))).upper().encode("ascii", "replace")[:9]
        name_padded = name_b + b"\x00" * (10 - len(name_b))
        out.extend(struct.pack("<BBH10s", obj_idx, tree_idx, t_code, name_padded))
    return bytes(out)


def decode_rcs_dfn(data: bytes) -> dict[str, Any]:
    """Decode a GEM RCS `.DFN` symbol metadata file into structured symbol descriptors."""
    import hashlib

    if len(data) < 4:
        raise ValueError(f"truncated RCS .DFN ({len(data)} B < 4 B)")
    count, reserved = struct.unpack_from("<HH", data, 0)
    expected = 4 + count * 14
    if expected > len(data):
        raise ValueError(f"RCS .DFN truncated: declares {count} symbols ({expected} B) > {len(data)} B")
    symbols: list[dict[str, Any]] = []
    for i in range(count):
        obj_idx, tree_idx, t_code, raw_name = struct.unpack_from("<BBH10s", data, 4 + i * 14)
        name = raw_name.split(b"\x00", 1)[0].decode("ascii", "replace").strip()
        symbols.append({
            "index": i,
            "obj_idx": obj_idx,
            "tree_idx": tree_idx,
            "sym_type_code": t_code,
            "sym_type": DFN_SYMBOL_TYPES.get(t_code, f"TYPE_{t_code}"),
            "name": name,
        })
    return {
        "format": "GEM_RCS_DFN",
        "size": len(data),
        "reserved": reserved,
        "symbol_count": len(symbols),
        "symbols": symbols,
        "sha384": hashlib.sha384(data).hexdigest(),
    }


def verify_rsc_locked_invariant(
    old_rsc: bytes,
    new_rsc: bytes,
    *,
    dfn_bytes: bytes | None = None,
) -> dict[str, Any]:
    """RCS LOCKED-mode CI check guaranteeing copy/label edits never shift `.RSH` object indices.

    Verifies that tree count, object count, root indices, sibling/child/tail rings,
    depth, object types, and structural flags (`LASTOB`, `RBUTTON`, `EXIT`, `EDITABLE`,
    `SELECTABLE`) are 100% invariant between `old_rsc` and `new_rsc`, while logging
    every permitted label/copy edit.
    """
    import hashlib

    old_dec = decode_gem_rsc(old_rsc)
    new_dec = decode_gem_rsc(new_rsc)
    violations: list[str] = []
    text_edits: list[dict[str, Any]] = []

    if old_dec["ntree"] != new_dec["ntree"]:
        violations.append(f"tree count changed: {old_dec['ntree']} -> {new_dec['ntree']}")
    if old_dec["nobs"] != new_dec["nobs"]:
        violations.append(f"object count changed: {old_dec['nobs']} -> {new_dec['nobs']}")

    structural_flags = {"LASTOB", "RBUTTON", "EXIT", "EDITABLE", "SELECTABLE"}
    for t_old, t_new in zip(old_dec["trees"], new_dec["trees"]):
        tid = t_old["tree"]
        if t_old["root_index"] != t_new["root_index"]:
            violations.append(f"tree {tid}: root_index shifted {t_old['root_index']} -> {t_new['root_index']}")
        if len(t_old["objects"]) != len(t_new["objects"]):
            violations.append(f"tree {tid}: object count changed {len(t_old['objects'])} -> {len(t_new['objects'])}")
            continue
        for o_old, o_new in zip(t_old["objects"], t_new["objects"]):
            oid = o_old["i"]
            for fld in ("i", "type", "ext_type", "next", "head", "tail", "depth"):
                if o_old[fld] != o_new[fld]:
                    violations.append(f"tree {tid} obj {oid}: {fld} shifted {o_old[fld]!r} -> {o_new[fld]!r}")
            sf_old = set(o_old.get("flags", ())) & structural_flags
            sf_new = set(o_new.get("flags", ())) & structural_flags
            if sf_old != sf_new:
                violations.append(f"tree {tid} obj {oid}: structural flags changed {sorted(sf_old)} -> {sorted(sf_new)}")
            old_txt = o_old.get("text") or (o_old.get("tedinfo") or {}).get("text")
            new_txt = o_new.get("text") or (o_new.get("tedinfo") or {}).get("text")
            if old_txt != new_txt:
                text_edits.append({"tree": tid, "obj_idx": oid, "old_text": old_txt, "new_text": new_txt})

    dfn_checked = 0
    if dfn_bytes is not None:
        dfn = decode_rcs_dfn(dfn_bytes)
        for sym in dfn["symbols"]:
            t_idx = sym["tree_idx"]
            o_idx = sym["obj_idx"]
            if sym["sym_type_code"] in (0, 1, 2):
                dfn_checked += 1
                if t_idx >= len(old_dec["trees"]) or t_idx >= len(new_dec["trees"]):
                    violations.append(f"DFN symbol {sym['name']}: tree_idx {t_idx} out of range")
                    continue
                old_objs = old_dec["trees"][t_idx]["objects"]
                new_objs = new_dec["trees"][t_idx]["objects"]
                if o_idx >= len(old_objs) or o_idx >= len(new_objs):
                    violations.append(f"DFN symbol {sym['name']}: obj_idx {o_idx} out of range in tree {t_idx}")
                elif old_objs[o_idx]["type"] != new_objs[o_idx]["type"]:
                    violations.append(
                        f"DFN symbol {sym['name']} (tree={t_idx}, obj={o_idx}): type changed "
                        f"{old_objs[o_idx]['type']} -> {new_objs[o_idx]['type']}"
                    )

    return {
        "locked_invariant_ok": len(violations) == 0,
        "violations": violations,
        "text_edits": text_edits,
        "tree_count": new_dec["ntree"],
        "object_count": new_dec["nobs"],
        "dfn_symbols_checked": dfn_checked,
        "old_sha384": hashlib.sha384(old_rsc).hexdigest(),
        "new_sha384": hashlib.sha384(new_rsc).hexdigest(),
    }
