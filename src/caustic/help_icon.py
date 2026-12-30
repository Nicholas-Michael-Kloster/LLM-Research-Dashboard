"""Deterministic Cairo vector renderer for GEM Help (`com.nuclide.gem.help`) and category icons.

Renders:
  1. The iconic circular Nuclide Blue Help (`?`) desktop/dock badge matching Ubuntu's
     Help app silhouette while preserving crisp HiDPI Cairo antialiasing.
  2. All 10 monochrome/accent category badges for the GEM Desktop Guide 5x2 home grid
     so the guide never breaks under missing system icon themes.
"""
from __future__ import annotations

import io
import math
from pathlib import Path
from typing import Any

HELP_APP_ID = "com.nuclide.gem.help"
ICONS_DIR = Path(__file__).resolve().parent / "icons"

BLUE_LIGHT_RGB = (0x38 / 255.0, 0xBD / 255.0, 0xF8 / 255.0)
BLUE_MID_RGB = (0x25 / 255.0, 0x63 / 255.0, 0xEB / 255.0)
BLUE_DEEP_RGB = (0x1D / 255.0, 0x4E / 255.0, 0xD8 / 255.0)
BLUE_GLYPH_RGB = (0x3B / 255.0, 0x82 / 255.0, 0xF6 / 255.0)
PINK_GLYPH_RGB = (0xEC / 255.0, 0x48 / 255.0, 0x99 / 255.0)
WHITE_RGB = (1.0, 1.0, 1.0)
RIM_RGBA = (0x93 / 255.0, 0xC5 / 255.0, 0xFD / 255.0, 0.45)

CATEGORY_ICON_IDS: tuple[str, ...] = (
    "workspace",
    "models",
    "diagnostics",
    "evals",
    "safety",
    "sessions",
    "studio",
    "accessibility",
    "tips",
    "troubleshooting",
)


def _round_rect(cr: Any, x: float, y: float, w: float, h: float, r: float) -> None:
    r = max(0.0, min(r, w * 0.5, h * 0.5))
    cr.new_sub_path()
    cr.arc(x + w - r, y + r, r, -math.pi / 2.0, 0.0)
    cr.arc(x + w - r, y + h - r, r, 0.0, math.pi / 2.0)
    cr.arc(x + r, y + h - r, r, math.pi / 2.0, math.pi)
    cr.arc(x + r, y + r, r, math.pi, 1.5 * math.pi)
    cr.close_path()


def draw_help_badge(cr: Any, cx: float, cy: float, radius: float) -> None:
    """Draw the circular blue `?` Help badge centered at (cx, cy)."""
    import cairo

    cr.save()
    cr.arc(cx, cy, radius, 0.0, 2.0 * math.pi)
    cr.clip()

    grad = cairo.RadialGradient(
        cx,
        cy - radius * 0.36,
        radius * 0.08,
        cx,
        cy + radius * 0.10,
        radius * 1.18,
    )
    grad.add_color_stop_rgb(0.0, *BLUE_LIGHT_RGB)
    grad.add_color_stop_rgb(0.54, *BLUE_MID_RGB)
    grad.add_color_stop_rgb(1.0, *BLUE_DEEP_RGB)
    cr.set_source(grad)
    cr.paint()

    # Subtle upper optical sheen split (echoing Ubuntu Help circle depth)
    cr.rectangle(cx - radius, cy - radius, radius * 2.0, radius * 1.04)
    cr.set_source_rgba(1.0, 1.0, 1.0, 0.12)
    cr.fill()
    cr.restore()

    # Outer luminous rim
    cr.save()
    cr.arc(cx, cy, max(1.0, radius - max(1.0, radius * 0.025)), 0.0, 2.0 * math.pi)
    cr.set_source_rgba(*RIM_RGBA)
    cr.set_line_width(max(1.2, radius * 0.04))
    cr.stroke()

    # Crisp geometric question mark stroke
    scale = radius / 76.0
    cr.set_source_rgb(*WHITE_RGB)
    cr.set_line_width(max(2.0, 13.5 * scale))
    cr.set_line_cap(cairo.LINE_CAP_ROUND)
    cr.set_line_join(cairo.LINE_JOIN_ROUND)
    cr.move_to(cx - 23.0 * scale, cy - 22.0 * scale)
    cr.curve_to(
        cx - 23.0 * scale,
        cy - 38.0 * scale,
        cx - 13.0 * scale,
        cy - 47.0 * scale,
        cx + 1.0 * scale,
        cy - 47.0 * scale,
    )
    cr.curve_to(
        cx + 16.0 * scale,
        cy - 47.0 * scale,
        cx + 26.0 * scale,
        cy - 38.0 * scale,
        cx + 26.0 * scale,
        cy - 25.0 * scale,
    )
    cr.curve_to(
        cx + 26.0 * scale,
        cy - 14.0 * scale,
        cx + 19.0 * scale,
        cy - 8.0 * scale,
        cx + 9.0 * scale,
        cy - 2.0 * scale,
    )
    cr.curve_to(
        cx + 2.0 * scale,
        cy + 2.0 * scale,
        cx,
        cy + 6.0 * scale,
        cx,
        cy + 16.0 * scale,
    )
    cr.stroke()

    # Question-mark dot
    cr.arc(cx, cy + 41.0 * scale, max(1.6, 8.2 * scale), 0.0, 2.0 * math.pi)
    cr.fill()
    cr.restore()


