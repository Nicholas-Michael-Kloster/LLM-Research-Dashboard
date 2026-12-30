"""Clean-Room GEM Draw Plus Vector Diagram Studio (Pillar 14: 1989 Suite).

Provides a 100% headless-testable pure-Python + PyCairo structured vector
diagram editor modeled on Digital Research GEM Draw Plus:

  - `DrawShape` supporting 8 primitives (`rect`, `circle`, `arc`, `line`,
    `polyline`, `arrow`, `connector`, `text`) with `x, y, w, h, rotation_deg,
    stroke_width, stroke_rgba, fill_rgba, layer, label`.
  - `DrawDocument` with snap-to-grid (`snap_point`), `duplicate_shape`,
    `rotate_shape`, `set_zoom(pct)` (`50..400`), `.gemdraw.json` save/load,
    and optional live GEM telemetry badge binding.
  - Pre-drawn `DRAW_SYMBOL_LIBRARY` containing 5 architectural diagrams:
      `sisters_hex`, `bicameral_chamber`, `c99_ring`, `kvm_enclave`, `drnet_node`.
  - Deterministic PyCairo renderer (`render_draw_surface`) and `export_svg` /
    `export_pdf` / `export_png` with SHA-384 provenance receipts.
  - `GemDrawStudioView`: theme-neutral GTK3 drawing canvas (zero
    `background-color` and zero hardcoded surface hexes in CSS).

Constitutional Axiom:
  measurement != evidence != belief update != action
"""
from __future__ import annotations

from dataclasses import dataclass, field
import datetime
import hashlib
import json
import math
from pathlib import Path
from typing import Any, Callable, Mapping, Sequence
from xml.sax.saxutils import escape as xml_escape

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

DRAW_STUDIO_CSS: str = """
.gem-draw-bar {
    padding: 4px 8px;
    border-bottom: 1px solid alpha(@theme_fg_color, 0.14);
}
.gem-draw-palette {
    padding: 6px;
    border-right: 1px solid alpha(@theme_fg_color, 0.14);
}
.gem-draw-btn {
    padding: 3px 8px;
    border-radius: 6px;
    border: 1px solid alpha(@theme_fg_color, 0.16);
    background: alpha(@theme_fg_color, 0.04);
    background-image: none;
    box-shadow: none;
    font-size: 11px;
}
.gem-draw-btn:hover {
    background: alpha(@theme_fg_color, 0.11);
    border-color: alpha(@theme_fg_color, 0.30);
}
.gem-draw-btn-active {
    border-color: @theme_selected_bg_color;
    background: alpha(@theme_selected_bg_color, 0.22);
    font-weight: 700;
}
.gem-draw-sec-hdr {
    font-size: 10px;
    font-weight: 700;
    opacity: 0.72;
}
.gem-draw-readout {
    padding: 4px 10px;
    border-top: 1px solid alpha(@theme_fg_color, 0.10);
    font-size: 11px;
    opacity: 0.85;
}
"""

VALID_SHAPE_KINDS: tuple[str, ...] = (
    "rect",
    "circle",
    "arc",
    "line",
    "polyline",
    "arrow",
    "connector",
    "text",
)
VALID_END_STYLES: tuple[str, ...] = ("round", "square", "arrow")
VALID_ALIGN_MODES: tuple[str, ...] = ("left", "center", "right", "top", "middle", "bottom")
DR_DRAW_VECTOR_FONTS: tuple[str, ...] = (
    "SIMPROM",
    "COMROM",
    "DUPROM",
    "TRIITA",
    "SIMGRE",
    "COMGRE",
    "GOTITA",
    "SIMSCR",
    "DUPSCR",
    "TRIPRO",
    "CYRILL",
    "MATHSYM",
)
DR_DRAW_EXTENDED_VECTOR_FONTS: tuple[str, ...] = (
    "INDROM",
    "INDITA",
    "COMSCR",
    "INDGRE",
)
ALL_DR_DRAW_VECTOR_FONTS: tuple[str, ...] = DR_DRAW_VECTOR_FONTS + DR_DRAW_EXTENDED_VECTOR_FONTS
DR_DRAW_FONT_SLOTS: tuple[str, ...] = ("DRAW.BIN", "FONTB.BIN", "FONTC.BIN")

DRAW_PAGE_LAYOUTS: dict[str, tuple[float, float]] = {
    "portrait": (612.0, 792.0),   # 8.5 x 11.0 in @ 72 pt/in
    "landscape": (792.0, 612.0),  # 11.0 x 8.5 in @ 72 pt/in
    "screen": (800.0, 520.0),     # Canonical GEM screen canvas
}
ZOOM_PRESET_LEVELS: tuple[int, ...] = (50, 100, 200, 400, 800)

MIN_ZOOM_PCT: int = 50
MAX_ZOOM_PCT: int = 800
GRID_DENSITY_MIN_SCREEN_PX: float = 4.0
DROP_SHADOW_RATIO_K: float = 0.06
DROP_SHADOW_MIN_PX: float = 3.0
KAPPA_CUBIC_CIRCLE: float = 4.0 * (math.sqrt(2.0) - 1.0) / 3.0
PIX_SCHEMA_VERSION: str = "dr.draw.pix.v1"

_DEFAULT_INK: tuple[float, float, float, float] = (0.067, 0.067, 0.067, 1.0)
_DEFAULT_PAPER_BG: tuple[float, float, float, float] = (1.0, 1.0, 1.0, 1.0)
_GEM_BLUE_FILL: tuple[float, float, float, float] = (0.114, 0.306, 0.847, 0.14)
_GEM_PINK_FILL: tuple[float, float, float, float] = (0.925, 0.282, 0.600, 0.14)


def vdi_arc_point(
    cx: float, cy: float, rx: float, ry: float, angle_deg: float
) -> tuple[float, float]:
    """Evaluate a point on an ellipse under exact GEM VDI CCW convention (`y = cy - ry*sin(a)`)."""
    rad = math.radians(float(angle_deg))
    return (float(cx) + float(rx) * math.cos(rad), float(cy) - float(ry) * math.sin(rad))


def vdi_arc_sweep_deg(start_deg: float, end_deg: float) -> float:
    """Return positive CCW angular sweep in `[0.0, 360.0]` under GEM VDI 0.1-deg arc semantics."""
    delta = float(end_deg) - float(start_deg)
    if abs(delta) >= 360.0:
        return 360.0
    if delta < 0.0:
        delta = delta % 360.0
    return delta


def vdi_angle_tenths(angle_deg: float) -> int:
    """Normalize a VDI CCW angle into 0.1-degree integer units (`0..3600`)."""
    deg = float(angle_deg)
    if abs(deg) > 1e-6 and abs(deg % 360.0) < 1e-6 and deg > 0.0:
        return 3600
    return int(round((deg % 360.0) * 10.0))


def ellipse_cubic_bezier_svg_d(cx: float, cy: float, rx: float, ry: float) -> str:
    """Return a 4-segment cubic Bezier SVG path `d` for any ellipse (`kappa = 4*(sqrt(2)-1)/3`).

    Emits zero `<ellipse>` tags while preserving exact aspect ratio for non-circular ellipses.
    """
    kx = float(rx) * KAPPA_CUBIC_CIRCLE
    ky = float(ry) * KAPPA_CUBIC_CIRCLE
    c_x, c_y, r_x, r_y = float(cx), float(cy), float(rx), float(ry)
    return (
        f"M {c_x + r_x:.2f} {c_y:.2f} "
        f"C {c_x + r_x:.2f} {c_y - ky:.2f} {c_x + kx:.2f} {c_y - r_y:.2f} {c_x:.2f} {c_y - r_y:.2f} "
        f"C {c_x - kx:.2f} {c_y - r_y:.2f} {c_x - r_x:.2f} {c_y - ky:.2f} {c_x - r_x:.2f} {c_y:.2f} "
        f"C {c_x - r_x:.2f} {c_y + ky:.2f} {c_x - kx:.2f} {c_y + r_y:.2f} {c_x:.2f} {c_y + r_y:.2f} "
        f"C {c_x + kx:.2f} {c_y + r_y:.2f} {c_x + r_x:.2f} {c_y + ky:.2f} {c_x + r_x:.2f} {c_y:.2f} Z"
    )


@dataclass
class DRDrawFontSlotTable:
    """3-slot DR Draw runtime font table (`DRAW.BIN`, `FONTB.BIN`, `FONTC.BIN`)."""

    slots: dict[str, str] = field(
        default_factory=lambda: {
            "DRAW.BIN": "SIMPROM",
            "FONTB.BIN": "COMROM",
            "FONTC.BIN": "TRIITA",
        }
    )

    def __post_init__(self) -> None:
        normalized: dict[str, str] = {
            "DRAW.BIN": "SIMPROM",
            "FONTB.BIN": "COMROM",
            "FONTC.BIN": "TRIITA",
        }
        for slot_name, font_name in dict(self.slots).items():
            sk = str(slot_name).strip().upper()
            fk = str(font_name).strip().upper()
            if sk not in DR_DRAW_FONT_SLOTS:
                raise ValueError(f"Unknown DR Draw font slot {slot_name!r}; expected one of {DR_DRAW_FONT_SLOTS}")
            if fk not in ALL_DR_DRAW_VECTOR_FONTS:
                raise ValueError(f"Unknown DR Draw font {font_name!r}; expected one of {ALL_DR_DRAW_VECTOR_FONTS}")
            normalized[sk] = fk
        self.slots = normalized

    def swap_slot(self, slot_name: str, font_name: str) -> str:
        """Hot-swap one of the 3 runtime font slots (`DRAW.BIN`, `FONTB.BIN`, `FONTC.BIN`)."""
        sk = str(slot_name).strip().upper()
        if sk not in DR_DRAW_FONT_SLOTS:
            raise ValueError(f"Unknown DR Draw font slot {slot_name!r}; expected one of {DR_DRAW_FONT_SLOTS}")
        fk = str(font_name).strip().upper()
        if fk not in ALL_DR_DRAW_VECTOR_FONTS:
            raise ValueError(f"Unknown DR Draw font {font_name!r}; expected one of {ALL_DR_DRAW_VECTOR_FONTS}")
        self.slots[sk] = fk
        return fk

    def resolve_font(self, slot_or_font: str | int) -> str:
        """Resolve a slot index (`1..3`), slot filename (`FONTB.BIN`), or direct font name."""
        if isinstance(slot_or_font, int):
            if 1 <= slot_or_font <= 3:
                return self.slots[DR_DRAW_FONT_SLOTS[slot_or_font - 1]]
            raise ValueError(f"Font slot index must be in 1..3; got {slot_or_font}")
        key = str(slot_or_font or "SIMPROM").strip().upper()
        if key in self.slots:
            return self.slots[key]
        if key in ALL_DR_DRAW_VECTOR_FONTS:
            return key
        raise ValueError(f"Unknown DR Draw font or slot {slot_or_font!r}")

    def active_fonts(self) -> dict[str, str]:
        return dict(self.slots)

    def to_dict(self) -> dict[str, str]:
        return dict(self.slots)

    @classmethod
    def from_dict(cls, data: Mapping[str, Any] | None) -> DRDrawFontSlotTable:
        if not data:
            return cls()
        return cls(slots={str(k): str(v) for k, v in data.items()})


def _sha384_bytes(data: bytes) -> str:
    return hashlib.sha384(data).hexdigest()


def _utc_now_iso() -> str:
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _rgba_to_hex(rgba: tuple[float, float, float, float]) -> str:
    r = max(0, min(255, int(round(rgba[0] * 255.0))))
    g = max(0, min(255, int(round(rgba[1] * 255.0))))
    b = max(0, min(255, int(round(rgba[2] * 255.0))))
    return f"#{r:02X}{g:02X}{b:02X}"


def _norm_rgba(val: Any, default: tuple[float, float, float, float]) -> tuple[float, float, float, float]:
    if val is None:
        return default
    seq = tuple(float(v) for v in val)
    if len(seq) == 3:
        return (seq[0], seq[1], seq[2], 1.0)
    if len(seq) >= 4:
        return (seq[0], seq[1], seq[2], seq[3])
    return default


# ---------------------------------------------------------------------------
# Snap-To-Grid & DrawShape Data Model
# ---------------------------------------------------------------------------


def snap_point(x: float, y: float, grid_px: int = 16) -> tuple[float, float]:
    """Snap a 2D point deterministically onto the nearest grid intersection."""
    g = max(1, int(grid_px))
    return (round(float(x) / g) * g, round(float(y) / g) * g)


@dataclass
class DrawShape:
    """Structured vector drawing primitive for GEM Draw Plus & DR Draw."""

    shape_id: str
    kind: str = "rect"
    x: float = 0.0
    y: float = 0.0
    w: float = 80.0
    h: float = 48.0
    rotation_deg: float = 0.0
    stroke_width: float = 1.25
    stroke_rgba: tuple[float, float, float, float] = _DEFAULT_INK
    fill_rgba: tuple[float, float, float, float] | None = None
    layer: int = 0
    label: str = ""
    points: list[tuple[float, float]] = field(default_factory=list)
    start_angle_deg: float = 0.0
    end_angle_deg: float = 180.0
    dash_pattern: list[float] = field(default_factory=list)
    font_size: float = 11.0
    drop_shadow: bool = False
    shadow_offset: tuple[float, float] | None = None
    shadow_rgba: tuple[float, float, float, float] = (0.08, 0.10, 0.14, 0.28)
    end_style: str = "round"  # round | square | arrow
    vector_font: str = ""  # optional DR Draw stroke font (e.g. SIMPROM, INDROM, MATHSYM, or FONTB.BIN)
    hollow_fill: bool = False  # True = opaque background-color mask; False + fill_rgba=None = transparent Open

    def __post_init__(self) -> None:
        if self.kind not in VALID_SHAPE_KINDS:
            raise ValueError(
                f"Invalid DrawShape kind {self.kind!r}; expected one of {VALID_SHAPE_KINDS}"
            )
        self.rotation_deg = float(self.rotation_deg) % 360.0
        self.stroke_width = max(0.25, float(self.stroke_width))
        self.stroke_rgba = _norm_rgba(self.stroke_rgba, _DEFAULT_INK)
        if self.fill_rgba is not None:
            self.fill_rgba = _norm_rgba(self.fill_rgba, _DEFAULT_INK)
        self.layer = int(self.layer)
        self.drop_shadow = bool(self.drop_shadow)
        if self.shadow_offset is not None:
            self.shadow_offset = (float(self.shadow_offset[0]), float(self.shadow_offset[1]))
        self.shadow_rgba = _norm_rgba(self.shadow_rgba, (0.08, 0.10, 0.14, 0.28))
        self.hollow_fill = bool(self.hollow_fill)
        if self.end_style not in VALID_END_STYLES:
            raise ValueError(
                f"Invalid end_style {self.end_style!r}; expected one of {VALID_END_STYLES}"
            )
        if self.vector_font:
            vf = str(self.vector_font).strip().upper()
            if vf not in ALL_DR_DRAW_VECTOR_FONTS and vf not in DR_DRAW_FONT_SLOTS:
                raise ValueError(
                    f"Unknown DR Draw vector_font {self.vector_font!r}; expected one of {ALL_DR_DRAW_VECTOR_FONTS}"
                )
            self.vector_font = vf

    def effective_shadow_offset(
        self, k: float = DROP_SHADOW_RATIO_K, min_px: float = DROP_SHADOW_MIN_PX
    ) -> tuple[float, float]:
        """Return explicit shadow offset or GEM Draw default left-down proportional offset (-k*w, +k*h)."""
        if self.shadow_offset is not None:
            return self.shadow_offset
        x0, y0, x1, y1 = self.bbox()
        bw = abs(x1 - x0) if abs(x1 - x0) > 1e-6 else abs(self.w)
        bh = abs(y1 - y0) if abs(y1 - y0) > 1e-6 else abs(self.h)
        dx = -max(float(min_px), float(k) * bw)
        dy = +max(float(min_px), float(k) * bh)
        return (dx, dy)

    @property
    def fill_mode(self) -> str:
        """Return distinct fill semantic: 'hollow' (opaque mask), 'solid' (colored fill), or 'open' (transparent)."""
        if self.hollow_fill:
            return "hollow"
        if self.fill_rgba is not None:
            return "solid"
        return "open"

    def effective_fill_rgba(
        self, background_rgba: tuple[float, float, float, float] = _DEFAULT_PAPER_BG
    ) -> tuple[float, float, float, float] | None:
        """Resolve rendered fill color: opaque background for Hollow Fill, fill_rgba for Solid, None for Open."""
        if self.hollow_fill:
            bg = _norm_rgba(background_rgba, _DEFAULT_PAPER_BG)
            return (bg[0], bg[1], bg[2], 1.0)
        return self.fill_rgba

    def bbox(self) -> tuple[float, float, float, float]:
        """Return axis-aligned bounding box (x0, y0, x1, y1)."""
        if self.points and self.kind in ("polyline", "connector"):
            xs = [p[0] for p in self.points]
            ys = [p[1] for p in self.points]
            return (min(xs), min(ys), max(xs), max(ys))
        x0, x1 = min(self.x, self.x + self.w), max(self.x, self.x + self.w)
        y0, y1 = min(self.y, self.y + self.h), max(self.y, self.y + self.h)
        return (x0, y0, x1, y1)

    def center(self) -> tuple[float, float]:
        if self.points and self.kind in ("polyline", "connector"):
            xs = [p[0] for p in self.points]
            ys = [p[1] for p in self.points]
            return ((min(xs) + max(xs)) * 0.5, (min(ys) + max(ys)) * 0.5)
        return (self.x + self.w * 0.5, self.y + self.h * 0.5)

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {
            "shape_id": self.shape_id,
            "kind": self.kind,
            "x": self.x,
            "y": self.y,
            "w": self.w,
            "h": self.h,
            "rotation_deg": self.rotation_deg,
            "stroke_width": self.stroke_width,
            "stroke_rgba": list(self.stroke_rgba),
            "fill_rgba": list(self.fill_rgba) if self.fill_rgba is not None else None,
            "layer": self.layer,
            "label": self.label,
            "points": [list(pt) for pt in self.points],
            "start_angle_deg": self.start_angle_deg,
            "end_angle_deg": self.end_angle_deg,
            "dash_pattern": list(self.dash_pattern),
            "font_size": self.font_size,
            "drop_shadow": self.drop_shadow,
            "shadow_offset": list(self.shadow_offset) if self.shadow_offset is not None else None,
            "shadow_rgba": list(self.shadow_rgba),
            "end_style": self.end_style,
            "vector_font": self.vector_font,
            "hollow_fill": self.hollow_fill,
        }
        return out

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> DrawShape:
        pts = [(float(p[0]), float(p[1])) for p in data.get("points", [])]
        fill = (
            _norm_rgba(data.get("fill_rgba"), _DEFAULT_INK)
            if data.get("fill_rgba") is not None
            else None
        )
        so_raw = data.get("shadow_offset", None)
        so = (float(so_raw[0]), float(so_raw[1])) if isinstance(so_raw, (list, tuple)) and len(so_raw) >= 2 else None
        return cls(
            shape_id=str(data.get("shape_id", "shape_0")),
            kind=str(data.get("kind", "rect")),
            x=float(data.get("x", 0.0)),
            y=float(data.get("y", 0.0)),
            w=float(data.get("w", 80.0)),
            h=float(data.get("h", 48.0)),
            rotation_deg=float(data.get("rotation_deg", 0.0)),
            stroke_width=float(data.get("stroke_width", 1.25)),
            stroke_rgba=_norm_rgba(data.get("stroke_rgba"), _DEFAULT_INK),
            fill_rgba=fill,
            layer=int(data.get("layer", 0)),
            label=str(data.get("label", "")),
            points=pts,
            start_angle_deg=float(data.get("start_angle_deg", 0.0)),
            end_angle_deg=float(data.get("end_angle_deg", 180.0)),
            dash_pattern=[float(v) for v in data.get("dash_pattern", [])],
            font_size=float(data.get("font_size", 11.0)),
            drop_shadow=bool(data.get("drop_shadow", False)),
            shadow_offset=so,
            shadow_rgba=_norm_rgba(data.get("shadow_rgba"), (0.08, 0.10, 0.14, 0.28)),
            end_style=str(data.get("end_style", "round")),
            vector_font=str(data.get("vector_font", "")),
            hollow_fill=bool(data.get("hollow_fill", False)),
        )


