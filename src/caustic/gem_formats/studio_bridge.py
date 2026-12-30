"""Clean-room binary I/O bridge wiring `caustic.gem_formats` into all 6 native GEM-N Studios.

Connects:
  1. GEM Artline Studio      -> Export .GEM (0xFFFF v400) + .COO + .EPS; Import .GEM vectors
  2. GEM Desktop Publisher   -> Export .GEM + .EPS plate
  3. GEM Draw Studio         -> Import .GEM / .PTS records into native DrawShape items
  4. GEM 1st Word Plus       -> Export authentic 0x1F ruler .DOC & Import .DOC to text
  5. GEM Graph Gallery       -> Export .GEM vector chart + authentic 4-plane .IMG RLE raster chart
  6. GEM WordChart Studio    -> Export authentic 1990 Presentation Team 2.0 .PTS slide + .GEM plate
"""
from __future__ import annotations

import hashlib
from pathlib import Path
import struct
from typing import Any, Sequence

from .app_and_fontware import decode_1stword
from .metafile import decode_gem_metafile, meta_record, postscript, read_gem_document, write_gem
from .pt2_compiler import Pt2SlideSpec, encode_pt2_pts_slide
from .rasters_and_fonts import decode_gem_img, render_bar_chart_img

CONSTITUTIONAL_FLAGS: dict[str, bool] = {
    "advisory_only": True,
    "clinical_action_authorized": False,
    "cure_claim": False,
    "wet_lab_validation_required": True,
    "sentience_claimed": False,
    "zoe_clone_claimed": False,
    "l5_agi_qualified": False,
}

GEM_NDC_MAX: int = 32766


def guard_ndc_coord(value: float, *, allow_negative: bool = False) -> int:
    """Clamp a VDI NDC/RC coordinate to safe [-32766..32766] or [0..32766] bounds to prevent int16 overflow."""
    lo = -GEM_NDC_MAX if allow_negative else 0
    return max(lo, min(GEM_NDC_MAX, int(round(float(value)))))


def guard_ndc_points(
    points: Sequence[tuple[float, float]], *, allow_negative: bool = False
) -> list[tuple[int, int]]:
    """Clamp a sequence of 2D coordinates through the 32766 NDC overflow guard."""
    return [
        (
            guard_ndc_coord(pt[0], allow_negative=allow_negative),
            guard_ndc_coord(pt[1], allow_negative=allow_negative),
        )
        for pt in points
    ]


def build_physical_micron_aspect_header(
    width_px: int,
    height_px: int,
    *,
    page_width_mm: float = 215.9,
    page_height_mm: float = 279.4,
    pixel_width_um: float | None = None,
    pixel_height_um: float | None = None,
) -> dict[str, Any]:
    """Compute physical micron pixel metrics, aspect ratio, and GEM metafile 0.1 mm header fields."""
    w_px = max(1, int(width_px))
    h_px = max(1, int(height_px))
    pw_mm = max(1.0, float(page_width_mm))
    ph_mm = max(1.0, float(page_height_mm))
    page_w_um = pw_mm * 1000.0
    page_h_um = ph_mm * 1000.0
    px_w_um = float(pixel_width_um) if pixel_width_um is not None else (page_w_um / float(w_px))
    px_h_um = float(pixel_height_um) if pixel_height_um is not None else (page_h_um / float(h_px))
    px_w_um = max(1e-6, px_w_um)
    px_h_um = max(1e-6, px_h_um)
    aspect_ratio = px_w_um / px_h_um
    page_w_mm10 = guard_ndc_coord(pw_mm * 10.0)
    page_h_mm10 = guard_ndc_coord(ph_mm * 10.0)
    return {
        "width_px": w_px,
        "height_px": h_px,
        "page_width_mm": round(pw_mm, 3),
        "page_height_mm": round(ph_mm, 3),
        "page_width_um": round(page_w_um, 3),
        "page_height_um": round(page_h_um, 3),
        "page_width_mm10": page_w_mm10,
        "page_height_mm10": page_h_mm10,
        "pixel_width_um": round(px_w_um, 4),
        "pixel_height_um": round(px_h_um, 4),
        "aspect_ratio": round(aspect_ratio, 6),
        "ndc_max_x": guard_ndc_coord(w_px),
        "ndc_max_y": guard_ndc_coord(h_px),
        "canvas_header": {
            "width": guard_ndc_coord(w_px),
            "height": guard_ndc_coord(h_px),
            "pageWidthMm10": page_w_mm10,
            "pageHeightMm10": page_h_mm10,
        },
        "constitutional_flags": dict(CONSTITUTIONAL_FLAGS),
    }


