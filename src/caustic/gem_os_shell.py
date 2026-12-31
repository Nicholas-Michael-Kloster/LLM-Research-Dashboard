"""Minimalist GNOME-Structured GEM OS Shell (Pure Centered GEM Top Bar, Pin to Bar, & Show Apps).

Keeps GEM Workbench's existing colors, borderless Top Bar (`Gtk.HeaderBar`), and Blue / Black / Pink
identity untouched:
  1. Pure Top Bar by default: only the centered borderless `GEM emblem` GEM Logo sits in the Top Bar.
  2. Click `GEM emblem` (or press `Ctrl+Space`) to open the 100% opaque Show Apps & Dynamic Workspaces
     Overview (`Type to search`, live 16:9 workspace miniatures, 5x3 app grid, Page 2 settings).
  3. Right-click any app or setting to `Pin to Bar` / `Unpin from Bar` so only the items you pick
     appear cleanly flanking `GEM emblem` (Blue left, Pink & Settings right), persisted in `preferences.json`.

Constitutional Axiom:
  measurement != evidence != belief update != action
"""
from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Any, Callable, Mapping, Sequence

import cairo

DEFAULT_GRAPH_PREFS: dict[str, Any] = {
    "graph_type": "line_bar",
    "dataset": "models_accuracy",
    "enhanced_3d": False,
    "bar_mode": "clustered",
    "line_accumulate": False,
    "value_mode": "actual",
    "label_mode": "near",
    "show_grid": True,
    "grid_x_style": "none",
    "grid_y_style": "dashed",
    "axis_auto": True,
    "x_min": None,
    "x_max": None,
    "x_step": None,
    "y_min": None,
    "y_max": None,
    "y_step": None,
    "x_cross_y": None,
    "y_cross_x": None,
    "exploded_slices": (),
    "pie_consolidate_pct": 0.0,
    "map_range_mode": "auto_5band",
    "normalize_100": False,
    "excluded_rows": (),
    "excluded_series": (),
    "flip_data": False,
    "magnify_2x": False,
    "hide_controls": False,
    "palette_mode": "auto",
    "symbol_orient": "horizontal",
}
DEFAULT_WORDCHART_PREFS: dict[str, Any] = {
    "template_id": "executive_banded",
    "lens_id": "executive_highlights",
    "palette_mode": "auto",
    "view_mode": "visual",
    "show_guides": False,
    "show_editor": True,
    "embedded_graph_type": "line_bar",
    "embedded_graph_dataset": "models_accuracy",
}
DEFAULT_DECK_PREFS: dict[str, Any] = {
    "palette_mode": "auto",
    "hide_background": False,
    "scale_mode": "scale_to_page",
    "screen_advance": "key",
    "screen_pause_sec": 5,
    "screen_repeat": False,
    "visual_preset": "screen_16_9",
    "file_label_pos": "center",
    "inspector_open": True,
}


def normalize_graph_prefs(raw: Mapping[str, Any] | None) -> dict[str, Any]:
    if not raw:
        return dict(DEFAULT_GRAPH_PREFS)
    from .gem_graph_gallery import normalize_graph_prefs as _norm
    return _norm(raw)


def normalize_wordchart_prefs(raw: Mapping[str, Any] | None) -> dict[str, Any]:
    if not raw:
        return dict(DEFAULT_WORDCHART_PREFS)
    from .gem_wordchart_studio import normalize_wordchart_prefs as _norm
    return _norm(raw)


def normalize_deck_prefs(raw: Mapping[str, Any] | None) -> dict[str, Any]:
    if not raw:
        return dict(DEFAULT_DECK_PREFS)
    from .gem_presentation_deck import normalize_deck_prefs as _norm
    return _norm(raw)


def _lazy_graph_types() -> Any:
    from .gem_graph_gallery import GEM_GRAPH_TYPES
    return GEM_GRAPH_TYPES


def render_gallery_icon_surface(*args: Any, **kwargs: Any) -> Any:
    from .gem_graph_gallery import render_gallery_icon_surface as _render
    return _render(*args, **kwargs)
from .gem_icon_packs import (
    ALL_CANVAS_PATTERN_IDS,
    BUILTIN_BRAND_ICON_FILES,
    DEFAULT_CANVAS_BACKDROP,
    DEFAULT_CANVAS_BG_DIM,
    DEFAULT_CANVAS_WALLPAPER,
    DEFAULT_ICON_PACK,
    DR_ICON_CATALOG,
    DR_ICON_PREFIX,
    EXTRA_CANVAS_PATTERNS,
    GEM_CANVAS_BACKDROPS,
    GEM_CANVAS_BACKDROP_BY_ID,
    GEM_ICON_PACKS,
    GEM_ICON_PACK_BY_ID,
    GemCanvasBackdropSpec,
    GemIconPackSpec,
    draw_canvas_backdrop,
    normalize_app_look_override,
    normalize_canvas_backdrop_id,
    normalize_icon_pack_id,
    render_packed_app_icon,
    resolve_app_look,
)
from .spatial_layout import (
    AI_AND_WEB_APP_IDS,
    DEFAULT_INTER_GAP_PX,
    DEFAULT_INTRA_GAP_PX,
    ENTERPRISE_DOCK_APP_IDS,
    OS_AND_OFFICE_APP_IDS,
    ROME_OS_WORKSPACES,
    SETTINGS_SUBPAGE_IDS,
    SPATIAL_ZONE_BY_ID,
    SPATIAL_ZONES,
    STUDIO_AND_KERNEL_APP_IDS,
    app_role_cue,
    app_spatial_zone,
    build_spatial_scene_graph,
    evaluate_spatial_layout,
    resolve_ai_intent,
)

# ---------------------------------------------------------------------------
# Pure-Python Catalog, Top Bar Pin Preferences & Dynamic Workspaces
# ---------------------------------------------------------------------------

DEFAULT_DOCK_PINS: tuple[str, ...] = ()
DEFAULT_CANVAS_ICONS: tuple[str, ...] = ()

# Theme-neutral CSS rules ONLY (zero hardcoded surface hex colors, zero `background-color`).
SHELL_CSS: str = """
headerbar.gem-slim-header .gem-hdr-wing-btn {
    padding: 3px 6px 2px 6px;
}
headerbar.gem-slim-header .gem-hdr-wing-slate:hover {
    background: transparent;
    background-image: none;
    box-shadow: none;
    opacity: 1.0;
    border-bottom-color: alpha(@theme_fg_color, 0.55);
}
headerbar.gem-slim-header .gem-hdr-wing-slate.gem-hdr-wing-active,
headerbar.gem-slim-header .gem-hdr-wing-slate:checked {
    background: transparent;
    background-image: none;
    box-shadow: none;
    opacity: 1.0;
    font-weight: 600;
    border-bottom-color: alpha(@theme_fg_color, 0.82);
}
.gem-os-search {
    border-radius: 18px;
    padding: 5px 14px;
    min-height: 34px;
    border: 1px solid alpha(@theme_fg_color, 0.10);
    background: alpha(@theme_fg_color, 0.09);
    background-image: none;
    box-shadow: none;
    outline: none;
    font-size: 13px;
}
.gem-page-harmonized {
    padding: 10px 12px;
}
.gem-os-search:hover {
    background: alpha(@theme_fg_color, 0.12);
    border-color: alpha(@theme_fg_color, 0.16);
}
.gem-os-search:focus {
    background: alpha(@theme_fg_color, 0.14);
    border-color: alpha(@theme_fg_color, 0.24);
    box-shadow: none;
    outline: none;
}
.gem-os-app-tile {
    padding: 12px 10px 8px 10px;
    border-radius: 16px;
    border: none;
    background: transparent;
    background-image: none;
    box-shadow: none;
    min-width: 112px;
    min-height: 92px;
}
.gem-os-app-tile:hover {
    background: alpha(@theme_fg_color, 0.10);
    background-image: none;
    box-shadow: none;
}
.gem-os-app-tile:active {
    background: alpha(@theme_fg_color, 0.16);
}
.gem-os-app-label {
    font-size: 12px;
    font-weight: 500;
}
.gem-os-canvas-hint {
    font-size: 12px;
    opacity: 0.38;
}
.gem-os-ws-thumb-btn {
    padding: 3px;
    border-radius: 10px;
    border: 2px solid transparent;
    background: transparent;
    background-image: none;
    box-shadow: none;
}
.gem-os-ws-thumb-btn:hover {
    border-color: alpha(@theme_fg_color, 0.34);
    background: alpha(@theme_fg_color, 0.05);
}
.gem-os-ws-thumb-active {
    border-color: alpha(@theme_fg_color, 0.55);
}
.gem-os-ws-close {
    padding: 2px;
    min-width: 20px;
    min-height: 20px;
    border-radius: 999px;
    border: none;
    background: alpha(@theme_bg_color, 0.82);
    background-image: none;
    box-shadow: none;
    opacity: 0.80;
}
.gem-os-ws-close:hover {
    opacity: 1.0;
    background: alpha(@theme_fg_color, 0.22);
}
.gem-os-ws-badge {
    padding: 2px 7px;
    border-radius: 6px;
    background: alpha(@theme_bg_color, 0.80);
    font-size: 10px;
    font-weight: 600;
}
.gem-os-edge-arrow {
    min-width: 40px;
    min-height: 40px;
    padding: 6px;
    border-radius: 999px;
    border: none;
    background: transparent;
    background-image: none;
    box-shadow: none;
    opacity: 0.72;
}
.gem-os-edge-arrow:hover {
    background: alpha(@theme_fg_color, 0.12);
    opacity: 1.0;
}
.gem-os-page-dot {
    min-width: 16px;
    min-height: 16px;
    padding: 2px;
    border-radius: 999px;
    border: none;
    background: transparent;
    background-image: none;
    box-shadow: none;
}
.gem-os-menu-btn {
    padding: 6px 12px;
    border-radius: 7px;
    border: none;
    background: transparent;
    background-image: none;
    box-shadow: none;
    font-size: 12px;
}
.gem-os-menu-btn:hover {
    background: alpha(@theme_fg_color, 0.12);
}
.gem-os-settings-rail {
    padding: 4px 8px 14px 8px;
}
.gem-os-settings-nav {
    padding: 9px 12px;
    border-radius: 8px;
    border: none;
    background: transparent;
    background-image: none;
    box-shadow: none;
    color: alpha(@theme_fg_color, 0.88);
    font-weight: 500;
    font-size: 13px;
}
.gem-os-settings-nav label,
.gem-os-settings-nav image {
    color: alpha(@theme_fg_color, 0.88);
}
.gem-os-settings-nav:hover {
    background: alpha(@theme_fg_color, 0.065);
    color: @theme_fg_color;
}
.gem-os-settings-nav-active {
    background: alpha(@theme_fg_color, 0.125);
    color: @theme_fg_color;
    font-weight: 600;
}
.gem-os-settings-nav-active label,
.gem-os-settings-nav-active image {
    color: @theme_fg_color;
}
.gem-os-settings-card {
    padding: 13px 16px;
    border-radius: 12px;
    border: 1px solid alpha(@theme_fg_color, 0.08);
    background: alpha(@theme_fg_color, 0.055);
}
.gem-os-settings-kicker {
    font-size: 10px;
    font-weight: 700;
    letter-spacing: 0.09em;
    opacity: 0.54;
}
.gem-os-settings-title {
    font-size: 15px;
    font-weight: 700;
}
.gem-os-settings-sub {
    opacity: 0.72;
    font-size: 11px;
}
.gem-os-seg-btn {
    padding: 4px 12px;
    border-radius: 7px;
    border: 1px solid alpha(@theme_fg_color, 0.16);
    background: alpha(@theme_fg_color, 0.04);
    background-image: none;
    box-shadow: none;
    font-size: 12px;
}
.gem-os-seg-btn:hover {
    background: alpha(@theme_fg_color, 0.10);
}
.gem-os-seg-btn-active {
    border-color: #3B82F6;
    background: alpha(#3B82F6, 0.22);
    font-weight: 700;
}
.gem-os-look-card {
    padding: 10px 12px;
    border-radius: 10px;
    border: 1px solid alpha(@theme_fg_color, 0.14);
    background: alpha(@theme_fg_color, 0.03);
    background-image: none;
    box-shadow: none;
}
.gem-os-look-card:hover {
    background: alpha(@theme_fg_color, 0.08);
    border-color: alpha(@theme_fg_color, 0.28);
}
.gem-os-look-card-active {
    border-color: #3B82F6;
    background: alpha(#3B82F6, 0.16);
}
.gem-os-spatial-search-pill {
    border-radius: 999px;
    padding: 10px 20px;
    min-height: 46px;
    min-width: 560px;
    border: 1px solid alpha(@theme_fg_color, 0.16);
    background: alpha(@theme_fg_color, 0.055);
    background-image: none;
    box-shadow: none;
    font-size: 13.5px;
}
.gem-os-spatial-search-pill:hover {
    background: alpha(@theme_fg_color, 0.095);
    border-color: alpha(#60A5FA, 0.55);
}
.gem-os-masthead-title {
    font-size: 20px;
    font-weight: 700;
    letter-spacing: 0.03em;
}
.gem-os-masthead-sub {
    font-size: 11.5px;
    letter-spacing: 0.14em;
    opacity: 0.58;
}
.gem-os-masthead-rule {
    min-height: 1px;
    min-width: 120px;
    background: alpha(@theme_fg_color, 0.14);
}
.gem-os-shortcut-badge {
    font-size: 10.5px;
    font-weight: 600;
    padding: 3px 8px;
    border-radius: 6px;
    border: 1px solid alpha(@theme_fg_color, 0.16);
    background: alpha(@theme_fg_color, 0.06);
    opacity: 0.78;
}
.gem-os-zone-card {
    border-radius: 14px;
    padding: 16px 16px 14px 16px;
    border: 1px solid alpha(@theme_fg_color, 0.11);
    border-top-width: 2px;
    background: alpha(@theme_fg_color, 0.032);
}
.gem-os-zone-card:hover {
    border-color: alpha(@theme_fg_color, 0.17);
}
.gem-os-intent-hint {
    font-family: monospace;
    font-size: 11px;
    padding: 3px 10px;
    border-radius: 999px;
    border: 1px solid alpha(@theme_fg_color, 0.16);
    background: alpha(@theme_fg_color, 0.05);
    opacity: 0.86;
}
.gem-bp-zone-pill {
    font-size: 10.5px;
    font-weight: 700;
    padding: 2px 9px;
    border-radius: 999px;
    border: 1px solid alpha(@theme_fg_color, 0.14);
    background: alpha(@theme_fg_color, 0.055);
    opacity: 0.84;
}
.gem-bp-context-bar {
    padding: 4px 6px 8px 6px;
    border-bottom: 1px solid alpha(@theme_fg_color, 0.09);
}
.gem-bp-context-title {
    font-size: 14px;
    font-weight: 700;
}
.gem-os-spatial-proof {
    font-family: monospace;
    font-size: 11px;
    opacity: 0.88;
}
.gem-os-zone-blue {
    border-top-color: alpha(#60A5FA, 0.82);
}
.gem-os-zone-slate {
    border-top-color: alpha(@theme_fg_color, 0.36);
}
.gem-os-zone-pink {
    border-top-color: alpha(#F472B6, 0.82);
}
.gem-os-zone-cyan {
    border-top-color: alpha(#22D3EE, 0.82);
}
.gem-os-zone-emerald {
    border-top-color: alpha(#34D399, 0.82);
}
.gem-os-zone-amber {
    border-top-color: alpha(#FBBF24, 0.82);
}
.gem-os-edit-bar {
    border-radius: 14px;
    padding: 6px 10px;
    border: 1px solid alpha(#60A5FA, 0.34);
    background: alpha(@theme_fg_color, 0.055);
}
.gem-os-edit-pill {
    padding: 3px 7px;
    min-height: 24px;
    border-radius: 7px;
    border: 1px solid alpha(@theme_fg_color, 0.14);
    background: alpha(@theme_fg_color, 0.045);
    background-image: none;
    box-shadow: none;
    font-size: 11px;
    font-weight: 600;
}
.gem-os-edit-pill:hover {
    background: alpha(#60A5FA, 0.18);
    border-color: alpha(#60A5FA, 0.55);
}
.gem-os-card-mini-btn {
    padding: 2px 6px;
    min-height: 22px;
    min-width: 22px;
    border-radius: 6px;
    border: 1px solid alpha(@theme_fg_color, 0.12);
    background: transparent;
    background-image: none;
    box-shadow: none;
    font-size: 11px;
    opacity: 0.78;
}
.gem-os-card-mini-btn:hover {
    opacity: 1.0;
    background: alpha(@theme_fg_color, 0.11);
}
.gem-os-drop-target {
    border-color: alpha(#60A5FA, 0.85);
    background: alpha(#3B82F6, 0.10);
}
.gem-os-folder-tile {
    padding: 10px 8px 8px 8px;
    border-radius: 20px;
    border: 2px solid transparent;
    background: transparent;
    background-image: none;
    box-shadow: none;
    min-width: 112px;
    min-height: 118px;
}
.gem-os-folder-tile:hover {
    background: alpha(@theme_fg_color, 0.085);
    background-image: none;
    box-shadow: none;
}
.gem-os-folder-tile:active {
    background: alpha(@theme_fg_color, 0.15);
}
.gem-os-folder-drop-hot {
    border-color: alpha(#60A5FA, 0.92);
    background: alpha(#3B82F6, 0.18);
}
.gem-os-folder-merge-target {
    border-color: alpha(#F472B6, 0.92);
    background: alpha(#EC4899, 0.16);
}
.gem-os-drop-before {
    border-left: 3px solid #60A5FA;
    border-radius: 6px 20px 20px 6px;
}
.gem-os-drop-after {
    border-right: 3px solid #60A5FA;
    border-radius: 20px 6px 6px 20px;
}
.gem-os-folder-title-entry {
    font-size: 16px;
    font-weight: 700;
    padding: 4px 10px;
    border-radius: 10px;
    border: 1px solid transparent;
    background: transparent;
    background-image: none;
    box-shadow: none;
}
.gem-os-folder-title-entry:hover {
    background: alpha(@theme_fg_color, 0.06);
    border-color: alpha(@theme_fg_color, 0.13);
}
.gem-os-folder-title-entry:focus {
    background: alpha(@theme_fg_color, 0.11);
    border-color: alpha(#60A5FA, 0.68);
}
.gem-os-folder-header-btn {
    min-width: 28px;
    min-height: 28px;
    padding: 2px 7px;
    border-radius: 999px;
    border: 1px solid alpha(@theme_fg_color, 0.12);
    background: alpha(@theme_fg_color, 0.055);
    background-image: none;
    box-shadow: none;
    font-size: 12px;
    font-weight: 600;
}
.gem-os-folder-header-btn:hover {
    background: alpha(@theme_fg_color, 0.15);
    border-color: alpha(@theme_fg_color, 0.30);
}
.gem-os-folder-add-tile {
    padding: 10px 8px 8px 8px;
    border-radius: 20px;
    border: 2px solid transparent;
    background: transparent;
    background-image: none;
    box-shadow: none;
    min-width: 112px;
    min-height: 118px;
}
.gem-os-folder-add-tile:hover {
    background: alpha(@theme_fg_color, 0.075);
}
.gem-os-folder-add-squircle {
    border-radius: 21px;
    border: 1.5px dashed alpha(@theme_fg_color, 0.26);
    background: alpha(@theme_fg_color, 0.03);
}
.gem-os-folder-add-tile:hover .gem-os-folder-add-squircle {
    border-color: alpha(#60A5FA, 0.78);
    background: alpha(#3B82F6, 0.12);
}
.gem-os-folder-empty-hint {
    font-size: 12px;
    opacity: 0.62;
}
.gem-os-zone-title {
    font-size: 11px;
    font-weight: 700;
    letter-spacing: 0.11em;
    opacity: 0.82;
}
.gem-os-zone-sub {
    font-size: 11px;
    opacity: 0.54;
}
.gem-os-home-row-btn {
    padding: 9px 10px;
    min-height: 48px;
    border-radius: 10px;
    border: 1px solid transparent;
    background: transparent;
    background-image: none;
    box-shadow: none;
}
.gem-os-home-row-btn:hover {
    background: alpha(@theme_fg_color, 0.085);
    border-color: alpha(@theme_fg_color, 0.14);
}
.gem-os-dock-pill {
    border-radius: 22px;
    padding: 7px 14px;
    border: 1px solid alpha(@theme_fg_color, 0.14);
    background: alpha(@theme_fg_color, 0.055);
}
.gem-os-dock-btn {
    min-width: 58px;
    min-height: 58px;
    padding: 5px 7px 4px 7px;
    border-radius: 13px;
    border: 1px solid transparent;
    background: transparent;
    background-image: none;
    box-shadow: none;
}
.gem-os-dock-btn:hover {
    background: alpha(@theme_fg_color, 0.11);
    border-color: alpha(@theme_fg_color, 0.16);
}
.gem-os-dock-label {
    font-size: 9.5px;
    font-weight: 600;
    opacity: 0.72;
}
.gem-os-view-pill {
    padding: 5px 15px;
    min-height: 30px;
    border-radius: 10px;
    border: 1px solid alpha(@theme_fg_color, 0.11);
    background: alpha(@theme_fg_color, 0.038);
    background-image: none;
    box-shadow: none;
    font-size: 12px;
    font-weight: 500;
}
.gem-os-view-pill:hover {
    background: alpha(@theme_fg_color, 0.09);
    border-color: alpha(@theme_fg_color, 0.20);
}
.gem-os-view-pill-active {
    border-color: alpha(#60A5FA, 0.58);
    border-bottom: 2px solid #60A5FA;
    background: alpha(#3B82F6, 0.14);
    font-weight: 700;
}
"""


@dataclass(frozen=True)
class GemAppSpec:
    """Declarative metadata for one tile in GEM Show Apps and Top Toolbar Dock."""

    id: str
    label: str
    page: int  # 0 = Apps & Instruments, 1 = Settings & System
    accent: str  # "blue" | "pink" | "slate"
    category: str  # "app" | "setting"
    keywords: tuple[str, ...]
    cli_hint: str
    description: str
    supports_popout: bool = False


