"""Native Pure-GTK3 / PyCairo CERN HCI View for GEM (Zero WebKit2).

Renders the unified 8-Layer Cylindrical Verification Detector Ring, Live 24-LED
FLINT Link Bar, Monospace FLINT & Track Readout, Inline LCB 8b/6b & STAR/Flink
Protocol Decoder, and One-Click 15-bit `.PTS` VDI Slide Export across 4 Real Data Modes:
  1. Live GEM Telemetry (`live_gem`)
  2. Entry 040 Chimera Arms (`entry040`)
  3. CERN Real Captures (`cern_real`)
  4. HELIOS 13.6 TeV Twin (`helios_twin`)

Theme-Neutral GTK3 CSS Contract:
  - Zero `background-color` rules and zero hardcoded dark hexes in GTK CSS.
  - Dark scientific plotting is isolated cleanly inside PyCairo `Gtk.DrawingArea`.

Zero U+2014 em dashes, Frontier AI Lab terminology, and all 7 constitutional invariants.

Constitutional Axiom:
  measurement != evidence != belief update != action
"""
from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any, Callable, Mapping, Sequence

import cairo
import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Pango", "1.0")
from gi.repository import Gtk, Pango  # noqa: E402

from . import cern_knowledge_pack as ckp
from .gem_cern_hci_engine import (
    CERN_HCI_CONTRACT,
    CERN_HCI_MODES,
    CONSTITUTIONAL_INVARIANTS,
    FLINT_CHANNELS,
    MODE_LABELS,
    CernHciFrame,
    build_cern_hci_frame,
    export_hci_frame_to_pts,
)
from .cern_metacognition import (
    evaluate_all_cern_metacognition,
    summarize_lcb_anomaly_badges,
)
from .cern_multidetector_metacog import evaluate_multidetector_bundle
from .cern_wave_corpus_metacog import evaluate_cern_wave_corpus_and_timing
from .gem_cern_deep_exposure import (
    build_deep_exposure_bundle,
    export_deep_exposure_showcase,
    render_deep_exposure_cairo,
)
from .gem_cern_protocol_viz import (
    export_cern_7pillar_scorecard_bundle,
    export_cern_9pillar_wave_scorecard_bundle,
    export_protocol_visual_bundle,
    render_cern_7pillar_scorecard_cairo,
    render_cern_9pillar_wave_scorecard_cairo,
    render_protocol_cairo,
)

CERN_HCI_VIEW_CONTRACT: str = "gem-cern-hci-gtk3-view/v1.0"

# Strict theme-neutral GTK3 CSS (zero `background-color`, zero hardcoded dark hexes)
CERN_HCI_CSS: str = """
.gem-cern-root {
    padding: 8px 10px;
}
.gem-cern-toolbar {
    padding: 6px 8px;
    border-radius: 9px;
    border: 1px solid alpha(@theme_fg_color, 0.14);
    background: alpha(@theme_fg_color, 0.03);
}
.gem-cern-mode-btn {
    padding: 5px 11px;
    min-height: 30px;
    border-radius: 7px;
    border: 1px solid alpha(@theme_fg_color, 0.14);
    background: transparent;
    background-image: none;
    box-shadow: none;
    font-size: 12px;
    font-weight: 500;
}
.gem-cern-mode-btn:hover {
    background: alpha(@theme_fg_color, 0.08);
    border-color: alpha(@theme_fg_color, 0.28);
}
.gem-cern-mode-active {
    background: alpha(@theme_selected_bg_color, 0.18);
    border-color: alpha(@theme_selected_bg_color, 0.65);
    font-weight: 700;
}
.gem-cern-action-btn {
    padding: 4px 10px;
    min-height: 30px;
    border-radius: 7px;
    border: 1px solid alpha(@theme_fg_color, 0.16);
    background: alpha(@theme_fg_color, 0.05);
    background-image: none;
    box-shadow: none;
    font-size: 11.5px;
    font-weight: 600;
}
.gem-cern-action-btn:hover {
    background: alpha(@theme_fg_color, 0.12);
    border-color: alpha(@theme_fg_color, 0.34);
}
.gem-cern-kpi {
    padding: 6px 10px;
    border-radius: 8px;
    border: 1px solid alpha(@theme_fg_color, 0.13);
    background: alpha(@theme_fg_color, 0.03);
}
.gem-cern-kpi-label {
    font-size: 10px;
    font-weight: 700;
    letter-spacing: 0.06em;
    opacity: 0.65;
}
.gem-cern-kpi-value {
    font-size: 12.5px;
    font-weight: 700;
}
.gem-cern-panel {
    padding: 8px;
    border-radius: 9px;
    border: 1px solid alpha(@theme_fg_color, 0.14);
    background: alpha(@theme_fg_color, 0.025);
}
.gem-cern-mono {
    font-family: monospace;
    font-size: 11px;
}
.gem-cern-status {
    font-size: 11px;
    opacity: 0.78;
}
.gem-cern-badge-strip {
    padding: 4px 6px;
    border-radius: 7px;
    border: 1px solid alpha(@theme_fg_color, 0.14);
    background: alpha(@theme_fg_color, 0.03);
}
.gem-cern-badge-pill {
    padding: 2px 7px;
    border-radius: 999px;
    border: 1px solid alpha(@theme_fg_color, 0.24);
    background: alpha(@theme_fg_color, 0.06);
    font-family: monospace;
    font-size: 10.5px;
    font-weight: 700;
}
.gem-cern-badge-nominal {
    border-color: alpha(@theme_selected_bg_color, 0.72);
    background: alpha(@theme_selected_bg_color, 0.16);
}
.gem-cern-badge-escalated {
    border-color: alpha(@warning_color, 0.82);
    background: alpha(@warning_color, 0.18);
}
.gem-cern-badge-anomaly {
    border-color: alpha(@error_color, 0.88);
    background: alpha(@error_color, 0.20);
}
"""

# Scientific plotting palette used strictly inside PyCairo Gtk.DrawingArea canvases
_CAIRO_PALETTE: dict[str, tuple[float, float, float]] = {
    "pink": (0.93, 0.29, 0.60),    # Verified Correct / Muon
    "blue": (0.23, 0.56, 0.98),    # Multi-Modal Support / Electron
    "cyan": (0.13, 0.83, 0.93),    # Active Silicon Strip / Telemetry
    "gold": (0.98, 0.80, 0.15),    # Neutral Photon (ECAL only)
    "green": (0.18, 0.82, 0.45),   # Charged Pion / Nominal
    "amber": (0.96, 0.62, 0.08),   # Selective Abstention / Anomaly
    "red": (0.94, 0.27, 0.27),     # Overconfident Error / Defect / Gap
    "slate": (0.58, 0.64, 0.73),   # Idle / Reference
}


def _default_pts_export_dir() -> Path:
    d = Path.home() / "presentation-team" / "cern_hci_slides"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _default_protocol_visual_dir() -> Path:
    d = Path.home() / "presentation-team" / "panels" / "cern_hci" / "protocol_visuals"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _default_deep_exposure_dir() -> Path:
    d = Path.home() / "presentation-team" / "cern_deep_exposure"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _default_pt2_dos_dir() -> Path | None:
    cand = Path.home() / "proprietary" / "nuclide-gem-core47-ai" / "floppy_vault" / "pt2_dos_drive" / "PT"
    return cand if cand.is_dir() else None


def _format_frame_readout(frame: CernHciFrame) -> str:
    """Format a crisp, aligned Frontier AI Lab monospace readout for the operator pane."""
    lines: list[str] = []
    lines.append(f"MODE         : {frame.mode_label} ({frame.mode})")
    lines.append(f"FRAME ID     : {frame.frame_id}  [{frame.index + 1}/{frame.total_frames}]")
    lines.append(f"DATA NATURE  : {frame.data_nature}")
    lines.append(f"TRIGGER/GATE : {'ACCEPT' if frame.trigger_accepted else 'CONTAINED/ALERT'} ({', '.join(frame.trigger_reasons)})")
    lines.append(f"IMMUTABLE RECORD (SHA-384) : {frame.receipt_sha384[:36]}...")
    lines.append("")
    lines.append("FLINT 24-LINK READOUT")
    lines.append("-" * 54)
    for sl in frame.flint.summary_lines:
        lines.append(f"  {sl}")
    lines.append(
        f"  DMA Buffer   : {frame.flint.buffer_used_bytes:,} / {frame.flint.buffer_capacity_bytes:,} B"
        f"  |  Accepted={frame.flint.accepted_records}  Deferred={frame.flint.deferred_records}"
    )

    lines.append("")
    lines.append("8-LAYER DETECTOR RING CENSUS")
    lines.append("-" * 54)
    for ly in frame.layers:
        lines.append(
            f"  {ly.code} {ly.name[4:28]:<24}  r={ly.radius_m:4.2f}m  hits={ly.hit_count:3d}  [{ly.status}]"
        )

    lines.append("")
    lines.append(f"TRACKS & VERDICTS ({len(frame.tracks)})")
    lines.append("-" * 54)
    if not frame.tracks:
        lines.append("  (No active tracks in this frame)")
    for tr in frame.tracks[:20]:
        extras: list[str] = []
        if tr.pt_gev is not None:
            extras.append(f"pT={tr.pt_gev:.1f}GeV")
        if tr.transverse_radius_m is not None:
            extras.append(f"R={tr.transverse_radius_m:.2f}m")
        if tr.a_tau is not None:
            extras.append(f"A_tau={tr.a_tau:g}")
        if tr.phi_4 is not None:
            extras.append(f"Phi4={tr.phi_4:.3f}")
        if tr.category == "photon":
            tr_hits = sum(1 for h in tr.hits if h.layer_index <= 4)
            ec_hits = sum(1 for h in tr.hits if h.layer_index in (5, 6))
            extras.append(f"trk={tr_hits} ecal={ec_hits}")
        extra_str = (" | " + " ".join(extras)) if extras else ""
        lines.append(f"  {tr.track_id:<5} L{tr.stop_layer} [{tr.gate_state:<12}] {tr.label}")
        lines.append(f"        -> {tr.verdict}{extra_str}")

    if frame.notes:
        lines.append("")
        lines.append("OPERATOR NOTES")
        lines.append("-" * 54)
        for note in frame.notes:
            lines.append(f"  * {note}")
    return "\n".join(lines)


