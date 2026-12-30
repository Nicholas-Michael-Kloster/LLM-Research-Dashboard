"""Mathematical Formula & P0 Regression Suite for Track 4 GEM Books Upgrades.

Verifies every DR Graph (Jun 1983), GEM Graph (Aug 1987), DR Draw (Mar 1984),
GEM Draw Plus (Sep 1986), and GEM 3.1 Studio Bridge upgrade across:
  1. `src/caustic/gem_graph_gallery.py`
  2. `src/caustic/gem_draw_studio.py`
  3. `src/caustic/gem_formats/studio_bridge.py`
"""
from __future__ import annotations

import hashlib
import math
from pathlib import Path

import cairo
import pytest

from caustic import gem_draw_studio as draw
from caustic import gem_graph_gallery as graph
from caustic.gem_formats import studio_bridge as bridge
from caustic.gem_formats.metafile import decode_gem_metafile, read_gem, read_gem_document
from caustic.gem_vdi_metafile import parse_gem_metafile_bytes, render_gem_metafile_to_context


REPO_ROOT = Path(__file__).resolve().parents[1]
TRACK4_OWNED_FILES = (
    REPO_ROOT / "src" / "caustic" / "gem_graph_gallery.py",
    REPO_ROOT / "src" / "caustic" / "gem_draw_studio.py",
    REPO_ROOT / "src" / "caustic" / "gem_formats" / "studio_bridge.py",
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


def _nonwhite_in_box(surf: cairo.ImageSurface, x0: int, y0: int, x1: int, y1: int) -> int:
    surf.flush()
    data = bytes(surf.get_data())
    stride = surf.get_stride()
    cnt = 0
    for yy in range(max(0, y0), min(surf.get_height(), y1)):
        for xx in range(max(0, x0), min(surf.get_width(), x1)):
            off = yy * stride + xx * 4
            b, g, r, a = data[off : off + 4]
            if a > 0 and (r < 245 or g < 245 or b < 245):
                cnt += 1
    return cnt


# ---------------------------------------------------------------------------
# 0. Constitutional Invariants & Zero Em-Dash / Zero <ellipse> Hygiene
# ---------------------------------------------------------------------------


def test_track4_math_constitutional_flags_and_zero_em_dashes() -> None:
    expected = {
        "advisory_only": True,
        "clinical_action_authorized": False,
        "cure_claim": False,
        "wet_lab_validation_required": True,
        "sentience_claimed": False,
        "zoe_clone_claimed": False,
        "l5_agi_qualified": False,
    }
    for mod in (draw, graph, bridge):
        assert mod.CONSTITUTIONAL_FLAGS == expected

    for fpath in TRACK4_OWNED_FILES:
        text = fpath.read_text(encoding="utf-8")
        assert "\u2014" not in text, f"Forbidden U+2014 em dash found in {fpath.name}"


# ---------------------------------------------------------------------------
# 1. GEM Graph & DR Graph Mathematical Upgrades (`gem_graph_gallery.py`)
# ---------------------------------------------------------------------------


def test_graph_p0_line_ymin_plotting_and_bar_resolve_y_bounds() -> None:
    # Exact y_min=80, y_max=100 line plot verification:
    # v=80 -> y_b, v=90 -> y_b - ph*0.5, v=100 -> y_b - ph
    ds_line = {
        "has_data": True,
        "title": "Tight Calibration Band",
        "categories": ["T1", "T2", "T3"],
        "full_labels": ["T1", "T2", "T3"],
        "series": [{"name": "Accuracy %", "values": [80.0, 90.0, 100.0], "unit": "%"}],
    }
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, 640, 420)
    hits: list[dict] = []
    graph.render_graph_gallery(
        cairo.Context(surf),
        640.0,
        420.0,
        ds_line,
        {"graph_type": "line", "axis_auto": False, "y_min": 80.0, "y_max": 100.0, "y_step": 5.0},
        hit_regions=hits,
    )
    assert len(hits) == 3
    py0 = hits[0]["plot_y0"]
    ph = hits[0]["plot_h"]
    y_b = py0 + ph
    assert hits[0]["cy"] == pytest.approx(y_b, abs=1e-6)
    assert hits[1]["cy"] == pytest.approx(y_b - ph * 0.5, abs=1e-6)
    assert hits[2]["cy"] == pytest.approx(py0, abs=1e-6)
    # Confirm OLS trendline midpoint pixel was drawn at exact y_min-adjusted middle (NOT broken 90/100!)
    mid_x = int(round(hits[1]["cx"]))
    mid_y = int(round(hits[1]["cy"]))
    assert _nonwhite_in_box(surf, mid_x - 3, mid_y - 3, mid_x + 3, mid_y + 3) > 0

    # Wire _resolve_y_bounds into _render_vbar and _render_hbar
    for gt in ("vbar", "hbar"):
        s_auto = cairo.ImageSurface(cairo.FORMAT_ARGB32, 600, 380)
        s_zoom = cairo.ImageSurface(cairo.FORMAT_ARGB32, 600, 380)
        h_auto: list[dict] = []
        h_zoom: list[dict] = []
        graph.render_graph_gallery(
            cairo.Context(s_auto), 600.0, 380.0, ds_line,
            {"graph_type": gt, "axis_auto": True}, hit_regions=h_auto,
        )
        graph.render_graph_gallery(
            cairo.Context(s_zoom), 600.0, 380.0, ds_line,
            {"graph_type": gt, "axis_auto": False, "y_min": 75.0, "y_max": 100.0, "y_step": 5.0},
            hit_regions=h_zoom,
        )
        assert _pixel_digest(s_auto) != _pixel_digest(s_zoom)
        if gt == "vbar":
            assert h_zoom[0]["y_min"] == 75.0 and h_zoom[0]["y_max"] == 100.0
            # With y_min=75, v=80 is 20% of height (much shorter than 80% under y_min=0!)
            assert h_zoom[0]["rect"][3] < h_auto[0]["rect"][3] * 0.45
        else:
            assert h_zoom[0]["x_min"] == 75.0 and h_zoom[0]["x_max"] == 100.0
            assert h_zoom[0]["rect"][2] < h_auto[0]["rect"][2] * 0.45


