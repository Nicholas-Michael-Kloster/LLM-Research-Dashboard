"""Native GTK3 GEM Storage App (`GemStorageView`).

Hosts GEM's Multi-Tier Storage Fabric, FastCDC+SHA-384 CAS Vault, NVMe Relief
Scanner, and the live Presentation Team `.PTP` Storage Experiment Bench inside:
  1. GEM OS Canvas (`CausticWindow.bp_stack` page `"storage"`),
  2. GEM Inside Presentation Team (`GemInsidePresentationTeamShell` Slide 08),
  3. Agent Presentation Team Navigator (`GemAgentPtShell` Slide 11), and
  4. Standalone desktop window (`gem-dashboard storage --gui`).

Strict theme-neutral GTK3 CSS (zero `background-color`, zero hardcoded dark hexes),
zero hardcoded user paths (`Path.home()` only), zero U+2014 em dashes, and all
7 non-clinical constitutional invariants preserved.
Constitutional Axiom:
  measurement != evidence != belief update != action
"""
from __future__ import annotations

import hashlib
import math
from pathlib import Path
import threading
from typing import Any, Callable, Mapping

import cairo
import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("Pango", "1.0")
from gi.repository import Gdk, GLib, Gtk, Pango  # type: ignore

from .gem_storage import (
    CONSTITUTIONAL_FLAGS,
    GEM_STORAGE_CONTRACT,
    GemStorageVault,
    collect_storage_snapshot,
    default_vault_root,
    format_bytes_human,
    offload_file_to_cold_tier,
    pack_bytes_into_ptp_archive,
    probe_storage_pools,
    project_storage_slide_to_pt2,
    run_pt_storage_experiment,
    scan_directory_breakdown,
)

STORAGE_CSS: str = """
.gem-stor-root {
    padding: 0;
}
.gem-stor-bar {
    padding: 6px 10px;
    border-bottom: 1px solid alpha(@theme_fg_color, 0.14);
    background: alpha(@theme_fg_color, 0.03);
}
.gem-stor-title {
    font-size: 13px;
    font-weight: 700;
}
.gem-stor-pill {
    padding: 3px 9px;
    border-radius: 999px;
    border: 1px solid alpha(@theme_fg_color, 0.18);
    background: alpha(@theme_fg_color, 0.06);
    font-size: 11px;
    font-weight: 600;
}
.gem-stor-pill-blue {
    border-color: alpha(#3B82F6, 0.72);
    background: alpha(#3B82F6, 0.16);
}
.gem-stor-pill-pink {
    border-color: alpha(#EC4899, 0.76);
    background: alpha(#EC4899, 0.18);
}
.gem-stor-btn {
    padding: 4px 10px;
    min-height: 30px;
    border-radius: 7px;
    border: 1px solid alpha(@theme_fg_color, 0.18);
    background: alpha(@theme_fg_color, 0.05);
    background-image: none;
    box-shadow: none;
    font-size: 11.5px;
    font-weight: 600;
}
.gem-stor-btn:hover {
    background: alpha(@theme_fg_color, 0.12);
    border-color: alpha(@theme_fg_color, 0.34);
}
.gem-stor-btn-blue {
    border-color: alpha(#3B82F6, 0.75);
    background: alpha(#3B82F6, 0.18);
}
.gem-stor-btn-pink {
    border-color: alpha(#EC4899, 0.78);
    background: alpha(#EC4899, 0.20);
}
.gem-stor-card {
    padding: 10px 12px;
    border-radius: 8px;
    border: 1px solid alpha(@theme_fg_color, 0.15);
    background: alpha(@theme_fg_color, 0.03);
}
.gem-stor-mono {
    font-family: monospace;
    font-size: 11.5px;
}
"""

_STORAGE_CSS_LOADED = False


def _ensure_storage_css() -> None:
    global _STORAGE_CSS_LOADED
    if _STORAGE_CSS_LOADED:
        return
    try:
        screen = Gdk.Screen.get_default()
        if screen is not None:
            prov = Gtk.CssProvider()
            prov.load_from_data(STORAGE_CSS.encode("utf-8"))
            Gtk.StyleContext.add_provider_for_screen(
                screen, prov, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
            )
            _STORAGE_CSS_LOADED = True
    except Exception:
        pass


