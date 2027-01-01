"""Nuclide Research Obsidian Optical Studio PyCairo Renderer for GEM Native Graphs.

Provides museum-grade 2x Retina Obsidian Optical Studio visual chrome,
luminous gradient data marks, frosted smoked-glass panels, KPI rails, and
4 canonical structured scientific plate renderers (`topology`, `automaton`,
`epistemic_tiers`, `slice_matrix`) consumed directly by
`caustic.gem_graph_gallery.render_graph_gallery`.

Visual identity (1:1 parity with https://www.nuclide-research.com/):
  - Deep Obsidian canvas (`#030509`) with subtle Blue/Pink optical corner bloom
  - 3px top optical spectrum bar (Blue `#1D4ED8 -> #60A5FA` | Silver `#E2E8F0` | Pink `#F472B6 -> #EC4899`)
  - Canonical `Nuclide Research |||` wordmark + rounded 3-bar emblem
  - Frosted smoked-glass plot stage (`#080B12` with specular top rim edge)
  - Perceptually calibrated luminous bars, beam tracks, glowing lines, and
    white-ringed data nodes with zero 3D chartjunk and zero overlapping labels
  - Footer provenance strip carrying source, SHA-384 digest, and non-clinical notice

Constitutional Axiom:
  measurement != evidence != belief update != action
"""
from __future__ import annotations

import math
from typing import Any, Mapping, Sequence

import cairo

# Crisp installed editorial sans & tabular mono faces (clean Fontconfig fallback)
FONT_SANS: str = "Anthropic Sans Web"
FONT_MONO: str = "JetBrainsMono Nerd Font"

# Exact Nuclide Research Obsidian Optical Studio RGB palette
OBS_BG: tuple[float, float, float] = (0.012, 0.020, 0.035)         # #030509
OBS_STAGE: tuple[float, float, float] = (0.031, 0.043, 0.071)      # #080B12
OBS_CARD: tuple[float, float, float] = (0.047, 0.063, 0.098)       # #0C1019
OBS_INK: tuple[float, float, float] = (0.973, 0.980, 0.988)        # #F8FAFC
OBS_MUTED: tuple[float, float, float] = (0.580, 0.639, 0.722)      # #94A3B8
OBS_DIM: tuple[float, float, float] = (0.392, 0.455, 0.545)        # #64748B

# Rule-of-3 + semantic optical tone ramps: (dark_base, mid, bright_peak, cap_specular, badge_text)
OPTICAL_TONES: dict[str, dict[str, tuple[float, float, float]]] = {
    "blue": {
        "dark": (0.110, 0.220, 0.510),     # #1C3882
        "mid": (0.145, 0.388, 0.922),      # #2563EB
        "bright": (0.376, 0.647, 0.980),   # #60A5FA
        "cap": (0.859, 0.918, 0.996),      # #DBEAFE
        "text": (0.576, 0.773, 0.992),     # #93C5FD
    },
    "pink": {
        "dark": (0.330, 0.065, 0.200),     # #541033
        "mid": (0.835, 0.195, 0.495),      # #D5327E
        "bright": (0.957, 0.447, 0.714),   # #F472B6
        "cap": (0.988, 0.906, 0.953),      # #FCE7F3
        "text": (0.976, 0.659, 0.831),     # #F9A8D4
    },
    "ok": {
        "dark": (0.024, 0.295, 0.220),     # #064B38
        "mid": (0.020, 0.588, 0.412),      # #059669
        "bright": (0.204, 0.827, 0.600),   # #34D399
        "cap": (0.820, 0.980, 0.898),      # #D1FAE5
        "text": (0.431, 0.906, 0.718),     # #6EE7B7
    },
    "amber": {
        "dark": (0.380, 0.200, 0.045),     # #61330B
        "mid": (0.851, 0.467, 0.024),      # #D97706
        "bright": (0.984, 0.749, 0.141),   # #FBBF24
        "cap": (0.996, 0.953, 0.780),      # #FEF3C7
        "text": (0.992, 0.843, 0.400),     # #FCD34D
    },
    "violet": {
        "dark": (0.240, 0.150, 0.470),     # #3D2678
        "mid": (0.486, 0.227, 0.929),      # #7C3AED
        "bright": (0.655, 0.545, 0.980),   # #A78BFA
        "cap": (0.929, 0.914, 0.996),      # #EDE9FE
        "text": (0.769, 0.710, 0.992),     # #C4B5FD
    },
    "slate": {
        "dark": (0.118, 0.157, 0.224),     # #1E2839
        "mid": (0.200, 0.255, 0.333),      # #334155
        "bright": (0.392, 0.455, 0.545),   # #64748B
        "cap": (0.796, 0.835, 0.882),      # #CBD5E1
        "text": (0.796, 0.835, 0.882),     # #CBD5E1
    },
    "neutral": {
        "dark": (0.118, 0.157, 0.224),
        "mid": (0.278, 0.333, 0.412),
        "bright": (0.580, 0.639, 0.722),
        "cap": (0.886, 0.910, 0.941),
        "text": (0.796, 0.835, 0.882),
    },
}

SERIES_TONE_ORDER: tuple[str, ...] = ("blue", "pink", "ok", "amber", "violet", "slate")


def resolve_tone(tone_or_idx: str | int) -> dict[str, tuple[float, float, float]]:
    if isinstance(tone_or_idx, int):
        key = SERIES_TONE_ORDER[tone_or_idx % len(SERIES_TONE_ORDER)]
        return OPTICAL_TONES[key]
    key = str(tone_or_idx or "blue").strip().lower()
    return OPTICAL_TONES.get(key, OPTICAL_TONES["blue"])


def rrect(cr: cairo.Context, x: float, y: float, w: float, h: float, r: float = 10.0) -> None:
    """Append a crisp rounded rectangle path without any ellipse primitives."""
    w = max(0.5, float(w))
    h = max(0.5, float(h))
    rad = max(0.0, min(float(r), w * 0.5, h * 0.5))
    cr.new_sub_path()
    cr.arc(x + w - rad, y + rad, rad, -math.pi * 0.5, 0.0)
    cr.arc(x + w - rad, y + h - rad, rad, 0.0, math.pi * 0.5)
    cr.arc(x + rad, y + h - rad, rad, math.pi * 0.5, math.pi)
    cr.arc(x + rad, y + rad, rad, math.pi, math.pi * 1.5)
    cr.close_path()


def top_rrect(cr: cairo.Context, x: float, y: float, w: float, h: float, r: float = 5.0) -> None:
    """Append a vertical bar path with rounded top corners and crisp flat base."""
    w = max(0.5, float(w))
    h = max(0.5, float(h))
    rad = max(0.0, min(float(r), w * 0.5, h * 0.5))
    cr.new_sub_path()
    cr.move_to(x, y + h)
    cr.line_to(x, y + rad)
    cr.arc(x + rad, y + rad, rad, math.pi, math.pi * 1.5)
    cr.line_to(x + w - rad, y)
    cr.arc(x + w - rad, y + rad, rad, -math.pi * 0.5, 0.0)
    cr.line_to(x + w, y + h)
    cr.close_path()


def draw_text(
    cr: cairo.Context,
    txt: str,
    x: float,
    y: float,
    *,
    size: float = 11.0,
    bold: bool = False,
    color: tuple[float, float, float] = OBS_INK,
    alpha: float = 1.0,
    align: str = "left",
    valign: str = "baseline",
    mono: bool = False,
) -> tuple[float, float]:
    cr.save()
    cr.select_font_face(
        FONT_MONO if mono else FONT_SANS,
        cairo.FONT_SLANT_NORMAL,
        cairo.FONT_WEIGHT_BOLD if bold else cairo.FONT_WEIGHT_NORMAL,
    )
    cr.set_font_size(max(7.0, float(size)))
    ext = cr.text_extents(txt)
    tx = float(x)
    if align == "center":
        tx -= ext.width * 0.5 + ext.x_bearing
    elif align == "right":
        tx -= ext.width + ext.x_bearing
    ty = float(y)
    if valign == "middle":
        ty += ext.height * 0.5
    elif valign == "top":
        ty += ext.height
    cr.set_source_rgba(color[0], color[1], color[2], alpha)
    cr.move_to(tx, ty)
    cr.show_text(txt)
    cr.new_path()
    cr.restore()
    return (ext.x_advance, ext.height)


def fit_text(cr: cairo.Context, txt: str, max_px: float, size: float = 10.0, *, bold: bool = False, mono: bool = False) -> str:
    cr.save()
    cr.select_font_face(
        FONT_MONO if mono else FONT_SANS,
        cairo.FONT_SLANT_NORMAL,
        cairo.FONT_WEIGHT_BOLD if bold else cairo.FONT_WEIGHT_NORMAL,
    )
    cr.set_font_size(max(7.0, float(size)))
    if cr.text_extents(txt).width <= max_px:
        cr.restore()
        return txt
    s = txt
    while len(s) > 4 and cr.text_extents(s + "...").width > max_px:
        s = s[:-1]
    cr.restore()
    return s + "..."


def draw_nuclide_emblem(cr: cairo.Context, x: float, y: float, size: float = 18.0) -> None:
    """Render the canonical Nuclide Research 3-bar emblem (Blue | Silver-Framed Dark | Pink)."""
    cr.save()
    rrect(cr, x, y, size, size, size * 0.22)
    cr.set_source_rgb(0.027, 0.035, 0.059)  # #07090F
    cr.fill_preserve()
    cr.set_source_rgb(0.176, 0.208, 0.282)  # #2D3548
    cr.set_line_width(max(1.0, size * 0.06))
    cr.stroke()

    pad = size * 0.165
    bar_w = size * 0.175
    gap = size * 0.072
    bar_h = size - 2.0 * pad
    br = max(1.2, bar_w * 0.28)

    # Bar 1: Blue
    rrect(cr, x + pad, y + pad, bar_w, bar_h, br)
    cr.set_source_rgb(0.231, 0.510, 0.965)
    cr.fill()

    # Bar 2: Obsidian + Silver frame
    bx2 = x + pad + bar_w + gap
    rrect(cr, bx2, y + pad, bar_w, bar_h, br)
    cr.set_source_rgb(0.067, 0.094, 0.153)
    cr.fill_preserve()
    cr.set_source_rgb(0.580, 0.639, 0.722)
    cr.set_line_width(max(0.7, size * 0.032))
    cr.stroke()

    # Bar 3: Pink
    bx3 = bx2 + bar_w + gap
    rrect(cr, bx3, y + pad, bar_w, bar_h, br)
    cr.set_source_rgb(0.925, 0.282, 0.600)
    cr.fill()
    cr.restore()