def pack_v_bez_flags(bez_flags: Sequence[int], *, byte_order: str = "le") -> list[int]:
    """Pack per-vertex `bezarr` flag bytes into `(count + 1) // 2` signed 16-bit GEM 3.1 `intin` words."""
    raw = [int(f) & 0xFF for f in bez_flags]
    words: list[int] = []
    for i in range(0, len(raw), 2):
        b0 = raw[i]
        b1 = raw[i + 1] if (i + 1) < len(raw) else 0
        u16 = ((b0 << 8) | b1) if byte_order == "be" else (b0 | (b1 << 8))
        words.append(u16 - 65536 if u16 >= 32768 else u16)
    return words


def unpack_v_bez_flags(intin_words: Sequence[int], count: int, *, byte_order: str = "le") -> list[int]:
    """Unpack `(count + 1) // 2` 16-bit `intin` words back into `count` per-vertex `bezarr` flag bytes."""
    out: list[int] = []
    for w in intin_words:
        u16 = int(w) & 0xFFFF
        if byte_order == "be":
            out.append((u16 >> 8) & 0xFF)
            out.append(u16 & 0xFF)
        else:
            out.append(u16 & 0xFF)
            out.append((u16 >> 8) & 0xFF)
    return out[: max(0, int(count))]


def encode_v_bez_record(
    points: Sequence[tuple[float, float]],
    bez_flags: Sequence[int],
    *,
    allow_negative: bool = False,
    byte_order: str = "le",
) -> bytes:
    """Encode a native GEM 3.1 `v_bez` record (opcode 6, subcommand 13) with `(count+1)//2` packed flags."""
    if len(points) != len(bez_flags):
        raise ValueError(f"v_bez requires equal points ({len(points)}) and bez_flags ({len(bez_flags)})")
    if len(points) < 2:
        raise ValueError("v_bez requires at least 2 points")
    guarded = guard_ndc_points(points, allow_negative=allow_negative)
    packed = pack_v_bez_flags(bez_flags, byte_order=byte_order)
    return meta_record(6, points=guarded, integers=packed, subcommand=13)


