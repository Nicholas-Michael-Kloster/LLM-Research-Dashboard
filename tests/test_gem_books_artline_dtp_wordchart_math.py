"""Track 3 Mathematical Formula & Rendering Verification Suite for GEM Books Studios.

Verifies primary Digital Research manual formulas (Artline 2.0 Nov 1990,
GEM Desktop Publisher Release 2 Aug 1988, GEM WordChart Aug 1987) both
symbolically (SymPy) and empirically (PyCairo pixel geometry, SVG/PostScript
inspection, and edge-case boundary tests) across:
  1. `caustic.gem_artline_studio`
  2. `caustic.gem_desktop_publisher`
  3. `caustic.gem_wordchart_studio`
"""
from __future__ import annotations

import io
import math
from pathlib import Path
import re

import cairo
import pytest
import sympy as sp

from caustic import (
    gem_artline_studio as artline,
    gem_desktop_publisher as pub,
    gem_wordchart_studio as wc,
)
from caustic.gem_formats.metafile import write_gem


SRC_DIR = Path(__file__).resolve().parents[1] / "src" / "caustic"
TRACK3_FILES = (
    SRC_DIR / "gem_artline_studio.py",
    SRC_DIR / "gem_desktop_publisher.py",
    SRC_DIR / "gem_wordchart_studio.py",
    Path(__file__).resolve(),
)

EXPECTED_CONSTITUTIONAL_FLAGS = {
    "advisory_only": True,
    "clinical_action_authorized": False,
    "cure_claim": False,
    "wet_lab_validation_required": True,
    "sentience_claimed": False,
    "zoe_clone_claimed": False,
    "l5_agi_qualified": False,
}


def _pixel_rgba(surf: cairo.ImageSurface, x: int, y: int) -> tuple[int, int, int, int]:
    surf.flush()
    data = bytes(surf.get_data())
    off = y * surf.get_stride() + x * 4
    b, g, r, a = data[off : off + 4]
    return (r, g, b, a)


def _solid_png_bytes(w: int, h: int, rgba: tuple[float, float, float, float]) -> bytes:
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, w, h)
    cr = cairo.Context(surf)
    cr.set_source_rgba(*rgba)
    cr.rectangle(0, 0, w, h)
    cr.fill()
    surf.flush()
    buf = io.BytesIO()
    surf.write_to_png(buf)
    return buf.getvalue()


def _quadrant_png_bytes(w: int, h: int) -> bytes:
    """Create a 4-quadrant test PNG (TL=red, TR=green, BL=blue, BR=magenta)."""
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, w, h)
    cr = cairo.Context(surf)
    hw, hh = w / 2.0, h / 2.0
    for (x, y, col) in (
        (0, 0, (0.95, 0.05, 0.05)),
        (hw, 0, (0.05, 0.90, 0.05)),
        (0, hh, (0.05, 0.10, 0.95)),
        (hw, hh, (0.95, 0.05, 0.90)),
    ):
        cr.set_source_rgb(*col)
        cr.rectangle(x, y, hw, hh)
        cr.fill()
    surf.flush()
    buf = io.BytesIO()
    surf.write_to_png(buf)
    return buf.getvalue()


# ---------------------------------------------------------------------------
# 0. Constitutional Invariants & Zero Em-Dash Hygiene Audit
# ---------------------------------------------------------------------------


def test_track3_constitutional_invariants_and_zero_em_dashes() -> None:
    for mod in (artline, pub, wc):
        assert mod.CONSTITUTIONAL_FLAGS == EXPECTED_CONSTITUTIONAL_FLAGS
    for path in TRACK3_FILES:
        text = path.read_text(encoding="utf-8")
        assert "\u2014" not in text, f"Forbidden U+2014 em dash in {path.name}"


# ---------------------------------------------------------------------------
# 1. Artline 2.0 Mathematical Upgrades (Nov 1990 Manual)
# ---------------------------------------------------------------------------


def test_artline_convex_logarithmic_fountain_sympy_and_sampling() -> None:
    # Symbolic verification via SymPy: f(u) = (10**u - 1) / 9 is strictly increasing & convex
    u_sym = sp.Symbol("u", real=True)
    f_sym = (10**u_sym - 1) / 9
    f_d1 = sp.diff(f_sym, u_sym)
    f_d2 = sp.diff(f_sym, u_sym, 2)
    assert f_sym.subs(u_sym, 0) == 0
    assert f_sym.subs(u_sym, 1) == 1
    assert float(sp.N(f_sym.subs(u_sym, sp.Rational(1, 2)))) == pytest.approx(0.24025307335204216, abs=1e-12)
    for pt in (0.0, 0.25, 0.5, 0.75, 1.0):
        assert float(sp.N(f_d1.subs(u_sym, pt))) > 0.0
        assert float(sp.N(f_d2.subs(u_sym, pt))) > 0.0
        assert artline.fountain_log_curve(pt) == pytest.approx(float(sp.N(f_sym.subs(u_sym, pt))), abs=1e-12)

    # FountainFill sample_rgba matches exact convex curve (0 -> 0, 0.5 -> 0.2403, 1 -> 1)
    ff = artline.FountainFill(
        kind="linear",
        gradation="log",
        stops=[(0.0, (0.0, 0.0, 0.0, 1.0)), (1.0, (1.0, 1.0, 1.0, 1.0))],
    )
    assert ff.sample_rgba(0.0)[0] == pytest.approx(0.0, abs=1e-9)
    assert ff.sample_rgba(0.5)[0] == pytest.approx((math.sqrt(10.0) - 1.0) / 9.0, abs=1e-9)
    assert ff.sample_rgba(0.5)[0] < 0.25  # gradual start (unlike old concave ~0.74!)
    assert ff.sample_rgba(1.0)[0] == pytest.approx(1.0, abs=1e-9)
    # Discrete midpoint convexity: f((a+b)/2) < (f(a)+f(b))/2
    assert ff.sample_rgba(0.5)[0] < 0.5 * (ff.sample_rgba(0.2)[0] + ff.sample_rgba(0.8)[0])


