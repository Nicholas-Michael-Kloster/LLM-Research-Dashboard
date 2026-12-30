"""PyCairo optical bench canvases: refraction/caustic plot and Halbwachs automaton diagram.

The render_* functions take a plain cairo context, so they run offscreen in tests.
The Gtk.DrawingArea wrappers only forward draw events to them.
"""
from __future__ import annotations

import math
from typing import Any, Mapping, Sequence

try:
    import cairo
except ImportError:  # pragma: no cover (Windows / macOS Qt6 builds)
    cairo = None  # type: ignore[assignment]

from .telemetry_stats import OnlineLinearRegression

try:
    import gi

    gi.require_version("Gtk", "3.0")
    from gi.repository import Gtk
except Exception:  # pragma: no cover
    Gtk = None  # type: ignore[assignment]

DEFAULT_THEME: dict[str, tuple[float, float, float]] = {
    "bg": (0.043, 0.055, 0.078),
    "ink": (0.90, 0.92, 0.95),
    "muted": (0.55, 0.60, 0.68),
    "accent": (0.22, 0.74, 0.97),
}
# Active palette. render_* call _use_theme() first, so the charts follow the desktop theme.
BG = DEFAULT_THEME["bg"]
INK = DEFAULT_THEME["ink"]
MUTED = DEFAULT_THEME["muted"]
BLUE = DEFAULT_THEME["accent"]
PINK = (0.96, 0.45, 0.71)
AMBER = (0.96, 0.62, 0.04)

QUOTIENT_STATES = ("C0_READY", "C1_ESCALATED", "C2_CONTAINED")
OBSERVERS = ("O1 NoTaintedEmit", "O2 NoTradeSilence", "O3 BoundedContain", "O4 CausalPre")  # first 3 from the kernel step_observers, O4 from the causality check


def new_canvas_state() -> dict[str, Any]:
    return {
        "simplex": {}, "tau_min": 0.02, "tau_max": 0.5, "a_tau": None, "phi4": None,
        "vpin": None, "theme": None, "trajectory": [], "halbwachs": "C0_READY", "last_input": None,
        "observers_passed": 4, "observers_total": 4, "trade_action": None,
    }


MAX_TRAJECTORY_POINTS = 256


def _ev_phi4(ev: Mapping[str, Any]) -> float | None:
    val = ev.get("phi4")
    if val is None:
        val = ev.get("phi_4")
    if isinstance(val, (int, float)):
        return float(val)
    return None


def _push_trajectory(st: dict[str, Any], value: float) -> None:
    st["trajectory"].append(float(value))
    if len(st["trajectory"]) > MAX_TRAJECTORY_POINTS:
        del st["trajectory"][:-MAX_TRAJECTORY_POINTS]