def export_bezier_segments_v_bez(
    segments: Any,
    *,
    canvas_width: int = 960,
    canvas_height: int = 640,
    scale: float = 1.0,
    byte_order: str = "le",
    page_width_mm: float = 215.9,
    page_height_mm: float = 279.4,
) -> dict[str, Any]:
    """Export M/L/Q/C/Z Bezier segments directly into native GEM 3.1 `v_bez` (opcode 6 / sub 13) .GEM bytes.

    Elevates quadratic `Q` segments to exact cubic Beziers, applies the 32766 NDC overflow guard,
    packs `(count + 1) // 2` flag words, and preserves full compatibility alongside polyline flattening.
    """
    pts: list[tuple[float, float]] = []
    flags: list[int] = []
    cur_x, cur_y = 0.0, 0.0
    sub_start = (0.0, 0.0)
    sc = max(1e-6, float(scale))

    for seg in segments or ():
        if not isinstance(seg, (tuple, list)) or len(seg) < 1:
            continue
        cmd = str(seg[0]).upper()
        coords = tuple(float(v) for v in (seg[1] if len(seg) > 1 and seg[1] is not None else ()))
        if cmd == "M" and len(coords) >= 2:
            cur_x, cur_y = coords[0] * sc, coords[1] * sc
            sub_start = (cur_x, cur_y)
            pts.append((cur_x, cur_y))
            flags.append(0x02 if len(pts) > 1 else 0x00)  # bit 1 = jump-move on subsequent subpaths
        elif cmd == "L" and len(coords) >= 2:
            if not pts:
                sub_start = (cur_x, cur_y)
                pts.append((cur_x, cur_y))
                flags.append(0x00)
            cur_x, cur_y = coords[0] * sc, coords[1] * sc
            pts.append((cur_x, cur_y))
            flags.append(0x00)
        elif cmd == "Q" and len(coords) >= 4:
            if not pts:
                sub_start = (cur_x, cur_y)
                pts.append((cur_x, cur_y))
                flags.append(0x00)
            # Exact degree elevation from quadratic (P0, Q, P2) to cubic (P0, C1, C2, P2)
            qx, qy, ex, ey = coords[0] * sc, coords[1] * sc, coords[2] * sc, coords[3] * sc
            c1x = cur_x + (2.0 / 3.0) * (qx - cur_x)
            c1y = cur_y + (2.0 / 3.0) * (qy - cur_y)
            c2x = ex + (2.0 / 3.0) * (qx - ex)
            c2y = ey + (2.0 / 3.0) * (qy - ey)
            flags[-1] |= 0x01  # bit 0 = start of cubic Bezier span
            pts.extend([(c1x, c1y), (c2x, c2y), (ex, ey)])
            flags.extend([0x00, 0x00, 0x00])
            cur_x, cur_y = ex, ey
        elif cmd == "C" and len(coords) >= 6:
            if not pts:
                sub_start = (cur_x, cur_y)
                pts.append((cur_x, cur_y))
                flags.append(0x00)
            c1x, c1y = coords[0] * sc, coords[1] * sc
            c2x, c2y = coords[2] * sc, coords[3] * sc
            ex, ey = coords[4] * sc, coords[5] * sc
            flags[-1] |= 0x01  # bit 0 = start of cubic Bezier span
            pts.extend([(c1x, c1y), (c2x, c2y), (ex, ey)])
            flags.extend([0x00, 0x00, 0x00])
            cur_x, cur_y = ex, ey
        elif cmd == "Z" and pts:
            if abs(pts[-1][0] - sub_start[0]) > 1e-6 or abs(pts[-1][1] - sub_start[1]) > 1e-6:
                pts.append(sub_start)
                flags.append(0x00)
            cur_x, cur_y = sub_start

    if len(pts) < 2:
        raise ValueError("export_bezier_segments_v_bez requires at least 2 path vertices")

    guarded_pts = guard_ndc_points(pts, allow_negative=False)
    packed_flags = pack_v_bez_flags(flags, byte_order=byte_order)
    vbez_rec = encode_v_bez_record(guarded_pts, flags, allow_negative=False, byte_order=byte_order)

    aspect_hdr = build_physical_micron_aspect_header(
        canvas_width, canvas_height, page_width_mm=page_width_mm, page_height_mm=page_height_mm
    )
    cw_m = guard_ndc_coord(canvas_width * sc)
    ch_m = guard_ndc_coord(canvas_height * sc)
    xmin = min(p[0] for p in guarded_pts)
    ymin = min(p[1] for p in guarded_pts)
    xmax = max(p[0] for p in guarded_pts)
    ymax = max(p[1] for p in guarded_pts)
    xpage = aspect_hdr["page_width_mm10"]
    ypage = aspect_hdr["page_height_mm10"]
    header_vals = [0xFFFF, 24, 400, 2, xmin, ymin, xmax, ymax, xpage, ypage, 0, ch_m, cw_m, 0, 0]
    header = bytearray(struct.pack("<H", header_vals[0]))
    header.extend(struct.pack("<14h", *header_vals[1:]))
    header.extend(b"\0" * (48 - len(header)))

    body = bytearray()
    # Enable GEM 3.1 Bezier mode (v_bez_on: opcode 11, sub 13) + line style + v_bez (6/13) + v_bez_off
    body.extend(meta_record(11, integers=(1,), subcommand=13))
    body.extend(meta_record(17, integers=(1,)))
    body.extend(vbez_rec)
    body.extend(meta_record(11, integers=(0,), subcommand=13))
    body.extend(struct.pack("<H", 0xFFFF))
    gem_bytes = bytes(header + body)

    return {
        "ok": True,
        "opcode": 6,
        "subcommand": 13,
        "point_count": len(guarded_pts),
        "flag_word_count": len(packed_flags),
        "points": guarded_pts,
        "bez_flags": flags,
        "packed_flag_words": packed_flags,
        "record_bytes": vbez_rec,
        "gem_bytes": gem_bytes,
        "aspect_header": aspect_hdr,
        "sha384": _sha384(gem_bytes),
        "constitutional_flags": dict(CONSTITUTIONAL_FLAGS),
    }


def _sha384(data: bytes) -> str:
    return hashlib.sha384(data).hexdigest()


