"""1-Bit Monochrome Cairo Logic-Trace Strip (`10 ns/div` SEQ/SINK Analyzer) for GEM.

Clean-room Cairo GTK3 widget inspired by crisp 1-bit monochrome logic-analyzer
timing diagrams (`TIM-RD-50ns_delay` 10 ns/div oscilloscope precedent):
  - Strictly theme-neutral (`@theme_fg_color` ink on transparent surface; zero
    hardcoded hex backgrounds or light/dark theme assumptions)
  - 8 digital 1-bit kernel & hardware interlock channels:
      PROPOSE | ALLOW | TAINT | TMR_SEU | FFTV_VETO | ROD_BUSY | TIER_MUX | CORE0_ACK
  - Fixed 64-sample circular SEQ/SINK ring buffer with O(1) append, cursor delta
    timing (`dt_us`), freeze-on-fault latch, and 1-click SEQ Replay / Freeze controls
  - Zero impact on 6,000-row stress latency (lazy queue_draw only when visible)

Constitutional Invariants:
  advisory_only=True, clinical_action_authorized=False, cure_claim=False,
  wet_lab_validation_required=True, sentience_claimed=False,
  zoe_clone_claimed=False, l5_agi_qualified=False.
"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from typing import Any, Mapping

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gtk  # noqa: E402

LOGIC_TRACE_CHANNELS: tuple[str, ...] = (
    "PROPOSE",
    "ALLOW",
    "TAINT",
    "TMR_SEU",
    "FFTV_VETO",
    "ROD_BUSY",
    "TIER_MUX",
    "CORE0_ACK",
)


@dataclass(frozen=True)
class LogicTraceSample:
    tick: int
    bits: int  # 8-bit mask aligned to LOGIC_TRACE_CHANNELS
    dt_us: float
    label: str = ""


class LogicTraceRing:
    """Headless 64-sample SEQ/SINK 1-bit waveform buffer (testable without GTK display)."""

    def __init__(self, capacity: int = 64) -> None:
        self.capacity = max(8, int(capacity))
        self._samples: deque[LogicTraceSample] = deque(maxlen=self.capacity)
        self.frozen: bool = False
        self.freeze_reason: str = ""
        self.cursor_a: int = 0
        self.cursor_b: int = 0

    def record(
        self,
        *,
        tick: int,
        propose: bool = False,
        allow: bool = False,
        taint: bool = False,
        tmr_seu: bool = False,
        fftv_veto: bool = False,
        rod_busy: bool = False,
        tier_mux: bool = False,
        core0_ack: bool = False,
        dt_us: float = 0.0,
        label: str = "",
        auto_freeze_on_fault: bool = True,
    ) -> bool:
        if self.frozen:
            return False
        bits = (
            ((1 if propose else 0) << 0)
            | ((1 if allow else 0) << 1)
            | ((1 if taint else 0) << 2)
            | ((1 if tmr_seu else 0) << 3)
            | ((1 if fftv_veto else 0) << 4)
            | ((1 if rod_busy else 0) << 5)
            | ((1 if tier_mux else 0) << 6)
            | ((1 if core0_ack else 0) << 7)
        )
        self._samples.append(LogicTraceSample(tick=int(tick), bits=bits, dt_us=float(dt_us), label=str(label)[:24]))
        self.cursor_b = max(0, len(self._samples) - 1)
        self.cursor_a = max(0, self.cursor_b - 1)
        if auto_freeze_on_fault and (tmr_seu or fftv_veto):
            self.frozen = True
            self.freeze_reason = "TMR_SEU" if tmr_seu else "FFTV_VETO"
        return True

    def record_from_turn(self, turn: Mapping[str, Any], *, tick: int = 0) -> bool:
        verdict = turn.get("verdict") or {}
        cern = (turn.get("cern_interlock") or {}).get("status") or {}
        tmr = (turn.get("cern_interlock") or {}).get("tmr") or {}
        prop = turn.get("proposal") or {}
        violations = verdict.get("violations") or []
        return self.record(
            tick=tick or len(self._samples) + 1,
            propose=True,
            allow=bool(verdict.get("allowed")),
            taint=any("TAINT" in str(v).upper() for v in violations),
            tmr_seu=bool(tmr.get("seu")),
            fftv_veto=bool(cern.get("fftv_lea_active")) or any("FFTV" in str(v).upper() for v in violations),
            rod_busy=bool(cern.get("xoff_active")) or not bool(verdict.get("allowed")),
            tier_mux=bool(cern.get("active_clock") == "TTCCLK"),
            core0_ack=bool(turn.get("enclave_running")),
            dt_us=float(turn.get("gate_elapsed_us") or 0.0),
            label=str(prop.get("svc") or "TURN"),
            auto_freeze_on_fault=True,
        )

    def clear_freeze(self) -> None:
        self.frozen = False
        self.freeze_reason = ""

    def samples(self) -> list[LogicTraceSample]:
        return list(self._samples)

    def cursor_delta_us(self) -> float:
        if not self._samples:
            return 0.0
        idx_b = min(self.cursor_b, len(self._samples) - 1)
        return round(float(self._samples[idx_b].dt_us), 2)

    def snapshot(self) -> dict[str, Any]:
        return {
            "channels": list(LOGIC_TRACE_CHANNELS),
            "sample_count": len(self._samples),
            "capacity": self.capacity,
            "frozen": self.frozen,
            "freeze_reason": self.freeze_reason,
            "cursor_dt_us": self.cursor_delta_us(),
        }


class LogicTraceCanvas:
    """GTK3 1-bit monochrome Cairo Logic-Trace Strip (`10 ns/div` SEQ/SINK visual)."""

    def __init__(self, ring: LogicTraceRing | None = None) -> None:
        self.ring = ring or LogicTraceRing(capacity=64)
        self.widget = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        self.widget.get_style_context().add_class("gem-systat-card")

        hdr = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self.title_lbl = Gtk.Label(
            label="1-Bit Logic Trace (SEQ/SINK 10 ns/div) | 8 Channels | Ready",
            xalign=0,
        )
        self.title_lbl.get_style_context().add_class("gem-systat-badge")
        self.freeze_btn = Gtk.ToggleButton(label="Freeze")
        self.freeze_btn.set_can_focus(False)
        self.freeze_btn.get_style_context().add_class("burp-mini-btn")
        self.freeze_btn.connect("toggled", self._on_freeze_toggled)

        self.replay_btn = Gtk.Button(label="SEQ Pulse")
        self.replay_btn.set_can_focus(False)
        self.replay_btn.get_style_context().add_class("burp-mini-btn")
        self.replay_btn.connect("clicked", self._on_seq_pulse)

        hdr.pack_start(self.title_lbl, True, True, 0)
        hdr.pack_end(self.replay_btn, False, False, 0)
        hdr.pack_end(self.freeze_btn, False, False, 0)
        self.widget.pack_start(hdr, False, False, 0)

        self.area = Gtk.DrawingArea()
        self.area.set_size_request(-1, 138)
        self.area.connect("draw", self._on_draw)
        self.widget.pack_start(self.area, False, False, 0)

        # Seed initial clean idle baseline sample so strip renders immediately
        if not self.ring.samples():
            self.ring.record(tick=0, propose=False, allow=True, dt_us=0.0, label="IDLE", auto_freeze_on_fault=False)
        self._sync_header()

    def _on_freeze_toggled(self, btn: Gtk.ToggleButton) -> None:
        if btn.get_active():
            self.ring.frozen = True
            if not self.ring.freeze_reason:
                self.ring.freeze_reason = "MANUAL"
        else:
            self.ring.clear_freeze()
        self._sync_header()
        self.area.queue_draw()

    def _on_seq_pulse(self, *_args: Any) -> None:
        """Emit a deterministic SEQ test pulse (clears freeze if needed) for live verification."""
        self.ring.clear_freeze()
        if self.freeze_btn.get_active():
            self.freeze_btn.set_active(False)
        n = len(self.ring.samples())
        self.ring.record(
            tick=n + 1,
            propose=True,
            allow=(n % 2 == 0),
            rod_busy=(n % 2 == 1),
            tier_mux=True,
            core0_ack=(n % 2 == 0),
            dt_us=31.4,
            label="SEQ_TEST",
            auto_freeze_on_fault=False,
        )
        self._sync_header()
        self.area.queue_draw()

    def push_turn(self, turn: Mapping[str, Any], *, tick: int = 0) -> None:
        self.ring.record_from_turn(turn, tick=tick)
        if self.ring.frozen and not self.freeze_btn.get_active():
            self.freeze_btn.set_active(True)
        self._sync_header()
        if self.widget.get_visible():
            self.area.queue_draw()

    def push_sample(self, **kwargs: Any) -> None:
        self.ring.record(**kwargs)
        if self.ring.frozen and not self.freeze_btn.get_active():
            self.freeze_btn.set_active(True)
        self._sync_header()
        if self.widget.get_visible():
            self.area.queue_draw()

    def _sync_header(self) -> None:
        snap = self.ring.snapshot()
        state = f"FROZEN:{snap['freeze_reason']}" if snap["frozen"] else "LIVE"
        self.title_lbl.set_text(
            f"1-Bit Logic Trace (SEQ/SINK 10 ns/div) | {state} | "
            f"samples={snap['sample_count']}/{snap['capacity']} | dt={snap['cursor_dt_us']:.1f} us"
        )

    def _on_draw(self, area: Gtk.DrawingArea, cr: Any) -> bool:
        alloc = area.get_allocation()
        w = max(120, alloc.width)
        h = max(96, alloc.height)

        sc = area.get_style_context()
        fg = sc.get_color(Gtk.StateFlags.NORMAL)
        ink_r, ink_g, ink_b = fg.red, fg.green, fg.blue

        left_pad = 78.0
        right_pad = 10.0
        top_pad = 8.0
        bot_pad = 8.0
        plot_w = max(40.0, w - left_pad - right_pad)
        plot_h = max(40.0, h - top_pad - bot_pad)
        row_h = plot_h / float(len(LOGIC_TRACE_CHANNELS))

        # Crisp monochrome 10 ns/div vertical graticule lines
        cr.set_line_width(0.6)
        cr.set_source_rgba(ink_r, ink_g, ink_b, 0.14)
        cr.set_dash([2.0, 3.0])
        for div in range(9):
            gx = left_pad + (plot_w * div / 8.0)
            cr.move_to(gx, top_pad)
            cr.line_to(gx, top_pad + plot_h)
            cr.stroke()
        cr.set_dash([])

        samples = self.ring.samples()
        n = max(1, len(samples))
        step_x = plot_w / float(max(8, min(self.ring.capacity, max(16, n))))

        cr.select_font_face("monospace", 0, 0)
        cr.set_font_size(9.5)

        for ch_idx, ch_name in enumerate(LOGIC_TRACE_CHANNELS):
            y_top = top_pad + ch_idx * row_h
            y_hi = y_top + row_h * 0.22
            y_lo = y_top + row_h * 0.80

            # Subtle baseline
            cr.set_line_width(0.5)
            cr.set_source_rgba(ink_r, ink_g, ink_b, 0.12)
            cr.move_to(left_pad, y_lo)
            cr.line_to(left_pad + plot_w, y_lo)
            cr.stroke()

            # Channel label
            cr.set_source_rgba(ink_r, ink_g, ink_b, 0.88)
            cr.move_to(4.0, y_top + row_h * 0.72)
            cr.show_text(ch_name)

            # 1-bit crisp step waveform (pure monochrome 1.1pt ink)
            cr.set_line_width(1.1)
            cr.set_source_rgba(ink_r, ink_g, ink_b, 0.95)
            prev_y = None
            for i, s in enumerate(samples):
                bit = (s.bits >> ch_idx) & 1
                y = y_hi if bit else y_lo
                x0 = left_pad + i * step_x
                x1 = min(left_pad + plot_w, x0 + step_x)
                if prev_y is None:
                    cr.move_to(x0, y)
                else:
                    if prev_y != y:
                        cr.line_to(x0, y)
                cr.line_to(x1, y)
                prev_y = y
            cr.stroke()

        # Freeze marker border when latched
        if self.ring.frozen:
            cr.set_line_width(1.2)
            cr.set_source_rgba(ink_r, ink_g, ink_b, 0.65)
            cr.rectangle(left_pad, top_pad, plot_w, plot_h)
            cr.stroke()
        return False


__all__ = [
    "LOGIC_TRACE_CHANNELS",
    "LogicTraceCanvas",
    "LogicTraceRing",
    "LogicTraceSample",
]
