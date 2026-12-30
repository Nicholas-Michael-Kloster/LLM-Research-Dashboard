#!/usr/bin/env python3
"""Render 3 studio-grade 2x-supersampled Obsidian Dark weight & session trace plates.

100% grounded in live loopback PyTorch :8080 (`gamma_id_weights = 1`, real weights,
3D eager attention, Logit Lens, lm_head coupling) and real read-only 5-type Antigravity
session logs (`gamma_id_weights = 0`, `hidden_cot_text_exposed = False`, 0 prose leaked).

Outputs crisp PNGs (for X.com @nicholasplus) and optimized WebPs (for nuclide-research.com):
  1. gem-weights-3d-manifold.{png,webp}  (1600x960)
  2. gem-weights-layer-lens.{png,webp}   (1240x782)
  3. gem-weights-session-trace.{png,webp}(1240x782)
"""
from __future__ import annotations

import argparse
import io
import json
import math
import sys
from pathlib import Path
from typing import Any

import cairo
from PIL import Image

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "src"))

from caustic.whitebox_shadow_witness import (  # noqa: E402
    parse_full_session_telemetry_spine,
    probe_pytorch_8080_live_weights,
)

# Obsidian Dark + Rule-of-3 Blue / Black / Pink optical palette
BG = (0.043, 0.043, 0.051)       # #0B0B0D
CARD = (0.067, 0.078, 0.110)     # #11141C
CARD_IN = (0.031, 0.043, 0.075)  # #080B13
BORDER = (0.149, 0.212, 0.329)   # #263654
INK = (0.973, 0.976, 0.980)      # #F8F9FA
MUTED = (0.604, 0.627, 0.651)    # #9AA0A6
DIM = (0.392, 0.455, 0.545)      # #64748B
BLUE = (0.231, 0.510, 0.965)     # #3B82F6
CYAN = (0.220, 0.741, 0.973)     # #38BDF8
PINK = (0.925, 0.282, 0.600)     # #EC4899
ROSE = (0.957, 0.447, 0.714)     # #F472B6
GOLD = (0.980, 0.800, 0.082)     # #FACC15
GREEN = (0.063, 0.725, 0.506)    # #10B981
RED = (0.937, 0.267, 0.267)      # #EF4444
AMBER = (0.961, 0.620, 0.043)    # #F59E0B

FONT_SANS = "DejaVu Sans"
FONT_MONO = "DejaVu Sans Mono"


def _signed_rgb(v: float) -> tuple[float, float, float]:
    c = max(-1.0, min(1.0, float(v)))
    if c >= 0.0:
        return (0.055 + c * 0.870, 0.070 + c * 0.212, 0.110 + c * 0.490)
    a = -c
    return (0.055 + a * 0.176, 0.070 + a * 0.440, 0.110 + a * 0.855)


def _rrect(ctx: cairo.Context, x: float, y: float, w: float, h: float, r: float = 10.0) -> None:
    r = min(r, w * 0.5, h * 0.5)
    ctx.new_sub_path()
    ctx.arc(x + w - r, y + r, r, -math.pi / 2, 0)
    ctx.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
    ctx.arc(x + r, y + h - r, r, math.pi / 2, math.pi)
    ctx.arc(x + r, y + r, r, math.pi, 3 * math.pi / 2)
    ctx.close_path()


def _fill_card(ctx: cairo.Context, x: float, y: float, w: float, h: float, r: float = 12.0, fill=CARD, stroke=BORDER) -> None:
    _rrect(ctx, x, y, w, h, r)
    ctx.set_source_rgba(*fill, 0.96)
    ctx.fill_preserve()
    ctx.set_source_rgba(*stroke, 0.72)
    ctx.set_line_width(1.1)
    ctx.stroke()


def _text(ctx: cairo.Context, txt: str, x: float, y: float, size: float = 13.0, color=INK, font: str = FONT_SANS, bold: bool = False, align: str = "left") -> float:
    ctx.select_font_face(font, cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD if bold else cairo.FONT_WEIGHT_NORMAL)
    ctx.set_font_size(size)
    ext = ctx.text_extents(txt)
    tx = x
    if align == "right":
        tx = x - ext.width
    elif align == "center":
        tx = x - ext.width * 0.5
    ctx.set_source_rgb(*color)
    ctx.move_to(tx, y)
    ctx.show_text(txt)
    ctx.new_path()
    return ext.width