def _rgba_to_hex(rgba: Any, default: str) -> str:
    if rgba is None:
        return default
    if isinstance(rgba, str) and rgba.startswith("#") and len(rgba) == 7:
        return rgba.lower()
    try:
        seq = [float(v) for v in rgba]
        if len(seq) >= 3:
            r = max(0, min(255, int(round(seq[0] * 255.0 if max(seq[:3]) <= 1.0 else seq[0]))))
            g = max(0, min(255, int(round(seq[1] * 255.0 if max(seq[:3]) <= 1.0 else seq[1]))))
            b = max(0, min(255, int(round(seq[2] * 255.0 if max(seq[:3]) <= 1.0 else seq[2]))))
            return f"#{r:02x}{g:02x}{b:02x}"
    except (TypeError, ValueError):
        pass
    return default


def _sample_bezier_segments(
    segments: Any, *, steps: int = 12, closed_default: bool = False
) -> list[tuple[list[dict[str, float]], bool]]:
    """Sample BezierPath.segments (M/L/Q/C/Z) cleanly into explicit subpaths for .GEM/.EPS/.COO."""
    subpaths: list[tuple[list[dict[str, float]], bool]] = []
    cur: list[dict[str, float]] = []
    cur_closed = False
    cur_x, cur_y = 0.0, 0.0
    sub_start = (0.0, 0.0)

    def _flush() -> None:
        nonlocal cur, cur_closed
        if len(cur) >= 2:
            subpaths.append((cur, cur_closed or closed_default))
        cur = []
        cur_closed = False

    for seg in segments or ():
        if not isinstance(seg, (tuple, list)) or len(seg) < 1:
            continue
        cmd = str(seg[0]).upper()
        coords = tuple(float(v) for v in (seg[1] if len(seg) > 1 and seg[1] is not None else ()))
        if cmd == "M" and len(coords) >= 2:
            _flush()
            cur_x, cur_y = coords[0], coords[1]
            sub_start = (cur_x, cur_y)
            cur.append({"x": cur_x, "y": cur_y})
        elif cmd == "L" and len(coords) >= 2:
            cur_x, cur_y = coords[0], coords[1]
            if not cur:
                sub_start = (cur_x, cur_y)
            cur.append({"x": cur_x, "y": cur_y})
        elif cmd == "Q" and len(coords) >= 4:
            qx, qy, ex, ey = coords[0], coords[1], coords[2], coords[3]
            if not cur:
                cur.append({"x": cur_x, "y": cur_y})
            x0, y0 = cur_x, cur_y
            for s in range(1, steps + 1):
                t = s / float(steps)
                mt = 1.0 - t
                px = mt * mt * x0 + 2.0 * mt * t * qx + t * t * ex
                py = mt * mt * y0 + 2.0 * mt * t * qy + t * t * ey
                cur.append({"x": px, "y": py})
            cur_x, cur_y = ex, ey
        elif cmd == "C" and len(coords) >= 6:
            x1, y1, x2, y2, x3, y3 = coords[0], coords[1], coords[2], coords[3], coords[4], coords[5]
            if not cur:
                cur.append({"x": cur_x, "y": cur_y})
            x0, y0 = cur_x, cur_y
            for s in range(1, steps + 1):
                t = s / float(steps)
                mt = 1.0 - t
                px = (
                    (mt ** 3) * x0
                    + 3.0 * (mt ** 2) * t * x1
                    + 3.0 * mt * (t ** 2) * x2
                    + (t ** 3) * x3
                )
                py = (
                    (mt ** 3) * y0
                    + 3.0 * (mt ** 2) * t * y1
                    + 3.0 * mt * (t ** 2) * y2
                    + (t ** 3) * y3
                )
                cur.append({"x": px, "y": py})
            cur_x, cur_y = x3, y3
        elif cmd == "Z":
            cur_closed = True
            if cur and (abs(cur[-1]["x"] - sub_start[0]) > 1e-6 or abs(cur[-1]["y"] - sub_start[1]) > 1e-6):
                cur.append({"x": sub_start[0], "y": sub_start[1]})
            cur_x, cur_y = sub_start
    _flush()
    return subpaths