def draw_brand_lockup(cr: cairo.Context, x: float, y_mid: float, font_scale: float = 1.0) -> float:
    """Draw `Nuclide Research |||` lockup with tri-color optical pipes; returns width."""
    sz = 18.0 * font_scale
    draw_nuclide_emblem(cr, x, y_mid - sz * 0.5, sz)
    tx = x + sz + 8.0 * font_scale
    tw, _ = draw_text(
        cr,
        "Nuclide Research",
        tx,
        y_mid,
        size=11.6 * font_scale,
        bold=False,
        color=(0.886, 0.910, 0.941),
        valign="middle",
    )
    bx = tx + tw + 6.0 * font_scale
    bar_colors = (
        OPTICAL_TONES["blue"]["bright"],
        (0.886, 0.910, 0.941),
        OPTICAL_TONES["pink"]["bright"],
    )
    bh = 11.0 * font_scale
    for idx, col in enumerate(bar_colors):
        cr.set_source_rgb(*col)
        cr.rectangle(bx + idx * 4.4 * font_scale, y_mid - bh * 0.5, 1.8 * font_scale, bh)
        cr.fill()
    return (bx + 14.0 * font_scale) - x


def draw_pill_chip(
    cr: cairo.Context,
    text: str,
    x: float,
    y_mid: float,
    tone: str = "neutral",
    *,
    align: str = "right",
    font_scale: float = 1.0,
) -> float:
    """Draw a rounded tabular-nums status pill chip; returns pill width."""
    t = resolve_tone(tone)
    sz = 9.0 * font_scale
    cr.save()
    cr.select_font_face(FONT_MONO, cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
    cr.set_font_size(sz)
    ext = cr.text_extents(text)
    pad_x = 9.5 * font_scale
    ph = 19.5 * font_scale
    pw = ext.width + 2.0 * pad_x
    px = (x - pw) if align == "right" else x
    py = y_mid - ph * 0.5

    rrect(cr, px, py, pw, ph, ph * 0.5)
    if tone == "neutral":
        cr.set_source_rgba(0.047, 0.063, 0.094, 0.85)
    else:
        cr.set_source_rgba(t["mid"][0], t["mid"][1], t["mid"][2], 0.16)
    cr.fill_preserve()
    cr.set_source_rgba(t["bright"][0], t["bright"][1], t["bright"][2], 0.45 if tone != "neutral" else 0.25)
    cr.set_line_width(1.0)
    cr.stroke()

    draw_text(cr, text, px + pw * 0.5, y_mid, size=sz, bold=False, color=t["text"], align="center", valign="middle", mono=True)
    cr.restore()
    return pw


def draw_glass_panel(
    cr: cairo.Context,
    x: float,
    y: float,
    w: float,
    h: float,
    *,
    radius: float = 13.0,
    accent_left: str | None = None,
    border_tone: str | None = None,
) -> None:
    """Render a frosted obsidian smoked-glass panel with subtle top specular rim."""
    cr.save()
    rrect(cr, x, y, w, h, radius)
    cr.set_source_rgba(OBS_STAGE[0], OBS_STAGE[1], OBS_STAGE[2], 0.92)
    cr.fill_preserve()

    # Subtle top-to-bottom white optical glass sheen
    sheen = cairo.LinearGradient(x, y, x, y + h)
    sheen.add_color_stop_rgba(0.0, 1.0, 1.0, 1.0, 0.042)
    sheen.add_color_stop_rgba(0.35, 1.0, 1.0, 1.0, 0.014)
    sheen.add_color_stop_rgba(1.0, 1.0, 1.0, 1.0, 0.005)
    cr.set_source(sheen)
    cr.fill_preserve()

    if border_tone:
        bt = resolve_tone(border_tone)
        cr.set_source_rgba(*bt["bright"], 0.44)
    else:
        cr.set_source_rgba(1.0, 1.0, 1.0, 0.12)
    cr.set_line_width(1.0)
    cr.stroke()

    # Specular top-edge highlight
    cr.save()
    rrect(cr, x, y, w, h, radius)
    cr.clip()
    top_g = cairo.LinearGradient(x, y, x + w, y)
    top_g.add_color_stop_rgba(0.0, 1.0, 1.0, 1.0, 0.04)
    top_g.add_color_stop_rgba(0.5, 1.0, 1.0, 1.0, 0.22)
    top_g.add_color_stop_rgba(1.0, 1.0, 1.0, 1.0, 0.04)
    cr.set_source(top_g)
    cr.set_line_width(1.2)
    cr.move_to(x + radius * 0.5, y + 0.6)
    cr.line_to(x + w - radius * 0.5, y + 0.6)
    cr.stroke()

    if accent_left:
        at = resolve_tone(accent_left)
        cr.set_source_rgb(*at["bright"])
        cr.rectangle(x, y, 3.2, h)
        cr.fill()
    cr.restore()
    cr.restore()


def draw_obsidian_studio_frame(
    cr: cairo.Context,
    w: float,
    h: float,
    dataset: Mapping[str, Any],
    spec_label: str,
    fs: float = 1.0,
) -> dict[str, float]:
    """Render the full Nuclide Research Obsidian Optical Studio backdrop, masthead, glass stage, and footer.

    Returns exact layout coordinates for the plot/legend interior.
    """
    compact = (w < 540.0) or (h < 330.0)
    pad_x = 14.0 if compact else 28.0
    pad_top = 12.0 if compact else 20.0
    pad_bot = 10.0 if compact else 14.0

    # 1. Deep Obsidian canvas
    cr.set_source_rgb(*OBS_BG)
    cr.rectangle(0.0, 0.0, w, h)
    cr.fill()

    # Subtle ambient Blue (upper-right) & Pink (lower-left) studio optical blooms
    g_blue = cairo.RadialGradient(w * 0.86, h * 0.22, 8.0, w * 0.86, h * 0.22, max(w, h) * 0.55)
    g_blue.add_color_stop_rgba(0.0, 0.145, 0.388, 0.922, 0.09)
    g_blue.add_color_stop_rgba(1.0, OBS_BG[0], OBS_BG[1], OBS_BG[2], 0.0)
    cr.set_source(g_blue)
    cr.rectangle(0.0, 0.0, w, h)
    cr.fill()

    g_pink = cairo.RadialGradient(w * 0.14, h * 0.84, 8.0, w * 0.14, h * 0.84, max(w, h) * 0.45)
    g_pink.add_color_stop_rgba(0.0, 0.925, 0.282, 0.600, 0.06)
    g_pink.add_color_stop_rgba(1.0, OBS_BG[0], OBS_BG[1], OBS_BG[2], 0.0)
    cr.set_source(g_pink)
    cr.rectangle(0.0, 0.0, w, h)
    cr.fill()

    # 2. Top 3px Optical Spectrum Bar (Blue -> Silver -> Pink)
    spec_g = cairo.LinearGradient(0.0, 0.0, w, 0.0)
    spec_g.add_color_stop_rgb(0.00, 0.114, 0.306, 0.847)   # #1D4ED8
    spec_g.add_color_stop_rgb(0.32, 0.376, 0.647, 0.980)   # #60A5FA
    spec_g.add_color_stop_rgba(0.50, 0.886, 0.910, 0.941, 0.78)
    spec_g.add_color_stop_rgb(0.68, 0.957, 0.447, 0.714)   # #F472B6
    spec_g.add_color_stop_rgb(1.00, 0.925, 0.282, 0.600)   # #EC4899
    cr.set_source(spec_g)
    cr.rectangle(0.0, 0.0, w, 3.0)
    cr.fill()

    cur_y = pad_top

    # 3. Top Brand + Semantic Chips Bar (skipped only in tiny compact embeds)
    if not compact:
        bar_mid = cur_y + 10.0 * fs
        draw_brand_lockup(cr, pad_x, bar_mid, font_scale=fs)

        badges = list(dataset.get("badges") or [])
        if not badges:
            badges = [{"text": spec_label.upper(), "tone": "blue"}, {"text": "SHA-384 SEALED", "tone": "ok"}]
        rx = w - pad_x
        for b in reversed(badges[:3]):
            b_txt = str(b.get("text") or "").upper()
            b_tone = str(b.get("tone") or "neutral")
            if b_txt:
                pw_chip = draw_pill_chip(cr, b_txt, rx, bar_mid, b_tone, align="right", font_scale=fs)
                rx -= pw_chip + 7.0
        cur_y += 28.0 * fs

    # 4. Editorial Headline (with optional semantic accent span) + Subtitle
    title_raw = str(dataset.get("title") or "GEM Native Graph")
    if not compact and spec_label and spec_label.lower() not in title_raw.lower() and not dataset.get("plate_id"):
        title_str = f"{title_raw} · {spec_label}"
    else:
        title_str = title_raw
    title_sz = (13.0 if compact else 20.5) * fs
    title_y = cur_y + title_sz * 0.92
    max_title_w = max(160.0, w - 2.0 * pad_x)
    title_fit = fit_text(cr, title_str, max_title_w, title_sz, bold=True)

    accent = str(dataset.get("headline_accent") or "").strip()
    if accent and accent in title_fit and not compact:
        idx_a = title_fit.index(accent)
        pre = title_fit[:idx_a]
        post = title_fit[idx_a + len(accent):]
        tx = pad_x
        if pre:
            tw_pre, _ = draw_text(cr, pre, tx, title_y, size=title_sz, bold=True, color=OBS_INK)
            tx += tw_pre
        tw_acc, _ = draw_text(cr, accent, tx, title_y, size=title_sz, bold=True, color=OPTICAL_TONES["blue"]["bright"])
        tx += tw_acc
        if post:
            draw_text(cr, post, tx, title_y, size=title_sz, bold=True, color=OBS_INK)
    else:
        draw_text(cr, title_fit, pad_x, title_y, size=title_sz, bold=True, color=OBS_INK)

    sub_raw = str(dataset.get("subtitle") or "")
    sub_sz = (9.0 if compact else 11.2) * fs
    sub_y = title_y + (14.5 if compact else 18.0) * fs
    if sub_raw:
        draw_text(cr, fit_text(cr, sub_raw, max_title_w, sub_sz), pad_x, sub_y, size=sub_sz, color=OBS_MUTED)

    legend_y = sub_y + (10.0 if compact else 12.0) * fs
    footer_h = 0.0 if compact else 28.0 * fs
    stage_x = pad_x
    stage_w = max(120.0, w - 2.0 * pad_x)

    # 5. Footer Provenance Bar (Source + SHA-384 + advisory_only=True)
    if not compact:
        foot_line_y = h - pad_bot - 19.0 * fs
        cr.set_source_rgba(1.0, 1.0, 1.0, 0.09)
        cr.set_line_width(1.0)
        cr.move_to(pad_x, foot_line_y)
        cr.line_to(w - pad_x, foot_line_y)
        cr.stroke()

        foot_y = h - pad_bot - 4.0 * fs
        prov = str(dataset.get("source_provenance") or dataset.get("subtitle") or "GEM Native Graphs")
        sha_short = str(dataset.get("receipt_sha384") or "")[:12]
        right_str = str(dataset.get("footer_right") or "SHA-384 Sealed · advisory_only=True · GEM Native Graphs")
        if sha_short and sha_short not in right_str:
            right_str = f"SHA-384 {sha_short} · advisory_only=True · GEM Native Graphs"

        rw, _ = draw_text(cr, right_str, w - pad_x, foot_y, size=9.0 * fs, color=OBS_DIM, align="right", mono=True)
        left_avail = max(100.0, w - 2.0 * pad_x - rw - 24.0)
        left_txt = fit_text(cr, f"Source: {prov}", left_avail, 9.0 * fs, mono=True)
        draw_text(cr, left_txt, pad_x, foot_y, size=9.0 * fs, color=OBS_DIM, mono=True)

    return {
        "compact": 1.0 if compact else 0.0,
        "pad_x": pad_x,
        "legend_y": legend_y,
        "stage_x": stage_x,
        "stage_w": stage_w,
        "stage_bottom": h - pad_bot - footer_h,
    }


def draw_optical_vbar(
    cr: cairo.Context,
    x: float,
    y: float,
    w: float,
    h: float,
    tone_or_idx: str | int,
    *,
    positive: bool = True,
) -> None:
    """Draw a luminous Obsidian Optical vertical gradient bar with rounded top and specular cap."""
    h = max(1.5, float(h))
    t = resolve_tone(tone_or_idx)
    cr.save()
    if positive:
        top_rrect(cr, x, y, w, h, min(6.0, w * 0.24, h * 0.45))
        grad = cairo.LinearGradient(x, y, x, y + h)
        grad.add_color_stop_rgba(0.0, *t["bright"], 0.96)
        grad.add_color_stop_rgba(0.45, *t["mid"], 0.88)
        grad.add_color_stop_rgba(1.0, *t["dark"], 0.42)
    else:
        rrect(cr, x, y, w, h, min(4.0, w * 0.2))
        grad = cairo.LinearGradient(x, y, x, y + h)
        grad.add_color_stop_rgba(0.0, *t["dark"], 0.55)
        grad.add_color_stop_rgba(1.0, *t["bright"], 0.95)
    cr.set_source(grad)
    cr.fill_preserve()
    cr.set_source_rgba(*t["bright"], 0.35)
    cr.set_line_width(0.85)
    cr.stroke()

    # Crisp 2px bright specular cap on the leading edge
    if h >= 4.0:
        cap_y = y + 0.8 if positive else (y + h - 2.4)
        cr.set_source_rgba(*t["cap"], 0.92)
        cr.rectangle(x + 1.5, cap_y, max(1.0, w - 3.0), 2.0)
        cr.fill()
    cr.restore()


def draw_optical_hbar(
    cr: cairo.Context,
    bar_x: float,
    y: float,
    bar_w: float,
    h: float,
    tone_or_idx: str | int,
    *,
    positive: bool = True,
    track_x: float | None = None,
    track_w: float | None = None,
) -> None:
    """Draw a luminous Obsidian Optical horizontal bar inside an optional recessed glass track."""
    t = resolve_tone(tone_or_idx)
    cr.save()
    if track_x is not None and track_w is not None and track_w > 4.0:
        rrect(cr, track_x, y, track_w, h, min(6.0, h * 0.32))
        cr.set_source_rgba(1.0, 1.0, 1.0, 0.028)
        cr.fill_preserve()
        cr.set_source_rgba(1.0, 1.0, 1.0, 0.08)
        cr.set_line_width(0.8)
        cr.stroke()

    bw = max(2.0, float(bar_w))
    rrect(cr, bar_x, y, bw, h, min(5.5, h * 0.28, bw * 0.45))
    if positive:
        grad = cairo.LinearGradient(bar_x, y, bar_x + bw, y)
        grad.add_color_stop_rgba(0.0, *t["dark"], 0.65)
        grad.add_color_stop_rgba(0.60, *t["mid"], 0.92)
        grad.add_color_stop_rgba(1.0, *t["bright"], 0.98)
    else:
        grad = cairo.LinearGradient(bar_x, y, bar_x + bw, y)
        grad.add_color_stop_rgba(0.0, *t["bright"], 0.98)
        grad.add_color_stop_rgba(1.0, *t["dark"], 0.65)
    cr.set_source(grad)
    cr.fill_preserve()
    cr.set_source_rgba(*t["bright"], 0.38)
    cr.set_line_width(0.8)
    cr.stroke()

    if bw >= 5.0:
        cap_x = (bar_x + bw - 2.4) if positive else (bar_x + 0.6)
        cr.set_source_rgba(*t["cap"], 0.94)
        cr.rectangle(cap_x, y + 1.5, 2.2, max(1.0, h - 3.0))
        cr.fill()
    cr.restore()


def draw_glass_callout_pill(
    cr: cairo.Context,
    cx: float,
    cy: float,
    title: str,
    detail: str = "",
    tone: str = "pink",
    *,
    font_scale: float = 1.0,
) -> tuple[float, float, float, float]:
    """Draw a frosted-glass metric callout badge centered on (cx, cy); returns bbox."""
    t = resolve_tone(tone)
    sz_t = 10.6 * font_scale
    sz_d = 8.6 * font_scale
    cr.save()
    cr.select_font_face(FONT_MONO, cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
    cr.set_font_size(sz_t)
    w_t = cr.text_extents(title).width
    w_d = 0.0
    if detail:
        cr.select_font_face(FONT_SANS, cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_NORMAL)
        cr.set_font_size(sz_d)
        w_d = cr.text_extents(detail).width
    pw = max(w_t, w_d) + 24.0 * font_scale
    ph = (36.0 if detail else 24.0) * font_scale
    px = cx - pw * 0.5
    py = cy - ph * 0.5

    rrect(cr, px, py, pw, ph, 9.0)
    cr.set_source_rgba(0.035, 0.047, 0.078, 0.94)
    cr.fill_preserve()
    cr.set_source_rgba(*t["bright"], 0.72)
    cr.set_line_width(1.2)
    cr.stroke()

    if detail:
        draw_text(cr, title, cx, py + 14.5 * font_scale, size=sz_t, bold=True, color=t["text"], align="center", mono=True)
        draw_text(cr, detail, cx, py + 28.0 * font_scale, size=sz_d, color=OBS_MUTED, align="center")
    else:
        draw_text(cr, title, cx, cy, size=sz_t, bold=True, color=t["text"], align="center", valign="middle", mono=True)
    cr.restore()
    return (px, py, pw, ph)


def draw_kpi_rail(
    cr: cairo.Context,
    x: float,
    y: float,
    w: float,
    h: float,
    kpis: Sequence[Mapping[str, Any]],
    *,
    font_scale: float = 1.0,
) -> None:
    """Draw a vertical right-hand rail of frosted-glass KPI cards with 3px accent strips."""
    items = list(kpis or ())[:4]
    if not items or w < 90.0 or h < 80.0:
        return
    gap = 10.0
    card_h = max(36.0, (h - gap * (len(items) - 1)) / len(items))
    for i, item in enumerate(items):
        cy = y + i * (card_h + gap)
        tone = str(item.get("tone") or SERIES_TONE_ORDER[i % len(SERIES_TONE_ORDER)])
        t = resolve_tone(tone)
        draw_glass_panel(cr, x, cy, w, card_h, radius=11.0, accent_left=tone)
        pad = 13.0
        kicker = fit_text(cr, str(item.get("kicker") or "").upper(), w - 2.0 * pad, 8.2 * font_scale, mono=True)
        val = fit_text(cr, str(item.get("value") or ""), w - 2.0 * pad, 16.5 * font_scale, bold=True, mono=True)
        note = fit_text(cr, str(item.get("note") or ""), w - 2.0 * pad, 9.2 * font_scale)

        mid_y = cy + card_h * 0.5
        draw_text(cr, kicker, x + pad, mid_y - 16.0 * font_scale, size=8.2 * font_scale, color=OBS_MUTED, mono=True)
        draw_text(cr, val, x + pad, mid_y + 4.5 * font_scale, size=16.5 * font_scale, bold=True, color=t["text"], mono=True)
        if note:
            draw_text(cr, note, x + pad, mid_y + 21.0 * font_scale, size=9.2 * font_scale, color=OBS_MUTED)


def _optical_ramp_rgb(v: float) -> tuple[float, float, float]:
    """Perceptually smooth Obsidian -> Cobalt Blue -> Cyan -> Silver -> Pink optical heatmap ramp."""
    c = max(0.0, min(1.0, float(v)))
    stops = (
        (0.00, (0.024, 0.035, 0.063)),  # Deep obsidian
        (0.28, (0.094, 0.212, 0.520)),  # Cobalt shadow
        (0.55, (0.231, 0.510, 0.965)),  # Nuclide Blue
        (0.76, (0.580, 0.780, 0.985)),  # Luminous Ice-Blue
        (0.90, (0.957, 0.447, 0.714)),  # Nuclide Pink
        (1.00, (0.992, 0.870, 0.935)),  # Specular Rose-White Peak
    )
    for idx in range(len(stops) - 1):
        t0, c0 = stops[idx]
        t1, c1 = stops[idx + 1]
        if c <= t1:
            f = (c - t0) / max(1e-9, t1 - t0)
            return (
                c0[0] + (c1[0] - c0[0]) * f,
                c0[1] + (c1[1] - c0[1]) * f,
                c0[2] + (c1[2] - c0[2]) * f,
            )
    return stops[-1][1]


def _draw_arrow_head(
    cr: cairo.Context,
    x: float,
    y: float,
    angle: float,
    color: tuple[float, float, float],
    size: float = 7.5,
) -> None:
    cr.save()
    cr.translate(x, y)
    cr.rotate(angle)
    cr.move_to(0.0, 0.0)
    cr.line_to(-size, -size * 0.48)
    cr.line_to(-size * 0.78, 0.0)
    cr.line_to(-size, size * 0.48)
    cr.close_path()
    cr.set_source_rgb(*color)
    cr.fill()
    cr.restore()


# ---------------------------------------------------------------------------
# 4 Canonical Structured Scientific Plate Renderers (Inside Native Graphs)
# ---------------------------------------------------------------------------


def render_plate_topology(
    cr: cairo.Context,
    px0: float,
    py0: float,
    pw: float,
    ph: float,
    dataset: Mapping[str, Any],
    _opts: Mapping[str, Any],
    _pal: Mapping[str, Any],
    hit_regions: list[dict[str, Any]],
    fs: float,
) -> None:
    """Plate 1: Residual Stream, Multi-Head Attention & SwiGLU Topology inside Native Graphs."""
    spec = dict(dataset.get("diagram_spec") or {})
    kpis = list(spec.get("kpis") or [])
    eq = str(spec.get("equation") or "x_{l+1} = x_l + MultiHeadAttn(RMSNorm(x_l)) + SwiGLU(RMSNorm(x_l))")

    has_rail = bool(kpis) and pw >= 560.0
    rail_w = min(230.0, pw * 0.25) if has_rail else 0.0
    gap_r = 16.0 if has_rail else 0.0
    diag_w = pw - rail_w - gap_r

    # Top equation banner inside diagram area
    eq_h = 30.0 * fs
    eq_x = px0 + 12.0
    eq_y = py0 + 8.0
    eq_w = diag_w - 24.0
    rrect(cr, eq_x, eq_y, eq_w, eq_h, 8.0)
    cr.set_source_rgba(0.145, 0.388, 0.922, 0.11)
    cr.fill_preserve()
    cr.set_source_rgba(0.376, 0.647, 0.980, 0.38)
    cr.set_line_width(1.0)
    cr.stroke()
    draw_text(
        cr,
        fit_text(cr, eq, eq_w - 20.0, 10.6 * fs, mono=True),
        eq_x + eq_w * 0.5,
        eq_y + eq_h * 0.5,
        size=10.6 * fs,
        bold=True,
        color=OPTICAL_TONES["blue"]["text"],
        align="center",
        valign="middle",
        mono=True,
    )

    # Diagram geometry (symmetric vertical residual highway with left Attention & right SwiGLU branches)
    area_y = eq_y + eq_h + 14.0
    area_h = max(140.0, (py0 + ph - 12.0) - area_y)
    cx = px0 + diag_w * 0.5

    node_w = min(210.0, diag_w * 0.29)
    side_w = min(216.0, diag_w * 0.30)
    node_h = min(52.0, area_h * 0.18)
    branch_h = min(74.0, area_h * 0.28)

    y_top = area_y + 4.0                           # lm_head -> Simplex
    y_bot = area_y + area_h - node_h - 4.0         # Embed + RoPE
    y_mid = area_y + area_h * 0.5 - branch_h * 0.5 # Attention / Residual Bus / SwiGLU

    left_x = max(px0 + 14.0, cx - node_w * 0.5 - side_w - 34.0)
    right_x = min(px0 + diag_w - side_w - 14.0, cx + node_w * 0.5 + 34.0)
    bus_w = min(156.0, max(112.0, right_x - (left_x + side_w) - 44.0))
    bus_x = cx - bus_w * 0.5
    bus_h = branch_h + 16.0
    bus_y = y_mid - 8.0

    # Glowing central vertical residual spine
    spine_g = cairo.LinearGradient(cx, y_bot, cx, y_top + node_h)
    spine_g.add_color_stop_rgb(0.0, *OPTICAL_TONES["violet"]["bright"])
    spine_g.add_color_stop_rgb(0.5, *OPTICAL_TONES["blue"]["bright"])
    spine_g.add_color_stop_rgb(1.0, *OPTICAL_TONES["ok"]["bright"])

    cr.save()
    cr.set_source_rgba(0.376, 0.647, 0.980, 0.20)
    cr.set_line_width(8.0)
    cr.move_to(cx, y_bot)
    cr.line_to(cx, y_top + node_h + 4.0)
    cr.stroke()

    cr.set_source(spine_g)
    cr.set_line_width(2.5)
    cr.move_to(cx, y_bot)
    cr.line_to(cx, y_top + node_h + 6.0)
    cr.stroke()
    _draw_arrow_head(cr, cx, y_top + node_h + 2.0, -math.pi * 0.5, OPTICAL_TONES["ok"]["bright"], size=8.0)
    cr.restore()

    # Left Attention branch (orthogonal loop from spine -> Attention -> additive +)
    ay_in = y_mid + branch_h * 0.72
    ay_out = y_mid + branch_h * 0.28
    cr.save()
    cr.set_source_rgba(*OPTICAL_TONES["blue"]["bright"], 0.85)
    cr.set_line_width(2.0)
    cr.move_to(bus_x, ay_in)
    cr.line_to(left_x + side_w + 4.0, ay_in)
    cr.stroke()
    _draw_arrow_head(cr, left_x + side_w + 1.0, ay_in, math.pi, OPTICAL_TONES["blue"]["bright"], size=6.5)

    cr.move_to(left_x + side_w, ay_out)
    cr.line_to(bus_x - 4.0, ay_out)
    cr.stroke()
    _draw_arrow_head(cr, bus_x - 1.0, ay_out, 0.0, OPTICAL_TONES["blue"]["bright"], size=6.5)

    # Right SwiGLU branch (spine -> SwiGLU MLP -> additive +)
    cr.set_source_rgba(*OPTICAL_TONES["pink"]["bright"], 0.85)
    cr.move_to(bus_x + bus_w, ay_in)
    cr.line_to(right_x - 4.0, ay_in)
    cr.stroke()
    _draw_arrow_head(cr, right_x - 1.0, ay_in, 0.0, OPTICAL_TONES["pink"]["bright"], size=6.5)

    cr.move_to(right_x, ay_out)
    cr.line_to(bus_x + bus_w + 4.0, ay_out)
    cr.stroke()
    _draw_arrow_head(cr, bus_x + bus_w + 1.0, ay_out, math.pi, OPTICAL_TONES["pink"]["bright"], size=6.5)
    cr.restore()

    def _draw_node(nx: float, ny: float, nw: float, nh: float, title: str, sub: str, tone: str, tag: str) -> None:
        t = resolve_tone(tone)
        draw_glass_panel(cr, nx, ny, nw, nh, radius=11.0, accent_left=tone, border_tone=tone)
        mid = ny + nh * 0.5
        draw_text(cr, fit_text(cr, tag, nw - 20.0, 8.0 * fs, mono=True), nx + 14.0, mid - 12.0 * fs, size=8.0 * fs, color=t["text"], mono=True)
        draw_text(cr, fit_text(cr, title, nw - 20.0, 11.8 * fs, bold=True), nx + 14.0, mid + 3.0 * fs, size=11.8 * fs, bold=True, color=OBS_INK)
        if sub and nh >= 48.0:
            draw_text(cr, fit_text(cr, sub, nw - 20.0, 8.8 * fs, mono=True), nx + 14.0, mid + 17.5 * fs, size=8.8 * fs, color=OBS_MUTED, mono=True)
        hit_regions.append({
            "kind": "rect",
            "rect": (nx, ny, nw, nh),
            "title": title,
            "detail": f"{tag} | {sub}",
        })

    _draw_node(cx - node_w * 0.5, y_top, node_w, node_h, "lm_head -> Simplex", "softmax(z) -> A_tau(p), Phi_4", "ok", "OUTPUT PROJECTION")
    _draw_node(left_x, y_mid, side_w, branch_h, "Multi-Head Attention", "Q / K / V / O · Causal Mask", "blue", "LEFT HEMISPHERE")
    _draw_node(bus_x, bus_y, bus_w, bus_h, "Residual Bus", "RMSNorm + Additive Sum", "neutral", "MIDLINE SPINE")
    _draw_node(right_x, y_mid, side_w, branch_h, "SwiGLU MLP", "Gate / Up / Down Projections", "pink", "RIGHT HEMISPHERE")
    _draw_node(cx - node_w * 0.5, y_bot, node_w, node_h, "Embed + RoPE Helix", "Token IDs + Rotary Phase", "violet", "VENTRAL INPUT (L0)")

    # Additive (+) junction medallions on the spine
    for jy in (y_top + node_h + (bus_y - (y_top + node_h)) * 0.5, bus_y + bus_h + (y_bot - (bus_y + bus_h)) * 0.5):
        cr.save()
        cr.new_path()
        cr.arc(cx, jy, 9.5, 0.0, 2.0 * math.pi)
        cr.set_source_rgb(*OBS_CARD)
        cr.fill_preserve()
        cr.set_source_rgb(*OPTICAL_TONES["blue"]["bright"])
        cr.set_line_width(1.4)
        cr.stroke()
        draw_text(cr, "+", cx, jy, size=11.5 * fs, bold=True, color=OBS_INK, align="center", valign="middle", mono=True)
        cr.restore()

    if has_rail:
        draw_kpi_rail(cr, px0 + diag_w + gap_r, py0 + 8.0, rail_w, ph - 16.0, kpis, font_scale=fs)


def render_plate_automaton(
    cr: cairo.Context,
    px0: float,
    py0: float,
    pw: float,
    ph: float,
    dataset: Mapping[str, Any],
    _opts: Mapping[str, Any],
    _pal: Mapping[str, Any],
    hit_regions: list[dict[str, Any]],
    fs: float,
) -> None:
    """Plate 3: Halbwachs Mid-Thought Preemption Automaton (Synchronous Safety Interlock)."""
    spec = dict(dataset.get("diagram_spec") or {})
    states = list(spec.get("states") or [])
    active_id = str(spec.get("active_state") or "C0_READY").upper()
    invariants = list(spec.get("invariants") or [])

    if len(states) < 3:
        states = [
            {"id": "C0_READY", "label": "C0_READY", "sub": "Verified Commit", "tone": "ok"},
            {"id": "C1_ESCALATED", "label": "C1_ESCALATED", "sub": "Preempt / Gather", "tone": "amber"},
            {"id": "C2_CONTAINED", "label": "C2_CONTAINED", "sub": "Abort / Taint Lock", "tone": "pink"},
        ]

    # Symmetric 3-node horizontal layout with generous headroom for guards & pre(state) loop
    dock_h = 42.0 * fs
    stage_h = max(140.0, ph - dock_h - 14.0)
    cy = py0 + stage_h * 0.54
    rad = min(64.0, pw * 0.088, stage_h * 0.27)
    xs = [px0 + pw * 0.19, px0 + pw * 0.50, px0 + pw * 0.81]

    # 1. Self-loop causal pre(state) arc above C1_ESCALATED
    cr.save()
    loop_y = cy - rad - 30.0 * fs
    cr.set_source_rgba(*OPTICAL_TONES["blue"]["bright"], 0.65)
    cr.set_line_width(1.6)
    cr.set_dash([4.0, 3.0])
    cr.move_to(xs[1] - rad * 0.42, cy - rad * 0.90)
    cr.curve_to(xs[1] - rad * 0.90, loop_y - 22.0, xs[1] + rad * 0.90, loop_y - 22.0, xs[1] + rad * 0.42, cy - rad * 0.90)
    cr.stroke()
    cr.set_dash([])
    _draw_arrow_head(cr, xs[1] + rad * 0.42, cy - rad * 0.90, 1.15, OPTICAL_TONES["blue"]["bright"], size=6.5)
    draw_glass_callout_pill(cr, xs[1], max(py0 + 22.0, loop_y - 12.0), "pre(state) causal delay", "", "blue", font_scale=fs * 0.88)
    cr.restore()

    # 2. Forward top escalation transitions (C0 -> C1, C1 -> C2)
    top_edges = [
        (0, 1, "A_tau >= 2? / GATHER!", "amber"),
        (1, 2, "TAINT? / ABORT!", "pink"),
    ]
    for s_i, d_i, guard, tone in top_edges:
        t = resolve_tone(tone)
        x0 = xs[s_i] + rad + 4.0
        x1 = xs[d_i] - rad - 6.0
        xm = (x0 + x1) * 0.5
        ctrl_y = cy - rad * 0.72
        cr.save()
        cr.set_source_rgba(*t["bright"], 0.88)
        cr.set_line_width(2.2)
        cr.move_to(x0, cy - rad * 0.22)
        cr.curve_to(xm - 24.0, ctrl_y, xm + 24.0, ctrl_y, x1, cy - rad * 0.22)
        cr.stroke()
        _draw_arrow_head(cr, x1 + 2.0, cy - rad * 0.22, 0.28, t["bright"], size=7.5)
        draw_glass_callout_pill(cr, xm, ctrl_y - 18.0 * fs, guard, "", tone, font_scale=fs * 0.88)
        cr.restore()

    # 3. Recovery bottom transitions (C1 -> C0, C2 -> C0)
    cr.save()
    t_ok = resolve_tone("ok")
    x_r0 = xs[1] - rad - 4.0
    x_r1 = xs[0] + rad + 6.0
    xm_r = (x_r0 + x_r1) * 0.5
    bot_y = cy + rad * 0.72
    cr.set_source_rgba(*t_ok["bright"], 0.75)
    cr.set_line_width(1.9)
    cr.move_to(x_r0, cy + rad * 0.24)
    cr.curve_to(xm_r + 22.0, bot_y, xm_r - 22.0, bot_y, x_r1, cy + rad * 0.24)
    cr.stroke()
    _draw_arrow_head(cr, x_r1 - 2.0, cy + rad * 0.24, math.pi + 0.28, t_ok["bright"], size=7.0)
    draw_glass_callout_pill(cr, xm_r, bot_y + 16.0 * fs, "VERIFIED? / COMMIT!", "", "ok", font_scale=fs * 0.84)

    # C2 -> C0 reset arc
    cr.new_path()
    cr.set_source_rgba(*OBS_MUTED, 0.55)
    cr.set_line_width(1.4)
    cr.set_dash([5.0, 4.0])
    cr.move_to(xs[2] - rad * 0.35, cy + rad * 0.94)
    cr.curve_to(xs[2] - 40.0, cy + rad + 68.0, xs[0] + 40.0, cy + rad + 68.0, xs[0] + rad * 0.35, cy + rad * 0.94)
    cr.stroke()
    cr.set_dash([])
    _draw_arrow_head(cr, xs[0] + rad * 0.35, cy + rad * 0.94, -2.15, OBS_MUTED, size=6.5)
    draw_glass_callout_pill(cr, xs[1], min(py0 + stage_h - 14.0, cy + rad + 50.0), "CLEAR_LOCK? / RESET!", "", "neutral", font_scale=fs * 0.80)
    cr.restore()

    # 4. State circles (glowing concentric obsidian rings + active live halo)
    for idx, st in enumerate(states[:3]):
        sx = xs[idx]
        tone = str(st.get("tone") or "ok")
        t = resolve_tone(tone)
        is_act = str(st.get("id") or "").upper() == active_id

        cr.save()
        if is_act:
            halo = cairo.RadialGradient(sx, cy, rad * 0.75, sx, cy, rad * 1.48)
            halo.add_color_stop_rgba(0.0, *t["bright"], 0.30)
            halo.add_color_stop_rgba(1.0, *t["bright"], 0.0)
            cr.set_source(halo)
            cr.new_path()
            cr.arc(sx, cy, rad * 1.48, 0.0, 2.0 * math.pi)
            cr.fill()
            cr.new_path()
            cr.arc(sx, cy, rad + 6.5, 0.0, 2.0 * math.pi)
            cr.set_source_rgba(*t["bright"], 0.55)
            cr.set_line_width(1.4)
            cr.set_dash([5.0, 3.0])
            cr.stroke()
            cr.set_dash([])

        cr.new_path()
        cr.arc(sx, cy, rad, 0.0, 2.0 * math.pi)
        bg_g = cairo.RadialGradient(sx, cy - rad * 0.3, 4.0, sx, cy, rad)
        bg_g.add_color_stop_rgba(0.0, *t["mid"], 0.24)
        bg_g.add_color_stop_rgba(1.0, *OBS_CARD, 0.96)
        cr.set_source(bg_g)
        cr.fill_preserve()
        cr.set_source_rgb(*t["bright"])
        cr.set_line_width(2.6 if is_act else 1.8)
        cr.stroke()

        y_off = -9.0 if is_act else -4.0
        draw_text(cr, str(st.get("label") or ""), sx, cy + y_off * fs, size=11.0 * fs, bold=True, color=t["cap"], align="center", valign="middle", mono=True)
        draw_text(cr, str(st.get("sub") or ""), sx, cy + (y_off + 17.0) * fs, size=8.8 * fs, color=OBS_MUTED, align="center", valign="middle")
        if is_act:
            draw_pill_chip(cr, "ACTIVE", sx + 26.0 * fs, cy + rad * 0.54, tone, align="right", font_scale=fs * 0.74)
        cr.restore()

        hit_regions.append({
            "kind": "point",
            "cx": sx,
            "cy": cy,
            "r": rad,
            "title": str(st.get("label") or ""),
            "detail": f"{st.get('sub', '')}" + (" [ACTIVE LIVE STATE]" if is_act else ""),
        })

    # 5. Bottom Synchronous Invariant Dock
    if invariants:
        dock_y = py0 + ph - dock_h - 4.0
        n_inv = len(invariants)
        cell_w = (pw - 24.0 - 10.0 * (n_inv - 1)) / max(1, n_inv)
        for i, inv in enumerate(invariants):
            ix = px0 + 12.0 + i * (cell_w + 10.0)
            rrect(cr, ix, dock_y, cell_w, dock_h, 9.0)
            cr.set_source_rgba(1.0, 1.0, 1.0, 0.03)
            cr.fill_preserve()
            cr.set_source_rgba(1.0, 1.0, 1.0, 0.09)
            cr.set_line_width(0.9)
            cr.stroke()
            draw_text(cr, fit_text(cr, str(inv), cell_w - 16.0, 9.6 * fs, mono=True), ix + cell_w * 0.5, dock_y + dock_h * 0.5, size=9.6 * fs, bold=(i == 0), color=OBS_INK if i == 0 else OBS_MUTED, align="center", valign="middle", mono=True)


def render_plate_epistemic_tiers(
    cr: cairo.Context,
    px0: float,
    py0: float,
    pw: float,
    ph: float,
    dataset: Mapping[str, Any],
    _opts: Mapping[str, Any],
    _pal: Mapping[str, Any],
    hit_regions: list[dict[str, Any]],
    fs: float,
) -> None:
    """Plate 5: 3-Tier Epistemic Honesty Contract (Entry 015) inside Native Graphs."""
    spec = dict(dataset.get("diagram_spec") or {})
    tiers = list(spec.get("tiers") or [])
    active_idx = int(spec.get("active_tier_idx", 1))
    if not tiers:
        return

    pad = 14.0
    gap = 12.0
    n = len(tiers)
    lane_h = max(62.0, (ph - 2.0 * pad - gap * (n - 1)) / n)
    lane_w = pw - 2.0 * pad

    for i, tr in enumerate(tiers):
        ly = py0 + pad + i * (lane_h + gap)
        lx = px0 + pad
        tone = str(tr.get("tone") or "blue")
        t = resolve_tone(tone)
        is_act = (i == active_idx)
        draw_glass_panel(cr, lx, ly, lane_w, lane_h, radius=12.0, accent_left=tone, border_tone=tone if is_act else None)

        # Left code column
        code = str(tr.get("code") or f"TIER {i + 1}")
        gamma = str(tr.get("gamma") or "gamma_ID = 0")
        count = int(tr.get("count") or 0)
        draw_pill_chip(cr, code, lx + 16.0, ly + 22.0 * fs, tone, align="left", font_scale=fs * 0.92)
        draw_text(
            cr,
            fit_text(cr, str(tr.get("title") or ""), lane_w * 0.56, 13.0 * fs, bold=True),
            lx + 96.0 * fs,
            ly + 22.0 * fs,
            size=13.0 * fs,
            bold=True,
            color=OBS_INK,
            valign="middle",
        )

        # Top-right gamma_ID badge & live model count
        rx = lx + lane_w - 14.0
        cnt_lbl = "1 SESSION MODEL" if count == 1 else f"{count} SESSION MODELS"
        w_cnt = draw_pill_chip(cr, cnt_lbl, rx, ly + 22.0 * fs, "neutral", align="right", font_scale=fs * 0.88)
        rx -= w_cnt + 7.0
        draw_pill_chip(cr, gamma.upper(), rx, ly + 22.0 * fs, tone, align="right", font_scale=fs * 0.90)

        # Middle summary
        summary = str(tr.get("summary") or "")
        draw_text(
            cr,
            fit_text(cr, summary, lane_w - 32.0, 10.2 * fs),
            lx + 16.0,
            ly + lane_h * 0.54,
            size=10.2 * fs,
            color=OBS_MUTED,
            valign="middle",
        )

        # Bottom capability pills
        caps = list(tr.get("capabilities") or [])
        cx = lx + 16.0
        cap_y = ly + lane_h - 19.0 * fs
        for cap in caps[:4]:
            cap_str = str(cap)
            cap_tone = "ok" if ("LIVE" in cap_str or "TRUE" in cap_str or "EXACT" in cap_str or "YES" in cap_str) else ("pink" if ("NO" in cap_str or "FALSE" in cap_str) else "blue")
            pw_c = draw_pill_chip(cr, cap_str, cx, cap_y, cap_tone, align="left", font_scale=fs * 0.82)
            cx += pw_c + 8.0

        hit_regions.append({
            "kind": "rect",
            "rect": (lx, ly, lane_w, lane_h),
            "title": f"{code}: {tr.get('title', '')}",
            "detail": f"{gamma} | {count} models | {summary}",
        })


def render_plate_slice_matrix(
    cr: cairo.Context,
    px0: float,
    py0: float,
    pw: float,
    ph: float,
    dataset: Mapping[str, Any],
    _opts: Mapping[str, Any],
    _pal: Mapping[str, Any],
    hit_regions: list[dict[str, Any]],
    fs: float,
) -> None:
    """Plate 6: Synchronized 3-Plane Orthogonal Tomography Matrices inside Native Graphs."""
    spec = dict(dataset.get("diagram_spec") or {})
    planes = list(spec.get("planes") or [])
    if not planes:
        return

    pad = 12.0
    gap = 14.0
    scale_bar_h = 30.0 * fs
    avail_h = max(130.0, ph - 2.0 * pad - scale_bar_h - 8.0)
    card_w = (pw - 2.0 * pad - gap * (len(planes) - 1)) / max(1, len(planes))

    for i, pl in enumerate(planes[:3]):
        cx = px0 + pad + i * (card_w + gap)
        cy = py0 + pad
        tone = str(pl.get("tone") or SERIES_TONE_ORDER[i])
        t = resolve_tone(tone)
        draw_glass_panel(cr, cx, cy, card_w, avail_h, radius=11.0, border_tone=tone)

        # Plane header
        draw_pill_chip(cr, str(pl.get("tag") or f"PLANE {i + 1}"), cx + 11.0, cy + 19.0 * fs, tone, align="left", font_scale=fs * 0.85)
        draw_text(
            cr,
            fit_text(cr, str(pl.get("title") or ""), card_w - 22.0, 9.8 * fs, bold=True),
            cx + 11.0,
            cy + 38.0 * fs,
            size=9.8 * fs,
            bold=True,
            color=OBS_INK,
        )

        # Square 16x16 live heatmap viewport
        hdr_h = 46.0 * fs
        foot_h = 24.0 * fs
        hm_side = min(card_w - 24.0, max(60.0, avail_h - hdr_h - foot_h - 6.0))
        hm_x = cx + (card_w - hm_side) * 0.5
        hm_y = cy + hdr_h + max(0.0, (avail_h - hdr_h - foot_h - hm_side) * 0.5)

        rrect(cr, hm_x - 2.0, hm_y - 2.0, hm_side + 4.0, hm_side + 4.0, 5.0)
        cr.set_source_rgb(0.016, 0.022, 0.038)
        cr.fill_preserve()
        cr.set_source_rgba(*t["bright"], 0.35)
        cr.set_line_width(1.0)
        cr.stroke()

        grid = pl.get("grid") or []
        rows = len(grid)
        cols = len(grid[0]) if rows > 0 else 0
        if rows > 0 and cols > 0:
            cw = hm_side / cols
            ch = hm_side / rows
            cell_gap = 0.8 if cw >= 6.0 else 0.3
            for r in range(rows):
                for c in range(cols):
                    val = float(grid[r][c])
                    cr.set_source_rgb(*_optical_ramp_rgb(val))
                    cr.rectangle(hm_x + c * cw + cell_gap * 0.5, hm_y + r * ch + cell_gap * 0.5, max(1.0, cw - cell_gap), max(1.0, ch - cell_gap))
                    cr.fill()

            # Crosshair reticle (Gold specular)
            cu = max(0.0, min(1.0, float(pl.get("cross_u", 0.5))))
            cv = max(0.0, min(1.0, float(pl.get("cross_v", 0.5))))
            rx_line = hm_x + cu * hm_side
            ry_line = hm_y + cv * hm_side
            cr.save()
            cr.set_source_rgba(0.992, 0.843, 0.400, 0.78)
            cr.set_line_width(1.0)
            cr.move_to(rx_line, hm_y)
            cr.line_to(rx_line, hm_y + hm_side)
            cr.move_to(hm_x, ry_line)
            cr.line_to(hm_x + hm_side, ry_line)
            cr.stroke()

            # Optional Coronal tau threshold line (Pink dashed)
            if pl.get("tau_u") is not None:
                tu = max(0.05, min(0.95, float(pl["tau_u"])))
                tx_tau = hm_x + tu * hm_side
                cr.set_source_rgba(*OPTICAL_TONES["pink"]["bright"], 0.92)
                cr.set_line_width(1.4)
                cr.set_dash([4.0, 3.0])
                cr.move_to(tx_tau, hm_y)
                cr.line_to(tx_tau, hm_y + hm_side)
                cr.stroke()
            cr.restore()

        # Axis footer label
        draw_text(
            cr,
            fit_text(cr, str(pl.get("axes") or ""), card_w - 20.0, 8.5 * fs, mono=True),
            cx + card_w * 0.5,
            cy + avail_h - 10.0 * fs,
            size=8.5 * fs,
            color=OBS_MUTED,
            align="center",
            mono=True,
        )

        hit_regions.append({
            "kind": "rect",
            "rect": (cx, cy, card_w, avail_h),
            "title": f"{pl.get('tag', '')} · {pl.get('title', '')}",
            "detail": f"{pl.get('axes', '')} | source={pl.get('source', '')}",
        })

    # Shared Optical Color Scale Legend Bar at bottom
    bar_y = py0 + pad + avail_h + 12.0
    bar_w = min(460.0, pw * 0.58)
    bar_x = px0 + (pw - bar_w) * 0.5
    grad = cairo.LinearGradient(bar_x, bar_y, bar_x + bar_w, bar_y)
    for stop in (0.0, 0.25, 0.5, 0.75, 0.9, 1.0):
        grad.add_color_stop_rgb(stop, *_optical_ramp_rgb(stop))
    rrect(cr, bar_x, bar_y, bar_w, 8.0, 4.0)
    cr.set_source(grad)
    cr.fill()
    draw_text(cr, "0.00 (Obsidian Floor)", bar_x - 8.0, bar_y + 4.0, size=8.4 * fs, color=OBS_MUTED, align="right", valign="middle", mono=True)
    draw_text(cr, "1.00 (Peak Activation / Mass)", bar_x + bar_w + 8.0, bar_y + 4.0, size=8.4 * fs, color=OPTICAL_TONES["pink"]["text"], align="left", valign="middle", mono=True)


# ---------------------------------------------------------------------------
# Reusable Obsidian Optical Studio Mark Primitives (All 19 Chart Types & Canvases)
# ---------------------------------------------------------------------------


def draw_optical_spectrum_bar(cr: cairo.Context, x: float, y: float, w: float, h: float = 3.0) -> None:
    """Draw the signature Nuclide Research Blue -> Silver -> Pink optical spectrum hairline."""
    cr.save()
    spec_g = cairo.LinearGradient(x, y, x + w, y)
    spec_g.add_color_stop_rgb(0.00, 0.114, 0.306, 0.847)   # #1D4ED8
    spec_g.add_color_stop_rgb(0.32, 0.376, 0.647, 0.980)   # #60A5FA
    spec_g.add_color_stop_rgba(0.50, 0.886, 0.910, 0.941, 0.82)
    spec_g.add_color_stop_rgb(0.68, 0.957, 0.447, 0.714)   # #F472B6
    spec_g.add_color_stop_rgb(1.00, 0.925, 0.282, 0.600)   # #EC4899
    cr.set_source(spec_g)
    cr.rectangle(x, y, max(1.0, w), max(1.0, h))
    cr.fill()
    cr.restore()


def draw_optical_node(
    cr: cairo.Context,
    x: float,
    y: float,
    radius: float,
    series_idx: int,
    tone_or_idx: str | int,
    *,
    halo: bool = False,
) -> None:
    """Draw a luminous optical data node with crisp white specular rim and optional bloom."""
    t = resolve_tone(tone_or_idx)
    shape = series_idx % 4
    cr.save()
    if halo:
        cr.new_path()
        g = cairo.RadialGradient(x, y, radius * 0.4, x, y, radius * 3.1)
        g.add_color_stop_rgba(0.0, *t["bright"], 0.34)
        g.add_color_stop_rgba(1.0, *t["bright"], 0.0)
        cr.set_source(g)
        cr.arc(x, y, radius * 3.1, 0.0, 2.0 * math.pi)
        cr.fill()
    cr.new_path()
    if shape == 0:
        cr.arc(x, y, radius, 0.0, 2.0 * math.pi)
    elif shape == 1:
        cr.rectangle(x - radius * 0.86, y - radius * 0.86, radius * 1.72, radius * 1.72)
    elif shape == 2:
        cr.move_to(x, y - radius * 1.18)
        cr.line_to(x + radius * 1.18, y)
        cr.line_to(x, y + radius * 1.18)
        cr.line_to(x - radius * 1.18, y)
        cr.close_path()
    else:
        cr.move_to(x, y - radius * 1.18)
        cr.line_to(x + radius * 1.08, y + radius * 0.94)
        cr.line_to(x - radius * 1.08, y + radius * 0.94)
        cr.close_path()
    cr.set_source_rgb(*t["bright"])
    cr.fill_preserve()
    cr.set_source_rgba(0.985, 0.992, 1.0, 0.95)
    cr.set_line_width(1.6)
    cr.stroke()
    cr.restore()


def draw_optical_line_series(
    cr: cairo.Context,
    pts_opt: Sequence[tuple[float, float] | None],
    tone_or_idx: str | int,
    *,
    line_width: float = 2.4,
    fill_y_base: float | None = None,
    fill_y_top: float | None = None,
    fill_alpha: float = 0.22,
    step_mode: bool = False,
    step_tail_w: float = 0.0,
) -> None:
    """Draw a luminous optical polyline or staircase with outer glow aura and optional vertical under-fill."""
    t = resolve_tone(tone_or_idx)
    # Split into contiguous non-None segments
    runs: list[list[tuple[float, float]]] = []
    cur: list[tuple[float, float]] = []
    for pt in pts_opt:
        if pt is None:
            if cur:
                runs.append(cur)
                cur = []
        else:
            cur.append((float(pt[0]), float(pt[1])))
    if cur:
        runs.append(cur)
    if not runs:
        return

    def _trace_run(run: list[tuple[float, float]]) -> None:
        cr.new_path()
        cr.move_to(run[0][0], run[0][1])
        if step_mode:
            for idx in range(1, len(run)):
                cr.line_to(run[idx][0], run[idx - 1][1])
                cr.line_to(run[idx][0], run[idx][1])
            if step_tail_w > 0.0:
                cr.line_to(run[-1][0] + step_tail_w, run[-1][1])
        else:
            for xk, yk in run[1:]:
                cr.line_to(xk, yk)

    cr.save()
    cr.set_line_join(cairo.LINE_JOIN_ROUND)
    cr.set_line_cap(cairo.LINE_CAP_ROUND)
    for run in runs:
        if fill_y_base is not None and (len(run) >= 2 or (step_mode and step_tail_w > 0.0)):
            top_y = min(p[1] for p in run) if fill_y_top is None else float(fill_y_top)
            end_x = (run[-1][0] + step_tail_w) if (step_mode and step_tail_w > 0.0) else run[-1][0]
            _trace_run(run)
            cr.line_to(end_x, float(fill_y_base))
            cr.line_to(run[0][0], float(fill_y_base))
            cr.close_path()
            g = cairo.LinearGradient(0.0, top_y, 0.0, float(fill_y_base))
            g.add_color_stop_rgba(0.0, *t["bright"], fill_alpha)
            g.add_color_stop_rgba(0.55, *t["mid"], fill_alpha * 0.42)
            g.add_color_stop_rgba(1.0, *t["dark"], 0.01)
            cr.set_source(g)
            cr.fill()

        if len(run) >= 2 or (step_mode and step_tail_w > 0.0):
            # Soft ambient optical glow
            _trace_run(run)
            cr.set_source_rgba(*t["bright"], 0.22)
            cr.set_line_width(line_width + 4.0)
            cr.stroke()
            # Core bright luminous stroke
            _trace_run(run)
            cr.set_source_rgb(*t["bright"])
            cr.set_line_width(line_width)
            cr.stroke()
    cr.restore()


def draw_optical_area_band(
    cr: cairo.Context,
    top_pts: Sequence[tuple[float, float]],
    bot_pts: Sequence[tuple[float, float]],
    tone_or_idx: str | int,
    *,
    stacked: bool = False,
) -> None:
    """Draw a translucent vertical-gradient optical area ribbon with luminous top ridge."""
    if not top_pts or not bot_pts:
        return
    t = resolve_tone(tone_or_idx)
    y_hi = min(p[1] for p in top_pts)
    y_lo = max(p[1] for p in bot_pts)
    cr.save()
    cr.new_path()
    cr.move_to(top_pts[0][0], top_pts[0][1])
    for xk, yk in top_pts[1:]:
        cr.line_to(xk, yk)
    for xk, yk in reversed(bot_pts):
        cr.line_to(xk, yk)
    cr.close_path()

    g = cairo.LinearGradient(0.0, y_hi, 0.0, max(y_hi + 2.0, y_lo))
    g.add_color_stop_rgba(0.0, *t["bright"], 0.56 if stacked else 0.42)
    g.add_color_stop_rgba(0.50, *t["mid"], 0.34 if stacked else 0.20)
    g.add_color_stop_rgba(1.0, *t["dark"], 0.16 if stacked else 0.03)
    cr.set_source(g)
    cr.fill()

    if len(top_pts) >= 2:
        cr.set_line_join(cairo.LINE_JOIN_ROUND)
        cr.set_line_cap(cairo.LINE_CAP_ROUND)
        cr.new_path()
        cr.move_to(top_pts[0][0], top_pts[0][1])
        for xk, yk in top_pts[1:]:
            cr.line_to(xk, yk)
        cr.set_source_rgba(*t["bright"], 0.26)
        cr.set_line_width(5.6)
        cr.stroke()

        cr.new_path()
        cr.move_to(top_pts[0][0], top_pts[0][1])
        for xk, yk in top_pts[1:]:
            cr.line_to(xk, yk)
        cr.set_source_rgb(*t["bright"])
        cr.set_line_width(2.2)
        cr.stroke()
    cr.restore()


def draw_optical_stick_impulse(
    cr: cairo.Context,
    x: float,
    y_base: float,
    y_tip: float,
    tone_or_idx: str | int,
    *,
    highlight: bool = True,
    series_idx: int = 0,
) -> None:
    """Draw a glowing vertical optical impulse stem with radiant head orb."""
    t = resolve_tone(tone_or_idx)
    cr.save()
    cr.set_line_cap(cairo.LINE_CAP_ROUND)
    if highlight:
        cr.new_path()
        cr.set_source_rgba(*t["bright"], 0.22)
        cr.set_line_width(7.0)
        cr.move_to(x, y_base)
        cr.line_to(x, y_tip)
        cr.stroke()
    g = cairo.LinearGradient(x, y_base, x, y_tip)
    g.add_color_stop_rgba(0.0, *t["dark"], 0.55)
    g.add_color_stop_rgba(0.60, *t["mid"], 0.92)
    g.add_color_stop_rgba(1.0, *t["bright"], 0.99)
    cr.new_path()
    cr.set_source(g)
    cr.set_line_width(2.8 if highlight else 1.8)
    cr.move_to(x, y_base)
    cr.line_to(x, y_tip)
    cr.stroke()
    cr.restore()
    draw_optical_node(cr, x, y_tip, 4.8 if highlight else 3.8, series_idx, tone_or_idx, halo=highlight)


def draw_optical_pie_wedge(
    cr: cairo.Context,
    cx: float,
    cy: float,
    r: float,
    a0: float,
    a1: float,
    tilt: float,
    tone_or_idx: str | int,
    *,
    inner_r: float = 0.0,
) -> None:
    """Draw a luminous radial-gradient Obsidian Optical pie/donut wedge with specular rim."""
    t = resolve_tone(tone_or_idx)
    cr.save()
    cr.new_path()
    cr.save()
    cr.translate(cx, cy)
    cr.scale(1.0, tilt)
    if inner_r > 1.0:
        cr.arc(0.0, 0.0, r, a0, a1)
        cr.arc_negative(0.0, 0.0, inner_r, a1, a0)
        cr.close_path()
    else:
        cr.move_to(0.0, 0.0)
        cr.arc(0.0, 0.0, r, a0, a1)
        cr.close_path()
    rg = cairo.RadialGradient(0.0, 0.0, max(1.0, inner_r * 0.7), 0.0, 0.0, r)
    rg.add_color_stop_rgba(0.0, *t["dark"], 0.88)
    rg.add_color_stop_rgba(0.58, *t["mid"], 0.94)
    rg.add_color_stop_rgba(1.0, *t["bright"], 0.98)
    cr.set_source(rg)
    cr.fill_preserve()
    cr.restore()

    # Crisp obsidian separator stroke
    cr.set_source_rgb(*OBS_STAGE)
    cr.set_line_width(2.0)
    cr.stroke()

    # Outer luminous specular rim highlight
    cr.save()
    cr.new_path()
    cr.translate(cx, cy)
    cr.scale(1.0, tilt)
    cr.arc(0.0, 0.0, r - 0.8, a0 + 0.015, max(a0 + 0.02, a1 - 0.015))
    cr.restore()
    cr.set_source_rgba(*t["cap"], 0.80)
    cr.set_line_width(1.6)
    cr.stroke()
    cr.restore()


def draw_optical_3d_prism(
    cr: cairo.Context,
    x: float,
    y: float,
    w: float,
    h: float,
    dx: float,
    dy: float,
    tone_or_idx: str | int,
) -> None:
    """Draw a sleek Obsidian Optical isometric prism (luminous gradient front, specular top, deep bevel)."""
    h = max(2.0, float(h))
    t = resolve_tone(tone_or_idx)
    cr.save()
    # Right side bevel (deep luminous gradient)
    cr.new_path()
    cr.move_to(x + w, y)
    cr.line_to(x + w + dx, y - dy)
    cr.line_to(x + w + dx, y + h - dy)
    cr.line_to(x + w, y + h)
    cr.close_path()
    rg = cairo.LinearGradient(x + w, y, x + w, y + h)
    rg.add_color_stop_rgba(0.0, *t["mid"], 0.78)
    rg.add_color_stop_rgba(1.0, *t["dark"], 0.50)
    cr.set_source(rg)
    cr.fill_preserve()
    cr.set_source_rgba(*t["bright"], 0.28)
    cr.set_line_width(0.8)
    cr.stroke()

    # Top specular cap
    cr.new_path()
    cr.move_to(x, y)
    cr.line_to(x + dx, y - dy)
    cr.line_to(x + w + dx, y - dy)
    cr.line_to(x + w, y)
    cr.close_path()
    tg = cairo.LinearGradient(x, y, x + w + dx, y - dy)
    tg.add_color_stop_rgba(0.0, *t["bright"], 0.96)
    tg.add_color_stop_rgba(1.0, *t["cap"], 0.92)
    cr.set_source(tg)
    cr.fill_preserve()
    cr.set_source_rgba(*t["cap"], 0.70)
    cr.set_line_width(0.85)
    cr.stroke()

    # Front luminous vertical gradient face
    cr.new_path()
    cr.rectangle(x, y, w, h)
    fg = cairo.LinearGradient(x, y, x, y + h)
    fg.add_color_stop_rgba(0.0, *t["bright"], 0.95)
    fg.add_color_stop_rgba(0.48, *t["mid"], 0.88)
    fg.add_color_stop_rgba(1.0, *t["dark"], 0.44)
    cr.set_source(fg)
    cr.fill_preserve()
    cr.set_source_rgba(*t["bright"], 0.42)
    cr.set_line_width(0.85)
    cr.stroke()
    cr.restore()


def draw_optical_glyph_unit(
    cr: cairo.Context,
    x: float,
    y: float,
    sz: float,
    tone_or_idx: str | int,
) -> None:
    """Draw a luminous Obsidian Optical ISOTYPE unit tile (crisp rounded bezel + specular cap)."""
    t = resolve_tone(tone_or_idx)
    cr.save()
    rrect(cr, x + sz * 0.08, y + sz * 0.08, sz * 0.84, sz * 0.84, max(2.2, sz * 0.22))
    g = cairo.LinearGradient(x, y, x, y + sz)
    g.add_color_stop_rgba(0.0, *t["bright"], 0.96)
    g.add_color_stop_rgba(0.55, *t["mid"], 0.88)
    g.add_color_stop_rgba(1.0, *t["dark"], 0.65)
    cr.set_source(g)
    cr.fill_preserve()
    cr.set_source_rgba(*t["cap"], 0.55)
    cr.set_line_width(0.8)
    cr.stroke()

    # Inner dark optical aperture dot/bar
    rrect(cr, x + sz * 0.28, y + sz * 0.28, sz * 0.44, sz * 0.30, max(1.0, sz * 0.08))
    cr.set_source_rgba(*OBS_BG, 0.80)
    cr.fill()
    # Specular top hairline
    cr.set_source_rgba(*t["cap"], 0.88)
    cr.rectangle(x + sz * 0.22, y + sz * 0.13, sz * 0.56, max(1.0, sz * 0.09))
    cr.fill()
    cr.restore()


def draw_optical_map_tile(
    cr: cairo.Context,
    rx: float,
    ry: float,
    rw: float,
    rh: float,
    tone_or_idx: str | int,
    *,
    band_frac: float = 0.5,
    has_data: bool = True,
) -> None:
    """Draw a frosted Obsidian Optical choropleth territory card with top specular accent bar."""
    t = resolve_tone(tone_or_idx)
    cr.save()
    rrect(cr, rx, ry, rw, rh, 11.0)
    if not has_data:
        cr.set_source_rgba(OBS_CARD[0], OBS_CARD[1], OBS_CARD[2], 0.72)
        cr.fill_preserve()
        cr.set_source_rgba(1.0, 1.0, 1.0, 0.10)
        cr.set_line_width(1.0)
        cr.set_dash([4.0, 3.0])
        cr.stroke()
        cr.restore()
        return

    # Frosted obsidian card tinted cleanly with the band's optical tone
    intensity = 0.16 + 0.28 * max(0.0, min(1.0, band_frac))
    g = cairo.LinearGradient(rx, ry, rx, ry + rh)
    g.add_color_stop_rgba(0.0, t["mid"][0] * 0.48 + OBS_CARD[0] * 0.52, t["mid"][1] * 0.48 + OBS_CARD[1] * 0.52, t["mid"][2] * 0.48 + OBS_CARD[2] * 0.52, 0.94)
    g.add_color_stop_rgba(1.0, t["dark"][0] * 0.55 + OBS_BG[0] * 0.45, t["dark"][1] * 0.55 + OBS_BG[1] * 0.45, t["dark"][2] * 0.55 + OBS_BG[2] * 0.45, 0.96)
    cr.set_source(g)
    cr.fill_preserve()

    # Subtle internal optical glow
    rg = cairo.RadialGradient(rx + rw * 0.5, ry + rh * 0.30, 4.0, rx + rw * 0.5, ry + rh * 0.45, max(rw, rh) * 0.72)
    rg.add_color_stop_rgba(0.0, *t["bright"], intensity)
    rg.add_color_stop_rgba(1.0, *t["dark"], 0.0)
    cr.set_source(rg)
    cr.fill_preserve()

    cr.set_source_rgba(*t["bright"], 0.56)
    cr.set_line_width(1.15)
    cr.stroke()

    # Clipped top optical accent rim
    cr.save()
    rrect(cr, rx, ry, rw, rh, 11.0)
    cr.clip()
    cr.set_source_rgb(*t["bright"])
    cr.rectangle(rx, ry, rw, 3.2)
    cr.fill()
    cr.restore()
    cr.restore()


# ---------------------------------------------------------------------------
# Statistical Precision Optical Overlays (Wilke Ch. 14 & 16 Standard)
# ---------------------------------------------------------------------------


def draw_optical_ci_whisker(
    cr: cairo.Context,
    anchor: float,
    lo_px: float,
    hi_px: float,
    *,
    vertical: bool = True,
    cap_half: float = 5.0,
    tone: str = "neutral",
) -> None:
    """Draw a high-contrast Obsidian Optical I-beam 95% CI whisker (dark halo + luminous silver ink)."""
    if abs(hi_px - lo_px) < 1.5:
        return
    t = resolve_tone(tone)
    ink = (0.953, 0.969, 0.988) if tone == "neutral" else t["cap"]
    cr.save()
    cr.set_line_cap(cairo.LINE_CAP_ROUND)
    for lw, rgba in ((3.4, (OBS_BG[0], OBS_BG[1], OBS_BG[2], 0.78)), (1.45, (ink[0], ink[1], ink[2], 0.92))):
        cr.set_source_rgba(*rgba)
        cr.set_line_width(lw)
        cr.new_path()
        if vertical:
            cr.move_to(anchor, lo_px)
            cr.line_to(anchor, hi_px)
            cr.move_to(anchor - cap_half, lo_px)
            cr.line_to(anchor + cap_half, lo_px)
            cr.move_to(anchor - cap_half, hi_px)
            cr.line_to(anchor + cap_half, hi_px)
        else:
            cr.move_to(lo_px, anchor)
            cr.line_to(hi_px, anchor)
            cr.move_to(lo_px, anchor - cap_half)
            cr.line_to(lo_px, anchor + cap_half)
            cr.move_to(hi_px, anchor - cap_half)
            cr.line_to(hi_px, anchor + cap_half)
        cr.stroke()
    cr.restore()


def draw_optical_confidence_band(
    cr: cairo.Context,
    upper_pts: Sequence[tuple[float, float]],
    lower_pts: Sequence[tuple[float, float]],
    tone_or_idx: str | int = "blue",
    *,
    fill_alpha: float = 0.14,
) -> None:
    """Draw a smooth translucent 95% OLS confidence ribbon with whisper-thin optical boundary lines."""
    if len(upper_pts) < 2 or len(lower_pts) < 2:
        return
    t = resolve_tone(tone_or_idx)
    cr.save()
    cr.new_path()
    cr.move_to(upper_pts[0][0], upper_pts[0][1])
    for xk, yk in upper_pts[1:]:
        cr.line_to(xk, yk)
    for xk, yk in reversed(lower_pts):
        cr.line_to(xk, yk)
    cr.close_path()
    cr.set_source_rgba(*t["bright"], fill_alpha)
    cr.fill()

    cr.set_source_rgba(*t["bright"], 0.34)
    cr.set_line_width(0.95)
    cr.set_dash([3.5, 3.0])
    for edge in (upper_pts, lower_pts):
        cr.new_path()
        cr.move_to(edge[0][0], edge[0][1])
        for xk, yk in edge[1:]:
            cr.line_to(xk, yk)
        cr.stroke()
    cr.restore()


def draw_optical_robust_line(
    cr: cairo.Context,
    x0: float,
    y0: float,
    x1: float,
    y1: float,
    *,
    tone: str = "ok",
) -> None:
    """Draw a crisp dashed Theil-Sen robust regression trendline with subtle luminous halo."""
    t = resolve_tone(tone)
    cr.save()
    cr.set_line_cap(cairo.LINE_CAP_ROUND)
    cr.set_source_rgba(*t["bright"], 0.18)
    cr.set_line_width(4.8)
    cr.move_to(x0, y0)
    cr.line_to(x1, y1)
    cr.stroke()

    cr.set_source_rgba(*t["bright"], 0.92)
    cr.set_line_width(1.9)
    cr.set_dash([6.0, 4.0])
    cr.move_to(x0, y0)
    cr.line_to(x1, y1)
    cr.stroke()
    cr.restore()


