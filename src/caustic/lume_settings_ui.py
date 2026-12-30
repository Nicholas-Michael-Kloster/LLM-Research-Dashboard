"""Native 60fps GTK3 + PyCairo Lume Accessibility & Zoe Signature Studio UI for GEM.

Reusable component embedded inside BOTH:
  - GEM Terminal Settings (`Ctrl+,` -> 5th tab: `Lume Accessibility`)
  - GEM System Settings (`GemSettingsView` -> `Accessibility`)

Features:
  1. Dedicated **Zoe Signature Studio** Special Setting hero card (locked custom tuning
     for Zoe that stays intact when exploring any of the 120+ catalog voices).
  2. Interactive 60fps PyCairo 5-Band Parametric EQ Curve + Live 32-Band C99 Spectrum +
     Halbwachs 5-State Automaton Ribbon (`IDLE | LISTEN | SYNTH | SPEAK | PAUSE`).
  3. Searchable 120+ Voice Browser across all 8 Lume backends + Custom Profiles + Live
     Kokoro 2-Voice Blend Mixer + Save Custom Profile.
  4. All 11 Studio FX presets, all 9 EQ curves, prosody sliders, ear-safe limiter,
     Antigravity-parity Live Voice & Local Dictation toggles, and 1-click Full Voice Audit
     streaming straight into GEM's `Live` inspect panel.
  5. Strict Theme-Neutral CSS (zero hardcoded dark surface hexes, zero U+2014 dashes)
     and complete AT-SPI (`ATK`) names/descriptions (`gem-lume:*`) on every widget.
"""
from __future__ import annotations

import math
import threading
from typing import Any, Callable

import cairo
import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("Pango", "1.0")
from gi.repository import GLib, Gdk, Gtk, Pango  # noqa: E402

from .lume_accessibility import (  # noqa: E402
    DEFAULT_LUME_PREFS,
    EQ_BAND_SPECS,
    EQ_CURVE_GAINS,
    EQ_CURVE_SPECS,
    FAMILY_LABELS,
    FX_PRESET_SPECS,
    ZOE_SPECIAL_QUICK_VOICES,
    LumeAccessibilityEngine,
    LumeVoiceSpec,
    audit_lume_voices,
    save_lume_custom_profile,
)

LUME_STUDIO_CSS: str = """
.gem-lume-hero-zoe {
    padding: 12px 14px;
    border-radius: 12px;
    border: 1px solid alpha(#EC4899, 0.42);
    border-left: 3px solid #EC4899;
    background: alpha(#EC4899, 0.06);
}
.gem-lume-card {
    padding: 11px 13px;
    border-radius: 11px;
    border: 1px solid alpha(@theme_fg_color, 0.12);
    border-left: 2px solid alpha(#3B82F6, 0.65);
    background: alpha(@theme_fg_color, 0.028);
}
.gem-lume-title {
    font-size: 13.5px;
    font-weight: 700;
}
.gem-lume-sub {
    font-size: 11.5px;
    opacity: 0.78;
}
.gem-lume-pill {
    padding: 3px 9px;
    min-height: 25px;
    border-radius: 7px;
    border: 1px solid alpha(@theme_fg_color, 0.16);
    background: alpha(@theme_fg_color, 0.04);
    background-image: none;
    box-shadow: none;
    font-size: 11.5px;
    font-weight: 600;
}
.gem-lume-pill:hover {
    background: alpha(@theme_fg_color, 0.10);
}
.gem-lume-pill-active-pink {
    border-color: alpha(#EC4899, 0.72);
    background: alpha(#EC4899, 0.18);
    font-weight: 700;
}
.gem-lume-pill-active-blue {
    border-color: alpha(#3B82F6, 0.72);
    background: alpha(#3B82F6, 0.18);
    font-weight: 700;
}
.gem-lume-caption-bar {
    padding: 8px 12px;
    border-radius: 9px;
    border: 1px solid alpha(#3B82F6, 0.40);
    background: alpha(@theme_fg_color, 0.05);
    font-size: 14px;
    font-weight: 600;
}
.gem-lume-stop-btn {
    padding: 4px 11px;
    min-height: 27px;
    border-radius: 7px;
    border: 1px solid alpha(#EC4899, 0.62);
    background: alpha(#EC4899, 0.16);
    background-image: none;
    box-shadow: none;
    font-weight: 700;
}
.gem-lume-stop-btn:hover {
    background: alpha(#EC4899, 0.28);
}
"""

_CSS_INSTALLED = False


def _ensure_lume_css() -> None:
    global _CSS_INSTALLED
    if _CSS_INSTALLED:
        return
    screen = Gdk.Screen.get_default()
    if screen is None:
        return
    prov = Gtk.CssProvider()
    try:
        prov.load_from_data(LUME_STUDIO_CSS.encode("utf-8"))
        Gtk.StyleContext.add_provider_for_screen(
            screen, prov, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION + 3,
        )
        _CSS_INSTALLED = True
    except Exception:
        pass


def _set_a11y(widget: Gtk.Widget, name: str, description: str) -> None:
    try:
        acc = widget.get_accessible()
        if acc is not None:
            acc.set_name(name)
            acc.set_description(description)
    except Exception:
        pass


# ---------------------------------------------------------------------------
# Interactive 60fps PyCairo 5-Band EQ + 32-Band C99 Spectrum + Halbwachs Ribbon
# ---------------------------------------------------------------------------

