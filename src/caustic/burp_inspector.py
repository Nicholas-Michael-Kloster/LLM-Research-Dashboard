"""Ubuntu Baobab & GNOME Settings-inspired clean UI primitives for GEM (GTK3).

Provides:
- BaobabPillRenderer: custom Cairo CellRenderer drawing Ubuntu Disk Usage Analyzer-style
  rounded progress pills with crisp centered percentage labels (0-gridline calm rows).
- FlatTabStrip: flat 2px underline tab bar bound to a Gtk.Stack (zero chunky pills).
- CollapsibleFilterBar: clean flat single-line filter strip with smooth Gtk.Revealer drawer.
- AccordionInspector: dual-layer Inspector (Layer 1 Diagnostic Summary above Layer 2 Immutable Record).
- ComparerDiffTable: side-by-side multi-arm diff TreeView for any item_id.
- BurpSummaryCards: Ubuntu Settings-style Session Overview, Model Scoreboard (with Baobab pills),
  and Past Sessions Archive cards.
"""
from __future__ import annotations

import datetime
import json
import math
import re
from typing import Any, Callable, Mapping, Sequence

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("Pango", "1.0")
gi.require_version("PangoCairo", "1.0")
from gi.repository import GObject, Gtk, Pango, PangoCairo  # noqa: E402

from .plain_interpreter import interpret_event_plain_english  # noqa: E402
from .stream_format import _short, extract_inspector_sections, extract_simplex_bars  # noqa: E402