def test_artline_inward_radial_fountain_cairo_and_svg(tmp_path: Path) -> None:
    blue = (0.0, 0.2, 1.0, 1.0)
    pink = (1.0, 0.1, 0.5, 1.0)
    ff_in = artline.FountainFill(kind="radial", gradation="even", stops=[(0.0, blue), (1.0, pink)])
    assert ff_in.direction == "inward"

    # r = R -> start_color (blue), r = 0 -> end_color (pink), t_radial = 1 - min(1, r/R)
    assert ff_in.radial_param(100.0, 100.0) == pytest.approx(0.0)
    assert ff_in.radial_param(0.0, 100.0) == pytest.approx(1.0)
    assert ff_in.radial_param(25.0, 100.0) == pytest.approx(0.75)
    assert ff_in.radial_param(150.0, 100.0) == pytest.approx(0.0)  # clamped at R
    assert ff_in.sample_radial_rgba(100.0, 100.0) == pytest.approx(blue)
    assert ff_in.sample_radial_rgba(0.0, 100.0) == pytest.approx(pink)
    assert ff_in.sample(1.0) == pytest.approx(blue)
    assert ff_in.sample(0.0) == pytest.approx(pink)

    # Resolved stops place end_color (stops[-1]) at 0% (center) and start_color (stops[0]) at 100% (perimeter)
    stops_in = ff_in.resolved_gradient_stops()
    assert stops_in[0][0] == pytest.approx(0.0) and stops_in[0][1] == pytest.approx(pink)
    assert stops_in[-1][0] == pytest.approx(1.0) and stops_in[-1][1] == pytest.approx(blue)

    # PyCairo pixel check: center pixel is pink, outer corner pixel is blue!
    rect = artline.BezierPath.from_rect("rad_box", 0.0, 0.0, 160.0, 160.0, fountain_fill=ff_in, stroke_rgba=None)
    surf_in = artline.render_separation_plate(artline.ArtlineScene(width=160, height=160, paths=[rect]))
    cr_c, cg_c, cb_c, _ = _pixel_rgba(surf_in, 80, 80)
    cr_o, cg_o, cb_o, _ = _pixel_rgba(surf_in, 4, 4)
    assert cr_c > 220 and cb_c < 160  # center is pink (end_color)
    assert cb_o > 220 and cr_o < 40   # outer edge is blue (start_color)

    # SVG radialGradient stops: 0.0% is pink (#FF1A80), 100.0% is blue (#0033FF)
    svg_path = tmp_path / "radial_inward.svg"
    artline.export_svg(artline.ArtlineScene(width=160, height=160, paths=[rect]), svg_path)
    svg_txt = svg_path.read_text(encoding="utf-8")
    assert 'offset="0.0%" stop-color="#FF1A80"' in svg_txt
    assert 'offset="100.0%" stop-color="#0033FF"' in svg_txt

    # Explicit opt-in direction="outward" flips center/perimeter cleanly
    ff_out = artline.FountainFill(kind="radial", gradation="even", direction="outward", stops=[(0.0, blue), (1.0, pink)])
    assert ff_out.sample(0.0) == pytest.approx(blue)
    assert ff_out.sample(1.0) == pytest.approx(pink)
    rect_out = artline.BezierPath.from_rect("rad_out", 0.0, 0.0, 160.0, 160.0, fountain_fill=ff_out, stroke_rgba=None)
    surf_out = artline.render_separation_plate(artline.ArtlineScene(width=160, height=160, paths=[rect_out]))
    oc_r, _, oc_b, _ = _pixel_rgba(surf_out, 80, 80)
    assert oc_b > 220 and oc_r < 40  # outward center is start_color (blue)

    # Serialization roundtrip preserves direction
    assert artline.FountainFill.from_dict(ff_out.to_dict()).direction == "outward"
    assert artline.FountainFill.from_dict({"kind": "radial", "stops": [[0.0, blue], [1.0, pink]]}).direction == "inward"