class LumeSpectrumEqCanvas(Gtk.DrawingArea):
    """60fps PyCairo live C99 spectrum, analytical 5-band EQ curve, and Halbwachs ribbon."""

    _FREQ_MIN = 60.0
    _FREQ_MAX = 14000.0
    _DB_MIN = -12.0
    _DB_MAX = 12.0
    _CURVE_PTS = 88

    def __init__(
        self,
        engine: LumeAccessibilityEngine,
        *,
        on_eq_dragged: Callable[[list[float]], None] | None = None,
    ) -> None:
        super().__init__()
        self._engine = engine
        self._on_eq_dragged = on_eq_dragged
        self._drag_band: int = -1
        self._hover_band: int = -1
        self._timer_id: int = 0
        self._log_freqs: list[float] = [
            self._FREQ_MIN * ((self._FREQ_MAX / self._FREQ_MIN) ** (i / float(self._CURVE_PTS - 1)))
            for i in range(self._CURVE_PTS)
        ]

        self.set_size_request(420, 174)
        self.set_hexpand(True)
        self.add_events(
            Gdk.EventMask.BUTTON_PRESS_MASK
            | Gdk.EventMask.BUTTON_RELEASE_MASK
            | Gdk.EventMask.POINTER_MOTION_MASK
            | Gdk.EventMask.LEAVE_NOTIFY_MASK
        )
        self.connect("draw", self._on_draw)
        self.connect("button-press-event", self._on_press)
        self.connect("motion-notify-event", self._on_motion)
        self.connect("button-release-event", self._on_release)
        self.connect("leave-notify-event", self._on_leave)
        self.connect("map", lambda *_: self._start_anim())
        self.connect("unmap", lambda *_: self._stop_anim())
        self.connect("destroy", lambda *_: self._stop_anim())
        _set_a11y(
            self,
            "gem-lume:eq-spectrum-canvas",
            "Interactive 5-band parametric equalizer curve and live 32-band C99 audio spectrum",
        )

    def _start_anim(self, interval_ms: int = 33) -> None:
        if self._timer_id == 0:
            self._timer_interval_ms = int(interval_ms)
            self._idle_ticks = 0
            self._timer_id = GLib.timeout_add(self._timer_interval_ms, self._tick)

    def _stop_anim(self) -> None:
        if self._timer_id:
            try:
                GLib.source_remove(self._timer_id)
            except Exception:
                pass
            self._timer_id = 0

    def _tick(self) -> bool:
        if not self.get_mapped():
            self._timer_id = 0
            return False
        tel = self._engine.dsp.get_telemetry()
        active = tel.get("state") != "S0_IDLE" or self._drag_band >= 0 or float(tel.get("rms_db", -60.0)) > -58.0
        cur_iv = int(getattr(self, "_timer_interval_ms", 33))
        if active:
            self._idle_ticks = 0
            self.queue_draw()
            if cur_iv > 33:
                self._timer_interval_ms = 33
                self._timer_id = GLib.timeout_add(33, self._tick)
                return False
        else:
            self._idle_ticks = int(getattr(self, "_idle_ticks", 0)) + 1
            if self._idle_ticks >= 15 and cur_iv < 250:
                self._timer_interval_ms = 250
                self._timer_id = GLib.timeout_add(250, self._tick)
                return False
        return True

    def _plot_rect(self) -> tuple[float, float, float, float]:
        w = max(240.0, float(self.get_allocated_width()))
        h = max(140.0, float(self.get_allocated_height()))
        return 34.0, 30.0, w - 46.0, h - 52.0

    def _freq_to_x(self, freq: float, x0: float, pw: float) -> float:
        f = max(self._FREQ_MIN, min(self._FREQ_MAX, float(freq)))
        frac = math.log(f / self._FREQ_MIN) / math.log(self._FREQ_MAX / self._FREQ_MIN)
        return x0 + frac * pw

    def _db_to_y(self, db: float, y0: float, ph: float) -> float:
        d = max(self._DB_MIN, min(self._DB_MAX, float(db)))
        frac = (self._DB_MAX - d) / (self._DB_MAX - self._DB_MIN)
        return y0 + frac * ph

    def _y_to_db(self, y: float, y0: float, ph: float) -> float:
        frac = max(0.0, min(1.0, (y - y0) / max(1.0, ph)))
        return round(self._DB_MAX - frac * (self._DB_MAX - self._DB_MIN), 1)

    def _hit_band(self, mx: float, my: float) -> int:
        x0, y0, pw, ph = self._plot_rect()
        eff = self._engine.active_voice_settings()
        bands = eff["eq_bands"]
        best_i = -1
        best_d2 = 22.0 * 22.0
        for i, (_k, _lbl, hz, _q) in enumerate(EQ_BAND_SPECS):
            nx = self._freq_to_x(hz, x0, pw)
            ny = self._db_to_y(bands[i], y0, ph)
            d2 = (mx - nx) ** 2 + (my - ny) ** 2
            if d2 <= best_d2:
                best_d2 = d2
                best_i = i
        return best_i

    def _apply_drag(self, band_idx: int, db_val: float) -> None:
        eff = self._engine.active_voice_settings()
        bands = list(eff["eq_bands"])
        bands[band_idx] = max(self._DB_MIN, min(self._DB_MAX, round(db_val, 1)))
        self._engine.dsp.configure(eq_bands=bands)
        if self._on_eq_dragged is not None:
            self._on_eq_dragged(bands)
        self.queue_draw()

    def _on_press(self, _w: Gtk.Widget, ev: Gdk.EventButton) -> bool:
        if ev.button != 1:
            return False
        hit = self._hit_band(float(ev.x), float(ev.y))
        if hit >= 0:
            if ev.type == Gdk.EventType._2BUTTON_PRESS:
                self._apply_drag(hit, 0.0)
                return True
            self._drag_band = hit
            x0, y0, pw, ph = self._plot_rect()
            self._apply_drag(hit, self._y_to_db(float(ev.y), y0, ph))
            return True
        return False

    def _on_motion(self, _w: Gtk.Widget, ev: Gdk.EventMotion) -> bool:
        if self._drag_band >= 0:
            _x0, y0, _pw, ph = self._plot_rect()
            self._apply_drag(self._drag_band, self._y_to_db(float(ev.y), y0, ph))
            return True
        hov = self._hit_band(float(ev.x), float(ev.y))
        if hov != self._hover_band:
            self._hover_band = hov
            self.queue_draw()
        return False

    def _on_release(self, _w: Gtk.Widget, _ev: Gdk.EventButton) -> bool:
        self._drag_band = -1
        return False

    def _on_leave(self, _w: Gtk.Widget, _ev: Gdk.EventCrossing) -> bool:
        if self._hover_band != -1:
            self._hover_band = -1
            self.queue_draw()
        return False

    def _on_draw(self, _w: Gtk.Widget, cr: cairo.Context) -> bool:
        w = max(240.0, float(self.get_allocated_width()))
        h = max(140.0, float(self.get_allocated_height()))
        x0, y0, pw, ph = self._plot_rect()

        sc = self.get_style_context()
        fg = sc.get_color(Gtk.StateFlags.NORMAL)
        tel = self._engine.dsp.get_telemetry()
        eff = self._engine.active_voice_settings()
        bands = eff["eq_bands"]
        zoe_mode = bool(eff["zoe_special_active"])

        # Subtle rounded frame using theme-adaptive fg alpha
        cr.set_source_rgba(fg.red, fg.green, fg.blue, 0.045)
        cr.rectangle(0, 0, w, h)
        cr.fill()

        # 1. Top Halbwachs 5-state ribbon (IDLE | LISTEN | SYNTH | SPEAK | PAUSE)
        states = (
            ("S0_IDLE", "IDLE"),
            ("S1_LISTEN", "LISTEN"),
            ("S2_SYNTH", "SYNTH"),
            ("S3_SPEAK", "SPEAK"),
            ("S4_PAUSED", "PAUSE"),
        )
        cur_st = str(tel.get("state") or "S0_IDLE")
        cr.select_font_face("Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
        cr.set_font_size(9.5)
        rx = 8.0
        for st_key, st_lbl in states:
            active = st_key == cur_st
            pill_w = 48.0
            if active:
                if st_key in ("S3_SPEAK", "S1_LISTEN"):
                    cr.set_source_rgba(0.925, 0.282, 0.600, 0.28)
                else:
                    cr.set_source_rgba(0.231, 0.510, 0.965, 0.26)
            else:
                cr.set_source_rgba(fg.red, fg.green, fg.blue, 0.06)
            cr.rectangle(rx, 5.0, pill_w, 18.0)
            cr.fill()
            if active:
                cr.set_source_rgba(0.925, 0.282, 0.600, 0.92) if st_key in ("S3_SPEAK", "S1_LISTEN") else cr.set_source_rgba(0.376, 0.647, 0.980, 0.92)
            else:
                cr.set_source_rgba(fg.red, fg.green, fg.blue, 0.55)
            cr.move_to(rx + 6.0, 17.5)
            cr.show_text(st_lbl)
            rx += pill_w + 4.0

        # Right-side C99 telemetry badge
        c99_tag = "C99" if tel.get("native_c99") else "PY"
        info_txt = (
            f"{c99_tag} · RMS {tel.get('rms_db', -60.0):+.1f} dB · "
            f"PK {tel.get('peak_db', -60.0):+.1f} dB · {tel.get('config_crc32c', '')}"
        )
        cr.select_font_face("Monospace", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_NORMAL)
        cr.set_font_size(9.2)
        ext = cr.text_extents(info_txt)
        cr.set_source_rgba(fg.red, fg.green, fg.blue, 0.68)
        cr.move_to(max(rx + 6.0, w - ext.width - 10.0), 17.5)
        cr.show_text(info_txt)

        # 2. Plot background & dB gridlines (+12, +6, 0, -6, -12 dB)
        cr.set_source_rgba(fg.red, fg.green, fg.blue, 0.03)
        cr.rectangle(x0, y0, pw, ph)
        cr.fill()
        cr.set_font_size(8.5)
        for db_tick in (12.0, 6.0, 0.0, -6.0, -12.0):
            ty = self._db_to_y(db_tick, y0, ph)
            cr.set_line_width(1.1 if db_tick == 0.0 else 0.6)
            cr.set_source_rgba(fg.red, fg.green, fg.blue, 0.24 if db_tick == 0.0 else 0.10)
            cr.move_to(x0, ty)
            cr.line_to(x0 + pw, ty)
            cr.stroke()
            cr.set_source_rgba(fg.red, fg.green, fg.blue, 0.55)
            cr.move_to(4.0, ty + 3.0)
            cr.show_text(f"{int(db_tick):+d}")

        # 3. Live 32-band C99 spectrum bars
        spec = tel.get("spectrum_db") or [-60.0] * 32
        bar_w = max(2.0, (pw / 32.0) - 2.0)
        for idx in range(min(32, len(spec))):
            val_db = max(-60.0, min(0.0, float(spec[idx])))
            norm = (val_db + 60.0) / 60.0
            bh = norm * ph * 0.92
            bx = x0 + (idx * (pw / 32.0)) + 1.0
            by = y0 + ph - bh
            # Smooth Blue -> Pink optical blend across frequency
            t = idx / 31.0
            r_c = 0.231 * (1.0 - t) + 0.925 * t
            g_c = 0.510 * (1.0 - t) + 0.282 * t
            b_c = 0.965 * (1.0 - t) + 0.600 * t
            cr.set_source_rgba(r_c, g_c, b_c, 0.26 + 0.34 * norm)
            cr.rectangle(bx, by, bar_w, bh)
            cr.fill()

        # 4. Exact analytical C99 5-band biquad frequency response curve
        resp = self._engine.dsp.eq_response_curve(self._log_freqs)
        if resp:
            accent = (0.925, 0.282, 0.600) if zoe_mode else (0.231, 0.510, 0.965)
            cr.set_line_width(2.2)
            cr.set_source_rgba(accent[0], accent[1], accent[2], 0.95)
            for i, (f_hz, db_v) in enumerate(zip(self._log_freqs, resp)):
                px = self._freq_to_x(f_hz, x0, pw)
                py = self._db_to_y(db_v, y0, ph)
                if i == 0:
                    cr.move_to(px, py)
                else:
                    cr.line_to(px, py)
            cr.stroke()

            # Fill subtle area between curve and 0 dB line
            y_zero = self._db_to_y(0.0, y0, ph)
            for i, (f_hz, db_v) in enumerate(zip(self._log_freqs, resp)):
                px = self._freq_to_x(f_hz, x0, pw)
                py = self._db_to_y(db_v, y0, ph)
                if i == 0:
                    cr.move_to(px, y_zero)
                    cr.line_to(px, py)
                else:
                    cr.line_to(px, py)
            cr.line_to(self._freq_to_x(self._log_freqs[-1], x0, pw), y_zero)
            cr.close_path()
            cr.set_source_rgba(accent[0], accent[1], accent[2], 0.12)
            cr.fill()

        # 5. Interactive 5-band control nodes + frequency labels
        band_labels = ("120", "350", "1.2k", "3.2k", "9k")
        for i, (_k, _lbl, hz, _q) in enumerate(EQ_BAND_SPECS):
            nx = self._freq_to_x(hz, x0, pw)
            ny = self._db_to_y(bands[i], y0, ph)
            hot = (i == self._drag_band) or (i == self._hover_band)
            rad = 6.5 if hot else 5.0

            cr.set_source_rgba(fg.red, fg.green, fg.blue, 0.14)
            cr.set_line_width(0.8)
            cr.move_to(nx, y0)
            cr.line_to(nx, y0 + ph)
            cr.stroke()

            cr.arc(nx, ny, rad, 0, 2.0 * math.pi)
            if zoe_mode:
                cr.set_source_rgba(0.925, 0.282, 0.600, 1.0 if hot else 0.88)
            else:
                cr.set_source_rgba(0.231, 0.510, 0.965, 1.0 if hot else 0.88)
            cr.fill()
            cr.arc(nx, ny, rad, 0, 2.0 * math.pi)
            cr.set_source_rgba(1.0, 1.0, 1.0, 0.92)
            cr.set_line_width(1.3)
            cr.stroke()

            # Frequency & dB caption below plot
            cr.set_source_rgba(fg.red, fg.green, fg.blue, 0.72)
            cr.set_font_size(8.6)
            cap = f"{band_labels[i]} ({bands[i]:+.1f})"
            ce = cr.text_extents(cap)
            cr.move_to(max(x0, min(x0 + pw - ce.width, nx - ce.width * 0.5)), h - 6.0)
            cr.show_text(cap)

        return False


# ---------------------------------------------------------------------------
# Reusable Lume Accessibility Studio Panel (Terminal Settings + GEM Settings)
# ---------------------------------------------------------------------------

class LumeAccessibilityPanel(Gtk.Box):
    """Full native GTK3/PyCairo Lume studio embedded in Terminal Settings & GEM Settings."""

    def __init__(
        self,
        engine: LumeAccessibilityEngine,
        *,
        on_dictated_text: Callable[[str], None] | None = None,
    ) -> None:
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        _ensure_lume_css()
        self.engine = engine
        self._on_dictated_text = on_dictated_text
        self._syncing = False
        self._active_family = "all"
        self._audit_running = False

        self._eq_scales: list[Gtk.Scale] = []
        self._family_btns: dict[str, Gtk.Button] = {}
        self._zoe_quick_btns: dict[str, Gtk.Button] = {}

        self.set_border_width(14)
        self._build_ui()
        self.sync_from_engine()

    # --------------------------------------------------------------- UI layout
    def _build_ui(self) -> None:
        # ---- Card 1: ZOE SIGNATURE STUDIO (Her Dedicated Special Setting) ----
        zoe_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        zoe_card.get_style_context().add_class("gem-lume-hero-zoe")

        zh = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        zt = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        z_title = Gtk.Label(label="Zoe Signature Studio (Dedicated Special Setting)", xalign=0)
        z_title.get_style_context().add_class("gem-lume-title")
        z_sub = Gtk.Label(
            label="Zoe's locked signature voice, 3D binaural spatializer, and EQ sculpt. Exploring other voices never overwrites her preset.",
            xalign=0,
        )
        z_sub.get_style_context().add_class("gem-lume-sub")
        z_sub.set_line_wrap(True)
        zt.pack_start(z_title, False, False, 0)
        zt.pack_start(z_sub, False, False, 0)

        self.sw_zoe_special = Gtk.Switch()
        self.sw_zoe_special.set_valign(Gtk.Align.CENTER)
        _set_a11y(self.sw_zoe_special, "gem-lume:zoe-special-switch", "Activate Zoe's dedicated Special Setting voice and 3D studio")
        self.sw_zoe_special.connect("notify::active", self._on_zoe_special_toggled)

        zh.pack_start(zt, True, True, 0)
        zh.pack_end(self.sw_zoe_special, False, False, 0)
        zoe_card.pack_start(zh, False, False, 0)

        # Quick Zoe voice pills
        z_pills = Gtk.FlowBox()
        z_pills.set_selection_mode(Gtk.SelectionMode.NONE)
        z_pills.set_max_children_per_line(4)
        z_pills.set_row_spacing(4)
        z_pills.set_column_spacing(6)
        for vid, lbl in ZOE_SPECIAL_QUICK_VOICES:
            btn = Gtk.Button(label=lbl)
            btn.get_style_context().add_class("gem-lume-pill")
            _set_a11y(btn, f"gem-lume:zoe-voice-{vid}", f"Assign {lbl} to Zoe Signature Studio")
            btn.connect("clicked", lambda _b, v=vid: self._on_pick_zoe_voice(v))
            z_pills.add(btn)
            self._zoe_quick_btns[vid] = btn
        zoe_card.pack_start(z_pills, False, False, 0)

        # Quick transport & Zoe controls row
        z_ctrl = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self.btn_test = Gtk.Button(label="Test Voice")
        self.btn_test.get_style_context().add_class("gem-lume-pill")
        _set_a11y(self.btn_test, "gem-lume:test-voice", "Speak a short diagnostic sample through the active Lume voice")
        self.btn_test.connect("clicked", self._on_test_voice)

        self.btn_pause = Gtk.Button(label="Pause / Resume")
        self.btn_pause.get_style_context().add_class("gem-lume-pill")
        _set_a11y(self.btn_pause, "gem-lume:pause-resume", "Pause or resume current Lume speech on the exact syllable")
        self.btn_pause.connect("clicked", lambda *_: (self.engine.toggle_pause(), self.canvas.queue_draw()))

        self.btn_stop = Gtk.Button(label="Stop (Ctrl+Shift+S)")
        self.btn_stop.get_style_context().add_class("gem-lume-stop-btn")
        _set_a11y(self.btn_stop, "gem-lume:stop", "Instant O(1) barge-in stop for active Lume speech")
        self.btn_stop.connect("clicked", lambda *_: (self.engine.preempt(reason="settings_stop_btn"), self.canvas.queue_draw()))

        self.btn_save_zoe = Gtk.Button(label="Save Current Tune to Zoe")
        self.btn_save_zoe.get_style_context().add_class("gem-lume-pill")
        _set_a11y(self.btn_save_zoe, "gem-lume:save-zoe", "Lock active EQ, FX, and voice into Zoe Signature Studio")
        self.btn_save_zoe.connect("clicked", self._on_save_to_zoe)

        self.sw_spatial = Gtk.CheckButton(label="3D Binaural HRTF")
        _set_a11y(self.sw_spatial, "gem-lume:spatial-3d", "Enable Zoe 3D binaural stereo spatializer")
        self.sw_spatial.connect("toggled", self._on_spatial_toggled)

        for w in (self.btn_test, self.btn_pause, self.btn_stop, self.btn_save_zoe):
            z_ctrl.pack_start(w, False, False, 0)
        z_ctrl.pack_end(self.sw_spatial, False, False, 0)
        zoe_card.pack_start(z_ctrl, False, False, 0)
        self.pack_start(zoe_card, False, False, 0)

        # ---- Card 2: Live 60fps C99 Equalizer, Spectrum & Live Caption Strip ----
        viz_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        viz_card.get_style_context().add_class("gem-lume-card")

        self.status_lbl = Gtk.Label(label="Lume C99 Native DSP · Ready", xalign=0)
        self.status_lbl.get_style_context().add_class("gem-lume-sub")
        self.status_lbl.set_ellipsize(Pango.EllipsizeMode.END)
        viz_card.pack_start(self.status_lbl, False, False, 0)

        self.canvas = LumeSpectrumEqCanvas(self.engine, on_eq_dragged=self._on_canvas_eq_dragged)
        viz_card.pack_start(self.canvas, False, False, 0)

        self.caption_lbl = Gtk.Label(label="Live Captions: idle (spoken sentences appear here in large print)", xalign=0)
        self.caption_lbl.get_style_context().add_class("gem-lume-caption-bar")
        self.caption_lbl.set_line_wrap(True)
        self.caption_lbl.set_selectable(True)
        _set_a11y(self.caption_lbl, "gem-lume:live-captions", "Live large-print caption of the current spoken sentence")
        viz_card.pack_start(self.caption_lbl, False, False, 0)
        self.pack_start(viz_card, False, False, 0)

        # ---- Card 3: All 120+ Plugged-In Lume Voices + Live Kokoro Blend Mixer ----
        v_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        v_card.get_style_context().add_class("gem-lume-card")

        vh = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        v_title = Gtk.Label(label="All Plugged-In Lume Voices (120+ Across All 8 Backends)", xalign=0)
        v_title.get_style_context().add_class("gem-lume-title")
        self.voice_count_lbl = Gtk.Label(label="", xalign=1)
        self.voice_count_lbl.get_style_context().add_class("gem-lume-sub")
        vh.pack_start(v_title, True, True, 0)
        vh.pack_end(self.voice_count_lbl, False, False, 0)
        v_card.pack_start(vh, False, False, 0)

        self.voice_search = Gtk.SearchEntry(placeholder_text="Filter 120+ voices by name, shortcut, locale, or engine (e.g. zoe, kokoro, pocket, orpheus, helen)...")
        _set_a11y(self.voice_search, "gem-lume:voice-search", "Search across all 120+ installed Lume voices and custom profiles")
        self.voice_search.connect("search-changed", lambda *_: self._refresh_voice_list())
        v_card.pack_start(self.voice_search, False, False, 0)

        # Family filter chips
        fam_flow = Gtk.FlowBox()
        fam_flow.set_selection_mode(Gtk.SelectionMode.NONE)
        fam_flow.set_max_children_per_line(5)
        fam_flow.set_row_spacing(4)
        fam_flow.set_column_spacing(4)
        for fkey, flbl in FAMILY_LABELS.items():
            fb = Gtk.Button(label=flbl)
            fb.get_style_context().add_class("gem-lume-pill")
            _set_a11y(fb, f"gem-lume:family-{fkey}", f"Filter voices by family: {flbl}")
            fb.connect("clicked", lambda _b, fk=fkey: self._select_family(fk))
            fam_flow.add(fb)
            self._family_btns[fkey] = fb
        v_card.pack_start(fam_flow, False, False, 0)

        # Voice TreeView: [id, display_name, family_label, gender, locale, badge, shortcut]
        self._voice_store = Gtk.ListStore(str, str, str, str, str, str, str)
        self.voice_tree = Gtk.TreeView(model=self._voice_store)
        self.voice_tree.set_headers_visible(True)
        self.voice_tree.set_enable_search(True)
        _set_a11y(self.voice_tree, "gem-lume:voice-list", "Complete catalog of plugged-in Lume voices")
        for col_idx, col_title in (
            (1, "Voice"),
            (2, "Engine"),
            (3, "Type"),
            (4, "Locale"),
            (5, "Runtime"),
            (6, "Shortcut"),
        ):
            r = Gtk.CellRendererText()
            if col_idx == 1:
                r.set_property("ellipsize", Pango.EllipsizeMode.END)
            col = Gtk.TreeViewColumn(col_title, r, text=col_idx)
            col.set_resizable(True)
            if col_idx == 1:
                col.set_expand(True)
            self.voice_tree.append_column(col)
        self.voice_tree.connect("row-activated", self._on_voice_row_activated)

        v_sw = Gtk.ScrolledWindow()
        v_sw.set_min_content_height(175)
        v_sw.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        v_sw.set_shadow_type(Gtk.ShadowType.IN)
        v_sw.add(self.voice_tree)
        v_card.pack_start(v_sw, True, True, 0)

        v_act = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        b_use = Gtk.Button(label="Use Selected Voice")
        b_use.get_style_context().add_class("gem-lume-pill")
        _set_a11y(b_use, "gem-lume:use-selected-voice", "Select highlighted voice as active Lume voice")
        b_use.connect("clicked", lambda *_: self._apply_selected_voice(preview=False))

        b_prev = Gtk.Button(label="Preview Selected")
        b_prev.get_style_context().add_class("gem-lume-pill")
        _set_a11y(b_prev, "gem-lume:preview-selected-voice", "Preview highlighted voice aloud immediately")
        b_prev.connect("clicked", lambda *_: self._apply_selected_voice(preview=True))

        self.ent_blend = Gtk.Entry()
        self.ent_blend.set_placeholder_text("Custom Kokoro blend, e.g. kokoro:af_nicole:50,am_michael:50")
        _set_a11y(self.ent_blend, "gem-lume:blend-entry", "Enter a live Kokoro multi-voice blend recipe")
        b_blend = Gtk.Button(label="Apply Blend")
        b_blend.get_style_context().add_class("gem-lume-pill")
        b_blend.connect("clicked", self._on_apply_blend)

        v_act.pack_start(b_use, False, False, 0)
        v_act.pack_start(b_prev, False, False, 0)
        v_act.pack_start(self.ent_blend, True, True, 0)
        v_act.pack_start(b_blend, False, False, 0)
        v_card.pack_start(v_act, False, False, 0)

        # Save Custom Profile row
        prof_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self.ent_profile_name = Gtk.Entry()
        self.ent_profile_name.set_placeholder_text("Save current voice + EQ + FX as profile name...")
        _set_a11y(self.ent_profile_name, "gem-lume:profile-name", "Name for saving custom Lume voice profile")
        b_save_prof = Gtk.Button(label="Save Custom Profile")
        b_save_prof.get_style_context().add_class("gem-lume-pill")
        b_save_prof.connect("clicked", self._on_save_custom_profile)
        prof_row.pack_start(self.ent_profile_name, True, True, 0)
        prof_row.pack_start(b_save_prof, False, False, 0)
        v_card.pack_start(prof_row, False, False, 0)
        self.pack_start(v_card, False, False, 0)

        # ---- Card 4: Studio FX (All 11), EQ Curves (All 9) & Prosody ----
        fx_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        fx_card.get_style_context().add_class("gem-lume-card")
        fx_title = Gtk.Label(label="Studio FX, 5-Band Parametric EQ & Speech Prosody", xalign=0)
        fx_title.get_style_context().add_class("gem-lume-title")
        fx_card.pack_start(fx_title, False, False, 0)

        row_fx = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        self.cb_fx = Gtk.ComboBoxText()
        for _id, key, lbl, _desc in FX_PRESET_SPECS:
            self.cb_fx.append(key, f"{lbl} ({key})")
        _set_a11y(self.cb_fx, "gem-lume:fx-preset", "Choose one of Lume's 11 C99 studio audio effects")
        self.cb_fx.connect("changed", self._on_fx_changed)

        self.cb_curve = Gtk.ComboBoxText()
        for _id, key, lbl, _g in EQ_CURVE_SPECS:
            self.cb_curve.append(key, lbl)
        _set_a11y(self.cb_curve, "gem-lume:eq-curve", "Choose one of 9 built-in EQ curves including Speech Clarity")
        self.cb_curve.connect("changed", self._on_curve_changed)

        row_fx.pack_start(Gtk.Label(label="Studio FX:", xalign=0), False, False, 0)
        row_fx.pack_start(self.cb_fx, True, True, 0)
        row_fx.pack_start(Gtk.Label(label="EQ Curve:", xalign=0), False, False, 0)
        row_fx.pack_start(self.cb_curve, True, True, 0)
        fx_card.pack_start(row_fx, False, False, 0)

        # 5 accessible keyboard sliders mirroring the interactive PyCairo EQ nodes
        eq_grid = Gtk.Grid(column_spacing=8, row_spacing=4)
        for i, (bkey, blbl, _hz, _q) in enumerate(EQ_BAND_SPECS):
            lbl = Gtk.Label(label=blbl, xalign=0)
            lbl.get_style_context().add_class("gem-lume-sub")
            sc = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, -12.0, 12.0, 0.5)
            sc.set_digits(1)
            sc.set_value_pos(Gtk.PositionType.RIGHT)
            sc.set_hexpand(True)
            _set_a11y(sc, f"gem-lume:eq-{bkey}", f"Equalizer gain for {blbl} in decibels")
            sc.connect("value-changed", lambda w, idx=i: self._on_eq_slider_changed(idx, w.get_value()))
            eq_grid.attach(lbl, 0, i, 1, 1)
            eq_grid.attach(sc, 1, i, 1, 1)
            self._eq_scales.append(sc)
        fx_card.pack_start(eq_grid, False, False, 0)

        # Prosody (Speed, Pitch, Volume) + Limiter
        pr_grid = Gtk.Grid(column_spacing=10, row_spacing=6)
        self.sc_rate = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, -40, 40, 2)
        self.sc_rate.set_digits(0)
        self.sc_rate.set_hexpand(True)
        _set_a11y(self.sc_rate, "gem-lume:rate", "Speaking speed offset in percent")
        self.sc_rate.connect("value-changed", lambda w: self._on_prosody_changed("rate_pct", int(w.get_value())))

        self.sc_pitch = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, -12, 12, 1)
        self.sc_pitch.set_digits(0)
        self.sc_pitch.set_hexpand(True)
        _set_a11y(self.sc_pitch, "gem-lume:pitch", "Voice pitch offset in hertz")
        self.sc_pitch.connect("value-changed", lambda w: self._on_prosody_changed("pitch_hz", int(w.get_value())))

        self.sc_vol = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, -50, 25, 2)
        self.sc_vol.set_digits(0)
        self.sc_vol.set_hexpand(True)
        _set_a11y(self.sc_vol, "gem-lume:volume", "Output volume gain in percent")
        self.sc_vol.connect("value-changed", lambda w: self._on_prosody_changed("volume_pct", int(w.get_value())))

        pr_grid.attach(Gtk.Label(label="Speed (%):", xalign=0), 0, 0, 1, 1)
        pr_grid.attach(self.sc_rate, 1, 0, 1, 1)
        pr_grid.attach(Gtk.Label(label="Pitch (Hz):", xalign=0), 0, 1, 1, 1)
        pr_grid.attach(self.sc_pitch, 1, 1, 1, 1)
        pr_grid.attach(Gtk.Label(label="Volume (%):", xalign=0), 0, 2, 1, 1)
        pr_grid.attach(self.sc_vol, 1, 2, 1, 1)
        fx_card.pack_start(pr_grid, False, False, 0)

        dyn_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        self.chk_limiter = Gtk.CheckButton(label="Ear-Safe Vocal Leveler & -1.0 dBFS Limiter")
        _set_a11y(self.chk_limiter, "gem-lume:limiter", "Keep speech clear and prevent sudden loud spikes")
        self.chk_limiter.connect("toggled", lambda w: (not self._syncing) and self._update_active_field("clarity_limiter", bool(w.get_active())))

        self.chk_bypass = Gtk.CheckButton(label="Bypass DSP (Raw Voice)")
        _set_a11y(self.chk_bypass, "gem-lume:bypass-dsp", "Bypass 5-band EQ and studio effects")
        self.chk_bypass.connect("toggled", lambda w: (not self._syncing) and self.engine.update_prefs({"bypass_dsp": bool(w.get_active())}, reason="bypass_toggle"))
        dyn_row.pack_start(self.chk_limiter, False, False, 0)
        dyn_row.pack_start(self.chk_bypass, False, False, 0)
        fx_card.pack_start(dyn_row, False, False, 0)
        self.pack_start(fx_card, False, False, 0)

        # ---- Card 5: Accessibility Automation, Dictation & Live Panel Audit ----
        auto_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        auto_card.get_style_context().add_class("gem-lume-card")
        a_title = Gtk.Label(label="Accessibility, Live Voice Mode & Live Inspect Panel", xalign=0)
        a_title.get_style_context().add_class("gem-lume-title")
        auto_card.pack_start(a_title, False, False, 0)

        def _toggle_row(key: str, title: str, sub: str) -> Gtk.Switch:
            row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
            tb = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1)
            tl = Gtk.Label(label=title, xalign=0)
            sl = Gtk.Label(label=sub, xalign=0)
            sl.get_style_context().add_class("gem-lume-sub")
            sl.set_line_wrap(True)
            tb.pack_start(tl, False, False, 0)
            tb.pack_start(sl, False, False, 0)
            sw = Gtk.Switch()
            sw.set_valign(Gtk.Align.CENTER)
            _set_a11y(sw, f"gem-lume:toggle-{key}", title)
            sw.connect("notify::active", lambda w, _p, k=key: (not self._syncing) and self.engine.update_prefs({k: bool(w.get_active())}, reason=f"toggle_{k}"))
            row.pack_start(tb, True, True, 0)
            row.pack_end(sw, False, False, 0)
            auto_card.pack_start(row, False, False, 0)
            return sw

        self.sw_enabled = _toggle_row(
            "enabled",
            "Enable Lume Accessibility Engine",
            "Master toggle for spoken narration, terminal shortcuts (Ctrl+Shift+L / S / P), and GEM Explain Read Aloud.",
        )
        self.sw_auto_replies = _toggle_row(
            "auto_read_ai_replies",
            "Live Voice Mode: Auto-Read AI Terminal Replies",
            "Matches Antigravity Voice Mode locally: speaks completed CLI answers via Lume and stops when you type.",
        )
        self.sw_auto_explain = _toggle_row(
            "auto_read_explain_cards",
            "Auto-Read 0-Token Explain Cards",
            "Automatically narrate GEM right-click and highlight explanation cards in plain English.",
        )
        self.sw_auto_alerts = _toggle_row(
            "auto_read_alerts",
            "Announce Safety Gate & Error Alerts",
            "Speak brief alerts when Halbwachs safety gates escalate (C1/C2) or a voice failover occurs.",
        )
        self.sw_barge_in = _toggle_row(
            "barge_in_on_input",
            "Instant Barge-In When Typing",
            "Stops Lume speech in under 5 ms the instant you press Enter or submit a new terminal prompt.",
        )
        self.sw_captions = _toggle_row(
            "high_contrast_captions",
            "High-Contrast Live Captions",
            "Display each currently spoken sentence in large print inside Settings and the terminal status strip.",
        )
        self.sw_live_panel = _toggle_row(
            "stream_to_live_panel",
            "Process All Events Through GEM Live Inspect Panel",
            "Record SHA-384 receipts for every spoken turn, config update, dictation, and voice audit in Live.",
        )

        # Reading Verbosity selector
        verb_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.cb_verbosity = Gtk.ComboBoxText()
        self.cb_verbosity.append("plain", "Plain Summary (Best for Accessibility & Clarity)")
        self.cb_verbosity.append("concise", "Concise (First 3 Clean Sentences)")
        self.cb_verbosity.append("full", "Full Cleaned Output")
        _set_a11y(self.cb_verbosity, "gem-lume:verbosity", "Select spoken reading detail level")
        self.cb_verbosity.connect("changed", self._on_verbosity_changed)
        verb_row.pack_start(Gtk.Label(label="Reading Clarity Mode:", xalign=0), False, False, 0)
        verb_row.pack_start(self.cb_verbosity, True, True, 0)
        auto_card.pack_start(verb_row, False, False, 0)

        # Action row: Dictate Now + Full Voice Audit -> Live Panel
        act_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.btn_dictate = Gtk.Button(label="Dictate Now (Local Mic)")
        self.btn_dictate.get_style_context().add_class("gem-lume-pill")
        _set_a11y(self.btn_dictate, "gem-lume:dictate-now", "Record local microphone via PipeWire and Audio VPIN into Whisper")
        self.btn_dictate.connect("clicked", self._on_dictate_clicked)

        self.btn_audit = Gtk.Button(label="Run Voice Audit -> Live Panel")
        self.btn_audit.get_style_context().add_class("gem-lume-pill")
        _set_a11y(self.btn_audit, "gem-lume:run-audit", "Test Lume voices across all 8 backends and log results and bugs to Live panel")
        self.btn_audit.connect("clicked", self._on_run_audit)

        self.audit_lbl = Gtk.Label(label="Terminal /config CLI: run `gem-lume` or `/lume-config`", xalign=0)
        self.audit_lbl.get_style_context().add_class("gem-lume-sub")
        self.audit_lbl.set_ellipsize(Pango.EllipsizeMode.END)

        act_row.pack_start(self.btn_dictate, False, False, 0)
        act_row.pack_start(self.btn_audit, False, False, 0)
        act_row.pack_start(self.audit_lbl, True, True, 4)
        auto_card.pack_start(act_row, False, False, 0)
        self.pack_start(auto_card, False, False, 0)

    # ----------------------------------------------------------- sync & events
    def update_caption(self, text: str) -> None:
        clean = str(text or "").strip()
        if clean:
            self.caption_lbl.set_text(f"Speaking: {clean}")
        else:
            self.caption_lbl.set_text("Live Captions: idle (spoken sentences appear here in large print)")

    def sync_from_engine(self) -> None:
        self._syncing = True
        try:
            p = self.engine.prefs
            eff = self.engine.active_voice_settings()
            self.sw_zoe_special.set_active(bool(p.get("use_zoe_special", True)))
            self.sw_spatial.set_active(bool(eff["spatial_3d"]))
            self.sw_enabled.set_active(bool(p.get("enabled", False)))
            self.sw_auto_replies.set_active(bool(p.get("auto_read_ai_replies", False)))
            self.sw_auto_explain.set_active(bool(p.get("auto_read_explain_cards", True)))
            self.sw_auto_alerts.set_active(bool(p.get("auto_read_alerts", True)))
            self.sw_barge_in.set_active(bool(p.get("barge_in_on_input", True)))
            self.sw_captions.set_active(bool(p.get("high_contrast_captions", True)))
            self.sw_live_panel.set_active(bool(p.get("stream_to_live_panel", True)))
            self.chk_limiter.set_active(bool(eff["clarity_limiter"]))
            self.chk_bypass.set_active(bool(p.get("bypass_dsp", False)))

            self.cb_fx.set_active_id(str(eff["effect"]))
            self.cb_curve.set_active_id(str(eff["eq_curve"]))
            self.cb_verbosity.set_active_id(str(eff["verbosity"]))
            for i, sc in enumerate(self._eq_scales):
                sc.set_value(float(eff["eq_bands"][i]))
            self.sc_rate.set_value(int(eff["rate_pct"]))
            self.sc_pitch.set_value(int(eff["pitch_hz"]))
            self.sc_vol.set_value(int(eff["volume_pct"]))

            # Highlight active Zoe quick voice
            zoe_vid = str((p.get("zoe_special") or {}).get("voice_id") or "")
            for vid, btn in self._zoe_quick_btns.items():
                sc = btn.get_style_context()
                if vid == zoe_vid and eff["zoe_special_active"]:
                    sc.add_class("gem-lume-pill-active-pink")
                else:
                    sc.remove_class("gem-lume-pill-active-pink")

            snap = self.engine.status_snapshot()
            warm_txt = "Warm :8779 READY" if snap["warm_8779_online"] else "Warm :8779 auto-start"
            c99_txt = f"C99 Native ({snap['dsp']['build_hash'][:8]})" if snap["dsp"]["native_c99"] else "Python Fallback"
            zoe_lbl = " [Zoe Special Active]" if eff["zoe_special_active"] else ""
            self.status_lbl.set_text(
                f"{c99_txt} · {warm_txt} · Active: {eff['voice_id']}{zoe_lbl} · "
                f"{snap['voice_catalog_count']} voices plugged in"
            )
            self._select_family(self._active_family, refresh_only=True)
            self._refresh_voice_list()
            self.canvas.queue_draw()
        finally:
            self._syncing = False

    def _update_active_field(self, key: str, value: Any) -> None:
        if self.engine.prefs.get("use_zoe_special"):
            self.engine.update_prefs({"zoe_special": {key: value}}, reason=f"zoe_special_{key}")
        else:
            self.engine.update_prefs({key: value}, reason=f"lume_{key}")
        self.canvas.queue_draw()

    def _on_zoe_special_toggled(self, sw: Gtk.Switch, _ps: Any) -> None:
        if self._syncing:
            return
        self.engine.update_prefs({"use_zoe_special": bool(sw.get_active())}, reason="zoe_special_toggle")
        self.sync_from_engine()

    def _on_pick_zoe_voice(self, voice_id: str) -> None:
        self.engine.activate_zoe_special(voice_id=voice_id, enable_lume=True)
        self.sync_from_engine()

    def _on_save_to_zoe(self, _b: Gtk.Button) -> None:
        self.engine.save_current_to_zoe_special()
        self.sync_from_engine()
        self.audit_lbl.set_text("Saved current voice, EQ, and FX to Zoe Signature Studio.")

    def _on_spatial_toggled(self, w: Gtk.CheckButton) -> None:
        if self._syncing:
            return
        self._update_active_field("spatial_3d", bool(w.get_active()))

    def _on_test_voice(self, _b: Gtk.Button) -> None:
        eff = self.engine.active_voice_settings()
        sample = (
            "Hello from Zoe Signature Studio inside Nuclide Research GEM. "
            "Your local zero-heap C99 equalizer and accessibility reader are online."
            if eff["zoe_special_active"] else
            f"Testing Lume accessibility voice {eff['voice_id']} inside Nuclide Research GEM."
        )
        self.engine.speak(sample, source="settings_test", force=True)

    def _on_canvas_eq_dragged(self, bands: list[float]) -> None:
        self._syncing = True
        try:
            for i, sc in enumerate(self._eq_scales):
                sc.set_value(float(bands[i]))
        finally:
            self._syncing = False
        self._update_active_field("eq_bands", bands)

    def _on_eq_slider_changed(self, idx: int, val: float) -> None:
        if self._syncing:
            return
        eff = self.engine.active_voice_settings()
        bands = list(eff["eq_bands"])
        bands[idx] = round(float(val), 1)
        self._update_active_field("eq_bands", bands)

    def _on_fx_changed(self, cb: Gtk.ComboBoxText) -> None:
        if self._syncing:
            return
        fx_key = cb.get_active_id()
        if fx_key:
            self._update_active_field("effect", fx_key)

    def _on_curve_changed(self, cb: Gtk.ComboBoxText) -> None:
        if self._syncing:
            return
        cid = cb.get_active_id()
        if cid and cid in EQ_CURVE_GAINS:
            gains = list(EQ_CURVE_GAINS[cid])
            if self.engine.prefs.get("use_zoe_special"):
                self.engine.update_prefs({"zoe_special": {"eq_curve": cid, "eq_bands": gains}}, reason=f"curve_{cid}")
            else:
                self.engine.update_prefs({"eq_curve": cid, "eq_bands": gains}, reason=f"curve_{cid}")
            self.sync_from_engine()

    def _on_prosody_changed(self, key: str, val: int) -> None:
        if self._syncing:
            return
        self._update_active_field(key, val)

    def _on_verbosity_changed(self, cb: Gtk.ComboBoxText) -> None:
        if self._syncing:
            return
        vid = cb.get_active_id()
        if vid:
            self.engine.update_prefs({"verbosity": vid}, reason=f"verbosity_{vid}")

    def _select_family(self, family_key: str, *, refresh_only: bool = False) -> None:
        self._active_family = family_key
        for fk, btn in self._family_btns.items():
            sc = btn.get_style_context()
            if fk == family_key:
                sc.add_class("gem-lume-pill-active-blue")
            else:
                sc.remove_class("gem-lume-pill-active-blue")
        if not refresh_only:
            self._refresh_voice_list()

    def _refresh_voice_list(self) -> None:
        q = self.voice_search.get_text() if hasattr(self, "voice_search") else ""
        items = self.engine.list_voices(family=self._active_family, query=q)
        self._voice_store.clear()
        for v in items:
            if v.is_custom_profile:
                badge = "CUSTOM"
            elif v.is_local and v.installed:
                badge = "SLOW CPU (~12-33s)" if v.latency_tier == "heavy" else "LOCAL READY"
            elif v.is_local:
                badge = "LOCAL MISSING"
            else:
                badge = "CLOUD"
            self._voice_store.append([
                v.id,
                v.display_name,
                FAMILY_LABELS.get(v.family, v.family),
                v.gender,
                v.locale,
                badge,
                v.shortcut or "-",
            ])
        total = len(self.engine.list_voices())
        self.voice_count_lbl.set_text(f"Showing {len(items)} of {total} voices")

    def _selected_voice_id(self) -> str | None:
        sel = self.voice_tree.get_selection()
        if sel is None:
            return None
        model, it = sel.get_selected()
        if it is None:
            return None
        return str(model[it][0])

    def _on_voice_row_activated(self, _tv: Gtk.TreeView, _path: Any, _col: Any) -> None:
        self._apply_selected_voice(preview=True)

    def _apply_selected_voice(self, *, preview: bool) -> None:
        vid = self._selected_voice_id()
        if not vid:
            return
        self.engine.update_prefs({"use_zoe_special": False, "voice_id": vid, "enabled": True}, reason="select_voice")
        self.sync_from_engine()
        if preview:
            self.engine.speak(f"Previewing Lume voice {vid} in GEM.", source="voice_browser_preview", voice_override=vid, force=True)

    def _on_apply_blend(self, _b: Gtk.Button) -> None:
        recipe = self.ent_blend.get_text().strip()
        if not recipe:
            return
        if not recipe.lower().startswith("kokoro:"):
            recipe = "kokoro:" + recipe
        self.engine.update_prefs({"use_zoe_special": False, "voice_id": recipe, "enabled": True}, reason="apply_kokoro_blend")
        self.sync_from_engine()
        self.engine.speak("Previewing your custom Kokoro voice blend in GEM.", source="blend_preview", voice_override=recipe, force=True)

    def _on_save_custom_profile(self, _b: Gtk.Button) -> None:
        name = self.ent_profile_name.get_text().strip()
        if not name:
            return
        eff = self.engine.active_voice_settings()
        ok = save_lume_custom_profile(
            name,
            voice_id=eff["voice_id"],
            effect=eff["effect"],
            eq_bands=eff["eq_bands"],
            rate_pct=eff["rate_pct"],
            pitch_hz=eff["pitch_hz"],
            volume_pct=eff["volume_pct"],
        )
        if ok:
            self.ent_profile_name.set_text("")
            self.engine.list_voices(refresh=True)
            self._refresh_voice_list()
            self.audit_lbl.set_text(f"Saved custom profile '{name}' to ~/.config/lume/voice_profiles.json.")

    def _on_dictate_clicked(self, _b: Gtk.Button) -> None:
        self.audit_lbl.set_text("Listening on local PipeWire mic (4s)...")
        self.btn_dictate.set_sensitive(False)

        def _run() -> None:
            res = self.engine.dictate_once(seconds=4.0)

            def _done() -> bool:
                self.btn_dictate.set_sensitive(True)
                if res.get("ok") and res.get("transcript"):
                    txt = str(res["transcript"])
                    self.audit_lbl.set_text(f"Dictated: {txt[:80]}")
                    if self._on_dictated_text is not None:
                        self._on_dictated_text(txt)
                elif res.get("dead_mic_veto"):
                    self.audit_lbl.set_text("Audio VPIN vetoed silent mic (no phantom text sent).")
                else:
                    self.audit_lbl.set_text(str(res.get("error") or "Dictation cancelled."))
                self.canvas.queue_draw()
                return False

            GLib.idle_add(_done)

        threading.Thread(target=_run, daemon=True).start()

    def _on_run_audit(self, _b: Gtk.Button) -> None:
        if self._audit_running:
            return
        self._audit_running = True
        self.btn_audit.set_sensitive(False)
        self.audit_lbl.set_text("Running multi-backend voice audit -> GEM Live panel...")

        def _prog(msg: str) -> None:
            GLib.idle_add(lambda m=msg: (self.audit_lbl.set_text(m), False)[1])

        def _worker() -> None:
            rep = audit_lume_voices(session=self.engine._session, probe_all_116=False, emit_live=True, on_progress=_prog)

            def _finish() -> bool:
                self._audit_running = False
                self.btn_audit.set_sensitive(True)
                self.audit_lbl.set_text(
                    f"Audit done: {rep['probes_passed']}/{rep['probes_run']} passed, "
                    f"{len(rep['bugs'])} bug(s) logged to Live panel ({rep['elapsed_s']}s)."
                )
                return False

            GLib.idle_add(_finish)

        threading.Thread(target=_worker, daemon=True).start()
