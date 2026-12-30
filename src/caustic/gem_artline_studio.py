"""Clean-Room GEM Artline Vector Effects Engine (Pillar 14: 1989 Suite).

Provides a 100% headless-testable pure-Python + PyCairo vector graphics and
typographic warp studio modeled on Digital Research GEM Artline:

  - `BezierPath`: cubic/quadratic/line vector paths with Cairo + SVG rendering.
  - `TextWarpSpec`: 5 geometric text warp modes (`straight`, `arc`, `wave`,
    `twist`, `shear`) with deterministic per-glyph transform emission.
  - `ArtlineScene`: `.gemart.json` save/load with SHA-384 provenance and
    optional live GEM telemetry interpolation.
  - Built-in Halbwachs Monochrome Technical Diagram Mode
    (`build_halbwachs_wrapper_scene`): crisp `#111111` ink on `#FFFFFF` paper,
    `1.0 pt` strokes, dashed `P'` wrapper box, sharp module/observer rects,
    circle automaton states, and `INPUT? / OUTPUT!` monospace edge signals.
  - Deterministic Color Separation Preview (`render_separation_plate`) across
    `composite`, `C`, `M`, `Y`, `K`, `spot_blue`, and `spot_pink` plates.
  - Vector `export_svg` and `export_pdf` returning SHA-384 provenance receipts.
  - `GemArtlineStudioView`: theme-neutral GTK3 studio (zero `background-color`
    and zero hardcoded surface hexes in CSS).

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
import re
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

ARTLINE_STUDIO_CSS: str = """
.gem-art-bar {
    padding: 4px 8px;
    border-bottom: 1px solid alpha(@theme_fg_color, 0.14);
}
.gem-art-btn {
    padding: 3px 9px;
    border-radius: 6px;
    border: 1px solid alpha(@theme_fg_color, 0.16);
    background: alpha(@theme_fg_color, 0.04);
    background-image: none;
    box-shadow: none;
    font-size: 11px;
}
.gem-art-btn:hover {
    background: alpha(@theme_fg_color, 0.11);
    border-color: alpha(@theme_fg_color, 0.30);
}
.gem-art-btn-active {
    border-color: @theme_selected_bg_color;
    background: alpha(@theme_selected_bg_color, 0.22);
    font-weight: 700;
}
.gem-art-sidebar {
    padding: 8px 10px;
    border-left: 1px solid alpha(@theme_fg_color, 0.14);
}
.gem-art-sec-hdr {
    font-size: 10px;
    font-weight: 700;
    opacity: 0.72;
}
.gem-art-readout {
    padding: 4px 10px;
    border-top: 1px solid alpha(@theme_fg_color, 0.10);
    font-size: 11px;
    opacity: 0.85;
}
"""

VALID_WARP_MODES: tuple[str, ...] = ("straight", "arc", "wave", "twist", "shear")
VALID_SEPARATION_PLATES: tuple[str, ...] = (
    "composite",
    "C",
    "M",
    "Y",
    "K",
    "spot_blue",
    "spot_pink",
)

HALBWACHS_INK_RGBA: tuple[float, float, float, float] = (17.0 / 255.0, 17.0 / 255.0, 17.0 / 255.0, 1.0)
HALBWACHS_PAPER_RGBA: tuple[float, float, float, float] = (1.0, 1.0, 1.0, 1.0)
SPOT_BLUE_RGB: tuple[float, float, float] = (0.114, 0.306, 0.847)   # #1D4ED8
SPOT_PINK_RGB: tuple[float, float, float] = (0.925, 0.282, 0.600)   # #EC4899

_TELEMETRY_RE = re.compile(r"\{\{\s*([A-Za-z0-9_.-]+)\s*\}\}")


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
# Color Separation Math (CMYK + GEM Optical Spot Channels)
# ---------------------------------------------------------------------------


def rgb_to_cmyk(r: float, g: float, b: float) -> tuple[float, float, float, float]:
    """Deterministic RGB [0..1] to CMYK [0..1] color separation."""
    rr = max(0.0, min(1.0, float(r)))
    gg = max(0.0, min(1.0, float(g)))
    bb = max(0.0, min(1.0, float(b)))
    k = 1.0 - max(rr, gg, bb)
    if k >= 1.0 - 1e-9:
        return (0.0, 0.0, 0.0, 1.0)
    denom = 1.0 - k
    c = (1.0 - rr - k) / denom
    m = (1.0 - gg - k) / denom
    y = (1.0 - bb - k) / denom
    return (max(0.0, min(1.0, c)), max(0.0, min(1.0, m)), max(0.0, min(1.0, y)), k)


def _plate_ink_color(
    rgba: tuple[float, float, float, float],
    plate: str,
    spot_channel: str = "",
) -> tuple[float, float, float, float] | None:
    """Project an RGBA color onto a target print separation plate.

    Returns `None` when the element carries negligible density on that plate.
    """
    r, g, b, a = rgba
    if a <= 1e-4:
        return None
    if plate == "composite":
        return (r, g, b, a)

    if plate == "spot_blue":
        if spot_channel == "spot_blue":
            density = a
        else:
            # Proximity to GEM optical blue (strong B relative to R/G)
            density = max(0.0, min(1.0, (b - max(r, g * 0.85)) * 1.45)) * a
        if density < 0.03:
            return None
        return (SPOT_BLUE_RGB[0], SPOT_BLUE_RGB[1], SPOT_BLUE_RGB[2], density)

    if plate == "spot_pink":
        if spot_channel == "spot_pink":
            density = a
        else:
            # Proximity to GEM optical pink (strong R and B with suppressed G)
            density = max(0.0, min(1.0, (min(r, b * 1.25) - g) * 1.45)) * a
        if density < 0.03:
            return None
        return (SPOT_PINK_RGB[0], SPOT_PINK_RGB[1], SPOT_PINK_RGB[2], density)

    c, m, y, k = rgb_to_cmyk(r, g, b)
    if plate == "C":
        if c < 0.02:
            return None
        return (0.0, 0.68, 0.94, c * a)
    if plate == "M":
        if m < 0.02:
            return None
        return (0.90, 0.05, 0.55, m * a)
    if plate == "Y":
        if y < 0.02:
            return None
        return (0.95, 0.84, 0.04, y * a)
    if plate == "K":
        if k < 0.02:
            return None
        return (0.067, 0.067, 0.067, k * a)
    raise ValueError(f"Unsupported separation plate {plate!r}; expected one of {VALID_SEPARATION_PLATES}")


# ---------------------------------------------------------------------------
# BezierPath, TextWarpSpec, & ArtlineScene
# ---------------------------------------------------------------------------


@dataclass
class BezierPath:
    """Vector Bezier path supporting M/L/C/Q/Z segments for Cairo & SVG."""

    path_id: str
    segments: list[tuple[str, tuple[float, ...]]] = field(default_factory=list)
    closed: bool = False
    stroke_rgba: tuple[float, float, float, float] | None = HALBWACHS_INK_RGBA
    fill_rgba: tuple[float, float, float, float] | None = None
    stroke_width: float = 1.0
    dash_pattern: list[float] = field(default_factory=list)
    spot_channel: str = ""
    label: str = ""

    @classmethod
    def from_rect(
        cls,
        path_id: str,
        x: float,
        y: float,
        w: float,
        h: float,
        **kwargs: Any,
    ) -> BezierPath:
        segs: list[tuple[str, tuple[float, ...]]] = [
            ("M", (x, y)),
            ("L", (x + w, y)),
            ("L", (x + w, y + h)),
            ("L", (x, y + h)),
            ("Z", ()),
        ]
        return cls(path_id=path_id, segments=segs, closed=True, **kwargs)

    @classmethod
    def from_circle(
        cls,
        path_id: str,
        cx: float,
        cy: float,
        r: float,
        **kwargs: Any,
    ) -> BezierPath:
        # Canonical 4-cubic Bezier circle approximation (kappa = 4*(sqrt(2)-1)/3)
        k = 0.5522847498307936 * r
        segs: list[tuple[str, tuple[float, ...]]] = [
            ("M", (cx + r, cy)),
            ("C", (cx + r, cy + k, cx + k, cy + r, cx, cy + r)),
            ("C", (cx - k, cy + r, cx - r, cy + k, cx - r, cy)),
            ("C", (cx - r, cy - k, cx - k, cy - r, cx, cy - r)),
            ("C", (cx + k, cy - r, cx + r, cy - k, cx + r, cy)),
            ("Z", ()),
        ]
        return cls(path_id=path_id, segments=segs, closed=True, **kwargs)

    @classmethod
    def from_cubic(
        cls,
        path_id: str,
        x0: float,
        y0: float,
        x1: float,
        y1: float,
        x2: float,
        y2: float,
        x3: float,
        y3: float,
        **kwargs: Any,
    ) -> BezierPath:
        segs: list[tuple[str, tuple[float, ...]]] = [
            ("M", (x0, y0)),
            ("C", (x1, y1, x2, y2, x3, y3)),
        ]
        return cls(path_id=path_id, segments=segs, closed=False, **kwargs)

    @classmethod
    def from_polyline(
        cls,
        path_id: str,
        pts: list[tuple[float, float]],
        *,
        closed: bool = False,
        **kwargs: Any,
    ) -> BezierPath:
        segs: list[tuple[str, tuple[float, ...]]] = []
        for idx, (px, py) in enumerate(pts):
            segs.append(("M" if idx == 0 else "L", (float(px), float(py))))
        if closed and segs:
            segs.append(("Z", ()))
        return cls(path_id=path_id, segments=segs, closed=closed, **kwargs)

    def draw_cairo(self, cr: cairo.Context) -> None:
        cr.new_path()
        cur_x, cur_y = 0.0, 0.0
        for cmd, coords in self.segments:
            c = cmd.upper()
            if c == "M" and len(coords) >= 2:
                cur_x, cur_y = coords[0], coords[1]
                cr.move_to(cur_x, cur_y)
            elif c == "L" and len(coords) >= 2:
                cur_x, cur_y = coords[0], coords[1]
                cr.line_to(cur_x, cur_y)
            elif c == "C" and len(coords) >= 6:
                cr.curve_to(coords[0], coords[1], coords[2], coords[3], coords[4], coords[5])
                cur_x, cur_y = coords[4], coords[5]
            elif c == "Q" and len(coords) >= 4:
                # Degree-elevate quadratic Bezier to exact cubic for Cairo
                qx, qy, ex, ey = coords[0], coords[1], coords[2], coords[3]
                c1x = cur_x + (2.0 / 3.0) * (qx - cur_x)
                c1y = cur_y + (2.0 / 3.0) * (qy - cur_y)
                c2x = ex + (2.0 / 3.0) * (qx - ex)
                c2y = ey + (2.0 / 3.0) * (qy - ey)
                cr.curve_to(c1x, c1y, c2x, c2y, ex, ey)
                cur_x, cur_y = ex, ey
            elif c == "Z":
                cr.close_path()
        if self.closed:
            cr.close_path()

    def to_svg_d(self) -> str:
        tokens: list[str] = []
        for cmd, coords in self.segments:
            c = cmd.upper()
            if c == "Z":
                tokens.append("Z")
            else:
                nums = " ".join(f"{v:.2f}" for v in coords)
                tokens.append(f"{c} {nums}")
        if self.closed and (not tokens or tokens[-1] != "Z"):
            tokens.append("Z")
        return " ".join(tokens)

    def to_dict(self) -> dict[str, Any]:
        return {
            "path_id": self.path_id,
            "segments": [[cmd, list(coords)] for cmd, coords in self.segments],
            "closed": self.closed,
            "stroke_rgba": list(self.stroke_rgba) if self.stroke_rgba is not None else None,
            "fill_rgba": list(self.fill_rgba) if self.fill_rgba is not None else None,
            "stroke_width": self.stroke_width,
            "dash_pattern": list(self.dash_pattern),
            "spot_channel": self.spot_channel,
            "label": self.label,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> BezierPath:
        segs = [
            (str(seg[0]), tuple(float(v) for v in seg[1]))
            for seg in data.get("segments", [])
        ]
        stroke = (
            _norm_rgba(data.get("stroke_rgba"), HALBWACHS_INK_RGBA)
            if data.get("stroke_rgba") is not None
            else None
        )
        fill = (
            _norm_rgba(data.get("fill_rgba"), HALBWACHS_INK_RGBA)
            if data.get("fill_rgba") is not None
            else None
        )
        return cls(
            path_id=str(data.get("path_id", "path")),
            segments=segs,
            closed=bool(data.get("closed", False)),
            stroke_rgba=stroke,
            fill_rgba=fill,
            stroke_width=float(data.get("stroke_width", 1.0)),
            dash_pattern=[float(v) for v in data.get("dash_pattern", [])],
            spot_channel=str(data.get("spot_channel", "")),
            label=str(data.get("label", "")),
        )


@dataclass
class TextWarpSpec:
    """Parametric typographic warp supporting straight, arc, wave, twist, and shear."""

    text: str
    mode: str = "straight"  # straight | arc | wave | twist | shear
    x: float = 60.0
    y: float = 120.0
    font_family: str = "serif"
    font_size: float = 18.0
    bold: bool = False
    color_rgba: tuple[float, float, float, float] = HALBWACHS_INK_RGBA
    spot_channel: str = ""
    radius: float = 140.0
    amplitude: float = 16.0
    wavelength: float = 120.0
    twist_deg: float = 28.0
    shear_x: float = 0.35
    shear_y: float = 0.0
    letter_spacing: float = 0.0

    def __post_init__(self) -> None:
        if self.mode not in VALID_WARP_MODES:
            raise ValueError(
                f"Invalid warp mode {self.mode!r}; expected one of {VALID_WARP_MODES}"
            )
        self.font_size = max(6.0, min(96.0, float(self.font_size)))
        self.radius = max(24.0, float(self.radius))
        self.wavelength = max(20.0, float(self.wavelength))
        self.color_rgba = _norm_rgba(self.color_rgba, HALBWACHS_INK_RGBA)

    def compute_glyph_transforms(self) -> list[dict[str, float | str]]:
        """Compute deterministic per-glyph placement, rotation, scale, and shear."""
        if not self.text:
            return []
        adv_est = self.font_size * 0.62 + self.letter_spacing
        n = len(self.text)
        total_w = max(adv_est, n * adv_est)
        out: list[dict[str, float | str]] = []

        for i, ch in enumerate(self.text):
            t = (i / max(1, n - 1)) if n > 1 else 0.5
            s = (i + 0.5) * adv_est
            gx = self.x + i * adv_est
            gy = self.y
            rot_rad = 0.0
            sx = 1.0
            sy = 1.0
            shx = 0.0
            shy = 0.0

            if self.mode == "arc":
                theta_span = min(math.pi * 0.92, total_w / self.radius)
                theta = -0.5 * theta_span + t * theta_span
                cx = self.x + total_w * 0.5
                cy = self.y + self.radius
                gx = cx + self.radius * math.sin(theta)
                gy = cy - self.radius * math.cos(theta)
                rot_rad = theta
            elif self.mode == "wave":
                phase = 2.0 * math.pi * (s / self.wavelength)
                dy = self.amplitude * math.sin(phase)
                slope = (2.0 * math.pi * self.amplitude / self.wavelength) * math.cos(phase)
                gy = self.y + dy
                rot_rad = math.atan(slope)
            elif self.mode == "twist":
                angle_deg = (t - 0.5) * 2.0 * self.twist_deg
                rot_rad = math.radians(angle_deg)
                gy = self.y + math.sin((t - 0.5) * math.pi) * (self.font_size * 0.45)
                sy = 0.72 + 0.45 * abs(math.cos((t - 0.5) * math.pi * 0.8))
            elif self.mode == "shear":
                shx = self.shear_x
                shy = self.shear_y

            out.append(
                {
                    "char": ch,
                    "x": gx,
                    "y": gy,
                    "rot_rad": rot_rad,
                    "sx": sx,
                    "sy": sy,
                    "shx": shx,
                    "shy": shy,
                }
            )
        return out

    def to_dict(self) -> dict[str, Any]:
        return {
            "text": self.text,
            "mode": self.mode,
            "x": self.x,
            "y": self.y,
            "font_family": self.font_family,
            "font_size": self.font_size,
            "bold": self.bold,
            "color_rgba": list(self.color_rgba),
            "spot_channel": self.spot_channel,
            "radius": self.radius,
            "amplitude": self.amplitude,
            "wavelength": self.wavelength,
            "twist_deg": self.twist_deg,
            "shear_x": self.shear_x,
            "shear_y": self.shear_y,
            "letter_spacing": self.letter_spacing,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> TextWarpSpec:
        return cls(
            text=str(data.get("text", "")),
            mode=str(data.get("mode", "straight")),
            x=float(data.get("x", 60.0)),
            y=float(data.get("y", 120.0)),
            font_family=str(data.get("font_family", "serif")),
            font_size=float(data.get("font_size", 18.0)),
            bold=bool(data.get("bold", False)),
            color_rgba=_norm_rgba(data.get("color_rgba"), HALBWACHS_INK_RGBA),
            spot_channel=str(data.get("spot_channel", "")),
            radius=float(data.get("radius", 140.0)),
            amplitude=float(data.get("amplitude", 16.0)),
            wavelength=float(data.get("wavelength", 120.0)),
            twist_deg=float(data.get("twist_deg", 28.0)),
            shear_x=float(data.get("shear_x", 0.35)),
            shear_y=float(data.get("shear_y", 0.0)),
            letter_spacing=float(data.get("letter_spacing", 0.0)),
        )


@dataclass
class ArtlineScene:
    """Vector illustration scene with Bezier paths, text warps, and metadata."""

    title: str = "GEM Artline Composition"
    width: float = 640.0
    height: float = 380.0
    background_rgba: tuple[float, float, float, float] = HALBWACHS_PAPER_RGBA
    monochrome_halbwachs: bool = False
    paths: list[BezierPath] = field(default_factory=list)
    warps: list[TextWarpSpec] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)

    def bind_telemetry(self, summary: Mapping[str, Any]) -> ArtlineScene:
        """Interpolate live GEM telemetry keys into scene text warps."""
        snap = dict(summary or {})

        def _sub(text: str) -> str:
            def _r(m: re.Match[str]) -> str:
                k = m.group(1)
                return str(snap[k]) if k in snap else m.group(0)

            return _TELEMETRY_RE.sub(_r, text)

        for w in self.warps:
            w.text = _sub(w.text)
        self.metadata["telemetry"] = snap
        return self

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema": "gem.artline.scene.v1",
            "title": self.title,
            "width": self.width,
            "height": self.height,
            "background_rgba": list(self.background_rgba),
            "monochrome_halbwachs": self.monochrome_halbwachs,
            "paths": [p.to_dict() for p in self.paths],
            "warps": [w.to_dict() for w in self.warps],
            "metadata": dict(self.metadata),
            "constitutional_flags": dict(CONSTITUTIONAL_FLAGS),
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> ArtlineScene:
        return cls(
            title=str(data.get("title", "GEM Artline Composition")),
            width=float(data.get("width", 640.0)),
            height=float(data.get("height", 380.0)),
            background_rgba=_norm_rgba(data.get("background_rgba"), HALBWACHS_PAPER_RGBA),
            monochrome_halbwachs=bool(data.get("monochrome_halbwachs", False)),
            paths=[BezierPath.from_dict(p) for p in data.get("paths", []) if isinstance(p, Mapping)],
            warps=[TextWarpSpec.from_dict(w) for w in data.get("warps", []) if isinstance(w, Mapping)],
            metadata=dict(data.get("metadata", {})),
        )

    def save(self, path: str | Path) -> dict[str, Any]:
        return save_artline_scene(self, path)

    @classmethod
    def load(cls, path: str | Path) -> ArtlineScene:
        return load_artline_scene(path)


def save_artline_scene(scene: ArtlineScene, path: str | Path) -> dict[str, Any]:
    """Save an ArtlineScene to `.gemart.json` with SHA-384 provenance."""
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    payload = scene.to_dict()
    payload["saved_utc"] = _utc_now_iso()
    raw = (json.dumps(payload, indent=2, sort_keys=True) + "\n").encode("utf-8")
    out.write_bytes(raw)
    return {
        "path": str(out),
        "format": "gemart.json",
        "bytes": len(raw),
        "sha384": _sha384_bytes(raw),
        "constitutional_flags": dict(CONSTITUTIONAL_FLAGS),
    }


def load_artline_scene(path: str | Path) -> ArtlineScene:
    """Load an ArtlineScene from `.gemart.json`."""
    return ArtlineScene.from_dict(json.loads(Path(path).read_text(encoding="utf-8")))


# ---------------------------------------------------------------------------
# Built-In Halbwachs Monochrome Technical Diagram Mode
# ---------------------------------------------------------------------------


def build_halbwachs_wrapper_scene(
    title: str,
    module_p: str,
    observer_b: str,
    *,
    input_signal: str = "INPUT?",
    output_signal: str = "OUTPUT!",
    feedback_signal: str = "pre(state)",
) -> ArtlineScene:
    """Build a symmetric monochrome Halbwachs P' wrapper verification diagram.

    Enforces `#111111` ink on `#FFFFFF` paper, `1.0 pt` strokes, dashed `P'`
    outer wrapper box enclosing sharp rectangles `P -> B`, symmetric circle
    states with top self-loop, serif title, and monospace `INPUT? / OUTPUT!`.
    """
    ink = HALBWACHS_INK_RGBA
    w, h = 640.0, 360.0
    paths: list[BezierPath] = []
    warps: list[TextWarpSpec] = []

    # Serif diagram title
    warps.append(
        TextWarpSpec(
            text=title,
            mode="straight",
            x=44.0,
            y=38.0,
            font_family="serif",
            font_size=15.0,
            bold=True,
            color_rgba=ink,
        )
    )

    # Dashed P' wrapper box
    paths.append(
        BezierPath.from_rect(
            "wrapper_p_prime",
            116.0,
            64.0,
            408.0,
            196.0,
            stroke_rgba=ink,
            fill_rgba=None,
            stroke_width=1.0,
            dash_pattern=[6.0, 4.0],
            label="P'",
        )
    )
    warps.append(
        TextWarpSpec(
            text="P'",
            mode="straight",
            x=126.0,
            y=84.0,
            font_family="serif",
            font_size=13.0,
            bold=True,
            color_rgba=ink,
        )
    )

    # Sharp rectangle module P
    paths.append(
        BezierPath.from_rect(
            "module_p",
            154.0,
            110.0,
            128.0,
            68.0,
            stroke_rgba=ink,
            fill_rgba=HALBWACHS_PAPER_RGBA,
            stroke_width=1.0,
            label=module_p,
        )
    )
    warps.append(
        TextWarpSpec(
            text=module_p,
            mode="straight",
            x=168.0,
            y=149.0,
            font_family="serif",
            font_size=12.0,
            bold=False,
            color_rgba=ink,
        )
    )

    # Sharp rectangle observer B
    paths.append(
        BezierPath.from_rect(
            "observer_b",
            358.0,
            110.0,
            128.0,
            68.0,
            stroke_rgba=ink,
            fill_rgba=HALBWACHS_PAPER_RGBA,
            stroke_width=1.0,
            label=observer_b,
        )
    )
    warps.append(
        TextWarpSpec(
            text=observer_b,
            mode="straight",
            x=372.0,
            y=149.0,
            font_family="serif",
            font_size=12.0,
            bold=False,
            color_rgba=ink,
        )
    )

    # Input arrow into P (`INPUT?`)
    paths.append(
        BezierPath.from_polyline(
            "edge_input", [(36.0, 144.0), (154.0, 144.0)], stroke_rgba=ink, stroke_width=1.0
        )
    )
    paths.append(
        BezierPath.from_polyline(
            "arrow_input",
            [(146.0, 140.0), (154.0, 144.0), (146.0, 148.0)],
            stroke_rgba=ink,
            stroke_width=1.0,
        )
    )
    warps.append(
        TextWarpSpec(
            text=input_signal,
            mode="straight",
            x=42.0,
            y=134.0,
            font_family="monospace",
            font_size=10.5,
            color_rgba=ink,
        )
    )

    # Internal arrow P -> B (`INPUT? / OUTPUT!`)
    paths.append(
        BezierPath.from_polyline(
            "edge_p_to_b", [(282.0, 144.0), (358.0, 144.0)], stroke_rgba=ink, stroke_width=1.0
        )
    )
    paths.append(
        BezierPath.from_polyline(
            "arrow_p_to_b",
            [(350.0, 140.0), (358.0, 144.0), (350.0, 148.0)],
            stroke_rgba=ink,
            stroke_width=1.0,
        )
    )
    warps.append(
        TextWarpSpec(
            text=f"{input_signal} / {output_signal}",
            mode="straight",
            x=264.0,
            y=100.0,
            font_family="monospace",
            font_size=9.5,
            color_rgba=ink,
        )
    )

    # Output arrow out of B (`OUTPUT!`)
    paths.append(
        BezierPath.from_polyline(
            "edge_output", [(486.0, 144.0), (604.0, 144.0)], stroke_rgba=ink, stroke_width=1.0
        )
    )
    paths.append(
        BezierPath.from_polyline(
            "arrow_output",
            [(596.0, 140.0), (604.0, 144.0), (596.0, 148.0)],
            stroke_rgba=ink,
            stroke_width=1.0,
        )
    )
    warps.append(
        TextWarpSpec(
            text=output_signal,
            mode="straight",
            x=532.0,
            y=134.0,
            font_family="monospace",
            font_size=10.5,
            color_rgba=ink,
        )
    )

    # Feedback delay edge with `pre(state)`
    paths.append(
        BezierPath.from_polyline(
            "edge_pre_feedback",
            [(422.0, 178.0), (422.0, 224.0), (218.0, 224.0), (218.0, 178.0)],
            stroke_rgba=ink,
            stroke_width=1.0,
        )
    )
    paths.append(
        BezierPath.from_polyline(
            "arrow_pre_feedback",
            [(214.0, 186.0), (218.0, 178.0), (222.0, 186.0)],
            stroke_rgba=ink,
            stroke_width=1.0,
        )
    )
    warps.append(
        TextWarpSpec(
            text=feedback_signal,
            mode="straight",
            x=284.0,
            y=242.0,
            font_family="monospace",
            font_size=10.0,
            color_rgba=ink,
        )
    )

    # Symmetric reduced automaton circle states below wrapper + top self-loop
    s0_x, s0_y = 248.0, 314.0
    s1_x, s1_y = 392.0, 314.0
    paths.append(BezierPath.from_circle("state_s0", s0_x, s0_y, 20.0, stroke_rgba=ink, stroke_width=1.0, label="s0"))
    paths.append(BezierPath.from_circle("state_s1", s1_x, s1_y, 20.0, stroke_rgba=ink, stroke_width=1.0, label="s1"))
    # Top self-loop cubic arc on s0
    paths.append(
        BezierPath.from_cubic(
            "state_s0_selfloop",
            s0_x - 10.0,
            s0_y - 18.0,
            s0_x - 22.0,
            s0_y - 44.0,
            s0_x + 22.0,
            s0_y - 44.0,
            s0_x + 10.0,
            s0_y - 18.0,
            stroke_rgba=ink,
            stroke_width=1.0,
        )
    )
    paths.append(
        BezierPath.from_polyline(
            "edge_s0_s1", [(s0_x + 20.0, s0_y), (s1_x - 20.0, s1_y)], stroke_rgba=ink, stroke_width=1.0
        )
    )
    warps.append(TextWarpSpec(text="s0", mode="straight", x=s0_x - 7.0, y=s0_y + 4.0, font_family="monospace", font_size=10.5, color_rgba=ink))
    warps.append(TextWarpSpec(text="s1", mode="straight", x=s1_x - 7.0, y=s1_y + 4.0, font_family="monospace", font_size=10.5, color_rgba=ink))

    return ArtlineScene(
        title=title,
        width=w,
        height=h,
        background_rgba=HALBWACHS_PAPER_RGBA,
        monochrome_halbwachs=True,
        paths=paths,
        warps=warps,
        metadata={
            "mode": "halbwachs_monochrome",
            "module_p": module_p,
            "observer_b": observer_b,
            "ink_hex": "#111111",
            "paper_hex": "#FFFFFF",
            "stroke_pt": 1.0,
        },
    )


# ---------------------------------------------------------------------------
# PyCairo Rendering, Color Separation Plates, & SVG / PDF / PNG Export
# ---------------------------------------------------------------------------


def _draw_registration_marks(cr: cairo.Context, w: float, h: float, plate: str) -> None:
    cr.save()
    cr.set_source_rgba(0.10, 0.10, 0.12, 0.55)
    cr.set_line_width(0.6)
    for cx, cy in ((14.0, 14.0), (w - 14.0, 14.0), (14.0, h - 14.0), (w - 14.0, h - 14.0)):
        cr.arc(cx, cy, 4.5, 0.0, 2.0 * math.pi)
        cr.stroke()
        cr.move_to(cx - 7.0, cy)
        cr.line_to(cx + 7.0, cy)
        cr.move_to(cx, cy - 7.0)
        cr.line_to(cx, cy + 7.0)
        cr.stroke()
    cr.select_font_face("Monospace", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
    cr.set_font_size(8.5)
    cr.move_to(26.0, h - 10.0)
    cr.show_text(f"PLATE: {plate.upper()} | GEM ARTLINE")
    cr.restore()


def render_artline_context(
    cr: cairo.Context,
    scene: ArtlineScene,
    *,
    plate: str = "composite",
    width: float | None = None,
    height: float | None = None,
) -> None:
    """Render an ArtlineScene (composite or separation plate) onto a Cairo context."""
    if plate not in VALID_SEPARATION_PLATES:
        raise ValueError(
            f"Unknown separation plate {plate!r}; expected one of {VALID_SEPARATION_PLATES}"
        )
    w = float(width if width is not None else scene.width)
    h = float(height if height is not None else scene.height)
    sx = w / max(1.0, scene.width)
    sy = h / max(1.0, scene.height)

    cr.save()
    if plate == "composite":
        bg = scene.background_rgba
        cr.set_source_rgba(bg[0], bg[1], bg[2], bg[3])
    else:
        cr.set_source_rgb(1.0, 1.0, 1.0)
    cr.rectangle(0.0, 0.0, w, h)
    cr.fill()

    cr.save()
    cr.scale(sx, sy)

    # Render BezierPaths
    for bp in scene.paths:
        fill_col = (
            _plate_ink_color(bp.fill_rgba, plate, bp.spot_channel)
            if bp.fill_rgba is not None
            else None
        )
        stroke_col = (
            _plate_ink_color(bp.stroke_rgba, plate, bp.spot_channel)
            if bp.stroke_rgba is not None
            else None
        )
        if fill_col is None and stroke_col is None:
            continue
        cr.save()
        bp.draw_cairo(cr)
        if fill_col is not None:
            cr.set_source_rgba(*fill_col)
            if stroke_col is not None:
                cr.fill_preserve()
            else:
                cr.fill()
        if stroke_col is not None:
            cr.set_source_rgba(*stroke_col)
            cr.set_line_width(bp.stroke_width)
            if bp.dash_pattern:
                cr.set_dash(bp.dash_pattern)
            cr.stroke()
        cr.restore()

    # Render TextWarpSpecs
    for tw in scene.warps:
        col = _plate_ink_color(tw.color_rgba, plate, tw.spot_channel)
        if col is None:
            continue
        cr.save()
        face = {"sans": "Sans", "serif": "Serif", "mono": "Monospace", "monospace": "Monospace"}.get(
            tw.font_family.lower(), "Serif"
        )
        weight = cairo.FONT_WEIGHT_BOLD if tw.bold else cairo.FONT_WEIGHT_NORMAL
        cr.select_font_face(face, cairo.FONT_SLANT_NORMAL, weight)
        cr.set_font_size(tw.font_size)
        cr.set_source_rgba(*col)
        if tw.mode == "straight" and abs(tw.letter_spacing) < 1e-6:
            cr.move_to(tw.x, tw.y)
            cr.show_text(tw.text)
        else:
            for g in tw.compute_glyph_transforms():
                cr.save()
                cr.translate(float(g["x"]), float(g["y"]))
                rot = float(g["rot_rad"])
                if abs(rot) > 1e-6:
                    cr.rotate(rot)
                shx = float(g["shx"])
                shy = float(g["shy"])
                if abs(shx) > 1e-6 or abs(shy) > 1e-6:
                    cr.transform(cairo.Matrix(1.0, shy, shx, 1.0, 0.0, 0.0))
                gsx = float(g["sx"])
                gsy = float(g["sy"])
                if abs(gsx - 1.0) > 1e-6 or abs(gsy - 1.0) > 1e-6:
                    cr.scale(gsx, gsy)
                cr.move_to(0.0, 0.0)
                cr.show_text(str(g["char"]))
                cr.restore()
        cr.restore()

    cr.restore()

    if plate != "composite":
        _draw_registration_marks(cr, w, h, plate)
    cr.restore()


def render_separation_plate(
    scene: ArtlineScene,
    plate: str = "composite",
    *,
    width: int | None = None,
    height: int | None = None,
) -> cairo.ImageSurface:
    """Render a deterministic composite or CMYK/spot separation plate ImageSurface."""
    w = max(64, int(width if width is not None else round(scene.width)))
    h = max(64, int(height if height is not None else round(scene.height)))
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, w, h)
    cr = cairo.Context(surf)
    render_artline_context(cr, scene, plate=plate, width=float(w), height=float(h))
    surf.flush()
    return surf


def export_svg(scene: ArtlineScene, out_path: str | Path) -> dict[str, Any]:
    """Export an ArtlineScene to clean self-contained SVG with SHA-384 receipt."""
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    bg_hex = _rgba_to_hex(scene.background_rgba)
    lines: list[str] = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        (
            f'<svg xmlns="http://www.w3.org/2000/svg" '
            f'width="{scene.width:.1f}" height="{scene.height:.1f}" '
            f'viewBox="0 0 {scene.width:.1f} {scene.height:.1f}">'
        ),
        f"  <title>{xml_escape(scene.title)}</title>",
        f'  <rect x="0" y="0" width="{scene.width:.1f}" height="{scene.height:.1f}" fill="{bg_hex}"/>',
    ]

    for bp in scene.paths:
        d_str = bp.to_svg_d()
        stroke_attr = _rgba_to_hex(bp.stroke_rgba) if bp.stroke_rgba is not None else "none"
        fill_attr = _rgba_to_hex(bp.fill_rgba) if bp.fill_rgba is not None else "none"
        dash_attr = (
            f' stroke-dasharray="{",".join(f"{d:.1f}" for d in bp.dash_pattern)}"'
            if bp.dash_pattern
            else ""
        )
        lines.append(
            f'  <path id="{xml_escape(bp.path_id)}" d="{d_str}" '
            f'stroke="{stroke_attr}" stroke-width="{bp.stroke_width:.2f}" '
            f'fill="{fill_attr}"{dash_attr}/>'
        )

    for tw in scene.warps:
        col_hex = _rgba_to_hex(tw.color_rgba)
        fw = "bold" if tw.bold else "normal"
        ff = xml_escape(tw.font_family)
        if tw.mode == "straight" and abs(tw.letter_spacing) < 1e-6:
            lines.append(
                f'  <text x="{tw.x:.2f}" y="{tw.y:.2f}" font-family="{ff}" '
                f'font-size="{tw.font_size:.1f}" font-weight="{fw}" fill="{col_hex}">'
                f"{xml_escape(tw.text)}</text>"
            )
        else:
            lines.append(f'  <g data-warp-mode="{xml_escape(tw.mode)}">')
            for g in tw.compute_glyph_transforms():
                x = float(g["x"])
                y = float(g["y"])
                rot_deg = math.degrees(float(g["rot_rad"]))
                sx = float(g["sx"])
                sy = float(g["sy"])
                shx = float(g["shx"])
                shy = float(g["shy"])
                tf_parts = [f"translate({x:.2f},{y:.2f})"]
                if abs(rot_deg) > 1e-4:
                    tf_parts.append(f"rotate({rot_deg:.2f})")
                if abs(shx) > 1e-4 or abs(shy) > 1e-4:
                    tf_parts.append(f"matrix(1,{shy:.3f},{shx:.3f},1,0,0)")
                if abs(sx - 1.0) > 1e-4 or abs(sy - 1.0) > 1e-4:
                    tf_parts.append(f"scale({sx:.3f},{sy:.3f})")
                lines.append(
                    f'    <text transform="{" ".join(tf_parts)}" font-family="{ff}" '
                    f'font-size="{tw.font_size:.1f}" font-weight="{fw}" fill="{col_hex}">'
                    f"{xml_escape(str(g['char']))}</text>"
                )
            lines.append("  </g>")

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


def export_pdf(
    scene: ArtlineScene,
    out_path: str | Path,
    *,
    plate: str = "composite",
) -> dict[str, Any]:
    """Export an ArtlineScene (or specific separation plate) to vector PDF with SHA-384 receipt."""
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    pdf_surf = cairo.PDFSurface(str(out), scene.width, scene.height)
    pdf_surf.set_metadata(cairo.PDFMetadata.TITLE, scene.title)
    pdf_surf.set_metadata(cairo.PDFMetadata.CREATOR, "GEM Artline Vector Effects Engine")
    cr = cairo.Context(pdf_surf)
    render_artline_context(cr, scene, plate=plate, width=scene.width, height=scene.height)
    pdf_surf.show_page()
    pdf_surf.finish()
    raw = out.read_bytes()
    return {
        "path": str(out),
        "format": "pdf",
        "plate": plate,
        "bytes": len(raw),
        "sha384": _sha384_bytes(raw),
        "constitutional_flags": dict(CONSTITUTIONAL_FLAGS),
    }


def export_png(
    scene: ArtlineScene,
    out_path: str | Path,
    *,
    plate: str = "composite",
) -> dict[str, Any]:
    """Export an ArtlineScene or separation plate to PNG with SHA-384 receipt."""
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    surf = render_separation_plate(scene, plate=plate)
    surf.write_to_png(str(out))
    raw = out.read_bytes()
    return {
        "path": str(out),
        "format": "png",
        "plate": plate,
        "bytes": len(raw),
        "sha384": _sha384_bytes(raw),
        "constitutional_flags": dict(CONSTITUTIONAL_FLAGS),
    }


# ---------------------------------------------------------------------------
# Theme-Neutral GTK3 Artline Studio View (Lazy GTK Import)
# ---------------------------------------------------------------------------


def _import_gtk() -> Any:
    import gi

    gi.require_version("Gtk", "3.0")
    from gi.repository import Gtk

    return Gtk


class GemArtlineStudioView:
    """Theme-neutral GTK3 GEM Artline studio with warp, Halbwachs & separation preview."""

    def __init__(
        self,
        scene: ArtlineScene | None = None,
        *,
        on_export_svg: Callable[[ArtlineScene], Any] | None = None,
        on_export_pdf: Callable[[ArtlineScene, str], Any] | None = None,
    ) -> None:
        Gtk = _import_gtk()
        self._Gtk = Gtk
        self._on_export_svg = on_export_svg
        self._on_export_pdf = on_export_pdf
        self._plate: str = "composite"
        self._scene: ArtlineScene = scene or build_halbwachs_wrapper_scene(
            "Verification Wrapper P'", "Module P", "Observer B"
        )
        self.widget = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self._build_ui()

    def _build_ui(self) -> None:
        Gtk = self._Gtk
        bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        bar.get_style_context().add_class("gem-art-bar")

        self.warp_combo = Gtk.ComboBoxText()
        for wm in VALID_WARP_MODES:
            self.warp_combo.append(wm, f"Warp: {wm.title()}")
        self.warp_combo.set_active_id("straight")
        self.warp_combo.connect("changed", self._on_warp_changed)
        bar.pack_start(self.warp_combo, False, False, 0)

        self.halbwachs_btn = Gtk.Button(label="Halbwachs P' Preset")
        self.halbwachs_btn.get_style_context().add_class("gem-art-btn")
        self.halbwachs_btn.connect("clicked", lambda *_: self.load_halbwachs_preset())
        bar.pack_start(self.halbwachs_btn, False, False, 0)

        self.plate_combo = Gtk.ComboBoxText()
        for pl in VALID_SEPARATION_PLATES:
            self.plate_combo.append(pl, f"Plate: {pl}")
        self.plate_combo.set_active_id("composite")
        self.plate_combo.connect("changed", self._on_plate_changed)
        bar.pack_start(self.plate_combo, False, False, 0)

        self.export_gem_btn = Gtk.Button(label="Export .GEM/.EPS")
        self.export_gem_btn.get_style_context().add_class("gem-art-btn")
        self.export_gem_btn.set_tooltip_text("Export authentic 0xFFFF v400 GEM VDI (.GEM), .COO, and .EPS via caustic.gem_formats")
        self.export_gem_btn.connect("clicked", lambda *_: self._trigger_gem_formats())
        bar.pack_end(self.export_gem_btn, False, False, 0)

        self.export_pdf_btn = Gtk.Button(label="Export PDF")
        self.export_pdf_btn.get_style_context().add_class("gem-art-btn")
        self.export_pdf_btn.connect("clicked", lambda *_: self._trigger_pdf())
        bar.pack_end(self.export_pdf_btn, False, False, 0)

        self.export_svg_btn = Gtk.Button(label="Export SVG")
        self.export_svg_btn.get_style_context().add_class("gem-art-btn")
        self.export_svg_btn.get_style_context().add_class("gem-art-btn-active")
        self.export_svg_btn.connect("clicked", lambda *_: self._trigger_svg())
        bar.pack_end(self.export_svg_btn, False, False, 0)

        self.widget.pack_start(bar, False, False, 0)

        self.canvas = Gtk.DrawingArea()
        self.canvas.set_size_request(440, 280)
        self.canvas.connect("draw", self._on_draw)
        self.widget.pack_start(self.canvas, True, True, 0)

        self.readout_lbl = Gtk.Label(label="", xalign=0)
        self.readout_lbl.get_style_context().add_class("gem-art-readout")
        self.widget.pack_end(self.readout_lbl, False, False, 0)
        self._update_readout()

    def current_scene(self) -> ArtlineScene:
        return self._scene

    def set_scene(self, scene: ArtlineScene) -> None:
        self._scene = scene
        self._update_readout()
        self.canvas.queue_draw()

    def load_halbwachs_preset(
        self, title: str = "Verification Wrapper P'", module_p: str = "Module P", observer_b: str = "Observer B"
    ) -> None:
        self._scene = build_halbwachs_wrapper_scene(title, module_p, observer_b)
        self._plate = "composite"
        self.plate_combo.set_active_id("composite")
        self._update_readout()
        self.canvas.queue_draw()

    def _on_warp_changed(self, combo: Any) -> None:
        wm = combo.get_active_id()
        if wm in VALID_WARP_MODES and self._scene.warps:
            self._scene.warps[0].mode = wm
            self._update_readout()
            self.canvas.queue_draw()

    def _on_plate_changed(self, combo: Any) -> None:
        pl = combo.get_active_id()
        if pl in VALID_SEPARATION_PLATES:
            self._plate = pl
            self._update_readout()
            self.canvas.queue_draw()

    def _trigger_gem_formats(self) -> dict[str, Any]:
        from .gem_formats import export_artline_gem_formats

        out_dir = Path.home() / ".local" / "share" / "gem-exports" / "artline"
        res = export_artline_gem_formats(self._scene, out_dir)
        self.readout_lbl.set_text(
            f"Exported .GEM/.COO/.EPS -> {res['gem_path']} ({res['record_count']} VDI recs, SHA-384={res['sha384_gem'][:12]})"
        )
        return res

    def _update_readout(self) -> None:
        wm = self._scene.warps[0].mode if self._scene.warps else "none"
        self.readout_lbl.set_text(
            f"{self._scene.title} | Plate: {self._plate} | Warp: {wm} | "
            f"{len(self._scene.paths)} paths, {len(self._scene.warps)} warps"
        )

    def _on_draw(self, widget: Any, cr: cairo.Context) -> bool:
        alloc = widget.get_allocation()
        w = max(160, int(alloc.width))
        h = max(120, int(alloc.height))
        wm = self._scene.warps[0].mode if self._scene.warps else "none"
        cache_key = (
            w,
            h,
            self._plate,
            self._scene.title,
            self._scene.width,
            self._scene.height,
            len(self._scene.paths),
            len(self._scene.warps),
            wm,
            id(self._scene),
        )
        if getattr(self, "_mfdb_cache_key", None) != cache_key or getattr(self, "_mfdb_surface", None) is None:
            surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, w, h)
            bcr = cairo.Context(surf)
            scale = min((float(w) - 16.0) / max(1.0, self._scene.width), (float(h) - 16.0) / max(1.0, self._scene.height))
            ox = (float(w) - self._scene.width * scale) * 0.5
            oy = (float(h) - self._scene.height * scale) * 0.5
            bcr.save()
            bcr.translate(ox, oy)
            bcr.scale(scale, scale)
            render_artline_context(bcr, self._scene, plate=self._plate)
            bcr.restore()
            surf.flush()
            self._mfdb_surface = surf
            self._mfdb_cache_key = cache_key
        cr.set_source_surface(self._mfdb_surface, 0.0, 0.0)
        cr.paint()
        return True

    def _trigger_svg(self) -> None:
        if self._on_export_svg is not None:
            self._on_export_svg(self._scene)

    def _trigger_pdf(self) -> None:
        if self._on_export_pdf is not None:
            self._on_export_pdf(self._scene, self._plate)


__all__ = [
    "ARTLINE_STUDIO_CSS",
    "CONSTITUTIONAL_FLAGS",
    "HALBWACHS_INK_RGBA",
    "HALBWACHS_PAPER_RGBA",
    "SPOT_BLUE_RGB",
    "SPOT_PINK_RGB",
    "VALID_SEPARATION_PLATES",
    "VALID_WARP_MODES",
    "ArtlineScene",
    "BezierPath",
    "GemArtlineStudioView",
    "TextWarpSpec",
    "build_halbwachs_wrapper_scene",
    "export_pdf",
    "export_png",
    "export_svg",
    "load_artline_scene",
    "render_artline_context",
    "render_separation_plate",
    "rgb_to_cmyk",
    "save_artline_scene",
]
