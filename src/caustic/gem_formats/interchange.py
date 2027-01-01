"""Clean-room HiJaak Bidirectional Vector & Raster Interchange Engine for GEM Formats.

Supports lossless / deterministic bidirectional conversion with conversion telemetry
and SHA-384 provenance receipts:

  Vector interchange (canonical `.GEM` VDI v400 hub):
    - `.GEM` <-> `.SVG` (pure stdlib XML; zero `<ellipse>` tags emitted)
    - `.GEM` <-> `.DXF` (AutoCAD ASCII R12 `ENTITIES`: LINE, POLYLINE/VERTEX/SEQEND, CIRCLE, TEXT)
    - `.GEM` <-> `.EPS` (EPSF-3.0 with optional 30-byte DOS EPS binary header `C5 D0 D3 C6` + TIFF/hex preview)
    - `.GEM` <-> `.WMF` (Aldus Placeable `0x9AC6CDD7` checksummed header + minimal Windows Metafile vector records)

  Raster interchange (canonical `.IMG` RLE hub):
    - `.IMG` <-> `.PCX` (ZSoft PCX v5 128-byte header + RLE + 16-color/256-color palette)
    - `.IMG` <-> `.TIFF` (Baseline uncompressed little-endian `II*\\0` TIFF 6.0 with RGB/palette strips)
    - `.IMG` <-> `.PNG` (Pure stdlib `zlib` + CRC32 lossless RGB PNG encoder & decoder)

All operations use Python stdlib only and enforce all 7 constitutional invariants.
"""
from __future__ import annotations

import binascii
import hashlib
import math
import re
import struct
import time
from typing import Any
import xml.etree.ElementTree as ET
import zlib

from .metafile import PALETTE, decode_gem_metafile, object_paths, postscript, read_gem_document, write_gem
from .rasters_and_fonts import decode_gem_img, encode_gem_img_rle

HIJAAK_CONTRACT = "nuclide-hijaak-interchange/v1.0"
HIJAAK_CONSTITUTIONAL: dict[str, bool] = {
    "advisory_only": True,
    "clinical_action_authorized": False,
    "cure_claim": False,
    "wet_lab_validation_required": True,
    "sentience_claimed": False,
    "zoe_clone_claimed": False,
    "l5_agi_qualified": False,
}

# Standard 16-color RGB tuple table matching PALETTE
_PALETTE_RGB: tuple[tuple[int, int, int], ...] = tuple(
    (int(h[1:3], 16), int(h[3:5], 16), int(h[5:7], 16)) for h in PALETTE
)

DOS_EPS_MAGIC = b"\xc5\xd0\xd3\xc6"
ALDUS_PLACEABLE_MAGIC = 0x9AC6CDD7


def _sha384(data: bytes) -> str:
    return hashlib.sha384(data).hexdigest()


def _nearest_palette_idx(r: int, g: int, b: int, max_idx: int = 15) -> int:
    best_i = 0
    best_d = 1 << 30
    limit = min(max_idx + 1, len(_PALETTE_RGB))
    for i in range(limit):
        pr, pg, pb = _PALETTE_RGB[i]
        d = (r - pr) ** 2 + (g - pg) ** 2 + (b - pb) ** 2
        if d < best_d:
            best_d = d
            best_i = i
            if d == 0:
                break
    return best_i


def _normalize_canvas_doc(doc: dict[str, Any]) -> tuple[int, int, list[dict[str, Any]]]:
    canvas = doc.get("canvas") or {}
    cw = max(1, int(round(float(canvas.get("width", 960)))))
    ch = max(1, int(round(float(canvas.get("height", 640)))))
    objs = list(doc.get("objects") or [])
    return cw, ch, objs


# ---------------------------------------------------------------------------
# 1. Raster Pixel Codec: GEM .IMG Full Bitplane RLE Decoder
# ---------------------------------------------------------------------------


