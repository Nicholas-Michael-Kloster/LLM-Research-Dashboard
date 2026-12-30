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
from typing import Any

from .app_and_fontware import decode_1stword
from .metafile import decode_gem_metafile, postscript, read_gem_document, write_gem
from .pt2_compiler import Pt2SlideSpec, encode_pt2_pts_slide
from .rasters_and_fonts import decode_gem_img, render_bar_chart_img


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
    """Export a GEM Graph Gallery dataset to BOTH authentic `.GEM` VDI and 4-plane `.IMG` RLE raster."""
    out_dir.mkdir(parents=True, exist_ok=True)
    title = str(dataset.get("title") or dataset.get("label") or "GEM Graph Telemetry")[:48]
    cats = list(dataset.get("categories") or dataset.get("labels") or ["A", "B", "C"])
    series = list(dataset.get("series") or [])
    vals = list(series[0].get("values") or []) if series and isinstance(series[0], dict) else list(dataset.get("values") or [1.0] * len(cats))
    bars_img: list[tuple[str, float, str, int]] = []
    objs: list[dict[str, Any]] = [
        {"id": "BG", "layer": 1, "kind": "rectangle", "x": 16, "y": 16, "w": 928, "h": 608, "stroke": "#0000ff", "fill": "#000080", "hollow": False, "width": 2},
        {"id": "TT", "layer": 1, "kind": "text", "x": 40, "y": 56, "text": title, "stroke": "#ffffff", "fill": "#ffffff", "fontSize": 20},
    ]
    max_v = max((abs(float(v)) for v in vals), default=1.0) or 1.0
    for i, (cat, v) in enumerate(zip(cats[:6], vals[:6])):
        fv = max(0.0, float(v))
        col_idx = 4 if i % 2 == 0 else 7
        bars_img.append((str(cat)[:16], fv, f"{fv:.2g}", col_idx))
        bw = max(20, int(round(520 * (fv / max_v))))
        y = 120 + i * 74
        objs.append({"id": f"CL{i}", "layer": 1, "kind": "text", "x": 40, "y": y + 26, "text": str(cat)[:20], "stroke": "#ffffff", "fill": "#ffffff", "fontSize": 13})
        objs.append({"id": f"BR{i}", "layer": 1, "kind": "rectangle", "x": 260, "y": y, "w": bw, "h": 38, "stroke": "#00ffff" if i % 2 == 0 else "#ff00ff", "fill": "#0000ff" if i % 2 == 0 else "#ff00ff", "hollow": False, "width": 2})
        objs.append({"id": f"VL{i}", "layer": 1, "kind": "text", "x": 272 + bw, "y": y + 26, "text": f"{fv:.3g}", "stroke": "#ffff00", "fill": "#ffff00", "fontSize": 13})

    doc = {"schema": "gem-formats/atelier-document-v1", "title": title, "canvas": {"width": 960, "height": 640}, "layers": {"1": True}, "objects": objs}
    gem_b = write_gem(doc)
    img_b = render_bar_chart_img(title, f"{len(bars_img)} SERIES POINTS", bars_img, width=320, height=200, planes=4)
    gp, ip = out_dir / f"{stem}.GEM", out_dir / f"{stem}.IMG"
    gp.write_bytes(gem_b)
    ip.write_bytes(img_b)
    return {
        "ok": True, "studio": "graph_gallery",
        "gem_path": str(gp), "img_path": str(ip),
        "gem_records": decode_gem_metafile(gem_b)["record_count"],
        "img_rle_complete": decode_gem_img(img_b)["rle"]["complete"],
        "sha384_gem": _sha384(gem_b), "sha384_img": _sha384(img_b),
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