@dataclass
class ShapeGroup:
    """Hierarchical nested group node referencing leaf shape_ids or child group_ids."""

    group_id: str
    member_ids: list[str] = field(default_factory=list)
    parent_group_id: str = ""
    name: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "group_id": self.group_id,
            "member_ids": list(self.member_ids),
            "parent_group_id": self.parent_group_id,
            "name": self.name,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> ShapeGroup:
        return cls(
            group_id=str(data.get("group_id", "grp_0")),
            member_ids=[str(m) for m in data.get("member_ids", [])],
            parent_group_id=str(data.get("parent_group_id", "")),
            name=str(data.get("name", "")),
        )


# ---------------------------------------------------------------------------
# Pre-Drawn Architectural Symbol Library (5 Canonical Symbols)
# ---------------------------------------------------------------------------


def _build_sisters_hex(ox: float, oy: float, scale: float, layer: int, prefix: str) -> list[DrawShape]:
    cx, cy = ox + 110.0 * scale, oy + 96.0 * scale
    ring_r = 64.0 * scale
    node_d = 34.0 * scale
    shapes: list[DrawShape] = []
    outer_names = ("Gemma", "Tosi", "Mono", "Tetra", "Eliza", "Sage", "Flora", "Lumen")
    # Spokes first (lower visual clutter)
    for idx, name in enumerate(outer_names):
        ang = math.radians(idx * 45.0 - 90.0)
        nx = cx + ring_r * math.cos(ang)
        ny = cy + ring_r * math.sin(ang)
        shapes.append(
            DrawShape(
                shape_id=f"{prefix}_conn_{idx}",
                kind="connector",
                x=cx,
                y=cy,
                w=nx - cx,
                h=ny - cy,
                points=[(cx, cy), (nx, ny)],
                stroke_width=1.0,
                layer=layer,
            )
        )
        shapes.append(
            DrawShape(
                shape_id=f"{prefix}_node_{name.lower()}",
                kind="circle",
                x=nx - node_d * 0.5,
                y=ny - node_d * 0.5,
                w=node_d,
                h=node_d,
                fill_rgba=_GEM_BLUE_FILL,
                layer=layer + 1,
                label=name,
                font_size=8.5,
            )
        )
    shapes.append(
        DrawShape(
            shape_id=f"{prefix}_center_zoe",
            kind="circle",
            x=cx - node_d * 0.56,
            y=cy - node_d * 0.56,
            w=node_d * 1.12,
            h=node_d * 1.12,
            fill_rgba=_GEM_PINK_FILL,
            stroke_width=1.6,
            layer=layer + 2,
            label="Zoe",
            font_size=9.5,
        )
    )
    return shapes


def _build_bicameral_chamber(ox: float, oy: float, scale: float, layer: int, prefix: str) -> list[DrawShape]:
    w = 104.0 * scale
    h = 62.0 * scale
    gap = 56.0 * scale
    return [
        DrawShape(
            shape_id=f"{prefix}_wrapper",
            kind="rect",
            x=ox,
            y=oy,
            w=2.0 * w + gap + 32.0 * scale,
            h=h + 44.0 * scale,
            dash_pattern=[5.0, 4.0],
            stroke_width=1.0,
            layer=layer,
            label="Bicameral Guard P'",
        ),
        DrawShape(
            shape_id=f"{prefix}_ch1",
            kind="rect",
            x=ox + 16.0 * scale,
            y=oy + 24.0 * scale,
            w=w,
            h=h,
            fill_rgba=_GEM_BLUE_FILL,
            layer=layer + 1,
            label="Chamber I: Verifier",
        ),
        DrawShape(
            shape_id=f"{prefix}_ch2",
            kind="rect",
            x=ox + 16.0 * scale + w + gap,
            y=oy + 24.0 * scale,
            w=w,
            h=h,
            fill_rgba=_GEM_PINK_FILL,
            layer=layer + 1,
            label="Chamber II: Proposer",
        ),
        DrawShape(
            shape_id=f"{prefix}_arrow_fwd",
            kind="arrow",
            x=ox + 16.0 * scale + w,
            y=oy + 24.0 * scale + h * 0.35,
            w=gap,
            h=0.0,
            stroke_width=1.2,
            layer=layer + 2,
            label="gate",
        ),
        DrawShape(
            shape_id=f"{prefix}_arrow_pre",
            kind="arrow",
            x=ox + 16.0 * scale + w + gap,
            y=oy + 24.0 * scale + h * 0.72,
            w=-gap,
            h=0.0,
            stroke_width=1.2,
            layer=layer + 2,
            label="pre(s)",
        ),
    ]


def _build_c99_ring(ox: float, oy: float, scale: float, layer: int, prefix: str) -> list[DrawShape]:
    d_out = 112.0 * scale
    d_in = 68.0 * scale
    pad = (d_out - d_in) * 0.5
    return [
        DrawShape(
            shape_id=f"{prefix}_outer",
            kind="circle",
            x=ox,
            y=oy,
            w=d_out,
            h=d_out,
            fill_rgba=_GEM_BLUE_FILL,
            stroke_width=1.5,
            layer=layer,
            label="C99 Ring",
        ),
        DrawShape(
            shape_id=f"{prefix}_inner",
            kind="circle",
            x=ox + pad,
            y=oy + pad,
            w=d_in,
            h=d_in,
            fill_rgba=(1.0, 1.0, 1.0, 1.0),
            stroke_width=1.2,
            layer=layer + 1,
            label="Zero-Heap",
        ),
        DrawShape(
            shape_id=f"{prefix}_arc_active",
            kind="arc",
            x=ox + 8.0 * scale,
            y=oy + 8.0 * scale,
            w=d_out - 16.0 * scale,
            h=d_out - 16.0 * scale,
            start_angle_deg=-35.0,
            end_angle_deg=110.0,
            stroke_width=2.4,
            stroke_rgba=(0.114, 0.306, 0.847, 1.0),
            layer=layer + 2,
        ),
        DrawShape(
            shape_id=f"{prefix}_ptr_arrow",
            kind="arrow",
            x=ox + d_out + 6.0 * scale,
            y=oy + d_out * 0.5,
            w=38.0 * scale,
            h=0.0,
            layer=layer + 2,
            label="SHA-NI",
        ),
    ]


def _build_kvm_enclave(ox: float, oy: float, scale: float, layer: int, prefix: str) -> list[DrawShape]:
    w = 180.0 * scale
    h = 112.0 * scale
    return [
        DrawShape(
            shape_id=f"{prefix}_boundary",
            kind="rect",
            x=ox,
            y=oy,
            w=w,
            h=h,
            dash_pattern=[6.0, 3.0],
            stroke_width=1.4,
            layer=layer,
            label="Core-0 KVM 8086 Enclave",
        ),
        DrawShape(
            shape_id=f"{prefix}_vga",
            kind="rect",
            x=ox + 14.0 * scale,
            y=oy + 28.0 * scale,
            w=w - 28.0 * scale,
            h=36.0 * scale,
            fill_rgba=_GEM_BLUE_FILL,
            layer=layer + 1,
            label="0xB8000 VGA 80x25",
        ),
        DrawShape(
            shape_id=f"{prefix}_gate",
            kind="rect",
            x=ox + 14.0 * scale,
            y=oy + 72.0 * scale,
            w=w - 28.0 * scale,
            h=26.0 * scale,
            fill_rgba=_GEM_PINK_FILL,
            layer=layer + 1,
            label="Halbwachs Syscall Gate",
        ),
    ]


def _build_drnet_node(ox: float, oy: float, scale: float, layer: int, prefix: str) -> list[DrawShape]:
    w = 120.0 * scale
    h = 56.0 * scale
    return [
        DrawShape(
            shape_id=f"{prefix}_host",
            kind="rect",
            x=ox,
            y=oy,
            w=w,
            h=h,
            fill_rgba=_GEM_BLUE_FILL,
            stroke_width=1.4,
            layer=layer,
            label="DR-Net Node",
        ),
        DrawShape(
            shape_id=f"{prefix}_led",
            kind="circle",
            x=ox + w - 18.0 * scale,
            y=oy + 8.0 * scale,
            w=10.0 * scale,
            h=10.0 * scale,
            fill_rgba=(0.114, 0.306, 0.847, 0.9),
            layer=layer + 1,
        ),
        DrawShape(
            shape_id=f"{prefix}_bus",
            kind="polyline",
            x=ox,
            y=oy + h + 18.0 * scale,
            w=w,
            h=18.0 * scale,
            points=[
                (ox + w * 0.5, oy + h),
                (ox + w * 0.5, oy + h + 20.0 * scale),
                (ox - 24.0 * scale, oy + h + 20.0 * scale),
                (ox + w + 24.0 * scale, oy + h + 20.0 * scale),
            ],
            stroke_width=1.5,
            layer=layer,
        ),
        DrawShape(
            shape_id=f"{prefix}_pkt",
            kind="arrow",
            x=ox + w,
            y=oy + h * 0.5,
            w=36.0 * scale,
            h=0.0,
            layer=layer + 1,
            label="IPC",
        ),
    ]


DRAW_SYMBOL_LIBRARY: dict[str, dict[str, Any]] = {
    "sisters_hex": {
        "name": "9-Sister Honeycomb Hex",
        "description": "Flat-topped 9-Sister Honeycomb council centered on Zoe (0,0).",
        "builder": _build_sisters_hex,
    },
    "bicameral_chamber": {
        "name": "Bicameral Chamber",
        "description": "Chamber I deterministic verifier paired with Chamber II proposer.",
        "builder": _build_bicameral_chamber,
    },
    "c99_ring": {
        "name": "Zero-Heap C99 Ring",
        "description": "Zero-heap lockstep C99 ring buffer with SHA-NI seal pointer.",
        "builder": _build_c99_ring,
    },
    "kvm_enclave": {
        "name": "KVM 8086 Enclave",
        "description": "Core-0 real-mode 8086 enclave with 0xB8000 VGA and Halbwachs gate.",
        "builder": _build_kvm_enclave,
    },
    "drnet_node": {
        "name": "DR-Net Node",
        "description": "Digital Research DR-Net / FlexOS distributed IPC node.",
        "builder": _build_drnet_node,
    },
}


def instantiate_symbol(
    symbol_name: str,
    x: float = 48.0,
    y: float = 48.0,
    *,
    scale: float = 1.0,
    layer: int = 0,
    prefix: str | None = None,
) -> list[DrawShape]:
    """Instantiate one of the 5 pre-drawn architectural symbols into DrawShapes."""
    if symbol_name not in DRAW_SYMBOL_LIBRARY:
        raise KeyError(
            f"Unknown symbol {symbol_name!r}; expected one of {tuple(DRAW_SYMBOL_LIBRARY.keys())}"
        )
    builder = DRAW_SYMBOL_LIBRARY[symbol_name]["builder"]
    return list(builder(float(x), float(y), max(0.25, float(scale)), int(layer), prefix or symbol_name))


# ---------------------------------------------------------------------------
# DrawDocument & Editing Operations
# ---------------------------------------------------------------------------


@dataclass
class DrawDocument:
    """Structured vector drawing document supporting snap-to-grid, layers, layouts & zoom."""

    title: str = "GEM Draw Plus Diagram"
    width: float = 800.0
    height: float = 520.0
    grid_px: int = 16
    snap_enabled: bool = True
    zoom_pct: int = 100
    layout_mode: str = "screen"  # portrait | landscape | screen
    background_rgba: tuple[float, float, float, float] = _DEFAULT_PAPER_BG
    font_slots: DRDrawFontSlotTable = field(default_factory=DRDrawFontSlotTable)
    shapes: list[DrawShape] = field(default_factory=list)
    groups: list[ShapeGroup] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        self.grid_px = max(2, int(self.grid_px))
        self.zoom_pct = max(MIN_ZOOM_PCT, min(MAX_ZOOM_PCT, int(self.zoom_pct)))
        lm = str(self.layout_mode or "screen").strip().lower()
        if lm not in DRAW_PAGE_LAYOUTS:
            raise ValueError(f"Invalid layout_mode {self.layout_mode!r}; expected one of {tuple(DRAW_PAGE_LAYOUTS.keys())}")
        self.layout_mode = lm
        self.background_rgba = _norm_rgba(self.background_rgba, _DEFAULT_PAPER_BG)
        if not isinstance(self.font_slots, DRDrawFontSlotTable):
            self.font_slots = DRDrawFontSlotTable.from_dict(self.font_slots)

    def effective_snap_enabled(self, min_grid_screen_px: float = GRID_DENSITY_MIN_SCREEN_PX) -> bool:
        """GRID density guard: auto-disable SNAP when zoomed-out grid spacing falls below threshold."""
        return is_snap_active_for_zoom(self, min_grid_screen_px=min_grid_screen_px)

    def set_layout_mode(self, mode: str) -> tuple[float, float]:
        """Switch document between DR Draw 3-mode LAYOUT presets (`portrait`, `landscape`, `screen`)."""
        return set_layout_mode(self, mode)

    def zoom_full(self, viewport_w: float, viewport_h: float, *, padding: float = 0.0) -> dict[str, Any]:
        """Apply DR Draw ZOOM FULL proportional auto-centering (`s_fit = min(W_L/W_doc, H_L/H_doc)`)."""
        res = compute_zoom_full(self, viewport_w, viewport_h, padding=padding)
        self.zoom_pct = res["zoom_pct"]
        return res

    def select_in_box(
        self, x0: float, y0: float, x1: float, y1: float, *, return_tier: bool = False
    ) -> list[DrawShape] | tuple[list[DrawShape], int]:
        """Execute DR Draw 3-Tier Shared-Extents SELECT cascade inside `(x0, y0, x1, y1)`."""
        return select_in_box(self, x0, y0, x1, y1, return_tier=return_tier)

    def snap_point(self, x: float, y: float, grid_px: int | None = None) -> tuple[float, float]:
        return snap_point(x, y, self.grid_px if grid_px is None else grid_px)

    def _find_shape(self, shape_ref: str | int) -> DrawShape:
        if isinstance(shape_ref, int):
            return self.shapes[shape_ref]
        for sh in self.shapes:
            if sh.shape_id == shape_ref:
                return sh
        raise KeyError(f"DrawShape {shape_ref!r} not found")

    def add_shape(self, shape: DrawShape, *, snap: bool | None = None) -> DrawShape:
        use_snap = self.effective_snap_enabled() if snap is None else snap
        if use_snap:
            shape.x, shape.y = self.snap_point(shape.x, shape.y)
            if shape.points:
                shape.points = [self.snap_point(px, py) for px, py in shape.points]
        self.shapes.append(shape)
        return shape

    def insert_symbol(
        self,
        symbol_name: str,
        x: float = 48.0,
        y: float = 48.0,
        *,
        scale: float = 1.0,
        layer: int = 0,
    ) -> list[DrawShape]:
        sx, sy = self.snap_point(x, y) if self.effective_snap_enabled() else (float(x), float(y))
        prefix = f"{symbol_name}_{len(self.shapes) + 1}"
        created = instantiate_symbol(symbol_name, sx, sy, scale=scale, layer=layer, prefix=prefix)
        self.shapes.extend(created)
        return created

    def duplicate_shape(
        self, shape_ref: str | int, *, dx: float = 24.0, dy: float = 24.0
    ) -> DrawShape:
        return duplicate_shape(self, shape_ref, dx=dx, dy=dy)

    def rotate_shape(self, shape_ref: str | int, delta_deg: float) -> DrawShape:
        return rotate_shape(self, shape_ref, delta_deg)

    def set_zoom(self, pct: int) -> int:
        return set_zoom(self, pct)

    def bind_telemetry(self, summary: Mapping[str, Any]) -> DrawDocument:
        snap = dict(summary or {})
        self.metadata["telemetry"] = snap
        badge_id = "__telemetry_badge__"
        self.shapes = [s for s in self.shapes if s.shape_id != badge_id]
        sid = snap.get("session_id", "standby")
        n_ev = snap.get("events", 0)
        self.shapes.append(
            DrawShape(
                shape_id=badge_id,
                kind="text",
                x=16.0,
                y=self.height - 20.0,
                w=320.0,
                h=16.0,
                layer=99,
                label=f"Telemetry: session={sid} | events={n_ev} | advisory_only=true",
                font_size=9.5,
            )
        )
        return self

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {
            "schema": "gem.draw.doc.v1",
            "title": self.title,
            "width": self.width,
            "height": self.height,
            "grid_px": self.grid_px,
            "snap_enabled": self.snap_enabled,
            "zoom_pct": self.zoom_pct,
            "layout_mode": self.layout_mode,
            "background_rgba": list(self.background_rgba),
            "font_slots": self.font_slots.to_dict(),
            "shapes": [s.to_dict() for s in self.shapes],
            "metadata": dict(self.metadata),
            "constitutional_flags": dict(CONSTITUTIONAL_FLAGS),
        }
        if self.groups:
            out["groups"] = [g.to_dict() for g in self.groups]
        return out

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> DrawDocument:
        return cls(
            title=str(data.get("title", "GEM Draw Plus Diagram")),
            width=float(data.get("width", 800.0)),
            height=float(data.get("height", 520.0)),
            grid_px=int(data.get("grid_px", 16)),
            snap_enabled=bool(data.get("snap_enabled", True)),
            zoom_pct=int(data.get("zoom_pct", 100)),
            layout_mode=str(data.get("layout_mode", "screen")),
            background_rgba=_norm_rgba(data.get("background_rgba"), _DEFAULT_PAPER_BG),
            font_slots=DRDrawFontSlotTable.from_dict(data.get("font_slots")),
            shapes=[DrawShape.from_dict(s) for s in data.get("shapes", []) if isinstance(s, Mapping)],
            groups=[ShapeGroup.from_dict(g) for g in data.get("groups", []) if isinstance(g, Mapping)],
            metadata=dict(data.get("metadata", {})),
        )

    def save(self, path: str | Path) -> dict[str, Any]:
        return save_draw_json(self, path)

    @classmethod
    def load(cls, path: str | Path) -> DrawDocument:
        return load_draw_json(path)

    def export_gem(self, path: str | Path) -> dict[str, Any]:
        return export_gem(self, path)

    @classmethod
    def import_gem(cls, path: str | Path) -> DrawDocument:
        return import_gem_document(path)