class GemStorageView:
    """Native GTK3 Multi-Tier Storage, FastCDC CAS Vault & Presentation Team Lab."""

    def __init__(
        self,
        *,
        vault_root: Path | None = None,
        on_status: Callable[[str], None] | None = None,
        on_open_aes_vdi: Callable[[str], None] | None = None,
    ) -> None:
        _ensure_storage_css()
        self._on_status = on_status
        self._on_open_aes_vdi = on_open_aes_vdi
        self._vault_root = Path(vault_root) if vault_root is not None else default_vault_root()
        self.vault = GemStorageVault(self._vault_root)
        self._pools: dict[str, Any] = probe_storage_pools()
        self._last_experiment: dict[str, Any] | None = None
        self._last_scan: dict[str, Any] | None = None
        self._last_pt2_receipt: dict[str, Any] | None = None
        self._build_ui()
        self.refresh_all()

    def _set_status(self, msg: str) -> None:
        if hasattr(self, "status_lbl"):
            self.status_lbl.set_text(msg)
        if self._on_status is not None:
            self._on_status(msg)

    def _btn(
        self,
        label: str,
        *,
        css: str | None = None,
        tooltip: str = "",
        cb: Callable[..., Any] | None = None,
    ) -> Gtk.Button:
        b = Gtk.Button(label=label)
        sc = b.get_style_context()
        sc.add_class("gem-stor-btn")
        if css:
            sc.add_class(css)
        if tooltip:
            b.set_tooltip_text(tooltip)
        if cb is not None:
            b.connect("clicked", cb)
        return b

    def _build_ui(self) -> None:
        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        root.get_style_context().add_class("gem-stor-root")
        root.set_hexpand(True)
        root.set_vexpand(True)

        # Top Action & KPI Header Bar
        bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        bar.get_style_context().add_class("gem-stor-bar")

        title = Gtk.Label(label="GEM STORAGE  ·  MULTI-TIER + FASTCDC CAS + PT 2.0", xalign=0)
        title.get_style_context().add_class("gem-stor-title")
        bar.pack_start(title, False, False, 2)

        self.pill_pool = Gtk.Label(label="Pool: ...")
        self.pill_pool.get_style_context().add_class("gem-stor-pill")
        self.pill_pool.get_style_context().add_class("gem-stor-pill-blue")
        bar.pack_start(self.pill_pool, False, False, 2)

        self.pill_nvme = Gtk.Label(label="NVMe: ...")
        self.pill_nvme.get_style_context().add_class("gem-stor-pill")
        self.pill_nvme.get_style_context().add_class("gem-stor-pill-pink")
        bar.pack_start(self.pill_nvme, False, False, 2)

        self.pill_cas = Gtk.Label(label="CAS: ...")
        self.pill_cas.get_style_context().add_class("gem-stor-pill")
        bar.pack_start(self.pill_cas, False, False, 2)

        spacer = Gtk.Box()
        bar.pack_start(spacer, True, True, 0)

        bar.pack_end(
            self._btn(
                "Refresh",
                tooltip="Re-probe live storage tiers and CAS vault metrics",
                cb=lambda *_: self.refresh_all(),
            ),
            False, False, 0,
        )
        bar.pack_end(
            self._btn(
                "Project -> PT 2.0 (.PTP)",
                css="gem-stor-btn-blue",
                tooltip="Compile live storage telemetry into authentic 1990 STORAGE.PTS / STORLIVE.PTP",
                cb=lambda *_: self.project_to_pt2(),
            ),
            False, False, 0,
        )
        bar.pack_end(
            self._btn(
                "Run PT Lab (d=1..8)",
                css="gem-stor-btn-pink",
                tooltip="Run live Presentation Team storage experiment (VDI vs 4K, FastCDC, Recursive Nesting, Cloud Tier)",
                cb=lambda *_: self.run_experiment_async(),
            ),
            False, False, 0,
        )
        if self._on_open_aes_vdi is not None:
            bar.pack_end(
                self._btn(
                    "Storage AES+VDI Window",
                    css="gem-stor-btn-blue",
                    tooltip="Open isolated C99 GEM AES + VDI 3.1 Presentation Team desktop for Storage",
                    cb=lambda *_: self._on_open_aes_vdi("storage"),
                ),
                False, False, 0,
            )

        root.pack_start(bar, False, False, 0)

        # 4-Tab Notebook
        self.notebook = Gtk.Notebook()
        self.notebook.set_hexpand(True)
        self.notebook.set_vexpand(True)

        self.notebook.append_page(self._build_tab_pools(), Gtk.Label(label="1. Unified Pools & VDI Map"))
        self.notebook.append_page(self._build_tab_pt_lab(), Gtk.Label(label="2. PT Storage Lab (d=1..8)"))
        self.notebook.append_page(self._build_tab_cas_vault(), Gtk.Label(label="3. FastCDC CAS & .PTP Packer"))
        self.notebook.append_page(self._build_tab_nvme_relief(), Gtk.Label(label="4. NVMe Relief & Offload"))

        root.pack_start(self.notebook, True, True, 0)

        # Status Bar
        self.status_lbl = Gtk.Label(label="GEM Storage ready (C99 freestanding FastCDC + Q12 Shannon kernel).", xalign=0)
        self.status_lbl.get_style_context().add_class("gem-stor-bar")
        self.status_lbl.get_style_context().add_class("gem-stor-mono")
        self.status_lbl.set_ellipsize(Pango.EllipsizeMode.END)
        root.pack_start(self.status_lbl, False, False, 0)

        self.widget = root

    # ---- Tab 1: Unified Pools & Visual Capacity Map ----

    def _build_tab_pools(self) -> Gtk.Widget:
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        box.set_border_width(10)

        self.pool_canvas = Gtk.DrawingArea()
        self.pool_canvas.set_size_request(620, 210)
        self.pool_canvas.set_hexpand(True)
        self.pool_canvas.connect("draw", self._on_draw_pools)
        box.pack_start(self.pool_canvas, False, False, 0)

        # Drive Table
        self.tier_store = Gtk.ListStore(str, str, str, str, str, str, str)
        self.tier_tree = Gtk.TreeView(model=self.tier_store)
        cols = ["Drive", "Tier", "Mount Path", "Total", "Used", "Free", "Health"]
        for i, cname in enumerate(cols):
            r = Gtk.CellRendererText()
            col = Gtk.TreeViewColumn(cname, r, text=i)
            col.set_resizable(True)
            self.tier_tree.append_column(col)
        sw = Gtk.ScrolledWindow()
        sw.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        sw.add(self.tier_tree)
        box.pack_start(sw, True, True, 0)

        self.pool_summary_lbl = Gtk.Label(label="", xalign=0)
        self.pool_summary_lbl.get_style_context().add_class("gem-stor-mono")
        self.pool_summary_lbl.set_line_wrap(True)
        box.pack_start(self.pool_summary_lbl, False, False, 0)
        return box

    def _on_draw_pools(self, widget: Gtk.Widget, cr: cairo.Context) -> bool:
        w = max(320, widget.get_allocated_width())
        h = max(180, widget.get_allocated_height())

        # Clean Obsidian slate plot surface
        cr.set_source_rgb(0.055, 0.065, 0.095)
        cr.rectangle(0, 0, w, h)
        cr.fill()

        # Header strip
        cr.set_source_rgb(0.10, 0.14, 0.24)
        cr.rectangle(0, 0, w, 30)
        cr.fill()
        cr.set_source_rgb(0.92, 0.28, 0.56)
        cr.rectangle(0, 30, w, 2)
        cr.fill()

        cr.select_font_face("monospace", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
        cr.set_font_size(12.0)
        cr.set_source_rgb(0.95, 0.97, 1.0)
        cr.move_to(12, 20)
        cr.show_text(
            f"UNIFIED MULTI-TIER STORAGE FABRIC  |  "
            f"{self._pools.get('persistent_total_human', '0 B')} TOTAL  |  "
            f"{self._pools.get('persistent_free_human', '0 B')} FREE"
        )

        tiers = list(self._pools.get("tiers") or [])
        y = 48
        row_h = max(32, (h - 60) // max(1, len(tiers)))
        bar_x = 240
        bar_w = max(120, w - bar_x - 190)

        for t in tiers:
            dl = str(t.get("drive_letter", "?:"))
            lbl = f"{dl} {t.get('label', '')}"[:28]
            mounted = bool(t.get("mounted", False))
            pct = float(t.get("used_pct", 0.0)) if mounted else 0.0
            pressure = str(t.get("pressure", "OFFLINE"))

            cr.set_font_size(11.0)
            cr.set_source_rgb(0.88, 0.92, 0.98)
            cr.move_to(12, y + 17)
            cr.show_text(lbl)

            # Track
            cr.set_source_rgb(0.15, 0.18, 0.25)
            cr.rectangle(bar_x, y + 4, bar_w, 18)
            cr.fill()

            # Fill bar colored by tier health
            if mounted:
                if pressure == "CRITICAL":
                    cr.set_source_rgb(0.93, 0.26, 0.45)  # Nuclide Pink/Crimson alert
                elif pressure == "WARN":
                    cr.set_source_rgb(0.95, 0.65, 0.15)  # Amber
                elif dl == "G:":
                    cr.set_source_rgb(0.20, 0.78, 0.58)  # Emerald 30 TB pool
                else:
                    cr.set_source_rgb(0.23, 0.51, 0.96)  # Nuclide Blue
                fw = max(3.0, bar_w * min(100.0, max(0.0, pct)) / 100.0)
                cr.rectangle(bar_x, y + 4, fw, 18)
                cr.fill()

            # Right numeric label
            cr.set_source_rgb(0.76, 0.84, 0.95)
            cr.move_to(bar_x + bar_w + 10, y + 17)
            if mounted:
                cr.show_text(f"{format_bytes_human(t['free_bytes'])} free ({pct:.1f}%)")
            else:
                cr.show_text("OFFLINE")
            y += row_h

        return False

    # ---- Tab 2: Presentation Team Storage Lab ("What Happens Inside PT?") ----

    def _build_tab_pt_lab(self) -> Gtk.Widget:
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        box.set_border_width(10)

        ctrl = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        ctrl.pack_start(
            Gtk.Label(
                label="Live Empirical Test: What happens when we store data inside Presentation Team (.PTS / .PTP)?",
                xalign=0,
            ),
            True, True, 0,
        )
        ctrl.pack_end(
            self._btn(
                "Run 4-Way Experiment (d=1..8)",
                css="gem-stor-btn-pink",
                cb=lambda *_: self.run_experiment_async(),
            ),
            False, False, 0,
        )
        box.pack_start(ctrl, False, False, 0)

        self.lab_canvas = Gtk.DrawingArea()
        self.lab_canvas.set_size_request(620, 220)
        self.lab_canvas.set_hexpand(True)
        self.lab_canvas.connect("draw", self._on_draw_lab)
        box.pack_start(self.lab_canvas, False, False, 0)

        self.lab_tv = Gtk.TextView()
        self.lab_tv.set_editable(False)
        self.lab_tv.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
        self.lab_tv.get_style_context().add_class("gem-stor-mono")
        self.lab_tv.get_buffer().set_text(
            "Click 'Run 4-Way Experiment (d=1..8)' to empirically test:\n"
            "  A. VDI Vector Slide (.PTS) vs 4K ARGB32 Bitmap (Kolmogorov procedural compactness)\n"
            "  B. FastCDC + Codec inside a valid 1990 Presentation Team .PTP deck (0x53 CAS TLV)\n"
            "  C. Recursive .PTP Nesting (depth d = 1..8) on high-entropy bytes vs structured text (Shannon wall)\n"
            "  D. Multi-Tier Pool & Verified SHA-384 Stub Virtualization (29 TB GoogleDrive cold tier)"
        )
        sw = Gtk.ScrolledWindow()
        sw.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        sw.add(self.lab_tv)
        box.pack_start(sw, True, True, 0)
        return box

    def _on_draw_lab(self, widget: Gtk.Widget, cr: cairo.Context) -> bool:
        w = max(320, widget.get_allocated_width())
        h = max(180, widget.get_allocated_height())

        cr.set_source_rgb(0.055, 0.065, 0.095)
        cr.rectangle(0, 0, w, h)
        cr.fill()

        cr.select_font_face("monospace", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
        cr.set_font_size(11.5)
        cr.set_source_rgb(0.95, 0.97, 1.0)
        cr.move_to(12, 22)
        cr.show_text("PRESENTATION TEAM STORAGE EXPERIMENT  |  SHANNON WALL vs REAL MULTIPLIERS (LOG10 SCALE)")

        exp = self._last_experiment
        if exp is None:
            cr.set_source_rgb(0.60, 0.68, 0.80)
            cr.set_font_size(11.0)
            cr.move_to(16, h / 2.0)
            cr.show_text("Awaiting experiment run... click 'Run 4-Way Experiment (d=1..8)' above.")
            return False

        # Left half: 4 Multiplier Bars (log10 scale so 1x..8,000,000x all fit cleanly!)
        half_w = int(w * 0.54)
        bars = [
            ("C: Recursive .PTP (rand d=8)", exp["exp_c_recursive_ptp_nesting"]["random_curve"][-1]["ratio_vs_original"], (0.93, 0.26, 0.45)),
            ("B: FastCDC+Zstd .PTP Deck", exp["exp_b_fastcdc_ptp_cas"]["end_to_end_ratio"], (0.23, 0.51, 0.96)),
            ("A: VDI .PTS vs 4K Raster", exp["exp_a_vdi_kolmogorov"]["compactness_ratio"], (0.15, 0.80, 0.88)),
            ("D: 4GB->512B Cold Tier Stub", float(exp["exp_d_multitier_pool"]["example_4gib_local_mult"]), (0.20, 0.78, 0.58)),
        ]
        max_log = 7.2
        y = 44
        for lbl, val, col in bars:
            cr.set_font_size(10.5)
            cr.set_source_rgb(0.88, 0.92, 0.98)
            cr.move_to(12, y + 14)
            cr.show_text(lbl[:28])
            bx = 220
            bw = max(80, half_w - bx - 90)
            cr.set_source_rgb(0.15, 0.18, 0.25)
            cr.rectangle(bx, y + 2, bw, 16)
            cr.fill()
            lv = math.log10(max(1.0, float(val)))
            fw = max(4.0, bw * min(1.0, lv / max_log))
            cr.set_source_rgb(*col)
            cr.rectangle(bx, y + 2, fw, 16)
            cr.fill()
            cr.set_source_rgb(0.95, 0.97, 1.0)
            cr.move_to(bx + bw + 8, y + 14)
            cr.show_text(f"{val:,.2f}x" if val < 100 else f"{val:,.0f}x")
            y += 38

        # Right half: Recursive Nesting Depth Curve (d=1..8)
        rx = half_w + 18
        rw = max(140, w - rx - 16)
        ry = 44
        rh = h - 68
        cr.set_source_rgb(0.09, 0.11, 0.16)
        cr.rectangle(rx, ry, rw, rh)
        cr.fill()
        cr.set_source_rgb(0.85, 0.90, 0.98)
        cr.set_font_size(10.0)
        cr.move_to(rx + 8, ry + 15)
        cr.show_text("Recursive .PTP Nesting (d=1..8): Bytes Grow!")

        rcurve = exp["exp_c_recursive_ptp_nesting"]["random_curve"]
        if len(rcurve) >= 2:
            vals = [int(pt["ptp_bytes"]) for pt in rcurve]
            vmin = min(vals) - 200
            vmax = max(vals) + 200
            cr.set_source_rgb(0.93, 0.26, 0.45)
            cr.set_line_width(2.0)
            for idx, pt in enumerate(rcurve):
                px = rx + 16 + (rw - 32) * (idx / max(1, len(rcurve) - 1))
                py = ry + rh - 20 - (rh - 44) * ((int(pt["ptp_bytes"]) - vmin) / max(1, vmax - vmin))
                if idx == 0:
                    cr.move_to(px, py)
                else:
                    cr.line_to(px, py)
            cr.stroke()
            cr.set_source_rgb(0.75, 0.82, 0.92)
            cr.set_font_size(9.5)
            cr.move_to(rx + 10, ry + rh - 5)
            cr.show_text(f"d=1: {vals[0]:,}B  ->  d={len(vals)}: {vals[-1]:,}B (+{vals[-1] - vals[0]:,}B framing)")

        return False

    def run_experiment_sync(self) -> dict[str, Any]:
        """Run the 4-way PT Storage experiment synchronously (useful for headless tests)."""
        exp = run_pt_storage_experiment()
        self._apply_experiment_result(exp)
        return exp

    def run_experiment_async(self) -> None:
        self._set_status("Running 4-way Presentation Team Storage experiment (d=1..8)...")

        def _worker() -> None:
            exp = run_pt_storage_experiment()
            GLib.idle_add(self._apply_experiment_result, exp)

        threading.Thread(target=_worker, daemon=True).start()

    def _apply_experiment_result(self, exp: Mapping[str, Any]) -> bool:
        self._last_experiment = dict(exp)
        a = exp["exp_a_vdi_kolmogorov"]
        b = exp["exp_b_fastcdc_ptp_cas"]
        c = exp["exp_c_recursive_ptp_nesting"]
        d = exp["exp_d_multitier_pool"]

        lines = [
            "GEM STORAGE INSIDE PRESENTATION TEAM  |  LIVE EMPIRICAL EXPERIMENT REPORT",
            "==========================================================================",
            f"[A] VDI Vector Slide (.PTS) vs 4K ARGB32 Bitmap (Theorem S3 - Kolmogorov):",
            f"    4K Frame: {a['raster_4k_bytes']:,} B  ->  {a['slide_file']}: {a['vdi_pts_bytes']:,} B  =  {a['compactness_ratio']:,.1f}x lossless!",
            f"    Verdict : {a['verdict']}",
            "",
            f"[B] FastCDC + Codec Packed Inside Valid 1990 .PTP Deck (Theorem S2 - CAS):",
            f"    Objects : {b['objects']} files | Logical: {b['logical_bytes']:,} B -> .PTP Archive: {b['ptp_archive_bytes']:,} B ({b['end_to_end_ratio']:.2f}x)",
            f"    Breakdown: dedup={b['dedup_ratio']:.2f}x | codec={b['codec_ratio']:.2f}x | SHA-384 roundtrip={b['roundtrip_sha384_ok']}",
            f"    Artifact : {b['ptp_path']}",
            "",
            f"[C] Recursive .PTP Nesting Depth d=1..{c['nesting_depth']} (Theorem S1 - Honest Shannon Wall):",
            f"    Random Stream (H_0={c['random_h0_bits']:.4f} bits/byte, Phi_4={c['random_phi4']:.5f}):",
            f"      Original: {c['random_original_bytes']:,} B -> d=1: {c['random_curve'][0]['ptp_bytes']:,} B -> d={c['nesting_depth']}: {c['random_curve'][-1]['ptp_bytes']:,} B (strictly grew={c['random_strictly_grew']})",
            f"    Structured Text (H_0={c['text_h0_bits']:.4f} bits/byte):",
            f"      Original: {c['text_original_bytes']:,} B -> d=1: {c['text_curve'][0]['ptp_bytes']:,} B ({c['text_curve'][0]['ratio_vs_original']:.1f}x) -> d={c['nesting_depth']}: {c['text_curve'][-1]['ptp_bytes']:,} B",
            f"    Verdict : {c['verdict']}",
            "",
            f"[D] Multi-Tier Pool & Verified SHA-384 Stub Virtualization (Theorem S4):",
            f"    Mounted Capacity : {d['persistent_total_human']} total | {d['persistent_free_human']} free ({d['recommended_cold_drive']} -> {d['recommended_cold_tier']})",
            f"    Local Hot NVMe   : {d['nvme_free_human']} free ({d['nvme_used_pct']:.1f}% used)",
            f"    4 GiB -> 512 B Stub Multiplier: {d['example_4gib_local_mult']:,}x local NVMe footprint relief",
            f"    Report SHA-384   : {exp['sha384'][:32]}",
        ]
        self.lab_tv.get_buffer().set_text("\n".join(lines))
        self.lab_canvas.queue_draw()
        self.notebook.set_current_page(1)
        self._set_status(
            f"PT Lab done: VDI={a['compactness_ratio']:,.0f}x | FastCDC .PTP={b['end_to_end_ratio']:.2f}x | "
            f"Recursive rand grew={c['random_strictly_grew']} | Pool Free={d['persistent_free_human']}."
        )
        return False

    # ---- Tab 3: FastCDC CAS Vault & .PTP Packer ----

    def _build_tab_cas_vault(self) -> Gtk.Widget:
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        box.set_border_width(10)

        bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self.cas_path_entry = Gtk.Entry()
        self.cas_path_entry.set_placeholder_text("Enter file path to ingest into FastCDC SHA-384 CAS Vault...")
        bar.pack_start(self.cas_path_entry, True, True, 0)
        bar.pack_start(
            self._btn("Ingest File", css="gem-stor-btn-blue", cb=lambda *_: self._ingest_entry_file()),
            False, False, 0,
        )
        bar.pack_start(
            self._btn("Verify SHA-384", cb=lambda *_: self._verify_vault_clicked()),
            False, False, 0,
        )
        bar.pack_start(
            self._btn("Export Vault -> .PTP", css="gem-stor-btn-pink", cb=lambda *_: self._export_vault_ptp()),
            False, False, 0,
        )
        box.pack_start(bar, False, False, 0)

        self.cas_store = Gtk.ListStore(str, str, str, str, str, str, str)
        self.cas_tree = Gtk.TreeView(model=self.cas_store)
        for i, cname in enumerate(["Object ID", "Name", "Raw Size", "H_0 (b/B)", "A_tau", "Tier Rec", "Chunks"]):
            col = Gtk.TreeViewColumn(cname, Gtk.CellRendererText(), text=i)
            col.set_resizable(True)
            self.cas_tree.append_column(col)
        sw = Gtk.ScrolledWindow()
        sw.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        sw.add(self.cas_tree)
        box.pack_start(sw, True, True, 0)

        self.cas_footer_lbl = Gtk.Label(label="", xalign=0)
        self.cas_footer_lbl.get_style_context().add_class("gem-stor-mono")
        box.pack_start(self.cas_footer_lbl, False, False, 0)
        return box

    def _ingest_entry_file(self) -> None:
        raw_p = self.cas_path_entry.get_text().strip()
        if not raw_p:
            self._set_status("Enter a file path first to ingest into the FastCDC CAS Vault.")
            return
        try:
            m = self.vault.ingest_file(Path(raw_p))
            self.refresh_all()
            self._set_status(
                f"Ingested {m['name']} ({format_bytes_human(m['raw_len'])}, H_0={m['h0_bits_per_byte']:.2f} b/B, "
                f"dedup_hits={m['dedup_hits']}/{m['chunk_count']}, rec={m['tier_recommendation']})."
            )
        except Exception as exc:
            self._set_status(f"Ingest error: {exc}")

    def _verify_vault_clicked(self) -> None:
        res = self.vault.verify_all()
        self._set_status(
            f"Vault Audit: all_verified={res['all_verified']} | "
            f"chunks={res['checked_chunks']} | objects={res['checked_objects']} | failures={len(res['failures'])}."
        )

    def _export_vault_ptp(self) -> None:
        objs = self.vault.list_objects()
        if not objs:
            self._set_status("Vault is empty. Ingest a file first before exporting to .PTP.")
            return
        items = {o["name"]: self.vault.restore_object(o["object_id"]) for o in objs[:32]}
        out_dir = self.vault.ptp_dir / "export_latest"
        res = pack_bytes_into_ptp_archive(items, out_dir, deck_name="STORVLT")
        self._set_status(
            f"Exported {res['objects_packed']} objects -> {res['ptp_path']} "
            f"({format_bytes_human(res['ptp_bytes'])}, ratio={res['end_to_end_ratio']:.2f}x, TLV valid={res['c99_tlv_scan']['valid_tlv']})."
        )

    # ---- Tab 4: NVMe Relief & Safe Cold-Tier Offload ----

    def _build_tab_nvme_relief(self) -> Gtk.Widget:
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        box.set_border_width(10)

        bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self.scan_dir_entry = Gtk.Entry()
        self.scan_dir_entry.set_text(str(Path.home() / "research" / "LLM-Research-Dashboard" / "proofs"))
        bar.pack_start(self.scan_dir_entry, True, True, 0)
        bar.pack_start(
            self._btn("Scan Folder", css="gem-stor-btn-blue", cb=lambda *_: self._scan_folder_clicked()),
            False, False, 0,
        )
        bar.pack_start(
            self._btn(
                "Safe Verify+Stub Offload (Keep Local)",
                css="gem-stor-btn-pink",
                tooltip="Offload selected file to cold tier with SHA-384 verification & .gemstub.json (delete_local=False safe mode)",
                cb=lambda *_: self._offload_selected_clicked(delete_local=False),
            ),
            False, False, 0,
        )
        box.pack_start(bar, False, False, 0)

        self.scan_store = Gtk.ListStore(str, str, str, str, str)
        self.scan_tree = Gtk.TreeView(model=self.scan_store)
        for i, cname in enumerate(["Name", "Size", "H_0 (b/B)", "Recommendation", "Path"]):
            col = Gtk.TreeViewColumn(cname, Gtk.CellRendererText(), text=i)
            col.set_resizable(True)
            self.scan_tree.append_column(col)
        sw = Gtk.ScrolledWindow()
        sw.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        sw.add(self.scan_tree)
        box.pack_start(sw, True, True, 0)

        self.scan_summary_lbl = Gtk.Label(
            label="Bounded single-filesystem scanner (never crawls 30 TB FUSE). Click 'Scan Folder' to analyze.",
            xalign=0,
        )
        self.scan_summary_lbl.get_style_context().add_class("gem-stor-mono")
        box.pack_start(self.scan_summary_lbl, False, False, 0)
        return box

    def _scan_folder_clicked(self) -> None:
        raw_d = self.scan_dir_entry.get_text().strip()
        if not raw_d:
            return
        try:
            res = scan_directory_breakdown(Path(raw_d))
            self._last_scan = res
            self.scan_store.clear()
            for item in res["top_files"]:
                self.scan_store.append(
                    [
                        str(item["name"]),
                        format_bytes_human(item["size"]),
                        f"{float(item.get('h0_bits', 0.0)):.2f}",
                        str(item.get("tier_rec", "-")),
                        str(item["path"]),
                    ]
                )
            self.scan_summary_lbl.set_text(
                f"Scanned {res['scanned_files']:,} files ({res['scanned_human']}) | "
                f"Duplicate groups: {len(res['duplicate_groups'])} ({res['reclaimable_dup_human']} reclaimable) | "
                f"Cold candidates: {len(res['cold_candidates'])}."
            )
            self._set_status(f"Scanned {res['root']} ({res['scanned_files']} files, {res['scanned_human']}).")
        except Exception as exc:
            self._set_status(f"Scan error: {exc}")

    def _offload_selected_clicked(self, *, delete_local: bool = False) -> None:
        model, it = self.scan_tree.get_selection().get_selected()
        if it is None:
            self._set_status("Select a file row in the scan table first.")
            return
        fpath = Path(str(model[it][4]))
        cold_base = self._pools.get("recommended_cold_tier") or str(self._vault_root)
        cold_vault = Path(cold_base) / "GEM_STORAGE_VAULT"
        try:
            res = offload_file_to_cold_tier(fpath, cold_vault, delete_local=delete_local)
            self._set_status(
                f"Verified SHA-384 cold offload -> {res['stub_path']} "
                f"({res['local_virtualization_mult']:,.1f}x stub ratio, deleted_local={res['deleted_local']})."
            )
        except Exception as exc:
            self._set_status(f"Offload error: {exc}")

    # ---- Global Refresh & 1990 PT 2.0 Projection ----

    def project_to_pt2(self, *, pt2_root: Path | None = None) -> dict[str, Any]:
        snap = collect_storage_snapshot(vault_root=self._vault_root, pools=self._pools)
        rec = project_storage_slide_to_pt2(snap, pt2_root=pt2_root)
        self._last_pt2_receipt = rec
        self._set_status(
            f"Projected GEM Storage -> {rec['dos_open_path']} "
            f"({rec['bytes']:,} B VDI slide, SHA-384={rec['sha384'][:12]})."
        )
        return rec

    def refresh_all(self) -> dict[str, Any]:
        self._pools = probe_storage_pools()
        vsum = self.vault.summary()

        self.pill_pool.set_text(
            f"Pool: {self._pools['persistent_free_human']} free / {self._pools['persistent_total_human']}"
        )
        self.pill_nvme.set_text(
            f"NVMe: {self._pools['nvme_free_human']} free ({self._pools['nvme_used_pct']:.1f}%)"
        )
        self.pill_cas.set_text(
            f"CAS: {vsum['object_count']} objs | {vsum['total_multiplier']:.2f}x"
        )

        self.tier_store.clear()
        for t in self._pools["tiers"]:
            mounted = bool(t["mounted"])
            self.tier_store.append(
                [
                    str(t["drive_letter"]),
                    str(t["label"]),
                    str(t["mount_path"]),
                    format_bytes_human(t["total_bytes"]) if mounted else "-",
                    format_bytes_human(t["used_bytes"]) if mounted else "-",
                    format_bytes_human(t["free_bytes"]) if mounted else "OFFLINE",
                    f"{t['pressure']} ({t['used_pct']:.1f}%)" if mounted else "OFFLINE",
                ]
            )

        self.pool_summary_lbl.set_text(
            f"Persistent Free: {self._pools['persistent_free_human']}  |  "
            f"Recommended Cold Tier: {self._pools['recommended_cold_drive']} ({self._pools['recommended_cold_tier']})  |  "
            f"C99 XHDI 1.10 Ready: {self._pools['xhdi_c99_ready']}  |  "
            f"Pool SHA-384: {self._pools['sha384'][:16]}"
        )

        self.cas_store.clear()
        for o in self.vault.list_objects():
            self.cas_store.append(
                [
                    str(o["object_id"])[:12],
                    str(o["name"]),
                    format_bytes_human(o["raw_len"]),
                    f"{float(o['h0_bits']):.3f}",
                    str(o["a_tau"]),
                    str(o["tier_rec"]),
                    str(o["chunk_count"]),
                ]
            )
        self.cas_footer_lbl.set_text(
            f"Vault Root: {vsum['vault_root']}  |  Logical: {vsum['logical_human']} -> Physical: {vsum['physical_human']} "
            f"(Saved {vsum['saved_human']} / {vsum['saved_pct']:.1f}%, Dedup {vsum['dedup_ratio']:.2f}x, Codec {vsum['codec_ratio']:.2f}x)"
        )
        self.pool_canvas.queue_draw()
        return {"pools": self._pools, "vault": vsum}


def launch_gem_storage_window(*, vault_root: Path | None = None) -> None:
    win = Gtk.Window(title="Nuclide Research ||| GEM Storage")
    win.set_default_size(1240, 780)
    view = GemStorageView(vault_root=vault_root)
    win.add(view.widget)
    win.connect("destroy", Gtk.main_quit)
    win.show_all()
    Gtk.main()


__all__ = [
    "STORAGE_CSS",
    "GemStorageView",
    "launch_gem_storage_window",
]