def test_artline_ucr_ink_contamination_cmyk_to_cmy_and_hsb_pct() -> None:
    # 1. Exact Artline 2.0 p. 3-19 ink contamination:
    #    M' = max(0, M - 0.30*C) when M>0 & C>0; Y' = max(0, Y - 0.50*M) when Y>0 & M>0
    #    Case A: C=1.0, M=0.2, Y=0.0, K=0.0 (RGB = (0.0, 0.8, 1.0)) -> M' clips cleanly to 0.0!
    c1, m1, y1, k1 = artline.rgb_to_cmyk_ucr(0.0, 0.8, 1.0, k_boost=0.0)
    assert (c1, m1, y1, k1) == pytest.approx((1.0, 0.0, 0.0, 0.0), abs=1e-9)

    #    Case B: C=0.0, M=1.0, Y=0.4, K=0.0 (RGB = (1.0, 0.0, 0.6)) -> Y' clips cleanly to 0.0!
    c2, m2, y2, k2 = artline.rgb_to_cmyk_ucr(1.0, 0.0, 0.6, k_boost=0.0)
    assert (c2, m2, y2, k2) == pytest.approx((0.0, 1.0, 0.0, 0.0), abs=1e-9)

    #    Case C: C=0.8, M=0.5, Y=0.0, K=0.0 -> M' = 0.5 - 0.30*0.8 = 0.26
    c3, m3, y3, _ = artline.apply_cmyk_ucr(0.8, 0.5, 0.0, 0.0)
    assert (c3, m3, y3) == pytest.approx((0.8, 0.26, 0.0), abs=1e-9)

    #    Case D: Shadow with M == 0 (RGB=(0.25, 0.35, 0.20) -> C=2/7, M=0, Y=3/7, K=0.65)
    #    Must NOT double-subtract k0 or reduce Y when M == 0!
    c0, m0, y0, k0 = artline.rgb_to_cmyk(0.25, 0.35, 0.20)
    cu, mu, yu, ku = artline.rgb_to_cmyk_ucr(0.25, 0.35, 0.20, k_boost=0.25)
    assert m0 == pytest.approx(0.0)
    assert cu == pytest.approx(c0, abs=1e-9)
    assert mu == pytest.approx(0.0, abs=1e-9)
    assert yu == pytest.approx(y0, abs=1e-9)
    assert ku > k0

    # 2. Artline 2.0 p. 12-5 cmyk_to_cmy (`min(100, C+K)` ink summation)
    assert artline.cmyk_to_cmy(40, 20, 80, 30) == pytest.approx((70.0, 50.0, 100.0))
    assert artline.cmyk_to_cmy(0, 0, 0, 100) == pytest.approx((100.0, 100.0, 100.0))
    assert artline.cmyk_to_cmy(0.4, 0.2, 0.8, 0.3, scale=1.0) == pytest.approx((0.7, 0.5, 1.0))

    # 3. Artline 2.0 p. 12-8 percentage HSB (H in 0..100%) <-> RGB exact roundtrip
    assert artline.hsb_pct_to_rgb(0.0, 100.0, 100.0) == pytest.approx((1.0, 0.0, 0.0))
    assert artline.hsb_pct_to_rgb(100.0, 100.0, 100.0) == pytest.approx((1.0, 0.0, 0.0))
    assert artline.hsb_pct_to_rgb(100.0 / 3.0, 100.0, 100.0) == pytest.approx((0.0, 1.0, 0.0))
    assert artline.hsb_pct_to_rgb(200.0 / 3.0, 100.0, 100.0) == pytest.approx((0.0, 0.0, 1.0))
    assert artline.hsb_pct_to_rgb(50.0, 100.0, 100.0) == pytest.approx((0.0, 1.0, 1.0))
    assert artline.hsb_pct_to_rgb(0.0, 0.0, 50.0) == pytest.approx((0.5, 0.5, 0.5))

    for rgb in ((0.114, 0.306, 0.847), (0.925, 0.282, 0.600), (0.2, 0.7, 0.35), (0.0, 0.0, 0.0), (1.0, 1.0, 1.0)):
        h_pct, s_pct, b_pct = artline.rgb_to_hsb_pct(*rgb)
        assert 0.0 <= h_pct <= 100.0 and 0.0 <= s_pct <= 100.0 and 0.0 <= b_pct <= 100.0
        assert artline.hsb_pct_to_rgb(h_pct, s_pct, b_pct) == pytest.approx(rgb, abs=1e-9)


def test_artline_halftone_grays_presets_and_four_spot_functions() -> None:
    # Exact Artline 2.0 p. 3-18 gray-level formula & SymPy inverse check
    dpi_s, lpi_s, g_s = sp.symbols("dpi lpi G", positive=True)
    inv_lpi = sp.solve(sp.Eq((dpi_s / lpi_s) ** 2, g_s), lpi_s)[0]
    assert inv_lpi == dpi_s / sp.sqrt(g_s)

    assert artline.halftone_gray_levels(300, 50) == pytest.approx(36.0)
    assert artline.halftone_gray_levels(300, 100) == pytest.approx(9.0)
    assert artline.halftone_lpi_for_grays(300, 36) == pytest.approx(50.0)
    assert artline.halftone_lpi_for_grays(300, 9) == pytest.approx(100.0)

    # Canonical presets
    p_150 = artline.get_halftone_preset("CMYK-150.COL")
    assert p_150["lpi"] == pytest.approx(150.0)
    assert p_150["angles"] == {"C": 105.0, "M": 75.0, "Y": 90.0, "K": 45.0}

    p_50 = artline.get_halftone_preset("NEC/OCE/QMS")
    assert p_50["lpi"] == pytest.approx(50.0)
    assert p_50["angles"] == {"C": 42.0, "M": 85.0, "Y": 36.0, "K": 24.0}

    # Separation outputs expose gray_levels and spot_index
    specs = artline.build_separation_halftone_specs("NEC/OCE/QMS", dpi=300.0, spot_function="ellipse")
    assert specs["C"]["screen_angle"] == pytest.approx(42.0)
    assert specs["M"]["screen_angle"] == pytest.approx(85.0)
    assert specs["Y"]["screen_angle"] == pytest.approx(36.0)
    assert specs["K"]["screen_angle"] == pytest.approx(24.0)
    assert specs["K"]["gray_levels"] == pytest.approx(36.0)
    assert specs["K"]["spot_index"] == 2

    # All 4 v_ps_halftone spot indices (dot=0, line=1, ellipse=2, custom=3)
    assert artline.HALFTONE_SPOT_INDEX == {"dot": 0, "line": 1, "ellipse": 2, "custom": 3}
    scene = artline.ArtlineScene(
        title="Four Spots",
        width=180,
        height=140,
        paths=[artline.BezierPath.from_rect("p", 30, 30, 120, 80, fill_rgba=(0.4, 0.4, 0.4, 1.0), stroke_rgba=None)],
    )
    digests = set()
    for sp_name, expected_idx in artline.HALFTONE_SPOT_INDEX.items():
        scr = artline.HalftoneScreen.from_preset("NEC/OCE/QMS", "K", dpi=300.0, spot_function=sp_name)
        assert scr.spot_index == expected_idx
        assert scr.gray_levels == pytest.approx(36.0)
        surf = artline.render_halftone_plate(scene, "K", lpi=30.0, screen_angle=45.0, spot_function=sp_name, dpi=288.0)
        digests.add(bytes(surf.get_data()))
        ps = artline.generate_postscript_halftone(scene, "K", preset="NEC/OCE/QMS", spot_function=sp_name, dpi=300.0)
        assert f"GRAYS=36.00" in ps
        assert f"SPOT={sp_name} SPOT_INDEX={expected_idx}" in ps
        assert "50.00 24.00" in ps
    assert len(digests) == 4


