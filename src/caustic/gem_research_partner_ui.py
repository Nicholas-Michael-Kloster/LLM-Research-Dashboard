"""Native GTK3 Model-Authored Research Partner Sanctuary UI for GEM.

Brings the full split-pane Sanctuary experience (Living Visual Stage + multi-tab
custom-skinned VTE 2.91 terminal + live grounded chat + Lume neural voice +
host consent governance) into GEM as a normal, first-class native ability.

Key Design Principle:
  The AI model authors its own Sanctuary (name, aesthetic palette with WCAG AA
  enforcement, procedural geometric visual architecture, 10x16 emblem, divider
  motif, typography, Lume voice, and epistemic charter). The human chooses which
  model to host, sets hardware/autonomy consent boundaries, and can invite the
  model to redesign its Sanctuary or (with explicit L3 opt-in + 1-click revert)
  style GEM's workspace.

Theme-neutral outer GTK3 CSS (zero `background-color`, zero U+2014 em dashes).
All 7 non-clinical constitutional invariants enforced visibly on the stage.
Axiom: measurement != evidence != belief update != action
"""
from __future__ import annotations

import base64
import functools
import http.server
import json
import math
import os
from pathlib import Path
import shutil
import socketserver
import subprocess
import sys
import tempfile
import threading
import time
from typing import Any, Callable, Mapping
import urllib.request

import cairo

from .ccpm_kernel import constitutional_metadata
from .gem_research_partner import (
    AUTONOMY_TIERS,
    DEFAULT_OLLAMA_URL,
    RESEARCH_PARTNER_CONTRACT,
    SANCTUARY_MOOD_ORDER,
    SANCTUARY_MOOD_PRESETS,
    VISUAL_ARCHITECTURE_LABELS,
    ResearchPartnerStore,
    build_partner_shell_rc,
    chat_with_partner,
    clean_text,
    discover_partner_models,
    export_partner_bundle,
    hex_to_rgb,
    import_partner_bundle,
    inspect_partner_bundle,
    is_loopback_endpoint,
    normalize_hex,
    run_partner_smoke_rubric,
    shift_partner_mood,
)

# Strictly theme-neutral GTK3 CSS (zero `background-color`, zero hardcoded dark fills)
RESEARCH_PARTNER_CSS: str = """
.gem-rp-topbar {
    padding: 6px 10px;
    border-bottom: 1px solid alpha(@theme_fg_color, 0.12);
}
.gem-rp-title {
    font-weight: 700;
    font-size: 13px;
    letter-spacing: 0.6px;
}
.gem-rp-badge {
    border-radius: 999px;
    padding: 2px 9px;
    font-size: 10.5px;
    font-weight: 600;
    border: 1px solid alpha(@theme_fg_color, 0.18);
    background: alpha(@theme_fg_color, 0.045);
}
.gem-rp-badge-accent {
    border-color: alpha(#ec4899, 0.62);
    background: alpha(#ec4899, 0.14);
}
.gem-rp-badge-blue {
    border-color: alpha(#60a5fa, 0.62);
    background: alpha(#3b82f6, 0.14);
}
.gem-rp-badge-warn {
    border-color: alpha(#f59e0b, 0.70);
    background: alpha(#f59e0b, 0.16);
}
.gem-rp-btn {
    border-radius: 7px;
    padding: 4px 9px;
    border: 1px solid alpha(@theme_fg_color, 0.16);
    background: alpha(@theme_fg_color, 0.04);
    background-image: none;
    box-shadow: none;
    font-size: 11px;
    font-weight: 600;
    min-height: 24px;
}
.gem-rp-btn:hover {
    border-color: alpha(#ec4899, 0.58);
    background: alpha(#ec4899, 0.14);
}
.gem-rp-btn-primary {
    border-radius: 7px;
    padding: 4px 10px;
    border: 1px solid alpha(#ec4899, 0.75);
    background: alpha(#ec4899, 0.22);
    background-image: none;
    box-shadow: none;
    font-size: 11px;
    font-weight: 700;
    min-height: 24px;
}
.gem-rp-btn-primary:hover {
    background: alpha(#ec4899, 0.34);
}
.gem-rp-btn-stop {
    border-radius: 7px;
    padding: 4px 9px;
    border: 1px solid alpha(#ef4444, 0.68);
    background: alpha(#ef4444, 0.16);
    background-image: none;
    box-shadow: none;
    font-size: 11px;
    font-weight: 700;
    min-height: 24px;
}
.gem-rp-chip {
    border-radius: 6px;
    padding: 3px 7px;
    border: 1px solid alpha(@theme_fg_color, 0.15);
    background: alpha(@theme_fg_color, 0.035);
    background-image: none;
    box-shadow: none;
    font-size: 10.5px;
    font-weight: 600;
    min-height: 22px;
    min-width: 0;
}
.gem-rp-chip:hover {
    border-color: alpha(#60a5fa, 0.58);
    background: alpha(#3b82f6, 0.14);
}
.gem-rp-chip-active {
    border-color: alpha(#ec4899, 0.78);
    background: alpha(#ec4899, 0.22);
    font-weight: 700;
}
.gem-rp-stage-pane {
    padding: 8px 10px;
    border-right: 1px solid alpha(@theme_fg_color, 0.12);
}
.gem-rp-caption {
    padding: 6px 9px;
    border-radius: 7px;
    border: 1px solid alpha(@theme_fg_color, 0.14);
    border-left: 3px solid alpha(#ec4899, 0.85);
    background: alpha(@theme_fg_color, 0.035);
    font-size: 11.5px;
    font-style: italic;
}
.gem-rp-card {
    padding: 10px 12px;
    border-radius: 10px;
    border: 1px solid alpha(@theme_fg_color, 0.14);
    background: alpha(@theme_fg_color, 0.032);
}
.gem-rp-chat-user {
    padding: 8px 11px;
    border-radius: 9px;
    border: 1px solid alpha(#60a5fa, 0.38);
    background: alpha(#3b82f6, 0.09);
}
.gem-rp-chat-ai {
    padding: 8px 11px;
    border-radius: 9px;
    border: 1px solid alpha(#ec4899, 0.38);
    background: alpha(#ec4899, 0.07);
}
.gem-rp-mono {
    font-family: monospace;
    font-size: 10.5px;
}
.gem-rp-statusbar {
    padding: 4px 10px;
    border-top: 1px solid alpha(@theme_fg_color, 0.11);
    font-size: 10.5px;
    opacity: 0.82;
}
.gem-rp-summon-bar {
    padding: 8px 10px;
    border-bottom: 1px solid alpha(#ec4899, 0.35);
    background: linear-gradient(90deg, alpha(#3b82f6, 0.09), alpha(#ec4899, 0.09));
}
"""

_WEB_STUDIO_DIR = Path.home() / "research" / "Zoe" / "zoe-body-studio" / "web_studio"


def render_partner_window_icon_surface(partner: Mapping[str, Any] | None = None, *, size: int = 128) -> cairo.ImageSurface:
    """Render a crisp high-DPI Sanctuary icon in the active partner's current colors and mood."""
    sz = max(32, int(size))
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, sz, sz)
    cr = cairo.Context(surf)
    cr.set_antialias(cairo.ANTIALIAS_BEST)

    pal = (partner or {}).get("palette") if isinstance(partner, Mapping) else {}
    pal = pal if isinstance(pal, Mapping) else {}
    bg_r, bg_g, bg_b = hex_to_rgb(str(pal.get("bg") or "#0B0B10"))
    ac_r, ac_g, ac_b = hex_to_rgb(str(pal.get("accent") or "#EC4899"))
    sf_r, sf_g, sf_b = hex_to_rgb(str(pal.get("soft") or "#60A5FA"))
    fg_r, fg_g, fg_b = hex_to_rgb(str(pal.get("fg") or "#F8FAFC"))

    pad = sz * 0.055
    w = sz - 2.0 * pad
    rad = sz * 0.22

    # 1. Obsidian squircle badge
    _rounded_rect(cr, pad, pad, w, w, rad)
    bg_grad = cairo.LinearGradient(pad, pad, pad + w, pad + w)
    bg_grad.add_color_stop_rgb(0.0, max(0.02, bg_r / 255.0 * 1.15), max(0.02, bg_g / 255.0 * 1.15), max(0.04, bg_b / 255.0 * 1.25))
    bg_grad.add_color_stop_rgb(1.0, bg_r / 255.0 * 0.55, bg_g / 255.0 * 0.55, bg_b / 255.0 * 0.65)
    cr.set_source(bg_grad)
    cr.fill_preserve()

    # Dual-tone optical rim border
    rim = cairo.LinearGradient(pad, pad, pad + w, pad + w)
    rim.add_color_stop_rgba(0.0, sf_r / 255.0, sf_g / 255.0, sf_b / 255.0, 0.92)
    rim.add_color_stop_rgba(0.5, ac_r / 255.0, ac_g / 255.0, ac_b / 255.0, 0.96)
    rim.add_color_stop_rgba(1.0, fg_r / 255.0, fg_g / 255.0, fg_b / 255.0, 0.72)
    cr.set_source(rim)
    cr.set_line_width(max(2.0, sz * 0.032))
    cr.stroke()

    cx = sz * 0.5
    cy = sz * 0.51

    # 2. Inner radial luminescence
    glow = cairo.RadialGradient(cx, cy, sz * 0.03, cx, cy, sz * 0.38)
    glow.add_color_stop_rgba(0.0, ac_r / 255.0, ac_g / 255.0, ac_b / 255.0, 0.45)
    glow.add_color_stop_rgba(0.55, sf_r / 255.0, sf_g / 255.0, sf_b / 255.0, 0.16)
    glow.add_color_stop_rgba(1.0, bg_r / 255.0, bg_g / 255.0, bg_b / 255.0, 0.0)
    cr.set_source(glow)
    _rounded_rect(cr, pad + 2, pad + 2, w - 4, w - 4, rad - 2)
    cr.fill()

    # 3. Tilted astrolabe orbit ring
    cr.save()
    cr.translate(cx, cy)
    cr.rotate(-0.38)
    cr.scale(1.0, 0.42)
    cr.arc(0.0, 0.0, sz * 0.34, 0.0, 2.0 * math.pi)
    cr.set_source_rgba(sf_r / 255.0, sf_g / 255.0, sf_b / 255.0, 0.78)
    cr.set_line_width(max(1.6, sz * 0.022))
    cr.stroke()
    cr.restore()

    # 4. Faceted Cathedral Lancet / Diamond Sanctuary Prism
    top_y = sz * 0.17
    bot_y = sz * 0.83
    mid_y = sz * 0.50
    half_x = sz * 0.23
    # Left facet (soft accent)
    cr.move_to(cx, top_y)
    cr.line_to(cx - half_x, mid_y)
    cr.line_to(cx, bot_y)
    cr.close_path()
    cr.set_source_rgba(sf_r / 255.0, sf_g / 255.0, sf_b / 255.0, 0.82)
    cr.fill()
    # Right facet (primary accent)
    cr.move_to(cx, top_y)
    cr.line_to(cx + half_x, mid_y)
    cr.line_to(cx, bot_y)
    cr.close_path()
    cr.set_source_rgba(ac_r / 255.0, ac_g / 255.0, ac_b / 255.0, 0.90)
    cr.fill()
    # Facet highlight outline
    cr.move_to(cx, top_y)
    cr.line_to(cx + half_x, mid_y)
    cr.line_to(cx, bot_y)
    cr.line_to(cx - half_x, mid_y)
    cr.close_path()
    cr.set_source_rgba(fg_r / 255.0, fg_g / 255.0, fg_b / 255.0, 0.92)
    cr.set_line_width(max(1.2, sz * 0.018))
    cr.stroke()

    # 5. Luminous 4-point core star
    sr = sz * 0.135
    ir = sr * 0.30
    cr.move_to(cx, mid_y - sr)
    cr.line_to(cx + ir, mid_y - ir)
    cr.line_to(cx + sr, mid_y)
    cr.line_to(cx + ir, mid_y + ir)
    cr.line_to(cx, mid_y + sr)
    cr.line_to(cx - ir, mid_y + ir)
    cr.line_to(cx - sr, mid_y)
    cr.line_to(cx - ir, mid_y - ir)
    cr.close_path()
    cr.set_source_rgba(1.0, 1.0, 1.0, 0.98)
    cr.fill()

    return surf


def render_partner_window_icon_pixbuf(partner: Mapping[str, Any] | None = None, *, size: int = 128) -> Any:
    """Convert the live Cairo Sanctuary icon into a GdkPixbuf for GTK window & Dock branding."""
    import gi

    gi.require_version("Gdk", "3.0")
    from gi.repository import Gdk

    surf = render_partner_window_icon_surface(partner, size=size)
    return Gdk.pixbuf_get_from_surface(surf, 0, 0, surf.get_width(), surf.get_height())


def _rounded_rect(cr: cairo.Context, x: float, y: float, w: float, h: float, r: float) -> None:
    r = max(0.0, min(r, w * 0.5, h * 0.5))
    cr.new_sub_path()
    cr.arc(x + w - r, y + r, r, -math.pi * 0.5, 0.0)
    cr.arc(x + w - r, y + h - r, r, 0.0, math.pi * 0.5)
    cr.arc(x + r, y + h - r, r, math.pi * 0.5, math.pi)
    cr.arc(x + r, y + r, r, math.pi, math.pi * 1.5)
    cr.close_path()


