"""Comprehensive Tier-3 Test Suite for Track 4 GEM Books Studios.

Covers every deliverable and live-bug regression across:
  1. `caustic.gem_artline_studio`   (Artline 2.0: Autotracer, Combine Algebra, Layers, Fountains, UCR Halftones, .TLS)
  2. `caustic.gem_desktop_publisher` (GEM DTP R2: Bug #5 fix, .STL styles, Inline Spans, TextFrames, Polygon Runaround, Master Pages, 8-Lang Hyphenation, Pair Kerning)
  3. `caustic.gem_draw_studio`      (GEM Draw Plus & DR Draw: Bug #6 fix, Nested Grouping, 6-Way Align, Distribute, Flip, Z-Order, Drop Shadow/Ends, Dual-Window Copy, Panner, 12 Vector Stroke Fonts)
  4. `caustic.gem_graph_gallery`    (GEM Graph & DR Graph: .WKS/.DIF/.PRN + None gaps, .SYM/.GEM ISOTYPE loader, GemMapEditor, 4-Up Multi-Graph Composer, Deviation-from-Baseline Bar)
  5. `caustic.gem_wordchart_studio` (GEM WordChart: Color-0 .GEM Border Locator, Draggable Zone Markers, 3/4-Col & Free-Form Templates, .WCH Binary/JSON + use_template_from)
"""
from __future__ import annotations

import hashlib
import json
import math
import os
from pathlib import Path

import cairo
import pytest

from caustic import (
    gem_artline_studio as artline,
    gem_desktop_publisher as pub,
    gem_draw_studio as draw,
    gem_graph_gallery as graph,
    gem_scan_studio as scan,
    gem_wordchart_studio as wc,
)
from caustic.gem_formats.metafile import write_gem


SRC_DIR = Path(__file__).resolve().parents[1] / "src" / "caustic"
OWNED_FILES = (
    SRC_DIR / "gem_artline_studio.py",
    SRC_DIR / "gem_desktop_publisher.py",
    SRC_DIR / "gem_draw_studio.py",
    SRC_DIR / "gem_graph_gallery.py",
    SRC_DIR / "gem_wordchart_studio.py",
    Path(__file__).resolve(),
)


def _pixel_digest(surf: cairo.ImageSurface) -> str:
    surf.flush()
    return hashlib.sha384(bytes(surf.get_data())).hexdigest()


def _pixel_rgba(surf: cairo.ImageSurface, x: int, y: int) -> tuple[int, int, int, int]:
    surf.flush()
    data = bytes(surf.get_data())
    off = y * surf.get_stride() + x * 4
    b, g, r, a = data[off : off + 4]
    return (r, g, b, a)


def _nonwhite_count(surf: cairo.ImageSurface) -> int:
    surf.flush()
    data = bytes(surf.get_data())
    cnt = 0
    for i in range(0, len(data), 4):
        b, g, r, a = data[i : i + 4]
        if a > 0 and (r < 250 or g < 250 or b < 250):
            cnt += 1
    return cnt


# ---------------------------------------------------------------------------
# 0. Constitutional Invariants & Zero Em-Dash Hygiene Audit
# ---------------------------------------------------------------------------


def test_track4_zero_em_dashes_and_constitutional_invariants() -> None:
    expected = {
        "advisory_only": True,
        "clinical_action_authorized": False,
        "cure_claim": False,
        "wet_lab_validation_required": True,
        "sentience_claimed": False,
        "zoe_clone_claimed": False,
        "l5_agi_qualified": False,
    }
    for mod in (artline, pub, draw):
        assert mod.CONSTITUTIONAL_FLAGS == expected

    for fpath in OWNED_FILES:
        text = fpath.read_text(encoding="utf-8")
        assert "\u2014" not in text, f"Forbidden U+2014 em dash found in {fpath.name}"


# ---------------------------------------------------------------------------
# 1. Artline 2.0 Studio Tests
# ---------------------------------------------------------------------------


def test_artline_autotracer_winding_gap_bridge_grayscale_and_scan_buffer(tmp_path: Path) -> None:
    # 1a. Hollow donut raster (24x24) -> verifies CW outer + CCW inner hole winding & cubic Schneider fit
    donut = [[255] * 24 for _ in range(24)]
    for y in range(3, 21):
        for x in range(3, 21):
            if not (8 <= x < 16 and 8 <= y < 16):
                donut[y][x] = 16
    traced = artline.autotrace_raster_to_beziers(donut, mode="line_art", threshold=128, precision=85.0)
    assert len(traced) == 2
    labels = {p.label for p in traced}
    assert "autotrace:CW" in labels and "autotrace:CCW" in labels
    for bp in traced:
        assert any(cmd == "C" for cmd, _ in bp.segments)
        assert bp.closed is True

    # 1b. Morphological close (`gap_size`) bridges a 2px vertical pit between two dark bars
    split_bars = [[255] * 24 for _ in range(16)]
    for y in range(4, 12):
        for x in range(3, 11):
            split_bars[y][x] = 10
        for x in range(13, 21):  # 2px gap at x=11, 12
            split_bars[y][x] = 10
    p_gap0 = artline.autotrace_raster_to_beziers(split_bars, mode="line_art", gap_size=0, precision=80.0)
    p_gap2 = artline.autotrace_raster_to_beziers(split_bars, mode="line_art", gap_size=2, precision=80.0)
    assert len(p_gap0) == 2
    assert len(p_gap2) == 1

    # 1c. Precision dial (20% vs 95%) on a circular raster
    circle_grid = [[255] * 32 for _ in range(32)]
    for y in range(32):
        for x in range(32):
            if (x - 16) ** 2 + (y - 16) ** 2 <= 11 ** 2:
                circle_grid[y][x] = 20
    coarse = artline.autotrace_raster_to_beziers(circle_grid, precision=10.0)
    fine = artline.autotrace_raster_to_beziers(circle_grid, precision=98.0)
    assert len(coarse) == 1 and len(fine) == 1
    assert len(fine[0].segments) >= len(coarse[0].segments)

    # 1d. Grayscale posterization (1/4/16/64 levels)
    grad = [[int(x * 255 / 23) for x in range(24)] for _ in range(12)]
    for lv in (1, 4, 16, 64):
        g_paths = artline.autotrace_raster_to_beziers(grad, mode="grayscale", levels=lv, precision=70.0)
        assert len(g_paths) >= 1
    with pytest.raises(ValueError):
        artline.autotrace_raster_to_beziers(grad, mode="grayscale", levels=5)

    # 1e. Direct connection to gem_scan_studio.ScanBuffer + raster_underlay roundtrip
    sbuf = scan.ScanBuffer.blank(20, 20, (255, 255, 255, 255))
    for y in range(4, 16):
        for x in range(4, 16):
            sbuf.set_pixel(x, y, (12, 12, 12, 255))
    scene = artline.ArtlineScene(title="Scan Autotrace", width=200, height=200)
    sb_paths = artline.autotrace_scan_buffer(sbuf, scene=scene, scale_x=8.0, scale_y=8.0, attach_underlay=True)
    assert len(sb_paths) == 1
    assert scene.raster_underlay is not None
    assert scene.raster_underlay["width"] == 20 and scene.raster_underlay["traced_paths"] == 1
    out_json = tmp_path / "traced.gemart.json"
    scene.save(out_json)
    reloaded = artline.ArtlineScene.load(out_json)
    assert reloaded.raster_underlay is not None
    assert reloaded.raster_underlay["source_sha384"] == scene.raster_underlay["source_sha384"]


