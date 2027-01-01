"""Native Embedded GEM IBM Compartment (Granite AI, OMR Proofs, Ablation Multi-ISA, OS Spine & Heritage).

Embeds the unified IBM workspace directly inside GEM's Spatial Shell
(`CausticWindow.bp_stack` page `"ibm"`) with five coordinated views:
  1. Overview & Search   - KPI strip, 0-token unified search across all IBM holdings,
                           Lume/Zoe Executive Briefing, and SHA-384 receipt export.
  2. Granite & AI        - Live loopback Ollama IBM Granite fleet (`granite` &
                           `granitehybrid` Mamba-2 SSM), `/api/show` inspector,
                           NASA SMD/IBM science encoders, and `VENDOR_MONO_IBM` role.
  3. OMR Benchmarks      - 11 sealed OMR empirical studies (Entries 001-046) with
                           exact metrics, counterexamples, and 7 linked papers / PQC.
  4. Ablation & RE       - 7 pure-stdlib Ablation IBM packages (z/OS, IBM i TIMI,
                           AIX, POWER FW, OS/2, IBM 4690 FlexOS, Concurrent CP/M-86),
                           archival RE sessions (83-128), and mounted IBM-RE oracle.
  5. Probe & Spine Lab   - Live local IBM Granite inference with real-time Kloster
                           A_tau(p) & Phi_4 optics, grounded Zoe Q&A + Lume voice,
                           and interactive AS/400 TIMI / AIX HACMP / IBM 4690 controls.

Strict theme-neutral GTK3 CSS (zero `background-color`, zero forbidden dark hexes,
zero U+2014 em dashes) and full AT-SPI accessibility names (`gem-ibm:*`).
Constitutional Axiom:
  measurement != evidence != belief update != action
"""
from __future__ import annotations

import html as _html
import threading
from typing import Any, Callable

from .ccpm_kernel import constitutional_metadata
from .gem_ibm import (
    GDRIVE_IBM_CATEGORIES,
    IBM_CONTRACT,
    IBM_DOMAINS,
    IBM_QUICK_PROMPTS,
    IbmHubEngine,
    inspect_ollama_model_details,
)
from .lume_accessibility import DEFAULT_LUME_VOICE_ID, LumeAccessibilityEngine

GEM_IBM_APP_CONTRACT: str = "gem-ibm-app-compartment/v1.0"

# Strict theme-neutral GTK3 CSS (zero `background-color`, zero forbidden dark hexes)
IBM_APP_CSS: str = """
.gem-ibm-toolbar {
    padding: 5px 8px;
    border-bottom: 1px solid alpha(@theme_fg_color, 0.11);
}
.gem-ibm-subbar {
    padding: 5px 8px;
    border-bottom: 1px solid alpha(@theme_fg_color, 0.09);
}
.gem-ibm-pill {
    border-radius: 6px;
    padding: 3px 10px;
    border: 1px solid alpha(@theme_fg_color, 0.14);
    background: alpha(@theme_fg_color, 0.04);
    background-image: none;
    box-shadow: none;
    font-size: 12px;
}
.gem-ibm-pill:hover {
    border-color: alpha(#60A5FA, 0.62);
    background: alpha(#2563EB, 0.16);
}
.gem-ibm-pill-active {
    border-color: alpha(#60A5FA, 0.85);
    background: alpha(#2563EB, 0.24);
    font-weight: 700;
}
.gem-ibm-pill-pink {
    border-color: alpha(#EC4899, 0.78);
    background: alpha(#EC4899, 0.18);
    font-weight: 700;
}
.gem-ibm-hero {
    border-radius: 12px;
    padding: 13px 16px;
    border: 1px solid alpha(#3B82F6, 0.45);
    background: linear-gradient(135deg, alpha(#2563EB, 0.14), alpha(#EC4899, 0.09));
}
.gem-ibm-card {
    border-radius: 10px;
    padding: 11px 13px;
    border: 1px solid alpha(@theme_fg_color, 0.13);
    background: alpha(@theme_fg_color, 0.032);
}
.gem-ibm-card:hover {
    border-color: alpha(#60A5FA, 0.48);
    background: alpha(@theme_fg_color, 0.055);
}
.gem-ibm-kpi {
    border-radius: 10px;
    padding: 9px 12px;
    border: 1px solid alpha(@theme_fg_color, 0.13);
    background: alpha(@theme_fg_color, 0.036);
}
.gem-ibm-badge {
    font-size: 10px;
    font-weight: 700;
    padding: 2px 7px;
    border-radius: 999px;
    border: 1px solid alpha(@theme_fg_color, 0.20);
}
.gem-ibm-badge-blue {
    border-color: alpha(#60A5FA, 0.65);
    color: #60A5FA;
}
.gem-ibm-badge-pink {
    border-color: alpha(#EC4899, 0.65);
    color: #F472B6;
}
.gem-ibm-badge-ok {
    border-color: alpha(#34D399, 0.65);
    color: #34D399;
}
.gem-ibm-mono {
    font-family: monospace;
    font-size: 11.5px;
}
"""

_CSS_INSTALLED = False


def _ensure_ibm_css() -> None:
    global _CSS_INSTALLED
    if _CSS_INSTALLED:
        return
    try:
        import gi

        gi.require_version("Gtk", "3.0")
        gi.require_version("Gdk", "3.0")
        from gi.repository import Gdk, Gtk

        screen = Gdk.Screen.get_default()
        if screen is not None:
            provider = Gtk.CssProvider()
            provider.load_from_data(IBM_APP_CSS.encode("utf-8"))
            Gtk.StyleContext.add_provider_for_screen(
                screen,
                provider,
                Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION,
            )
            _CSS_INSTALLED = True
    except Exception:
        pass


def _set_a11y(widget: Any, name: str, description: str = "") -> None:
    try:
        atk = widget.get_accessible()
        if atk is not None:
            atk.set_name(name)
            if description:
                atk.set_description(description)
    except Exception:
        pass


def _clear_box(box: Any) -> None:
    for child in list(box.get_children()):
        box.remove(child)


def _esc(text: Any) -> str:
    return _html.escape(str(text or ""))


