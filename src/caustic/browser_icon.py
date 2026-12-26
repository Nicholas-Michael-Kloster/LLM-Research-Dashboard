"""Deterministic Cairo vector renderer for the GEM Browser Z2 icon.

Matches the GEMZ / Rome OS Obsidian `[ G ]` squircle crowned with GEM's
Blue (#2563EB) | Black (#111827) | Pink (#EC4899) triad and pink G crossbar.
"""
from __future__ import annotations

import io
import math
from pathlib import Path
from typing import Any

BROWSER_APP_ID = "com.nuclide.gem.browser"
ICONS_DIR = Path(__file__).resolve().parent / "icons"

PANEL_RGB = (0x14 / 255.0, 0x14 / 255.0, 0x18 / 255.0)
BLUE_RGB = (0x25 / 255.0, 0x63 / 255.0, 0xEB / 255.0)
BLACK_RGB = (0x11 / 255.0, 0x18 / 255.0, 0x27 / 255.0)
PINK_RGB = (0xEC / 255.0, 0x48 / 255.0, 0x99 / 255.0)
WHITE_RGB = (0xFC / 255.0, 0xFD / 255.0, 0xFF / 255.0)
MINERAL_RIM_RGBA = (0x87 / 255.0, 0xBC / 255.0, 0xCA / 255.0, 0.38)


def _round_rect(cr: Any, x: float, y: float, w: float, h: float, r: float) -> None:
    cr.new_sub_path()
    cr.arc(x + w - r, y + r, r, -math.pi / 2.0, 0.0)
    cr.arc(x + w - r, y + h - r, r, 0.0, math.pi / 2.0)
    cr.arc(x + r, y + h - r, r, math.pi / 2.0, math.pi)
    cr.arc(x + r, y + r, r, math.pi, 1.5 * math.pi)
    cr.close_path()


def render_gem_browser_icon_surface(size: int = 256) -> Any:
    """Render the Z2 GEM Browser icon onto a transparent Cairo ARGB32 surface."""
    import cairo

    s = float(max(16, int(size)))
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, int(s), int(s))
    cr = cairo.Context(surf)
    cr.set_antialias(cairo.ANTIALIAS_BEST)

    pad = s * (12.0 / 180.0)
    w = s - 2.0 * pad
    rad = s * (46.0 / 180.0)

    # Matte Obsidian squircle body + clipped Blue | Black | Pink top crown
    cr.save()
    _round_rect(cr, pad, pad, w, w, rad)
    cr.set_source_rgb(*PANEL_RGB)
    cr.fill_preserve()
    cr.clip()

    bar_h = s * (14.0 / 180.0)
    third = w / 3.0
    for idx, col in enumerate((BLUE_RGB, BLACK_RGB, PINK_RGB)):
        cr.rectangle(pad + idx * third, pad, third + 0.5, bar_h)
        cr.set_source_rgb(*col)
        cr.fill()
    cr.restore()

    # Subtle Mineral Light squircle border rim
    _round_rect(cr, pad, pad, w, w, rad)
    cr.set_source_rgba(*MINERAL_RIM_RGBA)
    cr.set_line_width(max(1.2, s * (4.5 / 180.0)))
    cr.stroke()

    # Crisp geometric uppercase G centered below the triad crown
    cx = s * 0.50
    cy = s * (95.0 / 180.0)
    g_rad = s * (42.5 / 180.0)
    lw = s * (16.2 / 180.0)

    cr.set_line_width(lw)
    cr.set_line_cap(cairo.LINE_CAP_BUTT)
    cr.set_source_rgb(*WHITE_RGB)
    cr.new_sub_path()
    cr.arc(cx, cy, g_rad, math.radians(4.0), math.radians(318.0))
    cr.stroke()

    # Pink crossbar + lower riser accent
    cr.set_source_rgb(*PINK_RGB)
    cr.rectangle(cx - s * (2.5 / 180.0), cy - lw * 0.48, g_rad + lw * 0.50, lw * 0.96)
    cr.fill()
    cr.rectangle(cx + g_rad - lw * 0.50, cy - lw * 0.48, lw, g_rad * 0.52)
    cr.fill()

    return surf


def render_gem_browser_icon_png_bytes(size: int = 256) -> bytes:
    surf = render_gem_browser_icon_surface(size)
    buf = io.BytesIO()
    surf.write_to_png(buf)
    return buf.getvalue()


def render_gem_browser_icon_png(size: int, dst: Path) -> Path:
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_bytes(render_gem_browser_icon_png_bytes(size))
    return dst


def render_gem_browser_icon_pil(size: int = 256) -> Any:
    from PIL import Image

    return Image.open(io.BytesIO(render_gem_browser_icon_png_bytes(size))).convert("RGBA")


def render_gem_browser_icon_pixbuf(size: int = 48) -> Any:
    """Return a GdkPixbuf.Pixbuf for GTK3 window icon attachment."""
    import gi

    gi.require_version("GdkPixbuf", "2.0")
    from gi.repository import GdkPixbuf

    loader = GdkPixbuf.PixbufLoader.new_with_type("png")
    loader.write(render_gem_browser_icon_png_bytes(size))
    loader.close()
    return loader.get_pixbuf()
