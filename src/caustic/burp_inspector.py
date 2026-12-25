"""Burp Suite-inspired dense-data UI primitives for GEM (GTK3).

Provides:
- FlatTabStrip: flat 2px underline tab bar bound to a Gtk.Stack (zero chunky pills).
- CollapsibleFilterBar: single-line summary banner that toggles a Gtk.Revealer drawer.
- AccordionInspector: foldable dark-matte elevation cards with selectable key-value grids
  and proportional A..J simplex probability bars.
- ComparerDiffTable: Burp Comparer-style multi-arm diff TreeView for any item_id.
- BurpSummaryCards: Burp Dashboard-style live scoreboard + provenance + pinned cards.
"""
from __future__ import annotations

import re
from typing import Any, Callable, Mapping, Sequence

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Pango", "1.0")
from gi.repository import Gtk, Pango  # noqa: E402

from .plain_interpreter import interpret_event_plain_english  # noqa: E402
from .stream_format import _short, extract_inspector_sections, extract_simplex_bars  # noqa: E402


BURP_CSS = """
.burp-tabbar {
    border-bottom: 1px solid alpha(@theme_fg_color, 0.14);
    padding: 0 2px;
}
.burp-tabbar button {
    background: transparent;
    background-image: none;
    border: none;
    border-bottom: 2px solid transparent;
    border-radius: 0;
    box-shadow: none;
    padding: 3px 7px 2px 7px;
    min-height: 0;
    min-width: 0;
    font-weight: 500;
    opacity: 0.76;
}
.burp-tabbar button:hover {
    opacity: 0.96;
    background: alpha(@theme_fg_color, 0.05);
}
.burp-tabbar-blue button:checked {
    border-bottom: 2px solid #58a6ff;
    opacity: 1.0;
    font-weight: 700;
}
.burp-tabbar-pink button:checked {
    border-bottom: 2px solid #f778ba;
    opacity: 1.0;
    font-weight: 700;
}
.burp-filter-banner {
    background: alpha(@theme_fg_color, 0.05);
    border: 1px solid alpha(@theme_fg_color, 0.14);
    border-radius: 4px;
    padding: 1px 6px;
    min-height: 20px;
}
.burp-filter-banner button.flat-banner-btn {
    background: transparent;
    background-image: none;
    border: none;
    box-shadow: none;
    padding: 0 2px;
    min-height: 0;
}
.burp-filter-drawer {
    background: alpha(@theme_fg_color, 0.035);
    border: 1px solid alpha(@theme_fg_color, 0.12);
    border-radius: 4px;
    padding: 4px 6px;
}
.burp-card {
    background: alpha(@theme_fg_color, 0.045);
    border: 1px solid alpha(@theme_fg_color, 0.14);
    border-radius: 4px;
    padding: 4px 6px;
}
.burp-plain-card-pink {
    background: alpha(#f778ba, 0.07);
    border: 1px solid alpha(#f778ba, 0.24);
    border-left: 3px solid #f778ba;
    border-radius: 4px;
    padding: 5px 8px;
}
.burp-plain-card-blue {
    background: alpha(#58a6ff, 0.07);
    border: 1px solid alpha(#58a6ff, 0.24);
    border-left: 3px solid #58a6ff;
    border-radius: 4px;
    padding: 5px 8px;
}
.burp-zoe-card {
    background: alpha(#a855f7, 0.07);
    border: 1px solid alpha(#a855f7, 0.24);
    border-left: 3px solid #a855f7;
    border-radius: 4px;
    padding: 5px 8px;
}
.burp-verdict-pill {
    border-radius: 3px;
    padding: 1px 6px;
    font-weight: 700;
    font-size: 9pt;
}
.burp-verdict-ok {
    background: alpha(#3fb950, 0.20);
    color: #3fb950;
    border: 1px solid alpha(#3fb950, 0.45);
}
.burp-verdict-warn {
    background: alpha(#d29922, 0.22);
    color: #e3b341;
    border: 1px solid alpha(#d29922, 0.48);
}
.burp-verdict-danger {
    background: alpha(#f85149, 0.22);
    color: #ff7b72;
    border: 1px solid alpha(#f85149, 0.48);
}
.burp-verdict-info {
    background: alpha(#58a6ff, 0.18);
    color: #79c0ff;
    border: 1px solid alpha(#58a6ff, 0.42);
}
.burp-plain-headline {
    font-weight: 600;
}
.burp-layer-divider {
    opacity: 0.62;
    font-size: 8.5pt;
    font-weight: 700;
    letter-spacing: 0.5px;
    padding: 4px 2px 1px 2px;
}
.burp-micro-legend {
    opacity: 0.64;
    font-size: 8.5pt;
    padding-top: 2px;
}
.burp-kv-key {
    opacity: 0.68;
}
.burp-status-bar {
    border-top: 1px solid alpha(@theme_fg_color, 0.14);
    padding: 1px 4px 0 4px;
    opacity: 0.78;
}
.panel-blue button,
.panel-pink button,
.panel-blue entry,
.panel-pink entry,
.panel-blue combobox button,
.panel-pink combobox button {
    min-height: 20px;
    min-width: 0;
    padding: 1px 6px;
}
.panel-blue .burp-tabbar button,
.panel-pink .burp-tabbar button {
    padding: 3px 7px 2px 7px;
    min-height: 18px;
}
.panel-blue .burp-mini-btn,
.panel-pink .burp-mini-btn {
    padding: 1px 5px;
    min-height: 18px;
    min-width: 0;
}
.panel-blue treeview header button,
.panel-pink treeview header button {
    min-height: 18px;
    padding: 1px 5px;
}
.burp-simplex-bar trough {
    min-height: 7px;
    border-radius: 3px;
}
.burp-simplex-bar progress {
    min-height: 7px;
    border-radius: 3px;
}
.burp-simplex-above-blue progress {
    background-image: none;
    background: #58a6ff;
}
.burp-simplex-above-pink progress {
    background-image: none;
    background: #f778ba;
}
.burp-simplex-below progress {
    background-image: none;
    background: alpha(@theme_fg_color, 0.30);
}
.panel-blue treeview.view,
.panel-pink treeview.view {
    -GtkTreeView-grid-line-width: 1;
    -GtkTreeView-vertical-separator: 2;
}
.burp-menu-btn {
    padding: 1px 6px;
    min-height: 18px;
    min-width: 0;
}
headerbar.gem-slim-header {
    min-height: 28px;
    padding-top: 0;
    padding-bottom: 0;
}
headerbar.gem-slim-header button.titlebutton {
    min-height: 20px;
    min-width: 20px;
    padding: 1px;
    margin-top: 2px;
    margin-bottom: 2px;
}
headerbar.gem-slim-header .logo-shuffle-btn {
    padding: 0 8px;
    margin-top: 0;
    margin-bottom: 0;
    min-height: 20px;
}
"""