def export_artline_gem_formats(scene: Any, out_dir: Path, stem: str = "artline_plate") -> dict[str, Any]:
    """Export an ArtlineScene to authentic .GEM VDI v400 + .COO + .EPS with SHA-384 receipts."""
    out_dir.mkdir(parents=True, exist_ok=True)
    cw = max(64, int(round(float(getattr(scene, "width", 960) or 960))))
    ch = max(64, int(round(float(getattr(scene, "height", 640) or 640))))
    is_mono = bool(getattr(scene, "monochrome_halbwachs", False))
    bg_fill = "#ffffff" if is_mono else "#000080"
    bg_stroke = "#000000" if is_mono else "#0000ff"
    ttl_color = "#000000" if is_mono else "#ffffff"
    objs: list[dict[str, Any]] = [
        {"id": "BG", "layer": 1, "kind": "rectangle", "x": 8, "y": 8, "w": max(16, cw - 16), "h": max(16, ch - 16), "stroke": bg_stroke, "fill": bg_fill, "hollow": False, "width": 2},
        {"id": "TTL", "layer": 1, "kind": "text", "x": 24, "y": 32, "text": str(getattr(scene, "title", "Artline Scene"))[:72], "stroke": ttl_color, "fill": ttl_color, "fontSize": 16},
    ]
    emitted_paths = 0
    for idx, p in enumerate(getattr(scene, "paths", ()) or ()):
        stroke_hex = _rgba_to_hex(getattr(p, "stroke_rgba", None), "#000000" if is_mono else "#00ffff")
        fill_rgba = getattr(p, "fill_rgba", None)
        fill_hex = _rgba_to_hex(fill_rgba, "#ffffff" if is_mono else "#000000")
        hollow = fill_rgba is None
        stroke_w = max(1, int(round(float(getattr(p, "stroke_width", 1.5) or 1.5))))
        line_type = 5 if getattr(p, "dash_pattern", None) else 1
        closed_flag = bool(getattr(p, "closed", False))

        segs = getattr(p, "segments", None)
        if segs:
            subpaths = _sample_bezier_segments(segs, steps=12, closed_default=closed_flag)
            for sidx, (pts, is_closed) in enumerate(subpaths):
                if len(pts) >= 2:
                    objs.append({
                        "id": f"P{idx}_{sidx}", "layer": 1, "kind": "quill",
                        "points": pts, "closed": is_closed, "smooth": False,
                        "stroke": stroke_hex, "fill": fill_hex, "hollow": hollow,
                        "width": stroke_w, "lineType": line_type,
                    })
                    emitted_paths += 1
            continue

        pts_raw = getattr(p, "points", None) or getattr(p, "anchors", None) or []
        pts = []
        for pt in pts_raw:
            if isinstance(pt, (tuple, list)) and len(pt) >= 2:
                pts.append({"x": float(pt[0]), "y": float(pt[1])})
            elif hasattr(pt, "x") and hasattr(pt, "y"):
                pts.append({"x": float(pt.x), "y": float(pt.y)})
        if len(pts) >= 2:
            objs.append({
                "id": f"P{idx}", "layer": 1, "kind": "quill",
                "points": pts, "closed": closed_flag, "smooth": False,
                "stroke": stroke_hex, "fill": fill_hex, "hollow": hollow,
                "width": stroke_w, "lineType": line_type,
            })
            emitted_paths += 1
    for idx, w in enumerate(getattr(scene, "warps", ()) or ()):
        txt = str(getattr(w, "text", "") or "").strip()
        if txt:
            wx = float(getattr(w, "x", 60.0))
            wy = float(getattr(w, "y", 120.0 + idx * 44.0))
            wcol = _rgba_to_hex(getattr(w, "color_rgba", None), "#000000" if is_mono else "#ffff00")
            wfs = int(round(float(getattr(w, "font_size", 14.0) or 14.0)))
            objs.append({"id": f"W{idx}", "layer": 1, "kind": "text", "x": wx, "y": wy, "text": txt[:72], "stroke": wcol, "fill": wcol, "fontSize": wfs})

    doc = {"schema": "gem-formats/atelier-document-v1", "title": str(getattr(scene, "title", stem)), "canvas": {"width": cw, "height": ch}, "layers": {"1": True}, "objects": objs}
    gem_b = write_gem(doc)
    eps_s = postscript(doc, encapsulated=True)
    coo_s = postscript(doc, encapsulated=False)
    gp, ep, cp = out_dir / f"{stem}.GEM", out_dir / f"{stem}.EPS", out_dir / f"{stem}.COO"
    gp.write_bytes(gem_b)
    ep.write_text(eps_s, encoding="utf-8")
    cp.write_text(coo_s, encoding="utf-8")
    meta = decode_gem_metafile(gem_b)
    return {
        "ok": True, "studio": "artline", "gem_path": str(gp), "eps_path": str(ep), "coo_path": str(cp),
        "emitted_paths": emitted_paths, "record_count": meta["record_count"], "sha384_gem": _sha384(gem_b),
    }