def test_graph_p0_signed_negatives_abs_policy_none_gaps_and_rightmost_combo() -> None:
    ds_signed = {
        "has_data": True,
        "title": "Signed Multi-Series Telemetry",
        "categories": ["A", "B", "C", "D"],
        "full_labels": ["Alpha", "Beta", "Gamma", "Delta"],
        "series": [
            {"name": "S1", "values": [20.0, -15.0, None, 30.0], "unit": ""},
            {"name": "S2", "values": [10.0, -5.0, 12.0, -10.0], "unit": ""},
            {"name": "S3_Line", "values": [15.0, -12.0, None, 25.0], "unit": ""},
        ],
        "stacked_series": [
            {"name": "S1", "values": [20.0, -15.0, None, 30.0], "unit": ""},
            {"name": "S2", "values": [10.0, -5.0, 12.0, -10.0], "unit": ""},
        ],
    }

    # 1. Line: signed negatives plot strictly below positive values and None gap is omitted (3 hits for S1)
    surf_ln = cairo.ImageSurface(cairo.FORMAT_ARGB32, 640, 400)
    hits_ln: list[dict] = []
    graph.render_graph_gallery(cairo.Context(surf_ln), 640.0, 400.0, ds_signed, {"graph_type": "line"}, hit_regions=hits_ln)
    s1_hits = [h for h in hits_ln if "| S1" in h["title"]]
    assert len(s1_hits) == 3  # None at index 2 skipped!
    pos_h = next(h for h in s1_hits if h["value"] > 0)
    neg_h = next(h for h in s1_hits if h["value"] < 0)
    assert neg_h["cy"] > pos_h["cy"] + 40.0  # negative plots strictly lower on screen

    # 2. Clustered VBar: signed negative bar starts at y_zero and extends downward (NO zero-clamp!)
    surf_vb = cairo.ImageSurface(cairo.FORMAT_ARGB32, 640, 400)
    hits_vb: list[dict] = []
    graph.render_graph_gallery(
        cairo.Context(surf_vb), 640.0, 400.0, ds_signed,
        {"graph_type": "vbar", "bar_mode": "clustered"}, hit_regions=hits_vb,
    )
    vb_pos = next(h for h in hits_vb if h["value"] == 20.0)
    vb_neg = next(h for h in hits_vb if h["value"] == -15.0)
    assert vb_pos["rect"][1] < vb_pos["y_zero"] - 5.0
    assert vb_neg["rect"][1] == pytest.approx(vb_neg["y_zero"], abs=1e-6)
    assert vb_neg["rect"][3] > 20.0  # real downward bar height!

    # 3. Clustered HBar: signed negative bar extends strictly LEFT of x_zero!
    surf_hb = cairo.ImageSurface(cairo.FORMAT_ARGB32, 640, 400)
    hits_hb: list[dict] = []
    graph.render_graph_gallery(
        cairo.Context(surf_hb), 640.0, 400.0, ds_signed,
        {"graph_type": "hbar", "bar_mode": "clustered"}, hit_regions=hits_hb,
    )
    hb_pos = next(h for h in hits_hb if h["value"] == 20.0)
    hb_neg = next(h for h in hits_hb if h["value"] == -15.0)
    assert hb_pos["rect"][0] == pytest.approx(hb_pos["x_zero"], abs=1e-6)
    assert hb_neg["rect"][0] + hb_neg["rect"][2] == pytest.approx(hb_neg["x_zero"], abs=1e-6)
    assert hb_neg["rect"][0] < hb_neg["x_zero"] - 20.0

    # 4. Stacked VBar, Stacked HBar, Area, and Pie apply abs(v) (GEM Graph p. 3-14)
    for gt in ("vbar", "hbar"):
        s_st = cairo.ImageSurface(cairo.FORMAT_ARGB32, 600, 380)
        h_st: list[dict] = []
        graph.render_graph_gallery(
            cairo.Context(s_st), 600.0, 380.0, ds_signed,
            {"graph_type": gt, "bar_mode": "stacked"}, hit_regions=h_st,
        )
        # Negative -15.0 in S1 at index 1 must appear with abs value 15.0!
        assert any(h["value"] == pytest.approx(15.0) for h in h_st)

    # Area: applies abs(v) AND preserves None gaps (does not coerce None -> 0.0)
    s_ar = cairo.ImageSurface(cairo.FORMAT_ARGB32, 620, 380)
    h_ar: list[dict] = []
    graph.render_graph_gallery(cairo.Context(s_ar), 620.0, 380.0, ds_signed, {"graph_type": "area"}, hit_regions=h_ar)
    ar_s1 = [h for h in h_ar if "| S1" in h["title"]]
    assert len(ar_s1) == 3  # None gap skipped, NOT coerced to 0!
    assert any(h["value"] == pytest.approx(15.0) for h in ar_s1)  # abs(-15)

    # 5. Bar-and-Line Combo (`line_bar`): series[:-1] (S1 & S2) as bars, rightmost series[-1] (S3_Line) as line!
    s_cb = cairo.ImageSurface(cairo.FORMAT_ARGB32, 660, 400)
    h_cb: list[dict] = []
    graph.render_graph_gallery(cairo.Context(s_cb), 660.0, 400.0, ds_signed, {"graph_type": "line_bar"}, hit_regions=h_cb)
    bar_series_names = {h["series_name"] for h in h_cb if h.get("role") == "bar"}
    line_series_names = {h["series_name"] for h in h_cb if h.get("role") == "line"}
    assert bar_series_names == {"S1", "S2"}  # series[2:] NOT dropped!
    assert line_series_names == {"S3_Line"}
    # Confirm None gaps skipped in BOTH bars (S1 has 3 non-None) and line (S3_Line has 3 non-None)
    assert sum(1 for h in h_cb if h.get("series_name") == "S1") == 3
    assert sum(1 for h in h_cb if h.get("series_name") == "S3_Line") == 3
    # Confirm signed negative bar in combo extends below y_zero
    cb_neg = next(h for h in h_cb if h.get("role") == "bar" and h["value"] == -15.0)
    assert cb_neg["rect"][1] == pytest.approx(cb_neg["y_zero"], abs=1e-6) and cb_neg["rect"][3] > 15.0


