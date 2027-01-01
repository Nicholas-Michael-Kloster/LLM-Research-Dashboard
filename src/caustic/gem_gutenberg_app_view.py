"""Native Embedded GEM Gutenberg Library Compartment (Lume Native Voice + Zoe Reader).

Embeds the Project Gutenberg 75,000+ book library directly inside GEM's Spatial Shell
(`CausticWindow.bp_stack` page `"gutenberg_library"`) with Lume as the native voice
engine and Zoe integrated for BOTH:
  1. Reading aloud to any named listener ("You", "Family", "Everyone", or custom name)
     with live synchronized paragraph highlighting, captions, and mid-read Zoe Q&A.
  2. Reading autonomously to herself (quiet study or aloud to herself via Lume) with
     9-Sister Honeycomb council routing and a tamper-evident SHA-384 Reading Journal.

Strict theme-neutral GTK3 CSS (zero `background-color`, zero forbidden dark hexes,
zero U+2014 em dashes) and full AT-SPI accessibility names (`gem-gutenberg:*`).
Constitutional Axiom:
  measurement != evidence != belief update != action
"""
from __future__ import annotations

import html as _html
import os
from pathlib import Path
import threading
from typing import Any, Callable

from .ccpm_kernel import constitutional_metadata
from .gem_gutenberg import (
    AUDIENCE_PRESETS,
    AUDIOBOOK_FX_PRESETS,
    CURATED_BY_ID,
    CURATED_GUTENBERG_CLASSICS,
    GUTENBERG_BOOKSHELVES,
    GUTENBERG_CONTRACT,
    GutenbergChapter,
    GutenbergLibraryStore,
    GutenbergNarrationController,
    ZoeBookCompanion,
    ZoeReadingJournal,
    gutenberg_library_status,
    search_curated_classics,
    search_gutenberg_catalog,
)
from .lume_accessibility import DEFAULT_LUME_VOICE_ID, LumeAccessibilityEngine

GEM_GUTENBERG_APP_CONTRACT: str = "gem-gutenberg-app-compartment/v1.0"

# Strict theme-neutral GTK3 CSS (zero `background-color`, zero forbidden dark hexes)
GUTENBERG_APP_CSS: str = """
.gem-gut-toolbar {
    padding: 5px 8px;
    border-bottom: 1px solid alpha(@theme_fg_color, 0.11);
}
.gem-gut-subbar {
    padding: 5px 8px;
    border-bottom: 1px solid alpha(@theme_fg_color, 0.09);
}
.gem-gut-pill {
    border-radius: 6px;
    padding: 3px 10px;
    border: 1px solid alpha(@theme_fg_color, 0.14);
    background: alpha(@theme_fg_color, 0.04);
    background-image: none;
    box-shadow: none;
    font-size: 12px;
}
.gem-gut-pill:hover {
    border-color: alpha(#60A5FA, 0.62);
    background: alpha(#3B82F6, 0.14);
}
.gem-gut-pill-active {
    border-color: alpha(#EC4899, 0.78);
    background: alpha(#EC4899, 0.20);
    font-weight: 700;
}
.gem-gut-pill-primary {
    border-color: alpha(#60A5FA, 0.72);
    background: alpha(#3B82F6, 0.18);
    font-weight: 700;
}
.gem-gut-pill-zoe {
    border-color: alpha(#EC4899, 0.78);
    background: alpha(#EC4899, 0.18);
    font-weight: 700;
}
.gem-gut-stop-btn {
    border-radius: 6px;
    padding: 3px 10px;
    border: 1px solid alpha(#EC4899, 0.75);
    background: alpha(#EC4899, 0.20);
    background-image: none;
    box-shadow: none;
    font-size: 12px;
    font-weight: 700;
}
.gem-gut-stop-btn:hover {
    background: alpha(#EC4899, 0.32);
}
.gem-gut-hero {
    border-radius: 12px;
    padding: 13px 16px;
    border: 1px solid alpha(#EC4899, 0.40);
    background: linear-gradient(135deg, alpha(#3B82F6, 0.11), alpha(#EC4899, 0.11));
}
.gem-gut-card {
    border-radius: 10px;
    padding: 11px 13px;
    border: 1px solid alpha(@theme_fg_color, 0.13);
    background: alpha(@theme_fg_color, 0.032);
}
.gem-gut-card:hover {
    border-color: alpha(#60A5FA, 0.48);
    background: alpha(@theme_fg_color, 0.055);
}
.gem-gut-kpi {
    border-radius: 10px;
    padding: 9px 12px;
    border: 1px solid alpha(@theme_fg_color, 0.13);
    background: alpha(@theme_fg_color, 0.036);
}
.gem-gut-caption {
    border-radius: 8px;
    padding: 7px 11px;
    border: 1px solid alpha(#3B82F6, 0.38);
    background: alpha(@theme_fg_color, 0.045);
    font-size: 13px;
    font-weight: 600;
}
.gem-gut-badge {
    font-size: 10px;
    font-weight: 700;
    padding: 2px 7px;
    border-radius: 999px;
    border: 1px solid alpha(@theme_fg_color, 0.20);
}
.gem-gut-badge-blue {
    border-color: alpha(#60A5FA, 0.62);
    color: #60A5FA;
}
.gem-gut-badge-pink {
    border-color: alpha(#EC4899, 0.62);
    color: #F472B6;
}
.gem-gut-reader-text {
    font-family: Serif;
    font-size: 15px;
}
.gem-gut-mono {
    font-family: monospace;
    font-size: 11.5px;
}
"""


def _set_a11y(widget: Any, name: str, description: str) -> None:
    try:
        acc = widget.get_accessible()
        if acc is not None:
            acc.set_name(name)
            acc.set_description(description)
    except Exception:
        pass


def _in_test_runner() -> bool:
    return bool(os.environ.get("PYTEST_CURRENT_TEST") or os.environ.get("GEM_NO_EXTERNAL_LAUNCH") == "1")


