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

_CAIRO_FONT_MAP: dict[str, str] = {
    "sans": "Sans",
    "serif": "Serif",
    "mono": "Monospace",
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
    column_gutter: float = 16.0
    margin_top: float = 48.0
    margin_bottom: float = 46.0
    margin_left: float = 42.0
    margin_right: float = 42.0
    page_width_pt: float = 612.0
    page_height_pt: float = 792.0
    fold_guides: bool = False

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
        self.column_gutter = max(6.0, min(48.0, float(self.column_gutter)))
        self.page_width_pt = max(240.0, float(self.page_width_pt))
        self.page_height_pt = max(240.0, float(self.page_height_pt))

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
# FigureFrame & PublisherDocument
# ---------------------------------------------------------------------------


@dataclass
class FigureFrame:
    """Embedded Graph, Draw, or Scan frame with a text-wrap exclusion rect."""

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

    def __post_init__(self) -> None:
        if self.kind not in VALID_FIGURE_KINDS:
            self.kind = "diagram"
        self.page_idx = max(0, int(self.page_idx))
        self.w = max(24.0, float(self.w))
        self.h = max(24.0, float(self.h))
        self.wrap_padding = max(0.0, float(self.wrap_padding))

    def exclusion_rect(self) -> tuple[float, float, float, float]:
        """Return (x, y, w, h) padded exclusion box for text wrapping."""
        pad = self.wrap_padding
        return (self.x - pad, self.y - pad, self.w + 2.0 * pad, self.h + 2.0 * pad)

    def to_dict(self) -> dict[str, Any]:
        return {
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
        }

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
    """Multi-column desktop publishing document with linked text flows and figures."""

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

    def bind_telemetry(self, summary: Mapping[str, Any]) -> PublisherDocument:
        """Bind a live GEM telemetry summary and interpolate `{{key}}` tokens."""
        return bind_telemetry(self, summary)

    def to_dict(self) -> dict[str, Any]:
        return {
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
    kind: str  # heading | body | dropcap
    font_family: str
    font_size: float
    bold: bool
    column_idx: int


@dataclass
class _PageLayout:
    page_idx: int
    width: float
    height: float
    lines: list[_PlacedLine] = field(default_factory=list)
    figures: list[FigureFrame] = field(default_factory=list)


def _select_cairo_font(
    cr: cairo.Context, family: str, size_pt: float, *, bold: bool = False
) -> None:
    face = _CAIRO_FONT_MAP.get(family, "Serif")
    weight = cairo.FONT_WEIGHT_BOLD if bold else cairo.FONT_WEIGHT_NORMAL
    cr.select_font_face(face, cairo.FONT_SLANT_NORMAL, weight)
    cr.set_font_size(size_pt)


def _measure_text_width(cr: cairo.Context, text: str, kerning_offset: float) -> float:
    if not text:
        return 0.0
    ext = cr.text_extents(text)
    extra = max(0, len(text) - 1) * kerning_offset
    return float(ext.x_advance) + extra


def _draw_tracked_text(
    cr: cairo.Context, x: float, y: float, text: str, kerning_offset: float
) -> None:
    if not text:
        return
    if abs(kerning_offset) < 1e-6:
        cr.move_to(x, y)
        cr.show_text(text)
        return
    cursor_x = x
    for ch in text:
        cr.move_to(cursor_x, y)
        cr.show_text(ch)
        cursor_x += float(cr.text_extents(ch).x_advance) + kerning_offset


def _usable_span_for_band(
    col_x: float,
    col_w: float,
    band_top: float,
    band_bottom: float,
    exclusions: Sequence[tuple[float, float, float, float]],
) -> tuple[float, float] | None:
    """Compute the widest unoccluded horizontal span within a column band."""
    intervals: list[tuple[float, float]] = [(col_x, col_x + col_w)]
    for ex, ey, ew, eh in exclusions:
        if band_bottom <= ey or band_top >= ey + eh:
            continue
        ex0, ex1 = ex, ex + ew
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
    if best[1] - best[0] < 44.0:
        return None
    return best[0], best[1] - best[0]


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
    """Deterministically flow paragraphs across 1..4 linked columns and N pages."""
    style = doc.style
    page_w = float(width if width is not None else style.page_width_pt)
    page_h = float(height if height is not None else style.page_height_pt)
    cols = max(1, min(4, int(doc.columns)))

    meas_surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, 16, 16)
    cr = cairo.Context(meas_surf)

    inner_w = max(120.0, page_w - style.margin_left - style.margin_right)
    gutter = style.column_gutter if cols > 1 else 0.0
    col_w = max(56.0, (inner_w - gutter * (cols - 1)) / cols)
    col_xs = [style.margin_left + i * (col_w + gutter) for i in range(cols)]

    body_leading = style.body_size_pt * style.line_height
    subhead_size = max(style.body_size_pt + 2.0, style.heading_size_pt * 0.62)
    subhead_leading = subhead_size * 1.32

    header_bottom_p0 = style.margin_top + style.heading_size_pt * 2.15 + style.rule_bar_thickness + 14.0
    header_bottom_pn = style.margin_top + 18.0
    footer_top = page_h - style.margin_bottom - 16.0

    pages: list[_PageLayout] = []

    def _new_page(pidx: int) -> _PageLayout:
        pfigs = [f for f in doc.figures if f.page_idx == pidx]
        pg = _PageLayout(page_idx=pidx, width=page_w, height=page_h, figures=pfigs)
        pages.append(pg)
        return pg

    cur_page = _new_page(0)
    cur_col = 0
    cur_y = header_bottom_p0

    def _col_top(pidx: int) -> float:
        return header_bottom_p0 if pidx == 0 else header_bottom_pn

    def _advance_column() -> None:
        nonlocal cur_page, cur_col, cur_y
        if cur_col + 1 < cols:
            cur_col += 1
            cur_y = _col_top(cur_page.page_idx)
        else:
            cur_page = _new_page(cur_page.page_idx + 1)
            cur_col = 0
            cur_y = _col_top(cur_page.page_idx)

    blocks = _parse_paragraphs(doc.body_text)
    lead_paragraph_seen = False

    for kind, text in blocks:
        if kind == "page_break":
            cur_page = _new_page(cur_page.page_idx + 1)
            cur_col = 0
            cur_y = _col_top(cur_page.page_idx)
            continue

        if kind == "heading":
            _select_cairo_font(cr, style.heading_font_family, subhead_size, bold=True)
            words = text.split()
            line_words: list[str] = []
            for word in words:
                cand = " ".join(line_words + [word])
                if line_words and _measure_text_width(cr, cand, style.kerning_offset) > col_w:
                    if cur_y + subhead_leading > footer_top:
                        _advance_column()
                    cur_page.lines.append(
                        _PlacedLine(
                            x=col_xs[cur_col],
                            y=cur_y + subhead_size,
                            text=" ".join(line_words),
                            kind="heading",
                            font_family=style.heading_font_family,
                            font_size=subhead_size,
                            bold=True,
                            column_idx=cur_col,
                        )
                    )
                    cur_y += subhead_leading
                    line_words = [word]
                else:
                    line_words.append(word)
            if line_words:
                if cur_y + subhead_leading > footer_top:
                    _advance_column()
                cur_page.lines.append(
                    _PlacedLine(
                        x=col_xs[cur_col],
                        y=cur_y + subhead_size,
                        text=" ".join(line_words),
                        kind="heading",
                        font_family=style.heading_font_family,
                        font_size=subhead_size,
                        bold=True,
                        column_idx=cur_col,
                    )
                )
                cur_y += subhead_leading + 3.0
            continue

        # Body paragraph with optional drop-cap on the lead paragraph
        use_drop_cap = (
            not lead_paragraph_seen
            and style.drop_cap_span >= 2
            and len(text) > 1
            and text[0].isalnum()
        )
        lead_paragraph_seen = True

        drop_cap_lines_remaining = 0
        drop_cap_indent = 0.0
        working_text = text

        if use_drop_cap:
            drop_char = text[0].upper()
            working_text = text[1:].lstrip()
            drop_size = body_leading * style.drop_cap_span * 0.88
            _select_cairo_font(cr, style.heading_font_family, drop_size, bold=True)
            drop_w = float(cr.text_extents(drop_char).x_advance) + 6.0
            if cur_y + body_leading * style.drop_cap_span > footer_top:
                _advance_column()
            cur_page.lines.append(
                _PlacedLine(
                    x=col_xs[cur_col],
                    y=cur_y + drop_size * 0.92,
                    text=drop_char,
                    kind="dropcap",
                    font_family=style.heading_font_family,
                    font_size=drop_size,
                    bold=True,
                    column_idx=cur_col,
                )
            )
            drop_cap_lines_remaining = style.drop_cap_span
            drop_cap_indent = min(col_w * 0.42, drop_w)

        _select_cairo_font(cr, style.font_family, style.body_size_pt, bold=False)
        words = working_text.split()
        idx = 0
        safety_steps = 0
        max_steps = max(200, len(words) * 8 + 100)

        while idx < len(words) and safety_steps < max_steps:
            safety_steps += 1
            if cur_y + body_leading > footer_top:
                _advance_column()
                drop_cap_lines_remaining = 0
                drop_cap_indent = 0.0

            exclusions = [f.exclusion_rect() for f in cur_page.figures]
            base_x = col_xs[cur_col] + (drop_cap_indent if drop_cap_lines_remaining > 0 else 0.0)
            base_w = col_w - (drop_cap_indent if drop_cap_lines_remaining > 0 else 0.0)
            span = _usable_span_for_band(
                base_x, base_w, cur_y, cur_y + body_leading, exclusions
            )
            if span is None:
                # Skip vertically past the blocking figure exclusion rect
                blocking_bottoms = [
                    ey + eh
                    for ex, ey, ew, eh in exclusions
                    if not (cur_y + body_leading <= ey or cur_y >= ey + eh)
                    and not (ex + ew <= base_x or ex >= base_x + base_w)
                ]
                if blocking_bottoms:
                    cur_y = max(blocking_bottoms) + 2.0
                else:
                    cur_y += body_leading
                continue

            span_x, span_w = span
            line_words = []
            while idx < len(words):
                cand = " ".join(line_words + [words[idx]])
                if line_words and _measure_text_width(cr, cand, style.kerning_offset) > span_w:
                    break
                line_words.append(words[idx])
                idx += 1

            cur_page.lines.append(
                _PlacedLine(
                    x=span_x,
                    y=cur_y + style.body_size_pt,
                    text=" ".join(line_words),
                    kind="body",
                    font_family=style.font_family,
                    font_size=style.body_size_pt,
                    bold=False,
                    column_idx=cur_col,
                )
            )
            cur_y += body_leading
            if drop_cap_lines_remaining > 0:
                drop_cap_lines_remaining -= 1

        cur_y += style.body_size_pt * 0.55

    # Ensure pages containing figures beyond text pages are still rendered
    max_fig_page = max((f.page_idx for f in doc.figures), default=0)
    while len(pages) <= max_fig_page:
        _new_page(len(pages))

    return pages


# ---------------------------------------------------------------------------
# PyCairo Vector Renderer & Multi-Page PDF / PNG / JSON Exporters
# ---------------------------------------------------------------------------


def _draw_figure_frame(cr: cairo.Context, fig: FigureFrame, style: StyleSheet) -> None:
    cr.save()
    # Frame background & crisp hairline border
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

    if fig.png_bytes:
        try:
            img_surf = cairo.ImageSurface.create_from_png(io.BytesIO(fig.png_bytes))
            sx = iw / max(1, img_surf.get_width())
            sy = ih / max(1, img_surf.get_height())
            scale = min(sx, sy)
            cr.save()
            cr.translate(ix, iy)
            cr.scale(scale, scale)
            cr.set_source_surface(img_surf, 0, 0)
            cr.paint()
            cr.restore()
        except Exception:
            _draw_procedural_figure_glyph(cr, fig.kind, ix, iy, iw, ih)
    else:
        _draw_procedural_figure_glyph(cr, fig.kind, ix, iy, iw, ih)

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

    # Header & Rule Bar
    if safe_idx == 0:
        _select_cairo_font(cr, style.heading_font_family, style.heading_size_pt, bold=True)
        cr.set_source_rgb(0.067, 0.067, 0.067)
        _draw_tracked_text(
            cr,
            style.margin_left,
            style.margin_top + style.heading_size_pt,
            doc.title,
            style.kerning_offset,
        )
        sub_y = style.margin_top + style.heading_size_pt * 1.72
        if doc.subtitle or doc.author:
            _select_cairo_font(cr, style.heading_font_family, max(8.5, style.body_size_pt * 0.98), bold=False)
            cr.set_source_rgb(0.30, 0.34, 0.42)
            byline = " | ".join(p for p in (doc.subtitle, doc.author) if p)
            _draw_tracked_text(cr, style.margin_left, sub_y, byline, style.kerning_offset)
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
        cr.move_to(style.margin_left, style.margin_top + 4.0)
        cr.show_text(doc.title[:72])
        if style.rule_bar_thickness > 0:
            cr.set_source_rgb(0.20, 0.24, 0.32)
            cr.set_line_width(max(0.5, style.rule_bar_thickness * 0.5))
            cr.move_to(style.margin_left, style.margin_top + 9.0)
            cr.line_to(page_w - style.margin_right, style.margin_top + 9.0)
            cr.stroke()

    # Figures on this page
    for fig in pg.figures:
        _draw_figure_frame(cr, fig, style)

    # Flowing column lines + drop-caps
    for line in pg.lines:
        _select_cairo_font(cr, line.font_family, line.font_size, bold=line.bold)
        if line.kind == "dropcap":
            cr.set_source_rgb(0.11, 0.26, 0.62)
        elif line.kind == "heading":
            cr.set_source_rgb(0.08, 0.10, 0.14)
        else:
            cr.set_source_rgb(0.10, 0.11, 0.13)
        _draw_tracked_text(cr, line.x, line.y, line.text, style.kerning_offset)

    # Footer with rule bar & constitutional non-clinical provenance line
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
    footer_left = f"GEM Desktop Publisher | {style.preset_id} | {cols}-col | advisory_only=true | sha384:{digest_short}"
    cr.move_to(style.margin_left, page_h - style.margin_bottom + 4.0)
    cr.show_text(footer_left)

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
        cache_key = (
            w,
            h,
            self._page_idx,
            bool(self._show_guides),
            self._doc.style.name,
            self._doc.columns,
            pw,
            ph,
            len(self._doc.paragraphs),
            len(self._doc.figures),
            self._doc.title,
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
    "DESKTOP_PUBLISHER_CSS",
    "STYLE_PRESETS",
    "VALID_FIGURE_KINDS",
    "VALID_FONT_FAMILIES",
    "FigureFrame",
    "GemDesktopPublisherView",
    "PublisherDocument",
    "StyleSheet",
    "bind_telemetry",
    "export_page_png",
    "export_pdf",
    "export_pdf_with_receipt",
    "get_style_preset",
    "import_plain_text",
    "layout_document_pages",
    "load_publisher_json",
    "load_style_sheet",
    "render_page",
    "render_page_surface",
    "save_publisher_json",
    "save_style_sheet",
]