_FLOAT_RE = re.compile(r"-?\d+(?:\.\d+)?")
_PHI4_RE = re.compile(r"Phi4\s*=\s*(-?\d+(?:\.\d+)?)", re.IGNORECASE)
_ATAU_RE = re.compile(r"\bA\s*=\s*(\d+)")
_PCT_RE = re.compile(r"\((\d+(?:\.\d+)?)%\)")


def _sort_key_for_kind(val: Any, kind: str) -> Any:
    if kind == "int":
        try:
            return (0, int(val))
        except (TypeError, ValueError):
            return (1, 0)
    s = "" if val is None else str(val).strip()
    if kind == "float":
        m = _FLOAT_RE.search(s)
        return (0, float(m.group(0))) if m else (1, -1e12)
    if kind == "score":
        pm = _PCT_RE.search(s)
        if pm:
            return (0, float(pm.group(1)), s.lower())
        m = _FLOAT_RE.search(s)
        return (0, float(m.group(0)), s.lower()) if m else (1, -1.0, s.lower())
    if kind == "ratio":
        if "/" in s:
            parts = s.split("/", 1)
            try:
                num = float(parts[0])
                den = float(parts[1])
                tot = num + den
                return (0, num / tot if tot > 0 else -1.0, num)
            except ValueError:
                pass
        return (1, -1.0, 0.0)
    if kind == "mass":
        su = s.upper()
        if "ABST" in su:
            rank = 0
        elif su.startswith("MISS") or " MISS" in su:
            rank = 1
        elif su.startswith("OK") or " OK" in su:
            rank = 2
        else:
            rank = 3
        pm = _PHI4_RE.search(s)
        phi4 = float(pm.group(1)) if pm else -1.0
        am = _ATAU_RE.search(s)
        atau = int(am.group(1)) if am else -1
        return (rank, phi4, atau, s.lower())
    return s.lower()


def _make_sort_func(kind: str) -> Callable[[Gtk.TreeModel, Gtk.TreeIter, Gtk.TreeIter, int], int]:
    def _cmp(model: Gtk.TreeModel, it_a: Gtk.TreeIter, it_b: Gtk.TreeIter, col_idx: int) -> int:
        ka = _sort_key_for_kind(model[it_a][col_idx], kind)
        kb = _sort_key_for_kind(model[it_b][col_idx], kind)
        return -1 if ka < kb else (1 if ka > kb else 0)

    return _cmp


