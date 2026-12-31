"""Whole-Computer Desktop Sanctuary Presence for GEM.

Extends a Model-Authored Research Partner Sanctuary beyond a single enclosed
window into an opt-in, fully reversible system-wide shared environment on Linux
GNOME/Wayland desktops (with clean cross-platform fallbacks):

  1. Living Generative Desktop Wallpaper (1920x1080 Cairo artwork reflecting
     the AI partner's self-authored geometry, palette, and live conversation mood).
  2. System-Wide OS Accent Color & Ubuntu Dock Harmonization via documented
     `gsettings` schemas (`org.gnome.desktop.interface accent-color`,
     `org.gnome.shell.extensions.dash-to-dock`).
  3. Native Top-Bar System Tray Companion (`org.kde.StatusNotifierItem` +
     `com.canonical.dbusmenu` over `Gio.DBus`, working natively with Ubuntu
     AppIndicators) displaying the live mood-colored Sanctuary prism icon.
  4. Frameless Floating Spotlight HUD (`gem-dashboard sanctuary hud`) that pops
     over any active app for instant grounded Q&A, Lume voice, and 1-click mood
     shifts without living inside a permanent window.
  5. Automatic SHA-384 Desktop Checkpoint & 1-Click Full Rollback restoring
     every original wallpaper, accent color, and Dock setting cleanly.

Constitutional invariants: advisory_only=True, clinical_action_authorized=False,
cure_claim=False, wet_lab_validation_required=True, sentience_claimed=False,
zoe_clone_claimed=False, l5_agi_qualified=False.
Axiom: measurement != evidence != belief update != action
"""
from __future__ import annotations

import copy
from datetime import datetime, timezone
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import sys
import threading
import time
from typing import Any, Callable, Mapping

import cairo

from .ccpm_kernel import canonical_sha384, constitutional_metadata
from .gem_research_partner import (
    SANCTUARY_MOOD_ORDER,
    SANCTUARY_MOOD_PRESETS,
    VISUAL_ARCHITECTURE_LABELS,
    ResearchPartnerStore,
    _atomic_write_json_0600,
    chat_with_partner,
    clean_text,
    hex_to_rgb,
    shift_partner_mood,
)

DESKTOP_PRESENCE_CONTRACT: str = "gem-sanctuary-desktop/v1.0"

# Valid GNOME 47-50 accent colors mapped to representative RGB anchors
_GNOME_ACCENT_RGB: dict[str, tuple[int, int, int]] = {
    "blue": (59, 130, 246),
    "teal": (6, 182, 212),
    "green": (16, 185, 129),
    "yellow": (234, 179, 8),
    "orange": (245, 158, 11),
    "red": (220, 20, 60),
    "pink": (236, 72, 153),
    "purple": (139, 92, 246),
    "slate": (100, 116, 139),
}

_MOOD_TO_GNOME_ACCENT: dict[str, str] = {
    "nocturne": "red",
    "analytical": "blue",
    "creative": "pink",
    "deep_focus": "green",
    "playful": "teal",
    "solar": "orange",
    "verify": "purple",
}

_CHECKPOINT_KEYS: tuple[tuple[str, str], ...] = (
    ("org.gnome.desktop.background", "picture-uri"),
    ("org.gnome.desktop.background", "picture-uri-dark"),
    ("org.gnome.desktop.background", "picture-options"),
    ("org.gnome.desktop.screensaver", "picture-uri"),
    ("org.gnome.desktop.interface", "accent-color"),
    ("org.gnome.shell.extensions.dash-to-dock", "custom-background-color"),
    ("org.gnome.shell.extensions.dash-to-dock", "background-color"),
    ("org.gnome.shell.extensions.dash-to-dock", "transparency-mode"),
    ("org.gnome.shell.extensions.dash-to-dock", "background-opacity"),
    ("org.gnome.settings-daemon.plugins.media-keys", "custom-keybindings"),
)

_HUD_KB_PATH: str = "/org/gnome/settings-daemon/plugins/media-keys/custom-keybindings/gem-sanctuary-hud/"
_REMIX_KB_PATH: str = "/org/gnome/settings-daemon/plugins/media-keys/custom-keybindings/gem-sanctuary-remix/"


def default_shared_space_dir() -> Path:
    return Path.home() / "Shared-Space"


def _resolve_bin(name: str) -> list[str]:
    found = shutil.which(name)
    if found:
        return [found]
    home_bin = Path.home() / "bin" / name
    if home_bin.is_file():
        return [str(home_bin)]
    if name == "gem-sanctuary":
        return [sys.executable, "-m", "caustic.cli", "sanctuary", "room"]
    return [sys.executable, "-m", "caustic.cli", "sanctuary", "desktop"]


def _now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def gnome_accent_for_partner(partner: Mapping[str, Any]) -> str:
    """Map the partner's active mood or accent hex to the closest native GNOME accent color."""
    mood = str(partner.get("active_mood") or "").strip().lower()
    if mood in _MOOD_TO_GNOME_ACCENT:
        return _MOOD_TO_GNOME_ACCENT[mood]
    pal = partner.get("palette") if isinstance(partner.get("palette"), Mapping) else {}
    r, g, b = hex_to_rgb(str(pal.get("accent") or "#3B82F6"))
    best = "blue"
    best_dist = 10**9
    for name, (ar, ag, ab) in _GNOME_ACCENT_RGB.items():
        d = (r - ar) ** 2 + (g - ag) ** 2 + (b - ab) ** 2
        if d < best_dist:
            best_dist = d
            best = name
    return best


def _run_gsettings(args: list[str], *, timeout: float = 3.0) -> tuple[bool, str]:
    if not shutil.which("gsettings"):
        return False, "gsettings not installed"
    try:
        proc = subprocess.run(
            ["gsettings", *args],
            capture_output=True,
            text=True,
            timeout=timeout,
        )
        return proc.returncode == 0, (proc.stdout or proc.stderr or "").strip()
    except Exception as exc:
        return False, str(exc)


def _detect_primary_monitor_size(default: tuple[int, int] = (1920, 1080)) -> tuple[int, int]:
    try:
        if shutil.which("xrandr"):
            out = subprocess.run(["xrandr", "--current"], capture_output=True, text=True, timeout=2.0).stdout
            for ln in out.splitlines():
                if "*" in ln:
                    tok = ln.strip().split()[0]
                    if "x" in tok:
                        w_s, h_s = tok.split("x", 1)
                        w, h = int(w_s), int(h_s)
                        if 800 <= w <= 7680 and 600 <= h <= 4320:
                            return w, h
    except Exception:
        pass
    return default


def _fit_text_px(cr: cairo.Context, text: str, max_px: float) -> str:
    """Truncate text cleanly at a word boundary with ellipsis so Cairo never clips mid-word."""
    s = str(text or "").strip()
    if not s or max_px <= 24.0:
        return ""
    if cr.text_extents(s).width <= max_px:
        return s
    words = s.split()
    out = ""
    for w in words:
        cand = f"{out} {w}".strip()
        if cr.text_extents(cand + "...").width <= max_px:
            out = cand
        else:
            break
    if out:
        return out + "..."
    # Single very long token fallback
    while len(s) > 4 and cr.text_extents(s + "...").width > max_px:
        s = s[:-1]
    return s + "..."


def _rounded_rect(cr: cairo.Context, x: float, y: float, w: float, h: float, r: float) -> None:
    r = max(0.0, min(r, w * 0.5, h * 0.5))
    cr.new_sub_path()
    cr.arc(x + w - r, y + r, r, -math.pi * 0.5, 0.0)
    cr.arc(x + w - r, y + h - r, r, 0.0, math.pi * 0.5)
    cr.arc(x + r, y + h - r, r, math.pi * 0.5, math.pi)
    cr.arc(x + r, y + r, r, math.pi, math.pi * 1.5)
    cr.close_path()