def render_gem_help_icon_surface(size: int = 256, *, scale: int = 1) -> Any:
    """Render the GEM Help circular `?` icon onto a transparent Cairo ARGB32 surface."""
    import cairo

    sc = max(1, int(scale))
    px = max(16, int(size)) * sc
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, px, px)
    surf.set_device_scale(sc, sc)
    cr = cairo.Context(surf)
    cr.set_antialias(cairo.ANTIALIAS_BEST)

    s = float(max(16, int(size)))
    draw_help_badge(cr, s * 0.5, s * 0.5, s * (76.0 / 180.0))
    return surf


def render_gem_help_icon_png_bytes(size: int = 256) -> bytes:
    surf = render_gem_help_icon_surface(size, scale=1)
    buf = io.BytesIO()
    surf.write_to_png(buf)
    return buf.getvalue()


def render_gem_help_icon_png(size: int, dst: Path) -> Path:
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_bytes(render_gem_help_icon_png_bytes(size))
    return dst


def render_gem_help_icon_pixbuf(size: int = 48) -> Any:
    """Return a GdkPixbuf.Pixbuf for GTK3 window icon attachment."""
    import gi

    gi.require_version("GdkPixbuf", "2.0")
    from gi.repository import GdkPixbuf

    loader = GdkPixbuf.PixbufLoader.new_with_type("png")
    loader.write(render_gem_help_icon_png_bytes(size))
    loader.close()
    return loader.get_pixbuf()