class BurpColumnSorter:
    """Burp Suite-style 3-state column sorter (Asc -> Desc -> Unsorted) + drag-reorderable columns.

    When unsorted, attaches the raw base model directly to the TreeView (O(1) live streaming).
    When sorted, wraps the active base model in Gtk.TreeModelSort with numeric-aware comparators.
    """

    def __init__(
        self,
        tree: Gtk.TreeView,
        columns_spec: Sequence[tuple[Gtk.TreeViewColumn, int, str]],
        *,
        base_model_provider: Callable[[], Gtk.TreeModel],
    ) -> None:
        self.tree = tree
        self.columns_spec = list(columns_spec)
        self.base_model_provider = base_model_provider
        self.active_col_idx: int | None = None
        self.active_order: Gtk.SortType = Gtk.SortType.ASCENDING
        self._sort_model: Gtk.TreeModelSort | None = None
        self._sort_base: Gtk.TreeModel | None = None
        self._kind_by_col: dict[int, str] = {}

        for col, col_idx, kind in self.columns_spec:
            self._kind_by_col[col_idx] = kind
            col.set_clickable(True)
            col.set_reorderable(True)
            col.connect("clicked", self._on_header_clicked, col_idx)

    @property
    def is_sorted(self) -> bool:
        return self.active_col_idx is not None

    def _on_header_clicked(self, _col: Gtk.TreeViewColumn, col_idx: int) -> None:
        if self.active_col_idx != col_idx:
            self.active_col_idx = col_idx
            self.active_order = Gtk.SortType.ASCENDING
        elif self.active_order == Gtk.SortType.ASCENDING:
            self.active_order = Gtk.SortType.DESCENDING
        else:
            self.active_col_idx = None
        self.sync_model()

    def clear_sort(self) -> None:
        self.active_col_idx = None
        self.sync_model()

    def sync_model(self) -> Gtk.TreeModel:
        base = self.base_model_provider()
        if self.active_col_idx is None:
            self._sort_model = None
            self._sort_base = None
            if self.tree.get_model() is not base:
                self.tree.set_model(base)
        else:
            if self._sort_model is None or self._sort_base is not base:
                self._sort_model = Gtk.TreeModelSort(model=base)
                self._sort_base = base
            kind = self._kind_by_col.get(self.active_col_idx, "text")
            self._sort_model.set_sort_func(self.active_col_idx, _make_sort_func(kind), self.active_col_idx)
            self._sort_model.set_sort_column_id(self.active_col_idx, self.active_order)
            if self.tree.get_model() is not self._sort_model:
                self.tree.set_model(self._sort_model)

        for col, cidx, _kind in self.columns_spec:
            is_act = self.active_col_idx == cidx
            col.set_sort_indicator(is_act)
            if is_act:
                col.set_sort_order(self.active_order)
        return self.tree.get_model() or base


class FlatTabStrip(Gtk.Box):
    """Burp Suite-style flat underline tab strip bound to a Gtk.Stack."""

    def __init__(self, stack: Gtk.Stack, *, accent: str = "blue", trailing: Sequence[Gtk.Widget] = ()) -> None:
        super().__init__(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)
        self.stack = stack
        self.buttons: dict[str, Gtk.RadioButton] = {}
        self._syncing = False
        sc = self.get_style_context()
        sc.add_class("burp-tabbar")
        sc.add_class("burp-tabbar-pink" if accent == "pink" else "burp-tabbar-blue")

        self._tab_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=2)
        self.pack_start(self._tab_box, True, True, 0)
        for w in trailing:
            self.pack_end(w, False, False, 2)

        self._group_leader: Gtk.RadioButton | None = None
        self.stack.connect("notify::visible-child-name", self._on_stack_changed)

    def add_tab(self, name: str, title: str, widget: Gtk.Widget) -> Gtk.RadioButton:
        self.stack.add_titled(widget, name, title)
        btn = Gtk.RadioButton.new_with_label_from_widget(self._group_leader, title)
        btn.set_mode(False)
        if self._group_leader is None:
            self._group_leader = btn
            btn.set_active(True)
        btn.connect("toggled", self._on_btn_toggled, name)
        self._tab_box.pack_start(btn, False, False, 0)
        self.buttons[name] = btn
        return btn

    def set_active(self, name: str) -> None:
        if name in self.buttons:
            self.stack.set_visible_child_name(name)

    def set_tab_label(self, name: str, title: str) -> None:
        btn = self.buttons.get(name)
        if btn is not None:
            btn.set_label(title)

    def _on_btn_toggled(self, btn: Gtk.RadioButton, name: str) -> None:
        if self._syncing or not btn.get_active():
            return
        self._syncing = True
        try:
            self.stack.set_visible_child_name(name)
        finally:
            self._syncing = False

    def _on_stack_changed(self, *_args: Any) -> None:
        if self._syncing:
            return
        cur = self.stack.get_visible_child_name()
        btn = self.buttons.get(cur or "")
        if btn is not None and not btn.get_active():
            self._syncing = True
            try:
                btn.set_active(True)
            finally:
                self._syncing = False


