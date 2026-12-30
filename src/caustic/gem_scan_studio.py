"""Clean-Room GEM Scan Workshop & SM124 1-Bit Bitmap Studio (Pillar 14).

Provides a 100% headless-testable pure-Python RGBA/grayscale bitmap engine,
PyCairo pixel-level magnifier editor, Atari SM124 1-bit dithering algorithms,
and constitutional SHA-384 provenance sidecar export:

  - `ScanBuffer`: pure-Python RGBA/grayscale bitmap buffer (`width`, `height`,
    `pixels: bytearray`) with lossless `from_png` / `to_png`, `crop(x, y, w, h)`,
    `rotate_90(times)`, `flip_horizontal()`, `flip_vertical()`, `get_pixel`,
    `set_pixel(x, y, rgba)`, and Atari SM124 1-bit dithering
    (`dither_1bit(method="bayer4"|"floyd_steinberg"|"threshold")`).
  - `render_magnifier_surface(buf, center_x, center_y, zoom=12)` rendering a
    crisp zoomed pixel grid with PyCairo + coordinate/RGBA inspection HUD.
  - `export_png_with_provenance(buf, out_path)` writing the PNG image plus a
    `.sha384.json` constitutional provenance sidecar.
  - `GemScanStudioView`: theme-neutral GTK3 bitmap workshop (zero
    `background-color` and zero hardcoded surface hexes in CSS).

Constitutional Axiom:
  measurement != evidence != belief update != action
"""
from __future__ import annotations

from dataclasses import dataclass, field
import datetime
import hashlib
import io
import json
from pathlib import Path
import struct
from typing import Any, Callable, Mapping
import zlib

import cairo

# ---------------------------------------------------------------------------
# Constitutional Flags & Theme-Neutral GTK3 CSS
# ---------------------------------------------------------------------------

CONSTITUTIONAL_FLAGS: dict[str, bool] = {
    "advisory_only": True,
    "clinical_action_authorized": False,
    "cure_claim": False,
    "wet_lab_validation_required": True,
    "sentience_claimed": False,
    "zoe_clone_claimed": False,
    "l5_agi_qualified": False,
}

SCAN_STUDIO_CSS: str = """
.gem-scan-bar {
    padding: 4px 8px;
    border-bottom: 1px solid alpha(@theme_fg_color, 0.14);
}
.gem-scan-btn {
    padding: 3px 8px;
    border-radius: 6px;
    border: 1px solid alpha(@theme_fg_color, 0.16);
    background: alpha(@theme_fg_color, 0.04);
    background-image: none;
    box-shadow: none;
    font-size: 11px;
}
.gem-scan-btn:hover {
    background: alpha(@theme_fg_color, 0.11);
    border-color: alpha(@theme_fg_color, 0.30);
}
.gem-scan-btn-active {
    border-color: @theme_selected_bg_color;
    background: alpha(@theme_selected_bg_color, 0.22);
    font-weight: 700;
}
.gem-scan-readout {
    padding: 4px 10px;
    border-top: 1px solid alpha(@theme_fg_color, 0.10);
    font-size: 11px;
    opacity: 0.85;
}
"""

VALID_DITHER_METHODS: tuple[str, ...] = ("bayer4", "floyd_steinberg", "threshold")

# Canonical 4x4 Bayer ordered-dither threshold matrix (scaled 0..15 / 16)
_BAYER_4X4: tuple[tuple[int, int, int, int], ...] = (
    (0, 8, 2, 10),
    (12, 4, 14, 6),
    (3, 11, 1, 9),
    (15, 7, 13, 5),
)

_PNG_SIG: bytes = b"\x89PNG\r\n\x1a\n"


def _sha384_bytes(data: bytes) -> str:
    return hashlib.sha384(data).hexdigest()


def _utc_now_iso() -> str:
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _normalize_rgba_tuple(rgba: tuple[int, ...] | int) -> tuple[int, int, int, int]:
    if isinstance(rgba, int):
        v = max(0, min(255, rgba))
        return (v, v, v, 255)
    vals = [max(0, min(255, int(c))) for c in rgba]
    if len(vals) == 3:
        return (vals[0], vals[1], vals[2], 255)
    if len(vals) >= 4:
        return (vals[0], vals[1], vals[2], vals[3])
    raise ValueError(f"Expected 3-tuple RGB, 4-tuple RGBA, or grayscale int; got {rgba!r}")


# ---------------------------------------------------------------------------
# ---------------------------------------------------------------------------
# Pure-Python Lossless PNG Encoder / Decoder + Zero-Heap C99 Raster Bridge
# ---------------------------------------------------------------------------

import ctypes as _ctypes

_C99_RASTER_LIB: _ctypes.CDLL | None = None
_C99_RASTER_CHECKED: bool = False