def test_artline_trimmed_page_auto_leading_and_sixteenth_inch_grid() -> None:
    # Trimmed page size & 10..500% scale clamp
    assert artline.trimmed_page_size(8.5, 11.0, 0.5, 0.75) == pytest.approx((7.5, 9.5))
    assert artline.trimmed_page_size(8.5, 11.0, 0.5, 0.75, print_scale_pct=2.0) == pytest.approx((0.75, 0.95))
    assert artline.trimmed_page_size(8.5, 11.0, 0.5, 0.75, print_scale_pct=900.0) == pytest.approx((37.5, 47.5))
    assert artline.clamp_print_scale_pct(1.0) == pytest.approx(10.0)
    assert artline.clamp_print_scale_pct(999.0) == pytest.approx(500.0)

    # Piecewise Artline 2.0 Auto-Leading table
    for pt in range(2, 8):
        assert artline.artline_auto_leading(pt) == pt + 1
    for pt in range(8, 12):
        assert artline.artline_auto_leading(pt) == pt + 2
    canonical_pairs = {12: 14, 14: 17, 18: 22, 24: 29, 36: 43, 48: 58, 72: 86, 80: 96}
    for pt, expected_lead in canonical_pairs.items():
        assert artline.artline_auto_leading(pt) == expected_lead

    # Exact 1/16-inch grid snap (downward floor)
    assert artline.snap_sixteenth_inch(0.0) == 0.0
    assert artline.snap_sixteenth_inch(0.0624) == 0.0
    assert artline.snap_sixteenth_inch(0.0625) == 0.0625
    assert artline.snap_sixteenth_inch(1.19) == pytest.approx(1.1875)  # 19/16
    assert artline.snap_sixteenth_inch(2.999) == pytest.approx(2.9375)  # 47/16


# ---------------------------------------------------------------------------
# 2. GEM Desktop Publisher R2 Mathematical Upgrades (Aug 1988 Manual)
# ---------------------------------------------------------------------------


