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

from dataclasses import dataclass
import csv
import io
import math
from pathlib import Path
from typing import Any, Callable, Mapping, Sequence

import cairo

from .live_hud import LiveHudTracker
from .telemetry_stats import OnlineLinearRegression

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
    if gt not in GEM_GRAPH_BY_ID:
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
            vals = [float(s["values"][ci]) if ci < len(s["values"]) else 0.0 for s in series]
            new_series.append({"name": c_lbl, "values": vals, "unit": str(series[0].get("unit") or "")})
        cats, fulls, series = new_cats, new_fulls, new_series
        stacked = list(new_series)
        ds["subtitle"] = (str(ds.get("subtitle") or "") + " | Flipped Data").strip(" |")

    ds["categories"] = cats
    ds["full_labels"] = fulls
    ds["series"] = series
    ds["stacked_series"] = stacked
    return ds


def load_csv_graph_dataset(
    csv_source: str | Path, *, title: str = "Imported CSV Data"
) -> dict[str, Any]:
    """Import an external `.CSV` table cleanly into GEM's 10-Type Graph schema."""
    p = Path(csv_source) if isinstance(csv_source, Path) or (isinstance(csv_source, str) and "\n" not in csv_source and Path(csv_source).exists()) else None
    text = p.read_text(encoding="utf-8", errors="replace") if p is not None else str(csv_source)
    rows = [r for r in csv.reader(io.StringIO(text)) if any(cell.strip() for cell in r)]
    if len(rows) < 2 or len(rows[0]) < 2:
        raise ValueError("CSV requires a header row and at least 1 data row with 2+ columns.")
    headers = [h.strip() or f"Col {i}" for i, h in enumerate(rows[0])]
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
    return {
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

            series = [{"name": "Accuracy %", "values": acc_vals, "unit": "%", "role": "bar"}]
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
            cats.append(lbl)
            fulls.append(f"Phi_4 {lbl}% (n={len(sub)}, OK={ok_n})")
            obs_acc.append(acc_v)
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
                    {"name": "Observed Accuracy %", "values": obs_acc, "unit": "%", "role": "bar"},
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

    # GEM Optical dark/desktop-native palette
    t = dict(theme or {})
    bg = t.get("bg", (0.085, 0.092, 0.112))
    ink = t.get("ink", (0.93, 0.95, 0.98))
    lum = 0.299 * bg[0] + 0.587 * bg[1] + 0.114 * bg[2]
    if lum > 0.60:
        plate = (max(0.0, bg[0] - 0.02), max(0.0, bg[1] - 0.02), max(0.0, bg[2] - 0.02))
        grid = (0.78, 0.80, 0.84)
        muted = (0.38, 0.42, 0.48)
        frame = (0.65, 0.68, 0.74)
    else:
        plate = (min(1.0, bg[0] + 0.028), min(1.0, bg[1] + 0.030), min(1.0, bg[2] + 0.038))
        grid = (0.24, 0.27, 0.33)
        muted = (0.60, 0.64, 0.72)
        frame = (0.25, 0.29, 0.36)
    return {
        "mode": "optical",
        "is_litho": False,
        "bg": bg,
        "plate": plate,
        "ink": ink,
        "muted": muted,
        "grid": grid,
        "frame": frame,
        "series": (
            (0.23, 0.51, 0.96),  # GEM Blue
            (0.93, 0.28, 0.60),  # GEM Pink
            (0.22, 0.78, 0.55),  # Emerald
            (0.95, 0.68, 0.18),  # Amber
            (0.67, 0.48, 0.98),  # Violet
            (0.58, 0.65, 0.76),  # Silver Slate
        ),
        "hatches": ("solid", "solid", "solid", "solid", "solid", "solid"),
        "map_ramp": (
            (0.32, 0.16, 0.25),  # 0-20% low (deep rose)
            (0.56, 0.21, 0.39),  # 20-40%
            (0.78, 0.48, 0.20),  # 40-60% mid (amber)
            (0.20, 0.46, 0.82),  # 60-80% (GEM blue)
            (0.18, 0.66, 0.48),  # 80-100% high (emerald)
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
        "monospace" if mono else "sans-serif",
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
    cr.restore()
    return (ext.width, ext.height)


def _fit_text(cr: cairo.Context, txt: str, max_px: float, size: float = 10.0) -> str:
    cr.save()
    cr.select_font_face("sans-serif", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_NORMAL)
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
) -> None:
    cr.save()
    gy = grid_y_style if grid_y_style is not None else ("dashed" if show_grid else "none")
    for t_i in range(n_ticks + 1):
        frac = t_i / float(n_ticks)
        yy = py0 + ph - frac * ph
        val = y_min + frac * (y_max - y_min)
        if t_i > 0 and _apply_grid_dash(cr, gy, bool(pal["is_litho"])):
            cr.set_source_rgba(*pal["grid"], 0.62 if pal["is_litho"] else 0.45)
            cr.set_line_width(0.8)
            cr.move_to(px0, yy)
            cr.line_to(px0 + pw, yy)
            cr.stroke()
            cr.set_dash([])
        # Tick mark
        cr.set_source_rgba(*pal["ink"], 0.70)
        cr.set_line_width(1.0)
        cr.move_to(px0 - 4.0, yy)
        cr.line_to(px0, yy)
        cr.stroke()
        lbl = f"{val:.0f}{unit}" if abs(val - round(val)) < 0.05 else f"{val:.1f}{unit}"
        _text(cr, lbl, px0 - 7.0, yy, size=9.6 * font_scale, color=pal["muted"], align="right", valign="middle", mono=True)

    # Crisp L-axis lines + optional Chapter 5 X-Axis Crosses Y At baseline
    cr.set_source_rgba(*pal["ink"], 0.80)
    cr.set_line_width(1.25)
    cr.move_to(px0, py0)
    cr.line_to(px0, py0 + ph)
    cr.line_to(px0 + pw, py0 + ph)
    cr.stroke()
    if x_cross_y is not None and y_min < float(x_cross_y) < y_max:
        cy = py0 + ph - ((float(x_cross_y) - y_min) / max(1e-9, (y_max - y_min))) * ph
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
    slices = list(dataset.get("pie_slices") or [])
    if not slices:
        _text(cr, "No positive slice totals in active lens.", px0 + pw * 0.5, py0 + ph * 0.5, size=12.0, color=pal["muted"], align="center")
        return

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

    total = max(1e-9, sum(float(s["value"]) for s in slices))
    enhanced_3d = bool(opts.get("enhanced_3d", False))
    label_mode = str(opts.get("label_mode") or "near")
    value_mode = str(opts.get("value_mode") or "actual")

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

    # Precompute angular spans
    spans: list[tuple[float, float, float, float, float]] = []
    ang = -math.pi * 0.5
    for i, sl in enumerate(slices):
        frac = float(sl["value"]) / total
        sweep = max(0.02, frac * 2.0 * math.pi)
        mid = ang + sweep * 0.5
        is_exp = i in exploded_set
        ex = math.cos(mid) * (explode_dist if is_exp else 0.0)
        ey = math.sin(mid) * (explode_dist * tilt if is_exp else 0.0)
        spans.append((ang, ang + sweep, mid, ex, ey))
        ang += sweep

    # Enhanced 3D extruded cylindrical skirt drawn strictly on front-facing hemisphere (sin(theta) > 0)
    if enhanced_3d:
        for i, (a0, a1, _mid, ex, ey) in enumerate(spans):
            # Intersect [a0, a1] with front-facing intervals [0, pi] and [2*pi, 3*pi]
            front_segs: list[tuple[float, float]] = []
            for f0, f1 in ((0.0, math.pi), (2.0 * math.pi, 3.0 * math.pi)):
                s0 = max(a0, f0)
                s1 = min(a1, f1)
                if s1 - s0 > 0.01:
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

    # Primary top slices (build ellipse path under scale, then restore CTM to device space
    # before applying hatch fill so Pixman avoids 7x anisotropic tile resampling)
    for i, (a0, a1, mid, ex, ey) in enumerate(spans):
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
                "title": str(slices[i].get("full_label") or slices[i]["label"]),
                "detail": f"{val:.0f} ({pct:.1f}%) | {slices[i].get('detail', '')} [click to explode]",
            }
        )

    # Labels: Near callouts with vertical de-overlap, OR Right Legend
    if label_mode == "near":
        left_lbls: list[dict[str, Any]] = []
        right_lbls: list[dict[str, Any]] = []
        for i, (_a0, _a1, mid, ex, ey) in enumerate(spans):
            val = float(slices[i]["value"])
            pct = 100.0 * val / total
            v_str = _fmt_val(val, "", value_mode, total=total)
            txt = f"{slices[i]['label']} ({v_str})" if v_str else str(slices[i]["label"])
            anchor_x = cx + ex + math.cos(mid) * (r * 0.96)
            anchor_y = cy + ey + math.sin(mid) * (r * tilt * 0.96)
            item = {"i": i, "ax": anchor_x, "ay": anchor_y, "ty": anchor_y, "txt": txt}
            if math.cos(mid) >= 0:
                right_lbls.append(item)
            else:
                left_lbls.append(item)

        min_gap = 15.0 * font_scale
        for side_list in (left_lbls, right_lbls):
            side_list.sort(key=lambda d: d["ty"])
            for k in range(1, len(side_list)):
                if side_list[k]["ty"] - side_list[k - 1]["ty"] < min_gap:
                    side_list[k]["ty"] = side_list[k - 1]["ty"] + min_gap
            # Keep inside vertical bounds
            if side_list and side_list[-1]["ty"] > py0 + ph - 10.0:
                shift = side_list[-1]["ty"] - (py0 + ph - 10.0)
                for it in side_list:
                    it["ty"] -= shift

        for is_right, side_list in ((False, left_lbls), (True, right_lbls)):
            lx = (cx + r + 24.0) if is_right else (cx - r - 24.0)
            lx = min(px0 + pw - 96.0, lx) if is_right else max(px0 + 96.0, lx)
            for it in side_list:
                cr.set_source_rgba(*pal["muted"], 0.72)
                cr.set_line_width(0.95)
                cr.move_to(it["ax"], it["ay"])
                elbow_x = lx - 8.0 if is_right else lx + 8.0
                cr.line_to(elbow_x, it["ty"])
                cr.line_to(lx, it["ty"])
                cr.stroke()
                max_txt_px = (px0 + pw - lx - 4.0) if is_right else (lx - px0 - 4.0)
                fitted = _fit_text(cr, it["txt"], max(50.0, max_txt_px), 9.8 * font_scale)
                _text(
                    cr,
                    fitted,
                    lx + (4.0 if is_right else -4.0),
                    it["ty"],
                    size=9.8 * font_scale,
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
    series_list = list(dataset.get("series") or [])[:3]
    if not cats or not series_list:
        return

    acc_mode = bool(opts.get("line_accumulate", False))
    norm_100 = bool(opts.get("normalize_100", False))
    plot_series: list[tuple[str, list[float], str]] = []
    raw_vals: list[list[float]] = []
    for s in series_list:
        vals = [float(v) for v in s["values"]]
        if acc_mode:
            run = 0.0
            vals = [(run := run + v) for v in vals]
        raw_vals.append(vals)
    if norm_100 and raw_vals:
        n_c = len(cats)
        row_tots = [max(1e-9, sum(abs(raw_vals[si][i]) for si in range(len(raw_vals)) if i < len(raw_vals[si]))) for i in range(n_c)]
        for si in range(len(raw_vals)):
            raw_vals[si] = [round(100.0 * raw_vals[si][i] / row_tots[i], 1) for i in range(len(raw_vals[si]))]
    max_v = 0.0
    for s, vals in zip(series_list, raw_vals):
        max_v = max(max_v, max(vals, default=0.0))
        plot_series.append((str(s["name"]), vals, "%" if norm_100 else str(s.get("unit") or "")))

    is_pct = norm_100 or ((not acc_mode) and all(u == "%" for _, _, u in plot_series))
    auto_ymax = 100.0 if norm_100 else _nice_max(max_v * (1.08 if not is_pct else 1.0), is_pct=is_pct)
    y_min, y_max, n_ticks = _resolve_y_bounds(0.0, auto_ymax, opts)
    unit = "%" if is_pct else ""

    _draw_axes_and_grid(
        cr, px0, py0, pw, ph, y_min, y_max, unit, pal,
        show_grid=bool(opts.get("show_grid", True)),
        grid_y_style=opts.get("grid_y_style"),
        x_cross_y=opts.get("x_cross_y"),
        n_ticks=n_ticks,
        font_scale=font_scale,
    )

    n = len(cats)
    xs = [px0 + (pw * 0.5 if n == 1 else (pw * 0.04 + pw * 0.92 * i / float(n - 1))) for i in range(n)]
    slot_w = pw / max(1, n)

    # Dashed OLS trendline for Series 0
    if n >= 3:
        ols = OnlineLinearRegression(window=None)
        for i, v in enumerate(plot_series[0][1]):
            ols.update(float(i), v)
        fit = ols.fit()
        y_start = py0 + ph - max(0.0, min(y_max, fit["intercept"])) / y_max * ph
        y_end = py0 + ph - max(0.0, min(y_max, fit["intercept"] + fit["slope"] * (n - 1))) / y_max * ph
        cr.save()
        cr.set_source_rgba(*pal["muted"], 0.72)
        cr.set_line_width(1.2)
        cr.set_dash([5.0, 4.0])
        cr.move_to(xs[0], y_start)
        cr.line_to(xs[-1], y_end)
        cr.stroke()
        cr.restore()
        _text(
            cr,
            f"OLS slope={fit['slope']:+.2f}  R^2={fit['r_squared']:.2f}",
            px0 + pw - 6.0,
            py0 + 12.0,
            size=9.2 * font_scale,
            color=pal["muted"],
            align="right",
            mono=True,
        )

    value_mode = str(opts.get("value_mode") or "actual")
    for s_idx, (sname, vals, sunit) in enumerate(plot_series):
        col = pal["series"][s_idx % len(pal["series"])]
        pts = [(xs[i], py0 + ph - max(0.0, min(y_max, vals[i])) / y_max * ph) for i in range(len(vals))]
        cr.save()
        cr.set_source_rgb(*col)
        cr.set_line_width(2.2 if s_idx == 0 else 1.8)
        if pal["is_litho"] and s_idx == 1:
            cr.set_dash([6.0, 3.0])
        elif pal["is_litho"] and s_idx == 2:
            cr.set_dash([2.5, 2.5])
        cr.move_to(*pts[0])
        for xk, yk in pts[1:]:
            cr.line_to(xk, yk)
        cr.stroke()
        cr.restore()

        for i, (xk, yk) in enumerate(pts):
            _draw_marker(cr, xk, yk, 4.2 if s_idx == 0 else 3.6, s_idx, col, pal["plate"])
            if s_idx == 0 and value_mode != "hide" and (n <= 12 or i % 2 == 0):
                vt = _fmt_val(vals[i], sunit if not acc_mode else "", value_mode, total=max(1.0, sum(vals)))
                _text(cr, vt, xk, max(py0 + 11.0, yk - 8.0), size=8.8 * font_scale, color=pal["ink"], align="center", mono=True)
            hit_regions.append(
                {
                    "kind": "point",
                    "cx": xk,
                    "cy": yk,
                    "r": 11.0,
                    "title": f"{fulls[i]} | {sname}",
                    "detail": f"{vals[i]:.1f}{sunit if not acc_mode else ''}" + (" (cumulative)" if acc_mode else ""),
                }
            )

    _draw_x_category_labels(cr, cats, xs, py0 + ph, slot_w, pal, label_mode=str(opts.get("label_mode") or "near"), font_scale=font_scale)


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
    raw_rows: list[list[float]] = []
    for s in src_series:
        vals = [max(0.0, float(v)) for v in s["values"]]
        if acc_mode:
            run = 0.0
            vals = [(run := run + v) for v in vals]
        raw_rows.append(vals)

    # Compute lower/upper envelopes for each band
    envelopes: list[tuple[str, list[float], list[float], list[float]]] = []
    if stacked:
        totals = [max(1e-9, sum(raw_rows[si][i] for si in range(len(raw_rows)))) for i in range(n)]
        cum = [0.0] * n
        for si, s in enumerate(src_series):
            lo = list(cum)
            hi = []
            disp = []
            for i in range(n):
                v = (100.0 * raw_rows[si][i] / totals[i]) if pct_100 else raw_rows[si][i]
                cum[i] += v
                hi.append(cum[i])
                disp.append(v)
            envelopes.append((str(s["name"]), lo, hi, disp))
        y_max = 100.0 if pct_100 else _nice_max(max(cum, default=1.0) * 1.10)
        unit = "%" if pct_100 else ""
    else:
        max_v = max((max(r, default=0.0) for r in raw_rows), default=1.0)
        is_pct = (not acc_mode) and all(str(s.get("unit") or "") == "%" for s in src_series)
        y_max = _nice_max(max_v * (1.08 if not is_pct else 1.0), is_pct=is_pct)
        unit = "%" if is_pct else ""
        for si, s in enumerate(src_series):
            envelopes.append((str(s["name"]), [0.0] * n, raw_rows[si], raw_rows[si]))

    dx_3d = 10.0 if enhanced_3d else 0.0
    dy_3d = 8.0 if enhanced_3d else 0.0
    eff_w = pw - dx_3d
    eff_y0 = py0 + dy_3d
    eff_h = ph - dy_3d

    _draw_axes_and_grid(cr, px0, eff_y0, eff_w, eff_h, 0.0, y_max, unit, pal, show_grid=bool(opts.get("show_grid", True)), font_scale=font_scale)

    xs = [px0 + (eff_w * 0.5 if n == 1 else (eff_w * i / float(n - 1))) for i in range(n)]
    slot_w = eff_w / max(1, n)

    # Draw from top/back band down to front band for clean non-stacked overlap
    order = list(range(len(envelopes))) if stacked else list(reversed(range(len(envelopes))))
    for si in order:
        sname, lo, hi, disp = envelopes[si]
        top_pts = [(xs[i], eff_y0 + eff_h - max(0.0, min(y_max, hi[i])) / y_max * eff_h) for i in range(n)]
        bot_pts = [(xs[i], eff_y0 + eff_h - max(0.0, min(y_max, lo[i])) / y_max * eff_h) for i in range(n)]

        if enhanced_3d and n >= 2:
            # Top 3D extruded ribbon edge
            cr.move_to(*top_pts[0])
            for xk, yk in top_pts[1:]:
                cr.line_to(xk, yk)
            for xk, yk in reversed(top_pts):
                cr.line_to(xk + dx_3d, yk - dy_3d)
            cr.close_path()
            _set_series_fill(cr, pal, si, alpha=0.86, shade=1.15)
            cr.fill()
            # Right side face
            cr.move_to(*top_pts[-1])
            cr.line_to(top_pts[-1][0] + dx_3d, top_pts[-1][1] - dy_3d)
            cr.line_to(bot_pts[-1][0] + dx_3d, bot_pts[-1][1] - dy_3d)
            cr.line_to(*bot_pts[-1])
            cr.close_path()
            _set_series_fill(cr, pal, si, alpha=0.90, shade=0.68)
            cr.fill()

        # Primary filled area polygon
        if n == 1:
            cr.rectangle(xs[0] - 18.0, top_pts[0][1], 36.0, max(1.0, bot_pts[0][1] - top_pts[0][1]))
        else:
            cr.move_to(*top_pts[0])
            for xk, yk in top_pts[1:]:
                cr.line_to(xk, yk)
            for xk, yk in reversed(bot_pts):
                cr.line_to(xk, yk)
            cr.close_path()
        _set_series_fill(cr, pal, si, alpha=0.78 if not pal["is_litho"] else 0.94)
        cr.fill()

        # Crisp upper contour stroke
        col = pal["series"][si % len(pal["series"])]
        cr.set_source_rgb(*col)
        cr.set_line_width(1.8)
        cr.move_to(*top_pts[0])
        for xk, yk in top_pts[1:]:
            cr.line_to(xk, yk)
        cr.stroke()

        for i, (xk, yk) in enumerate(top_pts):
            hit_regions.append(
                {
                    "kind": "point",
                    "cx": xk,
                    "cy": yk,
                    "r": 11.0,
                    "title": f"{fulls[i]} | {sname}",
                    "detail": f"{disp[i]:.1f}{unit} (band top {hi[i]:.1f}{unit})",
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
        _text(cr, "No paired (X, Y) metric points available in this lens.", px0 + pw * 0.5, py0 + ph * 0.5, size=11.5, color=pal["muted"], align="center")
        return

    xr = dataset.get("scatter_x_range") or (0.0, 100.0)
    yr = dataset.get("scatter_y_range") or (0.0, 100.0)
    x_min, x_max = float(xr[0]), max(float(xr[0]) + 1.0, float(xr[1]))
    y_min, y_max = float(yr[0]), max(float(yr[0]) + 1.0, float(yr[1]))
    n_ticks_y = 4
    n_ticks_x = 4
    if not bool(opts.get("axis_auto", True)):
        if opts.get("x_min") is not None:
            x_min = float(opts["x_min"])
        if opts.get("x_max") is not None and float(opts["x_max"]) > x_min:
            x_max = float(opts["x_max"])
        if opts.get("x_step") is not None and float(opts["x_step"]) > 0:
            n_ticks_x = max(2, min(12, int(round((x_max - x_min) / float(opts["x_step"])))))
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
    )

    # Vertical X grid & ticks (independent grid_x_style + optional y_cross_x)
    gx_style = str(opts.get("grid_x_style") or ("dashed" if bool(opts.get("show_grid", True)) else "none"))
    for k in range(n_ticks_x + 1):
        frac = k / float(n_ticks_x)
        xx = px0 + frac * pw
        xv = x_min + frac * (x_max - x_min)
        if k > 0 and _apply_grid_dash(cr, gx_style, bool(pal["is_litho"])):
            cr.save()
            cr.set_source_rgba(*pal["grid"], 0.45)
            cr.set_line_width(0.8)
            cr.move_to(xx, py0)
            cr.line_to(xx, py0 + ph)
            cr.stroke()
            cr.restore()
        _text(cr, f"{xv:.0f}{x_unit}", xx, py0 + ph + 14.0, size=9.4 * font_scale, color=pal["muted"], align="center", mono=True)
    if opts.get("y_cross_x") is not None and x_min < float(opts["y_cross_x"]) < x_max:
        cx_v = px0 + ((float(opts["y_cross_x"]) - x_min) / max(1e-9, (x_max - x_min))) * pw
        cr.save()
        cr.set_source_rgba(*pal["series"][0], 0.75)
        cr.set_line_width(1.3)
        cr.move_to(cx_v, py0)
        cr.line_to(cx_v, py0 + ph)
        cr.stroke()
        _text(cr, f"Y-cross={float(opts['y_cross_x']):.1f}{x_unit}", cx_v + 4.0, py0 + 24.0, size=8.4 * font_scale, color=pal["series"][0], mono=True)
        cr.restore()

    _text(cr, str(dataset.get("scatter_x_label") or "X"), px0 + pw * 0.5, py0 + ph + 30.0, size=10.0 * font_scale, bold=True, color=pal["ink"], align="center")

    def _mx(v: float) -> float:
        return px0 + max(0.0, min(1.0, (v - x_min) / (x_max - x_min))) * pw

    def _my(v: float) -> float:
        return py0 + ph - max(0.0, min(1.0, (v - y_min) / (y_max - y_min))) * ph

    # Perfect calibration diagonal (y = x) + Phi_4=85% overconfidence reference line
    if bool(dataset.get("scatter_diag", False)):
        cr.save()
        cr.set_source_rgba(*pal["muted"], 0.55)
        cr.set_line_width(1.1)
        cr.set_dash([5.0, 4.0])
        cr.move_to(_mx(x_min), _my(y_min))
        cr.line_to(_mx(x_max), _my(y_max))
        cr.stroke()
        _text(cr, "Perfect Calibration (y=x)", _mx(74.0), _my(78.0), size=8.6 * font_scale, color=pal["muted"], align="right")
        # Overconfidence threshold Phi_4 = 85% (placed cleanly in open bottom zone)
        x85 = _mx(85.0)
        cr.set_source_rgba(*pal["series"][1], 0.52)
        cr.set_dash([3.0, 3.0])
        cr.move_to(x85, py0)
        cr.line_to(x85, py0 + ph)
        cr.stroke()
        _text(cr, "Phi_4=85%", x85 - 5.0, py0 + ph - 6.0, size=8.5 * font_scale, color=pal["series"][1], align="right", mono=True)
        cr.restore()

    # Online OLS regression line
    ols = dataset.get("scatter_ols") or {}
    if float(ols.get("n") or 0.0) >= 2.0:
        slope = float(ols.get("slope") or 0.0)
        intercept = float(ols.get("intercept") or 0.0)
        r2 = float(ols.get("r_squared") or 0.0)
        xs_vals = [float(p["x"]) for p in pts]
        lo_x, hi_x = min(xs_vals), max(xs_vals)
        if hi_x - lo_x > 1e-4:
            cr.save()
            cr.set_source_rgba(*pal["series"][0], 0.85)
            cr.set_line_width(1.8)
            cr.move_to(_mx(lo_x), _my(intercept + slope * lo_x))
            cr.line_to(_mx(hi_x), _my(intercept + slope * hi_x))
            cr.stroke()
            cr.restore()
            _text(
                cr,
                f"OLS: y={slope:.2f}x{intercept:+.1f}  R^2={r2:.2f}",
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
        fam = str(pt.get("family") or "Other")
        s_idx = 1 if pt.get("overconfident") else (fam_idx_map.get(fam, i) % len(pal["series"]))
        col = pal["series"][s_idx % len(pal["series"])]
        rad = 6.2 if pt.get("overconfident") else 5.2
        _draw_marker(cr, px, py, rad, s_idx, col, pal["plate"])

        if label_mode == "near":
            lbl_txt = str(pt["label"])
            # Place labels to the left when points cluster near the right border
            on_left = px > px0 + pw * 0.72
            label_items.append(
                {
                    "px": px,
                    "py": py,
                    "lx": (px - 10.0) if on_left else (px + 9.0),
                    "ly": py,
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
                "title": str(pt.get("full_label") or pt["label"]),
                "detail": f"X={float(pt['x']):.1f}{x_unit} | Y={float(pt['y']):.1f}{y_unit} (n={pt.get('n', 0)})"
                + (" [Overconfident Gap]" if pt.get("overconfident") else ""),
            }
        )

    if label_items:
        # Iterative vertical de-overlap per horizontal cluster
        min_dy = 13.0 * font_scale
        label_items.sort(key=lambda d: (d["py"], d["px"]))
        placed: list[tuple[float, float, float, float]] = []
        cr.select_font_face("sans-serif", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_NORMAL)
        cr.set_font_size(8.8 * font_scale)
        for it in label_items:
            tw = cr.text_extents(it["txt"]).width + 4.0
            for _ in range(12):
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
                it["ly"] = hit_box[3] + min_dy * 0.55
            it["ly"] = max(py0 + 11.0, min(py0 + ph - 12.0, it["ly"]))
            x0 = (it["lx"] - tw) if it["align"] == "right" else it["lx"]
            placed.append((x0, it["ly"] - min_dy * 0.5, x0 + tw, it["ly"] + min_dy * 0.5))
            if math.hypot(it["lx"] - it["px"], it["ly"] - it["py"]) > 13.0:
                cr.set_source_rgba(*pal["muted"], 0.45)
                cr.set_line_width(0.75)
                cr.move_to(it["px"], it["py"])
                cr.line_to(it["lx"] + (2.0 if it["align"] == "right" else -2.0), it["ly"])
                cr.stroke()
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
    n = len(cats)
    k = len(src_series)

    if stacked:
        totals = [max(1e-9, sum(max(0.0, float(s["values"][i])) for s in src_series)) for i in range(n)]
        y_max = 100.0 if pct_mode else _nice_max(max(totals, default=1.0) * 1.12)
        unit = "%" if pct_mode else ""
    else:
        max_v = max((max((float(v) for v in s["values"]), default=0.0) for s in src_series), default=1.0)
        is_pct = all(str(s.get("unit") or "") == "%" for s in src_series)
        y_max = _nice_max(max_v * (1.10 if not is_pct else 1.0), is_pct=is_pct)
        unit = "%" if is_pct else ""

    dx3 = 6.0 if enhanced_3d else 0.0
    dy3 = 5.0 if enhanced_3d else 0.0
    headroom = 11.0 if enhanced_3d else 4.0
    eff_w = pw - dx3
    eff_y0 = py0 + dy3 + headroom
    eff_h = max(40.0, ph - dy3 - headroom)

    _draw_axes_and_grid(cr, px0, eff_y0, eff_w, eff_h, 0.0, y_max, unit, pal, show_grid=bool(opts.get("show_grid", True)), font_scale=font_scale)

    slot_w = eff_w / max(1, n)
    x_centers = [px0 + (i + 0.5) * slot_w for i in range(n)]
    value_mode = str(opts.get("value_mode") or "actual")

    for i in range(n):
        if stacked:
            bw = max(6.0, min(46.0, slot_w * 0.62))
            bx = x_centers[i] - bw * 0.5
            cum = 0.0
            for si, s in enumerate(src_series):
                raw_v = max(0.0, float(s["values"][i]))
                v = (100.0 * raw_v / totals[i]) if pct_mode else raw_v
                if v <= 0.0:
                    continue
                bh = max(1.0, (v / y_max) * eff_h)
                by = eff_y0 + eff_h - ((cum + v) / y_max) * eff_h
                if enhanced_3d:
                    _draw_3d_box_bar(cr, bx, by, bw, bh, dx3, dy3, pal, si)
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
                        "title": f"{fulls[i]} | {s['name']}",
                        "detail": f"{raw_v:.0f} ({100.0 * raw_v / totals[i]:.1f}%)",
                    }
                )
                cum += v
            if value_mode != "hide" and cum > 0:
                top_y = eff_y0 + eff_h - (cum / y_max) * eff_h - (dy3 + 4.0)
                lbl = f"{cum:.0f}%" if pct_mode else f"{cum:.0f}"
                _text(cr, lbl, x_centers[i], max(py0 + 10.0, top_y), size=8.6 * font_scale, color=pal["ink"], align="center", mono=True)
        else:
            group_w = min(64.0, slot_w * 0.76)
            gap = 3.0 if k > 1 else 0.0
            bw = max(5.0, (group_w - gap * (k - 1)) / max(1, k))
            gx0 = x_centers[i] - group_w * 0.5
            for si, s in enumerate(src_series):
                v = max(0.0, float(s["values"][i]))
                bh = max(1.0, (min(y_max, v) / y_max) * eff_h)
                bx = gx0 + si * (bw + gap)
                by = eff_y0 + eff_h - bh
                if enhanced_3d:
                    _draw_3d_box_bar(cr, bx, by, bw, bh, dx3, dy3, pal, si)
                else:
                    cr.rectangle(bx, by, bw, bh)
                    _set_series_fill(cr, pal, si, alpha=0.94)
                    cr.fill_preserve()
                    cr.set_source_rgba(*pal["ink"], 0.68 if pal["is_litho"] else 0.25)
                    cr.set_line_width(0.9)
                    cr.stroke()
                if value_mode != "hide" and (k == 1 or si == 0 or slot_w >= 54.0):
                    vt = _fmt_val(v, str(s.get("unit") or ""), value_mode, total=y_max)
                    _text(cr, vt, bx + bw * 0.5, max(py0 + 10.0, by - dy3 - 4.0), size=8.3 * font_scale, color=pal["ink"], align="center", mono=True)
                hit_regions.append(
                    {
                        "kind": "rect",
                        "rect": (bx, by, bw, bh),
                        "title": f"{fulls[i]} | {s['name']}",
                        "detail": f"{v:.1f}{s.get('unit', '')}",
                    }
                )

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
    n = len(cats)
    k = len(src_series)

    # Compute generous left margin for full model names
    fs = 9.8 * font_scale
    cr.select_font_face("sans-serif", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_NORMAL)
    cr.set_font_size(fs)
    lbl_w = min(pw * 0.34, max(82.0, max((cr.text_extents(c).width for c in cats), default=60.0) + 14.0))
    bx0 = px0 + lbl_w
    bw_avail = max(80.0, pw - lbl_w - 46.0)

    if stacked:
        totals = [max(1e-9, sum(max(0.0, float(s["values"][i])) for s in src_series)) for i in range(n)]
        x_max = 100.0 if pct_mode else _nice_max(max(totals, default=1.0) * 1.12)
        unit = "%" if pct_mode else ""
    else:
        max_v = max((max((float(v) for v in s["values"]), default=0.0) for s in src_series), default=1.0)
        is_pct = all(str(s.get("unit") or "") == "%" for s in src_series)
        x_max = _nice_max(max_v * (1.10 if not is_pct else 1.0), is_pct=is_pct)
        unit = "%" if is_pct else ""

    # Vertical gridlines & bottom X axis
    for t_i in range(5):
        frac = t_i / 4.0
        xx = bx0 + frac * bw_avail
        val = frac * x_max
        if bool(opts.get("show_grid", True)) and t_i > 0:
            cr.save()
            cr.set_source_rgba(*pal["grid"], 0.55)
            cr.set_line_width(0.8)
            cr.set_dash([2.5, 3.0])
            cr.move_to(xx, py0)
            cr.line_to(xx, py0 + ph)
            cr.stroke()
            cr.restore()
        _text(cr, f"{val:.0f}{unit}", xx, py0 + ph + 14.0, size=9.2 * font_scale, color=pal["muted"], align="center", mono=True)

    cr.set_source_rgba(*pal["ink"], 0.80)
    cr.set_line_width(1.2)
    cr.move_to(bx0, py0)
    cr.line_to(bx0, py0 + ph)
    cr.line_to(bx0 + bw_avail, py0 + ph)
    cr.stroke()

    row_h = ph / max(1, n)
    value_mode = str(opts.get("value_mode") or "actual")
    label_mode = str(opts.get("label_mode") or "near")

    for i in range(n):
        ry = py0 + i * row_h
        rcy = ry + row_h * 0.5
        if label_mode != "hide":
            fitted = _fit_text(cr, cats[i], lbl_w - 10.0, fs)
            _text(cr, fitted, bx0 - 8.0, rcy, size=fs, color=pal["ink"], align="right", valign="middle")

        if stacked:
            bh = max(6.0, min(26.0, row_h * 0.62))
            by = rcy - bh * 0.5
            cum = 0.0
            for si, s in enumerate(src_series):
                raw_v = max(0.0, float(s["values"][i]))
                v = (100.0 * raw_v / totals[i]) if pct_mode else raw_v
                if v <= 0.0:
                    continue
                seg_w = max(1.0, (v / x_max) * bw_avail)
                sx = bx0 + (cum / x_max) * bw_avail
                if enhanced_3d:
                    _draw_3d_box_bar(cr, sx, by, seg_w, bh, 4.0, 3.5, pal, si)
                else:
                    cr.rectangle(sx, by, seg_w, bh)
                    _set_series_fill(cr, pal, si, alpha=0.94)
                    cr.fill_preserve()
                    cr.set_source_rgba(*pal["ink"], 0.60 if pal["is_litho"] else 0.25)
                    cr.set_line_width(0.85)
                    cr.stroke()
                hit_regions.append(
                    {
                        "kind": "rect",
                        "rect": (sx, by, seg_w, bh),
                        "title": f"{fulls[i]} | {s['name']}",
                        "detail": f"{raw_v:.0f} ({100.0 * raw_v / totals[i]:.1f}%)",
                    }
                )
                cum += v
            if value_mode != "hide" and cum > 0:
                ex = bx0 + (cum / x_max) * bw_avail + 7.0
                _text(cr, f"{cum:.0f}{unit}", ex, rcy, size=8.8 * font_scale, color=pal["ink"], valign="middle", mono=True)
        else:
            group_h = min(32.0, row_h * 0.74)
            gap = 2.0 if k > 1 else 0.0
            bh = max(5.0, (group_h - gap * (k - 1)) / max(1, k))
            gy0 = rcy - group_h * 0.5
            for si, s in enumerate(src_series):
                v = max(0.0, float(s["values"][i]))
                bar_w = max(1.0, (min(x_max, v) / x_max) * bw_avail)
                by = gy0 + si * (bh + gap)
                if enhanced_3d:
                    _draw_3d_box_bar(cr, bx0, by, bar_w, bh, 4.5, 3.5, pal, si)
                else:
                    cr.rectangle(bx0, by, bar_w, bh)
                    _set_series_fill(cr, pal, si, alpha=0.94)
                    cr.fill_preserve()
                    cr.set_source_rgba(*pal["ink"], 0.65 if pal["is_litho"] else 0.25)
                    cr.set_line_width(0.85)
                    cr.stroke()
                if value_mode != "hide" and (k == 1 or si == 0 or row_h >= 34.0):
                    vt = _fmt_val(v, str(s.get("unit") or ""), value_mode, total=x_max)
                    _text(cr, vt, bx0 + bar_w + 6.0, by + bh * 0.5, size=8.6 * font_scale, color=pal["ink"], valign="middle", mono=True)
                hit_regions.append(
                    {
                        "kind": "rect",
                        "rect": (bx0, by, bar_w, bh),
                        "title": f"{fulls[i]} | {s['name']}",
                        "detail": f"{v:.1f}{s.get('unit', '')}",
                    }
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
    """Default Calibration Combo Chart: vertical bars (primary) + overlaid sharpness line."""
    cats = list(dataset.get("categories") or [])
    fulls = list(dataset.get("full_labels") or cats)
    series_list = list(dataset.get("series") or [])
    if not cats or not series_list:
        return

    bar_s = series_list[0]
    bar_vals = [max(0.0, float(v)) for v in bar_s["values"]]
    bar_unit = str(bar_s.get("unit") or "")

    if len(series_list) >= 2:
        line_s = series_list[1]
        line_name = str(line_s["name"])
        line_vals = [max(0.0, float(v)) for v in line_s["values"]]
        line_unit = str(line_s.get("unit") or "")
    else:
        mean_v = sum(bar_vals) / max(1, len(bar_vals))
        line_name = "Cohort Mean"
        line_vals = [round(mean_v, 1)] * len(bar_vals)
        line_unit = bar_unit

    enhanced_3d = bool(opts.get("enhanced_3d", False))
    dx3 = 6.0 if enhanced_3d else 0.0
    dy3 = 5.0 if enhanced_3d else 0.0
    eff_w = pw - dx3 - (34.0 if bar_unit != line_unit else 0.0)
    eff_y0 = py0 + dy3
    eff_h = ph - dy3

    same_scale = bar_unit == line_unit
    y_max_l = _nice_max(max(bar_vals + (line_vals if same_scale else []), default=1.0) * (1.0 if bar_unit == "%" else 1.12), is_pct=(bar_unit == "%"))
    y_max_r = y_max_l if same_scale else _nice_max(max(line_vals, default=1.0) * (1.0 if line_unit == "%" else 1.12), is_pct=(line_unit == "%"))

    _draw_axes_and_grid(cr, px0, eff_y0, eff_w, eff_h, 0.0, y_max_l, bar_unit, pal, show_grid=bool(opts.get("show_grid", True)), font_scale=font_scale)

    # Right secondary Y axis when scales differ (e.g., Count bars + Share % line)
    if not same_scale:
        rx = px0 + eff_w
        cr.set_source_rgba(*pal["series"][1], 0.72)
        cr.set_line_width(1.1)
        cr.move_to(rx, eff_y0)
        cr.line_to(rx, eff_y0 + eff_h)
        cr.stroke()
        for k in range(5):
            yy = eff_y0 + eff_h - (k / 4.0) * eff_h
            rv = (k / 4.0) * y_max_r
            _text(cr, f"{rv:.0f}{line_unit}", rx + 6.0, yy, size=9.0 * font_scale, color=pal["series"][1], valign="middle", mono=True)

    n = len(cats)
    slot_w = eff_w / max(1, n)
    x_centers = [px0 + (i + 0.5) * slot_w for i in range(n)]
    bw = max(7.0, min(46.0, slot_w * 0.58))
    value_mode = str(opts.get("value_mode") or "actual")

    # Bars first
    for i in range(n):
        v = bar_vals[i]
        bh = max(1.0, (min(y_max_l, v) / y_max_l) * eff_h)
        bx = x_centers[i] - bw * 0.5
        by = eff_y0 + eff_h - bh
        if enhanced_3d:
            _draw_3d_box_bar(cr, bx, by, bw, bh, dx3, dy3, pal, 0)
        else:
            cr.rectangle(bx, by, bw, bh)
            _set_series_fill(cr, pal, 0, alpha=0.88)
            cr.fill_preserve()
            cr.set_source_rgba(*pal["ink"], 0.68 if pal["is_litho"] else 0.28)
            cr.set_line_width(0.95)
            cr.stroke()

        # Subtle overconfident-error gap stem when Phi_4 line sits well above Accuracy bar
        lv = line_vals[i]
        if same_scale and bar_unit == "%" and (lv - v) >= 8.0:
            ly = eff_y0 + eff_h - (min(y_max_r, lv) / y_max_r) * eff_h
            cr.save()
            cr.set_source_rgba(*pal["series"][1], 0.85)
            cr.set_line_width(1.6)
            cr.set_dash([2.5, 2.0])
            cr.move_to(x_centers[i], by)
            cr.line_to(x_centers[i], ly)
            cr.stroke()
            cr.restore()

        if value_mode != "hide":
            vt = _fmt_val(v, bar_unit, value_mode, total=max(1.0, sum(bar_vals)))
            # Place bar value cleanly inside top of tall bars so it never collides with the line above
            if bh >= 22.0 and not pal["is_litho"]:
                _text(cr, vt, x_centers[i], by + 13.0, size=8.5 * font_scale, bold=True, color=(0.98, 0.99, 1.0), align="center", mono=True)
            else:
                _text(cr, vt, x_centers[i], min(eff_y0 + eff_h - 4.0, by - dy3 - 4.0), size=8.4 * font_scale, color=pal["ink"], align="center", mono=True)

        hit_regions.append(
            {
                "kind": "rect",
                "rect": (bx, by, bw, bh),
                "title": f"{fulls[i]}",
                "detail": f"{bar_s['name']}: {v:.1f}{bar_unit} | {line_name}: {lv:.1f}{line_unit}"
                + (f" | Gap: {lv - v:+.1f}%" if same_scale and bar_unit == "%" else ""),
            }
        )

    # Overlaid polyline & markers
    lcol = pal["series"][1]
    lpts = [(x_centers[i], eff_y0 + eff_h - (min(y_max_r, line_vals[i]) / y_max_r) * eff_h) for i in range(n)]
    cr.save()
    cr.set_source_rgb(*lcol)
    cr.set_line_width(2.4)
    cr.move_to(*lpts[0])
    for xk, yk in lpts[1:]:
        cr.line_to(xk, yk)
    cr.stroke()
    cr.restore()

    for i, (xk, yk) in enumerate(lpts):
        _draw_marker(cr, xk, yk, 4.6, 1, lcol, pal["plate"])
        if value_mode != "hide" and same_scale and (line_vals[i] - bar_vals[i]) >= 10.0:
            _text(cr, f"{line_vals[i]:.0f}{line_unit}", xk, max(py0 + 11.0, yk - 9.0), size=8.4 * font_scale, bold=True, color=lcol, align="center", mono=True)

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

    # Isometric depth offsets
    depth_dx = min(pw * 0.19, 26.0 * max(1, m))
    depth_dy = min(ph * 0.22, 20.0 * max(1, m))
    front_w = max(120.0, pw - depth_dx - 54.0)
    front_h = max(90.0, ph - depth_dy)
    fx0 = px0 + 4.0
    fy_base = py0 + ph

    # Back wall, left wall, and floor plane
    bx0, by_base = fx0 + depth_dx, fy_base - depth_dy
    by_top = by_base - front_h

    cr.save()
    # Floor polygon
    cr.move_to(fx0, fy_base)
    cr.line_to(fx0 + front_w, fy_base)
    cr.line_to(bx0 + front_w, by_base)
    cr.line_to(bx0, by_base)
    cr.close_path()
    cr.set_source_rgba(*pal["ink"], 0.06 if not pal["is_litho"] else 0.08)
    cr.fill()

    # Back wall + horizontal gridlines (batched into 1 stroke pass)
    cr.rectangle(bx0, by_top, front_w, front_h)
    cr.set_source_rgba(*pal["ink"], 0.03)
    cr.fill()
    if bool(opts.get("show_grid", True)):
        cr.set_source_rgba(*pal["grid"], 0.55)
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
    cr.set_source_rgba(*pal["ink"], 0.65)
    cr.set_line_width(1.1)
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
    # Each prism keeps its own tight local Cairo bbox (avoids wide union-bbox Pixman mask penalties).
    for row_i in reversed(range(m)):
        s = series_list[row_i]
        ox = row_i * step_dx
        oy = -row_i * step_dy
        for i in range(n):
            v = max(0.0, float(s["values"][i]))
            bh = max(2.0, (min(y_max, v) / y_max) * front_h)
            bx = fx0 + (i + 0.5) * slot_w - bar_w * 0.5 + ox
            by = fy_base + oy - bh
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
        rx_lbl = fx0 + front_w + ox + prism_dx + 6.0
        _text(cr, _fit_text(cr, str(s["name"]), 74.0, 8.8 * font_scale), rx_lbl, ry_lbl, size=8.8 * font_scale, bold=True, color=pal["series"][row_i % len(pal["series"])], valign="middle")

    x_centers = [fx0 + (i + 0.5) * slot_w for i in range(n)]
    _draw_x_category_labels(cr, cats, x_centers, fy_base, slot_w, pal, label_mode=str(opts.get("label_mode") or "near"), font_scale=font_scale)


def _draw_isotype_glyph(
    cr: cairo.Context,
    x: float,
    y: float,
    sz: float,
    col: tuple[float, float, float],
    pal: Mapping[str, Any],
) -> None:
    """Draw one crisp clean-room miniature CRT workstation / instrument unit glyph."""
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
    """ISOTYPE Pictorial Symbol Chart (Horizontal or Vertical with clipped partial final glyph)."""
    cats = list(dataset.get("categories") or [])[:10]
    fulls = list(dataset.get("full_labels") or cats)[:10]
    series_list = list(dataset.get("series") or [])
    if not cats or not series_list:
        return

    s0 = series_list[0]
    vals = [max(0.0, float(v)) for v in s0["values"][: len(cats)]]
    unit = str(s0.get("unit") or "")
    max_v = max(vals, default=1.0)
    vertical = str(opts.get("symbol_orient") or "horizontal") == "vertical"
    value_mode = str(opts.get("value_mode") or "actual")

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

    # Unit Key Pill in bottom-right
    key_txt = f"1 glyph = {unit_per_glyph:.0f}{unit} ({s0['name']})"
    _draw_isotype_glyph(cr, px0 + pw - 196.0, py0 + ph + 16.0, 14.0, pal["series"][0], pal)
    _text(cr, key_txt, px0 + pw - 178.0, py0 + ph + 27.0, size=9.2 * font_scale, color=pal["muted"], mono=True)

    if not vertical:
        fs = 9.8 * font_scale
        cr.select_font_face("sans-serif", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_NORMAL)
        cr.set_font_size(fs)
        lbl_w = min(pw * 0.34, max(82.0, max((cr.text_extents(c).width for c in cats), default=60.0) + 12.0))
        gx0 = px0 + lbl_w
        avail_w = max(80.0, pw - lbl_w - 54.0)
        row_h = ph / max(1, n)
        g_size = max(10.0, min(22.0, row_h * 0.70, (avail_w / max(1, max_glyphs)) * 0.80))
        g_step = g_size + max(3.0, g_size * 0.22)

        # Left vertical axis
        cr.set_source_rgba(*pal["ink"], 0.72)
        cr.set_line_width(1.1)
        cr.move_to(gx0 - 2.0, py0)
        cr.line_to(gx0 - 2.0, py0 + ph)
        cr.stroke()

        for i in range(n):
            rcy = py0 + (i + 0.5) * row_h
            fitted = _fit_text(cr, cats[i], lbl_w - 10.0, fs)
            _text(cr, fitted, gx0 - 8.0, rcy, size=fs, color=pal["ink"], align="right", valign="middle")

            cnt = vals[i] / unit_per_glyph
            full_cnt = int(math.floor(cnt + 1e-6))
            frac = max(0.0, cnt - full_cnt)
            col = pal["series"][0 if (unit != "%" or vals[i] >= 75.0) else 1]

            for k in range(full_cnt):
                _draw_isotype_glyph(cr, gx0 + 4.0 + k * g_step, rcy - g_size * 0.5, g_size, col, pal)
            if frac >= 0.08:
                gx = gx0 + 4.0 + full_cnt * g_step
                cr.save()
                cr.rectangle(gx, rcy - g_size * 0.5, g_size * frac, g_size)
                cr.clip()
                _draw_isotype_glyph(cr, gx, rcy - g_size * 0.5, g_size, col, pal)
                cr.restore()

            end_x = gx0 + 6.0 + max(0.5, cnt) * g_step + 4.0
            if value_mode != "hide":
                vt = _fmt_val(vals[i], unit, value_mode, total=max(1.0, sum(vals)))
                _text(cr, vt, min(px0 + pw - 6.0, end_x), rcy, size=9.0 * font_scale, bold=True, color=pal["ink"], valign="middle", mono=True)
            hit_regions.append(
                {
                    "kind": "rect",
                    "rect": (gx0, py0 + i * row_h, max(24.0, end_x - gx0), row_h),
                    "title": fulls[i],
                    "detail": f"{vals[i]:.1f}{unit} ({cnt:.2f} glyphs @ {unit_per_glyph:.0f}{unit}/glyph)",
                }
            )
    else:
        # Vertical ISOTYPE columns
        slot_w = pw / max(1, n)
        g_size = max(10.0, min(22.0, slot_w * 0.62, (ph / max(1, max_glyphs)) * 0.78))
        g_step = g_size + max(2.5, g_size * 0.20)
        cr.set_source_rgba(*pal["ink"], 0.72)
        cr.set_line_width(1.1)
        cr.move_to(px0, py0 + ph)
        cr.line_to(px0 + pw, py0 + ph)
        cr.stroke()
        x_centers = [px0 + (i + 0.5) * slot_w for i in range(n)]
        for i in range(n):
            xc = x_centers[i]
            cnt = vals[i] / unit_per_glyph
            full_cnt = int(math.floor(cnt + 1e-6))
            frac = max(0.0, cnt - full_cnt)
            col = pal["series"][0 if (unit != "%" or vals[i] >= 75.0) else 1]
            for k in range(full_cnt):
                gy = py0 + ph - (k + 1) * g_step
                _draw_isotype_glyph(cr, xc - g_size * 0.5, gy, g_size, col, pal)
            if frac >= 0.08:
                gy = py0 + ph - (full_cnt + 1) * g_step
                cr.save()
                cr.rectangle(xc - g_size * 0.5, gy + g_size * (1.0 - frac), g_size, g_size * frac)
                cr.clip()
                _draw_isotype_glyph(cr, xc - g_size * 0.5, gy, g_size, col, pal)
                cr.restore()
            top_y = py0 + ph - max(0.5, cnt) * g_step - 5.0
            if value_mode != "hide":
                vt = _fmt_val(vals[i], unit, value_mode, total=max(1.0, sum(vals)))
                _text(cr, vt, xc, max(py0 + 10.0, top_y), size=8.6 * font_scale, color=pal["ink"], align="center", mono=True)
            hit_regions.append(
                {
                    "kind": "rect",
                    "rect": (xc - g_size, top_y, g_size * 2.0, py0 + ph - top_y),
                    "title": fulls[i],
                    "detail": f"{vals[i]:.1f}{unit} ({cnt:.2f} glyphs)",
                }
            )
        _draw_x_category_labels(cr, cats, x_centers, py0 + ph, slot_w, pal, label_mode=str(opts.get("label_mode") or "near"), font_scale=font_scale)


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

        cr.fill_preserve()
        cr.set_source_rgba(*pal["ink"], 0.72 if pal["is_litho"] else 0.35)
        cr.set_line_width(1.2)
        cr.stroke()

        # Crisp region title, model count, and live metric (backing card on stippled No-Graded tiles)
        cx = rx + rw * 0.5
        cy = ry + rh * 0.5
        if val is None:
            pw_b = min(rw - 12.0, 118.0)
            ph_b = min(rh - 10.0, 44.0)
            cr.rectangle(cx - pw_b * 0.5, cy - ph_b * 0.5, pw_b, ph_b)
            cr.set_source_rgba(*pal["plate"], 0.92)
            cr.fill()
        _text(cr, _fit_text(cr, fam, max(24.0, rw - 10.0), 10.5 * font_scale), cx, cy - 12.0 * font_scale, size=10.5 * font_scale, bold=True, color=text_col, align="center", valign="middle")
        if val is not None:
            v_str = f"{float(val):.1f}%" if value_mode != "hide" else ""
            if v_str:
                _text(cr, v_str, cx, cy + 5.0 * font_scale, size=13.0 * font_scale, bold=True, color=text_col, align="center", valign="middle", mono=True)
            sub = f"{rec['model_count']}m | n={rec['graded']}"
            if rec.get("phi4_pct") is not None and rh >= 74.0 and rw >= 145.0:
                sub += f" | Phi4 {rec['phi4_pct']:.0f}%"
            sub_fit = _fit_text(cr, sub, max(24.0, rw - 10.0), 8.4 * font_scale)
            _text(cr, sub_fit, cx, cy + 21.0 * font_scale, size=8.4 * font_scale, color=text_col, alpha=0.88, align="center", valign="middle", mono=True)
            detail = f"Acc {float(val):.1f}% | {rec['correct']}/{rec['graded']} | {rec['model_count']} models ({', '.join(rec.get('models', [])[:3])})"
        else:
            cnt_txt = f"{rec['n']} ungraded" if rec.get("n", 0) > 0 else "No probes"
            cnt_fit = _fit_text(cr, cnt_txt, max(24.0, rw - 10.0), 8.8 * font_scale)
            _text(cr, cnt_fit, cx, cy + 6.0 * font_scale, size=8.8 * font_scale, color=text_col, align="center", valign="middle", mono=True)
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
    scale_hdr = "Auto 5-Band" if (map_mode == "auto_5band" and r_span < 99.9) else "Accuracy Scale"
    _text(cr, scale_hdr, kx, py0 + 12.0, size=9.6 * font_scale, bold=True, color=pal["ink"])
    ranges = tuple(f"{band_edges[4 - k]:.0f} - {band_edges[5 - k]:.0f}%" for k in range(5))
    box_h = min(30.0, (ph - 58.0) / 6.0)
    for k in range(5):
        band = 4 - k
        by = py0 + 24.0 + k * (box_h + 4.0)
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
        _text(cr, ranges[k], kx + 26.0, by + box_h * 0.5, size=9.0 * font_scale, color=pal["ink"], valign="middle", mono=True)

    # No-Data swatch at bottom of key
    nd_y = py0 + 24.0 + 5 * (box_h + 4.0) + 4.0
    cr.rectangle(kx, nd_y, 20.0, box_h * 0.85)
    pat_nd = _make_hatch_pattern("stipple", pal["muted"], pal["plate"], alpha=0.85)
    cr.set_source(pat_nd if pat_nd is not None else cairo.SolidPattern(*pal["plate"]))
    cr.fill_preserve()
    cr.set_source_rgba(*pal["ink"], 0.50)
    cr.set_line_width(0.8)
    cr.stroke()
    _text(cr, "No Graded", kx + 26.0, nd_y + box_h * 0.42, size=8.8 * font_scale, color=pal["muted"], valign="middle", mono=True)


# ---------------------------------------------------------------------------
# Public Unified Render & PNG Export API
# ---------------------------------------------------------------------------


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
    """Render any of the 10 clean-room graph types onto a Cairo context."""
    cfg = normalize_graph_prefs(opts)
    dataset = apply_data_window_transforms(dataset, cfg)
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

    # Outer backdrop + archival plate frame (double rule on Litho Plate '87)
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

    spec = GEM_GRAPH_BY_ID[cfg["graph_type"]]
    title_x = pad + 18.0
    title_y = pad + 26.0 * fs
    title_str = f"{dataset.get('title') or 'GEM Telemetry'}  ·  {spec.label}"
    _text(cr, title_str, title_x, title_y, size=13.0 * fs, bold=True, color=pal["ink"])

    sub_parts = [str(dataset.get("subtitle") or "")]
    if cfg["enhanced_3d"] and cfg["graph_type"] in ("pie", "area", "vbar", "hbar", "line_bar", "map"):
        sub_parts.append("Enhanced 3D")
    if pal["is_litho"]:
        sub_parts.append("Litho Hatch '87")
    sub_str = " | ".join(p for p in sub_parts if p)
    _text(cr, _fit_text(cr, sub_str, max(120.0, w - 2 * pad - 36.0), 9.6 * fs), title_x, title_y + 16.0 * fs, size=9.6 * fs, color=pal["muted"], mono=True)

    # Empty standby state (zero fabricated data!)
    if not dataset.get("has_data"):
        cy = h * 0.52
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

    # Legend strip for multi-series Cartesian charts
    gtype = cfg["graph_type"]
    legend_h = 0.0
    legend_y = title_y + 24.0 * fs
    if gtype in ("line", "area", "vbar", "hbar", "line_bar", "bar_3d") and cfg["label_mode"] != "hide":
        stacked = cfg["bar_mode"] == "stacked" and gtype in ("vbar", "hbar", "area")
        s_src = list(dataset.get("stacked_series") or dataset.get("series") or [])[:4] if stacked else list(dataset.get("series") or [])[:3]
        if gtype == "vbar" or gtype == "hbar":
            s_src = s_src[: (3 if stacked else 2)]
        leg_items: list[tuple[str, int, str]] = []
        if gtype == "line_bar":
            if s_src:
                leg_items.append((str(s_src[0]["name"]), 0, "box"))
            if len(s_src) >= 2:
                leg_items.append((str(s_src[1]["name"]), 1, "line"))
            else:
                leg_items.append(("Cohort Mean", 1, "line"))
        else:
            kind = "line" if gtype == "line" else "box"
            for i, s in enumerate(s_src):
                leg_items.append((str(s["name"]), i, kind))
        legend_h = _draw_legend_strip(cr, leg_items, title_x, legend_y, w - 2 * pad - 36.0, pal, font_scale=fs)

    # Plot rectangle
    left_m = 56.0 if gtype in ("line", "area", "scatter", "vbar", "line_bar", "bar_3d") else 22.0
    right_m = 24.0
    top_y = legend_y + legend_h + 10.0
    bot_m = 62.0 if gtype in ("line", "area", "vbar", "line_bar", "bar_3d") else (46.0 if gtype in ("scatter", "symbol") else 28.0)
    px0 = pad + left_m
    py0 = top_y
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
    }
    dispatch[gtype](cr, px0, py0, pw, ph, dataset, cfg, pal, regions, fs)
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

        # 2. Live Dataset Lens Dropdown
        self.dataset_combo = Gtk.ComboBoxText()
        for ds in GEM_GRAPH_DATASETS:
            self.dataset_combo.append(ds.id, ds.label)
        self.dataset_combo.set_active_id("models_accuracy")
        self.dataset_combo.set_tooltip_text("Choose which live SHA-384 telemetry lens to project")
        self.dataset_combo.connect("changed", self._on_dataset_changed)
        bar.pack_start(self.dataset_combo, False, False, 0)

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
        if self._csv_dataset is not None:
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
        spec = GEM_GRAPH_BY_ID[opts["graph_type"]]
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
        outer.show_all()
        pop.add(outer)
        pop.popup()
        self._open_popovers.append(pop)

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
        pop.popup()
        self._open_popovers.append(pop)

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