def _get_c99_raster() -> _ctypes.CDLL | None:
    global _C99_RASTER_LIB, _C99_RASTER_CHECKED
    if _C99_RASTER_CHECKED:
        return _C99_RASTER_LIB
    _C99_RASTER_CHECKED = True
    so_path = Path(__file__).resolve().parents[2] / "native" / "c99" / "libdri_scan_raster.so"
    if so_path.is_file():
        try:
            lib = _ctypes.CDLL(str(so_path))
            vp = _ctypes.c_void_p
            u32 = _ctypes.c_uint32
            lib.dri_scan_rgba_to_bgra32.argtypes = [vp, vp, u32]
            lib.dri_scan_rgba_to_bgra32.restype = None
            lib.dri_scan_grayscale_rgba.argtypes = [vp, vp, u32]
            lib.dri_scan_grayscale_rgba.restype = None
            lib.dri_scan_dither_threshold.argtypes = [vp, vp, u32, u32]
            lib.dri_scan_dither_threshold.restype = None
            lib.dri_scan_dither_bayer4.argtypes = [vp, vp, u32, u32]
            lib.dri_scan_dither_bayer4.restype = None
            lib.dri_scan_dither_floyd_steinberg.argtypes = [vp, vp, u32, u32, vp, u32]
            lib.dri_scan_dither_floyd_steinberg.restype = _ctypes.c_int
            lib.dri_scan_rotate90_cw.argtypes = [vp, vp, u32, u32]
            lib.dri_scan_rotate90_cw.restype = None
            lib.dri_scan_flip_h.argtypes = [vp, vp, u32, u32]
            lib.dri_scan_flip_h.restype = None
            lib.dri_scan_png_unfilter.argtypes = [vp, vp, u32, u32, u32]
            lib.dri_scan_png_unfilter.restype = _ctypes.c_int
            _C99_RASTER_LIB = lib
        except OSError:
            _C99_RASTER_LIB = None
    return _C99_RASTER_LIB


def _c_buf(buf: bytearray | bytes) -> Any:
    if isinstance(buf, bytearray):
        return (_ctypes.c_uint8 * len(buf)).from_buffer(buf)
    return _ctypes.c_char_p(buf)


def _png_chunk(tag: bytes, payload: bytes) -> bytes:
    crc = zlib.crc32(payload, zlib.crc32(tag)) & 0xFFFFFFFF
    return struct.pack(">I", len(payload)) + tag + payload + struct.pack(">I", crc)


def _encode_rgba_png(width: int, height: int, pixels: bytes | bytearray) -> bytes:
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    stride = width * 4
    row_out = stride + 1
    raw_rows = bytearray(height * row_out)
    mv_src = memoryview(pixels)
    mv_dst = memoryview(raw_rows)
    for y in range(height):
        do = y * row_out + 1
        so = y * stride
        mv_dst[do : do + stride] = mv_src[so : so + stride]
    idat = zlib.compress(raw_rows, level=1)
    return _PNG_SIG + _png_chunk(b"IHDR", ihdr) + _png_chunk(b"IDAT", idat) + _png_chunk(b"IEND", b"")


def _paeth_predictor(a: int, b: int, c: int) -> int:
    p = a + b - c
    pa = abs(p - a)
    pb = abs(p - b)
    pc = abs(p - c)
    if pa <= pb and pa <= pc:
        return a
    if pb <= pc:
        return b
    return c