def render_partner_emblem_to_cairo(
    cr: cairo.Context,
    w: float,
    h: float,
    partner: Mapping[str, Any],
    *,
    phase: float = 0.0,
    runtime_state: str = "IDLE",
    hover_nx: float = 0.0,
    hover_ny: float = 0.0,
    glow_enabled: bool = True,
) -> None:
    """Render the AI model's self-authored procedural visual stage artwork in crisp high-DPI Cairo."""
    pal = partner.get("palette") or {}
    vs = partner.get("visual_stage") or {}
    bg_r, bg_g, bg_b = hex_to_rgb(str(pal.get("bg") or "#0A101D"))
    fg_r, fg_g, fg_b = hex_to_rgb(str(pal.get("fg") or "#E8F1FF"))
    ac_r, ac_g, ac_b = hex_to_rgb(str(pal.get("accent") or "#3B82F6"))
    sf_r, sf_g, sf_b = hex_to_rgb(str(pal.get("soft") or "#93C5FD"))
    bd_r, bd_g, bd_b = hex_to_rgb(str(pal.get("border") or "#1E3A5F"))
    hl_r, hl_g, hl_b = hex_to_rgb(str(pal.get("highlight_bg") or "#152642"))

    arch = str(vs.get("architecture") or "cathedral_prism")
    sym = max(3, min(12, int(vs.get("symmetry_order") or 6)))
    seed = int(vs.get("seed") or 17)
    monogram = str(partner.get("monogram") or "RP")[:3].upper()

    cx = w * 0.5 + (hover_nx * 8.0 if glow_enabled else 0.0)
    cy = h * 0.46 + (hover_ny * 6.0 if glow_enabled else 0.0)
    rad = min(w, h) * 0.34

    pulse = 0.5 + 0.5 * math.sin(phase)
    speaking = runtime_state == "SPEAKING"
    computing = runtime_state == "COMPUTING"
    abstaining = runtime_state == "ABSTAINING"

    # 1. Backdrop fill + radial sanctuary light field
    cr.set_source_rgb(bg_r / 255.0, bg_g / 255.0, bg_b / 255.0)
    cr.paint()

    aura_a = (0.36 + 0.16 * pulse) if speaking else (0.28 + 0.12 * pulse if computing else (0.20 + 0.06 * pulse if glow_enabled else 0.12))
    grad = cairo.RadialGradient(cx, cy, rad * 0.10, cx, cy, max(w, h) * 0.72)
    if abstaining:
        grad.add_color_stop_rgba(0.0, 0.96, 0.62, 0.04, aura_a)
    else:
        grad.add_color_stop_rgba(0.0, ac_r / 255.0, ac_g / 255.0, ac_b / 255.0, aura_a)
    grad.add_color_stop_rgba(0.50, bd_r / 255.0, bd_g / 255.0, bd_b / 255.0, aura_a * 0.55)
    grad.add_color_stop_rgba(1.0, bg_r / 255.0, bg_g / 255.0, bg_b / 255.0, 0.0)
    cr.set_source(grad)
    cr.paint()

    # 2. Subtle architectural drafting grid backdrop
    step = max(24.0, min(w, h) / 14.0)
    cr.set_source_rgba(bd_r / 255.0, bd_g / 255.0, bd_b / 255.0, 0.22)
    cr.set_line_width(0.75)
    gx = step
    while gx < w:
        cr.move_to(gx, 0.0)
        cr.line_to(gx, h)
        gx += step
    gy = step
    while gy < h:
        cr.move_to(0.0, gy)
        cr.line_to(w, gy)
        gy += step
    cr.stroke()

    # 3. Model-authored visual architecture centerpiece
    rot_base = (seed % 360) * math.pi / 180.0 + (phase * 0.12 if computing else phase * 0.025 if glow_enabled else 0.0)

    if arch == "rome_aes_vdi":
        # Classic stacked GEM AES window frames + faceted Presentation Team diamond
        for idx_w, (dx, dy, ww, hh, is_top) in enumerate((
            (-rad * 0.88, -rad * 0.82, rad * 1.38, rad * 0.96, False),
            (-rad * 0.68, rad * 0.04, rad * 1.24, rad * 0.84, False),
            (-rad * 0.42, -rad * 0.46, rad * 1.38, rad * 1.06, True),
        )):
            wx, wy = cx + dx, cy + dy
            cr.set_source_rgba(bg_r / 255.0, bg_g / 255.0, bg_b / 255.0, 0.92 if is_top else 0.78)
            cr.rectangle(wx, wy, ww, hh)
            cr.fill()
            cr.set_source_rgba(hl_r / 255.0, hl_g / 255.0, hl_b / 255.0, 0.95)
            cr.rectangle(wx, wy, ww, 16.0)
            cr.fill()
            cr.set_source_rgba((ac_r if is_top else bd_r) / 255.0, (ac_g if is_top else bd_g) / 255.0, (ac_b if is_top else bd_b) / 255.0, 0.90 if is_top else 0.65)
            cr.set_line_width(1.5 if is_top else 1.0)
            cr.rectangle(wx, wy, ww, hh)
            cr.stroke()
            cr.move_to(wx, wy + 16.0)
            cr.line_to(wx + ww, wy + 16.0)
            cr.stroke()
        # Faceted diamond inside top Presentation Team window
        dcx, dcy = cx + rad * 0.27, cy + rad * 0.14
        dr = rad * 0.34
        cr.move_to(dcx, dcy - dr)
        cr.line_to(dcx + dr * 0.7, dcy)
        cr.line_to(dcx, dcy + dr)
        cr.line_to(dcx - dr * 0.7, dcy)
        cr.close_path()
        cr.set_source_rgba(ac_r / 255.0, ac_g / 255.0, ac_b / 255.0, 0.48)
        cr.fill_preserve()
        cr.set_source_rgba(fg_r / 255.0, fg_g / 255.0, fg_b / 255.0, 0.92)
        cr.set_line_width(1.4)
        cr.stroke()

    elif arch == "cathedral_prism":
        # Gothic lancet frame + stained glass petals + central faceted prism
        for k in range(sym):
            ang = rot_base + k * (2.0 * math.pi / sym)
            x1 = cx + math.cos(ang) * rad * 1.16
            y1 = cy + math.sin(ang) * rad * 1.16
            cr.set_source_rgba(bd_r / 255.0, bd_g / 255.0, bd_b / 255.0, 0.65)
            cr.set_line_width(1.2)
            cr.move_to(cx, cy)
            cr.line_to(x1, y1)
            cr.stroke()
            # Rose stained-glass facet
            ang2 = ang + (math.pi / sym)
            px = cx + math.cos(ang2) * rad * 0.88
            py = cy + math.sin(ang2) * rad * 0.88
            cr.move_to(cx, cy)
            cr.line_to(cx + math.cos(ang) * rad * 0.65, cy + math.sin(ang) * rad * 0.65)
            cr.line_to(px, py)
            cr.line_to(cx + math.cos(ang + 2.0 * math.pi / sym) * rad * 0.65, cy + math.sin(ang + 2.0 * math.pi / sym) * rad * 0.65)
            cr.close_path()
            cr.set_source_rgba(ac_r / 255.0, ac_g / 255.0, ac_b / 255.0, 0.16 if k % 2 == 0 else 0.09)
            cr.fill_preserve()
            cr.set_source_rgba(sf_r / 255.0, sf_g / 255.0, sf_b / 255.0, 0.42)
            cr.set_line_width(1.0)
            cr.stroke()
        # Outer gothic arch halo
        cr.set_source_rgba(ac_r / 255.0, ac_g / 255.0, ac_b / 255.0, 0.72)
        cr.set_line_width(1.8)
        cr.arc(cx, cy, rad * 1.05, 0.0, 2.0 * math.pi)
        cr.stroke()

    elif arch == "orbital_astrolabe":
        for ring_i, frac in enumerate((1.12, 0.88, 0.64, 0.40)):
            cr.save()
            cr.translate(cx, cy)
            cr.rotate(rot_base * (1.0 if ring_i % 2 == 0 else -0.7) + ring_i * 0.55)
            cr.scale(1.0, 0.56 + 0.12 * (ring_i % 3))
            cr.arc(0.0, 0.0, rad * frac, 0.0, 2.0 * math.pi)
            cr.set_source_rgba(
                (sf_r if ring_i % 2 else ac_r) / 255.0,
                (sf_g if ring_i % 2 else ac_g) / 255.0,
                (sf_b if ring_i % 2 else ac_b) / 255.0,
                0.76 - ring_i * 0.11,
            )
            cr.set_line_width(1.8 - ring_i * 0.25)
            cr.stroke()
            cr.restore()
        # Orbital nodes
        for k in range(sym):
            ang = rot_base * 1.4 + k * (2.0 * math.pi / sym)
            nx = cx + math.cos(ang) * rad * 0.88
            ny = cy + math.sin(ang) * rad * 0.54
            cr.arc(nx, ny, 4.2, 0.0, 2.0 * math.pi)
            cr.set_source_rgba(fg_r / 255.0, fg_g / 255.0, fg_b / 255.0, 0.90)
            cr.fill()

    elif arch == "crystalline_lattice":
        for layer, frac in enumerate((1.08, 0.78, 0.48)):
            pts = [
                (
                    cx + math.cos(rot_base + layer * 0.35 + i * 2.0 * math.pi / sym) * rad * frac,
                    cy + math.sin(rot_base + layer * 0.35 + i * 2.0 * math.pi / sym) * rad * frac,
                )
                for i in range(sym)
            ]
            cr.move_to(*pts[0])
            for px, py in pts[1:]:
                cr.line_to(px, py)
            cr.close_path()
            cr.set_source_rgba(ac_r / 255.0, ac_g / 255.0, ac_b / 255.0, 0.12 + 0.06 * layer)
            cr.fill_preserve()
            cr.set_source_rgba(sf_r / 255.0, sf_g / 255.0, sf_b / 255.0, 0.55 + 0.12 * layer)
            cr.set_line_width(1.5 - layer * 0.2)
            cr.stroke()
            # Chord connections
            cr.set_source_rgba(ac_r / 255.0, ac_g / 255.0, ac_b / 255.0, 0.34)
            cr.set_line_width(0.85)
            for i in range(sym):
                px, py = pts[i]
                qx, qy = pts[(i + 2) % sym]
                cr.move_to(px, py)
                cr.line_to(qx, qy)
            cr.stroke()

    elif arch == "wavefront_interference":
        f1x, f1y = cx - rad * 0.36, cy
        f2x, f2y = cx + rad * 0.36, cy
        for k in range(1, 7):
            rr = rad * 0.18 * k
            alpha = max(0.12, 0.66 - k * 0.08)
            cr.set_source_rgba(ac_r / 255.0, ac_g / 255.0, ac_b / 255.0, alpha)
            cr.set_line_width(1.25)
            cr.arc(f1x, f1y, rr, 0.0, 2.0 * math.pi)
            cr.stroke()
            cr.set_source_rgba(sf_r / 255.0, sf_g / 255.0, sf_b / 255.0, alpha * 0.85)
            cr.arc(f2x, f2y, rr, 0.0, 2.0 * math.pi)
            cr.stroke()
        # Lissajous standing wave
        cr.set_source_rgba(fg_r / 255.0, fg_g / 255.0, fg_b / 255.0, 0.72)
        cr.set_line_width(1.6)
        steps = 120
        for i in range(steps + 1):
            t = (i / steps) * 2.0 * math.pi
            lx = cx + math.sin(3.0 * t + rot_base) * rad * 0.72
            ly = cy + math.sin(2.0 * t) * rad * 0.52
            if i == 0:
                cr.move_to(lx, ly)
            else:
                cr.line_to(lx, ly)
        cr.stroke()

    elif arch == "botanical_rosette":
        golden_ang = math.pi * (3.0 - math.sqrt(5.0))
        n_petals = 24 + (sym * 3)
        for i in range(1, n_petals + 1):
            ang = i * golden_ang + rot_base * 0.4
            dist = rad * 1.05 * math.sqrt(i / n_petals)
            px = cx + math.cos(ang) * dist
            py = cy + math.sin(ang) * dist
            prad = max(3.5, rad * 0.14 * (1.0 - 0.45 * (i / n_petals)))
            cr.arc(px, py, prad, 0.0, 2.0 * math.pi)
            t = i / n_petals
            cr.set_source_rgba(
                (ac_r * (1.0 - t) + sf_r * t) / 255.0,
                (ac_g * (1.0 - t) + sf_g * t) / 255.0,
                (ac_b * (1.0 - t) + sf_b * t) / 255.0,
                0.28 + 0.35 * (1.0 - t),
            )
            cr.fill_preserve()
            cr.set_source_rgba(fg_r / 255.0, fg_g / 255.0, fg_b / 255.0, 0.25)
            cr.set_line_width(0.75)
            cr.stroke()

    else:
        # monolith_grid: 1987 chamfered drafting monolith + perspective meridian
        mw = rad * 1.12
        mh = rad * 1.56
        mx = cx - mw * 0.5
        my = cy - mh * 0.5
        ch = 16.0
        cr.move_to(mx + ch, my)
        cr.line_to(mx + mw - ch, my)
        cr.line_to(mx + mw, my + ch)
        cr.line_to(mx + mw, my + mh - ch)
        cr.line_to(mx + mw - ch, my + mh)
        cr.line_to(mx + ch, my + mh)
        cr.line_to(mx, my + mh - ch)
        cr.line_to(mx, my + ch)
        cr.close_path()
        cr.set_source_rgba(hl_r / 255.0, hl_g / 255.0, hl_b / 255.0, 0.72)
        cr.fill_preserve()
        cr.set_source_rgba(ac_r / 255.0, ac_g / 255.0, ac_b / 255.0, 0.85)
        cr.set_line_width(2.0)
        cr.stroke()
        # Internal calibration meridian lines
        for row in range(1, sym):
            ry = my + (mh * row / sym)
            cr.set_source_rgba(sf_r / 255.0, sf_g / 255.0, sf_b / 255.0, 0.32)
            cr.set_line_width(1.0)
            cr.move_to(mx + 14.0, ry)
            cr.line_to(mx + mw - 14.0, ry)
            cr.stroke()

    # 4. Central Luminous Core + Monogram Seal
    core_r = rad * 0.30
    cr.arc(cx, cy, core_r, 0.0, 2.0 * math.pi)
    cr.set_source_rgba(bg_r / 255.0, bg_g / 255.0, bg_b / 255.0, 0.88)
    cr.fill_preserve()
    cr.set_source_rgba(
        (0.96 if abstaining else ac_r / 255.0),
        (0.62 if abstaining else ac_g / 255.0),
        (0.04 if abstaining else ac_b / 255.0),
        0.92,
    )
    cr.set_line_width(2.2 if speaking else 1.6)
    cr.stroke()

    if speaking or computing:
        # Deterministic runtime state halo (no fake human emotions)
        ring_r = core_r + (10.0 + 9.0 * pulse if speaking else 12.0)
        cr.set_source_rgba(sf_r / 255.0, sf_g / 255.0, sf_b / 255.0, 0.65)
        cr.set_line_width(2.0)
        if computing:
            cr.arc(cx, cy, ring_r, phase * 1.4, phase * 1.4 + math.pi * 1.15)
        else:
            cr.arc(cx, cy, ring_r, 0.0, 2.0 * math.pi)
        cr.stroke()

    cr.set_source_rgba(fg_r / 255.0, fg_g / 255.0, fg_b / 255.0, 0.96)
    cr.select_font_face("DejaVu Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
    cr.set_font_size(max(16.0, core_r * 0.86))
    ext = cr.text_extents(monogram)
    cr.move_to(cx - ext.width * 0.5 - ext.x_bearing, cy + ext.height * 0.5)
    cr.show_text(monogram)


class _QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, format: str, *args: Any) -> None:
        return


class _Loopback3DServer:
    def __init__(self, directory: Path) -> None:
        handler = functools.partial(_QuietHandler, directory=str(directory))
        self.httpd = socketserver.TCPServer(("127.0.0.1", 0), handler)
        self.port = int(self.httpd.server_address[1])
        self._thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self._thread.start()

    @property
    def base_url(self) -> str:
        return f"http://127.0.0.1:{self.port}"

    def stop(self) -> None:
        try:
            self.httpd.shutdown()
            self.httpd.server_close()
        except Exception:
            pass