def test_graph_p0_pie_2pi_angular_conservation_and_dr_graph_3oclock_ccw_sort() -> None:
    # Micro-slices + signed negative value: sum(Delta_theta_i) MUST equal exact 2*pi!
    ds_pie = {
        "has_data": True,
        "title": "Angular Conservation",
        "pie_slices": [
            {"label": "Mega", "value": 1000.0},
            {"label": "Micro1", "value": -0.5},  # negative -> abs(0.5)
            {"label": "Micro2", "value": 0.2},
            {"label": "Micro3", "value": 0.1},
            {"label": "Mid", "value": 100.0},
        ],
    }
    for smode in ("12oclock_cw", "3oclock_ccw"):
        for sorder in ("none", "asc", "desc"):
            surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, 600, 400)
            hits: list[dict] = []
            graph.render_graph_gallery(
                cairo.Context(surf), 600.0, 400.0, ds_pie,
                {"graph_type": "pie", "start_mode": smode, "sort_order": sorder},
                hit_regions=hits,
            )
            pie_hits = [h for h in hits if h["kind"] == "pie"]
            assert len(pie_hits) == 5
            total_sweep = sum(h["sweep_rad"] for h in pie_hits)
            assert total_sweep == pytest.approx(2.0 * math.pi, abs=1e-10)
            vals = [h["value"] for h in pie_hits]
            if sorder == "asc":
                assert vals == sorted(vals)
            elif sorder == "desc":
                assert vals == sorted(vals, reverse=True)
            if smode == "3oclock_ccw":
                # First slice starts at 3:00 (0.0 rad) and sweeps CCW into negative Cairo angles
                assert pie_hits[0]["a1"] == pytest.approx(0.0, abs=1e-10)
                assert pie_hits[0]["a0"] == pytest.approx(-pie_hits[0]["sweep_rad"], abs=1e-10)
                # Hit-test inside first CCW slice midpoint works!
                mid = 0.5 * (pie_hits[0]["a0"] + pie_hits[0]["a1"])
                hx = pie_hits[0]["cx"] + math.cos(mid) * (pie_hits[0]["r"] * 0.5)
                hy = pie_hits[0]["cy"] + math.sin(mid) * (pie_hits[0]["r"] * 0.5)
                found = graph.hit_test_regions(hx, hy, pie_hits)
                assert found is not None and found["slice_idx"] == 0