class GemIbmAppView:
    """Native GTK3 embedded compartment for everything we have on IBM."""

    def __init__(
        self,
        *,
        engine: IbmHubEngine | None = None,
        on_open_url: Callable[[str], None] | None = None,
        on_status: Callable[[str], None] | None = None,
    ) -> None:
        import gi

        gi.require_version("Gtk", "3.0")
        from gi.repository import GLib, Gtk, Pango

        self._Gtk = Gtk
        self._GLib = GLib
        self._Pango = Pango
        _ensure_ibm_css()

        self.engine = engine if engine is not None else IbmHubEngine()
        self._on_open_url = on_open_url
        self._on_status = on_status
        self._lume = LumeAccessibilityEngine()
        self._active_tab = "overview"
        self._search_domain = "all"
        self._gdrive_category = "all"
        self._gdrive_current_path = ""
        self._gdrive_selected_item: dict[str, Any] | None = None
        self._inventory: dict[str, Any] = self.engine.build_inventory(check_live_ollama=False)
        self._destroyed = False

        self.root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self.root.set_hexpand(True)
        self.root.set_vexpand(True)
        _set_a11y(self.root, "gem-ibm:root", "GEM IBM unified hub compartment")
        self.root.connect("destroy", self._on_destroy)

        # Top navigation bar
        self._tab_buttons: dict[str, Any] = {}
        self._build_toolbar()

        # Main tab stack
        self.stack = Gtk.Stack()
        self.stack.set_transition_type(Gtk.StackTransitionType.CROSSFADE)
        self.stack.set_transition_duration(120)
        self.stack.set_hexpand(True)
        self.stack.set_vexpand(True)
        self.root.pack_start(self.stack, True, True, 0)

        # Build all 6 views
        self._build_overview_tab()
        self._build_gdrive_tab()
        self._build_models_tab()
        self._build_benchmarks_tab()
        self._build_ablation_tab()
        self._build_lab_tab()

        # Footer status bar
        self._status_bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self._status_bar.get_style_context().add_class("gem-ibm-subbar")
        self._status_lbl = Gtk.Label(label="IBM Hub ready. Loading live local Ollama Granite fleet...")
        self._status_lbl.set_xalign(0.0)
        self._status_lbl.set_ellipsize(Pango.EllipsizeMode.END)
        self._status_bar.pack_start(self._status_lbl, True, True, 4)

        self._const_lbl = Gtk.Label(label="Advisory Only | Non-Clinical | 0-Exec Static RE | SHA-384")
        self._const_lbl.get_style_context().add_class("gem-ibm-mono")
        self._status_bar.pack_end(self._const_lbl, False, False, 4)
        self.root.pack_end(self._status_bar, False, False, 0)

        self._populate_all_views()
        self.root.show_all()
        self.switch_tab("overview")
        # Async live Ollama refresh so construction stays instantaneous (<30ms)
        self.refresh_inventory_async()

    @property
    def widget(self) -> Any:
        return self.root

    def refresh(self) -> None:
        self.refresh_inventory_async()

    def _on_destroy(self, *_args: Any) -> None:
        self._destroyed = True

    def _set_status(self, msg: str) -> None:
        clean = str(msg or "").replace("\u2014", " - ")
        if not self._destroyed:
            self._status_lbl.set_text(clean)
        if self._on_status is not None:
            try:
                self._on_status(clean)
            except Exception:
                pass

    def _build_toolbar(self) -> None:
        Gtk = self._Gtk
        bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        bar.get_style_context().add_class("gem-ibm-toolbar")

        brand = Gtk.Label()
        brand.set_markup("<b>IBM</b>  <span alpha='68%'>Nuclide Research Hub</span>")
        bar.pack_start(brand, False, False, 6)

        tabs = [
            ("overview", "Overview & Search"),
            ("gdrive", "Google Drive IBM"),
            ("models", "Granite & AI"),
            ("benchmarks", "OMR Benchmarks"),
            ("ablation", "Ablation & RE"),
            ("lab", "Probe & Spine Lab"),
        ]
        for tid, label in tabs:
            btn = Gtk.Button(label=label)
            btn.get_style_context().add_class("gem-ibm-pill")
            _set_a11y(btn, f"gem-ibm:tab-{tid}", f"Open IBM {label} view")
            btn.connect("clicked", lambda _b, t=tid: self.switch_tab(t))
            bar.pack_start(btn, False, False, 0)
            self._tab_buttons[tid] = btn

        spacer = Gtk.Box()
        bar.pack_start(spacer, True, True, 0)

        btn_brief = Gtk.Button(label="Briefing (Lume)")
        btn_brief.get_style_context().add_class("gem-ibm-pill")
        btn_brief.get_style_context().add_class("gem-ibm-pill-pink")
        _set_a11y(btn_brief, "gem-ibm:briefing-btn", "Speak IBM executive briefing with Lume")
        btn_brief.connect("clicked", lambda _b: self._speak_briefing())
        bar.pack_end(btn_brief, False, False, 0)

        btn_stop = Gtk.Button(label="Stop Voice")
        btn_stop.get_style_context().add_class("gem-ibm-pill")
        _set_a11y(btn_stop, "gem-ibm:stop-voice-btn", "Stop Lume voice immediately")
        btn_stop.connect("clicked", lambda _b: self._stop_voice())
        bar.pack_end(btn_stop, False, False, 0)

        btn_export = Gtk.Button(label="Export SHA-384")
        btn_export.get_style_context().add_class("gem-ibm-pill")
        _set_a11y(btn_export, "gem-ibm:export-btn", "Export SHA-384 verified IBM inventory receipt")
        btn_export.connect("clicked", lambda _b: self._export_receipt())
        bar.pack_end(btn_export, False, False, 0)

        btn_refresh = Gtk.Button(label="Refresh")
        btn_refresh.get_style_context().add_class("gem-ibm-pill")
        _set_a11y(btn_refresh, "gem-ibm:refresh-btn", "Refresh live IBM Ollama and disk inventory")
        btn_refresh.connect("clicked", lambda _b: self.refresh_inventory_async())
        bar.pack_end(btn_refresh, False, False, 0)

        self.root.pack_start(bar, False, False, 0)

    def switch_tab(self, tab_id: str) -> None:
        if tab_id not in self._tab_buttons:
            tab_id = "overview"
        self._active_tab = tab_id
        self.stack.set_visible_child_name(tab_id)
        for tid, btn in self._tab_buttons.items():
            ctx = btn.get_style_context()
            if tid == tab_id:
                ctx.add_class("gem-ibm-pill-active")
            else:
                ctx.remove_class("gem-ibm-pill-active")

    # ------------------------------------------------------------------
    # Tab 1: Overview & Unified Search
    # ------------------------------------------------------------------
    def _build_overview_tab(self) -> None:
        Gtk = self._Gtk
        scr = Gtk.ScrolledWindow()
        scr.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        outer.set_border_width(14)
        scr.add(outer)

        # Hero banner
        hero = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=5)
        hero.get_style_context().add_class("gem-ibm-hero")
        self._hero_title = Gtk.Label()
        self._hero_title.set_xalign(0.0)
        self._hero_title.set_markup(
            "<span size='x-large' weight='bold'>IBM Unified Research &amp; Systems Hub</span>"
        )
        self._hero_sub = Gtk.Label()
        self._hero_sub.set_xalign(0.0)
        self._hero_sub.set_line_wrap(True)
        self._hero_sub.set_markup(
            "Everything we have on IBM in one verified workspace: local <b>IBM Granite</b> dense &amp; Mamba-2 SSM models, "
            "<b>11 OMR benchmark studies</b>, <b>7 pure-stdlib Ablation multi-ISA packages</b> (z/OS, IBM i TIMI, AIX, POWER FW, OS/2, IBM 4690 FlexOS, IBM PC CP/M-86), "
            "archival static-RE sessions, clean-room <b>AS/400 TIMI &amp; AIX HACMP</b> kernel controls, and live local probing."
        )
        self._hero_council = Gtk.Label()
        self._hero_council.set_xalign(0.0)
        self._hero_council.set_ellipsize(self._Pango.EllipsizeMode.END)
        self._hero_council.get_style_context().add_class("gem-ibm-mono")
        hero.pack_start(self._hero_title, False, False, 0)
        hero.pack_start(self._hero_sub, False, False, 0)
        hero.pack_start(self._hero_council, False, False, 2)
        outer.pack_start(hero, False, False, 0)

        # 6 KPI cards grid (2 rows x 3 cols)
        self._kpi_grid = Gtk.Grid()
        self._kpi_grid.set_column_spacing(10)
        self._kpi_grid.set_row_spacing(10)
        self._kpi_grid.set_column_homogeneous(True)
        outer.pack_start(self._kpi_grid, False, False, 0)

        # Unified search bar
        sbox = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self._search_entry = Gtk.SearchEntry()
        self._search_entry.set_placeholder_text(
            "Search all IBM holdings (e.g., granite, z/OS, TIMI, AIX, OS/2, 4690, Mamba-2, ML-KEM, Session 128)..."
        )
        self._search_entry.set_hexpand(True)
        _set_a11y(self._search_entry, "gem-ibm:search-entry", "Search all IBM holdings")
        self._search_entry.connect("search-changed", lambda _e: self._run_overview_search())
        self._search_entry.connect("activate", lambda _e: self._run_overview_search())
        sbox.pack_start(self._search_entry, True, True, 0)

        btn_clear = Gtk.Button(label="Clear")
        btn_clear.get_style_context().add_class("gem-ibm-pill")
        btn_clear.connect("clicked", lambda _b: self._search_entry.set_text(""))
        sbox.pack_end(btn_clear, False, False, 0)
        outer.pack_start(sbox, False, False, 0)

        # Domain filter pills
        fbox = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self._domain_buttons: dict[str, Any] = {}
        for dom_id, dom_label in IBM_DOMAINS:
            b = Gtk.Button(label=dom_label)
            b.get_style_context().add_class("gem-ibm-pill")
            b.connect("clicked", lambda _b, d=dom_id: self._select_search_domain(d))
            fbox.pack_start(b, False, False, 0)
            self._domain_buttons[dom_id] = b
        self._search_count_lbl = Gtk.Label(label="")
        self._search_count_lbl.get_style_context().add_class("gem-ibm-mono")
        fbox.pack_end(self._search_count_lbl, False, False, 4)
        outer.pack_start(fbox, False, False, 0)

        # Results list
        self._search_results_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        outer.pack_start(self._search_results_box, False, False, 0)

        self.stack.add_named(scr, "overview")

    # ------------------------------------------------------------------
    # Tab 2: Live Google Drive IBM Vault Explorer & Indexer
    # ------------------------------------------------------------------
    def _build_gdrive_tab(self) -> None:
        Gtk = self._Gtk
        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        outer.set_border_width(12)

        # Header & live Drive action bar
        top_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        top_card.get_style_context().add_class("gem-ibm-card")

        hrow = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        hlbl = Gtk.Label()
        hlbl.set_xalign(0.0)
        hlbl.set_markup("<b>Google Drive IBM Vault (Live Authenticated rclone Explorer + 0-Token Index)</b>")
        hrow.pack_start(hlbl, True, True, 0)

        self._gdrive_discover_btn = Gtk.Button(label="Auto-Discover IBM")
        self._gdrive_discover_btn.get_style_context().add_class("gem-ibm-pill")
        _set_a11y(self._gdrive_discover_btn, "gem-ibm:gdrive-discover", "Auto-discover IBM folders in Google Drive")
        self._gdrive_discover_btn.connect("clicked", lambda _b: self._gdrive_discover_async())
        hrow.pack_end(self._gdrive_discover_btn, False, False, 0)

        self._gdrive_sync_btn = Gtk.Button(label="Sync / Re-Index Drive")
        self._gdrive_sync_btn.get_style_context().add_class("gem-ibm-pill")
        self._gdrive_sync_btn.get_style_context().add_class("gem-ibm-pill-active")
        _set_a11y(self._gdrive_sync_btn, "gem-ibm:gdrive-sync", "Sync Google Drive IBM folders into local 0-token index")
        self._gdrive_sync_btn.connect("clicked", lambda _b: self._gdrive_sync_async())
        hrow.pack_end(self._gdrive_sync_btn, False, False, 0)
        top_card.pack_start(hrow, False, False, 0)

        self._gdrive_status_lbl = Gtk.Label(label="Checking local rclone Google Drive remote...")
        self._gdrive_status_lbl.set_xalign(0.0)
        self._gdrive_status_lbl.set_ellipsize(self._Pango.EllipsizeMode.END)
        self._gdrive_status_lbl.get_style_context().add_class("gem-ibm-mono")
        top_card.pack_start(self._gdrive_status_lbl, False, False, 0)

        # Collection quick-jump pills (populated dynamically from discovered Drive IBM roots)
        self._gdrive_roots_flow = Gtk.FlowBox()
        self._gdrive_roots_flow.set_selection_mode(Gtk.SelectionMode.NONE)
        self._gdrive_roots_flow.set_column_spacing(6)
        self._gdrive_roots_flow.set_row_spacing(6)
        top_card.pack_start(self._gdrive_roots_flow, False, False, 2)

        # Breadcrumb + Pin Custom Path + Instant Search row
        brow = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        btn_up = Gtk.Button(label="Up")
        btn_up.get_style_context().add_class("gem-ibm-pill")
        btn_up.connect("clicked", lambda _b: self._gdrive_go_up())
        brow.pack_start(btn_up, False, False, 0)

        self._gdrive_path_entry = Gtk.Entry()
        self._gdrive_path_entry.set_placeholder_text("Google Drive path (leave empty for indexed IBM search, or enter path & click Browse)")
        self._gdrive_path_entry.set_hexpand(True)
        _set_a11y(self._gdrive_path_entry, "gem-ibm:gdrive-path", "Google Drive path")
        self._gdrive_path_entry.connect("activate", lambda _e: self._gdrive_browse_async(self._gdrive_path_entry.get_text()))
        brow.pack_start(self._gdrive_path_entry, True, True, 0)

        btn_go = Gtk.Button(label="Browse Live")
        btn_go.get_style_context().add_class("gem-ibm-pill")
        btn_go.connect("clicked", lambda _b: self._gdrive_browse_async(self._gdrive_path_entry.get_text()))
        brow.pack_start(btn_go, False, False, 0)

        btn_pin = Gtk.Button(label="Pin Folder")
        btn_pin.get_style_context().add_class("gem-ibm-pill")
        btn_pin.connect("clicked", lambda _b: self._gdrive_pin_current())
        brow.pack_end(btn_pin, False, False, 0)
        top_card.pack_start(brow, False, False, 0)

        # Instant 0-token index search + category filter row
        srow = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self._gdrive_search_entry = Gtk.SearchEntry()
        self._gdrive_search_entry.set_placeholder_text(
            "Instant search across indexed Google Drive IBM files (zseries, iseries, pseries, mqseries, lotus, db2, urbancode, pdf, rpm)..."
        )
        self._gdrive_search_entry.set_hexpand(True)
        _set_a11y(self._gdrive_search_entry, "gem-ibm:gdrive-search", "Search indexed Google Drive IBM items")
        self._gdrive_search_entry.connect("search-changed", lambda _e: self._render_gdrive_index_results())
        self._gdrive_search_entry.connect("activate", lambda _e: self._render_gdrive_index_results())
        srow.pack_start(self._gdrive_search_entry, True, True, 0)

        self._gdrive_cat_combo = Gtk.ComboBoxText()
        for cid, clbl in GDRIVE_IBM_CATEGORIES:
            self._gdrive_cat_combo.append(cid, clbl)
        self._gdrive_cat_combo.set_active_id("all")
        self._gdrive_cat_combo.connect("changed", lambda _c: self._on_gdrive_cat_changed())
        srow.pack_end(self._gdrive_cat_combo, False, False, 0)
        top_card.pack_start(srow, False, False, 0)

        outer.pack_start(top_card, False, False, 0)

        # Main split pane: Left = Indexed/Live Drive Browser list, Right = Safe Preview & Stage Inspector
        paned = Gtk.Paned(orientation=Gtk.Orientation.HORIZONTAL)
        paned.set_wide_handle(True)

        left_scr = Gtk.ScrolledWindow()
        left_scr.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self._gdrive_list_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        left_scr.add(self._gdrive_list_box)
        paned.pack1(left_scr, True, False)

        right = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        right.set_border_width(6)
        rhdr = Gtk.Label()
        rhdr.set_xalign(0.0)
        rhdr.set_markup("<b>Drive Item Inspector (Read-Only Preview &amp; SHA-384 Staging)</b>")
        right.pack_start(rhdr, False, False, 0)

        rbtns = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        btn_prev = Gtk.Button(label="Preview Text (64 KiB)")
        btn_prev.get_style_context().add_class("gem-ibm-pill")
        btn_prev.connect("clicked", lambda _b: self._gdrive_preview_selected())
        rbtns.pack_start(btn_prev, False, False, 0)

        btn_stage = Gtk.Button(label="Stage Locally (SHA-384)")
        btn_stage.get_style_context().add_class("gem-ibm-pill")
        btn_stage.connect("clicked", lambda _b: self._gdrive_stage_selected())
        rbtns.pack_start(btn_stage, False, False, 0)

        btn_speak_gd = Gtk.Button(label="Read via Lume")
        btn_speak_gd.get_style_context().add_class("gem-ibm-pill")
        btn_speak_gd.connect("clicked", lambda _b: self._speak_buffer(self._gdrive_inspector_buf))
        rbtns.pack_end(btn_speak_gd, False, False, 0)
        right.pack_start(rbtns, False, False, 0)

        iscr = Gtk.ScrolledWindow()
        iscr.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        self._gdrive_inspector_view = Gtk.TextView()
        self._gdrive_inspector_view.set_editable(False)
        self._gdrive_inspector_view.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
        self._gdrive_inspector_view.get_style_context().add_class("gem-ibm-mono")
        self._gdrive_inspector_buf = self._gdrive_inspector_view.get_buffer()
        self._gdrive_inspector_buf.set_text(
            "Select any Google Drive IBM folder or file on the left.\n"
            "- Click 'Open' on a folder to browse live inside Google Drive (rclone lsjson).\n"
            "- Click 'Preview Text (64 KiB)' on text/markdown/XML/JSON/README files to inspect safely.\n"
            "- Click 'Stage Locally (SHA-384)' to copy a file read-only into ~/.local/share/gem-ibm-hub/staging/ "
            "for zero-execution static analysis."
        )
        iscr.add(self._gdrive_inspector_view)
        right.pack_start(iscr, True, True, 0)

        paned.pack2(right, True, False)
        paned.set_position(640)
        outer.pack_start(paned, True, True, 0)

        self.stack.add_named(outer, "gdrive")

    def _on_gdrive_cat_changed(self) -> None:
        self._gdrive_category = self._gdrive_cat_combo.get_active_id() or "all"
        self._render_gdrive_index_results()

    def _gdrive_go_up(self) -> None:
        cur = self._gdrive_current_path.strip("/")
        if not cur:
            self._render_gdrive_index_results()
            return
        parent = cur.rsplit("/", 1)[0] if "/" in cur else ""
        self._gdrive_path_entry.set_text(parent)
        if parent:
            self._gdrive_browse_async(parent)
        else:
            self._gdrive_current_path = ""
            self._render_gdrive_index_results()

    def _gdrive_pin_current(self) -> None:
        path = self._gdrive_path_entry.get_text().strip()
        if not path:
            self._set_status("Enter a Google Drive folder path before clicking Pin Folder.")
            return
        res = self.engine.gdrive.add_root(path)
        if res.get("ok"):
            self._set_status(f"Pinned Google Drive IBM root: {path} ({res['count']} roots)")
            self._populate_gdrive_roots()
        else:
            self._set_status(str(res.get("error") or "Could not pin folder."))

    def _gdrive_discover_async(self) -> None:
        self._gdrive_discover_btn.set_sensitive(False)
        self._set_status("Auto-discovering IBM folders across your authenticated Google Drive...")

        def _worker() -> None:
            res = self.engine.gdrive.discover_ibm_roots()

            def _apply() -> bool:
                if self._destroyed:
                    return False
                self._gdrive_discover_btn.set_sensitive(True)
                if res.get("ok"):
                    self._set_status(
                        f"Discovered {res.get('discovered_count', 0)} IBM folders in Google Drive ({len(res.get('roots') or [])} total pinned)."
                    )
                    self._populate_gdrive_roots()
                else:
                    self._set_status(f"Drive discovery error: {res.get('error', '')}")
                return False

            self._GLib.idle_add(_apply)

        threading.Thread(target=_worker, daemon=True).start()

    def _gdrive_sync_async(self) -> None:
        self._gdrive_sync_btn.set_sensitive(False)
        self._set_status("Syncing Google Drive IBM collections into local 0-token index...")

        def _worker() -> None:
            res = self.engine.gdrive.sync_index(max_depth=2)

            def _apply() -> bool:
                if self._destroyed:
                    return False
                self._gdrive_sync_btn.set_sensitive(True)
                if res.get("ok"):
                    self._inventory = self.engine.build_inventory(check_live_ollama=False)
                    self._populate_all_views()
                    self._set_status(
                        f"Synced {res['total_items']} Google Drive IBM items ({res['total_human']}) across {res['roots_indexed']} roots."
                    )
                else:
                    self._set_status(f"Drive sync error: {res.get('error', '')}")
                return False

            self._GLib.idle_add(_apply)

        threading.Thread(target=_worker, daemon=True).start()

    def _gdrive_browse_async(self, remote_path: str) -> None:
        clean = str(remote_path or "").strip().strip("/")
        self._gdrive_current_path = clean
        self._gdrive_path_entry.set_text(clean)
        self._set_status(f"Browsing live Google Drive: {self.engine.gdrive.remote}:{clean or '/'} ...")

        def _worker() -> None:
            res = self.engine.gdrive.list_dir(clean, max_depth=1, timeout=30.0)

            def _apply() -> bool:
                if self._destroyed:
                    return False
                if not res.get("ok"):
                    self._set_status(f"Drive browse failed: {res.get('error', '')}")
                    return False
                self._render_gdrive_items(
                    res.get("items") or [],
                    header_note=(
                        f"LIVE FOLDER: {res['remote']}{res['path'] or '/'} "
                        f"({res['dir_count']} dirs, {res['file_count']} files, {res['total_human']})"
                    ),
                )
                self._set_status(f"Loaded {len(res.get('items') or [])} live items from {res['remote']}{res['path'] or '/'}")
                return False

            self._GLib.idle_add(_apply)

        threading.Thread(target=_worker, daemon=True).start()

    def _select_gdrive_item(self, item: dict[str, Any]) -> None:
        self._gdrive_selected_item = item
        lines = [
            f"Name:       {item.get('name', '')}",
            f"Remote:     {self.engine.gdrive.remote}:{item.get('path', '')}",
            f"Type:       {'Directory' if item.get('is_dir') else 'File'} ({item.get('mime_type', '')})",
            f"Size:       {item.get('size_human', '')} ({item.get('size_bytes', 0)} bytes)",
            f"Category:   {item.get('category', 'general')}",
            f"Modified:   {item.get('mod_time', '')}",
        ]
        if item.get("root_label"):
            lines.append(f"Collection: {item.get('root_label')}")
        self._gdrive_inspector_buf.set_text("\n".join(lines))

    def _gdrive_preview_selected(self) -> None:
        item = self._gdrive_selected_item
        if not item or item.get("is_dir"):
            self._set_status("Select a Google Drive file (not a directory) to preview.")
            return
        rpath = str(item.get("path") or "")
        self._gdrive_inspector_buf.set_text(f"Loading safe read-only preview for {rpath}...")
        self._set_status(f"Previewing {rpath}...")

        def _worker() -> None:
            res = self.engine.gdrive.preview_text_file(rpath)

            def _apply() -> bool:
                if self._destroyed:
                    return False
                if res.get("ok"):
                    hdr = (
                        f"=== {rpath} ({res['bytes_read']} B, SHA-384 {res['sha384'][:16]}..."
                        f"{', TRUNCATED' if res.get('truncated') else ''}) ===\n\n"
                    )
                    self._gdrive_inspector_buf.set_text(hdr + str(res.get("text") or ""))
                    self._set_status(f"Previewed {rpath}")
                else:
                    self._gdrive_inspector_buf.set_text(str(res.get("error") or "Preview unavailable."))
                    self._set_status(str(res.get("error") or "Preview unavailable."))
                return False

            self._GLib.idle_add(_apply)

        threading.Thread(target=_worker, daemon=True).start()

    def _gdrive_stage_selected(self) -> None:
        item = self._gdrive_selected_item
        if not item or item.get("is_dir"):
            self._set_status("Select a Google Drive file to stage locally.")
            return
        rpath = str(item.get("path") or "")
        self._gdrive_inspector_buf.set_text(f"Staging {rpath} read-only into local staging directory...")
        self._set_status(f"Staging {rpath}...")

        def _worker() -> None:
            res = self.engine.gdrive.stage_file(rpath)

            def _apply() -> bool:
                if self._destroyed:
                    return False
                if res.get("ok"):
                    self._gdrive_inspector_buf.set_text(
                        f"STAGED READ-ONLY (binaries_executed=0)\n"
                        f"Remote: {res['remote_path']}\n"
                        f"Local:  {res['local_path']}\n"
                        f"Size:   {res['size_human']} ({res['size_bytes']} B)\n"
                        f"SHA-384: {res['sha384']}"
                    )
                    self._set_status(f"Staged {res['local_path']} ({res['size_human']})")
                else:
                    self._gdrive_inspector_buf.set_text(f"Stage failed: {res.get('error', '')}")
                    self._set_status(f"Stage failed: {res.get('error', '')}")
                return False

            self._GLib.idle_add(_apply)

        threading.Thread(target=_worker, daemon=True).start()

    def _populate_gdrive_roots(self) -> None:
        Gtk = self._Gtk
        for child in list(self._gdrive_roots_flow.get_children()):
            self._gdrive_roots_flow.remove(child)
        roots = self.engine.gdrive.load_roots()
        all_btn = Gtk.Button(label="All Indexed")
        all_btn.get_style_context().add_class("gem-ibm-pill")
        all_btn.connect("clicked", lambda _b: self._reset_gdrive_to_index())
        self._gdrive_roots_flow.add(all_btn)
        for r in roots[:18]:
            lbl = str(r.get("label") or r.get("path", "").rsplit("/", 1)[-1])[:28]
            rb = Gtk.Button(label=lbl)
            rb.get_style_context().add_class("gem-ibm-pill")
            rb.set_tooltip_text(str(r.get("path") or ""))
            rb.connect("clicked", lambda _b, p=r["path"]: self._gdrive_browse_async(p))
            self._gdrive_roots_flow.add(rb)
        self._gdrive_roots_flow.show_all()

    def _reset_gdrive_to_index(self) -> None:
        self._gdrive_current_path = ""
        self._gdrive_path_entry.set_text("")
        self._render_gdrive_index_results()

    def _render_gdrive_index_results(self) -> None:
        q = self._gdrive_search_entry.get_text().strip()
        res = self.engine.gdrive.search_index(q, category=self._gdrive_category, limit=120)
        items = res.get("results") or []
        if not res.get("synced") and not items:
            self._render_gdrive_items(
                [],
                header_note="Google Drive IBM index not synced yet. Click 'Auto-Discover IBM' then 'Sync / Re-Index Drive'.",
            )
            return
        self._render_gdrive_items(
            items,
            header_note=f"INDEXED GOOGLE DRIVE IBM: showing {len(items)} / {res['total_matches']} matches (of {res['total_indexed']} cached, 0 cloud tokens)",
        )

    def _render_gdrive_items(self, items: list[dict[str, Any]], *, header_note: str) -> None:
        Gtk = self._Gtk
        _clear_box(self._gdrive_list_box)
        note = Gtk.Label()
        note.set_xalign(0.0)
        note.set_ellipsize(self._Pango.EllipsizeMode.END)
        note.get_style_context().add_class("gem-ibm-mono")
        note.set_text(header_note)
        self._gdrive_list_box.pack_start(note, False, False, 2)

        for it in items[:120]:
            card = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            card.get_style_context().add_class("gem-ibm-card")

            col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
            t = Gtk.Label()
            t.set_xalign(0.0)
            t.set_ellipsize(self._Pango.EllipsizeMode.END)
            prefix = "[DIR]" if it.get("is_dir") else "[FILE]"
            t.set_markup(f"<b>{prefix} {_esc(it.get('name', ''))}</b>")
            col.pack_start(t, False, False, 0)

            sub = Gtk.Label()
            sub.set_xalign(0.0)
            sub.set_ellipsize(self._Pango.EllipsizeMode.END)
            sub.set_markup(
                f"<span size='small' alpha='72%'>{_esc(it.get('path', ''))} | "
                f"{_esc(it.get('size_human', ''))} | {_esc(it.get('category', 'general'))}</span>"
            )
            col.pack_start(sub, False, False, 0)
            card.pack_start(col, True, True, 0)

            if it.get("is_dir"):
                b_open = Gtk.Button(label="Open")
                b_open.get_style_context().add_class("gem-ibm-pill")
                b_open.connect("clicked", lambda _b, p=it["path"], item=it: (self._select_gdrive_item(item), self._gdrive_browse_async(p)))
                card.pack_end(b_open, False, False, 0)
            else:
                b_insp = Gtk.Button(label="Inspect")
                b_insp.get_style_context().add_class("gem-ibm-pill")
                b_insp.connect("clicked", lambda _b, item=it: self._select_gdrive_item(item))
                card.pack_end(b_insp, False, False, 0)

            self._gdrive_list_box.pack_start(card, False, False, 0)
        self._gdrive_list_box.show_all()

    def _select_search_domain(self, domain_id: str) -> None:
        self._search_domain = domain_id
        for did, btn in self._domain_buttons.items():
            ctx = btn.get_style_context()
            if did == domain_id:
                ctx.add_class("gem-ibm-pill-active")
            else:
                ctx.remove_class("gem-ibm-pill-active")
        self._run_overview_search()

    def _run_overview_search(self) -> None:
        Gtk = self._Gtk
        q = self._search_entry.get_text().strip()
        res = self.engine.search(
            q,
            domain=self._search_domain,
            limit=60,
            check_live_ollama=False,
            inventory=self._inventory,
        )
        items = res.get("results") or []
        self._search_count_lbl.set_text(
            f"{len(items)} / {res.get('total_matches', 0)} matches (0 cloud tokens)"
        )
        _clear_box(self._search_results_box)
        if not items:
            empty = Gtk.Label(label="No IBM holdings matched that filter. Try clearing the search box.")
            empty.set_xalign(0.0)
            self._search_results_box.pack_start(empty, False, False, 8)
            self._search_results_box.show_all()
            return

        for row in items:
            card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
            card.get_style_context().add_class("gem-ibm-card")

            top = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            title_lbl = Gtk.Label()
            title_lbl.set_xalign(0.0)
            title_lbl.set_line_wrap(True)
            title_lbl.set_markup(f"<b>{_esc(row['title'])}</b>")
            top.pack_start(title_lbl, True, True, 0)

            badge = Gtk.Label(label=str(row.get("badge") or row["domain"]).upper())
            badge.get_style_context().add_class("gem-ibm-badge")
            b_cls = "gem-ibm-badge-ok" if "LIVE" in badge.get_text() or "ON DISK" in badge.get_text() else (
                "gem-ibm-badge-pink" if row["domain"] in ("benchmarks", "papers") else "gem-ibm-badge-blue"
            )
            badge.get_style_context().add_class(b_cls)
            top.pack_end(badge, False, False, 0)
            card.pack_start(top, False, False, 0)

            sub = Gtk.Label()
            sub.set_xalign(0.0)
            sub.set_line_wrap(True)
            sub.set_markup(f"<span alpha='78%' size='small'>{_esc(row['subtitle'])}</span>")
            card.pack_start(sub, False, False, 0)

            det = Gtk.Label(label=str(row["detail"]))
            det.set_xalign(0.0)
            det.set_line_wrap(True)
            card.pack_start(det, False, False, 0)

            self._search_results_box.pack_start(card, False, False, 0)
        self._search_results_box.show_all()

    # ------------------------------------------------------------------
    # Tab 2: IBM Granite & Scientific Models
    # ------------------------------------------------------------------
    def _build_models_tab(self) -> None:
        Gtk = self._Gtk
        paned = Gtk.Paned(orientation=Gtk.Orientation.HORIZONTAL)
        paned.set_wide_handle(True)

        left_scr = Gtk.ScrolledWindow()
        left_scr.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self._models_list_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self._models_list_box.set_border_width(12)
        left_scr.add(self._models_list_box)
        paned.pack1(left_scr, True, False)

        right = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        right.set_border_width(12)
        hdr = Gtk.Label()
        hdr.set_xalign(0.0)
        hdr.set_markup("<b>IBM Model Inspector &amp; Zoe Consensus Role</b>")
        right.pack_start(hdr, False, False, 0)

        det_scr = Gtk.ScrolledWindow()
        det_scr.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        self._model_detail_view = Gtk.TextView()
        self._model_detail_view.set_editable(False)
        self._model_detail_view.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
        self._model_detail_view.get_style_context().add_class("gem-ibm-mono")
        self._model_detail_buf = self._model_detail_view.get_buffer()
        self._model_detail_buf.set_text(
            "Select any IBM Granite model on the left to inspect its local Ollama metadata (/api/show), "
            "OMR benchmark entries, or launch it directly in the Live Probe tab.\n\n"
            "Multi-Vendor Consensus Seat (VENDOR_MONO_IBM, gamma_ID = 0):\n"
            "- gem_n_public_gauntlet.py & gem_n_cycle15_adversarial.py pair IBM Granite 4 (3B) as Vendor 3 "
            "alongside Google Gemma, Alibaba Qwen, Microsoft Phi-4, and Mistral.\n"
            "- GEM Engineering Hiring Suite selected IBM Granite 3.3 2B (gem-eng-sec-1:latest, 76.25 Round-1 score) "
            "for Security Engineering and Granite 4.0 H-Micro (gem-pm-2:latest) for Product Management."
        )
        det_scr.add(self._model_detail_view)
        right.pack_start(det_scr, True, True, 0)

        paned.pack2(right, True, False)
        paned.set_position(620)
        self.stack.add_named(paned, "models")

    def _inspect_model_async(self, model_spec: dict[str, Any]) -> None:
        mid = str(model_spec["id"])
        self._set_status(f"Inspecting IBM model metadata for {mid}...")
        base_lines = [
            f"Model ID:       {mid}",
            f"Display Name:   {model_spec['display_name']}",
            f"Vendor:         {model_spec['vendor']}",
            f"Architecture:   {model_spec['architecture']}",
            f"Parameters:     {model_spec.get('live_params') or model_spec['params']}",
            f"Quantization:   {model_spec.get('live_quant') or model_spec['quant']}",
            f"Installed Live: {model_spec.get('installed_live')}",
            f"OMR Entries:    {', '.join(model_spec.get('omr_entries') or []) or 'None'}",
            "",
            f"Role: {model_spec['role']}",
        ]
        self._model_detail_buf.set_text("\n".join(base_lines) + "\n\nQuerying loopback Ollama /api/show...")

        if not model_spec.get("local_ollama"):
            self._model_detail_buf.set_text(
                "\n".join(base_lines) + "\n\n[Hugging Face scientific encoder - not an Ollama GGUF checkpoint]"
            )
            return

        def _worker() -> None:
            info = inspect_ollama_model_details(mid, self.engine.ollama_base_url)
            if info.get("ok"):
                extra = [
                    "",
                    "=== Live Loopback Ollama /api/show ===",
                    f"Architecture:   {info['architecture']}",
                    f"Context Length: {info['context_length']}",
                    f"License:        {info['license_preview']}",
                ]
                if info.get("parameters"):
                    extra.append(f"Parameters:\n{info['parameters']}")
                if info.get("system_preview"):
                    extra.append(f"System Prompt Preview:\n{info['system_preview']}")
                txt = "\n".join(base_lines + extra)
            else:
                txt = "\n".join(base_lines) + f"\n\n[Ollama /api/show unavailable: {info.get('error', '')}]"

            def _apply() -> bool:
                if not self._destroyed:
                    self._model_detail_buf.set_text(txt)
                    self._set_status(f"Inspected {mid}")
                return False

            self._GLib.idle_add(_apply)

        threading.Thread(target=_worker, daemon=True).start()

    def _send_model_to_probe(self, model_id: str) -> None:
        self._select_probe_model(model_id)
        self.switch_tab("lab")
        self._set_status(f"Selected {model_id} in Live Granite Probe")

    # ------------------------------------------------------------------
    # Tab 3: OMR Benchmarks & Research Papers
    # ------------------------------------------------------------------
    def _build_benchmarks_tab(self) -> None:
        Gtk = self._Gtk
        scr = Gtk.ScrolledWindow()
        scr.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        box.set_border_width(14)
        scr.add(box)

        hdr = Gtk.Label()
        hdr.set_xalign(0.0)
        hdr.set_markup(
            "<span size='large' weight='bold'>Operational Metacognition Research (OMR): IBM Granite &amp; NASA-IBM Ledger</span>"
        )
        box.pack_start(hdr, False, False, 0)

        self._benchmarks_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        box.pack_start(self._benchmarks_box, False, False, 0)

        phdr = Gtk.Label()
        phdr.set_xalign(0.0)
        phdr.set_markup(
            "<span size='large' weight='bold'>Nuclide Papers &amp; IBM Research Post-Quantum Cryptography (ML-KEM / ML-DSA)</span>"
        )
        box.pack_start(phdr, False, False, 4)

        self._papers_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        box.pack_start(self._papers_box, False, False, 0)

        self.stack.add_named(scr, "benchmarks")

    # ------------------------------------------------------------------
    # Tab 4: Ablation Multi-ISA & Archival RE Sessions
    # ------------------------------------------------------------------
    def _build_ablation_tab(self) -> None:
        Gtk = self._Gtk
        scr = Gtk.ScrolledWindow()
        scr.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        box.set_border_width(14)
        scr.add(box)

        hdr = Gtk.Label()
        hdr.set_xalign(0.0)
        hdr.set_markup(
            "<span size='large' weight='bold'>Ablation Pure-Stdlib IBM Multi-ISA Static Analysis Stack</span>"
        )
        box.pack_start(hdr, False, False, 0)

        self._ablation_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        box.pack_start(self._ablation_box, False, False, 0)

        # Mounted IBM-RE Archive Oracle
        oracle_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        oracle_card.get_style_context().add_class("gem-ibm-card")
        ohdr = Gtk.Label()
        ohdr.set_xalign(0.0)
        ohdr.set_markup("<b>Mounted IBM-RE Primary Research Archive Oracle (0-Token Read-Only)</b>")
        oracle_card.pack_start(ohdr, False, False, 0)

        self._archive_status_lbl = Gtk.Label(label="")
        self._archive_status_lbl.set_xalign(0.0)
        self._archive_status_lbl.set_line_wrap(True)
        self._archive_status_lbl.get_style_context().add_class("gem-ibm-mono")
        oracle_card.pack_start(self._archive_status_lbl, False, False, 0)

        qrow = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self._archive_entry = Gtk.Entry()
        self._archive_entry.set_placeholder_text("Query mounted IBM-RE STATUS.md & targets/*.md (e.g., TIMI, WPAR, HACMP)...")
        self._archive_entry.set_hexpand(True)
        qrow.pack_start(self._archive_entry, True, True, 0)
        btn_q = Gtk.Button(label="Search IBM-RE Mount")
        btn_q.get_style_context().add_class("gem-ibm-pill")
        btn_q.connect("clicked", lambda _b: self._query_mounted_archive())
        qrow.pack_end(btn_q, False, False, 0)
        oracle_card.pack_start(qrow, False, False, 0)

        self._archive_result_lbl = Gtk.Label(label="")
        self._archive_result_lbl.set_xalign(0.0)
        self._archive_result_lbl.set_line_wrap(True)
        self._archive_result_lbl.get_style_context().add_class("gem-ibm-mono")
        oracle_card.pack_start(self._archive_result_lbl, False, False, 0)
        box.pack_start(oracle_card, False, False, 0)

        shdr = Gtk.Label()
        shdr.set_xalign(0.0)
        shdr.set_markup(
            "<span size='large' weight='bold'>Archival IBM-RE Verification Sessions (Sessions 83-128, 0 Binaries Executed)</span>"
        )
        box.pack_start(shdr, False, False, 4)

        self._sessions_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        box.pack_start(self._sessions_box, False, False, 0)

        self.stack.add_named(scr, "ablation")

    def _query_mounted_archive(self) -> None:
        from .ai_os_spine import query_ibm_re_corpus

        q = self._archive_entry.get_text().strip()
        res = query_ibm_re_corpus(q, limit=6, research_dir=self.engine.ibm_re_research_dir)
        if not res.get("ok"):
            self._archive_result_lbl.set_text(str(res.get("error") or "IBM-RE archive not mounted."))
            return
        hits = res.get("hits") or []
        if not hits:
            self._archive_result_lbl.set_text(f"0 hits for '{q}' in mounted IBM-RE corpus.")
            return
        lines = [f"{h['document']}:{h['line']} -> {h['snippet']}" for h in hits]
        self._archive_result_lbl.set_text("\n".join(lines))

    # ------------------------------------------------------------------
    # Tab 5: Live Granite Probe, Zoe Q&A & IBM OS Spine Sandbox
    # ------------------------------------------------------------------
    def _build_lab_tab(self) -> None:
        Gtk = self._Gtk
        paned = Gtk.Paned(orientation=Gtk.Orientation.HORIZONTAL)
        paned.set_wide_handle(True)

        # Left pane: Live Local IBM Granite Probe + Distributional Optics
        left = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        left.set_border_width(12)

        lhdr = Gtk.Label()
        lhdr.set_xalign(0.0)
        lhdr.set_markup("<b>Live Local IBM Granite Probe &amp; Distributional Optics (A_tau / Phi_4)</b>")
        left.pack_start(lhdr, False, False, 0)

        mrow = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        mrow.pack_start(Gtk.Label(label="Model:"), False, False, 0)
        self._probe_model_combo = Gtk.ComboBoxText()
        self._probe_model_combo.set_hexpand(True)
        _set_a11y(self._probe_model_combo, "gem-ibm:probe-model", "Select local IBM Granite model")
        mrow.pack_start(self._probe_model_combo, True, True, 0)

        self._probe_run_btn = Gtk.Button(label="Run Granite Probe")
        self._probe_run_btn.get_style_context().add_class("gem-ibm-pill")
        self._probe_run_btn.get_style_context().add_class("gem-ibm-pill-active")
        _set_a11y(self._probe_run_btn, "gem-ibm:probe-run", "Run live local IBM Granite prompt with optics")
        self._probe_run_btn.connect("clicked", lambda _b: self._run_granite_probe_async())
        mrow.pack_end(self._probe_run_btn, False, False, 0)
        left.pack_start(mrow, False, False, 0)

        # Curated IBM quick-prompt buttons
        qflow = Gtk.FlowBox()
        qflow.set_selection_mode(Gtk.SelectionMode.NONE)
        qflow.set_max_children_per_line(3)
        qflow.set_column_spacing(6)
        qflow.set_row_spacing(6)
        for label, prompt_txt in IBM_QUICK_PROMPTS:
            qb = Gtk.Button(label=label)
            qb.get_style_context().add_class("gem-ibm-pill")
            qb.connect("clicked", lambda _b, p=prompt_txt: self._set_probe_prompt(p))
            qflow.add(qb)
        left.pack_start(qflow, False, False, 0)

        # Prompt input
        p_scr = Gtk.ScrolledWindow()
        p_scr.set_min_content_height(74)
        self._probe_prompt_view = Gtk.TextView()
        self._probe_prompt_view.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
        self._probe_prompt_buf = self._probe_prompt_view.get_buffer()
        self._probe_prompt_buf.set_text(IBM_QUICK_PROMPTS[0][1])
        p_scr.add(self._probe_prompt_view)
        left.pack_start(p_scr, False, False, 0)

        # Optics summary strip
        self._optics_lbl = Gtk.Label(
            label="Optics: A_0.12 = -- | Phi_4 = -- | H(p) = -- bits | Top-1 = -- | Receipt = --"
        )
        self._optics_lbl.set_xalign(0.0)
        self._optics_lbl.set_line_wrap(True)
        self._optics_lbl.get_style_context().add_class("gem-ibm-mono")
        left.pack_start(self._optics_lbl, False, False, 0)

        # Output response box
        out_scr = Gtk.ScrolledWindow()
        out_scr.set_vexpand(True)
        self._probe_out_view = Gtk.TextView()
        self._probe_out_view.set_editable(False)
        self._probe_out_view.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
        self._probe_out_buf = self._probe_out_view.get_buffer()
        self._probe_out_buf.set_text(
            "Choose a local IBM Granite checkpoint above and click 'Run Granite Probe' to execute "
            "a live loopback inference turn with Kloster A_tau(0.12), quartic sharpness Phi_4, and SHA-384 receipt."
        )
        out_scr.add(self._probe_out_view)
        left.pack_start(out_scr, True, True, 0)

        speak_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        btn_speak_probe = Gtk.Button(label="Read Probe Output via Lume")
        btn_speak_probe.get_style_context().add_class("gem-ibm-pill")
        btn_speak_probe.connect("clicked", lambda _b: self._speak_buffer(self._probe_out_buf))
        speak_row.pack_start(btn_speak_probe, False, False, 0)
        left.pack_start(speak_row, False, False, 0)

        paned.pack1(left, True, False)

        # Right pane: Zoe IBM Q&A + Interactive TIMI / HACMP / 4690 Sandbox + Heritage
        right_scr = Gtk.ScrolledWindow()
        right_scr.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        right = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        right.set_border_width(12)
        right_scr.add(right)

        # Zoe Q&A card
        zcard = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        zcard.get_style_context().add_class("gem-ibm-card")
        zhdr = Gtk.Label()
        zhdr.set_xalign(0.0)
        zhdr.set_markup("<b>Ask Zoe About Our IBM Holdings (Grounded + Lume Voice)</b>")
        zcard.pack_start(zhdr, False, False, 0)

        zrow = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self._zoe_q_entry = Gtk.Entry()
        self._zoe_q_entry.set_placeholder_text("Ask Zoe (e.g., How did Granite 4.0 H-Micro perform in Entry 040?)")
        self._zoe_q_entry.set_hexpand(True)
        self._zoe_q_entry.connect("activate", lambda _e: self._ask_zoe_async())
        zrow.pack_start(self._zoe_q_entry, True, True, 0)

        btn_ask = Gtk.Button(label="Ask Zoe")
        btn_ask.get_style_context().add_class("gem-ibm-pill")
        btn_ask.get_style_context().add_class("gem-ibm-pill-pink")
        _set_a11y(btn_ask, "gem-ibm:zoe-ask-btn", "Ask Zoe about IBM holdings")
        btn_ask.connect("clicked", lambda _b: self._ask_zoe_async())
        zrow.pack_end(btn_ask, False, False, 0)
        zcard.pack_start(zrow, False, False, 0)

        self._zoe_ans_lbl = Gtk.Label(
            label="Zoe answers strictly from our local verified IBM catalog, OMR proofs, and Ablation stack."
        )
        self._zoe_ans_lbl.set_xalign(0.0)
        self._zoe_ans_lbl.set_line_wrap(True)
        zcard.pack_start(self._zoe_ans_lbl, False, False, 0)

        btn_speak_zoe = Gtk.Button(label="Speak Zoe Answer (Lume)")
        btn_speak_zoe.get_style_context().add_class("gem-ibm-pill")
        btn_speak_zoe.connect("clicked", lambda _b: self._speak_text(self._zoe_ans_lbl.get_text()))
        zcard.pack_start(btn_speak_zoe, False, False, 0)
        right.pack_start(zcard, False, False, 0)

        # Interactive IBM OS Spine Sandbox (AS/400 TIMI + AIX HACMP + IBM 4690)
        scard = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        scard.get_style_context().add_class("gem-ibm-card")
        shdr = Gtk.Label()
        shdr.set_xalign(0.0)
        shdr.set_markup("<b>Live IBM OS Spine Sandbox (AS/400 TIMI + AIX HACMP + IBM 4690)</b>")
        scard.pack_start(shdr, False, False, 0)

        self._spine_state_lbl = Gtk.Label(label="")
        self._spine_state_lbl.set_xalign(0.0)
        self._spine_state_lbl.set_line_wrap(True)
        self._spine_state_lbl.get_style_context().add_class("gem-ibm-mono")
        scard.pack_start(self._spine_state_lbl, False, False, 0)

        sbtns = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        btn_timi = Gtk.Button(label="Test TIMI Type Guard")
        btn_timi.get_style_context().add_class("gem-ibm-pill")
        btn_timi.connect("clicked", lambda _b: self._test_timi_guard())
        sbtns.pack_start(btn_timi, False, False, 0)

        btn_hacmp_fail = Gtk.Button(label="Toggle HACMP Quorum Fence")
        btn_hacmp_fail.get_style_context().add_class("gem-ibm-pill")
        btn_hacmp_fail.connect("clicked", lambda _b: self._toggle_hacmp_quorum())
        sbtns.pack_start(btn_hacmp_fail, False, False, 0)
        scard.pack_start(sbtns, False, False, 0)

        self._spine_log_lbl = Gtk.Label(label="Click a button above to verify AS/400 TIMI or AIX HACMP fencing live.")
        self._spine_log_lbl.set_xalign(0.0)
        self._spine_log_lbl.set_line_wrap(True)
        self._spine_log_lbl.get_style_context().add_class("gem-ibm-mono")
        scard.pack_start(self._spine_log_lbl, False, False, 0)
        right.pack_start(scard, False, False, 0)

        # Digital Research & IBM PC Heritage card
        hcard = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        hcard.get_style_context().add_class("gem-ibm-card")
        hhdr = Gtk.Label()
        hhdr.set_xalign(0.0)
        hhdr.set_markup("<b>GEM OS Spine &amp; Digital Research / IBM PC Heritage</b>")
        hcard.pack_start(hhdr, False, False, 0)
        self._heritage_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=5)
        hcard.pack_start(self._heritage_box, False, False, 0)
        right.pack_start(hcard, False, False, 0)

        paned.pack2(right_scr, True, False)
        paned.set_position(620)
        self.stack.add_named(paned, "lab")

    def _set_probe_prompt(self, prompt_txt: str) -> None:
        self._probe_prompt_buf.set_text(prompt_txt)

    def _select_probe_model(self, model_id: str) -> None:
        model_store = self._probe_model_combo.get_model()
        if model_store is None:
            return
        for idx, row in enumerate(model_store):
            if str(row[0]) == model_id:
                self._probe_model_combo.set_active(idx)
                return
        self._probe_model_combo.append_text(model_id)
        self._probe_model_combo.set_active(len(model_store) - 1)

    def _run_granite_probe_async(self) -> None:
        model = self._probe_model_combo.get_active_text() or "granite4:3b"
        start, end = self._probe_prompt_buf.get_bounds()
        prompt = self._probe_prompt_buf.get_text(start, end, False).strip()
        if not prompt:
            self._set_status("Enter a prompt before running the IBM Granite probe.")
            return
        self._probe_run_btn.set_sensitive(False)
        self._probe_out_buf.set_text(f"Running local IBM Granite probe on {model}...")
        self._set_status(f"Probing local {model} over loopback Ollama...")

        def _worker() -> None:
            res = self.engine.run_granite_probe(prompt, model=model, max_tokens=240, temperature=0.0)

            def _apply() -> bool:
                if self._destroyed:
                    return False
                self._probe_run_btn.set_sensitive(True)
                if not res.get("ok"):
                    self._probe_out_buf.set_text(
                        f"Probe failed on {model}: {res.get('error', 'unknown error')}\n"
                        "Ensure local Ollama (127.0.0.1:11434) is running and the model is installed."
                    )
                    self._set_status(f"IBM Granite probe failed: {res.get('error', '')}")
                    return False
                opt = res.get("optics") or {}
                self._optics_lbl.set_text(
                    f"Optics ({res['model']}): A_0.12={opt.get('mean_a_tau', 0.0):.3f} | "
                    f"Phi_4={opt.get('mean_phi4', 0.0):.3f} | "
                    f"H={opt.get('mean_entropy_bits', 0.0):.3f} bits | "
                    f"Top1={opt.get('mean_top1_prob', 0.0):.3f} | "
                    f"{res.get('tokens_per_sec', 0.0):.1f} tok/s ({res.get('elapsed_sec', 0.0):.2f}s) | "
                    f"SHA-384 {str(res.get('sha384', ''))[:16]}..."
                )
                self._probe_out_buf.set_text(str(res.get("response") or ""))
                self._set_status(
                    f"IBM Granite probe complete ({res['model']}, {res.get('completion_tokens', 0)} tok, "
                    f"{opt.get('decision_hint', 'OK')})"
                )
                return False

            self._GLib.idle_add(_apply)

        threading.Thread(target=_worker, daemon=True).start()

    def _ask_zoe_async(self) -> None:
        q = self._zoe_q_entry.get_text().strip()
        if not q:
            self._set_status("Enter a question for Zoe first.")
            return
        self._zoe_ans_lbl.set_text("Zoe is consulting the verified local IBM catalog...")
        self._set_status("Asking Zoe about IBM holdings...")

        def _worker() -> None:
            res = self.engine.ask_zoe_about_ibm(q)

            def _apply() -> bool:
                if self._destroyed:
                    return False
                if res.get("ok"):
                    self._zoe_ans_lbl.set_text(
                        f"[{res.get('source', 'local')}] {res.get('answer', '')}"
                    )
                    self._set_status(f"Zoe answered ({res.get('matched_items', 0)} grounded matches)")
                else:
                    self._zoe_ans_lbl.set_text(str(res.get("error") or "Unable to answer."))
                return False

            self._GLib.idle_add(_apply)

        threading.Thread(target=_worker, daemon=True).start()

    def _test_timi_guard(self) -> None:
        from .ai_os_spine import RWEDMask

        ok_res = self.engine.timi_store.invoke(
            name="IBM_GRANITE_FLEET",
            method="evaluate",
            caller_rwed=int(RWEDMask.OWNER_ALL),
            caller_pid=0,
        )
        deny_res = self.engine.timi_store.invoke(
            name="IBM_OMR_BENCHMARKS",
            method="evaluate",
            caller_rwed=int(RWEDMask.OWNER_ALL),
            caller_pid=0,
        )
        self._spine_log_lbl.set_text(
            f"TIMI Type Check:\n"
            f"  1) invoke(*MODEL 'IBM_GRANITE_FLEET', 'evaluate') -> ok={ok_res.get('ok')}\n"
            f"  2) invoke(*PROOF 'IBM_OMR_BENCHMARKS', 'evaluate') -> ok={deny_res.get('ok')} ({deny_res.get('error', '')})"
        )
        self._refresh_spine_summary()

    def _toggle_hacmp_quorum(self) -> None:
        st = self.engine.hacmp_quorum.status()
        nodes = list((st.get("nodes") or {}).keys())
        if len(nodes) >= 3:
            currently_quorum = bool(st.get("quorum_ok", True))
            # Flip 3/5 nodes down to trigger strict-majority FENCE_READONLY, or restore all alive
            for n in nodes[:3]:
                self.engine.hacmp_quorum.set_node_alive(n, not currently_quorum)
        new_st = self.engine.hacmp_quorum.status()
        self._spine_log_lbl.set_text(
            f"AIX HACMP Quorum: fence_mode={new_st.get('fence_mode')} | "
            f"alive={new_st.get('alive_count')}/{new_st.get('total_nodes')} | "
            f"quorum_ok={new_st.get('quorum_ok')}"
        )
        self._refresh_spine_summary()

    def _refresh_spine_summary(self) -> None:
        objs = self.engine.timi_store.list_objects()
        qst = self.engine.hacmp_quorum.status()
        p4690 = self._inventory.get("ibm4690_parity") or {}
        self._spine_state_lbl.set_text(
            f"TIMI Objects: {len(objs)} ({', '.join(o['name'] + ':' + o['obj_type'] for o in objs[:4])})\n"
            f"AIX HACMP: {qst.get('fence_mode')} ({qst.get('alive_count')}/{qst.get('total_nodes')} alive) | "
            f"IBM 4690 Parity: ok={p4690.get('ok', True)}"
        )

    # ------------------------------------------------------------------
    # Lume Voice & Export Actions
    # ------------------------------------------------------------------
    def _speak_text(self, text: str) -> None:
        clean = str(text or "").strip()
        if not clean:
            return
        self._set_status("Speaking via GEM native Lume voice...")
        threading.Thread(
            target=lambda: self._lume.speak_async(clean, voice_id=DEFAULT_LUME_VOICE_ID),
            daemon=True,
        ).start()

    def _speak_buffer(self, buf: Any) -> None:
        s, e = buf.get_bounds()
        self._speak_text(buf.get_text(s, e, False))

    def _speak_briefing(self) -> None:
        brief = self.engine.build_executive_briefing_text(check_live_ollama=False)
        self._speak_text(brief)

    def _stop_voice(self) -> None:
        try:
            self._lume.stop()
        except Exception:
            pass
        self._set_status("Lume voice stopped.")

    def _export_receipt(self) -> None:
        res = self.engine.export_receipt(check_live_ollama=False)
        if res.get("ok"):
            self._set_status(
                f"Exported SHA-384 IBM receipt ({res['bytes']} B) -> {res['path']} [{res['receipt_sha384'][:16]}...]"
            )
        else:
            self._set_status("Failed to export IBM receipt.")

    # ------------------------------------------------------------------
    # Population & Async Live Refresh
    # ------------------------------------------------------------------
    def refresh_inventory_async(self) -> None:
        def _worker() -> None:
            inv = self.engine.build_inventory(check_live_ollama=True)

            def _apply() -> bool:
                if self._destroyed:
                    return False
                self._inventory = inv
                self._populate_all_views()
                c = inv["counts"]
                self._set_status(
                    f"IBM Hub synced: {c['installed_ollama_granite']} live Ollama Granite models | "
                    f"{c['omr_benchmarks']} OMR studies | {c['ablation_packages']} Ablation pkgs "
                    f"({c['ablation_modules']} modules) | SHA-384 {inv['receipt_sha384'][:12]}..."
                )
                return False

            self._GLib.idle_add(_apply)

        threading.Thread(target=_worker, daemon=True).start()

    def _populate_all_views(self) -> None:
        Gtk = self._Gtk
        inv = self._inventory
        c = inv["counts"]
        council = inv.get("council") or {}

        def _fmt_sister(val: Any, fallback: str) -> str:
            if isinstance(val, dict):
                nm = str(val.get("name") or val.get("id") or fallback)
                co = val.get("coord")
                if isinstance(co, (list, tuple)) and len(co) == 2:
                    return f"{nm} ({co[0]},{co[1]})"
                return nm
            return str(val or fallback)

        self._hero_council.set_text(
            f"9-Sister Council: Lead={_fmt_sister(council.get('lead'), 'Sage')} | "
            f"Support={_fmt_sister(council.get('support'), 'Zoe')} | "
            f"Verifier={_fmt_sister(council.get('verifier'), 'Mono')} | "
            f"Receipt SHA-384: {str(inv.get('receipt_sha384', ''))[:20]}..."
        )

        # KPI Grid
        for child in list(self._kpi_grid.get_children()):
            self._kpi_grid.remove(child)
        kpis = [
            ("Local IBM Granite", f"{c['installed_ollama_granite']} live / {c['catalog_models']} catalog",
             "Ollama online" if c["ollama_online"] else "Offline catalog"),
            ("OMR IBM Studies", f"{c['omr_benchmarks']} sealed entries", "Entries 001 to 046 (Dense + SSM + NASA-IBM)"),
            ("Ablation Multi-ISA", f"{c['ablation_packages']} pkgs / {c['ablation_modules']} mods",
             "z/OS, IBM i TIMI, AIX, POWER, OS/2, 4690, CP/M-86"),
            ("Google Drive IBM", f"{c['gdrive_indexed_items']} items / {c['gdrive_indexed_human']}" if c["gdrive_indexed_items"] else "Ready to Sync",
             f"{c['gdrive_roots']} Drive collections indexed" if c["gdrive_roots"] else "Open Google Drive IBM tab to sync"),
            ("OS Spine & Sessions", f"{c['re_sessions']} RE blocks / {c['spine_and_heritage']} spine",
             f"TIMI + HACMP + 4690 + {c['archival_dri_ibm_pc_files']} DRI PC files"),
            ("Papers & PQC", f"{c['papers_and_pqc']} monographs", "LaTeX papers + IBM Zurich ML-KEM / ML-DSA"),
        ]
        for idx, (label, big, sub) in enumerate(kpis):
            card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
            card.get_style_context().add_class("gem-ibm-kpi")
            l1 = Gtk.Label()
            l1.set_xalign(0.0)
            l1.set_markup(f"<span size='small' alpha='72%'>{_esc(label)}</span>")
            l2 = Gtk.Label()
            l2.set_xalign(0.0)
            l2.set_markup(f"<span size='large' weight='bold'>{_esc(big)}</span>")
            l3 = Gtk.Label()
            l3.set_xalign(0.0)
            l3.set_line_wrap(True)
            l3.set_markup(f"<span size='x-small' alpha='68%'>{_esc(sub)}</span>")
            card.pack_start(l1, False, False, 0)
            card.pack_start(l2, False, False, 0)
            card.pack_start(l3, False, False, 0)
            self._kpi_grid.attach(card, idx % 3, idx // 3, 1, 1)
        self._kpi_grid.show_all()

        # Overview search list & Google Drive IBM tab
        self._select_search_domain(self._search_domain)
        gd_sum = inv.get("gdrive_summary") or {}
        if gd_sum.get("synced"):
            self._gdrive_status_lbl.set_text(
                f"Remote: {gd_sum.get('remote', 'gdrive:')} | Indexed: {gd_sum.get('total_items', 0)} items "
                f"({gd_sum.get('total_dirs', 0)} dirs, {gd_sum.get('total_files', 0)} files, {gd_sum.get('total_human', '0 B')}) | "
                f"Synced: {str(gd_sum.get('synced_utc', ''))[:19]} | SHA-384 {str(gd_sum.get('receipt_sha384', ''))[:14]}..."
            )
        else:
            self._gdrive_status_lbl.set_text(
                f"Remote: {gd_sum.get('remote', 'gdrive:')} | Not indexed yet. Click 'Auto-Discover IBM' then 'Sync / Re-Index Drive'."
            )
        self._populate_gdrive_roots()
        if not self._gdrive_current_path:
            self._render_gdrive_index_results()

        # Tab 2: Models list + probe dropdown
        _clear_box(self._models_list_box)
        self._probe_model_combo.remove_all()
        probe_candidates: list[str] = []
        for m in inv["models"]:
            card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=5)
            card.get_style_context().add_class("gem-ibm-card")

            top = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
            tl = Gtk.Label()
            tl.set_xalign(0.0)
            tl.set_line_wrap(True)
            tl.set_markup(f"<b>{_esc(m['display_name'])}</b>")
            top.pack_start(tl, True, True, 0)

            btxt = "LIVE OLLAMA" if m.get("installed_live") else ("HF SCIENCE" if not m.get("local_ollama") else "CATALOG")
            bl = Gtk.Label(label=btxt)
            bl.get_style_context().add_class("gem-ibm-badge")
            bl.get_style_context().add_class("gem-ibm-badge-ok" if m.get("installed_live") else "gem-ibm-badge-blue")
            top.pack_end(bl, False, False, 0)
            card.pack_start(top, False, False, 0)

            ml = Gtk.Label()
            ml.set_xalign(0.0)
            ml.set_line_wrap(True)
            sz_str = f" | {m['live_size_mb']:.1f} MB" if m.get("live_size_mb") else ""
            ml.set_markup(
                f"<span size='small' alpha='78%'>{_esc(m['id'])} | {_esc(m['architecture'])} | "
                f"{_esc(m.get('live_params') or m['params'])} ({_esc(m.get('live_quant') or m['quant'])}){sz_str}</span>"
            )
            card.pack_start(ml, False, False, 0)

            rl = Gtk.Label(label=str(m["role"]))
            rl.set_xalign(0.0)
            rl.set_line_wrap(True)
            card.pack_start(rl, False, False, 0)

            brow = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
            b_insp = Gtk.Button(label="Inspect")
            b_insp.get_style_context().add_class("gem-ibm-pill")
            b_insp.connect("clicked", lambda _b, ms=m: self._inspect_model_async(ms))
            brow.pack_start(b_insp, False, False, 0)
            if m.get("local_ollama"):
                probe_candidates.append(str(m["id"]))
                b_prb = Gtk.Button(label="Send to Probe")
                b_prb.get_style_context().add_class("gem-ibm-pill")
                b_prb.connect("clicked", lambda _b, mid=m["id"]: self._send_model_to_probe(mid))
                brow.pack_start(b_prb, False, False, 0)
            card.pack_start(brow, False, False, 0)
            self._models_list_box.pack_start(card, False, False, 0)
        self._models_list_box.show_all()

        for mid in probe_candidates:
            self._probe_model_combo.append_text(mid)
        if probe_candidates:
            self._probe_model_combo.set_active(0)

        # Tab 3: OMR Benchmarks & Papers
        _clear_box(self._benchmarks_box)
        for b in inv["benchmarks"]:
            card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
            card.get_style_context().add_class("gem-ibm-card")
            top = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
            tl = Gtk.Label()
            tl.set_xalign(0.0)
            tl.set_line_wrap(True)
            tl.set_markup(f"<b>{_esc(b['entry'])}: {_esc(b['title'])}</b>")
            top.pack_start(tl, True, True, 0)
            st_badge = Gtk.Label(label="VERIFIED ON DISK" if b.get("evidence_present") else "CATALOG")
            st_badge.get_style_context().add_class("gem-ibm-badge")
            st_badge.get_style_context().add_class("gem-ibm-badge-ok" if b.get("evidence_present") else "gem-ibm-badge-blue")
            top.pack_end(st_badge, False, False, 0)
            card.pack_start(top, False, False, 0)

            hm = Gtk.Label()
            hm.set_xalign(0.0)
            hm.set_line_wrap(True)
            hm.set_markup(f"<span foreground='#60A5FA'><b>{_esc(b['headline_metric'])}</b></span>")
            card.pack_start(hm, False, False, 0)

            fl = Gtk.Label(label=str(b["findings"]))
            fl.set_xalign(0.0)
            fl.set_line_wrap(True)
            card.pack_start(fl, False, False, 0)

            meta = Gtk.Label()
            meta.set_xalign(0.0)
            meta.get_style_context().add_class("gem-ibm-mono")
            cex = ", ".join(b.get("counterexamples") or []) or "None"
            meta.set_text(f"Models: {', '.join(b['models'])} | Counterexamples: {cex} | Evidence: {b['evidence_rel']}")
            card.pack_start(meta, False, False, 0)
            self._benchmarks_box.pack_start(card, False, False, 0)
        self._benchmarks_box.show_all()

        _clear_box(self._papers_box)
        for pp in inv["papers_and_pqc"]:
            card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
            card.get_style_context().add_class("gem-ibm-card")
            pl = Gtk.Label()
            pl.set_xalign(0.0)
            pl.set_line_wrap(True)
            status_tag = "ON DISK" if pp.get("present") else "REF"
            pl.set_markup(f"<b>{_esc(pp['title'])}</b>  <span size='small' alpha='70%'>[{status_tag}] {_esc(pp['repo_rel'])}</span>")
            card.pack_start(pl, False, False, 0)
            rl = Gtk.Label(label=str(pp["ibm_role"]))
            rl.set_xalign(0.0)
            rl.set_line_wrap(True)
            card.pack_start(rl, False, False, 0)
            self._papers_box.pack_start(card, False, False, 0)
        self._papers_box.show_all()

        # Tab 4: Ablation packages, archive oracle & RE sessions
        _clear_box(self._ablation_box)
        for p in inv["ablation_packages"]:
            card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
            card.get_style_context().add_class("gem-ibm-card")
            top = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
            tl = Gtk.Label()
            tl.set_xalign(0.0)
            tl.set_line_wrap(True)
            tl.set_markup(f"<b>{_esc(p['id'])}</b> - {_esc(p['platform'])}")
            top.pack_start(tl, True, True, 0)
            bl = Gtk.Label(label=f"{p['module_count']} MODULES ({'ON DISK' if p['verified_on_disk'] else 'SPEC'})")
            bl.get_style_context().add_class("gem-ibm-badge")
            bl.get_style_context().add_class("gem-ibm-badge-ok" if p["verified_on_disk"] else "gem-ibm-badge-blue")
            top.pack_end(bl, False, False, 0)
            card.pack_start(top, False, False, 0)

            sl = Gtk.Label(label=str(p["summary"]))
            sl.set_xalign(0.0)
            sl.set_line_wrap(True)
            card.pack_start(sl, False, False, 0)

            fmts = Gtk.Label()
            fmts.set_xalign(0.0)
            fmts.set_line_wrap(True)
            fmts.get_style_context().add_class("gem-ibm-mono")
            fmts.set_text("Formats: " + " | ".join(p["formats"]))
            card.pack_start(fmts, False, False, 0)
            self._ablation_box.pack_start(card, False, False, 0)
        self._ablation_box.show_all()

        arch = inv.get("ibm_re_archive") or {}
        if arch.get("drive_mounted"):
            self._archive_status_lbl.set_text(
                f"MOUNTED (read-only): {arch.get('research_dir')} | "
                f"Target monographs: {arch.get('target_monographs', 0)}"
            )
        else:
            self._archive_status_lbl.set_text(
                f"External IBM-RE corpus currently unmounted ({arch.get('research_dir')}). "
                "Set GEM_IBM_RE_RESEARCH_DIR or mount research drive to query STATUS.md and targets/*.md live."
            )

        _clear_box(self._sessions_box)
        for s in inv["re_sessions"]:
            card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
            card.get_style_context().add_class("gem-ibm-card")
            tl = Gtk.Label()
            tl.set_xalign(0.0)
            tl.set_line_wrap(True)
            tl.set_markup(f"<b>{_esc(s['session'])} ({_esc(s['date'])})</b> - {_esc(s['scope'])}")
            card.pack_start(tl, False, False, 0)
            tg = Gtk.Label()
            tg.set_xalign(0.0)
            tg.set_line_wrap(True)
            tg.get_style_context().add_class("gem-ibm-mono")
            tg.set_text("Targets: " + ", ".join(s["targets"]))
            card.pack_start(tg, False, False, 0)
            vl = Gtk.Label(label=str(s["verification"]))
            vl.set_xalign(0.0)
            vl.set_line_wrap(True)
            card.pack_start(vl, False, False, 0)
            self._sessions_box.pack_start(card, False, False, 0)
        self._sessions_box.show_all()

        # Tab 5: Spine state & Heritage list
        self._refresh_spine_summary()
        _clear_box(self._heritage_box)
        for h in inv["spine_and_heritage"]:
            row = Gtk.Label()
            row.set_xalign(0.0)
            row.set_line_wrap(True)
            row.set_markup(
                f"<b>{_esc(h['title'])}</b> <span size='small' alpha='70%'>[{_esc(h['category'])}]</span>\n"
                f"<span size='small'>{_esc(h['summary'])}</span>"
            )
            self._heritage_box.pack_start(row, False, False, 2)
        self._heritage_box.show_all()


__all__ = [
    "GEM_IBM_APP_CONTRACT",
    "IBM_APP_CSS",
    "GemIbmAppView",
]
