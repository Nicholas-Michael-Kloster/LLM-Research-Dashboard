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
from typing import Any, Callable, Mapping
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

MIN_ZOOM_PCT: int = 50
MAX_ZOOM_PCT: int = 400

_DEFAULT_INK: tuple[float, float, float, float] = (0.067, 0.067, 0.067, 1.0)
_GEM_BLUE_FILL: tuple[float, float, float, float] = (0.114, 0.306, 0.847, 0.14)
_GEM_PINK_FILL: tuple[float, float, float, float] = (0.925, 0.282, 0.600, 0.14)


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
    """Structured vector drawing primitive for GEM Draw Plus."""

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

    def center(self) -> tuple[float, float]:
        if self.points and self.kind in ("polyline", "connector"):
            xs = [p[0] for p in self.points]
            ys = [p[1] for p in self.points]
            return ((min(xs) + max(xs)) * 0.5, (min(ys) + max(ys)) * 0.5)
        return (self.x + self.w * 0.5, self.y + self.h * 0.5)

    def to_dict(self) -> dict[str, Any]:
        return {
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
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> DrawShape:
        pts = [(float(p[0]), float(p[1])) for p in data.get("points", [])]
        fill = (
            _norm_rgba(data.get("fill_rgba"), _DEFAULT_INK)
            if data.get("fill_rgba") is not None
            else None
        )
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
    """Structured vector drawing document supporting snap-to-grid, layers & zoom."""

    title: str = "GEM Draw Plus Diagram"
    width: float = 800.0
    height: float = 520.0
    grid_px: int = 16
    snap_enabled: bool = True
    zoom_pct: int = 100
    shapes: list[DrawShape] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        self.grid_px = max(2, int(self.grid_px))
        self.zoom_pct = max(MIN_ZOOM_PCT, min(MAX_ZOOM_PCT, int(self.zoom_pct)))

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
        use_snap = self.snap_enabled if snap is None else snap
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
        sx, sy = self.snap_point(x, y) if self.snap_enabled else (float(x), float(y))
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
        return {
            "schema": "gem.draw.doc.v1",
            "title": self.title,
            "width": self.width,
            "height": self.height,
            "grid_px": self.grid_px,
            "snap_enabled": self.snap_enabled,
            "zoom_pct": self.zoom_pct,
            "shapes": [s.to_dict() for s in self.shapes],
            "metadata": dict(self.metadata),
            "constitutional_flags": dict(CONSTITUTIONAL_FLAGS),
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> DrawDocument:
        return cls(
            title=str(data.get("title", "GEM Draw Plus Diagram")),
            width=float(data.get("width", 800.0)),
            height=float(data.get("height", 520.0)),
            grid_px=int(data.get("grid_px", 16)),
            snap_enabled=bool(data.get("snap_enabled", True)),
            zoom_pct=int(data.get("zoom_pct", 100)),
            shapes=[DrawShape.from_dict(s) for s in data.get("shapes", []) if isinstance(s, Mapping)],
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
    """Set DrawDocument zoom percentage clamped to `50..400`."""
    doc.zoom_pct = max(MIN_ZOOM_PCT, min(MAX_ZOOM_PCT, int(pct)))
    return doc.zoom_pct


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


def _draw_shape_cairo(cr: cairo.Context, sh: DrawShape) -> None:
    cr.save()
    cx, cy = sh.center()
    if abs(sh.rotation_deg) > 1e-6:
        cr.translate(cx, cy)
        cr.rotate(math.radians(sh.rotation_deg))
        cr.translate(-cx, -cy)

    cr.set_line_width(sh.stroke_width)
    if sh.dash_pattern:
        cr.set_dash(sh.dash_pattern)

    if sh.kind == "rect":
        cr.rectangle(sh.x, sh.y, sh.w, sh.h)
        if sh.fill_rgba is not None:
            cr.set_source_rgba(*sh.fill_rgba)
            cr.fill_preserve()
        cr.set_source_rgba(*sh.stroke_rgba)
        cr.stroke()
    elif sh.kind == "circle":
        rx = max(1.0, abs(sh.w) * 0.5)
        ry = max(1.0, abs(sh.h) * 0.5)
        cr.save()
        cr.translate(sh.x + rx, sh.y + ry)
        cr.scale(rx, ry)
        cr.arc(0.0, 0.0, 1.0, 0.0, 2.0 * math.pi)
        cr.restore()
        if sh.fill_rgba is not None:
            cr.set_source_rgba(*sh.fill_rgba)
            cr.fill_preserve()
        cr.set_source_rgba(*sh.stroke_rgba)
        cr.stroke()
    elif sh.kind == "arc":
        rx = max(1.0, abs(sh.w) * 0.5)
        ry = max(1.0, abs(sh.h) * 0.5)
        cr.save()
        cr.translate(sh.x + rx, sh.y + ry)
        cr.scale(rx, ry)
        cr.arc(0.0, 0.0, 1.0, math.radians(sh.start_angle_deg), math.radians(sh.end_angle_deg))
        cr.restore()
        cr.set_source_rgba(*sh.stroke_rgba)
        cr.stroke()
    elif sh.kind == "line":
        cr.set_source_rgba(*sh.stroke_rgba)
        cr.move_to(sh.x, sh.y)
        cr.line_to(sh.x + sh.w, sh.y + sh.h)
        cr.stroke()
    elif sh.kind == "arrow":
        cr.set_source_rgba(*sh.stroke_rgba)
        x1, y1 = sh.x + sh.w, sh.y + sh.h
        cr.move_to(sh.x, sh.y)
        cr.line_to(x1, y1)
        cr.stroke()
        _draw_arrowhead(cr, sh.x, sh.y, x1, y1)
    elif sh.kind in ("polyline", "connector"):
        pts = sh.points if len(sh.points) >= 2 else [(sh.x, sh.y), (sh.x + sh.w, sh.y + sh.h)]
        cr.set_source_rgba(*sh.stroke_rgba)
        cr.move_to(pts[0][0], pts[0][1])
        for px, py in pts[1:]:
            cr.line_to(px, py)
        cr.stroke()
        if sh.kind == "connector":
            # Terminal port dots
            for end_x, end_y in (pts[0], pts[-1]):
                cr.arc(end_x, end_y, 2.5, 0.0, 2.0 * math.pi)
                cr.fill()
    elif sh.kind == "text":
        cr.select_font_face("Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_NORMAL)
        cr.set_font_size(sh.font_size)
        cr.set_source_rgba(*sh.stroke_rgba)
        cr.move_to(sh.x, sh.y + sh.font_size)
        cr.show_text(sh.label)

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
    cr.set_source_rgb(1.0, 1.0, 1.0)
    cr.rectangle(0.0, 0.0, w, h)
    cr.fill()

    cr.scale(zoom, zoom)

    if show_grid and doc.grid_px >= 4:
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
        _draw_shape_cairo(cr, sh)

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
    """Export DrawDocument to clean zero-CDN SVG with SHA-384 receipt."""
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    lines: list[str] = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        (
            f'<svg xmlns="http://www.w3.org/2000/svg" '
            f'width="{doc.width:.1f}" height="{doc.height:.1f}" '
            f'viewBox="0 0 {doc.width:.1f} {doc.height:.1f}">'
        ),
        f"  <title>{xml_escape(doc.title)}</title>",
        f'  <rect x="0" y="0" width="{doc.width:.1f}" height="{doc.height:.1f}" fill="#FFFFFF"/>',
    ]
    for sh in sorted(doc.shapes, key=lambda s: s.layer):
        cx, cy = sh.center()
        tf = f' transform="rotate({sh.rotation_deg:.2f} {cx:.2f} {cy:.2f})"' if abs(sh.rotation_deg) > 1e-4 else ""
        stroke = _rgba_to_hex(sh.stroke_rgba)
        fill = _rgba_to_hex(sh.fill_rgba) if sh.fill_rgba is not None else "none"
        fill_op = f' fill-opacity="{sh.fill_rgba[3]:.2f}"' if sh.fill_rgba is not None else ""
        dash = (
            f' stroke-dasharray="{",".join(f"{d:.1f}" for d in sh.dash_pattern)}"'
            if sh.dash_pattern
            else ""
        )
        sid = xml_escape(sh.shape_id)
        if sh.kind == "rect":
            lines.append(
                f'  <rect id="{sid}" x="{sh.x:.2f}" y="{sh.y:.2f}" width="{sh.w:.2f}" height="{sh.h:.2f}" '
                f'stroke="{stroke}" stroke-width="{sh.stroke_width:.2f}" fill="{fill}"{fill_op}{dash}{tf}/>'
            )
        elif sh.kind == "circle":
            r = min(abs(sh.w), abs(sh.h)) * 0.5
            lines.append(
                f'  <circle id="{sid}" cx="{sh.x + sh.w * 0.5:.2f}" cy="{sh.y + sh.h * 0.5:.2f}" r="{r:.2f}" '
                f'stroke="{stroke}" stroke-width="{sh.stroke_width:.2f}" fill="{fill}"{fill_op}{dash}{tf}/>'
            )
        elif sh.kind == "arc":
            rx, ry = max(1.0, abs(sh.w) * 0.5), max(1.0, abs(sh.h) * 0.5)
            acx, acy = sh.x + rx, sh.y + ry
            a0, a1 = math.radians(sh.start_angle_deg), math.radians(sh.end_angle_deg)
            x0, y0 = acx + rx * math.cos(a0), acy + ry * math.sin(a0)
            x1, y1 = acx + rx * math.cos(a1), acy + ry * math.sin(a1)
            large = 1 if abs(sh.end_angle_deg - sh.start_angle_deg) > 180.0 else 0
            lines.append(
                f'  <path id="{sid}" d="M {x0:.2f} {y0:.2f} A {rx:.2f} {ry:.2f} 0 {large} 1 {x1:.2f} {y1:.2f}" '
                f'stroke="{stroke}" stroke-width="{sh.stroke_width:.2f}" fill="none"{dash}{tf}/>'
            )
        elif sh.kind in ("line", "arrow"):
            x1, y1 = sh.x + sh.w, sh.y + sh.h
            lines.append(
                f'  <line id="{sid}" x1="{sh.x:.2f}" y1="{sh.y:.2f}" x2="{x1:.2f}" y2="{y1:.2f}" '
                f'stroke="{stroke}" stroke-width="{sh.stroke_width:.2f}"{dash}{tf}/>'
            )
        elif sh.kind in ("polyline", "connector"):
            pts = sh.points if len(sh.points) >= 2 else [(sh.x, sh.y), (sh.x + sh.w, sh.y + sh.h)]
            pstr = " ".join(f"{px:.2f},{py:.2f}" for px, py in pts)
            lines.append(
                f'  <polyline id="{sid}" points="{pstr}" '
                f'stroke="{stroke}" stroke-width="{sh.stroke_width:.2f}" fill="none"{dash}{tf}/>'
            )
        elif sh.kind == "text":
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
    for sh in sorted(doc.shapes, key=lambda s: s.layer):
        stroke_hex = _rgba_to_hex(sh.stroke_rgba)
        fill_hex = _rgba_to_hex(sh.fill_rgba) if sh.fill_rgba is not None else "#ffffff"
        hollow = sh.fill_rgba is None
        layer_id = sh.layer + 1
        if sh.kind == "rect":
            objs.append({
                "id": sh.shape_id, "layer": layer_id, "kind": "rectangle",
                "x": sh.x, "y": sh.y, "w": sh.w, "h": sh.h,
                "stroke": stroke_hex, "fill": fill_hex, "hollow": hollow,
                "width": sh.stroke_width,
            })
        elif sh.kind == "circle":
            objs.append({
                "id": sh.shape_id, "layer": layer_id, "kind": "ellipse",
                "x": sh.x, "y": sh.y, "w": sh.w, "h": sh.h,
                "stroke": stroke_hex, "fill": fill_hex, "hollow": hollow,
                "width": sh.stroke_width,
            })
        elif sh.kind == "arc":
            objs.append({
                "id": sh.shape_id, "layer": layer_id, "kind": "arc",
                "x": sh.x, "y": sh.y, "w": sh.w, "h": sh.h,
                "startAngleDeg": sh.start_angle_deg, "endAngleDeg": sh.end_angle_deg,
                "stroke": stroke_hex, "fill": fill_hex, "hollow": True,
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
                "stroke": stroke_hex, "fill": fill_hex, "hollow": True,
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
            doc.shapes.append(DrawShape(
                shape_id=sid, kind="arc",
                x=float(obj["x"]) * scale_back, y=float(obj["y"]) * scale_back,
                w=float(obj["w"]) * scale_back, h=float(obj["h"]) * scale_back,
                start_angle_deg=float(obj.get("startAngleDeg", 0.0)),
                end_angle_deg=float(obj.get("endAngleDeg", 180.0)),
                stroke_width=lw, stroke_rgba=stroke, fill_rgba=fill,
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
        self.zoom_spin.set_tooltip_text("Canvas Zoom (50..400%)")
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
        for item in res.get("shapes", [])[:24]:
            k = item.get("kind")
            if k == "rect":
                self._doc.shapes.append(DrawShape(kind="rect", x=float(item["x"]), y=float(item["y"]), width=float(item["w"]), height=float(item["h"]), label="GEM"))
            elif k == "text":
                self._doc.shapes.append(DrawShape(kind="text", x=float(item["x"]), y=float(item["y"]), width=160.0, height=24.0, label=str(item.get("text", ""))[:40]))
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
    "CONSTITUTIONAL_FLAGS",
    "DRAW_STUDIO_CSS",
    "DRAW_SYMBOL_LIBRARY",
    "MAX_ZOOM_PCT",
    "MIN_ZOOM_PCT",
    "VALID_SHAPE_KINDS",
    "DrawDocument",
    "DrawShape",
    "GemDrawBackingStore",
    "GemDrawStudioView",
    "draw_document_to_atelier",
    "duplicate_shape",
    "export_gem",
    "export_pdf",
    "export_png",
    "export_svg",
    "import_gem_document",
    "instantiate_symbol",
    "load_draw_json",
    "rc_intersect",
    "render_draw_context",
    "render_draw_surface",
    "rotate_shape",
    "save_draw_json",
    "set_zoom",
    "snap_point",
]