def test_artline_combine_algebra_blend_mask_compound_pathtext_plane_and_skew(tmp_path: Path) -> None:
    # 2a. Blend paths: unequal segment counts (3-line triangle -> 4-cubic circle) + RGBA morph + anti-corkscrew reverse
    tri = artline.BezierPath.from_polyline(
        "tri", [(20.0, 120.0), (80.0, 20.0), (140.0, 120.0)],
        closed=True, stroke_rgba=(0.0, 0.0, 1.0, 1.0), fill_rgba=(0.1, 0.3, 0.9, 1.0), stroke_width=1.0,
    )
    circ = artline.BezierPath.from_circle(
        "circ", 320.0, 80.0, 45.0,
        stroke_rgba=(1.0, 0.0, 0.5, 1.0), fill_rgba=(0.9, 0.2, 0.6, 1.0), stroke_width=3.0,
    )
    fwd = artline.blend_paths(tri, circ, steps=5, reverse=False)
    rev = artline.blend_paths(tri, circ, steps=5, reverse=True)
    assert len(fwd) == 5 and len(rev) == 5
    # Middle step interpolates stroke width & RGBA cleanly
    assert fwd[2].stroke_width == pytest.approx(2.0, abs=1e-6)
    assert fwd[2].fill_rgba is not None and 0.45 < fwd[2].fill_rgba[0] < 0.55
    # Reverse flag changes control-point ordering (anti-corkscrew toggle)
    assert fwd[2].segments != rev[2].segments
    with pytest.raises(ValueError):
        artline.blend_paths(tri, circ, steps=0)
    with pytest.raises(ValueError):
        artline.blend_paths(tri, circ, steps=100)

    # 2b. MaskGroup (PyCairo cr.clip + SVG <clipPath>)
    clip_box = artline.BezierPath.from_rect("mask_win", 60.0, 60.0, 80.0, 80.0, stroke_rgba=(0.1, 0.1, 0.1, 1.0))
    big_fill = artline.BezierPath.from_rect("big_blue", 10.0, 10.0, 200.0, 200.0, fill_rgba=(0.1, 0.3, 0.85, 1.0), stroke_rgba=None)
    mg = artline.MaskGroup("mg1", clip_path=clip_box, targets=[big_fill], draw_mask_border=True)
    mask_scene = artline.ArtlineScene(title="Mask Test", width=240, height=240, mask_groups=[mg])
    msurf = artline.render_separation_plate(mask_scene, "composite")
    # Inside mask (100, 100) is blue; outside mask (25, 25) stays white paper!
    in_r, in_g, in_b, _ = _pixel_rgba(msurf, 100, 100)
    out_r, out_g, out_b, _ = _pixel_rgba(msurf, 25, 25)
    assert in_b > 180 and in_r < 80
    assert (out_r, out_g, out_b) == (255, 255, 255)
    svg_mask = tmp_path / "mask.svg"
    artline.export_svg(mask_scene, svg_mask)
    svg_mask_txt = svg_mask.read_text(encoding="utf-8")
    assert "<clipPath id=\"clip_mg1\">" in svg_mask_txt
    assert 'clip-path="url(#clip_mg1)"' in svg_mask_txt

    # 2c. CompoundPath (FILL_RULE_EVEN_ODD hollow cutout + SVG fill-rule="evenodd")
    outer_sq = artline.BezierPath.from_rect("outer", 40.0, 40.0, 120.0, 120.0)
    inner_sq = artline.BezierPath.from_rect("inner", 75.0, 75.0, 50.0, 50.0)
    cp = artline.CompoundPath("hollow_o", subpaths=[outer_sq, inner_sq], fill_rule="evenodd", fill_rgba=(0.07, 0.07, 0.07, 1.0), stroke_rgba=None)
    cp_scene = artline.ArtlineScene(title="Compound Test", width=200, height=200, compound_paths=[cp])
    csurf = artline.render_separation_plate(cp_scene, "composite")
    # Ring pixel (55, 100) is dark ink; hollow center (100, 100) is white!
    ring_rgb = _pixel_rgba(csurf, 55, 100)[:3]
    hole_rgb = _pixel_rgba(csurf, 100, 100)[:3]
    assert max(ring_rgb) < 40
    assert hole_rgb == (255, 255, 255)
    svg_cp = tmp_path / "compound.svg"
    artline.export_svg(cp_scene, svg_cp)
    assert 'fill-rule="evenodd"' in svg_cp.read_text(encoding="utf-8")

    # 2d. attach_text_to_path (arc-length parameterized, all 3 fit_modes, rotate_glyphs)
    wave_curve = artline.BezierPath.from_cubic("wave", 20.0, 120.0, 120.0, 20.0, 240.0, 220.0, 340.0, 120.0)
    pt_none = artline.attach_text_to_path("NUCLIDE", wave_curve, fit_mode="none", show_path=True, rotate_glyphs=True)
    pt_sp = artline.attach_text_to_path("NUCLIDE", wave_curve, fit_mode="spacing", show_path=False, rotate_glyphs=True)
    pt_sz = artline.attach_text_to_path("NUCLIDE", wave_curve, fit_mode="size", show_path=True, rotate_glyphs=False)
    assert pt_none.path_length > 320.0
    assert len(pt_none.glyph_transforms) == 7
    assert any(abs(float(g["rot_rad"])) > 0.1 for g in pt_none.glyph_transforms)
    assert all(float(g["rot_rad"]) == 0.0 for g in pt_sz.glyph_transforms)
    assert pt_sz.effective_font_size > pt_none.effective_font_size
    assert float(pt_sp.glyph_transforms[-1]["s"]) == pytest.approx(pt_sp.path_length, abs=1e-4)
    pt_scene = artline.ArtlineScene(title="PathText", width=380, height=240, path_texts=[pt_none])
    assert _nonwhite_count(artline.render_separation_plate(pt_scene)) > 150

    # 2e. Plane Tool (`edit_bezier_node`) all 8 actions + `rolling_pin_skew`
    base_line = artline.BezierPath.from_polyline("poly", [(10.0, 10.0), (110.0, 10.0), (110.0, 110.0)])
    p_added = artline.edit_bezier_node(base_line, "add", 1, t=0.5)
    assert isinstance(p_added, artline.BezierPath) and len(p_added.segments) == 4
    p_del = artline.edit_bezier_node(p_added, "delete", 1)
    assert isinstance(p_del, artline.BezierPath) and len(p_del.segments) == 3
    p_curve = artline.edit_bezier_node(base_line, "to_curve", 1)
    assert isinstance(p_curve, artline.BezierPath) and p_curve.segments[1][0] == "C"
    p_sym = artline.edit_bezier_node(p_curve, "tangent_symmetric", 1, handle_out=(130.0, 30.0))
    assert isinstance(p_sym, artline.BezierPath)
    # Incoming handle should be exact reflection of handle_out across anchor (110, 10) -> (90, -10)
    c_in = p_sym.segments[1][1]
    assert (c_in[2], c_in[3]) == pytest.approx((90.0, -10.0), abs=1e-5)
    p_brk = artline.edit_bezier_node(p_sym, "broken", 1, handle_in=(95.0, 45.0), handle_out=(140.0, -5.0))
    assert isinstance(p_brk, artline.BezierPath)
    assert (p_brk.segments[1][1][2], p_brk.segments[1][1][3]) == pytest.approx((95.0, 45.0))
    assert (p_brk.segments[2][1][0], p_brk.segments[2][1][1]) == pytest.approx((140.0, -5.0))
    p_back_line = artline.edit_bezier_node(p_brk, "to_line", 1)
    assert isinstance(p_back_line, artline.BezierPath) and p_back_line.segments[1][0] == "L"
    left_p, right_p = artline.edit_bezier_node(base_line, "split", 1)
    assert isinstance(left_p, artline.BezierPath) and isinstance(right_p, artline.BezierPath)
    rejoined = artline.edit_bezier_node(left_p, "join", 0, other_path=right_p)
    assert isinstance(rejoined, artline.BezierPath) and len(rejoined.segments) == 3

    # Rolling pin non-affine corner/midpoint skew
    sq = artline.BezierPath.from_rect("sq", 50.0, 50.0, 100.0, 100.0)
    skewed = artline.rolling_pin_skew(sq, dx_top=24.0, dy_right=-15.0, corner_offsets={"tr": (10.0, -10.0)})
    assert skewed.segments[0][1] == pytest.approx((74.0, 50.0))
    assert skewed.segments[1][1] == pytest.approx((184.0, 25.0))
    assert skewed.segments[3][1] == pytest.approx((50.0, 150.0))


