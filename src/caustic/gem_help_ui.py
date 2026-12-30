"""Native GTK3 GEM Desktop Guide (`com.nuclide.gem.help`) UI.

Clean-room Ubuntu Desktop Guide (GNOME Help / Yelp) style documentation viewer for GEM:
  - Native HeaderBar / Toolbar with Back, Forward, Home, Bookmarks, Search, and Menu
  - Landing Hub: Hero emblem + 2x2 Featured Quick-Start Banner Cards + 5x2 Category Cards + About bar
  - Two-Panel Selector on Topic pages: collapsible left Guide Tree + centered 62-74ch Topic Reader
  - Instant < 50 ms SQLite FTS5 Search with topic-type filters, highlighted snippets, and zero-results recovery
  - Strict GEM theme-neutral GTK3 CSS contract (zero `background-color`, zero opaque surface hex, zero U+2014)
"""
from __future__ import annotations

from html import escape as _html_escape
from pathlib import Path
import re
import signal
from typing import Any, Callable

from .gem_help import (
    HELP_APP_ID,
    HelpCategory,
    HelpKnowledgeBase,
    HelpSearchHit,
    HelpSearchResult,
    HelpSection,
    HelpTopic,
    audit_help_corpus,
    format_help_uri,
    load_help_state,
    parse_help_uri,
    save_help_state,
)
from .help_icon import (
    render_category_icon_surface,
    render_gem_help_icon_pixbuf,
    render_gem_help_icon_surface,
)

# Strictly theme-neutral GTK3 CSS: zero `background-color`, zero hardcoded opaque surfaces.
GEM_HELP_CSS: str = """
.gem-help-toolbar {
    padding: 6px 10px;
    border-bottom: 1px solid alpha(@theme_fg_color, 0.12);
    background: alpha(@theme_fg_color, 0.025);
}
.gem-help-nav-btn {
    min-width: 32px;
    min-height: 30px;
    padding: 3px 8px;
    border-radius: 7px;
    border: 1px solid alpha(@theme_fg_color, 0.12);
    background: alpha(@theme_fg_color, 0.04);
    background-image: none;
    box-shadow: none;
}
.gem-help-nav-btn:hover {
    background: alpha(@theme_fg_color, 0.10);
    border-color: alpha(#60A5FA, 0.45);
}
.gem-help-nav-btn:focus {
    border-color: #60A5FA;
}
.gem-help-header-title {
    font-size: 13.5px;
    font-weight: 700;
}
.gem-help-hero-title {
    font-size: 26px;
    font-weight: 400;
    letter-spacing: 0.01em;
}
.gem-help-featured-card {
    padding: 0px;
    border-radius: 8px;
    border: 1px solid alpha(@theme_fg_color, 0.18);
    background: alpha(@theme_fg_color, 0.032);
    background-image: none;
    box-shadow: none;
}
.gem-help-featured-card-blue {
    border-top: 5px solid #3B82F6;
}
.gem-help-featured-card-pink {
    border-top: 5px solid #EC4899;
}
.gem-help-featured-card:hover {
    background: alpha(@theme_fg_color, 0.075);
    border-color: alpha(#60A5FA, 0.55);
}
.gem-help-featured-card-pink:hover {
    border-color: alpha(#F472B6, 0.62);
}
.gem-help-featured-card:focus {
    border-color: #60A5FA;
}
.gem-help-featured-inner {
    padding: 10px 15px 11px 15px;
}
.gem-help-cat-card {
    padding: 0px;
    border-radius: 8px;
    border: 1px solid alpha(@theme_fg_color, 0.18);
    background: alpha(@theme_fg_color, 0.032);
    background-image: none;
    box-shadow: none;
}
.gem-help-cat-card:hover {
    background: alpha(@theme_fg_color, 0.075);
    border-color: alpha(#60A5FA, 0.55);
}
.gem-help-cat-card-pink:hover {
    border-color: alpha(#F472B6, 0.60);
}
.gem-help-cat-card:focus {
    border-color: #60A5FA;
}
.gem-help-cat-icon-well {
    min-width: 60px;
    padding: 9px 10px;
    border-right: 1px solid alpha(@theme_fg_color, 0.10);
    background: alpha(@theme_fg_color, 0.055);
    border-top-left-radius: 7px;
    border-bottom-left-radius: 7px;
}
.gem-help-cat-body {
    padding: 9px 13px 10px 13px;
}
.gem-help-card-title {
    font-size: 14.5px;
    font-weight: 700;
}
.gem-help-card-desc {
    font-size: 12.5px;
    opacity: 0.78;
}
.gem-help-about-bar {
    padding: 10px 14px;
    border-top: 1px solid alpha(@theme_fg_color, 0.12);
    background: alpha(@theme_fg_color, 0.028);
}
.gem-help-about-btn {
    padding: 4px 18px;
    border-radius: 6px;
    border: none;
    background: transparent;
    background-image: none;
    box-shadow: none;
    font-size: 12.5px;
    font-weight: 600;
    opacity: 0.80;
}
.gem-help-about-btn:hover {
    opacity: 1.0;
    background: alpha(@theme_fg_color, 0.08);
}
.gem-help-search-strip {
    padding: 8px 14px;
    border-bottom: 1px solid alpha(@theme_fg_color, 0.12);
    background: alpha(@theme_fg_color, 0.04);
}
.gem-help-search-entry {
    min-height: 34px;
    border-radius: 8px;
    padding: 4px 12px;
    border: 1px solid alpha(@theme_fg_color, 0.18);
    background: alpha(@theme_fg_color, 0.05);
    background-image: none;
    box-shadow: none;
    font-size: 13.5px;
}
.gem-help-search-entry:focus {
    border-color: #60A5FA;
}
.gem-help-filter-chip {
    padding: 3px 10px;
    min-height: 26px;
    border-radius: 999px;
    border: 1px solid alpha(@theme_fg_color, 0.16);
    background: alpha(@theme_fg_color, 0.03);
    background-image: none;
    box-shadow: none;
    font-size: 11.5px;
    font-weight: 600;
}
.gem-help-filter-chip:hover {
    background: alpha(@theme_fg_color, 0.09);
}
.gem-help-filter-chip-active {
    border-color: #3B82F6;
    background: alpha(#3B82F6, 0.22);
}
.gem-help-sidebar {
    border-right: 1px solid alpha(@theme_fg_color, 0.12);
    background: alpha(@theme_fg_color, 0.022);
    padding: 10px 8px;
}
.gem-help-sidebar-cat {
    font-size: 10.5px;
    font-weight: 700;
    letter-spacing: 0.08em;
    opacity: 0.62;
    padding: 8px 8px 3px 8px;
}
.gem-help-sidebar-item {
    padding: 6px 10px;
    border-radius: 7px;
    border: 1px solid transparent;
    border-left: 2px solid transparent;
    background: transparent;
    background-image: none;
    box-shadow: none;
    font-size: 12.5px;
}
.gem-help-sidebar-item:hover {
    background: alpha(@theme_fg_color, 0.08);
}
.gem-help-sidebar-item-active {
    background: alpha(#3B82F6, 0.16);
    border-color: alpha(#60A5FA, 0.25);
    border-left: 2px solid #60A5FA;
    font-weight: 700;
}
.gem-help-crumb-btn {
    padding: 2px 6px;
    border-radius: 5px;
    border: none;
    background: transparent;
    background-image: none;
    box-shadow: none;
    font-size: 12px;
    color: #60A5FA;
    font-weight: 600;
}
.gem-help-crumb-btn:hover {
    background: alpha(#3B82F6, 0.14);
}
.gem-help-crumb-sep {
    opacity: 0.45;
    font-size: 12px;
}
.gem-help-topic-title {
    font-size: 22px;
    font-weight: 700;
}
.gem-help-topic-lead {
    font-size: 15px;
    opacity: 0.90;
}
.gem-help-sec-heading {
    font-size: 16px;
    font-weight: 700;
}
.gem-help-body-text {
    font-size: 14.5px;
    opacity: 0.88;
}
.gem-help-pill {
    padding: 2px 9px;
    border-radius: 999px;
    font-size: 10.5px;
    font-weight: 700;
    letter-spacing: 0.07em;
    border: 1px solid alpha(#60A5FA, 0.48);
    background: alpha(#3B82F6, 0.16);
    color: #93C5FD;
}
.gem-help-pill-pink {
    border-color: alpha(#F472B6, 0.55);
    background: alpha(#EC4899, 0.18);
    color: #FBCFE8;
}
.gem-help-pill-best {
    border-color: alpha(#38BDF8, 0.68);
    background: alpha(#2563EB, 0.28);
    color: #E0F2FE;
}
.gem-help-step-num {
    min-width: 24px;
    min-height: 24px;
    border-radius: 999px;
    border: 1px solid alpha(#60A5FA, 0.55);
    background: alpha(#3B82F6, 0.18);
    font-size: 11.5px;
    font-weight: 700;
    color: #93C5FD;
}
.gem-help-code-box {
    border-radius: 8px;
    border: 1px solid alpha(@theme_fg_color, 0.16);
    background: alpha(@theme_fg_color, 0.045);
    padding: 9px 12px;
}
.gem-help-mono {
    font-family: monospace;
    font-size: 12.5px;
}
.gem-help-diagram {
    border-radius: 8px;
    border: 1px solid alpha(#60A5FA, 0.24);
    background: alpha(@theme_fg_color, 0.04);
    padding: 12px 14px;
    font-family: monospace;
    font-size: 12px;
}
.gem-help-table {
    border-radius: 8px;
    border: 1px solid alpha(@theme_fg_color, 0.15);
    background: alpha(@theme_fg_color, 0.02);
}
.gem-help-table-hdr {
    padding: 7px 10px;
    font-size: 12px;
    font-weight: 700;
    border-bottom: 1px solid alpha(@theme_fg_color, 0.16);
    background: alpha(@theme_fg_color, 0.06);
}
.gem-help-table-cell {
    padding: 7px 10px;
    font-size: 12.5px;
}
.gem-help-table-cell-alt {
    padding: 7px 10px;
    font-size: 12.5px;
    background: alpha(@theme_fg_color, 0.035);
}
.gem-help-callout {
    border-radius: 8px;
    border: 1px solid alpha(#60A5FA, 0.34);
    border-left: 3px solid #3B82F6;
    background: alpha(#3B82F6, 0.08);
    padding: 10px 13px;
}
.gem-help-callout-caution {
    border-color: alpha(#F472B6, 0.45);
    border-left: 3px solid #EC4899;
    background: alpha(#EC4899, 0.09);
}
.gem-help-topic-row {
    padding: 11px 14px;
    border-radius: 8px;
    border: 1px solid alpha(@theme_fg_color, 0.14);
    background: alpha(@theme_fg_color, 0.028);
    background-image: none;
    box-shadow: none;
}
.gem-help-topic-row:hover {
    background: alpha(@theme_fg_color, 0.075);
    border-color: alpha(#60A5FA, 0.50);
}
.gem-help-seealso-box {
    border-top: 1px solid alpha(@theme_fg_color, 0.14);
    padding-top: 14px;
    margin-top: 8px;
}
.gem-help-action-btn {
    padding: 5px 12px;
    border-radius: 7px;
    border: 1px solid alpha(#60A5FA, 0.45);
    background: alpha(#3B82F6, 0.16);
    background-image: none;
    box-shadow: none;
    font-size: 12px;
    font-weight: 600;
}
.gem-help-action-btn:hover {
    background: alpha(#3B82F6, 0.28);
    border-color: #60A5FA;
}
.gem-help-popover-btn {
    padding: 6px 10px;
    border-radius: 6px;
    border: none;
    background: transparent;
    background-image: none;
    box-shadow: none;
    font-size: 12.5px;
}
.gem-help-popover-btn:hover {
    background: alpha(@theme_fg_color, 0.10);
}
"""