def duplicate_shape(
    doc: DrawDocument, shape_ref: str | int, *, dx: float = 24.0, dy: float = 24.0
) -> DrawShape:
    """Duplicate an existing DrawShape with an offset and unique shape_id."""
    src = doc._find_shape(shape_ref)
    existing_ids = {s.shape_id for s in doc.shapes}
    idx = 1
    new_id = f"{src.shape_id}_copy{idx}"
    while new_id in existing_ids:
        idx += 1
        new_id = f"{src.shape_id}_copy{idx}"

    nx = src.x + float(dx)
    ny = src.y + float(dy)
    pts = [(px + float(dx), py + float(dy)) for px, py in src.points]
    if doc.snap_enabled:
        nx, ny = doc.snap_point(nx, ny)
        pts = [doc.snap_point(px, py) for px, py in pts]

    clone = DrawShape.from_dict(src.to_dict())
    clone.shape_id = new_id
    clone.x = nx
    clone.y = ny
    clone.points = pts
    doc.shapes.append(clone)
    return clone


def rotate_shape(doc: DrawDocument, shape_ref: str | int, delta_deg: float) -> DrawShape:
    """Rotate a DrawShape by `delta_deg` degrees modulo 360."""
    sh = doc._find_shape(shape_ref)
    sh.rotation_deg = (sh.rotation_deg + float(delta_deg)) % 360.0
    return sh


def set_zoom(doc: DrawDocument, pct: int) -> int:
    """Set DrawDocument zoom percentage clamped to `50..800`."""
    doc.zoom_pct = max(MIN_ZOOM_PCT, min(MAX_ZOOM_PCT, int(pct)))
    return doc.zoom_pct


def set_layout_mode(doc: DrawDocument, mode: str) -> tuple[float, float]:
    """Set DR Draw 3-mode LAYOUT (`portrait` 8.5x11, `landscape` 11x8.5, `screen`)."""
    lm = str(mode or "screen").strip().lower()
    if lm not in DRAW_PAGE_LAYOUTS:
        raise ValueError(f"Invalid layout_mode {mode!r}; expected one of {tuple(DRAW_PAGE_LAYOUTS.keys())}")
    w, h = DRAW_PAGE_LAYOUTS[lm]
    doc.layout_mode = lm
    doc.width = w
    doc.height = h
    return (w, h)


def is_snap_active_for_zoom(
    doc: DrawDocument, *, min_grid_screen_px: float = GRID_DENSITY_MIN_SCREEN_PX
) -> bool:
    """GRID density guard: auto-disable SNAP when zoomed-out grid spacing is below `min_grid_screen_px`."""
    if not doc.snap_enabled:
        return False
    screen_spacing = float(doc.grid_px) * (float(doc.zoom_pct) / 100.0)
    return screen_spacing >= float(min_grid_screen_px)


def compute_zoom_full(
    doc: DrawDocument,
    viewport_w: float,
    viewport_h: float,
    *,
    padding: float = 0.0,
) -> dict[str, Any]:
    """Compute DR Draw ZOOM FULL proportional auto-centering (`s_fit = min(W_L/W_doc, H_L/H_doc)`)."""
    w_l = max(1.0, float(viewport_w) - 2.0 * max(0.0, float(padding)))
    h_l = max(1.0, float(viewport_h) - 2.0 * max(0.0, float(padding)))
    w_doc = max(1.0, float(doc.width))
    h_doc = max(1.0, float(doc.height))
    s_fit = min(w_l / w_doc, h_l / h_doc)
    zoom_pct = max(MIN_ZOOM_PCT, min(MAX_ZOOM_PCT, int(round(s_fit * 100.0))))
    fitted_w = w_doc * s_fit
    fitted_h = h_doc * s_fit
    offset_x = (float(viewport_w) - fitted_w) * 0.5
    offset_y = (float(viewport_h) - fitted_h) * 0.5
    return {
        "s_fit": s_fit,
        "zoom_pct": zoom_pct,
        "fitted_width": fitted_w,
        "fitted_height": fitted_h,
        "offset_x": offset_x,
        "offset_y": offset_y,
    }


def compute_11x17_tiling(
    doc: DrawDocument,
    *,
    overlap_pt: float = 18.0,
    sheet_w: float = 612.0,
    sheet_h: float = 792.0,
) -> list[dict[str, Any]]:
    """Compute 4-sheet (2x2) 11x17 tiling layout over standard 8.5x11 letter sheets with overlap."""
    ov = max(0.0, float(overlap_pt))
    sw = max(72.0, float(sheet_w))
    sh = max(72.0, float(sheet_h))
    # Total tiled area is 2x2 sheets covering 11x17 (or scaled to doc bounds)
    half_w = max(sw - ov, float(doc.width) * 0.5)
    half_h = max(sh - ov, float(doc.height) * 0.5)
    tiles: list[dict[str, Any]] = []
    idx = 1
    for row in range(2):
        for col in range(2):
            x0 = max(0.0, col * (half_w - ov))
            y0 = max(0.0, row * (half_h - ov))
            tw = min(sw, max(1.0, float(doc.width) - x0)) if x0 < doc.width else sw
            th = min(sh, max(1.0, float(doc.height) - y0)) if y0 < doc.height else sh
            tiles.append(
                {
                    "sheet_index": idx,
                    "sheet_id": f"sheet_{row + 1}_{col + 1}",
                    "row": row,
                    "col": col,
                    "rect": (round(x0, 2), round(y0, 2), round(tw, 2), round(th, 2)),
                    "sheet_size_pt": (sw, sh),
                    "overlap_pt": ov,
                    "crop_marks": [
                        (round(x0, 2), round(y0, 2)),
                        (round(x0 + tw, 2), round(y0, 2)),
                        (round(x0, 2), round(y0 + th, 2)),
                        (round(x0 + tw, 2), round(y0 + th, 2)),
                    ],
                }
            )
            idx += 1
    return tiles


def _shape_geometric_vertices(sh: DrawShape) -> list[tuple[float, float]]:
    if sh.points and sh.kind in ("polyline", "connector"):
        return list(sh.points)
    if sh.kind in ("line", "arrow"):
        return [(sh.x, sh.y), (sh.x + sh.w, sh.y + sh.h)]
    if sh.kind == "arc":
        rx, ry = max(1.0, abs(sh.w) * 0.5), max(1.0, abs(sh.h) * 0.5)
        cx, cy = sh.x + rx, sh.y + ry
        sweep = vdi_arc_sweep_deg(sh.start_angle_deg, sh.end_angle_deg)
        verts = [
            vdi_arc_point(cx, cy, rx, ry, sh.start_angle_deg),
            vdi_arc_point(cx, cy, rx, ry, sh.start_angle_deg + sweep * 0.5),
            vdi_arc_point(cx, cy, rx, ry, sh.start_angle_deg + sweep),
        ]
        if sh.fill_rgba is not None or sh.hollow_fill:
            verts.append((cx, cy))
        return verts
    if sh.kind == "circle":
        rx, ry = max(1.0, abs(sh.w) * 0.5), max(1.0, abs(sh.h) * 0.5)
        cx, cy = sh.x + rx, sh.y + ry
        return [(cx + rx, cy), (cx - rx, cy), (cx, cy + ry), (cx, cy - ry), (cx, cy)]
    x0, y0, x1, y1 = sh.bbox()
    mx, my = 0.5 * (x0 + x1), 0.5 * (y0 + y1)
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1), (mx, y0), (mx, y1), (x0, my), (x1, my)]


def select_in_box(
    doc: DrawDocument,
    x0: float,
    y0: float,
    x1: float,
    y1: float,
    *,
    return_tier: bool = False,
) -> list[DrawShape] | tuple[list[DrawShape], int]:
    """DR Draw 3-Tier Shared-Extents SELECT cascade with deterministic first-drawn tie-break.

      Tier 1: Entire element bounding box strictly enclosed inside selection box.
      Tier 2: At least one bounding-extent corner enclosed inside selection box.
      Tier 3: At least one geometric vertex of the element enclosed inside selection box.
    """
    bx0, bx1 = min(float(x0), float(x1)), max(float(x0), float(x1))
    by0, by1 = min(float(y0), float(y1)), max(float(y0), float(y1))

    def _in_box(px: float, py: float) -> bool:
        return bx0 <= px <= bx1 and by0 <= py <= by1

    tier1: list[DrawShape] = []
    tier2: list[DrawShape] = []
    tier3: list[DrawShape] = []

    for sh in doc.shapes:
        sx0, sy0, sx1, sy1 = sh.bbox()
        if bx0 <= sx0 and sx1 <= bx1 and by0 <= sy0 and sy1 <= by1:
            tier1.append(sh)
            continue
        corners = ((sx0, sy0), (sx1, sy0), (sx1, sy1), (sx0, sy1))
        if any(_in_box(cx, cy) for cx, cy in corners):
            tier2.append(sh)
            continue
        if any(_in_box(vx, vy) for vx, vy in _shape_geometric_vertices(sh)):
            tier3.append(sh)

    if tier1:
        return (tier1, 1) if return_tier else tier1
    if tier2:
        return (tier2, 2) if return_tier else tier2
    if tier3:
        return (tier3, 3) if return_tier else tier3
    return ([], 0) if return_tier else []


def export_pix(
    doc: DrawDocument,
    out_path: str | Path,
    *,
    viewport_rect: tuple[float, float, float, float] | None = None,
    active_tool: str = "rect",
) -> dict[str, Any]:
    """Serialize a DrawDocument + retained viewport/font-slot/layout state into DR Draw `.PIX` format."""
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    vp = (
        [float(v) for v in viewport_rect]
        if viewport_rect is not None
        else [0.0, 0.0, float(doc.width), float(doc.height)]
    )
    body = {
        "schema": PIX_SCHEMA_VERSION,
        "saved_utc": _utc_now_iso(),
        "document": doc.to_dict(),
        "retained_view": {
            "layout_mode": doc.layout_mode,
            "zoom_pct": doc.zoom_pct,
            "grid_px": doc.grid_px,
            "snap_enabled": doc.snap_enabled,
            "effective_snap": doc.effective_snap_enabled(),
            "viewport_rect": vp,
            "active_tool": str(active_tool or "rect"),
            "font_slots": doc.font_slots.to_dict(),
        },
        "constitutional_flags": dict(CONSTITUTIONAL_FLAGS),
    }
    body_canonical = json.dumps(body, sort_keys=True, separators=(",", ":")).encode("utf-8")
    body_sha384 = _sha384_bytes(body_canonical)
    envelope = {**body, "integrity_sha384": body_sha384}
    raw = (json.dumps(envelope, indent=2, sort_keys=True) + "\n").encode("utf-8")
    out.write_bytes(raw)
    return {
        "path": str(out),
        "format": "pix",
        "bytes": len(raw),
        "sha384": _sha384_bytes(raw),
        "integrity_sha384": body_sha384,
        "constitutional_flags": dict(CONSTITUTIONAL_FLAGS),
    }


def import_pix(path_or_bytes: str | Path | bytes) -> DrawDocument:
    """Load and SHA-384 verify a DR Draw `.PIX` retained-view file back into a DrawDocument."""
    raw = (
        bytes(path_or_bytes)
        if isinstance(path_or_bytes, (bytes, bytearray))
        else Path(path_or_bytes).read_bytes()
    )
    parsed = json.loads(raw.decode("utf-8"))
    if parsed.get("schema") != PIX_SCHEMA_VERSION:
        raise ValueError(f"Unsupported .PIX schema {parsed.get('schema')!r}")
    expected_sha = str(parsed.get("integrity_sha384") or "")
    body = {k: v for k, v in parsed.items() if k != "integrity_sha384"}
    actual_sha = _sha384_bytes(json.dumps(body, sort_keys=True, separators=(",", ":")).encode("utf-8"))
    if expected_sha != actual_sha:
        raise ValueError("SHA-384 integrity verification failed for .PIX retained-view file")
    doc = DrawDocument.from_dict(body["document"])
    rv = dict(body.get("retained_view") or {})
    if "layout_mode" in rv and rv["layout_mode"] in DRAW_PAGE_LAYOUTS:
        doc.layout_mode = str(rv["layout_mode"])
    if "zoom_pct" in rv:
        doc.set_zoom(int(rv["zoom_pct"]))
    if "font_slots" in rv:
        doc.font_slots = DRDrawFontSlotTable.from_dict(rv["font_slots"])
    doc.metadata["pix_view"] = rv
    return doc


def save_draw_json(doc: DrawDocument, path: str | Path) -> dict[str, Any]:
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    payload = doc.to_dict()
    payload["saved_utc"] = _utc_now_iso()
    raw = (json.dumps(payload, indent=2, sort_keys=True) + "\n").encode("utf-8")
    out.write_bytes(raw)
    return {
        "path": str(out),
        "format": "gemdraw.json",
        "bytes": len(raw),
        "sha384": _sha384_bytes(raw),
        "constitutional_flags": dict(CONSTITUTIONAL_FLAGS),
    }


def load_draw_json(path: str | Path) -> DrawDocument:
    return DrawDocument.from_dict(json.loads(Path(path).read_text(encoding="utf-8")))


# ---------------------------------------------------------------------------
# GEM Draw Plus Tier-3 Operations: Nested Grouping, Align, Distribute, Flip,
# Z-Order, Dual-Window Clipboard, Panner Minimap, & 12 DR Draw Stroke Fonts
# ---------------------------------------------------------------------------


def _shift_shape(sh: DrawShape, dx: float, dy: float) -> None:
    sh.x += float(dx)
    sh.y += float(dy)
    if sh.points:
        sh.points = [(px + float(dx), py + float(dy)) for px, py in sh.points]


def _find_group(doc: DrawDocument, group_id: str) -> ShapeGroup:
    for g in doc.groups:
        if g.group_id == group_id:
            return g
    raise KeyError(f"ShapeGroup {group_id!r} not found")


def resolve_group_leaf_shapes(doc: DrawDocument, group_id: str) -> list[DrawShape]:
    """Recursively resolve all leaf DrawShapes belonging to `group_id`."""
    group_map = {g.group_id: g for g in doc.groups}
    shape_map = {s.shape_id: s for s in doc.shapes}
    if group_id not in group_map:
        raise KeyError(f"ShapeGroup {group_id!r} not found")

    visited_groups: set[str] = set()
    seen_shapes: set[str] = set()
    leaves: list[DrawShape] = []

    def _walk(gid: str) -> None:
        if gid in visited_groups or gid not in group_map:
            return
        visited_groups.add(gid)
        for mid in group_map[gid].member_ids:
            if mid in group_map:
                _walk(mid)
            elif mid in shape_map and mid not in seen_shapes:
                seen_shapes.add(mid)
                leaves.append(shape_map[mid])

    _walk(group_id)
    return leaves


def group_shapes(
    doc: DrawDocument,
    member_ids: Sequence[str],
    *,
    group_id: str | None = None,
    name: str = "",
) -> ShapeGroup:
    """Create a nested ShapeGroup containing shape_ids and/or child group_ids."""
    unique_members = list(dict.fromkeys(str(m) for m in member_ids))
    if len(unique_members) < 2:
        raise ValueError("group_shapes requires at least 2 distinct member IDs")
    valid_ids = {s.shape_id for s in doc.shapes} | {g.group_id for g in doc.groups}
    missing = [m for m in unique_members if m not in valid_ids]
    if missing:
        raise KeyError(f"Unknown member IDs for group_shapes: {missing}")

    existing_gids = {g.group_id for g in doc.groups} | {s.shape_id for s in doc.shapes}
    if group_id:
        gid = str(group_id)
        if gid in existing_gids:
            raise ValueError(f"group_id {gid!r} already exists in document")
    else:
        idx = len(doc.groups) + 1
        gid = f"group_{idx}"
        while gid in existing_gids:
            idx += 1
            gid = f"group_{idx}"

    grp = ShapeGroup(group_id=gid, member_ids=unique_members, parent_group_id="", name=name or gid)
    for child in doc.groups:
        if child.group_id in unique_members:
            child.parent_group_id = gid
    doc.groups.append(grp)
    return grp


def ungroup_shapes(doc: DrawDocument, group_id: str) -> list[str]:
    """Dissolve one group level while preserving nested child groups intact."""
    grp = _find_group(doc, group_id)
    released = list(grp.member_ids)
    parent_gid = grp.parent_group_id

    for child in doc.groups:
        if child.parent_group_id == group_id:
            child.parent_group_id = parent_gid

    if parent_gid:
        for parent in doc.groups:
            if parent.group_id == parent_gid:
                new_members: list[str] = []
                for mid in parent.member_ids:
                    if mid == group_id:
                        new_members.extend(released)
                    else:
                        new_members.append(mid)
                parent.member_ids = list(dict.fromkeys(new_members))
                break

    doc.groups = [g for g in doc.groups if g.group_id != group_id]
    return released


def move_group(doc: DrawDocument, group_id: str, dx: float, dy: float) -> list[DrawShape]:
    """Translate every leaf shape in a (possibly nested) group by `(dx, dy)`."""
    leaves = resolve_group_leaf_shapes(doc, group_id)
    for sh in leaves:
        _shift_shape(sh, dx, dy)
    return leaves


def scale_group(
    doc: DrawDocument,
    group_id: str,
    sx: float,
    sy: float | None = None,
    *,
    anchor: tuple[float, float] | None = None,
    uniform: bool = False,
) -> list[DrawShape]:
    """Scale every leaf shape in a (possibly nested) group around `anchor` (or group center).

    Enforces DR Draw aspect-locked text scaling (`scale_text_uniform = min(|sx|, |sy|)`)
    so `text` shapes scale `font_size`, `w`, and `h` proportionally without glyph distortion.
    """
    leaves = resolve_group_leaf_shapes(doc, group_id)
    if not leaves:
        return []
    scale_x = float(sx)
    scale_y = float(sx if sy is None else sy)
    if uniform:
        mag = min(abs(scale_x), abs(scale_y))
        scale_x = math.copysign(mag, scale_x) if scale_x != 0.0 else 0.0
        scale_y = math.copysign(mag, scale_y) if scale_y != 0.0 else 0.0
    boxes = [s.bbox() for s in leaves]
    if anchor is None:
        ax = 0.5 * (min(b[0] for b in boxes) + max(b[2] for b in boxes))
        ay = 0.5 * (min(b[1] for b in boxes) + max(b[3] for b in boxes))
    else:
        ax, ay = float(anchor[0]), float(anchor[1])
    text_uniform = min(abs(scale_x), abs(scale_y))
    for sh in leaves:
        sh.x = ax + (sh.x - ax) * scale_x
        sh.y = ay + (sh.y - ay) * scale_y
        if sh.kind == "text":
            sh.w *= text_uniform
            sh.h *= text_uniform
            sh.font_size = max(1.0, sh.font_size * text_uniform)
        else:
            sh.w *= scale_x
            sh.h *= scale_y
        if sh.points:
            sh.points = [(ax + (px - ax) * scale_x, ay + (py - ay) * scale_y) for px, py in sh.points]
    return leaves


def box_fit_text_scale(
    shape: DrawShape, x0: float, y0: float, x1: float, y1: float
) -> DrawShape:
    """DR Draw 2-corner aspect-locked text SCALE fitting `shape` inside `(x0, y0)-(x1, y1)`."""
    bx0, bx1 = min(float(x0), float(x1)), max(float(x0), float(x1))
    by0, by1 = min(float(y0), float(y1)), max(float(y0), float(y1))
    bw = max(1e-6, bx1 - bx0)
    bh = max(1e-6, by1 - by0)
    sw = abs(shape.w) if abs(shape.w) > 1e-6 else max(1.0, len(shape.label or "A") * shape.font_size * 0.62)
    sh_h = abs(shape.h) if abs(shape.h) > 1e-6 else max(1.0, shape.font_size)
    s = min(bw / sw, bh / sh_h)
    shape.w = sw * s
    shape.h = sh_h * s
    shape.font_size = max(1.0, shape.font_size * s)
    shape.x = bx0 + (bw - shape.w) * 0.5
    shape.y = by0 + (bh - shape.h) * 0.5
    return shape