def test_artline_layers_fountains_ucr_halftones_and_tls_macros(tmp_path: Path) -> None:
    # 3a. Unlimited Layer Manager + render_layer_slide()
    bg_p = artline.BezierPath.from_rect("bg_rect", 10.0, 10.0, 220.0, 140.0, fill_rgba=(0.90, 0.94, 1.0, 1.0))
    s1_p = artline.BezierPath.from_circle("s1_circ", 80.0, 80.0, 35.0, fill_rgba=(0.11, 0.30, 0.85, 1.0))
    s2_p = artline.BezierPath.from_rect("s2_box", 140.0, 50.0, 60.0, 60.0, fill_rgba=(0.92, 0.28, 0.60, 1.0))
    ly_bg = artline.ArtlineLayer("bg", "Master Backdrop", visible=True, locked=True, is_background=True, path_ids=["bg_rect"])
    ly_1 = artline.ArtlineLayer("slide1", "Slide 1", visible=True, linked_bg_id="bg", path_ids=["s1_circ"])
    ly_2 = artline.ArtlineLayer("slide2", "Slide 2", visible=False, linked_bg_id="bg", path_ids=["s2_box"])
    lscene = artline.ArtlineScene(title="Layered Deck", width=240, height=160, paths=[bg_p, s1_p, s2_p], layers=[ly_bg, ly_1, ly_2])

    slide1_surf = artline.render_layer_slide(lscene, "slide1")
    slide2_surf = artline.render_layer_slide(lscene, "slide2")
    assert _pixel_digest(slide1_surf) != _pixel_digest(slide2_surf)
    # Slide 1 shows s1_circ (blue at 80,80) and NOT s2_box (170,80 is bg pale blue, not pink)
    assert _pixel_rgba(slide1_surf, 80, 80)[2] > 180
    assert _pixel_rgba(slide2_surf, 170, 80)[0] > 200

    # 3b. FountainFill (linear vs radial, even vs log)
    ff_lin_even = artline.FountainFill("linear", angle_deg=0.0, gradation="even")
    ff_lin_log = artline.FountainFill("linear", angle_deg=0.0, gradation="log")
    ff_rad = artline.FountainFill("radial", gradation="even")
    digs = set()
    for ff in (ff_lin_even, ff_lin_log, ff_rad):
        bp = artline.BezierPath.from_rect("fbox", 20.0, 20.0, 160.0, 120.0, fountain_fill=ff, stroke_rgba=None)
        fsc = artline.ArtlineScene(width=200, height=160, paths=[bp])
        digs.add(_pixel_digest(artline.render_separation_plate(fsc)))
    assert len(digs) == 3
    fsvg = tmp_path / "fountain.svg"
    artline.export_svg(artline.ArtlineScene(width=200, height=160, paths=[artline.BezierPath.from_rect("f1", 10, 10, 100, 100, fountain_fill=ff_rad)]), fsvg)
    assert "<radialGradient" in fsvg.read_text(encoding="utf-8")

    # 3c. UCR-corrected CMYK plates + Procedural PostScript Halftone Screening
    # Reddish-orange (Y under M -> -50% Y) & deep blue (M under C -> -30% M) & rich dark shadow (K boost)
    _c_r, _m_r, y0_red, k0_red = artline.rgb_to_cmyk(1.0, 0.0, 0.0)
    _cu_r, _mu_r, yu_red, ku_red = artline.rgb_to_cmyk_ucr(1.0, 0.0, 0.0)
    assert yu_red == pytest.approx(y0_red * 0.50, abs=1e-6)  # exact -50% Y under M!
    _c_b, m0_blu, _y_b, k0_blu = artline.rgb_to_cmyk(0.0, 0.0, 1.0)
    _cu_b, mu_blu, _yu_b, ku_blu = artline.rgb_to_cmyk_ucr(0.0, 0.0, 1.0)
    assert mu_blu == pytest.approx(m0_blu * 0.70, abs=1e-6)  # exact -30% M under C!
    _c_s, _m_s, _y_s, k0_sh = artline.rgb_to_cmyk(0.25, 0.35, 0.20)
    _cu_s, _mu_s, _yu_s, ku_sh = artline.rgb_to_cmyk_ucr(0.25, 0.35, 0.20)
    assert ku_sh > k0_sh  # Black boost applied on dark neutral/chromatic shadow!
    ht_scene = artline.ArtlineScene(
        title="Halftone Plate", width=220, height=180,
        paths=[artline.BezierPath.from_rect("patch", 40, 40, 140, 100, fill_rgba=(0.35, 0.35, 0.35, 1.0), stroke_rgba=None)],
    )
    ht_dot = artline.render_halftone_plate(ht_scene, "K", lpi=36.0, screen_angle=45.0, spot_function="dot", ucr=True, trim_marks=True)
    ht_line = artline.render_halftone_plate(ht_scene, "K", lpi=36.0, screen_angle=15.0, spot_function="line", ucr=True, trim_marks=True)
    assert _pixel_digest(ht_dot) != _pixel_digest(ht_line)
    ps_src = artline.generate_postscript_halftone(ht_scene, "M", lpi=65.0, screen_angle=75.0, spot_function="dot", ucr=True, trim_marks=True)
    assert "65.00 75.00" in ps_src and "setscreen" in ps_src and "% Trim marks" in ps_src

    # 3d. PixelIcon16 + ContainerMacroTool + GemToolboxSpec (.TLS <= 63)
    ico = artline.PixelIcon16()
    ico.set_pixel(0, 0, True)
    ico.set_pixel(15, 15, True)
    assert ico.get_pixel(0, 0) is True and ico.get_pixel(15, 15) is True and ico.get_pixel(1, 0) is False
    hx = ico.to_hex()
    assert len(hx) == 64
    assert artline.PixelIcon16.from_hex(hx).rows == ico.rows
    assert "<svg " in ico.to_svg() and "<rect " in ico.to_svg()

    macro = artline.ContainerMacroTool(
        tool_id="m_shift_blue",
        name="Shift & Optical Blue",
        icon=ico,
        steps=[
            {"op": "translate", "dx": 20.0, "dy": 10.0},
            {"op": "scale", "sx": 1.5, "sy": 1.5},
            {"op": "set_stroke", "rgba": [0.114, 0.306, 0.847, 1.0], "width": 2.5},
        ],
    )
    in_rect = artline.BezierPath.from_rect("r0", 10.0, 10.0, 40.0, 20.0)
    out_rect = macro.run(in_rect)
    assert isinstance(out_rect, artline.BezierPath)
    assert out_rect.stroke_width == pytest.approx(2.5)
    bx0, by0, bx1, by1 = out_rect.bounding_box()
    assert (bx1 - bx0) == pytest.approx(60.0) and (by1 - by0) == pytest.approx(30.0)

    tb = artline.GemToolboxSpec(name="Studio Macros", tools=[macro])
    tls_path = tmp_path / "studio.tls"
    tls_rec = tb.save_tls(tls_path)
    assert tls_rec["tool_count"] == 1 and len(tls_rec["sha384"]) == 96
    tb_loaded = artline.GemToolboxSpec.load_tls(tls_path)
    assert tb_loaded.get_tool("m_shift_blue").icon.to_hex() == hx

    # Verify strict 63-tool cap on .TLS
    full_tb = artline.GemToolboxSpec(
        name="Max63",
        tools=[artline.ContainerMacroTool(tool_id=f"t{i}", name=f"T{i}") for i in range(63)],
    )
    with pytest.raises(ValueError):
        full_tb.add_tool(artline.ContainerMacroTool(tool_id="t63", name="Overflow"))


# ---------------------------------------------------------------------------
# 2. GEM Desktop Publisher R2 Tests (incl. LIVE BUG #5 Regression)
# ---------------------------------------------------------------------------