def _decode_png_to_rgba(raw: bytes) -> tuple[int, int, bytearray, str]:
    """Decode standard non-interlaced 8-bit PNG cleanly into RGBA bytearray."""
    if not raw.startswith(_PNG_SIG):
        raise ValueError("Input bytes do not start with PNG signature")
    pos = len(_PNG_SIG)
    width = height = bit_depth = color_type = interlace = 0
    idat_parts: list[bytes] = []

    while pos + 8 <= len(raw):
        length, ctype = struct.unpack(">I4s", raw[pos : pos + 8])
        pos += 8
        chunk_data = raw[pos : pos + length]
        pos += length + 4  # skip CRC
        if ctype == b"IHDR":
            width, height, bit_depth, color_type, _comp, _filt, interlace = struct.unpack(
                ">IIBBBBB", chunk_data
            )
        elif ctype == b"IDAT":
            idat_parts.append(chunk_data)
        elif ctype == b"IEND":
            break

    # Handle standard 8-bit Gray(0), RGB(2), GrayAlpha(4), RGBA(6)
    bpp_map = {0: 1, 2: 3, 4: 2, 6: 4}
    if bit_depth == 8 and interlace == 0 and color_type in bpp_map:
        bpp = bpp_map[color_type]
        decompressed = zlib.decompress(b"".join(idat_parts))
        stride = width * bpp
        recon = bytearray(height * stride)
        c99 = _get_c99_raster()
        if c99 is not None and len(decompressed) >= height * (stride + 1):
            rc = c99.dri_scan_png_unfilter(
                _ctypes.c_char_p(decompressed),
                (_ctypes.c_uint8 * len(recon)).from_buffer(recon),
                int(width),
                int(height),
                int(bpp),
            )
            if rc != 0:
                raise ValueError("Unsupported PNG filter in C99 unfilter")
        else:
            mv_src = memoryview(decompressed)
            src_off = 0
            for y in range(height):
                filt = decompressed[src_off]
                src_off += 1
                row_off = y * stride
                if filt == 0:
                    recon[row_off : row_off + stride] = mv_src[src_off : src_off + stride]
                elif filt == 1:
                    recon[row_off : row_off + bpp] = mv_src[src_off : src_off + bpp]
                    for i in range(bpp, stride):
                        recon[row_off + i] = (decompressed[src_off + i] + recon[row_off + i - bpp]) & 0xFF
                elif filt == 2:
                    if y == 0:
                        recon[row_off : row_off + stride] = mv_src[src_off : src_off + stride]
                    else:
                        prev_off = row_off - stride
                        for i in range(stride):
                            recon[row_off + i] = (decompressed[src_off + i] + recon[prev_off + i]) & 0xFF
                elif filt == 3:
                    prev_off = row_off - stride
                    for i in range(stride):
                        a = recon[row_off + i - bpp] if i >= bpp else 0
                        b = recon[prev_off + i] if y > 0 else 0
                        recon[row_off + i] = (decompressed[src_off + i] + ((a + b) >> 1)) & 0xFF
                elif filt == 4:
                    prev_off = row_off - stride
                    for i in range(stride):
                        a = recon[row_off + i - bpp] if i >= bpp else 0
                        b = recon[prev_off + i] if y > 0 else 0
                        c = recon[prev_off + i - bpp] if (y > 0 and i >= bpp) else 0
                        recon[row_off + i] = (decompressed[src_off + i] + _paeth_predictor(a, b, c)) & 0xFF
                else:
                    raise ValueError(f"Unsupported PNG filter {filt}")
                src_off += stride

        if color_type == 6:
            return width, height, recon, "RGBA"
        rgba = bytearray(width * height * 4)
        mode = "GRAY" if color_type in (0, 4) else "RGBA"
        if color_type == 0:
            for i, v in enumerate(recon):
                dst = i * 4
                rgba[dst] = v
                rgba[dst + 1] = v
                rgba[dst + 2] = v
                rgba[dst + 3] = 255
        elif color_type == 4:
            for i in range(width * height):
                dst = i * 4
                v = recon[i * 2]
                rgba[dst] = v
                rgba[dst + 1] = v
                rgba[dst + 2] = v
                rgba[dst + 3] = recon[i * 2 + 1]
        elif color_type == 2:
            for i in range(width * height):
                dst = i * 4
                s = i * 3
                rgba[dst] = recon[s]
                rgba[dst + 1] = recon[s + 1]
                rgba[dst + 2] = recon[s + 2]
                rgba[dst + 3] = 255
        return width, height, rgba, mode

    # Fallback to PyCairo for indexed/interlaced/16-bit PNGs
    surf = cairo.ImageSurface.create_from_png(io.BytesIO(raw))
    w, h = surf.get_width(), surf.get_height()
    data = bytes(surf.get_data())
    stride = surf.get_stride()
    rgba = bytearray(w * h * 4)
    for y in range(h):
        for x in range(w):
            o = y * stride + x * 4
            b_ch, g_ch, r_ch, a_ch = data[o : o + 4]
            if 0 < a_ch < 255:
                r_ch = min(255, int(round(r_ch * 255.0 / a_ch)))
                g_ch = min(255, int(round(g_ch * 255.0 / a_ch)))
                b_ch = min(255, int(round(b_ch * 255.0 / a_ch)))
            d = (y * w + x) * 4
            rgba[d : d + 4] = bytes((r_ch, g_ch, b_ch, a_ch))
    return w, h, rgba, "RGBA"


# ---------------------------------------------------------------------------
# ScanBuffer Pure-Python RGBA / Grayscale & SM124 1-Bit Engine
# ---------------------------------------------------------------------------