class CollapsibleFilterBar(Gtk.Box):
    """Single-line Burp HTTP History filter banner that expands on click."""

    def __init__(self, initial_summary: str = "Filter: Showing all items") -> None:
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        banner = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        banner.get_style_context().add_class("burp-filter-banner")

        self.toggle_btn = Gtk.ToggleButton()
        self.toggle_btn.get_style_context().add_class("flat-banner-btn")
        self.toggle_btn.set_relief(Gtk.ReliefStyle.NONE)
        self._lbl = Gtk.Label(label=f"> {initial_summary}", xalign=0)
        self._lbl.set_ellipsize(Pango.EllipsizeMode.END)
        self.toggle_btn.add(self._lbl)
        self.toggle_btn.connect("toggled", self._on_toggled)
        banner.pack_start(self.toggle_btn, True, True, 0)

        self.banner_actions = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
        banner.pack_end(self.banner_actions, False, False, 0)
        self.pack_start(banner, False, False, 0)

        self.revealer = Gtk.Revealer()
        self.revealer.set_transition_type(Gtk.RevealerTransitionType.SLIDE_DOWN)
        self.revealer.set_transition_duration(120)
        self.revealer.set_reveal_child(False)
        self.drawer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.drawer.get_style_context().add_class("burp-filter-drawer")
        self.revealer.add(self.drawer)
        self.pack_start(self.revealer, False, False, 0)
        self._summary_text = initial_summary

    def set_summary(self, text: str) -> None:
        self._summary_text = text
        arrow = "v" if self.toggle_btn.get_active() else ">"
        self._lbl.set_text(f"{arrow} {text}")

    def set_expanded(self, expanded: bool) -> None:
        self.toggle_btn.set_active(bool(expanded))

    def _on_toggled(self, btn: Gtk.ToggleButton) -> None:
        on = btn.get_active()
        self.revealer.set_reveal_child(on)
        arrow = "v" if on else ">"
        self._lbl.set_text(f"{arrow} {self._summary_text}")