def test_desktop_publisher_r2_stl_inline_frames_polygon_master_hyphen_and_kerning(tmp_path: Path) -> None:
    # 2a. Multi-Paragraph .STL Style Sheet Dictionary with inheritance + sorted <=16 tab stops
    base_st = pub.ParagraphStyle(name="BASE", font_family="serif", size_pt=10.0, space_below=6.0)
    tbl_st = pub.ParagraphStyle(
        name="TABLE_ROW",
        parent_style="BASE",
        font_family="mono",
        bold=True,
        text_grid_lock=True,
        tab_stops=[
            pub.TabStop(220.0, "Decimal", decimal_char=","),
            pub.TabStop(110.0, "R"),
            pub.TabStop(160.0, "C"),
        ],
    )
    # Tab stops are auto-sorted by position_pt
    assert [t.position_pt for t in tbl_st.tab_stops] == [110.0, 160.0, 220.0]
    assert tbl_st.tab_stops[2].align == "D" and tbl_st.tab_stops[2].decimal_char == ","
    with pytest.raises(ValueError):
        pub.ParagraphStyle(name="TOO_MANY", tab_stops=[pub.TabStop(i * 10.0) for i in range(17)])

    stl_dict = {"BASE": base_st, "TABLE_ROW": tbl_st}
    stl_path = tmp_path / "house.stl"
    stl_rec = pub.save_stl_dictionary(stl_dict, stl_path)
    assert stl_rec["style_count"] == 2 and len(stl_rec["sha384"]) == 96
    loaded_stl = pub.load_stl_dictionary(stl_path)
    resolved = pub.resolve_paragraph_style(loaded_stl, "TABLE_ROW", pub.get_style_preset("nature_single_col_report"))
    assert resolved["size_pt"] == 10.0  # inherited from BASE
    assert resolved["font_family"] == "mono" and resolved["bold"] is True

    # 2b. @STYLENAME = parser + inline span markup (<B><I><U><N><S#><C#><F#>)
    rich_body = (
        "@BASE = Regular <B>Bold <I>BoldItalic <U>Underlined</U><N> <S13><C4><F3>BlueMono13<N> tail.\n\n"
        "@TABLE_ROW = Metric\tRightVal\tMid\t12,45\n"
    )
    tagged = pub.parse_tagged_paragraphs(rich_body)
    assert len(tagged) == 2 and tagged[0]["style_name"] == "BASE" and tagged[1]["style_name"] == "TABLE_ROW"
    spans = pub.parse_inline_spans(tagged[0]["text"])
    assert any(sp.bold and sp.italic and sp.underline for sp in spans)
    assert any(sp.size_pt == 13.0 and sp.font_family == "mono" and sp.color_rgb == pub.GEM_INLINE_COLOR_PALETTE[4] for sp in spans)
    assert "<B>" not in pub.strip_inline_markup(tagged[0]["text"])

    # 2c. Multi-Rectangle Linked TextFrame story flow across pages
    long_story = " ".join(f"ParagraphWord{i} verifies linked frame continuation across pages." for i in range(90))
    doc_tf = pub.PublisherDocument(
        title="Linked Story Flow",
        body_text=rich_body + "\n" + long_story,
        paragraph_styles=loaded_stl,
        text_frames=[
            pub.TextFrame("tf_p0", page_idx=0, x=48.0, y=130.0, w=220.0, h=140.0, next_frame_id="tf_p1"),
            pub.TextFrame("tf_p1", page_idx=1, x=48.0, y=90.0, w=500.0, h=580.0),
        ],
    )
    tf_pages = pub.layout_document_pages(doc_tf)
    assert len(tf_pages) >= 2
    assert any(ln.frame_id == "tf_p0" for ln in tf_pages[0].lines)
    assert any(ln.frame_id == "tf_p1" for ln in tf_pages[1].lines)
    # Ensure raw tags are not emitted into placed text
    assert all("<B>" not in ln.text and "<C4>" not in ln.text for pg in tf_pages for ln in pg.lines)

    # 2d. Irregular circular polygon runaround (horizontal scanline intersection!) + transparent/fit/scale/pan
    cx, cy, rad = 115.0, 250.0, 58.0
    circle_poly = [(cx + rad * math.cos(2.0 * math.pi * k / 24), cy + rad * math.sin(2.0 * math.pi * k / 24)) for k in range(24)]
    fig_poly = pub.FigureFrame(
        frame_id="circ_fig",
        kind="diagram",
        page_idx=0,
        x=cx - rad,
        y=cy - rad,
        w=2.0 * rad,
        h=2.0 * rad,
        wrap_padding=4.0,
        mode="transparent",
        fit="maintain",
        scale_pct=115.0,
        pan_x=4.0,
        pan_y=-3.0,
        runaround_polygon=circle_poly,
    )
    # Scanline exclusion is strictly wider at the circle's equator than near its pole!
    eq_span = fig_poly.exclusion_intervals_for_band(cy - 6.0, cy + 6.0)
    pole_span = fig_poly.exclusion_intervals_for_band(cy - rad + 2.0, cy - rad + 12.0)
    assert len(eq_span) == 1 and len(pole_span) == 1
    assert (eq_span[0][1] - eq_span[0][0]) > (pole_span[0][1] - pole_span[0][0]) + 18.0

    doc_poly = pub.PublisherDocument(
        title="Curved Runaround",
        columns=1,
        style=pub.get_style_preset("nature_single_col_report"),
        body_text=" ".join(f"CurvedFlow{i} hugs circular figure contours cleanly." for i in range(110)),
        figures=[fig_poly],
    )
    poly_pages = pub.layout_document_pages(doc_poly)
    # Verify lines overlapping equator start further right than lines near pole
    eq_lines = [ln for ln in poly_pages[0].lines if abs(ln.y - cy) < 12.0]
    pole_lines = [ln for ln in poly_pages[0].lines if (cy - rad) < ln.y < (cy - rad + 18.0)]
    assert eq_lines and pole_lines
    assert eq_lines[0].x > pole_lines[0].x + 10.0

    # Phantom runaround_rects also exclude properly
    fig_phantom = pub.FigureFrame(
        frame_id="phantom", x=50.0, y=180.0, w=120.0, h=100.0,
        runaround_rects=[(50.0, 180.0, 60.0, 50.0), (50.0, 230.0, 120.0, 50.0)],
    )
    top_iv = fig_phantom.exclusion_intervals_for_band(190.0, 200.0)
    bot_iv = fig_phantom.exclusion_intervals_for_band(240.0, 250.0)
    assert (bot_iv[0][1] - bot_iv[0][0]) > (top_iv[0][1] - top_iv[0][0]) + 40.0

    # 2e. Alternating Odd/Even MasterPageSpec with all 5 dynamic field codes
    mp = pub.MasterPageSpec(
        first_header="FIRST <$dateFUSA> <$time24>",
        odd_header="ODD SEC <$page>/<$lastpage> <$dateLEUR>",
        even_header="EVEN SEC <$page>/<$lastpage> <$dateFUSA>",
        odd_footer="Odd Footer <$page>",
        even_footer="Even Footer <$page>",
        page_number_offset=2,
        section_prefix="A-",
        reference_datetime="2026-12-30T14:05:00Z",
    )
    h0, f0 = pub.resolve_master_header_footer(mp, page_idx=0, total_pages=4)
    h1, f1 = pub.resolve_master_header_footer(mp, page_idx=1, total_pages=4)
    h2, f2 = pub.resolve_master_header_footer(mp, page_idx=2, total_pages=4)
    assert h0 == "FIRST December 30, 2026 14:05"
    assert f0 == "Odd Footer A-3"  # 0 + 1 + offset(2) = 3 (odd)
    assert h1 == "EVEN SEC A-4/A-6 December 30, 2026" and f1 == "Even Footer A-4"
    assert h2 == "ODD SEC A-5/A-6 30 December 2026" and f2 == "Odd Footer A-5"
    doc_tf.master_page = mp
    surf_p1 = pub.render_page_surface(doc_tf, page_idx=1)
    assert _nonwhite_count(surf_p1) > 400

    # 2f. 8-Language Hyphenation + Editable Exception Dict + Conditional Soft Hyphen (\u00ad)
    samples = {
        "English": "transformation",
        "French": "développement",
        "German": "Wissenschaftlich",
        "Italian": "comunicazione",
        "Spanish": "internacional",
        "Dutch": "samenwerking",
        "Portuguese": "desenvolvimento",
        "Swedish": "vetenskaplig",
    }
    assert len(pub.SUPPORTED_HYPHEN_LANGUAGES) == 8
    for lang, word in samples.items():
        parts = pub.hyphenate_word(word, language=lang)
        assert len(parts) >= 2, f"Expected hyphenation for {lang}: {word}"
        assert "".join(parts) == word

    hy = pub.Hyphenator("English", exception_dict={"metacognition": ["meta", "cog", "ni", "tion"]})
    assert hy.hyphenate("Metacognition") == ["Meta", "cog", "ni", "tion"]
    assert hy.hyphenate("super\u00adcali\u00adfragilistic") == ["super", "cali", "fragilistic"]

    # 2g. Per-pair kerning (%-of-pt) measurably tightens AV/VA & persists in .gemstyle.json
    surf_m = cairo.ImageSurface(cairo.FORMAT_ARGB32, 32, 32)
    cr_m = cairo.Context(surf_m)
    pub._select_cairo_font(cr_m, "serif", 20.0)
    w_unkerned = pub._measure_text_width(cr_m, "AVATAR", 0.0, pair_kerns=None, font_size_pt=20.0)
    w_kerned = pub._measure_text_width(cr_m, "AVATAR", 0.0, pair_kerns=pub.DEFAULT_PAIR_KERNS, font_size_pt=20.0)
    assert w_kerned < w_unkerned - 2.0
    st_k = pub.get_style_preset("dri_brochure_3col")
    st_k.pair_kerns = dict(pub.DEFAULT_PAIR_KERNS)
    st_file = tmp_path / "kerned.gemstyle.json"
    pub.save_style_sheet(st_k, st_file)
    assert pub.load_style_sheet(st_file).pair_kerns == pub.DEFAULT_PAIR_KERNS


