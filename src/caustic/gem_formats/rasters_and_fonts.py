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
    0x10: "EXTENDED_HEADER",
    0x20: "COMPRESSED_BITMAP",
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
    """Decode an 88-byte little-endian PC GEM GDOS font header and glyph offset bounds."""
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

    glyph_count = last_ade - first_ade + 1
    expected_cot_bytes = (glyph_count + 1) * 2
    expected_bitmap_bytes = form_width * form_height
    compressed = bool(flags & 0x20)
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
        "flags": [lbl for bit, lbl in FONT_FLAG_BITS.items() if flags & bit],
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
    """Decode big-endian GEM .IMG / .XIMG raster headers and validate RLE scanlines."""
    if len(data) < 16:
        raise ValueError(f"truncated GEM IMG ({len(data)} B < 16 B)")
    ver, hwords, planes, pat_len, pw, ph, sw, sh = struct.unpack_from(">8H", data, 0)
    if ver != 1 or hwords < 8 or hwords * 2 > len(data):
        raise ValueError(f"invalid GEM IMG header ver={ver} hwords={hwords}")
    is_ximg = hwords >= 11 and data[16:20] == b"XIMG"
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


class GemRsc:
    """Little-endian PC GEM Resource (.RSC) parser."""

    def __init__(self, data: bytes) -> None:
        if len(data) < 36:
            raise ValueError(f"truncated GEM RSC ({len(data)} B < 36 B)")
        self.d = data
        w = struct.unpack_from("<18H", data, 0)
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

    def cstr(self, off: int) -> str:
        if off >= len(self.d):
            return f"<bad off {off:#x}>"
        end = self.d.find(b"\0", off)
        return self.d[off : end if end >= 0 else len(self.d)].decode("ascii", "replace")

    def object(self, i: int) -> dict[str, Any]:
        o = self.off_object + 24 * i
        nxt, head, tail, typ, flags, state = struct.unpack_from("<6H", self.d, o)
        spec = struct.unpack_from("<I", self.d, o + 12)[0]
        x, y, w, h = struct.unpack_from("<4h", self.d, o + 16)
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
        pmask, pdata, ptext = struct.unpack_from("<3I", self.d, off)
        (
            char, xchar, ychar, xicon, yicon, wicon, hicon,
            xtext, ytext, wtext, htext,
        ) = struct.unpack_from("<11H", self.d, off + 12)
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
        pdata, wb, hl, x, y, color = struct.unpack_from("<I5H", self.d, off)
        return {"pdata": pdata, "bytes_per_row": wb, "height": hl, "x": x, "y": y, "color": color}

    def tedinfo(self, off: int) -> dict[str, Any]:
        if off + 28 > len(self.d):
            return {"bad": off}
        ptext, tmplt, valid = struct.unpack_from("<3I", self.d, off)
        font, fontid, just, color, fontsize, thickness, txtlen, tmplen = struct.unpack_from("<8H", self.d, off + 12)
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
        out = []
        for t in range(self.ntree):
            root = struct.unpack_from("<I", self.d, self.off_trindex + 4 * t)[0]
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
        out = []
        for i in range(self.nstring):
            off = struct.unpack_from("<I", self.d, self.off_frstr + 4 * i)[0]
            out.append(self.cstr(off))
        return out


def decode_gem_rsc(data: bytes) -> dict[str, Any]:
    """Decode a PC GEM .RSC file into summary counts, trees, and free strings."""
    r = GemRsc(data)
    trees = r.trees()
    frstr = r.free_strings()
    return {
        "format": "GEM_RSC",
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
        "sample_free_strings": frstr[:12],
        "iconblk_count": sum(1 for t in trees for o in t["objects"] if "iconblk" in o),
        "bitblk_count": sum(1 for t in trees for o in t["objects"] if "bitblk" in o),
        "trees": trees,
    }