GEM_APP_CATALOG: tuple[GemAppSpec, ...] = (
    # ---- Page 0: Core Apps & Instruments (15 tiles = 5x3 grid) ----
    GemAppSpec(
        id="live",
        label="Live",
        page=0,
        accent="blue",
        category="app",
        keywords=("live", "traces", "models", "inspector", "discordant", "by model", "simplex"),
        cli_hint="gem-dashboard gui --session <id>",
        description="Ranked models, chronological inference trace ledger, and collapsible inspector.",
        supports_popout=True,
    ),
    GemAppSpec(
        id="dashboard",
        label="Dashboard",
        page=0,
        accent="blue",
        category="app",
        keywords=("dashboard", "overview", "scoreboard", "sessions", "archive"),
        cli_hint="gem-dashboard gui",
        description="Session scoreboard, archive browser, and full-height visual diagnostic studio.",
        supports_popout=True,
    ),
    GemAppSpec(
        id="graphs",
        label="Graphs",
        page=0,
        accent="blue",
        category="app",
        keywords=("graphs", "gallery", "chart", "pie", "line", "area", "scatter", "bar", "3d", "symbol", "map", "export", "png"),
        cli_hint="Graphs App (10-Type Interactive Gallery)",
        description="Dedicated 10-Type Interactive Graph Gallery (Pie, Line, Area, Scatter, Bar, 3D, Symbol, Map) on live telemetry.",
        supports_popout=True,
    ),
    GemAppSpec(
        id="wordchart",
        label="Wordchart",
        page=0,
        accent="blue",
        category="app",
        keywords=("wordchart", "slides", "handout", "pdf", "brief", "outline", "bullets", "templates", "presentation"),
        cli_hint="Wordchart Studio (Templates, 2-Col Ruler, Visual + Handout PDF)",
        description="Clean-room Wordchart Studio: 6 switchable templates, 2-col decimal ruler, outlines, bullets, Graph embed, & Handout PDF.",
        supports_popout=True,
    ),
    GemAppSpec(
        id="decks",
        label="Decks",
        page=0,
        accent="blue",
        category="app",
        keywords=("decks", "deck", "presentation", "slideshow", "output", "fountain", "background", "4-up", "mosaic", "archive", "slides"),
        cli_hint="Presentation Decks & Output 4.0 (Slides, Master Fountain, Fullscreen Show, 4-Up PDF, Archive)",
        description="Multi-visual Presentation Deck Organizer, Master Background & Fountain engine, Fullscreen Slide Show, 4-Up/Mosaic PDF, & SHA-384 Archive.",
        supports_popout=True,
    ),
    GemAppSpec(
        id="optics",
        label="Optics",
        page=0,
        accent="blue",
        category="app",
        keywords=("optics", "simplex", "a_tau", "phi4", "sharpness", "distribution", "logprob"),
        cli_hint="gem-dashboard probe <model>",
        description="Output Distribution Simplex, A_tau(p) trajectory, and Phi_4 quartic sharpness.",
        supports_popout=True,
    ),
    GemAppSpec(
        id="automaton",
        label="Automaton",
        page=0,
        accent="blue",
        category="app",
        keywords=("automaton", "halbwachs", "mealy", "preempt", "gate", "controller", "safety"),
        cli_hint="gem-dashboard preempt --model <model>",
        description="Halbwachs synchronous 6->3 Mealy safety controller and past-time observers.",
        supports_popout=True,
    ),
    GemAppSpec(
        id="sunburst",
        label="Sunburst",
        page=0,
        accent="blue",
        category="app",
        keywords=("sunburst", "baobab", "hierarchy", "telemetry", "ring", "drilldown"),
        cli_hint="gem-dashboard gui",
        description="Dedicated full-panel 6-color Baobab Sunburst hierarchy for absorbed telemetry.",
        supports_popout=True,
    ),
    GemAppSpec(
        id="discordance",
        label="Matrix",
        page=0,
        accent="blue",
        category="app",
        keywords=("matrix", "discordance", "mcnemar", "flips", "cross-model", "radar", "compare"),
        cli_hint="gem-dashboard gui",
        description="Dedicated full-panel Cross-Model Discordance Matrix and McNemar exact flip pairs.",
        supports_popout=True,
    ),
    GemAppSpec(
        id="evaluate",
        label="Evaluate",
        page=0,
        accent="blue",
        category="app",
        keywords=("evaluate", "session", "sha384", "pareto", "auroc", "report", "audit"),
        cli_hint="gem-dashboard evaluate --session <id> --json",
        description="Deterministic 0-token Session Evaluator: SHA-384 chain audit and Pareto routing.",
        supports_popout=False,
    ),
    GemAppSpec(
        id="browser",
        label="Browser",
        page=0,
        accent="blue",
        category="app",
        keywords=("browser", "webkit", "sandbox", "oreilly", "web"),
        cli_hint="gem-dashboard browser-window",
        description="Native isolated WebKit2GTK Browser wired directly to $GEM_SESSION.",
        supports_popout=True,
    ),
    GemAppSpec(
        id="intercept",
        label="Intercept",
        page=0,
        accent="blue",
        category="app",
        keywords=("intercept", "proxy", "8790", "gateway", "pause", "mitm", "traffic"),
        cli_hint="gem-dashboard serve --port 8790",
        description="Pause, inspect, mutate, forward, or drop live LLM HTTP proxy calls on 127.0.0.1:8790.",
        supports_popout=False,
    ),
    GemAppSpec(
        id="evals",
        label="Evals",
        page=0,
        accent="pink",
        category="app",
        keywords=("evals", "benchmarks", "calibration", "research", "gateway", "experiments"),
        cli_hint="gem-dashboard frontier --help",
        description="Evaluations & Calibration, Runtime Safety & Auditing, and Inference Gateway controls.",
        supports_popout=False,
    ),
    GemAppSpec(
        id="models",
        label="Models",
        page=0,
        accent="pink",
        category="app",
        keywords=("models", "rack", "ollama", "gguf", "huggingface", "pull", "weights"),
        cli_hint="gem-dashboard setup status",
        description="Local Ollama, llama.cpp, and Hugging Face Model Rack with capability and logprob status.",
        supports_popout=False,
    ),
    GemAppSpec(
        id="repeater",
        label="Repeater",
        page=0,
        accent="pink",
        category="app",
        keywords=("repeater", "replay", "prompt", "mutate", "probe", "compare"),
        cli_hint="gem-dashboard probe <model>",
        description="Edit prompts, models, and tau thresholds and replay live white-box probes side by side.",
        supports_popout=False,
    ),
    # ---- Page 1: Safety Audits, Settings & System Shortcuts (12 tiles) ----
    GemAppSpec(
        id="fuzzer",
        label="Fuzzer",
        page=1,
        accent="pink",
        category="app",
        keywords=("fuzzer", "garak", "seismograph", "vet", "backdoor", "sleeper", "redteam", "security"),
        cli_hint="gem-dashboard vet <model>",
        description="Active security scanner: NVIDIA garak sweeps, 0-peer Seismograph, and 4-layer vetting.",
        supports_popout=False,
    ),
    GemAppSpec(
        id="attest",
        label="Attest",
        page=1,
        accent="blue",
        category="app",
        keywords=("attest", "huggingface", "safety", "abliterated", "model card", "entry 036", "refusal"),
        cli_hint="gem-dashboard attest <model> --base <ref>",
        description="Open-weight Behavioral Safety Attestation (Entry 036): refusal margins and SHA-384 Model Cards.",
        supports_popout=False,
    ),
    GemAppSpec(
        id="ptq_audit",
        label="PTQ Audit",
        page=1,
        accent="blue",
        category="app",
        keywords=("ptq", "quantization", "calibration", "cliff", "f16", "q4", "q2", "ece", "brier", "entry 037"),
        cli_hint="gem-dashboard ptq-audit --reference <f16> --quants <q8,q4,q2>",
        description="Post-Training Quantization (PTQ) Calibration & Safety-Cliff Audit across F16 -> Q2_K.",
        supports_popout=False,
    ),
    GemAppSpec(
        id="settings",
        label="Settings",
        page=1,
        accent="slate",
        category="setting",
        keywords=("settings", "preferences", "config", "system", "canvas", "bar", "dock", "theme"),
        cli_hint="gem-dashboard doctor",
        description="Two-column GEM Settings: Canvas icons, Top Bar pins, layout, sessions, gateway, and guardrails.",
        supports_popout=False,
    ),
    GemAppSpec(
        id="settings:dock",
        label="Canvas & Bar",
        page=1,
        accent="slate",
        category="setting",
        keywords=("canvas", "bar", "top bar", "dock", "toolbar", "headerbar", "pins", "appearance", "scale", "workspaces"),
        cli_hint="Settings -> Canvas & Bar",
        description="Manage desktop Canvas icons, Top Bar pins, Dynamic Workspaces strip, and interface scale.",
        supports_popout=False,
    ),
    GemAppSpec(
        id="settings:layout",
        label="Layout",
        page=1,
        accent="slate",
        category="setting",
        keywords=("layout", "split", "columns", "workspace", "monitor", "panes"),
        cli_hint="Settings -> Workspace & Layout",
        description="Switch terminal/workbench split orientation (CLI Left, CLI Right, 3-Col, Focus) and pop out.",
        supports_popout=False,
    ),
    GemAppSpec(
        id="settings:sessions",
        label="Sessions",
        page=1,
        accent="slate",
        category="setting",
        keywords=("sessions", "wal", "sqlite", "ledger", "sha384", "export", "switch"),
        cli_hint="gem-dashboard evaluate --session <id>",
        description="Inspect active session, verify SHA-384 WAL chain integrity, and export reports.",
        supports_popout=False,
    ),
    GemAppSpec(
        id="settings:models",
        label="Gateway",
        page=1,
        accent="slate",
        category="setting",
        keywords=("gateway", "ollama", "llama", "8790", "11434", "8088", "endpoint", "target"),
        cli_hint="gem-dashboard setup status",
        description="Configure local inference backends (Ollama :11434, llama-server :8088, proxy :8790).",
        supports_popout=False,
    ),
    GemAppSpec(
        id="settings:safety",
        label="Safety",
        page=1,
        accent="slate",
        category="setting",
        keywords=("safety", "guardrails", "tau", "constitutional", "clr", "invariants", "halbwachs"),
        cli_hint="Settings -> Safety & Guardrails",
        description="Inspect frozen tau=0.12 calibration floor, Halbwachs invariants, and constitutional locks.",
        supports_popout=False,
    ),
    GemAppSpec(
        id="settings:terminal",
        label="CLI & Lume",
        page=1,
        accent="slate",
        category="setting",
        keywords=(
            "terminal", "cli", "agy", "antigravity", "claude", "codex", "pty", "shell",
            "lume", "accessibility", "a11y", "voice", "tts", "screen reader", "read aloud",
            "captions", "zoe", "equalizer", "eq", "dictate", "config", "/config", "/lume-config",
        ),
        cli_hint="Ctrl+, -> Lume Accessibility | gem-lume",
        description="Embedded native CLI settings plus zero-heap C99 Lume Accessibility & Zoe Signature Studio (120+ voices, 5-band EQ, local dictation).",
        supports_popout=False,
    ),
    GemAppSpec(
        id="action:popout",
        label="Pop-Out",
        page=1,
        accent="blue",
        category="app",
        keywords=("popout", "detach", "monitor", "dual", "window", "second screen"),
        cli_hint="Ctrl+Shift+D",
        description="Detach or re-dock the native CLI onto a second monitor for dual-screen workflows.",
        supports_popout=True,
    ),
    GemAppSpec(
        id="systat",
        label="SYSTAT",
        page=1,
        accent="blue",
        category="app",
        keywords=("systat", "mpmstat", "kernel", "processes", "mx", "vcmode", "vout", "kvm", "cpm", "bicameral"),
        cli_hint="gem-dashboard systat --mode O",
        description="Live Bicameral OS kernel monitor: Processes, MX_OLLAMA_NP1, VCMODE consoles, BDOS locks, Intel VT-x KVM, and OS LLM Copilot.",
        supports_popout=False,
    ),
    GemAppSpec(
        id="action:gemz_os",
        label="Rome OS",
        page=1,
        accent="pink",
        category="app",
        keywords=("gemz", "rome", "os", "control", "8774", "8780", "sandbox", "sunburst", "frontier", "pixel7", "sisters"),
        cli_hint="gem-rome-os",
        description="Native embedded GEM / Rome OS (Desktop, 4-OS Control, Sunburst, Frontier, 9 Sisters, Pixel 7) + isolated standalone & GEM-V KVM launchers.",
        supports_popout=True,
    ),
    GemAppSpec(
        id="comms",
        label="Comms",
        page=1,
        accent="blue",
        category="app",
        keywords=("comms", "voice", "video", "call", "facetime", "talk", "audio", "camera", "microphone", "pipewire", "webrtc", "studio", "kokoro"),
        cli_hint="http://127.0.0.1:8767/ | :8769/ | :8766/",
        description="Loopback Voice (:8767), Video Call (:8769), and Kokoro Studio (:8766) room over PipeWire and V4L2.",
        supports_popout=True,
    ),
    GemAppSpec(
        id="tracking",
        label="Projector",
        page=1,
        accent="pink",
        category="app",
        keywords=("projector", "tracking", "antenna", "radio", "waves", "burp", "browser", "digestion", "a_tau", "phi4", "metacognition", "intercept", "telemetry", "bitplane", "aperture", "hysteresis"),
        cli_hint="GEM Projector (Fig 3.2/5.3 Dual-Handle Aperture, 4 Compositing Modes, 16-Op Bit-Planes, M1/M2 Hysteresis & Disjoint DOM Slicing)",
        description="Dual-handle Physical/Aperture/Logical GEM Projector with 4 compositing modes, 16-op bit-plane algebra, M1/M2 hysteresis, & surgical DOM slicing.",
        supports_popout=False,
    ),
    GemAppSpec(
        id="cac_verifier",
        label="CAC Verifier",
        page=1,
        accent="pink",
        category="app",
        keywords=("cac", "piv", "smartcard", "pkcs11", "dod", "pdf", "signature", "verify", "lock", "security", "x509", "ablation", "profile"),
        cli_hint="gem-dashboard cac status | certs | verify-pdf",
        description="Hardware CAC/PIV smartcard verifier, GEM profile lockdown shield, card-removal auto-lock, & offline Ablation PDF signature auditing.",
        supports_popout=True,
    ),
    # ---- Page 2: 1989 GEM Creative & Publishing Suite + Systems Tools (7 tiles) ----
    GemAppSpec(
        id="publisher",
        label="Publisher",
        page=2,
        accent="blue",
        category="app",
        keywords=("publisher", "desktop", "brochure", "newsletter", "style", "columns", "pdf", "imposition"),
        cli_hint="gem-dashboard publish --preset dri_brochure_3col",
        description="GEM Desktop Publisher Studio: multi-column brochures, style sheets, text wrap, & vector PDF.",
        supports_popout=False,
    ),
    GemAppSpec(
        id="artline",
        label="Artline",
        page=2,
        accent="blue",
        category="app",
        keywords=("artline", "vector", "bezier", "warp", "halbwachs", "color", "separation", "svg"),
        cli_hint="gem-dashboard artline --halbwachs",
        description="GEM Artline Vector Effects: Bezier text warps, Halbwachs diagrams, & CMYK/spot separations.",
        supports_popout=False,
    ),
    GemAppSpec(
        id="draw",
        label="Draw Plus",
        page=2,
        accent="blue",
        category="app",
        keywords=("draw", "plus", "diagram", "shapes", "grid", "symbols", "architecture", "svg"),
        cli_hint="gem-dashboard draw --symbol sisters_hex",
        description="GEM Draw Plus: snap-to-grid vector diagrams, symbol library, rotate/zoom, & SVG/PDF export.",
        supports_popout=False,
    ),
    GemAppSpec(
        id="scan",
        label="Scan",
        page=2,
        accent="blue",
        category="app",
        keywords=("scan", "bitmap", "pixel", "magnifier", "dither", "sm124", "crop", "png"),
        cli_hint="gem-dashboard scan --dither bayer4",
        description="GEM Scan Workshop: pixel-level magnifier editor, crop/rotate/flip, & 1-bit SM124 dithering.",
        supports_popout=False,
    ),
    GemAppSpec(
        id="first_word",
        label="1st Word",
        page=2,
        accent="blue",
        category="app",
        keywords=("first", "word", "editor", "4-window", "mail", "merge", "lint", "paint"),
        cli_hint="gem-dashboard first-word --lint",
        description="GEM 1st Word Plus + Paint: 4-window editor, B-Tree mail-merge, 0-token linter, & MiniPaint.",
        supports_popout=False,
    ),
    GemAppSpec(
        id="sid_debug",
        label="SID Debug",
        page=2,
        accent="pink",
        category="app",
        keywords=("sid", "debugger", "symbolic", "passpoint", "breakpoint", "trace", "mrange", "c99"),
        cli_hint="gem-dashboard sid-debug --lockstep",
        description="SID Symbolic & Pass-Point Debugger: zero-heap C99 symbol table, pass-points, & W^X mrange guard.",
        supports_popout=False,
    ),
    GemAppSpec(
        id="app_library",
        label="App Library",
        page=2,
        accent="pink",
        category="app",
        keywords=("library", "speedstart", "bundles", "shelf", "tutorial", "bus", "gemss"),
        cli_hint="gem-dashboard speedstart --list",
        description="GEM / CP/M Application Library: SpeedStart .gemss.zip bundles, live data bus, & tutorials.",
        supports_popout=False,
    ),
    GemAppSpec(
        id="idea_vault",
        label="Idea Vault",
        page=2,
        accent="blue",
        category="app",
        keywords=(
            "idea", "vault", "backlog", "research", "roadmap", "experiments",
            "entries", "hypotheses", "notes", "queue", "brief",
        ),
        cli_hint="gem-dashboard vault list",
        description="Persistent shared Research Idea Vault synced with OMR entries, SHA-384 sealed, and zero-token CLI.",
        supports_popout=False,
    ),
    GemAppSpec(
        id="capture",
        label="Capture",
        page=2,
        accent="pink",
        category="app",
        keywords=(
            "capture", "record", "screen", "screencast", "audio", "pipewire",
            "wayland", "video", "mp4", "mic", "desktop", "sound",
        ),
        cli_hint="gem-capture",
        description="Native Wayland + PipeWire screen recorder with on-device desktop audio, mic mixer, live dB meters, and SHA-384 receipts.",
        supports_popout=True,
    ),
    GemAppSpec(
        id="live_monitor",
        label="Live Monitor",
        page=2,
        accent="blue",
        category="app",
        keywords=(
            "live", "monitor", "telemetry", "resources", "cpu", "ram", "disk",
            "network", "floppy", "vault", "usb", "thermal", "battery", "dri",
        ),
        cli_hint="gem-live-monitor",
        description="Live Process, Hardware Telemetry, Floppy & Vault Monitor with Presentation Team 1990 and Obsidian Slate themes.",
        supports_popout=True,
    ),
    GemAppSpec(
        id="presentation_team",
        label="Creative Intel",
        page=2,
        accent="pink",
        category="app",
        keywords=(
            "creative", "intelligence", "zoe", "customization",
            "presentation", "team", "dri", "digital", "research", "kildall",
            "1990", "floppy", "dosbox", "vga", "wordchart", "graph", "draw",
        ),
        cli_hint="gem-presentation-team",
        description="Creative Intelligence (formerly Presentation Team): full customization studio unified with Zoe for VDI+AES, 32-panel sync, & .PTP/.PTS decks.",
        supports_popout=True,
    ),
    GemAppSpec(
        id="vdi",
        label="GEM VDI",
        page=2,
        accent="blue",
        category="app",
        keywords=(
            "vdi", "virtual", "device", "interface", "gdos", "metafile", "gem",
            "svg", "bezier", "gdp", "raster", "c99", "balma", "fitler", "fonts",
        ),
        cli_hint="gem-vdi",
        description="Freestanding C99 Digital Research GEM VDI 3.1 engine & Studio (all 10 GDPs, VDI 5 Beziers, GDOS fonts, .GEM/SVG/Printer drivers).",
        supports_popout=True,
    ),
    GemAppSpec(
        id="help",
        label="Help",
        page=2,
        accent="blue",
        category="app",
        keywords=(
            "help", "guide", "docs", "documentation", "manual", "reference",
            "shortcuts", "f1", "troubleshoot", "faq", "quickstart", "desktop guide",
        ),
        cli_hint="gem-help",
        description="GEM Desktop Guide: native searchable local documentation, quick-start cards, CLI reference, and F1 context help.",
        supports_popout=True,
    ),
    GemAppSpec(
        id="terminal",
        label="Terminal",
        page=2,
        accent="blue",
        category="app",
        keywords=(
            "terminal", "shell", "bash", "zsh", "console", "cli", "pty", "vte",
            "command", "prompt", "agy", "claude", "codex",
        ),
        cli_hint="gem-dashboard gui",
        description="Native multi-tab Linux VTE 2.91 terminal wired to $GEM_SESSION with shell tabs, search, themes, and pop-out.",
        supports_popout=True,
    ),
    GemAppSpec(
        id="zoe",
        label="Zoe",
        page=2,
        accent="pink",
        category="app",
        keywords=(
            "zoe", "creative", "intelligence", "presentation", "team", "studio",
            "sisters", "talk", "voice", "brain", "eliza", "clara", "8770",
            "dorothy", "frontier", "swellmark", "silicon", "abliterate",
        ),
        cli_hint="zoe-app",
        description="Zoe · Creative Intelligence: Unified Zoe (:8770) combined with Creative Intelligence Studio, Full GEM Access, and transparent Silicon Controls.",
        supports_popout=True,
    ),
    GemAppSpec(
        id="lume",
        label="Lume",
        page=2,
        accent="pink",
        category="app",
        keywords=(
            "lume", "voice", "tts", "speech", "equalizer", "eq", "cuda", "audio",
            "book", "reader", "dictation", "accessibility", "studio",
        ),
        cli_hint="lume-gui",
        description="Lume Voice Studio: C++20 & CUDA neural text-to-speech, book reader, 120+ calibrated voices, 5-band EQ, and local dictation.",
        supports_popout=True,
    ),
    GemAppSpec(
        id="dr_suite",
        label="DR Suite",
        page=2,
        accent="blue",
        category="app",
        keywords=(
            "digital research", "dr", "artline", "formulas", "rcs", "workbench",
            "gemseal", "flexos", "cern", "books", "icons", "source", "cpm", "freegem",
        ),
        cli_hint="gem-dashboard gui",
        description="Digital Research GEM Suite: Artline 2.0 formulas, all 151 GPL DR/FreeGEM/OpenGEM/Atari icons, 52 bundled RE/Workbench/GemSeal/FlexOS/CERN source modules & Books index.",
        supports_popout=True,
    ),
    # ---- Page 3: Dedicated AI, CLI, Offline Safety & Isolated-Browser Web Apps (12 tiles) ----
    GemAppSpec(
        id="antigravity",
        label="Antigravity",
        page=3,
        accent="blue",
        category="app",
        keywords=("antigravity", "agy", "google", "agent", "coding", "cli", "gemini", "workspace"),
        cli_hint="agy",
        description="Dedicated Google Antigravity CLI compartment wired directly into $GEM_SESSION.",
        supports_popout=True,
    ),
    GemAppSpec(
        id="gemini",
        label="Gemini",
        page=3,
        accent="blue",
        category="app",
        keywords=("gemini", "google", "ai", "chat", "web", "deepmind", "llm"),
        cli_hint="https://gemini.google.com/",
        description="Google Gemini workspace launched inside GEM's isolated WebKit2GTK Browser.",
        supports_popout=True,
    ),
    GemAppSpec(
        id="youtube",
        label="YouTube",
        page=3,
        accent="pink",
        category="app",
        keywords=("youtube", "google", "video", "media", "lectures", "talks", "stream"),
        cli_hint="https://www.youtube.com/",
        description="YouTube video and research talks launched inside GEM's isolated WebKit2GTK Browser.",
        supports_popout=True,
    ),
    GemAppSpec(
        id="google_play",
        label="Google Play",
        page=3,
        accent="blue",
        category="app",
        keywords=("google play", "play store", "app store", "android", "apps", "google"),
        cli_hint="https://play.google.com/",
        description="Google Play Store web catalog launched inside GEM's isolated WebKit2GTK Browser.",
        supports_popout=True,
    ),
    GemAppSpec(
        id="claude",
        label="Claude",
        page=3,
        accent="pink",
        category="app",
        keywords=("claude", "anthropic", "code", "cli", "agent", "web", "ai"),
        cli_hint="claude",
        description="Dedicated Claude CLI terminal tab plus 1-click claude.ai isolated browser companion.",
        supports_popout=True,
    ),
    GemAppSpec(
        id="codex",
        label="OpenAI Codex",
        page=3,
        accent="blue",
        category="app",
        keywords=("openai", "codex", "chatgpt", "cli", "agent", "coding", "ai"),
        cli_hint="codex",
        description="Dedicated OpenAI Codex CLI terminal tab plus 1-click ChatGPT isolated browser companion.",
        supports_popout=True,
    ),
    GemAppSpec(
        id="perplexity",
        label="Perplexity",
        page=3,
        accent="blue",
        category="app",
        keywords=("perplexity", "search", "citations", "research", "web", "ai"),
        cli_hint="https://www.perplexity.ai/",
        description="Perplexity AI cited web search launched inside GEM's isolated WebKit2GTK Browser.",
        supports_popout=True,
    ),
    GemAppSpec(
        id="grok",
        label="Grok",
        page=3,
        accent="slate",
        category="app",
        keywords=("grok", "xai", "ai", "chat", "web", "search"),
        cli_hint="https://grok.com/",
        description="Grok AI workspace launched inside GEM's isolated WebKit2GTK Browser.",
        supports_popout=True,
    ),
    GemAppSpec(
        id="copilot",
        label="Copilot",
        page=3,
        accent="blue",
        category="app",
        keywords=("copilot", "microsoft", "ai", "chat", "web", "coding"),
        cli_hint="https://copilot.microsoft.com/",
        description="Microsoft Copilot workspace launched inside GEM's isolated WebKit2GTK Browser.",
        supports_popout=True,
    ),
    GemAppSpec(
        id="amazon",
        label="Amazon",
        page=3,
        accent="slate",
        category="app",
        keywords=("amazon", "store", "books", "hardware", "web", "shopping"),
        cli_hint="https://www.amazon.com/",
        description="Amazon web catalog launched inside GEM's isolated WebKit2GTK Browser.",
        supports_popout=True,
    ),
    GemAppSpec(
        id="safeconvert",
        label="SafeConvert",
        page=3,
        accent="slate",
        category="app",
        keywords=("safeconvert", "converter", "unit", "offline", "safety", "cover", "calculator"),
        cli_hint="SafeConvert (100% Offline Local Bundle)",
        description="Strictly offline SafeConvert compartment: everyday Unit Converter cover + discreet safety companion with instant ESC exit and zero network loads.",
        supports_popout=False,
    ),
    GemAppSpec(
        id="ablation",
        label="ABLATION",
        page=3,
        accent="pink",
        category="app",
        keywords=("ablation", "security", "audit", "code", "lab", "deterministic", "gem", "cli"),
        cli_hint="ablation-gem",
        description="Dedicated ABLATION deterministic code and security lab compartment wired to ablation-gem and $GEM_SESSION.",
        supports_popout=True,
    ),
    GemAppSpec(
        id="everyome",
        label="Everyome",
        page=3,
        accent="pink",
        category="app",
        keywords=(
            "everyome", "every ome", "horkan", "helen", "omics", "bioinformatics",
            "dna", "rna", "single-cell", "spatial", "protein", "splitscape", "lab book",
        ),
        cli_hint="gem-everyome --port 8777",
        description="Everyome (Dr. Helen R. Horkan PhD, GPL-3.0): local multi-omics suite (DNA, RNA, single-cell, spatial, protein, molbio, phylogenetics) on 127.0.0.1:8777.",
        supports_popout=True,
    ),
    GemAppSpec(
        id="apple_app_store",
        label="Apple App Store",
        page=3,
        accent="blue",
        category="app",
        keywords=("apple", "app store", "ios", "macos", "store", "apps"),
        cli_hint="https://apps.apple.com/",
        description="Apple App Store catalog launched inside GEM's isolated WebKit2GTK Browser.",
        supports_popout=True,
    ),
    GemAppSpec(
        id="graphene_app_store",
        label="GrapheneOS Apps",
        page=3,
        accent="slate",
        category="app",
        keywords=("graphene", "grapheneos", "app store", "android", "privacy", "security", "apps"),
        cli_hint="https://apps.grapheneos.org/",
        description="GrapheneOS official Apps store and verified package index inside GEM's isolated WebKit2GTK Browser.",
        supports_popout=True,
    ),
    GemAppSpec(
        id="tiktok",
        label="TikTok",
        page=3,
        accent="pink",
        category="app",
        keywords=("tiktok", "video", "social", "reels", "short", "web"),
        cli_hint="https://www.tiktok.com/",
        description="TikTok short-form video feed launched inside GEM's isolated WebKit2GTK Browser.",
        supports_popout=True,
    ),
    GemAppSpec(
        id="x_com",
        label="X",
        page=3,
        accent="slate",
        category="app",
        keywords=("x", "x.com", "twitter", "social", "posts", "timeline", "news"),
        cli_hint="https://x.com/",
        description="X.com timeline and real-time posts launched inside GEM's isolated WebKit2GTK Browser.",
        supports_popout=True,
    ),
    GemAppSpec(
        id="instagram",
        label="Instagram",
        page=3,
        accent="pink",
        category="app",
        keywords=("instagram", "ig", "photos", "reels", "social", "stories"),
        cli_hint="https://www.instagram.com/",
        description="Instagram photos, stories, and reels launched inside GEM's isolated WebKit2GTK Browser.",
        supports_popout=True,
    ),
    GemAppSpec(
        id="doordash",
        label="DoorDash",
        page=3,
        accent="pink",
        category="app",
        keywords=("doordash", "door dash", "food", "delivery", "grocery", "restaurants"),
        cli_hint="https://www.doordash.com/",
        description="DoorDash restaurant and local delivery launched inside GEM's isolated WebKit2GTK Browser.",
        supports_popout=True,
    ),
    GemAppSpec(
        id="ebay",
        label="eBay",
        page=3,
        accent="blue",
        category="app",
        keywords=("ebay", "auctions", "marketplace", "shopping", "hardware", "store"),
        cli_hint="https://www.ebay.com/",
        description="eBay marketplace and hardware listings launched inside GEM's isolated WebKit2GTK Browser.",
        supports_popout=True,
    ),
    GemAppSpec(
        id="white_house",
        label="White House",
        page=3,
        accent="blue",
        category="app",
        keywords=("white house", "whitehouse", "government", "usa", "briefings", "policy", "executive"),
        cli_hint="https://www.whitehouse.gov/",
        description="Official White House website (whitehouse.gov) launched inside GEM's isolated WebKit2GTK Browser.",
        supports_popout=True,
    ),
    GemAppSpec(
        id="oreilly_learn",
        label="GEM O'Reilly",
        page=3,
        accent="pink",
        category="app",
        keywords=(
            "gem o'reilly", "gem oreilly", "gem-oreilly", "oreilly", "o'reilly",
            "dojo", "learn", "books", "folio", "sandboxes", "certifications",
            "exams", "practice", "verify", "verification", "ai courses", "signup",
            "xterm", "courses", "library",
        ),
        cli_hint="gem-oreilly / gem://oreilly",
        description="Connect O'Reilly Learning so your AI assistant can study courses, run live container labs, pass practice certification exams, and earn SHA-384 verification receipts.",
        supports_popout=True,
    ),
    GemAppSpec(
        id="huggingface",
        label="Hugging Face",
        page=3,
        accent="pink",
        category="app",
        keywords=("huggingface", "hugging face", "hf", "hub", "models", "datasets", "spaces", "profile", "link", "token", "weights", "gguf", "lora"),
        cli_hint="gem-dashboard hf status / https://huggingface.co/",
        description="Native Hugging Face Hub studio with per-profile account linking, 0600 access token vault, repo browser, and GGUF Model Rack downloads.",
        supports_popout=True,
    ),
    GemAppSpec(
        id="github",
        label="GitHub",
        page=3,
        accent="blue",
        category="app",
        keywords=("github", "git", "gh", "repos", "repositories", "profile", "link", "token", "clone", "code", "orgs", "pull requests"),
        cli_hint="gem-dashboard github status / https://github.com/",
        description="Native GitHub studio with per-profile account linking, 0600 access token vault, repo & org browser, 1-click Terminal cloning, and local git scanner.",
        supports_popout=True,
    ),
    GemAppSpec(
        id="model_safety",
        label="Model Safety",
        page=3,
        accent="pink",
        category="app",
        keywords=("model safety", "safety", "security", "scan", "vet", "supply chain", "pickle", "safetensors", "gguf", "backdoor", "sleeper", "quarantine", "weights"),
        cli_hint="gem-dashboard model-safety scan <path>",
        description="5-layer downloaded model security scanner: Layer 0 pickle/safetensors/auto_map preflight, Layer 1 GGUF/chat_template audit, Layers 2-4 sleeper/VPIN/firewall & SHA-384 receipts.",
        supports_popout=True,
    ),
    # ---- Page 4: Full Desktop OS & Office Suite ----
    GemAppSpec(
        id="app_store",
        label="App Center",
        page=4,
        accent="pink",
        category="app",
        keywords=("app center", "app store", "software", "ubuntu software", "offload", "manage", "install", "store"),
        cli_hint="GEM Native App Center (Ubuntu Software UI + App Offloading)",
        description="Ubuntu-Software-inspired native App Center with Explore, Categories, Manage, 1-click App Offloading/Restore, and Apple/GrapheneOS/Google Play storefront bridges.",
        supports_popout=True,
    ),
    GemAppSpec(
        id="profiles",
        label="Profiles",
        page=4,
        accent="blue",
        category="app",
        keywords=("profiles", "users", "accounts", "password", "admin", "team", "login", "lock", "switch user"),
        cli_hint="GEM Team Profiles & Password Access Control",
        description="Multi-user team profile switcher with salted scrypt password locks, Admin/Member/Guest roles, and per-profile workspace preferences.",
        supports_popout=True,
    ),
    GemAppSpec(
        id="files",
        label="Files",
        page=4,
        accent="pink",
        category="app",
        keywords=("files", "nautilus", "folders", "home", "downloads", "documents", "music", "pictures", "videos", "trash", "mounts", "file manager"),
        cli_hint="GEM Native Files Manager",
        description="Native GEM Files manager for Home, Starred, Network, Trash, Documents, Music, Videos, Pictures, Downloads, and mounted drives.",
        supports_popout=True,
    ),
    GemAppSpec(
        id="clock",
        label="Clock",
        page=4,
        accent="blue",
        category="app",
        keywords=("clock", "time", "world clock", "alarm", "stopwatch", "timer", "pomodoro"),
        cli_hint="GEM Native Clock",
        description="Native World Clocks, precision analog dial, local alarms, centisecond stopwatch, and countdown timer.",
        supports_popout=True,
    ),
    GemAppSpec(
        id="calendar",
        label="Calendar",
        page=4,
        accent="blue",
        category="app",
        keywords=("calendar", "date", "schedule", "events", "agenda", "planner", "month"),
        cli_hint="GEM Native Calendar",
        description="Interactive monthly calendar with marked event days and local persistent JSON agenda.",
        supports_popout=True,
    ),
    GemAppSpec(
        id="excel",
        label="Microsoft Excel",
        page=4,
        accent="blue",
        category="app",
        keywords=("excel", "microsoft excel", "spreadsheet", "xlsx", "csv", "calc", "formulas", "office", "sheets"),
        cli_hint="GEM Excel + Excel 365 Web + LibreOffice Calc",
        description="Interactive spreadsheet with AST-safe formula engine, CSV/XLSX import, 1-click Microsoft Excel 365 Web, and LibreOffice Calc bridge.",
        supports_popout=True,
    ),
    GemAppSpec(
        id="os_apps",
        label="OS Apps",
        page=4,
        accent="slate",
        category="app",
        keywords=("os apps", "applications", "utilities", "libreoffice", "scanner", "sysprof", "scrcpy", "winetricks", "idle", "gscriptor", "dosbox", "xdot", "software updater", "startup disk"),
        cli_hint="All 40 Desktop OS Applications",
        description="Complete 40-app desktop OS hub: LibreOffice suite, Document Scanner, Sysprof, scrcpy, Winetricks, IDLE, Gscriptor, DOSBox-X, XDot, Software Updater, and Startup Disk Creator.",
        supports_popout=False,
    ),
    GemAppSpec(
        id="logs",
        label="System Logs",
        page=4,
        accent="slate",
        category="app",
        keywords=("logs", "journalctl", "systemd", "kernel", "dmesg", "errors", "warnings"),
        cli_hint="journalctl -n 160",
        description="Native systemd journalctl inspector with live All, Errors, Warnings, and Kernel filtering.",
        supports_popout=False,
    ),
    GemAppSpec(
        id="characters",
        label="Characters",
        page=4,
        accent="slate",
        category="app",
        keywords=("characters", "unicode", "symbols", "math", "greek", "arrows", "glyphs"),
        cli_hint="GEM Native Unicode Picker",
        description="Native Unicode math, logic, Greek, arrow, box-drawing, and typography symbol picker with 1-click clipboard copy.",
        supports_popout=False,
    ),
    GemAppSpec(
        id="fonts",
        label="Fonts",
        page=4,
        accent="slate",
        category="app",
        keywords=("fonts", "typeface", "typography", "pango", "specimen", "font viewer"),
        cli_hint="GEM Native Font Browser",
        description="Native Pango system font browser with live editable specimen preview.",
        supports_popout=False,
    ),
    GemAppSpec(
        id="libreoffice",
        label="LibreOffice",
        page=4,
        accent="blue",
        category="app",
        keywords=("libreoffice", "writer", "calc", "impress", "draw", "math", "office", "documents"),
        cli_hint="libreoffice",
        description="LibreOffice Start Center for Writer, Calc, Impress, Draw, and Math documents.",
        supports_popout=False,
    ),
    GemAppSpec(
        id="doc_viewer",
        label="Document Viewer",
        page=4,
        accent="blue",
        category="app",
        keywords=("document viewer", "pdf", "papers", "evince", "reader"),
        cli_hint="papers / evince",
        description="PDF and multi-page document viewer (GNOME Papers / Evince).",
        supports_popout=False,
    ),
    GemAppSpec(
        id="camera",
        label="Camera",
        page=4,
        accent="pink",
        category="app",
        keywords=("camera", "webcam", "snapshot", "cheese", "photo", "video"),
        cli_hint="snapshot",
        description="Local V4L2 camera capture utility (GNOME Snapshot / Cheese).",
        supports_popout=False,
    ),
    GemAppSpec(
        id="vlc",
        label="VLC Media",
        page=4,
        accent="pink",
        category="app",
        keywords=("vlc", "media player", "video", "audio", "mp4", "mkv", "flac"),
        cli_hint="vlc",
        description="VLC universal local audio and video media player.",
        supports_popout=False,
    ),
    GemAppSpec(
        id="shotwell",
        label="Shotwell",
        page=4,
        accent="pink",
        category="app",
        keywords=("shotwell", "photos", "gallery", "images", "pictures", "raw"),
        cli_hint="shotwell",
        description="Shotwell photo library organizer and image viewer.",
        supports_popout=False,
    ),
    GemAppSpec(
        id="brave",
        label="Brave",
        page=4,
        accent="pink",
        category="app",
        keywords=("brave", "browser", "web", "chromium", "privacy"),
        cli_hint="brave-browser",
        description="Brave privacy-focused desktop web browser.",
        supports_popout=False,
    ),
    GemAppSpec(
        id="tor_browser",
        label="Tor Browser",
        page=4,
        accent="pink",
        category="app",
        keywords=("tor", "tor browser", "onion", "privacy", "anonymous"),
        cli_hint="torbrowser-launcher",
        description="Tor onion-routed privacy browser.",
        supports_popout=False,
    ),
    GemAppSpec(
        id="mullvad_vpn",
        label="Mullvad VPN",
        page=4,
        accent="blue",
        category="app",
        keywords=("mullvad", "vpn", "wireguard", "tunnel", "privacy", "network"),
        cli_hint="mullvad-vpn",
        description="Mullvad VPN WireGuard / OpenVPN privacy client.",
        supports_popout=False,
    ),
    GemAppSpec(
        id="transmission",
        label="Transmission",
        page=4,
        accent="blue",
        category="app",
        keywords=("transmission", "torrent", "bittorrent", "iso", "downloads"),
        cli_hint="transmission-gtk",
        description="Transmission BitTorrent client for Linux ISOs and open datasets.",
        supports_popout=False,
    ),
    GemAppSpec(
        id="vim",
        label="Vim",
        page=4,
        accent="slate",
        category="app",
        keywords=("vim", "editor", "vi", "code", "terminal", "text"),
        cli_hint="vim",
        description="Launch Vim modal text editor inside a native GEM VTE terminal tab.",
        supports_popout=False,
    ),
    GemAppSpec(
        id="htop",
        label="Htop",
        page=4,
        accent="blue",
        category="app",
        keywords=("htop", "top", "processes", "cpu", "memory", "monitor", "resources"),
        cli_hint="htop",
        description="Launch interactive htop CPU and process viewer inside a native GEM VTE terminal tab.",
        supports_popout=False,
    ),
    GemAppSpec(
        id="security_center",
        label="Security Center",
        page=4,
        accent="pink",
        category="app",
        keywords=("security center", "permissions", "firewall", "encryption", "desktop security"),
        cli_hint="desktop-security-center",
        description="Desktop Security Center for app permissions, disk encryption, and host protection.",
        supports_popout=False,
    ),
    GemAppSpec(
        id="software_updater",
        label="Software Updater",
        page=4,
        accent="blue",
        category="app",
        keywords=("software updater", "update", "upgrade", "patch", "release", "channel", "rollback", "apt", "ubuntu", "sha384"),
        cli_hint="gem-dashboard update check | apply | publish",
        description="Ubuntu-style signed Software Updater for GEM Core, App Center bundles, and host OS checks with SHA-384 receipts, 1-command publisher push, and automatic rollback.",
        supports_popout=True,
    ),
)

GEM_APP_BY_ID: dict[str, GemAppSpec] = {spec.id: spec for spec in GEM_APP_CATALOG}
DYNAMIC_APP_IDS: list[str] = []


def register_dynamic_app_spec(spec: GemAppSpec) -> bool:
    """Register or update a hot-reloaded app spec live without restarting GEM."""
    is_new = spec.id not in GEM_APP_BY_ID
    GEM_APP_BY_ID[spec.id] = spec
    if spec.id not in DYNAMIC_APP_IDS and spec.id not in {s.id for s in GEM_APP_CATALOG}:
        DYNAMIC_APP_IDS.append(spec.id)
    return is_new

# Schema v4: pure centered 3-bar Top Bar + blank Canvas desktop by default.
SHELL_PREFS_SCHEMA: int = 4

CANVAS_MODES: tuple[str, ...] = ("folders", "cards", "grid", "freeform", "blank")
CANVAS_CARD_ACCENTS: tuple[str, ...] = ("blue", "slate", "pink", "cyan", "emerald", "amber")


def _default_home_folders() -> list[dict[str, Any]]:
    return [
        {
            "kind": "folder",
            "id": z.id,
            "title": z.title,
            "accent": z.accent,
            "app_ids": list(z.canvas_quick_ids),
        }
        for z in SPATIAL_ZONES
    ]