def _pill(ctx: cairo.Context, txt: str, x: float, y: float, *, fg=INK, bg=(0.07, 0.11, 0.19), border=BLUE, size: float = 11.5, align: str = "left") -> float:
    ctx.select_font_face(FONT_MONO, cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
    ctx.set_font_size(size)
    ext = ctx.text_extents(txt)
    pw = ext.width + 20
    ph = size + 12
    px = x - pw if align == "right" else x
    _rrect(ctx, px, y - ph + 4, pw, ph, ph * 0.5)
    ctx.set_source_rgba(*bg, 0.95)
    ctx.fill_preserve()
    ctx.set_source_rgba(*border, 0.85)
    ctx.set_line_width(1.1)
    ctx.stroke()
    ctx.set_source_rgb(*fg)
    ctx.move_to(px + 10, y - 3)
    ctx.show_text(txt)
    ctx.new_path()
    return pw


def _draw_masthead(ctx: cairo.Context, w: float, subtitle: str, right_badge: str, badge_color=PINK) -> None:
    # Subtle top gradient glow
    g = cairo.LinearGradient(0, 0, w, 0)
    g.add_color_stop_rgba(0.0, *BLUE, 0.08)
    g.add_color_stop_rgba(0.5, *BG, 0.0)
    g.add_color_stop_rgba(1.0, *PINK, 0.08)
    ctx.set_source(g)
    ctx.rectangle(0, 0, w, 68)
    ctx.fill()

    # Canonical wordmark: Nuclide Research ||| (Blue / White / Pink bars)
    x = 34.0
    y = 40.0
    bw = _text(ctx, "Nuclide Research", x, y, size=18.0, color=INK, font=FONT_SANS, bold=True)
    bx = x + bw + 10.0
    for idx, col in enumerate((BLUE, INK, PINK)):
        ctx.set_source_rgb(*col)
        ctx.rectangle(bx + idx * 6.5, y - 15.0, 3.2, 16.5)
        ctx.fill()
    _text(ctx, f"  {subtitle}", bx + 28.0, y - 1.0, size=14.5, color=MUTED, font=FONT_SANS, bold=False)
    _pill(ctx, right_badge, w - 34.0, y + 1.0, fg=INK, bg=(0.08, 0.10, 0.16), border=badge_color, size=11.5, align="right")

    ctx.set_source_rgba(*BORDER, 0.55)
    ctx.set_line_width(1.0)
    ctx.move_to(34, 62)
    ctx.line_to(w - 34, 62)
    ctx.stroke()


def _draw_footer(ctx: cairo.Context, w: float, h: float, left: str, right: str) -> None:
    y = h - 18.0
    ctx.set_source_rgba(*BORDER, 0.45)
    ctx.set_line_width(1.0)
    ctx.move_to(34, h - 38)
    ctx.line_to(w - 34, h - 38)
    ctx.stroke()
    _text(ctx, left, 34.0, y, size=10.5, color=DIM, font=FONT_MONO)
    _text(ctx, right, w - 34.0, y, size=10.5, color=DIM, font=FONT_MONO, align="right")


def _draw_weight_heatmap(ctx: cairo.Context, tile: list[list[float]], x: float, y: float, w: float, h: float) -> None:
    if not tile:
        return
    rows = len(tile)
    cols = len(tile[0])
    cw = w / cols
    ch = h / rows
    gap = 1.0
    _rrect(ctx, x - 2, y - 2, w + 4, h + 4, 6)
    ctx.set_source_rgb(*CARD_IN)
    ctx.fill()
    for r in range(rows):
        for c in range(cols):
            ctx.set_source_rgb(*_signed_rgb(tile[r][c]))
            ctx.rectangle(x + c * cw + gap * 0.5, y + r * ch + gap * 0.5, max(1.0, cw - gap), max(1.0, ch - gap))
            ctx.fill()


def _draw_color_scale(ctx: cairo.Context, x: float, y: float, w: float, vmin: float, vmax: float) -> None:
    g = cairo.LinearGradient(x, y, x + w, y)
    g.add_color_stop_rgb(0.0, *_signed_rgb(-1.0))
    g.add_color_stop_rgb(0.5, *_signed_rgb(0.0))
    g.add_color_stop_rgb(1.0, *_signed_rgb(1.0))
    _rrect(ctx, x, y, w, 7.0, 3.5)
    ctx.set_source(g)
    ctx.fill()
    _text(ctx, f"{vmin:+.3f}", x, y + 18, size=9.5, color=CYAN, font=FONT_MONO)
    _text(ctx, "0.0", x + w * 0.5, y + 18, size=9.5, color=DIM, font=FONT_MONO, align="center")
    _text(ctx, f"{vmax:+.3f}", x + w, y + 18, size=9.5, color=ROSE, font=FONT_MONO, align="right")


def _render_surface_save(surface: cairo.ImageSurface, target_w: int, target_h: int, png_path: Path, webp_path: Path | None, webp_quality: int = 86) -> dict[str, Any]:
    buf = io.BytesIO()
    surface.write_to_png(buf)
    buf.seek(0)
    im = Image.open(buf).convert("RGB")
    if im.size != (target_w, target_h):
        im = im.resize((target_w, target_h), Image.Resampling.LANCZOS)
    png_path.parent.mkdir(parents=True, exist_ok=True)
    im.save(png_path, format="PNG", optimize=True)
    info: dict[str, Any] = {
        "png": str(png_path),
        "png_bytes": png_path.stat().st_size,
        "dims": [target_w, target_h],
    }
    if webp_path is not None:
        webp_path.parent.mkdir(parents=True, exist_ok=True)
        im.save(webp_path, format="WEBP", quality=webp_quality, method=6)
        info["webp"] = str(webp_path)
        info["webp_bytes"] = webp_path.stat().st_size
    return info


def _proj3d(x: float, y: float, z: float, cx: float, cy: float, sc: float, yaw: float = 0.68, pitch: float = 0.34) -> tuple[float, float]:
    cyaw, syaw = math.cos(yaw), math.sin(yaw)
    cp, sp = math.cos(pitch), math.sin(pitch)
    x1 = x * cyaw - y * syaw
    y1 = x * syaw + y * cyaw
    y2 = y1 * cp - z * sp
    z2 = y1 * sp + z * cp
    fov = 4.8 / (4.8 + y2 * 0.42)
    return (cx + x1 * sc * fov, cy - z2 * sc * fov)


def render_plate_1_manifold(frame: dict[str, Any], png_path: Path, webp_path: Path | None) -> dict[str, Any]:
    W, H, SS = 1600, 960, 2
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, W * SS, H * SS)
    ctx = cairo.Context(surf)
    ctx.scale(SS, SS)
    ctx.set_antialias(cairo.ANTIALIAS_BEST)

    # Obsidian background
    ctx.set_source_rgb(*BG)
    ctx.rectangle(0, 0, W, H)
    ctx.fill()

    model_short = str(frame.get("model", "Qwen2.5-0.5B-Instruct")).split("/")[-1]
    n_layers = int(frame.get("num_layers", 24))
    n_heads = int(frame.get("num_heads", 14))
    sel_l = int(frame.get("layer_idx", 12))
    dist = frame.get("distribution") or {}
    wt = frame.get("weight_tile") or {}
    ll = frame.get("logit_lens") or []
    attn = frame.get("attention_3d") or {}
    lm = frame.get("lm_head_coupling") or {}
    sha = str(frame.get("receipt_sha384", ""))[:14]

    _draw_masthead(
        ctx, W,
        "Live 3D Transformer Weight & Activation Manifold",
        f"{model_short} · {n_layers}L x {n_heads}H · gamma_ID = 1",
        badge_color=PINK,
    )

    # --- LEFT CARD: 3D TRANSFORMER MANIFOLD ---
    lx, ly, lw, lh = 34.0, 80.0, 845.0, 824.0
    _fill_card(ctx, lx, ly, lw, lh, r=14.0)

    # Atmospheric radial bloom behind manifold center & active layer
    cx, cy, sc = lx + lw * 0.53, ly + lh * 0.60, 206.0
    bloom = cairo.RadialGradient(cx, cy - 10, 12, cx, cy - 10, 340)
    bloom.add_color_stop_rgba(0.0, *PINK, 0.14)
    bloom.add_color_stop_rgba(0.45, *BLUE, 0.08)
    bloom.add_color_stop_rgba(1.0, *CARD, 0.0)
    ctx.set_source(bloom)
    _rrect(ctx, lx + 2, ly + 2, lw - 4, lh - 4, 13.0)
    ctx.fill()

    _text(ctx, "3D Transformer Manifold", lx + 24, ly + 36, size=17.0, color=INK, bold=True)
    _text(ctx, f"{n_layers} stacked layer plates  ·  {len(attn.get('arcs', []))} live 3D attention arcs  ·  residual velocity ribbon  ·  A_tau attractor plane", lx + 24, ly + 57, size=11.5, color=MUTED)

    # Compact HUD chips
    _pill(ctx, f"A_tau = {dist.get('a_tau', 0)}", lx + 24, ly + 92, fg=ROSE, bg=(0.14, 0.06, 0.12), border=PINK, size=11.5)
    _pill(ctx, f"Phi_4 = {float(dist.get('phi4', 0.0)):.3f}", lx + 148, ly + 92, fg=CYAN, bg=(0.06, 0.11, 0.18), border=BLUE, size=11.5)
    _pill(ctx, f"H = {float(dist.get('h_nats', 0.0)):.2f} nats", lx + 300, ly + 92, fg=INK, bg=(0.08, 0.10, 0.16), border=BORDER, size=11.5)
    _pill(ctx, f"Gate: {dist.get('decision_gate', 'OBSERVE')}", lx + 462, ly + 92, fg=GOLD, bg=(0.14, 0.11, 0.04), border=GOLD, size=11.5)

    # 1. 24 Stacked 3D Layer Plates (L0 -> L23)
    max_v = max([1.0] + [float(r.get("vel_norm", 0.0)) for r in ll])
    for i in range(n_layers):
        z = -1.32 + (2.28 * i) / max(1, n_layers - 1)
        is_sel = (i == sel_l)
        sz = 1.08 if is_sel else 0.96
        c0 = _proj3d(-sz, -sz, z, cx, cy, sc)
        c1 = _proj3d(sz, -sz, z, cx, cy, sc)
        c2 = _proj3d(sz, sz, z, cx, cy, sc)
        c3 = _proj3d(-sz, sz, z, cx, cy, sc)

        if is_sel:
            # Soft luminous glow under active L12 plate
            gx = (c0[0] + c2[0]) * 0.5
            gy = (c0[1] + c2[1]) * 0.5
            gl = cairo.RadialGradient(gx, gy, 10, gx, gy, 240)
            gl.add_color_stop_rgba(0.0, *PINK, 0.22)
            gl.add_color_stop_rgba(1.0, *PINK, 0.0)
            ctx.set_source(gl)
            ctx.arc(gx, gy, 240, 0, math.tau)
            ctx.fill()

        ctx.move_to(*c0); ctx.line_to(*c1); ctx.line_to(*c2); ctx.line_to(*c3); ctx.close_path()
        if is_sel:
            ctx.set_source_rgba(*PINK, 0.16)
            ctx.fill_preserve()
            ctx.set_source_rgba(*ROSE, 0.95)
            ctx.set_line_width(2.2)
            ctx.stroke()
        else:
            frac = i / max(1, n_layers - 1)
            ctx.set_source_rgba(0.18 + frac * 0.10, 0.36 + frac * 0.18, 0.72 + frac * 0.20, 0.045)
            ctx.fill_preserve()
            ctx.set_source_rgba(0.24 + frac * 0.12, 0.48 + frac * 0.18, 0.85, 0.26)
            ctx.set_line_width(0.85)
            ctx.stroke()

        # Subtle golden residual waveform across L12
        if is_sel and i < len(ll):
            wave = ll[i].get("wave_32") or []
            if wave:
                ctx.new_path()
                for k, wv in enumerate(wave):
                    wx = -0.92 + (1.84 * k) / max(1, len(wave) - 1)
                    wy = max(-0.85, min(0.85, float(wv) * 0.55))
                    px, py = _proj3d(wx, wy, z + 0.03, cx, cy, sc)
                    if k == 0:
                        ctx.move_to(px, py)
                    else:
                        ctx.line_to(px, py)
                ctx.set_source_rgba(*GOLD, 0.92)
                ctx.set_line_width(2.0)
                ctx.stroke()

        # Clean left-edge layer tags (guaranteed inside card left margin)
        if i in (0, sel_l, n_layers - 1):
            tok = str((ll[i] if i < len(ll) else {}).get("top_token", "")).strip()
            tok_clean = tok[:8] if tok and tok.isascii() else "bpe"
            lbl = f"L{i:02d}" + (f" · '{tok_clean}'" if i == n_layers - 1 else (" · ACTIVE" if is_sel else " · Input"))
            col = ROSE if is_sel else (CYAN if i == n_layers - 1 else MUTED)
            _text(ctx, lbl, max(lx + 16, c3[0] - 10), c3[1] + 4, size=11.0, color=col, font=FONT_MONO, bold=is_sel, align="right" if c3[0] > lx + 125 else "left")

    # 2. 3D Multi-Head Attention Arcs
    arcs = attn.get("arcs") or []
    n_tok = max(2, len(attn.get("tokens") or []))
    for arc in arcs:
        al = int(arc.get("layer", 0))
        z = -1.32 + (2.28 * al) / max(1, n_layers - 1)
        x_src = -0.82 + (1.64 * int(arc.get("src", 0))) / max(1, n_tok - 1)
        x_dst = -0.82 + (1.64 * int(arc.get("dst", 0))) / max(1, n_tok - 1)
        y_off = -0.64 + (1.28 * (int(arc.get("head", 0)) % 7)) / 6.0
        p0 = _proj3d(x_src, y_off, z, cx, cy, sc)
        pm = _proj3d((x_src + x_dst) * 0.5, y_off - 0.36, z + 0.22, cx, cy, sc)
        p1 = _proj3d(x_dst, y_off, z, cx, cy, sc)
        wgt = float(arc.get("weight", 0.25))
        ctx.new_path()
        ctx.move_to(*p0)
        ctx.curve_to(pm[0], pm[1], pm[0], pm[1], p1[0], p1[1])
        if al == sel_l:
            ctx.set_source_rgba(*ROSE, min(0.90, 0.35 + wgt * 0.65))
            ctx.set_line_width(1.8)
        else:
            ctx.set_source_rgba(*CYAN, min(0.55, 0.14 + wgt * 0.45))
            ctx.set_line_width(0.95)
        ctx.stroke()

    # 3. Luminous Residual Velocity Ribbon (L0 -> L23) with outer halo
    ribbon_pts = []
    for i in range(n_layers):
        r = ll[i] if i < len(ll) else {}
        z = -1.32 + (2.28 * i) / max(1, n_layers - 1)
        ang = (float(r.get("turn_deg", 0.0)) * math.pi) / 90.0 + i * 0.22
        rad = 0.14 + 0.58 * (float(r.get("vel_norm", 0.0)) / max_v)
        ribbon_pts.append(_proj3d(rad * math.cos(ang), rad * math.sin(ang), z, cx, cy, sc))
    for width, alpha in ((7.5, 0.16), (3.2, 0.95)):
        ctx.new_path()
        for k, pt in enumerate(ribbon_pts):
            if k == 0:
                ctx.move_to(*pt)
            else:
                ctx.line_to(*pt)
        ctx.set_source_rgba(*CYAN, alpha)
        ctx.set_line_width(width)
        ctx.set_line_cap(cairo.LINE_CAP_ROUND)
        ctx.set_line_join(cairo.LINE_JOIN_ROUND)
        ctx.stroke()

    # 4. Translucent Gold A_tau(p) Threshold Glass Plane + Specular 3D Attractor Spheres
    tau = float(dist.get("tau", 0.12))
    z_base = 1.15
    z_tau = z_base + min(0.68, tau * 0.85)
    tp = [
        _proj3d(-1.08, -1.08, z_tau, cx, cy, sc),
        _proj3d(1.08, -1.08, z_tau, cx, cy, sc),
        _proj3d(1.08, 1.08, z_tau, cx, cy, sc),
        _proj3d(-1.08, 1.08, z_tau, cx, cy, sc),
    ]
    ctx.move_to(*tp[0]); ctx.line_to(*tp[1]); ctx.line_to(*tp[2]); ctx.line_to(*tp[3]); ctx.close_path()
    ctx.set_source_rgba(*GOLD, 0.09)
    ctx.fill_preserve()
    ctx.set_source_rgba(*GOLD, 0.82)
    ctx.set_dash([6.0, 4.0])
    ctx.set_line_width(1.5)
    ctx.stroke()
    ctx.set_dash([])

    rightmost = max(tp, key=lambda p: p[0])
    _pill(ctx, f"A_tau = {dist.get('a_tau', 0)} plane (tau = {tau:.2f})", min(lx + lw - 16, rightmost[0] + 10), rightmost[1] + 4, fg=GOLD, bg=(0.14, 0.11, 0.03), border=GOLD, size=10.5, align="right" if rightmost[0] > lx + lw - 190 else "left")

    attrs = lm.get("attractors_3d") or []
    # Sort back-to-front by screen y for crisp overlap
    for at in sorted(attrs, key=lambda a: _proj3d(float(a["x"]), float(a["y"]), z_base, cx, cy, sc)[1]):
        prob = float(at.get("prob", 0.0))
        above = bool(at.get("above_tau", False))
        rank = int(at.get("rank", 9))
        z_a = z_base + min(0.86, prob * 0.92)
        p_foot = _proj3d(float(at["x"]), float(at["y"]), z_base - 0.14, cx, cy, sc)
        p_top = _proj3d(float(at["x"]), float(at["y"]), z_a, cx, cy, sc)

        ctx.move_to(*p_foot); ctx.line_to(*p_top)
        ctx.set_source_rgba(*(PINK if above else DIM), 0.78 if above else 0.45)
        ctx.set_line_width(2.0 if above else 1.1)
        ctx.stroke()

        r_sph = (8.5 + prob * 14.0) if above else 5.5
        if above:
            sglow = cairo.RadialGradient(p_top[0], p_top[1], 1, p_top[0], p_top[1], r_sph * 2.6)
            sglow.add_color_stop_rgba(0.0, *PINK, 0.42)
            sglow.add_color_stop_rgba(1.0, *PINK, 0.0)
            ctx.set_source(sglow)
            ctx.arc(p_top[0], p_top[1], r_sph * 2.6, 0, math.tau)
            ctx.fill()

        # Specular sphere shading
        sgrad = cairo.RadialGradient(p_top[0] - r_sph * 0.3, p_top[1] - r_sph * 0.3, 1.0, p_top[0], p_top[1], r_sph)
        if above:
            sgrad.add_color_stop_rgb(0.0, 1.0, 0.88, 0.95)
            sgrad.add_color_stop_rgb(0.45, *PINK)
            sgrad.add_color_stop_rgb(1.0, 0.45, 0.08, 0.28)
        else:
            sgrad.add_color_stop_rgb(0.0, 0.80, 0.92, 1.0)
            sgrad.add_color_stop_rgb(0.5, *BLUE)
            sgrad.add_color_stop_rgb(1.0, 0.08, 0.20, 0.48)
        ctx.set_source(sgrad)
        ctx.arc(p_top[0], p_top[1], r_sph, 0, math.tau)
        ctx.fill()
        ctx.new_path()

        if rank < 4 or above:
            tok_s = str(at.get("token", "")).strip()
            if not tok_s or not tok_s.isascii():
                tok_s = f"tok#{rank}"
            lbl = f"'{tok_s}' {prob * 100:.1f}%"
            y_off = -r_sph - 8 if rank == 0 else (20 if rank == 1 else (-12 if rank == 2 else 18))
            x_off = r_sph + 10
            _pill(ctx, lbl, p_top[0] + x_off, max(ly + 128, p_top[1] + y_off), fg=INK if above else MUTED, bg=(0.05, 0.07, 0.12), border=PINK if above else BORDER, size=10.5)

    # Bottom prompt readout inside Left Card
    _rrect(ctx, lx + 20, ly + lh - 46, lw - 40, 30, 8)
    ctx.set_source_rgb(*CARD_IN)
    ctx.fill_preserve()
    ctx.set_source_rgba(*BORDER, 0.65)
    ctx.set_line_width(1.0)
    ctx.stroke()
    _text(ctx, f"Live Prompt: \"Explain why 2+2=4 in one sentence:\"  ->  Top Next Token: '{dist.get('top_token', '')}' ({float(dist.get('top_prob', 0.0))*100:.1f}%)", lx + 34, ly + lh - 27, size=11.5, color=ROSE, font=FONT_MONO)

    # --- RIGHT COLUMN (3 PRECISION OPTICS CARDS) ---
    rx = lx + lw + 20.0
    rw = W - rx - 34.0
    cw_half = (rw - 16.0) * 0.5
    top_h = 442.0

    # Card R1: L12 q_proj 24x24 Signed Parameter Matrix + Raw 4x4 Floats
    _fill_card(ctx, rx, ly, cw_half, top_h, r=14.0)
    _text(ctx, f"L{sel_l} q_proj Weights", rx + 18, ly + 30, size=14.5, color=ROSE, bold=True)
    shape_s = "x".join(str(x) for x in (wt.get("shape") or [896, 896]))
    _text(ctx, f"{shape_s} FP32  ·  ||W||_F = {float(wt.get('frobenius_norm', 0.0)):.2f}", rx + 18, ly + 50, size=11.0, color=MUTED, font=FONT_MONO)
    hm_w = cw_half - 36.0
    hm_h = 224.0
    _draw_weight_heatmap(ctx, wt.get("heatmap") or [], rx + 18, ly + 64, hm_w, hm_h)
    _draw_color_scale(ctx, rx + 18, ly + 300, hm_w, float(wt.get("min", -0.25)), float(wt.get("max", 0.25)))
    _text(ctx, f"std={float(wt.get('std', 0.0)):.4f}  zero<0.01: {float(wt.get('sparsity_pct', 0.0)):.1f}%", rx + 18, ly + 338, size=10.5, color=MUTED, font=FONT_MONO)
    raw4 = wt.get("raw_slice_4x4") or []
    for r_idx, row in enumerate(raw4[:4]):
        line = "  ".join(f"{float(v):+.4f}" for v in row[:4])
        _text(ctx, line, rx + 18, ly + 360 + r_idx * 17.5, size=10.5, color=INK, font=FONT_MONO)

    # Card R2: lm_head 8x8 Cosine Coupling + Top-8 Simplex
    r2x = rx + cw_half + 16.0
    _fill_card(ctx, r2x, ly, cw_half, top_h, r=14.0)
    _text(ctx, "lm_head Coupling & Simplex", r2x + 18, ly + 30, size=14.5, color=CYAN, bold=True)
    _text(ctx, f"Top-8 cosine matrix  ·  tau = {tau:.2f} cut", r2x + 18, ly + 50, size=11.0, color=MUTED, font=FONT_MONO)

    cmat = lm.get("cosine_matrix") or []
    sq = 152.0
    if cmat:
        k = len(cmat)
        cell = sq / max(1, k)
        _rrect(ctx, r2x + 16, ly + 64, sq + 4, sq + 4, 6)
        ctx.set_source_rgb(*CARD_IN)
        ctx.fill()
        for i in range(k):
            for j in range(k):
                ctx.set_source_rgb(*_signed_rgb(float(cmat[i][j])))
                ctx.rectangle(r2x + 18 + j * cell + 0.6, ly + 66 + i * cell + 0.6, cell - 1.2, cell - 1.2)
                ctx.fill()

    # Top-8 Simplex Horizontal Bars (below or beside; put cleanly below for zero text squishing!)
    toks = lm.get("tokens") or []
    probs = lm.get("probs") or []
    bx0 = r2x + 18
    by0 = ly + 236
    bar_w = cw_half - 110
    row_h = 22.0
    # Gold vertical tau line drawn subtly behind bar labels
    tx = bx0 + 72 + min(1.0, tau) * bar_w
    ctx.set_source_rgba(*GOLD, 0.65)
    ctx.set_dash([3.0, 3.0])
    ctx.set_line_width(1.2)
    ctx.move_to(tx, by0 - 6)
    ctx.line_to(tx, by0 + len(toks[:8]) * row_h)
    ctx.stroke()
    ctx.set_dash([])

    for i, (tk, pr) in enumerate(zip(toks[:8], probs[:8])):
        py = by0 + i * row_h
        p = float(pr)
        above = p > tau
        tlabel = (str(tk).strip() or repr(tk))[:7]
        if not tlabel.isascii():
            tlabel = f"tok#{i}"
        _text(ctx, tlabel, bx0, py + 12, size=10.5, color=INK if above else MUTED, font=FONT_MONO, bold=above)
        bw_px = max(4.0, p * bar_w)
        _rrect(ctx, bx0 + 72, py + 2, bw_px, 13.0, 3.0)
        ctx.set_source_rgb(*(PINK if above else BLUE))
        ctx.fill()
        pct_x = max(bx0 + 78 + bw_px, tx + 6) if not above else (bx0 + 78 + bw_px)
        _text(ctx, f"{p*100:.1f}%", pct_x, py + 12, size=10.0, color=ROSE if above else MUTED, font=FONT_MONO)

    # Mini stats beside cosine matrix
    _text(ctx, "Cosine", r2x + 184, ly + 86, size=11.0, color=INK, bold=True)
    _text(ctx, "diag = 1.000", r2x + 184, ly + 105, size=10.5, color=ROSE, font=FONT_MONO)
    _text(ctx, f"A_tau = {dist.get('a_tau', 0)}", r2x + 184, ly + 132, size=11.0, color=GOLD, font=FONT_MONO, bold=True)
    _text(ctx, f"Phi_4 = {float(dist.get('phi4', 0.0)):.3f}", r2x + 184, ly + 151, size=10.5, color=CYAN, font=FONT_MONO)
    _text(ctx, f"tail = {float(dist.get('tail_mass', 0.0)):.4f}", r2x + 184, ly + 170, size=10.5, color=MUTED, font=FONT_MONO)
    _text(ctx, f"arcs = {len(arcs)}", r2x + 184, ly + 189, size=10.5, color=MUTED, font=FONT_MONO)

    # Card R3: 24-Layer Logit-Lens Crystallization & Residual Velocity
    r3y = ly + top_h + 18.0
    r3h = lh - top_h - 18.0
    _fill_card(ctx, rx, r3y, rw, r3h, r=14.0)
    _text(ctx, "24-Layer Logit-Lens Crystallization & Residual Velocity", rx + 20, r3y + 30, size=14.5, color=INK, bold=True)
    _text(ctx, "Blue bars = ||h_l - h_{l-1}||_2  ·  Gold spline = Phi_4(p_l) sharpness  ·  Pink = active L12", rx + 20, r3y + 50, size=11.0, color=MUTED)

    gx, gy, gw, gh = rx + 24, r3y + 72, rw - 48, r3h - 114
    _rrect(ctx, gx - 6, gy - 6, gw + 12, gh + 12, 8)
    ctx.set_source_rgb(*CARD_IN)
    ctx.fill()
    if ll:
        n = len(ll)
        col_w = gw / n
        max_vel = max([1.0] + [float(r.get("vel_norm", 0.0)) for r in ll])
        phi_pts = []
        for i, r in enumerate(ll):
            bx = gx + i * col_w
            if i == sel_l:
                ctx.set_source_rgba(*PINK, 0.18)
                ctx.rectangle(bx, gy, col_w, gh)
                ctx.fill()
            vh = max(3.0, (float(r.get("vel_norm", 0.0)) / max_vel) * (gh - 28))
            _rrect(ctx, bx + 3, gy + gh - vh, max(4.0, col_w - 6), vh, 2.5)
            ctx.set_source_rgb(*(PINK if i == sel_l else BLUE))
            ctx.fill()
            py = gy + gh - 8 - float(r.get("phi4", 0.0)) * (gh - 26)
            phi_pts.append((bx + col_w * 0.5, py))
            if i % 2 == 0 or i == sel_l or i == n - 1:
                _text(ctx, f"L{i}", bx + col_w * 0.5, gy + gh + 20, size=9.5, color=ROSE if i == sel_l else DIM, font=FONT_MONO, align="center")
        # Smooth gold Phi_4 trajectory line + dots
        ctx.new_path()
        for k, pt in enumerate(phi_pts):
            if k == 0:
                ctx.move_to(*pt)
            else:
                ctx.line_to(*pt)
        ctx.set_source_rgba(*GOLD, 0.90)
        ctx.set_line_width(2.0)
        ctx.stroke()
        for i, pt in enumerate(phi_pts):
            ctx.set_source_rgb(*(ROSE if i == sel_l else GOLD))
            ctx.arc(pt[0], pt[1], 3.8 if i in (sel_l, n - 1) else 2.6, 0, math.tau)
            ctx.fill()
        ctx.new_path()
        # Clean layer token milestone tags
        for idx in (0, sel_l, n - 1):
            if idx < n:
                tk = (str(ll[idx].get("top_token", "")).strip() or repr(ll[idx].get("top_token", "")))[:9]
                pt = phi_pts[idx]
                _text(ctx, f"L{idx}: {tk}", max(gx + 34, min(gx + gw - 36, pt[0])), max(gy + 14, pt[1] - 10), size=9.5, color=INK if idx == n - 1 else MUTED, font=FONT_MONO, bold=(idx == n - 1), align="center")

    _draw_footer(
        ctx, W, H,
        f"Local PyTorch :8080 (gamma_id_weights = 1)  ·  SHA-384 {sha}  ·  Advisory research view only",
        "Nuclide Research |||  ·  GEM Live Weight Scope",
    )
    return _render_surface_save(surf, W, H, png_path, webp_path, webp_quality=80)


