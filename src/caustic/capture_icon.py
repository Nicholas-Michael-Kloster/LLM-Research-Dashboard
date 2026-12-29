"""Deterministic Cairo vector renderer for the GEM Capture Z2 desktop icon.

Matches the GEM Obsidian squircle crowned with Nuclide's Rule-of-3 optical triad:
Blue (#2563EB) | Black (#111827) | Pink (#EC4899), featuring a crisp viewfinder
aperture, Pink record lens core, and Blue twin on-device audio waveform bars.
"""
from __future__ import annotations

import io
import math
from pathlib import Path
from typing import Any

CAPTURE_APP_ID = "com.nuclide.gem.capture"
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


def render_gem_capture_icon_surface(size: int = 256) -> Any:
    """Render the Z2 GEM Capture icon onto a transparent Cairo ARGB32 surface."""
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

    # Mineral Light squircle border rim
    _round_rect(cr, pad, pad, w, w, rad)
    cr.set_source_rgba(*MINERAL_RIM_RGBA)
    cr.set_line_width(max(1.2, s * (4.5 / 180.0)))
    cr.stroke()

    # Viewfinder corner brackets (crisp white)
    x0 = s * (42.0 / 180.0)
    y0 = s * (46.0 / 180.0)
    x1 = s * (138.0 / 180.0)
    y1 = s * (114.0 / 180.0)
    arm = s * (18.0 / 180.0)
    cr.set_source_rgb(*WHITE_RGB)
    cr.set_line_width(max(2.0, s * (8.5 / 180.0)))
    cr.set_line_cap(cairo.LINE_CAP_ROUND)
    cr.set_line_join(cairo.LINE_JOIN_ROUND)
    for (cx, cy, dx, dy) in (
        (x0, y0, arm, arm),
        (x1, y0, -arm, arm),
        (x0, y1, arm, -arm),
        (x1, y1, -arm, -arm),
    ):
        cr.move_to(cx + dx, cy)
        cr.line_to(cx, cy)
        cr.line_to(cx, cy + dy)
        cr.stroke()

    # Central Nuclide Pink record aperture core + crisp white ring
    cx = s * 0.50
    cy = s * (80.0 / 180.0)
    cr.set_source_rgb(*PINK_RGB)
    cr.arc(cx, cy, s * (16.5 / 180.0), 0.0, 2.0 * math.pi)
    cr.fill()

    # On-device stereo audio waveform bars in Nuclide Blue below the aperture
    bar_y = s * (134.0 / 180.0)
    bar_w = s * (8.0 / 180.0)
    heights = (12.0, 22.0, 30.0, 20.0, 28.0, 14.0)
    gap = s * (13.5 / 180.0)
    start_x = cx - ((len(heights) - 1) * gap) / 2.0
    cr.set_source_rgb(*BLUE_RGB)
    for i, bh_units in enumerate(heights):
        bh = s * (bh_units / 180.0)
        bx = start_x + i * gap - bar_w * 0.5
        by = bar_y - bh * 0.5
        _round_rect(cr, bx, by, bar_w, bh, bar_w * 0.45)
        cr.fill()

    return surf


def render_gem_capture_icon_png_bytes(size: int = 256) -> bytes:
    surf = render_gem_capture_icon_surface(size)
    buf = io.BytesIO()
    surf.write_to_png(buf)
    return buf.getvalue()


def render_gem_capture_icon_png(size: int, dst: Path) -> Path:
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_bytes(render_gem_capture_icon_png_bytes(size))
    return dst


def render_gem_capture_icon_pixbuf(size: int = 48) -> Any:
    """Return a GdkPixbuf.Pixbuf for GTK3 window icon attachment."""
    import gi

    gi.require_version("GdkPixbuf", "2.0")
    from gi.repository import GdkPixbuf

    loader = GdkPixbuf.PixbufLoader.new_with_type("png")
    loader.write(render_gem_capture_icon_png_bytes(size))
    loader.close()
    return loader.get_pixbuf()
