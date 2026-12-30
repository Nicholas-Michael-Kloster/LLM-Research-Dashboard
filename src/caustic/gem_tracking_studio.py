"""Clean-Room Studio Icon Pack & Full-Bleed PyCairo Renderers for GEM Projector.

Mirrors the exact visual craft, theme-neutral GTK CSS, hit-test hover tooltips,
and Obsidian/Blue/White/Pink optical grammar of ``gem_graph_gallery.py`` and
``gem_os_shell.py`` so every instrument runs cleanly as an Ubuntu-style app or
single-click Graphs-style visual dropdown view with zero stacked clutter:

  1. ``projector``    - GEM Projector (Fig 3.2/5.3 Wire/Aperture/AI + 16-Op Bit-Planes + M1/M2)
  2. ``wikirace``     - WikiRace Lab (3-Solver Live Wikipedia Graph Race + Clickable Nodes)
  3. ``spectrum``     - RF Spectrum & Waterfall (Obsidian/Blue/Pink SDR Analyzer)
  4. ``ocean``        - 2D Anomaly Ocean (a(t,c) Heatmap + Survival Curve + Bounceback)
  5. ``oscilloscope`` - Signal vs. Time (Phi_4(t) & A_tau(t) Waveform Scope)
  6. ``compass``      - Compass DF (Gyro & Bearing Rose, completely separate from WikiRace)
  7. ``waves``        - Waves & 5-Layer (Master-Detail Ledger + Burp Intercept Gate)
  8. ``wire_diff``    - Wire Diff & SHA-384 (Raw Wire vs Clean AI Digestion + Record)

Constitutional Axiom:
  measurement != evidence != belief update != action
"""
from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Any, Mapping, Sequence

import cairo

# ---------------------------------------------------------------------------
# Theme-Neutral Studio CSS (Exact Graphs + Ubuntu Apps DNA, Zero White Bleed)
# ---------------------------------------------------------------------------

TRACKING_STUDIO_CSS: str = """
.gem-trk-bar {
    padding: 5px 10px;
    border-bottom: 1px solid alpha(@theme_fg_color, 0.12);
}
.gem-trk-btn {
    padding: 4px 10px;
    min-height: 28px;
    border-radius: 7px;
    border: 1px solid alpha(@theme_fg_color, 0.15);
    background: alpha(@theme_fg_color, 0.04);
    background-image: none;
    box-shadow: none;
    font-size: 12px;
    font-weight: 500;
}
.gem-trk-btn:hover {
    background: alpha(@theme_fg_color, 0.10);
    border-color: alpha(@theme_fg_color, 0.28);
}
.gem-trk-btn-active {
    border-color: #3B82F6;
    background: alpha(#3B82F6, 0.18);
    font-weight: 700;
}
.gem-trk-btn-pink {
    border-color: alpha(#EC4899, 0.72);
    background: alpha(#EC4899, 0.14);
    font-weight: 700;
}
.gem-trk-btn-pink:hover {
    border-color: #EC4899;
    background: alpha(#EC4899, 0.24);
}
.gem-trk-hold-on {
    border-color: #F59E0B;
    background: alpha(#F59E0B, 0.18);
    color: #FBBF24;
    font-weight: 700;
}
.gem-trk-entry {
    min-height: 28px;
    border-radius: 7px;
    padding: 2px 10px;
    border: 1px solid alpha(@theme_fg_color, 0.14);
    background: alpha(@theme_fg_color, 0.05);
    background-image: none;
    box-shadow: none;
    font-size: 12px;
}
.gem-trk-entry:focus {
    border-color: alpha(#3B82F6, 0.65);
    background: alpha(@theme_fg_color, 0.08);
    box-shadow: none;
}
.gem-trk-home-search {
    border-radius: 999px;
    padding: 7px 16px;
    min-height: 36px;
    border: 1px solid alpha(@theme_fg_color, 0.14);
    background: alpha(@theme_fg_color, 0.06);
    background-image: none;
    box-shadow: none;
    font-size: 13px;
}
.gem-trk-home-search:focus {
    border-color: alpha(#3B82F6, 0.60);
    background: alpha(@theme_fg_color, 0.09);
    box-shadow: none;
}
.gem-trk-home-title {
    font-size: 17px;
    font-weight: 700;
    letter-spacing: 0.02em;
}
.gem-trk-home-sub {
    font-size: 11.5px;
    opacity: 0.62;
}
.gem-trk-ubuntu-tile {
    padding: 10px 10px 8px 10px;
    border-radius: 14px;
    border: 1px solid transparent;
    background: transparent;
    background-image: none;
    box-shadow: none;
    min-width: 128px;
    min-height: 98px;
}
.gem-trk-ubuntu-tile:hover {
    background: alpha(@theme_fg_color, 0.08);
    border-color: alpha(@theme_fg_color, 0.14);
}
.gem-trk-ubuntu-tile:active {
    background: alpha(#3B82F6, 0.16);
    border-color: alpha(#3B82F6, 0.45);
}
.gem-trk-ubuntu-tile-active {
    background: alpha(#3B82F6, 0.10);
    border-color: alpha(#3B82F6, 0.34);
}
.gem-trk-ubuntu-name {
    font-size: 12.5px;
    font-weight: 600;
}
.gem-trk-ubuntu-sub {
    font-size: 10.5px;
    opacity: 0.60;
}
.gem-trk-tile-pop {
    padding: 8px 8px 6px 8px;
    border-radius: 10px;
    border: 1px solid alpha(@theme_fg_color, 0.12);
    background: alpha(@theme_fg_color, 0.03);
    background-image: none;
    box-shadow: none;
    min-width: 108px;
}
.gem-trk-tile-pop:hover {
    background: alpha(@theme_fg_color, 0.10);
    border-color: alpha(@theme_fg_color, 0.28);
}
.gem-trk-tile-pop-active {
    border-color: #3B82F6;
    background: alpha(#3B82F6, 0.20);
}
.gem-trk-tile-pop-lbl {
    font-size: 11px;
    font-weight: 600;
}
.gem-trk-tile-pop-tag {
    font-size: 9px;
    font-weight: 700;
    color: #EC4899;
}
.gem-trk-drawer {
    border-left: 1px solid alpha(@theme_fg_color, 0.12);
    padding: 8px;
}
.gem-trk-readout {
    padding: 5px 12px;
    border-top: 1px solid alpha(@theme_fg_color, 0.10);
    font-size: 11px;
    opacity: 0.86;
}
.gem-trk-mono {
    font-family: monospace;
    font-size: 10pt;
}
.gem-trk-stat-key {
    font-size: 10.5px;
    opacity: 0.64;
    font-weight: 600;
}
.gem-trk-hold-drawer {
    padding: 8px 10px;
    border-bottom: 1px solid alpha(#F59E0B, 0.35);
    background: alpha(#F59E0B, 0.06);
}
"""


# ---------------------------------------------------------------------------
# Declarative 8-Instrument Ubuntu App & Visual Dropdown Catalog
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class TrackingAppSpec:
    """Declarative metadata for one instrument inside the GEM Projector room."""

    id: str
    label: str
    short_label: str
    role: str
    row: int
    col: int
    accent: str  # "pink" | "blue" | "emerald" | "amber" | "slate"
    context_kind: str  # "subject" | "wikirace" | "compass"
    description: str


TRACKING_APP_SPECS: tuple[TrackingAppSpec, ...] = (
    TrackingAppSpec(
        "projector",
        "GEM Projector",
        "Projector",
        "Wire <-> AI Aperture",
        0,
        0,
        "pink",
        "subject",
        "Dual-handle H1 Wire vs H2 AI Projection, Disjoint Clean DOM Aperture, 16-Op Bit-Plane Matrix, and M1/M2 Hysteresis.",
    ),
    TrackingAppSpec(
        "wikirace",
        "WikiRace Lab",
        "WikiRace",
        "3-Solver Graph Race",
        0,
        1,
        "blue",
        "wikirace",
        "Live head-to-head Wikipedia graph race: Naive 1-Way vs Hub-A* Kloster A_tau vs Bidirectional Meet-in-the-Middle.",
    ),
    TrackingAppSpec(
        "spectrum",
        "RF Spectrum",
        "Spectrum",
        "Analyzer & Waterfall",
        0,
        2,
        "blue",
        "subject",
        "Obsidian/Blue/Pink SDR spectrum analyzer with peak-hold envelope and scrolling channel waterfall.",
    ),
    TrackingAppSpec(
        "ocean",
        "2D Anomaly Ocean",
        "2D Ocean",
        "Matrix & Bounceback",
        0,
        3,
        "pink",
        "subject",
        "Time-by-channel anomaly field a(t,c), vertical persistence P(c), horizontal shocks B(t), survival curve, and recovery scars.",
    ),
    TrackingAppSpec(
        "oscilloscope",
        "Signal vs. Time",
        "Signal",
        "Phi_4 & A_tau Scope",
        1,
        0,
        "emerald",
        "subject",
        "Chronological waveform oscilloscope tracking Phi_4(t) sharpness, A_tau(t) support, and wire-to-AI compression.",
    ),
    TrackingAppSpec(
        "compass",
        "Compass DF",
        "Compass",
        "Gyro & Bearing Rose",
        1,
        1,
        "amber",
        "compass",
        "Aerial navigation bearing rose comparing Ring Laser Gyro, Spinning Mechanical Gyro, and Live LLM Pointer drift.",
    ),
    TrackingAppSpec(
        "waves",
        "Waves & 5-Layer",
        "Waves",
        "Ledger & L1-L5 Stack",
        1,
        2,
        "blue",
        "subject",
        "Full Burp-style wave ledger with L1-L5 telemetry breakdown, metacognition simplex, and Anomalies-Only filter.",
    ),
    TrackingAppSpec(
        "wire_diff",
        "Wire Diff & Record",
        "Wire Diff",
        "Raw vs AI & SHA-384",
        1,
        3,
        "slate",
        "subject",
        "Side-by-side Raw Wire vs Clean AI Digestion diff, HTTP headers, subresource RF log, and immutable SHA-384 JSON record.",
    ),
)

TRACKING_APP_BY_ID: dict[str, TrackingAppSpec] = {s.id: s for s in TRACKING_APP_SPECS}

# Backward-compatible mapping for RPC /activate_ui and /rf_mode tab aliases
TRACKING_TAB_ALIASES: dict[str, str] = {
    "apps": "apps",
    "home": "apps",
    "launcher": "apps",
    "projector": "projector",
    "xray": "projector",
    "3stream": "projector",
    "wikirace": "wikirace",
    "wiki": "wikirace",
    "spectrum": "spectrum",
    "spectrum_waterfall": "spectrum",
    "waterfall": "spectrum",
    "ocean": "ocean",
    "matrix": "ocean",
    "matrix_heatmap": "ocean",
    "policy": "ocean",
    "oscilloscope": "oscilloscope",
    "signal": "oscilloscope",
    "iq_carrier": "oscilloscope",
    "compass": "compass",
    "polar_df": "compass",
    "radiation": "compass",
    "gyro": "compass",
    "waves": "waves",
    "layers": "waves",
    "meta": "waves",
    "wire_diff": "wire_diff",
    "diff": "wire_diff",
    "wire": "wire_diff",
    "json": "wire_diff",
}


# ---------------------------------------------------------------------------
# Studio Optical Palette (Matched 1:1 with gem_graph_gallery.py)
# ---------------------------------------------------------------------------