def render_category_icon_surface(
    icon_id: str,
    *,
    accent: str = "blue",
    size: int = 44,
    scale: int = 1,
) -> Any:
    """Render a crisp Ubuntu Desktop Guide style category emblem on a transparent Cairo surface."""
    import cairo

    sc = max(1, int(scale))
    logical = max(20, int(size))
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, logical * sc, logical * sc)
    surf.set_device_scale(sc, sc)
    cr = cairo.Context(surf)
    cr.set_antialias(cairo.ANTIALIAS_BEST)

    s = float(logical)
    col = PINK_GLYPH_RGB if accent == "pink" else BLUE_GLYPH_RGB
    cr.set_source_rgb(*col)
    cr.set_line_width(max(1.8, s * 0.082))
    cr.set_line_cap(cairo.LINE_CAP_ROUND)
    cr.set_line_join(cairo.LINE_JOIN_ROUND)

    iid = str(icon_id or "workspace").strip().lower()
    cx, cy = s * 0.5, s * 0.5

    if iid == "workspace":
        # House / Desktop roof + window frame (mirrors Ubuntu "Your desktop")
        cr.move_to(s * 0.14, s * 0.50)
        cr.line_to(cx, s * 0.16)
        cr.line_to(s * 0.86, s * 0.50)
        cr.stroke()
        cr.move_to(s * 0.24, s * 0.48)
        cr.line_to(s * 0.24, s * 0.84)
        cr.line_to(s * 0.76, s * 0.84)
        cr.line_to(s * 0.76, s * 0.48)
        cr.stroke()
        _round_rect(cr, s * 0.42, s * 0.58, s * 0.16, s * 0.26, s * 0.03)
        cr.fill()
    elif iid == "models":
        # Dual connected inference nodes / terminals (mirrors Ubuntu "Networking")
        _round_rect(cr, s * 0.14, s * 0.20, s * 0.42, s * 0.32, s * 0.06)
        cr.stroke()
        _round_rect(cr, s * 0.44, s * 0.48, s * 0.42, s * 0.32, s * 0.06)
        cr.stroke()
        cr.move_to(s * 0.35, s * 0.52)
        cr.line_to(s * 0.35, s * 0.66)
        cr.line_to(s * 0.44, s * 0.66)
        cr.stroke()
        cr.arc(s * 0.28, s * 0.36, s * 0.045, 0.0, 2.0 * math.pi)
        cr.fill()
        cr.arc(s * 0.72, s * 0.64, s * 0.045, 0.0, 2.0 * math.pi)
        cr.fill()
    elif iid == "diagnostics":
        # Output Distribution Simplex triangle + probability peak bars
        cr.move_to(cx, s * 0.16)
        cr.line_to(s * 0.84, s * 0.80)
        cr.line_to(s * 0.16, s * 0.80)
        cr.close_path()
        cr.stroke()
        cr.arc(cx, s * 0.54, s * 0.10, 0.0, 2.0 * math.pi)
        cr.fill()
        cr.move_to(cx, s * 0.16)
        cr.line_to(cx, s * 0.42)
        cr.stroke()
    elif iid == "evals":
        # Calibration bars + ascending trendline
        bars = ((0.20, 0.40), (0.42, 0.62), (0.64, 0.26))
        for bx, bh in bars:
            _round_rect(cr, s * bx, s * (0.82 - bh), s * 0.15, s * bh, s * 0.03)
            cr.fill()
        cr.move_to(s * 0.14, s * 0.84)
        cr.line_to(s * 0.86, s * 0.84)
        cr.stroke()
    elif iid == "safety":
        # Halbwachs / Supply-Chain verification shield + check
        cr.move_to(cx, s * 0.14)
        cr.line_to(s * 0.80, s * 0.26)
        cr.line_to(s * 0.80, s * 0.52)
        cr.curve_to(s * 0.80, s * 0.70, s * 0.64, s * 0.82, cx, s * 0.88)
        cr.curve_to(s * 0.36, s * 0.82, s * 0.20, s * 0.70, s * 0.20, s * 0.52)
        cr.line_to(s * 0.20, s * 0.26)
        cr.close_path()
        cr.stroke()
        cr.move_to(s * 0.36, s * 0.52)
        cr.line_to(s * 0.47, s * 0.63)
        cr.line_to(s * 0.66, s * 0.40)
        cr.stroke()
    elif iid == "sessions":
        # Immutable SHA-384 Archive Drawer (mirrors Ubuntu "Files, folders & search")
        _round_rect(cr, s * 0.18, s * 0.18, s * 0.64, s * 0.66, s * 0.07)
        cr.stroke()
        cr.move_to(s * 0.18, s * 0.50)
        cr.line_to(s * 0.82, s * 0.50)
        cr.stroke()
        cr.move_to(s * 0.40, s * 0.34)
        cr.line_to(s * 0.60, s * 0.34)
        cr.move_to(s * 0.40, s * 0.66)
        cr.line_to(s * 0.60, s * 0.66)
        cr.stroke()
    elif iid == "studio":
        # Camera / Capture & Creative Studio aperture (mirrors Ubuntu "Sound and media")
        _round_rect(cr, s * 0.14, s * 0.28, s * 0.72, s * 0.52, s * 0.08)
        cr.stroke()
        cr.move_to(s * 0.34, s * 0.28)
        cr.line_to(s * 0.40, s * 0.18)
        cr.line_to(s * 0.60, s * 0.18)
        cr.line_to(s * 0.66, s * 0.28)
        cr.stroke()
        cr.arc(cx, s * 0.54, s * 0.14, 0.0, 2.0 * math.pi)
        cr.stroke()
        cr.arc(cx, s * 0.54, s * 0.055, 0.0, 2.0 * math.pi)
        cr.fill()
    elif iid == "accessibility":
        # Universal Accessibility emblem inside circle (mirrors Ubuntu "Accessibility")
        cr.arc(cx, cy, s * 0.36, 0.0, 2.0 * math.pi)
        cr.stroke()
        cr.arc(cx, s * 0.33, s * 0.06, 0.0, 2.0 * math.pi)
        cr.fill()
        cr.move_to(s * 0.32, s * 0.46)
        cr.line_to(s * 0.68, s * 0.46)
        cr.move_to(cx, s * 0.46)
        cr.line_to(cx, s * 0.60)
        cr.line_to(s * 0.39, s * 0.74)
        cr.move_to(cx, s * 0.60)
        cr.line_to(s * 0.61, s * 0.74)
        cr.stroke()
    elif iid == "tips":
        # Exclamation badge in solid circle (mirrors Ubuntu "Tips & tricks")
        cr.arc(cx, cy, s * 0.36, 0.0, 2.0 * math.pi)
        cr.stroke()
        cr.move_to(cx, s * 0.30)
        cr.line_to(cx, s * 0.56)
        cr.stroke()
        cr.arc(cx, s * 0.69, s * 0.05, 0.0, 2.0 * math.pi)
        cr.fill()
    else:
        # Troubleshooting / Lifebuoy ring (mirrors Ubuntu "Get more help")
        cr.arc(cx, cy, s * 0.36, 0.0, 2.0 * math.pi)
        cr.stroke()
        cr.arc(cx, cy, s * 0.16, 0.0, 2.0 * math.pi)
        cr.stroke()
        for ang in (math.pi * 0.25, math.pi * 0.75, math.pi * 1.25, math.pi * 1.75):
            cr.move_to(cx + math.cos(ang) * s * 0.16, cy + math.sin(ang) * s * 0.16)
            cr.line_to(cx + math.cos(ang) * s * 0.36, cy + math.sin(ang) * s * 0.36)
        cr.stroke()

    return surf