def test_dr_graph_log_axes_periodic_calendar_modes_sdf_format4_annotate_and_legend() -> None:
    # 1. Exact log10 projection + decade ticks + auto-decimal < 5 rule
    assert graph.project_log10_axis(10.0, 1.0, 1000.0, 400.0, 300.0, invert=True) == pytest.approx(300.0)
    assert graph.project_log10_axis(100.0, 1.0, 1000.0, 400.0, 300.0, invert=True) == pytest.approx(200.0)
    assert graph.project_log10_axis(10.0, 1.0, 1000.0, 50.0, 300.0, invert=False) == pytest.approx(150.0)
    with pytest.raises(ValueError):
        graph.project_log10_axis(0.0, 1.0, 100.0, 400.0, 300.0)

    lt_int = graph.generate_log_ticks(1.0, 1000.0, mode="log_int", ticks_per_label=1)
    assert lt_int["major_values"] == [1.0, 10.0, 100.0, 1000.0]
    assert lt_int["major_labels"] == ["1", "10", "100", "1000"]
    assert len(lt_int["minor_values"]) == 24  # 3 decades x 8 sub-ticks (2..9)
    lt_dec = graph.generate_log_ticks(0.1, 10.0, mode="log_dec")
    assert lt_dec["major_labels"] == ["0.1", "1.0", "10.0"]

    assert graph.format_dr_graph_tick(2.0, axis_span=4.0) == "2.0"   # < 5 -> 1 decimal place!
    assert graph.format_dr_graph_tick(2.0, axis_span=10.0) == "2"    # >= 5 -> clean integer

    # Render log-Y line & log-X/log-Y scatter with minor ticks & axis_indent
    ds_log = {
        "has_data": True,
        "title": "Power Law Scaling",
        "categories": ["N1", "N2", "N3", "N4"],
        "full_labels": ["N1", "N2", "N3", "N4"],
        "series": [{"name": "Loss", "values": [1.0, 10.0, 100.0, 1000.0], "unit": ""}],
        "scatter_points": [
            {"x": 1.0, "y": 1.0, "label": "P1"},
            {"x": 10.0, "y": 10.0, "label": "P2"},
            {"x": 100.0, "y": 100.0, "label": "P3"},
        ],
    }
    s_log = cairo.ImageSurface(cairo.FORMAT_ARGB32, 620, 400)
    h_log: list[dict] = []
    graph.render_graph_gallery(
        cairo.Context(s_log), 620.0, 400.0, ds_log,
        {"graph_type": "line", "y_scale": "log_int", "ticks_per_label": 4, "axis_indent": 0.08},
        hit_regions=h_log,
    )
    assert len(h_log) == 4
    # Exact equal decade pixel spacing on log10 axis!
    d01 = h_log[0]["cy"] - h_log[1]["cy"]
    d12 = h_log[1]["cy"] - h_log[2]["cy"]
    d23 = h_log[2]["cy"] - h_log[3]["cy"]
    assert d01 == pytest.approx(d12, abs=1e-5) == pytest.approx(d23, abs=1e-5)

    s_log_sc = cairo.ImageSurface(cairo.FORMAT_ARGB32, 620, 400)
    h_log_sc: list[dict] = []
    graph.render_graph_gallery(
        cairo.Context(s_log_sc), 620.0, 400.0, ds_log,
        {"graph_type": "scatter", "x_scale": "log_dec", "y_scale": "log_dec", "ticks_per_label": 2},
        hit_regions=h_log_sc,
    )
    assert len(h_log_sc) == 3
    assert (h_log_sc[1]["cx"] - h_log_sc[0]["cx"]) == pytest.approx(h_log_sc[2]["cx"] - h_log_sc[1]["cx"], abs=1e-5)

    # 2. All 7 Periodic Calendar Axes
    assert len(graph.PERIODIC_AXIS_MODES) == 7
    assert graph.generate_periodic_axis_labels("days_3_ms", "Wed", 5) == ["Wed", "Thu", "Fri", "Sat", "Sun"]
    assert graph.generate_periodic_axis_labels("days_1_ms", 0, 7) == ["M", "T", "W", "T", "F", "S", "S"]
    assert graph.generate_periodic_axis_labels("days_3_mf", 3, 4) == ["Thu", "Fri", "Mon", "Tue"]
    assert graph.generate_periodic_axis_labels("days_1_mf", 0, 5) == ["M", "T", "W", "T", "F"]
    assert graph.generate_periodic_axis_labels("months_3", "Nov", 4) == ["Nov", "Dec", "Jan", "Feb"]
    assert graph.generate_periodic_axis_labels("months_1", 0, 3) == ["J", "F", "M"]
    assert graph.generate_periodic_axis_labels("quarters", "Q3", 4) == ["Q3", "Q4", "Q1", "Q2"]

    # 3. Missing DR Graph Chart Modes: step, stick (A_tau(p)), text_only, mixed + partial bar_cluster_count + x_axis_curve
    ds_atau = {
        "has_data": True,
        "title": "Next-Token Simplex p(x) vs tau",
        "categories": ["tokA", "tokB", "tokC", "tokD", "tokE"],
        "full_labels": ["tokA", "tokB", "tokC", "tokD", "tokE"],
        "series": [{"name": "p(x)", "values": [0.46, 0.28, 0.14, 0.08, 0.04], "unit": ""}],
    }
    s_stk = cairo.ImageSurface(cairo.FORMAT_ARGB32, 620, 380)
    h_stk: list[dict] = []
    graph.render_graph_gallery(
        cairo.Context(s_stk), 620.0, 380.0, ds_atau,
        {"graph_type": "stick", "tau_threshold": 0.12, "periodic_axis_mode": "days_3_mf", "period_start": 0},
        hit_regions=h_stk,
    )
    assert sum(1 for h in h_stk if h.get("above_tau")) == 3  # Exact A_0.12(p) = 3!

    s_step = cairo.ImageSurface(cairo.FORMAT_ARGB32, 620, 380)
    h_step: list[dict] = []
    graph.render_graph_gallery(cairo.Context(s_step), 620.0, 380.0, ds_atau, {"graph_type": "step"}, hit_regions=h_step)
    assert len(h_step) == 5 and _nonwhite_count(s_step) > 300

    s_txt = cairo.ImageSurface(cairo.FORMAT_ARGB32, 500, 300)
    h_txt: list[dict] = []
    graph.render_graph_gallery(
        cairo.Context(s_txt), 500.0, 300.0,
        {"has_data": False, "title": "Summary Card"},
        {"graph_type": "text_only", "text_lines": ["DR Graph Title Card", "A_tau(p) = 3", "advisory_only=True"]},
        hit_regions=h_txt,
    )
    assert len(h_txt) == 1 and h_txt[0]["role"] == "text_only" and _nonwhite_count(s_txt) > 200

    # Mixed 5-curve combination with partial bar_cluster_count=2 (3rd bar stacks residually!)
    ds_mix = {
        "has_data": True,
        "title": "5-Curve DR Graph Combination",
        "categories": ["Q1", "Q2", "Q3", "Q4"],
        "full_labels": ["Q1", "Q2", "Q3", "Q4"],
        "series": [
            {"name": "B1", "values": [20.0, 25.0, 30.0, 22.0]},
            {"name": "B2", "values": [15.0, 18.0, 12.0, 20.0]},
            {"name": "B3_Resid", "values": [10.0, 12.0, 8.0, 14.0]},
            {"name": "StepC", "values": [35.0, 42.0, 48.0, 45.0]},
            {"name": "StickC", "values": [12.0, 28.0, 19.0, 31.0]},
        ],
    }
    s_mix = cairo.ImageSurface(cairo.FORMAT_ARGB32, 680, 420)
    h_mix: list[dict] = []
    graph.render_graph_gallery(
        cairo.Context(s_mix), 680.0, 420.0, ds_mix,
        {
            "graph_type": "mixed",
            "curve_types": ["bar", "bar", "bar", "step", "stick"],
            "bar_cluster_count": 2,
        },
        hit_regions=h_mix,
    )
    assert sum(1 for h in h_mix if h.get("stacked_residual") is True) == 4
    assert {h.get("curve_type") for h in h_mix} == {"bar", "step", "stick"}

    # User-specified X-axis curve (`x_axis_curve=1`, non-uniform numeric X spacing!)
    ds_xcurve = {
        "has_data": True,
        "title": "Non-Uniform X Curve",
        "categories": ["P1", "P2", "P3"],
        "full_labels": ["P1", "P2", "P3"],
        "series": [
            {"name": "Temp_K", "values": [10.0, 20.0, 100.0]},
            {"name": "Signal", "values": [5.0, 15.0, 45.0]},
        ],
    }
    s_xc = cairo.ImageSurface(cairo.FORMAT_ARGB32, 620, 380)
    h_xc: list[dict] = []
    graph.render_graph_gallery(
        cairo.Context(s_xc), 620.0, 380.0, ds_xcurve,
        {"graph_type": "line", "x_axis_curve": 1},
        hit_regions=h_xc,
    )
    assert len(h_xc) == 3
    # (20 - 10) / (100 - 10) = 1/9 vs (100 - 20) / (100 - 10) = 8/9!
    ratio = (h_xc[2]["cx"] - h_xc[1]["cx"]) / max(1e-9, h_xc[1]["cx"] - h_xc[0]["cx"])
    assert ratio == pytest.approx(8.0, abs=1e-4)

    # 4. SuperCalc .SDF Importer (`import_sdf`) in Row & Column Access modes
    sdf_text = (
        '"Model, Rev","Acc %","Shift"\n'
        '"Gemma, 4",94.5,-1.25\n'
        '"Qwen, 3",NA,0.85\n'
    )
    ds_sdf_row = graph.import_sdf(sdf_text, access_mode="row")
    assert ds_sdf_row["full_labels"] == ["Gemma, 4", "Qwen, 3"]
    assert ds_sdf_row["series"][0]["values"] == [94.5, None]
    assert ds_sdf_row["series"][1]["values"] == [-1.25, 0.85]

    ds_sdf_col = graph.import_sdf(sdf_text, access_mode="col")
    assert ds_sdf_col["full_labels"] == ["Acc %", "Shift"]
    assert ds_sdf_col["series"][0]["name"] == "Gemma, 4"
    assert ds_sdf_col["series"][0]["values"] == [94.5, -1.25]
    assert ds_sdf_col["series"][1]["values"] == [None, 0.85]

    # 5. Multi-Graph Format 4 (`2-Top / 1-Bottom`) + Single-Chart Annotate CRUD + Movable Legend
    assert len(graph.MULTI_GRAPH_TEMPLATES) == 5  # Tier-3 invariant preserved!
    assert graph.ALL_MULTI_GRAPH_TEMPLATES["format_4"] == (
        (0.0, 0.0, 0.5, 0.5), (0.5, 0.0, 0.5, 0.5), (0.0, 0.5, 1.0, 0.5)
    )
    spec_f4 = graph.MultiGraphPageSpec(
        title="DR Graph Format 4",
        template="format_4",
        slots=[
            graph.GraphSlotSpec(ds_atau, {"graph_type": "stick", "tau_threshold": 0.12}, "Top Left Stick"),
            graph.GraphSlotSpec({"has_data": False, "title": "Notes"}, {"graph_type": "text_only", "text_lines": ["Format 4", "2-Top / 1-Bottom"]}, "Top Right Card"),
            graph.GraphSlotSpec(ds_mix, {"graph_type": "step"}, "Full Bottom Step"),
        ],
    )
    s_f4 = cairo.ImageSurface(cairo.FORMAT_ARGB32, 880, 580)
    h_f4 = graph.render_multi_graph_page(cairo.Context(s_f4), spec_f4)
    assert _nonwhite_count(s_f4) > 1000 and len(h_f4) >= 6

    # Single-chart Annotate CRUD + Movable Legend `(legend_x, legend_y)`
    chart_opts: dict = {"graph_type": "line", "legend_x": 0.66, "legend_y": 0.24}
    a1 = graph.add_annotation(chart_opts, "Peak Shift", 0.35, 0.35, annotation_id="a_peak", target_x_frac=0.50, target_y_frac=0.50)
    assert a1.annotation_id == "a_peak"
    graph.edit_annotation(chart_opts, "a_peak", text="Edited Peak", x_frac=0.40)
    assert chart_opts["annotations"][0].text == "Edited Peak"

    s_ann = cairo.ImageSurface(cairo.FORMAT_ARGB32, 660, 420)
    h_ann: list[dict] = []
    graph.render_graph_gallery(cairo.Context(s_ann), 660.0, 420.0, ds_mix, chart_opts, hit_regions=h_ann)
    ann_hit = next(h for h in h_ann if h.get("role") == "annotation")
    leg_hit = next(h for h in h_ann if h.get("role") == "legend")
    assert ann_hit["annotation_id"] == "a_peak" and "Edited Peak" in ann_hit["title"]
    assert leg_hit["rect"][0] == pytest.approx(0.66 * 660.0, abs=15.0)
    assert leg_hit["rect"][1] == pytest.approx(0.24 * 420.0, abs=15.0)

    assert graph.delete_annotation(chart_opts, "a_peak") is True
    assert graph.delete_annotation(chart_opts, "a_peak") is False
    assert chart_opts["annotations"] == []