BURP_CSS = """
/* Wide 10px mouse splitters: subtle 2px center track that lights up smoothly on hover */
paned.horizontal > separator {
    min-width: 10px;
    background: transparent;
    background-image: linear-gradient(
        to right,
        transparent 4px,
        alpha(@theme_fg_color, 0.14) 4px,
        alpha(@theme_fg_color, 0.14) 6px,
        transparent 6px
    );
}
paned.horizontal > separator:hover {
    background-image: linear-gradient(
        to right,
        alpha(@theme_fg_color, 0.05) 0px,
        alpha(@theme_fg_color, 0.42) 4px,
        alpha(@theme_fg_color, 0.42) 6px,
        alpha(@theme_fg_color, 0.05) 10px
    );
}
paned.vertical > separator {
    min-height: 10px;
    background: transparent;
    background-image: linear-gradient(
        to bottom,
        transparent 4px,
        alpha(@theme_fg_color, 0.14) 4px,
        alpha(@theme_fg_color, 0.14) 6px,
        transparent 6px
    );
}
paned.vertical > separator:hover {
    background-image: linear-gradient(
        to bottom,
        alpha(@theme_fg_color, 0.05) 0px,
        alpha(@theme_fg_color, 0.42) 4px,
        alpha(@theme_fg_color, 0.42) 6px,
        alpha(@theme_fg_color, 0.05) 10px
    );
}

/* Flat underline tab bar */
.burp-tabbar {
    border-bottom: 1px solid alpha(@theme_fg_color, 0.12);
    padding: 0 2px;
}
.burp-tabbar button {
    background: transparent;
    background-image: none;
    border: none;
    border-bottom: 2px solid transparent;
    border-radius: 0;
    box-shadow: none;
    padding: 5px 10px 4px 10px;
    min-height: 0;
    min-width: 0;
    font-weight: 500;
    opacity: 0.72;
}
.burp-tabbar button:hover {
    opacity: 0.96;
    background: alpha(@theme_fg_color, 0.05);
}
.burp-tabbar-blue button:checked {
    border-bottom: 2px solid #3b82f6;
    opacity: 1.0;
    font-weight: 700;
}
.burp-tabbar-pink button:checked {
    border-bottom: 2px solid #ec4899;
    opacity: 1.0;
    font-weight: 700;
}
.burp-tabbar-bp button.burp-tab-blue:checked {
    border-bottom: 2px solid #3b82f6;
    opacity: 1.0;
    font-weight: 700;
}
.burp-tabbar-bp button.burp-tab-pink:checked {
    border-bottom: 2px solid #ec4899;
    opacity: 1.0;
    font-weight: 700;
}
.burp-tab-sep {
    min-width: 1px;
    margin: 5px 6px;
    background: alpha(@theme_fg_color, 0.16);
}

/* Clean segmented view switcher (Ubuntu libadwaita style) */
.gem-segmented {
    background: alpha(@theme_fg_color, 0.06);
    border: 1px solid alpha(@theme_fg_color, 0.10);
    border-radius: 6px;
    padding: 2px;
}
.gem-segmented button {
    background: transparent;
    background-image: none;
    border: none;
    border-radius: 4px;
    box-shadow: none;
    padding: 2px 8px;
    min-height: 20px;
    min-width: 0;
    opacity: 0.74;
}
.gem-segmented button:hover {
    opacity: 0.96;
}
.panel-blue .gem-segmented button:checked {
    background: alpha(#3b82f6, 0.24);
    opacity: 1.0;
    font-weight: 600;
}
.panel-pink .gem-segmented button:checked,
.panel-bp .gem-segmented button:checked {
    background: alpha(#ec4899, 0.24);
    opacity: 1.0;
    font-weight: 600;
}

/* Flat calm filter bar (zero nested-box clutter) */
.burp-filter-banner {
    background: transparent;
    border: none;
    border-bottom: 1px solid alpha(@theme_fg_color, 0.09);
    border-radius: 0;
    padding: 2px 2px 4px 2px;
    min-height: 24px;
}
.burp-filter-banner button.flat-banner-btn {
    background: transparent;
    background-image: none;
    border: none;
    box-shadow: none;
    padding: 2px 4px;
    min-height: 0;
    opacity: 0.78;
}
.burp-filter-banner button.flat-banner-btn:hover {
    opacity: 1.0;
}
.burp-filter-drawer {
    background: alpha(@theme_fg_color, 0.03);
    border-bottom: 1px solid alpha(@theme_fg_color, 0.10);
    border-radius: 0;
    padding: 6px 4px;
}

/* Ubuntu Disk Usage Analyzer (Baobab) calm zero-gridline TreeView aesthetic */
treeview.baobab-tree {
    -GtkTreeView-grid-line-width: 0;
    -GtkTreeView-vertical-separator: 2;
    -GtkTreeView-horizontal-separator: 8;
    -GtkTreeView-expander-size: 13;
}
treeview.baobab-tree header button {
    background: transparent;
    background-image: none;
    border: none;
    border-bottom: 1px solid alpha(@theme_fg_color, 0.10);
    border-radius: 0;
    box-shadow: none;
    padding: 5px 8px;
    min-height: 24px;
    opacity: 0.65;
    font-weight: 500;
}
treeview.baobab-tree header button:hover {
    opacity: 0.95;
    background: alpha(@theme_fg_color, 0.04);
}
.panel-blue treeview.baobab-tree:selected,
.panel-blue treeview.baobab-tree:selected:focus,
.panel-bp treeview.blue-tree:selected,
.panel-bp treeview.blue-tree:selected:focus {
    background: alpha(#3b82f6, 0.22);
    background-image: none;
    color: @theme_fg_color;
}
.panel-pink treeview.baobab-tree:selected,
.panel-pink treeview.baobab-tree:selected:focus,
.panel-bp treeview.pink-tree:selected,
.panel-bp treeview.pink-tree:selected:focus,
.panel-bp treeview.baobab-tree:selected,
.panel-bp treeview.baobab-tree:selected:focus {
    background: alpha(#ec4899, 0.22);
    background-image: none;
    color: @theme_fg_color;
}
treeview.baobab-tree:focus {
    outline: none;
}

/* Ubuntu Settings-style rounded grouped preference & Lab cards */
.ubuntu-pref-heading {
    margin-left: 2px;
}
.ubuntu-pref-sub {
    opacity: 0.68;
}
.ubuntu-pref-group,
.burp-card {
    background: alpha(@theme_fg_color, 0.04);
    border: 1px solid alpha(@theme_fg_color, 0.11);
    border-radius: 8px;
    padding: 4px 6px;
}
.ubuntu-pref-group {
    padding: 0;
}
.ubuntu-pref-row {
    padding: 9px 12px;
}
.ubuntu-card {
    background: alpha(@theme_fg_color, 0.04);
    border: 1px solid alpha(@theme_fg_color, 0.11);
    border-radius: 8px;
    padding: 10px 12px;
}
.ubuntu-guide-card-blue {
    background: alpha(@theme_fg_color, 0.032);
    border: 1px solid alpha(@theme_fg_color, 0.11);
    border-left: 2px solid alpha(#60A5FA, 0.78);
    border-radius: 12px;
    padding: 14px 16px;
}
.ubuntu-guide-card-pink {
    background: alpha(@theme_fg_color, 0.032);
    border: 1px solid alpha(@theme_fg_color, 0.11);
    border-left: 2px solid alpha(#F472B6, 0.78);
    border-radius: 12px;
    padding: 14px 16px;
}
.gem-kpi-tile {
    background: alpha(@theme_fg_color, 0.038);
    border: 1px solid alpha(@theme_fg_color, 0.09);
    border-radius: 9px;
    padding: 8px 11px;
}
.gem-kpi-label {
    font-size: 10px;
    font-weight: 700;
    letter-spacing: 0.08em;
    opacity: 0.56;
}
.gem-kpi-value {
    font-size: 13px;
    font-weight: 600;
}
.gem-draft-card {
    background: alpha(@theme_fg_color, 0.032);
    border: 1px solid alpha(@theme_fg_color, 0.11);
    border-radius: 12px;
    padding: 13px 16px;
}
.gem-draft-card-blue {
    border-left: 2px solid alpha(#60A5FA, 0.78);
}
.gem-draft-card-pink {
    border-left: 2px solid alpha(#F472B6, 0.78);
}
.gem-draft-card-slate {
    border-left: 2px solid alpha(@theme_fg_color, 0.36);
}
.gem-draft-kicker {
    font-size: 10px;
    font-weight: 700;
    letter-spacing: 0.09em;
    opacity: 0.56;
}
.gem-draft-pill {
    border-radius: 7px;
    padding: 4px 10px;
    border: 1px solid alpha(@theme_fg_color, 0.14);
    background: alpha(@theme_fg_color, 0.045);
    background-image: none;
    box-shadow: none;
    font-size: 12px;
    font-weight: 500;
}
.gem-draft-pill:hover {
    background: alpha(@theme_fg_color, 0.10);
    border-color: alpha(@theme_fg_color, 0.24);
}
.gem-action-bar {
    border-top: 1px solid alpha(@theme_fg_color, 0.10);
    padding: 8px 4px 2px 4px;
}
.gem-optics-frame {
    background: alpha(@theme_fg_color, 0.025);
    border: 1px solid alpha(@theme_fg_color, 0.11);
    border-left: 2px solid alpha(#60A5FA, 0.72);
    border-radius: 12px;
    padding: 8px;
}
.ubuntu-app-card {
    background: alpha(@theme_fg_color, 0.036);
    border: 1px solid alpha(@theme_fg_color, 0.11);
    border-radius: 11px;
    padding: 9px 12px;
}
.ubuntu-app-card:hover {
    background: alpha(@theme_fg_color, 0.075);
    border: 1px solid alpha(@theme_fg_color, 0.22);
}
.ubuntu-app-card-selected {
    background: alpha(#ec4899, 0.12);
    border: 1px solid alpha(#F472B6, 0.52);
    border-left: 2px solid #F472B6;
    border-radius: 11px;
    padding: 9px 12px;
}
.ubuntu-app-badge {
    border-radius: 8px;
    padding: 4px 6px;
    font-weight: 700;
    min-width: 34px;
    min-height: 34px;
}
.ubuntu-badge-blue { background: alpha(#3b82f6, 0.16); color: #60a5fa; border: 1px solid alpha(#60a5fa, 0.34); }
.ubuntu-badge-pink { background: alpha(#ec4899, 0.16); color: #f472b6; border: 1px solid alpha(#f472b6, 0.34); }
.ubuntu-badge-green { background: alpha(#3b82f6, 0.12); color: #93c5fd; border: 1px solid alpha(#60a5fa, 0.28); }
.ubuntu-badge-purple { background: alpha(#a855f7, 0.16); color: #c084fc; border: 1px solid alpha(#c084fc, 0.34); }
.ubuntu-badge-amber { background: alpha(#d29922, 0.16); color: #e3b341; border: 1px solid alpha(#e3b341, 0.34); }
.ubuntu-role-pill {
    border-radius: 6px;
    padding: 2px 8px;
    font-size: 11px;
    font-weight: 700;
    letter-spacing: 0.04em;
}
.ubuntu-pref-sidebar list {
    background: transparent;
}
.ubuntu-pref-sidebar row {
    padding: 8px 14px;
    border-radius: 6px;
    margin: 2px 6px;
}

/* Dual-Layer Inspector cards */
.burp-plain-card-pink {
    background: alpha(#ec4899, 0.07);
    border: 1px solid alpha(#ec4899, 0.24);
    border-left: 3px solid #ec4899;
    border-radius: 6px;
    padding: 6px 8px;
}
.burp-plain-card-blue {
    background: alpha(#3b82f6, 0.07);
    border: 1px solid alpha(#3b82f6, 0.24);
    border-left: 3px solid #3b82f6;
    border-radius: 6px;
    padding: 6px 8px;
}
.burp-zoe-card {
    background: alpha(#a855f7, 0.07);
    border: 1px solid alpha(#a855f7, 0.24);
    border-left: 3px solid #a855f7;
    border-radius: 6px;
    padding: 6px 8px;
}
.burp-verdict-pill {
    border-radius: 4px;
    padding: 1px 7px;
    font-weight: 700;
}
.burp-verdict-ok {
    background: alpha(#3b82f6, 0.14);
    color: #93c5fd;
    border: 1px solid alpha(#60a5fa, 0.36);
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
    background: alpha(#3b82f6, 0.18);
    color: #79c0ff;
    border: 1px solid alpha(#3b82f6, 0.42);
}
.burp-plain-headline {
    font-weight: 600;
}
.burp-layer-divider {
    opacity: 0.58;
    font-weight: 700;
    letter-spacing: 0.5px;
    padding: 4px 2px 1px 2px;
}
.burp-micro-legend {
    opacity: 0.64;
    padding-top: 2px;
}
.burp-kv-key {
    opacity: 0.66;
}
.burp-status-bar {
    border-top: 1px solid alpha(@theme_fg_color, 0.10);
    padding: 4px 4px 1px 4px;
    opacity: 0.72;
}
.panel-bp .burp-chip-flat-toggle {
    background: transparent;
    background-image: none;
    box-shadow: none;
    border: none;
    border-bottom: 2px solid transparent;
    border-radius: 0;
    padding: 3px 9px 2px 9px;
    min-height: 26px;
    opacity: 0.74;
}
.panel-bp .burp-chip-flat-toggle:hover {
    background: transparent;
    background-image: none;
    box-shadow: none;
    opacity: 1.0;
    border-bottom-color: alpha(#3b82f6, 0.65);
}
.panel-bp .burp-chip-flat-toggle:checked {
    background: transparent;
    background-image: none;
    box-shadow: none;
    opacity: 1.0;
    font-weight: 600;
    border-bottom-color: #3b82f6;
}
.panel-bp .burp-desire-chip {
    background: transparent;
    background-image: none;
    box-shadow: none;
    border: none;
    border-bottom: 2px solid transparent;
    border-radius: 0;
    padding: 3px 10px 2px 10px;
    min-height: 26px;
    opacity: 0.74;
}
.panel-bp .burp-desire-chip:hover {
    background: transparent;
    background-image: none;
    box-shadow: none;
    opacity: 1.0;
    border-bottom-color: alpha(#3b82f6, 0.55);
}
.panel-bp .burp-desire-chip:checked {
    background: transparent;
    background-image: none;
    box-shadow: none;
    opacity: 1.0;
    font-weight: 600;
    border-bottom-color: #3b82f6;
}
.panel-bp .burp-desire-chip-pink:hover {
    border-bottom-color: alpha(#ec4899, 0.55);
}
.panel-bp .burp-desire-chip-pink:checked {
    background: transparent;
    background-image: none;
    box-shadow: none;
    opacity: 1.0;
    font-weight: 600;
    border-bottom-color: #ec4899;
}
.panel-bp .burp-desire-chip-alert {
    color: #f472b6;
}
.burp-auto-pill {
    border-radius: 6px;
    padding: 2px 9px;
    min-height: 26px;
    font-weight: 600;
    border: 1px solid alpha(#3b82f6, 0.42);
    background: alpha(#3b82f6, 0.12);
    opacity: 0.92;
}
.burp-auto-pill:checked {
    background: alpha(#3b82f6, 0.24);
    border-color: #3b82f6;
}

/* Uniform calm control sizing across Blue, Pink, and Unified BP (matching ABLATION Lab rhythm) */
.panel-blue button,
.panel-pink button,
.panel-bp button,
.panel-blue entry,
.panel-pink entry,
.panel-bp entry,
.panel-blue combobox button,
.panel-pink combobox button,
.panel-bp combobox button {
    min-height: 26px;
    min-width: 0;
    padding: 2px 9px;
    border-radius: 6px;
}
.panel-blue .burp-tabbar button,
.panel-pink .burp-tabbar button,
.panel-bp .burp-tabbar button {
    padding: 5px 10px 4px 10px;
    min-height: 28px;
    border-radius: 0;
}
.panel-blue .burp-mini-btn,
.panel-pink .burp-mini-btn,
.panel-bp .burp-mini-btn {
    padding: 2px 9px;
    min-height: 26px;
    min-width: 0;
    border-radius: 6px;
}

/* Strict per-column focus accents */
.panel-blue *:focus {
    outline-style: solid;
    outline-width: 1px;
    outline-offset: 1px;
    outline-color: alpha(#3b82f6, 0.75);
}
.panel-pink *:focus,
.panel-bp *:focus {
    outline-style: solid;
    outline-width: 1px;
    outline-offset: 1px;
    outline-color: alpha(#ec4899, 0.75);
}
.panel-blue .burp-filter-banner button:focus,
.panel-pink .burp-filter-banner button:focus,
.panel-bp .burp-filter-banner button:focus,
.panel-center vte-terminal:focus {
    outline: none;
}

.burp-simplex-bar trough {
    min-height: 7px;
    border-radius: 4px;
}
.burp-simplex-bar progress {
    min-height: 7px;
    border-radius: 4px;
}
.burp-simplex-above-blue progress {
    background-image: none;
    background: #3b82f6;
}
.burp-simplex-above-pink progress {
    background-image: none;
    background: #ec4899;
}
.burp-simplex-below progress {
    background-image: none;
    background: alpha(@theme_fg_color, 0.28);
}
.burp-menu-btn {
    padding: 2px 6px;
    min-height: 20px;
    min-width: 0;
}
.gem-merge-workspace {
    background: alpha(@theme_fg_color, 0.015);
    border-left: 1px solid alpha(@theme_fg_color, 0.08);
}
.gem-merge-drop-hover {
    background: alpha(#ec4899, 0.07);
    border: 1px dashed alpha(#ec4899, 0.55);
    border-radius: 6px;
}
.gem-merge-placeholder {
    font-size: 14px;
    font-weight: 500;
    opacity: 0.44;
    letter-spacing: 0.3px;
}
.gem-merge-subhint {
    font-size: 11px;
    opacity: 0.48;
}
.gem-merge-chip {
    background: alpha(@theme_fg_color, 0.05);
    border: 1px solid alpha(@theme_fg_color, 0.14);
    border-radius: 5px;
    padding: 1px 4px;
}
.gem-merge-chip-btn {
    padding: 1px 4px;
    min-height: 20px;
    min-width: 18px;
    font-size: 11px;
}
.gem-inline-json-view {
    font-family: monospace;
    font-size: 11px;
}
headerbar.gem-slim-header {
    min-height: 34px;
    padding-top: 2px;
    padding-bottom: 2px;
}
headerbar.gem-slim-header button.titlebutton {
    min-height: 20px;
    min-width: 20px;
    padding: 1px;
    margin-top: 2px;
    margin-bottom: 2px;
}
headerbar.gem-slim-header .logo-shuffle-btn {
    padding: 3px 10px 2px 10px;
    margin-top: 0;
    margin-bottom: 0;
    min-height: 24px;
    border: none;
    border-bottom: 2px solid transparent;
    border-radius: 0;
    background: transparent;
    background-image: none;
    box-shadow: none;
}
headerbar.gem-slim-header .logo-shuffle-btn:hover {
    background: transparent;
    background-image: none;
    box-shadow: none;
    border-bottom-color: alpha(@theme_fg_color, 0.28);
}
headerbar.gem-slim-header .logo-shuffle-btn.gem-logo-drawer-open,
headerbar.gem-slim-header .logo-shuffle-btn:checked {
    background: transparent;
    background-image: none;
    box-shadow: none;
    border-bottom-color: alpha(@theme_fg_color, 0.45);
}
headerbar.gem-slim-header .gem-hdr-wing-btn {
    padding: 3px 9px 2px 9px;
    min-height: 24px;
    min-width: 0;
    border: none;
    border-bottom: 2px solid transparent;
    border-radius: 0;
    background: transparent;
    background-image: none;
    box-shadow: none;
    margin-top: 0;
    margin-bottom: 0;
    opacity: 0.78;
}
headerbar.gem-slim-header .gem-hdr-wing-blue:hover {
    background: transparent;
    background-image: none;
    box-shadow: none;
    opacity: 1.0;
    border-bottom-color: alpha(#3b82f6, 0.65);
}
headerbar.gem-slim-header .gem-hdr-wing-blue.gem-hdr-wing-active,
headerbar.gem-slim-header .gem-hdr-wing-blue:checked {
    background: transparent;
    background-image: none;
    box-shadow: none;
    opacity: 1.0;
    font-weight: 600;
    border-bottom-color: #3b82f6;
}
headerbar.gem-slim-header .gem-hdr-wing-blue.burp-verdict-warn {
    background: transparent;
    background-image: none;
    border: none;
    border-bottom: 2px solid #e3b341;
    color: #e3b341;
    opacity: 1.0;
    font-weight: 600;
}
headerbar.gem-slim-header .gem-hdr-wing-pink:hover {
    background: transparent;
    background-image: none;
    box-shadow: none;
    opacity: 1.0;
    border-bottom-color: alpha(#ec4899, 0.65);
}
headerbar.gem-slim-header .gem-hdr-wing-pink.gem-hdr-wing-active,
headerbar.gem-slim-header .gem-hdr-wing-pink:checked {
    background: transparent;
    background-image: none;
    box-shadow: none;
    opacity: 1.0;
    font-weight: 600;
    border-bottom-color: #ec4899;
}
.gem-bp-context-bar {
    padding: 2px 0 4px 0;
    border-bottom: 1px solid alpha(@theme_fg_color, 0.10);
}
.gem-bp-context-title {
    font-weight: 600;
}
.gem-bp-context-title-blue {
    color: #3b82f6;
}
.gem-bp-context-title-pink {
    color: #ec4899;
}
"""