class AccordionInspector(Gtk.ScrolledWindow):
    """Dual-layer Burp-style Inspector: Layer 1 Plain-English Summary above Layer 2 Ground-Truth cards."""

    def __init__(self, *, side: str = "pink") -> None:
        super().__init__()
        self.side = side
        self.show_plain: bool = True
        self._last_ev: Mapping[str, Any] | None = None
        self._last_autopsy: Mapping[str, Any] | None = None
        self._last_diff_rows: Sequence[Mapping[str, Any]] | None = None
        self._zoe_explanation: str | None = None
        self.last_plain_summary: dict[str, Any] | None = None
        self.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        self.set_min_content_width(0)
        self.set_min_content_height(110)
        self._box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        self._box.set_border_width(4)
        self.add(self._box)
        self._expanded_memory: dict[str, bool] = {}
        self.set_empty("Select any row above to inspect its structured fields.")

    def _clear(self) -> None:
        for ch in list(self._box.get_children()):
            self._box.remove(ch)

    def set_empty(self, message: str) -> None:
        self._last_ev = None
        self._last_autopsy = None
        self._last_diff_rows = None
        self._zoe_explanation = None
        self.last_plain_summary = None
        self._clear()
        lbl = Gtk.Label(label=message, xalign=0)
        lbl.get_style_context().add_class("burp-kv-key")
        lbl.set_line_wrap(True)
        self._box.pack_start(lbl, False, False, 4)
        self._box.show_all()

    def set_show_plain(self, enabled: bool) -> None:
        self.show_plain = bool(enabled)
        if self._last_ev is not None:
            self.set_event(
                self._last_ev,
                autopsy_info=self._last_autopsy,
                diff_rows=self._last_diff_rows,
                zoe_explanation=self._zoe_explanation,
            )

    def set_zoe_explanation(self, text: str | None) -> None:
        self._zoe_explanation = text
        if self._last_ev is not None:
            self.set_event(
                self._last_ev,
                autopsy_info=self._last_autopsy,
                diff_rows=self._last_diff_rows,
                zoe_explanation=self._zoe_explanation,
            )

    def set_event(
        self,
        ev: Mapping[str, Any] | None,
        *,
        autopsy_info: Mapping[str, Any] | None = None,
        diff_rows: Sequence[Mapping[str, Any]] | None = None,
        zoe_explanation: str | None = None,
    ) -> None:
        if not ev:
            self.set_empty("Select any row above to inspect its structured fields.")
            return
        self._last_ev = ev
        self._last_autopsy = autopsy_info
        self._last_diff_rows = diff_rows
        self._zoe_explanation = zoe_explanation
        self._clear()

        if self.show_plain:
            summary = interpret_event_plain_english(
                ev,
                side=self.side,
                autopsy_info=autopsy_info,
                diff_rows=diff_rows,
            )
            self.last_plain_summary = summary
            self._add_plain_summary_card(summary)
            if zoe_explanation:
                self._add_zoe_explanation_card(zoe_explanation)
            self._add_layer_divider("GROUND TRUTH (RAW DATA)")
        else:
            self.last_plain_summary = None
            if zoe_explanation:
                self._add_zoe_explanation_card(zoe_explanation)

        sections = extract_inspector_sections(ev, side=self.side, autopsy_info=autopsy_info)
        simplex_rows = extract_simplex_bars(ev)

        # Render first section, then Simplex bars (if present on Pink or Blue), then remaining sections.
        for idx, sec in enumerate(sections):
            self._add_kv_card(sec["title"], sec["rows"], default_expanded=bool(sec["expanded"]))
            if idx == 0 and simplex_rows:
                tau = float(ev.get("tau", 0.12))
                a_tau = ev.get("a_tau")
                title = f"Simplex Distribution (A_tau={a_tau}, tau={tau:.2f})" if a_tau is not None else "Simplex Distribution"
                self._add_simplex_card(title, simplex_rows, default_expanded=True)
        self._box.show_all()

    def _add_layer_divider(self, text: str) -> None:
        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        sep_l = Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL)
        lbl = Gtk.Label(label=text, xalign=0.5)
        lbl.get_style_context().add_class("burp-layer-divider")
        sep_r = Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL)
        row.pack_start(sep_l, True, True, 0)
        row.pack_start(lbl, False, False, 4)
        row.pack_start(sep_r, True, True, 0)
        self._box.pack_start(row, False, False, 2)

    def _add_plain_summary_card(self, summary: Mapping[str, Any]) -> None:
        card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        cls = "burp-plain-card-blue" if self.side == "blue" else "burp-plain-card-pink"
        card.get_style_context().add_class(cls)

        exp = Gtk.Expander(label="Plain-English Summary (0-Token Layer 1)")
        mkey = "Plain-English Summary"
        exp.set_expanded(self._expanded_memory.get(mkey, True))
        exp.connect("notify::expanded", lambda e, _p, k=mkey: self._expanded_memory.__setitem__(k, e.get_expanded()))

        body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        body.set_margin_top(4)
        body.set_margin_start(4)
        body.set_margin_end(6)

        top_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        pill = Gtk.Label(label=str(summary.get("verdict_tag", "OBSERVED")), xalign=0.5)
        pill.get_style_context().add_class("burp-verdict-pill")
        tone = str(summary.get("verdict_tone", "info"))
        tone_cls = {
            "ok": "burp-verdict-ok",
            "warn": "burp-verdict-warn",
            "danger": "burp-verdict-danger",
        }.get(tone, "burp-verdict-info")
        pill.get_style_context().add_class(tone_cls)

        hl = Gtk.Label(label=str(summary.get("headline", "")), xalign=0, yalign=0)
        hl.get_style_context().add_class("burp-plain-headline")
        hl.set_selectable(True)
        hl.set_line_wrap(True)
        hl.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
        hl.set_hexpand(True)

        top_row.pack_start(pill, False, False, 0)
        top_row.pack_start(hl, True, True, 0)
        body.pack_start(top_row, False, False, 0)

        grid = Gtk.Grid(row_spacing=3, column_spacing=10)
        grid.set_margin_top(2)
        rows = (
            ("What happened", str(summary.get("what_happened", ""))),
            ("Math decoded", str(summary.get("math_decoded", ""))),
            ("Across models", str(summary.get("peer_takeaway", ""))),
        )
        for r_i, (k, v) in enumerate(rows):
            kl = Gtk.Label(label=k, xalign=0, yalign=0)
            kl.get_style_context().add_class("burp-kv-key")
            kl.set_size_request(96, -1)
            vl = Gtk.Label(label=v, xalign=0, yalign=0)
            vl.set_selectable(True)
            vl.set_line_wrap(True)
            vl.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
            vl.set_hexpand(True)
            grid.attach(kl, 0, r_i, 1, 1)
            grid.attach(vl, 1, r_i, 1, 1)

        body.pack_start(grid, False, False, 0)
        exp.add(body)
        card.pack_start(exp, False, False, 0)
        self._box.pack_start(card, False, False, 0)

    def _add_zoe_explanation_card(self, text: str) -> None:
        card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
        card.get_style_context().add_class("burp-zoe-card")
        exp = Gtk.Expander(label="Zoe Deep Dive (Grounded Local Explanation)")
        exp.set_expanded(True)
        lbl = Gtk.Label(label=text.replace("\u2014", " - "), xalign=0, yalign=0)
        lbl.set_selectable(True)
        lbl.set_line_wrap(True)
        lbl.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
        lbl.set_margin_top(4)
        lbl.set_margin_start(4)
        exp.add(lbl)
        card.pack_start(exp, False, False, 0)
        self._box.pack_start(card, False, False, 0)

    def _remember_key(self, title: str) -> str:
        return title.split("(", 1)[0].strip()

    def _add_kv_card(self, title: str, rows: Sequence[tuple[str, str]], *, default_expanded: bool) -> None:
        card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        card.get_style_context().add_class("burp-card")
        exp = Gtk.Expander(label=title)
        mkey = self._remember_key(title)
        exp.set_expanded(self._expanded_memory.get(mkey, default_expanded))
        exp.connect("notify::expanded", lambda e, _p, k=mkey: self._expanded_memory.__setitem__(k, e.get_expanded()))

        grid = Gtk.Grid(row_spacing=2, column_spacing=10)
        grid.set_margin_top(3)
        grid.set_margin_start(4)
        grid.set_margin_end(6)
        for r_i, (k, v) in enumerate(rows):
            kl = Gtk.Label(label=str(k), xalign=0, yalign=0)
            kl.get_style_context().add_class("burp-kv-key")
            kl.set_size_request(88, -1)
            vl = Gtk.Label(label=str(v), xalign=0, yalign=0)
            vl.get_style_context().add_class("burp-kv-val")
            vl.set_selectable(True)
            vl.set_line_wrap(True)
            vl.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
            vl.set_hexpand(True)
            grid.attach(kl, 0, r_i, 1, 1)
            grid.attach(vl, 1, r_i, 1, 1)
        exp.add(grid)
        card.pack_start(exp, False, False, 0)
        self._box.pack_start(card, False, False, 0)

    def _add_simplex_card(self, title: str, bars: Sequence[Mapping[str, Any]], *, default_expanded: bool) -> None:
        card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        card.get_style_context().add_class("burp-card")
        exp = Gtk.Expander(label=title)
        mkey = "Simplex Distribution"
        exp.set_expanded(self._expanded_memory.get(mkey, default_expanded))
        exp.connect("notify::expanded", lambda e, _p, k=mkey: self._expanded_memory.__setitem__(k, e.get_expanded()))

        grid = Gtk.Grid(row_spacing=3, column_spacing=8)
        grid.set_margin_top(4)
        grid.set_margin_start(4)
        for r_i, item in enumerate(bars[:10]):
            opt = Gtk.Label(label=str(item["option"]), xalign=0)
            opt.set_width_chars(3)
            pct = Gtk.Label(label=f"{float(item['prob']):.3f}", xalign=1)
            pct.set_width_chars(6)
            pct.set_selectable(True)
            pb = Gtk.ProgressBar()
            pb.set_fraction(max(0.0, min(1.0, float(item["prob"]))))
            pb.set_hexpand(True)
            pb.get_style_context().add_class("burp-simplex-bar")
            above_cls = "burp-simplex-above-blue" if self.side == "blue" else "burp-simplex-above-pink"
            pb.get_style_context().add_class(above_cls if item["above_tau"] else "burp-simplex-below")
            tags = " ".join(f"[{t}]" for t in (item.get("tags") or ()))
            if item["above_tau"] and not tags:
                tags = ">tau"
            tl = Gtk.Label(label=tags, xalign=0)
            tl.get_style_context().add_class("burp-kv-key")
            tl.set_width_chars(10)
            grid.attach(opt, 0, r_i, 1, 1)
            grid.attach(pct, 1, r_i, 1, 1)
            grid.attach(pb, 2, r_i, 1, 1)
            grid.attach(tl, 3, r_i, 1, 1)
        leg = Gtk.Label(
            label="Highlighted bars cross tau (counted in A_tau); [GOLD] = expected, [PRED] = chosen.",
            xalign=0,
        )
        leg.get_style_context().add_class("burp-micro-legend")
        leg.set_line_wrap(True)
        leg.set_margin_top(3)
        vbox = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        vbox.pack_start(grid, False, False, 0)
        vbox.pack_start(leg, False, False, 0)
        exp.add(vbox)
        card.pack_start(exp, False, False, 0)
        self._box.pack_start(card, False, False, 0)


