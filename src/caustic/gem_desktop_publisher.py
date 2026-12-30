"""Clean-Room GEM Desktop Publisher Studio (Pillar 14: 1989 Publishing Suite).

Provides a 100% headless-testable pure-Python + PyCairo multi-column desktop
publishing engine and theme-neutral GTK3 studio view:

  - StyleSheet (`.gemstyle.json` save/load) with 3 built-in presets:
      1. ``dri_brochure_3col``        - 3-column Digital Research brochure.
      2. ``dri_accordion_4panel``     - 4-panel landscape accordion mailer.
      3. ``nature_single_col_report`` - Single-column editorial report.
  - FigureFrame (embedded Graph/Draw/Scan boxes with text-wrap exclusion rects).
  - PublisherDocument supporting 1/2/3/4-column linked text flows, DCA/ASCII/
    Markdown import (`import_plain_text`), live GEM telemetry interpolation
    (`bind_telemetry`), deterministic PyCairo vector rendering
    (`render_page_surface`), and multi-page vector PDF export (`export_pdf`)
    returning a SHA-384 digest.
  - GemDesktopPublisherView: theme-neutral GTK3 studio (zero `background-color`
    and zero hardcoded surface hexes in CSS).

Constitutional Axiom:
  measurement != evidence != belief update != action
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
import datetime
import hashlib
import io
import json
import math
from pathlib import Path
import re
from typing import Any, Callable, Mapping, Sequence

import cairo

# ---------------------------------------------------------------------------
# Constitutional Flags & Theme-Neutral GTK3 CSS
# ---------------------------------------------------------------------------

CONSTITUTIONAL_FLAGS: dict[str, bool] = {
    "advisory_only": True,
    "clinical_action_authorized": False,
    "cure_claim": False,
    "wet_lab_validation_required": True,
    "sentience_claimed": False,
    "zoe_clone_claimed": False,
    "l5_agi_qualified": False,
}

# Strictly theme-neutral CSS: zero `background-color` and zero surface hexes.
DESKTOP_PUBLISHER_CSS: str = """
.gem-pub-bar {
    padding: 4px 8px;
    border-bottom: 1px solid alpha(@theme_fg_color, 0.14);
}
.gem-pub-subbar {
    padding: 4px 8px;
    border-bottom: 1px solid alpha(@theme_fg_color, 0.10);
    background: alpha(@theme_fg_color, 0.03);
}
.gem-pub-btn {
    padding: 3px 9px;
    border-radius: 6px;
    border: 1px solid alpha(@theme_fg_color, 0.16);
    background: alpha(@theme_fg_color, 0.04);
    background-image: none;
    box-shadow: none;
    font-size: 11px;
}
.gem-pub-btn:hover {
    background: alpha(@theme_fg_color, 0.11);
    border-color: alpha(@theme_fg_color, 0.30);
}
.gem-pub-btn-active {
    border-color: @theme_selected_bg_color;
    background: alpha(@theme_selected_bg_color, 0.22);
    font-weight: 700;
}
.gem-pub-inspector {
    padding: 8px 10px;
    border-left: 1px solid alpha(@theme_fg_color, 0.14);
}
.gem-pub-sec-hdr {
    font-size: 10px;
    font-weight: 700;
    opacity: 0.72;
}
.gem-pub-readout {
    padding: 4px 10px;
    border-top: 1px solid alpha(@theme_fg_color, 0.10);
    font-size: 11px;
    opacity: 0.85;
}
"""

VALID_FONT_FAMILIES: tuple[str, ...] = ("sans", "serif", "mono")
VALID_FIGURE_KINDS: tuple[str, ...] = ("graph", "draw", "scan", "diagram")
VALID_FIGURE_MODES: tuple[str, ...] = ("opaque", "transparent")
VALID_FIGURE_FITS: tuple[str, ...] = ("best_fit", "maintain")
VALID_PARAGRAPH_ALIGNS: tuple[str, ...] = ("left", "right", "center", "justify")
VALID_TAB_ALIGNS: tuple[str, ...] = ("L", "R", "C", "D")
VALID_LEADING_MODES: tuple[str, ...] = ("multiplier", "additive")
MAX_TAB_STOPS: int = 16


# ---------------------------------------------------------------------------
# GEM Desktop Publisher R2 Typographic Units, Tracking, Leading & Tab Math
# ---------------------------------------------------------------------------


def picas_points_to_pt(picas: float, pts: float = 0.0) -> float:
    """Convert `(picas, pts)` to typographic points (`12 * picas + pts`)."""
    return 12.0 * float(picas) + float(pts)


def pt_to_picas_points(pt: float) -> tuple[int, float]:
    """Convert points to `(picas, remaining_pts)` preserving sign cleanly."""
    val = float(pt)
    sign = -1 if val < 0.0 else 1
    mag = abs(val)
    picas = int(mag // 12.0)
    rem = mag - 12.0 * picas
    if sign < 0:
        return (-picas, -rem)
    return (picas, rem)


def inches_to_pt(inches: float) -> float:
    """Convert inches to PostScript/GEM typographic points (`72 * inches`)."""
    return 72.0 * float(inches)


def cm_to_pt(cm: float) -> float:
    """Convert centimeters to typographic points (`cm * 72 / 2.54`)."""
    return float(cm) * 72.0 / 2.54


def pitch_cpi_to_pt(cpi: float) -> float:
    """Convert Fontware monospace pitch (characters per inch) to point size (`120.0 / cpi`)."""
    c = float(cpi)
    if c <= 0.0:
        raise ValueError(f"Pitch (cpi) must be positive; got {cpi!r}")
    return 120.0 / c


def tracking_delta_pt(tracking_pct: float, font_size_pt: float) -> float:
    """GEM DTP R2 p. 5-11 percentage tracking delta: `(tracking_pct / 100.0) * font_size_pt`."""
    return (float(tracking_pct) / 100.0) * float(font_size_pt)


def compute_line_leading(
    font_size_pt: float,
    *,
    line_height: float = 1.38,
    line_space_pt: float = 0.0,
    leading_mode: str = "multiplier",
) -> float:
    """Compute baseline-to-baseline vertical step (GEM DTP R2 p. 5-19).

      - `additive`:   `font_size_pt + line_space_pt`
      - `multiplier`: `font_size_pt * line_height`
    """
    if leading_mode not in VALID_LEADING_MODES:
        raise ValueError(
            f"Invalid leading_mode {leading_mode!r}; expected one of {VALID_LEADING_MODES}"
        )
    sz = float(font_size_pt)
    if leading_mode == "additive":
        return max(1.0, sz + float(line_space_pt))
    return max(1.0, sz * float(line_height))


def compute_tab_x(origin_x: float, left_indent: float, tab_pos: float) -> float:
    """GEM DTP R2 p. 5-21 tab stop position relative to left indent: `origin_x + left_indent + tab_pos`."""
    return float(origin_x) + float(left_indent) + float(tab_pos)


def compute_figure_placement(
    frame_w: float,
    frame_h: float,
    img_w: float,
    img_h: float,
    *,
    fit: str = "best_fit",
    scale_pct: float = 100.0,
    pan_x: float = 0.0,
    pan_y: float = 0.0,
    align: tuple[float, float] = (0.0, 0.0),
) -> dict[str, Any]:
    """Compute exact GEM DTP R2 graphics frame scale and offset inside `(frame_w, frame_h)`.

      - `best_fit`: uniform aspect-preserving `s = min(W_f / W_i, H_f / H_i) * (scale_pct / 100)`
        centered inside the frame (`ox = (W_f - W_i * s) / 2`, `oy = (H_f - H_i * s) / 2`),
        with ZERO anisotropic stretching (`sx == sy == s`).
      - `maintain`: preserves physical image dimensions scaled by `scale_pct / 100.0`;
        centered when smaller than the frame and `align == (0.0, 0.0)`, otherwise aligned
        from top-left / frame alignment and clipped to frame bounds.
    """
    if fit not in VALID_FIGURE_FITS:
        raise ValueError(f"Invalid fit mode {fit!r}; expected one of {VALID_FIGURE_FITS}")
    wf = max(1.0, float(frame_w))
    hf = max(1.0, float(frame_h))
    wi = max(1.0, float(img_w))
    hi = max(1.0, float(img_h))
    u_scale = max(0.10, min(8.0, float(scale_pct) / 100.0))
    px = float(pan_x)
    py = float(pan_y)
    ax = max(0.0, min(1.0, float(align[0])))
    ay = max(0.0, min(1.0, float(align[1])))

    if fit == "best_fit":
        s = min(wf / wi, hf / hi) * u_scale
        drawn_w = wi * s
        drawn_h = hi * s
        ox = (wf - drawn_w) * 0.5 + px
        oy = (hf - drawn_h) * 0.5 + py
    else:
        s = u_scale
        drawn_w = wi * s
        drawn_h = hi * s
        if ax == 0.0 and ay == 0.0:
            if drawn_w < wf and drawn_h < hf:
                ox = (wf - drawn_w) * 0.5 + px
                oy = (hf - drawn_h) * 0.5 + py
            else:
                ox = px
                oy = py
        else:
            ox = (wf - drawn_w) * ax + px
            oy = (hf - drawn_h) * ay + py

    clipped = (
        ox < -1e-9
        or oy < -1e-9
        or (ox + drawn_w) > (wf + 1e-9)
        or (oy + drawn_h) > (hf + 1e-9)
    )
    return {
        "sx": s,
        "sy": s,
        "ox": ox,
        "oy": oy,
        "drawn_w": drawn_w,
        "drawn_h": drawn_h,
        "clipped": clipped,
    }

SUPPORTED_HYPHEN_LANGUAGES: tuple[str, ...] = (
    "English",
    "French",
    "German",
    "Italian",
    "Spanish",
    "Dutch",
    "Portuguese",
    "Swedish",
)

# Canonical GEM 16-color index palette for <C#> inline markup tags
GEM_INLINE_COLOR_PALETTE: dict[int, tuple[float, float, float]] = {
    0: (1.0, 1.0, 1.0),         # White
    1: (0.067, 0.067, 0.067),   # Black (default ink)
    2: (0.82, 0.14, 0.18),      # Red
    3: (0.10, 0.58, 0.24),      # Green
    4: (0.114, 0.306, 0.847),   # GEM Optical Blue
    5: (0.04, 0.58, 0.72),      # Cyan
    6: (0.76, 0.58, 0.04),      # Yellow/Ochre
    7: (0.925, 0.282, 0.600),   # GEM Optical Pink/Magenta
    8: (0.42, 0.45, 0.52),      # Neutral Gray
    9: (0.50, 0.10, 0.12),      # Dark Red
    10: (0.08, 0.38, 0.16),     # Dark Green
    11: (0.08, 0.16, 0.48),     # Navy Blue
    12: (0.06, 0.36, 0.44),     # Dark Cyan
    13: (0.48, 0.38, 0.06),     # Olive
    14: (0.46, 0.12, 0.44),     # Purple
    15: (0.70, 0.72, 0.76),     # Light Silver
}

# Classic typographic pair kerning values in percent of point size (% of pt)
DEFAULT_PAIR_KERNS: dict[str, float] = {
    "AV": -8.0,
    "VA": -8.0,
    "AW": -7.0,
    "WA": -7.0,
    "To": -6.5,
    "Ta": -6.0,
    "Te": -5.5,
    "Tr": -5.0,
    "LT": -6.0,
    "LV": -6.0,
    "Yo": -6.0,
    "Ya": -6.0,
    "PA": -5.5,
    "We": -4.5,
    "Wo": -4.5,
}

_CAIRO_FONT_MAP: dict[str, str] = {
    "sans": "Sans",
    "serif": "Serif",
    "mono": "Monospace",
}

_INLINE_FONT_INDEX_MAP: dict[int, str] = {
    0: "sans",
    1: "sans",
    2: "serif",
    3: "mono",
}

_TELEMETRY_TOKEN_RE = re.compile(r"\{\{\s*([A-Za-z0-9_.-]+)\s*\}\}")


def _sha384_bytes(payload: bytes) -> str:
    return hashlib.sha384(payload).hexdigest()


def _canonical_sha384(obj: Any) -> str:
    encoded = json.dumps(obj, sort_keys=True, separators=(",", ":"), default=str).encode("utf-8")
    return _sha384_bytes(encoded)


def _utc_now_iso() -> str:
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


# ---------------------------------------------------------------------------
# StyleSheet Data Model & 3 Built-In Presets
# ---------------------------------------------------------------------------


@dataclass
class StyleSheet:
    """Typographic and page-grid specification for GEM Desktop Publisher."""

    name: str = "DRI 3-Column Brochure"
    preset_id: str = "dri_brochure_3col"
    columns: int = 3
    font_family: str = "serif"
    heading_font_family: str = "sans"
    body_size_pt: float = 9.5
    heading_size_pt: float = 18.0
    line_height: float = 1.38
    rule_bar_thickness: float = 1.5
    drop_cap_span: int = 2
    kerning_offset: float = 0.0
    tracking_pct: float = 0.0
    line_space_pt: float = 0.0
    leading_mode: str = "multiplier"  # multiplier | additive
    column_gutter: float = 16.0
    margin_top: float = 48.0
    margin_bottom: float = 46.0
    margin_left: float = 42.0
    margin_right: float = 42.0
    page_width_pt: float = 612.0
    page_height_pt: float = 792.0
    fold_guides: bool = False
    pair_kerns: dict[str, float] = field(default_factory=dict)

    def __post_init__(self) -> None:
        self.columns = max(1, min(4, int(self.columns)))
        if self.font_family not in VALID_FONT_FAMILIES:
            self.font_family = "serif"
        if self.heading_font_family not in VALID_FONT_FAMILIES:
            self.heading_font_family = "sans"
        self.body_size_pt = max(6.0, min(28.0, float(self.body_size_pt)))
        self.heading_size_pt = max(10.0, min(48.0, float(self.heading_size_pt)))
        self.line_height = max(1.05, min(2.4, float(self.line_height)))
        self.rule_bar_thickness = max(0.0, min(12.0, float(self.rule_bar_thickness)))
        self.drop_cap_span = max(0, min(5, int(self.drop_cap_span)))
        self.kerning_offset = max(-2.0, min(8.0, float(self.kerning_offset)))
        self.tracking_pct = max(-50.0, min(100.0, float(self.tracking_pct)))
        self.line_space_pt = max(-12.0, min(72.0, float(self.line_space_pt)))
        if self.leading_mode not in VALID_LEADING_MODES:
            self.leading_mode = "multiplier"
        self.column_gutter = max(6.0, min(48.0, float(self.column_gutter)))
        self.page_width_pt = max(240.0, float(self.page_width_pt))
        self.page_height_pt = max(240.0, float(self.page_height_pt))
        self.pair_kerns = {
            str(k): max(-40.0, min(40.0, float(v)))
            for k, v in dict(self.pair_kerns or {}).items()
            if len(str(k)) == 2
        }

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> StyleSheet:
        allowed = {f.name for f in cls.__dataclass_fields__.values()}
        filtered = {k: v for k, v in data.items() if k in allowed}
        return cls(**filtered)

    def save(self, path: str | Path) -> dict[str, Any]:
        return save_style_sheet(self, path)

    @classmethod
    def load(cls, path: str | Path) -> StyleSheet:
        return load_style_sheet(path)


STYLE_PRESETS: dict[str, StyleSheet] = {
    "dri_brochure_3col": StyleSheet(
        name="DRI 3-Column Brochure",
        preset_id="dri_brochure_3col",
        columns=3,
        font_family="serif",
        heading_font_family="sans",
        body_size_pt=9.5,
        heading_size_pt=19.0,
        line_height=1.38,
        rule_bar_thickness=2.0,
        drop_cap_span=2,
        kerning_offset=0.1,
        column_gutter=16.0,
        margin_top=46.0,
        margin_bottom=44.0,
        margin_left=40.0,
        margin_right=40.0,
        page_width_pt=612.0,
        page_height_pt=792.0,
        fold_guides=False,
    ),
    "dri_accordion_4panel": StyleSheet(
        name="DRI 4-Panel Accordion",
        preset_id="dri_accordion_4panel",
        columns=4,
        font_family="sans",
        heading_font_family="sans",
        body_size_pt=8.5,
        heading_size_pt=15.0,
        line_height=1.32,
        rule_bar_thickness=1.25,
        drop_cap_span=2,
        kerning_offset=0.0,
        column_gutter=18.0,
        margin_top=42.0,
        margin_bottom=40.0,
        margin_left=32.0,
        margin_right=32.0,
        page_width_pt=792.0,
        page_height_pt=612.0,
        fold_guides=True,
    ),
    "nature_single_col_report": StyleSheet(
        name="Nature Single-Column Report",
        preset_id="nature_single_col_report",
        columns=1,
        font_family="serif",
        heading_font_family="sans",
        body_size_pt=10.5,
        heading_size_pt=21.0,
        line_height=1.618,
        rule_bar_thickness=1.0,
        drop_cap_span=0,
        kerning_offset=0.0,
        column_gutter=18.0,
        margin_top=56.0,
        margin_bottom=54.0,
        margin_left=68.0,
        margin_right=68.0,
        page_width_pt=612.0,
        page_height_pt=792.0,
        fold_guides=False,
    ),
}


def get_style_preset(preset_id: str) -> StyleSheet:
    """Return a fresh copy of one of the 3 built-in StyleSheet presets."""
    if preset_id not in STYLE_PRESETS:
        raise KeyError(
            f"Unknown style preset {preset_id!r}; expected one of {tuple(STYLE_PRESETS.keys())}"
        )
    return StyleSheet.from_dict(STYLE_PRESETS[preset_id].to_dict())


def save_style_sheet(style: StyleSheet, path: str | Path) -> dict[str, Any]:
    """Serialize a StyleSheet to `.gemstyle.json` with SHA-384 provenance."""
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    style_dict = style.to_dict()
    envelope = {
        "schema": "gem.desktop_publisher.style.v1",
        "saved_utc": _utc_now_iso(),
        "style": style_dict,
        "constitutional_flags": dict(CONSTITUTIONAL_FLAGS),
        "style_sha384": _canonical_sha384(style_dict),
    }
    raw = (json.dumps(envelope, indent=2, sort_keys=True) + "\n").encode("utf-8")
    out.write_bytes(raw)
    return {
        "path": str(out),
        "sha384": _sha384_bytes(raw),
        "style_sha384": envelope["style_sha384"],
        "constitutional_flags": dict(CONSTITUTIONAL_FLAGS),
    }


def load_style_sheet(path: str | Path) -> StyleSheet:
    """Load a StyleSheet from a `.gemstyle.json` file."""
    raw = Path(path).read_text(encoding="utf-8")
    parsed = json.loads(raw)
    style_data = parsed.get("style", parsed) if isinstance(parsed, dict) else {}
    return StyleSheet.from_dict(style_data)


# ---------------------------------------------------------------------------
# GEM Desktop Publisher R2: Multi-Paragraph .STL Styles, Inline Spans,
# Linked TextFrames, Master Pages, & 8-Language Hyphenation
# ---------------------------------------------------------------------------


def _norm_tab_align(raw: str) -> str:
    tok = str(raw or "L").strip().upper()
    if tok in ("D", "DEC", "DECIMAL"):
        return "D"
    if tok in ("R", "RIGHT"):
        return "R"
    if tok in ("C", "CTR", "CENTER"):
        return "C"
    return "L"


@dataclass
class TabStop:
    """Single paragraph tab stop (L/R/C/Decimal with custom decimal character)."""

    position_pt: float
    align: str = "L"  # L | R | C | D (Decimal)
    decimal_char: str = "."

    def __post_init__(self) -> None:
        self.position_pt = max(0.0, float(self.position_pt))
        self.align = _norm_tab_align(self.align)
        self.decimal_char = (str(self.decimal_char or ".")[:1]) or "."

    def to_dict(self) -> dict[str, Any]:
        return {
            "position_pt": self.position_pt,
            "align": self.align,
            "decimal_char": self.decimal_char,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> TabStop:
        return cls(
            position_pt=float(data.get("position_pt", 0.0)),
            align=str(data.get("align", "L")),
            decimal_char=str(data.get("decimal_char", ".")),
        )


@dataclass
class ParagraphStyle:
    """Hierarchical `.STL` paragraph style with parent inheritance and <=16 tab stops."""

    name: str
    parent_style: str = ""
    font_family: str | None = None
    size_pt: float | None = None
    bold: bool | None = None
    italic: bool | None = None
    align: str | None = None  # left | right | center | justify
    space_above: float | None = None
    space_below: float | None = None
    text_grid_lock: bool | None = None
    left_indent: float | None = None
    tracking_pct: float | None = None
    line_space_pt: float | None = None
    leading_mode: str | None = None
    tab_stops: list[TabStop] = field(default_factory=list)

    def __post_init__(self) -> None:
        self.name = str(self.name).strip()
        self.parent_style = str(self.parent_style or "").strip()
        if self.font_family is not None and self.font_family not in VALID_FONT_FAMILIES:
            self.font_family = "serif"
        if self.size_pt is not None:
            self.size_pt = max(5.0, min(72.0, float(self.size_pt)))
        if self.align is not None and self.align not in VALID_PARAGRAPH_ALIGNS:
            self.align = "left"
        if self.space_above is not None:
            self.space_above = max(0.0, float(self.space_above))
        if self.space_below is not None:
            self.space_below = max(0.0, float(self.space_below))
        if self.left_indent is not None:
            self.left_indent = max(0.0, float(self.left_indent))
        if self.tracking_pct is not None:
            self.tracking_pct = max(-50.0, min(100.0, float(self.tracking_pct)))
        if self.line_space_pt is not None:
            self.line_space_pt = max(-12.0, min(72.0, float(self.line_space_pt)))
        if self.leading_mode is not None and self.leading_mode not in VALID_LEADING_MODES:
            self.leading_mode = "multiplier"
        if len(self.tab_stops) > MAX_TAB_STOPS:
            raise ValueError(f"ParagraphStyle supports at most {MAX_TAB_STOPS} tab stops; got {len(self.tab_stops)}")
        norm_tabs = [t if isinstance(t, TabStop) else TabStop.from_dict(t) for t in self.tab_stops]
        norm_tabs.sort(key=lambda t: t.position_pt)
        self.tab_stops = norm_tabs

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "parent_style": self.parent_style,
            "font_family": self.font_family,
            "size_pt": self.size_pt,
            "bold": self.bold,
            "italic": self.italic,
            "align": self.align,
            "space_above": self.space_above,
            "space_below": self.space_below,
            "text_grid_lock": self.text_grid_lock,
            "left_indent": self.left_indent,
            "tracking_pct": self.tracking_pct,
            "line_space_pt": self.line_space_pt,
            "leading_mode": self.leading_mode,
            "tab_stops": [t.to_dict() for t in self.tab_stops],
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> ParagraphStyle:
        tabs = [TabStop.from_dict(t) for t in data.get("tab_stops", []) if isinstance(t, Mapping)]
        return cls(
            name=str(data.get("name", "BODY")),
            parent_style=str(data.get("parent_style", "")),
            font_family=data.get("font_family"),
            size_pt=float(data["size_pt"]) if data.get("size_pt") is not None else None,
            bold=bool(data["bold"]) if data.get("bold") is not None else None,
            italic=bool(data["italic"]) if data.get("italic") is not None else None,
            align=data.get("align"),
            space_above=float(data["space_above"]) if data.get("space_above") is not None else None,
            space_below=float(data["space_below"]) if data.get("space_below") is not None else None,
            text_grid_lock=bool(data["text_grid_lock"]) if data.get("text_grid_lock") is not None else None,
            left_indent=float(data["left_indent"]) if data.get("left_indent") is not None else None,
            tracking_pct=float(data["tracking_pct"]) if data.get("tracking_pct") is not None else None,
            line_space_pt=float(data["line_space_pt"]) if data.get("line_space_pt") is not None else None,
            leading_mode=data.get("leading_mode"),
            tab_stops=tabs,
        )


def resolve_paragraph_style(
    styles: Mapping[str, ParagraphStyle],
    name: str,
    base_sheet: StyleSheet,
) -> dict[str, Any]:
    """Resolve a ParagraphStyle walking its `parent_style` inheritance chain safely."""
    chain: list[ParagraphStyle] = []
    seen: set[str] = set()
    cur_name = str(name or "").strip()
    while cur_name and cur_name in styles and cur_name not in seen:
        seen.add(cur_name)
        ps = styles[cur_name]
        chain.append(ps)
        cur_name = ps.parent_style

    resolved: dict[str, Any] = {
        "name": name,
        "font_family": base_sheet.font_family,
        "size_pt": base_sheet.body_size_pt,
        "bold": False,
        "italic": False,
        "align": "left",
        "space_above": 0.0,
        "space_below": base_sheet.body_size_pt * 0.55,
        "text_grid_lock": False,
        "left_indent": 0.0,
        "tracking_pct": base_sheet.tracking_pct,
        "line_space_pt": base_sheet.line_space_pt,
        "leading_mode": base_sheet.leading_mode,
        "tab_stops": [],
    }
    for ps in reversed(chain):
        if ps.font_family is not None:
            resolved["font_family"] = ps.font_family
        if ps.size_pt is not None:
            resolved["size_pt"] = ps.size_pt
        if ps.bold is not None:
            resolved["bold"] = ps.bold
        if ps.italic is not None:
            resolved["italic"] = ps.italic
        if ps.align is not None:
            resolved["align"] = ps.align
        if ps.space_above is not None:
            resolved["space_above"] = ps.space_above
        if ps.space_below is not None:
            resolved["space_below"] = ps.space_below
        if ps.text_grid_lock is not None:
            resolved["text_grid_lock"] = ps.text_grid_lock
        if ps.left_indent is not None:
            resolved["left_indent"] = ps.left_indent
        if ps.tracking_pct is not None:
            resolved["tracking_pct"] = ps.tracking_pct
        if ps.line_space_pt is not None:
            resolved["line_space_pt"] = ps.line_space_pt
        if ps.leading_mode is not None:
            resolved["leading_mode"] = ps.leading_mode
        if ps.tab_stops:
            resolved["tab_stops"] = list(ps.tab_stops)
    return resolved


def save_stl_dictionary(
    styles: Mapping[str, ParagraphStyle],
    path: str | Path,
) -> dict[str, Any]:
    """Save a multi-paragraph `.STL` style sheet dictionary with SHA-384 provenance."""
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "schema": "gem.desktop_publisher.stl.v2",
        "saved_utc": _utc_now_iso(),
        "styles": {k: v.to_dict() for k, v in styles.items()},
        "constitutional_flags": dict(CONSTITUTIONAL_FLAGS),
    }
    raw = (json.dumps(payload, indent=2, sort_keys=True) + "\n").encode("utf-8")
    out.write_bytes(raw)
    return {
        "path": str(out),
        "format": "stl",
        "style_count": len(styles),
        "bytes": len(raw),
        "sha384": _sha384_bytes(raw),
        "constitutional_flags": dict(CONSTITUTIONAL_FLAGS),
    }


def load_stl_dictionary(path: str | Path) -> dict[str, ParagraphStyle]:
    """Load a `.STL` paragraph style dictionary saved by `save_stl_dictionary`."""
    parsed = json.loads(Path(path).read_text(encoding="utf-8"))
    raw_styles = parsed.get("styles", parsed) if isinstance(parsed, Mapping) else {}
    return {
        str(k): ParagraphStyle.from_dict(v)
        for k, v in raw_styles.items()
        if isinstance(v, Mapping)
    }


@dataclass
class InlineSpan:
    """Single styled text run parsed from GEM Desktop Publisher R2 inline tags."""

    text: str
    font_family: str = "serif"
    size_pt: float = 9.5
    bold: bool = False
    italic: bool = False
    underline: bool = False
    color_rgb: tuple[float, float, float] = (0.10, 0.11, 0.13)


_INLINE_TAG_RE = re.compile(r"<(/?[BIUN]|S[0-9]+(?:\.[0-9]+)?|C[0-9]+|F[0-9]+)>", re.IGNORECASE)
_STYLE_TAG_LINE_RE = re.compile(r"^@([A-Za-z0-9_.\- ]+?)\s*=\s*(.*)$")


def parse_inline_spans(
    text: str,
    *,
    base_family: str = "serif",
    base_size: float = 9.5,
    base_bold: bool = False,
    base_italic: bool = False,
    base_color: tuple[float, float, float] = (0.10, 0.11, 0.13),
) -> list[InlineSpan]:
    """Parse GEM R2 inline markup (`<B>`, `<I>`, `<U>`, `<N>`, `<S#>`, `<C#>`, `<F#>`) into spans."""
    spans: list[InlineSpan] = []
    fam = base_family
    sz = float(base_size)
    bold = bool(base_bold)
    italic = bool(base_italic)
    underline = False
    col = base_color

    pos = 0
    for m in _INLINE_TAG_RE.finditer(text):
        if m.start() > pos:
            chunk = text[pos : m.start()]
            if chunk:
                spans.append(
                    InlineSpan(
                        text=chunk,
                        font_family=fam,
                        size_pt=sz,
                        bold=bold,
                        italic=italic,
                        underline=underline,
                        color_rgb=col,
                    )
                )
        tag = m.group(1).upper()
        if tag == "B":
            bold = True
        elif tag == "/B":
            bold = base_bold
        elif tag == "I":
            italic = True
        elif tag == "/I":
            italic = base_italic
        elif tag == "U":
            underline = True
        elif tag == "/U":
            underline = False
        elif tag == "N":
            fam = base_family
            sz = float(base_size)
            bold = bool(base_bold)
            italic = bool(base_italic)
            underline = False
            col = base_color
        elif tag.startswith("S"):
            sz = max(5.0, min(72.0, float(tag[1:])))
        elif tag.startswith("C"):
            cidx = int(tag[1:]) % 16
            col = GEM_INLINE_COLOR_PALETTE.get(cidx, base_color)
        elif tag.startswith("F"):
            fidx = int(tag[1:])
            fam = _INLINE_FONT_INDEX_MAP.get(fidx, base_family)
        pos = m.end()

    if pos < len(text):
        tail = text[pos:]
        if tail:
            spans.append(
                InlineSpan(
                    text=tail,
                    font_family=fam,
                    size_pt=sz,
                    bold=bold,
                    italic=italic,
                    underline=underline,
                    color_rgb=col,
                )
            )
    return spans


def strip_inline_markup(text: str) -> str:
    """Return plain readable text with GEM R2 inline tags removed."""
    return _INLINE_TAG_RE.sub("", text)


def parse_tagged_paragraphs(body_text: str) -> list[dict[str, str]]:
    """Parse `@STYLENAME = text`, `## heading`, `[[PAGE_BREAK]]`, and plain paragraphs."""
    blocks: list[dict[str, str]] = []
    acc: list[str] = []
    cur_style = ""

    def _flush() -> None:
        nonlocal cur_style
        if acc:
            blocks.append(
                {
                    "kind": "styled" if cur_style else "body",
                    "style_name": cur_style,
                    "text": " ".join(acc).strip(),
                }
            )
            acc.clear()
            cur_style = ""

    for raw_line in body_text.splitlines():
        s = raw_line.strip()
        if not s:
            _flush()
            continue
        if s == "[[PAGE_BREAK]]":
            _flush()
            blocks.append({"kind": "page_break", "style_name": "", "text": ""})
            continue
        m_tag = _STYLE_TAG_LINE_RE.match(s)
        if m_tag:
            _flush()
            cur_style = m_tag.group(1).strip()
            rest = m_tag.group(2).strip()
            if rest:
                acc.append(rest)
            continue
        if s.startswith("## "):
            _flush()
            blocks.append({"kind": "heading", "style_name": "", "text": s[3:].strip()})
            continue
        if s.startswith("# "):
            _flush()
            blocks.append({"kind": "heading", "style_name": "", "text": s[2:].strip()})
            continue
        acc.append(s)
    _flush()
    return blocks


@dataclass
class TextFrame:
    """Linked multi-rectangle story flow frame across pages (GEM DTP R2)."""

    frame_id: str
    page_idx: int = 0
    x: float = 42.0
    y: float = 120.0
    w: float = 240.0
    h: float = 560.0
    next_frame_id: str = ""
    story_id: str = "main"

    def __post_init__(self) -> None:
        self.page_idx = max(0, int(self.page_idx))
        self.w = max(48.0, float(self.w))
        self.h = max(24.0, float(self.h))

    def to_dict(self) -> dict[str, Any]:
        return {
            "frame_id": self.frame_id,
            "page_idx": self.page_idx,
            "x": self.x,
            "y": self.y,
            "w": self.w,
            "h": self.h,
            "next_frame_id": self.next_frame_id,
            "story_id": self.story_id,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> TextFrame:
        return cls(
            frame_id=str(data.get("frame_id", "tf_0")),
            page_idx=int(data.get("page_idx", 0)),
            x=float(data.get("x", 42.0)),
            y=float(data.get("y", 120.0)),
            w=float(data.get("w", 240.0)),
            h=float(data.get("h", 560.0)),
            next_frame_id=str(data.get("next_frame_id", "")),
            story_id=str(data.get("story_id", "main")),
        )


@dataclass
class MasterPageSpec:
    """Alternating odd/even master page headers and footers with dynamic field codes."""

    first_header: str = ""
    odd_header: str = ""
    even_header: str = ""
    odd_footer: str = ""
    even_footer: str = ""
    page_number_offset: int = 0
    section_prefix: str = ""
    reference_datetime: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "first_header": self.first_header,
            "odd_header": self.odd_header,
            "even_header": self.even_header,
            "odd_footer": self.odd_footer,
            "even_footer": self.even_footer,
            "page_number_offset": self.page_number_offset,
            "section_prefix": self.section_prefix,
            "reference_datetime": self.reference_datetime,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> MasterPageSpec:
        return cls(
            first_header=str(data.get("first_header", "")),
            odd_header=str(data.get("odd_header", "")),
            even_header=str(data.get("even_header", "")),
            odd_footer=str(data.get("odd_footer", "")),
            even_footer=str(data.get("even_footer", "")),
            page_number_offset=int(data.get("page_number_offset", 0)),
            section_prefix=str(data.get("section_prefix", "")),
            reference_datetime=str(data.get("reference_datetime", "")),
        )


_MONTH_NAMES: tuple[str, ...] = (
    "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
)


def evaluate_master_fields(
    template: str,
    *,
    page_num: int,
    last_page: int,
    section_prefix: str = "",
    dt: datetime.datetime | None = None,
) -> str:
    """Evaluate `<$page>`, `<$lastpage>`, `<$dateFUSA>`, `<$dateLEUR>`, and `<$time24>`."""
    if not template:
        return ""
    now = dt if dt is not None else datetime.datetime.now(datetime.timezone.utc)
    month_name = _MONTH_NAMES[max(0, min(11, now.month - 1))]
    date_fusa = f"{month_name} {now.day}, {now.year}"
    date_leur = f"{now.day} {month_name} {now.year}"
    time24 = f"{now.hour:02d}:{now.minute:02d}"
    pref = str(section_prefix or "")
    replacements = {
        "<$page>": f"{pref}{int(page_num)}",
        "<$lastpage>": f"{pref}{int(last_page)}",
        "<$dateFUSA>": date_fusa,
        "<$dateLEUR>": date_leur,
        "<$time24>": time24,
    }
    out = str(template)
    for k, v in replacements.items():
        out = out.replace(k, v)
    return out


def resolve_master_header_footer(
    spec: MasterPageSpec,
    page_idx: int,
    total_pages: int,
) -> tuple[str, str]:
    """Select and evaluate header/footer text for `page_idx` (0-indexed)."""
    dt: datetime.datetime | None = None
    if spec.reference_datetime:
        try:
            dt = datetime.datetime.fromisoformat(spec.reference_datetime.replace("Z", "+00:00"))
        except ValueError:
            dt = None
    display_page = int(page_idx) + 1 + int(spec.page_number_offset)
    display_last = int(total_pages) + int(spec.page_number_offset)
    is_odd = (display_page % 2) != 0

    if page_idx == 0 and spec.first_header:
        hdr_tpl = spec.first_header
    else:
        hdr_tpl = spec.odd_header if is_odd else spec.even_header
    ftr_tpl = spec.odd_footer if is_odd else spec.even_footer

    return (
        evaluate_master_fields(
            hdr_tpl, page_num=display_page, last_page=display_last,
            section_prefix=spec.section_prefix, dt=dt,
        ),
        evaluate_master_fields(
            ftr_tpl, page_num=display_page, last_page=display_last,
            section_prefix=spec.section_prefix, dt=dt,
        ),
    )


# ---------------------------------------------------------------------------
# 8-Language Deterministic Hyphenation Engine + Editable Exception Dict
# ---------------------------------------------------------------------------

_HYPHEN_LANG_RULES: dict[str, dict[str, Any]] = {
    "English": {
        "vowels": set("aeiouyAEIOUY"),
        "prefixes": ("trans", "inter", "counter", "super", "under", "micro", "macro", "multi", "hyper", "pre", "pro", "non", "sub", "dis", "mis", "un", "re"),
        "suffixes": ("tion", "sion", "ment", "ness", "able", "ible", "ical", "ious", "less", "ship", "ward", "ing", "ity", "ous", "ful", "ist"),
        "inseparable": {"bl", "br", "ch", "cl", "cr", "dr", "fl", "fr", "gh", "gl", "gr", "ph", "pl", "pr", "sc", "sh", "sk", "sl", "sm", "sn", "sp", "st", "sw", "th", "tr", "tw", "wh", "wr"},
    },
    "French": {
        "vowels": set("aeiouyàâäéèêëîïôöùûüœæAEIOUYÀÂÄÉÈÊËÎÏÔÖÙÛÜŒÆ"),
        "prefixes": ("trans", "inter", "contre", "entre", "sous", "sur", "pré", "pre", "dé", "de", "re", "in"),
        "suffixes": ("tion", "sion", "ment", "ique", "able", "ible", "iste", "eur", "euse", "age", "ité"),
        "inseparable": {"bl", "br", "ch", "cl", "cr", "dr", "fl", "fr", "gl", "gn", "gr", "ph", "pl", "pr", "qu", "th", "tr", "vr"},
    },
    "German": {
        "vowels": set("aeiouyäöüAEIOUYÄÖÜ"),
        "prefixes": ("über", "unter", "durch", "gegen", "wieder", "ver", "vor", "zer", "ent", "emp", "aus", "ein", "auf", "bei", "mit", "be", "ge", "er", "ab", "an", "zu"),
        "suffixes": ("schaft", "keit", "heit", "lich", "isch", "chen", "lein", "ung", "bar", "sam", "los", "ern", "ten"),
        "inseparable": {"sch", "ch", "ck", "ph", "pf", "st", "sp", "th", "tr", "qu"},
    },
    "Italian": {
        "vowels": set("aeiouàèéìòóùAEIOUÀÈÉÌÒÓÙ"),
        "prefixes": ("trans", "inter", "contro", "sopra", "sotto", "pre", "pro", "dis", "con", "ri"),
        "suffixes": ("zione", "sione", "mente", "abile", "ibile", "ismo", "ista", "ità", "ato", "uto", "ito"),
        "inseparable": {"bl", "br", "ch", "cl", "cr", "dr", "fl", "fr", "gh", "gl", "gn", "gr", "pl", "pr", "qu", "sc", "sp", "st", "tr"},
    },
    "Spanish": {
        "vowels": set("aeiouyáéíóúüAEIOUYÁÉÍÓÚÜ"),
        "prefixes": ("trans", "inter", "contra", "sobre", "entre", "des", "pre", "pro", "sub", "con", "re"),
        "suffixes": ("ción", "sión", "mente", "able", "ible", "idad", "ismo", "ista", "ador", "miento"),
        "inseparable": {"bl", "br", "ch", "cl", "cr", "dr", "fl", "fr", "gl", "gr", "ll", "pl", "pr", "qu", "rr", "tr"},
    },
    "Dutch": {
        "vowels": set("aeiouyáéíóúäëïöüAEIOUYÁÉÍÓÚÄËÏÖÜ"),
        "prefixes": ("onder", "over", "voor", "tegen", "door", "uit", "aan", "ver", "ont", "her", "be", "ge", "in", "op"),
        "suffixes": ("heid", "lijk", "baar", "loos", "schap", "ing", "tie", "eren", "ster"),
        "inseparable": {"sch", "ch", "ng", "nk", "ij", "bl", "br", "dr", "fl", "fr", "gl", "gr", "kl", "kr", "pl", "pr", "sp", "st", "tr"},
    },
    "Portuguese": {
        "vowels": set("aeiouyáàâãéêíóôõúüAEIOUYÁÀÂÃÉÊÍÓÔÕÚÜ"),
        "prefixes": ("trans", "inter", "contra", "sobre", "entre", "des", "pre", "pro", "sub", "com", "re"),
        "suffixes": ("ção", "são", "mente", "ável", "ível", "dade", "ismo", "ista", "mento"),
        "inseparable": {"bl", "br", "ch", "cl", "cr", "dr", "fl", "fr", "gl", "gr", "lh", "nh", "pl", "pr", "qu", "tr"},
    },
    "Swedish": {
        "vowels": set("aeiouyåäöAEIOUYÅÄÖ"),
        "prefixes": ("under", "över", "mellan", "fram", "till", "för", "upp", "ut", "av", "in", "om", "be", "an"),
        "suffixes": ("ning", "ande", "ende", "skap", "het", "lig", "bar", "sam", "lös", "ing", "era"),
        "inseparable": {"sch", "sk", "st", "sp", "ch", "ng", "bl", "br", "dr", "fl", "fr", "gl", "gr", "kl", "kr", "pl", "pr", "tr"},
    },
}


class Hyphenator:
    """Deterministic 8-language hyphenator supporting soft hyphens and exception dicts."""

    def __init__(
        self,
        language: str = "English",
        exception_dict: Mapping[str, Sequence[str]] | None = None,
        *,
        min_left: int = 2,
        min_right: int = 2,
    ) -> None:
        if language not in SUPPORTED_HYPHEN_LANGUAGES:
            raise ValueError(
                f"Unsupported hyphenation language {language!r}; expected one of {SUPPORTED_HYPHEN_LANGUAGES}"
            )
        self.language = language
        self.exception_dict: dict[str, list[str]] = {
            str(k).lower(): [str(p) for p in v]
            for k, v in (exception_dict or {}).items()
        }
        self.min_left = max(1, int(min_left))
        self.min_right = max(1, int(min_right))

    def add_exception(self, word: str, syllables: Sequence[str]) -> None:
        self.exception_dict[str(word).strip().lower()] = [str(s) for s in syllables]

    def hyphenate(self, word: str) -> list[str]:
        """Split a word into hyphenation chunks (honoring `\\u00ad` and exception_dict)."""
        if not word:
            return []
        # 1. Explicit conditional soft hyphen (\u00ad) overrides algorithmic splitting
        if "\u00ad" in word:
            parts = [p for p in word.split("\u00ad") if p]
            return parts if parts else [word.replace("\u00ad", "")]

        # Preserve leading/trailing punctuation around core alphabetic token
        m = re.match(r"^([^A-Za-zÀ-ÿ]*)([A-Za-zÀ-ÿ]+)([^A-Za-zÀ-ÿ]*)$", word)
        if not m:
            return [word]
        lead, core, trail = m.group(1), m.group(2), m.group(3)
        low = core.lower()

        # 2. Editable exception dictionary
        if low in self.exception_dict:
            exc = self.exception_dict[low]
            if "".join(exc).lower() == low:
                # Re-apply original case slice by slice
                out: list[str] = []
                pos = 0
                for chunk in exc:
                    out.append(core[pos : pos + len(chunk)])
                    pos += len(chunk)
                if out:
                    out[0] = lead + out[0]
                    out[-1] = out[-1] + trail
                return out

        if len(core) < self.min_left + self.min_right + 1:
            return [word]

        rules = _HYPHEN_LANG_RULES[self.language]
        vowels: set[str] = rules["vowels"]
        insep: set[str] = rules["inseparable"]
        n = len(core)
        breaks: set[int] = set()

        # 3. Language-specific prefixes & suffixes
        for pref in rules["prefixes"]:
            lp = len(pref)
            if low.startswith(pref) and lp >= self.min_left and n - lp >= self.min_right:
                breaks.add(lp)
                break
        for suff in rules["suffixes"]:
            ls = len(suff)
            if low.endswith(suff) and n - ls >= self.min_left and ls >= self.min_right:
                breaks.add(n - ls)
                break

        # 4. Maximal-onset / VC-CV syllable boundary scan
        vowel_pos = [i for i, ch in enumerate(low) if ch in vowels]
        for vi in range(len(vowel_pos) - 1):
            v0 = vowel_pos[vi]
            v1 = vowel_pos[vi + 1]
            c_len = v1 - v0 - 1
            if c_len <= 0:
                continue
            if c_len == 1:
                b = v0 + 1  # V-CV
            elif c_len == 2:
                pair = low[v0 + 1 : v1]
                if pair in insep:
                    b = v0 + 1  # V-CCV (inseparable cluster)
                else:
                    b = v0 + 2  # VC-CV
            else:
                # Try keeping longest valid 3- or 2-char onset before v1
                if low[v1 - 3 : v1] in insep:
                    b = v1 - 3
                elif low[v1 - 2 : v1] in insep:
                    b = v1 - 2
                else:
                    b = v0 + 2
            if self.min_left <= b <= n - self.min_right:
                breaks.add(b)

        # Build syllable slices avoiding tiny 1-char fragments
        sorted_b = sorted(breaks)
        filtered: list[int] = []
        last = 0
        for b in sorted_b:
            if b - last >= 2 and n - b >= self.min_right:
                filtered.append(b)
                last = b

        if not filtered:
            return [word]

        parts = []
        prev = 0
        for b in filtered:
            parts.append(core[prev:b])
            prev = b
        parts.append(core[prev:])
        parts[0] = lead + parts[0]
        parts[-1] = parts[-1] + trail
        return parts


def hyphenate_word(
    word: str,
    *,
    language: str = "English",
    exception_dict: Mapping[str, Sequence[str]] | None = None,
) -> list[str]:
    """Convenience wrapper around `Hyphenator(language, exception_dict).hyphenate(word)`."""
    return Hyphenator(language=language, exception_dict=exception_dict).hyphenate(word)


# ---------------------------------------------------------------------------
# FigureFrame & PublisherDocument
# ---------------------------------------------------------------------------


@dataclass
class FigureFrame:
    """Embedded Graph, Draw, or Scan frame with opaque/transparent + polygon runaround."""

    frame_id: str
    kind: str = "graph"  # graph | draw | scan | diagram
    caption: str = ""
    page_idx: int = 0
    x: float = 42.0
    y: float = 160.0
    w: float = 180.0
    h: float = 120.0
    wrap_padding: float = 8.0
    source_ref: str = ""
    png_bytes: bytes | None = field(default=None, repr=False)
    mode: str = "opaque"  # opaque | transparent
    fit: str = "best_fit"  # best_fit | maintain
    scale_pct: float = 100.0
    pan_x: float = 0.0
    pan_y: float = 0.0
    align_x: float = 0.0
    align_y: float = 0.0
    runaround_rects: list[tuple[float, float, float, float]] = field(default_factory=list)
    runaround_polygon: list[tuple[float, float]] = field(default_factory=list)

    def __post_init__(self) -> None:
        if self.kind not in VALID_FIGURE_KINDS:
            self.kind = "diagram"
        if self.mode not in VALID_FIGURE_MODES:
            self.mode = "opaque"
        if self.fit not in VALID_FIGURE_FITS:
            self.fit = "best_fit"
        self.page_idx = max(0, int(self.page_idx))
        self.w = max(24.0, float(self.w))
        self.h = max(24.0, float(self.h))
        self.wrap_padding = max(0.0, float(self.wrap_padding))
        self.scale_pct = max(10.0, min(800.0, float(self.scale_pct)))
        self.pan_x = float(self.pan_x)
        self.pan_y = float(self.pan_y)
        self.align_x = max(0.0, min(1.0, float(self.align_x)))
        self.align_y = max(0.0, min(1.0, float(self.align_y)))
        self.runaround_rects = [
            (float(r[0]), float(r[1]), float(r[2]), float(r[3])) for r in self.runaround_rects
        ]
        self.runaround_polygon = [(float(p[0]), float(p[1])) for p in self.runaround_polygon]

    def exclusion_rect(self) -> tuple[float, float, float, float]:
        """Return (x, y, w, h) padded exclusion box for text wrapping."""
        pad = self.wrap_padding
        return (self.x - pad, self.y - pad, self.w + 2.0 * pad, self.h + 2.0 * pad)

    def exclusion_intervals_for_band(
        self, band_top: float, band_bottom: float
    ) -> list[tuple[float, float]]:
        """Compute exact horizontal [x0, x1] exclusion spans intersecting [band_top, band_bottom].

        Supports:
          1. Irregular / circular `runaround_polygon` horizontal scanline intersection.
          2. Phantom `runaround_rects` multi-box runaround.
          3. Standard padded `exclusion_rect()`.
        """
        pad = self.wrap_padding
        if len(self.runaround_polygon) >= 3:
            poly = self.runaround_polygon
            ys = [p[1] for p in poly]
            if band_bottom <= min(ys) - pad or band_top >= max(ys) + pad:
                return []
            # Sample scanlines at band top, mid, bottom + polygon vertices inside band
            sample_ys = [band_top, 0.5 * (band_top + band_bottom), band_bottom]
            for _px, py in poly:
                if band_top <= py <= band_bottom:
                    sample_ys.append(py)
            x_min_hit: float | None = None
            x_max_hit: float | None = None
            n = len(poly)
            for sy in sample_ys:
                xs_hit: list[float] = []
                for i in range(n):
                    x0, y0 = poly[i]
                    x1, y1 = poly[(i + 1) % n]
                    if (y0 <= sy < y1) or (y1 <= sy < y0):
                        t = (sy - y0) / (y1 - y0)
                        xs_hit.append(x0 + t * (x1 - x0))
                    elif abs(y0 - sy) < 1e-6 and abs(y1 - sy) < 1e-6:
                        xs_hit.extend((x0, x1))
                if xs_hit:
                    lo, hi = min(xs_hit), max(xs_hit)
                    x_min_hit = lo if x_min_hit is None else min(x_min_hit, lo)
                    x_max_hit = hi if x_max_hit is None else max(x_max_hit, hi)
            if x_min_hit is not None and x_max_hit is not None:
                return [(x_min_hit - pad, x_max_hit + pad)]
            return []

        if self.runaround_rects:
            out: list[tuple[float, float]] = []
            for rx, ry, rw, rh in self.runaround_rects:
                ey0, ey1 = ry - pad, ry + rh + pad
                if not (band_bottom <= ey0 or band_top >= ey1):
                    out.append((rx - pad, rx + rw + pad))
            return out

        ex, ey, ew, eh = self.exclusion_rect()
        if band_bottom <= ey or band_top >= ey + eh:
            return []
        return [(ex, ex + ew)]

    def to_dict(self) -> dict[str, Any]:
        d: dict[str, Any] = {
            "frame_id": self.frame_id,
            "kind": self.kind,
            "caption": self.caption,
            "page_idx": self.page_idx,
            "x": self.x,
            "y": self.y,
            "w": self.w,
            "h": self.h,
            "wrap_padding": self.wrap_padding,
            "source_ref": self.source_ref,
            "mode": self.mode,
            "fit": self.fit,
            "scale_pct": self.scale_pct,
            "pan_x": self.pan_x,
            "pan_y": self.pan_y,
        }
        if self.align_x != 0.0 or self.align_y != 0.0:
            d["align_x"] = self.align_x
            d["align_y"] = self.align_y
        if self.runaround_rects:
            d["runaround_rects"] = [list(r) for r in self.runaround_rects]
        if self.runaround_polygon:
            d["runaround_polygon"] = [list(p) for p in self.runaround_polygon]
        return d

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> FigureFrame:
        return cls(
            frame_id=str(data.get("frame_id", "fig1")),
            kind=str(data.get("kind", "graph")),
            caption=str(data.get("caption", "")),
            page_idx=int(data.get("page_idx", 0)),
            x=float(data.get("x", 42.0)),
            y=float(data.get("y", 160.0)),
            w=float(data.get("w", 180.0)),
            h=float(data.get("h", 120.0)),
            wrap_padding=float(data.get("wrap_padding", 8.0)),
            source_ref=str(data.get("source_ref", "")),
            mode=str(data.get("mode", "opaque")),
            fit=str(data.get("fit", "best_fit")),
            scale_pct=float(data.get("scale_pct", 100.0)),
            pan_x=float(data.get("pan_x", 0.0)),
            pan_y=float(data.get("pan_y", 0.0)),
            align_x=float(data.get("align_x", 0.0)),
            align_y=float(data.get("align_y", 0.0)),
            runaround_rects=[tuple(r) for r in data.get("runaround_rects", [])],
            runaround_polygon=[tuple(p) for p in data.get("runaround_polygon", [])],
        )


def _lookup_nested(summary: Mapping[str, Any], key: str) -> tuple[bool, Any]:
    if key in summary:
        return True, summary[key]
    cur: Any = summary
    for part in key.split("."):
        if isinstance(cur, Mapping) and part in cur:
            cur = cur[part]
        else:
            return False, None
    return True, cur


def _format_telemetry_val(val: Any) -> str:
    if isinstance(val, bool):
        return "true" if val else "false"
    if isinstance(val, float):
        return f"{val:.4f}".rstrip("0").rstrip(".")
    return str(val)


def _interpolate_telemetry(text: str, summary: Mapping[str, Any]) -> str:
    if not summary:
        return text

    def _repl(match: re.Match[str]) -> str:
        key = match.group(1)
        found, val = _lookup_nested(summary, key)
        if not found:
            return match.group(0)
        return _format_telemetry_val(val)

    return _TELEMETRY_TOKEN_RE.sub(_repl, text)


@dataclass
class PublisherDocument:
    """Multi-column desktop publishing document with linked text flows, .STL styles & figures."""

    title: str = "GEM Research Publication"
    subtitle: str = "Operational Metacognition Technical Brief"
    author: str = "Nuclide Research"
    body_text: str = ""
    columns: int = 3
    style: StyleSheet = field(default_factory=lambda: get_style_preset("dri_brochure_3col"))
    figures: list[FigureFrame] = field(default_factory=list)
    telemetry: dict[str, Any] = field(default_factory=dict)
    metadata: dict[str, Any] = field(default_factory=dict)
    session_id: str = "standby"
    paragraph_styles: dict[str, ParagraphStyle] = field(default_factory=dict)
    text_frames: list[TextFrame] = field(default_factory=list)
    master_page: MasterPageSpec | None = None
    hyphen_language: str = ""
    hyphen_exceptions: dict[str, list[str]] = field(default_factory=dict)
    _template_body: str = field(default="", repr=False)
    _template_title: str = field(default="", repr=False)
    _template_subtitle: str = field(default="", repr=False)

    def __post_init__(self) -> None:
        self.columns = max(1, min(4, int(self.columns)))
        self.style.columns = self.columns
        if not self._template_body:
            self._template_body = self.body_text
        if not self._template_title:
            self._template_title = self.title
        if not self._template_subtitle:
            self._template_subtitle = self.subtitle

    def apply_preset(self, preset_id: str) -> StyleSheet:
        self.style = get_style_preset(preset_id)
        self.columns = self.style.columns
        return self.style

    def set_columns(self, columns: int) -> int:
        clamped = max(1, min(4, int(columns)))
        self.columns = clamped
        self.style.columns = clamped
        return clamped

    def add_figure(self, frame: FigureFrame) -> FigureFrame:
        self.figures.append(frame)
        return frame

    def add_paragraph_style(self, pstyle: ParagraphStyle) -> ParagraphStyle:
        self.paragraph_styles[pstyle.name] = pstyle
        return pstyle

    def add_text_frame(self, frame: TextFrame) -> TextFrame:
        self.text_frames.append(frame)
        return frame

    def bind_telemetry(self, summary: Mapping[str, Any]) -> PublisherDocument:
        """Bind a live GEM telemetry summary and interpolate `{{key}}` tokens."""
        return bind_telemetry(self, summary)

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {
            "schema": "gem.desktop_publisher.doc.v1",
            "title": self.title,
            "subtitle": self.subtitle,
            "author": self.author,
            "body_text": self.body_text,
            "columns": self.columns,
            "style": self.style.to_dict(),
            "figures": [f.to_dict() for f in self.figures],
            "telemetry": dict(self.telemetry),
            "metadata": dict(self.metadata),
            "session_id": self.session_id,
            "constitutional_flags": dict(CONSTITUTIONAL_FLAGS),
        }
        if self.paragraph_styles:
            out["paragraph_styles"] = {k: v.to_dict() for k, v in self.paragraph_styles.items()}
        if self.text_frames:
            out["text_frames"] = [tf.to_dict() for tf in self.text_frames]
        if self.master_page is not None:
            out["master_page"] = self.master_page.to_dict()
        if self.hyphen_language:
            out["hyphen_language"] = self.hyphen_language
        if self.hyphen_exceptions:
            out["hyphen_exceptions"] = {k: list(v) for k, v in self.hyphen_exceptions.items()}
        return out

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> PublisherDocument:
        style_raw = data.get("style")
        style = (
            StyleSheet.from_dict(style_raw)
            if isinstance(style_raw, Mapping)
            else get_style_preset("dri_brochure_3col")
        )
        cols = int(data.get("columns", style.columns))
        figs = [
            FigureFrame.from_dict(item)
            for item in data.get("figures", [])
            if isinstance(item, Mapping)
        ]
        pstyles = {
            str(k): ParagraphStyle.from_dict(v)
            for k, v in (data.get("paragraph_styles") or {}).items()
            if isinstance(v, Mapping)
        }
        tframes = [
            TextFrame.from_dict(tf)
            for tf in data.get("text_frames", [])
            if isinstance(tf, Mapping)
        ]
        mp_raw = data.get("master_page")
        mp = MasterPageSpec.from_dict(mp_raw) if isinstance(mp_raw, Mapping) else None
        return cls(
            title=str(data.get("title", "GEM Research Publication")),
            subtitle=str(data.get("subtitle", "")),
            author=str(data.get("author", "")),
            body_text=str(data.get("body_text", "")),
            columns=cols,
            style=style,
            figures=figs,
            telemetry=dict(data.get("telemetry", {})),
            metadata=dict(data.get("metadata", {})),
            session_id=str(data.get("session_id", "standby")),
            paragraph_styles=pstyles,
            text_frames=tframes,
            master_page=mp,
            hyphen_language=str(data.get("hyphen_language", "")),
            hyphen_exceptions={
                str(k): [str(s) for s in v]
                for k, v in (data.get("hyphen_exceptions") or {}).items()
            },
        )


def bind_telemetry(doc: PublisherDocument, summary: Mapping[str, Any]) -> PublisherDocument:
    """Interpolate live GEM telemetry fields into a PublisherDocument."""
    snap = dict(summary or {})
    doc.telemetry = snap
    if "session_id" in snap and snap["session_id"]:
        doc.session_id = str(snap["session_id"])
    doc.title = _interpolate_telemetry(doc._template_title or doc.title, snap)
    doc.subtitle = _interpolate_telemetry(doc._template_subtitle or doc.subtitle, snap)
    doc.body_text = _interpolate_telemetry(doc._template_body or doc.body_text, snap)
    doc.metadata["telemetry_sha384"] = _canonical_sha384(snap)
    doc.metadata["telemetry_bound_utc"] = _utc_now_iso()
    return doc


# ---------------------------------------------------------------------------
# DCA / ASCII / Markdown Importer
# ---------------------------------------------------------------------------

_DCA_CTRL_RE = re.compile(r"^\.(ce|sp|pa|bp|ll|pl|ti|in|nf|fi)\b(.*)$", re.IGNORECASE)
_MD_BOLD_RE = re.compile(r"\*\*(.+?)\*\*")
_MD_ITALIC_RE = re.compile(r"(?<!\*)\*(?!\*)(.+?)(?<!\*)\*(?!\*)")
_MD_CODE_RE = re.compile(r"`([^`]+)`")


def import_plain_text(
    source: str | Path,
    *,
    fmt: str = "auto",
    title: str = "",
    subtitle: str = "",
    author: str = "Nuclide Research",
    style_preset: str = "dri_brochure_3col",
    columns: int | None = None,
) -> PublisherDocument:
    """Import DCA revisable text, plain ASCII, or Markdown into a PublisherDocument."""
    if isinstance(source, Path):
        raw_text = source.read_text(encoding="utf-8", errors="replace")
        fallback_title = source.stem.replace("_", " ").replace("-", " ").title()
    else:
        raw_text = str(source)
        fallback_title = ""

    normalized = raw_text.replace("\r\n", "\n").replace("\r", "\n")
    detected_fmt = fmt.lower()
    if detected_fmt == "auto":
        if any(_DCA_CTRL_RE.match(ln.strip()) for ln in normalized.splitlines()[:25]) or "\x0c" in normalized:
            detected_fmt = "dca"
        elif re.search(r"^#{1,3}\s+", normalized, re.MULTILINE) or "**" in normalized:
            detected_fmt = "markdown"
        else:
            detected_fmt = "ascii"

    out_lines: list[str] = []
    extracted_title = title
    in_code_fence = False

    for line in normalized.split("\n"):
        if "\x0c" in line:
            parts = line.split("\x0c")
            for idx, part in enumerate(parts):
                if idx > 0:
                    out_lines.append("[[PAGE_BREAK]]")
                if part.strip():
                    out_lines.append(part.strip())
            continue

        stripped = line.strip()
        if detected_fmt == "dca":
            m = _DCA_CTRL_RE.match(stripped)
            if m:
                cmd = m.group(1).lower()
                arg = m.group(2).strip()
                if cmd in ("pa", "bp"):
                    out_lines.append("[[PAGE_BREAK]]")
                elif cmd == "ce" and arg:
                    if not extracted_title:
                        extracted_title = arg
                    else:
                        out_lines.append(f"## {arg}")
                elif cmd == "sp":
                    out_lines.append("")
                continue
            # Strip IBM DCA/RFT printable escape tokens like <RFT:...> or non-printables
            cleaned = re.sub(r"<RFT:[^>]+>", "", stripped)
            cleaned = "".join(ch for ch in cleaned if ch == "\t" or ord(ch) >= 32)
            out_lines.append(cleaned)
        elif detected_fmt == "markdown":
            if stripped.startswith("```"):
                in_code_fence = not in_code_fence
                continue
            if in_code_fence:
                out_lines.append(stripped)
                continue
            if stripped.startswith("# ") and not extracted_title:
                extracted_title = stripped[2:].strip()
                continue
            if stripped.startswith("### "):
                out_lines.append(f"## {stripped[4:].strip()}")
                continue
            if stripped.startswith("## "):
                out_lines.append(f"## {stripped[3:].strip()}")
                continue
            if stripped.startswith(("- ", "* ")):
                stripped = "* " + stripped[2:].strip()
            stripped = _MD_BOLD_RE.sub(r"\1", stripped)
            stripped = _MD_ITALIC_RE.sub(r"\1", stripped)
            stripped = _MD_CODE_RE.sub(r"\1", stripped)
            out_lines.append(stripped)
        else:
            out_lines.append(stripped)

    style = get_style_preset(style_preset)
    col_count = style.columns if columns is None else max(1, min(4, int(columns)))
    style.columns = col_count
    body = "\n".join(out_lines).strip()

    doc = PublisherDocument(
        title=extracted_title or fallback_title or "Imported GEM Publication",
        subtitle=subtitle or f"Imported ({detected_fmt.upper()})",
        author=author,
        body_text=body,
        columns=col_count,
        style=style,
        metadata={"import_format": detected_fmt},
    )
    return doc


# ---------------------------------------------------------------------------
# Deterministic Multi-Column Flow & Text-Wrap Exclusion Layout Engine
# ---------------------------------------------------------------------------


@dataclass
class _PlacedLine:
    x: float
    y: float
    text: str
    kind: str  # heading | body | dropcap | styled
    font_family: str
    font_size: float
    bold: bool
    column_idx: int
    italic: bool = False
    align: str = "left"
    span_w: float = 0.0
    style_name: str = ""
    spans: list[InlineSpan] = field(default_factory=list)
    tab_stops: list[TabStop] = field(default_factory=list)
    frame_id: str = ""
    left_indent: float = 0.0
    tracking_pct: float = 0.0


@dataclass
class _PageLayout:
    page_idx: int
    width: float
    height: float
    lines: list[_PlacedLine] = field(default_factory=list)
    figures: list[FigureFrame] = field(default_factory=list)


def _select_cairo_font(
    cr: cairo.Context,
    family: str,
    size_pt: float,
    *,
    bold: bool = False,
    italic: bool = False,
) -> None:
    face = _CAIRO_FONT_MAP.get(family, "Serif")
    slant = cairo.FONT_SLANT_ITALIC if italic else cairo.FONT_SLANT_NORMAL
    weight = cairo.FONT_WEIGHT_BOLD if bold else cairo.FONT_WEIGHT_NORMAL
    cr.select_font_face(face, slant, weight)
    cr.set_font_size(size_pt)


def _pair_kern_delta(
    ch0: str, ch1: str, pair_kerns: Mapping[str, float] | None, font_size_pt: float
) -> float:
    if not pair_kerns:
        return 0.0
    pct = pair_kerns.get(ch0 + ch1)
    if pct is None:
        return 0.0
    return (float(pct) / 100.0) * float(font_size_pt)


def _measure_text_width(
    cr: cairo.Context,
    text: str,
    kerning_offset: float,
    *,
    pair_kerns: Mapping[str, float] | None = None,
    font_size_pt: float = 10.0,
    tracking_pct: float = 0.0,
) -> float:
    if not text:
        return 0.0
    ext = cr.text_extents(text)
    char_step = float(kerning_offset) + tracking_delta_pt(tracking_pct, font_size_pt)
    extra = max(0, len(text) - 1) * char_step
    if pair_kerns:
        for i in range(len(text) - 1):
            extra += _pair_kern_delta(text[i], text[i + 1], pair_kerns, font_size_pt)
    return max(0.0, float(ext.x_advance) + extra)


def _draw_tracked_text(
    cr: cairo.Context,
    x: float,
    y: float,
    text: str,
    kerning_offset: float,
    *,
    pair_kerns: Mapping[str, float] | None = None,
    font_size_pt: float = 10.0,
    tracking_pct: float = 0.0,
) -> float:
    if not text:
        return x
    char_step = float(kerning_offset) + tracking_delta_pt(tracking_pct, font_size_pt)
    if abs(char_step) < 1e-6 and not pair_kerns:
        cr.move_to(x, y)
        cr.show_text(text)
        return x + float(cr.text_extents(text).x_advance)
    cursor_x = x
    for i, ch in enumerate(text):
        cr.move_to(cursor_x, y)
        cr.show_text(ch)
        cursor_x += float(cr.text_extents(ch).x_advance)
        if i + 1 < len(text):
            cursor_x += char_step + _pair_kern_delta(ch, text[i + 1], pair_kerns, font_size_pt)
    return cursor_x


def _measure_spans_width(
    cr: cairo.Context,
    spans: Sequence[InlineSpan],
    kerning_offset: float,
    pair_kerns: Mapping[str, float] | None = None,
    *,
    tracking_pct: float = 0.0,
) -> float:
    total = 0.0
    for sp in spans:
        _select_cairo_font(cr, sp.font_family, sp.size_pt, bold=sp.bold, italic=sp.italic)
        total += _measure_text_width(
            cr,
            sp.text,
            kerning_offset,
            pair_kerns=pair_kerns,
            font_size_pt=sp.size_pt,
            tracking_pct=tracking_pct,
        )
    return total


def _draw_styled_spans(
    cr: cairo.Context,
    x: float,
    y: float,
    spans: Sequence[InlineSpan],
    kerning_offset: float,
    *,
    pair_kerns: Mapping[str, float] | None = None,
    tab_stops: Sequence[TabStop] = (),
    align: str = "left",
    span_w: float = 0.0,
    left_indent: float = 0.0,
    tracking_pct: float = 0.0,
) -> None:
    if not spans:
        return
    base_origin_x = float(x) + float(left_indent)
    # Check for tab-separated segments when tab_stops are present
    full_plain = "".join(sp.text for sp in spans)
    if "\t" in full_plain and tab_stops:
        # Split spans across tab characters into tab cells
        cells: list[list[InlineSpan]] = [[]]
        for sp in spans:
            parts = sp.text.split("\t")
            for pi, part in enumerate(parts):
                if pi > 0:
                    cells.append([])
                if part:
                    cells[-1].append(
                        InlineSpan(
                            text=part,
                            font_family=sp.font_family,
                            size_pt=sp.size_pt,
                            bold=sp.bold,
                            italic=sp.italic,
                            underline=sp.underline,
                            color_rgb=sp.color_rgb,
                        )
                    )
        cur_x = base_origin_x
        for ci, cell_spans in enumerate(cells):
            if ci == 0:
                draw_x = base_origin_x
            else:
                stop = tab_stops[min(ci - 1, len(tab_stops) - 1)]
                anchor_x = compute_tab_x(x, left_indent, stop.position_pt)
                cell_w = _measure_spans_width(
                    cr, cell_spans, kerning_offset, pair_kerns, tracking_pct=tracking_pct
                )
                if stop.align == "R":
                    draw_x = max(cur_x + 4.0, anchor_x - cell_w)
                elif stop.align == "C":
                    draw_x = max(cur_x + 4.0, anchor_x - cell_w * 0.5)
                elif stop.align == "D":
                    cell_txt = "".join(s.text for s in cell_spans)
                    dpos = cell_txt.find(stop.decimal_char)
                    if dpos >= 0 and cell_spans:
                        s0 = cell_spans[0]
                        _select_cairo_font(cr, s0.font_family, s0.size_pt, bold=s0.bold, italic=s0.italic)
                        pref_w = _measure_text_width(
                            cr,
                            cell_txt[:dpos],
                            kerning_offset,
                            pair_kerns=pair_kerns,
                            font_size_pt=s0.size_pt,
                            tracking_pct=tracking_pct,
                        )
                        draw_x = max(cur_x + 4.0, anchor_x - pref_w)
                    else:
                        draw_x = max(cur_x + 4.0, anchor_x - cell_w)
                else:
                    draw_x = max(cur_x + 4.0, anchor_x)
            cur_x = draw_x
            for sp in cell_spans:
                _select_cairo_font(cr, sp.font_family, sp.size_pt, bold=sp.bold, italic=sp.italic)
                cr.set_source_rgb(*sp.color_rgb)
                end_x = _draw_tracked_text(
                    cr,
                    cur_x,
                    y,
                    sp.text,
                    kerning_offset,
                    pair_kerns=pair_kerns,
                    font_size_pt=sp.size_pt,
                    tracking_pct=tracking_pct,
                )
                if sp.underline:
                    cr.set_line_width(max(0.5, sp.size_pt * 0.07))
                    cr.move_to(cur_x, y + 1.6)
                    cr.line_to(end_x, y + 1.6)
                    cr.stroke()
                cur_x = end_x
        return

    line_w = _measure_spans_width(cr, spans, kerning_offset, pair_kerns, tracking_pct=tracking_pct)
    start_x = base_origin_x
    if span_w > 0.0:
        if align == "center":
            start_x = base_origin_x + max(0.0, (span_w - line_w) * 0.5)
        elif align == "right":
            start_x = base_origin_x + max(0.0, span_w - line_w)

    cur_x = start_x
    for sp in spans:
        _select_cairo_font(cr, sp.font_family, sp.size_pt, bold=sp.bold, italic=sp.italic)
        cr.set_source_rgb(*sp.color_rgb)
        end_x = _draw_tracked_text(
            cr,
            cur_x,
            y,
            sp.text,
            kerning_offset,
            pair_kerns=pair_kerns,
            font_size_pt=sp.size_pt,
            tracking_pct=tracking_pct,
        )
        if sp.underline:
            cr.set_line_width(max(0.5, sp.size_pt * 0.07))
            cr.move_to(cur_x, y + 1.6)
            cr.line_to(end_x, y + 1.6)
            cr.stroke()
        cur_x = end_x


def _usable_span_for_band(
    col_x: float,
    col_w: float,
    band_top: float,
    band_bottom: float,
    exclusions: Sequence[Any],
) -> tuple[float, float] | None:
    """Compute the widest unoccluded horizontal span within a band (rects or FigureFrames)."""
    intervals: list[tuple[float, float]] = [(col_x, col_x + col_w)]
    blocked_x: list[tuple[float, float]] = []
    for item in exclusions:
        if isinstance(item, FigureFrame):
            blocked_x.extend(item.exclusion_intervals_for_band(band_top, band_bottom))
        else:
            ex, ey, ew, eh = item
            if not (band_bottom <= ey or band_top >= ey + eh):
                blocked_x.append((ex, ex + ew))

    for ex0, ex1 in blocked_x:
        next_intervals: list[tuple[float, float]] = []
        for a, b in intervals:
            if ex1 <= a or ex0 >= b:
                next_intervals.append((a, b))
            else:
                if ex0 > a:
                    next_intervals.append((a, ex0))
                if ex1 < b:
                    next_intervals.append((ex1, b))
        intervals = next_intervals
        if not intervals:
            return None
    best = max(intervals, key=lambda seg: seg[1] - seg[0])
    if best[1] - best[0] < 36.0:
        return None
    return best[0], best[1] - best[0]


def _order_linked_frames(frames: Sequence[TextFrame]) -> list[TextFrame]:
    """Order TextFrames respecting explicit `next_frame_id` links and canonical `(page_idx, y, x)` auto-flow.

    GEM DTP R2 p. 6-11 sorts unlinked frames (and chain heads) deterministically in reading
    order `(page_idx, y, x)` while walking every explicit `next_frame_id` chain contiguously.
    """
    if not frames:
        return []
    sort_key = lambda f: (f.page_idx, f.y, f.x, f.frame_id)
    by_id = {f.frame_id: f for f in frames}
    pointed_to = {f.next_frame_id for f in frames if f.next_frame_id in by_id}
    heads = sorted((f for f in frames if f.frame_id not in pointed_to), key=sort_key)
    ordered: list[TextFrame] = []
    visited: set[str] = set()
    for head in heads:
        cur: TextFrame | None = head
        while cur is not None and cur.frame_id not in visited:
            visited.add(cur.frame_id)
            ordered.append(cur)
            cur = by_id.get(cur.next_frame_id) if cur.next_frame_id else None
    for f in sorted(frames, key=sort_key):
        if f.frame_id not in visited:
            cur = f
            while cur is not None and cur.frame_id not in visited:
                visited.add(cur.frame_id)
                ordered.append(cur)
                cur = by_id.get(cur.next_frame_id) if cur.next_frame_id else None
    return ordered


order_linked_frames = _order_linked_frames


def _parse_paragraphs(body_text: str) -> list[tuple[str, str]]:
    """Split document text into (kind, text) blocks: heading, page_break, body."""
    blocks: list[tuple[str, str]] = []
    acc: list[str] = []

    def _flush() -> None:
        if acc:
            blocks.append(("body", " ".join(acc).strip()))
            acc.clear()

    for raw_line in body_text.splitlines():
        s = raw_line.strip()
        if not s:
            _flush()
            continue
        if s == "[[PAGE_BREAK]]":
            _flush()
            blocks.append(("page_break", ""))
            continue
        if s.startswith("## "):
            _flush()
            blocks.append(("heading", s[3:].strip()))
            continue
        if s.startswith("# "):
            _flush()
            blocks.append(("heading", s[2:].strip()))
            continue
        acc.append(s)
    _flush()
    return blocks


def layout_document_pages(
    doc: PublisherDocument,
    width: float | None = None,
    height: float | None = None,
) -> list[_PageLayout]:
    """Deterministically flow paragraphs across 1..4 linked columns OR linked TextFrames."""
    style = doc.style
    page_w = float(width if width is not None else style.page_width_pt)
    page_h = float(height if height is not None else style.page_height_pt)
    cols = max(1, min(4, int(doc.columns)))
    pkerns = style.pair_kerns or None

    meas_surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, 16, 16)
    cr = cairo.Context(meas_surf)

    inner_w = max(120.0, page_w - style.margin_left - style.margin_right)
    gutter = style.column_gutter if cols > 1 else 0.0
    col_w = max(56.0, (inner_w - gutter * (cols - 1)) / cols)
    col_xs = [style.margin_left + i * (col_w + gutter) for i in range(cols)]

    body_leading = compute_line_leading(
        style.body_size_pt,
        line_height=style.line_height,
        line_space_pt=style.line_space_pt,
        leading_mode=style.leading_mode,
    )
    subhead_size = max(style.body_size_pt + 2.0, style.heading_size_pt * 0.62)
    subhead_leading = compute_line_leading(
        subhead_size,
        line_height=1.32,
        line_space_pt=style.line_space_pt,
        leading_mode=style.leading_mode,
    )

    header_bottom_p0 = style.margin_top + style.heading_size_pt * 2.15 + style.rule_bar_thickness + 14.0
    header_bottom_pn = style.margin_top + 18.0
    footer_top = page_h - style.margin_bottom - 16.0

    hyphenator: Hyphenator | None = None
    if doc.hyphen_language and doc.hyphen_language in SUPPORTED_HYPHEN_LANGUAGES:
        hyphenator = Hyphenator(doc.hyphen_language, doc.hyphen_exceptions)

    pages: list[_PageLayout] = []

    def _ensure_page(pidx: int) -> _PageLayout:
        while len(pages) <= pidx:
            idx_new = len(pages)
            pfigs = [f for f in doc.figures if f.page_idx == idx_new]
            pages.append(_PageLayout(page_idx=idx_new, width=page_w, height=page_h, figures=pfigs))
        return pages[pidx]

    # Linked TextFrame story flow vs standard multi-column flow
    ordered_frames = _order_linked_frames(doc.text_frames)
    use_frames = len(ordered_frames) > 0
    frame_cursor = 0

    if use_frames:
        f0 = ordered_frames[0]
        cur_page = _ensure_page(f0.page_idx)
        cur_col = 0
        cur_box_x, cur_box_y, cur_box_w, cur_box_bottom = f0.x, f0.y, f0.w, f0.y + f0.h
        cur_frame_id = f0.frame_id
        cur_y = cur_box_y
    else:
        cur_page = _ensure_page(0)
        cur_col = 0
        cur_box_x, cur_box_y, cur_box_w, cur_box_bottom = col_xs[0], header_bottom_p0, col_w, footer_top
        cur_frame_id = ""
        cur_y = header_bottom_p0

    def _col_top(pidx: int) -> float:
        return header_bottom_p0 if pidx == 0 else header_bottom_pn

    def _advance_slot() -> bool:
        nonlocal cur_page, cur_col, cur_y, cur_box_x, cur_box_y, cur_box_w, cur_box_bottom, cur_frame_id, frame_cursor
        if use_frames:
            if frame_cursor + 1 < len(ordered_frames):
                frame_cursor += 1
                nf = ordered_frames[frame_cursor]
                cur_page = _ensure_page(nf.page_idx)
                cur_col = frame_cursor
                cur_box_x, cur_box_y, cur_box_w, cur_box_bottom = nf.x, nf.y, nf.w, nf.y + nf.h
                cur_frame_id = nf.frame_id
                cur_y = cur_box_y
                return True
            # Overflow beyond last explicit TextFrame: create a continuation page column
            cur_page = _ensure_page(cur_page.page_idx + 1)
            cur_col = 0
            cur_box_x, cur_box_y, cur_box_w, cur_box_bottom = col_xs[0], _col_top(cur_page.page_idx), col_w, footer_top
            cur_frame_id = f"overflow_p{cur_page.page_idx}"
            cur_y = cur_box_y
            return True
        if cur_col + 1 < cols:
            cur_col += 1
            cur_box_x = col_xs[cur_col]
            cur_box_y = _col_top(cur_page.page_idx)
            cur_box_w = col_w
            cur_box_bottom = footer_top
            cur_y = cur_box_y
        else:
            cur_page = _ensure_page(cur_page.page_idx + 1)
            cur_col = 0
            cur_box_x = col_xs[0]
            cur_box_y = _col_top(cur_page.page_idx)
            cur_box_w = col_w
            cur_box_bottom = footer_top
            cur_y = cur_box_y
        return True

    def _snap_to_grid(y_val: float, grid_step: float) -> float:
        if grid_step <= 1e-6:
            return y_val
        offset = y_val - cur_box_y
        snapped = math.ceil(offset / grid_step - 1e-6) * grid_step
        return cur_box_y + max(0.0, snapped)

    blocks = parse_tagged_paragraphs(doc.body_text)
    lead_paragraph_seen = False

    for blk in blocks:
        kind = blk["kind"]
        text = blk["text"]
        sname = blk["style_name"]

        if kind == "page_break":
            cur_page = _ensure_page(cur_page.page_idx + 1)
            cur_col = 0
            cur_box_x = col_xs[0]
            cur_box_y = _col_top(cur_page.page_idx)
            cur_box_w = col_w
            cur_box_bottom = footer_top
            cur_y = cur_box_y
            continue

        if kind == "heading":
            _select_cairo_font(cr, style.heading_font_family, subhead_size, bold=True)
            words = text.split()
            line_words: list[str] = []
            for word in words:
                cand = " ".join(line_words + [word])
                if line_words and _measure_text_width(
                    cr,
                    cand,
                    style.kerning_offset,
                    pair_kerns=pkerns,
                    font_size_pt=subhead_size,
                    tracking_pct=style.tracking_pct,
                ) > cur_box_w:
                    if cur_y + subhead_leading > cur_box_bottom:
                        _advance_slot()
                    cur_page.lines.append(
                        _PlacedLine(
                            x=cur_box_x,
                            y=cur_y + subhead_size,
                            text=" ".join(line_words),
                            kind="heading",
                            font_family=style.heading_font_family,
                            font_size=subhead_size,
                            bold=True,
                            column_idx=cur_col,
                            span_w=cur_box_w,
                            frame_id=cur_frame_id,
                            tracking_pct=style.tracking_pct,
                        )
                    )
                    cur_y += subhead_leading
                    line_words = [word]
                else:
                    line_words.append(word)
            if line_words:
                if cur_y + subhead_leading > cur_box_bottom:
                    _advance_slot()
                cur_page.lines.append(
                    _PlacedLine(
                        x=cur_box_x,
                        y=cur_y + subhead_size,
                        text=" ".join(line_words),
                        kind="heading",
                        font_family=style.heading_font_family,
                        font_size=subhead_size,
                        bold=True,
                        column_idx=cur_col,
                        span_w=cur_box_w,
                        frame_id=cur_frame_id,
                        tracking_pct=style.tracking_pct,
                    )
                )
                cur_y += subhead_leading + 3.0
            continue

        # Resolve ParagraphStyle when tagged (`@STYLENAME =`) or default body style
        if sname and sname in doc.paragraph_styles:
            ps = resolve_paragraph_style(doc.paragraph_styles, sname, style)
        elif sname:
            ps = resolve_paragraph_style(doc.paragraph_styles, sname, style)
        else:
            ps = {
                "font_family": style.font_family,
                "size_pt": style.body_size_pt,
                "bold": False,
                "italic": False,
                "align": "left",
                "space_above": 0.0,
                "space_below": style.body_size_pt * 0.55,
                "text_grid_lock": False,
                "left_indent": 0.0,
                "tracking_pct": style.tracking_pct,
                "line_space_pt": style.line_space_pt,
                "leading_mode": style.leading_mode,
                "tab_stops": [],
            }

        p_family = str(ps["font_family"])
        p_size = float(ps["size_pt"])
        p_bold = bool(ps["bold"])
        p_italic = bool(ps["italic"])
        p_align = str(ps["align"])
        p_left_indent = max(0.0, float(ps.get("left_indent", 0.0)))
        p_tracking_pct = float(ps.get("tracking_pct", style.tracking_pct))
        p_line_space_pt = float(ps.get("line_space_pt", style.line_space_pt))
        p_leading_mode = str(ps.get("leading_mode", style.leading_mode))
        p_leading = compute_line_leading(
            p_size,
            line_height=style.line_height,
            line_space_pt=p_line_space_pt,
            leading_mode=p_leading_mode,
        )
        p_tabs: list[TabStop] = list(ps["tab_stops"])

        if float(ps["space_above"]) > 0.0:
            cur_y += float(ps["space_above"])
        if bool(ps["text_grid_lock"]):
            cur_y = _snap_to_grid(cur_y, body_leading)

        has_inline_markup = bool(_INLINE_TAG_RE.search(text))
        plain_text = strip_inline_markup(text) if has_inline_markup else text

        # Body paragraph with optional drop-cap on the lead untagged paragraph
        use_drop_cap = (
            not lead_paragraph_seen
            and not sname
            and not has_inline_markup
            and style.drop_cap_span >= 2
            and len(plain_text) > 1
            and plain_text[0].isalnum()
        )
        lead_paragraph_seen = True

        drop_cap_lines_remaining = 0
        drop_cap_indent = 0.0
        working_text = text

        if use_drop_cap:
            drop_char = plain_text[0].upper()
            working_text = plain_text[1:].lstrip()
            drop_size = p_leading * style.drop_cap_span * 0.88
            _select_cairo_font(cr, style.heading_font_family, drop_size, bold=True)
            drop_w = float(cr.text_extents(drop_char).x_advance) + 6.0
            if cur_y + p_leading * style.drop_cap_span > cur_box_bottom:
                _advance_slot()
            cur_page.lines.append(
                _PlacedLine(
                    x=cur_box_x,
                    y=cur_y + drop_size * 0.92,
                    text=drop_char,
                    kind="dropcap",
                    font_family=style.heading_font_family,
                    font_size=drop_size,
                    bold=True,
                    column_idx=cur_col,
                    span_w=cur_box_w,
                    frame_id=cur_frame_id,
                )
            )
            drop_cap_lines_remaining = style.drop_cap_span
            drop_cap_indent = min(cur_box_w * 0.42, drop_w)

        _select_cairo_font(cr, p_family, p_size, bold=p_bold, italic=p_italic)
        # Preserve tab-delimited lines verbatim when tab_stops are configured
        if "\t" in working_text and p_tabs:
            if cur_y + p_leading > cur_box_bottom:
                _advance_slot()
            line_spans = parse_inline_spans(
                working_text,
                base_family=p_family,
                base_size=p_size,
                base_bold=p_bold,
                base_italic=p_italic,
            )
            cur_page.lines.append(
                _PlacedLine(
                    x=cur_box_x + p_left_indent,
                    y=cur_y + p_size,
                    text=strip_inline_markup(working_text),
                    kind="styled" if (sname or has_inline_markup) else "body",
                    font_family=p_family,
                    font_size=p_size,
                    bold=p_bold,
                    italic=p_italic,
                    align=p_align,
                    span_w=max(36.0, cur_box_w - p_left_indent),
                    column_idx=cur_col,
                    style_name=sname,
                    spans=line_spans,
                    tab_stops=p_tabs,
                    frame_id=cur_frame_id,
                    left_indent=p_left_indent,
                    tracking_pct=p_tracking_pct,
                )
            )
            cur_y += p_leading + float(ps["space_below"])
            continue

        # Tokenize while keeping inline tag state intact across wrapped lines
        raw_spans = parse_inline_spans(
            working_text,
            base_family=p_family,
            base_size=p_size,
            base_bold=p_bold,
            base_italic=p_italic,
        )
        word_tokens: list[tuple[str, InlineSpan]] = []
        for sp in raw_spans:
            for tok in sp.text.split():
                word_tokens.append((tok, sp))

        idx = 0
        safety_steps = 0
        max_steps = max(200, len(word_tokens) * 10 + 120)

        while idx < len(word_tokens) and safety_steps < max_steps:
            safety_steps += 1
            if cur_y + p_leading > cur_box_bottom:
                _advance_slot()
                drop_cap_lines_remaining = 0
                drop_cap_indent = 0.0
                if bool(ps["text_grid_lock"]):
                    cur_y = _snap_to_grid(cur_y, body_leading)

            eff_indent = p_left_indent + (drop_cap_indent if drop_cap_lines_remaining > 0 else 0.0)
            base_x = cur_box_x + eff_indent
            base_w = max(36.0, cur_box_w - eff_indent)
            span = _usable_span_for_band(
                base_x, base_w, cur_y, cur_y + p_leading, cur_page.figures
            )
            if span is None:
                # Advance smoothly by 1 line for polygon runaround or past rect
                has_poly = any(len(f.runaround_polygon) >= 3 for f in cur_page.figures)
                if has_poly:
                    cur_y += p_leading
                else:
                    blocking_bottoms = [
                        f.exclusion_rect()[1] + f.exclusion_rect()[3]
                        for f in cur_page.figures
                        if f.exclusion_intervals_for_band(cur_y, cur_y + p_leading)
                    ]
                    cur_y = (max(blocking_bottoms) + 2.0) if blocking_bottoms else (cur_y + p_leading)
                continue

            span_x, span_w = span
            line_toks: list[tuple[str, InlineSpan]] = []
            cur_w = 0.0
            while idx < len(word_tokens):
                w_raw, w_sp = word_tokens[idx]
                clean_w = w_raw.replace("\u00ad", "")
                _select_cairo_font(cr, w_sp.font_family, w_sp.size_pt, bold=w_sp.bold, italic=w_sp.italic)
                sep_w = (
                    _measure_text_width(
                        cr,
                        " ",
                        style.kerning_offset,
                        pair_kerns=pkerns,
                        font_size_pt=w_sp.size_pt,
                        tracking_pct=p_tracking_pct,
                    )
                    if line_toks
                    else 0.0
                )
                tok_w = _measure_text_width(
                    cr,
                    clean_w,
                    style.kerning_offset,
                    pair_kerns=pkerns,
                    font_size_pt=w_sp.size_pt,
                    tracking_pct=p_tracking_pct,
                )
                if line_toks and (cur_w + sep_w + tok_w > span_w):
                    # Try deterministic hyphenation if enabled or word carries soft hyphen (\u00ad)
                    hyph_parts: list[str] = []
                    if "\u00ad" in w_raw:
                        hyph_parts = [p for p in w_raw.split("\u00ad") if p]
                    elif hyphenator is not None:
                        hyph_parts = hyphenator.hyphenate(clean_w)
                    if len(hyph_parts) >= 2:
                        best_k = 0
                        for k in range(1, len(hyph_parts)):
                            head = "".join(hyph_parts[:k]) + "-"
                            hw = _measure_text_width(
                                cr,
                                head,
                                style.kerning_offset,
                                pair_kerns=pkerns,
                                font_size_pt=w_sp.size_pt,
                                tracking_pct=p_tracking_pct,
                            )
                            if cur_w + sep_w + hw <= span_w:
                                best_k = k
                            else:
                                break
                        if best_k > 0:
                            head_txt = "".join(hyph_parts[:best_k]) + "-"
                            tail_txt = "".join(hyph_parts[best_k:])
                            line_toks.append((head_txt, w_sp))
                            word_tokens[idx] = (tail_txt, w_sp)
                    break
                line_toks.append((clean_w, w_sp))
                cur_w += sep_w + tok_w
                idx += 1

            # Merge contiguous tokens with identical style into crisp InlineSpans
            placed_spans: list[InlineSpan] = []
            for ti, (wt, wsp) in enumerate(line_toks):
                piece = (" " + wt) if ti > 0 else wt
                if (
                    placed_spans
                    and placed_spans[-1].font_family == wsp.font_family
                    and placed_spans[-1].size_pt == wsp.size_pt
                    and placed_spans[-1].bold == wsp.bold
                    and placed_spans[-1].italic == wsp.italic
                    and placed_spans[-1].underline == wsp.underline
                    and placed_spans[-1].color_rgb == wsp.color_rgb
                ):
                    placed_spans[-1].text += piece
                else:
                    placed_spans.append(
                        InlineSpan(
                            text=piece,
                            font_family=wsp.font_family,
                            size_pt=wsp.size_pt,
                            bold=wsp.bold,
                            italic=wsp.italic,
                            underline=wsp.underline,
                            color_rgb=wsp.color_rgb,
                        )
                    )

            cur_page.lines.append(
                _PlacedLine(
                    x=span_x,
                    y=cur_y + p_size,
                    text=" ".join(wt for wt, _ in line_toks),
                    kind="styled" if (sname or has_inline_markup) else "body",
                    font_family=p_family,
                    font_size=p_size,
                    bold=p_bold,
                    italic=p_italic,
                    align=p_align,
                    span_w=span_w,
                    column_idx=cur_col,
                    style_name=sname,
                    spans=placed_spans,
                    tab_stops=p_tabs,
                    frame_id=cur_frame_id,
                    left_indent=p_left_indent,
                    tracking_pct=p_tracking_pct,
                )
            )
            cur_y += p_leading
            if drop_cap_lines_remaining > 0:
                drop_cap_lines_remaining -= 1

        cur_y += float(ps["space_below"])

    # Ensure pages containing figures or TextFrames beyond text pages are still rendered
    max_fig_page = max((f.page_idx for f in doc.figures), default=0)
    max_tf_page = max((tf.page_idx for tf in doc.text_frames), default=0)
    _ensure_page(max(max_fig_page, max_tf_page))

    return pages


# ---------------------------------------------------------------------------
# PyCairo Vector Renderer & Multi-Page PDF / PNG / JSON Exporters
# ---------------------------------------------------------------------------


def _draw_figure_frame(cr: cairo.Context, fig: FigureFrame, style: StyleSheet) -> None:
    cr.save()
    # Frame background (skipped when mode == "transparent"!) & crisp hairline border
    if fig.mode != "transparent":
        cr.set_source_rgb(0.965, 0.972, 0.985)
        cr.rectangle(fig.x, fig.y, fig.w, fig.h)
        cr.fill()

    cr.set_source_rgb(0.11, 0.14, 0.20)
    cr.set_line_width(max(0.8, style.rule_bar_thickness * 0.6))
    cr.rectangle(fig.x, fig.y, fig.w, fig.h)
    cr.stroke()

    inner_pad = 8.0
    caption_h = 16.0 if fig.caption else 4.0
    ix = fig.x + inner_pad
    iy = fig.y + inner_pad
    iw = max(12.0, fig.w - 2.0 * inner_pad)
    ih = max(12.0, fig.h - 2.0 * inner_pad - caption_h)

    cr.save()
    cr.rectangle(ix, iy, iw, ih)
    cr.clip()
    user_scale = fig.scale_pct / 100.0
    if fig.png_bytes:
        try:
            img_surf = cairo.ImageSurface.create_from_png(io.BytesIO(fig.png_bytes))
            placement = compute_figure_placement(
                iw,
                ih,
                img_surf.get_width(),
                img_surf.get_height(),
                fit=fig.fit,
                scale_pct=fig.scale_pct,
                pan_x=fig.pan_x,
                pan_y=fig.pan_y,
                align=(fig.align_x, fig.align_y),
            )
            cr.translate(ix + placement["ox"], iy + placement["oy"])
            cr.scale(placement["sx"], placement["sy"])
            cr.set_source_surface(img_surf, 0, 0)
            cr.paint()
        except Exception:
            _draw_procedural_figure_glyph(cr, fig.kind, ix + fig.pan_x, iy + fig.pan_y, iw * user_scale, ih * user_scale)
    else:
        _draw_procedural_figure_glyph(cr, fig.kind, ix + fig.pan_x, iy + fig.pan_y, iw * user_scale, ih * user_scale)
    cr.restore()

    if fig.caption:
        _select_cairo_font(cr, "sans", 7.5, bold=False)
        cr.set_source_rgb(0.24, 0.27, 0.34)
        cr.move_to(fig.x + 6.0, fig.y + fig.h - 5.0)
        cr.show_text(f"[{fig.kind.upper()}] {fig.caption}"[:64])

    cr.restore()


def _draw_procedural_figure_glyph(
    cr: cairo.Context, kind: str, x: float, y: float, w: float, h: float
) -> None:
    cr.save()
    if kind == "graph":
        cr.set_source_rgb(0.18, 0.36, 0.78)
        cr.set_line_width(1.2)
        cr.move_to(x, y + h)
        cr.line_to(x + w, y + h)
        cr.move_to(x, y)
        cr.line_to(x, y + h)
        cr.stroke()
        bars = (0.35, 0.72, 0.54, 0.88, 0.64)
        bw = (w - 16.0) / len(bars)
        for i, frac in enumerate(bars):
            bh = (h - 10.0) * frac
            bx = x + 8.0 + i * bw
            by = y + h - bh - 2.0
            cr.set_source_rgb(0.18, 0.39, 0.85 if i % 2 == 0 else 0.56)
            cr.rectangle(bx, by, max(4.0, bw - 5.0), bh)
            cr.fill()
    elif kind == "scan":
        # Stylized Atari SM124 1-bit Bayer halftone preview
        step = max(4.0, min(w, h) / 10.0)
        cr.set_source_rgb(0.08, 0.08, 0.10)
        row = 0
        yy = y
        while yy + step <= y + h:
            col = 0
            xx = x
            while xx + step <= x + w:
                if (row + col) % 2 == 0:
                    cr.rectangle(xx, yy, step * 0.72, step * 0.72)
                    cr.fill()
                xx += step
                col += 1
            yy += step
            row += 1
    else:
        # Vector Draw/Diagram schematic box + node arrows
        cr.set_source_rgb(0.09, 0.09, 0.11)
        cr.set_line_width(1.0)
        r = min(w, h) * 0.22
        cx1, cy1 = x + w * 0.28, y + h * 0.5
        cx2, cy2 = x + w * 0.72, y + h * 0.5
        cr.arc(cx1, cy1, r, 0, 2.0 * math.pi)
        cr.stroke()
        cr.rectangle(cx2 - r, cy2 - r * 0.8, 2.0 * r, 1.6 * r)
        cr.stroke()
        cr.move_to(cx1 + r, cy1)
        cr.line_to(cx2 - r, cy2)
        cr.stroke()
    cr.restore()


def render_page(
    cr: cairo.Context,
    doc: PublisherDocument,
    page_idx: int = 0,
    width: float | None = None,
    height: float | None = None,
    *,
    show_guides: bool = False,
) -> int:
    """Render one page of a PublisherDocument onto an existing Cairo context.

    Returns the total page count of the laid-out document.
    """
    style = doc.style
    page_w = float(width if width is not None else style.page_width_pt)
    page_h = float(height if height is not None else style.page_height_pt)
    pages = layout_document_pages(doc, width=page_w, height=page_h)
    total_pages = max(1, len(pages))
    safe_idx = max(0, min(total_pages - 1, int(page_idx)))
    pg = pages[safe_idx]

    cr.save()
    # Crisp white print paper surface
    cr.set_source_rgb(1.0, 1.0, 1.0)
    cr.rectangle(0, 0, page_w, page_h)
    cr.fill()

    # Optional fold/column guides (always subtle on dri_accordion_4panel)
    cols = max(1, min(4, int(doc.columns)))
    inner_w = max(120.0, page_w - style.margin_left - style.margin_right)
    gutter = style.column_gutter if cols > 1 else 0.0
    col_w = max(56.0, (inner_w - gutter * (cols - 1)) / cols)

    if show_guides or style.fold_guides:
        cr.save()
        cr.set_source_rgba(0.25, 0.42, 0.76, 0.28)
        cr.set_line_width(0.6)
        cr.set_dash([4.0, 4.0])
        for c in range(1, cols):
            fx = style.margin_left + c * col_w + (c - 0.5) * gutter
            cr.move_to(fx, style.margin_top * 0.5)
            cr.line_to(fx, page_h - style.margin_bottom * 0.5)
            cr.stroke()
        cr.restore()

    # Master Page alternating odd/even header & footer evaluation
    master_hdr = ""
    master_ftr = ""
    if doc.master_page is not None:
        master_hdr, master_ftr = resolve_master_header_footer(doc.master_page, safe_idx, total_pages)

    # Header & Rule Bar
    if safe_idx == 0:
        if master_hdr:
            _select_cairo_font(cr, style.heading_font_family, 8.2, bold=False)
            cr.set_source_rgb(0.32, 0.36, 0.44)
            cr.move_to(style.margin_left, max(16.0, style.margin_top * 0.55))
            cr.show_text(master_hdr[:96])
        _select_cairo_font(cr, style.heading_font_family, style.heading_size_pt, bold=True)
        cr.set_source_rgb(0.067, 0.067, 0.067)
        _draw_tracked_text(
            cr,
            style.margin_left,
            style.margin_top + style.heading_size_pt,
            doc.title,
            style.kerning_offset,
            pair_kerns=style.pair_kerns or None,
            font_size_pt=style.heading_size_pt,
            tracking_pct=style.tracking_pct,
        )
        sub_y = style.margin_top + style.heading_size_pt * 1.72
        if doc.subtitle or doc.author:
            sub_sz = max(8.5, style.body_size_pt * 0.98)
            _select_cairo_font(cr, style.heading_font_family, sub_sz, bold=False)
            cr.set_source_rgb(0.30, 0.34, 0.42)
            byline = " | ".join(p for p in (doc.subtitle, doc.author) if p)
            _draw_tracked_text(
                cr,
                style.margin_left,
                sub_y,
                byline,
                style.kerning_offset,
                pair_kerns=style.pair_kerns or None,
                font_size_pt=sub_sz,
                tracking_pct=style.tracking_pct,
            )
        rule_y = style.margin_top + style.heading_size_pt * 2.05
        if style.rule_bar_thickness > 0:
            cr.set_source_rgb(0.08, 0.14, 0.28)
            cr.set_line_width(style.rule_bar_thickness)
            cr.move_to(style.margin_left, rule_y)
            cr.line_to(page_w - style.margin_right, rule_y)
            cr.stroke()
    else:
        _select_cairo_font(cr, style.heading_font_family, 8.5, bold=False)
        cr.set_source_rgb(0.35, 0.38, 0.45)
        hdr_txt = master_hdr if master_hdr else doc.title[:72]
        cr.move_to(style.margin_left, style.margin_top + 4.0)
        cr.show_text(hdr_txt[:96])
        if style.rule_bar_thickness > 0:
            cr.set_source_rgb(0.20, 0.24, 0.32)
            cr.set_line_width(max(0.5, style.rule_bar_thickness * 0.5))
            cr.move_to(style.margin_left, style.margin_top + 9.0)
            cr.line_to(page_w - style.margin_right, style.margin_top + 9.0)
            cr.stroke()

    # Figures on this page
    for fig in pg.figures:
        _draw_figure_frame(cr, fig, style)

    # Flowing column/frame lines + drop-caps + inline styled spans
    pkerns = style.pair_kerns or None
    for line in pg.lines:
        if line.spans and (line.kind == "styled" or line.tab_stops or line.align != "left"):
            _draw_styled_spans(
                cr,
                line.x,
                line.y,
                line.spans,
                style.kerning_offset,
                pair_kerns=pkerns,
                tab_stops=line.tab_stops,
                align=line.align,
                span_w=line.span_w,
                tracking_pct=line.tracking_pct,
            )
            continue
        _select_cairo_font(cr, line.font_family, line.font_size, bold=line.bold, italic=line.italic)
        if line.kind == "dropcap":
            cr.set_source_rgb(0.11, 0.26, 0.62)
        elif line.kind == "heading":
            cr.set_source_rgb(0.08, 0.10, 0.14)
        else:
            cr.set_source_rgb(0.10, 0.11, 0.13)
        _draw_tracked_text(
            cr,
            line.x,
            line.y,
            line.text,
            style.kerning_offset,
            pair_kerns=pkerns,
            font_size_pt=line.font_size,
            tracking_pct=line.tracking_pct,
        )

    # Footer with rule bar & master footer / constitutional non-clinical provenance line
    foot_rule_y = page_h - style.margin_bottom - 10.0
    if style.rule_bar_thickness > 0:
        cr.set_source_rgb(0.75, 0.78, 0.84)
        cr.set_line_width(0.6)
        cr.move_to(style.margin_left, foot_rule_y)
        cr.line_to(page_w - style.margin_right, foot_rule_y)
        cr.stroke()

    _select_cairo_font(cr, "mono", 7.2, bold=False)
    cr.set_source_rgb(0.36, 0.40, 0.48)
    digest_short = str(doc.metadata.get("telemetry_sha384", _canonical_sha384(doc.body_text)))[:12]
    footer_left = (
        master_ftr
        if master_ftr
        else f"GEM Desktop Publisher | {style.preset_id} | {cols}-col | advisory_only=true | sha384:{digest_short}"
    )
    cr.move_to(style.margin_left, page_h - style.margin_bottom + 4.0)
    cr.show_text(footer_left[:96])

    if doc.master_page is not None:
        disp_pg = safe_idx + 1 + doc.master_page.page_number_offset
        disp_tot = total_pages + doc.master_page.page_number_offset
        page_lbl = f"Page {doc.master_page.section_prefix}{disp_pg} / {doc.master_page.section_prefix}{disp_tot}"
    else:
        page_lbl = f"Page {safe_idx + 1} / {total_pages}"
    pw_ext = float(cr.text_extents(page_lbl).x_advance)
    cr.move_to(page_w - style.margin_right - pw_ext, page_h - style.margin_bottom + 4.0)
    cr.show_text(page_lbl)

    cr.restore()
    return total_pages


def render_page_surface(
    doc: PublisherDocument,
    page_idx: int = 0,
    width: int = 612,
    height: int = 792,
    *,
    show_guides: bool = False,
) -> cairo.ImageSurface:
    """Render one page of a PublisherDocument onto a deterministic PyCairo ImageSurface."""
    w = max(240, int(width))
    h = max(240, int(height))
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, w, h)
    cr = cairo.Context(surf)
    render_page(cr, doc, page_idx=page_idx, width=float(w), height=float(h), show_guides=show_guides)
    surf.flush()
    return surf


def export_pdf(
    doc: PublisherDocument,
    out_path: str | Path,
    *,
    width: float | None = None,
    height: float | None = None,
) -> str:
    """Export all laid-out pages to a vector PDF and return its SHA-384 hex digest."""
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    page_w = float(width if width is not None else doc.style.page_width_pt)
    page_h = float(height if height is not None else doc.style.page_height_pt)
    pages = layout_document_pages(doc, width=page_w, height=page_h)

    pdf_surf = cairo.PDFSurface(str(out), page_w, page_h)
    pdf_surf.set_metadata(cairo.PDFMetadata.TITLE, doc.title)
    pdf_surf.set_metadata(cairo.PDFMetadata.AUTHOR, doc.author or "Nuclide Research")
    pdf_surf.set_metadata(cairo.PDFMetadata.CREATOR, "GEM Desktop Publisher Studio")
    cr = cairo.Context(pdf_surf)
    for pidx in range(len(pages)):
        render_page(cr, doc, page_idx=pidx, width=page_w, height=page_h)
        pdf_surf.show_page()
    pdf_surf.finish()

    digest = _sha384_bytes(out.read_bytes())
    return digest


def export_pdf_with_receipt(
    doc: PublisherDocument,
    out_path: str | Path,
    *,
    width: float | None = None,
    height: float | None = None,
) -> dict[str, Any]:
    """Export vector PDF and return a structured SHA-384 provenance receipt."""
    out = Path(out_path)
    digest = export_pdf(doc, out, width=width, height=height)
    pages = layout_document_pages(doc, width=width, height=height)
    return {
        "path": str(out),
        "format": "pdf",
        "pages": len(pages),
        "bytes": out.stat().st_size,
        "sha384": digest,
        "constitutional_flags": dict(CONSTITUTIONAL_FLAGS),
    }


def export_page_png(
    doc: PublisherDocument,
    out_path: str | Path,
    *,
    page_idx: int = 0,
    width: int = 612,
    height: int = 792,
) -> dict[str, Any]:
    """Export a single rendered page as PNG and return a SHA-384 provenance receipt."""
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    surf = render_page_surface(doc, page_idx=page_idx, width=width, height=height)
    surf.write_to_png(str(out))
    return {
        "path": str(out),
        "format": "png",
        "page_idx": page_idx,
        "bytes": out.stat().st_size,
        "sha384": _sha384_bytes(out.read_bytes()),
        "constitutional_flags": dict(CONSTITUTIONAL_FLAGS),
    }


def save_publisher_json(doc: PublisherDocument, out_path: str | Path) -> dict[str, Any]:
    """Persist a PublisherDocument to JSON with SHA-384 receipt."""
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    payload = doc.to_dict()
    raw = (json.dumps(payload, indent=2, sort_keys=True) + "\n").encode("utf-8")
    out.write_bytes(raw)
    return {
        "path": str(out),
        "format": "json",
        "bytes": len(raw),
        "sha384": _sha384_bytes(raw),
        "constitutional_flags": dict(CONSTITUTIONAL_FLAGS),
    }


def load_publisher_json(path: str | Path) -> PublisherDocument:
    """Load a PublisherDocument saved by `save_publisher_json`."""
    return PublisherDocument.from_dict(json.loads(Path(path).read_text(encoding="utf-8")))


# ---------------------------------------------------------------------------
# Theme-Neutral GTK3 Studio View (Lazy GTK Import)
# ---------------------------------------------------------------------------


def _import_gtk() -> tuple[Any, Any]:
    import gi

    gi.require_version("Gtk", "3.0")
    from gi.repository import Gdk, Gtk

    return Gtk, Gdk


class GemDesktopPublisherView:
    """Theme-neutral GTK3 GEM Desktop Publisher Studio with live Cairo WYSIWYG."""

    def __init__(
        self,
        document: PublisherDocument | None = None,
        *,
        on_export_pdf: Callable[[PublisherDocument], Any] | None = None,
    ) -> None:
        Gtk, _Gdk = _import_gtk()
        self._Gtk = Gtk
        self._on_export_pdf = on_export_pdf
        self._doc: PublisherDocument = document or PublisherDocument(
            title="GEM Desktop Publisher",
            subtitle="Multi-Column Vector Publishing Studio",
            body_text=(
                "Operational metacognition separates measurement from evidence and action. "
                "This live studio flows structured technical copy across 1 to 4 linked columns, "
                "wraps around embedded Graph, Draw, and Scan frames, and exports deterministic "
                "PyCairo vector PDFs sealed with SHA-384 receipts.\n\n"
                "## Telemetry Binding\n"
                "Session {{session_id}} active with advisory_only governance."
            ),
        )
        self._page_idx: int = 0
        self._show_guides: bool = True
        self._syncing: bool = False

        self.widget = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self._build_ui()

    def _build_ui(self) -> None:
        Gtk = self._Gtk

        # Top toolbar: preset picker, column selector, page navigation, PDF export
        bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        bar.get_style_context().add_class("gem-pub-bar")

        self.preset_combo = Gtk.ComboBoxText()
        for pid, preset in STYLE_PRESETS.items():
            self.preset_combo.append(pid, preset.name)
        self.preset_combo.set_active_id(self._doc.style.preset_id)
        self.preset_combo.connect("changed", self._on_preset_changed)
        bar.pack_start(self.preset_combo, False, False, 0)

        self.col_combo = Gtk.ComboBoxText()
        for c in (1, 2, 3, 4):
            self.col_combo.append(str(c), f"{c} Col")
        self.col_combo.set_active_id(str(self._doc.columns))
        self.col_combo.connect("changed", self._on_columns_changed)
        bar.pack_start(self.col_combo, False, False, 0)

        self.guides_btn = Gtk.ToggleButton(label="Guides")
        self.guides_btn.set_active(True)
        self.guides_btn.get_style_context().add_class("gem-pub-btn")
        self.guides_btn.connect("toggled", self._on_guides_toggled)
        bar.pack_start(self.guides_btn, False, False, 0)

        self.prev_btn = Gtk.Button(label="< Page")
        self.prev_btn.get_style_context().add_class("gem-pub-btn")
        self.prev_btn.connect("clicked", lambda *_: self.step_page(-1))
        bar.pack_start(self.prev_btn, False, False, 0)

        self.next_btn = Gtk.Button(label="Page >")
        self.next_btn.get_style_context().add_class("gem-pub-btn")
        self.next_btn.connect("clicked", lambda *_: self.step_page(1))
        bar.pack_start(self.next_btn, False, False, 0)

        self.export_gem_btn = Gtk.Button(label="Export .GEM/.EPS")
        self.export_gem_btn.get_style_context().add_class("gem-pub-btn")
        self.export_gem_btn.set_tooltip_text("Export authentic 0xFFFF v400 GEM VDI (.GEM) and .EPS plate via caustic.gem_formats")
        self.export_gem_btn.connect("clicked", lambda *_: self.export_gem_plate())
        bar.pack_end(self.export_gem_btn, False, False, 0)

        self.export_pdf_btn = Gtk.Button(label="Export PDF")
        self.export_pdf_btn.get_style_context().add_class("gem-pub-btn")
        self.export_pdf_btn.get_style_context().add_class("gem-pub-btn-active")
        self.export_pdf_btn.connect("clicked", lambda *_: self._trigger_export_pdf())
        bar.pack_end(self.export_pdf_btn, False, False, 0)

        self.widget.pack_start(bar, False, False, 0)

        # Body: live Cairo WYSIWYG canvas + right style-sheet inspector
        body = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)

        self.canvas = Gtk.DrawingArea()
        self.canvas.set_size_request(420, 320)
        self.canvas.connect("draw", self._on_draw)
        body.pack_start(self.canvas, True, True, 0)

        insp = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        insp.set_size_request(240, -1)
        insp.get_style_context().add_class("gem-pub-inspector")

        hdr = Gtk.Label(label="STYLE SHEET CONTROLS", xalign=0)
        hdr.get_style_context().add_class("gem-pub-sec-hdr")
        insp.pack_start(hdr, False, False, 0)

        self.font_combo = Gtk.ComboBoxText()
        for fam in VALID_FONT_FAMILIES:
            self.font_combo.append(fam, f"Font: {fam.title()}")
        self.font_combo.set_active_id(self._doc.style.font_family)
        self.font_combo.connect("changed", self._on_style_control_changed)
        insp.pack_start(self.font_combo, False, False, 0)

        self.body_size_spin = Gtk.SpinButton.new_with_range(6.0, 24.0, 0.5)
        self.body_size_spin.set_value(self._doc.style.body_size_pt)
        self.body_size_spin.set_tooltip_text("Body font size (pt)")
        self.body_size_spin.connect("value-changed", self._on_style_control_changed)
        insp.pack_start(self.body_size_spin, False, False, 0)

        self.line_height_spin = Gtk.SpinButton.new_with_range(1.1, 2.2, 0.05)
        self.line_height_spin.set_digits(2)
        self.line_height_spin.set_value(self._doc.style.line_height)
        self.line_height_spin.set_tooltip_text("Line-height multiplier")
        self.line_height_spin.connect("value-changed", self._on_style_control_changed)
        insp.pack_start(self.line_height_spin, False, False, 0)

        self.drop_cap_spin = Gtk.SpinButton.new_with_range(0, 4, 1)
        self.drop_cap_spin.set_value(self._doc.style.drop_cap_span)
        self.drop_cap_spin.set_tooltip_text("Drop-cap span (lines)")
        self.drop_cap_spin.connect("value-changed", self._on_style_control_changed)
        insp.pack_start(self.drop_cap_spin, False, False, 0)

        self.kerning_spin = Gtk.SpinButton.new_with_range(-1.0, 4.0, 0.1)
        self.kerning_spin.set_digits(1)
        self.kerning_spin.set_value(self._doc.style.kerning_offset)
        self.kerning_spin.set_tooltip_text("Kerning / tracking offset (pt)")
        self.kerning_spin.connect("value-changed", self._on_style_control_changed)
        insp.pack_start(self.kerning_spin, False, False, 0)

        self.gutter_spin = Gtk.SpinButton.new_with_range(8.0, 40.0, 2.0)
        self.gutter_spin.set_value(self._doc.style.column_gutter)
        self.gutter_spin.set_tooltip_text("Column gutter (pt)")
        self.gutter_spin.connect("value-changed", self._on_style_control_changed)
        insp.pack_start(self.gutter_spin, False, False, 0)

        self.rule_spin = Gtk.SpinButton.new_with_range(0.0, 6.0, 0.5)
        self.rule_spin.set_digits(1)
        self.rule_spin.set_value(self._doc.style.rule_bar_thickness)
        self.rule_spin.set_tooltip_text("Rule bar thickness (pt)")
        self.rule_spin.connect("value-changed", self._on_style_control_changed)
        insp.pack_start(self.rule_spin, False, False, 0)

        body.pack_end(insp, False, False, 0)
        self.widget.pack_start(body, True, True, 0)

        self.readout_lbl = Gtk.Label(label="", xalign=0)
        self.readout_lbl.get_style_context().add_class("gem-pub-readout")
        self.widget.pack_end(self.readout_lbl, False, False, 0)
        self._update_readout()

    def current_document(self) -> PublisherDocument:
        return self._doc

    def set_document(self, doc: PublisherDocument) -> None:
        self._doc = doc
        self._page_idx = 0
        self._sync_controls_from_doc()
        self.canvas.queue_draw()

    def set_telemetry(self, summary: Mapping[str, Any]) -> None:
        self._doc.bind_telemetry(summary)
        self._update_readout()
        self.canvas.queue_draw()

    def step_page(self, delta: int) -> None:
        total = max(1, len(layout_document_pages(self._doc)))
        self._page_idx = max(0, min(total - 1, self._page_idx + int(delta)))
        self._update_readout()
        self.canvas.queue_draw()

    def _sync_controls_from_doc(self) -> None:
        self._syncing = True
        try:
            self.preset_combo.set_active_id(self._doc.style.preset_id)
            self.col_combo.set_active_id(str(self._doc.columns))
            self.font_combo.set_active_id(self._doc.style.font_family)
            self.body_size_spin.set_value(self._doc.style.body_size_pt)
            self.line_height_spin.set_value(self._doc.style.line_height)
            self.drop_cap_spin.set_value(self._doc.style.drop_cap_span)
            self.kerning_spin.set_value(self._doc.style.kerning_offset)
            self.gutter_spin.set_value(self._doc.style.column_gutter)
            self.rule_spin.set_value(self._doc.style.rule_bar_thickness)
        finally:
            self._syncing = False
        self._update_readout()

    def _on_preset_changed(self, combo: Any) -> None:
        if self._syncing:
            return
        pid = combo.get_active_id()
        if pid in STYLE_PRESETS:
            self._doc.apply_preset(pid)
            self._page_idx = 0
            self._sync_controls_from_doc()
            self.canvas.queue_draw()

    def _on_columns_changed(self, combo: Any) -> None:
        if self._syncing:
            return
        cid = combo.get_active_id()
        if cid:
            self._doc.set_columns(int(cid))
            self._update_readout()
            self.canvas.queue_draw()

    def _on_guides_toggled(self, btn: Any) -> None:
        self._show_guides = bool(btn.get_active())
        self.canvas.queue_draw()

    def export_gem_plate(self, out_dir: Path | None = None) -> dict[str, Any]:
        from .gem_formats import export_publisher_gem_formats

        dest = out_dir or (Path.home() / ".local" / "share" / "gem-exports" / "publisher")
        return export_publisher_gem_formats(self._doc, dest)

    def _on_style_control_changed(self, *_args: Any) -> None:
        if self._syncing:
            return
        st = self._doc.style
        if self.font_combo.get_active_id():
            st.font_family = str(self.font_combo.get_active_id())
        st.body_size_pt = float(self.body_size_spin.get_value())
        st.line_height = float(self.line_height_spin.get_value())
        st.drop_cap_span = int(self.drop_cap_spin.get_value())
        st.kerning_offset = float(self.kerning_spin.get_value())
        st.column_gutter = float(self.gutter_spin.get_value())
        st.rule_bar_thickness = float(self.rule_spin.get_value())
        self._update_readout()
        self.canvas.queue_draw()

    def _update_readout(self) -> None:
        total = max(1, len(layout_document_pages(self._doc)))
        self.readout_lbl.set_text(
            f"{self._doc.style.name} | {self._doc.columns} col | "
            f"Page {self._page_idx + 1}/{total} | {len(self._doc.figures)} figures"
        )

    def _on_draw(self, widget: Any, cr: cairo.Context) -> bool:
        alloc = widget.get_allocation()
        w = max(240, int(alloc.width))
        h = max(180, int(alloc.height))
        pw = self._doc.style.page_width_pt
        ph = self._doc.style.page_height_pt
        para_count = len(_parse_paragraphs(self._doc.body_text))
        cache_key = (
            w,
            h,
            self._page_idx,
            bool(self._show_guides),
            self._doc.style.name,
            self._doc.columns,
            pw,
            ph,
            para_count,
            len(self._doc.figures),
            len(self._doc.text_frames),
            self._doc.title,
            _canonical_sha384(self._doc.body_text),
            self._doc.sha384() if hasattr(self._doc, "sha384") else id(self._doc),
        )
        if getattr(self, "_mfdb_cache_key", None) != cache_key or getattr(self, "_mfdb_surface", None) is None:
            surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, w, h)
            bcr = cairo.Context(surf)
            scale = min((float(w) - 20.0) / pw, (float(h) - 20.0) / ph)
            ox = (float(w) - pw * scale) * 0.5
            oy = (float(h) - ph * scale) * 0.5
            bcr.save()
            bcr.translate(ox, oy)
            bcr.scale(scale, scale)
            render_page(bcr, self._doc, page_idx=self._page_idx, width=pw, height=ph, show_guides=self._show_guides)
            bcr.restore()
            surf.flush()
            self._mfdb_surface = surf
            self._mfdb_cache_key = cache_key
        cr.set_source_surface(self._mfdb_surface, 0.0, 0.0)
        cr.paint()
        return True

    def _trigger_export_pdf(self) -> None:
        if self._on_export_pdf is not None:
            self._on_export_pdf(self._doc)


__all__ = [
    "CONSTITUTIONAL_FLAGS",
    "DEFAULT_PAIR_KERNS",
    "DESKTOP_PUBLISHER_CSS",
    "GEM_INLINE_COLOR_PALETTE",
    "MAX_TAB_STOPS",
    "STYLE_PRESETS",
    "SUPPORTED_HYPHEN_LANGUAGES",
    "VALID_FIGURE_FITS",
    "VALID_FIGURE_KINDS",
    "VALID_FIGURE_MODES",
    "VALID_FONT_FAMILIES",
    "VALID_LEADING_MODES",
    "VALID_PARAGRAPH_ALIGNS",
    "VALID_TAB_ALIGNS",
    "FigureFrame",
    "GemDesktopPublisherView",
    "Hyphenator",
    "InlineSpan",
    "MasterPageSpec",
    "ParagraphStyle",
    "PublisherDocument",
    "StyleSheet",
    "TabStop",
    "TextFrame",
    "bind_telemetry",
    "cm_to_pt",
    "compute_figure_placement",
    "compute_line_leading",
    "compute_tab_x",
    "evaluate_master_fields",
    "export_page_png",
    "export_pdf",
    "export_pdf_with_receipt",
    "get_style_preset",
    "hyphenate_word",
    "import_plain_text",
    "inches_to_pt",
    "layout_document_pages",
    "load_publisher_json",
    "load_stl_dictionary",
    "load_style_sheet",
    "order_linked_frames",
    "parse_inline_spans",
    "parse_tagged_paragraphs",
    "picas_points_to_pt",
    "pitch_cpi_to_pt",
    "pt_to_picas_points",
    "render_page",
    "render_page_surface",
    "resolve_master_header_footer",
    "resolve_paragraph_style",
    "save_publisher_json",
    "save_stl_dictionary",
    "save_style_sheet",
    "strip_inline_markup",
    "tracking_delta_pt",
]