_PILL_ACCENT_RGB: dict[str, tuple[float, float, float]] = {
    "blue": (0.231, 0.510, 0.965),     # #3b82f6
    "pink": (0.878, 0.306, 0.624),     # #e04e9f (calm Baobab magenta-pink)
    "green": (0.247, 0.725, 0.314),    # #3fb950
    "amber": (0.855, 0.647, 0.149),    # #daa526
    "red": (0.910, 0.318, 0.286),      # #e85149
    "purple": (0.659, 0.333, 0.969),   # #a855f7
    "slate": (0.451, 0.510, 0.588),    # #738296
}


def _rounded_rect(cr: Any, x: float, y: float, w: float, h: float, r: float) -> None:
    r = max(0.0, min(r, w / 2.0, h / 2.0))
    cr.new_sub_path()
    cr.arc(x + w - r, y + r, r, -math.pi / 2.0, 0.0)
    cr.arc(x + w - r, y + h - r, r, 0.0, math.pi / 2.0)
    cr.arc(x + r, y + h - r, r, math.pi / 2.0, math.pi)
    cr.arc(x + r, y + r, r, math.pi, 1.5 * math.pi)
    cr.close_path()


class BaobabPillRenderer(Gtk.CellRenderer):
    """Ubuntu Disk Usage Analyzer (Baobab)-style rounded percentage pill bar rendered in Cairo."""

    __gproperties__ = {
        "percent": (float, "Percent", "Fill percent 0..100 (<0 hides pill)", -1.0, 100.0, -1.0, GObject.ParamFlags.READWRITE),
        "accent": (str, "Accent", "Color key (blue, pink, green, amber, red, purple, slate)", "blue", GObject.ParamFlags.READWRITE),
        "label": (str, "Label", "Optional override text inside pill", "", GObject.ParamFlags.READWRITE),
    }

    def __init__(self, *, default_accent: str = "blue", pill_width: int = 58, pill_height: int = 19) -> None:
        super().__init__()
        self._percent: float = -1.0
        self._accent: str = default_accent
        self._label: str = ""
        self._pill_w = int(pill_width)
        self._pill_h = int(pill_height)
        self.set_property("ypad", 6)
        self.set_property("xpad", 4)

    def do_get_property(self, prop: Any) -> Any:
        if prop.name == "percent":
            return self._percent
        if prop.name == "accent":
            return self._accent
        if prop.name == "label":
            return self._label
        raise AttributeError(f"Unknown property {prop.name}")

    def do_set_property(self, prop: Any, value: Any) -> None:
        if prop.name == "percent":
            self._percent = float(value)
        elif prop.name == "accent":
            self._accent = str(value or "blue")
        elif prop.name == "label":
            self._label = str(value or "")
        else:
            raise AttributeError(f"Unknown property {prop.name}")

    def do_get_size(self, _widget: Gtk.Widget, _cell_area: Any) -> tuple[int, int, int, int]:
        xpad = int(self.get_property("xpad"))
        ypad = int(self.get_property("ypad"))
        return 0, 0, self._pill_w + xpad * 2, self._pill_h + ypad * 2

    def do_render(self, cr: Any, widget: Gtk.Widget, _bg_area: Any, cell_area: Any, _flags: Any) -> None:
        pct = self._percent
        if pct < 0.0 and not self._label:
            return
        pct_clamped = max(0.0, min(100.0, pct))
        pw = min(self._pill_w, max(36, cell_area.width - 4))
        ph = min(self._pill_h, max(15, cell_area.height - 6))
        x = float(cell_area.x + 2)
        y = float(cell_area.y + (cell_area.height - ph) / 2.0)
        radius = 5.0

        sc = widget.get_style_context()
        ok_fg, fg_c = sc.lookup_color("theme_fg_color")
        fg_rgb = (fg_c.red, fg_c.green, fg_c.blue) if ok_fg else (0.90, 0.90, 0.92)
        is_dark = (0.299 * fg_rgb[0] + 0.587 * fg_rgb[1] + 0.114 * fg_rgb[2]) > 0.5

        cr.save()
        # Capsule track
        _rounded_rect(cr, x, y, pw, ph, radius)
        if is_dark:
            cr.set_source_rgba(1.0, 1.0, 1.0, 0.09)
        else:
            cr.set_source_rgba(0.0, 0.0, 0.0, 0.08)
        cr.fill_preserve()
        cr.set_source_rgba(fg_rgb[0], fg_rgb[1], fg_rgb[2], 0.16)
        cr.set_line_width(1.0)
        cr.stroke()

        # Clipped progress fill inside rounded capsule
        if pct_clamped > 0.0:
            cr.save()
            _rounded_rect(cr, x, y, pw, ph, radius)
            cr.clip()
            fill_w = max(3.0, pw * (pct_clamped / 100.0))
            r, g, b = _PILL_ACCENT_RGB.get(self._accent, _PILL_ACCENT_RGB["blue"])
            cr.set_source_rgba(r, g, b, 0.92)
            _rounded_rect(cr, x, y, fill_w, ph, min(radius, fill_w / 2.0))
            cr.fill()
            cr.restore()

        # Crisp centered/right-aligned text inside pill
        txt = self._label if self._label else (f"{pct_clamped:.1f}%" if pct_clamped < 99.95 else "100%")
        layout = PangoCairo.create_layout(cr)
        raw_fd = sc.get_property("font", Gtk.StateFlags.NORMAL)
        fd = raw_fd.copy() if isinstance(raw_fd, Pango.FontDescription) else Pango.FontDescription("Sans 9")
        cur_sz = fd.get_size()
        if cur_sz > 0:
            fd.set_size(max(int(8.2 * Pango.SCALE), int(cur_sz * 0.90)))
        fd.set_weight(Pango.Weight.SEMIBOLD)
        layout.set_font_description(fd)
        layout.set_text(txt, -1)
        tw, th = layout.get_pixel_size()
        tx = x + max(3.0, (pw - tw) / 2.0)
        ty = y + max(0.0, (ph - th) / 2.0)
        if pct_clamped >= 48.0:
            cr.set_source_rgba(1.0, 1.0, 1.0, 0.96)
        else:
            cr.set_source_rgba(fg_rgb[0], fg_rgb[1], fg_rgb[2], 0.88)
        cr.move_to(tx, ty)
        PangoCairo.show_layout(cr, layout)
        cr.restore()