class ComparerDiffTable(Gtk.Box):
    """Burp Comparer-style side-by-side arm/model diff view for one item_id."""

    def __init__(self, *, on_row_activated: Callable[[int], None] | None = None) -> None:
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        self._on_row_activated = on_row_activated
        self.header_lbl = Gtk.Label(label="Select a probed item to compare all arms side-by-side.", xalign=0)
        self.header_lbl.get_style_context().add_class("burp-kv-key")
        self.header_lbl.set_ellipsize(Pango.EllipsizeMode.END)
        self.header_lbl.set_margin_start(4)
        self.header_lbl.set_margin_top(2)
        self.pack_start(self.header_lbl, False, False, 0)

        # 0:arm, 1:pred, 2:gold, 3:res, 4:a_tau, 5:phi4, 6:action, 7:simplex, 8:fg_hex, 9:seq
        self.store = Gtk.ListStore(str, str, str, str, str, str, str, str, str, int)
        self.tree = Gtk.TreeView(model=self.store)
        self.tree.set_fixed_height_mode(True)
        self.tree.set_grid_lines(Gtk.TreeViewGridLines.HORIZONTAL)
        cols = (
            ("Arm", 118, True, "text"),
            ("Pred", 42, False, "text"),
            ("G", 26, False, "text"),
            ("Res", 40, False, "text"),
            ("A\u03c4", 30, False, "float"),
            ("\u03a64", 44, False, "float"),
            ("Action", 72, False, "text"),
            ("Simplex", 104, False, "text"),
        )
        sort_specs: list[tuple[Gtk.TreeViewColumn, int, str]] = []
        for idx, (name, width, expand, kind) in enumerate(cols):
            rend = Gtk.CellRendererText()
            rend.set_property("ellipsize", Pango.EllipsizeMode.END)
            col = Gtk.TreeViewColumn(name, rend, text=idx)
            if idx == 3:
                col.add_attribute(rend, "foreground", 8)
            col.set_sizing(Gtk.TreeViewColumnSizing.FIXED)
            col.set_fixed_width(width)
            col.set_expand(expand)
            col.set_resizable(True)
            self.tree.append_column(col)
            sort_specs.append((col, idx, kind))
        self.sorter = BurpColumnSorter(self.tree, sort_specs, base_model_provider=lambda: self.store)
        self.tree.connect("row-activated", self._on_activated)

        sc = Gtk.ScrolledWindow()
        sc.set_min_content_width(0)
        sc.set_min_content_height(100)
        sc.add(self.tree)
        self.pack_start(sc, True, True, 0)

    def _on_activated(self, _tv: Gtk.TreeView, path: Gtk.TreePath, _col: Gtk.TreeViewColumn) -> None:
        if self._on_row_activated is None:
            return
        model = self.tree.get_model()
        if model is None:
            return
        it = model.get_iter(path)
        if it is not None:
            seq = int(model[it][9])
            if seq > 0:
                self._on_row_activated(seq)

    def set_diff(
        self,
        item_id: str,
        rows: Sequence[Mapping[str, Any]],
        *,
        autopsy_info: Mapping[str, Any] | None = None,
    ) -> None:
        self.store.clear()
        if not rows:
            self.header_lbl.set_text(
                f"Item {item_id}: single event (no cross-arm comparison yet)." if item_id else "Select a probed item to compare arms."
            )
            return
        pat = f" [{autopsy_info.get('pattern')}]" if autopsy_info and autopsy_info.get("found") else ""
        self.header_lbl.set_text(f"{item_id}{pat}  ({len(rows)} arms/models)")
        for r in rows:
            if r.get("metric_kind") == "self_yes":
                res = "YES" if r.get("correct") is True else ("NO" if r.get("correct") is False else "-")
            else:
                res = "OK" if r.get("correct") is True else ("MISS" if r.get("correct") is False else "-")
            act_raw = str(r.get("action") or "-")
            act = "GATHER" if act_raw.upper() == "GATHER_MORE" else act_raw
            if "ABSTAIN" in act_raw.upper() or "[ABST" in str(r.get("pred") or "").upper():
                fg = "#c084fc"
            elif res == "OK":
                fg = "#3fb950"
            elif res == "MISS":
                fg = "#f85149"
            else:
                fg = "#9ca3af"
            a_s = str(r.get("a_tau")) if r.get("a_tau") is not None else "-"
            p4 = r.get("phi4")
            p4_s = f"{float(p4):.3f}" if isinstance(p4, (int, float)) else "-"
            self.store.append([
                str(r.get("arm") or "-"),
                str(r.get("pred") or "-"),
                str(r.get("gold") or "-"),
                res,
                a_s,
                p4_s,
                act,
                str(r.get("simplex") or "-"),
                fg,
                int(r.get("seq") or 0),
            ])


