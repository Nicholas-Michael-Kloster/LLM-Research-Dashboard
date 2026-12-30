"""Phase 2: Clean-Room GEM VDI Metafile (.GEM) & Presentation Team (.PTP) Engine.

100% original clean-room parser and 4K PyCairo vector renderer for:
  - Digital Research GEM VDI Metafiles (.GEM, magic 0xFFFF, little-endian or
    big-endian 16-bit word streams) covering polylines (v_pline), polymarkers
    (v_pmarker), text (v_gtext), filled polygons (v_fillarea), GDPs (bar, arc,
    pie, circle, ellipse, elliptical arc/pie, rounded rect, justified text),
    color palette (vs_color), line/fill/text attributes, and clip rects.
  - Digital Research Presentation Team 2.0 (.PTP) deck manifests (extracting
    ordered VISUAL*.PTS / GRAPH*.GRF slide entries and provenance hashes).
  - Native GEM-N bridge: renders any .GEM file directly to crisp 4K PNG, SVG,
    or vector PDF via PyCairo, and builds unified GEM-N Presentation Decks
    combining live Unified Spine + Rome OS 4-OS Fleet telemetry with imported
    vector visual slides.

Zero copyrighted third-party binaries or assets are embedded in this module.
Constitutional invariants: advisory_only=True, clinical_action_authorized=False,
cure_claim=False, wet_lab_validation_required=True, sentience_claimed=False,
zoe_clone_claimed=False, l5_agi_qualified=False.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import hashlib
import math
from pathlib import Path
import re
import struct
from typing import Any, Mapping, Sequence

import cairo

from .gem_formats.metafile import APPENDIX_F_METAFILE_FUNCTIONS, VDI_META_OPCODES

GEM_VDI_ENGINE_CONTRACT = "gem-cleanroom-vdi-metafile/v1.1"

# Standard GEM VDI 16-color default palette (0=White, 1=Black, 2=Red, ...)
DEFAULT_VDI_PALETTE: dict[int, tuple[float, float, float]] = {
    0: (1.0, 1.0, 1.0),       # White
    1: (0.06, 0.07, 0.09),    # Black / Ink
    2: (0.85, 0.16, 0.22),    # Red
    3: (0.12, 0.68, 0.34),    # Green
    4: (0.15, 0.42, 0.92),    # Blue
    5: (0.08, 0.72, 0.80),    # Cyan
    6: (0.94, 0.78, 0.12),    # Yellow
    7: (0.86, 0.22, 0.62),    # Magenta
    8: (0.76, 0.78, 0.82),    # Light Gray
    9: (0.42, 0.45, 0.50),    # Dark Gray
    10: (0.58, 0.10, 0.14),   # Dark Red
    11: (0.08, 0.44, 0.22),   # Dark Green
    12: (0.08, 0.22, 0.58),   # Dark Blue
    13: (0.05, 0.44, 0.50),   # Dark Cyan
    14: (0.62, 0.50, 0.06),   # Dark Yellow / Gold
    15: (0.54, 0.12, 0.38),   # Dark Magenta
}


@dataclass(frozen=True)
class GemMetafileHeader:
    magic: int
    header_words: int
    version: int
    ndc_flag: int
    x_min: int
    y_min: int
    x_max: int
    y_max: int
    page_w_tenths_mm: int
    page_h_tenths_mm: int
    llx: int
    lly: int
    urx: int
    ury: int
    endian: str  # "<" or ">"


@dataclass(frozen=True)
class GemVdiRecord:
    opcode: int
    sub_opcode: int
    points: tuple[tuple[int, int], ...]
    intin: tuple[int, ...]


@dataclass
class GemMetafileDocument:
    source_name: str
    sha384: str
    header: GemMetafileHeader
    records: list[GemVdiRecord] = field(default_factory=list)
    opcode_counts: dict[int, int] = field(default_factory=dict)
    _cached_bounds: tuple[float, float, float, float] | None = field(default=None, init=False, repr=False)

    def bounds(self) -> tuple[float, float, float, float]:
        """Compute & cache robust bounding box across header extents and actual vector points."""
        if self._cached_bounds is not None:
            return self._cached_bounds
        min_x = float("inf")
        max_x = float("-inf")
        min_y = float("inf")
        max_y = float("-inf")
        for rec in self.records:
            if rec.opcode in (6, 7, 8, 9, 11, 114):
                for x, y in rec.points:
                    if x < min_x: min_x = x
                    if x > max_x: max_x = x
                    if y < min_y: min_y = y
                    if y > max_y: max_y = y
        if max_x > min_x and max_y > min_y:
            self._cached_bounds = (float(min_x), float(min_y), float(max_x), float(max_y))
            return self._cached_bounds
        h = self.header
        x0, x1 = sorted((float(h.x_min), float(h.x_max)))
        y0, y1 = sorted((float(h.y_min), float(h.y_max)))
        if x1 <= x0:
            x0, x1 = -8000.0, 8000.0
        if y1 <= y0:
            y0, y1 = -6000.0, 6000.0
        self._cached_bounds = (x0, y0, x1, y1)
        return self._cached_bounds

    def summary(self) -> dict[str, Any]:
        x0, y0, x1, y1 = self.bounds()
        return {
            "contract": GEM_VDI_ENGINE_CONTRACT,
            "source_name": self.source_name,
            "sha384": self.sha384,
            "version": self.header.version,
            "ndc_flag": self.header.ndc_flag,
            "endian": self.header.endian,
            "record_count": len(self.records),
            "opcode_counts": dict(self.opcode_counts),
            "bounds": [x0, y0, x1, y1],
        }


def parse_gem_metafile_bytes(data: bytes, *, source_name: str = "inline.gem") -> GemMetafileDocument:
    """Parse a Digital Research .GEM VDI Metafile binary stream."""
    if len(data) < 28:
        raise ValueError(f"{source_name}: file too short ({len(data)} bytes) for GEM metafile header")
    magic_le = struct.unpack_from("<H", data, 0)[0]
    if magic_le != 0xFFFF:
        raise ValueError(f"{source_name}: invalid GEM metafile magic 0x{magic_le:04X} (expected 0xFFFF)")

    hdr_le = struct.unpack_from("<H", data, 2)[0]
    hdr_be = struct.unpack_from(">H", data, 2)[0]
    endian = "<" if 12 <= hdr_le <= 64 else (">" if 12 <= hdr_be <= 64 else "<")

    hdr_words = struct.unpack_from(f"{endian}H", data, 2)[0]
    hdr_bytes = max(28, hdr_words * 2)
    if hdr_bytes > len(data):
        raise ValueError(f"{source_name}: declared header {hdr_bytes}B exceeds file length {len(data)}B")

    ver, ndc = struct.unpack_from(f"{endian}2H", data, 4)
    xmin, ymin, xmax, ymax = struct.unpack_from(f"{endian}4h", data, 8)
    pw, ph = struct.unpack_from(f"{endian}2H", data, 16)
    llx, lly, urx, ury = struct.unpack_from(f"{endian}4h", data, 20)

    header = GemMetafileHeader(
        magic=0xFFFF,
        header_words=hdr_words,
        version=ver,
        ndc_flag=ndc,
        x_min=xmin,
        y_min=ymin,
        x_max=xmax,
        y_max=ymax,
        page_w_tenths_mm=pw,
        page_h_tenths_mm=ph,
        llx=llx,
        lly=lly,
        urx=urx,
        ury=ury,
        endian=endian,
    )

    records: list[GemVdiRecord] = []
    op_counts: dict[int, int] = {}
    pos = hdr_bytes
    n_bytes = len(data)
    while pos + 2 <= n_bytes:
        op = struct.unpack_from(f"{endian}H", data, pos)[0]
        if op == 0xFFFF:
            break
        if pos + 8 > n_bytes:
            break
        n_pts, n_int, sub = struct.unpack_from(f"{endian}3H", data, pos + 2)
        rec_end = pos + 8 + (n_pts * 4) + (n_int * 2)
        if rec_end > n_bytes:
            break
        if n_pts:
            flat = struct.unpack_from(f"{endian}{2 * n_pts}h", data, pos + 8)
            pts_t = tuple((flat[i], flat[i + 1]) for i in range(0, 2 * n_pts, 2))
            p_cur = pos + 8 + 4 * n_pts
        else:
            pts_t = ()
            p_cur = pos + 8
        intin = struct.unpack_from(f"{endian}{n_int}h", data, p_cur) if n_int else ()
        records.append(GemVdiRecord(opcode=op, sub_opcode=sub, points=pts_t, intin=intin))
        op_counts[op] = op_counts.get(op, 0) + 1
        pos = rec_end

    return GemMetafileDocument(
        source_name=source_name,
        sha384=hashlib.sha384(data).hexdigest(),
        header=header,
        records=records,
        opcode_counts=op_counts,
    )


_PARSED_METAFILE_CACHE: dict[tuple[str, int, int], GemMetafileDocument] = {}
_VDI_PATTERN_CACHE: dict[tuple[int, int, tuple[float, float, float]], cairo.SurfacePattern] = {}


def parse_gem_metafile(path: str | Path) -> GemMetafileDocument:
    p = Path(path)
    st = p.stat()
    key = (str(p.resolve()), st.st_mtime_ns, st.st_size)
    cached = _PARSED_METAFILE_CACHE.get(key)
    if cached is not None:
        return cached
    doc = parse_gem_metafile_bytes(p.read_bytes(), source_name=p.name)
    if len(_PARSED_METAFILE_CACHE) >= 64:
        _PARSED_METAFILE_CACHE.pop(next(iter(_PARSED_METAFILE_CACHE)))
    _PARSED_METAFILE_CACHE[key] = doc
    return doc


def render_gem_metafile_to_context(
    ctx: cairo.Context,
    doc: GemMetafileDocument,
    width: float,
    height: float,
    *,
    padding: float = 28.0,
    background_rgb: tuple[float, float, float] | None = (0.055, 0.062, 0.078),
    invert_ink_for_dark_bg: bool = True,
) -> dict[str, Any]:
    """Render a parsed GEM VDI Metafile onto any PyCairo surface (PNG/SVG/PDF)."""
    ctx.save()
    if background_rgb is not None:
        ctx.set_source_rgb(*background_rgb)
        ctx.rectangle(0.0, 0.0, width, height)
        ctx.fill()

    x0, y0, x1, y1 = doc.bounds()
    span_x = max(1.0, x1 - x0)
    span_y = max(1.0, y1 - y0)
    usable_w = max(1.0, width - 2.0 * padding)
    usable_h = max(1.0, height - 2.0 * padding)
    scale = min(usable_w / span_x, usable_h / span_y)
    off_x = (width - span_x * scale) * 0.5
    off_y = (height - span_y * scale) * 0.5

    # GEM NDC (ndc_flag == 0) has +Y upward; RC (ndc_flag == 2) has +Y downward
    # If header llx/lly/urx/ury has lly > ury, Y increases downward (standard RC).
    y_down = (doc.header.ndc_flag == 2) or (doc.header.lly > doc.header.ury)
    kx = scale
    bx = off_x - x0 * scale
    if y_down:
        ky = scale
        by = off_y - y0 * scale
    else:
        ky = -scale
        by = height - off_y + y0 * scale

    def _sync_affine() -> None:
        nonlocal kx, bx, ky, by
        kx = scale
        bx = off_x - x0 * scale
        if y_down:
            ky = scale
            by = off_y - y0 * scale
        else:
            ky = -scale
            by = height - off_y + y0 * scale

    def tx(x: float) -> float:
        return x * kx + bx

    def ty(y: float) -> float:
        return y * ky + by

    palette = dict(DEFAULT_VDI_PALETTE)
    if invert_ink_for_dark_bg and background_rgb is not None and sum(background_rgb) < 0.6:
        # Swap white paper <-> dark ink cleanly so 1990 line art pops on Obsidian Dark
        palette[0] = (0.09, 0.10, 0.13)
        palette[1] = (0.93, 0.95, 0.98)

    line_color = 1
    line_width = 1.5
    line_type = 1
    line_beg_style = 0  # 0=squared, 1=arrowed, 2=rounded
    line_end_style = 0
    marker_type = 3     # 1=dot, 2=plus, 3=asterisk, 4=square, 5=diag-cross, 6=diamond
    marker_height = 6.0
    marker_color = 1
    fill_color = 4
    fill_interior = 1   # 0=hollow, 1=solid, 2=pattern (1..24), 3=hatch (1..12)
    fill_style = 1
    fill_perimeter = 1
    text_color = 1
    text_height = 14.0
    text_font = 1
    text_effects = 0    # bit0=bold, bit1=light, bit2=italic, bit3=underline, bit4=outline
    text_h_align = 0    # 0=left, 1=center, 2=right
    text_v_align = 0    # 0=baseline, 1=half, 2=ascent, 3=bottom, 4=descent, 5=top
    writing_mode = 1    # 1=REPLACE, 2=TRANSPARENT, 3=XOR, 4=REV_TRANS
    clip_enabled = False
    fonts_loaded = 0
    page_mm10 = [doc.header.page_w_tenths_mm, doc.header.page_h_tenths_mm]
    primitives_drawn = 0
    group_stack: list[int] = []
    groups_seen = 0
    no_line_active = False
    no_line_primitives = 0
    shadow_active = False
    shadow_dx = 4.0
    shadow_dy = 4.0
    shadow_primitives = 0
    compound_area_depth = 0
    compound_areas_completed = 0
    meta_filenames: list[str] = []
    pattern_cache = _VDI_PATTERN_CACHE
    _last_font_key: tuple[str, int, int, float] | None = None
    _last_operator: int | None = None

    def color_rgb(idx: int) -> tuple[float, float, float]:
        return palette.get(int(idx) & 15, (0.38, 0.65, 0.98))

    def apply_writing_mode() -> None:
        nonlocal _last_operator
        op_code = (
            cairo.OPERATOR_SOURCE
            if writing_mode == 1
            else (cairo.OPERATOR_DIFFERENCE if writing_mode == 3 else cairo.OPERATOR_OVER)
        )
        if op_code != _last_operator:
            ctx.set_operator(op_code)
            _last_operator = op_code

    def make_vdi_pattern(interior: int, style: int, rgb: tuple[float, float, float]) -> cairo.SurfacePattern:
        """Build crisp 16x16 procedural VDI pattern (1..24) or hatch (1..12) tile preserving 1-bit legibility."""
        key = (interior, style, rgb)
        cached = pattern_cache.get(key)
        if cached is not None:
            return cached
        tile = cairo.ImageSurface(cairo.FORMAT_ARGB32, 16, 16)
        tc = cairo.Context(tile)
        r, g, b = rgb
        if interior == 2:
            # 24 VDI halftone/dither & brick patterns (density escalates cleanly across styles)
            idx = max(1, min(24, style))
            if idx <= 8:
                step = max(2, 9 - idx)
                tc.set_source_rgba(r, g, b, 0.92)
                for py in range(0, 16, step):
                    off = (step // 2) if ((py // step) % 2) else 0
                    for px in range(off, 16, step):
                        tc.rectangle(px, py, max(1, step // 2), max(1, step // 2))
                tc.fill()
            elif idx <= 16:
                # Diagonal/weave patterns
                tc.set_source_rgba(r, g, b, 0.85)
                tc.set_line_width(1.25)
                gap = max(3, 18 - idx)
                for d in range(-16, 32, gap):
                    tc.move_to(d, 0)
                    tc.line_to(d + 16, 16)
                tc.stroke()
            else:
                # Brick / checkerboard / dense cross patterns
                tc.set_source_rgba(r, g, b, 0.88)
                tc.set_line_width(1.0)
                tc.move_to(0, 4); tc.line_to(16, 4)
                tc.move_to(0, 12); tc.line_to(16, 12)
                tc.move_to(4, 0); tc.line_to(4, 4)
                tc.move_to(12, 4); tc.line_to(12, 12)
                tc.move_to(4, 12); tc.line_to(4, 16)
                tc.stroke()
        else:
            # 12 VDI hatch styles (Balma & Fitler Ch 3 Fig 3.27)
            idx = max(1, min(12, style))
            tc.set_source_rgba(r, g, b, 0.90)
            tc.set_line_width(1.2)
            gap = 4 if idx > 6 else 8
            if idx in (1, 7):  # 45 deg forward slash
                for d in range(-16, 32, gap):
                    tc.move_to(d, 16); tc.line_to(d + 16, 0)
            elif idx in (2, 8):  # 135 deg backslash
                for d in range(-16, 32, gap):
                    tc.move_to(d, 0); tc.line_to(d + 16, 16)
            elif idx in (3, 9):  # diagonal crosshatch
                for d in range(-16, 32, gap):
                    tc.move_to(d, 16); tc.line_to(d + 16, 0)
                    tc.move_to(d, 0); tc.line_to(d + 16, 16)
            elif idx in (4, 10):  # horizontal
                for py in range(0, 16, gap):
                    tc.move_to(0, py + 0.5); tc.line_to(16, py + 0.5)
            elif idx in (5, 11):  # vertical
                for px in range(0, 16, gap):
                    tc.move_to(px + 0.5, 0); tc.line_to(px + 0.5, 16)
            else:  # 6, 12: orthogonal grid crosshatch
                for p in range(0, 16, gap):
                    tc.move_to(0, p + 0.5); tc.line_to(16, p + 0.5)
                    tc.move_to(p + 0.5, 0); tc.line_to(p + 0.5, 16)
            tc.stroke()
        pat = cairo.SurfacePattern(tile)
        pat.set_extend(cairo.EXTEND_REPEAT)
        pat.set_filter(cairo.FILTER_NEAREST)
        pattern_cache[key] = pat
        return pat

    def draw_vdi_arrow(x0: float, y0: float, x1: float, y1: float) -> None:
        ang = math.atan2(y1 - y0, x1 - x0)
        sz = max(6.0, min(14.0, line_width * 4.0))
        a1 = ang + math.radians(152.0)
        a2 = ang - math.radians(152.0)
        ctx.move_to(x1 + sz * math.cos(a1), y1 + sz * math.sin(a1))
        ctx.line_to(x1, y1)
        ctx.line_to(x1 + sz * math.cos(a2), y1 + sz * math.sin(a2))
        ctx.stroke()

    def apply_line_style() -> None:
        apply_writing_mode()
        ctx.set_source_rgb(*color_rgb(line_color))
        ctx.set_line_width(max(1.0, min(10.0, line_width)))
        cap = cairo.LINE_CAP_ROUND if (line_beg_style == 2 or line_end_style == 2) else cairo.LINE_CAP_BUTT
        ctx.set_line_cap(cap)
        ctx.set_line_join(cairo.LINE_JOIN_ROUND)
        if line_type == 2:
            ctx.set_dash([8.0, 4.0])
        elif line_type == 3:
            ctx.set_dash([2.0, 4.0])
        elif line_type == 4:
            ctx.set_dash([8.0, 3.0, 2.0, 3.0])
        elif line_type == 5:
            ctx.set_dash([12.0, 4.0])
        elif line_type == 6:
            ctx.set_dash([8.0, 2.0, 2.0, 2.0, 2.0, 2.0])
        else:
            ctx.set_dash([])

    def draw_vdi_text(px: float, py: float, text: str) -> None:
        nonlocal primitives_drawn, _last_font_key
        apply_writing_mode()
        family = "Monospace" if text_font == 2 else ("Serif" if text_font >= 3 else "Sans")
        slant = cairo.FONT_SLANT_ITALIC if (text_effects & 0x04) else cairo.FONT_SLANT_NORMAL
        weight = cairo.FONT_WEIGHT_BOLD if (text_effects & 0x01) else cairo.FONT_WEIGHT_NORMAL
        font_key = (family, int(slant), int(weight), text_height)
        if font_key != _last_font_key:
            ctx.select_font_face(family, slant, weight)
            ctx.set_font_size(text_height)
            _last_font_key = font_key
        ext = ctx.text_extents(text)
        dx = 0.0
        if text_h_align == 1:
            dx = -ext.width * 0.5
        elif text_h_align == 2:
            dx = -ext.width
        dy = 0.0
        if text_v_align == 1:      # half line
            dy = ext.height * 0.5
        elif text_v_align in (2, 5):  # ascent / top
            dy = ext.height
        elif text_v_align in (3, 4):  # bottom / descent
            dy = -ext.height * 0.2
        r, g, b = color_rgb(text_color)
        alpha = 0.48 if (text_effects & 0x02) else 1.0
        ctx.set_source_rgba(r, g, b, alpha)
        gx, gy = px + dx, py + dy
        ctx.move_to(gx, gy)
        if text_effects & 0x10:  # outlined
            ctx.text_path(text)
            ctx.set_line_width(1.0)
            ctx.stroke()
        else:
            ctx.show_text(text)
        if text_effects & 0x08:  # underlined
            ctx.set_line_width(max(1.0, text_height * 0.07))
            ctx.move_to(gx, gy + 2.0)
            ctx.line_to(gx + ext.width, gy + 2.0)
            ctx.stroke()
        primitives_drawn += 1

    def stroke_or_fill_current(force_fill: bool = False) -> None:
        nonlocal primitives_drawn, shadow_primitives, no_line_primitives
        apply_writing_mode()
        if compound_area_depth > 0:
            # Defer rasterization until v_write_meta(81) End Compound Draw Area
            primitives_drawn += 1
            return
        if shadow_active:
            path_copy = ctx.copy_path()
            ctx.save()
            ctx.new_path()
            ctx.translate(shadow_dx, shadow_dy)
            ctx.append_path(path_copy)
            ctx.set_source_rgba(0.0, 0.0, 0.0, 0.36)
            if (force_fill or fill_interior > 0) and fill_interior != 0:
                ctx.fill()
            else:
                ctx.set_line_width(max(1.0, min(10.0, line_width)))
                ctx.stroke()
            ctx.restore()
            ctx.new_path()
            ctx.append_path(path_copy)
            shadow_primitives += 1
        if (force_fill or fill_interior > 0) and fill_interior != 0:
            rgb = color_rgb(fill_color)
            if fill_interior in (2, 3):
                ctx.set_source(make_vdi_pattern(fill_interior, fill_style, rgb))
            else:
                ctx.set_source_rgba(rgb[0], rgb[1], rgb[2], 0.90)
            if fill_perimeter and not no_line_active:
                ctx.fill_preserve()
                apply_line_style()
                ctx.stroke()
            else:
                if no_line_active:
                    no_line_primitives += 1
                ctx.fill()
        else:
            if no_line_active:
                ctx.new_path()
                no_line_primitives += 1
            else:
                apply_line_style()
                ctx.stroke()
        primitives_drawn += 1

    _move_to = ctx.move_to
    _line_to = ctx.line_to
    _close_path = ctx.close_path

    for rec in doc.records:
        op = rec.opcode
        pts = rec.points
        intin = rec.intin

        if op == 3:  # v_clrwk
            ctx.save()
            ctx.reset_clip()
            ctx.set_operator(cairo.OPERATOR_SOURCE)
            bg = background_rgb if background_rgb is not None else color_rgb(0)
            ctx.set_source_rgb(*bg)
            ctx.rectangle(0.0, 0.0, width, height)
            ctx.fill()
            ctx.restore()
            _last_operator = None
        elif op == 5 and rec.sub_opcode == 98 and len(pts) >= 2:  # v_meta_extents
            x0, x1 = sorted((float(pts[0][0]), float(pts[1][0])))
            y0, y1 = sorted((float(pts[0][1]), float(pts[1][1])))
            span_x = max(1.0, x1 - x0)
            span_y = max(1.0, y1 - y0)
            scale = min(usable_w / span_x, usable_h / span_y)
            off_x = (width - span_x * scale) * 0.5
            off_y = (height - span_y * scale) * 0.5
            _sync_affine()
        elif op == 5 and rec.sub_opcode in (100, 101) and intin:  # vm_filename
            fname = "".join(chr(c & 0x7F) for c in intin if 32 <= (c & 0x7F) < 127).strip()
            if fname:
                meta_filenames.append(fname)
        elif op == 5 and rec.sub_opcode == 99 and intin:  # v_write_meta (Appendix C + CTRLMETA.C)
            sub_op = int(intin[0])
            if sub_op == 0 and len(intin) >= 3:
                page_mm10 = [int(intin[1]), int(intin[2])]
            elif sub_op == 1 and len(intin) >= 5:
                llx_m, lly_m, urx_m, ury_m = int(intin[1]), int(intin[2]), int(intin[3]), int(intin[4])
                y_down = lly_m > ury_m
                if urx_m != llx_m and lly_m != ury_m:
                    x0, x1 = sorted((float(llx_m), float(urx_m)))
                    y0, y1 = sorted((float(lly_m), float(ury_m)))
                    span_x = max(1.0, x1 - x0)
                    span_y = max(1.0, y1 - y0)
                    scale = min(usable_w / span_x, usable_h / span_y)
                    off_x = (width - span_x * scale) * 0.5
                    off_y = (height - span_y * scale) * 0.5
                _sync_affine()
            elif sub_op == 10:  # Group Start/End
                flag = int(intin[1]) if len(intin) >= 2 else (0 if group_stack else 1)
                if flag > 0:
                    gid = int(intin[2]) if len(intin) >= 3 else (len(group_stack) + 1)
                    group_stack.append(gid)
                    groups_seen += 1
                elif group_stack:
                    group_stack.pop()
            elif sub_op == 49:  # No-Line Suppression
                no_line_active = bool(intin[1]) if len(intin) >= 2 else True
            elif sub_op == 50:  # Non-Destructive Shadow On
                shadow_active = True
                if len(intin) >= 3:
                    shadow_dx = max(-24.0, min(24.0, float(intin[1])))
                    shadow_dy = max(-24.0, min(24.0, float(intin[2])))
            elif sub_op == 51:  # Shadow Off
                shadow_active = False
            elif sub_op == 80:  # Start Compound Draw Area
                if compound_area_depth == 0:
                    ctx.new_path()
                compound_area_depth += 1
            elif sub_op == 81:  # End Compound Draw Area
                if compound_area_depth > 0:
                    compound_area_depth -= 1
                    if compound_area_depth == 0:
                        ctx.set_fill_rule(cairo.FILL_RULE_EVEN_ODD)
                        stroke_or_fill_current(force_fill=True)
                        ctx.set_fill_rule(cairo.FILL_RULE_WINDING)
                        compound_areas_completed += 1
        elif op == 138 and len(intin) >= 3:  # v_setrgb (PT 2.0 direct 0..1000 RGB color)
            rgb_direct = (
                max(0.0, min(1.0, intin[0] / 1000.0)),
                max(0.0, min(1.0, intin[1] / 1000.0)),
                max(0.0, min(1.0, intin[2] / 1000.0)),
            )
            palette[line_color & 15] = rgb_direct
            palette[fill_color & 15] = rgb_direct
            palette[text_color & 15] = rgb_direct
        elif op == 14 and len(intin) >= 4:  # vs_color (VDI 0..1000 RGB)
            cidx = int(intin[0])
            palette[cidx] = (
                max(0.0, min(1.0, intin[1] / 1000.0)),
                max(0.0, min(1.0, intin[2] / 1000.0)),
                max(0.0, min(1.0, intin[3] / 1000.0)),
            )
        elif op == 15 and intin:
            line_type = int(intin[0])
        elif op == 16 and pts:
            line_width = max(1.0, abs(float(pts[0][0])) * scale)
        elif op == 17 and intin:
            line_color = int(intin[0])
        elif op == 18 and intin:  # vsm_type (1..6)
            marker_type = max(1, min(6, int(intin[0])))
        elif op == 19 and pts:    # vsm_height
            marker_height = max(3.0, min(32.0, abs(float(pts[0][1])) * scale))
        elif op == 20 and intin:  # vsm_color
            marker_color = int(intin[0])
        elif op == 21 and intin:  # vst_font
            text_font = int(intin[0])
        elif op == 22 and intin:
            text_color = int(intin[0])
        elif op == 23 and intin:
            fill_interior = int(intin[0])
        elif op == 24 and intin:  # vsf_style (1..24 pattern / 1..12 hatch)
            fill_style = int(intin[0])
        elif op == 25 and intin:
            fill_color = int(intin[0])
        elif op == 32 and intin:  # vswr_mode (1..4)
            writing_mode = max(1, min(4, int(intin[0])))
        elif op == 39 and len(intin) >= 2:  # vst_alignment
            text_h_align = max(0, min(2, int(intin[0])))
            text_v_align = max(0, min(5, int(intin[1])))
        elif op == 104 and intin:
            fill_perimeter = int(intin[0])
        elif op == 106 and intin:  # vst_effects
            text_effects = int(intin[0])
        elif op == 108 and len(intin) >= 2:  # vsl_ends
            line_beg_style = int(intin[0])
            line_end_style = int(intin[1])
        elif op == 119:  # vst_load_fonts
            fonts_loaded += 1
        elif op == 120:  # vst_unload_fonts
            fonts_loaded = max(0, fonts_loaded - 1)
        elif op == 129 and intin:  # vs_clip
            ctx.reset_clip()
            clip_enabled = bool(intin[0])
            if clip_enabled and len(pts) >= 2:
                cx0, cx1 = sorted((tx(pts[0][0]), tx(pts[1][0])))
                cy0, cy1 = sorted((ty(pts[0][1]), ty(pts[1][1])))
                ctx.rectangle(cx0, cy0, max(1.0, cx1 - cx0), max(1.0, cy1 - cy0))
                ctx.clip()
        elif op == 12 and pts:  # vst_height
            text_height = max(8.0, min(72.0, abs(float(pts[0][1])) * scale))
        elif op == 107 and intin:  # vst_point
            text_height = max(8.0, min(72.0, float(intin[0]) * 1.1))
        elif op == 6 and rec.sub_opcode == 13 and len(pts) >= 4:  # v_bez (cubic Bezier)
            apply_line_style()
            ctx.move_to(tx(pts[0][0]), ty(pts[0][1]))
            i = 1
            while i + 2 < len(pts):
                ctx.curve_to(
                    tx(pts[i][0]), ty(pts[i][1]),
                    tx(pts[i + 1][0]), ty(pts[i + 1][1]),
                    tx(pts[i + 2][0]), ty(pts[i + 2][1]),
                )
                i += 3
            ctx.stroke()
            primitives_drawn += 1
        elif op == 6 and len(pts) >= 2:  # v_pline
            if no_line_active:
                no_line_primitives += 1
                continue
            apply_line_style()
            x_first = pts[0][0] * kx + bx
            y_first = pts[0][1] * ky + by
            _line_to = ctx.line_to
            ctx.move_to(x_first, y_first)
            for x, y in pts[1:]:
                _line_to(x * kx + bx, y * ky + by)
            if shadow_active:
                p_copy = ctx.copy_path()
                ctx.save()
                ctx.new_path()
                ctx.translate(shadow_dx, shadow_dy)
                ctx.append_path(p_copy)
                ctx.set_source_rgba(0.0, 0.0, 0.0, 0.36)
                ctx.stroke()
                ctx.restore()
                ctx.new_path()
                ctx.append_path(p_copy)
                shadow_primitives += 1
            ctx.stroke()
            if line_beg_style == 1:
                draw_vdi_arrow(pts[1][0] * kx + bx, pts[1][1] * ky + by, x_first, y_first)
            if line_end_style == 1:
                draw_vdi_arrow(pts[-2][0] * kx + bx, pts[-2][1] * ky + by, pts[-1][0] * kx + bx, pts[-1][1] * ky + by)
            primitives_drawn += 1
        elif op == 7 and pts:  # v_pmarker (all 6 canonical VDI marker shapes)
            apply_writing_mode()
            ctx.set_source_rgb(*color_rgb(marker_color))
            ctx.set_line_width(max(1.2, marker_height * 0.16))
            r = max(2.2, marker_height * 0.5)
            for x, y in pts:
                mx, my = tx(x), ty(y)
                if marker_type == 1:  # dot
                    ctx.arc(mx, my, max(1.5, r * 0.35), 0.0, 2.0 * math.pi)
                    ctx.fill()
                elif marker_type == 2:  # plus
                    ctx.move_to(mx - r, my); ctx.line_to(mx + r, my)
                    ctx.move_to(mx, my - r); ctx.line_to(mx, my + r)
                    ctx.stroke()
                elif marker_type == 3:  # asterisk
                    for ang_deg in (0, 60, 120):
                        rad = math.radians(ang_deg)
                        dx, dy = r * math.cos(rad), r * math.sin(rad)
                        ctx.move_to(mx - dx, my - dy); ctx.line_to(mx + dx, my + dy)
                    ctx.stroke()
                elif marker_type == 4:  # square
                    ctx.rectangle(mx - r, my - r, 2.0 * r, 2.0 * r)
                    ctx.stroke()
                elif marker_type == 5:  # diagonal cross
                    ctx.move_to(mx - r, my - r); ctx.line_to(mx + r, my + r)
                    ctx.move_to(mx - r, my + r); ctx.line_to(mx + r, my - r)
                    ctx.stroke()
                else:  # 6: diamond
                    ctx.move_to(mx, my - r); ctx.line_to(mx + r, my)
                    ctx.line_to(mx, my + r); ctx.line_to(mx - r, my)
                    ctx.close_path(); ctx.stroke()
            primitives_drawn += len(pts)
        elif op == 8 and pts and intin:  # v_gtext
            text = "".join(chr(c & 0x7F) for c in intin if 32 <= (c & 0x7F) <= 126)
            if text:
                draw_vdi_text(tx(pts[0][0]), ty(pts[0][1]), text)
        elif op == 9 and len(pts) >= 3:  # v_fillarea (keep local bbox per polygon for fast Pixman rasterization)
            _move_to(pts[0][0] * kx + bx, pts[0][1] * ky + by)
            for x, y in pts[1:]:
                _line_to(x * kx + bx, y * ky + by)
            _close_path()
            stroke_or_fill_current(force_fill=False)
        elif op == 114 and len(pts) >= 2:  # vr_recfl
            rx0, rx1 = sorted((tx(pts[0][0]), tx(pts[1][0])))
            ry0, ry1 = sorted((ty(pts[0][1]), ty(pts[1][1])))
            ctx.rectangle(rx0, ry0, max(1.0, rx1 - rx0), max(1.0, ry1 - ry0))
            stroke_or_fill_current(force_fill=True)
        elif op == 11 and pts:  # v_gdp
            sub = rec.sub_opcode
            if sub == 1 and len(pts) >= 2:  # v_bar
                rx0, rx1 = sorted((tx(pts[0][0]), tx(pts[1][0])))
                ry0, ry1 = sorted((ty(pts[0][1]), ty(pts[1][1])))
                ctx.rectangle(rx0, ry0, max(1.0, rx1 - rx0), max(1.0, ry1 - ry0))
                stroke_or_fill_current(force_fill=True)
            elif sub in (2, 3, 4) and len(pts) >= 2:  # arc, pie, circle
                cx, cy = tx(pts[0][0]), ty(pts[0][1])
                rad = max(1.0, abs(float(pts[-1][0])) * scale)
                if sub == 4:
                    ctx.arc(cx, cy, rad, 0.0, 2.0 * math.pi)
                    stroke_or_fill_current(force_fill=False)
                else:
                    a0 = math.radians(float(intin[0]) / 10.0) if len(intin) >= 1 else 0.0
                    a1 = math.radians(float(intin[1]) / 10.0) if len(intin) >= 2 else 2.0 * math.pi
                    if sub == 3:
                        ctx.move_to(cx, cy)
                    ctx.arc(cx, cy, rad, -a1, -a0)
                    if sub == 3:
                        ctx.close_path()
                        stroke_or_fill_current(force_fill=False)
                    else:
                        apply_line_style()
                        ctx.stroke()
                        primitives_drawn += 1
            elif sub in (5, 6, 7) and len(pts) >= 2:  # ellipse / ellarc / ellpie
                cx, cy = tx(pts[0][0]), ty(pts[0][1])
                rx = max(1.0, abs(float(pts[1][0])) * scale)
                ry = max(1.0, abs(float(pts[1][1])) * scale)
                ctx.save()
                ctx.translate(cx, cy)
                ctx.scale(rx, ry)
                if sub == 5:
                    ctx.arc(0.0, 0.0, 1.0, 0.0, 2.0 * math.pi)
                    ctx.restore()
                    stroke_or_fill_current(force_fill=False)
                else:
                    a0 = math.radians(float(intin[0]) / 10.0) if len(intin) >= 1 else 0.0
                    a1 = math.radians(float(intin[1]) / 10.0) if len(intin) >= 2 else 2.0 * math.pi
                    if sub == 7:
                        ctx.move_to(0.0, 0.0)
                    ctx.arc(0.0, 0.0, 1.0, -a1, -a0)
                    if sub == 7:
                        ctx.close_path()
                        ctx.restore()
                        stroke_or_fill_current(force_fill=False)
                    else:
                        ctx.restore()
                        apply_line_style()
                        ctx.stroke()
                        primitives_drawn += 1
            elif sub in (8, 9) and len(pts) >= 2:  # rbox / rfbox
                rx0, rx1 = sorted((tx(pts[0][0]), tx(pts[1][0])))
                ry0, ry1 = sorted((ty(pts[0][1]), ty(pts[1][1])))
                w_box, h_box = max(2.0, rx1 - rx0), max(2.0, ry1 - ry0)
                rad = min(w_box, h_box) * 0.14
                ctx.new_sub_path()
                ctx.arc(rx1 - rad, ry0 + rad, rad, -math.pi / 2, 0.0)
                ctx.arc(rx1 - rad, ry1 - rad, rad, 0.0, math.pi / 2)
                ctx.arc(rx0 + rad, ry1 - rad, rad, math.pi / 2, math.pi)
                ctx.arc(rx0 + rad, ry0 + rad, rad, math.pi, 1.5 * math.pi)
                ctx.close_path()
                if sub == 9:
                    stroke_or_fill_current(force_fill=True)
                else:
                    apply_line_style()
                    ctx.stroke()
                    primitives_drawn += 1
            elif sub == 10 and pts and len(intin) >= 3:  # v_justified
                text = "".join(chr(c & 0x7F) for c in intin[2:] if 32 <= (c & 0x7F) <= 126)
                if text:
                    draw_vdi_text(tx(pts[0][0]), ty(pts[0][1]), text)
            elif sub == 13 and len(pts) >= 4:  # Bezier GDP
                apply_line_style()
                ctx.move_to(tx(pts[0][0]), ty(pts[0][1]))
                i = 1
                while i + 2 < len(pts):
                    ctx.curve_to(
                        tx(pts[i][0]), ty(pts[i][1]),
                        tx(pts[i + 1][0]), ty(pts[i + 1][1]),
                        tx(pts[i + 2][0]), ty(pts[i + 2][1]),
                    )
                    i += 3
                ctx.stroke()
                primitives_drawn += 1

    ctx.restore()
    return {
        "source_name": doc.source_name,
        "records": len(doc.records),
        "primitives_drawn": primitives_drawn,
        "width": width,
        "height": height,
        "page_mm_tenths": page_mm10,
        "clip_enabled": clip_enabled,
        "fonts_loaded": fonts_loaded,
        "scene_graph_stats": {
            "groups_seen": groups_seen,
            "shadow_primitives": shadow_primitives,
            "no_line_primitives": no_line_primitives,
            "compound_areas_completed": compound_areas_completed,
            "meta_filenames": meta_filenames,
        },
        "appendix_f_opcodes_supported": len(APPENDIX_F_METAFILE_FUNCTIONS),
        "vdi_opcode_table_size": len(VDI_META_OPCODES),
        "sha384": doc.sha384,
    }


def render_gem_out_document_to_context(
    ctx: cairo.Context,
    out_doc_or_text: dict[str, Any] | str | bytes,
    width: float,
    height: float,
    *,
    base_dir: Path | None = None,
    background_rgb: tuple[float, float, float] = (1.0, 1.0, 1.0),
) -> dict[str, Any]:
    """Render a GEM `.OUT` compound document (text + embedded `<ESC><ESC>GEM,x,y,w,h,PATH` plates)."""
    from .gem_formats.metafile import parse_gem_out_document

    parsed = (
        out_doc_or_text
        if isinstance(out_doc_or_text, dict) and "blocks" in out_doc_or_text
        else parse_gem_out_document(out_doc_or_text)
    )
    ctx.save()
    ctx.set_source_rgb(*background_rgb)
    ctx.rectangle(0.0, 0.0, width, height)
    ctx.fill()
    ctx.select_font_face("Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_NORMAL)
    ctx.set_font_size(13.0)
    y_cursor = 28.0
    text_lines_drawn = 0
    embeds_rendered = 0
    missing_embeds: list[str] = []

    for blk in parsed["blocks"]:
        if blk.get("kind") == "gem_embed":
            ex = float(blk["x"])
            ey = float(blk["y"])
            ew = max(16.0, float(blk["w"]))
            eh = max(16.0, float(blk["h"]))
            p = Path(str(blk["path"]))
            if not p.is_absolute() and base_dir is not None:
                p = base_dir / p
            if p.is_file():
                sub_doc = parse_gem_metafile(p)
                ctx.save()
                ctx.translate(ex, ey)
                ctx.rectangle(0.0, 0.0, ew, eh)
                ctx.clip()
                render_gem_metafile_to_context(
                    ctx, sub_doc, ew, eh, padding=6.0, background_rgb=None, invert_ink_for_dark_bg=False
                )
                ctx.restore()
                embeds_rendered += 1
            else:
                missing_embeds.append(str(blk["path"]))
                ctx.save()
                ctx.set_source_rgb(0.55, 0.55, 0.60)
                ctx.rectangle(ex, ey, ew, eh)
                ctx.stroke()
                ctx.restore()
        else:
            txt = str(blk.get("text", ""))
            if txt.strip():
                ctx.set_source_rgb(0.08, 0.09, 0.12)
                ctx.move_to(24.0, y_cursor)
                ctx.show_text(txt[:110])
                text_lines_drawn += 1
            y_cursor += 18.0
    ctx.restore()
    return {
        "format": "GEM_OUT_COMPOUND_RENDERED",
        "width": width,
        "height": height,
        "text_lines_drawn": text_lines_drawn,
        "embeds_rendered": embeds_rendered,
        "missing_embeds": missing_embeds,
    }


def export_gem_metafile_png(
    gem_path: str | Path,
    out_png: str | Path,
    *,
    width: int = 1280,
    height: int = 960,
    dark_bg: bool = True,
) -> dict[str, Any]:
    doc = parse_gem_metafile(gem_path)
    out_p = Path(out_png)
    out_p.parent.mkdir(parents=True, exist_ok=True)
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, int(width), int(height))
    ctx = cairo.Context(surf)
    bg = (0.055, 0.062, 0.078) if dark_bg else (0.98, 0.98, 0.99)
    info = render_gem_metafile_to_context(ctx, doc, float(width), float(height), background_rgb=bg, invert_ink_for_dark_bg=dark_bg)
    surf.write_to_png(str(out_p))
    info["out_path"] = str(out_p)
    return info


def export_gem_metafile_svg(
    gem_path: str | Path,
    out_svg: str | Path,
    *,
    width: float = 960.0,
    height: float = 720.0,
    dark_bg: bool = True,
) -> dict[str, Any]:
    doc = parse_gem_metafile(gem_path)
    out_p = Path(out_svg)
    out_p.parent.mkdir(parents=True, exist_ok=True)
    surf = cairo.SVGSurface(str(out_p), width, height)
    ctx = cairo.Context(surf)
    bg = (0.055, 0.062, 0.078) if dark_bg else (0.98, 0.98, 0.99)
    info = render_gem_metafile_to_context(ctx, doc, width, height, background_rgb=bg, invert_ink_for_dark_bg=dark_bg)
    surf.finish()
    info["out_path"] = str(out_p)
    return info


def export_gem_metafile_4k_png(
    gem_path: str | Path,
    out_png: str | Path,
    *,
    dark_bg: bool = True,
) -> dict[str, Any]:
    """Render any .GEM/.PTS VDI metafile at crisp 4K UHD (3840x2160) via PyCairo."""
    return export_gem_metafile_png(gem_path, out_png, width=3840, height=2160, dark_bg=dark_bg)


def export_gem_metafile_pdf(
    gem_path: str | Path,
    out_pdf: str | Path,
    *,
    width_pt: float = 792.0,
    height_pt: float = 612.0,
    dark_bg: bool = False,
) -> dict[str, Any]:
    """Render any .GEM/.PTS VDI metafile as resolution-independent Output 4.0 vector PDF."""
    doc = parse_gem_metafile(gem_path)
    out_p = Path(out_pdf)
    out_p.parent.mkdir(parents=True, exist_ok=True)
    surf = cairo.PDFSurface(str(out_p), width_pt, height_pt)
    ctx = cairo.Context(surf)
    bg = (0.055, 0.062, 0.078) if dark_bg else (1.0, 1.0, 1.0)
    info = render_gem_metafile_to_context(ctx, doc, width_pt, height_pt, background_rgb=bg, invert_ink_for_dark_bg=dark_bg)
    surf.show_page()
    surf.finish()
    info["out_path"] = str(out_p)
    return info


def validate_gem_metafile_appendix_f(doc: GemMetafileDocument) -> dict[str, Any]:
    """Validate every record against C99 Balma & Fitler Appendix F & Ch. 6 extent invariants."""
    from .gem_unified_spine import AesVdiC99Bridge

    c99 = AesVdiC99Bridge()
    invalid_ops: list[tuple[int, int]] = []
    for rec in doc.records:
        if not c99.is_metafile_opcode_valid(rec.opcode, rec.sub_opcode):
            invalid_ops.append((rec.opcode, rec.sub_opcode))
    h = doc.header
    ext_rc = c99.validate_extents(h.x_min, h.y_min, h.x_max, h.y_max, h.page_w_tenths_mm, h.page_h_tenths_mm)
    return {
        "source_name": doc.source_name,
        "native_c99": c99.native_active,
        "records_checked": len(doc.records),
        "invalid_opcodes": invalid_ops,
        "appendix_f_clean": len(invalid_ops) == 0,
        "ch6_extents_exceed_page_mm10": ext_rc == 1,
        "sha384": doc.sha384,
    }


def parse_ptp_manifest_bytes(data: bytes, *, source_name: str = "SAMPLE01.PTP") -> dict[str, Any]:
    """Parse a Presentation Team 2.0 (.PTP) manifest via exact binary TLV + regex fallback."""
    tlv_parsed: dict[str, Any] | None = None
    try:
        from .gem_formats.pt2_compiler import parse_pt2_ptp_manifest

        cand = parse_pt2_ptp_manifest(data)
        if isinstance(cand, dict) and (cand.get("visuals") or cand.get("slides") or cand.get("header")):
            tlv_parsed = cand
    except Exception:
        tlv_parsed = None

    ascii_text = data.decode("ascii", errors="ignore")
    ver_match = re.search(r"PRESENTATION TEAM VERSION\s+([0-9.]+)", ascii_text)
    visuals = re.findall(r"[A-Za-z0-9_:\\.-]*VISUAL\d{2}\.PTS", ascii_text, flags=re.IGNORECASE)
    graphs = re.findall(r"[A-Za-z0-9_:\\.-]*GRAPH\d{2}\.GRF", ascii_text, flags=re.IGNORECASE)
    templates = re.findall(r"[A-Za-z0-9_:\\.-]*TEMPLATE[\\A-Za-z0-9_.-]*", ascii_text, flags=re.IGNORECASE)
    dedup_visuals: list[str] = []
    if tlv_parsed:
        for item in (tlv_parsed.get("visuals") or tlv_parsed.get("slides") or []):
            vname = str(item.get("filename") or item.get("path") or item) if isinstance(item, dict) else str(item)
            if vname.strip() and vname.strip() not in dedup_visuals:
                dedup_visuals.append(vname.strip())
    for v in visuals:
        norm = v.strip()
        if norm and norm not in dedup_visuals:
            dedup_visuals.append(norm)
    return {
        "contract": GEM_VDI_ENGINE_CONTRACT,
        "source_name": source_name,
        "sha384": hashlib.sha384(data).hexdigest(),
        "parser_mode": "binary_tlv+regex" if tlv_parsed else "regex_fallback",
        "pt_version": ver_match.group(1) if ver_match else str((tlv_parsed or {}).get("version") or "unknown"),
        "visual_count": len(dedup_visuals),
        "visuals": dedup_visuals,
        "graphs": sorted(set(graphs)),
        "templates": sorted(set(templates)),
        "tlv_metadata": tlv_parsed or {},
    }


def parse_ptp_manifest(path: str | Path) -> dict[str, Any]:
    p = Path(path)
    return parse_ptp_manifest_bytes(p.read_bytes(), source_name=p.name)


def build_synthetic_test_gem_metafile() -> bytes:
    """Build a valid clean-room .GEM VDI metafile (polyline + bar + ellipse + text) for CI."""
    hdr = struct.pack(
        "<4H4h2H4h10H",
        0xFFFF, 24, 310, 2,
        0, 0, 1000, 750,
        2540, 1905,
        0, 750, 1000, 0,
        *([0] * 10),
    )
    recs = bytearray(hdr)
    # Set fill color = 4 (Blue), interior = 1 (Solid)
    recs += struct.pack("<4Hh", 23, 0, 1, 0, 1)
    recs += struct.pack("<4Hh", 25, 0, 1, 0, 4)
    # GDP 1 (v_bar) rectangle
    recs += struct.pack("<4H4h", 11, 2, 0, 1, 100, 100, 450, 350)
    # Set line color = 2 (Red), polyline triangle
    recs += struct.pack("<4Hh", 17, 0, 1, 0, 2)
    recs += struct.pack("<4H8h", 6, 4, 0, 0, 520, 350, 720, 120, 900, 350, 520, 350)
    # GDP 5 (v_ellipse)
    recs += struct.pack("<4H4h", 11, 2, 0, 5, 500, 540, 180, 90)
    # v_gtext "GEM VDI"
    txt = b"GEM VDI"
    recs += struct.pack(f"<4H2h{len(txt)}h", 8, 1, len(txt), 0, 120, 660, *txt)
    # EOF
    recs += struct.pack("<H", 0xFFFF)
    return bytes(recs)


__all__ = [
    "DEFAULT_VDI_PALETTE",
    "GEM_VDI_ENGINE_CONTRACT",
    "GemMetafileDocument",
    "GemMetafileHeader",
    "GemVdiRecord",
    "build_synthetic_test_gem_metafile",
    "export_gem_metafile_4k_png",
    "export_gem_metafile_pdf",
    "export_gem_metafile_png",
    "export_gem_metafile_svg",
    "parse_gem_metafile",
    "parse_gem_metafile_bytes",
    "parse_ptp_manifest",
    "parse_ptp_manifest_bytes",
    "render_gem_metafile_to_context",
    "render_gem_out_document_to_context",
    "validate_gem_metafile_appendix_f",
]
