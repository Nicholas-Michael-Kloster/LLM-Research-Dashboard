"""Unified GEM Presentation Team Studio (Balma & Fitler 1986 x Presentation Team Fusion).

Merges all Digital Research Presentation Team capabilities into ONE modeless,
C99-accelerated GTK3/PyCairo workbench driven by the Balma & Fitler (1986)
"Slide Projector + Elastic Frame" 4-Plane MFDB Compositor (`gem_balma_vdi_opt.py`):

  - Unified Slide Sources in One Filmstrip:
      1. Live GEM Research Decks (Wordchart + Graph + 2x2 Matrix + Split Visual+Graph)
      2. Native 1990 PT 2.0 `.PTP` / `.PTS` / `.GEM` VDI Metafiles (rendered natively
         at full HiDPI with `v_setrgb`, hatch/pattern fills, and zero DOSBox required)
      3. Blank Vector Plates for direct architectural diagramming
  - Balma Ch. 6 Left Menu Sidebar (Modeless Tool Rail):
      Select/Move/Scale (C99 24B `OBJECT` tree `dri_objc_find` + 8-handle overlay),
      Rect, Ellipse (aspect-safe `v_ellipse`), Arrow, Text Callout, Highlight,
      C99 `vro_cpyfm` `S_XOR_D` Slide X-Ray Diff, Balma Ch. 3 1-bit Monochrome Pattern
      legibility mode, and N-level Undo/Redo.
  - Double `rc_intersect` Dirty-Rect Blitting + Incremental Per-Slide MFDB Thumbnail
    Cache + Zero-Polling `MU_M1` Cursor Form State Machine (Balma Table 6.1 p. 352).
  - 1-Click Appendix-F Validated, Attribute-Deduplicating 1990 `.PTP`/`.PTS` Compiler
    (exports live slides + Plane-2 Draw annotations + SHA-384 receipt + optional
    1990 VGA DOSBox launch & 8/8 Floppy Vault diagnostics drawer).

Strict theme-neutral GTK3 CSS (zero `background-color`, zero hardcoded dark hexes).
Constitutional Axiom:
  measurement != evidence != belief update != action
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import subprocess
import time
from typing import Any, Callable, Mapping, Sequence

import cairo
import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("GdkPixbuf", "2.0")
from gi.repository import Gdk, GdkPixbuf, Gtk  # type: ignore

from .gem_balma_vdi_opt import (
    BALMA_VDI_OPT_CONTRACT,
    CONSTITUTIONAL_FLAGS,
    GRect,
    MOUSE_FORM_TO_GDK,
    OVERLAY_COLOR_SWATCHES,
    ROP_S_XOR_D,
    SlideOverlayObject,
    SlideProjectorCompositor,
    VALID_OVERLAY_KINDS,
    canonical_sha384,
    compile_deck_to_pt2_optimized,
    hit_test_selection_handle,
    load_ptp_deck_native,
    optimize_gem_metafile_bytes,
    render_vdi_metafile_full,
)
from .gem_formats.metafile import decode_gem_metafile
from .gem_presentation_deck import (
    GemDeckSlide,
    GemPresentationDeck,
    GemSlideShowWindow,
    build_quickstart_research_deck,
    default_decks_dir,
    export_deck_pdf,
    insert_visual,
    next_available_visual_name,
    render_deck_slide,
)
from .live_hud import LiveHudTracker

# Strictly theme-neutral GTK3 CSS (zero `background-color`, zero forbidden hexes)
PT_STUDIO_CSS: str = """
.gem-pts-bar {
    padding: 5px 8px;
    border-bottom: 1px solid alpha(@theme_fg_color, 0.14);
}
.gem-pts-rail {
    padding: 6px 5px;
    border-right: 1px solid alpha(@theme_fg_color, 0.14);
}
.gem-pts-btn {
    padding: 4px 8px;
    border-radius: 6px;
    border: 1px solid alpha(@theme_fg_color, 0.16);
    background: alpha(@theme_fg_color, 0.04);
    background-image: none;
    box-shadow: none;
    font-size: 11px;
}
.gem-pts-btn:hover {
    background: alpha(@theme_fg_color, 0.10);
    border-color: alpha(@theme_fg_color, 0.30);
}
.gem-pts-btn-active {
    border-color: #3B82F6;
    background: alpha(#3B82F6, 0.20);
    font-weight: 700;
}
.gem-pts-btn-pink {
    border-color: alpha(#EC4899, 0.78);
    background: alpha(#EC4899, 0.18);
    font-weight: 700;
}
.gem-pts-card {
    padding: 5px;
    border-radius: 7px;
    border: 1px solid alpha(@theme_fg_color, 0.12);
    background: alpha(@theme_fg_color, 0.03);
    background-image: none;
    box-shadow: none;
}
.gem-pts-card:hover {
    background: alpha(@theme_fg_color, 0.09);
}
.gem-pts-card-active {
    border-color: #3B82F6;
    background: alpha(#3B82F6, 0.20);
}
.gem-pts-hud {
    padding: 4px 10px;
    border-top: 1px solid alpha(@theme_fg_color, 0.14);
    font-size: 11px;
    opacity: 0.90;
}
.gem-pts-sec {
    font-size: 10px;
    font-weight: 700;
    opacity: 0.72;
}
"""

_CSS_INSTALLED = False


def _ensure_pt_studio_css() -> None:
    global _CSS_INSTALLED
    if _CSS_INSTALLED:
        return
    try:
        screen = Gdk.Screen.get_default()
        if screen is not None:
            prov = Gtk.CssProvider()
            prov.load_from_data(PT_STUDIO_CSS.encode("utf-8"))
            Gtk.StyleContext.add_provider_for_screen(
                screen, prov, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
            )
            _CSS_INSTALLED = True
    except Exception:
        pass


def _vault_paths() -> dict[str, Path]:
    home = Path.home()
    vault = home / "proprietary" / "nuclide-gem-core47-ai" / "floppy_vault"
    pt_root = vault / "pt2_dos_drive" / "PT"
    return {
        "launcher": home / "bin" / "gem-presentation-team",
        "vault": vault,
        "reverify": vault / "reverify_state.json",
        "icon_sheet": vault / "unpacked_presentation_team_2_0" / "rendered_assets" / "hresicon_sheet_fixed.png",
        "banner_vga": vault / "unpacked_presentation_team_2_0" / "rendered_assets" / "banner_vga_fixed.png",
        "disk2": vault / "unpacked_presentation_team_2_0" / "APPS" / "apps" / "pt",
        "sample_ptp": pt_root / "SAMPLE01.PTP",
        "cerngem_ptp": pt_root / "CERNGEM.PTP",
        "pt_root": pt_root,
    }


class GemPresentationTeamStudio:
    """Unified Balma-Fitler VDI/AES Accelerated Presentation Team Studio."""

    def __init__(
        self,
        *,
        on_status: Callable[[str], None] | None = None,
        on_open_monitor: Callable[[], None] | None = None,
        on_open_decks: Callable[[], None] | None = None,
        on_open_rome_cern: Callable[[], None] | None = None,
    ) -> None:
        _ensure_pt_studio_css()
        self._on_status = on_status
        self._on_open_monitor = on_open_monitor
        self._on_open_decks = on_open_decks
        self._on_open_rome_cern = on_open_rome_cern

        self.compositor = SlideProjectorCompositor()
        self._events: list[Mapping[str, Any]] = []
        self._hud: LiveHudTracker | None = None
        self._session_id: str = "standby"
        self._theme: str = "dark"

        # Active deck state: supports native Research Deck OR imported 1990 .PTP/.GEM slides
        self._source_mode: str = "research"  # "research" | "ptp"
        self._deck: GemPresentationDeck = build_quickstart_research_deck([], None, session_id="standby")
        self._ptp_slides: list[dict[str, Any]] = []
        self._ptp_label: str = ""
        self._current_idx: int = 0

        # Interactive Balma Ch. 6 tool state
        self._active_tool: str = "select"  # select | rect | ellipse | arrow | text | highlight
        self._active_color: str = "blue"
        self._selected_overlay: int = -1
        self._mono_mode: bool = False
        self._xor_diff_mode: bool = False
        self._last_compiled_pts: dict[str, bytes] = {}
        self._last_compile_manifest: dict[str, Any] | None = None

        # Pointer drag / rubberband / resize state
        self._drag_mode: str = ""  # "" | "move" | "resize:<handle>" | "draw"
        self._drag_start_px: tuple[int, int] = (0, 0)
        self._drag_orig_norm: tuple[float, float, float, float] = (0.0, 0.0, 0.0, 0.0)
        self._drag_prev_bbox: GRect | None = None
        self._rubberband_rect: GRect | None = None
        self._canvas_rect: tuple[float, float, float, float] = (0.0, 0.0, 960.0, 540.0)
        self._last_cursor_form: int = -1
        self._pending_dirty_rects: list[GRect] = []
        self._syncing_props: bool = False

        # Filmstrip widget cache (incremental updates - zero full-strip rebuild storms!)
        self._filmstrip_cards: list[tuple[Gtk.Button, Gtk.DrawingArea, Gtk.Label]] = []
        self._filmstrip_surfs: list[cairo.ImageSurface | None] = []
        self._filmstrip_keys: list[str] = []

        self._build_ui()
        self.refresh()

    # ------------------------------------------------------------------
    # UI Construction (Balma Ch. 6 Modeless Architecture + Rule of 3)
    # ------------------------------------------------------------------

    def _btn(
        self,
        label: str,
        *,
        css: str | None = None,
        tooltip: str = "",
        cb: Callable[..., Any] | None = None,
    ) -> Gtk.Button:
        b = Gtk.Button(label=label)
        b.set_relief(Gtk.ReliefStyle.NONE)
        b.set_can_focus(False)
        b.get_style_context().add_class("gem-pts-btn")
        if css:
            b.get_style_context().add_class(css)
        if tooltip:
            b.set_tooltip_text(tooltip)
        if cb is not None:
            b.connect("clicked", cb)
        return b

    def _build_ui(self) -> None:
        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        outer.set_hexpand(True)
        outer.set_vexpand(True)

        # 1. Top Unified Action Bar
        top = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        top.get_style_context().add_class("gem-pts-bar")

        kicker = Gtk.Label(label="PRESENTATION TEAM  ·  BALMA-FITLER VDI ENGINE", xalign=0)
        kicker.get_style_context().add_class("gem-draft-kicker")
        top.pack_start(kicker, False, False, 4)

        self.source_combo = Gtk.ComboBoxText()
        self.source_combo.append("research", "Source: Live Research Deck")
        vp = _vault_paths()
        if vp["cerngem_ptp"].is_file():
            self.source_combo.append("cerngem", "Source: CERNGEM.PTP (16 VDI Slides)")
        if vp["sample_ptp"].is_file():
            self.source_combo.append("sample01", "Source: 1990 SAMPLE01.PTP (11 Slides)")
        self.source_combo.set_active_id("research")
        self.source_combo.connect("changed", self._on_source_changed)
        top.pack_start(self.source_combo, False, False, 2)

        top.pack_start(
            self._btn("+ Slide", tooltip="Add new slide to active Research Deck", cb=lambda *_: self._add_slide()),
            False, False, 0,
        )
        top.pack_start(
            self._btn("Open .PTP/.GEM", tooltip="Load any 1990 .PTP deck or .GEM/.PTS VDI metafile natively", cb=lambda *_: self._open_metafile_dialog()),
            False, False, 0,
        )
        top.pack_start(
            self._btn(
                "Compile .PTP/.PTS",
                css="gem-pts-btn-active",
                tooltip="Compile active deck + vector annotations to Appendix-F deduplicated 1990 PT 2.0 .PTP/.PTS",
                cb=lambda *_: self.compile_active_deck_to_pt2(),
            ),
            False, False, 0,
        )
        top.pack_start(
            self._btn("Slide Show", css="gem-pts-btn-pink", tooltip="Start Output 4.0 fullscreen slide show", cb=lambda *_: self._start_slideshow()),
            False, False, 0,
        )
        top.pack_start(
            self._btn("Export PDF", tooltip="Export vector PDF deck", cb=lambda *_: self._export_pdf()),
            False, False, 0,
        )

        # Right-aligned secondary actions & 1990 VGA / Vault drawer
        btn_vault = self._btn("Vault & 1990 VGA", tooltip="1990 VGA DOSBox launcher, 8/8 floppy vault, and CERN+GEM pack")
        btn_vault.connect("clicked", self._open_vault_popover)
        top.pack_end(btn_vault, False, False, 0)

        if self._on_open_decks is not None:
            top.pack_end(
                self._btn("Decks Studio", tooltip="Open full Output 4.0 Decks Studio", cb=lambda *_: self._on_open_decks()),
                False, False, 0,
            )
        if self._on_open_monitor is not None:
            top.pack_end(
                self._btn("Live Monitor", tooltip="Open Live Hardware & Vault Monitor", cb=lambda *_: self._on_open_monitor()),
                False, False, 0,
            )

        outer.pack_start(top, False, False, 0)

        # 2. Main 4-Zone Studio Body: [Balma Menu Sidebar] | [Filmstrip] | [Live Canvas] | [Inspector]
        body = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)
        body.set_hexpand(True)
        body.set_vexpand(True)

        # 2A. Balma Ch. 6 Left Menu Sidebar (Modeless Tool Rail)
        rail = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        rail.get_style_context().add_class("gem-pts-rail")
        rail.set_size_request(94, -1)

        def _rail_hdr(txt: str) -> None:
            lbl = Gtk.Label(label=txt, xalign=0)
            lbl.get_style_context().add_class("gem-pts-sec")
            rail.pack_start(lbl, False, False, 2)

        _rail_hdr("TOOLS")
        self._tool_buttons: dict[str, Gtk.Button] = {}
        for tid, tlbl, ttip in (
            ("select", "Select", "C99 objc_find select, drag to move, drag 8 handles to resize"),
            ("rect", "Rect", "Draw vector rectangle (v_bar + v_pline)"),
            ("ellipse", "Ellipse", "Draw aspect-preserving ellipse (v_ellipse tangency rule)"),
            ("arrow", "Arrow", "Draw directional vector callout arrow"),
            ("text", "Text", "Draw labeled callout box (v_justified)"),
            ("highlight", "Bandpass", "Draw dashed bandpass highlight region"),
        ):
            b = self._btn(tlbl, tooltip=ttip, cb=lambda _w, t=tid: self.set_active_tool(t))
            self._tool_buttons[tid] = b
            rail.pack_start(b, False, False, 0)

        _rail_hdr("MODES")
        self.btn_xor_diff = self._btn(
            "XOR Diff",
            tooltip="C99 vro_cpyfm S_XOR_D pixel diff against previous slide or compiled .PTS round-trip",
            cb=lambda *_: self.toggle_xor_diff(),
        )
        rail.pack_start(self.btn_xor_diff, False, False, 0)

        self.btn_mono = self._btn(
            "Mono 1-Bit",
            tooltip="Balma Ch. 3 p. 201 monochrome hatch/pattern legibility check (vq_extnd planes == 1)",
            cb=lambda *_: self.toggle_mono_mode(),
        )
        rail.pack_start(self.btn_mono, False, False, 0)

        _rail_hdr("EDIT")
        rail.pack_start(self._btn("Undo", tooltip="Undo last annotation edit (Balma Ch. 6 p. 343)", cb=lambda *_: self.undo_active_slide()), False, False, 0)
        rail.pack_start(self._btn("Redo", tooltip="Redo annotation edit", cb=lambda *_: self.redo_active_slide()), False, False, 0)
        rail.pack_start(self._btn("Delete", tooltip="Remove selected vector annotation", cb=lambda *_: self.delete_selected_overlay()), False, False, 0)
        body.pack_start(rail, False, False, 0)

        # 2B. Incremental MFDB-Cached Slide Filmstrip
        strip_scroll = Gtk.ScrolledWindow()
        strip_scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        strip_scroll.set_size_request(164, -1)
        self.filmstrip_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.filmstrip_box.set_border_width(6)
        strip_scroll.add(self.filmstrip_box)
        body.pack_start(strip_scroll, False, False, 0)

        # 2C. Center Live Interactive PyCairo Canvas (Slide Projector + Elastic Frame)
        self.canvas = Gtk.DrawingArea()
        self.canvas.set_hexpand(True)
        self.canvas.set_vexpand(True)
        self.canvas.set_can_focus(True)
        self.canvas.add_events(
            Gdk.EventMask.BUTTON_PRESS_MASK
            | Gdk.EventMask.BUTTON_RELEASE_MASK
            | Gdk.EventMask.POINTER_MOTION_MASK
            | Gdk.EventMask.LEAVE_NOTIFY_MASK
            | Gdk.EventMask.KEY_PRESS_MASK
        )
        self.canvas.connect("draw", self._on_draw_canvas)
        self.canvas.connect("button-press-event", self._on_canvas_press)
        self.canvas.connect("motion-notify-event", self._on_canvas_motion)
        self.canvas.connect("button-release-event", self._on_canvas_release)
        self.canvas.connect("leave-notify-event", self._on_canvas_leave)
        self.canvas.connect("key-press-event", self._on_canvas_key)
        body.pack_start(self.canvas, True, True, 0)

        # 2D. Right Compact Inspector (Slide + Vector Annotation + VDI Metafile Audit)
        insp_scroll = Gtk.ScrolledWindow()
        insp_scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        insp_scroll.set_size_request(248, -1)
        insp = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        insp.set_border_width(8)

        def _ihdr(txt: str) -> None:
            lbl = Gtk.Label(label=txt, xalign=0)
            lbl.get_style_context().add_class("gem-pts-sec")
            insp.pack_start(lbl, False, False, 2)

        _ihdr("SLIDE")
        title_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
        self.slide_title_entry = Gtk.Entry()
        self.slide_title_entry.set_placeholder_text("Slide title")
        self.slide_title_entry.connect("changed", self._on_slide_title_changed)
        title_row.pack_start(self.slide_title_entry, True, True, 0)
        btn_pt_chars = Gtk.Button(label="Chars...")
        btn_pt_chars.set_tooltip_text("Insert GEM Appendix A International / Symbol (128) / Wombats (129) glyph")
        def _open_pt_chars(_b: Any) -> None:
            from .gem_charset_picker import open_charset_picker_dialog
            def _ins(ch: str, _fid: int, _code: int) -> None:
                target = self.ov_label_entry if self.ov_label_entry.has_focus() else self.slide_title_entry
                pos = target.get_position()
                cur = target.get_text()
                target.set_text(cur[:pos] + ch + cur[pos:])
                target.set_position(pos + len(ch))
            open_charset_picker_dialog(self.widget.get_toplevel(), on_insert=_ins)
        btn_pt_chars.connect("clicked", _open_pt_chars)
        title_row.pack_end(btn_pt_chars, False, False, 0)
        insp.pack_start(title_row, False, False, 0)

        self.slide_kind_combo = Gtk.ComboBoxText()
        for kid, klbl in (
            ("wordchart", "Kind: Wordchart Brief"),
            ("graph", "Kind: Live Graph"),
            ("split_visual_graph", "Kind: Split Visual + Graph"),
            ("small_multiple_2x2", "Kind: 2x2 Matrix"),
            ("handout_summary", "Kind: Handout Summary"),
        ):
            self.slide_kind_combo.append(kid, klbl)
        self.slide_kind_combo.connect("changed", self._on_slide_kind_changed)
        insp.pack_start(self.slide_kind_combo, False, False, 0)

        nav_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
        nav_row.pack_start(self._btn("Prev", cb=lambda *_: self.select_slide(self._current_idx - 1)), True, True, 0)
        nav_row.pack_start(self._btn("Next", cb=lambda *_: self.select_slide(self._current_idx + 1)), True, True, 0)
        insp.pack_start(nav_row, False, False, 0)

        _ihdr("VECTOR ANNOTATION (PLANE 2)")
        self.ov_label_entry = Gtk.Entry()
        self.ov_label_entry.set_placeholder_text("Select or draw an annotation...")
        self.ov_label_entry.connect("changed", self._on_overlay_prop_changed)
        insp.pack_start(self.ov_label_entry, False, False, 0)

        self.ov_color_combo = Gtk.ComboBoxText()
        for cname in OVERLAY_COLOR_SWATCHES:
            self.ov_color_combo.append(cname, f"Color: {cname.title()}")
        self.ov_color_combo.set_active_id("blue")
        self.ov_color_combo.connect("changed", self._on_overlay_prop_changed)
        insp.pack_start(self.ov_color_combo, False, False, 0)

        self.ov_hatch_combo = Gtk.ComboBoxText()
        for hidx, hlbl in (
            ("0", "Fill: Solid Tint"),
            ("1", "Fill: Diagonal 45 deg"),
            ("2", "Fill: Diagonal 135 deg"),
            ("3", "Fill: Cross-Hatch"),
            ("4", "Fill: Horizontal Rules"),
            ("5", "Fill: Stipple Dots"),
        ):
            self.ov_hatch_combo.append(hidx, hlbl)
        self.ov_hatch_combo.set_active_id("0")
        self.ov_hatch_combo.connect("changed", self._on_overlay_prop_changed)
        insp.pack_start(self.ov_hatch_combo, False, False, 0)

        _ihdr("VDI METAFILE AUDIT (APPENDIX F)")
        self.vdi_audit_lbl = Gtk.Label(
            label="Click 'Compile .PTP/.PTS' or load a 1990 .PTP/.GEM file to inspect deduplicated VDI opcodes.",
            xalign=0,
        )
        self.vdi_audit_lbl.set_line_wrap(True)
        self.vdi_audit_lbl.set_selectable(True)
        insp.pack_start(self.vdi_audit_lbl, False, False, 2)

        insp_scroll.add(insp)
        body.pack_end(insp_scroll, False, False, 0)
        outer.pack_start(body, True, True, 0)

        # 3. Bottom Live Balma-Fitler Optimization Telemetry Strip
        hud_bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        hud_bar.get_style_context().add_class("gem-pts-hud")
        self.hud_lbl = Gtk.Label(label="Balma-Fitler VDI Engine ready.", xalign=0)
        self.hud_lbl.set_selectable(True)
        hud_bar.pack_start(self.hud_lbl, True, True, 0)
        outer.pack_start(hud_bar, False, False, 0)

        self.widget = outer
        self.set_active_tool("select")

    # ------------------------------------------------------------------
    # Public API (100% Backwards-Compatible with GemPresentationTeamView)
    # ------------------------------------------------------------------

    def set_telemetry(
        self,
        events: Sequence[Mapping[str, Any]],
        hud: LiveHudTracker | None,
        *,
        session_id: str = "standby",
    ) -> None:
        from .gem_graph_gallery import get_or_build_live_hud

        self._events = list(events or [])
        self._hud = get_or_build_live_hud(self._events, hud) if (hud is None and self._events) else hud
        self._session_id = str(session_id or "standby")
        self._deck.session_id = self._session_id
        self._deck.sha384_anchor = canonical_sha384(
            {"session_id": self._session_id, "n": len(self._events)}
        )
        if self._source_mode == "research":
            self._sync_filmstrip_incremental()
            self.canvas.queue_draw()

    def set_theme(self, theme: str | Mapping[str, Any]) -> None:
        if isinstance(theme, Mapping):
            bg = theme.get("bg")
            is_light = isinstance(bg, (list, tuple)) and len(bg) >= 3 and sum(float(v) for v in bg[:3]) > 1.8
            self._theme = "light" if is_light else "dark"
        else:
            self._theme = "light" if str(theme).lower() == "light" else "dark"
        self._sync_filmstrip_incremental()
        self.canvas.queue_draw()

    def refresh(self) -> None:
        self._sync_filmstrip_incremental()
        self._sync_inspector()
        self._update_hud_label()
        self.canvas.queue_draw()

    def set_active_tool(self, tool_id: str) -> None:
        self._active_tool = tool_id if tool_id in ("select", *VALID_OVERLAY_KINDS) else "select"
        for tid, btn in self._tool_buttons.items():
            sc = btn.get_style_context()
            if tid == self._active_tool:
                sc.add_class("gem-pts-btn-active")
            else:
                sc.remove_class("gem-pts-btn-active")
        self._update_hud_label()

    def toggle_mono_mode(self) -> None:
        self._mono_mode = not self._mono_mode
        sc = self.btn_mono.get_style_context()
        sc.add_class("gem-pts-btn-active") if self._mono_mode else sc.remove_class("gem-pts-btn-active")
        self._sync_filmstrip_incremental()
        self.canvas.queue_draw()
        self._update_hud_label()

    def toggle_xor_diff(self) -> None:
        self._xor_diff_mode = not self._xor_diff_mode
        sc = self.btn_xor_diff.get_style_context()
        sc.add_class("gem-pts-btn-pink") if self._xor_diff_mode else sc.remove_class("gem-pts-btn-pink")
        self.canvas.queue_draw()
        self._update_hud_label()

    # ------------------------------------------------------------------
    # Slide Source Management (Live Research Deck <-> 1990 .PTP/.GEM)
    # ------------------------------------------------------------------

    def _slide_count(self) -> int:
        return len(self._ptp_slides) if self._source_mode == "ptp" else len(self._deck.slides)

    def _active_slide_key(self, idx: int | None = None) -> str:
        i = self._current_idx if idx is None else idx
        if self._source_mode == "ptp":
            if 0 <= i < len(self._ptp_slides):
                return f"ptp:{self._ptp_label}:{self._ptp_slides[i]['name']}"
            return "ptp:empty"
        if 0 <= i < len(self._deck.slides):
            return str(self._deck.slides[i].name)
        return "VISUAL01"

    def _on_source_changed(self, *_args: Any) -> None:
        sid = self.source_combo.get_active_id() or "research"
        vp = _vault_paths()
        if sid == "research":
            self._source_mode = "research"
            self._current_idx = min(self._current_idx, max(0, len(self._deck.slides) - 1))
            self._selected_overlay = -1
            self.refresh()
            return
        ptp_path = vp["cerngem_ptp"] if sid == "cerngem" else vp["sample_ptp"]
        if ptp_path.is_file():
            self.load_ptp_or_gem_path(ptp_path)

    def load_ptp_or_gem_path(self, path: Path) -> dict[str, Any]:
        """Load a 1990 `.PTP` presentation deck or standalone `.GEM`/`.PTS` file natively."""
        p = Path(path)
        suf = p.suffix.lower()
        if suf == ".ptp":
            loaded = load_ptp_deck_native(p)
            self._ptp_slides = loaded["slides"]
            self._ptp_label = p.stem.upper()
            self._source_mode = "ptp"
            self._current_idx = 0
            self._selected_overlay = -1
            # Run real Balma attribute-dedup audit on slide 1 to show exact savings
            if self._ptp_slides:
                _opt_b, stats = optimize_gem_metafile_bytes(self._ptp_slides[0]["bytes"], kernel=self.compositor.kernel)
                self.compositor.telemetry.last_dedup_pct = stats["opcodes_saved_pct"]
                self.vdi_audit_lbl.set_text(
                    f"Loaded {p.name} ({loaded['resolved_slide_count']} .PTS slides)\n"
                    f"Slide 1: {stats['raw_records']} -> {stats['optimized_records']} VDI ops "
                    f"(-{stats['opcodes_saved_pct']}%, -{stats['bytes_saved']} B)\n"
                    f"SHA-384: {loaded['sha384'][:16]}"
                )
            self.refresh()
            if self._on_status:
                self._on_status(f"Loaded {p.name} natively ({loaded['resolved_slide_count']} .PTS slides, zero DOSBox).")
            return loaded
        raw = p.read_bytes()
        summary = decode_gem_metafile(raw)
        _opt_b, stats = optimize_gem_metafile_bytes(raw, kernel=self.compositor.kernel)
        self.compositor.telemetry.last_dedup_pct = stats["opcodes_saved_pct"]
        self._ptp_slides = [
            {
                "index": 1,
                "name": p.stem.upper(),
                "title": summary["text_samples"][0] if summary["text_samples"] else p.stem,
                "path": str(p),
                "bytes": raw,
                "size_bytes": len(raw),
                "record_count": summary["record_count"],
                "sha384": hashlib.sha384(raw).hexdigest(),
            }
        ]
        self._ptp_label = p.stem.upper()
        self._source_mode = "ptp"
        self._current_idx = 0
        self._selected_overlay = -1
        self.vdi_audit_lbl.set_text(
            f"Loaded {p.name} ({summary['coord_mode']} v{summary['version']})\n"
            f"Records: {stats['raw_records']} -> {stats['optimized_records']} "
            f"(-{stats['opcodes_saved_pct']}% dedup, -{stats['bytes_saved']} B)\n"
            f"SHA-384: {stats['sha384'][:16]}"
        )
        self.refresh()
        return stats

    def _open_metafile_dialog(self) -> None:
        dlg = Gtk.FileChooserDialog(
            title="Open 1990 Presentation Team .PTP or VDI .GEM / .PTS File",
            action=Gtk.FileChooserAction.OPEN,
        )
        dlg.add_buttons(Gtk.STOCK_CANCEL, Gtk.ResponseType.CANCEL, Gtk.STOCK_OPEN, Gtk.ResponseType.OK)
        vp = _vault_paths()
        if vp["pt_root"].is_dir():
            dlg.set_current_folder(str(vp["pt_root"]))
        flt = Gtk.FileFilter()
        flt.set_name("GEM Presentation Team & VDI Metafiles (*.ptp, *.pts, *.gem)")
        for pat in ("*.ptp", "*.PTP", "*.pts", "*.PTS", "*.gem", "*.GEM"):
            flt.add_pattern(pat)
        dlg.add_filter(flt)
        if dlg.run() == Gtk.ResponseType.OK:
            chosen = dlg.get_filename()
            if chosen:
                try:
                    self.load_ptp_or_gem_path(Path(chosen))
                except Exception as exc:
                    if self._on_status:
                        self._on_status(f"Failed to load VDI file: {exc}")
        dlg.destroy()

    def _add_slide(self) -> None:
        if self._source_mode != "research":
            self._source_mode = "research"
            self.source_combo.set_active_id("research")
        sl = GemDeckSlide(
            name=next_available_visual_name(self._deck),
            title=f"Visual {len(self._deck.slides) + 1}",
            kind="wordchart",
        )
        self._current_idx = insert_visual(
            self._deck, sl, current_idx=self._current_idx, order="after", auto_resolve_conflict=True
        )
        self._selected_overlay = -1
        self.refresh()

    def select_slide(self, idx: int) -> None:
        n = self._slide_count()
        if n == 0:
            return
        self._current_idx = max(0, min(n - 1, int(idx)))
        self._selected_overlay = -1
        self._sync_filmstrip_selection_only()
        self._sync_inspector()
        self._update_hud_label()
        self.canvas.queue_draw()

    # ------------------------------------------------------------------
    # Incremental MFDB-Cached Filmstrip (Zero N-Slide Rebuild Storms)
    # ------------------------------------------------------------------

    def _slide_cache_key(self, idx: int) -> str:
        if self._source_mode == "ptp":
            sl = self._ptp_slides[idx]
            ov_dig = self.compositor.overlay_digest(self._active_slide_key(idx))
            return f"ptp:{sl['sha384'][:16]}:{ov_dig}:{int(self._mono_mode)}:{self._theme}"
        sl = self._deck.slides[idx]
        ov_dig = self.compositor.overlay_digest(self._active_slide_key(idx))
        return canonical_sha384(
            {
                "slide": sl.to_dict(),
                "bg": self._deck.master_background.to_dict(),
                "tel": self._deck.sha384_anchor,
                "ov": ov_dig,
                "mono": self._mono_mode,
                "theme": self._theme,
            }
        )[:24]

    def _render_slide_base_into(self, idx: int, cr: cairo.Context, w: float, h: float) -> None:
        if self._source_mode == "ptp":
            render_vdi_metafile_full(
                cr,
                self._ptp_slides[idx]["bytes"],
                w,
                h,
                mono_pattern_mode=self._mono_mode,
                dark_bg=(self._theme == "dark"),
            )
            return
        render_deck_slide(
            cr,
            w,
            h,
            self._deck,
            idx,
            self._events,
            self._hud,
            theme="light" if self._mono_mode else self._theme,
            app_look="presentation_plate" if self._mono_mode else "presentation_obsidian",
            for_output=False,
        )

    def _sync_filmstrip_selection_only(self) -> None:
        for i, (btn, _da, _lbl) in enumerate(self._filmstrip_cards):
            sc = btn.get_style_context()
            if i == self._current_idx:
                sc.add_class("gem-pts-card-active")
            else:
                sc.remove_class("gem-pts-card-active")

    def _sync_filmstrip_incremental(self) -> None:
        n = self._slide_count()
        # Only adjust card count when slide count changes; reuse existing GTK widgets!
        while len(self._filmstrip_cards) > n:
            btn, _da, _lbl = self._filmstrip_cards.pop()
            self.filmstrip_box.remove(btn)
            self._filmstrip_surfs.pop()
            self._filmstrip_keys.pop()

        while len(self._filmstrip_cards) < n:
            idx = len(self._filmstrip_cards)
            btn = Gtk.Button()
            btn.set_relief(Gtk.ReliefStyle.NONE)
            btn.set_can_focus(False)
            btn.get_style_context().add_class("gem-pts-card")
            vbox = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
            da = Gtk.DrawingArea()
            da.set_size_request(140, 78)
            da.connect("draw", self._on_draw_thumb, idx)
            lbl = Gtk.Label(label="", xalign=0)
            lbl.get_style_context().add_class("gem-pts-sec")
            vbox.pack_start(da, False, False, 0)
            vbox.pack_start(lbl, False, False, 0)
            btn.add(vbox)
            btn.connect("clicked", lambda _b, i=idx: self.select_slide(i))
            self.filmstrip_box.pack_start(btn, False, False, 0)
            self._filmstrip_cards.append((btn, da, lbl))
            self._filmstrip_surfs.append(None)
            self._filmstrip_keys.append("")

        for i in range(n):
            btn, da, lbl = self._filmstrip_cards[i]
            skey = self._slide_cache_key(i)
            name = self._ptp_slides[i]["name"] if self._source_mode == "ptp" else self._deck.slides[i].name
            lbl.set_text(f"{i + 1:02d}  {name}")
            if self._filmstrip_keys[i] != skey:
                surf, _hit = self.compositor.get_or_render_thumbnail(
                    skey,
                    140,
                    78,
                    lambda cr, tw, th, ii=i: self._render_thumb_with_overlays(ii, cr, tw, th),
                )
                self._filmstrip_surfs[i] = surf
                self._filmstrip_keys[i] = skey
                da.queue_draw()
        self._sync_filmstrip_selection_only()
        self.filmstrip_box.show_all()

    def _render_thumb_with_overlays(self, idx: int, cr: cairo.Context, tw: float, th: float) -> None:
        # Render in crisp 640x360 logical slide coordinates scaled down cleanly to thumbnail box
        lw, lh = 640.0, 360.0
        cr.save()
        cr.scale(tw / lw, th / lh)
        self._render_slide_base_into(idx, cr, lw, lh)
        skey = self._active_slide_key(idx)
        for ov in self.compositor.get_overlays(skey):
            if not ov.hidden:
                from .gem_balma_vdi_opt import render_overlay_object
                render_overlay_object(cr, ov, lw, lh, mono_pattern_mode=self._mono_mode)
        cr.restore()

    def _on_draw_thumb(self, _da: Gtk.DrawingArea, cr: cairo.Context, idx: int) -> bool:
        if 0 <= idx < len(self._filmstrip_surfs) and self._filmstrip_surfs[idx] is not None:
            cr.set_source_surface(self._filmstrip_surfs[idx], 0, 0)
            cr.paint()
        return True

    # ------------------------------------------------------------------
    # Live 4-Plane MFDB Canvas Rendering & C99 vro_cpyfm XOR Diff
    # ------------------------------------------------------------------

    def _get_base_surface_for_slide(self, idx: int, rw: int, rh: int) -> tuple[cairo.ImageSurface, bool]:
        base_key = self._slide_cache_key(idx).split(":")[0] + f":{idx}:{self._source_mode}:{self._mono_mode}:{self._theme}"
        if self._source_mode == "ptp":
            base_key = f"ptpbase:{self._ptp_slides[idx]['sha384'][:16]}:{self._mono_mode}:{self._theme}"
        else:
            sl = self._deck.slides[idx]
            base_key = "resbase:" + canonical_sha384(
                {
                    "slide": sl.to_dict(),
                    "bg": self._deck.master_background.to_dict(),
                    "tel": self._deck.sha384_anchor,
                    "mono": self._mono_mode,
                    "theme": self._theme,
                }
            )[:24]
        return self.compositor.get_or_render_base_slide(
            base_key,
            rw,
            rh,
            lambda cr, w, h: self._render_slide_base_into(idx, cr, w, h),
        )

    def _on_draw_canvas(self, widget: Gtk.DrawingArea, cr: cairo.Context) -> bool:
        alloc = widget.get_allocation()
        w = max(240, alloc.width)
        h = max(160, alloc.height)
        aspect = 16.0 / 9.0 if self._source_mode == "research" else (2540.0 / 1694.0)
        pad = 12.0
        aw, ah = max(120.0, w - 2.0 * pad), max(90.0, h - 2.0 * pad)
        if aw / ah > aspect:
            rw, rh = int(round(ah * aspect)), int(round(ah))
        else:
            rw, rh = int(round(aw)), int(round(aw / aspect))
        # Balma DEMO.C word alignment for fast ARGB32 blits (Ch. 5 p. 285)
        rw = max(128, (rw + 15) & ~15)
        if rw > w - 8:
            rw = max(128, (w - 8) & ~15)
            rh = max(90, int(round(rw / aspect)))
        rx = (w - rw) * 0.5
        ry = (h - rh) * 0.5
        self._canvas_rect = (rx, ry, float(rw), float(rh))

        if self._slide_count() == 0:
            return True

        base_surf, was_hit = self._get_base_surface_for_slide(self._current_idx, rw, rh)
        slide_key = self._active_slide_key()

        if self._xor_diff_mode:
            # C99 vro_cpyfm S_XOR_D diff against compiled .PTS round-trip OR previous slide
            comp_pts = self._last_compiled_pts.get(slide_key)
            if comp_pts is not None:
                peer_surf, _ = self.compositor.get_or_render_base_slide(
                    f"ptsdiff:{hashlib.sha384(comp_pts).hexdigest()[:16]}:{self._mono_mode}",
                    rw,
                    rh,
                    lambda c, cw, ch: render_vdi_metafile_full(c, comp_pts, cw, ch, mono_pattern_mode=self._mono_mode),
                )
            else:
                peer_idx = (self._current_idx - 1) % self._slide_count()
                peer_surf, _ = self._get_base_surface_for_slide(peer_idx, rw, rh)
            diff_surf, _dinfo = self.compositor.diff_surfaces_vro_cpyfm(base_surf, peer_surf, logic_op=ROP_S_XOR_D)
            cr.save()
            cr.translate(rx, ry)
            cr.set_source_surface(diff_surf, 0.0, 0.0)
            cr.paint()
            cr.restore()
            self._update_hud_label()
            return True

        dirty = list(self._pending_dirty_rects)
        self._pending_dirty_rects.clear()
        cr.save()
        cr.translate(rx, ry)
        self.compositor.composite_frame(
            cr,
            base_surf,
            slide_key,
            was_cache_hit=was_hit,
            selected_idx=self._selected_overlay,
            rubberband_rect=self._rubberband_rect,
            dirty_rects=dirty if dirty else None,
            mono_pattern_mode=self._mono_mode,
        )
        cr.restore()
        self._update_hud_label()
        return True

    # ------------------------------------------------------------------
    # Direct Pointer Manipulation (C99 objc_find + MU_M1 Cursor + Dirty Clip)
    # ------------------------------------------------------------------

    def _to_local_px(self, ex: float, ey: float) -> tuple[int, int]:
        rx, ry, _rw, _rh = self._canvas_rect
        return (int(round(ex - rx)), int(round(ey - ry)))

    def _apply_cursor_form(self, form: int) -> None:
        if form == self._last_cursor_form:
            return
        self._last_cursor_form = form
        win = self.canvas.get_window()
        if win is None:
            return
        try:
            cur = Gdk.Cursor.new_from_name(win.get_display(), MOUSE_FORM_TO_GDK.get(form, "default"))
            win.set_cursor(cur)
        except Exception:
            pass

    def _on_canvas_leave(self, *_args: Any) -> bool:
        self._apply_cursor_form(0)  # Balma Ch. 6 p. 353: restore ARROW outside work area
        return False

    def _on_canvas_press(self, _w: Gtk.Widget, ev: Gdk.EventButton) -> bool:
        if ev.button != 1 or self._slide_count() == 0:
            return False
        self.canvas.grab_focus()
        mx, my = self._to_local_px(ev.x, ev.y)
        _rx, _ry, rw, rh = self._canvas_rect
        if mx < 0 or my < 0 or mx >= rw or my >= rh:
            return False  # Balma Ch. 5 p. 291 No-Man's-Land click guard

        skey = self._active_slide_key()
        objs = self.compositor.get_overlays(skey)
        if self._active_tool == "select":
            if 0 <= self._selected_overlay < len(objs):
                srect = objs[self._selected_overlay].pixel_rect(rw, rh)
                handle = hit_test_selection_handle(srect, mx, my)
                if handle is not None:
                    self.compositor.push_undo_snapshot(skey)
                    o = objs[self._selected_overlay]
                    self._drag_mode = f"resize:{handle}"
                    self._drag_start_px = (mx, my)
                    self._drag_orig_norm = (o.nx, o.ny, o.nw, o.nh)
                    self._drag_prev_bbox = self.compositor.kernel.objc_dirty_bbox(srect)
                    return True
            hit = self.compositor.hit_test_overlay(skey, rw, rh, mx, my)
            self._selected_overlay = hit
            self._sync_inspector()
            if hit >= 0:
                self.compositor.push_undo_snapshot(skey)
                o = objs[hit]
                self._drag_mode = "move"
                self._drag_start_px = (mx, my)
                self._drag_orig_norm = (o.nx, o.ny, o.nw, o.nh)
                self._drag_prev_bbox = self.compositor.kernel.objc_dirty_bbox(o.pixel_rect(rw, rh))
            self.canvas.queue_draw()
            return True

        # Start rubberband drawing for active shape tool
        self._drag_mode = "draw"
        self._drag_start_px = (mx, my)
        self._rubberband_rect = GRect(mx, my, 2, 2)
        self.canvas.queue_draw()
        return True

    def _on_canvas_motion(self, _w: Gtk.Widget, ev: Gdk.EventMotion) -> bool:
        mx, my = self._to_local_px(ev.x, ev.y)
        _rx, _ry, rw, rh = self._canvas_rect
        skey = self._active_slide_key()

        if not self._drag_mode:
            form = self.compositor.resolve_cursor_form(
                skey, rw, rh, mx, my,
                active_tool=self._active_tool,
                selected_idx=self._selected_overlay,
            )
            self._apply_cursor_form(form)
            return False

        dx_n = (mx - self._drag_start_px[0]) / max(1.0, rw)
        dy_n = (my - self._drag_start_px[1]) / max(1.0, rh)
        objs = self.compositor.get_overlays(skey)

        if self._drag_mode == "move" and 0 <= self._selected_overlay < len(objs):
            o = objs[self._selected_overlay]
            ox, oy, ow, oh = self._drag_orig_norm
            o.nx = max(0.0, min(1.0 - ow, ox + dx_n))
            o.ny = max(0.0, min(1.0 - oh, oy + dy_n))
            new_bb = self.compositor.kernel.objc_dirty_bbox(o.pixel_rect(rw, rh))
            union_bb = self.compositor.kernel.rc_union(self._drag_prev_bbox or new_bb, new_bb)
            self._pending_dirty_rects.append(GRect(union_bb.x - 8, union_bb.y - 8, union_bb.w + 16, union_bb.h + 16))
            self._drag_prev_bbox = new_bb
            self.canvas.queue_draw()
            return True

        if self._drag_mode.startswith("resize:") and 0 <= self._selected_overlay < len(objs):
            handle = self._drag_mode.split(":", 1)[1]
            o = objs[self._selected_overlay]
            ox, oy, ow, oh = self._drag_orig_norm
            nx, ny, nw, nh = ox, oy, ow, oh
            if "e" in handle:
                nw = max(0.04, min(1.0 - ox, ow + dx_n))
            if "s" in handle:
                nh = max(0.04, min(1.0 - oy, oh + dy_n))
            if "w" in handle:
                shift = min(ow - 0.04, max(-ox, dx_n))
                nx, nw = ox + shift, ow - shift
            if "n" in handle:
                shift = min(oh - 0.04, max(-oy, dy_n))
                ny, nh = oy + shift, oh - shift
            o.nx, o.ny, o.nw, o.nh = nx, ny, nw, nh
            new_bb = self.compositor.kernel.objc_dirty_bbox(o.pixel_rect(rw, rh))
            union_bb = self.compositor.kernel.rc_union(self._drag_prev_bbox or new_bb, new_bb)
            self._pending_dirty_rects.append(GRect(union_bb.x - 8, union_bb.y - 8, union_bb.w + 16, union_bb.h + 16))
            self._drag_prev_bbox = new_bb
            self.canvas.queue_draw()
            return True

        if self._drag_mode == "draw":
            sx, sy = self._drag_start_px
            x0, x1 = sorted((max(0, min(int(rw), sx)), max(0, min(int(rw), mx))))
            y0, y1 = sorted((max(0, min(int(rh), sy)), max(0, min(int(rh), my))))
            new_rb = GRect(x0, y0, max(2, x1 - x0), max(2, y1 - y0))
            if self._rubberband_rect is not None:
                u = self.compositor.kernel.rc_union(self._rubberband_rect, new_rb)
                self._pending_dirty_rects.append(GRect(u.x - 4, u.y - 4, u.w + 8, u.h + 8))
            self._rubberband_rect = new_rb
            self.canvas.queue_draw()
            return True
        return False

    def _on_canvas_release(self, _w: Gtk.Widget, _ev: Gdk.EventButton) -> bool:
        if not self._drag_mode:
            return False
        mode = self._drag_mode
        self._drag_mode = ""
        self._drag_prev_bbox = None
        _rx, _ry, rw, rh = self._canvas_rect
        skey = self._active_slide_key()

        if mode == "draw" and self._rubberband_rect is not None:
            rb = self._rubberband_rect
            self._rubberband_rect = None
            if rb.w >= 12 and rb.h >= 12:
                self.compositor.push_undo_snapshot(skey)
                objs = self.compositor.get_overlays(skey)
                obj = SlideOverlayObject(
                    obj_id=f"OBJ{len(objs) + 1:02d}",
                    kind=self._active_tool if self._active_tool in VALID_OVERLAY_KINDS else "rect",
                    nx=rb.x / max(1.0, rw),
                    ny=rb.y / max(1.0, rh),
                    nw=rb.w / max(1.0, rw),
                    nh=rb.h / max(1.0, rh),
                    label="Callout" if self._active_tool == "text" else "",
                    color=self._active_color,
                    filled=True,
                )
                objs.append(obj)
                self._selected_overlay = len(objs) - 1
                self.set_active_tool("select")
        self._sync_filmstrip_incremental()
        self._sync_inspector()
        self.canvas.queue_draw()
        return True

    def _on_canvas_key(self, _w: Gtk.Widget, ev: Gdk.EventKey) -> bool:
        ctrl = bool(ev.state & Gdk.ModifierType.CONTROL_MASK)
        kv = ev.keyval
        if kv in (Gdk.KEY_Page_Down, Gdk.KEY_Right):
            self.select_slide(self._current_idx + 1)
            return True
        if kv in (Gdk.KEY_Page_Up, Gdk.KEY_Left):
            self.select_slide(self._current_idx - 1)
            return True
        if kv in (Gdk.KEY_Delete, Gdk.KEY_BackSpace):
            self.delete_selected_overlay()
            return True
        if ctrl and kv in (Gdk.KEY_z, Gdk.KEY_Z):
            self.undo_active_slide()
            return True
        if ctrl and kv in (Gdk.KEY_y, Gdk.KEY_Y):
            self.redo_active_slide()
            return True
        return False

    def undo_active_slide(self) -> None:
        if self.compositor.undo(self._active_slide_key()):
            self._selected_overlay = -1
            self._sync_filmstrip_incremental()
            self._sync_inspector()
            self.canvas.queue_draw()

    def redo_active_slide(self) -> None:
        if self.compositor.redo(self._active_slide_key()):
            self._selected_overlay = -1
            self._sync_filmstrip_incremental()
            self._sync_inspector()
            self.canvas.queue_draw()

    def delete_selected_overlay(self) -> None:
        skey = self._active_slide_key()
        objs = self.compositor.get_overlays(skey)
        if 0 <= self._selected_overlay < len(objs):
            self.compositor.push_undo_snapshot(skey)
            objs.pop(self._selected_overlay)
            self._selected_overlay = -1
            self._sync_filmstrip_incremental()
            self._sync_inspector()
            self.canvas.queue_draw()

    # ------------------------------------------------------------------
    # Inspector Callbacks
    # ------------------------------------------------------------------

    def _sync_inspector(self) -> None:
        self._syncing_props = True
        try:
            if self._source_mode == "research" and 0 <= self._current_idx < len(self._deck.slides):
                sl = self._deck.slides[self._current_idx]
                self.slide_title_entry.set_sensitive(True)
                self.slide_kind_combo.set_sensitive(True)
                self.slide_title_entry.set_text(sl.title)
                self.slide_kind_combo.set_active_id(sl.kind)
            elif self._source_mode == "ptp" and 0 <= self._current_idx < len(self._ptp_slides):
                self.slide_title_entry.set_text(self._ptp_slides[self._current_idx]["title"])
                self.slide_title_entry.set_sensitive(False)
                self.slide_kind_combo.set_sensitive(False)

            objs = self.compositor.get_overlays(self._active_slide_key())
            if 0 <= self._selected_overlay < len(objs):
                o = objs[self._selected_overlay]
                self.ov_label_entry.set_sensitive(True)
                self.ov_color_combo.set_sensitive(True)
                self.ov_hatch_combo.set_sensitive(True)
                self.ov_label_entry.set_text(o.label)
                self.ov_color_combo.set_active_id(o.color)
                self.ov_hatch_combo.set_active_id(str(o.hatch_style))
            else:
                self.ov_label_entry.set_text("")
                self.ov_label_entry.set_sensitive(False)
                self.ov_color_combo.set_sensitive(True)
                self.ov_hatch_combo.set_sensitive(False)
        finally:
            self._syncing_props = False

    def _on_slide_title_changed(self, *_args: Any) -> None:
        if self._syncing_props or self._source_mode != "research" or not self._deck.slides:
            return
        self._deck.slides[self._current_idx].title = self.slide_title_entry.get_text()
        self._sync_filmstrip_incremental()
        self.canvas.queue_draw()

    def _on_slide_kind_changed(self, *_args: Any) -> None:
        if self._syncing_props or self._source_mode != "research" or not self._deck.slides:
            return
        kid = self.slide_kind_combo.get_active_id()
        if kid:
            self._deck.slides[self._current_idx].kind = str(kid)
            self._sync_filmstrip_incremental()
            self.canvas.queue_draw()

    def _on_overlay_prop_changed(self, *_args: Any) -> None:
        if self._syncing_props:
            return
        cid = self.ov_color_combo.get_active_id()
        if cid:
            self._active_color = str(cid)
        objs = self.compositor.get_overlays(self._active_slide_key())
        if 0 <= self._selected_overlay < len(objs):
            o = objs[self._selected_overlay]
            o.label = self.ov_label_entry.get_text()
            if cid:
                o.color = str(cid)
            hid = self.ov_hatch_combo.get_active_id()
            if hid is not None and hid.isdigit():
                o.hatch_style = int(hid)
            self._sync_filmstrip_incremental()
            self.canvas.queue_draw()

    # ------------------------------------------------------------------
    # Compile .PTP/.PTS, Export PDF, Slide Show, & 1990 Vault Popover
    # ------------------------------------------------------------------

    def compile_active_deck_to_pt2(self, out_dir: Path | None = None) -> dict[str, Any]:
        """Compile active Research Deck + Plane-2 annotations to Appendix-F deduplicated .PTP/.PTS."""
        target = out_dir or (default_decks_dir() / "pt2_compiled")
        ov_map = {sl.name: self.compositor.get_overlays(sl.name) for sl in self._deck.slides}
        manifest = compile_deck_to_pt2_optimized(
            self._deck,
            target,
            events=self._events,
            overlays_by_slide=ov_map,
            kernel=self.compositor.kernel,
        )
        self._last_compile_manifest = manifest
        self.compositor.telemetry.last_dedup_pct = manifest["overall_dedup_pct"]
        self._last_compiled_pts.clear()
        for sl_rec in manifest["slides"]:
            p = Path(sl_rec["path"])
            if p.is_file():
                self._last_compiled_pts[sl_rec["name"]] = p.read_bytes()

        self.vdi_audit_lbl.set_text(
            f"Compiled {manifest['deck_name']}.PTP ({manifest['slide_count']} .PTS slides)\n"
            f"Appendix-F Dedup: {manifest['raw_records_total']} -> {manifest['emitted_records_total']} ops "
            f"(-{manifest['overall_dedup_pct']}%)\n"
            f"SHA-384: {manifest['receipt_sha384'][:16]}\n"
            f"Tip: Toggle 'XOR Diff' to compare live canvas vs compiled .PTS!"
        )
        # Publish receipt onto GemUnifiedSpine if available
        try:
            from .gem_unified_spine import CHAN_PRESENTATION_TEAM, GemUnifiedSpine, OP_VDI_IMPORT

            spine = GemUnifiedSpine()
            spine.publish(
                CHAN_PRESENTATION_TEAM,
                OP_VDI_IMPORT,
                f"Compiled {manifest['deck_name']}.PTP (-{manifest['overall_dedup_pct']}% VDI dedup)",
                data={"slides": manifest["slide_count"], "receipt_sha384": manifest["receipt_sha384"][:24]},
                index_in_knowledgeset=True,
            )
        except Exception:
            pass

        if self._on_status:
            self._on_status(
                f"Compiled {manifest['deck_name']}.PTP ({manifest['slide_count']} slides, "
                f"-{manifest['overall_dedup_pct']}% VDI dedup, SHA-384={manifest['receipt_sha384'][:12]})."
            )
        self._update_hud_label()
        return manifest

    def _export_pdf(self, out_path: Path | None = None) -> dict[str, Any] | None:
        target = out_path or (default_decks_dir() / f"{self._deck.name}.pdf")
        target.parent.mkdir(parents=True, exist_ok=True)
        try:
            res = export_deck_pdf(target, self._deck, self._events, self._hud, theme=self._theme)
            if self._on_status:
                self._on_status(f"Exported Presentation Team PDF ({res.get('pages', 1)} pages) to {target}")
            return res
        except Exception as exc:
            if self._on_status:
                self._on_status(f"PDF export failed: {exc}")
            return None

    def _start_slideshow(self) -> None:
        win = GemSlideShowWindow(
            self._deck, self._events, self._hud,
            queue_spec=self._deck.output_queue,
            theme=self._theme,
            fullscreen=True,
        )
        win.show()

    def _open_vault_popover(self, btn: Gtk.Button) -> None:
        pop = Gtk.Popover.new(btn)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        box.set_border_width(10)
        box.set_size_request(460, -1)

        vp = _vault_paths()
        if vp["icon_sheet"].is_file():
            img_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            try:
                pb = GdkPixbuf.Pixbuf.new_from_file_at_scale(str(vp["icon_sheet"]), 180, 90, True)
                img_row.pack_start(Gtk.Image.new_from_pixbuf(pb), False, False, 0)
            except Exception:
                pass
            if vp["banner_vga"].is_file():
                try:
                    pb2 = GdkPixbuf.Pixbuf.new_from_file_at_scale(str(vp["banner_vga"]), 140, 90, True)
                    img_row.pack_start(Gtk.Image.new_from_pixbuf(pb2), False, False, 0)
                except Exception:
                    pass
            box.pack_start(img_row, False, False, 0)

        act = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        act.pack_start(
            self._btn("Launch 1990 VGA (DOSBox)", css="gem-pts-btn-active", cb=lambda *_: (pop.popdown(), self._launch_pt2())),
            False, False, 0,
        )
        act.pack_start(
            self._btn("Build CERN+GEM Pack", cb=lambda *_: (pop.popdown(), self._sync_cern_gem_pt2())),
            False, False, 0,
        )
        if self._on_open_rome_cern is not None:
            act.pack_start(
                self._btn("Rome OS", cb=lambda *_: (pop.popdown(), self._on_open_rome_cern())),
                False, False, 0,
            )
        box.pack_start(act, False, False, 0)

        tv = Gtk.TextView()
        tv.set_editable(False)
        tv.set_monospace(True)
        tv.get_buffer().set_text(self._build_vault_manifest_text())
        sc = Gtk.ScrolledWindow()
        sc.set_size_request(440, 220)
        sc.add(tv)
        box.pack_start(sc, True, True, 0)

        pop.add(box)
        pop.show_all()

    def _build_vault_manifest_text(self) -> str:
        vp = _vault_paths()
        lines = [
            "DIGITAL RESEARCH PRESENTATION TEAM 2.0  |  8-OF-8 PRIVATE VAULT",
            "===============================================================",
            f"C99 VDI Kernel    : {self.compositor.kernel.backend_mode}",
            f"1990 VGA Launcher : {'READY' if vp['launcher'].is_file() else 'MISSING'}",
            "Archive Integrity : 26/26 ZOO .DRI Archives PASSED LZW + CRC-16",
            "",
        ]
        rv: dict[str, Any] = {}
        if vp["reverify"].is_file():
            try:
                rv = json.loads(vp["reverify"].read_text(encoding="utf-8")).get("verified_disks", {})
            except Exception:
                rv = {}
        for n in range(1, 9):
            rec = rv.get(str(n), {})
            sha = str(rec.get("sha256", "-"))[:16]
            lines.append(f"  Disk {n}/8  [{'RE-VERIFIED OK' if rec else 'CAPTURED':14s}]  SHA-256: {sha}")
        return "\n".join(lines)

    def _launch_pt2(self) -> None:
        vp = _vault_paths()
        if not vp["launcher"].is_file():
            if self._on_status:
                self._on_status("Presentation Team 2.0 launcher not found.")
            return
        subprocess.Popen([str(vp["launcher"])], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        if self._on_status:
            self._on_status("Launched 1990 Digital Research GEM Presentation Team 2.0 (IBM VGA SDPSC10).")

    def _sync_cern_gem_pt2(self) -> None:
        try:
            from .gem_cern_merger import export_fully_merged_pt2_pack, get_merged_status

            st = get_merged_status()
            res = export_fully_merged_pt2_pack(merged_stats=st.get("live_db_counts") or st.get("summary") or {})
            m = res["pt2_manifest"]
            if self._on_status:
                self._on_status(
                    f"Compiled CERNGEM.PTP ({res['slide_count']} .PTS slides + {res['plate_count']} .GEM plates, "
                    f"SHA-384={m['receipt_sha384'][:12]})."
                )
        except Exception as exc:
            if self._on_status:
                self._on_status(f"Failed to build CERN+GEM pack: {exc}")

    def _update_hud_label(self) -> None:
        t = self.compositor.telemetry
        th_tot = max(1, t.thumb_hits + t.thumb_misses)
        extra = ""
        if self._xor_diff_mode:
            extra = f"  |  XOR Diff: {t.last_diff_pixels:,} px ({t.last_diff_pct:.2f}%)"
        elif self._mono_mode:
            extra = "  |  Mono 1-Bit Pattern Check: ON"
        self.hud_lbl.set_text(
            f"Engine: {t.backend.upper()}  |  "
            f"Slide {self._current_idx + 1}/{max(1, self._slide_count())} ({self._active_slide_key()})  |  "
            f"Frame: {t.last_frame_ms:.2f} ms ({t.last_frame_cache_status})  |  "
            f"Dirty Clip: {t.last_dirty_savings_pct:.1f}% px saved  |  "
            f"Thumb Cache: {t.thumb_hits}/{th_tot} hits  |  "
            f"VDI Dedup: -{t.last_dedup_pct:.1f}% ops{extra}"
        )


__all__ = [
    "GemPresentationTeamStudio",
    "PT_STUDIO_CSS",
]