def export_publisher_gem_formats(pub_doc: Any, out_dir: Path, stem: str = "publisher_page") -> dict[str, Any]:
    """Export a PublisherDocument page to authentic .GEM VDI v400 + .EPS."""
    out_dir.mkdir(parents=True, exist_ok=True)
    title = str(getattr(pub_doc, "title", "GEM Desktop Publisher"))[:72]
    body_text = str(getattr(pub_doc, "body_markdown", "") or getattr(pub_doc, "body_text", "") or "")
    lines = [ln.strip()[:78] for ln in body_text.splitlines() if ln.strip()][:14]
    objs: list[dict[str, Any]] = [
        {"id": "PG", "layer": 1, "kind": "rectangle", "x": 16, "y": 16, "w": 928, "h": 608, "stroke": "#0000ff", "fill": "#ffffff", "hollow": False, "width": 2},
        {"id": "HD", "layer": 1, "kind": "text", "x": 42, "y": 60, "text": title, "stroke": "#000000", "fill": "#000000", "fontSize": 20},
        {"id": "RL", "layer": 1, "kind": "line", "x1": 42, "y1": 74, "x2": 918, "y2": 74, "stroke": "#0000ff", "fill": "#0000ff", "width": 2},
    ]
    for i, ln in enumerate(lines):
        objs.append({"id": f"L{i}", "layer": 1, "kind": "text", "x": 42, "y": 112 + i * 32, "text": ln, "stroke": "#000000", "fill": "#000000", "fontSize": 12})
    doc = {"schema": "gem-formats/atelier-document-v1", "title": title, "canvas": {"width": 960, "height": 640}, "layers": {"1": True}, "objects": objs}
    gem_b = write_gem(doc)
    gp, ep = out_dir / f"{stem}.GEM", out_dir / f"{stem}.EPS"
    gp.write_bytes(gem_b)
    ep.write_text(postscript(doc, encapsulated=True), encoding="utf-8")
    return {"ok": True, "studio": "publisher", "gem_path": str(gp), "eps_path": str(ep), "record_count": decode_gem_metafile(gem_b)["record_count"], "sha384_gem": _sha384(gem_b)}


