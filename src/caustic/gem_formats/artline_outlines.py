"""Clean-Room Artline 2.0 `.AF4` Outline Font & `.SYF` (`CCPA002`) Symbol Vector Decoders.

Zero-PIL, pure-stdlib Python decoders for Digital Research / CCP Software GmbH
Artline (1988-1990) vector containers:

  1. CCP Cubic Bezier & Polygon Flag Evaluator:
       - `0x20` / `0x02` (`mask 0x22`): Move-To (begin new sub-contour)
       - `0x01` + two `0x10` control points (`0x18` / `0x10`): cubic Bezier segment
       - `0x08`: on-curve line vertex
       - `0x04`: end of shape
  2. `.AF4` (version `0x0004`) Outline Font Decoder:
       - Decodes header, 22-byte character table, composite offsets (`0x0002`),
         contour vector records (`0x0080` / `0x0100`), EOF 4-byte `<hBB` kerning
         pairs, and extended overflow slots (`char_code > 255`, e.g. `symbol.af4`
         slot `263`).
       - Resolves Unicode queries via `caustic.gem_formats.artline_charsets`
         (Appendix A International, Symbol ID 128, Wombats ID 129/131).
  3. `.SYF` (`CCPA002`) Multi-Object Symbol Library Decoder:
       - Decodes 12-byte container header, 26-byte symbol headers, and
         null-terminated chains of 16-bit integer vector sub-objects into both
         exact `M/L/C` cubic segments and sampled polygonal contours.
  4. Portable Clean-Room Synthetic Builders (`build_synthetic_af4_bytes`,
     `build_synthetic_syf_bytes`) for zero-binary CI testing.

Constitutional Invariants:
  advisory_only=True, clinical_action_authorized=False, cure_claim=False,
  wet_lab_validation_required=True, sentience_claimed=False,
  zoe_clone_claimed=False, l5_agi_qualified=False,
  clean_room_original=True, proprietary_code_copied=0.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import hashlib
import math
from pathlib import Path
import struct
from typing import Any, Sequence

from .artline_charsets import (
    ARTLINE_DIALECT_ARTLINE,
    charset_for_font_id,
    lookup_artline_unicode,
)

ARTLINE_OUTLINES_CONTRACT: str = "nuclide-gem-artline-outlines/v1.0"

CONSTITUTIONAL_INVARIANTS: dict[str, Any] = {
    "advisory_only": True,
    "clinical_action_authorized": False,
    "cure_claim": False,
    "wet_lab_validation_required": True,
    "sentience_claimed": False,
    "zoe_clone_claimed": False,
    "l5_agi_qualified": False,
    "clean_room_original": True,
    "proprietary_code_copied": 0,
}

# ---------------------------------------------------------------------------
# 1. Clean-Room CCP Cubic Bezier & Polygon Vector Record Evaluator
# ---------------------------------------------------------------------------


def _eval_cubic_bezier(
    p0: tuple[float, float],
    p1: tuple[float, float],
    p2: tuple[float, float],
    p3: tuple[float, float],
    steps: int = 8,
) -> list[tuple[float, float]]:
    out: list[tuple[float, float]] = []
    n_steps = max(1, int(steps))
    for k in range(1, n_steps + 1):
        t = k / float(n_steps)
        u = 1.0 - t
        x = (
            (u**3) * p0[0]
            + 3.0 * (u**2) * t * p1[0]
            + 3.0 * u * (t**2) * p2[0]
            + (t**3) * p3[0]
        )
        y = (
            (u**3) * p0[1]
            + 3.0 * (u**2) * t * p1[1]
            + 3.0 * u * (t**2) * p2[1]
            + (t**3) * p3[1]
        )
        out.append((x, y))
    return out


def decode_ccp_contours(
    coords: Sequence[tuple[int, int]],
    flags: Sequence[int],
    *,
    bezier_steps: int = 8,
) -> list[list[tuple[float, float]]]:
    """Convert CCP `(x, y)` coordinates and point-flag bytes into sampled vector contours."""
    n = min(len(coords), len(flags))
    if n < 2:
        return []

    contours: list[list[tuple[float, float]]] = []
    cur: list[tuple[float, float]] = [(float(coords[0][0]), float(coords[0][1]))]
    i = 0
    while i < n:
        fl = int(flags[i])
        if (
            (fl & 0x01) != 0
            and i + 3 < n
            and (int(flags[i + 1]) & 0x10) != 0
            and (int(flags[i + 2]) & 0x10) != 0
        ):
            p0 = (float(coords[i][0]), float(coords[i][1]))
            p1 = (float(coords[i + 1][0]), float(coords[i + 1][1]))
            p2 = (float(coords[i + 2][0]), float(coords[i + 2][1]))
            p3 = (float(coords[i + 3][0]), float(coords[i + 3][1]))
            cur.extend(_eval_cubic_bezier(p0, p1, p2, p3, steps=bezier_steps))
            i += 3
            continue

        if i + 1 >= n:
            break
        i += 1
        next_pt = (float(coords[i][0]), float(coords[i][1]))
        if (int(flags[i]) & 0x22) != 0:
            if len(cur) >= 2:
                contours.append(cur)
            cur = [next_pt]
        else:
            cur.append(next_pt)

    if len(cur) >= 2:
        contours.append(cur)
    return contours


def decode_ccp_segments(
    coords: Sequence[tuple[int, int]],
    flags: Sequence[int],
) -> list[list[tuple[Any, ...]]]:
    """Convert CCP `(x, y)` coordinates and point-flag bytes into exact `M/L/C` sub-contours."""
    n = min(len(coords), len(flags))
    if n < 2:
        return []

    segments: list[list[tuple[Any, ...]]] = []
    cur: list[tuple[Any, ...]] = [("M", (float(coords[0][0]), float(coords[0][1])))]
    i = 0
    while i < n:
        fl = int(flags[i])
        if (
            (fl & 0x01) != 0
            and i + 3 < n
            and (int(flags[i + 1]) & 0x10) != 0
            and (int(flags[i + 2]) & 0x10) != 0
        ):
            p1 = (float(coords[i + 1][0]), float(coords[i + 1][1]))
            p2 = (float(coords[i + 2][0]), float(coords[i + 2][1]))
            p3 = (float(coords[i + 3][0]), float(coords[i + 3][1]))
            cur.append(("C", p1, p2, p3))
            i += 3
            continue

        if i + 1 >= n:
            break
        i += 1
        next_pt = (float(coords[i][0]), float(coords[i][1]))
        if (int(flags[i]) & 0x22) != 0:
            if len(cur) >= 2:
                segments.append(cur)
            cur = [("M", next_pt)]
        else:
            cur.append(("L", next_pt))

    if len(cur) >= 2:
        segments.append(cur)
    return segments


def contours_to_svg_path(
    contours: Sequence[Sequence[tuple[float, float]]],
    *,
    flip_y: bool = False,
    box_size: float = 100.0,
    pad: float = 8.0,
    smooth: bool = False,
    smooth_cubic: bool = False,
    bezier_segments: Sequence[Sequence[tuple[Any, ...]]] | None = None,
) -> str:
    """Normalize contours (or exact CCP Bezier segments) into an SVG `d` path."""
    use_smooth = smooth or smooth_cubic
    if bezier_segments:
        raw_pts: list[tuple[float, float]] = []
        for sub in bezier_segments:
            for seg in sub:
                for pt in seg[1:]:
                    raw_pts.append((float(pt[0]), float(pt[1])))
        if not raw_pts:
            return ""
        xs = [p[0] for p in raw_pts]
        ys = [-p[1] if flip_y else p[1] for p in raw_pts]
        min_x, max_x = min(xs), max(xs)
        min_y, max_y = min(ys), max(ys)
        span = max(1e-6, max(max_x - min_x, max_y - min_y))
        scale = (box_size - 2.0 * pad) / span
        ox = pad + (box_size - 2.0 * pad - (max_x - min_x) * scale) * 0.5
        oy = pad + (box_size - 2.0 * pad - (max_y - min_y) * scale) * 0.5

        def _map(pt: tuple[float, float]) -> tuple[float, float]:
            ny = -float(pt[1]) if flip_y else float(pt[1])
            return (ox + (float(pt[0]) - min_x) * scale, oy + (ny - min_y) * scale)

        b_parts: list[str] = []
        for sub in bezier_segments:
            if len(sub) < 2:
                continue
            for seg in sub:
                cmd = seg[0]
                if cmd in ("M", "L"):
                    sx, sy = _map(seg[1])
                    b_parts.append(f"{cmd}{sx:.1f},{sy:.1f}")
                elif cmd == "C":
                    c1x, c1y = _map(seg[1])
                    c2x, c2y = _map(seg[2])
                    p3x, p3y = _map(seg[3])
                    b_parts.append(f"C{c1x:.1f},{c1y:.1f} {c2x:.1f},{c2y:.1f} {p3x:.1f},{p3y:.1f}")
            b_parts.append("Z")
        return " ".join(b_parts)

    all_pts = [pt for c in contours for pt in c]
    if not all_pts:
        return ""
    xs = [p[0] for p in all_pts]
    ys = [-p[1] if flip_y else p[1] for p in all_pts]
    min_x, max_x = min(xs), max(xs)
    min_y, max_y = min(ys), max(ys)
    span = max(1e-6, max(max_x - min_x, max_y - min_y))
    scale = (box_size - 2.0 * pad) / span
    ox = pad + (box_size - 2.0 * pad - (max_x - min_x) * scale) * 0.5
    oy = pad + (box_size - 2.0 * pad - (max_y - min_y) * scale) * 0.5

    parts: list[str] = []
    for c in contours:
        if len(c) < 2:
            continue
        mapped = [
            (ox + (px - min_x) * scale, oy + ((-py if flip_y else py) - min_y) * scale)
            for px, py in c
        ]
        if use_smooth and len(mapped) >= 3:
            pts = list(mapped)
            if math.hypot(pts[0][0] - pts[-1][0], pts[0][1] - pts[-1][1]) < 1e-3 and len(pts) > 3:
                pts = pts[:-1]
            m = len(pts)
            parts.append(f"M{pts[0][0]:.1f},{pts[0][1]:.1f}")
            for i in range(m):
                p0 = pts[(i - 1) % m]
                p1 = pts[i]
                p2 = pts[(i + 1) % m]
                p3 = pts[(i + 2) % m]
                c1x = p1[0] + (p2[0] - p0[0]) / 6.0
                c1y = p1[1] + (p2[1] - p0[1]) / 6.0
                c2x = p2[0] - (p3[0] - p1[0]) / 6.0
                c2y = p2[1] - (p3[1] - p1[1]) / 6.0
                parts.append(f"C{c1x:.1f},{c1y:.1f} {c2x:.1f},{c2y:.1f} {p2[0]:.1f},{p2[1]:.1f}")
            parts.append("Z")
        else:
            first = True
            for sx, sy in mapped:
                parts.append(f"{'M' if first else 'L'}{sx:.1f},{sy:.1f}")
                first = False
            parts.append("Z")
    return " ".join(parts)


# ---------------------------------------------------------------------------
# 2. Clean-Room .AF4 (v4) Outline Font Decoder
# ---------------------------------------------------------------------------

_ATARI_UNICODE_EXTRA: dict[str, tuple[int, ...]] = {
    "\u00df": (225, 158),
    "\u00e3": (176,),
    "\u00f5": (177,),
    "\u00d8": (178,),
    "\u00f8": (179,),
    "\u0153": (180,),
    "\u0152": (181,),
    "\u00c0": (182,),
    "\u00c3": (183,),
    "\u00d5": (184,),
    "\u00a9": (189,),
    "\u00ae": (190,),
    "\u2122": (191,),
}


@dataclass(frozen=True)
class AF4Glyph:
    """Decoded single glyph outline from an Artline 2.0 `.AF4` font."""

    char_code: int
    glyph_index: int
    advance_width: int
    bbox: tuple[int, int, int, int]
    point_count: int
    contours: tuple[tuple[tuple[float, float], ...], ...]
    svg_path: str
    bezier_svg_path: str = ""
    bezier_segments: tuple[tuple[tuple[Any, ...], ...], ...] = ()
    extended_af4_slot: bool = False

    def cubic_segment_count(self) -> int:
        return sum(1 for sub in self.bezier_segments for seg in sub if seg and seg[0] == "C")

    def to_summary_dict(self) -> dict[str, Any]:
        return {
            "char_code": self.char_code,
            "glyph_index": self.glyph_index,
            "advance_width": self.advance_width,
            "bbox": list(self.bbox),
            "point_count": self.point_count,
            "contour_count": len(self.contours),
            "bezier_subcontour_count": len(self.bezier_segments),
            "cubic_segment_count": self.cubic_segment_count(),
            "extended_af4_slot": self.extended_af4_slot,
            "svg_path": self.bezier_svg_path or self.svg_path,
        }


@dataclass(frozen=True)
class AF4Font:
    """Decoded Artline 2.0 `.AF4` v4 outline font container."""

    filename: str
    internal_filename: str
    font_id: int
    display_name: str
    copyright_text: str
    first_char: int
    last_char: int
    glyph_count: int
    glyphs_by_char: dict[int, AF4Glyph]
    font_bbox: tuple[int, int, int, int] = (0, -250, 1000, 1000)
    space_width: int = 300
    char_advances: dict[int, int] = field(default_factory=dict)
    kerning_pairs: tuple[tuple[int, int, int], ...] = ()
    sha384: str = ""

    def resolve_char_code(
        self,
        ch_str: str,
        *,
        dialect: str = ARTLINE_DIALECT_ARTLINE,
    ) -> int:
        """Resolve a 1-character Unicode string into this `.AF4` font's decimal slot."""
        if not ch_str:
            return 0
        raw = ord(ch_str[0])
        ch = ch_str[0]
        charset = charset_for_font_id(self.font_id)
        candidates: list[int] = []
        app_a_code = lookup_artline_unicode(ch, charset, dialect=dialect)
        if app_a_code is not None:
            candidates.append(app_a_code)
        if raw < 128 and raw not in candidates:
            candidates.append(raw)
        if ch in _ATARI_UNICODE_EXTRA:
            for c in _ATARI_UNICODE_EXTRA[ch]:
                if c not in candidates:
                    candidates.append(c)
        if raw >= 128:
            try:
                cp_byte = ch.encode("cp437")[0]
                if cp_byte not in candidates:
                    candidates.append(cp_byte)
            except UnicodeEncodeError:
                pass
            if raw not in candidates:
                candidates.append(raw)
        for code in candidates:
            if code in self.glyphs_by_char:
                return code
        for code in candidates:
            if code in self.char_advances:
                return code
        return candidates[0] if candidates else raw

    def kerning_delta(self, left_char: int | str, right_char: int | str) -> int:
        lc = (
            self.resolve_char_code(left_char)
            if isinstance(left_char, str) and len(left_char) == 1
            else (ord(left_char[0]) if isinstance(left_char, str) and left_char else int(left_char))
        )
        rc = (
            self.resolve_char_code(right_char)
            if isinstance(right_char, str) and len(right_char) == 1
            else (ord(right_char[0]) if isinstance(right_char, str) and right_char else int(right_char))
        )
        for p_left, p_right, delta in self.kerning_pairs:
            if p_left == lc and p_right == rc:
                return delta
        return 0

    def summary_dict(self) -> dict[str, Any]:
        extended_slots = sorted(ch for ch, g in self.glyphs_by_char.items() if g.extended_af4_slot)
        return {
            "contract": ARTLINE_OUTLINES_CONTRACT,
            "format": "ARTLINE_AF4",
            "filename": self.filename,
            "stem": Path(self.filename).stem,
            "internal_filename": self.internal_filename,
            "font_id": self.font_id,
            "charset": charset_for_font_id(self.font_id),
            "display_name": self.display_name,
            "copyright_text": self.copyright_text,
            "first_char": self.first_char,
            "last_char": self.last_char,
            "glyph_count": self.glyph_count,
            "decoded_chars": len(self.glyphs_by_char),
            "extended_slots": extended_slots,
            "font_bbox": list(self.font_bbox),
            "space_width": self.space_width,
            "kerning_pairs_count": len(self.kerning_pairs),
            "sha384": self.sha384,
            "constitutional_invariants": dict(CONSTITUTIONAL_INVARIANTS),
        }


