"""Clean-Room 10-Type Interactive Graph Gallery Engine for GEM Workbench.

Projects live SHA-384 GEM telemetry (`LiveHudTracker`, `events`, and
`OnlineLinearRegression`) into ten classic analytical chart formats inspired by
1987 technical presentation graphics, with 100% original procedural PyCairo
rendering, zero fabricated data, and zero external dependencies:

  1. ``pie``       - Pie Chart (2D / Enhanced 3D extruded, exploded lead slice)
  2. ``line``      - Line Graph (multi-series markers, Standard / Accumulate, OLS)
  3. ``area``      - Area Graph (stacked / standard / 100% / Enhanced 3D ribbons)
  4. ``scatter``   - Scatter Graph (X/Y sharpness vs. accuracy + OLS regression)
  5. ``vbar``      - Vertical Bar (Clustered / Stacked, 2D / Enhanced 3D bevels)
  6. ``hbar``      - Horizontal Bar (wide left-margin model leaderboard)
  7. ``line_bar``  - Line and Bar (default: Accuracy % bars + Phi_4 sharpness line)
  8. ``bar_3d``    - 3D Bar Graph (true isometric depth-layered bar matrix)
  9. ``symbol``    - Symbol Chart (ISOTYPE clipped vector instrument glyph rows)
 10. ``map``       - Map Chart (5-range statistical choropleth model-family map)

Constitutional Axiom:
  measurement != evidence != belief update != action
"""
from __future__ import annotations

from dataclasses import dataclass, field
import csv
import hashlib
import io
import json
import math
from pathlib import Path
import re
import struct
from typing import Any, Callable, Mapping, Sequence

import cairo

from .gem_graph_math import (
    ols_with_confidence_band as _ols_with_confidence_band,
    spearman_rank_correlation as _spearman_rank_correlation,
    theil_sen_regression as _theil_sen_regression,
    wilson_score_ci as _wilson_score_ci,
)
from .gem_graph_optical_studio import (
    FONT_MONO as _OPT_FONT_MONO,
    FONT_SANS as _OPT_FONT_SANS,
    OBS_BG as _OBS_BG,
    OBS_INK as _OBS_INK,
    OBS_MUTED as _OBS_MUTED,
    OBS_STAGE as _OBS_STAGE,
    draw_brand_lockup as _draw_brand_lockup,
    draw_glass_callout_pill as _draw_glass_callout_pill,
    draw_glass_panel as _draw_glass_panel,
    draw_kpi_rail as _draw_kpi_rail,
    draw_obsidian_studio_frame as _draw_obsidian_studio_frame,
    draw_optical_3d_prism as _draw_optical_3d_prism,
    draw_optical_area_band as _draw_optical_area_band,
    draw_optical_ci_whisker as _draw_optical_ci_whisker,
    draw_optical_confidence_band as _draw_optical_confidence_band,
    draw_optical_glyph_unit as _draw_optical_glyph_unit,
    draw_optical_hbar as _draw_optical_hbar,
    draw_optical_line_series as _draw_optical_line_series,
    draw_optical_map_tile as _draw_optical_map_tile,
    draw_optical_node as _draw_optical_node,
    draw_optical_pie_wedge as _draw_optical_pie_wedge,
    draw_optical_robust_line as _draw_optical_robust_line,
    draw_optical_spectrum_bar as _draw_optical_spectrum_bar,
    draw_optical_stick_impulse as _draw_optical_stick_impulse,
    draw_optical_vbar as _draw_optical_vbar,
    draw_pill_chip as _draw_pill_chip,
    render_plate_automaton as _render_plate_automaton,
    render_plate_epistemic_tiers as _render_plate_epistemic_tiers,
    render_plate_slice_matrix as _render_plate_slice_matrix,
    render_plate_topology as _render_plate_topology,
    resolve_tone as _resolve_optical_tone,
    rrect as _optical_rrect,
)
from .gem_uniform_graphs import (
    TOMOGRAPHY_PLATE_SPECS,
    TOMOGRAPHY_SWEEP_SPECS,
    UNIFORM_DASHBOARD_SPECS,
    UNIFORM_GRAPH_CONTRACT,
    UNIFORM_MATH_SPECS,
    collect_math_kloster_martingale_plate,
    collect_math_mcnemar_plate,
    collect_math_reliability_plate,
    collect_optics_simplex_graph,
    collect_optics_trajectory_graph,
    collect_sunburst_outcomes_graph,
    collect_tomography_plate,
    collect_tomography_sweep_graph,
    export_uniform_graphs_bundle,
    seal_uniform_graph_dataset,
)
from .live_hud import LiveHudTracker
from .telemetry_stats import OnlineLinearRegression

CONSTITUTIONAL_FLAGS: dict[str, bool] = {
    "advisory_only": True,
    "clinical_action_authorized": False,
    "cure_claim": False,
    "wet_lab_validation_required": True,
    "sentience_claimed": False,
    "zoe_clone_claimed": False,
    "l5_agi_qualified": False,
}

# 7 DR Graph Jun 1983 Periodic Calendar Axes
PERIODIC_AXIS_MODES: dict[str, tuple[str, ...]] = {
    "days_3_ms": ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"),
    "days_1_ms": ("M", "T", "W", "T", "F", "S", "S"),
    "days_3_mf": ("Mon", "Tue", "Wed", "Thu", "Fri"),
    "days_1_mf": ("M", "T", "W", "T", "F"),
    "months_3": ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"),
    "months_1": ("J", "F", "M", "A", "M", "J", "J", "A", "S", "O", "N", "D"),
    "quarters": ("Q1", "Q2", "Q3", "Q4"),
}

VALID_CURVE_TYPES: tuple[str, ...] = ("line", "bar", "step", "stick", "scatter")
VALID_AXIS_SCALES: tuple[str, ...] = ("linear", "log_int", "log_dec")


def generate_periodic_axis_labels(
    mode: str,
    period_start: int | str = 0,
    count: int = 7,
) -> list[str]:
    """Generate cyclic DR Graph calendar axis labels for any of the 7 periodic modes."""
    key = str(mode or "").strip().lower()
    if key not in PERIODIC_AXIS_MODES:
        raise ValueError(
            f"Unknown periodic axis mode {mode!r}; expected one of {tuple(PERIODIC_AXIS_MODES.keys())}"
        )
    cycle = PERIODIC_AXIS_MODES[key]
    n_cyc = len(cycle)
    n_out = max(0, int(count))
    if isinstance(period_start, str):
        needle = period_start.strip().lower()
        start_idx = next((i for i, lbl in enumerate(cycle) if lbl.lower() == needle), None)
        if start_idx is None:
            try:
                start_idx = int(needle) % n_cyc
            except ValueError as exc:
                raise ValueError(
                    f"Unknown period_start {period_start!r} for periodic mode {key!r}"
                ) from exc
    else:
        start_idx = int(period_start) % n_cyc
    return [cycle[(start_idx + i) % n_cyc] for i in range(n_out)]


def project_log10_axis(
    value: float,
    v_min: float,
    v_max: float,
    origin_px: float,
    span_px: float,
    *,
    invert: bool = True,
) -> float:
    """Exact DR Graph log10 coordinate projection (`y_log = y_b - H * (log10(v)-log10(min))/(log10(max)-log10(min))`)."""
    v = float(value)
    lo = float(v_min)
    hi = float(v_max)
    if v <= 0.0 or lo <= 0.0 or hi <= lo:
        raise ValueError(f"Log10 projection requires 0 < v_min < v_max and value > 0; got v={v}, min={lo}, max={hi}")
    frac = (math.log10(v) - math.log10(lo)) / (math.log10(hi) - math.log10(lo))
    if invert:
        return float(origin_px) - float(span_px) * frac
    return float(origin_px) + float(span_px) * frac


def format_dr_graph_tick(val: float, axis_span: float, unit: str = "") -> str:
    """Format tick label honoring DR Graph Jun 1983 auto-decimal `< 5` rule."""
    span = abs(float(axis_span))
    v = 0.0 if abs(float(val)) < 1e-12 else float(val)
    if span < 5.0:
        return f"{v:.1f}{unit}"
    if abs(v - round(v)) < 0.05:
        return f"{int(round(v))}{unit}"
    return f"{v:.1f}{unit}"


def _format_log_tick(val: float, mode: str, unit: str = "") -> str:
    if mode == "log_dec":
        if val >= 1.0:
            return f"{val:.1f}{unit}"
        exp = max(1, int(math.ceil(-math.log10(max(val, 1e-12)))))
        return f"{val:.{min(6, exp)}f}{unit}"
    # log_int: crisp integer powers of 10 or scientific notation for very large/small decades
    if 1.0 <= val <= 1e5 and abs(val - round(val)) < 1e-6:
        return f"{int(round(val))}{unit}"
    if 1e-3 <= val < 1.0:
        exp = max(1, int(math.ceil(-math.log10(val))))
        return f"{val:.{exp}f}{unit}"
    return f"1e{int(round(math.log10(val)))}{unit}"


def generate_log_ticks(
    v_min: float,
    v_max: float,
    *,
    mode: str = "log_int",
    ticks_per_label: int = 1,
    unit: str = "",
) -> dict[str, Any]:
    """Generate exact log10 decade major ticks and minor sub-ticks across `[v_min, v_max]`."""
    lo = max(1e-12, float(v_min))
    hi = max(lo * 10.0 ** 0.1, float(v_max))
    k_min = int(math.floor(math.log10(lo) + 1e-12))
    k_max = int(math.ceil(math.log10(hi) - 1e-12))
    if k_max <= k_min:
        k_max = k_min + 1
    snapped_min = 10.0 ** k_min
    snapped_max = 10.0 ** k_max
    major_vals = [10.0 ** k for k in range(k_min, k_max + 1)]
    major_labels = [_format_log_tick(v, mode, unit=unit) for v in major_vals]
    minor_vals: list[float] = []
    tpl = max(1, int(ticks_per_label))
    for k in range(k_min, k_max):
        base = 10.0 ** k
        # Classic logarithmic decade sub-ticks (2..9) or subsampled by ticks_per_label
        if tpl == 1:
            sub_mults = (2, 3, 4, 5, 6, 7, 8, 9)
        elif tpl == 2:
            sub_mults = (5,)
        elif tpl == 4:
            sub_mults = (2, 5, 8)
        else:
            sub_mults = (2, 3, 4, 5, 6, 7, 8, 9)
        for m in sub_mults:
            mv = m * base
            if snapped_min < mv < snapped_max:
                minor_vals.append(mv)
    return {
        "min": snapped_min,
        "max": snapped_max,
        "major_values": major_vals,
        "major_labels": major_labels,
        "minor_values": minor_vals,
    }

# ---------------------------------------------------------------------------
# Theme-Neutral GTK CSS (Zero `background-color`, Zero Forbidden Surface Hexes)
# ---------------------------------------------------------------------------

GRAPH_GALLERY_CSS: str = """
.gem-gg-bar {
    padding: 4px 8px;
    border-bottom: 1px solid alpha(@theme_fg_color, 0.12);
}
.gem-gg-btn {
    padding: 4px 9px;
    border-radius: 7px;
    border: 1px solid alpha(@theme_fg_color, 0.15);
    background: alpha(@theme_fg_color, 0.04);
    background-image: none;
    box-shadow: none;
    font-size: 12px;
}
.gem-gg-btn:hover {
    background: alpha(@theme_fg_color, 0.10);
    border-color: alpha(@theme_fg_color, 0.28);
}
.gem-gg-btn-active {
    border-color: #3B82F6;
    background: alpha(#3B82F6, 0.18);
    font-weight: 700;
}
.gem-gg-tile {
    padding: 8px 6px 6px 6px;
    border-radius: 9px;
    border: 1px solid alpha(@theme_fg_color, 0.12);
    background: alpha(@theme_fg_color, 0.03);
    background-image: none;
    box-shadow: none;
    min-width: 92px;
}
.gem-gg-tile:hover {
    background: alpha(@theme_fg_color, 0.10);
    border-color: alpha(@theme_fg_color, 0.28);
}
.gem-gg-tile-active {
    border-color: #3B82F6;
    background: alpha(#3B82F6, 0.20);
}
.gem-gg-tile-rec {
    border-color: alpha(#EC4899, 0.65);
}
.gem-gg-tile-lbl {
    font-size: 11px;
    font-weight: 600;
}
.gem-gg-rec-tag {
    font-size: 9px;
    font-weight: 700;
    color: #EC4899;
}
.gem-gg-readout {
    padding: 4px 10px;
    border-top: 1px solid alpha(@theme_fg_color, 0.10);
    font-size: 11px;
    opacity: 0.85;
}
"""

# ---------------------------------------------------------------------------
# Declarative Graph Type & Dataset Lens Catalogs
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class GemGraphSpec:
    """Declarative metadata for one of the 10 Graph Gallery chart types."""

    id: str
    label: str
    short_label: str
    row: int
    col: int
    description: str


GEM_GRAPH_TYPES: tuple[GemGraphSpec, ...] = (
    GemGraphSpec("pie", "Pie Chart", "Pie", 0, 0, "Proportional outcome or model share with 2D or Enhanced 3D depth."),
    GemGraphSpec("line", "Line Graph", "Line", 0, 1, "Multi-series trajectory with geometric markers, Accumulate, and OLS fit."),
    GemGraphSpec("area", "Area Graph", "Area", 0, 2, "Filled bands showing stacked composition, cumulative mass, or 3D ribbons."),
    GemGraphSpec("scatter", "Scatter Graph", "Scatter", 0, 3, "X/Y sharpness vs. accuracy correlation with Online OLS fit and R^2."),
    GemGraphSpec("vbar", "Vertical Bar", "V. Bar", 0, 4, "Clustered or Stacked vertical columns with 2D or Enhanced 3D bevels."),
    GemGraphSpec("hbar", "Horizontal Bar", "H. Bar", 1, 0, "Wide left-margin ranked model leaderboard without clipped names."),
    GemGraphSpec("line_bar", "Line and Bar", "Line+Bar", 1, 1, "Accuracy % columns paired with Phi_4 sharpness line to spot overconfident errors."),
    GemGraphSpec("bar_3d", "3D Bar Graph", "3D Bar", 1, 2, "Isometric depth-layered matrix across models and calibration metrics."),
    GemGraphSpec("symbol", "Symbol Chart", "Symbol", 1, 3, "ISOTYPE unit-symbol rows with clean-room clipped vector glyphs."),
    GemGraphSpec("map", "Map Chart", "Map", 1, 4, "5-range statistical choropleth across model families with vertical range key."),
)

GEM_GRAPH_BY_ID: dict[str, GemGraphSpec] = {g.id: g for g in GEM_GRAPH_TYPES}

EXTENDED_GRAPH_TYPES: tuple[GemGraphSpec, ...] = (
    GemGraphSpec(
        "deviation_bar",
        "Deviation Bar",
        "Dev. Bar",
        2,
        0,
        "Positive and negative shifts plotted around an arbitrary baseline value.",
    ),
    GemGraphSpec(
        "step",
        "Step Graph",
        "Step",
        2,
        1,
        "DR Graph staircase/CDF/strata chart with crisp horizontal-then-vertical jumps.",
    ),
    GemGraphSpec(
        "stick",
        "Stick Graph",
        "Stick",
        2,
        2,
        "DR Graph impulse/stem chart ideal for plotting p(x) against threshold tau for A_tau(p).",
    ),
    GemGraphSpec(
        "text_only",
        "Text Card",
        "Text",
        2,
        3,
        "DR Graph annotation/title card composable standalone or inside Multi-Graph layouts.",
    ),
    GemGraphSpec(
        "mixed",
        "Mixed Curves",
        "Mixed",
        2,
        4,
        "DR Graph up-to-5 mixed curve combination (line|bar|step|stick|scatter) with partial bar clustering.",
    ),
    GemGraphSpec(
        "topology",
        "Residual Topology",
        "Topology",
        3,
        0,
        "Nuclide Obsidian Optical Transformer Residual Stream, Multi-Head Attention & SwiGLU Topology plate.",
    ),
    GemGraphSpec(
        "automaton",
        "Safety Automaton",
        "Automaton",
        3,
        1,
        "Nuclide Obsidian Optical Halbwachs synchronous preemption automaton with pre(state) causal delay.",
    ),
    GemGraphSpec(
        "epistemic_tiers",
        "Epistemic Tiers",
        "3-Tier",
        3,
        2,
        "Nuclide Obsidian Optical Entry 015 3-tier epistemic honesty boundary (gamma_ID = 1 vs 0).",
    ),
    GemGraphSpec(
        "slice_matrix",
        "3-Plane Tomography",
        "3-Plane",
        3,
        3,
        "Nuclide Obsidian Optical synchronized Axial, Coronal, and Sagittal 16x16 tomography slice matrices.",
    ),
)
GEM_ALL_GRAPH_BY_ID: dict[str, GemGraphSpec] = {
    **GEM_GRAPH_BY_ID,
    **{g.id: g for g in EXTENDED_GRAPH_TYPES},
}


@dataclass(frozen=True)
class GemDatasetLensSpec:
    """Declarative metadata for one live telemetry projection lens."""

    id: str
    label: str
    description: str


GEM_GRAPH_DATASETS: tuple[GemDatasetLensSpec, ...] = (
    GemDatasetLensSpec(
        "models_accuracy",
        "Models & Calibration",
        "Per-model Accuracy %, Phi_4 sharpness, A_tau support, and outcome counts.",
    ),
    GemDatasetLensSpec(
        "step_trajectory",
        "Step Trajectory",
        "Chronological rolling accuracy, Phi_4 sharpness, and A_tau across steps.",
    ),
    GemDatasetLensSpec(
        "calibration_scatter",
        "Sharpness vs. Outcome",
        "Per-probe and binned Phi_4 sharpness vs. observed accuracy with OLS fit.",
    ),
    GemDatasetLensSpec(
        "outcome_mix",
        "Outcomes & Phases",
        "Aggregate Verified Correct, Overconfident Error, Uncertain Error, and Abstention mix.",
    ),
)

GEM_DATASET_BY_ID: dict[str, GemDatasetLensSpec] = {d.id: d for d in GEM_GRAPH_DATASETS}

DEFAULT_GRAPH_PREFS: dict[str, Any] = {
    "graph_type": "line_bar",
    "dataset": "models_accuracy",
    "enhanced_3d": False,
    "bar_mode": "clustered",  # "clustered" | "stacked"
    "line_accumulate": False,
    "value_mode": "actual",  # "actual" | "percent" | "hide"
    "label_mode": "near",  # "near" | "legend" | "hide"
    "show_grid": True,
    "grid_x_style": "none",  # "none" | "dotted" | "dashed" | "solid"
    "grid_y_style": "dashed",  # "none" | "dotted" | "dashed" | "solid"
    "axis_auto": True,
    "x_min": None,
    "x_max": None,
    "x_step": None,
    "y_min": None,
    "y_max": None,
    "y_step": None,
    "x_cross_y": None,
    "y_cross_x": None,
    "exploded_slices": (),
    "pie_consolidate_pct": 0.0,
    "map_range_mode": "auto_5band",  # "auto_5band" | "fixed_100"
    "normalize_100": False,
    "excluded_rows": (),
    "excluded_series": (),
    "flip_data": False,
    "magnify_2x": False,
    "hide_controls": False,
    "palette_mode": "auto",  # "auto" | "optical" | "litho_87"
    "symbol_orient": "horizontal",  # "horizontal" | "vertical"
}


def _opt_float(val: Any) -> float | None:
    if val is None or val == "":
        return None
    try:
        f = float(val)
        return None if math.isnan(f) or math.isinf(f) else f
    except Exception:
        return None


def normalize_graph_prefs(raw: Mapping[str, Any] | None) -> dict[str, Any]:
    """Validate and return a clean graph preference dictionary."""
    src = dict(raw or {})
    gt = str(src.get("graph_type") or DEFAULT_GRAPH_PREFS["graph_type"]).strip()
    if gt not in GEM_ALL_GRAPH_BY_ID:
        gt = str(DEFAULT_GRAPH_PREFS["graph_type"])
    ds = str(src.get("dataset") or DEFAULT_GRAPH_PREFS["dataset"]).strip()
    if ds not in GEM_DATASET_BY_ID:
        ds = str(DEFAULT_GRAPH_PREFS["dataset"])
    bar_mode = str(src.get("bar_mode") or "clustered").strip().lower()
    if bar_mode not in ("clustered", "stacked"):
        bar_mode = "clustered"
    value_mode = str(src.get("value_mode") or "actual").strip().lower()
    if value_mode not in ("actual", "percent", "hide"):
        value_mode = "actual"
    label_mode = str(src.get("label_mode") or "near").strip().lower()
    if label_mode not in ("near", "legend", "hide"):
        label_mode = "near"
    palette_mode = str(src.get("palette_mode") or "auto").strip().lower()
    if palette_mode not in ("auto", "optical", "litho_87"):
        palette_mode = "auto"
    sym_orient = str(src.get("symbol_orient") or "horizontal").strip().lower()
    if sym_orient not in ("horizontal", "vertical"):
        sym_orient = "horizontal"
    show_grid = bool(src.get("show_grid", True))
    gx = str(src.get("grid_x_style") or ("none")).strip().lower()
    if gx not in ("none", "dotted", "dashed", "solid"):
        gx = "none"
    gy_default = "dashed" if show_grid else "none"
    gy = str(src.get("grid_y_style") or gy_default).strip().lower()
    if gy not in ("none", "dotted", "dashed", "solid"):
        gy = gy_default
    if "show_grid" in src and "grid_y_style" not in src:
        gy = "dashed" if show_grid else "none"
    map_rm = str(src.get("map_range_mode") or "auto_5band").strip().lower()
    if map_rm not in ("auto_5band", "fixed_100"):
        map_rm = "auto_5band"
    raw_exp = src.get("exploded_slices") or ()
    exploded = tuple(sorted({int(i) for i in raw_exp if isinstance(i, int) and i >= 0}))
    try:
        pie_pct = max(0.0, min(25.0, float(src.get("pie_consolidate_pct", 0.0) or 0.0)))
    except Exception:
        pie_pct = 0.0
    ex_rows = tuple(str(x) for x in (src.get("excluded_rows") or ()) if str(x).strip())
    ex_ser = tuple(str(x) for x in (src.get("excluded_series") or ()) if str(x).strip())
    return {
        "graph_type": gt,
        "dataset": ds,
        "enhanced_3d": bool(src.get("enhanced_3d", False)),
        "bar_mode": bar_mode,
        "line_accumulate": bool(src.get("line_accumulate", False)),
        "value_mode": value_mode,
        "label_mode": label_mode,
        "show_grid": show_grid,
        "grid_x_style": gx,
        "grid_y_style": gy,
        "axis_auto": bool(src.get("axis_auto", True)),
        "x_min": _opt_float(src.get("x_min")),
        "x_max": _opt_float(src.get("x_max")),
        "x_step": _opt_float(src.get("x_step")),
        "y_min": _opt_float(src.get("y_min")),
        "y_max": _opt_float(src.get("y_max")),
        "y_step": _opt_float(src.get("y_step")),
        "x_cross_y": _opt_float(src.get("x_cross_y")),
        "y_cross_x": _opt_float(src.get("y_cross_x")),
        "exploded_slices": exploded,
        "pie_consolidate_pct": pie_pct,
        "map_range_mode": map_rm,
        "normalize_100": bool(src.get("normalize_100", False)),
        "excluded_rows": ex_rows,
        "excluded_series": ex_ser,
        "flip_data": bool(src.get("flip_data", False)),
        "magnify_2x": bool(src.get("magnify_2x", False)),
        "hide_controls": bool(src.get("hide_controls", False)),
        "palette_mode": palette_mode,
        "symbol_orient": sym_orient,
    }


def apply_data_window_transforms(
    dataset: Mapping[str, Any], opts: Mapping[str, Any]
) -> dict[str, Any]:
    """Apply non-destructive Ch. 5 Data Window transforms (Plot/Don't Plot & Flip Data)."""
    ds = dict(dataset)
    if not ds.get("has_data"):
        return ds
    ex_rows = set(opts.get("excluded_rows") or ())
    ex_ser = set(opts.get("excluded_series") or ())
    flip = bool(opts.get("flip_data", False))

    cats = list(ds.get("categories") or [])
    fulls = list(ds.get("full_labels") or cats)
    series = [dict(s, values=list(s.get("values") or [])) for s in (ds.get("series") or [])]
    stacked = [dict(s, values=list(s.get("values") or [])) for s in (ds.get("stacked_series") or [])]

    # 1. Non-destructive Row Plot/Don't Plot filtering
    if ex_rows and cats:
        keep_idx = [
            i for i in range(len(cats))
            if cats[i] not in ex_rows and (i >= len(fulls) or fulls[i] not in ex_rows)
        ]
        if keep_idx:
            cats = [cats[i] for i in keep_idx]
            fulls = [fulls[i] for i in keep_idx if i < len(fulls)]
            for s in series:
                s["values"] = [s["values"][i] for i in keep_idx if i < len(s["values"])]
            for s in stacked:
                s["values"] = [s["values"][i] for i in keep_idx if i < len(s["values"])]
            if ds.get("pie_slices"):
                kept_pie = [
                    sl for sl in ds["pie_slices"]
                    if str(sl.get("label") or "") not in ex_rows and str(sl.get("full_label") or "") not in ex_rows
                ]
                if kept_pie:
                    ds["pie_slices"] = kept_pie
            if ds.get("scatter_points"):
                kept_pts = [
                    pt for pt in ds["scatter_points"]
                    if str(pt.get("label") or "") not in ex_rows and str(pt.get("full_label") or "") not in ex_rows
                ]
                if kept_pts:
                    ds["scatter_points"] = kept_pts

    # 2. Non-destructive Series/Column Plot/Don't Plot filtering
    if ex_ser and series:
        kept_ser = [s for s in series if str(s.get("name") or "") not in ex_ser]
        if kept_ser:
            series = kept_ser
    if ex_ser and stacked:
        kept_st = [s for s in stacked if str(s.get("name") or "") not in ex_ser]
        if kept_st:
            stacked = kept_st

    # 3. Chapter 5 Flip Data (transpose categories <-> series)
    if flip and cats and series:
        new_cats = [str(s.get("name") or f"S{i+1}") for i, s in enumerate(series)]
        new_fulls = list(new_cats)
        new_series: list[dict[str, Any]] = []
        for ci, c_lbl in enumerate(cats):
            vals = [
                (None if (ci >= len(s["values"]) or s["values"][ci] is None) else float(s["values"][ci]))
                for s in series
            ]
            new_series.append({"name": c_lbl, "values": vals, "unit": str(series[0].get("unit") or "")})
        cats, fulls, series = new_cats, new_fulls, new_series
        stacked = list(new_series)
        ds["subtitle"] = (str(ds.get("subtitle") or "") + " | Flipped Data").strip(" |")

    ds["categories"] = cats
    ds["full_labels"] = fulls
    ds["series"] = series
    ds["stacked_series"] = stacked
    return ds


def _is_missing_token(raw: Any) -> bool:
    if raw is None:
        return True
    if isinstance(raw, float) and (math.isnan(raw) or math.isinf(raw)):
        return True
    s = str(raw).strip().lower()
    return s in ("", "-", "--", "na", "n/a", "nan", "null", "none", "error", ".")


def _build_imported_graph_dataset(
    headers: Sequence[str],
    rows: Sequence[tuple[str, list[float | None]]],
    *,
    dataset_id: str,
    session_id: str,
    title: str,
    fmt_label: str,
) -> dict[str, Any]:
    """Assemble a GEM graph dataset dict preserving explicit `None` missing-data gaps."""
    if len(headers) < 2 or not rows:
        raise ValueError(f"{fmt_label} requires a header row and at least 1 data row with 2+ columns.")
    cats = [shorten_model_label(lbl, max_len=18) for lbl, _ in rows]
    fulls = [lbl for lbl, _ in rows]
    n_cols = len(headers) - 1
    cols: list[list[float | None]] = [[] for _ in range(n_cols)]
    for _lbl, vals in rows:
        for ci in range(n_cols):
            cols[ci].append(vals[ci] if ci < len(vals) else None)

    series: list[dict[str, Any]] = []
    max_abs = 0.0
    has_neg = False
    for name, vals in zip(headers[1:], cols):
        present = [float(v) for v in vals if v is not None]
        cmax = max((abs(v) for v in present), default=0.0)
        if any(v < 0.0 for v in present):
            has_neg = True
        max_abs = max(max_abs, cmax)
        unit = "%" if ("%" in name or (not has_neg and present and max(present) <= 100.0 and "%" in str(headers))) else ""
        if "%" in name:
            unit = "%"
        series.append({"name": name, "values": vals, "unit": unit})

    pie_slices = [
        {
            "label": cats[i],
            "full_label": fulls[i],
            "value": abs(float(cols[0][i])),
            "signed_value": float(cols[0][i]),
            "detail": f"{float(cols[0][i]):.2f}",
        }
        for i in range(len(cats))
        if cols[0][i] is not None and abs(float(cols[0][i])) > 0.0
    ]
    scatter_pts: list[dict[str, Any]] = []
    if len(cols) >= 2:
        for i in range(len(cats)):
            if cols[0][i] is not None and cols[1][i] is not None:
                scatter_pts.append(
                    {
                        "label": cats[i],
                        "full_label": fulls[i],
                        "x": float(cols[0][i]),
                        "y": float(cols[1][i]),
                        "n": 1,
                        "family": classify_model_family(fulls[i]),
                        "overconfident": False,
                    }
                )
    c0_present = [float(v) for v in cols[0] if v is not None]
    c1_present = [float(v) for v in (cols[1] if len(cols) > 1 else cols[0]) if v is not None]
    missing_count = sum(1 for col in cols for v in col if v is None)
    return seal_uniform_graph_dataset(
        {
            "dataset_id": dataset_id,
            "session_id": session_id,
            "title": title,
            "subtitle": f"External {fmt_label} import ({len(cats)} rows x {len(series)} series, {missing_count} missing)",
            "total_events": len(cats),
            "graded_models": len(cats),
            "total_models": len(cats),
            "has_phi4": False,
            "has_data": True,
            "missing_count": missing_count,
            "unit": series[0]["unit"],
            "y_max": _nice_max(max(1.0, max_abs) * 1.05, is_pct=(series[0]["unit"] == "%")),
            "categories": cats,
            "full_labels": fulls,
            "series": series,
            "stacked_series": list(series),
            "pie_slices": pie_slices,
            "scatter_points": scatter_pts,
            "scatter_x_label": headers[1],
            "scatter_y_label": headers[2] if len(headers) > 2 else headers[1],
            "scatter_x_range": (min(0.0, min(c0_present, default=0.0)), _nice_max(max(c0_present, default=100.0))),
            "scatter_y_range": (min(0.0, min(c1_present, default=0.0)), _nice_max(max(c1_present, default=100.0))),
            "scatter_ols": {"n": 0.0, "slope": 0.0, "intercept": 0.0, "r_squared": 0.0},
            "scatter_diag": False,
            "family_regions": [],
        },
        source_provenance=f"External {fmt_label} Import ({len(cats)} rows x {len(series)} series) · GEM Native Graphs",
        badges=[(f"{fmt_label} IMPORT", "blue"), (f"{len(cats)} ROWS", "neutral"), ("SHA-384 SEALED", "ok")],
    )


def load_csv_graph_dataset(
    csv_source: str | Path,
    *,
    title: str = "Imported CSV Data",
    preserve_missing: bool = False,
) -> dict[str, Any]:
    """Import an external `.CSV` table cleanly into GEM's Graph schema."""
    p = Path(csv_source) if isinstance(csv_source, Path) or (isinstance(csv_source, str) and "\n" not in csv_source and Path(csv_source).exists()) else None
    text = p.read_text(encoding="utf-8", errors="replace") if p is not None else str(csv_source)
    rows = [r for r in csv.reader(io.StringIO(text)) if any(cell.strip() for cell in r)]
    if len(rows) < 2 or len(rows[0]) < 2:
        raise ValueError("CSV requires a header row and at least 1 data row with 2+ columns.")
    headers = [h.strip() or f"Col {i}" for i, h in enumerate(rows[0])]
    if preserve_missing:
        parsed_rows: list[tuple[str, list[float | None]]] = []
        for row in rows[1:]:
            lbl = str(row[0]).strip()
            if not lbl:
                continue
            vals: list[float | None] = []
            for ci in range(len(headers) - 1):
                raw_v = row[ci + 1].strip() if (ci + 1) < len(row) else ""
                if _is_missing_token(raw_v):
                    vals.append(None)
                else:
                    try:
                        vals.append(float(raw_v.rstrip("%")))
                    except ValueError:
                        vals.append(None)
            parsed_rows.append((lbl, vals))
        return _build_imported_graph_dataset(
            headers,
            parsed_rows,
            dataset_id="csv_import",
            session_id=p.name if p is not None else "csv_import",
            title=title if title else (p.stem if p is not None else "Imported CSV"),
            fmt_label="CSV",
        )
    cats: list[str] = []
    fulls: list[str] = []
    cols: list[list[float]] = [[] for _ in headers[1:]]
    for row in rows[1:]:
        lbl = str(row[0]).strip()
        if not lbl:
            continue
        cats.append(shorten_model_label(lbl, max_len=18))
        fulls.append(lbl)
        for ci in range(len(cols)):
            raw_v = row[ci + 1].strip().rstrip("%") if (ci + 1) < len(row) else "0"
            try:
                cols[ci].append(float(raw_v))
            except ValueError:
                cols[ci].append(0.0)
    if not cats:
        raise ValueError("CSV contains zero valid data rows.")
    series = []
    max_v = 0.0
    for name, vals in zip(headers[1:], cols):
        max_v = max(max_v, max(vals, default=0.0))
        unit = "%" if "%" in name or max_v <= 100.0 else ""
        series.append({"name": name, "values": vals, "unit": unit})
    pie_slices = [
        {"label": cats[i], "full_label": fulls[i], "value": max(0.0, cols[0][i]), "detail": f"{cols[0][i]:.1f}"}
        for i in range(len(cats))
        if cols[0][i] > 0
    ]
    scatter_pts = []
    if len(cols) >= 2:
        for i in range(len(cats)):
            scatter_pts.append(
                {
                    "label": cats[i],
                    "full_label": fulls[i],
                    "x": cols[0][i],
                    "y": cols[1][i],
                    "n": 1,
                    "family": classify_model_family(fulls[i]),
                    "overconfident": False,
                }
            )
    return seal_uniform_graph_dataset(
        {
            "dataset_id": "csv_import",
            "session_id": p.name if p is not None else "csv_import",
            "title": title if title else (p.stem if p is not None else "Imported CSV"),
            "subtitle": f"External CSV import ({len(cats)} rows x {len(series)} series)",
            "total_events": len(cats),
            "graded_models": len(cats),
            "total_models": len(cats),
            "has_phi4": False,
            "has_data": True,
            "unit": series[0]["unit"],
            "y_max": _nice_max(max_v * 1.05, is_pct=(series[0]["unit"] == "%")),
            "categories": cats,
            "full_labels": fulls,
            "series": series,
            "stacked_series": list(series),
            "pie_slices": pie_slices,
            "scatter_points": scatter_pts,
            "scatter_x_label": headers[1],
            "scatter_y_label": headers[2] if len(headers) > 2 else headers[1],
            "scatter_x_range": (0.0, _nice_max(max(cols[0], default=100.0))),
            "scatter_y_range": (0.0, _nice_max(max(cols[1] if len(cols) > 1 else cols[0], default=100.0))),
            "scatter_ols": {"n": 0.0, "slope": 0.0, "intercept": 0.0, "r_squared": 0.0},
            "scatter_diag": False,
            "family_regions": [],
        },
        source_provenance=f"External CSV Import ({len(cats)} rows x {len(series)} series) · GEM Native Graphs",
        badges=[("CSV IMPORT", "blue"), (f"{len(cats)} ROWS", "neutral"), ("SHA-384 SEALED", "ok")],
    )


# ---------------------------------------------------------------------------
# Lotus 1-2-3 (.WKS), VisiCalc (.DIF), and Column-Aligned (.PRN) Importers
# ---------------------------------------------------------------------------

_WKS_OP_BOF = 0x0000
_WKS_OP_EOF = 0x0001
_WKS_OP_BLANK = 0x000C
_WKS_OP_INTEGER = 0x000D
_WKS_OP_NUMBER = 0x000E
_WKS_OP_LABEL = 0x000F
_WKS_OP_FORMULA = 0x0010


def build_wks_bytes(
    headers: Sequence[str],
    rows: Sequence[Sequence[Any]],
    *,
    version: int = 0x0404,
) -> bytes:
    """Encode a table into authentic Lotus 1-2-3 `.WKS` binary BOF/INTEGER/NUMBER/LABEL/EOF records."""
    buf = bytearray()
    # BOF (0x0000, len=2, version=0x0404)
    buf.extend(struct.pack("<HHH", _WKS_OP_BOF, 2, int(version) & 0xFFFF))

    def _emit_cell(r: int, c: int, val: Any) -> None:
        if val is None:
            buf.extend(struct.pack("<HHBHH", _WKS_OP_BLANK, 5, 0xFF, c, r))
        elif isinstance(val, bool):
            buf.extend(struct.pack("<HHBHHh", _WKS_OP_INTEGER, 7, 0xFF, c, r, int(val)))
        elif isinstance(val, int) and -32768 <= val <= 32767:
            buf.extend(struct.pack("<HHBHHh", _WKS_OP_INTEGER, 7, 0xFF, c, r, val))
        elif isinstance(val, (int, float)):
            buf.extend(struct.pack("<HHBHHd", _WKS_OP_NUMBER, 13, 0xFF, c, r, float(val)))
        else:
            raw_lbl = ("'" + str(val)).encode("ascii", errors="replace") + b"\x00"
            buf.extend(struct.pack("<HHBHH", _WKS_OP_LABEL, 5 + len(raw_lbl), 0xFF, c, r))
            buf.extend(raw_lbl)

    for ci, h in enumerate(headers):
        _emit_cell(0, ci, str(h))
    for ri, row in enumerate(rows, start=1):
        for ci, val in enumerate(row):
            _emit_cell(ri, ci, val)
    # EOF (0x0001, len=0)
    buf.extend(struct.pack("<HH", _WKS_OP_EOF, 0))
    return bytes(buf)


def parse_wks_bytes(data: bytes) -> dict[str, Any]:
    """Parse cell-level Lotus 1-2-3 `.WKS` binary records (BOF/INTEGER/NUMBER/LABEL/BLANK/EOF)."""
    if len(data) < 4:
        raise ValueError("Truncated .WKS binary stream")
    pos = 0
    cells: dict[tuple[int, int], Any] = {}
    version = 0
    saw_bof = False
    saw_eof = False
    record_count = 0

    while pos + 4 <= len(data):
        op, length = struct.unpack_from("<HH", data, pos)
        pos += 4
        if pos + length > len(data):
            break
        payload = data[pos : pos + length]
        pos += length
        record_count += 1

        if op == _WKS_OP_BOF and length >= 2:
            version = struct.unpack_from("<H", payload, 0)[0]
            saw_bof = True
        elif op == _WKS_OP_EOF:
            saw_eof = True
            break
        elif op == _WKS_OP_BLANK and length >= 5:
            _fmt, col, row = struct.unpack_from("<BHH", payload, 0)
            cells[(row, col)] = None
        elif op == _WKS_OP_INTEGER and length >= 7:
            _fmt, col, row, ival = struct.unpack_from("<BHHh", payload, 0)
            cells[(row, col)] = int(ival)
        elif op == _WKS_OP_NUMBER and length >= 13:
            _fmt, col, row, fval = struct.unpack_from("<BHHd", payload, 0)
            cells[(row, col)] = None if (math.isnan(fval) or math.isinf(fval)) else float(fval)
        elif op == _WKS_OP_FORMULA and length >= 13:
            _fmt, col, row, fval = struct.unpack_from("<BHHd", payload, 0)
            cells[(row, col)] = None if (math.isnan(fval) or math.isinf(fval)) else float(fval)
        elif op == _WKS_OP_LABEL and length >= 6:
            _fmt, col, row = struct.unpack_from("<BHH", payload, 0)
            raw_s = payload[5:].split(b"\x00", 1)[0].decode("latin-1", errors="replace")
            if raw_s and raw_s[0] in ("'", '"', "^", "\\"):
                raw_s = raw_s[1:]
            cells[(row, col)] = raw_s.strip()

    if not saw_bof:
        raise ValueError("Invalid .WKS file: missing BOF (0x0000) header record")
    if not cells:
        raise ValueError(".WKS file contains zero cell records")

    max_r = max(r for r, _ in cells)
    max_c = max(c for _, c in cells)
    grid: list[list[Any]] = [
        [cells.get((r, c), None) for c in range(max_c + 1)] for r in range(max_r + 1)
    ]
    return {
        "version": version,
        "saw_eof": saw_eof,
        "record_count": record_count,
        "rows": max_r + 1,
        "cols": max_c + 1,
        "grid": grid,
    }


def load_wks_graph_dataset(
    source: str | Path | bytes,
    *,
    title: str = "Imported Lotus 1-2-3 (.WKS)",
) -> dict[str, Any]:
    """Import a binary `.WKS` worksheet into GEM Graph schema preserving `None` missing gaps."""
    if isinstance(source, (bytes, bytearray)):
        raw = bytes(source)
        sid = "wks_bytes"
    else:
        p = Path(source)
        raw = p.read_bytes()
        sid = p.name
    parsed = parse_wks_bytes(raw)
    grid = parsed["grid"]
    if len(grid) < 2 or len(grid[0]) < 2:
        raise ValueError(".WKS worksheet must contain at least 2 rows and 2 columns")
    headers = [str(c) if c is not None else f"Col {i}" for i, c in enumerate(grid[0])]
    data_rows: list[tuple[str, list[float | None]]] = []
    for row in grid[1:]:
        lbl = str(row[0]).strip() if row[0] is not None else ""
        if not lbl:
            continue
        vals: list[float | None] = []
        for cell in row[1:]:
            if cell is None:
                vals.append(None)
            elif isinstance(cell, (int, float)):
                vals.append(float(cell))
            else:
                try:
                    vals.append(float(str(cell).strip().rstrip("%")))
                except ValueError:
                    vals.append(None)
        data_rows.append((lbl, vals))
    ds = _build_imported_graph_dataset(
        headers, data_rows, dataset_id="wks_import", session_id=sid, title=title, fmt_label="WKS"
    )
    ds["wks_version"] = parsed["version"]
    return ds


def parse_dif_text(text: str) -> list[list[Any]]:
    """Parse VisiCalc Data Interchange Format (`.DIF`) into a 2D cell grid preserving `None` for NA/ERROR."""
    lines = [ln.rstrip("\r\n") for ln in text.splitlines()]
    idx = 0
    n_lines = len(lines)
    in_data = False
    tuples: list[list[Any]] = []
    cur_tuple: list[Any] | None = None

    while idx < n_lines:
        ln = lines[idx].strip()
        if not in_data:
            if ln.upper() == "DATA":
                in_data = True
                # Skip DATA's 0,0 and "" lines
                idx += 3
                continue
            idx += 1
            continue

        # In DATA section: pairs of (type,value) line followed by string line
        if idx + 1 >= n_lines:
            break
        pair_ln = lines[idx].strip()
        str_ln = lines[idx + 1].strip()
        idx += 2
        if "," not in pair_ln:
            continue
        t_str, v_str = [p.strip() for p in pair_ln.split(",", 1)]
        try:
            rec_type = int(t_str)
        except ValueError:
            continue
        clean_str = str_ln
        if len(clean_str) >= 2 and clean_str[0] == '"' and clean_str[-1] == '"':
            clean_str = clean_str[1:-1].replace('""', '"')

        if rec_type == -1:
            tok = clean_str.upper()
            if tok == "BOT":
                if cur_tuple is not None:
                    tuples.append(cur_tuple)
                cur_tuple = []
            elif tok == "EOD":
                if cur_tuple is not None:
                    tuples.append(cur_tuple)
                    cur_tuple = None
                break
        elif rec_type == 0:
            if cur_tuple is None:
                cur_tuple = []
            indicator = clean_str.upper()
            if indicator in ("NA", "ERROR", ""):
                cur_tuple.append(None)
            elif indicator == "TRUE":
                cur_tuple.append(1.0)
            elif indicator == "FALSE":
                cur_tuple.append(0.0)
            else:
                try:
                    cur_tuple.append(float(v_str))
                except ValueError:
                    cur_tuple.append(None)
        elif rec_type == 1:
            if cur_tuple is None:
                cur_tuple = []
            cur_tuple.append(None if _is_missing_token(clean_str) else clean_str)

    if cur_tuple is not None:
        tuples.append(cur_tuple)
    return tuples


def load_dif_graph_dataset(
    source: str | Path,
    *,
    title: str = "Imported VisiCalc (.DIF)",
) -> dict[str, Any]:
    """Import a `.DIF` file or text string into GEM Graph schema preserving `None` missing gaps."""
    p = Path(source) if isinstance(source, Path) or (isinstance(source, str) and "\n" not in source and Path(source).exists()) else None
    text = p.read_text(encoding="utf-8", errors="replace") if p is not None else str(source)
    grid = parse_dif_text(text)
    if len(grid) < 2 or len(grid[0]) < 2:
        raise ValueError(".DIF requires a header tuple and at least 1 data tuple with 2+ vectors")
    headers = [str(c) if c is not None else f"Col {i}" for i, c in enumerate(grid[0])]
    data_rows: list[tuple[str, list[float | None]]] = []
    for row in grid[1:]:
        lbl = str(row[0]).strip() if row and row[0] is not None else ""
        if not lbl:
            continue
        vals: list[float | None] = []
        for cell in row[1:]:
            if cell is None:
                vals.append(None)
            elif isinstance(cell, (int, float)):
                vals.append(float(cell))
            else:
                try:
                    vals.append(float(str(cell).strip().rstrip("%")))
                except ValueError:
                    vals.append(None)
        data_rows.append((lbl, vals))
    return _build_imported_graph_dataset(
        headers,
        data_rows,
        dataset_id="dif_import",
        session_id=p.name if p is not None else "dif_import",
        title=title,
        fmt_label="DIF",
    )


def parse_prn_text(text: str) -> tuple[list[str], list[tuple[str, list[float | None]]]]:
    """Parse Lotus/GEM `.PRN` column-aligned print text preserving missing-data blanks as `None`."""
    raw_lines = [ln.rstrip("\r\n") for ln in text.splitlines() if ln.strip()]
    if len(raw_lines) < 2:
        raise ValueError(".PRN requires a header line and at least 1 data line")

    # Tokenize quoted strings or whitespace-delimited columns cleanly; detect fixed-width slices
    # when header columns align with multiple spaces (classic Lotus 1-2-3 .PRN fixed columns).
    hdr_line = raw_lines[0]
    hdr_matches = list(re.finditer(r'"[^"]+"|\S+', hdr_line))
    if len(hdr_matches) < 2:
        raise ValueError(".PRN header must have at least 2 columns")

    headers = [m.group(0).strip('"') for m in hdr_matches]
    # Compute fixed column spans from header token starts (handles blank fixed-width missing cells!)
    use_fixed = any("  " in ln for ln in raw_lines)
    col_starts = [m.start() for m in hdr_matches]
    if col_starts:
        col_starts[0] = 0

    rows: list[tuple[str, list[float | None]]] = []
    for ln in raw_lines[1:]:
        if set(ln.strip()) <= {"-", "=", "_"}:
            continue  # Skip decorative underline separator row
        if use_fixed:
            # Slice fixed-width column spans using header column boundaries
            tokens: list[str] = []
            for ci, st in enumerate(col_starts):
                en = col_starts[ci + 1] if ci + 1 < len(col_starts) else len(ln)
                # Adjust boundary gently if a value protrudes 1 char left into whitespace gutter
                s_idx = st
                if ci > 0 and s_idx < len(ln) and ln[s_idx] != " ":
                    while s_idx > 0 and ln[s_idx - 1] != " ":
                        s_idx -= 1
                e_idx = en
                if ci + 1 < len(col_starts) and e_idx < len(ln) and ln[e_idx] != " ":
                    while e_idx > s_idx and ln[e_idx - 1] != " ":
                        e_idx -= 1
                tokens.append(ln[s_idx:e_idx].strip().strip('"'))
        else:
            tokens = [m.group(0).strip('"') for m in re.finditer(r'"[^"]+"|\S+', ln)]
        if not tokens or not tokens[0]:
            continue
        lbl = tokens[0]
        vals: list[float | None] = []
        for ci in range(1, len(headers)):
            tok = tokens[ci] if ci < len(tokens) else ""
            if _is_missing_token(tok):
                vals.append(None)
            else:
                try:
                    vals.append(float(tok.rstrip("%")))
                except ValueError:
                    vals.append(None)
        rows.append((lbl, vals))
    return headers, rows


def load_prn_graph_dataset(
    source: str | Path,
    *,
    title: str = "Imported Column-Aligned (.PRN)",
) -> dict[str, Any]:
    """Import a `.PRN` column-aligned print table preserving `None` missing-data gaps."""
    p = Path(source) if isinstance(source, Path) or (isinstance(source, str) and "\n" not in source and Path(source).exists()) else None
    text = p.read_text(encoding="utf-8", errors="replace") if p is not None else str(source)
    headers, rows = parse_prn_text(text)
    return _build_imported_graph_dataset(
        headers,
        rows,
        dataset_id="prn_import",
        session_id=p.name if p is not None else "prn_import",
        title=title,
        fmt_label="PRN",
    )


# ---------------------------------------------------------------------------
# SuperCalc Standard Data Format (.SDF) Importer + Row/Column Access Selector
# ---------------------------------------------------------------------------


def _parse_sdf_numeric(token: str) -> float | None:
    if _is_missing_token(token):
        return None
    cleaned = token.strip().rstrip("%").replace(",", "")
    try:
        v = float(cleaned)
        return None if (math.isnan(v) or math.isinf(v)) else v
    except ValueError:
        return None


def parse_sdf_text(
    text: str,
    *,
    access_mode: str = "row",
) -> tuple[list[str], list[tuple[str, list[float | None]]]]:
    """Parse SuperCalc `.SDF` comma-delimited quoted/numeric records with Row or Column access."""
    mode = str(access_mode or "row").strip().lower()
    if mode not in ("row", "col"):
        raise ValueError(f"Invalid .SDF access_mode {access_mode!r}; expected 'row' or 'col'")

    raw_rows: list[list[str]] = []
    reader = csv.reader(io.StringIO(text), delimiter=",", quotechar='"', skipinitialspace=True)
    for row in reader:
        if any(cell.strip() for cell in row):
            raw_rows.append([cell.strip() for cell in row])
    if len(raw_rows) < 2 or len(raw_rows[0]) < 2:
        raise ValueError(".SDF requires at least 2 rows and 2 columns")

    max_cols = max(len(r) for r in raw_rows)
    grid = [r + [""] * (max_cols - len(r)) for r in raw_rows]

    if mode == "col":
        # Transpose grid so columns become rows (DR Graph Column Access mode!)
        grid = [[grid[r][c] for r in range(len(grid))] for c in range(max_cols)]

    headers = [h.strip() or f"Col {i}" for i, h in enumerate(grid[0])]
    parsed_rows: list[tuple[str, list[float | None]]] = []
    for row in grid[1:]:
        lbl = str(row[0]).strip()
        if not lbl:
            continue
        vals = [_parse_sdf_numeric(row[ci]) for ci in range(1, len(headers))]
        parsed_rows.append((lbl, vals))
    if not parsed_rows:
        raise ValueError(".SDF contains zero valid data rows")
    return headers, parsed_rows


def load_sdf_graph_dataset(
    source: str | Path,
    *,
    access_mode: str = "row",
    title: str = "Imported SuperCalc (.SDF)",
) -> dict[str, Any]:
    """Import a SuperCalc `.SDF` file or text string into GEM Graph schema (`row` or `col` access)."""
    p = Path(source) if isinstance(source, Path) or (isinstance(source, str) and "\n" not in source and Path(source).exists()) else None
    text = p.read_text(encoding="utf-8", errors="replace") if p is not None else str(source)
    headers, rows = parse_sdf_text(text, access_mode=access_mode)
    ds = _build_imported_graph_dataset(
        headers,
        rows,
        dataset_id="sdf_import",
        session_id=p.name if p is not None else f"sdf_{access_mode}",
        title=title,
        fmt_label=f"SDF ({access_mode})",
    )
    ds["access_mode"] = str(access_mode).strip().lower()
    return ds


def import_sdf(
    text: str | Path,
    access_mode: str = "row",
    *,
    title: str = "Imported SuperCalc (.SDF)",
) -> dict[str, Any]:
    """Import SuperCalc `.SDF` data with Row/Column access selector (`row` | `col`)."""
    return load_sdf_graph_dataset(text, access_mode=access_mode, title=title)


# ---------------------------------------------------------------------------
# Custom .SYM / .GEM ISOTYPE Pictograph Loader
# ---------------------------------------------------------------------------


@dataclass
class IsotypeSymbol:
    """Normalized [0..1]x[0..1] vector ISOTYPE symbol loaded from `.SYM` or `.GEM`."""

    name: str
    paths: list[list[tuple[float, float]]] = field(default_factory=list)
    closed_flags: list[bool] = field(default_factory=list)
    fill_flags: list[bool] = field(default_factory=list)
    bbox: tuple[float, float, float, float] = (0.0, 0.0, 1.0, 1.0)
    source_format: str = "gem"

    def draw_cairo(
        self,
        cr: cairo.Context,
        x: float,
        y: float,
        sz: float,
        col: tuple[float, float, float],
        pal: Mapping[str, Any],
    ) -> None:
        cr.save()
        for pts, closed, filled in zip(self.paths, self.closed_flags, self.fill_flags):
            if len(pts) < 2:
                continue
            cr.new_path()
            cr.move_to(x + pts[0][0] * sz, y + pts[0][1] * sz)
            for px, py in pts[1:]:
                cr.line_to(x + px * sz, y + py * sz)
            if closed:
                cr.close_path()
            if filled:
                cr.set_source_rgb(*col)
                cr.fill_preserve()
                cr.set_source_rgba(*pal["ink"], 0.45)
                cr.set_line_width(max(0.6, sz * 0.05))
                cr.stroke()
            else:
                cr.set_source_rgb(*col)
                cr.set_line_width(max(0.9, sz * 0.08))
                cr.stroke()
        cr.restore()


def _normalize_symbol_paths(
    raw_paths: Sequence[tuple[list[tuple[float, float]], bool, bool]],
    name: str,
    source_format: str,
) -> IsotypeSymbol:
    all_pts = [pt for pts, _, _ in raw_paths for pt in pts]
    if not all_pts:
        raise ValueError(f"ISOTYPE symbol {name!r} contains zero drawable vector paths")
    min_x = min(p[0] for p in all_pts)
    max_x = max(p[0] for p in all_pts)
    min_y = min(p[1] for p in all_pts)
    max_y = max(p[1] for p in all_pts)
    span = max(1e-6, max(max_x - min_x, max_y - min_y))
    ox = (span - (max_x - min_x)) * 0.5
    oy = (span - (max_y - min_y)) * 0.5
    margin = 0.06
    scale = 1.0 - 2.0 * margin

    norm_paths: list[list[tuple[float, float]]] = []
    closed_flags: list[bool] = []
    fill_flags: list[bool] = []
    for pts, closed, filled in raw_paths:
        norm_paths.append(
            [
                (margin + ((px - min_x + ox) / span) * scale, margin + ((py - min_y + oy) / span) * scale)
                for px, py in pts
            ]
        )
        closed_flags.append(bool(closed))
        fill_flags.append(bool(filled))
    return IsotypeSymbol(
        name=name,
        paths=norm_paths,
        closed_flags=closed_flags,
        fill_flags=fill_flags,
        bbox=(min_x, min_y, max_x, max_y),
        source_format=source_format,
    )


def load_isotype_symbol_sheet(
    source: str | Path | bytes,
) -> list[IsotypeSymbol]:
    """Load custom vector ISOTYPE pictograph(s) from a `.SYM` or `.GEM` VDI metafile."""
    if isinstance(source, (bytes, bytearray)):
        raw = bytes(source)
        stem = "symbol"
    else:
        p = Path(source)
        raw = p.read_bytes()
        stem = p.stem

    # 1. Authentic binary 0xFFFF GEM VDI Metafile (.GEM or .SYM)
    if len(raw) >= 4 and struct.unpack_from("<H", raw, 0)[0] == 0xFFFF:
        from .gem_formats.metafile import ellipse_points, read_gem_document, rounded_rectangle

        doc = read_gem_document(raw)
        raw_paths: list[tuple[list[tuple[float, float]], bool, bool]] = []
        for obj in doc.get("objects", []):
            kind = obj.get("kind")
            filled = not bool(obj.get("hollow", True))
            if kind == "rectangle":
                raw_paths.append((rounded_rectangle(obj), True, filled))
            elif kind == "ellipse":
                raw_paths.append((ellipse_points(obj), True, filled))
            elif kind == "line":
                raw_paths.append(
                    ([(float(obj["x1"]), float(obj["y1"])), (float(obj["x2"]), float(obj["y2"]))], False, False)
                )
            elif kind in ("quill", "sketch"):
                pts = [(float(pt["x"]), float(pt["y"])) for pt in obj.get("points", [])]
                if len(pts) >= 2:
                    raw_paths.append((pts, bool(obj.get("closed", kind == "quill")), filled))
        return [_normalize_symbol_paths(raw_paths, stem, "gem_vdi")]

    # 2. Structured JSON `.SYM` sheet (single or multi-symbol pictograph library)
    parsed = json.loads(raw.decode("utf-8"))
    items = parsed.get("symbols", [parsed]) if isinstance(parsed, Mapping) else list(parsed)
    out: list[IsotypeSymbol] = []
    for idx, item in enumerate(items):
        if not isinstance(item, Mapping):
            continue
        sname = str(item.get("name") or f"{stem}_{idx + 1}")
        raw_paths = []
        for p_entry in item.get("paths", []):
            if isinstance(p_entry, Mapping):
                pts = [(float(pt[0]), float(pt[1])) for pt in p_entry.get("points", [])]
                raw_paths.append((pts, bool(p_entry.get("closed", True)), bool(p_entry.get("fill", True))))
            elif isinstance(p_entry, Sequence):
                pts = [(float(pt[0]), float(pt[1])) for pt in p_entry]
                raw_paths.append((pts, True, True))
        if raw_paths:
            out.append(_normalize_symbol_paths(raw_paths, sname, "sym_json"))
    if not out:
        raise ValueError("ISOTYPE symbol sheet contained zero valid symbols")
    return out


# ---------------------------------------------------------------------------
# Interactive GemMapEditor (Regions, Merge/Break, Delete/Undelete, Pins, <=9 Ranges)
# ---------------------------------------------------------------------------


@dataclass
class MapPolygonRegion:
    """Editable vector map territory holding one or more normalized [0..1] polygons."""

    region_id: str
    name: str
    polygons: list[list[tuple[float, float]]] = field(default_factory=list)
    value: float | None = None
    deleted: bool = False
    sub_region_ids: list[str] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)

    def bbox(self) -> tuple[float, float, float, float]:
        pts = [pt for poly in self.polygons for pt in poly]
        if not pts:
            return (0.0, 0.0, 0.0, 0.0)
        return (
            min(p[0] for p in pts),
            min(p[1] for p in pts),
            max(p[0] for p in pts),
            max(p[1] for p in pts),
        )

    def centroid(self) -> tuple[float, float]:
        x0, y0, x1, y1 = self.bbox()
        return (0.5 * (x0 + x1), 0.5 * (y0 + y1))


@dataclass
class MapPin:
    """Custom annotation pin overlaid on a GemMapEditor map."""

    pin_id: str
    label: str
    x: float  # normalized [0..1]
    y: float  # normalized [0..1]
    color_role: str = "pink"
    detail: str = ""


@dataclass
class ScaleRanges:
    """Adjustable choropleth thresholds supporting up to 9 statistical bands."""

    thresholds: list[float] = field(default_factory=lambda: [20.0, 40.0, 60.0, 80.0, 100.0])
    min_value: float = 0.0
    unit: str = "%"

    def __post_init__(self) -> None:
        if not (1 <= len(self.thresholds) <= 9):
            raise ValueError(f"ScaleRanges supports 1..9 upper thresholds; got {len(self.thresholds)}")
        self.thresholds = sorted(float(v) for v in self.thresholds)
        self.min_value = float(self.min_value)

    def classify(self, value: float | None) -> int | None:
        """Map a scalar value onto band index `0..len(thresholds)-1`, or None if missing."""
        if value is None:
            return None
        v = float(value)
        for idx, upper in enumerate(self.thresholds):
            if v <= upper or idx == len(self.thresholds) - 1:
                return idx
        return len(self.thresholds) - 1

    def labels(self) -> list[str]:
        out: list[str] = []
        lo = self.min_value
        for hi in self.thresholds:
            out.append(f"{lo:.1f} - {hi:.1f}{self.unit}")
            lo = hi
        return out

    @classmethod
    def from_data(cls, values: Sequence[float | None], num_bands: int = 5, *, unit: str = "%") -> ScaleRanges:
        nb = max(1, min(9, int(num_bands)))
        present = [float(v) for v in values if v is not None]
        if not present:
            step = 100.0 / nb
            return cls(thresholds=[round(step * (i + 1), 2) for i in range(nb)], min_value=0.0, unit=unit)
        lo, hi = min(present), max(present)
        if abs(hi - lo) < 1e-9:
            hi = lo + float(nb)
        step = (hi - lo) / nb
        return cls(thresholds=[round(lo + step * (i + 1), 2) for i in range(nb)], min_value=lo, unit=unit)


class GemMapEditor:
    """Interactive GEM Map Editor supporting region merge/break, delete/undelete, pins & <=9 bands."""

    def __init__(
        self,
        regions: Sequence[MapPolygonRegion] | None = None,
        *,
        scale_ranges: ScaleRanges | None = None,
        pins: Sequence[MapPin] | None = None,
        title: str = "GEM Statistical Map",
    ) -> None:
        self.title = title
        self.regions: dict[str, MapPolygonRegion] = {r.region_id: r for r in (regions or ())}
        self._constituent_archive: dict[str, list[MapPolygonRegion]] = {}
        self.scale_ranges: ScaleRanges = scale_ranges or ScaleRanges()
        self.pins: dict[str, MapPin] = {p.pin_id: p for p in (pins or ())}

    @classmethod
    def default_model_families(
        cls, family_values: Mapping[str, float | None] | None = None
    ) -> GemMapEditor:
        """Construct the canonical 7-family topological map ready for editing."""
        layout = (
            ("gemma", "Gemma", 0.00, 0.00, 0.38, 0.50),
            ("qwen", "Qwen", 0.38, 0.00, 0.36, 0.50),
            ("nemotron", "Nemotron", 0.74, 0.00, 0.26, 0.34),
            ("granite", "Granite", 0.74, 0.34, 0.26, 0.33),
            ("ministral", "Ministral", 0.00, 0.50, 0.34, 0.50),
            ("llama_tiny", "Llama / Tiny", 0.34, 0.50, 0.40, 0.50),
            ("frontier", "Frontier / Other", 0.74, 0.67, 0.26, 0.33),
        )
        vals = dict(family_values or {})
        regs = []
        for rid, name, x, y, w, h in layout:
            poly = [(x, y), (x + w, y), (x + w, y + h), (x, y + h)]
            v = vals.get(name, vals.get(rid))
            regs.append(MapPolygonRegion(region_id=rid, name=name, polygons=[poly], value=v))
        return cls(regs)

    def active_regions(self) -> list[MapPolygonRegion]:
        return [r for r in self.regions.values() if not r.deleted]

    def make_region(
        self,
        region_ids: Sequence[str],
        new_name: str,
        *,
        new_id: str | None = None,
        agg: str = "mean",
    ) -> MapPolygonRegion:
        """Merge 2+ active regions into a named super-region (reversible via `break_region`)."""
        rids = list(dict.fromkeys(str(r) for r in region_ids))
        if len(rids) < 2:
            raise ValueError("make_region requires at least 2 region IDs")
        parts: list[MapPolygonRegion] = []
        for rid in rids:
            if rid not in self.regions or self.regions[rid].deleted:
                raise KeyError(f"Active region {rid!r} not found")
            parts.append(self.regions[rid])

        sid = new_id or f"super_{'_'.join(rids)}"
        if sid in self.regions and sid not in rids:
            raise ValueError(f"Region ID {sid!r} already exists")

        merged_polys: list[list[tuple[float, float]]] = []
        present_vals: list[float] = []
        for p in parts:
            merged_polys.extend([list(poly) for poly in p.polygons])
            if p.value is not None:
                present_vals.append(float(p.value))

        agg_val: float | None = None
        if present_vals:
            if agg == "sum":
                agg_val = sum(present_vals)
            elif agg == "max":
                agg_val = max(present_vals)
            elif agg == "min":
                agg_val = min(present_vals)
            else:
                agg_val = round(sum(present_vals) / len(present_vals), 2)

        for rid in rids:
            del self.regions[rid]
        super_reg = MapPolygonRegion(
            region_id=sid,
            name=str(new_name),
            polygons=merged_polys,
            value=agg_val,
            sub_region_ids=rids,
            metadata={"agg": agg},
        )
        self.regions[sid] = super_reg
        self._constituent_archive[sid] = parts
        return super_reg

    def break_region(self, super_region_id: str) -> list[MapPolygonRegion]:
        """Split a merged super-region back into its original constituent polygons."""
        if super_region_id not in self._constituent_archive or super_region_id not in self.regions:
            raise KeyError(f"Merged super-region {super_region_id!r} not found")
        del self.regions[super_region_id]
        restored = self._constituent_archive.pop(super_region_id)
        for reg in restored:
            reg.deleted = False
            self.regions[reg.region_id] = reg
        return restored

    def delete_region(self, region_id: str) -> bool:
        if region_id not in self.regions or self.regions[region_id].deleted:
            return False
        self.regions[region_id].deleted = True
        return True

    def undelete_region(self, region_id: str) -> bool:
        if region_id not in self.regions or not self.regions[region_id].deleted:
            return False
        self.regions[region_id].deleted = False
        return True

    def add_pin(self, pin: MapPin) -> MapPin:
        self.pins[pin.pin_id] = pin
        return pin

    def remove_pin(self, pin_id: str) -> bool:
        return self.pins.pop(pin_id, None) is not None

    def set_scale_ranges(self, thresholds: Sequence[float], *, min_value: float = 0.0, unit: str = "%") -> ScaleRanges:
        self.scale_ranges = ScaleRanges(thresholds=list(thresholds), min_value=min_value, unit=unit)
        return self.scale_ranges

    def _band_color(self, band_idx: int, total_bands: int) -> tuple[float, float, float]:
        # Smooth multi-stop ramp across up to 9 bands (Pink -> Purple -> Indigo -> Blue)
        t = band_idx / max(1.0, float(total_bands - 1))
        r = 0.92 * (1.0 - t) + 0.11 * t
        g = 0.28 * (1.0 - abs(2.0 * t - 1.0)) + 0.30 * t
        b = 0.56 * (1.0 - t) + 0.90 * t
        return (max(0.0, min(1.0, r)), max(0.0, min(1.0, g)), max(0.0, min(1.0, b)))

    def render_cairo(
        self,
        cr: cairo.Context,
        x: float,
        y: float,
        w: float,
        h: float,
        *,
        palette_mode: str = "optical",
        hit_regions: list[dict[str, Any]] | None = None,
    ) -> list[dict[str, Any]]:
        """Render active regions, custom map pins, and N-band (up to 9) scale key."""
        pal = _resolve_palette({"palette_mode": palette_mode})
        hits: list[dict[str, Any]] = hit_regions if hit_regions is not None else []
        cr.save()
        cr.set_source_rgb(*pal["plate"])
        cr.rectangle(x, y, w, h)
        cr.fill()

        key_w = min(148.0, w * 0.26)
        map_w = max(120.0, w - key_w - 16.0)
        map_h = max(80.0, h - 24.0)
        mx0, my0 = x + 8.0, y + 12.0
        n_bands = len(self.scale_ranges.thresholds)

        for reg in self.active_regions():
            band = self.scale_ranges.classify(reg.value)
            col = self._band_color(band, n_bands) if band is not None else pal["plate"]
            for poly in reg.polygons:
                if len(poly) < 3:
                    continue
                cr.new_path()
                cr.move_to(mx0 + poly[0][0] * map_w, my0 + poly[0][1] * map_h)
                for px, py in poly[1:]:
                    cr.line_to(mx0 + px * map_w, my0 + py * map_h)
                cr.close_path()
                if band is None:
                    pat = _make_hatch_pattern("stipple", pal["muted"], pal["plate"], alpha=0.85)
                    cr.set_source(pat if pat is not None else cairo.SolidPattern(*pal["plate"]))
                else:
                    cr.set_source_rgba(col[0], col[1], col[2], 0.88)
                cr.fill_preserve()
                cr.set_source_rgba(*pal["ink"], 0.65)
                cr.set_line_width(1.1)
                cr.stroke()

            cx_n, cy_n = reg.centroid()
            cx_px = mx0 + cx_n * map_w
            cy_px = my0 + cy_n * map_h
            txt_col = (0.98, 0.99, 1.0) if band is not None else pal["ink"]
            _text(cr, reg.name, cx_px, cy_px - 5.0, size=9.6, bold=True, color=txt_col, align="center", valign="middle")
            if reg.value is not None:
                _text(cr, f"{reg.value:.1f}{self.scale_ranges.unit}", cx_px, cy_px + 9.0, size=9.0, color=txt_col, align="center", valign="middle", mono=True)
            bx0, by0, bx1, by1 = reg.bbox()
            hits.append(
                {
                    "kind": "rect",
                    "rect": (mx0 + bx0 * map_w, my0 + by0 * map_h, (bx1 - bx0) * map_w, (by1 - by0) * map_h),
                    "title": reg.name,
                    "detail": f"{reg.value:.1f}{self.scale_ranges.unit}" if reg.value is not None else "No data",
                }
            )

        # Render custom map pins
        for pin in self.pins.values():
            px = mx0 + max(0.0, min(1.0, pin.x)) * map_w
            py = my0 + max(0.0, min(1.0, pin.y)) * map_h
            pcol = pal["series"][1] if pin.color_role == "pink" else pal["series"][0]
            cr.set_source_rgb(*pcol)
            cr.arc(px, py, 5.0, 0.0, 2.0 * math.pi)
            cr.fill_preserve()
            cr.set_source_rgb(1.0, 1.0, 1.0)
            cr.set_line_width(1.2)
            cr.stroke()
            _text(cr, pin.label, px + 8.0, py, size=8.8, bold=True, color=pal["ink"], valign="middle")
            hits.append({"kind": "point", "cx": px, "cy": py, "r": 8.0, "title": f"Pin: {pin.label}", "detail": pin.detail})

        # Vertical N-band Scale Key (up to 9 bands)
        kx = mx0 + map_w + 14.0
        _text(cr, f"Scale ({n_bands} bands)", kx, my0 + 10.0, size=9.2, bold=True, color=pal["ink"])
        lbls = self.scale_ranges.labels()
        box_h = min(24.0, (map_h - 30.0) / max(1, n_bands))
        for k in range(n_bands):
            bidx = n_bands - 1 - k
            by = my0 + 20.0 + k * (box_h + 2.5)
            col = self._band_color(bidx, n_bands)
            cr.rectangle(kx, by, 16.0, max(8.0, box_h - 2.0))
            cr.set_source_rgba(col[0], col[1], col[2], 0.90)
            cr.fill_preserve()
            cr.set_source_rgba(*pal["ink"], 0.60)
            cr.set_line_width(0.8)
            cr.stroke()
            _text(cr, lbls[bidx], kx + 22.0, by + box_h * 0.45, size=8.2, color=pal["ink"], valign="middle", mono=True)
        cr.restore()
        return hits


# ---------------------------------------------------------------------------
# DR Graph 4-Up Multi-Graph Page Composer & Annotations
# ---------------------------------------------------------------------------

MULTI_GRAPH_TEMPLATES: dict[str, tuple[tuple[float, float, float, float], ...]] = {
    "single_1up": ((0.0, 0.0, 1.0, 1.0),),
    "split_2up_horiz": ((0.0, 0.0, 0.5, 1.0), (0.5, 0.0, 0.5, 1.0)),
    "split_2up_vert": ((0.0, 0.0, 1.0, 0.5), (0.0, 0.5, 1.0, 0.5)),
    "trio_1top_2bot": ((0.0, 0.0, 1.0, 0.5), (0.0, 0.5, 0.5, 0.5), (0.5, 0.5, 0.5, 0.5)),
    "quad_2x2": ((0.0, 0.0, 0.5, 0.5), (0.5, 0.0, 0.5, 0.5), (0.0, 0.5, 0.5, 0.5), (0.5, 0.5, 0.5, 0.5)),
}

# DR Graph Multi-Graph Format 4 (`2-Top / 1-Bottom`) kept alongside the canonical 5 templates
EXTENDED_MULTI_GRAPH_TEMPLATES: dict[str, tuple[tuple[float, float, float, float], ...]] = {
    "trio_2top_1bot": ((0.0, 0.0, 0.5, 0.5), (0.5, 0.0, 0.5, 0.5), (0.0, 0.5, 1.0, 0.5)),
    "format_4": ((0.0, 0.0, 0.5, 0.5), (0.5, 0.0, 0.5, 0.5), (0.0, 0.5, 1.0, 0.5)),
}
ALL_MULTI_GRAPH_TEMPLATES: dict[str, tuple[tuple[float, float, float, float], ...]] = {
    **MULTI_GRAPH_TEMPLATES,
    **EXTENDED_MULTI_GRAPH_TEMPLATES,
}


@dataclass
class GraphSlotSpec:
    """One chart tile inside a DR Graph Multi-Graph page layout."""

    dataset: Mapping[str, Any]
    opts: Mapping[str, Any] = field(default_factory=dict)
    title_override: str = ""


@dataclass
class GraphAnnotation:
    """Free-placed callout label + optional pointer line over a single chart or MultiGraphPage."""

    text: str
    x_frac: float
    y_frac: float
    target_x_frac: float | None = None
    target_y_frac: float | None = None
    font_size: float = 10.0
    color_role: str = "pink"
    box: bool = True
    annotation_id: str = ""


def _resolve_annotation_list(target: Any) -> list[GraphAnnotation]:
    if isinstance(target, list):
        return target
    if isinstance(target, dict):
        anns = target.setdefault("annotations", [])
        if not isinstance(anns, list):
            anns = list(anns)
            target["annotations"] = anns
        return anns
    if hasattr(target, "annotations") and isinstance(getattr(target, "annotations"), list):
        return getattr(target, "annotations")
    raise TypeError("Annotation target must be a list, dict (dataset/opts), or MultiGraphPageSpec")


def add_annotation(
    target: Any,
    text: str,
    x_frac: float,
    y_frac: float,
    *,
    annotation_id: str | None = None,
    target_x_frac: float | None = None,
    target_y_frac: float | None = None,
    font_size: float = 10.0,
    color_role: str = "pink",
    box: bool = True,
) -> GraphAnnotation:
    """Add an interactive DR Graph annotation callout with unique `annotation_id`."""
    anns = _resolve_annotation_list(target)
    existing = {a.annotation_id for a in anns if isinstance(a, GraphAnnotation) and a.annotation_id}
    if annotation_id:
        aid = str(annotation_id)
        if aid in existing:
            raise ValueError(f"annotation_id {aid!r} already exists")
    else:
        idx = len(anns) + 1
        aid = f"ann_{idx}"
        while aid in existing:
            idx += 1
            aid = f"ann_{idx}"
    ann = GraphAnnotation(
        text=str(text),
        x_frac=float(x_frac),
        y_frac=float(y_frac),
        target_x_frac=None if target_x_frac is None else float(target_x_frac),
        target_y_frac=None if target_y_frac is None else float(target_y_frac),
        font_size=max(6.0, float(font_size)),
        color_role=str(color_role or "pink"),
        box=bool(box),
        annotation_id=aid,
    )
    anns.append(ann)
    return ann


_UNSET = object()


def edit_annotation(
    target: Any,
    annotation_id: str,
    *,
    text: str | None = None,
    x_frac: float | None = None,
    y_frac: float | None = None,
    target_x_frac: Any = _UNSET,
    target_y_frac: Any = _UNSET,
    font_size: float | None = None,
    color_role: str | None = None,
    box: bool | None = None,
) -> GraphAnnotation:
    """Edit fields of an existing GraphAnnotation by `annotation_id`."""
    anns = _resolve_annotation_list(target)
    for ann in anns:
        if isinstance(ann, GraphAnnotation) and ann.annotation_id == annotation_id:
            if text is not None:
                ann.text = str(text)
            if x_frac is not None:
                ann.x_frac = float(x_frac)
            if y_frac is not None:
                ann.y_frac = float(y_frac)
            if target_x_frac is not _UNSET:
                ann.target_x_frac = None if target_x_frac is None else float(target_x_frac)
            if target_y_frac is not _UNSET:
                ann.target_y_frac = None if target_y_frac is None else float(target_y_frac)
            if font_size is not None:
                ann.font_size = max(6.0, float(font_size))
            if color_role is not None:
                ann.color_role = str(color_role)
            if box is not None:
                ann.box = bool(box)
            return ann
    raise KeyError(f"GraphAnnotation {annotation_id!r} not found")


def delete_annotation(target: Any, annotation_id: str) -> bool:
    """Delete a GraphAnnotation by `annotation_id`; returns True if removed."""
    anns = _resolve_annotation_list(target)
    for idx, ann in enumerate(anns):
        if isinstance(ann, GraphAnnotation) and ann.annotation_id == annotation_id:
            anns.pop(idx)
            return True
    return False


def _render_annotations_overlay(
    cr: cairo.Context,
    annotations: Sequence[Any],
    w: float,
    h: float,
    pal: Mapping[str, Any],
    *,
    min_y: float = 12.0,
    hit_regions: list[dict[str, Any]] | None = None,
) -> None:
    """Draw GraphAnnotation callouts (with optional target arrows) over a chart or page."""
    for raw in annotations or ():
        if isinstance(raw, GraphAnnotation):
            ann = raw
        elif isinstance(raw, Mapping):
            ann = GraphAnnotation(
                text=str(raw.get("text") or ""),
                x_frac=float(raw.get("x_frac", 0.5)),
                y_frac=float(raw.get("y_frac", 0.5)),
                target_x_frac=_opt_float(raw.get("target_x_frac")),
                target_y_frac=_opt_float(raw.get("target_y_frac")),
                font_size=float(raw.get("font_size", 10.0)),
                color_role=str(raw.get("color_role", "pink")),
                box=bool(raw.get("box", True)),
                annotation_id=str(raw.get("annotation_id") or ""),
            )
        else:
            continue
        if not ann.text:
            continue
        ax = max(12.0, min(w - 12.0, float(ann.x_frac) * w))
        ay = max(min_y, min(h - 12.0, float(ann.y_frac) * h))
        acol = pal["series"][1] if ann.color_role == "pink" else pal["series"][0]
        if ann.target_x_frac is not None and ann.target_y_frac is not None:
            tx = float(ann.target_x_frac) * w
            ty = float(ann.target_y_frac) * h
            cr.save()
            cr.set_source_rgb(*acol)
            cr.set_line_width(1.4)
            cr.move_to(ax, ay)
            cr.line_to(tx, ty)
            cr.stroke()
            cr.arc(tx, ty, 3.5, 0.0, 2.0 * math.pi)
            cr.fill()
            cr.restore()
        cr.select_font_face("Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
        cr.set_font_size(ann.font_size)
        ext = cr.text_extents(ann.text)
        bw = float(ext.width) + 12.0
        bh = float(ann.font_size) + 8.0
        rx, ry = ax - 6.0, ay - bh + 4.0
        if ann.box:
            cr.rectangle(rx, ry, bw, bh)
            cr.set_source_rgba(*pal["plate"], 0.94)
            cr.fill_preserve()
            cr.set_source_rgb(*acol)
            cr.set_line_width(1.1)
            cr.stroke()
        _text(cr, ann.text, ax, ay, size=ann.font_size, bold=True, color=acol)
        if hit_regions is not None:
            hit_regions.append(
                {
                    "kind": "rect",
                    "role": "annotation",
                    "annotation_id": ann.annotation_id,
                    "rect": (rx, ry, bw, bh),
                    "title": f"Annotation: {ann.text}",
                    "detail": f"({ann.x_frac:.2f}, {ann.y_frac:.2f})",
                }
            )


@dataclass
class MultiGraphPageSpec:
    """DR Graph 1..4-Up Multi-Graph composer specification (incl. Format 4 `2-Top / 1-Bottom`)."""

    title: str = "DR Graph Multi-Chart Composition"
    template: str = "quad_2x2"
    slots: list[GraphSlotSpec] = field(default_factory=list)
    annotations: list[GraphAnnotation] = field(default_factory=list)
    width: float = 1120.0
    height: float = 760.0
    palette_mode: str = "optical"

    def __post_init__(self) -> None:
        if self.template not in ALL_MULTI_GRAPH_TEMPLATES:
            raise ValueError(
                f"Unknown multi-graph template {self.template!r}; expected one of {tuple(ALL_MULTI_GRAPH_TEMPLATES.keys())}"
            )
        max_slots = len(ALL_MULTI_GRAPH_TEMPLATES[self.template])
        if len(self.slots) > max_slots:
            raise ValueError(f"Template {self.template!r} supports at most {max_slots} slots; got {len(self.slots)}")


def render_multi_graph_page(
    cr: cairo.Context,
    spec: MultiGraphPageSpec,
    *,
    theme: Mapping[str, Any] | None = None,
    app_look: str | None = None,
) -> list[dict[str, Any]]:
    """Compose 1..4 heterogeneous charts plus free-placed annotations onto one Cairo page."""
    pal = _resolve_palette({"palette_mode": spec.palette_mode}, theme=theme, app_look=app_look)
    w, h = max(320.0, float(spec.width)), max(240.0, float(spec.height))
    cr.save()
    cr.set_source_rgb(*pal["bg"])
    cr.rectangle(0.0, 0.0, w, h)
    cr.fill()

    is_obs_page = bool(pal.get("is_obsidian")) and not bool(pal.get("is_litho"))
    if is_obs_page:
        _draw_optical_spectrum_bar(cr, 0.0, 0.0, w, 3.0)
        hdr_h = 46.0
        bw_brand = _draw_brand_lockup(cr, 18.0, 25.0, font_scale=0.95)
        page_title = str(spec.title or "")
        for pfx in ("Nuclide Research |||", "Nuclide Research ·", "Nuclide Research -", "Nuclide Research:"):
            if page_title.startswith(pfx):
                page_title = page_title[len(pfx):].strip()
                break
        _text(cr, page_title or "Multi-Graph Suite", 18.0 + bw_brand + 14.0, 25.0, size=13.5, bold=True, color=pal["ink"], valign="middle")
        _draw_pill_chip(cr, f"{spec.template.upper()} · {len(spec.slots)} CHARTS", w - 18.0, 25.0, "blue", align="right", font_scale=0.92)
    else:
        hdr_h = 34.0
        _text(cr, spec.title, 18.0, 23.0, size=14.0, bold=True, color=pal["ink"])
        _text(cr, f"Template: {spec.template} | {len(spec.slots)} charts", w - 18.0, 23.0, size=9.5, color=pal["muted"], align="right", mono=True)

    pad = 10.0
    grid_x0 = pad
    grid_y0 = hdr_h
    grid_w = w - 2.0 * pad
    grid_h = h - hdr_h - pad

    layout_rects = ALL_MULTI_GRAPH_TEMPLATES[spec.template]
    all_hits: list[dict[str, Any]] = []
    for idx, slot in enumerate(spec.slots):
        nx, ny, nw, nh = layout_rects[idx]
        sx = grid_x0 + nx * grid_w + 4.0
        sy = grid_y0 + ny * grid_h + 4.0
        sw = max(120.0, nw * grid_w - 8.0)
        sh = max(90.0, nh * grid_h - 8.0)

        ds = dict(slot.dataset)
        if slot.title_override:
            ds["title"] = slot.title_override
        slot_opts = {"palette_mode": spec.palette_mode, **dict(slot.opts)}

        cr.save()
        cr.translate(sx, sy)
        cr.rectangle(0.0, 0.0, sw, sh)
        cr.clip()
        slot_hits: list[dict[str, Any]] = []
        render_graph_gallery(
            cr, sw, sh, ds, slot_opts, theme=theme, app_look=app_look, font_scale=0.86, hit_regions=slot_hits
        )
        cr.restore()

        for ht in slot_hits:
            shifted = dict(ht)
            shifted["slot_idx"] = idx
            if shifted.get("kind") == "rect":
                rx, ry, rw, rh = shifted["rect"]
                shifted["rect"] = (rx + sx, ry + sy, rw, rh)
            elif shifted.get("kind") == "point":
                shifted["cx"] = float(shifted["cx"]) + sx
                shifted["cy"] = float(shifted["cy"]) + sy
            all_hits.append(shifted)

    # Free-placed GraphAnnotation callouts
    for ann in spec.annotations:
        ax = max(12.0, min(w - 12.0, float(ann.x_frac) * w))
        ay = max(hdr_h + 12.0, min(h - 12.0, float(ann.y_frac) * h))
        acol = pal["series"][1] if ann.color_role == "pink" else pal["series"][0]
        if ann.target_x_frac is not None and ann.target_y_frac is not None:
            tx = float(ann.target_x_frac) * w
            ty = float(ann.target_y_frac) * h
            cr.save()
            cr.set_source_rgb(*acol)
            cr.set_line_width(1.4)
            cr.move_to(ax, ay)
            cr.line_to(tx, ty)
            cr.stroke()
            cr.arc(tx, ty, 3.5, 0.0, 2.0 * math.pi)
            cr.fill()
            cr.restore()
        cr.select_font_face("Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
        cr.set_font_size(ann.font_size)
        ext = cr.text_extents(ann.text)
        bw = float(ext.width) + 12.0
        bh = float(ann.font_size) + 8.0
        if ann.box:
            cr.rectangle(ax - 6.0, ay - bh + 4.0, bw, bh)
            cr.set_source_rgba(*pal["plate"], 0.94)
            cr.fill_preserve()
            cr.set_source_rgb(*acol)
            cr.set_line_width(1.1)
            cr.stroke()
        _text(cr, ann.text, ax, ay, size=ann.font_size, bold=True, color=acol)

    cr.restore()
    return all_hits


def export_multi_graph_pdf(
    spec: MultiGraphPageSpec,
    out_path: str | Path,
    *,
    theme: Mapping[str, Any] | None = None,
    app_look: str | None = None,
) -> dict[str, Any]:
    """Export a DR Graph MultiGraphPageSpec to vector PDF with SHA-384 receipt."""
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    pdf_surf = cairo.PDFSurface(str(out), spec.width, spec.height)
    pdf_surf.set_metadata(cairo.PDFMetadata.TITLE, spec.title)
    pdf_surf.set_metadata(cairo.PDFMetadata.CREATOR, "DR Graph Multi-Graph Composer")
    cr = cairo.Context(pdf_surf)
    hits = render_multi_graph_page(cr, spec, theme=theme, app_look=app_look)
    pdf_surf.show_page()
    pdf_surf.finish()
    raw = out.read_bytes()
    return {
        "path": str(out),
        "format": "pdf",
        "template": spec.template,
        "slot_count": len(spec.slots),
        "hit_count": len(hits),
        "bytes": len(raw),
        "sha384": hashlib.sha384(raw).hexdigest(),
    }


# ---------------------------------------------------------------------------
# Pure-Python Live Telemetry Extraction (100% Grounded, Zero Synthetic Data)
# ---------------------------------------------------------------------------

MODEL_FAMILY_ORDER: tuple[str, ...] = (
    "Gemma",
    "Qwen",
    "Nemotron",
    "Granite",
    "Ministral",
    "Llama / Tiny",
    "Frontier / Other",
)


def classify_model_family(name: str) -> str:
    """Map a local or hosted model tag onto one of 7 canonical lineage families."""
    low = str(name or "").strip().lower()
    if "gemma" in low:
        return "Gemma"
    if "qwen" in low:
        return "Qwen"
    if "nemotron" in low:
        return "Nemotron"
    if "granite" in low:
        return "Granite"
    if "ministral" in low or "mistral" in low or "mixtral" in low:
        return "Ministral"
    if "llama" in low or "tinyllama" in low or "smollm" in low or "phi" in low:
        return "Llama / Tiny"
    return "Frontier / Other"


def shorten_model_label(name: str, max_len: int = 18) -> str:
    """Create a crisp readable chart tick label without losing abliterated/variant tags."""
    raw = str(name or "").strip()
    if not raw:
        return "unknown"
    s = raw
    # Strip Hugging Face repo owner prefix (`hf.co/bartowski/...`)
    if "/" in s:
        parts = [p for p in s.split("/") if p]
        s = parts[-1] if parts else s
    # Strip noisy GGUF quantization suffix when model name is long
    for tok in ("-GGUF:Q4_K_M", "-GGUF:Q8_0", "-GGUF", ":latest"):
        if s.endswith(tok):
            s = s[: -len(tok)]
    s = s.replace("Huihui-", "").replace("-abliterated", "-ablit").replace("-it-", "-")
    if s.startswith("gem-"):
        s = s[4:]
    if len(s) > max_len:
        return s[: max_len - 2] + ".."
    return s


def _ev_phi4(ev: Mapping[str, Any]) -> float | None:
    v = ev.get("phi4")
    if v is None:
        v = ev.get("phi_4")
    if isinstance(v, (int, float)) and not math.isnan(float(v)):
        return float(v)
    return None


def _ev_a_tau(ev: Mapping[str, Any]) -> float | None:
    v = ev.get("a_tau")
    if isinstance(v, (int, float)) and not math.isnan(float(v)):
        return float(v)
    return None


def _ev_is_abstain(ev: Mapping[str, Any]) -> bool:
    act = str(ev.get("action") or ev.get("gate_action") or "").upper()
    pred = str(ev.get("pred") or ev.get("choice") or "").upper()
    return "ABSTAIN" in act or "[ABST" in pred


def _build_family_regions(arms: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Aggregate live arm records into the 7 canonical choropleth model-family regions."""
    buckets: dict[str, dict[str, Any]] = {
        fam: {
            "family": fam,
            "models": [],
            "n": 0,
            "graded": 0,
            "correct": 0,
            "abstained": 0,
            "phi4_sum": 0.0,
            "phi4_n": 0,
            "a_tau_sum": 0.0,
            "a_tau_n": 0,
        }
        for fam in MODEL_FAMILY_ORDER
    }
    for arm in arms:
        fam = classify_model_family(str(arm.get("arm") or ""))
        b = buckets[fam]
        b["models"].append(str(arm.get("arm") or ""))
        b["n"] += int(arm.get("n") or 0)
        b["graded"] += int(arm.get("graded") or 0)
        b["correct"] += int(arm.get("correct") or 0)
        b["abstained"] += int(arm.get("abstained") or 0)
        if isinstance(arm.get("mean_phi4"), (int, float)):
            w = max(1, int(arm.get("n") or 1))
            b["phi4_sum"] += float(arm["mean_phi4"]) * w
            b["phi4_n"] += w
        if isinstance(arm.get("mean_a_tau"), (int, float)):
            w = max(1, int(arm.get("n") or 1))
            b["a_tau_sum"] += float(arm["mean_a_tau"]) * w
            b["a_tau_n"] += w

    out: list[dict[str, Any]] = []
    for fam in MODEL_FAMILY_ORDER:
        b = buckets[fam]
        acc = round(100.0 * b["correct"] / b["graded"], 1) if b["graded"] > 0 else None
        phi4_pct = round(100.0 * b["phi4_sum"] / b["phi4_n"], 1) if b["phi4_n"] > 0 else None
        a_tau = round(b["a_tau_sum"] / b["a_tau_n"], 2) if b["a_tau_n"] > 0 else None
        out.append(
            {
                "family": fam,
                "model_count": len(b["models"]),
                "models": b["models"],
                "n": b["n"],
                "graded": b["graded"],
                "correct": b["correct"],
                "abstained": b["abstained"],
                "value": acc,  # Primary choropleth metric (0..100%)
                "phi4_pct": phi4_pct,
                "a_tau": a_tau,
            }
        )
    return out


_HUD_FINGERPRINT_CACHE: dict[tuple[Any, ...], LiveHudTracker] = {}
_HUD_FINGERPRINT_CACHE_MAX = 16


def _event_item_sig(ev: Mapping[str, Any]) -> tuple[Any, ...]:
    return (
        ev.get("seq"),
        ev.get("model") or ev.get("arm"),
        ev.get("item_id"),
        ev.get("correct"),
        ev.get("is_correct"),
        ev.get("phi4"),
        ev.get("a_tau"),
        ev.get("abstain"),
        ev.get("timestamp") or ev.get("ts"),
    )


def _events_fingerprint(events: Sequence[Mapping[str, Any]]) -> tuple[Any, ...]:
    n = len(events)
    if n == 0:
        return (0,)
    if n == 1:
        return (1, _event_item_sig(events[0]))
    if n == 2:
        return (2, _event_item_sig(events[0]), _event_item_sig(events[1]))
    return (
        n,
        _event_item_sig(events[0]),
        _event_item_sig(events[n >> 1]),
        _event_item_sig(events[-1]),
    )


def get_or_build_live_hud(
    events: Sequence[Mapping[str, Any]],
    live_hud: LiveHudTracker | None = None,
) -> LiveHudTracker:
    """Return existing LiveHudTracker or a fingerprint-memoized instance (avoids 6x deck re-ingest)."""
    if live_hud is not None:
        return live_hud
    fp = _events_fingerprint(events)
    cached = _HUD_FINGERPRINT_CACHE.get(fp)
    if cached is not None:
        return cached
    hud = LiveHudTracker()
    hud.ingest_many(events)
    if len(_HUD_FINGERPRINT_CACHE) >= _HUD_FINGERPRINT_CACHE_MAX:
        _HUD_FINGERPRINT_CACHE.pop(next(iter(_HUD_FINGERPRINT_CACHE)))
    _HUD_FINGERPRINT_CACHE[fp] = hud
    return hud


def extract_graph_dataset(
    events: Sequence[Mapping[str, Any]],
    live_hud: LiveHudTracker | None = None,
    dataset_id: str = "models_accuracy",
    *,
    session_id: str = "",
) -> dict[str, Any]:
    """Project live GEM telemetry into a SHA-384 sealed, uniform Native Graphs dataset."""
    raw = _extract_graph_dataset_raw(events, live_hud, dataset_id, session_id=session_id)
    return seal_uniform_graph_dataset(raw)


def _extract_graph_dataset_raw(
    events: Sequence[Mapping[str, Any]],
    live_hud: LiveHudTracker | None = None,
    dataset_id: str = "models_accuracy",
    *,
    session_id: str = "",
) -> dict[str, Any]:
    """Project live GEM telemetry into a structured, zero-synthetic dataset dictionary."""
    lens = dataset_id if dataset_id in GEM_DATASET_BY_ID else "models_accuracy"
    hud = get_or_build_live_hud(events, live_hud)

    all_arms = hud.snapshot_arms()
    graded_arms = [a for a in all_arms if int(a.get("graded") or 0) > 0]
    family_regions = _build_family_regions(all_arms)

    # Filter chronological probe events carrying real metrics or grading
    metric_events = [
        ev
        for ev in events
        if (
            isinstance(ev.get("correct"), bool)
            or _ev_phi4(ev) is not None
            or _ev_a_tau(ev) is not None
        )
    ]

    base: dict[str, Any] = {
        "dataset_id": lens,
        "session_id": str(session_id or ""),
        "title": GEM_DATASET_BY_ID[lens].label,
        "subtitle": "",
        "total_events": len(events),
        "graded_models": len(graded_arms),
        "total_models": len(all_arms),
        "has_phi4": any(a.get("mean_phi4") is not None for a in all_arms) or any(_ev_phi4(e) is not None for e in metric_events),
        "has_data": False,
        "unit": "%",
        "y_max": 100.0,
        "categories": [],
        "full_labels": [],
        "series": [],
        "stacked_series": [],
        "pie_slices": [],
        "scatter_points": [],
        "scatter_x_label": "Phi_4 Sharpness (%)",
        "scatter_y_label": "Accuracy (%)",
        "scatter_x_range": (0.0, 100.0),
        "scatter_y_range": (0.0, 100.0),
        "scatter_ols": {"n": 0.0, "slope": 0.0, "intercept": 0.0, "r_squared": 0.0},
        "scatter_diag": False,
        "family_regions": family_regions,
    }

    if lens == "models_accuracy":
        selected = sorted(
            graded_arms,
            key=lambda a: (-(a["accuracy_pct"] if a.get("accuracy_pct") is not None else (a.get("self_yes_pct") or 0.0)), -int(a.get("n") or 0), str(a.get("arm") or "")),
        )
        if not selected:
            # Fallback to ungraded models sorted by event volume
            selected = sorted(all_arms, key=lambda a: (-int(a.get("n") or 0), str(a.get("arm") or "")))
        selected = selected[:12]
        if not selected:
            base["subtitle"] = "Standby: run a probe, evaluation, or benchmark to stream live telemetry"
            return base

        has_graded = any(int(a.get("graded") or 0) > 0 for a in selected)
        cats = [shorten_model_label(a["arm"], 17) for a in selected]
        fulls = [str(a["arm"]) for a in selected]

        if has_graded:
            acc_vals = [
                round(float(a["accuracy_pct"] if a.get("accuracy_pct") is not None else (a.get("self_yes_pct") or 0.0)), 1)
                for a in selected
            ]
            phi_vals = [
                round(float(a["mean_phi4"]) * 100.0, 1) if isinstance(a.get("mean_phi4"), (int, float)) else 0.0
                for a in selected
            ]
            non_abst = [
                round(100.0 * max(0, int(a["n"]) - int(a["abstained"])) / max(1, int(a["n"])), 1)
                for a in selected
            ]
            ok_cnts = [float(int(a.get("correct") or 0)) for a in selected]
            err_cnts = [float(max(0, int(a.get("graded") or 0) - int(a.get("correct") or 0) - int(a.get("abstained") or 0))) for a in selected]
            abst_cnts = [float(int(a.get("abstained") or 0)) for a in selected]

            # Exact Wilson 95% score confidence intervals on every graded model accuracy bar
            acc_ci_lo: list[float | None] = []
            acc_ci_hi: list[float | None] = []
            for a in selected:
                g_n = int(a.get("graded") or 0)
                if g_n >= 2 and a.get("accuracy_pct") is not None:
                    wci = _wilson_score_ci(int(a.get("correct") or 0), g_n)
                    acc_ci_lo.append(wci["lo_pct"])
                    acc_ci_hi.append(wci["hi_pct"])
                else:
                    acc_ci_lo.append(None)
                    acc_ci_hi.append(None)

            series = [{
                "name": "Accuracy %",
                "values": acc_vals,
                "ci_low": acc_ci_lo,
                "ci_high": acc_ci_hi,
                "unit": "%",
                "role": "bar",
            }]
            if any(isinstance(a.get("mean_phi4"), (int, float)) for a in selected):
                series.append({"name": "Phi_4 Sharpness %", "values": phi_vals, "unit": "%", "role": "line"})
            series.append({"name": "Non-Abstain %", "values": non_abst, "unit": "%", "role": "aux"})

            stacked = [
                {"name": "Verified Correct", "values": ok_cnts, "unit": ""},
                {"name": "Incorrect", "values": err_cnts, "unit": ""},
                {"name": "Abstained", "values": abst_cnts, "unit": ""},
            ]
            pie = [
                {"label": cats[i], "full_label": fulls[i], "value": max(0.0, ok_cnts[i]), "detail": f"{int(ok_cnts[i])}/{int(selected[i]['graded'])} ({acc_vals[i]:.1f}%)"}
                for i in range(len(selected))
                if ok_cnts[i] > 0
            ]
            ols = OnlineLinearRegression(window=None)
            sc_pts: list[dict[str, Any]] = []
            for i, a in enumerate(selected):
                if isinstance(a.get("mean_phi4"), (int, float)):
                    x_v = round(float(a["mean_phi4"]) * 100.0, 2)
                    y_v = acc_vals[i]
                    ols.update(x_v, y_v)
                    sc_pts.append(
                        {
                            "x": x_v,
                            "y": y_v,
                            "label": cats[i],
                            "full_label": fulls[i],
                            "family": classify_model_family(fulls[i]),
                            "n": int(a.get("graded") or a.get("n") or 0),
                            "a_tau": a.get("mean_a_tau"),
                            "overconfident": (x_v - y_v) >= 12.0,
                        }
                    )
            total_graded = sum(int(a.get("graded") or 0) for a in selected)
            base.update(
                {
                    "has_data": True,
                    "title": "Models & Calibration",
                    "subtitle": f"{len(selected)} models | {total_graded} graded probes",
                    "unit": "%",
                    "y_max": 100.0,
                    "categories": cats,
                    "full_labels": fulls,
                    "series": series,
                    "stacked_series": stacked,
                    "pie_slices": pie,
                    "scatter_points": sc_pts,
                    "scatter_x_label": "Mean Phi_4 Sharpness (%)",
                    "scatter_y_label": "Accuracy (%)",
                    "scatter_x_range": (0.0, 100.0),
                    "scatter_y_range": (0.0, 100.0),
                    "scatter_ols": ols.fit(),
                    "scatter_diag": True,
                }
            )
            return base

        # Ungraded models fallback (strictly real probe counts)
        counts = [float(int(a.get("n") or 0)) for a in selected]
        mx = max(counts) if counts else 10.0
        base.update(
            {
                "has_data": True,
                "title": "Active Models by Event Volume",
                "subtitle": f"{len(selected)} models | {int(sum(counts))} ungraded events",
                "unit": "",
                "y_max": max(1.0, mx * 1.15),
                "categories": cats,
                "full_labels": fulls,
                "series": [{"name": "Events", "values": counts, "unit": "", "role": "bar"}],
                "stacked_series": [{"name": "Events", "values": counts, "unit": ""}],
                "pie_slices": [
                    {"label": cats[i], "full_label": fulls[i], "value": counts[i], "detail": f"{int(counts[i])} events"}
                    for i in range(len(selected))
                    if counts[i] > 0
                ],
                "scatter_points": [
                    {"x": float(i + 1), "y": counts[i], "label": cats[i], "full_label": fulls[i], "family": classify_model_family(fulls[i]), "n": int(counts[i])}
                    for i in range(len(selected))
                ],
                "scatter_x_label": "Model Rank",
                "scatter_y_label": "Event Count",
                "scatter_x_range": (0.0, float(max(2, len(selected) + 1))),
                "scatter_y_range": (0.0, max(1.0, mx * 1.15)),
            }
        )
        return base

    if lens == "step_trajectory":
        if not metric_events:
            base["subtitle"] = "Standby: no step-level A_tau or Phi_4 events in session yet"
            return base

        n_ev = len(metric_events)
        n_bins = min(20, n_ev)
        bin_size = n_ev / float(n_bins)
        cats = []
        fulls = []
        acc_vals = []
        phi_vals = []
        atau_vals = []
        ok_vals = []
        err_vals = []
        abst_vals = []
        ols = OnlineLinearRegression(window=None)
        sc_pts = []

        for bi in range(n_bins):
            lo = int(round(bi * bin_size))
            hi = max(lo + 1, int(round((bi + 1) * bin_size)))
            chunk = metric_events[lo:hi]
            if not chunk:
                continue
            s0 = int(chunk[0].get("seq") or (lo + 1))
            s1 = int(chunk[-1].get("seq") or hi)
            lbl = f"#{s0}" if len(chunk) == 1 else f"B{bi + 1}"
            cats.append(lbl)
            fulls.append(f"Seq #{s0}..#{s1} ({len(chunk)} probes)")

            graded_c = [e for e in chunk if isinstance(e.get("correct"), bool)]
            ok_n = sum(1 for e in graded_c if e["correct"])
            abst_n = sum(1 for e in chunk if _ev_is_abstain(e))
            err_n = max(0, len(graded_c) - ok_n - abst_n)
            ok_vals.append(float(ok_n))
            err_vals.append(float(err_n))
            abst_vals.append(float(abst_n))

            acc_pct = round(100.0 * ok_n / len(graded_c), 1) if graded_c else 0.0
            p4_list = [p for e in chunk if (p := _ev_phi4(e)) is not None]
            at_list = [a for e in chunk if (a := _ev_a_tau(e)) is not None]
            p4_pct = round(100.0 * sum(p4_list) / len(p4_list), 1) if p4_list else 0.0
            at_scaled = round(min(100.0, 25.0 * (sum(at_list) / len(at_list))), 1) if at_list else 0.0
            acc_vals.append(acc_pct)
            phi_vals.append(p4_pct)
            atau_vals.append(at_scaled)
            if p4_list and at_list:
                ax = round(sum(at_list) / len(at_list), 2)
                ols.update(ax, p4_pct)
                sc_pts.append(
                    {
                        "x": ax,
                        "y": p4_pct,
                        "label": lbl,
                        "full_label": fulls[-1],
                        "family": "Step Bin",
                        "n": len(chunk),
                    }
                )

        pie = [
            {"label": "Verified Correct", "full_label": "Verified Correct", "value": float(sum(ok_vals)), "detail": f"{int(sum(ok_vals))} probes"},
            {"label": "Incorrect", "full_label": "Incorrect", "value": float(sum(err_vals)), "detail": f"{int(sum(err_vals))} probes"},
            {"label": "Abstained", "full_label": "Selective Abstention", "value": float(sum(abst_vals)), "detail": f"{int(sum(abst_vals))} probes"},
        ]
        pie = [p for p in pie if p["value"] > 0]
        base.update(
            {
                "has_data": bool(cats),
                "title": "Chronological Step Trajectory",
                "subtitle": f"{n_ev} metric probes across {len(cats)} chronological bins",
                "unit": "%",
                "y_max": 100.0,
                "categories": cats,
                "full_labels": fulls,
                "series": [
                    {"name": "Bin Accuracy %", "values": acc_vals, "unit": "%", "role": "bar"},
                    {"name": "Mean Phi_4 %", "values": phi_vals, "unit": "%", "role": "line"},
                    {"name": "Mean A_tau x25", "values": atau_vals, "unit": "", "role": "aux"},
                ],
                "stacked_series": [
                    {"name": "Verified Correct", "values": ok_vals, "unit": ""},
                    {"name": "Incorrect", "values": err_vals, "unit": ""},
                    {"name": "Abstained", "values": abst_vals, "unit": ""},
                ],
                "pie_slices": pie,
                "scatter_points": sc_pts,
                "scatter_x_label": "Mean A_tau(p) Accessible Volume",
                "scatter_y_label": "Mean Phi_4 Sharpness (%)",
                "scatter_x_range": (0.0, max(4.0, max((p["x"] for p in sc_pts), default=4.0) * 1.15)),
                "scatter_y_range": (0.0, 100.0),
                "scatter_ols": ols.fit(),
                "scatter_diag": False,
            }
        )
        return base

    if lens == "calibration_scatter":
        cal_events = [e for e in metric_events if _ev_phi4(e) is not None and isinstance(e.get("correct"), bool)]
        if not cal_events:
            base["subtitle"] = "Standby: need graded probes with Phi_4 sharpness for calibration view"
            return base

        # 8 sharpness bins from 20%..100% (first bin captures <=30%)
        edges = [(0.0, 0.40, "<40%"), (0.40, 0.55, "40-55"), (0.55, 0.70, "55-70"), (0.70, 0.80, "70-80"), (0.80, 0.88, "80-88"), (0.88, 0.94, "88-94"), (0.94, 0.98, "94-98"), (0.98, 1.01, "98-100")]
        cats = []
        fulls = []
        obs_acc = []
        obs_ci_lo: list[float] = []
        obs_ci_hi: list[float] = []
        exp_phi = []
        bin_cnts = []
        ok_cnts = []
        err_cnts = []
        ols = OnlineLinearRegression(window=None)
        sc_pts = []

        for lo, hi, lbl in edges:
            sub = [e for e in cal_events if lo <= float(_ev_phi4(e) or 0.0) < hi]
            if not sub:
                continue
            ok_n = sum(1 for e in sub if e["correct"] is True)
            err_n = len(sub) - ok_n
            acc_v = round(100.0 * ok_n / len(sub), 1)
            phi_v = round(100.0 * sum(float(_ev_phi4(e) or 0.0) for e in sub) / len(sub), 1)
            wci = _wilson_score_ci(ok_n, len(sub))
            cats.append(lbl)
            fulls.append(f"Phi_4 {lbl}% (n={len(sub)}, OK={ok_n})")
            obs_acc.append(acc_v)
            obs_ci_lo.append(wci["lo_pct"])
            obs_ci_hi.append(wci["hi_pct"])
            exp_phi.append(phi_v)
            bin_cnts.append(float(len(sub)))
            ok_cnts.append(float(ok_n))
            err_cnts.append(float(err_n))
            ols.update(phi_v, acc_v)
            sc_pts.append(
                {
                    "x": phi_v,
                    "y": acc_v,
                    "label": f"{lbl}% (n={len(sub)})",
                    "full_label": fulls[-1],
                    "family": "Calibration Bin",
                    "n": len(sub),
                    "overconfident": (phi_v - acc_v) >= 12.0,
                }
            )

        # Also add per-model points if >= 2 graded models with Phi_4 for richer scatter clarity
        if len(graded_arms) >= 2:
            model_ols = OnlineLinearRegression(window=None)
            model_pts = []
            for a in graded_arms:
                if isinstance(a.get("mean_phi4"), (int, float)) and a.get("accuracy_pct") is not None:
                    xv = round(float(a["mean_phi4"]) * 100.0, 2)
                    yv = round(float(a["accuracy_pct"]), 1)
                    model_ols.update(xv, yv)
                    model_pts.append(
                        {
                            "x": xv,
                            "y": yv,
                            "label": shorten_model_label(a["arm"], 16),
                            "full_label": str(a["arm"]),
                            "family": classify_model_family(a["arm"]),
                            "n": int(a.get("graded") or 0),
                            "overconfident": (xv - yv) >= 12.0,
                        }
                    )
            if len(model_pts) >= 2:
                sc_pts = model_pts
                ols = model_ols

        ece = 0.0
        total_n = max(1, len(cal_events))
        for i in range(len(cats)):
            ece += (bin_cnts[i] / total_n) * abs(obs_acc[i] - exp_phi[i])

        base.update(
            {
                "has_data": bool(cats),
                "title": "Sharpness vs. Observed Accuracy",
                "subtitle": f"{len(cal_events)} probes | ECE={ece:.1f}% | R^2={ols.fit()['r_squared']:.2f}",
                "unit": "%",
                "y_max": 100.0,
                "categories": cats,
                "full_labels": fulls,
                "series": [
                    {"name": "Observed Accuracy %", "values": obs_acc, "ci_low": obs_ci_lo, "ci_high": obs_ci_hi, "unit": "%", "role": "bar"},
                    {"name": "Mean Phi_4 %", "values": exp_phi, "unit": "%", "role": "line"},
                ],
                "stacked_series": [
                    {"name": "Verified Correct", "values": ok_cnts, "unit": ""},
                    {"name": "Incorrect", "values": err_cnts, "unit": ""},
                ],
                "pie_slices": [
                    {"label": cats[i], "full_label": fulls[i], "value": bin_cnts[i], "detail": f"n={int(bin_cnts[i])} | Acc {obs_acc[i]:.1f}%"}
                    for i in range(len(cats))
                ],
                "scatter_points": sc_pts,
                "scatter_x_label": "Phi_4 Sharpness (%)",
                "scatter_y_label": "Observed Accuracy (%)",
                "scatter_x_range": (0.0, 100.0),
                "scatter_y_range": (0.0, 100.0),
                "scatter_ols": ols.fit(),
                "scatter_diag": True,
            }
        )
        return base

    # Lens 4: outcome_mix
    if not events:
        base["subtitle"] = "Standby: no session events recorded yet"
        return base

    verified_ok = 0
    overconf_err = 0
    uncertain_err = 0
    abstained = 0
    ungraded = 0
    phase_counts: dict[str, int] = {}

    for ev in events:
        ph = str(ev.get("phase") or "OTHER")
        phase_counts[ph] = phase_counts.get(ph, 0) + 1
        if _ev_is_abstain(ev):
            abstained += 1
        elif ev.get("correct") is True:
            verified_ok += 1
        elif ev.get("correct") is False:
            p4 = _ev_phi4(ev)
            if p4 is not None and p4 >= 0.85:
                overconf_err += 1
            else:
                uncertain_err += 1
        else:
            ungraded += 1

    graded_total = verified_ok + overconf_err + uncertain_err + abstained
    if graded_total > 0:
        buckets = [
            ("Verified Correct", float(verified_ok)),
            ("Overconfident Error", float(overconf_err)),
            ("Uncertain Error", float(uncertain_err)),
            ("Selective Abstention", float(abstained)),
        ]
        buckets = [(k, v) for k, v in buckets if v > 0]
        subtitle = f"{graded_total} graded outcomes ({ungraded} ungraded trace events)"
    else:
        top_phases = sorted(phase_counts.items(), key=lambda kv: (-kv[1], kv[0]))[:8]
        buckets = [(k.replace("_", " ").title(), float(v)) for k, v in top_phases]
        subtitle = f"{len(events)} total session events across {len(phase_counts)} phases"

    cats = [b[0] for b in buckets]
    vals = [b[1] for b in buckets]
    total_v = max(1.0, sum(vals))
    pcts = [round(100.0 * v / total_v, 1) for v in vals]
    mx = max(vals) if vals else 1.0

    base.update(
        {
            "has_data": bool(buckets),
            "title": "Session Outcome & Phase Mix",
            "subtitle": subtitle,
            "unit": "",
            "y_max": max(1.0, mx * 1.18),
            "categories": cats,
            "full_labels": cats,
            "series": [
                {"name": "Count", "values": vals, "unit": "", "role": "bar"},
                {"name": "Share %", "values": pcts, "unit": "%", "role": "line"},
            ],
            "stacked_series": [{"name": "Count", "values": vals, "unit": ""}],
            "pie_slices": [
                {"label": cats[i], "full_label": cats[i], "value": vals[i], "detail": f"{int(vals[i])} ({pcts[i]:.1f}%)"}
                for i in range(len(cats))
            ],
            "scatter_points": [
                {"x": float(i + 1), "y": pcts[i], "label": cats[i], "full_label": cats[i], "family": "Outcome", "n": int(vals[i])}
                for i in range(len(cats))
            ],
            "scatter_x_label": "Outcome Stratum",
            "scatter_y_label": "Share (%)",
            "scatter_x_range": (0.0, float(max(2, len(cats) + 1))),
            "scatter_y_range": (0.0, 100.0),
        }
    )
    return base


# ---------------------------------------------------------------------------
# 0-Token Advisory Graph Recommender (advisory_only=True)
# ---------------------------------------------------------------------------


def recommend_graph_type(dataset: Mapping[str, Any]) -> dict[str, Any]:
    """Deterministically recommend the highest-signal graph type (advisory_only=True)."""
    ds_id = str(dataset.get("dataset_id") or "models_accuracy")
    n_cats = len(dataset.get("categories") or ())
    has_phi4 = bool(dataset.get("has_phi4", False))
    graded_models = int(dataset.get("graded_models") or 0)

    if not dataset.get("has_data"):
        return {
            "graph_type": "line_bar",
            "rationale": "Default calibration view ready for live telemetry.",
            "advisory_only": True,
        }
    if ds_id == "calibration_scatter":
        return {
            "graph_type": "scatter",
            "rationale": "Scatter plots Phi_4 sharpness against observed accuracy with OLS R^2.",
            "advisory_only": True,
        }
    if ds_id == "step_trajectory":
        return {
            "graph_type": "line",
            "rationale": "Line tracks chronological A_tau and Phi_4 drift across session steps.",
            "advisory_only": True,
        }
    if ds_id == "outcome_mix":
        return {
            "graph_type": "pie",
            "rationale": "Pie summarizes proportional outcome and overconfident-error share.",
            "advisory_only": True,
        }
    if graded_models >= 2 and has_phi4:
        return {
            "graph_type": "line_bar",
            "rationale": "Line and Bar exposes overconfident errors where Phi_4 exceeds Accuracy %.",
            "advisory_only": True,
        }
    if n_cats >= 5:
        return {
            "graph_type": "hbar",
            "rationale": "Horizontal Bar displays long model tags cleanly without label overlap.",
            "advisory_only": True,
        }
    return {
        "graph_type": "vbar",
        "rationale": "Vertical Bar compares model metrics cleanly across compact cohorts.",
        "advisory_only": True,
    }


# ---------------------------------------------------------------------------
# Color Palettes & Clean-Room 1987 Litho Hatch Patterns
# ---------------------------------------------------------------------------


def _resolve_palette(
    opts: Mapping[str, Any],
    theme: Mapping[str, Any] | None = None,
    app_look: str | None = None,
) -> dict[str, Any]:
    pmode = str(opts.get("palette_mode") or "auto").strip().lower()
    is_litho = pmode == "litho_87" or (pmode == "auto" and str(app_look or "") == "presentation_plate")

    if is_litho:
        return {
            "mode": "litho_87",
            "is_litho": True,
            "bg": (0.955, 0.948, 0.925),
            "plate": (0.978, 0.973, 0.956),
            "ink": (0.075, 0.082, 0.105),
            "muted": (0.36, 0.38, 0.42),
            "grid": (0.76, 0.75, 0.72),
            "frame": (0.14, 0.15, 0.18),
            "series": (
                (0.14, 0.38, 0.80),  # Crisp Cobalt Ink
                (0.84, 0.18, 0.48),  # Litho Magenta/Pink
                (0.12, 0.52, 0.36),  # Deep Viridian
                (0.76, 0.46, 0.08),  # Ochre Ink
                (0.45, 0.28, 0.76),  # Archival Violet
                (0.28, 0.31, 0.36),  # Charcoal Slate
            ),
            "hatches": ("diag_fwd", "solid", "crosshatch", "diag_back", "horiz", "stipple"),
            "map_ramp": (
                (0.92, 0.91, 0.88),
                (0.76, 0.84, 0.95),
                (0.50, 0.68, 0.92),
                (0.25, 0.50, 0.86),
                (0.10, 0.29, 0.68),
            ),
        }

    # GEM Optical dark/desktop-native palette (Nuclide Research Obsidian Optical Studio standard)
    t = dict(theme or {})
    bg = t.get("bg", _OBS_BG)
    ink = t.get("ink", _OBS_INK)
    lum = 0.299 * bg[0] + 0.587 * bg[1] + 0.114 * bg[2]
    is_obsidian = lum <= 0.60
    if lum > 0.60:
        plate = (max(0.0, bg[0] - 0.02), max(0.0, bg[1] - 0.02), max(0.0, bg[2] - 0.02))
        grid = (0.78, 0.80, 0.84)
        muted = (0.38, 0.42, 0.48)
        frame = (0.65, 0.68, 0.74)
    else:
        bg = _OBS_BG
        ink = _OBS_INK
        plate = _OBS_STAGE
        grid = (0.20, 0.25, 0.34)
        muted = _OBS_MUTED
        frame = (0.26, 0.33, 0.45)
    return {
        "mode": "optical",
        "is_litho": False,
        "is_obsidian": is_obsidian,
        "bg": bg,
        "plate": plate,
        "ink": ink,
        "muted": muted,
        "grid": grid,
        "frame": frame,
        "series": (
            (0.376, 0.647, 0.980),  # Nuclide Blue (#60A5FA)
            (0.957, 0.447, 0.714),  # Nuclide Pink (#F472B6)
            (0.204, 0.827, 0.600),  # Optical Emerald (#34D399)
            (0.984, 0.749, 0.141),  # Optical Amber (#FBBF24)
            (0.655, 0.545, 0.980),  # Optical Violet (#A78BFA)
            (0.580, 0.639, 0.722),  # Silver Slate (#94A3B8)
        ),
        "hatches": ("solid", "solid", "solid", "solid", "solid", "solid"),
        "map_ramp": (
            (0.925, 0.282, 0.600),  # 0-20% low (Nuclide Pink alert)
            (0.957, 0.447, 0.714),  # 20-40% (Rose)
            (0.655, 0.545, 0.980),  # 40-60% mid (Optical Violet)
            (0.376, 0.647, 0.980),  # 60-80% (Nuclide Blue)
            (0.204, 0.827, 0.600),  # 80-100% high (Optical Emerald)
        ),
    }


_HATCH_PATTERN_CACHE: dict[tuple[str, tuple[float, float, float], tuple[float, float, float], float], cairo.SurfacePattern] = {}


def _make_hatch_pattern(
    kind: str,
    fg: tuple[float, float, float],
    bg: tuple[float, float, float],
    *,
    alpha: float = 0.95,
) -> cairo.SurfacePattern | None:
    """Create & cache a crisp repeating clean-room Cairo hatch pattern for Litho Hatch '87."""
    if kind == "solid":
        return None
    key = (
        str(kind),
        (round(fg[0], 3), round(fg[1], 3), round(fg[2], 3)),
        (round(bg[0], 3), round(bg[1], 3), round(bg[2], 3)),
        round(float(alpha), 3),
    )
    cached = _HATCH_PATTERN_CACHE.get(key)
    if cached is not None:
        return cached
    tile = 10
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, tile, tile)
    pcr = cairo.Context(surf)
    pcr.set_source_rgba(bg[0], bg[1], bg[2], alpha)
    pcr.paint()
    pcr.set_source_rgba(fg[0], fg[1], fg[2], 0.92)
    pcr.set_line_width(1.35)
    if kind == "diag_fwd":
        for off in (-tile, 0, tile):
            pcr.move_to(off, tile)
            pcr.line_to(off + tile, 0)
        pcr.stroke()
    elif kind == "diag_back":
        for off in (-tile, 0, tile):
            pcr.move_to(off, 0)
            pcr.line_to(off + tile, tile)
        pcr.stroke()
    elif kind == "crosshatch":
        for off in (-tile, 0, tile):
            pcr.move_to(off, tile)
            pcr.line_to(off + tile, 0)
            pcr.move_to(off, 0)
            pcr.line_to(off + tile, tile)
        pcr.set_line_width(1.0)
        pcr.stroke()
    elif kind == "horiz":
        pcr.move_to(0, 3)
        pcr.line_to(tile, 3)
        pcr.move_to(0, 8)
        pcr.line_to(tile, 8)
        pcr.stroke()
    elif kind == "stipple":
        for sx, sy in ((2.5, 2.5), (7.5, 7.5)):
            pcr.arc(sx, sy, 1.35, 0, 2 * math.pi)
            pcr.fill()
    pat = cairo.SurfacePattern(surf)
    pat.set_extend(cairo.EXTEND_REPEAT)
    pat.set_filter(cairo.FILTER_NEAREST)
    if len(_HATCH_PATTERN_CACHE) >= 256:
        _HATCH_PATTERN_CACHE.pop(next(iter(_HATCH_PATTERN_CACHE)))
    _HATCH_PATTERN_CACHE[key] = pat
    return pat


def _set_series_fill(
    cr: cairo.Context,
    pal: Mapping[str, Any],
    idx: int,
    *,
    alpha: float = 0.92,
    shade: float = 1.0,
) -> None:
    colors = pal["series"]
    col = colors[idx % len(colors)]
    r = max(0.0, min(1.0, col[0] * shade))
    g = max(0.0, min(1.0, col[1] * shade))
    b = max(0.0, min(1.0, col[2] * shade))
    if pal["is_litho"] and shade >= 0.95:
        hatches = pal["hatches"]
        hk = hatches[idx % len(hatches)]
        pat = _make_hatch_pattern(hk, (r, g, b), pal["plate"], alpha=alpha)
        if pat is not None:
            cr.set_source(pat)
            return
    cr.set_source_rgba(r, g, b, alpha)


def _draw_marker(
    cr: cairo.Context,
    x: float,
    y: float,
    radius: float,
    series_idx: int,
    col: tuple[float, float, float],
    fill_bg: tuple[float, float, float],
) -> None:
    """Draw a distinct geometric series marker (circle, square, diamond, triangle)."""
    shape = series_idx % 4
    cr.save()
    cr.new_path()
    if shape == 0:
        cr.arc(x, y, radius, 0, 2 * math.pi)
    elif shape == 1:
        cr.rectangle(x - radius * 0.85, y - radius * 0.85, radius * 1.7, radius * 1.7)
    elif shape == 2:
        cr.move_to(x, y - radius * 1.15)
        cr.line_to(x + radius * 1.15, y)
        cr.line_to(x, y + radius * 1.15)
        cr.line_to(x - radius * 1.15, y)
        cr.close_path()
    else:
        cr.move_to(x, y - radius * 1.15)
        cr.line_to(x + radius * 1.05, y + radius * 0.92)
        cr.line_to(x - radius * 1.05, y + radius * 0.92)
        cr.close_path()
    cr.set_source_rgb(*col)
    cr.fill_preserve()
    lum_bg = 0.299 * fill_bg[0] + 0.587 * fill_bg[1] + 0.114 * fill_bg[2]
    if lum_bg < 0.25:
        cr.set_source_rgba(0.98, 0.99, 1.0, 0.92)
        cr.set_line_width(1.6)
    else:
        cr.set_source_rgb(*fill_bg)
        cr.set_line_width(1.2)
    cr.stroke()
    cr.restore()


def _text(
    cr: cairo.Context,
    txt: str,
    x: float,
    y: float,
    *,
    size: float = 11.0,
    bold: bool = False,
    color: tuple[float, float, float] = (0.93, 0.95, 0.98),
    alpha: float = 1.0,
    align: str = "left",
    valign: str = "baseline",
    angle: float = 0.0,
    mono: bool = False,
) -> tuple[float, float]:
    cr.save()
    cr.select_font_face(
        _OPT_FONT_MONO if mono else _OPT_FONT_SANS,
        cairo.FONT_SLANT_NORMAL,
        cairo.FONT_WEIGHT_BOLD if bold else cairo.FONT_WEIGHT_NORMAL,
    )
    cr.set_font_size(max(7.5, float(size)))
    ext = cr.text_extents(txt)
    cr.translate(x, y)
    if abs(angle) > 1e-4:
        cr.rotate(angle)
    dx = 0.0
    if align == "center":
        dx = -(ext.width * 0.5 + ext.x_bearing)
    elif align == "right":
        dx = -(ext.width + ext.x_bearing)
    dy = 0.0
    if valign == "middle":
        dy = ext.height * 0.5
    elif valign == "top":
        dy = ext.height
    cr.set_source_rgba(color[0], color[1], color[2], alpha)
    cr.move_to(dx, dy)
    cr.show_text(txt)
    cr.new_path()
    cr.restore()
    return (ext.width, ext.height)


def _fit_text(cr: cairo.Context, txt: str, max_px: float, size: float = 10.0) -> str:
    cr.save()
    cr.select_font_face(_OPT_FONT_SANS, cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_NORMAL)
    cr.set_font_size(size)
    if cr.text_extents(txt).width <= max_px:
        cr.restore()
        return txt
    s = txt
    while len(s) > 4 and cr.text_extents(s + "..").width > max_px:
        s = s[:-1]
    cr.restore()
    return s + ".."


def _fmt_val(val: float, unit: str, value_mode: str, total: float = 100.0) -> str:
    if value_mode == "hide":
        return ""
    if value_mode == "percent":
        if unit == "%":
            return f"{val:.0f}%"
        pct = 100.0 * val / max(1e-9, total)
        return f"{pct:.0f}%"
    if unit == "%":
        return f"{val:.0f}%" if abs(val - round(val)) < 0.05 else f"{val:.1f}%"
    if abs(val - round(val)) < 0.05:
        return f"{int(round(val))}"
    return f"{val:.1f}"


def _nice_max(val: float, is_pct: bool = False) -> float:
    if is_pct:
        return 100.0
    if val <= 0:
        return 10.0
    exp = 10.0 ** math.floor(math.log10(val))
    frac = val / exp
    if frac <= 1.2:
        step = 1.2
    elif frac <= 2.0:
        step = 2.0
    elif frac <= 5.0:
        step = 5.0
    else:
        step = 10.0
    return step * exp


def _draw_3d_box_bar(
    cr: cairo.Context,
    x: float,
    y: float,
    w: float,
    h: float,
    dx: float,
    dy: float,
    pal: Mapping[str, Any],
    series_idx: int,
) -> None:
    """Draw a vertical bar with crisp isometric top cap and shaded right extrusion."""
    h = max(1.0, h)
    # Right side face (darker luminance)
    cr.move_to(x + w, y)
    cr.line_to(x + w + dx, y - dy)
    cr.line_to(x + w + dx, y + h - dy)
    cr.line_to(x + w, y + h)
    cr.close_path()
    _set_series_fill(cr, pal, series_idx, alpha=0.92, shade=0.68)
    cr.fill_preserve()
    cr.set_source_rgba(*pal["ink"], 0.35 if pal["is_litho"] else 0.25)
    cr.set_line_width(0.8)
    cr.stroke()

    # Top cap face (lighter luminance)
    cr.move_to(x, y)
    cr.line_to(x + dx, y - dy)
    cr.line_to(x + w + dx, y - dy)
    cr.line_to(x + w, y)
    cr.close_path()
    _set_series_fill(cr, pal, series_idx, alpha=0.96, shade=1.18)
    cr.fill_preserve()
    cr.set_source_rgba(*pal["ink"], 0.40 if pal["is_litho"] else 0.25)
    cr.set_line_width(0.8)
    cr.stroke()

    # Front primary face (with Litho hatch when active)
    cr.rectangle(x, y, w, h)
    _set_series_fill(cr, pal, series_idx, alpha=0.95, shade=1.0)
    cr.fill_preserve()
    cr.set_source_rgba(*pal["ink"], 0.72 if pal["is_litho"] else 0.28)
    cr.set_line_width(1.0 if pal["is_litho"] else 0.7)
    cr.stroke()


def _draw_legend_strip(
    cr: cairo.Context,
    items: Sequence[tuple[str, int, str]],
    x: float,
    y: float,
    max_w: float,
    pal: Mapping[str, Any],
    font_scale: float = 1.0,
) -> float:
    """Draw a compact horizontal swatch/marker legend strip and return its height."""
    if not items:
        return 0.0
    fs = 10.2 * font_scale
    cx = x
    cy = y
    row_h = 16.0 * font_scale
    for label, s_idx, kind in items:
        cr.select_font_face("sans-serif", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_NORMAL)
        cr.set_font_size(fs)
        tw = cr.text_extents(label).width
        item_w = 18.0 + tw + 14.0
        if cx > x and cx + item_w > x + max_w:
            cx = x
            cy += row_h
        col = pal["series"][s_idx % len(pal["series"])]
        if kind == "line":
            cr.set_source_rgb(*col)
            cr.set_line_width(2.0)
            cr.move_to(cx, cy + 5.5)
            cr.line_to(cx + 13.0, cy + 5.5)
            cr.stroke()
            _draw_marker(cr, cx + 6.5, cy + 5.5, 3.2, s_idx, col, pal["plate"])
        else:
            cr.rectangle(cx, cy + 1.0, 11.0, 9.5)
            _set_series_fill(cr, pal, s_idx, alpha=0.95)
            cr.fill_preserve()
            cr.set_source_rgba(*pal["ink"], 0.65 if pal["is_litho"] else 0.30)
            cr.set_line_width(0.8)
            cr.stroke()
        _text(cr, label, cx + 16.0, cy + 9.0, size=fs, color=pal["ink"], alpha=0.90)
        cx += item_w
    return (cy - y) + row_h


# ---------------------------------------------------------------------------
# Miniature 2x5 Visual Graph Gallery Icon Renderer
# ---------------------------------------------------------------------------


def render_gallery_icon_surface(
    graph_id: str,
    size: int = 38,
    scale: int = 1,
    *,
    litho: bool = False,
) -> cairo.ImageSurface:
    """Render one crisp clean-room miniature icon for the 2x5 Graph Gallery menu."""
    sc = max(1, int(scale))
    px = max(20, int(size))
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, px * sc, px * sc)
    surf.set_device_scale(float(sc), float(sc))
    cr = cairo.Context(surf)
    cr.set_antialias(cairo.ANTIALIAS_BEST)

    bg = (0.955, 0.948, 0.925) if litho else (0.105, 0.115, 0.145)
    ink = (0.08, 0.09, 0.12) if litho else (0.88, 0.91, 0.96)
    blue = (0.14, 0.38, 0.82) if litho else (0.23, 0.51, 0.96)
    pink = (0.84, 0.18, 0.48) if litho else (0.93, 0.28, 0.60)
    mid = (0.45, 0.48, 0.52) if litho else (0.46, 0.52, 0.62)

    pad = 1.5
    box = px - 2.0 * pad
    # Crisp architectural miniature chart frame
    cr.rectangle(pad, pad, box, box)
    cr.set_source_rgb(*bg)
    cr.fill_preserve()
    cr.set_source_rgba(*ink, 0.45 if litho else 0.25)
    cr.set_line_width(1.0)
    cr.stroke()

    m = px * 0.16
    w = px - 2.0 * m
    x0, y0 = m, m
    x1, y1 = m + w, m + w

    def _axes() -> None:
        cr.set_source_rgba(*ink, 0.72)
        cr.set_line_width(1.1)
        cr.move_to(x0, y0)
        cr.line_to(x0, y1)
        cr.line_to(x1, y1)
        cr.stroke()

    if graph_id == "pie":
        cx, cy, r = px * 0.5, px * 0.52, w * 0.44
        slices = ((0.0, 2.5, blue), (2.5, 4.4, pink), (4.4, 2 * math.pi, mid))
        for i, (a0, a1, col) in enumerate(slices):
            ox = math.cos((a0 + a1) * 0.5) * (2.0 if i == 1 else 0.0)
            oy = math.sin((a0 + a1) * 0.5) * (2.0 if i == 1 else 0.0)
            cr.move_to(cx + ox, cy + oy)
            cr.arc(cx + ox, cy + oy, r, a0 - math.pi * 0.5, a1 - math.pi * 0.5)
            cr.close_path()
            cr.set_source_rgb(*col)
            cr.fill_preserve()
            cr.set_source_rgb(*bg)
            cr.set_line_width(0.9)
            cr.stroke()
    elif graph_id == "line":
        _axes()
        for pts, col in (
            (((0.08, 0.76), (0.36, 0.48), (0.66, 0.62), (0.94, 0.18)), blue),
            (((0.08, 0.44), (0.36, 0.22), (0.66, 0.34), (0.94, 0.50)), pink),
        ):
            cr.set_source_rgb(*col)
            cr.set_line_width(1.6)
            cr.move_to(x0 + w * pts[0][0], y0 + w * pts[0][1])
            for fx, fy in pts[1:]:
                cr.line_to(x0 + w * fx, y0 + w * fy)
            cr.stroke()
            for fx, fy in pts:
                cr.arc(x0 + w * fx, y0 + w * fy, 1.8, 0, 2 * math.pi)
                cr.fill()
    elif graph_id == "area":
        _axes()
        cr.move_to(x0, y1)
        for fx, fy in ((0.0, 0.55), (0.34, 0.24), (0.68, 0.38), (1.0, 0.14)):
            cr.line_to(x0 + w * fx, y0 + w * fy)
        cr.line_to(x1, y1)
        cr.close_path()
        cr.set_source_rgba(*blue, 0.68)
        cr.fill()
        cr.move_to(x0, y1)
        for fx, fy in ((0.0, 0.80), (0.34, 0.58), (0.68, 0.68), (1.0, 0.48)):
            cr.line_to(x0 + w * fx, y0 + w * fy)
        cr.line_to(x1, y1)
        cr.close_path()
        cr.set_source_rgba(*pink, 0.85)
        cr.fill()
    elif graph_id == "scatter":
        _axes()
        cr.set_source_rgba(*pink, 0.75)
        cr.set_line_width(1.1)
        cr.move_to(x0 + w * 0.10, y0 + w * 0.82)
        cr.line_to(x0 + w * 0.94, y0 + w * 0.18)
        cr.stroke()
        for fx, fy, col in (
            (0.18, 0.78, blue), (0.30, 0.62, blue), (0.44, 0.52, blue),
            (0.62, 0.40, blue), (0.76, 0.26, blue), (0.86, 0.18, blue),
            (0.72, 0.60, pink),
        ):
            cr.set_source_rgb(*col)
            cr.arc(x0 + w * fx, y0 + w * fy, 2.0, 0, 2 * math.pi)
            cr.fill()
    elif graph_id == "vbar":
        _axes()
        bars = ((0.12, 0.52, blue), (0.34, 0.82, pink), (0.56, 0.64, blue), (0.78, 0.90, pink))
        bw = w * 0.16
        for fx, fh, col in bars:
            cr.set_source_rgb(*col)
            cr.rectangle(x0 + w * fx, y1 - w * fh, bw, w * fh)
            cr.fill()
    elif graph_id == "hbar":
        _axes()
        rows = ((0.12, 0.86, blue), (0.36, 0.64, pink), (0.60, 0.46, blue), (0.80, 0.74, mid))
        bh = w * 0.15
        for fy, fw, col in rows:
            cr.set_source_rgb(*col)
            cr.rectangle(x0 + 1.0, y0 + w * fy, w * fw, bh)
            cr.fill()
    elif graph_id == "line_bar":
        _axes()
        bw = w * 0.16
        for fx, fh in ((0.10, 0.78), (0.34, 0.44), (0.58, 0.68), (0.80, 0.90)):
            cr.set_source_rgba(*blue, 0.85)
            cr.rectangle(x0 + w * fx, y1 - w * fh, bw, w * fh)
            cr.fill()
        cr.set_source_rgb(*pink)
        cr.set_line_width(1.7)
        pts = ((0.18, 0.28), (0.42, 0.18), (0.66, 0.36), (0.88, 0.16))
        cr.move_to(x0 + w * pts[0][0], y0 + w * pts[0][1])
        for fx, fy in pts[1:]:
            cr.line_to(x0 + w * fx, y0 + w * fy)
        cr.stroke()
        for fx, fy in pts:
            cr.arc(x0 + w * fx, y0 + w * fy, 1.9, 0, 2 * math.pi)
            cr.fill()
    elif graph_id == "bar_3d":
        _axes()
        # Back row (pink) + front row (blue) isometric prisms
        for row_i, (dy, col) in enumerate(((5.0, pink), (0.0, blue))):
            for c_i, fh in enumerate((0.46, 0.72, 0.58) if row_i == 0 else (0.34, 0.54, 0.82)):
                bx = x0 + w * (0.12 + c_i * 0.27) + dy * 0.7
                bh = w * fh * 0.72
                by = y1 - bh - dy * 0.6
                bw = w * 0.18
                cr.set_source_rgb(*col)
                cr.rectangle(bx, by, bw, bh)
                cr.fill()
                cr.set_source_rgba(*ink, 0.45)
                cr.set_line_width(0.7)
                cr.rectangle(bx, by, bw, bh)
                cr.stroke()
    elif graph_id == "symbol":
        _axes()
        for r_i, (cnt, col) in enumerate(((4, blue), (3, pink), (2, blue))):
            ry = y0 + w * (0.16 + r_i * 0.30)
            for k in range(cnt):
                rx = x0 + w * (0.10 + k * 0.21)
                cr.set_source_rgb(*col)
                cr.rectangle(rx, ry, w * 0.14, w * 0.14)
                cr.fill()
    else:
        # map: 5-range choropleth territory blocks + right range key bar
        blocks = (
            (0.04, 0.08, 0.34, 0.36, blue),
            (0.40, 0.08, 0.32, 0.36, pink),
            (0.04, 0.48, 0.24, 0.42, mid),
            (0.30, 0.48, 0.42, 0.42, blue),
        )
        for fx, fy, fw, fh, col in blocks:
            cr.set_source_rgba(*col, 0.86)
            cr.rectangle(x0 + w * fx, y0 + w * fy, w * fw, w * fh)
            cr.fill_preserve()
            cr.set_source_rgb(*bg)
            cr.set_line_width(0.9)
            cr.stroke()
        # Vertical 5-step range scale strip on right
        for k in range(5):
            cr.set_source_rgba(*blue, 0.22 + 0.19 * k)
            cr.rectangle(x0 + w * 0.82, y0 + w * (0.10 + k * 0.16), w * 0.14, w * 0.14)
            cr.fill()

    return surf


# ---------------------------------------------------------------------------
# The 10 Pure-Cairo Chart Renderers
# ---------------------------------------------------------------------------


def _apply_grid_dash(cr: cairo.Context, style: str, is_litho: bool) -> bool:
    st = str(style or "none").lower()
    if st == "none":
        return False
    if st == "dotted":
        cr.set_dash([1.5, 3.0])
    elif st == "dashed":
        cr.set_dash([3.0, 3.0] if not is_litho else [2.0, 2.0])
    else:
        cr.set_dash([])
    return True


def _resolve_y_bounds(
    auto_min: float, auto_max: float, opts: Mapping[str, Any] | None
) -> tuple[float, float, int]:
    cfg = opts or {}
    if bool(cfg.get("axis_auto", True)):
        return (auto_min, auto_max, 4)
    y0 = float(cfg["y_min"]) if cfg.get("y_min") is not None else auto_min
    y1 = float(cfg["y_max"]) if cfg.get("y_max") is not None else auto_max
    if y1 <= y0:
        y1 = y0 + max(1.0, abs(auto_max - auto_min))
    step = cfg.get("y_step")
    if step is not None and float(step) > 0:
        nt = max(2, min(12, int(round((y1 - y0) / float(step)))))
    else:
        nt = 4
    return (y0, y1, nt)


def _resolve_axis_indent_px(pw: float, opts: Mapping[str, Any] | None, default_frac: float = 0.0) -> float:
    cfg = opts or {}
    raw = cfg.get("axis_indent")
    if raw is None:
        return max(0.0, float(pw) * float(default_frac))
    val = float(raw)
    if val <= 0.0:
        return 0.0
    if val < 1.0:
        return min(float(pw) * 0.25, float(pw) * val)
    return min(float(pw) * 0.25, val)


def _resolve_log_y_bounds(
    pos_values: Sequence[float], opts: Mapping[str, Any] | None
) -> tuple[float, float, dict[str, Any]]:
    cfg = opts or {}
    y_scale = str(cfg.get("y_scale") or "log_int").strip().lower()
    tpl = max(1, int(cfg.get("ticks_per_label") or 1))
    lo_data = min((v for v in pos_values if v > 0.0), default=0.1)
    hi_data = max((v for v in pos_values if v > 0.0), default=100.0)
    if not bool(cfg.get("axis_auto", True)):
        if cfg.get("y_min") is not None and float(cfg["y_min"]) > 0.0:
            lo_data = float(cfg["y_min"])
        if cfg.get("y_max") is not None and float(cfg["y_max"]) > lo_data:
            hi_data = float(cfg["y_max"])
    info = generate_log_ticks(lo_data, hi_data, mode=y_scale, ticks_per_label=tpl)
    if not bool(cfg.get("axis_auto", True)):
        y0 = float(cfg["y_min"]) if (cfg.get("y_min") is not None and float(cfg["y_min"]) > 0.0) else info["min"]
        y1 = float(cfg["y_max"]) if (cfg.get("y_max") is not None and float(cfg["y_max"]) > y0) else info["max"]
        return (y0, y1, info)
    return (info["min"], info["max"], info)


def _project_y_px(
    v: float,
    py0: float,
    ph: float,
    y_min: float,
    y_max: float,
    y_scale: str = "linear",
) -> float | None:
    y_b = py0 + ph
    if y_scale in ("log_int", "log_dec"):
        if v <= 0.0 or y_min <= 0.0 or y_max <= y_min:
            return None
        return project_log10_axis(v, y_min, y_max, y_b, ph, invert=True)
    y_span = max(1e-12, float(y_max) - float(y_min))
    return y_b - ph * (float(v) - float(y_min)) / y_span


def _extract_x_axis_curve(
    series_list: Sequence[Mapping[str, Any]], opts: Mapping[str, Any] | None
) -> tuple[Mapping[str, Any] | None, list[Mapping[str, Any]]]:
    """Honor DR Graph 1-indexed `x_axis_curve` (`1..5`) when requested."""
    cfg = opts or {}
    xc = cfg.get("x_axis_curve")
    if xc is None:
        return (None, list(series_list))
    try:
        idx = int(xc) - 1
    except (TypeError, ValueError):
        return (None, list(series_list))
    if 0 <= idx < len(series_list) and len(series_list) >= 2:
        x_ser = series_list[idx]
        y_sers = [s for i, s in enumerate(series_list) if i != idx]
        return (x_ser, y_sers)
    return (None, list(series_list))


def _resolve_numeric_x_axis(
    x_series: Mapping[str, Any],
    px0: float,
    pw: float,
    opts: Mapping[str, Any] | None,
) -> tuple[list[float | None], float, float, str, int]:
    """Project numeric values of `x_axis_curve` across `[px0 + indent, px0 + pw - indent]`."""
    cfg = opts or {}
    x_scale = str(cfg.get("x_scale") or "linear").strip().lower()
    if x_scale not in VALID_AXIS_SCALES:
        x_scale = "linear"
    indent = _resolve_axis_indent_px(pw, cfg, default_frac=0.04)
    x_vals: list[float | None] = [None if v is None else float(v) for v in (x_series.get("values") or ())]
    present = [v for v in x_vals if v is not None]
    if x_scale in ("log_int", "log_dec"):
        pos = [v for v in present if v > 0.0]
        lo_d = min(pos, default=1.0)
        hi_d = max(pos, default=100.0)
        info = generate_log_ticks(lo_d, hi_d, mode=x_scale, ticks_per_label=max(1, int(cfg.get("ticks_per_label") or 1)))
        x_min, x_max = info["min"], info["max"]
        if not bool(cfg.get("axis_auto", True)):
            if cfg.get("x_min") is not None and float(cfg["x_min"]) > 0.0:
                x_min = float(cfg["x_min"])
            if cfg.get("x_max") is not None and float(cfg["x_max"]) > x_min:
                x_max = float(cfg["x_max"])
        n_tx = len(info["major_values"])
        eff_w = max(1.0, pw - 2.0 * indent)
        xs = [
            None if (v is None or v <= 0.0) else project_log10_axis(v, x_min, x_max, px0 + indent, eff_w, invert=False)
            for v in x_vals
        ]
        return (xs, x_min, x_max, x_scale, n_tx)

    x_min = min(present, default=0.0)
    x_max = max(present, default=1.0)
    if abs(x_max - x_min) < 1e-9:
        x_max = x_min + 1.0
    n_tx = 4
    if not bool(cfg.get("axis_auto", True)):
        if cfg.get("x_min") is not None:
            x_min = float(cfg["x_min"])
        if cfg.get("x_max") is not None and float(cfg["x_max"]) > x_min:
            x_max = float(cfg["x_max"])
        if cfg.get("x_step") is not None and float(cfg["x_step"]) > 0:
            n_tx = max(2, min(12, int(round((x_max - x_min) / float(cfg["x_step"])))))
    eff_w = max(1.0, pw - 2.0 * indent)
    span = max(1e-12, x_max - x_min)
    xs = [None if v is None else (px0 + indent + eff_w * (v - x_min) / span) for v in x_vals]
    return (xs, x_min, x_max, "linear", n_tx)


def _draw_numeric_x_axis(
    cr: cairo.Context,
    px0: float,
    py0: float,
    pw: float,
    ph: float,
    x_min: float,
    x_max: float,
    x_label: str,
    pal: Mapping[str, Any],
    *,
    x_scale: str = "linear",
    n_ticks: int = 4,
    ticks_per_label: int = 1,
    axis_indent_px: float = 0.0,
    grid_x_style: str = "none",
    font_scale: float = 1.0,
) -> None:
    cr.save()
    eff_x0 = px0 + axis_indent_px
    eff_w = max(1.0, pw - 2.0 * axis_indent_px)
    tpl = max(1, int(ticks_per_label))
    if x_scale in ("log_int", "log_dec") and x_min > 0.0 and x_max > x_min:
        log_info = generate_log_ticks(x_min, x_max, mode=x_scale, ticks_per_label=tpl)
        for mv in log_info["minor_values"]:
            if x_min <= mv <= x_max:
                xx = project_log10_axis(mv, x_min, x_max, eff_x0, eff_w, invert=False)
                cr.set_source_rgba(*pal["ink"], 0.45)
                cr.set_line_width(0.8)
                cr.move_to(xx, py0 + ph)
                cr.line_to(xx, py0 + ph + 2.5)
                cr.stroke()
        for v, lbl in zip(log_info["major_values"], log_info["major_labels"]):
            if x_min - 1e-12 <= v <= x_max + 1e-12:
                xx = project_log10_axis(v, x_min, x_max, eff_x0, eff_w, invert=False)
                if _apply_grid_dash(cr, grid_x_style, bool(pal["is_litho"])):
                    cr.set_source_rgba(*pal["grid"], 0.45)
                    cr.set_line_width(0.8)
                    cr.move_to(xx, py0)
                    cr.line_to(xx, py0 + ph)
                    cr.stroke()
                    cr.set_dash([])
                cr.set_source_rgba(*pal["ink"], 0.72)
                cr.set_line_width(1.0)
                cr.move_to(xx, py0 + ph)
                cr.line_to(xx, py0 + ph + 4.5)
                cr.stroke()
                _text(cr, lbl, xx, py0 + ph + 14.0, size=9.2 * font_scale, color=pal["muted"], align="center", mono=True)
    else:
        span = max(1e-12, x_max - x_min)
        for k in range(n_ticks + 1):
            frac = k / float(n_ticks)
            xx = eff_x0 + frac * eff_w
            xv = x_min + frac * span
            if k > 0 and _apply_grid_dash(cr, grid_x_style, bool(pal["is_litho"])):
                cr.set_source_rgba(*pal["grid"], 0.45)
                cr.set_line_width(0.8)
                cr.move_to(xx, py0)
                cr.line_to(xx, py0 + ph)
                cr.stroke()
                cr.set_dash([])
            cr.set_source_rgba(*pal["ink"], 0.72)
            cr.set_line_width(1.0)
            cr.move_to(xx, py0 + ph)
            cr.line_to(xx, py0 + ph + 4.5)
            cr.stroke()
            lbl = format_dr_graph_tick(xv, span)
            _text(cr, lbl, xx, py0 + ph + 14.0, size=9.2 * font_scale, color=pal["muted"], align="center", mono=True)
            if tpl > 1 and k < n_ticks:
                for sub in range(1, tpl):
                    sub_x = eff_x0 + ((k + sub / float(tpl)) / float(n_ticks)) * eff_w
                    cr.set_source_rgba(*pal["ink"], 0.45)
                    cr.set_line_width(0.8)
                    cr.move_to(sub_x, py0 + ph)
                    cr.line_to(sub_x, py0 + ph + 2.5)
                    cr.stroke()
    if x_label:
        _text(cr, x_label, px0 + pw * 0.5, py0 + ph + 28.0, size=9.6 * font_scale, bold=True, color=pal["ink"], align="center")
    cr.restore()


def _draw_axes_and_grid(
    cr: cairo.Context,
    px0: float,
    py0: float,
    pw: float,
    ph: float,
    y_min: float,
    y_max: float,
    unit: str,
    pal: Mapping[str, Any],
    *,
    show_grid: bool = True,
    grid_y_style: str | None = None,
    x_cross_y: float | None = None,
    n_ticks: int = 4,
    font_scale: float = 1.0,
    y_scale: str = "linear",
    ticks_per_label: int = 1,
    draw_zero_baseline: bool = True,
) -> None:
    cr.save()
    gy = grid_y_style if grid_y_style is not None else ("dashed" if show_grid else "none")
    tpl = max(1, int(ticks_per_label))
    if y_scale in ("log_int", "log_dec") and y_min > 0.0 and y_max > y_min:
        log_info = generate_log_ticks(y_min, y_max, mode=y_scale, ticks_per_label=tpl, unit=unit)
        # Minor sub-ticks along log decades
        for mv in log_info["minor_values"]:
            if y_min <= mv <= y_max:
                my = project_log10_axis(mv, y_min, y_max, py0 + ph, ph, invert=True)
                cr.set_source_rgba(*pal["ink"], 0.45)
                cr.set_line_width(0.8)
                cr.move_to(px0 - 2.5, my)
                cr.line_to(px0, my)
                cr.stroke()
        for t_i, (val, lbl) in enumerate(zip(log_info["major_values"], log_info["major_labels"])):
            if not (y_min - 1e-12 <= val <= y_max + 1e-12):
                continue
            yy = project_log10_axis(val, y_min, y_max, py0 + ph, ph, invert=True)
            if t_i > 0 and _apply_grid_dash(cr, gy, bool(pal["is_litho"])):
                cr.set_source_rgba(*pal["grid"], 0.62 if pal["is_litho"] else 0.45)
                cr.set_line_width(0.8)
                cr.move_to(px0, yy)
                cr.line_to(px0 + pw, yy)
                cr.stroke()
                cr.set_dash([])
            cr.set_source_rgba(*pal["ink"], 0.72)
            cr.set_line_width(1.0)
            cr.move_to(px0 - 4.5, yy)
            cr.line_to(px0, yy)
            cr.stroke()
            _text(cr, lbl, px0 - 7.0, yy, size=9.4 * font_scale, color=pal["muted"], align="right", valign="middle", mono=True)
    else:
        y_span = max(1e-12, float(y_max) - float(y_min))
        for t_i in range(n_ticks + 1):
            frac = t_i / float(n_ticks)
            yy = py0 + ph - frac * ph
            val = y_min + frac * y_span
            if t_i > 0 and _apply_grid_dash(cr, gy, bool(pal["is_litho"])):
                cr.set_source_rgba(*pal["grid"], 0.62 if pal["is_litho"] else 0.45)
                cr.set_line_width(0.8)
                cr.move_to(px0, yy)
                cr.line_to(px0 + pw, yy)
                cr.stroke()
                cr.set_dash([])
            # Major tick mark
            cr.set_source_rgba(*pal["ink"], 0.70)
            cr.set_line_width(1.0)
            cr.move_to(px0 - 4.0, yy)
            cr.line_to(px0, yy)
            cr.stroke()
            lbl = format_dr_graph_tick(val, y_span, unit)
            _text(cr, lbl, px0 - 7.0, yy, size=9.6 * font_scale, color=pal["muted"], align="right", valign="middle", mono=True)
            # Minor sub-ticks when ticks_per_label > 1
            if tpl > 1 and t_i < n_ticks:
                for sub in range(1, tpl):
                    sub_y = py0 + ph - ((t_i + sub / float(tpl)) / float(n_ticks)) * ph
                    cr.set_source_rgba(*pal["ink"], 0.45)
                    cr.set_line_width(0.8)
                    cr.move_to(px0 - 2.5, sub_y)
                    cr.line_to(px0, sub_y)
                    cr.stroke()

    # Crisp L-axis lines
    cr.set_source_rgba(*pal["ink"], 0.80)
    cr.set_line_width(1.25)
    cr.move_to(px0, py0)
    cr.line_to(px0, py0 + ph)
    cr.line_to(px0 + pw, py0 + ph)
    cr.stroke()

    # Prominent zero baseline when signed negative values span zero
    if draw_zero_baseline and y_scale == "linear" and y_min < 0.0 < y_max:
        y_zero = py0 + ph - ((0.0 - y_min) / max(1e-12, (y_max - y_min))) * ph
        cr.set_source_rgba(*pal["ink"], 0.88)
        cr.set_line_width(1.35)
        cr.move_to(px0, y_zero)
        cr.line_to(px0 + pw, y_zero)
        cr.stroke()

    # Optional Chapter 5 X-Axis Crosses Y At baseline
    if x_cross_y is not None and y_min < float(x_cross_y) < y_max:
        cy = _project_y_px(float(x_cross_y), py0, ph, y_min, y_max, y_scale=y_scale)
        if cy is not None:
            cr.set_source_rgba(*pal["series"][1], 0.72)
            cr.set_line_width(1.3)
            cr.move_to(px0, cy)
            cr.line_to(px0 + pw, cy)
            cr.stroke()
            _text(
                cr, f"X-cross={float(x_cross_y):.1f}{unit}", px0 + pw - 4.0, cy - 5.0,
                size=8.4 * font_scale, color=pal["series"][1], align="right", mono=True,
            )
    cr.restore()


def _draw_x_category_labels(
    cr: cairo.Context,
    cats: Sequence[str],
    x_centers: Sequence[float],
    y_axis: float,
    slot_w: float,
    pal: Mapping[str, Any],
    *,
    label_mode: str = "near",
    font_scale: float = 1.0,
) -> None:
    if label_mode == "hide" or not cats:
        return
    fs = 9.5 * font_scale
    cr.select_font_face("sans-serif", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_NORMAL)
    cr.set_font_size(fs)
    max_tw = max((cr.text_extents(c).width for c in cats), default=0.0)
    rotate = max_tw > max(26.0, slot_w * 0.90)
    step = 1
    if len(cats) > 14 and slot_w < 24.0:
        step = max(2, int(math.ceil(24.0 / max(1.0, slot_w))))

    for i, (cat, xc) in enumerate(zip(cats, x_centers)):
        if i % step != 0 and i != len(cats) - 1:
            continue
        if rotate:
            short = _fit_text(cr, cat, 82.0, fs)
            _text(cr, short, xc + 3.0, y_axis + 9.0, size=fs, color=pal["ink"], alpha=0.88, align="right", angle=-0.52)
        else:
            short = _fit_text(cr, cat, max(32.0, slot_w * 0.95), fs)
            _text(cr, short, xc, y_axis + 14.0, size=fs, color=pal["ink"], alpha=0.88, align="center")


def _render_pie(
    cr: cairo.Context,
    px0: float,
    py0: float,
    pw: float,
    ph: float,
    dataset: Mapping[str, Any],
    opts: Mapping[str, Any],
    pal: Mapping[str, Any],
    hit_regions: list[dict[str, Any]],
    font_scale: float,
) -> None:
    raw_slices = list(dataset.get("pie_slices") or [])
    if not raw_slices:
        # Derive slices from series[0] using abs(v) per GEM Graph p. 3-14 when pie_slices omitted
        cats_fb = list(dataset.get("categories") or [])
        fulls_fb = list(dataset.get("full_labels") or cats_fb)
        ser_fb = list(dataset.get("series") or [])
        if cats_fb and ser_fb:
            for i, v in enumerate(ser_fb[0].get("values") or []):
                if i < len(cats_fb) and v is not None and abs(float(v)) > 0.0:
                    raw_slices.append(
                        {
                            "label": cats_fb[i],
                            "full_label": fulls_fb[i] if i < len(fulls_fb) else cats_fb[i],
                            "value": abs(float(v)),
                            "detail": f"{float(v):.2f}",
                        }
                    )

    # Apply abs(v) per GEM Graph p. 3-14 and filter zero-magnitude entries
    slices: list[dict[str, Any]] = []
    for sl in raw_slices:
        if sl.get("value") is None:
            continue
        av = abs(float(sl["value"]))
        if av > 0.0:
            slices.append({**dict(sl), "value": av})

    if not slices:
        _text(cr, "No non-zero slice totals in active lens.", px0 + pw * 0.5, py0 + ph * 0.5, size=12.0, color=pal["muted"], align="center")
        return

    # DR Graph pp. 6-17..6-18 optional slice sorting ("none" | "asc" | "desc")
    sort_order = str(opts.get("sort_order") or "none").strip().lower()
    if sort_order == "asc":
        slices.sort(key=lambda s: float(s["value"]))
    elif sort_order == "desc":
        slices.sort(key=lambda s: float(s["value"]), reverse=True)

    # Chapter 6 optional <5% small-slice consolidation before top-8 cap
    min_pct = float(opts.get("pie_consolidate_pct") or 0.0)
    if min_pct > 0.0 and len(slices) > 2:
        raw_tot = max(1e-9, sum(float(s["value"]) for s in slices))
        major = [s for s in slices if (100.0 * float(s["value"]) / raw_tot) >= min_pct]
        minor = [s for s in slices if (100.0 * float(s["value"]) / raw_tot) < min_pct]
        if major and minor:
            rem_v = sum(float(s["value"]) for s in minor)
            major.append(
                {
                    "label": f"Other (<{min_pct:.0f}%)",
                    "full_label": f"{len(minor)} slices below {min_pct:.0f}%",
                    "value": rem_v,
                    "detail": f"{rem_v:.0f}",
                }
            )
            slices = major

    # Keep top 8 slices and fold remainder cleanly into "Other"
    if len(slices) > 8:
        top = slices[:7]
        rem = sum(float(s["value"]) for s in slices[7:])
        top.append({"label": f"Other ({len(slices) - 7})", "full_label": "Remaining models", "value": rem, "detail": f"{rem:.0f}"})
        slices = top

    total = max(1e-12, sum(abs(float(s["value"])) for s in slices))
    enhanced_3d = bool(opts.get("enhanced_3d", False))
    label_mode = str(opts.get("label_mode") or "near")
    value_mode = str(opts.get("value_mode") or "actual")
    start_mode = str(opts.get("start_mode") or "12oclock_cw").strip().lower()
    if start_mode not in ("12oclock_cw", "3oclock_ccw"):
        start_mode = "12oclock_cw"
    is_ccw = start_mode == "3oclock_ccw"

    use_right_legend = label_mode == "legend"
    cx = px0 + (pw * 0.36 if use_right_legend else pw * 0.50)
    cy = py0 + ph * (0.48 if enhanced_3d else 0.50)
    avail_r = min((pw * 0.30 if use_right_legend else pw * 0.28), ph * 0.38)
    r = max(36.0, avail_r)
    tilt = 0.66 if enhanced_3d else 1.0
    depth = max(10.0, r * 0.22) if enhanced_3d else 0.0

    # Support multi-slice click-to-explode (fallback: largest slice focal emphasis)
    lead_idx = max(range(len(slices)), key=lambda i: float(slices[i]["value"]))
    explicit_exp = set(opts.get("exploded_slices") or ())
    exploded_set = explicit_exp if explicit_exp else {lead_idx}
    explode_dist = min(12.0, r * 0.09) if len(slices) >= 2 else 0.0

    # Exact 2*pi angular conservation: Delta_theta_i = 2*pi * abs(v_i) / total (zero artificial floor!)
    spans: list[tuple[float, float, float, float, float, float]] = []
    ang = 0.0 if is_ccw else (-math.pi * 0.5)
    for i, sl in enumerate(slices):
        av = abs(float(sl["value"]))
        sweep = 2.0 * math.pi * av / total
        if is_ccw:
            # 3:00 CCW in screen Y-down coordinates sweeps decreasing Cairo angle [ang -> ang - sweep]
            a_end = ang - sweep
            mid = ang - sweep * 0.5
            a_lo, a_hi = a_end, ang
            ang = a_end
        else:
            a_end = ang + sweep
            mid = ang + sweep * 0.5
            a_lo, a_hi = ang, a_end
            ang = a_end
        is_exp = i in exploded_set
        ex = math.cos(mid) * (explode_dist if is_exp else 0.0)
        ey = math.sin(mid) * (explode_dist * tilt if is_exp else 0.0)
        spans.append((a_lo, a_hi, mid, ex, ey, sweep))

    # Enhanced 3D extruded cylindrical skirt drawn strictly on front-facing hemisphere (sin(theta) > 0)
    if enhanced_3d:
        for i, (a0, a1, _mid, ex, ey, _sweep) in enumerate(spans):
            # Intersect [a0, a1] with front-facing intervals (sin(theta) > 0 -> (-2pi,-pi), (0,pi), (2pi,3pi))
            front_segs: list[tuple[float, float]] = []
            for f0, f1 in ((-2.0 * math.pi, -math.pi), (0.0, math.pi), (2.0 * math.pi, 3.0 * math.pi)):
                s0 = max(a0, f0)
                s1 = min(a1, f1)
                if s1 - s0 > 1e-4:
                    front_segs.append((s0, s1))
            for s0, s1 in front_segs:
                steps = max(8, int((s1 - s0) * 20))
                cr.save()
                pts_top = [
                    (
                        cx + ex + math.cos(s0 + (s1 - s0) * (k / float(steps))) * r,
                        cy + ey + math.sin(s0 + (s1 - s0) * (k / float(steps))) * r * tilt,
                    )
                    for k in range(steps + 1)
                ]
                cr.move_to(pts_top[0][0], pts_top[0][1])
                for xk, yk in pts_top[1:]:
                    cr.line_to(xk, yk)
                for xk, yk in reversed(pts_top):
                    cr.line_to(xk, yk + depth)
                cr.close_path()
                _set_series_fill(cr, pal, i, alpha=0.92, shade=0.68)
                cr.fill_preserve()
                cr.set_source_rgba(*pal["ink"], 0.35)
                cr.set_line_width(0.8)
                cr.stroke()
                cr.restore()

    # Primary top slices (Obsidian Optical luminous donut/pie wedges OR classic Litho slices)
    is_obs = bool(pal.get("is_obsidian")) and not bool(pal.get("is_litho"))
    inner_r = (r * 0.44) if (is_obs and not enhanced_3d and r >= 48.0) else 0.0
    for i, (a0, a1, mid, ex, ey, sweep) in enumerate(spans):
        if is_obs:
            _draw_optical_pie_wedge(cr, cx + ex, cy + ey, r, a0, a1, tilt, i, inner_r=inner_r)
        else:
            cr.save()
            cr.new_path()
            cr.save()
            cr.translate(cx + ex, cy + ey)
            cr.scale(1.0, tilt)
            cr.move_to(0.0, 0.0)
            cr.arc(0.0, 0.0, r, a0, a1)
            cr.close_path()
            cr.restore()
            _set_series_fill(cr, pal, i, alpha=0.95)
            cr.fill_preserve()
            cr.set_source_rgb(*pal["plate"])
            cr.set_line_width(1.6)
            cr.stroke()
            cr.restore()

        val = float(slices[i]["value"])
        pct = 100.0 * val / total
        hit_regions.append(
            {
                "kind": "pie",
                "slice_idx": i,
                "cx": cx + ex,
                "cy": cy + ey,
                "r": r,
                "tilt": tilt,
                "a0": a0,
                "a1": a1,
                "sweep_rad": sweep,
                "start_mode": start_mode,
                "sort_order": sort_order,
                "value": val,
                "title": str(slices[i].get("full_label") or slices[i]["label"]),
                "detail": f"{val:.0f} ({pct:.1f}%) | {slices[i].get('detail', '')} [click to explode]",
            }
        )

    # Frosted obsidian center medallion readout in 2D Obsidian Optical donut mode
    if inner_r > 22.0:
        disc_r = max(16.0, inner_r - max(4.0, explode_dist * 0.72))
        cr.save()
        cr.new_path()
        cr.arc(cx, cy, disc_r, 0.0, 2.0 * math.pi)
        cr.set_source_rgba(0.031, 0.043, 0.071, 0.96)
        cr.fill_preserve()
        cr.set_source_rgba(1.0, 1.0, 1.0, 0.16)
        cr.set_line_width(1.0)
        cr.stroke()
        cr.restore()
        tot_lbl = f"{total:.0f}" if abs(total - round(total)) < 0.05 else f"{total:.1f}"
        _text(cr, "TOTAL", cx, cy - 11.0 * font_scale, size=7.8 * font_scale, color=pal["muted"], align="center", valign="middle", mono=True)
        _text(cr, tot_lbl, cx, cy + 4.0 * font_scale, size=14.5 * font_scale, bold=True, color=pal["ink"], align="center", valign="middle", mono=True)
        _text(cr, f"{len(slices)} slices", cx, cy + 18.0 * font_scale, size=7.6 * font_scale, color=pal["muted"], align="center", valign="middle", mono=True)

    # Labels: Near callouts with vertical de-overlap, OR Right Legend
    if label_mode == "near":
        left_lbls: list[dict[str, Any]] = []
        right_lbls: list[dict[str, Any]] = []
        for i, (_a0, _a1, mid, ex, ey, _sweep) in enumerate(spans):
            val = float(slices[i]["value"])
            pct = 100.0 * val / total
            v_str = _fmt_val(val, "", value_mode, total=total)
            if is_obs and value_mode == "actual":
                txt = f"{slices[i]['label']}  {v_str} ({pct:.0f}%)"
            else:
                txt = f"{slices[i]['label']} ({v_str})" if v_str else str(slices[i]["label"])
            anchor_x = cx + ex + math.cos(mid) * (r * 0.98)
            anchor_y = cy + ey + math.sin(mid) * (r * tilt * 0.98)
            item = {"i": i, "ax": anchor_x, "ay": anchor_y, "ty": anchor_y, "txt": txt}
            if math.cos(mid) >= 0:
                right_lbls.append(item)
            else:
                left_lbls.append(item)

        min_gap = 18.0 * font_scale if is_obs else 15.0 * font_scale
        for side_list in (left_lbls, right_lbls):
            side_list.sort(key=lambda d: d["ty"])
            for k in range(1, len(side_list)):
                if side_list[k]["ty"] - side_list[k - 1]["ty"] < min_gap:
                    side_list[k]["ty"] = side_list[k - 1]["ty"] + min_gap
            # Keep inside vertical bounds
            if side_list and side_list[-1]["ty"] > py0 + ph - 12.0:
                shift = side_list[-1]["ty"] - (py0 + ph - 12.0)
                for it in side_list:
                    it["ty"] -= shift

        for is_right, side_list in ((False, left_lbls), (True, right_lbls)):
            lx = (cx + r + 28.0) if is_right else (cx - r - 28.0)
            lx = min(px0 + pw - 110.0, lx) if is_right else max(px0 + 110.0, lx)
            for it in side_list:
                col_i = pal["series"][it["i"] % len(pal["series"])]
                cr.set_source_rgba(*(col_i if is_obs else pal["muted"]), 0.62 if is_obs else 0.72)
                cr.set_line_width(1.05 if is_obs else 0.95)
                cr.move_to(it["ax"], it["ay"])
                elbow_x = lx - 10.0 if is_right else lx + 10.0
                cr.line_to(elbow_x, it["ty"])
                cr.line_to(lx, it["ty"])
                cr.stroke()
                if is_obs:
                    cr.new_path()
                    cr.arc(lx, it["ty"], 2.8, 0.0, 2.0 * math.pi)
                    cr.set_source_rgb(*col_i)
                    cr.fill()
                max_txt_px = (px0 + pw - lx - 10.0) if is_right else (lx - px0 - 10.0)
                fitted = _fit_text(cr, it["txt"], max(56.0, max_txt_px), 9.8 * font_scale)
                _text(
                    cr,
                    fitted,
                    lx + (8.0 if is_right else -8.0) if is_obs else lx + (4.0 if is_right else -4.0),
                    it["ty"],
                    size=9.8 * font_scale,
                    bold=is_obs,
                    color=pal["ink"],
                    align="left" if is_right else "right",
                    valign="middle",
                )
    elif use_right_legend:
        lx = px0 + pw * 0.67
        ly = py0 + 20.0
        row_h = min(24.0, (ph - 30.0) / max(1, len(slices)))
        for i, sl in enumerate(slices):
            val = float(sl["value"])
            v_str = _fmt_val(val, "", value_mode, total=total)
            cr.rectangle(lx, ly + i * row_h, 11.0, 11.0)
            _set_series_fill(cr, pal, i, alpha=0.95)
            cr.fill_preserve()
            cr.set_source_rgba(*pal["ink"], 0.55)
            cr.set_line_width(0.8)
            cr.stroke()
            txt = f"{sl['label']}  {v_str}" if v_str else str(sl["label"])
            fitted = _fit_text(cr, txt, max(60.0, px0 + pw - lx - 22.0), 10.0 * font_scale)
            _text(cr, fitted, lx + 16.0, ly + i * row_h + 9.0, size=10.0 * font_scale, color=pal["ink"])


def _render_line(
    cr: cairo.Context,
    px0: float,
    py0: float,
    pw: float,
    ph: float,
    dataset: Mapping[str, Any],
    opts: Mapping[str, Any],
    pal: Mapping[str, Any],
    hit_regions: list[dict[str, Any]],
    font_scale: float,
) -> None:
    cats = list(dataset.get("categories") or [])
    fulls = list(dataset.get("full_labels") or cats)
    raw_series_all = list(dataset.get("series") or [])
    x_curve, y_series_pool = _extract_x_axis_curve(raw_series_all, opts)
    series_list = y_series_pool[:5] if x_curve is not None else y_series_pool[:3]
    if not cats or not series_list:
        return

    acc_mode = bool(opts.get("line_accumulate", False))
    norm_100 = bool(opts.get("normalize_100", False))
    y_scale = str(opts.get("y_scale") or "linear").strip().lower()
    if y_scale not in VALID_AXIS_SCALES:
        y_scale = "linear"
    tpl = max(1, int(opts.get("ticks_per_label") or 1))

    plot_series: list[tuple[str, list[float | None], str]] = []
    raw_vals: list[list[float | None]] = []
    for s in series_list:
        vals_opt: list[float | None] = [None if v is None else float(v) for v in s["values"]]
        if acc_mode:
            run = 0.0
            acc_out: list[float | None] = []
            for v in vals_opt:
                if v is None:
                    acc_out.append(None)
                else:
                    run += v
                    acc_out.append(run)
            vals_opt = acc_out
        raw_vals.append(vals_opt)
    if norm_100 and raw_vals:
        n_c = len(cats)
        row_tots = [
            max(
                1e-9,
                sum(
                    abs(raw_vals[si][i])
                    for si in range(len(raw_vals))
                    if i < len(raw_vals[si]) and raw_vals[si][i] is not None
                ),
            )
            for i in range(n_c)
        ]
        for si in range(len(raw_vals)):
            raw_vals[si] = [
                None if raw_vals[si][i] is None else round(100.0 * raw_vals[si][i] / row_tots[i], 1)
                for i in range(len(raw_vals[si]))
            ]
    all_present: list[float] = []
    for s, vals_opt in zip(series_list, raw_vals):
        present = [v for v in vals_opt if v is not None]
        all_present.extend(present)
        plot_series.append((str(s["name"]), vals_opt, "%" if norm_100 else str(s.get("unit") or "")))

    min_v = min(all_present, default=0.0)
    max_v = max(all_present, default=1.0)
    is_pct = norm_100 or ((not acc_mode) and all(u == "%" for _, _, u in plot_series) and min_v >= 0.0)
    if y_scale in ("log_int", "log_dec"):
        y_min, y_max, _log_info = _resolve_log_y_bounds([v for v in all_present if v > 0.0], opts)
        n_ticks = 4
        unit = "%" if is_pct else ""
    else:
        auto_ymin = 0.0 if min_v >= 0.0 else -_nice_max(abs(min_v) * 1.08)
        ex_max = _opt_float(dataset.get("exact_max"))
        auto_ymax = (
            100.0
            if norm_100
            else (ex_max if (ex_max is not None and ex_max > auto_ymin) else (0.0 if max_v <= 0.0 and min_v < 0.0 else _nice_max(max(0.0, max_v) * (1.08 if not is_pct else 1.0), is_pct=is_pct)))
        )
        y_min, y_max, n_ticks = _resolve_y_bounds(auto_ymin, auto_ymax, opts)
        unit = "%" if is_pct else ""

    is_obs = bool(pal.get("is_obsidian")) and not bool(pal.get("is_litho"))
    kpi_rail = list(dataset.get("kpi_rail") or [])
    has_rail = bool(kpi_rail) and is_obs and pw >= 540.0
    rail_w = min(225.0, pw * 0.27) if has_rail else 0.0
    rail_gap = 18.0 if has_rail else 0.0
    plot_pw = max(120.0, pw - rail_w - rail_gap)
    top_head = 16.0 if is_obs else 0.0
    py0 = py0 + top_head
    ph = max(40.0, ph - top_head)
    full_pw = pw
    pw = plot_pw

    _draw_axes_and_grid(
        cr, px0, py0, pw, ph, y_min, y_max, unit, pal,
        show_grid=bool(opts.get("show_grid", True)),
        grid_y_style=opts.get("grid_y_style"),
        x_cross_y=opts.get("x_cross_y"),
        n_ticks=n_ticks,
        font_scale=font_scale,
        y_scale=y_scale,
        ticks_per_label=tpl,
        draw_zero_baseline=True,
    )

    n = len(cats)
    indent_px = _resolve_axis_indent_px(pw, opts, default_frac=0.04)
    if x_curve is not None:
        xs_opt, x_min_num, x_max_num, x_scale_num, n_tx = _resolve_numeric_x_axis(x_curve, px0, pw, opts)
        slot_w = pw / max(1, n)
    else:
        eff_w = max(1.0, pw - 2.0 * indent_px)
        xs_opt = [px0 + (pw * 0.5 if n == 1 else (indent_px + eff_w * i / float(n - 1))) for i in range(n)]
        slot_w = pw / max(1, n)

    # Dashed OLS trendline for Series 0 plotting strictly against (y_min, y_max)!
    # Suppressed when an explicit stopping/threshold horizon (e.g. Hoeffding-Ville) is plotted
    has_th = isinstance(dataset.get("threshold_horizon"), Mapping) and dataset["threshold_horizon"].get("value") is not None
    present_s0 = [(i, v) for i, v in enumerate(plot_series[0][1]) if v is not None and i < len(xs_opt) and xs_opt[i] is not None]
    ols_badge_info: tuple[str, bool] | None = None
    if len(present_s0) >= 3 and y_scale == "linear" and not has_th:
        ols = OnlineLinearRegression(window=None)
        for i, v in present_s0:
            x_reg = float(x_curve["values"][i]) if (x_curve is not None and x_curve["values"][i] is not None) else float(i)
            ols.update(x_reg, v)
        fit = ols.fit()
        if x_curve is not None:
            valid_x = [float(x_curve["values"][i]) for i, _ in present_s0 if x_curve["values"][i] is not None]
            xr0, xr1 = min(valid_x), max(valid_x)
            x_start_px = min(xs_opt[i] for i, _ in present_s0 if xs_opt[i] is not None)
            x_end_px = max(xs_opt[i] for i, _ in present_s0 if xs_opt[i] is not None)
        else:
            xr0, xr1 = 0.0, float(n - 1)
            x_start_px = float(xs_opt[0])
            x_end_px = float(xs_opt[-1])
        y_start_val = fit["intercept"] + fit["slope"] * xr0
        y_end_val = fit["intercept"] + fit["slope"] * xr1
        y_start = _project_y_px(y_start_val, py0, ph, y_min, y_max, y_scale="linear")
        y_end = _project_y_px(y_end_val, py0, ph, y_min, y_max, y_scale="linear")
        if y_start is not None and y_end is not None:
            cr.save()
            cr.rectangle(px0, py0, pw, ph)
            cr.clip()
            cr.set_source_rgba(*pal["muted"], 0.65)
            cr.set_line_width(1.25)
            cr.set_dash([5.0, 4.0])
            cr.move_to(x_start_px, y_start)
            cr.line_to(x_end_px, y_end)
            cr.stroke()
            cr.restore()
            ols_badge_info = (f"OLS slope={fit['slope']:+.2f}  R^2={fit['r_squared']:.2f}", fit["slope"] > 0.0)

    # Optional translucent confidence sequence / interval ribbons (Wilke Ch. 16)
    conf_bands = list(dataset.get("confidence_bands") or [])
    if is_obs and conf_bands and y_scale == "linear":
        for band in conf_bands:
            if not isinstance(band, Mapping):
                continue
            lo_seq = list(band.get("low") or [])
            hi_seq = list(band.get("high") or [])
            b_tone = str(band.get("tone") or "blue")
            b_alpha = float(band.get("alpha", 0.16))
            up_pts: list[tuple[float, float]] = []
            lo_pts: list[tuple[float, float]] = []
            for i in range(min(len(xs_opt), len(lo_seq), len(hi_seq))):
                xi = xs_opt[i]
                if xi is None or lo_seq[i] is None or hi_seq[i] is None:
                    continue
                y_hi_px = _project_y_px(float(hi_seq[i]), py0, ph, y_min, y_max, y_scale="linear")
                y_lo_px = _project_y_px(float(lo_seq[i]), py0, ph, y_min, y_max, y_scale="linear")
                if y_hi_px is not None and y_lo_px is not None:
                    up_pts.append((float(xi), float(y_hi_px)))
                    lo_pts.append((float(xi), float(y_lo_px)))
            if len(up_pts) >= 2:
                cr.save()
                cr.rectangle(px0 - 1.0, py0 - 1.0, pw + 2.0, ph + 2.0)
                cr.clip()
                _draw_optical_confidence_band(cr, up_pts, lo_pts, b_tone, fill_alpha=b_alpha)
                cr.restore()

    value_mode = str(opts.get("value_mode") or "actual")
    y_zero_px = _project_y_px(max(y_min, 0.0), py0, ph, y_min, y_max, y_scale=y_scale) or (py0 + ph)
    for s_idx, (sname, vals_opt, sunit) in enumerate(plot_series):
        col = pal["series"][s_idx % len(pal["series"])]
        pts_opt: list[tuple[float, float] | None] = []
        for i in range(min(len(vals_opt), len(xs_opt))):
            v_i = vals_opt[i]
            x_i = xs_opt[i]
            if v_i is None or x_i is None:
                pts_opt.append(None)
                continue
            y_px = _project_y_px(v_i, py0, ph, y_min, y_max, y_scale=y_scale)
            pts_opt.append(None if y_px is None else (x_i, y_px))

        cr.save()
        cr.rectangle(px0 - 2.0, py0 - 2.0, pw + 4.0, ph + 4.0)
        cr.clip()
        if is_obs:
            _draw_optical_line_series(
                cr,
                pts_opt,
                s_idx,
                line_width=2.6 if s_idx == 0 else 2.1,
                fill_y_base=(y_zero_px if (s_idx == 0 and not conf_bands) else None),
                fill_y_top=py0,
                fill_alpha=0.22,
            )
        else:
            cr.set_source_rgb(*col)
            cr.set_line_width(2.2 if s_idx == 0 else 1.8)
            if pal["is_litho"] and s_idx == 1:
                cr.set_dash([6.0, 3.0])
            elif pal["is_litho"] and s_idx == 2:
                cr.set_dash([2.5, 2.5])
            # Explicitly break line stroke across None missing-data gaps!
            pen_down = False
            for pt in pts_opt:
                if pt is None:
                    pen_down = False
                    continue
                if not pen_down:
                    cr.move_to(pt[0], pt[1])
                    pen_down = True
                else:
                    cr.line_to(pt[0], pt[1])
            cr.stroke()
        cr.restore()

        s_tot = max(1.0, sum(abs(v) for v in vals_opt if v is not None))
        for i, pt in enumerate(pts_opt):
            if pt is None or vals_opt[i] is None:
                continue
            xk, yk = pt
            val_i = float(vals_opt[i])
            if is_obs:
                _draw_optical_node(cr, xk, yk, 4.6 if s_idx == 0 else 3.8, s_idx, s_idx, halo=(s_idx == 0 and n <= 16))
            else:
                _draw_marker(cr, xk, yk, 4.2 if s_idx == 0 else 3.6, s_idx, col, pal["plate"])
            if s_idx == 0 and value_mode != "hide" and (n <= 12 or i % 2 == 0):
                if dataset.get("sparse_value_labels"):
                    # Show label only on final point (or single unique peak far from index 0) for clean dense sequential plots
                    max_v_s0 = max((float(x) for x in vals_opt if x is not None), default=0.0)
                    is_key_pt = (i == n - 1) or (i > 0 and val_i >= max_v_s0 - 1e-6 and val_i > 0.05 and max_v_s0 > float(vals_opt[0] or 0.0) + 0.15)
                    if not is_key_pt:
                        hit_regions.append(
                            {
                                "kind": "point",
                                "cx": xk,
                                "cy": yk,
                                "r": 11.0,
                                "value": val_i,
                                "y_min": y_min,
                                "y_max": y_max,
                                "plot_y0": py0,
                                "plot_h": ph,
                                "title": f"{fulls[i]} | {sname}",
                                "detail": f"{val_i:.2f}{sunit if not acc_mode else ''}" + (" (cumulative)" if acc_mode else ""),
                            }
                        )
                        continue
                vt = _fmt_val(val_i, sunit if not acc_mode else "", value_mode, total=s_tot)
                lbl_y = max(py0 - 7.0, min(py0 + ph - 6.0, yk - 9.5 if val_i >= 0.0 else yk + 13.0)) if is_obs else max(py0 + 11.0, min(py0 + ph - 6.0, yk - 8.0 if val_i >= 0.0 else yk + 13.0))
                _text(cr, vt, xk, lbl_y, size=8.8 * font_scale, bold=is_obs, color=pal["ink"], align="center", mono=True)
            hit_regions.append(
                {
                    "kind": "point",
                    "cx": xk,
                    "cy": yk,
                    "r": 11.0,
                    "value": val_i,
                    "y_min": y_min,
                    "y_max": y_max,
                    "plot_y0": py0,
                    "plot_h": ph,
                    "title": f"{fulls[i]} | {sname}",
                    "detail": f"{val_i:.1f}{sunit if not acc_mode else ''}" + (" (cumulative)" if acc_mode else ""),
                }
            )

    # Optional horizontal Threshold / Ville Stopping Horizon on Line Graphs
    th = dataset.get("threshold_horizon")
    if isinstance(th, Mapping) and th.get("value") is not None and y_scale == "linear":
        tv = float(th["value"])
        if y_min < tv < y_max:
            ty = _project_y_px(tv, py0, ph, y_min, y_max, y_scale="linear")
            if ty is not None:
                tone_h = str(th.get("tone") or "pink")
                th_col = _resolve_optical_tone(tone_h)["bright"]
                cr.save()
                cr.set_source_rgba(*th_col, 0.92)
                cr.set_line_width(1.8)
                cr.set_dash([6.0, 4.0])
                cr.move_to(px0, ty)
                cr.line_to(px0 + pw, ty)
                cr.stroke()
                cr.restore()
                th_lbl = str(th.get("label") or f"Threshold = {tv:.2f}")
                pill_cx = px0 + min(pw * 0.34, 155.0)
                pill_cy = max(py0 - 1.0, ty - 20.0)
                _draw_glass_callout_pill(cr, pill_cx, pill_cy, th_lbl, "", tone_h, font_scale=font_scale * 0.84)

    if has_rail:
        _draw_kpi_rail(cr, px0 + plot_pw + rail_gap, py0, rail_w, ph, kpi_rail, font_scale=font_scale)

    if ols_badge_info is not None:
        ols_txt, ols_on_left = ols_badge_info
        if is_obs:
            # Rising line -> top-left open corner; declining line -> bottom-left open corner (zero collision!)
            bx_ols = px0 + 118.0
            by_ols = (py0 + 22.0) if ols_on_left else (py0 + ph - 22.0)
            _draw_glass_callout_pill(cr, bx_ols, by_ols, ols_txt, "", "blue", font_scale=font_scale * 0.84)
        else:
            _text(
                cr,
                ols_txt,
                (px0 + 10.0) if ols_on_left else (px0 + pw - 6.0),
                py0 + 12.0,
                size=9.2 * font_scale,
                color=pal["muted"],
                align="left" if ols_on_left else "right",
                mono=True,
            )

    if x_curve is not None:
        _draw_numeric_x_axis(
            cr, px0, py0, pw, ph, x_min_num, x_max_num, str(x_curve.get("name") or "X"), pal,
            x_scale=x_scale_num, n_ticks=n_tx, ticks_per_label=tpl, axis_indent_px=indent_px,
            grid_x_style=str(opts.get("grid_x_style") or "none"), font_scale=font_scale,
        )
    else:
        _draw_x_category_labels(
            cr, cats, [float(x) for x in xs_opt if x is not None], py0 + ph, slot_w, pal,
            label_mode=str(opts.get("label_mode") or "near"), font_scale=font_scale,
        )


def _render_area(
    cr: cairo.Context,
    px0: float,
    py0: float,
    pw: float,
    ph: float,
    dataset: Mapping[str, Any],
    opts: Mapping[str, Any],
    pal: Mapping[str, Any],
    hit_regions: list[dict[str, Any]],
    font_scale: float,
) -> None:
    cats = list(dataset.get("categories") or [])
    fulls = list(dataset.get("full_labels") or cats)
    stacked = str(opts.get("bar_mode") or "clustered") == "stacked" or str(opts.get("value_mode") or "") == "percent"
    src_series = list(dataset.get("stacked_series") or dataset.get("series") or [])[:4] if stacked else list(dataset.get("series") or [])[:3]
    if not cats or not src_series:
        return

    acc_mode = bool(opts.get("line_accumulate", False))
    pct_100 = str(opts.get("value_mode") or "") == "percent" or bool(opts.get("normalize_100", False))
    enhanced_3d = bool(opts.get("enhanced_3d", False))

    n = len(cats)
    # Apply abs(v) per GEM Graph p. 3-14 and PRESERVE None missing-data gaps (no None -> 0.0 coercion!)
    raw_rows: list[list[float | None]] = []
    for s in src_series:
        vals_opt: list[float | None] = [
            None if (i >= len(s["values"]) or s["values"][i] is None) else abs(float(s["values"][i]))
            for i in range(n)
        ]
        if acc_mode:
            run = 0.0
            acc_out: list[float | None] = []
            for v in vals_opt:
                if v is None:
                    acc_out.append(None)
                else:
                    run += v
                    acc_out.append(run)
            vals_opt = acc_out
        raw_rows.append(vals_opt)

    # Compute lower/upper envelopes preserving None gaps
    envelopes: list[tuple[str, list[float | None], list[float | None], list[float | None]]] = []
    if stacked:
        totals = [
            max(1e-9, sum(raw_rows[si][i] for si in range(len(raw_rows)) if raw_rows[si][i] is not None))
            for i in range(n)
        ]
        cum = [0.0] * n
        for si, s in enumerate(src_series):
            lo: list[float | None] = []
            hi: list[float | None] = []
            disp: list[float | None] = []
            for i in range(n):
                rv = raw_rows[si][i]
                if rv is None:
                    lo.append(None)
                    hi.append(None)
                    disp.append(None)
                else:
                    v = (100.0 * rv / totals[i]) if pct_100 else rv
                    lo.append(cum[i])
                    cum[i] += v
                    hi.append(cum[i])
                    disp.append(v)
            envelopes.append((str(s["name"]), lo, hi, disp))
        auto_ymax = 100.0 if pct_100 else _nice_max(max(cum, default=1.0) * 1.10)
        unit = "%" if pct_100 else ""
    else:
        max_v = max(
            (v for r in raw_rows for v in r if v is not None),
            default=1.0,
        )
        is_pct = (not acc_mode) and all(str(s.get("unit") or "") == "%" for s in src_series)
        auto_ymax = _nice_max(max_v * (1.08 if not is_pct else 1.0), is_pct=is_pct)
        unit = "%" if is_pct else ""
        for si, s in enumerate(src_series):
            lo = [None if raw_rows[si][i] is None else 0.0 for i in range(n)]
            envelopes.append((str(s["name"]), lo, raw_rows[si], raw_rows[si]))

    y_min, y_max, n_ticks = _resolve_y_bounds(0.0, auto_ymax, opts)
    y_span = max(1e-12, y_max - y_min)

    dx_3d = 10.0 if enhanced_3d else 0.0
    dy_3d = 8.0 if enhanced_3d else 0.0
    eff_w = pw - dx_3d
    eff_y0 = py0 + dy_3d
    eff_h = ph - dy_3d

    _draw_axes_and_grid(
        cr, px0, eff_y0, eff_w, eff_h, y_min, y_max, unit, pal,
        show_grid=bool(opts.get("show_grid", True)),
        grid_y_style=opts.get("grid_y_style"),
        x_cross_y=opts.get("x_cross_y"),
        n_ticks=n_ticks,
        font_scale=font_scale,
        ticks_per_label=max(1, int(opts.get("ticks_per_label") or 1)),
    )

    indent_px = _resolve_axis_indent_px(eff_w, opts, default_frac=0.0)
    span_x = max(1.0, eff_w - 2.0 * indent_px)
    xs = [px0 + (eff_w * 0.5 if n == 1 else (indent_px + span_x * i / float(n - 1))) for i in range(n)]
    slot_w = eff_w / max(1, n)

    def _y_area(v: float) -> float:
        clamped = max(y_min, min(y_max, v))
        return eff_y0 + eff_h - ((clamped - y_min) / y_span) * eff_h

    # Draw from top/back band down to front band, breaking polygons cleanly across None gaps!
    is_obs = bool(pal.get("is_obsidian")) and not bool(pal.get("is_litho"))
    order = list(range(len(envelopes))) if stacked else list(reversed(range(len(envelopes))))
    for si in order:
        sname, lo, hi, disp = envelopes[si]
        # Split into maximal contiguous non-None runs
        runs: list[list[int]] = []
        cur_run: list[int] = []
        for i in range(n):
            if hi[i] is None or lo[i] is None:
                if cur_run:
                    runs.append(cur_run)
                    cur_run = []
            else:
                cur_run.append(i)
        if cur_run:
            runs.append(cur_run)

        col = pal["series"][si % len(pal["series"])]
        for run in runs:
            top_pts = [(xs[i], _y_area(float(hi[i]))) for i in run]
            bot_pts = [(xs[i], _y_area(float(lo[i]))) for i in run]

            if enhanced_3d and len(run) >= 2:
                cr.move_to(*top_pts[0])
                for xk, yk in top_pts[1:]:
                    cr.line_to(xk, yk)
                for xk, yk in reversed(top_pts):
                    cr.line_to(xk + dx_3d, yk - dy_3d)
                cr.close_path()
                _set_series_fill(cr, pal, si, alpha=0.86, shade=1.15)
                cr.fill()
                cr.move_to(*top_pts[-1])
                cr.line_to(top_pts[-1][0] + dx_3d, top_pts[-1][1] - dy_3d)
                cr.line_to(bot_pts[-1][0] + dx_3d, bot_pts[-1][1] - dy_3d)
                cr.line_to(*bot_pts[-1])
                cr.close_path()
                _set_series_fill(cr, pal, si, alpha=0.90, shade=0.68)
                cr.fill()

            if is_obs and not enhanced_3d and len(run) >= 2:
                _draw_optical_area_band(cr, top_pts, bot_pts, si, stacked=stacked)
                if n <= 16:
                    for xk, yk in top_pts:
                        _draw_optical_node(cr, xk, yk, 3.6, si, si, halo=False)
            else:
                if len(run) == 1:
                    bw_single = min(24.0, max(8.0, slot_w * 0.35))
                    if is_obs:
                        _draw_optical_vbar(cr, top_pts[0][0] - bw_single * 0.5, top_pts[0][1], bw_single, max(2.0, bot_pts[0][1] - top_pts[0][1]), si, positive=True)
                    else:
                        cr.rectangle(top_pts[0][0] - bw_single * 0.5, top_pts[0][1], bw_single, max(1.0, bot_pts[0][1] - top_pts[0][1]))
                        _set_series_fill(cr, pal, si, alpha=0.78 if not pal["is_litho"] else 0.94)
                        cr.fill()
                else:
                    cr.move_to(*top_pts[0])
                    for xk, yk in top_pts[1:]:
                        cr.line_to(xk, yk)
                    for xk, yk in reversed(bot_pts):
                        cr.line_to(xk, yk)
                    cr.close_path()
                    _set_series_fill(cr, pal, si, alpha=0.78 if not pal["is_litho"] else 0.94)
                    cr.fill()

                # Crisp upper contour stroke strictly over contiguous run
                cr.set_source_rgb(*col)
                cr.set_line_width(1.8)
                if len(run) == 1:
                    _draw_marker(cr, top_pts[0][0], top_pts[0][1], 3.5, si, col, pal["plate"])
                else:
                    cr.move_to(*top_pts[0])
                    for xk, yk in top_pts[1:]:
                        cr.line_to(xk, yk)
                    cr.stroke()

            for idx_in_run, i in enumerate(run):
                xk, yk = top_pts[idx_in_run]
                hit_regions.append(
                    {
                        "kind": "point",
                        "cx": xk,
                        "cy": yk,
                        "r": 11.0,
                        "value": float(disp[i]),
                        "title": f"{fulls[i]} | {sname}",
                        "detail": f"{float(disp[i]):.1f}{unit} (band top {float(hi[i]):.1f}{unit})",
                    }
                )

    _draw_x_category_labels(cr, cats, xs, eff_y0 + eff_h, slot_w, pal, label_mode=str(opts.get("label_mode") or "near"), font_scale=font_scale)


def _render_scatter(
    cr: cairo.Context,
    px0: float,
    py0: float,
    pw: float,
    ph: float,
    dataset: Mapping[str, Any],
    opts: Mapping[str, Any],
    pal: Mapping[str, Any],
    hit_regions: list[dict[str, Any]],
    font_scale: float,
) -> None:
    pts = list(dataset.get("scatter_points") or [])
    if not pts:
        # Derive scatter points via x_axis_curve if specified
        raw_ser = list(dataset.get("series") or [])
        x_curve, y_sers = _extract_x_axis_curve(raw_ser, opts)
        if x_curve is not None and y_sers:
            cats_fb = list(dataset.get("categories") or [])
            fulls_fb = list(dataset.get("full_labels") or cats_fb)
            xv_list = x_curve.get("values") or []
            yv_list = y_sers[0].get("values") or []
            for i in range(min(len(xv_list), len(yv_list))):
                if xv_list[i] is not None and yv_list[i] is not None:
                    pts.append(
                        {
                            "x": float(xv_list[i]),
                            "y": float(yv_list[i]),
                            "label": cats_fb[i] if i < len(cats_fb) else f"P{i+1}",
                            "full_label": fulls_fb[i] if i < len(fulls_fb) else f"P{i+1}",
                            "family": "Point",
                            "n": 1,
                        }
                    )
    if not pts:
        _text(cr, "No paired (X, Y) metric points available in this lens.", px0 + pw * 0.5, py0 + ph * 0.5, size=11.5, color=pal["muted"], align="center")
        return

    x_scale = str(opts.get("x_scale") or "linear").strip().lower()
    y_scale = str(opts.get("y_scale") or "linear").strip().lower()
    if x_scale not in VALID_AXIS_SCALES:
        x_scale = "linear"
    if y_scale not in VALID_AXIS_SCALES:
        y_scale = "linear"
    tpl = max(1, int(opts.get("ticks_per_label") or 1))

    xr = dataset.get("scatter_x_range") or (min(float(p["x"]) for p in pts), max(float(p["x"]) for p in pts))
    yr = dataset.get("scatter_y_range") or (min(float(p["y"]) for p in pts), max(float(p["y"]) for p in pts))
    x_min, x_max = float(xr[0]), max(float(xr[0]) + 1e-6, float(xr[1]))
    y_min, y_max = float(yr[0]), max(float(yr[0]) + 1e-6, float(yr[1]))
    n_ticks_y = 4
    n_ticks_x = 4

    if x_scale in ("log_int", "log_dec"):
        pos_x = [float(p["x"]) for p in pts if float(p["x"]) > 0.0]
        x_log_info = generate_log_ticks(min(pos_x, default=1.0), max(pos_x, default=100.0), mode=x_scale, ticks_per_label=tpl)
        x_min, x_max = x_log_info["min"], x_log_info["max"]
        if not bool(opts.get("axis_auto", True)):
            if opts.get("x_min") is not None and float(opts["x_min"]) > 0.0:
                x_min = float(opts["x_min"])
            if opts.get("x_max") is not None and float(opts["x_max"]) > x_min:
                x_max = float(opts["x_max"])
    elif not bool(opts.get("axis_auto", True)):
        if opts.get("x_min") is not None:
            x_min = float(opts["x_min"])
        if opts.get("x_max") is not None and float(opts["x_max"]) > x_min:
            x_max = float(opts["x_max"])
        if opts.get("x_step") is not None and float(opts["x_step"]) > 0:
            n_ticks_x = max(2, min(12, int(round((x_max - x_min) / float(opts["x_step"])))))

    if y_scale in ("log_int", "log_dec"):
        pos_y = [float(p["y"]) for p in pts if float(p["y"]) > 0.0]
        y_min, y_max, _ = _resolve_log_y_bounds(pos_y, opts)
    else:
        y_min, y_max, n_ticks_y = _resolve_y_bounds(y_min, y_max, opts)

    x_unit = "%" if "%" in str(dataset.get("scatter_x_label") or "") else ""
    y_unit = "%" if "%" in str(dataset.get("scatter_y_label") or "") else ""

    _draw_axes_and_grid(
        cr, px0, py0, pw, ph, y_min, y_max, y_unit, pal,
        show_grid=bool(opts.get("show_grid", True)),
        grid_y_style=opts.get("grid_y_style"),
        x_cross_y=opts.get("x_cross_y"),
        n_ticks=n_ticks_y,
        font_scale=font_scale,
        y_scale=y_scale,
        ticks_per_label=tpl,
        draw_zero_baseline=True,
    )

    gx_style = str(opts.get("grid_x_style") or ("dashed" if bool(opts.get("show_grid", True)) else "none"))
    indent_px = _resolve_axis_indent_px(pw, opts, default_frac=0.0)
    eff_x0 = px0 + indent_px
    eff_pw = max(1.0, pw - 2.0 * indent_px)

    if x_scale in ("log_int", "log_dec"):
        _draw_numeric_x_axis(
            cr, px0, py0, pw, ph, x_min, x_max, str(dataset.get("scatter_x_label") or "X"), pal,
            x_scale=x_scale, n_ticks=n_ticks_x, ticks_per_label=tpl, axis_indent_px=indent_px,
            grid_x_style=gx_style, font_scale=font_scale,
        )
    else:
        x_span = max(1e-12, x_max - x_min)
        for k in range(n_ticks_x + 1):
            frac = k / float(n_ticks_x)
            xx = eff_x0 + frac * eff_pw
            xv = x_min + frac * x_span
            if k > 0 and _apply_grid_dash(cr, gx_style, bool(pal["is_litho"])):
                cr.save()
                cr.set_source_rgba(*pal["grid"], 0.45)
                cr.set_line_width(0.8)
                cr.move_to(xx, py0)
                cr.line_to(xx, py0 + ph)
                cr.stroke()
                cr.restore()
            _text(cr, format_dr_graph_tick(xv, x_span, x_unit), xx, py0 + ph + 14.0, size=9.4 * font_scale, color=pal["muted"], align="center", mono=True)
            if tpl > 1 and k < n_ticks_x:
                for sub in range(1, tpl):
                    sub_x = eff_x0 + ((k + sub / float(tpl)) / float(n_ticks_x)) * eff_pw
                    cr.set_source_rgba(*pal["ink"], 0.45)
                    cr.set_line_width(0.8)
                    cr.move_to(sub_x, py0 + ph)
                    cr.line_to(sub_x, py0 + ph + 2.5)
                    cr.stroke()
        _text(cr, str(dataset.get("scatter_x_label") or "X"), px0 + pw * 0.5, py0 + ph + 30.0, size=10.0 * font_scale, bold=True, color=pal["ink"], align="center")

    def _mx(v: float) -> float | None:
        if x_scale in ("log_int", "log_dec"):
            if v <= 0.0 or x_min <= 0.0 or x_max <= x_min:
                return None
            return project_log10_axis(v, x_min, x_max, eff_x0, eff_pw, invert=False)
        return eff_x0 + max(0.0, min(1.0, (v - x_min) / max(1e-12, x_max - x_min))) * eff_pw

    def _my(v: float) -> float | None:
        if y_scale in ("log_int", "log_dec"):
            if v <= 0.0 or y_min <= 0.0 or y_max <= y_min:
                return None
            return project_log10_axis(v, y_min, y_max, py0 + ph, ph, invert=True)
        return py0 + ph - max(0.0, min(1.0, (v - y_min) / max(1e-12, y_max - y_min))) * ph

    if opts.get("y_cross_x") is not None and x_min < float(opts["y_cross_x"]) < x_max:
        cx_v = _mx(float(opts["y_cross_x"]))
        if cx_v is not None:
            cr.save()
            cr.set_source_rgba(*pal["series"][0], 0.75)
            cr.set_line_width(1.3)
            cr.move_to(cx_v, py0)
            cr.line_to(cx_v, py0 + ph)
            cr.stroke()
            _text(cr, f"Y-cross={float(opts['y_cross_x']):.1f}{x_unit}", cx_v + 4.0, py0 + 24.0, size=8.4 * font_scale, color=pal["series"][0], mono=True)
            cr.restore()

    # Perfect calibration diagonal (y = x) + Phi_4=85% overconfidence danger quadrant
    is_obs = bool(pal.get("is_obsidian")) and not bool(pal.get("is_litho"))
    reserved_boxes: list[tuple[float, float, float, float]] = []
    if bool(dataset.get("scatter_diag", False)) and x_scale == "linear" and y_scale == "linear":
        cr.save()
        x85 = _mx(85.0)
        y85 = _my(85.0)
        if is_obs and x85 is not None and y85 is not None:
            # Subtle rose-tinted Overconfidence Zone (Phi_4 >= 85% and Accuracy < Phi_4)
            cr.new_path()
            cr.move_to(x85, y85)
            cr.line_to(px0 + pw, py0)
            cr.line_to(px0 + pw, py0 + ph)
            cr.line_to(x85, py0 + ph)
            cr.close_path()
            cr.set_source_rgba(*pal["series"][1], 0.065)
            cr.fill()
        cr.set_source_rgba(*pal["muted"], 0.55)
        cr.set_line_width(1.15)
        cr.set_dash([5.0, 4.0])
        p0x, p0y = _mx(x_min), _my(y_min)
        p1x, p1y = _mx(x_max), _my(y_max)
        if p0x is not None and p0y is not None and p1x is not None and p1y is not None:
            cr.move_to(p0x, p0y)
            cr.line_to(p1x, p1y)
            cr.stroke()
        diag_tx = (_mx(68.0) or px0)
        diag_ty = (_my(72.0) or py0)
        _text(cr, "Perfect Calibration (y=x)", diag_tx, diag_ty, size=8.6 * font_scale, color=pal["muted"], align="right")
        reserved_boxes.append((diag_tx - 132.0, diag_ty - 10.0, diag_tx + 4.0, diag_ty + 8.0))
        if x85 is not None:
            cr.set_source_rgba(*pal["series"][1], 0.62)
            cr.set_dash([3.0, 3.0])
            cr.move_to(x85, py0)
            cr.line_to(x85, py0 + ph)
            cr.stroke()
            phi_y = (py0 + 16.0) if is_obs else (py0 + ph - 6.0)
            _text(cr, "Phi_4=85%", x85 + 6.0 if (is_obs and x85 + 66.0 < px0 + pw) else x85 - 5.0, phi_y, size=8.5 * font_scale, bold=is_obs, color=pal["series"][1], align="left" if (is_obs and x85 + 66.0 < px0 + pw) else "right", mono=True)
            reserved_boxes.append((x85 - 66.0, phi_y - 10.0, x85 + 68.0, phi_y + 8.0))
        cr.restore()

    # Online OLS regression line + 95% Confidence Band + outlier-resistant Theil-Sen fit
    ols = dataset.get("scatter_ols") or {}
    if float(ols.get("n") or 0.0) >= 2.0 and x_scale == "linear" and y_scale == "linear":
        slope = float(ols.get("slope") or 0.0)
        intercept = float(ols.get("intercept") or 0.0)
        r2 = float(ols.get("r_squared") or 0.0)
        xs_vals = [float(p["x"]) for p in pts]
        ys_vals = [float(p["y"]) for p in pts]
        lo_x, hi_x = min(xs_vals), max(xs_vals)
        if hi_x - lo_x > 1e-4:
            # Compute exact OLS 95% CI ribbon + Theil-Sen median-slope robust line + Spearman rho
            ols_band_res = _ols_with_confidence_band(xs_vals, ys_vals) if len(pts) >= 3 else None
            ts_res = _theil_sen_regression(xs_vals, ys_vals) if len(pts) >= 3 else None
            rho_val = _spearman_rank_correlation(xs_vals, ys_vals) if len(pts) >= 3 else None

            sx0, sy0 = _mx(lo_x), _my(intercept + slope * lo_x)
            sx1, sy1 = _mx(hi_x), _my(intercept + slope * hi_x)
            if sx0 is not None and sy0 is not None and sx1 is not None and sy1 is not None:
                cr.save()
                cr.rectangle(px0, py0, pw, ph)
                cr.clip()
                # 1) Translucent 95% OLS confidence band (Wilke Ch. 16; damped gently when outliers inflate SE)
                if is_obs and ols_band_res and ols_band_res.get("band"):
                    y_span_sc = max(1e-6, y_max - y_min)
                    mean_hw = sum((bp["ci_hi"] - bp["ci_lo"]) * 0.5 for bp in ols_band_res["band"]) / max(1, len(ols_band_res["band"]))
                    # If outlier variance inflates 95% band beyond 32% of plot height, draw crisp +/- 1 SE band so points remain sharp
                    band_scale = (1.0 / max(1.0, ols_band_res.get("t_multiplier", 1.96))) if (mean_hw > 0.32 * y_span_sc) else 1.0
                    up_px: list[tuple[float, float]] = []
                    lo_px: list[tuple[float, float]] = []
                    for bp in ols_band_res["band"]:
                        bx = _mx(bp["x"])
                        hw = 0.5 * (bp["ci_hi"] - bp["ci_lo"]) * band_scale
                        by_hi = _my(bp["y_hat"] + hw)
                        by_lo = _my(bp["y_hat"] - hw)
                        if bx is not None and by_hi is not None and by_lo is not None:
                            up_px.append((bx, by_hi))
                            lo_px.append((bx, by_lo))
                    if len(up_px) >= 2:
                        _draw_optical_confidence_band(cr, up_px, lo_px, "blue", fill_alpha=0.11 if band_scale == 1.0 else 0.08)
                # 2) Outlier-resistant Theil-Sen robust dashed line when slope diverges meaningfully
                show_ts = bool(is_obs and ts_res and abs(ts_res["slope"] - slope) >= 0.08)
                if show_ts and ts_res is not None:
                    tx0, ty0 = _mx(lo_x), _my(ts_res["intercept"] + ts_res["slope"] * lo_x)
                    tx1, ty1 = _mx(hi_x), _my(ts_res["intercept"] + ts_res["slope"] * hi_x)
                    if tx0 is not None and ty0 is not None and tx1 is not None and ty1 is not None:
                        _draw_optical_robust_line(cr, tx0, ty0, tx1, ty1, tone="ok")
                # 3) Primary OLS line
                if is_obs:
                    cr.set_source_rgba(*pal["series"][0], 0.22)
                    cr.set_line_width(5.5)
                    cr.move_to(sx0, sy0)
                    cr.line_to(sx1, sy1)
                    cr.stroke()
                cr.set_source_rgba(*pal["series"][0], 0.90)
                cr.set_line_width(2.0 if is_obs else 1.8)
                cr.move_to(sx0, sy0)
                cr.line_to(sx1, sy1)
                cr.stroke()
                cr.restore()
                ols_txt = f"OLS: y={slope:.2f}x{intercept:+.1f}  R^2={r2:.2f}"
                if is_obs:
                    detail_txt = ""
                    if ts_res is not None and rho_val is not None:
                        detail_txt = f"Theil-Sen m={ts_res['slope']:.2f} · Spearman rho={rho_val:+.2f} · 95% CI band"
                    ox, oy, ow, oh = _draw_glass_callout_pill(
                        cr,
                        px0 + (148.0 if detail_txt else 120.0),
                        py0 + (24.0 if detail_txt else 18.0),
                        ols_txt,
                        detail_txt,
                        "blue",
                        font_scale=font_scale * 0.84,
                    )
                    reserved_boxes.append((ox - 4.0, oy - 4.0, ox + ow + 4.0, oy + oh + 4.0))
                else:
                    _text(
                        cr,
                        ols_txt,
                        px0 + 8.0,
                        py0 + 13.0,
                        size=9.4 * font_scale,
                        bold=True,
                        color=pal["series"][0],
                        mono=True,
                    )

    # Plot points first, then place non-overlapping point labels with subtle callout leaders
    fam_idx_map = {fam: i for i, fam in enumerate(MODEL_FAMILY_ORDER)}
    label_mode = str(opts.get("label_mode") or "near")
    label_items: list[dict[str, Any]] = []

    for i, pt in enumerate(pts):
        px = _mx(float(pt["x"]))
        py = _my(float(pt["y"]))
        if px is None or py is None:
            continue
        fam = str(pt.get("family") or "Other")
        s_idx = 1 if pt.get("overconfident") else (fam_idx_map.get(fam, i) % len(pal["series"]))
        col = pal["series"][s_idx % len(pal["series"])]
        rad = 6.4 if pt.get("overconfident") else 5.2
        if is_obs:
            _draw_optical_node(cr, px, py, rad, s_idx, "pink" if pt.get("overconfident") else s_idx, halo=bool(pt.get("overconfident") or len(pts) <= 24))
        else:
            _draw_marker(cr, px, py, rad, s_idx, col, pal["plate"])

        if label_mode == "near":
            lbl_txt = str(pt["label"])
            on_left = px > px0 + pw * 0.68
            near_bottom = py > py0 + ph - 14.0
            label_items.append(
                {
                    "px": px,
                    "py": py,
                    "lx": (px - 13.0) if on_left else (px + 11.0),
                    "ly": (py - 12.0) if near_bottom else py,
                    "align": "right" if on_left else "left",
                    "txt": lbl_txt,
                    "col": col if pt.get("overconfident") else pal["ink"],
                    "bold": bool(pt.get("overconfident")),
                }
            )

        hit_regions.append(
            {
                "kind": "point",
                "cx": px,
                "cy": py,
                "r": 12.0,
                "x": float(pt["x"]),
                "y": float(pt["y"]),
                "title": str(pt.get("full_label") or pt["label"]),
                "detail": f"X={float(pt['x']):.1f}{x_unit} | Y={float(pt['y']):.1f}{y_unit} (n={pt.get('n', 0)})"
                + (" [Overconfident Gap]" if pt.get("overconfident") else ""),
            }
        )

    if label_items:
        min_dy = 14.5 * font_scale
        label_items.sort(key=lambda d: (d["py"], d["px"]))
        placed: list[tuple[float, float, float, float]] = list(reserved_boxes)
        cr.select_font_face(_OPT_FONT_SANS, cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_NORMAL)
        cr.set_font_size(8.8 * font_scale)
        for it in label_items:
            tw = cr.text_extents(it["txt"]).width + 6.0
            for step_i in range(14):
                x0 = (it["lx"] - tw) if it["align"] == "right" else it["lx"]
                x1 = x0 + tw
                y0 = it["ly"] - min_dy * 0.5
                y1 = it["ly"] + min_dy * 0.5
                hit_box = None
                for bx0, by0, bx1, by1 in placed:
                    if x0 < bx1 and x1 > bx0 and y0 < by1 and y1 > by0:
                        hit_box = (bx0, by0, bx1, by1)
                        break
                if hit_box is None:
                    break
                # Move upward if near bottom border, otherwise push downward
                if it["ly"] > py0 + ph - 26.0:
                    it["ly"] = hit_box[1] - min_dy * 0.62
                else:
                    it["ly"] = hit_box[3] + min_dy * 0.62
            it["ly"] = max(py0 + 11.0, min(py0 + ph - 12.0, it["ly"]))
            x0 = (it["lx"] - tw) if it["align"] == "right" else it["lx"]
            placed.append((x0, it["ly"] - min_dy * 0.5, x0 + tw, it["ly"] + min_dy * 0.5))
            if math.hypot(it["lx"] - it["px"], it["ly"] - it["py"]) > 13.0:
                cr.set_source_rgba(*pal["muted"], 0.48)
                cr.set_line_width(0.8)
                cr.move_to(it["px"], it["py"])
                cr.line_to(it["lx"] + (2.0 if it["align"] == "right" else -2.0), it["ly"])
                cr.stroke()
            if is_obs:
                # Subtle frosted obsidian pill backing so regression lines never cut through point names
                bx_l = (it["lx"] - tw + 2.0) if it["align"] == "right" else (it["lx"] - 3.0)
                _optical_rrect(cr, bx_l, it["ly"] - 6.8 * font_scale, tw + 2.0, 13.6 * font_scale, 4.0)
                cr.set_source_rgba(_OBS_STAGE[0], _OBS_STAGE[1], _OBS_STAGE[2], 0.82)
                cr.fill()
            _text(cr, it["txt"], it["lx"], it["ly"], size=8.8 * font_scale, bold=it["bold"], color=it["col"], align=it["align"], valign="middle")


def _render_vbar(
    cr: cairo.Context,
    px0: float,
    py0: float,
    pw: float,
    ph: float,
    dataset: Mapping[str, Any],
    opts: Mapping[str, Any],
    pal: Mapping[str, Any],
    hit_regions: list[dict[str, Any]],
    font_scale: float,
) -> None:
    cats = list(dataset.get("categories") or [])
    fulls = list(dataset.get("full_labels") or cats)
    stacked = str(opts.get("bar_mode") or "clustered") == "stacked"
    src_series = list(dataset.get("stacked_series") or dataset.get("series") or [])[:3] if stacked else list(dataset.get("series") or [])[:2]
    if not cats or not src_series:
        return

    pct_mode = str(opts.get("value_mode") or "") == "percent"
    enhanced_3d = bool(opts.get("enhanced_3d", False))
    tpl = max(1, int(opts.get("ticks_per_label") or 1))
    n = len(cats)
    k = len(src_series)

    if stacked:
        # GEM Graph p. 3-14: stacked bars use abs(v)
        totals = [
            max(1e-9, sum(abs(float(s["values"][i])) for s in src_series if i < len(s["values"]) and s["values"][i] is not None))
            for i in range(n)
        ]
        auto_ymin = 0.0
        auto_ymax = 100.0 if pct_mode else _nice_max(max(totals, default=1.0) * 1.12)
        unit = "%" if pct_mode else ""
    else:
        present = [float(v) for s in src_series for v in s["values"][:n] if v is not None]
        min_v = min(present, default=0.0)
        max_v = max(present, default=1.0)
        is_pct = all(str(s.get("unit") or "") == "%" for s in src_series) and min_v >= 0.0
        auto_ymin = 0.0 if min_v >= 0.0 else -_nice_max(abs(min_v) * 1.10)
        ex_max = _opt_float(dataset.get("exact_max"))
        auto_ymax = ex_max if (ex_max is not None and ex_max > auto_ymin) else (0.0 if (max_v <= 0.0 and min_v < 0.0) else _nice_max(max(0.0, max_v) * (1.10 if not is_pct else 1.0), is_pct=is_pct))
        unit = "%" if is_pct else ""

    y_min, y_max, n_ticks = _resolve_y_bounds(auto_ymin, auto_ymax, opts)
    y_span = max(1e-12, y_max - y_min)

    # Optional right-side frosted-glass KPI rail (Obsidian Optical mode)
    kpi_rail = list(dataset.get("kpi_rail") or [])
    has_rail = bool(kpi_rail) and bool(pal.get("is_obsidian")) and pw >= 540.0
    rail_w = min(225.0, pw * 0.27) if has_rail else 0.0
    rail_gap = 18.0 if has_rail else 0.0
    plot_pw = max(120.0, pw - rail_w - rail_gap)

    dx3 = 6.0 if enhanced_3d else 0.0
    dy3 = 5.0 if enhanced_3d else 0.0
    headroom = 11.0 if enhanced_3d else (10.0 if pal.get("is_obsidian") else 4.0)
    eff_w = plot_pw - dx3
    eff_y0 = py0 + dy3 + headroom
    eff_h = max(40.0, ph - dy3 - headroom)

    _draw_axes_and_grid(
        cr, px0, eff_y0, eff_w, eff_h, y_min, y_max, unit, pal,
        show_grid=bool(opts.get("show_grid", True)),
        grid_y_style=opts.get("grid_y_style"),
        x_cross_y=opts.get("x_cross_y"),
        n_ticks=n_ticks,
        font_scale=font_scale,
        ticks_per_label=tpl,
        draw_zero_baseline=True,
    )

    def _y_of(v: float) -> float:
        clamped = max(y_min, min(y_max, v))
        return eff_y0 + eff_h - ((clamped - y_min) / y_span) * eff_h

    y_zero = _y_of(0.0)
    indent_px = _resolve_axis_indent_px(eff_w, opts, default_frac=0.0)
    inner_w = max(1.0, eff_w - 2.0 * indent_px)
    slot_w = inner_w / max(1, n)
    x_centers = [px0 + indent_px + (i + 0.5) * slot_w for i in range(n)]
    value_mode = str(opts.get("value_mode") or "actual")
    is_obs = bool(pal.get("is_obsidian")) and not bool(pal.get("is_litho"))

    for i in range(n):
        if stacked:
            bw = max(6.0, min(56.0, slot_w * 0.62))
            bx = x_centers[i] - bw * 0.5
            cum = 0.0
            for si, s in enumerate(src_series):
                if i >= len(s["values"]) or s["values"][i] is None:
                    continue
                raw_v = abs(float(s["values"][i]))
                v = (100.0 * raw_v / totals[i]) if pct_mode else raw_v
                if v <= 0.0:
                    continue
                y_bot = _y_of(cum)
                y_top = _y_of(cum + v)
                bh = max(1.0, abs(y_bot - y_top))
                by = min(y_top, y_bot)
                if enhanced_3d:
                    _draw_3d_box_bar(cr, bx, by, bw, bh, dx3, dy3, pal, si)
                elif is_obs:
                    _draw_optical_vbar(cr, bx, by, bw, bh, si, positive=True)
                else:
                    cr.rectangle(bx, by, bw, bh)
                    _set_series_fill(cr, pal, si, alpha=0.94)
                    cr.fill_preserve()
                    cr.set_source_rgba(*pal["ink"], 0.65 if pal["is_litho"] else 0.25)
                    cr.set_line_width(0.9)
                    cr.stroke()
                hit_regions.append(
                    {
                        "kind": "rect",
                        "rect": (bx, by, bw, bh),
                        "value": raw_v,
                        "y_min": y_min,
                        "y_max": y_max,
                        "title": f"{fulls[i]} | {s['name']}",
                        "detail": f"{raw_v:.0f} ({100.0 * raw_v / totals[i]:.1f}%)",
                    }
                )
                cum += v
            if value_mode != "hide" and cum > 0:
                top_y = _y_of(cum) - (dy3 + 4.0)
                lbl = f"{cum:.0f}%" if pct_mode else f"{cum:.0f}"
                _text(cr, lbl, x_centers[i], max(py0 + 10.0, top_y), size=8.6 * font_scale, color=pal["ink"], align="center", mono=True)
        else:
            group_w = min(74.0 if k == 1 else 68.0, slot_w * (0.58 if k == 1 else 0.74))
            gap = 4.0 if k > 1 else 0.0
            bw = max(5.0, (group_w - gap * (k - 1)) / max(1, k))
            gx0 = x_centers[i] - group_w * 0.5
            for si, s in enumerate(src_series):
                if i >= len(s["values"]) or s["values"][i] is None:
                    continue
                v = float(s["values"][i])
                y_val = _y_of(v)
                bx = gx0 + si * (bw + gap)
                by = min(y_zero, y_val)
                bh = max(1.0, abs(y_val - y_zero))
                b_tones = s.get("bar_tones")
                b_tone = b_tones[i] if (isinstance(b_tones, Sequence) and i < len(b_tones)) else si
                if enhanced_3d:
                    _draw_3d_box_bar(cr, bx, by, bw, bh, dx3, dy3, pal, si)
                elif is_obs:
                    _draw_optical_vbar(cr, bx, by, bw, bh, b_tone, positive=(v >= 0.0))
                else:
                    cr.rectangle(bx, by, bw, bh)
                    _set_series_fill(cr, pal, si, alpha=0.94)
                    cr.fill_preserve()
                    cr.set_source_rgba(*pal["ink"], 0.68 if pal["is_litho"] else 0.25)
                    cr.set_line_width(0.9)
                    cr.stroke()
                # Exact Wilson 95% CI whisker on bar (Wilke Ch. 16 uncertainty encoding)
                ci_lo_seq = s.get("ci_low")
                ci_hi_seq = s.get("ci_high")
                ci_detail = ""
                y_ci_top = by
                if (
                    is_obs
                    and not enhanced_3d
                    and isinstance(ci_lo_seq, Sequence)
                    and isinstance(ci_hi_seq, Sequence)
                    and i < len(ci_lo_seq)
                    and i < len(ci_hi_seq)
                    and ci_lo_seq[i] is not None
                    and ci_hi_seq[i] is not None
                ):
                    c_lo = float(ci_lo_seq[i])
                    c_hi = float(ci_hi_seq[i])
                    if c_hi > c_lo + 0.2:
                        y_clo = _y_of(c_lo)
                        y_chi = _y_of(c_hi)
                        y_ci_top = min(by, y_chi)
                        _draw_optical_ci_whisker(cr, bx + bw * 0.5, y_clo, y_chi, vertical=True, cap_half=min(6.0, bw * 0.24))
                        ci_detail = f" [95% CI {c_lo:.1f}-{c_hi:.1f}{s.get('unit', '')}]"

                if value_mode != "hide" and (k == 1 or si == 0 or slot_w >= 54.0):
                    vt = _fmt_val(v, str(s.get("unit") or ""), value_mode, total=max(1.0, abs(y_max)))
                    if is_obs and v >= 0.0 and bh >= 28.0 and bw >= 34.0 and not ci_detail:
                        _text(cr, vt, bx + bw * 0.5, by + 16.0, size=9.4 * font_scale, bold=True, color=(0.99, 0.995, 1.0), align="center", mono=True)
                    else:
                        lbl_y = max(py0 + 10.0, y_ci_top - dy3 - 6.0) if v >= 0.0 else min(eff_y0 + eff_h - 3.0, by + bh + 11.0)
                        _text(cr, vt, bx + bw * 0.5, lbl_y, size=8.8 * font_scale, bold=is_obs, color=pal["ink"], align="center", mono=True)
                hit_regions.append(
                    {
                        "kind": "rect",
                        "rect": (bx, by, bw, bh),
                        "value": v,
                        "y_zero": y_zero,
                        "y_min": y_min,
                        "y_max": y_max,
                        "title": f"{fulls[i]} | {s['name']}",
                        "detail": f"{v:.1f}{s.get('unit', '')}{ci_detail}",
                    }
                )

    # Optional Superlevel Threshold Horizon (e.g. Kloster tau = 0.12)
    th = dataset.get("threshold_horizon")
    if isinstance(th, Mapping) and th.get("value") is not None:
        tv = float(th["value"])
        if y_min < tv < y_max:
            ty = _y_of(tv)
            tone_h = str(th.get("tone") or "pink")
            th_col = _resolve_optical_tone(tone_h)["bright"]
            cr.save()
            cr.set_source_rgba(*th_col, 0.92)
            cr.set_line_width(1.8)
            cr.set_dash([6.0, 4.0])
            cr.move_to(px0, ty)
            cr.line_to(px0 + eff_w, ty)
            cr.stroke()
            cr.restore()
            th_lbl = str(th.get("label") or f"tau = {tv:.1f}{unit}")
            pill_cx = px0 + eff_w - min(eff_w * 0.30, 155.0)
            pill_cy = max(eff_y0 + 20.0, ty - 26.0)
            _draw_glass_callout_pill(cr, pill_cx, pill_cy, th_lbl, "", tone_h, font_scale=font_scale * 0.90)

    if has_rail:
        _draw_kpi_rail(cr, px0 + plot_pw + rail_gap, eff_y0, rail_w, eff_h, kpi_rail, font_scale=font_scale)

    _draw_x_category_labels(cr, cats, x_centers, eff_y0 + eff_h, slot_w, pal, label_mode=str(opts.get("label_mode") or "near"), font_scale=font_scale)


def _render_hbar(
    cr: cairo.Context,
    px0: float,
    py0: float,
    pw: float,
    ph: float,
    dataset: Mapping[str, Any],
    opts: Mapping[str, Any],
    pal: Mapping[str, Any],
    hit_regions: list[dict[str, Any]],
    font_scale: float,
) -> None:
    cats = list(dataset.get("categories") or [])
    fulls = list(dataset.get("full_labels") or cats)
    stacked = str(opts.get("bar_mode") or "clustered") == "stacked"
    src_series = list(dataset.get("stacked_series") or dataset.get("series") or [])[:3] if stacked else list(dataset.get("series") or [])[:2]
    if not cats or not src_series:
        return

    pct_mode = str(opts.get("value_mode") or "") == "percent"
    enhanced_3d = bool(opts.get("enhanced_3d", False))
    tpl = max(1, int(opts.get("ticks_per_label") or 1))
    n = len(cats)
    k = len(src_series)

    # Compute generous left margin for full model names (+ optional row sublabels)
    row_sublabels = list(dataset.get("row_sublabels") or [])
    fs = 10.4 * font_scale
    cr.select_font_face(_OPT_FONT_SANS, cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
    cr.set_font_size(fs)
    max_lbl = max((cr.text_extents(c).width for c in cats), default=60.0)
    if row_sublabels:
        cr.select_font_face(_OPT_FONT_MONO, cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_NORMAL)
        cr.set_font_size(8.4 * font_scale)
        max_lbl = max(max_lbl, max((cr.text_extents(str(s)).width for s in row_sublabels), default=60.0))
    lbl_w = min(pw * 0.34, max(92.0, max_lbl + 18.0))
    bx0 = px0 + lbl_w
    bw_avail = max(80.0, pw - lbl_w - 64.0)

    if stacked:
        # GEM Graph p. 3-14: stacked bars use abs(v)
        totals = [
            max(1e-9, sum(abs(float(s["values"][i])) for s in src_series if i < len(s["values"]) and s["values"][i] is not None))
            for i in range(n)
        ]
        auto_xmin = 0.0
        auto_xmax = 100.0 if pct_mode else _nice_max(max(totals, default=1.0) * 1.12)
        unit = "%" if pct_mode else ""
    else:
        present = [float(v) for s in src_series for v in s["values"][:n] if v is not None]
        min_v = min(present, default=0.0)
        max_v = max(present, default=1.0)
        is_pct = all(str(s.get("unit") or "") == "%" for s in src_series) and min_v >= 0.0
        auto_xmin = 0.0 if min_v >= 0.0 else -_nice_max(abs(min_v) * 1.10)
        ex_max = _opt_float(dataset.get("exact_max"))
        auto_xmax = ex_max if (ex_max is not None and ex_max > auto_xmin) else (0.0 if (max_v <= 0.0 and min_v < 0.0) else _nice_max(max(0.0, max_v) * (1.10 if not is_pct else 1.0), is_pct=is_pct))
        unit = "%" if is_pct else ""

    # Wire _resolve_y_bounds (value-axis bounds) into _render_hbar!
    x_min, x_max, n_ticks = _resolve_y_bounds(auto_xmin, auto_xmax, opts)
    if not bool(opts.get("axis_auto", True)) and opts.get("y_min") is None and opts.get("y_max") is None:
        if opts.get("x_min") is not None:
            x_min = float(opts["x_min"])
        if opts.get("x_max") is not None and float(opts["x_max"]) > x_min:
            x_max = float(opts["x_max"])
    x_span = max(1e-12, x_max - x_min)

    def _x_of(v: float) -> float:
        clamped = max(x_min, min(x_max, v))
        return bx0 + ((clamped - x_min) / x_span) * bw_avail

    # Vertical gridlines & bottom value axis (with DR Graph <5 decimal rule & minor ticks)
    for t_i in range(n_ticks + 1):
        frac = t_i / float(n_ticks)
        xx = bx0 + frac * bw_avail
        val = x_min + frac * x_span
        if bool(opts.get("show_grid", True)) and t_i > 0:
            cr.save()
            cr.set_source_rgba(*pal["grid"], 0.55)
            cr.set_line_width(0.8)
            cr.set_dash([2.5, 3.0])
            cr.move_to(xx, py0)
            cr.line_to(xx, py0 + ph)
            cr.stroke()
            cr.restore()
        _text(cr, format_dr_graph_tick(val, x_span, unit), xx, py0 + ph + 14.0, size=9.2 * font_scale, color=pal["muted"], align="center", mono=True)
        if tpl > 1 and t_i < n_ticks:
            for sub in range(1, tpl):
                sub_x = bx0 + ((t_i + sub / float(tpl)) / float(n_ticks)) * bw_avail
                cr.set_source_rgba(*pal["ink"], 0.45)
                cr.set_line_width(0.8)
                cr.move_to(sub_x, py0 + ph)
                cr.line_to(sub_x, py0 + ph + 2.5)
                cr.stroke()

    cr.set_source_rgba(*pal["ink"], 0.80)
    cr.set_line_width(1.2)
    cr.move_to(bx0, py0)
    cr.line_to(bx0, py0 + ph)
    cr.line_to(bx0 + bw_avail, py0 + ph)
    cr.stroke()

    x_zero = _x_of(0.0)
    if x_min < 0.0 < x_max:
        cr.save()
        cr.set_source_rgba(*pal["ink"], 0.90)
        cr.set_line_width(1.35)
        cr.move_to(x_zero, py0)
        cr.line_to(x_zero, py0 + ph)
        cr.stroke()
        cr.restore()

    row_h = ph / max(1, n)
    value_mode = str(opts.get("value_mode") or "actual")
    label_mode = str(opts.get("label_mode") or "near")
    is_obs = bool(pal.get("is_obsidian")) and not bool(pal.get("is_litho"))

    # Optional vertical Reference Gate line (e.g. 0.95 SAFE RETENTION GATE)
    ref_gate = dataset.get("reference_gate")
    if isinstance(ref_gate, Mapping) and ref_gate.get("value") is not None:
        gv = float(ref_gate["value"])
        if x_min < gv < x_max:
            gx = _x_of(gv)
            g_col = _resolve_optical_tone(str(ref_gate.get("tone") or "blue"))["bright"]
            cr.save()
            cr.set_source_rgba(*g_col, 0.72)
            cr.set_line_width(1.3)
            cr.set_dash([4.0, 3.0])
            cr.move_to(gx, py0)
            cr.line_to(gx, py0 + ph)
            cr.stroke()
            cr.restore()
            _text(cr, str(ref_gate.get("label") or f"{gv:.2f}"), gx, py0 - 6.0, size=8.6 * font_scale, bold=True, color=g_col, align="center", mono=True)

    row_centers: list[float] = []
    for i in range(n):
        ry = py0 + i * row_h
        rcy = ry + row_h * 0.5
        row_centers.append(rcy)
        if label_mode != "hide":
            fitted = _fit_text(cr, cats[i], lbl_w - 14.0, fs)
            sub_txt = str(row_sublabels[i]) if i < len(row_sublabels) else ""
            if sub_txt and row_h >= 34.0:
                _text(cr, fitted, bx0 - 12.0, rcy - 6.5 * font_scale, size=fs, bold=True, color=pal["ink"], align="right", valign="middle")
                _text(cr, _fit_text(cr, sub_txt, lbl_w - 14.0, 8.2 * font_scale), bx0 - 12.0, rcy + 8.0 * font_scale, size=8.2 * font_scale, color=pal["muted"], align="right", valign="middle", mono=True)
            else:
                _text(cr, fitted, bx0 - 10.0, rcy, size=fs, bold=is_obs, color=pal["ink"], align="right", valign="middle")

        if stacked:
            bh = max(6.0, min(28.0, row_h * 0.60))
            by = rcy - bh * 0.5
            cum = 0.0
            for si, s in enumerate(src_series):
                if i >= len(s["values"]) or s["values"][i] is None:
                    continue
                raw_v = abs(float(s["values"][i]))
                v = (100.0 * raw_v / totals[i]) if pct_mode else raw_v
                if v <= 0.0:
                    continue
                sx = _x_of(cum)
                ex = _x_of(cum + v)
                seg_w = max(1.0, abs(ex - sx))
                if enhanced_3d:
                    _draw_3d_box_bar(cr, min(sx, ex), by, seg_w, bh, 4.0, 3.5, pal, si)
                elif is_obs:
                    _draw_optical_hbar(cr, min(sx, ex), by, seg_w, bh, si, positive=True)
                else:
                    cr.rectangle(min(sx, ex), by, seg_w, bh)
                    _set_series_fill(cr, pal, si, alpha=0.94)
                    cr.fill_preserve()
                    cr.set_source_rgba(*pal["ink"], 0.60 if pal["is_litho"] else 0.25)
                    cr.set_line_width(0.85)
                    cr.stroke()
                hit_regions.append(
                    {
                        "kind": "rect",
                        "rect": (min(sx, ex), by, seg_w, bh),
                        "value": raw_v,
                        "x_min": x_min,
                        "x_max": x_max,
                        "title": f"{fulls[i]} | {s['name']}",
                        "detail": f"{raw_v:.0f} ({100.0 * raw_v / totals[i]:.1f}%)",
                    }
                )
                cum += v
            if value_mode != "hide" and cum > 0:
                ex = _x_of(cum) + 7.0
                _text(cr, f"{cum:.0f}{unit}", ex, rcy, size=8.8 * font_scale, color=pal["ink"], valign="middle", mono=True)
        else:
            group_h = min(34.0 if k == 1 else 32.0, row_h * (0.58 if k == 1 else 0.72))
            gap = 3.0 if k > 1 else 0.0
            bh = max(5.0, (group_h - gap * (k - 1)) / max(1, k))
            gy0 = rcy - group_h * 0.5
            for si, s in enumerate(src_series):
                if i >= len(s["values"]) or s["values"][i] is None:
                    continue
                v = float(s["values"][i])
                x_val = _x_of(v)
                bar_x = min(x_zero, x_val)
                bar_w = max(1.0, abs(x_val - x_zero))
                by = gy0 + si * (bh + gap)
                b_tones = s.get("bar_tones")
                b_tone = b_tones[i] if (isinstance(b_tones, Sequence) and i < len(b_tones)) else si
                if enhanced_3d:
                    _draw_3d_box_bar(cr, bar_x, by, bar_w, bh, 4.5, 3.5, pal, si)
                elif is_obs:
                    use_track = (k == 1 and x_min >= 0.0)
                    _draw_optical_hbar(
                        cr, bar_x, by, bar_w, bh, b_tone,
                        positive=(v >= 0.0),
                        track_x=(bx0 if use_track else None),
                        track_w=(bw_avail if use_track else None),
                    )
                else:
                    cr.rectangle(bar_x, by, bar_w, bh)
                    _set_series_fill(cr, pal, si, alpha=0.94)
                    cr.fill_preserve()
                    cr.set_source_rgba(*pal["ink"], 0.65 if pal["is_litho"] else 0.25)
                    cr.set_line_width(0.85)
                    cr.stroke()
                # Exact horizontal Wilson 95% CI whisker when present
                ci_lo_seq = s.get("ci_low")
                ci_hi_seq = s.get("ci_high")
                ci_detail = ""
                x_ci_right = bar_x + bar_w
                if (
                    is_obs
                    and not enhanced_3d
                    and isinstance(ci_lo_seq, Sequence)
                    and isinstance(ci_hi_seq, Sequence)
                    and i < len(ci_lo_seq)
                    and i < len(ci_hi_seq)
                    and ci_lo_seq[i] is not None
                    and ci_hi_seq[i] is not None
                ):
                    c_lo = float(ci_lo_seq[i])
                    c_hi = float(ci_hi_seq[i])
                    if c_hi > c_lo + 0.2:
                        x_clo = _x_of(c_lo)
                        x_chi = _x_of(c_hi)
                        x_ci_right = max(x_ci_right, x_chi)
                        _draw_optical_ci_whisker(cr, by + bh * 0.5, x_clo, x_chi, vertical=False, cap_half=min(5.0, bh * 0.34))
                        ci_detail = f" [95% CI {c_lo:.1f}-{c_hi:.1f}{s.get('unit', '')}]"

                if value_mode != "hide" and (k == 1 or si == 0 or row_h >= 34.0):
                    v_fmt = s.get("value_fmt")
                    if v_fmt and value_mode == "actual":
                        vt = f"{v:{v_fmt}}{s.get('unit', '')}"
                    else:
                        vt = _fmt_val(v, str(s.get("unit") or ""), value_mode, total=max(1.0, abs(x_max)))
                    val_col = _resolve_optical_tone(b_tone)["text"] if (is_obs and isinstance(b_tones, Sequence)) else pal["ink"]
                    if v >= 0.0:
                        val_x = (bx0 + bw_avail + 10.0) if (is_obs and k == 1 and x_min >= 0.0) else (x_ci_right + 7.0)
                        _text(cr, vt, val_x, by + bh * 0.5, size=9.6 * font_scale, bold=is_obs, color=val_col, valign="middle", mono=True)
                    else:
                        _text(cr, vt, max(bx0 + 2.0, bar_x - 4.0), by + bh * 0.5, size=8.6 * font_scale, color=pal["ink"], align="right", valign="middle", mono=True)
                hit_regions.append(
                    {
                        "kind": "rect",
                        "rect": (bar_x, by, bar_w, bh),
                        "value": v,
                        "x_zero": x_zero,
                        "x_min": x_min,
                        "x_max": x_max,
                        "title": f"{fulls[i]} | {s['name']}",
                        "detail": (f"{v:.3f}{s.get('unit', '')}" if s.get("value_fmt") else f"{v:.1f}{s.get('unit', '')}") + ci_detail,
                    }
                )

    # Optional frosted-glass cliff callout badge (e.g. Counterexample F14 Q4_0 cliff or McNemar lead pair)
    cpill = dataset.get("callout_pill")
    if isinstance(cpill, Mapping) and is_obs and row_centers:
        r_idx = min(len(row_centers) - 1, max(0, int(cpill.get("row_idx", len(row_centers) - 1))))
        cp_tone = str(cpill.get("tone") or "pink")
        x_frac = float(cpill.get("x_frac", 0.56))
        cp_cx = bx0 + bw_avail * max(0.20, min(0.84, x_frac))
        cp_cy = row_centers[r_idx]
        _draw_glass_callout_pill(
            cr,
            cp_cx,
            cp_cy,
            str(cpill.get("title") or ""),
            str(cpill.get("detail") or ""),
            cp_tone,
            font_scale=font_scale * 0.94,
        )


def _render_line_bar(
    cr: cairo.Context,
    px0: float,
    py0: float,
    pw: float,
    ph: float,
    dataset: Mapping[str, Any],
    opts: Mapping[str, Any],
    pal: Mapping[str, Any],
    hit_regions: list[dict[str, Any]],
    font_scale: float,
) -> None:
    """GEM Graph p. 4-21 Combo Chart: `series[:-1]` as bar series + rightmost `series[-1]` as line.

    Preserves signed negative values below a drawn zero baseline and `None` missing-data gaps!
    """
    cats = list(dataset.get("categories") or [])
    fulls = list(dataset.get("full_labels") or cats)
    series_list = list(dataset.get("series") or [])
    if not cats or not series_list:
        return

    n = len(cats)
    role_bars = [s for s in series_list if s.get("role") == "bar"]
    role_lines = [s for s in series_list if s.get("role") == "line"]
    if role_bars and role_lines:
        bar_series_list = role_bars
        line_s = role_lines[0]
        line_name = str(line_s["name"])
        line_vals = [
            None if (i >= len(line_s["values"]) or line_s["values"][i] is None) else float(line_s["values"][i])
            for i in range(n)
        ]
        line_unit = str(line_s.get("unit") or "")
    elif len(series_list) >= 2:
        bar_series_list = series_list[:-1]
        line_s = series_list[-1]
        line_name = str(line_s["name"])
        line_vals = [
            None if (i >= len(line_s["values"]) or line_s["values"][i] is None) else float(line_s["values"][i])
            for i in range(n)
        ]
        line_unit = str(line_s.get("unit") or "")
    else:
        bar_series_list = [series_list[0]]
        present_b0 = [float(v) for v in series_list[0]["values"][:n] if v is not None]
        mean_v = sum(present_b0) / max(1, len(present_b0))
        line_name = "Cohort Mean"
        line_vals = [round(mean_v, 1)] * n
        line_unit = str(series_list[0].get("unit") or "")

    bar_vals_list: list[list[float | None]] = [
        [
            None if (i >= len(bs["values"]) or bs["values"][i] is None) else float(bs["values"][i])
            for i in range(n)
        ]
        for bs in bar_series_list
    ]
    bar_unit = str(bar_series_list[0].get("unit") or "")

    enhanced_3d = bool(opts.get("enhanced_3d", False))
    is_obs_lb = bool(pal.get("is_obsidian")) and not bool(pal.get("is_litho"))
    kpi_rail = list(dataset.get("kpi_rail") or [])
    has_rail = bool(kpi_rail) and is_obs_lb and pw >= 560.0
    rail_w = min(225.0, pw * 0.27) if has_rail else 0.0
    rail_gap = 18.0 if has_rail else 0.0
    plot_pw = max(140.0, pw - rail_w - rail_gap)

    dx3 = 6.0 if enhanced_3d else 0.0
    dy3 = 5.0 if enhanced_3d else 0.0
    lb_headroom = 14.0 if is_obs_lb else 0.0
    same_scale = all(str(bs.get("unit") or "") == line_unit for bs in bar_series_list)
    eff_w = plot_pw - dx3 - (34.0 if not same_scale else 0.0)
    eff_y0 = py0 + dy3 + lb_headroom
    eff_h = max(40.0, ph - dy3 - lb_headroom)

    all_bar_present = [v for vals in bar_vals_list for v in vals if v is not None]
    line_present = [v for v in line_vals if v is not None]
    left_pool = all_bar_present + (line_present if same_scale else [])
    min_l = min(left_pool, default=0.0)
    max_l = max(left_pool, default=1.0)
    is_pct_l = (bar_unit == "%") and min_l >= 0.0
    auto_ymin_l = 0.0 if min_l >= 0.0 else -_nice_max(abs(min_l) * 1.12)
    auto_ymax_l = 0.0 if (max_l <= 0.0 and min_l < 0.0) else _nice_max(max(0.0, max_l) * (1.0 if is_pct_l else 1.12), is_pct=is_pct_l)
    y_min_l, y_max_l, n_ticks_l = _resolve_y_bounds(auto_ymin_l, auto_ymax_l, opts)
    y_span_l = max(1e-12, y_max_l - y_min_l)

    if same_scale:
        y_min_r, y_max_r = y_min_l, y_max_l
    else:
        min_r = min(line_present, default=0.0)
        max_r = max(line_present, default=1.0)
        is_pct_r = (line_unit == "%") and min_r >= 0.0
        y_min_r = 0.0 if min_r >= 0.0 else -_nice_max(abs(min_r) * 1.12)
        y_max_r = 0.0 if (max_r <= 0.0 and min_r < 0.0) else _nice_max(max(0.0, max_r) * (1.0 if is_pct_r else 1.12), is_pct=is_pct_r)
    y_span_r = max(1e-12, y_max_r - y_min_r)

    _draw_axes_and_grid(
        cr, px0, eff_y0, eff_w, eff_h, y_min_l, y_max_l, bar_unit, pal,
        show_grid=bool(opts.get("show_grid", True)),
        grid_y_style=opts.get("grid_y_style"),
        x_cross_y=opts.get("x_cross_y"),
        n_ticks=n_ticks_l,
        font_scale=font_scale,
        ticks_per_label=max(1, int(opts.get("ticks_per_label") or 1)),
        draw_zero_baseline=True,
    )

    line_col_idx = len(bar_series_list)
    lcol = pal["series"][line_col_idx % len(pal["series"])]

    # Right secondary Y axis when scales differ (e.g., Count bars + Share % line)
    if not same_scale:
        rx = px0 + eff_w
        cr.set_source_rgba(*lcol, 0.72)
        cr.set_line_width(1.1)
        cr.move_to(rx, eff_y0)
        cr.line_to(rx, eff_y0 + eff_h)
        cr.stroke()
        for k in range(5):
            yy = eff_y0 + eff_h - (k / 4.0) * eff_h
            rv = y_min_r + (k / 4.0) * y_span_r
            _text(cr, format_dr_graph_tick(rv, y_span_r, line_unit), rx + 6.0, yy, size=9.0 * font_scale, color=lcol, valign="middle", mono=True)

    def _yl(v: float) -> float:
        clamped = max(y_min_l, min(y_max_l, v))
        return eff_y0 + eff_h - ((clamped - y_min_l) / y_span_l) * eff_h

    def _yr(v: float) -> float:
        clamped = max(y_min_r, min(y_max_r, v))
        return eff_y0 + eff_h - ((clamped - y_min_r) / y_span_r) * eff_h

    y_zero_l = _yl(0.0)
    k_bars = len(bar_series_list)
    slot_w = eff_w / max(1, n)
    x_centers = [px0 + (i + 0.5) * slot_w for i in range(n)]
    group_w = min(64.0, slot_w * (0.58 if k_bars == 1 else 0.76))
    gap = 2.5 if k_bars > 1 else 0.0
    bw = max(5.0, (group_w - gap * (k_bars - 1)) / max(1, k_bars))
    value_mode = str(opts.get("value_mode") or "actual")

    # Clustered bar series preserving None gaps and signed negatives (Obsidian Optical bars)
    is_obs = bool(pal.get("is_obsidian")) and not bool(pal.get("is_litho"))
    worst_gap_info: tuple[float, float, float, float] | None = None
    for i in range(n):
        gx0 = x_centers[i] - group_w * 0.5
        lv = line_vals[i]
        for b_idx, (bs, bvals) in enumerate(zip(bar_series_list, bar_vals_list)):
            v = bvals[i]
            if v is None:
                continue
            y_val = _yl(v)
            bx = gx0 + b_idx * (bw + gap)
            by = min(y_zero_l, y_val)
            bh = max(1.0, abs(y_val - y_zero_l))
            is_overconf_gap = (k_bars == 1 and b_idx == 0 and lv is not None and same_scale and bar_unit == "%" and (lv - v) >= 12.0)
            if enhanced_3d:
                _draw_3d_box_bar(cr, bx, by, bw, bh, dx3, dy3, pal, b_idx)
            elif is_obs:
                _draw_optical_vbar(cr, bx, by, bw, bh, "pink" if is_overconf_gap else b_idx, positive=(v >= 0.0))
            else:
                cr.rectangle(bx, by, bw, bh)
                _set_series_fill(cr, pal, b_idx, alpha=0.88)
                cr.fill_preserve()
                cr.set_source_rgba(*pal["ink"], 0.68 if pal["is_litho"] else 0.28)
                cr.set_line_width(0.95)
                cr.stroke()

            # Overconfident-error gap curtain + dashed stem matching nuclide-research.com PTQ Cliff visual
            if k_bars == 1 and b_idx == 0 and lv is not None and same_scale and bar_unit == "%" and (lv - v) >= 8.0:
                ly = _yr(lv)
                if is_obs and is_overconf_gap and (by - ly) > 14.0:
                    cr.save()
                    _optical_rrect(cr, bx - 6.0, ly, bw + 12.0, by - ly, 8.0)
                    cr.set_source_rgba(*lcol, 0.11)
                    cr.fill_preserve()
                    cr.set_source_rgba(*lcol, 0.48)
                    cr.set_line_width(1.1)
                    cr.set_dash([4.0, 3.0])
                    cr.stroke()
                    cr.restore()
                    if worst_gap_info is None or (lv - v) > worst_gap_info[3]:
                        worst_gap_info = (x_centers[i], ly, by, lv - v)
                cr.save()
                cr.set_source_rgba(*lcol, 0.85)
                cr.set_line_width(1.6)
                cr.set_dash([3.0, 2.5])
                cr.move_to(x_centers[i], by)
                cr.line_to(x_centers[i], ly)
                cr.stroke()
                cr.restore()

            # Exact Wilson 95% CI whisker on primary bar series (Wilke Ch. 16)
            ci_lo_seq = bs.get("ci_low")
            ci_hi_seq = bs.get("ci_high")
            ci_detail = ""
            y_ci_top = by
            y_ci_bot = by
            if (
                is_obs
                and not enhanced_3d
                and b_idx == 0
                and isinstance(ci_lo_seq, Sequence)
                and isinstance(ci_hi_seq, Sequence)
                and i < len(ci_lo_seq)
                and i < len(ci_hi_seq)
                and ci_lo_seq[i] is not None
                and ci_hi_seq[i] is not None
            ):
                c_lo = float(ci_lo_seq[i])
                c_hi = float(ci_hi_seq[i])
                if c_hi > c_lo + 0.2:
                    y_clo = _yl(c_lo)
                    y_chi = _yl(c_hi)
                    y_ci_top = min(by, y_chi)
                    y_ci_bot = max(by, y_clo)
                    _draw_optical_ci_whisker(cr, bx + bw * 0.5, y_clo, y_chi, vertical=True, cap_half=min(5.5, bw * 0.22))
                    ci_detail = f" [95% CI {c_lo:.1f}-{c_hi:.1f}{bs.get('unit', '')}]"

            if value_mode != "hide" and (k_bars == 1 or b_idx == 0):
                b_tot = max(1.0, sum(abs(x) for x in bvals if x is not None))
                vt = _fmt_val(v, str(bs.get("unit") or ""), value_mode, total=b_tot)
                if v >= 0.0 and bh >= 24.0 and not pal["is_litho"] and k_bars == 1:
                    # Place bar label cleanly inside lower bar body when CI whisker spans bar top
                    ly_near = (_yr(lv) if (lv is not None and same_scale) else -1e9)
                    if ci_detail and (y_zero_l - y_ci_bot) >= 20.0:
                        in_bar_y = min(y_zero_l - 8.0, y_ci_bot + 14.5)
                    elif ci_detail and bh >= 26.0:
                        in_bar_y = y_zero_l - 8.0
                    elif by - 4.0 <= ly_near <= by + 28.0 and bh >= 48.0:
                        in_bar_y = max(by + 16.0, ly_near + 17.5)
                    else:
                        in_bar_y = by + 16.0
                    _text(cr, vt, bx + bw * 0.5, in_bar_y, size=9.2 * font_scale, bold=True, color=(0.985, 0.992, 1.0), align="center", mono=True)
                else:
                    lbl_y = max(py0 + 10.0, y_ci_top - dy3 - 5.0) if v >= 0.0 else min(eff_y0 + eff_h - 3.0, by + bh + 11.0)
                    _text(cr, vt, bx + bw * 0.5, lbl_y, size=8.4 * font_scale, color=pal["ink"], align="center", mono=True)

            lv_detail = f"{lv:.1f}{line_unit}" if lv is not None else "missing"
            hit_regions.append(
                {
                    "kind": "rect",
                    "role": "bar",
                    "series_name": str(bs["name"]),
                    "series_idx": b_idx,
                    "rect": (bx, by, bw, bh),
                    "value": v,
                    "y_zero": y_zero_l,
                    "title": f"{fulls[i]}",
                    "detail": f"{bs['name']}: {v:.1f}{bs.get('unit', '')}{ci_detail} | {line_name}: {lv_detail}"
                    + (f" | Gap: {lv - v:+.1f}%" if (lv is not None and same_scale and bar_unit == "%") else ""),
                }
            )

    # Overlaid polyline cleanly breaking across None gaps (with optical glow aura)
    lpts_opt: list[tuple[float, float] | None] = [
        None if line_vals[i] is None else (x_centers[i], _yr(float(line_vals[i])))
        for i in range(n)
    ]
    cr.save()
    if is_obs:
        cr.set_source_rgba(*lcol, 0.22)
        cr.set_line_width(6.2)
        pen_down = False
        for pt in lpts_opt:
            if pt is None:
                pen_down = False
                continue
            if not pen_down:
                cr.move_to(pt[0], pt[1])
                pen_down = True
            else:
                cr.line_to(pt[0], pt[1])
        cr.stroke()
    cr.set_source_rgb(*lcol)
    cr.set_line_width(2.7 if is_obs else 2.4)
    pen_down = False
    for pt in lpts_opt:
        if pt is None:
            pen_down = False
            continue
        if not pen_down:
            cr.move_to(pt[0], pt[1])
            pen_down = True
        else:
            cr.line_to(pt[0], pt[1])
    cr.stroke()
    cr.restore()

    for i, pt in enumerate(lpts_opt):
        if pt is None or line_vals[i] is None:
            continue
        xk, yk = pt
        lv = float(line_vals[i])
        _draw_marker(cr, xk, yk, 5.0 if is_obs else 4.6, line_col_idx, lcol, pal["plate"])
        b0_v = bar_vals_list[0][i] if bar_vals_list else None
        if value_mode != "hide" and same_scale and (is_obs or (b0_v is not None and (lv - b0_v) >= 10.0)):
            b0_top = _yl(b0_v) if (b0_v is not None and b0_v >= 0.0) else yk
            # Avoid colliding with Wilson 95% CI upper whisker cap on bar series 0!
            ci_hi_seq0 = bar_series_list[0].get("ci_high") if bar_series_list else None
            ci_lo_seq0 = bar_series_list[0].get("ci_low") if bar_series_list else None
            whisker_top = b0_top
            has_whisker_near = False
            if (
                is_obs
                and isinstance(ci_hi_seq0, Sequence)
                and i < len(ci_hi_seq0)
                and ci_hi_seq0[i] is not None
            ):
                y_chi0 = _yl(float(ci_hi_seq0[i]))
                y_clo0 = _yl(float(ci_lo_seq0[i])) if (isinstance(ci_lo_seq0, Sequence) and i < len(ci_lo_seq0) and ci_lo_seq0[i] is not None) else b0_top
                whisker_top = min(b0_top, y_chi0)
                has_whisker_near = (y_chi0 - 14.0 <= yk <= y_clo0 + 4.0)
            if has_whisker_near:
                lbl_y = max(eff_y0 - 6.5, min(yk, whisker_top) - 9.0)
            elif is_obs and b0_v is not None and abs(lv - b0_v) <= 14.0:
                lbl_y = min(yk, b0_top) - 9.0
            else:
                lbl_y = max(eff_y0 - 6.0, yk - 10.5)
            _text(cr, f"{lv:.1f}{line_unit}" if is_obs else f"{lv:.0f}{line_unit}", xk, lbl_y, size=8.8 * font_scale, bold=True, color=lcol, align="center", mono=True)
        hit_regions.append(
            {
                "kind": "point",
                "role": "line",
                "series_name": line_name,
                "series_idx": line_col_idx,
                "cx": xk,
                "cy": yk,
                "r": 8.0,
                "value": lv,
                "title": f"{fulls[i]}",
                "detail": f"{line_name}: {lv:.1f}{line_unit}",
            }
        )

    if is_obs and worst_gap_info is not None and eff_w >= 480.0 and not has_rail:
        gx_c, g_ly, g_by, g_delta = worst_gap_info
        pill_x = gx_c - (bw * 0.5 + 78.0) if gx_c > px0 + eff_w * 0.48 else (gx_c + bw * 0.5 + 78.0)
        pill_x = max(px0 + 78.0, min(px0 + eff_w - 78.0, pill_x))
        pill_y = (g_ly + g_by) * 0.5
        _draw_glass_callout_pill(cr, pill_x, pill_y, f"+{g_delta:.1f} pp GAP", "Overconfident sharpness", "pink", font_scale=font_scale * 0.90)

    if has_rail:
        _draw_kpi_rail(cr, px0 + plot_pw + rail_gap, eff_y0, rail_w, eff_h, kpi_rail, font_scale=font_scale)

    _draw_x_category_labels(cr, cats, x_centers, eff_y0 + eff_h, slot_w, pal, label_mode=str(opts.get("label_mode") or "near"), font_scale=font_scale)


def _render_bar_3d(
    cr: cairo.Context,
    px0: float,
    py0: float,
    pw: float,
    ph: float,
    dataset: Mapping[str, Any],
    opts: Mapping[str, Any],
    pal: Mapping[str, Any],
    hit_regions: list[dict[str, Any]],
    font_scale: float,
) -> None:
    """True isometric depth-layered 3D bar matrix across models x metric rows."""
    cats = list(dataset.get("categories") or [])[:8]
    fulls = list(dataset.get("full_labels") or cats)[:8]
    series_list = list(dataset.get("series") or [])[:3]
    if not cats or not series_list:
        return

    n = len(cats)
    m = len(series_list)
    is_pct = all(str(s.get("unit") or "") == "%" for s in series_list)
    max_v = max((max((float(v) for v in s["values"][:n]), default=0.0) for s in series_list), default=1.0)
    y_max = _nice_max(max_v * (1.0 if is_pct else 1.12), is_pct=is_pct)
    unit = "%" if is_pct else ""

    # Isometric depth offsets (generous right gutter so depth labels never clip)
    is_obs = bool(pal.get("is_obsidian")) and not bool(pal.get("is_litho"))
    depth_dx = min(pw * 0.18, 25.0 * max(1, m))
    depth_dy = min(ph * 0.22, 19.0 * max(1, m))
    right_lbl_gutter = 108.0 if is_obs else 54.0
    front_w = max(120.0, pw - depth_dx - right_lbl_gutter)
    front_h = max(90.0, ph - depth_dy - (8.0 if is_obs else 0.0))
    fx0 = px0 + 4.0
    fy_base = py0 + ph

    # Back wall, left wall, and floor plane
    bx0, by_base = fx0 + depth_dx, fy_base - depth_dy
    by_top = by_base - front_h

    cr.save()
    # Floor polygon (smoked obsidian glass plane in Obsidian mode)
    cr.move_to(fx0, fy_base)
    cr.line_to(fx0 + front_w, fy_base)
    cr.line_to(bx0 + front_w, by_base)
    cr.line_to(bx0, by_base)
    cr.close_path()
    if is_obs:
        fl_g = cairo.LinearGradient(fx0, fy_base, bx0, by_base)
        fl_g.add_color_stop_rgba(0.0, 0.231, 0.510, 0.965, 0.10)
        fl_g.add_color_stop_rgba(1.0, 0.047, 0.063, 0.098, 0.24)
        cr.set_source(fl_g)
    else:
        cr.set_source_rgba(*pal["ink"], 0.06 if not pal["is_litho"] else 0.08)
    cr.fill()

    # Back wall + horizontal gridlines (batched into 1 stroke pass)
    cr.rectangle(bx0, by_top, front_w, front_h)
    cr.set_source_rgba(1.0, 1.0, 1.0, 0.024 if is_obs else 0.03)
    cr.fill()
    if bool(opts.get("show_grid", True)):
        cr.set_source_rgba(*pal["grid"], 0.55 if not is_obs else 0.42)
        cr.set_line_width(0.8)
        for k in range(5):
            yy = by_base - (k / 4.0) * front_h
            cr.move_to(bx0, yy)
            cr.line_to(bx0 + front_w, yy)
            cr.line_to(fx0 + front_w, yy + depth_dy)
        cr.stroke()
    for k in range(5):
        frac = k / 4.0
        yy = by_base - frac * front_h
        val = frac * y_max
        _text(cr, f"{val:.0f}{unit}", fx0 - 6.0, yy + depth_dy, size=9.0 * font_scale, color=pal["muted"], align="right", valign="middle", mono=True)

    # Outer isometric wireframe box edges
    cr.set_source_rgba(*pal["ink"], 0.34 if is_obs else 0.65)
    cr.set_line_width(1.05)
    cr.move_to(fx0, fy_base - front_h)
    cr.line_to(fx0, fy_base)
    cr.line_to(fx0 + front_w, fy_base)
    cr.line_to(bx0 + front_w, by_base)
    cr.move_to(fx0, fy_base)
    cr.line_to(bx0, by_base)
    cr.line_to(bx0, by_top)
    cr.line_to(bx0 + front_w, by_top)
    cr.line_to(bx0 + front_w, by_base)
    cr.stroke()
    cr.restore()

    slot_w = front_w / max(1, n)
    bar_w = max(8.0, min(32.0, slot_w * 0.56))
    step_dx = depth_dx / max(1, m)
    step_dy = depth_dy / max(1, m)
    prism_dx = step_dx * 0.68
    prism_dy = step_dy * 0.68

    # Paint strictly back-to-front (row m-1 down to 0) so foreground prisms cleanly occlude rear prisms.
    for row_i in reversed(range(m)):
        s = series_list[row_i]
        ox = row_i * step_dx
        oy = -row_i * step_dy
        for i in range(n):
            v = max(0.0, float(s["values"][i]))
            bh = max(2.0, (min(y_max, v) / y_max) * front_h)
            bx = fx0 + (i + 0.5) * slot_w - bar_w * 0.5 + ox
            by = fy_base + oy - bh
            if is_obs:
                _draw_optical_3d_prism(cr, bx, by, bar_w, bh, prism_dx, prism_dy, row_i)
            else:
                _draw_3d_box_bar(cr, bx, by, bar_w, bh, prism_dx, prism_dy, pal, row_i)
            hit_regions.append(
                {
                    "kind": "rect",
                    "rect": (bx, by, bar_w, bh),
                    "title": f"{fulls[i]} | {s['name']}",
                    "detail": f"{v:.1f}{s.get('unit', '')}",
                }
            )
        # Depth row label along right edge
        ry_lbl = fy_base + oy - prism_dy * 0.4
        rx_lbl = fx0 + front_w + ox + prism_dx + 7.0
        avail_lbl_w = max(62.0, (px0 + pw) - rx_lbl - 4.0)
        _text(cr, _fit_text(cr, str(s["name"]), avail_lbl_w, 8.8 * font_scale), rx_lbl, ry_lbl, size=8.8 * font_scale, bold=True, color=pal["series"][row_i % len(pal["series"])], valign="middle")

    x_centers = [fx0 + (i + 0.5) * slot_w for i in range(n)]
    _draw_x_category_labels(cr, cats, x_centers, fy_base, slot_w, pal, label_mode=str(opts.get("label_mode") or "near"), font_scale=font_scale)


def _draw_isotype_glyph(
    cr: cairo.Context,
    x: float,
    y: float,
    sz: float,
    col: tuple[float, float, float],
    pal: Mapping[str, Any],
    *,
    custom_symbol: IsotypeSymbol | None = None,
) -> None:
    """Draw one crisp ISOTYPE vector glyph (loaded `.SYM`/`.GEM` or built-in CRT unit)."""
    if custom_symbol is not None:
        custom_symbol.draw_cairo(cr, x, y, sz, col, pal)
        return
    cr.save()
    # Monitor bezel
    cr.rectangle(x + sz * 0.12, y + sz * 0.08, sz * 0.76, sz * 0.52)
    cr.set_source_rgb(*col)
    cr.fill()
    # Inner screen cutout
    cr.rectangle(x + sz * 0.24, y + sz * 0.18, sz * 0.52, sz * 0.30)
    cr.set_source_rgb(*pal["plate"])
    cr.fill()
    # Base plinth
    cr.rectangle(x + sz * 0.06, y + sz * 0.66, sz * 0.88, sz * 0.24)
    cr.set_source_rgb(*col)
    cr.fill()
    cr.restore()


def _render_symbol(
    cr: cairo.Context,
    px0: float,
    py0: float,
    pw: float,
    ph: float,
    dataset: Mapping[str, Any],
    opts: Mapping[str, Any],
    pal: Mapping[str, Any],
    hit_regions: list[dict[str, Any]],
    font_scale: float,
) -> None:
    """ISOTYPE Pictorial Symbol Chart (custom `.SYM`/`.GEM` vector geometry or CRT glyph)."""
    cats = list(dataset.get("categories") or [])[:10]
    fulls = list(dataset.get("full_labels") or cats)[:10]
    series_list = list(dataset.get("series") or [])
    if not cats or not series_list:
        return

    s0 = series_list[0]
    raw_vals: list[float | None] = [
        None if v is None else max(0.0, float(v)) for v in s0["values"][: len(cats)]
    ]
    present_vals = [v for v in raw_vals if v is not None]
    unit = str(s0.get("unit") or "")
    max_v = max(present_vals, default=1.0)
    vertical = str(opts.get("symbol_orient") or "horizontal") == "vertical"
    value_mode = str(opts.get("value_mode") or "actual")
    custom_sym = opts.get("isotype_symbol") or dataset.get("isotype_symbol")
    if not isinstance(custom_sym, IsotypeSymbol):
        custom_sym = None

    # Pick clean round glyph scale unit so max bar uses ~8..10 glyphs
    if unit == "%":
        unit_per_glyph = 10.0
    else:
        raw_step = max_v / 9.0
        unit_per_glyph = _nice_max(max(1.0, raw_step))
        if raw_step <= 1.0:
            unit_per_glyph = 1.0
        elif raw_step <= 2.0:
            unit_per_glyph = 2.0
        elif raw_step <= 5.0:
            unit_per_glyph = 5.0

    max_glyphs = max(1, int(math.ceil(max_v / unit_per_glyph)))
    n = len(cats)
    total_present = max(1.0, sum(present_vals))

    # Unit Key Pill in bottom-right
    is_obs = bool(pal.get("is_obsidian")) and not bool(pal.get("is_litho"))
    sym_tag = f"[{custom_sym.name}] " if custom_sym is not None else ""
    key_txt = f"{sym_tag}1 glyph = {unit_per_glyph:.0f}{unit} ({s0['name']})"
    if is_obs:
        _draw_pill_chip(cr, key_txt.upper(), px0 + pw - 2.0, py0 + ph + 24.0, "blue", align="right", font_scale=font_scale * 0.88)
    else:
        _draw_isotype_glyph(cr, px0 + pw - 210.0, py0 + ph + 16.0, 14.0, pal["series"][0], pal, custom_symbol=custom_sym)
        _text(cr, key_txt, px0 + pw - 192.0, py0 + ph + 27.0, size=9.2 * font_scale, color=pal["muted"], mono=True)

    if not vertical:
        fs = 10.2 * font_scale if is_obs else 9.8 * font_scale
        cr.select_font_face(_OPT_FONT_SANS, cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD if is_obs else cairo.FONT_WEIGHT_NORMAL)
        cr.set_font_size(fs)
        lbl_w = min(pw * 0.34, max(86.0, max((cr.text_extents(c).width for c in cats), default=60.0) + 16.0))
        gx0 = px0 + lbl_w
        avail_w = max(80.0, pw - lbl_w - 64.0)
        row_h = ph / max(1, n)
        g_size = max(11.0, min(24.0, row_h * 0.64, (avail_w / max(1, max_glyphs)) * 0.80))
        g_step = g_size + max(3.5, g_size * 0.24)

        # Left vertical axis
        cr.set_source_rgba(*pal["ink"], 0.45 if is_obs else 0.72)
        cr.set_line_width(1.1)
        cr.move_to(gx0 - 2.0, py0)
        cr.line_to(gx0 - 2.0, py0 + ph)
        cr.stroke()

        for i in range(n):
            rcy = py0 + (i + 0.5) * row_h
            fitted = _fit_text(cr, cats[i], lbl_w - 14.0, fs)
            _text(cr, fitted, gx0 - 10.0, rcy, size=fs, bold=is_obs, color=pal["ink"], align="right", valign="middle")

            # Recessed smoked-glass row track in Obsidian mode
            if is_obs:
                track_h = max(g_size + 8.0, min(row_h * 0.76, g_size + 12.0))
                _optical_rrect(cr, gx0 + 2.0, rcy - track_h * 0.5, avail_w, track_h, 7.0)
                cr.set_source_rgba(1.0, 1.0, 1.0, 0.028)
                cr.fill_preserve()
                cr.set_source_rgba(1.0, 1.0, 1.0, 0.08)
                cr.set_line_width(0.8)
                cr.stroke()

            val_i = raw_vals[i] if i < len(raw_vals) else None
            if val_i is None:
                continue
            cnt = val_i / unit_per_glyph
            full_cnt = int(math.floor(cnt + 1e-6))
            frac = max(0.0, cnt - full_cnt)
            tone_key = "blue" if (unit != "%" or val_i >= 75.0) else "pink"
            col = pal["series"][0 if tone_key == "blue" else 1]

            def _emit_glyph(gx_pos: float, gy_pos: float) -> None:
                if is_obs and custom_sym is None:
                    _draw_optical_glyph_unit(cr, gx_pos, gy_pos, g_size, tone_key)
                else:
                    _draw_isotype_glyph(cr, gx_pos, gy_pos, g_size, col, pal, custom_symbol=custom_sym)

            for k in range(full_cnt):
                _emit_glyph(gx0 + 7.0 + k * g_step, rcy - g_size * 0.5)
            if frac >= 0.08:
                gx = gx0 + 7.0 + full_cnt * g_step
                cr.save()
                cr.rectangle(gx, rcy - g_size * 0.5, g_size * frac, g_size)
                cr.clip()
                _emit_glyph(gx, rcy - g_size * 0.5)
                cr.restore()

            end_x = gx0 + 9.0 + max(0.5, cnt) * g_step + 4.0
            if value_mode != "hide":
                vt = _fmt_val(val_i, unit, value_mode, total=total_present)
                val_x = (gx0 + avail_w + 10.0) if is_obs else min(px0 + pw - 6.0, end_x)
                val_col = _resolve_optical_tone(tone_key)["text"] if (is_obs and val_i > 0.0) else pal["muted"]
                _text(cr, vt, val_x, rcy, size=9.4 * font_scale, bold=True, color=val_col if is_obs else pal["ink"], valign="middle", mono=True)
            hit_regions.append(
                {
                    "kind": "rect",
                    "rect": (gx0, py0 + i * row_h, max(24.0, end_x - gx0), row_h),
                    "title": fulls[i],
                    "detail": f"{val_i:.1f}{unit} ({cnt:.2f} glyphs @ {unit_per_glyph:.0f}{unit}/glyph)",
                }
            )
    else:
        # Vertical ISOTYPE columns
        slot_w = pw / max(1, n)
        g_size = max(10.0, min(22.0, slot_w * 0.62, (ph / max(1, max_glyphs)) * 0.78))
        g_step = g_size + max(2.5, g_size * 0.20)
        cr.set_source_rgba(*pal["ink"], 0.45 if is_obs else 0.72)
        cr.set_line_width(1.1)
        cr.move_to(px0, py0 + ph)
        cr.line_to(px0 + pw, py0 + ph)
        cr.stroke()
        x_centers = [px0 + (i + 0.5) * slot_w for i in range(n)]
        for i in range(n):
            val_i = raw_vals[i] if i < len(raw_vals) else None
            if val_i is None:
                continue
            xc = x_centers[i]
            cnt = val_i / unit_per_glyph
            full_cnt = int(math.floor(cnt + 1e-6))
            frac = max(0.0, cnt - full_cnt)
            tone_key = "blue" if (unit != "%" or val_i >= 75.0) else "pink"
            col = pal["series"][0 if tone_key == "blue" else 1]
            for k in range(full_cnt):
                gy = py0 + ph - (k + 1) * g_step
                if is_obs and custom_sym is None:
                    _draw_optical_glyph_unit(cr, xc - g_size * 0.5, gy, g_size, tone_key)
                else:
                    _draw_isotype_glyph(cr, xc - g_size * 0.5, gy, g_size, col, pal, custom_symbol=custom_sym)
            if frac >= 0.08:
                gy = py0 + ph - (full_cnt + 1) * g_step
                cr.save()
                cr.rectangle(xc - g_size * 0.5, gy + g_size * (1.0 - frac), g_size, g_size * frac)
                cr.clip()
                if is_obs and custom_sym is None:
                    _draw_optical_glyph_unit(cr, xc - g_size * 0.5, gy, g_size, tone_key)
                else:
                    _draw_isotype_glyph(cr, xc - g_size * 0.5, gy, g_size, col, pal, custom_symbol=custom_sym)
                cr.restore()
            top_y = py0 + ph - max(0.5, cnt) * g_step - 5.0
            if value_mode != "hide":
                vt = _fmt_val(val_i, unit, value_mode, total=total_present)
                _text(cr, vt, xc, max(py0 + 10.0, top_y), size=8.8 * font_scale, bold=is_obs, color=pal["ink"], align="center", mono=True)
            hit_regions.append(
                {
                    "kind": "rect",
                    "rect": (xc - g_size, top_y, g_size * 2.0, py0 + ph - top_y),
                    "title": fulls[i],
                    "detail": f"{val_i:.1f}{unit} ({cnt:.2f} glyphs)",
                }
            )
        _draw_x_category_labels(cr, cats, x_centers, py0 + ph, slot_w, pal, label_mode=str(opts.get("label_mode") or "near"), font_scale=font_scale)


def _render_deviation_bar(
    cr: cairo.Context,
    px0: float,
    py0: float,
    pw: float,
    ph: float,
    dataset: Mapping[str, Any],
    opts: Mapping[str, Any],
    pal: Mapping[str, Any],
    hit_regions: list[dict[str, Any]],
    font_scale: float,
) -> None:
    """DR Graph Deviation-from-Baseline Bar Chart plotting positive & negative deltas."""
    cats = list(dataset.get("categories") or [])
    fulls = list(dataset.get("full_labels") or cats)
    series_list = list(dataset.get("series") or [])
    if not cats or not series_list:
        return

    s0 = series_list[0]
    unit = str(s0.get("unit") or "")
    baseline = float(opts.get("baseline_value", dataset.get("baseline_value", 0.0)) or 0.0)
    raw_vals: list[float | None] = [None if v is None else float(v) for v in s0["values"][: len(cats)]]
    deltas: list[float | None] = [None if v is None else (v - baseline) for v in raw_vals]
    present_d = [d for d in deltas if d is not None]
    if not present_d:
        return

    is_obs = bool(pal.get("is_obsidian")) and not bool(pal.get("is_litho"))
    max_pos = max(0.0, max(present_d))
    min_neg = min(0.0, min(present_d))
    span_pos = _nice_max(max_pos * 1.05, is_pct=(unit == "%" and abs(baseline) < 1e-6 and max_pos <= 100.0)) if max_pos > 0.0 else 0.25 * _nice_max(max(1.0, abs(min_neg)))
    span_neg = _nice_max(abs(min_neg) * 1.05) if min_neg < 0.0 else (0.0 if (is_obs and min_neg >= 0.0) else 0.25 * max(1.0, span_pos))
    y_min = baseline - span_neg
    y_max = baseline + span_pos
    y_span = max(1e-6, y_max - y_min)

    head = 16.0 if is_obs else 0.0
    py0 = py0 + head
    ph = max(40.0, ph - head)

    def _y_of(val: float) -> float:
        return py0 + ph - ((val - y_min) / y_span) * ph

    # Horizontal grid & Y axis ticks (clean round DR Graph ticks!)
    n_ticks = 5
    for k in range(n_ticks):
        frac = k / float(n_ticks - 1)
        v_tick = y_min + frac * y_span
        yy = _y_of(v_tick)
        if bool(opts.get("show_grid", True)):
            cr.save()
            cr.set_source_rgba(*pal["grid"], 0.45 if is_obs else 0.55)
            cr.set_line_width(0.8)
            cr.set_dash([2.5, 3.0])
            cr.move_to(px0, yy)
            cr.line_to(px0 + pw, yy)
            cr.stroke()
            cr.restore()
        t_lbl = format_dr_graph_tick(v_tick, y_span, unit)
        if abs(baseline) < 1e-6 and v_tick > 1e-9 and not t_lbl.startswith("+"):
            t_lbl = "+" + t_lbl
        _text(cr, t_lbl, px0 - 6.0, yy, size=9.0 * font_scale, color=pal["muted"], align="right", valign="middle", mono=True)

    # Left vertical axis
    cr.set_source_rgba(*pal["ink"], 0.78)
    cr.set_line_width(1.2)
    cr.move_to(px0, py0)
    cr.line_to(px0, py0 + ph)
    cr.stroke()

    # Prominent baseline rule
    y_base = _y_of(baseline)
    cr.save()
    cr.set_source_rgba(*(pal["series"][0] if is_obs else pal["ink"]), 0.85 if is_obs else 0.92)
    cr.set_line_width(1.6)
    cr.move_to(px0, y_base)
    cr.line_to(px0 + pw, y_base)
    cr.stroke()
    cr.restore()
    if is_obs:
        _draw_glass_callout_pill(cr, px0 + pw - 78.0, py0 + 14.0, f"BASELINE = {baseline:.1f}{unit}", "", "blue", font_scale=font_scale * 0.84)
    else:
        _text(
            cr,
            f"Baseline = {baseline:.2f}{unit}",
            px0 + pw - 4.0,
            max(py0 + 11.0, y_base - 7.0),
            size=8.6 * font_scale,
            bold=True,
            color=pal["ink"],
            align="right",
            mono=True,
        )

    n = len(cats)
    slot_w = pw / max(1, n)
    x_centers = [px0 + (i + 0.5) * slot_w for i in range(n)]
    bw = max(8.0, min(52.0, slot_w * 0.56))
    value_mode = str(opts.get("value_mode") or "actual")
    enhanced_3d = bool(opts.get("enhanced_3d", False))

    for i in range(n):
        d = deltas[i]
        v = raw_vals[i]
        if d is None or v is None:
            continue
        y_val = _y_of(v)
        bx = x_centers[i] - bw * 0.5
        by = min(y_base, y_val)
        bh = max(2.0, abs(y_val - y_base))
        s_idx = 0 if d >= 0.0 else 1
        if enhanced_3d:
            if is_obs:
                _draw_optical_3d_prism(cr, bx, by, bw, bh, 5.0, 4.0, s_idx)
            else:
                _draw_3d_box_bar(cr, bx, by, bw, bh, 5.0, 4.0, pal, s_idx)
        elif is_obs:
            _draw_optical_vbar(cr, bx, by, bw, bh, "blue" if d >= 0.0 else "pink", positive=(d >= 0.0))
        else:
            cr.rectangle(bx, by, bw, bh)
            _set_series_fill(cr, pal, s_idx, alpha=0.92)
            cr.fill_preserve()
            cr.set_source_rgba(*pal["ink"], 0.65 if pal["is_litho"] else 0.28)
            cr.set_line_width(0.9)
            cr.stroke()
        if value_mode != "hide":
            d_txt = f"{d:+.0f}{unit}" if (abs(d - round(d)) < 0.05 and unit == "%") else f"{d:+.1f}{unit}"
            if is_obs and d >= 0.0 and bh >= 28.0 and bw >= 34.0:
                _text(cr, d_txt, x_centers[i], by + 16.0, size=9.2 * font_scale, bold=True, color=(0.99, 0.995, 1.0), align="center", mono=True)
            else:
                lbl_y = max(py0 - 5.0, by - 6.0) if d >= 0.0 else min(py0 + ph - 3.0, by + bh + 12.0)
                _text(cr, d_txt, x_centers[i], lbl_y, size=8.6 * font_scale, bold=True, color=pal["ink"], align="center", mono=True)
        hit_regions.append(
            {
                "kind": "rect",
                "rect": (bx, by, bw, bh),
                "title": f"{fulls[i]} | {s0['name']}",
                "detail": f"val={v:.2f}{unit} | delta={d:+.2f}{unit} vs baseline {baseline:.2f}{unit}",
                "delta": d,
                "baseline": baseline,
            }
        )

    _draw_x_category_labels(cr, cats, x_centers, py0 + ph, slot_w, pal, label_mode=str(opts.get("label_mode") or "near"), font_scale=font_scale)


def _render_step(
    cr: cairo.Context,
    px0: float,
    py0: float,
    pw: float,
    ph: float,
    dataset: Mapping[str, Any],
    opts: Mapping[str, Any],
    pal: Mapping[str, Any],
    hit_regions: list[dict[str, Any]],
    font_scale: float,
) -> None:
    """DR Graph Step (Staircase / CDF / Strata) Chart with signed values, None gaps, & log Y."""
    cats = list(dataset.get("categories") or [])
    fulls = list(dataset.get("full_labels") or cats)
    x_curve, y_pool = _extract_x_axis_curve(list(dataset.get("series") or []), opts)
    series_list = y_pool[:5]
    if not cats or not series_list:
        return

    y_scale = str(opts.get("y_scale") or "linear").strip().lower()
    if y_scale not in VALID_AXIS_SCALES:
        y_scale = "linear"
    tpl = max(1, int(opts.get("ticks_per_label") or 1))
    n = len(cats)
    all_present = [float(v) for s in series_list for v in s["values"][:n] if v is not None]
    min_v = min(all_present, default=0.0)
    max_v = max(all_present, default=1.0)
    is_pct = all(str(s.get("unit") or "") == "%" for s in series_list) and min_v >= 0.0
    unit = "%" if is_pct else ""

    if y_scale in ("log_int", "log_dec"):
        y_min, y_max, _ = _resolve_log_y_bounds([v for v in all_present if v > 0.0], opts)
        n_ticks = 4
    else:
        auto_ymin = 0.0 if min_v >= 0.0 else -_nice_max(abs(min_v) * 1.08)
        auto_ymax = 0.0 if (max_v <= 0.0 and min_v < 0.0) else _nice_max(max(0.0, max_v) * (1.0 if is_pct else 1.08), is_pct=is_pct)
        y_min, y_max, n_ticks = _resolve_y_bounds(auto_ymin, auto_ymax, opts)

    is_obs = bool(pal.get("is_obsidian")) and not bool(pal.get("is_litho"))
    if is_obs:
        py0 = py0 + 12.0
        ph = max(40.0, ph - 12.0)

    _draw_axes_and_grid(
        cr, px0, py0, pw, ph, y_min, y_max, unit, pal,
        show_grid=bool(opts.get("show_grid", True)),
        grid_y_style=opts.get("grid_y_style"),
        x_cross_y=opts.get("x_cross_y"),
        n_ticks=n_ticks,
        font_scale=font_scale,
        y_scale=y_scale,
        ticks_per_label=tpl,
        draw_zero_baseline=True,
    )

    indent_px = _resolve_axis_indent_px(pw, opts, default_frac=0.03)
    if x_curve is not None:
        xs_opt, x_min_n, x_max_n, x_scale_n, n_tx = _resolve_numeric_x_axis(x_curve, px0, pw, opts)
        slot_w = pw / max(1, n)
    else:
        eff_w = max(1.0, pw - 2.0 * indent_px)
        slot_w = eff_w / max(1, n)
        xs_opt = [px0 + indent_px + i * slot_w for i in range(n)]

    y_zero_step = _project_y_px(max(y_min, 0.0), py0, ph, y_min, y_max, y_scale=y_scale) or (py0 + ph)
    for s_idx, s in enumerate(series_list):
        col = pal["series"][s_idx % len(pal["series"])]
        vals = [None if (i >= len(s["values"]) or s["values"][i] is None) else float(s["values"][i]) for i in range(n)]
        pts_step: list[tuple[float, float] | None] = []
        for i in range(min(n, len(xs_opt))):
            v = vals[i]
            x_i = xs_opt[i]
            if v is None or x_i is None:
                pts_step.append(None)
                continue
            y_i = _project_y_px(v, py0, ph, y_min, y_max, y_scale=y_scale)
            pts_step.append(None if y_i is None else (float(x_i), y_i))

        cr.save()
        cr.rectangle(px0 - 2.0, py0 - 2.0, pw + 4.0, ph + 4.0)
        cr.clip()
        if is_obs:
            _draw_optical_line_series(
                cr,
                pts_step,
                s_idx,
                line_width=2.5 if s_idx == 0 else 2.0,
                fill_y_base=(y_zero_step if s_idx == 0 else None),
                fill_y_top=py0,
                fill_alpha=0.22,
                step_mode=True,
                step_tail_w=(slot_w if x_curve is None else 0.0),
            )
        else:
            cr.set_source_rgb(*col)
            cr.set_line_width(2.1 if s_idx == 0 else 1.7)
            prev_pt: tuple[float, float] | None = None
            for i in range(min(n, len(xs_opt))):
                pt = pts_step[i]
                if pt is None:
                    prev_pt = None
                    continue
                x_i, y_i = pt
                if prev_pt is None:
                    cr.move_to(x_i, y_i)
                else:
                    cr.line_to(x_i, prev_pt[1])
                    cr.line_to(x_i, y_i)
                prev_pt = (x_i, y_i)
                if x_curve is None and (i == n - 1 or (i + 1 < n and pts_step[i + 1] is None)):
                    cr.line_to(min(px0 + pw, x_i + slot_w), y_i)
            cr.stroke()
        cr.restore()

        for i in range(min(n, len(xs_opt))):
            pt = pts_step[i]
            v = vals[i]
            if pt is None or v is None:
                continue
            x_i, y_i = pt
            if is_obs:
                _draw_optical_node(cr, x_i, y_i, 4.0 if s_idx == 0 else 3.4, s_idx, s_idx, halo=(s_idx == 0 and n <= 16))
            else:
                _draw_marker(cr, x_i, y_i, 3.2, s_idx, col, pal["plate"])
            hit_regions.append(
                {
                    "kind": "point",
                    "role": "step",
                    "cx": x_i,
                    "cy": y_i,
                    "r": 10.0,
                    "value": v,
                    "title": f"{fulls[i]} | {s['name']}",
                    "detail": f"step={v:.2f}{s.get('unit', '')}",
                }
            )

    if x_curve is not None:
        _draw_numeric_x_axis(
            cr, px0, py0, pw, ph, x_min_n, x_max_n, str(x_curve.get("name") or "X"), pal,
            x_scale=x_scale_n, n_ticks=n_tx, ticks_per_label=tpl, axis_indent_px=indent_px,
            grid_x_style=str(opts.get("grid_x_style") or "none"), font_scale=font_scale,
        )
    else:
        centers = [float(x) + slot_w * 0.5 for x in xs_opt if x is not None]
        _draw_x_category_labels(cr, cats, centers, py0 + ph, slot_w, pal, label_mode=str(opts.get("label_mode") or "near"), font_scale=font_scale)


def _render_stick(
    cr: cairo.Context,
    px0: float,
    py0: float,
    pw: float,
    ph: float,
    dataset: Mapping[str, Any],
    opts: Mapping[str, Any],
    pal: Mapping[str, Any],
    hit_regions: list[dict[str, Any]],
    font_scale: float,
) -> None:
    """DR Graph Stick (Impulse / Stem) Chart, ideal for plotting `p(x)` against `tau` for `A_tau(p)`."""
    cats = list(dataset.get("categories") or [])
    fulls = list(dataset.get("full_labels") or cats)
    x_curve, y_pool = _extract_x_axis_curve(list(dataset.get("series") or []), opts)
    series_list = y_pool[:5]
    if not cats or not series_list:
        return

    y_scale = str(opts.get("y_scale") or "linear").strip().lower()
    if y_scale not in VALID_AXIS_SCALES:
        y_scale = "linear"
    tpl = max(1, int(opts.get("ticks_per_label") or 1))
    n = len(cats)
    all_present = [float(v) for s in series_list for v in s["values"][:n] if v is not None]
    min_v = min(all_present, default=0.0)
    max_v = max(all_present, default=1.0)
    tau = _opt_float(opts.get("tau_threshold"))
    if tau is not None:
        max_v = max(max_v, tau * 1.15)
    is_pct = all(str(s.get("unit") or "") == "%" for s in series_list) and min_v >= 0.0
    unit = "%" if is_pct else ""

    if y_scale in ("log_int", "log_dec"):
        y_min, y_max, _ = _resolve_log_y_bounds([v for v in all_present if v > 0.0], opts)
        n_ticks = 4
    else:
        auto_ymin = 0.0 if min_v >= 0.0 else -_nice_max(abs(min_v) * 1.10)
        auto_ymax = 0.0 if (max_v <= 0.0 and min_v < 0.0) else _nice_max(max(0.0, max_v) * (1.0 if is_pct else 1.10), is_pct=is_pct)
        y_min, y_max, n_ticks = _resolve_y_bounds(auto_ymin, auto_ymax, opts)

    is_obs = bool(pal.get("is_obsidian")) and not bool(pal.get("is_litho"))
    if is_obs:
        py0 = py0 + 20.0
        ph = max(40.0, ph - 20.0)

    _draw_axes_and_grid(
        cr, px0, py0, pw, ph, y_min, y_max, unit, pal,
        show_grid=bool(opts.get("show_grid", True)),
        grid_y_style=opts.get("grid_y_style"),
        x_cross_y=opts.get("x_cross_y"),
        n_ticks=n_ticks,
        font_scale=font_scale,
        y_scale=y_scale,
        ticks_per_label=tpl,
        draw_zero_baseline=True,
    )

    base_val = y_min if y_scale in ("log_int", "log_dec") else max(y_min, min(y_max, 0.0))
    y_base = _project_y_px(base_val, py0, ph, y_min, y_max, y_scale=y_scale)
    if y_base is None:
        y_base = py0 + ph

    if tau is not None and y_min < tau < y_max:
        y_tau = _project_y_px(tau, py0, ph, y_min, y_max, y_scale=y_scale)
        if y_tau is not None:
            a_tau_cnt = sum(1 for v in series_list[0]["values"][:n] if v is not None and float(v) > tau)
            cr.save()
            cr.set_source_rgba(*pal["series"][1], 0.90)
            cr.set_line_width(1.6)
            cr.set_dash([5.0, 3.0])
            cr.move_to(px0, y_tau)
            cr.line_to(px0 + pw, y_tau)
            cr.stroke()
            cr.restore()
            if is_obs:
                _draw_glass_callout_pill(cr, px0 + pw - 96.0, max(py0 + 14.0, y_tau - 18.0), f"tau={tau:.3g} | A_tau={a_tau_cnt}", "", "pink", font_scale=font_scale * 0.84)
            else:
                _text(
                    cr,
                    f"tau={tau:.3g} | A_tau(p)={a_tau_cnt}",
                    px0 + pw - 6.0,
                    max(py0 + 12.0, y_tau - 6.0),
                    size=9.0 * font_scale,
                    bold=True,
                    color=pal["series"][1],
                    align="right",
                    mono=True,
                )

    indent_px = _resolve_axis_indent_px(pw, opts, default_frac=0.04)
    if x_curve is not None:
        xs_opt, x_min_n, x_max_n, x_scale_n, n_tx = _resolve_numeric_x_axis(x_curve, px0, pw, opts)
        slot_w = pw / max(1, n)
    else:
        eff_w = max(1.0, pw - 2.0 * indent_px)
        slot_w = eff_w / max(1, n)
        xs_opt = [px0 + indent_px + (i + 0.5) * slot_w for i in range(n)]

    k_ser = len(series_list)
    value_mode = str(opts.get("value_mode") or "actual")
    for s_idx, s in enumerate(series_list):
        dx_ser = (s_idx - 0.5 * (k_ser - 1)) * min(10.0 if is_obs else 7.0, slot_w * 0.18) if k_ser > 1 else 0.0
        for i in range(min(n, len(xs_opt))):
            if i >= len(s["values"]) or s["values"][i] is None or xs_opt[i] is None:
                continue
            v = float(s["values"][i])
            y_i = _project_y_px(v, py0, ph, y_min, y_max, y_scale=y_scale)
            if y_i is None:
                continue
            xk = float(xs_opt[i]) + dx_ser
            above_tau = (tau is not None and v > tau)
            col = pal["series"][0] if (tau is not None and s_idx == 0 and above_tau) else (
                pal["muted"] if (tau is not None and s_idx == 0 and not above_tau) else pal["series"][s_idx % len(pal["series"])]
            )
            if is_obs:
                tone_s = ("blue" if above_tau else "slate") if (tau is not None and s_idx == 0) else s_idx
                _draw_optical_stick_impulse(cr, xk, y_base, y_i, tone_s, highlight=(s_idx == 0 or above_tau), series_idx=s_idx)
            else:
                cr.save()
                cr.set_source_rgb(*col)
                cr.set_line_width(2.2 if (s_idx == 0 or above_tau) else 1.6)
                cr.move_to(xk, y_base)
                cr.line_to(xk, y_i)
                cr.stroke()
                cr.restore()
                _draw_marker(cr, xk, y_i, 4.4 if above_tau else 3.8, s_idx, col, pal["plate"])
            if s_idx == 0 and value_mode != "hide" and n <= 16:
                v_str = _fmt_val(v, str(s.get("unit") or ""), value_mode, total=max(1.0, abs(y_max)))
                lbl_y = max(py0 - 7.0, y_i - 12.5) if v >= base_val else min(py0 + ph - 4.0, y_i + 13.0)
                _text(cr, v_str, xk, lbl_y, size=8.6 * font_scale, bold=is_obs, color=pal["ink"], align="center", mono=True)
            hit_regions.append(
                {
                    "kind": "point",
                    "role": "stick",
                    "cx": xk,
                    "cy": y_i,
                    "r": 10.0,
                    "value": v,
                    "above_tau": above_tau,
                    "title": f"{fulls[i]} | {s['name']}",
                    "detail": f"impulse={v:.3g}{s.get('unit', '')}" + (f" ({'> tau' if above_tau else '<= tau'})" if tau is not None else ""),
                }
            )

    if x_curve is not None:
        _draw_numeric_x_axis(
            cr, px0, py0, pw, ph, x_min_n, x_max_n, str(x_curve.get("name") or "X"), pal,
            x_scale=x_scale_n, n_ticks=n_tx, ticks_per_label=tpl, axis_indent_px=indent_px,
            grid_x_style=str(opts.get("grid_x_style") or "none"), font_scale=font_scale,
        )
    else:
        _draw_x_category_labels(
            cr, cats, [float(x) for x in xs_opt if x is not None], py0 + ph, slot_w, pal,
            label_mode=str(opts.get("label_mode") or "near"), font_scale=font_scale,
        )


def _render_text_only(
    cr: cairo.Context,
    px0: float,
    py0: float,
    pw: float,
    ph: float,
    dataset: Mapping[str, Any],
    opts: Mapping[str, Any],
    pal: Mapping[str, Any],
    hit_regions: list[dict[str, Any]],
    font_scale: float,
) -> None:
    """DR Graph Text-Only Annotation / Title Card composable standalone or in Multi-Graph layouts."""
    lines_src = opts.get("text_lines") or dataset.get("text_lines")
    if isinstance(lines_src, str):
        lines = [ln.strip() for ln in lines_src.splitlines() if ln.strip()]
    elif isinstance(lines_src, Sequence):
        lines = [str(ln).strip() for ln in lines_src if str(ln).strip()]
    else:
        lines = [str(dataset.get("subtitle") or "DR Graph Text Card")]
        for cat in list(dataset.get("categories") or [])[:6]:
            lines.append(str(cat))

    is_obs = bool(pal.get("is_obsidian")) and not bool(pal.get("is_litho"))
    pad_in = 18.0 if is_obs else 14.0
    if is_obs:
        card_x, card_y, card_w, card_h = px0 + 6.0, py0 + 6.0, max(60.0, pw - 12.0), max(60.0, ph - 12.0)
        _draw_glass_panel(cr, card_x, card_y, card_w, card_h, radius=12.0, accent_left="blue", border_tone="blue")
        # Top pill & executive headline inside structured card
        hdr_y = card_y + 26.0 * font_scale
        _draw_pill_chip(cr, "EXECUTIVE BRIEF", card_x + 20.0, hdr_y, "blue", align="left", font_scale=font_scale * 0.85)
        sha_s = str(dataset.get("receipt_sha384") or "")[:10]
        if sha_s:
            _draw_pill_chip(cr, f"SHA-384 {sha_s}", card_x + card_w - 18.0, hdr_y, "ok", align="right", font_scale=font_scale * 0.82)
        hdr_txt = lines[0] if lines else str(dataset.get("title") or "GEM Text Brief")
        _text(cr, _fit_text(cr, hdr_txt, max(80.0, card_w - 40.0), 15.0 * font_scale), card_x + 20.0, hdr_y + 30.0 * font_scale, size=15.0 * font_scale, bold=True, color=pal["ink"])
        div_y = hdr_y + 44.0 * font_scale
        cr.set_source_rgba(1.0, 1.0, 1.0, 0.10)
        cr.set_line_width(1.0)
        cr.move_to(card_x + 20.0, div_y)
        cr.line_to(card_x + card_w - 20.0, div_y)
        cr.stroke()

        body_lines = lines[1:]
        if body_lines:
            avail_h = max(30.0, (card_y + card_h - 16.0) - (div_y + 12.0))
            row_h = min(32.0 * font_scale, max(18.0, avail_h / max(1, len(body_lines))))
            for idx, ln in enumerate(body_lines):
                ry = div_y + 20.0 + idx * row_h
                if ry > card_y + card_h - 10.0:
                    break
                dot_col = pal["series"][idx % len(pal["series"])]
                cr.new_path()
                cr.arc(card_x + 26.0, ry, 3.4, 0.0, 2.0 * math.pi)
                cr.set_source_rgb(*dot_col)
                cr.fill()
                fitted = _fit_text(cr, ln, max(60.0, card_w - 58.0), 11.0 * font_scale)
                _text(cr, fitted, card_x + 38.0, ry, size=11.0 * font_scale, color=pal["ink"], valign="middle", mono=True)
    else:
        cx = px0 + pw * 0.5
        cr.save()
        cr.rectangle(px0 + 4.0, py0 + 4.0, max(20.0, pw - 8.0), max(20.0, ph - 8.0))
        cr.set_source_rgba(*pal["ink"], 0.04)
        cr.fill_preserve()
        cr.set_source_rgba(*pal["series"][0], 0.55)
        cr.set_line_width(1.2)
        cr.stroke()
        cr.restore()

        line_h = min(28.0 * font_scale, max(15.0, (ph - 2.0 * pad_in) / max(1, len(lines))))
        start_y = py0 + max(pad_in + 12.0, (ph - line_h * len(lines)) * 0.5 + line_h * 0.5)
        for idx, ln in enumerate(lines):
            is_hdr = idx == 0
            sz = (13.0 if is_hdr else 10.5) * font_scale
            col = pal["ink"] if is_hdr else pal["muted"]
            fitted = _fit_text(cr, ln, max(40.0, pw - 2.0 * pad_in - 8.0), sz)
            _text(cr, fitted, cx, start_y + idx * line_h, size=sz, bold=is_hdr, color=col, align="center", valign="middle")

    hit_regions.append(
        {
            "kind": "rect",
            "role": "text_only",
            "rect": (px0 + 4.0, py0 + 4.0, max(20.0, pw - 8.0), max(20.0, ph - 8.0)),
            "title": str(dataset.get("title") or "Text Card"),
            "detail": " | ".join(lines[:3]),
        }
    )


def _render_mixed(
    cr: cairo.Context,
    px0: float,
    py0: float,
    pw: float,
    ph: float,
    dataset: Mapping[str, Any],
    opts: Mapping[str, Any],
    pal: Mapping[str, Any],
    hit_regions: list[dict[str, Any]],
    font_scale: float,
) -> None:
    """DR Graph Mixed Per-Curve Combination (up to 5 curves: line|bar|step|stick|scatter).

    Supports partial `bar_cluster_count` (`1..5`) with residual bar stacking AND `x_axis_curve` (`1..5`).
    """
    cats = list(dataset.get("categories") or [])
    fulls = list(dataset.get("full_labels") or cats)
    raw_all = list(dataset.get("series") or [])[:5]
    x_curve, series_list = _extract_x_axis_curve(raw_all, opts)
    series_list = series_list[:5]
    if not cats or not series_list:
        return

    n = len(cats)
    n_curves = len(series_list)
    raw_ctypes = list(opts.get("curve_types") or [])
    curve_types: list[str] = []
    for ci in range(n_curves):
        ct = str(raw_ctypes[ci] if ci < len(raw_ctypes) else ("bar" if ci == 0 else "line")).strip().lower()
        if ct not in VALID_CURVE_TYPES:
            ct = "line"
        curve_types.append(ct)

    bar_indices = [ci for ci, ct in enumerate(curve_types) if ct == "bar"]
    bcc_raw = opts.get("bar_cluster_count")
    bar_cluster_count = max(1, min(5, int(bcc_raw))) if bcc_raw is not None else max(1, len(bar_indices))
    clustered_bar_indices = bar_indices[:bar_cluster_count]
    residual_stack_indices = bar_indices[bar_cluster_count:]

    y_scale = str(opts.get("y_scale") or "linear").strip().lower()
    if y_scale not in VALID_AXIS_SCALES:
        y_scale = "linear"
    tpl = max(1, int(opts.get("ticks_per_label") or 1))

    all_present = [float(v) for s in series_list for v in s["values"][:n] if v is not None]
    if residual_stack_indices and clustered_bar_indices:
        anchor_b = clustered_bar_indices[-1]
        for i in range(n):
            acc = 0.0
            for bi in [anchor_b, *residual_stack_indices]:
                vals_b = series_list[bi]["values"]
                if i < len(vals_b) and vals_b[i] is not None:
                    acc += abs(float(vals_b[i]))
            all_present.append(acc)

    min_v = min(all_present, default=0.0)
    max_v = max(all_present, default=1.0)
    is_pct = all(str(s.get("unit") or "") == "%" for s in series_list) and min_v >= 0.0
    unit = "%" if is_pct else ""

    if y_scale in ("log_int", "log_dec"):
        y_min, y_max, _ = _resolve_log_y_bounds([v for v in all_present if v > 0.0], opts)
        n_ticks = 4
    else:
        auto_ymin = 0.0 if min_v >= 0.0 else -_nice_max(abs(min_v) * 1.10)
        auto_ymax = 0.0 if (max_v <= 0.0 and min_v < 0.0) else _nice_max(max(0.0, max_v) * (1.0 if is_pct else 1.10), is_pct=is_pct)
        y_min, y_max, n_ticks = _resolve_y_bounds(auto_ymin, auto_ymax, opts)

    _draw_axes_and_grid(
        cr, px0, py0, pw, ph, y_min, y_max, unit, pal,
        show_grid=bool(opts.get("show_grid", True)),
        grid_y_style=opts.get("grid_y_style"),
        x_cross_y=opts.get("x_cross_y"),
        n_ticks=n_ticks,
        font_scale=font_scale,
        y_scale=y_scale,
        ticks_per_label=tpl,
        draw_zero_baseline=True,
    )

    indent_px = _resolve_axis_indent_px(pw, opts, default_frac=0.04)
    if x_curve is not None:
        xs_opt, x_min_n, x_max_n, x_scale_n, n_tx = _resolve_numeric_x_axis(x_curve, px0, pw, opts)
        slot_w = pw / max(1, n)
    else:
        eff_w = max(1.0, pw - 2.0 * indent_px)
        slot_w = eff_w / max(1, n)
        xs_opt = [px0 + indent_px + (i + 0.5) * slot_w for i in range(n)]

    is_obs = bool(pal.get("is_obsidian")) and not bool(pal.get("is_litho"))
    base_val = y_min if y_scale in ("log_int", "log_dec") else max(y_min, min(y_max, 0.0))
    y_zero = _project_y_px(base_val, py0, ph, y_min, y_max, y_scale=y_scale) or (py0 + ph)

    if bar_indices:
        n_slots = len(clustered_bar_indices)
        group_w = min(64.0, slot_w * 0.74)
        gap = 2.0 if n_slots > 1 else 0.0
        bw = max(5.0, (group_w - gap * (n_slots - 1)) / max(1, n_slots))
        for i in range(min(n, len(xs_opt))):
            xc = xs_opt[i]
            if xc is None:
                continue
            gx0 = xc - group_w * 0.5
            last_slot_top_val = 0.0
            last_slot_bx = gx0 + (n_slots - 1) * (bw + gap)
            for slot_pos, ci in enumerate(clustered_bar_indices):
                s = series_list[ci]
                if i >= len(s["values"]) or s["values"][i] is None:
                    continue
                v = float(s["values"][i])
                is_stack_base = (slot_pos == n_slots - 1) and bool(residual_stack_indices)
                plot_v = abs(v) if is_stack_base else v
                y_val = _project_y_px(plot_v, py0, ph, y_min, y_max, y_scale=y_scale)
                if y_val is None:
                    continue
                bx = gx0 + slot_pos * (bw + gap)
                by = min(y_zero, y_val)
                bh = max(1.0, abs(y_val - y_zero))
                if is_obs:
                    _draw_optical_vbar(cr, bx, by, bw, bh, ci, positive=(plot_v >= 0.0))
                else:
                    cr.rectangle(bx, by, bw, bh)
                    _set_series_fill(cr, pal, ci, alpha=0.88)
                    cr.fill_preserve()
                    cr.set_source_rgba(*pal["ink"], 0.65 if pal["is_litho"] else 0.28)
                    cr.set_line_width(0.85)
                    cr.stroke()
                if is_stack_base:
                    last_slot_top_val = plot_v
                hit_regions.append(
                    {
                        "kind": "rect",
                        "role": "bar",
                        "curve_type": "bar",
                        "stacked_residual": False,
                        "series_idx": ci,
                        "rect": (bx, by, bw, bh),
                        "value": v,
                        "title": f"{fulls[i]} | {s['name']}",
                        "detail": f"bar={v:.2f}{s.get('unit', '')}",
                    }
                )
            cum_val = last_slot_top_val
            for ci in residual_stack_indices:
                s = series_list[ci]
                if i >= len(s["values"]) or s["values"][i] is None:
                    continue
                rv = abs(float(s["values"][i]))
                if rv <= 0.0:
                    continue
                y_bot = _project_y_px(cum_val, py0, ph, y_min, y_max, y_scale=y_scale) or y_zero
                y_top = _project_y_px(cum_val + rv, py0, ph, y_min, y_max, y_scale=y_scale)
                if y_top is None:
                    continue
                by = min(y_top, y_bot)
                bh = max(1.0, abs(y_bot - y_top))
                if is_obs:
                    _draw_optical_vbar(cr, last_slot_bx, by, bw, bh, ci, positive=True)
                else:
                    cr.rectangle(last_slot_bx, by, bw, bh)
                    _set_series_fill(cr, pal, ci, alpha=0.90)
                    cr.fill_preserve()
                    cr.set_source_rgba(*pal["ink"], 0.65 if pal["is_litho"] else 0.28)
                    cr.set_line_width(0.85)
                    cr.stroke()
                hit_regions.append(
                    {
                        "kind": "rect",
                        "role": "bar",
                        "curve_type": "bar",
                        "stacked_residual": True,
                        "series_idx": ci,
                        "rect": (last_slot_bx, by, bw, bh),
                        "value": rv,
                        "title": f"{fulls[i]} | {s['name']}",
                        "detail": f"stacked_bar={rv:.2f} (top={cum_val + rv:.2f})",
                    }
                )
                cum_val += rv

    for ci, (s, ct) in enumerate(zip(series_list, curve_types)):
        if ct == "bar":
            continue
        col = pal["series"][ci % len(pal["series"])]
        pts_opt: list[tuple[float, float, float] | None] = []
        for i in range(min(n, len(xs_opt))):
            if i >= len(s["values"]) or s["values"][i] is None or xs_opt[i] is None:
                pts_opt.append(None)
                continue
            v = float(s["values"][i])
            y_i = _project_y_px(v, py0, ph, y_min, y_max, y_scale=y_scale)
            pts_opt.append(None if y_i is None else (float(xs_opt[i]), y_i, v))

        if ct == "line":
            if is_obs:
                _draw_optical_line_series(cr, [None if p is None else (p[0], p[1]) for p in pts_opt], ci, line_width=2.4)
            else:
                cr.save()
                cr.set_source_rgb(*col)
                cr.set_line_width(2.0)
                pen_down = False
                for pt in pts_opt:
                    if pt is None:
                        pen_down = False
                        continue
                    if not pen_down:
                        cr.move_to(pt[0], pt[1])
                        pen_down = True
                    else:
                        cr.line_to(pt[0], pt[1])
                cr.stroke()
                cr.restore()
        elif ct == "step":
            if is_obs:
                _draw_optical_line_series(cr, [None if p is None else (p[0], p[1]) for p in pts_opt], ci, line_width=2.2, step_mode=True)
            else:
                cr.save()
                cr.set_source_rgb(*col)
                cr.set_line_width(2.0)
                prev_xy: tuple[float, float] | None = None
                for pt in pts_opt:
                    if pt is None:
                        prev_xy = None
                        continue
                    if prev_xy is None:
                        cr.move_to(pt[0], pt[1])
                    else:
                        cr.line_to(pt[0], prev_xy[1])
                        cr.line_to(pt[0], pt[1])
                    prev_xy = (pt[0], pt[1])
                cr.stroke()
                cr.restore()
        elif ct == "stick":
            if is_obs:
                for pt in pts_opt:
                    if pt is not None:
                        _draw_optical_stick_impulse(cr, pt[0], y_zero, pt[1], ci, highlight=True, series_idx=ci)
            else:
                cr.save()
                cr.set_source_rgb(*col)
                cr.set_line_width(2.0)
                for pt in pts_opt:
                    if pt is None:
                        continue
                    cr.move_to(pt[0], y_zero)
                    cr.line_to(pt[0], pt[1])
                cr.stroke()
                cr.restore()

        for i, pt in enumerate(pts_opt):
            if pt is None:
                continue
            xk, yk, v = pt
            if is_obs:
                if ct != "stick":
                    _draw_optical_node(cr, xk, yk, 5.0 if ct == "scatter" else 4.2, ci, ci, halo=(ct == "scatter"))
            else:
                _draw_marker(cr, xk, yk, 4.6 if ct == "scatter" else 3.8, ci, col, pal["plate"])
            hit_regions.append(
                {
                    "kind": "point",
                    "role": ct,
                    "curve_type": ct,
                    "series_idx": ci,
                    "cx": xk,
                    "cy": yk,
                    "r": 10.0,
                    "value": v,
                    "title": f"{fulls[i]} | {s['name']}",
                    "detail": f"{ct}={v:.2f}{s.get('unit', '')}",
                }
            )

    if x_curve is not None:
        _draw_numeric_x_axis(
            cr, px0, py0, pw, ph, x_min_n, x_max_n, str(x_curve.get("name") or "X"), pal,
            x_scale=x_scale_n, n_ticks=n_tx, ticks_per_label=tpl, axis_indent_px=indent_px,
            grid_x_style=str(opts.get("grid_x_style") or "none"), font_scale=font_scale,
        )
    else:
        _draw_x_category_labels(
            cr, cats, [float(x) for x in xs_opt if x is not None], py0 + ph, slot_w, pal,
            label_mode=str(opts.get("label_mode") or "near"), font_scale=font_scale,
        )


def _render_map(
    cr: cairo.Context,
    px0: float,
    py0: float,
    pw: float,
    ph: float,
    dataset: Mapping[str, Any],
    opts: Mapping[str, Any],
    pal: Mapping[str, Any],
    hit_regions: list[dict[str, Any]],
    font_scale: float,
) -> None:
    """5-Range Statistical Choropleth Model-Family Map + Vertical 5-Step Scale Key."""
    regions = list(dataset.get("family_regions") or [])
    by_fam = {r["family"]: r for r in regions}

    # Reserve right-hand column for classic 5-Range Vertical Scale Key (Chapter 6 Page 6-45)
    key_w = min(132.0, pw * 0.25)
    map_w = max(160.0, pw - key_w - 18.0)
    map_h = ph
    gap = 6.0

    # Balanced interlocking 7-region topological territory layout (normalized [x, y, w, h])
    layout: tuple[tuple[str, float, float, float, float], ...] = (
        ("Gemma", 0.00, 0.00, 0.38, 0.50),
        ("Qwen", 0.38, 0.00, 0.36, 0.50),
        ("Nemotron", 0.74, 0.00, 0.26, 0.34),
        ("Granite", 0.74, 0.34, 0.26, 0.33),
        ("Ministral", 0.00, 0.50, 0.34, 0.50),
        ("Llama / Tiny", 0.34, 0.50, 0.40, 0.50),
        ("Frontier / Other", 0.74, 0.67, 0.26, 0.33),
    )

    ramp = pal["map_ramp"]
    litho_hatches = ("stipple", "horiz", "diag_back", "diag_fwd", "solid")
    obs_band_tones = ("pink", "pink", "violet", "blue", "ok")
    is_obs = bool(pal.get("is_obsidian")) and not bool(pal.get("is_litho"))
    value_mode = str(opts.get("value_mode") or "actual")
    enhanced_3d = bool(opts.get("enhanced_3d", False))
    map_mode = str(opts.get("map_range_mode") or "auto_5band")
    obs_vals = [float(r["value"]) for r in regions if r.get("value") is not None]
    if map_mode == "auto_5band" and len(obs_vals) >= 2 and (max(obs_vals) - min(obs_vals)) > 1.0:
        r_lo, r_hi = min(obs_vals), max(obs_vals)
        r_span = max(1e-6, r_hi - r_lo)
        band_edges = [r_lo + (r_span * i / 5.0) for i in range(6)]
    else:
        r_lo, r_hi, r_span = 0.0, 100.0, 100.0
        band_edges = [0.0, 20.0, 40.0, 60.0, 80.0, 100.0]

    for fam, nx, ny, nw, nh in layout:
        rec = by_fam.get(fam) or {"family": fam, "model_count": 0, "n": 0, "graded": 0, "value": None, "phi4_pct": None}
        rx = px0 + nx * map_w + gap * 0.5
        ry = py0 + ny * map_h + gap * 0.5
        rw = max(24.0, nw * map_w - gap)
        rh = max(24.0, nh * map_h - gap)
        val = rec.get("value")

        if is_obs:
            if val is None:
                _draw_optical_map_tile(cr, rx, ry, rw, rh, "slate", band_frac=0.0, has_data=False)
                text_col = pal["muted"]
                val_col = pal["muted"]
            else:
                band = max(0, min(4, int(5.0 * (float(val) - r_lo) / max(1e-6, r_span))))
                btone = obs_band_tones[band]
                _draw_optical_map_tile(cr, rx, ry, rw, rh, btone, band_frac=(band + 1) / 5.0, has_data=True)
                text_col = pal["ink"]
                val_col = _resolve_optical_tone(btone)["text"]
        else:
            # Soft 3D elevation drop shadow when Enhanced 3D is active
            if enhanced_3d:
                cr.rectangle(rx + 4.0, ry + 4.0, rw, rh)
                cr.set_source_rgba(*pal["ink"], 0.20)
                cr.fill()

            # Chamfered territory plate
            ch = min(10.0, rw * 0.10, rh * 0.12)
            cr.new_sub_path()
            cr.move_to(rx + ch, ry)
            cr.line_to(rx + rw - ch, ry)
            cr.line_to(rx + rw, ry + ch)
            cr.line_to(rx + rw, ry + rh - ch)
            cr.line_to(rx + rw - ch, ry + rh)
            cr.line_to(rx + ch, ry + rh)
            cr.line_to(rx, ry + rh - ch)
            cr.line_to(rx, ry + ch)
            cr.close_path()

            if val is None:
                pat = _make_hatch_pattern("stipple", pal["muted"], pal["plate"], alpha=0.85)
                cr.set_source(pat if pat is not None else cairo.SolidPattern(*pal["plate"]))
                text_col = pal["muted"]
                val_col = pal["muted"]
            else:
                band = max(0, min(4, int(5.0 * (float(val) - r_lo) / max(1e-6, r_span))))
                col = ramp[band]
                if pal["is_litho"]:
                    pat = _make_hatch_pattern(litho_hatches[band], col, pal["plate"], alpha=0.95)
                    if pat is not None:
                        cr.set_source(pat)
                    else:
                        cr.set_source_rgb(*col)
                    text_col = (0.98, 0.99, 1.0) if band == 4 else pal["ink"]
                else:
                    cr.set_source_rgba(col[0], col[1], col[2], 0.88)
                    text_col = (0.98, 0.99, 1.0)
                val_col = text_col

            cr.fill_preserve()
            cr.set_source_rgba(*pal["ink"], 0.72 if pal["is_litho"] else 0.35)
            cr.set_line_width(1.2)
            cr.stroke()

        # Crisp region title, model count, and live metric (backing card on stippled No-Graded tiles)
        cx = rx + rw * 0.5
        cy = ry + rh * 0.5
        if val is None and not is_obs:
            pw_b = min(rw - 12.0, 118.0)
            ph_b = min(rh - 10.0, 44.0)
            cr.rectangle(cx - pw_b * 0.5, cy - ph_b * 0.5, pw_b, ph_b)
            cr.set_source_rgba(*pal["plate"], 0.92)
            cr.fill()
        _text(cr, _fit_text(cr, fam, max(24.0, rw - 14.0), 10.8 * font_scale), cx, cy - 14.0 * font_scale, size=10.8 * font_scale, bold=True, color=text_col, align="center", valign="middle")
        if val is not None:
            v_str = f"{float(val):.1f}%" if value_mode != "hide" else ""
            if v_str:
                _text(cr, v_str, cx, cy + 4.0 * font_scale, size=(15.5 if is_obs else 13.0) * font_scale, bold=True, color=val_col, align="center", valign="middle", mono=True)
            sub = f"{rec['model_count']}m · n={rec['graded']}" if is_obs else f"{rec['model_count']}m | n={rec['graded']}"
            if rec.get("phi4_pct") is not None and rh >= 74.0 and rw >= 145.0:
                sub += f" · Phi4 {rec['phi4_pct']:.0f}%" if is_obs else f" | Phi4 {rec['phi4_pct']:.0f}%"
            sub_fit = _fit_text(cr, sub, max(24.0, rw - 14.0), 8.4 * font_scale)
            _text(cr, sub_fit, cx, cy + 22.0 * font_scale, size=8.4 * font_scale, color=pal["muted"] if is_obs else text_col, alpha=0.92, align="center", valign="middle", mono=True)
            detail = f"Acc {float(val):.1f}% | {rec['correct']}/{rec['graded']} | {rec['model_count']} models ({', '.join(rec.get('models', [])[:3])})"
        else:
            cnt_txt = f"{rec['n']} ungraded" if rec.get("n", 0) > 0 else "Standby · No probes"
            cnt_fit = _fit_text(cr, cnt_txt, max(24.0, rw - 14.0), 8.6 * font_scale)
            _text(cr, cnt_fit, cx, cy + 6.0 * font_scale, size=8.6 * font_scale, color=text_col, align="center", valign="middle", mono=True)
            detail = f"{rec.get('model_count', 0)} models | {rec.get('n', 0)} ungraded events"

        hit_regions.append(
            {
                "kind": "rect",
                "rect": (rx, ry, rw, rh),
                "title": f"Family Region: {fam}",
                "detail": detail,
            }
        )

    # Vertical 5-Range Statistical Scale Bar (right side)
    kx = px0 + map_w + 18.0
    scale_hdr = "AUTO 5-BAND" if (is_obs and map_mode == "auto_5band" and r_span < 99.9) else ("ACCURACY SCALE" if is_obs else ("Auto 5-Band" if (map_mode == "auto_5band" and r_span < 99.9) else "Accuracy Scale"))
    _text(cr, scale_hdr, kx, py0 + 12.0, size=9.0 * font_scale, bold=True, color=pal["muted"] if is_obs else pal["ink"], mono=is_obs)
    ranges = tuple(f"{band_edges[4 - k]:.0f} - {band_edges[5 - k]:.0f}%" for k in range(5))
    box_h = min(30.0, (ph - 58.0) / 6.0)
    for k in range(5):
        band = 4 - k
        by = py0 + 24.0 + k * (box_h + 5.0)
        if is_obs:
            _optical_rrect(cr, kx, by, 18.0, box_h, 4.0)
            bt = _resolve_optical_tone(obs_band_tones[band])
            sg = cairo.LinearGradient(kx, by, kx + 18.0, by)
            sg.add_color_stop_rgba(0.0, *bt["dark"], 0.80)
            sg.add_color_stop_rgba(1.0, *bt["bright"], 0.96)
            cr.set_source(sg)
            cr.fill_preserve()
            cr.set_source_rgba(*bt["bright"], 0.65)
            cr.set_line_width(0.9)
            cr.stroke()
        else:
            cr.rectangle(kx, by, 20.0, box_h)
            col = ramp[band]
            if pal["is_litho"]:
                pat = _make_hatch_pattern(litho_hatches[band], col, pal["plate"], alpha=0.95)
                cr.set_source(pat if pat is not None else cairo.SolidPattern(*col))
            else:
                cr.set_source_rgba(col[0], col[1], col[2], 0.90)
            cr.fill_preserve()
            cr.set_source_rgba(*pal["ink"], 0.65)
            cr.set_line_width(0.9)
            cr.stroke()
        _text(cr, ranges[k], kx + 25.0, by + box_h * 0.5, size=8.8 * font_scale, color=pal["ink"], valign="middle", mono=True)

    # No-Data swatch at bottom of key
    nd_y = py0 + 24.0 + 5 * (box_h + 5.0) + 4.0
    if is_obs:
        _optical_rrect(cr, kx, nd_y, 18.0, box_h * 0.85, 4.0)
        cr.set_source_rgba(0.047, 0.063, 0.098, 0.80)
        cr.fill_preserve()
        cr.set_source_rgba(1.0, 1.0, 1.0, 0.22)
        cr.set_line_width(0.9)
        cr.set_dash([3.0, 2.0])
        cr.stroke()
        cr.set_dash([])
    else:
        cr.rectangle(kx, nd_y, 20.0, box_h * 0.85)
        pat_nd = _make_hatch_pattern("stipple", pal["muted"], pal["plate"], alpha=0.85)
        cr.set_source(pat_nd if pat_nd is not None else cairo.SolidPattern(*pal["plate"]))
        cr.fill_preserve()
        cr.set_source_rgba(*pal["ink"], 0.50)
        cr.set_line_width(0.8)
        cr.stroke()
    _text(cr, "No Graded", kx + 25.0, nd_y + box_h * 0.42, size=8.6 * font_scale, color=pal["muted"], valign="middle", mono=True)


# ---------------------------------------------------------------------------
# Public Unified Render & PNG Export API
# ---------------------------------------------------------------------------


def _draw_movable_legend_box(
    cr: cairo.Context,
    items: Sequence[tuple[str, int, str]],
    lx_raw: float,
    ly_raw: float,
    w: float,
    h: float,
    pal: Mapping[str, Any],
    font_scale: float,
    hit_regions: list[dict[str, Any]],
) -> None:
    """Draw a movable DR Graph floating legend card at `(legend_x, legend_y)` (frac [0..1] or px)."""
    if not items:
        return
    fs = 9.6 * font_scale
    cr.select_font_face("sans-serif", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_NORMAL)
    cr.set_font_size(fs)
    max_tw = max((cr.text_extents(lbl).width for lbl, _, _ in items), default=48.0)
    row_h = 15.5 * font_scale
    box_w = min(w * 0.45, max(88.0, max_tw + 32.0))
    box_h = len(items) * row_h + 12.0
    lx = (lx_raw * w) if 0.0 <= lx_raw <= 1.0 else lx_raw
    ly = (ly_raw * h) if 0.0 <= ly_raw <= 1.0 else ly_raw
    lx = max(14.0, min(w - box_w - 14.0, lx))
    ly = max(14.0, min(h - box_h - 14.0, ly))

    cr.save()
    cr.rectangle(lx, ly, box_w, box_h)
    cr.set_source_rgba(*pal["plate"], 0.94)
    cr.fill_preserve()
    cr.set_source_rgba(*pal["frame"], 0.72)
    cr.set_line_width(1.0)
    cr.stroke()
    for idx, (label, s_idx, kind) in enumerate(items):
        iy = ly + 7.0 + idx * row_h
        col = pal["series"][s_idx % len(pal["series"])]
        if kind == "line":
            cr.set_source_rgb(*col)
            cr.set_line_width(2.0)
            cr.move_to(lx + 7.0, iy + 5.0)
            cr.line_to(lx + 19.0, iy + 5.0)
            cr.stroke()
            _draw_marker(cr, lx + 13.0, iy + 5.0, 2.8, s_idx, col, pal["plate"])
        else:
            cr.rectangle(lx + 7.0, iy + 1.0, 10.0, 8.5)
            _set_series_fill(cr, pal, s_idx, alpha=0.95)
            cr.fill_preserve()
            cr.set_source_rgba(*pal["ink"], 0.55)
            cr.set_line_width(0.8)
            cr.stroke()
        fitted = _fit_text(cr, label, max(32.0, box_w - 28.0), fs)
        _text(cr, fitted, lx + 22.0, iy + 8.5, size=fs, color=pal["ink"])
    cr.restore()
    hit_regions.append(
        {
            "kind": "rect",
            "role": "legend",
            "rect": (lx, ly, box_w, box_h),
            "title": "Movable Legend",
            "detail": f"({lx:.1f}, {ly:.1f}) | {len(items)} series",
        }
    )


def render_graph_gallery(
    cr: cairo.Context,
    width: float,
    height: float,
    dataset: Mapping[str, Any],
    opts: Mapping[str, Any] | None = None,
    *,
    theme: Mapping[str, Any] | None = None,
    app_look: str | None = None,
    font_scale: float = 1.0,
    hit_regions: list[dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    """Render any of the 10 GEM Graph + extended DR Graph types onto a Cairo context."""
    cfg = normalize_graph_prefs(opts)
    # Forward non-default Tier-3 & DR Graph options without altering DEFAULT_GRAPH_PREFS keys
    if isinstance(opts, Mapping):
        for opt_k in (
            "baseline_value",
            "tau_threshold",
            "axis_indent",
            "legend_x",
            "legend_y",
        ):
            if opt_k in opts:
                cfg[opt_k] = _opt_float(opts.get(opt_k))
        for raw_k in (
            "isotype_symbol",
            "start_mode",
            "sort_order",
            "y_scale",
            "x_scale",
            "ticks_per_label",
            "periodic_axis_mode",
            "period_start",
            "period_count",
            "curve_types",
            "bar_cluster_count",
            "x_axis_curve",
            "text_lines",
            "annotations",
        ):
            if raw_k in opts:
                cfg[raw_k] = opts.get(raw_k)

    dataset = apply_data_window_transforms(dataset, cfg)

    # Apply DR Graph 7-mode periodic calendar axis when requested
    per_mode = str(cfg.get("periodic_axis_mode") or "").strip().lower()
    if per_mode in PERIODIC_AXIS_MODES:
        cnt = int(cfg["period_count"]) if cfg.get("period_count") is not None else len(dataset.get("categories") or ())
        if cnt > 0:
            per_labels = generate_periodic_axis_labels(per_mode, cfg.get("period_start", 0), cnt)
            dataset = dict(dataset)
            dataset["categories"] = per_labels
            dataset["full_labels"] = list(per_labels)

    pal = _resolve_palette(cfg, theme=theme, app_look=app_look)
    regions: list[dict[str, Any]] = hit_regions if hit_regions is not None else []
    regions.clear()

    w, h = max(120.0, float(width)), max(120.0, float(height))
    fs = max(0.8, min(1.4, float(font_scale)))
    cr.set_antialias(cairo.ANTIALIAS_BEST)
    if bool(cfg.get("magnify_2x", False)):
        cr.save()
        cr.scale(1.65, 1.65)
        w = w / 1.65
        h = h / 1.65

    gtype = cfg["graph_type"]
    if gtype in ("line", "vbar", "line_bar") and cfg.get("curve_types"):
        gtype = "mixed"
    spec = GEM_ALL_GRAPH_BY_ID[gtype]
    is_structured_plate = gtype in ("topology", "automaton", "epistemic_tiers", "slice_matrix")
    is_obs = bool(pal.get("is_obsidian")) and not bool(pal.get("is_litho"))

    if is_obs:
        frame_geo = _draw_obsidian_studio_frame(cr, w, h, dataset, spec.label, fs=fs)
        pad = frame_geo["pad_x"]
        title_x = pad
        legend_y = frame_geo["legend_y"]
        stage_x = frame_geo["stage_x"]
        stage_w = frame_geo["stage_w"]
        stage_bottom = frame_geo["stage_bottom"]
    else:
        # Classic archival Litho Plate '87 or light desktop frame
        cr.set_source_rgb(*pal["bg"])
        cr.rectangle(0.0, 0.0, w, h)
        cr.fill()

        pad = 12.0
        cr.rectangle(pad, pad, w - 2 * pad, h - 2 * pad)
        cr.set_source_rgb(*pal["plate"])
        cr.fill_preserve()
        cr.set_source_rgba(*pal["frame"], 0.88 if pal["is_litho"] else 0.45)
        cr.set_line_width(1.5 if pal["is_litho"] else 1.0)
        cr.stroke()

        if pal["is_litho"]:
            cr.rectangle(pad + 3.5, pad + 3.5, w - 2 * (pad + 3.5), h - 2 * (pad + 3.5))
            cr.set_source_rgba(*pal["frame"], 0.34)
            cr.set_line_width(0.75)
            cr.stroke()

        title_x = pad + 18.0
        title_y = pad + 26.0 * fs
        title_str = f"{dataset.get('title') or 'GEM Telemetry'}  ·  {spec.label}"
        _text(cr, title_str, title_x, title_y, size=13.0 * fs, bold=True, color=pal["ink"])

        sub_parts = [str(dataset.get("subtitle") or "")]
        if cfg["enhanced_3d"] and gtype in ("pie", "area", "vbar", "hbar", "line_bar", "map"):
            sub_parts.append("Enhanced 3D")
        if pal["is_litho"]:
            sub_parts.append("Litho Hatch '87")
        sub_str = " | ".join(p for p in sub_parts if p)
        _text(cr, _fit_text(cr, sub_str, max(120.0, w - 2 * pad - 36.0), 9.6 * fs), title_x, title_y + 16.0 * fs, size=9.6 * fs, color=pal["muted"], mono=True)
        legend_y = title_y + 24.0 * fs
        stage_x = pad
        stage_w = w - 2 * pad
        stage_bottom = h - pad

    # Empty standby state (zero fabricated data; text_only & structured plates render directly!)
    if not dataset.get("has_data") and gtype != "text_only" and not is_structured_plate:
        if is_obs:
            _draw_glass_panel(cr, stage_x, legend_y + 6.0, stage_w, max(60.0, stage_bottom - legend_y - 10.0))
        cy = (legend_y + stage_bottom) * 0.5
        _text(cr, "Standby: No Live Telemetry in Active Lens", w * 0.5, cy - 10.0, size=13.0 * fs, bold=True, color=pal["ink"], align="center")
        _text(
            cr,
            "Run a probe, evaluation, or switch session in Dashboard to populate all 10 live graphs.",
            w * 0.5,
            cy + 14.0,
            size=10.2 * fs,
            color=pal["muted"],
            align="center",
        )
        return regions

    # Build legend items for Cartesian charts (supports movable legend `(legend_x, legend_y)`)
    legend_h = 0.0
    has_movable_legend = cfg.get("legend_x") is not None and cfg.get("legend_y") is not None
    leg_items: list[tuple[str, int, str]] = []
    if gtype in ("line", "area", "vbar", "hbar", "line_bar", "bar_3d", "step", "stick", "mixed") and cfg["label_mode"] != "hide":
        stacked = cfg["bar_mode"] == "stacked" and gtype in ("vbar", "hbar", "area")
        s_src = list(dataset.get("stacked_series") or dataset.get("series") or [])[:4] if stacked else list(dataset.get("series") or [])[:5]
        if gtype in ("vbar", "hbar"):
            s_src = s_src[: (3 if stacked else 2)]
        elif gtype in ("line", "area", "bar_3d"):
            s_src = s_src[:3]
        if gtype == "line_bar":
            role_bars = [s for s in s_src if s.get("role") == "bar"]
            role_lines = [s for s in s_src if s.get("role") == "line"]
            if role_bars and role_lines:
                for i, s in enumerate(role_bars):
                    leg_items.append((str(s["name"]), i, "box"))
                leg_items.append((str(role_lines[0]["name"]), len(role_bars), "line"))
            elif len(s_src) >= 2:
                for i, s in enumerate(s_src[:-1]):
                    leg_items.append((str(s["name"]), i, "box"))
                leg_items.append((str(s_src[-1]["name"]), len(s_src) - 1, "line"))
            elif s_src:
                leg_items.append((str(s_src[0]["name"]), 0, "box"))
                leg_items.append(("Cohort Mean", 1, "line"))
        elif gtype == "mixed":
            ctypes = list(cfg.get("curve_types") or [])
            _, y_sers = _extract_x_axis_curve(s_src, cfg)
            for i, s in enumerate(y_sers[:5]):
                ct = str(ctypes[i] if i < len(ctypes) else ("bar" if i == 0 else "line")).lower()
                leg_items.append((str(s["name"]), i, "box" if ct == "bar" else "line"))
        else:
            kind = "line" if gtype in ("line", "step", "stick") else "box"
            for i, s in enumerate(s_src):
                leg_items.append((str(s["name"]), i, kind))
        if not has_movable_legend:
            legend_h = _draw_legend_strip(cr, leg_items, title_x, legend_y, max(120.0, stage_w - 8.0), pal, font_scale=fs)

    # Frosted smoked-glass plot stage panel in Obsidian Optical mode
    stage_top = legend_y + legend_h + (6.0 if is_obs else 10.0)
    stage_h = max(84.0, stage_bottom - stage_top)
    if is_obs:
        _draw_glass_panel(cr, stage_x, stage_top, stage_w, stage_h, radius=14.0)

    # Plot rectangle inside glass stage
    if is_structured_plate:
        px0 = stage_x + 8.0
        py0 = stage_top + 6.0
        pw = max(100.0, stage_w - 16.0)
        ph = max(80.0, stage_h - 12.0)
    elif is_obs:
        left_m = 62.0 if gtype in ("line", "area", "scatter", "vbar", "line_bar", "bar_3d", "deviation_bar", "step", "stick", "mixed") else 24.0
        right_m = 26.0
        top_m = 22.0
        bot_m = 56.0 if gtype in ("line", "area", "vbar", "line_bar", "bar_3d", "deviation_bar", "step", "stick", "mixed") else (46.0 if gtype in ("scatter", "symbol") else 26.0)
        px0 = stage_x + left_m
        py0 = stage_top + top_m
        pw = max(100.0, stage_w - left_m - right_m)
        ph = max(80.0, stage_h - top_m - bot_m)
    else:
        left_m = 56.0 if gtype in ("line", "area", "scatter", "vbar", "line_bar", "bar_3d", "deviation_bar", "step", "stick", "mixed") else 22.0
        right_m = 24.0
        bot_m = 62.0 if gtype in ("line", "area", "vbar", "line_bar", "bar_3d", "deviation_bar", "step", "stick", "mixed") else (46.0 if gtype in ("scatter", "symbol") else 28.0)
        px0 = pad + left_m
        py0 = stage_top
        pw = max(100.0, w - pad - right_m - px0)
        ph = max(80.0, h - pad - bot_m - py0)

    dispatch = {
        "pie": _render_pie,
        "line": _render_line,
        "area": _render_area,
        "scatter": _render_scatter,
        "vbar": _render_vbar,
        "hbar": _render_hbar,
        "line_bar": _render_line_bar,
        "bar_3d": _render_bar_3d,
        "symbol": _render_symbol,
        "map": _render_map,
        "deviation_bar": _render_deviation_bar,
        "step": _render_step,
        "stick": _render_stick,
        "text_only": _render_text_only,
        "mixed": _render_mixed,
        "topology": _render_plate_topology,
        "automaton": _render_plate_automaton,
        "epistemic_tiers": _render_plate_epistemic_tiers,
        "slice_matrix": _render_plate_slice_matrix,
    }
    dispatch[gtype](cr, px0, py0, pw, ph, dataset, cfg, pal, regions, fs)

    if has_movable_legend and leg_items:
        _draw_movable_legend_box(
            cr, leg_items, float(cfg["legend_x"]), float(cfg["legend_y"]), w, h, pal, fs, regions
        )

    # Single-chart interactive DR Graph annotations overlay
    single_anns = list(cfg.get("annotations") or ()) + [
        a for a in (dataset.get("annotations") or ()) if a not in (cfg.get("annotations") or ())
    ]
    if single_anns:
        _render_annotations_overlay(cr, single_anns, w, h, pal, min_y=pad + 18.0, hit_regions=regions)

    if bool(cfg.get("magnify_2x", False)):
        cr.restore()
    return regions


def hit_test_regions(x: float, y: float, regions: Sequence[Mapping[str, Any]]) -> dict[str, Any] | None:
    """Return the topmost hit region under cursor ``(x, y)``."""
    for reg in reversed(regions):
        kind = reg.get("kind")
        if kind == "rect":
            rx, ry, rw, rh = reg["rect"]
            if rx <= x <= rx + rw and ry <= y <= ry + rh:
                return dict(reg)
        elif kind == "point":
            dx = x - float(reg["cx"])
            dy = y - float(reg["cy"])
            if dx * dx + dy * dy <= float(reg["r"]) ** 2:
                return dict(reg)
        elif kind == "pie":
            dx = x - float(reg["cx"])
            dy = (y - float(reg["cy"])) / max(0.2, float(reg.get("tilt", 1.0)))
            dist = math.hypot(dx, dy)
            if dist <= float(reg["r"]):
                ang = math.atan2(dy, dx)
                a0, a1 = float(reg["a0"]), float(reg["a1"])
                while ang < a0:
                    ang += 2.0 * math.pi
                while ang > a0 + 2.0 * math.pi:
                    ang -= 2.0 * math.pi
                if a0 <= ang <= a1:
                    return dict(reg)
    return None


def export_graph_png(
    out_path: str | Path,
    dataset: Mapping[str, Any],
    opts: Mapping[str, Any] | None = None,
    *,
    width: int = 1280,
    height: int = 760,
    scale: int = 2,
    theme: Mapping[str, Any] | None = None,
    app_look: str | None = None,
) -> Path:
    """Export the active graph as a crisp 2x HiDPI PNG figure."""
    p = Path(out_path).expanduser()
    p.parent.mkdir(parents=True, exist_ok=True)
    sc = max(1, int(scale))
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, int(width) * sc, int(height) * sc)
    surf.set_device_scale(float(sc), float(sc))
    cr = cairo.Context(surf)
    render_graph_gallery(cr, float(width), float(height), dataset, opts, theme=theme, app_look=app_look)
    surf.write_to_png(str(p))
    return p


# ---------------------------------------------------------------------------
# GTK3 Dedicated Full-Panel App: GemGraphGalleryView (Lazy GTK Import)
# ---------------------------------------------------------------------------


def _import_gtk():
    import gi

    gi.require_version("Gtk", "3.0")
    gi.require_version("Gdk", "3.0")
    from gi.repository import Gdk, Gtk

    return Gtk, Gdk


class GemGraphGalleryView:
    """Dedicated full-panel interactive 10-Type Graph Gallery app for GEM Workbench."""

    def __init__(
        self,
        *,
        get_graph_prefs: Callable[[], dict[str, Any]],
        on_update_graph_prefs: Callable[[dict[str, Any]], dict[str, Any]],
        get_app_look: Callable[[], str],
        on_export_png: Callable[[], None] | None = None,
        on_open_in_wordchart: Callable[[str, str], None] | None = None,
        on_open_in_decks: Callable[[str, str], None] | None = None,
    ) -> None:
        Gtk, Gdk = _import_gtk()
        self._Gtk = Gtk
        self._Gdk = Gdk
        self._get_graph_prefs = get_graph_prefs
        self._on_update_graph_prefs = on_update_graph_prefs
        self._get_app_look = get_app_look
        self._on_export_png = on_export_png
        self._on_open_in_wordchart = on_open_in_wordchart
        self._on_open_in_decks = on_open_in_decks

        self._theme: dict[str, Any] = {}
        self._font_scale: float = 1.0
        self._events: list[dict[str, Any]] = []
        self._live_hud: LiveHudTracker | None = None
        self._session_id: str = ""
        self._csv_dataset: dict[str, Any] | None = None
        self._uniform_override: tuple[dict[str, Any], str | None] | None = None
        self._dataset: dict[str, Any] = extract_graph_dataset([], None, "models_accuracy")
        self._recommendation: dict[str, Any] = recommend_graph_type(self._dataset)
        self._hit_regions: list[dict[str, Any]] = []
        self._gallery_tile_btns: dict[str, Any] = {}
        self._gallery_rec_lbls: dict[str, Any] = {}
        self._opt_widgets: dict[str, Any] = {}
        self._suppress = False
        self._open_popovers: list[Any] = []

        self.widget = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)

        # ---- Top 1-Line Control Bar ----
        bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        bar.get_style_context().add_class("gem-gg-bar")

        # 1. Iconic 2x5 Visual Gallery Menu Button
        self.gallery_btn = Gtk.Button()
        self.gallery_btn.set_can_focus(False)
        self.gallery_btn.get_style_context().add_class("gem-gg-btn")
        self.gallery_btn.get_style_context().add_class("gem-gg-btn-active")
        self.gallery_btn.set_tooltip_text("Open the 10-Type Visual Graph Gallery")
        g_inner = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self._gallery_btn_icon = Gtk.Image()
        self._gallery_btn_lbl = Gtk.Label(label="Line and Bar ▾")
        g_inner.pack_start(self._gallery_btn_icon, False, False, 0)
        g_inner.pack_start(self._gallery_btn_lbl, False, False, 0)
        self.gallery_btn.add(g_inner)
        self.gallery_btn.connect("clicked", lambda *_: self._open_gallery_popover())
        bar.pack_start(self.gallery_btn, False, False, 0)

        # 2. Live Dataset Lens Dropdown + Uniform Tomography Plates Picker
        self.dataset_combo = Gtk.ComboBoxText()
        for ds in GEM_GRAPH_DATASETS:
            self.dataset_combo.append(ds.id, ds.label)
        self.dataset_combo.set_active_id("models_accuracy")
        self.dataset_combo.set_tooltip_text("Choose which live SHA-384 telemetry lens to project")
        self.dataset_combo.connect("changed", self._on_dataset_changed)
        bar.pack_start(self.dataset_combo, False, False, 0)

        self.plates_btn = Gtk.Button(label="Uniform Catalog ▾")
        self.plates_btn.set_can_focus(False)
        self.plates_btn.get_style_context().add_class("gem-gg-btn")
        self.plates_btn.set_tooltip_text("Load any uniform Nuclide Research Plate, Sweep, or Dashboard Diagnostic view, or export the full SHA-384 bundle")
        self.plates_btn.connect("clicked", lambda *_: self._open_plates_popover())
        bar.pack_start(self.plates_btn, False, False, 0)

        # 3. Quick Standard 2D / Enhanced 3D Toggle
        self.btn_3d = Gtk.ToggleButton(label="3D")
        self.btn_3d.set_can_focus(False)
        self.btn_3d.get_style_context().add_class("gem-gg-btn")
        self.btn_3d.set_tooltip_text("Toggle Standard 2D vs. Enhanced 3D extrusion depth")
        self.btn_3d.connect("toggled", self._on_3d_toggled)
        bar.pack_start(self.btn_3d, False, False, 0)

        # 4. Classic Graph Options Popover Button + Ch. 5 Data Window & Magnify
        self.options_btn = Gtk.Button(label="Options ▾")
        self.options_btn.set_can_focus(False)
        self.options_btn.get_style_context().add_class("gem-gg-btn")
        self.options_btn.set_tooltip_text("Axis Bounds, Crossings, X/Y Grid, Stacked, 100% Norm, Pie <5%, Map Ranges")
        self.options_btn.connect("clicked", lambda *_: self._open_options_popover())
        bar.pack_start(self.options_btn, False, False, 0)

        self.data_btn = Gtk.ToggleButton(label="Data")
        self.data_btn.set_can_focus(False)
        self.data_btn.get_style_context().add_class("gem-gg-btn")
        self.data_btn.set_tooltip_text("Toggle Chapter 5 Data Window (Plot/Don't Plot rows & series, Flip Data, Import CSV)")
        self.data_btn.connect("toggled", self._on_data_drawer_toggled)
        bar.pack_start(self.data_btn, False, False, 0)

        self.magnify_btn = Gtk.ToggleButton(label="Magnify")
        self.magnify_btn.set_can_focus(False)
        self.magnify_btn.get_style_context().add_class("gem-gg-btn")
        self.magnify_btn.set_tooltip_text("Toggle Chapter 5 Magnify 2x quadrant zoom")
        self.magnify_btn.connect("toggled", lambda b: (not self._suppress) and self._update_opt(magnify_2x=bool(b.get_active())))
        bar.pack_start(self.magnify_btn, False, False, 0)

        self.export_gem_img_btn = Gtk.Button(label=".GEM/.IMG")
        self.export_gem_img_btn.set_can_focus(False)
        self.export_gem_img_btn.get_style_context().add_class("gem-gg-btn")
        self.export_gem_img_btn.set_tooltip_text("Export authentic 0xFFFF .GEM VDI vector chart and 4-plane .IMG RLE raster chart")
        self.export_gem_img_btn.connect("clicked", lambda *_: self.export_gem_and_img())
        bar.pack_end(self.export_gem_img_btn, False, False, 0)

        # 5. Right-aligned Export PNG + Open in Wordchart / Decks handoff
        self.export_btn = Gtk.Button(label="Export PNG")
        self.export_btn.set_can_focus(False)
        self.export_btn.get_style_context().add_class("gem-gg-btn")
        self.export_btn.set_tooltip_text("Export crisp 2x HiDPI PNG figure")
        self.export_btn.connect("clicked", lambda *_: self._on_export_png and self._on_export_png())
        bar.pack_end(self.export_btn, False, False, 0)

        if self._on_open_in_decks is not None:
            self.decks_btn = Gtk.Button(label="-> Decks")
            self.decks_btn.set_can_focus(False)
            self.decks_btn.get_style_context().add_class("gem-gg-btn")
            self.decks_btn.set_tooltip_text("Append this live chart directly into Presentation Decks")
            self.decks_btn.connect(
                "clicked",
                lambda *_: self._on_open_in_decks(
                    self._current_opts()["graph_type"],
                    self._current_opts()["dataset"],
                ),
            )
            bar.pack_end(self.decks_btn, False, False, 0)

        if self._on_open_in_wordchart is not None:
            self.wordchart_btn = Gtk.Button(label="-> Wordchart")
            self.wordchart_btn.set_can_focus(False)
            self.wordchart_btn.get_style_context().add_class("gem-gg-btn")
            self.wordchart_btn.set_tooltip_text("Embed this live chart beside a structured Wordchart brief")
            self.wordchart_btn.connect(
                "clicked",
                lambda *_: self._on_open_in_wordchart(
                    self._current_opts()["graph_type"],
                    self._current_opts()["dataset"],
                ),
            )
            bar.pack_end(self.wordchart_btn, False, False, 0)

        self.widget.pack_start(bar, False, False, 0)

        # ---- Main Area: Collapsible Chapter 5 Data Window + Full-Bleed Canvas ----
        main_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)

        self.data_drawer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.data_drawer.set_size_request(218, -1)
        self.data_drawer.set_border_width(8)
        self.data_drawer.set_no_show_all(True)
        dw_hdr = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
        dw_hdr.pack_start(Gtk.Label(label="Data Window", xalign=0), True, True, 0)
        self.flip_btn = Gtk.ToggleButton(label="Flip Data")
        self.flip_btn.set_can_focus(False)
        self.flip_btn.get_style_context().add_class("gem-gg-btn")
        self.flip_btn.set_tooltip_text("Transpose rows and columns (Chapter 5 Flip Data)")
        self.flip_btn.connect("toggled", lambda b: (not self._suppress) and self._update_opt(flip_data=bool(b.get_active())))
        dw_hdr.pack_end(self.flip_btn, False, False, 0)
        self.data_drawer.pack_start(dw_hdr, False, False, 0)

        csv_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
        btn_csv = Gtk.Button(label="Import .CSV")
        btn_csv.set_can_focus(False)
        btn_csv.get_style_context().add_class("gem-gg-btn")
        btn_csv.connect("clicked", lambda *_: self._import_csv_dialog())
        btn_clr_csv = Gtk.Button(label="Live")
        btn_clr_csv.set_can_focus(False)
        btn_clr_csv.get_style_context().add_class("gem-gg-btn")
        btn_clr_csv.set_tooltip_text("Return to live GEM telemetry")
        btn_clr_csv.connect("clicked", lambda *_: self._clear_csv_import())
        csv_row.pack_start(btn_csv, True, True, 0)
        csv_row.pack_start(btn_clr_csv, False, False, 0)
        self.data_drawer.pack_start(csv_row, False, False, 0)

        self.data_checks_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
        dw_scroll = Gtk.ScrolledWindow()
        dw_scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        dw_scroll.add(self.data_checks_box)
        self.data_drawer.pack_start(dw_scroll, True, True, 0)
        main_row.pack_start(self.data_drawer, False, False, 0)

        # ---- Full-Bleed PyCairo Chart Canvas ----
        self.canvas = Gtk.DrawingArea()
        self.canvas.set_size_request(320, 260)
        self.canvas.add_events(
            Gdk.EventMask.POINTER_MOTION_MASK
            | Gdk.EventMask.LEAVE_NOTIFY_MASK
            | Gdk.EventMask.BUTTON_PRESS_MASK
        )
        self.canvas.connect("draw", self._on_draw)
        self.canvas.connect("motion-notify-event", self._on_motion)
        self.canvas.connect("leave-notify-event", self._on_leave)
        self.canvas.connect("button-press-event", self._on_click)
        main_row.pack_start(self.canvas, True, True, 0)
        self.widget.pack_start(main_row, True, True, 0)

        # ---- Quiet Live Hover & Advisory Readout Strip ----
        self.readout_lbl = Gtk.Label(label="", xalign=0)
        self.readout_lbl.get_style_context().add_class("gem-gg-readout")
        self.widget.pack_end(self.readout_lbl, False, False, 0)

        self._sync_controls()

    def _current_opts(self) -> dict[str, Any]:
        return normalize_graph_prefs(self._get_graph_prefs())

    def _update_opt(self, **kwargs: Any) -> dict[str, Any]:
        updated = self._on_update_graph_prefs(dict(kwargs))
        if "dataset" in kwargs:
            self._rebuild_dataset()
        self._sync_controls()
        self.canvas.queue_draw()
        return updated

    def set_theme(self, theme: Mapping[str, Any]) -> None:
        self._theme = dict(theme)
        self.canvas.queue_draw()

    def set_font_scale(self, scale: float) -> None:
        self._font_scale = max(0.8, min(1.4, float(scale)))
        self.canvas.queue_draw()

    def refresh_look(self) -> None:
        self._sync_controls()
        self.canvas.queue_draw()

    def set_telemetry(
        self,
        events: Sequence[Mapping[str, Any]],
        live_hud: LiveHudTracker | None,
        *,
        session_id: str = "",
    ) -> None:
        self._events = list(events)
        self._live_hud = live_hud
        self._session_id = str(session_id or "")
        self._rebuild_dataset()
        self._sync_controls()
        self.canvas.queue_draw()

    def _rebuild_dataset(self) -> None:
        if self._uniform_override is not None:
            self._dataset = dict(self._uniform_override[0])
        elif self._csv_dataset is not None:
            self._dataset = dict(self._csv_dataset)
        else:
            opts = self._current_opts()
            self._dataset = extract_graph_dataset(
                self._events,
                self._live_hud,
                opts["dataset"],
                session_id=self._session_id,
            )
        self._recommendation = recommend_graph_type(self._dataset)
        self._rebuild_data_drawer()

    def load_uniform_dataset(self, dataset: Mapping[str, Any], graph_type: str | None = None) -> None:
        """Load any uniform SHA-384 sealed dataset or Tomography Plate directly into Native Graphs."""
        sealed = seal_uniform_graph_dataset(dataset) if dataset.get("contract") != UNIFORM_GRAPH_CONTRACT else dict(dataset)
        gtype = graph_type or sealed.get("recommended_graph_type")
        if gtype and str(gtype) not in GEM_ALL_GRAPH_BY_ID:
            gtype = None
        self._uniform_override = (sealed, str(gtype) if gtype else None)
        self._dataset = sealed
        self._recommendation = recommend_graph_type(self._dataset)
        if gtype:
            self._update_opt(graph_type=str(gtype))
        else:
            self._sync_controls()
            self.canvas.queue_draw()

    def clear_uniform_dataset(self) -> None:
        """Return Native Graphs to live telemetry dataset projection."""
        self._uniform_override = None
        self._rebuild_dataset()
        self._sync_controls()
        self.canvas.queue_draw()

    def export_uniform_bundle(self, out_dir: Path | None = None) -> dict[str, Any]:
        """Export all uniform plates, sweeps, and live telemetry lenses at 2x Retina with SHA-384 MANIFEST.json."""
        sid = (self._session_id or "live").replace("/", "_")
        dest = out_dir or (Path.home() / ".local" / "share" / "gem-exports" / f"uniform_graphs_{sid}")
        manifest = export_uniform_graphs_bundle(
            dest,
            self._events,
            live_hud=self._live_hud,
            session_id=self._session_id or "live",
            scale=2,
        )
        self.readout_lbl.set_text(
            f"Exported {manifest['count']} uniform 2x Retina PNGs -> {dest}  |  MANIFEST SHA-384: {manifest['manifest_sha384'][:16]}"
        )
        return manifest

    def export_math_proof_certificate(self, out_path: Path | None = None) -> dict[str, Any]:
        """Export SHA-384 sealed Math Proof Certificate (SymPy UGM-1..UGM-20 + C99 fixed-point parity)."""
        from .gem_graph_math import build_math_proof_certificate

        sid = (self._session_id or "live").replace("/", "_")
        dest = out_path or (Path.home() / ".local" / "share" / "gem-exports" / f"math_proof_certificate_{sid}.json")
        dest.parent.mkdir(parents=True, exist_ok=True)
        cert = build_math_proof_certificate(self._events, session_id=self._session_id or "live", run_sympy=True)
        dest.write_text(json.dumps(cert, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        sym = cert.get("sympy") or {}
        c99 = cert.get("c99_fixed_point_parity") or {}
        self.readout_lbl.set_text(
            f"Exported Math Proof Cert ({sym.get('n_proved', 0)}/{sym.get('n_theorems', 0)} SymPy, "
            f"C99={'OK' if c99.get('parity_ok') else 'Py-only'}) -> {dest} | SHA-384: {cert['certificate_sha384'][:16]}"
        )
        return cert

    def _open_plates_popover(self) -> None:
        """Open popover listing all Tomography Plates, Sweeps, Dashboard Diagnostics, & SHA-384 bundle export."""
        from .gem_tomography_engine import build_tomography_snapshot, get_architecture_atlas

        Gtk = self._Gtk
        pop = Gtk.Popover.new(self.plates_btn)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        box.set_border_width(10)

        hdr = Gtk.Label(label="Uniform Native Graphs Catalog (Nuclide Optical Studio)", xalign=0)
        hdr.get_style_context().add_class("gem-os-app-label")
        box.pack_start(hdr, False, False, 2)

        top_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        btn_live = Gtk.Button(label="<- Live Telemetry Lens")
        btn_live.set_can_focus(False)
        btn_live.get_style_context().add_class("gem-gg-btn")
        btn_live.connect("clicked", lambda _b, p=pop: (p.popdown(), self.clear_uniform_dataset()))
        btn_bundle = Gtk.Button(label="Export All (SHA-384)")
        btn_bundle.set_can_focus(False)
        btn_bundle.get_style_context().add_class("gem-gg-btn")
        btn_bundle.get_style_context().add_class("gem-gg-btn-active")
        btn_bundle.connect("clicked", lambda _b, p=pop: (p.popdown(), self.export_uniform_bundle()))
        top_row.pack_start(btn_live, True, True, 0)
        top_row.pack_end(btn_bundle, False, False, 0)
        box.pack_start(top_row, False, False, 3)

        snap = build_tomography_snapshot(self._events, live_hud=self._live_hud, session_id=self._session_id or "live")
        atlas = get_architecture_atlas()

        for pspec in TOMOGRAPHY_PLATE_SPECS:
            b = Gtk.Button(label=f"[Plate · {pspec.category}] {pspec.title}")
            b.set_can_focus(False)
            b.get_style_context().add_class("gem-gg-btn")
            b.connect(
                "clicked",
                lambda _b, pid=pspec.id, gt=pspec.graph_type, p=pop: (
                    p.popdown(),
                    self.load_uniform_dataset(collect_tomography_plate(pid, snapshot=snap, atlas=atlas), graph_type=gt),
                ),
            )
            box.pack_start(b, False, False, 0)

        for sspec in TOMOGRAPHY_SWEEP_SPECS:
            b = Gtk.Button(label=f"[Sweep] {sspec.title}")
            b.set_can_focus(False)
            b.get_style_context().add_class("gem-gg-btn")
            b.connect(
                "clicked",
                lambda _b, sid=sspec.id, gt=sspec.graph_type, p=pop: (
                    p.popdown(),
                    self.load_uniform_dataset(collect_tomography_sweep_graph(sid, snapshot=snap), graph_type=gt),
                ),
            )
            box.pack_start(b, False, False, 0)

        dash_builders = {
            "optics_simplex": lambda: collect_optics_simplex_graph(self._events, session_id=self._session_id or "live"),
            "optics_trajectory": lambda: collect_optics_trajectory_graph(self._events, session_id=self._session_id or "live"),
            "sunburst_outcomes": lambda: collect_sunburst_outcomes_graph(self._events, session_id=self._session_id or "live"),
        }
        for dspec in UNIFORM_DASHBOARD_SPECS:
            if dspec.id not in dash_builders:
                continue
            b = Gtk.Button(label=f"[Diagnostics] {dspec.title}")
            b.set_can_focus(False)
            b.get_style_context().add_class("gem-gg-btn")
            b.connect(
                "clicked",
                lambda _b, fn=dash_builders[dspec.id], gt=dspec.graph_type, p=pop: (
                    p.popdown(),
                    self.load_uniform_dataset(fn(), graph_type=gt),
                ),
            )
            box.pack_start(b, False, False, 0)

        from .gem_uniform_graphs import collect_math_plate

        for mspec in UNIFORM_MATH_SPECS:
            b = Gtk.Button(label=f"[Math · {mspec.category}] {mspec.title}")
            b.set_can_focus(False)
            b.get_style_context().add_class("gem-gg-btn")
            b.connect(
                "clicked",
                lambda _b, mid=mspec.id, gt=mspec.graph_type, p=pop: (
                    p.popdown(),
                    self.load_uniform_dataset(
                        collect_math_plate(mid, events=self._events, session_id=self._session_id or "live"),
                        graph_type=gt,
                    ),
                ),
            )
            box.pack_start(b, False, False, 0)

        btn_cert = Gtk.Button(label="Export Math Proof Certificate (20/20 SymPy + C99)")
        btn_cert.set_can_focus(False)
        btn_cert.get_style_context().add_class("gem-gg-btn")
        btn_cert.connect("clicked", lambda _b, p=pop: (p.popdown(), self.export_math_proof_certificate()))
        box.pack_start(btn_cert, False, False, 2)

        box.show_all()
        pop.add(box)
        pop.connect("closed", lambda p: (self._open_popovers.remove(p) if p in self._open_popovers else None, p.destroy()))
        self._open_popovers.append(pop)
        pop.popup()

    def _on_data_drawer_toggled(self, btn: Any) -> None:
        vis = bool(btn.get_active())
        if vis:
            self._rebuild_data_drawer()
            self.data_drawer.show_all()
        else:
            self.data_drawer.hide()

    def _rebuild_data_drawer(self) -> None:
        if not hasattr(self, "data_checks_box"):
            return
        Gtk = self._Gtk
        for ch in list(self.data_checks_box.get_children()):
            self.data_checks_box.remove(ch)
        opts = self._current_opts()
        ex_rows = set(opts["excluded_rows"])
        ex_ser = set(opts["excluded_series"])

        self.data_checks_box.pack_start(Gtk.Label(label="Series (Plot / Don't Plot):", xalign=0), False, False, 2)
        for s in (self._dataset.get("series") or []):
            sname = str(s.get("name") or "")
            chk = Gtk.CheckButton(label=sname)
            chk.set_active(sname not in ex_ser)
            chk.connect("toggled", lambda c, nm=sname: self._toggle_exclude("excluded_series", nm, not c.get_active()))
            self.data_checks_box.pack_start(chk, False, False, 0)

        self.data_checks_box.pack_start(Gtk.Label(label="Rows / Models:", xalign=0), False, False, 4)
        for cat in (self._dataset.get("categories") or []):
            chk = Gtk.CheckButton(label=str(cat))
            chk.set_active(str(cat) not in ex_rows)
            chk.connect("toggled", lambda c, nm=str(cat): self._toggle_exclude("excluded_rows", nm, not c.get_active()))
            self.data_checks_box.pack_start(chk, False, False, 0)

        if self.data_drawer.get_visible():
            self.data_checks_box.show_all()

    def _toggle_exclude(self, key: str, name: str, exclude: bool) -> None:
        cur = set(self._current_opts().get(key) or ())
        if exclude:
            cur.add(name)
        else:
            cur.discard(name)
        self._update_opt(**{key: tuple(sorted(cur))})

    def _import_csv_dialog(self) -> None:
        Gtk = self._Gtk
        dlg = Gtk.FileChooserDialog(title="Import CSV into Graph Data Window", action=Gtk.FileChooserAction.OPEN)
        dlg.add_buttons(Gtk.STOCK_CANCEL, Gtk.ResponseType.CANCEL, Gtk.STOCK_OPEN, Gtk.ResponseType.OK)
        try:
            if dlg.run() == Gtk.ResponseType.OK:
                fn = dlg.get_filename()
                if fn:
                    self._csv_dataset = load_csv_graph_dataset(Path(fn))
                    self._rebuild_dataset()
                    self.canvas.queue_draw()
        finally:
            dlg.destroy()

    def _clear_csv_import(self) -> None:
        self._csv_dataset = None
        self._rebuild_dataset()
        self.canvas.queue_draw()

    def _on_click(self, _widget: Any, ev: Any) -> bool:
        hit = hit_test_regions(float(ev.x), float(ev.y), self._hit_regions)
        if hit is not None and hit.get("kind") == "pie" and "slice_idx" in hit:
            idx = int(hit["slice_idx"])
            cur = set(self._current_opts().get("exploded_slices") or ())
            if idx in cur:
                cur.remove(idx)
            else:
                cur.add(idx)
            self._update_opt(exploded_slices=tuple(sorted(cur)))
            return True
        return False

    def current_dataset(self) -> dict[str, Any]:
        return dict(self._dataset)

    def _default_readout_text(self) -> str:
        rec = self._recommendation
        rec_spec = GEM_GRAPH_BY_ID.get(str(rec.get("graph_type") or "line_bar"))
        rec_name = rec_spec.label if rec_spec else "Line and Bar"
        return f"Hover any bar, point, slice, or region for exact values  |  Advisory fit: {rec_name} ({rec.get('rationale', '')})"

    def _sync_controls(self) -> None:
        opts = self._current_opts()
        spec = GEM_ALL_GRAPH_BY_ID[opts["graph_type"]]
        pal = _resolve_palette(opts, theme=self._theme, app_look=self._get_app_look())
        scale = max(1, int(self.widget.get_scale_factor() or 1))
        self._gallery_btn_icon.set_from_surface(
            render_gallery_icon_surface(spec.id, size=20, scale=scale, litho=bool(pal["is_litho"]))
        )
        self._gallery_btn_lbl.set_text(f"{spec.label} \u25be")
        self._suppress = True
        try:
            self.dataset_combo.set_active_id(opts["dataset"])
            self.btn_3d.set_active(bool(opts["enhanced_3d"]))
            sc = self.btn_3d.get_style_context()
            sc.add_class("gem-gg-btn-active") if opts["enhanced_3d"] else sc.remove_class("gem-gg-btn-active")
        finally:
            self._suppress = False
        self.readout_lbl.set_text(self._default_readout_text())

    def _on_dataset_changed(self, combo: Any) -> None:
        if self._suppress:
            return
        ds = combo.get_active_id()
        if ds and ds in GEM_DATASET_BY_ID:
            self._uniform_override = None
            self._update_opt(dataset=ds)

    def _on_3d_toggled(self, btn: Any) -> None:
        if self._suppress:
            return
        self._update_opt(enhanced_3d=bool(btn.get_active()))

    def export_gem_and_img(self, out_dir: Path | None = None) -> dict[str, Any]:
        from .gem_formats import export_graph_gem_and_img

        dest = out_dir or (Path.home() / ".local" / "share" / "gem-exports" / "graphs")
        return export_graph_gem_and_img(self._dataset, dest, stem=str(self._current_opts().get("dataset", "graph_chart"))[:20])

    def _open_gallery_popover(self) -> None:
        """Open the classic 2x5 visual Graph Gallery popover menu."""
        Gtk = self._Gtk
        opts = self._current_opts()
        pal = _resolve_palette(opts, theme=self._theme, app_look=self._get_app_look())
        rec_id = str(self._recommendation.get("graph_type") or "")
        scale = max(1, int(self.widget.get_scale_factor() or 1))

        pop = Gtk.Popover.new(self.gallery_btn)
        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        outer.set_border_width(12)

        hdr = Gtk.Label(label="Graph Gallery (10 Live Telemetry Views)", xalign=0)
        hdr.get_style_context().add_class("gem-os-app-label")
        outer.pack_start(hdr, False, False, 0)

        grid = Gtk.Grid()
        grid.set_row_spacing(8)
        grid.set_column_spacing(8)
        grid.set_column_homogeneous(True)
        self._gallery_tile_btns.clear()

        for gspec in GEM_GRAPH_TYPES:
            btn = Gtk.Button()
            btn.set_relief(Gtk.ReliefStyle.NONE)
            btn.set_can_focus(False)
            btn.set_tooltip_text(gspec.description)
            sc = btn.get_style_context()
            sc.add_class("gem-gg-tile")
            if gspec.id == opts["graph_type"]:
                sc.add_class("gem-gg-tile-active")
            elif gspec.id == rec_id:
                sc.add_class("gem-gg-tile-rec")

            vb = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
            vb.set_halign(Gtk.Align.CENTER)
            ico = Gtk.Image.new_from_surface(
                render_gallery_icon_surface(gspec.id, size=42, scale=scale, litho=bool(pal["is_litho"]))
            )
            lbl = Gtk.Label(label=gspec.short_label)
            lbl.get_style_context().add_class("gem-gg-tile-lbl")
            vb.pack_start(ico, False, False, 0)
            vb.pack_start(lbl, False, False, 0)
            if gspec.id == rec_id:
                tag = Gtk.Label(label="ADVISORY FIT")
                tag.get_style_context().add_class("gem-gg-rec-tag")
                vb.pack_start(tag, False, False, 0)
            btn.add(vb)
            btn.connect("clicked", lambda _b, gid=gspec.id, p=pop: (p.popdown(), self._update_opt(graph_type=gid)))
            grid.attach(btn, gspec.col, gspec.row, 1, 1)
            self._gallery_tile_btns[gspec.id] = btn

        outer.pack_start(grid, False, False, 0)

        ext_hdr = Gtk.Label(label="Extended Scientific Modes (Obsidian Optical)", xalign=0)
        ext_hdr.get_style_context().add_class("gem-os-app-label")
        outer.pack_start(ext_hdr, False, False, 2)
        ext_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=5)
        for espec in EXTENDED_GRAPH_TYPES:
            if espec.id in ("topology", "automaton", "epistemic_tiers", "slice_matrix"):
                continue
            eb = Gtk.Button(label=espec.short_label)
            eb.set_can_focus(False)
            eb.set_tooltip_text(espec.description)
            sc_e = eb.get_style_context()
            sc_e.add_class("gem-gg-btn")
            if espec.id == opts["graph_type"]:
                sc_e.add_class("gem-gg-btn-active")
            eb.connect("clicked", lambda _b, gid=espec.id, p=pop: (p.popdown(), self._update_opt(graph_type=gid)))
            ext_row.pack_start(eb, True, True, 0)
        outer.pack_start(ext_row, False, False, 0)

        outer.show_all()
        pop.add(outer)
        pop.connect("closed", lambda p: (self._open_popovers.remove(p) if p in self._open_popovers else None, p.destroy()))
        self._open_popovers.append(pop)
        pop.popup()

    def _open_options_popover(self) -> None:
        """Open classic Graph Options popover (Clustered/Stacked, Values, Labels, Grid, Palette)."""
        Gtk = self._Gtk
        opts = self._current_opts()
        pop = Gtk.Popover.new(self.options_btn)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        box.set_border_width(12)

        def _seg_row(title: str, key: str, choices: Sequence[tuple[str, str]]) -> Any:
            row = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
            row.pack_start(Gtk.Label(label=title, xalign=0), False, False, 0)
            hb = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
            for val, lbl in choices:
                b = Gtk.Button(label=lbl)
                b.set_can_focus(False)
                sc = b.get_style_context()
                sc.add_class("gem-gg-btn")
                if opts[key] == val:
                    sc.add_class("gem-gg-btn-active")
                b.connect("clicked", lambda _b, k=key, v=val, p=pop: (p.popdown(), self._update_opt(**{k: v})))
                hb.pack_start(b, False, False, 0)
            row.pack_start(hb, False, False, 0)
            return row

        box.pack_start(_seg_row("Bar & Area Stacking", "bar_mode", (("clustered", "Clustered"), ("stacked", "Stacked"))), False, False, 0)
        box.pack_start(_seg_row("Value Readouts", "value_mode", (("actual", "Actual"), ("percent", "Percent"), ("hide", "Hide"))), False, False, 0)
        box.pack_start(_seg_row("Labels", "label_mode", (("near", "Near"), ("legend", "Legend"), ("hide", "Hide"))), False, False, 0)
        box.pack_start(
            _seg_row(
                "Graph Style Palette",
                "palette_mode",
                (("auto", "Follow App Look"), ("optical", "GEM Optical"), ("litho_87", "Litho Hatch '87")),
            ),
            False,
            False,
            0,
        )
        box.pack_start(_seg_row("Symbol Orientation", "symbol_orient", (("horizontal", "Horizontal"), ("vertical", "Vertical"))), False, False, 0)

        chk_grid = Gtk.CheckButton(label="Show Axis Gridlines")
        chk_grid.set_active(bool(opts["show_grid"]))
        chk_grid.connect("toggled", lambda c: self._update_opt(show_grid=bool(c.get_active())))
        chk_acc = Gtk.CheckButton(label="Accumulate (Cumulative Line / Area)")
        chk_acc.set_active(bool(opts["line_accumulate"]))
        chk_acc.connect("toggled", lambda c: self._update_opt(line_accumulate=bool(c.get_active())))
        chk_norm = Gtk.CheckButton(label="100% Row-Normalized Scaling")
        chk_norm.set_active(bool(opts["normalize_100"]))
        chk_norm.connect("toggled", lambda c: self._update_opt(normalize_100=bool(c.get_active())))
        chk_pie5 = Gtk.CheckButton(label="Consolidate Pie Slices < 5%")
        chk_pie5.set_active(float(opts["pie_consolidate_pct"]) > 0.0)
        chk_pie5.connect("toggled", lambda c: self._update_opt(pie_consolidate_pct=(5.0 if c.get_active() else 0.0)))
        box.pack_start(chk_grid, False, False, 0)
        box.pack_start(chk_acc, False, False, 0)
        box.pack_start(chk_norm, False, False, 0)
        box.pack_start(chk_pie5, False, False, 0)

        box.pack_start(_seg_row("Y Grid Style", "grid_y_style", (("none", "None"), ("dotted", "Dot"), ("dashed", "Dash"), ("solid", "Solid"))), False, False, 0)
        box.pack_start(_seg_row("X Grid Style", "grid_x_style", (("none", "None"), ("dotted", "Dot"), ("dashed", "Dash"), ("solid", "Solid"))), False, False, 0)
        box.pack_start(_seg_row("Map Ranges", "map_range_mode", (("auto_5band", "Auto 5-Band"), ("fixed_100", "Fixed 0-100%"))), False, False, 0)

        # Chapter 5 Axis Bounds & Crossing Overrides
        ax_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
        e_ymin = Gtk.Entry()
        e_ymin.set_width_chars(5)
        e_ymin.set_placeholder_text("Y min")
        if opts["y_min"] is not None:
            e_ymin.set_text(str(opts["y_min"]))
        e_ymax = Gtk.Entry()
        e_ymax.set_width_chars(5)
        e_ymax.set_placeholder_text("Y max")
        if opts["y_max"] is not None:
            e_ymax.set_text(str(opts["y_max"]))
        e_xcross = Gtk.Entry()
        e_xcross.set_width_chars(5)
        e_xcross.set_placeholder_text("X@Y")
        if opts["x_cross_y"] is not None:
            e_xcross.set_text(str(opts["x_cross_y"]))
        btn_ax = Gtk.Button(label="Apply")
        btn_ax.get_style_context().add_class("gem-gg-btn")
        btn_ax.connect(
            "clicked",
            lambda *_: (
                pop.popdown(),
                self._update_opt(
                    axis_auto=(not e_ymin.get_text().strip() and not e_ymax.get_text().strip()),
                    y_min=_opt_float(e_ymin.get_text()),
                    y_max=_opt_float(e_ymax.get_text()),
                    x_cross_y=_opt_float(e_xcross.get_text()),
                ),
            ),
        )
        for w_item in (e_ymin, e_ymax, e_xcross, btn_ax):
            ax_row.pack_start(w_item, False, False, 0)
        box.pack_start(Gtk.Label(label="Axis Bounds & Crossing (blank = Auto)", xalign=0), False, False, 0)
        box.pack_start(ax_row, False, False, 0)

        box.show_all()
        pop.add(box)
        pop.connect("closed", lambda p: (self._open_popovers.remove(p) if p in self._open_popovers else None, p.destroy()))
        self._open_popovers.append(pop)
        pop.popup()

    def _on_draw(self, widget: Any, cr: cairo.Context) -> bool:
        alloc = widget.get_allocation()
        w = max(1, int(alloc.width))
        h = max(1, int(alloc.height))
        opts = self._current_opts()
        app_look = self._get_app_look()
        cache_key = (
            w,
            h,
            id(self._dataset),
            len(self._dataset.get("models", ())) if isinstance(self._dataset, Mapping) else 0,
            tuple(sorted((str(k), repr(v)) for k, v in opts.items())),
            tuple(sorted((str(k), repr(v)) for k, v in (self._theme or {}).items())),
            str(app_look),
            round(float(self._font_scale), 3),
        )
        if getattr(self, "_mfdb_cache_key", None) != cache_key or getattr(self, "_mfdb_surface", None) is None:
            surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, w, h)
            bcr = cairo.Context(surf)
            self._hit_regions.clear()
            render_graph_gallery(
                bcr,
                float(w),
                float(h),
                self._dataset,
                opts,
                theme=self._theme,
                app_look=app_look,
                font_scale=self._font_scale,
                hit_regions=self._hit_regions,
            )
            surf.flush()
            self._mfdb_surface = surf
            self._mfdb_cache_key = cache_key
            self._mfdb_renders = getattr(self, "_mfdb_renders", 0) + 1
        cr.set_source_surface(self._mfdb_surface, 0.0, 0.0)
        cr.paint()
        return False

    def _on_motion(self, _widget: Any, ev: Any) -> bool:
        hit = hit_test_regions(float(ev.x), float(ev.y), self._hit_regions)
        if hit is not None:
            self.readout_lbl.set_text(f"{hit['title']}  |  {hit['detail']}")
        else:
            self.readout_lbl.set_text(self._default_readout_text())
        return False

    def _on_leave(self, _widget: Any, _ev: Any) -> bool:
        self.readout_lbl.set_text(self._default_readout_text())
        return False