@pytest.mark.skipif(not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")), reason="no display server")
def test_live_bug5_desktop_publisher_view_on_draw_regression() -> None:
    """Regression test for LIVE BUG #5 (L1542): `_on_draw` must not access missing `self._doc.paragraphs`."""
    import gi

    gi.require_version("Gtk", "3.0")
    from gi.repository import Gtk

    if not Gtk.init_check([])[0]:
        pytest.skip("GTK display init failed")

    view = pub.GemDesktopPublisherView()
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, 480, 360)
    cr = cairo.Context(surf)
    ok = view._on_draw(view.canvas, cr)
    assert ok is True
    assert _nonwhite_count(surf) > 200


# ---------------------------------------------------------------------------
# 3. GEM Draw Plus & DR Draw Tests (incl. LIVE BUG #6 Regression)
# ---------------------------------------------------------------------------


def test_draw_plus_grouping_align_distribute_flip_zorder_shadows_copy_panner_and_12_fonts(tmp_path: Path) -> None:
    doc = draw.DrawDocument(title="Tier 3 Draw", width=800, height=520, snap_enabled=False)
    s1 = doc.add_shape(draw.DrawShape("s1", "rect", x=40.0, y=40.0, w=60.0, h=40.0, layer=1, drop_shadow=True))
    s2 = doc.add_shape(draw.DrawShape("s2", "circle", x=180.0, y=100.0, w=50.0, h=50.0, layer=2))
    s3 = doc.add_shape(draw.DrawShape("s3", "rect", x=400.0, y=70.0, w=80.0, h=40.0, layer=3))
    s4 = doc.add_shape(draw.DrawShape("s4", "line", x=50.0, y=220.0, w=120.0, h=0.0, end_style="arrow", stroke_width=2.0))
    s5 = doc.add_shape(draw.DrawShape("s5", "text", x=300.0, y=260.0, w=100.0, h=20.0, label="READABLE", vector_font="SIMPROM"))

    # 3a. Nested Grouping (group_shapes / move_group / scale_group / recolor_group / ungroup_shapes)
    g_inner = draw.group_shapes(doc, ["s1", "s2"], group_id="g_inner", name="Inner Pair")
    g_outer = draw.group_shapes(doc, ["g_inner", "s3"], group_id="g_outer", name="Outer Triad")
    assert g_inner.parent_group_id == "g_outer"
    assert {s.shape_id for s in draw.resolve_group_leaf_shapes(doc, "g_outer")} == {"s1", "s2", "s3"}

    draw.move_group(doc, "g_outer", 10.0, 15.0)
    assert (s1.x, s1.y) == (50.0, 55.0) and (s3.x, s3.y) == (410.0, 85.0)
    draw.scale_group(doc, "g_inner", 2.0, 2.0, anchor=(50.0, 55.0))
    assert (s1.w, s1.h) == pytest.approx((120.0, 80.0))
    draw.recolor_group(doc, "g_outer", stroke_rgba=(0.114, 0.306, 0.847, 1.0), fill_rgba=(0.925, 0.282, 0.600, 0.2))
    assert s3.stroke_rgba[2] == pytest.approx(0.847) and s2.fill_rgba is not None

    # Ungroup outer level ONLY -> g_inner stays intact!
    released = draw.ungroup_shapes(doc, "g_outer")
    assert "g_inner" in released and "s3" in released
    assert any(g.group_id == "g_inner" and g.parent_group_id == "" for g in doc.groups)
    assert not any(g.group_id == "g_outer" for g in doc.groups)

    # 3b. 6-Way align_shapes
    doc_a = draw.DrawDocument(snap_enabled=False)
    a1 = doc_a.add_shape(draw.DrawShape("a1", "rect", x=20.0, y=10.0, w=40.0, h=20.0))
    a2 = doc_a.add_shape(draw.DrawShape("a2", "rect", x=120.0, y=60.0, w=60.0, h=40.0))
    a3 = doc_a.add_shape(draw.DrawShape("a3", "rect", x=260.0, y=140.0, w=40.0, h=30.0))
    draw.align_shapes(doc_a, ["a1", "a2", "a3"], "left")
    assert a1.x == a2.x == a3.x == 20.0
    draw.align_shapes(doc_a, ["a1", "a2", "a3"], "right")
    assert (a1.x + a1.w) == (a2.x + a2.w) == (a3.x + a3.w)
    draw.align_shapes(doc_a, ["a1", "a2", "a3"], "center")
    assert a1.center()[0] == pytest.approx(a2.center()[0]) == pytest.approx(a3.center()[0])
    draw.align_shapes(doc_a, ["a1", "a2", "a3"], "top")
    assert a1.y == a2.y == a3.y == 10.0
    draw.align_shapes(doc_a, ["a1", "a2", "a3"], "bottom")
    assert (a1.y + a1.h) == (a2.y + a2.h) == (a3.y + a3.h)
    draw.align_shapes(doc_a, ["a1", "a2", "a3"], "middle")
    assert a1.center()[1] == pytest.approx(a2.center()[1]) == pytest.approx(a3.center()[1])

    # 3c. distribute_shapes (horizontal & vertical exact even gap spacing)
    d_doc = draw.DrawDocument(snap_enabled=False)
    d1 = d_doc.add_shape(draw.DrawShape("d1", "rect", x=0.0, y=0.0, w=20.0, h=20.0))
    d2 = d_doc.add_shape(draw.DrawShape("d2", "rect", x=30.0, y=50.0, w=40.0, h=20.0))
    d3 = d_doc.add_shape(draw.DrawShape("d3", "rect", x=100.0, y=120.0, w=20.0, h=20.0))
    draw.distribute_shapes(d_doc, ["d1", "d2", "d3"], "horizontal")
    gap1 = d2.x - (d1.x + d1.w)
    gap2 = d3.x - (d2.x + d2.w)
    assert gap1 == pytest.approx(gap2, abs=1e-6) == pytest.approx(20.0)
    draw.distribute_shapes(d_doc, ["d1", "d2", "d3"], "vertical")
    vgap1 = d2.y - (d1.y + d1.h)
    vgap2 = d3.y - (d2.y + d2.h)
    assert vgap1 == pytest.approx(vgap2, abs=1e-6) == pytest.approx(40.0)

    # 3d. flip_shapes keeping text readable + put_in_front / put_in_back
    orig_x = s4.x
    draw.flip_shapes(doc, ["s4", "s5"], "horizontal")
    assert s4.w < 0.0  # line direction mirrored
    assert s5.rotation_deg == 0.0 and s5.label == "READABLE"
    assert s4.x != orig_x
    draw.put_in_front(doc, ["s1"])
    assert doc.shapes[-1].shape_id == "s1" and s1.layer == max(s.layer for s in doc.shapes)
    draw.put_in_back(doc, ["s1"])
    assert doc.shapes[0].shape_id == "s1" and s1.layer == min(s.layer for s in doc.shapes)

    # 3e. Drop shadow & line end_style rendering differences
    sh_plain = draw.DrawDocument(width=200, height=140, snap_enabled=False, shapes=[draw.DrawShape("b", "rect", 30, 30, 80, 50, drop_shadow=False)])
    sh_drop = draw.DrawDocument(width=200, height=140, snap_enabled=False, shapes=[draw.DrawShape("b", "rect", 30, 30, 80, 50, drop_shadow=True)])
    assert _pixel_digest(draw.render_draw_surface(sh_plain, show_grid=False)) != _pixel_digest(draw.render_draw_surface(sh_drop, show_grid=False))
    end_digs = set()
    for es in draw.VALID_END_STYLES:
        ed = draw.DrawDocument(width=200, height=80, snap_enabled=False, shapes=[draw.DrawShape("ln", "line", 20, 40, 140, 0, stroke_width=6.0, end_style=es)])
        end_digs.add(_pixel_digest(draw.render_draw_surface(ed, show_grid=False)))
    assert len(end_digs) == 3

    # 3f. Dual-Window Clipboard Copy (copy_shapes_between_docs)
    dst_doc = draw.DrawDocument(title="Window 2", snap_enabled=False)
    dst_doc.add_shape(draw.DrawShape("s1", "rect", x=0.0, y=0.0, w=20.0, h=20.0))  # intentional ID collision
    copied = draw.copy_shapes_between_docs(doc, dst_doc, ["g_inner"], dx=25.0, dy=15.0)
    assert len(copied) == 2
    assert len({s.shape_id for s in dst_doc.shapes}) == 3  # zero ID collisions
    assert len(dst_doc.groups) == 1

    # 3g. Full-Page Panner Minimap
    pan_surf, pan_meta = draw.render_panner_minimap_surface(doc, (100.0, 60.0, 320.0, 220.0), width=180, height=120)
    assert pan_surf.get_width() == 180 and pan_surf.get_height() == 120
    px, py, pw, ph = pan_meta["page_rect"]
    ox, oy, ow, oh = pan_meta["viewport_overlay_rect"]
    assert px <= ox and py <= oy and (ox + ow) <= (px + pw + 1.0) and (oy + oh) <= (py + ph + 1.0)

    # 3h. All 12 DR Draw Resolution-Independent Vector Stroke Fonts
    assert len(draw.DR_DRAW_VECTOR_FONTS) == 12
    font_digests: set[str] = set()
    for fname in draw.DR_DRAW_VECTOR_FONTS:
        sample = "\u2211\u03a6\u03c4=42" if fname == "MATHSYM" else ("\u0414\u0416\u042f" if fname == "CYRILL" else "GEM A0")
        st_12 = draw.layout_vector_text_strokes(sample, fname, 10.0, 20.0, 12.0)
        st_96 = draw.layout_vector_text_strokes(sample, fname, 10.0, 20.0, 96.0)
        assert len(st_12) >= 3 and len(st_12) == len(st_96)
        # Exact 8x resolution-independent scale invariance relative to origin (10, 20)
        dx12 = st_12[0][0][0] - 10.0
        dx96 = st_96[0][0][0] - 10.0
        assert dx96 == pytest.approx(dx12 * 8.0, abs=1e-5)
        fsurf = cairo.ImageSurface(cairo.FORMAT_ARGB32, 240, 80)
        cr_f = cairo.Context(fsurf)
        cr_f.set_source_rgb(1.0, 1.0, 1.0)
        cr_f.paint()
        draw.render_vector_text_cairo(cr_f, sample, fname, 12.0, 16.0, 32.0)
        assert _nonwhite_count(fsurf) > 40
        font_digests.add(_pixel_digest(fsurf))
    assert len(font_digests) == 12

    svg_draw = tmp_path / "draw_t3.svg"
    draw.export_svg(doc, svg_draw)
    assert 'data-vector-font="SIMPROM"' in svg_draw.read_text(encoding="utf-8")