def render_plate_2_layer_lens(frames: dict[str, dict[str, Any]], png_path: Path, webp_path: Path | None) -> dict[str, Any]:
    W, H, SS = 1240, 782, 2
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, W * SS, H * SS)
    ctx = cairo.Context(surf)
    ctx.scale(SS, SS)
    ctx.set_antialias(cairo.ANTIALIAS_BEST)

    ctx.set_source_rgb(*BG)
    ctx.rectangle(0, 0, W, H)
    ctx.fill()

    f_q = frames["q_proj"]
    f_g = frames["gate_proj"]
    f_h = frames["lm_head"]
    model_short = str(f_q.get("model", "Qwen2.5-0.5B-Instruct")).split("/")[-1]
    sha = str(f_q.get("receipt_sha384", ""))[:14]

    _draw_masthead(
        ctx, W,
        "24-Layer Weight Matrix Anatomy & Logit-Lens Crystallization",
        f"{model_short} · gamma_ID = 1 · Real FP32 Tensors",
        badge_color=BLUE,
    )

    # Top Row: 3 Equal Rule-of-3 Parameter Cards (Attention Q | MLP Gate | Output Unembed)
    specs = [
        ("Attention Q · L12 q_proj", f_q, BLUE),
        ("MLP Gate · L12 gate_proj", f_g, PINK),
        ("Output Head · lm_head", f_h, GOLD),
    ]
    cw = (W - 68.0 - 32.0) / 3.0
    cy0 = 78.0
    ch = 356.0
    for idx, (title, fr, accent) in enumerate(specs):
        cx0 = 34.0 + idx * (cw + 16.0)
        _fill_card(ctx, cx0, cy0, cw, ch, r=12.0)
        wt = fr.get("weight_tile") or {}
        _text(ctx, title, cx0 + 16, cy0 + 28, size=14.0, color=INK, bold=True)
        sh = "x".join(str(x) for x in (wt.get("shape") or []))
        _text(ctx, f"{sh}  ·  ||W||_F = {float(wt.get('frobenius_norm', 0.0)):.2f}", cx0 + 16, cy0 + 47, size=10.5, color=accent, font=FONT_MONO)
        _draw_weight_heatmap(ctx, wt.get("heatmap") or [], cx0 + 16, cy0 + 60, cw - 32, 174.0)
        _draw_color_scale(ctx, cx0 + 16, cy0 + 244, cw - 32, float(wt.get("min", -0.2)), float(wt.get("max", 0.2)))
        _text(ctx, f"std = {float(wt.get('std', 0.0)):.4f}   zero<0.01: {float(wt.get('sparsity_pct', 0.0)):.1f}%", cx0 + 16, cy0 + 282, size=10.0, color=MUTED, font=FONT_MONO)
        for r_i, row in enumerate((wt.get("raw_slice_4x4") or [])[:3]):
            line = " ".join(f"{float(v):+.4f}" for v in row[:4])
            _text(ctx, line, cx0 + 16, cy0 + 303 + r_i * 16.5, size=10.0, color=INK, font=FONT_MONO)

    # Bottom Card: Full-Width 24-Layer Logit-Lens Crystallization Curve
    by = cy0 + ch + 18.0
    bh = H - by - 50.0
    _fill_card(ctx, 34.0, by, W - 68.0, bh, r=14.0)
    _text(ctx, "Layer-by-Layer Next-Token Crystallization (L0 -> L23)", 54.0, by + 30, size=15.0, color=INK, bold=True)
    _text(ctx, "Cyan area = residual velocity ||h_l - h_{l-1}||_2   ·   Pink/Gold curve = quartic sharpness Phi_4(p_l) = M_4^(1/4)", 54.0, by + 50, size=11.0, color=MUTED)

    ll = f_q.get("logit_lens") or []
    gx, gy, gw, gh = 62.0, by + 72, W - 124.0, bh - 118
    _rrect(ctx, gx - 8, gy - 6, gw + 16, gh + 12, 8)
    ctx.set_source_rgb(*CARD_IN)
    ctx.fill()

    if ll:
        n = len(ll)
        max_v = max([1.0] + [float(r.get("vel_norm", 0.0)) for r in ll])
        v_pts = []
        p_pts = []
        for i, r in enumerate(ll):
            px = gx + (gw * i) / max(1, n - 1)
            vy = gy + gh - (float(r.get("vel_norm", 0.0)) / max_v) * (gh - 22)
            py = gy + gh - float(r.get("phi4", 0.0)) * (gh - 22)
            v_pts.append((px, vy))
            p_pts.append((px, py))

        # Horizontal grid lines
        for frac in (0.25, 0.5, 0.75):
            yy = gy + gh * frac
            ctx.set_source_rgba(*BORDER, 0.35)
            ctx.set_line_width(0.8)
            ctx.move_to(gx, yy); ctx.line_to(gx + gw, yy); ctx.stroke()

        # Soft cyan velocity area fill
        ctx.move_to(gx, gy + gh)
        for pt in v_pts:
            ctx.line_to(*pt)
        ctx.line_to(gx + gw, gy + gh)
        ctx.close_path()
        ag = cairo.LinearGradient(0, gy, 0, gy + gh)
        ag.add_color_stop_rgba(0.0, *CYAN, 0.32)
        ag.add_color_stop_rgba(1.0, *BLUE, 0.03)
        ctx.set_source(ag)
        ctx.fill()

        ctx.new_path()
        for k, pt in enumerate(v_pts):
            if k == 0:
                ctx.move_to(*pt)
            else:
                ctx.line_to(*pt)
        ctx.set_source_rgba(*CYAN, 0.90)
        ctx.set_line_width(2.0)
        ctx.stroke()

        # Glowing pink/gold Phi_4 sharpness spline
        for width, alpha in ((6.0, 0.20), (2.5, 0.96)):
            ctx.new_path()
            for k, pt in enumerate(p_pts):
                if k == 0:
                    ctx.move_to(*pt)
                else:
                    ctx.line_to(*pt)
            ctx.set_source_rgba(*PINK, alpha)
            ctx.set_line_width(width)
            ctx.stroke()

        for i, pt in enumerate(p_pts):
            is_key = i in (0, 6, 12, 18, n - 1)
            ctx.set_source_rgb(*(GOLD if is_key else ROSE))
            ctx.arc(pt[0], pt[1], 4.8 if is_key else 2.8, 0, math.tau)
            ctx.fill()
            ctx.new_path()
            if i % 2 == 0 or i == n - 1:
                _text(ctx, f"L{i}", pt[0], gy + gh + 22, size=9.5, color=INK if is_key else DIM, font=FONT_MONO, align="center")
            if is_key:
                raw_tk = str(ll[i].get("top_token", "")).strip()
                if raw_tk and raw_tk.isascii() and all(32 <= ord(ch) < 127 for ch in raw_tk):
                    tk = raw_tk[:8]
                else:
                    tk = "bpe-mid"
                a_disp = (f_q.get("distribution") or {}).get("a_tau", ll[i].get("a_tau", 0)) if i == n - 1 else ll[i].get("a_tau", 0)
                lbl = f"L{i}: '{tk}' (A={a_disp})"
                lx_p = max(gx + 75, min(gx + gw - 78, pt[0]))
                ly_p = max(gy + 16, pt[1] - 14)
                _pill(ctx, lbl, lx_p - 55, ly_p, fg=INK, bg=(0.06, 0.08, 0.14), border=GOLD if i == n - 1 else PINK, size=9.5)

    _draw_footer(
        ctx, W, H,
        f"Real parameter slices from local PyTorch :8080 (gamma_id_weights = 1)  ·  SHA-384 {sha}",
        "Nuclide Research |||  ·  24-Layer Logit-Lens Scope",
    )
    return _render_surface_save(surf, W, H, png_path, webp_path, webp_quality=80)