# ---------------------------------------------------------------------------
# 2. DR Draw & GEM Draw Plus Mathematical Upgrades (`gem_draw_studio.py`)
# ---------------------------------------------------------------------------


def test_draw_p0_vdi_ccw_arc_pie_wedge_and_non_circle_bezier_svg(tmp_path: Path) -> None:
    # 1. Exact VDI CCW point convention: 0 deg -> (cx+rx, cy), 90 deg -> (cx, cy-ry) (TOP, NOT bottom!)
    assert draw.vdi_arc_point(100.0, 100.0, 50.0, 40.0, 0.0) == pytest.approx((150.0, 100.0))
    assert draw.vdi_arc_point(100.0, 100.0, 50.0, 40.0, 90.0) == pytest.approx((100.0, 60.0))
    assert draw.vdi_arc_point(100.0, 100.0, 50.0, 40.0, 270.0) == pytest.approx((100.0, 140.0))

    # Render open 0..90 deg Q1 arc: ink MUST lie in upper-right quadrant (y < 100), ZERO ink in lower-right (y > 105)!
    doc_arc = draw.DrawDocument(width=240, height=240, snap_enabled=False)
    doc_arc.add_shape(
        draw.DrawShape(
            "q1_arc", "arc", x=50.0, y=50.0, w=120.0, h=120.0,
            start_angle_deg=0.0, end_angle_deg=90.0, stroke_width=4.0,
            stroke_rgba=(0.0, 0.0, 0.9, 1.0), fill_rgba=None,
        )
    )
    surf_arc = draw.render_draw_surface(doc_arc, show_grid=False)
    # Center is (110, 110), radius 60 -> Q1 upper-right has ink; Q4 lower-right is pure white!
    assert _nonwhite_in_box(surf_arc, 112, 48, 174, 108) > 80
    assert _nonwhite_in_box(surf_arc, 112, 114, 174, 174) == 0

    # Filled arc closes through center (110, 110) as pie wedge (GEM Draw Plus p. 4-16)
    doc_pie = draw.DrawDocument(width=240, height=240, snap_enabled=False)
    doc_pie.add_shape(
        draw.DrawShape(
            "q1_pie", "arc", x=50.0, y=50.0, w=120.0, h=120.0,
            start_angle_deg=0.0, end_angle_deg=90.0, stroke_width=2.0,
            stroke_rgba=(0.0, 0.0, 0.0, 1.0), fill_rgba=(0.1, 0.3, 0.9, 1.0),
        )
    )
    surf_pie = draw.render_draw_surface(doc_pie, show_grid=False)
    # Interior wedge pixel (130, 90) is filled blue; outside Q4 (130, 130) is white!
    r_in, g_in, b_in, _ = _pixel_rgba(surf_pie, 130, 90)
    assert b_in > 180 and r_in < 80
    assert _pixel_rgba(surf_pie, 130, 130)[:3] == (255, 255, 255)

    # .GEM round-trip preserves exact VDI CCW 0..90 deg angles & pie fill without vertical flip
    gem_path = tmp_path / "q1_pie.gem"
    draw.export_gem(doc_pie, gem_path)
    reimp = draw.import_gem_document(gem_path)
    re_arc = next(s for s in reimp.shapes if s.kind == "arc")
    assert re_arc.start_angle_deg == pytest.approx(0.0, abs=0.2)
    assert re_arc.end_angle_deg == pytest.approx(90.0, abs=0.2)
    assert re_arc.fill_rgba is not None

    # SVG export: zero <ellipse> tags, non-circle ellipse emitted as exact 4-segment kappa cubic Bezier <path>,
    # and arc uses VDI CCW sweep-flag=0!
    doc_svg = draw.DrawDocument(width=320, height=240, snap_enabled=False)
    doc_svg.add_shape(
        draw.DrawShape("oval", "circle", x=40.0, y=60.0, w=160.0, h=80.0, drop_shadow=True, fill_rgba=(0.1, 0.3, 0.85, 0.4))
    )
    doc_svg.add_shape(
        draw.DrawShape("q1_arc", "arc", x=180.0, y=60.0, w=100.0, h=100.0, start_angle_deg=0.0, end_angle_deg=90.0, fill_rgba=(0.9, 0.2, 0.5, 0.8))
    )
    svg_path = tmp_path / "no_ellipse.svg"
    draw.export_svg(doc_svg, svg_path)
    svg_txt = svg_path.read_text(encoding="utf-8")
    assert "<ellipse" not in svg_txt.lower()
    assert 'id="oval"' in svg_txt and "<path id=\"oval\" d=\"M 200.00 100.00 C " in svg_txt
    assert "<circle id=\"oval\"" not in svg_txt  # NEVER collapsed to <circle>!
    # Kappa precision verification
    assert draw.KAPPA_CUBIC_CIRCLE == pytest.approx(0.5522847498, abs=1e-9)
    # Q1 arc SVG starts at 3:00 (280, 110) and sweeps CCW (sweep-flag=0) to 12:00 (230, 60) with center close!
    assert "M 230.00 110.00 L 280.00 110.00 A 50.00 50.00 0 0 0 230.00 60.00 Z" in svg_txt