def _snippet_to_pango(snippet: str) -> str:
    """Convert FTS5 `[[match]]` markers cleanly into safe Pango bold markup."""
    escaped = _html_escape(str(snippet or ""))
    return re.sub(r"\[\[(.*?)\]\]", r"<b>\1</b>", escaped)


def _bold_lead_markup(bullet: str) -> str:
    """Format `Lead phrase: explanation` bullets cleanly with bold lead-in."""
    txt = str(bullet or "")
    if ":" in txt:
        head, tail = txt.split(":", 1)
        if 2 <= len(head) <= 44 and not head.startswith("http"):
            return f"<b>{_html_escape(head)}:</b>{_html_escape(tail)}"
    return _html_escape(txt)


class GemHelpView:
    """Native GTK3 GEM Desktop Guide viewer (embeddable in GEM OS Canvas or standalone)."""

    def __init__(
        self,
        *,
        kb: HelpKnowledgeBase | None = None,
        state_path: Path | None = None,
        standalone_header: Any = None,
        on_status: Callable[[str], None] | None = None,
        on_open_app: Callable[[str], None] | None = None,
        on_send_to_terminal: Callable[[str], None] | None = None,
        on_popout: Callable[[str | None], None] | None = None,
    ) -> None:
        import gi

        gi.require_version("Gtk", "3.0")
        gi.require_version("Pango", "1.0")
        from gi.repository import Gdk, GLib, Gtk, Pango

        self._Gtk = Gtk
        self._Gdk = Gdk
        self._GLib = GLib
        self._Pango = Pango

        self.kb = kb or HelpKnowledgeBase(include_dynamic=True)
        self._state_path = state_path
        self._state = load_help_state(state_path)
        self._on_status = on_status or (lambda _m: None)
        self._on_open_app = on_open_app
        self._on_send_to_terminal = on_send_to_terminal
        self._on_popout = on_popout
        self._standalone_header = standalone_header

        # Navigation history stack: list of (kind, target)
        self._history: list[tuple[str, str]] = []
        self._history_idx: int = -1
        self._current_kind: str = "home"
        self._current_target: str = ""
        self._search_type_filter: str = "all"
        self._search_open: bool = False
        self._suppress_search_signal: bool = False
        self._font_scale: float = float(self._state.get("font_scale", 1.0))
        self._sidebar_open: bool = bool(self._state.get("sidebar_open", True))
        self._scale_provider = Gtk.CssProvider()

        self.widget = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)

        self._build_navigation_controls()
        self._build_search_bar()
        self._build_main_body()
        self._build_about_footer()

        self._apply_font_scale(self._font_scale, persist=False)
        self.widget.show_all()
        self.navigate("home", "", record_history=True)

    # ------------------------------------------------------------------ Chrome
    def _make_icon_btn(self, icon_name: str, tooltip: str, cb: Callable[[], None]) -> Any:
        Gtk = self._Gtk
        btn = Gtk.Button.new_from_icon_name(icon_name, Gtk.IconSize.BUTTON)
        btn.set_tooltip_text(tooltip)
        btn.get_style_context().add_class("gem-help-nav-btn")
        btn.connect("clicked", lambda *_: cb())
        return btn

    def _build_navigation_controls(self) -> None:
        Gtk = self._Gtk
        self.back_btn = self._make_icon_btn("go-previous-symbolic", "Back (Alt+Left)", self.go_back)
        self.fwd_btn = self._make_icon_btn("go-next-symbolic", "Forward (Alt+Right)", self.go_forward)
        self.home_btn = self._make_icon_btn("go-home-symbolic", "GEM Desktop Guide Home (Alt+Home)", lambda: self.navigate("home"))

        self.title_label = Gtk.Label(label="GEM Desktop Guide")
        self.title_label.get_style_context().add_class("gem-help-header-title")
        self.title_label.set_ellipsize(self._Pango.EllipsizeMode.END)

        self.bookmarks_btn = Gtk.MenuButton()
        self.bookmarks_btn.set_image(Gtk.Image.new_from_icon_name("user-bookmarks-symbolic", Gtk.IconSize.BUTTON))
        self.bookmarks_btn.set_tooltip_text("Bookmarks & Topic Index")
        self.bookmarks_btn.get_style_context().add_class("gem-help-nav-btn")
        self.bookmarks_popover = Gtk.Popover()
        self.bookmarks_btn.set_popover(self.bookmarks_popover)
        self.bookmarks_btn.connect("toggled", self._on_bookmarks_popover_toggled)

        self.search_toggle = Gtk.ToggleButton()
        self.search_toggle.set_image(Gtk.Image.new_from_icon_name("system-search-symbolic", Gtk.IconSize.BUTTON))
        self.search_toggle.set_tooltip_text("Search GEM Desktop Guide (Ctrl+F or /)")
        self.search_toggle.get_style_context().add_class("gem-help-nav-btn")
        self.search_toggle.connect("toggled", self._on_search_toggled)

        self.menu_btn = Gtk.MenuButton()
        self.menu_btn.set_image(Gtk.Image.new_from_icon_name("open-menu-symbolic", Gtk.IconSize.BUTTON))
        self.menu_btn.set_tooltip_text("Guide Menu (Font size, Sidebar, Export, About)")
        self.menu_btn.get_style_context().add_class("gem-help-nav-btn")
        self.menu_popover = Gtk.Popover()
        self.menu_btn.set_popover(self.menu_popover)
        self._populate_menu_popover()

        if self._standalone_header is not None:
            hb = self._standalone_header
            nav_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)
            nav_box.get_style_context().add_class("linked")
            nav_box.pack_start(self.back_btn, False, False, 0)
            nav_box.pack_start(self.fwd_btn, False, False, 0)
            hb.pack_start(nav_box)
            hb.pack_start(self.home_btn)
            hb.set_custom_title(self.title_label)
            hb.pack_end(self.menu_btn)
            hb.pack_end(self.search_toggle)
            hb.pack_end(self.bookmarks_btn)
        else:
            bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
            bar.get_style_context().add_class("gem-help-toolbar")
            nav_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)
            nav_box.get_style_context().add_class("linked")
            nav_box.pack_start(self.back_btn, False, False, 0)
            nav_box.pack_start(self.fwd_btn, False, False, 0)
            bar.pack_start(nav_box, False, False, 0)
            bar.pack_start(self.home_btn, False, False, 0)
            bar.set_center_widget(self.title_label)
            bar.pack_end(self.menu_btn, False, False, 0)
            bar.pack_end(self.search_toggle, False, False, 0)
            bar.pack_end(self.bookmarks_btn, False, False, 0)
            self.widget.pack_start(bar, False, False, 0)

    def _populate_menu_popover(self) -> None:
        Gtk = self._Gtk
        for ch in list(self.menu_popover.get_children()):
            self.menu_popover.remove(ch)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        box.set_margin_top(8)
        box.set_margin_bottom(8)
        box.set_margin_start(8)
        box.set_margin_end(8)

        # Font zoom controls row
        zoom_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
        z_minus = Gtk.Button(label="A-")
        z_minus.get_style_context().add_class("gem-help-nav-btn")
        z_minus.set_tooltip_text("Smaller text (Ctrl+-)")
        z_minus.connect("clicked", lambda *_: self.adjust_font_scale(-0.1))

        self._zoom_reset_btn = Gtk.Button(label=f"{int(round(self._font_scale * 100))}%")
        self._zoom_reset_btn.get_style_context().add_class("gem-help-nav-btn")
        self._zoom_reset_btn.set_tooltip_text("Reset text scale (Ctrl+0)")
        self._zoom_reset_btn.connect("clicked", lambda *_: self._apply_font_scale(1.0, persist=True))

        z_plus = Gtk.Button(label="A+")
        z_plus.get_style_context().add_class("gem-help-nav-btn")
        z_plus.set_tooltip_text("Larger text (Ctrl++)")
        z_plus.connect("clicked", lambda *_: self.adjust_font_scale(0.1))

        zoom_row.pack_start(z_minus, True, True, 0)
        zoom_row.pack_start(self._zoom_reset_btn, True, True, 0)
        zoom_row.pack_start(z_plus, True, True, 0)
        box.pack_start(zoom_row, False, False, 2)
        box.pack_start(Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL), False, False, 2)

        def _m_btn(label: str, cb: Callable[[], None]) -> Any:
            b = Gtk.Button(label=label)
            b.set_relief(Gtk.ReliefStyle.NONE)
            b.set_xalign(0.0) if hasattr(b, "set_xalign") else None
            lbl_w = b.get_child()
            if lbl_w is not None and hasattr(lbl_w, "set_xalign"):
                lbl_w.set_xalign(0.0)
            b.get_style_context().add_class("gem-help-popover-btn")
            b.connect("clicked", lambda *_: (self.menu_popover.popdown(), cb()))
            return b

        box.pack_start(_m_btn("Toggle Guide Sidebar (F9)", self.toggle_sidebar), False, False, 0)
        box.pack_start(_m_btn("Copy gem-help:// URI (Ctrl+L)", self.copy_current_uri), False, False, 0)
        box.pack_start(_m_btn("Copy Current Topic as Markdown", self.copy_current_markdown), False, False, 0)
        box.pack_start(_m_btn("Run 0-Token Corpus Audit", self.run_corpus_audit_toast), False, False, 0)
        if self._on_popout is not None:
            box.pack_start(Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL), False, False, 2)
            box.pack_start(
                _m_btn(
                    "Open in Standalone Help Window",
                    lambda: self._on_popout(self._current_target if self._current_kind == "topic" else None),
                ),
                False,
                False,
                0,
            )
        box.pack_start(Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL), False, False, 2)
        box.pack_start(_m_btn("About GEM Desktop Guide", lambda: self.navigate("topic", "about-gem")), False, False, 0)

        self.menu_popover.add(box)
        box.show_all()

    def _on_bookmarks_popover_toggled(self, btn: Any) -> None:
        if not btn.get_active():
            return
        Gtk = self._Gtk
        for ch in list(self.bookmarks_popover.get_children()):
            self.bookmarks_popover.remove(ch)

        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        outer.set_margin_top(10)
        outer.set_margin_bottom(10)
        outer.set_margin_start(10)
        outer.set_margin_end(10)
        outer.set_size_request(290, -1)

        if self._current_kind == "topic" and self._current_target in self.kb.topic_by_id:
            is_bm = self._current_target in self._state.get("bookmarks", [])
            t_lbl = "Remove Current Page Bookmark" if is_bm else "Bookmark Current Page (Ctrl+B)"
            t_btn = Gtk.Button(label=t_lbl)
            t_btn.get_style_context().add_class("gem-help-action-btn")
            t_btn.connect(
                "clicked",
                lambda *_: (self.toggle_bookmark(self._current_target), self.bookmarks_popover.popdown()),
            )
            outer.pack_start(t_btn, False, False, 0)

        hdr = Gtk.Label(label="BOOKMARKED TOPICS", xalign=0)
        hdr.get_style_context().add_class("gem-help-sidebar-cat")
        outer.pack_start(hdr, False, False, 0)

        bms = [tid for tid in self._state.get("bookmarks", []) if tid in self.kb.topic_by_id]
        if not bms:
            empty = Gtk.Label(label="No bookmarks saved yet.", xalign=0)
            empty.get_style_context().add_class("gem-help-card-desc")
            outer.pack_start(empty, False, False, 2)
        else:
            for tid in bms[:10]:
                topic = self.kb.topic_by_id[tid]
                b = Gtk.Button(label=topic.title)
                b.set_relief(Gtk.ReliefStyle.NONE)
                ch_lbl = b.get_child()
                if ch_lbl is not None and hasattr(ch_lbl, "set_xalign"):
                    ch_lbl.set_xalign(0.0)
                b.get_style_context().add_class("gem-help-popover-btn")
                b.connect("clicked", lambda *_a, t_id=tid: (self.bookmarks_popover.popdown(), self.navigate("topic", t_id)))
                outer.pack_start(b, False, False, 0)

        outer.pack_start(Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL), False, False, 2)
        chdr = Gtk.Label(label="ALL 10 GUIDE CATEGORIES", xalign=0)
        chdr.get_style_context().add_class("gem-help-sidebar-cat")
        outer.pack_start(chdr, False, False, 0)

        sc = Gtk.ScrolledWindow()
        sc.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        sc.set_min_content_height(180)
        sc.set_max_content_height(240)
        cbox = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        for cat in self.kb.categories:
            cb = Gtk.Button(label=cat.title)
            cb.set_relief(Gtk.ReliefStyle.NONE)
            cl = cb.get_child()
            if cl is not None and hasattr(cl, "set_xalign"):
                cl.set_xalign(0.0)
            cb.get_style_context().add_class("gem-help-popover-btn")
            cb.connect("clicked", lambda *_a, c_id=cat.id: (self.bookmarks_popover.popdown(), self.navigate("category", c_id)))
            cbox.pack_start(cb, False, False, 0)
        sc.add(cbox)
        outer.pack_start(sc, True, True, 0)

        self.bookmarks_popover.add(outer)
        outer.show_all()

    # -------------------------------------------------------------- Search Bar
    def _build_search_bar(self) -> None:
        Gtk = self._Gtk
        self.search_revealer = Gtk.Revealer()
        self.search_revealer.set_transition_type(Gtk.RevealerTransitionType.SLIDE_DOWN)
        self.search_revealer.set_reveal_child(False)

        strip = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        strip.get_style_context().add_class("gem-help-search-strip")

        top_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.search_entry = Gtk.SearchEntry()
        self.search_entry.set_width_chars(36)
        self.search_entry.set_placeholder_text('Search GEM Desktop Guide (e.g. "F1", "A_tau", "port 8790", "vet")')
        self.search_entry.get_style_context().add_class("gem-help-search-entry")
        self.search_entry.connect("search-changed", self._on_search_changed)
        self.search_entry.connect("activate", self._on_search_activate)
        top_row.pack_start(self.search_entry, True, True, 0)

        self.search_meta_label = Gtk.Label(label="")
        self.search_meta_label.get_style_context().add_class("gem-help-card-desc")
        top_row.pack_start(self.search_meta_label, False, False, 4)

        close_s = self._make_icon_btn("window-close-symbolic", "Close Search (Esc)", lambda: self.set_search_open(False))
        top_row.pack_end(close_s, False, False, 0)
        strip.pack_start(top_row, False, False, 0)

        chip_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self._filter_buttons: dict[str, Any] = {}
        for fid, flbl in (
            ("all", "All Topics"),
            ("task", "Tasks"),
            ("concept", "Concepts"),
            ("reference", "Reference"),
            ("troubleshooting", "Troubleshooting"),
        ):
            fb = Gtk.Button(label=flbl)
            fb.get_style_context().add_class("gem-help-filter-chip")
            if fid == "all":
                fb.get_style_context().add_class("gem-help-filter-chip-active")
            fb.connect("clicked", lambda *_a, f=fid: self._set_search_filter(f))
            chip_row.pack_start(fb, False, False, 0)
            self._filter_buttons[fid] = fb
        strip.pack_start(chip_row, False, False, 0)

        self.search_revealer.add(strip)
        self.widget.pack_start(self.search_revealer, False, False, 0)

    def _on_search_toggled(self, btn: Any) -> None:
        want = bool(btn.get_active())
        self.set_search_open(want)

    def set_search_open(self, open_state: bool, *, initial_query: str | None = None) -> None:
        self._search_open = bool(open_state)
        self.search_revealer.set_reveal_child(self._search_open)
        if self.search_toggle.get_active() != self._search_open:
            self.search_toggle.set_active(self._search_open)
        if self._search_open:
            if initial_query is not None:
                self._suppress_search_signal = True
                self.search_entry.set_text(initial_query)
                self._suppress_search_signal = False
                self._run_live_search(initial_query)
            self.search_entry.grab_focus()
            self.search_entry.select_region(0, -1)
        else:
            if self._current_kind == "search":
                self.navigate("home", "", record_history=False)

    def _set_search_filter(self, topic_type: str) -> None:
        self._search_type_filter = str(topic_type or "all").lower()
        for fid, btn in self._filter_buttons.items():
            ctx = btn.get_style_context()
            if fid == self._search_type_filter:
                ctx.add_class("gem-help-filter-chip-active")
            else:
                ctx.remove_class("gem-help-filter-chip-active")
        q = self.search_entry.get_text().strip()
        if q:
            self._run_live_search(q)

    def _on_search_changed(self, entry: Any) -> None:
        if self._suppress_search_signal:
            return
        q = entry.get_text().strip()
        if not q:
            self.search_meta_label.set_text("")
            if self._current_kind == "search":
                self.navigate("home", "", record_history=False)
            return
        self._run_live_search(q)

    def _on_search_activate(self, entry: Any) -> None:
        q = entry.get_text().strip()
        if not q:
            return
        res = self.kb.search(q, topic_type=self._search_type_filter)
        if res.hits:
            self.navigate("topic", res.hits[0].topic_id)

    def _run_live_search(self, query: str) -> HelpSearchResult:
        res = self.kb.search(query, topic_type=self._search_type_filter)
        unit = "match" if res.total_matches == 1 else "matches"
        self.search_meta_label.set_text(f"{res.total_matches} {unit} · {res.elapsed_ms:.1f} ms")
        self._render_search_results(res)
        self._current_kind = "search"
        self._current_target = query
        self.sidebar_revealer.set_reveal_child(False)
        self.stack.set_visible_child_name("search")
        self.title_label.set_text(f'Search: "{query}"')
        return res

    # --------------------------------------------------------------- Main Body
    def _build_main_body(self) -> None:
        Gtk = self._Gtk
        body = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)

        # Left collapsible Guide Tree (visible on Topic views for Two-Panel Selector)
        self.sidebar_revealer = Gtk.Revealer()
        self.sidebar_revealer.set_transition_type(Gtk.RevealerTransitionType.SLIDE_RIGHT)
        self.sidebar_revealer.set_reveal_child(False)

        side_scroll = Gtk.ScrolledWindow()
        side_scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        side_scroll.set_size_request(246, -1)
        side_scroll.get_style_context().add_class("gem-help-sidebar")
        self._sidebar_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        self._sidebar_buttons: dict[str, Any] = {}
        self._populate_sidebar()
        side_scroll.add(self._sidebar_box)
        self.sidebar_revealer.add(side_scroll)
        body.pack_start(self.sidebar_revealer, False, False, 0)

        # Right view stack: home | category | topic | search
        self.stack = Gtk.Stack()
        self.stack.set_transition_type(Gtk.StackTransitionType.CROSSFADE)
        self.stack.set_transition_duration(120)

        self._home_scroll, self._home_box = self._make_scroll_page()
        self._build_home_view()
        self.stack.add_named(self._home_scroll, "home")

        self._cat_scroll, self._cat_box = self._make_scroll_page()
        self.stack.add_named(self._cat_scroll, "category")

        self._topic_scroll, self._topic_box = self._make_scroll_page()
        self.stack.add_named(self._topic_scroll, "topic")

        self._search_scroll, self._search_box = self._make_scroll_page()
        self.stack.add_named(self._search_scroll, "search")

        body.pack_start(self.stack, True, True, 0)
        self.widget.pack_start(body, True, True, 0)

    def _make_scroll_page(self) -> tuple[Any, Any]:
        Gtk = self._Gtk
        sc = Gtk.ScrolledWindow()
        sc.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        outer = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)
        content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=18)
        content.set_margin_top(22)
        content.set_margin_bottom(28)
        content.set_margin_start(28)
        content.set_margin_end(28)
        content.set_size_request(620, -1)
        content.set_halign(Gtk.Align.CENTER)
        outer.pack_start(content, True, True, 0)
        sc.add(outer)
        return sc, content

    def _populate_sidebar(self) -> None:
        Gtk = self._Gtk
        for cat in self.kb.categories:
            clbl = Gtk.Label(label=cat.title.upper(), xalign=0)
            clbl.get_style_context().add_class("gem-help-sidebar-cat")
            self._sidebar_box.pack_start(clbl, False, False, 0)
            for topic in self.kb.topics_in_category(cat.id):
                btn = Gtk.Button(label=topic.title)
                btn.set_relief(Gtk.ReliefStyle.NONE)
                b_lbl = btn.get_child()
                if b_lbl is not None and hasattr(b_lbl, "set_xalign"):
                    b_lbl.set_xalign(0.0)
                    b_lbl.set_ellipsize(self._Pango.EllipsizeMode.END)
                btn.get_style_context().add_class("gem-help-sidebar-item")
                btn.connect("clicked", lambda *_a, tid=topic.id: self.navigate("topic", tid))
                self._sidebar_box.pack_start(btn, False, False, 0)
                self._sidebar_buttons[topic.id] = btn

    def _sync_sidebar_highlight(self, active_topic_id: str) -> None:
        for tid, btn in self._sidebar_buttons.items():
            ctx = btn.get_style_context()
            if tid == active_topic_id:
                ctx.add_class("gem-help-sidebar-item-active")
            else:
                ctx.remove_class("gem-help-sidebar-item-active")

    # --------------------------------------------------------------- Home View
    def _build_home_view(self) -> None:
        Gtk = self._Gtk
        Pango = self._Pango

        rail = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
        rail.set_size_request(820, -1)

        # 1. Hero Header (emblem + "GEM Desktop Guide" matching Ubuntu Desktop Guide)
        hero = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=13)
        hero.set_margin_top(0)
        hero.set_margin_bottom(2)
        hero_img = Gtk.Image.new_from_surface(render_gem_help_icon_surface(38, scale=2))
        hero.pack_start(hero_img, False, False, 0)
        hero_title = Gtk.Label(label="GEM Desktop Guide", xalign=0)
        hero_title.get_style_context().add_class("gem-help-hero-title")
        hero.pack_start(hero_title, False, False, 0)
        rail.pack_start(hero, False, False, 0)

        # 2. Top 2x2 Featured Quick-Start Banner Cards (colored top accent bar)
        feat_grid = Gtk.Grid()
        feat_grid.set_row_spacing(11)
        feat_grid.set_column_spacing(16)
        feat_grid.set_column_homogeneous(True)
        for idx, topic in enumerate(self.kb.featured_topics[:4]):
            card_btn = Gtk.Button()
            card_btn.get_style_context().add_class("gem-help-featured-card")
            card_btn.get_style_context().add_class(
                "gem-help-featured-card-pink" if topic.accent == "pink" else "gem-help-featured-card-blue"
            )
            inner = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
            inner.get_style_context().add_class("gem-help-featured-inner")
            tlbl = Gtk.Label(label=topic.title, xalign=0)
            tlbl.get_style_context().add_class("gem-help-card-title")
            tlbl.set_line_wrap(True)
            tlbl.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
            dlbl = Gtk.Label(label=topic.summary, xalign=0)
            dlbl.get_style_context().add_class("gem-help-card-desc")
            dlbl.set_line_wrap(True)
            dlbl.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
            dlbl.set_max_width_chars(44)
            inner.pack_start(tlbl, False, False, 0)
            inner.pack_start(dlbl, False, False, 0)
            card_btn.add(inner)
            card_btn.connect("clicked", lambda *_a, tid=topic.id: self.navigate("topic", tid))
            feat_grid.attach(card_btn, idx % 2, idx // 2, 1, 1)
        rail.pack_start(feat_grid, False, False, 0)

        # 3. Main 5x2 Category Cards (left Cairo vector icon well + title + 2-line description)
        cat_grid = Gtk.Grid()
        cat_grid.set_margin_top(8)
        cat_grid.set_row_spacing(11)
        cat_grid.set_column_spacing(16)
        cat_grid.set_column_homogeneous(True)
        for idx, cat in enumerate(self.kb.categories):
            card_btn = Gtk.Button()
            card_btn.get_style_context().add_class("gem-help-cat-card")
            if cat.accent == "pink":
                card_btn.get_style_context().add_class("gem-help-cat-card-pink")
            row_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)

            well = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
            well.get_style_context().add_class("gem-help-cat-icon-well")
            well.set_valign(Gtk.Align.FILL)
            ico = Gtk.Image.new_from_surface(render_category_icon_surface(cat.icon_id, accent=cat.accent, size=38, scale=2))
            ico.set_valign(Gtk.Align.CENTER)
            well.pack_start(ico, True, True, 0)
            row_box.pack_start(well, False, False, 0)

            body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=5)
            body.get_style_context().add_class("gem-help-cat-body")
            tlbl = Gtk.Label(label=cat.title, xalign=0)
            tlbl.get_style_context().add_class("gem-help-card-title")
            tlbl.set_line_wrap(True)
            dlbl = Gtk.Label(label=cat.summary, xalign=0)
            dlbl.get_style_context().add_class("gem-help-card-desc")
            dlbl.set_line_wrap(True)
            dlbl.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
            dlbl.set_max_width_chars(38)
            body.pack_start(tlbl, False, False, 0)
            body.pack_start(dlbl, False, False, 0)
            row_box.pack_start(body, True, True, 0)

            card_btn.add(row_box)
            card_btn.connect("clicked", lambda *_a, cid=cat.id: self.navigate("category", cid))
            cat_grid.attach(card_btn, idx % 2, idx // 2, 1, 1)
        rail.pack_start(cat_grid, False, False, 0)

        self._home_box.pack_start(rail, False, False, 0)

    def _build_about_footer(self) -> None:
        Gtk = self._Gtk
        bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)
        bar.get_style_context().add_class("gem-help-about-bar")
        about_btn = Gtk.Button(label="About")
        about_btn.set_relief(Gtk.ReliefStyle.NONE)
        about_btn.get_style_context().add_class("gem-help-about-btn")
        about_btn.set_tooltip_text("About GEM Desktop Guide, Nuclide Research |||, and constitutional invariants")
        about_btn.connect("clicked", lambda *_: self.navigate("topic", "about-gem"))
        bar.set_center_widget(about_btn)
        self.widget.pack_end(bar, False, False, 0)

    # ----------------------------------------------------------- Category View
    def _clear_box(self, box: Any) -> None:
        for ch in list(box.get_children()):
            box.remove(ch)

    def _make_breadcrumbs(self, crumbs: list[tuple[str, Callable[[], None] | None]]) -> Any:
        Gtk = self._Gtk
        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
        for i, (label, cb) in enumerate(crumbs):
            if i > 0:
                sep = Gtk.Label(label="›")
                sep.get_style_context().add_class("gem-help-crumb-sep")
                row.pack_start(sep, False, False, 0)
            if cb is not None:
                b = Gtk.Button(label=label)
                b.set_relief(Gtk.ReliefStyle.NONE)
                b.get_style_context().add_class("gem-help-crumb-btn")
                b.connect("clicked", lambda *_a, f=cb: f())
                row.pack_start(b, False, False, 0)
            else:
                lbl = Gtk.Label(label=label)
                lbl.get_style_context().add_class("gem-help-card-desc")
                row.pack_start(lbl, False, False, 2)
        return row

    def _make_type_pill(self, topic_type: str) -> Any:
        Gtk = self._Gtk
        tt = str(topic_type or "concept").upper()
        lbl = Gtk.Label(label=tt)
        lbl.get_style_context().add_class("gem-help-pill")
        if tt in ("TROUBLESHOOTING", "TASK"):
            lbl.get_style_context().add_class("gem-help-pill-pink" if tt == "TROUBLESHOOTING" else "gem-help-pill")
        return lbl

    def _render_category(self, cat: HelpCategory) -> None:
        Gtk = self._Gtk
        Pango = self._Pango
        self._clear_box(self._cat_box)

        rail = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=16)
        rail.set_size_request(780, -1)

        rail.pack_start(
            self._make_breadcrumbs(
                [("GEM Desktop Guide", lambda: self.navigate("home")), (cat.title, None)]
            ),
            False,
            False,
            0,
        )

        hdr = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=14)
        ico = Gtk.Image.new_from_surface(render_category_icon_surface(cat.icon_id, accent=cat.accent, size=44, scale=2))
        hdr.pack_start(ico, False, False, 0)
        hcol = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        hlbl = Gtk.Label(label=cat.title, xalign=0)
        hlbl.get_style_context().add_class("gem-help-topic-title")
        slbl = Gtk.Label(label=cat.summary, xalign=0)
        slbl.get_style_context().add_class("gem-help-topic-lead")
        slbl.set_line_wrap(True)
        hcol.pack_start(hlbl, False, False, 0)
        hcol.pack_start(slbl, False, False, 0)
        hdr.pack_start(hcol, True, True, 0)
        rail.pack_start(hdr, False, False, 0)

        topics = self.kb.topics_in_category(cat.id)
        for topic in topics:
            btn = Gtk.Button()
            btn.get_style_context().add_class("gem-help-topic-row")
            inner = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
            top = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            tlbl = Gtk.Label(label=topic.title, xalign=0)
            tlbl.get_style_context().add_class("gem-help-card-title")
            tlbl.set_line_wrap(True)
            top.pack_start(tlbl, True, True, 0)
            top.pack_end(self._make_type_pill(topic.topic_type), False, False, 0)
            inner.pack_start(top, False, False, 0)

            dlbl = Gtk.Label(label=topic.summary, xalign=0)
            dlbl.get_style_context().add_class("gem-help-card-desc")
            dlbl.set_line_wrap(True)
            dlbl.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
            inner.pack_start(dlbl, False, False, 0)
            btn.add(inner)
            btn.connect("clicked", lambda *_a, tid=topic.id: self.navigate("topic", tid))
            rail.pack_start(btn, False, False, 0)

        self._cat_box.pack_start(rail, False, False, 0)
        self._cat_box.show_all()

    # -------------------------------------------------------------- Topic View
    def _build_section_widget(self, sec: HelpSection) -> Any:
        Gtk = self._Gtk
        Pango = self._Pango
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)

        if not sec.collapsible and sec.heading:
            hlbl = Gtk.Label(label=sec.heading, xalign=0)
            hlbl.get_style_context().add_class("gem-help-sec-heading")
            hlbl.set_line_wrap(True)
            box.pack_start(hlbl, False, False, 0)

        for p in sec.paragraphs:
            plbl = Gtk.Label(label=p, xalign=0)
            plbl.get_style_context().add_class("gem-help-body-text")
            plbl.set_line_wrap(True)
            plbl.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
            plbl.set_selectable(True)
            plbl.set_max_width_chars(74)
            box.pack_start(plbl, False, False, 0)

        if sec.diagram:
            dlbl = Gtk.Label(label=sec.diagram, xalign=0)
            dlbl.get_style_context().add_class("gem-help-diagram")
            dlbl.set_selectable(True)
            box.pack_start(dlbl, False, False, 2)

        for idx, step in enumerate(sec.steps, start=1):
            srow = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
            badge = Gtk.Label(label=str(idx))
            badge.get_style_context().add_class("gem-help-step-num")
            badge.set_valign(Gtk.Align.START)
            srow.pack_start(badge, False, False, 0)
            stxt = Gtk.Label(label=step, xalign=0)
            stxt.get_style_context().add_class("gem-help-body-text")
            stxt.set_line_wrap(True)
            stxt.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
            stxt.set_selectable(True)
            stxt.set_max_width_chars(70)
            srow.pack_start(stxt, True, True, 0)
            box.pack_start(srow, False, False, 0)

        for bullet in sec.bullets:
            brow = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            dot = Gtk.Label(label="•")
            dot.set_valign(Gtk.Align.START)
            brow.pack_start(dot, False, False, 2)
            blbl = Gtk.Label(xalign=0)
            blbl.set_markup(_bold_lead_markup(bullet))
            blbl.get_style_context().add_class("gem-help-body-text")
            blbl.set_line_wrap(True)
            blbl.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
            blbl.set_selectable(True)
            blbl.set_max_width_chars(70)
            brow.pack_start(blbl, True, True, 0)
            box.pack_start(brow, False, False, 0)

        if sec.table is not None:
            tframe = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
            tframe.get_style_context().add_class("gem-help-table")
            grid = Gtk.Grid()
            grid.set_column_spacing(0)
            grid.set_row_spacing(0)
            for ci, htext in enumerate(sec.table.headers):
                hl = Gtk.Label(label=htext, xalign=0)
                hl.get_style_context().add_class("gem-help-table-hdr")
                hl.set_hexpand(True)
                grid.attach(hl, ci, 0, 1, 1)
            for ri, row_vals in enumerate(sec.table.rows, start=1):
                cls = "gem-help-table-cell-alt" if ri % 2 == 0 else "gem-help-table-cell"
                for ci, val in enumerate(row_vals):
                    cl = Gtk.Label(label=val, xalign=0)
                    cl.get_style_context().add_class(cls)
                    cl.set_line_wrap(True)
                    cl.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
                    cl.set_selectable(True)
                    cl.set_hexpand(True)
                    cl.set_valign(Gtk.Align.START)
                    if ci == 0 and len(sec.table.headers) <= 3:
                        cl.get_style_context().add_class("gem-help-mono")
                    grid.attach(cl, ci, ri, 1, 1)
            tframe.pack_start(grid, False, False, 0)
            if sec.table.caption:
                cap = Gtk.Label(label=sec.table.caption, xalign=0)
                cap.get_style_context().add_class("gem-help-card-desc")
                cap.set_margin_top(4)
                cap.set_margin_bottom(6)
                cap.set_margin_start(10)
                tframe.pack_start(cap, False, False, 0)
            box.pack_start(tframe, False, False, 2)

        for cmd in sec.commands:
            cbox = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
            cbox.get_style_context().add_class("gem-help-code-box")
            top = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            clbl = Gtk.Label(label=cmd.label, xalign=0)
            clbl.get_style_context().add_class("gem-help-card-desc")
            clbl.set_line_wrap(True)
            top.pack_start(clbl, True, True, 0)

            copy_b = Gtk.Button(label="Copy")
            copy_b.get_style_context().add_class("gem-help-action-btn")
            copy_b.connect("clicked", lambda *_a, c=cmd.command: self._copy_text(c, "Copied command to clipboard"))
            top.pack_end(copy_b, False, False, 0)

            if self._on_send_to_terminal is not None and cmd.runnable_in_cli:
                send_b = Gtk.Button(label="Send to CLI")
                send_b.get_style_context().add_class("gem-help-nav-btn")
                send_b.set_tooltip_text("Insert this command into the active GEM terminal without auto-executing")
                send_b.connect("clicked", lambda *_a, c=cmd.command: self._send_to_cli(c))
                top.pack_end(send_b, False, False, 0)

            cbox.pack_start(top, False, False, 0)
            mlbl = Gtk.Label(label=cmd.command, xalign=0)
            mlbl.get_style_context().add_class("gem-help-mono")
            mlbl.set_line_wrap(True)
            mlbl.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
            mlbl.set_selectable(True)
            cbox.pack_start(mlbl, False, False, 0)
            if cmd.note:
                nlbl = Gtk.Label(label=cmd.note, xalign=0)
                nlbl.get_style_context().add_class("gem-help-card-desc")
                nlbl.set_line_wrap(True)
                cbox.pack_start(nlbl, False, False, 0)
            box.pack_start(cbox, False, False, 2)

        if sec.callout_text:
            cframe = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
            cframe.get_style_context().add_class("gem-help-callout")
            kind = (sec.callout_kind or "NOTE").upper()
            if kind == "CAUTION":
                cframe.get_style_context().add_class("gem-help-callout-caution")
            klbl = Gtk.Label(xalign=0)
            klbl.set_markup(f"<b>{_html_escape(kind)}</b>")
            klbl.get_style_context().add_class("gem-help-card-desc")
            tlbl = Gtk.Label(label=sec.callout_text, xalign=0)
            tlbl.get_style_context().add_class("gem-help-body-text")
            tlbl.set_line_wrap(True)
            tlbl.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
            tlbl.set_selectable(True)
            cframe.pack_start(klbl, False, False, 0)
            cframe.pack_start(tlbl, False, False, 0)
            box.pack_start(cframe, False, False, 2)

        if sec.collapsible:
            exp = Gtk.Expander(label=sec.heading or "More details")
            box.set_margin_top(8)
            box.set_margin_start(8)
            exp.add(box)
            return exp
        return box

    def _render_topic(self, topic: HelpTopic) -> None:
        Gtk = self._Gtk
        Pango = self._Pango
        self._clear_box(self._topic_box)

        cat = self.kb.get_category(topic.category_id)
        rail = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=16)
        rail.set_size_request(740, -1)

        # Top row: Breadcrumbs + Bookmark + optional Open App in GEM
        top_bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        crumbs: list[tuple[str, Callable[[], None] | None]] = [
            ("GEM Desktop Guide", lambda: self.navigate("home")),
        ]
        if cat is not None:
            crumbs.append((cat.title, lambda cid=cat.id: self.navigate("category", cid)))
        crumbs.append((topic.title, None))
        top_bar.pack_start(self._make_breadcrumbs(crumbs), True, True, 0)

        is_bm = topic.id in self._state.get("bookmarks", [])
        bm_btn = Gtk.Button(label="★ Bookmarked" if is_bm else "☆ Bookmark")
        bm_btn.get_style_context().add_class("gem-help-nav-btn")
        bm_btn.set_tooltip_text("Toggle bookmark for this topic (Ctrl+B)")
        bm_btn.connect("clicked", lambda *_: self.toggle_bookmark(topic.id))
        top_bar.pack_end(bm_btn, False, False, 0)

        if self._on_open_app is not None and topic.launch_app_id:
            open_btn = Gtk.Button(label="Open in GEM")
            open_btn.get_style_context().add_class("gem-help-action-btn")
            open_btn.set_tooltip_text(f"Open {topic.launch_app_id} directly inside GEM")
            open_btn.connect("clicked", lambda *_a, aid=topic.launch_app_id: self._on_open_app(aid))
            top_bar.pack_end(open_btn, False, False, 0)

        rail.pack_start(top_bar, False, False, 0)

        # Title + Topic Type pill
        title_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        tlbl = Gtk.Label(label=topic.title, xalign=0)
        tlbl.get_style_context().add_class("gem-help-topic-title")
        tlbl.set_line_wrap(True)
        tlbl.set_selectable(True)
        title_row.pack_start(tlbl, True, True, 0)
        pill = self._make_type_pill(topic.topic_type)
        pill.set_valign(Gtk.Align.CENTER)
        title_row.pack_end(pill, False, False, 0)
        rail.pack_start(title_row, False, False, 0)

        # Lead summary
        lead = Gtk.Label(label=topic.lead, xalign=0)
        lead.get_style_context().add_class("gem-help-topic-lead")
        lead.set_line_wrap(True)
        lead.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
        lead.set_selectable(True)
        lead.set_max_width_chars(74)
        rail.pack_start(lead, False, False, 0)

        # Sections
        for sec in topic.sections:
            rail.pack_start(self._build_section_widget(sec), False, False, 4)

        # Curated See Also block
        valid_see = [self.kb.topic_by_id[s] for s in topic.see_also if s in self.kb.topic_by_id]
        if valid_see:
            sa_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
            sa_box.get_style_context().add_class("gem-help-seealso-box")
            shdr = Gtk.Label(label="See Also", xalign=0)
            shdr.get_style_context().add_class("gem-help-sec-heading")
            sa_box.pack_start(shdr, False, False, 0)
            for st in valid_see:
                sb = Gtk.Button()
                sb.get_style_context().add_class("gem-help-topic-row")
                s_in = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
                st_lbl = Gtk.Label(label=st.title, xalign=0)
                st_lbl.get_style_context().add_class("gem-help-card-title")
                s_in.pack_start(st_lbl, True, True, 0)
                s_in.pack_end(self._make_type_pill(st.topic_type), False, False, 0)
                sb.add(s_in)
                sb.connect("clicked", lambda *_a, tid=st.id: self.navigate("topic", tid))
                sa_box.pack_start(sb, False, False, 0)
            rail.pack_start(sa_box, False, False, 4)

        self._topic_box.pack_start(rail, False, False, 0)
        self._topic_box.show_all()
        self._sync_sidebar_highlight(topic.id)

    # ------------------------------------------------------------ Search View
    def _render_search_results(self, res: HelpSearchResult) -> None:
        Gtk = self._Gtk
        Pango = self._Pango
        self._clear_box(self._search_box)

        rail = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
        rail.set_size_request(780, -1)

        unit = "match" if res.total_matches == 1 else "matches"
        hdr = Gtk.Label(
            label=f'{res.total_matches} {unit} for "{res.query}" ({res.elapsed_ms:.1f} ms)',
            xalign=0,
        )
        hdr.get_style_context().add_class("gem-help-sec-heading")
        rail.pack_start(hdr, False, False, 0)

        if res.hits:
            for hit in res.hits:
                rail.pack_start(self._build_search_hit_row(hit), False, False, 0)
        else:
            # Constructive Zero-Results Recovery (O'Reilly Search UX canon)
            msg = Gtk.Label(
                label=f'No topics matched "{res.query}" under the active filter.',
                xalign=0,
            )
            msg.get_style_context().add_class("gem-help-body-text")
            msg.set_line_wrap(True)
            rail.pack_start(msg, False, False, 0)

            if res.topic_type_filter != "all" and res.unfiltered_matches > 0:
                widen = Gtk.Button(label=f"Search across All Topics ({res.unfiltered_matches} matches)")
                widen.get_style_context().add_class("gem-help-action-btn")
                widen.set_halign(Gtk.Align.START)
                widen.connect("clicked", lambda *_: self._set_search_filter("all"))
                rail.pack_start(widen, False, False, 0)

            if res.did_you_mean:
                dym_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
                dym_lbl = Gtk.Label(label="Did you mean:", xalign=0)
                dym_lbl.get_style_context().add_class("gem-help-card-desc")
                dym_row.pack_start(dym_lbl, False, False, 0)
                for term in res.did_you_mean:
                    tb = Gtk.Button(label=term)
                    tb.get_style_context().add_class("gem-help-filter-chip")
                    tb.connect("clicked", lambda *_a, q_new=term: self._apply_suggested_query(q_new))
                    dym_row.pack_start(tb, False, False, 0)
                rail.pack_start(dym_row, False, False, 0)

            qhdr = Gtk.Label(label="Quick-Start & Troubleshooting Topics", xalign=0)
            qhdr.get_style_context().add_class("gem-help-sec-heading")
            qhdr.set_margin_top(6)
            rail.pack_start(qhdr, False, False, 0)
            for tid in res.quick_recovery_ids:
                t = self.kb.get_topic(tid)
                if t is None:
                    continue
                b = Gtk.Button()
                b.get_style_context().add_class("gem-help-topic-row")
                inb = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
                tl = Gtk.Label(label=t.title, xalign=0)
                tl.get_style_context().add_class("gem-help-card-title")
                dl = Gtk.Label(label=t.summary, xalign=0)
                dl.get_style_context().add_class("gem-help-card-desc")
                dl.set_line_wrap(True)
                inb.pack_start(tl, False, False, 0)
                inb.pack_start(dl, False, False, 0)
                b.add(inb)
                b.connect("clicked", lambda *_a, target=t.id: self.navigate("topic", target))
                rail.pack_start(b, False, False, 0)

        self._search_box.pack_start(rail, False, False, 0)
        self._search_box.show_all()

    def _build_search_hit_row(self, hit: HelpSearchHit) -> Any:
        Gtk = self._Gtk
        Pango = self._Pango
        btn = Gtk.Button()
        btn.get_style_context().add_class("gem-help-topic-row")
        inner = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=5)

        top = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        tlbl = Gtk.Label(label=hit.title, xalign=0)
        tlbl.get_style_context().add_class("gem-help-card-title")
        tlbl.set_line_wrap(True)
        top.pack_start(tlbl, True, True, 0)
        if hit.best_bet:
            bb = Gtk.Label(label="BEST MATCH")
            bb.get_style_context().add_class("gem-help-pill")
            bb.get_style_context().add_class("gem-help-pill-best")
            top.pack_end(bb, False, False, 0)
        top.pack_end(self._make_type_pill(hit.topic_type), False, False, 0)
        inner.pack_start(top, False, False, 0)

        crumb = Gtk.Label(label=f"GEM Desktop Guide  ›  {hit.category_title}", xalign=0)
        crumb.get_style_context().add_class("gem-help-card-desc")
        inner.pack_start(crumb, False, False, 0)

        snip = Gtk.Label(xalign=0)
        snip.set_markup(_snippet_to_pango(hit.snippet))
        snip.get_style_context().add_class("gem-help-body-text")
        snip.set_line_wrap(True)
        snip.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
        snip.set_max_width_chars(78)
        inner.pack_start(snip, False, False, 0)

        btn.add(inner)
        btn.connect("clicked", lambda *_a, tid=hit.topic_id: self.navigate("topic", tid))
        return btn

    def _apply_suggested_query(self, query: str) -> None:
        self._suppress_search_signal = True
        self.search_entry.set_text(query)
        self._suppress_search_signal = False
        self._run_live_search(query)

    # ------------------------------------------------------------ Navigation
    def navigate(self, kind: str, target: str = "", *, record_history: bool = True) -> bool:
        """Navigate to `home`, `category`, `topic`, or `search`."""
        k = str(kind or "home").strip().lower()
        t = str(target or "").strip()

        if k == "search":
            self.set_search_open(True, initial_query=t)
            return True

        if k == "category":
            cat = self.kb.get_category(t)
            if cat is None:
                return self.navigate("home", "", record_history=record_history)
            self._render_category(cat)
            self.sidebar_revealer.set_reveal_child(False)
            self.stack.set_visible_child_name("category")
            self.title_label.set_text(cat.title)
            self._scroll_top(self._cat_scroll)
        elif k == "topic":
            topic = self.kb.get_topic(t)
            if topic is None:
                return self.navigate("home", "", record_history=record_history)
            self._render_topic(topic)
            self.sidebar_revealer.set_reveal_child(self._sidebar_open)
            self.stack.set_visible_child_name("topic")
            self.title_label.set_text(topic.title)
            self._scroll_top(self._topic_scroll)
            self._record_recent(topic.id)
        else:
            k, t = "home", ""
            self.sidebar_revealer.set_reveal_child(False)
            self.stack.set_visible_child_name("home")
            self.title_label.set_text("GEM Desktop Guide")
            self._scroll_top(self._home_scroll)

        self._current_kind = k
        self._current_target = t
        if record_history:
            if self._history_idx < 0 or self._history[self._history_idx] != (k, t):
                self._history = self._history[: self._history_idx + 1]
                self._history.append((k, t))
                self._history_idx = len(self._history) - 1
        self._sync_nav_buttons()
        return True

    def navigate_uri(self, uri: str) -> bool:
        parsed = parse_help_uri(uri)
        return self.navigate(parsed["kind"], parsed["target"])

    def go_back(self) -> bool:
        if self._history_idx <= 0:
            return False
        self._history_idx -= 1
        k, t = self._history[self._history_idx]
        return self.navigate(k, t, record_history=False)

    def go_forward(self) -> bool:
        if self._history_idx + 1 >= len(self._history):
            return False
        self._history_idx += 1
        k, t = self._history[self._history_idx]
        return self.navigate(k, t, record_history=False)

    def _sync_nav_buttons(self) -> None:
        self.back_btn.set_sensitive(self._history_idx > 0)
        self.fwd_btn.set_sensitive(self._history_idx + 1 < len(self._history))
        self.home_btn.set_sensitive(self._current_kind != "home")

    def _scroll_top(self, scrolled: Any) -> None:
        adj = scrolled.get_vadjustment()
        if adj is not None:
            adj.set_value(0.0)

    # ------------------------------------------------------------ Utilities
    def toggle_sidebar(self) -> None:
        self._sidebar_open = not self._sidebar_open
        self._state["sidebar_open"] = self._sidebar_open
        save_help_state(self._state, self._state_path)
        if self._current_kind == "topic":
            self.sidebar_revealer.set_reveal_child(self._sidebar_open)

    def toggle_bookmark(self, topic_id: str | None = None) -> bool:
        tid = str(topic_id or (self._current_target if self._current_kind == "topic" else "")).strip()
        if tid not in self.kb.topic_by_id:
            return False
        bms = list(self._state.get("bookmarks", []))
        added = tid not in bms
        if added:
            bms.insert(0, tid)
        else:
            bms = [x for x in bms if x != tid]
        self._state["bookmarks"] = bms[:50]
        save_help_state(self._state, self._state_path)
        if self._current_kind == "topic" and self._current_target == tid:
            self._render_topic(self.kb.topic_by_id[tid])
        self._on_status("Bookmarked topic." if added else "Removed topic bookmark.")
        return added

    def _record_recent(self, topic_id: str) -> None:
        rec = [x for x in self._state.get("recent", []) if x != topic_id]
        rec.insert(0, topic_id)
        self._state["recent"] = rec[:20]
        save_help_state(self._state, self._state_path)

    def adjust_font_scale(self, delta: float) -> float:
        return self._apply_font_scale(self._font_scale + delta, persist=True)

    def _apply_font_scale(self, scale: float, *, persist: bool = False) -> float:
        self._font_scale = round(max(0.85, min(1.75, float(scale))), 2)
        body_px = round(14.5 * self._font_scale, 1)
        lead_px = round(15.2 * self._font_scale, 1)
        title_px = round(22.0 * self._font_scale, 1)
        css = (
            f".gem-help-body-text {{ font-size: {body_px}px; }}\n"
            f".gem-help-topic-lead {{ font-size: {lead_px}px; }}\n"
            f".gem-help-topic-title {{ font-size: {title_px}px; }}\n"
        )
        self._scale_provider.load_from_data(css.encode("utf-8"))
        screen = self._Gdk.Screen.get_default()
        if screen is not None:
            self._Gtk.StyleContext.add_provider_for_screen(
                screen,
                self._scale_provider,
                self._Gtk.STYLE_PROVIDER_PRIORITY_USER,
            )
        if hasattr(self, "_zoom_reset_btn"):
            self._zoom_reset_btn.set_label(f"{int(round(self._font_scale * 100))}%")
        if persist:
            self._state["font_scale"] = self._font_scale
            save_help_state(self._state, self._state_path)
        return self._font_scale

    def copy_current_uri(self) -> str:
        uri = format_help_uri(self._current_kind, self._current_target)
        self._copy_text(uri, f"Copied {uri}")
        return uri

    def copy_current_markdown(self) -> str:
        tid = self._current_target if self._current_kind == "topic" else "about-gem-desktop"
        md = self.kb.export_topic_markdown(tid)
        self._copy_text(md, f"Copied Markdown for {tid}")
        return md

    def run_corpus_audit_toast(self) -> dict[str, Any]:
        rep = audit_help_corpus(self.kb)
        status = (
            f"GEM Help audit OK: {rep['topics_count']} topics, {rep['categories_count']} categories, "
            f"0 broken links, SHA-384 {rep['corpus_sha384'][:12]}"
            if rep["ok"]
            else f"GEM Help audit found issues: broken={len(rep['broken_links'])}"
        )
        self._on_status(status)
        return rep

    def _copy_text(self, text: str, status_msg: str) -> None:
        cb = self._Gtk.Clipboard.get(self._Gdk.SELECTION_CLIPBOARD)
        cb.set_text(text, -1)
        self._on_status(status_msg)

    def _send_to_cli(self, command: str) -> None:
        if self._on_send_to_terminal is not None:
            self._on_send_to_terminal(command)
            self._on_status(f"Inserted command into CLI: {command[:56]}")

    def handle_key_event(self, ev: Any) -> bool:
        """Keyboard parity handler for both standalone window and embedded view."""
        Gdk = self._Gdk
        ctrl = bool(ev.state & Gdk.ModifierType.CONTROL_MASK)
        alt = bool(ev.state & Gdk.ModifierType.MOD1_MASK)
        key = ev.keyval

        if alt and key == Gdk.KEY_Left:
            self.go_back()
            return True
        if alt and key == Gdk.KEY_Right:
            self.go_forward()
            return True
        if alt and key == Gdk.KEY_Home:
            self.navigate("home")
            return True
        if ctrl and key in (Gdk.KEY_f, Gdk.KEY_F):
            self.set_search_open(True)
            return True
        if not ctrl and not alt and key == Gdk.KEY_slash and not self.search_entry.has_focus():
            self.set_search_open(True)
            return True
        if key == Gdk.KEY_Escape and self._search_open:
            self.set_search_open(False)
            return True
        if ctrl and key in (Gdk.KEY_b, Gdk.KEY_B):
            self.toggle_bookmark()
            return True
        if ctrl and key in (Gdk.KEY_l, Gdk.KEY_L):
            self.copy_current_uri()
            return True
        if key == Gdk.KEY_F9:
            self.toggle_sidebar()
            return True
        if ctrl and key in (Gdk.KEY_plus, Gdk.KEY_equal, Gdk.KEY_KP_Add):
            self.adjust_font_scale(0.1)
            return True
        if ctrl and key in (Gdk.KEY_minus, Gdk.KEY_KP_Subtract):
            self.adjust_font_scale(-0.1)
            return True
        if ctrl and key in (Gdk.KEY_0, Gdk.KEY_KP_0):
            self._apply_font_scale(1.0, persist=True)
            return True
        return False