def scale_markers_spacing_only(
    shapes: Sequence[DrawShape],
    anchor: tuple[float, float],
    sx: float,
    sy: float | None = None,
    *,
    uniform: bool = False,
) -> list[DrawShape]:
    """Scale marker/element center spacing around `anchor` WITHOUT distorting glyph dimensions."""
    scale_x = float(sx)
    scale_y = float(sx if sy is None else sy)
    if uniform:
        mag = min(abs(scale_x), abs(scale_y))
        scale_x = math.copysign(mag, scale_x) if scale_x != 0.0 else 0.0
        scale_y = math.copysign(mag, scale_y) if scale_y != 0.0 else 0.0
    ax, ay = float(anchor[0]), float(anchor[1])
    out = list(shapes)
    for sh in out:
        cx, cy = sh.center()
        ncx = ax + (cx - ax) * scale_x
        ncy = ay + (cy - ay) * scale_y
        _shift_shape(sh, ncx - cx, ncy - cy)
    return out


def recolor_group(
    doc: DrawDocument,
    group_id: str,
    *,
    stroke_rgba: tuple[float, float, float, float] | None = None,
    fill_rgba: tuple[float, float, float, float] | None = None,
    clear_fill: bool = False,
) -> list[DrawShape]:
    """Update stroke and/or fill color across all leaf shapes in a nested group."""
    leaves = resolve_group_leaf_shapes(doc, group_id)
    for sh in leaves:
        if stroke_rgba is not None:
            sh.stroke_rgba = _norm_rgba(stroke_rgba, _DEFAULT_INK)
        if clear_fill:
            sh.fill_rgba = None
        elif fill_rgba is not None:
            sh.fill_rgba = _norm_rgba(fill_rgba, _DEFAULT_INK)
    return leaves


def align_shapes(
    doc: DrawDocument, shape_ids: Sequence[str], mode: str
) -> list[DrawShape]:
    """6-way alignment (`left`, `center`, `right`, `top`, `middle`, `bottom`) across selected shapes."""
    m = str(mode).strip().lower()
    if m not in VALID_ALIGN_MODES:
        raise ValueError(f"Invalid align mode {mode!r}; expected one of {VALID_ALIGN_MODES}")
    targets = [doc._find_shape(sid) for sid in shape_ids]
    if len(targets) < 2:
        return targets
    boxes = [sh.bbox() for sh in targets]
    min_x = min(b[0] for b in boxes)
    max_x = max(b[2] for b in boxes)
    min_y = min(b[1] for b in boxes)
    max_y = max(b[3] for b in boxes)
    mid_x = 0.5 * (min_x + max_x)
    mid_y = 0.5 * (min_y + max_y)

    for sh, (x0, y0, x1, y1) in zip(targets, boxes):
        dx = dy = 0.0
        if m == "left":
            dx = min_x - x0
        elif m == "center":
            dx = mid_x - 0.5 * (x0 + x1)
        elif m == "right":
            dx = max_x - x1
        elif m == "top":
            dy = min_y - y0
        elif m == "middle":
            dy = mid_y - 0.5 * (y0 + y1)
        elif m == "bottom":
            dy = max_y - y1
        _shift_shape(sh, dx, dy)
    return targets


def distribute_shapes(
    doc: DrawDocument, shape_ids: Sequence[str], axis: str = "horizontal"
) -> list[DrawShape]:
    """Distribute 3+ shapes with exact even inter-object gap spacing along horizontal or vertical axis."""
    ax = str(axis).strip().lower()
    if ax not in ("horizontal", "vertical"):
        raise ValueError(f"Invalid distribute axis {axis!r}; expected 'horizontal' or 'vertical'")
    targets = [doc._find_shape(sid) for sid in shape_ids]
    if len(targets) < 3:
        return targets

    if ax == "horizontal":
        ordered = sorted(targets, key=lambda s: 0.5 * (s.bbox()[0] + s.bbox()[2]))
        boxes = [s.bbox() for s in ordered]
        total_span = boxes[-1][2] - boxes[0][0]
        total_widths = sum(b[2] - b[0] for b in boxes)
        gap = (total_span - total_widths) / float(len(ordered) - 1)
        cursor = boxes[0][2] + gap
        for sh, (x0, _y0, x1, _y1) in zip(ordered[1:-1], boxes[1:-1]):
            _shift_shape(sh, cursor - x0, 0.0)
            cursor += (x1 - x0) + gap
        return ordered

    ordered = sorted(targets, key=lambda s: 0.5 * (s.bbox()[1] + s.bbox()[3]))
    boxes = [s.bbox() for s in ordered]
    total_span = boxes[-1][3] - boxes[0][1]
    total_heights = sum(b[3] - b[1] for b in boxes)
    gap = (total_span - total_heights) / float(len(ordered) - 1)
    cursor = boxes[0][3] + gap
    for sh, (_x0, y0, _x1, y1) in zip(ordered[1:-1], boxes[1:-1]):
        _shift_shape(sh, 0.0, cursor - y0)
        cursor += (y1 - y0) + gap
    return ordered


def flip_shapes(
    doc: DrawDocument, shape_ids: Sequence[str], axis: str = "horizontal"
) -> list[DrawShape]:
    """Mirror selected shapes horizontally or vertically while keeping text upright & readable."""
    ax = str(axis).strip().lower()
    if ax not in ("horizontal", "vertical"):
        raise ValueError(f"Invalid flip axis {axis!r}; expected 'horizontal' or 'vertical'")
    targets = [doc._find_shape(sid) for sid in shape_ids]
    if not targets:
        return []
    boxes = [s.bbox() for s in targets]
    cx = 0.5 * (min(b[0] for b in boxes) + max(b[2] for b in boxes))
    cy = 0.5 * (min(b[1] for b in boxes) + max(b[3] for b in boxes))

    for sh in targets:
        if ax == "horizontal":
            if sh.kind in ("line", "arrow"):
                x0_new = 2.0 * cx - sh.x
                x1_new = 2.0 * cx - (sh.x + sh.w)
                sh.x = x0_new
                sh.w = x1_new - x0_new
            elif sh.points and sh.kind in ("polyline", "connector"):
                sh.points = [(2.0 * cx - px, py) for px, py in sh.points]
                sh.x = sh.points[0][0]
                sh.w = sh.points[-1][0] - sh.points[0][0]
            else:
                # Mirror bounding box across cx; keep positive width & readable text
                sh.x = 2.0 * cx - (sh.x + sh.w)
            if sh.kind == "arc":
                s0 = (180.0 - sh.end_angle_deg) % 360.0
                s1 = (180.0 - sh.start_angle_deg) % 360.0
                sh.start_angle_deg, sh.end_angle_deg = s0, s1
            if sh.kind != "text" and abs(sh.rotation_deg) > 1e-6:
                sh.rotation_deg = (-sh.rotation_deg) % 360.0
        else:
            if sh.kind in ("line", "arrow"):
                y0_new = 2.0 * cy - sh.y
                y1_new = 2.0 * cy - (sh.y + sh.h)
                sh.y = y0_new
                sh.h = y1_new - y0_new
            elif sh.points and sh.kind in ("polyline", "connector"):
                sh.points = [(px, 2.0 * cy - py) for px, py in sh.points]
                sh.y = sh.points[0][1]
                sh.h = sh.points[-1][1] - sh.points[0][1]
            else:
                sh.y = 2.0 * cy - (sh.y + sh.h)
            if sh.kind == "arc":
                s0 = (-sh.end_angle_deg) % 360.0
                s1 = (-sh.start_angle_deg) % 360.0
                sh.start_angle_deg, sh.end_angle_deg = s0, s1
            if sh.kind != "text" and abs(sh.rotation_deg) > 1e-6:
                sh.rotation_deg = (-sh.rotation_deg) % 360.0
        # Explicitly keep text orientation readable (never inverted upside-down)
        if sh.kind == "text":
            sh.rotation_deg = 0.0
    return targets


def put_in_front(doc: DrawDocument, shape_ids: Sequence[str]) -> list[DrawShape]:
    """Move selected shapes to the topmost z-order layer and end of draw list."""
    id_set = set(shape_ids)
    selected = [s for s in doc.shapes if s.shape_id in id_set]
    if not selected:
        return []
    others = [s for s in doc.shapes if s.shape_id not in id_set]
    max_layer = max((s.layer for s in doc.shapes), default=0)
    top_layer = max_layer + 1
    for sh in selected:
        sh.layer = top_layer
    doc.shapes = others + selected
    return selected


def put_in_back(doc: DrawDocument, shape_ids: Sequence[str]) -> list[DrawShape]:
    """Move selected shapes to the bottommost z-order layer and front of draw list."""
    id_set = set(shape_ids)
    selected = [s for s in doc.shapes if s.shape_id in id_set]
    if not selected:
        return []
    others = [s for s in doc.shapes if s.shape_id not in id_set]
    min_layer = min((s.layer for s in doc.shapes), default=0)
    bot_layer = min_layer - 1
    for sh in selected:
        sh.layer = bot_layer
    doc.shapes = selected + others
    return selected


def copy_shapes_between_docs(
    src_doc: DrawDocument,
    dst_doc: DrawDocument,
    shape_ids: Sequence[str],
    *,
    dx: float = 0.0,
    dy: float = 0.0,
    include_groups: bool = True,
) -> list[DrawShape]:
    """Dual-window clipboard copy from `src_doc` into `dst_doc` preserving hierarchy & unique IDs."""
    # Expand any group IDs passed in shape_ids as well
    group_map = {g.group_id: g for g in src_doc.groups}
    leaf_ids: list[str] = []
    selected_groups: list[ShapeGroup] = []
    for ref in shape_ids:
        if ref in group_map:
            selected_groups.append(group_map[ref])
            for lf in resolve_group_leaf_shapes(src_doc, ref):
                if lf.shape_id not in leaf_ids:
                    leaf_ids.append(lf.shape_id)
        else:
            sh = src_doc._find_shape(ref)
            if sh.shape_id not in leaf_ids:
                leaf_ids.append(sh.shape_id)

    existing_dst_ids = {s.shape_id for s in dst_doc.shapes} | {g.group_id for g in dst_doc.groups}
    id_remap: dict[str, str] = {}
    copied: list[DrawShape] = []
    for sid in leaf_ids:
        src = src_doc._find_shape(sid)
        new_id = src.shape_id
        if new_id in existing_dst_ids:
            idx = 1
            while f"{src.shape_id}_clip{idx}" in existing_dst_ids:
                idx += 1
            new_id = f"{src.shape_id}_clip{idx}"
        existing_dst_ids.add(new_id)
        id_remap[src.shape_id] = new_id
        clone = DrawShape.from_dict(src.to_dict())
        clone.shape_id = new_id
        _shift_shape(clone, dx, dy)
        dst_doc.shapes.append(clone)
        copied.append(clone)

    if include_groups and src_doc.groups:
        # Copy any groups whose members are fully within the copied set (bottom-up)
        copied_set = set(leaf_ids)
        # Iteratively promote eligible groups
        progress = True
        copied_gids: set[str] = set()
        while progress:
            progress = False
            for grp in src_doc.groups:
                if grp.group_id in copied_gids:
                    continue
                if all((m in copied_set or m in copied_gids) for m in grp.member_ids):
                    new_gid = grp.group_id
                    if new_gid in existing_dst_ids:
                        idx = 1
                        while f"{grp.group_id}_clip{idx}" in existing_dst_ids:
                            idx += 1
                        new_gid = f"{grp.group_id}_clip{idx}"
                    existing_dst_ids.add(new_gid)
                    id_remap[grp.group_id] = new_gid
                    dst_doc.groups.append(
                        ShapeGroup(
                            group_id=new_gid,
                            member_ids=[id_remap[m] for m in grp.member_ids],
                            parent_group_id="",
                            name=grp.name,
                        )
                    )
                    copied_gids.add(grp.group_id)
                    progress = True
        # Wire parent_group_id on copied groups
        for grp in src_doc.groups:
            if grp.group_id in copied_gids and grp.parent_group_id in copied_gids:
                dst_gid = id_remap[grp.group_id]
                for dg in dst_doc.groups:
                    if dg.group_id == dst_gid:
                        dg.parent_group_id = id_remap[grp.parent_group_id]
                        break
    return copied


# ---------------------------------------------------------------------------
# 12 DR Draw Resolution-Independent Vector Stroke Fonts
# ---------------------------------------------------------------------------

# Base normalized Simplex stroke definitions: coords in [0..1] x [0..1] (y=0 top, y=1 baseline)
_BASE_VECTOR_GLYPHS: dict[str, tuple[float, list[list[tuple[float, float]]]]] = {
    " ": (0.50, []),
    "A": (0.72, [[(0.05, 1.0), (0.36, 0.0), (0.67, 1.0)], [(0.16, 0.66), (0.56, 0.66)]]),
    "B": (0.68, [[(0.08, 1.0), (0.08, 0.0), (0.46, 0.0), (0.58, 0.12), (0.58, 0.36), (0.44, 0.48), (0.08, 0.48)], [(0.44, 0.48), (0.60, 0.60), (0.60, 0.88), (0.46, 1.0), (0.08, 1.0)]]),
    "C": (0.68, [[(0.60, 0.18), (0.46, 0.0), (0.22, 0.0), (0.08, 0.18), (0.08, 0.82), (0.22, 1.0), (0.46, 1.0), (0.60, 0.82)]]),
    "D": (0.70, [[(0.08, 1.0), (0.08, 0.0), (0.42, 0.0), (0.60, 0.20), (0.60, 0.80), (0.42, 1.0), (0.08, 1.0)]]),
    "E": (0.62, [[(0.54, 0.0), (0.08, 0.0), (0.08, 1.0), (0.54, 1.0)], [(0.08, 0.48), (0.44, 0.48)]]),
    "F": (0.60, [[(0.52, 0.0), (0.08, 0.0), (0.08, 1.0)], [(0.08, 0.48), (0.42, 0.48)]]),
    "G": (0.72, [[(0.62, 0.18), (0.48, 0.0), (0.22, 0.0), (0.08, 0.18), (0.08, 0.82), (0.22, 1.0), (0.48, 1.0), (0.62, 0.82), (0.62, 0.54), (0.38, 0.54)]]),
    "H": (0.70, [[(0.08, 0.0), (0.08, 1.0)], [(0.60, 0.0), (0.60, 1.0)], [(0.08, 0.48), (0.60, 0.48)]]),
    "I": (0.38, [[(0.10, 0.0), (0.28, 0.0)], [(0.19, 0.0), (0.19, 1.0)], [(0.10, 1.0), (0.28, 1.0)]]),
    "J": (0.58, [[(0.48, 0.0), (0.48, 0.78), (0.36, 1.0), (0.18, 1.0), (0.08, 0.84)]]),
    "K": (0.68, [[(0.08, 0.0), (0.08, 1.0)], [(0.58, 0.0), (0.08, 0.52)], [(0.24, 0.36), (0.60, 1.0)]]),
    "L": (0.58, [[(0.08, 0.0), (0.08, 1.0), (0.52, 1.0)]]),
    "M": (0.82, [[(0.08, 1.0), (0.08, 0.0), (0.41, 0.62), (0.74, 0.0), (0.74, 1.0)]]),
    "N": (0.70, [[(0.08, 1.0), (0.08, 0.0), (0.60, 1.0), (0.60, 0.0)]]),
    "O": (0.74, [[(0.24, 0.0), (0.50, 0.0), (0.64, 0.18), (0.64, 0.82), (0.50, 1.0), (0.24, 1.0), (0.10, 0.82), (0.10, 0.18), (0.24, 0.0)]]),
    "P": (0.66, [[(0.08, 1.0), (0.08, 0.0), (0.46, 0.0), (0.58, 0.14), (0.58, 0.38), (0.46, 0.52), (0.08, 0.52)]]),
    "Q": (0.74, [[(0.24, 0.0), (0.50, 0.0), (0.64, 0.18), (0.64, 0.82), (0.50, 1.0), (0.24, 1.0), (0.10, 0.82), (0.10, 0.18), (0.24, 0.0)], [(0.42, 0.74), (0.66, 1.04)]]),
    "R": (0.68, [[(0.08, 1.0), (0.08, 0.0), (0.46, 0.0), (0.58, 0.14), (0.58, 0.38), (0.46, 0.52), (0.08, 0.52)], [(0.36, 0.52), (0.60, 1.0)]]),
    "S": (0.66, [[(0.58, 0.16), (0.46, 0.0), (0.20, 0.0), (0.08, 0.14), (0.08, 0.34), (0.22, 0.46), (0.46, 0.54), (0.58, 0.68), (0.58, 0.86), (0.46, 1.0), (0.20, 1.0), (0.08, 0.84)]]),
    "T": (0.66, [[(0.04, 0.0), (0.62, 0.0)], [(0.33, 0.0), (0.33, 1.0)]]),
    "U": (0.70, [[(0.08, 0.0), (0.08, 0.80), (0.22, 1.0), (0.46, 1.0), (0.60, 0.80), (0.60, 0.0)]]),
    "V": (0.70, [[(0.06, 0.0), (0.35, 1.0), (0.64, 0.0)]]),
    "W": (0.88, [[(0.06, 0.0), (0.22, 1.0), (0.44, 0.36), (0.66, 1.0), (0.82, 0.0)]]),
    "X": (0.68, [[(0.08, 0.0), (0.60, 1.0)], [(0.60, 0.0), (0.08, 1.0)]]),
    "Y": (0.68, [[(0.06, 0.0), (0.34, 0.48), (0.62, 0.0)], [(0.34, 0.48), (0.34, 1.0)]]),
    "Z": (0.66, [[(0.08, 0.0), (0.58, 0.0), (0.08, 1.0), (0.58, 1.0)]]),
    "0": (0.66, [[(0.22, 0.0), (0.44, 0.0), (0.58, 0.18), (0.58, 0.82), (0.44, 1.0), (0.22, 1.0), (0.08, 0.82), (0.08, 0.18), (0.22, 0.0)], [(0.14, 0.82), (0.52, 0.18)]]),
    "1": (0.50, [[(0.14, 0.22), (0.28, 0.0), (0.28, 1.0)], [(0.12, 1.0), (0.44, 1.0)]]),
    "2": (0.64, [[(0.08, 0.22), (0.20, 0.0), (0.44, 0.0), (0.56, 0.18), (0.56, 0.36), (0.08, 1.0), (0.58, 1.0)]]),
    "3": (0.64, [[(0.10, 0.14), (0.22, 0.0), (0.44, 0.0), (0.56, 0.16), (0.56, 0.34), (0.42, 0.48), (0.26, 0.48)], [(0.42, 0.48), (0.56, 0.62), (0.56, 0.84), (0.44, 1.0), (0.20, 1.0), (0.08, 0.86)]]),
    "4": (0.66, [[(0.46, 1.0), (0.46, 0.0), (0.08, 0.68), (0.58, 0.68)]]),
    "5": (0.64, [[(0.54, 0.0), (0.12, 0.0), (0.10, 0.44), (0.44, 0.44), (0.56, 0.58), (0.56, 0.84), (0.44, 1.0), (0.20, 1.0), (0.08, 0.86)]]),
    "6": (0.64, [[(0.52, 0.14), (0.40, 0.0), (0.22, 0.0), (0.08, 0.22), (0.08, 0.82), (0.22, 1.0), (0.44, 1.0), (0.56, 0.82), (0.56, 0.58), (0.44, 0.44), (0.08, 0.44)]]),
    "7": (0.62, [[(0.08, 0.0), (0.56, 0.0), (0.22, 1.0)]]),
    "8": (0.64, [[(0.22, 0.48), (0.10, 0.36), (0.10, 0.14), (0.22, 0.0), (0.42, 0.0), (0.54, 0.14), (0.54, 0.36), (0.42, 0.48), (0.22, 0.48)], [(0.22, 0.48), (0.08, 0.62), (0.08, 0.84), (0.22, 1.0), (0.42, 1.0), (0.56, 0.84), (0.56, 0.62), (0.42, 0.48)]]),
    "9": (0.64, [[(0.12, 0.86), (0.24, 1.0), (0.42, 1.0), (0.56, 0.78), (0.56, 0.18), (0.42, 0.0), (0.20, 0.0), (0.08, 0.18), (0.08, 0.42), (0.20, 0.56), (0.56, 0.56)]]),
    "-": (0.50, [[(0.10, 0.50), (0.42, 0.50)]]),
    "+": (0.58, [[(0.08, 0.50), (0.50, 0.50)], [(0.29, 0.24), (0.29, 0.76)]]),
    "=": (0.58, [[(0.08, 0.38), (0.50, 0.38)], [(0.08, 0.62), (0.50, 0.62)]]),
    ".": (0.28, [[(0.10, 0.92), (0.16, 0.92), (0.16, 1.0), (0.10, 1.0), (0.10, 0.92)]]),
    ",": (0.28, [[(0.16, 0.88), (0.10, 1.08)]]),
    ":": (0.28, [[(0.12, 0.34), (0.16, 0.34)], [(0.12, 0.86), (0.16, 0.86)]]),
    "/": (0.50, [[(0.08, 1.0), (0.44, 0.0)]]),
    "(": (0.38, [[(0.28, 0.0), (0.12, 0.28), (0.12, 0.72), (0.28, 1.0)]]),
    ")": (0.38, [[(0.10, 0.0), (0.26, 0.28), (0.26, 0.72), (0.10, 1.0)]]),
    "_": (0.58, [[(0.04, 1.04), (0.54, 1.04)]]),
    "!": (0.30, [[(0.15, 0.0), (0.15, 0.72)], [(0.15, 0.90), (0.15, 1.0)]]),
    "?": (0.60, [[(0.10, 0.20), (0.22, 0.0), (0.44, 0.0), (0.54, 0.16), (0.54, 0.34), (0.30, 0.54), (0.30, 0.74)], [(0.30, 0.92), (0.30, 1.0)]]),
    # DR Draw authentic control/symbol stroke glyphs:
    # '#' -> degree symbol (\u00b0), '<' -> opening smart quote (\u201c), '>' -> closing smart quote (\u201d)
    "\u00b0": (0.46, [[(0.16, 0.06), (0.30, 0.06), (0.38, 0.16), (0.38, 0.30), (0.30, 0.38), (0.16, 0.38), (0.08, 0.30), (0.08, 0.16), (0.16, 0.06)]]),
    "#": (0.46, [[(0.16, 0.06), (0.30, 0.06), (0.38, 0.16), (0.38, 0.30), (0.30, 0.38), (0.16, 0.38), (0.08, 0.30), (0.08, 0.16), (0.16, 0.06)]]),
    "\u201c": (0.48, [[(0.18, 0.04), (0.10, 0.18), (0.10, 0.32), (0.18, 0.32), (0.18, 0.22), (0.10, 0.22)], [(0.36, 0.04), (0.28, 0.18), (0.28, 0.32), (0.36, 0.32), (0.36, 0.22), (0.28, 0.22)]]),
    "\u201d": (0.48, [[(0.12, 0.04), (0.20, 0.04), (0.20, 0.18), (0.12, 0.32)], [(0.30, 0.04), (0.38, 0.04), (0.38, 0.18), (0.30, 0.32)]]),
    "<": (0.48, [[(0.18, 0.04), (0.10, 0.18), (0.10, 0.32), (0.18, 0.32), (0.18, 0.22), (0.10, 0.22)], [(0.36, 0.04), (0.28, 0.18), (0.28, 0.32), (0.36, 0.32), (0.36, 0.22), (0.28, 0.22)]]),
    ">": (0.48, [[(0.12, 0.04), (0.20, 0.04), (0.20, 0.18), (0.12, 0.32)], [(0.30, 0.04), (0.38, 0.04), (0.38, 0.18), (0.30, 0.32)]]),
}