def test_draw_p0_aspect_locked_text_scale_box_fit_and_markers_spacing_only() -> None:
    doc = draw.DrawDocument(width=600, height=400, snap_enabled=False)
    r1 = doc.add_shape(draw.DrawShape("r1", "rect", x=20.0, y=20.0, w=100.0, h=40.0))
    t1 = doc.add_shape(draw.DrawShape("t1", "text", x=20.0, y=80.0, w=100.0, h=20.0, font_size=12.0, label="LOCKED"))
    draw.group_shapes(doc, ["r1", "t1"], group_id="grp_txt")

    # Non-uniform scale (sx=3.0, sy=1.5): text preserves aspect ratio via min(3.0, 1.5)=1.5!
    draw.scale_group(doc, "grp_txt", 3.0, 1.5, anchor=(20.0, 20.0), uniform=False)
    assert (r1.w, r1.h) == pytest.approx((300.0, 60.0))
    assert (t1.w, t1.h) == pytest.approx((150.0, 30.0))
    assert t1.font_size == pytest.approx(18.0)

    # uniform=True forces uniform min(|sx|,|sy|) scaling on ALL shapes in the group
    draw.scale_group(doc, "grp_txt", 0.5, 2.0, anchor=(20.0, 20.0), uniform=True)
    assert (r1.w, r1.h) == pytest.approx((150.0, 30.0))

    # 2-Corner box_fit_text_scale preserves exact w/h aspect ratio inside target box
    tb = draw.DrawShape("t_fit", "text", x=0.0, y=0.0, w=100.0, h=25.0, font_size=10.0, label="BOXFIT")
    draw.box_fit_text_scale(tb, 50.0, 60.0, 250.0, 100.0)  # target 200x40 -> min(200/100, 40/25) = 1.6
    assert tb.w == pytest.approx(160.0)
    assert tb.h == pytest.approx(40.0)
    assert tb.font_size == pytest.approx(16.0)
    assert tb.x >= 50.0 - 1e-6 and (tb.x + tb.w) <= 250.0 + 1e-6
    assert tb.y >= 60.0 - 1e-6 and (tb.y + tb.h) <= 100.0 + 1e-6

    # scale_markers_spacing_only scales positions around anchor WITHOUT distorting marker dimensions!
    m1 = draw.DrawShape("m1", "circle", x=10.0, y=10.0, w=12.0, h=12.0)
    m2 = draw.DrawShape("m2", "circle", x=50.0, y=30.0, w=12.0, h=12.0)
    c1_before, c2_before = m1.center(), m2.center()
    draw.scale_markers_spacing_only([m1, m2], anchor=(0.0, 0.0), sx=2.0, sy=3.0)
    assert (m1.w, m1.h) == (12.0, 12.0) and (m2.w, m2.h) == (12.0, 12.0)
    assert m1.center() == pytest.approx((c1_before[0] * 2.0, c1_before[1] * 3.0))
    assert m2.center() == pytest.approx((c2_before[0] * 2.0, c2_before[1] * 3.0))


