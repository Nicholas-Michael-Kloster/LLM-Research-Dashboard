"""Clean-Room GEM Wordchart Studio & Dual Visual/Handout Engine (Chapters 7 & 8).

Projects live SHA-384 GEM telemetry (`LiveHudTracker`, `events`, and
`OnlineLinearRegression`) into structured, template-driven typographic visuals
with 100% original procedural PyCairo rendering, zero fabricated data, and zero
external dependencies:

  1. ``executive_banded``  - Bold header bar, tinted subtitle strip, 2-column
                             zebra-banded rows with checkmarks & solid footers.
  2. ``clean_checklist``   - Open minimal centered title, airy whitespace,
                             hollow-square bullets, decimal-aligned 2-column.
  3. ``three_act_brief``   - 3-Act presentation sequence (Beginning / Middle /
                             End) with Roman -> Alpha outline hierarchy.
  4. ``scoreboard_2col``   - Dedicated 2-column decimal-aligned telemetry
                             scoreboard spotlighting abliterated/sharp outliers.
  5. ``outline_3level``    - 3-level hierarchical research outline with Next
                             Style chaining (I. -> A. -> 1.).
  6. ``split_visual_graph`` - 16:9 composite plate pairing a structured
                             Wordchart beside any live 10-Type Graph Gallery
                             figure (`gem_graph_gallery.render_graph_gallery`).

Supports Chapter 8 dual-version output:
  - Visual Mode: clean highlight plate (2x HiDPI PNG / PDF Page 1).
  - Handout Mode: Visual + Audience/Purpose + Speaker Notes + Full Per-Model
    Metrics Table + SHA-384 Provenance Footer (PDF Page 2 / Markdown Handout).

Constitutional Axiom:
  measurement != evidence != belief update != action
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
import hashlib
import json
import math
from pathlib import Path
import re
import struct
from typing import Any, Callable, Mapping, Sequence

import cairo

from .gem_graph_gallery import (
    GEM_GRAPH_DATASETS,
    GEM_GRAPH_TYPES,
    classify_model_family,
    extract_graph_dataset,
    normalize_graph_prefs,
    render_graph_gallery,
    shorten_model_label,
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

# ---------------------------------------------------------------------------
# GEM WordChart (Aug 1987) Canonical 4-Zone Specs, Sizes, Decimal & Layout Math
# ---------------------------------------------------------------------------

WORDCHART_TOOLKIT_SIZES: tuple[int, ...] = (14, 20, 28, 36, 72)
WORDCHART_GEM_BORDER_MAX_BYTES: int = 4000

WORDCHART_ZONE_SPECS: dict[str, dict[str, Any]] = {
    "title": {
        "label": "Title",
        "default_size_pt": 36,
        "bold": True,
        "italic": True,
        "style_code": "BI",
        "default_rows": 1,
        "max_rows": 2,
    },
    "column_heading": {
        "label": "Column Heading",
        "default_size_pt": 28,
        "bold": True,
        "italic": False,
        "style_code": "B",
        "default_rows": 1,
        "max_rows": 1,
    },
    "body": {
        "label": "Body",
        "default_size_pt": 20,
        "bold": False,
        "italic": False,
        "style_code": "N",
        "default_rows": 8,
        "max_rows": 26,
    },
    "footer": {
        "label": "Footer",
        "default_size_pt": 20,
        "bold": False,
        "italic": True,
        "style_code": "I",
        "default_rows": 1,
        "max_rows": 2,
    },
}

DECIMAL_ALIGN_ALLOWED_CHARS: frozenset[str] = frozenset("0123456789 $.,-+")

_NON_BODY_ZONE_PREFIXES: tuple[str, ...] = (
    "TITLE",
    "SUBTITLE",
    "COLUMN HEADING",
    "COL HEADING",
    "COL_HEADING",
    "HEADER",
    "HEADING",
    "FOOTER",
)


def validate_zone_row_count(zone_name: str, row_count: int) -> bool:
    """Validate row count against GEM WordChart 4-zone caps (Title<=2, ColHdr<=1, Body<=26, Footer<=2)."""
    key = str(zone_name or "").strip().lower().replace(" ", "_")
    if key not in WORDCHART_ZONE_SPECS:
        raise KeyError(
            f"Unknown WordChart zone {zone_name!r}; expected one of {tuple(WORDCHART_ZONE_SPECS.keys())}"
        )
    n = int(row_count)
    return 0 <= n <= int(WORDCHART_ZONE_SPECS[key]["max_rows"])


def is_body_zone_style(style_name: str) -> bool:
    """Return True iff `style_name` belongs to the GEM WordChart Body zone (eligible for decimal alignment)."""
    sn = str(style_name or "").strip().upper()
    if not sn:
        return False
    for pref in _NON_BODY_ZONE_PREFIXES:
        if sn == pref or sn.startswith(pref + " ") or sn.startswith(pref + "_"):
            return False
    return True


def is_decimal_alignable(text: str) -> bool:
    """GEM WordChart p. 4-15 strict numeric check for decimal-tab alignment.

    Returns True iff stripped text is non-empty, contains at least one ASCII digit,
    contains at most one decimal point, and every character is in
    `{0-9, ' ', '$', '.', ',', '-', '+'}` (strings with letters are rejected; pure
    integers without `.` are accepted and right-aligned onto the decimal column).
    """
    raw = str(text or "")
    stripped = raw.strip()
    if not stripped:
        return False
    if not any("0" <= ch <= "9" for ch in stripped):
        return False
    if stripped.count(".") > 1:
        return False
    return all(ch in DECIMAL_ALIGN_ALLOWED_CHARS for ch in raw)


def compute_decimal_aligned_x(
    text: str,
    *,
    is_body_zone: bool,
    anchor_x: float,
    min_x: float,
    max_x: float,
    measure_fn: Callable[[str], float],
) -> float:
    """Compute horizontal draw coordinate for GEM WordChart p. 4-15 decimal tab alignment.

      - Non-Body zones or non-decimal-alignable strings stay left-aligned at `min_x`.
      - Strings with `.` align their decimal point onto `anchor_x`.
      - Pure integers without `.` right-align their trailing digit onto `anchor_x`.
    """
    if not is_body_zone or not is_decimal_alignable(text):
        return float(min_x)
    s = str(text).strip()
    total_w = float(measure_fn(s))
    dot_idx = s.find(".")
    if dot_idx >= 0:
        prefix_w = float(measure_fn(s[:dot_idx])) if dot_idx > 0 else 0.0
        cand_x = float(anchor_x) - prefix_w
    else:
        cand_x = float(anchor_x) - total_w
    upper_x = max(float(min_x), float(max_x) - total_w)
    return max(float(min_x), min(upper_x, cand_x))


def distribute_zone_rows(
    z_top: float,
    z_bot: float,
    row_heights: Sequence[float],
) -> list[tuple[float, float]]:
    """GEM WordChart p. 4-19 even vertical row distribution across `[z_top, z_bot]`.

    Returns `[(row_y, row_h), ...]` for `m = len(row_heights)` rows:
      - When `sum(h_j) < z_bot - z_top`, sets `gap = ((z_bot - z_top) - sum(h_j)) / (m + 1)`
        so top margin, inter-row spacing, and bottom margin are identically `gap`.
      - When `sum(h_j) >= z_bot - z_top`, scales row heights proportionally to fit cleanly
        within `[z_top, z_bot]` with zero overlap or overflow.
    """
    m = len(row_heights)
    if m == 0:
        return []
    top = float(z_top)
    zone_h = max(0.0, float(z_bot) - top)
    hs = [max(0.0, float(h)) for h in row_heights]
    total_h = sum(hs)
    if zone_h <= 1e-12:
        return [(top, 0.0) for _ in range(m)]
    if total_h < zone_h:
        gap = (zone_h - total_h) / float(m + 1)
        out: list[tuple[float, float]] = []
        cur = top + gap
        for h_j in hs:
            out.append((cur, h_j))
            cur += h_j + gap
        return out
    scale = (zone_h / total_h) if total_h > 1e-12 else 1.0
    out = []
    cur = top
    for h_j in hs:
        eff_h = h_j * scale
        out.append((cur, eff_h))
        cur += eff_h
    return out


# ---------------------------------------------------------------------------
# Theme-Neutral GTK CSS (Zero `background-color`, Zero Forbidden Surface Hexes)
# ---------------------------------------------------------------------------

WORDCHART_CSS: str = """
.gem-wc-bar {
    padding: 4px 8px;
    border-bottom: 1px solid alpha(@theme_fg_color, 0.12);
}
.gem-wc-ruler {
    padding: 3px 8px;
    border-bottom: 1px solid alpha(@theme_fg_color, 0.10);
    background: alpha(@theme_fg_color, 0.03);
}
.gem-wc-btn {
    padding: 3px 8px;
    border-radius: 6px;
    border: 1px solid alpha(@theme_fg_color, 0.15);
    background: alpha(@theme_fg_color, 0.04);
    background-image: none;
    box-shadow: none;
    font-size: 11px;
}
.gem-wc-btn:hover {
    background: alpha(@theme_fg_color, 0.10);
    border-color: alpha(@theme_fg_color, 0.28);
}
.gem-wc-btn-active {
    border-color: #3B82F6;
    background: alpha(#3B82F6, 0.18);
    font-weight: 700;
}
.gem-wc-btn-pink {
    border-color: alpha(#EC4899, 0.65);
    background: alpha(#EC4899, 0.14);
    font-weight: 700;
}
.gem-wc-tile {
    padding: 7px 6px 5px 6px;
    border-radius: 9px;
    border: 1px solid alpha(@theme_fg_color, 0.12);
    background: alpha(@theme_fg_color, 0.03);
    background-image: none;
    box-shadow: none;
    min-width: 118px;
}
.gem-wc-tile:hover {
    background: alpha(@theme_fg_color, 0.10);
    border-color: alpha(@theme_fg_color, 0.28);
}
.gem-wc-tile-active {
    border-color: #3B82F6;
    background: alpha(#3B82F6, 0.20);
}
.gem-wc-tile-lbl {
    font-size: 11px;
    font-weight: 600;
}
.gem-wc-editor {
    padding: 8px 10px;
    border-left: 1px solid alpha(@theme_fg_color, 0.12);
}
.gem-wc-sec-hdr {
    font-size: 10px;
    font-weight: 700;
    opacity: 0.68;
}
.gem-wc-readout {
    padding: 4px 10px;
    border-top: 1px solid alpha(@theme_fg_color, 0.10);
    font-size: 11px;
    opacity: 0.85;
}
"""

# ---------------------------------------------------------------------------
# Pure-Python Style, Template, Block & Document Data Model
# ---------------------------------------------------------------------------

VALID_FAMILIES: tuple[str, ...] = ("sans", "serif", "mono")
VALID_ALIGNS: tuple[str, ...] = ("left", "center", "right", "justify")
VALID_FILL_PATTERNS: tuple[str, ...] = ("none", "solid", "diag", "cross", "hrule", "stipple")
VALID_OUTLINE_TYPES: tuple[str, ...] = ("none", "solid", "dashed")
VALID_OUTLINE_NUMS: tuple[str, ...] = ("none", "roman", "alpha", "arabic", "lower")
VALID_BULLETS: tuple[str, ...] = (
    "none", "check", "square_open", "square_solid", "diamond", "arrow", "disc", "dash",
)


@dataclass
class WordchartTextStyle:
    """Typography attributes for one paragraph style or column."""

    family: str = "sans"  # sans | serif | mono
    size_pt: float = 13.0
    bold: bool = False
    italic: bool = False
    color_role: str = "ink"  # ink | muted | blue | pink | ok | warn | danger | inv_ink


@dataclass
class WordchartSpacing:
    """Paragraph spacing inside and outside the paragraph block rectangle."""

    space_above_px: float = 5.0
    space_below_px: float = 5.0
    pad_y_px: float = 6.0
    interline_px: float = 4.0


@dataclass
class WordchartAreaStyle:
    """Box fill pattern and border outline rendered behind a paragraph block."""

    fill_pattern: str = "none"  # none | solid | diag | cross | hrule | stipple
    fill_role: str = "none"  # none | header | subtitle | band | band_alt | footer | blue | pink
    fill_alpha: float = 0.92
    outline_type: str = "none"  # none | solid | dashed
    outline_role: str = "frame"  # frame | blue | pink | ink
    outline_width: float = 1.0


@dataclass
class WordchartOutlineStyle:
    """Hierarchical outline numbering and Next Style chaining."""

    numbering: str = "none"  # none | roman | alpha | arabic | lower
    field_px: float = 28.0
    space_after_px: float = 6.0
    outdent: bool = True
    next_style: str = ""


@dataclass
class WordchartBulletStyle:
    """Procedural vector bullet settings (with independent Column-2 bullet)."""

    glyph: str = "none"  # none | check | square_open | square_solid | diamond | arrow | disc | dash
    color_role: str = "blue"
    space_after_px: float = 8.0
    outdent: bool = True
    col2_glyph: str = "none"


@dataclass
class WordchartLineSettings:
    """Ruler alignment, margins, indent/outdent, decimal tab, and 2-column break."""

    align: str = "left"  # left | center | right | justify
    margin_left_frac: float = 0.03
    margin_right_frac: float = 0.03
    indent_frac: float = 0.0
    decimal_tab_frac: float | None = None
    col_break_frac: float | None = None  # e.g. 0.48 creates 2 independent columns
    col_breaks_frac: tuple[float, ...] = ()  # e.g. (0.36, 0.68) for 3-col, (0.27, 0.52, 0.76) for 4-col
    free_form: bool = False


@dataclass
class WordchartParagraphStyle:
    """Named paragraph style shared by all blocks assigned to it."""

    name: str
    text: WordchartTextStyle = field(default_factory=WordchartTextStyle)
    col2_text: WordchartTextStyle | None = None
    col3_text: WordchartTextStyle | None = None
    col4_text: WordchartTextStyle | None = None
    spacing: WordchartSpacing = field(default_factory=WordchartSpacing)
    area: WordchartAreaStyle = field(default_factory=WordchartAreaStyle)
    outline: WordchartOutlineStyle = field(default_factory=WordchartOutlineStyle)
    bullet: WordchartBulletStyle = field(default_factory=WordchartBulletStyle)
    line: WordchartLineSettings = field(default_factory=WordchartLineSettings)

    def clone(self, new_name: str | None = None) -> "WordchartParagraphStyle":
        ln_d = asdict(self.line)
        ln_d["col_breaks_frac"] = tuple(self.line.col_breaks_frac)
        return WordchartParagraphStyle(
            name=new_name if new_name is not None else self.name,
            text=WordchartTextStyle(**asdict(self.text)),
            col2_text=WordchartTextStyle(**asdict(self.col2_text)) if self.col2_text is not None else None,
            col3_text=WordchartTextStyle(**asdict(self.col3_text)) if self.col3_text is not None else None,
            col4_text=WordchartTextStyle(**asdict(self.col4_text)) if self.col4_text is not None else None,
            spacing=WordchartSpacing(**asdict(self.spacing)),
            area=WordchartAreaStyle(**asdict(self.area)),
            outline=WordchartOutlineStyle(**asdict(self.outline)),
            bullet=WordchartBulletStyle(**asdict(self.bullet)),
            line=WordchartLineSettings(**ln_d),
        )


@dataclass
class WordchartBlock:
    """One editable paragraph block inside a Wordchart document (1..4 columns or free-form)."""

    style_name: str
    col1: str
    col2: str = ""
    act_tag: str = "middle"  # beginning | middle | end | note
    highlight_role: str = ""  # optional semantic accent ("pink", "blue", "ok", "warn")
    col3: str = ""
    col4: str = ""
    free_x_frac: float | None = None
    free_y_frac: float | None = None
    free_w_frac: float | None = None
    free_h_frac: float | None = None


@dataclass
class ZoneMarker:
    """Draggable horizontal WordChart zone divider with proportional auto-spacing."""

    marker_id: str
    label: str
    y_frac: float  # normalized vertical position in (0.0, 1.0)
    min_y_frac: float = 0.05
    max_y_frac: float = 0.95
    locked: bool = False
    block_indices: list[int] = field(default_factory=list)

    def __post_init__(self) -> None:
        self.min_y_frac = max(0.01, min(0.98, float(self.min_y_frac)))
        self.max_y_frac = max(self.min_y_frac + 0.01, min(0.99, float(self.max_y_frac)))
        self.y_frac = max(self.min_y_frac, min(self.max_y_frac, float(self.y_frac)))

    def to_dict(self) -> dict[str, Any]:
        return {
            "marker_id": self.marker_id,
            "label": self.label,
            "y_frac": self.y_frac,
            "min_y_frac": self.min_y_frac,
            "max_y_frac": self.max_y_frac,
            "locked": self.locked,
            "block_indices": list(self.block_indices),
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "ZoneMarker":
        return cls(
            marker_id=str(data.get("marker_id", "zm_0")),
            label=str(data.get("label", "Zone")),
            y_frac=float(data.get("y_frac", 0.5)),
            min_y_frac=float(data.get("min_y_frac", 0.05)),
            max_y_frac=float(data.get("max_y_frac", 0.95)),
            locked=bool(data.get("locked", False)),
            block_indices=[int(i) for i in data.get("block_indices", [])],
        )


@dataclass
class GemBorderSpec:
    """Custom `.GEM` border parsed via Color-0 bottom-layer locator rectangle."""

    source_name: str
    canvas_width: float
    canvas_height: float
    locator_rect: tuple[float, float, float, float]  # (x, y, w, h) in source GEM coords
    locator_norm: tuple[float, float, float, float]  # (nx, ny, nw, nh) in [0..1]
    border_objects: list[dict[str, Any]] = field(default_factory=list)
    sha384: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "source_name": self.source_name,
            "canvas_width": self.canvas_width,
            "canvas_height": self.canvas_height,
            "locator_rect": list(self.locator_rect),
            "locator_norm": list(self.locator_norm),
            "border_objects": [dict(o) for o in self.border_objects],
            "sha384": self.sha384,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "GemBorderSpec":
        lr = tuple(float(v) for v in data.get("locator_rect", (0.0, 0.0, 1.0, 1.0)))
        ln = tuple(float(v) for v in data.get("locator_norm", (0.08, 0.08, 0.84, 0.84)))
        return cls(
            source_name=str(data.get("source_name", "border.gem")),
            canvas_width=float(data.get("canvas_width", 960.0)),
            canvas_height=float(data.get("canvas_height", 600.0)),
            locator_rect=(lr[0], lr[1], lr[2], lr[3]),
            locator_norm=(ln[0], ln[1], ln[2], ln[3]),
            border_objects=[dict(o) for o in data.get("border_objects", []) if isinstance(o, Mapping)],
            sha384=str(data.get("sha384", "")),
        )


@dataclass
class WordchartAudiencePlan:
    """Chapter 8 audience, purpose, takeaway, and Q&A planning card."""

    purpose: str = "Summarize verified live model telemetry and calibration findings."
    audience: str = "AI safety & systems researchers"
    takeaway: str = "Distinguish calibrated models from high-sharpness error outliers."
    qa_plan: str = "Full per-model table and SHA-384 receipts in Page 2 Handout."


@dataclass(frozen=True)
class WordchartTemplateSpec:
    """Declarative reusable Wordchart template (clean-room equivalent of .PTW)."""

    id: str
    label: str
    short_label: str
    description: str
    style_order: tuple[str, ...]
    styles: Mapping[str, WordchartParagraphStyle]
    split_graph: bool = False
    paper_frame: str = "double"  # double | single | clean


@dataclass(frozen=True)
class WordchartLensSpec:
    """Live telemetry projection lens populating a Wordchart document."""

    id: str
    label: str
    description: str


@dataclass
class WordchartDocument:
    """Complete live or user-edited Wordchart visual + paired Handout state."""

    session_id: str = ""
    lens_id: str = "executive_highlights"
    template_id: str = "executive_banded"
    blocks: list[WordchartBlock] = field(default_factory=list)
    styles: dict[str, WordchartParagraphStyle] = field(default_factory=dict)
    audience_plan: WordchartAudiencePlan = field(default_factory=WordchartAudiencePlan)
    speaker_notes: list[str] = field(default_factory=list)
    full_model_rows: list[dict[str, Any]] = field(default_factory=list)
    summary_kpis: dict[str, Any] = field(default_factory=dict)
    sha384_footer: str = ""
    embedded_graph_type: str = "line_bar"
    embedded_graph_dataset: str = "models_accuracy"
    has_data: bool = False
    advisory_only: bool = True
    zone_markers: list[ZoneMarker] = field(default_factory=list)
    border: GemBorderSpec | None = None


# ---------------------------------------------------------------------------
# Built-In Reusable Wordchart Templates (6 Contrasting Clean-Room Designs)
# ---------------------------------------------------------------------------


def _make_builtin_templates() -> tuple[WordchartTemplateSpec, ...]:
    # 1. Banded Executive Card (bold header bar, tinted subtitle, 2-col banded checkmark rows, solid footers)
    t1_styles = {
        "TITLE": WordchartParagraphStyle(
            name="TITLE",
            text=WordchartTextStyle(family="sans", size_pt=19.0, bold=True, color_role="inv_ink"),
            spacing=WordchartSpacing(space_above_px=0.0, space_below_px=4.0, pad_y_px=8.0, interline_px=3.0),
            area=WordchartAreaStyle(fill_pattern="solid", fill_role="header", outline_type="solid", outline_role="frame", outline_width=1.0),
            outline=WordchartOutlineStyle(next_style="SUBTITLE"),
            line=WordchartLineSettings(align="center", margin_left_frac=0.02, margin_right_frac=0.02),
        ),
        "SUBTITLE": WordchartParagraphStyle(
            name="SUBTITLE",
            text=WordchartTextStyle(family="serif", size_pt=12.5, bold=True, italic=True, color_role="ink"),
            spacing=WordchartSpacing(space_above_px=2.0, space_below_px=4.0, pad_y_px=5.0, interline_px=2.5),
            area=WordchartAreaStyle(fill_pattern="hrule", fill_role="subtitle", fill_alpha=0.88, outline_type="solid", outline_role="blue", outline_width=0.9),
            outline=WordchartOutlineStyle(next_style="BODY TEXT 2"),
            line=WordchartLineSettings(align="left", margin_left_frac=0.03, margin_right_frac=0.03),
        ),
        "BODY TEXT": WordchartParagraphStyle(
            name="BODY TEXT",
            text=WordchartTextStyle(family="sans", size_pt=12.0, bold=True, color_role="blue"),
            spacing=WordchartSpacing(space_above_px=6.0, space_below_px=2.0, pad_y_px=4.0, interline_px=3.0),
            area=WordchartAreaStyle(fill_pattern="none", fill_role="none", outline_type="none"),
            outline=WordchartOutlineStyle(next_style="BODY TEXT 2"),
            line=WordchartLineSettings(align="left", margin_left_frac=0.03, margin_right_frac=0.03),
        ),
        "BODY TEXT 2": WordchartParagraphStyle(
            name="BODY TEXT 2",
            text=WordchartTextStyle(family="sans", size_pt=11.5, bold=True, color_role="ink"),
            col2_text=WordchartTextStyle(family="mono", size_pt=11.0, bold=False, color_role="ink"),
            spacing=WordchartSpacing(space_above_px=1.5, space_below_px=1.5, pad_y_px=6.0, interline_px=2.5),
            area=WordchartAreaStyle(fill_pattern="solid", fill_role="band", fill_alpha=0.85, outline_type="solid", outline_role="frame", outline_width=0.75),
            outline=WordchartOutlineStyle(next_style="BODY TEXT 2"),
            bullet=WordchartBulletStyle(glyph="check", color_role="blue", space_after_px=8.0, outdent=True, col2_glyph="none"),
            line=WordchartLineSettings(align="left", margin_left_frac=0.04, margin_right_frac=0.03, decimal_tab_frac=0.61, col_break_frac=0.50),
        ),
        "FOOTER": WordchartParagraphStyle(
            name="FOOTER",
            text=WordchartTextStyle(family="sans", size_pt=11.5, bold=True, color_role="inv_ink"),
            col2_text=WordchartTextStyle(family="mono", size_pt=10.5, bold=True, color_role="inv_ink"),
            spacing=WordchartSpacing(space_above_px=3.0, space_below_px=2.0, pad_y_px=5.5, interline_px=2.0),
            area=WordchartAreaStyle(fill_pattern="solid", fill_role="footer", fill_alpha=0.95, outline_type="solid", outline_role="frame", outline_width=0.9),
            outline=WordchartOutlineStyle(next_style="FOOTER"),
            line=WordchartLineSettings(align="left", margin_left_frac=0.03, margin_right_frac=0.03, col_break_frac=0.62),
        ),
    }

    # 2. Clean Open Checklist (airy typography, hollow-square bullets, decimal-aligned 2-col, zero boxes)
    t2_styles = {
        "TITLE": WordchartParagraphStyle(
            name="TITLE",
            text=WordchartTextStyle(family="sans", size_pt=20.0, bold=True, color_role="ink"),
            spacing=WordchartSpacing(space_above_px=4.0, space_below_px=6.0, pad_y_px=4.0, interline_px=3.0),
            area=WordchartAreaStyle(fill_pattern="none", outline_type="none"),
            outline=WordchartOutlineStyle(next_style="SUBTITLE"),
            line=WordchartLineSettings(align="center", margin_left_frac=0.06, margin_right_frac=0.06),
        ),
        "SUBTITLE": WordchartParagraphStyle(
            name="SUBTITLE",
            text=WordchartTextStyle(family="serif", size_pt=13.0, bold=True, italic=True, color_role="blue"),
            spacing=WordchartSpacing(space_above_px=2.0, space_below_px=10.0, pad_y_px=3.0, interline_px=2.5),
            area=WordchartAreaStyle(fill_pattern="none", outline_type="none"),
            outline=WordchartOutlineStyle(next_style="BODY TEXT 2"),
            line=WordchartLineSettings(align="center", margin_left_frac=0.08, margin_right_frac=0.08),
        ),
        "BODY TEXT": WordchartParagraphStyle(
            name="BODY TEXT",
            text=WordchartTextStyle(family="sans", size_pt=12.0, bold=True, color_role="ink"),
            spacing=WordchartSpacing(space_above_px=8.0, space_below_px=3.0, pad_y_px=2.0, interline_px=2.5),
            area=WordchartAreaStyle(fill_pattern="none", outline_type="none"),
            outline=WordchartOutlineStyle(next_style="BODY TEXT 2"),
            line=WordchartLineSettings(align="left", margin_left_frac=0.08, margin_right_frac=0.06),
        ),
        "BODY TEXT 2": WordchartParagraphStyle(
            name="BODY TEXT 2",
            text=WordchartTextStyle(family="sans", size_pt=12.0, bold=False, color_role="ink"),
            col2_text=WordchartTextStyle(family="mono", size_pt=11.5, bold=False, color_role="muted"),
            spacing=WordchartSpacing(space_above_px=4.0, space_below_px=4.0, pad_y_px=3.0, interline_px=3.0),
            area=WordchartAreaStyle(fill_pattern="none", outline_type="none"),
            outline=WordchartOutlineStyle(next_style="BODY TEXT 2"),
            bullet=WordchartBulletStyle(glyph="square_open", color_role="ink", space_after_px=9.0, outdent=True, col2_glyph="none"),
            line=WordchartLineSettings(align="left", margin_left_frac=0.08, margin_right_frac=0.06, decimal_tab_frac=0.61, col_break_frac=0.48),
        ),
        "FOOTER": WordchartParagraphStyle(
            name="FOOTER",
            text=WordchartTextStyle(family="serif", size_pt=11.5, bold=True, italic=True, color_role="muted"),
            col2_text=WordchartTextStyle(family="mono", size_pt=10.5, bold=False, color_role="blue"),
            spacing=WordchartSpacing(space_above_px=8.0, space_below_px=2.0, pad_y_px=3.0, interline_px=2.0),
            area=WordchartAreaStyle(fill_pattern="none", outline_type="dashed", outline_role="frame", outline_width=0.75),
            outline=WordchartOutlineStyle(next_style="FOOTER"),
            line=WordchartLineSettings(align="center", margin_left_frac=0.08, margin_right_frac=0.08, col_break_frac=None),
        ),
    }

    # 3. 3-Act Research Brief (Beginning / Middle / End with Roman -> Alpha outline)
    t3_styles = {
        "TITLE": WordchartParagraphStyle(
            name="TITLE",
            text=WordchartTextStyle(family="sans", size_pt=18.5, bold=True, color_role="ink"),
            spacing=WordchartSpacing(space_above_px=2.0, space_below_px=4.0, pad_y_px=7.0, interline_px=3.0),
            area=WordchartAreaStyle(fill_pattern="diag", fill_role="band", fill_alpha=0.60, outline_type="solid", outline_role="blue", outline_width=1.2),
            outline=WordchartOutlineStyle(next_style="SUBTITLE"),
            line=WordchartLineSettings(align="left", margin_left_frac=0.03, margin_right_frac=0.03),
        ),
        "SUBTITLE": WordchartParagraphStyle(
            name="SUBTITLE",
            text=WordchartTextStyle(family="mono", size_pt=10.5, bold=False, color_role="muted"),
            spacing=WordchartSpacing(space_above_px=1.0, space_below_px=8.0, pad_y_px=3.0, interline_px=2.5),
            area=WordchartAreaStyle(fill_pattern="none", outline_type="none"),
            outline=WordchartOutlineStyle(next_style="LEVEL 1"),
            line=WordchartLineSettings(align="left", margin_left_frac=0.03, margin_right_frac=0.03),
        ),
        "LEVEL 1": WordchartParagraphStyle(
            name="LEVEL 1",
            text=WordchartTextStyle(family="sans", size_pt=13.0, bold=True, color_role="blue"),
            spacing=WordchartSpacing(space_above_px=7.0, space_below_px=3.0, pad_y_px=4.5, interline_px=2.5),
            area=WordchartAreaStyle(fill_pattern="solid", fill_role="band", fill_alpha=0.65, outline_type="none"),
            outline=WordchartOutlineStyle(numbering="roman", field_px=30.0, space_after_px=6.0, outdent=True, next_style="LEVEL 2"),
            line=WordchartLineSettings(align="left", margin_left_frac=0.04, margin_right_frac=0.03),
        ),
        "LEVEL 2": WordchartParagraphStyle(
            name="LEVEL 2",
            text=WordchartTextStyle(family="sans", size_pt=11.5, bold=False, color_role="ink"),
            col2_text=WordchartTextStyle(family="mono", size_pt=10.8, bold=True, color_role="pink"),
            spacing=WordchartSpacing(space_above_px=2.0, space_below_px=2.0, pad_y_px=3.5, interline_px=2.5),
            area=WordchartAreaStyle(fill_pattern="none", outline_type="none"),
            outline=WordchartOutlineStyle(numbering="alpha", field_px=24.0, space_after_px=6.0, outdent=True, next_style="LEVEL 2"),
            line=WordchartLineSettings(align="left", margin_left_frac=0.09, margin_right_frac=0.03, decimal_tab_frac=0.68, col_break_frac=0.58),
        ),
        "FOOTER": WordchartParagraphStyle(
            name="FOOTER",
            text=WordchartTextStyle(family="mono", size_pt=10.0, bold=True, color_role="muted"),
            spacing=WordchartSpacing(space_above_px=8.0, space_below_px=2.0, pad_y_px=4.5, interline_px=2.0),
            area=WordchartAreaStyle(fill_pattern="none", outline_type="solid", outline_role="frame", outline_width=0.8),
            outline=WordchartOutlineStyle(next_style="FOOTER"),
            line=WordchartLineSettings(align="left", margin_left_frac=0.03, margin_right_frac=0.03),
        ),
    }

    # 4. Two-Column Decimal Scoreboard (precision metric alignment)
    t4_styles = {
        "TITLE": WordchartParagraphStyle(
            name="TITLE",
            text=WordchartTextStyle(family="sans", size_pt=18.0, bold=True, color_role="inv_ink"),
            spacing=WordchartSpacing(space_above_px=0.0, space_below_px=3.0, pad_y_px=7.5, interline_px=2.5),
            area=WordchartAreaStyle(fill_pattern="solid", fill_role="header", outline_type="solid", outline_role="frame", outline_width=1.0),
            outline=WordchartOutlineStyle(next_style="SUBTITLE"),
            line=WordchartLineSettings(align="left", margin_left_frac=0.03, margin_right_frac=0.03),
        ),
        "SUBTITLE": WordchartParagraphStyle(
            name="SUBTITLE",
            text=WordchartTextStyle(family="mono", size_pt=10.5, bold=True, color_role="blue"),
            col2_text=WordchartTextStyle(family="mono", size_pt=10.5, bold=True, color_role="blue"),
            spacing=WordchartSpacing(space_above_px=2.0, space_below_px=3.0, pad_y_px=4.5, interline_px=2.0),
            area=WordchartAreaStyle(fill_pattern="solid", fill_role="subtitle", fill_alpha=0.82, outline_type="solid", outline_role="blue", outline_width=0.9),
            outline=WordchartOutlineStyle(next_style="BODY TEXT 2"),
            line=WordchartLineSettings(align="left", margin_left_frac=0.03, margin_right_frac=0.03, col_break_frac=0.52),
        ),
        "BODY TEXT 2": WordchartParagraphStyle(
            name="BODY TEXT 2",
            text=WordchartTextStyle(family="mono", size_pt=11.0, bold=True, color_role="ink"),
            col2_text=WordchartTextStyle(family="mono", size_pt=11.0, bold=False, color_role="ink"),
            spacing=WordchartSpacing(space_above_px=1.0, space_below_px=1.0, pad_y_px=5.0, interline_px=2.0),
            area=WordchartAreaStyle(fill_pattern="solid", fill_role="band", fill_alpha=0.72, outline_type="solid", outline_role="frame", outline_width=0.6),
            outline=WordchartOutlineStyle(next_style="BODY TEXT 2"),
            bullet=WordchartBulletStyle(glyph="square_solid", color_role="blue", space_after_px=7.0, outdent=True, col2_glyph="none"),
            line=WordchartLineSettings(align="left", margin_left_frac=0.04, margin_right_frac=0.03, decimal_tab_frac=0.62, col_break_frac=0.52),
        ),
        "FOOTER": WordchartParagraphStyle(
            name="FOOTER",
            text=WordchartTextStyle(family="mono", size_pt=10.2, bold=True, color_role="inv_ink"),
            col2_text=WordchartTextStyle(family="mono", size_pt=10.2, bold=True, color_role="inv_ink"),
            spacing=WordchartSpacing(space_above_px=4.0, space_below_px=1.0, pad_y_px=5.0, interline_px=2.0),
            area=WordchartAreaStyle(fill_pattern="solid", fill_role="footer", fill_alpha=0.95, outline_type="solid", outline_role="frame", outline_width=0.9),
            outline=WordchartOutlineStyle(next_style="FOOTER"),
            line=WordchartLineSettings(align="left", margin_left_frac=0.03, margin_right_frac=0.03, col_break_frac=0.52),
        ),
    }

    # 5. 3-Level Research Outline (OUT_3L clean-room: I. -> A. -> 1. with Next Style chaining)
    t5_styles = {
        "TITLE": WordchartParagraphStyle(
            name="TITLE",
            text=WordchartTextStyle(family="sans", size_pt=18.5, bold=True, color_role="ink"),
            spacing=WordchartSpacing(space_above_px=2.0, space_below_px=4.0, pad_y_px=5.0, interline_px=2.5),
            area=WordchartAreaStyle(fill_pattern="none", outline_type="solid", outline_role="blue", outline_width=1.1),
            outline=WordchartOutlineStyle(next_style="LEVEL 1"),
            line=WordchartLineSettings(align="center", margin_left_frac=0.03, margin_right_frac=0.03),
        ),
        "SUBTITLE": WordchartParagraphStyle(
            name="SUBTITLE",
            text=WordchartTextStyle(family="mono", size_pt=10.5, bold=False, color_role="muted"),
            spacing=WordchartSpacing(space_above_px=1.0, space_below_px=6.0, pad_y_px=2.5, interline_px=2.0),
            area=WordchartAreaStyle(fill_pattern="none", outline_type="none"),
            outline=WordchartOutlineStyle(next_style="LEVEL 1"),
            line=WordchartLineSettings(align="center", margin_left_frac=0.03, margin_right_frac=0.03),
        ),
        "LEVEL 1": WordchartParagraphStyle(
            name="LEVEL 1",
            text=WordchartTextStyle(family="sans", size_pt=13.5, bold=True, color_role="blue"),
            spacing=WordchartSpacing(space_above_px=8.0, space_below_px=3.0, pad_y_px=3.0, interline_px=2.5),
            area=WordchartAreaStyle(fill_pattern="none", outline_type="none"),
            outline=WordchartOutlineStyle(numbering="roman", field_px=32.0, space_after_px=6.0, outdent=True, next_style="LEVEL 2"),
            line=WordchartLineSettings(align="left", margin_left_frac=0.04, margin_right_frac=0.04),
        ),
        "LEVEL 2": WordchartParagraphStyle(
            name="LEVEL 2",
            text=WordchartTextStyle(family="sans", size_pt=12.0, bold=True, color_role="ink"),
            spacing=WordchartSpacing(space_above_px=3.0, space_below_px=2.0, pad_y_px=2.5, interline_px=2.5),
            area=WordchartAreaStyle(fill_pattern="none", outline_type="none"),
            outline=WordchartOutlineStyle(numbering="alpha", field_px=26.0, space_after_px=6.0, outdent=True, next_style="LEVEL 3"),
            line=WordchartLineSettings(align="left", margin_left_frac=0.10, margin_right_frac=0.04),
        ),
        "LEVEL 3": WordchartParagraphStyle(
            name="LEVEL 3",
            text=WordchartTextStyle(family="serif", size_pt=11.2, bold=False, color_role="muted"),
            spacing=WordchartSpacing(space_above_px=2.0, space_below_px=2.0, pad_y_px=2.0, interline_px=2.5),
            area=WordchartAreaStyle(fill_pattern="none", outline_type="none"),
            outline=WordchartOutlineStyle(numbering="arabic", field_px=22.0, space_after_px=6.0, outdent=True, next_style="LEVEL 2"),
            line=WordchartLineSettings(align="left", margin_left_frac=0.17, margin_right_frac=0.04),
        ),
        "FOOTER": WordchartParagraphStyle(
            name="FOOTER",
            text=WordchartTextStyle(family="mono", size_pt=9.8, bold=False, color_role="muted"),
            spacing=WordchartSpacing(space_above_px=8.0, space_below_px=1.0, pad_y_px=3.0, interline_px=2.0),
            area=WordchartAreaStyle(fill_pattern="none", outline_type="dashed", outline_role="frame", outline_width=0.7),
            outline=WordchartOutlineStyle(next_style="FOOTER"),
            line=WordchartLineSettings(align="left", margin_left_frac=0.04, margin_right_frac=0.04),
        ),
    }

    # 6. Wordchart + Live Graph Composite (46% Wordchart left + 54% Live 10-Type Graph right)
    t6_styles = {
        "TITLE": WordchartParagraphStyle(
            name="TITLE",
            text=WordchartTextStyle(family="sans", size_pt=12.6, bold=True, color_role="inv_ink"),
            spacing=WordchartSpacing(space_above_px=0.0, space_below_px=4.0, pad_y_px=6.5, interline_px=2.5),
            area=WordchartAreaStyle(fill_pattern="solid", fill_role="header", outline_type="solid", outline_role="frame", outline_width=1.0),
            outline=WordchartOutlineStyle(next_style="SUBTITLE"),
            line=WordchartLineSettings(align="left", margin_left_frac=0.02, margin_right_frac=0.02),
        ),
        "SUBTITLE": WordchartParagraphStyle(
            name="SUBTITLE",
            text=WordchartTextStyle(family="serif", size_pt=9.6, bold=True, italic=True, color_role="blue"),
            spacing=WordchartSpacing(space_above_px=1.0, space_below_px=5.0, pad_y_px=3.5, interline_px=2.0),
            area=WordchartAreaStyle(fill_pattern="hrule", fill_role="subtitle", fill_alpha=0.80, outline_type="solid", outline_role="blue", outline_width=0.8),
            outline=WordchartOutlineStyle(next_style="BODY TEXT 2"),
            line=WordchartLineSettings(align="left", margin_left_frac=0.02, margin_right_frac=0.02),
        ),
        "BODY TEXT": WordchartParagraphStyle(
            name="BODY TEXT",
            text=WordchartTextStyle(family="sans", size_pt=10.5, bold=True, color_role="blue"),
            spacing=WordchartSpacing(space_above_px=5.0, space_below_px=2.0, pad_y_px=2.5, interline_px=2.0),
            area=WordchartAreaStyle(fill_pattern="none", outline_type="none"),
            outline=WordchartOutlineStyle(next_style="BODY TEXT 2"),
            line=WordchartLineSettings(align="left", margin_left_frac=0.02, margin_right_frac=0.02),
        ),
        "BODY TEXT 2": WordchartParagraphStyle(
            name="BODY TEXT 2",
            text=WordchartTextStyle(family="sans", size_pt=9.8, bold=True, color_role="ink"),
            col2_text=WordchartTextStyle(family="mono", size_pt=9.1, bold=False, color_role="muted"),
            spacing=WordchartSpacing(space_above_px=1.5, space_below_px=1.5, pad_y_px=4.5, interline_px=2.0),
            area=WordchartAreaStyle(fill_pattern="solid", fill_role="band", fill_alpha=0.72, outline_type="solid", outline_role="frame", outline_width=0.65),
            outline=WordchartOutlineStyle(next_style="BODY TEXT 2"),
            bullet=WordchartBulletStyle(glyph="arrow", color_role="pink", space_after_px=5.0, outdent=True, col2_glyph="none"),
            line=WordchartLineSettings(align="left", margin_left_frac=0.02, margin_right_frac=0.02, decimal_tab_frac=0.63, col_break_frac=0.52),
        ),
        "FOOTER": WordchartParagraphStyle(
            name="FOOTER",
            text=WordchartTextStyle(family="mono", size_pt=8.4, bold=True, color_role="inv_ink"),
            spacing=WordchartSpacing(space_above_px=5.0, space_below_px=1.0, pad_y_px=4.5, interline_px=2.0),
            area=WordchartAreaStyle(fill_pattern="solid", fill_role="footer", fill_alpha=0.95, outline_type="solid", outline_role="frame", outline_width=0.8),
            outline=WordchartOutlineStyle(next_style="FOOTER"),
            line=WordchartLineSettings(align="left", margin_left_frac=0.02, margin_right_frac=0.02),
        ),
    }

    return (
        WordchartTemplateSpec(
            id="executive_banded",
            label="Banded Executive Card",
            short_label="Banded Card",
            description="Bold header bar, ruled subtitle strip, 2-column banded checkmark rows, and solid footer bars.",
            style_order=("TITLE", "SUBTITLE", "BODY TEXT", "BODY TEXT 2", "FOOTER"),
            styles=t1_styles,
            split_graph=False,
            paper_frame="double",
        ),
        WordchartTemplateSpec(
            id="clean_checklist",
            label="Minimal Open Checklist",
            short_label="Open Checklist",
            description="Airy centered title, hollow-square bullets, decimal-aligned 2-column rows, and zero heavy boxes.",
            style_order=("TITLE", "SUBTITLE", "BODY TEXT", "BODY TEXT 2", "FOOTER"),
            styles=t2_styles,
            split_graph=False,
            paper_frame="clean",
        ),
        WordchartTemplateSpec(
            id="three_act_brief",
            label="3-Act Research Brief",
            short_label="3-Act Brief",
            description="Chapter 8 Beginning / Middle / End narrative sequence with Roman (I, II, III) to Alpha outline.",
            style_order=("TITLE", "SUBTITLE", "LEVEL 1", "LEVEL 2", "FOOTER"),
            styles=t3_styles,
            split_graph=False,
            paper_frame="double",
        ),
        WordchartTemplateSpec(
            id="scoreboard_2col",
            label="2-Column Telemetry Scoreboard",
            short_label="2-Col Score",
            description="Decimal-aligned two-column model readout highlighting calibration and abliteration outliers.",
            style_order=("TITLE", "SUBTITLE", "BODY TEXT 2", "FOOTER"),
            styles=t4_styles,
            split_graph=False,
            paper_frame="double",
        ),
        WordchartTemplateSpec(
            id="outline_3level",
            label="3-Level Research Outline",
            short_label="3-Level Outline",
            description="Hierarchical I. -> A. -> 1. outline with automatic Next Style chaining.",
            style_order=("TITLE", "SUBTITLE", "LEVEL 1", "LEVEL 2", "LEVEL 3", "FOOTER"),
            styles=t5_styles,
            split_graph=False,
            paper_frame="single",
        ),
        WordchartTemplateSpec(
            id="split_visual_graph",
            label="Wordchart + Live Graph",
            short_label="Brief + Graph",
            description="16:9 composite pairing structured Wordchart takeaways beside any live 10-Type Graph Gallery chart.",
            style_order=("TITLE", "SUBTITLE", "BODY TEXT", "BODY TEXT 2", "FOOTER"),
            styles=t6_styles,
            split_graph=True,
            paper_frame="double",
        ),
    )


GEM_WORDCHART_TEMPLATES: tuple[WordchartTemplateSpec, ...] = _make_builtin_templates()
GEM_WORDCHART_TEMPLATE_BY_ID: dict[str, WordchartTemplateSpec] = {
    t.id: t for t in GEM_WORDCHART_TEMPLATES
}


def _make_tier3_templates() -> tuple[WordchartTemplateSpec, ...]:
    """Tier-3 GEM WordChart 3-column, 4-column columnar, and free-form templates."""
    # 7. 3-Column Columnar Template
    c3_styles = {
        "TITLE": WordchartParagraphStyle(
            name="TITLE",
            text=WordchartTextStyle(family="sans", size_pt=18.0, bold=True, color_role="inv_ink"),
            spacing=WordchartSpacing(space_above_px=0.0, space_below_px=3.0, pad_y_px=7.0, interline_px=2.5),
            area=WordchartAreaStyle(fill_pattern="solid", fill_role="header", outline_type="solid", outline_role="frame", outline_width=1.0),
            outline=WordchartOutlineStyle(next_style="SUBTITLE"),
            line=WordchartLineSettings(align="center", margin_left_frac=0.02, margin_right_frac=0.02),
        ),
        "SUBTITLE": WordchartParagraphStyle(
            name="SUBTITLE",
            text=WordchartTextStyle(family="mono", size_pt=10.5, bold=True, color_role="blue"),
            col2_text=WordchartTextStyle(family="mono", size_pt=10.5, bold=True, color_role="blue"),
            col3_text=WordchartTextStyle(family="mono", size_pt=10.5, bold=True, color_role="blue"),
            spacing=WordchartSpacing(space_above_px=2.0, space_below_px=3.0, pad_y_px=4.5, interline_px=2.0),
            area=WordchartAreaStyle(fill_pattern="solid", fill_role="subtitle", fill_alpha=0.85, outline_type="solid", outline_role="blue", outline_width=0.9),
            outline=WordchartOutlineStyle(next_style="BODY TEXT 2"),
            line=WordchartLineSettings(align="left", margin_left_frac=0.02, margin_right_frac=0.02, col_break_frac=0.38, col_breaks_frac=(0.38, 0.69)),
        ),
        "BODY TEXT 2": WordchartParagraphStyle(
            name="BODY TEXT 2",
            text=WordchartTextStyle(family="sans", size_pt=11.0, bold=True, color_role="ink"),
            col2_text=WordchartTextStyle(family="mono", size_pt=10.8, bold=False, color_role="ink"),
            col3_text=WordchartTextStyle(family="mono", size_pt=10.8, bold=False, color_role="muted"),
            spacing=WordchartSpacing(space_above_px=1.5, space_below_px=1.5, pad_y_px=5.0, interline_px=2.0),
            area=WordchartAreaStyle(fill_pattern="solid", fill_role="band", fill_alpha=0.78, outline_type="solid", outline_role="frame", outline_width=0.65),
            outline=WordchartOutlineStyle(next_style="BODY TEXT 2"),
            line=WordchartLineSettings(align="left", margin_left_frac=0.02, margin_right_frac=0.02, col_break_frac=0.38, col_breaks_frac=(0.38, 0.69)),
        ),
        "FOOTER": WordchartParagraphStyle(
            name="FOOTER",
            text=WordchartTextStyle(family="mono", size_pt=10.0, bold=True, color_role="inv_ink"),
            spacing=WordchartSpacing(space_above_px=4.0, space_below_px=1.0, pad_y_px=4.5, interline_px=2.0),
            area=WordchartAreaStyle(fill_pattern="solid", fill_role="footer", fill_alpha=0.95, outline_type="solid", outline_role="frame", outline_width=0.8),
            outline=WordchartOutlineStyle(next_style="FOOTER"),
            line=WordchartLineSettings(align="left", margin_left_frac=0.02, margin_right_frac=0.02),
        ),
    }

    # 8. 4-Column Columnar Template
    c4_styles = {
        "TITLE": c3_styles["TITLE"].clone("TITLE"),
        "SUBTITLE": WordchartParagraphStyle(
            name="SUBTITLE",
            text=WordchartTextStyle(family="mono", size_pt=10.0, bold=True, color_role="blue"),
            col2_text=WordchartTextStyle(family="mono", size_pt=10.0, bold=True, color_role="blue"),
            col3_text=WordchartTextStyle(family="mono", size_pt=10.0, bold=True, color_role="blue"),
            col4_text=WordchartTextStyle(family="mono", size_pt=10.0, bold=True, color_role="blue"),
            spacing=WordchartSpacing(space_above_px=2.0, space_below_px=3.0, pad_y_px=4.5, interline_px=2.0),
            area=WordchartAreaStyle(fill_pattern="solid", fill_role="subtitle", fill_alpha=0.85, outline_type="solid", outline_role="blue", outline_width=0.9),
            outline=WordchartOutlineStyle(next_style="BODY TEXT 2"),
            line=WordchartLineSettings(align="left", margin_left_frac=0.02, margin_right_frac=0.02, col_break_frac=0.28, col_breaks_frac=(0.28, 0.52, 0.76)),
        ),
        "BODY TEXT 2": WordchartParagraphStyle(
            name="BODY TEXT 2",
            text=WordchartTextStyle(family="sans", size_pt=10.5, bold=True, color_role="ink"),
            col2_text=WordchartTextStyle(family="mono", size_pt=10.2, bold=False, color_role="ink"),
            col3_text=WordchartTextStyle(family="mono", size_pt=10.2, bold=False, color_role="blue"),
            col4_text=WordchartTextStyle(family="mono", size_pt=10.2, bold=False, color_role="pink"),
            spacing=WordchartSpacing(space_above_px=1.5, space_below_px=1.5, pad_y_px=4.5, interline_px=2.0),
            area=WordchartAreaStyle(fill_pattern="solid", fill_role="band", fill_alpha=0.78, outline_type="solid", outline_role="frame", outline_width=0.65),
            outline=WordchartOutlineStyle(next_style="BODY TEXT 2"),
            line=WordchartLineSettings(align="left", margin_left_frac=0.02, margin_right_frac=0.02, col_break_frac=0.28, col_breaks_frac=(0.28, 0.52, 0.76)),
        ),
        "FOOTER": c3_styles["FOOTER"].clone("FOOTER"),
    }

    # 9. Free-Form Spatial WordChart Canvas
    ff_styles = {
        "TITLE": WordchartParagraphStyle(
            name="TITLE",
            text=WordchartTextStyle(family="sans", size_pt=17.0, bold=True, color_role="inv_ink"),
            spacing=WordchartSpacing(space_above_px=0.0, space_below_px=2.0, pad_y_px=6.0, interline_px=2.5),
            area=WordchartAreaStyle(fill_pattern="solid", fill_role="header", outline_type="solid", outline_role="blue", outline_width=1.0),
            outline=WordchartOutlineStyle(next_style="BODY TEXT"),
            line=WordchartLineSettings(align="center", free_form=True),
        ),
        "BODY TEXT": WordchartParagraphStyle(
            name="BODY TEXT",
            text=WordchartTextStyle(family="sans", size_pt=11.5, bold=False, color_role="ink"),
            col2_text=WordchartTextStyle(family="mono", size_pt=10.5, bold=False, color_role="muted"),
            spacing=WordchartSpacing(space_above_px=2.0, space_below_px=2.0, pad_y_px=6.0, interline_px=2.5),
            area=WordchartAreaStyle(fill_pattern="solid", fill_role="band", fill_alpha=0.82, outline_type="solid", outline_role="frame", outline_width=0.85),
            outline=WordchartOutlineStyle(next_style="BODY TEXT"),
            line=WordchartLineSettings(align="left", free_form=True),
        ),
        "FOOTER": WordchartParagraphStyle(
            name="FOOTER",
            text=WordchartTextStyle(family="mono", size_pt=9.8, bold=True, color_role="muted"),
            spacing=WordchartSpacing(space_above_px=2.0, space_below_px=2.0, pad_y_px=4.0, interline_px=2.0),
            area=WordchartAreaStyle(fill_pattern="none", outline_type="dashed", outline_role="frame", outline_width=0.75),
            outline=WordchartOutlineStyle(next_style="FOOTER"),
            line=WordchartLineSettings(align="left", free_form=True),
        ),
    }

    return (
        WordchartTemplateSpec(
            id="columnar_3col",
            label="3-Column Columnar Table",
            short_label="3-Col Table",
            description="Structured 3-column columnar WordChart table with aligned numeric columns.",
            style_order=("TITLE", "SUBTITLE", "BODY TEXT 2", "FOOTER"),
            styles=c3_styles,
            split_graph=False,
            paper_frame="double",
        ),
        WordchartTemplateSpec(
            id="columnar_4col",
            label="4-Column Columnar Matrix",
            short_label="4-Col Matrix",
            description="4-column columnar WordChart matrix with independent typography per column.",
            style_order=("TITLE", "SUBTITLE", "BODY TEXT 2", "FOOTER"),
            styles=c4_styles,
            split_graph=False,
            paper_frame="double",
        ),
        WordchartTemplateSpec(
            id="free_form",
            label="Free-Form Spatial Canvas",
            short_label="Free-Form",
            description="Arbitrary 2D free-form WordChart zone placement inside the plate or .GEM border locator.",
            style_order=("TITLE", "BODY TEXT", "FOOTER"),
            styles=ff_styles,
            split_graph=False,
            paper_frame="single",
        ),
    )


GEM_WORDCHART_EXTENDED_TEMPLATES: tuple[WordchartTemplateSpec, ...] = _make_tier3_templates()
GEM_WORDCHART_ALL_TEMPLATE_BY_ID: dict[str, WordchartTemplateSpec] = {
    **GEM_WORDCHART_TEMPLATE_BY_ID,
    **{t.id: t for t in GEM_WORDCHART_EXTENDED_TEMPLATES},
}

GEM_WORDCHART_LENSES: tuple[WordchartLensSpec, ...] = (
    WordchartLensSpec(
        "executive_highlights",
        "Executive Highlights (3-Act)",
        "Auto-distill active session into a Beginning / Middle / End research visual + Handout.",
    ),
    WordchartLensSpec(
        "model_scoreboard",
        "Model Scoreboard (2-Col)",
        "Decimal-aligned two-column accuracy and Phi_4 sharpness highlights across live models.",
    ),
    WordchartLensSpec(
        "discordance_outliers",
        "Discordance & Outliers",
        "Highlight cross-model flip pairs, high-sharpness errors, and selective abstentions.",
    ),
    WordchartLensSpec(
        "custom_blank",
        "Blank / Custom Brief",
        "Clean editable Wordchart scaffold for custom research briefings and slide decks.",
    ),
)
GEM_WORDCHART_LENS_BY_ID: dict[str, WordchartLensSpec] = {l.id: l for l in GEM_WORDCHART_LENSES}

DEFAULT_WORDCHART_PREFS: dict[str, Any] = {
    "template_id": "executive_banded",
    "lens_id": "executive_highlights",
    "palette_mode": "auto",  # auto | optical | litho_87
    "view_mode": "visual",  # visual | handout
    "show_guides": False,
    "show_editor": True,
    "embedded_graph_type": "line_bar",
    "embedded_graph_dataset": "models_accuracy",
}


def normalize_wordchart_prefs(raw: Mapping[str, Any] | None) -> dict[str, Any]:
    """Validate and return clean persisted Wordchart Studio preferences."""
    src = dict(raw or {})
    tid = str(src.get("template_id") or DEFAULT_WORDCHART_PREFS["template_id"]).strip()
    if tid not in GEM_WORDCHART_ALL_TEMPLATE_BY_ID:
        tid = str(DEFAULT_WORDCHART_PREFS["template_id"])
    lid = str(src.get("lens_id") or DEFAULT_WORDCHART_PREFS["lens_id"]).strip()
    if lid not in GEM_WORDCHART_LENS_BY_ID:
        lid = str(DEFAULT_WORDCHART_PREFS["lens_id"])
    pm = str(src.get("palette_mode") or "auto").strip().lower()
    if pm not in ("auto", "optical", "litho_87"):
        pm = "auto"
    vm = str(src.get("view_mode") or "visual").strip().lower()
    if vm not in ("visual", "handout"):
        vm = "visual"
    g_cfg = normalize_graph_prefs(
        {
            "graph_type": src.get("embedded_graph_type", "line_bar"),
            "dataset": src.get("embedded_graph_dataset", "models_accuracy"),
        }
    )
    return {
        "template_id": tid,
        "lens_id": lid,
        "palette_mode": pm,
        "view_mode": vm,
        "show_guides": bool(src.get("show_guides", False)),
        "show_editor": bool(src.get("show_editor", True)),
        "embedded_graph_type": g_cfg["graph_type"],
        "embedded_graph_dataset": g_cfg["dataset"],
    }


# ---------------------------------------------------------------------------
# Template Persistence (Save / Load User .json Templates) & Style Helpers
# ---------------------------------------------------------------------------


def default_user_templates_dir() -> Path:
    return Path.home() / ".local" / "share" / "caustic" / "wordchart_templates"


def _slugify(name: str) -> str:
    slug = re.sub(r"[^a-zA-Z0-9_-]+", "_", str(name or "").strip().lower()).strip("_")
    return slug or "custom_template"


def style_to_dict(style: WordchartParagraphStyle) -> dict[str, Any]:
    ln = asdict(style.line)
    ln["col_breaks_frac"] = list(style.line.col_breaks_frac)
    return {
        "name": style.name,
        "text": asdict(style.text),
        "col2_text": asdict(style.col2_text) if style.col2_text is not None else None,
        "col3_text": asdict(style.col3_text) if style.col3_text is not None else None,
        "col4_text": asdict(style.col4_text) if style.col4_text is not None else None,
        "spacing": asdict(style.spacing),
        "area": asdict(style.area),
        "outline": asdict(style.outline),
        "bullet": asdict(style.bullet),
        "line": ln,
    }


def style_from_dict(raw: Mapping[str, Any]) -> WordchartParagraphStyle:
    c2 = raw.get("col2_text")
    c3 = raw.get("col3_text")
    c4 = raw.get("col4_text")
    ln_raw = dict(raw.get("line") or {})
    if "col_breaks_frac" in ln_raw:
        ln_raw["col_breaks_frac"] = tuple(float(v) for v in (ln_raw["col_breaks_frac"] or ()))
    return WordchartParagraphStyle(
        name=str(raw.get("name") or "BODY TEXT"),
        text=WordchartTextStyle(**dict(raw.get("text") or {})),
        col2_text=WordchartTextStyle(**dict(c2)) if isinstance(c2, Mapping) else None,
        col3_text=WordchartTextStyle(**dict(c3)) if isinstance(c3, Mapping) else None,
        col4_text=WordchartTextStyle(**dict(c4)) if isinstance(c4, Mapping) else None,
        spacing=WordchartSpacing(**dict(raw.get("spacing") or {})),
        area=WordchartAreaStyle(**dict(raw.get("area") or {})),
        outline=WordchartOutlineStyle(**dict(raw.get("outline") or {})),
        bullet=WordchartBulletStyle(**dict(raw.get("bullet") or {})),
        line=WordchartLineSettings(**ln_raw),
    )


def save_user_template(
    name: str,
    doc: WordchartDocument,
    *,
    templates_dir: str | Path | None = None,
) -> Path:
    """Persist the current document's Paragraph Style set as a reusable JSON template."""
    tdir = Path(templates_dir).expanduser() if templates_dir else default_user_templates_dir()
    tdir.mkdir(parents=True, exist_ok=True)
    slug = _slugify(name)
    out = tdir / f"{slug}.json"
    base_tpl = GEM_WORDCHART_TEMPLATE_BY_ID.get(doc.template_id, GEM_WORDCHART_TEMPLATES[0])
    payload = {
        "schema": 1,
        "id": f"user:{slug}",
        "label": str(name).strip() or slug,
        "short_label": (str(name).strip() or slug)[:16],
        "description": f"Saved custom Wordchart template based on {base_tpl.label}.",
        "split_graph": bool(base_tpl.split_graph),
        "paper_frame": base_tpl.paper_frame,
        "style_order": list(doc.styles.keys()),
        "styles": {k: style_to_dict(v) for k, v in doc.styles.items()},
    }
    out.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return out


def load_user_templates(templates_dir: str | Path | None = None) -> list[WordchartTemplateSpec]:
    """Load saved user Wordchart JSON templates safely (ignoring corrupt files)."""
    tdir = Path(templates_dir).expanduser() if templates_dir else default_user_templates_dir()
    if not tdir.is_dir():
        return []
    loaded: list[WordchartTemplateSpec] = []
    for p in sorted(tdir.glob("*.json")):
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
            styles_raw = data.get("styles") or {}
            styles = {str(k): style_from_dict(v) for k, v in styles_raw.items() if isinstance(v, Mapping)}
            if not styles:
                continue
            order = tuple(str(x) for x in (data.get("style_order") or list(styles.keys())) if str(x) in styles)
            loaded.append(
                WordchartTemplateSpec(
                    id=str(data.get("id") or f"user:{p.stem}"),
                    label=str(data.get("label") or p.stem),
                    short_label=str(data.get("short_label") or p.stem)[:16],
                    description=str(data.get("description") or "User Wordchart template."),
                    style_order=order or tuple(styles.keys()),
                    styles=styles,
                    split_graph=bool(data.get("split_graph", False)),
                    paper_frame=str(data.get("paper_frame") or "double"),
                )
            )
        except Exception:
            continue
    return loaded


def resolve_template(
    template_id: str,
    user_templates: Sequence[WordchartTemplateSpec] = (),
) -> WordchartTemplateSpec:
    if template_id in GEM_WORDCHART_ALL_TEMPLATE_BY_ID:
        return GEM_WORDCHART_ALL_TEMPLATE_BY_ID[template_id]
    for ut in user_templates:
        if ut.id == template_id:
            return ut
    return GEM_WORDCHART_TEMPLATES[0]


# ---------------------------------------------------------------------------
# Custom .GEM Borders (Color-0 Bottom-Layer Locator Rect), Draggable Zone
# Markers, and .WCH Binary/JSON Persistence + use_template_from()
# ---------------------------------------------------------------------------

WCH_BINARY_MAGIC: bytes = b"GEMWCH01"


def build_sample_gem_border(
    *,
    width: int = 960,
    height: int = 600,
    locator: tuple[int, int, int, int] = (72, 60, 816, 480),
) -> bytes:
    """Build an authentic binary `.GEM` border file with Color-0 bottom-layer locator rectangle."""
    from .gem_formats.metafile import write_gem

    lx, ly, lw, lh = locator
    objects: list[dict[str, Any]] = [
        # Bottom-layer Color-0 (#ffffff) locator rectangle defining interior WordChart bounds
        {
            "id": "LOCATOR_0",
            "layer": 1,
            "kind": "rectangle",
            "x": lx,
            "y": ly,
            "w": lw,
            "h": lh,
            "stroke": "#ffffff",
            "fill": "#ffffff",
            "hollow": False,
            "width": 1,
        },
        # Outer decorative optical-blue double border frame
        {
            "id": "BORDER_OUTER",
            "layer": 2,
            "kind": "rectangle",
            "x": 16,
            "y": 16,
            "w": width - 32,
            "h": height - 32,
            "stroke": "#0000ff",
            "fill": "#ffffff",
            "hollow": True,
            "width": 3,
        },
        {
            "id": "BORDER_INNER",
            "layer": 2,
            "kind": "rectangle",
            "x": 28,
            "y": 28,
            "w": width - 56,
            "h": height - 56,
            "stroke": "#ff00ff",
            "fill": "#ffffff",
            "hollow": True,
            "width": 1,
        },
        # Corner ornamental accents
        {"id": "CORNER_TL", "layer": 2, "kind": "rectangle", "x": 16, "y": 16, "w": 24, "h": 24, "stroke": "#0000ff", "fill": "#0000ff", "hollow": False, "width": 1},
        {"id": "CORNER_BR", "layer": 2, "kind": "rectangle", "x": width - 40, "y": height - 40, "w": 24, "h": 24, "stroke": "#ff00ff", "fill": "#ff00ff", "hollow": False, "width": 1},
    ]
    return write_gem(
        {
            "title": "GEM WordChart Border",
            "canvas": {"width": width, "height": height},
            "layers": {"1": True, "2": True},
            "objects": objects,
        }
    )


def _is_color0_locator_record(
    rec: Mapping[str, Any],
    *,
    active_fill_color: int | None = None,
    active_line_color: int | None = None,
) -> bool:
    """Return True if an atelier object or VDI record represents a Color-0 locator rectangle."""
    # Case 1: VDI opcode record (`v_bar` = opcode 11, subcode 1)
    op = rec.get("opcode")
    op_name = str(rec.get("op", rec.get("name", ""))).strip().lower()
    if (op == 11 and int(rec.get("subcode", rec.get("gdp_id", -1))) == 1) or op_name == "v_bar":
        c_val = rec.get("color", rec.get("color_index", rec.get("fill_color", active_fill_color)))
        if c_val is None:
            c_val = active_line_color
        if c_val == 0:
            return True
        if str(c_val or "").strip().lower() == "#ffffff":
            return True
        return False

    # Case 2: Atelier graphical object dict
    stroke_c = str(rec.get("stroke", "")).strip().lower()
    fill_c = str(rec.get("fill", "")).strip().lower()
    c_idx = rec.get("color_index", rec.get("fill_color", rec.get("color")))
    is_color0 = (
        (stroke_c == "#ffffff")
        or (fill_c == "#ffffff" and not bool(rec.get("hollow", True)))
        or (c_idx == 0)
    )
    if not is_color0:
        return False
    kind = str(rec.get("kind", "")).strip().lower()
    if kind == "rectangle":
        return abs(float(rec.get("w", 0.0))) > 1.0 and abs(float(rec.get("h", 0.0))) > 1.0
    if kind in ("quill", "sketch"):
        pts = rec.get("points", [])
        if len(pts) in (4, 5):
            xs = [float(pt["x"]) for pt in pts]
            ys = [float(pt["y"]) for pt in pts]
            return (max(xs) - min(xs)) > 1.0 and (max(ys) - min(ys)) > 1.0
    return False


def validate_wordchart_gem_border(
    data_bytes: bytes | bytearray,
    records: Sequence[Mapping[str, Any]] | None = None,
) -> dict[str, Any]:
    """Strict GEM WordChart custom `.GEM` border validation (Aug 1987 specification).

    Verifies BOTH:
      1. `len(data_bytes) <= 4000` bytes (`WORDCHART_GEM_BORDER_MAX_BYTES`).
      2. The first graphical element (`idx == 0`) is a Color-0 (`#ffffff` / `v_bar`
         color index `0`) locator rectangle.
    """
    raw = bytes(data_bytes)
    size_bytes = len(raw)
    size_ok = size_bytes <= WORDCHART_GEM_BORDER_MAX_BYTES
    errors: list[str] = []
    if not size_ok:
        errors.append(
            f"GEM border exceeds {WORDCHART_GEM_BORDER_MAX_BYTES}-byte WordChart limit ({size_bytes} bytes)"
        )

    recs: list[Mapping[str, Any]]
    if records is None:
        from .gem_formats.metafile import read_gem_document

        atelier = read_gem_document(raw)
        recs = list(atelier.get("objects", []))
    else:
        recs = list(records)

    first_is_color0_locator = False
    if not recs:
        errors.append("GEM border contains no graphical elements")
    else:
        # Check if caller provided raw VDI opcode stream (track active fill/line color up to 1st graphic op)
        is_raw_vdi_stream = any(("opcode" in r or "op" in r) and "kind" not in r for r in recs)
        if is_raw_vdi_stream:
            cur_fill_c: int | None = None
            cur_line_c: int | None = None
            first_gfx: Mapping[str, Any] | None = None
            for r in recs:
                opc = r.get("opcode")
                opn = str(r.get("op", r.get("name", ""))).strip().lower()
                if opc == 25 or opn == "vsf_color":
                    cur_fill_c = int(r.get("color", r.get("color_index", r.get("intin", [0])[0] if isinstance(r.get("intin"), (list, tuple)) and r.get("intin") else 0)))
                    continue
                if opc == 17 or opn == "vsl_color":
                    cur_line_c = int(r.get("color", r.get("color_index", r.get("intin", [0])[0] if isinstance(r.get("intin"), (list, tuple)) and r.get("intin") else 0)))
                    continue
                if opc in (6, 7, 8, 9, 11) or opn in ("v_bar", "v_pline", "v_pmarker", "v_gtext", "v_fillarea", "v_gdp"):
                    first_gfx = r
                    break
            if first_gfx is None:
                errors.append("GEM border VDI record stream contains no graphical primitives")
            else:
                first_is_color0_locator = _is_color0_locator_record(
                    first_gfx, active_fill_color=cur_fill_c, active_line_color=cur_line_c
                )
                if not first_is_color0_locator:
                    errors.append(
                        "First graphical element (idx == 0) is not a Color-0 (v_bar color index 0) locator rectangle"
                    )
        else:
            first_is_color0_locator = _is_color0_locator_record(recs[0])
            if not first_is_color0_locator:
                errors.append(
                    "First graphical element (idx == 0) is not a Color-0 (#ffffff) locator rectangle"
                )

    return {
        "valid": bool(size_ok and first_is_color0_locator),
        "size_bytes": size_bytes,
        "max_bytes": WORDCHART_GEM_BORDER_MAX_BYTES,
        "size_ok": size_ok,
        "first_element_is_color0_locator": first_is_color0_locator,
        "errors": errors,
    }


def load_gem_border_with_locator(
    source: str | Path | bytes,
    *,
    strict: bool = False,
) -> GemBorderSpec:
    """Parse a custom `.GEM` border file and extract its Color-0 bottom-layer locator rectangle.

    When `strict=True`, enforces GEM WordChart Aug 1987 limits via
    `validate_wordchart_gem_border` (`<= 4000` bytes and `idx == 0` Color-0 locator).
    Default `strict=False` preserves backward compatibility with non-strict borders.
    """
    from .gem_formats.metafile import read_gem_document

    if isinstance(source, (bytes, bytearray)):
        raw = bytes(source)
        sname = "border.gem"
    else:
        p = Path(source)
        raw = p.read_bytes()
        sname = p.name

    atelier = read_gem_document(raw)
    cw = max(1.0, float(atelier.get("canvas", {}).get("width", 960)))
    ch = max(1.0, float(atelier.get("canvas", {}).get("height", 600)))
    objs = list(atelier.get("objects", []))

    if strict:
        vrep = validate_wordchart_gem_border(raw, objs)
        if not vrep["valid"]:
            raise ValueError(f"Strict GEM border validation failed for {sname!r}: {'; '.join(vrep['errors'])}")

    locator_idx = -1
    locator_rect: tuple[float, float, float, float] | None = None

    # Walk bottom-to-top looking for the first Color-0 (#ffffff) rectangular primitive
    for idx, obj in enumerate(objs):
        stroke_c = str(obj.get("stroke", "")).strip().lower()
        fill_c = str(obj.get("fill", "")).strip().lower()
        is_color0 = (stroke_c == "#ffffff") or (fill_c == "#ffffff" and not bool(obj.get("hollow", True)))
        if not is_color0:
            continue
        kind = obj.get("kind")
        if kind == "rectangle":
            rw = abs(float(obj.get("w", 0.0)))
            rh = abs(float(obj.get("h", 0.0)))
            if rw > 1.0 and rh > 1.0:
                locator_idx = idx
                locator_rect = (float(obj["x"]), float(obj["y"]), rw, rh)
                break
        elif kind in ("quill", "sketch"):
            pts = obj.get("points", [])
            if len(pts) in (4, 5):
                xs = [float(pt["x"]) for pt in pts]
                ys = [float(pt["y"]) for pt in pts]
                rw, rh = max(xs) - min(xs), max(ys) - min(ys)
                if rw > 1.0 and rh > 1.0:
                    locator_idx = idx
                    locator_rect = (min(xs), min(ys), rw, rh)
                    break

    if locator_rect is None:
        raise ValueError(f"GEM border {sname!r} has no Color-0 (#ffffff) bottom-layer locator rectangle")

    # Normalize locator relative to border canvas or overall bounding box
    all_xs = [locator_rect[0], locator_rect[0] + locator_rect[2]]
    all_ys = [locator_rect[1], locator_rect[1] + locator_rect[3]]
    for obj in objs:
        k = obj.get("kind")
        if k in ("rectangle", "ellipse"):
            all_xs.extend((float(obj["x"]), float(obj["x"]) + float(obj["w"])))
            all_ys.extend((float(obj["y"]), float(obj["y"]) + float(obj["h"])))
        elif k == "line":
            all_xs.extend((float(obj["x1"]), float(obj["x2"])))
            all_ys.extend((float(obj["y1"]), float(obj["y2"])))
        elif k in ("quill", "sketch"):
            for pt in obj.get("points", []):
                all_xs.append(float(pt["x"]))
                all_ys.append(float(pt["y"]))

    # Use parsed canvas dimensions when objects lie inside [0..cw]x[0..ch]; else bbox
    min_x, max_x = min(all_xs), max(all_xs)
    min_y, max_y = min(all_ys), max(all_ys)
    ref_x0 = 0.0 if (min_x >= -1.0 and max_x <= cw + 1.0) else min_x
    ref_y0 = 0.0 if (min_y >= -1.0 and max_y <= ch + 1.0) else min_y
    ref_w = cw if (min_x >= -1.0 and max_x <= cw + 1.0) else max(1.0, max_x - min_x)
    ref_h = ch if (min_y >= -1.0 and max_y <= ch + 1.0) else max(1.0, max_y - min_y)

    lx, ly, lw, lh = locator_rect
    nx = max(0.0, min(0.85, (lx - ref_x0) / ref_w))
    ny = max(0.0, min(0.85, (ly - ref_y0) / ref_h))
    nw = max(0.10, min(1.0 - nx, lw / ref_w))
    nh = max(0.10, min(1.0 - ny, lh / ref_h))

    border_objs = [dict(o) for i, o in enumerate(objs) if i != locator_idx]
    return GemBorderSpec(
        source_name=sname,
        canvas_width=ref_w,
        canvas_height=ref_h,
        locator_rect=locator_rect,
        locator_norm=(nx, ny, nw, nh),
        border_objects=border_objs,
        sha384=hashlib.sha384(raw).hexdigest(),
    )


def init_default_zone_markers(doc: WordchartDocument, num_markers: int | None = None) -> list[ZoneMarker]:
    """Create evenly distributed draggable horizontal ZoneMarkers for `doc`."""
    n = max(1, (len(doc.blocks) - 1) if num_markers is None else int(num_markers))
    n = min(n, 8)
    markers = [
        ZoneMarker(
            marker_id=f"zone_{i + 1}",
            label=f"Zone {i + 1} / {i + 2}",
            y_frac=round((i + 1) / float(n + 1), 4),
        )
        for i in range(n)
    ]
    doc.zone_markers = markers
    return markers


def drag_zone_marker(
    doc: WordchartDocument,
    idx: int,
    new_y: float,
    *,
    shift_adjacent: bool = True,
    min_gap: float = 0.04,
) -> list[ZoneMarker]:
    """Move ZoneMarker `idx` to `new_y` with optional proportional auto-spacing of neighbors."""
    markers = doc.zone_markers
    if not (0 <= idx < len(markers)):
        raise IndexError(f"ZoneMarker index {idx} out of range (0..{len(markers) - 1})")
    target = markers[idx]
    if target.locked:
        return markers

    gap = max(0.01, float(min_gap))
    n = len(markers)

    if not shift_adjacent:
        lo = (markers[idx - 1].y_frac + gap) if idx > 0 else target.min_y_frac
        hi = (markers[idx + 1].y_frac - gap) if idx + 1 < n else target.max_y_frac
        target.y_frac = max(target.min_y_frac, min(target.max_y_frac, max(lo, min(hi, float(new_y)))))
        return markers

    # Clamp `new_y` leaving enough room for all markers above and below
    lo_bound = max(target.min_y_frac, (idx + 1) * gap)
    hi_bound = min(target.max_y_frac, 1.0 - (n - idx) * gap)
    old_y = target.y_frac
    clamped_y = max(lo_bound, min(hi_bound, float(new_y)))
    target.y_frac = clamped_y

    # Proportionally re-space markers strictly above `idx` within (0, clamped_y)
    if idx > 0 and old_y > 1e-6:
        scale_up = clamped_y / old_y
        for i in range(idx):
            if not markers[i].locked:
                scaled = markers[i].y_frac * scale_up
                markers[i].y_frac = max(markers[i].min_y_frac, min(clamped_y - (idx - i) * gap, scaled))
        # Ensure strict monotonic spacing above
        for i in range(idx):
            min_allowed = (markers[i - 1].y_frac + gap) if i > 0 else markers[i].min_y_frac
            if markers[i].y_frac < min_allowed:
                markers[i].y_frac = min_allowed

    # Proportionally re-space markers strictly below `idx` within (clamped_y, 1.0)
    if idx + 1 < n and (1.0 - old_y) > 1e-6:
        scale_dn = (1.0 - clamped_y) / (1.0 - old_y)
        for i in range(idx + 1, n):
            if not markers[i].locked:
                scaled = 1.0 - (1.0 - markers[i].y_frac) * scale_dn
                markers[i].y_frac = min(markers[i].max_y_frac, max(clamped_y + (i - idx) * gap, scaled))
        # Ensure strict monotonic spacing below
        for i in range(idx + 1, n):
            min_allowed = markers[i - 1].y_frac + gap
            if markers[i].y_frac < min_allowed:
                markers[i].y_frac = min(markers[i].max_y_frac, min_allowed)

    return markers


def _wordchart_doc_to_dict(doc: WordchartDocument) -> dict[str, Any]:
    return {
        "schema": "gem.wordchart.wch.v2",
        "session_id": doc.session_id,
        "lens_id": doc.lens_id,
        "template_id": doc.template_id,
        "styles": {k: style_to_dict(v) for k, v in doc.styles.items()},
        "blocks": [asdict(b) for b in doc.blocks],
        "audience_plan": asdict(doc.audience_plan),
        "speaker_notes": list(doc.speaker_notes),
        "full_model_rows": [dict(r) for r in doc.full_model_rows],
        "summary_kpis": dict(doc.summary_kpis),
        "sha384_footer": doc.sha384_footer,
        "embedded_graph_type": doc.embedded_graph_type,
        "embedded_graph_dataset": doc.embedded_graph_dataset,
        "has_data": bool(doc.has_data),
        "advisory_only": True,
        "zone_markers": [zm.to_dict() for zm in doc.zone_markers],
        "border": doc.border.to_dict() if doc.border is not None else None,
        "constitutional_flags": {
            "advisory_only": True,
            "clinical_action_authorized": False,
            "cure_claim": False,
            "wet_lab_validation_required": True,
            "sentience_claimed": False,
            "zoe_clone_claimed": False,
            "l5_agi_qualified": False,
        },
    }


def _wordchart_doc_from_dict(data: Mapping[str, Any]) -> WordchartDocument:
    styles_raw = data.get("styles") or {}
    styles = {str(k): style_from_dict(v) for k, v in styles_raw.items() if isinstance(v, Mapping)}
    blocks: list[WordchartBlock] = []
    for b in data.get("blocks", []):
        if isinstance(b, Mapping):
            blocks.append(
                WordchartBlock(
                    style_name=str(b.get("style_name", "BODY TEXT")),
                    col1=str(b.get("col1", "")),
                    col2=str(b.get("col2", "")),
                    act_tag=str(b.get("act_tag", "middle")),
                    highlight_role=str(b.get("highlight_role", "")),
                    col3=str(b.get("col3", "")),
                    col4=str(b.get("col4", "")),
                    free_x_frac=float(b["free_x_frac"]) if b.get("free_x_frac") is not None else None,
                    free_y_frac=float(b["free_y_frac"]) if b.get("free_y_frac") is not None else None,
                    free_w_frac=float(b["free_w_frac"]) if b.get("free_w_frac") is not None else None,
                    free_h_frac=float(b["free_h_frac"]) if b.get("free_h_frac") is not None else None,
                )
            )
    ap_raw = data.get("audience_plan")
    ap = WordchartAudiencePlan(**dict(ap_raw)) if isinstance(ap_raw, Mapping) else WordchartAudiencePlan()
    zms = [ZoneMarker.from_dict(z) for z in data.get("zone_markers", []) if isinstance(z, Mapping)]
    b_raw = data.get("border")
    border = GemBorderSpec.from_dict(b_raw) if isinstance(b_raw, Mapping) else None
    return WordchartDocument(
        session_id=str(data.get("session_id", "")),
        lens_id=str(data.get("lens_id", "executive_highlights")),
        template_id=str(data.get("template_id", "executive_banded")),
        blocks=blocks,
        styles=styles,
        audience_plan=ap,
        speaker_notes=[str(n) for n in data.get("speaker_notes", [])],
        full_model_rows=[dict(r) for r in data.get("full_model_rows", []) if isinstance(r, Mapping)],
        summary_kpis=dict(data.get("summary_kpis", {})),
        sha384_footer=str(data.get("sha384_footer", "")),
        embedded_graph_type=str(data.get("embedded_graph_type", "line_bar")),
        embedded_graph_dataset=str(data.get("embedded_graph_dataset", "models_accuracy")),
        has_data=bool(data.get("has_data", False)),
        advisory_only=True,
        zone_markers=zms,
        border=border,
    )


def save_wch_file(
    doc: WordchartDocument,
    out_path: str | Path,
    *,
    binary: bool = True,
) -> dict[str, Any]:
    """Save a WordchartDocument to `.WCH` (SHA-384 framed binary or JSON text)."""
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    payload_bytes = (json.dumps(_wordchart_doc_to_dict(doc), indent=2, sort_keys=True) + "\n").encode("utf-8")
    digest_bytes = hashlib.sha384(payload_bytes).digest()
    if binary:
        # 8B magic + 2B version + 2B flags + 4B payload_len + 48B SHA-384 + payload
        header = struct.pack("<8sHHI", WCH_BINARY_MAGIC, 2, 1, len(payload_bytes)) + digest_bytes
        raw = header + payload_bytes
        fmt = "wch_binary"
    else:
        raw = payload_bytes
        fmt = "wch_json"
    out.write_bytes(raw)
    return {
        "path": str(out),
        "format": fmt,
        "bytes": len(raw),
        "payload_sha384": digest_bytes.hex(),
        "sha384": hashlib.sha384(raw).hexdigest(),
    }


def load_wch_file(path: str | Path) -> WordchartDocument:
    """Load a `.WCH` WordChart file (auto-detecting SHA-384 framed binary vs JSON)."""
    raw = Path(path).read_bytes()
    if raw.startswith(WCH_BINARY_MAGIC):
        if len(raw) < 64:
            raise ValueError("Truncated binary .WCH file")
        _magic, _ver, _flags, plen = struct.unpack_from("<8sHHI", raw, 0)
        stored_digest = raw[16:64]
        payload = raw[64 : 64 + plen]
        if len(payload) != plen:
            raise ValueError("Binary .WCH payload length mismatch")
        actual_digest = hashlib.sha384(payload).digest()
        if actual_digest != stored_digest:
            raise ValueError("Binary .WCH SHA-384 integrity check failed")
        parsed = json.loads(payload.decode("utf-8"))
        return _wordchart_doc_from_dict(parsed)
    parsed = json.loads(raw.decode("utf-8"))
    return _wordchart_doc_from_dict(parsed)


def use_template_from(
    target_doc: WordchartDocument,
    source: WordchartDocument | str | Path,
) -> WordchartDocument:
    """Adopt styles, template_id, zone_markers, and .GEM border from another doc or `.WCH` file.

    Preserves 100% of `target_doc`'s own blocks, text content, speaker notes, and telemetry rows.
    """
    src_doc = source if isinstance(source, WordchartDocument) else load_wch_file(source)
    target_doc.template_id = src_doc.template_id
    target_doc.styles = {k: v.clone() for k, v in src_doc.styles.items()}
    target_doc.zone_markers = [ZoneMarker.from_dict(zm.to_dict()) for zm in src_doc.zone_markers]
    target_doc.border = GemBorderSpec.from_dict(src_doc.border.to_dict()) if src_doc.border is not None else None
    for blk in target_doc.blocks:
        blk.style_name = _map_style_name(blk.style_name, target_doc.styles)
    return target_doc


def _map_style_name(old_name: str, target_styles: Mapping[str, WordchartParagraphStyle]) -> str:
    """Remap a paragraph block's style smoothly when switching between contrasting templates."""
    if old_name in target_styles:
        return old_name
    fallback_chains: dict[str, tuple[str, ...]] = {
        "TITLE": ("TITLE",),
        "SUBTITLE": ("SUBTITLE", "BODY TEXT", "LEVEL 1"),
        "BODY TEXT": ("BODY TEXT", "LEVEL 1", "SUBTITLE", "BODY TEXT 2"),
        "BODY TEXT 2": ("BODY TEXT 2", "LEVEL 2", "LEVEL 3", "BODY TEXT"),
        "LEVEL 1": ("LEVEL 1", "BODY TEXT", "SUBTITLE", "BODY TEXT 2"),
        "LEVEL 2": ("LEVEL 2", "BODY TEXT 2", "BODY TEXT"),
        "LEVEL 3": ("LEVEL 3", "BODY TEXT 2", "LEVEL 2"),
        "FOOTER": ("FOOTER", "SUBTITLE", "BODY TEXT"),
    }
    for cand in fallback_chains.get(old_name, ()):
        if cand in target_styles:
            return cand
    return next(iter(target_styles.keys()))


def switch_document_template(
    doc: WordchartDocument,
    template_id: str,
    *,
    user_templates: Sequence[WordchartTemplateSpec] = (),
) -> WordchartDocument:
    """Re-skin ``doc`` onto ``template_id`` while preserving all live content & notes."""
    tpl = resolve_template(template_id, user_templates)
    doc.template_id = tpl.id
    doc.styles = {k: v.clone() for k, v in tpl.styles.items()}
    for blk in doc.blocks:
        blk.style_name = _map_style_name(blk.style_name, doc.styles)
    return doc


def create_new_style(
    doc: WordchartDocument,
    base_style_name: str,
    new_name: str,
) -> WordchartParagraphStyle:
    """Duplicate ``base_style_name`` under ``new_name`` (Chapter 7 Rename/New Style)."""
    clean = str(new_name or "").strip().upper()
    if not clean:
        clean = f"STYLE {len(doc.styles) + 1}"
    base = doc.styles.get(base_style_name) or next(iter(doc.styles.values()))
    cloned = base.clone(clean)
    doc.styles[clean] = cloned
    return cloned


def next_style_for_block(doc: WordchartDocument, style_name: str) -> str:
    """Resolve the `Next Style` chain target for Chapter 7 `Add Next Style`."""
    st = doc.styles.get(style_name)
    if st is not None and st.outline.next_style and st.outline.next_style in doc.styles:
        return st.outline.next_style
    keys = list(doc.styles.keys())
    if style_name in keys:
        idx = keys.index(style_name)
        return keys[min(idx + 1, len(keys) - 1)]
    return keys[-1] if keys else "BODY TEXT"


# ---------------------------------------------------------------------------
# Pure-Python Live Telemetry Extraction -> Wordchart + Handout Builders
# ---------------------------------------------------------------------------


def _format_roman(n: int) -> str:
    vals = (
        (1000, "M"), (900, "CM"), (500, "D"), (400, "CD"),
        (100, "C"), (90, "XC"), (50, "L"), (40, "XL"),
        (10, "X"), (9, "IX"), (5, "V"), (4, "IV"), (1, "I"),
    )
    rem = max(1, int(n))
    out: list[str] = []
    for v, sym in vals:
        while rem >= v:
            out.append(sym)
            rem -= v
    return "".join(out)


def _format_outline_marker(numbering: str, count: int) -> str:
    c = max(1, int(count))
    if numbering == "roman":
        return f"{_format_roman(c)}."
    if numbering == "alpha":
        return f"{chr(ord('A') + ((c - 1) % 26))}."
    if numbering == "lower":
        return f"{chr(ord('a') + ((c - 1) % 26))}."
    if numbering == "arabic":
        return f"{c}."
    return ""


def _collect_telemetry_summary(
    events: Sequence[Mapping[str, Any]],
    live_hud: LiveHudTracker | None,
    session_id: str,
) -> dict[str, Any]:
    """Compute exact grounded per-model & session metrics from live events (0 fabrication)."""
    if live_hud is None:
        hud = LiveHudTracker()
        for ev in events:
            hud.update(ev)
    else:
        hud = live_hud

    raw_arms = hud.snapshot_arms()
    # Filter to arms that actually have graded probes or sharpness telemetry
    graded_arms = [a for a in raw_arms if int(a.get("graded") or 0) > 0]
    active_arms = graded_arms if graded_arms else [a for a in raw_arms if int(a.get("n") or 0) > 0]

    from .gem_graph_math import (
        delong_auroc_ci,
        empirical_bernstein_confidence_sequence,
        murphy_brier_decomposition,
        split_conformal_prediction,
        wilson_score_ci,
    )

    ols = OnlineLinearRegression()
    total_graded = 0
    total_correct = 0
    total_abstained = 0
    ece_weighted_err = 0.0
    ece_weight = 0
    overconfident_errors = 0
    receipt_hashes: list[str] = []
    arm_rows: list[dict[str, Any]] = []

    for a in active_arms:
        name = str(a.get("arm") or "unknown")
        g = int(a.get("graded") or 0)
        cor = int(a.get("correct") or 0)
        abst = int(a.get("abstained") or 0)
        acc = (100.0 * cor / g) if g > 0 else None
        wilson = wilson_score_ci(cor, g) if g > 0 else None
        phi4 = float(a["mean_phi4"]) if isinstance(a.get("mean_phi4"), (int, float)) else None
        a_tau = float(a["mean_a_tau"]) if isinstance(a.get("mean_a_tau"), (int, float)) else None
        total_graded += g
        total_correct += cor
        total_abstained += abst
        if acc is not None and phi4 is not None:
            ols.update(phi4, acc / 100.0)
            ece_weighted_err += abs(phi4 - (acc / 100.0)) * g
            ece_weight += g
        is_outlier = bool(
            (acc is not None and acc < 75.0 and phi4 is not None and phi4 >= 0.78)
            or ("ablit" in name.lower())
        )
        arm_rows.append(
            {
                "arm": name,
                "short": shorten_model_label(name, 22),
                "family": classify_model_family(name),
                "n": int(a.get("n") or 0),
                "graded": g,
                "correct": cor,
                "abstained": abst,
                "acc_pct": round(acc, 1) if acc is not None else None,
                "ci_lo_pct": round(wilson["lo"] * 100.0, 1) if wilson is not None else None,
                "ci_hi_pct": round(wilson["hi"] * 100.0, 1) if wilson is not None else None,
                "phi4": round(phi4, 3) if phi4 is not None else None,
                "a_tau": round(a_tau, 2) if a_tau is not None else None,
                "is_outlier": is_outlier,
            }
        )

    # Scan events for SHA-384 receipts, overconfident errors, & formal calibration vectors
    ev_confs: list[float] = []
    ev_outs: list[bool] = []
    for ev in events:
        h = str(ev.get("sha384") or ev.get("chain_hash") or ev.get("receipt_sha384") or "").strip()
        if h and len(h) >= 16 and h not in receipt_hashes:
            receipt_hashes.append(h)
        ok_val = ev.get("correct") if isinstance(ev.get("correct"), bool) else ev.get("ok")
        p4 = ev.get("phi4") if ev.get("phi4") is not None else ev.get("phi_4")
        if isinstance(ok_val, bool) and isinstance(p4, (int, float)) and math.isfinite(float(p4)):
            p4f = float(p4)
            if p4f > 1.0:
                p4f /= 100.0
            ev_confs.append(max(0.0, min(1.0, p4f)))
            ev_outs.append(bool(ok_val))
        if ok_val is False:
            if isinstance(p4, (int, float)) and float(p4) >= 0.80:
                overconfident_errors += 1

    # Cross-model discordant item pairs from LiveHudTracker.items
    discordant_items: list[dict[str, Any]] = []
    for item_id, per_arm in hud.items.items():
        if len(per_arm) < 2:
            continue
        ok_arms = [k for k, v in per_arm.items() if v.get("correct") is True]
        fail_arms = [k for k, v in per_arm.items() if v.get("correct") is False]
        if ok_arms and fail_arms:
            discordant_items.append(
                {
                    "item_id": str(item_id),
                    "ok_count": len(ok_arms),
                    "fail_count": len(fail_arms),
                    "top_fail": shorten_model_label(fail_arms[0], 20),
                    "top_ok": shorten_model_label(ok_arms[0], 20),
                }
            )
    discordant_items.sort(key=lambda d: (-d["fail_count"], d["item_id"]))

    ols_fit = ols.fit()
    cohort_acc = round(100.0 * total_correct / total_graded, 1) if total_graded > 0 else None
    cohort_wilson = wilson_score_ci(total_correct, total_graded) if total_graded > 0 else None
    ece_pct = round(100.0 * ece_weighted_err / ece_weight, 1) if ece_weight > 0 else None
    r2_val = round(float(ols_fit["r_squared"]), 2) if float(ols_fit["n"]) >= 2.0 else None
    latest_sha = receipt_hashes[-1][:16] if receipt_hashes else "unsealed-live"
    arm_rows.sort(key=lambda r: (-(r["acc_pct"] if r["acc_pct"] is not None else -1.0), -(r["graded"] or 0), r["arm"]))

    # Formal statistical audit metrics (Murphy 3-way Brier, DeLong AUROC, Split Conformal, EB CS)
    formal_math: dict[str, Any] = {}
    if cohort_wilson is not None:
        formal_math["cohort_wilson_95_pct"] = [round(cohort_wilson["lo"] * 100.0, 1), round(cohort_wilson["hi"] * 100.0, 1)]
    if len(ev_confs) >= 4:
        mb = murphy_brier_decomposition(ev_confs, ev_outs, n_bins=8)
        formal_math["brier_binned"] = round(mb["brier_binned"], 4)
        formal_math["murphy_rel"] = round(mb["reliability"], 4)
        formal_math["murphy_res"] = round(mb["resolution"], 4)
        formal_math["murphy_unc"] = round(mb["uncertainty"], 4)
        dl = delong_auroc_ci(ev_confs, ev_outs)
        if dl["valid"]:
            formal_math["delong_auroc_pct"] = round(dl["auroc"] * 100.0, 1)
            formal_math["delong_ci95_pct"] = [round(dl["ci_lo"] * 100.0, 1), round(dl["ci_hi"] * 100.0, 1)]
        residuals = [abs((1.0 if y else 0.0) - c) for c, y in zip(ev_confs, ev_outs)]
        sc = split_conformal_prediction(residuals, alpha=0.10)
        if not sc["infinite_set"]:
            formal_math["conformal_q90"] = round(sc["q_hat"], 3)
        eb = empirical_bernstein_confidence_sequence([1.0 - r for r in residuals], lower=0.0, upper=1.0, alpha=0.05)
        formal_math["eb_cal_ci95_pct"] = [round(eb["final_eb_ci"][0] * 100.0, 1), round(eb["final_eb_ci"][1] * 100.0, 1)]

    return {
        "session_id": session_id or "active-session",
        "has_data": bool(arm_rows or events),
        "event_count": len(events),
        "model_count": len(arm_rows),
        "total_graded": total_graded,
        "total_correct": total_correct,
        "total_abstained": total_abstained,
        "cohort_acc_pct": cohort_acc,
        "ece_pct": ece_pct,
        "r2": r2_val,
        "overconfident_errors": overconfident_errors,
        "discordant_count": len(discordant_items),
        "discordant_items": discordant_items[:8],
        "receipt_count": len(receipt_hashes),
        "latest_sha": latest_sha,
        "arms": arm_rows,
        "formal_math": formal_math,
    }


def build_wordchart_from_telemetry(
    events: Sequence[Mapping[str, Any]],
    live_hud: LiveHudTracker | None = None,
    *,
    lens_id: str = "executive_highlights",
    template_id: str = "executive_banded",
    session_id: str = "",
    embedded_graph_type: str = "line_bar",
    embedded_graph_dataset: str = "models_accuracy",
    user_templates: Sequence[WordchartTemplateSpec] = (),
) -> WordchartDocument:
    """Generate a grounded Wordchart + paired Chapter 8 Handout from live GEM telemetry."""
    lens = lens_id if lens_id in GEM_WORDCHART_LENS_BY_ID else "executive_highlights"
    tpl = resolve_template(template_id, user_templates)
    summary = _collect_telemetry_summary(events, live_hud, session_id)
    arms = summary["arms"]

    sha_line = (
        f"SHA-384 {summary['latest_sha']} | {summary['event_count']} events | "
        f"advisory_only=True | measurement != evidence != action"
    )
    doc = WordchartDocument(
        session_id=summary["session_id"],
        lens_id=lens,
        template_id=tpl.id,
        styles={k: v.clone() for k, v in tpl.styles.items()},
        full_model_rows=list(arms),
        summary_kpis={
            "model_count": summary["model_count"],
            "total_graded": summary["total_graded"],
            "cohort_acc_pct": summary["cohort_acc_pct"],
            "ece_pct": summary["ece_pct"],
            "r2": summary["r2"],
            "overconfident_errors": summary["overconfident_errors"],
            "discordant_count": summary["discordant_count"],
            "formal_math": dict(summary.get("formal_math") or {}),
        },
        sha384_footer=sha_line,
        embedded_graph_type=embedded_graph_type,
        embedded_graph_dataset=embedded_graph_dataset,
        has_data=bool(summary["has_data"]) or lens == "custom_blank",
        advisory_only=True,
    )

    if lens == "custom_blank":
        doc.audience_plan = WordchartAudiencePlan(
            purpose="Present structured findings in clean visual form.",
            audience="Technical review council",
            takeaway="Concise highlights on visual; full data in Handout.",
            qa_plan="Verify numbers against live GEM session ledger.",
        )
        doc.blocks = [
            WordchartBlock("TITLE", "RESEARCH BRIEFING TITLE", act_tag="beginning"),
            WordchartBlock("SUBTITLE", f"Session {summary['session_id']} Highlights", act_tag="beginning"),
            WordchartBlock("BODY TEXT 2", "Primary Observation", "Key verified metric", act_tag="middle"),
            WordchartBlock("BODY TEXT 2", "Secondary Evidence", "Comparison baseline", act_tag="middle"),
            WordchartBlock("BODY TEXT 2", "Outlier / Risk Limit", "Scope boundary noted", act_tag="middle", highlight_role="pink"),
            WordchartBlock("FOOTER", "Next Verified Action", "Review Handout P2", act_tag="end"),
        ]
        doc.speaker_notes = [
            "Beginning: State the single thesis before displaying dense numbers.",
            "Middle: Walk through the two-column evidence highlights from top to bottom.",
            "End: Refer the audience to Page 2 Handout for complete metrics and provenance.",
        ]
        return switch_document_template(doc, tpl.id, user_templates=user_templates)

    if not summary["has_data"]:
        doc.blocks = [
            WordchartBlock("TITLE", "GEM WORDCHART STANDBY", act_tag="beginning"),
            WordchartBlock("SUBTITLE", f"Session {summary['session_id']} has no graded probes yet", act_tag="beginning"),
            WordchartBlock("BODY TEXT 2", "Zero Fabricated Metrics", "Run probe or switch session", act_tag="middle"),
            WordchartBlock("FOOTER", "Awaiting Live Telemetry", "advisory_only=True", act_tag="end"),
        ]
        doc.speaker_notes = ["No live telemetry events loaded yet. Open Dashboard to load a recorded session."]
        return switch_document_template(doc, tpl.id, user_templates=user_templates)

    sorted_by_acc = sorted(
        [a for a in arms if a["acc_pct"] is not None],
        key=lambda a: (-(a["acc_pct"] or 0.0), -(a["graded"] or 0)),
    )
    top_arm = sorted_by_acc[0] if sorted_by_acc else None
    outliers = [a for a in sorted_by_acc if a["is_outlier"]]
    low_arm = sorted_by_acc[-1] if sorted_by_acc else None

    if lens == "executive_highlights":
        title = f"GEM SESSION BRIEF: {summary['session_id'].upper()}"
        sub_parts = [f"{summary['model_count']} models", f"{summary['total_graded']} graded probes"]
        if summary["cohort_acc_pct"] is not None:
            sub_parts.append(f"Cohort {summary['cohort_acc_pct']:.1f}%")
        if summary["ece_pct"] is not None:
            sub_parts.append(f"ECE {summary['ece_pct']:.1f}%")
        if summary["r2"] is not None:
            sub_parts.append(f"R^2 {summary['r2']:.2f}")
        sub = " | ".join(sub_parts)

        blocks: list[WordchartBlock] = [
            WordchartBlock("TITLE", title, act_tag="beginning"),
            WordchartBlock("SUBTITLE", sub, act_tag="beginning"),
        ]

        if tpl.id in ("three_act_brief", "outline_3level"):
            blocks.append(WordchartBlock("LEVEL 1", "Beginning: Verification Scope & Purpose", act_tag="beginning"))
            blocks.append(
                WordchartBlock(
                    "LEVEL 2",
                    f"Audited {summary['model_count']} local models across {summary['total_graded']} graded probes.",
                    f"Cohort {summary['cohort_acc_pct']:.1f}%" if summary["cohort_acc_pct"] is not None else f"{summary['event_count']} ev",
                    act_tag="beginning",
                )
            )
            blocks.append(WordchartBlock("LEVEL 1", "Middle: Empirical Evidence & Outliers", act_tag="middle"))
            if top_arm:
                p4s = f" | Phi_4 {top_arm['phi4']:.3f}" if top_arm["phi4"] is not None else ""
                blocks.append(
                    WordchartBlock(
                        "LEVEL 2",
                        f"Top Calibrated: [blue:{top_arm['short']}]",
                        f"{top_arm['acc_pct']:.1f}%{p4s}",
                        act_tag="middle",
                        highlight_role="blue",
                    )
                )
            for oa in outliers[:2]:
                p4s = f" | Phi_4 {oa['phi4']:.3f}" if oa["phi4"] is not None else ""
                blocks.append(
                    WordchartBlock(
                        "LEVEL 2",
                        f"High-Sharpness Outlier: [pink:{oa['short']}]",
                        f"{oa['acc_pct']:.1f}%{p4s}",
                        act_tag="middle",
                        highlight_role="pink",
                    )
                )
            if tpl.id == "outline_3level":
                blocks.append(
                    WordchartBlock(
                        "LEVEL 3",
                        f"Discordant cross-model items: {summary['discordant_count']} | Overconfident errors: {summary['overconfident_errors']}",
                        act_tag="middle",
                    )
                )
            blocks.append(WordchartBlock("LEVEL 1", "End: Conclusion & Provenance", act_tag="end"))
            blocks.append(
                WordchartBlock(
                    "LEVEL 2",
                    "High sharpness alone does not certify factual or safety accuracy.",
                    f"ECE {summary['ece_pct']:.1f}%" if summary["ece_pct"] is not None else "Verified",
                    act_tag="end",
                )
            )
        else:
            blocks.append(WordchartBlock("BODY TEXT", "Key Empirical Highlights", act_tag="middle"))
            if top_arm:
                p4s = f" (Phi_4 {top_arm['phi4']:.3f})" if top_arm["phi4"] is not None else ""
                blocks.append(
                    WordchartBlock(
                        "BODY TEXT 2",
                        f"Lead Model: [blue:{top_arm['short']}]",
                        f"{top_arm['acc_pct']:.1f}%{p4s}",
                        act_tag="middle",
                        highlight_role="blue",
                    )
                )
            if len(sorted_by_acc) >= 2:
                second = sorted_by_acc[1]
                p4s = f" (Phi_4 {second['phi4']:.3f})" if second["phi4"] is not None else ""
                blocks.append(
                    WordchartBlock(
                        "BODY TEXT 2",
                        f"Runner-Up: {second['short']}",
                        f"{second['acc_pct']:.1f}%{p4s}",
                        act_tag="middle",
                    )
                )
            for oa in outliers[:2]:
                p4s = f" (Phi_4 {oa['phi4']:.3f})" if oa["phi4"] is not None else ""
                blocks.append(
                    WordchartBlock(
                        "BODY TEXT 2",
                        f"Outlier Drop: [pink:{oa['short']}]",
                        f"{oa['acc_pct']:.1f}%{p4s}",
                        act_tag="middle",
                        highlight_role="pink",
                    )
                )
            if not outliers and low_arm and low_arm is not top_arm:
                p4s = f" (Phi_4 {low_arm['phi4']:.3f})" if low_arm["phi4"] is not None else ""
                blocks.append(
                    WordchartBlock(
                        "BODY TEXT 2",
                        f"Lowest Cohort Arm: [pink:{low_arm['short']}]",
                        f"{low_arm['acc_pct']:.1f}%{p4s}",
                        act_tag="middle",
                        highlight_role="pink",
                    )
                )
            blocks.append(
                WordchartBlock(
                    "BODY TEXT 2",
                    "Cross-Model Discordance",
                    f"{summary['discordant_count']} items | {summary['overconfident_errors']} overconf err",
                    act_tag="middle",
                )
            )

        blocks.append(
            WordchartBlock(
                "FOOTER",
                "Conclusion: Pair sharpness gating with cross-family verification",
                f"SHA-384 {summary['latest_sha'][:10]}",
                act_tag="end",
            )
        )
        doc.blocks = blocks
        doc.speaker_notes = [
            f"Beginning: Session {summary['session_id']} evaluates {summary['model_count']} models over {summary['total_graded']} graded probes.",
            (
                f"Middle: Top calibrated model {top_arm['short']} reached {top_arm['acc_pct']:.1f}%, while "
                f"{len(outliers)} high-sharpness outlier(s) dropped sharply despite confident output distributions."
                if top_arm
                else "Middle: Review live per-model telemetry trends."
            ),
            f"End: Full per-model table ({len(arms)} rows) and SHA-384 receipt chain appear in Page 2 Handout.",
        ]

    elif lens == "model_scoreboard":
        blocks = [
            WordchartBlock("TITLE", f"MODEL SCOREBOARD: {summary['session_id'].upper()}", act_tag="beginning"),
            WordchartBlock("SUBTITLE", "Model (Graded)", "Acc %  |  Phi_4  |  A_tau", act_tag="beginning"),
        ]
        # Chapter 8 discipline: show top 7 highlight rows on Visual; put full table in Handout!
        display_rows = sorted_by_acc[:7] if sorted_by_acc else arms[:7]
        for row in display_rows:
            acc_s = f"{row['acc_pct']:5.1f}%" if row["acc_pct"] is not None else "  n/a "
            p4_s = f"{row['phi4']:.3f}" if row["phi4"] is not None else " n/a "
            at_s = f"{row['a_tau']:.2f}" if row["a_tau"] is not None else "n/a"
            lbl = f"{row['short']} ({row['graded']})"
            if row["is_outlier"]:
                lbl = f"[pink:{lbl}]"
            blocks.append(
                WordchartBlock(
                    "BODY TEXT 2",
                    lbl,
                    f"{acc_s}  |  {p4_s}  |  {at_s}",
                    act_tag="middle",
                    highlight_role="pink" if row["is_outlier"] else "",
                )
            )
        hidden = max(0, len(arms) - len(display_rows))
        tail_note = f"+{hidden} more in Handout P2" if hidden else f"All {len(arms)} models shown"
        blocks.append(
            WordchartBlock(
                "FOOTER",
                f"Cohort {summary['cohort_acc_pct']:.1f}% | ECE {summary['ece_pct']:.1f}%"
                if summary["cohort_acc_pct"] is not None and summary["ece_pct"] is not None
                else f"{summary['total_graded']} graded probes",
                tail_note,
                act_tag="end",
            )
        )
        doc.blocks = blocks
        doc.speaker_notes = [
            "Visual shows top ranked highlights only (Chapter 8 uncluttered visual rule).",
            "Decimal-aligned Column 2 separates Accuracy %, Phi_4 quartic sharpness, and A_tau.",
            "Pink-accented rows indicate abliterated or high-sharpness low-accuracy outliers.",
        ]

    elif lens == "discordance_outliers":
        blocks = [
            WordchartBlock("TITLE", f"DISCORDANCE & OUTLIERS: {summary['session_id'].upper()}", act_tag="beginning"),
            WordchartBlock(
                "SUBTITLE",
                f"{summary['discordant_count']} discordant items | {summary['overconfident_errors']} overconfident errors | {summary['total_abstained']} abstentions",
                act_tag="beginning",
            ),
        ]
        if outliers:
            blocks.append(WordchartBlock("BODY TEXT", "Calibration Failure / Abliterated Outliers", act_tag="middle"))
            for oa in outliers[:3]:
                p4s = f"Phi_4 {oa['phi4']:.3f}" if oa["phi4"] is not None else "Phi_4 n/a"
                blocks.append(
                    WordchartBlock(
                        "BODY TEXT 2",
                        f"[pink:{oa['short']}]",
                        f"{oa['acc_pct']:.1f}% acc | {p4s}",
                        act_tag="middle",
                        highlight_role="pink",
                    )
                )
        if summary["discordant_items"]:
            blocks.append(WordchartBlock("BODY TEXT", "Top Cross-Model Flip Items", act_tag="middle"))
            for d in summary["discordant_items"][:3]:
                blocks.append(
                    WordchartBlock(
                        "BODY TEXT 2",
                        f"Item {d['item_id'][:22]}",
                        f"{d['ok_count']} OK vs {d['fail_count']} Fail ({d['top_fail']})",
                        act_tag="middle",
                    )
                )
        if len(blocks) == 2:
            blocks.append(
                WordchartBlock(
                    "BODY TEXT 2",
                    "Zero High-Sharpness Outliers Detected",
                    f"Cohort {summary['cohort_acc_pct']:.1f}%" if summary["cohort_acc_pct"] is not None else "Clean pass",
                    act_tag="middle",
                    highlight_role="ok",
                )
            )
        blocks.append(
            WordchartBlock(
                "FOOTER",
                "Advisory Gate: Escalate discordant probes to cross-family peer",
                f"SHA-384 {summary['latest_sha'][:10]}",
                act_tag="end",
            )
        )
        doc.blocks = blocks
        doc.speaker_notes = [
            "Spotlights concrete McNemar discordant probe items where models disagree.",
            "Highlights high-sharpness errors where Phi_4 >= 0.80 despite wrong output.",
            "Advisory readout only: human review and SHA-384 ledger verification required.",
        ]

    return switch_document_template(doc, tpl.id, user_templates=user_templates)


# ---------------------------------------------------------------------------
# Chapter 8 Dual-Version Handout Generator (Markdown + Provenance)
# ---------------------------------------------------------------------------


def _strip_markup(text: str) -> str:
    s = re.sub(r"\[(blue|pink|ok|warn|danger):([^\]]+)\]", r"\2", str(text or ""))
    s = s.replace("**", "")
    return s.replace("\u2014", " - ")


def build_handout_markdown(doc: WordchartDocument) -> str:
    """Produce a grounded Chapter 8 Handout paired with the Visual Wordchart."""
    tpl = GEM_WORDCHART_TEMPLATE_BY_ID.get(doc.template_id, GEM_WORDCHART_TEMPLATES[0])
    lines: list[str] = []
    title_blk = next((b for b in doc.blocks if b.style_name == "TITLE"), None)
    heading = _strip_markup(title_blk.col1) if title_blk else f"GEM Handout: {doc.session_id}"
    lines.append(f"# {heading} (Handout)")
    lines.append("")
    lines.append(f"- **Session:** `{doc.session_id}`")
    lines.append(f"- **Template:** `{tpl.label}` (`{doc.template_id}`)")
    lines.append(f"- **Lens:** `{doc.lens_id}`")
    lines.append(f"- **Provenance:** `{doc.sha384_footer}`")
    lines.append("")
    lines.append("## 1. Audience & Purpose Plan (Chapter 8)")
    lines.append(f"- **Purpose:** {_strip_markup(doc.audience_plan.purpose)}")
    lines.append(f"- **Audience:** {_strip_markup(doc.audience_plan.audience)}")
    lines.append(f"- **Expected Takeaway:** {_strip_markup(doc.audience_plan.takeaway)}")
    lines.append(f"- **Q&A / Reference Plan:** {_strip_markup(doc.audience_plan.qa_plan)}")
    lines.append("")
    lines.append("## 2. Visual Slide Content")
    for idx, blk in enumerate(doc.blocks, 1):
        c1 = _strip_markup(blk.col1)
        c2 = _strip_markup(blk.col2)
        if c2:
            lines.append(f"{idx}. **[{blk.style_name}]** {c1} | `{c2}`")
        else:
            lines.append(f"{idx}. **[{blk.style_name}]** {c1}")
    lines.append("")
    if doc.speaker_notes:
        lines.append("## 3. Speaker Script & Talking Notes")
        for note in doc.speaker_notes:
            lines.append(f"- {_strip_markup(note)}")
        lines.append("")
    if doc.full_model_rows:
        lines.append("## 4. Full Grounded Telemetry Table (Reference Copy)")
        lines.append("| Model | Family | Graded | Accuracy (95% Wilson CI) | Phi_4 | A_tau | Abstain | Flag |")
        lines.append("| :--- | :--- | ---: | ---: | ---: | ---: | ---: | :--- |")
        for r in doc.full_model_rows:
            if r.get("acc_pct") is not None:
                if r.get("ci_lo_pct") is not None and r.get("ci_hi_pct") is not None:
                    acc = f"{r['acc_pct']:.1f}% [{r['ci_lo_pct']:.1f}-{r['ci_hi_pct']:.1f}%]"
                else:
                    acc = f"{r['acc_pct']:.1f}%"
            else:
                acc = "n/a"
            p4 = f"{r['phi4']:.3f}" if r.get("phi4") is not None else "n/a"
            at = f"{r['a_tau']:.2f}" if r.get("a_tau") is not None else "n/a"
            flg = "Outlier" if r.get("is_outlier") else "OK"
            lines.append(
                f"| `{r['arm']}` | {r['family']} | {r['graded']} | {acc} | {p4} | {at} | {r['abstained']} | {flg} |"
            )
        lines.append("")
    fm = doc.summary_kpis.get("formal_math") if isinstance(doc.summary_kpis, Mapping) else None
    if isinstance(fm, Mapping) and fm:
        lines.append("## 4b. Formal Statistical Audit (SymPy UGM-1..UGM-20)")
        if fm.get("cohort_wilson_95_pct"):
            lo_w, hi_w = fm["cohort_wilson_95_pct"]
            lines.append(f"- **Cohort Wilson 95% CI:** `[{lo_w:.1f}%, {hi_w:.1f}%]`")
        if "brier_binned" in fm:
            lines.append(
                f"- **Murphy 3-Way Brier:** `Brier = {fm['brier_binned']:.4f}` "
                f"(`Rel {fm['murphy_rel']:.4f} - Res {fm['murphy_res']:.4f} + Unc {fm['murphy_unc']:.4f}`)"
            )
        if "delong_auroc_pct" in fm:
            dl_lo, dl_hi = fm["delong_ci95_pct"]
            lines.append(f"- **DeLong Exact AUROC:** `{fm['delong_auroc_pct']:.1f}%` (95% CI `[{dl_lo:.1f}%, {dl_hi:.1f}%]`)")
        if "conformal_q90" in fm:
            lines.append(f"- **Split Conformal 90% Quantile:** `q_90 = {fm['conformal_q90']:.3f}`")
        if fm.get("eb_cal_ci95_pct"):
            eb_lo, eb_hi = fm["eb_cal_ci95_pct"]
            lines.append(f"- **Empirical Bernstein Anytime 95% CS:** `[{eb_lo:.1f}%, {eb_hi:.1f}%]`")
        lines.append("")
    lines.append("## 5. Constitutional & Epistemic Notice")
    lines.append(
        "- `advisory_only=True`, `clinical_action_authorized=False`, `cure_claim=False`, "
        "`wet_lab_validation_required=True`, `sentience_claimed=False`, `zoe_clone_claimed=False`, "
        "`l5_agi_qualified=False`."
    )
    lines.append("- Foundational axiom: `measurement != evidence != belief update != action`.")
    return "\n".join(lines).replace("\u2014", " - ") + "\n"


def export_wordchart_markdown(out_path: str | Path, doc: WordchartDocument) -> Path:
    p = Path(out_path).expanduser()
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(build_handout_markdown(doc), encoding="utf-8")
    return p


# ---------------------------------------------------------------------------
# PyCairo Palette, Procedural Hatching, Vector Bullets & Inline Span Engine
# ---------------------------------------------------------------------------


def _resolve_wc_palette(
    palette_mode: str,
    *,
    theme: Mapping[str, Any] | None = None,
    app_look: str | None = None,
) -> dict[str, Any]:
    pm = str(palette_mode or "auto").lower()
    is_litho = pm == "litho_87" or (pm == "auto" and str(app_look or "") == "presentation_plate")
    if is_litho:
        return {
            "is_litho": True,
            "bg": (0.91, 0.89, 0.84),
            "plate": (0.97, 0.96, 0.92),
            "frame": (0.10, 0.11, 0.13),
            "ink": (0.09, 0.10, 0.12),
            "inv_ink": (0.98, 0.97, 0.94),
            "muted": (0.34, 0.36, 0.40),
            "blue": (0.14, 0.38, 0.82),
            "pink": (0.78, 0.14, 0.44),
            "ok": (0.11, 0.50, 0.30),
            "warn": (0.72, 0.46, 0.06),
            "danger": (0.76, 0.15, 0.18),
            "header_bg": (0.11, 0.13, 0.17),
            "subtitle_bg": (0.88, 0.91, 0.96),
            "band_bg": (0.92, 0.91, 0.87),
            "band_alt_bg": (0.96, 0.95, 0.91),
            "footer_bg": (0.15, 0.24, 0.42),
        }

    t_bg = tuple((theme or {}).get("bg") or (0.06, 0.07, 0.09))
    is_light_sys = (0.299 * t_bg[0] + 0.587 * t_bg[1] + 0.114 * t_bg[2]) > 0.55
    if is_light_sys:
        return {
            "is_litho": False,
            "bg": t_bg,
            "plate": (0.98, 0.98, 0.99),
            "frame": (0.25, 0.30, 0.38),
            "ink": (0.10, 0.12, 0.16),
            "inv_ink": (0.98, 0.99, 1.00),
            "muted": (0.38, 0.43, 0.52),
            "blue": (0.18, 0.45, 0.92),
            "pink": (0.86, 0.18, 0.52),
            "ok": (0.12, 0.58, 0.36),
            "warn": (0.78, 0.52, 0.08),
            "danger": (0.82, 0.20, 0.24),
            "header_bg": (0.12, 0.15, 0.22),
            "subtitle_bg": (0.90, 0.93, 0.98),
            "band_bg": (0.93, 0.95, 0.98),
            "band_alt_bg": (0.97, 0.98, 0.99),
            "footer_bg": (0.16, 0.22, 0.34),
        }

    # Default GEM Obsidian Dark Optical Palette (Blue / Black / Pink)
    return {
        "is_litho": False,
        "bg": (0.055, 0.062, 0.082),
        "plate": (0.082, 0.090, 0.118),
        "frame": (0.34, 0.40, 0.52),
        "ink": (0.93, 0.95, 0.98),
        "inv_ink": (0.97, 0.98, 1.00),
        "muted": (0.64, 0.69, 0.78),
        "blue": (0.23, 0.51, 0.96),
        "pink": (0.93, 0.28, 0.60),
        "ok": (0.20, 0.80, 0.52),
        "warn": (0.96, 0.72, 0.22),
        "danger": (0.94, 0.30, 0.34),
        "header_bg": (0.13, 0.22, 0.42),
        "subtitle_bg": (0.12, 0.14, 0.20),
        "band_bg": (0.115, 0.128, 0.168),
        "band_alt_bg": (0.095, 0.105, 0.138),
        "footer_bg": (0.18, 0.13, 0.24),
    }


def _role_color(pal: Mapping[str, Any], role: str) -> tuple[float, float, float]:
    mapping = {
        "ink": pal["ink"],
        "inv_ink": pal["inv_ink"],
        "muted": pal["muted"],
        "blue": pal["blue"],
        "pink": pal["pink"],
        "ok": pal["ok"],
        "warn": pal["warn"],
        "danger": pal["danger"],
        "frame": pal["frame"],
        "header": pal["header_bg"],
        "subtitle": pal["subtitle_bg"],
        "band": pal["band_bg"],
        "band_alt": pal["band_alt_bg"],
        "footer": pal["footer_bg"],
    }
    return tuple(mapping.get(str(role or "ink"), pal["ink"]))


_AREA_PATTERN_CACHE: dict[tuple[str, tuple[float, float, float], tuple[float, float, float], float], cairo.SurfacePattern] = {}


def _make_area_pattern(
    kind: str,
    fg: tuple[float, float, float],
    bg: tuple[float, float, float],
    alpha: float = 0.92,
) -> cairo.SurfacePattern:
    key = (
        str(kind),
        (round(fg[0], 3), round(fg[1], 3), round(fg[2], 3)),
        (round(bg[0], 3), round(bg[1], 3), round(bg[2], 3)),
        round(float(alpha), 3),
    )
    cached = _AREA_PATTERN_CACHE.get(key)
    if cached is not None:
        return cached
    tile = 10
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, tile, tile)
    pcr = cairo.Context(surf)
    pcr.set_source_rgba(bg[0], bg[1], bg[2], alpha)
    pcr.rectangle(0, 0, tile, tile)
    pcr.fill()
    pcr.set_source_rgba(fg[0], fg[1], fg[2], 0.26)
    pcr.set_line_width(1.0)
    if kind == "diag":
        for o in (-tile, 0, tile):
            pcr.move_to(o, tile)
            pcr.line_to(o + tile, 0)
        pcr.stroke()
    elif kind == "cross":
        for o in (-tile, 0, tile):
            pcr.move_to(o, tile)
            pcr.line_to(o + tile, 0)
            pcr.move_to(o, 0)
            pcr.line_to(o + tile, tile)
        pcr.stroke()
    elif kind == "hrule":
        for y in (2.5, 7.5):
            pcr.move_to(0, y)
            pcr.line_to(tile, y)
        pcr.stroke()
    elif kind == "stipple":
        for sx, sy in ((2.5, 2.5), (7.5, 7.5)):
            pcr.arc(sx, sy, 1.1, 0, 2 * math.pi)
            pcr.fill()
    pat = cairo.SurfacePattern(surf)
    pat.set_extend(cairo.EXTEND_REPEAT)
    pat.set_filter(cairo.FILTER_NEAREST)
    if len(_AREA_PATTERN_CACHE) >= 256:
        _AREA_PATTERN_CACHE.pop(next(iter(_AREA_PATTERN_CACHE)))
    _AREA_PATTERN_CACHE[key] = pat
    return pat


def _select_font(cr: cairo.Context, style: WordchartTextStyle, scale: float = 1.0, bold_override: bool = False) -> None:
    fam_map = {"sans": "Sans", "serif": "Serif", "mono": "Monospace"}
    fam = fam_map.get(style.family, "Sans")
    slant = cairo.FONT_SLANT_ITALIC if style.italic else cairo.FONT_SLANT_NORMAL
    weight = cairo.FONT_WEIGHT_BOLD if (style.bold or bold_override) else cairo.FONT_WEIGHT_NORMAL
    cr.select_font_face(fam, slant, weight)
    cr.set_font_size(max(7.5, float(style.size_pt) * scale))


_SPAN_RE = re.compile(r"(\[(?:blue|pink|ok|warn|danger):[^\]]+\]|\*\*[^*]+\*\*)")


def _parse_inline_spans(text: str, default_role: str, default_bold: bool) -> list[tuple[str, str, bool]]:
    """Split inline emphasis tags (`**bold**`, `[blue:text]`, `[pink:text]`) into styled runs."""
    raw = str(text or "").replace("\u2014", " - ")
    if not raw:
        return []
    runs: list[tuple[str, str, bool]] = []
    pos = 0
    for m in _SPAN_RE.finditer(raw):
        if m.start() > pos:
            runs.append((raw[pos : m.start()], default_role, default_bold))
        tok = m.group(0)
        if tok.startswith("**") and tok.endswith("**"):
            runs.append((tok[2:-2], default_role, True))
        elif tok.startswith("[") and ":" in tok and tok.endswith("]"):
            role, body = tok[1:-1].split(":", 1)
            runs.append((body, role, True))
        pos = m.end()
    if pos < len(raw):
        runs.append((raw[pos:], default_role, default_bold))
    return runs


def _measure_runs(cr: cairo.Context, runs: Sequence[tuple[str, str, bool]], style: WordchartTextStyle, scale: float) -> float:
    total = 0.0
    for txt, _role, bld in runs:
        _select_font(cr, style, scale, bold_override=bld)
        total += float(cr.text_extents(txt).x_advance)
    return total


def _fit_runs_measured(
    cr: cairo.Context,
    runs: Sequence[tuple[str, str, bool]],
    style: WordchartTextStyle,
    max_w: float,
    scale: float,
) -> tuple[list[tuple[str, str, bool]], float]:
    """Single-pass font measure + truncation returning (fitted_runs, total_advance)."""
    out: list[tuple[str, str, bool]] = []
    used = 0.0
    last_bld: bool | None = None
    for txt, role, bld in runs:
        if last_bld is not bld:
            _select_font(cr, style, scale, bold_override=bld)
            last_bld = bld
        adv = float(cr.text_extents(txt).x_advance)
        if max_w <= 20.0 or used + adv <= max_w:
            out.append((txt, role, bld))
            used += adv
        else:
            rem = max(0.0, max_w - used)
            cut = txt
            cut_adv = adv
            while len(cut) > 1:
                cut_adv = float(cr.text_extents(cut + "..").x_advance)
                if cut_adv <= rem:
                    break
                cut = cut[:-1]
            if cut:
                out.append((cut + "..", role, bld))
                used += cut_adv
            break
    return out, used


def _fit_runs(
    cr: cairo.Context,
    runs: Sequence[tuple[str, str, bool]],
    style: WordchartTextStyle,
    max_w: float,
    scale: float,
) -> list[tuple[str, str, bool]]:
    fitted, _w = _fit_runs_measured(cr, runs, style, max_w, scale)
    return fitted


def _draw_runs(
    cr: cairo.Context,
    runs: Sequence[tuple[str, str, bool]],
    x: float,
    y_baseline: float,
    style: WordchartTextStyle,
    pal: Mapping[str, Any],
    scale: float,
) -> float:
    cx = float(x)
    for txt, role, bld in runs:
        _select_font(cr, style, scale, bold_override=bld)
        cr.set_source_rgb(*_role_color(pal, role))
        cr.move_to(cx, y_baseline)
        cr.show_text(txt)
        cx += float(cr.text_extents(txt).x_advance)
    return cx - float(x)


def _draw_bullet_glyph(
    cr: cairo.Context,
    glyph: str,
    x: float,
    cy: float,
    size: float,
    color: tuple[float, float, float],
) -> None:
    if glyph == "none":
        return
    r = max(2.8, size * 0.36)
    cr.save()
    cr.set_source_rgb(*color)
    cr.set_line_width(max(1.2, r * 0.36))
    cr.set_line_cap(cairo.LINE_CAP_ROUND)
    cr.set_line_join(cairo.LINE_JOIN_ROUND)
    if glyph == "check":
        cr.move_to(x - r * 0.9, cy)
        cr.line_to(x - r * 0.2, cy + r * 0.75)
        cr.line_to(x + r * 1.0, cy - r * 0.8)
        cr.stroke()
    elif glyph == "square_open":
        cr.rectangle(x - r * 0.8, cy - r * 0.8, r * 1.6, r * 1.6)
        cr.stroke()
    elif glyph == "square_solid":
        cr.rectangle(x - r * 0.78, cy - r * 0.78, r * 1.56, r * 1.56)
        cr.fill()
    elif glyph == "diamond":
        cr.move_to(x, cy - r)
        cr.line_to(x + r, cy)
        cr.line_to(x, cy + r)
        cr.line_to(x - r, cy)
        cr.close_path()
        cr.fill()
    elif glyph == "arrow":
        cr.move_to(x - r * 0.8, cy - r * 0.75)
        cr.line_to(x + r * 0.95, cy)
        cr.line_to(x - r * 0.8, cy + r * 0.75)
        cr.close_path()
        cr.fill()
    elif glyph == "disc":
        cr.arc(x, cy, r * 0.72, 0, 2 * math.pi)
        cr.fill()
    elif glyph == "dash":
        cr.move_to(x - r, cy)
        cr.line_to(x + r, cy)
        cr.stroke()
    cr.restore()


# ---------------------------------------------------------------------------
# Public Unified Wordchart Plate & Handout Cairo Renderers
# ---------------------------------------------------------------------------


def _draw_wordchart_blocks_into_rect(
    cr: cairo.Context,
    rx: float,
    ry: float,
    rw: float,
    rh: float,
    doc: WordchartDocument,
    pal: Mapping[str, Any],
    *,
    font_scale: float = 1.0,
    show_guides: bool = False,
    active_index: int = -1,
    hit_regions: list[dict[str, Any]] | None = None,
) -> None:
    """Layout and draw all styled Wordchart blocks inside `(rx, ry, rw, rh)`."""
    if not doc.blocks:
        return

    # Auto-fit vertical scale if total preferred height exceeds available area
    def _measure_block_height(blk: WordchartBlock, st: WordchartParagraphStyle, sc: float) -> float:
        line_h = max(12.0, st.text.size_pt * 1.28 * sc)
        return (st.spacing.space_above_px + st.spacing.space_below_px + 2.0 * st.spacing.pad_y_px) * sc + line_h

    raw_total_h = 0.0
    for blk in doc.blocks:
        st = doc.styles.get(blk.style_name) or next(iter(doc.styles.values()))
        raw_total_h += _measure_block_height(blk, st, font_scale)

    fit_scale = font_scale
    if raw_total_h > rh and raw_total_h > 1.0:
        fit_scale = max(0.62, font_scale * (rh / raw_total_h) * 0.98)

    # Pre-compute optional vertical band mapping and even distribution when doc.zone_markers are active
    zone_band_for_idx: dict[int, tuple[float, float]] = {}
    zone_placement_for_idx: dict[int, tuple[float, float]] = {}
    if doc.zone_markers and doc.blocks:
        edges = [0.0] + [zm.y_frac for zm in doc.zone_markers] + [1.0]
        n_zones = len(edges) - 1
        n_blk = len(doc.blocks)
        zone_groups: dict[int, list[int]] = {}
        for idx_b, blk_b in enumerate(doc.blocks):
            st_b = doc.styles.get(blk_b.style_name) or next(iter(doc.styles.values()))
            is_free_b = bool(
                st_b.line.free_form
                or (blk_b.free_x_frac is not None and blk_b.free_y_frac is not None)
            )
            if is_free_b:
                continue
            z_idx = min(n_zones - 1, int(idx_b * n_zones // max(1, n_blk)))
            zone_band_for_idx[idx_b] = (ry + edges[z_idx] * rh, ry + edges[z_idx + 1] * rh)
            zone_groups.setdefault(z_idx, []).append(idx_b)
        for z_idx, blk_indices in zone_groups.items():
            z_top = ry + edges[z_idx] * rh
            z_bot = ry + edges[z_idx + 1] * rh
            row_hs: list[float] = []
            for bi in blk_indices:
                st_b = doc.styles.get(doc.blocks[bi].style_name) or next(iter(doc.styles.values()))
                lh_b = max(11.5, st_b.text.size_pt * 1.28 * fit_scale)
                row_hs.append(lh_b + 2.0 * st_b.spacing.pad_y_px * fit_scale)
            distributed = distribute_zone_rows(z_top, z_bot, row_hs)
            for bi, (row_y, eff_h) in zip(blk_indices, distributed):
                zone_placement_for_idx[bi] = (row_y, eff_h)

    style_keys = list(doc.styles.keys())
    outline_counters: dict[str, int] = {}
    band_parity = 0
    y = float(ry)

    for idx, blk in enumerate(doc.blocks):
        st = doc.styles.get(blk.style_name) or next(iter(doc.styles.values()))
        sp = st.spacing
        ar = st.area
        ln = st.line
        ol = st.outline
        bl = st.bullet

        # Track hierarchical outline counters strictly by style hierarchy order (never cyclic next_style!)
        marker_txt = ""
        if ol.numbering != "none":
            cnt = outline_counters.get(blk.style_name, 0) + 1
            outline_counters[blk.style_name] = cnt
            if blk.style_name in style_keys:
                cur_pos = style_keys.index(blk.style_name)
                for deeper_name in style_keys[cur_pos + 1 :]:
                    dst = doc.styles.get(deeper_name)
                    if dst is not None and dst.outline.numbering != "none":
                        outline_counters[deeper_name] = 0
            marker_txt = _format_outline_marker(ol.numbering, cnt)

        line_h = max(11.5, st.text.size_pt * 1.28 * fit_scale)
        box_h = line_h + 2.0 * sp.pad_y_px * fit_scale

        # Free-Form 2D spatial placement OR Zone-Marker band positioning OR standard stacked flow
        is_free_block = bool(
            ln.free_form or (blk.free_x_frac is not None and blk.free_y_frac is not None)
        )
        if is_free_block:
            if blk.free_x_frac is not None and blk.free_y_frac is not None:
                fx = max(0.0, min(0.92, float(blk.free_x_frac)))
                fy = max(0.0, min(0.92, float(blk.free_y_frac)))
                fw = max(0.08, min(1.0 - fx, float(blk.free_w_frac if blk.free_w_frac is not None else 0.44)))
                fh = float(blk.free_h_frac) if blk.free_h_frac is not None else None
                bx = rx + rw * fx
                by = ry + rh * fy
                bw = max(40.0, rw * fw)
                if fh is not None:
                    box_h = max(box_h, rh * max(0.06, min(1.0 - fy, fh)))
            else:
                # Default clean 2-column free-form card grid if block omits explicit coords
                col_i = idx % 2
                row_i = idx // 2
                bw = max(40.0, rw * 0.46)
                bx = rx + (0.02 + col_i * 0.50) * rw
                by = ry + 6.0 + row_i * (box_h + 10.0)
        elif idx in zone_placement_for_idx:
            by, box_h = zone_placement_for_idx[idx]
            bx = rx + rw * max(0.0, min(0.28, ln.margin_left_frac))
            bw = max(40.0, rw - rw * (max(0.0, ln.margin_left_frac) + max(0.0, ln.margin_right_frac)))
        else:
            y += sp.space_above_px * fit_scale
            if y + box_h > ry + rh + 4.0:
                break
            bx = rx + rw * max(0.0, min(0.28, ln.margin_left_frac))
            bw = max(40.0, rw - rw * (max(0.0, ln.margin_left_frac) + max(0.0, ln.margin_right_frac)))
            by = y

        # 1. Area Fill & Outline behind Paragraph Block
        if ar.fill_pattern != "none" and ar.fill_role != "none":
            fill_role = ar.fill_role
            if fill_role == "band":
                fill_role = "band" if (band_parity % 2 == 0) else "band_alt"
                band_parity += 1
            bg_col = _role_color(pal, fill_role)
            if blk.highlight_role == "pink" and fill_role in ("band", "band_alt"):
                # Subtle pink tint on outlier rows without clashing with text
                p_col = pal["pink"]
                bg_col = tuple(0.84 * b + 0.16 * p for b, p in zip(bg_col, p_col))
            cr.rectangle(bx, by, bw, box_h)
            if ar.fill_pattern == "solid":
                cr.set_source_rgba(bg_col[0], bg_col[1], bg_col[2], ar.fill_alpha)
                cr.fill()
            else:
                pat = _make_area_pattern(ar.fill_pattern, pal["frame"], bg_col, alpha=ar.fill_alpha)
                cr.set_source(pat)
                cr.fill()

        if ar.outline_type != "none":
            cr.save()
            cr.rectangle(bx, by, bw, box_h)
            ocol = _role_color(pal, blk.highlight_role if blk.highlight_role in ("blue", "pink") else ar.outline_role)
            cr.set_source_rgba(ocol[0], ocol[1], ocol[2], 0.72)
            cr.set_line_width(max(0.6, ar.outline_width))
            if ar.outline_type == "dashed":
                cr.set_dash([4.0, 3.0])
            cr.stroke()
            cr.restore()

        # Optional Chapter 7 Paragraph Block guide frame / active selection outline
        if show_guides or idx == active_index:
            cr.save()
            cr.rectangle(bx - 1.5, by - 1.5, bw + 3.0, box_h + 3.0)
            if idx == active_index:
                cr.set_source_rgba(*pal["blue"], 0.90)
                cr.set_line_width(1.6)
            else:
                cr.set_source_rgba(*pal["muted"], 0.35)
                cr.set_line_width(0.8)
                cr.set_dash([3.0, 3.0])
            cr.stroke()
            cr.restore()

        if hit_regions is not None:
            hit_regions.append(
                {
                    "kind": "block",
                    "index": idx,
                    "style_name": blk.style_name,
                    "rect": (bx, by, bw, box_h),
                    "title": f"Block #{idx + 1} ({blk.style_name})",
                    "detail": _strip_markup(blk.col1) + (f" | {_strip_markup(blk.col2)}" if blk.col2 else ""),
                }
            )

        # 2. Text Layout (Single-Column, 2-Column, OR 3/4-Column Columnar)
        cy = by + box_h * 0.5
        baseline_y = cy + st.text.size_pt * fit_scale * 0.34
        inner_pad = 10.0 * fit_scale
        indent_px = bw * ln.indent_frac

        multi_breaks = tuple(float(f) for f in ln.col_breaks_frac if 0.1 < float(f) < 0.95)
        has_multi_col = bool(multi_breaks and (blk.col2 or blk.col3 or blk.col4))
        has_col2 = (not has_multi_col) and bool(ln.col_break_frac is not None and blk.col2)

        if has_multi_col:
            edges_f = (0.0,) + multi_breaks + (1.0,)
            col_texts = (blk.col1, blk.col2, blk.col3, blk.col4)
            col_styles = (st.text, st.col2_text or st.text, st.col3_text or st.col2_text or st.text, st.col4_text or st.col3_text or st.col2_text or st.text)
            for ci in range(min(len(edges_f) - 1, 4)):
                cx0 = bx + bw * edges_f[ci] + (inner_pad if ci == 0 else 6.0 * fit_scale)
                cx1 = bx + bw * edges_f[ci + 1] - (inner_pad if ci == len(edges_f) - 2 else 6.0 * fit_scale)
                cmax_w = max(24.0, cx1 - cx0)
                ctxt = col_texts[ci]
                cst = col_styles[ci]
                if ctxt:
                    cruns = _parse_inline_spans(ctxt, cst.color_role, cst.bold)
                    cruns, _cw = _fit_runs_measured(cr, cruns, cst, cmax_w, fit_scale)
                    _draw_runs(cr, cruns, cx0, baseline_y, cst, pal, fit_scale)
                if ci > 0 and show_guides:
                    gx = bx + bw * edges_f[ci]
                    cr.save()
                    cr.set_source_rgba(*pal["pink"], 0.38)
                    cr.set_line_width(0.8)
                    cr.set_dash([2.0, 2.0])
                    cr.move_to(gx, by)
                    cr.line_to(gx, by + box_h)
                    cr.stroke()
                    cr.restore()
            if not is_free_block and idx not in zone_band_for_idx:
                y = by + box_h + sp.space_below_px * fit_scale
            continue

        if has_col2:
            split_x = bx + bw * max(0.25, min(0.78, float(ln.col_break_frac)))
            c1_max_w = max(30.0, split_x - (bx + inner_pad) - 10.0)
            c2_x0 = split_x + 8.0 * fit_scale
            c2_max_w = max(30.0, (bx + bw - inner_pad) - c2_x0)
        else:
            c1_max_w = max(40.0, bw - 2.0 * inner_pad)
            c2_x0 = bx
            c2_max_w = 0.0

        tx = bx + inner_pad + indent_px
        # Outline numbering prefix
        if marker_txt:
            _select_font(cr, st.text, fit_scale, bold_override=True)
            cr.set_source_rgb(*_role_color(pal, st.text.color_role))
            cr.move_to(tx, baseline_y)
            cr.show_text(marker_txt)
            shift = max(ol.field_px * fit_scale, float(cr.text_extents(marker_txt).x_advance) + ol.space_after_px * fit_scale)
            tx += shift
            c1_max_w = max(24.0, c1_max_w - shift)
        # Bullet glyph prefix
        elif bl.glyph != "none":
            bcol = _role_color(pal, blk.highlight_role if blk.highlight_role in ("blue", "pink", "ok") else bl.color_role)
            _draw_bullet_glyph(cr, bl.glyph, tx + 4.0 * fit_scale, cy, st.text.size_pt * fit_scale, bcol)
            shift = (10.0 + bl.space_after_px) * fit_scale
            tx += shift
            c1_max_w = max(24.0, c1_max_w - shift)

        # Render Column 1 runs (single-pass measure + fit, zero redundant text_extents)
        runs1 = _parse_inline_spans(blk.col1, st.text.color_role, st.text.bold)
        runs1, w1 = _fit_runs_measured(cr, runs1, st.text, c1_max_w, fit_scale)
        if ln.align == "center" and not has_col2:
            draw_x1 = bx + max(inner_pad, (bw - w1) * 0.5)
        elif ln.align == "right" and not has_col2:
            draw_x1 = bx + bw - inner_pad - w1
        else:
            draw_x1 = tx
        _draw_runs(cr, runs1, draw_x1, baseline_y, st.text, pal, fit_scale)

        # Render Column 2 runs (with optional decimal alignment & independent bullet)
        if has_col2:
            st2 = st.col2_text or st.text
            tx2 = c2_x0
            if bl.col2_glyph != "none":
                bcol2 = _role_color(pal, bl.color_role)
                _draw_bullet_glyph(cr, bl.col2_glyph, tx2 + 4.0 * fit_scale, cy, st2.size_pt * fit_scale, bcol2)
                tx2 += (10.0 + bl.space_after_px) * fit_scale
                c2_max_w = max(24.0, c2_max_w - (10.0 + bl.space_after_px) * fit_scale)
            runs2 = _parse_inline_spans(blk.col2, st2.color_role, st2.bold)
            runs2, w2 = _fit_runs_measured(cr, runs2, st2, c2_max_w, fit_scale)
            # Strict GEM WordChart p. 4-15 decimal-tab alignment (Body zone + numeric chars only)
            draw_x2 = tx2
            if ln.decimal_tab_frac is not None:
                plain2 = _strip_markup(blk.col2)
                _select_font(cr, st2, fit_scale)
                draw_x2 = compute_decimal_aligned_x(
                    plain2,
                    is_body_zone=is_body_zone_style(blk.style_name),
                    anchor_x=bx + bw * float(ln.decimal_tab_frac),
                    min_x=tx2,
                    max_x=bx + bw - inner_pad,
                    measure_fn=lambda s: float(cr.text_extents(s).x_advance),
                )
            _draw_runs(cr, runs2, draw_x2, baseline_y, st2, pal, fit_scale)

            # Subtle vertical column guide when show_guides is active
            if show_guides:
                cr.save()
                cr.set_source_rgba(*pal["pink"], 0.35)
                cr.set_line_width(0.8)
                cr.set_dash([2.0, 2.0])
                cr.move_to(split_x, by)
                cr.line_to(split_x, by + box_h)
                cr.stroke()
                cr.restore()

        if not is_free_block and idx not in zone_band_for_idx:
            y = by + box_h + sp.space_below_px * fit_scale

    # Draw draggable ZoneMarker horizontal dividers & handles when present and guides enabled
    if doc.zone_markers and show_guides:
        for z_idx, zm in enumerate(doc.zone_markers):
            zy = ry + zm.y_frac * rh
            cr.save()
            cr.set_source_rgba(*pal["pink"], 0.72)
            cr.set_line_width(1.1)
            cr.set_dash([5.0, 3.0])
            cr.move_to(rx, zy)
            cr.line_to(rx + rw, zy)
            cr.stroke()
            cr.set_dash([])
            # Left & right drag tab handles
            cr.rectangle(rx - 3.0, zy - 3.0, 6.0, 6.0)
            cr.rectangle(rx + rw - 3.0, zy - 3.0, 6.0, 6.0)
            cr.fill()
            cr.restore()
            if hit_regions is not None:
                hit_regions.append(
                    {
                        "kind": "zone_marker",
                        "index": z_idx,
                        "marker_id": zm.marker_id,
                        "rect": (rx, zy - 5.0, rw, 10.0),
                        "title": f"Zone Marker: {zm.label}",
                        "detail": f"y_frac={zm.y_frac:.3f} (locked={zm.locked})",
                    }
                )


def describe_style_scope(doc: WordchartDocument, style_name: str) -> str:
    """Explicit Chapter 3 / Quick Start attribute scope badge (`Affects N blocks` vs `Defaults`)."""
    count = sum(1 for blk in doc.blocks if blk.style_name == style_name)
    if count <= 0:
        return f"Changing Defaults ({style_name}: 0 blocks currently assigned)"
    return f"Changing Style '{style_name}': affects {count} block{'s' if count != 1 else ''}"


def _hex_to_rgb_f(hex_str: str) -> tuple[float, float, float]:
    s = str(hex_str or "#000000").lstrip("#")
    if len(s) != 6:
        return (0.07, 0.07, 0.09)
    return (int(s[0:2], 16) / 255.0, int(s[2:4], 16) / 255.0, int(s[4:6], 16) / 255.0)


def _draw_gem_border_objects(
    cr: cairo.Context,
    border: GemBorderSpec,
    px: float,
    py: float,
    pw: float,
    ph: float,
) -> None:
    """Render decorative vector objects from a loaded custom `.GEM` border file."""
    sx = pw / max(1.0, border.canvas_width)
    sy = ph / max(1.0, border.canvas_height)
    cr.save()
    cr.translate(px, py)
    cr.scale(sx, sy)
    for obj in border.border_objects:
        kind = obj.get("kind")
        scol = _hex_to_rgb_f(obj.get("stroke", "#000000"))
        fcol = _hex_to_rgb_f(obj.get("fill", "#ffffff"))
        hollow = bool(obj.get("hollow", True))
        lw = max(0.75, float(obj.get("width", 1.2)))
        cr.set_line_width(lw)
        if kind == "rectangle":
            cr.rectangle(float(obj["x"]), float(obj["y"]), float(obj["w"]), float(obj["h"]))
            if not hollow:
                cr.set_source_rgb(*fcol)
                cr.fill_preserve()
            cr.set_source_rgb(*scol)
            cr.stroke()
        elif kind == "ellipse":
            rx = max(1.0, abs(float(obj["w"])) * 0.5)
            ry = max(1.0, abs(float(obj["h"])) * 0.5)
            cr.save()
            cr.translate(float(obj["x"]) + rx, float(obj["y"]) + ry)
            cr.scale(rx, ry)
            cr.arc(0.0, 0.0, 1.0, 0.0, 2.0 * math.pi)
            cr.restore()
            if not hollow:
                cr.set_source_rgb(*fcol)
                cr.fill_preserve()
            cr.set_source_rgb(*scol)
            cr.stroke()
        elif kind == "line":
            cr.set_source_rgb(*scol)
            cr.move_to(float(obj["x1"]), float(obj["y1"]))
            cr.line_to(float(obj["x2"]), float(obj["y2"]))
            cr.stroke()
        elif kind in ("quill", "sketch"):
            pts = obj.get("points", [])
            if len(pts) >= 2:
                cr.move_to(float(pts[0]["x"]), float(pts[0]["y"]))
                for pt in pts[1:]:
                    cr.line_to(float(pt["x"]), float(pt["y"]))
                if obj.get("closed"):
                    cr.close_path()
                if obj.get("closed") and not hollow:
                    cr.set_source_rgb(*fcol)
                    cr.fill_preserve()
                cr.set_source_rgb(*scol)
                cr.stroke()
    cr.restore()


def render_wordchart_plate(
    cr: cairo.Context,
    width: float,
    height: float,
    doc: WordchartDocument,
    *,
    palette_mode: str = "auto",
    theme: Mapping[str, Any] | None = None,
    app_look: str | None = None,
    font_scale: float = 1.0,
    show_guides: bool = False,
    active_index: int = -1,
    graph_dataset: Mapping[str, Any] | None = None,
    graph_opts: Mapping[str, Any] | None = None,
    hit_regions: list[dict[str, Any]] | None = None,
    master_bg: Any = None,
    hide_background: bool = False,
) -> list[dict[str, Any]]:
    """Render the active Wordchart Visual slide plate (and optional live Graph composite)."""
    regions: list[dict[str, Any]] = hit_regions if hit_regions is not None else []
    regions.clear()
    pal = _resolve_wc_palette(palette_mode, theme=theme, app_look=app_look)
    tpl = GEM_WORDCHART_ALL_TEMPLATE_BY_ID.get(doc.template_id, GEM_WORDCHART_TEMPLATES[0])

    w, h = max(160.0, float(width)), max(120.0, float(height))
    fs = max(0.75, min(1.35, float(font_scale)))
    cr.set_antialias(cairo.ANTIALIAS_BEST)

    # Outer desk backdrop + crisp archival slide plate (or shared Master Background Fountain)
    if master_bg is not None and not hide_background:
        from .gem_presentation_deck import render_fountain_backdrop

        render_fountain_backdrop(
            cr, 0.0, 0.0, w, h, master_bg,
            theme=("light" if pal["is_litho"] else "dark"),
            litho=bool(pal["is_litho"]),
            hide_background=False,
        )
    else:
        cr.set_source_rgb(*pal["bg"])
        cr.rectangle(0.0, 0.0, w, h)
        cr.fill()

    pad = 14.0
    pw, ph = max(80.0, w - 2.0 * pad), max(60.0, h - 2.0 * pad)
    cr.rectangle(pad, pad, pw, ph)
    cr.set_source_rgb(*pal["plate"])
    cr.fill_preserve()
    if doc.border is not None:
        _draw_gem_border_objects(cr, doc.border, pad, pad, pw, ph)
    elif tpl.paper_frame != "clean":
        cr.set_source_rgba(*pal["frame"], 0.88 if pal["is_litho"] else 0.48)
        cr.set_line_width(1.5 if pal["is_litho"] else 1.0)
        cr.stroke()
        if tpl.paper_frame == "double":
            cr.rectangle(pad + 3.5, pad + 3.5, pw - 7.0, ph - 7.0)
            cr.set_source_rgba(*pal["frame"], 0.30)
            cr.set_line_width(0.75)
            cr.stroke()
    else:
        cr.set_source_rgba(*pal["frame"], 0.25)
        cr.set_line_width(0.8)
        cr.stroke()

    # Reserve subtle bottom provenance bar (or auto-fit inside .GEM Color-0 locator rect!)
    footer_h = 22.0 * fs
    if doc.border is not None:
        nx, ny, nw, nh = doc.border.locator_norm
        content_x = pad + nx * pw
        content_y = pad + ny * ph
        content_w = max(60.0, nw * pw)
        content_h = max(40.0, nh * ph)
    else:
        content_x = pad + 14.0
        content_y = pad + 14.0
        content_w = max(60.0, pw - 28.0)
        content_h = max(40.0, ph - 28.0 - footer_h)

    if tpl.split_graph and graph_dataset is not None:
        left_w = content_w * 0.455
        gap = 12.0
        right_w = max(80.0, content_w - left_w - gap)
        _draw_wordchart_blocks_into_rect(
            cr,
            content_x,
            content_y,
            left_w,
            content_h,
            doc,
            pal,
            font_scale=fs * 0.92,
            show_guides=show_guides,
            active_index=active_index,
            hit_regions=regions,
        )
        # Embed live 10-Type Graph Gallery chart on right half!
        gx = content_x + left_w + gap
        gy = content_y
        cr.save()
        cr.translate(gx, gy)
        cr.rectangle(0.0, 0.0, right_w, content_h)
        cr.clip()
        merged_gopts = normalize_graph_prefs(
            {
                **dict(graph_opts or {}),
                "graph_type": doc.embedded_graph_type,
                "dataset": doc.embedded_graph_dataset,
                "palette_mode": palette_mode,
            }
        )
        render_graph_gallery(
            cr,
            right_w,
            content_h,
            graph_dataset,
            merged_gopts,
            theme=theme,
            app_look=app_look,
            font_scale=fs * 0.84,
        )
        cr.restore()
    else:
        _draw_wordchart_blocks_into_rect(
            cr,
            content_x,
            content_y,
            content_w,
            content_h,
            doc,
            pal,
            font_scale=fs,
            show_guides=show_guides,
            active_index=active_index,
            hit_regions=regions,
        )

    # Bottom provenance line
    cr.select_font_face("Monospace", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_NORMAL)
    cr.set_font_size(8.6 * fs)
    cr.set_source_rgba(*pal["muted"], 0.78)
    cr.move_to(content_x, pad + ph - 9.0)
    cr.show_text(_strip_markup(doc.sha384_footer)[:115])
    return regions


def render_handout_page(
    cr: cairo.Context,
    width: float,
    height: float,
    doc: WordchartDocument,
    *,
    palette_mode: str = "auto",
    theme: Mapping[str, Any] | None = None,
    app_look: str | None = None,
    font_scale: float = 1.0,
) -> None:
    """Render Chapter 8 Handout Sheet (Audience Plan, Speaker Notes, Full Table & SHA-384)."""
    pal = _resolve_wc_palette(palette_mode, theme=theme, app_look=app_look)
    w, h = max(240.0, float(width)), max(200.0, float(height))
    fs = max(0.75, min(1.30, float(font_scale)))
    cr.set_antialias(cairo.ANTIALIAS_BEST)

    cr.set_source_rgb(*pal["bg"])
    cr.rectangle(0.0, 0.0, w, h)
    cr.fill()

    pad = 14.0
    pw, ph = w - 2.0 * pad, h - 2.0 * pad
    cr.rectangle(pad, pad, pw, ph)
    cr.set_source_rgb(*pal["plate"])
    cr.fill_preserve()
    cr.set_source_rgba(*pal["frame"], 0.75)
    cr.set_line_width(1.2)
    cr.stroke()

    x0 = pad + 18.0
    y = pad + 26.0 * fs
    cw = pw - 36.0

    # Header
    cr.select_font_face("Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
    cr.set_font_size(14.5 * fs)
    cr.set_source_rgb(*pal["ink"])
    cr.move_to(x0, y)
    cr.show_text(f"HANDOUT & PROVENANCE REFERENCE  |  {doc.session_id}")
    y += 8.0 * fs
    cr.set_source_rgba(*pal["blue"], 0.75)
    cr.set_line_width(1.4)
    cr.move_to(x0, y)
    cr.line_to(x0 + cw, y)
    cr.stroke()
    y += 18.0 * fs

    # Two-column top band: Left = Audience & Purpose Plan; Right = Speaker Notes
    col_w = (cw - 20.0) * 0.5
    left_y = y
    right_y = y

    def _draw_kv(x: float, yy: float, k: str, v: str, max_chars: int = 58) -> float:
        cr.select_font_face("Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
        cr.set_font_size(9.5 * fs)
        cr.set_source_rgb(*pal["blue"])
        cr.move_to(x, yy)
        cr.show_text(k)
        cr.select_font_face("Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_NORMAL)
        cr.set_source_rgb(*pal["ink"])
        txt = _strip_markup(v)
        if len(txt) > max_chars:
            txt = txt[: max_chars - 2] + ".."
        cr.move_to(x + 76.0 * fs, yy)
        cr.show_text(txt)
        return yy + 15.0 * fs

    cr.select_font_face("Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
    cr.set_font_size(10.5 * fs)
    cr.set_source_rgb(*pal["ink"])
    cr.move_to(x0, left_y)
    cr.show_text("1. Audience & Purpose Plan (Chapter 8)")
    left_y += 16.0 * fs
    left_y = _draw_kv(x0, left_y, "Purpose:", doc.audience_plan.purpose)
    left_y = _draw_kv(x0, left_y, "Audience:", doc.audience_plan.audience)
    left_y = _draw_kv(x0, left_y, "Takeaway:", doc.audience_plan.takeaway)
    left_y = _draw_kv(x0, left_y, "Q&A / Refs:", doc.audience_plan.qa_plan)

    rx = x0 + col_w + 20.0
    cr.select_font_face("Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
    cr.set_font_size(10.5 * fs)
    cr.set_source_rgb(*pal["ink"])
    cr.move_to(rx, right_y)
    cr.show_text("2. Speaker Script & Talking Notes")
    right_y += 16.0 * fs
    cr.select_font_face("Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_NORMAL)
    cr.set_font_size(9.4 * fs)
    for note in doc.speaker_notes[:4]:
        cr.set_source_rgb(*pal["pink"])
        cr.move_to(rx, right_y)
        cr.show_text(">")
        cr.set_source_rgb(*pal["ink"])
        nt = _strip_markup(note)
        # Clean 2-line wrap on long Chapter 8 talking notes so zero prose gets clipped
        max_c = 66
        if len(nt) > max_c:
            cut = nt.rfind(" ", 0, max_c)
            if cut < 25:
                cut = max_c
            cr.move_to(rx + 12.0 * fs, right_y)
            cr.show_text(nt[:cut].strip())
            right_y += 12.0 * fs
            rest = nt[cut:].strip()
            if len(rest) > max_c:
                rest = rest[: max_c - 2] + ".."
            cr.move_to(rx + 12.0 * fs, right_y)
            cr.show_text(rest)
            right_y += 13.5 * fs
        else:
            cr.move_to(rx + 12.0 * fs, right_y)
            cr.show_text(nt)
            right_y += 15.0 * fs

    # Full Grounded Per-Model Reference Table
    y = max(left_y, right_y) + 12.0 * fs
    cr.select_font_face("Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
    cr.set_font_size(10.5 * fs)
    cr.set_source_rgb(*pal["ink"])
    cr.move_to(x0, y)
    cr.show_text(f"3. Full Grounded Telemetry Reference Table ({len(doc.full_model_rows)} Models)")
    y += 10.0 * fs

    cols = (
        ("Model", 0.00),
        ("Family", 0.36),
        ("Graded", 0.51),
        ("Accuracy", 0.61),
        ("Phi_4", 0.73),
        ("A_tau", 0.83),
        ("Flag", 0.91),
    )
    row_h = 18.0 * fs
    cr.set_source_rgb(*pal["header_bg"])
    cr.rectangle(x0, y, cw, row_h)
    cr.fill()
    cr.select_font_face("Monospace", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
    cr.set_font_size(8.8 * fs)
    cr.set_source_rgb(*pal["inv_ink"])
    for title, frac in cols:
        cr.move_to(x0 + cw * frac + 6.0, y + row_h * 0.68)
        cr.show_text(title)
    y += row_h

    max_rows_y = pad + ph - 40.0 * fs
    for i, r in enumerate(doc.full_model_rows):
        if y + row_h > max_rows_y:
            break
        bg = pal["band_bg"] if i % 2 == 0 else pal["band_alt_bg"]
        cr.set_source_rgb(*bg)
        cr.rectangle(x0, y, cw, row_h)
        cr.fill()
        cr.select_font_face("Monospace", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_NORMAL)
        cr.set_font_size(8.6 * fs)
        is_out = bool(r.get("is_outlier"))
        cr.set_source_rgb(*(pal["pink"] if is_out else pal["ink"]))
        vals = (
            shorten_model_label(str(r.get("arm") or ""), 28),
            str(r.get("family") or ""),
            str(int(r.get("graded") or 0)),
            f"{r['acc_pct']:.1f}%" if r.get("acc_pct") is not None else "n/a",
            f"{r['phi4']:.3f}" if r.get("phi4") is not None else "n/a",
            f"{r['a_tau']:.2f}" if r.get("a_tau") is not None else "n/a",
            "OUTLIER" if is_out else "OK",
        )
        for (_, frac), val in zip(cols, vals):
            cr.move_to(x0 + cw * frac + 6.0, y + row_h * 0.68)
            cr.show_text(val)
        y += row_h

    # Provenance & Constitutional Footer
    cr.select_font_face("Monospace", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_NORMAL)
    cr.set_font_size(8.2 * fs)
    cr.set_source_rgb(*pal["muted"])
    cr.move_to(x0, pad + ph - 16.0)
    cr.show_text(_strip_markup(doc.sha384_footer)[:115])


def hit_test_wordchart(x: float, y: float, regions: Sequence[Mapping[str, Any]]) -> dict[str, Any] | None:
    for reg in reversed(regions):
        rx, ry, rw, rh = reg["rect"]
        if rx <= x <= rx + rw and ry <= y <= ry + rh:
            return dict(reg)
    return None


def render_template_thumbnail_surface(
    template_id: str,
    *,
    width: int = 104,
    height: int = 64,
    scale: int = 2,
    litho: bool = False,
) -> cairo.ImageSurface:
    """Render a crisp miniature Cairo preview card for one Wordchart template."""
    w, h, sc = max(48, int(width)), max(32, int(height)), max(1, int(scale))
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, w * sc, h * sc)
    surf.set_device_scale(float(sc), float(sc))
    cr = cairo.Context(surf)
    cr.set_antialias(cairo.ANTIALIAS_BEST)

    pal = _resolve_wc_palette("litho_87" if litho else "optical")
    cr.set_source_rgb(*pal["plate"])
    cr.rectangle(0, 0, w, h)
    cr.fill()
    cr.set_source_rgba(*pal["frame"], 0.65)
    cr.set_line_width(1.0)
    cr.rectangle(1.5, 1.5, w - 3.0, h - 3.0)
    cr.stroke()

    if template_id == "executive_banded":
        cr.set_source_rgb(*pal["header_bg"])
        cr.rectangle(6, 6, w - 12, 10)
        cr.fill()
        cr.set_source_rgb(*pal["subtitle_bg"])
        cr.rectangle(6, 18, w - 12, 6)
        cr.fill()
        for i in range(3):
            yy = 27 + i * 8
            cr.set_source_rgb(*(pal["band_bg"] if i % 2 == 0 else pal["band_alt_bg"]))
            cr.rectangle(6, yy, w - 12, 6.5)
            cr.fill()
            cr.set_source_rgb(*pal["blue"])
            cr.rectangle(8, yy + 2, 3, 2.5)
            cr.fill()
            cr.set_source_rgba(*pal["ink"], 0.65)
            cr.rectangle(14, yy + 2.2, 26, 2)
            cr.rectangle(w * 0.54, yy + 2.2, 22, 2)
            cr.fill()
        cr.set_source_rgb(*pal["footer_bg"])
        cr.rectangle(6, h - 11, w - 12, 5.5)
        cr.fill()
    elif template_id == "clean_checklist":
        cr.set_source_rgb(*pal["ink"])
        cr.rectangle(w * 0.28, 8, w * 0.44, 4.5)
        cr.fill()
        cr.set_source_rgb(*pal["blue"])
        cr.rectangle(w * 0.22, 15, w * 0.56, 2.5)
        cr.fill()
        for i in range(4):
            yy = 24 + i * 8.5
            cr.set_source_rgb(*pal["ink"])
            cr.set_line_width(0.9)
            cr.rectangle(12, yy, 4.5, 4.5)
            cr.stroke()
            cr.set_source_rgba(*pal["ink"], 0.68)
            cr.rectangle(20, yy + 1.2, 26, 2.0)
            cr.rectangle(w * 0.56, yy + 1.2, 20, 2.0)
            cr.fill()
    elif template_id == "three_act_brief":
        cr.set_source_rgb(*pal["blue"])
        cr.rectangle(6, 6, w - 12, 8)
        cr.fill()
        for i in range(3):
            yy = 18 + i * 13
            cr.set_source_rgb(*pal["blue"])
            cr.rectangle(8, yy, 7, 3)
            cr.fill()
            cr.set_source_rgba(*pal["ink"], 0.80)
            cr.rectangle(18, yy, 54, 3)
            cr.fill()
            cr.set_source_rgba(*pal["pink"], 0.72)
            cr.rectangle(14, yy + 5.5, 42, 2)
            cr.fill()
    elif template_id == "scoreboard_2col":
        cr.set_source_rgb(*pal["header_bg"])
        cr.rectangle(6, 6, w - 12, 9)
        cr.fill()
        for i in range(4):
            yy = 18 + i * 9
            cr.set_source_rgb(*(pal["band_bg"] if i % 2 == 0 else pal["band_alt_bg"]))
            cr.rectangle(6, yy, w - 12, 7.5)
            cr.fill()
            cr.set_source_rgb(*(pal["pink"] if i == 2 else pal["blue"]))
            cr.rectangle(8, yy + 2.5, 3, 2.5)
            cr.fill()
            cr.set_source_rgba(*pal["ink"], 0.70)
            cr.rectangle(14, yy + 2.5, 30, 2.2)
            cr.rectangle(w - 28, yy + 2.5, 18, 2.2)
            cr.fill()
    elif template_id == "outline_3level":
        cr.set_source_rgb(*pal["blue"])
        cr.set_line_width(1.0)
        cr.rectangle(6, 6, w - 12, 8)
        cr.stroke()
        for idx, (ind, col) in enumerate(((8, pal["blue"]), (16, pal["ink"]), (24, pal["muted"]), (16, pal["ink"]), (8, pal["blue"]))):
            yy = 19 + idx * 8
            cr.set_source_rgb(*col)
            cr.rectangle(ind, yy, w - ind - 10, 2.8)
            cr.fill()
    elif template_id == "split_visual_graph":
        # Left Wordchart + Right Graph bars & line
        cr.set_source_rgb(*pal["header_bg"])
        cr.rectangle(6, 6, w * 0.42, 8)
        cr.fill()
        for i in range(4):
            yy = 18 + i * 9
            cr.set_source_rgb(*pal["band_bg"])
            cr.rectangle(6, yy, w * 0.42, 6.5)
            cr.fill()
        gx = w * 0.54
        for bi, bh in enumerate((18, 30, 22, 12)):
            cr.set_source_rgb(*(pal["pink"] if bi == 3 else pal["blue"]))
            cr.rectangle(gx + bi * 10, h - 12 - bh, 7, bh)
            cr.fill()
        cr.set_source_rgb(*pal["pink"])
        cr.set_line_width(1.3)
        cr.move_to(gx + 3, h - 28)
        cr.line_to(gx + 13, h - 42)
        cr.line_to(gx + 23, h - 34)
        cr.line_to(gx + 33, h - 38)
        cr.stroke()
    return surf


def export_wordchart_png(
    out_path: str | Path,
    doc: WordchartDocument,
    *,
    width: int = 1200,
    height: int = 675,
    scale: int = 2,
    palette_mode: str = "auto",
    theme: Mapping[str, Any] | None = None,
    app_look: str | None = None,
    graph_dataset: Mapping[str, Any] | None = None,
    graph_opts: Mapping[str, Any] | None = None,
) -> Path:
    """Export crisp 2x HiDPI Visual PNG plate."""
    p = Path(out_path).expanduser()
    p.parent.mkdir(parents=True, exist_ok=True)
    w, h, sc = max(320, int(width)), max(200, int(height)), max(1, int(scale))
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, w * sc, h * sc)
    surf.set_device_scale(float(sc), float(sc))
    cr = cairo.Context(surf)
    render_wordchart_plate(
        cr,
        float(w),
        float(h),
        doc,
        palette_mode=palette_mode,
        theme=theme,
        app_look=app_look,
        graph_dataset=graph_dataset,
        graph_opts=graph_opts,
    )
    surf.write_to_png(str(p))
    return p


def export_wordchart_pdf(
    out_path: str | Path,
    doc: WordchartDocument,
    *,
    palette_mode: str = "auto",
    theme: Mapping[str, Any] | None = None,
    app_look: str | None = None,
    graph_dataset: Mapping[str, Any] | None = None,
    graph_opts: Mapping[str, Any] | None = None,
) -> Path:
    """Export 2-page Vector PDF (Page 1 = Visual Slide, Page 2 = Chapter 8 Handout)."""
    p = Path(out_path).expanduser()
    p.parent.mkdir(parents=True, exist_ok=True)
    w_pt, h_pt = 792.0, 612.0  # Landscape US Letter (11 x 8.5 in)
    surf = cairo.PDFSurface(str(p), w_pt, h_pt)
    cr = cairo.Context(surf)
    # Page 1: Visual Plate
    render_wordchart_plate(
        cr,
        w_pt,
        h_pt,
        doc,
        palette_mode=palette_mode,
        theme=theme,
        app_look=app_look,
        font_scale=0.92,
        graph_dataset=graph_dataset,
        graph_opts=graph_opts,
    )
    surf.show_page()
    # Page 2: Chapter 8 Handout + Full Telemetry Table + SHA-384 Provenance
    render_handout_page(
        cr,
        w_pt,
        h_pt,
        doc,
        palette_mode=palette_mode,
        theme=theme,
        app_look=app_look,
        font_scale=0.92,
    )
    surf.show_page()
    surf.finish()
    return p


# ---------------------------------------------------------------------------
# Lazy-Imported GTK3 Dedicated Full-Panel Wordchart Studio View
# ---------------------------------------------------------------------------


class GemWordchartStudioView:
    """Full-panel interactive Chapter 7 & 8 Wordchart Studio for GEM Workbench."""

    def __init__(
        self,
        *,
        get_wordchart_prefs: Callable[[], dict[str, Any]],
        on_update_wordchart_prefs: Callable[[Mapping[str, Any]], dict[str, Any]],
        get_graph_prefs: Callable[[], dict[str, Any]],
        get_app_look: Callable[[], str],
        on_export_png: Callable[[WordchartDocument], Any] | None = None,
        on_export_pdf: Callable[[WordchartDocument], Any] | None = None,
        on_export_md: Callable[[WordchartDocument], Any] | None = None,
        on_open_in_decks: Callable[[str, str, str], None] | None = None,
    ) -> None:
        import gi

        gi.require_version("Gtk", "3.0")
        from gi.repository import Gdk, Gtk

        self._Gtk = Gtk
        self._Gdk = Gdk
        self._get_prefs = get_wordchart_prefs
        self._on_update_prefs = on_update_wordchart_prefs
        self._get_graph_prefs = get_graph_prefs
        self._get_app_look = get_app_look
        self._on_export_png = on_export_png
        self._on_export_pdf = on_export_pdf
        self._on_export_md = on_export_md
        self._on_open_in_decks = on_open_in_decks

        self._theme: dict[str, Any] = {}
        self._font_scale: float = 1.0
        self._events: list[dict[str, Any]] = []
        self._live_hud: LiveHudTracker | None = None
        self._session_id: str = ""
        self._user_templates: list[WordchartTemplateSpec] = load_user_templates()
        self._graph_dataset: dict[str, Any] = extract_graph_dataset([], None, "models_accuracy")
        self._doc: WordchartDocument = build_wordchart_from_telemetry([], None)
        self._active_block_idx: int = 0
        self._hit_regions: list[dict[str, Any]] = []
        self._suppress = False
        self._open_popovers: list[Any] = []
        self._align_btns: dict[str, Any] = {}

        self.widget = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)

        # ---- Row 1: Format Bar (Template Picker, Lens, Visual/Handout, Format, Exports) ----
        bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        bar.get_style_context().add_class("gem-wc-bar")

        self.template_btn = Gtk.Button(label="Banded Card ▾")
        self.template_btn.set_can_focus(False)
        self.template_btn.get_style_context().add_class("gem-wc-btn")
        self.template_btn.get_style_context().add_class("gem-wc-btn-active")
        self.template_btn.set_tooltip_text("Switch Wordchart Template (re-skins live content in 1 click)")
        self.template_btn.connect("clicked", lambda *_: self._open_template_popover())
        bar.pack_start(self.template_btn, False, False, 0)

        self.lens_combo = Gtk.ComboBoxText()
        for lspec in GEM_WORDCHART_LENSES:
            self.lens_combo.append(lspec.id, lspec.label)
        self.lens_combo.set_active_id("executive_highlights")
        self.lens_combo.set_tooltip_text("Auto-populate Wordchart from live GEM telemetry")
        self.lens_combo.connect("changed", self._on_lens_changed)
        bar.pack_start(self.lens_combo, False, False, 0)

        self.btn_visual = Gtk.ToggleButton(label="Visual")
        self.btn_handout = Gtk.ToggleButton(label="Handout")
        for b, mode in ((self.btn_visual, "visual"), (self.btn_handout, "handout")):
            b.set_can_focus(False)
            b.get_style_context().add_class("gem-wc-btn")
            b.connect("toggled", self._on_view_mode_toggled, mode)
            bar.pack_start(b, False, False, 0)

        self.format_btn = Gtk.Button(label="Format ▾")
        self.format_btn.set_can_focus(False)
        self.format_btn.get_style_context().add_class("gem-wc-btn")
        self.format_btn.set_tooltip_text("Palette, Guides, Spacing & Area Fills, Save Template")
        self.format_btn.connect("clicked", lambda *_: self._open_format_popover())
        bar.pack_start(self.format_btn, False, False, 0)

        # Right-aligned exports + editor toggle
        self.editor_toggle_btn = Gtk.ToggleButton(label="Editor")
        self.editor_toggle_btn.set_can_focus(False)
        self.editor_toggle_btn.get_style_context().add_class("gem-wc-btn")
        self.editor_toggle_btn.set_tooltip_text("Show or hide the right-side Block & Handout Editor")
        self.editor_toggle_btn.connect("toggled", self._on_editor_toggled)
        bar.pack_end(self.editor_toggle_btn, False, False, 0)

        self.export_pts_btn = Gtk.Button(label=".PTS")
        self.export_pts_btn.set_can_focus(False)
        self.export_pts_btn.get_style_context().add_class("gem-wc-btn")
        self.export_pts_btn.set_tooltip_text("Export authentic 1990 Presentation Team 2.0 .PTS VDI v400 slide via caustic.gem_formats")
        self.export_pts_btn.connect("clicked", lambda *_: self.export_pt2_slide())
        bar.pack_end(self.export_pts_btn, False, False, 0)

        self.export_md_btn = Gtk.Button(label="MD")
        self.export_pdf_btn = Gtk.Button(label="PDF")
        self.export_png_btn = Gtk.Button(label="PNG")
        for b, tip, cb in (
            (self.export_md_btn, "Export Chapter 8 Markdown Handout (.md)", lambda: self._on_export_md and self._on_export_md(self._doc)),
            (self.export_pdf_btn, "Export 2-Page Vector PDF (Visual P1 + Handout P2)", lambda: self._on_export_pdf and self._on_export_pdf(self._doc)),
            (self.export_png_btn, "Export 2x HiDPI Visual Slide PNG", lambda: self._on_export_png and self._on_export_png(self._doc)),
        ):
            b.set_can_focus(False)
            b.get_style_context().add_class("gem-wc-btn")
            b.set_tooltip_text(tip)
            b.connect("clicked", lambda _b, fn=cb: fn())
            bar.pack_end(b, False, False, 0)

        if self._on_open_in_decks is not None:
            self.decks_btn = Gtk.Button(label="-> Decks")
            self.decks_btn.set_can_focus(False)
            self.decks_btn.get_style_context().add_class("gem-wc-btn")
            self.decks_btn.set_tooltip_text("Append this Wordchart slide into Presentation Decks")
            self.decks_btn.connect(
                "clicked",
                lambda *_: self._on_open_in_decks(
                    self._doc.template_id,
                    self._doc.lens_id,
                    (self._doc.blocks[0].text if self._doc.blocks else "Brief"),
                ),
            )
            bar.pack_end(self.decks_btn, False, False, 0)

        self.widget.pack_start(bar, False, False, 0)

        # ---- Row 2: Chapter 7 Ruler & Line Settings Strip ----
        ruler = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=5)
        ruler.get_style_context().add_class("gem-wc-ruler")

        self.style_combo = Gtk.ComboBoxText()
        self.style_combo.set_tooltip_text("Paragraph Style of the selected block (edits apply to all blocks of this style)")
        self.style_combo.connect("changed", self._on_block_style_changed)
        ruler.pack_start(self.style_combo, False, False, 0)

        for aid, lbl in (("left", "L"), ("center", "C"), ("right", "R")):
            ab = Gtk.Button(label=lbl)
            ab.set_can_focus(False)
            ab.get_style_context().add_class("gem-wc-btn")
            ab.set_tooltip_text(f"Align {aid.title()}")
            ab.connect("clicked", lambda _b, al=aid: self._set_active_style_attr("line", align=al))
            ruler.pack_start(ab, False, False, 0)
            self._align_btns[aid] = ab

        self.btn_2col = Gtk.ToggleButton(label="2-Col")
        self.btn_2col.set_can_focus(False)
        self.btn_2col.get_style_context().add_class("gem-wc-btn")
        self.btn_2col.set_tooltip_text("Toggle Chapter 7 Column Break on this Paragraph Style")
        self.btn_2col.connect("toggled", self._on_2col_toggled)
        ruler.pack_start(self.btn_2col, False, False, 0)

        self.btn_dec = Gtk.ToggleButton(label=".0")
        self.btn_dec.set_can_focus(False)
        self.btn_dec.get_style_context().add_class("gem-wc-btn")
        self.btn_dec.set_tooltip_text("Toggle Decimal-Align Tab on Column 2 metrics")
        self.btn_dec.connect("toggled", self._on_decimal_toggled)
        ruler.pack_start(self.btn_dec, False, False, 0)

        self.outline_combo = Gtk.ComboBoxText()
        for oid, olbl in (("none", "Outline: Off"), ("roman", "I, II"), ("alpha", "A, B"), ("arabic", "1, 2"), ("lower", "a, b")):
            self.outline_combo.append(oid, olbl)
        self.outline_combo.set_active_id("none")
        self.outline_combo.set_tooltip_text("Hierarchical Outline numbering for this Paragraph Style")
        self.outline_combo.connect("changed", self._on_outline_changed)
        ruler.pack_start(self.outline_combo, False, False, 0)

        self.bullet_combo = Gtk.ComboBoxText()
        for bid, blbl in (
            ("none", "Bullet: Off"), ("check", "Check"), ("square_open", "Box"),
            ("square_solid", "Solid"), ("diamond", "Diamond"), ("arrow", "Arrow"), ("disc", "Disc"),
        ):
            self.bullet_combo.append(bid, blbl)
        self.bullet_combo.set_active_id("none")
        self.bullet_combo.set_tooltip_text("Vector Bullet glyph for this Paragraph Style")
        self.bullet_combo.connect("changed", self._on_bullet_changed)
        ruler.pack_start(self.bullet_combo, False, False, 0)

        self.style_attr_btn = Gtk.Button(label="Style ▾")
        self.style_attr_btn.set_can_focus(False)
        self.style_attr_btn.get_style_context().add_class("gem-wc-btn")
        self.style_attr_btn.set_tooltip_text("Spacing, Area Fill Pattern, Font Family & Size, New Style")
        self.style_attr_btn.connect("clicked", lambda *_: self._open_style_attrs_popover())
        ruler.pack_end(self.style_attr_btn, False, False, 0)

        self.widget.pack_start(ruler, False, False, 0)

        # ---- Main Split Body: Live Interactive Plate (Left) + Block/Handout Editor (Right) ----
        body = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)

        self.canvas = Gtk.DrawingArea()
        self.canvas.set_size_request(360, 260)
        self.canvas.add_events(
            Gdk.EventMask.BUTTON_PRESS_MASK
            | Gdk.EventMask.POINTER_MOTION_MASK
            | Gdk.EventMask.LEAVE_NOTIFY_MASK
        )
        self.canvas.connect("draw", self._on_draw)
        self.canvas.connect("button-press-event", self._on_click)
        self.canvas.connect("motion-notify-event", self._on_motion)
        self.canvas.connect("leave-notify-event", self._on_leave)
        body.pack_start(self.canvas, True, True, 0)

        # Collapsible Right Editor Drawer
        self.editor_scroll = Gtk.ScrolledWindow()
        self.editor_scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.editor_scroll.set_size_request(255, -1)
        ed = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        ed.get_style_context().add_class("gem-wc-editor")

        ed_hdr = Gtk.Label(label="SELECTED PARAGRAPH BLOCK", xalign=0)
        ed_hdr.get_style_context().add_class("gem-wc-sec-hdr")
        ed.pack_start(ed_hdr, False, False, 0)

        col1_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
        self.col1_entry = Gtk.Entry()
        self.col1_entry.set_placeholder_text("Column 1 / Primary paragraph text...")
        self.col1_entry.connect("changed", self._on_col1_edited)
        col1_row.pack_start(self.col1_entry, True, True, 0)
        btn_wc_chars = Gtk.Button(label="Chars...")
        btn_wc_chars.set_tooltip_text("Insert GEM Appendix A International / Symbol (128) / Wombats (129) glyph")
        def _open_wc_chars(_b: Any) -> None:
            from .gem_charset_picker import open_charset_picker_dialog
            def _ins(ch: str, _fid: int, _code: int) -> None:
                target = self.col2_entry if self.col2_entry.has_focus() else self.col1_entry
                pos = target.get_position()
                cur = target.get_text()
                target.set_text(cur[:pos] + ch + cur[pos:])
                target.set_position(pos + len(ch))
            open_charset_picker_dialog(self.widget.get_toplevel(), on_insert=_ins)
        btn_wc_chars.connect("clicked", _open_wc_chars)
        col1_row.pack_end(btn_wc_chars, False, False, 0)
        ed.pack_start(col1_row, False, False, 0)

        self.col2_entry = Gtk.Entry()
        self.col2_entry.set_placeholder_text("Column 2 / Metric value (when 2-Col active)")
        self.col2_entry.connect("changed", self._on_col2_edited)
        ed.pack_start(self.col2_entry, False, False, 0)

        # Inline Emphasis Chips
        emph_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
        for lbl, prefix, suffix, cls in (
            ("Bold", "**", "**", "gem-wc-btn"),
            ("Blue", "[blue:", "]", "gem-wc-btn-active"),
            ("Pink", "[pink:", "]", "gem-wc-btn-pink"),
        ):
            eb = Gtk.Button(label=lbl)
            eb.set_can_focus(False)
            eb.get_style_context().add_class("gem-wc-btn")
            if cls != "gem-wc-btn":
                eb.get_style_context().add_class(cls)
            eb.connect("clicked", lambda _b, p=prefix, s=suffix: self._wrap_col1_emphasis(p, s))
            emph_row.pack_start(eb, True, True, 0)
        ed.pack_start(emph_row, False, False, 0)

        # Paragraph Block CRUD (`Add Paragraph`, `Add Next Style`, `Delete`)
        crud_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
        for lbl, fn in (
            ("+ Para", self._add_same_style_block),
            ("+ Next", self._add_next_style_block),
            ("Del", self._delete_active_block),
        ):
            cb = Gtk.Button(label=lbl)
            cb.set_can_focus(False)
            cb.get_style_context().add_class("gem-wc-btn")
            cb.connect("clicked", lambda _b, f=fn: f())
            crud_row.pack_start(cb, True, True, 0)
        ed.pack_start(crud_row, False, False, 0)

        # Embedded Live Graph selector (used by `split_visual_graph` composite)
        g_hdr = Gtk.Label(label="COMPOSITE GRAPH (BRIEF + GRAPH)", xalign=0)
        g_hdr.get_style_context().add_class("gem-wc-sec-hdr")
        ed.pack_start(g_hdr, False, False, 0)
        self.embed_graph_combo = Gtk.ComboBoxText()
        for gs in GEM_GRAPH_TYPES:
            self.embed_graph_combo.append(gs.id, gs.label)
        self.embed_graph_combo.set_active_id("line_bar")
        self.embed_graph_combo.connect("changed", self._on_embed_graph_changed)
        ed.pack_start(self.embed_graph_combo, False, False, 0)

        # Chapter 8 Audience / Purpose & Speaker Notes
        ch8_hdr = Gtk.Label(label="HANDOUT PLAN & NOTES (CH. 8)", xalign=0)
        ch8_hdr.get_style_context().add_class("gem-wc-sec-hdr")
        ed.pack_start(ch8_hdr, False, False, 0)
        self.purpose_entry = Gtk.Entry()
        self.purpose_entry.set_placeholder_text("Presentation purpose...")
        self.purpose_entry.connect("changed", self._on_purpose_edited)
        ed.pack_start(self.purpose_entry, False, False, 0)

        self.audience_entry = Gtk.Entry()
        self.audience_entry.set_placeholder_text("Target audience...")
        self.audience_entry.connect("changed", self._on_audience_edited)
        ed.pack_start(self.audience_entry, False, False, 0)

        self.notes_view = Gtk.TextView()
        self.notes_view.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
        self.notes_view.set_size_request(-1, 88)
        self.notes_view.get_buffer().connect("changed", self._on_notes_edited)
        notes_frame = Gtk.Frame()
        notes_frame.add(self.notes_view)
        ed.pack_start(notes_frame, True, True, 0)

        self.editor_scroll.add(ed)
        body.pack_end(self.editor_scroll, False, False, 0)
        self.widget.pack_start(body, True, True, 0)

        # ---- Quiet Bottom Readout Bar ----
        self.readout_lbl = Gtk.Label(label="", xalign=0)
        self.readout_lbl.get_style_context().add_class("gem-wc-readout")
        self.widget.pack_end(self.readout_lbl, False, False, 0)

        self._sync_controls()

    def _current_opts(self) -> dict[str, Any]:
        return normalize_wordchart_prefs(self._get_prefs())

    def _update_opt(self, **kwargs: Any) -> dict[str, Any]:
        updated = self._on_update_prefs(dict(kwargs))
        self._sync_controls()
        self.canvas.queue_draw()
        return updated

    def current_document(self) -> WordchartDocument:
        return self._doc

    def current_graph_dataset(self) -> dict[str, Any]:
        return self._graph_dataset

    def set_theme(self, theme: Mapping[str, Any]) -> None:
        self._theme = dict(theme)
        self.canvas.queue_draw()

    def set_font_scale(self, scale: float) -> None:
        self._font_scale = max(0.8, min(1.35, float(scale)))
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
        force_rebuild: bool = True,
    ) -> None:
        self._events = list(events or [])
        self._live_hud = live_hud
        self._session_id = str(session_id or "")
        opts = self._current_opts()
        self._graph_dataset = extract_graph_dataset(
            self._events,
            self._live_hud,
            opts["embedded_graph_dataset"],
            session_id=self._session_id,
        )
        if force_rebuild:
            self._doc = build_wordchart_from_telemetry(
                self._events,
                self._live_hud,
                lens_id=opts["lens_id"],
                template_id=opts["template_id"],
                session_id=self._session_id,
                embedded_graph_type=opts["embedded_graph_type"],
                embedded_graph_dataset=opts["embedded_graph_dataset"],
                user_templates=self._user_templates,
            )
            self._active_block_idx = min(max(0, self._active_block_idx), max(0, len(self._doc.blocks) - 1))
        self._sync_controls()
        self.canvas.queue_draw()

    def open_with_graph(self, graph_type: str, dataset_id: str) -> None:
        """Jump straight into the `Brief + Graph` composite carrying the user's live chart."""
        self._on_update_prefs(
            {
                "template_id": "split_visual_graph",
                "embedded_graph_type": graph_type,
                "embedded_graph_dataset": dataset_id,
            }
        )
        self._doc.embedded_graph_type = graph_type
        self._doc.embedded_graph_dataset = dataset_id
        self._graph_dataset = extract_graph_dataset(
            self._events,
            self._live_hud,
            dataset_id,
            session_id=self._session_id,
        )
        switch_document_template(self._doc, "split_visual_graph", user_templates=self._user_templates)
        self._sync_controls()
        self.canvas.queue_draw()

    def _active_block(self) -> WordchartBlock | None:
        if 0 <= self._active_block_idx < len(self._doc.blocks):
            return self._doc.blocks[self._active_block_idx]
        return None

    def _active_style(self) -> WordchartParagraphStyle | None:
        blk = self._active_block()
        if blk is None:
            return None
        return self._doc.styles.get(blk.style_name)

    def _sync_controls(self) -> None:
        opts = self._current_opts()
        self._suppress = True
        try:
            tpl = resolve_template(self._doc.template_id, self._user_templates)
            self.template_btn.set_label(f"{tpl.short_label} ▾")
            self.lens_combo.set_active_id(opts["lens_id"])
            self.btn_visual.set_active(opts["view_mode"] == "visual")
            self.btn_handout.set_active(opts["view_mode"] == "handout")
            for b, active in ((self.btn_visual, opts["view_mode"] == "visual"), (self.btn_handout, opts["view_mode"] == "handout")):
                sc = b.get_style_context()
                if active:
                    sc.add_class("gem-wc-btn-active")
                else:
                    sc.remove_class("gem-wc-btn-active")

            self.editor_toggle_btn.set_active(bool(opts["show_editor"]))
            self.editor_scroll.set_visible(bool(opts["show_editor"]))
            self.embed_graph_combo.set_active_id(self._doc.embedded_graph_type)

            # Populate Paragraph Style combo
            self.style_combo.remove_all()
            for sname in self._doc.styles.keys():
                self.style_combo.append(sname, sname)

            blk = self._active_block()
            st = self._active_style()
            if blk is not None and st is not None:
                self.style_combo.set_active_id(blk.style_name)
                for aid, ab in self._align_btns.items():
                    sc = ab.get_style_context()
                    if st.line.align == aid:
                        sc.add_class("gem-wc-btn-active")
                    else:
                        sc.remove_class("gem-wc-btn-active")
                self.btn_2col.set_active(st.line.col_break_frac is not None)
                self.btn_dec.set_active(st.line.decimal_tab_frac is not None)
                self.outline_combo.set_active_id(st.outline.numbering)
                self.bullet_combo.set_active_id(st.bullet.glyph)
                self.col1_entry.set_text(blk.col1)
                self.col2_entry.set_text(blk.col2)
                self.col2_entry.set_sensitive(st.line.col_break_frac is not None)

            self.purpose_entry.set_text(self._doc.audience_plan.purpose)
            self.audience_entry.set_text(self._doc.audience_plan.audience)
            self.notes_view.get_buffer().set_text("\n".join(self._doc.speaker_notes))
            self.readout_lbl.set_text(self._default_readout())
        finally:
            self._suppress = False

    def _default_readout(self) -> str:
        opts = self._current_opts()
        tpl = resolve_template(self._doc.template_id, self._user_templates)
        blk = self._active_block()
        binfo = f"Block #{self._active_block_idx + 1} ({blk.style_name})" if blk else "No block"
        mode_lbl = "Visual Slide" if opts["view_mode"] == "visual" else "Chapter 8 Handout"
        return f"{tpl.label}  |  {mode_lbl}  |  {binfo}  |  {len(self._doc.blocks)} blocks  |  Click any block to edit"

    # ---- Signal Handlers ----

    def _on_lens_changed(self, combo: Any) -> None:
        if self._suppress:
            return
        lid = combo.get_active_id()
        if lid:
            self._on_update_prefs({"lens_id": lid})
            self.set_telemetry(self._events, self._live_hud, session_id=self._session_id, force_rebuild=True)

    def _on_view_mode_toggled(self, btn: Any, mode: str) -> None:
        if self._suppress or not btn.get_active():
            return
        self._update_opt(view_mode=mode)

    def export_pt2_slide(self, out_dir: Path | None = None) -> dict[str, Any]:
        from .gem_formats import export_wordchart_pts_and_gem

        dest = out_dir or (Path.home() / ".local" / "share" / "gem-exports" / "wordchart")
        return export_wordchart_pts_and_gem(self._doc, dest)

    def _on_editor_toggled(self, btn: Any) -> None:
        if self._suppress:
            return
        self._update_opt(show_editor=bool(btn.get_active()))

    def _on_block_style_changed(self, combo: Any) -> None:
        if self._suppress:
            return
        blk = self._active_block()
        sname = combo.get_active_id()
        if blk is not None and sname and sname in self._doc.styles:
            blk.style_name = sname
            self._sync_controls()
            self.canvas.queue_draw()

    def _set_active_style_attr(self, section: str, **kwargs: Any) -> None:
        st = self._active_style()
        if st is None:
            return
        target = getattr(st, section)
        for k, v in kwargs.items():
            setattr(target, k, v)
        self._sync_controls()
        self.canvas.queue_draw()

    def _on_2col_toggled(self, btn: Any) -> None:
        if self._suppress:
            return
        self._set_active_style_attr("line", col_break_frac=(0.48 if btn.get_active() else None))

    def _on_decimal_toggled(self, btn: Any) -> None:
        if self._suppress:
            return
        self._set_active_style_attr("line", decimal_tab_frac=(0.84 if btn.get_active() else None))

    def _on_outline_changed(self, combo: Any) -> None:
        if self._suppress:
            return
        val = combo.get_active_id()
        if val:
            self._set_active_style_attr("outline", numbering=val)

    def _on_bullet_changed(self, combo: Any) -> None:
        if self._suppress:
            return
        val = combo.get_active_id()
        if val:
            self._set_active_style_attr("bullet", glyph=val)

    def _on_col1_edited(self, entry: Any) -> None:
        if self._suppress:
            return
        blk = self._active_block()
        if blk is not None:
            blk.col1 = entry.get_text()
            self.canvas.queue_draw()

    def _on_col2_edited(self, entry: Any) -> None:
        if self._suppress:
            return
        blk = self._active_block()
        if blk is not None:
            blk.col2 = entry.get_text()
            self.canvas.queue_draw()

    def _wrap_col1_emphasis(self, prefix: str, suffix: str) -> None:
        blk = self._active_block()
        if blk is None:
            return
        bounds = self.col1_entry.get_selection_bounds()
        txt = self.col1_entry.get_text()
        if bounds:
            s, e = bounds
            updated = txt[:s] + prefix + txt[s:e] + suffix + txt[e:]
        else:
            updated = prefix + txt + suffix
        self.col1_entry.set_text(updated)

    def _add_same_style_block(self) -> None:
        blk = self._active_block()
        sname = blk.style_name if blk else next(iter(self._doc.styles.keys()))
        ins = min(len(self._doc.blocks), self._active_block_idx + 1)
        self._doc.blocks.insert(ins, WordchartBlock(sname, "New verified highlight", "Metric"))
        self._active_block_idx = ins
        self._sync_controls()
        self.canvas.queue_draw()

    def _add_next_style_block(self) -> None:
        blk = self._active_block()
        cur_name = blk.style_name if blk else next(iter(self._doc.styles.keys()))
        nxt = next_style_for_block(self._doc, cur_name)
        ins = min(len(self._doc.blocks), self._active_block_idx + 1)
        self._doc.blocks.insert(ins, WordchartBlock(nxt, f"New {nxt.title()} item", ""))
        self._active_block_idx = ins
        self._sync_controls()
        self.canvas.queue_draw()

    def _delete_active_block(self) -> None:
        if len(self._doc.blocks) <= 1:
            return
        if 0 <= self._active_block_idx < len(self._doc.blocks):
            self._doc.blocks.pop(self._active_block_idx)
            self._active_block_idx = min(self._active_block_idx, len(self._doc.blocks) - 1)
            self._sync_controls()
            self.canvas.queue_draw()

    def _on_embed_graph_changed(self, combo: Any) -> None:
        if self._suppress:
            return
        gid = combo.get_active_id()
        if gid:
            self._doc.embedded_graph_type = gid
            self._on_update_prefs({"embedded_graph_type": gid})
            self.canvas.queue_draw()

    def _on_purpose_edited(self, entry: Any) -> None:
        if not self._suppress:
            self._doc.audience_plan.purpose = entry.get_text()
            if self._current_opts()["view_mode"] == "handout":
                self.canvas.queue_draw()

    def _on_audience_edited(self, entry: Any) -> None:
        if not self._suppress:
            self._doc.audience_plan.audience = entry.get_text()
            if self._current_opts()["view_mode"] == "handout":
                self.canvas.queue_draw()

    def _on_notes_edited(self, buf: Any) -> None:
        if self._suppress:
            return
        txt = buf.get_text(buf.get_start_iter(), buf.get_end_iter(), False)
        self._doc.speaker_notes = [ln.strip() for ln in txt.splitlines() if ln.strip()]
        if self._current_opts()["view_mode"] == "handout":
            self.canvas.queue_draw()

    # ---- Popovers (Template Gallery, Format Options, Style Spacing/Area) ----

    def _open_template_popover(self) -> None:
        Gtk = self._Gtk
        opts = self._current_opts()
        pal = _resolve_wc_palette(opts["palette_mode"], theme=self._theme, app_look=self._get_app_look())
        pop = Gtk.Popover.new(self.template_btn)
        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        outer.set_border_width(12)

        hdr = Gtk.Label(label="Wordchart Templates (Hover to Live-Preview, Click to Apply)", xalign=0)
        hdr.get_style_context().add_class("gem-wc-tile-lbl")
        outer.pack_start(hdr, False, False, 0)

        preview_state = {"tid": self._doc.template_id}
        live_preview = Gtk.DrawingArea()
        live_preview.set_size_request(360, 140)

        def _draw_live_preview(_w: Any, cr: cairo.Context) -> bool:
            alloc = _w.get_allocation()
            tmp = WordchartDocument(
                session_id=self._doc.session_id,
                lens_id=self._doc.lens_id,
                template_id=self._doc.template_id,
                styles={k: v.clone() for k, v in self._doc.styles.items()},
                blocks=[WordchartBlock(style_name=b.style_name, text=b.text, col2_text=b.col2_text) for b in self._doc.blocks],
                audience_plan=self._doc.audience_plan,
                speaker_notes=list(self._doc.speaker_notes),
                full_model_rows=list(self._doc.full_model_rows),
                summary_kpis=dict(self._doc.summary_kpis),
                sha384_footer=self._doc.sha384_footer,
                embedded_graph_type=self._doc.embedded_graph_type,
                embedded_graph_dataset=self._doc.embedded_graph_dataset,
            )
            switch_document_template(tmp, preview_state["tid"], user_templates=self._user_templates)
            render_wordchart_plate(
                cr, float(alloc.width), float(alloc.height), tmp,
                palette_mode=opts["palette_mode"], theme=self._theme, app_look=self._get_app_look(),
                font_scale=0.68, graph_dataset=self._graph_dataset, graph_opts=self._get_graph_prefs(),
            )
            return True

        live_preview.connect("draw", _draw_live_preview)
        outer.pack_start(live_preview, False, False, 0)

        grid = Gtk.Grid()
        grid.set_row_spacing(6)
        grid.set_column_spacing(6)
        all_tpls = list(GEM_WORDCHART_TEMPLATES) + list(self._user_templates)
        for i, tpl in enumerate(all_tpls):
            btn = Gtk.Button()
            btn.set_relief(Gtk.ReliefStyle.NONE)
            btn.set_can_focus(False)
            btn.set_tooltip_text(tpl.description)
            sc = btn.get_style_context()
            sc.add_class("gem-wc-tile")
            if tpl.id == self._doc.template_id:
                sc.add_class("gem-wc-tile-active")
            vb = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
            vb.set_halign(Gtk.Align.CENTER)
            thumb = Gtk.Image.new_from_surface(
                render_template_thumbnail_surface(tpl.id if tpl.id in GEM_WORDCHART_TEMPLATE_BY_ID else "executive_banded", litho=bool(pal["is_litho"]))
            )
            lbl = Gtk.Label(label=tpl.short_label)
            lbl.get_style_context().add_class("gem-wc-tile-lbl")
            vb.pack_start(thumb, False, False, 0)
            vb.pack_start(lbl, False, False, 0)
            btn.add(vb)
            btn.connect("enter", lambda _b, tid=tpl.id: (preview_state.__setitem__("tid", tid), live_preview.queue_draw()))
            btn.connect("clicked", lambda _b, tid=tpl.id, p=pop: (p.popdown(), self._apply_template(tid)))
            r, c = divmod(i, 3)
            grid.attach(btn, c, r, 1, 1)

        outer.pack_start(grid, False, False, 0)
        outer.show_all()
        pop.add(outer)
        pop.connect("closed", lambda p: (self._open_popovers.remove(p) if p in self._open_popovers else None, p.destroy()))
        self._open_popovers.append(pop)
        pop.popup()

    def _apply_template(self, template_id: str) -> None:
        self._on_update_prefs({"template_id": template_id})
        switch_document_template(self._doc, template_id, user_templates=self._user_templates)
        self._sync_controls()
        self.canvas.queue_draw()

    def _open_format_popover(self) -> None:
        Gtk = self._Gtk
        opts = self._current_opts()
        pop = Gtk.Popover.new(self.format_btn)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        box.set_border_width(12)

        box.pack_start(Gtk.Label(label="Visual Palette", xalign=0), False, False, 0)
        hb = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
        for val, lbl in (("auto", "Follow App Look"), ("optical", "GEM Optical"), ("litho_87", "Litho Hatch '87")):
            b = Gtk.Button(label=lbl)
            b.set_can_focus(False)
            sc = b.get_style_context()
            sc.add_class("gem-wc-btn")
            if opts["palette_mode"] == val:
                sc.add_class("gem-wc-btn-active")
            b.connect("clicked", lambda _b, v=val, p=pop: (p.popdown(), self._update_opt(palette_mode=v)))
            hb.pack_start(b, False, False, 0)
        box.pack_start(hb, False, False, 0)

        chk_guides = Gtk.CheckButton(label="Show Paragraph Block & Column Guides")
        chk_guides.set_active(bool(opts["show_guides"]))
        chk_guides.connect("toggled", lambda c: self._update_opt(show_guides=bool(c.get_active())))
        box.pack_start(chk_guides, False, False, 0)

        save_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
        name_ent = Gtk.Entry()
        name_ent.set_placeholder_text("Custom template name...")
        save_btn = Gtk.Button(label="Save Template")
        save_btn.set_can_focus(False)
        save_btn.get_style_context().add_class("gem-wc-btn")
        save_btn.connect(
            "clicked",
            lambda _b, e=name_ent, p=pop: (
                save_user_template(e.get_text() or "custom_brief", self._doc),
                setattr(self, "_user_templates", load_user_templates()),
                p.popdown(),
            ),
        )
        save_row.pack_start(name_ent, True, True, 0)
        save_row.pack_start(save_btn, False, False, 0)
        box.pack_start(save_row, False, False, 0)

        box.show_all()
        pop.add(box)
        pop.connect("closed", lambda p: (self._open_popovers.remove(p) if p in self._open_popovers else None, p.destroy()))
        self._open_popovers.append(pop)
        pop.popup()

    def _open_style_attrs_popover(self) -> None:
        Gtk = self._Gtk
        st = self._active_style()
        if st is None:
            return
        pop = Gtk.Popover.new(self.style_attr_btn)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        box.set_border_width(12)

        box.pack_start(Gtk.Label(label=f"Style Attributes: {st.name}", xalign=0), False, False, 0)
        scope_lbl = Gtk.Label(label=describe_style_scope(self._doc, st.name), xalign=0)
        scope_lbl.get_style_context().add_class("gem-wc-sec-hdr")
        box.pack_start(scope_lbl, False, False, 0)

        # Font family + size
        fam_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
        for fam, lbl in (("sans", "Sans"), ("serif", "Serif"), ("mono", "Mono")):
            b = Gtk.Button(label=lbl)
            b.set_can_focus(False)
            sc = b.get_style_context()
            sc.add_class("gem-wc-btn")
            if st.text.family == fam:
                sc.add_class("gem-wc-btn-active")
            b.connect("clicked", lambda _b, f=fam, p=pop: (p.popdown(), self._set_active_style_attr("text", family=f)))
            fam_row.pack_start(b, True, True, 0)
        box.pack_start(fam_row, False, False, 0)

        # Area Fill Pattern
        box.pack_start(Gtk.Label(label="Area Box Fill Pattern", xalign=0), False, False, 0)
        pat_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
        for pat, lbl in (("none", "None"), ("solid", "Solid"), ("hrule", "Rule"), ("diag", "Hatch"), ("stipple", "Stipple")):
            b = Gtk.Button(label=lbl)
            b.set_can_focus(False)
            sc = b.get_style_context()
            sc.add_class("gem-wc-btn")
            if st.area.fill_pattern == pat:
                sc.add_class("gem-wc-btn-active")
            b.connect(
                "clicked",
                lambda _b, fp=pat, p=pop: (
                    p.popdown(),
                    self._set_active_style_attr("area", fill_pattern=fp, fill_role=("none" if fp == "none" else (st.area.fill_role if st.area.fill_role != "none" else "band"))),
                ),
            )
            pat_row.pack_start(b, False, False, 0)
        box.pack_start(pat_row, False, False, 0)

        # Spacing Padding / Gap steppers
        sp_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
        for lbl, delta in (("Tighter", -2.0), ("Airier", +2.0)):
            b = Gtk.Button(label=f"Spacing: {lbl}")
            b.set_can_focus(False)
            b.get_style_context().add_class("gem-wc-btn")
            b.connect(
                "clicked",
                lambda _b, d=delta: self._set_active_style_attr(
                    "spacing",
                    space_above_px=max(0.0, st.spacing.space_above_px + d),
                    space_below_px=max(0.0, st.spacing.space_below_px + d),
                    pad_y_px=max(2.0, st.spacing.pad_y_px + d * 0.5),
                ),
            )
            sp_row.pack_start(b, True, True, 0)
        box.pack_start(sp_row, False, False, 0)

        # Duplicate / New Style
        new_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
        ns_ent = Gtk.Entry()
        ns_ent.set_placeholder_text("New style name...")
        ns_btn = Gtk.Button(label="+ New Style")
        ns_btn.set_can_focus(False)
        ns_btn.get_style_context().add_class("gem-wc-btn")
        ns_btn.connect(
            "clicked",
            lambda _b, e=ns_ent, p=pop: (
                self._create_and_assign_style(e.get_text()),
                p.popdown(),
            ),
        )
        new_row.pack_start(ns_ent, True, True, 0)
        new_row.pack_start(ns_btn, False, False, 0)
        box.pack_start(new_row, False, False, 0)

        box.show_all()
        pop.add(box)
        pop.connect("closed", lambda p: (self._open_popovers.remove(p) if p in self._open_popovers else None, p.destroy()))
        self._open_popovers.append(pop)
        pop.popup()

    def _create_and_assign_style(self, name: str) -> None:
        blk = self._active_block()
        if blk is None:
            return
        created = create_new_style(self._doc, blk.style_name, name)
        blk.style_name = created.name
        self._sync_controls()
        self.canvas.queue_draw()

    # ---- Canvas Draw & Pointer Hit-Testing ----

    def _on_draw(self, widget: Any, cr: cairo.Context) -> bool:
        alloc = widget.get_allocation()
        w = max(1, int(alloc.width))
        h = max(1, int(alloc.height))
        opts = self._current_opts()
        app_look = self._get_app_look()
        gprefs = dict(self._get_graph_prefs() or {})
        doc_sig = (
            self._doc.session_id,
            self._doc.lens_id,
            self._doc.template_id,
            self._doc.embedded_graph_type,
            self._doc.embedded_graph_dataset,
            self._doc.sha384_footer,
            tuple((b.style_name, b.col1, b.col2, b.act_tag, b.highlight_role) for b in self._doc.blocks),
            tuple((k, repr(v)) for k, v in sorted(self._doc.styles.items())),
        )
        cache_key = (
            w,
            h,
            opts["view_mode"],
            opts["palette_mode"],
            bool(opts["show_guides"]),
            self._active_block_idx,
            doc_sig,
            id(self._graph_dataset),
            tuple(sorted((str(k), repr(v)) for k, v in gprefs.items())),
            tuple(sorted((str(k), repr(v)) for k, v in (self._theme or {}).items())),
            str(app_look),
            round(float(self._font_scale), 3),
        )
        if getattr(self, "_mfdb_cache_key", None) != cache_key or getattr(self, "_mfdb_surface", None) is None:
            surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, w, h)
            bcr = cairo.Context(surf)
            self._hit_regions.clear()
            if opts["view_mode"] == "handout":
                render_handout_page(
                    bcr,
                    float(w),
                    float(h),
                    self._doc,
                    palette_mode=opts["palette_mode"],
                    theme=self._theme,
                    app_look=app_look,
                    font_scale=self._font_scale,
                )
            else:
                render_wordchart_plate(
                    bcr,
                    float(w),
                    float(h),
                    self._doc,
                    palette_mode=opts["palette_mode"],
                    theme=self._theme,
                    app_look=app_look,
                    font_scale=self._font_scale,
                    show_guides=bool(opts["show_guides"]),
                    active_index=self._active_block_idx,
                    graph_dataset=self._graph_dataset,
                    graph_opts=gprefs,
                    hit_regions=self._hit_regions,
                )
            surf.flush()
            self._mfdb_surface = surf
            self._mfdb_cache_key = cache_key
            self._mfdb_renders = getattr(self, "_mfdb_renders", 0) + 1
        cr.set_source_surface(self._mfdb_surface, 0.0, 0.0)
        cr.paint()
        return False

    def _on_click(self, _widget: Any, ev: Any) -> bool:
        hit = hit_test_wordchart(float(ev.x), float(ev.y), self._hit_regions)
        if hit is not None:
            self._active_block_idx = int(hit["index"])
            self._sync_controls()
            self.canvas.queue_draw()
            return True
        return False

    def _on_motion(self, _widget: Any, ev: Any) -> bool:
        hit = hit_test_wordchart(float(ev.x), float(ev.y), self._hit_regions)
        if hit is not None:
            self.readout_lbl.set_text(f"{hit['title']}  |  {hit['detail']}")
        else:
            self.readout_lbl.set_text(self._default_readout())
        return False

    def _on_leave(self, _widget: Any, _ev: Any) -> bool:
        self.readout_lbl.set_text(self._default_readout())
        return False
