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
import base64
import datetime
import hashlib
import json
import math
from pathlib import Path
import re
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
# Color Separation Math (CMYK + UCR + HSB% + GEM Optical Spot Channels)
# ---------------------------------------------------------------------------

ARTLINE_PRINT_SCALE_MIN_PCT: float = 10.0
ARTLINE_PRINT_SCALE_MAX_PCT: float = 500.0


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


def apply_cmyk_ucr(
    c: float,
    m: float,
    y: float,
    k: float,
    *,
    y_under_m_reduction: float = 0.50,
    m_under_c_reduction: float = 0.30,
) -> tuple[float, float, float, float]:
    """Apply Artline 2.0 p. 3-19 ink contamination correction directly to separated CMYK.

    Cyan ink carries 30% Magenta contamination and Magenta ink carries 50% Yellow
    contamination:
      - `M' = max(0.0, M - 0.30 * C)` when `M > 0 and C > 0`
      - `Y' = max(0.0, Y - 0.50 * M)` when `Y > 0 and M > 0`
    """
    cc = max(0.0, float(c))
    mm = max(0.0, float(m))
    yy = max(0.0, float(y))
    kk = max(0.0, float(k))
    m_red = max(0.0, min(1.0, float(m_under_c_reduction)))
    y_red = max(0.0, min(1.0, float(y_under_m_reduction)))
    m_out = max(0.0, mm - m_red * cc) if (mm > 0.0 and cc > 0.0) else mm
    y_out = max(0.0, yy - y_red * mm) if (yy > 0.0 and mm > 0.0) else yy
    return (cc, m_out, y_out, kk)


def rgb_to_cmyk_ucr(
    r: float,
    g: float,
    b: float,
    *,
    y_under_m_reduction: float = 0.50,
    m_under_c_reduction: float = 0.30,
    k_boost: float = 0.25,
) -> tuple[float, float, float, float]:
    """Under-Color-Removal (UCR) CMYK color separation for Artline 2.0 press plates.

    Extracts black (`k0`) once via `rgb_to_cmyk(r, g, b)` without double-subtracting
    `k0` inside `(1 - k0)` normalization, then applies exact Artline 2.0 p. 3-19
    ink-contamination compensation on the separated process channels:
      - `M' = max(0.0, M - 0.30 * C)` when `M > 0 and C > 0` (Cyan carries 30% M).
      - `Y' = max(0.0, Y - 0.50 * M)` when `Y > 0 and M > 0` (Magenta carries 50% Y).
      - Optional Black (`K`) shadow boost proportional to `k_boost`.
    """
    c, m, y, k0 = rgb_to_cmyk(r, g, b)
    if k0 >= 1.0 - 1e-9:
        return (0.0, 0.0, 0.0, 1.0)

    c_ucr, m_ucr, y_ucr, _ = apply_cmyk_ucr(
        c,
        m,
        y,
        k0,
        y_under_m_reduction=y_under_m_reduction,
        m_under_c_reduction=m_under_c_reduction,
    )
    m_removed = m - m_ucr
    y_removed = y - y_ucr
    k_added = (0.5 * (y_removed + m_removed) + k0 * (1.0 - k0)) * max(0.0, min(1.0, float(k_boost)))
    k_ucr = max(0.0, min(1.0, k0 + k_added))
    return (c_ucr, m_ucr, y_ucr, k_ucr)


def cmyk_to_cmy(
    c: float,
    m: float,
    y: float,
    k: float,
    *,
    scale: float = 100.0,
) -> tuple[float, float, float]:
    """Artline 2.0 p. 12-5 CMYK-to-CMY ink summation: `min(scale, channel + K)`.

    Defaults to Artline 2.0 percentage scale (`scale=100.0`), clamping each channel
    to `[0.0, scale]`. Pass `scale=1.0` for unit-normalized channels.
    """
    s = float(scale)
    if s <= 0.0:
        raise ValueError(f"scale must be positive; got {scale!r}")
    kk = max(0.0, float(k))
    return (
        max(0.0, min(s, max(0.0, float(c)) + kk)),
        max(0.0, min(s, max(0.0, float(m)) + kk)),
        max(0.0, min(s, max(0.0, float(y)) + kk)),
    )


def hsb_pct_to_rgb(h_pct: float, s_pct: float, b_pct: float) -> tuple[float, float, float]:
    """Artline 2.0 p. 12-8 percentage HSB (`H, S, B in 0..100%`) to RGB `[0..1]`."""
    h_norm = (float(h_pct) % 100.0) / 100.0
    s = max(0.0, min(100.0, float(s_pct))) / 100.0
    v = max(0.0, min(100.0, float(b_pct))) / 100.0
    if s <= 1e-12:
        return (v, v, v)
    sector = h_norm * 6.0
    i = int(math.floor(sector)) % 6
    f = sector - math.floor(sector)
    p = v * (1.0 - s)
    q = v * (1.0 - s * f)
    t = v * (1.0 - s * (1.0 - f))
    if i == 0:
        return (v, t, p)
    if i == 1:
        return (q, v, p)
    if i == 2:
        return (p, v, t)
    if i == 3:
        return (p, q, v)
    if i == 4:
        return (t, p, v)
    return (v, p, q)


def rgb_to_hsb_pct(r: float, g: float, b: float) -> tuple[float, float, float]:
    """Convert RGB `[0..1]` to Artline 2.0 p. 12-8 percentage HSB (`H, S, B in 0..100%`)."""
    rr = max(0.0, min(1.0, float(r)))
    gg = max(0.0, min(1.0, float(g)))
    bb = max(0.0, min(1.0, float(b)))
    mx = max(rr, gg, bb)
    mn = min(rr, gg, bb)
    delta = mx - mn
    b_pct = mx * 100.0
    if mx <= 1e-12:
        return (0.0, 0.0, 0.0)
    s_pct = (delta / mx) * 100.0
    if delta <= 1e-12:
        return (0.0, 0.0, b_pct)
    if mx == rr:
        h_sector = ((gg - bb) / delta) % 6.0
    elif mx == gg:
        h_sector = ((bb - rr) / delta) + 2.0
    else:
        h_sector = ((rr - gg) / delta) + 4.0
    h_pct = ((h_sector / 6.0) % 1.0) * 100.0
    return (h_pct, s_pct, b_pct)


def clamp_print_scale_pct(scale_pct: float) -> float:
    """Clamp Artline 2.0 print scale percentage strictly to `[10.0, 500.0]`."""
    return max(ARTLINE_PRINT_SCALE_MIN_PCT, min(ARTLINE_PRINT_SCALE_MAX_PCT, float(scale_pct)))


def trimmed_page_size(
    paper_w: float,
    paper_h: float,
    h_offset: float,
    v_offset: float,
    *,
    print_scale_pct: float = 100.0,
) -> tuple[float, float]:
    """Compute Artline 2.0 trimmed page dimensions `(W - 2*H_off, H - 2*V_off)` with 10..500% scale clamp."""
    pw = float(paper_w)
    ph = float(paper_h)
    ho = float(h_offset)
    vo = float(v_offset)
    if pw <= 0.0 or ph <= 0.0:
        raise ValueError(f"Paper dimensions must be positive; got ({paper_w!r}, {paper_h!r})")
    if ho < 0.0 or vo < 0.0:
        raise ValueError(f"Page offsets must be non-negative; got ({h_offset!r}, {v_offset!r})")
    scale = clamp_print_scale_pct(print_scale_pct) / 100.0
    tw = max(0.0, pw - 2.0 * ho) * scale
    th = max(0.0, ph - 2.0 * vo) * scale
    return (tw, th)


def artline_auto_leading(pt: float) -> int:
    """Artline 2.0 piecewise Auto-Leading formula in points.

      - `2..7 pt`  -> `pt + 1`
      - `8..11 pt` -> `pt + 2`
      - `>= 12 pt` -> `round(1.20 * pt)`
        (exact matches: 12->14, 14->17, 18->22, 24->29, 36->43, 48->58, 72->86, 80->96)
    """
    p = float(pt)
    if p <= 0.0:
        raise ValueError(f"Point size must be positive; got {pt!r}")
    if p < 8.0:
        return int(math.floor(p + 0.5)) + 1
    if p < 12.0:
        return int(math.floor(p + 0.5)) + 2
    return int(math.floor(1.20 * p + 0.5))


def snap_sixteenth_inch(inches: float) -> float:
    """Snap an inch coordinate downward onto the exact 1/16-inch (`0.0625"`) Artline grid."""
    return math.floor(float(inches) / 0.0625) * 0.0625


def fountain_log_curve(u: float) -> float:
    """Artline 2.0 p. 12-14 convex logarithmic fountain ramp `f(u) = (10**u - 1) / 9`."""
    uc = max(0.0, min(1.0, float(u)))
    return (10.0 ** uc - 1.0) / 9.0