class BurpSummaryCards(Gtk.ScrolledWindow):
    """Burp Dashboard-style elevation cards showing live arm scoreboard + session provenance."""

    def __init__(self) -> None:
        super().__init__()
        self.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        self.set_min_content_width(0)
        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        outer.set_border_width(6)
        self.add(outer)

        # Card 1: Session Configuration & Health (like Burp Dashboard right top card)
        c1 = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        c1.get_style_context().add_class("burp-card")
        h1 = Gtk.Label(label="Session Provenance & Integrity", xalign=0)
        h1.set_markup("<b>Session Provenance &amp; Integrity</b>")
        c1.pack_start(h1, False, False, 0)
        self._meta_grid = Gtk.Grid(row_spacing=4, column_spacing=12)
        self._meta_labels: dict[str, Gtk.Label] = {}
        for r_i, (k, label) in enumerate((
            ("session", "Session ID"),
            ("events", "Total Events"),
            ("chain", "SHA-384 Ledger"),
            ("flips", "Disagreements"),
            ("last", "Last Item"),
        )):
            kl = Gtk.Label(label=label, xalign=0)
            kl.get_style_context().add_class("burp-kv-key")
            kl.set_size_request(116, -1)
            vl = Gtk.Label(label="-", xalign=0)
            vl.set_selectable(True)
            vl.set_ellipsize(Pango.EllipsizeMode.END)
            vl.set_hexpand(True)
            self._meta_grid.attach(kl, 0, r_i, 1, 1)
            self._meta_grid.attach(vl, 1, r_i, 1, 1)
            self._meta_labels[k] = vl
        c1.pack_start(self._meta_grid, False, False, 2)
        outer.pack_start(c1, False, False, 0)

        # Card 2: Live Per-Arm Scoreboard (like Burp Dashboard middle table card)
        c2 = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        c2.get_style_context().add_class("burp-card")
        h2 = Gtk.Label(xalign=0)
        h2.set_markup("<b>Live Per-Arm Scoreboard</b>")
        c2.pack_start(h2, False, False, 0)
        # arm, n, score, abst, mean_a, mean_phi4
        self.arm_store = Gtk.ListStore(str, int, str, int, str, str)
        self.arm_tree = Gtk.TreeView(model=self.arm_store)
        self.arm_tree.set_grid_lines(Gtk.TreeViewGridLines.HORIZONTAL)
        arm_specs: list[tuple[Gtk.TreeViewColumn, int, str]] = []
        for idx, (name, width, expand, kind) in enumerate((
            ("Arm / Model", 124, True, "text"),
            ("N", 34, False, "int"),
            ("Score", 84, False, "score"),
            ("Abst", 34, False, "int"),
            ("A\u03c4", 38, False, "float"),
            ("\u03a64", 44, False, "float"),
        )):
            rend = Gtk.CellRendererText()
            rend.set_property("ellipsize", Pango.EllipsizeMode.END)
            col = Gtk.TreeViewColumn(name, rend, text=idx)
            col.set_sizing(Gtk.TreeViewColumnSizing.FIXED)
            col.set_fixed_width(width)
            col.set_expand(expand)
            col.set_resizable(True)
            self.arm_tree.append_column(col)
            arm_specs.append((col, idx, kind))
        self.arm_sorter = BurpColumnSorter(self.arm_tree, arm_specs, base_model_provider=lambda: self.arm_store)
        asc = Gtk.ScrolledWindow()
        asc.set_min_content_height(180)
        asc.add(self.arm_tree)
        c2.pack_start(asc, True, True, 0)
        outer.pack_start(c2, True, True, 0)

    def refresh(
        self,
        *,
        session_id: str,
        total_events: int,
        chain_ok: bool,
        arms: Sequence[Mapping[str, Any]],
        flip_count: int,
        last_item: str,
    ) -> None:
        self._meta_labels["session"].set_text(session_id)
        self._meta_labels["events"].set_text(str(total_events))
        self._meta_labels["chain"].set_text("VERIFIED OK" if chain_ok else "BROKEN")
        self._meta_labels["flips"].set_text(f"{flip_count} flipped items")
        self._meta_labels["last"].set_text(last_item or "-")

        self.arm_store.clear()
        for s in arms:
            if s["graded"] > 0 and s["metric_kind"] == "self_yes":
                score = f"YES {s['correct']}/{s['graded']} ({s['self_yes_pct']:.0f}%)"
            elif s["graded"] > 0:
                score = f"{s['correct']}/{s['graded']} ({s['accuracy_pct']:.0f}%)"
            else:
                score = "-"
            a_s = f"{s['mean_a_tau']:.2f}" if s.get("mean_a_tau") is not None else "-"
            p_s = f"{s['mean_phi4']:.3f}" if s.get("mean_phi4") is not None else "-"
            self.arm_store.append([
                _short(s["arm"], 36),
                int(s["n"]),
                score,
                int(s["abstained"]),
                a_s,
                p_s,
            ])