def launch_standalone_help_window(
    *,
    topic_id: str | None = None,
    search_query: str | None = None,
    uri: str | None = None,
    self_test: bool = False,
) -> int:
    """Launch standalone GEM Desktop Guide GTK3 window (`com.nuclide.gem.help`)."""
    import gi

    gi.require_version("Gtk", "3.0")
    gi.require_version("Gdk", "3.0")
    from gi.repository import Gdk, GLib, Gtk

    GLib.set_prgname(HELP_APP_ID)
    GLib.set_application_name("GEM Help")

    settings = Gtk.Settings.get_default()
    if settings is not None:
        settings.set_property("gtk-application-prefer-dark-theme", True)

    css_provider = Gtk.CssProvider()
    css_provider.load_from_data(GEM_HELP_CSS.encode("utf-8"))
    screen = Gdk.Screen.get_default()
    if screen is not None:
        Gtk.StyleContext.add_provider_for_screen(
            screen,
            css_provider,
            Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION,
        )

    win = Gtk.Window(title="GEM Desktop Guide")
    win.set_default_size(1100, 860)
    win.set_wmclass(HELP_APP_ID, HELP_APP_ID)
    win.set_role(HELP_APP_ID)
    try:
        win.set_icon(render_gem_help_icon_pixbuf(64))
    except Exception:
        pass

    hb = Gtk.HeaderBar()
    hb.set_show_close_button(True)
    hb.set_title("GEM Desktop Guide")
    win.set_titlebar(hb)

    view = GemHelpView(standalone_header=hb)
    win.add(view.widget)
    win.connect("key-press-event", lambda _w, ev: view.handle_key_event(ev))

    if uri:
        view.navigate_uri(uri)
    elif search_query:
        view.navigate("search", search_query)
    elif topic_id:
        view.navigate("topic", topic_id)

    win.connect("destroy", Gtk.main_quit)
    try:
        GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGINT, lambda *_: (win.destroy(), False)[1])
    except Exception:
        pass

    win.show_all()
    if self_test:
        GLib.timeout_add(120, lambda: (win.destroy(), False)[1])
    Gtk.main()
    view.kb.close()
    return 0