def export_firstword_1stdoc(buf: Any, out_path: Path) -> dict[str, Any]:
    """Export a FirstWordBuffer to authentic GEM 1st Word Plus 0x1F-ruler `.DOC` format."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    text = str(getattr(buf, "text", buf) or "")
    ruler = b"\x1f1........10........20........30........40........50........60........70..\r\n"
    encoded_lines = [ln.encode("ascii", "replace") for ln in text.splitlines()]
    payload = ruler + b"\r\n".join(encoded_lines) + b"\r\n"
    out_path.write_bytes(payload)
    decoded = decode_1stword(payload)
    return {"ok": True, "studio": "first_word", "doc_path": str(out_path), "size_bytes": len(payload), "decoded": decoded, "sha384": _sha384(payload)}


def import_1stdoc_to_text(doc_path: Path) -> dict[str, Any]:
    """Decode an authentic GEM 1st Word Plus `.DOC` file into clean plain text."""
    raw = doc_path.read_bytes()
    meta = decode_1stword(raw)
    plain_lines = []
    for ln in raw.split(b"\r\n"):
        if ln.startswith(b"\x1f"):
            continue
        clean = "".join(chr(b) for b in ln if 32 <= b < 127).strip()
        if clean:
            plain_lines.append(clean)
    return {"ok": True, "text": "\n".join(plain_lines), "meta": meta}


def export_graph_gem_and_img(dataset: dict[str, Any], out_dir: Path, stem: str = "graph_chart") -> dict[str, Any]:
    """Export a GEM Graph Gallery dataset to BOTH authentic `.GEM` VDI and 4-plane `.IMG` RLE raster.

    Preserves signed negative values cleanly around a vertical zero baseline (never zero-clamping!),
    applies the 32766 NDC coordinate guard, and attaches physical micron aspect metadata.
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    title = str(dataset.get("title") or dataset.get("label") or "GEM Graph Telemetry")[:48]
    cats = list(dataset.get("categories") or dataset.get("labels") or ["A", "B", "C"])
    series = list(dataset.get("series") or [])
    vals_raw = list(series[0].get("values") or []) if series and isinstance(series[0], dict) else list(dataset.get("values") or [1.0] * len(cats))
    bars_img: list[tuple[str, float, str, int]] = []
    signed_values: list[float | None] = []
    objs: list[dict[str, Any]] = [
        {"id": "BG", "layer": 1, "kind": "rectangle", "x": 16, "y": 16, "w": 928, "h": 608, "stroke": "#0000ff", "fill": "#000080", "hollow": False, "width": 2},
        {"id": "TT", "layer": 1, "kind": "text", "x": 40, "y": 56, "text": title, "stroke": "#ffffff", "fill": "#ffffff", "fontSize": 20},
    ]
    present_vals = [float(v) for v in vals_raw[:6] if v is not None]
    min_v = min(present_vals, default=0.0)
    max_v = max(present_vals, default=1.0)
    has_neg = min_v < 0.0
    neg_span = abs(min_v) if has_neg else 0.0
    pos_span = max(0.0, max_v)
    total_span = (neg_span + pos_span) or 1.0
    chart_x0 = 260.0
    chart_span = 520.0
    x_zero = chart_x0 + (chart_span * (neg_span / total_span) if has_neg else 0.0)
    if has_neg:
        zx = guard_ndc_coord(x_zero)
        objs.append({"id": "ZERO", "layer": 1, "kind": "line", "x1": zx, "y1": 106, "x2": zx, "y2": 568, "stroke": "#ffffff", "fill": "#ffffff", "width": 2})

    for i, (cat, v) in enumerate(zip(cats[:6], vals_raw[:6])):
        y = 120 + i * 74
        objs.append({"id": f"CL{i}", "layer": 1, "kind": "text", "x": 40, "y": y + 26, "text": str(cat)[:20], "stroke": "#ffffff", "fill": "#ffffff", "fontSize": 13})
        if v is None:
            signed_values.append(None)
            continue
        fv = float(v)
        signed_values.append(fv)
        is_neg = fv < 0.0
        col_idx = 7 if is_neg else (4 if i % 2 == 0 else 5)
        disp_img = f"{fv:+.2g}" if has_neg else f"{fv:.2g}"
        bars_img.append((str(cat)[:16], abs(fv), disp_img, col_idx))
        mag_w = max(4, int(round(chart_span * (abs(fv) / total_span)))) if abs(fv) > 0.0 else 4
        if is_neg:
            bx = guard_ndc_coord(x_zero - mag_w)
            lbl_x = guard_ndc_coord(max(180.0, bx - 54.0))
            stroke_c, fill_c = "#ff00ff", "#ff00ff"
        else:
            bx = guard_ndc_coord(x_zero)
            lbl_x = guard_ndc_coord(bx + mag_w + 12.0)
            stroke_c = "#00ffff" if i % 2 == 0 else "#ff00ff"
            fill_c = "#0000ff" if i % 2 == 0 else "#ff00ff"
        val_txt = f"{fv:+.3g}" if has_neg else f"{fv:.3g}"
        objs.append({"id": f"BR{i}", "layer": 1, "kind": "rectangle", "x": bx, "y": y, "w": mag_w, "h": 38, "stroke": stroke_c, "fill": fill_c, "hollow": False, "width": 2})
        objs.append({"id": f"VL{i}", "layer": 1, "kind": "text", "x": lbl_x, "y": y + 26, "text": val_txt, "stroke": "#ffff00", "fill": "#ffff00", "fontSize": 13})

    aspect_hdr = build_physical_micron_aspect_header(960, 640, page_width_mm=254.0, page_height_mm=169.4)
    doc = {"schema": "gem-formats/atelier-document-v1", "title": title, "canvas": aspect_hdr["canvas_header"], "layers": {"1": True}, "objects": objs}
    gem_b = write_gem(doc)
    img_b = render_bar_chart_img(title, f"{len(bars_img)} SERIES POINTS", bars_img, width=320, height=200, planes=4)
    gp, ip = out_dir / f"{stem}.GEM", out_dir / f"{stem}.IMG"
    gp.write_bytes(gem_b)
    ip.write_bytes(img_b)
    return {
        "ok": True, "studio": "graph_gallery",
        "gem_path": str(gp), "img_path": str(ip),
        "signed_values": signed_values,
        "has_negative": has_neg,
        "x_zero": round(x_zero, 2),
        "aspect_header": aspect_hdr,
        "gem_records": decode_gem_metafile(gem_b)["record_count"],
        "img_rle_complete": decode_gem_img(img_b)["rle"]["complete"],
        "sha384_gem": _sha384(gem_b), "sha384_img": _sha384(img_b),
        "constitutional_flags": dict(CONSTITUTIONAL_FLAGS),
    }