def test_dtp_graphics_frame_best_fit_vs_maintain_math_and_pixels() -> None:
    # 1. best_fit: uniform aspect-preserving s = min(Wf/Wi, Hf/Hi), centered, ZERO anisotropic stretching
    p_bf = pub.compute_figure_placement(200.0, 200.0, 400.0, 100.0, fit="best_fit", scale_pct=100.0)
    assert p_bf["sx"] == pytest.approx(0.5)
    assert p_bf["sy"] == pytest.approx(0.5)
    assert p_bf["sx"] == p_bf["sy"]
    assert p_bf["drawn_w"] == pytest.approx(200.0) and p_bf["drawn_h"] == pytest.approx(50.0)
    assert p_bf["ox"] == pytest.approx(0.0) and p_bf["oy"] == pytest.approx(75.0)
    assert p_bf["clipped"] is False

    # 2. maintain (smaller than frame, align=(0,0)): physical dims * scale_pct/100, centered
    p_m_small = pub.compute_figure_placement(200.0, 100.0, 40.0, 30.0, fit="maintain", scale_pct=100.0)
    assert p_m_small["sx"] == pytest.approx(1.0) and p_m_small["sy"] == pytest.approx(1.0)
    assert p_m_small["ox"] == pytest.approx(80.0) and p_m_small["oy"] == pytest.approx(35.0)
    assert p_m_small["clipped"] is False

    # 3. maintain (larger than frame, align=(0,0)): physical dims * scale_pct/100, top-left & clipped
    p_m_big = pub.compute_figure_placement(200.0, 100.0, 400.0, 300.0, fit="maintain", scale_pct=100.0)
    assert p_m_big["sx"] == pytest.approx(1.0) and p_m_big["sy"] == pytest.approx(1.0)
    assert p_m_big["ox"] == pytest.approx(0.0) and p_m_big["oy"] == pytest.approx(0.0)
    assert p_m_big["clipped"] is True

    # 4. maintain with explicit non-zero alignment (bottom-right)
    p_m_br = pub.compute_figure_placement(200.0, 100.0, 40.0, 30.0, fit="maintain", scale_pct=100.0, align=(1.0, 1.0))
    assert p_m_br["ox"] == pytest.approx(160.0) and p_m_br["oy"] == pytest.approx(70.0)

    # 5. Live PyCairo pixel verification inside _draw_figure_frame
    #    Frame outer: (40, 40, 216, 220) with no caption -> inner_pad=8, caption_h=4 -> inner box (48, 48, 200, 200)
    red_wide = _solid_png_bytes(80, 20, (0.95, 0.05, 0.05, 1.0))
    style = pub.get_style_preset("nature_single_col_report")

    fig_bf = pub.FigureFrame("bf", x=40.0, y=40.0, w=216.0, h=220.0, fit="best_fit", png_bytes=red_wide)
    surf_bf = cairo.ImageSurface(cairo.FORMAT_ARGB32, 300, 300)
    cr_bf = cairo.Context(surf_bf)
    cr_bf.set_source_rgb(1.0, 1.0, 1.0)
    cr_bf.paint()
    pub._draw_figure_frame(cr_bf, fig_bf, style)
    # Center (148, 148) is red; top band (148, 60) is frame background (NOT stretched red!)
    assert _pixel_rgba(surf_bf, 148, 148)[0] > 220 and _pixel_rgba(surf_bf, 148, 148)[2] < 30
    assert _pixel_rgba(surf_bf, 148, 60)[2] > 220

    # Maintain on 80x20 image inside 200x200 inner box -> centered at ox=60, oy=90 -> x in [108, 188], y in [138, 158]
    fig_mt = pub.FigureFrame("mt", x=40.0, y=40.0, w=216.0, h=220.0, fit="maintain", scale_pct=100.0, png_bytes=red_wide)
    surf_mt = cairo.ImageSurface(cairo.FORMAT_ARGB32, 300, 300)
    cr_mt = cairo.Context(surf_mt)
    cr_mt.set_source_rgb(1.0, 1.0, 1.0)
    cr_mt.paint()
    pub._draw_figure_frame(cr_mt, fig_mt, style)
    assert _pixel_rgba(surf_mt, 148, 148)[0] > 220 and _pixel_rgba(surf_mt, 148, 148)[2] < 30
    # Left of centered 80px box (x=70, y=148) is NOT red!
    assert _pixel_rgba(surf_mt, 70, 148)[2] > 220

    # Maintain on oversized 300x300 quadrant image inside 200x200 inner box -> aligned from TL (red) and clipped!
    quad_big = _quadrant_png_bytes(300, 300)
    fig_clip = pub.FigureFrame("cl", x=40.0, y=40.0, w=216.0, h=220.0, fit="maintain", scale_pct=100.0, png_bytes=quad_big)
    surf_cl = cairo.ImageSurface(cairo.FORMAT_ARGB32, 320, 320)
    cr_cl = cairo.Context(surf_cl)
    cr_cl.set_source_rgb(1.0, 1.0, 1.0)
    cr_cl.paint()
    pub._draw_figure_frame(cr_cl, fig_clip, style)
    # Inside top-left of inner box (60, 60) is red; outside frame (280, 150) stays crisp white!
    assert _pixel_rgba(surf_cl, 60, 60)[0] > 220 and _pixel_rgba(surf_cl, 60, 60)[1] < 30
    assert _pixel_rgba(surf_cl, 280, 150)[:3] == (255, 255, 255)