class GemCernHciView:
    """First-class native GTK3 / PyCairo CERN HCI operator view for GEM."""

    def __init__(
        self,
        *,
        get_live_events: Callable[[], tuple[Sequence[Mapping[str, Any]], str]] | None = None,
        on_status: Callable[[str], None] | None = None,
        on_log_event: Callable[[dict[str, Any]], None] | None = None,
        initial_mode: str = "live_gem",
        sessions_dir: Path | None = None,
        entry040_path: Path | None = None,
        cern_data_dir: Path | None = None,
    ) -> None:
        self._get_live_events = get_live_events
        self._on_status = on_status
        self._on_log_event = on_log_event
        self._sessions_dir = sessions_dir
        self._entry040_path = entry040_path
        self._cern_data_dir = cern_data_dir

        self._mode: str = initial_mode if initial_mode in CERN_HCI_MODES else "live_gem"
        self._index_by_mode: dict[str, int] = {m: 0 for m in CERN_HCI_MODES}
        self._helios_seed: int = 20261106
        self._helios_field_t: float = 2.0
        self._frame: CernHciFrame | None = None
        self._last_pts_export: dict[str, Any] | None = None
        self._last_protocol_result: dict[str, Any] | None = None
        self._last_protocol_export: dict[str, Any] | None = None
        self._last_lcb_anomaly_badges: dict[str, Any] | None = None
        self._lcb_tau: float = 0.12
        self._hci_tau: float = 0.12
        self._last_hci_anomaly_badges: dict[str, Any] | None = None
        self._last_7pillar_report: dict[str, Any] | None = None
        self._last_multidetector_report: dict[str, Any] | None = None
        self._last_wave_corpus_report: dict[str, Any] | None = None
        self._last_exposure_bundle: dict[str, Any] | None = None
        self._last_exposure_export: dict[str, Any] | None = None
        self._dec_view_id: str = "visual"
        self._mode_buttons: dict[str, Gtk.Button] = {}
        self._suppress_controls: bool = False

        self.widget = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self.widget.get_style_context().add_class("gem-cern-root")
        self.widget.set_hexpand(True)
        self.widget.set_vexpand(True)

        self._build_ui()
        self.refresh()

    @property
    def current_frame(self) -> CernHciFrame:
        if self._frame is None:
            self.refresh()
        assert self._frame is not None
        return self._frame

    def _emit_status(self, msg: str) -> None:
        self._status_lbl.set_text(msg)
        if self._on_status is not None:
            try:
                self._on_status(msg)
            except Exception:
                pass

    def _build_ui(self) -> None:
        # 1. Top Operator Control Bar
        bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        bar.get_style_context().add_class("gem-cern-toolbar")

        mode_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
        for m_id, short_lbl in (
            ("live_gem", "Live GEM"),
            ("entry040", "Entry 040"),
            ("cern_real", "CERN Real"),
            ("helios_twin", "HELIOS Twin"),
        ):
            btn = Gtk.Button(label=short_lbl)
            btn.set_relief(Gtk.ReliefStyle.NONE)
            btn.set_can_focus(False)
            btn.get_style_context().add_class("gem-cern-mode-btn")
            btn.set_tooltip_text(MODE_LABELS[m_id])
            btn.connect("clicked", lambda _b, mid=m_id: self.set_mode(mid))
            mode_box.pack_start(btn, False, False, 0)
            self._mode_buttons[m_id] = btn
        bar.pack_start(mode_box, False, False, 0)

        sep1 = Gtk.Separator(orientation=Gtk.Orientation.VERTICAL)
        bar.pack_start(sep1, False, False, 2)

        # Prev / Counter / Next / Live Refresh
        self._prev_btn = Gtk.Button(label="Prev")
        self._prev_btn.set_relief(Gtk.ReliefStyle.NONE)
        self._prev_btn.set_can_focus(False)
        self._prev_btn.get_style_context().add_class("gem-cern-action-btn")
        self._prev_btn.connect("clicked", lambda *_: self.step(-1))

        self._idx_lbl = Gtk.Label(label="1 / 1")
        self._idx_lbl.get_style_context().add_class("gem-cern-mono")
        self._idx_lbl.set_width_chars(9)

        self._next_btn = Gtk.Button(label="Next")
        self._next_btn.set_relief(Gtk.ReliefStyle.NONE)
        self._next_btn.set_can_focus(False)
        self._next_btn.get_style_context().add_class("gem-cern-action-btn")
        self._next_btn.connect("clicked", lambda *_: self.step(1))

        self._refresh_btn = Gtk.Button(label="Live Refresh")
        self._refresh_btn.set_relief(Gtk.ReliefStyle.NONE)
        self._refresh_btn.set_can_focus(False)
        self._refresh_btn.get_style_context().add_class("gem-cern-action-btn")
        self._refresh_btn.connect("clicked", lambda *_: self.refresh())

        bar.pack_start(self._prev_btn, False, False, 0)
        bar.pack_start(self._idx_lbl, False, False, 0)
        bar.pack_start(self._next_btn, False, False, 0)
        bar.pack_start(self._refresh_btn, False, False, 0)

        # Live Accessible Volume threshold tau spinbox for MERIDIAN / CERN HCI ring badges
        hci_tau_lbl = Gtk.Label(label="tau:")
        hci_tau_lbl.get_style_context().add_class("gem-cern-status")
        self._hci_tau_spin = Gtk.SpinButton.new_with_range(0.02, 0.80, 0.02)
        self._hci_tau_spin.set_digits(2)
        self._hci_tau_spin.set_value(self._hci_tau)
        self._hci_tau_spin.set_width_chars(4)
        self._hci_tau_spin.set_tooltip_text("Pre-declared fixed Accessible Volume threshold tau for live detector ring A_tau / Phi_4 badges")
        self._hci_tau_spin.connect("value-changed", self._on_hci_tau_changed)
        bar.pack_start(hci_tau_lbl, False, False, 2)
        bar.pack_start(self._hci_tau_spin, False, False, 0)

        # HELIOS Twin parameters (shown only in helios_twin mode)
        self._helios_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
        b_lbl = Gtk.Label(label="B (T):")
        b_lbl.get_style_context().add_class("gem-cern-status")
        adj = Gtk.Adjustment(value=2.0, lower=0.5, upper=8.0, step_increment=0.5, page_increment=1.0, page_size=0.0)
        self._field_spin = Gtk.SpinButton(adjustment=adj, climb_rate=0.5, digits=1)
        self._field_spin.set_width_chars(4)
        self._field_spin.connect("value-changed", self._on_helios_param_changed)

        s_lbl = Gtk.Label(label="Seed:")
        s_lbl.get_style_context().add_class("gem-cern-status")
        self._seed_entry = Gtk.Entry()
        self._seed_entry.set_text(str(self._helios_seed))
        self._seed_entry.set_width_chars(9)
        self._seed_entry.connect("activate", self._on_helios_param_changed)

        self._helios_box.pack_start(b_lbl, False, False, 0)
        self._helios_box.pack_start(self._field_spin, False, False, 0)
        self._helios_box.pack_start(s_lbl, False, False, 2)
        self._helios_box.pack_start(self._seed_entry, False, False, 0)
        self._helios_box.set_no_show_all(True)
        bar.pack_start(self._helios_box, False, False, 4)

        # Right-aligned Export .PTS Slide button
        self._export_pts_btn = Gtk.Button(label="Export .PTS Slide")
        self._export_pts_btn.set_relief(Gtk.ReliefStyle.NONE)
        self._export_pts_btn.set_can_focus(False)
        self._export_pts_btn.get_style_context().add_class("gem-cern-action-btn")
        self._export_pts_btn.set_tooltip_text("Compile active CERN HCI frame into an authentic 15-bit VDI v400 .PTS slide")
        self._export_pts_btn.connect("clicked", lambda *_: self.export_pts())
        bar.pack_end(self._export_pts_btn, False, False, 0)

        self.widget.pack_start(bar, False, False, 0)

        # 2. Compact 4-Tile KPI Strip
        kpi_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        kpi_row.set_homogeneous(True)
        self._kpi_values: dict[str, Gtk.Label] = {}
        for kid, ktitle, kdefault in (
            ("mode", "ACTIVE MODE", "Live GEM Telemetry"),
            ("trigger", "TRIGGER / GATE", "ACCEPT"),
            ("tracks", "TRACKS & HITS", "0 tracks · 0 hits"),
            ("receipt", "IMMUTABLE RECORD (SHA-384)", "--"),
        ):
            tile = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
            tile.get_style_context().add_class("gem-cern-kpi")
            kl = Gtk.Label(label=ktitle, xalign=0)
            kl.get_style_context().add_class("gem-cern-kpi-label")
            kl.set_ellipsize(Pango.EllipsizeMode.END)
            kv = Gtk.Label(label=kdefault, xalign=0)
            kv.get_style_context().add_class("gem-cern-kpi-value")
            kv.set_ellipsize(Pango.EllipsizeMode.END)
            tile.pack_start(kl, False, False, 0)
            tile.pack_start(kv, False, False, 0)
            kpi_row.pack_start(tile, True, True, 0)
            self._kpi_values[kid] = kv
        self.widget.pack_start(kpi_row, False, False, 0)

        # 2b. Live A_tau(p) / Phi_4(p) Detector Ring Badge Strip (all 4 modes)
        self._hci_badge_strip = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self._hci_badge_strip.get_style_context().add_class("gem-cern-badge-strip")
        self._hci_badge_pills: dict[str, Gtk.Label] = {}
        for bid, bdefault in (
            ("gate", "GATE: --"),
            ("a_tau", "A_0.12: --"),
            ("phi4", "Phi_4: --"),
            ("hits", "HITS: --"),
            ("flint", "FLINT: --"),
        ):
            pill = Gtk.Label(label=bdefault)
            pill.get_style_context().add_class("gem-cern-badge-pill")
            self._hci_badge_strip.pack_start(pill, False, False, 0)
            self._hci_badge_pills[bid] = pill
        self._hci_dom_tracks_lbl = Gtk.Label(label="Loading A_tau / Phi_4 detector telemetry...", xalign=0)
        self._hci_dom_tracks_lbl.get_style_context().add_class("gem-cern-mono")
        self._hci_dom_tracks_lbl.set_ellipsize(Pango.EllipsizeMode.END)
        self._hci_badge_strip.pack_start(self._hci_dom_tracks_lbl, True, True, 4)
        self.widget.pack_start(self._hci_badge_strip, False, False, 0)

        # 3. Main 2-Column Stage: Left = 8-Layer PyCairo Ring, Right = FLINT 24-LED + Readout + Decoder
        stage = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        stage.set_hexpand(True)
        stage.set_vexpand(True)

        # Left column: 8-Layer Detector Ring Canvas
        ring_frame = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        ring_frame.get_style_context().add_class("gem-cern-panel")
        ring_frame.set_hexpand(True)
        ring_frame.set_vexpand(True)

        self.ring_canvas = Gtk.DrawingArea()
        self.ring_canvas.set_size_request(540, 440)
        self.ring_canvas.set_hexpand(True)
        self.ring_canvas.set_vexpand(True)
        self.ring_canvas.connect("draw", self._on_draw_detector_ring)
        ring_frame.pack_start(self.ring_canvas, True, True, 0)
        stage.pack_start(ring_frame, True, True, 0)

        # Right column: FLINT 24-LED Bar + Monospace Readout + Inline LCB/STAR Decoder
        right_col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        right_col.set_size_request(510, 440)
        right_col.set_hexpand(False)
        right_col.set_vexpand(True)

        # 3a. Live 24-LED FLINT Link Bar
        led_panel = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        led_panel.get_style_context().add_class("gem-cern-panel")
        self.flint_led_canvas = Gtk.DrawingArea()
        self.flint_led_canvas.set_size_request(450, 74)
        self.flint_led_canvas.set_hexpand(True)
        self.flint_led_canvas.connect("draw", self._on_draw_flint_leds)
        led_panel.pack_start(self.flint_led_canvas, False, False, 0)
        right_col.pack_start(led_panel, False, False, 0)

        # 3b. Monospace FLINT & Track Kinematics Readout
        ro_panel = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        ro_panel.get_style_context().add_class("gem-cern-panel")
        ro_hdr = Gtk.Label(label="FLINT 24-LINK READOUT & DETECTOR KINEMATICS", xalign=0)
        ro_hdr.get_style_context().add_class("gem-cern-kpi-label")
        ro_panel.pack_start(ro_hdr, False, False, 0)

        ro_scroll = Gtk.ScrolledWindow()
        ro_scroll.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        ro_scroll.set_hexpand(True)
        ro_scroll.set_vexpand(True)
        self._readout_tv = Gtk.TextView()
        self._readout_tv.set_editable(False)
        self._readout_tv.set_cursor_visible(False)
        self._readout_tv.set_monospace(True)
        self._readout_tv.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
        self._readout_tv.get_style_context().add_class("gem-cern-mono")
        self._readout_buf = self._readout_tv.get_buffer()
        ro_scroll.add(self._readout_tv)
        ro_panel.pack_start(ro_scroll, True, True, 0)
        right_col.pack_start(ro_panel, True, True, 0)

        # 3c. Inline LCB 8b/6b & STAR/Flink Protocol Decoder Expander
        self._decoder_exp = Gtk.Expander(label="LCB 8b/6b & STAR/Flink Protocol Decoder (HDL-Verified)")
        self._decoder_exp.set_expanded(False)
        dec_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        dec_box.get_style_context().add_class("gem-cern-panel")

        dec_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
        self._proto_combo = Gtk.ComboBoxText()
        self._proto_combo.append("lcb", "LCB 8b/6b (2016)")
        self._proto_combo.append("lcb_felix", "LCB FELIX (2017-22)")
        self._proto_combo.append("star", "STAR/Flink")
        self._proto_combo.set_active_id("lcb")

        self._proto_entry = Gtk.Entry()
        self._proto_entry.set_text("47 55, 72 AA, E1 95, 78 C5, 6A 65")
        self._proto_entry.set_hexpand(True)
        self._proto_entry.connect("activate", lambda *_: self.decode_protocol_stream())

        dec_btn = Gtk.Button(label="Decode")
        dec_btn.set_relief(Gtk.ReliefStyle.NONE)
        dec_btn.set_can_focus(False)
        dec_btn.get_style_context().add_class("gem-cern-action-btn")
        dec_btn.connect("clicked", lambda *_: self.decode_protocol_stream())

        tau_lbl = Gtk.Label(label="tau:")
        tau_lbl.get_style_context().add_class("gem-cern-mono")
        self._lcb_tau_spin = Gtk.SpinButton.new_with_range(0.02, 0.80, 0.02)
        self._lcb_tau_spin.set_digits(2)
        self._lcb_tau_spin.set_value(self._lcb_tau)
        self._lcb_tau_spin.set_tooltip_text("Pre-declared fixed Accessible Volume threshold tau for live LCB 8b/6b anomaly badges")
        self._lcb_tau_spin.connect("value-changed", self._on_lcb_tau_changed)

        dec_row.pack_start(self._proto_combo, False, False, 0)
        dec_row.pack_start(self._proto_entry, True, True, 0)
        dec_row.pack_start(tau_lbl, False, False, 0)
        dec_row.pack_start(self._lcb_tau_spin, False, False, 0)
        dec_row.pack_start(dec_btn, False, False, 0)
        dec_box.pack_start(dec_row, False, False, 0)

        preset_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
        for pid, plbl in (
            ("lcb-nominal", "LCB 2016"),
            ("lcb-felix-nominal", "LCB FELIX"),
            ("lcb-seu-metacog", "LCB SEU Gate"),
            ("lcb-recovery", "LCB Faults"),
            ("star-identifiers", "STAR L0ID"),
        ):
            pb = Gtk.Button(label=plbl)
            pb.set_relief(Gtk.ReliefStyle.NONE)
            pb.set_can_focus(False)
            pb.get_style_context().add_class("gem-cern-action-btn")
            pb.connect("clicked", lambda _b, k=pid: self.load_protocol_preset(k))
            preset_row.pack_start(pb, False, False, 0)

        self._dec_mode_buttons: dict[str, Gtk.Button] = {}
        for view_id, view_lbl in (
            ("visual", "Waveform"),
            ("scorecard", "7-Pillar A_tau"),
            ("fleet", "9P+Wave"),
            ("json", "JSON"),
        ):
            vb = Gtk.Button(label=view_lbl)
            vb.set_relief(Gtk.ReliefStyle.NONE)
            vb.set_can_focus(False)
            vb.get_style_context().add_class("gem-cern-action-btn")
            vb.connect("clicked", lambda _b, vid=view_id: self._set_decoder_view(vid))
            preset_row.pack_end(vb, False, False, 0)
            self._dec_mode_buttons[view_id] = vb

        exp_viz_btn = Gtk.Button(label="Export VDI/PT2")
        exp_viz_btn.set_relief(Gtk.ReliefStyle.NONE)
        exp_viz_btn.set_can_focus(False)
        exp_viz_btn.set_tooltip_text("Export decoded waveform as PyCairo PNG/PDF, C99 GEM VDI (.GEM/.SVG/.PNG), and 1990 PT 2.0 (.PTS/.PTP)")
        exp_viz_btn.get_style_context().add_class("gem-cern-action-btn")
        exp_viz_btn.connect("clicked", lambda *_: self.export_protocol_visual())
        preset_row.pack_end(exp_viz_btn, False, False, 0)

        dec_box.pack_start(preset_row, False, False, 0)

        # Live A_tau(p) / Phi_4(p) Anomaly Badge Strip directly on the LCB 8b/6b decoder
        self._lcb_badge_bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=5)
        self._lcb_badge_bar.get_style_context().add_class("gem-cern-badge-strip")
        self._lcb_badge_pills: dict[str, Gtk.Label] = {}
        for bid, init_txt in (
            ("gate", "GATE: STANDBY"),
            ("a_tau", "A_0.12: -"),
            ("phi4", "Phi_4: -"),
            ("anomalies", "ANOMALIES: 0/0"),
        ):
            lbl = Gtk.Label(label=init_txt)
            lbl.get_style_context().add_class("gem-cern-badge-pill")
            self._lcb_badge_bar.pack_start(lbl, False, False, 0)
            self._lcb_badge_pills[bid] = lbl
        self._lcb_anom_frames_lbl = Gtk.Label(label="Decode an LCB 8b/6b stream for live A_tau / Phi_4 anomaly badges.", xalign=0)
        self._lcb_anom_frames_lbl.get_style_context().add_class("gem-cern-mono")
        self._lcb_anom_frames_lbl.set_ellipsize(Pango.EllipsizeMode.END)
        self._lcb_badge_bar.pack_start(self._lcb_anom_frames_lbl, True, True, 4)
        dec_box.pack_start(self._lcb_badge_bar, False, False, 0)

        self._dec_stack = Gtk.Stack()
        self._dec_stack.set_transition_type(Gtk.StackTransitionType.CROSSFADE)
        self._dec_stack.set_transition_duration(120)

        self.protocol_canvas = Gtk.DrawingArea()
        self.protocol_canvas.set_size_request(380, 230)
        self.protocol_canvas.set_hexpand(True)
        self.protocol_canvas.set_vexpand(False)
        self.protocol_canvas.connect("draw", self._on_draw_protocol_waveform)
        self._dec_stack.add_named(self.protocol_canvas, "visual")

        self.scorecard_canvas = Gtk.DrawingArea()
        self.scorecard_canvas.set_size_request(380, 230)
        self.scorecard_canvas.set_hexpand(True)
        self.scorecard_canvas.set_vexpand(False)
        self.scorecard_canvas.connect("draw", self._on_draw_7pillar_scorecard)
        self._dec_stack.add_named(self.scorecard_canvas, "scorecard")

        self.fleet_scorecard_canvas = Gtk.DrawingArea()
        self.fleet_scorecard_canvas.set_size_request(380, 230)
        self.fleet_scorecard_canvas.set_hexpand(True)
        self.fleet_scorecard_canvas.set_vexpand(False)
        self.fleet_scorecard_canvas.connect("draw", self._on_draw_9pillar_wave_scorecard)
        self._dec_stack.add_named(self.fleet_scorecard_canvas, "fleet")

        dec_scroll = Gtk.ScrolledWindow()
        dec_scroll.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        dec_scroll.set_min_content_height(150)
        self._dec_tv = Gtk.TextView()
        self._dec_tv.set_editable(False)
        self._dec_tv.set_cursor_visible(False)
        self._dec_tv.set_monospace(True)
        self._dec_tv.get_style_context().add_class("gem-cern-mono")
        self._dec_buf = self._dec_tv.get_buffer()
        self._dec_buf.set_text("Click Decode or pick an LCB/STAR preset above.")
        dec_scroll.add(self._dec_tv)
        self._dec_stack.add_named(dec_scroll, "json")

        self._set_decoder_view("visual")
        dec_box.pack_start(self._dec_stack, True, True, 0)

        self._decoder_exp.add(dec_box)
        right_col.pack_start(self._decoder_exp, False, False, 0)

        # 3d. Collapsible Deep Exposure X-Ray Expander (Layers 1-3 PyCairo + VDI/PT2 Export)
        self._exposure_exp = Gtk.Expander(label="Deep Exposure X-Ray: Eq. 3/7/Thm-15, Persistence & 2-Bit LCB RTL")
        self._exposure_exp.set_expanded(False)
        expo_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        expo_box.get_style_context().add_class("gem-cern-panel")

        expo_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
        self._expo_rev_combo = Gtk.ComboBoxText()
        self._expo_rev_combo.append("felix", "LCB FELIX")
        self._expo_rev_combo.append("2016", "LCB 2016")
        self._expo_rev_combo.set_active_id("felix")

        self._expo_cross_combo = Gtk.ComboBoxText()
        self._expo_cross_combo.append("16", "16 Crossings")
        self._expo_cross_combo.append("48", "48 Crossings")
        self._expo_cross_combo.set_active_id("16")

        refresh_expo_btn = Gtk.Button(label="Refresh X-Ray")
        refresh_expo_btn.set_relief(Gtk.ReliefStyle.NONE)
        refresh_expo_btn.set_can_focus(False)
        refresh_expo_btn.get_style_context().add_class("gem-cern-action-btn")
        refresh_expo_btn.connect("clicked", lambda *_: self.refresh_deep_exposure())

        export_expo_btn = Gtk.Button(label="Export X-Ray VDI/PT2")
        export_expo_btn.set_relief(Gtk.ReliefStyle.NONE)
        export_expo_btn.set_can_focus(False)
        export_expo_btn.set_tooltip_text(
            "Export 4-quadrant Deep Exposure X-Ray as PyCairo PNG/PDF, C99 GEM VDI 3.1 (.GEM/.SVG/.PNG), and 4-slide EXPOXRAY.PTP"
        )
        export_expo_btn.get_style_context().add_class("gem-cern-action-btn")
        export_expo_btn.connect("clicked", lambda *_: self.export_deep_exposure())

        expo_row.pack_start(self._expo_rev_combo, False, False, 0)
        expo_row.pack_start(self._expo_cross_combo, False, False, 0)
        expo_row.pack_start(refresh_expo_btn, False, False, 0)
        expo_row.pack_end(export_expo_btn, False, False, 0)
        expo_box.pack_start(expo_row, False, False, 0)

        self.exposure_canvas = Gtk.DrawingArea()
        self.exposure_canvas.set_size_request(380, 250)
        self.exposure_canvas.set_hexpand(True)
        self.exposure_canvas.set_vexpand(False)
        self.exposure_canvas.connect("draw", self._on_draw_deep_exposure)
        expo_box.pack_start(self.exposure_canvas, True, True, 0)

        self._exposure_exp.add(expo_box)
        right_col.pack_start(self._exposure_exp, False, False, 0)

        stage.pack_start(right_col, False, True, 0)
        self.widget.pack_start(stage, True, True, 0)

        # 4. Quiet Footer Status Bar
        self._status_lbl = Gtk.Label(
            label="CERN HCI Ready  |  Advisory computational research only  |  Nuclide Research |||",
            xalign=0,
        )
        self._status_lbl.get_style_context().add_class("gem-cern-status")
        self._status_lbl.set_ellipsize(Pango.EllipsizeMode.END)
        self.widget.pack_start(self._status_lbl, False, False, 0)

    # ------------------------------------------------------------------
    # State Management & Control Callbacks
    # ------------------------------------------------------------------

    def _on_hci_tau_changed(self, *_args: Any) -> None:
        if self._suppress_controls:
            return
        self._hci_tau = round(float(self._hci_tau_spin.get_value()), 4)
        self.refresh()

    def _update_hci_anomaly_badges(self, badges_report: Mapping[str, Any] | None) -> None:
        self._last_hci_anomaly_badges = dict(badges_report) if isinstance(badges_report, Mapping) else None
        if not badges_report:
            for bid, pill in self._hci_badge_pills.items():
                pill.set_text(f"{bid.upper()}: --")
                self._apply_badge_severity_class(pill, "")
            self._hci_dom_tracks_lbl.set_text("Detector metacognition telemetry unavailable.")
            return

        by_id = {str(b.get("id")): b for b in (badges_report.get("summary_badges") or [])}
        for bid in ("gate", "a_tau", "phi4", "hits", "flint"):
            b = by_id.get(bid) or {}
            pill = self._hci_badge_pills[bid]
            pill.set_text(f"{b.get('label', bid.upper())}: {b.get('value', '-')}")
            pill.set_tooltip_text(str(b.get("detail") or ""))
            self._apply_badge_severity_class(pill, str(b.get("severity") or ""))

        t_badges = list(badges_report.get("track_badges") or [])
        flagged = [tb for tb in t_badges if str(tb.get("severity") or "") != "NOMINAL"]
        dom = [tb for tb in t_badges if tb.get("above_tau")]
        if flagged:
            txt = " | ".join(f"{tb.get('track_id')}({tb.get('gate_state')})" for tb in flagged[:4])
            if len(flagged) > 4:
                txt += f" (+{len(flagged) - 4})"
            self._hci_dom_tracks_lbl.set_text(f"Flagged: {txt}")
        elif dom:
            txt = " · ".join(f"{tb.get('track_id')} {float(tb.get('share_pct', 0.0)):.0f}%" for tb in dom[:4])
            self._hci_dom_tracks_lbl.set_text(f">tau({float(badges_report.get('tau', self._hci_tau)):.2f}): {txt}")
        else:
            self._hci_dom_tracks_lbl.set_text(
                f"{badges_report.get('track_count', 0)} tracks · {badges_report.get('hit_count', 0)} hits nominal"
            )

    def _on_helios_param_changed(self, *_args: Any) -> None:
        if self._suppress_controls:
            return
        self._helios_field_t = float(self._field_spin.get_value())
        try:
            self._helios_seed = int(self._seed_entry.get_text().strip() or "20261106")
        except ValueError:
            self._helios_seed = 20261106
        if self._mode == "helios_twin":
            self.refresh()

    def set_mode(self, mode: str, *, index: int | None = None) -> CernHciFrame:
        clean = str(mode or "live_gem").strip().lower()
        if clean not in CERN_HCI_MODES:
            clean = "live_gem"
        self._mode = clean
        if index is not None:
            self._index_by_mode[clean] = max(0, int(index))
        return self.refresh()

    def step(self, delta: int) -> CernHciFrame:
        cur = self._index_by_mode.get(self._mode, 0)
        total = max(1, self._frame.total_frames if self._frame is not None else 1)
        nxt = max(0, min(total - 1, cur + int(delta)))
        self._index_by_mode[self._mode] = nxt
        return self.refresh()

    def refresh(self) -> CernHciFrame:
        idx = self._index_by_mode.get(self._mode, 0)
        live_events: Sequence[Mapping[str, Any]] | None = None
        live_sid = ""
        if self._mode == "live_gem" and self._get_live_events is not None:
            try:
                evs, sid = self._get_live_events()
                if evs:
                    live_events = evs
                live_sid = str(sid or "")
            except Exception:
                live_events = None

        frame = build_cern_hci_frame(
            self._mode,
            index=idx,
            seed=self._helios_seed,
            field_t=self._helios_field_t,
            tau=self._hci_tau,
            events=live_events,
            sessions_dir=self._sessions_dir,
            session_id=live_sid,
            entry040_path=self._entry040_path,
            cern_data_dir=self._cern_data_dir,
        )
        self._frame = frame
        self._index_by_mode[self._mode] = frame.index

        for mid, btn in self._mode_buttons.items():
            ctx = btn.get_style_context()
            if mid == self._mode:
                ctx.add_class("gem-cern-mode-active")
            else:
                ctx.remove_class("gem-cern-mode-active")

        is_helios = self._mode == "helios_twin"
        if is_helios:
            self._helios_box.set_no_show_all(False)
            self._helios_box.show_all()
        else:
            self._helios_box.hide()
            self._helios_box.set_no_show_all(True)

        self._idx_lbl.set_text(f"{frame.index + 1} / {frame.total_frames}")
        self._kpi_values["mode"].set_text(frame.mode_label)
        gate_txt = f"{'ACCEPT' if frame.trigger_accepted else 'ALERT'} · {frame.trigger_reasons[0] if frame.trigger_reasons else 'OK'}"
        self._kpi_values["trigger"].set_text(gate_txt)
        total_hits = sum(len(t.hits) for t in frame.tracks)
        self._kpi_values["tracks"].set_text(f"{len(frame.tracks)} tracks · {total_hits} hits · {len(frame.flint.active_links)}/24 links")
        self._kpi_values["receipt"].set_text(f"{frame.receipt_sha384[:18]}...")
        self._update_hci_anomaly_badges(frame.metrics.get("anomaly_badges"))

        self._readout_buf.set_text(_format_frame_readout(frame))
        self._status_lbl.set_text(
            f"{frame.mode_label} | {frame.frame_id} | {frame.data_nature} | SHA-384 {frame.receipt_sha384[:16]}"
        )
        self.ring_canvas.queue_draw()
        self.flint_led_canvas.queue_draw()
        return frame

    def load_protocol_preset(self, preset_key: str) -> dict[str, Any]:
        demos = ckp.protocol_demonstrations()
        if preset_key == "star-identifiers":
            self._proto_combo.set_active_id("star")
            syms = demos["star-identifiers"]["symbols"]
            self._proto_entry.set_text(" ".join(syms))
        elif preset_key == "lcb-felix-nominal":
            self._proto_combo.set_active_id("lcb_felix")
            pairs = demos["lcb-felix-nominal"]["pairs"]
            self._proto_entry.set_text(", ".join(f"{a} {b}" for a, b in pairs))
        elif preset_key == "lcb-seu-metacog":
            self._proto_combo.set_active_id("lcb")
            pairs = demos["lcb-seu-metacog"]["pairs"]
            self._proto_entry.set_text(", ".join(f"{a} {b}" for a, b in pairs))
        elif preset_key == "lcb-recovery":
            self._proto_combo.set_active_id("lcb")
            pairs = demos["lcb-recovery"]["pairs"]
            self._proto_entry.set_text(", ".join(f"{a} {b}" for a, b in pairs))
        else:
            self._proto_combo.set_active_id("lcb")
            pairs = demos["lcb-nominal"]["pairs"]
            self._proto_entry.set_text(", ".join(f"{a} {b}" for a, b in pairs))
        return self.decode_protocol_stream()

    def _ensure_fleet_reports(self) -> tuple[dict[str, Any], dict[str, Any]]:
        if self._last_multidetector_report is None:
            self._last_multidetector_report = evaluate_multidetector_bundle(
                data_dir=self._cern_data_dir,
                tau=self._lcb_tau,
            )
        if self._last_wave_corpus_report is None:
            self._last_wave_corpus_report = evaluate_cern_wave_corpus_and_timing(tau=self._lcb_tau)
        return self._last_multidetector_report, self._last_wave_corpus_report

    def _set_decoder_view(self, view_id: str) -> None:
        target = view_id if view_id in ("visual", "scorecard", "fleet", "json") else "visual"
        self._dec_view_id = target
        if target == "scorecard":
            if self._last_7pillar_report is None:
                self._last_7pillar_report = evaluate_all_cern_metacognition(cern_data_dir=self._cern_data_dir)
            self.scorecard_canvas.queue_draw()
        elif target == "fleet":
            self._ensure_fleet_reports()
            self.fleet_scorecard_canvas.queue_draw()
        self._dec_stack.set_visible_child_name(target)
        for vid, btn in self._dec_mode_buttons.items():
            ctx = btn.get_style_context()
            if vid == target:
                ctx.add_class("gem-cern-mode-active")
            else:
                ctx.remove_class("gem-cern-mode-active")

    def _on_lcb_tau_changed(self, *_args: Any) -> None:
        self._lcb_tau = round(float(self._lcb_tau_spin.get_value()), 4)
        if self._last_protocol_result is not None:
            self.decode_protocol_stream()

    def _apply_badge_severity_class(self, widget: Gtk.Widget, severity: str) -> None:
        ctx = widget.get_style_context()
        for cls in ("gem-cern-badge-nominal", "gem-cern-badge-escalated", "gem-cern-badge-anomaly"):
            ctx.remove_class(cls)
        sev = str(severity or "").upper()
        if sev == "ANOMALY":
            ctx.add_class("gem-cern-badge-anomaly")
        elif sev == "ESCALATED":
            ctx.add_class("gem-cern-badge-escalated")
        elif sev == "NOMINAL":
            ctx.add_class("gem-cern-badge-nominal")

    def _update_lcb_anomaly_badges(self, badges_report: Mapping[str, Any] | None) -> None:
        self._last_lcb_anomaly_badges = dict(badges_report) if isinstance(badges_report, Mapping) else None
        if not badges_report:
            self._lcb_badge_pills["gate"].set_text("GATE: STAR/FLINK")
            self._lcb_badge_pills["a_tau"].set_text(f"A_{self._lcb_tau:.2f}: n/a")
            self._lcb_badge_pills["phi4"].set_text("Phi_4: n/a")
            self._lcb_badge_pills["anomalies"].set_text("ANOMALIES: -")
            for p in self._lcb_badge_pills.values():
                self._apply_badge_severity_class(p, "")
            self._lcb_anom_frames_lbl.set_text("STAR/Flink nibble stream active (switch to LCB 8b/6b for C_68 A_tau / Phi_4 anomaly badges).")
            return

        by_id = {str(b.get("id")): b for b in (badges_report.get("summary_badges") or [])}
        for bid in ("gate", "a_tau", "phi4", "anomalies"):
            b = by_id.get(bid) or {}
            pill = self._lcb_badge_pills[bid]
            pill.set_text(f"{b.get('label', bid.upper())}: {b.get('value', '-')}")
            pill.set_tooltip_text(str(b.get("detail") or ""))
            self._apply_badge_severity_class(pill, str(b.get("severity") or ""))

        anom_frames = [fb for fb in (badges_report.get("frame_badges") or []) if fb.get("is_anomaly")]
        if anom_frames:
            summary_txt = " | ".join(str(fb.get("badge_text") or "") for fb in anom_frames[:4])
            if len(anom_frames) > 4:
                summary_txt += f" (+{len(anom_frames) - 4} more)"
            self._lcb_anom_frames_lbl.set_text(f"Flagged: {summary_txt}")
        else:
            self._lcb_anom_frames_lbl.set_text(
                f"All {badges_report.get('frame_count', 0)} frames nominal (A_{float(badges_report.get('tau', self._lcb_tau)):.2f}=1, "
                f"min Phi_4={float(badges_report.get('min_phi4', 0.0)):.3f})"
            )

    def decode_protocol_stream(self) -> dict[str, Any]:
        proto = self._proto_combo.get_active_id() or "lcb"
        raw = self._proto_entry.get_text().strip()
        tau = round(float(self._lcb_tau_spin.get_value()), 4)
        self._lcb_tau = tau
        try:
            if proto == "star":
                syms = [tok for tok in raw.replace(",", " ").split() if tok]
                if not syms:
                    syms = ckp.protocol_demonstrations()["star-identifiers"]["symbols"]
                res: dict[str, Any] = {"protocol": "STAR/Flink", "records": ckp.decode_star_stream(syms)}
                self._update_lcb_anomaly_badges(None)
            else:
                rev = "felix" if proto == "lcb_felix" else "2016"
                demo_key = "lcb-felix-nominal" if rev == "felix" else "lcb-nominal"
                pairs: list[tuple[str, str]] = []
                for seg in raw.replace(";", ",").split(","):
                    toks = seg.strip().split()
                    if len(toks) == 2:
                        pairs.append((toks[0], toks[1]))
                if not pairs:
                    pairs = [tuple(p) for p in ckp.protocol_demonstrations()[demo_key]["pairs"]]
                frames = ckp.decode_lcb_stream(pairs, asic="ABC", revision=rev)
                anomaly_badges = summarize_lcb_anomaly_badges(pairs, asic="ABC", revision=rev, tau=tau)
                fb_by_idx = {int(fb["index"]): fb for fb in anomaly_badges["frame_badges"]}
                for fr in frames:
                    fb = fb_by_idx.get(int(fr.get("index", -1)))
                    if fb is not None:
                        fr["metacog"] = fb
                res = {
                    "protocol": "LCB 8b/6b",
                    "revision": rev,
                    "asic": "ABC",
                    "tau": tau,
                    "frames": frames,
                    "metacognition": ckp.evaluate_lcb_stream_metacognition(pairs, asic="ABC", tau=tau),
                    "anomaly_badges": anomaly_badges,
                }
                self._update_lcb_anomaly_badges(anomaly_badges)
            self._last_protocol_result = res
            self._dec_buf.set_text(json.dumps(res, indent=2))
            self.protocol_canvas.queue_draw()
            return res
        except Exception as exc:
            err = {"ok": False, "error": str(exc)}
            self._dec_buf.set_text(json.dumps(err, indent=2))
            return err

    def export_protocol_visual(
        self,
        out_dir: Path | None = None,
        *,
        sync_pt2: bool = True,
    ) -> dict[str, Any]:
        target_dir = Path(out_dir) if out_dir is not None else _default_protocol_visual_dir()
        dos_dir = _default_pt2_dos_dir() if sync_pt2 else None
        if self._dec_view_id == "scorecard":
            report = self._last_7pillar_report or evaluate_all_cern_metacognition(cern_data_dir=self._cern_data_dir)
            self._last_7pillar_report = report
            res = export_cern_7pillar_scorecard_bundle(report, target_dir, sync_pt2_dos_dir=dos_dir)
        elif self._dec_view_id == "fleet":
            multi_rep, wave_rep = self._ensure_fleet_reports()
            res = export_cern_9pillar_wave_scorecard_bundle(multi_rep, wave_rep, target_dir, sync_pt2_dos_dir=dos_dir)
        else:
            payload = self._last_protocol_result or self.decode_protocol_stream()
            res = export_protocol_visual_bundle(payload, target_dir, sync_pt2_dos_dir=dos_dir)
        self._last_protocol_export = res
        dos_note = ""
        dos_info = (res.get("pt2_verification") or {}).get("dos_synced")
        if dos_info:
            dos_note = f" | PT2 {dos_info['dos_open_path']}"
        self._emit_status(
            f"Exported {res['protocol']} Visual Bundle (PNG/PDF/SVG/.GEM/.PTS){dos_note} | SHA-384 {res['payload_sha384'][:14]}"
        )
        if self._on_log_event is not None:
            try:
                self._on_log_event(
                    {
                        "phase": "CERN_PROTOCOL_VISUAL_EXPORT",
                        "model": "cern-hci",
                        "protocol": res["protocol"],
                        "cairo_png": res["artifacts"]["cairo_png"],
                        "vdi_gem": res["artifacts"]["vdi_gem"],
                        "pt2_ptp": res["artifacts"]["pt2_ptp"],
                        "payload_sha384": res["payload_sha384"],
                        "ok": res["ok"],
                    }
                )
            except Exception:
                pass
        return res

    def _on_draw_protocol_waveform(self, widget: Gtk.Widget, cr: cairo.Context) -> bool:
        w = max(240, widget.get_allocated_width())
        h = max(140, widget.get_allocated_height())
        payload = self._last_protocol_result or {"protocol": "STAR/Flink", "records": []}
        render_protocol_cairo(cr, payload, w, h, compact=True, tau=self._lcb_tau)
        return False

    def _on_draw_7pillar_scorecard(self, widget: Gtk.Widget, cr: cairo.Context) -> bool:
        w = max(260, widget.get_allocated_width())
        h = max(160, widget.get_allocated_height())
        if self._last_7pillar_report is None:
            self._last_7pillar_report = evaluate_all_cern_metacognition(cern_data_dir=self._cern_data_dir)
        render_cern_7pillar_scorecard_cairo(cr, self._last_7pillar_report, w, h, compact=True)
        return False

    def _on_draw_9pillar_wave_scorecard(self, widget: Gtk.Widget, cr: cairo.Context) -> bool:
        w = max(260, widget.get_allocated_width())
        h = max(160, widget.get_allocated_height())
        multi_rep, wave_rep = self._ensure_fleet_reports()
        render_cern_9pillar_wave_scorecard_cairo(cr, multi_rep, wave_rep, w, h, compact=True)
        return False

    def refresh_deep_exposure(
        self,
        *,
        crossings: int | None = None,
        lcb_revision: str | None = None,
        queue_draw: bool = True,
    ) -> dict[str, Any]:
        frame = self.current_frame
        rev = str(lcb_revision or self._expo_rev_combo.get_active_id() or "felix")
        if crossings is None:
            try:
                cross_n = int(self._expo_cross_combo.get_active_id() or "16")
            except ValueError:
                cross_n = 16
        else:
            cross_n = int(crossings)
        cross_n = max(1, min(48, cross_n))
        bundle = build_deep_exposure_bundle(
            mode=frame.mode,
            index=frame.index,
            seed=self._helios_seed,
            field_t=self._helios_field_t,
            crossings=cross_n,
            lcb_revision=rev,
            asic="ABC",
        )
        self._last_exposure_bundle = bundle
        eq7 = (bundle.get("layer1") or {}).get("eq7_bipartite_nmk") or {}
        cake = (bundle.get("layer2") or {}).get("layer_cake_curve") or {}
        self._emit_status(
            f"Deep Exposure X-Ray {bundle['frame_id']} | A_tau={cake.get('a_tau', 0)} Phi4={float(cake.get('phi4', 0.0)):.3f} | "
            f"NMK={float(eq7.get('nmk_scalar', 0.0)):.3f} ({eq7.get('scanner_state', 'OK')}) | SHA-384 {bundle['receipt_sha384'][:14]}"
        )
        if queue_draw:
            self.exposure_canvas.queue_draw()
        return bundle

    def export_deep_exposure(
        self,
        out_dir: Path | None = None,
        *,
        sync_pt2: bool = True,
    ) -> dict[str, Any]:
        bundle = self._last_exposure_bundle or self.refresh_deep_exposure(queue_draw=False)
        target_dir = Path(out_dir) if out_dir is not None else _default_deep_exposure_dir()
        dos_dir = _default_pt2_dos_dir() if sync_pt2 else None
        res = export_deep_exposure_showcase(bundle, target_dir, sync_pt2_dos_dir=dos_dir)
        self._last_exposure_export = res
        dos_note = ""
        dos_info = res.get("dos_sync")
        if dos_info:
            dos_note = f" | PT2 {dos_info['dos_open_path']}"
        self._emit_status(
            f"Exported Deep Exposure X-Ray (PNG/PDF/VDI/.GEM/EXPOXRAY.PTP){dos_note} | SHA-384 {res['receipt_sha384'][:14]}"
        )
        if self._on_log_event is not None:
            try:
                self._on_log_event(
                    {
                        "phase": "CERN_DEEP_EXPOSURE_EXPORT",
                        "model": "cern-hci",
                        "frame_id": res["frame_id"],
                        "cairo_png": res["artifacts"]["cairo_png"],
                        "vdi_gem": res["artifacts"]["vdi_gem"],
                        "pt2_ptp": res["artifacts"]["pt2_ptp"],
                        "receipt_sha384": res["receipt_sha384"],
                        "ok": res["ok"],
                    }
                )
            except Exception:
                pass
        return res

    def _on_draw_deep_exposure(self, widget: Gtk.Widget, cr: cairo.Context) -> bool:
        w = max(360, widget.get_allocated_width())
        h = max(240, widget.get_allocated_height())
        bundle = self._last_exposure_bundle
        if bundle is None:
            bundle = self.refresh_deep_exposure(queue_draw=False)
        render_deep_exposure_cairo(bundle, cr, w, h, compact=True)
        return False

    def export_pts(self, out_dir: Path | None = None) -> dict[str, Any]:
        frame = self.current_frame
        target_dir = Path(out_dir) if out_dir is not None else _default_pts_export_dir()
        res = export_hci_frame_to_pts(frame, target_dir)
        self._last_pts_export = res
        self._emit_status(
            f"Exported {res['filename']} ({res['size_bytes']} B, {res['record_count']} VDI recs, SHA-384 {res['pts_sha384'][:14]})"
        )
        if self._on_log_event is not None:
            try:
                self._on_log_event(
                    {
                        "phase": "CERN_HCI_PTS_EXPORT",
                        "model": "cern-hci",
                        "item_id": frame.frame_id,
                        "mode": frame.mode,
                        "pts_path": res["pts_path"],
                        "pts_sha384": res["pts_sha384"],
                        "ok": res["ok"],
                    }
                )
            except Exception:
                pass
        return res

    def snapshot(self) -> dict[str, Any]:
        fr = self.current_frame
        return {
            "contract": CERN_HCI_VIEW_CONTRACT,
            "engine_contract": CERN_HCI_CONTRACT,
            "mode": fr.mode,
            "frame_id": fr.frame_id,
            "index": fr.index,
            "total_frames": fr.total_frames,
            "tracks_count": len(fr.tracks),
            "active_links_count": len(fr.flint.active_links),
            "receipt_sha384": fr.receipt_sha384,
            "last_pts_export": self._last_pts_export,
            "lcb_tau": self._lcb_tau,
            "lcb_anomaly_badges": self._last_lcb_anomaly_badges,
            "hci_tau": self._hci_tau,
            "hci_anomaly_badges": self._last_hci_anomaly_badges,
            "constitutional": dict(CONSTITUTIONAL_INVARIANTS),
        }

    # ------------------------------------------------------------------
    # PyCairo Rendering: 8-Layer Cylindrical Detector Ring
    # ------------------------------------------------------------------

    def _on_draw_detector_ring(self, widget: Gtk.Widget, cr: cairo.Context) -> bool:
        w = max(120, widget.get_allocated_width())
        h = max(120, widget.get_allocated_height())
        frame = self.current_frame

        # Deep obsidian scientific canvas (strictly inside PyCairo DrawingArea)
        cr.set_source_rgb(0.031, 0.047, 0.086)
        cr.rectangle(0, 0, w, h)
        cr.fill()

        # Subtle top accent bar (Rule of 3: Blue | Obsidian | Pink)
        cr.set_source_rgba(0.23, 0.56, 0.98, 0.85)
        cr.rectangle(0, 0, w * 0.34, 2.5)
        cr.fill()
        cr.set_source_rgba(0.93, 0.29, 0.60, 0.85)
        cr.rectangle(w * 0.66, 0, w * 0.34, 2.5)
        cr.fill()

        # Top header banner (keeps ring cleanly separated from text)
        hdr_h = 52.0
        leg_h = 34.0
        ab = frame.metrics.get("anomaly_badges") if isinstance(frame.metrics, Mapping) else None
        pill_w_reserved = 0.0
        if isinstance(ab, Mapping) and ab.get("canvas_pill_text"):
            pill_txt = str(ab["canvas_pill_text"])
            sev = str(ab.get("frame_severity") or "NOMINAL").upper()
            p_rgb = (0.94, 0.27, 0.27) if sev == "ANOMALY" else ((0.96, 0.62, 0.08) if sev == "ESCALATED" else (0.06, 0.73, 0.51))
            cr.select_font_face("Monospace", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
            cr.set_font_size(9.5)
            p_ext = cr.text_extents(pill_txt)
            pw = min(w * 0.54, p_ext.width + 16.0)
            ph = 20.0
            px = w - pw - 10.0
            py = 8.0
            pill_w_reserved = pw + 22.0
            cr.set_source_rgba(p_rgb[0], p_rgb[1], p_rgb[2], 0.18)
            cr.rectangle(px, py, pw, ph)
            cr.fill()
            cr.set_source_rgba(p_rgb[0], p_rgb[1], p_rgb[2], 0.92)
            cr.set_line_width(1.1)
            cr.rectangle(px, py, pw, ph)
            cr.stroke()
            cr.set_source_rgb(0.97, 0.98, 1.0)
            cr.move_to(px + 8.0, py + 13.5)
            cr.show_text(pill_txt)

        max_title_chars = max(24, int((w - pill_w_reserved - 24.0) / 7.4))
        cr.select_font_face("Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
        cr.set_font_size(12.5)
        cr.set_source_rgb(0.94, 0.96, 0.99)
        cr.move_to(14.0, 22.0)
        cr.show_text(frame.title[:max_title_chars])

        sub_txt = frame.subtitle
        cr.select_font_face("Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_NORMAL)
        cr.set_font_size(9.5)
        while len(sub_txt) > 12 and cr.text_extents(sub_txt).width > (w - 28.0):
            sub_txt = sub_txt[:-4].rstrip() + "..."
        cr.set_source_rgba(0.70, 0.78, 0.88, 0.90)
        cr.move_to(14.0, 39.0)
        cr.show_text(sub_txt)

        # Compute ring geometry with comfortable padding for on-canvas callout pills
        avail_w = max(80.0, w - 110.0)
        avail_h = max(80.0, h - hdr_h - leg_h - 30.0)
        cx = w * 0.50
        cy = hdr_h + 12.0 + avail_h * 0.50
        max_r = min(avail_w, avail_h) * 0.455

        # Concentric zone shading (L8 outer, L6 mid ECAL/Boundary, L4 inner Tracker)
        if len(frame.layers) >= 8:
            r_l8 = frame.layers[7].radius_norm * max_r
            r_l6 = frame.layers[5].radius_norm * max_r
            r_l4 = frame.layers[3].radius_norm * max_r

            cr.new_sub_path()
            cr.arc(cx, cy, r_l8, 0.0, 2.0 * math.pi)
            cr.set_source_rgba(0.11, 0.16, 0.28, 0.42)
            cr.fill()

            cr.new_sub_path()
            cr.arc(cx, cy, r_l6, 0.0, 2.0 * math.pi)
            cr.set_source_rgba(0.18, 0.22, 0.34, 0.35)
            cr.fill()

            cr.new_sub_path()
            cr.arc(cx, cy, r_l4, 0.0, 2.0 * math.pi)
            cr.set_source_rgba(0.10, 0.28, 0.44, 0.28)
            cr.fill()

        # Radial azimuthal spokes every 30 deg
        cr.set_line_width(0.8)
        cr.set_source_rgba(0.45, 0.58, 0.76, 0.16)
        for deg in range(0, 360, 30):
            rad = math.radians(deg)
            cr.move_to(cx, cy)
            cr.line_to(cx + max_r * math.cos(rad), cy - max_r * math.sin(rad))
        cr.stroke()

        # 8 Concentric detector rings + staggered non-overlapping ring labels
        placed_boxes: list[tuple[float, float, float, float]] = []
        cr.select_font_face("Monospace", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
        cr.set_font_size(9.5)
        for idx_l, ly in enumerate(frame.layers):
            rr = ly.radius_norm * max_r
            if ly.status == "HALT":
                cr.set_source_rgba(0.94, 0.27, 0.27, 0.78)
                cr.set_line_width(1.45)
            elif ly.status == "WARN":
                cr.set_source_rgba(0.96, 0.62, 0.08, 0.68)
                cr.set_line_width(1.3)
            elif ly.index >= 7:
                cr.set_source_rgba(0.93, 0.29, 0.60, 0.42)
                cr.set_line_width(1.1)
            elif ly.index >= 5:
                cr.set_source_rgba(0.38, 0.65, 0.98, 0.42)
                cr.set_line_width(1.1)
            else:
                cr.set_source_rgba(0.22, 0.74, 0.97, 0.45)
                cr.set_line_width(1.0)
            cr.new_sub_path()
            cr.arc(cx, cy, rr, 0.0, 2.0 * math.pi)
            cr.stroke()

            # Alternate label azimuth slightly so L1..L8 never collide vertically
            lbl_ang = math.radians(38.0 if idx_l % 2 == 0 else -38.0)
            lx = cx + (rr + 4.0) * math.cos(lbl_ang)
            ly_y = cy - (rr + 4.0) * math.sin(lbl_ang)
            cr.set_source_rgba(0.76, 0.85, 0.95, 0.86)
            cr.move_to(lx, ly_y)
            cr.show_text(ly.code)
            placed_boxes.append((lx - 2.0, ly_y - 11.0, 20.0, 13.0))

        # Beam spot / interaction origin marker
        cr.new_sub_path()
        cr.arc(cx, cy, 3.6, 0.0, 2.0 * math.pi)
        cr.set_source_rgb(0.96, 0.98, 1.0)
        cr.fill()

        # Draw tracks + per-layer hit markers + pill-backed collision-avoiding track callouts
        tb_by_id: dict[str, Mapping[str, Any]] = {}
        if isinstance(ab, Mapping):
            for tb in (ab.get("track_badges") or []):
                if isinstance(tb, Mapping) and tb.get("track_id"):
                    tb_by_id[str(tb["track_id"])] = tb

        for tr in frame.tracks:
            rgb = _CAIRO_PALETTE.get(tr.color_key, _CAIRO_PALETTE["cyan"])
            tb = tb_by_id.get(tr.track_id) or {}
            above_tau = bool(tb.get("above_tau", False))
            pts = tr.path_norm
            if len(pts) >= 2:
                # Subtle outer glow
                cr.save()
                if tr.dashed:
                    cr.set_dash([5.5, 4.0], 0.0)
                cr.set_source_rgba(rgb[0], rgb[1], rgb[2], 0.26)
                cr.set_line_width(5.0 if above_tau else 4.0)
                cr.move_to(cx + pts[0][0] * max_r, cy - pts[0][1] * max_r)
                for px, py in pts[1:]:
                    cr.line_to(cx + px * max_r, cy - py * max_r)
                cr.stroke()

                # Crisp core trajectory
                cr.set_source_rgba(rgb[0], rgb[1], rgb[2], 0.96)
                cr.set_line_width(2.2 if above_tau else 1.8)
                cr.move_to(cx + pts[0][0] * max_r, cy - pts[0][1] * max_r)
                for px, py in pts[1:]:
                    cr.line_to(cx + px * max_r, cy - py * max_r)
                cr.stroke()
                cr.restore()

            # Plot actual recorded detector hits ONLY (neutral photons have 0 hits in L1-L4!)
            for h_pt in tr.hits:
                hx = cx + h_pt.x_norm * max_r
                hy = cy - h_pt.y_norm * max_r
                is_ecal_photon = (tr.category == "photon" and h_pt.layer_index in (5, 6))
                dot_r = 4.8 if is_ecal_photon else 3.3
                # Subtle outer hit halo
                cr.new_sub_path()
                cr.arc(hx, hy, dot_r + 2.4, 0.0, 2.0 * math.pi)
                cr.set_source_rgba(rgb[0], rgb[1], rgb[2], 0.24)
                cr.fill()
                if is_ecal_photon:
                    cr.new_sub_path()
                    cr.move_to(hx, hy - dot_r - 1.0)
                    cr.line_to(hx + dot_r + 1.0, hy)
                    cr.line_to(hx, hy + dot_r + 1.0)
                    cr.line_to(hx - dot_r - 1.0, hy)
                    cr.close_path()
                    cr.set_source_rgba(rgb[0], rgb[1], rgb[2], 0.98)
                    cr.fill_preserve()
                    cr.set_source_rgb(0.03, 0.05, 0.09)
                    cr.set_line_width(1.0)
                    cr.stroke()
                else:
                    cr.new_sub_path()
                    cr.arc(hx, hy, dot_r, 0.0, 2.0 * math.pi)
                    cr.set_source_rgba(rgb[0], rgb[1], rgb[2], 0.98)
                    cr.fill()
                    cr.new_sub_path()
                    cr.arc(hx, hy, max(1.2, dot_r * 0.44), 0.0, 2.0 * math.pi)
                    cr.set_source_rgb(0.03, 0.05, 0.09)
                    cr.fill()

            # Collision-avoiding pill-backed track callout tag at endpoint
            if pts:
                ex = cx + pts[-1][0] * max_r
                ey = cy - pts[-1][1] * max_r
                dist = math.hypot(ex - cx, ey - cy) or 1.0
                ux, uy = (ex - cx) / dist, (ey - cy) / dist
                base_tag = str(tb.get("short_tag") or f"{tr.track_id} ({len(tr.hits)}h)")
                callout = f"{base_tag}*" if above_tau else base_tag
                cr.select_font_face("Monospace", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
                cr.set_font_size(8.8)
                ext = cr.text_extents(callout)
                bw = ext.width + 9.0
                bh = 15.0

                def _clamp_box(bx_in: float, by_in: float) -> tuple[float, float]:
                    return (
                        max(5.0, min(w - bw - 5.0, bx_in)),
                        max(hdr_h + 2.0, min(h - leg_h - bh - 4.0, by_in)),
                    )

                def _box_overlaps(bx_in: float, by_in: float) -> bool:
                    return any(
                        not (
                            bx_in + bw + 3.0 < ox
                            or bx_in > ox + ow + 3.0
                            or by_in + bh + 2.0 < oy
                            or by_in > oy + oh + 2.0
                        )
                        for ox, oy, ow, oh in placed_boxes
                    )

                bx0 = ex + ux * 13.0 - (bw if ux < -0.15 else (bw * 0.5 if ux < 0.15 else 0.0))
                by0 = ey + uy * 13.0 - bh * 0.5
                best_bx, best_by = _clamp_box(bx0, by0)
                if _box_overlaps(best_bx, best_by):
                    base_ang = math.atan2(ey - cy, ex - cx)
                    for rad_push, d_ang in (
                        (18.0, 0.0), (28.0, 0.0), (20.0, 0.22), (20.0, -0.22),
                        (30.0, 0.36), (30.0, -0.36), (36.0, 0.54), (36.0, -0.54),
                    ):
                        ang = base_ang + d_ang
                        cx2 = ex + math.cos(ang) * rad_push
                        cy2 = ey + math.sin(ang) * rad_push
                        cand_x = cx2 - (bw if math.cos(ang) < -0.15 else (bw * 0.5 if math.cos(ang) < 0.15 else 0.0))
                        tbx, tby = _clamp_box(cand_x, cy2 - bh * 0.5)
                        if not _box_overlaps(tbx, tby):
                            best_bx, best_by = tbx, tby
                            break

                placed_boxes.append((best_bx, best_by, bw, bh))
                ax = max(best_bx, min(best_bx + bw, ex))
                ay = max(best_by, min(best_by + bh, ey))
                cr.set_source_rgba(rgb[0], rgb[1], rgb[2], 0.65)
                cr.set_line_width(0.9)
                cr.move_to(ex, ey)
                cr.line_to(ax, ay)
                cr.stroke()

                cr.set_source_rgba(0.027, 0.047, 0.086, 0.92)
                cr.rectangle(best_bx, best_by, bw, bh)
                cr.fill()
                cr.set_source_rgba(rgb[0], rgb[1], rgb[2], 0.95)
                cr.set_line_width(1.25 if above_tau else 0.85)
                cr.rectangle(best_bx, best_by, bw, bh)
                cr.stroke()

                if above_tau:
                    cr.set_source_rgb(0.98, 0.99, 1.0)
                else:
                    cr.set_source_rgba(rgb[0], rgb[1], rgb[2], 0.98)
                cr.move_to(best_bx + 4.5, best_by + 11.0)
                cr.show_text(callout)

        # Compact bottom color legend strip
        ly_base = h - 13.0
        legend_items = (
            ("pink", "Verified / Muon (L8)"),
            ("blue", "Multi-Modal / e- (L5-L6)"),
            ("gold", "Neutral Photon (ECAL Only)"),
            ("red", "Overconf Err / Defect"),
            ("amber", "Selective Abstention"),
        )
        cr.select_font_face("Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_NORMAL)
        cr.set_font_size(9.5)
        lx_cur = 14.0
        for ckey, ltxt in legend_items:
            ext = cr.text_extents(ltxt)
            if lx_cur + ext.width + 24.0 > w - 52.0:
                break
            rgb = _CAIRO_PALETTE[ckey]
            cr.arc(lx_cur + 4.0, ly_base - 3.5, 3.8, 0.0, 2.0 * math.pi)
            cr.set_source_rgb(*rgb)
            cr.fill()
            cr.set_source_rgba(0.82, 0.88, 0.95, 0.92)
            cr.move_to(lx_cur + 11.0, ly_base)
            cr.show_text(ltxt)
            lx_cur += ext.width + 22.0
        cr.select_font_face("Monospace", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
        cr.set_font_size(9.0)
        cr.set_source_rgba(0.58, 0.77, 0.99, 0.95)
        cr.move_to(min(w - 46.0, lx_cur + 2.0), ly_base)
        cr.show_text("* >tau")

        # Outer border
        cr.set_source_rgba(0.22, 0.74, 0.97, 0.25)
        cr.set_line_width(1.0)
        cr.rectangle(0.5, 0.5, w - 1.0, h - 1.0)
        cr.stroke()
        return False

    # ------------------------------------------------------------------
    # PyCairo Rendering: Live 24-LED FLINT Link Strip
    # ------------------------------------------------------------------

    def _on_draw_flint_leds(self, widget: Gtk.Widget, cr: cairo.Context) -> bool:
        w = max(120, widget.get_allocated_width())
        h = max(48, widget.get_allocated_height())
        flint = self.current_frame.flint

        cr.set_source_rgb(0.031, 0.047, 0.086)
        cr.rectangle(0, 0, w, h)
        cr.fill()

        # Header line
        cr.select_font_face("Monospace", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
        cr.set_font_size(10.0)
        cr.set_source_rgb(0.86, 0.92, 0.98)
        cr.move_to(10.0, 15.0)
        bp_txt = "BACKPRESSURE: ON" if flint.backpressure else "BACKPRESSURE: OFF"
        cr.show_text(f"FLINT 24-LINK BAR  |  ACTIVE {len(flint.active_links):02d}/24")

        cr.set_source_rgb(*(0.94, 0.27, 0.27) if flint.backpressure else (0.18, 0.82, 0.45))
        ext = cr.text_extents(bp_txt)
        cr.move_to(max(220.0, w - ext.width - 10.0), 15.0)
        cr.show_text(bp_txt)

        # Draw 24 numbered LED indicators + proportional load bar
        pad_x = 10.0
        slot_w = max(10.0, (w - 2.0 * pad_x) / FLINT_CHANNELS)
        led_y = 31.0
        bar_top = 42.0
        bar_max_h = max(8.0, h - 57.0)

        cr.set_font_size(8.0)
        for i in range(FLINT_CHANNELS):
            sx = pad_x + i * slot_w
            cx = sx + slot_w * 0.5
            state = flint.link_states[i] if i < len(flint.link_states) else "IDLE"
            load = float(flint.link_loads[i]) if i < len(flint.link_loads) else 0.0

            if state == "BACKPRESSURE":
                col = _CAIRO_PALETTE["red"]
            elif state == "WARN":
                col = _CAIRO_PALETTE["amber"]
            elif state == "ACTIVE":
                col = _CAIRO_PALETTE["pink"] if i % 2 == 0 else _CAIRO_PALETTE["cyan"]
            else:
                col = (0.20, 0.25, 0.34)

            # LED glow + bulb
            if state != "IDLE":
                cr.new_sub_path()
                cr.arc(cx, led_y, 6.2, 0.0, 2.0 * math.pi)
                cr.set_source_rgba(col[0], col[1], col[2], 0.26)
                cr.fill()
            cr.new_sub_path()
            cr.arc(cx, led_y, 3.8, 0.0, 2.0 * math.pi)
            cr.set_source_rgb(*col)
            cr.fill()

            # Load meter bar
            bw = max(4.0, slot_w - 5.0)
            bx = cx - bw * 0.5
            cr.set_source_rgba(0.18, 0.24, 0.34, 0.65)
            cr.rectangle(bx, bar_top, bw, bar_max_h)
            cr.fill()
            if load > 0.0:
                lh = max(2.0, bar_max_h * min(1.0, load))
                cr.set_source_rgba(col[0], col[1], col[2], 0.90)
                cr.rectangle(bx, bar_top + (bar_max_h - lh), bw, lh)
                cr.fill()

            # Index number (every 2nd label if narrow, all 24 if wide enough)
            if slot_w >= 16.0 or i % 2 == 0:
                cr.set_source_rgba(0.68, 0.76, 0.86, 0.85)
                lbl = f"{i:02d}"
                te = cr.text_extents(lbl)
                cr.move_to(cx - te.width * 0.5, h - 4.0)
                cr.show_text(lbl)

        cr.set_source_rgba(0.22, 0.74, 0.97, 0.25)
        cr.set_line_width(1.0)
        cr.rectangle(0.5, 0.5, w - 1.0, h - 1.0)
        cr.stroke()
        return False


__all__ = [
    "CERN_HCI_CSS",
    "CERN_HCI_VIEW_CONTRACT",
    "GemCernHciView",
]