def resolve_studio_palette(theme: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """Resolve crisp GEM Optical dark/light studio colors matching Graph Gallery."""
    t = dict(theme or {})
    bg = t.get("bg", (0.078, 0.086, 0.106))
    ink = t.get("ink", (0.94, 0.96, 0.99))
    lum = 0.299 * bg[0] + 0.587 * bg[1] + 0.114 * bg[2]
    is_light = lum > 0.60
    if is_light:
        plate = (0.975, 0.978, 0.985)
        card = (0.945, 0.952, 0.965)
        grid = (0.82, 0.84, 0.88)
        muted = (0.40, 0.44, 0.52)
        frame = (0.74, 0.77, 0.82)
    else:
        plate = (0.098, 0.110, 0.138)
        card = (0.068, 0.076, 0.098)
        grid = (0.21, 0.24, 0.31)
        muted = (0.58, 0.63, 0.72)
        frame = (0.22, 0.26, 0.34)
    return {
        "is_light": is_light,
        "bg": bg,
        "plate": plate,
        "card": card,
        "ink": ink,
        "muted": muted,
        "grid": grid,
        "frame": frame,
        "blue": (0.23, 0.51, 0.96),     # #3B82F6 GEM Blue
        "sky": (0.38, 0.70, 0.99),      # #60B2FC Light Blue
        "pink": (0.93, 0.28, 0.60),     # #EC4899 GEM Pink
        "rose": (0.98, 0.56, 0.74),     # #FA8FBD Soft Rose
        "emerald": (0.18, 0.78, 0.52),  # #2EC785 Clean / Verified
        "amber": (0.96, 0.66, 0.16),    # #F5A829 Watch / Bridge
        "crimson": (0.94, 0.27, 0.36),  # #F0455C Alert / Taint
        "white": (0.96, 0.97, 0.99),
    }


def _rounded_rect(cr: cairo.Context, x: float, y: float, w: float, h: float, r: float) -> None:
    r = max(0.0, min(r, w * 0.5, h * 0.5))
    cr.new_sub_path()
    cr.arc(x + w - r, y + r, r, -math.pi / 2, 0)
    cr.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
    cr.arc(x + r, y + h - r, r, math.pi / 2, math.pi)
    cr.arc(x + r, y + r, r, math.pi, 3 * math.pi / 2)
    cr.close_path()


def _text(
    cr: cairo.Context,
    txt: str,
    x: float,
    y: float,
    *,
    size: float = 11.0,
    bold: bool = False,
    color: tuple[float, float, float] | tuple[float, float, float, float] = (0.94, 0.96, 0.99),
    align: str = "left",
    valign: str = "baseline",
    mono: bool = False,
) -> float:
    cr.save()
    cr.select_font_face(
        "monospace" if mono else "sans-serif",
        cairo.FONT_SLANT_NORMAL,
        cairo.FONT_WEIGHT_BOLD if bold else cairo.FONT_WEIGHT_NORMAL,
    )
    cr.set_font_size(size)
    ext = cr.text_extents(txt)
    tx = x
    if align == "center":
        tx = x - (ext.width * 0.5 + ext.x_bearing)
    elif align == "right":
        tx = x - (ext.width + ext.x_bearing)
    ty = y
    if valign == "middle":
        ty = y - (ext.height * 0.5 + ext.y_bearing)
    elif valign == "top":
        ty = y - ext.y_bearing
    if len(color) == 4:
        cr.set_source_rgba(*color)
    else:
        cr.set_source_rgb(*color)
    cr.move_to(tx, ty)
    cr.show_text(txt)
    cr.restore()
    return float(ext.width)


def _fit_text(cr: cairo.Context, txt: str, max_w: float, size: float, *, bold: bool = False, mono: bool = False) -> str:
    s = str(txt or "")
    if max_w <= 12.0 or not s:
        return ""
    cr.save()
    cr.select_font_face(
        "monospace" if mono else "sans-serif",
        cairo.FONT_SLANT_NORMAL,
        cairo.FONT_WEIGHT_BOLD if bold else cairo.FONT_WEIGHT_NORMAL,
    )
    cr.set_font_size(size)
    if cr.text_extents(s).width <= max_w:
        cr.restore()
        return s
    ell = "..."
    lo, hi = 0, len(s)
    best = ""
    while lo <= hi:
        mid = (lo + hi) // 2
        cand = s[:mid].rstrip() + ell
        if cr.text_extents(cand).width <= max_w:
            best = cand
            lo = mid + 1
        else:
            hi = mid - 1
    cr.restore()
    return best or s[:1]


def _draw_pill(
    cr: cairo.Context,
    x: float,
    y: float,
    label: str,
    accent: tuple[float, float, float],
    *,
    size: float = 9.5,
    fill_alpha: float = 0.18,
    align_right: bool = False,
) -> tuple[float, float, float, float]:
    cr.save()
    cr.select_font_face("sans-serif", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
    cr.set_font_size(size)
    tw = cr.text_extents(label).width
    pw = tw + 16.0
    ph = size + 9.0
    px = (x - pw) if align_right else x
    py = y - ph * 0.5
    _rounded_rect(cr, px, py, pw, ph, ph * 0.5)
    cr.set_source_rgba(accent[0], accent[1], accent[2], fill_alpha)
    cr.fill_preserve()
    cr.set_source_rgba(accent[0], accent[1], accent[2], 0.72)
    cr.set_line_width(1.0)
    cr.stroke()
    _text(cr, label, px + pw * 0.5, y, size=size, bold=True, color=accent, align="center", valign="middle")
    cr.restore()
    return (px, py, pw, ph)


def _thermal_optical_rgb(v: float) -> tuple[float, float, float]:
    """Refined Obsidian -> Cobalt -> GEM Blue -> Cool Ice -> GEM Pink thermal ramp."""
    x = max(0.0, min(1.0, float(v)))
    stops = (
        (0.00, (0.060, 0.068, 0.092)),  # Obsidian floor
        (0.25, (0.095, 0.175, 0.365)),  # Deep cobalt
        (0.52, (0.220, 0.490, 0.945)),  # GEM Electric Blue
        (0.76, (0.660, 0.440, 0.860)),  # Optical Violet Bridge
        (0.90, (0.925, 0.282, 0.600)),  # GEM Hot Pink (Anomaly Peak)
        (1.00, (0.985, 0.760, 0.870)),  # White-Pink Saturation Core
    )
    for i in range(len(stops) - 1):
        t0, c0 = stops[i]
        t1, c1 = stops[i + 1]
        if x <= t1:
            u = (x - t0) / max(1e-6, t1 - t0)
            return (
                c0[0] + (c1[0] - c0[0]) * u,
                c0[1] + (c1[1] - c0[1]) * u,
                c0[2] + (c1[2] - c0[2]) * u,
            )
    return stops[-1][1]


def hit_test_studio_regions(x: float, y: float, regions: Sequence[Mapping[str, Any]]) -> dict[str, Any] | None:
    """Return topmost interactive hover/click region under (x, y)."""
    for reg in reversed(regions):
        kind = reg.get("kind")
        if kind == "rect":
            rx, ry, rw, rh = reg["rect"]
            if rx <= x <= rx + rw and ry <= y <= ry + rh:
                return dict(reg)
        elif kind == "circle":
            cx, cy, r = reg["circle"]
            if (x - cx) ** 2 + (y - cy) ** 2 <= r * r:
                return dict(reg)
    return None


# ---------------------------------------------------------------------------
# Crisp Ubuntu-Style Procedural Vector Squircle Icons (64px Grid + 40px Popover + 20px Bar)
# ---------------------------------------------------------------------------

def render_instrument_icon_surface(
    app_id: str,
    *,
    size: int = 58,
    scale: int = 1,
    active: bool = False,
) -> cairo.ImageSurface:
    """Render a crisp Ubuntu-style squircle vector icon for any Tracking/Projector app."""
    sc = max(1, int(scale))
    px = max(16, int(size))
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, px * sc, px * sc)
    surf.set_device_scale(float(sc), float(sc))
    cr = cairo.Context(surf)
    cr.set_antialias(cairo.ANTIALIAS_BEST)

    spec = TRACKING_APP_BY_ID.get(app_id)
    accent_name = spec.accent if spec else "blue"
    accent_map = {
        "pink": (0.93, 0.28, 0.60),
        "blue": (0.23, 0.51, 0.96),
        "emerald": (0.18, 0.78, 0.52),
        "amber": (0.96, 0.66, 0.16),
        "slate": (0.64, 0.71, 0.82),
    }
    acc = accent_map.get(accent_name, (0.23, 0.51, 0.96))
    blue = (0.23, 0.51, 0.96)
    pink = (0.93, 0.28, 0.60)
    ivory = (0.94, 0.96, 0.99)
    amber = (0.96, 0.66, 0.16)
    emerald = (0.18, 0.78, 0.52)

    pad = max(1.0, px * 0.04)
    box = px - 2.0 * pad
    rad = box * 0.23

    # Subtle obsidian bevel plate (Ubuntu / GNOME Squircle silhouette)
    _rounded_rect(cr, pad, pad, box, box, rad)
    grad = cairo.LinearGradient(pad, pad, pad, pad + box)
    grad.add_color_stop_rgba(0.0, 0.135, 0.155, 0.205, 0.98)
    grad.add_color_stop_rgba(1.0, 0.068, 0.076, 0.104, 0.98)
    cr.set_source(grad)
    cr.fill_preserve()

    # Crisp rim highlight (glows in accent color when active)
    cr.set_line_width(max(1.0, px * (0.036 if active else 0.024)))
    if active:
        cr.set_source_rgba(acc[0], acc[1], acc[2], 0.95)
    else:
        cr.set_source_rgba(acc[0], acc[1], acc[2], 0.42)
    cr.stroke()

    # Subtle top-edge inner specular sheen
    _rounded_rect(cr, pad + 1.5, pad + 1.5, box - 3.0, box * 0.44, max(1.0, rad - 1.5))
    sheen = cairo.LinearGradient(pad, pad, pad, pad + box * 0.44)
    sheen.add_color_stop_rgba(0.0, 1.0, 1.0, 1.0, 0.07)
    sheen.add_color_stop_rgba(1.0, 1.0, 1.0, 1.0, 0.0)
    cr.set_source(sheen)
    cr.fill()

    # Normalized inner drawing frame [0..1]
    m = pad + box * 0.19
    u = box * 0.62

    def X(f: float) -> float:
        return m + f * u

    def Y(f: float) -> float:
        return m + f * u

    lw = max(1.3, px * 0.042)

    if app_id == "projector":
        # Overlapping H1 Wire (Blue) + H2 AI (Pink) with bright center XOR Aperture
        _rounded_rect(cr, X(0.02), Y(0.14), u * 0.60, u * 0.56, u * 0.10)
        cr.set_source_rgba(*blue, 0.26)
        cr.fill_preserve()
        cr.set_source_rgb(*blue)
        cr.set_line_width(lw)
        cr.stroke()

        _rounded_rect(cr, X(0.38), Y(0.30), u * 0.60, u * 0.56, u * 0.10)
        cr.set_source_rgba(*pink, 0.28)
        cr.fill_preserve()
        cr.set_source_rgb(*pink)
        cr.set_line_width(lw)
        cr.stroke()

        # Glowing center intersection aperture
        _rounded_rect(cr, X(0.38), Y(0.30), u * 0.24, u * 0.40, u * 0.05)
        cr.set_source_rgba(*ivory, 0.90)
        cr.fill()

    elif app_id == "wikirace":
        # Three subway-style Wikipedia solver tracks meeting at a glowing bridge node
        ys = (0.20, 0.50, 0.80)
        cols = (blue, pink, emerald)
        for yi, col in zip(ys, cols):
            cr.set_source_rgba(*col, 0.88)
            cr.set_line_width(lw * 0.92)
            cr.move_to(X(0.08), Y(yi))
            cr.line_to(X(0.92), Y(yi))
            cr.stroke()
        for nx in (0.12, 0.50, 0.88):
            cr.set_source_rgb(*blue)
            cr.arc(X(nx), Y(0.20), u * 0.08, 0, 2 * math.pi)
            cr.fill()
        for nx in (0.12, 0.42, 0.72, 0.90):
            cr.set_source_rgb(*pink)
            cr.arc(X(nx), Y(0.50), u * 0.075, 0, 2 * math.pi)
            cr.fill()
        # Winning bidirectional bridge glow
        cr.set_source_rgb(*ivory)
        cr.arc(X(0.12), Y(0.80), u * 0.085, 0, 2 * math.pi)
        cr.fill()
        cr.set_source_rgb(*amber)
        cr.arc(X(0.52), Y(0.80), u * 0.115, 0, 2 * math.pi)
        cr.fill()
        cr.set_source_rgb(*emerald)
        cr.arc(X(0.88), Y(0.80), u * 0.095, 0, 2 * math.pi)
        cr.fill()

    elif app_id == "spectrum":
        # Upper spectral curve + lower 3-row thermal waterfall bars
        cr.move_to(X(0.04), Y(0.52))
        cr.curve_to(X(0.22), Y(0.48), X(0.28), Y(0.08), X(0.42), Y(0.14))
        cr.curve_to(X(0.56), Y(0.20), X(0.64), Y(0.44), X(0.76), Y(0.22))
        cr.curve_to(X(0.84), Y(0.08), X(0.90), Y(0.42), X(0.96), Y(0.52))
        cr.set_source_rgb(*blue)
        cr.set_line_width(lw)
        cr.stroke()
        # Waterfall strips
        for r_i, (yy, cols) in enumerate((
            (0.62, (0.18, 0.55, 0.92, 0.35, 0.85)),
            (0.75, (0.12, 0.42, 0.88, 0.25, 0.76)),
            (0.88, (0.10, 0.30, 0.70, 0.20, 0.62)),
        )):
            cw = u / 5.0
            for c_i, val in enumerate(cols):
                cr.set_source_rgb(*_thermal_optical_rgb(val))
                _rounded_rect(cr, X(c_i * 0.20 + 0.01), Y(yy), cw * 0.88, u * 0.10, u * 0.025)
                cr.fill()

    elif app_id == "ocean":
        # 4x4 2D anomaly heatmap with vertical hot column + horizontal shock row
        cell = u / 4.0
        for r in range(4):
            for c in range(4):
                is_col = (c == 2)
                is_row = (r == 1)
                if is_col and is_row:
                    col = ivory
                elif is_col or is_row:
                    col = pink
                elif (r + c) % 3 == 0:
                    col = blue
                else:
                    col = (0.15, 0.19, 0.27)
                cr.set_source_rgba(*col, 0.92)
                _rounded_rect(cr, X(c * 0.25 + 0.02), Y(r * 0.25 + 0.02), cell * 0.84, cell * 0.84, u * 0.04)
                cr.fill()

    elif app_id == "oscilloscope":
        # Crisp waveform trace with glowing emerald/pink markers
        cr.set_source_rgba(*ivory, 0.18)
        cr.set_line_width(max(0.8, lw * 0.45))
        cr.move_to(X(0.02), Y(0.50))
        cr.line_to(X(0.98), Y(0.50))
        cr.stroke()

        pts = ((0.04, 0.68), (0.24, 0.32), (0.46, 0.62), (0.68, 0.18), (0.94, 0.40))
        cr.set_source_rgb(*emerald)
        cr.set_line_width(lw)
        cr.move_to(X(pts[0][0]), Y(pts[0][1]))
        for px_f, py_f in pts[1:]:
            cr.line_to(X(px_f), Y(py_f))
        cr.stroke()
        for px_f, py_f in (pts[1], pts[3]):
            cr.set_source_rgb(*pink)
            cr.arc(X(px_f), Y(py_f), u * 0.095, 0, 2 * math.pi)
            cr.fill()

    elif app_id == "compass":
        # Aviation DF compass ring + 45 deg glowing needle
        cx, cy, rr = X(0.50), Y(0.50), u * 0.44
        cr.set_source_rgba(*ivory, 0.26)
        cr.set_line_width(lw * 0.85)
        cr.arc(cx, cy, rr, 0, 2 * math.pi)
        cr.stroke()
        # Crosshair ticks
        for ang in (0, 90, 180, 270):
            rad_a = math.radians(ang)
            cr.move_to(cx + math.cos(rad_a) * rr * 0.78, cy + math.sin(rad_a) * rr * 0.78)
            cr.line_to(cx + math.cos(rad_a) * rr * 1.04, cy + math.sin(rad_a) * rr * 1.04)
        cr.stroke()
        # 45 deg bearing needle
        ang = math.radians(-45)
        cr.set_source_rgb(*amber)
        cr.set_line_width(lw * 1.1)
        cr.move_to(cx, cy)
        cr.line_to(cx + math.cos(ang) * rr * 0.84, cy + math.sin(ang) * rr * 0.84)
        cr.stroke()
        cr.set_source_rgb(*pink)
        cr.arc(cx + math.cos(ang) * rr * 0.84, cy + math.sin(ang) * rr * 0.84, u * 0.09, 0, 2 * math.pi)
        cr.fill()

    elif app_id == "waves":
        # 5-Layer Telemetry stack bars + status pills
        widths = (0.90, 0.72, 0.82, 0.56, 0.94)
        cols = (blue, blue, ivory, pink, emerald)
        for idx, (wf, col) in enumerate(zip(widths, cols)):
            yy = 0.08 + idx * 0.19
            cr.set_source_rgba(*col, 0.90)
            _rounded_rect(cr, X(0.05), Y(yy), u * wf * 0.88, u * 0.12, u * 0.05)
            cr.fill()

    elif app_id == "wire_diff":
        # Split Raw vs Clean AI side-by-side panes
        _rounded_rect(cr, X(0.03), Y(0.08), u * 0.42, u * 0.84, u * 0.08)
        cr.set_source_rgba(*ivory, 0.16)
        cr.fill_preserve()
        cr.set_source_rgba(*ivory, 0.45)
        cr.set_line_width(lw * 0.75)
        cr.stroke()

        _rounded_rect(cr, X(0.55), Y(0.08), u * 0.42, u * 0.84, u * 0.08)
        cr.set_source_rgba(*blue, 0.24)
        cr.fill_preserve()
        cr.set_source_rgb(*blue)
        cr.set_line_width(lw * 0.85)
        cr.stroke()

        for row_y in (0.28, 0.48, 0.68):
            cr.set_source_rgba(*ivory, 0.55)
            cr.set_line_width(lw * 0.65)
            cr.move_to(X(0.11), Y(row_y))
            cr.line_to(X(0.37), Y(row_y))
            cr.stroke()
            cr.set_source_rgb(*pink if row_y == 0.48 else ivory)
            cr.move_to(X(0.63), Y(row_y))
            cr.line_to(X(0.89), Y(row_y))
            cr.stroke()

    else:
        # Apps Launcher 3x3 Ubuntu grid glyph
        dot = u * 0.20
        for r in range(3):
            for c in range(3):
                cr.set_source_rgb(*(pink if (r == 1 and c == 1) else (blue if c == 0 else ivory)))
                _rounded_rect(cr, X(c * 0.36 + 0.04), Y(r * 0.36 + 0.04), dot, dot, dot * 0.32)
                cr.fill()

    return surf


# ---------------------------------------------------------------------------
# Shared Studio Outer Frame (Graphs-Grade Margin, Rounded Plate, Title & Badge)
# ---------------------------------------------------------------------------

def _begin_studio_plate(
    cr: cairo.Context,
    width: int,
    height: int,
    *,
    title: str,
    subtitle: str,
    badge_text: str = "",
    badge_color: tuple[float, float, float] | None = None,
    theme: Mapping[str, Any] | None = None,
    font_scale: float = 1.0,
) -> tuple[dict[str, Any], float, float, float, float]:
    """Paint the full-bleed studio backdrop, rounded plate card, header, and return inner content box."""
    pal = resolve_studio_palette(theme)
    w = max(320.0, float(width))
    h = max(220.0, float(height))
    fs = max(0.82, min(1.35, float(font_scale)))

    # Outer canvas backdrop
    cr.set_source_rgb(*pal["bg"])
    cr.rectangle(0, 0, w, h)
    cr.fill()

    # Main studio plate card
    pad = 14.0
    px, py, pw, ph = pad, pad, w - 2.0 * pad, h - 2.0 * pad
    _rounded_rect(cr, px, py, pw, ph, 12.0)
    cr.set_source_rgb(*pal["plate"])
    cr.fill_preserve()
    cr.set_source_rgba(*pal["frame"], 0.72)
    cr.set_line_width(1.0)
    cr.stroke()

    # Header block
    hx = px + 18.0
    hy = py + 24.0
    _text(cr, title, hx, hy, size=14.0 * fs, bold=True, color=pal["ink"])
    _text(cr, _fit_text(cr, subtitle, pw - 220.0, 10.2 * fs), hx, hy + 17.0 * fs, size=10.2 * fs, color=pal["muted"])
    if badge_text:
        _draw_pill(cr, px + pw - 18.0, hy + 4.0, badge_text, badge_color or pal["blue"], size=9.5 * fs, align_right=True)

    # Subtle divider below header
    div_y = py + 52.0 * fs
    cr.set_source_rgba(*pal["grid"], 0.45)
    cr.set_line_width(1.0)
    cr.move_to(px + 16.0, div_y)
    cr.line_to(px + pw - 16.0, div_y)
    cr.stroke()

    return pal, px + 18.0, div_y + 14.0, pw - 36.0, max(100.0, (py + ph - 16.0) - (div_y + 14.0))


def _draw_subcard(
    cr: cairo.Context,
    x: float,
    y: float,
    w: float,
    h: float,
    pal: Mapping[str, Any],
    *,
    accent: tuple[float, float, float] | None = None,
) -> None:
    _rounded_rect(cr, x, y, w, h, 10.0)
    cr.set_source_rgb(*pal["card"])
    cr.fill_preserve()
    if accent is not None:
        cr.set_source_rgba(accent[0], accent[1], accent[2], 0.48)
    else:
        cr.set_source_rgba(*pal["frame"], 0.65)
    cr.set_line_width(1.0)
    cr.stroke()


# ---------------------------------------------------------------------------
# Instrument 1: Full-Bleed GEM Projector (Fig 3.2 + Fig 5.3 + 16-Op + M1/M2 + 3-Stream)
# ---------------------------------------------------------------------------

def render_studio_projector_cairo(
    cr: cairo.Context,
    width: int,
    height: int,
    *,
    projector: Mapping[str, Any] | None,
    xray: Mapping[str, Any] | None = None,
    rubberbox: Mapping[str, Any] | None = None,
    theme: Mapping[str, Any] | None = None,
    font_scale: float = 1.0,
    hit_regions: list[dict[str, Any]] | None = None,
) -> None:
    """Full-bleed studio plate unifying Fig 3.2/5.3 Projector, 16-Op Bit-Planes, M1/M2, & 3-Stream X-Ray."""
    fs = max(0.82, min(1.35, float(font_scale)))
    proj = dict(projector or {})
    pmode = proj.get("compositing_mode") or {"id": 3, "isa": "MD_XOR", "label": "3: XOR Diff"}
    alg = proj.get("bitplane_algebra") or {}
    alg_sel = alg.get("selected") or {"opcode": 6, "name": "S_XOR_D", "expr": "H1 XOR H2", "role": "Symmetric Discordance"}
    alg_m = alg.get("metrics") or {}
    hyst = proj.get("hysteresis") or {}
    d_sl = proj.get("disjoint_dom_slice") or {}
    handles = proj.get("handles") or {}
    h1 = handles.get("H1_scrn_area") or {}
    h2 = handles.get("H2_draw_area") or {}
    ap = handles.get("work_area_aperture") or {}

    subj = str(proj.get("subject") or "Awaiting live browser wave")
    wid = str(proj.get("wave_id") or "STANDBY")
    st_hyst = str(hyst.get("state") or "CALM")
    badge_col = resolve_studio_palette(theme)["pink"] if "SHOCK" in st_hyst or "ALERT" in st_hyst else resolve_studio_palette(theme)["blue"]

    pal, cx, cy, cw, ch = _begin_studio_plate(
        cr,
        width,
        height,
        title=f"GEM Projector  ·  {subj}",
        subtitle=f"{wid}  |  Mode {pmode.get('id', 3)}: {pmode.get('label', 'XOR Diff')}  |  Op {alg_sel.get('opcode', 6)}: {alg_sel.get('expr', 'H1 XOR H2')}  |  {proj.get('compositing_focus') or 'Track a subject or run WikiRace to project live'}",
        badge_text=f"M1/M2: {st_hyst}",
        badge_color=badge_col,
        theme=theme,
        font_scale=fs,
    )

    # ---- Top Band (~25%): H1 Wire Elastic Aperture & Surgical Disjoint Clean DOM Spans ----
    top_h = max(68.0, min(114.0, ch * 0.25))
    _draw_subcard(cr, cx, cy, cw, top_h, pal, accent=pal["blue"])
    _text(cr, "H1 Wire  ->  Elastic Aperture  ->  Clean DOM Spans", cx + 14.0, cy + 18.0, size=10.4 * fs, bold=True, color=pal["sky"])
    kept_pct = float(d_sl.get("clean_retention_pct") or 100.0)
    cut_pct = float(d_sl.get("quarantined_pct") or 0.0)
    raw_b = int(h1.get("raw_bytes") or 0)
    dig_b = int(h2.get("digested_bytes") or 0)
    _text(
        cr,
        f"Raw {raw_b:,}B -> AI {dig_b:,}B  |  Kept {kept_pct:.1f}%  |  Cut {cut_pct:.1f}% ({d_sl.get('tainted_block_count', 0)} blk)  |  Disjoint={d_sl.get('disjoint_ok', True)}",
        cx + cw - 14.0,
        cy + 18.0,
        size=9.0 * fs,
        color=pal["muted"],
        align="right",
        mono=True,
    )

    # Visual horizontal wire span ribbon
    bx, by, bw, bh = cx + 14.0, cy + 28.0, cw - 28.0, max(20.0, top_h - 50.0)
    _rounded_rect(cr, bx, by, bw, bh, 6.0)
    cr.set_source_rgba(*pal["grid"], 0.28)
    cr.fill()

    total_len = max(1, int(d_sl.get("total_chars") or raw_b or 1))
    clean_spans = list(d_sl.get("clean_spans") or [])
    taint_blocks = list(d_sl.get("tainted_blocks") or [])
    if clean_spans or taint_blocks:
        for sp in clean_spans[:24]:
            s0 = max(0.0, min(1.0, float(sp.get("start") or 0) / total_len))
            s1 = max(s0 + 0.006, min(1.0, float(sp.get("end") or 0) / total_len))
            sx, sw = bx + s0 * bw, max(3.0, (s1 - s0) * bw)
            _rounded_rect(cr, sx, by + 2.0, sw, bh - 4.0, 4.0)
            cr.set_source_rgba(*pal["emerald"], 0.78)
            cr.fill()
            if hit_regions is not None:
                hit_regions.append({
                    "kind": "rect",
                    "rect": (sx, by, sw, bh),
                    "title": f"Clean DOM Span ({sp.get('length', 0)} chars)",
                    "detail": f"Disjoint untainted interval [{sp.get('start')}..{sp.get('end')}] passed cleanly to H2 AI.",
                })
        for tb in taint_blocks[:24]:
            s0 = max(0.0, min(1.0, float(tb.get("start") or 0) / total_len))
            s1 = max(s0 + 0.008, min(1.0, float(tb.get("end") or 0) / total_len))
            tx, tw = bx + s0 * bw, max(4.0, (s1 - s0) * bw)
            _rounded_rect(cr, tx, by + 2.0, tw, bh - 4.0, 4.0)
            cr.set_source_rgba(*pal["pink"], 0.92)
            cr.fill()
            if hit_regions is not None:
                hit_regions.append({
                    "kind": "rect",
                    "rect": (tx, by, tw, bh),
                    "title": f"Quarantined Block ({tb.get('kind', 'hidden/taint')})",
                    "detail": f"Subtracted before AI digestion: [{tb.get('start')}..{tb.get('end')}] ({tb.get('length', 0)} chars).",
                })
    else:
        _rounded_rect(cr, bx + 2.0, by + 2.0, bw - 4.0, bh - 4.0, 5.0)
        cr.set_source_rgba(*pal["emerald"], 0.30)
        cr.fill()
        _text(cr, "Clean continuous wire membrane (awaiting live wave or taint blocks)", bx + bw * 0.5, by + bh * 0.5, size=9.6 * fs, color=pal["muted"], align="center", valign="middle")

    # Elastic Aperture gold bracket overlay [start_frac .. end_frac]
    ap0 = max(0.0, min(1.0, float(ap.get("start_frac") or 0.0)))
    ap1 = max(ap0 + 0.02, min(1.0, float(ap.get("end_frac") or 1.0)))
    ax0, aw0 = bx + ap0 * bw, (ap1 - ap0) * bw
    _rounded_rect(cr, ax0, by - 3.0, aw0, bh + 6.0, 7.0)
    cr.set_source_rgba(*pal["amber"], 0.92)
    cr.set_line_width(1.8)
    cr.stroke()
    _text(cr, f"Aperture [{ap0:.2f} .. {ap1:.2f}]", ax0 + 6.0, by + bh + 15.0, size=8.8 * fs, bold=True, color=pal["amber"], mono=True)
    _text(cr, f"Verdict: {d_sl.get('slice_verdict', 'READY')}", bx + bw, by + bh + 15.0, size=8.8 * fs, color=pal["emerald"], align="right", mono=True)

    # Register full H1 Wire Aperture track bounds for interactive graf_rubberbox drag!
    if hit_regions is not None:
        hit_regions.append({
            "kind": "rect",
            "role": "aperture_track",
            "rect": (bx, by, bw, bh),
            "title": "H1 Elastic Aperture Track (Drag to slice)",
            "detail": f"Click and drag horizontally (graf_rubberbox) to sculpt work_area [{ap0:.2f} .. {ap1:.2f}].",
        })

    # Live graf_rubberbox interactive selection overlay (glowing dashed Pink/Amber drag frame)
    if isinstance(rubberbox, Mapping) and rubberbox.get("active") and rubberbox.get("rect"):
        rrx, rry, rrw, rrh = (float(v) for v in rubberbox["rect"])
        cr.save()
        _rounded_rect(cr, rrx, rry, max(4.0, rrw), max(4.0, rrh), 5.0)
        cr.set_source_rgba(*pal["pink"], 0.16)
        cr.fill_preserve()
        cr.set_dash([5.0, 3.0])
        cr.set_source_rgba(*pal["pink"], 0.96)
        cr.set_line_width(1.8)
        cr.stroke()
        sf = float(rubberbox.get("start_frac") or 0.0)
        ef = float(rubberbox.get("end_frac") or 1.0)
        _draw_pill(cr, rrx + max(4.0, rrw) * 0.5, max(by - 10.0, rry - 10.0), f"RUBBERBOX [{sf:.2f}..{ef:.2f}]", pal["pink"], size=8.4 * fs)
        cr.restore()

    # ---- Lower Row (~70%): Left = 16-Op Bit-Plane Matrix | Right = M1/M2 Hysteresis + 3-Stream X-Ray ----
    gap = 12.0
    ly = cy + top_h + gap
    lh = max(120.0, ch - top_h - gap)
    left_w = cw * 0.58 - gap * 0.5
    right_w = cw - left_w - gap
    rx = cx + left_w + gap

    # Left Subcard: 16-Op Bit-Plane Boolean Matrix
    _draw_subcard(cr, cx, ly, left_w, lh, pal, accent=pal["pink"])
    _text(
        cr,
        f"16-Op Bit-Plane Algebra  ·  Op {alg_sel.get('opcode', 6)}: {alg_sel.get('expr', 'H1 XOR H2')}",
        cx + 14.0,
        ly + 20.0,
        size=10.8 * fs,
        bold=True,
        color=pal["rose"],
    )
    _text(cr, str(alg_sel.get("role") or "Symmetric 2D Discordance"), cx + left_w - 14.0, ly + 20.0, size=9.2 * fs, color=pal["muted"], align="right")

    channels = list(alg.get("channels") or ["TX", "HTML", "API", "ASSET", "3P", "TAINT", "AI", "XRAY"])
    sel_mask = list(alg_sel.get("mask") or [])
    h1_mask = list(alg.get("h1_wire_mask") or [])
    h2_mask = list(alg.get("h2_ai_mask") or [])
    n_cols = max(1, len(channels))
    n_rows = max(1, min(12, len(sel_mask))) if sel_mask else 6
    disp_sel = sel_mask[-n_rows:] if sel_mask else [[0] * n_cols for _ in range(n_rows)]
    disp_h1 = h1_mask[-n_rows:] if h1_mask else [[0] * n_cols for _ in range(n_rows)]
    disp_h2 = h2_mask[-n_rows:] if h2_mask else [[0] * n_cols for _ in range(n_rows)]

    gx, gy = cx + 16.0, ly + 46.0
    gw = left_w - 32.0
    gh = max(60.0, lh - 92.0)
    cell_w = gw / n_cols
    cell_h = gh / n_rows

    for c_i, ch_name in enumerate(channels):
        _text(cr, ch_name, gx + (c_i + 0.5) * cell_w, gy - 8.0, size=9.0 * fs, bold=True, color=pal["muted"], align="center", mono=True)

    for r_i in range(n_rows):
        row_sel = disp_sel[r_i]
        row_h1 = disp_h1[r_i] if r_i < len(disp_h1) else [0] * n_cols
        row_h2 = disp_h2[r_i] if r_i < len(disp_h2) else [0] * n_cols
        for c_i in range(n_cols):
            bit = int(row_sel[c_i]) if c_i < len(row_sel) else 0
            b1 = int(row_h1[c_i]) if c_i < len(row_h1) else 0
            b2 = int(row_h2[c_i]) if c_i < len(row_h2) else 0
            cx0 = gx + c_i * cell_w + 2.0
            cy0 = gy + r_i * cell_h + 2.0
            cw0 = max(4.0, cell_w - 4.0)
            ch0 = max(4.0, cell_h - 4.0)
            _rounded_rect(cr, cx0, cy0, cw0, ch0, 4.0)
            if bit:
                if b1 and b2:
                    ccol, tag = pal["emerald"], "CORROBORATED (H1 & H2)"
                elif b1 and not b2:
                    ccol, tag = pal["amber"], "BLIND-SPOT (H1 & ~H2)"
                elif (not b1) and b2:
                    ccol, tag = pal["pink"], "HALLUCINATION (~H1 & H2)"
                else:
                    ccol, tag = pal["blue"], "ACTIVE BIT"
                cr.set_source_rgba(*ccol, 0.88)
                cr.fill()
            else:
                tag = "QUIET (0)"
                cr.set_source_rgba(*pal["grid"], 0.22)
                cr.fill_preserve()
                cr.set_source_rgba(*pal["grid"], 0.45)
                cr.set_line_width(0.8)
                cr.stroke()
            if hit_regions is not None:
                hit_regions.append({
                    "kind": "rect",
                    "rect": (cx0, cy0, cw0, ch0),
                    "title": f"Row {r_i + 1} · {channels[c_i]} · {tag}",
                    "detail": f"H1 Wire={b1} | H2 AI={b2} | Op {alg_sel.get('opcode', 6)} Result={bit}",
                })

    # Footer metrics strip inside Bit-Plane card
    fy = ly + lh - 18.0
    _text(
        cr,
        f"Core(1)={alg_m.get('corroborated_count', 0)}   Blind-Spot(2)={alg_m.get('blind_spot_count', 0)}   "
        f"Halluc(4)={alg_m.get('hallucination_count', 0)}   XOR(6)={alg_m.get('discordance_count', 0)}   |   "
        f"IoU={float(alg_m.get('iou_jaccard') or 1.0):.2f}  Sound={float(alg_m.get('precision_soundness') or 1.0):.2f}  Cov={float(alg_m.get('recall_coverage') or 1.0):.2f}",
        cx + 16.0,
        fy,
        size=9.2 * fs,
        color=pal["ink"],
        mono=True,
    )

    # Right-Top Subcard: Dual-Box MU_M1 / MU_M2 Hysteresis Watcher
    rt_h = max(72.0, lh * 0.42)
    _draw_subcard(cr, rx, ly, right_w, rt_h, pal, accent=pal["emerald"])
    _text(cr, "Dual-Box Hysteresis (MU_M1 / MU_M2)", rx + 14.0, ly + 20.0, size=10.5 * fs, bold=True, color=pal["ink"])
    fsm_txt = f"{hyst.get('pre_state', 'CALM')} -> {hyst.get('state', 'CALM')}"
    _text(cr, fsm_txt, rx + right_w - 14.0, ly + 20.0, size=9.2 * fs, bold=True, color=badge_col, align="right", mono=True)

    # Nested M2 outer shock box + M1 inner recovery band + live dot
    bx0, by0 = rx + 16.0, ly + 32.0
    bw0, bh0 = right_w - 32.0, max(34.0, rt_h - 62.0)
    _rounded_rect(cr, bx0, by0, bw0, bh0, 8.0)
    cr.set_source_rgba(*pal["pink"], 0.08)
    cr.fill_preserve()
    cr.set_source_rgba(*pal["pink"], 0.65)
    cr.set_line_width(1.2)
    cr.stroke()
    m2_v = hyst.get("m2_outer") if hyst.get("m2_outer") is not None else hyst.get("m2_fence", 0.30)
    m2_f = float(m2_v[1] if isinstance(m2_v, (list, tuple)) and len(m2_v) >= 2 else (m2_v or 0.30))
    _text(cr, f"M2 Fence >= {m2_f:.2f}", bx0 + 8.0, by0 + 13.0, size=8.4 * fs, color=pal["rose"], mono=True)

    # Inner M1 recovery band
    m1_w, m1_h = bw0 * 0.56, bh0 * 0.54
    m1_x, m1_y = bx0 + (bw0 - m1_w) * 0.5, by0 + (bh0 - m1_h) * 0.5 + 3.0
    _rounded_rect(cr, m1_x, m1_y, m1_w, m1_h, 6.0)
    cr.set_source_rgba(*pal["emerald"], 0.14)
    cr.fill_preserve()
    cr.set_source_rgba(*pal["emerald"], 0.78)
    cr.set_line_width(1.2)
    cr.stroke()
    m1_eps_raw = hyst.get("m1_eps")
    if m1_eps_raw is None:
        m1b = hyst.get("m1_band")
        m1_eps_val = abs(float(m1b[1]) - float(m1b[0])) * 0.5 if isinstance(m1b, (list, tuple)) and len(m1b) >= 2 else 0.05
    else:
        m1_eps_val = float(m1_eps_raw)
    _text(cr, f"M1 +/-{m1_eps_val:.2f}", m1_x + 6.0, m1_y + m1_h * 0.5, size=8.3 * fs, color=pal["emerald"], valign="middle", mono=True)

    # Live hysteresis marker dot
    dot_frac = 0.50 if st_hyst in ("CALM", "RECOVERED") else (0.76 if "WATCH" in st_hyst else 0.90)
    dot_x = bx0 + bw0 * dot_frac
    dot_y = m1_y + m1_h * 0.5
    dot_col = pal["emerald"] if st_hyst in ("CALM", "RECOVERED") else (pal["amber"] if "WATCH" in st_hyst else pal["pink"])
    cr.set_source_rgba(*dot_col, 0.25)
    cr.arc(dot_x, dot_y, 9.0, 0, 2 * math.pi)
    cr.fill()
    cr.set_source_rgb(*dot_col)
    cr.arc(dot_x, dot_y, 4.8, 0, 2 * math.pi)
    cr.fill()
    _text(
        cr,
        f"Alarms={hyst.get('alarm_count', 0)}  Recoveries={hyst.get('recovery_count', 0)}  ChatterCut={hyst.get('chatter_suppressed_count', 0)}",
        rx + 14.0,
        ly + rt_h - 10.0,
        size=8.8 * fs,
        color=pal["muted"],
        mono=True,
    )

    # Right-Bottom Subcard: Unified H2 AI & 3-Stream Grounding Verdict (Replaces duplicate xray_canvas!)
    rb_y = ly + rt_h + gap
    rb_h = max(84.0, lh - rt_h - gap)
    _draw_subcard(cr, rx, rb_y, right_w, rb_h, pal, accent=pal["blue"])
    _text(cr, "H2 AI Belief & 3-Stream Grounding", rx + 14.0, rb_y + 20.0, size=10.5 * fs, bold=True, color=pal["sky"])

    s1 = (xray or {}).get("stream1_projection") or {}
    s3 = (xray or {}).get("stream3_emergent_xray") or {}
    fid = float(s3.get("grounding_fidelity_pct") if s3.get("grounding_fidelity_pct") is not None else 100.0)
    ungr = int(s3.get("ungrounded_count") or 0)
    ver_c = int(s3.get("verified_count") or 0)
    tot_a = int(s3.get("total_atoms") or 0)
    drift_st = str(s3.get("drift_status") or "READY")
    d_col = pal["emerald"] if drift_st == "SYNCED" else (pal["crimson"] if "HALLUC" in drift_st or "CONTAIN" in drift_st else pal["amber"])
    _draw_pill(cr, rx + right_w - 14.0, rb_y + 16.0, drift_st, d_col, size=8.6 * fs, align_right=True)

    # Fidelity horizontal meter
    mx, my, mw, mh = rx + 14.0, rb_y + 36.0, right_w - 28.0, 12.0
    _rounded_rect(cr, mx, my, mw, mh, 6.0)
    cr.set_source_rgba(*pal["grid"], 0.35)
    cr.fill()
    _rounded_rect(cr, mx, my, max(6.0, mw * max(0.0, min(1.0, fid / 100.0))), mh, 6.0)
    cr.set_source_rgb(*(pal["emerald"] if ungr == 0 else pal["pink"]))
    cr.fill()

    model_nm = str(s1.get("model") or h2.get("model") or "gem-projector-0tok")
    a_val = s1.get("a_tau") if s1.get("a_tau") is not None else h2.get("a_tau", "-")
    p4_val = float(s1.get("phi4") if s1.get("phi4") is not None else (h2.get("phi4") or 0.0))
    rows_info = (
        f"Model:    {model_nm}",
        f"Support:  A_tau={a_val}   Phi_4={p4_val:.4f}   Fidelity={fid:.1f}%",
        f"Atoms:    {ver_c}/{tot_a} verified on wire   |   {ungr} ungrounded",
        f"Headline: {_fit_text(cr, str(s1.get('headline') or 'Click Options -> Project 3-Stream for live LLM check'), mw - 60.0, 9.0 * fs)}",
        f"SHA-384:  {str(proj.get('projector_sha384') or '')[:20]}",
    )
    for idx_r, line in enumerate(rows_info):
        yy = my + 28.0 + idx_r * (15.5 * fs)
        if yy < rb_y + rb_h - 6.0:
            _text(cr, line, mx, yy, size=9.0 * fs, color=pal["ink"] if idx_r < 3 else pal["muted"], mono=(idx_r != 3))

    if hit_regions is not None:
        hit_regions.append({
            "kind": "rect",
            "rect": (rx, rb_y, right_w, rb_h),
            "title": f"H2 AI Belief ({model_nm})",
            "detail": f"Grounding {fid:.1f}% ({ver_c}/{tot_a} verified, {ungr} ungrounded) | A_tau={a_val} | Phi_4={p4_val:.4f}",
        })


# ---------------------------------------------------------------------------
# Instrument 2: Full-Bleed Studio WikiRace 3-Solver Interactive Graph
# ---------------------------------------------------------------------------

def render_studio_wikirace_cairo(
    cr: cairo.Context,
    width: int,
    height: int,
    *,
    report: Mapping[str, Any] | None,
    theme: Mapping[str, Any] | None = None,
    font_scale: float = 1.0,
    hit_regions: list[dict[str, Any]] | None = None,
) -> None:
    """Full-bleed 3-lane interactive Wikipedia graph race with zero clipped titles & clickable nodes."""
    fs = max(0.82, min(1.35, float(font_scale)))
    rep = dict(report or {})
    start_t = str(rep.get("start") or "Bell P-59 Airacomet")
    target_t = str(rep.get("target") or "Commodore 64")
    best_h = rep.get("shortest_hops_found")
    fastest = str(rep.get("fastest_algorithm") or "")
    api_c = int(rep.get("api_calls_total") or 0)
    el_ms = float(rep.get("total_elapsed_ms") or 0.0)

    pal_tmp = resolve_studio_palette(theme)
    badge_txt = f"WIN · {best_h} HOPS" if best_h is not None else "READY TO RACE"
    badge_col = pal_tmp["emerald"] if best_h is not None else pal_tmp["blue"]

    pal, cx, cy, cw, ch = _begin_studio_plate(
        cr,
        width,
        height,
        title=f"WikiRace Lab  ·  {start_t}  ->  {target_t}",
        subtitle=(
            f"Fastest: {fastest or 'pending'}  |  {api_c} MediaWiki API calls  |  {el_ms:.0f} ms  |  Click any article pill to open live in GEM Browser"
            if rep
            else "Enter any Start and Target Wikipedia articles in the top bar and click Race to compare 3 graph solvers live."
        ),
        badge_text=badge_txt,
        badge_color=badge_col,
        theme=theme,
        font_scale=fs,
    )

    if not rep:
        # Clean empty-state 3-card preview explaining the 3 solvers
        previews = (
            ("1. Naive 1-Way Baseline", pal["blue"], "Greedy first-12 links per page. Exposes disambiguation and hub gravity traps."),
            ("2. Hub-A* + Category + Kloster A_tau", pal["pink"], "Diverge -> Crystallize heuristic using super-hubs, category LCA, and Phi_4 sharpness."),
            ("3. Bidirectional Meet-in-the-Middle", pal["emerald"], "Expands forward N+(s) and backward linkshere N-(t) simultaneously -> O(2 * b^(d/2))."),
        )
        gap = 12.0
        lane_h = (ch - 2.0 * gap) / 3.0
        for idx, (nm, col, desc) in enumerate(previews):
            ly = cy + idx * (lane_h + gap)
            _draw_subcard(cr, cx, ly, cw, lane_h, pal, accent=col)
            _rounded_rect(cr, cx + 1.0, ly + 10.0, 4.0, lane_h - 20.0, 2.0)
            cr.set_source_rgb(*col)
            cr.fill()
            _text(cr, nm, cx + 22.0, ly + lane_h * 0.40, size=12.0 * fs, bold=True, color=col)
            _text(cr, desc, cx + 22.0, ly + lane_h * 0.68, size=10.2 * fs, color=pal["muted"])
        return

    algos = rep.get("algorithms") or {}
    lane_specs = (
        ("naive_1way", "1. Naive 1-Way Baseline", pal["blue"]),
        ("hub_astar_kloster", "2. Hub-A* + Category + Kloster A_tau", pal["pink"]),
        ("bidirectional_meet", "3. Bidirectional Meet-in-the-Middle", pal["emerald"]),
    )
    gap = 8.0 if ch < 340.0 else 12.0
    lane_h = max(64.0, (ch - 2.0 * gap) / 3.0)

    for idx, (key, label, col) in enumerate(lane_specs):
        r = algos.get(key) or {}
        ly = cy + idx * (lane_h + gap)
        won = bool(r.get("won"))
        _draw_subcard(cr, cx, ly, cw, lane_h, pal, accent=(pal["emerald"] if won else col))

        # Left status bar
        _rounded_rect(cr, cx + 1.0, ly + 10.0, 4.0, lane_h - 20.0, 2.0)
        cr.set_source_rgb(*(pal["emerald"] if won else col))
        cr.fill()

        # Top lane header row
        _text(cr, label, cx + 18.0, ly + 22.0, size=11.4 * fs, bold=True, color=(pal["emerald"] if won else col))
        hops_c = int(r.get("hops_count") or 0)
        el = float(r.get("elapsed_ms") or 0.0)
        exp_n = int(r.get("nodes_expanded") or 0)
        meta_parts = [f"{el:.0f} ms", f"{exp_n} expanded"]
        if r.get("mean_phi4") is not None:
            meta_parts.append(f"mean Phi_4={float(r['mean_phi4']):.3f}")
        if r.get("speedup_factor"):
            meta_parts.append(f"{float(r['speedup_factor']):,.0f}x vs 1-way")
        _text(cr, "  ·  ".join(meta_parts), cx + cw - 126.0, ly + 22.0, size=9.4 * fs, color=pal["muted"], align="right", mono=True)
        _draw_pill(
            cr,
            cx + cw - 14.0,
            ly + 19.0,
            f"WIN · {hops_c}H" if won else f"CAP · {hops_c}H",
            pal["emerald"] if won else pal["amber"],
            size=8.8 * fs,
            align_right=True,
        )

        # Interactive Node-Link Graph across the lane body
        path = list(r.get("path") or [])
        hops_list = list(r.get("hops") or [])
        bridge = str(r.get("bridge_node") or "")
        if not path:
            continue

        n_nodes = len(path)
        pad_x = 24.0
        track_x0 = cx + pad_x
        track_w = max(120.0, cw - 2.0 * pad_x)
        node_y = ly + lane_h * 0.60
        pill_h = max(26.0, min(32.0, lane_h * 0.30))
        max_pill_w = min(210.0, (track_w - max(0, n_nodes - 1) * 18.0) / max(1, n_nodes))

        # Compute evenly spaced pill centers
        centers: list[float] = []
        if n_nodes == 1:
            centers = [track_x0 + track_w * 0.5]
        else:
            usable_span = max(40.0, track_w - max_pill_w)
            step = usable_span / (n_nodes - 1)
            for ni in range(n_nodes):
                centers.append(track_x0 + max_pill_w * 0.5 + ni * step)

        # Draw edges with arrowheads first
        for ni in range(n_nodes - 1):
            x1 = centers[ni] + max_pill_w * 0.48
            x2 = centers[ni + 1] - max_pill_w * 0.48
            if x2 > x1 + 4.0:
                cr.set_source_rgba(*col, 0.62)
                cr.set_line_width(1.8)
                cr.move_to(x1, node_y)
                cr.line_to(x2 - 4.0, node_y)
                cr.stroke()
                # Arrowhead
                cr.move_to(x2, node_y)
                cr.line_to(x2 - 6.0, node_y - 3.5)
                cr.line_to(x2 - 6.0, node_y + 3.5)
                cr.close_path()
                cr.fill()

        # Draw spacious rounded article pills
        for ni, title_txt in enumerate(path):
            nx = centers[ni]
            is_start = (ni == 0)
            is_target = (ni == n_nodes - 1 and won)
            is_bridge = bool(bridge and title_txt.lower() == bridge.lower() and not is_start and not is_target)
            is_trap = (ni == n_nodes - 1 and not won)

            if is_target:
                ncol, fill_a = pal["emerald"], 0.24
            elif is_bridge:
                ncol, fill_a = pal["amber"], 0.26
            elif is_trap:
                ncol, fill_a = pal["crimson"], 0.20
            elif is_start:
                ncol, fill_a = pal["white"], 0.12
            else:
                ncol, fill_a = col, 0.16

            pw_i = max(68.0, min(max_pill_w, max_pill_w * 0.94))
            px0 = nx - pw_i * 0.5
            py0 = node_y - pill_h * 0.5

            if is_bridge or is_target:
                _rounded_rect(cr, px0 - 2.0, py0 - 2.0, pw_i + 4.0, pill_h + 4.0, pill_h * 0.5 + 2.0)
                cr.set_source_rgba(*ncol, 0.22)
                cr.fill()

            _rounded_rect(cr, px0, py0, pw_i, pill_h, pill_h * 0.5)
            cr.set_source_rgba(*ncol, fill_a)
            cr.fill_preserve()
            cr.set_source_rgba(*ncol, 0.85)
            cr.set_line_width(1.3 if (is_bridge or is_target) else 1.0)
            cr.stroke()

            fitted = _fit_text(cr, title_txt, pw_i - 16.0, 9.8 * fs, bold=(is_bridge or is_target))
            _text(cr, fitted, nx, node_y, size=9.8 * fs, bold=(is_bridge or is_target), color=pal["ink"], align="center", valign="middle")

            # Subtle sub-caption below pill (phase / bridge / Phi_4)
            sub_cap = ""
            hop_meta = hops_list[ni - 1] if (ni > 0 and ni - 1 < len(hops_list)) else None
            if is_start:
                sub_cap = "START"
            elif is_target:
                sub_cap = "TARGET HIT"
            elif is_bridge:
                sub_cap = "MEET BRIDGE"
            elif hop_meta:
                ph_s = str(hop_meta.get("phase") or "").replace("_", " ")[:12]
                sub_cap = f"{ph_s} · P4={float(hop_meta.get('phi4') or 0.0):.2f}"
            if sub_cap and (py0 + pill_h + 13.0) < (ly + lane_h - 3.0):
                _text(cr, sub_cap, nx, py0 + pill_h + 12.0, size=8.0 * fs, color=ncol if (is_bridge or is_target) else pal["muted"], align="center", mono=True)

            if hit_regions is not None:
                slug = str(title_txt).strip().replace(" ", "_")
                wiki_url = f"https://en.wikipedia.org/wiki/{slug}"
                det = f"{label} · Hop {ni}/{hops_c}"
                if hop_meta:
                    det += f" | Phase={hop_meta.get('phase')} | A_tau={hop_meta.get('a_tau')} | Phi_4={float(hop_meta.get('phi4') or 0.0):.3f}"
                elif is_bridge:
                    det += " | Exact Meet-in-the-Middle Bridge Node (click to open in GEM Browser)"
                else:
                    det += " | Click pill to inspect live in GEM Browser Antenna"
                hit_regions.append({
                    "kind": "rect",
                    "rect": (px0, py0, pw_i, pill_h),
                    "title": f"Wikipedia: {title_txt}",
                    "detail": det,
                    "url": wiki_url,
                })


# ---------------------------------------------------------------------------
# Instrument 3: Full-Bleed Studio RF Spectrum & Thermal Waterfall
# ---------------------------------------------------------------------------

def render_studio_spectrum_cairo(
    cr: cairo.Context,
    width: int,
    height: int,
    *,
    trajectory: Sequence[Mapping[str, Any]],
    subresources: Sequence[Mapping[str, Any]],
    held_count: int,
    hold_enabled: bool,
    tau: float,
    matrix: Mapping[str, Any] | None = None,
    theme: Mapping[str, Any] | None = None,
    font_scale: float = 1.0,
    hit_regions: list[dict[str, Any]] | None = None,
) -> None:
    """Full-bleed Obsidian/Blue/Pink SDR Spectrum Analyzer + Scrolling Thermal Waterfall."""
    fs = max(0.82, min(1.35, float(font_scale)))
    mat = dict(matrix or {})
    channels = list(mat.get("channels") or ["TX", "HTML", "API", "ASSET", "3P", "TAINT", "AI", "XRAY"])
    scores = list(mat.get("matrix") or mat.get("scores") or [])
    row_meta = list(mat.get("row_meta") or [])
    n_cols = len(channels)

    pal_tmp = resolve_studio_palette(theme)
    cl_st = str(mat.get("cluster_status") or ("HELD" if held_count > 0 else "LIVE PASS"))
    b_col = pal_tmp["pink"] if cl_st in ("ALARM", "WARNING") else (pal_tmp["amber"] if held_count > 0 else pal_tmp["emerald"])

    pal, cx, cy, cw, ch = _begin_studio_plate(
        cr,
        width,
        height,
        title="RF Spectrum Analyzer & Thermal Waterfall",
        subtitle=f"8-Channel Optical Bandpass  |  Kloster Floor tau={tau:.2f}  |  {len(trajectory)} waves · {len(subresources)} subresource RF pulses  |  Obsidian -> Blue -> Pink",
        badge_text=cl_st,
        badge_color=b_col,
        theme=theme,
        font_scale=fs,
    )

    gap = 12.0
    spec_h = max(110.0, ch * 0.48 - gap * 0.5)
    wf_y = cy + spec_h + gap
    wf_h = max(100.0, ch - spec_h - gap)

    # ---- Top Card: Spectrum Power Curve (dBm) + Peak Hold Envelope ----
    _draw_subcard(cr, cx, cy, cw, spec_h, pal, accent=pal["blue"])
    pad_l, pad_r, pad_t, pad_b = 52.0, 22.0, 22.0, 26.0
    px0, py0 = cx + pad_l, cy + pad_t
    pw, ph = max(80.0, cw - pad_l - pad_r), max(50.0, spec_h - pad_t - pad_b)

    # Horizontal dBm gridlines
    for k, dbm in enumerate((0, -25, -50, -75)):
        yy = py0 + (k / 3.0) * ph
        cr.set_source_rgba(*pal["grid"], 0.45)
        cr.set_line_width(0.8)
        cr.move_to(px0, yy)
        cr.line_to(px0 + pw, yy)
        cr.stroke()
        _text(cr, f"{dbm:>3} dBm", px0 - 8.0, yy, size=8.6 * fs, color=pal["muted"], align="right", valign="middle", mono=True)

    # Compute current & peak power per channel [0..1]
    cur_p = [0.08] * n_cols
    peak_p = [0.12] * n_cols
    if scores:
        last_row = scores[-1]
        for c_i in range(n_cols):
            cur_p[c_i] = max(0.04, min(1.0, float(last_row[c_i]) if c_i < len(last_row) else 0.04))
            peak_p[c_i] = max(0.06, min(1.0, max(float(r[c_i]) for r in scores if c_i < len(r))))

    # Kloster floor dashed reference line
    floor_y = py0 + (1.0 - max(0.02, min(0.95, tau))) * ph
    cr.save()
    cr.set_dash([5.0, 4.0])
    cr.set_source_rgba(*pal["amber"], 0.72)
    cr.set_line_width(1.1)
    cr.move_to(px0, floor_y)
    cr.line_to(px0 + pw, floor_y)
    cr.stroke()
    cr.restore()
    _text(cr, f"tau={tau:.2f}", px0 + pw - 4.0, floor_y - 5.0, size=8.2 * fs, color=pal["amber"], align="right", mono=True)

    # Sample smooth Gaussian lobe curve across 96 frequency bins
    n_bins = 96
    cur_pts: list[tuple[float, float]] = []
    pk_pts: list[tuple[float, float]] = []
    for b_i in range(n_bins):
        u = b_i / float(n_bins - 1)
        pos = u * (n_cols - 1)
        v_cur = 0.04
        v_pk = 0.06
        for c_i in range(n_cols):
            d = pos - c_i
            g = math.exp(-d * d / 0.16)
            v_cur = max(v_cur, cur_p[c_i] * g)
            v_pk = max(v_pk, peak_p[c_i] * g)
        bx = px0 + u * pw
        cur_pts.append((bx, py0 + (1.0 - v_cur) * ph))
        pk_pts.append((bx, py0 + (1.0 - v_pk) * ph))

    # Translucent Blue fill under live spectrum
    cr.move_to(cur_pts[0][0], py0 + ph)
    for bx, by in cur_pts:
        cr.line_to(bx, by)
    cr.line_to(cur_pts[-1][0], py0 + ph)
    cr.close_path()
    g_fill = cairo.LinearGradient(px0, py0, px0, py0 + ph)
    g_fill.add_color_stop_rgba(0.0, *pal["blue"], 0.42)
    g_fill.add_color_stop_rgba(1.0, *pal["blue"], 0.03)
    cr.set_source(g_fill)
    cr.fill()

    # Pink Peak-Hold envelope
    cr.set_source_rgba(*pal["pink"], 0.82)
    cr.set_line_width(1.6)
    cr.move_to(*pk_pts[0])
    for bx, by in pk_pts[1:]:
        cr.line_to(bx, by)
    cr.stroke()

    # Electric Blue live spectrum trace
    cr.set_source_rgb(*pal["sky"])
    cr.set_line_width(2.2)
    cr.move_to(*cur_pts[0])
    for bx, by in cur_pts[1:]:
        cr.line_to(bx, by)
    cr.stroke()

    # Channel axis labels + hover hit regions
    band_w = pw / n_cols
    for c_i, ch_nm in enumerate(channels):
        xc = px0 + (c_i / float(max(1, n_cols - 1))) * pw if n_cols > 1 else px0 + pw * 0.5
        _text(cr, ch_nm, xc, py0 + ph + 15.0, size=8.8 * fs, bold=True, color=pal["muted"], align="center", mono=True)
        if hit_regions is not None:
            dbm_cur = -75.0 + cur_p[c_i] * 75.0
            dbm_pk = -75.0 + peak_p[c_i] * 75.0
            hit_regions.append({
                "kind": "rect",
                "rect": (xc - band_w * 0.45, py0, band_w * 0.90, ph),
                "title": f"Band {ch_nm}",
                "detail": f"Live {dbm_cur:.1f} dBm (score={cur_p[c_i]:.2f}) | Peak {dbm_pk:.1f} dBm (score={peak_p[c_i]:.2f})",
            })

    # ---- Bottom Card: Smooth Thermal Scrolling Waterfall ----
    _draw_subcard(cr, cx, wf_y, cw, wf_h, pal, accent=pal["pink"])
    wx0, wy0 = cx + pad_l, wf_y + 14.0
    ww, wh = max(80.0, cw - pad_l - pad_r - 22.0), max(50.0, wf_h - 28.0)

    _text(cr, "NOW", wx0 - 8.0, wy0 + 8.0, size=8.2 * fs, color=pal["sky"], align="right", mono=True)
    _text(cr, "TIME", wx0 - 8.0, wy0 + wh * 0.5, size=8.2 * fs, color=pal["muted"], align="right", valign="middle", mono=True)
    _text(cr, "OLD", wx0 - 8.0, wy0 + wh - 4.0, size=8.2 * fs, color=pal["muted"], align="right", mono=True)

    rows_wf = list(reversed(scores[-20:])) if scores else [[0.06] * n_cols for _ in range(10)]
    wave_ids = list(reversed([str(rm.get("wave_id") or f"W{i+1}") for i, rm in enumerate(row_meta[-20:])])) if row_meta else list(reversed((mat.get("wave_ids") or [])[-20:]))
    nr = max(1, len(rows_wf))
    rh = wh / nr
    cw_cell = ww / n_cols

    for r_i, row_v in enumerate(rows_wf):
        ry = wy0 + r_i * rh
        for c_i in range(n_cols):
            val = max(0.0, min(1.0, float(row_v[c_i]) if c_i < len(row_v) else 0.0))
            rx_c = wx0 + c_i * cw_cell
            _rounded_rect(cr, rx_c + 1.5, ry + 1.0, max(2.0, cw_cell - 3.0), max(2.0, rh - 2.0), 3.0)
            cr.set_source_rgb(*_thermal_optical_rgb(val))
            cr.fill()
            if hit_regions is not None:
                wid_lbl = wave_ids[r_i] if r_i < len(wave_ids) else f"t-{r_i}"
                hit_regions.append({
                    "kind": "rect",
                    "rect": (rx_c, ry, cw_cell, rh),
                    "title": f"Waterfall {wid_lbl} · {channels[c_i]}",
                    "detail": f"Intensity={val:.2f} ({-75.0 + val * 75.0:.1f} dBm) | {'ABOVE tau' if val > tau else 'baseline'}",
                })

    # Compact vertical optical legend bar on right
    lx = wx0 + ww + 10.0
    for k in range(24):
        frac = 1.0 - k / 23.0
        cr.set_source_rgb(*_thermal_optical_rgb(frac))
        cr.rectangle(lx, wy0 + (k / 24.0) * wh, 8.0, wh / 24.0 + 1.0)
        cr.fill()
    _text(cr, "HOT", lx + 4.0, wy0 - 3.0, size=7.5 * fs, color=pal["pink"], align="center", mono=True)
    _text(cr, "LOW", lx + 4.0, wy0 + wh + 10.0, size=7.5 * fs, color=pal["muted"], align="center", mono=True)


# ---------------------------------------------------------------------------
# Instrument 4: Full-Bleed Studio 2D Anomaly Ocean a(t,c) + Survival + Bounceback
# ---------------------------------------------------------------------------

def render_studio_ocean_cairo(
    cr: cairo.Context,
    width: int,
    height: int,
    *,
    matrix: Mapping[str, Any] | None,
    policy: Mapping[str, Any] | None = None,
    rubberbox: Mapping[str, Any] | None = None,
    theme: Mapping[str, Any] | None = None,
    font_scale: float = 1.0,
    hit_regions: list[dict[str, Any]] | None = None,
) -> None:
    """Full-bleed 2D Anomaly Ocean a(t,c) heatmap + A_tau^2D survival curve + Bounceback card."""
    fs = max(0.82, min(1.35, float(font_scale)))
    mat = dict(matrix or {})
    pol = dict(policy or {})
    channels = list(mat.get("channels") or ["TX", "HTML", "API", "ASSET", "3P", "TAINT", "AI", "XRAY"])
    scores = list(mat.get("matrix") or mat.get("scores") or [])
    row_meta = list(mat.get("row_meta") or [])
    wave_ids = [str(rm.get("wave_id") or f"W{i+1}") for i, rm in enumerate(row_meta)] if row_meta else list(mat.get("wave_ids") or [])
    tau_g = float(pol.get("global_tau") or mat.get("tau") or 0.12)
    cl_st = str(mat.get("cluster_status") or "STANDBY")
    pal_tmp = resolve_studio_palette(theme)
    b_col = pal_tmp["crimson"] if cl_st == "ALARM" else (pal_tmp["pink"] if cl_st == "WARNING" else pal_tmp["emerald"])

    pal, cx, cy, cw, ch = _begin_studio_plate(
        cr,
        width,
        height,
        title="2D Anomaly Ocean  ·  a(t, c)  &  Post-Shock Bounceback",
        subtitle=f"Policy v{pol.get('version', 1)} (tau={tau_g:.2f}, M={pol.get('M', 3)}, K={pol.get('K', 3)})  |  {mat.get('cluster_summary') or 'Watching all waves continuously; highlighting persistent columns & shocks'}",
        badge_text=cl_st,
        badge_color=b_col,
        theme=theme,
        font_scale=fs,
    )

    gap = 12.0
    left_w = cw * 0.60 - gap * 0.5
    right_w = cw - left_w - gap
    rx = cx + left_w + gap

    # ---- Left Card: Spacious 2D Heatmap a(t,c) + Marginal P(c) & B(t) ----
    _draw_subcard(cr, cx, cy, left_w, ch, pal, accent=pal["pink"])
    _text(cr, "Time x Channel Field a(t, c)", cx + 14.0, cy + 20.0, size=10.8 * fs, bold=True, color=pal["ink"])
    _text(cr, "Pink Border = Persistent Column P(c) or Shock Row B(t)", cx + left_w - 14.0, cy + 20.0, size=8.8 * fs, color=pal["rose"], align="right")

    n_cols = max(1, len(channels))
    max_show = 14
    disp_scores = list(reversed(scores[-max_show:])) if scores else [[0.0] * n_cols for _ in range(6)]
    disp_wids = list(reversed(wave_ids[-max_show:])) if wave_ids else [f"W{i + 1:02d}" for i in range(6)]
    n_rows = max(1, len(disp_scores))

    vert_hot = {int(v.get("channel_idx", -1)) for v in (mat.get("vertical_hot_columns") or [])}
    horiz_hot_wids = {str(h.get("wave_id") or "") for h in (mat.get("horizontal_hot_bursts") or [])}
    hot_per_col = list(mat.get("a_tau_vert") or mat.get("hot_counts_per_channel") or [0] * n_cols)

    gx, gy = cx + 64.0, cy + 56.0
    gw = max(100.0, left_w - 104.0)
    gh = max(80.0, ch - 72.0)
    cell_w = gw / n_cols
    cell_h = gh / n_rows

    # Top marginal P(c) mini-bars + column headers
    max_pc = max(1, max((int(v) for v in hot_per_col), default=1))
    for c_i, ch_nm in enumerate(channels):
        pc = int(hot_per_col[c_i]) if c_i < len(hot_per_col) else 0
        bh_p = max(2.0, (pc / max_pc) * 14.0)
        bx_c = gx + c_i * cell_w + cell_w * 0.20
        _rounded_rect(cr, bx_c, gy - 26.0 + (14.0 - bh_p), cell_w * 0.60, bh_p, 2.0)
        cr.set_source_rgb(*(pal["pink"] if c_i in vert_hot else pal["blue"]))
        cr.fill()
        _text(
            cr,
            f"*{ch_nm}" if c_i in vert_hot else ch_nm,
            gx + (c_i + 0.5) * cell_w,
            gy - 4.0,
            size=8.6 * fs,
            bold=(c_i in vert_hot),
            color=(pal["pink"] if c_i in vert_hot else pal["muted"]),
            align="center",
            mono=True,
        )

    for r_i in range(n_rows):
        row_v = disp_scores[r_i]
        wid_s = str(disp_wids[r_i]) if r_i < len(disp_wids) else f"t{r_i}"
        is_burst = wid_s in horiz_hot_wids
        ry_c = gy + r_i * cell_h
        _text(
            cr,
            wid_s.replace("WAVE-", "W"),
            gx - 6.0,
            ry_c + cell_h * 0.5,
            size=8.2 * fs,
            bold=is_burst,
            color=(pal["pink"] if is_burst else pal["muted"]),
            align="right",
            valign="middle",
            mono=True,
        )

        hot_row = 0
        for c_i in range(n_cols):
            val = max(0.0, min(1.0, float(row_v[c_i]) if c_i < len(row_v) else 0.0))
            if val > tau_g:
                hot_row += 1
            cx0 = gx + c_i * cell_w + 1.5
            cy0 = ry_c + 1.5
            cw0 = max(3.0, cell_w - 3.0)
            ch0 = max(3.0, cell_h - 3.0)
            _rounded_rect(cr, cx0, cy0, cw0, ch0, 4.0)
            cr.set_source_rgb(*_thermal_optical_rgb(val))
            cr.fill()
            if val >= 0.30 and cw0 >= 26.0 and ch0 >= 15.0:
                _text(
                    cr,
                    f"{val:.2f}",
                    cx0 + cw0 * 0.5,
                    cy0 + ch0 * 0.5,
                    size=8.2 * fs,
                    bold=(val > 0.70),
                    color=(0.06, 0.07, 0.10) if val > 0.78 else pal["white"],
                    align="center",
                    valign="middle",
                    mono=True,
                )
            if hit_regions is not None:
                hit_regions.append({
                    "kind": "rect",
                    "rect": (cx0, cy0, cw0, ch0),
                    "title": f"{wid_s} · {channels[c_i]} = {val:.2f}",
                    "detail": f"Threshold tau={tau_g:.2f} | {'HOT (above tau)' if val > tau_g else 'baseline'} | Col P(c)={hot_per_col[c_i] if c_i < len(hot_per_col) else 0}",
                })

        # Right marginal burst indicator B(t)
        bw_h = max(2.0, (hot_row / n_cols) * 26.0)
        _rounded_rect(cr, gx + gw + 6.0, ry_c + cell_h * 0.22, bw_h, max(4.0, cell_h * 0.56), 2.5)
        cr.set_source_rgb(*(pal["pink"] if is_burst else pal["blue"]))
        cr.fill()
        if is_burst:
            _rounded_rect(cr, gx, ry_c + 0.5, gw, cell_h - 1.0, 4.0)
            cr.set_source_rgba(*pal["pink"], 0.85)
            cr.set_line_width(1.3)
            cr.stroke()

    # Highlight persistent vertical columns
    for vc_i in vert_hot:
        if 0 <= vc_i < n_cols:
            cr.save()
            cr.set_dash([4.0, 3.0])
            _rounded_rect(cr, gx + vc_i * cell_w + 0.5, gy, cell_w - 1.0, gh, 4.0)
            cr.set_source_rgba(*pal["amber"], 0.88)
            cr.set_line_width(1.3)
            cr.stroke()
            cr.restore()

    if hit_regions is not None:
        hit_regions.append({
            "kind": "rect",
            "role": "ocean_track",
            "rect": (gx, gy, gw, gh),
            "title": "2D Anomaly Ocean Field (Drag to rubberbox)",
            "detail": "Drag across cells (graf_rubberbox) to inspect or bound a sub-window.",
        })

    if isinstance(rubberbox, Mapping) and rubberbox.get("active") and rubberbox.get("rect"):
        rrx, rry, rrw, rrh = (float(v) for v in rubberbox["rect"])
        cr.save()
        _rounded_rect(cr, rrx, rry, max(4.0, rrw), max(4.0, rrh), 5.0)
        cr.set_source_rgba(*pal["amber"], 0.14)
        cr.fill_preserve()
        cr.set_dash([5.0, 3.0])
        cr.set_source_rgba(*pal["amber"], 0.95)
        cr.set_line_width(1.7)
        cr.stroke()
        cr.restore()

    # ---- Right Top Card: A_tau^2D Lebesgue Survival Step Curve ----
    rt_h = max(110.0, ch * 0.48 - gap * 0.5)
    _draw_subcard(cr, rx, cy, right_w, rt_h, pal, accent=pal["blue"])
    _text(cr, "A_tau^2D Survival Curve (Lebesgue)", rx + 14.0, cy + 20.0, size=10.5 * fs, bold=True, color=pal["sky"])
    _text(
        cr,
        f"K2={float(mat.get('k_phi2') or 0.0):.3f}  K4r={float(mat.get('k_phi4_root') or 0.0):.3f}",
        rx + right_w - 14.0,
        cy + 20.0,
        size=9.0 * fs,
        color=pal["muted"],
        align="right",
        mono=True,
    )

    sx0, sy0 = rx + 20.0, cy + 34.0
    sw, sh = right_w - 36.0, max(50.0, rt_h - 66.0)
    for frac in (0.0, 0.5, 1.0):
        yy = sy0 + (1.0 - frac) * sh
        cr.set_source_rgba(*pal["grid"], 0.42)
        cr.set_line_width(0.8)
        cr.move_to(sx0, yy)
        cr.line_to(sx0 + sw, yy)
        cr.stroke()

    flat_vals = sorted([max(0.0, min(1.0, float(v))) for row in scores for v in row])
    total_cells = max(1, len(flat_vals))
    pts_surv: list[tuple[float, float]] = []
    for k in range(41):
        tv = k / 40.0
        cnt = sum(1 for v in flat_vals if v > tv)
        frac_y = cnt / float(total_cells)
        pts_surv.append((sx0 + tv * sw, sy0 + (1.0 - frac_y) * sh))

    cr.move_to(sx0, sy0 + sh)
    for px_s, py_s in pts_surv:
        cr.line_to(px_s, py_s)
    cr.line_to(sx0 + sw, sy0 + sh)
    cr.close_path()
    cr.set_source_rgba(*pal["blue"], 0.22)
    cr.fill()

    cr.set_source_rgb(*pal["pink"])
    cr.set_line_width(2.0)
    cr.move_to(*pts_surv[0])
    for px_s, py_s in pts_surv[1:]:
        cr.line_to(px_s, py_s)
    cr.stroke()

    # Active tau vertical crosshair + marker dot
    tx_cur = sx0 + max(0.0, min(1.0, tau_g)) * sw
    cnt_cur = sum(1 for v in flat_vals if v > tau_g)
    ty_cur = sy0 + (1.0 - cnt_cur / float(total_cells)) * sh
    cr.save()
    cr.set_dash([4.0, 3.0])
    cr.set_source_rgba(*pal["amber"], 0.85)
    cr.set_line_width(1.2)
    cr.move_to(tx_cur, sy0)
    cr.line_to(tx_cur, sy0 + sh)
    cr.stroke()
    cr.restore()
    cr.set_source_rgb(*pal["amber"])
    cr.arc(tx_cur, ty_cur, 4.5, 0, 2 * math.pi)
    cr.fill()

    _text(
        cr,
        f"Active tau={tau_g:.2f}: {cnt_cur}/{total_cells} hot cells ({100.0 * cnt_cur / total_cells:.1f}%)",
        sx0,
        cy + rt_h - 12.0,
        size=8.8 * fs,
        color=pal["ink"],
        mono=True,
    )

    # ---- Right Bottom Card: Post-Shock Bounceback & Recovery Elasticity ----
    rb_y = cy + rt_h + gap
    rb_h = max(100.0, ch - rt_h - gap)
    _draw_subcard(cr, rx, rb_y, right_w, rb_h, pal, accent=pal["amber"])
    bb = mat.get("bounceback") if isinstance(mat.get("bounceback"), Mapping) else {}
    bb_st = str(bb.get("status") or "STANDBY")
    _text(cr, "Post-Shock Bounceback & Scars", rx + 14.0, rb_y + 20.0, size=10.5 * fs, bold=True, color=pal["ink"])
    _draw_pill(
        cr,
        rx + right_w - 14.0,
        rb_y + 17.0,
        bb_st,
        pal["emerald"] if bb_st in ("ELASTIC", "STANDBY") else pal["pink"],
        size=8.4 * fs,
        align_right=True,
    )

    d_m = bb.get("mean_delta_bb")
    t_m = bb.get("mean_t_bb")
    scars = bb.get("scarred_channel_counts") or {}
    scar_txt = ", ".join(f"{k}({v}x)" for k, v in list(scars.items())[:5]) or "none"
    bb_lines = (
        f"Measured Shocks:  {bb.get('measured_count', 0)} (pending: {bb.get('pending_count', 0)})",
        f"Elastic / Phase:  {bb.get('elastic_count', 0)} elastic  |  {bb.get('dirty_count', 0)} dirty  |  {bb.get('phase_change_count', 0)} phase",
        f"Mean Delta_bb:    {f'{float(d_m):+.4f}' if d_m is not None else '-'}   |   Mean T_bb: {f'{float(t_m):.2f}' if t_m is not None else 'inf'}",
        f"Ratchet Drift:    {float(bb.get('ratchet_delta') or 0.0):+.4f}  (up={bool(bb.get('ratcheting_up', False))})",
        f"Scarred Bands:    {scar_txt}",
    )
    for idx_b, b_line in enumerate(bb_lines):
        yy = rb_y + 42.0 + idx_b * (17.5 * fs)
        if yy < rb_y + rb_h - 8.0:
            _text(cr, b_line, rx + 14.0, yy, size=9.2 * fs, color=pal["ink"] if idx_b < 3 else pal["rose"], mono=True)


# ---------------------------------------------------------------------------
# Instrument 5: Full-Bleed Studio Signal vs. Time Oscilloscope
# ---------------------------------------------------------------------------

def render_studio_oscilloscope_cairo(
    cr: cairo.Context,
    width: int,
    height: int,
    *,
    trajectory: Sequence[Mapping[str, Any]],
    subresources: Sequence[Mapping[str, Any]],
    held_count: int,
    hold_enabled: bool,
    tau: float,
    theme: Mapping[str, Any] | None = None,
    font_scale: float = 1.0,
    hit_regions: list[dict[str, Any]] | None = None,
) -> None:
    """Full-bleed Studio Time-Series Oscilloscope for Phi_4(t), A_tau(t), & Wire Compression."""
    fs = max(0.82, min(1.35, float(font_scale)))
    pal_tmp = resolve_studio_palette(theme)
    st_txt = f"HELD: {held_count}" if held_count > 0 else ("ARMED" if hold_enabled else "LIVE STREAM")
    st_col = pal_tmp["amber"] if (held_count > 0 or hold_enabled) else pal_tmp["emerald"]

    pal, cx, cy, cw, ch = _begin_studio_plate(
        cr,
        width,
        height,
        title="Signal vs. Time  ·  Phi_4(t) Sharpness & A_tau(t) Support",
        subtitle=f"Kloster Floor tau={tau:.2f}  |  Pink Line = Phi_4 Sharpness  |  Columns = Raw Wire vs Digested AI  |  Hover any point for wave detail",
        badge_text=st_txt,
        badge_color=st_col,
        theme=theme,
        font_scale=fs,
    )

    _draw_subcard(cr, cx, cy, cw, ch, pal, accent=pal["emerald"])
    pad_l, pad_r, pad_t, pad_b = 52.0, 26.0, 24.0, 52.0
    px0, py0 = cx + pad_l, cy + pad_t
    pw, ph = max(100.0, cw - pad_l - pad_r), max(80.0, ch - pad_t - pad_b)

    for k in range(5):
        frac = k / 4.0
        yy = py0 + (1.0 - frac) * ph
        cr.set_source_rgba(*pal["grid"], 0.45)
        cr.set_line_width(0.8)
        cr.move_to(px0, yy)
        cr.line_to(px0 + pw, yy)
        cr.stroke()
        _text(cr, f"{frac:.2f}", px0 - 8.0, yy, size=8.8 * fs, color=pal["muted"], align="right", valign="middle", mono=True)

    # Subresource baseline RF spikes along bottom axis
    sub_list = list(subresources)[-80:]
    if sub_list:
        step_s = pw / max(1, len(sub_list))
        for idx_s, sr in enumerate(sub_list):
            sx = px0 + idx_s * step_s
            b_sz = max(1, int(sr.get("raw_bytes") or 512))
            amp = min(22.0, 4.0 + math.log10(b_sz) * 3.2)
            col_s = pal["pink"] if sr.get("third_party") else pal["blue"]
            cr.set_source_rgba(*col_s, 0.55)
            cr.set_line_width(1.8)
            cr.move_to(sx, py0 + ph + 24.0)
            cr.line_to(sx, py0 + ph + 24.0 - amp)
            cr.stroke()

    pts = list(trajectory)[-24:]
    if not pts:
        _text(cr, "No live waves yet. Track a subject or run WikiRace to plot real-time signal trajectories.", px0 + pw * 0.5, py0 + ph * 0.5, size=11.0 * fs, color=pal["muted"], align="center", valign="middle")
        return

    n = len(pts)
    dx = pw / float(max(1, n - 1)) if n > 1 else 0.0
    bar_w = max(8.0, min(22.0, (pw / max(1, n)) * 0.42))

    # Raw-vs-Digested bars + Phi_4 area fill + markers
    line_pts: list[tuple[float, float]] = []
    for i, pt in enumerate(pts):
        xc = px0 + (i * dx if n > 1 else pw * 0.5)
        raw_b = max(1, int(pt.get("raw_bytes") or 1))
        dig_b = max(0, int(pt.get("digested_bytes") or 0))
        raw_h = min(ph * 0.80, 10.0 + math.log10(raw_b) * 14.0)
        dig_h = raw_h * min(1.0, dig_b / float(raw_b))

        _rounded_rect(cr, xc - bar_w * 0.5, py0 + ph - raw_h, bar_w, raw_h, 3.0)
        cr.set_source_rgba(*pal["blue"], 0.18)
        cr.fill()
        _rounded_rect(cr, xc - bar_w * 0.30, py0 + ph - max(4.0, dig_h), bar_w * 0.60, max(4.0, dig_h), 2.5)
        cr.set_source_rgba(*pal["blue"], 0.65)
        cr.fill()

        phi4 = max(0.0, min(1.0, float(pt.get("phi4") or 0.0)))
        line_pts.append((xc, py0 + (1.0 - phi4) * ph))

    # Translucent Pink fill under Phi_4(t)
    cr.move_to(line_pts[0][0], py0 + ph)
    for lx, ly in line_pts:
        cr.line_to(lx, ly)
    cr.line_to(line_pts[-1][0], py0 + ph)
    cr.close_path()
    gf = cairo.LinearGradient(px0, py0, px0, py0 + ph)
    gf.add_color_stop_rgba(0.0, *pal["pink"], 0.28)
    gf.add_color_stop_rgba(1.0, *pal["pink"], 0.02)
    cr.set_source(gf)
    cr.fill()

    cr.set_source_rgb(*pal["pink"])
    cr.set_line_width(2.4)
    cr.move_to(*line_pts[0])
    for lx, ly in line_pts[1:]:
        cr.line_to(lx, ly)
    cr.stroke()

    for i, (pt, (xc, yc)) in enumerate(zip(pts, line_pts)):
        gate = str(pt.get("gate") or "")
        mcol = pal["emerald"] if gate == "ANSWER" else (pal["crimson"] if gate in ("CONTAIN", "DROPPED") else pal["sky"])
        cr.set_source_rgb(*pal["card"])
        cr.arc(xc, yc, 6.2, 0, 2 * math.pi)
        cr.fill()
        cr.set_source_rgb(*mcol)
        cr.arc(xc, yc, 4.4, 0, 2 * math.pi)
        cr.fill()
        _text(cr, f"A={int(pt.get('a_tau') or 0)}", xc, max(py0 + 12.0, yc - 11.0), size=8.6 * fs, bold=True, color=pal["ink"], align="center", mono=True)
        if i % max(1, n // 8) == 0 or i == n - 1:
            _text(cr, str(pt.get("wave_id") or "").replace("WAVE-", "W"), xc, py0 + ph + 38.0, size=8.2 * fs, color=pal["muted"], align="center", mono=True)
        if hit_regions is not None:
            hit_regions.append({
                "kind": "circle",
                "circle": (xc, yc, 14.0),
                "title": f"{pt.get('wave_id')} · {gate}",
                "detail": f"A_tau={pt.get('a_tau')} | Phi_4={float(pt.get('phi4') or 0.0):.3f} | Raw {int(pt.get('raw_bytes') or 0):,}B -> AI {int(pt.get('digested_bytes') or 0):,}B | {str(pt.get('url') or '')[:60]}",
            })


# ---------------------------------------------------------------------------
# Instrument 6: Full-Bleed Studio Compass DF & Gyro Bearing Rose
# ---------------------------------------------------------------------------

def render_studio_compass_cairo(
    cr: cairo.Context,
    width: int,
    height: int,
    *,
    legs: Sequence[Mapping[str, Any]],
    tau: float = 0.12,
    theme: Mapping[str, Any] | None = None,
    font_scale: float = 1.0,
    hit_regions: list[dict[str, Any]] | None = None,
) -> None:
    """Full-bleed Aviation Compass-Vector DF Rose + Leg Telemetry Card."""
    fs = max(0.82, min(1.35, float(font_scale)))
    leg_list = list(legs or [])
    last_mode = str(leg_list[-1].get("mode") or "STANDBY") if leg_list else "STANDBY"
    pal_tmp = resolve_studio_palette(theme)

    pal, cx, cy, cw, ch = _begin_studio_plate(
        cr,
        width,
        height,
        title="Compass DF  ·  Gyroscope & Bearing Vector Pointer",
        subtitle=f"Aerial Navigation Calibration (tau={tau:.2f})  |  Ring Laser Gyro vs Spinning Mechanical Gyro vs Live LLM Pointer",
        badge_text=f"{len(leg_list)} LEGS · {last_mode.upper()[:14]}",
        badge_color=pal_tmp["amber"],
        theme=theme,
        font_scale=fs,
    )

    gap = 12.0
    left_w = cw * 0.56 - gap * 0.5
    right_w = cw - left_w - gap
    rx = cx + left_w + gap

    # Left Subcard: Crisp Compass Rose
    _draw_subcard(cr, cx, cy, left_w, ch, pal, accent=pal["amber"])
    rcx = cx + left_w * 0.5
    rcy = cy + ch * 0.52
    rr = max(55.0, min(left_w * 0.39, ch * 0.39))

    for frac in (0.33, 0.66, 1.0):
        cr.set_source_rgba(*pal["grid"], 0.55 if frac == 1.0 else 0.35)
        cr.set_line_width(1.2 if frac == 1.0 else 0.8)
        cr.arc(rcx, rcy, rr * frac, 0, 2 * math.pi)
        cr.stroke()

    for deg in range(0, 360, 15):
        rad = math.radians(deg - 90.0)
        is_card = (deg % 90 == 0)
        is_45 = (deg % 45 == 0)
        r_in = rr * (0.86 if is_card else (0.91 if is_45 else 0.95))
        cr.set_source_rgba(*pal["ink"], 0.65 if is_card else 0.28)
        cr.set_line_width(1.4 if is_card else 0.8)
        cr.move_to(rcx + math.cos(rad) * r_in, rcy + math.sin(rad) * r_in)
        cr.line_to(rcx + math.cos(rad) * rr, rcy + math.sin(rad) * rr)
        cr.stroke()

    for lbl, deg in (("N 0°", 0), ("E 90°", 90), ("S 180°", 180), ("W 270°", 270)):
        rad = math.radians(deg - 90.0)
        _text(
            cr,
            lbl,
            rcx + math.cos(rad) * (rr + 16.0),
            rcy + math.sin(rad) * (rr + 16.0),
            size=9.5 * fs,
            bold=True,
            color=pal["amber"] if deg == 0 else pal["muted"],
            align="center",
            valign="middle",
            mono=True,
        )

    # Plot commanded vs actual vector path
    if leg_list:
        def _pt(lg_d: Mapping[str, Any], key: str) -> tuple[float, float]:
            arr = lg_d.get(key)
            if isinstance(arr, (list, tuple)) and len(arr) >= 2:
                return (float(arr[0]), float(arr[1]))
            return (0.0, 0.0)

        max_coord = max(
            40.0,
            max(
                max(abs(_pt(l, "end_m")[0]), abs(_pt(l, "end_m")[1]), abs(_pt(l, "target_m")[0]), abs(_pt(l, "target_m")[1]))
                for l in leg_list
            )
            * 1.18,
        )
        sc_m = (rr * 0.86) / max_coord

        # Dashed Blue commanded track
        cr.save()
        cr.set_dash([5.0, 4.0])
        cr.set_source_rgba(*pal["blue"], 0.78)
        cr.set_line_width(1.6)
        cr.move_to(rcx, rcy)
        for lg in leg_list:
            tx_m, ty_m = _pt(lg, "target_m")
            cr.line_to(rcx + tx_m * sc_m, rcy - ty_m * sc_m)
        cr.stroke()
        cr.restore()

        # Solid Pink actual pointer track
        cr.set_source_rgb(*pal["pink"])
        cr.set_line_width(2.4)
        cr.move_to(rcx, rcy)
        for lg in leg_list:
            ex_m, ey_m = _pt(lg, "end_m")
            cr.line_to(rcx + ex_m * sc_m, rcy - ey_m * sc_m)
        cr.stroke()

        for idx_l, lg in enumerate(leg_list):
            ex_m, ey_m = _pt(lg, "end_m")
            px_l = rcx + ex_m * sc_m
            py_l = rcy - ey_m * sc_m
            cr.set_source_rgb(*pal["amber"] if idx_l == len(leg_list) - 1 else pal["pink"])
            cr.arc(px_l, py_l, 5.2 if idx_l == len(leg_list) - 1 else 4.0, 0, 2 * math.pi)
            cr.fill()
            if hit_regions is not None:
                hit_regions.append({
                    "kind": "circle",
                    "circle": (px_l, py_l, 12.0),
                    "title": f"{lg.get('leg_id', f'Leg {idx_l + 1}')} · {lg.get('mode')}",
                    "detail": (
                        f"Cmd {float(lg.get('true_bearing_deg') or 0.0):.1f}° -> Act {float(lg.get('actual_bearing_deg') or 0.0):.1f}° "
                        f"| Dist {float(lg.get('distance_m') or 0.0):.0f}m | XTrack {float(lg.get('cross_track_m') or 0.0):.2f}m"
                    ),
                })
    else:
        _text(cr, "Click 'Step' or 'Fly Box' in the top bar", rcx, rcy, size=10.2 * fs, color=pal["muted"], align="center", valign="middle")

    # Right Subcard: Clean Leg Ledger
    _draw_subcard(cr, rx, cy, right_w, ch, pal, accent=pal["blue"])
    _text(cr, "Flight Legs & Cross-Track Drift", rx + 14.0, cy + 22.0, size=10.8 * fs, bold=True, color=pal["sky"])
    if not leg_list:
        _text(cr, "Choose Ring Laser Gyro, Mechanical Gyro, or Live LLM Pointer in the top bar.", rx + 14.0, cy + 50.0, size=9.6 * fs, color=pal["muted"])
    else:
        hdr = f"{'LEG':<6} {'CMD->ACT':<13} {'XTRK':<7} {'A':<3} {'Phi4':<6} {'GATE'}"
        _text(cr, hdr, rx + 14.0, cy + 44.0, size=8.6 * fs, bold=True, color=pal["muted"], mono=True)
        for i, lg in enumerate(leg_list[-12:]):
            yy = cy + 64.0 + i * (18.0 * fs)
            if yy > cy + ch - 12.0:
                break
            cmd_d = float(lg.get("true_bearing_deg") or 0.0)
            act_d = float(lg.get("actual_bearing_deg") or 0.0)
            xtr = float(lg.get("cross_track_m") or 0.0)
            meta = lg.get("metacognition") or {}
            row_s = (
                f"{str(lg.get('leg_id') or f'L{i + 1}'):<6} {cmd_d:5.1f}->{act_d:5.1f}° {xtr:5.1f}m  "
                f"{int(meta.get('a_tau') or 0):<3} {float(meta.get('phi4') or 0.0):.3f}  {str(meta.get('decision_gate') or '')[:10]}"
            )
            _text(cr, row_s, rx + 14.0, yy, size=8.8 * fs, color=pal["ink"], mono=True)