# Authentic Greek letter stroke definitions for SIMGRE / COMGRE
_GREEK_VECTOR_GLYPHS: dict[str, tuple[float, list[list[tuple[float, float]]]]] = {
    "A": (0.72, [[(0.06, 1.0), (0.36, 0.0), (0.66, 1.0)], [(0.16, 0.66), (0.56, 0.66)]]),  # Alpha
    "B": _BASE_VECTOR_GLYPHS["B"],  # Beta
    "G": (0.60, [[(0.08, 1.0), (0.08, 0.0), (0.54, 0.0)]]),  # Gamma
    "D": (0.74, [[(0.06, 1.0), (0.37, 0.0), (0.68, 1.0), (0.06, 1.0)]]),  # Delta
    "E": _BASE_VECTOR_GLYPHS["E"],  # Epsilon
    "Z": _BASE_VECTOR_GLYPHS["Z"],  # Zeta
    "H": _BASE_VECTOR_GLYPHS["H"],  # Eta
    "Q": (0.74, [[(0.24, 0.0), (0.50, 0.0), (0.64, 0.20), (0.64, 0.80), (0.50, 1.0), (0.24, 1.0), (0.10, 0.80), (0.10, 0.20), (0.24, 0.0)], [(0.10, 0.50), (0.64, 0.50)]]),  # Theta
    "L": (0.72, [[(0.06, 1.0), (0.36, 0.0), (0.66, 1.0)]]),  # Lambda
    "P": (0.70, [[(0.08, 1.0), (0.08, 0.0), (0.60, 0.0), (0.60, 1.0)]]),  # Pi
    "S": (0.68, [[(0.60, 0.0), (0.08, 0.0), (0.42, 0.50), (0.08, 1.0), (0.60, 1.0)]]),  # Sigma
    "F": (0.76, [[(0.38, 0.0), (0.38, 1.0)], [(0.24, 0.18), (0.52, 0.18), (0.66, 0.36), (0.66, 0.64), (0.52, 0.82), (0.24, 0.82), (0.10, 0.64), (0.10, 0.36), (0.24, 0.18)]]),  # Phi
    "W": (0.78, [[(0.08, 1.0), (0.28, 1.0), (0.12, 0.68), (0.12, 0.24), (0.28, 0.0), (0.50, 0.0), (0.66, 0.24), (0.66, 0.68), (0.50, 1.0), (0.70, 1.0)]]),  # Omega
    "\u0394": (0.74, [[(0.06, 1.0), (0.37, 0.0), (0.68, 1.0), (0.06, 1.0)]]),  # Δ
    "\u03a6": (0.76, [[(0.38, 0.0), (0.38, 1.0)], [(0.24, 0.18), (0.52, 0.18), (0.66, 0.36), (0.66, 0.64), (0.52, 0.82), (0.24, 0.82), (0.10, 0.64), (0.10, 0.36), (0.24, 0.18)]]),  # Φ
    "\u03c4": (0.58, [[(0.06, 0.28), (0.52, 0.28)], [(0.29, 0.28), (0.29, 0.92), (0.40, 1.0)]]),  # τ
    "\u03c0": (0.68, [[(0.06, 0.28), (0.62, 0.28)], [(0.20, 0.28), (0.20, 1.0)], [(0.48, 0.28), (0.48, 1.0)]]),  # π
    "\u03a3": (0.68, [[(0.60, 0.0), (0.08, 0.0), (0.42, 0.50), (0.08, 1.0), (0.60, 1.0)]]),  # Σ
    "\u03a9": (0.78, [[(0.08, 1.0), (0.28, 1.0), (0.12, 0.68), (0.12, 0.24), (0.28, 0.0), (0.50, 0.0), (0.66, 0.24), (0.66, 0.68), (0.50, 1.0), (0.70, 1.0)]]),  # Ω
}

# Cyrillic stroke definitions for CYRILL
_CYRILLIC_VECTOR_GLYPHS: dict[str, tuple[float, list[list[tuple[float, float]]]]] = {
    "\u0411": (0.68, [[(0.54, 0.0), (0.08, 0.0), (0.08, 1.0), (0.46, 1.0), (0.58, 0.86), (0.58, 0.58), (0.46, 0.46), (0.08, 0.46)]]),  # Б
    "\u0413": (0.60, [[(0.08, 1.0), (0.08, 0.0), (0.54, 0.0)]]),  # Г
    "\u0414": (0.76, [[(0.06, 1.0), (0.70, 1.0)], [(0.14, 1.0), (0.24, 0.0), (0.58, 0.0), (0.58, 1.0)], [(0.06, 1.0), (0.06, 1.14)], [(0.70, 1.0), (0.70, 1.14)]]),  # Д
    "\u0416": (0.86, [[(0.43, 0.0), (0.43, 1.0)], [(0.08, 0.0), (0.43, 0.50), (0.08, 1.0)], [(0.78, 0.0), (0.43, 0.50), (0.78, 1.0)]]),  # Ж
    "\u0418": (0.70, [[(0.08, 0.0), (0.08, 1.0), (0.60, 0.0), (0.60, 1.0)]]),  # И
    "\u041b": (0.70, [[(0.06, 1.0), (0.26, 0.0), (0.60, 0.0), (0.60, 1.0)]]),  # Л
    "\u041f": (0.70, [[(0.08, 1.0), (0.08, 0.0), (0.60, 0.0), (0.60, 1.0)]]),  # П
    "\u0424": _GREEK_VECTOR_GLYPHS["\u03a6"],  # Ф
    "\u0428": (0.84, [[(0.08, 0.0), (0.08, 1.0), (0.76, 1.0), (0.76, 0.0)], [(0.42, 0.0), (0.42, 1.0)]]),  # Ш
    "\u042f": (0.68, [[(0.60, 1.0), (0.60, 0.0), (0.22, 0.0), (0.10, 0.14), (0.10, 0.40), (0.22, 0.52), (0.60, 0.52)], [(0.34, 0.52), (0.08, 1.0)]]),  # Я
    "D": (0.76, [[(0.06, 1.0), (0.70, 1.0)], [(0.14, 1.0), (0.24, 0.0), (0.58, 0.0), (0.58, 1.0)]]),
    "Z": (0.86, [[(0.43, 0.0), (0.43, 1.0)], [(0.08, 0.0), (0.43, 0.50), (0.08, 1.0)], [(0.78, 0.0), (0.43, 0.50), (0.78, 1.0)]]),
    "I": (0.70, [[(0.08, 0.0), (0.08, 1.0), (0.60, 0.0), (0.60, 1.0)]]),
    "P": (0.70, [[(0.08, 1.0), (0.08, 0.0), (0.60, 0.0), (0.60, 1.0)]]),
}

# Mathematical symbol stroke definitions for MATHSYM
_MATH_VECTOR_GLYPHS: dict[str, tuple[float, list[list[tuple[float, float]]]]] = {
    "\u2211": (0.70, [[(0.62, 0.0), (0.08, 0.0), (0.44, 0.50), (0.08, 1.0), (0.62, 1.0)]]),  # ∑
    "\u222b": (0.50, [[(0.42, 0.04), (0.30, 0.0), (0.24, 0.14), (0.24, 0.86), (0.18, 1.0), (0.06, 0.96)]]),  # ∫
    "\u221e": (0.86, [[(0.24, 0.28), (0.43, 0.50), (0.62, 0.72), (0.78, 0.64), (0.78, 0.36), (0.62, 0.28), (0.43, 0.50), (0.24, 0.72), (0.08, 0.64), (0.08, 0.36), (0.24, 0.28)]]),  # ∞
    "\u221a": (0.72, [[(0.04, 0.58), (0.18, 1.0), (0.36, 0.0), (0.68, 0.0)]]),  # √
    "\u00b1": (0.60, [[(0.08, 0.42), (0.52, 0.42)], [(0.30, 0.16), (0.30, 0.68)], [(0.08, 0.88), (0.52, 0.88)]]),  # ±
    "\u2264": (0.62, [[(0.54, 0.16), (0.10, 0.44), (0.54, 0.72)], [(0.10, 0.90), (0.54, 0.90)]]),  # ≤
    "\u2265": (0.62, [[(0.10, 0.16), (0.54, 0.44), (0.10, 0.72)], [(0.10, 0.90), (0.54, 0.90)]]),  # ≥
    "\u2260": (0.60, [[(0.08, 0.36), (0.52, 0.36)], [(0.08, 0.64), (0.52, 0.64)], [(0.16, 0.90), (0.44, 0.10)]]),  # ≠
    "\u2192": (0.76, [[(0.06, 0.50), (0.68, 0.50)], [(0.50, 0.30), (0.68, 0.50), (0.50, 0.70)]]),  # →
    "\u2207": (0.74, [[(0.06, 0.0), (0.68, 0.0), (0.37, 1.0), (0.06, 0.0)]]),  # ∇
    "\u0394": _GREEK_VECTOR_GLYPHS["\u0394"],
    "\u03a6": _GREEK_VECTOR_GLYPHS["\u03a6"],
    "\u03c4": _GREEK_VECTOR_GLYPHS["\u03c4"],
    "\u03c0": _GREEK_VECTOR_GLYPHS["\u03c0"],
    "<": (0.58, [[(0.50, 0.18), (0.10, 0.50), (0.50, 0.82)]]),
    ">": (0.58, [[(0.10, 0.18), (0.50, 0.50), (0.10, 0.82)]]),
    "*": (0.60, [[(0.30, 0.18), (0.30, 0.82)], [(0.08, 0.34), (0.52, 0.66)], [(0.52, 0.34), (0.08, 0.66)]]),
}


def _stylize_vector_strokes(
    font_name: str,
    adv: float,
    strokes: list[list[tuple[float, float]]],
) -> tuple[float, list[list[tuple[float, float]]]]:
    """Apply DR Draw font-family stroke geometry transforms (serif, duplex, triplex, italic, script, gothic)."""
    if not strokes:
        return (adv, [])
    fn = font_name.upper()
    # Lowercase-like vertical scaling or italic shear / multi-stroke thickening per family
    if fn in ("SIMPROM", "SIMGRE", "CYRILL", "MATHSYM"):
        return (adv, [list(st) for st in strokes])

    if fn in ("COMROM", "COMGRE"):
        # Complex Roman / Complex Greek: add crisp horizontal serif ticks at top & bottom endpoints
        out = [list(st) for st in strokes]
        serif_w = 0.065
        for st in strokes:
            for pt in (st[0], st[-1]):
                if pt[1] <= 0.04 or pt[1] >= 0.96:
                    out.append([(pt[0] - serif_w, pt[1]), (pt[0] + serif_w, pt[1])])
        return (adv * 1.04, out)

    if fn == "DUPROM":
        # Duplex Roman: twin parallel stroke pass
        out: list[list[tuple[float, float]]] = []
        for st in strokes:
            out.append(list(st))
            out.append([(px + 0.036, py) for px, py in st])
        return (adv * 1.06, out)

    if fn == "TRIITA":
        # Triplex Italic: 15-degree forward italic shear + 3 parallel stroke passes
        sh = 0.26
        out = []
        for dx in (-0.025, 0.0, 0.025):
            for st in strokes:
                out.append([(px + (1.0 - py) * sh + dx, py) for px, py in st])
        return (adv * 1.12, out)

    if fn == "TRIPRO":
        # Triplex Proportional: triple-stroke weight with refined proportional width
        out = []
        for dx in (-0.022, 0.0, 0.022):
            for st in strokes:
                out.append([(px + dx, py) for px, py in st])
        return (adv * 1.08, out)

    if fn == "GOTITA":
        # Gothic Italian: angular diamond finials and broken vertical stem offset
        out = []
        for st in strokes:
            out.append([(px * 0.92, py) for px, py in st])
            out.append([(px * 0.92 + 0.045, py + 0.02) for px, py in st])
            x0, y0 = st[0]
            out.append([(x0 * 0.92 - 0.04, y0 + 0.04), (x0 * 0.92 + 0.04, y0 - 0.02)])
        return (adv * 1.02, out)

    if fn in ("SIMSCR", "DUPSCR"):
        # Simplex / Duplex Script: cursive slant + connecting exit tail
        sh = 0.30
        out = []
        passes = (0.0,) if fn == "SIMSCR" else (0.0, 0.032)
        for dx in passes:
            for st in strokes:
                slanted = [(px * 0.94 + (1.0 - py) * sh + dx, py) for px, py in st]
                out.append(slanted)
        # Flowing script join tail at baseline
        out.append([(adv * 0.72, 0.88), (adv * 0.96, 0.76)])
        return (adv * 1.04, out)

    if fn == "INDROM":
        # Index Roman: condensed crisp single-stroke index face with baseline foot ticks
        out = []
        for st in strokes:
            cond = [(px * 0.78, py) for px, py in st]
            out.append(cond)
            if cond[-1][1] >= 0.95:
                out.append([(cond[-1][0] - 0.045, cond[-1][1]), (cond[-1][0] + 0.045, cond[-1][1])])
        return (adv * 0.82, out)

    if fn == "INDITA":
        # Index Italic: condensed single-stroke Roman with 14-degree forward italic shear
        sh = 0.24
        out = [[(px * 0.78 + (1.0 - py) * sh, py) for px, py in st] for st in strokes]
        return (adv * 0.86, out)

    if fn == "COMSCR":
        # Complex Script: triple calligraphic stroke pass + entry and exit flourishes
        sh = 0.34
        out = []
        for dx in (-0.018, 0.0, 0.024):
            for st in strokes:
                out.append([(px * 0.96 + (1.0 - py) * sh + dx, py) for px, py in st])
        out.append([(0.02, 0.24), (0.14, 0.12)])
        out.append([(adv * 0.68, 0.92), (adv * 1.02, 0.72)])
        return (adv * 1.10, out)

    if fn == "INDGRE":
        # Index Greek: condensed technical Greek index strokes with cap ticks
        out = []
        for st in strokes:
            cond = [(px * 0.78, py) for px, py in st]
            out.append(cond)
            if cond[0][1] <= 0.05:
                out.append([(cond[0][0] - 0.04, cond[0][1]), (cond[0][0] + 0.04, cond[0][1])])
        return (adv * 0.82, out)

    return (adv, [list(st) for st in strokes])