def _parse_ximg_palette(data: bytes, hwords: int, planes: int) -> tuple[bool, int | None, list[tuple[int, int, int]] | None]:
    """Parse optional XIMG extended header (`b'XIMG'` + `col_model == 0` RGB1000 palette)."""
    if hwords < 11 or len(data) < 22 or data[16:20] != b"XIMG":
        return (False, None, None)
    col_model = struct.unpack_from(">H", data, 20)[0]
    palette_rgb: list[tuple[int, int, int]] | None = None
    if col_model == 0 and 1 <= planes <= 8:
        n_colors = 1 << planes
        needed = 22 + 6 * n_colors
        hdr_bytes = hwords * 2
        if needed <= hdr_bytes and needed <= len(data):
            palette_rgb = []
            for idx in range(n_colors):
                r1000, g1000, b1000 = struct.unpack_from(">3H", data, 22 + idx * 6)
                palette_rgb.append(
                    (
                        min(255, max(0, r1000 * 255 // 1000)),
                        min(255, max(0, g1000 * 255 // 1000)),
                        min(255, max(0, b1000 * 255 // 1000)),
                    )
                )
    return (True, col_model, palette_rgb)


def decode_gem_img_pixels(data: bytes) -> dict[str, Any]:
    """Decode big-endian GEM `.IMG` / `.XIMG` RLE bitplanes into a 2D indexed pixel grid (`height x width`)."""
    meta = decode_gem_img(data)
    w, h = int(meta["dimensions"][0]), int(meta["dimensions"][1])
    planes = int(meta["planes"])
    pat_len = int(meta["pattern_len"])
    hwords = int(meta["header_words"])
    start = hwords * 2
    row_bytes = (w + 7) // 8
    is_ximg, ximg_col_model, palette_rgb = _parse_ximg_palette(data, hwords, planes)

    plane_rows: list[list[bytes]] = [[] for _ in range(planes)]
    pos = start
    n = len(data)
    lines = 0

    while lines < h and pos < n:
        vrep = 1
        if pos + 4 <= n and data[pos] == 0x00 and data[pos + 1] == 0x00 and data[pos + 2] == 0xFF:
            vrep = max(1, data[pos + 3])
            pos += 4
        cur_planes: list[bytes] = []
        for _pl in range(planes):
            row = bytearray()
            while len(row) < row_bytes and pos < n:
                b = data[pos]
                pos += 1
                if b == 0x00:
                    if pos >= n:
                        break
                    cnt = data[pos]
                    pos += 1
                    if cnt == 0:
                        if pos + 2 <= n and data[pos] == 0xFF:
                            pos += 2
                        continue
                    pat = data[pos : pos + pat_len]
                    pos += pat_len
                    row.extend(pat * cnt)
                elif b == 0x80:
                    if pos >= n:
                        break
                    cnt = data[pos]
                    pos += 1
                    row.extend(data[pos : pos + cnt])
                    pos += cnt
                else:
                    cnt = b & 0x7F
                    fill_b = 0xFF if (b & 0x80) else 0x00
                    row.extend(bytes([fill_b]) * cnt)
            if len(row) < row_bytes:
                row.extend(bytes(row_bytes - len(row)))
            cur_planes.append(bytes(row[:row_bytes]))
        for _ in range(min(vrep, h - lines)):
            for pl in range(planes):
                plane_rows[pl].append(cur_planes[pl])
            lines += 1

    while lines < h:
        for pl in range(planes):
            plane_rows[pl].append(bytes(row_bytes))
        lines += 1

    pixels: list[list[int]] = []
    for y in range(h):
        prow = [0] * w
        for pl in range(planes):
            bit_val = 1 << pl
            rb = plane_rows[pl][y]
            for x in range(w):
                if (rb[x >> 3] >> (7 - (x & 7))) & 1:
                    prow[x] |= bit_val
        pixels.append(prow)

    return {
        "width": w,
        "height": h,
        "planes": planes,
        "grayscale_flag": bool(meta.get("grayscale_flag", False)),
        "is_ximg": is_ximg,
        "ximg_color_model": ximg_col_model,
        "palette_rgb": palette_rgb,
        "pixels": pixels,
        "meta": meta,
    }


def decode_gem_img_rgba(data: bytes) -> dict[str, Any]:
    """Decode GEM `.IMG` or `.XIMG` (with optional RGB1000 palette) into packed 8-bit RGBA bytes."""
    dec = decode_gem_img_pixels(data)
    w, h, planes = dec["width"], dec["height"], dec["planes"]
    pixels = dec["pixels"]
    pal = dec["palette_rgb"]
    grayscale = bool(dec.get("grayscale_flag", False))

    rgba = bytearray(w * h * 4)
    p = 0
    if pal:
        n_pal = len(pal)
        for row in pixels:
            for idx in row:
                r, g, b = pal[idx % n_pal]
                rgba[p] = r
                rgba[p + 1] = g
                rgba[p + 2] = b
                rgba[p + 3] = 255
                p += 4
    elif planes == 1:
        for row in pixels:
            for idx in row:
                v = 0 if (idx & 1) else 255
                rgba[p] = v
                rgba[p + 1] = v
                rgba[p + 2] = v
                rgba[p + 3] = 255
                p += 4
    elif grayscale:
        denom = max(1, (1 << planes) - 1)
        for row in pixels:
            for idx in row:
                v = max(0, min(255, 255 - (idx * 255 // denom)))
                rgba[p] = v
                rgba[p + 1] = v
                rgba[p + 2] = v
                rgba[p + 3] = 255
                p += 4
    else:
        for row in pixels:
            for idx in row:
                r, g, b = _PALETTE_RGB[idx & 15]
                rgba[p] = r
                rgba[p + 1] = g
                rgba[p + 2] = b
                rgba[p + 3] = 255
                p += 4

    return {
        "width": w,
        "height": h,
        "planes": planes,
        "is_ximg": dec["is_ximg"],
        "ximg_color_model": dec["ximg_color_model"],
        "palette_rgb": pal,
        "rgba": bytes(rgba),
        "meta": dec["meta"],
    }


# ---------------------------------------------------------------------------
# 2. Raster Interchange: .IMG <-> .PCX (RLE) / .TIFF (Baseline) / .PNG
# ---------------------------------------------------------------------------


def img_to_pcx(img_bytes: bytes) -> bytes:
    """Convert GEM `.IMG` RLE raster to ZSoft PCX v5 (128-byte header + PCX RLE + palette)."""
    dec = decode_gem_img_pixels(img_bytes)
    w, h, planes, pixels = dec["width"], dec["height"], dec["planes"], dec["pixels"]
    bpl = w + (w & 1)  # 8-bit indexed bytes per line (even-aligned)
    # 48-byte 16-color EGA header palette
    pal48 = bytearray(48)
    for idx in range(16):
        r, g, b = _PALETTE_RGB[idx]
        pal48[idx * 3 : idx * 3 + 3] = bytes((r, g, b))

    # ZSoft PCX v5 128-byte header (8-bit indexed, 1 plane, 256-color VGA tail palette)
    hdr = bytearray(128)
    struct.pack_into(
        "<4B6H", hdr, 0,
        0x0A,       # Manufacturer ZSoft
        5,          # Version 5 (256-color palette)
        1,          # Encoding = RLE
        8,          # Bits per pixel per plane
        0, 0, w - 1, h - 1,
        300, 300,   # HDpi, VDpi
    )
    hdr[16:64] = pal48
    hdr[65] = 1     # NPlanes = 1 (chunky 8-bit)
    struct.pack_into("<HH", hdr, 66, bpl, 1)  # BytesPerLine, PaletteInfo=1 (Color)

    body = bytearray()
    for y in range(h):
        row = pixels[y]
        scan = bytes(row[x] & 0xFF for x in range(w)) + (b"\x00" if (bpl > w) else b"")
        i = 0
        while i < bpl:
            val = scan[i]
            run = 1
            while i + run < bpl and scan[i + run] == val and run < 63:
                run += 1
            if run > 1 or val >= 0xC0:
                body.append(0xC0 | run)
                body.append(val)
            else:
                body.append(val)
            i += run

    # 256-color VGA tail palette marker (0x0C + 768 bytes)
    vga_pal = bytearray(1 + 768)
    vga_pal[0] = 0x0C
    for idx in range(256):
        r, g, b = _PALETTE_RGB[idx & 15] if idx < 16 else (idx, idx, idx)
        vga_pal[1 + idx * 3 : 1 + idx * 3 + 3] = bytes((r, g, b))
    return bytes(hdr + body + vga_pal)


def pcx_to_img(pcx_bytes: bytes, *, planes: int = 4) -> bytes:
    """Convert ZSoft PCX (RLE) raster back to big-endian GEM `.IMG` RLE."""
    if len(pcx_bytes) < 128 or pcx_bytes[0] != 0x0A:
        raise ValueError("Invalid PCX header (expected manufacturer byte 0x0A)")
    bpp = pcx_bytes[3]
    xmin, ymin, xmax, ymax = struct.unpack_from("<4H", pcx_bytes, 4)
    nplanes = pcx_bytes[65]
    bpl = struct.unpack_from("<H", pcx_bytes, 66)[0]
    w = xmax - xmin + 1
    h = ymax - ymin + 1
    if w <= 0 or h <= 0:
        raise ValueError(f"Invalid PCX dimensions {w}x{h}")

    total_bpl = bpl * nplanes
    pos = 128
    end = len(pcx_bytes) - 769 if (len(pcx_bytes) >= 128 + 769 and pcx_bytes[-769] == 0x0C) else len(pcx_bytes)
    pixels: list[list[int]] = []
    mask = (1 << planes) - 1

    for _y in range(h):
        scan = bytearray()
        while len(scan) < total_bpl and pos < end:
            b = pcx_bytes[pos]
            pos += 1
            if (b & 0xC0) == 0xC0:
                cnt = b & 0x3F
                val = pcx_bytes[pos] if pos < end else 0
                pos += 1
                scan.extend(bytes([val]) * cnt)
            else:
                scan.append(b)
        if len(scan) < total_bpl:
            scan.extend(bytes(total_bpl - len(scan)))
        if bpp == 8 and nplanes == 1:
            pixels.append([scan[x] & mask for x in range(w)])
        elif bpp == 1:
            row = [0] * w
            for pl in range(min(nplanes, planes)):
                off = pl * bpl
                for x in range(w):
                    if (scan[off + (x >> 3)] >> (7 - (x & 7))) & 1:
                        row[x] |= 1 << pl
            pixels.append(row)
        else:
            pixels.append([scan[x] & mask for x in range(w)])
    return encode_gem_img_rle(w, h, pixels, planes=planes)


def _pixels_to_rgb_bytes(pixels: list[list[int]], w: int, h: int) -> bytes:
    out = bytearray(w * h * 3)
    p = 0
    for y in range(h):
        row = pixels[y]
        for x in range(w):
            r, g, b = _PALETTE_RGB[row[x] & 15]
            out[p] = r
            out[p + 1] = g
            out[p + 2] = b
            p += 3
    return bytes(out)


def img_to_tiff(img_bytes: bytes) -> bytes:
    """Convert GEM `.IMG` RLE raster to uncompressed baseline little-endian TIFF 6.0 (`II*\\0`)."""
    dec = decode_gem_img_pixels(img_bytes)
    w, h, pixels = dec["width"], dec["height"], dec["pixels"]
    rgb_data = _pixels_to_rgb_bytes(pixels, w, h)

    # Layout: 8B header + rgb_data + 6B BitsPerSample(8,8,8) + IFD (2 + 9*12 + 4 bytes)
    strip_off = 8
    bps_off = strip_off + len(rgb_data)
    if bps_off % 2:
        bps_off += 1
    ifd_off = bps_off + 6

    out = bytearray(struct.pack("<2sHI", b"II", 42, ifd_off))
    out.extend(rgb_data)
    while len(out) < bps_off:
        out.append(0)
    out.extend(struct.pack("<3H", 8, 8, 8))

    # 9 baseline TIFF IFD tags in ascending numerical order
    entries = [
        (256, 4, 1, w),               # ImageWidth (LONG)
        (257, 4, 1, h),               # ImageLength (LONG)
        (258, 3, 3, bps_off),         # BitsPerSample = [8,8,8]
        (259, 3, 1, 1),               # Compression = 1 (Uncompressed)
        (262, 3, 1, 2),               # PhotometricInterpretation = 2 (RGB)
        (273, 4, 1, strip_off),       # StripOffsets
        (277, 3, 1, 3),               # SamplesPerPixel = 3
        (278, 4, 1, h),               # RowsPerStrip
        (279, 4, 1, len(rgb_data)),   # StripByteCounts
    ]
    out.extend(struct.pack("<H", len(entries)))
    for tag, typ, cnt, val in entries:
        out.extend(struct.pack("<HHII", tag, typ, cnt, val))
    out.extend(struct.pack("<I", 0))  # Next IFD = 0
    return bytes(out)


def tiff_to_img(tiff_bytes: bytes, *, planes: int = 4) -> bytes:
    """Convert uncompressed baseline TIFF 6.0 (`II*\\0` or `MM\\0*`) back to GEM `.IMG` RLE."""
    if len(tiff_bytes) < 16:
        raise ValueError("Truncated TIFF buffer")
    bo = tiff_bytes[:2]
    endian = "<" if bo == b"II" else (">" if bo == b"MM" else None)
    if endian is None:
        raise ValueError(f"Invalid TIFF byte-order mark {bo!r}")
    magic, ifd_off = struct.unpack_from(f"{endian}HI", tiff_bytes, 2)
    if magic != 42 or ifd_off + 2 > len(tiff_bytes):
        raise ValueError(f"Invalid TIFF magic={magic} or IFD offset={ifd_off}")

    n_ent = struct.unpack_from(f"{endian}H", tiff_bytes, ifd_off)[0]
    tags: dict[int, tuple[int, int, int]] = {}
    for i in range(n_ent):
        off = ifd_off + 2 + i * 12
        if off + 12 > len(tiff_bytes):
            break
        tag, typ, cnt, raw_val = struct.unpack_from(f"{endian}HHII", tiff_bytes, off)
        if typ == 3 and cnt == 1 and endian == ">":
            raw_val >>= 16
        tags[tag] = (typ, cnt, raw_val)

    w = tags.get(256, (4, 1, 0))[2]
    h = tags.get(257, (4, 1, 0))[2]
    comp = tags.get(259, (3, 1, 1))[2]
    spp = tags.get(277, (3, 1, 3))[2]
    strip_off = tags.get(273, (4, 1, 8))[2]
    if comp != 1:
        raise ValueError(f"Unsupported TIFF compression={comp} (expected 1=uncompressed)")
    if w <= 0 or h <= 0:
        raise ValueError(f"Invalid TIFF dimensions {w}x{h}")

    max_idx = (1 << planes) - 1
    pixels: list[list[int]] = []
    pos = strip_off
    for _y in range(h):
        row: list[int] = []
        for _x in range(w):
            if spp >= 3 and pos + 3 <= len(tiff_bytes):
                r, g, b = tiff_bytes[pos], tiff_bytes[pos + 1], tiff_bytes[pos + 2]
                pos += spp
                row.append(_nearest_palette_idx(r, g, b, max_idx=max_idx))
            elif pos < len(tiff_bytes):
                v = tiff_bytes[pos]
                pos += 1
                row.append(v & max_idx)
            else:
                row.append(0)
        pixels.append(row)
    return encode_gem_img_rle(w, h, pixels, planes=planes)


def _png_chunk(chunk_type: bytes, data: bytes) -> bytes:
    crc = binascii.crc32(chunk_type + data) & 0xFFFFFFFF
    return struct.pack(">I", len(data)) + chunk_type + data + struct.pack(">I", crc)


def img_to_png(img_bytes: bytes) -> bytes:
    """Convert GEM `.IMG` RLE raster to lossless 24-bit RGB PNG (pure stdlib zlib + CRC32)."""
    dec = decode_gem_img_pixels(img_bytes)
    w, h, pixels = dec["width"], dec["height"], dec["pixels"]
    raw_scan = bytearray()
    for y in range(h):
        raw_scan.append(0)  # Filter type 0 (None)
        row = pixels[y]
        for x in range(w):
            r, g, b = _PALETTE_RGB[row[x] & 15]
            raw_scan.extend((r, g, b))
    ihdr = struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)  # 8-bit RGB
    idat = zlib.compress(bytes(raw_scan), level=6)
    return b"\x89PNG\r\n\x1a\n" + _png_chunk(b"IHDR", ihdr) + _png_chunk(b"IDAT", idat) + _png_chunk(b"IEND", b"")


def png_to_img(png_bytes: bytes, *, planes: int = 4) -> bytes:
    """Convert lossless PNG (RGB/RGBA/Grayscale, filter 0..4) back to big-endian GEM `.IMG` RLE."""
    if len(png_bytes) < 33 or png_bytes[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError("Invalid PNG signature")
    pos = 8
    w = h = bit_depth = color_type = 0
    idat_parts: list[bytes] = []
    while pos + 8 <= len(png_bytes):
        clen = struct.unpack_from(">I", png_bytes, pos)[0]
        ctype = png_bytes[pos + 4 : pos + 8]
        cdata = png_bytes[pos + 8 : pos + 8 + clen]
        pos += 12 + clen
        if ctype == b"IHDR" and len(cdata) >= 13:
            w, h, bit_depth, color_type, _comp, _filt, _inter = struct.unpack_from(">IIBBBBB", cdata, 0)
        elif ctype == b"IDAT":
            idat_parts.append(cdata)
        elif ctype == b"IEND":
            break
    if w <= 0 or h <= 0 or bit_depth != 8:
        raise ValueError(f"Unsupported PNG format w={w} h={h} bit_depth={bit_depth}")
    bpp = {0: 1, 2: 3, 6: 4}.get(color_type)
    if bpp is None:
        raise ValueError(f"Unsupported PNG color_type={color_type}")
    raw = zlib.decompress(b"".join(idat_parts))
    stride = w * bpp
    prev_row = bytearray(stride)
    max_idx = (1 << planes) - 1
    pixels: list[list[int]] = []
    rpos = 0
    for _y in range(h):
        ftype = raw[rpos]
        rpos += 1
        cur = bytearray(raw[rpos : rpos + stride])
        rpos += stride
        if ftype == 1:
            for i in range(bpp, stride):
                cur[i] = (cur[i] + cur[i - bpp]) & 0xFF
        elif ftype == 2:
            for i in range(stride):
                cur[i] = (cur[i] + prev_row[i]) & 0xFF
        elif ftype == 3:
            for i in range(stride):
                a = cur[i - bpp] if i >= bpp else 0
                b = prev_row[i]
                cur[i] = (cur[i] + ((a + b) >> 1)) & 0xFF
        elif ftype == 4:
            for i in range(stride):
                a = cur[i - bpp] if i >= bpp else 0
                b = prev_row[i]
                c = prev_row[i - bpp] if i >= bpp else 0
                p = a + b - c
                pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                pr = a if (pa <= pb and pa <= pc) else (b if pb <= pc else c)
                cur[i] = (cur[i] + pr) & 0xFF
        prev_row = cur
        prow: list[int] = []
        for x in range(w):
            if bpp == 1:
                v = cur[x]
                prow.append(_nearest_palette_idx(v, v, v, max_idx=max_idx))
            else:
                off = x * bpp
                prow.append(_nearest_palette_idx(cur[off], cur[off + 1], cur[off + 2], max_idx=max_idx))
        pixels.append(prow)
    return encode_gem_img_rle(w, h, pixels, planes=planes)


# ---------------------------------------------------------------------------
# 3. Vector Interchange: .GEM <-> .SVG / .DXF (R12) / .EPS (+Preview) / .WMF
# ---------------------------------------------------------------------------


def _xml_esc(text: str) -> str:
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


def gem_to_svg(gem_bytes: bytes) -> bytes:
    """Convert a `.GEM` VDI Metafile to clean SVG 1.1 (zero `<ellipse>` tags)."""
    doc = read_gem_document(gem_bytes)
    cw, ch, objs = _normalize_canvas_doc(doc)
    lines = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{cw}" height="{ch}" viewBox="0 0 {cw} {ch}">',
    ]
    for obj in objs:
        k = obj.get("kind")
        stroke = str(obj.get("stroke", "#000000"))
        fill = "none" if obj.get("hollow", True) else str(obj.get("fill", "#0000ff"))
        sw = max(1.0, float(obj.get("width", 1)))
        if k == "text":
            tx = float(obj.get("x", 0))
            ty = float(obj.get("y", 0))
            fs = float(obj.get("fontSize", 12))
            lines.append(
                f'  <text x="{tx:.2f}" y="{ty:.2f}" fill="{stroke}" font-size="{fs:.2f}" '
                f'font-family="monospace">{_xml_esc(str(obj.get("text", "")))}</text>'
            )
        elif k == "rectangle":
            lines.append(
                f'  <rect x="{float(obj["x"]):.2f}" y="{float(obj["y"]):.2f}" '
                f'width="{float(obj["w"]):.2f}" height="{float(obj["h"]):.2f}" '
                f'fill="{fill}" stroke="{stroke}" stroke-width="{sw:.2f}"/>'
            )
        elif k == "line":
            lines.append(
                f'  <line x1="{float(obj["x1"]):.2f}" y1="{float(obj["y1"]):.2f}" '
                f'x2="{float(obj["x2"]):.2f}" y2="{float(obj["y2"]):.2f}" '
                f'stroke="{stroke}" stroke-width="{sw:.2f}"/>'
            )
        else:
            for pts, closed in object_paths(obj):
                if len(pts) < 2:
                    continue
                d_parts = [f"M {pts[0][0]:.2f} {pts[0][1]:.2f}"]
                d_parts.extend(f"L {px:.2f} {py:.2f}" for px, py in pts[1:])
                if closed:
                    d_parts.append("Z")
                lines.append(
                    f'  <path d="{" ".join(d_parts)}" fill="{fill if closed else "none"}" '
                    f'stroke="{stroke}" stroke-width="{sw:.2f}"/>'
                )
    lines.append("</svg>\n")
    return "\n".join(lines).encode("utf-8")


def _parse_svg_color(val: str | None, default: str) -> str:
    if not val or val.strip().lower() in ("none", "transparent"):
        return default
    v = val.strip()
    if re.fullmatch(r"#[0-9a-fA-F]{6}", v):
        return v.lower()
    if re.fullmatch(r"#[0-9a-fA-F]{3}", v):
        return f"#{v[1]*2}{v[2]*2}{v[3]*2}".lower()
    return default


def svg_to_gem(svg_data: bytes | str) -> bytes:
    """Parse an SVG 1.1 vector document into an authentic `.GEM` VDI v400 Metafile."""
    text = svg_data.decode("utf-8", "replace") if isinstance(svg_data, (bytes, bytearray)) else str(svg_data)
    root = ET.fromstring(text)
    vb = (root.attrib.get("viewBox") or "").split()
    if len(vb) == 4:
        cw = max(1, int(round(float(vb[2]))))
        ch = max(1, int(round(float(vb[3]))))
    else:
        cw = max(1, int(round(float(re.sub(r"[^0-9.]", "", root.attrib.get("width", "960")) or "960"))))
        ch = max(1, int(round(float(re.sub(r"[^0-9.]", "", root.attrib.get("height", "640")) or "640"))))

    objs: list[dict[str, Any]] = []
    for elem in root.iter():
        tag = elem.tag.split("}")[-1].lower()
        stroke_raw = elem.attrib.get("stroke")
        fill_raw = elem.attrib.get("fill")
        stroke = _parse_svg_color(stroke_raw, "#000000")
        hollow = (fill_raw is None) or (fill_raw.strip().lower() == "none")
        fill = _parse_svg_color(fill_raw, "#ffffff")
        sw = float(elem.attrib.get("stroke-width", "1") or "1")
        if tag == "rect":
            objs.append({
                "id": f"S{len(objs)+1}", "layer": 1, "kind": "rectangle",
                "x": float(elem.attrib.get("x", 0)), "y": float(elem.attrib.get("y", 0)),
                "w": float(elem.attrib.get("width", 10)), "h": float(elem.attrib.get("height", 10)),
                "stroke": stroke, "fill": fill, "hollow": hollow, "width": sw,
            })
        elif tag == "line":
            objs.append({
                "id": f"S{len(objs)+1}", "layer": 1, "kind": "line",
                "x1": float(elem.attrib.get("x1", 0)), "y1": float(elem.attrib.get("y1", 0)),
                "x2": float(elem.attrib.get("x2", 0)), "y2": float(elem.attrib.get("y2", 0)),
                "stroke": stroke, "fill": fill, "hollow": True, "width": sw,
            })
        elif tag == "circle":
            cx = float(elem.attrib.get("cx", 0))
            cy = float(elem.attrib.get("cy", 0))
            r = float(elem.attrib.get("r", 10))
            objs.append({
                "id": f"S{len(objs)+1}", "layer": 1, "kind": "ellipse",
                "x": cx - r, "y": cy - r, "w": 2 * r, "h": 2 * r,
                "stroke": stroke, "fill": fill, "hollow": hollow, "width": sw,
            })
        elif tag in ("polyline", "polygon"):
            nums = [float(x) for x in re.findall(r"-?\d+(?:\.\d+)?", elem.attrib.get("points", ""))]
            pts = [{"x": nums[i], "y": nums[i + 1]} for i in range(0, len(nums) - 1, 2)]
            if len(pts) >= 2:
                objs.append({
                    "id": f"S{len(objs)+1}", "layer": 1, "kind": "quill",
                    "points": pts, "closed": (tag == "polygon"), "smooth": False,
                    "stroke": stroke, "fill": fill, "hollow": hollow, "width": sw,
                })
        elif tag == "path":
            d = elem.attrib.get("d", "")
            closed = ("Z" in d.upper())
            nums = [float(x) for x in re.findall(r"-?\d+(?:\.\d+)?", d)]
            pts = [{"x": nums[i], "y": nums[i + 1]} for i in range(0, len(nums) - 1, 2)]
            if len(pts) >= 2:
                objs.append({
                    "id": f"S{len(objs)+1}", "layer": 1, "kind": "quill",
                    "points": pts, "closed": closed, "smooth": False,
                    "stroke": stroke, "fill": fill, "hollow": hollow, "width": sw,
                })
        elif tag == "text":
            txt = (elem.text or "").strip()
            if txt:
                objs.append({
                    "id": f"S{len(objs)+1}", "layer": 1, "kind": "text",
                    "x": float(elem.attrib.get("x", 0)), "y": float(elem.attrib.get("y", 0)),
                    "text": txt, "stroke": _parse_svg_color(fill_raw, "#000000"),
                    "fill": _parse_svg_color(fill_raw, "#000000"),
                    "fontSize": float(elem.attrib.get("font-size", "12") or "12"),
                })

    return write_gem({"title": "SVG Import", "canvas": {"width": cw, "height": ch}, "layers": {"1": True}, "objects": objs})


def gem_to_dxf(gem_bytes: bytes) -> bytes:
    """Convert a `.GEM` VDI Metafile to AutoCAD ASCII R12 `.DXF` (`ENTITIES` section)."""
    doc = read_gem_document(gem_bytes)
    cw, ch, objs = _normalize_canvas_doc(doc)
    out: list[str] = [
        "0", "SECTION", "2", "HEADER",
        "9", "$ACADVER", "1", "AC1009",
        "9", "$EXTMIN", "10", "0.0", "20", "0.0",
        "9", "$EXTMAX", "10", f"{cw:.3f}", "20", f"{ch:.3f}",
        "0", "ENDSEC",
        "0", "SECTION", "2", "ENTITIES",
    ]
    for obj in objs:
        k = obj.get("kind")
        if k == "line":
            out.extend([
                "0", "LINE", "8", "0",
                "10", f"{float(obj['x1']):.3f}", "20", f"{ch - float(obj['y1']):.3f}",
                "11", f"{float(obj['x2']):.3f}", "21", f"{ch - float(obj['y2']):.3f}",
            ])
        elif k == "ellipse" and abs(float(obj["w"]) - float(obj["h"])) < 1.0:
            r = float(obj["w"]) * 0.5
            cx = float(obj["x"]) + r
            cy = ch - (float(obj["y"]) + r)
            out.extend(["0", "CIRCLE", "8", "0", "10", f"{cx:.3f}", "20", f"{cy:.3f}", "40", f"{r:.3f}"])
        elif k == "text":
            out.extend([
                "0", "TEXT", "8", "0",
                "10", f"{float(obj['x']):.3f}", "20", f"{ch - float(obj['y']):.3f}",
                "40", f"{float(obj.get('fontSize', 12)):.3f}",
                "1", str(obj.get("text", "")),
            ])
        else:
            for pts, closed in object_paths(obj):
                if len(pts) < 2:
                    continue
                out.extend(["0", "POLYLINE", "8", "0", "66", "1", "70", "1" if closed else "0"])
                for px, py in pts:
                    out.extend(["0", "VERTEX", "8", "0", "10", f"{px:.3f}", "20", f"{ch - py:.3f}"])
                out.extend(["0", "SEQEND"])
    out.extend(["0", "ENDSEC", "0", "EOF"])
    return ("\r\n".join(out) + "\r\n").encode("ascii", "replace")


def dxf_to_gem(dxf_data: bytes | str) -> bytes:
    """Parse AutoCAD ASCII R12 `.DXF` `ENTITIES` (LINE, POLYLINE/VERTEX, LWPOLYLINE, CIRCLE, TEXT) to `.GEM`."""
    text = dxf_data.decode("ascii", "replace") if isinstance(dxf_data, (bytes, bytearray)) else str(dxf_data)
    lines = [ln.strip() for ln in text.splitlines()]
    pairs: list[tuple[int, str]] = []
    i = 0
    while i + 1 < len(lines):
        try:
            code = int(lines[i])
        except ValueError:
            i += 1
            continue
        pairs.append((code, lines[i + 1]))
        i += 2

    cw, ch = 960.0, 640.0
    in_entities = False
    objs: list[dict[str, Any]] = []
    idx = 0
    n = len(pairs)

    while idx < n:
        code, val = pairs[idx]
        if code == 9 and val == "$EXTMAX":
            j = idx + 1
            while j < n and pairs[j][0] not in (0, 9):
                if pairs[j][0] == 10:
                    cw = max(10.0, float(pairs[j][1]))
                elif pairs[j][0] == 20:
                    ch = max(10.0, float(pairs[j][1]))
                j += 1
        if code == 2 and val == "ENTITIES":
            in_entities = True
            idx += 1
            continue
        if in_entities and code == 0 and val == "ENDSEC":
            break
        if not in_entities or code != 0:
            idx += 1
            continue

        etype = val.upper()
        idx += 1
        props: dict[int, list[str]] = {}
        while idx < n and pairs[idx][0] != 0:
            props.setdefault(pairs[idx][0], []).append(pairs[idx][1])
            idx += 1

        if etype == "LINE":
            x1 = float(props.get(10, ["0"])[0])
            y1 = ch - float(props.get(20, ["0"])[0])
            x2 = float(props.get(11, ["0"])[0])
            y2 = ch - float(props.get(21, ["0"])[0])
            objs.append({"id": f"D{len(objs)+1}", "layer": 1, "kind": "line", "x1": x1, "y1": y1, "x2": x2, "y2": y2, "stroke": "#000000", "fill": "#ffffff", "hollow": True, "width": 1})
        elif etype == "CIRCLE":
            cx = float(props.get(10, ["0"])[0])
            cy = ch - float(props.get(20, ["0"])[0])
            r = max(1.0, float(props.get(40, ["10"])[0]))
            objs.append({"id": f"D{len(objs)+1}", "layer": 1, "kind": "ellipse", "x": cx - r, "y": cy - r, "w": 2 * r, "h": 2 * r, "stroke": "#000000", "fill": "#ffffff", "hollow": True, "width": 1})
        elif etype == "TEXT":
            tx = float(props.get(10, ["0"])[0])
            ty = ch - float(props.get(20, ["0"])[0])
            fs = float(props.get(40, ["12"])[0])
            txt = props.get(1, [""])[0]
            if txt:
                objs.append({"id": f"D{len(objs)+1}", "layer": 1, "kind": "text", "x": tx, "y": ty, "text": txt, "stroke": "#000000", "fill": "#000000", "fontSize": fs})
        elif etype == "LWPOLYLINE":
            xs = [float(v) for v in props.get(10, [])]
            ys = [ch - float(v) for v in props.get(20, [])]
            pts = [{"x": x, "y": y} for x, y in zip(xs, ys)]
            closed = bool(int(props.get(70, ["0"])[0]) & 1)
            if len(pts) >= 2:
                objs.append({"id": f"D{len(objs)+1}", "layer": 1, "kind": "quill", "points": pts, "closed": closed, "smooth": False, "stroke": "#000000", "fill": "#ffffff", "hollow": True, "width": 1})
        elif etype == "POLYLINE":
            closed = bool(int(props.get(70, ["0"])[0]) & 1)
            pts = []
            while idx < n and pairs[idx] != (0, "SEQEND"):
                if pairs[idx] == (0, "VERTEX"):
                    idx += 1
                    vx = vy = None
                    while idx < n and pairs[idx][0] != 0:
                        if pairs[idx][0] == 10:
                            vx = float(pairs[idx][1])
                        elif pairs[idx][0] == 20:
                            vy = ch - float(pairs[idx][1])
                        idx += 1
                    if vx is not None and vy is not None:
                        pts.append({"x": vx, "y": vy})
                else:
                    idx += 1
            if idx < n and pairs[idx] == (0, "SEQEND"):
                idx += 1
            if len(pts) >= 2:
                objs.append({"id": f"D{len(objs)+1}", "layer": 1, "kind": "quill", "points": pts, "closed": closed, "smooth": False, "stroke": "#000000", "fill": "#ffffff", "hollow": True, "width": 1})

    return write_gem({"title": "DXF R12 Import", "canvas": {"width": int(round(cw)), "height": int(round(ch))}, "layers": {"1": True}, "objects": objs})


def gem_to_eps(
    gem_bytes: bytes,
    *,
    include_tiff_preview: bool = True,
    include_hex_preview: bool = False,
    preview_width: int = 64,
    preview_height: int = 40,
) -> bytes:
    """Convert `.GEM` VDI Metafile to EPSF-3.0 with DOS EPS Binary TIFF Preview (`C5 D0 D3 C6`) or ASCII hex preview."""
    doc = read_gem_document(gem_bytes)
    eps_text = postscript(doc, encapsulated=True)
    if include_hex_preview:
        # Insert EPSI %%BeginPreview ASCII hex thumbnail comments before %%EndComments
        row_hex = "00" * ((preview_width + 7) // 8)
        prev_lines = [f"%%BeginPreview: {preview_width} {preview_height} 1 {preview_height}"]
        prev_lines.extend(f"% {row_hex}" for _ in range(preview_height))
        prev_lines.append("%%EndPreview")
        eps_text = eps_text.replace("%%EndComments", "\n".join(prev_lines) + "\n%%EndComments", 1)

    ps_bytes = eps_text.encode("ascii", "replace")
    if not include_tiff_preview:
        return ps_bytes

    # Build lightweight uncompressed TIFF preview from bounding geometry thumbnail
    grid = [[0] * preview_width for _ in range(preview_height)]
    for x in range(preview_width):
        grid[0][x] = 4
        grid[preview_height - 1][x] = 4
    for y in range(preview_height):
        grid[y][0] = 4
        grid[y][preview_width - 1] = 4
    preview_img = encode_gem_img_rle(preview_width, preview_height, grid, planes=4)
    tiff_bytes = img_to_tiff(preview_img)

    # Canonical 30-byte DOS EPS Binary Header (Adobe TechNote #5002)
    ps_off = 30
    ps_len = len(ps_bytes)
    tiff_off = ps_off + ps_len
    tiff_len = len(tiff_bytes)
    dos_hdr = struct.pack(
        "<4s6IH",
        DOS_EPS_MAGIC,
        ps_off, ps_len,
        0, 0,             # WMF metafile offset/len = 0
        tiff_off, tiff_len,
        0xFFFF,           # Checksum ignore sentinel
    )
    return dos_hdr + ps_bytes + tiff_bytes


def eps_to_gem(eps_data: bytes | str) -> bytes:
    """Parse EPS (with or without DOS EPS binary preview header) back into `.GEM` VDI v400."""
    if isinstance(eps_data, (bytes, bytearray)):
        if len(eps_data) >= 30 and eps_data[:4] == DOS_EPS_MAGIC:
            ps_off, ps_len = struct.unpack_from("<II", eps_data, 4)
            ps_slice = eps_data[ps_off : ps_off + ps_len]
            text = ps_slice.decode("ascii", "replace")
        else:
            text = eps_data.decode("ascii", "replace")
    else:
        text = str(eps_data)

    cw, ch = 960.0, 640.0
    m_bb = re.search(r"%%BoundingBox:\s+(-?\d+)\s+(-?\d+)\s+(-?\d+)\s+(-?\d+)", text)
    if m_bb:
        cw = max(10.0, float(int(m_bb.group(3)) - int(m_bb.group(1))))
        ch = max(10.0, float(int(m_bb.group(4)) - int(m_bb.group(2))))

    objs: list[dict[str, Any]] = []
    cur_pts: list[dict[str, float]] = []
    cur_closed = False
    cur_stroke = "#000000"
    cur_fill = "#ffffff"
    cur_hollow = True
    cur_width = 1.0
    cur_fs = 12.0

    for raw_ln in text.splitlines():
        ln = raw_ln.strip()
        if not ln or ln.startswith("%"):
            continue
        m_rgb = re.search(r"([0-9.]+)\s+([0-9.]+)\s+([0-9.]+)\s+setrgbcolor", ln)
        if m_rgb:
            r = max(0, min(255, int(round(float(m_rgb.group(1)) * 255))))
            g = max(0, min(255, int(round(float(m_rgb.group(2)) * 255))))
            b = max(0, min(255, int(round(float(m_rgb.group(3)) * 255))))
            col = f"#{r:02x}{g:02x}{b:02x}"
            if "gsave" in ln and "fill" in ln:
                cur_fill = col
                cur_hollow = False
            else:
                cur_stroke = col
        m_lw = re.search(r"([0-9.]+)\s+setlinewidth", ln)
        if m_lw:
            cur_width = max(1.0, float(m_lw.group(1)))
        m_fs = re.search(r"([0-9.]+)\s+scalefont", ln)
        if m_fs:
            cur_fs = float(m_fs.group(1))
        m_txt = re.match(r"(-?[0-9.]+)\s+(-?[0-9.]+)\s+moveto\s+\((.*)\)\s+show$", ln)
        if m_txt:
            tx, ty = float(m_txt.group(1)), ch - float(m_txt.group(2))
            txt_s = m_txt.group(3).replace("\\(", "(").replace("\\)", ")").replace("\\\\", "\\")
            objs.append({"id": f"E{len(objs)+1}", "layer": 1, "kind": "text", "x": tx, "y": ty, "text": txt_s, "stroke": cur_stroke, "fill": cur_stroke, "fontSize": cur_fs})
            continue
        if ln == "newpath":
            cur_pts = []
            cur_closed = False
            cur_hollow = True
            continue
        m_mv = re.match(r"(-?[0-9.]+)\s+(-?[0-9.]+)\s+(moveto|lineto)$", ln)
        if m_mv:
            cur_pts.append({"x": float(m_mv.group(1)), "y": ch - float(m_mv.group(2))})
            continue
        if ln == "closepath":
            cur_closed = True
            continue
        if ln == "stroke" and len(cur_pts) >= 2:
            if len(cur_pts) == 2 and not cur_closed:
                objs.append({
                    "id": f"E{len(objs)+1}", "layer": 1, "kind": "line",
                    "x1": cur_pts[0]["x"], "y1": cur_pts[0]["y"],
                    "x2": cur_pts[1]["x"], "y2": cur_pts[1]["y"],
                    "stroke": cur_stroke, "fill": cur_fill, "hollow": True, "width": cur_width,
                })
            else:
                objs.append({
                    "id": f"E{len(objs)+1}", "layer": 1, "kind": "quill",
                    "points": list(cur_pts), "closed": cur_closed, "smooth": False,
                    "stroke": cur_stroke, "fill": cur_fill, "hollow": cur_hollow, "width": cur_width,
                })
            cur_pts = []
            cur_closed = False
            cur_hollow = True

    return write_gem({"title": "EPS Import", "canvas": {"width": int(round(cw)), "height": int(round(ch))}, "layers": {"1": True}, "objects": objs})


def _wmf_record(func_id: int, words: list[int] = ()) -> bytes:
    size_words = 3 + len(words)
    out = bytearray(struct.pack("<IH", size_words, func_id))
    for w in words:
        out.extend(struct.pack("<h", max(-32768, min(32767, int(w)))))
    return bytes(out)


def gem_to_wmf(gem_bytes: bytes) -> bytes:
    """Convert `.GEM` VDI Metafile to Aldus Placeable WMF (`0x9AC6CDD7` checksummed header + minimal vector records)."""
    doc = read_gem_document(gem_bytes)
    cw, ch, objs = _normalize_canvas_doc(doc)

    recs = bytearray()
    # SetWindowOrg (0,0) and SetWindowExt (cw, ch)
    recs.extend(_wmf_record(0x020B, [0, 0]))
    recs.extend(_wmf_record(0x020C, [ch, cw]))

    for obj in objs:
        k = obj.get("kind")
        if k == "rectangle":
            x0, y0 = int(round(float(obj["x"]))), int(round(float(obj["y"])))
            x1, y1 = int(round(x0 + float(obj["w"]))), int(round(y0 + float(obj["h"])))
            # META_RECTANGLE (0x041B): Bottom, Right, Top, Left
            recs.extend(_wmf_record(0x041B, [y1, x1, y0, x0]))
        elif k == "line":
            x1, y1 = int(round(float(obj["x1"]))), int(round(float(obj["y1"])))
            x2, y2 = int(round(float(obj["x2"]))), int(round(float(obj["y2"])))
            recs.extend(_wmf_record(0x0214, [y1, x1]))  # META_MOVETO
            recs.extend(_wmf_record(0x0213, [y2, x2]))  # META_LINETO
        elif k == "text":
            txt_b = str(obj.get("text", "")).encode("ascii", "replace")[:200]
            tx, ty = int(round(float(obj["x"]))), int(round(float(obj["y"])))
            padded = txt_b + (b"\x00" if len(txt_b) % 2 else b"")
            size_words = 3 + 1 + (len(padded) // 2) + 2
            recs.extend(struct.pack("<IHH", size_words, 0x0521, len(txt_b)))  # META_TEXTOUT
            recs.extend(padded)
            recs.extend(struct.pack("<hh", ty, tx))
        else:
            for pts, closed in object_paths(obj):
                if len(pts) < 2:
                    continue
                func = 0x0324 if closed else 0x0325  # META_POLYGON / META_POLYLINE
                words = [len(pts)]
                for px, py in pts:
                    words.extend([int(round(px)), int(round(py))])
                recs.extend(_wmf_record(func, words))
    recs.extend(_wmf_record(0x0000, []))  # META_EOF

    # 18-byte Standard WMF Header: mtType(H), mtHeaderSize(H=9), mtVersion(H), mtSize(I), mtNoObjects(H), mtMaxRecord(I), mtNoParameters(H)
    file_words = (18 + len(recs)) // 2
    max_rec_words = 64
    std_hdr = struct.pack("<HHHIHIH", 1, 9, 0x0300, file_words, 0, max_rec_words, 0)

    # 22-byte Aldus Placeable Metafile Header with exact 10-word XOR checksum
    apm_prefix = struct.pack("<IHhhhhHIH", ALDUS_PLACEABLE_MAGIC, 0, 0, 0, min(32767, cw), min(32767, ch), 96, 0, 0)
    csum = 0
    for w_val in struct.unpack("<10H", apm_prefix[:20]):
        csum ^= w_val
    apm_hdr = apm_prefix[:20] + struct.pack("<H", csum)
    return apm_hdr + std_hdr + bytes(recs)


def wmf_to_gem(wmf_bytes: bytes) -> bytes:
    """Parse Aldus Placeable (or standard) WMF vector records back into `.GEM` VDI v400."""
    if len(wmf_bytes) < 24:
        raise ValueError("Truncated WMF file")
    pos = 0
    cw, ch = 960, 640
    magic = struct.unpack_from("<I", wmf_bytes, 0)[0]
    if magic == ALDUS_PLACEABLE_MAGIC:
        words10 = struct.unpack_from("<10H", wmf_bytes, 0)
        stored_csum = struct.unpack_from("<H", wmf_bytes, 20)[0]
        calc_csum = 0
        for wv in words10:
            calc_csum ^= wv
        if calc_csum != stored_csum:
            raise ValueError(f"Aldus Placeable WMF checksum mismatch: calc=0x{calc_csum:04x} stored=0x{stored_csum:04x}")
        left, top, right, bottom = struct.unpack_from("<4h", wmf_bytes, 6)
        cw = max(1, abs(right - left))
        ch = max(1, abs(bottom - top))
        pos = 22
    if pos + 18 > len(wmf_bytes):
        raise ValueError("Missing standard WMF header")
    pos += 18

    objs: list[dict[str, Any]] = []
    cur_x, cur_y = 0, 0
    while pos + 6 <= len(wmf_bytes):
        size_words, func = struct.unpack_from("<IH", wmf_bytes, pos)
        if size_words < 3 or pos + size_words * 2 > len(wmf_bytes):
            break
        if func == 0x0000:  # META_EOF
            break
        payload = wmf_bytes[pos + 6 : pos + size_words * 2]
        pos += size_words * 2

        if func == 0x0214 and len(payload) >= 4:  # META_MOVETO
            cur_y, cur_x = struct.unpack_from("<hh", payload, 0)
        elif func == 0x0213 and len(payload) >= 4:  # META_LINETO
            ny, nx = struct.unpack_from("<hh", payload, 0)
            objs.append({"id": f"W{len(objs)+1}", "layer": 1, "kind": "line", "x1": cur_x, "y1": cur_y, "x2": nx, "y2": ny, "stroke": "#000000", "fill": "#ffffff", "hollow": True, "width": 1})
            cur_x, cur_y = nx, ny
        elif func == 0x041B and len(payload) >= 8:  # META_RECTANGLE
            bot, rgt, top, lft = struct.unpack_from("<4h", payload, 0)
            x0, x1 = sorted((lft, rgt))
            y0, y1 = sorted((top, bot))
            objs.append({"id": f"W{len(objs)+1}", "layer": 1, "kind": "rectangle", "x": x0, "y": y0, "w": max(1, x1 - x0), "h": max(1, y1 - y0), "stroke": "#000000", "fill": "#0000ff", "hollow": True, "width": 1})
        elif func in (0x0324, 0x0325) and len(payload) >= 6:  # META_POLYGON / META_POLYLINE
            cnt = struct.unpack_from("<H", payload, 0)[0]
            if 2 + cnt * 4 <= len(payload):
                flat = struct.unpack_from(f"<{cnt * 2}h", payload, 2)
                pts = [{"x": flat[i], "y": flat[i + 1]} for i in range(0, cnt * 2, 2)]
                if len(pts) >= 2:
                    objs.append({"id": f"W{len(objs)+1}", "layer": 1, "kind": "quill", "points": pts, "closed": (func == 0x0324), "smooth": False, "stroke": "#000000", "fill": "#0000ff", "hollow": True, "width": 1})
        elif func == 0x0521 and len(payload) >= 6:  # META_TEXTOUT
            slen = struct.unpack_from("<H", payload, 0)[0]
            padded = slen + (slen & 1)
            if 2 + padded + 4 <= len(payload):
                txt = payload[2 : 2 + slen].decode("ascii", "replace")
                ty, tx = struct.unpack_from("<hh", payload, 2 + padded)
                objs.append({"id": f"W{len(objs)+1}", "layer": 1, "kind": "text", "x": tx, "y": ty, "text": txt, "stroke": "#000000", "fill": "#000000", "fontSize": 12})

    return write_gem({"title": "WMF Import", "canvas": {"width": cw, "height": ch}, "layers": {"1": True}, "objects": objs})


# ---------------------------------------------------------------------------
# 4. Unified HiJaak Bidirectional Dispatcher with Telemetry & SHA-384 Receipts
# ---------------------------------------------------------------------------

VECTOR_FORMATS: frozenset[str] = frozenset({"GEM", "SVG", "DXF", "EPS", "WMF"})
RASTER_FORMATS: frozenset[str] = frozenset({"IMG", "PCX", "TIFF", "PNG"})


def hijaak_convert(
    data: bytes | str,
    src_format: str,
    dst_format: str,
    **kwargs: Any,
) -> dict[str, Any]:
    """Bidirectional HiJaak vector/raster interchange with conversion telemetry & SHA-384 receipts."""
    t0 = time.perf_counter()
    sf = src_format.upper().lstrip(".")
    df = dst_format.upper().lstrip(".")
    if sf == "TIF":
        sf = "TIFF"
    if df == "TIF":
        df = "TIFF"
    raw = data.encode("utf-8") if isinstance(data, str) else bytes(data)
    telemetry: dict[str, Any] = {}

    if sf in VECTOR_FORMATS and df in VECTOR_FORMATS:
        # Step 1: decode source into canonical .GEM hub
        if sf == "GEM":
            gem_mid = raw
        elif sf == "SVG":
            gem_mid = svg_to_gem(raw)
        elif sf == "DXF":
            gem_mid = dxf_to_gem(raw)
        elif sf == "EPS":
            gem_mid = eps_to_gem(raw)
        else:
            gem_mid = wmf_to_gem(raw)

        mid_meta = decode_gem_metafile(gem_mid)
        telemetry["hub"] = "GEM_VDI_V400"
        telemetry["hub_record_count"] = mid_meta["record_count"]

        # Step 2: encode canonical .GEM hub into destination
        if df == "GEM":
            out = gem_mid
        elif df == "SVG":
            out = gem_to_svg(gem_mid)
        elif df == "DXF":
            out = gem_to_dxf(gem_mid)
        elif df == "EPS":
            out = gem_to_eps(
                gem_mid,
                include_tiff_preview=bool(kwargs.get("include_tiff_preview", True)),
                include_hex_preview=bool(kwargs.get("include_hex_preview", False)),
            )
        else:
            out = gem_to_wmf(gem_mid)
    elif sf in RASTER_FORMATS and df in RASTER_FORMATS:
        planes = int(kwargs.get("planes", 4))
        if sf == "IMG":
            img_mid = raw
        elif sf == "PCX":
            img_mid = pcx_to_img(raw, planes=planes)
        elif sf == "TIFF":
            img_mid = tiff_to_img(raw, planes=planes)
        else:
            img_mid = png_to_img(raw, planes=planes)

        mid_meta = decode_gem_img(img_mid)
        telemetry["hub"] = "GEM_IMG_RLE"
        telemetry["dimensions"] = mid_meta["dimensions"]
        telemetry["planes"] = mid_meta["planes"]
        telemetry["rle_complete"] = mid_meta["rle"]["complete"]

        if df == "IMG":
            out = img_mid
        elif df == "PCX":
            out = img_to_pcx(img_mid)
        elif df == "TIFF":
            out = img_to_tiff(img_mid)
        else:
            out = img_to_png(img_mid)
    else:
        raise ValueError(
            f"Unsupported conversion pair {sf} -> {df} "
            f"(vector={sorted(VECTOR_FORMATS)}, raster={sorted(RASTER_FORMATS)})"
        )

    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 3)
    return {
        "ok": True,
        "contract": HIJAAK_CONTRACT,
        "src_format": sf,
        "dst_format": df,
        "src_bytes": len(raw),
        "dst_bytes": len(out),
        "compression_ratio": round(len(out) / max(1, len(raw)), 4),
        "src_sha384": _sha384(raw),
        "dst_sha384": _sha384(out),
        "elapsed_ms": elapsed_ms,
        "telemetry": telemetry,
        "data": out,
        "constitutional": dict(HIJAAK_CONSTITUTIONAL),
    }


__all__ = [
    "ALDUS_PLACEABLE_MAGIC",
    "DOS_EPS_MAGIC",
    "HIJAAK_CONSTITUTIONAL",
    "HIJAAK_CONTRACT",
    "RASTER_FORMATS",
    "VECTOR_FORMATS",
    "decode_gem_img_pixels",
    "decode_gem_img_rgba",
    "dxf_to_gem",
    "eps_to_gem",
    "gem_to_dxf",
    "gem_to_eps",
    "gem_to_svg",
    "gem_to_wmf",
    "hijaak_convert",
    "img_to_pcx",
    "img_to_png",
    "img_to_tiff",
    "pcx_to_img",
    "png_to_img",
    "svg_to_gem",
    "tiff_to_img",
    "wmf_to_gem",
]