def _zones_from_home_items(home_items: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    return [
        {
            "id": str(it["id"]),
            "title": str(it["title"]),
            "accent": str(it["accent"]),
            "app_ids": list(it.get("app_ids") or ()),
        }
        for it in home_items
        if str(it.get("kind") or "") == "folder"
    ]


def default_canvas_layout() -> dict[str, Any]:
    """Return a fresh copy of the default fully editable Canvas & Quick Dock layout."""
    home_items = _default_home_folders()
    return {
        "mode": "folders",
        "cards_explicit": False,
        "home_items": home_items,
        "zones": _zones_from_home_items(home_items),
        "quick_dock_ids": list(ENTERPRISE_DOCK_APP_IDS),
        "show_quick_dock": True,
        "bg_color": "",
        "bg_image": DEFAULT_CANVAS_WALLPAPER,
        "bg_dim": DEFAULT_CANVAS_BG_DIM,
        "pattern": "",
        "icon_size": 36,
        "snap_grid": 24,
        "tile_positions": {},
        "app_labels": {},
    }


def normalize_canvas_layout(raw: Mapping[str, Any] | None) -> dict[str, Any]:
    """Validate and normalize the user's editable Canvas, App Folders & Quick Dock layout."""
    base = default_canvas_layout()
    if not isinstance(raw, Mapping):
        return base

    mode = str(raw.get("mode") or "folders").strip().lower()
    if mode not in CANVAS_MODES:
        mode = "folders"
    cards_explicit = bool(raw.get("cards_explicit", False))
    # Seamlessly upgrade pre-folder saved preferences ("mode": "cards" without home_items)
    # into smartphone-style App Folders while honoring explicit user selection of List Cards.
    if mode == "cards" and "home_items" not in raw and not cards_explicit:
        mode = "folders"

    home_items_out: list[dict[str, Any]] = []
    seen_fids: set[str] = set()
    seen_standalone: set[str] = set()
    raw_home = raw.get("home_items")
    if isinstance(raw_home, (list, tuple)):
        for idx, it in enumerate(raw_home):
            if not isinstance(it, Mapping):
                continue
            kind = str(it.get("kind") or "").strip().lower()
            if kind == "app":
                sid = str(it.get("app_id") or "").strip()
                if sid in GEM_APP_BY_ID and sid not in seen_standalone:
                    seen_standalone.add(sid)
                    home_items_out.append({"kind": "app", "app_id": sid})
            elif kind == "folder" or "app_ids" in it:
                fid = str(it.get("id") or f"folder_{idx + 1}").strip()[:32] or f"folder_{idx + 1}"
                if fid in seen_fids:
                    fid = f"{fid}_{idx + 1}"
                seen_fids.add(fid)
                title = str(it.get("title") or fid.title()).strip()[:28] or f"Group {idx + 1}"
                accent = str(it.get("accent") or "blue").strip().lower()
                if accent not in CANVAS_CARD_ACCENTS:
                    accent = "blue"
                apps: list[str] = []
                for a in (it.get("app_ids") or ()):
                    sid = str(a or "").strip()
                    if sid in GEM_APP_BY_ID and sid not in apps:
                        apps.append(sid)
                home_items_out.append(
                    {"kind": "folder", "id": fid, "title": title, "accent": accent, "app_ids": apps}
                )
    else:
        raw_zones = raw.get("zones")
        if isinstance(raw_zones, (list, tuple)) and len(raw_zones) > 0:
            for idx, z in enumerate(raw_zones):
                if not isinstance(z, Mapping):
                    continue
                zid = str(z.get("id") or f"zone_{idx + 1}").strip()[:32] or f"zone_{idx + 1}"
                if zid in seen_fids:
                    zid = f"{zid}_{idx + 1}"
                seen_fids.add(zid)
                title = str(z.get("title") or zid.title()).strip()[:28] or f"Group {idx + 1}"
                accent = str(z.get("accent") or "blue").strip().lower()
                if accent not in CANVAS_CARD_ACCENTS:
                    accent = "blue"
                apps = []
                for a in (z.get("app_ids") or ()):
                    sid = str(a or "").strip()
                    if sid in GEM_APP_BY_ID and sid not in apps:
                        apps.append(sid)
                home_items_out.append(
                    {"kind": "folder", "id": zid, "title": title, "accent": accent, "app_ids": apps}
                )

    if not home_items_out and not isinstance(raw_home, (list, tuple)):
        home_items_out = base["home_items"]
    elif not home_items_out and isinstance(raw_home, (list, tuple)) and len(raw_home) == 0 and raw.get("zones"):
        # Legacy caller supplied zones with empty home_items; seed defaults safely
        home_items_out = base["home_items"]
    elif not home_items_out:
        home_items_out = base["home_items"]

    zones_out = _zones_from_home_items(home_items_out)

    raw_dock = raw.get("quick_dock_ids")
    dock_ids: list[str] = []
    if isinstance(raw_dock, (list, tuple)):
        for a in raw_dock:
            sid = str(a or "").strip()
            if sid in GEM_APP_BY_ID and sid not in dock_ids:
                dock_ids.append(sid)
    else:
        dock_ids = list(base["quick_dock_ids"])

    bg_color = str(raw.get("bg_color") or "").strip()
    if not (len(bg_color) == 7 and bg_color.startswith("#") and all(c in "0123456789abcdefABCDEF" for c in bg_color[1:])):
        bg_color = ""

    if "bg_image" in raw:
        bg_image = str(raw.get("bg_image") or "").strip()
    else:
        bg_image = base["bg_image"]
    try:
        bg_dim = max(0.0, min(0.90, float(raw.get("bg_dim", base["bg_dim"]))))
    except (TypeError, ValueError):
        bg_dim = base["bg_dim"]

    pattern = str(raw.get("pattern") or "").strip()
    if pattern and pattern not in ALL_CANVAS_PATTERN_IDS:
        pattern = ""

    try:
        icon_size = max(24, min(64, int(raw.get("icon_size", 36))))
    except (TypeError, ValueError):
        icon_size = 36

    try:
        snap_grid = max(1, min(64, int(raw.get("snap_grid", 24))))
    except (TypeError, ValueError):
        snap_grid = 24

    tile_positions: dict[str, list[int]] = {}
    raw_pos = raw.get("tile_positions")
    if isinstance(raw_pos, Mapping):
        for k, v in raw_pos.items():
            sid = str(k or "").strip()
            if sid in GEM_APP_BY_ID and isinstance(v, (list, tuple)) and len(v) == 2:
                try:
                    tile_positions[sid] = [max(0, min(4000, int(v[0]))), max(0, min(3000, int(v[1])))]
                except (TypeError, ValueError):
                    pass

    app_labels: dict[str, str] = {}
    raw_lbls = raw.get("app_labels")
    if isinstance(raw_lbls, Mapping):
        for k, v in raw_lbls.items():
            sid = str(k or "").strip()
            lbl = str(v or "").strip()[:28]
            if sid in GEM_APP_BY_ID and lbl:
                app_labels[sid] = lbl

    return {
        "mode": mode,
        "cards_explicit": cards_explicit,
        "home_items": home_items_out,
        "zones": zones_out,
        "quick_dock_ids": dock_ids,
        "show_quick_dock": bool(raw.get("show_quick_dock", True)),
        "bg_color": bg_color,
        "bg_image": bg_image,
        "bg_dim": round(bg_dim, 3),
        "pattern": pattern,
        "icon_size": icon_size,
        "snap_grid": snap_grid,
        "tile_positions": tile_positions,
        "app_labels": app_labels,
    }


def _clone_home_items(lay: Mapping[str, Any]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for it in (lay.get("home_items") or ()):
        if it.get("kind") == "folder":
            out.append({
                "kind": "folder",
                "id": str(it["id"]),
                "title": str(it["title"]),
                "accent": str(it["accent"]),
                "app_ids": list(it.get("app_ids") or ()),
            })
        elif it.get("kind") == "app":
            out.append({"kind": "app", "app_id": str(it["app_id"])})
    return out


def _save_canvas_layout(prefs: dict[str, Any], layout: dict[str, Any]) -> dict[str, Any]:
    clean = normalize_canvas_layout(layout)
    prefs["shell_dock_schema"] = SHELL_PREFS_SCHEMA
    prefs["shell_canvas_layout"] = clean
    return clean


def _unique_folder_id(items: Sequence[Mapping[str, Any]], prefix: str = "folder") -> str:
    existing = {str(it.get("id") or "") for it in items if it.get("kind") == "folder"}
    n = sum(1 for it in items if it.get("kind") == "folder") + 1
    while f"{prefix}_{n}" in existing:
        n += 1
    return f"{prefix}_{n}"


def _default_group_title_and_accent(
    items: Sequence[Mapping[str, Any]],
    app_a: str,
    app_b: str,
    *,
    title: str | None = None,
    accent: str | None = None,
) -> tuple[str, str]:
    used_titles = {str(it.get("title") or "").strip().lower() for it in items if it.get("kind") == "folder"}
    z_a = app_spatial_zone(app_a)
    z_b = app_spatial_zone(app_b)
    auto_title = ""
    auto_accent = "blue"
    if z_a == z_b and z_a in SPATIAL_ZONE_BY_ID:
        zspec = SPATIAL_ZONE_BY_ID[z_a]
        auto_accent = zspec.accent
        if zspec.title.lower() not in used_titles:
            auto_title = zspec.title
    else:
        spec_t = GEM_APP_BY_ID.get(app_a)
        if spec_t is not None and spec_t.accent in CANVAS_CARD_ACCENTS:
            auto_accent = spec_t.accent
    if not auto_title:
        idx = sum(1 for it in items if it.get("kind") == "folder") + 1
        while f"group {idx}" in used_titles:
            idx += 1
        auto_title = f"Group {idx}"
    final_title = str(title or "").strip()[:28] or auto_title
    final_accent = accent if (accent in CANVAS_CARD_ACCENTS) else auto_accent
    return final_title, final_accent


def add_app_to_folder(
    prefs: dict[str, Any],
    app_id: str,
    target_folder_id: str,
    target_index: int | None = None,
    *,
    source_folder_id: str | None = None,
    remove_standalone: bool = True,
    auto_dissolve_source: bool = False,
) -> dict[str, Any]:
    """Move or insert `app_id` into `target_folder_id`, optionally removing standalone or dissolving an empty source folder."""
    cfg = normalize_shell_prefs(prefs)
    lay = dict(cfg["shell_canvas_layout"])
    items = _clone_home_items(lay)
    if app_id not in GEM_APP_BY_ID:
        return lay

    if remove_standalone:
        items = [it for it in items if not (it["kind"] == "app" and it["app_id"] == app_id)]

    dissolve_ids: set[str] = set()
    for it in items:
        if it["kind"] != "folder":
            continue
        if source_folder_id and it["id"] == source_folder_id and app_id in it["app_ids"]:
            it["app_ids"].remove(app_id)
            if auto_dissolve_source and it["id"] != target_folder_id and not it["app_ids"]:
                dissolve_ids.add(it["id"])
        elif it["id"] == target_folder_id and app_id in it["app_ids"]:
            it["app_ids"].remove(app_id)

    if dissolve_ids:
        items = [it for it in items if not (it["kind"] == "folder" and it["id"] in dissolve_ids)]

    for it in items:
        if it["kind"] == "folder" and it["id"] == target_folder_id:
            idx = len(it["app_ids"]) if target_index is None else max(0, min(len(it["app_ids"]), int(target_index)))
            it["app_ids"].insert(idx, app_id)
            break

    lay["home_items"] = items
    lay["zones"] = _zones_from_home_items(items)
    return _save_canvas_layout(prefs, lay)


def group_canvas_apps(
    prefs: dict[str, Any],
    source_app_id: str,
    target_app_id: str,
    *,
    source_folder_id: str | None = None,
    title: str | None = None,
    accent: str | None = None,
) -> tuple[dict[str, Any], str]:
    """Smartphone-style drag-app-onto-app grouping: creates a new folder at `target_app_id`'s slot."""
    cfg = normalize_shell_prefs(prefs)
    lay = dict(cfg["shell_canvas_layout"])
    if (
        source_app_id not in GEM_APP_BY_ID
        or target_app_id not in GEM_APP_BY_ID
        or source_app_id == target_app_id
    ):
        return lay, ""

    items = _clone_home_items(lay)

    # If target is already inside a folder (and not standalone), simply add source into that folder.
    target_standalone_idx = next(
        (i for i, it in enumerate(items) if it["kind"] == "app" and it["app_id"] == target_app_id),
        None,
    )
    if target_standalone_idx is None:
        host_fid = next(
            (it["id"] for it in items if it["kind"] == "folder" and target_app_id in it["app_ids"]),
            "",
        )
        if host_fid:
            new_lay = add_app_to_folder(
                prefs,
                source_app_id,
                host_fid,
                source_folder_id=source_folder_id,
                remove_standalone=True,
                auto_dissolve_source=True,
            )
            return new_lay, host_fid

    # Remove source app from its origin (folder or standalone slot)
    if source_folder_id:
        for it in items:
            if it["kind"] == "folder" and it["id"] == source_folder_id and source_app_id in it["app_ids"]:
                it["app_ids"].remove(source_app_id)
        items = [it for it in items if not (it["kind"] == "folder" and it["id"] == source_folder_id and not it["app_ids"])]
    else:
        items = [it for it in items if not (it["kind"] == "app" and it["app_id"] == source_app_id)]

    # Re-locate target standalone index after source removal
    t_idx = next(
        (i for i, it in enumerate(items) if it["kind"] == "app" and it["app_id"] == target_app_id),
        None,
    )
    fid = _unique_folder_id(items, prefix="folder")
    ftitle, faccent = _default_group_title_and_accent(items, target_app_id, source_app_id, title=title, accent=accent)
    new_folder = {
        "kind": "folder",
        "id": fid,
        "title": ftitle,
        "accent": faccent,
        "app_ids": [target_app_id, source_app_id],
    }
    if t_idx is not None:
        items[t_idx] = new_folder
    else:
        items.append(new_folder)

    lay["home_items"] = items
    lay["zones"] = _zones_from_home_items(items)
    return _save_canvas_layout(prefs, lay), fid


def extract_app_from_folder(
    prefs: dict[str, Any],
    folder_id: str,
    app_id: str,
    *,
    target_index: int | None = None,
) -> dict[str, Any]:
    """Pull an app out of a folder onto the Canvas home grid as a standalone app tile (auto-dissolving if empty)."""
    cfg = normalize_shell_prefs(prefs)
    lay = dict(cfg["shell_canvas_layout"])
    if app_id not in GEM_APP_BY_ID:
        return lay
    items = _clone_home_items(lay)

    f_idx = next((i for i, it in enumerate(items) if it["kind"] == "folder" and it["id"] == folder_id), None)
    if f_idx is None:
        return lay
    folder = items[f_idx]
    if app_id in folder["app_ids"]:
        folder["app_ids"].remove(app_id)

    # Remove any duplicate standalone instance before placing
    items = [it for it in items if not (it["kind"] == "app" and it["app_id"] == app_id)]
    f_idx = next((i for i, it in enumerate(items) if it["kind"] == "folder" and it["id"] == folder_id), None)

    standalone_item = {"kind": "app", "app_id": app_id}
    if f_idx is not None and not items[f_idx]["app_ids"]:
        # Empty folder dissolves cleanly into the extracted standalone app
        if target_index is None:
            items[f_idx] = standalone_item
        else:
            items.pop(f_idx)
            ins = max(0, min(len(items), int(target_index)))
            items.insert(ins, standalone_item)
    else:
        if target_index is None:
            ins = (f_idx + 1) if f_idx is not None else len(items)
        else:
            ins = max(0, min(len(items), int(target_index)))
        items.insert(ins, standalone_item)

    lay["home_items"] = items
    lay["zones"] = _zones_from_home_items(items)
    return _save_canvas_layout(prefs, lay)


def ungroup_folder(prefs: dict[str, Any], folder_id: str) -> dict[str, Any]:
    """Dissolve a folder and expand all its apps out into standalone tiles right in place."""
    cfg = normalize_shell_prefs(prefs)
    lay = dict(cfg["shell_canvas_layout"])
    items = _clone_home_items(lay)
    f_idx = next((i for i, it in enumerate(items) if it["kind"] == "folder" and it["id"] == folder_id), None)
    if f_idx is None:
        return lay
    folder = items.pop(f_idx)
    existing_standalone = {it["app_id"] for it in items if it["kind"] == "app"}
    expanded = [
        {"kind": "app", "app_id": aid}
        for aid in folder["app_ids"]
        if aid in GEM_APP_BY_ID and aid not in existing_standalone
    ]
    if expanded:
        items[f_idx:f_idx] = expanded
    elif not items:
        items = _default_home_folders()
    lay["home_items"] = items
    lay["zones"] = _zones_from_home_items(items)
    return _save_canvas_layout(prefs, lay)


def add_standalone_home_app(
    prefs: dict[str, Any],
    app_id: str,
    *,
    target_index: int | None = None,
) -> dict[str, Any]:
    """Place or move a standalone app tile onto the Canvas Home grid."""
    cfg = normalize_shell_prefs(prefs)
    lay = dict(cfg["shell_canvas_layout"])
    if app_id not in GEM_APP_BY_ID:
        return lay
    items = _clone_home_items(lay)
    cur = next((i for i, it in enumerate(items) if it["kind"] == "app" and it["app_id"] == app_id), None)
    if cur is not None:
        items.pop(cur)
        if target_index is not None and target_index > cur:
            target_index -= 1
    ins = len(items) if target_index is None else max(0, min(len(items), int(target_index)))
    items.insert(ins, {"kind": "app", "app_id": app_id})
    lay["home_items"] = items
    lay["zones"] = _zones_from_home_items(items)
    return _save_canvas_layout(prefs, lay)


def remove_standalone_home_app(prefs: dict[str, Any], app_id: str) -> dict[str, Any]:
    """Remove a standalone app tile from the Canvas Home grid (retaining at least 1 item)."""
    cfg = normalize_shell_prefs(prefs)
    lay = dict(cfg["shell_canvas_layout"])
    items = _clone_home_items(lay)
    kept = [it for it in items if not (it["kind"] == "app" and it["app_id"] == app_id)]
    if kept:
        lay["home_items"] = kept
        lay["zones"] = _zones_from_home_items(kept)
    return _save_canvas_layout(prefs, lay)


def reorder_home_item(
    prefs: dict[str, Any],
    item_kind: str,
    item_key: str,
    target_index: int | None = None,
    *,
    delta: int | None = None,
) -> dict[str, Any]:
    """Reorder a folder or standalone app tile inside the Canvas Home grid."""
    cfg = normalize_shell_prefs(prefs)
    lay = dict(cfg["shell_canvas_layout"])
    items = _clone_home_items(lay)

    def _matches(it: Mapping[str, Any]) -> bool:
        if item_kind == "folder":
            return it.get("kind") == "folder" and str(it.get("id") or "") == item_key
        if item_kind == "app":
            return it.get("kind") == "app" and str(it.get("app_id") or "") == item_key
        return False

    cur = next((i for i, it in enumerate(items) if _matches(it)), None)
    if cur is None:
        return lay
    moved = items.pop(cur)
    if target_index is not None:
        nxt = max(0, min(len(items), int(target_index)))
    else:
        nxt = max(0, min(len(items), cur + int(delta or 0)))
    items.insert(nxt, moved)
    lay["home_items"] = items
    lay["zones"] = _zones_from_home_items(items)
    return _save_canvas_layout(prefs, lay)


def create_home_folder(
    prefs: dict[str, Any],
    title: str = "New Folder",
    accent: str = "blue",
    app_ids: Sequence[str] = (),
    *,
    target_index: int | None = None,
) -> tuple[dict[str, Any], str]:
    """Create a brand-new customizable App Folder on the Canvas Home grid."""
    cfg = normalize_shell_prefs(prefs)
    lay = dict(cfg["shell_canvas_layout"])
    items = _clone_home_items(lay)
    fid = _unique_folder_id(items, prefix="custom")
    acc = accent if accent in CANVAS_CARD_ACCENTS else "blue"
    clean_apps: list[str] = []
    for a in app_ids:
        sid = str(a or "").strip()
        if sid in GEM_APP_BY_ID and sid not in clean_apps:
            clean_apps.append(sid)
    folder = {
        "kind": "folder",
        "id": fid,
        "title": str(title or "New Folder").strip()[:28] or "New Folder",
        "accent": acc,
        "app_ids": clean_apps,
    }
    ins = len(items) if target_index is None else max(0, min(len(items), int(target_index)))
    items.insert(ins, folder)
    lay["home_items"] = items
    lay["zones"] = _zones_from_home_items(items)
    return _save_canvas_layout(prefs, lay), fid


def move_zone_app(
    prefs: dict[str, Any],
    app_id: str,
    target_zone_id: str,
    target_index: int | None = None,
    *,
    source_zone_id: str | None = None,
) -> dict[str, Any]:
    """Move or insert `app_id` into `target_zone_id` at `target_index`, removing from `source_zone_id` if given."""
    return add_app_to_folder(
        prefs,
        app_id,
        target_zone_id,
        target_index=target_index,
        source_folder_id=source_zone_id,
        remove_standalone=False,
        auto_dissolve_source=False,
    )


def remove_zone_app(prefs: dict[str, Any], zone_id: str, app_id: str) -> dict[str, Any]:
    """Remove an app from a specific Canvas folder / zone card."""
    cfg = normalize_shell_prefs(prefs)
    lay = dict(cfg["shell_canvas_layout"])
    items = _clone_home_items(lay)
    for it in items:
        if it["kind"] == "folder" and it["id"] == zone_id:
            it["app_ids"] = [a for a in it["app_ids"] if a != app_id]
    lay["home_items"] = items
    lay["zones"] = _zones_from_home_items(items)
    return _save_canvas_layout(prefs, lay)


def add_zone_card(
    prefs: dict[str, Any],
    title: str = "Workspace",
    accent: str = "blue",
    app_ids: Sequence[str] = (),
) -> dict[str, Any]:
    """Add a new customizable folder / card to the Canvas Home."""
    lay, _fid = create_home_folder(prefs, title=title, accent=accent, app_ids=app_ids)
    return lay


def update_zone_card(
    prefs: dict[str, Any],
    zone_id: str,
    *,
    title: str | None = None,
    accent: str | None = None,
) -> dict[str, Any]:
    """Rename or recolor a Canvas folder / zone card."""
    cfg = normalize_shell_prefs(prefs)
    lay = dict(cfg["shell_canvas_layout"])
    items = _clone_home_items(lay)
    for it in items:
        if it["kind"] == "folder" and it["id"] == zone_id:
            if title is not None and str(title).strip():
                it["title"] = str(title).strip()[:28]
            if accent is not None and accent in CANVAS_CARD_ACCENTS:
                it["accent"] = accent
    lay["home_items"] = items
    lay["zones"] = _zones_from_home_items(items)
    return _save_canvas_layout(prefs, lay)


def remove_zone_card(prefs: dict[str, Any], zone_id: str) -> dict[str, Any]:
    """Delete a Canvas folder / zone card (retaining at least 1 item if all would be deleted)."""
    cfg = normalize_shell_prefs(prefs)
    lay = dict(cfg["shell_canvas_layout"])
    items = _clone_home_items(lay)
    kept = [it for it in items if not (it["kind"] == "folder" and it["id"] == zone_id)]
    if kept:
        lay["home_items"] = kept
        lay["zones"] = _zones_from_home_items(kept)
    return _save_canvas_layout(prefs, lay)


def reorder_zone_card(prefs: dict[str, Any], zone_id: str, delta: int | None = None, *, target_index: int | None = None) -> dict[str, Any]:
    """Move a Canvas folder / zone card left/right or directly to `target_index`."""
    return reorder_home_item(prefs, "folder", zone_id, target_index=target_index, delta=delta)


def reorder_quick_dock_app(
    prefs: dict[str, Any],
    app_id: str,
    target_index: int | None = None,
    *,
    delta: int | None = None,
) -> dict[str, Any]:
    """Move or insert an app inside the bottom Quick Dock."""
    cfg = normalize_shell_prefs(prefs)
    lay = dict(cfg["shell_canvas_layout"])
    dock = list(lay["quick_dock_ids"])
    if app_id not in GEM_APP_BY_ID:
        return lay
    if app_id in dock:
        cur = dock.index(app_id)
        dock.pop(cur)
        if target_index is not None:
            nxt = max(0, min(len(dock), int(target_index)))
        else:
            nxt = max(0, min(len(dock), cur + int(delta or 0)))
        dock.insert(nxt, app_id)
    else:
        nxt = len(dock) if target_index is None else max(0, min(len(dock), int(target_index)))
        dock.insert(nxt, app_id)
    lay["quick_dock_ids"] = dock
    return _save_canvas_layout(prefs, lay)


def toggle_quick_dock_app(prefs: dict[str, Any], app_id: str) -> dict[str, Any]:
    """Add or remove an app from the bottom Quick Dock."""
    cfg = normalize_shell_prefs(prefs)
    lay = dict(cfg["shell_canvas_layout"])
    dock = list(lay["quick_dock_ids"])
    if app_id in dock:
        dock.remove(app_id)
    elif app_id in GEM_APP_BY_ID:
        dock.append(app_id)
    lay["quick_dock_ids"] = dock
    return _save_canvas_layout(prefs, lay)


def reorder_canvas_icon(prefs: dict[str, Any], app_id: str, target_index: int | None = None, *, delta: int | None = None) -> list[str]:
    """Reorder an app tile on the Icon Grid Canvas."""
    cfg = normalize_shell_prefs(prefs)
    icons = list(cfg["shell_canvas_icons"])
    if app_id not in icons:
        return icons
    cur = icons.index(app_id)
    icons.pop(cur)
    if target_index is not None:
        nxt = max(0, min(len(icons), int(target_index)))
    else:
        nxt = max(0, min(len(icons), cur + int(delta or 0)))
    icons.insert(nxt, app_id)
    prefs["shell_dock_schema"] = SHELL_PREFS_SCHEMA
    prefs["shell_canvas_icons"] = icons
    return icons


def set_canvas_tile_position(prefs: dict[str, Any], app_id: str, x: int, y: int, *, snap: int | None = None) -> dict[str, Any]:
    """Persist a freeform (x, y) position for a Canvas tile (optional grid snap)."""
    cfg = normalize_shell_prefs(prefs)
    lay = dict(cfg["shell_canvas_layout"])
    pos = dict(lay["tile_positions"])
    if app_id in GEM_APP_BY_ID:
        grid = int(lay["snap_grid"]) if snap is None else max(1, int(snap))
        sx = max(0, int(round(x / float(grid)) * grid)) if grid > 1 else max(0, int(x))
        sy = max(0, int(round(y / float(grid)) * grid)) if grid > 1 else max(0, int(y))
        pos[app_id] = [sx, sy]
    lay["tile_positions"] = pos
    return _save_canvas_layout(prefs, lay)


def set_app_custom_label(prefs: dict[str, Any], app_id: str, label: str | None) -> dict[str, Any]:
    """Set or clear a custom display label for any app on the Canvas and Quick Dock."""
    cfg = normalize_shell_prefs(prefs)
    lay = dict(cfg["shell_canvas_layout"])
    lbls = dict(lay["app_labels"])
    clean = str(label or "").strip()[:28]
    if app_id in GEM_APP_BY_ID:
        if clean:
            lbls[app_id] = clean
        else:
            lbls.pop(app_id, None)
    lay["app_labels"] = lbls
    return _save_canvas_layout(prefs, lay)


def set_canvas_style(prefs: dict[str, Any], **kwargs: Any) -> dict[str, Any]:
    """Update mode, bg_color, bg_image, bg_dim, pattern, icon_size, show_quick_dock, or snap_grid."""
    cfg = normalize_shell_prefs(prefs)
    lay = dict(cfg["shell_canvas_layout"])
    for key in ("mode", "bg_color", "bg_image", "bg_dim", "pattern", "icon_size", "show_quick_dock", "snap_grid"):
        if key in kwargs and kwargs[key] is not None:
            lay[key] = kwargs[key]
    if "mode" in kwargs and kwargs["mode"] is not None:
        m = str(kwargs["mode"]).strip().lower()
        if m == "cards":
            lay["cards_explicit"] = True
        elif m == "folders":
            lay["cards_explicit"] = False
    return _save_canvas_layout(prefs, lay)


def reset_canvas_layout(prefs: dict[str, Any]) -> dict[str, Any]:
    """Restore the editable Canvas & Quick Dock layout back to clean defaults."""
    prefs["shell_canvas_backdrop"] = DEFAULT_CANVAS_BACKDROP
    return _save_canvas_layout(prefs, default_canvas_layout())


def normalize_shell_prefs(prefs: Mapping[str, Any] | None) -> dict[str, Any]:
    """Return validated Top Bar, Canvas desktop, & Overview preferences (pure Python)."""
    raw = dict(prefs or {})
    schema = int(raw.get("shell_dock_schema") or 0)
    raw_pins = raw.get("shell_dock_pins")
    pins: list[str] = []
    if isinstance(raw_pins, (list, tuple)) and schema >= 3:
        for item in raw_pins:
            sid = str(item or "").strip()
            if sid in GEM_APP_BY_ID and sid not in pins:
                pins.append(sid)
    else:
        pins = list(DEFAULT_DOCK_PINS)

    raw_canvas = raw.get("shell_canvas_icons")
    canvas_icons: list[str] = []
    if isinstance(raw_canvas, (list, tuple)) and schema >= SHELL_PREFS_SCHEMA:
        for item in raw_canvas:
            sid = str(item or "").strip()
            if sid in GEM_APP_BY_ID and sid not in canvas_icons:
                canvas_icons.append(sid)
    else:
        canvas_icons = list(DEFAULT_CANVAS_ICONS)

    dock_visible = bool(raw.get("shell_dock_visible", True))
    show_ws = bool(raw.get("shell_show_workspace_strip", True))
    show_topbar_clock = bool(raw.get("shell_show_topbar_clock", False))
    raw_clk_fmt = str(raw.get("shell_clock_format") or "auto").strip().lower()
    clock_format = raw_clk_fmt if raw_clk_fmt in ("auto", "24h", "12h") else "auto"
    icon_pack = normalize_icon_pack_id(raw.get("shell_icon_pack"))
    canvas_backdrop = normalize_canvas_backdrop_id(raw.get("shell_canvas_backdrop"))
    raw_looks = raw.get("shell_app_looks")
    app_looks: dict[str, str] = {}
    if isinstance(raw_looks, Mapping):
        for aid_k, val_v in raw_looks.items():
            sid = str(aid_k or "").strip()
            if sid not in GEM_APP_BY_ID:
                continue
            ov = normalize_app_look_override(val_v)
            if ov is not None:
                app_looks[sid] = ov
    graph_prefs = normalize_graph_prefs(raw.get("shell_graph_prefs"))
    wordchart_prefs = normalize_wordchart_prefs(raw.get("shell_wordchart_prefs"))
    deck_prefs = normalize_deck_prefs(raw.get("shell_deck_prefs"))
    canvas_layout = normalize_canvas_layout(raw.get("shell_canvas_layout"))
    return {
        "shell_dock_schema": SHELL_PREFS_SCHEMA,
        "shell_dock_pins": pins,
        "shell_canvas_icons": canvas_icons,
        "shell_dock_visible": dock_visible,
        "shell_show_workspace_strip": show_ws,
        "shell_show_topbar_clock": show_topbar_clock,
        "shell_clock_format": clock_format,
        "shell_icon_pack": icon_pack,
        "shell_app_looks": app_looks,
        "shell_canvas_backdrop": canvas_backdrop,
        "shell_canvas_layout": canvas_layout,
        "shell_graph_prefs": graph_prefs,
        "shell_wordchart_prefs": wordchart_prefs,
        "shell_deck_prefs": deck_prefs,
    }


def update_deck_prefs(prefs: dict[str, Any], **kwargs: Any) -> dict[str, Any]:
    """Merge and validate Presentation Deck & Output preferences into ``prefs``."""
    cfg = normalize_shell_prefs(prefs)
    merged = dict(cfg["shell_deck_prefs"])
    merged.update(kwargs)
    clean = normalize_deck_prefs(merged)
    prefs["shell_dock_schema"] = SHELL_PREFS_SCHEMA
    prefs["shell_deck_prefs"] = clean
    return clean


def update_wordchart_prefs(prefs: dict[str, Any], **kwargs: Any) -> dict[str, Any]:
    """Merge and validate Wordchart Studio preferences into ``prefs``."""
    cfg = normalize_shell_prefs(prefs)
    merged = dict(cfg["shell_wordchart_prefs"])
    merged.update(kwargs)
    clean = normalize_wordchart_prefs(merged)
    prefs["shell_dock_schema"] = SHELL_PREFS_SCHEMA
    prefs["shell_wordchart_prefs"] = clean
    return clean


def set_preferred_graph(prefs: dict[str, Any], graph_type: str) -> dict[str, Any]:
    """Persist the user's preferred default Graph Gallery type."""
    return update_graph_prefs(prefs, graph_type=graph_type)


def update_graph_prefs(prefs: dict[str, Any], **kwargs: Any) -> dict[str, Any]:
    """Merge and validate Graph Gallery preferences into ``prefs``."""
    cfg = normalize_shell_prefs(prefs)
    merged = dict(cfg["shell_graph_prefs"])
    merged.update(kwargs)
    clean = normalize_graph_prefs(merged)
    prefs["shell_dock_schema"] = SHELL_PREFS_SCHEMA
    prefs["shell_graph_prefs"] = clean
    return clean


def set_icon_pack(prefs: dict[str, Any], pack_id: str) -> str:
    """Persist a validated built-in global App Look pack ID."""
    pid = normalize_icon_pack_id(pack_id)
    prefs["shell_dock_schema"] = SHELL_PREFS_SCHEMA
    prefs["shell_icon_pack"] = pid
    return pid


def set_app_look_override(prefs: dict[str, Any], app_id: str, look_value: str | None) -> dict[str, str]:
    """Set or clear a per-app look override (pack ID or ``file:/abs/path``)."""
    cfg = normalize_shell_prefs(prefs)
    looks = dict(cfg["shell_app_looks"])
    if app_id in GEM_APP_BY_ID:
        ov = normalize_app_look_override(look_value)
        if ov is None:
            looks.pop(app_id, None)
        else:
            looks[app_id] = ov
    prefs["shell_dock_schema"] = SHELL_PREFS_SCHEMA
    prefs["shell_app_looks"] = looks
    return looks


def clear_app_look_overrides(prefs: dict[str, Any]) -> dict[str, str]:
    """Clear all per-app custom look overrides so every app follows the global pack."""
    prefs["shell_dock_schema"] = SHELL_PREFS_SCHEMA
    prefs["shell_app_looks"] = {}
    return {}


def set_canvas_backdrop(prefs: dict[str, Any], backdrop_id: str) -> str:
    """Persist a validated Canvas desktop backdrop ID."""
    bid = normalize_canvas_backdrop_id(backdrop_id)
    prefs["shell_dock_schema"] = SHELL_PREFS_SCHEMA
    prefs["shell_canvas_backdrop"] = bid
    return bid


def add_app_to_canvas(prefs: dict[str, Any], app_id: str) -> list[str]:
    """Place an app or setting icon onto the right-pane Canvas desktop (idempotent)."""
    cfg = normalize_shell_prefs(prefs)
    icons = list(cfg["shell_canvas_icons"])
    if app_id in GEM_APP_BY_ID and app_id not in icons:
        icons.append(app_id)
    prefs["shell_dock_schema"] = SHELL_PREFS_SCHEMA
    prefs["shell_canvas_icons"] = icons
    return icons


def remove_app_from_canvas(prefs: dict[str, Any], app_id: str) -> list[str]:
    """Remove an app or setting icon from the right-pane Canvas desktop."""
    cfg = normalize_shell_prefs(prefs)
    icons = [p for p in cfg["shell_canvas_icons"] if p != app_id]
    prefs["shell_dock_schema"] = SHELL_PREFS_SCHEMA
    prefs["shell_canvas_icons"] = icons
    return icons


def split_toolbar_pins(pins: Sequence[str]) -> tuple[list[str], list[str]]:
    """Split pinned IDs into (left_blue_pins, right_pink_and_settings_pins) preserving order."""
    left: list[str] = []
    right: list[str] = []
    for aid in pins:
        spec = GEM_APP_BY_ID.get(aid)
        if spec is None:
            continue
        if spec.accent == "blue":
            left.append(aid)
        else:
            right.append(aid)
    return left, right


def pin_app_to_dock(prefs: dict[str, Any], app_id: str) -> list[str]:
    """Pin an app or setting tile onto the Top Toolbar Dock (idempotent)."""
    cfg = normalize_shell_prefs(prefs)
    pins = list(cfg["shell_dock_pins"])
    if app_id in GEM_APP_BY_ID and app_id not in pins:
        pins.append(app_id)
    prefs["shell_dock_schema"] = SHELL_PREFS_SCHEMA
    prefs["shell_dock_pins"] = pins
    return pins


def unpin_app_from_dock(prefs: dict[str, Any], app_id: str) -> list[str]:
    """Remove an app or setting tile from the Top Toolbar Dock."""
    cfg = normalize_shell_prefs(prefs)
    pins = [p for p in cfg["shell_dock_pins"] if p != app_id]
    prefs["shell_dock_schema"] = SHELL_PREFS_SCHEMA
    prefs["shell_dock_pins"] = pins
    return pins


def move_dock_pin(prefs: dict[str, Any], app_id: str, delta: int) -> list[str]:
    """Shift a pinned tile left (`delta=-1`) or right (`delta=+1`) within its toolbar wing."""
    cfg = normalize_shell_prefs(prefs)
    pins = list(cfg["shell_dock_pins"])
    if app_id not in pins:
        return pins
    spec = GEM_APP_BY_ID[app_id]
    is_blue = spec.accent == "blue"
    wing_indices = [i for i, aid in enumerate(pins) if (GEM_APP_BY_ID[aid].accent == "blue") == is_blue]
    pos_in_wing = wing_indices.index(pins.index(app_id))
    nxt_pos = max(0, min(len(wing_indices) - 1, pos_in_wing + int(delta)))
    if nxt_pos != pos_in_wing:
        a, b = wing_indices[pos_in_wing], wing_indices[nxt_pos]
        pins[a], pins[b] = pins[b], pins[a]
    prefs["shell_dock_schema"] = SHELL_PREFS_SCHEMA
    prefs["shell_dock_pins"] = pins
    return pins


def parse_gem_form_alert(def_button: int, spec: str) -> dict[str, Any]:
    """Parse & validate Balma & Fitler (1986) bounded form_alert grammar.

    Format: `[icon 0..3][<=5 lines x <=40 chars separated by '|'][<=3 buttons separated by '|']`.
    Mirrors zero-heap C99 `dri_aes_parse_form_alert()` with identical Miller bounds.
    """
    s = str(spec or "")
    parts: list[str] = []
    pos = 0
    for _ in range(3):
        if pos >= len(s) or s[pos] != "[":
            raise ValueError(f"Malformed form_alert spec: {spec!r}")
        end = s.find("]", pos + 1)
        if end < 0:
            raise ValueError(f"Unclosed bracket in form_alert spec: {spec!r}")
        parts.append(s[pos + 1 : end])
        pos = end + 1
    if len(parts[0]) != 1 or parts[0] not in "0123":
        raise ValueError(f"form_alert icon must be 0..3, got {parts[0]!r}")
    icon_id = int(parts[0])
    icon_names = ("NONE", "NOTE", "WAIT", "STOP")
    lines = parts[1].split("|") if parts[1] else []
    buttons = parts[2].split("|") if parts[2] else []
    if not (1 <= len(lines) <= 5):
        raise ValueError(f"form_alert line count {len(lines)} outside Miller bound 1..5")
    if any(len(ln) > 40 for ln in lines):
        raise ValueError("form_alert line exceeds 40-char width bound")
    if not (1 <= len(buttons) <= 3):
        raise ValueError(f"form_alert button count {len(buttons)} outside Miller bound 1..3")
    if any(len(b) > 20 for b in buttons):
        raise ValueError("form_alert button label exceeds 20-char bound")
    if not (0 <= int(def_button) <= len(buttons)):
        raise ValueError(f"form_alert default button {def_button} out of range 0..{len(buttons)}")
    return {
        "icon_id": icon_id,
        "icon": icon_names[icon_id],
        "lines": lines,
        "buttons": buttons,
        "default_button": int(def_button),
        "advisory_only": True,
    }


def filter_app_catalog(query: str, *, page: int | None = None) -> list[GemAppSpec]:
    """Filter GEM_APP_CATALOG + hot-reloaded dynamic apps by search query or page."""
    all_specs = list(GEM_APP_BY_ID.values())
    q = str(query or "").strip().lower()
    if not q:
        if page is None:
            return all_specs
        return [s for s in all_specs if s.page == int(page)]
    terms = [t for t in q.split() if t]
    scored: list[tuple[int, int, GemAppSpec]] = []
    for idx, spec in enumerate(all_specs):
        lbl = spec.label.lower()
        sid = spec.id.lower()
        blob = " ".join((lbl, sid, spec.description.lower(), " ".join(spec.keywords)))
        if not all(t in blob for t in terms):
            continue
        if lbl.startswith(q) or sid.startswith(q):
            rank = 0
        elif any(k.startswith(q) for k in spec.keywords):
            rank = 1
        elif q in lbl:
            rank = 2
        else:
            rank = 3
        scored.append((rank, idx, spec))
    scored.sort(key=lambda t: (t[0], t[1]))
    return [t[2] for t in scored]


@dataclass
class GemWorkspace:
    """State snapshot for one horizontal GNOME-style Dynamic Workspace."""

    ws_id: int
    page: str = "canvas"
    dash_subpage: str = "overview"
    settings_cat: str = "wifi"
    chip_filter: str = "by_model"
    layout_mode: str = "bp_right"
    selected_seq: int | None = None
    terminal_tab_idx: int = 0
    active_app_id: str = ""
    is_empty: bool = False
    thumbnail: Any = None


class GemWorkspaceManager:
    """GNOME Dynamic Workspaces state machine (pure Python, zero GTK required).

    Invariants:
      1. There is always at least one populated workspace (`not is_empty`).
      2. There is always strictly one trailing empty workspace (`is_empty=True`) at index `-1`.
      3. Assigning/opening an app on the trailing empty workspace turns it active and
         automatically appends a fresh empty workspace to the right.
      4. Closing a populated workspace collapses it and keeps `active_index` valid.
    """

    def __init__(self) -> None:
        self._next_id = 1
        ws1 = self._new_ws(page="canvas", active_app_id="", is_empty=False)
        ws2 = self._new_ws(page="", active_app_id="", is_empty=True)
        self.workspaces: list[GemWorkspace] = [ws1, ws2]
        self.active_index: int = 0

    def _new_ws(self, *, page: str, active_app_id: str, is_empty: bool) -> GemWorkspace:
        ws = GemWorkspace(
            ws_id=self._next_id,
            page=page,
            active_app_id=active_app_id,
            is_empty=is_empty,
        )
        self._next_id += 1
        return ws

    def _ensure_invariants(self) -> None:
        # Remove any interior empty workspaces (only trailing empty workspace persists)
        populated = [w for w in self.workspaces if not w.is_empty]
        if not populated:
            populated = [self._new_ws(page="live", active_app_id="live", is_empty=False)]
        # Preserve an existing trailing empty workspace object if present
        trailing = self.workspaces[-1] if (self.workspaces and self.workspaces[-1].is_empty) else self._new_ws(
            page="", active_app_id="", is_empty=True
        )
        trailing.is_empty = True
        trailing.page = ""
        trailing.active_app_id = ""
        trailing.thumbnail = None
        self.workspaces = populated + [trailing]
        self.active_index = max(0, min(self.active_index, len(self.workspaces) - 1))

    @property
    def active(self) -> GemWorkspace:
        return self.workspaces[self.active_index]

    def populated_count(self) -> int:
        return sum(1 for w in self.workspaces if not w.is_empty)

    def open_app_ids(self) -> set[str]:
        return {w.active_app_id for w in self.workspaces if not w.is_empty and w.active_app_id}

    def activate_workspace(self, index: int) -> GemWorkspace:
        self.active_index = max(0, min(int(index), len(self.workspaces) - 1))
        return self.active

    def step_workspace(self, delta: int) -> GemWorkspace:
        # Allow stepping across all populated workspaces (and into trailing empty if delta > 0)
        nxt = max(0, min(len(self.workspaces) - 1, self.active_index + int(delta)))
        self.active_index = nxt
        return self.active

    def assign_app(
        self,
        app_id: str,
        page: str,
        *,
        dash_subpage: str = "overview",
        settings_cat: str = "wifi",
        workspace_index: int | None = None,
    ) -> GemWorkspace:
        idx = self.active_index if workspace_index is None else max(0, min(int(workspace_index), len(self.workspaces) - 1))
        self.active_index = idx
        ws = self.workspaces[idx]
        was_empty = ws.is_empty
        ws.is_empty = False
        ws.active_app_id = str(app_id or "live")
        ws.page = str(page or "live")
        ws.dash_subpage = str(dash_subpage or "overview")
        ws.settings_cat = str(settings_cat or "wifi")
        if was_empty:
            self.workspaces.append(self._new_ws(page="", active_app_id="", is_empty=True))
        self._ensure_invariants()
        return self.workspaces[self.active_index]

    def create_new_workspace(
        self,
        *,
        page: str = "canvas",
        active_app_id: str = "",
        dash_subpage: str = "overview",
        settings_cat: str = "dock",
        terminal_tab_idx: int = 0,
    ) -> GemWorkspace:
        """Promote the trailing empty slot into a live populated workspace and append a new trailing slot."""
        self._ensure_invariants()
        trailing_idx = len(self.workspaces) - 1
        ws = self.workspaces[trailing_idx]
        ws.is_empty = False
        ws.page = str(page or "canvas")
        ws.active_app_id = str(active_app_id or "")
        ws.dash_subpage = str(dash_subpage or "overview")
        ws.settings_cat = str(settings_cat or "dock")
        ws.terminal_tab_idx = int(terminal_tab_idx)
        self.active_index = trailing_idx
        self.workspaces.append(self._new_ws(page="", active_app_id="", is_empty=True))
        self._ensure_invariants()
        return self.workspaces[self.active_index]

    def open_on_new_workspace(
        self,
        app_id: str,
        page: str,
        *,
        dash_subpage: str = "overview",
        settings_cat: str = "dock",
    ) -> GemWorkspace:
        self._ensure_invariants()
        trailing_idx = len(self.workspaces) - 1
        return self.assign_app(
            app_id,
            page,
            dash_subpage=dash_subpage,
            settings_cat=settings_cat,
            workspace_index=trailing_idx,
        )

    def close_workspace(self, index: int) -> GemWorkspace:
        idx = int(index)
        if idx < 0 or idx >= len(self.workspaces):
            return self.active
        if self.workspaces[idx].is_empty or self.populated_count() <= 1:
            return self.active
        self.workspaces.pop(idx)
        if self.active_index >= idx:
            self.active_index = max(0, self.active_index - 1)
        self._ensure_invariants()
        if self.active.is_empty:
            self.active_index = max(0, len(self.workspaces) - 2)
        return self.active


# ---------------------------------------------------------------------------
# Pure-Cairo Crisp Vector Squircle Icon Renderer (GEM Blue / Black / Pink)
# ---------------------------------------------------------------------------

def _rounded_rect(cr: cairo.Context, x: float, y: float, w: float, h: float, r: float) -> None:
    r = max(0.0, min(r, w * 0.5, h * 0.5))
    cr.new_sub_path()
    cr.arc(x + w - r, y + r, r, -math.pi / 2, 0)
    cr.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
    cr.arc(x + r, y + h - r, r, math.pi / 2, math.pi)
    cr.arc(x + r, y + r, r, math.pi, 3 * math.pi / 2)
    cr.close_path()


FOLDER_ACCENT_RGB: dict[str, tuple[float, float, float]] = {
    "blue": (0.376, 0.647, 0.980),
    "slate": (0.710, 0.750, 0.830),
    "pink": (0.957, 0.447, 0.714),
    "cyan": (0.133, 0.827, 0.933),
    "emerald": (0.204, 0.827, 0.600),
    "amber": (0.984, 0.749, 0.141),
}


def render_app_folder_surface(
    app_ids: Sequence[str],
    accent: str = "blue",
    size: int = 88,
    scale: int = 1,
    *,
    pack_id: str | None = None,
    app_looks: Mapping[str, str] | None = None,
    highlight: bool = False,
) -> cairo.ImageSurface:
    """Render a crisp mobile-style frosted Obsidian App Folder squircle with 2x2 or 3x3 mini-icon previews."""
    sc = max(1, int(scale))
    px = max(48, int(size))
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, px * sc, px * sc)
    surf.set_device_scale(float(sc), float(sc))
    cr = cairo.Context(surf)
    cr.set_antialias(cairo.ANTIALIAS_BEST)

    ar, ag, ab = FOLDER_ACCENT_RGB.get(str(accent or "blue").lower(), FOLDER_ACCENT_RGB["blue"])
    pad = 1.5
    box = float(px) - 2.0 * pad
    rad = box * 0.24

    # Frosted dark glass squircle body
    _rounded_rect(cr, pad, pad, box, box, rad)
    grad = cairo.LinearGradient(0.0, pad, 0.0, pad + box)
    if highlight:
        grad.add_color_stop_rgba(0.0, 0.18 + ar * 0.16, 0.20 + ag * 0.16, 0.26 + ab * 0.16, 0.92)
        grad.add_color_stop_rgba(1.0, 0.09 + ar * 0.08, 0.10 + ag * 0.08, 0.14 + ab * 0.08, 0.94)
    else:
        grad.add_color_stop_rgba(0.0, 0.165, 0.180, 0.220, 0.84)
        grad.add_color_stop_rgba(1.0, 0.090, 0.100, 0.130, 0.90)
    cr.set_source(grad)
    cr.fill_preserve()

    # Subtle inner specular sheen
    cr.save()
    cr.clip()
    cr.set_source_rgba(1.0, 1.0, 1.0, 0.10 if not highlight else 0.16)
    cr.rectangle(pad, pad, box, box * 0.42)
    cr.fill()
    # Accent gleam bar along the top edge
    cr.set_source_rgba(ar, ag, ab, 0.78 if not highlight else 0.96)
    cr.rectangle(pad + rad * 0.45, pad, box - rad * 0.90, 2.0)
    cr.fill()
    cr.restore()

    # Outer accent-tinted hairline border
    _rounded_rect(cr, pad, pad, box, box, rad)
    cr.set_line_width(1.6 if highlight else 1.2)
    cr.set_source_rgba(ar, ag, ab, 0.90 if highlight else 0.42)
    cr.stroke()

    valid_ids = [aid for aid in app_ids if aid in GEM_APP_BY_ID]
    count = len(valid_ids)
    if count == 0:
        # Clean empty-folder "+" invitation glyph
        cx = px * 0.5
        cy = px * 0.5
        arm = box * 0.17
        cr.set_source_rgba(0.88, 0.92, 0.98, 0.42)
        cr.set_line_width(2.2)
        cr.set_line_cap(cairo.LINE_CAP_ROUND)
        cr.move_to(cx - arm, cy)
        cr.line_to(cx + arm, cy)
        cr.move_to(cx, cy - arm)
        cr.line_to(cx, cy + arm)
        cr.stroke()
        return surf

    cols = 2 if count <= 4 else 3
    inner_pad = max(6.5, box * (0.105 if cols == 2 else 0.090))
    gap = max(3.5, box * (0.068 if cols == 2 else 0.045))
    cell_f = (box - 2.0 * inner_pad - (cols - 1) * gap) / float(cols)
    cell = max(12, int(math.floor(cell_f)))
    total_grid = cols * cell + (cols - 1) * gap
    ox = pad + (box - total_grid) * 0.5
    oy = pad + (box - total_grid) * 0.5

    max_slots = cols * cols
    overflow = count - (max_slots - 1) if count > max_slots else 0
    show_ids = valid_ids[: (max_slots - 1 if overflow > 0 else max_slots)]

    for idx, aid in enumerate(show_ids):
        spec = GEM_APP_BY_ID[aid]
        row = idx // cols
        col = idx % cols
        ix = ox + col * (cell + gap)
        iy = oy + row * (cell + gap)
        mini = render_app_icon_surface(
            spec.id,
            spec.accent,
            size=cell,
            scale=sc,
            pack_id=pack_id,
            app_looks=app_looks,
        )
        cr.save()
        cr.translate(ix, iy)
        cr.set_source_surface(mini, 0.0, 0.0)
        cr.paint()
        cr.restore()

    if overflow > 0:
        row = (max_slots - 1) // cols
        col = (max_slots - 1) % cols
        ix = ox + col * (cell + gap)
        iy = oy + row * (cell + gap)
        _rounded_rect(cr, ix, iy, float(cell), float(cell), float(cell) * 0.24)
        cr.set_source_rgba(ar, ag, ab, 0.22)
        cr.fill_preserve()
        cr.set_line_width(1.0)
        cr.set_source_rgba(ar, ag, ab, 0.55)
        cr.stroke()
        cr.select_font_face("Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
        cr.set_font_size(max(8.5, cell * 0.44))
        txt = f"+{overflow}"
        ext = cr.text_extents(txt)
        cr.set_source_rgba(0.95, 0.97, 1.0, 0.92)
        cr.move_to(ix + (cell - ext.width) * 0.5 - ext.x_bearing, iy + (cell - ext.height) * 0.5 - ext.y_bearing)
        cr.show_text(txt)

    return surf


def render_app_icon_surface(
    app_id: str,
    accent: str = "blue",
    size: int = 54,
    scale: int = 1,
    *,
    pack_id: str | None = None,
    app_looks: Mapping[str, str] | None = None,
) -> cairo.ImageSurface:
    """Render a crisp vector app icon in the user's selected App Look (or per-app override)."""
    return render_packed_app_icon(
        app_id,
        accent,
        size=size,
        scale=scale,
        pack_id=pack_id,
        app_looks=app_looks,
    )


def render_show_apps_logo_surface(size: int = 34, scale: int = 1, active: bool = False) -> cairo.ImageSurface:
    """Render the canonical 3-bar GEM Logo squircle (retained for icon compatibility)."""
    sc = max(1, int(scale))
    px = max(16, int(size))
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, px * sc, px * sc)
    surf.set_device_scale(float(sc), float(sc))
    cr = cairo.Context(surf)
    cr.set_antialias(cairo.ANTIALIAS_BEST)

    pad = max(1.0, px * 0.04)
    box = px - 2.0 * pad
    rad = box * 0.22

    _rounded_rect(cr, pad, pad, box, box, rad)
    cr.set_source_rgba(0.08, 0.09, 0.12, 0.96)
    cr.fill_preserve()
    cr.set_line_width(max(1.0, px * 0.036))
    if active:
        cr.set_source_rgba(0.93, 0.28, 0.60, 0.92)
    else:
        cr.set_source_rgba(0.42, 0.48, 0.60, 0.55)
    cr.stroke()

    inner = box * 0.64
    bx0 = (px - inner) * 0.5
    by0 = (px - inner) * 0.5
    gap = max(1.5, inner * 0.14)
    bw = (inner - 2.0 * gap) / 3.0
    br = max(1.2, bw * 0.34)
    bars = (
        (0.114, 0.306, 0.847, None),
        (0.067, 0.094, 0.153, (0.65, 0.70, 0.80, 0.55)),
        (0.925, 0.282, 0.600, None),
    )
    for idx, (r, g, b, stroke_rgba) in enumerate(bars):
        x = bx0 + idx * (bw + gap)
        _rounded_rect(cr, x, by0, bw, inner, br)
        cr.set_source_rgb(r, g, b)
        cr.fill_preserve() if stroke_rgba else cr.fill()
        if stroke_rgba:
            cr.set_line_width(max(0.8, px * 0.025))
            cr.set_source_rgba(*stroke_rgba)
            cr.stroke()
    return surf


# ---------------------------------------------------------------------------
# GTK3 Shell Components (Imported Lazily Only When GTK Is Active)
# ---------------------------------------------------------------------------

def _import_gtk():
    import gi

    gi.require_version("Gtk", "3.0")
    gi.require_version("Gdk", "3.0")
    gi.require_version("Pango", "1.0")
    from gi.repository import Gdk, GLib, Gtk, Pango

    return Gtk, Gdk, GLib, Pango


def _make_popover_menu_btn(label: str, on_click: Callable[[], None]) -> Any:
    Gtk, _, _, _ = _import_gtk()
    btn = Gtk.Button(label=label)
    btn.set_relief(Gtk.ReliefStyle.NONE)
    btn.set_can_focus(False)
    child = btn.get_child()
    if isinstance(child, Gtk.Label):
        child.set_xalign(0.0)
    btn.get_style_context().add_class("gem-os-menu-btn")
    btn.connect("clicked", lambda *_: on_click())
    return btn


def _symbolic_icon(icon_name: str, size: int = 16) -> Any:
    Gtk, _, _, _ = _import_gtk()
    img = Gtk.Image.new_from_icon_name(icon_name, Gtk.IconSize.MENU)
    img.set_pixel_size(int(size))
    return img


def _track_popover(open_popovers: list[Any], pop: Any) -> Any:
    """Track an open Gtk.Popover and auto-remove/destroy it on 'closed' to prevent GObject leaks."""
    open_popovers.append(pop)

    def _on_closed(p: Any) -> None:
        try:
            if p in open_popovers:
                open_popovers.remove(p)
        except Exception:
            pass
        try:
            p.destroy()
        except Exception:
            pass

    try:
        pop.connect("closed", _on_closed)
    except Exception:
        pass
    return pop


def _close_tracked_popovers(open_popovers: list[Any]) -> None:
    """Dismiss and destroy any tracked popovers cleanly on overlay close or widget destroy."""
    for p in list(open_popovers):
        try:
            p.popdown()
        except Exception:
            pass
        try:
            p.destroy()
        except Exception:
            pass
    open_popovers.clear()


def _open_app_look_popover(
    widget: Any,
    spec: GemAppSpec,
    *,
    global_pack: str,
    app_looks: Mapping[str, str],
    on_set_app_look: Callable[[str, str | None], None],
    on_choose_custom_icon: Callable[[str], None] | None,
    on_open_look_settings: Callable[[], None] | None,
    open_popovers: list[Any],
) -> None:
    """Open a clean popover allowing the user to customize a single app's look or custom image."""
    Gtk, _, _, _ = _import_gtk()
    pop = Gtk.Popover.new(widget)
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
    box.set_border_width(8)

    hdr = Gtk.Label(label=f"App Look: {spec.label}", xalign=0)
    hdr.get_style_context().add_class("gem-os-app-label")
    box.pack_start(hdr, False, False, 2)
    box.pack_start(Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL), False, False, 2)

    cur_ov = app_looks.get(spec.id)
    eff_pack, custom_path = resolve_app_look(spec.id, global_pack=global_pack, app_looks=app_looks)

    def _act(fn: Callable[[], None]) -> Callable[[], None]:
        def _run() -> None:
            pop.popdown()
            fn()
        return _run

    has_brand_logo = spec.id in BUILTIN_BRAND_ICON_FILES
    if has_brand_logo:
        global_lbl = "✓ Official Brand Logo (Default)" if cur_ov is None else "Official Brand Logo (Default)"
    else:
        global_lbl = f"✓ Follow Global ({GEM_ICON_PACK_BY_ID[normalize_icon_pack_id(global_pack)].short_label})" if cur_ov is None else f"Follow Global ({GEM_ICON_PACK_BY_ID[normalize_icon_pack_id(global_pack)].short_label})"
    box.pack_start(_make_popover_menu_btn(global_lbl, _act(lambda: on_set_app_look(spec.id, None))), False, False, 0)
    box.pack_start(Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL), False, False, 2)

    for pack in GEM_ICON_PACKS:
        mark = "✓ " if (cur_ov == pack.id or (cur_ov is None and not has_brand_logo and eff_pack == pack.id and not custom_path)) else "   "
        box.pack_start(
            _make_popover_menu_btn(f"{mark}{pack.label}", _act(lambda pid=pack.id: on_set_app_look(spec.id, pid))),
            False,
            False,
            0,
        )

    box.pack_start(Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL), False, False, 2)
    dr_lbl = Gtk.Label(label=f"Digital Research & Custom Icons ({len(DR_ICON_CATALOG)})", xalign=0)
    dr_lbl.set_opacity(0.75)
    box.pack_start(dr_lbl, False, False, 2)

    dr_search = Gtk.SearchEntry()
    dr_search.set_placeholder_text("Filter icons (draw, paint, atari, trash...)")
    box.pack_start(dr_search, False, False, 2)

    dr_sc = Gtk.ScrolledWindow()
    dr_sc.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
    dr_sc.set_size_request(280, 200)
    dr_grid = Gtk.FlowBox()
    dr_grid.set_selection_mode(Gtk.SelectionMode.NONE)
    dr_grid.set_max_children_per_line(6)
    dr_grid.set_min_children_per_line(6)
    dr_grid.set_column_spacing(4)
    dr_grid.set_row_spacing(4)
    dr_child_hay: dict[Any, str] = {}
    for slug, icon_label, _ip in DR_ICON_CATALOG:
        ov_val = f"{DR_ICON_PREFIX}{slug}"
        ib = Gtk.Button()
        ib.set_relief(Gtk.ReliefStyle.NONE)
        ib.get_style_context().add_class("gem-canvas-edit-btn")
        ib.set_tooltip_text(icon_label)
        isurf = render_packed_app_icon(spec.id, spec.accent, size=28, scale=2, app_looks={spec.id: ov_val})
        ib.add(Gtk.Image.new_from_surface(isurf))
        ib.connect("clicked", lambda _b, val=ov_val: (pop.popdown(), on_set_app_look(spec.id, val)))
        fbc = Gtk.FlowBoxChild()
        fbc.add(ib)
        dr_grid.add(fbc)
        dr_child_hay[fbc] = f"{slug} {icon_label}".lower()

    dr_grid.set_filter_func(
        lambda ch: (not (dr_search.get_text() or "").strip())
        or (dr_search.get_text().strip().lower() in dr_child_hay.get(ch, ""))
    )
    dr_search.connect("search-changed", lambda *_: dr_grid.invalidate_filter())
    dr_sc.add(dr_grid)
    box.pack_start(dr_sc, False, False, 2)

    if on_choose_custom_icon is not None:
        box.pack_start(Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL), False, False, 2)
        c_lbl = "✓ Choose Custom Image..." if custom_path else "Choose Custom Image..."
        box.pack_start(_make_popover_menu_btn(c_lbl, _act(lambda: on_choose_custom_icon(spec.id))), False, False, 0)

    if on_open_look_settings is not None:
        box.pack_start(_make_popover_menu_btn("All App Looks & Backdrops...", _act(on_open_look_settings)), False, False, 0)

    box.show_all()
    pop.add(box)
    _track_popover(open_popovers, pop)
    pop.popup()