def _draw_gem_aes_window(
    cr: cairo.Context,
    x: float,
    y: float,
    w: float,
    h: float,
    title: str,
    *,
    bg_rgb: tuple[int, int, int],
    hl_rgb: tuple[int, int, int],
    ac_rgb: tuple[int, int, int],
    sf_rgb: tuple[int, int, int],
    fg_rgb: tuple[int, int, int],
    bd_rgb: tuple[int, int, int],
    active: bool = False,
) -> tuple[float, float, float, float]:
    """Draw a sharp classic Digital Research GEM AES window frame and return inner client rect."""
    bg_r, bg_g, bg_b = bg_rgb
    hl_r, hl_g, hl_b = hl_rgb
    ac_r, ac_g, ac_b = ac_rgb
    sf_r, sf_g, sf_b = sf_rgb
    fg_r, fg_g, fg_b = fg_rgb
    bd_r, bd_g, bd_b = bd_rgb

    tb_h = 28.0
    sb_w = 16.0

    # Subtle crisp drop shadow
    cr.set_source_rgba(0.0, 0.0, 0.0, 0.48 if active else 0.32)
    cr.rectangle(x + 8.0, y + 8.0, w, h)
    cr.fill()

    # Window outer body
    cr.set_source_rgba(bg_r / 255.0, bg_g / 255.0, bg_b / 255.0, 0.94 if active else 0.88)
    cr.rectangle(x, y, w, h)
    cr.fill()

    # Title bar band
    cr.set_source_rgba(
        (hl_r if active else bg_r) / 255.0,
        (hl_g if active else bg_g) / 255.0,
        (hl_b if active else bg_b) / 255.0,
        0.96,
    )
    cr.rectangle(x, y, w, tb_h)
    cr.fill()

    # Classic GEM AES horizontal title-bar pin-stripes
    cr.set_source_rgba(ac_r / 255.0, ac_g / 255.0, ac_b / 255.0, 0.42 if active else 0.22)
    cr.set_line_width(1.0)
    for sy in (y + 7.0, y + 11.0, y + 15.0, y + 19.0):
        cr.move_to(x + 30.0, sy)
        cr.line_to(x + w - 30.0, sy)
    cr.stroke()

    # Close box (left) & Full/Zoom box (right)
    for bx in (x, x + w - tb_h):
        cr.set_source_rgba(bg_r / 255.0, bg_g / 255.0, bg_b / 255.0, 0.95)
        cr.rectangle(bx, y, tb_h, tb_h)
        cr.fill()
        cr.set_source_rgba(ac_r / 255.0, ac_g / 255.0, ac_b / 255.0, 0.85 if active else 0.55)
        cr.set_line_width(1.2)
        cr.rectangle(bx + 0.5, y + 0.5, tb_h - 1.0, tb_h - 1.0)
        cr.stroke()
    # Close inner square + Full inner diamond
    cr.set_source_rgba(sf_r / 255.0, sf_g / 255.0, sf_b / 255.0, 0.90)
    cr.set_line_width(1.2)
    cr.rectangle(x + 8.0, y + 8.0, 12.0, 12.0)
    cr.stroke()
    fx = x + w - tb_h * 0.5
    fy = y + tb_h * 0.5
    cr.move_to(fx, fy - 6.0)
    cr.line_to(fx + 6.0, fy)
    cr.line_to(fx, fy + 6.0)
    cr.line_to(fx - 6.0, fy)
    cr.close_path()
    cr.stroke()

    # Centered title plaque clearing pin-stripes
    cr.select_font_face("Monospace", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
    cr.set_font_size(11.5)
    t_fit = _fit_text_px(cr, title, w - 84.0)
    ext = cr.text_extents(t_fit)
    tx = x + (w - ext.width) * 0.5
    cr.set_source_rgba((hl_r if active else bg_r) / 255.0, (hl_g if active else bg_g) / 255.0, (hl_b if active else bg_b) / 255.0, 0.98)
    cr.rectangle(tx - 10.0, y + 3.0, ext.width + 20.0, tb_h - 6.0)
    cr.fill()
    cr.set_source_rgba(fg_r / 255.0, fg_g / 255.0, fg_b / 255.0, 0.96 if active else 0.84)
    cr.move_to(tx - ext.x_bearing, y + 18.0)
    cr.show_text(t_fit)

    # Right vertical & bottom horizontal GEM scrollbars + resize corner
    cr.set_source_rgba(bd_r / 255.0, bd_g / 255.0, bd_b / 255.0, 0.30)
    cr.rectangle(x + w - sb_w, y + tb_h, sb_w, h - tb_h)
    cr.rectangle(x, y + h - sb_w, w, sb_w)
    cr.fill()
    # Active scrollbar thumbs
    cr.set_source_rgba(ac_r / 255.0, ac_g / 255.0, ac_b / 255.0, 0.48 if active else 0.28)
    cr.rectangle(x + w - sb_w + 2.0, y + tb_h + 24.0, sb_w - 4.0, max(32.0, (h - tb_h) * 0.35))
    cr.rectangle(x + 36.0, y + h - sb_w + 2.0, max(48.0, (w - sb_w) * 0.38), sb_w - 4.0)
    cr.fill()

    # Crisp outer & inner chrome borders
    cr.set_source_rgba(
        (ac_r if active else bd_r) / 255.0,
        (ac_g if active else bd_g) / 255.0,
        (ac_b if active else bd_b) / 255.0,
        0.92 if active else 0.72,
    )
    cr.set_line_width(1.6 if active else 1.2)
    cr.rectangle(x + 0.5, y + 0.5, w - 1.0, h - 1.0)
    cr.stroke()
    cr.set_line_width(1.0)
    cr.move_to(x, y + tb_h)
    cr.line_to(x + w, y + tb_h)
    cr.move_to(x + w - sb_w, y + tb_h)
    cr.line_to(x + w - sb_w, y + h)
    cr.move_to(x, y + h - sb_w)
    cr.line_to(x + w, y + h - sb_w)
    cr.stroke()

    return (x + 1.0, y + tb_h + 1.0, w - sb_w - 2.0, h - tb_h - sb_w - 2.0)


def _render_rome_aes_vdi_scene(
    cr: cairo.Context,
    w: int,
    h: int,
    *,
    bg_rgb: tuple[int, int, int],
    hl_rgb: tuple[int, int, int],
    ac_rgb: tuple[int, int, int],
    sf_rgb: tuple[int, int, int],
    fg_rgb: tuple[int, int, int],
    bd_rgb: tuple[int, int, int],
) -> None:
    """Render a crisp 3-window GEM Rome OS + Presentation Team 2.0 + VDI 3.1 & AES wallpaper."""
    bg_r, bg_g, bg_b = bg_rgb
    hl_r, hl_g, hl_b = hl_rgb
    ac_r, ac_g, ac_b = ac_rgb
    sf_r, sf_g, sf_b = sf_rgb
    fg_r, fg_g, fg_b = fg_rgb
    bd_r, bd_g, bd_b = bd_rgb

    sx = w / 1920.0
    sy = h / 1080.0
    sc = min(sx, sy)

    # 1. Classic GEM AES Menu Strip (top-left, clear of GNOME top bar and top-right Pinboard)
    mx, my, mw, mh = 42.0 * sx, 54.0 * sy, 790.0 * sx, 30.0 * sy
    _rounded_rect(cr, mx, my, mw, mh, 6.0)
    cr.set_source_rgba(bg_r / 255.0, bg_g / 255.0, bg_b / 255.0, 0.84)
    cr.fill_preserve()
    cr.set_source_rgba(ac_r / 255.0, ac_g / 255.0, ac_b / 255.0, 0.62)
    cr.set_line_width(1.1)
    cr.stroke()

    cr.select_font_face("Monospace", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
    cr.set_font_size(12.0 * sc)
    menu_items = ("◆ Desk", "GEM Rome OS", "Presentation Team 2.0", "VDI 3.1", "AES", "Nuclide |||")
    cur_x = mx + 18.0 * sx
    for idx_m, item in enumerate(menu_items):
        cr.set_source_rgba(
            (ac_r if idx_m == 0 else (sf_r if idx_m == len(menu_items) - 1 else fg_r)) / 255.0,
            (ac_g if idx_m == 0 else (sf_g if idx_m == len(menu_items) - 1 else fg_g)) / 255.0,
            (ac_b if idx_m == 0 else (sf_b if idx_m == len(menu_items) - 1 else fg_b)) / 255.0,
            0.95,
        )
        cr.move_to(cur_x, my + 19.5 * sy)
        cr.show_text(item)
        cur_x += cr.text_extents(item).x_advance + 28.0 * sx

    # 2. Window 1 (Upper-Left Back): GEM ROME OS · KERNEL & 103 APPS
    w1x, w1y, w1w, w1h = 190.0 * sx, 130.0 * sy, 580.0 * sx, 360.0 * sy
    c1x, c1y, c1w, c1h = _draw_gem_aes_window(
        cr,
        w1x,
        w1y,
        w1w,
        w1h,
        "GEM ROME OS · KERNEL, 103 APPS & SHA-384 BUS",
        bg_rgb=bg_rgb,
        hl_rgb=hl_rgb,
        ac_rgb=ac_rgb,
        sf_rgb=sf_rgb,
        fg_rgb=fg_rgb,
        bd_rgb=bd_rgb,
        active=False,
    )
    # Draw Kloster A_tau(p) superlevel curve + synchronous pipeline inside Window 1
    cr.save()
    cr.rectangle(c1x, c1y, c1w, c1h)
    cr.clip()
    # Pipeline modules across top of Window 1
    mods = ("APPS (103)", "AES LOOP", "VDI 3.1", "BUS SHA-384")
    bw = (c1w - 64.0 * sx) / len(mods) - 14.0 * sx
    for i_m, mlbl in enumerate(mods):
        bx = c1x + 24.0 * sx + i_m * (bw + 18.0 * sx)
        by = c1y + 24.0 * sy
        cr.set_source_rgba(hl_r / 255.0, hl_g / 255.0, hl_b / 255.0, 0.72)
        cr.rectangle(bx, by, bw, 36.0 * sy)
        cr.fill_preserve()
        cr.set_source_rgba(sf_r / 255.0, sf_g / 255.0, sf_b / 255.0, 0.65)
        cr.set_line_width(1.1)
        cr.stroke()
        cr.select_font_face("Monospace", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
        cr.set_font_size(10.5 * sc)
        cr.set_source_rgba(fg_r / 255.0, fg_g / 255.0, fg_b / 255.0, 0.92)
        ext = cr.text_extents(mlbl)
        cr.move_to(bx + (bw - ext.width) * 0.5 - ext.x_bearing, by + 22.0 * sy)
        cr.show_text(mlbl)
        if i_m < len(mods) - 1:
            cr.set_source_rgba(ac_r / 255.0, ac_g / 255.0, ac_b / 255.0, 0.85)
            cr.move_to(bx + bw, by + 18.0 * sy)
            cr.line_to(bx + bw + 18.0 * sx, by + 18.0 * sy)
            cr.stroke()
    # Smooth probability distribution + tau threshold line
    gx0, gy0 = c1x + 28.0 * sx, c1y + c1h - 46.0 * sy
    gw, gh = c1w - 56.0 * sx, c1h - 135.0 * sy
    tau_y = gy0 - gh * 0.34
    cr.set_source_rgba(bd_r / 255.0, bd_g / 255.0, bd_b / 255.0, 0.65)
    cr.set_line_width(1.0)
    cr.move_to(gx0, gy0)
    cr.line_to(gx0 + gw, gy0)
    cr.move_to(gx0, gy0)
    cr.line_to(gx0, gy0 - gh)
    cr.stroke()
    # Dashed tau line
    cr.set_dash([6.0, 4.0])
    cr.set_source_rgba(sf_r / 255.0, sf_g / 255.0, sf_b / 255.0, 0.72)
    cr.move_to(gx0, tau_y)
    cr.line_to(gx0 + gw, tau_y)
    cr.stroke()
    cr.set_dash([])
    # Shaded superlevel bars
    probs = (0.07, 0.14, 0.64, 0.88, 0.42, 0.18, 0.09, 0.05)
    bar_w = gw / (len(probs) * 1.45)
    for ib, pv in enumerate(probs):
        bx = gx0 + 14.0 * sx + ib * (bar_w * 1.42)
        bh = gh * pv
        above = pv > 0.34
        cr.set_source_rgba(
            (ac_r if above else bd_r) / 255.0,
            (ac_g if above else bd_g) / 255.0,
            (ac_b if above else bd_b) / 255.0,
            0.78 if above else 0.36,
        )
        cr.rectangle(bx, gy0 - bh, bar_w, bh)
        cr.fill_preserve()
        cr.set_source_rgba(sf_r / 255.0, sf_g / 255.0, sf_b / 255.0, 0.75 if above else 0.30)
        cr.set_line_width(1.0)
        cr.stroke()
    cr.select_font_face("Monospace", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_NORMAL)
    cr.set_font_size(10.5 * sc)
    cr.set_source_rgba(sf_r / 255.0, sf_g / 255.0, sf_b / 255.0, 0.86)
    cr.move_to(gx0, gy0 + 22.0 * sy)
    cr.show_text("A_tau(p) = |{x : p(x) > tau}|   |   Phi_4(p) = M_4^(1/4)   |   pre(state)")
    cr.restore()

    # 3. Window 3 (Lower-Left Mid-Layer): VDI 3.1 & AES FREESTANDING C99
    w3x, w3y, w3w, w3h = 190.0 * sx, 540.0 * sy, 610.0 * sx, 305.0 * sy
    c3x, c3y, c3w, c3h = _draw_gem_aes_window(
        cr,
        w3x,
        w3y,
        w3w,
        w3h,
        "VDI 3.1 & AES · FREESTANDING ZERO-LIBC C99",
        bg_rgb=bg_rgb,
        hl_rgb=hl_rgb,
        ac_rgb=ac_rgb,
        sf_rgb=sf_rgb,
        fg_rgb=fg_rgb,
        bd_rgb=bd_rgb,
        active=False,
    )
    cr.save()
    cr.rectangle(c3x, c3y, c3w, c3h)
    cr.clip()
    specs = (
        ("AES KERNEL", "evnt_multi · wind_set · objc_draw · menu_bar"),
        ("VDI 3.1", "v_pline · v_fillarea · bandpass edge cull (A_eps)"),
        ("SILICON", "18.87x Early-Z · 21.84x Compute · 0.0px error"),
        ("PARITY", "0-LSB Integer Parity | nm -u == 0 | bss == 0"),
        ("INVARIANT", "Halbwachs loop-free control | SHA-384 sealed"),
    )
    cr.select_font_face("Monospace", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_NORMAL)
    cr.set_font_size(11.5 * sc)
    for idx_s, (k_lbl, v_lbl) in enumerate(specs):
        ry = c3y + 34.0 * sy + idx_s * 34.0 * sy
        cr.set_source_rgba(ac_r / 255.0, ac_g / 255.0, ac_b / 255.0, 0.96)
        cr.move_to(c3x + 22.0 * sx, ry)
        cr.show_text(f"{k_lbl:11s}")
        cr.set_source_rgba(fg_r / 255.0, fg_g / 255.0, fg_b / 255.0, 0.88)
        cr.move_to(c3x + 124.0 * sx, ry)
        cr.show_text(_fit_text_px(cr, v_lbl, c3w - 144.0 * sx))
        cr.set_source_rgba(bd_r / 255.0, bd_g / 255.0, bd_b / 255.0, 0.28)
        cr.set_line_width(0.8)
        cr.move_to(c3x + 20.0 * sx, ry + 10.0 * sy)
        cr.line_to(c3x + c3w - 20.0 * sx, ry + 10.0 * sy)
        cr.stroke()
    # Bottom status line inside Window 3
    cr.set_source_rgba(sf_r / 255.0, sf_g / 255.0, sf_b / 255.0, 0.85)
    cr.move_to(c3x + 22.0 * sx, c3y + c3h - 24.0 * sy)
    cr.show_text("INPUT? / AES_DISPATCH -> VDI_RASTER -> OUTPUT!   [0 B heap]")
    cr.restore()

    # 4. Window 2 (Center-Right Foreground Hero): PRESENTATION TEAM 2.0 · VECTOR STUDIO
    w2x, w2y, w2w, w2h = 845.0 * sx, 225.0 * sy, 760.0 * sx, 495.0 * sy
    c2x, c2y, c2w, c2h = _draw_gem_aes_window(
        cr,
        w2x,
        w2y,
        w2w,
        w2h,
        "PRESENTATION TEAM 2.0 · ARTLINE & .PTP VECTOR STUDIO",
        bg_rgb=bg_rgb,
        hl_rgb=hl_rgb,
        ac_rgb=ac_rgb,
        sf_rgb=sf_rgb,
        fg_rgb=fg_rgb,
        bd_rgb=bd_rgb,
        active=True,
    )
    cr.save()
    cr.rectangle(c2x, c2y, c2w, c2h)
    cr.clip()

    # Left GEM Tool Strip inside Presentation Team window
    tool_w = 56.0 * sx
    cr.set_source_rgba(hl_r / 255.0, hl_g / 255.0, hl_b / 255.0, 0.45)
    cr.rectangle(c2x, c2y, tool_w, c2h)
    cr.fill()
    cr.set_source_rgba(ac_r / 255.0, ac_g / 255.0, ac_b / 255.0, 0.50)
    cr.set_line_width(1.0)
    cr.move_to(c2x + tool_w, c2y)
    cr.line_to(c2x + tool_w, c2y + c2h)
    cr.stroke()

    for it in range(6):
        ty = c2y + 24.0 * sy + it * 52.0 * sy
        is_sel = it == 1
        bx_t = c2x + 10.0 * sx
        bw_t = tool_w - 20.0 * sx
        bh_t = 38.0 * sy
        _rounded_rect(cr, bx_t, ty, bw_t, bh_t, 6.0)
        cr.set_source_rgba(
            (ac_r if is_sel else bg_r) / 255.0,
            (ac_g if is_sel else bg_g) / 255.0,
            (ac_b if is_sel else bg_b) / 255.0,
            0.38 if is_sel else 0.72,
        )
        cr.fill_preserve()
        cr.set_source_rgba((sf_r if is_sel else bd_r) / 255.0, (sf_g if is_sel else bd_g) / 255.0, (sf_b if is_sel else bd_b) / 255.0, 0.85)
        cr.set_line_width(1.1)
        cr.stroke()

        # Pure Cairo vector tool icons (zero font-glyph tofu dependency)
        icx = bx_t + bw_t * 0.5
        icy = ty + bh_t * 0.5
        cr.set_source_rgba(fg_r / 255.0, fg_g / 255.0, fg_b / 255.0, 0.96)
        cr.set_line_width(1.5 * sc)
        if it == 0:
            # Classic GEM pointer arrow
            cr.move_to(icx - 5.0 * sc, icy - 8.0 * sc)
            cr.line_to(icx - 5.0 * sc, icy + 6.0 * sc)
            cr.line_to(icx - 1.0 * sc, icy + 2.5 * sc)
            cr.line_to(icx + 4.0 * sc, icy + 8.0 * sc)
            cr.line_to(icx + 6.0 * sc, icy + 6.0 * sc)
            cr.line_to(icx + 1.5 * sc, icy + 1.0 * sc)
            cr.line_to(icx + 6.5 * sc, icy + 1.0 * sc)
            cr.close_path()
            cr.fill()
        elif it == 1:
            # Diamond prism tool
            cr.move_to(icx, icy - 8.0 * sc)
            cr.line_to(icx + 7.5 * sc, icy)
            cr.line_to(icx, icy + 8.0 * sc)
            cr.line_to(icx - 7.5 * sc, icy)
            cr.close_path()
            cr.stroke()
        elif it == 2:
            # Bezier S-curve tool
            cr.move_to(icx - 8.0 * sc, icy + 6.0 * sc)
            cr.curve_to(icx - 2.0 * sc, icy - 10.0 * sc, icx + 2.0 * sc, icy + 10.0 * sc, icx + 8.0 * sc, icy - 6.0 * sc)
            cr.stroke()
            cr.arc(icx - 8.0 * sc, icy + 6.0 * sc, 2.0 * sc, 0.0, 2.0 * math.pi)
            cr.arc(icx + 8.0 * sc, icy - 6.0 * sc, 2.0 * sc, 0.0, 2.0 * math.pi)
            cr.fill()
        elif it == 3:
            # 2x2 Drafting grid tool
            cr.rectangle(icx - 7.0 * sc, icy - 7.0 * sc, 14.0 * sc, 14.0 * sc)
            cr.move_to(icx, icy - 7.0 * sc)
            cr.line_to(icx, icy + 7.0 * sc)
            cr.move_to(icx - 7.0 * sc, icy)
            cr.line_to(icx + 7.0 * sc, icy)
            cr.stroke()
        elif it == 4:
            # Typography A tool
            cr.select_font_face("Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
            cr.set_font_size(15.0 * sc)
            ext = cr.text_extents("A")
            cr.move_to(icx - ext.width * 0.5 - ext.x_bearing, icy + ext.height * 0.5)
            cr.show_text("A")
        else:
            # Zoom lens tool
            cr.arc(icx - 2.0 * sc, icy - 2.0 * sc, 5.5 * sc, 0.0, 2.0 * math.pi)
            cr.stroke()
            cr.move_to(icx + 2.2 * sc, icy + 2.2 * sc)
            cr.line_to(icx + 7.5 * sc, icy + 7.5 * sc)
            cr.stroke()

    # Drafting rulers along top & left of canvas
    cvx, cvy = c2x + tool_w + 18.0 * sx, c2y + 18.0 * sy
    cvw, cvh = c2w - tool_w - 18.0 * sx, c2h - 18.0 * sy
    cr.set_source_rgba(bd_r / 255.0, bd_g / 255.0, bd_b / 255.0, 0.55)
    cr.set_line_width(0.9)
    for rx in range(0, int(cvw), max(12, int(24 * sx))):
        tick = 10.0 * sy if rx % max(24, int(96 * sx)) == 0 else 5.0 * sy
        cr.move_to(cvx + rx, c2y + 18.0 * sy - tick)
        cr.line_to(cvx + rx, c2y + 18.0 * sy)
    for ry in range(0, int(cvh), max(12, int(24 * sy))):
        tick = 10.0 * sx if ry % max(24, int(96 * sy)) == 0 else 5.0 * sx
        cr.move_to(c2x + tool_w + 18.0 * sx - tick, cvy + ry)
        cr.line_to(c2x + tool_w + 18.0 * sx, cvy + ry)
    cr.stroke()

    # Canvas drafting grid
    cr.set_source_rgba(bd_r / 255.0, bd_g / 255.0, bd_b / 255.0, 0.22)
    cr.set_line_width(0.8)
    step_c = 36.0 * sc
    gx = cvx + step_c
    while gx < cvx + cvw:
        cr.move_to(gx, cvy)
        cr.line_to(gx, cvy + cvh)
        gx += step_c
    gy = cvy + step_c
    while gy < cvy + cvh:
        cr.move_to(cvx, gy)
        cr.line_to(cvx + cvw, gy)
        gy += step_c
    cr.stroke()

    # Presentation Team Hero Artwork: Faceted Ruby Cathedral Diamond + Artline Bezier Handles
    pcx, pcy = cvx + cvw * 0.5, cvy + cvh * 0.5
    prad = min(cvw, cvh) * 0.36

    # Outer golden construction circles & diagonal crosshairs
    cr.set_source_rgba(sf_r / 255.0, sf_g / 255.0, sf_b / 255.0, 0.28)
    cr.set_line_width(1.0)
    cr.arc(pcx, pcy, prad * 1.18, 0.0, 2.0 * math.pi)
    cr.stroke()
    cr.set_dash([5.0, 5.0])
    cr.arc(pcx, pcy, prad * 0.74, 0.0, 2.0 * math.pi)
    cr.stroke()
    cr.set_dash([])

    # 8-point faceted ruby stained-glass rose behind central prism
    for k in range(8):
        a0 = k * (math.pi / 4.0)
        a1 = a0 + math.pi / 8.0
        a2 = a0 + math.pi / 4.0
        cr.move_to(pcx, pcy)
        cr.line_to(pcx + math.cos(a0) * prad * 0.72, pcy + math.sin(a0) * prad * 0.72)
        cr.line_to(pcx + math.cos(a1) * prad * 1.06, pcy + math.sin(a1) * prad * 1.06)
        cr.line_to(pcx + math.cos(a2) * prad * 0.72, pcy + math.sin(a2) * prad * 0.72)
        cr.close_path()
        cr.set_source_rgba(ac_r / 255.0, ac_g / 255.0, ac_b / 255.0, 0.24 if k % 2 == 0 else 0.11)
        cr.fill_preserve()
        cr.set_source_rgba(sf_r / 255.0, sf_g / 255.0, sf_b / 255.0, 0.45)
        cr.set_line_width(1.1)
        cr.stroke()

    # Central faceted dual-plane diamond prism
    top_pt = (pcx, pcy - prad * 0.96)
    bot_pt = (pcx, pcy + prad * 0.96)
    lft_pt = (pcx - prad * 0.62, pcy)
    rgt_pt = (pcx + prad * 0.62, pcy)
    cr.move_to(*top_pt)
    cr.line_to(*lft_pt)
    cr.line_to(*bot_pt)
    cr.close_path()
    cr.set_source_rgba(sf_r / 255.0, sf_g / 255.0, sf_b / 255.0, 0.44)
    cr.fill()
    cr.move_to(*top_pt)
    cr.line_to(*rgt_pt)
    cr.line_to(*bot_pt)
    cr.close_path()
    cr.set_source_rgba(ac_r / 255.0, ac_g / 255.0, ac_b / 255.0, 0.62)
    cr.fill()
    cr.move_to(*top_pt)
    cr.line_to(*rgt_pt)
    cr.line_to(*bot_pt)
    cr.line_to(*lft_pt)
    cr.close_path()
    cr.set_source_rgba(fg_r / 255.0, fg_g / 255.0, fg_b / 255.0, 0.95)
    cr.set_line_width(2.0)
    cr.stroke()

    # Artline 2.0 cubic Bezier sweep + tangent handles
    b0 = (cvx + cvw * 0.14, pcy + prad * 0.42)
    c_a = (pcx - prad * 0.55, pcy - prad * 1.15)
    c_b = (pcx + prad * 0.55, pcy + prad * 1.15)
    b1 = (cvx + cvw * 0.86, pcy - prad * 0.42)
    cr.set_source_rgba(fg_r / 255.0, fg_g / 255.0, fg_b / 255.0, 0.88)
    cr.set_line_width(1.6)
    cr.move_to(*b0)
    cr.curve_to(*c_a, *c_b, *b1)
    cr.stroke()
    # Tangent arms & handle nodes
    cr.set_source_rgba(sf_r / 255.0, sf_g / 255.0, sf_b / 255.0, 0.72)
    cr.set_line_width(1.0)
    cr.move_to(*b0)
    cr.line_to(*c_a)
    cr.move_to(*b1)
    cr.line_to(*c_b)
    cr.stroke()
    for hx, hy in (b0, b1, top_pt, bot_pt, lft_pt, rgt_pt):
        cr.set_source_rgba(bg_r / 255.0, bg_g / 255.0, bg_b / 255.0, 1.0)
        cr.rectangle(hx - 4.0, hy - 4.0, 8.0, 8.0)
        cr.fill_preserve()
        cr.set_source_rgba(fg_r / 255.0, fg_g / 255.0, fg_b / 255.0, 0.96)
        cr.set_line_width(1.3)
        cr.stroke()
    for hx, hy in (c_a, c_b):
        cr.arc(hx, hy, 4.2, 0.0, 2.0 * math.pi)
        cr.set_source_rgba(ac_r / 255.0, ac_g / 255.0, ac_b / 255.0, 1.0)
        cr.fill_preserve()
        cr.set_source_rgba(fg_r / 255.0, fg_g / 255.0, fg_b / 255.0, 0.95)
        cr.set_line_width(1.1)
        cr.stroke()

    # Crisp luminous 4-point center star inside diamond
    sr = prad * 0.30
    ir = sr * 0.28
    cr.move_to(pcx, pcy - sr)
    cr.line_to(pcx + ir, pcy - ir)
    cr.line_to(pcx + sr, pcy)
    cr.line_to(pcx + ir, pcy + ir)
    cr.line_to(pcx, pcy + sr)
    cr.line_to(pcx - ir, pcy + ir)
    cr.line_to(pcx - sr, pcy)
    cr.line_to(pcx - ir, pcy - ir)
    cr.close_path()
    cr.set_source_rgba(1.0, 1.0, 1.0, 0.98)
    cr.fill()

    cr.restore()


def render_desktop_wallpaper(
    partner: Mapping[str, Any],
    output_path: str | Path,
    *,
    width: int = 1920,
    height: int = 1080,
    shared_pins: list[Mapping[str, Any]] | None = None,
) -> Path:
    """Render a crisp widescreen generative Sanctuary wallpaper in the AI partner's live palette."""
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    w = max(800, int(width))
    h = max(600, int(height))

    pal = partner.get("palette") if isinstance(partner.get("palette"), Mapping) else {}
    vs = partner.get("visual_stage") if isinstance(partner.get("visual_stage"), Mapping) else {}
    bg_r, bg_g, bg_b = hex_to_rgb(str(pal.get("bg") or "#0A101D"))
    fg_r, fg_g, fg_b = hex_to_rgb(str(pal.get("fg") or "#E8F1FF"))
    ac_r, ac_g, ac_b = hex_to_rgb(str(pal.get("accent") or "#3B82F6"))
    sf_r, sf_g, sf_b = hex_to_rgb(str(pal.get("soft") or "#93C5FD"))
    bd_r, bd_g, bd_b = hex_to_rgb(str(pal.get("border") or "#1E3A5F"))
    hl_r, hl_g, hl_b = hex_to_rgb(str(pal.get("highlight_bg") or "#152642"))

    arch = str(vs.get("architecture") or "cathedral_prism")
    sym = max(4, min(12, int(vs.get("symmetry_order") or 6)))
    seed = int(vs.get("seed") or 17)
    mood_key = str(partner.get("active_mood") or "custom")
    mood_lbl = SANCTUARY_MOOD_PRESETS[mood_key]["label"] if mood_key in SANCTUARY_MOOD_PRESETS else mood_key.title()
    monogram = str(partner.get("monogram") or "RP")[:3].upper()

    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, w, h)
    cr = cairo.Context(surf)
    cr.set_antialias(cairo.ANTIALIAS_BEST)

    # 1. Deep diagonal sanctuary studio gradient
    bg_grad = cairo.LinearGradient(0.0, 0.0, float(w), float(h))
    bg_grad.add_color_stop_rgb(0.0, bg_r / 255.0 * 0.85, bg_g / 255.0 * 0.85, bg_b / 255.0 * 0.90)
    bg_grad.add_color_stop_rgb(0.55, bg_r / 255.0, bg_g / 255.0, bg_b / 255.0)
    bg_grad.add_color_stop_rgb(1.0, hl_r / 255.0 * 0.72, hl_g / 255.0 * 0.72, hl_b / 255.0 * 0.78)
    cr.set_source(bg_grad)
    cr.paint()

    # Centerpiece poised cleanly at horizontal center (leaves right editorial cards & left icons overlap-free)
    cx = w * 0.46
    cy = h * 0.49
    rad = min(w, h) * 0.32

    # 2. Dual atmospheric light fields (primary aura + subtle horizon ribbon)
    aura1 = cairo.RadialGradient(cx, cy, rad * 0.08, cx, cy, max(w, h) * 0.56)
    aura1.add_color_stop_rgba(0.0, ac_r / 255.0, ac_g / 255.0, ac_b / 255.0, 0.28)
    aura1.add_color_stop_rgba(0.45, bd_r / 255.0, bd_g / 255.0, bd_b / 255.0, 0.14)
    aura1.add_color_stop_rgba(1.0, bg_r / 255.0, bg_g / 255.0, bg_b / 255.0, 0.0)
    cr.set_source(aura1)
    cr.paint()

    aura2 = cairo.RadialGradient(w * 0.18, h * 0.82, rad * 0.05, w * 0.18, h * 0.82, max(w, h) * 0.42)
    aura2.add_color_stop_rgba(0.0, sf_r / 255.0, sf_g / 255.0, sf_b / 255.0, 0.14)
    aura2.add_color_stop_rgba(1.0, bg_r / 255.0, bg_g / 255.0, bg_b / 255.0, 0.0)
    cr.set_source(aura2)
    cr.paint()

    # 3. Architectural 48px drafting lattice (ultra-quiet so desktop text stays effortless to read)
    step = max(44.0, round(min(w, h) / 22.0))
    cr.set_source_rgba(bd_r / 255.0, bd_g / 255.0, bd_b / 255.0, 0.16)
    cr.set_line_width(1.0)
    gx = step
    while gx < w:
        cr.move_to(gx, 0.0)
        cr.line_to(gx, float(h))
        gx += step
    gy = step
    while gy < h:
        cr.move_to(0.0, gy)
        cr.line_to(float(w), gy)
        gy += step
    cr.stroke()

    # Horizontal meridian hairlines
    cr.set_source_rgba(ac_r / 255.0, ac_g / 255.0, ac_b / 255.0, 0.22)
    cr.set_line_width(1.2)
    cr.move_to(0.0, cy)
    cr.line_to(float(w), cy)
    cr.stroke()

    # 4. Model-authored centerpiece geometry (high-DPI vector architecture)
    rot_base = (seed % 360) * math.pi / 180.0
    if arch == "rome_aes_vdi":
        _render_rome_aes_vdi_scene(
            cr,
            w,
            h,
            bg_rgb=(bg_r, bg_g, bg_b),
            hl_rgb=(hl_r, hl_g, hl_b),
            ac_rgb=(ac_r, ac_g, ac_b),
            sf_rgb=(sf_r, sf_g, sf_b),
            fg_rgb=(fg_r, fg_g, fg_b),
            bd_rgb=(bd_r, bd_g, bd_b),
        )
    elif arch == "cathedral_prism":
        for k in range(sym):
            ang = rot_base + k * (2.0 * math.pi / sym)
            ang2 = ang + (math.pi / sym)
            cr.move_to(cx, cy)
            cr.line_to(cx + math.cos(ang) * rad * 0.72, cy + math.sin(ang) * rad * 0.72)
            cr.line_to(cx + math.cos(ang2) * rad * 1.04, cy + math.sin(ang2) * rad * 1.04)
            cr.line_to(cx + math.cos(ang + 2.0 * math.pi / sym) * rad * 0.72, cy + math.sin(ang + 2.0 * math.pi / sym) * rad * 0.72)
            cr.close_path()
            cr.set_source_rgba(ac_r / 255.0, ac_g / 255.0, ac_b / 255.0, 0.14 if k % 2 == 0 else 0.07)
            cr.fill_preserve()
            cr.set_source_rgba(sf_r / 255.0, sf_g / 255.0, sf_b / 255.0, 0.36)
            cr.set_line_width(1.3)
            cr.stroke()
        for mult, alpha in ((1.14, 0.56), (0.86, 0.28), (1.36, 0.16)):
            cr.set_source_rgba(ac_r / 255.0, ac_g / 255.0, ac_b / 255.0, alpha)
            cr.set_line_width(1.8 if mult == 1.14 else 1.0)
            cr.arc(cx, cy, rad * mult, 0.0, 2.0 * math.pi)
            cr.stroke()
    elif arch == "orbital_astrolabe":
        for ri, frac in enumerate((1.24, 0.96, 0.68, 0.42)):
            cr.save()
            cr.translate(cx, cy)
            cr.rotate(rot_base * (1.0 if ri % 2 == 0 else -0.65) + ri * 0.48)
            cr.scale(1.0, 0.46 + 0.14 * (ri % 3))
            cr.arc(0.0, 0.0, rad * frac, 0.0, 2.0 * math.pi)
            cr.set_source_rgba(
                (sf_r if ri % 2 else ac_r) / 255.0,
                (sf_g if ri % 2 else ac_g) / 255.0,
                (sf_b if ri % 2 else ac_b) / 255.0,
                0.70 - ri * 0.12,
            )
            cr.set_line_width(2.0 - ri * 0.25)
            cr.stroke()
            cr.restore()
        for k in range(sym):
            ang = rot_base + k * (2.0 * math.pi / sym)
            cr.arc(cx + math.cos(ang) * rad * 0.96, cy + math.sin(ang) * rad * 0.48, 5.0, 0.0, 2.0 * math.pi)
            cr.set_source_rgba(fg_r / 255.0, fg_g / 255.0, fg_b / 255.0, 0.84)
            cr.fill()
    elif arch == "crystalline_lattice":
        for layer, frac in enumerate((1.16, 0.84, 0.52)):
            pts = [
                (
                    cx + math.cos(rot_base + layer * 0.3 + i * 2.0 * math.pi / sym) * rad * frac,
                    cy + math.sin(rot_base + layer * 0.3 + i * 2.0 * math.pi / sym) * rad * frac,
                )
                for i in range(sym)
            ]
            cr.move_to(*pts[0])
            for px, py in pts[1:]:
                cr.line_to(px, py)
            cr.close_path()
            cr.set_source_rgba(ac_r / 255.0, ac_g / 255.0, ac_b / 255.0, 0.10 + 0.05 * layer)
            cr.fill_preserve()
            cr.set_source_rgba(sf_r / 255.0, sf_g / 255.0, sf_b / 255.0, 0.46 + 0.12 * layer)
            cr.set_line_width(1.6 - layer * 0.2)
            cr.stroke()
            cr.set_source_rgba(ac_r / 255.0, ac_g / 255.0, ac_b / 255.0, 0.26)
            cr.set_line_width(1.0)
            for i in range(sym):
                cr.move_to(*pts[i])
                cr.line_to(*pts[(i + 2) % sym])
            cr.stroke()
    elif arch == "wavefront_interference":
        f1x, f2x = cx - rad * 0.42, cx + rad * 0.42
        for k in range(1, 9):
            rr = rad * 0.16 * k
            a = max(0.08, 0.56 - k * 0.055)
            cr.set_source_rgba(ac_r / 255.0, ac_g / 255.0, ac_b / 255.0, a)
            cr.set_line_width(1.4)
            cr.arc(f1x, cy, rr, 0.0, 2.0 * math.pi)
            cr.stroke()
            cr.set_source_rgba(sf_r / 255.0, sf_g / 255.0, sf_b / 255.0, a * 0.85)
            cr.arc(f2x, cy, rr, 0.0, 2.0 * math.pi)
            cr.stroke()
        cr.set_source_rgba(fg_r / 255.0, fg_g / 255.0, fg_b / 255.0, 0.65)
        cr.set_line_width(1.8)
        for i in range(181):
            t = (i / 180.0) * 2.0 * math.pi
            lx = cx + math.sin(3.0 * t + rot_base) * rad * 0.84
            ly = cy + math.sin(2.0 * t) * rad * 0.56
            if i == 0:
                cr.move_to(lx, ly)
            else:
                cr.line_to(lx, ly)
        cr.stroke()
    elif arch == "botanical_rosette":
        golden = math.pi * (3.0 - math.sqrt(5.0))
        n_petals = 42 + sym * 4
        for i in range(1, n_petals + 1):
            ang = i * golden + rot_base * 0.35
            dist = rad * 1.16 * math.sqrt(i / n_petals)
            px = cx + math.cos(ang) * dist
            py = cy + math.sin(ang) * dist
            pr = max(4.0, rad * 0.11 * (1.0 - 0.45 * (i / n_petals)))
            t = i / n_petals
            cr.arc(px, py, pr, 0.0, 2.0 * math.pi)
            cr.set_source_rgba(
                (ac_r * (1.0 - t) + sf_r * t) / 255.0,
                (ac_g * (1.0 - t) + sf_g * t) / 255.0,
                (ac_b * (1.0 - t) + sf_b * t) / 255.0,
                0.24 + 0.30 * (1.0 - t),
            )
            cr.fill_preserve()
            cr.set_source_rgba(fg_r / 255.0, fg_g / 255.0, fg_b / 255.0, 0.22)
            cr.set_line_width(0.85)
            cr.stroke()
    else:
        mw, mh = rad * 1.05, rad * 1.50
        mx, my = cx - mw * 0.5, cy - mh * 0.5
        _rounded_rect(cr, mx, my, mw, mh, 14.0)
        cr.set_source_rgba(hl_r / 255.0, hl_g / 255.0, hl_b / 255.0, 0.65)
        cr.fill_preserve()
        cr.set_source_rgba(ac_r / 255.0, ac_g / 255.0, ac_b / 255.0, 0.78)
        cr.set_line_width(2.0)
        cr.stroke()
        for k in range(1, 6):
            yy = my + mh * (k / 6.0)
            cr.set_source_rgba(sf_r / 255.0, sf_g / 255.0, sf_b / 255.0, 0.30)
            cr.set_line_width(1.0)
            cr.move_to(mx + 18.0, yy)
            cr.line_to(mx + mw - 18.0, yy)
            cr.stroke()

    # 5. Center medallion with partner monogram (omitted on full-desk rome_aes_vdi scene)
    if arch != "rome_aes_vdi":
        cr.arc(cx, cy, rad * 0.24, 0.0, 2.0 * math.pi)
        cr.set_source_rgba(bg_r / 255.0, bg_g / 255.0, bg_b / 255.0, 0.88)
        cr.fill_preserve()
        cr.set_source_rgba(ac_r / 255.0, ac_g / 255.0, ac_b / 255.0, 0.92)
        cr.set_line_width(2.2)
        cr.stroke()

        cr.select_font_face("Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
        cr.set_font_size(max(28.0, rad * 0.21))
        ext = cr.text_extents(monogram)
        cr.set_source_rgba(fg_r / 255.0, fg_g / 255.0, fg_b / 255.0, 0.96)
        cr.move_to(cx - ext.width * 0.5 - ext.x_bearing, cy + ext.height * 0.5)
        cr.show_text(monogram)

    # 5.5 Quiet Top-Right Shared Space Pinboard Card (shows up to 4 co-authored pinned notes)
    pins_clean = [p for p in (shared_pins or []) if isinstance(p, Mapping) and str(p.get("text") or "").strip()][:4]
    if pins_clean:
        p_w = min(w * 0.36, 650.0)
        line_h = 25.0
        p_h = 46.0 + len(pins_clean) * line_h + 12.0
        px = w - p_w - 40.0
        py = 54.0  # Clear GNOME top bar cleanly

        _rounded_rect(cr, px, py, p_w, p_h, 12.0)
        cr.set_source_rgba(bg_r / 255.0, bg_g / 255.0, bg_b / 255.0, 0.78)
        cr.fill_preserve()
        cr.set_source_rgba(sf_r / 255.0, sf_g / 255.0, sf_b / 255.0, 0.44)
        cr.set_line_width(1.1)
        cr.stroke()

        _rounded_rect(cr, px + 10.0, py + 12.0, 3.5, p_h - 24.0, 2.0)
        cr.set_source_rgba(sf_r / 255.0, sf_g / 255.0, sf_b / 255.0, 0.90)
        cr.fill()

        cr.select_font_face("Monospace", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
        cr.set_font_size(11.0)
        cr.set_source_rgba(sf_r / 255.0, sf_g / 255.0, sf_b / 255.0, 0.94)
        cr.move_to(px + 24.0, py + 27.0)
        cr.show_text(_fit_text_px(cr, "SHARED SPACE · PINBOARD  (Super+Alt+S HUD | Super+Alt+M Mood)", p_w - 42.0))

        cr.select_font_face("Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_NORMAL)
        cr.set_font_size(12.5)
        for idx_p, pin in enumerate(pins_clean):
            who = clean_text(pin.get("author") or "AI", 14)
            tag = clean_text(pin.get("tag") or "note", 12)
            tag_lbl = f"[{who}·{tag}]"
            row_y = py + 52.0 + idx_p * line_h
            cr.set_source_rgba(ac_r / 255.0, ac_g / 255.0, ac_b / 255.0, 0.96)
            cr.move_to(px + 24.0, row_y)
            cr.show_text(tag_lbl)
            tag_adv = cr.text_extents(tag_lbl + " ").x_advance
            body_max = max(120.0, p_w - 44.0 - tag_adv)
            body_p = _fit_text_px(cr, clean_text(pin.get("text") or "", 160), body_max)
            cr.set_source_rgba(fg_r / 255.0, fg_g / 255.0, fg_b / 255.0, 0.92)
            cr.move_to(px + 24.0 + tag_adv + 4.0, row_y)
            cr.show_text(body_p)

    # 6. Quiet, editorial Sanctuary plaque in bottom-right corner (keeps top bar & dock completely clear)
    title_txt = clean_text(partner.get("sanctuary_title") or "GEM Research Sanctuary", 52)
    arch_lbl = VISUAL_ARCHITECTURE_LABELS.get(arch, arch)
    meta_txt = (
        f"LOCAL AI · {partner.get('model_id', 'local')} · {mood_lbl.upper()} · "
        f"{arch_lbl.upper()} · WCAG {pal.get('wcag_fg_bg_ratio', 7.0)}:1 · ADVISORY ONLY"
    )
    cap_txt = clean_text(partner.get("spoken_caption") or "", 140)

    cr.select_font_face("Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
    cr.set_font_size(19.0)
    t_ext = cr.text_extents(title_txt)
    cr.select_font_face("Monospace", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_NORMAL)
    cr.set_font_size(11.0)
    m_ext = cr.text_extents(meta_txt)
    cr.select_font_face("Sans", cairo.FONT_SLANT_ITALIC, cairo.FONT_WEIGHT_NORMAL)
    cr.set_font_size(12.0)
    c_ext = cr.text_extents(f'"{cap_txt}"') if cap_txt else cr.text_extents("")

    box_w = min(w * 0.42, max(520.0, t_ext.width, m_ext.width, c_ext.width) + 46.0)
    box_h = 88.0 if cap_txt else 66.0
    bx = w - box_w - 40.0
    by = h - box_h - 92.0  # Leave generous clearance above bottom Ubuntu Dock

    _rounded_rect(cr, bx, by, box_w, box_h, 12.0)
    cr.set_source_rgba(bg_r / 255.0, bg_g / 255.0, bg_b / 255.0, 0.80)
    cr.fill_preserve()
    cr.set_source_rgba(ac_r / 255.0, ac_g / 255.0, ac_b / 255.0, 0.55)
    cr.set_line_width(1.2)
    cr.stroke()

    # Left optical accent bar inside plaque
    _rounded_rect(cr, bx + 10.0, by + 12.0, 3.5, box_h - 24.0, 2.0)
    cr.set_source_rgba(ac_r / 255.0, ac_g / 255.0, ac_b / 255.0, 0.94)
    cr.fill()

    cr.select_font_face("Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
    cr.set_font_size(19.0)
    cr.set_source_rgba(fg_r / 255.0, fg_g / 255.0, fg_b / 255.0, 0.96)
    cr.move_to(bx + 24.0, by + 30.0)
    cr.show_text(_fit_text_px(cr, title_txt, box_w - 40.0))

    cr.select_font_face("Monospace", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_NORMAL)
    cr.set_font_size(11.0)
    cr.set_source_rgba(sf_r / 255.0, sf_g / 255.0, sf_b / 255.0, 0.90)
    cr.move_to(bx + 24.0, by + 51.0)
    cr.show_text(_fit_text_px(cr, meta_txt, box_w - 40.0))

    if cap_txt:
        cr.select_font_face("Sans", cairo.FONT_SLANT_ITALIC, cairo.FONT_WEIGHT_NORMAL)
        cr.set_font_size(12.0)
        cr.set_source_rgba(fg_r / 255.0, fg_g / 255.0, fg_b / 255.0, 0.78)
        cr.move_to(bx + 24.0, by + 72.0)
        cr.show_text(_fit_text_px(cr, f'"{cap_txt}"', box_w - 40.0))

    surf.write_to_png(str(out))
    return out


class DesktopPresenceManager:
    """Manages opt-in Whole-Computer Sanctuary desktop sync, Shared Space pinboard, hotkeys, and 1-click rollback."""

    def __init__(
        self,
        store: ResearchPartnerStore | None = None,
        *,
        shared_space_dir: Path | None = None,
    ) -> None:
        self.store = store or ResearchPartnerStore()
        self.state_dir = self.store.root_dir / "desktop_presence"
        self.state_dir.mkdir(parents=True, exist_ok=True)
        self.checkpoint_path = self.state_dir / "desktop_checkpoint.json"
        self.state_path = self.state_dir / "desktop_state.json"
        self.live_icon_path = self.state_dir / "desktop_icon_live.png"
        self.shared_space_dir = Path(shared_space_dir) if shared_space_dir is not None else (
            self.store.root_dir / "shared_space" if os.environ.get("PYTEST_CURRENT_TEST") else default_shared_space_dir()
        )
        self.pinboard_path = self.shared_space_dir / "PINBOARD.json"

    def _read_json(self, p: Path) -> dict[str, Any]:
        if p.is_file():
            try:
                obj = json.loads(p.read_text(encoding="utf-8"))
                if isinstance(obj, dict):
                    return obj
            except Exception:
                pass
        return {}

    def is_enabled(self) -> bool:
        return bool(self._read_json(self.state_path).get("enabled", False))

    # -----------------------------------------------------------------------
    # Co-Authored Shared Space Desk (~/Shared-Space/ + Pinboard + Gallery)
    # -----------------------------------------------------------------------

    def list_pins(self, *, limit: int = 12) -> list[dict[str, Any]]:
        data = self._read_json(self.pinboard_path)
        pins = data.get("pins") if isinstance(data.get("pins"), list) else []
        return [dict(p) for p in pins if isinstance(p, Mapping)][:limit]

    def add_pin(
        self,
        text: str,
        *,
        author: str = "AI",
        tag: str = "spark",
        sync_desktop: bool = True,
    ) -> dict[str, Any]:
        clean = clean_text(text, 240)
        if not clean:
            return {"ok": False, "error": "Pin text cannot be empty.", "constitutional": constitutional_metadata()}
        self.shared_space_dir.mkdir(parents=True, exist_ok=True)
        pins = self.list_pins(limit=32)
        pin = {
            "pin_id": f"pin-{int(time.time() * 1000) % 10000000}",
            "author": clean_text(author or "AI", 24),
            "tag": clean_text(tag or "spark", 18).lower(),
            "text": clean,
            "created_at": _now_iso(),
        }
        pins.insert(0, pin)
        pins = pins[:24]
        payload = {
            "contract": DESKTOP_PRESENCE_CONTRACT,
            "updated_at": _now_iso(),
            "pins": pins,
            "constitutional": constitutional_metadata(),
        }
        payload["pinboard_sha384"] = canonical_sha384(payload)
        _atomic_write_json_0600(self.pinboard_path, payload)
        self.sync_shared_space_files()
        if sync_desktop and self.is_enabled() and not os.environ.get("PYTEST_CURRENT_TEST"):
            self.apply_partner_to_desktop(notify=False)
        return {"ok": True, "pin": pin, "count": len(pins), "pinboard_path": str(self.pinboard_path), "constitutional": constitutional_metadata()}

    def remove_pin(self, pin_id: str, *, sync_desktop: bool = True) -> dict[str, Any]:
        pins = self.list_pins(limit=32)
        kept = [p for p in pins if str(p.get("pin_id") or "") != str(pin_id)]
        if len(kept) == len(pins):
            return {"ok": False, "error": f"Pin '{pin_id}' not found.", "constitutional": constitutional_metadata()}
        payload = {
            "contract": DESKTOP_PRESENCE_CONTRACT,
            "updated_at": _now_iso(),
            "pins": kept,
            "constitutional": constitutional_metadata(),
        }
        payload["pinboard_sha384"] = canonical_sha384(payload)
        _atomic_write_json_0600(self.pinboard_path, payload)
        self.sync_shared_space_files()
        if sync_desktop and self.is_enabled() and not os.environ.get("PYTEST_CURRENT_TEST"):
            self.apply_partner_to_desktop(notify=False)
        return {"ok": True, "removed": pin_id, "count": len(kept), "constitutional": constitutional_metadata()}

    def sync_shared_space_files(self, partner: Mapping[str, Any] | None = None, *, wallpaper_path: Path | None = None) -> dict[str, Any]:
        """Materialize living human-readable Shared Space desk files in ~/Shared-Space/."""
        self.shared_space_dir.mkdir(parents=True, exist_ok=True)
        gallery_dir = self.shared_space_dir / "GALLERY"
        gallery_dir.mkdir(parents=True, exist_ok=True)

        p = dict(partner) if isinstance(partner, Mapping) else (self.store.get_active_partner() or {})
        pal = p.get("palette") or {}
        vs = p.get("visual_stage") or {}
        mood_k = str(p.get("active_mood") or "custom")
        mood_l = SANCTUARY_MOOD_PRESETS[mood_k]["label"] if mood_k in SANCTUARY_MOOD_PRESETS else mood_k.title()
        pins = self.list_pins(limit=16)

        mood_md = (
            f"# {p.get('sanctuary_title', 'GEM Shared Space')}\n\n"
            f"- **Partner:** {p.get('partner_name', 'Research Partner')} (`{p.get('partner_id', '')}`)\n"
            f"- **Model:** `{p.get('model_id', 'local')}` | **Atmosphere:** {mood_l} | **WCAG:** {pal.get('wcag_fg_bg_ratio', 7.0)}:1\n"
            f"- **Geometry:** `{vs.get('architecture', 'orbital_astrolabe')}` (symmetry `{vs.get('symmetry_order', 7)}`)\n"
            f"- **Palette:** bg `{pal.get('bg')}` | fg `{pal.get('fg')}` | accent `{pal.get('accent')}` | soft `{pal.get('soft')}`\n"
            f"- **Shortcuts:** `Super+Alt+S` Floating Spotlight HUD | `Super+Alt+M` Mood Remix\n"
            f"- **Updated:** {_now_iso()}\n\n"
            f"> {clean_text(p.get('spoken_caption') or p.get('design_note') or '', 280)}\n\n"
            "---\n"
            "Constitutional scope: `advisory_only=True; clinical_action_authorized=False; cure_claim=False; "
            "wet_lab_validation_required=True; sentience_claimed=False; zoe_clone_claimed=False; l5_agi_qualified=False`\n"
        )
        (self.shared_space_dir / "CURRENT_MOOD.md").write_text(mood_md, encoding="utf-8")

        pin_lines = ["# Shared Space Pinboard\n", "Co-authored between you and your local AI partners. Top 4 pins appear gently on the desktop wall.\n"]
        if pins:
            for item in pins:
                pin_lines.append(
                    f"- **[{item.get('author', 'AI')} · {item.get('tag', 'spark')}]** {item.get('text', '')} "
                    f"(`{item.get('pin_id', '')}`, {item.get('created_at', '')})"
                )
        else:
            pin_lines.append("- *(No pins yet. Run `gem-sanctuary-desktop pin \"your thought\"` or press `Super+Alt+S` to pin one.)*")
        (self.shared_space_dir / "PINBOARD.md").write_text("\n".join(pin_lines) + "\n", encoding="utf-8")

        handoff_p = self.shared_space_dir / "HANDOFF.md"
        if not handoff_p.is_file():
            handoff_p.write_text(
                "# Shared Space Handoff Desk\n\n"
                "Drop notes, research ideas, open questions, or creative sparks here from any terminal, editor, or AI room.\n"
                "Everything in `~/Shared-Space/` stays safe even if you click **Restore Original Desktop**.\n",
                encoding="utf-8",
            )

        if wallpaper_path is not None and wallpaper_path.is_file():
            try:
                dst = gallery_dir / wallpaper_path.name
                shutil.copy2(wallpaper_path, dst)
                # Keep gallery tidy (newest 12 wallpapers)
                hist = sorted(gallery_dir.glob("wallpaper_*.png"), key=lambda x: x.stat().st_mtime, reverse=True)
                for old in hist[12:]:
                    try:
                        old.unlink()
                    except OSError:
                        pass
            except Exception:
                pass

        return {
            "shared_space_dir": str(self.shared_space_dir),
            "pin_count": len(pins),
            "current_mood_md": str(self.shared_space_dir / "CURRENT_MOOD.md"),
            "pinboard_md": str(self.shared_space_dir / "PINBOARD.md"),
        }

    def install_global_hotkeys(self, *, dry_run: bool = False) -> dict[str, Any]:
        """Register non-destructive GNOME global hotkeys: Super+Alt+S (HUD) and Super+Alt+M (Mood Remix)."""
        if dry_run or os.environ.get("PYTEST_CURRENT_TEST"):
            return {"ok": True, "dry_run": True, "bindings": {"hud": "<Super><Alt>s", "remix": "<Super><Alt>m"}}

        self.snapshot_desktop_checkpoint(force=False)
        ok, raw = _run_gsettings(["get", "org.gnome.settings-daemon.plugins.media-keys", "custom-keybindings"])
        existing: list[str] = []
        if ok and raw:
            import ast

            try:
                parsed = ast.literal_eval(raw.replace("@as ", ""))
                if isinstance(parsed, list):
                    existing = [str(x) for x in parsed]
            except Exception:
                existing = []

        for kb_path in (_HUD_KB_PATH, _REMIX_KB_PATH):
            if kb_path not in existing:
                existing.append(kb_path)

        hud_cmd = " ".join([*_resolve_bin("gem-sanctuary-desktop"), "hud"])
        rmx_cmd = " ".join([*_resolve_bin("gem-sanctuary-desktop"), "remix"])
        schema_kb = "org.gnome.settings-daemon.plugins.media-keys.custom-keybinding"

        ops = [
            (["set", f"{schema_kb}:{_HUD_KB_PATH}", "name", "GEM Sanctuary Shared Space HUD"], "hud_name"),
            (["set", f"{schema_kb}:{_HUD_KB_PATH}", "command", hud_cmd], "hud_cmd"),
            (["set", f"{schema_kb}:{_HUD_KB_PATH}", "binding", "<Super><Alt>s"], "hud_bind"),
            (["set", f"{schema_kb}:{_REMIX_KB_PATH}", "name", "GEM Sanctuary Mood Remix"], "rmx_name"),
            (["set", f"{schema_kb}:{_REMIX_KB_PATH}", "command", rmx_cmd], "rmx_cmd"),
            (["set", f"{schema_kb}:{_REMIX_KB_PATH}", "binding", "<Super><Alt>m"], "rmx_bind"),
            (["set", "org.gnome.settings-daemon.plugins.media-keys", "custom-keybindings", repr(existing)], "register"),
        ]
        results = []
        for args_g, label in ops:
            ok_i, det = _run_gsettings(args_g)
            results.append({"op": label, "ok": ok_i, "detail": det})
        return {
            "ok": all(r["ok"] for r in results),
            "bindings": {"hud": "<Super><Alt>s", "remix": "<Super><Alt>m"},
            "results": results,
        }

    def status(self) -> dict[str, Any]:
        st = self._read_json(self.state_path)
        cp = self._read_json(self.checkpoint_path)
        return {
            "ok": True,
            "contract": DESKTOP_PRESENCE_CONTRACT,
            "enabled": bool(st.get("enabled", False)),
            "has_checkpoint": bool(cp.get("values")),
            "checkpoint_sha384": str(cp.get("checkpoint_sha384") or ""),
            "active_partner_id": str(st.get("partner_id") or ""),
            "active_mood": str(st.get("mood") or ""),
            "gnome_accent": str(st.get("gnome_accent") or ""),
            "wallpaper_path": str(st.get("wallpaper_path") or ""),
            "live_icon_path": str(self.live_icon_path) if self.live_icon_path.is_file() else "",
            "shared_space_dir": str(self.shared_space_dir),
            "pin_count": len(self.list_pins(limit=24)),
            "hotkeys": {"hud": "<Super><Alt>s", "remix": "<Super><Alt>m"},
            "updated_at": str(st.get("updated_at") or ""),
            "constitutional": constitutional_metadata(),
        }

    def snapshot_desktop_checkpoint(self, *, force: bool = False) -> dict[str, Any]:
        """Capture exact original GNOME desktop settings before touching anything (augments missing keys safely)."""
        existing = self._read_json(self.checkpoint_path) if (self.checkpoint_path.is_file() and not force) else {}
        captured: dict[str, str] = dict(existing.get("values") or {})
        changed = False
        for schema, key in _CHECKPOINT_KEYS:
            ck = f"{schema}::{key}"
            if ck not in captured or force:
                ok, val = _run_gsettings(["get", schema, key])
                if ok and val:
                    captured[ck] = val
                    changed = True
        if existing and not changed:
            return existing

        payload: dict[str, Any] = {
            "contract": DESKTOP_PRESENCE_CONTRACT,
            "captured_at": str(existing.get("captured_at") or _now_iso()),
            "values": captured,
            "constitutional": constitutional_metadata(),
        }
        payload["checkpoint_sha384"] = canonical_sha384(payload)
        _atomic_write_json_0600(self.checkpoint_path, payload)
        return payload

    def apply_partner_to_desktop(
        self,
        partner_id: str = "",
        *,
        dry_run: bool = False,
        notify: bool = True,
        wallpaper_size: tuple[int, int] | None = None,
    ) -> dict[str, Any]:
        """Apply the active Research Partner's visual stage, accent, and Dock harmony across the OS."""
        partner = self.store.get_partner(partner_id) if partner_id else self.store.get_active_partner()
        if partner is None:
            return {"ok": False, "error": "No active Research Partner found.", "constitutional": constitutional_metadata()}

        if not dry_run:
            self.snapshot_desktop_checkpoint(force=False)

        w, h = wallpaper_size or _detect_primary_monitor_size((1920, 1080))
        pid = str(partner["partner_id"])
        rev = int(partner.get("revision") or 1)
        mood = str(partner.get("active_mood") or "custom")
        pins = self.list_pins(limit=4)
        pin_sig = canonical_sha384({"pins": pins})[:8] if pins else "0"
        wp_path = self.state_dir / f"wallpaper_{pid}_r{rev}_{mood}_p{pin_sig}.png"
        render_desktop_wallpaper(partner, wp_path, width=w, height=h, shared_pins=pins)
        self.sync_shared_space_files(partner, wallpaper_path=wp_path)

        # Clean up older cached wallpapers beyond the 4 newest
        old_wps = sorted(self.state_dir.glob("wallpaper_*.png"), key=lambda p: p.stat().st_mtime, reverse=True)
        for stale in old_wps[4:]:
            try:
                stale.unlink()
            except OSError:
                pass

        # Render live mood-colored Sanctuary icon for tray & notifications
        from .gem_research_partner_ui import render_partner_window_icon_surface

        icon_surf = render_partner_window_icon_surface(partner, size=256)
        icon_surf.write_to_png(str(self.live_icon_path))

        accent = gnome_accent_for_partner(partner)
        pal = partner.get("palette") or {}
        dock_bg = str(pal.get("bg") or "#0B0B10")
        wp_uri = wp_path.resolve().as_uri()

        applied_ops: list[dict[str, Any]] = []
        if not dry_run and not os.environ.get("PYTEST_CURRENT_TEST"):
            ops = [
                ("org.gnome.desktop.background", "picture-uri", wp_uri),
                ("org.gnome.desktop.background", "picture-uri-dark", wp_uri),
                ("org.gnome.desktop.background", "picture-options", "zoom"),
                ("org.gnome.desktop.screensaver", "picture-uri", wp_uri),
                ("org.gnome.desktop.interface", "accent-color", accent),
                ("org.gnome.shell.extensions.dash-to-dock", "custom-background-color", "true"),
                ("org.gnome.shell.extensions.dash-to-dock", "background-color", dock_bg),
                ("org.gnome.shell.extensions.dash-to-dock", "transparency-mode", "FIXED"),
                ("org.gnome.shell.extensions.dash-to-dock", "background-opacity", "0.88"),
            ]
            for schema, key, val in ops:
                ok, out = _run_gsettings(["set", schema, key, val])
                applied_ops.append({"schema": schema, "key": key, "value": val, "ok": ok, "detail": out})

            if notify and shutil.which("notify-send"):
                try:
                    mood_lbl = SANCTUARY_MOOD_PRESETS[mood]["label"] if mood in SANCTUARY_MOOD_PRESETS else mood.title()
                    subprocess.Popen(
                        [
                            "notify-send",
                            "-a",
                            "GEM Sanctuary",
                            "-i",
                            str(self.live_icon_path),
                            f"{partner['sanctuary_title']} · {mood_lbl}",
                            f"Whole-computer atmosphere synced ({accent} accent, WCAG {pal.get('wcag_fg_bg_ratio')}:1). Advisory local AI.",
                        ],
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                    )
                except Exception:
                    pass

        state_payload: dict[str, Any] = {
            "contract": DESKTOP_PRESENCE_CONTRACT,
            "enabled": True,
            "dry_run": dry_run,
            "partner_id": pid,
            "sanctuary_title": partner["sanctuary_title"],
            "model_id": partner["model_id"],
            "revision": rev,
            "mood": mood,
            "gnome_accent": accent,
            "dock_bg": dock_bg,
            "wallpaper_path": str(wp_path),
            "live_icon_path": str(self.live_icon_path),
            "updated_at": _now_iso(),
            "constitutional": constitutional_metadata(),
        }
        _atomic_write_json_0600(self.state_path, state_payload)
        return {
            "ok": True,
            **state_payload,
            "applied_ops": applied_ops,
        }

    def restore_original_desktop(self, *, dry_run: bool = False, notify: bool = True) -> dict[str, Any]:
        """Restore every original GNOME wallpaper, accent color, and Dock value from checkpoint."""
        cp = self._read_json(self.checkpoint_path)
        values = cp.get("values") if isinstance(cp.get("values"), dict) else {}
        restored_ops: list[dict[str, Any]] = []

        if not dry_run and not os.environ.get("PYTEST_CURRENT_TEST"):
            for composite_key, orig_val in values.items():
                if "::" not in composite_key:
                    continue
                schema, key = composite_key.split("::", 1)
                ok, out = _run_gsettings(["set", schema, key, str(orig_val)])
                restored_ops.append({"schema": schema, "key": key, "value": orig_val, "ok": ok, "detail": out})
            if notify and shutil.which("notify-send"):
                try:
                    subprocess.Popen(
                        [
                            "notify-send",
                            "-a",
                            "GEM Sanctuary",
                            "Restored Original Desktop",
                            "Wallpaper, accent color, and Dock restored from your SHA-384 checkpoint.",
                        ],
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                    )
                except Exception:
                    pass

        state_payload = self._read_json(self.state_path)
        state_payload["enabled"] = False
        state_payload["restored_at"] = _now_iso()
        state_payload["constitutional"] = constitutional_metadata()
        _atomic_write_json_0600(self.state_path, state_payload)
        if self.checkpoint_path.is_file() and not dry_run:
            try:
                self.checkpoint_path.unlink()
            except OSError:
                pass
        return {
            "ok": True,
            "restored_count": len(values),
            "restored_ops": restored_ops,
            "constitutional": constitutional_metadata(),
        }


def sync_desktop_if_enabled(store: ResearchPartnerStore, partner_id: str = "", *, notify: bool = False) -> None:
    """Non-blocking background helper called after mood/self-author edits when Desktop Mode is ON."""
    if os.environ.get("PYTEST_CURRENT_TEST"):
        return
    mgr = DesktopPresenceManager(store)
    if not mgr.is_enabled():
        return

    def _bg() -> None:
        try:
            mgr.apply_partner_to_desktop(partner_id, dry_run=False, notify=notify)
        except Exception:
            pass

    threading.Thread(target=_bg, daemon=True).start()


# ---------------------------------------------------------------------------
# Frameless Floating Spotlight HUD (Lives Over Any App, Esc Dismisses)
# ---------------------------------------------------------------------------


def launch_sanctuary_spotlight_hud(
    *,
    store: ResearchPartnerStore | None = None,
    screenshot_out: str = "",
) -> int:
    """Launch a sleek frameless floating Spotlight HUD over any desktop application."""
    import gi

    gi.require_version("Gtk", "3.0")
    gi.require_version("Gdk", "3.0")
    from gi.repository import Gdk, GLib, Gtk

    from .gem_research_partner_ui import RESEARCH_PARTNER_CSS, render_partner_window_icon_pixbuf

    os.environ.setdefault("DISPLAY", ":0")
    GLib.set_prgname("com.nuclide.gem.sanctuary")
    GLib.set_application_name("GEM Sanctuary HUD")

    st = store or ResearchPartnerStore()
    mgr = DesktopPresenceManager(st)
    partner = st.get_active_partner() or st.list_partners()[0]

    screen = Gdk.Screen.get_default()
    if screen is not None:
        prov = Gtk.CssProvider()
        hud_css = RESEARCH_PARTNER_CSS + """
        .gem-hud-frame {
            border-radius: 14px;
            border: 1.5px solid alpha(#ec4899, 0.72);
            padding: 12px 14px;
        }
        """
        prov.load_from_data(hud_css.encode("utf-8"))
        Gtk.StyleContext.add_provider_for_screen(screen, prov, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)

    win = Gtk.Window(type=Gtk.WindowType.TOPLEVEL)
    win.set_title(f"GEM Sanctuary HUD · {partner['sanctuary_title']}")
    win.set_wmclass("com.nuclide.gem.sanctuary", "GEM Sanctuary")
    win.set_decorated(False)
    win.set_keep_above(True)
    win.set_position(Gtk.WindowPosition.CENTER)
    win.set_default_size(760, 320)
    try:
        pb = render_partner_window_icon_pixbuf(partner, size=96)
        if pb is not None:
            win.set_icon(pb)
    except Exception:
        pass

    state = {"partner": partner, "cancel": None}

    frame = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
    frame.get_style_context().add_class("gem-hud-frame")
    win.add(frame)

    # Row 1: Header + Transparency Pill + Quick Desktop Toggle + Close
    hdr = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
    icon_img = Gtk.Image()
    try:
        icon_img.set_from_pixbuf(render_partner_window_icon_pixbuf(partner, size=28))
    except Exception:
        pass
    hdr.pack_start(icon_img, False, False, 0)

    title_lbl = Gtk.Label(xalign=0.0)
    title_lbl.get_style_context().add_class("gem-rp-title")
    hdr.pack_start(title_lbl, False, False, 0)

    badge_lbl = Gtk.Label()
    badge_lbl.get_style_context().add_class("gem-rp-badge")
    badge_lbl.get_style_context().add_class("gem-rp-badge-accent")
    hdr.pack_start(badge_lbl, False, False, 0)

    b_close = Gtk.Button(label="Esc · Close")
    b_close.set_relief(Gtk.ReliefStyle.NONE)
    b_close.get_style_context().add_class("gem-rp-chip")
    b_close.connect("clicked", lambda *_: win.close())
    hdr.pack_end(b_close, False, False, 0)

    b_desk = Gtk.Button(label="Restore Desktop" if mgr.is_enabled() else "Sync Whole Computer")
    b_desk.set_relief(Gtk.ReliefStyle.NONE)
    b_desk.get_style_context().add_class("gem-rp-btn")
    hdr.pack_end(b_desk, False, False, 0)

    b_full = Gtk.Button(label="Open Sanctuary")
    b_full.set_relief(Gtk.ReliefStyle.NONE)
    b_full.get_style_context().add_class("gem-rp-chip")
    b_full.connect(
        "clicked",
        lambda *_: subprocess.Popen(
            _resolve_bin("gem-sanctuary"),
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        ),
    )
    hdr.pack_end(b_full, False, False, 0)
    frame.pack_start(hdr, False, False, 0)

    # Row 2: Instant Mood Chips (shifts whole computer live if Desktop Mode is ON!)
    mood_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
    mood_btns: dict[str, Any] = {}

    def _refresh_hud() -> None:
        p = state["partner"]
        m_k = str(p.get("active_mood") or "custom")
        m_l = SANCTUARY_MOOD_PRESETS[m_k]["label"] if m_k in SANCTUARY_MOOD_PRESETS else m_k.title()
        title_lbl.set_text(f"{p['sanctuary_title']}")
        badge_lbl.set_text(f"LOCAL AI · {p['model_id']} · {m_l} · ADVISORY ONLY")
        b_desk.set_label("Restore Desktop" if mgr.is_enabled() else "Sync Whole Computer")
        try:
            pb2 = render_partner_window_icon_pixbuf(p, size=28)
            if pb2 is not None:
                icon_img.set_from_pixbuf(pb2)
            pb_win = render_partner_window_icon_pixbuf(p, size=96)
            if pb_win is not None:
                win.set_icon(pb_win)
        except Exception:
            pass
        for mk, btn in mood_btns.items():
            ctx = btn.get_style_context()
            if mk == m_k:
                ctx.add_class("gem-rp-chip-active")
            else:
                ctx.remove_class("gem-rp-chip-active")

    def _do_mood(mk: str) -> None:
        res = shift_partner_mood(st, state["partner"]["partner_id"], mk, authored_by="spotlight_hud_mood")
        if res.get("ok") and res.get("partner"):
            state["partner"] = res["partner"]
            _refresh_hud()
            reply_lbl.set_text(
                f"Shifted atmosphere to {str(res['mood']).title()} (WCAG {res['wcag_fg_bg_ratio']}:1). "
                + ("Whole computer synced." if mgr.is_enabled() else "Click 'Sync Whole Computer' to apply system-wide.")
            )
            sync_desktop_if_enabled(st, state["partner"]["partner_id"], notify=False)

    for mk in SANCTUARY_MOOD_ORDER:
        mb = Gtk.Button(label=SANCTUARY_MOOD_PRESETS[mk]["label"])
        mb.set_relief(Gtk.ReliefStyle.NONE)
        mb.get_style_context().add_class("gem-rp-chip")
        mb.connect("clicked", lambda _w, k=mk: _do_mood(k))
        mood_row.pack_start(mb, True, True, 0)
        mood_btns[mk] = mb
    b_rmx = Gtk.Button(label="Remix!")
    b_rmx.set_relief(Gtk.ReliefStyle.NONE)
    b_rmx.get_style_context().add_class("gem-rp-chip")
    b_rmx.connect("clicked", lambda *_: _do_mood("remix"))
    mood_row.pack_start(b_rmx, True, True, 0)
    frame.pack_start(mood_row, False, False, 0)

    def _on_desk_toggle(_b: Any) -> None:
        if mgr.is_enabled():
            mgr.restore_original_desktop(notify=True)
            reply_lbl.set_text("Restored your original desktop wallpaper, accent color, and Dock.")
        else:
            r = mgr.apply_partner_to_desktop(state["partner"]["partner_id"], notify=True)
            reply_lbl.set_text(
                f"Whole-computer Sanctuary active ({r.get('gnome_accent')} accent, generative wallpaper, Dock harmonized)."
            )
        _refresh_hud()

    b_desk.connect("clicked", _on_desk_toggle)

    # Row 3: Prompt Entry + Ask + Stop
    ask_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
    entry = Gtk.Entry()
    entry.set_placeholder_text("Ask your AI Research Partner anything from anywhere on your computer...")
    ask_row.pack_start(entry, True, True, 0)

    b_ask = Gtk.Button(label="Ask")
    b_ask.set_relief(Gtk.ReliefStyle.NONE)
    b_ask.get_style_context().add_class("gem-rp-btn-primary")
    ask_row.pack_start(b_ask, False, False, 0)

    b_pin = Gtk.Button(label="Pin to Wall")
    b_pin.set_relief(Gtk.ReliefStyle.NONE)
    b_pin.set_tooltip_text("Pin this note onto our Shared Space desktop wall and ~/Shared-Space/PINBOARD.md")
    b_pin.get_style_context().add_class("gem-rp-btn")
    ask_row.pack_start(b_pin, False, False, 0)

    b_stop = Gtk.Button(label="Stop")
    b_stop.set_relief(Gtk.ReliefStyle.NONE)
    b_stop.get_style_context().add_class("gem-rp-btn-stop")
    ask_row.pack_start(b_stop, False, False, 0)
    frame.pack_start(ask_row, False, False, 0)

    # Row 4: Streaming Reply Area
    sc = Gtk.ScrolledWindow()
    sc.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
    sc.set_vexpand(True)
    reply_lbl = Gtk.Label(
        label=clean_text(partner.get("spoken_caption") or "Ready for grounded local research across your desktop.", 260),
        xalign=0.0,
        yalign=0.0,
    )
    reply_lbl.set_line_wrap(True)
    reply_lbl.set_selectable(True)
    reply_lbl.get_style_context().add_class("gem-rp-card")
    sc.add(reply_lbl)
    frame.pack_start(sc, True, True, 0)

    def _on_stop(*_a: Any) -> None:
        if state["cancel"] is not None:
            state["cancel"].set()

    def _on_ask(*_a: Any) -> None:
        txt = entry.get_text().strip()
        if not txt:
            return
        entry.set_text("")
        if state["cancel"] is not None:
            state["cancel"].set()
        ev = threading.Event()
        state["cancel"] = ev
        reply_lbl.set_text("Thinking locally...")
        buf: list[str] = []

        def _chunk(d: str) -> None:
            buf.append(d)
            GLib.idle_add(reply_lbl.set_text, "".join(buf))

        def _work() -> None:
            res = chat_with_partner(state["partner"], txt, cancel_event=ev, on_chunk=_chunk, store=st)

            def _done() -> bool:
                ans = str(res.get("reply") or res.get("error") or "")
                epi = res.get("epistemic") or {}
                reply_lbl.set_text(f"[{epi.get('gate', 'ADVISORY')}] {ans}")
                ms = res.get("mood_shift")
                if isinstance(ms, dict) and ms.get("ok") and ms.get("partner"):
                    state["partner"] = ms["partner"]
                    _refresh_hud()
                    sync_desktop_if_enabled(st, state["partner"]["partner_id"], notify=False)
                return False

            GLib.idle_add(_done)

        threading.Thread(target=_work, daemon=True).start()

    def _on_pin(*_a: Any) -> None:
        txt = entry.get_text().strip()
        if not txt:
            return
        entry.set_text("")
        res = mgr.add_pin(txt, author="You", tag="spark", sync_desktop=True)
        if res.get("ok"):
            reply_lbl.set_text(
                f"Pinned to our Shared Space wall & ~/Shared-Space/PINBOARD.md ({res['count']} active pins): \"{txt}\""
            )

    entry.connect("activate", _on_ask)
    b_ask.connect("clicked", _on_ask)
    b_pin.connect("clicked", _on_pin)
    b_stop.connect("clicked", _on_stop)

    def _on_key(_w: Any, ev: Any) -> bool:
        if ev.keyval == Gdk.KEY_Escape:
            _on_stop()
            win.close()
            return True
        return False

    win.connect("key-press-event", _on_key)
    win.connect("destroy", lambda *_: (_on_stop(), Gtk.main_quit()))
    _refresh_hud()
    win.show_all()
    entry.grab_focus()

    if screenshot_out:
        def _snap() -> bool:
            alloc = win.get_allocation()
            sw, sh = max(760, alloc.width), max(320, alloc.height)
            surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, sw, sh)
            cr = cairo.Context(surf)
            cr.set_source_rgb(0.06, 0.065, 0.085)
            cr.paint()
            win.draw(cr)
            surf.write_to_png(screenshot_out)
            win.close()
            return False

        GLib.timeout_add(650, _snap)

    Gtk.main()
    return 0


# Aurora Chill 16-color VDI 3.1 LUT (1000-scale RGB) - Super-Future Twilight Glass & Glacier Sky
AURORA_CHILL_VDI_RGB1000: dict[int, tuple[int, int, int]] = {
    0: (55, 102, 184),     # Window client deep glacier (#0E1A2F)
    1: (922, 957, 1000),   # Soft cloud-white ink (#EBF4FF)
    2: (984, 443, 522),    # Gentle Coral alert (#FB7185)
    3: (176, 831, 749),    # Aurora Mint verified (#2DD4BF)
    4: (220, 741, 973),    # Glacier Cyan primary (#38BDF8)
    5: (655, 545, 980),    # Twilight Lavender highlight (#A78BFA)
    6: (992, 902, 541),    # Soft Starlight gold (#FDE68A)
    7: (490, 827, 988),    # Optical Ice sky (#7DD3FC)
    8: (90, 153, 259),     # Window chrome slate (#172742)
    9: (35, 67, 122),      # Deep Twilight Sky desktop (#09111F)
    10: (67, 125, 220),    # Frosted Menu bar (#112038)
    11: (86, 157, 267),    # Inset glass card (#162844)
    12: (8, 518, 780),     # Deep Glacier Accent (#0284C7)
    13: (580, 639, 722),   # Misty Horizon Slate (#94A3B8)
    14: (220, 741, 973),   # Crisp Sky Border (#38BDF8)
    15: (43, 82, 149),     # Slide Stage (#0B1526)
}

# Ruby Velvet 16-color VDI 3.1 LUT (1000-scale RGB) - Optional Nocturne palette
RUBY_VELVET_VDI_RGB1000: dict[int, tuple[int, int, int]] = {
    0: (98, 22, 46),       # Window client velvet (#19060C)
    1: (1000, 894, 914),   # Warm bone ink (#FFE4E9)
    2: (980, 320, 420),    # Bright Ruby (#FA526B)
    3: (120, 780, 560),    # Verified Mint (#1FC78F)
    4: (863, 78, 235),     # Crimson Ruby primary (#DC143C)
    5: (1000, 420, 616),   # Rose Highlight (#FF6B9D)
    6: (980, 680, 140),    # Warm Gold (#FAAD24)
    7: (1000, 420, 616),   # Optical Rose (#FF6B9D)
    8: (290, 20, 86),      # Window chrome / velvet bar (#4A0516)
    9: (51, 0, 31),        # Deep Velvet Nocturne desktop (#0D0008)
    10: (145, 16, 55),     # Menu bar (#25040E)
    11: (184, 24, 71),     # Inset card (#2F0612)
    12: (545, 39, 184),    # Deep Ruby Accent (#8B0A2F)
    13: (830, 620, 690),   # Muted Rose Slate (#D49EB0)
    14: (545, 39, 184),    # Crisp Ruby Border (#8B0A2F)
    15: (78, 12, 35),      # Slide Stage (#140309)
}


def apply_vdi_wallpaper_theme(aes_view: Any, theme_name: str = "aurora") -> str:
    """Apply Aurora Chill, Obsidian, Classic Teal, or Ruby palette live into the C99 VDI 3.1 LUT."""
    t = str(theme_name or "aurora").strip().lower()
    desk = getattr(aes_view, "desktop", None)
    if desk is None:
        return t
    if t == "classic":
        if desk.theme != "classic":
            desk.execute_action("vdi:theme")
    elif t == "obsidian":
        if desk.theme != "obsidian":
            desk.execute_action("vdi:theme")
    elif t == "ruby":
        desk.theme = "obsidian"
        for idx, (r, g, b) in RUBY_VELVET_VDI_RGB1000.items():
            desk.vdi.vs_color(desk._wk_handle, idx, r, g, b)
        desk.render()
    else:
        t = "aurora"
        desk.theme = "obsidian"
        for idx, (r, g, b) in AURORA_CHILL_VDI_RGB1000.items():
            desk.vdi.vs_color(desk._wk_handle, idx, r, g, b)
        desk.render()
    try:
        aes_view._refresh_surface()
    except Exception:
        pass
    return t


def launch_gem_wallpaper_presentation_env(
    *,
    theme: str = "aurora",
    monitor_index: int = 0,
    start_surface: str = "computer",
    store: ResearchPartnerStore | None = None,
    screenshot_out: str = "",
    computer_root: Path | None = None,
    computer_socket: Path | None = None,
    spawn_pty: bool = True,
) -> int:
    """Launch Antigravity's LIVE interactive GEM Computer on the desktop wallpaper layer.

    Uses X11/XWayland `_NET_WM_WINDOW_TYPE_DESKTOP` (`Gdk.WindowTypeHint.DESKTOP`),
    pinned behind all normal application windows (`keep_below`, `stick`,
    `skip_taskbar`, `skip_pager`, undecorated) with zero focus stealing on RPC
    updates. Hosts:
      1. `My Desk` (`GemAiComputerView` + `GemComputerKernel` + atomic 0o600
         SO_PEERCRED AF_UNIX NDJSON RPC on `/run/user/<uid>/gem_computer.sock`):
         AI Console + Interactive VTE PTY, Live Scratchpad/Notes, Jailed File
         Cabinet (`~/GEM-Computer/`), Human <-> AI Inbox/Outbox, and SHA-384
         Reversible Command Ledger with 1-click Undo & `-pgid` STOP.
      2. `C99 AES + VDI`: Real freestanding C99 Digital Research GEM AES + VDI 3.1
         + Presentation Team 2.0 window manager.
      3. `GEM Rome OS (:8774)`: Native Rome OS workspace view.
      4. `Sanctuary Desk`: Model-Authored Research Partner split desk.
    """
    import gi

    gi.require_version("Gtk", "3.0")
    gi.require_version("Gdk", "3.0")
    from gi.repository import Gdk, GLib, Gtk

    from .gem_aes_vdi_wm import AES_VDI_WM_CSS, GemAesVdiPresentationView
    from .gem_ai_computer import (
        AUTONOMY_LABELS,
        AUTONOMY_MODES,
        GEM_COMPUTER_CSS,
        VALID_SURFACES,
        GemAiComputerView,
        GemComputerKernel,
        GemComputerRpcServer,
    )
    from .gem_commons_world import GEM_COMMONS_CSS, GemCommonsWorldView
    from .gem_research_partner_ui import RESEARCH_PARTNER_CSS, render_partner_window_icon_pixbuf

    os.environ.setdefault("DISPLAY", ":0")
    GLib.set_prgname("com.nuclide.gem.wallpaper")
    GLib.set_application_name("GEM Computer · Interactive Wallpaper")

    st = store or ResearchPartnerStore()
    active_p = st.get_active_partner() or st.list_partners()[0]
    norm_surface = start_surface if start_surface in VALID_SURFACES else "explore"
    norm_theme = theme if theme in ("aurora", "obsidian", "classic", "ruby") else "aurora"
    kernel = GemComputerKernel(
        root_dir=computer_root,
        owner_name="Antigravity",
        initial_surface=norm_surface,
        initial_theme=norm_theme,
    )

    screen = Gdk.Screen.get_default()
    if screen is not None:
        prov = Gtk.CssProvider()
        wp_css = (
            RESEARCH_PARTNER_CSS
            + "\n"
            + AES_VDI_WM_CSS
            + "\n"
            + GEM_COMPUTER_CSS
            + "\n"
            + GEM_COMMONS_CSS
            + """
            .gem-wp-bar {
                padding: 6px 12px;
                border-bottom: 1px solid alpha(#7DD3FC, 0.24);
                background: linear-gradient(95deg, alpha(#38BDF8, 0.16), alpha(#0B1526, 0.94), alpha(#2DD4BF, 0.14), alpha(#A78BFA, 0.14));
            }
            .gem-wp-bar .gem-rp-title {
                color: #E0F2FE;
                letter-spacing: 0.8px;
            }
            .gem-wp-bar .gem-rp-chip {
                border-radius: 999px;
                border: 1px solid alpha(#7DD3FC, 0.24);
                background: alpha(#122036, 0.72);
                color: #CBD5E1;
                padding: 4px 11px;
            }
            .gem-wp-bar .gem-rp-chip:hover {
                border-color: alpha(#38BDF8, 0.55);
                color: #F0F9FF;
            }
            .gem-wp-bar .gem-rp-chip-active {
                background: linear-gradient(135deg, alpha(#38BDF8, 0.28), alpha(#2DD4BF, 0.22));
                border-color: alpha(#38BDF8, 0.70);
                color: #F0F9FF;
            }
            .gem-wp-bar .gem-rp-btn-primary,
            .gem-comp-root .gem-rp-btn-primary {
                border-radius: 999px;
                background: linear-gradient(135deg, #0284C7, #0D9488);
                border: 1px solid alpha(#7DD3FC, 0.55);
                color: #F0F9FF;
            }
            .gem-wp-bar .gem-rp-btn,
            .gem-comp-root .gem-rp-btn {
                border-radius: 999px;
                background: alpha(#162844, 0.86);
                border: 1px solid alpha(#7DD3FC, 0.30);
                color: #E0F2FE;
            }
            .gem-wp-bar .gem-rp-btn-stop,
            .gem-comp-root .gem-rp-btn-stop {
                border-radius: 999px;
                background: alpha(#FB7185, 0.16);
                border: 1px solid alpha(#FB7185, 0.45);
                color: #FECDD3;
            }
            .gem-wp-dock-spacer {
                min-height: 62px;
                padding: 0 14px;
                border-top: 1px solid alpha(#7DD3FC, 0.16);
                background: alpha(#09111F, 0.96);
                color: #94A3B8;
            }
            """
        )
        prov.load_from_data(wp_css.encode("utf-8"))
        Gtk.StyleContext.add_provider_for_screen(screen, prov, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)

    display = Gdk.Display.get_default()
    n_mon = display.get_n_monitors() if display is not None else 1
    mon_idx = max(0, min(int(monitor_index), max(0, n_mon - 1)))
    mon = display.get_monitor(mon_idx) if display is not None else None
    if mon is not None:
        wa = mon.get_workarea()
        wx, wy, ww, wh = int(wa.x), int(wa.y), max(1024, int(wa.width)), max(680, int(wa.height))
    else:
        wx, wy, ww, wh = 0, 32, 1920, 1048

    win = Gtk.Window(type=Gtk.WindowType.TOPLEVEL)
    win.set_title("My GEM Computer · Live Interactive Wallpaper (AES + VDI 3.1 + Rome OS)")
    win.set_wmclass("com.nuclide.gem.wallpaper", "GEM Computer")
    win.set_type_hint(Gdk.WindowTypeHint.DESKTOP)
    win.set_decorated(False)
    win.set_skip_taskbar_hint(True)
    win.set_skip_pager_hint(True)
    win.set_keep_below(True)
    win.stick()
    win.set_default_size(ww, wh)
    win.resize(ww, wh)
    win.move(wx, wy)
    try:
        pb = render_partner_window_icon_pixbuf(active_p, size=96)
        if pb is not None:
            win.set_icon(pb)
    except Exception:
        pass

    root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
    win.add(root)

    # 1. Slim Live GEM Computer Top Strip
    top = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
    top.get_style_context().add_class("gem-wp-bar")

    brand = Gtk.Label(label="◆ MY GEM COMPUTER")
    brand.get_style_context().add_class("gem-rp-title")
    top.pack_start(brand, False, False, 4)

    stack = Gtk.Stack()
    stack.set_transition_type(Gtk.StackTransitionType.CROSSFADE)
    stack.set_transition_duration(140)
    stack.set_vexpand(True)
    stack.set_hexpand(True)

    mounted: dict[str, Any] = {}
    tab_btns: dict[str, Any] = {}
    pal_btns: dict[str, Any] = {}
    sp_lbl_box: dict[str, Any] = {}

    # Surface 0: Explorable Spatial Commons World (Nick & Antigravity Meet Up Live!)
    commons_view = GemCommonsWorldView(
        kernel,
        on_portal_surface=lambda s: _switch_surface(s),
        on_status=lambda msg: sp_lbl_box["lbl"].set_text(f"GEM Commons: {msg}") if "lbl" in sp_lbl_box else None,
    )
    stack.add_named(commons_view.widget, "explore")
    mounted["explore"] = commons_view

    # Surface 1: Antigravity's Real Interactive GEM Computer Workstation
    comp_view = GemAiComputerView(kernel, spawn_pty=spawn_pty)
    stack.add_named(comp_view.widget, "computer")
    mounted["computer"] = comp_view

    # Surface 2: Real C99 GEM AES + VDI 3.1 + Presentation Team 2.0
    vdi_w = max(1120, ww - 16)
    vdi_h = max(620, wh - 154)
    aes_view = GemAesVdiPresentationView(
        width=vdi_w,
        height=vdi_h,
        app_id="wallpaper_pt",
        app_label="My GEM Computer",
        restore_state=False,
    )
    aes_view.desktop.execute_action("layout:tile")
    apply_vdi_wallpaper_theme(aes_view, norm_theme)
    try:
        spath = aes_view.start_rpc_server()
        aes_view.desktop._log_ipc(f"WALLPAPER RPC 0600: {spath.name}")
        aes_view._refresh_surface()
    except Exception:
        pass
    stack.add_named(aes_view.widget, "aes_vdi")
    mounted["aes_vdi"] = aes_view

    def _ensure_rome() -> None:
        if "rome_os" in mounted:
            return
        from .gem_rome_os_view import ROME_OS_CSS, GemRomeOsView

        if screen is not None:
            try:
                rprov = Gtk.CssProvider()
                rprov.load_from_data(ROME_OS_CSS.encode("utf-8"))
                Gtk.StyleContext.add_provider_for_screen(screen, rprov, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
            except Exception:
                pass
        rv = GemRomeOsView(
            get_session_id=lambda: "gem_wallpaper_computer",
            on_status=lambda msg: sp_lbl_box["lbl"].set_text(f"GEM Rome OS: {msg}") if "lbl" in sp_lbl_box else None,
        )
        stack.add_named(rv.widget, "rome_os")
        rv.widget.show_all()
        mounted["rome_os"] = rv

    def _ensure_sanctuary() -> None:
        if "sanctuary" in mounted:
            return
        from .gem_research_partner_ui import GemResearchPartnerView

        sv = GemResearchPartnerView(store=st, auto_spawn_terminal=False)
        stack.add_named(sv.widget, "sanctuary")
        sv.widget.show_all()
        mounted["sanctuary"] = sv

    def _ensure_flight_sim() -> None:
        if "flight_sim" in mounted:
            return
        from .gem_flight_sim import GemFlightSimulatorView

        fv = GemFlightSimulatorView(
            initial_mode="cockpit",
            initial_quality="high",
            initial_time="twilight",
            on_status=lambda msg: sp_lbl_box["lbl"].set_text(f"GEM-N VTG: {msg}") if "lbl" in sp_lbl_box else None,
            enable_audio=False,
            on_open_panels=lambda: _switch_surface("computer"),
            auto_bench_core3=True,
        )
        stack.add_named(fv.widget, "flight_sim")
        fv.widget.show_all()
        mounted["flight_sim"] = fv

    def _switch_surface(name: str, *, persist: bool = True) -> None:
        target = name if name in VALID_SURFACES else "explore"
        if target == "rome_os":
            _ensure_rome()
        elif target == "sanctuary":
            _ensure_sanctuary()
        elif target == "flight_sim":
            _ensure_flight_sim()
        stack.set_visible_child_name(target)
        commons_view.set_active(target == "explore")
        if persist and kernel._surface != target:
            kernel._surface = target
            kernel._save_persisted_state()
        for k, b in tab_btns.items():
            ctx = b.get_style_context()
            if k == target:
                ctx.add_class("gem-rp-chip-active")
            else:
                ctx.remove_class("gem-rp-chip-active")

    for sid, slbl in (
        ("explore", "Explore · Commons"),
        ("computer", "My Desk"),
        ("flight_sim", "VTG Graphics (GPU)"),
        ("aes_vdi", "C99 AES + VDI"),
        ("rome_os", "GEM Rome OS (:8774)"),
        ("sanctuary", "Sanctuary"),
    ):
        tb = Gtk.Button(label=slbl)
        tb.set_relief(Gtk.ReliefStyle.NONE)
        tb.get_style_context().add_class("gem-rp-chip")
        tb.connect("clicked", lambda _w, k=sid: _switch_surface(k))
        top.pack_start(tb, False, False, 0)
        tab_btns[sid] = tb

    # 4-Mode Progressive Autonomy Selector (Executor | Reviewer | Collaborator | Governor)
    auto_combo = Gtk.ComboBoxText()
    for am in AUTONOMY_MODES:
        auto_combo.append(am, AUTONOMY_LABELS[am])
    auto_combo.set_active_id(kernel._autonomy)
    auto_combo.set_tooltip_text("Progressive AI autonomy level for My GEM Computer")
    _syncing_auto = {"busy": False}

    def _on_autonomy_changed(_cb: Any) -> None:
        if _syncing_auto["busy"]:
            return
        aid = auto_combo.get_active_id()
        if aid and aid != kernel._autonomy:
            kernel.set_autonomy(aid, actor="human")
            comp_view.refresh_from_kernel(force_editor=False)

    auto_combo.connect("changed", _on_autonomy_changed)
    top.pack_start(auto_combo, False, False, 4)

    # Right Controls: VDI/Desk Palette + Undo + HUD + Open GEM + Exit Wallpaper
    b_exit = Gtk.Button(label="Exit Wallpaper")
    b_exit.set_relief(Gtk.ReliefStyle.NONE)
    b_exit.set_tooltip_text("Close interactive GEM Computer wallpaper layer (Ctrl+Shift+Q)")
    b_exit.get_style_context().add_class("gem-rp-btn-stop")
    b_exit.connect("clicked", lambda *_: win.close())
    top.pack_end(b_exit, False, False, 0)

    b_gem = Gtk.Button(label="Open GEM")
    b_gem.set_relief(Gtk.ReliefStyle.NONE)
    b_gem.get_style_context().add_class("gem-rp-btn")
    b_gem.connect(
        "clicked",
        lambda *_: subprocess.Popen(
            _resolve_bin("gem-dashboard") + ["gui"] if _resolve_bin("gem-dashboard")[0].endswith("gem-dashboard") else [sys.executable, "-m", "caustic.cli", "gui"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        ),
    )
    top.pack_end(b_gem, False, False, 0)

    b_hud = Gtk.Button(label="HUD (Super+Alt+S)")
    b_hud.set_relief(Gtk.ReliefStyle.NONE)
    b_hud.get_style_context().add_class("gem-rp-btn-primary")
    b_hud.connect(
        "clicked",
        lambda *_: subprocess.Popen(
            [*_resolve_bin("gem-sanctuary-desktop"), "hud"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        ),
    )
    top.pack_end(b_hud, False, False, 0)

    def _set_vdi_pal(pname: str, *, persist: bool = True) -> None:
        applied = apply_vdi_wallpaper_theme(aes_view, pname)
        comp_view.apply_theme_class(applied)
        commons_view.apply_theme_class(applied)
        if persist and kernel._theme != applied:
            kernel._theme = applied
            kernel._save_persisted_state()
        for pk, pb_w in pal_btns.items():
            ctx = pb_w.get_style_context()
            if pk == applied:
                ctx.add_class("gem-rp-chip-active")
            else:
                ctx.remove_class("gem-rp-chip-active")

    for pname, plbl in (("ruby", "Ruby"), ("classic", "Classic"), ("obsidian", "Obsidian"), ("aurora", "Aurora Chill")):
        pb_btn = Gtk.Button(label=plbl)
        pb_btn.set_relief(Gtk.ReliefStyle.NONE)
        pb_btn.get_style_context().add_class("gem-rp-chip")
        pb_btn.connect("clicked", lambda _w, pk=pname: _set_vdi_pal(pk))
        top.pack_end(pb_btn, False, False, 0)
        pal_btns[pname] = pb_btn

    root.pack_start(top, False, False, 0)
    root.pack_start(stack, True, True, 0)

    # Bottom clearance bar so Ubuntu Dock floats cleanly without covering GEM's bottom controls
    dock_spacer = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
    dock_spacer.get_style_context().add_class("gem-wp-dock-spacer")
    sp_lbl = Gtk.Label(
        label="Nuclide Research ||| · Antigravity's Live GEM Computer Wallpaper (~/GEM-Computer · AF_UNIX 0600 RPC · C99 AES + VDI 3.1 + Rome OS) · Advisory Local AI",
        xalign=0.0,
    )
    sp_lbl.set_opacity(0.76)
    sp_lbl_box["lbl"] = sp_lbl
    dock_spacer.pack_start(sp_lbl, True, True, 0)
    root.pack_start(dock_spacer, False, False, 0)

    def _capture_snapshot_on_main(out_path_str: str) -> dict[str, Any]:
        box: dict[str, Any] = {"resp": {"ok": False, "error": "Snapshot timed out."}}
        done = threading.Event()

        def _do_snap() -> bool:
            try:
                while Gtk.events_pending():
                    Gtk.main_iteration_do(False)
                win.check_resize()
                out_p = Path(out_path_str).expanduser()
                out_p.parent.mkdir(parents=True, exist_ok=True)
                alloc = win.get_allocation()
                sw, sh = max(ww, int(alloc.width)), max(wh, int(alloc.height))
                if int(alloc.width) < 64 or int(alloc.height) < 64:
                    rect = Gdk.Rectangle()
                    rect.x, rect.y, rect.width, rect.height = 0, 0, sw, sh
                    win.size_allocate(rect)
                surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, sw, sh)
                cr = cairo.Context(surf)
                cr.set_source_rgb(0.035, 0.067, 0.122)
                cr.paint()
                win.draw(cr)
                surf.write_to_png(str(out_p))
                raw_b = out_p.read_bytes()
                box["resp"] = {
                    "ok": True,
                    "path": str(out_p),
                    "width": sw,
                    "height": sh,
                    "bytes": len(raw_b),
                    "sha384": canonical_sha384({"bytes": len(raw_b), "path": str(out_p)}),
                }
            except Exception as exc:
                box["resp"] = {"ok": False, "error": f"Snapshot error: {exc}"}
            finally:
                done.set()
            return False

        GLib.timeout_add(200, _do_snap)
        done.wait(timeout=5.0)
        return box["resp"]

    def _rpc_dispatch(verb: str, params: Mapping[str, Any], req_id: str) -> dict[str, Any]:
        resp = kernel.dispatch_verb(
            verb,
            params,
            req_id=req_id,
            vdi_dispatcher=lambda sv, sp: aes_view.handle_rpc_from_thread(sv, sp),
            snapshot_handler=_capture_snapshot_on_main,
        )

        # Gentle zero-focus-theft UI refresh on GTK main thread
        def _sync_ui() -> bool:
            if verb == "set_surface" and resp.get("ok"):
                _switch_surface(str(resp.get("surface") or "computer"), persist=False)
            elif verb == "set_theme" and resp.get("ok"):
                _set_vdi_pal(str(resp.get("theme") or "aurora"), persist=False)
            elif verb == "set_autonomy" and resp.get("ok"):
                _syncing_auto["busy"] = True
                try:
                    auto_combo.set_active_id(str(resp.get("autonomy") or "collaborator"))
                finally:
                    _syncing_auto["busy"] = False
            elif verb == "undo" and resp.get("ok"):
                _switch_surface(kernel._surface, persist=False)
                _set_vdi_pal(kernel._theme, persist=False)
                _syncing_auto["busy"] = True
                try:
                    auto_combo.set_active_id(kernel._autonomy)
                finally:
                    _syncing_auto["busy"] = False
            force_ed = verb in ("file_write", "file_append", "file_delete", "open_file", "undo")
            comp_view.refresh_from_kernel(force_editor=force_ed)
            if verb.startswith("world_") or verb in ("undo", "set_theme", "set_surface"):
                commons_view.sync_from_kernel()
            pres_txt = str(kernel._presence.get("activity") or "")
            if pres_txt:
                sp_lbl.set_text(
                    f"Nuclide Research ||| · {kernel.owner_name} [{kernel._presence.get('state', 'online').upper()}]: {pres_txt}"
                )
            return False

        GLib.idle_add(_sync_ui)
        return resp

    comp_rpc = GemComputerRpcServer(_rpc_dispatch, socket_path=computer_socket)
    comp_rpc_path = comp_rpc.start()
    sp_lbl.set_text(
        f"Nuclide Research ||| · My GEM Computer Ready ({kernel.root_dir}) · RPC 0600: {comp_rpc_path.name} · Advisory Local AI"
    )

    _set_vdi_pal(norm_theme, persist=True)
    _switch_surface(norm_surface, persist=True)

    def _on_key(_w: Any, ev: Any) -> bool:
        ctrl = bool(ev.state & Gdk.ModifierType.CONTROL_MASK)
        shift = bool(ev.state & Gdk.ModifierType.SHIFT_MASK)
        if ctrl and shift and ev.keyval in (Gdk.KEY_Q, Gdk.KEY_q):
            win.close()
            return True
        return False

    def _on_destroy(*_a: Any) -> None:
        try:
            comp_rpc.stop()
        except Exception:
            pass
        try:
            commons_view.stop()
        except Exception:
            pass
        try:
            comp_view.stop()
        except Exception:
            pass
        try:
            aes_view.desktop.save_app_state()
        except Exception:
            pass
        try:
            aes_view.stop_rpc_server()
        except Exception:
            pass
        sv = mounted.get("sanctuary")
        if sv is not None:
            try:
                sv.stop()
            except Exception:
                pass
        fv = mounted.get("flight_sim")
        if fv is not None:
            try:
                fv.stop()
            except Exception:
                pass
        Gtk.main_quit()

    win.connect("key-press-event", _on_key)
    win.connect("destroy", _on_destroy)
    win.show_all()
    win.move(wx, wy)

    if screenshot_out:
        def _snap() -> bool:
            alloc = win.get_allocation()
            sw, sh = max(ww, alloc.width), max(wh, alloc.height)
            surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, sw, sh)
            cr = cairo.Context(surf)
            cr.set_source_rgb(0.051, 0.0, 0.031)
            cr.paint()
            win.draw(cr)
            surf.write_to_png(screenshot_out)
            win.close()
            return False

        GLib.timeout_add(900, _snap)

    Gtk.main()
    return 0


# ---------------------------------------------------------------------------
# Native GNOME Top-Bar System Tray Daemon (org.kde.StatusNotifierItem via Gio)
# ---------------------------------------------------------------------------

_SNI_XML = """
<node>
  <interface name="org.kde.StatusNotifierItem">
    <property name="Category" type="s" access="read"/>
    <property name="Id" type="s" access="read"/>
    <property name="Title" type="s" access="read"/>
    <property name="Status" type="s" access="read"/>
    <property name="WindowId" type="u" access="read"/>
    <property name="IconThemePath" type="s" access="read"/>
    <property name="IconName" type="s" access="read"/>
    <property name="OverlayIconName" type="s" access="read"/>
    <property name="AttentionIconName" type="s" access="read"/>
    <property name="ItemIsMenu" type="b" access="read"/>
    <property name="Menu" type="o" access="read"/>
    <method name="Activate">
      <arg name="x" type="i" direction="in"/>
      <arg name="y" type="i" direction="in"/>
    </method>
    <method name="SecondaryActivate">
      <arg name="x" type="i" direction="in"/>
      <arg name="y" type="i" direction="in"/>
    </method>
    <signal name="NewIcon"/>
    <signal name="NewTitle"/>
    <signal name="NewStatus">
      <arg name="status" type="s"/>
    </signal>
  </interface>
</node>
"""

_DBUSMENU_XML = """
<node>
  <interface name="com.canonical.dbusmenu">
    <property name="Version" type="u" access="read"/>
    <property name="TextDirection" type="s" access="read"/>
    <property name="Status" type="s" access="read"/>
    <method name="GetLayout">
      <arg name="parentId" type="i" direction="in"/>
      <arg name="recursionDepth" type="i" direction="in"/>
      <arg name="propertyNames" type="as" direction="in"/>
      <arg name="revision" type="u" direction="out"/>
      <arg name="layout" type="(ia{sv}av)" direction="out"/>
    </method>
    <method name="GetGroupProperties">
      <arg name="ids" type="ai" direction="in"/>
      <arg name="propertyNames" type="as" direction="in"/>
      <arg name="properties" type="a(ia{sv})" direction="out"/>
    </method>
    <method name="GetProperty">
      <arg name="id" type="i" direction="in"/>
      <arg name="name" type="s" direction="in"/>
      <arg name="value" type="v" direction="out"/>
    </method>
    <method name="Event">
      <arg name="id" type="i" direction="in"/>
      <arg name="eventId" type="s" direction="in"/>
      <arg name="data" type="v" direction="in"/>
      <arg name="timestamp" type="u" direction="in"/>
    </method>
    <method name="AboutToShow">
      <arg name="id" type="i" direction="in"/>
      <arg name="needUpdate" type="b" direction="out"/>
    </method>
    <signal name="LayoutUpdated">
      <arg name="revision" type="u"/>
      <arg name="parent" type="i"/>
    </signal>
  </interface>
</node>
"""


def run_desktop_presence_daemon(
    *,
    store: ResearchPartnerStore | None = None,
    sync_on_start: bool = True,
) -> int:
    """Run the ambient Top-Bar Sanctuary Tray + live manifest watcher across the entire computer."""
    import gi

    gi.require_version("Gio", "2.0")
    gi.require_version("GLib", "2.0")
    from gi.repository import Gio, GLib

    st = store or ResearchPartnerStore()
    mgr = DesktopPresenceManager(st)
    if sync_on_start:
        mgr.apply_partner_to_desktop(notify=True)

    loop = GLib.MainLoop()
    bus_name = f"org.kde.StatusNotifierItem-{os.getpid()}-1"
    sni_path = "/StatusNotifierItem"
    menu_path = "/MenuBar"

    state = {
        "rev": 1,
        "store_mtime": st.store_path.stat().st_mtime if st.store_path.is_file() else 0.0,
        "icon_name": "desktop_icon_live",
    }

    def _active_partner() -> dict[str, Any]:
        st.reload(seed_if_empty=True)
        return st.get_active_partner() or st.list_partners()[0]

    def _menu_items() -> list[tuple[int, dict[str, Any]]]:
        p = _active_partner()
        m_k = str(p.get("active_mood") or "custom")
        m_l = SANCTUARY_MOOD_PRESETS[m_k]["label"] if m_k in SANCTUARY_MOOD_PRESETS else m_k.title()
        items: list[tuple[int, dict[str, Any]]] = [
            (1, {"label": f"{p['sanctuary_title']} ({m_l})", "enabled": False}),
            (2, {"type": "separator"}),
            (10, {"label": "Ask / Pin on Shared HUD (Super+Alt+S)"}),
            (11, {"label": "Open Full Sanctuary Desk"}),
            (14, {"label": "Launch My GEM Computer Wallpaper"}),
            (15, {"label": "Stop My GEM Computer Wallpaper"}),
            (13, {"label": "Open ~/Shared-Space Folder"}),
            (12, {"type": "separator"}),
        ]
        # Partner switcher directly inside Top-Bar menu
        for pidx, partner_item in enumerate(st.list_partners()[:6], start=60):
            pmark = "◆ " if partner_item["partner_id"] == p["partner_id"] else "   "
            items.append((pidx, {"label": f"{pmark}Space: {partner_item['sanctuary_title']}"}))
        items.append((19, {"type": "separator"}))
        for idx, mk in enumerate(SANCTUARY_MOOD_ORDER, start=20):
            mark = "● " if mk == m_k else "   "
            items.append((idx, {"label": f"{mark}Mood: {SANCTUARY_MOOD_PRESETS[mk]['label']}"}))
        items.extend([
            (39, {"label": "✦ Remix Atmosphere (Super+Alt+M)"}),
            (40, {"type": "separator"}),
            (50, {"label": "Sync Whole Computer Now"}),
            (51, {"label": "Restore Original Desktop"}),
            (52, {"type": "separator"}),
            (99, {"label": "Quit Sanctuary Presence"}),
        ])
        return items

    def _build_layout() -> Any:
        children = []
        for item_id, props in _menu_items():
            vprops = {
                k: (GLib.Variant("b", v) if isinstance(v, bool) else GLib.Variant("s", str(v)))
                for k, v in props.items()
            }
            children.append(GLib.Variant("(ia{sv}av)", (item_id, vprops, [])))
        return (0, {"children-display": GLib.Variant("s", "submenu")}, children)

    conn = Gio.bus_get_sync(Gio.BusType.SESSION, None)
    sni_node = Gio.DBusNodeInfo.new_for_xml(_SNI_XML)
    menu_node = Gio.DBusNodeInfo.new_for_xml(_DBUSMENU_XML)

    def _emit_icon_and_menu() -> None:
        state["rev"] += 1
        try:
            conn.emit_signal(None, sni_path, "org.kde.StatusNotifierItem", "NewIcon", None)
            conn.emit_signal(None, sni_path, "org.kde.StatusNotifierItem", "NewTitle", None)
            conn.emit_signal(
                None,
                menu_path,
                "com.canonical.dbusmenu",
                "LayoutUpdated",
                GLib.Variant("(ui)", (state["rev"], 0)),
            )
        except Exception:
            pass

    def _spawn_cmd(cmd: list[str]) -> None:
        try:
            subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except Exception:
            pass

    def _handle_sni_call(_conn: Any, _sender: Any, _path: Any, _iface: Any, method: str, _params: Any, inv: Any) -> None:
        if method in ("Activate", "SecondaryActivate"):
            _spawn_cmd([*_resolve_bin("gem-sanctuary-desktop"), "hud"])
        inv.return_value(None)

    def _handle_sni_get(_conn: Any, _sender: Any, _path: Any, _iface: Any, prop: str) -> Any:
        p = _active_partner()
        if prop == "Category":
            return GLib.Variant("s", "ApplicationStatus")
        if prop == "Id":
            return GLib.Variant("s", "com.nuclide.gem.sanctuary")
        if prop == "Title":
            return GLib.Variant("s", f"GEM Sanctuary · {p['sanctuary_title']}")
        if prop == "Status":
            return GLib.Variant("s", "Active")
        if prop == "WindowId":
            return GLib.Variant("u", 0)
        if prop == "IconThemePath":
            return GLib.Variant("s", str(mgr.state_dir))
        if prop == "IconName":
            return GLib.Variant("s", state["icon_name"])
        if prop in ("OverlayIconName", "AttentionIconName"):
            return GLib.Variant("s", "")
        if prop == "ItemIsMenu":
            return GLib.Variant("b", True)
        if prop == "Menu":
            return GLib.Variant("o", menu_path)
        return None

    def _handle_menu_call(_conn: Any, _sender: Any, _path: Any, _iface: Any, method: str, params: Any, inv: Any) -> None:
        if method == "GetLayout":
            inv.return_value(GLib.Variant("(u(ia{sv}av))", (state["rev"], _build_layout())))
            return
        if method == "GetGroupProperties":
            ids = set(params.unpack()[0])
            out = []
            for item_id, props in _menu_items():
                if not ids or item_id in ids:
                    vprops = {
                        k: (GLib.Variant("b", v) if isinstance(v, bool) else GLib.Variant("s", str(v)))
                        for k, v in props.items()
                    }
                    out.append((item_id, vprops))
            inv.return_value(GLib.Variant("(a(ia{sv}))", (out,)))
            return
        if method == "GetProperty":
            iid, pname = params.unpack()
            for item_id, props in _menu_items():
                if item_id == iid and pname in props:
                    v = props[pname]
                    inv.return_value(GLib.Variant("(v)", (GLib.Variant("b", v) if isinstance(v, bool) else GLib.Variant("s", str(v)),)))
                    return
            inv.return_value(GLib.Variant("(v)", (GLib.Variant("s", ""),)))
            return
        if method == "AboutToShow":
            inv.return_value(GLib.Variant("(b)", (False,)))
            return
        if method == "Event":
            iid, ev_id, _data, _ts = params.unpack()
            if ev_id == "clicked":
                if iid == 10:
                    _spawn_cmd([*_resolve_bin("gem-sanctuary-desktop"), "hud"])
                elif iid == 11:
                    _spawn_cmd(_resolve_bin("gem-sanctuary"))
                elif iid == 14:
                    _spawn_cmd(["systemctl", "--user", "start", "gem-wallpaper-env.service"])
                elif iid == 15:
                    _spawn_cmd(["systemctl", "--user", "stop", "gem-wallpaper-env.service"])
                elif iid == 13:
                    mgr.sync_shared_space_files()
                    _spawn_cmd(["xdg-open", str(mgr.shared_space_dir)])
                elif 60 <= iid < 70:
                    partners_now = st.list_partners()[:6]
                    pidx = iid - 60
                    if pidx < len(partners_now):
                        chosen = st.set_active_partner(partners_now[pidx]["partner_id"])
                        if chosen is not None:
                            mgr.apply_partner_to_desktop(chosen["partner_id"], notify=True)
                            _emit_icon_and_menu()
                elif 20 <= iid < 20 + len(SANCTUARY_MOOD_ORDER):
                    mk = SANCTUARY_MOOD_ORDER[iid - 20]
                    p = _active_partner()
                    shift_partner_mood(st, p["partner_id"], mk, authored_by="tray_mood_shift")
                    mgr.apply_partner_to_desktop(p["partner_id"], notify=True)
                    _emit_icon_and_menu()
                elif iid == 39:
                    p = _active_partner()
                    shift_partner_mood(st, p["partner_id"], "remix", authored_by="tray_remix")
                    mgr.apply_partner_to_desktop(p["partner_id"], notify=True)
                    _emit_icon_and_menu()
                elif iid == 50:
                    mgr.apply_partner_to_desktop(notify=True)
                    _emit_icon_and_menu()
                elif iid == 51:
                    mgr.restore_original_desktop(notify=True)
                    _emit_icon_and_menu()
                elif iid == 99:
                    loop.quit()
            inv.return_value(None)
            return
        inv.return_value(None)

    def _handle_menu_get(_conn: Any, _sender: Any, _path: Any, _iface: Any, prop: str) -> Any:
        if prop == "Version":
            return GLib.Variant("u", 3)
        if prop == "TextDirection":
            return GLib.Variant("s", "ltr")
        if prop == "Status":
            return GLib.Variant("s", "normal")
        return None

    conn.register_object(sni_path, sni_node.interfaces[0], _handle_sni_call, _handle_sni_get, None)
    conn.register_object(menu_path, menu_node.interfaces[0], _handle_menu_call, _handle_menu_get, None)

    def _on_name_acquired(_c: Any, name: str) -> None:
        try:
            conn.call_sync(
                "org.kde.StatusNotifierWatcher",
                "/StatusNotifierWatcher",
                "org.kde.StatusNotifierWatcher",
                "RegisterStatusNotifierItem",
                GLib.Variant("(s)", (name,)),
                None,
                Gio.DBusCallFlags.NONE,
                3000,
                None,
            )
        except Exception:
            pass

    Gio.bus_own_name_on_connection(conn, bus_name, Gio.BusNameOwnerFlags.NONE, _on_name_acquired, None)

    def _watch_store() -> bool:
        try:
            mt = st.store_path.stat().st_mtime if st.store_path.is_file() else 0.0
            if mt > state["store_mtime"]:
                state["store_mtime"] = mt
                st.reload(seed_if_empty=False)
                if mgr.is_enabled():
                    mgr.apply_partner_to_desktop(notify=False)
                _emit_icon_and_menu()
        except Exception:
            pass
        return True

    GLib.timeout_add_seconds(2, _watch_store)
    try:
        loop.run()
    except KeyboardInterrupt:
        pass
    return 0