class PartnerVisualStage:
    """High-DPI Cairo viewport rendering Model-Authored Emblem, Portrait, or Full Body + Transparency Seal."""

    def __init__(self, partner: Mapping[str, Any]) -> None:
        import gi

        gi.require_version("Gtk", "3.0")
        gi.require_version("Gdk", "3.0")
        gi.require_version("GdkPixbuf", "2.0")
        from gi.repository import Gdk, GdkPixbuf, GLib, Gtk

        self._Gdk = Gdk
        self._GdkPixbuf = GdkPixbuf
        self._GLib = GLib
        self._Gtk = Gtk

        self.partner: dict[str, Any] = dict(partner)
        self.stage_mode: str = str((partner.get("visual_stage") or {}).get("default_view") or "emblem")
        self.fit_mode: str = str((partner.get("visual_stage") or {}).get("fit_mode") or "fit")
        self.glow_enabled: bool = bool((partner.get("visual_stage") or {}).get("aura_glow", True))
        self.runtime_state: str = "IDLE"  # IDLE | COMPUTING | SPEAKING | ABSTAINING | CAM_SNAPSHOT
        self._phase: float = 0.0
        self._hover_nx: float = 0.0
        self._hover_ny: float = 0.0
        self._pixbuf: Any = None
        self._pixbuf_path: str = ""
        self._scaled_key: tuple[str, int, int, str] | None = None
        self._scaled_pb: Any = None
        self._anim_id: int | None = None

        self.area = Gtk.DrawingArea()
        self.area.set_vexpand(True)
        self.area.set_hexpand(True)
        self.area.set_size_request(360, 380)
        self.area.add_events(
            Gdk.EventMask.POINTER_MOTION_MASK | Gdk.EventMask.LEAVE_NOTIFY_MASK
        )
        self.area.connect("draw", self._on_draw)
        self.area.connect("motion-notify-event", self._on_motion)
        self.area.connect("leave-notify-event", self._on_leave)
        self.widget = self.area

        self.set_partner(partner)
        self._anim_id = GLib.timeout_add(55, self._tick)

    def stop(self) -> None:
        if self._anim_id is not None:
            self._GLib.source_remove(self._anim_id)
            self._anim_id = None

    def set_partner(self, partner: Mapping[str, Any]) -> None:
        self.partner = dict(partner)
        vs = self.partner.get("visual_stage") or {}
        self.fit_mode = str(vs.get("fit_mode") or "fit")
        self.glow_enabled = bool(vs.get("aura_glow", True))
        def_view = str(vs.get("default_view") or "emblem")
        self.set_stage_mode(def_view)

    def set_stage_mode(self, mode: str) -> None:
        self.stage_mode = mode if mode in ("portrait", "fullbody", "emblem") else "emblem"
        vs = self.partner.get("visual_stage") or {}
        target = ""
        if self.stage_mode == "portrait":
            target = str(vs.get("portrait_path") or "")
        elif self.stage_mode == "fullbody":
            target = str(vs.get("fullbody_path") or vs.get("portrait_path") or "")
        self._load_pixbuf(target)
        self.area.queue_draw()

    def _load_pixbuf(self, path_str: str) -> None:
        self._scaled_key = None
        self._scaled_pb = None
        if path_str and Path(path_str).is_file():
            if path_str != self._pixbuf_path or self._pixbuf is None:
                try:
                    self._pixbuf = self._GdkPixbuf.Pixbuf.new_from_file(path_str)
                    self._pixbuf_path = path_str
                    return
                except Exception:
                    pass
        self._pixbuf = None
        self._pixbuf_path = ""

    def set_fit_mode(self, mode: str) -> None:
        self.fit_mode = "fill" if mode == "fill" else "fit"
        self._scaled_key = None
        self._scaled_pb = None
        self.area.queue_draw()

    def set_glow(self, enabled: bool) -> None:
        self.glow_enabled = bool(enabled)
        self.area.queue_draw()

    def set_runtime_state(self, state: str) -> None:
        self.runtime_state = str(state or "IDLE").upper()
        self.area.queue_draw()

    def _on_motion(self, widget: Any, ev: Any) -> bool:
        alloc = widget.get_allocation()
        if alloc.width > 0 and alloc.height > 0:
            self._hover_nx = max(-1.0, min(1.0, (ev.x / alloc.width) * 2.0 - 1.0))
            self._hover_ny = max(-1.0, min(1.0, (ev.y / alloc.height) * 2.0 - 1.0))
            if self.glow_enabled:
                self.area.queue_draw()
        return False

    def _on_leave(self, _w: Any, _ev: Any) -> bool:
        self._hover_nx = 0.0
        self._hover_ny = 0.0
        self.area.queue_draw()
        return False

    def _tick(self) -> bool:
        if not self.area.get_visible():
            return True
        if self.runtime_state != "IDLE" or self.glow_enabled:
            self._phase += 0.24 if self.runtime_state in ("SPEAKING", "COMPUTING") else 0.045
            self.area.queue_draw()
        return True

    def _get_scaled(self, target_w: int, target_h: int) -> Any:
        if self._pixbuf is None or target_w < 2 or target_h < 2:
            return None
        key = (self._pixbuf_path, target_w, target_h, self.fit_mode)
        if self._scaled_key != key or self._scaled_pb is None:
            self._scaled_pb = self._pixbuf.scale_simple(
                target_w, target_h, self._GdkPixbuf.InterpType.HYPER
            )
            self._scaled_key = key
        return self._scaled_pb

    def _on_draw(self, widget: Any, cr: cairo.Context) -> bool:
        alloc = widget.get_allocation()
        w = float(max(1, alloc.width))
        h = float(max(1, alloc.height))

        pal = self.partner.get("palette") or {}
        bg_r, bg_g, bg_b = hex_to_rgb(str(pal.get("bg") or "#0A101D"))
        ac_r, ac_g, ac_b = hex_to_rgb(str(pal.get("accent") or "#3B82F6"))
        bd_r, bd_g, bd_b = hex_to_rgb(str(pal.get("border") or "#1E3A5F"))
        sf_r, sf_g, sf_b = hex_to_rgb(str(pal.get("soft") or "#93C5FD"))

        cr.save()
        _rounded_rect(cr, 0.0, 0.0, w, h, 11.0)
        cr.clip()

        # Render either model's attached portrait/fullbody OR its self-authored procedural emblem
        if self.stage_mode in ("portrait", "fullbody") and self._pixbuf is not None:
            cr.set_source_rgb(bg_r / 255.0, bg_g / 255.0, bg_b / 255.0)
            cr.paint()

            pulse = 0.5 + 0.5 * math.sin(self._phase)
            aura_a = (0.32 + 0.14 * pulse) if self.runtime_state == "SPEAKING" else (0.18 + 0.06 * pulse if self.glow_enabled else 0.12)
            cx = w * 0.5 + (self._hover_nx * 12.0 if self.glow_enabled else 0.0)
            cy = h * 0.44 + (self._hover_ny * 8.0 if self.glow_enabled else 0.0)
            grad = cairo.RadialGradient(cx, cy, min(w, h) * 0.08, cx, cy, max(w, h) * 0.72)
            grad.add_color_stop_rgba(0.0, ac_r / 255.0, ac_g / 255.0, ac_b / 255.0, aura_a)
            grad.add_color_stop_rgba(0.55, bd_r / 255.0, bd_g / 255.0, bd_b / 255.0, aura_a * 0.55)
            grad.add_color_stop_rgba(1.0, bg_r / 255.0, bg_g / 255.0, bg_b / 255.0, 0.0)
            cr.set_source(grad)
            cr.paint()

            src_w = float(self._pixbuf.get_width())
            src_h = float(self._pixbuf.get_height())
            pad = 0.0 if self.fit_mode == "fill" else 14.0
            avail_w = max(32.0, w - 2.0 * pad)
            avail_h = max(32.0, h - 2.0 * pad - (30.0 if self.fit_mode == "fit" else 0.0))

            if self.fit_mode == "fill":
                scale = max(w / src_w, h / src_h)
                draw_w = int(round(src_w * scale))
                draw_h = int(round(src_h * scale))
                px = (w - draw_w) * 0.5
                py = (h - draw_h) * 0.22
                fx, fy, fw, fh, cr_r = 0.0, 0.0, w, h, 11.0
            else:
                scale = min(avail_w / src_w, avail_h / src_h)
                draw_w = int(round(src_w * scale))
                draw_h = int(round(src_h * scale))
                ox = (-self._hover_nx * 4.0) if self.glow_enabled else 0.0
                oy = (-self._hover_ny * 3.0) if self.glow_enabled else 0.0
                px = (w - draw_w) * 0.5 + ox
                py = max(pad + 22.0, (h - 26.0 - draw_h) * 0.5) + oy
                fx, fy, fw, fh, cr_r = px, py, float(draw_w), float(draw_h), 10.0

            scaled = self._get_scaled(draw_w, draw_h)
            if scaled is not None:
                cr.save()
                _rounded_rect(cr, fx, fy, fw, fh, cr_r)
                cr.clip()
                self._Gdk.cairo_set_source_pixbuf(cr, scaled, px, py)
                cr.paint()
                cr.restore()

                cr.save()
                _rounded_rect(cr, fx + 0.5, fy + 0.5, fw - 1.0, fh - 1.0, cr_r)
                if self.runtime_state == "SPEAKING":
                    cr.set_source_rgba(sf_r / 255.0, sf_g / 255.0, sf_b / 255.0, 0.60 + 0.30 * pulse)
                    cr.set_line_width(2.0)
                else:
                    cr.set_source_rgba(bd_r / 255.0, bd_g / 255.0, bd_b / 255.0, 0.85)
                    cr.set_line_width(1.2)
                cr.stroke()
                cr.restore()
        else:
            render_partner_emblem_to_cairo(
                cr,
                w,
                h,
                self.partner,
                phase=self._phase,
                runtime_state=self.runtime_state,
                hover_nx=self._hover_nx,
                hover_ny=self._hover_ny,
                glow_enabled=self.glow_enabled,
            )

        # Permanent non-removable Local AI Transparency Pill (top)
        model_lbl = clean_text(self.partner.get("model_id") or "local-model", 28)
        top_pill = f"LOCAL AI · {model_lbl} · ADVISORY ONLY · NON-SENTIENT"
        cr.select_font_face("DejaVu Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
        cr.set_font_size(8.8)
        te = cr.text_extents(top_pill)
        tpw = min(w - 16.0, te.width + 18.0)
        tph = 18.0
        tx = (w - tpw) * 0.5
        ty = 8.0
        _rounded_rect(cr, tx, ty, tpw, tph, tph * 0.5)
        cr.set_source_rgba(bg_r / 255.0, bg_g / 255.0, bg_b / 255.0, 0.78)
        cr.fill_preserve()
        cr.set_source_rgba(bd_r / 255.0, bd_g / 255.0, bd_b / 255.0, 0.90)
        cr.set_line_width(0.9)
        cr.stroke()
        cr.set_source_rgba(sf_r / 255.0, sf_g / 255.0, sf_b / 255.0, 0.92)
        cr.move_to(tx + (tpw - te.width) * 0.5 - te.x_bearing, ty + (tph + te.height) * 0.5)
        cr.show_text(top_pill)

        # Bottom Sanctuary Stage & Runtime State Pill
        title_up = clean_text(self.partner.get("partner_name") or "SANCTUARY", 22).upper()
        vs = self.partner.get("visual_stage") or {}
        if self.stage_mode == "portrait" and self._pixbuf is not None:
            mode_tag = "PORTRAIT"
        elif self.stage_mode == "fullbody" and self._pixbuf is not None:
            mode_tag = "FULL BODY"
        else:
            mode_tag = VISUAL_ARCHITECTURE_LABELS.get(str(vs.get("architecture") or ""), "EMBLEM").upper()
        state_suffix = f" · {self.runtime_state}" if self.runtime_state != "IDLE" else ""
        bot_pill = f"{title_up} · {mode_tag}{state_suffix}"
        cr.set_font_size(9.5)
        be = cr.text_extents(bot_pill)
        bpw = min(w - 16.0, be.width + 22.0)
        bph = 20.0
        bx = (w - bpw) * 0.5
        by = h - bph - 8.0
        _rounded_rect(cr, bx, by, bpw, bph, bph * 0.5)
        cr.set_source_rgba(bg_r / 255.0, bg_g / 255.0, bg_b / 255.0, 0.84)
        cr.fill_preserve()
        cr.set_source_rgba(
            (ac_r if self.runtime_state != "IDLE" else bd_r) / 255.0,
            (ac_g if self.runtime_state != "IDLE" else bd_g) / 255.0,
            (ac_b if self.runtime_state != "IDLE" else bd_b) / 255.0,
            0.95,
        )
        cr.set_line_width(1.1)
        cr.stroke()
        cr.set_source_rgba(sf_r / 255.0, sf_g / 255.0, sf_b / 255.0, 0.96)
        cr.move_to(bx + (bpw - be.width) * 0.5 - be.x_bearing, by + (bph + be.height) * 0.5)
        cr.show_text(bot_pill)

        # Outer hairline viewport frame
        _rounded_rect(cr, 0.5, 0.5, w - 1.0, h - 1.0, 11.0)
        cr.set_source_rgba(bd_r / 255.0, bd_g / 255.0, bd_b / 255.0, 0.92)
        cr.set_line_width(1.2)
        cr.stroke()

        cr.restore()
        return False


class GemResearchPartnerView:
    """Dedicated Full-Panel Model-Authored Research Partner Sanctuary for GEM."""

    def __init__(
        self,
        *,
        store: ResearchPartnerStore | None = None,
        lume_engine: Any = None,
        env_provider: Callable[[], Mapping[str, str]] | None = None,
        cwd: str = "",
        on_status: Callable[[str], None] | None = None,
        on_activate_app: Callable[[str], None] | None = None,
        on_popout: Callable[[], None] | None = None,
        on_apply_gem_style: Callable[[dict[str, Any]], None] | None = None,
        on_restore_gem_style: Callable[[], None] | None = None,
        on_emit_session_event: Callable[[dict[str, Any]], None] | None = None,
        auto_spawn_terminal: bool = True,
    ) -> None:
        import gi

        gi.require_version("Gtk", "3.0")
        gi.require_version("Gdk", "3.0")
        gi.require_version("Pango", "1.0")
        from gi.repository import Gdk, GLib, Gtk, Pango

        self._Gtk = Gtk
        self._Gdk = Gdk
        self._GLib = GLib
        self._Pango = Pango

        self.store = store or ResearchPartnerStore()
        self.lume_engine = lume_engine
        self._env_provider = env_provider
        self._cwd = cwd or str(Path.home())
        self._on_status = on_status
        self._on_activate_app = on_activate_app
        self._on_popout = on_popout
        self._on_apply_gem_style = on_apply_gem_style
        self._on_restore_gem_style = on_restore_gem_style
        self._on_emit_session_event = on_emit_session_event

        self._partner: dict[str, Any] = self.store.get_active_partner() or self.store.list_partners()[0]
        self._layout_mode: str = "split"  # split | full_stage | zen_term
        self._chat_history: list[dict[str, str]] = []
        self._cancel_event: threading.Event | None = None
        self._terminals: list[Any] = []
        self._3d_server: _Loopback3DServer | None = None
        self._3d_webview: Any = None
        self._discovered_models: list[dict[str, Any]] = []
        self._manifest_mtime: float = self._current_manifest_mtime()
        self._watch_id: int | None = None
        self._destroyed: bool = False
        self._syncing_controls: bool = False
        self._owner_window: Any = None
        self._mood_btns: dict[str, Any] = {}

        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        root.set_hexpand(True)
        root.set_vexpand(True)
        root.connect("destroy", lambda *_: self.stop())
        self.widget = root

        # 1. Top Sanctuary Bar
        tbar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        tbar.get_style_context().add_class("gem-rp-topbar")

        self._title_lbl = Gtk.Label(xalign=0.0)
        self._title_lbl.get_style_context().add_class("gem-rp-title")
        tbar.pack_start(self._title_lbl, False, False, 2)

        self._model_badge = Gtk.Label(label="")
        self._model_badge.get_style_context().add_class("gem-rp-badge")
        self._model_badge.get_style_context().add_class("gem-rp-badge-accent")
        tbar.pack_start(self._model_badge, False, False, 2)

        self._btn_summon = Gtk.Button(label="+ Invite Model")
        self._btn_summon.set_relief(Gtk.ReliefStyle.NONE)
        self._btn_summon.set_tooltip_text("Pick any local model or CLI agent and invite it to design its own Sanctuary")
        self._btn_summon.get_style_context().add_class("gem-rp-btn-primary")
        self._btn_summon.connect("clicked", lambda *_: self._toggle_summon_bar())
        tbar.pack_start(self._btn_summon, False, False, 2)

        self._btn_redesign = Gtk.Button(label="Invite Redesign")
        self._btn_redesign.set_relief(Gtk.ReliefStyle.NONE)
        self._btn_redesign.set_tooltip_text("Ask the active AI model to author a fresh Sanctuary revision")
        self._btn_redesign.get_style_context().add_class("gem-rp-btn")
        self._btn_redesign.connect("clicked", lambda *_: self.invite_active_redesign())
        tbar.pack_start(self._btn_redesign, False, False, 0)

        if self._on_popout is not None:
            b_pop = Gtk.Button(label="Pop Out")
            b_pop.set_relief(Gtk.ReliefStyle.NONE)
            b_pop.get_style_context().add_class("gem-rp-btn")
            b_pop.connect("clicked", lambda *_: self._on_popout())
            tbar.pack_end(b_pop, False, False, 0)

        self._btn_silent = Gtk.ToggleButton(label="Voice On")
        self._btn_silent.set_relief(Gtk.ReliefStyle.NONE)
        self._btn_silent.set_tooltip_text("One-click Silent / Text-Only toggle")
        self._btn_silent.get_style_context().add_class("gem-rp-btn")
        self._btn_silent.connect("toggled", self._on_silent_toggled)
        tbar.pack_end(self._btn_silent, False, False, 0)

        self._btn_zen = Gtk.Button(label="Zen Desk")
        self._btn_zen.set_relief(Gtk.ReliefStyle.NONE)
        self._btn_zen.get_style_context().add_class("gem-rp-btn")
        self._btn_zen.connect("clicked", lambda *_: self.set_layout_mode("zen_term" if self._layout_mode != "zen_term" else "split"))
        tbar.pack_end(self._btn_zen, False, False, 0)

        self._btn_full_stage = Gtk.Button(label="Full Stage (F10)")
        self._btn_full_stage.set_relief(Gtk.ReliefStyle.NONE)
        self._btn_full_stage.get_style_context().add_class("gem-rp-btn")
        self._btn_full_stage.connect("clicked", lambda *_: self.set_layout_mode("full_stage" if self._layout_mode != "full_stage" else "split"))
        tbar.pack_end(self._btn_full_stage, False, False, 0)

        b_shell = Gtk.Button(label="+ Shell")
        b_shell.set_relief(Gtk.ReliefStyle.NONE)
        b_shell.get_style_context().add_class("gem-rp-btn")
        b_shell.connect("clicked", lambda *_: self.add_terminal_tab(mode="bash"))
        tbar.pack_end(b_shell, False, False, 0)

        b_cli = Gtk.Button(label="+ Partner CLI")
        b_cli.set_relief(Gtk.ReliefStyle.NONE)
        b_cli.get_style_context().add_class("gem-rp-btn")
        b_cli.connect("clicked", lambda *_: self.add_terminal_tab(mode="partner"))
        tbar.pack_end(b_cli, False, False, 0)

        root.pack_start(tbar, False, False, 0)

        # 2. Collapsible "Invite Model to Design Its Own Sanctuary" Strip (zero human appearance form!)
        self._summon_rev = Gtk.Revealer()
        self._summon_rev.set_transition_type(Gtk.RevealerTransitionType.SLIDE_DOWN)
        self._summon_rev.set_reveal_child(False)
        sbox = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        sbox.get_style_context().add_class("gem-rp-summon-bar")

        slbl = Gtk.Label(label="Host Model:")
        slbl.set_xalign(0.0)
        sbox.pack_start(slbl, False, False, 0)

        self._summon_model_combo = Gtk.ComboBoxText()
        self._summon_model_combo.set_size_request(260, -1)
        sbox.pack_start(self._summon_model_combo, False, False, 0)

        self._summon_note_entry = Gtk.Entry()
        self._summon_note_entry.set_placeholder_text("Optional research focus (the model chooses its own look, colors, voice & name)...")
        sbox.pack_start(self._summon_note_entry, True, True, 0)

        b_refresh_models = Gtk.Button(label="Refresh")
        b_refresh_models.set_relief(Gtk.ReliefStyle.NONE)
        b_refresh_models.get_style_context().add_class("gem-rp-btn")
        b_refresh_models.connect("clicked", lambda *_: self._refresh_model_picker(probe=True))
        sbox.pack_start(b_refresh_models, False, False, 0)

        self._btn_do_summon = Gtk.Button(label="Let Model Design Its Sanctuary")
        self._btn_do_summon.set_relief(Gtk.ReliefStyle.NONE)
        self._btn_do_summon.get_style_context().add_class("gem-rp-btn-primary")
        self._btn_do_summon.connect("clicked", lambda *_: self._on_summon_clicked())
        sbox.pack_start(self._btn_do_summon, False, False, 0)

        b_close_summon = Gtk.Button(label="Close")
        b_close_summon.set_relief(Gtk.ReliefStyle.NONE)
        b_close_summon.get_style_context().add_class("gem-rp-chip")
        b_close_summon.connect("clicked", lambda *_: self._summon_rev.set_reveal_child(False))
        sbox.pack_start(b_close_summon, False, False, 0)

        self._summon_rev.add(sbox)
        root.pack_start(self._summon_rev, False, False, 0)

        # 3. Main Split Sanctuary (Left Living Visual Stage | Right Interactive Multi-Tab Desk)
        self._paned = Gtk.Paned(orientation=Gtk.Orientation.HORIZONTAL)
        self._paned.set_position(450)
        root.pack_start(self._paned, True, True, 0)

        # ---- Left Stage Column ----
        self._stage_col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self._stage_col.get_style_context().add_class("gem-rp-stage-pane")

        self._viewport_stack = Gtk.Stack()
        self._viewport_stack.set_transition_type(Gtk.StackTransitionType.CROSSFADE)
        self._viewport_stack.set_transition_duration(160)
        self._viewport_stack.set_vexpand(True)
        self._viewport_stack.set_hexpand(True)

        self._visual_stage = PartnerVisualStage(self._partner)
        self._viewport_stack.add_named(self._visual_stage.widget, "cairo")
        self._stage_col.pack_start(self._viewport_stack, True, True, 0)

        # Stage View Switcher Row
        view_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
        self._stage_btns: dict[str, Any] = {}
        stage_choices: list[tuple[str, str]] = [("emblem", "Emblem"), ("portrait", "Portrait"), ("fullbody", "Full Body")]
        if _WEB_STUDIO_DIR.is_dir():
            stage_choices.append(("3d", "3D Mesh"))
        for key, lbl in stage_choices:
            b = Gtk.Button(label=lbl)
            b.set_relief(Gtk.ReliefStyle.NONE)
            b.get_style_context().add_class("gem-rp-chip")
            b.connect("clicked", lambda _w, k=key: self.switch_stage_view(k))
            view_row.pack_start(b, True, True, 0)
            self._stage_btns[key] = b
        self._stage_col.pack_start(view_row, False, False, 0)

        # Framing & Glow Controls
        fit_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
        self._fit_btns: dict[str, Any] = {}
        for key, lbl in (("fit", "Fit Whole"), ("fill", "Fill Frame")):
            b = Gtk.Button(label=lbl)
            b.set_relief(Gtk.ReliefStyle.NONE)
            b.get_style_context().add_class("gem-rp-chip")
            b.connect("clicked", lambda _w, k=key: self.set_fit_mode(k))
            fit_row.pack_start(b, True, True, 0)
            self._fit_btns[key] = b
        self._btn_glow = Gtk.Button(label="Aura Glow: On")
        self._btn_glow.set_relief(Gtk.ReliefStyle.NONE)
        self._btn_glow.get_style_context().add_class("gem-rp-chip")
        self._btn_glow.connect("clicked", lambda *_: self.toggle_glow())
        fit_row.pack_start(self._btn_glow, True, True, 0)
        self._stage_col.pack_start(fit_row, False, False, 0)

        # Shared-Environment Mood / Atmosphere Strip (shift colors & geometry live or auto-adapt to chat)
        mood_sc = Gtk.ScrolledWindow()
        mood_sc.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.NEVER)
        mood_sc.set_min_content_height(30)
        mood_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=3)
        for mkey in SANCTUARY_MOOD_ORDER:
            mlbl = str(SANCTUARY_MOOD_PRESETS[mkey]["label"])
            mb = Gtk.Button(label=mlbl)
            mb.set_relief(Gtk.ReliefStyle.NONE)
            mb.set_tooltip_text(f"Shift Sanctuary atmosphere to {mlbl}: {SANCTUARY_MOOD_PRESETS[mkey]['subtitle']}")
            mb.get_style_context().add_class("gem-rp-chip")
            mb.connect("clicked", lambda _w, mk=mkey: self.shift_mood(mk))
            mood_row.pack_start(mb, False, False, 0)
            self._mood_btns[mkey] = mb
        b_remix = Gtk.Button(label="Remix!")
        b_remix.set_relief(Gtk.ReliefStyle.NONE)
        b_remix.set_tooltip_text("Shift Sanctuary colors & geometry to a surprise atmosphere just for fun")
        b_remix.get_style_context().add_class("gem-rp-chip")
        b_remix.connect("clicked", lambda *_: self.shift_mood("remix"))
        mood_row.pack_start(b_remix, False, False, 0)

        self._btn_auto_mood = Gtk.ToggleButton(label="Auto-Mood")
        self._btn_auto_mood.set_relief(Gtk.ReliefStyle.NONE)
        self._btn_auto_mood.set_tooltip_text("Automatically adapt Sanctuary palette & aura to conversation mood and register")
        self._btn_auto_mood.get_style_context().add_class("gem-rp-chip")
        self._btn_auto_mood.connect("toggled", self._on_auto_mood_toggled)
        mood_row.pack_start(self._btn_auto_mood, False, False, 0)

        mood_sc.add(mood_row)
        self._stage_col.pack_start(mood_sc, False, False, 0)

        # Partner Spoken Caption + Tier-1 Epistemic Calibration Strip
        self._caption_lbl = Gtk.Label(label="", xalign=0.0)
        self._caption_lbl.set_line_wrap(True)
        self._caption_lbl.get_style_context().add_class("gem-rp-caption")
        self._stage_col.pack_start(self._caption_lbl, False, False, 0)

        epi_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self._epi_badge = Gtk.Label(label="A_tau: -- | Phi_4: -- | Gate: IDLE")
        self._epi_badge.get_style_context().add_class("gem-rp-badge")
        self._epi_badge.get_style_context().add_class("gem-rp-badge-blue")
        self._epi_badge.get_style_context().add_class("gem-rp-mono")
        epi_row.pack_start(self._epi_badge, True, True, 0)

        self._cam_badge = Gtk.Label(label="CAM: OFF")
        self._cam_badge.get_style_context().add_class("gem-rp-badge")
        self._cam_badge.get_style_context().add_class("gem-rp-mono")
        epi_row.pack_end(self._cam_badge, False, False, 0)
        self._stage_col.pack_start(epi_row, False, False, 0)

        # Voice & Presence Bar (Lume TTS + O(1) Stop + Opt-in Local Look)
        voice_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
        self._presence_entry = Gtk.Entry()
        self._presence_entry.set_placeholder_text("Speak aloud via Lume or ask local camera...")
        self._presence_entry.connect("activate", lambda *_: self.on_speak_clicked())
        voice_row.pack_start(self._presence_entry, True, True, 0)

        b_spk = Gtk.Button(label="Speak")
        b_spk.set_relief(Gtk.ReliefStyle.NONE)
        b_spk.get_style_context().add_class("gem-rp-btn-primary")
        b_spk.connect("clicked", lambda *_: self.on_speak_clicked())
        voice_row.pack_start(b_spk, False, False, 0)

        b_stp = Gtk.Button(label="Stop")
        b_stp.set_relief(Gtk.ReliefStyle.NONE)
        b_stp.set_tooltip_text("Instant O(1) preemption of Lume audio and streaming chat (Esc)")
        b_stp.get_style_context().add_class("gem-rp-btn-stop")
        b_stp.connect("clicked", lambda *_: self.preempt_all())
        voice_row.pack_start(b_stp, False, False, 0)

        self._btn_look = Gtk.Button(label="Look")
        self._btn_look.set_relief(Gtk.ReliefStyle.NONE)
        self._btn_look.set_tooltip_text("Single-frame local /dev/video0 check (opt-in required in Host Controls)")
        self._btn_look.get_style_context().add_class("gem-rp-btn")
        self._btn_look.connect("clicked", lambda *_: self.on_look_clicked())
        voice_row.pack_start(self._btn_look, False, False, 0)
        self._stage_col.pack_start(voice_row, False, False, 0)

        # Bottom Partner Roster Switcher (1-click room swap across every AI's Sanctuary)
        roster_sc = Gtk.ScrolledWindow()
        roster_sc.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.NEVER)
        roster_sc.set_min_content_height(32)
        self._roster_strip = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
        roster_sc.add(self._roster_strip)
        self._stage_col.pack_start(roster_sc, False, False, 0)

        self._paned.pack1(self._stage_col, False, False)

        # ---- Right Desk: Multi-Tab Workspace (Terminal | Grounded Chat | Charter & Host Controls) ----
        self._desk_tabs = Gtk.Notebook()
        self._desk_tabs.set_scrollable(True)

        # Tab A: Partner VTE Terminal Notebook
        self._term_notebook = Gtk.Notebook()
        self._term_notebook.set_scrollable(True)
        self._desk_tabs.append_page(self._term_notebook, Gtk.Label(label="Partner Terminal"))

        # Tab B: Grounded Local Research Chat
        self._desk_tabs.append_page(self._build_chat_tab(), Gtk.Label(label="Research Chat"))

        # Tab C: Model Charter & Host Governance Controls
        self._desk_tabs.append_page(self._build_charter_controls_tab(), Gtk.Label(label="Charter & Host Controls"))

        self._paned.pack2(self._desk_tabs, True, False)

        # 4. Status Strip
        sbar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        sbar.get_style_context().add_class("gem-rp-statusbar")
        self._status_left = Gtk.Label(
            label="Model-Authored Sanctuary · F10 Full Stage · Esc Stop · Live CLI/MCP hot-reload (`gem-dashboard sanctuary mood | self-author`)",
            xalign=0.0,
        )
        sbar.pack_start(self._status_left, True, True, 0)
        s_right = Gtk.Label(label="Nuclide Research ||| · Advisory Only · Local Stack")
        sbar.pack_end(s_right, False, False, 0)
        root.pack_start(sbar, False, False, 0)

        # Initialize UI state
        self._refresh_model_picker(probe=False)
        self._apply_active_partner_to_ui(spawn_terminal=auto_spawn_terminal)

        # Watch active partner manifest for live AI self-edits from CLI or MCP
        if not os.environ.get("PYTEST_CURRENT_TEST"):
            self._watch_id = GLib.timeout_add_seconds(2, self._poll_manifest_hotreload)

    # -----------------------------------------------------------------------
    # Build Sub-Tabs (Research Chat & Charter/Host Controls)
    # -----------------------------------------------------------------------

    def _build_chat_tab(self) -> Any:
        Gtk = self._Gtk
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        box.set_border_width(8)

        # Domain-grounded starter prompt chips authored by the model
        self._starter_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=5)
        box.pack_start(self._starter_box, False, False, 0)

        # Message history scroller
        sc = Gtk.ScrolledWindow()
        sc.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        sc.set_vexpand(True)
        self._chat_list = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        sc.add(self._chat_list)
        box.pack_start(sc, True, True, 0)
        self._chat_scroll = sc

        # Input row
        in_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self._chat_entry = Gtk.Entry()
        self._chat_entry.set_placeholder_text("Ask your Research Partner (local loopback model, calibrated uncertainty)...")
        self._chat_entry.connect("activate", lambda *_: self.on_send_chat())
        in_row.pack_start(self._chat_entry, True, True, 0)

        self._btn_send = Gtk.Button(label="Send")
        self._btn_send.set_relief(Gtk.ReliefStyle.NONE)
        self._btn_send.get_style_context().add_class("gem-rp-btn-primary")
        self._btn_send.connect("clicked", lambda *_: self.on_send_chat())
        in_row.pack_start(self._btn_send, False, False, 0)

        b_clear = Gtk.Button(label="Clear")
        b_clear.set_relief(Gtk.ReliefStyle.NONE)
        b_clear.get_style_context().add_class("gem-rp-btn")
        b_clear.connect("clicked", lambda *_: self.clear_chat())
        in_row.pack_start(b_clear, False, False, 0)

        box.pack_start(in_row, False, False, 0)
        return box

    def _build_charter_controls_tab(self) -> Any:
        Gtk = self._Gtk
        sc = Gtk.ScrolledWindow()
        sc.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        outer.set_border_width(10)

        # Card 1: Model-Authored Identity & Palette (Read-Only View of What the AI Chose)
        c1 = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        c1.get_style_context().add_class("gem-rp-card")
        h1 = Gtk.Label(xalign=0.0)
        h1.set_markup("<b>Model-Authored Identity &amp; Aesthetic Charter</b>  <span alpha='65%'>(Designed by the AI, not a human form)</span>")
        c1.pack_start(h1, False, False, 0)

        self._charter_summary_lbl = Gtk.Label(label="", xalign=0.0)
        self._charter_summary_lbl.set_line_wrap(True)
        self._charter_summary_lbl.set_selectable(True)
        c1.pack_start(self._charter_summary_lbl, False, False, 0)

        self._palette_swatch_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        c1.pack_start(self._palette_swatch_row, False, False, 2)

        voice_info_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self._voice_choice_lbl = Gtk.Label(label="", xalign=0.0)
        self._voice_choice_lbl.set_line_wrap(True)
        voice_info_row.pack_start(self._voice_choice_lbl, True, True, 0)
        b_aud = Gtk.Button(label="Audition Voice (2s)")
        b_aud.set_relief(Gtk.ReliefStyle.NONE)
        b_aud.get_style_context().add_class("gem-rp-btn")
        b_aud.connect("clicked", lambda *_: self._audition_partner_voice())
        voice_info_row.pack_end(b_aud, False, False, 0)
        c1.pack_start(voice_info_row, False, False, 0)

        c1_actions = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        b_red = Gtk.Button(label="Invite Model to Redesign")
        b_red.set_relief(Gtk.ReliefStyle.NONE)
        b_red.get_style_context().add_class("gem-rp-btn-primary")
        b_red.connect("clicked", lambda *_: self.invite_active_redesign())
        c1_actions.pack_start(b_red, False, False, 0)

        b_attach = Gtk.Button(label="Attach Model Portrait...")
        b_attach.set_relief(Gtk.ReliefStyle.NONE)
        b_attach.set_tooltip_text("Attach artwork generated by or for this model onto its Portrait stage")
        b_attach.get_style_context().add_class("gem-rp-btn")
        b_attach.connect("clicked", lambda *_: self._on_attach_portrait_clicked())
        c1_actions.pack_start(b_attach, False, False, 0)

        if self._on_activate_app is not None:
            b_fuse = Gtk.Button(label="Fuse Custom Model Weights...")
            b_fuse.set_relief(Gtk.ReliefStyle.NONE)
            b_fuse.get_style_context().add_class("gem-rp-btn")
            b_fuse.connect("clicked", lambda *_: self._on_activate_app("models"))
            c1_actions.pack_start(b_fuse, False, False, 0)
        c1.pack_start(c1_actions, False, False, 2)
        outer.pack_start(c1, False, False, 0)

        # Card 2: Host Governance, Consent & GEM Styling Bridge (Human-Controlled Boundaries)
        c2 = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        c2.get_style_context().add_class("gem-rp-card")
        h2 = Gtk.Label(xalign=0.0)
        h2.set_markup("<b>Host Governance, Consent &amp; GEM Styling</b>")
        c2.pack_start(h2, False, False, 0)

        # 4-Tier Autonomy Selector
        auto_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        auto_row.pack_start(Gtk.Label(label="Autonomy Tier:", xalign=0.0), False, False, 0)
        self._autonomy_combo = Gtk.ComboBoxText()
        for tier_id, tier_lbl, _desc in AUTONOMY_TIERS:
            self._autonomy_combo.append(str(tier_id), tier_lbl)
        self._autonomy_combo.connect("changed", self._on_autonomy_changed)
        auto_row.pack_start(self._autonomy_combo, True, True, 0)
        c2.pack_start(auto_row, False, False, 0)

        self._autonomy_desc_lbl = Gtk.Label(label="", xalign=0.0)
        self._autonomy_desc_lbl.set_opacity(0.76)
        self._autonomy_desc_lbl.set_line_wrap(True)
        c2.pack_start(self._autonomy_desc_lbl, False, False, 0)

        def _toggle_row(label: str, cb: Callable[[bool], None]) -> Any:
            r = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            lbl = Gtk.Label(label=label, xalign=0.0)
            lbl.set_line_wrap(True)
            sw = Gtk.Switch()
            sw.set_valign(Gtk.Align.CENTER)
            sw.connect("notify::active", lambda w, _p: None if self._syncing_controls else cb(bool(w.get_active())))
            r.pack_start(lbl, True, True, 0)
            r.pack_end(sw, False, False, 0)
            c2.pack_start(r, False, False, 0)
            return sw

        self._sw_cam = _toggle_row(
            "Allow Single-Frame Local Camera Check (/dev/video0, zero cloud upload, default OFF)",
            lambda on: self._update_host_control("camera_enabled", on),
        )
        self._sw_autoread = _toggle_row(
            "Auto-Read Concise Research Replies via Partner's Lume Voice",
            lambda on: self._update_host_control("auto_read_voice", on),
        )
        self._sw_auto_mood = _toggle_row(
            "Auto-Adapt Sanctuary Colors & Aura to Conversation Mood / Register",
            lambda on: self._update_host_control("auto_adapt_mood", on),
        )
        self._sw_style_gem = _toggle_row(
            "Allow Partner to Style GEM Shell (Terminal palette, Icon Pack & Canvas backdrop; L3)",
            self._on_allow_gem_style_toggled,
        )
        self._sw_startup = _toggle_row(
            "Open GEM Directly into Research Partner Sanctuary on Startup",
            self._on_startup_sanctuary_toggled,
        )

        style_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        b_apply_gem = Gtk.Button(label="Apply Partner Style to GEM")
        b_apply_gem.set_relief(Gtk.ReliefStyle.NONE)
        b_apply_gem.get_style_context().add_class("gem-rp-btn-primary")
        b_apply_gem.connect("clicked", lambda *_: self.apply_active_style_to_gem(human_approved=True))
        style_row.pack_start(b_apply_gem, False, False, 0)

        b_restore_gem = Gtk.Button(label="Restore GEM Default Style")
        b_restore_gem.set_relief(Gtk.ReliefStyle.NONE)
        b_restore_gem.get_style_context().add_class("gem-rp-btn")
        b_restore_gem.connect("clicked", lambda *_: self.restore_gem_default_style())
        style_row.pack_start(b_restore_gem, False, False, 0)
        c2.pack_start(style_row, False, False, 2)

        # Whole-Computer Desktop Presence (Wallpaper + OS Accent + Dock + Top Bar Tray + Floating HUD)
        desk_hdr = Gtk.Label(xalign=0.0)
        desk_hdr.set_markup("<b>Whole-Computer Desktop Mode</b>  <span alpha='65%'>(Live Wallpaper + GNOME Accent + Dock + Top-Bar Tray; 1-click Restore)</span>")
        c2.pack_start(desk_hdr, False, False, 4)

        desk_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        b_desk_on = Gtk.Button(label="Sync Whole Computer")
        b_desk_on.set_relief(Gtk.ReliefStyle.NONE)
        b_desk_on.set_tooltip_text("Extend active Sanctuary across your OS wallpaper, GNOME accent color, and Ubuntu Dock (saves SHA-384 rollback checkpoint)")
        b_desk_on.get_style_context().add_class("gem-rp-btn-primary")
        b_desk_on.connect("clicked", lambda *_: self.enable_whole_computer_mode())
        desk_row.pack_start(b_desk_on, False, False, 0)

        b_hud = Gtk.Button(label="Floating Spotlight HUD")
        b_hud.set_relief(Gtk.ReliefStyle.NONE)
        b_hud.set_tooltip_text("Pop a frameless Sanctuary HUD over any app on your computer")
        b_hud.get_style_context().add_class("gem-rp-btn")
        b_hud.connect("clicked", lambda *_: self.launch_floating_hud())
        desk_row.pack_start(b_hud, False, False, 0)

        b_tray = Gtk.Button(label="Start Top-Bar Tray")
        b_tray.set_relief(Gtk.ReliefStyle.NONE)
        b_tray.set_tooltip_text("Place live mood-colored Sanctuary prism in the GNOME Top Bar")
        b_tray.get_style_context().add_class("gem-rp-btn")
        b_tray.connect("clicked", lambda *_: self.start_top_bar_presence())
        desk_row.pack_start(b_tray, False, False, 0)

        b_desk_off = Gtk.Button(label="Restore Original Desktop")
        b_desk_off.set_relief(Gtk.ReliefStyle.NONE)
        b_desk_off.get_style_context().add_class("gem-rp-btn")
        b_desk_off.connect("clicked", lambda *_: self.restore_whole_computer_mode())
        desk_row.pack_start(b_desk_off, False, False, 0)
        c2.pack_start(desk_row, False, False, 0)
        outer.pack_start(c2, False, False, 0)

        # Card 3: Progressive Disclosure (Portable Bundles, 3-Prompt Smoke Rubric & Constitutional Lock)
        exp = Gtk.Expander(label="Portable Bundles (.partner.zip / .json), Smoke Rubric & Diagnostics")
        exp.set_expanded(False)
        eb = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        eb.set_border_width(8)

        brow = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        for lbl, cb in (
            ("Export .partner.zip", lambda: self._on_export_bundle(".zip")),
            ("Export .partner.json", lambda: self._on_export_bundle(".json")),
            ("Import Bundle...", self._on_import_bundle),
            ("Run Smoke Rubric", self._on_run_smoke_rubric),
            ("Delete Partner", self._on_delete_active_partner),
        ):
            btn = Gtk.Button(label=lbl)
            btn.set_relief(Gtk.ReliefStyle.NONE)
            btn.get_style_context().add_class("gem-rp-btn")
            btn.connect("clicked", lambda _b, fn=cb: fn())
            brow.pack_start(btn, False, False, 0)
        eb.pack_start(brow, False, False, 0)

        self._audit_lbl = Gtk.Label(
            label="Constitutional lock active: advisory_only=True, clinical_action_authorized=False, sentience_claimed=False, zoe_clone_claimed=False.",
            xalign=0.0,
        )
        self._audit_lbl.set_line_wrap(True)
        self._audit_lbl.get_style_context().add_class("gem-rp-mono")
        eb.pack_start(self._audit_lbl, False, False, 0)

        exp.add(eb)
        outer.pack_start(exp, False, False, 0)

        sc.add(outer)
        return sc

    # -----------------------------------------------------------------------
    # Core State Sync & Hot Reload
    # -----------------------------------------------------------------------

    def _emit_status(self, msg: str) -> None:
        clean = clean_text(msg, 220)
        self._status_left.set_text(clean)
        if self._on_status is not None:
            try:
                self._on_status(clean)
            except Exception:
                pass

    def _current_manifest_mtime(self) -> float:
        try:
            p = self.store.manifest_file_path(str(self._partner.get("partner_id") or ""))
            return p.stat().st_mtime if p.is_file() else 0.0
        except Exception:
            return 0.0

    def _poll_manifest_hotreload(self) -> bool:
        if self._destroyed:
            return False
        mt = self._current_manifest_mtime()
        if mt > self._manifest_mtime:
            self._manifest_mtime = mt
            self.store.reload(seed_if_empty=False)
            fresh = self.store.get_partner(str(self._partner.get("partner_id") or ""))
            if fresh is not None:
                self._partner = fresh
                self._apply_active_partner_to_ui(spawn_terminal=False)
                self._emit_status(f"Live-reloaded self-authored Sanctuary update: {fresh['sanctuary_title']} (rev {fresh['revision']})")
        return True

    def refresh(self) -> None:
        self.store.reload(seed_if_empty=True)
        active = self.store.get_active_partner()
        if active is not None:
            self._partner = active
        self._apply_active_partner_to_ui(spawn_terminal=len(self._terminals) == 0)

    def _apply_active_partner_to_ui(self, *, spawn_terminal: bool = False) -> None:
        p = self._partner
        pal = p.get("palette") or {}
        vs = p.get("visual_stage") or {}
        vc = p.get("voice") or {}
        hc = p.get("host_controls") or {}

        self._title_lbl.set_text(f"{(p.get('divider_style') or {}).get('prompt_glyph', '◆')}  {p.get('sanctuary_title', 'Research Sanctuary')}")
        mood_tag = str(p.get("active_mood") or "custom")
        mood_lbl = SANCTUARY_MOOD_PRESETS[mood_tag]["label"] if mood_tag in SANCTUARY_MOOD_PRESETS else mood_tag.title()
        self._model_badge.set_text(
            f"{p.get('model_id')} · {mood_lbl} · rev {p.get('revision', 1)} · WCAG {pal.get('wcag_fg_bg_ratio', 7.0)}:1"
        )
        self._caption_lbl.set_text(f'"{clean_text(p.get("spoken_caption") or vc.get("greeting_spoken") or "", 200)}"')
        self._visual_stage.set_partner(p)
        self._sync_stage_buttons()
        self._sync_mood_buttons()
        self._sync_owner_window_branding()

        # Sync camera & silent state badges
        cam_on = bool(hc.get("camera_enabled", False))
        self._cam_badge.set_text("CAM: LOCAL OPT-IN" if cam_on else "CAM: OFF")
        self._btn_look.set_sensitive(cam_on)

        self._syncing_controls = True
        try:
            silent = bool(hc.get("silent_mode", False))
            self._btn_silent.set_active(silent)
            self._btn_silent.set_label("Silent Mode" if silent else "Voice On")
            tier = int(hc.get("autonomy_tier", 2))
            self._autonomy_combo.set_active_id(str(tier))
            for tid, _tlbl, tdesc in AUTONOMY_TIERS:
                if tid == tier:
                    self._autonomy_desc_lbl.set_text(tdesc)
                    break
            self._sw_cam.set_active(cam_on)
            self._sw_autoread.set_active(bool(hc.get("auto_read_voice", False)))
            auto_m = bool(hc.get("auto_adapt_mood", True))
            self._sw_auto_mood.set_active(auto_m)
            self._btn_auto_mood.set_active(auto_m)
            self._sw_style_gem.set_active(bool(hc.get("allow_gem_shell_styling", False)))
            self._sw_startup.set_active(self.store.get_startup_into_sanctuary())
        finally:
            self._syncing_controls = False

        # Charter card & swatches
        arch_lbl = VISUAL_ARCHITECTURE_LABELS.get(str(vs.get("architecture") or ""), "Geometric Emblem")
        scope_txt = " | ".join(p.get("domain_scope") or [])
        oos_txt = " | ".join(p.get("out_of_scope") or [])
        self._charter_summary_lbl.set_text(
            f"Partner: {p.get('partner_name')} ({p.get('partner_id')}) · Authored by: {p.get('authored_by')}\n"
            f"Design Note: {p.get('design_note')}\n"
            f"Epistemic Charter: {p.get('epistemic_charter')}\n"
            f"Visual Architecture: {arch_lbl} (symmetry {vs.get('symmetry_order', 6)}) - {vs.get('visual_brief')}\n"
            f"Scope: {scope_txt}\n"
            f"Out of Scope: {oos_txt}"
        )
        self._voice_choice_lbl.set_text(
            f"Lume Voice: {vc.get('voice_id')} · EQ: {vc.get('eq_preset')} · FX: {vc.get('fx_preset')} ({vc.get('voice_rationale')})"
        )

        # Render palette swatches
        for ch in list(self._palette_swatch_row.get_children()):
            self._palette_swatch_row.remove(ch)
        for key in ("bg", "fg", "accent", "soft", "border", "highlight_bg"):
            hx = normalize_hex(pal.get(key), "#3B82F6")
            lbl = self._Gtk.Label(label=f"{key}:{hx}")
            lbl.get_style_context().add_class("gem-rp-badge")
            lbl.get_style_context().add_class("gem-rp-mono")
            self._palette_swatch_row.pack_start(lbl, False, False, 0)
        self._palette_swatch_row.show_all()

        # Domain-grounded starter prompts
        for ch in list(self._starter_box.get_children()):
            self._starter_box.remove(ch)
        for prompt_txt in (p.get("starter_prompts") or [])[:3]:
            short = prompt_txt if len(prompt_txt) <= 44 else prompt_txt[:41] + "..."
            b = self._Gtk.Button(label=short)
            b.set_relief(self._Gtk.ReliefStyle.NONE)
            b.set_tooltip_text(prompt_txt)
            b.get_style_context().add_class("gem-rp-chip")
            b.connect("clicked", lambda _b, pt=prompt_txt: (self._chat_entry.set_text(pt), self.on_send_chat()))
            self._starter_box.pack_start(b, True, True, 0)
        self._starter_box.show_all()

        # Refresh roster chips
        self._rebuild_roster_strip()

        # Re-theme any open VTE terminals immediately
        for term in self._terminals:
            self._apply_partner_theme_to_vte(term)
        if spawn_terminal and len(self._terminals) == 0:
            self.add_terminal_tab(mode="partner")

        self._manifest_mtime = self._current_manifest_mtime()

    def _rebuild_roster_strip(self) -> None:
        for ch in list(self._roster_strip.get_children()):
            self._roster_strip.remove(ch)
        active_id = str(self._partner.get("partner_id") or "")
        for item in self.store.list_partners():
            pid = str(item.get("partner_id") or "")
            b = self._Gtk.Button(label=str(item.get("partner_name") or pid))
            b.set_relief(self._Gtk.ReliefStyle.NONE)
            b.set_tooltip_text(f"{item.get('sanctuary_title')} ({item.get('model_id')})")
            b.get_style_context().add_class("gem-rp-chip")
            if pid == active_id:
                b.get_style_context().add_class("gem-rp-chip-active")
            b.connect("clicked", lambda _w, target=pid: self.switch_partner(target))
            self._roster_strip.pack_start(b, False, False, 0)
        self._roster_strip.show_all()

    def _sync_stage_buttons(self) -> None:
        cur_view = "3d" if self._viewport_stack.get_visible_child_name() == "3d" else self._visual_stage.stage_mode
        for k, b in self._stage_btns.items():
            ctx = b.get_style_context()
            if k == cur_view:
                ctx.add_class("gem-rp-chip-active")
            else:
                ctx.remove_class("gem-rp-chip-active")
        for k, b in self._fit_btns.items():
            ctx = b.get_style_context()
            if k == self._visual_stage.fit_mode:
                ctx.add_class("gem-rp-chip-active")
            else:
                ctx.remove_class("gem-rp-chip-active")
        self._btn_glow.set_label("Aura Glow: On" if self._visual_stage.glow_enabled else "Aura Glow: Off")
        gctx = self._btn_glow.get_style_context()
        if self._visual_stage.glow_enabled:
            gctx.add_class("gem-rp-chip-active")
        else:
            gctx.remove_class("gem-rp-chip-active")

    def _sync_mood_buttons(self) -> None:
        cur_mood = str(self._partner.get("active_mood") or "")
        for mk, btn in self._mood_btns.items():
            ctx = btn.get_style_context()
            if mk == cur_mood:
                ctx.add_class("gem-rp-chip-active")
            else:
                ctx.remove_class("gem-rp-chip-active")
        am_ctx = self._btn_auto_mood.get_style_context()
        if bool((self._partner.get("host_controls") or {}).get("auto_adapt_mood", True)):
            am_ctx.add_class("gem-rp-chip-active")
        else:
            am_ctx.remove_class("gem-rp-chip-active")

    def set_owner_window(self, win: Any) -> None:
        self._owner_window = win
        self._sync_owner_window_branding()

    def _sync_owner_window_branding(self) -> None:
        if self._owner_window is None:
            return
        try:
            mood_tag = str(self._partner.get("active_mood") or "")
            mood_lbl = SANCTUARY_MOOD_PRESETS[mood_tag]["label"] if mood_tag in SANCTUARY_MOOD_PRESETS else ""
            suffix = f" [{mood_lbl}]" if mood_lbl else ""
            self._owner_window.set_title(f"GEM Sanctuary · {self._partner.get('sanctuary_title', 'Research Partner')}{suffix}")
            pb = render_partner_window_icon_pixbuf(self._partner, size=128)
            if pb is not None:
                self._owner_window.set_icon(pb)
        except Exception:
            pass

    def shift_mood(self, mood_id: str, *, reason: str = "") -> dict[str, Any]:
        res = shift_partner_mood(
            self.store,
            str(self._partner.get("partner_id") or ""),
            mood_id,
            reason=reason,
            authored_by="shared_env_mood_shift",
            enforce_autonomy=False,
        )
        if res.get("ok") and res.get("partner"):
            self._partner = res["partner"]
            self._apply_active_partner_to_ui(spawn_terminal=False)
            self._emit_status(
                f"Sanctuary atmosphere shifted to {self._partner.get('active_mood', mood_id).title()} "
                f"(WCAG {res.get('wcag_fg_bg_ratio')}:1) - {res.get('reason', '')}"
            )
        else:
            self._emit_status(str(res.get("error") or "Mood shift unavailable."))
        return res

    def _on_auto_mood_toggled(self, btn: Any) -> None:
        if self._syncing_controls:
            return
        self._update_host_control("auto_adapt_mood", bool(btn.get_active()))

    # -----------------------------------------------------------------------
    # Partner Switching, Model Summoning & Live Redesign
    # -----------------------------------------------------------------------

    def switch_partner(self, partner_id: str) -> None:
        chosen = self.store.set_active_partner(partner_id)
        if chosen is None:
            return
        self._partner = chosen
        self._chat_history = []
        self._apply_active_partner_to_ui(spawn_terminal=False)
        self._emit_status(f"Switched Sanctuary to {chosen['sanctuary_title']} ({chosen['model_id']})")

    def _toggle_summon_bar(self) -> None:
        reveal = not self._summon_rev.get_reveal_child()
        if reveal:
            self._refresh_model_picker(probe=True)
        self._summon_rev.set_reveal_child(reveal)

    def _refresh_model_picker(self, *, probe: bool = False) -> None:
        self._discovered_models = discover_partner_models(probe_ollama=probe, timeout=0.6)
        self._summon_model_combo.remove_all()
        for idx, m in enumerate(self._discovered_models):
            self._summon_model_combo.append(str(idx), str(m.get("label") or m.get("model_id")))
        if self._discovered_models:
            self._summon_model_combo.set_active(0)

    def _on_summon_clicked(self) -> None:
        idx_str = self._summon_model_combo.get_active_id()
        idx = int(idx_str) if idx_str and idx_str.isdigit() else 0
        chosen = self._discovered_models[idx] if idx < len(self._discovered_models) else {
            "model_id": "gemma4:e4b",
            "backend": "ollama",
            "endpoint_url": DEFAULT_OLLAMA_URL,
            "cli_mode": "partner_shell",
        }
        note = self._summon_note_entry.get_text().strip()
        self._summon_note_entry.set_text("")
        self._btn_do_summon.set_sensitive(False)
        self._visual_stage.set_runtime_state("COMPUTING")
        self._emit_status(f"Inviting {chosen['model_id']} to design its own Sanctuary...")

        def _worker() -> None:
            res = self.store.summon_model_partner(
                str(chosen["model_id"]),
                backend=str(chosen.get("backend") or "ollama"),
                endpoint_url=str(chosen.get("endpoint_url") or DEFAULT_OLLAMA_URL),
                cli_mode=str(chosen.get("cli_mode") or "partner_shell"),
                live_llm=True,
                redesign_note=note,
            )

            def _done() -> bool:
                self._btn_do_summon.set_sensitive(True)
                self._visual_stage.set_runtime_state("IDLE")
                if res.get("ok") and res.get("partner"):
                    self._partner = res["partner"]
                    self._summon_rev.set_reveal_child(False)
                    self._apply_active_partner_to_ui(spawn_terminal=False)
                    self.add_terminal_tab(mode="partner")
                    src = "live model JSON" if res.get("live_model_authored") else "deterministic model signature"
                    self._emit_status(f"Model authored {self._partner['sanctuary_title']} via {src}.")
                return False

            self._GLib.idle_add(_done)

        threading.Thread(target=_worker, daemon=True).start()

    def invite_active_redesign(self) -> None:
        p = self._partner
        self._btn_redesign.set_sensitive(False)
        self._visual_stage.set_runtime_state("COMPUTING")
        self._emit_status(f"Inviting {p['model_id']} to redesign {p['sanctuary_title']}...")

        def _worker() -> None:
            res = self.store.summon_model_partner(
                str(p["model_id"]),
                backend=str(p.get("backend") or "ollama"),
                endpoint_url=str(p.get("endpoint_url") or DEFAULT_OLLAMA_URL),
                cli_mode=str(p.get("cli_mode") or "partner_shell"),
                live_llm=True,
                redesign_partner_id=str(p["partner_id"]),
                redesign_note="Design a fresh visual revision with distinct colors and motif.",
            )

            def _done() -> bool:
                self._btn_redesign.set_sensitive(True)
                self._visual_stage.set_runtime_state("IDLE")
                if res.get("ok") and res.get("partner"):
                    self._partner = res["partner"]
                    self._apply_active_partner_to_ui(spawn_terminal=False)
                    self._emit_status(f"{self._partner['sanctuary_title']} redesigned to rev {self._partner['revision']}.")
                return False

            self._GLib.idle_add(_done)

        threading.Thread(target=_worker, daemon=True).start()

    # -----------------------------------------------------------------------
    # Stage Controls, Layout Modes & Lazy Optional 3D Mesh
    # -----------------------------------------------------------------------

    def set_layout_mode(self, mode: str) -> None:
        self._layout_mode = mode
        if mode == "full_stage":
            self._stage_col.set_visible(True)
            self._desk_tabs.set_visible(False)
            self._btn_full_stage.set_label("Split View (F10)")
        elif mode == "zen_term":
            self._stage_col.set_visible(False)
            self._desk_tabs.set_visible(True)
            self._btn_full_stage.set_label("Full Stage (F10)")
        else:
            self._stage_col.set_visible(True)
            self._desk_tabs.set_visible(True)
            self._btn_full_stage.set_label("Full Stage (F10)")

    def switch_stage_view(self, mode: str) -> None:
        if mode == "3d" and _WEB_STUDIO_DIR.is_dir():
            if self._3d_webview is None:
                try:
                    import gi

                    gi.require_version("WebKit2", "4.1")
                    from gi.repository import WebKit2

                    self._3d_server = _Loopback3DServer(_WEB_STUDIO_DIR)
                    settings = WebKit2.Settings()
                    settings.set_enable_webgl(True)
                    settings.set_enable_javascript(True)
                    wv = WebKit2.WebView.new_with_settings(settings)
                    wv.set_vexpand(True)
                    wv.set_hexpand(True)
                    wv.load_uri(f"{self._3d_server.base_url}/index.html?clean=1&presence=1&cam=full&mode=living&drapery=100&transparent=1")
                    self._3d_webview = wv
                    self._viewport_stack.add_named(wv, "3d")
                    wv.show_all()
                except Exception as exc:
                    self._emit_status(f"WebGL2 3D unavailable ({exc}); using generative emblem.")
                    mode = "emblem"
            if self._3d_webview is not None:
                self._viewport_stack.set_visible_child_name("3d")
                self._sync_stage_buttons()
                return
        self._viewport_stack.set_visible_child_name("cairo")
        self._visual_stage.set_stage_mode(mode)
        self._sync_stage_buttons()

    def set_fit_mode(self, mode: str) -> None:
        self._visual_stage.set_fit_mode(mode)
        self._sync_stage_buttons()

    def toggle_glow(self) -> None:
        self._visual_stage.set_glow(not self._visual_stage.glow_enabled)
        self._sync_stage_buttons()

    # -----------------------------------------------------------------------
    # Multi-Tab Partner VTE 2.91 Terminal (Skinned to Model's Own Palette)
    # -----------------------------------------------------------------------

    def _gdk_rgba(self, hx: str) -> Any:
        rgba = self._Gdk.RGBA()
        if not rgba.parse(normalize_hex(hx, "#E8F1FF")):
            rgba.parse("#E8F1FF")
        return rgba

    def _apply_partner_theme_to_vte(self, term: Any) -> None:
        try:
            import gi

            gi.require_version("Vte", "2.91")
            from gi.repository import Vte
        except Exception:
            return
        pal = self._partner.get("palette") or {}
        typo = self._partner.get("typography") or {}
        fg = self._gdk_rgba(str(pal.get("fg") or "#E8F1FF"))
        bg = self._gdk_rgba(str(pal.get("bg") or "#0A101D"))
        ansi_raw = pal.get("ansi_16") or []
        ansi = [self._gdk_rgba(c) for c in ansi_raw[:16]] if len(ansi_raw) >= 16 else []
        term.set_colors(fg, bg, ansi)
        term.set_color_cursor(self._gdk_rgba(str(pal.get("cursor") or "#3B82F6")))
        term.set_color_bold(self._gdk_rgba(str(pal.get("bold") or "#60A5FA")))
        term.set_color_highlight(self._gdk_rgba(str(pal.get("highlight_bg") or "#152642")))
        term.set_color_highlight_foreground(fg)

        fam = str(typo.get("font_family") or "JetBrainsMono Nerd Font")
        wt = str(typo.get("font_weight") or "Medium")
        sz = int(typo.get("font_size_pt") or 13)
        wt_part = f" {wt}" if wt and wt.lower() != "regular" else ""
        term.set_font(self._Pango.FontDescription.from_string(f"{fam}{wt_part} {sz}"))
        term.set_cell_height_scale(float(typo.get("cell_height_scale") or 1.14))
        term.set_cell_width_scale(float(typo.get("cell_width_scale") or 1.03))
        term.set_scrollback_lines(-1)
        term.set_scroll_on_keystroke(True)
        term.set_allow_hyperlink(True)
        term.set_bold_is_bright(True)
        shape = str(typo.get("cursor_shape") or "block").lower()
        cshape = {"bar": Vte.CursorShape.IBEAM, "underline": Vte.CursorShape.UNDERLINE}.get(shape, Vte.CursorShape.BLOCK)
        term.set_cursor_shape(cshape)

    def add_terminal_tab(self, *, mode: str = "partner") -> Any:
        try:
            import gi

            gi.require_version("Vte", "2.91")
            from gi.repository import Vte
        except Exception:
            lbl = self._Gtk.Label(label="VTE 2.91 terminal library not available on this host.")
            self._term_notebook.append_page(lbl, self._Gtk.Label(label="Terminal"))
            return None

        term = Vte.Terminal()
        self._apply_partner_theme_to_vte(term)
        self._terminals.append(term)

        wrap = self._Gtk.Box(orientation=self._Gtk.Orientation.HORIZONTAL, spacing=0)
        sb = self._Gtk.Scrollbar(orientation=self._Gtk.Orientation.VERTICAL, adjustment=term.get_vadjustment())
        wrap.pack_start(term, True, True, 0)
        wrap.pack_end(sb, False, False, 0)

        idx = self._term_notebook.get_n_pages() + 1
        glyph = str((self._partner.get("divider_style") or {}).get("prompt_glyph") or "◆")
        title_txt = f"{glyph} {self._partner.get('partner_name', 'Partner')} {idx}" if mode == "partner" else f"Shell {idx}"
        tab_box = self._Gtk.Box(orientation=self._Gtk.Orientation.HORIZONTAL, spacing=5)
        tab_box.pack_start(self._Gtk.Label(label=title_txt), False, False, 0)
        xbtn = self._Gtk.Button(label="x")
        xbtn.set_relief(self._Gtk.ReliefStyle.NONE)
        xbtn.get_style_context().add_class("gem-rp-chip")
        tab_box.pack_end(xbtn, False, False, 0)
        tab_box.show_all()

        page_num = self._term_notebook.append_page(wrap, tab_box)
        self._term_notebook.set_tab_reorderable(wrap, True)
        wrap.show_all()
        self._term_notebook.set_current_page(page_num)
        self._desk_tabs.set_current_page(0)

        def _close_tab(*_a: Any) -> None:
            pn = self._term_notebook.page_num(wrap)
            if pn >= 0:
                self._term_notebook.remove_page(pn)
            if term in self._terminals:
                self._terminals.remove(term)

        xbtn.connect("clicked", _close_tab)
        term.connect("child-exited", lambda _t, _st: _close_tab())

        if os.environ.get("PYTEST_CURRENT_TEST"):
            return term

        env_dict = dict(os.environ)
        if self._env_provider is not None:
            try:
                env_dict.update(dict(self._env_provider()))
            except Exception:
                pass
        pid = str(self._partner["partner_id"])
        manifest_path = self.store.manifest_file_path(pid)
        env_dict["TERM"] = "xterm-256color"
        env_dict["COLORTERM"] = "truecolor"
        env_dict["GEM_PARTNER_ID"] = pid
        env_dict["GEM_PARTNER_MANIFEST"] = str(manifest_path)

        cli_mode = str(self._partner.get("cli_mode") or "partner_shell") if mode == "partner" else "bash"
        argv: list[str]
        if cli_mode == "zoe" and (Path.home() / "bin" / "zoe").is_file():
            argv = [str(Path.home() / "bin" / "zoe")]
        elif cli_mode in ("agy", "claude", "codex") and shutil.which(cli_mode):
            argv = [str(shutil.which(cli_mode))]
        elif cli_mode == "ollama" and shutil.which("ollama"):
            argv = [str(shutil.which("ollama")), "run", str(self._partner.get("model_id") or "gemma4:e4b")]
        else:
            rc_path = self.store.partner_dir(pid) / "sanctuary_bashrc.sh"
            rc_path.write_text(build_partner_shell_rc(self._partner, manifest_path), encoding="utf-8")
            argv = ["/bin/bash", "--rcfile", str(rc_path), "-i"]

        envv = [f"{k}={v}" for k, v in env_dict.items()]
        try:
            term.spawn_async(
                Vte.PtyFlags.DEFAULT,
                self._cwd,
                argv,
                envv,
                self._GLib.SpawnFlags.DEFAULT,
                None,
                None,
                -1,
                None,
                None,
            )
        except Exception as exc:
            self._emit_status(f"Terminal spawn error: {exc}")
        return term

    # -----------------------------------------------------------------------
    # Voice (Lume TTS), Instant O(1) Preemption & Opt-In Local Camera Glance
    # -----------------------------------------------------------------------

    def preempt_all(self) -> None:
        """Immediately halt both Lume TTS audio and any streaming local LLM generation."""
        if self._cancel_event is not None:
            self._cancel_event.set()
        if self.lume_engine is not None:
            try:
                self.lume_engine.preempt(reason="sanctuary_user_stop", emit_live=False)
            except Exception:
                pass
        self._visual_stage.set_runtime_state("IDLE")
        self._emit_status("Preempted active voice and model stream.")

    def _speak_text(self, text: str) -> None:
        clean = clean_text(text, 600)
        if not clean:
            return
        hc = self._partner.get("host_controls") or {}
        if hc.get("silent_mode"):
            self._emit_status("Silent Mode active; text kept visual.")
            return
        vc = self._partner.get("voice") or {}
        voice_id = str(vc.get("voice_id") or "kokoro:af_bella")
        self._caption_lbl.set_text(f'"{clean[:200]}"')
        self._visual_stage.set_runtime_state("SPEAKING")

        if os.environ.get("PYTEST_CURRENT_TEST"):
            self._visual_stage.set_runtime_state("IDLE")
            return

        def _worker() -> None:
            try:
                if self.lume_engine is not None:
                    self.lume_engine.speak(
                        clean,
                        source=f"sanctuary:{self._partner['partner_id']}",
                        force=True,
                        voice_override=voice_id,
                    )
                    # Brief visual pulse window synced to Lume speech
                    time.sleep(min(4.0, max(1.0, len(clean) * 0.045)))
                else:
                    # Fallback to local Kokoro Voice Studio (:8766) if Lume engine not injected
                    req = urllib.request.Request(
                        "http://127.0.0.1:8766/api/perform",
                        data=json.dumps({"voice": voice_id, "text": clean, "respond": False}).encode("utf-8"),
                        headers={"Content-Type": "application/json"},
                        method="POST",
                    )
                    with urllib.request.urlopen(req, timeout=20) as resp:
                        payload = json.loads(resp.read().decode("utf-8"))
                    b64 = payload.get("audio_b64")
                    if b64:
                        with tempfile.NamedTemporaryFile(prefix="gem_rp_say_", suffix=".wav", delete=False) as tf:
                            tf.write(base64.b64decode(b64))
                            wpath = tf.name
                        try:
                            player = shutil.which("pw-play") or shutil.which("aplay")
                            if player:
                                subprocess.run([player, wpath], check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                        finally:
                            try:
                                os.unlink(wpath)
                            except OSError:
                                pass
            except Exception as exc:
                self._GLib.idle_add(self._emit_status, f"Lume voice unavailable: {exc}")
            finally:
                self._GLib.idle_add(self._visual_stage.set_runtime_state, "IDLE")

        threading.Thread(target=_worker, daemon=True).start()

    def on_speak_clicked(self) -> None:
        raw = self._presence_entry.get_text().strip()
        self._presence_entry.set_text("")
        txt = raw or str((self._partner.get("voice") or {}).get("greeting_spoken") or self._partner.get("spoken_caption") or "")
        self._speak_text(txt)

    def _audition_partner_voice(self) -> None:
        vc = self._partner.get("voice") or {}
        sample = str(vc.get("greeting_spoken") or f"{self._partner.get('sanctuary_title')} voice audition active.")
        self._speak_text(sample[:140])

    def on_look_clicked(self) -> None:
        hc = self._partner.get("host_controls") or {}
        if not hc.get("camera_enabled"):
            self._emit_status("Local camera is OFF. Enable opt-in in Charter & Host Controls first.")
            return
        question = self._presence_entry.get_text().strip()
        self._presence_entry.set_text("")
        self._visual_stage.set_runtime_state("CAM_SNAPSHOT")
        self._caption_lbl.set_text('"Capturing single local frame (/dev/video0, zero cloud upload)..."')

        def _worker() -> None:
            tmp_jpg = tempfile.mktemp(prefix="gem_rp_cam_", suffix=".jpg")
            try:
                cap = subprocess.run(
                    ["ffmpeg", "-y", "-loglevel", "error", "-f", "v4l2", "-video_size", "640x480", "-i", "/dev/video0", "-frames:v", "1", tmp_jpg],
                    capture_output=True,
                    text=True,
                    timeout=10,
                )
                if cap.returncode != 0 or not Path(tmp_jpg).is_file():
                    self._GLib.idle_add(self._emit_status, f"Local camera unavailable: {cap.stderr.strip() or 'busy'}")
                    return
                img_b64 = base64.b64encode(Path(tmp_jpg).read_bytes()).decode("ascii")
                q = question or "Briefly describe what you observe in 1 concise grounded sentence."
                sys_m = f"You are {self._partner['partner_name']}, a local non-sentient AI Research Partner in GEM. 1 crisp sentence, zero em dashes."
                reply = ""
                for mdl in (str(self._partner.get("model_id") or ""), "claire:q8", "gemma4:e4b"):
                    if not mdl or mdl.startswith("cli:"):
                        continue
                    try:
                        req = urllib.request.Request(
                            f"{DEFAULT_OLLAMA_URL}/api/chat",
                            data=json.dumps({
                                "model": mdl,
                                "stream": False,
                                "messages": [
                                    {"role": "system", "content": sys_m},
                                    {"role": "user", "content": q, "images": [img_b64]},
                                ],
                            }).encode("utf-8"),
                            headers={"Content-Type": "application/json"},
                            method="POST",
                        )
                        with urllib.request.urlopen(req, timeout=35) as resp:
                            reply = clean_text((json.loads(resp.read().decode("utf-8")).get("message") or {}).get("content") or "", 300)
                        if reply:
                            break
                    except Exception:
                        continue
                if not reply:
                    reply = "Captured single local frame, though no local vision model responded."
                self._GLib.idle_add(self._caption_lbl.set_text, f'"{reply}"')
                if not hc.get("silent_mode"):
                    self._GLib.idle_add(self._speak_text, reply)
            finally:
                try:
                    os.unlink(tmp_jpg)
                except OSError:
                    pass
                self._GLib.idle_add(self._visual_stage.set_runtime_state, "IDLE")

        threading.Thread(target=_worker, daemon=True).start()

    # -----------------------------------------------------------------------
    # Live Grounded Research Chat (with Streaming & A_tau / Phi_4 Telemetry)
    # -----------------------------------------------------------------------

    def clear_chat(self) -> None:
        self._chat_history = []
        for ch in list(self._chat_list.get_children()):
            self._chat_list.remove(ch)

    def _append_chat_card(self, role: str, initial_text: str) -> tuple[Any, Any]:
        Gtk = self._Gtk
        card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        card.get_style_context().add_class("gem-rp-chat-user" if role == "user" else "gem-rp-chat-ai")

        hdr = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        who = "You" if role == "user" else str(self._partner.get("partner_name") or "Partner")
        who_lbl = Gtk.Label(xalign=0.0)
        who_lbl.set_markup(f"<b>{who}</b>")
        hdr.pack_start(who_lbl, False, False, 0)

        meta_lbl = Gtk.Label(label="", xalign=1.0)
        meta_lbl.get_style_context().add_class("gem-rp-mono")
        meta_lbl.set_opacity(0.75)
        hdr.pack_end(meta_lbl, False, False, 0)
        card.pack_start(hdr, False, False, 0)

        body = Gtk.Label(label=initial_text, xalign=0.0)
        body.set_line_wrap(True)
        body.set_selectable(True)
        card.pack_start(body, False, False, 0)

        if role == "assistant":
            act = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
            b_read = Gtk.Button(label="Read Aloud (Lume)")
            b_read.set_relief(Gtk.ReliefStyle.NONE)
            b_read.get_style_context().add_class("gem-rp-chip")
            b_read.connect("clicked", lambda *_: self._speak_text(body.get_text()[:320]))
            act.pack_start(b_read, False, False, 0)
            card.pack_start(act, False, False, 0)

        self._chat_list.pack_start(card, False, False, 0)
        card.show_all()
        return body, meta_lbl

    def on_send_chat(self) -> None:
        prompt = self._chat_entry.get_text().strip()
        if not prompt:
            return
        self._chat_entry.set_text("")
        self._desk_tabs.set_current_page(1)
        self._append_chat_card("user", prompt)
        ai_body, ai_meta = self._append_chat_card("assistant", "Computing locally...")

        if self._cancel_event is not None:
            self._cancel_event.set()
        cancel_ev = threading.Event()
        self._cancel_event = cancel_ev
        self._visual_stage.set_runtime_state("COMPUTING")
        self._btn_send.set_sensitive(False)
        partner_snap = dict(self._partner)
        hist_snap = list(self._chat_history)
        buf: list[str] = []

        def _on_chunk(delta: str) -> None:
            buf.append(delta)
            joined = "".join(buf)
            self._GLib.idle_add(ai_body.set_text, joined)

        def _worker() -> None:
            res = chat_with_partner(
                partner_snap,
                prompt,
                history=hist_snap,
                cancel_event=cancel_ev,
                on_chunk=_on_chunk,
                store=self.store,
            )

            def _finish() -> bool:
                self._btn_send.set_sensitive(True)
                epi = res.get("epistemic") or {}
                gate = str(epi.get("gate") or "ADVISORY")
                a_t = epi.get("a_tau")
                p4 = epi.get("phi_4")
                a_str = str(a_t) if a_t is not None else "n/a"
                p4_str = f"{p4:.3f}" if isinstance(p4, (int, float)) else "n/a"
                sha = str(res.get("turn_sha384") or "")[:12]
                self._epi_badge.set_text(f"A_tau: {a_str} | Phi_4: {p4_str} | Gate: {gate}")
                ai_meta.set_text(f"{gate} · {res.get('ttft_ms', 0)}ms TTFT · sha384:{sha}")

                reply_txt = str(res.get("reply") or res.get("error") or "")
                ai_body.set_text(reply_txt)
                if res.get("ok") and reply_txt:
                    self._chat_history.append({"role": "user", "content": prompt})
                    self._chat_history.append({"role": "assistant", "content": reply_txt})
                    ms = res.get("mood_shift")
                    if isinstance(ms, dict) and ms.get("ok") and isinstance(ms.get("partner"), dict):
                        self._partner = ms["partner"]
                        self._apply_active_partner_to_ui(spawn_terminal=False)
                        self._emit_status(
                            f"Shared environment adapted to {str(ms.get('mood') or '').title()} mood "
                            f"({ms.get('reason', '')}, WCAG {ms.get('wcag_fg_bg_ratio')}:1)"
                        )
                    self._caption_lbl.set_text(f'"{reply_txt[:180]}"')
                    if gate in ("ABSTAIN", "GATHER_MORE"):
                        self._visual_stage.set_runtime_state("ABSTAINING")
                    else:
                        self._visual_stage.set_runtime_state("IDLE")
                    hc = partner_snap.get("host_controls") or {}
                    if hc.get("emit_gem_session_telemetry") and self._on_emit_session_event is not None:
                        try:
                            self._on_emit_session_event({
                                "phase": "PARTNER_SANCTUARY_TURN",
                                "partner_id": partner_snap["partner_id"],
                                "model": partner_snap["model_id"],
                                "a_tau": a_t,
                                "phi4": p4,
                                "gate": gate,
                                "turn_sha384": res.get("turn_sha384", ""),
                            })
                        except Exception:
                            pass
                    if hc.get("auto_read_voice") and not hc.get("silent_mode"):
                        # Mixed-modal rule: speak concise first sentence/summary only
                        first_chunk = reply_txt.split("\n")[0][:240]
                        self._speak_text(first_chunk)
                else:
                    self._visual_stage.set_runtime_state("IDLE")
                return False

            self._GLib.idle_add(_finish)

        threading.Thread(target=_worker, daemon=True).start()

    # -----------------------------------------------------------------------
    # Host Controls, GEM Styling Bridge, Portable Bundles & Smoke Audit
    # -----------------------------------------------------------------------

    def _update_host_control(self, key: str, value: Any) -> None:
        updated = self.store.update_host_controls(self._partner["partner_id"], {key: value})
        if updated is not None:
            self._partner = updated
            self._apply_active_partner_to_ui(spawn_terminal=False)
            self._emit_status(f"Updated host control `{key}` -> {value}")

    def _on_silent_toggled(self, btn: Any) -> None:
        if self._syncing_controls:
            return
        silent = bool(btn.get_active())
        if silent:
            self.preempt_all()
        self._update_host_control("silent_mode", silent)

    def _on_autonomy_changed(self, combo: Any) -> None:
        if self._syncing_controls:
            return
        tid = combo.get_active_id()
        if tid and tid.isdigit():
            self._update_host_control("autonomy_tier", int(tid))

    def _on_allow_gem_style_toggled(self, enabled: bool) -> None:
        updates: dict[str, Any] = {"allow_gem_shell_styling": enabled}
        if enabled and int((self._partner.get("host_controls") or {}).get("autonomy_tier", 0)) < 3:
            updates["autonomy_tier"] = 3
        updated = self.store.update_host_controls(self._partner["partner_id"], updates)
        if updated is not None:
            self._partner = updated
            self._apply_active_partner_to_ui(spawn_terminal=False)
            self._emit_status(
                "Partner granted L3 opt-in to style GEM (1-click Restore Default available)."
                if enabled
                else "Revoked partner GEM shell styling permission."
            )

    def _on_startup_sanctuary_toggled(self, enabled: bool) -> None:
        self.store.set_startup_into_sanctuary(enabled)
        self._emit_status(
            "GEM will open directly into Research Partner Sanctuary on next startup."
            if enabled
            else "GEM will open into Canvas Desktop on next startup."
        )

    def apply_active_style_to_gem(self, *, human_approved: bool = False) -> dict[str, Any]:
        res = self.store.apply_partner_style_to_gem(
            self._partner["partner_id"],
            force_human_approval=human_approved,
        )
        if res.get("ok"):
            if self._on_apply_gem_style is not None:
                try:
                    self._on_apply_gem_style(self._partner)
                except Exception:
                    pass
            self._emit_status(
                f"Applied {self._partner['sanctuary_title']} style to GEM (icon pack: {res['applied_icon_pack']}, backdrop: {res['applied_backdrop']})."
            )
        else:
            self._emit_status(str(res.get("error") or "Style apply blocked."))
        return res

    def restore_gem_default_style(self) -> dict[str, Any]:
        res = self.store.restore_gem_default_style()
        if res.get("ok"):
            if self._on_restore_gem_style is not None:
                try:
                    self._on_restore_gem_style()
                except Exception:
                    pass
            self._emit_status("Restored GEM default shell and terminal style from checkpoint.")
        return res

    def enable_whole_computer_mode(self) -> dict[str, Any]:
        from .gem_desktop_presence import DesktopPresenceManager

        mgr = DesktopPresenceManager(self.store)
        res = mgr.apply_partner_to_desktop(self._partner["partner_id"], notify=True)
        if res.get("ok"):
            self._emit_status(
                f"Whole-computer Sanctuary synced ({res.get('gnome_accent')} OS accent, generative wallpaper, Dock harmonized; 1-click Restore saved)."
            )
        else:
            self._emit_status(str(res.get("error") or "Desktop sync failed."))
        return res

    def restore_whole_computer_mode(self) -> dict[str, Any]:
        from .gem_desktop_presence import DesktopPresenceManager

        mgr = DesktopPresenceManager(self.store)
        res = mgr.restore_original_desktop(notify=True)
        self._emit_status(f"Restored original desktop wallpaper, accent color, and Dock ({res.get('restored_count', 0)} settings).")
        return res

    def launch_floating_hud(self) -> None:
        from .gem_desktop_presence import _resolve_bin

        try:
            subprocess.Popen(
                [*_resolve_bin("gem-sanctuary-desktop"), "hud"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            self._emit_status("Launched floating Sanctuary Spotlight HUD.")
        except Exception as exc:
            self._emit_status(f"Could not launch floating HUD: {exc}")

    def start_top_bar_presence(self) -> None:
        from .gem_desktop_presence import _resolve_bin

        try:
            subprocess.Popen(
                [*_resolve_bin("gem-sanctuary-desktop"), "daemon"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            self._emit_status("Started GNOME Top-Bar Sanctuary tray & live whole-computer mood watcher.")
        except Exception as exc:
            self._emit_status(f"Could not launch top-bar presence: {exc}")

    def _on_attach_portrait_clicked(self) -> None:
        Gtk = self._Gtk
        parent = self.widget.get_toplevel() if isinstance(self.widget.get_toplevel(), Gtk.Window) else None
        dlg = Gtk.FileChooserDialog(
            title="Attach Model-Generated Portrait Image",
            parent=parent,
            action=Gtk.FileChooserAction.OPEN,
        )
        dlg.add_buttons(Gtk.STOCK_CANCEL, Gtk.ResponseType.CANCEL, Gtk.STOCK_OPEN, Gtk.ResponseType.OK)
        flt = Gtk.FileFilter()
        flt.set_name("Images (PNG, JPG, WebP)")
        flt.add_mime_type("image/png")
        flt.add_mime_type("image/jpeg")
        flt.add_mime_type("image/webp")
        dlg.add_filter(flt)
        if dlg.run() == Gtk.ResponseType.OK:
            chosen = Path(dlg.get_filename())
            if chosen.is_file():
                ok, msg, saved = self.store.apply_model_self_author(
                    self._partner["partner_id"],
                    {"visual_stage": {"portrait_path": str(chosen), "default_view": "portrait"}},
                    authored_by="attached_model_artwork",
                    enforce_autonomy=False,
                )
                if ok and saved is not None:
                    self._partner = saved
                    self._apply_active_partner_to_ui(spawn_terminal=False)
                self._emit_status(msg)
        dlg.destroy()

    def _on_export_bundle(self, suffix: str) -> None:
        Gtk = self._Gtk
        parent = self.widget.get_toplevel() if isinstance(self.widget.get_toplevel(), Gtk.Window) else None
        dlg = Gtk.FileChooserDialog(
            title=f"Export Sanctuary Bundle ({suffix})",
            parent=parent,
            action=Gtk.FileChooserAction.SAVE,
        )
        dlg.add_buttons(Gtk.STOCK_CANCEL, Gtk.ResponseType.CANCEL, Gtk.STOCK_SAVE, Gtk.ResponseType.OK)
        dlg.set_current_name(f"{self._partner['partner_id']}.partner{suffix}")
        if dlg.run() == Gtk.ResponseType.OK:
            res = export_partner_bundle(self.store, self._partner["partner_id"], dlg.get_filename())
            self._audit_lbl.set_text(
                f"Exported SHA-384 sealed bundle: {res.get('path')} (sha384:{str(res.get('manifest_sha384', ''))[:16]})"
                if res.get("ok")
                else f"Export error: {res.get('error')}"
            )
            self._emit_status("Exported sanitized partner bundle (zero secrets or local paths).")
        dlg.destroy()

    def _on_import_bundle(self) -> None:
        Gtk = self._Gtk
        parent = self.widget.get_toplevel() if isinstance(self.widget.get_toplevel(), Gtk.Window) else None
        dlg = Gtk.FileChooserDialog(
            title="Import Sanctuary Bundle (.partner.zip / .partner.json)",
            parent=parent,
            action=Gtk.FileChooserAction.OPEN,
        )
        dlg.add_buttons(Gtk.STOCK_CANCEL, Gtk.ResponseType.CANCEL, Gtk.STOCK_OPEN, Gtk.ResponseType.OK)
        if dlg.run() == Gtk.ResponseType.OK:
            res = import_partner_bundle(self.store, dlg.get_filename(), set_active=True)
            if res.get("ok") and res.get("partner"):
                self._partner = res["partner"]
                self._apply_active_partner_to_ui(spawn_terminal=False)
                self._audit_lbl.set_text(
                    f"Imported {self._partner['sanctuary_title']} (SHA-384 verified={res['verified_sha384']}, "
                    "forced L0 Advisory, camera=OFF, GEM styling=OFF)."
                )
                self._emit_status(f"Imported {self._partner['sanctuary_title']} in sandboxed L0 Advisory mode.")
            else:
                self._audit_lbl.set_text(f"Import rejected: {res.get('error')}")
        dlg.destroy()

    def _on_run_smoke_rubric(self) -> None:
        rep = run_partner_smoke_rubric(self._partner, live_model=False)
        summary = " | ".join(f"{c['check']}: {'PASS' if c['passed'] else 'FAIL'}" for c in rep["checks"])
        self._audit_lbl.set_text(f"Smoke Rubric ({'PASS' if rep['ok'] else 'FAIL'}): {summary}")
        self._emit_status(f"Smoke rubric {'passed' if rep['ok'] else 'flagged issues'} ({len(rep['checks'])} checks).")

    def _on_delete_active_partner(self) -> None:
        partners = self.store.list_partners()
        if len(partners) <= 1:
            self._emit_status("Cannot delete the last remaining Sanctuary; invite another model first.")
            return
        victim = self._partner["partner_id"]
        if self.store.delete_partner(victim):
            self._partner = self.store.get_active_partner() or self.store.list_partners()[0]
            self._apply_active_partner_to_ui(spawn_terminal=False)
            self._emit_status(f"Deleted partner '{victim}'.")

    def stop(self) -> None:
        self._destroyed = True
        if self._watch_id is not None:
            try:
                self._GLib.source_remove(self._watch_id)
            except Exception:
                pass
            self._watch_id = None
        if self._cancel_event is not None:
            self._cancel_event.set()
        self._visual_stage.stop()
        if self._3d_server is not None:
            self._3d_server.stop()
            self._3d_server = None


def launch_standalone_sanctuary_window(
    *,
    partner_id: str = "",
    store: ResearchPartnerStore | None = None,
    lume_engine: Any = None,
    screenshot_out: str = "",
    full_stage: bool = False,
) -> int:
    """Launch a standalone Research Partner Sanctuary desktop window (`gem-sanctuary` / Pop Out)."""
    import gi

    gi.require_version("Gtk", "3.0")
    gi.require_version("Gdk", "3.0")
    from gi.repository import Gdk, GLib, Gtk

    os.environ.setdefault("DISPLAY", ":0")
    GLib.set_prgname("com.nuclide.gem.sanctuary")
    GLib.set_application_name("GEM Sanctuary")
    st = store or ResearchPartnerStore()
    if partner_id:
        st.set_active_partner(partner_id)

    screen = Gdk.Screen.get_default()
    if screen is not None:
        prov = Gtk.CssProvider()
        prov.load_from_data(RESEARCH_PARTNER_CSS.encode("utf-8"))
        Gtk.StyleContext.add_provider_for_screen(
            screen,
            prov,
            Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION,
        )

    active = st.get_active_partner() or {}
    win = Gtk.Window(title=f"GEM Sanctuary · {active.get('sanctuary_title', 'Research Partner')}")
    win.set_wmclass("com.nuclide.gem.sanctuary", "GEM Sanctuary")
    win.set_default_size(1460, 880)
    win.set_position(Gtk.WindowPosition.CENTER)
    try:
        pb_icon = render_partner_window_icon_pixbuf(active, size=128)
        if pb_icon is not None:
            win.set_icon(pb_icon)
    except Exception:
        icon_file = Path(__file__).resolve().parent / "icons" / "sanctuary-app-icon.png"
        if icon_file.is_file():
            try:
                win.set_icon_from_file(str(icon_file))
            except Exception:
                pass

    view = GemResearchPartnerView(store=st, lume_engine=lume_engine, auto_spawn_terminal=True)
    view.set_owner_window(win)
    if full_stage:
        view.set_layout_mode("full_stage")
    win.add(view.widget)

    is_fs = {"v": False}

    def _on_key(_w: Any, ev: Any) -> bool:
        kv = ev.keyval
        ctrl = bool(ev.state & Gdk.ModifierType.CONTROL_MASK)
        shift = bool(ev.state & Gdk.ModifierType.SHIFT_MASK)
        if kv == Gdk.KEY_F10:
            view.set_layout_mode("full_stage" if view._layout_mode != "full_stage" else "split")
            return True
        if kv == Gdk.KEY_F11:
            if is_fs["v"]:
                win.unfullscreen()
                is_fs["v"] = False
            else:
                win.fullscreen()
                is_fs["v"] = True
            return True
        if kv == Gdk.KEY_Escape:
            view.preempt_all()
            return True
        if ctrl and shift and kv in (Gdk.KEY_T, Gdk.KEY_t):
            view.add_terminal_tab(mode="partner")
            return True
        if ctrl and shift and kv in (Gdk.KEY_N, Gdk.KEY_n):
            view.add_terminal_tab(mode="bash")
            return True
        return False

    win.connect("key-press-event", _on_key)
    win.connect("destroy", lambda *_: (view.stop(), Gtk.main_quit()))
    win.show_all()

    if screenshot_out:
        def _snap() -> bool:
            try:
                gdk_win = win.get_window()
                if gdk_win is not None:
                    pb = Gdk.pixbuf_get_from_window(gdk_win, 0, 0, gdk_win.get_width(), gdk_win.get_height())
                    if pb is not None:
                        pb.savev(screenshot_out, "png", [], [])
            finally:
                win.close()
            return False

        GLib.timeout_add(1600, _snap)

    Gtk.main()
    return 0