class GemCanvasView:
    """Fully Editable Right-Pane Desktop Canvas: drag-and-drop apps, cards, Quick Dock, freeform XY, & custom backdrops."""

    def __init__(
        self,
        *,
        get_canvas_icons: Callable[[], list[str]],
        get_pins: Callable[[], list[str]],
        get_open_apps: Callable[[], set[str]],
        on_activate: Callable[[str], None],
        on_open_new_workspace: Callable[[str], None],
        on_popout: Callable[[str], None],
        on_toggle_pin: Callable[[str], bool],
        on_remove_from_canvas: Callable[[str], list[str]],
        on_clear_canvas: Callable[[], list[str]],
        on_open_show_apps: Callable[[], None],
        get_icon_pack: Callable[[], str] | None = None,
        get_app_looks: Callable[[], dict[str, str]] | None = None,
        get_canvas_backdrop: Callable[[], str] | None = None,
        on_set_icon_pack: Callable[[str], None] | None = None,
        on_set_app_look: Callable[[str, str | None], None] | None = None,
        on_choose_custom_icon: Callable[[str], None] | None = None,
        on_set_canvas_backdrop: Callable[[str], None] | None = None,
        on_open_look_settings: Callable[[], None] | None = None,
        on_open_aes_vdi_pt: Callable[[str], None] | None = None,
        get_canvas_layout: Callable[[], dict[str, Any]] | None = None,
        on_mutate_canvas_layout: Callable[[Callable[[dict[str, Any]], Any]], Any] | None = None,
        on_add_to_canvas: Callable[[str], list[str]] | None = None,
        on_reorder_canvas_icon: Callable[[str, int], list[str]] | None = None,
        get_hidden_apps: Callable[[], set[str]] | None = None,
        on_offload_app: Callable[[str], bool] | None = None,
    ) -> None:
        Gtk, Gdk, _, Pango = _import_gtk()
        self._Gtk = Gtk
        self._Gdk = Gdk
        self._Pango = Pango
        self._get_canvas_icons = get_canvas_icons
        self._get_pins = get_pins
        self._get_open_apps = get_open_apps
        self._on_activate = on_activate
        self._on_open_new_workspace = on_open_new_workspace
        self._on_popout = on_popout
        self._on_toggle_pin = on_toggle_pin
        self._on_remove_from_canvas = on_remove_from_canvas
        self._on_clear_canvas = on_clear_canvas
        self._on_open_show_apps = on_open_show_apps
        self._get_icon_pack = get_icon_pack or (lambda: DEFAULT_ICON_PACK)
        self._get_app_looks = get_app_looks or (lambda: {})
        self._get_canvas_backdrop = get_canvas_backdrop or (lambda: DEFAULT_CANVAS_BACKDROP)
        self._on_set_icon_pack = on_set_icon_pack
        self._on_set_app_look = on_set_app_look
        self._on_choose_custom_icon = on_choose_custom_icon
        self._on_set_canvas_backdrop = on_set_canvas_backdrop
        self._on_open_look_settings = on_open_look_settings
        self._on_open_aes_vdi_pt = on_open_aes_vdi_pt
        self._local_prefs_fallback: dict[str, Any] = {}
        self._get_canvas_layout_cb = get_canvas_layout
        self._on_mutate_canvas_layout_cb = on_mutate_canvas_layout
        self._on_add_to_canvas = on_add_to_canvas
        self._on_reorder_canvas_icon = on_reorder_canvas_icon
        self._get_hidden_apps = get_hidden_apps or (lambda: set())
        self._on_offload_app = on_offload_app

        self._theme: dict[str, Any] = {"ink": (0.93, 0.95, 0.98)}
        self._edit_mode: bool = False
        self._tile_widgets: dict[str, Any] = {}
        self._dock_widgets: dict[str, Any] = {}
        self._home_quick_widgets: dict[str, Any] = {}
        self._folder_widgets: dict[str, Any] = {}
        self._home_item_widgets: list[Any] = []
        self._open_folder_id: str | None = None
        self._folder_focus_title_once: bool = False
        self._open_folder_title_entry: Any = None
        self._open_folder_accent: str = "blue"
        self._active_drag_kind: str = ""
        self._scrim_extract_hot: bool = False
        self._freeform_widgets: dict[str, Any] = {}
        self._open_popovers: list[Any] = []
        self._dnd_targets = [Gtk.TargetEntry.new("text/plain", Gtk.TargetFlags.SAME_APP, 0)]
        self._freeform_drag_state: dict[str, Any] = {}

        self.widget = Gtk.EventBox()
        self.widget.set_visible_window(False)
        self.widget.set_app_paintable(True)
        self.widget.connect("draw", self._on_draw_canvas_backdrop)
        self.widget.connect("button-press-event", self._on_canvas_bg_press)
        self.widget.connect("destroy", lambda *_: _close_tracked_popovers(self._open_popovers))

        canvas_vbox = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)

        # ---- Floating Edit Canvas Bar (100% hidden in normal mode; zero visual clutter) ----
        self._edit_bar_wrap = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)
        self._edit_bar_wrap.set_halign(Gtk.Align.CENTER)
        self._edit_bar_wrap.set_margin_top(8)
        self._edit_bar_wrap.set_margin_bottom(2)
        self._edit_bar_wrap.set_no_show_all(True)
        self._edit_bar_wrap.set_visible(False)
        self._edit_bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
        self._edit_bar.get_style_context().add_class("gem-os-edit-bar")
        self._build_edit_bar_controls()
        self._edit_bar_wrap.pack_start(self._edit_bar, False, False, 0)
        canvas_vbox.pack_start(self._edit_bar_wrap, False, False, 0)

        self._stack = Gtk.Stack()
        self._stack.set_transition_type(Gtk.StackTransitionType.NONE)

        # ---- Mode 1: Phone-Style App Folders + Classic Zone Cards Home ----
        home_scroll = Gtk.ScrolledWindow()
        home_scroll.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        self._home_drop_ev = Gtk.EventBox()
        self._home_drop_ev.set_visible_window(False)
        self._setup_drop_target(self._home_drop_ev, self._on_home_bg_drop)
        self._home_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=20)
        self._home_box.set_border_width(22)
        self._home_box.set_halign(Gtk.Align.CENTER)
        self._home_box.set_valign(Gtk.Align.CENTER)

        self._home_folders_flow = Gtk.FlowBox()
        self._home_folders_flow.set_valign(Gtk.Align.CENTER)
        self._home_folders_flow.set_halign(Gtk.Align.CENTER)
        self._home_folders_flow.set_row_spacing(22)
        self._home_folders_flow.set_column_spacing(26)
        self._home_folders_flow.set_min_children_per_line(1)
        self._home_folders_flow.set_max_children_per_line(5)
        self._home_folders_flow.set_selection_mode(Gtk.SelectionMode.NONE)
        self._home_folders_flow.set_homogeneous(True)
        self._home_box.pack_start(self._home_folders_flow, False, False, 0)

        self._home_zones_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=int(DEFAULT_INTER_GAP_PX))
        self._home_zones_row.set_homogeneous(True)
        self._home_zones_row.set_halign(Gtk.Align.CENTER)
        self._home_box.pack_start(self._home_zones_row, False, False, 0)
        self._home_drop_ev.add(self._home_box)
        home_scroll.add(self._home_drop_ev)
        self._stack.add_named(home_scroll, "empty")

        # ---- Mode 2: Reorderable Desktop Icon Grid ----
        sw = Gtk.ScrolledWindow()
        sw.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.flow = Gtk.FlowBox()
        self.flow.set_valign(Gtk.Align.START)
        self.flow.set_halign(Gtk.Align.START)
        self.flow.set_border_width(22)
        self.flow.set_row_spacing(int(DEFAULT_INTRA_GAP_PX))
        self.flow.set_column_spacing(20)
        self.flow.set_min_children_per_line(1)
        self.flow.set_max_children_per_line(6)
        self.flow.set_selection_mode(Gtk.SelectionMode.NONE)
        self.flow.set_homogeneous(True)
        sw.add(self.flow)
        self._stack.add_named(sw, "icons")

        # ---- Mode 3: Freeform XY Drag-Anywhere Desktop Canvas ----
        ff_sw = Gtk.ScrolledWindow()
        ff_sw.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        self._freeform_fixed = Gtk.Fixed()
        ff_sw.add(self._freeform_fixed)
        self._stack.add_named(ff_sw, "freeform")

        # ---- Mode 4: Blank Zen Canvas (Pure backdrop + optional Dock) ----
        blank_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self._stack.add_named(blank_box, "blank")

        # ---- Expanded Frosted Phone-Style Folder Sheet Overlay (above _stack; keeps Dock live!) ----
        self._canvas_overlay = Gtk.Overlay()
        self._canvas_overlay.add(self._stack)

        self._folder_overlay_scrim = Gtk.EventBox()
        self._folder_overlay_scrim.set_visible_window(False)
        self._folder_overlay_scrim.set_app_paintable(True)
        self._folder_overlay_scrim.set_no_show_all(True)
        self._folder_overlay_scrim.set_visible(False)
        self._folder_overlay_scrim.connect("draw", self._on_draw_folder_scrim)
        self._folder_overlay_scrim.connect("button-press-event", self._on_folder_scrim_press)
        self._setup_scrim_extract_drop(self._folder_overlay_scrim)

        scrim_center = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        scrim_center.set_halign(Gtk.Align.CENTER)
        scrim_center.set_valign(Gtk.Align.CENTER)
        self._folder_sheet_ev = Gtk.EventBox()
        self._folder_sheet_ev.set_visible_window(False)
        self._folder_sheet_ev.set_app_paintable(True)
        self._folder_sheet_ev.connect("draw", self._on_draw_folder_sheet)
        self._folder_sheet_ev.connect("button-press-event", lambda *_: True)
        self._setup_drop_target(self._folder_sheet_ev, self._on_open_folder_sheet_drop)
        self._folder_sheet = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
        self._folder_sheet.set_border_width(20)
        self._folder_sheet.set_size_request(388, -1)
        self._folder_sheet_ev.add(self._folder_sheet)
        scrim_center.pack_start(self._folder_sheet_ev, False, False, 0)
        self._folder_overlay_scrim.add(scrim_center)
        self._canvas_overlay.add_overlay(self._folder_overlay_scrim)

        # ---- Floating Bottom-Edge Reorderable Quick Dock ----
        self._dock_wrap = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)
        self._dock_wrap.set_halign(Gtk.Align.CENTER)
        self._dock_wrap.set_margin_top(6)
        self._dock_wrap.set_margin_bottom(14)
        self.quick_dock = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self.quick_dock.get_style_context().add_class("gem-os-dock-pill")
        self._setup_drop_target(self.quick_dock, self._on_dock_drop_append)
        self._dock_wrap.pack_start(self.quick_dock, False, False, 0)

        canvas_vbox.pack_start(self._canvas_overlay, True, True, 0)
        canvas_vbox.pack_end(self._dock_wrap, False, False, 0)
        self.widget.add(canvas_vbox)
        self.refresh()

    def _layout(self) -> dict[str, Any]:
        if self._get_canvas_layout_cb is not None:
            try:
                return normalize_canvas_layout(self._get_canvas_layout_cb())
            except Exception:
                pass
        return normalize_shell_prefs(self._local_prefs_fallback)["shell_canvas_layout"]

    def _mutate_layout(self, mutator: Callable[[dict[str, Any]], Any]) -> None:
        if self._on_mutate_canvas_layout_cb is not None:
            self._on_mutate_canvas_layout_cb(mutator)
        else:
            mutator(self._local_prefs_fallback)
            self.refresh()

    def _app_label(self, spec: GemAppSpec, lay: Mapping[str, Any] | None = None) -> str:
        cur = lay if lay is not None else self._layout()
        custom = str((cur.get("app_labels") or {}).get(spec.id) or "").strip()
        return custom or spec.label

    def is_edit_mode(self) -> bool:
        return bool(self._edit_mode)

    def set_edit_mode(self, enabled: bool) -> bool:
        want = bool(enabled)
        self._edit_mode = want
        self._edit_bar_wrap.set_no_show_all(not want)
        self._edit_bar_wrap.set_visible(want)
        if want:
            self._edit_bar_wrap.show_all()
        self.refresh()
        return self._edit_mode

    def _build_edit_bar_controls(self) -> None:
        Gtk = self._Gtk

        def _pill(label: str, cb: Callable[[], None], tip: str = "") -> Any:
            b = Gtk.Button(label=label)
            b.set_relief(Gtk.ReliefStyle.NONE)
            b.set_can_focus(False)
            b.get_style_context().add_class("gem-os-edit-pill")
            if tip:
                b.set_tooltip_text(tip)
            b.connect("clicked", lambda *_: cb())
            self._edit_bar.pack_start(b, False, False, 0)
            return b

        self._mode_btns: dict[str, Any] = {}
        for mid, mlabel in (("folders", "Folders"), ("cards", "Cards"), ("grid", "Grid"), ("freeform", "Freeform"), ("blank", "Blank")):
            btn = _pill(mlabel, lambda m=mid: self._switch_canvas_mode(m), f"Switch Canvas to {mlabel} mode")
            self._mode_btns[mid] = btn

        self._edit_bar.pack_start(Gtk.Separator(orientation=Gtk.Orientation.VERTICAL), False, False, 2)
        _pill("+ Folder", lambda: self._open_add_card_popover(self._edit_bar), "Create a new App Folder")
        _pill("+ App", lambda: self._open_app_picker_popover(self._edit_bar, target="auto"), "Add any app to Canvas or Dock")
        self._bg_studio_btn = _pill("Bg...", lambda: self._open_background_studio_popover(self._bg_studio_btn), "Change Canvas pattern, solid color, or wallpaper image")
        _pill("A-", lambda: self._step_icon_size(-4), "Smaller icons")
        _pill("A+", lambda: self._step_icon_size(4), "Larger icons")
        self._dock_toggle_btn = _pill("Dock", self._toggle_quick_dock_visible, "Show or hide bottom Quick Dock")
        _pill("Reset", self._reset_all_canvas_edits, "Reset Canvas layout, colors, and labels to default")
        _pill("Done", lambda: self.set_edit_mode(False), "Finish editing Canvas")

    def _sync_edit_bar_state(self, lay: Mapping[str, Any]) -> None:
        mode = str(lay.get("mode") or "folders")
        for mid, btn in self._mode_btns.items():
            sc = btn.get_style_context()
            if mid == mode:
                sc.add_class("gem-os-seg-btn-active")
            else:
                sc.remove_class("gem-os-seg-btn-active")
        if hasattr(self, "_dock_toggle_btn"):
            sc_d = self._dock_toggle_btn.get_style_context()
            if lay.get("show_quick_dock", True):
                sc_d.add_class("gem-os-seg-btn-active")
            else:
                sc_d.remove_class("gem-os-seg-btn-active")

    def _switch_canvas_mode(self, mode: str) -> None:
        if mode != "folders":
            self.close_folder()
        if mode in ("grid", "freeform") and not self._get_canvas_icons() and self._on_add_to_canvas is not None:
            # Seed Grid / Freeform from current Canvas home items so user immediately sees movable apps
            lay = self._layout()
            seen: list[str] = []
            for it in lay.get("home_items") or ():
                if it.get("kind") == "app" and it.get("app_id") not in seen:
                    seen.append(str(it["app_id"]))
                elif it.get("kind") == "folder":
                    for aid in it.get("app_ids") or ():
                        if aid not in seen:
                            seen.append(str(aid))
            for aid in seen[:12]:
                self._on_add_to_canvas(aid)
        self._mutate_layout(lambda p: set_canvas_style(p, mode=mode))

    def _step_icon_size(self, delta: int) -> None:
        cur = int(self._layout().get("icon_size", 36))
        self._mutate_layout(lambda p: set_canvas_style(p, icon_size=max(24, min(64, cur + int(delta)))))

    def _toggle_quick_dock_visible(self) -> None:
        cur = bool(self._layout().get("show_quick_dock", True))
        self._mutate_layout(lambda p: set_canvas_style(p, show_quick_dock=(not cur)))

    def _reset_all_canvas_edits(self) -> None:
        self.close_folder()
        self._on_clear_canvas()
        self._mutate_layout(reset_canvas_layout)

    def _setup_drag_source(self, widget: Any, payload: str, *, drag_surface: Any = None) -> None:
        Gtk, Gdk = self._Gtk, self._Gdk
        widget.drag_source_set(Gdk.ModifierType.BUTTON1_MASK, self._dnd_targets, Gdk.DragAction.MOVE)
        widget.connect("drag-data-get", lambda _w, _ctx, sel, _info, _t, data=payload: sel.set_text(data, -1))
        kind_tok = str(payload or "").split(":", 1)[0]

        def _on_begin(_w: Any, ctx: Any) -> None:
            self._active_drag_kind = kind_tok
            if drag_surface is not None:
                try:
                    surf = drag_surface() if callable(drag_surface) else drag_surface
                    if surf is not None:
                        Gtk.drag_set_icon_surface(ctx, surf)
                except Exception:
                    pass

        def _on_end(_w: Any, _ctx: Any) -> None:
            self._active_drag_kind = ""
            if self._scrim_extract_hot:
                self._scrim_extract_hot = False
                self._folder_overlay_scrim.queue_draw()

        widget.connect("drag-begin", _on_begin)
        widget.connect("drag-end", _on_end)

    def _setup_drop_target(self, widget: Any, handler: Callable[[str], None]) -> None:
        Gtk, Gdk = self._Gtk, self._Gdk
        widget.drag_dest_set(Gtk.DestDefaults.ALL, self._dnd_targets, Gdk.DragAction.MOVE)

        def _on_recv(_w: Any, _ctx: Any, _x: int, _y: int, sel: Any, _info: int, _t: int) -> None:
            txt = (sel.get_text() or "").strip()
            if txt:
                handler(txt)

        widget.connect("drag-data-received", _on_recv)

    def _compute_tile_drop_zone(self, widget: Any, x: float, *, is_folder: bool) -> str:
        alloc = widget.get_allocation()
        w = max(1.0, float(alloc.width))
        frac = float(x) / w
        if self._active_drag_kind == "home_folder":
            return "before" if frac < 0.50 else "after"
        if is_folder:
            if frac < 0.18:
                return "before"
            if frac > 0.82:
                return "after"
            return "into"
        if frac < 0.22:
            return "before"
        if frac > 0.78:
            return "after"
        return "group"

    def _clear_tile_drop_classes(self, widget: Any) -> None:
        sc = widget.get_style_context()
        for cls in ("gem-os-folder-drop-hot", "gem-os-folder-merge-target", "gem-os-drop-before", "gem-os-drop-after"):
            sc.remove_class(cls)

    def _setup_home_drop_target(
        self,
        widget: Any,
        *,
        is_folder: bool,
        on_drop: Callable[[str, str], None],
    ) -> None:
        Gtk, Gdk = self._Gtk, self._Gdk
        widget.drag_dest_set(Gtk.DestDefaults.ALL, self._dnd_targets, Gdk.DragAction.MOVE)

        def _on_motion(w: Any, _ctx: Any, x: int, _y: int, _t: int) -> bool:
            zone_hit = self._compute_tile_drop_zone(w, float(x), is_folder=is_folder)
            self._clear_tile_drop_classes(w)
            sc = w.get_style_context()
            if zone_hit == "into":
                sc.add_class("gem-os-folder-drop-hot")
            elif zone_hit == "group":
                sc.add_class("gem-os-folder-merge-target")
            elif zone_hit == "before":
                sc.add_class("gem-os-drop-before")
            elif zone_hit == "after":
                sc.add_class("gem-os-drop-after")
            return True

        def _on_leave(w: Any, _ctx: Any, _t: int) -> None:
            self._clear_tile_drop_classes(w)

        def _on_recv(w: Any, _ctx: Any, x: int, _y: int, sel: Any, _info: int, _t: int) -> None:
            self._clear_tile_drop_classes(w)
            txt = (sel.get_text() or "").strip()
            if txt:
                zone_hit = self._compute_tile_drop_zone(w, float(x), is_folder=is_folder)
                on_drop(zone_hit, txt)

        widget.connect("drag-motion", _on_motion)
        widget.connect("drag-leave", _on_leave)
        widget.connect("drag-data-received", _on_recv)

    def _setup_scrim_extract_drop(self, widget: Any) -> None:
        Gtk, Gdk = self._Gtk, self._Gdk
        widget.drag_dest_set(Gtk.DestDefaults.ALL, self._dnd_targets, Gdk.DragAction.MOVE)

        def _on_motion(_w: Any, _ctx: Any, _x: int, _y: int, _t: int) -> bool:
            if not self._scrim_extract_hot:
                self._scrim_extract_hot = True
                widget.queue_draw()
            return True

        def _on_leave(_w: Any, _ctx: Any, _t: int) -> None:
            if self._scrim_extract_hot:
                self._scrim_extract_hot = False
                widget.queue_draw()

        def _on_recv(_w: Any, _ctx: Any, _x: int, _y: int, sel: Any, _info: int, _t: int) -> None:
            self._scrim_extract_hot = False
            widget.queue_draw()
            txt = (sel.get_text() or "").strip()
            if txt:
                self._on_folder_scrim_drop(txt)

        widget.connect("drag-motion", _on_motion)
        widget.connect("drag-leave", _on_leave)
        widget.connect("drag-data-received", _on_recv)

    def _parse_drag_payload(self, payload: str) -> tuple[str, str, str]:
        parts = str(payload or "").split(":", 2)
        kind = parts[0] if parts else ""
        if kind in ("zone", "folder_app") and len(parts) == 3:
            return (kind, parts[1], parts[2])
        if kind in ("dock", "grid", "card", "home_app", "home_folder") and len(parts) >= 2:
            return (kind, "", ":".join(parts[1:]))
        return ("", "", "")

    def _on_dock_drop_append(self, payload: str) -> None:
        kind, _src_z, aid = self._parse_drag_payload(payload)
        if kind in ("zone", "folder_app", "home_app", "dock", "grid") and aid in GEM_APP_BY_ID:
            self._mutate_layout(lambda p: reorder_quick_dock_app(p, aid))

    def _on_dock_drop_at(self, target_idx: int, payload: str) -> None:
        kind, _src_z, aid = self._parse_drag_payload(payload)
        if kind in ("zone", "folder_app", "home_app", "dock", "grid") and aid in GEM_APP_BY_ID:
            self._mutate_layout(lambda p: reorder_quick_dock_app(p, aid, target_index=target_idx))

    def _on_home_bg_drop(self, payload: str) -> None:
        kind, src_f, item_id = self._parse_drag_payload(payload)
        if kind == "folder_app" and src_f and item_id in GEM_APP_BY_ID:
            self._open_folder_id = None
            self._mutate_layout(lambda p: extract_app_from_folder(p, src_f, item_id))
        elif kind in ("dock", "grid") and item_id in GEM_APP_BY_ID:
            self._mutate_layout(lambda p: add_standalone_home_app(p, item_id))
        elif kind == "home_app" and item_id in GEM_APP_BY_ID:
            lay = self._layout()
            self._mutate_layout(lambda p: reorder_home_item(p, "app", item_id, target_index=len(lay["home_items"])))
        elif kind == "home_folder" and item_id:
            lay = self._layout()
            self._mutate_layout(lambda p: reorder_home_item(p, "folder", item_id, target_index=len(lay["home_items"])))

    def _on_folder_scrim_drop(self, payload: str) -> None:
        kind, src_f, item_id = self._parse_drag_payload(payload)
        if kind == "folder_app" and src_f and item_id in GEM_APP_BY_ID:
            self._open_folder_id = None
            self._folder_overlay_scrim.set_no_show_all(True)
            self._folder_overlay_scrim.set_visible(False)
            self._mutate_layout(lambda p: extract_app_from_folder(p, src_f, item_id))

    def _on_open_folder_sheet_drop(self, payload: str) -> None:
        fid = self._open_folder_id
        if not fid:
            return
        kind, src_f, item_id = self._parse_drag_payload(payload)
        if kind in ("home_app", "dock", "grid", "zone", "folder_app") and item_id in GEM_APP_BY_ID:
            self._mutate_layout(
                lambda p: add_app_to_folder(
                    p,
                    item_id,
                    fid,
                    source_folder_id=(src_f if kind in ("folder_app", "zone") else None),
                    remove_standalone=(kind == "home_app"),
                    auto_dissolve_source=(kind == "folder_app"),
                )
            )

    def _on_open_folder_app_drop(self, folder_id: str, target_idx: int, payload: str) -> None:
        kind, src_f, item_id = self._parse_drag_payload(payload)
        if kind in ("folder_app", "home_app", "dock", "grid", "zone") and item_id in GEM_APP_BY_ID:
            self._mutate_layout(
                lambda p: add_app_to_folder(
                    p,
                    item_id,
                    folder_id,
                    target_index=target_idx,
                    source_folder_id=(src_f if kind in ("folder_app", "zone") else None),
                    remove_standalone=(kind == "home_app"),
                    auto_dissolve_source=(kind == "folder_app"),
                )
            )

    def _on_home_item_drop(
        self,
        target_idx: int,
        target_kind: str,
        target_key: str,
        zone_hit: str,
        payload: str,
    ) -> None:
        kind, src_f, item_id = self._parse_drag_payload(payload)
        if not kind or not item_id:
            return

        # 1. Reorder a folder on the Canvas Home grid
        if kind == "home_folder":
            if target_kind == "folder" and item_id == target_key:
                return
            dest = target_idx if zone_hit == "before" else target_idx + 1
            lay = self._layout()
            cur = next(
                (i for i, it in enumerate(lay["home_items"]) if it["kind"] == "folder" and it["id"] == item_id),
                None,
            )
            if cur is not None and dest > cur:
                dest -= 1
            self._mutate_layout(lambda p, d=dest: reorder_home_item(p, "folder", item_id, target_index=d))
            return

        if kind not in ("home_app", "folder_app", "dock", "grid", "zone") or item_id not in GEM_APP_BY_ID:
            return

        # 2. Drop an app onto the center of a Folder tile -> insert into Folder!
        if target_kind == "folder" and zone_hit == "into":
            self._mutate_layout(
                lambda p: add_app_to_folder(
                    p,
                    item_id,
                    target_key,
                    source_folder_id=(src_f if kind in ("folder_app", "zone") else None),
                    remove_standalone=(kind == "home_app"),
                    auto_dissolve_source=(kind == "folder_app"),
                )
            )
            return

        # 3. Drop an app onto the center of another Standalone App -> create a new Phone-Style Folder!
        if target_kind == "app" and zone_hit == "group":
            if item_id == target_key:
                return
            created_fid: list[str] = []

            def _do_group(p: dict[str, Any]) -> dict[str, Any]:
                new_lay, fid = group_canvas_apps(
                    p,
                    item_id,
                    target_key,
                    source_folder_id=(src_f if kind in ("folder_app", "zone") else None),
                )
                if fid:
                    created_fid.append(fid)
                return new_lay

            self._mutate_layout(_do_group)
            if created_fid:
                self.open_folder(created_fid[0], focus_title=True)
            return

        # 4. Drop onto left/right edge of any item -> reorder / extract / place standalone app!
        dest = target_idx if zone_hit == "before" else target_idx + 1
        if kind == "home_app":
            if target_kind == "app" and item_id == target_key:
                return
            lay = self._layout()
            cur = next(
                (i for i, it in enumerate(lay["home_items"]) if it["kind"] == "app" and it["app_id"] == item_id),
                None,
            )
            if cur is not None and dest > cur:
                dest -= 1
            self._mutate_layout(lambda p, d=dest: reorder_home_item(p, "app", item_id, target_index=d))
        elif kind == "folder_app" and src_f:
            self._open_folder_id = None
            self._mutate_layout(lambda p, d=dest: extract_app_from_folder(p, src_f, item_id, target_index=d))
        else:
            self._mutate_layout(lambda p, d=dest: add_standalone_home_app(p, item_id, target_index=d))

    def _on_zone_drop(self, target_zone_id: str, target_idx: int | None, payload: str) -> None:
        kind, src_z, item_id = self._parse_drag_payload(payload)
        if kind in ("card", "home_folder") and item_id:
            lay = self._layout()
            zids = [z["id"] for z in lay["zones"]]
            if target_zone_id in zids:
                t_idx = zids.index(target_zone_id)
                self._mutate_layout(lambda p: reorder_zone_card(p, item_id, target_index=t_idx))
            return
        if kind in ("zone", "folder_app", "home_app", "dock", "grid") and item_id in GEM_APP_BY_ID:
            self._mutate_layout(
                lambda p: move_zone_app(
                    p,
                    item_id,
                    target_zone_id,
                    target_index=target_idx,
                    source_zone_id=(src_z if kind in ("zone", "folder_app") else None),
                )
            )

    def _on_grid_drop_at(self, target_idx: int, payload: str) -> None:
        kind, _src_z, aid = self._parse_drag_payload(payload)
        if aid not in GEM_APP_BY_ID:
            return
        if kind != "grid" and self._on_add_to_canvas is not None:
            self._on_add_to_canvas(aid)
        if self._on_reorder_canvas_icon is not None:
            self._on_reorder_canvas_icon(aid, target_idx)
        else:
            self._mutate_layout(lambda p: reorder_canvas_icon(p, aid, target_index=target_idx))

    def _open_inline_text_popover(
        self,
        anchor: Any,
        *,
        title: str,
        initial: str,
        placeholder: str,
        on_submit: Callable[[str], None],
    ) -> None:
        Gtk = self._Gtk
        pop = Gtk.Popover.new(anchor)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        box.set_border_width(10)
        lbl = Gtk.Label(label=title, xalign=0)
        lbl.get_style_context().add_class("gem-os-app-label")
        entry = Gtk.Entry()
        entry.set_text(initial)
        entry.set_placeholder_text(placeholder)
        entry.set_width_chars(22)

        def _commit(*_args: Any) -> None:
            val = entry.get_text().strip()
            pop.popdown()
            on_submit(val)

        entry.connect("activate", _commit)
        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        ok_b = Gtk.Button(label="Apply")
        ok_b.get_style_context().add_class("gem-os-edit-pill")
        ok_b.connect("clicked", _commit)
        row.pack_end(ok_b, False, False, 0)
        box.pack_start(lbl, False, False, 0)
        box.pack_start(entry, False, False, 0)
        box.pack_start(row, False, False, 0)
        box.show_all()
        pop.add(box)
        _track_popover(self._open_popovers, pop)
        pop.popup()
        entry.grab_focus()

    def _open_add_card_popover(self, anchor: Any) -> None:
        lay = self._layout()
        is_folder_mode = str(lay.get("mode") or "folders") == "folders"

        def _create(val: str) -> None:
            created: list[str] = []

            def _mut(p: dict[str, Any]) -> dict[str, Any]:
                nl, fid = create_home_folder(p, title=(val or "New Folder"), accent="cyan")
                created.append(fid)
                return nl

            self._mutate_layout(_mut)
            if is_folder_mode and created:
                self.open_folder(created[0])

        self._open_inline_text_popover(
            anchor,
            title="New Folder Name" if is_folder_mode else "New Card Title",
            initial="",
            placeholder="e.g. Lab, Audio, Agents...",
            on_submit=_create,
        )

    def _open_app_picker_popover(
        self,
        anchor: Any,
        *,
        target: str = "auto",
        zone_id: str | None = None,
        group_with_app_id: str | None = None,
    ) -> None:
        Gtk = self._Gtk
        pop = Gtk.Popover.new(anchor)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        box.set_border_width(8)
        entry = Gtk.SearchEntry()
        entry.set_placeholder_text("Filter apps...")
        entry.set_width_chars(24)
        sw = Gtk.ScrolledWindow()
        sw.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        sw.set_min_content_height(220)
        sw.set_max_content_height(280)
        list_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        sw.add(list_box)

        def _pick(aid: str) -> None:
            pop.popdown()
            if target == "dock":
                self._mutate_layout(lambda p: reorder_quick_dock_app(p, aid))
            elif target == "group_with" and group_with_app_id and aid != group_with_app_id:
                created: list[str] = []

                def _grp(p: dict[str, Any]) -> dict[str, Any]:
                    nl, fid = group_canvas_apps(p, aid, group_with_app_id)
                    if fid:
                        created.append(fid)
                    return nl

                self._mutate_layout(_grp)
                if created:
                    self.open_folder(created[0], focus_title=True)
            elif target == "zone" and zone_id:
                self._mutate_layout(lambda p: add_app_to_folder(p, aid, zone_id, remove_standalone=False))
            else:
                lay = self._layout()
                mode = str(lay.get("mode") or "folders")
                if mode == "folders":
                    self._mutate_layout(lambda p: add_standalone_home_app(p, aid))
                elif mode in ("grid", "freeform"):
                    if self._on_add_to_canvas is not None:
                        self._on_add_to_canvas(aid)
                elif lay["zones"]:
                    self._mutate_layout(lambda p: move_zone_app(p, aid, lay["zones"][0]["id"]))

        def _populate(*_args: Any) -> None:
            for ch in list(list_box.get_children()):
                list_box.remove(ch)
            q = entry.get_text().strip()
            hidden = set(self._get_hidden_apps()) - {"app_store", "profiles", "settings", "canvas", "help"}
            specs = [
                s
                for s in filter_app_catalog(q)
                if s.category == "app" and s.id not in hidden and s.id != group_with_app_id
            ][:32]
            for sp in specs:
                list_box.pack_start(_make_popover_menu_btn(sp.label, lambda k=sp.id: _pick(k)), False, False, 0)
            list_box.pack_start(Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL), False, False, 2)
            list_box.pack_start(
                _make_popover_menu_btn(
                    "Browse App Center (Install / Restore)...",
                    lambda: (pop.popdown(), self._on_activate("app_store")),
                ),
                False,
                False,
                0,
            )
            list_box.show_all()

        entry.connect("changed", _populate)
        _populate()
        box.pack_start(entry, False, False, 0)
        box.pack_start(sw, True, True, 0)
        box.show_all()
        pop.add(box)
        _track_popover(self._open_popovers, pop)
        pop.popup()
        entry.grab_focus()

    def _open_background_studio_popover(self, anchor: Any) -> None:
        Gtk, Gdk = self._Gtk, self._Gdk
        lay = self._layout()
        pop = Gtk.Popover.new(anchor)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        box.set_border_width(10)

        hdr = Gtk.Label(label="Canvas Background & Pattern", xalign=0)
        hdr.get_style_context().add_class("gem-os-app-label")
        box.pack_start(hdr, False, False, 0)

        # 1. All 6 Patterns (3 classic + 3 architectural)
        pat_grid = Gtk.Grid()
        pat_grid.set_row_spacing(4)
        pat_grid.set_column_spacing(4)
        cur_pat = str(lay.get("pattern") or self._get_canvas_backdrop() or "clean")
        all_pats = (*GEM_CANVAS_BACKDROPS, *EXTRA_CANVAS_PATTERNS)
        for idx, bd in enumerate(all_pats):
            b = Gtk.Button(label=bd.label)
            b.set_can_focus(False)
            b.get_style_context().add_class("gem-os-edit-pill")
            if bd.id == cur_pat:
                b.get_style_context().add_class("gem-os-seg-btn-active")

            def _set_p(_w: Any, pid: str = bd.id) -> None:
                if pid in GEM_CANVAS_BACKDROP_BY_ID and self._on_set_canvas_backdrop is not None:
                    self._on_set_canvas_backdrop(pid)
                self._mutate_layout(lambda p: set_canvas_style(p, pattern=pid))
                pop.popdown()

            b.connect("clicked", _set_p)
            pat_grid.attach(b, idx % 3, idx // 3, 1, 1)
        box.pack_start(pat_grid, False, False, 0)

        # 2. Solid Color Swatches + Native Color Picker
        box.pack_start(Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL), False, False, 0)
        c_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
        for cname, chex in (
            ("Theme", ""),
            ("Obsidian", "#0B0B0D"),
            ("Midnight", "#0D1321"),
            ("Slate", "#181B22"),
            ("Forest", "#0E1A16"),
            ("Plum", "#19101E"),
        ):
            cb = Gtk.Button(label=cname)
            cb.set_can_focus(False)
            cb.get_style_context().add_class("gem-os-edit-pill")
            if lay.get("bg_color", "") == chex:
                cb.get_style_context().add_class("gem-os-seg-btn-active")
            cb.connect("clicked", lambda _w, hx=chex: (self._mutate_layout(lambda p: set_canvas_style(p, bg_color=hx)), pop.popdown()))
            c_row.pack_start(cb, False, False, 0)
        box.pack_start(c_row, False, False, 0)

        pick_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        btn_color = Gtk.Button(label="Pick Custom Color...")
        btn_color.get_style_context().add_class("gem-os-edit-pill")

        def _pick_color(*_args: Any) -> None:
            pop.popdown()
            parent = self.widget.get_toplevel()
            dlg = Gtk.ColorChooserDialog(title="Choose Canvas Color", parent=parent if isinstance(parent, Gtk.Window) else None)
            rgba = Gdk.RGBA()
            if lay.get("bg_color") and rgba.parse(lay["bg_color"]):
                dlg.set_rgba(rgba)
            if dlg.run() == Gtk.ResponseType.OK:
                c = dlg.get_rgba()
                hx = "#{:02X}{:02X}{:02X}".format(int(round(c.red * 255)), int(round(c.green * 255)), int(round(c.blue * 255)))
                self._mutate_layout(lambda p: set_canvas_style(p, bg_color=hx))
            dlg.destroy()

        btn_color.connect("clicked", _pick_color)
        pick_row.pack_start(btn_color, True, True, 0)

        btn_img = Gtk.Button(label="Choose Wallpaper Image...")
        btn_img.get_style_context().add_class("gem-os-edit-pill")

        def _pick_image(*_args: Any) -> None:
            pop.popdown()
            parent = self.widget.get_toplevel()
            dlg = Gtk.FileChooserDialog(
                title="Choose Canvas Wallpaper Image",
                parent=parent if isinstance(parent, Gtk.Window) else None,
                action=Gtk.FileChooserAction.OPEN,
            )
            dlg.add_buttons(Gtk.STOCK_CANCEL, Gtk.ResponseType.CANCEL, Gtk.STOCK_OPEN, Gtk.ResponseType.OK)
            flt = Gtk.FileFilter()
            flt.set_name("Images (PNG, JPEG, WebP, SVG)")
            for pat_s in ("*.png", "*.jpg", "*.jpeg", "*.webp", "*.svg"):
                flt.add_pattern(pat_s)
            dlg.add_filter(flt)
            if dlg.run() == Gtk.ResponseType.OK:
                fname = dlg.get_filename() or ""
                if fname:
                    self._mutate_layout(lambda p: set_canvas_style(p, bg_image=fname))
            dlg.destroy()

        btn_img.connect("clicked", _pick_image)
        pick_row.pack_start(btn_img, True, True, 0)
        box.pack_start(pick_row, False, False, 0)

        # 3. Curated Built-in Unbranded GEM Wallpapers Gallery (1-click thumbnails)
        try:
            from .gem_os_settings_panels import build_wallpaper_gallery_widget

            box.pack_start(Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL), False, False, 0)
            wp_hdr = Gtk.Label(label="Curated GEM Wallpapers", xalign=0)
            wp_hdr.get_style_context().add_class("gem-os-app-label")
            box.pack_start(wp_hdr, False, False, 0)
            wp_gallery, _ = build_wallpaper_gallery_widget(
                on_select_wallpaper=lambda val: (self._mutate_layout(lambda p: set_canvas_style(p, bg_image=val)), pop.popdown()),
                get_current_wallpaper=lambda: str(self._layout().get("bg_image") or ""),
                on_clear_wallpaper=None,
                thumb_width=76,
                thumb_height=44,
                columns=4,
            )
            box.pack_start(wp_gallery, False, False, 0)
        except Exception:
            pass

        if lay.get("bg_image"):
            dim_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
            dim_lbl = Gtk.Label(label="Wallpaper Dim:", xalign=0)
            dim_scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0.0, 0.85, 0.05)
            dim_scale.set_value(float(lay.get("bg_dim", DEFAULT_CANVAS_BG_DIM)))
            dim_scale.set_draw_value(False)
            dim_scale.set_size_request(140, -1)
            dim_scale.connect("value-changed", lambda sc: self._mutate_layout(lambda p: set_canvas_style(p, bg_dim=round(sc.get_value(), 2))))
            clr_img = Gtk.Button(label="Remove Image")
            clr_img.get_style_context().add_class("gem-os-edit-pill")
            clr_img.connect("clicked", lambda *_: (self._mutate_layout(lambda p: set_canvas_style(p, bg_image="")), pop.popdown()))
            dim_row.pack_start(dim_lbl, False, False, 0)
            dim_row.pack_start(dim_scale, True, True, 0)
            dim_row.pack_end(clr_img, False, False, 0)
            box.pack_start(dim_row, False, False, 0)

        box.show_all()
        pop.add(box)
        _track_popover(self._open_popovers, pop)
        pop.popup()

    def _open_card_menu(
        self,
        anchor: Any,
        zone: Mapping[str, Any],
        zone_idx: int,
        total_zones: int,
        *,
        is_folder: bool = False,
    ) -> None:
        Gtk = self._Gtk
        zid = str(zone["id"])
        noun = "Folder" if is_folder else "Card"
        pop = Gtk.Popover.new(anchor)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        box.set_border_width(6)

        def _act(fn: Callable[[], None]) -> Callable[[], None]:
            def _run() -> None:
                pop.popdown()
                fn()
            return _run

        if is_folder and self._open_folder_id != zid:
            box.pack_start(
                _make_popover_menu_btn(f"Open {zone['title']}", _act(lambda: self.open_folder(zid))),
                False,
                False,
                0,
            )
        box.pack_start(
            _make_popover_menu_btn(
                f"Rename {noun}...",
                _act(
                    lambda: self._open_inline_text_popover(
                        anchor,
                        title=f"Rename {noun}",
                        initial=str(zone["title"]),
                        placeholder=f"{noun} name",
                        on_submit=lambda val: self._mutate_layout(lambda p: update_zone_card(p, zid, title=val)),
                    )
                ),
            ),
            False,
            False,
            0,
        )
        box.pack_start(
            _make_popover_menu_btn(
                f"Add App to This {noun}...",
                _act(lambda: self._open_app_picker_popover(anchor, target="zone", zone_id=zid)),
            ),
            False,
            False,
            0,
        )
        box.pack_start(Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL), False, False, 2)
        for acc in CANVAS_CARD_ACCENTS:
            mark = "✓ " if zone.get("accent") == acc else "   "
            box.pack_start(
                _make_popover_menu_btn(
                    f"{mark}Color: {acc.title()}",
                    _act(lambda a=acc: self._mutate_layout(lambda p: update_zone_card(p, zid, accent=a))),
                ),
                False,
                False,
                0,
            )
        box.pack_start(Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL), False, False, 2)
        if zone_idx > 0:
            box.pack_start(
                _make_popover_menu_btn(f"Move {noun} Left", _act(lambda: self._mutate_layout(lambda p: reorder_home_item(p, "folder", zid, delta=-1)))),
                False,
                False,
                0,
            )
        if zone_idx < total_zones - 1:
            box.pack_start(
                _make_popover_menu_btn(f"Move {noun} Right", _act(lambda: self._mutate_layout(lambda p: reorder_home_item(p, "folder", zid, delta=1)))),
                False,
                False,
                0,
            )
        if is_folder and zone.get("app_ids"):
            box.pack_start(
                _make_popover_menu_btn(
                    "Ungroup to Canvas",
                    _act(lambda: (self.close_folder(), self._mutate_layout(lambda p: ungroup_folder(p, zid)))),
                ),
                False,
                False,
                0,
            )
        if total_zones > 1:
            box.pack_start(
                _make_popover_menu_btn(
                    f"Delete {noun}",
                    _act(lambda: (self.close_folder(), self._mutate_layout(lambda p: remove_zone_card(p, zid)))),
                ),
                False,
                False,
                0,
            )
        box.show_all()
        pop.add(box)
        _track_popover(self._open_popovers, pop)
        pop.popup()

    def is_folder_open(self) -> bool:
        return bool(self._open_folder_id) and bool(self._folder_overlay_scrim.get_visible())

    def open_folder(self, folder_id: str, *, focus_title: bool = False) -> bool:
        lay = self._layout()
        exists = any(it.get("kind") == "folder" and it.get("id") == folder_id for it in lay.get("home_items") or ())
        if not exists:
            return False
        self._open_folder_id = str(folder_id)
        self._folder_focus_title_once = bool(focus_title)
        self.refresh()
        return True

    def close_folder(self) -> bool:
        was_open = self.is_folder_open() or (self._open_folder_id is not None)
        self._open_folder_id = None
        self._folder_focus_title_once = False
        self._open_folder_title_entry = None
        self._scrim_extract_hot = False
        self._folder_overlay_scrim.set_no_show_all(True)
        self._folder_overlay_scrim.set_visible(False)
        return was_open

    def _on_folder_scrim_press(self, _widget: Any, ev: Any) -> bool:
        if ev.button in (1, 3):
            self.close_folder()
            return True
        return False

    def _on_draw_folder_scrim(self, widget: Any, cr: cairo.Context) -> bool:
        alloc = widget.get_allocation()
        w, h = float(alloc.width), float(alloc.height)
        if w <= 0 or h <= 0:
            return False
        if self._scrim_extract_hot:
            cr.set_source_rgba(0.05, 0.09, 0.17, 0.50)
            cr.rectangle(0.0, 0.0, w, h)
            cr.fill()
            _rounded_rect(cr, 14.0, 14.0, max(10.0, w - 28.0), max(10.0, h - 28.0), 18.0)
            cr.set_source_rgba(0.376, 0.647, 0.980, 0.78)
            cr.set_line_width(2.0)
            cr.set_dash([8.0, 6.0])
            cr.stroke()
            cr.set_dash([])
            # Subtle bottom cue pill when dragging an app outside the folder sheet
            msg = "Drop here to move app onto Canvas"
            cr.select_font_face("Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
            cr.set_font_size(12.0)
            ext = cr.text_extents(msg)
            pw = ext.width + 28.0
            ph = 30.0
            px = (w - pw) * 0.5
            py = max(24.0, h - 54.0)
            _rounded_rect(cr, px, py, pw, ph, 15.0)
            cr.set_source_rgba(0.10, 0.16, 0.28, 0.92)
            cr.fill_preserve()
            cr.set_source_rgba(0.376, 0.647, 0.980, 0.75)
            cr.set_line_width(1.2)
            cr.stroke()
            cr.set_source_rgba(0.94, 0.97, 1.0, 0.96)
            cr.move_to(px + 14.0, py + (ph + ext.height) * 0.5 - 1.0)
            cr.show_text(msg)
        else:
            cr.set_source_rgba(0.03, 0.04, 0.06, 0.56)
            cr.rectangle(0.0, 0.0, w, h)
            cr.fill()
        return False

    def _on_draw_folder_sheet(self, widget: Any, cr: cairo.Context) -> bool:
        alloc = widget.get_allocation()
        w, h = float(alloc.width), float(alloc.height)
        if w <= 2 or h <= 2:
            return False
        ar, ag, ab = FOLDER_ACCENT_RGB.get(self._open_folder_accent, FOLDER_ACCENT_RGB["blue"])
        pad = 1.5
        bw = max(10.0, w - 3.0)
        bh = max(10.0, h - 3.0)
        rad = 26.0
        _rounded_rect(cr, pad, pad, bw, bh, rad)
        grad = cairo.LinearGradient(0.0, pad, 0.0, pad + bh)
        grad.add_color_stop_rgba(0.0, 0.125, 0.138, 0.172, 0.95)
        grad.add_color_stop_rgba(1.0, 0.075, 0.082, 0.105, 0.97)
        cr.set_source(grad)
        cr.fill_preserve()

        cr.save()
        cr.clip()
        cr.set_source_rgba(ar, ag, ab, 0.85)
        cr.rectangle(pad + rad * 0.5, pad, max(0.0, bw - rad), 2.5)
        cr.fill()
        cr.restore()

        _rounded_rect(cr, pad, pad, bw, bh, rad)
        cr.set_line_width(1.25)
        cr.set_source_rgba(ar, ag, ab, 0.34)
        cr.stroke()
        return False

    def _build_folder_app_button(
        self,
        spec: GemAppSpec,
        *,
        folder_id: str,
        app_idx: int,
        folder_title: str,
        icon_px: int,
        scale: int,
        pack_id: str,
        app_looks: dict[str, str],
        open_apps: set[str],
        lay: dict[str, Any],
    ) -> Any:
        Gtk, Pango = self._Gtk, self._Pango
        disp_lbl = self._app_label(spec, lay)
        role = app_role_cue(spec.id, spec.description)
        surf = render_app_icon_surface(spec.id, spec.accent, size=icon_px, scale=scale, pack_id=pack_id, app_looks=app_looks)

        btn = Gtk.Button()
        btn.set_relief(Gtk.ReliefStyle.NONE)
        btn.set_can_focus(False)
        btn.get_style_context().add_class("gem-os-folder-tile")
        self._set_a11y(btn, f"gem-home:{spec.id}", f"{disp_lbl} ({folder_title}): {role}")
        self._setup_drag_source(btn, f"folder_app:{folder_id}:{spec.id}", drag_surface=surf)
        self._setup_drop_target(btn, lambda payload, fid=folder_id, ti=app_idx: self._on_open_folder_app_drop(fid, ti, payload))

        inner = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        inner.set_halign(Gtk.Align.CENTER)
        inner.set_valign(Gtk.Align.CENTER)
        img = Gtk.Image.new_from_surface(surf)
        lbl = Gtk.Label(label=disp_lbl)
        lbl.set_ellipsize(Pango.EllipsizeMode.END)
        lbl.set_max_width_chars(13)
        lbl.get_style_context().add_class("gem-os-app-label")
        dot = Gtk.DrawingArea()
        dot.set_size_request(8, 6)
        dot.connect("draw", self._on_draw_running_dot, spec.id in open_apps)

        inner.pack_start(img, False, False, 0)
        inner.pack_start(lbl, False, False, 0)
        inner.pack_start(dot, False, False, 0)
        btn.add(inner)
        btn.connect("clicked", lambda _b, k=spec.id: (self.close_folder(), self._on_activate(k)))

        def _on_press(w: Any, ev: Any, sp: GemAppSpec = spec, fid: str = folder_id, ri: int = app_idx) -> bool:
            if ev.button == 3:
                self._open_icon_menu(w, sp, context="folder", zone_id=fid, item_idx=ri)
                return True
            return False

        btn.connect("button-press-event", _on_press)
        return btn

    def _rebuild_open_folder_sheet(
        self,
        folder: Mapping[str, Any],
        folder_idx: int,
        total_items: int,
        *,
        app_buttons: list[Any],
        lay: dict[str, Any],
    ) -> None:
        Gtk, Gdk = self._Gtk, self._Gdk
        fid = str(folder["id"])
        self._open_folder_accent = str(folder.get("accent") or "blue")
        for ch in list(self._folder_sheet.get_children()):
            self._folder_sheet.remove(ch)

        # Header Row: Inline editable folder title + accent color + Add App + Menu + Close
        hdr = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        title_entry = Gtk.Entry()
        title_entry.set_text(str(folder["title"]))
        title_entry.set_max_length(28)
        title_entry.set_width_chars(16)
        title_entry.set_has_frame(False)
        title_entry.get_style_context().add_class("gem-os-folder-title-entry")
        self._open_folder_title_entry = title_entry

        def _commit_title(*_args: Any) -> None:
            new_t = title_entry.get_text().strip()
            if new_t and new_t != str(folder["title"]):
                self._mutate_layout(lambda p, z=fid, t=new_t: update_zone_card(p, z, title=t))

        def _on_title_key(_w: Any, ev: Any) -> bool:
            if ev.keyval == Gdk.KEY_Escape:
                self.close_folder()
                return True
            return False

        title_entry.connect("activate", lambda *_: (_commit_title(), self._folder_sheet.grab_focus() if self._folder_sheet.get_can_focus() else None))
        title_entry.connect("focus-out-event", lambda *_: (_commit_title(), False)[1])
        title_entry.connect("key-press-event", _on_title_key)
        hdr.pack_start(title_entry, True, True, 0)

        btn_add = Gtk.Button(label="+")
        btn_add.set_relief(Gtk.ReliefStyle.NONE)
        btn_add.set_can_focus(False)
        btn_add.set_tooltip_text("Add app to folder")
        btn_add.get_style_context().add_class("gem-os-folder-header-btn")
        btn_add.connect("clicked", lambda w, z=fid: self._open_app_picker_popover(w, target="zone", zone_id=z))
        hdr.pack_start(btn_add, False, False, 0)

        btn_menu = Gtk.Button(label="...")
        btn_menu.set_relief(Gtk.ReliefStyle.NONE)
        btn_menu.set_can_focus(False)
        btn_menu.set_tooltip_text("Folder options (color, ungroup, delete)")
        btn_menu.get_style_context().add_class("gem-os-folder-header-btn")
        btn_menu.connect("clicked", lambda w, ff=folder, fi=folder_idx, tn=total_items: self._open_card_menu(w, ff, fi, tn, is_folder=True))
        hdr.pack_start(btn_menu, False, False, 0)

        btn_close = Gtk.Button(label="\u00d7")
        btn_close.set_relief(Gtk.ReliefStyle.NONE)
        btn_close.set_can_focus(False)
        btn_close.set_tooltip_text("Close folder (Esc)")
        btn_close.get_style_context().add_class("gem-os-folder-header-btn")
        btn_close.connect("clicked", lambda *_: self.close_folder())
        hdr.pack_start(btn_close, False, False, 0)
        self._folder_sheet.pack_start(hdr, False, False, 0)

        # App Grid inside open folder (3 columns up to 9 apps, 4 columns for larger groups)
        if app_buttons:
            grid_sw = Gtk.ScrolledWindow()
            grid_sw.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
            cols = 3 if len(app_buttons) <= 9 else 4
            eff_cols = max(1, min(cols, len(app_buttons)))
            rows = max(1, min(3, (len(app_buttons) + cols - 1) // cols))
            grid_sw.set_min_content_width(max(2, eff_cols) * 124)
            grid_sw.set_min_content_height(rows * 126)
            grid_sw.set_max_content_height(420)

            inner_flow = Gtk.FlowBox()
            inner_flow.set_valign(Gtk.Align.START)
            inner_flow.set_halign(Gtk.Align.CENTER)
            inner_flow.set_row_spacing(12)
            inner_flow.set_column_spacing(12)
            inner_flow.set_min_children_per_line(1)
            inner_flow.set_max_children_per_line(eff_cols)
            inner_flow.set_selection_mode(Gtk.SelectionMode.NONE)
            inner_flow.set_homogeneous(True)
            for abtn in app_buttons:
                inner_flow.add(abtn)
            grid_sw.add(inner_flow)
            self._folder_sheet.pack_start(grid_sw, True, True, 0)
        else:
            empty_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
            empty_box.set_halign(Gtk.Align.CENTER)
            empty_box.set_valign(Gtk.Align.CENTER)
            empty_box.set_size_request(320, 140)
            elbl = Gtk.Label(label="Empty folder")
            elbl.get_style_context().add_class("gem-os-folder-empty-hint")
            add_empty_btn = Gtk.Button(label="+ Add App")
            add_empty_btn.set_can_focus(False)
            add_empty_btn.get_style_context().add_class("gem-os-edit-pill")
            add_empty_btn.connect("clicked", lambda w, z=fid: self._open_app_picker_popover(w, target="zone", zone_id=z))
            empty_box.pack_start(elbl, False, False, 0)
            empty_box.pack_start(add_empty_btn, False, False, 0)
            self._folder_sheet.pack_start(empty_box, True, True, 0)

        self._folder_overlay_scrim.set_no_show_all(False)
        self._folder_overlay_scrim.set_visible(True)
        self._folder_overlay_scrim.show_all()
        self._folder_sheet_ev.queue_draw()
        if self._folder_focus_title_once:
            self._folder_focus_title_once = False
            title_entry.grab_focus()
            title_entry.select_region(0, -1)

    def _rebuild_folder_home(
        self,
        *,
        scale: int,
        pack_id: str,
        app_looks: dict[str, str],
        open_apps: set[str],
        lay: dict[str, Any],
    ) -> None:
        Gtk, Pango = self._Gtk, self._Pango
        for child in list(self._home_folders_flow.get_children()):
            self._home_folders_flow.remove(child)
        self._home_quick_widgets.clear()
        self._folder_widgets.clear()
        self._home_item_widgets.clear()

        hidden = set(self._get_hidden_apps()) - {"app_store", "profiles", "settings", "canvas", "help"}
        items = list(lay.get("home_items") or ())
        total_items = len(items)
        base_icon_sz = int(lay.get("icon_size", 36))
        folder_box_px = max(76, min(116, base_icon_sz + 52))
        standalone_icon_px = max(58, min(94, base_icon_sz + 36))
        open_folder_icon_px = max(54, min(80, base_icon_sz + 26))

        open_folder_payload: tuple[dict[str, Any], int, list[Any]] | None = None

        for idx, it in enumerate(items):
            kind = str(it.get("kind") or "")
            if kind == "folder":
                fid = str(it["id"])
                ftitle = str(it["title"])
                faccent = str(it.get("accent") or "blue")
                vis_apps = [aid for aid in (it.get("app_ids") or ()) if aid in GEM_APP_BY_ID and aid not in hidden]

                folder_surf = render_app_folder_surface(
                    vis_apps,
                    faccent,
                    size=folder_box_px,
                    scale=scale,
                    pack_id=pack_id,
                    app_looks=app_looks,
                )
                fbtn = Gtk.Button()
                fbtn.set_relief(Gtk.ReliefStyle.NONE)
                fbtn.set_can_focus(False)
                fbtn.get_style_context().add_class("gem-os-folder-tile")
                self._set_a11y(fbtn, f"gem-folder:{fid}", f"{ftitle} folder ({len(vis_apps)} apps)")
                self._setup_drag_source(fbtn, f"home_folder:{fid}", drag_surface=folder_surf)
                self._setup_home_drop_target(
                    fbtn,
                    is_folder=True,
                    on_drop=lambda zhit, payload, ti=idx, fk=fid: self._on_home_item_drop(ti, "folder", fk, zhit, payload),
                )

                inner = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
                inner.set_halign(Gtk.Align.CENTER)
                inner.set_valign(Gtk.Align.CENTER)
                img = Gtk.Image.new_from_surface(folder_surf)
                flbl = Gtk.Label(label=ftitle)
                flbl.set_ellipsize(Pango.EllipsizeMode.END)
                flbl.set_max_width_chars(13)
                flbl.get_style_context().add_class("gem-os-app-label")
                any_running = any(aid in open_apps for aid in vis_apps)
                dot = Gtk.DrawingArea()
                dot.set_size_request(8, 6)
                dot.connect("draw", self._on_draw_running_dot, any_running)

                inner.pack_start(img, False, False, 0)
                inner.pack_start(flbl, False, False, 0)
                inner.pack_start(dot, False, False, 0)
                fbtn.add(inner)
                fbtn.connect("clicked", lambda _b, z=fid: self.open_folder(z))

                def _on_folder_press(w: Any, ev: Any, ff: dict[str, Any] = it, fi: int = idx, tn: int = total_items) -> bool:
                    if ev.button == 3:
                        self._open_card_menu(w, ff, fi, tn, is_folder=True)
                        return True
                    return False

                fbtn.connect("button-press-event", _on_folder_press)
                self._home_folders_flow.add(fbtn)
                self._folder_widgets[fid] = fbtn
                self._home_item_widgets.append(fbtn)

                # Build crisp single-label, zero-tooltip app buttons for every app inside this folder
                child_btns: list[Any] = []
                for a_idx, aid in enumerate(vis_apps):
                    spec = GEM_APP_BY_ID[aid]
                    abtn = self._build_folder_app_button(
                        spec,
                        folder_id=fid,
                        app_idx=a_idx,
                        folder_title=ftitle,
                        icon_px=open_folder_icon_px,
                        scale=scale,
                        pack_id=pack_id,
                        app_looks=app_looks,
                        open_apps=open_apps,
                        lay=lay,
                    )
                    self._home_quick_widgets[spec.id] = abtn
                    child_btns.append(abtn)

                if self._open_folder_id == fid:
                    open_folder_payload = (it, idx, child_btns)

            elif kind == "app":
                aid = str(it.get("app_id") or "")
                if aid in hidden or aid not in GEM_APP_BY_ID:
                    continue
                spec = GEM_APP_BY_ID[aid]
                disp_lbl = self._app_label(spec, lay)
                role = app_role_cue(spec.id, spec.description)
                app_surf = render_app_icon_surface(
                    spec.id,
                    spec.accent,
                    size=standalone_icon_px,
                    scale=scale,
                    pack_id=pack_id,
                    app_looks=app_looks,
                )
                btn = Gtk.Button()
                btn.set_relief(Gtk.ReliefStyle.NONE)
                btn.set_can_focus(False)
                btn.get_style_context().add_class("gem-os-folder-tile")
                self._set_a11y(btn, f"gem-home:{spec.id}", f"{disp_lbl} (Canvas): {role}")
                self._setup_drag_source(btn, f"home_app:{spec.id}", drag_surface=app_surf)
                self._setup_home_drop_target(
                    btn,
                    is_folder=False,
                    on_drop=lambda zhit, payload, ti=idx, ak=spec.id: self._on_home_item_drop(ti, "app", ak, zhit, payload),
                )

                inner = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
                inner.set_halign(Gtk.Align.CENTER)
                inner.set_valign(Gtk.Align.CENTER)
                # Uniform optical icon slot matching Folder squircle height so labels align on one baseline
                icon_slot = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
                icon_slot.set_size_request(folder_box_px, folder_box_px)
                icon_slot.set_halign(Gtk.Align.CENTER)
                icon_slot.set_valign(Gtk.Align.CENTER)
                img = Gtk.Image.new_from_surface(app_surf)
                img.set_halign(Gtk.Align.CENTER)
                img.set_valign(Gtk.Align.CENTER)
                icon_slot.pack_start(img, True, True, 0)

                lbl = Gtk.Label(label=disp_lbl)
                lbl.set_ellipsize(Pango.EllipsizeMode.END)
                lbl.set_max_width_chars(13)
                lbl.get_style_context().add_class("gem-os-app-label")
                dot = Gtk.DrawingArea()
                dot.set_size_request(8, 6)
                dot.connect("draw", self._on_draw_running_dot, spec.id in open_apps)

                inner.pack_start(icon_slot, False, False, 0)
                inner.pack_start(lbl, False, False, 0)
                inner.pack_start(dot, False, False, 0)
                btn.add(inner)
                btn.connect("clicked", lambda _b, k=spec.id: self._on_activate(k))

                def _on_app_press(w: Any, ev: Any, sp: GemAppSpec = spec, ri: int = idx) -> bool:
                    if ev.button == 3:
                        self._open_icon_menu(w, sp, context="home_app", item_idx=ri)
                        return True
                    return False

                btn.connect("button-press-event", _on_app_press)
                self._home_folders_flow.add(btn)
                self._home_quick_widgets[spec.id] = btn
                self._home_item_widgets.append(btn)

        if self._edit_mode:
            add_tile = Gtk.Button()
            add_tile.set_relief(Gtk.ReliefStyle.NONE)
            add_tile.set_can_focus(False)
            add_tile.get_style_context().add_class("gem-os-folder-add-tile")
            add_inner = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
            add_inner.set_halign(Gtk.Align.CENTER)
            add_inner.set_valign(Gtk.Align.CENTER)
            plus_slot = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
            plus_slot.set_size_request(folder_box_px, folder_box_px)
            plus_slot.set_halign(Gtk.Align.CENTER)
            plus_slot.set_valign(Gtk.Align.CENTER)
            plus_slot.get_style_context().add_class("gem-os-folder-add-squircle")
            plus_lbl = Gtk.Label(label="+")
            plus_lbl.get_style_context().add_class("gem-os-masthead-title")
            plus_slot.pack_start(plus_lbl, True, True, 0)
            add_txt = Gtk.Label(label="Add")
            add_txt.get_style_context().add_class("gem-os-app-label")
            add_dot = Gtk.DrawingArea()
            add_dot.set_size_request(8, 6)
            add_inner.pack_start(plus_slot, False, False, 0)
            add_inner.pack_start(add_txt, False, False, 0)
            add_inner.pack_start(add_dot, False, False, 0)
            add_tile.add(add_inner)

            def _open_quick_add(w: Any) -> None:
                pop = Gtk.Popover.new(w)
                pbox = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
                pbox.set_border_width(6)
                pbox.pack_start(_make_popover_menu_btn("Add App to Canvas...", lambda: (pop.popdown(), self._open_app_picker_popover(w, target="auto"))), False, False, 0)
                pbox.pack_start(_make_popover_menu_btn("New Empty Folder...", lambda: (pop.popdown(), self._open_add_card_popover(w))), False, False, 0)
                pbox.show_all()
                pop.add(pbox)
                _track_popover(self._open_popovers, pop)
                pop.popup()

            add_tile.connect("clicked", _open_quick_add)
            self._home_folders_flow.add(add_tile)

        displayed_count = len(self._home_folders_flow.get_children())
        self._home_folders_flow.set_max_children_per_line(max(1, min(5, displayed_count)))
        self._home_folders_flow.set_no_show_all(False)
        self._home_folders_flow.set_visible(True)
        self._home_folders_flow.show_all()
        self._home_zones_row.set_no_show_all(True)
        self._home_zones_row.set_visible(False)

        if open_folder_payload is not None:
            of_dict, of_idx, of_btns = open_folder_payload
            self._rebuild_open_folder_sheet(of_dict, of_idx, total_items, app_buttons=of_btns, lay=lay)
        elif self._open_folder_id is not None:
            # Folder was dissolved or deleted while open; dismiss overlay cleanly
            self.close_folder()

    @staticmethod
    def _set_a11y(widget: Any, name: str, desc: str) -> None:
        try:
            acc = widget.get_accessible()
            if acc is not None:
                acc.set_name(name)
                acc.set_description(desc)
        except Exception:
            pass

    def _rebuild_spatial_home(self, *, scale: int, pack_id: str, app_looks: dict[str, str], open_apps: set[str], lay: dict[str, Any]) -> None:
        Gtk, Pango = self._Gtk, self._Pango
        self.close_folder()
        self._home_folders_flow.set_no_show_all(True)
        self._home_folders_flow.set_visible(False)
        self._home_zones_row.set_no_show_all(False)
        self._home_zones_row.set_visible(True)
        for child in list(self._home_zones_row.get_children()):
            self._home_zones_row.remove(child)
        self._home_quick_widgets.clear()

        zones = lay["zones"]
        icon_sz = int(lay.get("icon_size", 36))
        total_z = len(zones)
        for z_idx, zone in enumerate(zones):
            zid = str(zone["id"])
            card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
            card.set_size_request(238, -1)
            sc = card.get_style_context()
            sc.add_class("gem-os-zone-card")
            sc.add_class(f"gem-os-zone-{zone['accent']}")
            self._setup_drop_target(card, lambda payload, tz=zid: self._on_zone_drop(tz, None, payload))

            hdr_ev = Gtk.EventBox()
            hdr_ev.set_visible_window(False)
            self._setup_drag_source(hdr_ev, f"card:{zid}")
            self._setup_drop_target(hdr_ev, lambda payload, tz=zid: self._on_zone_drop(tz, 0, payload))
            hdr_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
            t_lbl = Gtk.Label(label=str(zone["title"]).upper(), xalign=0)
            t_lbl.get_style_context().add_class("gem-os-zone-title")
            hdr_row.pack_start(t_lbl, True, True, 0)

            if self._edit_mode:
                btn_add = Gtk.Button(label="+")
                btn_add.set_relief(Gtk.ReliefStyle.NONE)
                btn_add.set_can_focus(False)
                btn_add.set_tooltip_text("Add app to this card")
                btn_add.get_style_context().add_class("gem-os-card-mini-btn")
                btn_add.connect("clicked", lambda w, tz=zid: self._open_app_picker_popover(w, target="zone", zone_id=tz))
                hdr_row.pack_end(btn_add, False, False, 0)

                btn_cfg = Gtk.Button(label="...")
                btn_cfg.set_relief(Gtk.ReliefStyle.NONE)
                btn_cfg.set_can_focus(False)
                btn_cfg.set_tooltip_text("Rename, recolor, move, or delete card")
                btn_cfg.get_style_context().add_class("gem-os-card-mini-btn")
                btn_cfg.connect("clicked", lambda w, zz=zone, zi=z_idx, tz_n=total_z: self._open_card_menu(w, zz, zi, tz_n))
                hdr_row.pack_end(btn_cfg, False, False, 0)

            hdr_ev.add(hdr_row)

            def _on_hdr_press(w: Any, ev: Any, zz: dict[str, Any] = zone, zi: int = z_idx, tz_n: int = total_z) -> bool:
                if ev.button == 3 or (self._edit_mode and ev.button == 1 and ev.type == self._Gdk.EventType._2BUTTON_PRESS):
                    self._open_card_menu(w, zz, zi, tz_n)
                    return True
                return False

            hdr_ev.connect("button-press-event", _on_hdr_press)
            card.pack_start(hdr_ev, False, False, 2)

            hidden = set(self._get_hidden_apps()) - {"app_store", "profiles", "settings", "canvas", "help"}
            for r_idx, aid in enumerate(zone["app_ids"]):
                if aid in hidden:
                    continue
                spec = GEM_APP_BY_ID.get(aid)
                if spec is None:
                    continue
                disp_lbl = self._app_label(spec, lay)
                role = app_role_cue(spec.id, spec.description)
                btn = Gtk.Button()
                btn.set_relief(Gtk.ReliefStyle.NONE)
                btn.set_can_focus(False)
                btn.get_style_context().add_class("gem-os-home-row-btn")
                self._set_a11y(btn, f"gem-home:{spec.id}", f"{disp_lbl} ({zone['title']}): {role}")
                self._setup_drag_source(btn, f"zone:{zid}:{spec.id}")
                self._setup_drop_target(btn, lambda payload, tz=zid, ti=r_idx: self._on_zone_drop(tz, ti, payload))

                row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
                img = Gtk.Image.new_from_surface(
                    render_app_icon_surface(spec.id, spec.accent, size=icon_sz, scale=scale, pack_id=pack_id, app_looks=app_looks)
                )
                n_lbl = Gtk.Label(label=disp_lbl, xalign=0)
                n_lbl.set_valign(Gtk.Align.CENTER)
                n_lbl.set_ellipsize(Pango.EllipsizeMode.END)
                n_lbl.get_style_context().add_class("gem-os-app-label")

                dot = Gtk.DrawingArea()
                dot.set_size_request(8, 8)
                dot.set_valign(Gtk.Align.CENTER)
                dot.connect("draw", self._on_draw_running_dot, spec.id in open_apps)

                row.pack_start(img, False, False, 0)
                row.pack_start(n_lbl, True, True, 0)
                row.pack_end(dot, False, False, 0)
                btn.add(row)
                btn.connect("clicked", lambda _b, k=spec.id: self._on_activate(k))

                def _on_press(w: Any, ev: Any, sp: GemAppSpec = spec, tz: str = zid, ri: int = r_idx) -> bool:
                    if ev.button == 3:
                        self._open_icon_menu(w, sp, context="zone", zone_id=tz, item_idx=ri)
                        return True
                    return False

                btn.connect("button-press-event", _on_press)
                card.pack_start(btn, False, False, 0)
                self._home_quick_widgets[spec.id] = btn

            self._home_zones_row.pack_start(card, True, True, 0)
        self._home_zones_row.show_all()

    def _rebuild_quick_dock(self, *, scale: int, pack_id: str, app_looks: dict[str, str], open_apps: set[str], lay: dict[str, Any]) -> None:
        Gtk = self._Gtk
        show_dock = bool(lay.get("show_quick_dock", True))
        self._dock_wrap.set_no_show_all(not show_dock)
        self._dock_wrap.set_visible(show_dock)
        if not show_dock:
            return

        for child in list(self.quick_dock.get_children()):
            self.quick_dock.remove(child)
        self._dock_widgets.clear()

        hidden = set(self._get_hidden_apps()) - {"app_store", "profiles", "settings", "canvas", "help"}
        dock_ids = [aid for aid in (lay.get("quick_dock_ids") or ()) if aid not in hidden]
        dock_icon_sz = max(24, min(48, int(lay.get("icon_size", 36))))
        for d_idx, aid in enumerate(dock_ids):
            spec = GEM_APP_BY_ID.get(aid)
            if spec is None:
                continue
            disp_lbl = self._app_label(spec, lay)
            role = app_role_cue(spec.id, spec.description)
            tip_head = f"{disp_lbl} ({role})" if (role and role.lower() != disp_lbl.lower()) else disp_lbl
            btn = Gtk.Button()
            btn.set_relief(Gtk.ReliefStyle.NONE)
            btn.set_can_focus(False)
            btn.get_style_context().add_class("gem-os-dock-btn")
            self._set_a11y(btn, f"gem-dock:{spec.id}", f"Dock: {tip_head}")
            self._setup_drag_source(btn, f"dock:{spec.id}")
            self._setup_drop_target(btn, lambda payload, ti=d_idx: self._on_dock_drop_at(ti, payload))

            inner = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
            inner.set_halign(Gtk.Align.CENTER)
            inner.set_valign(Gtk.Align.CENTER)
            img = Gtk.Image.new_from_surface(
                render_app_icon_surface(spec.id, spec.accent, size=dock_icon_sz, scale=scale, pack_id=pack_id, app_looks=app_looks)
            )
            dlbl = Gtk.Label(label=disp_lbl)
            dlbl.get_style_context().add_class("gem-os-dock-label")
            dot = Gtk.DrawingArea()
            dot.set_size_request(8, 5)
            dot.connect("draw", self._on_draw_running_dot, spec.id in open_apps)
            inner.pack_start(img, False, False, 0)
            inner.pack_start(dlbl, False, False, 0)
            inner.pack_start(dot, False, False, 0)
            btn.add(inner)
            btn.connect("clicked", lambda _b, k=spec.id: self._on_activate(k))

            def _on_dock_press(w: Any, ev: Any, sp: GemAppSpec = spec, di: int = d_idx) -> bool:
                if ev.button == 3:
                    self._open_icon_menu(w, sp, context="dock", item_idx=di)
                    return True
                return False

            btn.connect("button-press-event", _on_dock_press)
            self.quick_dock.pack_start(btn, False, False, 0)
            self._dock_widgets[spec.id] = btn

        if self._edit_mode:
            add_dock_btn = Gtk.Button(label="+")
            add_dock_btn.set_relief(Gtk.ReliefStyle.NONE)
            add_dock_btn.set_can_focus(False)
            add_dock_btn.set_tooltip_text("Add app to Quick Dock")
            add_dock_btn.get_style_context().add_class("gem-os-dock-btn")
            add_dock_btn.connect("clicked", lambda w: self._open_app_picker_popover(w, target="dock"))
            self.quick_dock.pack_start(add_dock_btn, False, False, 0)

        self.quick_dock.pack_start(Gtk.Separator(orientation=Gtk.Orientation.VERTICAL), False, False, 4)

        all_btn = Gtk.Button()
        all_btn.set_relief(Gtk.ReliefStyle.NONE)
        all_btn.set_can_focus(False)
        all_btn.get_style_context().add_class("gem-os-dock-btn")
        self._set_a11y(all_btn, "gem-dock:all_apps", "Open All Applications and Workspaces Overview (Ctrl+K)")
        all_inner = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        all_inner.set_halign(Gtk.Align.CENTER)
        all_inner.set_valign(Gtk.Align.CENTER)
        all_inner.pack_start(_symbolic_icon("view-app-grid-symbolic", 24), False, False, 2)
        all_lbl = Gtk.Label(label="Apps")
        all_lbl.get_style_context().add_class("gem-os-dock-label")
        all_inner.pack_start(all_lbl, False, False, 0)
        all_btn.add(all_inner)
        all_btn.connect("clicked", lambda *_: self._on_open_show_apps())
        self.quick_dock.pack_start(all_btn, False, False, 0)
        self._dock_widgets["all_apps"] = all_btn
        self.quick_dock.show_all()

    def _rebuild_freeform_canvas(
        self,
        icons: list[str],
        *,
        scale: int,
        pack_id: str,
        app_looks: dict[str, str],
        open_apps: set[str],
        lay: dict[str, Any],
    ) -> None:
        Gtk, Gdk, Pango = self._Gtk, self._Gdk, self._Pango
        for child in list(self._freeform_fixed.get_children()):
            self._freeform_fixed.remove(child)
        self._freeform_widgets.clear()

        hidden = set(self._get_hidden_apps()) - {"app_store", "profiles", "settings", "canvas", "help"}
        pos_map = lay.get("tile_positions") or {}
        tile_icon_sz = max(36, min(64, int(lay.get("icon_size", 36)) + 16))
        for idx, aid in enumerate(a for a in icons if a not in hidden):
            spec = GEM_APP_BY_ID.get(aid)
            if spec is None:
                continue
            disp_lbl = self._app_label(spec, lay)
            xy = pos_map.get(aid)
            x0 = int(xy[0]) if (isinstance(xy, (list, tuple)) and len(xy) == 2) else (36 + (idx % 5) * 136)
            y0 = int(xy[1]) if (isinstance(xy, (list, tuple)) and len(xy) == 2) else (36 + (idx // 5) * 124)

            evb = Gtk.EventBox()
            evb.set_visible_window(False)
            evb.set_size_request(104, 88)
            evb.add_events(Gdk.EventMask.BUTTON_PRESS_MASK | Gdk.EventMask.BUTTON_RELEASE_MASK | Gdk.EventMask.POINTER_MOTION_MASK)
            evb.get_style_context().add_class("gem-os-app-tile")

            inner = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
            inner.set_halign(Gtk.Align.CENTER)
            inner.set_valign(Gtk.Align.CENTER)
            img = Gtk.Image.new_from_surface(
                render_app_icon_surface(spec.id, spec.accent, size=tile_icon_sz, scale=scale, pack_id=pack_id, app_looks=app_looks)
            )
            lbl = Gtk.Label(label=disp_lbl)
            lbl.set_ellipsize(Pango.EllipsizeMode.END)
            lbl.set_max_width_chars(13)
            lbl.get_style_context().add_class("gem-os-app-label")
            dot = Gtk.DrawingArea()
            dot.set_size_request(8, 6)
            dot.connect("draw", self._on_draw_running_dot, spec.id in open_apps)
            inner.pack_start(img, False, False, 0)
            inner.pack_start(lbl, False, False, 0)
            inner.pack_start(dot, False, False, 0)
            evb.add(inner)

            st = {"aid": spec.id, "dragging": False, "moved": False, "rx": 0.0, "ry": 0.0, "ox": x0, "oy": y0, "cx": x0, "cy": y0}

            def _ff_press(w: Any, ev: Any, s: dict[str, Any] = st, sp: GemAppSpec = spec) -> bool:
                if ev.button == 3:
                    self._open_icon_menu(w, sp, context="freeform")
                    return True
                if ev.button == 1:
                    s["dragging"] = True
                    s["moved"] = False
                    s["rx"] = float(ev.x_root)
                    s["ry"] = float(ev.y_root)
                    s["ox"] = int(s["cx"])
                    s["oy"] = int(s["cy"])
                    return True
                return False

            def _ff_motion(w: Any, ev: Any, s: dict[str, Any] = st) -> bool:
                if not s["dragging"]:
                    return False
                dx = float(ev.x_root) - s["rx"]
                dy = float(ev.y_root) - s["ry"]
                if abs(dx) > 4 or abs(dy) > 4:
                    s["moved"] = True
                nx = max(0, int(round(s["ox"] + dx)))
                ny = max(0, int(round(s["oy"] + dy)))
                s["cx"], s["cy"] = nx, ny
                self._freeform_fixed.move(w, nx, ny)
                return True

            def _ff_release(_w: Any, ev: Any, s: dict[str, Any] = st, sp: GemAppSpec = spec) -> bool:
                if ev.button != 1 or not s["dragging"]:
                    return False
                s["dragging"] = False
                if s["moved"]:
                    self._mutate_layout(lambda p, k=sp.id, fx=s["cx"], fy=s["cy"]: set_canvas_tile_position(p, k, fx, fy))
                else:
                    self._on_activate(sp.id)
                return True

            evb.connect("button-press-event", _ff_press)
            evb.connect("motion-notify-event", _ff_motion)
            evb.connect("button-release-event", _ff_release)
            self._freeform_fixed.put(evb, x0, y0)
            self._freeform_widgets[spec.id] = evb
        self._freeform_fixed.show_all()

    def set_theme(self, theme: Mapping[str, Any]) -> None:
        self._theme = dict(theme)
        self.widget.queue_draw()

    def _on_draw_canvas_backdrop(self, widget: Any, cr: cairo.Context) -> bool:
        alloc = widget.get_allocation()
        ink = self._theme.get("ink", (0.93, 0.95, 0.98))
        lay = self._layout()
        draw_canvas_backdrop(
            cr,
            float(alloc.width),
            float(alloc.height),
            self._get_canvas_backdrop(),
            ink=ink,
            bg_color=str(lay.get("bg_color") or ""),
            bg_image=str(lay.get("bg_image") or ""),
            bg_dim=float(lay.get("bg_dim", DEFAULT_CANVAS_BG_DIM)),
            pattern=str(lay.get("pattern") or ""),
        )
        return False

    def _on_canvas_bg_press(self, widget: Any, ev: Any) -> bool:
        if ev.button != 3:
            return False
        Gtk = self._Gtk
        lay = self._layout()
        pop = Gtk.Popover.new(widget)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        box.set_border_width(6)

        edit_lbl = "Exit Edit Canvas Mode" if self._edit_mode else "Edit Canvas & Layout..."
        box.pack_start(_make_popover_menu_btn(edit_lbl, lambda: (pop.popdown(), self.set_edit_mode(not self._edit_mode))), False, False, 0)
        box.pack_start(_make_popover_menu_btn("Change Canvas Background / Image...", lambda: (pop.popdown(), self._open_background_studio_popover(widget))), False, False, 0)
        box.pack_start(_make_popover_menu_btn("Add App to Canvas...", lambda: (pop.popdown(), self._open_app_picker_popover(widget, target="auto"))), False, False, 0)
        cur_mode = str(lay.get("mode") or "folders")
        new_grp_lbl = "New Folder..." if cur_mode == "folders" else "New Card..."
        box.pack_start(_make_popover_menu_btn(new_grp_lbl, lambda: (pop.popdown(), self._open_add_card_popover(widget))), False, False, 0)
        box.pack_start(_make_popover_menu_btn("Open Apps...", lambda: (pop.popdown(), self._on_open_show_apps())), False, False, 0)

        box.pack_start(Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL), False, False, 2)
        for mid, mlabel in (("folders", "App Folders"), ("cards", "Zone Cards"), ("grid", "Icon Grid"), ("freeform", "Freeform XY"), ("blank", "Blank Zen")):
            mark = "✓ " if cur_mode == mid else "   "
            box.pack_start(_make_popover_menu_btn(f"{mark}Layout: {mlabel}", lambda m=mid: (pop.popdown(), self._switch_canvas_mode(m))), False, False, 0)

        if self._on_set_icon_pack is not None:
            box.pack_start(Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL), False, False, 2)
            cur_pack = normalize_icon_pack_id(self._get_icon_pack())
            for pack in GEM_ICON_PACKS:
                mark = "✓ " if pack.id == cur_pack else "   "
                box.pack_start(
                    _make_popover_menu_btn(
                        f"{mark}Look: {pack.label}",
                        lambda pid=pack.id: (pop.popdown(), self._on_set_icon_pack(pid)),
                    ),
                    False,
                    False,
                    0,
                )
        if self._on_set_canvas_backdrop is not None:
            box.pack_start(Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL), False, False, 2)
            cur_bd = str(lay.get("pattern") or normalize_canvas_backdrop_id(self._get_canvas_backdrop()))
            for bd in (*GEM_CANVAS_BACKDROPS, *EXTRA_CANVAS_PATTERNS):
                mark = "✓ " if bd.id == cur_bd else "   "
                def _pick_bd(bid: str = bd.id) -> None:
                    pop.popdown()
                    if bid in GEM_CANVAS_BACKDROP_BY_ID and self._on_set_canvas_backdrop is not None:
                        self._on_set_canvas_backdrop(bid)
                    self._mutate_layout(lambda p: set_canvas_style(p, pattern=bid))
                box.pack_start(_make_popover_menu_btn(f"{mark}Canvas: {bd.label}", _pick_bd), False, False, 0)

        box.pack_start(Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL), False, False, 2)
        dock_lbl = "Hide Bottom Quick Dock" if lay.get("show_quick_dock", True) else "Show Bottom Quick Dock"
        box.pack_start(_make_popover_menu_btn(dock_lbl, lambda: (pop.popdown(), self._toggle_quick_dock_visible())), False, False, 0)
        if self._get_canvas_icons():
            box.pack_start(_make_popover_menu_btn("Clear Canvas", lambda: (pop.popdown(), self._on_clear_canvas())), False, False, 0)
        box.pack_start(_make_popover_menu_btn("Reset Canvas to Default", lambda: (pop.popdown(), self._reset_all_canvas_edits())), False, False, 0)
        if self._on_open_look_settings is not None:
            box.pack_start(_make_popover_menu_btn("App Look Settings...", lambda: (pop.popdown(), self._on_open_look_settings())), False, False, 0)
        box.pack_start(_make_popover_menu_btn("Canvas & Bar Settings...", lambda: (pop.popdown(), self._on_activate("settings:dock"))), False, False, 0)
        box.show_all()
        pop.add(box)
        _track_popover(self._open_popovers, pop)
        pop.popup()
        return True

    def _open_icon_menu(
        self,
        widget: Any,
        spec: GemAppSpec,
        *,
        context: str = "grid",
        zone_id: str | None = None,
        item_idx: int = 0,
    ) -> None:
        Gtk = self._Gtk
        lay = self._layout()
        disp_lbl = self._app_label(spec, lay)
        is_pinned = spec.id in self._get_pins()
        in_dock = spec.id in (lay.get("quick_dock_ids") or ())
        pop = Gtk.Popover.new(widget)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        box.set_border_width(6)

        def _act(fn: Callable[[], None]) -> Callable[[], None]:
            def _run() -> None:
                pop.popdown()
                fn()
            return _run

        box.pack_start(_make_popover_menu_btn(f"Open {disp_lbl}", _act(lambda: self._on_activate(spec.id))), False, False, 0)
        box.pack_start(_make_popover_menu_btn("Open on New Workspace", _act(lambda: self._on_open_new_workspace(spec.id))), False, False, 0)
        if spec.supports_popout:
            box.pack_start(_make_popover_menu_btn("Open in New Window", _act(lambda: self._on_popout(spec.id))), False, False, 0)
        if self._on_open_aes_vdi_pt is not None:
            box.pack_start(
                _make_popover_menu_btn(
                    f"{disp_lbl} Presentation Team (VDI+AES Window)",
                    _act(lambda: self._on_open_aes_vdi_pt(spec.id)),
                ),
                False,
                False,
                0,
            )
        box.pack_start(Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL), False, False, 2)
        box.pack_start(
            _make_popover_menu_btn(
                "Rename Label...",
                _act(
                    lambda: self._open_inline_text_popover(
                        widget,
                        title=f"Rename {spec.label}",
                        initial=disp_lbl,
                        placeholder="Leave blank to restore default",
                        on_submit=lambda val: self._mutate_layout(lambda p: set_app_custom_label(p, spec.id, val)),
                    )
                ),
            ),
            False,
            False,
            0,
        )

        # Contextual movement & phone-style folder grouping controls (mirrors drag-and-drop)
        if context == "folder" and zone_id:
            box.pack_start(
                _make_popover_menu_btn(
                    "Move Out to Canvas",
                    _act(lambda: (self.close_folder(), self._mutate_layout(lambda p: extract_app_from_folder(p, zone_id, spec.id)))),
                ),
                False,
                False,
                0,
            )
            if item_idx > 0:
                box.pack_start(
                    _make_popover_menu_btn(
                        "Move Earlier",
                        _act(lambda: self._mutate_layout(lambda p: add_app_to_folder(p, spec.id, zone_id, item_idx - 1, source_folder_id=zone_id, remove_standalone=False))),
                    ),
                    False,
                    False,
                    0,
                )
            box.pack_start(
                _make_popover_menu_btn(
                    "Move Later",
                    _act(lambda: self._mutate_layout(lambda p: add_app_to_folder(p, spec.id, zone_id, item_idx + 1, source_folder_id=zone_id, remove_standalone=False))),
                ),
                False,
                False,
                0,
            )
            for z in lay["zones"]:
                if z["id"] != zone_id:
                    box.pack_start(
                        _make_popover_menu_btn(
                            f"Move to {z['title']}",
                            _act(lambda tz=z["id"]: self._mutate_layout(lambda p: add_app_to_folder(p, spec.id, tz, source_folder_id=zone_id, remove_standalone=False, auto_dissolve_source=True))),
                        ),
                        False,
                        False,
                        0,
                    )
        elif context == "home_app":
            box.pack_start(
                _make_popover_menu_btn(
                    "Group into New Folder...",
                    _act(lambda: self._open_app_picker_popover(widget, target="group_with", group_with_app_id=spec.id)),
                ),
                False,
                False,
                0,
            )
            for z in lay["zones"]:
                box.pack_start(
                    _make_popover_menu_btn(
                        f"Add to {z['title']}",
                        _act(lambda tz=z["id"]: self._mutate_layout(lambda p: add_app_to_folder(p, spec.id, tz, remove_standalone=True))),
                    ),
                    False,
                    False,
                    0,
                )
            if item_idx > 0:
                box.pack_start(
                    _make_popover_menu_btn("Move Left", _act(lambda: self._mutate_layout(lambda p: reorder_home_item(p, "app", spec.id, delta=-1)))),
                    False,
                    False,
                    0,
                )
            box.pack_start(
                _make_popover_menu_btn("Move Right", _act(lambda: self._mutate_layout(lambda p: reorder_home_item(p, "app", spec.id, delta=1)))),
                False,
                False,
                0,
            )
        elif context == "zone" and zone_id:
            if item_idx > 0:
                box.pack_start(
                    _make_popover_menu_btn("Move Up", _act(lambda: self._mutate_layout(lambda p: move_zone_app(p, spec.id, zone_id, item_idx - 1, source_zone_id=zone_id)))),
                    False, False, 0,
                )
            box.pack_start(
                _make_popover_menu_btn("Move Down", _act(lambda: self._mutate_layout(lambda p: move_zone_app(p, spec.id, zone_id, item_idx + 1, source_zone_id=zone_id)))),
                False, False, 0,
            )
            for z in lay["zones"]:
                if z["id"] != zone_id:
                    box.pack_start(
                        _make_popover_menu_btn(
                            f"Move to {z['title']}",
                            _act(lambda tz=z["id"]: self._mutate_layout(lambda p: move_zone_app(p, spec.id, tz, source_zone_id=zone_id))),
                        ),
                        False, False, 0,
                    )
        elif context == "dock":
            if item_idx > 0:
                box.pack_start(
                    _make_popover_menu_btn("Move Left in Dock", _act(lambda: self._mutate_layout(lambda p: reorder_quick_dock_app(p, spec.id, delta=-1)))),
                    False, False, 0,
                )
            box.pack_start(
                _make_popover_menu_btn("Move Right in Dock", _act(lambda: self._mutate_layout(lambda p: reorder_quick_dock_app(p, spec.id, delta=1)))),
                False, False, 0,
            )
        elif context == "grid":
            if item_idx > 0:
                box.pack_start(
                    _make_popover_menu_btn("Move Earlier", _act(lambda: self._on_grid_drop_at(item_idx - 1, f"grid:{spec.id}"))),
                    False, False, 0,
                )
            box.pack_start(
                _make_popover_menu_btn("Move Later", _act(lambda: self._on_grid_drop_at(item_idx + 1, f"grid:{spec.id}"))),
                False, False, 0,
            )

        box.pack_start(Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL), False, False, 2)
        dock_act = "Remove from Quick Dock" if in_dock else "Add to Quick Dock"
        box.pack_start(_make_popover_menu_btn(dock_act, _act(lambda: self._mutate_layout(lambda p: toggle_quick_dock_app(p, spec.id)))), False, False, 0)
        pin_lbl = "Unpin from Bar" if is_pinned else "Pin to Bar"
        box.pack_start(_make_popover_menu_btn(pin_lbl, _act(lambda: self._on_toggle_pin(spec.id))), False, False, 0)
        if self._on_set_app_look is not None:
            box.pack_start(
                _make_popover_menu_btn(
                    "App Look...",
                    _act(
                        lambda: _open_app_look_popover(
                            widget,
                            spec,
                            global_pack=self._get_icon_pack(),
                            app_looks=self._get_app_looks(),
                            on_set_app_look=self._on_set_app_look,
                            on_choose_custom_icon=self._on_choose_custom_icon,
                            on_open_look_settings=self._on_open_look_settings,
                            open_popovers=self._open_popovers,
                        )
                    ),
                ),
                False,
                False,
                0,
            )
        box.pack_start(Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL), False, False, 2)
        if context == "folder" and zone_id:
            box.pack_start(
                _make_popover_menu_btn("Remove from Folder", _act(lambda: self._mutate_layout(lambda p: remove_zone_app(p, zone_id, spec.id)))),
                False, False, 0,
            )
        elif context == "home_app":
            box.pack_start(
                _make_popover_menu_btn("Remove from Canvas", _act(lambda: self._mutate_layout(lambda p: remove_standalone_home_app(p, spec.id)))),
                False, False, 0,
            )
        elif context == "zone" and zone_id:
            box.pack_start(
                _make_popover_menu_btn("Remove from Card", _act(lambda: self._mutate_layout(lambda p: remove_zone_app(p, zone_id, spec.id)))),
                False, False, 0,
            )
        elif context != "dock":
            box.pack_start(_make_popover_menu_btn("Remove from Canvas", _act(lambda: self._on_remove_from_canvas(spec.id))), False, False, 0)
        if self._on_offload_app is not None and spec.id not in {"app_store", "profiles", "settings", "canvas", "help"}:
            box.pack_start(
                _make_popover_menu_btn("Offload App (Keep Data)", _act(lambda: self._on_offload_app(spec.id))),
                False,
                False,
                0,
            )
        box.show_all()
        pop.add(box)
        _track_popover(self._open_popovers, pop)
        pop.popup()

    def _on_draw_running_dot(self, widget: Any, cr: cairo.Context, is_running: Any) -> bool:
        running = bool(is_running()) if callable(is_running) else bool(is_running)
        if not running:
            return False
        alloc = widget.get_allocation()
        ink = self._theme.get("ink", (0.95, 0.96, 0.98))
        cr.set_source_rgba(ink[0], ink[1], ink[2], 0.94)
        cr.arc(alloc.width * 0.5, alloc.height * 0.5, 2.3, 0.0, 2.0 * math.pi)
        cr.fill()
        return False

    def refresh(self) -> None:
        Gtk, Pango = self._Gtk, self._Pango
        hidden = set(self._get_hidden_apps()) - {"app_store", "profiles", "settings", "canvas", "help"}
        icons = [aid for aid in self._get_canvas_icons() if aid in GEM_APP_BY_ID and aid not in hidden]
        open_apps = self._get_open_apps()
        scale = max(1, int(self.widget.get_scale_factor() or 1))
        pack_id = self._get_icon_pack()
        app_looks = self._get_app_looks()
        lay = self._layout()
        look_sig = tuple(sorted((str(k), str(v)) for k, v in app_looks.items()))
        lbl_sig = tuple(sorted((str(k), str(v)) for k, v in (lay.get("app_labels") or {}).items()))

        if not hasattr(self, "_tile_state_key"):
            self._tile_state_key = None
            self._tile_open_state: dict[str, bool] = {}
            self._tile_dots: dict[str, Any] = {}
            self._tile_full_rebuilds: int = 0
            self._tile_in_place_updates: int = 0

        self._sync_edit_bar_state(lay)
        self._rebuild_quick_dock(scale=scale, pack_id=pack_id, app_looks=app_looks, open_apps=open_apps, lay=lay)

        mode = str(lay.get("mode") or "folders")
        if mode == "blank":
            self.close_folder()
            self._stack.set_visible_child_name("blank")
            self.widget.queue_draw()
            return

        if mode == "freeform":
            self.close_folder()
            ff_icons = icons if icons else [a for z in lay["zones"] for a in z["app_ids"] if a not in hidden]
            if not ff_icons:
                ff_icons = [str(it["app_id"]) for it in lay.get("home_items") or () if it.get("kind") == "app" and it.get("app_id") not in hidden]
            self._rebuild_freeform_canvas(
                list(dict.fromkeys(ff_icons)),
                scale=scale,
                pack_id=pack_id,
                app_looks=app_looks,
                open_apps=open_apps,
                lay=lay,
            )
            self._stack.set_visible_child_name("freeform")
            self.widget.queue_draw()
            return

        if not icons and mode in ("folders", "cards"):
            if self._tile_widgets:
                for child in list(self.flow.get_children()):
                    self.flow.remove(child)
                self._tile_widgets.clear()
                self._tile_dots.clear()
                self._tile_open_state.clear()
                self._tile_state_key = None
            if mode == "folders":
                self._rebuild_folder_home(scale=scale, pack_id=pack_id, app_looks=app_looks, open_apps=open_apps, lay=lay)
            else:
                self._rebuild_spatial_home(scale=scale, pack_id=pack_id, app_looks=app_looks, open_apps=open_apps, lay=lay)
            self._stack.set_visible_child_name("empty")
            self.widget.queue_draw()
            return

        self.close_folder()
        grid_icons = icons if icons else list(dict.fromkeys(a for z in lay["zones"] for a in z["app_ids"] if a not in hidden))
        if not grid_icons:
            grid_icons = [str(it["app_id"]) for it in lay.get("home_items") or () if it.get("kind") == "app" and it.get("app_id") not in hidden]
        tile_icon_sz = max(36, min(64, int(lay.get("icon_size", 36)) + 18))

        # Balma & Fitler retained OBJECT[] discipline: mutate state flags in-place when icon set/look unchanged
        new_key = (tuple(grid_icons), tuple(sorted(hidden)), scale, pack_id, look_sig, lbl_sig, tile_icon_sz)
        if self._tile_state_key == new_key and len(self._tile_widgets) == len(grid_icons):
            for aid in grid_icons:
                now_open = aid in open_apps
                if self._tile_open_state.get(aid) != now_open:
                    self._tile_open_state[aid] = now_open
                    dot = self._tile_dots.get(aid)
                    if dot is not None:
                        dot.queue_draw()
            self._tile_in_place_updates += 1
            self._stack.set_visible_child_name("icons")
            return

        for child in list(self.flow.get_children()):
            self.flow.remove(child)
        self._tile_widgets.clear()
        self._tile_dots.clear()
        self._tile_open_state.clear()

        for g_idx, aid in enumerate(grid_icons):
            spec = GEM_APP_BY_ID[aid]
            disp_lbl = self._app_label(spec, lay)
            role = app_role_cue(spec.id, spec.description)
            btn = Gtk.Button()
            btn.set_relief(Gtk.ReliefStyle.NONE)
            btn.set_can_focus(False)
            btn.get_style_context().add_class("gem-os-app-tile")
            self._set_a11y(btn, f"gem-app:{spec.id}", f"{disp_lbl} ({app_spatial_zone(spec.id)}): {role}")
            self._setup_drag_source(btn, f"grid:{spec.id}")
            self._setup_drop_target(btn, lambda payload, ti=g_idx: self._on_grid_drop_at(ti, payload))

            inner = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
            inner.set_halign(Gtk.Align.CENTER)
            inner.set_valign(Gtk.Align.CENTER)
            img = Gtk.Image.new_from_surface(
                render_app_icon_surface(spec.id, spec.accent, size=tile_icon_sz, scale=scale, pack_id=pack_id, app_looks=app_looks)
            )
            lbl = Gtk.Label(label=disp_lbl)
            lbl.set_ellipsize(Pango.EllipsizeMode.END)
            lbl.set_max_width_chars(13)
            lbl.get_style_context().add_class("gem-os-app-label")

            self._tile_open_state[spec.id] = spec.id in open_apps
            run_dot = Gtk.DrawingArea()
            run_dot.set_size_request(8, 6)
            run_dot.connect("draw", self._on_draw_running_dot, lambda k=spec.id: self._tile_open_state.get(k, False))
            self._tile_dots[spec.id] = run_dot

            inner.pack_start(img, False, False, 0)
            inner.pack_start(lbl, False, False, 0)
            inner.pack_start(run_dot, False, False, 0)
            btn.add(inner)
            btn.connect("clicked", lambda _b, k=spec.id: self._on_activate(k))

            def _on_press(w: Any, ev: Any, sp: GemAppSpec = spec, gi: int = g_idx) -> bool:
                if ev.button == 3:
                    self._open_icon_menu(w, sp, context="grid", item_idx=gi)
                    return True
                return False

            btn.connect("button-press-event", _on_press)
            self.flow.add(btn)
            self._tile_widgets[spec.id] = btn

        self._tile_state_key = new_key
        self._tile_full_rebuilds += 1
        self.flow.show_all()
        self._stack.set_visible_child_name("icons")
        self.widget.queue_draw()