def decode_af4_bytes(data: bytes, filename: str = "font.af4") -> AF4Font:
    """Decode an Artline 2.0 `.AF4` (version `0x0004`) outline font buffer."""
    if len(data) < 0x90:
        raise ValueError("Buffer too small to be a valid .AF4 outline font")
    version = struct.unpack_from("<H", data, 0)[0]
    if version != 4:
        raise ValueError(f"Expected .AF4 version 4, got {version}")

    internal_fn = data[2:16].split(b"\x00", 1)[0].decode("ascii", "replace")
    font_id = struct.unpack_from("<H", data, 0x10)[0]
    display_name = data[0x14:0x34].split(b"\x00", 1)[0].decode("ascii", "replace")
    copyright_raw = data[0x34:0x54].split(b"\x00", 1)[0]
    copyright_text = copyright_raw.replace(b"\xbd", b"(c)").decode("ascii", "replace").strip()
    first_ch, last_ch = struct.unpack_from("<HH", data, 0x54)
    font_bbox_raw = struct.unpack_from("<4h", data, 0x58)
    font_bbox = (
        int(font_bbox_raw[0]),
        int(font_bbox_raw[1]),
        int(font_bbox_raw[2]),
        int(font_bbox_raw[3]),
    )
    w62, _w64, vec_len = struct.unpack_from("<3H", data, 0x62)
    kerning_count = struct.unpack_from("<H", data, 0x6E)[0]

    vec_end = len(data) - 4 * kerning_count
    data_start = vec_end - vec_len
    off_tbl = data_start - 6 * w62
    if off_tbl < 0x8A or data_start < 0 or vec_end > len(data) or data_start >= vec_end:
        raise ValueError(f"Invalid .AF4 table geometry for {filename}")

    kern_list: list[tuple[int, int, int]] = []
    for k_idx in range(kerning_count):
        delta, left_ch, right_ch = struct.unpack_from("<hBB", data, vec_end + k_idx * 4)
        kern_list.append((int(left_ch), int(right_ch), int(delta)))

    off_entries = [struct.unpack_from("<HI", data, off_tbl + i * 6) for i in range(w62)]
    max_slots = min(239, (off_tbl - 0x8A) // 22)

    char_advances: dict[int, int] = {}
    space_width = 300
    glyphs: dict[int, AF4Glyph] = {}

    for slot in range(max_slots):
        ch = 32 + slot
        rec_off = 0x8A + slot * 22
        gidx, fl, adv, x0, y0, x1, y1 = struct.unpack_from("<HHH4h", data, rec_off)
        if adv > 0:
            char_advances[ch] = int(adv)
            if ch == 32:
                space_width = int(adv)
        if gidx == 0xFFFF or gidx >= len(off_entries):
            continue

        entry_count = max(1, int(fl))
        if gidx + entry_count > len(off_entries):
            continue

        all_contours: list[tuple[tuple[float, float], ...]] = []
        all_segments: list[tuple[tuple[Any, ...], ...]] = []
        total_npts = 0
        dx, dy = 0, 0

        for k in range(entry_count):
            entry_idx = gidx + k
            tag, raw4 = off_entries[entry_idx]
            if tag == 0x0002:
                dx, dy = struct.unpack_from("<hh", data, off_tbl + entry_idx * 6 + 2)
            elif tag in (0x0080, 0x0100):
                gp = data_start + raw4
                if gp + 2 > vec_end:
                    dx, dy = 0, 0
                    continue
                npts = struct.unpack_from("<H", data, gp)[0]
                if npts < 2 or npts > 1200 or gp + 2 + 5 * npts > vec_end:
                    dx, dy = 0, 0
                    continue
                coords: list[tuple[int, int]] = []
                for pt_i in range(npts):
                    px, py = struct.unpack_from("<hh", data, gp + 2 + pt_i * 4)
                    coords.append((int(px + dx), int(py + dy)))
                flags = list(data[gp + 2 + npts * 4 : gp + 2 + npts * 5])
                sub_contours = decode_ccp_contours(coords, flags, bezier_steps=8)
                sub_segments = decode_ccp_segments(coords, flags)
                for c in sub_contours:
                    all_contours.append(tuple(c))
                for seg in sub_segments:
                    all_segments.append(tuple(seg))
                total_npts += npts
                dx, dy = 0, 0

        if not all_contours:
            continue
        svg_p = contours_to_svg_path(all_contours, flip_y=True, box_size=100.0, pad=8.0)
        bezier_p = (
            contours_to_svg_path(
                all_contours,
                flip_y=True,
                box_size=100.0,
                pad=8.0,
                bezier_segments=all_segments,
            )
            if all_segments
            else svg_p
        )
        glyphs[ch] = AF4Glyph(
            char_code=ch,
            glyph_index=gidx,
            advance_width=int(adv),
            bbox=(int(x0), int(y0), int(x1), int(y1)),
            point_count=total_npts,
            contours=tuple(all_contours),
            svg_path=svg_p,
            bezier_svg_path=bezier_p,
            bezier_segments=tuple(all_segments),
            extended_af4_slot=(ch > 255),
        )

    return AF4Font(
        filename=filename,
        internal_filename=internal_fn,
        font_id=int(font_id),
        display_name=display_name,
        copyright_text=copyright_text,
        first_char=int(first_ch),
        last_char=int(last_ch),
        glyph_count=int(w62),
        glyphs_by_char=glyphs,
        font_bbox=font_bbox,
        space_width=space_width,
        char_advances=char_advances,
        kerning_pairs=tuple(kern_list),
        sha384=hashlib.sha384(data).hexdigest(),
    )


def decode_af4_font(path: str | Path) -> AF4Font:
    p = Path(path)
    return decode_af4_bytes(p.read_bytes(), filename=p.name)


def build_synthetic_af4_bytes() -> bytes:
    """Build a 100% clean-room synthetic `.AF4` v4 font with polygon + cubic Bezier glyphs and kerning."""
    hdr = bytearray(0x8A)
    struct.pack_into("<H", hdr, 0, 4)
    hdr[2:14] = b"GEMSYNTH.AF4"
    struct.pack_into("<H", hdr, 0x10, 129)
    hdr[0x14:0x23] = b"GEM Synth Forge"
    hdr[0x34:0x4B] = b"(c) Clean-Room GEM 2026"
    struct.pack_into("<HH", hdr, 0x54, 32, 120)
    struct.pack_into("<4h", hdr, 0x58, 0, -100, 1000, 950)

    # Glyph 0 (char 78 'N'): 5-point geometric star (polygonal 0x20/0x08)
    star_pts: list[tuple[int, int]] = []
    for k in range(11):
        rad = 420 if k % 2 == 0 else 190
        ang = math.radians(90 - k * 36)
        star_pts.append((int(500 + rad * math.cos(ang)), int(500 + rad * math.sin(ang))))
    star_fl = [0x20] + [0x08] * 10

    # Glyph 1 (char 90 'Z'): diamond (polygonal 0x20/0x08)
    diamond_pts = [(500, 900), (900, 500), (500, 100), (100, 500), (500, 900)]
    diamond_fl = [0x20, 0x08, 0x08, 0x08, 0x08]

    # Glyph 2 (char 79 'O'): 4-cubic Bezier circle exercising CCP 0x21/0x18/0x09 curve flags
    cx, cy, r = 500, 500, 380
    kap = int(round(0.55228475 * r))
    circle_pts = [
        (cx + r, cy),
        (cx + r, cy + kap),
        (cx + kap, cy + r),
        (cx, cy + r),
        (cx - kap, cy + r),
        (cx - r, cy + kap),
        (cx - r, cy),
        (cx - r, cy - kap),
        (cx - kap, cy - r),
        (cx, cy - r),
        (cx + kap, cy - r),
        (cx + r, cy - kap),
        (cx + r, cy),
    ]
    circle_fl = [
        0x21,  # Move-To + cubic leaves
        0x18,
        0x18,
        0x09,  # On-curve + cubic leaves
        0x18,
        0x18,
        0x09,
        0x18,
        0x18,
        0x09,
        0x18,
        0x18,
        0x0C,  # End of shape
    ]

    def pack_rec(pts: list[tuple[int, int]], fl: list[int]) -> bytes:
        buf = bytearray(struct.pack("<H", len(pts)))
        for x, y in pts:
            buf.extend(struct.pack("<hh", x, y))
        buf.extend(bytes(fl))
        return bytes(buf)

    g0 = pack_rec(star_pts, star_fl)
    g1 = pack_rec(diamond_pts, diamond_fl)
    g2 = pack_rec(circle_pts, circle_fl)
    vec_blob = g0 + g1 + g2
    struct.pack_into("<3H", hdr, 0x62, 3, 3, len(vec_blob))
    struct.pack_into("<H", hdr, 0x6E, 2)

    slots = bytearray()
    for ch in range(32, 121):
        if ch == 32:
            slots.extend(struct.pack("<HHH4h8s", 0xFFFF, 0, 320, 0, 0, 0, 0, b"\x00" * 8))
        elif ch == 78:
            slots.extend(struct.pack("<HHH4h8s", 0, 1, 900, 80, 80, 920, 920, b"\x00" * 8))
        elif ch == 79:
            slots.extend(struct.pack("<HHH4h8s", 2, 1, 920, 120, 120, 880, 880, b"\x00" * 8))
        elif ch == 90:
            slots.extend(struct.pack("<HHH4h8s", 1, 1, 900, 100, 100, 900, 900, b"\x00" * 8))
        else:
            slots.extend(struct.pack("<H20s", 0xFFFF, b"\x00" * 20))

    off_tbl = (
        struct.pack("<HI", 0x0100, 0)
        + struct.pack("<HI", 0x0100, len(g0))
        + struct.pack("<HI", 0x0100, len(g0) + len(g1))
    )
    kern_tbl = struct.pack("<hBB", -80, 78, 90) + struct.pack("<hBB", 40, 90, 78)
    return bytes(hdr + slots + off_tbl + vec_blob + kern_tbl)


# ---------------------------------------------------------------------------
# 3. Clean-Room .SYF (CCPA002) Symbol Library Decoder
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class SYFSymbol:
    """Decoded single vector symbol from an Artline `CCPA002` `.SYF` library."""

    index: int
    name: str
    width: int
    height: int
    point_count: int
    contours: tuple[tuple[tuple[float, float], ...], ...]
    svg_path: str
    bezier_svg_path: str = ""
    bezier_segments: tuple[tuple[tuple[Any, ...], ...], ...] = ()

    def to_summary_dict(self) -> dict[str, Any]:
        return {
            "index": self.index,
            "name": self.name,
            "width": self.width,
            "height": self.height,
            "point_count": self.point_count,
            "contour_count": len(self.contours),
            "bezier_subcontour_count": len(self.bezier_segments),
            "svg_path": self.bezier_svg_path or self.svg_path,
        }


@dataclass(frozen=True)
class SYFLibrary:
    """Decoded Artline `CCPA002` `.SYF` multi-object symbol library."""

    filename: str
    magic: str
    declared_count: int
    symbols: tuple[SYFSymbol, ...]
    sha384: str = ""

    def summary_dict(self) -> dict[str, Any]:
        return {
            "contract": ARTLINE_OUTLINES_CONTRACT,
            "format": "ARTLINE_SYF",
            "filename": self.filename,
            "magic": self.magic,
            "declared_count": self.declared_count,
            "decoded_count": len(self.symbols),
            "symbol_names": [s.name for s in self.symbols],
            "sha384": self.sha384,
            "constitutional_invariants": dict(CONSTITUTIONAL_INVARIANTS),
        }


def decode_syf_bytes(data: bytes, filename: str = "library.syf") -> SYFLibrary:
    """Decode a CCP Software GmbH `CCPA002\\0` Artline 1.0 `.SYF` multi-object symbol library."""
    if len(data) < 12 or data[:8] != b"CCPA002\x00":
        raise ValueError(f"Not a valid CCPA002 .SYF file: {filename}")
    declared = struct.unpack_from("<H", data, 8)[0]

    symbols: list[SYFSymbol] = []
    pos = 12
    for idx in range(declared):
        if pos + 26 > len(data):
            break
        name_raw = data[pos + 2 : pos + 16]
        name = name_raw.split(b"\x00", 1)[0].decode("ascii", "replace").strip()
        if not name:
            name = f"SYM_{idx + 1:02d}"
        pos += 26

        all_contours: list[tuple[tuple[float, float], ...]] = []
        all_segments: list[tuple[tuple[Any, ...], ...]] = []
        total_pts = 0
        sym_w, sym_h = 0, 0
        while pos + 2 <= len(data):
            otype = struct.unpack_from("<H", data, pos)[0]
            if otype == 0:
                pos += 2
                break
            if pos + 40 > len(data):
                break
            w, h = struct.unpack_from("<HH", data, pos + 8)
            if w > sym_w:
                sym_w = int(w)
            if h > sym_h:
                sym_h = int(h)
            obj_bytes = struct.unpack_from("<H", data, pos + 24)[0]
            npts = struct.unpack_from("<H", data, pos + 38)[0]
            rec_end = pos + 26 + obj_bytes
            if obj_bytes != 14 + 5 * npts or rec_end > len(data):
                break
            pts_off = pos + 40
            coords = [struct.unpack_from("<hh", data, pts_off + k * 4) for k in range(npts)]
            flags = list(data[pts_off + npts * 4 : pts_off + npts * 5])
            sub_contours = decode_ccp_contours(coords, flags, bezier_steps=6)
            sub_segments = decode_ccp_segments(coords, flags)
            for c in sub_contours:
                all_contours.append(tuple(c))
            for seg in sub_segments:
                all_segments.append(tuple(seg))
            total_pts += npts
            pos = rec_end

        svg_p = contours_to_svg_path(all_contours, flip_y=False, box_size=100.0, pad=8.0)
        bezier_p = (
            contours_to_svg_path(
                all_contours,
                flip_y=False,
                box_size=100.0,
                pad=8.0,
                bezier_segments=all_segments,
            )
            if all_segments
            else svg_p
        )
        symbols.append(
            SYFSymbol(
                index=idx,
                name=name,
                width=sym_w,
                height=sym_h,
                point_count=total_pts,
                contours=tuple(all_contours),
                svg_path=svg_p,
                bezier_svg_path=bezier_p,
                bezier_segments=tuple(all_segments),
            )
        )

    return SYFLibrary(
        filename=filename,
        magic="CCPA002",
        declared_count=int(declared),
        symbols=tuple(symbols),
        sha384=hashlib.sha384(data).hexdigest(),
    )


def decode_syf_library(path: str | Path) -> SYFLibrary:
    p = Path(path)
    return decode_syf_bytes(p.read_bytes(), filename=p.name)


def build_synthetic_syf_bytes() -> bytes:
    """Build a clean-room synthetic `CCPA002` `.SYF` library with 2 geometric symbols for CI tests."""
    buf = bytearray(b"CCPA002\x00" + struct.pack("<HH", 2, 0))
    shapes = [
        ("ZOE HEX", [(80, 10), (140, 45), (140, 115), (80, 150), (20, 115), (20, 45), (80, 10)]),
        (
            "GEM STAR",
            [
                (80, 10),
                (100, 60),
                (150, 60),
                (110, 95),
                (125, 145),
                (80, 115),
                (35, 145),
                (50, 95),
                (10, 60),
                (60, 60),
                (80, 10),
            ],
        ),
    ]
    for name, pts in shapes:
        sym_hdr = bytearray(26)
        struct.pack_into("<H", sym_hdr, 0, 0x0050)
        enc = name.encode("ascii")[:14]
        sym_hdr[2 : 2 + len(enc)] = enc
        struct.pack_into("<H", sym_hdr, 24, 1)
        buf.extend(sym_hdr)
        obj_hdr = bytearray(26)
        struct.pack_into("<H", obj_hdr, 0, 0x0164)
        struct.pack_into("<HH", obj_hdr, 8, 160, 160)
        struct.pack_into("<H", obj_hdr, 24, 14 + 5 * len(pts))
        buf.extend(obj_hdr)
        buf.extend(b"\x01\x00\x02\x64\x01\x00\x01\x00\x02\x02\x01\x00")
        buf.extend(struct.pack("<H", len(pts)))
        for x, y in pts:
            buf.extend(struct.pack("<hh", x, y))
        fl = [0x28] + [0x08] * (len(pts) - 2) + [0x0C]
        buf.extend(bytes(fl))
        buf.extend(b"\x00\x00")
    return bytes(buf)


__all__ = [
    "AF4Font",
    "AF4Glyph",
    "ARTLINE_OUTLINES_CONTRACT",
    "CONSTITUTIONAL_INVARIANTS",
    "SYFLibrary",
    "SYFSymbol",
    "build_synthetic_af4_bytes",
    "build_synthetic_syf_bytes",
    "contours_to_svg_path",
    "decode_af4_bytes",
    "decode_af4_font",
    "decode_ccp_contours",
    "decode_ccp_segments",
    "decode_syf_bytes",
    "decode_syf_library",
]