def test_draw_zoom800_shadow_select_cascade_16fonts_hollow_layout_grid_tiling_and_pix(tmp_path: Path) -> None:
    # 1. MAX_ZOOM_PCT == 800 + ZOOM FULL proportional auto-centering
    assert draw.MAX_ZOOM_PCT == 800
    assert draw.ZOOM_PRESET_LEVELS == (50, 100, 200, 400, 800)
    doc = draw.DrawDocument(width=800.0, height=500.0, snap_enabled=False)
    assert doc.set_zoom(800) == 800
    assert doc.set_zoom(1200) == 800
    zf = doc.zoom_full(1600.0, 1200.0)
    assert zf["s_fit"] == pytest.approx(2.0)
    assert zf["zoom_pct"] == 200
    assert zf["offset_x"] == pytest.approx(0.0)
    assert zf["offset_y"] == pytest.approx(100.0)

    # 2. Left-down size-proportional Drop Shadow (`dx = -0.06*w`, `dy = +0.06*h`, min 3.0 px)
    big_r = draw.DrawShape("big", "rect", x=100.0, y=100.0, w=200.0, h=100.0, drop_shadow=True)
    tiny_r = draw.DrawShape("tiny", "rect", x=100.0, y=100.0, w=20.0, h=20.0, drop_shadow=True)
    assert big_r.effective_shadow_offset() == pytest.approx((-12.0, 6.0))
    assert tiny_r.effective_shadow_offset() == pytest.approx((-3.0, 3.0))
    doc_sh = draw.DrawDocument(width=360, height=260, snap_enabled=False, shapes=[big_r])
    surf_sh = draw.render_draw_surface(doc_sh, show_grid=False)
    # Shadow pixels appear strictly to the LEFT (x=92, y=150) and NOT to the RIGHT (x=306, y=150)
    assert _pixel_rgba(surf_sh, 92, 150)[:3] != (255, 255, 255)
    assert _pixel_rgba(surf_sh, 306, 150)[:3] == (255, 255, 255)

    # 3. 3-Tier Shared-Extents SELECT Cascade with first-drawn deterministic tie-break
    doc_sel = draw.DrawDocument(width=500, height=500, snap_enabled=False)
    s_t1_a = doc_sel.add_shape(draw.DrawShape("t1_a", "rect", x=110, y=110, w=20, h=20))
    s_t1_b = doc_sel.add_shape(draw.DrawShape("t1_b", "rect", x=140, y=110, w=20, h=20))
    s_t2 = doc_sel.add_shape(draw.DrawShape("t2_corner", "rect", x=180, y=180, w=100, h=100))
    s_t3 = doc_sel.add_shape(draw.DrawShape("t3_vert", "polyline", points=[(10, 10), (150, 150), (350, 350)]))

    # Box (100, 100)-(200, 200) encloses t1_a & t1_b -> Tier 1 wins in draw order!
    res1, tier1 = doc_sel.select_in_box(100, 100, 200, 200, return_tier=True)
    assert tier1 == 1 and [s.shape_id for s in res1] == [s_t1_a.shape_id, s_t1_b.shape_id]
    # Box (170, 170)-(210, 210) encloses only top-left bbox corner of s_t2 -> Tier 2 wins!
    res2, tier2 = doc_sel.select_in_box(170, 170, 210, 210, return_tier=True)
    assert tier2 == 2 and [s.shape_id for s in res2] == [s_t2.shape_id]
    # Box (145, 145)-(155, 155) encloses ONLY midpoint vertex (150, 150) of s_t3 (no bbox corners!) -> Tier 3 wins!
    res3, tier3 = doc_sel.select_in_box(145, 145, 155, 155, return_tier=True)
    assert tier3 == 3 and [s.shape_id for s in res3] == [s_t3.shape_id]

    # 4. 4 Missing DR Draw Stroke Fonts + 3-Slot Runtime Swap + '#' degree & '<'/'>' smart quotes
    assert len(draw.DR_DRAW_VECTOR_FONTS) == 12
    assert draw.DR_DRAW_EXTENDED_VECTOR_FONTS == ("INDROM", "INDITA", "COMSCR", "INDGRE")
    assert len(draw.ALL_DR_DRAW_VECTOR_FONTS) == 16
    all_digests: set[str] = set()
    for fname in draw.ALL_DR_DRAW_VECTOR_FONTS:
        sample = "\u2211\u03a6\u03c4=42" if fname == "MATHSYM" else ("\u0414\u0416\u042f" if fname == "CYRILL" else "GEM A0")
        fs = cairo.ImageSurface(cairo.FORMAT_ARGB32, 240, 80)
        cr = cairo.Context(fs)
        cr.set_source_rgb(1.0, 1.0, 1.0)
        cr.paint()
        draw.render_vector_text_cairo(cr, sample, fname, 12.0, 16.0, 32.0)
        assert _nonwhite_count(fs) > 35
        all_digests.add(_pixel_digest(fs))
    assert len(all_digests) == 16

    # 3-slot runtime font swap (`DRAW.BIN`/`FONTB.BIN`/`FONTC.BIN`)
    slots = draw.DRDrawFontSlotTable()
    assert slots.resolve_font("FONTB.BIN") == "COMROM"
    st_before = draw.layout_vector_text_strokes("AB", "FONTB.BIN", 0.0, 0.0, 20.0, font_slots=slots)
    slots.swap_slot("FONTB.BIN", "COMSCR")
    assert slots.resolve_font("FONTB.BIN") == "COMSCR"
    st_after = draw.layout_vector_text_strokes("AB", "FONTB.BIN", 0.0, 0.0, 20.0, font_slots=slots)
    assert st_before != st_after

    # Special stroke glyph mappings: '#' == degree '\u00b0', '<'/'>' == smart quotes in Roman fonts
    assert draw.get_vector_font_glyph("SIMPROM", "#") == draw.get_vector_font_glyph("SIMPROM", "\u00b0")
    assert draw.get_vector_font_glyph("SIMPROM", "<") == draw.get_vector_font_glyph("SIMPROM", "\u201c")
    assert draw.get_vector_font_glyph("SIMPROM", ">") == draw.get_vector_font_glyph("SIMPROM", "\u201d")
    assert draw.get_vector_font_glyph("MATHSYM", "<") != draw.get_vector_font_glyph("SIMPROM", "<")

    # 5. True Opaque Hollow Fill vs. Transparent Open Fill
    doc_hf = draw.DrawDocument(width=260, height=140, snap_enabled=False)
    doc_hf.add_shape(draw.DrawShape("bg_blue", "rect", x=10, y=10, w=240, h=120, layer=0, fill_rgba=(0.1, 0.3, 0.9, 1.0)))
    doc_hf.add_shape(draw.DrawShape("open_box", "rect", x=25, y=25, w=80, h=80, layer=1, fill_rgba=None, hollow_fill=False))
    doc_hf.add_shape(draw.DrawShape("hollow_box", "rect", x=145, y=25, w=80, h=80, layer=1, fill_rgba=None, hollow_fill=True))
    surf_hf = draw.render_draw_surface(doc_hf, show_grid=False)
    # Inside open_box (65, 65): transparent -> blue backdrop shows through!
    assert _pixel_rgba(surf_hf, 65, 65)[2] > 180
    # Inside hollow_box (185, 65): opaque background white masks underlying blue!
    assert _pixel_rgba(surf_hf, 185, 65)[:3] == (255, 255, 255)
    hf_svg = tmp_path / "hollow.svg"
    draw.export_svg(doc_hf, hf_svg)
    hf_txt = hf_svg.read_text(encoding="utf-8")
    assert 'id="open_box"' in hf_txt and 'fill="none"' in hf_txt
    assert 'id="hollow_box"' in hf_txt and 'fill="#FFFFFF" fill-opacity="1.00"' in hf_txt

    # 6. 3-Mode LAYOUT, GRID Density Guard, 4-Sheet 11x17 Tiling & .PIX Retained-View Roundtrip
    doc_lay = draw.DrawDocument(grid_px=4, snap_enabled=True, zoom_pct=100)
    assert doc_lay.set_layout_mode("portrait") == (612.0, 792.0)
    assert doc_lay.set_layout_mode("landscape") == (792.0, 612.0)
    assert doc_lay.set_layout_mode("screen") == (800.0, 520.0)

    # GRID density guard: grid_px=4 at 50% zoom -> 2.0 screen px < 4.0 -> SNAP auto-disabled!
    assert doc_lay.effective_snap_enabled() is True
    doc_lay.set_zoom(50)
    assert doc_lay.effective_snap_enabled() is False
    un_snapped = doc_lay.add_shape(draw.DrawShape("free", "rect", x=13.5, y=17.25, w=40, h=20))
    assert (un_snapped.x, un_snapped.y) == (13.5, 17.25)

    # 4-Sheet 11x17 Tiling helper
    doc_11x17 = draw.DrawDocument(width=792.0, height=1224.0, snap_enabled=False)
    tiles = draw.compute_11x17_tiling(doc_11x17, overlap_pt=18.0)
    assert len(tiles) == 4
    assert {(t["row"], t["col"]) for t in tiles} == {(0, 0), (0, 1), (1, 0), (1, 1)}
    assert all(len(t["crop_marks"]) == 4 for t in tiles)

    # .PIX retained-view serialization + SHA-384 tamper rejection
    doc_lay.font_slots.swap_slot("FONTC.BIN", "INDGRE")
    doc_lay.set_layout_mode("portrait")
    pix_path = tmp_path / "retained.pix"
    pix_rec = draw.export_pix(doc_lay, pix_path, viewport_rect=(10.0, 20.0, 400.0, 300.0), active_tool="arc")
    assert pix_rec["format"] == "pix" and len(pix_rec["sha384"]) == 96
    reloaded_pix = draw.import_pix(pix_path)
    assert reloaded_pix.layout_mode == "portrait"
    assert reloaded_pix.font_slots.resolve_font("FONTC.BIN") == "INDGRE"
    assert reloaded_pix.metadata["pix_view"]["active_tool"] == "arc"
    assert reloaded_pix.metadata["pix_view"]["viewport_rect"] == [10.0, 20.0, 400.0, 300.0]

    bad_pix = tmp_path / "tampered.pix"
    bad_pix.write_text(pix_path.read_text(encoding="utf-8").replace("portrait", "landscape", 1), encoding="utf-8")
    with pytest.raises(ValueError, match="SHA-384"):
        draw.import_pix(bad_pix)