class GemShowAppsOverlay:
    """100% Opaque Full-Window GNOME-Structured Show Apps & Dynamic Workspaces Overview."""

    THUMB_W = 216
    THUMB_H = 122

    def __init__(
        self,
        *,
        get_pins: Callable[[], list[str]],
        get_canvas_icons: Callable[[], list[str]],
        get_open_apps: Callable[[], set[str]],
        get_workspaces: Callable[[], tuple[list[GemWorkspace], int]],
        on_activate: Callable[[str], None],
        on_open_new_workspace: Callable[[str], None],
        on_popout: Callable[[str], None],
        on_toggle_pin: Callable[[str], bool],
        on_toggle_canvas: Callable[[str], bool],
        on_select_workspace: Callable[[int], None],
        on_close_workspace: Callable[[int], None],
        on_create_workspace: Callable[[], Any] | None = None,
        on_new_window: Callable[[], Any] | None = None,
        on_close: Callable[[], None],
        get_icon_pack: Callable[[], str] | None = None,
        get_app_looks: Callable[[], dict[str, str]] | None = None,
        on_set_app_look: Callable[[str, str | None], None] | None = None,
        on_choose_custom_icon: Callable[[str], None] | None = None,
        on_open_look_settings: Callable[[], None] | None = None,
        on_open_rome_workspace: Callable[[str], None] | None = None,
        on_open_aes_vdi_pt: Callable[[str], None] | None = None,
        get_hidden_apps: Callable[[], set[str]] | None = None,
        on_offload_app: Callable[[str], bool] | None = None,
    ) -> None:
        Gtk, Gdk, GLib, Pango = _import_gtk()
        self._Gtk = Gtk
        self._Gdk = Gdk
        self._GLib = GLib
        self._Pango = Pango

        self._get_pins = get_pins
        self._get_canvas_icons = get_canvas_icons
        self._get_open_apps = get_open_apps
        self._get_workspaces = get_workspaces
        self._on_activate = on_activate
        self._on_open_new_workspace = on_open_new_workspace
        self._on_popout = on_popout
        self._on_toggle_pin = on_toggle_pin
        self._on_toggle_canvas = on_toggle_canvas
        self._on_select_workspace = on_select_workspace
        self._on_close_workspace = on_close_workspace
        self._on_create_workspace = on_create_workspace
        self._on_new_window = on_new_window
        self._on_close = on_close
        self._get_icon_pack = get_icon_pack or (lambda: DEFAULT_ICON_PACK)
        self._get_app_looks = get_app_looks or (lambda: {})
        self._on_set_app_look = on_set_app_look
        self._on_choose_custom_icon = on_choose_custom_icon
        self._on_open_look_settings = on_open_look_settings
        self._on_open_rome_workspace = on_open_rome_workspace
        self._on_open_aes_vdi_pt = on_open_aes_vdi_pt
        self._get_hidden_apps = get_hidden_apps or (lambda: set())
        self._on_offload_app = on_offload_app
        self._last_intent: dict[str, Any] = {}

        self._page = 0
        self._page_count = max((spec.page for spec in GEM_APP_CATALOG), default=1) + 1
        self._show_ws_strip = True
        self._theme: dict[str, Any] = {
            "bg": (0.11, 0.12, 0.15),
            "ink": (0.93, 0.95, 0.98),
            "accent": (0.23, 0.51, 0.96),
        }
        self._current_items: list[GemAppSpec] = []
        self._tile_widgets: dict[str, Any] = {}
        self._open_popovers: list[Any] = []

        self.root = Gtk.EventBox()
        self.root.set_visible_window(False)
        self.root.set_app_paintable(True)
        self.root.set_no_show_all(True)
        self.root.set_visible(False)
        self.root.connect("draw", self._on_draw_backdrop)
        self.root.connect("button-press-event", self._on_backdrop_click)
        self.root.connect("destroy", lambda *_: _close_tracked_popovers(self._open_popovers))

        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=18)
        outer.set_border_width(22)
        outer.set_halign(Gtk.Align.FILL)
        outer.set_valign(Gtk.Align.FILL)
        self.root.add(outer)

        # ---- Top Calm Spotlight Search Pill + Live Kloster A_tau Intent Cue ----
        search_col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        search_col.set_halign(Gtk.Align.CENTER)
        self.search_entry = Gtk.SearchEntry()
        self.search_entry.set_placeholder_text("Search apps, Rome OS workspaces, or intents (Enter to launch)")
        self.search_entry.set_size_request(480, 38)
        self.search_entry.get_style_context().add_class("gem-os-search")
        try:
            acc = self.search_entry.get_accessible()
            if acc is not None:
                acc.set_name("gem-spotlight:input")
                acc.set_description("Kloster A_tau=1 intent and application search")
        except Exception:
            pass
        self.search_entry.connect("changed", lambda *_: self.refresh_grid())
        self.search_entry.connect("activate", self._on_search_activate)
        self.search_entry.connect("key-press-event", self._on_search_key)

        self.intent_hint_lbl = Gtk.Label(label="")
        self.intent_hint_lbl.set_halign(Gtk.Align.CENTER)
        self.intent_hint_lbl.get_style_context().add_class("gem-os-intent-hint")
        self.intent_hint_lbl.set_no_show_all(True)
        self.intent_hint_lbl.set_visible(False)

        search_col.pack_start(self.search_entry, False, False, 0)
        search_col.pack_start(self.intent_hint_lbl, False, False, 0)
        outer.pack_start(search_col, False, False, 0)

        # ---- Horizontal Dynamic Workspaces Strip (Text-Free 16:9 Live Miniatures) ----
        self.ws_strip = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=16)
        self.ws_strip.set_halign(Gtk.Align.CENTER)
        outer.pack_start(self.ws_strip, False, False, 0)

        # ---- Named Semantic View Switcher (Replaces blind unlabeled page guessing) ----
        self.view_bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.view_bar.set_halign(Gtk.Align.CENTER)
        self._view_buttons: list[Any] = []
        for pidx, vlabel in ((0, "Core (3 Zones)"), (1, "Studio & Kernel"), (2, "AI & Web Apps"), (3, "OS & Office"), (4, "Settings")):
            vb = Gtk.Button(label=vlabel)
            vb.set_relief(Gtk.ReliefStyle.NONE)
            vb.set_can_focus(False)
            vb.get_style_context().add_class("gem-os-view-pill")
            vb.connect("clicked", lambda _b, p=pidx: self.set_page(p))
            self.view_bar.pack_start(vb, False, False, 0)
            self._view_buttons.append(vb)
        outer.pack_start(self.view_bar, False, False, 0)

        # ---- Center Paginated 5x3 App Grid + Far-Edge Chevrons ----
        grid_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)
        grid_row.set_hexpand(True)
        grid_row.set_vexpand(True)

        self.prev_btn = Gtk.Button()
        self.prev_btn.set_relief(Gtk.ReliefStyle.NONE)
        self.prev_btn.set_can_focus(False)
        self.prev_btn.set_valign(Gtk.Align.CENTER)
        self.prev_btn.get_style_context().add_class("gem-os-edge-arrow")
        self.prev_btn.add(_symbolic_icon("go-previous-symbolic", 20))
        self.prev_btn.set_tooltip_text("Previous Page")
        self.prev_btn.connect("clicked", lambda *_: self.set_page(self._page - 1))

        self.grid = Gtk.Grid()
        self.grid.set_row_spacing(22)
        self.grid.set_column_spacing(28)
        self.grid.set_column_homogeneous(True)
        self.grid.set_halign(Gtk.Align.CENTER)
        self.grid.set_valign(Gtk.Align.START)
        self.grid.set_margin_top(18)

        self.next_btn = Gtk.Button()
        self.next_btn.set_relief(Gtk.ReliefStyle.NONE)
        self.next_btn.set_can_focus(False)
        self.next_btn.set_valign(Gtk.Align.CENTER)
        self.next_btn.get_style_context().add_class("gem-os-edge-arrow")
        self.next_btn.add(_symbolic_icon("go-next-symbolic", 20))
        self.next_btn.set_tooltip_text("Next Page")
        self.next_btn.connect("clicked", lambda *_: self.set_page(self._page + 1))

        # Keep symmetric outer slots so grid remains centered even when only one arrow is shown
        left_slot = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        left_slot.set_size_request(48, -1)
        left_slot.set_valign(Gtk.Align.CENTER)
        left_slot.pack_start(self.prev_btn, False, False, 0)

        right_slot = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        right_slot.set_size_request(48, -1)
        right_slot.set_valign(Gtk.Align.CENTER)
        right_slot.pack_start(self.next_btn, False, False, 0)

        grid_sw = Gtk.ScrolledWindow()
        grid_sw.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        grid_sw.set_overlay_scrolling(True)
        grid_sw.set_propagate_natural_height(False)
        grid_sw.set_hexpand(True)
        grid_sw.set_vexpand(True)
        grid_sw.add(self.grid)

        grid_row.pack_start(left_slot, False, False, 0)
        grid_row.pack_start(grid_sw, True, True, 0)
        grid_row.pack_end(right_slot, False, False, 0)
        outer.pack_start(grid_row, True, True, 0)

        # ---- Minimal Circular Bottom Pagination Dots Only (Dynamic N-Page) ----
        self.dots_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.dots_box.set_halign(Gtk.Align.CENTER)
        self._page_dots: list[Any] = [self._make_page_dot(p) for p in range(self._page_count)]
        for dot_btn in self._page_dots:
            self.dots_box.pack_start(dot_btn, False, False, 0)
        self.dot_0 = self._page_dots[0]
        self.dot_1 = self._page_dots[1] if len(self._page_dots) > 1 else self._page_dots[0]
        outer.pack_end(self.dots_box, False, False, 2)
        self._built_once = False

    def _make_page_dot(self, page_idx: int) -> Any:
        Gtk = self._Gtk
        btn = Gtk.Button()
        btn.set_relief(Gtk.ReliefStyle.NONE)
        btn.set_can_focus(False)
        btn.get_style_context().add_class("gem-os-page-dot")
        da = Gtk.DrawingArea()
        da.set_size_request(10, 10)
        da.connect("draw", self._on_draw_page_dot, page_idx)
        btn.add(da)
        btn.connect("clicked", lambda _b, p=page_idx: self.set_page(p))
        return btn

    def _on_draw_page_dot(self, widget: Any, cr: cairo.Context, page_idx: int) -> bool:
        alloc = widget.get_allocation()
        ink = self._theme.get("ink", (0.93, 0.95, 0.98))
        alpha = 0.95 if self._page == page_idx else 0.32
        cr.set_source_rgba(ink[0], ink[1], ink[2], alpha)
        cr.arc(alloc.width * 0.5, alloc.height * 0.5, 3.6, 0.0, 2.0 * math.pi)
        cr.fill()
        return False

    def _on_draw_backdrop(self, widget: Any, cr: cairo.Context) -> bool:
        """100% solid opaque flat canvas derived directly from GEM's existing theme."""
        alloc = widget.get_allocation()
        w, h = float(alloc.width), float(alloc.height)
        bg = self._theme.get("bg", (0.11, 0.12, 0.15))
        lum = 0.299 * bg[0] + 0.587 * bg[1] + 0.114 * bg[2]
        if lum < 0.5:
            # Slightly calmer flat matte surface matching GEM's dark palette, 100% opaque
            cr.set_source_rgba(bg[0] * 0.86, bg[1] * 0.86, bg[2] * 0.88, 1.0)
        else:
            cr.set_source_rgba(bg[0], bg[1], bg[2], 1.0)
        cr.rectangle(0, 0, w, h)
        cr.fill()
        return False

    def _on_draw_ws_thumb(self, widget: Any, cr: cairo.Context, ws: GemWorkspace, is_active: bool) -> bool:
        alloc = widget.get_allocation()
        w, h = float(alloc.width), float(alloc.height)
        if w < 4 or h < 4:
            return False
        cr.save()
        _rounded_rect(cr, 0.0, 0.0, w, h, 7.0)
        cr.clip()

        if not ws.is_empty and ws.thumbnail is not None:
            tw = float(ws.thumbnail.get_width())
            th = float(ws.thumbnail.get_height())
            if tw > 0 and th > 0:
                cr.save()
                cr.scale(w / tw, h / th)
                cr.set_source_surface(ws.thumbnail, 0.0, 0.0)
                cr.paint()
                cr.restore()
            else:
                self._draw_fallback_ws_art(cr, w, h, ws.is_empty, ws.page)
        else:
            self._draw_fallback_ws_art(cr, w, h, ws.is_empty, ws.page)
        cr.restore()

        # Subtle crisp rim around thumbnail (no harsh blue box)
        ink = self._theme.get("ink", (0.93, 0.95, 0.98))
        _rounded_rect(cr, 0.5, 0.5, w - 1.0, h - 1.0, 7.0)
        cr.set_line_width(1.0)
        cr.set_source_rgba(ink[0], ink[1], ink[2], 0.24 if is_active else 0.12)
        cr.stroke()
        return False

    def _draw_fallback_ws_art(self, cr: cairo.Context, w: float, h: float, is_empty: bool, page: str) -> None:
        # Clean matte dark desktop surface with subtle Blue/Pink optical wave curves (zero text)
        bg = self._theme.get("bg", (0.09, 0.10, 0.12))
        cr.set_source_rgb(max(0.05, bg[0] * 0.65), max(0.05, bg[1] * 0.65), max(0.07, bg[2] * 0.72))
        cr.rectangle(0, 0, w, h)
        cr.fill()

        if is_empty:
            # Subtle GNOME-style empty desktop wave curves in GEM Blue & Pink + centered "+" badge
            for i in range(6):
                t = i / 5.0
                cr.set_line_width(1.0)
                cr.set_source_rgba(0.23 + 0.68 * t, 0.51 - 0.22 * t, 0.96 - 0.36 * t, 0.26)
                cr.move_to(0, h * (0.35 + 0.08 * i))
                cr.curve_to(w * 0.35, h * (0.12 + 0.12 * i), w * 0.68, h * (0.88 - 0.09 * i), w, h * (0.48 + 0.06 * i))
                cr.stroke()
            cx, cy = w * 0.5, h * 0.5
            cr.set_source_rgba(0.08, 0.09, 0.12, 0.72)
            cr.arc(cx, cy, 16.0, 0.0, 2.0 * math.pi)
            cr.fill_preserve()
            cr.set_source_rgba(0.38, 0.65, 0.98, 0.72)
            cr.set_line_width(1.3)
            cr.stroke()
            cr.set_source_rgba(0.95, 0.97, 1.0, 0.94)
            cr.set_line_width(2.0)
            cr.move_to(cx - 6.5, cy)
            cr.line_to(cx + 6.5, cy)
            cr.move_to(cx, cy - 6.5)
            cr.line_to(cx, cy + 6.5)
            cr.stroke()
            return

        # Clean miniature split-pane workspace sketch when offscreen/headless
        cr.set_source_rgba(0.06, 0.07, 0.09, 0.92)
        cr.rectangle(4, 4, w * 0.40, h - 8)
        cr.fill()
        cr.set_source_rgba(0.11, 0.12, 0.16, 0.92)
        cr.rectangle(w * 0.43, 4, w * 0.55, h - 8)
        cr.fill()
        for idx, frac in enumerate((0.46, 0.38, 0.44, 0.30)):
            y = 14 + idx * 14
            cr.set_source_rgba(0.93, 0.28, 0.60, 0.75)
            _rounded_rect(cr, w * 0.46, y, 22, 7, 3.5)
            cr.fill()
            cr.set_source_rgba(0.75, 0.80, 0.88, 0.28)
            cr.rectangle(w * 0.46 + 28, y + 1, w * frac * 0.55, 5)
            cr.fill()
        if page in ("dashboard", "optics", "sunburst"):
            cr.set_source_rgba(0.23, 0.51, 0.96, 0.75)
            cr.arc(w * 0.72, h * 0.72, 16, 0, 2 * math.pi)
            cr.stroke()

    def _on_backdrop_click(self, _w: Any, ev: Any) -> bool:
        if ev.button == 1:
            self._on_close()
            return True
        return False

    def _on_search_key(self, _w: Any, ev: Any) -> bool:
        if ev.keyval == self._Gdk.KEY_Escape:
            self._on_close()
            return True
        return False

    def _on_search_activate(self, _entry: Any) -> None:
        target = (self._last_intent or {}).get("target") if isinstance(self._last_intent, Mapping) else None
        if isinstance(target, Mapping) and target.get("kind") == "rome_workspace" and self._on_open_rome_workspace is not None:
            ws = str(target.get("rome_workspace") or "desktop")
            self._on_close()
            self._on_open_rome_workspace(ws)
            return
        if isinstance(target, Mapping) and target.get("app_id") and (self._last_intent or {}).get("decision_gate") == "COMMIT":
            self._launch(str(target["app_id"]))
            return
        if self._current_items:
            self._launch(self._current_items[0].id)

    def _launch(self, app_id: str) -> None:
        self._on_close()
        self._on_activate(app_id)

    def set_theme(self, theme: Mapping[str, Any]) -> None:
        self._theme = dict(theme)
        self.root.queue_draw()

    def set_show_workspace_strip(self, show: bool) -> None:
        self._show_ws_strip = bool(show)
        self.ws_strip.set_no_show_all(not self._show_ws_strip)
        self.ws_strip.set_visible(self._show_ws_strip)

    def set_page(self, page: int) -> None:
        self._page = max(0, min(self._page_count - 1, int(page)))
        self.refresh_grid()

    def open(self) -> None:
        self._built_once = True
        self.refresh_workspaces()
        self.search_entry.set_text("")
        self.refresh_grid()
        self.root.set_no_show_all(False)
        self.root.show_all()
        self.ws_strip.set_visible(self._show_ws_strip)
        self._sync_pager_visibility()
        self._GLib.idle_add(self.search_entry.grab_focus)

    def close(self) -> None:
        _close_tracked_popovers(self._open_popovers)
        self.root.hide()
        self.root.set_no_show_all(True)

    def is_open(self) -> bool:
        return bool(self.root.get_visible())

    def refresh_workspaces(self) -> None:
        Gtk = self._Gtk
        for child in list(self.ws_strip.get_children()):
            self.ws_strip.remove(child)

        workspaces, active_idx = self._get_workspaces()
        populated_n = sum(1 for w in workspaces if not w.is_empty)

        for idx, ws in enumerate(workspaces):
            is_active = idx == active_idx
            ov = Gtk.Overlay()

            btn = Gtk.Button()
            btn.set_relief(Gtk.ReliefStyle.NONE)
            btn.set_can_focus(False)
            sc = btn.get_style_context()
            sc.add_class("gem-os-ws-thumb-btn")
            if is_active:
                sc.add_class("gem-os-ws-thumb-active")
            tip = (
                "Open New Workspace (Ctrl+Shift+N) · Adds a clean Canvas + fresh Terminal tab"
                if ws.is_empty
                else f"Workspace {idx + 1} ({ws.page.title()})"
            )
            btn.set_tooltip_text(tip)

            da = Gtk.DrawingArea()
            da.set_size_request(self.THUMB_W, self.THUMB_H)
            da.connect("draw", self._on_draw_ws_thumb, ws, is_active)
            btn.add(da)
            btn.connect("clicked", lambda _b, i=idx, empty=ws.is_empty: self._on_ws_clicked(i, empty))
            ov.add(btn)

            # Subtle workspace badge at bottom-left so users immediately see WS 1, WS 2, + New
            badge_txt = "+ New Workspace" if ws.is_empty else f"WS {idx + 1} · {(ws.page or 'canvas').replace('_', ' ').title()}"
            wlbl = Gtk.Label(label=badge_txt)
            wlbl.set_halign(Gtk.Align.START)
            wlbl.set_valign(Gtk.Align.END)
            wlbl.set_margin_start(7)
            wlbl.set_margin_bottom(6)
            wlbl.get_style_context().add_class("gem-os-ws-badge")
            ov.add_overlay(wlbl)
            try:
                ov.set_overlay_pass_through(wlbl, True)
            except Exception:
                pass

            if not ws.is_empty and populated_n > 1:
                close_b = Gtk.Button()
                close_b.set_relief(Gtk.ReliefStyle.NONE)
                close_b.set_can_focus(False)
                close_b.set_halign(Gtk.Align.END)
                close_b.set_valign(Gtk.Align.START)
                close_b.set_margin_top(6)
                close_b.set_margin_end(6)
                close_b.get_style_context().add_class("gem-os-ws-close")
                close_b.add(_symbolic_icon("window-close-symbolic", 11))
                close_b.set_tooltip_text(f"Close Workspace {idx + 1}")
                close_b.connect("clicked", lambda _b, i=idx: (self._on_close_workspace(i), self.refresh_workspaces(), self.refresh_grid()))
                ov.add_overlay(close_b)

            self.ws_strip.pack_start(ov, False, False, 0)

        if self._on_new_window is not None:
            nw_btn = Gtk.Button(label="+ New Window")
            nw_btn.set_can_focus(False)
            nw_btn.set_valign(Gtk.Align.CENTER)
            nw_btn.set_tooltip_text("Open a second independent GEM OS window side-by-side or on another monitor")
            nw_btn.get_style_context().add_class("gem-os-view-pill")
            nw_btn.connect("clicked", lambda *_: (self._on_close(), self._on_new_window()))
            self.ws_strip.pack_start(nw_btn, False, False, 2)

        self.ws_strip.show_all()
        if not self._show_ws_strip:
            self.ws_strip.set_visible(False)

    def _on_ws_clicked(self, idx: int, is_empty: bool) -> None:
        if is_empty and self._on_create_workspace is not None:
            self._on_create_workspace()
            self._on_close()
            return
        self._on_select_workspace(idx)
        if is_empty:
            self.refresh_workspaces()
            self.refresh_grid()
        else:
            self._on_close()

    def _open_tile_context_menu(self, widget: Any, spec: GemAppSpec) -> None:
        Gtk = self._Gtk
        is_pinned = spec.id in self._get_pins()
        on_canvas = spec.id in self._get_canvas_icons()
        pop = Gtk.Popover.new(widget)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        box.set_border_width(6)

        def _act(fn: Callable[[], None]) -> Callable[[], None]:
            def _run() -> None:
                pop.popdown()
                fn()
            return _run

        box.pack_start(_make_popover_menu_btn(f"Open {spec.label}", _act(lambda: self._launch(spec.id))), False, False, 0)
        canvas_lbl = "Remove from Canvas" if on_canvas else "Add to Canvas"
        box.pack_start(
            _make_popover_menu_btn(canvas_lbl, _act(lambda: self._on_toggle_canvas(spec.id))),
            False,
            False,
            0,
        )
        pin_lbl = "Unpin from Bar" if is_pinned else "Pin to Bar"
        box.pack_start(
            _make_popover_menu_btn(pin_lbl, _act(lambda: (self._on_toggle_pin(spec.id), self.refresh_grid()))),
            False,
            False,
            0,
        )
        box.pack_start(
            _make_popover_menu_btn(
                "Open on New Workspace",
                _act(lambda: (self._on_close(), self._on_open_new_workspace(spec.id))),
            ),
            False,
            False,
            0,
        )
        if spec.supports_popout:
            box.pack_start(
                _make_popover_menu_btn(
                    "Open in New Window",
                    _act(lambda: (self._on_close(), self._on_popout(spec.id))),
                ),
                False,
                False,
                0,
            )
        if self._on_open_aes_vdi_pt is not None:
            box.pack_start(
                _make_popover_menu_btn(
                    f"{spec.label} Presentation Team (VDI+AES Window)",
                    _act(lambda: (self._on_close(), self._on_open_aes_vdi_pt(spec.id))),
                ),
                False,
                False,
                0,
            )
        if self._on_set_app_look is not None:
            box.pack_start(
                _make_popover_menu_btn(
                    "App Look...",
                    _act(
                        lambda: _open_app_look_popover(
                            widget,
                            spec,
                            global_pack=self._get_icon_pack(),
                            app_looks=self._get_app_looks(),
                            on_set_app_look=self._on_set_app_look,
                            on_choose_custom_icon=self._on_choose_custom_icon,
                            on_open_look_settings=(
                                (lambda: (self._on_close(), self._on_open_look_settings()))
                                if self._on_open_look_settings is not None
                                else None
                            ),
                            open_popovers=self._open_popovers,
                        )
                    ),
                ),
                False,
                False,
                0,
            )
        if self._on_offload_app is not None and spec.id not in {"app_store", "profiles", "settings", "canvas", "help"}:
            box.pack_start(Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL), False, False, 2)
            box.pack_start(
                _make_popover_menu_btn(
                    "Offload App (Keep Data)",
                    _act(lambda: (self._on_offload_app(spec.id), self.refresh_grid())),
                ),
                False,
                False,
                0,
            )
        box.show_all()
        pop.add(box)
        _track_popover(self._open_popovers, pop)
        pop.popup()

    def _show_tool_details(self, widget: Any, spec: GemAppSpec) -> None:
        Gtk, _, _, Pango = _import_gtk()
        pop = Gtk.Popover.new(widget)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        box.set_border_width(12)
        box.set_size_request(290, -1)
        t = Gtk.Label(label=f"{spec.label} ({spec.category.title()})", xalign=0)
        t.get_style_context().add_class("gem-os-settings-title")
        d = Gtk.Label(label=spec.description, xalign=0)
        d.set_line_wrap(True)
        d.set_max_width_chars(38)
        c = Gtk.Label(label=f"CLI / Path: {spec.cli_hint}", xalign=0)
        c.get_style_context().add_class("gem-os-settings-sub")
        c.set_selectable(True)
        c.set_ellipsize(Pango.EllipsizeMode.END)
        box.pack_start(t, False, False, 0)
        box.pack_start(d, False, False, 0)
        box.pack_start(c, False, False, 0)
        box.show_all()
        pop.add(box)
        _track_popover(self._open_popovers, pop)
        pop.popup()

    def _on_draw_running_dot(self, widget: Any, cr: cairo.Context, is_running: bool) -> bool:
        if not is_running:
            return False
        alloc = widget.get_allocation()
        ink = self._theme.get("ink", (0.95, 0.96, 0.98))
        cr.set_source_rgba(ink[0], ink[1], ink[2], 0.94)
        cr.arc(alloc.width * 0.5, alloc.height * 0.5, 2.3, 0.0, 2.0 * math.pi)
        cr.fill()
        return False

    def _sync_pager_visibility(self) -> None:
        query = self.search_entry.get_text().strip()
        show_pager = not bool(query)
        self.prev_btn.set_visible(show_pager and self._page > 0)
        self.next_btn.set_visible(show_pager and self._page < (self._page_count - 1))
        self.dots_box.set_visible(show_pager)
        if hasattr(self, "view_bar"):
            self.view_bar.set_visible(show_pager)
            for idx, vb in enumerate(getattr(self, "_view_buttons", ())):
                sc = vb.get_style_context()
                if idx == self._page:
                    sc.add_class("gem-os-view-pill-active")
                else:
                    sc.remove_class("gem-os-view-pill-active")
        for db in self._page_dots:
            child = db.get_child()
            if child is not None:
                child.queue_draw()

    def _build_overview_tile(
        self,
        spec: GemAppSpec,
        *,
        scale: int,
        pack_id: str,
        app_looks: dict[str, str],
        open_apps: set[str],
        compact: bool = False,
    ) -> Any:
        Gtk, _, _, Pango = _import_gtk()
        role = app_role_cue(spec.id, spec.description)
        zone_name = app_spatial_zone(spec.id)
        tip_head = f"{spec.label} ({role})" if (role and role.lower() != spec.label.lower()) else spec.label
        btn = Gtk.Button()
        btn.set_relief(Gtk.ReliefStyle.NONE)
        btn.set_can_focus(False)
        btn.get_style_context().add_class("gem-os-app-tile")
        try:
            acc = btn.get_accessible()
            if acc is not None:
                acc.set_name(f"gem-app:{spec.id}")
                acc.set_description(f"{spec.label} ({zone_name}): {role}")
        except Exception:
            pass

        inner = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        inner.set_halign(Gtk.Align.CENTER)
        inner.set_valign(Gtk.Align.CENTER)

        img = Gtk.Image.new_from_surface(
            render_app_icon_surface(
                spec.id,
                spec.accent,
                size=46 if compact else 54,
                scale=scale,
                pack_id=pack_id,
                app_looks=app_looks,
            )
        )
        lbl = Gtk.Label(label=spec.label)
        lbl.set_ellipsize(Pango.EllipsizeMode.END)
        lbl.set_max_width_chars(13)
        lbl.get_style_context().add_class("gem-os-app-label")

        run_dot = Gtk.DrawingArea()
        run_dot.set_size_request(8, 6)
        run_dot.connect("draw", self._on_draw_running_dot, spec.id in open_apps)

        inner.pack_start(img, False, False, 0)
        inner.pack_start(lbl, False, False, 0)
        inner.pack_start(run_dot, False, False, 0)
        btn.add(inner)
        btn.connect("clicked", lambda _b, k=spec.id: self._launch(k))

        def _on_press(w: Any, ev: Any, sp: GemAppSpec = spec) -> bool:
            if ev.button == 3:
                self._open_tile_context_menu(w, sp)
                return True
            return False

        btn.connect("button-press-event", _on_press)
        self._tile_widgets[spec.id] = btn
        return btn

    def refresh_grid(self) -> None:
        Gtk, _, _, _ = _import_gtk()
        query = self.search_entry.get_text().strip()
        open_apps = self._get_open_apps()

        for child in list(self.grid.get_children()):
            self.grid.remove(child)
        self._tile_widgets.clear()

        scale = max(1, int(self.root.get_scale_factor() or 1))
        pack_id = self._get_icon_pack()
        app_looks = self._get_app_looks()

        # Default View 0 (empty search): 3-Zone Enterprise Spatial Grid (Gestalt Gamma = 36 / 16 = 2.25 > phi)
        if not query:
            self._last_intent = {}
            self.intent_hint_lbl.set_text("Type to filter GEM apps & Rome OS workspaces  ·  Enter to launch  ·  Esc to close")
            self.intent_hint_lbl.set_visible(True)
        else:
            intent = resolve_ai_intent(query, app_by_id=GEM_APP_BY_ID)
            self._last_intent = intent
            tgt = intent.get("target") or {}
            gate = str(intent.get("decision_gate") or "ABSTAIN")
            if gate == "COMMIT" and tgt:
                self.intent_hint_lbl.set_text(
                    f"A_tau=1 | Phi_4={intent.get('phi_4', 0.0):.2f} | Enter -> {tgt.get('label', '')} ({tgt.get('role_cue', '')})"
                )
                self.intent_hint_lbl.set_visible(True)
            elif gate == "DISAMBIGUATE" and tgt:
                self.intent_hint_lbl.set_text(
                    f"A_tau={intent.get('a_tau', 2)} | Phi_4={intent.get('phi_4', 0.0):.2f} | Top: {tgt.get('label', '')} (refine or click)"
                )
                self.intent_hint_lbl.set_visible(True)
            else:
                self.intent_hint_lbl.set_visible(False)

        if not query and self._page == 0:
            hidden = set(self._get_hidden_apps()) - {"app_store", "profiles", "settings", "canvas", "help"}
            self._current_items = [
                GEM_APP_BY_ID[aid]
                for z in SPATIAL_ZONES
                for aid in z.app_ids
                if aid in GEM_APP_BY_ID and aid not in hidden
            ]
            self.grid.set_column_spacing(int(DEFAULT_INTER_GAP_PX))
            self.grid.set_row_spacing(int(DEFAULT_INTRA_GAP_PX))
            for z_idx, zone in enumerate(SPATIAL_ZONES):
                lane = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
                sc = lane.get_style_context()
                sc.add_class("gem-os-zone-card")
                sc.add_class(f"gem-os-zone-{zone.accent}")

                t_lbl = Gtk.Label(label=zone.title.upper(), xalign=0)
                t_lbl.get_style_context().add_class("gem-os-zone-title")
                lane.pack_start(t_lbl, False, False, 0)

                subgrid = Gtk.Grid()
                subgrid.set_row_spacing(int(DEFAULT_INTRA_GAP_PX))
                subgrid.set_column_spacing(int(DEFAULT_INTRA_GAP_PX))
                subgrid.set_column_homogeneous(True)
                vis_zone_ids = [aid for aid in zone.app_ids if aid in GEM_APP_BY_ID and aid not in hidden]
                for idx, aid in enumerate(vis_zone_ids):
                    spec = GEM_APP_BY_ID.get(aid)
                    if spec is None:
                        continue
                    btn = self._build_overview_tile(
                        spec,
                        scale=scale,
                        pack_id=pack_id,
                        app_looks=app_looks,
                        open_apps=open_apps,
                        compact=True,
                    )
                    subgrid.attach(btn, idx % 2, idx // 2, 1, 1)
                lane.pack_start(subgrid, False, False, 4)
                self.grid.attach(lane, z_idx, 0, 1, 1)

            self.grid.show_all()
            self._sync_pager_visibility()
            return

        # Instant Search across GEM apps + Linux XDG .desktop apps + Kildall KnowledgeSet (`?query`)
        hidden = set(self._get_hidden_apps()) - {"app_store", "profiles", "settings", "canvas", "help"}
        linux_matches: list[Any] = []
        ks_matches: list[dict[str, Any]] = []
        if query:
            if query.startswith("?"):
                ks_q = query[1:].strip()
                items = []
                if ks_q:
                    try:
                        from .gem_unified_spine import GemUnifiedSpine

                        ks_matches = GemUnifiedSpine().knowledge.search(ks_q, limit=5)
                    except Exception:
                        ks_matches = []
            else:
                items = [s for s in filter_app_catalog(query, page=None) if s.id not in hidden]
                try:
                    from .gem_linux_symbiote import discover_linux_desktop_apps

                    linux_matches = discover_linux_desktop_apps(query=query, limit=6)
                except Exception:
                    linux_matches = []
        elif self._page == 1:
            items = [
                GEM_APP_BY_ID[aid]
                for aid in (*STUDIO_AND_KERNEL_APP_IDS, *DYNAMIC_APP_IDS)
                if aid in GEM_APP_BY_ID and aid not in hidden
            ]
        elif self._page == 2:
            items = [GEM_APP_BY_ID[aid] for aid in AI_AND_WEB_APP_IDS if aid in GEM_APP_BY_ID and aid not in hidden]
        elif self._page == 3:
            items = [GEM_APP_BY_ID[aid] for aid in OS_AND_OFFICE_APP_IDS if aid in GEM_APP_BY_ID and aid not in hidden]
        else:
            items = [GEM_APP_BY_ID[aid] for aid in SETTINGS_SUBPAGE_IDS if aid in GEM_APP_BY_ID and aid not in hidden]

        self._current_items = items
        self.grid.set_column_spacing(22)
        self.grid.set_row_spacing(18)
        cols = 5
        shown = items[:25]
        for idx, spec in enumerate(shown):
            btn = self._build_overview_tile(
                spec,
                scale=scale,
                pack_id=pack_id,
                app_looks=app_looks,
                open_apps=open_apps,
                compact=False,
            )
            self.grid.attach(btn, idx % cols, idx // cols, 1, 1)

        if shown and len(shown) < cols:
            for c in range(len(shown), cols):
                spacer = Gtk.Box()
                spacer.set_size_request(112, 1)
                self.grid.attach(spacer, c, 0, 1, 1)

        if linux_matches:
            import shlex
            import subprocess as _subp

            row_base = (len(shown) + cols - 1) // cols if shown else 0
            hdr = Gtk.Label(label=f"LINUX HOST APPS ({len(linux_matches)} matching)", xalign=0)
            hdr.get_style_context().add_class("gem-os-settings-sub")
            self.grid.attach(hdr, 0, row_base, cols, 1)
            for l_idx, lapp in enumerate(linux_matches[:cols]):
                lbtn = Gtk.Button(label=f"Linux · {lapp.name[:20]}")
                lbtn.get_style_context().add_class("gem-os-seg-btn")
                cmd_str = lapp.exec_cmd

                def _launch_linux(_b: Any, c: str = cmd_str) -> None:
                    if os.environ.get("PYTEST_CURRENT_TEST") or os.environ.get("GEM_NO_EXTERNAL_LAUNCH") == "1":
                        self._on_close()
                        return
                    try:
                        argv = [
                            tok for tok in shlex.split(c)
                            if not (len(tok) == 2 and tok.startswith("%") and tok[1] in "fFuUdDnNickvm")
                        ]
                        if argv:
                            _subp.Popen(
                                argv,
                                stdout=_subp.DEVNULL,
                                stderr=_subp.DEVNULL,
                                start_new_session=True,
                            )
                    except Exception:
                        pass
                    self._on_close()

                lbtn.connect("clicked", _launch_linux)
                self.grid.attach(lbtn, l_idx, row_base + 1, 1, 1)

        if ks_matches:
            row_base = ((len(shown) + cols - 1) // cols if shown else 0) + (2 if linux_matches else 0)
            khdr = Gtk.Label(label=f"KNOWLEDGESET LOCAL INDEX ({len(ks_matches)} hits, 0 tokens)", xalign=0)
            khdr.get_style_context().add_class("gem-os-settings-sub")
            self.grid.attach(khdr, 0, row_base, cols, 1)
            for k_idx, hit in enumerate(ks_matches[:5]):
                klbl = Gtk.Label(
                    label=f"[{hit.get('source', 'ks')}] {hit.get('title', '')}  ·  {hit.get('snippet', '')[:88]}",
                    xalign=0,
                )
                klbl.set_selectable(True)
                klbl.get_style_context().add_class("gem-os-settings-sub")
                self.grid.attach(klbl, 0, row_base + 1 + k_idx, cols, 1)

        if not shown and not linux_matches and not ks_matches:
            tgt = (self._last_intent or {}).get("target") or {}
            if tgt.get("kind") == "rome_workspace" and self._on_open_rome_workspace is not None:
                ws_id = str(tgt.get("rome_workspace") or "desktop")
                rome_btn = Gtk.Button(label=f"Open {tgt.get('label', 'Rome OS')} ({tgt.get('role_cue', '')})")
                rome_btn.get_style_context().add_class("gem-os-seg-btn")
                rome_btn.connect("clicked", lambda _b, w=ws_id: (self._on_close(), self._on_open_rome_workspace(w)))
                self.grid.attach(rome_btn, 0, 0, cols, 1)
            else:
                empty = Gtk.Label(label=f'No tools or settings match "{query}"')
                empty.get_style_context().add_class("gem-os-settings-sub")
                self.grid.attach(empty, 0, 0, cols, 1)

        self.grid.show_all()
        self._sync_pager_visibility()


class GemSettingsView:
    """Two-column GNOME-structured full OS Settings pane (preserving GEM's existing palette)."""

    CATEGORIES: tuple[tuple[str, str, str, str], ...] = (
        ("wifi", "Wi-Fi", "settings", "network-wireless-symbolic"),
        ("network", "Network", "settings", "network-wired-symbolic"),
        ("bluetooth", "Bluetooth", "settings", "bluetooth-active-symbolic"),
        ("displays", "Displays", "settings", "video-display-symbolic"),
        ("sound", "Sound", "settings", "audio-volume-high-symbolic"),
        ("power", "Power", "settings", "battery-good-symbolic"),
        ("multitasking", "Multitasking", "settings:layout", "view-paged-symbolic"),
        ("appearance", "Appearance", "settings:dock", "preferences-desktop-wallpaper-symbolic"),
        ("dock", "Desktop & Bar", "settings:dock", "view-grid-symbolic"),
        ("look", "App Look", "settings:dock", "preferences-desktop-appearance-symbolic"),
        ("apps", "Apps", "settings", "view-app-grid-symbolic"),
        ("notifications", "Notifications", "settings", "preferences-system-notifications-symbolic"),
        ("search", "Search", "settings", "system-search-symbolic"),
        ("online_accounts", "Online Accounts", "settings", "goa-panel-symbolic"),
        ("sharing", "Sharing", "settings", "preferences-system-sharing-symbolic"),
        ("wellbeing", "Wellbeing", "settings", "weather-clear-night-symbolic"),
        ("mouse_touchpad", "Mouse & Touchpad", "settings", "input-mouse-symbolic"),
        ("keyboard", "Keyboard", "settings", "input-keyboard-symbolic"),
        ("color", "Color Management", "settings", "preferences-color-symbolic"),
        ("printers", "Printers", "settings", "printer-symbolic"),
        ("accessibility", "Accessibility", "settings:terminal", "preferences-desktop-accessibility-symbolic"),
        ("privacy_security", "Privacy & Security", "settings:safety", "security-high-symbolic"),
        ("system", "System", "settings", "emblem-system-symbolic"),
        ("layout", "Layout", "settings:layout", "view-dual-symbolic"),
        ("sessions", "Sessions", "settings:sessions", "document-properties-symbolic"),
        ("models", "Gateway", "settings:models", "network-transmit-receive-symbolic"),
        ("safety", "Safety", "settings:safety", "dialog-warning-symbolic"),
        ("terminal", "Terminal", "settings:terminal", "utilities-terminal-symbolic"),
        ("about", "About", "settings", "dialog-information-symbolic"),
    )

    def __init__(
        self,
        *,
        get_shell_prefs: Callable[[], dict[str, Any]],
        get_runtime_info: Callable[[], dict[str, Any]],
        on_set_dock_visible: Callable[[bool], None],
        on_set_workspace_strip: Callable[[bool], None],
        on_reset_dock_pins: Callable[[], None],
        on_clear_canvas: Callable[[], None],
        on_toggle_pin: Callable[[str], bool],
        on_set_layout: Callable[[str], None],
        on_toggle_detach_terminal: Callable[[], None],
        on_set_font_scale_abs: Callable[[float], None],
        on_evaluate_session: Callable[[], None],
        on_toggle_intercept: Callable[[bool], None],
        on_open_models: Callable[[], None],
        on_set_icon_pack: Callable[[str], None] | None = None,
        on_set_canvas_backdrop: Callable[[str], None] | None = None,
        on_reset_app_looks: Callable[[], None] | None = None,
        on_update_graph_prefs: Callable[[dict[str, Any]], Any] | None = None,
        get_scene_graph: Callable[[], dict[str, Any]] | None = None,
        lume_engine: Any | None = None,
        on_open_terminal_settings: Callable[[str | None], None] | None = None,
        on_dictated_text: Callable[[str], None] | None = None,
        on_select_wallpaper: Callable[[str], None] | None = None,
        get_current_wallpaper: Callable[[], str] | None = None,
        on_clear_wallpaper: Callable[[], None] | None = None,
        on_open_app: Callable[[str], None] | None = None,
        get_hf_status: Callable[[], dict[str, Any]] | None = None,
        get_github_status: Callable[[], dict[str, Any]] | None = None,
        on_set_topbar_clock_visible: Callable[[bool], None] | None = None,
        on_set_clock_format: Callable[[str], None] | None = None,
    ) -> None:
        Gtk, _, _, _ = _import_gtk()
        self._Gtk = Gtk
        self._get_shell_prefs = get_shell_prefs
        self._get_runtime_info = get_runtime_info
        self._on_set_dock_visible = on_set_dock_visible
        self._on_set_workspace_strip = on_set_workspace_strip
        self._on_reset_dock_pins = on_reset_dock_pins
        self._on_clear_canvas = on_clear_canvas
        self._on_toggle_pin = on_toggle_pin
        self._on_set_layout = on_set_layout
        self._on_toggle_detach_terminal = on_toggle_detach_terminal
        self._on_set_font_scale_abs = on_set_font_scale_abs
        self._on_evaluate_session = on_evaluate_session
        self._on_toggle_intercept = on_toggle_intercept
        self._on_open_models = on_open_models
        self._on_set_icon_pack = on_set_icon_pack or (lambda _pid: None)
        self._on_set_canvas_backdrop = on_set_canvas_backdrop or (lambda _bid: None)
        self._on_reset_app_looks = on_reset_app_looks or (lambda: None)
        self._on_update_graph_prefs = on_update_graph_prefs or (lambda _kw: None)
        self._get_scene_graph = get_scene_graph
        self._lume_engine = lume_engine
        self._on_open_terminal_settings = on_open_terminal_settings
        self._on_dictated_text = on_dictated_text
        self._on_select_wallpaper = on_select_wallpaper
        self._get_current_wallpaper = get_current_wallpaper
        self._on_clear_wallpaper = on_clear_wallpaper
        self._on_open_app = on_open_app
        self._get_hf_status = get_hf_status
        self._get_github_status = get_github_status
        self._on_set_topbar_clock_visible = on_set_topbar_clock_visible or (lambda _v: None)
        self._on_set_clock_format = on_set_clock_format or (lambda _f: None)
        self._os_panel_syncers: dict[str, Callable[[], None]] = {}
        self._lume_panel: Any = None
        self._spatial_proof_lbl: Any = None

        self.widget = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)
        self.widget.get_style_context().add_class("gem-os-settings-root")
        self._nav_buttons: dict[str, Any] = {}
        self._nav_labels: dict[str, str] = {}
        self._nav_separators: list[Any] = []
        self._pin_buttons: dict[str, Any] = {}
        self._pin_buttons_all: list[tuple[str, Any]] = []
        self._wifi_panel: Any = None
        self._network_panel: Any = None
        self._bluetooth_panel: Any = None
        self._displays_panel: Any = None
        self._layout_buttons: dict[str, Any] = {}
        self._look_pack_buttons: dict[str, Any] = {}
        self._backdrop_buttons: dict[str, Any] = {}
        self._pref_graph_buttons: dict[str, Any] = {}
        self._graph_palette_buttons: dict[str, Any] = {}
        self._clock_format_buttons: dict[str, Any] = {}
        self._overrides_summary_lbl: Any = None
        self._dock_vis_switch: Any = None
        self._topbar_clock_switch: Any = None
        self._ws_switch: Any = None
        self._intercept_switch: Any = None
        self._session_lbl: Any = None
        self._model_lbl: Any = None
        self._font_scale_widget: Any = None
        self._font_val_lbl: Any = None
        self._pins_summary_lbl: Any = None
        self._canvas_summary_lbl: Any = None
        self._suppress_controls = False

        # Ubuntu-style left navigation sidebar with top search bar + centered Settings title
        rail_outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        rail_outer.set_size_request(242, -1)
        rail_outer.get_style_context().add_class("gem-adw-rail-wrap")

        rail_hdr = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        rail_hdr.get_style_context().add_class("gem-adw-rail-hdr")
        self._rail_search_toggle = Gtk.ToggleButton()
        self._rail_search_toggle.set_relief(Gtk.ReliefStyle.NONE)
        self._rail_search_toggle.set_can_focus(False)
        self._rail_search_toggle.set_tooltip_text("Search Settings")
        self._rail_search_toggle.get_style_context().add_class("gem-adw-icon-btn")
        self._rail_search_toggle.add(_symbolic_icon("system-search-symbolic", 15))
        rail_title = Gtk.Label(label="Settings")
        rail_title.get_style_context().add_class("gem-adw-rail-title")
        rail_hdr.pack_start(self._rail_search_toggle, False, False, 0)
        rail_hdr.set_center_widget(rail_title)
        rail_outer.pack_start(rail_hdr, False, False, 0)

        self._rail_search_entry = Gtk.SearchEntry()
        self._rail_search_entry.set_placeholder_text("Search settings...")
        self._rail_search_entry.get_style_context().add_class("gem-adw-rail-search")
        self._rail_search_entry.set_no_show_all(True)
        self._rail_search_entry.hide()
        self._rail_search_entry.connect("changed", self._on_rail_search_changed)
        self._rail_search_toggle.connect("toggled", self._on_rail_search_toggled)
        rail_outer.pack_start(self._rail_search_entry, False, False, 0)

        rail_sw = Gtk.ScrolledWindow()
        rail_sw.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        rail = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        rail.get_style_context().add_class("gem-os-settings-rail")
        sep_before = {"displays", "apps", "mouse_touchpad", "accessibility", "layout"}
        for key, label, _app_id, sym_icon in self.CATEGORIES:
            if key in sep_before:
                sep = Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL)
                rail.pack_start(sep, False, False, 5)
                self._nav_separators.append(sep)
            btn = Gtk.Button()
            btn.set_relief(Gtk.ReliefStyle.NONE)
            btn.set_can_focus(False)
            btn.get_style_context().add_class("gem-os-settings-nav")
            try:
                acc = btn.get_accessible()
                if acc is not None:
                    acc.set_name(f"gem-settings:nav-{key}")
                    acc.set_description(f"GEM Settings category: {label}")
            except Exception:
                pass
            row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=11)
            row.pack_start(_symbolic_icon(sym_icon, 16), False, False, 0)
            row.pack_start(Gtk.Label(label=label, xalign=0), True, True, 0)
            btn.add(row)
            btn.connect("clicked", lambda _b, k=key: self.select_category(k))
            rail.pack_start(btn, False, False, 0)
            self._nav_buttons[key] = btn
            self._nav_labels[key] = label
        rail_sw.add(rail)
        rail_outer.pack_start(rail_sw, True, True, 0)

        self.stack = Gtk.Stack()
        self.stack.set_transition_type(Gtk.StackTransitionType.NONE)
        self.stack.set_hhomogeneous(False)
        self.stack.set_vhomogeneous(False)

        self.stack.add_named(self._build_dock_page(), "dock")
        self.stack.add_named(self._build_look_page(), "look")
        self.stack.add_named(self._build_layout_page(), "layout")
        self.stack.add_named(self._build_sessions_page(), "sessions")
        self.stack.add_named(self._build_models_page(), "models")
        self.stack.add_named(self._build_safety_page(), "safety")
        self.stack.add_named(self._build_terminal_page(), "terminal")
        self.stack.add_named(self._build_accessibility_page(), "accessibility")
        self.stack.add_named(self._build_about_page(), "about")

        # Register all 20 OS-level Settings categories cleanly via gem_os_settings_panels
        from .gem_os_settings_panels import build_os_settings_panel

        for os_cat in (
            "wifi", "network", "bluetooth", "displays", "sound", "power",
            "multitasking", "appearance", "apps", "notifications", "search",
            "online_accounts", "sharing", "wellbeing", "mouse_touchpad",
            "keyboard", "color", "printers", "privacy_security", "system",
        ):
            page_w, sync_fn = build_os_settings_panel(
                os_cat,
                wrap_page=self._wrap_page,
                pref_card=self._pref_card,
                make_pin_button=self._make_pin_button,
                on_select_wallpaper=self._on_select_wallpaper,
                get_current_wallpaper=self._get_current_wallpaper,
                on_clear_wallpaper=self._on_clear_wallpaper,
                on_open_app=self._on_open_app,
                get_hf_status=self._get_hf_status,
                get_github_status=self._get_github_status,
            )
            if os_cat == "wifi":
                self._wifi_panel = getattr(page_w, "_wifi_panel", None)
            elif os_cat == "network":
                self._network_panel = getattr(page_w, "_network_panel", None)
            elif os_cat == "bluetooth":
                self._bluetooth_panel = getattr(page_w, "_bluetooth_panel", None)
            elif os_cat == "displays":
                self._displays_panel = getattr(page_w, "_displays_panel", None)
            self.stack.add_named(page_w, os_cat)
            self._os_panel_syncers[os_cat] = sync_fn

        self.widget.pack_start(rail_outer, False, False, 0)
        self.widget.pack_start(self.stack, True, True, 0)
        self.widget.show_all()
        self.select_category("wifi")

    def _on_rail_search_toggled(self, toggle_btn: Any) -> None:
        active = bool(toggle_btn.get_active())
        sc = toggle_btn.get_style_context()
        if active:
            sc.add_class("gem-adw-icon-btn-active")
            self._rail_search_entry.set_no_show_all(False)
            self._rail_search_entry.show()
            self._rail_search_entry.grab_focus()
        else:
            sc.remove_class("gem-adw-icon-btn-active")
            self._rail_search_entry.set_text("")
            self._rail_search_entry.hide()

    def _on_rail_search_changed(self, entry: Any) -> None:
        q = str(entry.get_text() or "").strip().lower()
        for sep in self._nav_separators:
            sep.set_visible(not bool(q))
        for key, btn in self._nav_buttons.items():
            lbl = self._nav_labels.get(key, key).lower()
            btn.set_visible((not q) or (q in lbl) or (q in key.lower()))

    def _make_pin_button(self, pin_app_id: str) -> Any | None:
        if pin_app_id not in GEM_APP_BY_ID:
            return None
        Gtk = self._Gtk
        pbtn = Gtk.Button(label="Pin to Bar")
        pbtn.set_can_focus(False)
        pbtn.set_valign(Gtk.Align.CENTER)
        pbtn.get_style_context().add_class("gem-adw-pin-btn")
        pbtn.connect("clicked", lambda _b, aid=pin_app_id: (self._on_toggle_pin(aid), self.sync()))
        self._pin_buttons[pin_app_id] = pbtn
        self._pin_buttons_all.append((pin_app_id, pbtn))
        return pbtn

    def _wrap_page(self, title: str, subtitle: str, pin_app_id: str, rows: Sequence[Any]) -> Any:
        Gtk = self._Gtk
        from .gem_settings_adw import make_clamp_bin, make_page_header

        page_outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        pbtn = self._make_pin_button(pin_app_id)
        hdr, _, _ = make_page_header(title, subtitle, pin_button=pbtn)
        page_outer.pack_start(hdr, False, False, 0)

        sw = Gtk.ScrolledWindow()
        sw.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        outer.set_margin_top(6)
        outer.set_margin_bottom(28)
        for r in rows:
            outer.pack_start(r, False, False, 0)
        sw.add(make_clamp_bin(outer, max_width=620, margin_h=24))
        page_outer.pack_start(sw, True, True, 0)
        return page_outer

    def _pref_card(self, title: str, subtitle: str, control: Any, *, stacked: bool = False) -> Any:
        Gtk = self._Gtk
        if stacked:
            card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
            card.get_style_context().add_class("gem-os-settings-card")
            t = Gtk.Label(label=title, xalign=0)
            t.get_style_context().add_class("gem-os-app-label")
            s = Gtk.Label(label=subtitle, xalign=0)
            s.set_line_wrap(True)
            s.set_max_width_chars(48)
            s.get_style_context().add_class("gem-os-settings-sub")
            control.set_halign(Gtk.Align.FILL if isinstance(control, Gtk.Box) else Gtk.Align.START)
            card.pack_start(t, False, False, 0)
            card.pack_start(s, False, False, 0)
            card.pack_start(control, False, False, 0)
            return card
        card = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        card.get_style_context().add_class("gem-os-settings-card")
        tbox = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        tbox.set_valign(Gtk.Align.CENTER)
        t = Gtk.Label(label=title, xalign=0)
        t.get_style_context().add_class("gem-os-app-label")
        s = Gtk.Label(label=subtitle, xalign=0)
        s.set_line_wrap(True)
        s.set_max_width_chars(36)
        s.get_style_context().add_class("gem-os-settings-sub")
        tbox.pack_start(t, False, False, 0)
        tbox.pack_start(s, False, False, 0)
        control.set_valign(Gtk.Align.CENTER)
        card.pack_start(tbox, True, True, 0)
        card.pack_end(control, False, False, 0)
        return card

    def _build_dock_page(self) -> Any:
        Gtk = self._Gtk
        dock_sw = Gtk.Switch()
        dock_sw.connect(
            "notify::active",
            lambda sw, _ps: (not self._suppress_controls) and self._on_set_dock_visible(bool(sw.get_active())),
        )
        self._dock_vis_switch = dock_sw

        clock_sw = Gtk.Switch()
        clock_sw.connect(
            "notify::active",
            lambda sw, _ps: (not self._suppress_controls) and self._on_set_topbar_clock_visible(bool(sw.get_active())),
        )
        self._topbar_clock_switch = clock_sw

        clk_fmt_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        for fkey, flbl in (("auto", "System Auto"), ("24h", "24-Hour"), ("12h", "12-Hour")):
            fb = Gtk.Button(label=flbl)
            fb.set_can_focus(False)
            fb.get_style_context().add_class("gem-os-seg-btn")
            fb.connect("clicked", lambda _b, k=fkey: (self._on_set_clock_format(k), self.sync()))
            clk_fmt_row.pack_start(fb, False, False, 0)
            self._clock_format_buttons[fkey] = fb

        ws_sw = Gtk.Switch()
        ws_sw.connect(
            "notify::active",
            lambda sw, _ps: (not self._suppress_controls) and self._on_set_workspace_strip(bool(sw.get_active())),
        )
        self._ws_switch = ws_sw

        scale_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 85.0, 150.0, 5.0)
        scale.set_draw_value(False)
        scale.set_hexpand(True)
        scale.set_size_request(200, -1)
        val_lbl = Gtk.Label(label="100%", xalign=1)
        val_lbl.get_style_context().add_class("gem-os-settings-sub")
        self._font_scale_widget = scale
        self._font_val_lbl = val_lbl
        scale.connect("value-changed", self._on_font_slider)
        scale_row.pack_start(scale, True, True, 0)
        scale_row.pack_start(val_lbl, False, False, 0)

        pins_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self._pins_summary_lbl = Gtk.Label(label="", xalign=0)
        self._pins_summary_lbl.set_line_wrap(True)
        self._pins_summary_lbl.set_max_width_chars(46)
        self._pins_summary_lbl.get_style_context().add_class("gem-os-settings-sub")
        reset_btn = Gtk.Button(label="Clear Bar Pins")
        reset_btn.set_halign(Gtk.Align.START)
        reset_btn.set_can_focus(False)
        reset_btn.get_style_context().add_class("gem-os-seg-btn")
        reset_btn.connect("clicked", lambda *_: (self._on_reset_dock_pins(), self.sync()))
        pins_box.pack_start(self._pins_summary_lbl, False, False, 0)
        pins_box.pack_start(reset_btn, False, False, 0)

        canvas_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self._canvas_summary_lbl = Gtk.Label(label="", xalign=0)
        self._canvas_summary_lbl.set_line_wrap(True)
        self._canvas_summary_lbl.set_max_width_chars(46)
        self._canvas_summary_lbl.get_style_context().add_class("gem-os-settings-sub")
        clear_c_btn = Gtk.Button(label="Clear Canvas Icons")
        clear_c_btn.set_halign(Gtk.Align.START)
        clear_c_btn.set_can_focus(False)
        clear_c_btn.get_style_context().add_class("gem-os-seg-btn")
        clear_c_btn.connect("clicked", lambda *_: (self._on_clear_canvas(), self.sync()))
        canvas_box.pack_start(self._canvas_summary_lbl, False, False, 0)
        canvas_box.pack_start(clear_c_btn, False, False, 0)

        return self._wrap_page(
            "Canvas & Top Bar",
            "Keep your Canvas blank and Top Bar pure, or add any app to your Canvas / Pin to Bar from Show Apps.",
            "settings:dock",
            (
                self._pref_card("Show Pinned Items on Top Bar", "Turn off to show only the centered GEM logo.", dock_sw),
                self._pref_card("Show Clock in Top Bar", "Hidden by default. Toggle on to show live local date & time synced to your computer clock.", clock_sw),
                self._pref_card("Top Bar Clock Format", "Follows your system 12h/24h preference automatically or overrides cleanly.", clk_fmt_row),
                self._pref_card("Overview Dynamic Workspaces Strip", "Display live 16:9 workspace miniatures inside Show Apps.", ws_sw),
                self._pref_card("Interface Scale", "Adjust global GEM workbench font scaling cleanly.", scale_row, stacked=True),
                self._pref_card("Canvas Desktop Icons", "Right-click any app in Show Apps -> Add to Canvas.", canvas_box, stacked=True),
                self._pref_card("Pinned Bar Items", "Right-click any app or setting in Show Apps -> Pin to Bar.", pins_box, stacked=True),
            ),
        )

    def _on_font_slider(self, scale: Any) -> None:
        if self._suppress_controls:
            return
        pct = float(scale.get_value())
        if self._font_val_lbl is not None:
            self._font_val_lbl.set_text(f"{int(round(pct))}%")
        self._on_set_font_scale_abs(round(pct / 100.0, 2))

    def _build_look_page(self) -> Any:
        Gtk = self._Gtk
        pack_list = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        scale = max(1, int(self.widget.get_scale_factor() or 1))
        preview_apps = (("live", "blue"), ("optics", "blue"), ("models", "pink"))

        for pack in GEM_ICON_PACKS:
            btn = Gtk.Button()
            btn.set_relief(Gtk.ReliefStyle.NONE)
            btn.set_can_focus(False)
            btn.get_style_context().add_class("gem-os-look-card")
            btn.connect("clicked", lambda _b, pid=pack.id: (self._on_set_icon_pack(pid), self.sync()))

            row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
            # Live 3-icon visual sample strip for this App Look
            icons_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
            icons_row.set_valign(Gtk.Align.CENTER)
            for aid, acc in preview_apps:
                surf = render_app_icon_surface(aid, acc, size=34, scale=scale, pack_id=pack.id, app_looks={})
                icons_row.pack_start(Gtk.Image.new_from_surface(surf), False, False, 0)

            tbox = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
            tbox.set_valign(Gtk.Align.CENTER)
            t = Gtk.Label(label=pack.label, xalign=0)
            t.get_style_context().add_class("gem-os-app-label")
            d = Gtk.Label(label=pack.description, xalign=0)
            d.set_line_wrap(True)
            d.set_max_width_chars(38)
            d.get_style_context().add_class("gem-os-settings-sub")
            tbox.pack_start(t, False, False, 0)
            tbox.pack_start(d, False, False, 0)

            row.pack_start(icons_row, False, False, 0)
            row.pack_start(tbox, True, True, 0)
            btn.add(row)
            pack_list.pack_start(btn, False, False, 0)
            self._look_pack_buttons[pack.id] = btn

        bd_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        for bd in GEM_CANVAS_BACKDROPS:
            b = Gtk.Button(label=bd.label)
            b.set_can_focus(False)
            b.set_tooltip_text(bd.description)
            b.get_style_context().add_class("gem-os-seg-btn")
            b.connect("clicked", lambda _b, bid=bd.id: (self._on_set_canvas_backdrop(bid), self.sync()))
            bd_box.pack_start(b, False, False, 0)
            self._backdrop_buttons[bd.id] = b

        ov_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self._overrides_summary_lbl = Gtk.Label(label="", xalign=0)
        self._overrides_summary_lbl.set_line_wrap(True)
        self._overrides_summary_lbl.set_max_width_chars(46)
        self._overrides_summary_lbl.get_style_context().add_class("gem-os-settings-sub")
        reset_ov = Gtk.Button(label="Reset Per-App Overrides")
        reset_ov.set_halign(Gtk.Align.START)
        reset_ov.set_can_focus(False)
        reset_ov.get_style_context().add_class("gem-os-seg-btn")
        reset_ov.connect("clicked", lambda *_: (self._on_reset_app_looks(), self.sync()))
        ov_box.pack_start(self._overrides_summary_lbl, False, False, 0)
        ov_box.pack_start(reset_ov, False, False, 0)

        # Preferred Default Graph (2x5 Visual Picker) + Graph Style Palette
        graph_grid = Gtk.Grid()
        graph_grid.set_row_spacing(6)
        graph_grid.set_column_spacing(6)
        graph_grid.set_column_homogeneous(True)
        for gspec in _lazy_graph_types():
            gb = Gtk.Button()
            gb.set_relief(Gtk.ReliefStyle.NONE)
            gb.set_can_focus(False)
            gb.get_style_context().add_class("gem-os-look-card")
            vb = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
            vb.set_halign(Gtk.Align.CENTER)
            g_ico = Gtk.Image.new_from_surface(render_gallery_icon_surface(gspec.id, size=32, scale=scale, litho=False))
            g_lbl = Gtk.Label(label=gspec.short_label)
            g_lbl.get_style_context().add_class("gem-os-settings-sub")
            vb.pack_start(g_ico, False, False, 0)
            vb.pack_start(g_lbl, False, False, 0)
            gb.add(vb)
            gb.connect("clicked", lambda _b, gid=gspec.id: (self._on_update_graph_prefs({"graph_type": gid}), self.sync()))
            graph_grid.attach(gb, gspec.col, gspec.row, 1, 1)
            self._pref_graph_buttons[gspec.id] = gb

        gp_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        for pkey, plbl in (("auto", "Follow App Look"), ("optical", "GEM Optical"), ("litho_87", "Litho Hatch '87")):
            pb = Gtk.Button(label=plbl)
            pb.set_can_focus(False)
            pb.get_style_context().add_class("gem-os-seg-btn")
            pb.connect("clicked", lambda _b, pm=pkey: (self._on_update_graph_prefs({"palette_mode": pm}), self.sync()))
            gp_box.pack_start(pb, False, False, 0)
            self._graph_palette_buttons[pkey] = pb

        return self._wrap_page(
            "App Look & Graph Style",
            "Choose a native icon style for Show Apps, Canvas icons, and open app headers, and pick your preferred default Graph Gallery view.",
            "settings:dock",
            (
                self._pref_card("Global App Icon Pack", "Switch instantaneously across all 25 GEM apps and settings.", pack_list, stacked=True),
                self._pref_card("Preferred Default Graph", "Choose which of the 10 live telemetry graphs opens first inside Graphs.", graph_grid, stacked=True),
                self._pref_card("Graph Style Palette", "Follow App Look renders Litho Hatch '87 automatically whenever Litho Plate '87 is active.", gp_box, stacked=True),
                self._pref_card("Canvas Desktop Backdrop", "Optional low-opacity architectural backdrop on the blank Canvas.", bd_box, stacked=True),
                self._pref_card("Per-App Custom Looks", "Right-click any app icon -> App Look... to assign a unique pack or custom local image.", ov_box, stacked=True),
            ),
        )

    def _build_layout_page(self) -> Any:
        Gtk = self._Gtk
        lay_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
        for key, lbl in (("bp_right", "CLI Left"), ("bp_left", "CLI Right"), ("3col", "3-Col"), ("2col", "Focus")):
            b = Gtk.Button(label=lbl)
            b.set_can_focus(False)
            b.get_style_context().add_class("gem-os-seg-btn")
            b.connect("clicked", lambda _b, k=key: (self._on_set_layout(k), self.sync()))
            lay_box.pack_start(b, False, False, 0)
            self._layout_buttons[key] = b

        det_btn = Gtk.Button(label="Detach / Re-Dock CLI")
        det_btn.set_can_focus(False)
        det_btn.get_style_context().add_class("gem-os-seg-btn")
        det_btn.connect("clicked", lambda *_: self._on_toggle_detach_terminal())

        proof_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self._spatial_proof_lbl = Gtk.Label(label="", xalign=0)
        self._spatial_proof_lbl.set_line_wrap(True)
        self._spatial_proof_lbl.set_max_width_chars(56)
        self._spatial_proof_lbl.get_style_context().add_class("gem-os-spatial-proof")
        proof_box.pack_start(self._spatial_proof_lbl, False, False, 0)
        if self._get_scene_graph is not None:
            copy_sg_btn = Gtk.Button(label="Copy AI Scene Graph JSON")
            copy_sg_btn.set_halign(Gtk.Align.START)
            copy_sg_btn.set_can_focus(False)
            copy_sg_btn.get_style_context().add_class("gem-os-seg-btn")
            copy_sg_btn.connect("clicked", lambda *_: self._copy_scene_graph_to_clipboard())
            proof_box.pack_start(copy_sg_btn, False, False, 0)

        return self._wrap_page(
            "Workspace & Layout",
            "Arrange your embedded terminal and workbench panes or pop out onto Monitor 2.",
            "settings:layout",
            (
                self._pref_card("Split Orientation", "Choose how the native CLI terminal and GEM panes sit side by side.", lay_box, stacked=True),
                self._pref_card("Dual-Monitor Pop-Out", "Detach the terminal into its own independent window (Ctrl+Shift+D).", det_btn, stacked=True),
                self._pref_card("9-Law Spatial Geometry Proof", "Live mathematical verification of human + AI navigation invariants.", proof_box, stacked=True),
            ),
        )

    def _copy_scene_graph_to_clipboard(self) -> None:
        if self._get_scene_graph is None:
            return
        try:
            import json
            Gtk, Gdk, _, _ = _import_gtk()
            payload = json.dumps(self._get_scene_graph(), indent=2, ensure_ascii=True)
            cb = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)
            cb.set_text(payload, -1)
        except Exception:
            pass

    def _build_sessions_page(self) -> Any:
        Gtk = self._Gtk
        self._session_lbl = Gtk.Label(label="", xalign=1)
        self._session_lbl.get_style_context().add_class("gem-os-settings-sub")
        eval_btn = Gtk.Button(label="Evaluate Active Session")
        eval_btn.set_can_focus(False)
        eval_btn.get_style_context().add_class("gem-os-seg-btn")
        eval_btn.connect("clicked", lambda *_: self._on_evaluate_session())
        return self._wrap_page(
            "Sessions & Ledger",
            "Tamper-evident SQLite WAL and SHA-384 event chain diagnostics.",
            "settings:sessions",
            (
                self._pref_card("Active Session", "Current directory and sealed event count.", self._session_lbl),
                self._pref_card("0-Token Session Evaluator", "Run SHA-384 integrity, A_tau catch yield, and Pareto routing diagnostics.", eval_btn),
            ),
        )

    def _build_models_page(self) -> Any:
        Gtk = self._Gtk
        self._model_lbl = Gtk.Label(label="", xalign=1)
        self._model_lbl.get_style_context().add_class("gem-os-settings-sub")
        sw = Gtk.Switch()
        sw.connect(
            "notify::active",
            lambda s, _ps: (not self._suppress_controls) and self._on_toggle_intercept(bool(s.get_active())),
        )
        self._intercept_switch = sw
        open_rack = Gtk.Button(label="Open Model Rack")
        open_rack.set_can_focus(False)
        open_rack.get_style_context().add_class("gem-os-seg-btn")
        open_rack.connect("clicked", lambda *_: self._on_open_models())
        return self._wrap_page(
            "Models & Gateway",
            "Local Ollama (:11434), llama-server (:8088), and live Intercept Proxy (:8790).",
            "settings:models",
            (
                self._pref_card("Active Target Model", "Default local or hosted model spec for probes.", self._model_lbl),
                self._pref_card("Intercept Proxy (:8790)", "Pause incoming OpenAI-compatible inference requests for live inspection.", sw),
                self._pref_card("Model Rack", "Inspect installed local GGUFs, logprob capabilities, and Hugging Face pulls.", open_rack),
            ),
        )

    def _build_safety_page(self) -> Any:
        Gtk = self._Gtk
        tau_lbl = Gtk.Label(label="tau = 0.12 (frozen)", xalign=1)
        tau_lbl.get_style_context().add_class("gem-os-settings-sub")
        inv_lbl = Gtk.Label(
            label=(
                "advisory_only=True | clinical_action_authorized=False | cure_claim=False\n"
                "wet_lab_validation_required=True | sentience_claimed=False | l5_agi_qualified=False"
            ),
            xalign=0,
        )
        inv_lbl.set_line_wrap(True)
        inv_lbl.get_style_context().add_class("gem-os-settings-sub")
        return self._wrap_page(
            "Safety & Guardrails",
            "Foundational axiom: measurement != evidence != belief update != action.",
            "settings:safety",
            (
                self._pref_card("Distributional Threshold", "Pre-registered superlevel-set floor for A_tau(p) and Theorem 69 margin alerts.", tau_lbl),
                self._pref_card("Constitutional Invariants", "Non-clinical computational research boundaries enforced on every receipt.", inv_lbl),
            ),
        )

    def _build_terminal_page(self) -> Any:
        Gtk = self._Gtk
        agents_lbl = Gtk.Label(label="Antigravity · Claude Code · Codex CLI", xalign=1)
        agents_lbl.get_style_context().add_class("gem-os-settings-sub")
        det_btn = Gtk.Button(label="Pop Out Terminal")
        det_btn.set_can_focus(False)
        det_btn.get_style_context().add_class("gem-os-seg-btn")
        det_btn.connect("clicked", lambda *_: self._on_toggle_detach_terminal())
        pref_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        open_term_btn = Gtk.Button(label="Terminal Settings (Ctrl+,)")
        open_term_btn.set_can_focus(False)
        open_term_btn.get_style_context().add_class("gem-os-seg-btn")
        open_term_btn.connect("clicked", lambda *_: self._on_open_terminal_settings and self._on_open_terminal_settings(None))
        open_lume_btn = Gtk.Button(label="Lume Voice & Accessibility")
        open_lume_btn.set_can_focus(False)
        open_lume_btn.get_style_context().add_class("gem-os-seg-btn")
        open_lume_btn.connect("clicked", lambda *_: self.select_category("accessibility"))
        pref_box.pack_start(open_term_btn, False, False, 0)
        pref_box.pack_start(open_lume_btn, False, False, 0)
        return self._wrap_page(
            "Terminal & Agents",
            "Native VTE 2.91 embedded shell running your local coding agents beside live optics and Lume voice accessibility.",
            "settings:terminal",
            (
                self._pref_card("Supported Agent Tabs", "Switch or spawn isolated CLI tabs directly in the left pane.", agents_lbl),
                self._pref_card("Terminal & Lume Config", "Open live terminal preferences or jump directly to Lume Voice Accessibility (Ctrl+Shift+L / S / P).", pref_box, stacked=True),
                self._pref_card("Window Mode", "Pop the terminal out onto a second monitor without dropping live traces.", det_btn),
            ),
        )

    def _build_accessibility_page(self) -> Any:
        Gtk = self._Gtk
        from .gem_os_settings_panels import open_gnome_settings_panel

        rows: list[Any] = []
        always_sw = Gtk.Switch()
        rows.append(
            self._pref_card(
                "Always Show Accessibility Menu",
                "Display quick access to Seeing, Hearing, Typing, Pointing & Clicking, and Zoom tools.",
                always_sw,
            )
        )
        os_acc_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        for lbl in ("Seeing", "Hearing", "Typing", "Pointing & Clicking", "Zoom"):
            b = Gtk.Button(label=lbl)
            b.set_can_focus(False)
            b.get_style_context().add_class("gem-os-seg-btn")
            b.connect("clicked", lambda *_: open_gnome_settings_panel("universal-access"))
            os_acc_row.pack_start(b, False, False, 0)
        rows.append(
            self._pref_card(
                "OS Universal Access Controls",
                "High contrast, screen reader, visual alerts, slow/sticky keys, and desktop zoom.",
                os_acc_row,
                stacked=True,
            )
        )

        if self._lume_engine is not None:
            try:
                from .lume_settings_ui import LumeAccessibilityPanel
                self._lume_panel = LumeAccessibilityPanel(
                    self._lume_engine,
                    on_dictated_text=self._on_dictated_text,
                )
                rows.append(self._lume_panel)
            except Exception as exc:
                rows.append(Gtk.Label(label=f"Lume panel unavailable: {exc}", xalign=0))
        else:
            hint = Gtk.Label(label="Run `gem-lume` in your terminal or open Terminal Settings (Ctrl+,) to configure Lume.", xalign=0)
            hint.set_line_wrap(True)
            rows.append(hint)
        return self._wrap_page(
            "Accessibility & Lume Voice Studio",
            "Seeing, Hearing, Typing, Pointing & Clicking, Zoom, plus zero-heap C99 Lume voice reader, 120+ voices, 5-band EQ, and local dictation.",
            "settings:accessibility",
            tuple(rows),
        )

    def _build_about_page(self) -> Any:
        return self._wrap_page(
            "About GEM",
            "Made in The United States of America",
            "settings",
            (),
        )

    def select_category(self, key: str) -> None:
        target = key if key in self._nav_buttons else "wifi"
        self.stack.set_visible_child_name(target)
        for k, btn in self._nav_buttons.items():
            sc = btn.get_style_context()
            if k == target:
                sc.add_class("gem-os-settings-nav-active")
            else:
                sc.remove_class("gem-os-settings-nav-active")
        self.sync()

    def sync(self) -> None:
        if self._lume_panel is not None:
            try:
                self._lume_panel.sync_from_engine()
            except Exception:
                pass
        active_cat = str(self.stack.get_visible_child_name() or "")
        syncers = getattr(self, "_os_panel_syncers", {})
        if isinstance(syncers, dict) and active_cat in syncers:
            try:
                syncers[active_cat]()
            except Exception:
                pass
        cfg = self._get_shell_prefs()
        rt = self._get_runtime_info()
        pins = list(cfg["shell_dock_pins"])
        pins_set = set(pins)
        left_pins, right_pins = split_toolbar_pins(pins)

        cur_pack = normalize_icon_pack_id(cfg.get("shell_icon_pack"))
        for pid, btn in self._look_pack_buttons.items():
            sc = btn.get_style_context()
            sc.add_class("gem-os-look-card-active") if pid == cur_pack else sc.remove_class("gem-os-look-card-active")

        cur_bd = normalize_canvas_backdrop_id(cfg.get("shell_canvas_backdrop"))
        for bid, btn in self._backdrop_buttons.items():
            sc = btn.get_style_context()
            sc.add_class("gem-os-seg-btn-active") if bid == cur_bd else sc.remove_class("gem-os-seg-btn-active")

        g_cfg = normalize_graph_prefs(cfg.get("shell_graph_prefs"))
        for gid, btn in self._pref_graph_buttons.items():
            sc = btn.get_style_context()
            sc.add_class("gem-os-look-card-active") if gid == g_cfg["graph_type"] else sc.remove_class("gem-os-look-card-active")
        for pmode, btn in self._graph_palette_buttons.items():
            sc = btn.get_style_context()
            sc.add_class("gem-os-seg-btn-active") if pmode == g_cfg["palette_mode"] else sc.remove_class("gem-os-seg-btn-active")

        if self._overrides_summary_lbl is not None:
            ov_map = cfg.get("shell_app_looks") or {}
            if ov_map:
                parts = []
                for aid, val in ov_map.items():
                    app_lbl = GEM_APP_BY_ID[aid].label if aid in GEM_APP_BY_ID else aid
                    if val in GEM_ICON_PACK_BY_ID:
                        val_lbl = GEM_ICON_PACK_BY_ID[val].short_label
                    else:
                        val_lbl = "Custom Image"
                    parts.append(f"{app_lbl}: {val_lbl}")
                self._overrides_summary_lbl.set_text("Custom overrides: " + ", ".join(parts))
            else:
                self._overrides_summary_lbl.set_text("All apps follow the global pack.")

        cur_layout = str(rt.get("layout_mode") or "bp_right")
        for lk, btn in self._layout_buttons.items():
            sc = btn.get_style_context()
            sc.add_class("gem-os-seg-btn-active") if lk == cur_layout else sc.remove_class("gem-os-seg-btn-active")

        for aid, btn in self._pin_buttons_all:
            pinned = aid in pins_set
            btn.set_label("Pinned on Bar" if pinned else "Pin to Bar")
            sc = btn.get_style_context()
            sc.add_class("gem-os-seg-btn-active") if pinned else sc.remove_class("gem-os-seg-btn-active")

        self._suppress_controls = True
        try:
            if self._dock_vis_switch is not None:
                self._dock_vis_switch.set_active(bool(cfg["shell_dock_visible"]))
            if self._topbar_clock_switch is not None:
                self._topbar_clock_switch.set_active(bool(cfg.get("shell_show_topbar_clock", False)))
            if self._ws_switch is not None:
                self._ws_switch.set_active(bool(cfg["shell_show_workspace_strip"]))
            if self._intercept_switch is not None:
                self._intercept_switch.set_active(bool(rt.get("intercept_on", False)))
            if self._font_scale_widget is not None:
                pct = max(85.0, min(150.0, round(float(rt.get("font_scale", 1.0)) * 100.0)))
                self._font_scale_widget.set_value(pct)
                if self._font_val_lbl is not None:
                    self._font_val_lbl.set_text(f"{int(pct)}%")
        finally:
            self._suppress_controls = False

        cur_clk_fmt = str(cfg.get("shell_clock_format") or "auto")
        for fkey, btn in self._clock_format_buttons.items():
            sc = btn.get_style_context()
            sc.add_class("gem-os-seg-btn-active") if fkey == cur_clk_fmt else sc.remove_class("gem-os-seg-btn-active")

        if self._pins_summary_lbl is not None:
            l_txt = ", ".join(GEM_APP_BY_ID[a].label for a in left_pins) or "(none)"
            r_txt = ", ".join(GEM_APP_BY_ID[a].label for a in right_pins) or "(none)"
            self._pins_summary_lbl.set_text(f"Left (Blue): {l_txt}\nRight (Pink & Settings): {r_txt}")
        if self._canvas_summary_lbl is not None:
            c_icons = [a for a in cfg.get("shell_canvas_icons", []) if a in GEM_APP_BY_ID]
            c_txt = ", ".join(GEM_APP_BY_ID[a].label for a in c_icons) or "(blank canvas)"
            self._canvas_summary_lbl.set_text(f"Canvas: {c_txt}")
        if self._session_lbl is not None:
            self._session_lbl.set_text(f"{rt.get('session_id', 'default')} ({rt.get('events', 0)} events)")
        if self._model_lbl is not None:
            self._model_lbl.set_text(str(rt.get("target_spec") or "ollama/gemma4:e4b"))
        if self._spatial_proof_lbl is not None:
            aud = evaluate_spatial_layout()
            g = aud.get("gestalt") or {}
            b = aud.get("breathing") or {}
            c = aud.get("constancy") or {}
            f = aud.get("foveal_scanpath") or {}
            ng = aud.get("navigation_graph") or {}
            ai = aud.get("ai_elegance") or {}
            self._spatial_proof_lbl.set_text(
                f"{aud.get('laws_passed_count', 9)}/{aud.get('laws_total', 9)} Laws Verified  |  "
                f"J_nav={aud.get('j_nav', 0.0):.4f}  |  "
                f"Gamma={g.get('gamma_gestalt', 2.25):.2f} (>1.618)\n"
                f"Breath={b.get('breathing_score', 1.0):.2f} (neg={int(round(float(b.get('negative_space_ratio', 0.62))*100))}%)  |  "
                f"Constancy={c.get('constancy_score', 1.0):.2f}  |  "
                f"W1={f.get('wasserstein_w1_norm', 0.0):.3f}  |  Torque={f.get('bilateral_torque', 0.0):.3f}\n"
                f"AI Elegance={ai.get('ai_elegance_score', 1.0):.2f}  |  "
                f"diam(vis)<={ng.get('visual_diameter_hops', 2)}  |  diam(AI)={ng.get('ai_direct_diameter_hops', 1)}  |  "
                f"SHA-384 {str(aud.get('receipt_sha384') or '')[:14]}"
            )
