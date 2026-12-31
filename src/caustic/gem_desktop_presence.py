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
    if arch == "cathedral_prism":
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

    # 5. Center medallion with partner monogram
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