def get_vector_font_glyph(
    font_name: str,
    ch: str,
    *,
    font_slots: DRDrawFontSlotTable | None = None,
) -> tuple[float, list[list[tuple[float, float]]]]:
    """Return `(advance_width, polylines)` for `ch` in any of the 16 DR Draw vector fonts or 3 slots."""
    raw_fn = str(font_name or "SIMPROM").strip().upper()
    if raw_fn in DR_DRAW_FONT_SLOTS:
        table = font_slots or DRDrawFontSlotTable()
        fn = table.resolve_font(raw_fn)
    else:
        fn = raw_fn
    if fn not in ALL_DR_DRAW_VECTOR_FONTS:
        raise ValueError(
            f"Unknown DR Draw vector font {font_name!r}; expected one of {ALL_DR_DRAW_VECTOR_FONTS}"
        )

    is_lower = ch.islower() and ch.isascii()
    key = ch.upper() if is_lower else ch

    base_entry: tuple[float, list[list[tuple[float, float]]]] | None = None
    if fn in ("SIMGRE", "COMGRE", "INDGRE"):
        base_entry = _GREEK_VECTOR_GLYPHS.get(ch) or _GREEK_VECTOR_GLYPHS.get(key)
    elif fn == "CYRILL":
        base_entry = _CYRILLIC_VECTOR_GLYPHS.get(ch) or _CYRILLIC_VECTOR_GLYPHS.get(key)
    elif fn == "MATHSYM":
        base_entry = _MATH_VECTOR_GLYPHS.get(ch) or _MATH_VECTOR_GLYPHS.get(key)

    if base_entry is None:
        base_entry = _BASE_VECTOR_GLYPHS.get(key) or _BASE_VECTOR_GLYPHS.get(ch)

    if base_entry is None:
        # Clean fallback diamond box for unknown codepoints
        base_entry = (0.60, [[(0.10, 0.10), (0.50, 0.10), (0.50, 0.90), (0.10, 0.90), (0.10, 0.10)]])

    adv, raw_strokes = base_entry
    if is_lower and raw_strokes:
        # x-height lowercase scaling (0.72 height seated cleanly on baseline y=1.0)
        scaled_strokes = [[(px * 0.84, 0.28 + py * 0.72) for px, py in st] for st in raw_strokes]
        adv = adv * 0.86
    else:
        scaled_strokes = [list(st) for st in raw_strokes]

    return _stylize_vector_strokes(fn, adv, scaled_strokes)


def layout_vector_text_strokes(
    text: str,
    font_name: str,
    x: float,
    y: float,
    height: float,
    *,
    letter_spacing: float = 0.08,
    font_slots: DRDrawFontSlotTable | None = None,
) -> list[list[tuple[float, float]]]:
    """Layout resolution-independent polyline strokes for `text` at any scale `height`."""
    h = max(1.0, float(height))
    cursor_x = float(x)
    out: list[list[tuple[float, float]]] = []
    for ch in text:
        adv, strokes = get_vector_font_glyph(font_name, ch, font_slots=font_slots)
        for st in strokes:
            out.append([(cursor_x + px * h, float(y) + py * h) for px, py in st])
        cursor_x += (adv + float(letter_spacing)) * h
    return out


def render_vector_text_cairo(
    cr: cairo.Context,
    text: str,
    font_name: str,
    x: float,
    y: float,
    height: float,
    *,
    stroke_rgba: tuple[float, float, float, float] = _DEFAULT_INK,
    stroke_width: float = 1.0,
    font_slots: DRDrawFontSlotTable | None = None,
) -> list[list[tuple[float, float]]]:
    """Render resolution-independent DR Draw vector stroke text onto a PyCairo context."""
    strokes = layout_vector_text_strokes(text, font_name, x, y, height, font_slots=font_slots)
    cr.save()
    cr.set_source_rgba(*stroke_rgba)
    cr.set_line_width(max(0.4, float(stroke_width)))
    cr.set_line_cap(cairo.LINE_CAP_ROUND)
    cr.set_line_join(cairo.LINE_JOIN_ROUND)
    for st in strokes:
        if len(st) < 2:
            continue
        cr.move_to(st[0][0], st[0][1])
        for px, py in st[1:]:
            cr.line_to(px, py)
        cr.stroke()
    cr.restore()
    return strokes


def render_panner_minimap_cairo(
    cr: cairo.Context,
    doc: DrawDocument,
    viewport_rect: tuple[float, float, float, float],
    *,
    width: float = 180.0,
    height: float = 120.0,
    x: float = 0.0,
    y: float = 0.0,
) -> dict[str, Any]:
    """Render a full-page GEM Draw Panner minimap with highlighted viewport rectangle."""
    mw = max(48.0, float(width))
    mh = max(36.0, float(height))
    mx = float(x)
    my = float(y)

    cr.save()
    # Minimap outer bezel
    cr.set_source_rgb(0.92, 0.94, 0.97)
    cr.rectangle(mx, my, mw, mh)
    cr.fill()
    cr.set_source_rgb(0.20, 0.24, 0.32)
    cr.set_line_width(1.0)
    cr.rectangle(mx + 0.5, my + 0.5, mw - 1.0, mh - 1.0)
    cr.stroke()

    pad = 8.0
    scale = min((mw - 2.0 * pad) / max(1.0, doc.width), (mh - 2.0 * pad) / max(1.0, doc.height))
    page_w_px = doc.width * scale
    page_h_px = doc.height * scale
    px0 = mx + (mw - page_w_px) * 0.5
    py0 = my + (mh - page_h_px) * 0.5

    # Scaled full-page thumbnail
    cr.save()
    cr.translate(px0, py0)
    cr.scale(scale, scale)
    render_draw_context(cr, doc, show_grid=False, apply_zoom=False)
    cr.restore()

    # Page frame outline
    cr.set_source_rgba(0.10, 0.14, 0.22, 0.65)
    cr.set_line_width(0.8)
    cr.rectangle(px0, py0, page_w_px, page_h_px)
    cr.stroke()

    # Clamp viewport rect to document coordinates and map into minimap pixels
    vx, vy, vw, vh = (float(viewport_rect[0]), float(viewport_rect[1]), float(viewport_rect[2]), float(viewport_rect[3]))
    vx0 = max(0.0, min(doc.width, vx))
    vy0 = max(0.0, min(doc.height, vy))
    vx1 = max(vx0, min(doc.width, vx + max(1.0, vw)))
    vy1 = max(vy0, min(doc.height, vy + max(1.0, vh)))

    ov_x = px0 + vx0 * scale
    ov_y = py0 + vy0 * scale
    ov_w = max(4.0, (vx1 - vx0) * scale)
    ov_h = max(4.0, (vy1 - vy0) * scale)

    # Dim exterior outside viewport inside the page rect (even-odd mask)
    cr.save()
    cr.set_fill_rule(cairo.FILL_RULE_EVEN_ODD)
    cr.rectangle(px0, py0, page_w_px, page_h_px)
    cr.rectangle(ov_x, ov_y, ov_w, ov_h)
    cr.set_source_rgba(0.07, 0.10, 0.16, 0.22)
    cr.fill()
    cr.restore()

    # Crisp GEM optical blue viewport box
    cr.set_source_rgba(0.114, 0.306, 0.847, 0.95)
    cr.set_line_width(1.6)
    cr.rectangle(ov_x, ov_y, ov_w, ov_h)
    cr.stroke()
    cr.restore()

    return {
        "scale": scale,
        "page_rect": (px0, py0, page_w_px, page_h_px),
        "viewport_overlay_rect": (ov_x, ov_y, ov_w, ov_h),
    }


def render_panner_minimap_surface(
    doc: DrawDocument,
    viewport_rect: tuple[float, float, float, float],
    *,
    width: int = 180,
    height: int = 120,
) -> tuple[cairo.ImageSurface, dict[str, Any]]:
    """Render Panner minimap onto a standalone PyCairo ImageSurface."""
    w = max(48, int(width))
    h = max(36, int(height))
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, w, h)
    cr = cairo.Context(surf)
    meta = render_panner_minimap_cairo(cr, doc, viewport_rect, width=float(w), height=float(h))
    surf.flush()
    return surf, meta


# ---------------------------------------------------------------------------
# PyCairo Renderer & SVG / PDF / PNG Exporters
# ---------------------------------------------------------------------------


def _draw_arrowhead(
    cr: cairo.Context, x0: float, y0: float, x1: float, y1: float, size: float = 8.0
) -> None:
    ang = math.atan2(y1 - y0, x1 - x0)
    a1 = ang + math.radians(152.0)
    a2 = ang - math.radians(152.0)
    cr.move_to(x1 + size * math.cos(a1), y1 + size * math.sin(a1))
    cr.line_to(x1, y1)
    cr.line_to(x1 + size * math.cos(a2), y1 + size * math.sin(a2))
    cr.stroke()


def _draw_shape_geometry(
    cr: cairo.Context,
    sh: DrawShape,
    *,
    stroke_rgba: tuple[float, float, float, float],
    fill_rgba: tuple[float, float, float, float] | None,
    font_slots: DRDrawFontSlotTable | None = None,
) -> None:
    if sh.end_style == "square":
        cr.set_line_cap(cairo.LINE_CAP_SQUARE)
    else:
        cr.set_line_cap(cairo.LINE_CAP_ROUND)

    if sh.kind == "rect":
        cr.rectangle(sh.x, sh.y, sh.w, sh.h)
        if fill_rgba is not None:
            cr.set_source_rgba(*fill_rgba)
            cr.fill_preserve()
        cr.set_source_rgba(*stroke_rgba)
        cr.stroke()
    elif sh.kind == "circle":
        rx = max(1.0, abs(sh.w) * 0.5)
        ry = max(1.0, abs(sh.h) * 0.5)
        cr.save()
        cr.translate(sh.x + rx, sh.y + ry)
        cr.scale(rx, ry)
        cr.arc(0.0, 0.0, 1.0, 0.0, 2.0 * math.pi)
        cr.restore()
        if fill_rgba is not None:
            cr.set_source_rgba(*fill_rgba)
            cr.fill_preserve()
        cr.set_source_rgba(*stroke_rgba)
        cr.stroke()
    elif sh.kind == "arc":
        rx = max(1.0, abs(sh.w) * 0.5)
        ry = max(1.0, abs(sh.h) * 0.5)
        sweep = vdi_arc_sweep_deg(sh.start_angle_deg, sh.end_angle_deg)
        cairo_a0 = -math.radians(sh.start_angle_deg)
        cairo_a1 = -math.radians(sh.start_angle_deg + sweep)
        cr.save()
        cr.translate(sh.x + rx, sh.y + ry)
        cr.scale(rx, ry)
        if fill_rgba is not None:
            # GEM Draw Plus p. 4-16: filled arc closes through center (cx, cy) as pie wedge
            cr.move_to(0.0, 0.0)
            cr.arc_negative(0.0, 0.0, 1.0, cairo_a0, cairo_a1)
            cr.close_path()
        else:
            cr.arc_negative(0.0, 0.0, 1.0, cairo_a0, cairo_a1)
        cr.restore()
        if fill_rgba is not None:
            cr.set_source_rgba(*fill_rgba)
            cr.fill_preserve()
        cr.set_source_rgba(*stroke_rgba)
        cr.stroke()
    elif sh.kind == "line":
        cr.set_source_rgba(*stroke_rgba)
        x1, y1 = sh.x + sh.w, sh.y + sh.h
        cr.move_to(sh.x, sh.y)
        cr.line_to(x1, y1)
        cr.stroke()
        if sh.end_style == "arrow":
            _draw_arrowhead(cr, sh.x, sh.y, x1, y1)
    elif sh.kind == "arrow":
        cr.set_source_rgba(*stroke_rgba)
        x1, y1 = sh.x + sh.w, sh.y + sh.h
        cr.move_to(sh.x, sh.y)
        cr.line_to(x1, y1)
        cr.stroke()
        _draw_arrowhead(cr, sh.x, sh.y, x1, y1)
    elif sh.kind in ("polyline", "connector"):
        pts = sh.points if len(sh.points) >= 2 else [(sh.x, sh.y), (sh.x + sh.w, sh.y + sh.h)]
        cr.move_to(pts[0][0], pts[0][1])
        for px, py in pts[1:]:
            cr.line_to(px, py)
        if fill_rgba is not None and sh.kind == "polyline" and len(pts) >= 3:
            cr.close_path()
            cr.set_source_rgba(*fill_rgba)
            cr.fill_preserve()
        cr.set_source_rgba(*stroke_rgba)
        cr.stroke()
        if sh.end_style == "arrow" and len(pts) >= 2:
            _draw_arrowhead(cr, pts[-2][0], pts[-2][1], pts[-1][0], pts[-1][1])
        if sh.kind == "connector":
            for end_x, end_y in (pts[0], pts[-1]):
                cr.arc(end_x, end_y, 2.5, 0.0, 2.0 * math.pi)
                cr.fill()
    elif sh.kind == "text":
        if sh.vector_font:
            render_vector_text_cairo(
                cr,
                sh.label,
                sh.vector_font,
                sh.x,
                sh.y,
                sh.font_size,
                stroke_rgba=stroke_rgba,
                stroke_width=max(0.8, sh.stroke_width * 0.8),
                font_slots=font_slots,
            )
        else:
            cr.select_font_face("Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_NORMAL)
            cr.set_font_size(sh.font_size)
            cr.set_source_rgba(*stroke_rgba)
            cr.move_to(sh.x, sh.y + sh.font_size)
            cr.show_text(sh.label)


def _draw_shape_cairo(
    cr: cairo.Context,
    sh: DrawShape,
    *,
    background_rgba: tuple[float, float, float, float] = _DEFAULT_PAPER_BG,
    font_slots: DRDrawFontSlotTable | None = None,
) -> None:
    cr.save()
    cx, cy = sh.center()
    if abs(sh.rotation_deg) > 1e-6:
        cr.translate(cx, cy)
        cr.rotate(math.radians(sh.rotation_deg))
        cr.translate(-cx, -cy)

    cr.set_line_width(sh.stroke_width)
    if sh.dash_pattern:
        cr.set_dash(sh.dash_pattern)

    # Optional GEM Draw Plus drop shadow rendered underneath (left-down proportional default)
    if sh.drop_shadow:
        sx_off, sy_off = sh.effective_shadow_offset()
        cr.save()
        cr.translate(sx_off, sy_off)
        _draw_shape_geometry(
            cr,
            sh,
            stroke_rgba=sh.shadow_rgba,
            fill_rgba=sh.shadow_rgba if sh.kind in ("rect", "circle", "arc") else None,
            font_slots=font_slots,
        )
        cr.restore()

    eff_fill = sh.effective_fill_rgba(background_rgba)
    _draw_shape_geometry(
        cr, sh, stroke_rgba=sh.stroke_rgba, fill_rgba=eff_fill, font_slots=font_slots
    )

    # Centered shape label for non-text shapes
    if sh.label and sh.kind != "text":
        cr.select_font_face("Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_NORMAL)
        cr.set_font_size(sh.font_size)
        cr.set_source_rgba(*sh.stroke_rgba)
        ext = cr.text_extents(sh.label)
        if sh.kind in ("arrow", "line"):
            lx = sh.x + sh.w * 0.5 - ext.width * 0.5
            ly = sh.y + sh.h * 0.5 - 5.0
        else:
            lx = cx - ext.width * 0.5
            ly = cy + ext.height * 0.35
        cr.move_to(lx, ly)
        cr.show_text(sh.label)

    cr.restore()


def render_draw_context(
    cr: cairo.Context,
    doc: DrawDocument,
    *,
    show_grid: bool = True,
    apply_zoom: bool = True,
) -> None:
    """Render a DrawDocument onto an existing PyCairo context."""
    zoom = (doc.zoom_pct / 100.0) if apply_zoom else 1.0
    w = doc.width * zoom
    h = doc.height * zoom

    cr.save()
    bg = doc.background_rgba
    cr.set_source_rgba(bg[0], bg[1], bg[2], 1.0)
    cr.rectangle(0.0, 0.0, w, h)
    cr.fill()

    cr.scale(zoom, zoom)

    # GRID density guard: draw grid dots only when on-screen grid spacing >= threshold
    screen_grid_px = float(doc.grid_px) * zoom
    if show_grid and doc.grid_px >= 2 and screen_grid_px >= GRID_DENSITY_MIN_SCREEN_PX:
        cr.save()
        cr.set_source_rgba(0.18, 0.24, 0.36, 0.14)
        g = doc.grid_px
        gx = g
        while gx < doc.width:
            gy = g
            while gy < doc.height:
                cr.rectangle(gx - 0.5, gy - 0.5, 1.0, 1.0)
                gy += g
            gx += g
        cr.fill()
        cr.restore()

    for sh in sorted(doc.shapes, key=lambda s: s.layer):
        _draw_shape_cairo(cr, sh, background_rgba=doc.background_rgba, font_slots=doc.font_slots)

    cr.restore()


def render_draw_surface(
    doc: DrawDocument,
    *,
    width: int | None = None,
    height: int | None = None,
    show_grid: bool = True,
) -> cairo.ImageSurface:
    """Render a DrawDocument onto a deterministic PyCairo ImageSurface."""
    zoom = doc.zoom_pct / 100.0
    w = max(64, int(width if width is not None else round(doc.width * zoom)))
    h = max(64, int(height if height is not None else round(doc.height * zoom)))
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, w, h)
    cr = cairo.Context(surf)
    if width is not None or height is not None:
        cr.save()
        cr.scale(w / max(1.0, doc.width * zoom), h / max(1.0, doc.height * zoom))
        render_draw_context(cr, doc, show_grid=show_grid, apply_zoom=True)
        cr.restore()
    else:
        render_draw_context(cr, doc, show_grid=show_grid, apply_zoom=True)
    surf.flush()
    return surf


def export_svg(doc: DrawDocument, out_path: str | Path) -> dict[str, Any]:
    """Export DrawDocument to clean zero-CDN, zero-<ellipse> SVG with SHA-384 receipt."""
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    bg_hex = _rgba_to_hex(doc.background_rgba)
    lines: list[str] = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        (
            f'<svg xmlns="http://www.w3.org/2000/svg" '
            f'width="{doc.width:.1f}" height="{doc.height:.1f}" '
            f'viewBox="0 0 {doc.width:.1f} {doc.height:.1f}">'
        ),
        f"  <title>{xml_escape(doc.title)}</title>",
        f'  <rect x="0" y="0" width="{doc.width:.1f}" height="{doc.height:.1f}" fill="{bg_hex}"/>',
    ]
    for sh in sorted(doc.shapes, key=lambda s: s.layer):
        cx, cy = sh.center()
        tf = f' transform="rotate({sh.rotation_deg:.2f} {cx:.2f} {cy:.2f})"' if abs(sh.rotation_deg) > 1e-4 else ""
        stroke = _rgba_to_hex(sh.stroke_rgba)
        eff_fill = sh.effective_fill_rgba(doc.background_rgba)
        fill = _rgba_to_hex(eff_fill) if eff_fill is not None else "none"
        fill_op = f' fill-opacity="{eff_fill[3]:.2f}"' if eff_fill is not None else ""
        dash = (
            f' stroke-dasharray="{",".join(f"{d:.1f}" for d in sh.dash_pattern)}"'
            if sh.dash_pattern
            else ""
        )
        cap_attr = f' stroke-linecap="{"square" if sh.end_style == "square" else "round"}"'
        sid = xml_escape(sh.shape_id)
        if sh.drop_shadow and sh.kind in ("rect", "circle"):
            sh_hex = _rgba_to_hex(sh.shadow_rgba)
            sh_op = f"{sh.shadow_rgba[3]:.2f}"
            sx_off, sy_off = sh.effective_shadow_offset()
            if sh.kind == "rect":
                lines.append(
                    f'  <rect x="{sh.x + sx_off:.2f}" y="{sh.y + sy_off:.2f}" width="{sh.w:.2f}" height="{sh.h:.2f}" '
                    f'fill="{sh_hex}" fill-opacity="{sh_op}" stroke="none"{tf}/>'
                )
            else:
                rx_sh, ry_sh = max(1.0, abs(sh.w) * 0.5), max(1.0, abs(sh.h) * 0.5)
                scx, scy = sh.x + sh.w * 0.5 + sx_off, sh.y + sh.h * 0.5 + sy_off
                if abs(rx_sh - ry_sh) <= 1e-4:
                    lines.append(
                        f'  <circle cx="{scx:.2f}" cy="{scy:.2f}" r="{rx_sh:.2f}" '
                        f'fill="{sh_hex}" fill-opacity="{sh_op}" stroke="none"{tf}/>'
                    )
                else:
                    d_sh = ellipse_cubic_bezier_svg_d(scx, scy, rx_sh, ry_sh)
                    lines.append(
                        f'  <path d="{d_sh}" fill="{sh_hex}" fill-opacity="{sh_op}" stroke="none"{tf}/>'
                    )
        if sh.kind == "rect":
            lines.append(
                f'  <rect id="{sid}" x="{sh.x:.2f}" y="{sh.y:.2f}" width="{sh.w:.2f}" height="{sh.h:.2f}" '
                f'stroke="{stroke}" stroke-width="{sh.stroke_width:.2f}" fill="{fill}"{fill_op}{dash}{tf}/>'
            )
        elif sh.kind == "circle":
            rx, ry = max(1.0, abs(sh.w) * 0.5), max(1.0, abs(sh.h) * 0.5)
            ecx, ecy = sh.x + sh.w * 0.5, sh.y + sh.h * 0.5
            if abs(rx - ry) <= 1e-4:
                lines.append(
                    f'  <circle id="{sid}" cx="{ecx:.2f}" cy="{ecy:.2f}" r="{rx:.2f}" '
                    f'stroke="{stroke}" stroke-width="{sh.stroke_width:.2f}" fill="{fill}"{fill_op}{dash}{tf}/>'
                )
            else:
                # Exact 4-segment cubic Bezier path (kappa = 4*(sqrt(2)-1)/3), strictly zero <ellipse> tags!
                d_ell = ellipse_cubic_bezier_svg_d(ecx, ecy, rx, ry)
                lines.append(
                    f'  <path id="{sid}" d="{d_ell}" '
                    f'stroke="{stroke}" stroke-width="{sh.stroke_width:.2f}" fill="{fill}"{fill_op}{dash}{tf}/>'
                )
        elif sh.kind == "arc":
            rx, ry = max(1.0, abs(sh.w) * 0.5), max(1.0, abs(sh.h) * 0.5)
            acx, acy = sh.x + rx, sh.y + ry
            sweep = vdi_arc_sweep_deg(sh.start_angle_deg, sh.end_angle_deg)
            if sweep >= 359.999:
                d_arc = ellipse_cubic_bezier_svg_d(acx, acy, rx, ry)
                lines.append(
                    f'  <path id="{sid}" d="{d_arc}" '
                    f'stroke="{stroke}" stroke-width="{sh.stroke_width:.2f}" fill="{fill}"{fill_op}{cap_attr}{dash}{tf}/>'
                )
            else:
                x0, y0 = vdi_arc_point(acx, acy, rx, ry, sh.start_angle_deg)
                x1, y1 = vdi_arc_point(acx, acy, rx, ry, sh.start_angle_deg + sweep)
                large = 1 if sweep > 180.0 else 0
                if eff_fill is not None:
                    d_arc = (
                        f"M {acx:.2f} {acy:.2f} L {x0:.2f} {y0:.2f} "
                        f"A {rx:.2f} {ry:.2f} 0 {large} 0 {x1:.2f} {y1:.2f} Z"
                    )
                    lines.append(
                        f'  <path id="{sid}" d="{d_arc}" '
                        f'stroke="{stroke}" stroke-width="{sh.stroke_width:.2f}" fill="{fill}"{fill_op}{cap_attr}{dash}{tf}/>'
                    )
                else:
                    d_arc = f"M {x0:.2f} {y0:.2f} A {rx:.2f} {ry:.2f} 0 {large} 0 {x1:.2f} {y1:.2f}"
                    lines.append(
                        f'  <path id="{sid}" d="{d_arc}" '
                        f'stroke="{stroke}" stroke-width="{sh.stroke_width:.2f}" fill="none"{cap_attr}{dash}{tf}/>'
                    )
        elif sh.kind in ("line", "arrow"):
            x1, y1 = sh.x + sh.w, sh.y + sh.h
            lines.append(
                f'  <line id="{sid}" x1="{sh.x:.2f}" y1="{sh.y:.2f}" x2="{x1:.2f}" y2="{y1:.2f}" '
                f'stroke="{stroke}" stroke-width="{sh.stroke_width:.2f}"{cap_attr}{dash}{tf}/>'
            )
        elif sh.kind in ("polyline", "connector"):
            pts = sh.points if len(sh.points) >= 2 else [(sh.x, sh.y), (sh.x + sh.w, sh.y + sh.h)]
            pstr = " ".join(f"{px:.2f},{py:.2f}" for px, py in pts)
            poly_fill = fill if (eff_fill is not None and sh.kind == "polyline" and len(pts) >= 3) else "none"
            poly_op = fill_op if poly_fill != "none" else ""
            lines.append(
                f'  <polyline id="{sid}" points="{pstr}" '
                f'stroke="{stroke}" stroke-width="{sh.stroke_width:.2f}" fill="{poly_fill}"{poly_op}{cap_attr}{dash}{tf}/>'
            )
        elif sh.kind == "text":
            if sh.vector_font:
                resolved_vf = doc.font_slots.resolve_font(sh.vector_font)
                strokes = layout_vector_text_strokes(
                    sh.label, sh.vector_font, sh.x, sh.y, sh.font_size, font_slots=doc.font_slots
                )
                lines.append(f'  <g id="{sid}" data-vector-font="{xml_escape(resolved_vf)}"{tf}>')
                for st in strokes:
                    if len(st) >= 2:
                        pstr = " ".join(f"{px:.2f},{py:.2f}" for px, py in st)
                        lines.append(
                            f'    <polyline points="{pstr}" stroke="{stroke}" stroke-width="{max(0.8, sh.stroke_width * 0.8):.2f}" fill="none" stroke-linecap="round" stroke-linejoin="round"/>'
                        )
                lines.append("  </g>")
            else:
                lines.append(
                    f'  <text id="{sid}" x="{sh.x:.2f}" y="{sh.y + sh.font_size:.2f}" '
                    f'font-family="sans-serif" font-size="{sh.font_size:.1f}" fill="{stroke}"{tf}>'
                    f"{xml_escape(sh.label)}</text>"
                )
        if sh.label and sh.kind != "text":
            lines.append(
                f'  <text x="{cx:.2f}" y="{cy + sh.font_size * 0.35:.2f}" text-anchor="middle" '
                f'font-family="sans-serif" font-size="{sh.font_size:.1f}" fill="{stroke}">'
                f"{xml_escape(sh.label)}</text>"
            )
    lines.append("</svg>")
    raw = ("\n".join(lines) + "\n").encode("utf-8")
    out.write_bytes(raw)
    return {
        "path": str(out),
        "format": "svg",
        "bytes": len(raw),
        "sha384": _sha384_bytes(raw),
        "constitutional_flags": dict(CONSTITUTIONAL_FLAGS),
    }