class GemGutenbergAppView:
    """Native GTK3 Project Gutenberg Library with Lume native voice and Zoe reader integration."""

    def __init__(
        self,
        *,
        lume_engine: LumeAccessibilityEngine | None = None,
        library_dir: Path | str | None = None,
        session: Any = None,
        on_status: Callable[[str], None] | None = None,
        on_open_app: Callable[[str], None] | None = None,
        on_open_external_url: Callable[[str], None] | None = None,
    ) -> None:
        import gi

        gi.require_version("Gtk", "3.0")
        gi.require_version("Gdk", "3.0")
        gi.require_version("Pango", "1.0")
        from gi.repository import GLib, Gdk, Gtk, Pango

        self._Gtk = Gtk
        self._Gdk = Gdk
        self._GLib = GLib
        self._Pango = Pango

        self._on_status = on_status
        self._on_open_app = on_open_app
        self._on_open_external_url = on_open_external_url
        self._destroyed = False

        self.store = GutenbergLibraryStore(library_dir)
        self.journal = ZoeReadingJournal(self.store.root / "zoe_reading_journal.json")
        self.companion = ZoeBookCompanion(journal=self.journal)
        self.lume = lume_engine if lume_engine is not None else LumeAccessibilityEngine(session=session)
        self.controller = GutenbergNarrationController(
            store=self.store,
            journal=self.journal,
            companion=self.companion,
            lume_engine=self.lume,
            session=session,
            on_state_change=self._on_controller_state,
            on_caption=self._on_controller_caption,
            on_journal_entry=self._on_controller_journal_entry,
        )

        self._active_mode: str = "catalog"
        self._active_topic: str = "all"
        self._catalog_items: list[dict[str, Any]] = search_curated_classics()
        self._current_book: dict[str, Any] | None = None
        self._current_chapters: list[GutenbergChapter] = []
        self._current_chapter_idx: int = 0
        self._current_para_idx: int = 0
        self._para_offsets: list[tuple[int, int]] = []
        self._reader_font_pt: int = 15
        self._voice_ids: list[str] = []
        self._syncing_controls: bool = False

        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        root.set_hexpand(True)
        root.set_vexpand(True)
        root.connect("destroy", lambda *_: self.stop())
        _set_a11y(root, "gem-gutenberg:root", "GEM Project Gutenberg Library with Lume voice and Zoe reader")
        self.widget = root

        # ---- Top Navigation Bar ----
        tbar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        tbar.get_style_context().add_class("gem-gut-toolbar")

        title_lbl = Gtk.Label(xalign=0.0)
        title_lbl.set_markup(
            "<b>Gutenberg Library</b>  <span alpha='65%'>Lume Native Voice · Zoe Reader</span>"
        )
        tbar.pack_start(title_lbl, False, False, 4)

        self._mode_buttons: dict[str, Any] = {}
        for mid, mlabel in (
            ("catalog", "Catalog"),
            ("reader", "Reader & Lume"),
            ("zoe_self", "Zoe Self-Study"),
            ("journal", "Reading Journal"),
        ):
            mb = Gtk.Button(label=mlabel)
            mb.set_relief(Gtk.ReliefStyle.NONE)
            mb.get_style_context().add_class("gem-gut-pill")
            _set_a11y(mb, f"gem-gutenberg:tab-{mid}", f"Switch to {mlabel} view")
            mb.connect("clicked", lambda _b, m=mid: self.set_mode(m))
            tbar.pack_start(mb, False, False, 0)
            self._mode_buttons[mid] = mb

        self._status_lbl = Gtk.Label(label="Ready · Lume Active", xalign=1.0)
        self._status_lbl.set_opacity(0.76)
        self._status_lbl.set_ellipsize(Pango.EllipsizeMode.END)
        tbar.pack_end(self._status_lbl, False, False, 6)

        btn_stop_top = Gtk.Button(label="Stop Lume")
        btn_stop_top.set_relief(Gtk.ReliefStyle.NONE)
        btn_stop_top.get_style_context().add_class("gem-gut-stop-btn")
        _set_a11y(btn_stop_top, "gem-gutenberg:stop-top", "Instant O(1) stop for Lume narration and Zoe study")
        btn_stop_top.connect("clicked", lambda *_: self.stop_narration())
        tbar.pack_end(btn_stop_top, False, False, 0)

        btn_lume = Gtk.Button(label="Lume EQ")
        btn_lume.set_relief(Gtk.ReliefStyle.NONE)
        btn_lume.get_style_context().add_class("gem-gut-pill")
        _set_a11y(btn_lume, "gem-gutenberg:open-lume", "Open GEM Lume Voice Studio and 5-band EQ")
        btn_lume.connect("clicked", lambda *_: self._open_lume_studio())
        tbar.pack_end(btn_lume, False, False, 0)

        root.pack_start(tbar, False, False, 0)

        # ---- Main 4-Mode Stack ----
        self._stack = Gtk.Stack()
        self._stack.set_transition_type(Gtk.StackTransitionType.NONE)
        self._stack.set_hexpand(True)
        self._stack.set_vexpand(True)

        self._stack.add_named(self._build_catalog_page(), "catalog")
        self._stack.add_named(self._build_reader_page(), "reader")
        self._stack.add_named(self._build_zoe_self_page(), "zoe_self")
        self._stack.add_named(self._build_journal_page(), "journal")
        root.pack_start(self._stack, True, True, 0)

        # Pre-load initial book (Frankenstein bundled classic) into Reader silently so Reader is immediately live
        self.open_book(CURATED_GUTENBERG_CLASSICS[0]["id"], allow_download=False, switch_to_reader=False)
        self.set_mode("catalog")
        self._render_catalog_cards(self._catalog_items)
        self._refresh_zoe_self_queue()
        self._refresh_journal_view()

    # ------------------------------------------------------------------
    # Mode 1: Catalog & Shelves
    # ------------------------------------------------------------------

    def _build_catalog_page(self) -> Any:
        Gtk = self._Gtk
        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        outer.set_border_width(12)

        # Hero banner
        hero = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        hero.get_style_context().add_class("gem-gut-hero")
        hleft = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
        htitle = Gtk.Label(xalign=0.0)
        htitle.set_markup(
            "<big><b>Project Gutenberg Public-Domain Library</b></big>"
        )
        hsub = Gtk.Label(
            label=(
                "75,000+ free classic books with Lume as the native voice (120+ voices, 5-band C99 EQ, "
                "Zoe Signature Studio) and Zoe integrated to read aloud to any listener or study books for herself."
            ),
            xalign=0.0,
        )
        hsub.set_line_wrap(True)
        hsub.set_opacity(0.84)
        hleft.pack_start(htitle, False, False, 0)
        hleft.pack_start(hsub, False, False, 0)
        hero.pack_start(hleft, True, True, 0)

        hright = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        hright.set_valign(Gtk.Align.CENTER)
        b_zoe_pick = Gtk.Button(label="Let Zoe Pick & Study")
        b_zoe_pick.set_relief(Gtk.ReliefStyle.NONE)
        b_zoe_pick.get_style_context().add_class("gem-gut-pill")
        b_zoe_pick.get_style_context().add_class("gem-gut-pill-zoe")
        _set_a11y(b_zoe_pick, "gem-gutenberg:hero-zoe-pick", "Open Zoe self-reading studio so Zoe can pick a book for herself")
        b_zoe_pick.connect("clicked", lambda *_: self.set_mode("zoe_self"))
        hright.pack_start(b_zoe_pick, False, False, 0)
        hero.pack_end(hright, False, False, 0)
        outer.pack_start(hero, False, False, 0)

        # Search row
        srow = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self._search_entry = Gtk.Entry()
        self._search_entry.set_placeholder_text("Search 75,000+ Gutenberg books by title, author, or subject (e.g., Shelley, Plato, Shakespeare, Einstein)...")
        _set_a11y(self._search_entry, "gem-gutenberg:search-entry", "Search Project Gutenberg catalog")
        self._search_entry.connect("activate", lambda *_: self.search_catalog(self._search_entry.get_text()))
        srow.pack_start(self._search_entry, True, True, 0)

        self._btn_search = Gtk.Button(label="Search Online")
        self._btn_search.set_relief(Gtk.ReliefStyle.NONE)
        self._btn_search.get_style_context().add_class("gem-gut-pill")
        self._btn_search.get_style_context().add_class("gem-gut-pill-primary")
        self._btn_search.connect("clicked", lambda *_: self.search_catalog(self._search_entry.get_text()))
        srow.pack_start(self._btn_search, False, False, 0)

        b_local = Gtk.Button(label="My Local Shelf")
        b_local.set_relief(Gtk.ReliefStyle.NONE)
        b_local.get_style_context().add_class("gem-gut-pill")
        b_local.connect("clicked", lambda *_: self.show_local_shelf())
        srow.pack_start(b_local, False, False, 0)

        b_classics = Gtk.Button(label="12 Instant Classics")
        b_classics.set_relief(Gtk.ReliefStyle.NONE)
        b_classics.get_style_context().add_class("gem-gut-pill")
        b_classics.connect("clicked", lambda *_: self.show_curated_classics())
        srow.pack_start(b_classics, False, False, 0)
        outer.pack_start(srow, False, False, 0)

        # Bookshelf topic pills
        shelf_scroll = Gtk.ScrolledWindow()
        shelf_scroll.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.NEVER)
        shelf_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self._shelf_buttons: dict[str, Any] = {}
        for slug, label in GUTENBERG_BOOKSHELVES:
            sb = Gtk.Button(label=label)
            sb.set_relief(Gtk.ReliefStyle.NONE)
            sb.get_style_context().add_class("gem-gut-pill")
            sb.connect("clicked", lambda _b, t=slug: self._on_shelf_clicked(t))
            shelf_box.pack_start(sb, False, False, 0)
            self._shelf_buttons[slug] = sb
        shelf_scroll.add(shelf_box)
        outer.pack_start(shelf_scroll, False, False, 0)

        self._catalog_meta_lbl = Gtk.Label(label="Showing 12 instant offline classics (search online for all 75,000+ books).", xalign=0.0)
        self._catalog_meta_lbl.set_opacity(0.75)
        outer.pack_start(self._catalog_meta_lbl, False, False, 0)

        # Scrollable card flow
        sc = Gtk.ScrolledWindow()
        sc.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self._catalog_flow = Gtk.FlowBox()
        self._catalog_flow.set_valign(Gtk.Align.START)
        self._catalog_flow.set_selection_mode(Gtk.SelectionMode.NONE)
        self._catalog_flow.set_homogeneous(True)
        self._catalog_flow.set_min_children_per_line(1)
        self._catalog_flow.set_max_children_per_line(3)
        self._catalog_flow.set_column_spacing(10)
        self._catalog_flow.set_row_spacing(10)
        sc.add(self._catalog_flow)
        outer.pack_start(sc, True, True, 0)
        return outer

    def _on_shelf_clicked(self, topic: str) -> None:
        self._active_topic = topic
        for slug, btn in self._shelf_buttons.items():
            sc = btn.get_style_context()
            if slug == topic:
                sc.add_class("gem-gut-pill-active")
            else:
                sc.remove_class("gem-gut-pill-active")
        if topic == "all" and not str(self._search_entry.get_text() or "").strip():
            self.show_curated_classics()
        else:
            self.search_catalog(self._search_entry.get_text(), topic=topic)

    def show_curated_classics(self) -> list[dict[str, Any]]:
        items = search_curated_classics()
        self._catalog_items = items
        self._catalog_meta_lbl.set_text(
            f"Showing {len(items)} bundled public-domain classics (1-click full-text Gutenberg download inside Reader)."
        )
        self._render_catalog_cards(items)
        return items

    def show_local_shelf(self) -> list[dict[str, Any]]:
        items = self.store.list_local_books()
        self._catalog_items = items
        if items:
            self._catalog_meta_lbl.set_text(f"Showing {len(items)} cached local books in {self.store.root}.")
        else:
            self._catalog_meta_lbl.set_text("No local books downloaded yet. Open any classic or search online to save books.")
        self._render_catalog_cards(items)
        return items

    def search_catalog(self, query: str = "", *, topic: str = "", offline_only: bool = False) -> None:
        q = str(query or "").strip()
        tp = topic or ("" if self._active_topic == "all" else self._active_topic)
        use_offline = offline_only or _in_test_runner()
        self._emit_status(f"Searching Project Gutenberg for '{q or tp or 'popular'}'...")
        if use_offline:
            res = search_gutenberg_catalog(q, topic=tp, offline_only=True)
            self._apply_catalog_results(res)
            return

        self._btn_search.set_sensitive(False)

        def _worker() -> None:
            res = search_gutenberg_catalog(q, topic=tp, offline_only=False)

            def _done() -> bool:
                if self._destroyed:
                    return False
                self._btn_search.set_sensitive(True)
                self._apply_catalog_results(res)
                return False

            self._GLib.idle_add(_done)

        threading.Thread(target=_worker, name="gem-gutenberg-search", daemon=True).start()

    def _apply_catalog_results(self, res: dict[str, Any]) -> None:
        items = list(res.get("results") or [])
        self._catalog_items = items
        src = str(res.get("source") or "catalog")
        total = int(res.get("total") or len(items))
        self._catalog_meta_lbl.set_text(
            f"Found {len(items)} books (total catalog matches: {total:,} · source: {src})."
        )
        self._render_catalog_cards(items)
        self._emit_status(f"Loaded {len(items)} Gutenberg books ({src}).")

    def _render_catalog_cards(self, items: list[dict[str, Any]]) -> None:
        Gtk = self._Gtk
        for child in list(self._catalog_flow.get_children()):
            self._catalog_flow.remove(child)

        if not items:
            empty = Gtk.Label(label="No matching books found. Try another title, author, or click '12 Instant Classics'.")
            empty.set_opacity(0.75)
            self._catalog_flow.add(empty)
            self._catalog_flow.show_all()
            return

        local_ids = {int(b.get("id") or 0): b for b in self.store.list_local_books()}
        zoe_q = set(self.store.get_zoe_queue())

        for item in items:
            bid = int(item.get("id") or 0)
            title = str(item.get("title") or f"Book #{bid}")
            authors = ", ".join(item.get("authors") or ["Unknown Author"])
            summary = str(item.get("summary") or "")
            local_rec = local_ids.get(bid)

            card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
            card.get_style_context().add_class("gem-gut-card")

            top_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
            b_id = Gtk.Label(label=f"PG #{bid}")
            b_id.get_style_context().add_class("gem-gut-badge")
            b_id.get_style_context().add_class("gem-gut-badge-blue")
            top_row.pack_start(b_id, False, False, 0)

            if local_rec and not local_rec.get("is_sample"):
                st_txt = f"LOCAL FULL · {local_rec.get('chapter_count', 1)} ch"
            elif bid in CURATED_BY_ID:
                st_txt = "INSTANT CLASSIC"
            else:
                st_txt = "ONLINE FULL TEXT"
            b_st = Gtk.Label(label=st_txt)
            b_st.get_style_context().add_class("gem-gut-badge")
            b_st.get_style_context().add_class("gem-gut-badge-pink")
            top_row.pack_end(b_st, False, False, 0)
            card.pack_start(top_row, False, False, 0)

            tlbl = Gtk.Label(xalign=0.0)
            tlbl.set_markup(f"<b>{_html.escape(title)}</b>")
            tlbl.set_line_wrap(True)
            tlbl.set_max_width_chars(34)
            card.pack_start(tlbl, False, False, 0)

            albl = Gtk.Label(label=authors, xalign=0.0)
            albl.set_opacity(0.78)
            albl.set_line_wrap(True)
            card.pack_start(albl, False, False, 0)

            if summary:
                slbl = Gtk.Label(label=summary[:160], xalign=0.0)
                slbl.set_opacity(0.70)
                slbl.set_line_wrap(True)
                slbl.set_max_width_chars(38)
                card.pack_start(slbl, False, False, 0)

            act_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
            b_open = Gtk.Button(label="Open")
            b_open.set_relief(Gtk.ReliefStyle.NONE)
            b_open.get_style_context().add_class("gem-gut-pill")
            b_open.get_style_context().add_class("gem-gut-pill-primary")
            b_open.connect("clicked", lambda _b, it=dict(item): self._on_open_catalog_book(it, auto_read=False))
            act_row.pack_start(b_open, False, False, 0)

            b_read = Gtk.Button(label="Read Aloud")
            b_read.set_relief(Gtk.ReliefStyle.NONE)
            b_read.get_style_context().add_class("gem-gut-pill")
            b_read.get_style_context().add_class("gem-gut-pill-zoe")
            b_read.connect("clicked", lambda _b, it=dict(item): self._on_open_catalog_book(it, auto_read=True))
            act_row.pack_start(b_read, False, False, 0)

            b_q = Gtk.Button(label="In Zoe Queue" if bid in zoe_q else "+ Zoe Queue")
            b_q.set_relief(Gtk.ReliefStyle.NONE)
            b_q.get_style_context().add_class("gem-gut-pill")
            b_q.connect("clicked", lambda _b, book_id=bid: self._toggle_zoe_queue(book_id))
            act_row.pack_end(b_q, False, False, 0)

            card.pack_end(act_row, False, False, 0)
            self._catalog_flow.add(card)

        self._catalog_flow.show_all()

    def _toggle_zoe_queue(self, book_id: int) -> None:
        q = self.store.get_zoe_queue()
        if book_id in q:
            self.store.remove_from_zoe_queue(book_id)
            self._emit_status(f"Removed Gutenberg #{book_id} from Zoe's self-study queue.")
        else:
            self.store.add_to_zoe_queue(book_id)
            self._emit_status(f"Added Gutenberg #{book_id} to Zoe's self-study queue.")
        self._render_catalog_cards(self._catalog_items)
        self._refresh_zoe_self_queue()

    def _on_open_catalog_book(self, item: dict[str, Any], *, auto_read: bool = False) -> None:
        bid = int(item.get("id") or 0)
        needs_net = (not self.store.is_downloaded(bid)) and (bid not in CURATED_BY_ID)
        if not needs_net or _in_test_runner():
            self.open_book(bid, meta=item, allow_download=False, switch_to_reader=True)
            if auto_read:
                self.start_listener_narration()
            return

        self._emit_status(f"Downloading Project Gutenberg #{bid} ({item.get('title', '')})...")

        def _worker() -> None:
            err = ""
            try:
                self.store.ensure_book(bid, meta=item, allow_download=True)
            except Exception as exc:
                err = str(exc)[:180]

            def _done() -> bool:
                if self._destroyed:
                    return False
                if err:
                    self._emit_status(f"Download failed for #{bid}: {err}")
                    return False
                self.open_book(bid, meta=item, allow_download=False, switch_to_reader=True)
                self._render_catalog_cards(self._catalog_items)
                if auto_read:
                    self.start_listener_narration()
                return False

            self._GLib.idle_add(_done)

        threading.Thread(target=_worker, name=f"gem-gutenberg-dl-{bid}", daemon=True).start()

    # ------------------------------------------------------------------
    # Mode 2: Book Reader + Native Lume Voice Deck + Zoe Companion
    # ------------------------------------------------------------------

    def _build_reader_page(self) -> Any:
        Gtk = self._Gtk
        Pango = self._Pango
        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)

        # ---- Row 1: Book Title + Audience + Playback Transport ----
        bar1 = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        bar1.get_style_context().add_class("gem-gut-subbar")

        self._reader_book_lbl = Gtk.Label(xalign=0.0)
        self._reader_book_lbl.set_ellipsize(Pango.EllipsizeMode.END)
        bar1.pack_start(self._reader_book_lbl, True, True, 2)

        aud_lbl = Gtk.Label(label="Read to:")
        aud_lbl.set_opacity(0.75)
        bar1.pack_start(aud_lbl, False, False, 0)

        self._audience_combo = Gtk.ComboBoxText.new_with_entry()
        for preset in AUDIENCE_PRESETS:
            self._audience_combo.append_text(preset)
        aud_entry = self._audience_combo.get_child()
        if aud_entry is not None:
            aud_entry.set_width_chars(14)
            aud_entry.set_text(self.store.get_last_audience())
            _set_a11y(aud_entry, "gem-gutenberg:audience-entry", "Name of listener Zoe will read aloud to")
        bar1.pack_start(self._audience_combo, False, False, 0)

        self._btn_play = Gtk.Button(label="Read Aloud (Lume)")
        self._btn_play.set_relief(Gtk.ReliefStyle.NONE)
        self._btn_play.get_style_context().add_class("gem-gut-pill")
        self._btn_play.get_style_context().add_class("gem-gut-pill-zoe")
        _set_a11y(self._btn_play, "gem-gutenberg:play", "Start Zoe narrating aloud via Lume")
        self._btn_play.connect("clicked", lambda *_: self.start_listener_narration())
        bar1.pack_start(self._btn_play, False, False, 0)

        self._btn_pause = Gtk.Button(label="Pause")
        self._btn_pause.set_relief(Gtk.ReliefStyle.NONE)
        self._btn_pause.get_style_context().add_class("gem-gut-pill")
        _set_a11y(self._btn_pause, "gem-gutenberg:pause", "Pause or resume Lume narration")
        self._btn_pause.connect("clicked", lambda *_: self.toggle_pause_narration())
        bar1.pack_start(self._btn_pause, False, False, 0)

        b_prev_p = Gtk.Button(label="< Para")
        b_prev_p.set_relief(Gtk.ReliefStyle.NONE)
        b_prev_p.get_style_context().add_class("gem-gut-pill")
        b_prev_p.connect("clicked", lambda *_: self.step_paragraph(-1))
        bar1.pack_start(b_prev_p, False, False, 0)

        b_next_p = Gtk.Button(label="Para >")
        b_next_p.set_relief(Gtk.ReliefStyle.NONE)
        b_next_p.get_style_context().add_class("gem-gut-pill")
        b_next_p.connect("clicked", lambda *_: self.step_paragraph(1))
        bar1.pack_start(b_next_p, False, False, 0)

        self._btn_dl_full = Gtk.Button(label="Download Full eBook")
        self._btn_dl_full.set_relief(Gtk.ReliefStyle.NONE)
        self._btn_dl_full.set_no_show_all(True)
        self._btn_dl_full.get_style_context().add_class("gem-gut-pill")
        self._btn_dl_full.get_style_context().add_class("gem-gut-pill-primary")
        self._btn_dl_full.connect("clicked", lambda *_: self.download_full_current_book())
        bar1.pack_end(self._btn_dl_full, False, False, 0)

        outer.pack_start(bar1, False, False, 0)

        # ---- Row 2: Native Lume Voice, Studio FX, Speed & Font Controls ----
        bar2 = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        bar2.get_style_context().add_class("gem-gut-subbar")

        self._zoe_voice_chk = Gtk.CheckButton(label="Zoe Signature Voice")
        self._zoe_voice_chk.set_active(bool(self.lume.prefs.get("use_zoe_special", True)))
        _set_a11y(self._zoe_voice_chk, "gem-gutenberg:zoe-voice-toggle", "Use Zoe Signature Studio locked Lume voice")
        self._zoe_voice_chk.connect("toggled", self._on_lume_voice_changed)
        bar2.pack_start(self._zoe_voice_chk, False, False, 0)

        v_lbl = Gtk.Label(label="Lume Voice:")
        v_lbl.set_opacity(0.75)
        bar2.pack_start(v_lbl, False, False, 0)

        self._voice_combo = Gtk.ComboBoxText()
        _set_a11y(self._voice_combo, "gem-gutenberg:voice-combo", "Select native Lume voice from 120+ voice catalog")
        self._populate_lume_voices()
        self._voice_combo.connect("changed", self._on_lume_voice_changed)
        bar2.pack_start(self._voice_combo, False, False, 0)

        fx_lbl = Gtk.Label(label="FX:")
        fx_lbl.set_opacity(0.75)
        bar2.pack_start(fx_lbl, False, False, 0)

        self._fx_combo = Gtk.ComboBoxText()
        eff_fx = str(self.lume.active_voice_settings().get("effect") or "zoe_3d_master")
        fx_active_idx = 0
        for idx, (fkey, flbl) in enumerate(AUDIOBOOK_FX_PRESETS):
            self._fx_combo.append(fkey, flbl)
            if fkey == eff_fx:
                fx_active_idx = idx
        self._fx_combo.set_active(fx_active_idx)
        self._fx_combo.connect("changed", self._on_lume_fx_changed)
        bar2.pack_start(self._fx_combo, False, False, 0)

        spd_lbl = Gtk.Label(label="Speed:")
        spd_lbl.set_opacity(0.75)
        bar2.pack_start(spd_lbl, False, False, 0)

        self._rate_spin = Gtk.SpinButton.new_with_range(-40, 40, 5)
        self._rate_spin.set_value(int(self.lume.active_voice_settings().get("rate_pct") or 0))
        self._rate_spin.connect("value-changed", self._on_lume_rate_changed)
        bar2.pack_start(self._rate_spin, False, False, 0)

        self._commentary_chk = Gtk.CheckButton(label="Zoe Chapter Notes")
        self._commentary_chk.set_active(True)
        bar2.pack_start(self._commentary_chk, False, False, 0)

        b_font_dn = Gtk.Button(label="A-")
        b_font_dn.set_relief(Gtk.ReliefStyle.NONE)
        b_font_dn.get_style_context().add_class("gem-gut-pill")
        b_font_dn.connect("clicked", lambda *_: self._adjust_reader_font(-2))
        b_font_up = Gtk.Button(label="A+")
        b_font_up.set_relief(Gtk.ReliefStyle.NONE)
        b_font_up.get_style_context().add_class("gem-gut-pill")
        b_font_up.connect("clicked", lambda *_: self._adjust_reader_font(2))
        bar2.pack_end(b_font_up, False, False, 0)
        bar2.pack_end(b_font_dn, False, False, 0)

        outer.pack_start(bar2, False, False, 0)

        # ---- Synchronized Live Caption + Progress Strip ----
        cap_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        cap_box.set_border_width(6)
        self._caption_lbl = Gtk.Label(label="Lume Caption: Select a chapter and click Read Aloud (Lume).", xalign=0.0)
        self._caption_lbl.get_style_context().add_class("gem-gut-caption")
        self._caption_lbl.set_ellipsize(Pango.EllipsizeMode.END)
        self._caption_lbl.set_hexpand(True)
        _set_a11y(self._caption_lbl, "gem-gutenberg:live-caption", "Synchronized Lume live speech caption")
        cap_box.pack_start(self._caption_lbl, True, True, 0)

        self._progress_lbl = Gtk.Label(label="Ch 1/1 · Para 1/1 · 0.0%", xalign=1.0)
        self._progress_lbl.get_style_context().add_class("gem-gut-mono")
        self._progress_lbl.set_opacity(0.80)
        cap_box.pack_end(self._progress_lbl, False, False, 4)
        outer.pack_start(cap_box, False, False, 0)

        # ---- Split Paned: Chapters & In-Book Grep (Left) | Text Canvas (Right) ----
        paned = Gtk.Paned(orientation=Gtk.Orientation.HORIZONTAL)
        paned.set_position(250)

        # Left sidebar
        side = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        side.set_border_width(8)
        side.set_size_request(200, -1)

        grep_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
        self._grep_entry = Gtk.Entry()
        self._grep_entry.set_placeholder_text("Find in book...")
        self._grep_entry.connect("activate", lambda *_: self.grep_current_book(self._grep_entry.get_text()))
        grep_row.pack_start(self._grep_entry, True, True, 0)
        b_grep = Gtk.Button(label="Find")
        b_grep.set_relief(Gtk.ReliefStyle.NONE)
        b_grep.get_style_context().add_class("gem-gut-pill")
        b_grep.connect("clicked", lambda *_: self.grep_current_book(self._grep_entry.get_text()))
        grep_row.pack_end(b_grep, False, False, 0)
        side.pack_start(grep_row, False, False, 0)

        self._grep_status_lbl = Gtk.Label(label="Chapters", xalign=0.0)
        self._grep_status_lbl.set_opacity(0.75)
        side.pack_start(self._grep_status_lbl, False, False, 0)

        ch_sc = Gtk.ScrolledWindow()
        ch_sc.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self._chapter_list = Gtk.ListBox()
        self._chapter_list.set_selection_mode(Gtk.SelectionMode.SINGLE)
        self._chapter_list.connect("row-activated", self._on_chapter_row_activated)
        ch_sc.add(self._chapter_list)
        side.pack_start(ch_sc, True, True, 0)
        paned.pack1(side, False, False)

        # Right reader canvas + Zoe Companion Bar
        rbox = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        rbox.set_border_width(8)

        text_sc = Gtk.ScrolledWindow()
        text_sc.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        self._reader_tv = Gtk.TextView()
        self._reader_tv.set_editable(False)
        self._reader_tv.set_cursor_visible(False)
        self._reader_tv.set_wrap_mode(Gtk.WrapMode.WORD)
        self._reader_tv.set_left_margin(22)
        self._reader_tv.set_right_margin(22)
        self._reader_tv.set_top_margin(16)
        self._reader_tv.set_bottom_margin(18)
        self._reader_tv.set_pixels_above_lines(4)
        self._reader_tv.set_pixels_below_lines(10)
        self._reader_tv.get_style_context().add_class("gem-gut-reader-text")
        _set_a11y(self._reader_tv, "gem-gutenberg:reader-text", "Active Project Gutenberg chapter text")
        self._reader_buf = self._reader_tv.get_buffer()
        self._tag_heading = self._reader_buf.create_tag("chapter_heading", weight=Pango.Weight.BOLD, scale=1.22)
        self._tag_active = self._reader_buf.create_tag("active_para", paragraph_background_rgba=self._make_rgba(0.925, 0.282, 0.600, 0.16))
        self._reader_tv.connect("button-release-event", self._on_reader_clicked)
        text_sc.add(self._reader_tv)
        rbox.pack_start(text_sc, True, True, 0)

        # Zoe Companion Ask Bar
        zoe_bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self._ask_zoe_entry = Gtk.Entry()
        self._ask_zoe_entry.set_placeholder_text("Ask Zoe about this passage (barge-in pauses Lume, Zoe answers aloud)...")
        _set_a11y(self._ask_zoe_entry, "gem-gutenberg:ask-zoe-entry", "Ask Zoe a question about the current passage")
        self._ask_zoe_entry.connect("activate", lambda *_: self.ask_zoe_current_passage(self._ask_zoe_entry.get_text()))
        zoe_bar.pack_start(self._ask_zoe_entry, True, True, 0)

        self._btn_ask_zoe = Gtk.Button(label="Ask Zoe (Lume)")
        self._btn_ask_zoe.set_relief(Gtk.ReliefStyle.NONE)
        self._btn_ask_zoe.get_style_context().add_class("gem-gut-pill")
        self._btn_ask_zoe.get_style_context().add_class("gem-gut-pill-zoe")
        self._btn_ask_zoe.connect("clicked", lambda *_: self.ask_zoe_current_passage(self._ask_zoe_entry.get_text()))
        zoe_bar.pack_start(self._btn_ask_zoe, False, False, 0)

        self._btn_zoe_reflect = Gtk.Button(label="Zoe Chapter Note")
        self._btn_zoe_reflect.set_relief(Gtk.ReliefStyle.NONE)
        self._btn_zoe_reflect.get_style_context().add_class("gem-gut-pill")
        self._btn_zoe_reflect.connect("clicked", lambda *_: self.trigger_zoe_chapter_reflection())
        zoe_bar.pack_start(self._btn_zoe_reflect, False, False, 0)
        rbox.pack_start(zoe_bar, False, False, 0)

        self._zoe_reply_lbl = Gtk.Label(label="", xalign=0.0)
        self._zoe_reply_lbl.set_line_wrap(True)
        self._zoe_reply_lbl.set_opacity(0.86)
        rbox.pack_start(self._zoe_reply_lbl, False, False, 2)

        paned.pack2(rbox, True, False)
        outer.pack_start(paned, True, True, 0)
        return outer

    def _make_rgba(self, r: float, g: float, b: float, a: float) -> Any:
        rgba = self._Gdk.RGBA()
        rgba.red, rgba.green, rgba.blue, rgba.alpha = r, g, b, a
        return rgba

    def _populate_lume_voices(self) -> None:
        self._syncing_controls = True
        try:
            self._voice_combo.remove_all()
            self._voice_ids = []
            voices = self.lume.list_voices()
            active_vid = str(self.lume.active_voice_settings().get("voice_id") or DEFAULT_LUME_VOICE_ID)
            active_idx = 0
            # Prioritize local & Zoe signature voices at the top, keep full catalog reachable
            ordered = sorted(voices, key=lambda v: (0 if v.family in ("zoe_signature", "private_master") else (1 if v.is_local else 2), v.display_name.lower()))
            for idx, v in enumerate(ordered[:80]):
                tag = "LOCAL" if v.is_local else "CLOUD"
                self._voice_combo.append(v.id, f"{v.display_name} [{tag}]")
                self._voice_ids.append(v.id)
                if v.id == active_vid:
                    active_idx = idx
            if self._voice_ids:
                self._voice_combo.set_active(active_idx)
        finally:
            self._syncing_controls = False

    def _on_lume_voice_changed(self, *_args: Any) -> None:
        if self._syncing_controls:
            return
        use_zoe = bool(self._zoe_voice_chk.get_active())
        vid = self._voice_combo.get_active_id() or DEFAULT_LUME_VOICE_ID
        self.controller.configure_lume_voice(use_zoe_special=use_zoe, voice_id=vid)
        self._emit_status(f"Lume native voice set to {vid} ({'Zoe Special' if use_zoe else 'Catalog'}).")

    def _on_lume_fx_changed(self, *_args: Any) -> None:
        if self._syncing_controls:
            return
        fkey = self._fx_combo.get_active_id()
        if fkey:
            self.controller.configure_lume_voice(effect=fkey)
            self._emit_status(f"Lume Studio FX set to {fkey}.")

    def _on_lume_rate_changed(self, *_args: Any) -> None:
        if self._syncing_controls:
            return
        rate = int(self._rate_spin.get_value())
        self.controller.configure_lume_voice(rate_pct=rate)

    def _adjust_reader_font(self, delta: int) -> None:
        self._reader_font_pt = max(12, min(24, self._reader_font_pt + int(delta)))
        fd = self._Pango.FontDescription(f"Serif {self._reader_font_pt}")
        self._reader_tv.override_font(fd)

    def _get_selected_audience(self) -> str:
        entry = self._audience_combo.get_child()
        txt = str(entry.get_text() if entry is not None else self._audience_combo.get_active_text() or "").strip()
        return txt or "You"

    def open_book(
        self,
        book_id: int | str,
        *,
        meta: dict[str, Any] | None = None,
        allow_download: bool = False,
        switch_to_reader: bool = True,
    ) -> dict[str, Any]:
        """Open a Gutenberg book in the Reader and restore its saved bookmark position."""
        loaded = self.store.load_book(book_id, allow_download=allow_download, meta=meta)
        self._current_book = loaded["meta"]
        self._current_chapters = loaded["chapters"]
        bm = loaded["bookmark"]
        self._current_chapter_idx = max(0, min(len(self._current_chapters) - 1, int(bm.get("chapter_index") or 0)))
        self._current_para_idx = max(0, int(bm.get("paragraph_index") or 0))

        authors = ", ".join(self._current_book.get("authors") or ["Unknown Author"])
        sample_tag = " [Sample · Click Download Full]" if self._current_book.get("is_sample") else " [Full Text]"
        self._reader_book_lbl.set_markup(
            f"<b>{_html.escape(str(self._current_book['title']))}</b>  "
            f"<span alpha='70%'>{_html.escape(authors)}{_html.escape(sample_tag)}</span>"
        )
        self._btn_dl_full.set_visible(bool(self._current_book.get("is_sample")))
        self._populate_chapter_list()
        self._render_current_chapter()
        if switch_to_reader:
            self.set_mode("reader")
        self._emit_status(f"Opened '{self._current_book['title']}' ({len(self._current_chapters)} chapters).")
        return {"ok": True, "book": self._current_book, "chapters": len(self._current_chapters)}

    def _populate_chapter_list(self) -> None:
        Gtk = self._Gtk
        for child in list(self._chapter_list.get_children()):
            self._chapter_list.remove(child)
        for ch in self._current_chapters:
            row = Gtk.ListBoxRow()
            row._chapter_index = ch.index
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
            box.set_border_width(5)
            tl = Gtk.Label(label=ch.title[:44], xalign=0.0)
            tl.set_ellipsize(self._Pango.EllipsizeMode.END)
            ml = Gtk.Label(label=f"{len(ch.paragraphs)} paras · {ch.est_minutes} min", xalign=0.0)
            ml.set_opacity(0.66)
            box.pack_start(tl, False, False, 0)
            box.pack_start(ml, False, False, 0)
            row.add(box)
            self._chapter_list.add(row)
        self._chapter_list.show_all()
        sel_row = self._chapter_list.get_row_at_index(self._current_chapter_idx)
        if sel_row is not None:
            self._chapter_list.select_row(sel_row)

    def _on_chapter_row_activated(self, _box: Any, row: Any) -> None:
        idx = int(getattr(row, "_chapter_index", 0))
        self.select_chapter(idx, paragraph_index=0)

    def select_chapter(self, chapter_index: int, *, paragraph_index: int = 0) -> None:
        if not self._current_chapters:
            return
        self._current_chapter_idx = max(0, min(len(self._current_chapters) - 1, int(chapter_index)))
        ch = self._current_chapters[self._current_chapter_idx]
        self._current_para_idx = max(0, min(max(0, len(ch.paragraphs) - 1), int(paragraph_index)))
        self._render_current_chapter()

    def _render_current_chapter(self) -> None:
        if not self._current_chapters:
            return
        ch = self._current_chapters[self._current_chapter_idx]
        buf = self._reader_buf
        buf.set_text("")
        self._para_offsets = []

        # Chapter heading
        it = buf.get_end_iter()
        buf.insert_with_tags(it, f"{ch.title}\n\n", self._tag_heading)
        for pidx, para in enumerate(ch.paragraphs):
            start_off = buf.get_char_count()
            buf.insert(buf.get_end_iter(), f"{para}\n\n")
            end_off = buf.get_char_count()
            self._para_offsets.append((start_off, end_off))

        self._highlight_paragraph(self._current_para_idx, scroll=True)

    def _highlight_paragraph(self, paragraph_index: int, *, scroll: bool = True) -> None:
        if not self._current_chapters or not self._para_offsets:
            return
        ch = self._current_chapters[self._current_chapter_idx]
        pidx = max(0, min(len(self._para_offsets) - 1, int(paragraph_index)))
        self._current_para_idx = pidx
        buf = self._reader_buf
        buf.remove_tag(self._tag_active, buf.get_start_iter(), buf.get_end_iter())
        s_off, e_off = self._para_offsets[pidx]
        s_it = buf.get_iter_at_offset(s_off)
        e_it = buf.get_iter_at_offset(e_off)
        buf.apply_tag(self._tag_active, s_it, e_it)
        if scroll:
            self._reader_tv.scroll_to_iter(s_it, 0.15, True, 0.0, 0.25)
        pct = ((self._current_chapter_idx + ((pidx + 1) / float(max(1, len(ch.paragraphs))))) / float(max(1, len(self._current_chapters)))) * 100.0
        self._progress_lbl.set_text(
            f"Ch {self._current_chapter_idx + 1}/{len(self._current_chapters)} · Para {pidx + 1}/{len(ch.paragraphs)} · {pct:.1f}%"
        )

    def _on_reader_clicked(self, _tv: Any, _ev: Any) -> bool:
        mark = self._reader_buf.get_insert()
        off = self._reader_buf.get_iter_at_mark(mark).get_offset()
        for pidx, (s_off, e_off) in enumerate(self._para_offsets):
            if s_off <= off <= e_off:
                self._highlight_paragraph(pidx, scroll=False)
                break
        return False

    def step_paragraph(self, delta: int) -> None:
        if not self._current_chapters:
            return
        ch = self._current_chapters[self._current_chapter_idx]
        nxt = self._current_para_idx + int(delta)
        if nxt < 0:
            if self._current_chapter_idx > 0:
                prev_ch = self._current_chapters[self._current_chapter_idx - 1]
                self.select_chapter(self._current_chapter_idx - 1, paragraph_index=max(0, len(prev_ch.paragraphs) - 1))
        elif nxt >= len(ch.paragraphs):
            if self._current_chapter_idx + 1 < len(self._current_chapters):
                self.select_chapter(self._current_chapter_idx + 1, paragraph_index=0)
        else:
            self._highlight_paragraph(nxt, scroll=True)

    def grep_current_book(self, query: str) -> dict[str, Any]:
        if not self._current_book:
            return {"ok": False, "match_count": 0, "hits": []}
        hits = self.store.grep_book(self._current_book["id"], query, max_hits=30)
        if hits:
            first = hits[0]
            self._grep_status_lbl.set_text(f"Found {len(hits)} matches (jumped to Ch {first['chapter_index'] + 1})")
            self.select_chapter(first["chapter_index"], paragraph_index=first["paragraph_index"])
        else:
            self._grep_status_lbl.set_text(f"0 matches for '{query}'")
        return {"ok": True, "match_count": len(hits), "hits": hits}

    def download_full_current_book(self) -> None:
        if not self._current_book or _in_test_runner():
            return
        bid = int(self._current_book["id"])
        meta = dict(self._current_book)
        self._btn_dl_full.set_sensitive(False)
        self._emit_status(f"Downloading full Project Gutenberg text for #{bid}...")

        def _worker() -> None:
            err = ""
            try:
                self.store.ensure_book(bid, meta=meta, allow_download=True, force_download=True)
            except Exception as exc:
                err = str(exc)[:180]

            def _done() -> bool:
                if self._destroyed:
                    return False
                self._btn_dl_full.set_sensitive(True)
                if err:
                    self._emit_status(f"Full download failed: {err}")
                else:
                    self.open_book(bid, allow_download=False, switch_to_reader=True)
                    self._render_catalog_cards(self._catalog_items)
                    self._emit_status(f"Downloaded full eBook #{bid} cleanly.")
                return False

            self._GLib.idle_add(_done)

        threading.Thread(target=_worker, name=f"gem-gutenberg-full-{bid}", daemon=True).start()

    def start_listener_narration(self, *, no_audio: bool = False) -> dict[str, Any]:
        if not self._current_book:
            return {"ok": False, "error": "No book open"}
        aud = self._get_selected_audience()
        use_zoe = bool(self._zoe_voice_chk.get_active())
        vid = self._voice_combo.get_active_id() or DEFAULT_LUME_VOICE_ID
        fkey = self._fx_combo.get_active_id() or "zoe_3d_master"
        res = self.controller.start_reading_to_listener(
            self._current_book["id"],
            audience=aud,
            chapter_index=self._current_chapter_idx,
            paragraph_index=self._current_para_idx,
            voice_id=vid,
            use_zoe_special=use_zoe,
            effect=fkey,
            speak_intro=True,
            zoe_chapter_commentary=bool(self._commentary_chk.get_active()),
            blocking=False,
            no_audio=no_audio or _in_test_runner(),
        )
        self._emit_status(f"Zoe reading '{self._current_book['title']}' aloud to {aud} via Lume.")
        return res

    def toggle_pause_narration(self) -> str:
        st = self.controller.toggle_pause()
        self._btn_pause.set_label("Resume" if st == "PAUSED" else "Pause")
        self._emit_status(f"Narration state: {st}")
        return st

    def stop_narration(self) -> dict[str, Any]:
        res = self.controller.stop(reason="ui_stop")
        self._btn_pause.set_label("Pause")
        self._emit_status("Stopped Lume narration (O(1) preempt).")
        return res

    def ask_zoe_current_passage(self, question: str, *, speak_reply: bool = True) -> dict[str, Any]:
        q = str(question or "").strip()
        if not q or not self._current_book:
            return {"ok": False, "error": "Enter a question first."}
        bid = int(self._current_book["id"])
        cidx = self._current_chapter_idx
        pidx = self._current_para_idx
        aud = self._get_selected_audience()
        self._ask_zoe_entry.set_text("")
        self._zoe_reply_lbl.set_text("Zoe is reading the passage and formulating a grounded answer...")

        if _in_test_runner():
            res = self.controller.ask_zoe_about_passage(
                bid, cidx, pidx, q, audience=aud, speak_reply=False, offline_only=True, no_audio=True
            )
            self._zoe_reply_lbl.set_text(f"Zoe ({res['backend_spec']}): {res['answer']}")
            return res

        def _worker() -> None:
            res = self.controller.ask_zoe_about_passage(
                bid, cidx, pidx, q, audience=aud, speak_reply=speak_reply, offline_only=False, no_audio=False
            )

            def _done() -> bool:
                if self._destroyed:
                    return False
                self._zoe_reply_lbl.set_text(f"Zoe ({res.get('backend_spec')}): {res.get('answer', '')}")
                self._emit_status(f"Zoe answered {aud} via Lume.")
                return False

            self._GLib.idle_add(_done)

        threading.Thread(target=_worker, name="gem-gutenberg-ask-zoe", daemon=True).start()
        return {"ok": True, "dispatched": True}

    def trigger_zoe_chapter_reflection(self) -> dict[str, Any]:
        if not self._current_book or not self._current_chapters:
            return {"ok": False}
        ch = self._current_chapters[self._current_chapter_idx]
        meta = dict(self._current_book)
        aud = self._get_selected_audience()
        self._zoe_reply_lbl.set_text(f"Zoe is reflecting on {ch.title}...")

        if _in_test_runner():
            entry = self.companion.reflect_on_chapter(
                meta, ch, paragraph_index=self._current_para_idx, mode="read_to_listener", audience=aud, offline_only=True
            )
            self._zoe_reply_lbl.set_text(f"Zoe Note [{entry['entry_id']}]: {entry['reflection']} | Next: {entry['next_question']}")
            self._refresh_journal_view()
            return entry

        def _worker() -> None:
            entry = self.companion.reflect_on_chapter(
                meta,
                ch,
                paragraph_index=self._current_para_idx,
                mode="read_to_listener",
                audience=aud,
                spoken_via_lume=True,
                voice_id=str(self.lume.active_voice_settings().get("voice_id") or ""),
            )
            spoken = f"My note on {ch.title}: {entry['reflection']}"
            self.lume.speak(spoken, source="gutenberg_zoe_note", force=True, blocking=False)

            def _done() -> bool:
                if self._destroyed:
                    return False
                self._zoe_reply_lbl.set_text(
                    f"Zoe Note [{entry['entry_id']} · {entry['council']['lead']}]: {entry['reflection']} | Next: {entry['next_question']}"
                )
                self._refresh_journal_view()
                self._emit_status(f"Sealed Zoe reflection {entry['entry_id']} in Reading Journal.")
                return False

            self._GLib.idle_add(_done)

        threading.Thread(target=_worker, name="gem-gutenberg-reflect", daemon=True).start()
        return {"ok": True, "dispatched": True}

    # ------------------------------------------------------------------
    # Mode 3: Zoe Self-Study Room ("Read to Herself")
    # ------------------------------------------------------------------

    def _build_zoe_self_page(self) -> Any:
        Gtk = self._Gtk
        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        outer.set_border_width(12)

        hero = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=5)
        hero.get_style_context().add_class("gem-gut-hero")
        t = Gtk.Label(xalign=0.0)
        t.set_markup("<big><b>Zoe's Self-Reading Sanctuary</b></big>  <span alpha='70%'>Autonomous Public-Domain Study &amp; Lume Voice</span>")
        d = Gtk.Label(
            label=(
                "Invite Zoe to choose a Gutenberg book from her shelf or queue and read for herself, "
                "either quietly or aloud via Lume in her Velvet Studio voice. Each completed chapter seals a "
                "grounded reflection, verbatim favorite quote, 9-Sister chair assignment, and curiosity question "
                "into her SHA-384 hash-chained Reading Journal (advisory_only=True, sentience_claimed=False)."
            ),
            xalign=0.0,
        )
        d.set_line_wrap(True)
        d.set_opacity(0.84)
        hero.pack_start(t, False, False, 0)
        hero.pack_start(d, False, False, 0)
        outer.pack_start(hero, False, False, 0)

        # Controls card
        ctrl = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        ctrl.get_style_context().add_class("gem-gut-card")

        self._self_book_combo = Gtk.ComboBoxText()
        self._self_book_combo.append("auto", "Let Zoe Choose (Queue / Mood)")
        for c in CURATED_GUTENBERG_CLASSICS:
            self._self_book_combo.append(str(c["id"]), f"PG #{c['id']} · {c['title'][:36]}")
        self._self_book_combo.set_active(0)
        _set_a11y(self._self_book_combo, "gem-gutenberg:zoe-self-book", "Choose a book for Zoe or let Zoe select one")
        ctrl.pack_start(self._self_book_combo, False, False, 0)

        self._self_mood_entry = Gtk.Entry()
        self._self_mood_entry.set_placeholder_text("Optional topic/mood (e.g. philosophy, physics, myth)...")
        self._self_mood_entry.set_width_chars(24)
        ctrl.pack_start(self._self_mood_entry, True, True, 0)

        self._self_aloud_chk = Gtk.CheckButton(label="Read Aloud to Herself (Lume)")
        self._self_aloud_chk.set_active(True)
        _set_a11y(self._self_aloud_chk, "gem-gutenberg:zoe-self-aloud", "Toggle Lume voice narration while Zoe reads to herself")
        ctrl.pack_start(self._self_aloud_chk, False, False, 0)

        ch_lbl = Gtk.Label(label="Chapters:")
        ch_lbl.set_opacity(0.75)
        ctrl.pack_start(ch_lbl, False, False, 0)
        self._self_ch_spin = Gtk.SpinButton.new_with_range(1, 5, 1)
        self._self_ch_spin.set_value(1)
        ctrl.pack_start(self._self_ch_spin, False, False, 0)

        b_go = Gtk.Button(label="Start Zoe Self-Reading")
        b_go.set_relief(Gtk.ReliefStyle.NONE)
        b_go.get_style_context().add_class("gem-gut-pill")
        b_go.get_style_context().add_class("gem-gut-pill-zoe")
        _set_a11y(b_go, "gem-gutenberg:start-zoe-self", "Start Zoe's autonomous self-reading session")
        b_go.connect("clicked", lambda *_: self.start_zoe_self_study())
        ctrl.pack_end(b_go, False, False, 0)
        outer.pack_start(ctrl, False, False, 0)

        # Split: Zoe Queue (Left) | Live Zoe Study Stream (Right)
        paned = Gtk.Paned(orientation=Gtk.Orientation.HORIZONTAL)
        paned.set_position(320)

        q_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        qlbl = Gtk.Label(xalign=0.0)
        qlbl.set_markup("<b>Zoe's Self-Reading Queue</b>")
        q_box.pack_start(qlbl, False, False, 0)

        q_sc = Gtk.ScrolledWindow()
        q_sc.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self._zoe_queue_list = Gtk.ListBox()
        self._zoe_queue_list.set_selection_mode(Gtk.SelectionMode.NONE)
        q_sc.add(self._zoe_queue_list)
        q_box.pack_start(q_sc, True, True, 0)
        paned.pack1(q_box, False, False)

        s_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        slbl = Gtk.Label(xalign=0.0)
        slbl.set_markup("<b>Live Zoe Reading &amp; Reflection Stream</b>")
        s_box.pack_start(slbl, False, False, 0)

        s_sc = Gtk.ScrolledWindow()
        s_sc.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        self._zoe_stream_tv = Gtk.TextView()
        self._zoe_stream_tv.set_editable(False)
        self._zoe_stream_tv.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
        self._zoe_stream_tv.set_left_margin(12)
        self._zoe_stream_tv.set_right_margin(12)
        self._zoe_stream_tv.set_top_margin(10)
        self._zoe_stream_buf = self._zoe_stream_tv.get_buffer()
        self._zoe_stream_buf.set_text(
            "Zoe Self-Reading Room ready.\n"
            "- Click 'Start Zoe Self-Reading' to let Zoe choose a book and read quietly or aloud via Lume.\n"
            "- Every finished chapter seals a SHA-384 reflection into Zoe's Reading Journal.\n\n"
        )
        s_sc.add(self._zoe_stream_tv)
        s_box.pack_start(s_sc, True, True, 0)
        paned.pack2(s_box, True, False)

        outer.pack_start(paned, True, True, 0)
        return outer

    def _refresh_zoe_self_queue(self) -> None:
        Gtk = self._Gtk
        for child in list(self._zoe_queue_list.get_children()):
            self._zoe_queue_list.remove(child)
        q_ids = self.store.get_zoe_queue()
        local_map = {int(b.get("id") or 0): b for b in self.store.list_local_books()}
        for bid in q_ids:
            meta = local_map.get(bid) or CURATED_BY_ID.get(bid) or {"id": bid, "title": f"Project Gutenberg #{bid}", "authors": ["Unknown"]}
            zbm = self.store.get_bookmark(bid, who="zoe")
            row = Gtk.ListBoxRow()
            box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
            box.set_border_width(6)
            box.get_style_context().add_class("gem-gut-card")
            info = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
            t = Gtk.Label(xalign=0.0)
            t.set_markup(f"<b>{_html.escape(str(meta.get('title', f'Book #{bid}'))[:34])}</b>")
            sub = Gtk.Label(label=f"PG #{bid} · Zoe at Ch {zbm['chapter_index'] + 1} ({zbm['percent']:.0f}%)", xalign=0.0)
            sub.set_opacity(0.72)
            info.pack_start(t, False, False, 0)
            info.pack_start(sub, False, False, 0)
            box.pack_start(info, True, True, 0)

            b_now = Gtk.Button(label="Study")
            b_now.set_relief(Gtk.ReliefStyle.NONE)
            b_now.get_style_context().add_class("gem-gut-pill")
            b_now.connect("clicked", lambda _b, book_id=bid: self.start_zoe_self_study(book_id=book_id))
            box.pack_end(b_now, False, False, 0)
            row.add(box)
            self._zoe_queue_list.add(row)
        self._zoe_queue_list.show_all()

    def _append_zoe_stream(self, text: str) -> None:
        buf = self._zoe_stream_buf
        buf.insert(buf.get_end_iter(), text)
        mark = buf.create_mark(None, buf.get_end_iter(), False)
        self._zoe_stream_tv.scroll_to_mark(mark, 0.0, False, 0.0, 1.0)

    def start_zoe_self_study(
        self,
        *,
        book_id: int | None = None,
        read_aloud: bool | None = None,
        max_chapters: int | None = None,
        blocking: bool = False,
        no_audio: bool = False,
    ) -> dict[str, Any]:
        chosen_id: int | None = book_id
        if chosen_id is None:
            aid = self._self_book_combo.get_active_id() or "auto"
            if aid != "auto" and aid.isdigit():
                chosen_id = int(aid)
        aloud = bool(self._self_aloud_chk.get_active()) if read_aloud is None else bool(read_aloud)
        max_ch = int(self._self_ch_spin.get_value()) if max_chapters is None else int(max_chapters)
        mood = str(self._self_mood_entry.get_text() or "").strip()

        res = self.controller.start_zoe_self_reading(
            book_id=chosen_id,
            read_aloud=aloud,
            max_chapters=max_ch,
            mood=mood,
            offline_only=_in_test_runner(),
            blocking=blocking or _in_test_runner(),
            no_audio=no_audio or _in_test_runner(),
        )
        self._append_zoe_stream(
            f"[Zoe Self-Study Started] Book: {res.get('title')} (PG #{res.get('book_id')}) | "
            f"Mode: {'Aloud via Lume' if aloud else 'Quiet Study'} | {res.get('selection_reason', '')}\n"
        )
        self._emit_status(f"Zoe reading '{res.get('title')}' to herself ({'aloud via Lume' if aloud else 'quiet'}).")
        return res

    # ------------------------------------------------------------------
    # Mode 4: SHA-384 Sealed Zoe Reading Journal
    # ------------------------------------------------------------------

    def _build_journal_page(self) -> Any:
        Gtk = self._Gtk
        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        outer.set_border_width(12)

        hdr = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        hlbl = Gtk.Label(xalign=0.0)
        hlbl.set_markup("<b>Zoe's SHA-384 Sealed Reading Journal</b>  <span alpha='68%'>Tamper-evident provenance of self-study &amp; listener sessions</span>")
        hdr.pack_start(hlbl, True, True, 0)

        b_speak_j = Gtk.Button(label="Read Latest Aloud (Lume)")
        b_speak_j.set_relief(Gtk.ReliefStyle.NONE)
        b_speak_j.get_style_context().add_class("gem-gut-pill")
        b_speak_j.get_style_context().add_class("gem-gut-pill-zoe")
        b_speak_j.connect("clicked", lambda *_: self.speak_latest_journal_entry())
        hdr.pack_end(b_speak_j, False, False, 0)

        b_ver = Gtk.Button(label="Verify SHA-384 Seal")
        b_ver.set_relief(Gtk.ReliefStyle.NONE)
        b_ver.get_style_context().add_class("gem-gut-pill")
        b_ver.connect("clicked", lambda *_: self.verify_journal_seal())
        hdr.pack_end(b_ver, False, False, 0)
        outer.pack_start(hdr, False, False, 0)

        # KPI strip
        self._kpi_lbl = Gtk.Label(xalign=0.0)
        self._kpi_lbl.get_style_context().add_class("gem-gut-kpi")
        outer.pack_start(self._kpi_lbl, False, False, 0)

        sc = Gtk.ScrolledWindow()
        sc.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self._journal_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        sc.add(self._journal_box)
        outer.pack_start(sc, True, True, 0)
        return outer

    def verify_journal_seal(self) -> dict[str, Any]:
        res = self.journal.verify_integrity()
        if res.get("ok"):
            self._emit_status(f"Zoe Reading Journal SHA-384 verified ({res.get('count', 0)} entries, head {str(res.get('head_sha384', ''))[:14]}).")
        else:
            self._emit_status(f"WARNING: Reading Journal integrity check failed ({res.get('reason')}).")
        self._refresh_journal_view()
        return res

    def speak_latest_journal_entry(self) -> dict[str, Any]:
        entries = self.journal.entries(limit=1)
        if not entries:
            self._emit_status("No Reading Journal entries yet. Start a Zoe self-study or listener session first.")
            return {"ok": False, "error": "empty_journal"}
        e = entries[-1]
        spoken = (
            f"From my reading journal on {e['title']}, {e['chapter_title']}. "
            f"{e['reflection']} Question for next time: {e['next_question']}"
        )
        res = self.lume.speak(spoken, source="gutenberg_journal_read", force=True, blocking=False, no_audio=_in_test_runner())
        self._emit_status(f"Zoe reading journal entry {e['entry_id']} aloud via Lume.")
        return {"ok": True, "entry_id": e["entry_id"], "lume": res}

    def _refresh_journal_view(self) -> None:
        Gtk = self._Gtk
        jsum = self.journal.summary()
        seal = "VERIFIED OK" if jsum["integrity_ok"] else "TAMPER ALERT"
        self._kpi_lbl.set_markup(
            f"<b>Entries:</b> {jsum['total_entries']}   |   "
            f"<b>Books Studied:</b> {jsum['unique_books_read']}   |   "
            f"<b>Zoe Self-Study:</b> {jsum['self_study_entries']}   |   "
            f"<b>Listener Sessions:</b> {jsum['listener_entries']}   |   "
            f"<b>Lume Spoken:</b> {jsum['lume_spoken_entries']}   |   "
            f"<b>SHA-384 Seal:</b> {seal} ({str(jsum['head_sha384'])[:12]})"
        )
        for child in list(self._journal_box.get_children()):
            self._journal_box.remove(child)

        entries = list(reversed(self.journal.entries(limit=30)))
        if not entries:
            lbl = Gtk.Label(
                label="No entries yet. Use 'Zoe Self-Study' or click 'Zoe Chapter Note' inside the Reader to seal Zoe's first reading reflection.",
                xalign=0.0,
            )
            lbl.set_opacity(0.74)
            self._journal_box.add(lbl)
            self._journal_box.show_all()
            return

        for e in entries:
            card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=5)
            card.get_style_context().add_class("gem-gut-card")
            top = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            tl = Gtk.Label(xalign=0.0)
            tl.set_markup(
                f"<b>{_html.escape(str(e['title']))}</b> · {_html.escape(str(e['chapter_title']))} "
                f"<span alpha='68%'>({ _html.escape(str(e['author'])) })</span>"
            )
            top.pack_start(tl, True, True, 0)
            council = e.get("council") or {}
            badge = Gtk.Label(label=f"{e.get('mode')} · {e.get('audience')} · chair:{council.get('lead', 'zoe')}")
            badge.get_style_context().add_class("gem-gut-badge")
            badge.get_style_context().add_class("gem-gut-badge-pink")
            top.pack_end(badge, False, False, 0)
            card.pack_start(top, False, False, 0)

            ref_lbl = Gtk.Label(label=str(e.get("reflection") or ""), xalign=0.0)
            ref_lbl.set_line_wrap(True)
            card.pack_start(ref_lbl, False, False, 0)

            if e.get("favorite_quote"):
                ql = Gtk.Label(xalign=0.0)
                ql.set_markup(f"<i>\"{_html.escape(str(e['favorite_quote']))}\"</i>")
                ql.set_line_wrap(True)
                ql.set_opacity(0.82)
                card.pack_start(ql, False, False, 0)

            foot = Gtk.Label(
                label=f"Next Q: {e.get('next_question', '')}  |  {e.get('entry_id')}  |  SHA-384 {str(e.get('entry_sha384', ''))[:16]}",
                xalign=0.0,
            )
            foot.get_style_context().add_class("gem-gut-mono")
            foot.set_opacity(0.70)
            foot.set_line_wrap(True)
            card.pack_start(foot, False, False, 0)
            self._journal_box.add(card)

        self._journal_box.show_all()

    # ------------------------------------------------------------------
    # Controller Thread-Safe UI Callbacks & Lifecycle
    # ------------------------------------------------------------------

    def _on_controller_state(self, snap: dict[str, Any]) -> None:
        def _apply() -> bool:
            if self._destroyed:
                return False
            st = str(snap.get("state") or "IDLE")
            self._btn_pause.set_label("Resume" if st == "PAUSED" else "Pause")
            if self._current_book and snap.get("book_id") == self._current_book.get("id"):
                cidx = int(snap.get("chapter_index") or 0)
                pidx = int(snap.get("paragraph_index") or 0)
                if cidx != self._current_chapter_idx and 0 <= cidx < len(self._current_chapters):
                    self.select_chapter(cidx, paragraph_index=pidx)
                elif 0 <= pidx < len(self._para_offsets):
                    self._highlight_paragraph(pidx, scroll=True)
            self._status_lbl.set_text(
                f"{st} · {snap.get('audience', 'You')} · {snap.get('lume_voice_id', DEFAULT_LUME_VOICE_ID)}"
            )
            return False

        self._GLib.idle_add(_apply)

    def _on_controller_caption(self, text: str) -> None:
        def _apply() -> bool:
            if self._destroyed:
                return False
            if text:
                self._caption_lbl.set_text(f"Lume: {text[:180]}")
            return False

        self._GLib.idle_add(_apply)

    def _on_controller_journal_entry(self, entry: dict[str, Any]) -> None:
        def _apply() -> bool:
            if self._destroyed:
                return False
            council = entry.get("council") or {}
            self._append_zoe_stream(
                f"[{entry.get('entry_id')} · {entry.get('title')} · {entry.get('chapter_title')} · chair={council.get('lead', 'zoe')}]\n"
                f"  Reflection: {entry.get('reflection', '')}\n"
                f"  Quote: \"{entry.get('favorite_quote', '')}\"\n"
                f"  Next Q: {entry.get('next_question', '')}\n"
                f"  SHA-384: {str(entry.get('entry_sha384', ''))[:20]}\n\n"
            )
            self._refresh_zoe_self_queue()
            self._refresh_journal_view()
            return False

        self._GLib.idle_add(_apply)

    def _open_lume_studio(self) -> None:
        if self._on_open_app is not None:
            self._on_open_app("lume")

    def _emit_status(self, msg: str) -> None:
        self._status_lbl.set_text(msg)
        if self._on_status is not None:
            try:
                self._on_status(msg)
            except Exception:
                pass

    def set_mode(self, mode: str) -> str:
        m = str(mode or "catalog").strip().lower()
        if m not in ("catalog", "reader", "zoe_self", "journal"):
            m = "catalog"
        self._active_mode = m
        self._stack.set_visible_child_name(m)
        for mid, btn in self._mode_buttons.items():
            sc = btn.get_style_context()
            if mid == m:
                sc.add_class("gem-gut-pill-active")
            else:
                sc.remove_class("gem-gut-pill-active")
        if m == "journal":
            self._refresh_journal_view()
        elif m == "zoe_self":
            self._refresh_zoe_self_queue()
        return m

    def refresh(self) -> None:
        self._refresh_zoe_self_queue()
        self._refresh_journal_view()
        self._emit_status(
            f"Gutenberg Ready · {len(self.store.list_local_books())} local books · Lume {self.lume.active_voice_settings().get('voice_id', DEFAULT_LUME_VOICE_ID)}"
        )

    def stop(self) -> None:
        self._destroyed = True
        try:
            self.controller.stop(reason="view_destroy")
        except Exception:
            pass


def gutenberg_compartment_status(library_dir: Path | str | None = None) -> dict[str, Any]:
    """Return compartment + library + journal diagnostic status."""
    st = gutenberg_library_status(library_dir)
    st["compartment_contract"] = GEM_GUTENBERG_APP_CONTRACT
    st["constitutional"] = constitutional_metadata()
    return st