# ---------------------------------------------------------------------------
# 3. Studio Bridge Signed Chart, 32766 NDC Guard, Micron Aspect & v_bez (6/13)
# ---------------------------------------------------------------------------


def test_studio_bridge_signed_chart_ndc32766_micron_aspect_and_v_bez(tmp_path: Path) -> None:
    # 1. Signed negative values transfer intact (NO zero-clamping!)
    signed_ds = {
        "title": "Signed Delta Telemetry",
        "categories": ["Alpha", "Beta", "Gamma", "Delta"],
        "series": [{"name": "Shift", "values": [-24.5, 18.0, -8.2, 42.0]}],
    }
    res = bridge.export_graph_gem_and_img(signed_ds, tmp_path, stem="signed_chart")
    assert res["ok"] is True
    assert res["has_negative"] is True
    assert res["signed_values"] == [-24.5, 18.0, -8.2, 42.0]
    assert res["img_rle_complete"] is True
    # Confirm .GEM contains a vertical zero baseline line & negative bar labels
    gem_bytes = Path(res["gem_path"]).read_bytes()
    gem_meta = decode_gem_metafile(gem_bytes)
    assert gem_meta["eof_marker"] is True
    assert any("-24.5" in txt for txt in gem_meta["text_samples"])
    re_doc = read_gem_document(gem_bytes)
    assert any(obj["kind"] == "line" and obj["x1"] == obj["x2"] for obj in re_doc["objects"])

    # 2. 32766 NDC overflow guard
    assert bridge.GEM_NDC_MAX == 32766
    assert bridge.guard_ndc_coord(32767) == 32766
    assert bridge.guard_ndc_coord(99999.9) == 32766
    assert bridge.guard_ndc_coord(-50.0, allow_negative=False) == 0
    assert bridge.guard_ndc_coord(-40000.0, allow_negative=True) == -32766

    # 3. Physical micron aspect header helper
    hdr_sq = bridge.build_physical_micron_aspect_header(1000, 1000, page_width_mm=200.0, page_height_mm=200.0)
    assert hdr_sq["pixel_width_um"] == pytest.approx(200.0)
    assert hdr_sq["pixel_height_um"] == pytest.approx(200.0)
    assert hdr_sq["aspect_ratio"] == pytest.approx(1.0)
    assert hdr_sq["canvas_header"]["pageWidthMm10"] == 2000

    hdr_atari_med = bridge.build_physical_micron_aspect_header(640, 200, page_width_mm=240.0, page_height_mm=150.0)
    assert hdr_atari_med["aspect_ratio"] == pytest.approx(0.5, abs=1e-4)

    # 4. Native GEM 3.1 v_bez (opcode 6 / sub 13) with byte-packed (count+1)//2 flags
    for n_pts in (4, 5, 7, 8):
        flags_in = [(1 if i % 3 == 0 else 0) for i in range(n_pts)]
        for bo in ("le", "be"):
            packed = bridge.pack_v_bez_flags(flags_in, byte_order=bo)
            assert len(packed) == (n_pts + 1) // 2
            assert bridge.unpack_v_bez_flags(packed, n_pts, byte_order=bo) == flags_in

    segs = [
        ("M", (40.0, 120.0)),
        ("C", (120.0, 20.0, 240.0, 220.0, 340.0, 120.0)),
        ("Q", (420.0, 40.0, 500.0, 120.0)),
        ("L", (40000.0, 120.0)),  # triggers 32766 NDC overflow guard!
    ]
    vbez = bridge.export_bezier_segments_v_bez(segs, canvas_width=960, canvas_height=640)
    assert vbez["opcode"] == 6 and vbez["subcommand"] == 13
    assert vbez["point_count"] == 8  # M(1) + C(3) + Q->C(3) + L(1) = 8 vertices
    assert vbez["flag_word_count"] == (8 + 1) // 2 == 4
    assert max(p[0] for p in vbez["points"]) == 32766  # overflow strictly clamped!
    assert vbez["bez_flags"][0] == 1 and vbez["bez_flags"][3] == 1

    # Verify authentic .GEM binary round-trip & PyCairo VDI renderer execution!
    parsed = read_gem(vbez["gem_bytes"])
    vbez_recs = [r for r in parsed["records"] if r["command"] == 6 and r["subcommand"] == 13]
    assert len(vbez_recs) == 1
    assert len(vbez_recs[0]["points"]) == 8
    assert len(vbez_recs[0]["integers"]) == 4

    vdi_doc = parse_gem_metafile_bytes(vbez["gem_bytes"], source_name="vbez_test.gem")
    surf_v = cairo.ImageSurface(cairo.FORMAT_ARGB32, 480, 320)
    stats = render_gem_metafile_to_context(cairo.Context(surf_v), vdi_doc, 480, 320)
    assert stats["primitives_drawn"] >= 1
    assert _nonwhite_count(surf_v) > 20