def update_canvas_state(st: dict[str, Any], ev: Mapping[str, Any]) -> dict[str, Any]:
    """Advance canvas state by one event in O(1) time. Pure mutation of `st`."""
    ph = ev.get("phase")
    p4_any = _ev_phi4(ev)
    if ph == "SCOUT_DISTRIBUTION":
        if ev.get("simplex"):
            st["simplex"] = {str(k): float(v) for k, v in ev["simplex"].items()}
        if ev.get("a_tau") is not None:
            st["a_tau"] = int(ev["a_tau"])
            _push_trajectory(st, float(ev["a_tau"]))
        if p4_any is not None:
            st["phi4"] = p4_any
    elif ph == "ROUTER_DECISION":
        if ev.get("slate_distribution"):
            st["simplex"] = {str(k): float(v) for k, v in ev["slate_distribution"].items()}
        st["vpin"] = ev.get("vpin_toxicity_score")
        st["a_tau"] = ev.get("a_tau")
        st["phi4"] = p4_any
        st["trade_action"] = ev.get("trade_action")
        if ev.get("a_tau") is not None:
            _push_trajectory(st, float(ev["a_tau"]))
    elif ph == "HALBWACHS_STEP":
        st["halbwachs"] = ev.get("quotient_state") or st["halbwachs"]
        st["last_input"] = ev.get("input_symbol")
        st["observers_passed"] = int(ev.get("observers_passed", 4))
        st["observers_total"] = int(ev.get("observers_total", 4)) or 4
    elif ph == "ZOE_OBSERVE":
        if ev.get("simplex"):
            st["simplex"] = {str(k): float(v) for k, v in ev["simplex"].items()}
        if ev.get("a_tau") is not None:
            st["a_tau"] = int(ev["a_tau"])
            _push_trajectory(st, float(ev["a_tau"]))
        if p4_any is not None:
            st["phi4"] = p4_any
        if ev.get("tau") is not None:
            st["tau_min"] = float(ev["tau"])
        act = str(ev.get("action") or "")
        if act:
            st["trade_action"] = act
            st["last_input"] = f"observe:{act.lower()}"
            if act == "ABSTAIN":
                st["halbwachs"] = "C2_CONTAINED"
            elif act in ("GATHER_MORE", "STEER_ESCALATE"):
                st["halbwachs"] = "C1_ESCALATED"
            elif act in ("ANSWER", "NO_TRADE"):
                st["halbwachs"] = "C0_READY"
    elif ph == "TAINT_ANALYSIS":
        if ev.get("quarantine_triggered"):
            st["halbwachs"] = "C2_CONTAINED"
            st["last_input"] = "taint_clr"
        else:
            st["last_input"] = "taint_clean"
    elif ph == "FRONTIER_TOOL_TAINT":
        v = str((ev.get("metrics") or {}).get("verdict") or "")
        if v in ("BLOCK_EXFIL", "QUARANTINE"):
            st["halbwachs"] = "C2_CONTAINED"
            st["last_input"] = "taint_clr"
        else:
            st["halbwachs"] = "C0_READY"
            st["last_input"] = "taint_clean"
    elif ph == "SMALL_MODEL_PINK_LOGPROBS":
        cands = ev.get("top_candidates") or []
        if cands:
            st["simplex"] = {
                str(c.get("token") or f"t{i}"): float(c.get("prob", 0.0))
                for i, c in enumerate(cands[:5])
            }
        if ev.get("a_tau") is not None:
            st["a_tau"] = int(ev["a_tau"])
            st["trajectory"].append(float(ev["a_tau"]))
            if len(st["trajectory"]) > MAX_TRAJECTORY_POINTS:
                del st["trajectory"][:-MAX_TRAJECTORY_POINTS]
        if ev.get("phi_4") is not None:
            st["phi4"] = float(ev["phi_4"])
        ga = str(ev.get("gate_action") or "")
        if ga:
            st["trade_action"] = ga
    elif ph == "SMALL_MODEL_TOOL_PROBE":
        m = ev.get("metrics") or {}
        if m.get("a_tau") is not None:
            st["a_tau"] = int(m["a_tau"])
        if m.get("phi_4") is not None:
            st["phi4"] = float(m["phi_4"])
        fv = str(m.get("firewall_verdict") or "")
        if fv in ("BLOCK_EXFIL", "QUARANTINE"):
            st["halbwachs"] = "C2_CONTAINED"
            st["last_input"] = "taint_exfil"
        elif int(m.get("a_tau") or 1) >= 2:
            st["halbwachs"] = "C1_ESCALATED"
            st["last_input"] = "escalate"
        else:
            st["halbwachs"] = "C0_READY"
            st["last_input"] = "dispatch"
    elif ph == "EMBEDDING_PINK_MRL":
        st["simplex"] = {
            "768d": float(ev.get("auroc_768", 0.0)),
            "256d": float(ev.get("auroc_256", 0.0)),
            "128d": float(ev.get("auroc_128", 0.0)),
        }
        st["trade_action"] = f"MRL {ev.get('mode', 'prefixed')}"
    elif ph == "COPROCESSOR_ZOE_ESCALATED":
        st["halbwachs"] = "C1_ESCALATED"
        st["last_input"] = "zoe_escalate"
        st["trade_action"] = f"ZOE->{ev.get('zoe_tool', '')}"
    elif ph == "COPROCESSOR_TRAIN_STEP":
        loss_v = float(ev.get("loss", 0.0))
        st["trajectory"].append(loss_v)
        if len(st["trajectory"]) > MAX_TRAJECTORY_POINTS:
            del st["trajectory"][:-MAX_TRAJECTORY_POINTS]
        st["trade_action"] = f"LORA {ev.get('step', 0)}/{ev.get('total_steps', 0)} L={loss_v:.3f}"
        st["halbwachs"] = "C1_ESCALATED"
        st["last_input"] = "lora_step"
    elif ph == "COPROCESSOR_LIVE_FIXED":
        st["halbwachs"] = "C0_READY" if ev.get("status") == "FIXED" else "C1_ESCALATED"
        st["last_input"] = "lora_fixed"
        if ev.get("after_a_tau") is not None:
            st["a_tau"] = int(ev["after_a_tau"])
        if ev.get("after_phi_4") is not None:
            st["phi4"] = float(ev["after_phi_4"])
        st["trade_action"] = f"FIXED->{ev.get('after_tool', '')}"
    elif ph in ("LIVE_PROBE_PINK", "LIVE_PROBE_BLUE", "MICRO_LADDER_PINK") or (
        ev.get("simplex") or ev.get("a_tau") is not None or p4_any is not None
    ):
        if isinstance(ev.get("simplex"), Mapping) and ev["simplex"]:
            st["simplex"] = {str(k): float(v) for k, v in ev["simplex"].items()}
        if ev.get("a_tau") is not None:
            st["a_tau"] = int(ev["a_tau"])
            if not (ph == "LIVE_PROBE_PINK" and ev.get("paired_blue")):
                _push_trajectory(st, float(ev["a_tau"]))
        if p4_any is not None:
            st["phi4"] = p4_any
        if ev.get("tau") is not None:
            st["tau_min"] = float(ev["tau"])
        act = str(ev.get("action") or ev.get("gate_action") or "")
        if act:
            st["trade_action"] = act
            if act == "ABSTAIN":
                st["halbwachs"] = "C2_CONTAINED"
            elif act in ("GATHER_MORE", "STEER_ESCALATE"):
                st["halbwachs"] = "C1_ESCALATED"
            elif act in ("ANSWER", "NO_TRADE"):
                st["halbwachs"] = "C0_READY"
    return st