def test_dtp_tracking_additive_leading_left_indent_tabs_and_units() -> None:
    # 1. Exact typographic unit converters
    assert pub.picas_points_to_pt(3, 6) == pytest.approx(42.0)
    assert pub.pt_to_picas_points(42.0) == (3, pytest.approx(6.0))
    assert pub.picas_points_to_pt(*pub.pt_to_picas_points(-19.5)) == pytest.approx(-19.5)
    assert pub.inches_to_pt(8.5) == pytest.approx(612.0)
    assert pub.inches_to_pt(11.0) == pytest.approx(792.0)
    assert pub.cm_to_pt(2.54) == pytest.approx(72.0)
    assert pub.pitch_cpi_to_pt(10.0) == pytest.approx(12.0)
    assert pub.pitch_cpi_to_pt(12.0) == pytest.approx(10.0)
    assert pub.pitch_cpi_to_pt(15.0) == pytest.approx(8.0)
    with pytest.raises(ValueError):
        pub.pitch_cpi_to_pt(0.0)

    # 2. Percentage tracking delta_track = (tracking_pct / 100.0) * font_size_pt
    assert pub.tracking_delta_pt(10.0, 20.0) == pytest.approx(2.0)
    assert pub.tracking_delta_pt(-5.0, 12.0) == pytest.approx(-0.6)
    surf_m = cairo.ImageSurface(cairo.FORMAT_ARGB32, 32, 32)
    cr_m = cairo.Context(surf_m)
    pub._select_cairo_font(cr_m, "sans", 20.0)
    w_base = pub._measure_text_width(cr_m, "TRACK", 0.0, font_size_pt=20.0, tracking_pct=0.0)
    w_plus = pub._measure_text_width(cr_m, "TRACK", 0.0, font_size_pt=20.0, tracking_pct=10.0)
    # 5 chars -> 4 inter-char gaps * 2.0 pt = +8.0 pt exact!
    assert w_plus - w_base == pytest.approx(8.0, abs=1e-6)
    # Works alongside legacy kerning_offset additively
    w_both = pub._measure_text_width(cr_m, "TRACK", 0.5, font_size_pt=20.0, tracking_pct=10.0)
    assert w_both - w_base == pytest.approx(4 * (0.5 + 2.0), abs=1e-6)

    # 3. Additive leading (`baseline_step = font_size_pt + line_space_pt`) vs multiplier
    assert pub.compute_line_leading(10.0, line_space_pt=2.5, leading_mode="additive") == pytest.approx(12.5)
    assert pub.compute_line_leading(10.0, line_height=1.5, leading_mode="multiplier") == pytest.approx(15.0)
    st_add = pub.get_style_preset("nature_single_col_report")
    st_add.body_size_pt = 10.0
    st_add.leading_mode = "additive"
    st_add.line_space_pt = 4.0
    doc_add = pub.PublisherDocument(
        title="Additive Leading",
        columns=1,
        style=st_add,
        body_text=" ".join(f"Word{i} verifies exact 14pt baseline step." for i in range(40)),
    )
    pages_add = pub.layout_document_pages(doc_add)
    body_ys = [ln.y for ln in pages_add[0].lines if ln.kind == "body"]
    assert len(body_ys) >= 3
    assert body_ys[1] - body_ys[0] == pytest.approx(14.0, abs=1e-6)
    assert body_ys[2] - body_ys[1] == pytest.approx(14.0, abs=1e-6)

    # 4. Left-indent tab stops: x_tab = left_indent + tab_pos
    assert pub.compute_tab_x(0.0, 24.0, 100.0) == pytest.approx(124.0)
    assert pub.compute_tab_x(68.0, 24.0, 100.0) == pytest.approx(192.0)
    pstyle = pub.ParagraphStyle(
        name="INDENT_TBL",
        left_indent=24.0,
        tab_stops=[pub.TabStop(100.0, "L")],
    )
    doc_tab = pub.PublisherDocument(
        title="Indent Tabs",
        columns=1,
        style=pub.get_style_preset("nature_single_col_report"),
        paragraph_styles={"INDENT_TBL": pstyle},
        body_text="@INDENT_TBL = Label\tValue\n",
    )
    pages_tab = pub.layout_document_pages(doc_tab)
    tab_line = pages_tab[0].lines[0]
    assert tab_line.left_indent == pytest.approx(24.0)
    assert tab_line.x == pytest.approx(doc_tab.style.margin_left + 24.0)
    # Render tabbed line cleanly without error
    pub.render_page_surface(doc_tab, page_idx=0)


def test_dtp_canonical_auto_flow_frame_sort_and_explicit_links() -> None:
    # Unlinked frames supplied out of reading order -> sorted canonically by (page_idx, y, x)
    unlinked = [
        pub.TextFrame("p1_bot", page_idx=1, x=40.0, y=300.0, w=200.0, h=100.0),
        pub.TextFrame("p0_r_top", page_idx=0, x=280.0, y=120.0, w=200.0, h=100.0),
        pub.TextFrame("p0_l_bot", page_idx=0, x=40.0, y=260.0, w=200.0, h=100.0),
        pub.TextFrame("p0_l_top", page_idx=0, x=40.0, y=120.0, w=200.0, h=100.0),
        pub.TextFrame("p1_top", page_idx=1, x=40.0, y=100.0, w=200.0, h=100.0),
    ]
    ordered = pub.order_linked_frames(unlinked)
    assert [f.frame_id for f in ordered] == ["p0_l_top", "p0_r_top", "p0_l_bot", "p1_top", "p1_bot"]

    # Explicit next_frame_id link overrides geometric order cleanly
    linked = [
        pub.TextFrame("top_f", page_idx=0, x=40.0, y=100.0, w=200.0, h=100.0),
        pub.TextFrame("bot_f", page_idx=0, x=40.0, y=300.0, w=200.0, h=100.0, next_frame_id="top_f"),
    ]
    assert [f.frame_id for f in pub.order_linked_frames(linked)] == ["bot_f", "top_f"]


# ---------------------------------------------------------------------------
# 3. GEM WordChart Mathematical Upgrades (Aug 1987 Manual)
# ---------------------------------------------------------------------------