def _plate_ink_color(
    rgba: tuple[float, float, float, float],
    plate: str,
    spot_channel: str = "",
    *,
    ucr: bool = False,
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

    c, m, y, k = rgb_to_cmyk_ucr(r, g, b) if ucr else rgb_to_cmyk(r, g, b)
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


def _plate_ink_density(
    rgba: tuple[float, float, float, float],
    plate: str,
    spot_channel: str = "",
    *,
    ucr: bool = True,
) -> float:
    """Return scalar [0..1] ink density of `rgba` on `plate`."""
    r, g, b, a = rgba
    if a <= 1e-4:
        return 0.0
    if plate == "composite":
        luma = 0.299 * r + 0.587 * g + 0.114 * b
        return max(0.0, min(1.0, (1.0 - luma) * a))
    col = _plate_ink_color(rgba, plate, spot_channel, ucr=ucr)
    if col is None:
        return 0.0
    return max(0.0, min(1.0, float(col[3])))


# ---------------------------------------------------------------------------
# BezierPath, TextWarpSpec, & ArtlineScene
# ---------------------------------------------------------------------------


@dataclass
class FountainFill:
    """Artline 2.0 linear or radial fountain gradient with even or convex logarithmic ramp."""

    kind: str = "linear"  # linear | radial
    angle_deg: float = 0.0
    gradation: str = "even"  # even | log
    stops: list[tuple[float, tuple[float, float, float, float]]] = field(
        default_factory=lambda: [
            (0.0, (0.114, 0.306, 0.847, 1.0)),
            (1.0, (0.925, 0.282, 0.600, 1.0)),
        ]
    )
    cx_frac: float = 0.5
    cy_frac: float = 0.5
    radius_frac: float = 0.5
    direction: str = "inward"  # inward (Artline 2.0 default: r=R -> start, r=0 -> end) | outward

    def __post_init__(self) -> None:
        if self.kind not in ("linear", "radial"):
            raise ValueError(f"Invalid FountainFill kind {self.kind!r}; expected 'linear' or 'radial'")
        if self.gradation not in ("even", "log"):
            raise ValueError(f"Invalid FountainFill gradation {self.gradation!r}; expected 'even' or 'log'")
        if self.direction not in ("inward", "outward"):
            raise ValueError(f"Invalid FountainFill direction {self.direction!r}; expected 'inward' or 'outward'")
        norm_stops: list[tuple[float, tuple[float, float, float, float]]] = []
        for pos, col in self.stops:
            norm_stops.append((max(0.0, min(1.0, float(pos))), _norm_rgba(col, HALBWACHS_INK_RGBA)))
        if len(norm_stops) < 2:
            norm_stops = [(0.0, (0.114, 0.306, 0.847, 1.0)), (1.0, (0.925, 0.282, 0.600, 1.0))]
        norm_stops.sort(key=lambda item: item[0])
        self.stops = norm_stops

    def radial_param(self, r: float, radius: float) -> float:
        """Map radial distance `r` within `radius` to fountain progression `t in [0..1]`.

        Artline 2.0 p. 12-14 blends inward by default: `t_radial = 1.0 - min(1.0, r / R)`
        so `r = R` maps to `start_color` (`t=0`) and `r = 0` maps to `end_color` (`t=1`).
        """
        rho = min(1.0, max(0.0, float(r)) / max(1e-9, float(radius)))
        if self.direction == "inward":
            return 1.0 - rho
        return rho

    def sample_rgba(self, t: float) -> tuple[float, float, float, float]:
        """Evaluate fountain color at progression parameter `t in [0..1]` (`0=start, 1=end`)."""
        u = max(0.0, min(1.0, float(t)))
        if self.gradation == "log":
            # Artline 2.0 p. 12-14: gradual start, rapid transition toward end (convex f'' > 0)
            u = fountain_log_curve(u)
        if u <= self.stops[0][0]:
            return self.stops[0][1]
        if u >= self.stops[-1][0]:
            return self.stops[-1][1]
        for idx in range(len(self.stops) - 1):
            p0, c0 = self.stops[idx]
            p1, c1 = self.stops[idx + 1]
            if p0 <= u <= p1:
                span = max(1e-9, p1 - p0)
                f = (u - p0) / span
                return (
                    c0[0] + (c1[0] - c0[0]) * f,
                    c0[1] + (c1[1] - c0[1]) * f,
                    c0[2] + (c1[2] - c0[2]) * f,
                    c0[3] + (c1[3] - c0[3]) * f,
                )
        return self.stops[-1][1]

    def sample_radial_rgba(self, r: float, radius: float) -> tuple[float, float, float, float]:
        """Evaluate radial fountain at radius `r` within total `radius` (`R`)."""
        return self.sample_rgba(self.radial_param(r, radius))

    def sample(self, pos: float, *, radius: float | None = None) -> tuple[float, float, float, float]:
        """Evaluate fountain along its geometric axis.

        - For `linear`: `pos in [0..1]` progresses from `stops[0]` to `stops[-1]`.
        - For `radial`: `pos` is radial distance (when `radius` is given) or normalized
          radius `r / R in [0..1]`, mapped via `radial_param` (`1 - min(1, r/R)` for
          Artline 2.0 default `direction="inward"`).
        """
        if self.kind == "radial":
            if radius is not None:
                return self.sample_radial_rgba(pos, radius)
            return self.sample_radial_rgba(pos, 1.0)
        return self.sample_rgba(pos)

    def resolved_gradient_stops(
        self,
        *,
        log_samples: int = 12,
    ) -> list[tuple[float, tuple[float, float, float, float]]]:
        """Return ascending `(offset_0_to_1, rgba)` stops ready for PyCairo & SVG gradients.

        For inward radial gradients (Artline 2.0 default), `offset=0.0` (center, `r=0`)
        carries `stops[-1]` (`end_color`) and `offset=1.0` (outer perimeter, `r=R`)
        carries `stops[0]` (`start_color`).
        """
        inward_radial = self.kind == "radial" and self.direction == "inward"
        if self.gradation == "log":
            n = max(2, int(log_samples))
            out: list[tuple[float, tuple[float, float, float, float]]] = []
            for i in range(n + 1):
                offset = i / float(n)
                t_prog = (1.0 - offset) if inward_radial else offset
                out.append((offset, self.sample_rgba(t_prog)))
            return out
        if inward_radial:
            mapped = [(1.0 - p, rgba) for p, rgba in self.stops]
            mapped.sort(key=lambda item: item[0])
            return mapped
        return list(self.stops)

    def build_cairo_pattern(
        self,
        bbox: tuple[float, float, float, float],
        *,
        plate: str = "composite",
        spot_channel: str = "",
        ucr: bool = False,
    ) -> cairo.Pattern:
        """Create a PyCairo LinearGradient or RadialGradient over `bbox=(x0,y0,x1,y1)`."""
        x0, y0, x1, y1 = bbox
        w = max(1.0, x1 - x0)
        h = max(1.0, y1 - y0)
        cx = x0 + w * self.cx_frac
        cy = y0 + h * self.cy_frac
        if self.kind == "radial":
            rad = max(1.0, math.hypot(w, h) * self.radius_frac)
            pat: cairo.Pattern = cairo.RadialGradient(cx, cy, 0.0, cx, cy, rad)
        else:
            ang = math.radians(self.angle_deg)
            dx = math.cos(ang) * (w * 0.5)
            dy = math.sin(ang) * (h * 0.5)
            pat = cairo.LinearGradient(cx - dx, cy - dy, cx + dx, cy + dy)

        raw_stops = self.resolved_gradient_stops(log_samples=12)

        for pos, rgba in raw_stops:
            if plate == "composite":
                c = rgba
            else:
                proj = _plate_ink_color(rgba, plate, spot_channel, ucr=ucr)
                c = proj if proj is not None else (1.0, 1.0, 1.0, 0.0)
            pat.add_color_stop_rgba(pos, c[0], c[1], c[2], c[3])
        return pat

    def to_dict(self) -> dict[str, Any]:
        return {
            "kind": self.kind,
            "angle_deg": self.angle_deg,
            "gradation": self.gradation,
            "stops": [[p, list(c)] for p, c in self.stops],
            "cx_frac": self.cx_frac,
            "cy_frac": self.cy_frac,
            "radius_frac": self.radius_frac,
            "direction": self.direction,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> FountainFill:
        stops = [
            (float(s[0]), _norm_rgba(s[1], HALBWACHS_INK_RGBA))
            for s in data.get("stops", [])
        ]
        return cls(
            kind=str(data.get("kind", "linear")),
            angle_deg=float(data.get("angle_deg", 0.0)),
            gradation=str(data.get("gradation", "even")),
            stops=stops,
            cx_frac=float(data.get("cx_frac", 0.5)),
            cy_frac=float(data.get("cy_frac", 0.5)),
            radius_frac=float(data.get("radius_frac", 0.5)),
            direction=str(data.get("direction", "inward")),
        )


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
    fountain_fill: FountainFill | None = None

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

    def bounding_box(self) -> tuple[float, float, float, float]:
        """Compute (min_x, min_y, max_x, max_y) across all anchor and control points."""
        xs: list[float] = []
        ys: list[float] = []
        for cmd, coords in self.segments:
            c = cmd.upper()
            if c == "Z":
                continue
            for idx in range(0, len(coords) - 1, 2):
                xs.append(float(coords[idx]))
                ys.append(float(coords[idx + 1]))
        if not xs:
            return (0.0, 0.0, 1.0, 1.0)
        return (min(xs), min(ys), max(xs), max(ys))

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {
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
        if self.fountain_fill is not None:
            out["fountain_fill"] = self.fountain_fill.to_dict()
        return out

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
        ff_raw = data.get("fountain_fill")
        ff = FountainFill.from_dict(ff_raw) if isinstance(ff_raw, Mapping) else None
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
            fountain_fill=ff,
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
class MaskGroup:
    """Artline 2.0 clipping mask group (`cr.clip()` in PyCairo and `<clipPath>` in SVG)."""

    group_id: str
    clip_path: BezierPath
    targets: list[BezierPath] = field(default_factory=list)
    draw_mask_border: bool = True
    layer_id: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "group_id": self.group_id,
            "clip_path": self.clip_path.to_dict(),
            "targets": [t.to_dict() for t in self.targets],
            "draw_mask_border": self.draw_mask_border,
            "layer_id": self.layer_id,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> MaskGroup:
        return cls(
            group_id=str(data.get("group_id", "mask_0")),
            clip_path=BezierPath.from_dict(data["clip_path"]),
            targets=[BezierPath.from_dict(t) for t in data.get("targets", []) if isinstance(t, Mapping)],
            draw_mask_border=bool(data.get("draw_mask_border", True)),
            layer_id=str(data.get("layer_id", "")),
        )


@dataclass
class CompoundPath:
    """Artline 2.0 Merge Elements compound path (`FILL_RULE_EVEN_ODD` / `evenodd` cutouts)."""

    compound_id: str
    subpaths: list[BezierPath] = field(default_factory=list)
    fill_rule: str = "evenodd"  # evenodd | nonzero
    stroke_rgba: tuple[float, float, float, float] | None = HALBWACHS_INK_RGBA
    fill_rgba: tuple[float, float, float, float] | None = HALBWACHS_INK_RGBA
    stroke_width: float = 1.0
    dash_pattern: list[float] = field(default_factory=list)
    spot_channel: str = ""
    label: str = ""
    fountain_fill: FountainFill | None = None

    def bounding_box(self) -> tuple[float, float, float, float]:
        if not self.subpaths:
            return (0.0, 0.0, 1.0, 1.0)
        boxes = [sp.bounding_box() for sp in self.subpaths]
        return (
            min(b[0] for b in boxes),
            min(b[1] for b in boxes),
            max(b[2] for b in boxes),
            max(b[3] for b in boxes),
        )

    def draw_cairo(self, cr: cairo.Context) -> None:
        cr.new_path()
        for sp in self.subpaths:
            cur_x, cur_y = 0.0, 0.0
            for cmd, coords in sp.segments:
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
                    qx, qy, ex, ey = coords[0], coords[1], coords[2], coords[3]
                    c1x = cur_x + (2.0 / 3.0) * (qx - cur_x)
                    c1y = cur_y + (2.0 / 3.0) * (qy - cur_y)
                    c2x = ex + (2.0 / 3.0) * (qx - ex)
                    c2y = ey + (2.0 / 3.0) * (qy - ey)
                    cr.curve_to(c1x, c1y, c2x, c2y, ex, ey)
                    cur_x, cur_y = ex, ey
                elif c == "Z":
                    cr.close_path()
            if sp.closed:
                cr.close_path()

    def to_svg_d(self) -> str:
        return " ".join(sp.to_svg_d() for sp in self.subpaths if sp.segments)

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {
            "compound_id": self.compound_id,
            "subpaths": [sp.to_dict() for sp in self.subpaths],
            "fill_rule": self.fill_rule,
            "stroke_rgba": list(self.stroke_rgba) if self.stroke_rgba is not None else None,
            "fill_rgba": list(self.fill_rgba) if self.fill_rgba is not None else None,
            "stroke_width": self.stroke_width,
            "dash_pattern": list(self.dash_pattern),
            "spot_channel": self.spot_channel,
            "label": self.label,
        }
        if self.fountain_fill is not None:
            out["fountain_fill"] = self.fountain_fill.to_dict()
        return out

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> CompoundPath:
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
        ff_raw = data.get("fountain_fill")
        return cls(
            compound_id=str(data.get("compound_id", "compound_0")),
            subpaths=[BezierPath.from_dict(sp) for sp in data.get("subpaths", []) if isinstance(sp, Mapping)],
            fill_rule=str(data.get("fill_rule", "evenodd")),
            stroke_rgba=stroke,
            fill_rgba=fill,
            stroke_width=float(data.get("stroke_width", 1.0)),
            dash_pattern=[float(v) for v in data.get("dash_pattern", [])],
            spot_channel=str(data.get("spot_channel", "")),
            label=str(data.get("label", "")),
            fountain_fill=FountainFill.from_dict(ff_raw) if isinstance(ff_raw, Mapping) else None,
        )


@dataclass
class PathTextSpec:
    """Arc-length parameterized text attached along an arbitrary BezierPath."""

    text: str
    bezier_path: BezierPath
    fit_mode: str = "none"  # none | spacing | size
    show_path: bool = True
    rotate_glyphs: bool = True
    font_family: str = "serif"
    font_size: float = 16.0
    bold: bool = False
    color_rgba: tuple[float, float, float, float] = HALBWACHS_INK_RGBA
    spot_channel: str = ""
    path_length: float = 0.0
    effective_font_size: float = 16.0
    effective_spacing: float = 0.0
    glyph_transforms: list[dict[str, float | str]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "text": self.text,
            "bezier_path": self.bezier_path.to_dict(),
            "fit_mode": self.fit_mode,
            "show_path": self.show_path,
            "rotate_glyphs": self.rotate_glyphs,
            "font_family": self.font_family,
            "font_size": self.font_size,
            "bold": self.bold,
            "color_rgba": list(self.color_rgba),
            "spot_channel": self.spot_channel,
            "path_length": self.path_length,
            "effective_font_size": self.effective_font_size,
            "effective_spacing": self.effective_spacing,
            "glyph_transforms": [dict(g) for g in self.glyph_transforms],
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> PathTextSpec:
        return cls(
            text=str(data.get("text", "")),
            bezier_path=BezierPath.from_dict(data["bezier_path"]),
            fit_mode=str(data.get("fit_mode", "none")),
            show_path=bool(data.get("show_path", True)),
            rotate_glyphs=bool(data.get("rotate_glyphs", True)),
            font_family=str(data.get("font_family", "serif")),
            font_size=float(data.get("font_size", 16.0)),
            bold=bool(data.get("bold", False)),
            color_rgba=_norm_rgba(data.get("color_rgba"), HALBWACHS_INK_RGBA),
            spot_channel=str(data.get("spot_channel", "")),
            path_length=float(data.get("path_length", 0.0)),
            effective_font_size=float(data.get("effective_font_size", data.get("font_size", 16.0))),
            effective_spacing=float(data.get("effective_spacing", 0.0)),
            glyph_transforms=[dict(g) for g in data.get("glyph_transforms", [])],
        )


@dataclass
class ArtlineLayer:
    """Unlimited Layer Manager record with background slide linking."""

    layer_id: str
    name: str
    visible: bool = True
    locked: bool = False
    is_background: bool = False
    linked_bg_id: str = ""
    path_ids: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "layer_id": self.layer_id,
            "name": self.name,
            "visible": self.visible,
            "locked": self.locked,
            "is_background": self.is_background,
            "linked_bg_id": self.linked_bg_id,
            "path_ids": list(self.path_ids),
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> ArtlineLayer:
        return cls(
            layer_id=str(data.get("layer_id", "layer_0")),
            name=str(data.get("name", "Layer")),
            visible=bool(data.get("visible", True)),
            locked=bool(data.get("locked", False)),
            is_background=bool(data.get("is_background", False)),
            linked_bg_id=str(data.get("linked_bg_id", "")),
            path_ids=[str(pid) for pid in data.get("path_ids", [])],
        )


@dataclass
class ArtlineScene:
    """Vector illustration scene with Bezier paths, text warps, layers, and combine algebra."""

    title: str = "GEM Artline Composition"
    width: float = 640.0
    height: float = 380.0
    background_rgba: tuple[float, float, float, float] = HALBWACHS_PAPER_RGBA
    monochrome_halbwachs: bool = False
    paths: list[BezierPath] = field(default_factory=list)
    warps: list[TextWarpSpec] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)
    layers: list[ArtlineLayer] = field(default_factory=list)
    mask_groups: list[MaskGroup] = field(default_factory=list)
    compound_paths: list[CompoundPath] = field(default_factory=list)
    path_texts: list[PathTextSpec] = field(default_factory=list)
    raster_underlay: dict[str, Any] | None = None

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
        out: dict[str, Any] = {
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
        if self.layers:
            out["layers"] = [ly.to_dict() for ly in self.layers]
        if self.mask_groups:
            out["mask_groups"] = [mg.to_dict() for mg in self.mask_groups]
        if self.compound_paths:
            out["compound_paths"] = [cp.to_dict() for cp in self.compound_paths]
        if self.path_texts:
            out["path_texts"] = [pt.to_dict() for pt in self.path_texts]
        if self.raster_underlay is not None:
            out["raster_underlay"] = dict(self.raster_underlay)
        return out

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> ArtlineScene:
        ru = data.get("raster_underlay")
        return cls(
            title=str(data.get("title", "GEM Artline Composition")),
            width=float(data.get("width", 640.0)),
            height=float(data.get("height", 380.0)),
            background_rgba=_norm_rgba(data.get("background_rgba"), HALBWACHS_PAPER_RGBA),
            monochrome_halbwachs=bool(data.get("monochrome_halbwachs", False)),
            paths=[BezierPath.from_dict(p) for p in data.get("paths", []) if isinstance(p, Mapping)],
            warps=[TextWarpSpec.from_dict(w) for w in data.get("warps", []) if isinstance(w, Mapping)],
            metadata=dict(data.get("metadata", {})),
            layers=[ArtlineLayer.from_dict(ly) for ly in data.get("layers", []) if isinstance(ly, Mapping)],
            mask_groups=[MaskGroup.from_dict(mg) for mg in data.get("mask_groups", []) if isinstance(mg, Mapping)],
            compound_paths=[CompoundPath.from_dict(cp) for cp in data.get("compound_paths", []) if isinstance(cp, Mapping)],
            path_texts=[PathTextSpec.from_dict(pt) for pt in data.get("path_texts", []) if isinstance(pt, Mapping)],
            raster_underlay=dict(ru) if isinstance(ru, Mapping) else None,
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
# Artline 2.0 Interactive Bit-Image Autotracer (Marching Squares + DP + Schneider)
# ---------------------------------------------------------------------------


def compute_polygon_signed_area(pts: Sequence[tuple[float, float]]) -> float:
    """Compute signed polygon area in y-down screen coords (>0 CW, <0 CCW)."""
    n = len(pts)
    if n < 3:
        return 0.0
    acc = 0.0
    for i in range(n):
        x0, y0 = pts[i]
        x1, y1 = pts[(i + 1) % n]
        acc += x0 * y1 - x1 * y0
    return 0.5 * acc


def contour_winding(pts: Sequence[tuple[float, float]]) -> str:
    """Return 'CW' for positive y-down signed area (outer) or 'CCW' (inner hole)."""
    return "CW" if compute_polygon_signed_area(pts) >= 0.0 else "CCW"


def _point_in_polygon(pt: tuple[float, float], poly: Sequence[tuple[float, float]]) -> bool:
    px, py = pt
    inside = False
    n = len(poly)
    if n < 3:
        return False
    j = n - 1
    for i in range(n):
        xi, yi = poly[i]
        xj, yj = poly[j]
        if ((yi > py) != (yj > py)) and (px < (xj - xi) * (py - yi) / ((yj - yi) + 1e-12) + xi):
            inside = not inside
        j = i
    return inside


def _morphological_close(mask: list[list[int]], radius: int) -> list[list[int]]:
    """Binary morphological closing (dilate then erode) to bridge 1..3px pits/gaps."""
    r = max(0, min(3, int(radius)))
    if r == 0 or not mask or not mask[0]:
        return [list(row) for row in mask]
    h = len(mask)
    w = len(mask[0])
    dilated = [[0] * w for _ in range(h)]
    for y in range(h):
        y0, y1 = max(0, y - r), min(h - 1, y + r)
        for x in range(w):
            x0, x1 = max(0, x - r), min(w - 1, x + r)
            hit = 0
            for yy in range(y0, y1 + 1):
                row = mask[yy]
                for xx in range(x0, x1 + 1):
                    if row[xx]:
                        hit = 1
                        break
                if hit:
                    break
            dilated[y][x] = hit
    eroded = [[0] * w for _ in range(h)]
    for y in range(h):
        y0, y1 = max(0, y - r), min(h - 1, y + r)
        for x in range(w):
            x0, x1 = max(0, x - r), min(w - 1, x + r)
            keep = 1
            for yy in range(y0, y1 + 1):
                row = dilated[yy]
                for xx in range(x0, x1 + 1):
                    if not row[xx]:
                        keep = 0
                        break
                if not keep:
                    break
            eroded[y][x] = keep
    return eroded


def _marching_squares_contours(mask: list[list[int]]) -> list[list[tuple[float, float]]]:
    """Extract deterministic closed polygonal contours from a binary HxW mask."""
    if not mask or not mask[0]:
        return []
    h = len(mask)
    w = len(mask[0])
    # 1-cell zero padding ensures contours touching image edges close cleanly
    pad = [[0] * (w + 2)]
    for row in mask:
        pad.append([0] + [1 if v else 0 for v in row] + [0])
    pad.append([0] * (w + 2))

    # Quantize midpoint keys to integers (2x coords) for exact deterministic stitching
    def _q(x: float, y: float) -> tuple[int, int]:
        return (int(round(x * 2.0)), int(round(y * 2.0)))

    # Directed edges keeping foreground (1) on the right -> CW outer, CCW inner in y-down
    # Bit order: tl=8, tr=4, br=2, bl=1. Edges: T=0, R=1, B=2, L=3
    table: dict[int, list[tuple[int, int]]] = {
        0: [],
        1: [(2, 3)],
        2: [(1, 2)],
        3: [(1, 3)],
        4: [(0, 1)],
        5: [(0, 3), (2, 1)],  # saddle resolved consistently
        6: [(0, 2)],
        7: [(0, 3)],
        8: [(3, 0)],
        9: [(2, 0)],
        10: [(3, 2), (1, 0)],  # saddle
        11: [(1, 0)],
        12: [(3, 1)],
        13: [(2, 1)],
        14: [(3, 2)],
        15: [],
    }

    adj: dict[tuple[int, int], list[tuple[int, int]]] = {}
    for py in range(h + 1):
        row0 = pad[py]
        row1 = pad[py + 1]
        for px in range(w + 1):
            code = (row0[px] << 3) | (row0[px + 1] << 2) | (row1[px + 1] << 1) | row1[px]
            segs = table[code]
            if not segs:
                continue
            # Unpadded coordinates: pixel (0,0) center sits at (0.5, 0.5)
            # Padded cell (px, py) spans from (px - 0.5, py - 0.5) to (px + 0.5, py + 0.5)
            edge_pts = (
                (px * 1.0, py - 0.5),  # 0: Top
                (px + 0.5, py * 1.0),  # 1: Right
                (px * 1.0, py + 0.5),  # 2: Bottom
                (px - 0.5, py * 1.0),  # 3: Left
            )
            for e_from, e_to in segs:
                a = _q(*edge_pts[e_from])
                b = _q(*edge_pts[e_to])
                if a != b:
                    adj.setdefault(a, []).append(b)

    visited: set[tuple[tuple[int, int], tuple[int, int]]] = set()
    contours: list[list[tuple[float, float]]] = []
    for start in sorted(adj.keys()):
        for nxt in list(adj[start]):
            if (start, nxt) in visited:
                continue
            loop_q = [start]
            cur = start
            step = nxt
            guard = 0
            max_guard = (w + 2) * (h + 2) * 4 + 16
            while guard < max_guard:
                guard += 1
                visited.add((cur, step))
                if step == start:
                    break
                loop_q.append(step)
                cands = [cand for cand in adj.get(step, []) if (step, cand) not in visited]
                if not cands:
                    break
                cur, step = step, cands[0]
            if len(loop_q) >= 3:
                poly = [(qx * 0.5, qy * 0.5) for qx, qy in loop_q]
                if abs(compute_polygon_signed_area(poly)) > 1e-4:
                    contours.append(poly)

    # Enforce canonical CW outer / CCW inner hole winding via nesting parity
    oriented: list[list[tuple[float, float]]] = []
    for i, poly in enumerate(contours):
        probe = poly[0]
        depth = 0
        for j, other in enumerate(contours):
            if i != j and _point_in_polygon(probe, other):
                depth += 1
        want_cw = (depth % 2 == 0)
        area = compute_polygon_signed_area(poly)
        if want_cw and area < 0.0:
            poly = list(reversed(poly))
        elif (not want_cw) and area > 0.0:
            poly = list(reversed(poly))
        oriented.append(poly)
    return oriented


def _point_line_dist(
    p: tuple[float, float], a: tuple[float, float], b: tuple[float, float]
) -> float:
    dx, dy = b[0] - a[0], b[1] - a[1]
    denom = dx * dx + dy * dy
    if denom < 1e-12:
        return math.hypot(p[0] - a[0], p[1] - a[1])
    t = max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / denom))
    proj_x = a[0] + t * dx
    proj_y = a[1] + t * dy
    return math.hypot(p[0] - proj_x, p[1] - proj_y)


def _douglas_peucker_open(
    pts: Sequence[tuple[float, float]], eps: float
) -> list[tuple[float, float]]:
    if len(pts) <= 2:
        return list(pts)
    a, b = pts[0], pts[-1]
    max_d = -1.0
    max_i = 0
    for i in range(1, len(pts) - 1):
        d = _point_line_dist(pts[i], a, b)
        if d > max_d:
            max_d = d
            max_i = i
    if max_d > eps:
        left = _douglas_peucker_open(pts[: max_i + 1], eps)
        right = _douglas_peucker_open(pts[max_i:], eps)
        return left[:-1] + right
    return [a, b]


def _douglas_peucker_closed(
    poly: Sequence[tuple[float, float]], eps: float
) -> list[tuple[float, float]]:
    n = len(poly)
    if n <= 3 or eps <= 1e-9:
        return list(poly)
    # Split closed loop at farthest pair of vertices for seam-free simplification
    p0 = poly[0]
    far_i = max(range(1, n), key=lambda i: (poly[i][0] - p0[0]) ** 2 + (poly[i][1] - p0[1]) ** 2)
    half1 = _douglas_peucker_open(list(poly[: far_i + 1]), eps)
    half2 = _douglas_peucker_open(list(poly[far_i:]) + [poly[0]], eps)
    merged = half1[:-1] + half2[:-1]
    return merged if len(merged) >= 3 else list(poly[:3])


def _v_add(a: tuple[float, float], b: tuple[float, float]) -> tuple[float, float]:
    return (a[0] + b[0], a[1] + b[1])


def _v_sub(a: tuple[float, float], b: tuple[float, float]) -> tuple[float, float]:
    return (a[0] - b[0], a[1] - b[1])


def _v_scale(a: tuple[float, float], s: float) -> tuple[float, float]:
    return (a[0] * s, a[1] * s)


def _v_dot(a: tuple[float, float], b: tuple[float, float]) -> float:
    return a[0] * b[0] + a[1] * b[1]


def _v_norm(a: tuple[float, float]) -> tuple[float, float]:
    mag = math.hypot(a[0], a[1])
    if mag < 1e-12:
        return (1.0, 0.0)
    return (a[0] / mag, a[1] / mag)


def _eval_cubic_pt(
    q: tuple[tuple[float, float], tuple[float, float], tuple[float, float], tuple[float, float]],
    t: float,
) -> tuple[float, float]:
    mt = 1.0 - t
    b0 = mt * mt * mt
    b1 = 3.0 * mt * mt * t
    b2 = 3.0 * mt * t * t
    b3 = t * t * t
    return (
        b0 * q[0][0] + b1 * q[1][0] + b2 * q[2][0] + b3 * q[3][0],
        b0 * q[0][1] + b1 * q[1][1] + b2 * q[2][1] + b3 * q[3][1],
    )


def _eval_cubic_d1(
    q: tuple[tuple[float, float], tuple[float, float], tuple[float, float], tuple[float, float]],
    t: float,
) -> tuple[float, float]:
    mt = 1.0 - t
    d0 = _v_scale(_v_sub(q[1], q[0]), 3.0 * mt * mt)
    d1 = _v_scale(_v_sub(q[2], q[1]), 6.0 * mt * t)
    d2 = _v_scale(_v_sub(q[3], q[2]), 3.0 * t * t)
    return _v_add(_v_add(d0, d1), d2)


def _eval_cubic_d2(
    q: tuple[tuple[float, float], tuple[float, float], tuple[float, float], tuple[float, float]],
    t: float,
) -> tuple[float, float]:
    a = _v_sub(_v_sub(q[2], _v_scale(q[1], 2.0)), _v_scale(q[0], -1.0))
    b = _v_sub(_v_sub(q[3], _v_scale(q[2], 2.0)), _v_scale(q[1], -1.0))
    return _v_add(_v_scale(a, 6.0 * (1.0 - t)), _v_scale(b, 6.0 * t))


def _chord_length_params(pts: Sequence[tuple[float, float]]) -> list[float]:
    u = [0.0]
    for i in range(1, len(pts)):
        u.append(u[-1] + math.hypot(pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1]))
    total = u[-1]
    if total < 1e-12:
        n = max(1, len(pts) - 1)
        return [i / n for i in range(len(pts))]
    return [v / total for v in u]


def _generate_schneider_cubic(
    pts: Sequence[tuple[float, float]],
    u: Sequence[float],
    t_hat1: tuple[float, float],
    t_hat2: tuple[float, float],
) -> tuple[tuple[float, float], tuple[float, float], tuple[float, float], tuple[float, float]]:
    """Schneider (Graphics Gems 1990) least-squares cubic Bezier fit."""
    p0, p3 = pts[0], pts[-1]
    c00 = c01 = c11 = x0 = x1 = 0.0
    for i, pt in enumerate(pts):
        ui = u[i]
        mt = 1.0 - ui
        b0 = mt * mt * mt
        b1 = 3.0 * mt * mt * ui
        b2 = 3.0 * mt * ui * ui
        b3 = ui * ui * ui
        a1 = _v_scale(t_hat1, b1)
        a2 = _v_scale(t_hat2, b2)
        c00 += _v_dot(a1, a1)
        c01 += _v_dot(a1, a2)
        c11 += _v_dot(a2, a2)
        tmp = _v_sub(pt, _v_add(_v_scale(p0, b0 + b1), _v_scale(p3, b2 + b3)))
        x0 += _v_dot(a1, tmp)
        x1 += _v_dot(a2, tmp)

    det_c = c00 * c11 - c01 * c01
    det_x0 = x0 * c11 - x1 * c01
    det_x1 = c00 * x1 - c01 * x0
    alpha_l = (det_x0 / det_c) if abs(det_c) > 1e-12 else 0.0
    alpha_r = (det_x1 / det_c) if abs(det_c) > 1e-12 else 0.0

    seg_len = math.hypot(p3[0] - p0[0], p3[1] - p0[1])
    eps = 1e-6 * max(1.0, seg_len)
    if alpha_l < eps or alpha_r < eps:
        d = seg_len / 3.0
        return (p0, _v_add(p0, _v_scale(t_hat1, d)), _v_add(p3, _v_scale(t_hat2, d)), p3)
    return (p0, _v_add(p0, _v_scale(t_hat1, alpha_l)), _v_add(p3, _v_scale(t_hat2, alpha_r)), p3)


def _fit_schneider_chain(
    pts: Sequence[tuple[float, float]],
    error_tol: float,
    t_hat1: tuple[float, float] | None = None,
    t_hat2: tuple[float, float] | None = None,
    depth: int = 0,
) -> list[tuple[tuple[float, float], tuple[float, float], tuple[float, float], tuple[float, float]]]:
    """Recursively fit a point chain with Schneider cubic Bezier segments."""
    if len(pts) < 2:
        return []
    if len(pts) == 2:
        p0, p3 = pts[0], pts[1]
        d = math.hypot(p3[0] - p0[0], p3[1] - p0[1]) / 3.0
        th1 = t_hat1 if t_hat1 is not None else _v_norm(_v_sub(p3, p0))
        th2 = t_hat2 if t_hat2 is not None else _v_norm(_v_sub(p0, p3))
        return [(p0, _v_add(p0, _v_scale(th1, d)), _v_add(p3, _v_scale(th2, d)), p3)]

    th1 = t_hat1 if t_hat1 is not None else _v_norm(_v_sub(pts[1], pts[0]))
    th2 = t_hat2 if t_hat2 is not None else _v_norm(_v_sub(pts[-2], pts[-1]))
    u = _chord_length_params(pts)
    tol_sq = max(1e-6, float(error_tol) ** 2)
    iter_tol_sq = tol_sq * 4.0

    cub = _generate_schneider_cubic(pts, u, th1, th2)

    def _max_err(curve: Any, params: Sequence[float]) -> tuple[float, int]:
        best_err = 0.0
        split_idx = len(pts) // 2
        for i in range(1, len(pts) - 1):
            ev = _eval_cubic_pt(curve, params[i])
            d2 = (ev[0] - pts[i][0]) ** 2 + (ev[1] - pts[i][1]) ** 2
            if d2 >= best_err:
                best_err = d2
                split_idx = i
        return best_err, split_idx

    err_sq, split_i = _max_err(cub, u)
    if err_sq <= tol_sq or depth >= 8:
        return [cub]

    if err_sq < iter_tol_sq:
        for _ in range(4):
            u_new: list[float] = []
            for i, pt in enumerate(pts):
                ui = u[i]
                q0 = _eval_cubic_pt(cub, ui)
                q1 = _eval_cubic_d1(cub, ui)
                q2 = _eval_cubic_d2(cub, ui)
                diff = _v_sub(q0, pt)
                num = _v_dot(diff, q1)
                den = _v_dot(q1, q1) + _v_dot(diff, q2)
                ui_next = ui - (num / den) if abs(den) > 1e-12 else ui
                u_new.append(max(0.0, min(1.0, ui_next)))
            u = u_new
            cub = _generate_schneider_cubic(pts, u, th1, th2)
            err_sq, split_i = _max_err(cub, u)
            if err_sq <= tol_sq:
                return [cub]

    split_i = max(1, min(len(pts) - 2, split_i))
    v1 = _v_sub(pts[split_i - 1], pts[split_i])
    v2 = _v_sub(pts[split_i], pts[split_i + 1])
    t_center = _v_norm(_v_add(v1, v2))
    left = _fit_schneider_chain(pts[: split_i + 1], error_tol, th1, t_center, depth + 1)
    right = _fit_schneider_chain(pts[split_i:], error_tol, _v_scale(t_center, -1.0), th2, depth + 1)
    return left + right


def _fit_closed_contour_to_bezier(
    poly: Sequence[tuple[float, float]],
    *,
    path_id: str,
    precision: float,
    scale_x: float,
    scale_y: float,
    offset_x: float,
    offset_y: float,
    fill_rgba: tuple[float, float, float, float],
    stroke_rgba: tuple[float, float, float, float] | None,
) -> BezierPath:
    prec = max(0.0, min(100.0, float(precision)))
    dp_eps = max(0.05, ((100.0 - prec) / 100.0) * 3.5)
    fit_tol = max(0.12, ((100.0 - prec) / 100.0) * 2.4 + 0.12)

    orig_winding = contour_winding(poly)
    simp = _douglas_peucker_closed(poly, dp_eps)
    # Preserve original winding after simplification
    if contour_winding(simp) != orig_winding:
        simp = list(reversed(simp))
    scaled = [(offset_x + x * scale_x, offset_y + y * scale_y) for x, y in simp]

    # Detect sharp corners (> 52 deg turn) so rectangular features keep crisp corners
    n = len(scaled)
    corners: list[int] = []
    cos_thresh = math.cos(math.radians(52.0))
    for i in range(n):
        p_prev = scaled[(i - 1) % n]
        p_cur = scaled[i]
        p_next = scaled[(i + 1) % n]
        d1 = _v_norm(_v_sub(p_cur, p_prev))
        d2 = _v_norm(_v_sub(p_next, p_cur))
        if _v_dot(d1, d2) < cos_thresh:
            corners.append(i)

    cubics: list[tuple[tuple[float, float], tuple[float, float], tuple[float, float], tuple[float, float]]] = []
    if len(corners) >= 2:
        for idx, c0 in enumerate(corners):
            c1 = corners[(idx + 1) % len(corners)]
            chain: list[tuple[float, float]] = [scaled[c0]]
            cur = c0
            while cur != c1:
                cur = (cur + 1) % n
                chain.append(scaled[cur])
            cubics.extend(_fit_schneider_chain(chain, fit_tol))
    else:
        closed_pts = list(scaled) + [scaled[0]]
        cubics.extend(_fit_schneider_chain(closed_pts, fit_tol))

    segs: list[tuple[str, tuple[float, ...]]] = []
    if cubics:
        segs.append(("M", (cubics[0][0][0], cubics[0][0][1])))
        for _p0, c1, c2, p3 in cubics:
            segs.append(("C", (c1[0], c1[1], c2[0], c2[1], p3[0], p3[1])))
        segs.append(("Z", ()))

    return BezierPath(
        path_id=path_id,
        segments=segs,
        closed=True,
        stroke_rgba=stroke_rgba,
        fill_rgba=fill_rgba,
        stroke_width=0.75,
        label=f"autotrace:{orig_winding}",
    )


def _normalize_gray_grid(raster: Any) -> list[list[int]]:
    """Accept 2D gray array, ScanBuffer-like object, or (w, h, bytes) -> HxW [0..255]."""
    if hasattr(raster, "width") and hasattr(raster, "height") and hasattr(raster, "pixels"):
        w = int(raster.width)
        h = int(raster.height)
        px = raster.pixels
        grid: list[list[int]] = []
        for y in range(h):
            row: list[int] = []
            for x in range(w):
                o = (y * w + x) * 4
                r, g, b, a = px[o], px[o + 1], px[o + 2], px[o + 3]
                luma = 0.299 * r + 0.587 * g + 0.114 * b
                af = a / 255.0
                blended = luma * af + 255.0 * (1.0 - af)
                row.append(max(0, min(255, int(round(blended)))))
            grid.append(row)
        return grid
    rows = list(raster)
    if not rows:
        return []
    return [[max(0, min(255, int(round(float(v))))) for v in row] for row in rows]


def autotrace_raster_to_beziers(
    raster: Any,
    *,
    mode: str = "line_art",  # line_art | grayscale
    threshold: int = 128,
    levels: int = 4,  # 1 | 4 | 16 | 64
    gap_size: int = 0,  # 0..3 px morphological close
    precision: float = 75.0,  # 0..100%
    scale_x: float = 1.0,
    scale_y: float = 1.0,
    offset_x: float = 0.0,
    offset_y: float = 0.0,
    id_prefix: str = "trace",
) -> list[BezierPath]:
    """Artline 2.0 Interactive Bit-Image Autotracer.

    Deterministic pipeline:
      1. Line Art binary threshold OR Grayscale (1/4/16/64) posterization.
      2. Morphological close (`gap_size` in `0..3` px) for pit-bridging.
      3. Marching-Squares contour extraction with CW outer / CCW inner winding.
      4. Douglas-Peucker simplification controlled by `precision` (`0..100%`).
      5. Schneider cubic-Bezier chord-length fitting.
    """
    norm_mode = str(mode).strip().lower().replace(" ", "_")
    if norm_mode not in ("line_art", "grayscale"):
        raise ValueError(f"Unsupported autotrace mode {mode!r}; expected 'line_art' or 'grayscale'")
    if norm_mode == "grayscale" and int(levels) not in (1, 4, 16, 64):
        raise ValueError(f"Grayscale levels must be one of (1, 4, 16, 64); got {levels!r}")
    g_rad = max(0, min(3, int(gap_size)))
    grid = _normalize_gray_grid(raster)
    if not grid or not grid[0]:
        return []

    paths: list[BezierPath] = []
    if norm_mode == "line_art" or int(levels) == 1:
        thresh = max(1, min(255, int(threshold)))
        mask = [[1 if v < thresh else 0 for v in row] for row in grid]
        mask = _morphological_close(mask, g_rad)
        contours = _marching_squares_contours(mask)
        for idx, poly in enumerate(contours):
            bp = _fit_closed_contour_to_bezier(
                poly,
                path_id=f"{id_prefix}_{idx}",
                precision=precision,
                scale_x=scale_x,
                scale_y=scale_y,
                offset_x=offset_x,
                offset_y=offset_y,
                fill_rgba=HALBWACHS_INK_RGBA if contour_winding(poly) == "CW" else HALBWACHS_PAPER_RGBA,
                stroke_rgba=HALBWACHS_INK_RGBA,
            )
            paths.append(bp)
        return paths

    # Grayscale posterization into `levels` bands (4, 16, or 64)
    lv = int(levels)
    # Quantize each pixel to band index b in 0..lv-1 (0=darkest, lv-1=brightest paper)
    qgrid = [[min(lv - 1, int(v * lv // 256)) for v in row] for row in grid]
    for band in range(lv - 1):  # Skip brightest paper band (lv - 1)
        # Cumulative dark-up-to-band mask gives clean layered posterization
        mask = [[1 if qb <= band else 0 for qb in row] for row in qgrid]
        mask = _morphological_close(mask, g_rad)
        contours = _marching_squares_contours(mask)
        if not contours:
            continue
        gray_val = max(0.0, min(1.0, (band / max(1, lv - 1)) * 0.88))
        band_rgba = (gray_val, gray_val, gray_val, 1.0)
        for idx, poly in enumerate(contours):
            bp = _fit_closed_contour_to_bezier(
                poly,
                path_id=f"{id_prefix}_b{band}_{idx}",
                precision=precision,
                scale_x=scale_x,
                scale_y=scale_y,
                offset_x=offset_x,
                offset_y=offset_y,
                fill_rgba=band_rgba if contour_winding(poly) == "CW" else HALBWACHS_PAPER_RGBA,
                stroke_rgba=None,
            )
            paths.append(bp)
    return paths


def autotrace_scan_buffer(
    scan_buf: Any,
    *,
    mode: str = "line_art",
    threshold: int = 128,
    levels: int = 4,
    gap_size: int = 0,
    precision: float = 75.0,
    scale_x: float = 1.0,
    scale_y: float = 1.0,
    offset_x: float = 0.0,
    offset_y: float = 0.0,
    scene: ArtlineScene | None = None,
    attach_underlay: bool = True,
    id_prefix: str = "scan_trace",
) -> list[BezierPath]:
    """Autotrace a `gem_scan_studio.ScanBuffer` (or grayscale grid) directly into BezierPaths.

    When `scene` is supplied, appends traced paths and optionally records
    `scene.raster_underlay` provenance metadata for interactive trace alignment.
    """
    traced = autotrace_raster_to_beziers(
        scan_buf,
        mode=mode,
        threshold=threshold,
        levels=levels,
        gap_size=gap_size,
        precision=precision,
        scale_x=scale_x,
        scale_y=scale_y,
        offset_x=offset_x,
        offset_y=offset_y,
        id_prefix=id_prefix,
    )
    if scene is not None:
        scene.paths.extend(traced)
        if attach_underlay:
            if hasattr(scan_buf, "width") and hasattr(scan_buf, "height") and hasattr(scan_buf, "pixels"):
                raw_px = bytes(scan_buf.pixels)
                underlay: dict[str, Any] = {
                    "width": int(scan_buf.width),
                    "height": int(scan_buf.height),
                    "mode": str(mode),
                    "threshold": int(threshold),
                    "levels": int(levels),
                    "gap_size": int(gap_size),
                    "precision": float(precision),
                    "offset_x": float(offset_x),
                    "offset_y": float(offset_y),
                    "scale_x": float(scale_x),
                    "scale_y": float(scale_y),
                    "traced_paths": len(traced),
                    "source_sha384": _sha384_bytes(raw_px),
                }
                if hasattr(scan_buf, "to_png") and len(raw_px) <= 262144:
                    underlay["png_b64"] = base64.b64encode(scan_buf.to_png()).decode("ascii")
            else:
                grid = _normalize_gray_grid(scan_buf)
                h = len(grid)
                w = len(grid[0]) if h else 0
                raw_bytes = bytes(v for row in grid for v in row)
                underlay = {
                    "width": w,
                    "height": h,
                    "mode": str(mode),
                    "threshold": int(threshold),
                    "levels": int(levels),
                    "gap_size": int(gap_size),
                    "precision": float(precision),
                    "traced_paths": len(traced),
                    "source_sha384": _sha384_bytes(raw_bytes),
                }
            scene.raster_underlay = underlay
    return traced


# ---------------------------------------------------------------------------
# Artline 2.0 Combine Algebra: Blend, Path-Text, Plane Tool & Rolling Pin Skew
# ---------------------------------------------------------------------------


def _path_to_cubics(
    bp: BezierPath,
) -> list[tuple[tuple[float, float], tuple[float, float], tuple[float, float], tuple[float, float]]]:
    """Promote all L/Q/C segments of a BezierPath into uniform cubic tuples."""
    cubics: list[tuple[tuple[float, float], tuple[float, float], tuple[float, float], tuple[float, float]]] = []
    start_pt = (0.0, 0.0)
    cur = (0.0, 0.0)
    has_move = False
    for cmd, coords in bp.segments:
        c = cmd.upper()
        if c == "M" and len(coords) >= 2:
            cur = (float(coords[0]), float(coords[1]))
            start_pt = cur
            has_move = True
        elif c == "L" and len(coords) >= 2:
            nxt = (float(coords[0]), float(coords[1]))
            c1 = (cur[0] + (nxt[0] - cur[0]) / 3.0, cur[1] + (nxt[1] - cur[1]) / 3.0)
            c2 = (cur[0] + 2.0 * (nxt[0] - cur[0]) / 3.0, cur[1] + 2.0 * (nxt[1] - cur[1]) / 3.0)
            cubics.append((cur, c1, c2, nxt))
            cur = nxt
        elif c == "Q" and len(coords) >= 4:
            q = (float(coords[0]), float(coords[1]))
            nxt = (float(coords[2]), float(coords[3]))
            c1 = (cur[0] + (2.0 / 3.0) * (q[0] - cur[0]), cur[1] + (2.0 / 3.0) * (q[1] - cur[1]))
            c2 = (nxt[0] + (2.0 / 3.0) * (q[0] - nxt[0]), nxt[1] + (2.0 / 3.0) * (q[1] - nxt[1]))
            cubics.append((cur, c1, c2, nxt))
            cur = nxt
        elif c == "C" and len(coords) >= 6:
            c1 = (float(coords[0]), float(coords[1]))
            c2 = (float(coords[2]), float(coords[3]))
            nxt = (float(coords[4]), float(coords[5]))
            cubics.append((cur, c1, c2, nxt))
            cur = nxt
        elif c == "Z" and has_move:
            if math.hypot(cur[0] - start_pt[0], cur[1] - start_pt[1]) > 1e-6:
                c1 = (cur[0] + (start_pt[0] - cur[0]) / 3.0, cur[1] + (start_pt[1] - cur[1]) / 3.0)
                c2 = (cur[0] + 2.0 * (start_pt[0] - cur[0]) / 3.0, cur[1] + 2.0 * (start_pt[1] - cur[1]) / 3.0)
                cubics.append((cur, c1, c2, start_pt))
                cur = start_pt
    if bp.closed and has_move and cubics and math.hypot(cur[0] - start_pt[0], cur[1] - start_pt[1]) > 1e-6:
        c1 = (cur[0] + (start_pt[0] - cur[0]) / 3.0, cur[1] + (start_pt[1] - cur[1]) / 3.0)
        c2 = (cur[0] + 2.0 * (start_pt[0] - cur[0]) / 3.0, cur[1] + 2.0 * (start_pt[1] - cur[1]) / 3.0)
        cubics.append((cur, c1, c2, start_pt))
    return cubics


def _subdivide_cubic(
    q: tuple[tuple[float, float], tuple[float, float], tuple[float, float], tuple[float, float]],
    t: float = 0.5,
) -> tuple[
    tuple[tuple[float, float], tuple[float, float], tuple[float, float], tuple[float, float]],
    tuple[tuple[float, float], tuple[float, float], tuple[float, float], tuple[float, float]],
]:
    """Exact de Casteljau subdivision of cubic Bezier at parameter `t`."""
    p0, p1, p2, p3 = q

    def _lerp(a: tuple[float, float], b: tuple[float, float]) -> tuple[float, float]:
        return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)

    p01 = _lerp(p0, p1)
    p12 = _lerp(p1, p2)
    p23 = _lerp(p2, p3)
    p012 = _lerp(p01, p12)
    p123 = _lerp(p12, p23)
    p0123 = _lerp(p012, p123)
    return ((p0, p01, p012, p0123), (p0123, p123, p23, p3))


def _cubic_approx_len(
    q: tuple[tuple[float, float], tuple[float, float], tuple[float, float], tuple[float, float]]
) -> float:
    p0, p1, p2, p3 = q
    chord = math.hypot(p3[0] - p0[0], p3[1] - p0[1])
    ctrl = (
        math.hypot(p1[0] - p0[0], p1[1] - p0[1])
        + math.hypot(p2[0] - p1[0], p2[1] - p1[1])
        + math.hypot(p3[0] - p2[0], p3[1] - p2[1])
    )
    return 0.5 * (chord + ctrl)


def _cubics_to_bezier_path(
    cubics: Sequence[tuple[tuple[float, float], tuple[float, float], tuple[float, float], tuple[float, float]]],
    *,
    path_id: str,
    closed: bool,
    stroke_rgba: tuple[float, float, float, float] | None,
    fill_rgba: tuple[float, float, float, float] | None,
    stroke_width: float,
    dash_pattern: list[float] | None = None,
    spot_channel: str = "",
    label: str = "",
) -> BezierPath:
    segs: list[tuple[str, tuple[float, ...]]] = []
    if cubics:
        segs.append(("M", (cubics[0][0][0], cubics[0][0][1])))
        for _p0, c1, c2, p3 in cubics:
            segs.append(("C", (c1[0], c1[1], c2[0], c2[1], p3[0], p3[1])))
        if closed:
            segs.append(("Z", ()))
    return BezierPath(
        path_id=path_id,
        segments=segs,
        closed=closed,
        stroke_rgba=stroke_rgba,
        fill_rgba=fill_rgba,
        stroke_width=stroke_width,
        dash_pattern=list(dash_pattern or []),
        spot_channel=spot_channel,
        label=label,
    )


def _lerp_rgba(
    c0: tuple[float, float, float, float] | None,
    c1: tuple[float, float, float, float] | None,
    t: float,
) -> tuple[float, float, float, float] | None:
    if c0 is None and c1 is None:
        return None
    if c0 is None:
        assert c1 is not None
        return (c1[0], c1[1], c1[2], c1[3] * t)
    if c1 is None:
        return (c0[0], c0[1], c0[2], c0[3] * (1.0 - t))
    return (
        c0[0] + (c1[0] - c0[0]) * t,
        c0[1] + (c1[1] - c0[1]) * t,
        c0[2] + (c1[2] - c0[2]) * t,
        c0[3] + (c1[3] - c0[3]) * t,
    )


def blend_paths(
    p0: BezierPath,
    p1: BezierPath,
    steps: int,
    *,
    reverse: bool = False,
) -> list[BezierPath]:
    """Artline 2.0 Combine -> Blend: 1..99 intermediate shape+RGBA morph paths.

    Automatically equalizes cubic segment counts via de Casteljau subdivision
    and supports `reverse=True` anti-corkscrew direction reversal on `p1`.
    """
    n_steps = int(steps)
    if n_steps < 1 or n_steps > 99:
        raise ValueError(f"blend_paths steps must be in 1..99; got {steps!r}")
    c0 = _path_to_cubics(p0)
    c1 = _path_to_cubics(p1)
    if not c0 or not c1:
        raise ValueError("Both source paths must contain at least one drawable segment")

    if reverse:
        c1 = [(q[3], q[2], q[1], q[0]) for q in reversed(c1)]

    # Equalize segment counts by subdividing the longest segment in the shorter path
    while len(c0) < len(c1):
        idx = max(range(len(c0)), key=lambda i: _cubic_approx_len(c0[i]))
        left, right = _subdivide_cubic(c0[idx], 0.5)
        c0[idx : idx + 1] = [left, right]
    while len(c1) < len(c0):
        idx = max(range(len(c1)), key=lambda i: _cubic_approx_len(c1[i]))
        left, right = _subdivide_cubic(c1[idx], 0.5)
        c1[idx : idx + 1] = [left, right]

    closed = bool(p0.closed and p1.closed)
    out: list[BezierPath] = []
    for k in range(1, n_steps + 1):
        t = k / float(n_steps + 1)
        interp_cubs: list[tuple[tuple[float, float], tuple[float, float], tuple[float, float], tuple[float, float]]] = []
        for q0, q1 in zip(c0, c1):
            pts_k = tuple(
                (
                    q0[j][0] + (q1[j][0] - q0[j][0]) * t,
                    q0[j][1] + (q1[j][1] - q0[j][1]) * t,
                )
                for j in range(4)
            )
            interp_cubs.append((pts_k[0], pts_k[1], pts_k[2], pts_k[3]))
        out.append(
            _cubics_to_bezier_path(
                interp_cubs,
                path_id=f"blend_{p0.path_id}_{p1.path_id}_{k:02d}",
                closed=closed,
                stroke_rgba=_lerp_rgba(p0.stroke_rgba, p1.stroke_rgba, t),
                fill_rgba=_lerp_rgba(p0.fill_rgba, p1.fill_rgba, t),
                stroke_width=p0.stroke_width + (p1.stroke_width - p0.stroke_width) * t,
                label=f"blend_step_{k}",
            )
        )
    return out


def _build_arc_length_lut(
    bp: BezierPath, samples_per_seg: int = 64
) -> list[tuple[float, float, float, float]]:
    """Build cumulative arc-length LUT [(s, x, y, tangent_rad), ...] for any BezierPath."""
    cubics = _path_to_cubics(bp)
    if not cubics:
        return [(0.0, 0.0, 0.0, 0.0)]
    lut: list[tuple[float, float, float, float]] = []
    cum_s = 0.0
    prev_pt: tuple[float, float] | None = None
    for q in cubics:
        for i in range(samples_per_seg + 1):
            if i == 0 and prev_pt is not None:
                continue
            t = i / float(samples_per_seg)
            pt = _eval_cubic_pt(q, t)
            d1 = _eval_cubic_d1(q, t)
            if math.hypot(d1[0], d1[1]) < 1e-9:
                d1 = _v_sub(q[3], q[0])
            ang = math.atan2(d1[1], d1[0])
            if prev_pt is not None:
                cum_s += math.hypot(pt[0] - prev_pt[0], pt[1] - prev_pt[1])
            lut.append((cum_s, pt[0], pt[1], ang))
            prev_pt = pt
    return lut


def _sample_lut_at_s(
    lut: Sequence[tuple[float, float, float, float]], s: float
) -> tuple[float, float, float]:
    """Interpolate (x, y, tangent_rad) at exact arc distance `s`."""
    if not lut:
        return (0.0, 0.0, 0.0)
    if s <= lut[0][0]:
        return (lut[0][1], lut[0][2], lut[0][3])
    if s >= lut[-1][0]:
        return (lut[-1][1], lut[-1][2], lut[-1][3])
    lo, hi = 0, len(lut) - 1
    while lo + 1 < hi:
        mid = (lo + hi) // 2
        if lut[mid][0] <= s:
            lo = mid
        else:
            hi = mid
    s0, x0, y0, a0 = lut[lo]
    s1, x1, y1, a1 = lut[hi]
    f = (s - s0) / max(1e-9, s1 - s0)
    # Shortest-angle interpolation
    da = (a1 - a0 + math.pi) % (2.0 * math.pi) - math.pi
    return (x0 + (x1 - x0) * f, y0 + (y1 - y0) * f, a0 + da * f)


def attach_text_to_path(
    text: str,
    bezier_path: BezierPath,
    *,
    fit_mode: str = "none",  # none | spacing | size
    show_path: bool = True,
    rotate_glyphs: bool = True,
    font_family: str = "serif",
    font_size: float = 16.0,
    bold: bool = False,
    color_rgba: tuple[float, float, float, float] = HALBWACHS_INK_RGBA,
    spot_channel: str = "",
) -> PathTextSpec:
    """Attach text along ANY `BezierPath` using true arc-length parameterization."""
    if fit_mode not in ("none", "spacing", "size"):
        raise ValueError(f"Invalid fit_mode {fit_mode!r}; expected 'none', 'spacing', or 'size'")
    lut = _build_arc_length_lut(bezier_path, samples_per_seg=64)
    total_len = lut[-1][0] if lut else 0.0
    n = len(text)
    base_fs = max(4.0, min(144.0, float(font_size)))
    eff_fs = base_fs
    eff_spacing = 0.0
    base_adv = base_fs * 0.62

    if n > 0 and total_len > 1e-6:
        if fit_mode == "size":
            natural_w = max(1e-6, n * base_adv)
            eff_fs = max(4.0, min(144.0, base_fs * (total_len / natural_w)))
            step = eff_fs * 0.62
        elif fit_mode == "spacing":
            step = (total_len - base_adv) / max(1, n - 1) if n > 1 else 0.0
            step = max(base_adv * 0.25, step)
            eff_spacing = step - base_adv
        else:
            step = base_adv
    else:
        step = base_adv

    glyphs: list[dict[str, float | str]] = []
    for i, ch in enumerate(text):
        s_pos = (i * step + 0.5 * (eff_fs * 0.62)) if fit_mode != "spacing" else (
            (i / float(max(1, n - 1))) * total_len if n > 1 else total_len * 0.5
        )
        s_clamped = max(0.0, min(total_len, s_pos))
        gx, gy, tang = _sample_lut_at_s(lut, s_clamped)
        glyphs.append(
            {
                "char": ch,
                "s": s_clamped,
                "x": gx,
                "y": gy,
                "rot_rad": tang if rotate_glyphs else 0.0,
            }
        )

    return PathTextSpec(
        text=text,
        bezier_path=bezier_path,
        fit_mode=fit_mode,
        show_path=bool(show_path),
        rotate_glyphs=bool(rotate_glyphs),
        font_family=font_family,
        font_size=base_fs,
        bold=bool(bold),
        color_rgba=_norm_rgba(color_rgba, HALBWACHS_INK_RGBA),
        spot_channel=spot_channel,
        path_length=total_len,
        effective_font_size=eff_fs,
        effective_spacing=eff_spacing,
        glyph_transforms=glyphs,
    )


def edit_bezier_node(
    path: BezierPath,
    action: str,
    node_index: int = 0,
    *,
    point: tuple[float, float] | None = None,
    handle_in: tuple[float, float] | None = None,
    handle_out: tuple[float, float] | None = None,
    t: float = 0.5,
    other_path: BezierPath | None = None,
) -> BezierPath | tuple[BezierPath, BezierPath]:
    """Artline 2.0 Plane Tool Bezier node & segment editor.

    Supported `action` values:
      - `add`: subdivide segment `node_index` at parameter `t` (exact de Casteljau for C).
      - `delete`: remove anchor `node_index` and reconnect neighboring segments.
      - `split`: split path at anchor `node_index` into `(left_path, right_path)`.
      - `join`: join `path` with `other_path` (or close `path` if `other_path` is None).
      - `tangent_symmetric` / `tangent-symmetric`: enforce collinear equal-length handles.
      - `broken`: independently position incoming/outgoing handles (cusp corner).
      - `to_line` / `to-line`: convert curve segment `node_index` to a straight `L` segment.
      - `to_curve` / `to-curve`: promote line segment `node_index` to a cubic `C` segment.
    """
    act = str(action).strip().lower().replace("-", "_")
    # Normalize segments (strip trailing Z for editing, re-apply closed flag after)
    raw_segs: list[tuple[str, tuple[float, ...]]] = [
        (cmd.upper(), tuple(float(v) for v in coords))
        for cmd, coords in path.segments
        if cmd.upper() != "Z"
    ]
    if not raw_segs:
        raise ValueError("Cannot edit empty BezierPath")

    def _clone_with(segs: list[tuple[str, tuple[float, ...]]], closed: bool, suffix: str = "") -> BezierPath:
        final = list(segs)
        if closed and (not final or final[-1][0] != "Z"):
            final.append(("Z", ()))
        return BezierPath(
            path_id=f"{path.path_id}{suffix}",
            segments=final,
            closed=closed,
            stroke_rgba=path.stroke_rgba,
            fill_rgba=path.fill_rgba,
            stroke_width=path.stroke_width,
            dash_pattern=list(path.dash_pattern),
            spot_channel=path.spot_channel,
            label=path.label,
            fountain_fill=path.fountain_fill,
        )

    def _anchor_of(idx: int) -> tuple[float, float]:
        cmd, coords = raw_segs[idx]
        if cmd in ("M", "L"):
            return (coords[0], coords[1])
        if cmd == "Q":
            return (coords[2], coords[3])
        if cmd == "C":
            return (coords[4], coords[5])
        return (0.0, 0.0)

    if act == "add":
        seg_idx = max(1, min(len(raw_segs) - 1, int(node_index) + 1 if node_index == 0 and len(raw_segs) > 1 else int(node_index)))
        prev_pt = _anchor_of(seg_idx - 1)
        cmd, coords = raw_segs[seg_idx]
        tt = max(0.05, min(0.95, float(t)))
        if cmd == "C":
            q = (prev_pt, (coords[0], coords[1]), (coords[2], coords[3]), (coords[4], coords[5]))
            q1, q2 = _subdivide_cubic(q, tt)
            repl = [
                ("C", (q1[1][0], q1[1][1], q1[2][0], q1[2][1], q1[3][0], q1[3][1])),
                ("C", (q2[1][0], q2[1][1], q2[2][0], q2[2][1], q2[3][0], q2[3][1])),
            ]
        elif cmd == "L":
            end_pt = (coords[0], coords[1])
            mid = point if point is not None else (prev_pt[0] + (end_pt[0] - prev_pt[0]) * tt, prev_pt[1] + (end_pt[1] - prev_pt[1]) * tt)
            repl = [("L", (float(mid[0]), float(mid[1]))), ("L", end_pt)]
        elif cmd == "Q":
            qpt = (coords[0], coords[1])
            end_pt = (coords[2], coords[3])
            c1 = (prev_pt[0] + (2.0 / 3.0) * (qpt[0] - prev_pt[0]), prev_pt[1] + (2.0 / 3.0) * (qpt[1] - prev_pt[1]))
            c2 = (end_pt[0] + (2.0 / 3.0) * (qpt[0] - end_pt[0]), end_pt[1] + (2.0 / 3.0) * (qpt[1] - end_pt[1]))
            q1, q2 = _subdivide_cubic((prev_pt, c1, c2, end_pt), tt)
            repl = [
                ("C", (q1[1][0], q1[1][1], q1[2][0], q1[2][1], q1[3][0], q1[3][1])),
                ("C", (q2[1][0], q2[1][1], q2[2][0], q2[2][1], q2[3][0], q2[3][1])),
            ]
        else:
            repl = [raw_segs[seg_idx]]
        raw_segs[seg_idx : seg_idx + 1] = repl
        return _clone_with(raw_segs, path.closed)

    if act == "delete":
        if len(raw_segs) <= 2:
            raise ValueError("Cannot delete anchor from path with <= 2 anchors")
        idx = max(0, min(len(raw_segs) - 1, int(node_index)))
        if idx == 0:
            nxt_pt = _anchor_of(1)
            raw_segs = [("M", nxt_pt)] + raw_segs[2:]
        else:
            raw_segs.pop(idx)
        return _clone_with(raw_segs, path.closed)

    if act == "split":
        idx = max(1, min(len(raw_segs) - 1, int(node_index)))
        split_pt = _anchor_of(idx)
        left_segs = raw_segs[: idx + 1]
        right_segs = [("M", split_pt)] + raw_segs[idx + 1 :]
        return (_clone_with(left_segs, False, "_a"), _clone_with(right_segs, False, "_b"))

    if act == "join":
        if other_path is None:
            return _clone_with(raw_segs, True)
        other_raw = [
            (cmd.upper(), tuple(float(v) for v in coords))
            for cmd, coords in other_path.segments
            if cmd.upper() != "Z"
        ]
        if not other_raw:
            return _clone_with(raw_segs, path.closed)
        o_start = (other_raw[0][1][0], other_raw[0][1][1]) if other_raw[0][0] == "M" else _anchor_of(len(raw_segs) - 1)
        p_end = _anchor_of(len(raw_segs) - 1)
        joined = list(raw_segs)
        if math.hypot(o_start[0] - p_end[0], o_start[1] - p_end[1]) > 1e-4:
            joined.append(("L", o_start))
        joined.extend(other_raw[1:] if other_raw[0][0] == "M" else other_raw)
        return _clone_with(joined, False)

    if act in ("to_line", "to_curve"):
        seg_idx = max(1, min(len(raw_segs) - 1, int(node_index) if node_index >= 1 else 1))
        prev_pt = _anchor_of(seg_idx - 1)
        end_pt = _anchor_of(seg_idx)
        if act == "to_line":
            raw_segs[seg_idx] = ("L", end_pt)
        else:
            c1 = (prev_pt[0] + (end_pt[0] - prev_pt[0]) / 3.0, prev_pt[1] + (end_pt[1] - prev_pt[1]) / 3.0)
            c2 = (prev_pt[0] + 2.0 * (end_pt[0] - prev_pt[0]) / 3.0, prev_pt[1] + 2.0 * (end_pt[1] - prev_pt[1]) / 3.0)
            raw_segs[seg_idx] = ("C", (c1[0], c1[1], c2[0], c2[1], end_pt[0], end_pt[1]))
        return _clone_with(raw_segs, path.closed)

    if act in ("tangent_symmetric", "symmetric", "broken"):
        idx = max(1, min(len(raw_segs) - 1, int(node_index)))
        # Ensure incoming segment `idx` and outgoing segment `idx + 1` (if present) are cubics
        def _ensure_cubic(si: int) -> None:
            cmd, coords = raw_segs[si]
            if cmd == "C":
                return
            p_prev = _anchor_of(si - 1)
            p_end = _anchor_of(si)
            c1 = (p_prev[0] + (p_end[0] - p_prev[0]) / 3.0, p_prev[1] + (p_end[1] - p_prev[1]) / 3.0)
            c2 = (p_prev[0] + 2.0 * (p_end[0] - p_prev[0]) / 3.0, p_prev[1] + 2.0 * (p_end[1] - p_prev[1]) / 3.0)
            raw_segs[si] = ("C", (c1[0], c1[1], c2[0], c2[1], p_end[0], p_end[1]))

        _ensure_cubic(idx)
        has_out = idx + 1 < len(raw_segs)
        if has_out:
            _ensure_cubic(idx + 1)

        anchor = point if point is not None else _anchor_of(idx)
        c_in = list(raw_segs[idx][1])
        c_in[4], c_in[5] = float(anchor[0]), float(anchor[1])
        h_in = (float(handle_in[0]), float(handle_in[1])) if handle_in is not None else (c_in[2], c_in[3])
        if has_out:
            c_out = list(raw_segs[idx + 1][1])
            h_out = (float(handle_out[0]), float(handle_out[1])) if handle_out is not None else (c_out[0], c_out[1])
        else:
            c_out = None
            h_out = (2.0 * anchor[0] - h_in[0], 2.0 * anchor[1] - h_in[1])

        if act in ("tangent_symmetric", "symmetric"):
            if handle_out is not None and handle_in is None:
                h_in = (2.0 * anchor[0] - h_out[0], 2.0 * anchor[1] - h_out[1])
            elif handle_in is not None and handle_out is None:
                h_out = (2.0 * anchor[0] - h_in[0], 2.0 * anchor[1] - h_in[1])
            else:
                # Symmetrize both around anchor along their average tangent direction
                v_out = _v_sub(h_out, anchor)
                v_in = _v_sub(anchor, h_in)
                avg_len = 0.5 * (math.hypot(*v_out) + math.hypot(*v_in))
                tang = _v_norm(_v_add(v_out, v_in))
                h_out = _v_add(anchor, _v_scale(tang, avg_len))
                h_in = _v_sub(anchor, _v_scale(tang, avg_len))

        c_in[2], c_in[3] = h_in[0], h_in[1]
        raw_segs[idx] = ("C", tuple(c_in))
        if c_out is not None:
            c_out[0], c_out[1] = h_out[0], h_out[1]
            raw_segs[idx + 1] = ("C", tuple(c_out))
        return _clone_with(raw_segs, path.closed)

    raise ValueError(
        f"Unsupported Plane Tool action {action!r}; expected one of "
        "('add', 'delete', 'split', 'join', 'tangent_symmetric', 'broken', 'to_line', 'to_curve')"
    )


def rolling_pin_skew(
    path: BezierPath,
    dx_top: float = 0.0,
    dy_right: float = 0.0,
    *,
    dx_bottom: float = 0.0,
    dy_left: float = 0.0,
    top_mid_dy: float = 0.0,
    bottom_mid_dy: float = 0.0,
    left_mid_dx: float = 0.0,
    right_mid_dx: float = 0.0,
    corner_offsets: Mapping[str, tuple[float, float]] | None = None,
) -> BezierPath:
    """Artline 2.0 Rolling Pin non-affine corner/midpoint perspective envelope warp."""
    x0, y0, x1, y1 = path.bounding_box()
    w = max(1e-6, x1 - x0)
    h = max(1e-6, y1 - y0)

    offs = dict(corner_offsets or {})
    tl_o = offs.get("tl", (0.0, 0.0))
    tr_o = offs.get("tr", (0.0, 0.0))
    br_o = offs.get("br", (0.0, 0.0))
    bl_o = offs.get("bl", (0.0, 0.0))

    tl = (x0 + float(dx_top) + float(tl_o[0]), y0 + float(dy_left) + float(tl_o[1]))
    tr = (x1 + float(dx_top) + float(tr_o[0]), y0 + float(dy_right) + float(tr_o[1]))
    br = (x1 + float(dx_bottom) + float(br_o[0]), y1 + float(dy_right) + float(br_o[1]))
    bl = (x0 + float(dx_bottom) + float(bl_o[0]), y1 + float(dy_left) + float(bl_o[1]))

    def _warp_pt(px: float, py: float) -> tuple[float, float]:
        u = (px - x0) / w
        v = (py - y0) / h
        # Bilinear corner Coons patch (non-affine whenever corners differ!)
        wx = (
            (1.0 - u) * (1.0 - v) * tl[0]
            + u * (1.0 - v) * tr[0]
            + u * v * br[0]
            + (1.0 - u) * v * bl[0]
        )
        wy = (
            (1.0 - u) * (1.0 - v) * tl[1]
            + u * (1.0 - v) * tr[1]
            + u * v * br[1]
            + (1.0 - u) * v * bl[1]
        )
        # Quadratic midpoint bowing on the 4 envelope edges
        wx += 4.0 * v * (1.0 - v) * ((1.0 - u) * float(left_mid_dx) + u * float(right_mid_dx))
        wy += 4.0 * u * (1.0 - u) * ((1.0 - v) * float(top_mid_dy) + v * float(bottom_mid_dy))
        return (wx, wy)

    new_segs: list[tuple[str, tuple[float, ...]]] = []
    for cmd, coords in path.segments:
        c = cmd.upper()
        if c == "Z":
            new_segs.append(("Z", ()))
        else:
            warped: list[float] = []
            for i in range(0, len(coords) - 1, 2):
                nx, ny = _warp_pt(float(coords[i]), float(coords[i + 1]))
                warped.extend((nx, ny))
            new_segs.append((c, tuple(warped)))

    return BezierPath(
        path_id=path.path_id,
        segments=new_segs,
        closed=path.closed,
        stroke_rgba=path.stroke_rgba,
        fill_rgba=path.fill_rgba,
        stroke_width=path.stroke_width,
        dash_pattern=list(path.dash_pattern),
        spot_channel=path.spot_channel,
        label=path.label,
        fountain_fill=path.fountain_fill,
    )


# ---------------------------------------------------------------------------
# Artline 2.0 `.TLS` Container Macros & 1-Bit 16x16 Icon Editor
# ---------------------------------------------------------------------------

MAX_TLS_TOOLS: int = 63


@dataclass
class PixelIcon16:
    """1-bit 16x16 Artline 2.0 toolbox icon editor with hex and SVG serializers."""

    rows: list[int] = field(default_factory=lambda: [0] * 16)

    def __post_init__(self) -> None:
        if len(self.rows) != 16:
            raise ValueError(f"PixelIcon16 requires exactly 16 rows; got {len(self.rows)}")
        self.rows = [int(r) & 0xFFFF for r in self.rows]

    def get_pixel(self, x: int, y: int) -> bool:
        if not (0 <= x < 16 and 0 <= y < 16):
            raise IndexError(f"PixelIcon16 coordinate ({x}, {y}) out of range 0..15")
        return bool((self.rows[y] >> (15 - x)) & 1)

    def set_pixel(self, x: int, y: int, on: bool = True) -> None:
        if not (0 <= x < 16 and 0 <= y < 16):
            raise IndexError(f"PixelIcon16 coordinate ({x}, {y}) out of range 0..15")
        bit = 1 << (15 - x)
        if on:
            self.rows[y] |= bit
        else:
            self.rows[y] &= (~bit & 0xFFFF)

    def to_hex(self) -> str:
        """Serialize 16x16 1-bit grid to 64-char big-endian hex string (32 bytes)."""
        return "".join(f"{r:04X}" for r in self.rows)

    @classmethod
    def from_hex(cls, hex_str: str) -> PixelIcon16:
        clean = re.sub(r"[^0-9A-Fa-f]", "", str(hex_str))
        if len(clean) != 64:
            raise ValueError(f"PixelIcon16 hex must contain 64 hex chars (32 bytes); got {len(clean)}")
        return cls(rows=[int(clean[i : i + 4], 16) for i in range(0, 64, 4)])

    def to_svg(self, *, pixel_size: int = 2, fg: str = "#111111", bg: str = "none") -> str:
        sz = max(1, int(pixel_size))
        dim = 16 * sz
        lines = [
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{dim}" height="{dim}" viewBox="0 0 {dim} {dim}">',
        ]
        if bg != "none":
            lines.append(f'  <rect x="0" y="0" width="{dim}" height="{dim}" fill="{xml_escape(bg)}"/>')
        for y in range(16):
            row_val = self.rows[y]
            for x in range(16):
                if (row_val >> (15 - x)) & 1:
                    lines.append(
                        f'  <rect x="{x * sz}" y="{y * sz}" width="{sz}" height="{sz}" fill="{xml_escape(fg)}"/>'
                    )
        lines.append("</svg>")
        return "\n".join(lines)

    def to_dict(self) -> dict[str, Any]:
        return {"hex": self.to_hex()}

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> PixelIcon16:
        if "hex" in data:
            return cls.from_hex(str(data["hex"]))
        return cls(rows=list(data.get("rows", [0] * 16)))


@dataclass
class ContainerMacroTool:
    """Composable sequential action pipeline macro tool stored inside `.TLS`."""

    tool_id: str
    name: str
    icon: PixelIcon16 = field(default_factory=PixelIcon16)
    steps: list[dict[str, Any]] = field(default_factory=list)
    description: str = ""

    def run(self, target: BezierPath | ArtlineScene) -> BezierPath | ArtlineScene:
        """Execute all macro action steps sequentially on a BezierPath or ArtlineScene."""
        if isinstance(target, ArtlineScene):
            for idx, bp in enumerate(target.paths):
                target.paths[idx] = self._apply_to_path(bp)
            return target
        return self._apply_to_path(target)

    def _apply_to_path(self, bp: BezierPath) -> BezierPath:
        cur = BezierPath.from_dict(bp.to_dict())
        for step in self.steps:
            op = str(step.get("op", "")).strip().lower()
            if op == "translate":
                dx = float(step.get("dx", 0.0))
                dy = float(step.get("dy", 0.0))
                cur.segments = [
                    (
                        cmd,
                        tuple(
                            (coords[i] + dx) if (i % 2 == 0) else (coords[i] + dy)
                            for i in range(len(coords))
                        ),
                    )
                    for cmd, coords in cur.segments
                ]
            elif op == "scale":
                sx = float(step.get("sx", 1.0))
                sy = float(step.get("sy", sx))
                x0, y0, x1, y1 = cur.bounding_box()
                cx, cy = (x0 + x1) * 0.5, (y0 + y1) * 0.5
                cur.segments = [
                    (
                        cmd,
                        tuple(
                            (cx + (coords[i] - cx) * sx) if (i % 2 == 0) else (cy + (coords[i] - cy) * sy)
                            for i in range(len(coords))
                        ),
                    )
                    for cmd, coords in cur.segments
                ]
            elif op == "rotate":
                ang = math.radians(float(step.get("deg", 0.0)))
                ca, sa = math.cos(ang), math.sin(ang)
                x0, y0, x1, y1 = cur.bounding_box()
                cx, cy = (x0 + x1) * 0.5, (y0 + y1) * 0.5
                new_segs: list[tuple[str, tuple[float, ...]]] = []
                for cmd, coords in cur.segments:
                    if cmd.upper() == "Z":
                        new_segs.append(("Z", ()))
                    else:
                        pts: list[float] = []
                        for i in range(0, len(coords) - 1, 2):
                            rx = coords[i] - cx
                            ry = coords[i + 1] - cy
                            pts.extend((cx + rx * ca - ry * sa, cy + rx * sa + ry * ca))
                        new_segs.append((cmd, tuple(pts)))
                cur.segments = new_segs
            elif op == "set_stroke":
                if "rgba" in step:
                    cur.stroke_rgba = _norm_rgba(step["rgba"], HALBWACHS_INK_RGBA) if step["rgba"] is not None else None
                if "width" in step:
                    cur.stroke_width = max(0.1, float(step["width"]))
            elif op == "set_fill":
                cur.fill_rgba = _norm_rgba(step.get("rgba"), HALBWACHS_INK_RGBA) if step.get("rgba") is not None else None
            elif op == "set_dash":
                cur.dash_pattern = [float(v) for v in step.get("pattern", [])]
            elif op == "skew":
                cur = rolling_pin_skew(
                    cur,
                    dx_top=float(step.get("dx_top", 0.0)),
                    dy_right=float(step.get("dy_right", 0.0)),
                    dx_bottom=float(step.get("dx_bottom", 0.0)),
                    dy_left=float(step.get("dy_left", 0.0)),
                )
            elif op in ("to_curve", "to_line", "add", "tangent_symmetric"):
                res = edit_bezier_node(cur, op, int(step.get("node_index", 1)))
                if isinstance(res, BezierPath):
                    cur = res
            else:
                raise ValueError(f"Unsupported ContainerMacroTool op {op!r}")
        return cur

    def to_dict(self) -> dict[str, Any]:
        return {
            "tool_id": self.tool_id,
            "name": self.name,
            "icon": self.icon.to_dict(),
            "steps": [dict(s) for s in self.steps],
            "description": self.description,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> ContainerMacroTool:
        icon_raw = data.get("icon")
        return cls(
            tool_id=str(data.get("tool_id", "macro_0")),
            name=str(data.get("name", "Macro Tool")),
            icon=PixelIcon16.from_dict(icon_raw) if isinstance(icon_raw, Mapping) else PixelIcon16(),
            steps=[dict(s) for s in data.get("steps", []) if isinstance(s, Mapping)],
            description=str(data.get("description", "")),
        )


@dataclass
class GemToolboxSpec:
    """Artline 2.0 `.TLS` custom toolbox holding up to 63 ContainerMacroTools."""

    name: str = "GEM Artline Toolbox"
    tools: list[ContainerMacroTool] = field(default_factory=list)

    def __post_init__(self) -> None:
        if len(self.tools) > MAX_TLS_TOOLS:
            raise ValueError(f"GemToolboxSpec (.TLS) supports at most {MAX_TLS_TOOLS} tools; got {len(self.tools)}")

    def add_tool(self, tool: ContainerMacroTool) -> ContainerMacroTool:
        if len(self.tools) >= MAX_TLS_TOOLS:
            raise ValueError(f"GemToolboxSpec (.TLS) limit of {MAX_TLS_TOOLS} tools reached")
        self.tools.append(tool)
        return tool

    def get_tool(self, tool_id: str) -> ContainerMacroTool:
        for t in self.tools:
            if t.tool_id == tool_id:
                return t
        raise KeyError(f"Tool {tool_id!r} not found in toolbox {self.name!r}")

    def remove_tool(self, tool_id: str) -> bool:
        before = len(self.tools)
        self.tools = [t for t in self.tools if t.tool_id != tool_id]
        return len(self.tools) < before

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema": "gem.artline.tls.v1",
            "name": self.name,
            "max_tools": MAX_TLS_TOOLS,
            "tools": [t.to_dict() for t in self.tools],
            "constitutional_flags": dict(CONSTITUTIONAL_FLAGS),
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> GemToolboxSpec:
        return cls(
            name=str(data.get("name", "GEM Artline Toolbox")),
            tools=[ContainerMacroTool.from_dict(t) for t in data.get("tools", []) if isinstance(t, Mapping)],
        )

    def save_tls(self, path: str | Path) -> dict[str, Any]:
        out = Path(path)
        out.parent.mkdir(parents=True, exist_ok=True)
        payload = self.to_dict()
        payload["saved_utc"] = _utc_now_iso()
        raw = (json.dumps(payload, indent=2, sort_keys=True) + "\n").encode("utf-8")
        out.write_bytes(raw)
        return {
            "path": str(out),
            "format": "tls",
            "tool_count": len(self.tools),
            "bytes": len(raw),
            "sha384": _sha384_bytes(raw),
            "constitutional_flags": dict(CONSTITUTIONAL_FLAGS),
        }

    @classmethod
    def load_tls(cls, path: str | Path) -> GemToolboxSpec:
        return cls.from_dict(json.loads(Path(path).read_text(encoding="utf-8")))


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


def _draw_single_path_cairo(
    cr: cairo.Context,
    bp: BezierPath,
    *,
    plate: str = "composite",
    ucr: bool = False,
) -> None:
    has_fountain = bp.fountain_fill is not None
    fill_col = (
        _plate_ink_color(bp.fill_rgba, plate, bp.spot_channel, ucr=ucr)
        if (bp.fill_rgba is not None and not has_fountain)
        else None
    )
    stroke_col = (
        _plate_ink_color(bp.stroke_rgba, plate, bp.spot_channel, ucr=ucr)
        if bp.stroke_rgba is not None
        else None
    )
    if (not has_fountain) and fill_col is None and stroke_col is None:
        return
    cr.save()
    bp.draw_cairo(cr)
    if has_fountain and bp.fountain_fill is not None:
        pat = bp.fountain_fill.build_cairo_pattern(
            bp.bounding_box(), plate=plate, spot_channel=bp.spot_channel, ucr=ucr
        )
        cr.set_source(pat)
        if stroke_col is not None:
            cr.fill_preserve()
        else:
            cr.fill()
    elif fill_col is not None:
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


def _visible_path_id_set(scene: ArtlineScene) -> set[str] | None:
    """When `scene.layers` is populated, return the allowed visible path_ids."""
    if not scene.layers:
        return None
    hidden: set[str] = set()
    visible: set[str] = set()
    assigned: set[str] = set()
    for ly in scene.layers:
        for pid in ly.path_ids:
            assigned.add(pid)
            if ly.visible:
                visible.add(pid)
            else:
                hidden.add(pid)
    # Keep paths not assigned to any layer visible; respect explicit layer visibility
    allowed = {p.path_id for p in scene.paths if p.path_id not in assigned} | visible
    return allowed - (hidden - visible)


def render_artline_context(
    cr: cairo.Context,
    scene: ArtlineScene,
    *,
    plate: str = "composite",
    width: float | None = None,
    height: float | None = None,
    ucr: bool = False,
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

    allowed_ids = _visible_path_id_set(scene)

    # Render BezierPaths
    for bp in scene.paths:
        if allowed_ids is not None and bp.path_id not in allowed_ids:
            continue
        _draw_single_path_cairo(cr, bp, plate=plate, ucr=ucr)

    # Render CompoundPaths (Merge Elements, FILL_RULE_EVEN_ODD hollow cutouts)
    for cp in scene.compound_paths:
        has_fountain = cp.fountain_fill is not None
        fill_col = (
            _plate_ink_color(cp.fill_rgba, plate, cp.spot_channel, ucr=ucr)
            if (cp.fill_rgba is not None and not has_fountain)
            else None
        )
        stroke_col = (
            _plate_ink_color(cp.stroke_rgba, plate, cp.spot_channel, ucr=ucr)
            if cp.stroke_rgba is not None
            else None
        )
        if (not has_fountain) and fill_col is None and stroke_col is None:
            continue
        cr.save()
        cr.set_fill_rule(
            cairo.FILL_RULE_EVEN_ODD if cp.fill_rule == "evenodd" else cairo.FILL_RULE_WINDING
        )
        cp.draw_cairo(cr)
        if has_fountain and cp.fountain_fill is not None:
            pat = cp.fountain_fill.build_cairo_pattern(
                cp.bounding_box(), plate=plate, spot_channel=cp.spot_channel, ucr=ucr
            )
            cr.set_source(pat)
            if stroke_col is not None:
                cr.fill_preserve()
            else:
                cr.fill()
        elif fill_col is not None:
            cr.set_source_rgba(*fill_col)
            if stroke_col is not None:
                cr.fill_preserve()
            else:
                cr.fill()
        if stroke_col is not None:
            cr.set_source_rgba(*stroke_col)
            cr.set_line_width(cp.stroke_width)
            if cp.dash_pattern:
                cr.set_dash(cp.dash_pattern)
            cr.stroke()
        cr.restore()

    # Render MaskGroups (`cr.clip()` + optional mask border)
    for mg in scene.mask_groups:
        cr.save()
        mg.clip_path.draw_cairo(cr)
        cr.clip()
        for tgt in mg.targets:
            _draw_single_path_cairo(cr, tgt, plate=plate, ucr=ucr)
        cr.restore()
        if mg.draw_mask_border and mg.clip_path.stroke_rgba is not None:
            border_col = _plate_ink_color(mg.clip_path.stroke_rgba, plate, mg.clip_path.spot_channel, ucr=ucr)
            if border_col is not None:
                cr.save()
                mg.clip_path.draw_cairo(cr)
                cr.set_source_rgba(*border_col)
                cr.set_line_width(mg.clip_path.stroke_width)
                if mg.clip_path.dash_pattern:
                    cr.set_dash(mg.clip_path.dash_pattern)
                cr.stroke()
                cr.restore()

    # Render PathTextSpecs (text attached along arbitrary BezierPaths)
    for pt in scene.path_texts:
        if pt.show_path:
            _draw_single_path_cairo(cr, pt.bezier_path, plate=plate, ucr=ucr)
        col = _plate_ink_color(pt.color_rgba, plate, pt.spot_channel, ucr=ucr)
        if col is None:
            continue
        cr.save()
        face = {"sans": "Sans", "serif": "Serif", "mono": "Monospace", "monospace": "Monospace"}.get(
            pt.font_family.lower(), "Serif"
        )
        weight = cairo.FONT_WEIGHT_BOLD if pt.bold else cairo.FONT_WEIGHT_NORMAL
        cr.select_font_face(face, cairo.FONT_SLANT_NORMAL, weight)
        cr.set_font_size(pt.effective_font_size)
        cr.set_source_rgba(*col)
        for g in pt.glyph_transforms:
            cr.save()
            cr.translate(float(g["x"]), float(g["y"]))
            rot = float(g["rot_rad"])
            if abs(rot) > 1e-6:
                cr.rotate(rot)
            cr.move_to(0.0, 0.0)
            cr.show_text(str(g["char"]))
            cr.restore()
        cr.restore()

    # Render TextWarpSpecs
    for tw in scene.warps:
        col = _plate_ink_color(tw.color_rgba, plate, tw.spot_channel, ucr=ucr)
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
    ucr: bool = False,
) -> cairo.ImageSurface:
    """Render a deterministic composite or CMYK/spot separation plate ImageSurface."""
    w = max(64, int(width if width is not None else round(scene.width)))
    h = max(64, int(height if height is not None else round(scene.height)))
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, w, h)
    cr = cairo.Context(surf)
    render_artline_context(cr, scene, plate=plate, width=float(w), height=float(h), ucr=ucr)
    surf.flush()
    return surf


def render_layer_slide(
    scene: ArtlineScene,
    layer_id: str,
    *,
    plate: str = "composite",
    width: int | None = None,
    height: int | None = None,
) -> cairo.ImageSurface:
    """Render one foreground ArtlineLayer composited over its linked background layer."""
    by_id = {ly.layer_id: ly for ly in scene.layers}
    if layer_id not in by_id:
        raise KeyError(f"Layer {layer_id!r} not found in scene")
    fg = by_id[layer_id]
    active_ids: list[str] = []
    if fg.linked_bg_id and fg.linked_bg_id in by_id:
        active_ids.extend(by_id[fg.linked_bg_id].path_ids)
    active_ids.extend(fg.path_ids)
    keep = set(active_ids)
    sub_scene = ArtlineScene(
        title=f"{scene.title} [{fg.name}]",
        width=scene.width,
        height=scene.height,
        background_rgba=scene.background_rgba,
        monochrome_halbwachs=scene.monochrome_halbwachs,
        paths=[p for p in scene.paths if p.path_id in keep],
        warps=list(scene.warps) if fg.visible else [],
        mask_groups=[mg for mg in scene.mask_groups if not mg.layer_id or mg.layer_id in (fg.layer_id, fg.linked_bg_id)],
        compound_paths=list(scene.compound_paths),
        path_texts=list(scene.path_texts),
        metadata=dict(scene.metadata),
    )
    return render_separation_plate(sub_scene, plate=plate, width=width, height=height)


DEFAULT_HALFTONE_ANGLES: dict[str, float] = {
    "C": 15.0,
    "M": 75.0,
    "Y": 0.0,
    "K": 45.0,
    "spot_blue": 30.0,
    "spot_pink": 60.0,
    "composite": 45.0,
}

VALID_HALFTONE_SPOT_FUNCTIONS: tuple[str, ...] = ("dot", "line", "ellipse", "custom")

# PostScript / GEM VDI `v_ps_halftone` spot function index mapping
HALFTONE_SPOT_INDEX: dict[str, int] = {
    "dot": 0,
    "line": 1,
    "ellipse": 2,
    "custom": 3,
}

# Canonical Artline 2.0 screen angle and frequency presets
HALFTONE_SCREEN_PRESETS: dict[str, dict[str, Any]] = {
    "CMYK-150.COL": {
        "lpi": 150.0,
        "angles": {"C": 105.0, "M": 75.0, "Y": 90.0, "K": 45.0},
        "description": "Artline 2.0 CMYK-150.COL imagesetter separation preset (150 LPI)",
    },
    "NEC/OCE/QMS": {
        "lpi": 50.0,
        "angles": {"C": 42.0, "M": 85.0, "Y": 36.0, "K": 24.0},
        "description": "Artline 2.0 Color PostScript 50-LPI preset (NEC/OCE/QMS)",
    },
}

_HALFTONE_PRESET_ALIASES: dict[str, str] = {
    "cmyk-150.col": "CMYK-150.COL",
    "cmyk-150": "CMYK-150.COL",
    "cmyk_150": "CMYK-150.COL",
    "nec/oce/qms": "NEC/OCE/QMS",
    "nec_oce_qms": "NEC/OCE/QMS",
    "color_ps_50": "NEC/OCE/QMS",
    "color-ps-50": "NEC/OCE/QMS",
    "nec": "NEC/OCE/QMS",
    "oce": "NEC/OCE/QMS",
    "qms": "NEC/OCE/QMS",
}


def halftone_gray_levels(dpi: float, lpi: float) -> float:
    """Artline 2.0 p. 3-18 halftone gray-level budget: `(dpi / lpi) ** 2`.

    Examples: `300 dpi, 50 lpi -> 36.0 grays`; `300 dpi, 100 lpi -> 9.0 grays`.
    """
    d = float(dpi)
    freq = float(lpi)
    if d <= 0.0 or freq <= 0.0:
        raise ValueError(f"dpi and lpi must be positive; got dpi={dpi!r}, lpi={lpi!r}")
    return (d / freq) ** 2


def halftone_lpi_for_grays(dpi: float, grays: float) -> float:
    """Inverse Artline 2.0 p. 3-18 halftone screen frequency: `dpi / sqrt(grays)`."""
    d = float(dpi)
    g = float(grays)
    if d <= 0.0 or g <= 0.0:
        raise ValueError(f"dpi and grays must be positive; got dpi={dpi!r}, grays={grays!r}")
    return d / math.sqrt(g)


def get_halftone_preset(name: str) -> dict[str, Any]:
    """Resolve a canonical Artline 2.0 halftone screen preset by name or alias."""
    raw = str(name or "").strip()
    if raw in HALFTONE_SCREEN_PRESETS:
        spec = HALFTONE_SCREEN_PRESETS[raw]
        return {"name": raw, "lpi": float(spec["lpi"]), "angles": dict(spec["angles"]), "description": spec["description"]}
    canon = _HALFTONE_PRESET_ALIASES.get(raw.lower())
    if canon is not None:
        spec = HALFTONE_SCREEN_PRESETS[canon]
        return {"name": canon, "lpi": float(spec["lpi"]), "angles": dict(spec["angles"]), "description": spec["description"]}
    raise KeyError(
        f"Unknown halftone preset {name!r}; expected one of {tuple(HALFTONE_SCREEN_PRESETS.keys())}"
    )


def _ps_spot_proc(spot_function: str, custom_spot_proc: str | None = None) -> str:
    if spot_function == "dot":
        return "{ dup mul exch dup mul add 1 exch sub }"
    if spot_function == "line":
        return "{ pop abs 1 exch sub }"
    if spot_function == "ellipse":
        return "{ dup mul 0.6 mul exch dup mul add 1 exch sub }"
    if spot_function == "custom":
        return str(custom_spot_proc).strip() if custom_spot_proc else "{ abs exch abs add 1 exch sub }"
    raise ValueError(
        f"Invalid spot_function {spot_function!r}; expected one of {VALID_HALFTONE_SPOT_FUNCTIONS}"
    )


@dataclass
class HalftoneScreen:
    """Artline 2.0 PostScript halftone screening specification with exact gray-level budget."""

    plate: str = "K"
    lpi: float = 50.0
    screen_angle: float | None = None
    spot_function: str = "dot"  # dot (0) | line (1) | ellipse (2) | custom (3)
    dpi: float = 300.0
    ucr: bool = True
    preset_name: str = ""
    custom_spot_proc: str = "{ abs exch abs add 1 exch sub }"

    def __post_init__(self) -> None:
        if self.plate not in VALID_SEPARATION_PLATES:
            raise ValueError(f"Unknown separation plate {self.plate!r}")
        if self.spot_function not in VALID_HALFTONE_SPOT_FUNCTIONS:
            raise ValueError(
                f"Invalid spot_function {self.spot_function!r}; expected one of {VALID_HALFTONE_SPOT_FUNCTIONS}"
            )
        self.lpi = max(5.0, min(300.0, float(self.lpi)))
        self.dpi = max(36.0, float(self.dpi))
        if self.screen_angle is None:
            self.screen_angle = DEFAULT_HALFTONE_ANGLES.get(self.plate, 45.0)
        else:
            self.screen_angle = float(self.screen_angle)

    @property
    def gray_levels(self) -> float:
        return halftone_gray_levels(self.dpi, self.lpi)

    @property
    def spot_index(self) -> int:
        return HALFTONE_SPOT_INDEX[self.spot_function]

    @property
    def ps_spot_proc(self) -> str:
        return _ps_spot_proc(self.spot_function, self.custom_spot_proc)

    @classmethod
    def from_preset(
        cls,
        preset_name: str,
        plate: str = "K",
        *,
        dpi: float = 300.0,
        spot_function: str = "dot",
        ucr: bool = True,
        custom_spot_proc: str = "{ abs exch abs add 1 exch sub }",
    ) -> HalftoneScreen:
        spec = get_halftone_preset(preset_name)
        ang = spec["angles"].get(plate, DEFAULT_HALFTONE_ANGLES.get(plate, 45.0))
        return cls(
            plate=plate,
            lpi=float(spec["lpi"]),
            screen_angle=float(ang),
            spot_function=spot_function,
            dpi=dpi,
            ucr=ucr,
            preset_name=str(spec["name"]),
            custom_spot_proc=custom_spot_proc,
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "plate": self.plate,
            "lpi": self.lpi,
            "dpi": self.dpi,
            "screen_angle": float(self.screen_angle if self.screen_angle is not None else 45.0),
            "spot_function": self.spot_function,
            "spot_index": self.spot_index,
            "gray_levels": self.gray_levels,
            "ucr": self.ucr,
            "preset_name": self.preset_name,
            "ps_spot_proc": self.ps_spot_proc,
        }


def build_separation_halftone_specs(
    preset: str = "CMYK-150.COL",
    *,
    dpi: float = 300.0,
    spot_function: str = "dot",
    ucr: bool = True,
) -> dict[str, dict[str, Any]]:
    """Build all 4 CMYK HalftoneScreen separation specs (including `gray_levels`) for a preset."""
    return {
        plate: HalftoneScreen.from_preset(
            preset, plate=plate, dpi=dpi, spot_function=spot_function, ucr=ucr
        ).to_dict()
        for plate in ("C", "M", "Y", "K")
    }


def _draw_trim_marks(cr: cairo.Context, w: float, h: float, margin: float = 16.0) -> None:
    """Draw press corner trim/crop marks around the live image box."""
    cr.save()
    cr.set_source_rgb(0.067, 0.067, 0.067)
    cr.set_line_width(0.75)
    m = margin
    arm = 10.0
    # Top-left, Top-right, Bottom-left, Bottom-right
    for cx, cy, sx, sy in (
        (m, m, -1.0, -1.0),
        (w - m, m, 1.0, -1.0),
        (m, h - m, -1.0, 1.0),
        (w - m, h - m, 1.0, 1.0),
    ):
        cr.move_to(cx + sx * 2.0, cy)
        cr.line_to(cx + sx * (2.0 + arm), cy)
        cr.move_to(cx, cy + sy * 2.0)
        cr.line_to(cx, cy + sy * (2.0 + arm))
    cr.stroke()
    cr.restore()


def render_halftone_plate(
    scene: ArtlineScene,
    plate: str = "K",
    *,
    lpi: float = 45.0,
    screen_angle: float | None = None,
    spot_function: str = "dot",  # dot (0) | line (1) | ellipse (2) | custom (3)
    ucr: bool = True,
    trim_marks: bool = True,
    width: int | None = None,
    height: int | None = None,
    dpi: float = 288.0,
    preset: str | None = None,
    custom_spot_fn: Callable[[cairo.Context, float, float, float, float, float], None] | None = None,
) -> cairo.ImageSurface:
    """Procedural PostScript-style UCR halftone screening plate renderer."""
    if plate not in VALID_SEPARATION_PLATES:
        raise ValueError(f"Unknown separation plate {plate!r}")
    if spot_function not in VALID_HALFTONE_SPOT_FUNCTIONS:
        raise ValueError(
            f"Invalid spot_function {spot_function!r}; expected one of {VALID_HALFTONE_SPOT_FUNCTIONS}"
        )
    if preset is not None:
        pspec = get_halftone_preset(preset)
        freq = max(5.0, min(200.0, float(pspec["lpi"])))
        ang_deg = (
            float(pspec["angles"].get(plate, DEFAULT_HALFTONE_ANGLES.get(plate, 45.0)))
            if screen_angle is None
            else float(screen_angle)
        )
    else:
        freq = max(5.0, min(200.0, float(lpi)))
        ang_deg = DEFAULT_HALFTONE_ANGLES.get(plate, 45.0) if screen_angle is None else float(screen_angle)
    w = max(64, int(width if width is not None else round(scene.width)))
    h = max(64, int(height if height is not None else round(scene.height)))

    # 1. Render continuous-tone UCR separation plate offscreen
    src_surf = render_separation_plate(scene, plate=plate, width=w, height=h, ucr=ucr)
    src_data = bytes(src_surf.get_data())
    stride = src_surf.get_stride()

    # 2. Screen onto a fresh plate surface at rotated cell spacing
    cell = max(3.0, float(dpi) / freq)
    out_surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, w, h)
    cr = cairo.Context(out_surf)
    cr.set_source_rgb(1.0, 1.0, 1.0)
    cr.rectangle(0.0, 0.0, float(w), float(h))
    cr.fill()

    plate_ink_rgb = {
        "C": (0.0, 0.68, 0.94),
        "M": (0.90, 0.05, 0.55),
        "Y": (0.95, 0.84, 0.04),
        "K": (0.067, 0.067, 0.067),
        "spot_blue": SPOT_BLUE_RGB,
        "spot_pink": SPOT_PINK_RGB,
        "composite": (0.067, 0.067, 0.067),
    }[plate]

    rad = math.radians(ang_deg)
    ca, sa = math.cos(rad), math.sin(rad)
    cx0, cy0 = w * 0.5, h * 0.5
    diag = math.hypot(w, h) * 0.6
    n_steps = int(math.ceil(diag / cell))

    cr.set_source_rgb(*plate_ink_rgb)
    for gy in range(-n_steps, n_steps + 1):
        for gx in range(-n_steps, n_steps + 1):
            ux = gx * cell
            uy = gy * cell
            px = cx0 + ux * ca - uy * sa
            py = cy0 + ux * sa + uy * ca
            ix = int(round(px))
            iy = int(round(py))
            if not (0 <= ix < w and 0 <= iy < h):
                continue
            off = iy * stride + ix * 4
            b_ch, g_ch, r_ch, _a_ch = src_data[off : off + 4]
            # Continuous-tone darkness relative to white paper
            luma = (0.299 * r_ch + 0.587 * g_ch + 0.114 * b_ch) / 255.0
            density = max(0.0, min(1.0, 1.0 - luma))
            if density < 0.04:
                continue
            if spot_function == "dot":
                radius = min(cell * 0.56, cell * math.sqrt(density / math.pi))
                cr.arc(px, py, max(0.5, radius), 0.0, 2.0 * math.pi)
                cr.fill()
            elif spot_function == "line":
                cr.save()
                cr.translate(px, py)
                cr.rotate(rad)
                lw = max(0.5, cell * density * 0.92)
                cr.rectangle(-cell * 0.52, -lw * 0.5, cell * 1.04, lw)
                cr.fill()
                cr.restore()
            elif spot_function == "ellipse":
                radius = max(0.5, min(cell * 0.56, cell * math.sqrt(density / math.pi)))
                cr.save()
                cr.translate(px, py)
                cr.rotate(rad)
                cr.scale(1.25, 0.80)
                cr.arc(0.0, 0.0, radius, 0.0, 2.0 * math.pi)
                cr.fill()
                cr.restore()
            else:
                if custom_spot_fn is not None:
                    custom_spot_fn(cr, px, py, cell, density, rad)
                else:
                    # Default custom PostScript diamond spot (`|x| + |y|`)
                    half_d = max(0.6, min(cell * 0.65, cell * math.sqrt(density * 0.5)))
                    cr.save()
                    cr.translate(px, py)
                    cr.rotate(rad)
                    cr.move_to(0.0, -half_d)
                    cr.line_to(half_d, 0.0)
                    cr.line_to(0.0, half_d)
                    cr.line_to(-half_d, 0.0)
                    cr.close_path()
                    cr.fill()
                    cr.restore()

    grays = halftone_gray_levels(dpi, freq)
    _draw_registration_marks(cr, float(w), float(h), f"{plate} {freq:.0f}LPI@{ang_deg:.0f}D G={grays:.0f}")
    if trim_marks:
        _draw_trim_marks(cr, float(w), float(h))
    out_surf.flush()
    return out_surf


def generate_postscript_halftone(
    scene: ArtlineScene,
    plate: str = "K",
    *,
    lpi: float = 65.0,
    screen_angle: float | None = None,
    spot_function: str = "dot",
    ucr: bool = True,
    trim_marks: bool = True,
    dpi: float = 300.0,
    preset: str | None = None,
    custom_spot_proc: str | None = None,
) -> str:
    """Emit PostScript Level-2 halftone screening program (`setscreen`) with UCR & trim marks."""
    if plate not in VALID_SEPARATION_PLATES:
        raise ValueError(f"Unknown separation plate {plate!r}")
    if spot_function not in VALID_HALFTONE_SPOT_FUNCTIONS:
        raise ValueError(f"Invalid spot_function {spot_function!r}")
    if preset is not None:
        pspec = get_halftone_preset(preset)
        freq = float(pspec["lpi"])
        ang = (
            float(pspec["angles"].get(plate, DEFAULT_HALFTONE_ANGLES.get(plate, 45.0)))
            if screen_angle is None
            else float(screen_angle)
        )
    else:
        freq = float(lpi)
        ang = DEFAULT_HALFTONE_ANGLES.get(plate, 45.0) if screen_angle is None else float(screen_angle)
    spot_proc = _ps_spot_proc(spot_function, custom_spot_proc)
    spot_idx = HALFTONE_SPOT_INDEX[spot_function]
    gray_levels = halftone_gray_levels(dpi, freq)
    w, h = scene.width, scene.height
    lines = [
        "%!PS-Adobe-3.0",
        "%%Creator: GEM Artline 2.0 Halftone Screener",
        f"%%Title: {scene.title} [{plate}]",
        f"%%BoundingBox: 0 0 {int(round(w))} {int(round(h))}",
        f"% UCR={ucr} LPI={freq:.1f} DPI={float(dpi):.1f} GRAYS={gray_levels:.2f} ANGLE={ang:.1f} SPOT={spot_function} SPOT_INDEX={spot_idx}",
        f"{freq:.2f} {ang:.2f} {spot_proc} setscreen",
    ]
    if trim_marks:
        lines.append("% Trim marks")
        lines.append("0 setgray 0.5 setlinewidth")
        lines.append(f"newpath 6 16 moveto 14 16 lineto 16 6 moveto 16 14 lineto stroke")
        lines.append(f"newpath {w - 14:.1f} 16 moveto {w - 6:.1f} 16 lineto {w - 16:.1f} 6 moveto {w - 16:.1f} 14 lineto stroke")
    for bp in scene.paths:
        fill_d = _plate_ink_density(bp.fill_rgba, plate, bp.spot_channel, ucr=ucr) if bp.fill_rgba is not None else 0.0
        stroke_d = _plate_ink_density(bp.stroke_rgba, plate, bp.spot_channel, ucr=ucr) if bp.stroke_rgba is not None else 0.0
        if fill_d < 0.02 and stroke_d < 0.02:
            continue
        lines.append("newpath")
        for cmd, coords in bp.segments:
            c = cmd.upper()
            if c == "M" and len(coords) >= 2:
                lines.append(f"{coords[0]:.2f} {h - coords[1]:.2f} moveto")
            elif c == "L" and len(coords) >= 2:
                lines.append(f"{coords[0]:.2f} {h - coords[1]:.2f} lineto")
            elif c == "C" and len(coords) >= 6:
                lines.append(
                    f"{coords[0]:.2f} {h - coords[1]:.2f} {coords[2]:.2f} {h - coords[3]:.2f} "
                    f"{coords[4]:.2f} {h - coords[5]:.2f} curveto"
                )
            elif c == "Z":
                lines.append("closepath")
        if fill_d >= 0.02:
            lines.append(f"gsave {1.0 - fill_d:.3f} setgray fill grestore")
        if stroke_d >= 0.02:
            lines.append(f"{1.0 - stroke_d:.3f} setgray {bp.stroke_width:.2f} setlinewidth stroke")
    lines.extend(["showpage", "%%EOF"])
    return "\n".join(lines) + "\n"


def export_svg(scene: ArtlineScene, out_path: str | Path) -> dict[str, Any]:
    """Export an ArtlineScene to clean self-contained SVG with SHA-384 receipt."""
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    bg_hex = _rgba_to_hex(scene.background_rgba)
    defs: list[str] = []

    def _register_fountain(fid: str, ff: FountainFill) -> str:
        grad_id = f"grad_{fid}"
        if ff.kind == "radial":
            defs.append(
                f'    <radialGradient id="{xml_escape(grad_id)}" '
                f'cx="{ff.cx_frac * 100:.1f}%" cy="{ff.cy_frac * 100:.1f}%" r="{ff.radius_frac * 100:.1f}%">'
            )
            tag_end = "    </radialGradient>"
        else:
            ang = math.radians(ff.angle_deg)
            x1 = 50.0 - 50.0 * math.cos(ang)
            y1 = 50.0 - 50.0 * math.sin(ang)
            x2 = 50.0 + 50.0 * math.cos(ang)
            y2 = 50.0 + 50.0 * math.sin(ang)
            defs.append(
                f'    <linearGradient id="{xml_escape(grad_id)}" '
                f'x1="{x1:.1f}%" y1="{y1:.1f}%" x2="{x2:.1f}%" y2="{y2:.1f}%">'
            )
            tag_end = "    </linearGradient>"
        stops = ff.resolved_gradient_stops(log_samples=8)
        for pos, rgba in stops:
            defs.append(
                f'      <stop offset="{pos * 100:.1f}%" stop-color="{_rgba_to_hex(rgba)}" stop-opacity="{rgba[3]:.2f}"/>'
            )
        defs.append(tag_end)
        return f"url(#{grad_id})"

    body_lines: list[str] = []
    allowed_ids = _visible_path_id_set(scene)

    def _path_svg_line(bp: BezierPath, indent: str = "  ") -> str:
        d_str = bp.to_svg_d()
        stroke_attr = _rgba_to_hex(bp.stroke_rgba) if bp.stroke_rgba is not None else "none"
        if bp.fountain_fill is not None:
            fill_attr = _register_fountain(bp.path_id, bp.fountain_fill)
        else:
            fill_attr = _rgba_to_hex(bp.fill_rgba) if bp.fill_rgba is not None else "none"
        dash_attr = (
            f' stroke-dasharray="{",".join(f"{d:.1f}" for d in bp.dash_pattern)}"'
            if bp.dash_pattern
            else ""
        )
        return (
            f'{indent}<path id="{xml_escape(bp.path_id)}" d="{d_str}" '
            f'stroke="{stroke_attr}" stroke-width="{bp.stroke_width:.2f}" '
            f'fill="{fill_attr}"{dash_attr}/>'
        )

    for bp in scene.paths:
        if allowed_ids is not None and bp.path_id not in allowed_ids:
            continue
        body_lines.append(_path_svg_line(bp))

    for cp in scene.compound_paths:
        d_str = cp.to_svg_d()
        stroke_attr = _rgba_to_hex(cp.stroke_rgba) if cp.stroke_rgba is not None else "none"
        if cp.fountain_fill is not None:
            fill_attr = _register_fountain(cp.compound_id, cp.fountain_fill)
        else:
            fill_attr = _rgba_to_hex(cp.fill_rgba) if cp.fill_rgba is not None else "none"
        dash_attr = (
            f' stroke-dasharray="{",".join(f"{d:.1f}" for d in cp.dash_pattern)}"'
            if cp.dash_pattern
            else ""
        )
        body_lines.append(
            f'  <path id="{xml_escape(cp.compound_id)}" d="{d_str}" fill-rule="{xml_escape(cp.fill_rule)}" '
            f'stroke="{stroke_attr}" stroke-width="{cp.stroke_width:.2f}" fill="{fill_attr}"{dash_attr}/>'
        )

    for mg in scene.mask_groups:
        clip_id = f"clip_{mg.group_id}"
        defs.append(f'    <clipPath id="{xml_escape(clip_id)}">')
        defs.append(f'      <path d="{mg.clip_path.to_svg_d()}"/>')
        defs.append("    </clipPath>")
        body_lines.append(f'  <g id="{xml_escape(mg.group_id)}" clip-path="url(#{xml_escape(clip_id)})">')
        for tgt in mg.targets:
            body_lines.append(_path_svg_line(tgt, indent="    "))
        body_lines.append("  </g>")
        if mg.draw_mask_border and mg.clip_path.stroke_rgba is not None:
            border_bp = BezierPath.from_dict(mg.clip_path.to_dict())
            border_bp.path_id = f"{mg.group_id}_border"
            border_bp.fill_rgba = None
            border_bp.fountain_fill = None
            body_lines.append(_path_svg_line(border_bp))

    for pt in scene.path_texts:
        if pt.show_path:
            body_lines.append(_path_svg_line(pt.bezier_path))
        col_hex = _rgba_to_hex(pt.color_rgba)
        fw = "bold" if pt.bold else "normal"
        ff = xml_escape(pt.font_family)
        body_lines.append(f'  <g data-path-text="{xml_escape(pt.fit_mode)}">')
        for g in pt.glyph_transforms:
            gx, gy = float(g["x"]), float(g["y"])
            rot_deg = math.degrees(float(g["rot_rad"]))
            tf = f"translate({gx:.2f},{gy:.2f})" + (f" rotate({rot_deg:.2f})" if abs(rot_deg) > 1e-4 else "")
            body_lines.append(
                f'    <text transform="{tf}" font-family="{ff}" '
                f'font-size="{pt.effective_font_size:.1f}" font-weight="{fw}" fill="{col_hex}">'
                f"{xml_escape(str(g['char']))}</text>"
            )
        body_lines.append("  </g>")

    for tw in scene.warps:
        col_hex = _rgba_to_hex(tw.color_rgba)
        fw = "bold" if tw.bold else "normal"
        ff = xml_escape(tw.font_family)
        if tw.mode == "straight" and abs(tw.letter_spacing) < 1e-6:
            body_lines.append(
                f'  <text x="{tw.x:.2f}" y="{tw.y:.2f}" font-family="{ff}" '
                f'font-size="{tw.font_size:.1f}" font-weight="{fw}" fill="{col_hex}">'
                f"{xml_escape(tw.text)}</text>"
            )
        else:
            body_lines.append(f'  <g data-warp-mode="{xml_escape(tw.mode)}">')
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
                body_lines.append(
                    f'    <text transform="{" ".join(tf_parts)}" font-family="{ff}" '
                    f'font-size="{tw.font_size:.1f}" font-weight="{fw}" fill="{col_hex}">'
                    f"{xml_escape(str(g['char']))}</text>"
                )
            body_lines.append("  </g>")

    lines: list[str] = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        (
            f'<svg xmlns="http://www.w3.org/2000/svg" '
            f'width="{scene.width:.1f}" height="{scene.height:.1f}" '
            f'viewBox="0 0 {scene.width:.1f} {scene.height:.1f}">'
        ),
        f"  <title>{xml_escape(scene.title)}</title>",
    ]
    if defs:
        lines.append("  <defs>")
        lines.extend(defs)
        lines.append("  </defs>")
    lines.append(
        f'  <rect x="0" y="0" width="{scene.width:.1f}" height="{scene.height:.1f}" fill="{bg_hex}"/>'
    )
    lines.extend(body_lines)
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

        self.charset_btn = Gtk.MenuButton(label="Appendix A Charsets")
        self.charset_btn.get_style_context().add_class("gem-art-btn")
        self.charset_btn.set_tooltip_text("Artline 2.0 Appendix A Character Map (International, Symbol 128, Wombats 129/131, Dec 32..255)")
        self._charset_popover = self._build_charset_popover()
        self.charset_btn.set_popover(self._charset_popover)
        bar.pack_start(self.charset_btn, False, False, 0)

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

    def _build_charset_popover(self) -> Any:
        from .gem_formats.artline_charsets import (
            ARTLINE_CHARSETS,
            ARTLINE_CHARSET_INTERNATIONAL,
            ARTLINE_CHARSET_SYMBOL,
            ARTLINE_CHARSET_WOMBATS,
        )

        Gtk = self._Gtk
        pop = Gtk.Popover()
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        box.set_margin_top(8)
        box.set_margin_bottom(8)
        box.set_margin_start(8)
        box.set_margin_end(8)

        hdr = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        combo = Gtk.ComboBoxText()
        combo.append(ARTLINE_CHARSET_INTERNATIONAL, "International (186)")
        combo.append(ARTLINE_CHARSET_SYMBOL, "Symbol ID 128 (187)")
        combo.append(ARTLINE_CHARSET_WOMBATS, "Wombats ID 129/131 (201)")
        combo.set_active_id(ARTLINE_CHARSET_SYMBOL)
        hdr.pack_start(combo, True, True, 0)

        full_map_btn = Gtk.Button(label="Full C99 Map...")
        full_map_btn.set_tooltip_text("Open 3-tab GEM Appendix A Character Map with live C99 bitmap strikes & dialect switch")
        full_map_btn.connect("clicked", lambda *_: self._open_full_charset_picker(combo.get_active_id() or ARTLINE_CHARSET_SYMBOL))
        hdr.pack_end(full_map_btn, False, False, 0)
        box.pack_start(hdr, False, False, 0)

        scr = Gtk.ScrolledWindow()
        scr.set_size_request(420, 260)
        flow = Gtk.FlowBox()
        flow.set_max_children_per_line(10)
        flow.set_selection_mode(Gtk.SelectionMode.NONE)
        scr.add(flow)
        box.pack_start(scr, True, True, 0)

        info_lbl = Gtk.Label(label="Click any glyph to inspect / append to active Artline warp text", xalign=0)
        box.pack_end(info_lbl, False, False, 0)

        def _populate(cname: str) -> None:
            for child in list(flow.get_children()):
                flow.remove(child)
            tbl = ARTLINE_CHARSETS.get(cname, {})
            for code in sorted(tbl.keys()):
                entry = tbl[code]
                btn = Gtk.Button(label=entry.char)
                btn.set_tooltip_text(f"Dec {code} | U+{entry.codepoint:04X} | {entry.name}")
                btn.connect("clicked", lambda _b, e=entry: self._on_charset_glyph_clicked(e, info_lbl))
                flow.add(btn)
            flow.show_all()

        combo.connect("changed", lambda cb: _populate(cb.get_active_id() or ARTLINE_CHARSET_SYMBOL))
        _populate(ARTLINE_CHARSET_SYMBOL)
        box.show_all()
        pop.add(box)
        return pop

    def _open_full_charset_picker(self, initial_charset: str = "symbol") -> Any:
        from .gem_charset_picker import open_charset_picker_dialog

        if getattr(self, "_charset_popover", None) is not None:
            try:
                self._charset_popover.popdown()
            except Exception:
                pass
        top = self.widget.get_toplevel()

        def _on_insert(ch: str, font_id: int, code: int) -> None:
            if self._scene.warps:
                self._scene.warps[0].text = f"{self._scene.warps[0].text}{ch}"
            self.readout_lbl.set_text(f"Inserted GEM Appendix A glyph '{ch}' (Font ID {font_id}, Dec {code})")
            self.canvas.queue_draw()

        return open_charset_picker_dialog(top, on_insert=_on_insert, initial_charset=initial_charset)

    def insert_af4_glyph(
        self,
        font: Any,
        char_code: int | str,
        *,
        x: float = 40.0,
        y: float = 40.0,
        target_size: float = 120.0,
        fill_rgba: tuple[float, float, float, float] | None = (0.114, 0.306, 0.847, 0.22),
        stroke_rgba: tuple[float, float, float, float] | None = HALBWACHS_INK_RGBA,
    ) -> BezierPath | CompoundPath:
        """Decode an `.AF4` glyph into exact cubic Bezier geometry and append it to the live scene."""
        code = font.resolve_char_code(char_code) if isinstance(char_code, str) else int(char_code)
        if code not in font.glyphs_by_char:
            raise KeyError(f"Glyph code {code} not present in {font.filename}")
        glyph = font.glyphs_by_char[code]
        if len(glyph.bezier_segments) > 1:
            cp = af4_glyph_to_compound_path(
                glyph,
                x=x,
                y=y,
                target_size=target_size,
                fill_rgba=fill_rgba,
                stroke_rgba=stroke_rgba,
                compound_id=f"af4_{font.font_id}_{code}_{len(self._scene.compound_paths)}",
            )
            self._scene.compound_paths.append(cp)
            obj: BezierPath | CompoundPath = cp
        else:
            bp = af4_glyph_to_bezier_path(
                glyph,
                x=x,
                y=y,
                target_size=target_size,
                fill_rgba=fill_rgba,
                stroke_rgba=stroke_rgba,
                path_id=f"af4_{font.font_id}_{code}_{len(self._scene.paths)}",
            )
            self._scene.paths.append(bp)
            obj = bp
        self._update_readout()
        self.canvas.queue_draw()
        return obj

    def _on_charset_glyph_clicked(self, entry: Any, info_lbl: Any) -> None:
        ch_disp = " - " if entry.codepoint == 0x2014 else entry.char
        msg = f"Artline Appendix A [{entry.charset}] Dec {entry.code} = {ch_disp} (U+{entry.codepoint:04X} {entry.name})"
        info_lbl.set_text(msg)
        if self._scene.warps:
            self._scene.warps[0].text = f"{self._scene.warps[0].text}{ch_disp}"
            self.canvas.queue_draw()
        self.readout_lbl.set_text(msg)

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
            f"{len(self._scene.paths)} paths, {len(self._scene.compound_paths)} compounds, {len(self._scene.warps)} warps"
        )

    def _on_draw(self, widget: Any, cr: cairo.Context) -> bool:
        alloc = widget.get_allocation()
        w = max(160, int(alloc.width))
        h = max(120, int(alloc.height))
        wm = self._scene.warps[0].mode if self._scene.warps else "none"
        wtxt = self._scene.warps[0].text if self._scene.warps else ""
        cache_key = (
            w,
            h,
            self._plate,
            self._scene.title,
            self._scene.width,
            self._scene.height,
            len(self._scene.paths),
            len(self._scene.compound_paths),
            len(self._scene.warps),
            wm,
            wtxt,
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


# ---------------------------------------------------------------------------
# Artline 2.0 Complete Verified Formula & Specification Codification
# (Derived clean-room from all 5 official Artline 2.0 manuals, 740/740 pages)
# ---------------------------------------------------------------------------
MAX_ELEMENT_POINTS: int = 255
MAX_GROUP_NESTING_DEPTH: int = 10
MAX_BLEND_STEPS: int = 99
PHOTOTYPESETTER_MIN_LINE_WIDTH_IN: float = 0.019
VGA_FULLVIEW_MIN_LINE_WIDTH_IN: float = 0.07
ARTLINE_AUTOTRACE_GRAY_LEVELS: tuple[int, ...] = (1, 4, 16, 64)

# Metric millimeter stroke tables (IST p. 2-14 vs URG p. 2-47)
ARTLINE_LINE_WIDTH_MM_IST: tuple[float, ...] = (0.1, 0.2, 0.4, 0.6, 0.8, 1.0, 1.2, 1.4)
ARTLINE_LINE_WIDTH_MM_URG: tuple[float, ...] = (0.1, 0.25, 0.5, 1.0, 2.0, 3.0, 4.0, 5.0)


def artline_metric_line_width_in(d_mm: float) -> float:
    """Artline 2.0 metric-to-inch 3-decimal floor truncation: floor(1000 * d_mm / 25.4) / 1000."""
    if d_mm < 0.0:
        raise ValueError(f"Line width in mm must be non-negative; got {d_mm}")
    return math.floor((float(d_mm) * 1000.0) / 25.4) / 1000.0


ARTLINE_LINE_WIDTH_PRESETS_IST: tuple[float, ...] = tuple(
    artline_metric_line_width_in(mm) for mm in ARTLINE_LINE_WIDTH_MM_IST
)
ARTLINE_LINE_WIDTH_PRESETS_URG: tuple[float, ...] = tuple(
    artline_metric_line_width_in(mm) for mm in ARTLINE_LINE_WIDTH_MM_URG
)

# 8-Color CMY / RGB / HSB Reference Table (URG p. 12-8) with exact vs printed HSB rounding
ARTLINE_HSB_REFERENCE_TABLE: tuple[dict[str, Any], ...] = (
    {"name": "white",   "cmy": (0, 0, 0),       "rgb": (100, 100, 100), "hsb_printed": (None, 0.0, 100.0),   "hue_exact": None},
    {"name": "black",   "cmy": (100, 100, 100), "rgb": (0, 0, 0),       "hsb_printed": (None, None, 0.0),    "hue_exact": None},
    {"name": "red",     "cmy": (0, 100, 100),   "rgb": (100, 0, 0),     "hsb_printed": (0.0, 100.0, 100.0),  "hue_exact": 0.0},
    {"name": "yellow",  "cmy": (0, 0, 100),     "rgb": (100, 100, 0),   "hsb_printed": (16.7, 100.0, 100.0), "hue_exact": 100.0 / 6.0},
    {"name": "green",   "cmy": (100, 0, 100),   "rgb": (0, 100, 0),     "hsb_printed": (33.3, 100.0, 100.0), "hue_exact": 200.0 / 6.0},
    {"name": "cyan",    "cmy": (100, 0, 0),     "rgb": (0, 100, 100),   "hsb_printed": (50.0, 100.0, 100.0), "hue_exact": 50.0},
    {"name": "blue",    "cmy": (100, 100, 0),   "rgb": (0, 0, 100),     "hsb_printed": (66.6, 100.0, 100.0), "hue_exact": 400.0 / 6.0},
    {"name": "magenta", "cmy": (0, 100, 0),     "rgb": (100, 0, 100),   "hsb_printed": (83.2, 100.0, 100.0), "hue_exact": 500.0 / 6.0},
)


def count_artline_element_points(
    n_tangent_interior: int,
    n_tangent_endpoints: int = 0,
    n_junction: int = 0,
    n_corner: int = 0,
) -> tuple[int, bool]:
    """Artline 2.0 exact element point count (URG p. 2-21):
    N_total = 3*n_T_int + 2*n_T_end + 2*n_J + n_C <= 255.
    Returns (total_points, within_255_cap). Example: circle (3, 2, 0, 0) -> (13, True).
    """
    vals = (int(n_tangent_interior), int(n_tangent_endpoints), int(n_junction), int(n_corner))
    if any(v < 0 for v in vals):
        raise ValueError(f"Anchor counts must be non-negative; got {vals}")
    total = 3 * vals[0] + 2 * vals[1] + 2 * vals[2] + vals[3]
    return total, (total <= MAX_ELEMENT_POINTS)


def artline_endcap_effective_length(
    length_in: float,
    width_in: float,
    extending_caps: int = 1,
) -> float:
    """Rounded / long-squared end-cap extension (URG p. 2-49): L_eff = L + n_ext * (w / 2)."""
    n_ext = int(extending_caps)
    if n_ext not in (0, 1, 2):
        raise ValueError(f"extending_caps must be 0, 1, or 2; got {n_ext}")
    if length_in < 0.0 or width_in < 0.0:
        raise ValueError("length_in and width_in must be non-negative")
    return float(length_in) + n_ext * (float(width_in) * 0.5)


def artline_rotate_cw_ydown(
    x: float,
    y: float,
    cx: float,
    cy: float,
    angle_deg: float,
) -> tuple[float, float]:
    """Clockwise 2D rotation in Artline +Y-down page coordinates (URG p. 7-8 compass:
    0 deg=E, 90 deg=S, 180 deg=W, 270 deg=N).
    """
    rad = math.radians(float(angle_deg))
    c = math.cos(rad)
    s = math.sin(rad)
    dx = float(x) - float(cx)
    dy = float(y) - float(cy)
    return (float(cx) + dx * c - dy * s, float(cy) + dx * s + dy * c)


def artline_scale_about_anchor(
    x: float,
    y: float,
    ax: float,
    ay: float,
    sx_pct: float,
    sy_pct: float | None = None,
) -> tuple[float, float]:
    """Anchor-relative percentage scaling (URG p. 7-11): scales size and anchor distance."""
    sy = float(sx_pct) if sy_pct is None else float(sy_pct)
    fx = float(sx_pct) / 100.0
    fy = sy / 100.0
    return (float(ax) + fx * (float(x) - float(ax)), float(ay) + fy * (float(y) - float(ay)))


def artline_flip_householder(
    x: float,
    y: float,
    ax: float,
    ay: float,
    ux: float,
    uy: float,
) -> tuple[float, float]:
    """Flipper arbitrary-axis Householder reflection (URG p. 2-64):
    P' = A + 2*((P - A).u)*u - (P - A) for unit axis vector u.
    """
    norm = math.hypot(float(ux), float(uy))
    if norm <= 0.0:
        raise ValueError("Flip axis direction vector must be non-zero")
    nx = float(ux) / norm
    ny = float(uy) / norm
    dx = float(x) - float(ax)
    dy = float(y) - float(ay)
    proj = dx * nx + dy * ny
    return (float(ax) + 2.0 * proj * nx - dx, float(ay) + 2.0 * proj * ny - dy)


def artline_snap_angle(angle_deg: float, snap_deg: float) -> float:
    """Line/Rotator snap-angle multiples rule (URG pp. 2-41, 2-52): 0 = continuous."""
    step = abs(float(snap_deg))
    if step == 0.0:
        return float(angle_deg)
    return round(float(angle_deg) / step) * step


def artline_align_to_grid_floor(
    x_min: float,
    y_min: float,
    gx: float,
    gy: float,
) -> tuple[float, float]:
    """Align to Grid upper-left AABB floor snap (URG p. 6-7)."""
    if gx <= 0.0 or gy <= 0.0:
        raise ValueError("Grid spacing gx and gy must be positive")
    return (math.floor(float(x_min) / float(gx)) * float(gx), math.floor(float(y_min) / float(gy)) * float(gy))


def artline_bezier_quatrefoil_lobe_depth(handle_len: float) -> float:
    """Exact cubic Bernstein lobe depth for perpendicular handles of length h (IST p. 4-15):
    B_y(0.5) = (3/4) * h.
    """
    if handle_len < 0.0:
        raise ValueError(f"handle_len must be non-negative; got {handle_len}")
    return 0.75 * float(handle_len)


def artline_bezier_enforce_continuity(
    v_in: tuple[float, float],
    v_out: tuple[float, float],
    mode: str = "symmetric",
) -> tuple[tuple[float, float], tuple[float, float]]:
    """Plane Tool Bezier tangent continuity (URG pp. 2-56, 2-60):
    - 'symmetric' (C1): v_out' = -v_in
    - 'smooth'    (G1): v_out' = -||v_out|| * v_in / ||v_in||
    - 'broken'    (C0): independent (unchanged)
    """
    m = str(mode).strip().lower()
    ix, iy = float(v_in[0]), float(v_in[1])
    ox, oy = float(v_out[0]), float(v_out[1])
    if m == "symmetric":
        return ((ix, iy), (-ix, -iy))
    if m == "smooth":
        n_in = math.hypot(ix, iy)
        n_out = math.hypot(ox, oy)
        if n_in == 0.0 or n_out == 0.0:
            return ((ix, iy), (ox, oy))
        scale = -n_out / n_in
        return ((ix, iy), (ix * scale, iy * scale))
    if m == "broken":
        return ((ix, iy), (ox, oy))
    raise ValueError(f"Unknown Bezier continuity mode {mode!r}; expected 'symmetric', 'smooth', or 'broken'")


def artline_blend_convert_curve_count(steps: int) -> int:
    """Convert to Curves cardinality on a k-step blend (URG pp. 8-9, 8-19): k + 2."""
    k = int(steps)
    if not (1 <= k <= MAX_BLEND_STEPS):
        raise ValueError(f"Blend steps must be in 1..{MAX_BLEND_STEPS}; got {k}")
    return k + 2


def artline_rotate_grow_step(k: int) -> dict[str, float | int]:
    """CUSTOM.TLS Rotate-Grow iterated affine step k (URG p. C-7):
    theta_k = 30*k deg, scale_k = 1.10^k, offset_k = (0.20*k, 0.20*k) in.
    """
    idx = int(k)
    if idx < 0:
        raise ValueError(f"Iteration index k must be non-negative; got {idx}")
    return {
        "step": idx,
        "angle_deg": 30.0 * idx,
        "scale_factor": round(1.10**idx, 9),
        "dx_in": round(0.20 * idx, 6),
        "dy_in": round(0.20 * idx, 6),
    }


def artline_inscribed_diamond_metrics(outer_square_side: float) -> dict[str, float]:
    """IST pp. 2-8..2-9 inscribed diamond (70% uniform scale + 45 deg rotation)."""
    s2 = float(outer_square_side)
    if s2 <= 0.0:
        raise ValueError("outer_square_side must be positive")
    s3 = 0.70 * s2
    return {
        "outer_side": s2,
        "diamond_side": s3,
        "rotated_bbox": s3 * math.sqrt(2.0),
        "inradius": s3 * 0.5,
    }


def artline_color_sort_key_hue(h: float, s: float, b: float) -> tuple[float, float, float]:
    """Color Manager Sort by Hue lexicographic tuple (URG p. 12-28): (+Hue, -Bright, +Sat)."""
    return (float(h), -float(b), float(s))


def artline_fountain_reverse_angle(angle_deg: float) -> float:
    """Fountain opposite-angle (+180 deg) color-order reversal (IST p. 2-19)."""
    return (float(angle_deg) + 180.0) % 360.0


@dataclass
class PixelIcon32x28:
    """Authentic Artline 2.0 Icon Editor 32x28 1-bit monochrome bitmap (URG p. 13-13).

    32 columns x 28 rows = 896 pixels = 112 bytes at 4 bytes per row (MSB-first).
    """

    rows: list[int] = field(default_factory=lambda: [0] * 28)

    WIDTH: int = 32
    HEIGHT: int = 28
    BYTE_SIZE: int = 112

    def __post_init__(self) -> None:
        if len(self.rows) != 28:
            raise ValueError(f"PixelIcon32x28 requires exactly 28 rows; got {len(self.rows)}")
        self.rows = [int(r) & 0xFFFFFFFF for r in self.rows]

    def set_pixel(self, x: int, y: int, on: bool = True) -> None:
        if not (0 <= x < 32 and 0 <= y < 28):
            raise IndexError(f"Pixel ({x}, {y}) out of 32x28 bounds")
        mask = 1 << (31 - x)
        if on:
            self.rows[y] |= mask
        else:
            self.rows[y] &= ~mask

    def get_pixel(self, x: int, y: int) -> bool:
        if not (0 <= x < 32 and 0 <= y < 28):
            raise IndexError(f"Pixel ({x}, {y}) out of 32x28 bounds")
        return bool(self.rows[y] & (1 << (31 - x)))

    def to_bytes(self) -> bytes:
        out = bytearray()
        for r in self.rows:
            out.extend(int(r).to_bytes(4, "big"))
        return bytes(out)

    @classmethod
    def from_bytes(cls, data: bytes) -> PixelIcon32x28:
        if len(data) != 112:
            raise ValueError(f"PixelIcon32x28 expects 112 bytes; got {len(data)}")
        rows = [int.from_bytes(data[i * 4 : (i + 1) * 4], "big") for i in range(28)]
        return cls(rows=rows)

    def popcount(self) -> int:
        return sum(int(r).bit_count() for r in self.rows)


# ---------------------------------------------------------------------------
# Clean-Room .AF4 & .SYF Vector Outline -> BezierPath / CompoundPath Bridges
# ---------------------------------------------------------------------------


def _map_ccp_segments_to_bezier_tuples(
    bezier_segments: Sequence[Sequence[tuple[Any, ...]]],
    *,
    ox: float,
    oy: float,
    min_x: float,
    min_y: float,
    scale: float,
    flip_y: bool,
) -> list[list[tuple[str, tuple[float, ...]]]]:
    """Map exact CCP `(M|L|C)` sub-contour commands into `BezierPath` segment lists."""

    def _pt(p: tuple[float, float]) -> tuple[float, float]:
        ny = -float(p[1]) if flip_y else float(p[1])
        return (ox + (float(p[0]) - min_x) * scale, oy + (ny - min_y) * scale)

    sub_lists: list[list[tuple[str, tuple[float, ...]]]] = []
    for sub in bezier_segments:
        if len(sub) < 2:
            continue
        segs: list[tuple[str, tuple[float, ...]]] = []
        for cmd_tuple in sub:
            cmd = str(cmd_tuple[0]).upper()
            if cmd in ("M", "L"):
                sx, sy = _pt(cmd_tuple[1])
                segs.append((cmd, (sx, sy)))
            elif cmd == "C":
                c1x, c1y = _pt(cmd_tuple[1])
                c2x, c2y = _pt(cmd_tuple[2])
                p3x, p3y = _pt(cmd_tuple[3])
                segs.append(("C", (c1x, c1y, c2x, c2y, p3x, p3y)))
        if segs:
            segs.append(("Z", ()))
            sub_lists.append(segs)
    return sub_lists


def _ccp_bounds(
    bezier_segments: Sequence[Sequence[tuple[Any, ...]]],
    contours: Sequence[Sequence[tuple[float, float]]],
    *,
    flip_y: bool,
) -> tuple[float, float, float, float]:
    xs: list[float] = []
    ys: list[float] = []
    if bezier_segments:
        for sub in bezier_segments:
            for seg in sub:
                for pt in seg[1:]:
                    xs.append(float(pt[0]))
                    ys.append(-float(pt[1]) if flip_y else float(pt[1]))
    else:
        for c in contours:
            for px, py in c:
                xs.append(float(px))
                ys.append(-float(py) if flip_y else float(py))
    if not xs:
        return (0.0, 0.0, 1.0, 1.0)
    return (min(xs), min(ys), max(xs), max(ys))


def af4_glyph_to_bezier_path(
    glyph: Any,
    *,
    x: float = 0.0,
    y: float = 0.0,
    target_size: float = 100.0,
    pad: float = 6.0,
    flip_y: bool = True,
    path_id: str | None = None,
    stroke_rgba: tuple[float, float, float, float] | None = HALBWACHS_INK_RGBA,
    fill_rgba: tuple[float, float, float, float] | None = None,
    stroke_width: float = 1.2,
    spot_channel: str = "",
) -> BezierPath:
    """Convert a decoded `.AF4` glyph into an exact cubic `BezierPath` fit inside `[x, x+target_size]`."""
    min_x, min_y, max_x, max_y = _ccp_bounds(glyph.bezier_segments, glyph.contours, flip_y=flip_y)
    span = max(1e-6, max(max_x - min_x, max_y - min_y))
    inner = max(4.0, float(target_size) - 2.0 * float(pad))
    scale = inner / span
    ox = float(x) + float(pad) + (inner - (max_x - min_x) * scale) * 0.5
    oy = float(y) + float(pad) + (inner - (max_y - min_y) * scale) * 0.5

    all_segs: list[tuple[str, tuple[float, ...]]] = []
    if glyph.bezier_segments:
        for sub_segs in _map_ccp_segments_to_bezier_tuples(
            glyph.bezier_segments,
            ox=ox,
            oy=oy,
            min_x=min_x,
            min_y=min_y,
            scale=scale,
            flip_y=flip_y,
        ):
            all_segs.extend(sub_segs)
    else:
        for c in glyph.contours:
            for idx, (px, py) in enumerate(c):
                ny = -float(py) if flip_y else float(py)
                sx = ox + (float(px) - min_x) * scale
                sy = oy + (ny - min_y) * scale
                all_segs.append(("M" if idx == 0 else "L", (sx, sy)))
            if c:
                all_segs.append(("Z", ()))

    return BezierPath(
        path_id=path_id or f"af4_glyph_{glyph.char_code}",
        segments=all_segs,
        closed=True,
        stroke_rgba=stroke_rgba,
        fill_rgba=fill_rgba,
        stroke_width=float(stroke_width),
        spot_channel=spot_channel,
        label=f"AF4 Dec {glyph.char_code}",
    )


def af4_glyph_to_compound_path(
    glyph: Any,
    *,
    x: float = 0.0,
    y: float = 0.0,
    target_size: float = 100.0,
    pad: float = 6.0,
    flip_y: bool = True,
    compound_id: str | None = None,
    fill_rule: str = "evenodd",
    stroke_rgba: tuple[float, float, float, float] | None = HALBWACHS_INK_RGBA,
    fill_rgba: tuple[float, float, float, float] | None = HALBWACHS_INK_RGBA,
    stroke_width: float = 0.9,
    spot_channel: str = "",
) -> CompoundPath:
    """Convert a multi-contour `.AF4` glyph into an even-odd `CompoundPath` so inner holes cut cleanly."""
    min_x, min_y, max_x, max_y = _ccp_bounds(glyph.bezier_segments, glyph.contours, flip_y=flip_y)
    span = max(1e-6, max(max_x - min_x, max_y - min_y))
    inner = max(4.0, float(target_size) - 2.0 * float(pad))
    scale = inner / span
    ox = float(x) + float(pad) + (inner - (max_x - min_x) * scale) * 0.5
    oy = float(y) + float(pad) + (inner - (max_y - min_y) * scale) * 0.5

    cid = compound_id or f"af4_compound_{glyph.char_code}"
    subpaths: list[BezierPath] = []
    if glyph.bezier_segments:
        sub_lists = _map_ccp_segments_to_bezier_tuples(
            glyph.bezier_segments,
            ox=ox,
            oy=oy,
            min_x=min_x,
            min_y=min_y,
            scale=scale,
            flip_y=flip_y,
        )
        for idx, sub_segs in enumerate(sub_lists):
            subpaths.append(
                BezierPath(
                    path_id=f"{cid}_sub{idx}",
                    segments=sub_segs,
                    closed=True,
                    stroke_rgba=stroke_rgba,
                    fill_rgba=fill_rgba,
                    stroke_width=float(stroke_width),
                )
            )
    else:
        for idx, c in enumerate(glyph.contours):
            mapped = [
                (ox + (float(px) - min_x) * scale, oy + ((-float(py) if flip_y else float(py)) - min_y) * scale)
                for px, py in c
            ]
            subpaths.append(BezierPath.from_polyline(f"{cid}_sub{idx}", mapped, closed=True))

    return CompoundPath(
        compound_id=cid,
        subpaths=subpaths,
        fill_rule=fill_rule,
        stroke_rgba=stroke_rgba,
        fill_rgba=fill_rgba,
        stroke_width=float(stroke_width),
        spot_channel=spot_channel,
        label=f"AF4 Dec {glyph.char_code}",
    )


def af4_text_to_bezier_paths(
    font: Any,
    text: str,
    *,
    x: float = 40.0,
    y: float = 140.0,
    font_size_px: float = 72.0,
    stroke_rgba: tuple[float, float, float, float] | None = HALBWACHS_INK_RGBA,
    fill_rgba: tuple[float, float, float, float] | None = (0.07, 0.07, 0.07, 0.88),
    stroke_width: float = 0.8,
    tracking_px: float = 0.0,
) -> list[BezierPath]:
    """Typeset Unicode text using authentic `.AF4` cubic Bezier outlines, advances, and kerning pairs."""
    if not text:
        return []
    _fx0, fy0, _fx1, fy1 = font.font_bbox
    em_h = max(100.0, float(fy1 - fy0))
    scale = float(font_size_px) / em_h
    pen_x = float(x)
    baseline_y = float(y)
    paths: list[BezierPath] = []
    prev_code: int | None = None

    for idx, ch in enumerate(text):
        code = font.resolve_char_code(ch)
        if prev_code is not None:
            pen_x += float(font.kerning_delta(prev_code, code)) * scale
        if ch == " " or code == 32:
            pen_x += float(font.space_width) * scale + float(tracking_px)
            prev_code = 32
            continue
        glyph = font.glyphs_by_char.get(code)
        if glyph is None:
            adv = font.char_advances.get(code, font.space_width)
            pen_x += float(adv) * scale + float(tracking_px)
            prev_code = code
            continue

        segs: list[tuple[str, tuple[float, ...]]] = []
        if glyph.bezier_segments:
            for sub in glyph.bezier_segments:
                if len(sub) < 2:
                    continue
                for cmd_tuple in sub:
                    cmd = str(cmd_tuple[0]).upper()
                    if cmd in ("M", "L"):
                        px, py = cmd_tuple[1]
                        segs.append((cmd, (pen_x + float(px) * scale, baseline_y - float(py) * scale)))
                    elif cmd == "C":
                        p1, p2, p3 = cmd_tuple[1], cmd_tuple[2], cmd_tuple[3]
                        segs.append(
                            (
                                "C",
                                (
                                    pen_x + float(p1[0]) * scale,
                                    baseline_y - float(p1[1]) * scale,
                                    pen_x + float(p2[0]) * scale,
                                    baseline_y - float(p2[1]) * scale,
                                    pen_x + float(p3[0]) * scale,
                                    baseline_y - float(p3[1]) * scale,
                                ),
                            )
                        )
                segs.append(("Z", ()))
        else:
            for c in glyph.contours:
                for pt_i, (px, py) in enumerate(c):
                    segs.append(("M" if pt_i == 0 else "L", (pen_x + float(px) * scale, baseline_y - float(py) * scale)))
                if c:
                    segs.append(("Z", ()))

        paths.append(
            BezierPath(
                path_id=f"af4_txt_{idx}_{code}",
                segments=segs,
                closed=True,
                stroke_rgba=stroke_rgba,
                fill_rgba=fill_rgba,
                stroke_width=float(stroke_width),
                label=f"{ch} ({code})",
            )
        )
        adv = glyph.advance_width if glyph.advance_width > 0 else font.space_width
        pen_x += float(adv) * scale + float(tracking_px)
        prev_code = code

    return paths


def syf_symbol_to_bezier_paths(
    symbol: Any,
    *,
    x: float = 20.0,
    y: float = 20.0,
    target_size: float = 120.0,
    pad: float = 8.0,
    stroke_rgba: tuple[float, float, float, float] | None = HALBWACHS_INK_RGBA,
    fill_rgba: tuple[float, float, float, float] | None = (0.114, 0.306, 0.847, 0.16),
    stroke_width: float = 1.2,
) -> list[BezierPath]:
    """Convert a decoded `CCPA002` `.SYF` symbol into exact `BezierPath` contours."""
    min_x, min_y, max_x, max_y = _ccp_bounds(symbol.bezier_segments, symbol.contours, flip_y=False)
    span = max(1e-6, max(max_x - min_x, max_y - min_y))
    inner = max(4.0, float(target_size) - 2.0 * float(pad))
    scale = inner / span
    ox = float(x) + float(pad) + (inner - (max_x - min_x) * scale) * 0.5
    oy = float(y) + float(pad) + (inner - (max_y - min_y) * scale) * 0.5

    out: list[BezierPath] = []
    if symbol.bezier_segments:
        sub_lists = _map_ccp_segments_to_bezier_tuples(
            symbol.bezier_segments,
            ox=ox,
            oy=oy,
            min_x=min_x,
            min_y=min_y,
            scale=scale,
            flip_y=False,
        )
        for idx, sub_segs in enumerate(sub_lists):
            out.append(
                BezierPath(
                    path_id=f"syf_{symbol.index}_{idx}",
                    segments=sub_segs,
                    closed=True,
                    stroke_rgba=stroke_rgba,
                    fill_rgba=fill_rgba if idx == 0 else None,
                    stroke_width=float(stroke_width),
                    label=symbol.name,
                )
            )
    else:
        for idx, c in enumerate(symbol.contours):
            mapped = [(ox + (float(px) - min_x) * scale, oy + (float(py) - min_y) * scale) for px, py in c]
            out.append(
                BezierPath.from_polyline(
                    f"syf_{symbol.index}_{idx}",
                    mapped,
                    closed=True,
                    stroke_rgba=stroke_rgba,
                    fill_rgba=fill_rgba if idx == 0 else None,
                    stroke_width=float(stroke_width),
                    label=symbol.name,
                )
            )
    return out


def build_af4_specimen_scene(
    font: Any,
    *,
    char_codes: Sequence[int] | None = None,
    cols: int = 8,
    cell_size: float = 84.0,
    title: str | None = None,
    dark_mode: bool = False,
) -> ArtlineScene:
    """Build a crisp PyCairo/SVG/PDF-exportable `ArtlineScene` specimen grid from a decoded `.AF4` font."""
    selected = [
        int(c)
        for c in (char_codes if char_codes is not None else sorted(font.glyphs_by_char.keys())[:32])
        if int(c) in font.glyphs_by_char
    ]
    n_cols = max(1, int(cols))
    n_rows = max(1, math.ceil(len(selected) / n_cols))
    pad_x, pad_y, hdr_h = 24.0, 20.0, 52.0
    cell_w = float(cell_size)
    cell_h = float(cell_size) + 18.0
    width = pad_x * 2.0 + n_cols * cell_w
    height = hdr_h + pad_y * 2.0 + n_rows * cell_h

    bg = (0.043, 0.043, 0.051, 1.0) if dark_mode else HALBWACHS_PAPER_RGBA
    ink = (0.973, 0.976, 0.980, 1.0) if dark_mode else HALBWACHS_INK_RGBA
    border = (0.20, 0.24, 0.34, 1.0) if dark_mode else (0.78, 0.80, 0.84, 1.0)
    fill_ink = (0.376, 0.647, 0.980, 0.92) if dark_mode else (0.07, 0.07, 0.07, 0.92)

    scene = ArtlineScene(
        title=title or f"Artline .AF4 Specimen: {font.display_name} (ID {font.font_id})",
        width=width,
        height=height,
        background_rgba=bg,
        monochrome_halbwachs=not dark_mode,
        metadata={
            "font_id": font.font_id,
            "filename": font.filename,
            "rendered_glyphs": len(selected),
            "decoded_total": len(font.glyphs_by_char),
        },
    )
    scene.warps.append(
        TextWarpSpec(
            text=f"{font.display_name} (ID {font.font_id}) | {len(selected)}/{len(font.glyphs_by_char)} cubic Bezier glyphs",
            mode="straight",
            x=pad_x,
            y=30.0,
            font_family="monospace",
            font_size=13.0,
            bold=True,
            color_rgba=ink,
        )
    )

    for idx, ch in enumerate(selected):
        g = font.glyphs_by_char[ch]
        r, c = divmod(idx, n_cols)
        cx = pad_x + c * cell_w + 4.0
        cy = hdr_h + pad_y + r * cell_h + 4.0
        bw = cell_w - 8.0
        bh = cell_h - 8.0
        scene.paths.append(
            BezierPath.from_rect(
                f"cell_{ch}",
                cx,
                cy,
                bw,
                bh,
                stroke_rgba=border,
                fill_rgba=None,
                stroke_width=0.8,
            )
        )
        glyph_box = min(bw - 8.0, bh - 22.0)
        gx = cx + (bw - glyph_box) * 0.5
        gy = cy + 4.0
        cp = af4_glyph_to_compound_path(
            g,
            x=gx,
            y=gy,
            target_size=glyph_box,
            pad=4.0,
            compound_id=f"af4_spec_{ch}",
            fill_rule="evenodd",
            stroke_rgba=ink,
            fill_rgba=fill_ink,
            stroke_width=0.75,
        )
        scene.compound_paths.append(cp)
        lbl_txt = f"{ch}" + (f" '{chr(ch)}'" if 33 <= ch < 127 else "")
        scene.warps.append(
            TextWarpSpec(
                text=lbl_txt,
                mode="straight",
                x=cx + 6.0,
                y=cy + bh - 5.0,
                font_family="monospace",
                font_size=9.5,
                color_rgba=ink,
            )
        )

    return scene


__all__ = [
    "ARTLINE_AUTOTRACE_GRAY_LEVELS",
    "ARTLINE_HSB_REFERENCE_TABLE",
    "ARTLINE_LINE_WIDTH_MM_IST",
    "ARTLINE_LINE_WIDTH_MM_URG",
    "ARTLINE_LINE_WIDTH_PRESETS_IST",
    "ARTLINE_LINE_WIDTH_PRESETS_URG",
    "ARTLINE_PRINT_SCALE_MAX_PCT",
    "ARTLINE_PRINT_SCALE_MIN_PCT",
    "ARTLINE_STUDIO_CSS",
    "CONSTITUTIONAL_FLAGS",
    "DEFAULT_HALFTONE_ANGLES",
    "HALBWACHS_INK_RGBA",
    "HALBWACHS_PAPER_RGBA",
    "HALFTONE_SCREEN_PRESETS",
    "HALFTONE_SPOT_INDEX",
    "MAX_BLEND_STEPS",
    "MAX_ELEMENT_POINTS",
    "MAX_GROUP_NESTING_DEPTH",
    "MAX_TLS_TOOLS",
    "PHOTOTYPESETTER_MIN_LINE_WIDTH_IN",
    "SPOT_BLUE_RGB",
    "SPOT_PINK_RGB",
    "VALID_HALFTONE_SPOT_FUNCTIONS",
    "VALID_SEPARATION_PLATES",
    "VALID_WARP_MODES",
    "VGA_FULLVIEW_MIN_LINE_WIDTH_IN",
    "ArtlineLayer",
    "ArtlineScene",
    "BezierPath",
    "CompoundPath",
    "ContainerMacroTool",
    "FountainFill",
    "GemArtlineStudioView",
    "GemToolboxSpec",
    "HalftoneScreen",
    "MaskGroup",
    "PathTextSpec",
    "PixelIcon16",
    "PixelIcon32x28",
    "TextWarpSpec",
    "af4_glyph_to_bezier_path",
    "af4_glyph_to_compound_path",
    "af4_text_to_bezier_paths",
    "apply_cmyk_ucr",
    "artline_align_to_grid_floor",
    "artline_auto_leading",
    "artline_bezier_enforce_continuity",
    "artline_bezier_quatrefoil_lobe_depth",
    "artline_blend_convert_curve_count",
    "artline_color_sort_key_hue",
    "artline_endcap_effective_length",
    "artline_flip_householder",
    "artline_fountain_reverse_angle",
    "artline_inscribed_diamond_metrics",
    "artline_metric_line_width_in",
    "artline_rotate_cw_ydown",
    "artline_rotate_grow_step",
    "artline_scale_about_anchor",
    "artline_snap_angle",
    "attach_text_to_path",
    "autotrace_raster_to_beziers",
    "autotrace_scan_buffer",
    "blend_paths",
    "build_af4_specimen_scene",
    "build_halbwachs_wrapper_scene",
    "build_separation_halftone_specs",
    "clamp_print_scale_pct",
    "cmyk_to_cmy",
    "compute_polygon_signed_area",
    "contour_winding",
    "count_artline_element_points",
    "edit_bezier_node",
    "export_pdf",
    "export_png",
    "export_svg",
    "fountain_log_curve",
    "generate_postscript_halftone",
    "get_halftone_preset",
    "halftone_gray_levels",
    "halftone_lpi_for_grays",
    "hsb_pct_to_rgb",
    "load_artline_scene",
    "render_artline_context",
    "render_halftone_plate",
    "render_layer_slide",
    "render_separation_plate",
    "rgb_to_cmyk",
    "rgb_to_cmyk_ucr",
    "rgb_to_hsb_pct",
    "rolling_pin_skew",
    "save_artline_scene",
    "snap_sixteenth_inch",
    "syf_symbol_to_bezier_paths",
    "trimmed_page_size",
]