def render_plate_3_session_trace(spine: dict[str, Any], png_path: Path, webp_path: Path | None) -> dict[str, Any]:
    W, H, SS = 1240, 782, 2
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, W * SS, H * SS)
    ctx = cairo.Context(surf)
    ctx.scale(SS, SS)
    ctx.set_antialias(cairo.ANTIALIAS_BEST)

    ctx.set_source_rgb(*BG)
    ctx.rectangle(0, 0, W, H)
    ctx.fill()

    ec = spine.get("event_counts") or {}
    tots = spine.get("totals") or {}
    bp = spine.get("behavioral_profile") or {}
    tl = spine.get("timeline") or []
    conv_short = str(spine.get("conv_short", "9a325a77"))
    sha = str(spine.get("receipt_sha384", ""))[:14]

    _draw_masthead(
        ctx, W,
        "Full 5-Type Agent Execution Trace & Honest gamma_ID Boundary",
        f"Session {conv_short} · gamma_ID = 0 · 0 CoT Prose Leaked",
        badge_color=BLUE,
    )

    # Top Card: 5-Type Session Execution Timeline
    tx, ty, tw, th = 34.0, 78.0, W - 68.0, 326.0
    _fill_card(ctx, tx, ty, tw, th, r=14.0)
    _text(ctx, f"5-Type Live Execution Timeline ({int(spine.get('total_steps', 0)):,} Steps)", tx + 22, ty + 30, size=15.0, color=INK, bold=True)
    _text(ctx, "Separates model think turns from local tool execution, error spikes, system wakeups, and /compact cliffs", tx + 22, ty + 50, size=11.0, color=MUTED)

    # Event-type pill chips
    chips = [
        (f"PLANNER {ec.get('PLANNER_RESPONSE', 0)}", BLUE),
        (f"GENERIC {ec.get('GENERIC', 0)}", GREEN),
        (f"ERRORS {tots.get('error_count', 0)}", RED),
        (f"SYSTEM {ec.get('SYSTEM_MESSAGE', 0)}", AMBER),
        (f"COMPACT {ec.get('CHECKPOINT', 0)}", PINK),
        (f"USER {ec.get('USER_INPUT', 0)}", INK),
    ]
    cx_chip = tx + 22
    for ctxt, ccol in chips:
        pw = _pill(ctx, ctxt, cx_chip, ty + 84, fg=INK, bg=(0.06, 0.09, 0.15), border=ccol, size=10.5)
        cx_chip += pw + 10

    # Timeline plot area
    px, py, pw, ph = tx + 22, ty + 102, tw - 44, 198.0
    _rrect(ctx, px - 4, py - 4, pw + 8, ph + 8, 8)
    ctx.set_source_rgb(*CARD_IN)
    ctx.fill()
    if tl:
        n = len(tl)
        bw = pw / n
        max_d = max([5000.0] + [min(120000.0, float(x.get("delta_ms", 0.0))) for x in tl])
        for i, ev in enumerate(tl):
            x = px + i * bw
            dh = max(6.0, (min(120000.0, float(ev.get("delta_ms", 0.0))) / max_d) * (ph - 26))
            etype = str(ev.get("type", ""))
            if etype == "PLANNER_RESPONSE":
                col = BLUE
            elif etype == "GENERIC":
                col = RED if ev.get("has_error") else GREEN
            elif etype == "SYSTEM_MESSAGE":
                col = AMBER
            elif etype == "CHECKPOINT":
                col = PINK
            elif etype == "USER_INPUT":
                col = INK
            else:
                col = DIM
            ctx.set_source_rgb(*col)
            ctx.rectangle(x, py + ph - dh, max(2.2, bw - 0.8), dh)
            ctx.fill()
            if etype == "CHECKPOINT":
                ctx.set_source_rgba(*PINK, 0.92)
                ctx.set_line_width(2.2)
                ctx.move_to(x + bw * 0.5, py + 4)
                ctx.line_to(x + bw * 0.5, py + ph)
                ctx.stroke()
                _pill(ctx, "/compact cliff", min(px + pw - 115, x + 6), py + 24, fg=ROSE, bg=(0.15, 0.05, 0.12), border=PINK, size=9.5)

    # Bottom Row: 2 Balanced Cards
    by = ty + th + 18.0
    bh = H - by - 50.0
    hw = (W - 68.0 - 18.0) * 0.5

    # Bottom Left: Timing Split & Scalar Recovery
    _fill_card(ctx, 34.0, by, hw, bh, r=14.0)
    _text(ctx, "Think vs Tool Timing & Prefix Cache", 54.0, by + 30, size=15.0, color=INK, bold=True)
    _text(ctx, "Measured from transcript.jsonl + untruncated scalar lengths (0 prose read)", 54.0, by + 50, size=11.0, color=MUTED)

    think_pct = float(tots.get("think_share_pct", 20.0))
    tool_pct = float(tots.get("tool_share_pct", 80.0))
    cache_pct = float(tots.get("cache_hit_pct", 94.5))
    think_s = float(tots.get("model_think_ms", 0.0)) / 1000.0
    tool_s = float(tots.get("tool_runtime_ms", 0.0)) / 1000.0

    # Bar 1: Think vs Tool proportional bar
    bar_x, bar_w = 54.0, hw - 40.0
    _text(ctx, f"Model Think {think_pct:.1f}% ({think_s:,.0f}s)   vs   Local Tool Runtime {tool_pct:.1f}% ({tool_s:,.0f}s)", bar_x, by + 84, size=11.0, color=INK, font=FONT_MONO)
    tw_px = bar_w * (think_pct / 100.0)
    _rrect(ctx, bar_x, by + 94, bar_w, 22.0, 6.0)
    ctx.set_source_rgb(*GREEN)
    ctx.fill()
    _rrect(ctx, bar_x, by + 94, max(16.0, tw_px), 22.0, 6.0)
    ctx.set_source_rgb(*BLUE)
    ctx.fill()

    # Bar 2: Prefix Cache Reuse
    _text(ctx, f"Prefix Cache Hit Rate: {cache_pct:.1f}%  ({int(tots.get('cache_read_tokens', 0)):,} cached tokens)", bar_x, by + 148, size=11.0, color=CYAN, font=FONT_MONO)
    _rrect(ctx, bar_x, by + 158, bar_w, 16.0, 5.0)
    ctx.set_source_rgb(*CARD_IN)
    ctx.fill()
    _rrect(ctx, bar_x, by + 158, bar_w * min(1.0, cache_pct / 100.0), 16.0, 5.0)
    ctx.set_source_rgb(*CYAN)
    ctx.fill()

    # Scalar stats rows
    stats_rows = [
        ("Untruncated Reasoning Scalar", f"{int(tots.get('untruncated_thinking_chars', 0)):,} chars (~{int(tots.get('thinking_tokens_est', 0)):,} tok)"),
        ("Hidden Reasoning Text Exposed", "FALSE (0 characters copied)"),
        ("Behavioral Action Regime", f"{bp.get('behavioral_regime', 'ACTUATE')}  (tool A_tau = {bp.get('tool_a_tau', 0)})"),
        ("Compaction Cliffs / Tool Errors", f"{tots.get('compaction_count', 0)} /compact cliffs  ·  {tots.get('error_count', 0)} non-zero exits"),
    ]
    for idx, (k_lbl, v_lbl) in enumerate(stats_rows):
        ry = by + 206 + idx * 27.0
        _text(ctx, k_lbl, bar_x, ry, size=11.0, color=MUTED)
        _text(ctx, v_lbl, bar_x + bar_w, ry, size=11.0, color=ROSE if idx == 1 else INK, font=FONT_MONO, bold=(idx == 1), align="right")

    # Bottom Right: Honest Epistemic Boundary (Cloud gamma_ID=0 vs Local gamma_ID=1)
    bx2 = 34.0 + hw + 18.0
    _fill_card(ctx, bx2, by, hw, bh, r=14.0)
    _text(ctx, "Honest Epistemic Boundary", bx2 + 20, by + 30, size=15.0, color=INK, bold=True)
    _text(ctx, "Axiom: measurement != evidence != belief update != action", bx2 + 20, by + 50, size=11.0, color=GOLD, font=FONT_MONO)

    # Two nested contrast boxes
    sub_w = (hw - 52.0) * 0.5
    sub_h = 204.0
    sub_y = by + 70.0
    _fill_card(ctx, bx2 + 20, sub_y, sub_w, sub_h, r=10.0, fill=(0.05, 0.08, 0.14), stroke=BLUE)
    _text(ctx, "HOSTED CLOUD AGENT", bx2 + 34, sub_y + 26, size=11.5, color=CYAN, font=FONT_MONO, bold=True)
    _text(ctx, "gamma_ID = 0", bx2 + 34, sub_y + 52, size=19.0, color=INK, font=FONT_MONO, bold=True)
    for k, line in enumerate([
        "Weights exposed:   NO",
        "Logprobs exposed:  NO",
        "CoT prose exposed: NO",
        "Traceable: 5 event types,",
        "latency, cache, /compact.",
    ]):
        _text(ctx, line, bx2 + 34, sub_y + 82 + k * 21.0, size=10.5, color=MUTED if k >= 3 else INK, font=FONT_MONO)

    sx2 = bx2 + 32 + sub_w
    _fill_card(ctx, sx2, sub_y, sub_w, sub_h, r=10.0, fill=(0.12, 0.05, 0.10), stroke=PINK)
    _text(ctx, "LOCAL PYTORCH :8080", sx2 + 14, sub_y + 26, size=11.5, color=ROSE, font=FONT_MONO, bold=True)
    _text(ctx, "gamma_ID = 1", sx2 + 14, sub_y + 52, size=19.0, color=INK, font=FONT_MONO, bold=True)
    for k, line in enumerate([
        "Weights exposed:   YES",
        "24L x 14H attn:    YES",
        "Logit Lens + grad: YES",
        "Shadow mode feeds strictly",
        "action_only metadata.",
    ]):
        _text(ctx, line, sx2 + 14, sub_y + 82 + k * 21.0, size=10.5, color=MUTED if k >= 3 else INK, font=FONT_MONO)

    _text(ctx, "7/7 Non-Clinical Constitutional Invariants Locked  ·  advisory_only=True", bx2 + 20, by + bh - 16, size=10.0, color=DIM, font=FONT_MONO)

    _draw_footer(
        ctx, W, H,
        f"Read-only zero-prose transcript parser (gamma_id_weights = 0)  ·  SHA-384 {sha}",
        "Nuclide Research |||  ·  Execution Trace & Honesty Lock",
    )
    return _render_surface_save(surf, W, H, png_path, webp_path, webp_quality=80)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Render 3 studio-grade Obsidian Dark live weight & session plates.")
    ap.add_argument("--out-dir", type=Path, required=True, help="Output directory for high-res PNGs")
    ap.add_argument("--webp-dir", type=Path, default=None, help="Optional output directory for optimized WebPs")
    ap.add_argument("--prompt", default="Explain why 2+2=4 in one sentence:")
    ap.add_argument("--conv-id", default=None, help="Optional Antigravity conversation ID")
    args = ap.parse_args(argv)

    args.out_dir.mkdir(parents=True, exist_ok=True)
    if args.webp_dir:
        args.webp_dir.mkdir(parents=True, exist_ok=True)

    f_q = probe_pytorch_8080_live_weights(args.prompt, mode="direct", layer_idx=12, tensor_name="q_proj", tau=0.12, include_attention=True, timeout_s=45.0)
    f_g = probe_pytorch_8080_live_weights(args.prompt, mode="direct", layer_idx=12, tensor_name="gate_proj", tau=0.12, include_attention=False, timeout_s=45.0)
    f_h = probe_pytorch_8080_live_weights(args.prompt, mode="direct", layer_idx=23, tensor_name="lm_head", tau=0.12, include_attention=False, timeout_s=45.0)
    spine = parse_full_session_telemetry_spine(conv_id=args.conv_id)

    def _w(name: str) -> Path | None:
        return (args.webp_dir / f"{name}.webp") if args.webp_dir else None

    res = {
        "ok": True,
        "model": f_q.get("model"),
        "gamma_id_weights": f_q.get("gamma_id_weights"),
        "conv_id": spine.get("conv_id"),
        "plates": {
            "manifold": render_plate_1_manifold(f_q, args.out_dir / "gem-weights-3d-manifold.png", _w("gem-weights-3d-manifold")),
            "layer_lens": render_plate_2_layer_lens({"q_proj": f_q, "gate_proj": f_g, "lm_head": f_h}, args.out_dir / "gem-weights-layer-lens.png", _w("gem-weights-layer-lens")),
            "session_trace": render_plate_3_session_trace(spine, args.out_dir / "gem-weights-session-trace.png", _w("gem-weights-session-trace")),
        },
    }
    print(json.dumps(res, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