def test_wordchart_even_vertical_zone_distribution_math_and_render() -> None:
    # Exact formula: gap = ((z_bot - z_top) - sum(h_j)) / (m + 1)
    # Zone [100, 300] (height 200), 3 rows of heights [20, 30, 30] -> sum=80 -> gap = 120 / 4 = 30
    placed = wc.distribute_zone_rows(100.0, 300.0, [20.0, 30.0, 30.0])
    assert len(placed) == 3
    y0, h0 = placed[0]
    y1, h1 = placed[1]
    y2, h2 = placed[2]
    assert (h0, h1, h2) == pytest.approx((20.0, 30.0, 30.0))
    gap_top = y0 - 100.0
    gap_01 = y1 - (y0 + h0)
    gap_12 = y2 - (y1 + h1)
    gap_bot = 300.0 - (y2 + h2)
    assert gap_top == pytest.approx(30.0)
    assert gap_01 == pytest.approx(30.0)
    assert gap_12 == pytest.approx(30.0)
    assert gap_bot == pytest.approx(30.0)

    # Overflow fallback scales cleanly inside [z_top, z_bot] with zero overlap/overflow
    ov = wc.distribute_zone_rows(50.0, 150.0, [80.0, 120.0])  # sum=200 > 100 -> scale=0.5
    assert ov[0] == pytest.approx((50.0, 40.0))
    assert ov[1] == pytest.approx((90.0, 60.0))
    assert ov[1][0] + ov[1][1] == pytest.approx(150.0)

    # Wire check in live Wordchart renderer with zone markers: 3 blocks in Zone 0 and 3 in Zone 1!
    tpl = wc.resolve_template("executive_banded")
    doc = wc.WordchartDocument(
        session_id="zone-dist",
        template_id="executive_banded",
        styles={k: v.clone() for k, v in tpl.styles.items()},
        blocks=[
            wc.WordchartBlock("BODY TEXT 2", "Z0 Row A", "10.50"),
            wc.WordchartBlock("BODY TEXT 2", "Z0 Row B", "20.25"),
            wc.WordchartBlock("BODY TEXT 2", "Z0 Row C", "30"),
            wc.WordchartBlock("BODY TEXT 2", "Z1 Row A", "40.50"),
            wc.WordchartBlock("BODY TEXT 2", "Z1 Row B", "50.25"),
            wc.WordchartBlock("BODY TEXT 2", "Z1 Row C", "60"),
        ],
        zone_markers=[wc.ZoneMarker("z1", "Upper / Lower", 0.45)],
        has_data=True,
    )
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, 900, 640)
    hits: list[dict] = []
    wc.render_wordchart_plate(cairo.Context(surf), 900.0, 640.0, doc, show_guides=False, hit_regions=hits)
    b_rects = [h["rect"] for h in hits if h["kind"] == "block"]
    assert len(b_rects) == 6
    # Zone 0: blocks 0, 1, 2 share identical inter-row gaps; Zone 1: blocks 3, 4, 5 share identical inter-row gaps
    g01 = b_rects[1][1] - (b_rects[0][1] + b_rects[0][3])
    g12 = b_rects[2][1] - (b_rects[1][1] + b_rects[1][3])
    g34 = b_rects[4][1] - (b_rects[3][1] + b_rects[3][3])
    g45 = b_rects[5][1] - (b_rects[4][1] + b_rects[4][3])
    assert g01 > 5.0 and g34 > 5.0
    assert g01 == pytest.approx(g12, abs=0.5)
    assert g34 == pytest.approx(g45, abs=0.5)
    assert g34 > g01  # Lower zone (55% height) has proportionally wider even gap than upper zone (45%)


def test_wordchart_strict_numeric_decimal_alignment_body_only() -> None:
    # 1. is_decimal_alignable strict whitelist {0-9, ' ', '$', '.', ',', '-', '+'}
    for valid in ("123.45", "$1,234.50", "-42.0", "+12", "  1,250  ", ".75", "0", "-$99.95"):
        assert wc.is_decimal_alignable(valid) is True, f"Expected alignable: {valid!r}"
    for invalid in ("", "   ", "v1.2 alpha", "Dr. Smith", "96.0%", "12.5 ms", "N/A", "$ - .", "1.2.3"):
        assert wc.is_decimal_alignable(invalid) is False, f"Expected non-alignable: {invalid!r}"

    # 2. Body-zone predicate excludes Title, Subtitle, Column Heading, Footer
    assert wc.is_body_zone_style("BODY") is True
    assert wc.is_body_zone_style("BODY TEXT") is True
    assert wc.is_body_zone_style("BODY TEXT 2") is True
    assert wc.is_body_zone_style("LEVEL 1") is True
    for non_body in ("TITLE", "SUBTITLE", "COLUMN HEADING", "COL HEADING", "FOOTER", ""):
        assert wc.is_body_zone_style(non_body) is False

    # 3. compute_decimal_aligned_x: monospace measure (10 px / char), anchor_x = 300, min_x = 200, max_x = 450
    mono_meas = lambda s: 10.0 * len(s)
    # Decimal "12.34": prefix "12" (20px) -> x = 300 - 20 = 280 (dot sits at 300)
    x_dec = wc.compute_decimal_aligned_x("12.34", is_body_zone=True, anchor_x=300.0, min_x=200.0, max_x=450.0, measure_fn=mono_meas)
    assert x_dec == pytest.approx(280.0)
    # Pure integer "12" (no '.'): right-aligns onto decimal tab column -> x = 300 - 20 = 280!
    x_int = wc.compute_decimal_aligned_x("12", is_body_zone=True, anchor_x=300.0, min_x=200.0, max_x=450.0, measure_fn=mono_meas)
    assert x_int == pytest.approx(280.0)
    # Pure integer "1234": right-aligns onto 300 -> x = 300 - 40 = 260
    x_int4 = wc.compute_decimal_aligned_x("1234", is_body_zone=True, anchor_x=300.0, min_x=200.0, max_x=450.0, measure_fn=mono_meas)
    assert x_int4 == pytest.approx(260.0)
    # Leading dot ".75": dot sits at 300 -> x = 300
    x_ldot = wc.compute_decimal_aligned_x(".75", is_body_zone=True, anchor_x=300.0, min_x=200.0, max_x=450.0, measure_fn=mono_meas)
    assert x_ldot == pytest.approx(300.0)
    # String with letters ("12.34 ms") -> NOT decimal-aligned -> stays at min_x (200)
    x_alpha = wc.compute_decimal_aligned_x("12.34 ms", is_body_zone=True, anchor_x=300.0, min_x=200.0, max_x=450.0, measure_fn=mono_meas)
    assert x_alpha == pytest.approx(200.0)
    # Numeric string in non-Body zone (Footer/Title) -> NOT decimal-aligned -> stays at min_x (200)
    x_footer = wc.compute_decimal_aligned_x("12.34", is_body_zone=False, anchor_x=300.0, min_x=200.0, max_x=450.0, measure_fn=mono_meas)
    assert x_footer == pytest.approx(200.0)