@pytest.mark.skipif(not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")), reason="no display server")
def test_live_bug6_draw_view_import_gem_file_regression(tmp_path: Path) -> None:
    """Regression test for LIVE BUG #6 (L1509-1511): `import_gem_file` passes unique `shape_id` and `w`/`h`."""
    import gi

    gi.require_version("Gtk", "3.0")
    from gi.repository import Gtk

    if not Gtk.init_check([])[0]:
        pytest.skip("GTK display init failed")

    gem_path = tmp_path / "sample.gem"
    gem_bytes = write_gem(
        {
            "title": "Regression GEM",
            "canvas": {"width": 640, "height": 400},
            "layers": {"1": True},
            "objects": [
                {"id": "r1", "layer": 1, "kind": "rectangle", "x": 40, "y": 40, "w": 160, "h": 90, "stroke": "#000000", "fill": "#0000ff", "hollow": False, "width": 1},
                {"id": "t1", "layer": 1, "kind": "text", "x": 60, "y": 90, "text": "GEM VDI OK", "stroke": "#000000", "fill": "#000000", "fontSize": 14},
            ],
        }
    )
    gem_path.write_bytes(gem_bytes)

    view = draw.GemDrawStudioView()
    before = len(view.current_document().shapes)
    res = view.import_gem_file(gem_path)
    assert res.get("ok") is True
    after_shapes = view.current_document().shapes
    assert len(after_shapes) > before
    ids = [s.shape_id for s in after_shapes]
    assert len(ids) == len(set(ids)) and all(bool(sid) for sid in ids)


# ---------------------------------------------------------------------------
# 4. GEM Graph & DR Graph Tests
# ---------------------------------------------------------------------------


def test_graph_wks_dif_prn_missing_gaps_isotype_map_editor_4up_and_deviation(tmp_path: Path) -> None:
    # 4a. .WKS binary importer (BOF/INTEGER/NUMBER/LABEL/BLANK/EOF) with explicit None gap
    wks_raw = graph.build_wks_bytes(
        ["Model", "Acc %", "Delta"],
        [
            ["Gemma4", 94, 0.42],
            ["Qwen3", None, -0.18],  # explicit BLANK -> None missing gap!
            ["Nemotron", 88.5, 0.25],
            ["Granite", 91, None],
        ],
    )
    wks_path = tmp_path / "metrics.wks"
    wks_path.write_bytes(wks_raw)
    ds_wks = graph.load_wks_graph_dataset(wks_path)
    assert ds_wks["series"][0]["values"] == [94.0, None, 88.5, 91.0]
    assert ds_wks["series"][1]["values"] == [0.42, -0.18, 0.25, None]
    assert ds_wks["missing_count"] == 2

    # 4b. .DIF VisiCalc Data Interchange Format with NA / ERROR -> None
    dif_src = """TABLE
0,1
"CALIBRATION"
VECTORS
0,3
""
TUPLES
0,4
""
DATA
0,0
""
-1,0
BOT
1,0
"Model"
1,0
"Accuracy %"
1,0
"Phi4 %"
-1,0
BOT
1,0
"Alpha"
0,92.5
V
0,91.0
V
-1,0
BOT
1,0
"Beta"
0,0
NA
0,84.0
V
-1,0
BOT
1,0
"Gamma"
0,81.0
V
0,0
ERROR
-1,0
EOD
"""
    ds_dif = graph.load_dif_graph_dataset(dif_src)
    assert ds_dif["series"][0]["values"] == [92.5, None, 81.0]
    assert ds_dif["series"][1]["values"] == [91.0, 84.0, None]

    # 4c. .PRN column-aligned text with blank & NA missing tokens -> None
    prn_src = (
        "Model          Acc%    Shift\n"
        "----------------------------\n"
        "Gemma          95.0    +1.20\n"
        "Qwen                   -0.45\n"
        "Mistral        82.0    NA\n"
    )
    ds_prn = graph.load_prn_graph_dataset(prn_src)
    assert ds_prn["series"][0]["values"] == [95.0, None, 82.0]
    assert ds_prn["series"][1]["values"] == [1.2, -0.45, None]

    # Missing-data gaps render cleanly across line, vbar, symbol, and deviation_bar without errors
    for gt in ("line", "vbar", "symbol", "deviation_bar"):
        surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, 600, 380)
        hits: list[dict] = []
        graph.render_graph_gallery(
            cairo.Context(surf), 600.0, 380.0, ds_wks,
            {"graph_type": gt, "baseline_value": 90.0}, hit_regions=hits,
        )
        assert _nonwhite_count(surf) > 400
        # For missing cell at index 1 in series 0, vbar/symbol/deviation_bar emit 3 hits (not 4!)
        if gt in ("symbol", "deviation_bar"):
            assert len(hits) == 3

    # 4d. Custom .SYM / .GEM ISOTYPE Pictograph Loader driving Symbol Graph
    star_gem = write_gem(
        {
            "title": "Diamond Symbol",
            "canvas": {"width": 100, "height": 100},
            "layers": {"1": True},
            "objects": [
                {
                    "id": "diamond",
                    "layer": 1,
                    "kind": "quill",
                    "closed": True,
                    "hollow": False,
                    "stroke": "#000000",
                    "fill": "#0000ff",
                    "points": [{"x": 50, "y": 5}, {"x": 95, "y": 50}, {"x": 50, "y": 95}, {"x": 5, "y": 50}, {"x": 50, "y": 5}],
                }
            ],
        }
    )
    gem_syms = graph.load_isotype_symbol_sheet(star_gem)
    assert len(gem_syms) == 1 and gem_syms[0].source_format == "gem_vdi"
    sym_json = tmp_path / "icons.sym"
    sym_json.write_text(
        json.dumps({"symbols": [{"name": "HexNode", "paths": [[(0.5, 0.0), (1.0, 0.3), (1.0, 0.7), (0.5, 1.0), (0.0, 0.7), (0.0, 0.3)]]}]}),
        encoding="utf-8",
    )
    json_syms = graph.load_isotype_symbol_sheet(sym_json)
    assert len(json_syms) == 1 and json_syms[0].name == "HexNode"

    s_default = cairo.ImageSurface(cairo.FORMAT_ARGB32, 600, 360)
    s_custom = cairo.ImageSurface(cairo.FORMAT_ARGB32, 600, 360)
    graph.render_graph_gallery(cairo.Context(s_default), 600.0, 360.0, ds_dif, {"graph_type": "symbol"})
    graph.render_graph_gallery(cairo.Context(s_custom), 600.0, 360.0, ds_dif, {"graph_type": "symbol", "isotype_symbol": gem_syms[0]})
    assert _pixel_digest(s_default) != _pixel_digest(s_custom)

    # 4e. Interactive GemMapEditor (make_region, break_region, delete/undelete, pins, <=9 ScaleRanges)
    med = graph.GemMapEditor.default_model_families({"Gemma": 96.0, "Qwen": 88.0, "Nemotron": 92.0, "Granite": 84.0})
    assert len(med.active_regions()) == 7
    merged = med.make_region(["gemma", "qwen"], "Open-Weight Core", new_id="core_eu", agg="mean")
    assert merged.value == pytest.approx(92.0)
    assert len(med.active_regions()) == 6 and "core_eu" in med.regions
    restored = med.break_region("core_eu")
    assert len(restored) == 2 and len(med.active_regions()) == 7

    assert med.delete_region("frontier") is True
    assert len(med.active_regions()) == 6
    assert med.undelete_region("frontier") is True
    assert len(med.active_regions()) == 7

    med.add_pin(graph.MapPin("p1", "Peak Cal", 0.22, 0.25, detail="96.0% Acc"))
    med.set_scale_ranges([15, 30, 45, 55, 65, 75, 85, 92, 100])  # exact max 9 thresholds
    assert len(med.scale_ranges.thresholds) == 9
    assert med.scale_ranges.classify(96.0) == 8
    with pytest.raises(ValueError):
        graph.ScaleRanges(thresholds=[10, 20, 30, 40, 50, 60, 70, 80, 90, 100])

    map_surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, 640, 400)
    map_hits = med.render_cairo(cairo.Context(map_surf), 0.0, 0.0, 640.0, 400.0)
    assert _nonwhite_count(map_surf) > 500 and any(h["title"] == "Pin: Peak Cal" for h in map_hits)

    # 4f. DR Graph 4-Up Multi-Graph Page Composer (all 5 templates + GraphAnnotation + PDF)
    assert len(graph.MULTI_GRAPH_TEMPLATES) == 5
    delta_ds = graph.load_csv_graph_dataset(
        "Probe,Delta A_tau\nP1,+0.45\nP2,-0.32\nP3,+0.18\nP4,-0.61\n",
        title="Accessible Volume Shift",
        preserve_missing=True,
    )
    slots_all = [
        graph.GraphSlotSpec(ds_wks, {"graph_type": "vbar"}, "WKS Bar"),
        graph.GraphSlotSpec(ds_dif, {"graph_type": "line"}, "DIF Line"),
        graph.GraphSlotSpec(ds_prn, {"graph_type": "symbol", "isotype_symbol": gem_syms[0]}, "PRN Symbol"),
        graph.GraphSlotSpec(delta_ds, {"graph_type": "deviation_bar", "baseline_value": 0.0}, "Delta A_tau"),
    ]
    for tpl_name, rects in graph.MULTI_GRAPH_TEMPLATES.items():
        spec = graph.MultiGraphPageSpec(
            title=f"DR Graph {tpl_name}",
            template=tpl_name,
            slots=slots_all[: len(rects)],
            annotations=[graph.GraphAnnotation("Key Shift", 0.52, 0.48, target_x_frac=0.72, target_y_frac=0.68)],
        )
        ms = cairo.ImageSurface(cairo.FORMAT_ARGB32, 840, 560)
        mhits = graph.render_multi_graph_page(cairo.Context(ms), spec)
        assert _nonwhite_count(ms) > 1000 and len(mhits) >= len(rects)

    pdf_4up = tmp_path / "dr_graph_4up.pdf"
    pdf_rec = graph.export_multi_graph_pdf(
        graph.MultiGraphPageSpec(title="Quad Report", template="quad_2x2", slots=slots_all),
        pdf_4up,
    )
    assert pdf_4up.read_bytes().startswith(b"%PDF-") and len(pdf_rec["sha384"]) == 96

    # 4g. Deviation-from-Baseline Bar Chart verifies positive & negative delta geometry
    dev_surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, 620, 380)
    dev_hits: list[dict] = []
    graph.render_graph_gallery(
        cairo.Context(dev_surf), 620.0, 380.0, delta_ds,
        {"graph_type": "deviation_bar", "baseline_value": 0.0}, hit_regions=dev_hits,
    )
    assert len(dev_hits) == 4
    pos_h = next(h for h in dev_hits if h["delta"] > 0)
    neg_h = next(h for h in dev_hits if h["delta"] < 0)
    # Positive bar top sits higher (smaller y) than negative bar top!
    assert pos_h["rect"][1] < neg_h["rect"][1]