def _format_wordchart_block_text(block: Any) -> str:
    """Format a WordchartBlock (`col1`/`col2`) into crisp column text without dataclass repr()."""
    if hasattr(block, "col1"):
        c1 = str(getattr(block, "col1", "") or "").strip()
        c2 = str(getattr(block, "col2", "") or "").strip()
        if c1 and c2:
            return f"{c1}  |  {c2}"
        return c1 or c2
    if isinstance(block, dict):
        c1 = str(block.get("col1") or block.get("text") or "").strip()
        c2 = str(block.get("col2") or "").strip()
        if c1 and c2:
            return f"{c1}  |  {c2}"
        return c1 or c2
    if hasattr(block, "text"):
        return str(getattr(block, "text", "") or "").strip()
    if isinstance(block, str):
        return block.strip()
    return ""


def export_wordchart_pts_and_gem(wc_doc: Any, out_dir: Path, stem: str = "WORDCHRT") -> dict[str, Any]:
    """Export a WordchartDocument directly into an authentic 1990 PT 2.0 `.PTS` VDI v400 slide."""
    out_dir.mkdir(parents=True, exist_ok=True)
    blocks = list(getattr(wc_doc, "blocks", ()) or [])
    title = ""
    subtitle = ""
    body_lines: list[str] = []
    for b in blocks:
        formatted = _format_wordchart_block_text(b)
        if not formatted:
            continue
        style_up = str(getattr(b, "style_name", "") or "").upper()
        if style_up == "TITLE" and not title:
            title = formatted
        elif style_up == "SUBTITLE" and not subtitle:
            subtitle = formatted
        else:
            body_lines.append(formatted)
    if not title:
        title = body_lines.pop(0) if body_lines else "GEM WORDCHART SLIDE"
    if not subtitle:
        subtitle = body_lines.pop(0) if body_lines else "Exported from Native GEM WordChart Studio"
    bullets = tuple(body_lines[:7]) if body_lines else (subtitle,)
    slide = Pt2SlideSpec(
        slide_id="WC/01",
        kicker="GEM WORDCHART STUDIO -> 1990 PT 2.0",
        title=title[:60],
        subtitle=subtitle[:76],
        bullets=bullets,
    )
    pts_b = encode_pt2_pts_slide(slide)
    pp = out_dir / f"{stem.upper()[:8]}.PTS"
    pp.write_bytes(pts_b)
    meta = decode_gem_metafile(pts_b)
    return {
        "ok": True, "studio": "wordchart", "pts_path": str(pp),
        "title": title[:60], "subtitle": subtitle[:76], "bullet_count": len(bullets),
        "record_count": meta["record_count"], "sha384_pts": _sha384(pts_b),
    }


def import_gem_into_draw_shapes(gem_path: Path) -> dict[str, Any]:
    """Parse any `.GEM` or `.PTS` VDI metafile into normalized Draw primitives (rects, lines, text)."""
    doc = read_gem_document(gem_path.read_bytes())
    shapes: list[dict[str, Any]] = []
    for o in doc.get("objects", []):
        k = o.get("kind")
        if k == "rectangle":
            shapes.append({"kind": "rect", "x": o["x"], "y": o["y"], "w": o["w"], "h": o["h"], "stroke": o.get("stroke", "#3b82f6")})
        elif k == "line":
            shapes.append({"kind": "line", "x1": o["x1"], "y1": o["y1"], "x2": o["x2"], "y2": o["y2"], "stroke": o.get("stroke", "#3b82f6")})
        elif k == "text":
            shapes.append({"kind": "text", "x": o["x"], "y": o["y"], "text": o.get("text", ""), "stroke": o.get("stroke", "#ffffff")})
        elif k in ("quill", "sketch") and o.get("points"):
            pts = o["points"]
            xs = [p["x"] for p in pts]
            ys = [p["y"] for p in pts]
            shapes.append({"kind": "rect", "x": min(xs), "y": min(ys), "w": max(1.0, max(xs) - min(xs)), "h": max(1.0, max(ys) - min(ys)), "stroke": o.get("stroke", "#ec4899")})
    return {"ok": True, "source": str(gem_path), "shape_count": len(shapes), "shapes": shapes, "source_format": doc.get("source_format", {})}