def test_wordchart_zone_caps_toolkit_sizes_and_strict_gem_border_validation() -> None:
    # 1. Canonical 4-zone defaults/caps and toolkit sizes
    assert wc.WORDCHART_TOOLKIT_SIZES == (14, 20, 28, 36, 72)
    assert wc.WORDCHART_ZONE_SPECS["title"]["default_size_pt"] == 36
    assert wc.WORDCHART_ZONE_SPECS["title"]["style_code"] == "BI"
    assert wc.WORDCHART_ZONE_SPECS["title"]["max_rows"] == 2
    assert wc.WORDCHART_ZONE_SPECS["column_heading"]["default_size_pt"] == 28
    assert wc.WORDCHART_ZONE_SPECS["column_heading"]["style_code"] == "B"
    assert wc.WORDCHART_ZONE_SPECS["column_heading"]["max_rows"] == 1
    assert wc.WORDCHART_ZONE_SPECS["body"]["default_size_pt"] == 20
    assert wc.WORDCHART_ZONE_SPECS["body"]["style_code"] == "N"
    assert wc.WORDCHART_ZONE_SPECS["body"]["default_rows"] == 8
    assert wc.WORDCHART_ZONE_SPECS["body"]["max_rows"] == 26
    assert wc.WORDCHART_ZONE_SPECS["footer"]["default_size_pt"] == 20
    assert wc.WORDCHART_ZONE_SPECS["footer"]["style_code"] == "I"
    assert wc.WORDCHART_ZONE_SPECS["footer"]["max_rows"] == 2

    assert wc.validate_zone_row_count("title", 2) is True
    assert wc.validate_zone_row_count("title", 3) is False
    assert wc.validate_zone_row_count("column_heading", 1) is True
    assert wc.validate_zone_row_count("column_heading", 2) is False
    assert wc.validate_zone_row_count("body", 26) is True
    assert wc.validate_zone_row_count("body", 27) is False
    assert wc.validate_zone_row_count("footer", 2) is True
    assert wc.validate_zone_row_count("footer", 3) is False

    # 2. Strict custom .GEM border validation (<= 4000 bytes & idx==0 Color-0 locator rect)
    good_gem = wc.build_sample_gem_border(width=960, height=600, locator=(120, 90, 720, 420))
    assert len(good_gem) <= 4000
    v_good = wc.validate_wordchart_gem_border(good_gem)
    assert v_good["valid"] is True and v_good["size_ok"] is True and v_good["first_element_is_color0_locator"] is True
    strict_border = wc.load_gem_border_with_locator(good_gem, strict=True)
    assert strict_border.locator_norm == pytest.approx((120.0 / 960.0, 90.0 / 600.0, 720.0 / 960.0, 420.0 / 600.0), abs=0.02)

    # Oversized > 4000 bytes fails strict check
    v_big = wc.validate_wordchart_gem_border(b"x" * 4001, records=[{"kind": "rectangle", "stroke": "#ffffff", "fill": "#ffffff", "hollow": False, "x": 10, "y": 10, "w": 100, "h": 80}])
    assert v_big["valid"] is False and v_big["size_ok"] is False

    # Locator NOT at idx == 0 fails strict validation, while non-strict load still works for backward compat
    swapped_gem = write_gem(
        {
            "title": "Non-Strict Border",
            "canvas": {"width": 960, "height": 600},
            "layers": {"1": True},
            "objects": [
                {"id": "OUTER_FIRST", "layer": 1, "kind": "rectangle", "x": 16, "y": 16, "w": 928, "h": 568, "stroke": "#0000ff", "fill": "#0000ff", "hollow": True, "width": 2},
                {"id": "LOCATOR_LATE", "layer": 1, "kind": "rectangle", "x": 100, "y": 80, "w": 760, "h": 440, "stroke": "#ffffff", "fill": "#ffffff", "hollow": False, "width": 1},
            ],
        }
    )
    v_late = wc.validate_wordchart_gem_border(swapped_gem)
    assert v_late["valid"] is False and v_late["first_element_is_color0_locator"] is False
    with pytest.raises(ValueError, match="Strict GEM border validation failed"):
        wc.load_gem_border_with_locator(swapped_gem, strict=True)
    # Non-strict backward-compatible loader still finds LOCATOR_LATE cleanly
    assert wc.load_gem_border_with_locator(swapped_gem, strict=False).locator_norm[2] == pytest.approx(760.0 / 960.0, abs=0.02)

    # Raw VDI opcode stream with v_bar (opcode 11, subcode 1) color index 0 at first graphic element
    vdi_ok = [
        {"opcode": 25, "intin": [0]},
        {"opcode": 11, "subcode": 1, "color_index": 0},
        {"opcode": 11, "subcode": 1, "color_index": 4},
    ]
    assert wc.validate_wordchart_gem_border(b"\xff\xff" + b"\x00" * 64, records=vdi_ok)["valid"] is True
    vdi_bad = [
        {"opcode": 25, "intin": [4]},
        {"opcode": 11, "subcode": 1, "color_index": 4},
        {"opcode": 11, "subcode": 1, "color_index": 0},
    ]
    assert wc.validate_wordchart_gem_border(b"\xff\xff" + b"\x00" * 64, records=vdi_bad)["valid"] is False