def export_pdf(doc: DrawDocument, out_path: str | Path) -> dict[str, Any]:
    """Export DrawDocument to vector PDF with SHA-384 receipt."""
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    pdf_surf = cairo.PDFSurface(str(out), doc.width, doc.height)
    pdf_surf.set_metadata(cairo.PDFMetadata.TITLE, doc.title)
    pdf_surf.set_metadata(cairo.PDFMetadata.CREATOR, "GEM Draw Plus")
    cr = cairo.Context(pdf_surf)
    render_draw_context(cr, doc, show_grid=False, apply_zoom=False)
    pdf_surf.show_page()
    pdf_surf.finish()
    raw = out.read_bytes()
    return {
        "path": str(out),
        "format": "pdf",
        "bytes": len(raw),
        "sha384": _sha384_bytes(raw),
        "constitutional_flags": dict(CONSTITUTIONAL_FLAGS),
    }


def export_png(doc: DrawDocument, out_path: str | Path, *, show_grid: bool = True) -> dict[str, Any]:
    """Export DrawDocument to PNG with SHA-384 receipt."""
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    surf = render_draw_surface(doc, show_grid=show_grid)
    surf.write_to_png(str(out))
    raw = out.read_bytes()
    return {
        "path": str(out),
        "format": "png",
        "bytes": len(raw),
        "sha384": _sha384_bytes(raw),
        "constitutional_flags": dict(CONSTITUTIONAL_FLAGS),
    }


def _hex_to_rgba(hex_str: str, alpha: float = 1.0) -> tuple[float, float, float, float]:
    s = str(hex_str or "#000000").lstrip("#")
    if len(s) != 6:
        return _DEFAULT_INK
    return (int(s[0:2], 16) / 255.0, int(s[2:4], 16) / 255.0, int(s[4:6], 16) / 255.0, alpha)


def draw_document_to_atelier(doc: DrawDocument) -> dict[str, Any]:
    """Convert a DrawDocument into an Atelier JSON dict for native .GEM VDI Metafile encoding."""
    objs: list[dict[str, Any]] = []
    bg_hex = _rgba_to_hex(doc.background_rgba)
    for sh in sorted(doc.shapes, key=lambda s: s.layer):
        stroke_hex = _rgba_to_hex(sh.stroke_rgba)
        eff_fill = sh.effective_fill_rgba(doc.background_rgba)
        # True opaque Hollow Fill emits opaque background fill (distinct from transparent Open hollow=True)
        fill_hex = _rgba_to_hex(eff_fill) if eff_fill is not None else bg_hex
        is_open = eff_fill is None
        fill_interior = 1 if eff_fill is not None else 0
        layer_id = sh.layer + 1
        if sh.kind == "rect":
            objs.append({
                "id": sh.shape_id, "layer": layer_id, "kind": "rectangle",
                "x": sh.x, "y": sh.y, "w": sh.w, "h": sh.h,
                "stroke": stroke_hex, "fill": fill_hex, "hollow": is_open,
                "hollowFill": sh.hollow_fill, "fillInterior": fill_interior,
                "width": sh.stroke_width,
            })
        elif sh.kind == "circle":
            objs.append({
                "id": sh.shape_id, "layer": layer_id, "kind": "ellipse",
                "x": sh.x, "y": sh.y, "w": sh.w, "h": sh.h,
                "stroke": stroke_hex, "fill": fill_hex, "hollow": is_open,
                "hollowFill": sh.hollow_fill, "fillInterior": fill_interior,
                "width": sh.stroke_width,
            })
        elif sh.kind == "arc":
            # Exact VDI CCW 0.1-degree angles (no vertical inversion!)
            beg_deg = vdi_angle_tenths(sh.start_angle_deg) / 10.0
            sweep = vdi_arc_sweep_deg(sh.start_angle_deg, sh.end_angle_deg)
            end_deg = vdi_angle_tenths(sh.start_angle_deg + sweep) / 10.0
            objs.append({
                "id": sh.shape_id, "layer": layer_id, "kind": "arc",
                "x": sh.x, "y": sh.y, "w": sh.w, "h": sh.h,
                "startAngleDeg": beg_deg, "endAngleDeg": end_deg,
                "pie": eff_fill is not None,
                "stroke": stroke_hex, "fill": fill_hex, "hollow": is_open,
                "hollowFill": sh.hollow_fill, "fillInterior": fill_interior,
                "width": sh.stroke_width,
            })
        elif sh.kind in ("line", "arrow"):
            entry: dict[str, Any] = {
                "id": sh.shape_id, "layer": layer_id, "kind": "line",
                "x1": sh.x, "y1": sh.y, "x2": sh.x + sh.w, "y2": sh.y + sh.h,
                "stroke": stroke_hex, "fill": fill_hex, "hollow": True,
                "width": sh.stroke_width,
            }
            if sh.kind == "arrow":
                entry["lineEnds"] = [0, 1]
            objs.append(entry)
        elif sh.kind in ("polyline", "connector"):
            pts = sh.points if len(sh.points) >= 2 else [(sh.x, sh.y), (sh.x + sh.w, sh.y + sh.h)]
            objs.append({
                "id": sh.shape_id, "layer": layer_id, "kind": "sketch",
                "points": [{"x": px, "y": py} for px, py in pts],
                "stroke": stroke_hex, "fill": fill_hex, "hollow": is_open,
                "width": sh.stroke_width,
            })
        elif sh.kind == "text":
            objs.append({
                "id": sh.shape_id, "layer": layer_id, "kind": "text",
                "x": sh.x, "y": sh.y + sh.font_size, "text": sh.label,
                "stroke": stroke_hex, "fill": stroke_hex, "fontSize": sh.font_size,
            })
        if sh.label and sh.kind != "text":
            cx, cy = sh.center()
            objs.append({
                "id": f"{sh.shape_id}_lbl", "layer": layer_id, "kind": "text",
                "x": cx, "y": cy, "text": sh.label, "textAlign": [1, 1],
                "stroke": stroke_hex, "fill": stroke_hex, "fontSize": sh.font_size,
            })
    return {
        "title": doc.title,
        "canvas": {"width": int(round(doc.width)), "height": int(round(doc.height))},
        "layers": {str(i): True for i in range(1, 102)},
        "objects": objs,
    }


def export_gem(doc: DrawDocument, out_path: str | Path) -> dict[str, Any]:
    """Export DrawDocument directly to an authentic 0xFFFF GEM VDI Metafile (.GEM) with SHA-384 receipt."""
    from .gem_formats.metafile import write_gem

    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    raw = write_gem(draw_document_to_atelier(doc))
    out.write_bytes(raw)
    return {
        "path": str(out),
        "format": "gem",
        "bytes": len(raw),
        "sha384": _sha384_bytes(raw),
        "constitutional_flags": dict(CONSTITUTIONAL_FLAGS),
    }


def import_gem_document(path_or_bytes: str | Path | bytes) -> DrawDocument:
    """Import an authentic .GEM VDI Metafile into a DrawDocument."""
    from .gem_formats.metafile import read_gem_document

    raw = path_or_bytes if isinstance(path_or_bytes, (bytes, bytearray)) else Path(path_or_bytes).read_bytes()
    atelier = read_gem_document(bytes(raw))
    cw = float(atelier.get("canvas", {}).get("width", 800))
    ch = float(atelier.get("canvas", {}).get("height", 520))
    scale_back = 1.0
    if cw > 2400.0 or ch > 2400.0:
        scale_back = min(800.0 / cw, 520.0 / ch)
    doc = DrawDocument(
        title=str(atelier.get("source_format", {}).get("name", "Imported GEM Metafile")),
        width=max(64.0, round(cw * scale_back, 1)),
        height=max(64.0, round(ch * scale_back, 1)),
        snap_enabled=False,
    )
    for idx, obj in enumerate(atelier.get("objects", [])):
        kind = obj.get("kind")
        sid = str(obj.get("id") or f"gem_{idx + 1}")
        stroke = _hex_to_rgba(obj.get("stroke", "#000000"), 1.0)
        fill = None if obj.get("hollow", True) else _hex_to_rgba(obj.get("fill", "#ffffff"), 0.85)
        lw = max(0.5, float(obj.get("width", 1.25)) * scale_back)
        if kind == "rectangle":
            doc.shapes.append(DrawShape(
                shape_id=sid, kind="rect",
                x=float(obj["x"]) * scale_back, y=float(obj["y"]) * scale_back,
                w=float(obj["w"]) * scale_back, h=float(obj["h"]) * scale_back,
                stroke_width=lw, stroke_rgba=stroke, fill_rgba=fill,
            ))
        elif kind == "ellipse":
            doc.shapes.append(DrawShape(
                shape_id=sid, kind="circle",
                x=float(obj["x"]) * scale_back, y=float(obj["y"]) * scale_back,
                w=float(obj["w"]) * scale_back, h=float(obj["h"]) * scale_back,
                stroke_width=lw, stroke_rgba=stroke, fill_rgba=fill,
            ))
        elif kind == "arc":
            arc_fill = fill if obj.get("pie") and not obj.get("hollow", True) else None
            doc.shapes.append(DrawShape(
                shape_id=sid, kind="arc",
                x=float(obj["x"]) * scale_back, y=float(obj["y"]) * scale_back,
                w=float(obj["w"]) * scale_back, h=float(obj["h"]) * scale_back,
                start_angle_deg=float(obj.get("startAngleDeg", 0.0)),
                end_angle_deg=float(obj.get("endAngleDeg", 180.0)),
                stroke_width=lw, stroke_rgba=stroke, fill_rgba=arc_fill,
            ))
        elif kind == "line":
            x1, y1 = float(obj["x1"]) * scale_back, float(obj["y1"]) * scale_back
            x2, y2 = float(obj["x2"]) * scale_back, float(obj["y2"]) * scale_back
            doc.shapes.append(DrawShape(
                shape_id=sid, kind="line",
                x=x1, y=y1, w=x2 - x1, h=y2 - y1,
                stroke_width=lw, stroke_rgba=stroke,
            ))
        elif kind in ("sketch", "quill"):
            pts = [(float(p["x"]) * scale_back, float(p["y"]) * scale_back) for p in obj.get("points", [])]
            if len(pts) >= 2:
                doc.shapes.append(DrawShape(
                    shape_id=sid, kind="polyline",
                    x=pts[0][0], y=pts[0][1], w=pts[-1][0] - pts[0][0], h=pts[-1][1] - pts[0][1],
                    points=pts, stroke_width=lw, stroke_rgba=stroke,
                ))
        elif kind == "text":
            doc.shapes.append(DrawShape(
                shape_id=sid, kind="text",
                x=float(obj["x"]) * scale_back, y=float(obj["y"]) * scale_back,
                w=120.0, h=16.0, label=str(obj.get("text", "")),
                font_size=float(obj.get("fontSize", 12.0)), stroke_rgba=stroke,
            ))
    return doc


# ---------------------------------------------------------------------------
# Twin-MFDB Backing Store + 1-Blit Undo + rc_intersect (Balma & Fitler Ch 5 DEMO)
# ---------------------------------------------------------------------------


def rc_intersect(
    a: tuple[int, int, int, int],
    b: tuple[int, int, int, int],
) -> tuple[int, int, int, int] | None:
    """Balma & Fitler DEMO rc_intersect(GRECT, GRECT) -> clipped (x, y, w, h) or None."""
    tx = max(int(a[0]), int(b[0]))
    ty = max(int(a[1]), int(b[1]))
    tw = min(int(a[0]) + int(a[2]), int(b[0]) + int(b[2]))
    th = min(int(a[1]) + int(a[3]), int(b[1]) + int(b[3]))
    if tw <= tx or th <= ty:
        return None
    return (tx, ty, tw - tx, th - ty)