def format_relative_age(ts_str: str | None, *, mtime_ns: int | None = None) -> str:
    """Format an ISO timestamp, session ID prefix, or file mtime_ns into calm Baobab-style labels."""
    s = str(ts_str or "").strip()
    now = datetime.datetime.now(datetime.timezone.utc)
    dt: datetime.datetime | None = None
    if mtime_ns is not None and int(mtime_ns) > 0:
        try:
            dt = datetime.datetime.fromtimestamp(int(mtime_ns) / 1e9, tz=datetime.timezone.utc)
        except (OSError, OverflowError, ValueError):
            dt = None
    if dt is None and s:
        # Session ID style: 20261225T165352Z-...
        m_sid = re.match(r"^(\d{4})(\d{2})(\d{2})T(\d{2})(\d{2})(\d{2})Z", s)
        if m_sid:
            try:
                y, mo, d, hh, mm, ss = (int(x) for x in m_sid.groups())
                dt = datetime.datetime(y, mo, d, hh, mm, ss, tzinfo=datetime.timezone.utc)
            except ValueError:
                dt = None
        if dt is None:
            try:
                iso = s[:-1] + "+00:00" if s.endswith("Z") else s
                dt = datetime.datetime.fromisoformat(iso)
                if dt.tzinfo is None:
                    dt = dt.replace(tzinfo=datetime.timezone.utc)
            except ValueError:
                return "-"
    if dt is None:
        return ""
    delta_s = (now - dt).total_seconds()
    if 0 <= delta_s < 60:
        return "Just now"
    if 60 <= delta_s < 3600:
        return f"{int(delta_s // 60)}m ago"
    days = (now.date() - dt.date()).days
    if days <= 0:
        return "Today"
    if days == 1:
        return "1 day"
    if days < 30:
        return f"{days} days"
    months = max(1, days // 30)
    return "1 month" if months == 1 else f"{months} months"


def format_short_time(ts_str: str | None) -> str:
    """Return HH:MM for an event timestamp or empty string."""
    s = str(ts_str or "").strip()
    m = re.search(r"T(\d{2}:\d{2})", s)
    return m.group(1) if m else ""


def format_bytes_human(n_bytes: int) -> str:
    v = float(max(0, int(n_bytes)))
    for unit in ("B", "kB", "MB", "GB"):
        if v < 1024.0 or unit == "GB":
            return f"{v:.0f} {unit}" if unit == "B" else f"{v:.1f} {unit}"
        v /= 1024.0
    return f"{v:.1f} GB"


_FLOAT_RE = re.compile(r"-?\d+(?:\.\d+)?")
_PHI4_RE = re.compile(r"Phi4\s*=\s*(-?\d+(?:\.\d+)?)", re.IGNORECASE)
_ATAU_RE = re.compile(r"\bA\s*=\s*(\d+)")
_PCT_RE = re.compile(r"\((\d+(?:\.\d+)?)%\)")
_CORRECT_FRAC_RE = re.compile(r"^(\d+)\s*/\s*(\d+)\s+correct\b", re.IGNORECASE)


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
        cm = _CORRECT_FRAC_RE.match(s)
        if cm:
            ok_n = int(cm.group(1))
            tot_n = max(1, int(cm.group(2)))
            return (2, ok_n / tot_n, ok_n, s.lower())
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
    """3-state column sorter (Asc -> Desc -> Unsorted) + drag-reorderable columns.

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
    """Clean flat 2px underline tab strip bound to a Gtk.Stack."""

    def __init__(self, stack: Gtk.Stack, *, accent: str = "blue", trailing: Sequence[Gtk.Widget] = ()) -> None:
        super().__init__(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)
        self.stack = stack
        self.buttons: dict[str, Gtk.RadioButton] = {}
        self._syncing = False
        sc = self.get_style_context()
        sc.add_class("burp-tabbar")
        if accent == "bp":
            sc.add_class("burp-tabbar-bp")
        else:
            sc.add_class("burp-tabbar-pink" if accent == "pink" else "burp-tabbar-blue")

        self._tab_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=2)
        self.pack_start(self._tab_box, True, True, 0)
        for w in trailing:
            self.pack_end(w, False, False, 2)

        self._group_leader: Gtk.RadioButton | None = None
        self.on_tab_clicked: Callable[[str], None] | None = None
        self.stack.connect("notify::visible-child-name", self._on_stack_changed)

    def add_separator(self) -> None:
        sep = Gtk.Box()
        sep.get_style_context().add_class("burp-tab-sep")
        self._tab_box.pack_start(sep, False, False, 0)

    def add_tab(self, name: str, title: str, widget: Gtk.Widget, *, accent: str | None = None) -> Gtk.RadioButton:
        self.stack.add_titled(widget, name, title)
        btn = Gtk.RadioButton.new_with_label_from_widget(self._group_leader, title)
        btn.set_mode(False)
        if accent == "blue":
            btn.get_style_context().add_class("burp-tab-blue")
        elif accent == "pink":
            btn.get_style_context().add_class("burp-tab-pink")
        if self._group_leader is None:
            self._group_leader = btn
            btn.set_active(True)
        btn.connect("toggled", self._on_btn_toggled, name)
        btn.connect("clicked", self._on_btn_clicked, name)
        self._tab_box.pack_start(btn, False, False, 0)
        self.buttons[name] = btn
        return btn

    def attach_page(self, name: str, title: str, widget: Gtk.Widget) -> None:
        """Re-attach a pre-registered page widget into this strip's Gtk.Stack without rebuilding tab buttons."""
        parent = widget.get_parent()
        if parent is not None and parent is not self.stack:
            parent.remove(widget)
        if widget.get_parent() is None:
            self.stack.add_titled(widget, name, title)

    def set_active(self, name: str) -> None:
        btn = self.buttons.get(name)
        if btn is not None:
            self._syncing = True
            try:
                if not btn.get_active():
                    btn.set_active(True)
                self.stack.set_visible_child_name(name)
            finally:
                self._syncing = False

    def set_tab_label(self, name: str, title: str) -> None:
        btn = self.buttons.get(name)
        if btn is not None:
            btn.set_label(title)

    def _on_btn_clicked(self, _btn: Gtk.RadioButton, name: str) -> None:
        if self._syncing:
            return
        if callable(self.on_tab_clicked):
            self.on_tab_clicked(name)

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
    """Flat single-line filter strip that smoothly expands a clean drawer on click."""

    def __init__(self, initial_summary: str = "Filter: Showing all items") -> None:
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        banner = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        banner.get_style_context().add_class("burp-filter-banner")

        self.toggle_btn = Gtk.ToggleButton()
        self.toggle_btn.set_can_focus(False)
        self.toggle_btn.get_style_context().add_class("flat-banner-btn")
        self.toggle_btn.set_relief(Gtk.ReliefStyle.NONE)
        self._lbl = Gtk.Label(label=f"\u203a  {initial_summary}", xalign=0)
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
        arrow = "\u2304" if self.toggle_btn.get_active() else "\u203a"
        self._lbl.set_text(f"{arrow}  {text}")

    def set_expanded(self, expanded: bool) -> None:
        self.toggle_btn.set_active(bool(expanded))

    def _on_toggled(self, btn: Gtk.ToggleButton) -> None:
        on = btn.get_active()
        self.revealer.set_reveal_child(on)
        arrow = "\u2304" if on else "\u203a"
        self._lbl.set_text(f"{arrow}  {self._summary_text}")


from .burp_engines import choose_desire_path_view  # noqa: E402,F401


class AccordionInspector(Gtk.ScrolledWindow):
    """Dual-layer Inspector: Layer 1 Diagnostic Summary above Layer 2 Immutable SHA-384 Record."""

    def __init__(
        self,
        *,
        side: str = "pink",
        view_mode: str = "both",
        on_peer_activated: Callable[[int], None] | None = None,
    ) -> None:
        super().__init__()
        self.side = side
        self.show_plain: bool = True
        self.view_mode: str = view_mode if view_mode in ("both", "summary", "record", "unified") else "both"
        self.on_peer_activated: Callable[[int], None] | None = on_peer_activated
        self._last_ev: Mapping[str, Any] | None = None
        self._last_autopsy: Mapping[str, Any] | None = None
        self._last_diff_rows: Sequence[Mapping[str, Any]] | None = None
        self._zoe_explanation: str | None = None
        self.last_plain_summary: dict[str, Any] | None = None
        self.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        self.set_min_content_width(0)
        self.set_min_content_height(110)
        self._box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self._box.set_border_width(6)
        self.add(self._box)
        self._expanded_memory: dict[str, bool] = {}
        self.on_cards_rebuilt: Callable[[Gtk.Widget], None] | None = None
        self.set_empty("Select any trace row above to inspect its Diagnostic Summary and SHA-384 record.")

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
        if callable(self.on_cards_rebuilt):
            self.on_cards_rebuilt(self._box)

    def set_show_plain(self, enabled: bool) -> None:
        self.show_plain = bool(enabled)
        if self._last_ev is not None:
            self.set_event(
                self._last_ev,
                autopsy_info=self._last_autopsy,
                diff_rows=self._last_diff_rows,
                zoe_explanation=self._zoe_explanation,
            )

    def set_view_mode(self, mode: str) -> None:
        want = mode if mode in ("both", "summary", "record", "unified") else "both"
        if want == self.view_mode:
            return
        self.view_mode = want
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
            self.set_empty("Select any trace row above to inspect its Diagnostic Summary and SHA-384 record.")
            return
        self._last_ev = ev
        self._last_autopsy = autopsy_info
        self._last_diff_rows = diff_rows
        self._zoe_explanation = zoe_explanation
        self._clear()

        simplex_rows = extract_simplex_bars(ev)
        if self.view_mode == "unified":
            if self.show_plain:
                summary = interpret_event_plain_english(
                    ev,
                    side=self.side,
                    autopsy_info=autopsy_info,
                    diff_rows=diff_rows,
                )
                self.last_plain_summary = summary
                self._add_unified_top_card(ev, summary, simplex_rows)
            else:
                self.last_plain_summary = None
                if simplex_rows:
                    tau = float(ev.get("tau", 0.12)) if isinstance(ev.get("tau"), (int, float)) else 0.12
                    a_tau = ev.get("a_tau")
                    stitle = f"Output Distribution Simplex (A_tau={a_tau}, tau={tau:.2f})" if a_tau is not None else "Output Distribution Simplex"
                    self._add_simplex_card(stitle, simplex_rows, default_expanded=True)
            if zoe_explanation:
                self._add_zoe_explanation_card(zoe_explanation)
            if diff_rows and len(diff_rows) >= 2:
                iid = str(ev.get("item_id") or ev.get("case_id") or "").strip()
                self._add_inline_peer_compare_card(iid, diff_rows, autopsy_info=autopsy_info)
            self._add_layer_divider("IMMUTABLE RECORD (SHA-384)")
            sections = extract_inspector_sections(ev, side=self.side, autopsy_info=autopsy_info)
            for sec in sections:
                self._add_kv_card(sec["title"], sec["rows"], default_expanded=bool(sec["expanded"]))
            self._add_inline_json_card(ev)
            self._box.show_all()
            if callable(self.on_cards_rebuilt):
                self.on_cards_rebuilt(self._box)
            return

        want_plain = self.show_plain and self.view_mode in ("both", "summary")
        want_records = self.view_mode in ("record", "both") or (self.view_mode == "summary" and not self.show_plain)

        if want_plain:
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
            if self.view_mode == "summary" and simplex_rows:
                tau = float(ev.get("tau", 0.12))
                a_tau = ev.get("a_tau")
                title = f"Output Distribution Simplex (A_tau={a_tau}, tau={tau:.2f})" if a_tau is not None else "Output Distribution Simplex"
                self._add_simplex_card(title, simplex_rows, default_expanded=True)
            if want_records:
                self._add_layer_divider("IMMUTABLE RECORD (SHA-384)")
        else:
            self.last_plain_summary = None
            if zoe_explanation:
                self._add_zoe_explanation_card(zoe_explanation)

        if want_records:
            sections = extract_inspector_sections(ev, side=self.side, autopsy_info=autopsy_info)
            for idx, sec in enumerate(sections):
                self._add_kv_card(sec["title"], sec["rows"], default_expanded=bool(sec["expanded"]))
                if idx == 0 and simplex_rows:
                    tau = float(ev.get("tau", 0.12))
                    a_tau = ev.get("a_tau")
                    title = f"Output Distribution Simplex (A_tau={a_tau}, tau={tau:.2f})" if a_tau is not None else "Output Distribution Simplex"
                    self._add_simplex_card(title, simplex_rows, default_expanded=True)
        self._box.show_all()
        if callable(self.on_cards_rebuilt):
            self.on_cards_rebuilt(self._box)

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

        body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=5)
        body.set_margin_top(2)
        body.set_margin_start(4)
        body.set_margin_end(6)

        top_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        pill = Gtk.Label(label=str(summary.get("verdict_tag", "OBSERVED")), xalign=0.5)
        pill.set_valign(Gtk.Align.CENTER)
        pill.get_style_context().add_class("burp-verdict-pill")
        tone = str(summary.get("verdict_tone", "info"))
        tone_cls = {
            "ok": "burp-verdict-ok",
            "warn": "burp-verdict-warn",
            "danger": "burp-verdict-danger",
        }.get(tone, "burp-verdict-info")
        pill.get_style_context().add_class(tone_cls)

        hl = Gtk.Label(label=str(summary.get("headline", "")), xalign=0, yalign=0.5)
        hl.get_style_context().add_class("burp-plain-headline")
        hl.set_selectable(True)
        hl.set_line_wrap(True)
        hl.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
        hl.set_hexpand(True)

        top_row.pack_start(pill, False, False, 0)
        top_row.pack_start(hl, True, True, 0)
        body.pack_start(top_row, False, False, 0)

        grid = Gtk.Grid(row_spacing=4, column_spacing=12)
        grid.set_margin_top(2)
        rows = (
            ("Observation", str(summary.get("what_happened", ""))),
            ("Distributional Metrics", str(summary.get("math_decoded", ""))),
            ("Cross-Family Consensus", str(summary.get("peer_takeaway", ""))),
        )
        for r_i, (k, v) in enumerate(rows):
            kl = Gtk.Label(label=k, xalign=0, yalign=0)
            kl.get_style_context().add_class("burp-kv-key")
            kl.set_size_request(148, -1)
            vl = Gtk.Label(label=v, xalign=0, yalign=0)
            vl.set_selectable(True)
            vl.set_line_wrap(True)
            vl.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
            vl.set_hexpand(True)
            grid.attach(kl, 0, r_i, 1, 1)
            grid.attach(vl, 1, r_i, 1, 1)

        body.pack_start(grid, False, False, 0)
        # Skip duplicate "Diagnostic Summary" expander when already inside the dedicated Summary tab
        if self.view_mode == "summary":
            card.pack_start(body, False, False, 0)
        else:
            exp = Gtk.Expander(label="Diagnostic Summary")
            mkey = "Diagnostic Summary"
            exp.set_expanded(self._expanded_memory.get(mkey, True))
            exp.connect("notify::expanded", lambda e, _p, k=mkey: self._expanded_memory.__setitem__(k, e.get_expanded()))
            exp.add(body)
            card.pack_start(exp, False, False, 0)
        self._box.pack_start(card, False, False, 0)

    def _add_zoe_explanation_card(self, text: str) -> None:
        card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
        card.get_style_context().add_class("burp-zoe-card")
        exp = Gtk.Expander(label="Local Verifier Analysis (Grounded)")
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

        grid = Gtk.Grid(row_spacing=3, column_spacing=10)
        grid.set_margin_top(4)
        grid.set_margin_start(4)
        grid.set_margin_end(6)
        for r_i, (k, v) in enumerate(rows):
            kl = Gtk.Label(label=str(k), xalign=0, yalign=0)
            kl.get_style_context().add_class("burp-kv-key")
            kl.set_size_request(92, -1)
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
        mkey = "Output Distribution Simplex"
        exp.set_expanded(self._expanded_memory.get(mkey, default_expanded))
        exp.connect("notify::expanded", lambda e, _p, k=mkey: self._expanded_memory.__setitem__(k, e.get_expanded()))

        grid = Gtk.Grid(row_spacing=4, column_spacing=8)
        grid.set_margin_top(4)
        grid.set_margin_start(4)
        for r_i, item in enumerate(bars[:10]):
            opt = Gtk.Label(label=str(item["option"]), xalign=0)
            opt.set_width_chars(3)
            pct = Gtk.Label(label=f"{float(item['prob']) * 100.0:.1f}%", xalign=1)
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

    def _build_simplex_inline_box(self, title: str, bars: Sequence[Mapping[str, Any]]) -> Gtk.Box:
        vbox = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
        hdr = Gtk.Label(label=title, xalign=0)
        hdr.get_style_context().add_class("burp-kv-key")
        vbox.pack_start(hdr, False, False, 0)

        grid = Gtk.Grid(row_spacing=3, column_spacing=6)
        for r_i, item in enumerate(bars[:8]):
            opt = Gtk.Label(label=str(item["option"]), xalign=0)
            opt.set_width_chars(3)
            pct = Gtk.Label(label=f"{float(item['prob']) * 100.0:.1f}%", xalign=1)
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
            tl.set_width_chars(9)
            grid.attach(opt, 0, r_i, 1, 1)
            grid.attach(pct, 1, r_i, 1, 1)
            grid.attach(pb, 2, r_i, 1, 1)
            grid.attach(tl, 3, r_i, 1, 1)
        vbox.pack_start(grid, False, False, 0)
        return vbox

    def _add_unified_top_card(
        self,
        ev: Mapping[str, Any],
        summary: Mapping[str, Any],
        simplex_rows: Sequence[Mapping[str, Any]],
    ) -> None:
        card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        cls = "burp-plain-card-blue" if self.side == "blue" else "burp-plain-card-pink"
        card.get_style_context().add_class(cls)

        body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        body.set_margin_top(2)
        body.set_margin_start(4)
        body.set_margin_end(6)

        top_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        pill = Gtk.Label(label=str(summary.get("verdict_tag", "OBSERVED")), xalign=0.5)
        pill.set_valign(Gtk.Align.CENTER)
        pill.get_style_context().add_class("burp-verdict-pill")
        tone = str(summary.get("verdict_tone", "info"))
        tone_cls = {
            "ok": "burp-verdict-ok",
            "warn": "burp-verdict-warn",
            "danger": "burp-verdict-danger",
        }.get(tone, "burp-verdict-info")
        pill.get_style_context().add_class(tone_cls)

        hl = Gtk.Label(label=str(summary.get("headline", "")), xalign=0, yalign=0.5)
        hl.get_style_context().add_class("burp-plain-headline")
        hl.set_selectable(True)
        hl.set_line_wrap(True)
        hl.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
        hl.set_hexpand(True)
        top_row.pack_start(pill, False, False, 0)
        top_row.pack_start(hl, True, True, 0)
        body.pack_start(top_row, False, False, 0)

        diag_grid = Gtk.Grid(row_spacing=4, column_spacing=10)
        diag_grid.set_hexpand(True)
        for r_i, (k, v) in enumerate((
            ("Observation", str(summary.get("what_happened", ""))),
            ("Metrics", str(summary.get("math_decoded", ""))),
            ("Consensus", str(summary.get("peer_takeaway", ""))),
        )):
            kl = Gtk.Label(label=k, xalign=0, yalign=0)
            kl.get_style_context().add_class("burp-kv-key")
            kl.set_size_request(92, -1)
            vl = Gtk.Label(label=v, xalign=0, yalign=0)
            vl.set_selectable(True)
            vl.set_line_wrap(True)
            vl.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
            vl.set_hexpand(True)
            diag_grid.attach(kl, 0, r_i, 1, 1)
            diag_grid.attach(vl, 1, r_i, 1, 1)

        if simplex_rows:
            tau = float(ev.get("tau", 0.12)) if isinstance(ev.get("tau"), (int, float)) else 0.12
            a_tau = ev.get("a_tau")
            stitle = f"Output Distribution Simplex (A_tau={a_tau}, tau={tau:.2f})" if a_tau is not None else "Output Distribution Simplex"
            sbox = self._build_simplex_inline_box(stitle, simplex_rows)
            alloc_w = self.get_allocated_width()
            if alloc_w == 0 or alloc_w >= 760:
                split_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=14)
                split_row.pack_start(diag_grid, True, True, 0)
                vsep = Gtk.Separator(orientation=Gtk.Orientation.VERTICAL)
                split_row.pack_start(vsep, False, False, 0)
                sbox.set_size_request(250, -1)
                split_row.pack_start(sbox, False, True, 0)
                body.pack_start(split_row, False, False, 0)
            else:
                body.pack_start(diag_grid, False, False, 0)
                body.pack_start(sbox, False, False, 2)
        else:
            body.pack_start(diag_grid, False, False, 0)

        card.pack_start(body, False, False, 0)
        self._box.pack_start(card, False, False, 0)

    def _add_inline_peer_compare_card(
        self,
        item_id: str,
        rows: Sequence[Mapping[str, Any]],
        *,
        autopsy_info: Mapping[str, Any] | None = None,
    ) -> None:
        from .merge_workspace import attach_treeview_merge_drag_source

        card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
        card.get_style_context().add_class("burp-card")
        raw_pat = str(autopsy_info.get("pattern") or "").replace("CONFIDENT_BLUFF", "OVERCONFIDENT_ERROR") if autopsy_info and autopsy_info.get("found") else ""
        pat = f" [{raw_pat}]" if raw_pat else ""
        title = f"Peer Compare - {item_id or 'case'}{pat} ({len(rows)} models)"
        exp = Gtk.Expander(label=title)
        mkey = "Peer Compare"
        exp.set_expanded(self._expanded_memory.get(mkey, True))
        exp.connect("notify::expanded", lambda e, _p, k=mkey: self._expanded_memory.__setitem__(k, e.get_expanded()))

        store = Gtk.ListStore(str, str, str, str, str, str, str, str, str, int)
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
            store.append([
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

        tv = Gtk.TreeView(model=store)
        tv.get_style_context().add_class("baobab-tree")
        tv.set_grid_lines(Gtk.TreeViewGridLines.NONE)
        for idx, (name, width, expand, xalign) in enumerate((
            ("Model", 124, True, 0.0),
            ("Pred", 46, False, 1.0),
            ("Gold", 42, False, 1.0),
            ("Result", 54, False, 1.0),
            ("A\u03c4", 38, False, 1.0),
            ("\u03a64", 60, False, 1.0),
            ("Gate", 70, False, 1.0),
            ("Top Probs", 136, False, 0.0),
        )):
            rend = Gtk.CellRendererText()
            rend.set_property("ellipsize", Pango.EllipsizeMode.END)
            rend.set_property("ypad", 4)
            rend.set_property("xalign", xalign)
            col = Gtk.TreeViewColumn(name, rend, text=idx)
            col.set_alignment(xalign)
            if idx == 3:
                col.add_attribute(rend, "foreground", 8)
            col.set_min_width(width)
            col.set_expand(expand)
            col.set_resizable(True)
            tv.append_column(col)

        attach_treeview_merge_drag_source(tv, lambda m, it: [int(m[it][9])] if int(m[it][9]) > 0 else [])
        if callable(self.on_peer_activated):
            cb = self.on_peer_activated
            tv.connect(
                "row-activated",
                lambda view, path, _c: cb(int(view.get_model()[view.get_model().get_iter(path)][9]))
                if int(view.get_model()[view.get_model().get_iter(path)][9]) > 0
                else None,
            )
        exp.add(tv)
        card.pack_start(exp, False, False, 0)
        self._box.pack_start(card, False, False, 0)

    def _add_inline_json_card(self, ev: Mapping[str, Any]) -> None:
        card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        card.get_style_context().add_class("burp-card")
        exp = Gtk.Expander(label="Raw JSON Payload")
        mkey = "Raw JSON Payload"
        exp.set_expanded(self._expanded_memory.get(mkey, False))
        exp.connect("notify::expanded", lambda e, _p, k=mkey: self._expanded_memory.__setitem__(k, e.get_expanded()))

        tv = Gtk.TextView()
        tv.set_editable(False)
        tv.set_cursor_visible(False)
        tv.set_monospace(True)
        tv.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
        tv.get_style_context().add_class("gem-inline-json-view")
        tv.get_buffer().set_text(json.dumps(dict(ev), indent=2, default=str))
        tv.set_margin_top(4)
        tv.set_margin_start(4)
        tv.set_margin_end(4)
        exp.add(tv)
        card.pack_start(exp, False, False, 0)
        self._box.pack_start(card, False, False, 0)


class ComparerDiffTable(Gtk.Box):
    """Baobab-styled side-by-side arm/model diff view for one item_id."""

    def __init__(self, *, on_row_activated: Callable[[int], None] | None = None) -> None:
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        self._on_row_activated = on_row_activated
        self.header_lbl = Gtk.Label(label="Select a probed case to compare models side-by-side.", xalign=0)
        self.header_lbl.get_style_context().add_class("burp-kv-key")
        self.header_lbl.set_ellipsize(Pango.EllipsizeMode.END)
        self.header_lbl.set_margin_start(6)
        self.header_lbl.set_margin_top(4)

        hdr_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        hdr_row.pack_start(self.header_lbl, True, True, 0)
        self.token_flip_canvas: Any = None
        self._tf_cycle_btn: Gtk.Button | None = None
        self._tf_radial_btn: Gtk.Button | None = None
        try:
            from .token_flip import TokenFlipCanvas, build_discordance_token

            self._tf_cycle_btn = Gtk.Button(label="Flip Face")
            self._tf_cycle_btn.set_tooltip_text("Left-Click cycle: S_{t+1} = (S_t + 1) mod k")
            self._tf_cycle_btn.connect("clicked", self._on_tf_cycle_clicked)
            hdr_row.pack_end(self._tf_cycle_btn, False, False, 2)

            self._tf_radial_btn = Gtk.Button(label="Radial")
            self._tf_radial_btn.set_tooltip_text("Toggle Polar Radial Menu: direct face index selection F_i")
            self._tf_radial_btn.connect("clicked", self._on_tf_radial_clicked)
            hdr_row.pack_end(self._tf_radial_btn, False, False, 2)

            if TokenFlipCanvas is not None:
                self.token_flip_canvas = TokenFlipCanvas(build_discordance_token("ITEM-IDLE", [], {}))
                self.token_flip_canvas.set_size_request(240, 128)
        except Exception:
            self.token_flip_canvas = None
        self.pack_start(hdr_row, False, False, 0)
        if self.token_flip_canvas is not None:
            self.pack_start(self.token_flip_canvas, False, False, 0)

        # 0:arm, 1:pred, 2:gold, 3:res, 4:a_tau, 5:phi4, 6:action, 7:simplex, 8:fg_hex, 9:seq
        self.store = Gtk.ListStore(str, str, str, str, str, str, str, str, str, int)
        self.tree = Gtk.TreeView(model=self.store)
        self.tree.get_style_context().add_class("baobab-tree")
        self.tree.set_fixed_height_mode(True)
        self.tree.set_grid_lines(Gtk.TreeViewGridLines.NONE)
        cols = (
            ("Model", 122, True, "text", 0.0),
            ("Pred", 44, False, "text", 1.0),
            ("Gold", 34, False, "text", 1.0),
            ("Result", 48, False, "text", 1.0),
            ("A\u03c4", 34, False, "float", 1.0),
            ("\u03a64", 48, False, "float", 1.0),
            ("Gate", 70, False, "text", 1.0),
            ("Top Probs", 104, False, "text", 0.0),
        )
        sort_specs: list[tuple[Gtk.TreeViewColumn, int, str]] = []
        for idx, (name, width, expand, kind, xalign) in enumerate(cols):
            rend = Gtk.CellRendererText()
            rend.set_property("ellipsize", Pango.EllipsizeMode.END)
            rend.set_property("ypad", 6)
            rend.set_property("xalign", xalign)
            col = Gtk.TreeViewColumn(name, rend, text=idx)
            col.set_alignment(xalign)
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
        try:
            from .merge_workspace import attach_treeview_merge_drag_source

            attach_treeview_merge_drag_source(
                self.tree,
                lambda m, it: [int(m[it][9])] if int(m[it][9]) > 0 else [],
            )
        except Exception:
            pass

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

    def _on_tf_cycle_clicked(self, _btn: Gtk.Button) -> None:
        if self.token_flip_canvas is not None:
            self.token_flip_canvas.radial_open = False
            self.token_flip_canvas.machine.left_click()
            self.token_flip_canvas.queue_draw()

    def _on_tf_radial_clicked(self, _btn: Gtk.Button) -> None:
        if self.token_flip_canvas is not None:
            self.token_flip_canvas.toggle_radial_menu()

    def set_diff(
        self,
        item_id: str,
        rows: Sequence[Mapping[str, Any]],
        *,
        autopsy_info: Mapping[str, Any] | None = None,
    ) -> None:
        self.store.clear()
        if self.token_flip_canvas is not None:
            try:
                from .token_flip import build_discordance_token

                self.token_flip_canvas.set_machine(
                    build_discordance_token(item_id or "ITEM-IDLE", rows, autopsy_info)
                )
            except Exception:
                pass
        if not rows:
            self.header_lbl.set_text(
                f"Item {item_id}: single event (no multi-model comparison yet)." if item_id else "Select a probed item to compare models."
            )
            return
        pat = f" [{autopsy_info.get('pattern')}]" if autopsy_info and autopsy_info.get("found") else ""
        self.header_lbl.set_text(f"{item_id}{pat}  ({len(rows)} models)")
        is_op_trace = bool((autopsy_info or {}).get("operational_trace_only"))
        for r in rows:
            if is_op_trace:
                in_t = int(r.get("input_tokens") or 0)
                ca_t = int(r.get("cache_read_tokens") or 0)
                out_t = int(r.get("output_tokens") or 0)
                denom = in_t + ca_t
                hit_s = f"{(100.0 * ca_t / denom):.1f}%" if denom > 0 else "0.0%"
                lat = r.get("latency_ms")
                lat_s = f"{float(lat) / 1000.0:.1f}s" if isinstance(lat, (int, float)) and lat > 0 else "-"
                if str(r.get("latency_kind") or "") == "stale_clamped":
                    lat_s += "*"
                eff = str(r.get("effort") or "-")
                pred_col = eff
                gold_col = "OPS"
                res = "TRACE"
                a_s = "-"
                p4_s = "-"
                act = str(r.get("action") or "THINK_CAPTURED")
                simp_col = f"in={in_t:,} ca={ca_t:,}({hit_s}) out={out_t:,} {lat_s}"
                fg = "#3b82f6"
            else:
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
                pred_col = str(r.get("pred") or "-")
                gold_col = str(r.get("gold") or "-")
                simp_col = str(r.get("simplex") or "-")
            self.store.append([
                str(r.get("arm") or "-"),
                pred_col,
                gold_col,
                res,
                a_s,
                p4_s,
                act,
                simp_col,
                fg,
                int(r.get("seq") or 0),
            ])


class BurpSummaryCards(Gtk.ScrolledWindow):
    """Ubuntu Settings & Baobab-style Summary tab: Session Overview, Scoreboard, and Past Sessions."""

    def __init__(
        self,
        *,
        on_refresh_sessions: Callable[[], None] | None = None,
        on_replay_selected: Callable[[], None] | None = None,
        on_attach_selected: Callable[[], None] | None = None,
        on_new_session: Callable[[], None] | None = None,
        on_evaluate_session: Callable[[], None] | None = None,
    ) -> None:
        super().__init__()
        self.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        self.set_min_content_width(0)
        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        outer.set_border_width(8)
        self.add(outer)

        # Card 1: Active Session 5-KPI Horizontal Metric Strip (zero vertical bloat)
        c1 = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        c1.get_style_context().add_class("ubuntu-guide-card-blue")
        h1_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        h1 = Gtk.Label(xalign=0)
        h1.set_markup("<b>Active Session</b>")
        h1.get_style_context().add_class("ubuntu-pref-heading")
        h1_row.pack_start(h1, True, True, 0)
        if on_evaluate_session is not None:
            self.evaluate_session_btn = Gtk.Button(label="Evaluate Session")
            self.evaluate_session_btn.set_can_focus(False)
            self.evaluate_session_btn.get_style_context().add_class("burp-mini-btn")
            self.evaluate_session_btn.set_tooltip_text(
                "Run deterministic 0-token diagnostic synthesis over this session's SHA-384 ledger"
            )
            self.evaluate_session_btn.connect("clicked", lambda *_: on_evaluate_session())
            h1_row.pack_end(self.evaluate_session_btn, False, False, 0)
        c1.pack_start(h1_row, False, False, 0)

        self._meta_grid = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self._meta_grid.set_homogeneous(True)
        self._meta_labels: dict[str, Gtk.Label] = {}
        for k, label in (
            ("session", "SESSION"),
            ("events", "EVENTS"),
            ("chain", "SHA-384"),
            ("flips", "DISCORDANT"),
            ("last", "LATEST"),
        ):
            tile = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
            tile.get_style_context().add_class("gem-kpi-tile")
            kl = Gtk.Label(label=label, xalign=0)
            kl.set_ellipsize(Pango.EllipsizeMode.END)
            kl.set_max_width_chars(10)
            kl.get_style_context().add_class("gem-kpi-label")
            vl = Gtk.Label(label="-", xalign=0)
            vl.set_selectable(False)
            vl.set_can_focus(False)
            vl.set_ellipsize(Pango.EllipsizeMode.END)
            vl.set_max_width_chars(10)
            vl.get_style_context().add_class("gem-kpi-value")
            tile.pack_start(kl, False, False, 0)
            tile.pack_start(vl, False, False, 0)
            self._meta_grid.pack_start(tile, True, True, 0)
            self._meta_labels[k] = vl
        c1.pack_start(self._meta_grid, False, False, 0)
        outer.pack_start(c1, False, False, 0)

        # Card 2: Live Model Scoreboard (with Baobab Blue pills)
        c2 = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        c2.get_style_context().add_class("ubuntu-guide-card-blue")
        h2 = Gtk.Label(xalign=0)
        h2.set_markup("<b>Model Evaluation Summary</b>")
        h2.get_style_context().add_class("ubuntu-pref-heading")
        c2.pack_start(h2, False, False, 0)
        # 0:arm, 1:n, 2:score, 3:abst, 4:mean_a, 5:mean_phi4, 6:pill_pct
        self.arm_store = Gtk.ListStore(str, int, str, int, str, str, float)
        self.arm_tree = Gtk.TreeView(model=self.arm_store)
        self.arm_tree.get_style_context().add_class("baobab-tree")
        self.arm_tree.set_grid_lines(Gtk.TreeViewGridLines.NONE)
        arm_specs: list[tuple[Gtk.TreeViewColumn, int, str]] = []

        c_arm = Gtk.TreeViewColumn("Model")
        c_arm.set_sizing(Gtk.TreeViewColumnSizing.FIXED)
        c_arm.set_fixed_width(134)
        c_arm.set_expand(True)
        c_arm.set_resizable(True)
        r_pill = BaobabPillRenderer(default_accent="blue", pill_width=52, pill_height=18)
        r_name = Gtk.CellRendererText()
        r_name.set_property("ellipsize", Pango.EllipsizeMode.END)
        r_name.set_property("ypad", 6)
        c_arm.pack_start(r_pill, False)
        c_arm.pack_start(r_name, True)
        c_arm.add_attribute(r_pill, "percent", 6)
        c_arm.add_attribute(r_name, "text", 0)
        self.arm_tree.append_column(c_arm)
        arm_specs.append((c_arm, 0, "text"))

        for idx, (name, width, kind) in (
            (1, ("N", 52, "int")),
            (2, ("Accuracy", 104, "score")),
            (3, ("Abstain", 78, "int")),
            (4, ("A\u03c4", 64, "float")),
            (5, ("\u03a64", 72, "float")),
        ):
            rend = Gtk.CellRendererText()
            rend.set_property("ellipsize", Pango.EllipsizeMode.END)
            rend.set_property("ypad", 7)
            rend.set_property("xpad", 8)
            rend.set_property("xalign", 1.0)
            col = Gtk.TreeViewColumn(name, rend, text=idx)
            col.set_alignment(1.0)
            col.set_sizing(Gtk.TreeViewColumnSizing.FIXED)
            col.set_fixed_width(width)
            col.set_resizable(True)
            self.arm_tree.append_column(col)
            arm_specs.append((col, idx, kind))
        self.arm_sorter = BurpColumnSorter(self.arm_tree, arm_specs, base_model_provider=lambda: self.arm_store)
        asc = Gtk.ScrolledWindow()
        asc.set_min_content_height(145)
        asc.add(self.arm_tree)
        c2.pack_start(asc, True, True, 0)
        outer.pack_start(c2, False, False, 0)

        # Card 3: Past Sessions Archive (Baobab folder list, zero clipped file paths)
        c3 = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        c3.get_style_context().add_class("ubuntu-guide-card-blue")
        h3_row = Gtk.Box(spacing=6)
        h3_lhs = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1)
        h3 = Gtk.Label(xalign=0)
        h3.set_markup("<b>Session Archive</b>")
        h3.get_style_context().add_class("ubuntu-pref-heading")
        h3_sub = Gtk.Label(
            label="Double-click any session to attach live (follows incoming writes), or Replay for a snapshot.",
            xalign=0,
        )
        h3_sub.get_style_context().add_class("ubuntu-pref-sub")
        h3_sub.set_ellipsize(Pango.EllipsizeMode.END)
        h3_lhs.pack_start(h3, False, False, 0)
        h3_lhs.pack_start(h3_sub, False, False, 0)
        h3_row.pack_start(h3_lhs, True, True, 0)

        b_ref = Gtk.Button(label="Refresh")
        b_new = Gtk.Button(label="+ New")
        b_rep = Gtk.Button(label="Replay")
        b_att = Gtk.Button(label="Attach Live")
        b_att.set_tooltip_text("Switch GEM Workbench live to the selected session and follow new events")
        if on_refresh_sessions is not None:
            b_ref.connect("clicked", lambda *_: on_refresh_sessions())
        if on_new_session is not None:
            b_new.connect("clicked", lambda *_: on_new_session())
        if on_replay_selected is not None:
            b_rep.connect("clicked", lambda *_: on_replay_selected())
        if on_attach_selected is not None:
            b_att.connect("clicked", lambda *_: on_attach_selected())
        for btn in (b_ref, b_new, b_rep, b_att):
            btn.set_valign(Gtk.Align.CENTER)
        for _w, _aname, _adesc in (
            (getattr(self, "evaluate_session_btn", None), "gem-dashboard:evaluate", "Run 0-token session evaluation"),
            (self.arm_tree, "gem-dashboard:arm-table", "Live per-model evaluation summary table"),
            (b_ref, "gem-dashboard:refresh", "Refresh session archive list"),
            (b_new, "gem-dashboard:new-session", "Start a new SHA-384 session"),
            (b_rep, "gem-dashboard:replay", "Replay selected historical session snapshot"),
            (b_att, "gem-dashboard:attach", "Attach live to selected session"),
        ):
            if _w is not None:
                try:
                    _acc = _w.get_accessible()
                    if _acc is not None:
                        _acc.set_name(_aname)
                        _acc.set_description(_adesc)
                except Exception:
                    pass
        if on_attach_selected is not None:
            h3_row.pack_end(b_att, False, False, 0)
        h3_row.pack_end(b_rep, False, False, 0)
        if on_new_session is not None:
            h3_row.pack_end(b_new, False, False, 0)
        h3_row.pack_end(b_ref, False, False, 0)
        c3.pack_start(h3_row, False, False, 0)

        # 0:session_id, 1:full_path (kept at index 1 for replay_selected!), 2:events(int),
        # 3:size_str, 4:items_str, 5:age_str, 6:share_pct
        self.sess_store = Gtk.ListStore(str, str, int, str, str, str, float)
        self.sess_tree = Gtk.TreeView(model=self.sess_store)
        self.sess_tree.get_style_context().add_class("baobab-tree")
        self.sess_tree.set_grid_lines(Gtk.TreeViewGridLines.NONE)
        row_cb = on_attach_selected or on_replay_selected
        if row_cb is not None:
            self.sess_tree.connect("row-activated", lambda *_a, _cb=row_cb: _cb())

        sc_name = Gtk.TreeViewColumn("Session")
        sc_name.set_sizing(Gtk.TreeViewColumnSizing.FIXED)
        sc_name.set_fixed_width(140)
        sc_name.set_expand(True)
        sc_name.set_resizable(True)
        r_sp = BaobabPillRenderer(default_accent="blue", pill_width=52, pill_height=18)
        r_sn = Gtk.CellRendererText()
        r_sn.set_property("ellipsize", Pango.EllipsizeMode.END)
        r_sn.set_property("ypad", 6)
        sc_name.pack_start(r_sp, False)
        sc_name.pack_start(r_sn, True)
        sc_name.add_attribute(r_sp, "percent", 6)
        sc_name.add_attribute(r_sn, "text", 0)
        self.sess_tree.append_column(sc_name)

        for col_idx, col_title, width in (
            (3, "Size", 92),
            (4, "Events", 118),
            (5, "Modified", 110),
        ):
            rt = Gtk.CellRendererText()
            rt.set_property("ypad", 7)
            rt.set_property("xpad", 8)
            rt.set_property("xalign", 1.0)
            rt.set_property("ellipsize", Pango.EllipsizeMode.END)
            col = Gtk.TreeViewColumn(col_title, rt, text=col_idx)
            col.set_alignment(1.0)
            col.set_sizing(Gtk.TreeViewColumnSizing.FIXED)
            col.set_fixed_width(width)
            col.set_resizable(True)
            self.sess_tree.append_column(col)

        ssc = Gtk.ScrolledWindow()
        ssc.set_min_content_height(190)
        ssc.add(self.sess_tree)
        try:
            _acc_s = self.sess_tree.get_accessible()
            if _acc_s is not None:
                _acc_s.set_name("gem-dashboard:session-archive")
                _acc_s.set_description("Archived SHA-384 inference sessions")
        except Exception:
            pass
        c3.pack_start(ssc, True, True, 0)
        outer.pack_start(c3, True, True, 0)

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
        self._meta_labels["events"].set_text(f"{total_events:,} items")
        self._meta_labels["chain"].set_text("VERIFIED OK" if chain_ok else "BROKEN")
        self._meta_labels["flips"].set_text(f"{flip_count} discordant items")
        self._meta_labels["last"].set_text(last_item or "-")

        self.arm_store.clear()
        for s in arms:
            if s["graded"] > 0 and s["metric_kind"] == "self_yes":
                score = f"YES {s['correct']}/{s['graded']} ({s['self_yes_pct']:.0f}%)"
                pct = float(s["self_yes_pct"])
            elif s["graded"] > 0:
                score = f"{s['correct']}/{s['graded']} ({s['accuracy_pct']:.0f}%)"
                pct = float(s["accuracy_pct"])
            else:
                score = "-"
                p4 = s.get("mean_phi4")
                pct = float(p4) * 100.0 if isinstance(p4, (int, float)) else -1.0
            a_s = f"{s['mean_a_tau']:.2f}" if s.get("mean_a_tau") is not None else "-"
            p_s = f"{s['mean_phi4']:.3f}" if s.get("mean_phi4") is not None else "-"
            self.arm_store.append([
                _short(s["arm"], 36),
                int(s["n"]),
                score,
                int(s["abstained"]),
                a_s,
                p_s,
                pct,
            ])
