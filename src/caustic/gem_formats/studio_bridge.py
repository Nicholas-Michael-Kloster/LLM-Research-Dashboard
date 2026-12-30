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


def export_artline_gem_formats(scene: Any, out_dir: Path, stem: str = "artline_plate") -> dict[str, Any]:
    """Export an ArtlineScene to authentic .GEM VDI v400 + .COO + .EPS with SHA-384 receipts."""
    out_dir.mkdir(parents=True, exist_ok=True)
    objs: list[dict[str, Any]] = [
        {"id": "BG", "layer": 1, "kind": "rectangle", "x": 12, "y": 12, "w": 936, "h": 616, "stroke": "#0000ff", "fill": "#000080", "hollow": False, "width": 2},
        {"id": "TTL", "layer": 1, "kind": "text", "x": 36, "y": 52, "text": str(getattr(scene, "title", "Artline Scene"))[:72], "stroke": "#ffffff", "fill": "#ffffff", "fontSize": 18},
    ]
    for idx, p in enumerate(getattr(scene, "paths", ())):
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
                "points": pts, "closed": bool(getattr(p, "closed", False)), "smooth": False,
                "stroke": "#00ffff", "fill": "#000000", "hollow": True, "width": 2,
            })
    for idx, w in enumerate(getattr(scene, "warps", ())):
        txt = str(getattr(w, "text", "") or "").strip()
        if txt:
            objs.append({"id": f"W{idx}", "layer": 1, "kind": "text", "x": 60, "y": 120 + idx * 44, "text": txt[:72], "stroke": "#ffff00", "fill": "#ffff00", "fontSize": 16})

    doc = {"schema": "gem-formats/atelier-document-v1", "title": str(getattr(scene, "title", stem)), "canvas": {"width": 960, "height": 640}, "layers": {"1": True}, "objects": objs}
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
        "record_count": meta["record_count"], "sha384_gem": _sha384(gem_b),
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


def export_wordchart_pts_and_gem(wc_doc: Any, out_dir: Path, stem: str = "WORDCHRT") -> dict[str, Any]:
    """Export a WordchartDocument directly into an authentic 1990 PT 2.0 `.PTS` VDI v400 slide."""
    out_dir.mkdir(parents=True, exist_ok=True)
    blocks = list(getattr(wc_doc, "blocks", ()) or [])
    texts = [str(getattr(b, "text", b) or "").strip() for b in blocks if str(getattr(b, "text", b) or "").strip()]
    title = texts[0] if texts else "GEM WORDCHART SLIDE"
    subtitle = texts[1] if len(texts) > 1 else "Exported from Native GEM WordChart Studio"
    bullets = tuple(texts[2:9]) if len(texts) > 2 else (subtitle,)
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
    return {"ok": True, "studio": "wordchart", "pts_path": str(pp), "record_count": meta["record_count"], "sha384_pts": _sha384(pts_b)}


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