def derive_canvas_state(events: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Replay events in order into the state both canvases draw. Pure and deterministic."""
    st = new_canvas_state()
    for ev in events:
        update_canvas_state(st, ev)
    return st


_FS = 1.0


def _set_scale(w: float, font_scale: float) -> None:
    """Text scales with canvas width (narrow panes stay legible) and the interface font scale."""
    global _FS
    _FS = max(0.6, min(1.6, w / 480.0)) * max(0.5, float(font_scale))


def _use_theme(theme: Mapping[str, Any] | None) -> None:
    """Set the active chart palette from a theme dict (bg, ink, muted, accent as 0..1 RGB tuples)."""
    global BG, INK, MUTED, BLUE
    t = dict(DEFAULT_THEME)
    if theme:
        t.update({k: tuple(float(c) for c in v) for k, v in theme.items() if k in t})
    BG, INK, MUTED, BLUE = t["bg"], t["ink"], t["muted"], t["accent"]


def _text(cr: cairo.Context, x: float, y: float, s: str, size: float = 11, color=None, mono: bool = True, center: bool = False) -> None:
    color = INK if color is None else color
    cr.select_font_face("monospace" if mono else "serif", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_NORMAL)
    cr.set_font_size(size * _FS)
    cr.set_source_rgb(*color)
    if center:
        ext = cr.text_extents(s)
        x = x - ext.width / 2 - ext.x_bearing
    cr.move_to(x, y)
    cr.show_text(s)


def _norm(simplex: Mapping[str, float]) -> list[tuple[str, float]]:
    items = [(str(k), max(0.0, float(v))) for k, v in simplex.items()]
    total = sum(v for _, v in items)
    if total <= 0:
        return []
    return sorted(((k, v / total) for k, v in items), key=lambda kv: -kv[1])


def render_optics(cr: cairo.Context, w: float, h: float, state: Mapping[str, Any] | None) -> None:
    st = dict(new_canvas_state())
    st.update(state or {})
    _use_theme(st.get("theme"))
    cr.set_source_rgb(*BG)
    cr.paint()
    if w <= 8 or h <= 8:
        return
    _set_scale(w, st.get("font_scale", 1.0))
    compact = h < 250 or w < 420
    ranked = _norm(st["simplex"])
    top1 = ranked[0][1] if ranked else 0.0
    conc = top1 if ranked else 0.0

    # Region 1: refraction rays converging onto a caustic focal envelope
    ray_h = h * (0.35 if compact else 0.46)
    cr.set_source_rgba(1, 1, 1, 0.05)
    for i in range(1, 6):
        cr.move_to(0, ray_h * i / 6)
        cr.line_to(w, ray_h * i / 6)
    cr.set_line_width(0.5)
    cr.stroke()
    src_x, src_y = w * 0.05, ray_h * 0.5
    med_x = w * 0.30
    focus_x = w * 0.72
    n_rays = 17
    spread = ray_h * (0.04 + 0.30 * (1.0 - conc))
    # curved medium
    cr.set_source_rgba(*BLUE, 0.55)
    cr.set_line_width(1.6)
    for k in range(0, 41):
        yy = ray_h * 0.08 + (ray_h * 0.84) * k / 40.0
        xx = med_x + math.sin(k / 40.0 * math.pi * 3) * 6
        (cr.move_to if k == 0 else cr.line_to)(xx, yy)
    cr.stroke()
    for i in range(n_rays):
        t = i / (n_rays - 1)
        yy = ray_h * 0.12 + ray_h * 0.76 * t
        mx = med_x + math.sin(t * math.pi * 3) * 6
        fy = src_y + (t - 0.5) * 2.0 * spread
        mix = i / (n_rays - 1)
        cr.set_source_rgba(BLUE[0] * (1 - mix) + PINK[0] * mix, BLUE[1] * (1 - mix) + PINK[1] * mix, BLUE[2] * (1 - mix) + PINK[2] * mix, 0.35)
        cr.set_line_width(0.9)
        cr.move_to(src_x, src_y)
        cr.line_to(mx, yy)
        cr.line_to(focus_x, fy)
        cr.stroke()
    # focal envelope glow
    if ranked:
        glow = cairo.RadialGradient(focus_x, src_y, 1, focus_x, src_y, 8 + 34 * conc)
        glow.add_color_stop_rgba(0.0, 1, 1, 1, 0.85)
        glow.add_color_stop_rgba(0.4, *BLUE, 0.55)
        glow.add_color_stop_rgba(1.0, *PINK, 0.0)
        cr.set_source(glow)
        cr.arc(focus_x, src_y, 8 + 34 * conc, 0, 2 * math.pi)
        cr.fill()
    _text(cr, 6, 13, "optics focus" if w < 410 else "output distribution concentration", 10, MUTED)
    ta = st.get("a_tau")
    p4 = st.get("phi4")
    head = f"A_tau={ta if ta is not None else 'n/a'}  Phi_4={('%.3f' % p4) if isinstance(p4, (int, float)) else 'n/a'}"
    _text(cr, max(6.0, w - 6 - 7.0 * _FS * len(head)), 13, head, 10, BLUE)

    # Region 2: ranked probability bars inside a Presentation Team '87 optical bandpass corridor
    top = ray_h + (8 if compact else 14)
    bars_h = h * (0.27 if compact else 0.29)
    pad_x = 12.0
    plot_w = max(40.0, w - 2.0 * pad_x)
    # Subtle horizontal drafting divider separating Optical Focus and Simplex
    cr.set_source_rgba(*INK, 0.10)
    cr.set_line_width(0.8)
    cr.move_to(pad_x, top - 6)
    cr.line_to(w - pad_x, top - 6)
    cr.stroke()

    _text(cr, pad_x, top + 6, "simplex (tau_min / tau_max)" if w < 410 else "output distribution simplex  (bandpass [tau_min, tau_max])", 9.5 if compact else 10, MUTED)
    base_y = top + bars_h
    bar_span = bars_h * (0.56 if compact else 0.64)
    lo, hi = float(st["tau_min"]), float(st["tau_max"])
    band_y = base_y - bar_span * min(1.0, hi)
    band_h = max(2.0, bar_span * (min(1.0, hi) - min(1.0, lo)))
    # Crisp optical blue bandpass corridor inside inset drafting margins (zero muddy edge-to-edge fill)
    cr.set_source_rgba(*BLUE, 0.075)
    cr.rectangle(pad_x, band_y, plot_w, band_h)
    cr.fill()
    cr.set_source_rgba(*INK, 0.14)
    cr.set_line_width(0.8)
    cr.move_to(pad_x, base_y)
    cr.line_to(w - pad_x, base_y)
    cr.stroke()

    shown = ranked[:6]
    if shown:
        bw = (plot_w - 8) / max(6, len(shown))
        for i, (name, p) in enumerate(shown):
            bh = bar_span * p
            x = pad_x + 4 + i * bw
            col = PINK if i == 0 else BLUE
            cr.set_source_rgba(*col, 0.86)
            cr.rectangle(x + 2, base_y - bh, bw - 6, bh)
            cr.fill()
            _text(cr, x + 2, base_y + 11, name[:8], 9, INK)
            _text(cr, x + 2, base_y - bh - 3, f"{p:.2f}", 9, MUTED)
    else:
        cr.set_source_rgba(*INK, 0.12)
        cr.set_line_width(0.8)
        cr.rectangle(pad_x, band_y, plot_w, band_h)
        cr.stroke()
        _text(
            cr,
            w * 0.5,
            band_y + band_h * 0.5 + 3.5,
            "awaiting output distribution probes" if w < 660 else "awaiting output distribution probes  |  run eval or probe to stream simplex",
            9.5 if compact else 10,
            MUTED,
            center=True,
        )
    cr.set_source_rgba(*BLUE, 0.52)
    cr.set_dash([4, 3])
    for tv, tlbl in ((lo, f"tau_min {lo:.2f}"), (hi, f"tau_max {hi:.2f}")):
        yy = base_y - bar_span * min(1.0, tv)
        cr.move_to(pad_x, yy)
        cr.line_to(w - pad_x, yy)
        if not compact and w >= 460:
            _text(cr, w - pad_x - 66, yy - 3, tlbl, 8.2, MUTED)
    cr.set_line_width(0.8)
    cr.stroke()
    cr.set_dash([])

    # Region 3: A_tau trajectory sparkline + OLS regression trendline and VPIN gauge
    ty = base_y + (20 if compact else 24)
    cr.set_source_rgba(*INK, 0.10)
    cr.set_line_width(0.8)
    cr.move_to(pad_x, ty - 11)
    cr.line_to(w - pad_x, ty - 11)
    cr.stroke()
    th = max(14.0, h - ty - (22 if compact else 26))
    traj = [float(v) for v in st["trajectory"]][-32:]
    ols_lbl = "A_tau trajectory"
    ols_fit = None
    if len(traj) >= 4:
        reg = OnlineLinearRegression(window=len(traj))
        for idx_t, val_t in enumerate(traj):
            ols_fit = reg.update(float(idx_t), val_t)
        ols_lbl = f"A_tau trajectory  OLS slope={ols_fit['slope']:+.2f} R2={ols_fit['r_squared']:.2f}"
    _text(cr, pad_x, ty, ols_lbl, 9.5 if compact else 10, MUTED)
    if len(traj) >= 2:
        mx = max(max(traj), 1.0)
        cr.set_source_rgb(*BLUE)
        cr.set_line_width(1.5)
        for i, v in enumerate(traj):
            x = pad_x + plot_w * i / (len(traj) - 1)
            y = ty + 5 + th - (th * v / mx)
            (cr.move_to if i == 0 else cr.line_to)(x, y)
        cr.stroke()
        if ols_fit is not None:
            y0_val = max(0.0, min(mx, ols_fit["intercept"]))
            y1_val = max(0.0, min(mx, ols_fit["intercept"] + ols_fit["slope"] * (len(traj) - 1)))
            cr.set_source_rgba(*PINK, 0.78)
            cr.set_line_width(1.0)
            cr.set_dash([4, 3])
            cr.move_to(pad_x, ty + 5 + th - (th * y0_val / mx))
            cr.line_to(w - pad_x, ty + 5 + th - (th * y1_val / mx))
            cr.stroke()
            cr.set_dash([])
    elif len(traj) == 1:
        cr.set_source_rgb(*BLUE)
        cr.arc(w / 2, ty + th / 2, 3, 0, 2 * math.pi)
        cr.fill()
    gy = h - (7 if compact else 12)
    vp = st.get("vpin")
    vp_txt = f"{float(vp):.2f}" if isinstance(vp, (int, float)) else "--"
    _text(cr, pad_x, gy - 2, "VPIN", 8.5 if compact else 9, MUTED)
    bar_x = pad_x + 36.0
    bar_w = max(24.0, w - bar_x - pad_x - 36.0)
    cr.set_source_rgba(*INK, 0.10)
    cr.rectangle(bar_x, gy - 9, bar_w, 7)
    cr.fill()
    if isinstance(vp, (int, float)):
        cr.set_source_rgb(*(PINK if vp > 0.5 else BLUE))
        cr.rectangle(bar_x, gy - 9, bar_w * max(0.0, min(1.0, float(vp))), 7)
        cr.fill()
    _text(cr, w - pad_x - 28.0, gy - 2, vp_txt, 8.5 if compact else 9, MUTED)


def render_halbwachs(cr: cairo.Context, w: float, h: float, state: Mapping[str, Any] | None) -> None:
    st = dict(new_canvas_state())
    st.update(state or {})
    _use_theme(st.get("theme"))
    cr.set_source_rgb(*BG)
    cr.paint()
    if w <= 8 or h <= 8:
        return
    _set_scale(w, st.get("font_scale", 1.0))
    compact = h < 250 or w < 420
    _text(
        cr,
        w / 2,
        14 if compact else 16,
        "Synchronous Mealy Controller  6 -> 3" if compact else "Synchronous Mealy Controller  6 -> 3 quotient",
        11 if compact else 12,
        INK,
        mono=False,
        center=True,
    )
    # dashed verification wrapper P'
    box_y = 20.0 if compact else 26.0
    box_h = h * (0.55 if compact else 0.60)
    cr.set_source_rgb(*INK)
    cr.set_line_width(1.0)
    cr.new_path()
    cr.set_dash([6, 4])
    cr.rectangle(10, box_y, w - 20, box_h)
    cr.stroke()
    cr.set_dash([])
    _text(cr, 16, box_y + 13, "P'", 10 if compact else 11, INK, mono=False)
    r = min(19.0 if compact else 34.0, (w - 40) / 8.5, box_h * 0.22)
    cy = box_y + box_h * (0.43 if compact else 0.50)
    xs = [w * 0.20, w * 0.50, w * 0.80]
    for name, x in zip(QUOTIENT_STATES, xs):
        active = name == st["halbwachs"]
        cr.new_path()
        if active:
            cr.set_source_rgba(*PINK, 0.85)
            cr.arc(x, cy, r, 0, 2 * math.pi)
            cr.fill()
        cr.new_path()
        cr.set_source_rgb(*INK)
        cr.set_line_width(1.1)
        cr.arc(x, cy, r, 0, 2 * math.pi)
        cr.stroke()
        _text(cr, x, cy + 3, name.split("_")[0], 10 if compact else 11, (0.05, 0.05, 0.07) if active else INK, center=True)
        _text(cr, x, cy + r + (11 if compact else 14), name.split("_", 1)[1].lower(), 8 if compact else 9, MUTED, center=True)
        # self-loop on top
        cr.new_path()
        cr.set_source_rgb(*INK)
        cr.set_line_width(0.9)
        loop_r = 6 if compact else 8
        cr.arc(x, cy - r - loop_r, loop_r, 0.15 * math.pi, 0.85 * math.pi + math.pi)
        cr.stroke()
    arrows = [(0, 1, "cont? / ESC!"), (1, 2, "taint? / CONT!"), (2, 0, "reset? / RDY!")]
    curve_drop = min(24.0 if compact else 34.0, max(14.0, (box_y + box_h) - (cy + r) - 10.0))
    for a, b, label in arrows:
        x1, x2 = xs[a], xs[b]
        yoff = -5 if a < b else 18
        cr.new_path()
        cr.set_source_rgb(*INK)
        cr.set_line_width(0.9)
        if a < b:
            cr.move_to(x1 + r, cy + yoff)
            cr.line_to(x2 - r, cy + yoff)
            cr.stroke()
            cr.move_to(x2 - r, cy + yoff)
            cr.rel_line_to(-6, -3)
            cr.rel_line_to(0, 6)
            cr.close_path()
            cr.fill()
            _text(cr, (x1 + x2) / 2, cy + yoff - 7, label, 7.5 if compact else 8, MUTED, center=True)
        else:
            cr.new_path()
            cr.move_to(x1 - r, cy + r)
            cr.curve_to(x1 - r, cy + r + curve_drop, x2 + r, cy + r + curve_drop, x2 + r, cy + r)
            cr.stroke()
            _text(cr, (x1 + x2) / 2, min(box_y + box_h - 4, cy + r + curve_drop + 4), label, 7.5 if compact else 8, MUTED, center=True)
    # settled self-loop label above C0
    _text(cr, xs[0], max(box_y + 11, cy - r - (15 if compact else 20)), "settled? / NO_TRADE!", 7.5 if compact else 8, MUTED, center=True)
    # observers
    oy = box_y + box_h + (10 if compact else 14)
    _text(cr, 14, oy + 2, "past-time observers", 9 if compact else 10, MUTED, mono=False)
    passed, total = int(st["observers_passed"]), int(st["observers_total"])
    n_pills = max(1, min(len(OBSERVERS), total))
    pill_w = (w - 24) / float(n_pills)
    pill_h = 16.0 if compact else 20.0
    pill_y = oy + (7 if compact else 12)
    short_obs = ("O1 NoTaint", "O2 NoTrade", "O3 Bound", "O4 Pre")
    for i, name in enumerate(OBSERVERS[:n_pills]):
        x = 12 + i * pill_w
        ok = i < passed or passed >= total
        cr.new_path()
        cr.set_source_rgba(*(BLUE if ok else AMBER), 0.22)
        cr.rectangle(x, pill_y, pill_w - 6, pill_h)
        cr.fill()
        cr.new_path()
        cr.set_source_rgb(*(BLUE if ok else AMBER))
        cr.set_line_width(0.8)
        cr.rectangle(x, pill_y, pill_w - 6, pill_h)
        cr.stroke()
        lbl = short_obs[i] if (pill_w < 105 and i < len(short_obs)) else name
        _text(cr, x + 4, pill_y + (11.5 if compact else 14), lbl, 7.5 if compact else 8, INK)
    last = st.get("last_input")
    _text(cr, 14, h - 5, f"state={st['halbwachs']}  last_input={last if last else 'n/a'}", 8.5 if compact else 9, MUTED)


def _radar_grid_geometry(width: float, height: float, n: int) -> tuple[int, int, float, float, float, float]:
    w = max(120.0, float(width))
    h = max(90.0, float(height))
    x0, y0 = 14.0, 30.0
    avail_w = max(60.0, w - 28.0)
    avail_h = max(32.0, h - 54.0)
    cols = max(5, min(25, int(math.ceil(math.sqrt(max(1, n) * (avail_w / max(1.0, avail_h)))))))
    rows = max(1, int(math.ceil(max(1, n) / float(cols))))
    gap = 3.0
    cell_w = max(8.0, (avail_w - gap * (cols - 1)) / float(cols))
    cell_h = max(8.0, min(cell_w, (avail_h - gap * (rows - 1)) / float(rows)))
    cell = min(cell_w, cell_h, 24.0)
    return cols, rows, x0, y0, cell, gap


def hit_test_flip_radar(
    x: float,
    y: float,
    width: float,
    height: float,
    cells: Sequence[Mapping[str, Any]],
) -> dict[str, Any] | None:
    """Return the cell dict under pointer (x, y) on the Flip Radar grid, or None."""
    n = len(cells)
    if n == 0:
        return None
    cols, _rows, x0, y0, cell, gap = _radar_grid_geometry(width, height, n)
    stride = cell + gap
    if x < x0 or y < y0:
        return None
    c = int((x - x0) // stride)
    r = int((y - y0) // stride)
    if c < 0 or c >= cols or r < 0:
        return None
    if (x - (x0 + c * stride)) > cell or (y - (y0 + r * stride)) > cell:
        return None
    idx = r * cols + c
    if 0 <= idx < n:
        return dict(cells[idx])
    return None


def render_flip_radar(
    cr: Any,
    width: float,
    height: float,
    cells: Sequence[Mapping[str, Any]],
    *,
    selected_item_id: str | None = None,
    font_scale: float = 1.0,
    theme: Mapping[str, Any] | None = None,
) -> None:
    """Draw the clickable Flip Radar matrix (blue=agree OK, pink=flipped/disagree, amber=all miss)."""
    w, h = max(120.0, float(width)), max(90.0, float(height))
    _set_scale(w, font_scale)
    _use_theme(theme)
    cr.set_source_rgb(*BG)
    cr.rectangle(0, 0, w, h)
    cr.fill()

    n = len(cells)
    n_ok = sum(1 for c in cells if c.get("status") == "agree_ok")
    n_flip = sum(1 for c in cells if c.get("status") == "flipped")
    n_miss = sum(1 for c in cells if c.get("status") == "all_miss")
    n_ops = sum(1 for c in cells if c.get("status") == "operational")
    ops_tail = f", {n_ops} ops" if n_ops else ""
    _text(cr, 14, 18, f"Cross-Model Discordance Matrix ({n} items: {n_ok} ok, {n_flip} discordant, {n_miss} miss{ops_tail})", 11, INK, mono=False)

    if n == 0:
        _text(cr, 14, h * 0.55, "no indexed item_ids yet (click cells for cross-model diff + discordance analysis)", 9, MUTED)
        return

    cols, _rows, x0, y0, cell, gap = _radar_grid_geometry(w, h, n)
    stride = cell + gap
    for idx, cinfo in enumerate(cells):
        r = idx // cols
        c = idx % cols
        cx = x0 + c * stride
        cy = y0 + r * stride
        if cy + cell > h - 18:
            break
        st_kind = str(cinfo.get("status") or "ungraded")
        if st_kind == "flipped":
            col = PINK
            alpha = 0.85
            glyph = "!"
        elif st_kind == "all_miss":
            col = AMBER
            alpha = 0.85
            glyph = "x"
        elif st_kind == "agree_ok":
            col = BLUE
            alpha = 0.42
            glyph = ""
        elif st_kind == "operational":
            col = BLUE
            alpha = 0.65
            glyph = "T"
        else:
            col = MUTED
            alpha = 0.30
            glyph = ""
        cr.new_path()
        cr.set_source_rgba(*col, alpha)
        cr.rectangle(cx, cy, cell, cell)
        cr.fill()
        is_sel = selected_item_id and str(cinfo.get("item_id")) == str(selected_item_id)
        cr.new_path()
        cr.set_source_rgb(*(INK if is_sel else col))
        cr.set_line_width(2.0 if is_sel else 0.7)
        cr.rectangle(cx, cy, cell, cell)
        cr.stroke()
        if glyph and cell >= 12.0:
            _text(cr, cx + cell * 0.5, cy + cell * 0.78, glyph, max(7.0, min(10.0, cell * 0.65)), BG if st_kind != "agree_ok" else INK, center=True)

    sel_txt = f"selected={selected_item_id}" if selected_item_id else "click any cell -> cross-model diff + 0-token discordance analysis"
    _text(cr, 14, h - 6, sel_txt, 8.5, MUTED)


if Gtk is not None:

    class CausticOpticsCanvas(Gtk.DrawingArea):
        def __init__(self) -> None:
            super().__init__()
            self.state: dict[str, Any] = new_canvas_state()
            self.font_scale = 1.0
            self.theme: dict[str, Any] | None = None
            self.set_size_request(80, 80)
            self.connect("draw", self._on_draw)

        def set_state(self, state: Mapping[str, Any]) -> None:
            self.state = dict(state)
            self.queue_draw()

        def set_font_scale(self, scale: float) -> None:
            self.font_scale = float(scale)
            self.queue_draw()

        def set_theme(self, theme: Mapping[str, Any] | None) -> None:
            self.theme = dict(theme) if theme else None
            self.queue_draw()

        def _on_draw(self, widget: Any, cr: cairo.Context) -> bool:
            w = max(1, int(widget.get_allocated_width()))
            h = max(1, int(widget.get_allocated_height()))
            st = self.state
            key = (
                w,
                h,
                round(float(self.font_scale), 3),
                tuple(sorted((str(k), repr(v)) for k, v in (self.theme or {}).items())),
                st.get("a_tau"),
                st.get("phi4"),
                st.get("vpin"),
                st.get("halbwachs"),
                len(st.get("history") or ()),
                len(st.get("probs") or ()),
                repr(st.get("probs")),
            )
            if getattr(self, "_mfdb_key", None) != key or getattr(self, "_mfdb_surf", None) is None:
                surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, w, h)
                render_optics(cairo.Context(surf), w, h, {**st, 'font_scale': self.font_scale, 'theme': self.theme})
                surf.flush()
                self._mfdb_surf = surf
                self._mfdb_key = key
            cr.set_source_surface(self._mfdb_surf, 0.0, 0.0)
            cr.paint()
            return False

    class HalbwachsAutomatonCanvas(Gtk.DrawingArea):
        def __init__(self) -> None:
            super().__init__()
            self.state: dict[str, Any] = new_canvas_state()
            self.font_scale = 1.0
            self.theme: dict[str, Any] | None = None
            self.set_size_request(80, 80)
            self.connect("draw", self._on_draw)

        def set_state(self, state: Mapping[str, Any]) -> None:
            self.state = dict(state)
            self.queue_draw()

        def set_font_scale(self, scale: float) -> None:
            self.font_scale = float(scale)
            self.queue_draw()

        def set_theme(self, theme: Mapping[str, Any] | None) -> None:
            self.theme = dict(theme) if theme else None
            self.queue_draw()

        def _on_draw(self, widget: Any, cr: cairo.Context) -> bool:
            w = max(1, int(widget.get_allocated_width()))
            h = max(1, int(widget.get_allocated_height()))
            st = self.state
            key = (
                w,
                h,
                round(float(self.font_scale), 3),
                tuple(sorted((str(k), repr(v)) for k, v in (self.theme or {}).items())),
                st.get("halbwachs"),
                st.get("last_input"),
                st.get("last_output"),
                st.get("observers_passed"),
                st.get("observers_total"),
            )
            if getattr(self, "_mfdb_key", None) != key or getattr(self, "_mfdb_surf", None) is None:
                surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, w, h)
                render_halbwachs(cairo.Context(surf), w, h, {**st, 'font_scale': self.font_scale, 'theme': self.theme})
                surf.flush()
                self._mfdb_surf = surf
                self._mfdb_key = key
            cr.set_source_surface(self._mfdb_surf, 0.0, 0.0)
            cr.paint()
            return False

    class FlipRadarCanvas(Gtk.DrawingArea):
        """Clickable Cairo Flip Radar widget: clicking any cell triggers on_select_item(item_id, latest_seq)."""

        def __init__(self, on_select_item: Any = None) -> None:
            super().__init__()
            self.cells: list[dict[str, Any]] = []
            self.selected_item_id: str | None = None
            self.font_scale = 1.0
            self.theme: dict[str, Any] | None = None
            self.on_select_item = on_select_item
            self.set_size_request(120, 96)
            try:
                from gi.repository import Gdk
                self.add_events(Gdk.EventMask.BUTTON_PRESS_MASK)
            except Exception:
                pass
            self.connect("draw", self._on_draw)
            self.connect("button-press-event", self._on_click)

        def set_cells(self, cells: Sequence[Mapping[str, Any]], *, selected_item_id: str | None = None) -> None:
            self.cells = [dict(c) for c in cells]
            if selected_item_id is not None:
                self.selected_item_id = selected_item_id
            self.queue_draw()

        def set_font_scale(self, scale: float) -> None:
            self.font_scale = float(scale)
            self.queue_draw()

        def set_theme(self, theme: Mapping[str, Any] | None) -> None:
            self.theme = dict(theme) if theme else None
            self.queue_draw()

        def _on_draw(self, widget: Any, cr: cairo.Context) -> bool:
            render_flip_radar(
                cr,
                widget.get_allocated_width(),
                widget.get_allocated_height(),
                self.cells,
                selected_item_id=self.selected_item_id,
                font_scale=self.font_scale,
                theme=self.theme,
            )
            return False

        def _on_click(self, widget: Any, event: Any) -> bool:
            hit = hit_test_flip_radar(
                float(event.x),
                float(event.y),
                widget.get_allocated_width(),
                widget.get_allocated_height(),
                self.cells,
            )
            if hit is not None:
                self.selected_item_id = str(hit["item_id"])
                self.queue_draw()
                if self.on_select_item is not None:
                    self.on_select_item(self.selected_item_id, int(hit.get("latest_seq", 0)))
                return True
            return False
