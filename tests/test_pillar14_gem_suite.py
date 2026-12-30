"""Comprehensive Headless PyCairo & API Test Suite for Pillar 14 (1989 GEM Suite).

Covers all 5 Pillar 14 creative and publishing modules:
  1. `caustic.gem_desktop_publisher` (GEM Desktop Publisher Studio)
  2. `caustic.gem_artline_studio`    (GEM Artline Vector Effects Engine)
  3. `caustic.gem_draw_studio`       (GEM Draw Plus)
  4. `caustic.gem_scan_studio`       (GEM Scan Workshop)
  5. `caustic.gem_first_word`        (GEM 1st Word Plus + MiniPaint)
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import re

import cairo
import pytest

from caustic import (
    gem_artline_studio as artline,
    gem_desktop_publisher as pub,
    gem_draw_studio as draw,
    gem_first_word as fw,
    gem_scan_studio as scan,
)

MODULES = (pub, artline, draw, scan, fw)
CSS_CONSTANTS = (
    ("gem_desktop_publisher", pub.DESKTOP_PUBLISHER_CSS),
    ("gem_artline_studio", artline.ARTLINE_STUDIO_CSS),
    ("gem_draw_studio", draw.DRAW_STUDIO_CSS),
    ("gem_scan_studio", scan.SCAN_STUDIO_CSS),
    ("gem_first_word", fw.FIRST_WORD_CSS),
)
SRC_DIR = Path(__file__).resolve().parents[1] / "src" / "caustic"
PILLAR14_FILES = (
    SRC_DIR / "gem_desktop_publisher.py",
    SRC_DIR / "gem_artline_studio.py",
    SRC_DIR / "gem_draw_studio.py",
    SRC_DIR / "gem_scan_studio.py",
    SRC_DIR / "gem_first_word.py",
    Path(__file__).resolve(),
)


def _sha384_file(path: Path) -> str:
    return hashlib.sha384(path.read_bytes()).hexdigest()


def _surface_nonwhite_pixels(surf: cairo.ImageSurface) -> int:
    data = bytes(surf.get_data())
    count = 0
    for i in range(0, len(data), 4):
        b, g, r, a = data[i : i + 4]
        if a > 0 and (r < 250 or g < 250 or b < 250):
            count += 1
    return count


# ---------------------------------------------------------------------------
# Cross-Suite Constitutional, Theme-Neutral CSS, & Hygiene Checks
# ---------------------------------------------------------------------------


def test_constitutional_flags_css_hygiene_and_zero_em_dashes() -> None:
    expected_flags = {
        "advisory_only": True,
        "clinical_action_authorized": False,
        "cure_claim": False,
        "wet_lab_validation_required": True,
        "sentience_claimed": False,
        "zoe_clone_claimed": False,
        "l5_agi_qualified": False,
    }
    for mod in MODULES:
        assert mod.CONSTITUTIONAL_FLAGS == expected_flags

    hex_re = re.compile(r"#[0-9a-fA-F]{3,8}\b")
    for name, css in CSS_CONSTANTS:
        assert "background-color" not in css.lower(), f"{name} CSS must not use background-color"
        assert not hex_re.search(css), f"{name} CSS must have zero hardcoded hexes"
        assert "\u2014" not in css

    for fpath in PILLAR14_FILES:
        text = fpath.read_text(encoding="utf-8")
        assert "\u2014" not in text, f"Literal U+2014 em dash found in {fpath.name}"


# ---------------------------------------------------------------------------
# 1. GEM Desktop Publisher Studio Tests
# ---------------------------------------------------------------------------


def test_desktop_publisher_presets_and_gemstyle_roundtrip(tmp_path: Path) -> None:
    assert set(pub.STYLE_PRESETS.keys()) == {
        "dri_brochure_3col",
        "dri_accordion_4panel",
        "nature_single_col_report",
    }
    for pid in pub.STYLE_PRESETS:
        st = pub.get_style_preset(pid)
        out = tmp_path / f"{pid}.gemstyle.json"
        receipt = pub.save_style_sheet(st, out)
        assert len(receipt["sha384"]) == 96
        assert receipt["sha384"] == _sha384_file(out)
        loaded = pub.load_style_sheet(out)
        assert loaded == st

    with pytest.raises(KeyError):
        pub.get_style_preset("nonexistent_preset")


def test_desktop_publisher_import_telemetry_wrap_and_pdf(tmp_path: Path) -> None:
    # DCA import with page break
    dca_src = (
        ".ce GEM Calibration Report\n"
        ".sp\n"
        "First section telemetry session {{session_id}} with sharpness {{metrics.phi4}}.\n"
        ".pa\n"
        "Second page linked column narrative after explicit DCA page break.\n"
    )
    doc_dca = pub.import_plain_text(dca_src, style_preset="dri_brochure_3col")
    assert doc_dca.metadata["import_format"] == "dca"
    assert doc_dca.title == "GEM Calibration Report"
    doc_dca.bind_telemetry({"session_id": "run-042", "metrics": {"phi4": 0.9425}})
    assert "run-042" in doc_dca.body_text
    assert "0.9425" in doc_dca.body_text

    # Markdown import + FigureFrame exclusion (including real embedded ScanBuffer PNG) + 1/2/3/4 column flows
    long_para = " ".join(
        f"Token{i} verifies calibrated accessible volume under bounded deterministic layout."
        for i in range(95)
    )
    md_src = f"# Operational Metacognition Brief\n\n{long_para}\n\n## Second Section\n\n{long_para}"
    md_file = tmp_path / "brief.md"
    md_file.write_text(md_src, encoding="utf-8")
    doc_from_path = pub.import_plain_text(md_file, style_preset="nature_single_col_report")
    assert doc_from_path.columns == 1
    assert doc_from_path.title == "Operational Metacognition Brief"

    doc = pub.import_plain_text(md_src, fmt="markdown", style_preset="dri_accordion_4panel")
    assert doc.columns == 4
    embed_scan = scan.build_gradient_test_scan(24, 16).dither_1bit("bayer4")
    fig = pub.FigureFrame(
        frame_id="fig_graph_1",
        kind="scan",
        caption="SM124 dithered calibration plate",
        page_idx=0,
        x=40.0,
        y=165.0,
        w=175.0,
        h=110.0,
        wrap_padding=8.0,
        png_bytes=embed_scan.to_png(),
    )
    doc.add_figure(fig)

    for cols in (1, 2, 3, 4):
        doc.set_columns(cols)
        pages = pub.layout_document_pages(doc, width=612, height=792)
        assert len(pages) >= 1
        # Verify exclusion rect keeps body lines clear of figure interior on page 0
        ex, ey, ew, eh = fig.exclusion_rect()
        for ln in pages[0].lines:
            if ln.kind == "body" and (ey < ln.y < ey + eh):
                assert not (ex <= ln.x < ex + ew), "Line started inside figure exclusion rect"

    surf = pub.render_page_surface(doc, page_idx=0, width=612, height=792, show_guides=True)
    assert surf.get_width() == 612 and surf.get_height() == 792
    assert _surface_nonwhite_pixels(surf) > 500

    pdf_path = tmp_path / "brochure.pdf"
    digest = pub.export_pdf(doc, pdf_path)
    assert len(digest) == 96
    assert pdf_path.read_bytes().startswith(b"%PDF-")
    assert digest == _sha384_file(pdf_path)

    # JSON & PNG export roundtrip
    json_path = tmp_path / "brochure.json"
    j_rec = pub.save_publisher_json(doc, json_path)
    assert j_rec["sha384"] == _sha384_file(json_path)
    reloaded = pub.load_publisher_json(json_path)
    assert reloaded.title == doc.title
    assert len(reloaded.figures) == 1

    png_path = tmp_path / "page0.png"
    p_rec = pub.export_page_png(doc, png_path, page_idx=0, width=400, height=520)
    assert png_path.read_bytes().startswith(b"\x89PNG\r\n\x1a\n")
    assert p_rec["sha384"] == _sha384_file(png_path)


# ---------------------------------------------------------------------------
# 2. GEM Artline Vector Effects Engine Tests
# ---------------------------------------------------------------------------


def test_artline_warps_halbwachs_separations_and_exports(tmp_path: Path) -> None:
    # Verify all 5 warp modes produce distinct transforms and render cleanly
    rendered_hashes: set[str] = set()
    for mode in artline.VALID_WARP_MODES:
        tw = artline.TextWarpSpec(
            text="GEM ARTLINE",
            mode=mode,
            x=60.0,
            y=130.0,
            font_family="serif",
            font_size=22.0,
        )
        tfs = tw.compute_glyph_transforms()
        assert len(tfs) == len("GEM ARTLINE")
        scene = artline.ArtlineScene(title=f"Warp {mode}", width=360, height=220, warps=[tw])
        surf = artline.render_separation_plate(scene, "composite")
        assert _surface_nonwhite_pixels(surf) > 50
        rendered_hashes.add(hashlib.sha384(bytes(surf.get_data())).hexdigest())
    assert len(rendered_hashes) == 5

    with pytest.raises(ValueError):
        artline.TextWarpSpec(text="Bad", mode="spiral")

    # Halbwachs Monochrome Technical Diagram Mode
    hal = artline.build_halbwachs_wrapper_scene(
        "Synchronous Safety Wrapper", "Kernel P", "Observer B"
    )
    assert hal.monochrome_halbwachs is True
    assert hal.background_rgba == artline.HALBWACHS_PAPER_RGBA
    assert hal.metadata["ink_hex"] == "#111111"
    assert hal.metadata["stroke_pt"] == 1.0
    wrapper_path = next(p for p in hal.paths if p.path_id == "wrapper_p_prime")
    assert len(wrapper_path.dash_pattern) == 2
    assert any(p.path_id == "state_s0" for p in hal.paths)
    assert any("INPUT?" in w.text and "OUTPUT!" in w.text for w in hal.warps)

    # .gemart.json save/load roundtrip + quadratic Bezier + telemetry binding
    q_path = artline.BezierPath(
        path_id="quad_curve",
        segments=[("M", (20.0, 20.0)), ("Q", (110.0, 90.0, 200.0, 20.0))],
        stroke_rgba=artline.HALBWACHS_INK_RGBA,
        stroke_width=1.0,
    )
    hal.paths.append(q_path)
    hal.warps.append(artline.TextWarpSpec(text="run={{session_id}}", x=44.0, y=350.0, font_size=10.0))
    hal.bind_telemetry({"session_id": "art-77"})
    assert hal.warps[-1].text == "run=art-77"
    assert "Q 110.00 90.00 200.00 20.00" in q_path.to_svg_d()

    art_path = tmp_path / "halbwachs.gemart.json"
    save_rec = artline.save_artline_scene(hal, art_path)
    assert save_rec["sha384"] == _sha384_file(art_path)
    loaded_hal = artline.load_artline_scene(art_path)
    assert loaded_hal.title == hal.title
    assert len(loaded_hal.paths) == len(hal.paths)
    assert len(loaded_hal.warps) == len(hal.warps)

    # SVG & PDF export with SHA-384 receipts
    svg_path = tmp_path / "halbwachs.svg"
    svg_rec = artline.export_svg(hal, svg_path)
    svg_text = svg_path.read_text(encoding="utf-8")
    assert "<svg " in svg_text and "stroke-dasharray=" in svg_text and "INPUT?" in svg_text
    assert svg_rec["sha384"] == _sha384_file(svg_path)

    pdf_path = tmp_path / "halbwachs.pdf"
    pdf_rec = artline.export_pdf(hal, pdf_path)
    assert pdf_path.read_bytes().startswith(b"%PDF-")
    assert pdf_rec["sha384"] == _sha384_file(pdf_path)

    # Color separation preview across all 7 plates
    color_scene = artline.ArtlineScene(
        title="Color Separation Test",
        width=320,
        height=200,
        paths=[
            artline.BezierPath.from_rect("c_box", 20, 20, 60, 60, fill_rgba=(0.0, 0.9, 1.0, 1.0), stroke_rgba=None),
            artline.BezierPath.from_rect("m_box", 90, 20, 60, 60, fill_rgba=(1.0, 0.0, 0.7, 1.0), stroke_rgba=None),
            artline.BezierPath.from_rect("y_box", 160, 20, 60, 60, fill_rgba=(1.0, 0.95, 0.0, 1.0), stroke_rgba=None),
            artline.BezierPath.from_rect("k_box", 230, 20, 60, 60, fill_rgba=(0.05, 0.05, 0.05, 1.0), stroke_rgba=None),
            artline.BezierPath.from_circle(
                "blue_spot", 90, 140, 30, fill_rgba=(0.114, 0.306, 0.847, 1.0), stroke_rgba=None, spot_channel="spot_blue"
            ),
            artline.BezierPath.from_circle(
                "pink_spot", 210, 140, 30, fill_rgba=(0.925, 0.282, 0.600, 1.0), stroke_rgba=None, spot_channel="spot_pink"
            ),
        ],
    )
    plate_digests: dict[str, str] = {}
    for plate in artline.VALID_SEPARATION_PLATES:
        psurf = artline.render_separation_plate(color_scene, plate)
        assert _surface_nonwhite_pixels(psurf) > 100
        plate_digests[plate] = hashlib.sha384(bytes(psurf.get_data())).hexdigest()
    assert len(set(plate_digests.values())) == len(artline.VALID_SEPARATION_PLATES)


# ---------------------------------------------------------------------------
# 3. GEM Draw Plus Tests
# ---------------------------------------------------------------------------


def test_draw_plus_primitives_symbols_snap_zoom_and_exports(tmp_path: Path) -> None:
    assert draw.snap_point(23.2, 41.9, 16) == (16, 48)
    assert set(draw.DRAW_SYMBOL_LIBRARY.keys()) == {
        "sisters_hex",
        "bicameral_chamber",
        "c99_ring",
        "kvm_enclave",
        "drnet_node",
    }

    doc = draw.DrawDocument(title="Pillar 14 Architecture", width=800, height=540, grid_px=16)

    # Exercise all 8 primitive types
    for idx, kind in enumerate(draw.VALID_SHAPE_KINDS):
        sh = draw.DrawShape(
            shape_id=f"prim_{kind}",
            kind=kind,
            x=21.0 + idx * 70.0,
            y=19.0,
            w=54.0,
            h=36.0,
            layer=idx % 3,
            label=kind,
            points=[(20.0 + idx * 70.0, 20.0), (50.0 + idx * 70.0, 48.0), (74.0 + idx * 70.0, 28.0)],
        )
        added = doc.add_shape(sh)
        assert added.x % 16 == 0 and added.y % 16 == 0

    # Duplicate & Rotate
    dup = doc.duplicate_shape("prim_rect", dx=32.0, dy=32.0)
    assert dup.shape_id != "prim_rect"
    assert dup.x == doc._find_shape("prim_rect").x + 32.0
    doc.rotate_shape(dup.shape_id, 45.0)
    assert dup.rotation_deg == pytest.approx(45.0)
    doc.rotate_shape(dup.shape_id, 330.0)
    assert dup.rotation_deg == pytest.approx(15.0)

    # Zoom bounds clamping (50..800, GEM Draw Plus Full..8x)
    assert doc.set_zoom(10) == 50
    assert doc.set_zoom(999) == 800
    assert doc.set_zoom(150) == 150

    # Instantiate every symbol in DRAW_SYMBOL_LIBRARY
    for idx, sym_name in enumerate(draw.DRAW_SYMBOL_LIBRARY):
        created = doc.insert_symbol(sym_name, x=32.0 + idx * 140.0, y=180.0, scale=0.75)
        assert len(created) >= 3

    doc.bind_telemetry({"session_id": "draw-001", "events": 24})

    # Render Cairo surface at 150% zoom
    surf = draw.render_draw_surface(doc, show_grid=True)
    assert surf.get_width() == int(round(doc.width * 1.5))
    assert surf.get_height() == int(round(doc.height * 1.5))
    assert _surface_nonwhite_pixels(surf) > 500

    # SVG / PDF / JSON exports
    svg_path = tmp_path / "arch.svg"
    svg_rec = draw.export_svg(doc, svg_path)
    assert "<svg " in svg_path.read_text(encoding="utf-8")
    assert svg_rec["sha384"] == _sha384_file(svg_path)

    pdf_path = tmp_path / "arch.pdf"
    pdf_rec = draw.export_pdf(doc, pdf_path)
    assert pdf_path.read_bytes().startswith(b"%PDF-")
    assert pdf_rec["sha384"] == _sha384_file(pdf_path)

    json_path = tmp_path / "arch.gemdraw.json"
    j_rec = doc.save(json_path)
    assert j_rec["sha384"] == _sha384_file(json_path)
    reloaded = draw.DrawDocument.load(json_path)
    assert len(reloaded.shapes) == len(doc.shapes)


# ---------------------------------------------------------------------------
# 4. GEM Scan Workshop Tests
# ---------------------------------------------------------------------------


def test_scan_buffer_transforms_dither_magnifier_and_provenance(tmp_path: Path) -> None:
    buf = scan.build_gradient_test_scan(24, 16)
    buf.set_pixel(3, 5, (12, 34, 56, 255))
    assert buf.get_pixel(3, 5) == (12, 34, 56, 255)

    # Lossless PNG roundtrip
    png_bytes = buf.to_png()
    assert png_bytes.startswith(b"\x89PNG\r\n\x1a\n")
    buf2 = scan.ScanBuffer.from_png(png_bytes)
    assert buf2.width == 24 and buf2.height == 16
    assert buf2.pixels == buf.pixels

    # Crop
    cropped = buf.crop(2, 4, 8, 6)
    assert cropped.width == 8 and cropped.height == 6
    assert cropped.get_pixel(1, 1) == (12, 34, 56, 255)

    # Rotate 90 x 4 == identity; Rotate 90 x 1 swaps w/h
    rot1 = buf.rotate_90(1)
    assert rot1.width == 16 and rot1.height == 24
    rot4 = buf.rotate_90(4)
    assert rot4.pixels == buf.pixels

    # Flip horizontal / vertical involutions + grayscale + Cairo surface
    fh = buf.flip_horizontal()
    assert fh.get_pixel(24 - 1 - 3, 5) == (12, 34, 56, 255)
    assert fh.flip_horizontal().pixels == buf.pixels
    fv = buf.flip_vertical()
    assert fv.get_pixel(3, 16 - 1 - 5) == (12, 34, 56, 255)
    assert fv.flip_vertical().pixels == buf.pixels
    gray = buf.to_grayscale()
    assert gray.mode == "GRAY"
    gr, gg, gb, _ga = gray.get_pixel(3, 5)
    assert gr == gg == gb
    csurf = buf.to_cairo_surface()
    assert csurf.get_width() == 24 and csurf.get_height() == 16

    # Atari SM124 1-bit dithering across all 3 methods
    dither_outputs: dict[str, bytes] = {}
    for method in scan.VALID_DITHER_METHODS:
        d1 = buf.dither_1bit(method=method)
        assert d1.mode == "1BIT"
        assert d1.metadata["dither_method"] == method
        assert d1.metadata["bit_depth"] == 1
        vals = {d1.get_pixel(x, y) for y in range(d1.height) for x in range(d1.width)}
        assert vals.issubset({(0, 0, 0, 255), (255, 255, 255, 255)})
        assert len(vals) == 2
        dither_outputs[method] = bytes(d1.pixels)
    assert len(set(dither_outputs.values())) == 3

    # Magnifier Cairo surface
    mag = scan.render_magnifier_surface(buf, 3, 5, zoom=12)
    assert mag.get_width() >= 288 and mag.get_height() >= 288
    assert _surface_nonwhite_pixels(mag) > 500

    # PNG + .sha384.json constitutional provenance sidecar
    out_png = tmp_path / "sm124_capture.png"
    prov = scan.export_png_with_provenance(
        buf.dither_1bit("bayer4"), out_png, telemetry={"session_id": "scan-99"}
    )
    sidecar = Path(prov["sidecar_path"])
    assert sidecar.name.endswith(".sha384.json")
    assert out_png.is_file() and sidecar.is_file()
    assert prov["sha384"] == _sha384_file(out_png)
    sidecar_json = json.loads(sidecar.read_text(encoding="utf-8"))
    assert sidecar_json["sha384"] == prov["sha384"]
    assert sidecar_json["constitutional_flags"] == scan.CONSTITUTIONAL_FLAGS


# ---------------------------------------------------------------------------
# 5. GEM 1st Word Plus + MiniPaint Tests
# ---------------------------------------------------------------------------


class _MockAccessManagerRecord:
    """Duck-typed AccessManagerStore record compatible with `mail_merge_records`."""

    def __init__(self, fields: dict[str, object]) -> None:
        self.fields = fields


def test_first_word_4_windows_diff_mail_merge_lint_and_minipaint(tmp_path: Path) -> None:
    ws = fw.FirstWordWorkspace()
    w1 = ws.open_window(
        "Draft_A.md",
        "Line 1: Calibrated probe\nLine 2: {{graph:models_accuracy}}\nLine 3: {{scan:sm124_01}}\n",
    )
    w2 = ws.open_window(
        "Draft_B.md",
        "Line 1: Calibrated probe\nLine 2: {{draw:sisters_hex}}\nLine 3: {{scan:sm124_01}}\nLine 4: Added note\n",
    )
    ws.open_window("Draft_C.md", "Window 3")
    ws.open_window("Draft_D.md", "Window 4")
    assert len(ws.windows) == fw.MAX_WINDOWS == 4

    # 5th window strictly rejected
    with pytest.raises(ValueError):
        ws.open_window("Draft_E.md", "Overflow")

    # Embedded figure tag extraction
    figs = w1.embedded_figures()
    assert [(f["kind"], f["ref"]) for f in figs] == [
        ("graph", "models_accuracy"),
        ("scan", "sm124_01"),
    ]

    # Split-diff comparison
    diff = ws.diff_windows(w1, w2)
    assert diff["identical"] is False
    assert diff["counts"]["equal"] == 2
    assert diff["counts"]["replaced"] == 1
    assert diff["counts"]["added"] == 1
    assert len(diff["left_sha384"]) == 96 and len(diff["right_sha384"]) == 96

    # Access Manager Mail-Merge (plain dicts + AccessManagerStore-style record object)
    tpl = "# Report for {{model_id}}\nSharpness Phi4={{phi4}}\nFigure: {{graph:overview}}\n"
    records = [
        {"model_id": "gemma4-e4b", "phi4": "0.94"},
        _MockAccessManagerRecord({"model_id": "qwen3-4b", "phi4": "0.91"}),
    ]
    merge_dir = tmp_path / "merged"
    bundle = fw.mail_merge_records(tpl, records, out_dir=merge_dir, filename_field="model_id")
    assert bundle["count"] == 2
    assert len(bundle["bundle_sha384"]) == 96
    assert "Sharpness Phi4=0.94" in bundle["documents"][0]["text"]
    assert "{{graph:overview}}" in bundle["documents"][0]["text"]
    assert (merge_dir / "gemma4-e4b.md").is_file()
    assert (merge_dir / "qwen3-4b.md").is_file()
    assert Path(bundle["receipt_path"]).is_file()

    # 0-Token Craft & Frontier-Lab Hygiene Linter
    clean_rep = fw.lint_document_text(
        "The verifier logs Overconfident Error metrics and Selective Abstention rates."
    )
    assert clean_rep.clean is True
    assert clean_rep["violation_count"] == 0

    bad_text = (
        f"Line1: Watch for Phantom Bluff and Bluffing{_em()}here.\n"
        "Line2: The Safety Stop ran in GEM Dashboard during Flip Autopsy Shootout.\n"
        "Line3: A revolutionary, game-changing, groundbreaking, seamlessly built tool.\n"
    )
    rep = fw.lint_document_text(bad_text)
    assert rep.clean is False
    assert rep.em_dash_count == 1
    assert rep.slang_count == 6
    assert rep.hype_count == 4
    assert rep.violation_count == 11
    for finding in rep.findings:
        assert finding.line >= 1 and finding.column >= 1
        assert len(finding.suggestion) > 0

    # MiniPaintCanvas (32x32 and 64x64): draw_line, flood_fill, clear, Cairo, PNG
    mp = fw.MiniPaintCanvas(size=32)
    border = (17, 17, 17, 255)
    fill_col = (29, 78, 216, 255)
    # Draw closed 8x8 box from (4,4) to (11,11)
    mp.draw_line(4, 4, 11, 4, border)
    mp.draw_line(11, 4, 11, 11, border)
    mp.draw_line(11, 11, 4, 11, border)
    mp.draw_line(4, 11, 4, 4, border)
    filled = mp.flood_fill(6, 6, fill_col)
    assert filled == 36  # interior 6x6 region strictly contained
    assert mp.get_pixel(6, 6) == fill_col
    assert mp.get_pixel(1, 1) == (255, 255, 255, 255)

    surf = mp.to_cairo_surface(scale=4)
    assert surf.get_width() == 128 and surf.get_height() == 128
    mp_png = tmp_path / "sketch.png"
    raw_png = mp.to_png(mp_png)
    assert raw_png.startswith(b"\x89PNG\r\n\x1a\n")
    assert mp.sha384() == _sha384_file(mp_png)

    mp.clear()
    assert mp.get_pixel(6, 6) == (255, 255, 255, 255)

    mp64 = fw.MiniPaintCanvas(size=64)
    assert mp64.width == 64 and mp64.height == 64
    with pytest.raises(ValueError):
        fw.MiniPaintCanvas(size=48)

    # Document PDF, Markdown, workspace JSON, & telemetry binding preserving figure tags
    w1.text += "Session={{session_id}}\n"
    w1.bind_telemetry({"session_id": "fw-09"})
    assert "Session=fw-09" in w1.text
    assert "{{graph:models_accuracy}}" in w1.text
    ws_rec = ws.export_workspace_json(tmp_path / "workspace.json")
    assert ws_rec["sha384"] == _sha384_file(Path(ws_rec["path"]))
    pdf_rec = fw.export_document_pdf(w1, tmp_path / "draft_a.pdf")
    assert Path(pdf_rec["path"]).read_bytes().startswith(b"%PDF-")
    assert pdf_rec["sha384"] == _sha384_file(Path(pdf_rec["path"]))
    md_rec = fw.export_document_markdown(w1, tmp_path / "draft_a.md")
    assert md_rec["sha384"] == _sha384_file(Path(md_rec["path"]))


def _em() -> str:
    return "\u2014"


# ---------------------------------------------------------------------------
# Optional Live GTK3 Studio View Instantiation Smoke Test
# ---------------------------------------------------------------------------


def test_gtk3_studio_views_instantiate_when_display_available() -> None:
    if not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
        pytest.skip("No graphical display available for GTK3 widget smoke test")
    try:
        import gi

        gi.require_version("Gtk", "3.0")
        from gi.repository import Gtk
    except Exception:
        pytest.skip("GTK3 bindings not available")
    ok, _ = Gtk.init_check([])
    if not ok:
        pytest.skip("GTK3 display initialization failed in headless shell")

    v_pub = pub.GemDesktopPublisherView()
    v_art = artline.GemArtlineStudioView()
    v_draw = draw.GemDrawStudioView()
    v_scan = scan.GemScanStudioView()
    v_fw = fw.GemFirstWordView()
    for view in (v_pub, v_art, v_draw, v_scan, v_fw):
        assert view.widget is not None

    # Validate all 5 theme-neutral CSS payloads parse cleanly in GTK3 CssProvider
    for name, css in CSS_CONSTANTS:
        provider = Gtk.CssProvider()
        parse_errors: list[str] = []
        provider.connect("parsing-error", lambda _p, _sec, err: parse_errors.append(str(err)))
        provider.load_from_data(css.encode("utf-8"))
        assert parse_errors == [], f"CSS parse errors in {name}: {parse_errors}"

    # Exercise live interactive studio methods without crashing
    v_pub.set_telemetry({"session_id": "gtk-001"})
    v_pub.step_page(1)
    v_art.load_halbwachs_preset("Live Guard", "P", "B")
    v_draw.insert_symbol("sisters_hex")
    v_draw.rotate_selected(15.0)
    v_draw.duplicate_selected()
    v_scan.crop_center_75()
    v_scan.rotate_cw()
    v_scan.flip_h()
    v_scan.flip_v()
    v_scan.apply_selected_dither()
    v_fw.add_window("Second.md", "Second window text")
    assert len(v_fw.workspace().windows) == 2