# ---------------------------------------------------------------------------
# 5. GEM WordChart Tests
# ---------------------------------------------------------------------------


def test_wordchart_gem_border_locator_zone_markers_columnar_freeform_and_wch(tmp_path: Path) -> None:
    # 5a. Custom .GEM Border via Color-0 bottom-layer locator rectangle
    gem_border_bytes = wc.build_sample_gem_border(width=960, height=600, locator=(120, 90, 720, 420))
    border_path = tmp_path / "ornate_border.gem"
    border_path.write_bytes(gem_border_bytes)
    border = wc.load_gem_border_with_locator(border_path)
    assert border.locator_norm[0] == pytest.approx(120.0 / 960.0, abs=0.02)
    assert border.locator_norm[1] == pytest.approx(90.0 / 600.0, abs=0.02)
    assert border.locator_norm[2] == pytest.approx(720.0 / 960.0, abs=0.02)
    assert border.locator_norm[3] == pytest.approx(420.0 / 600.0, abs=0.02)
    assert len(border.border_objects) >= 3  # excludes Color-0 locator rect

    # Verify WordChart zones auto-fit inside mapped Color-0 locator rectangle
    doc_b = wc.build_wordchart_from_telemetry([], None, template_id="executive_banded", session_id="border-test")
    doc_b.border = border
    surf_b = cairo.ImageSurface(cairo.FORMAT_ARGB32, 960, 600)
    hits_b: list[dict] = []
    wc.render_wordchart_plate(cairo.Context(surf_b), 960.0, 600.0, doc_b, hit_regions=hits_b)
    assert len(hits_b) >= 2
    pad = 14.0
    pw, ph = 960.0 - 2.0 * pad, 600.0 - 2.0 * pad
    loc_x0 = pad + border.locator_norm[0] * pw
    loc_y0 = pad + border.locator_norm[1] * ph
    loc_x1 = loc_x0 + border.locator_norm[2] * pw
    for reg in hits_b:
        rx, ry, rw, rh = reg["rect"]
        assert rx >= loc_x0 - 2.0 and (rx + rw) <= loc_x1 + 2.0
        assert ry >= loc_y0 - 2.0

    # 5b. Draggable Zone Markers (`shift_adjacent=True` proportional auto-spacing vs `False`)
    markers = wc.init_default_zone_markers(doc_b, num_markers=3)
    assert len(markers) == 3
    orig_ys = [m.y_frac for m in markers]
    # Drag middle marker (idx=1) upward from 0.50 to 0.36 with shift_adjacent=True
    wc.drag_zone_marker(doc_b, 1, 0.36, shift_adjacent=True)
    assert markers[1].y_frac == pytest.approx(0.36)
    assert markers[0].y_frac < orig_ys[0]  # upper neighbor compressed proportionally
    assert markers[2].y_frac < orig_ys[2]  # lower neighbor shifted proportionally
    assert markers[0].y_frac < markers[1].y_frac < markers[2].y_frac

    # shift_adjacent=False clamps strictly against immediate neighbors without moving them
    prev_m0 = markers[0].y_frac
    wc.drag_zone_marker(doc_b, 1, 0.01, shift_adjacent=False, min_gap=0.05)
    assert markers[0].y_frac == pytest.approx(prev_m0)
    assert markers[1].y_frac >= prev_m0 + 0.05 - 1e-6

    surf_z = cairo.ImageSurface(cairo.FORMAT_ARGB32, 900, 540)
    hits_z: list[dict] = []
    wc.render_wordchart_plate(cairo.Context(surf_z), 900.0, 540.0, doc_b, show_guides=True, hit_regions=hits_z)
    assert any(h.get("kind") == "zone_marker" for h in hits_z)

    # 5c. 3-Column, 4-Column Columnar, and Free-Form Templates
    for tid in ("columnar_3col", "columnar_4col", "free_form"):
        tpl = wc.resolve_template(tid)
        assert tpl.id == tid
        doc_t = wc.WordchartDocument(
            session_id=f"test-{tid}",
            template_id=tid,
            styles={k: v.clone() for k, v in tpl.styles.items()},
            blocks=[
                wc.WordchartBlock("TITLE", f"Title {tid}", free_x_frac=0.04, free_y_frac=0.04, free_w_frac=0.92, free_h_frac=0.14),
                wc.WordchartBlock(
                    "BODY TEXT 2" if "BODY TEXT 2" in tpl.styles else "BODY TEXT",
                    "Gemma4", col2="96.0%", col3="0.93", col4="OK",
                    free_x_frac=0.04, free_y_frac=0.26, free_w_frac=0.44, free_h_frac=0.22,
                ),
                wc.WordchartBlock(
                    "BODY TEXT 2" if "BODY TEXT 2" in tpl.styles else "BODY TEXT",
                    "Qwen3", col2="89.5%", col3="0.91", col4="CALIB",
                    free_x_frac=0.52, free_y_frac=0.26, free_w_frac=0.44, free_h_frac=0.22,
                ),
            ],
            has_data=True,
        )
        for pmode in ("optical", "litho_87"):
            st = cairo.ImageSurface(cairo.FORMAT_ARGB32, 860, 520)
            rhits: list[dict] = []
            wc.render_wordchart_plate(cairo.Context(st), 860.0, 520.0, doc_t, palette_mode=pmode, show_guides=True, hit_regions=rhits)
            assert _nonwhite_count(st) > 500 and len(rhits) == 3
            if tid == "free_form":
                # Block 1 sits on left half, Block 2 sits on right half (free-form 2D placement!)
                assert rhits[2]["rect"][0] > rhits[1]["rect"][0] + 200.0

    # 5d. .WCH Binary (SHA-384 verified + tamper check) & JSON roundtrip + use_template_from()
    tpl_src = wc.WordchartDocument(
        session_id="master-template",
        template_id="columnar_4col",
        styles={k: v.clone() for k, v in wc.resolve_template("columnar_4col").styles.items()},
        blocks=[
            wc.WordchartBlock("TITLE", "Master Template Title"),
            wc.WordchartBlock("BODY TEXT 2", "M1", col2="95%", col3="0.94", col4="PASS"),
        ],
        zone_markers=[wc.ZoneMarker("zm1", "Header/Body", 0.28)],
        border=border,
        has_data=True,
    )
    wch_bin = tmp_path / "master.wch"
    wch_json = tmp_path / "master_json.wch"
    rec_bin = wc.save_wch_file(tpl_src, wch_bin, binary=True)
    rec_json = wc.save_wch_file(tpl_src, wch_json, binary=False)
    assert rec_bin["format"] == "wch_binary" and wch_bin.read_bytes().startswith(wc.WCH_BINARY_MAGIC)
    assert rec_json["format"] == "wch_json"

    loaded_bin = wc.load_wch_file(wch_bin)
    loaded_json = wc.load_wch_file(wch_json)
    assert loaded_bin.template_id == "columnar_4col"
    assert loaded_bin.blocks[1].col4 == "PASS"
    assert loaded_bin.border is not None and loaded_bin.zone_markers[0].y_frac == pytest.approx(0.28)
    assert loaded_json.template_id == "columnar_4col"

    # Tampering a byte in binary .WCH must fail SHA-384 verification!
    corrupted = bytearray(wch_bin.read_bytes())
    corrupted[-5] ^= 0xFF
    bad_wch = tmp_path / "tampered.wch"
    bad_wch.write_bytes(bytes(corrupted))
    with pytest.raises(ValueError, match="SHA-384"):
        wc.load_wch_file(bad_wch)

    # use_template_from() adopts template, styles, zone_markers, and .GEM border while keeping target content!
    target = wc.WordchartDocument(
        session_id="live-session-77",
        template_id="clean_checklist",
        styles={k: v.clone() for k, v in wc.resolve_template("clean_checklist").styles.items()},
        blocks=[
            wc.WordchartBlock("TITLE", "Live Run 77 Brief"),
            wc.WordchartBlock("BODY TEXT 2", "Alpha", "92.0%", col3="0.90", col4="OK"),
        ],
        speaker_notes=["Keep my exact speaker note."],
    )
    wc.use_template_from(target, wch_bin)
    assert target.template_id == "columnar_4col"
    assert target.border is not None
    assert len(target.zone_markers) == 1 and target.zone_markers[0].y_frac == pytest.approx(0.28)
    assert target.blocks[0].col1 == "Live Run 77 Brief"
    assert target.speaker_notes == ["Keep my exact speaker note."]