@dataclass
class ScanBuffer:
    """Pure-Python RGBA/grayscale bitmap buffer for GEM Scan Workshop."""

    width: int
    height: int
    pixels: bytearray
    mode: str = "RGBA"
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        self.width = int(self.width)
        self.height = int(self.height)
        if self.width <= 0 or self.height <= 0:
            raise ValueError(f"Invalid ScanBuffer dimensions {self.width}x{self.height}")
        expected = self.width * self.height * 4
        if not isinstance(self.pixels, bytearray):
            self.pixels = bytearray(self.pixels)
        if len(self.pixels) != expected:
            raise ValueError(
                f"ScanBuffer pixels length {len(self.pixels)} != expected {expected} ({self.width}x{self.height}x4)"
            )

    @classmethod
    def blank(
        cls,
        width: int,
        height: int,
        rgba: tuple[int, ...] | int = (255, 255, 255, 255),
        *,
        mode: str = "RGBA",
    ) -> ScanBuffer:
        r, g, b, a = _normalize_rgba_tuple(rgba)
        px = bytearray(bytes((r, g, b, a)) * (int(width) * int(height)))
        return cls(width=int(width), height=int(height), pixels=px, mode=mode)

    @classmethod
    def from_png(cls, source: str | Path | bytes) -> ScanBuffer:
        raw = Path(source).read_bytes() if isinstance(source, (str, Path)) else bytes(source)
        w, h, px, mode = _decode_png_to_rgba(raw)
        return cls(width=w, height=h, pixels=px, mode=mode)

    def to_png(self, out_path: str | Path | None = None) -> bytes:
        raw = _encode_rgba_png(self.width, self.height, self.pixels)
        if out_path is not None:
            p = Path(out_path)
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(raw)
        return raw

    def get_pixel(self, x: int, y: int) -> tuple[int, int, int, int]:
        if not (0 <= x < self.width and 0 <= y < self.height):
            raise IndexError(f"Pixel ({x}, {y}) out of bounds for {self.width}x{self.height}")
        o = (y * self.width + x) * 4
        return (self.pixels[o], self.pixels[o + 1], self.pixels[o + 2], self.pixels[o + 3])

    def set_pixel(self, x: int, y: int, rgba: tuple[int, ...] | int) -> None:
        if not (0 <= x < self.width and 0 <= y < self.height):
            raise IndexError(f"Pixel ({x}, {y}) out of bounds for {self.width}x{self.height}")
        r, g, b, a = _normalize_rgba_tuple(rgba)
        o = (y * self.width + x) * 4
        self.pixels[o] = r
        self.pixels[o + 1] = g
        self.pixels[o + 2] = b
        self.pixels[o + 3] = a

    def crop(self, x: int, y: int, w: int, h: int) -> ScanBuffer:
        x0 = max(0, min(self.width - 1, int(x)))
        y0 = max(0, min(self.height - 1, int(y)))
        cw = max(1, min(self.width - x0, int(w)))
        ch = max(1, min(self.height - y0, int(h)))
        out = bytearray(cw * ch * 4)
        for row in range(ch):
            src_s = ((y0 + row) * self.width + x0) * 4
            dst_s = row * cw * 4
            out[dst_s : dst_s + cw * 4] = self.pixels[src_s : src_s + cw * 4]
        return ScanBuffer(width=cw, height=ch, pixels=out, mode=self.mode, metadata=dict(self.metadata))

    def rotate_90(self, times: int = 1) -> ScanBuffer:
        """Rotate buffer clockwise by 90 degrees `times` times."""
        k = int(times) % 4
        if k == 0:
            return ScanBuffer(
                width=self.width,
                height=self.height,
                pixels=bytearray(self.pixels),
                mode=self.mode,
                metadata=dict(self.metadata),
            )
        c99 = _get_c99_raster()
        if c99 is not None:
            cur_px = self.pixels
            cw, ch = self.width, self.height
            for _ in range(k):
                out = bytearray(cw * ch * 4)
                c99.dri_scan_rotate90_cw(_c_buf(cur_px), _c_buf(out), int(cw), int(ch))
                cur_px = out
                cw, ch = ch, cw
            return ScanBuffer(width=cw, height=ch, pixels=cur_px, mode=self.mode, metadata=dict(self.metadata))
        try:
            import numpy as np  # lazy vectorized path

            arr = np.frombuffer(self.pixels, dtype=np.uint8).reshape(self.height, self.width, 4)
            rot = np.ascontiguousarray(np.rot90(arr, k=-k, axes=(0, 1)))
            nh, nw = rot.shape[0], rot.shape[1]
            return ScanBuffer(
                width=nw,
                height=nh,
                pixels=bytearray(rot.tobytes()),
                mode=self.mode,
                metadata=dict(self.metadata),
            )
        except Exception:
            pass
        cur = self
        for _ in range(k):
            nw, nh = cur.height, cur.width
            out = bytearray(nw * nh * 4)
            px = cur.pixels
            cw, ch = cur.width, cur.height
            for y in range(ch):
                nx = ch - 1 - y
                y_off = y * cw
                for x in range(cw):
                    so = (y_off + x) * 4
                    do = (x * nw + nx) * 4
                    out[do : do + 4] = px[so : so + 4]
            cur = ScanBuffer(width=nw, height=nh, pixels=out, mode=cur.mode, metadata=dict(cur.metadata))
        return cur

    def flip_horizontal(self) -> ScanBuffer:
        c99 = _get_c99_raster()
        if c99 is not None:
            out = bytearray(self.width * self.height * 4)
            c99.dri_scan_flip_h(_c_buf(self.pixels), _c_buf(out), int(self.width), int(self.height))
            return ScanBuffer(width=self.width, height=self.height, pixels=out, mode=self.mode, metadata=dict(self.metadata))
        try:
            import numpy as np

            arr = np.frombuffer(self.pixels, dtype=np.uint8).reshape(self.height, self.width, 4)
            flipped = np.ascontiguousarray(arr[:, ::-1, :])
            return ScanBuffer(
                width=self.width,
                height=self.height,
                pixels=bytearray(flipped.tobytes()),
                mode=self.mode,
                metadata=dict(self.metadata),
            )
        except Exception:
            pass
        out = bytearray(self.width * self.height * 4)
        w = self.width
        px = self.pixels
        for y in range(self.height):
            row_base = y * w
            for x in range(w):
                so = (row_base + x) * 4
                do = (row_base + (w - 1 - x)) * 4
                out[do : do + 4] = px[so : so + 4]
        return ScanBuffer(
            width=self.width, height=self.height, pixels=out, mode=self.mode, metadata=dict(self.metadata)
        )

    def flip_vertical(self) -> ScanBuffer:
        out = bytearray(self.width * self.height * 4)
        row_bytes = self.width * 4
        for y in range(self.height):
            so = y * row_bytes
            do = (self.height - 1 - y) * row_bytes
            out[do : do + row_bytes] = self.pixels[so : so + row_bytes]
        return ScanBuffer(
            width=self.width, height=self.height, pixels=out, mode=self.mode, metadata=dict(self.metadata)
        )

    def to_grayscale(self) -> ScanBuffer:
        c99 = _get_c99_raster()
        if c99 is not None:
            out = bytearray(self.width * self.height * 4)
            c99.dri_scan_grayscale_rgba(_c_buf(self.pixels), _c_buf(out), int(self.width * self.height))
            return ScanBuffer(width=self.width, height=self.height, pixels=out, mode="GRAY", metadata=dict(self.metadata))
        try:
            import numpy as np

            arr = np.frombuffer(self.pixels, dtype=np.uint8).reshape(self.height, self.width, 4)
            lum = np.rint(
                0.299 * arr[:, :, 0] + 0.587 * arr[:, :, 1] + 0.114 * arr[:, :, 2]
            ).clip(0, 255).astype(np.uint8)
            out_arr = np.empty_like(arr)
            out_arr[:, :, 0] = lum
            out_arr[:, :, 1] = lum
            out_arr[:, :, 2] = lum
            out_arr[:, :, 3] = arr[:, :, 3]
            return ScanBuffer(
                width=self.width,
                height=self.height,
                pixels=bytearray(out_arr.tobytes()),
                mode="GRAY",
                metadata=dict(self.metadata),
            )
        except Exception:
            pass
        out = bytearray(self.width * self.height * 4)
        px = self.pixels
        for o in range(0, self.width * self.height * 4, 4):
            lum = int(round(0.299 * px[o] + 0.587 * px[o + 1] + 0.114 * px[o + 2]))
            if lum < 0:
                lum = 0
            elif lum > 255:
                lum = 255
            out[o] = lum
            out[o + 1] = lum
            out[o + 2] = lum
            out[o + 3] = px[o + 3]
        return ScanBuffer(
            width=self.width, height=self.height, pixels=out, mode="GRAY", metadata=dict(self.metadata)
        )

    def dither_1bit(self, method: str = "bayer4") -> ScanBuffer:
        """Convert image to Atari SM124 1-bit monochrome (0 or 255) bitmap."""
        if method not in VALID_DITHER_METHODS:
            raise ValueError(
                f"Unknown dither method {method!r}; expected one of {VALID_DITHER_METHODS}"
            )
        w, h = self.width, self.height
        meta = dict(self.metadata)
        meta["dither_method"] = method
        meta["bit_depth"] = 1
        meta["target_display"] = "Atari SM124 1-Bit"

        c99 = _get_c99_raster()
        if c99 is not None:
            out = bytearray(w * h * 4)
            if method == "threshold":
                c99.dri_scan_dither_threshold(_c_buf(self.pixels), _c_buf(out), int(w * h), 128000)
                return ScanBuffer(width=w, height=h, pixels=out, mode="1BIT", metadata=meta)
            if method == "bayer4":
                c99.dri_scan_dither_bayer4(_c_buf(self.pixels), _c_buf(out), int(w), int(h))
                return ScanBuffer(width=w, height=h, pixels=out, mode="1BIT", metadata=meta)
            if method == "floyd_steinberg":
                err_len = 2 * (w + 2)
                err_buf = (_ctypes.c_int32 * err_len)()
                if c99.dri_scan_dither_floyd_steinberg(_c_buf(self.pixels), _c_buf(out), int(w), int(h), err_buf, int(err_len)) == 0:
                    return ScanBuffer(width=w, height=h, pixels=out, mode="1BIT", metadata=meta)

        if method in ("threshold", "bayer4"):
            try:
                import numpy as np

                arr = np.frombuffer(self.pixels, dtype=np.uint8).reshape(h, w, 4)
                luma = 0.299 * arr[:, :, 0] + 0.587 * arr[:, :, 1] + 0.114 * arr[:, :, 2]
                if method == "threshold":
                    bits = np.where(luma >= 128.0, np.uint8(255), np.uint8(0))
                else:
                    bmat = (np.asarray(_BAYER_4X4, dtype=np.float64) + 0.5) * (255.0 / 16.0)
                    tiled = np.tile(bmat, ((h + 3) // 4, (w + 3) // 4))[:h, :w]
                    bits = np.where(luma >= tiled, np.uint8(255), np.uint8(0))
                out_arr = np.empty((h, w, 4), dtype=np.uint8)
                out_arr[:, :, 0] = bits
                out_arr[:, :, 1] = bits
                out_arr[:, :, 2] = bits
                out_arr[:, :, 3] = 255
                return ScanBuffer(width=w, height=h, pixels=bytearray(out_arr.tobytes()), mode="1BIT", metadata=meta)
            except Exception:
                pass

        px = self.pixels
        luma = [
            0.299 * px[o] + 0.587 * px[o + 1] + 0.114 * px[o + 2]
            for o in range(0, w * h * 4, 4)
        ]
        out = bytearray(w * h * 4)
        white_px = b"\xff\xff\xff\xff"
        black_px = b"\x00\x00\x00\xff"

        if method == "threshold":
            for i, val in enumerate(luma):
                o = i * 4
                out[o : o + 4] = white_px if val >= 128.0 else black_px
        elif method == "bayer4":
            for y in range(h):
                brow = _BAYER_4X4[y & 3]
                y_off = y * w
                for x in range(w):
                    idx = y_off + x
                    thresh = (brow[x & 3] + 0.5) * (255.0 / 16.0)
                    o = idx * 4
                    out[o : o + 4] = white_px if luma[idx] >= thresh else black_px
        elif method == "floyd_steinberg":
            buf = luma
            w_m1 = w - 1
            h_m1 = h - 1
            k7 = 7.0 / 16.0
            k3 = 3.0 / 16.0
            k5 = 5.0 / 16.0
            k1 = 1.0 / 16.0
            for y in range(h):
                y_off = y * w
                has_next_y = y < h_m1
                for x in range(w):
                    idx = y_off + x
                    old = buf[idx]
                    o = idx * 4
                    if old >= 128.0:
                        err = old - 255.0
                        out[o : o + 4] = white_px
                    else:
                        err = old
                        out[o : o + 4] = black_px
                    if x < w_m1:
                        buf[idx + 1] += err * k7
                    if has_next_y:
                        nidx = idx + w
                        if x > 0:
                            buf[nidx - 1] += err * k3
                        buf[nidx] += err * k5
                        if x < w_m1:
                            buf[nidx + 1] += err * k1

        return ScanBuffer(width=w, height=h, pixels=out, mode="1BIT", metadata=meta)

    def to_cairo_surface(self) -> cairo.ImageSurface:
        """Convert ScanBuffer into a PyCairo ARGB32 ImageSurface (premultiplied BGRA)."""
        w, h = self.width, self.height
        c99 = _get_c99_raster()
        if c99 is not None:
            out = bytearray(w * h * 4)
            c99.dri_scan_rgba_to_bgra32(_c_buf(self.pixels), _c_buf(out), int(w * h))
            return cairo.ImageSurface.create_for_data(out, cairo.FORMAT_ARGB32, w, h, w * 4)
        try:
            import numpy as np

            arr = np.frombuffer(self.pixels, dtype=np.uint8).reshape(h, w, 4)
            bgra = np.empty_like(arr)
            a = arr[:, :, 3]
            if np.all(a == 255):
                bgra[:, :, 0] = arr[:, :, 2]
                bgra[:, :, 1] = arr[:, :, 1]
                bgra[:, :, 2] = arr[:, :, 0]
                bgra[:, :, 3] = 255
            else:
                a16 = a.astype(np.uint16)
                bgra[:, :, 0] = ((arr[:, :, 2].astype(np.uint16) * a16 + 127) // 255).astype(np.uint8)
                bgra[:, :, 1] = ((arr[:, :, 1].astype(np.uint16) * a16 + 127) // 255).astype(np.uint8)
                bgra[:, :, 2] = ((arr[:, :, 0].astype(np.uint16) * a16 + 127) // 255).astype(np.uint8)
                bgra[:, :, 3] = a
            raw_bgra = bytearray(bgra.tobytes())
            return cairo.ImageSurface.create_for_data(raw_bgra, cairo.FORMAT_ARGB32, w, h, w * 4)
        except Exception:
            pass
        surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, w, h)
        stride = surf.get_stride()
        data = surf.get_data()
        px = self.pixels
        for y in range(h):
            y_src = y * w * 4
            y_dst = y * stride
            for x in range(w):
                so = y_src + x * 4
                r, g, b, a = px[so], px[so + 1], px[so + 2], px[so + 3]
                if a < 255:
                    r = (r * a + 127) // 255
                    g = (g * a + 127) // 255
                    b = (b * a + 127) // 255
                do = y_dst + x * 4
                data[do] = b
                data[do + 1] = g
                data[do + 2] = r
                data[do + 3] = a
        surf.mark_dirty()
        return surf

    def sha384(self) -> str:
        return _sha384_bytes(self.to_png())

    def bind_telemetry(self, summary: Mapping[str, Any]) -> ScanBuffer:
        self.metadata["telemetry"] = dict(summary or {})
        return self


def build_gradient_test_scan(width: int = 64, height: int = 48) -> ScanBuffer:
    """Create a deterministic horizontal/vertical luminance ramp for Scan testing."""
    buf = ScanBuffer.blank(width, height)
    for y in range(height):
        for x in range(width):
            lum = int(round((x / max(1, width - 1)) * 220.0 + (y / max(1, height - 1)) * 35.0))
            lum = max(0, min(255, lum))
            buf.set_pixel(x, y, (lum, lum, min(255, lum + 12), 255))
    return buf


# ---------------------------------------------------------------------------
# PyCairo Pixel-Level Magnifier & Provenance Sidecar Export
# ---------------------------------------------------------------------------


def render_magnifier_surface(
    buf: ScanBuffer,
    center_x: int,
    center_y: int,
    zoom: int = 12,
    *,
    view_px: int = 288,
) -> cairo.ImageSurface:
    """Render a crisp zoomed pixel grid centered on `(center_x, center_y)`."""
    z = max(2, min(48, int(zoom)))
    hud_h = 26
    canvas_w = max(96, int(view_px))
    canvas_h = max(96, int(view_px)) + hud_h
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, canvas_w, canvas_h)
    cr = cairo.Context(surf)

    grid_h = canvas_h - hud_h
    cells_x = max(1, canvas_w // z)
    cells_y = max(1, grid_h // z)
    start_x = int(center_x) - cells_x // 2
    start_y = int(center_y) - cells_y // 2

    # Background checkerboard for out-of-bounds area
    cr.set_source_rgb(0.86, 0.87, 0.90)
    cr.rectangle(0.0, 0.0, canvas_w, grid_h)
    cr.fill()

    for gy in range(cells_y + 1):
        sy = start_y + gy
        py = gy * z
        for gx in range(cells_x + 1):
            sx = start_x + gx
            px = gx * z
            if 0 <= sx < buf.width and 0 <= sy < buf.height:
                r, g, b, a = buf.get_pixel(sx, sy)
                cr.set_source_rgba(r / 255.0, g / 255.0, b / 255.0, a / 255.0)
                cr.rectangle(px, py, z, z)
                cr.fill()
            else:
                if (gx + gy) % 2 == 0:
                    cr.set_source_rgb(0.78, 0.80, 0.84)
                    cr.rectangle(px, py, z, z)
                    cr.fill()

    # Crisp pixel grid hairlines when zoomed >= 4x
    if z >= 4:
        cr.set_source_rgba(0.25, 0.30, 0.38, 0.32)
        cr.set_line_width(0.6)
        for gx in range(cells_x + 1):
            cr.move_to(gx * z + 0.5, 0.0)
            cr.line_to(gx * z + 0.5, grid_h)
        for gy in range(cells_y + 1):
            cr.move_to(0.0, gy * z + 0.5)
            cr.line_to(canvas_w, gy * z + 0.5)
        cr.stroke()

    # Highlight reticle around center pixel
    rcx = (int(center_x) - start_x) * z
    rcy = (int(center_y) - start_y) * z
    cr.set_source_rgb(0.925, 0.282, 0.600)
    cr.set_line_width(2.0)
    cr.rectangle(rcx + 1.0, rcy + 1.0, max(2.0, z - 2.0), max(2.0, z - 2.0))
    cr.stroke()

    # Bottom HUD bar with exact pixel coordinates & RGBA readout
    cr.set_source_rgb(0.09, 0.10, 0.13)
    cr.rectangle(0.0, grid_h, canvas_w, hud_h)
    cr.fill()
    cr.select_font_face("Monospace", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_NORMAL)
    cr.set_font_size(10.0)
    cr.set_source_rgb(0.95, 0.96, 0.98)
    if 0 <= center_x < buf.width and 0 <= center_y < buf.height:
        rgba = buf.get_pixel(center_x, center_y)
        hud_txt = f"({center_x},{center_y}) RGBA={rgba} | {z}x | {buf.mode}"
    else:
        hud_txt = f"({center_x},{center_y}) OOB | {z}x | {buf.mode}"
    cr.move_to(8.0, grid_h + 17.0)
    cr.show_text(hud_txt)

    surf.flush()
    return surf


def export_png_with_provenance(
    buf: ScanBuffer,
    out_path: str | Path,
    *,
    telemetry: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Write PNG image and sibling `.sha384.json` constitutional provenance sidecar."""
    png_path = Path(out_path)
    png_path.parent.mkdir(parents=True, exist_ok=True)
    png_bytes = buf.to_png(png_path)
    digest = _sha384_bytes(png_bytes)

    sidecar_path = Path(f"{png_path}.sha384.json")
    provenance = {
        "schema": "gem.scan.provenance.v1",
        "exported_utc": _utc_now_iso(),
        "artifact_file": png_path.name,
        "png_path": str(png_path),
        "sidecar_path": str(sidecar_path),
        "sha384": digest,
        "bytes": len(png_bytes),
        "width": buf.width,
        "height": buf.height,
        "mode": buf.mode,
        "metadata": dict(buf.metadata),
        "telemetry": dict(telemetry) if telemetry is not None else dict(buf.metadata.get("telemetry", {})),
        "constitutional_flags": dict(CONSTITUTIONAL_FLAGS),
    }
    sidecar_path.write_text(json.dumps(provenance, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return provenance


# ---------------------------------------------------------------------------
# Theme-Neutral GTK3 Scan Workshop View (Lazy GTK Import)
# ---------------------------------------------------------------------------


def _import_gtk() -> tuple[Any, Any]:
    import gi

    gi.require_version("Gtk", "3.0")
    from gi.repository import Gdk, Gtk

    return Gtk, Gdk


class GemScanStudioView:
    """Theme-neutral GTK3 GEM Scan Workshop with crop/rotate/flip/dither & magnifier."""

    def __init__(
        self,
        buffer: ScanBuffer | None = None,
        *,
        on_export_png: Callable[[ScanBuffer], Any] | None = None,
    ) -> None:
        Gtk, Gdk = _import_gtk()
        self._Gtk = Gtk
        self._Gdk = Gdk
        self._on_export_png = on_export_png
        self._buf: ScanBuffer = buffer or build_gradient_test_scan(48, 36)
        self._cx: int = self._buf.width // 2
        self._cy: int = self._buf.height // 2
        self._zoom: int = 12
        self._paint_rgba: tuple[int, int, int, int] = (0, 0, 0, 255)
        self.widget = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self._build_ui()

    def _build_ui(self) -> None:
        Gtk = self._Gtk
        Gdk = self._Gdk

        bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=5)
        bar.get_style_context().add_class("gem-scan-bar")

        for lbl, cb in (
            ("Crop 75%", self.crop_center_75),
            ("Rot 90", self.rotate_cw),
            ("Flip H", self.flip_h),
            ("Flip V", self.flip_v),
        ):
            b = Gtk.Button(label=lbl)
            b.get_style_context().add_class("gem-scan-btn")
            b.connect("clicked", lambda _b, fn=cb: fn())
            bar.pack_start(b, False, False, 0)

        self.dither_combo = Gtk.ComboBoxText()
        for m in VALID_DITHER_METHODS:
            self.dither_combo.append(m, f"SM124: {m}")
        self.dither_combo.set_active_id("bayer4")
        bar.pack_start(self.dither_combo, False, False, 0)

        dither_btn = Gtk.Button(label="Dither 1-Bit")
        dither_btn.get_style_context().add_class("gem-scan-btn")
        dither_btn.connect("clicked", lambda *_: self.apply_selected_dither())
        bar.pack_start(dither_btn, False, False, 0)

        self.zoom_spin = Gtk.SpinButton.new_with_range(4, 32, 2)
        self.zoom_spin.set_value(self._zoom)
        self.zoom_spin.connect("value-changed", self._on_zoom_changed)
        bar.pack_start(self.zoom_spin, False, False, 0)

        exp_btn = Gtk.Button(label="Export PNG")
        exp_btn.get_style_context().add_class("gem-scan-btn")
        exp_btn.get_style_context().add_class("gem-scan-btn-active")
        exp_btn.connect("clicked", lambda *_: self._on_export_png and self._on_export_png(self._buf))
        bar.pack_end(exp_btn, False, False, 0)

        self.widget.pack_start(bar, False, False, 0)

        self.canvas = Gtk.DrawingArea()
        self.canvas.set_size_request(320, 314)
        self.canvas.add_events(Gdk.EventMask.BUTTON_PRESS_MASK)
        self.canvas.connect("draw", self._on_draw)
        self.canvas.connect("button-press-event", self._on_click)
        self.widget.pack_start(self.canvas, True, True, 0)

        self.readout_lbl = Gtk.Label(label="", xalign=0)
        self.readout_lbl.get_style_context().add_class("gem-scan-readout")
        self.widget.pack_end(self.readout_lbl, False, False, 0)
        self._update_readout()

    def current_buffer(self) -> ScanBuffer:
        return self._buf

    def set_buffer(self, buf: ScanBuffer) -> None:
        self._buf = buf
        self._cx = buf.width // 2
        self._cy = buf.height // 2
        self._update_readout()
        self.canvas.queue_draw()

    def set_telemetry(self, summary: Mapping[str, Any]) -> None:
        self._buf.bind_telemetry(summary)
        self._update_readout()

    def crop_center_75(self) -> None:
        nw = max(4, int(self._buf.width * 0.75))
        nh = max(4, int(self._buf.height * 0.75))
        ox = (self._buf.width - nw) // 2
        oy = (self._buf.height - nh) // 2
        self.set_buffer(self._buf.crop(ox, oy, nw, nh))

    def rotate_cw(self) -> None:
        self.set_buffer(self._buf.rotate_90(1))

    def flip_h(self) -> None:
        self.set_buffer(self._buf.flip_horizontal())

    def flip_v(self) -> None:
        self.set_buffer(self._buf.flip_vertical())

    def apply_selected_dither(self) -> None:
        m = self.dither_combo.get_active_id() or "bayer4"
        self.set_buffer(self._buf.dither_1bit(method=m))

    def _on_zoom_changed(self, spin: Any) -> None:
        self._zoom = int(spin.get_value())
        self._update_readout()
        self.canvas.queue_draw()

    def _on_click(self, widget: Any, ev: Any) -> bool:
        alloc = widget.get_allocation()
        view_px = max(96, min(alloc.width, alloc.height - 26))
        cells = max(1, view_px // self._zoom)
        sx = (self._cx - cells // 2) + int(ev.x // self._zoom)
        sy = (self._cy - cells // 2) + int(ev.y // self._zoom)
        if 0 <= sx < self._buf.width and 0 <= sy < self._buf.height:
            self._cx, self._cy = sx, sy
            self._buf.set_pixel(sx, sy, self._paint_rgba)
            self._draw_rev = getattr(self, "_draw_rev", 0) + 1
            self._update_readout()
            self.canvas.queue_draw()
            return True
        return False

    def _update_readout(self) -> None:
        self.readout_lbl.set_text(
            f"Scan {self._buf.width}x{self._buf.height} ({self._buf.mode}) | "
            f"Center ({self._cx}, {self._cy}) | Magnifier {self._zoom}x"
        )

    def _on_draw(self, widget: Any, cr: cairo.Context) -> bool:
        alloc = widget.get_allocation()
        view_px = max(96, min(alloc.width, alloc.height - 26))
        cache_key = (id(self._buf), self._buf.width, self._buf.height, self._buf.mode, self._cx, self._cy, self._zoom, view_px, getattr(self, "_draw_rev", 0))
        if getattr(self, "_mfdb_cache_key", None) != cache_key or getattr(self, "_mfdb_surface", None) is None:
            self._mfdb_surface = render_magnifier_surface(self._buf, self._cx, self._cy, zoom=self._zoom, view_px=view_px)
            self._mfdb_cache_key = cache_key
        cr.set_source_surface(self._mfdb_surface, 0.0, 0.0)
        cr.paint()
        return True


__all__ = [
    "CONSTITUTIONAL_FLAGS",
    "SCAN_STUDIO_CSS",
    "VALID_DITHER_METHODS",
    "GemScanStudioView",
    "ScanBuffer",
    "build_gradient_test_scan",
    "export_png_with_provenance",
    "render_magnifier_surface",
]