class GemDrawBackingStore:
    """Twin-MFDB PyCairo backing store with 1-blit Undo/Redo and dirty-rect clipping.

    Modeled on Digital Research GEM DEMO (Balma & Fitler 1986, Ch 5 pp. 280-286):
      - `draw_mfdb`: cached full rasterization of `DrawDocument` (0 scene re-execution on expose/hover).
      - `undo_mfdb`: twin offscreen snapshot ring enabling instant 1-blit Undo/Redo.
      - `blit_to(cr, dirty_rect)`: clips via `rc_intersect` and copies only the dirty sub-rectangle.
    """

    def __init__(self, doc: DrawDocument, *, show_grid: bool = True, max_undo: int = 16) -> None:
        self._doc = doc
        self._show_grid = bool(show_grid)
        self._max_undo = max(2, int(max_undo))
        self.draw_mfdb: cairo.ImageSurface | None = None
        self.undo_stack: list[tuple[list[dict[str, Any]], cairo.ImageSurface]] = []
        self.redo_stack: list[tuple[list[dict[str, Any]], cairo.ImageSurface]] = []
        self.raster_builds: int = 0
        self.blit_count: int = 0
        self._dirty: bool = True

    def invalidate(self) -> None:
        self._dirty = True

    def _clone_surface(self, src: cairo.ImageSurface) -> cairo.ImageSurface:
        dst = cairo.ImageSurface(cairo.FORMAT_ARGB32, src.get_width(), src.get_height())
        cr = cairo.Context(dst)
        cr.set_operator(cairo.OPERATOR_SOURCE)
        cr.set_source_surface(src, 0.0, 0.0)
        cr.paint()
        dst.flush()
        return dst

    def ensure_surface(self) -> cairo.ImageSurface:
        zoom = self._doc.zoom_pct / 100.0
        target_w = max(64, int(round(self._doc.width * zoom)))
        target_h = max(64, int(round(self._doc.height * zoom)))
        if (
            self._dirty
            or self.draw_mfdb is None
            or self.draw_mfdb.get_width() != target_w
            or self.draw_mfdb.get_height() != target_h
        ):
            self.draw_mfdb = render_draw_surface(
                self._doc, width=target_w, height=target_h, show_grid=self._show_grid
            )
            self.raster_builds += 1
            self._dirty = False
        return self.draw_mfdb

    def snapshot_for_undo(self) -> None:
        """Capture current DrawDocument + draw_mfdb into twin undo_mfdb before a mutation."""
        surf = self.ensure_surface()
        state = [s.to_dict() for s in self._doc.shapes]
        self.undo_stack.append((state, self._clone_surface(surf)))
        if len(self.undo_stack) > self._max_undo:
            self.undo_stack.pop(0)
        self.redo_stack.clear()

    def undo(self) -> bool:
        """1-blit Undo restoring both document shapes and pre-rendered undo_mfdb."""
        if not self.undo_stack:
            return False
        cur_surf = self.ensure_surface()
        cur_state = [s.to_dict() for s in self._doc.shapes]
        self.redo_stack.append((cur_state, self._clone_surface(cur_surf)))
        prev_state, prev_surf = self.undo_stack.pop()
        self._doc.shapes = [DrawShape.from_dict(d) for d in prev_state]
        self.draw_mfdb = prev_surf
        self._dirty = False
        return True

    def redo(self) -> bool:
        """1-blit Redo restoring saved redo_mfdb without re-rasterizing."""
        if not self.redo_stack:
            return False
        cur_surf = self.ensure_surface()
        cur_state = [s.to_dict() for s in self._doc.shapes]
        self.undo_stack.append((cur_state, self._clone_surface(cur_surf)))
        next_state, next_surf = self.redo_stack.pop()
        self._doc.shapes = [DrawShape.from_dict(d) for d in next_state]
        self.draw_mfdb = next_surf
        self._dirty = False
        return True

    def blit_to(
        self,
        cr: cairo.Context,
        dirty_rect: tuple[int, int, int, int] | None = None,
    ) -> tuple[int, int, int, int] | None:
        """Copy draw_mfdb to destination Cairo context clipped to `dirty_rect` via `rc_intersect`."""
        surf = self.ensure_surface()
        full = (0, 0, surf.get_width(), surf.get_height())
        box = full if dirty_rect is None else rc_intersect(full, dirty_rect)
        if box is None:
            return None
        cr.save()
        cr.rectangle(box[0], box[1], box[2], box[3])
        cr.clip()
        cr.set_source_surface(surf, 0.0, 0.0)
        cr.paint()
        cr.restore()
        self.blit_count += 1
        return box


# ---------------------------------------------------------------------------
# Theme-Neutral GTK3 Draw Plus Studio View (Lazy GTK Import)
# ---------------------------------------------------------------------------


def _import_gtk() -> tuple[Any, Any, Any]:
    import gi

    gi.require_version("Gtk", "3.0")
    from gi.repository import Gdk, GLib, Gtk

    return Gtk, Gdk, GLib


class GemDrawStudioView:
    """Theme-neutral GTK3 GEM Draw Plus canvas with Twin-MFDB backing store & 125ms idle timer."""

    IDLE_CURSOR_MS: int = 125

    def __init__(
        self,
        document: DrawDocument | None = None,
        *,
        on_export_svg: Callable[[DrawDocument], Any] | None = None,
        on_export_pdf: Callable[[DrawDocument], Any] | None = None,
        on_export_gem: Callable[[DrawDocument], Any] | None = None,
    ) -> None:
        Gtk, Gdk, GLib = _import_gtk()
        self._Gtk = Gtk
        self._Gdk = Gdk
        self._GLib = GLib
        self._on_export_svg = on_export_svg
        self._on_export_pdf = on_export_pdf
        self._on_export_gem = on_export_gem
        self._doc: DrawDocument = document or DrawDocument(title="GEM Draw Plus Canvas")
        self._backing = GemDrawBackingStore(self._doc, show_grid=True)
        self._active_tool: str = "rect"
        self._selected_idx: int = -1
        self._hover_xy: tuple[float, float] | None = None
        self._idle_timer_id: int | None = None
        self._cursor_sleeping: bool = True
        self.widget = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self._build_ui()

    def _build_ui(self) -> None:
        Gtk = self._Gtk
        Gdk = self._Gdk

        bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        bar.get_style_context().add_class("gem-draw-bar")

        self.snap_chk = Gtk.CheckButton(label="Snap Grid")
        self.snap_chk.set_active(self._doc.snap_enabled)
        self.snap_chk.connect("toggled", self._on_snap_toggled)
        bar.pack_start(self.snap_chk, False, False, 0)

        self.zoom_spin = Gtk.SpinButton.new_with_range(MIN_ZOOM_PCT, MAX_ZOOM_PCT, 25)
        self.zoom_spin.set_value(self._doc.zoom_pct)
        self.zoom_spin.set_tooltip_text("Canvas Zoom (50..800%)")
        self.zoom_spin.connect("value-changed", self._on_zoom_changed)
        bar.pack_start(self.zoom_spin, False, False, 0)

        rot_btn = Gtk.Button(label="Rotate +15 deg")
        rot_btn.get_style_context().add_class("gem-draw-btn")
        rot_btn.connect("clicked", lambda *_: self.rotate_selected(15.0))
        bar.pack_start(rot_btn, False, False, 0)

        dup_btn = Gtk.Button(label="Duplicate")
        dup_btn.get_style_context().add_class("gem-draw-btn")
        dup_btn.connect("clicked", lambda *_: self.duplicate_selected())
        bar.pack_start(dup_btn, False, False, 0)

        undo_btn = Gtk.Button(label="Undo")
        undo_btn.get_style_context().add_class("gem-draw-btn")
        undo_btn.connect("clicked", lambda *_: self.undo())
        bar.pack_start(undo_btn, False, False, 0)

        redo_btn = Gtk.Button(label="Redo")
        redo_btn.get_style_context().add_class("gem-draw-btn")
        redo_btn.connect("clicked", lambda *_: self.redo())
        bar.pack_start(redo_btn, False, False, 0)

        self.import_gem_btn = Gtk.Button(label="Import .GEM")
        self.import_gem_btn.get_style_context().add_class("gem-draw-btn")
        self.import_gem_btn.set_tooltip_text("Import authentic .GEM / .PTS VDI records via caustic.gem_formats")
        self.import_gem_btn.connect("clicked", lambda *_: self.import_gem_file())
        bar.pack_end(self.import_gem_btn, False, False, 0)

        gem_btn = Gtk.Button(label="Export .GEM")
        gem_btn.get_style_context().add_class("gem-draw-btn")
        gem_btn.connect("clicked", lambda *_: self._on_export_gem and self._on_export_gem(self._doc))
        bar.pack_end(gem_btn, False, False, 0)

        pdf_btn = Gtk.Button(label="Export PDF")
        pdf_btn.get_style_context().add_class("gem-draw-btn")
        pdf_btn.connect("clicked", lambda *_: self._on_export_pdf and self._on_export_pdf(self._doc))
        bar.pack_end(pdf_btn, False, False, 0)

        svg_btn = Gtk.Button(label="Export SVG")
        svg_btn.get_style_context().add_class("gem-draw-btn")
        svg_btn.get_style_context().add_class("gem-draw-btn-active")
        svg_btn.connect("clicked", lambda *_: self._on_export_svg and self._on_export_svg(self._doc))
        bar.pack_end(svg_btn, False, False, 0)

        self.widget.pack_start(bar, False, False, 0)

        body = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)

        pal = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        pal.set_size_request(156, -1)
        pal.get_style_context().add_class("gem-draw-palette")

        phdr = Gtk.Label(label="PRIMITIVES", xalign=0)
        phdr.get_style_context().add_class("gem-draw-sec-hdr")
        pal.pack_start(phdr, False, False, 0)
        for kind in VALID_SHAPE_KINDS:
            b = Gtk.Button(label=kind.title())
            b.get_style_context().add_class("gem-draw-btn")
            b.connect("clicked", lambda _b, k=kind: self._set_tool(k))
            pal.pack_start(b, False, False, 0)

        shdr = Gtk.Label(label="SYMBOLS", xalign=0)
        shdr.get_style_context().add_class("gem-draw-sec-hdr")
        pal.pack_start(shdr, False, False, 4)
        for sym_id, spec in DRAW_SYMBOL_LIBRARY.items():
            sb = Gtk.Button(label=spec["name"])
            sb.get_style_context().add_class("gem-draw-btn")
            sb.connect("clicked", lambda _b, sid=sym_id: self.insert_symbol(sid))
            pal.pack_start(sb, False, False, 0)

        body.pack_start(pal, False, False, 0)

        self.canvas = Gtk.DrawingArea()
        self.canvas.set_size_request(440, 320)
        self.canvas.add_events(
            Gdk.EventMask.BUTTON_PRESS_MASK
            | Gdk.EventMask.POINTER_MOTION_MASK
            | Gdk.EventMask.LEAVE_NOTIFY_MASK
        )
        self.canvas.connect("draw", self._on_draw)
        self.canvas.connect("button-press-event", self._on_canvas_click)
        self.canvas.connect("motion-notify-event", self._on_canvas_motion)
        self.canvas.connect("leave-notify-event", self._on_canvas_leave)
        body.pack_start(self.canvas, True, True, 0)

        self.widget.pack_start(body, True, True, 0)

        self.readout_lbl = Gtk.Label(label="", xalign=0)
        self.readout_lbl.get_style_context().add_class("gem-draw-readout")
        self.widget.pack_end(self.readout_lbl, False, False, 0)
        self._update_readout()

    def current_document(self) -> DrawDocument:
        return self._doc

    def set_telemetry(self, summary: Mapping[str, Any]) -> None:
        self._doc.bind_telemetry(summary)
        self._backing.invalidate()
        self._update_readout()
        self.canvas.queue_draw()

    def import_gem_file(self, path: Path | None = None) -> dict[str, Any]:
        from .gem_formats import import_gem_into_draw_shapes

        target = path
        if target is None:
            cand = Path.home() / "proprietary" / "nuclide-gem-core47-ai" / "floppy_vault" / "pt2_dos_drive" / "PT" / "CERN" / "CERN_5TK.GEM"
            if cand.is_file():
                target = cand
        if target is None or not Path(target).is_file():
            return {"ok": False, "error": "no .GEM file provided"}
        res = import_gem_into_draw_shapes(Path(target))
        existing_ids = {s.shape_id for s in self._doc.shapes}
        self._backing.snapshot_for_undo()
        for idx, item in enumerate(res.get("shapes", [])[:24]):
            k = item.get("kind")
            sid = f"gem_imp_{idx + 1}"
            while sid in existing_ids:
                idx += 1
                sid = f"gem_imp_{idx + 1}"
            if k == "rect":
                existing_ids.add(sid)
                self._doc.shapes.append(
                    DrawShape(
                        shape_id=sid,
                        kind="rect",
                        x=float(item["x"]),
                        y=float(item["y"]),
                        w=float(item["w"]),
                        h=float(item["h"]),
                        label="GEM",
                    )
                )
            elif k == "text":
                existing_ids.add(sid)
                self._doc.shapes.append(
                    DrawShape(
                        shape_id=sid,
                        kind="text",
                        x=float(item["x"]),
                        y=float(item["y"]),
                        w=160.0,
                        h=24.0,
                        label=str(item.get("text", ""))[:40],
                    )
                )
        self._backing.invalidate()
        self._update_readout()
        if hasattr(self, "canvas"):
            self.canvas.queue_draw()
        return res

    def _set_tool(self, kind: str) -> None:
        self._active_tool = kind
        self._update_readout()

    def insert_symbol(self, symbol_name: str) -> None:
        self._backing.snapshot_for_undo()
        offset = 32.0 + (len(self._doc.shapes) % 5) * 28.0
        self._doc.insert_symbol(symbol_name, x=offset, y=offset)
        self._selected_idx = len(self._doc.shapes) - 1
        self._backing.invalidate()
        self._update_readout()
        self.canvas.queue_draw()

    def rotate_selected(self, delta_deg: float) -> None:
        if 0 <= self._selected_idx < len(self._doc.shapes):
            self._backing.snapshot_for_undo()
            self._doc.rotate_shape(self._selected_idx, delta_deg)
            self._backing.invalidate()
            self._update_readout()
            self.canvas.queue_draw()

    def duplicate_selected(self) -> None:
        if 0 <= self._selected_idx < len(self._doc.shapes):
            self._backing.snapshot_for_undo()
            self._doc.duplicate_shape(self._selected_idx)
            self._selected_idx = len(self._doc.shapes) - 1
            self._backing.invalidate()
            self._update_readout()
            self.canvas.queue_draw()

    def undo(self) -> bool:
        if self._backing.undo():
            self._selected_idx = len(self._doc.shapes) - 1
            self._update_readout()
            self.canvas.queue_draw()
            return True
        return False

    def redo(self) -> bool:
        if self._backing.redo():
            self._selected_idx = len(self._doc.shapes) - 1
            self._update_readout()
            self.canvas.queue_draw()
            return True
        return False

    def _disarm_idle_timer(self) -> None:
        if self._idle_timer_id is not None:
            try:
                self._GLib.source_remove(self._idle_timer_id)
            except Exception:
                pass
            self._idle_timer_id = None

    def _on_idle_timeout(self) -> bool:
        """Self-disarming 125ms DEMO timer: 0% CPU wakeups while stationary."""
        self._idle_timer_id = None
        self._cursor_sleeping = True
        self._update_readout()
        return False  # remove GLib timeout until next pointer motion

    def _on_canvas_motion(self, _w: Any, ev: Any) -> bool:
        zoom = self._doc.zoom_pct / 100.0
        self._hover_xy = (float(ev.x) / zoom, float(ev.y) / zoom)
        self._cursor_sleeping = False
        self._disarm_idle_timer()
        self._idle_timer_id = self._GLib.timeout_add(self.IDLE_CURSOR_MS, self._on_idle_timeout)
        return False

    def _on_canvas_leave(self, _w: Any, _ev: Any) -> bool:
        self._hover_xy = None
        self._disarm_idle_timer()
        self._cursor_sleeping = True
        self._update_readout()
        return False

    def _on_snap_toggled(self, chk: Any) -> None:
        self._doc.snap_enabled = bool(chk.get_active())
        self._update_readout()

    def _on_zoom_changed(self, spin: Any) -> None:
        self._doc.set_zoom(int(spin.get_value()))
        self._backing.invalidate()
        self._update_readout()
        self.canvas.queue_draw()

    def _on_canvas_click(self, _w: Any, ev: Any) -> bool:
        self._backing.snapshot_for_undo()
        zoom = self._doc.zoom_pct / 100.0
        wx = float(ev.x) / zoom
        wy = float(ev.y) / zoom
        sh = DrawShape(
            shape_id=f"{self._active_tool}_{len(self._doc.shapes) + 1}",
            kind=self._active_tool,
            x=wx,
            y=wy,
            w=80.0,
            h=48.0,
            label=self._active_tool.title(),
        )
        self._doc.add_shape(sh)
        self._selected_idx = len(self._doc.shapes) - 1
        self._backing.invalidate()
        self._update_readout()
        self.canvas.queue_draw()
        return True

    def _update_readout(self) -> None:
        self.readout_lbl.set_text(
            f"Tool: {self._active_tool} | Zoom: {self._doc.zoom_pct}% | "
            f"Snap: {'ON' if self._doc.snap_enabled else 'OFF'} | Shapes: {len(self._doc.shapes)} | "
            f"Undo: {len(self._backing.undo_stack)}"
        )

    def _on_draw(self, _w: Any, cr: cairo.Context) -> bool:
        x0, y0, x1, y1 = cr.clip_extents()
        dirty = (
            int(math.floor(x0)),
            int(math.floor(y0)),
            max(1, int(math.ceil(x1 - x0))),
            max(1, int(math.ceil(y1 - y0))),
        )
        self._backing.blit_to(cr, dirty_rect=dirty)
        return True


__all__ = [
    "ALL_DR_DRAW_VECTOR_FONTS",
    "CONSTITUTIONAL_FLAGS",
    "DR_DRAW_EXTENDED_VECTOR_FONTS",
    "DR_DRAW_FONT_SLOTS",
    "DR_DRAW_VECTOR_FONTS",
    "DRAW_PAGE_LAYOUTS",
    "DRAW_STUDIO_CSS",
    "DRAW_SYMBOL_LIBRARY",
    "DROP_SHADOW_MIN_PX",
    "DROP_SHADOW_RATIO_K",
    "GRID_DENSITY_MIN_SCREEN_PX",
    "KAPPA_CUBIC_CIRCLE",
    "MAX_ZOOM_PCT",
    "MIN_ZOOM_PCT",
    "PIX_SCHEMA_VERSION",
    "VALID_ALIGN_MODES",
    "VALID_END_STYLES",
    "VALID_SHAPE_KINDS",
    "ZOOM_PRESET_LEVELS",
    "DRDrawFontSlotTable",
    "DrawDocument",
    "DrawShape",
    "GemDrawBackingStore",
    "GemDrawStudioView",
    "ShapeGroup",
    "align_shapes",
    "box_fit_text_scale",
    "compute_11x17_tiling",
    "compute_zoom_full",
    "copy_shapes_between_docs",
    "distribute_shapes",
    "draw_document_to_atelier",
    "duplicate_shape",
    "ellipse_cubic_bezier_svg_d",
    "export_gem",
    "export_pdf",
    "export_pix",
    "export_png",
    "export_svg",
    "flip_shapes",
    "get_vector_font_glyph",
    "group_shapes",
    "import_gem_document",
    "import_pix",
    "instantiate_symbol",
    "is_snap_active_for_zoom",
    "layout_vector_text_strokes",
    "load_draw_json",
    "move_group",
    "put_in_back",
    "put_in_front",
    "rc_intersect",
    "recolor_group",
    "render_draw_context",
    "render_draw_surface",
    "render_panner_minimap_cairo",
    "render_panner_minimap_surface",
    "render_vector_text_cairo",
    "resolve_group_leaf_shapes",
    "rotate_shape",
    "save_draw_json",
    "scale_group",
    "scale_markers_spacing_only",
    "select_in_box",
    "set_layout_mode",
    "set_zoom",
    "snap_point",
    "ungroup_shapes",
    "vdi_angle_tenths",
    "vdi_arc_point",
    "vdi_arc_sweep_deg",
]
