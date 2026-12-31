"""Tests for GEM Canvas Desktop, Pure Centered Top Bar, Pin to Bar, Dynamic Workspaces, & Dedicated Full-Panel Apps."""
from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from caustic.gem_icon_packs import (
    DEFAULT_CANVAS_BACKDROP,
    DEFAULT_ICON_PACK,
    GEM_CANVAS_BACKDROPS,
    GEM_ICON_PACKS,
    draw_canvas_backdrop,
    resolve_app_look,
)
from caustic.gem_os_shell import (
    DEFAULT_CANVAS_ICONS,
    DEFAULT_DOCK_PINS,
    GEM_APP_BY_ID,
    GEM_APP_CATALOG,
    SHELL_CSS,
    SHELL_PREFS_SCHEMA,
    GemWorkspaceManager,
    add_app_to_canvas,
    clear_app_look_overrides,
    filter_app_catalog,
    move_dock_pin,
    normalize_shell_prefs,
    pin_app_to_dock,
    remove_app_from_canvas,
    render_app_icon_surface,
    render_show_apps_logo_surface,
    set_app_look_override,
    set_canvas_backdrop,
    set_icon_pack,
    set_preferred_graph,
    split_toolbar_pins,
    unpin_app_from_dock,
    update_graph_prefs,
)


def test_catalog_integrity_and_zero_em_dashes() -> None:
    assert len(GEM_APP_CATALOG) == 96
    ids = [s.id for s in GEM_APP_CATALOG]
    assert len(ids) == len(set(ids))
    # Page 0 = 15 dedicated telemetry/presentation apps; Page 1 = 16 Security, CAC Verifier, SYSTAT, Comms, Tracking, Settings; Page 2 = 17 1989 GEM Suite & Studio apps; Page 3 = 25 AI, CLI, Storefronts, Social, Shopping, White House, O'Reilly Learn, Hugging Face, GitHub, Model Safety, SafeConvert & Everyome Apps; Page 4 = 23 Full Desktop OS, App Center, Software Updater, Profiles & Office Suite apps
    assert len([s for s in GEM_APP_CATALOG if s.page == 0]) == 15
    assert len([s for s in GEM_APP_CATALOG if s.page == 1]) == 16
    assert len([s for s in GEM_APP_CATALOG if s.page == 2]) == 17
    assert len([s for s in GEM_APP_CATALOG if s.page == 3]) == 25
    assert len([s for s in GEM_APP_CATALOG if s.page == 4]) == 23
    for s in GEM_APP_CATALOG:
        assert s.accent in ("blue", "pink", "slate")
        assert "\u2014" not in s.description
        assert "\u2014" not in s.label
    for req in (
        "live", "graphs", "wordchart", "decks", "systat", "comms", "tracking", "cac_verifier",
        "publisher", "artline", "draw", "scan", "first_word", "sid_debug",
        "app_library", "idea_vault", "capture", "live_monitor", "presentation_team",
        "vdi", "help", "terminal", "zoe", "lume", "dr_suite",
        "antigravity", "gemini", "youtube", "google_play", "apple_app_store",
        "graphene_app_store", "claude", "codex", "perplexity", "grok", "copilot",
        "tiktok", "x_com", "instagram", "doordash", "ebay", "amazon", "white_house",
        "oreilly_learn", "huggingface", "github", "model_safety", "safeconvert", "ablation", "everyome", "app_store", "profiles",
        "files", "clock", "calendar", "excel", "os_apps", "logs", "characters", "fonts",
        "libreoffice", "doc_viewer", "camera", "vlc", "shotwell", "brave", "tor_browser",
        "mullvad_vpn", "transmission", "vim", "htop", "security_center", "software_updater",
        "optics", "automaton", "sunburst", "discordance", "intercept", "browser",
        "evaluate", "ptq_audit", "attest", "settings:dock", "settings:safety",
    ):
        assert req in GEM_APP_BY_ID


def test_shell_css_preserves_theme_neutral_contract() -> None:
    assert "background-color" not in SHELL_CSS.lower()
    for forbidden in ("#1e1e1e", "#252525", "#050508", "#2d7a78", "#be185d", "#323232"):
        assert forbidden not in SHELL_CSS.lower()


def test_normalize_empty_canvas_and_bar_pin_unpin_and_canvas_helpers() -> None:
    cfg = normalize_shell_prefs({})
    assert cfg["shell_dock_schema"] == SHELL_PREFS_SCHEMA
    assert DEFAULT_DOCK_PINS == ()
    assert DEFAULT_CANVAS_ICONS == ()
    assert cfg["shell_dock_pins"] == []
    assert cfg["shell_canvas_icons"] == []
    assert cfg["shell_dock_visible"] is True
    assert cfg["shell_show_workspace_strip"] is True

    # Pre-v3 legacy pins migrate cleanly to pure empty bar + blank canvas
    migrated = normalize_shell_prefs({"shell_dock_schema": 2, "shell_dock_pins": ["browser", "fuzzer"]})
    assert migrated["shell_dock_pins"] == []
    assert migrated["shell_canvas_icons"] == []

    prefs: dict = {}
    assert add_app_to_canvas(prefs, "live") == ["live"]
    assert add_app_to_canvas(prefs, "sunburst") == ["live", "sunburst"]
    assert add_app_to_canvas(prefs, "live") == ["live", "sunburst"]  # idempotent
    assert remove_app_from_canvas(prefs, "sunburst") == ["live"]

    pin_app_to_dock(prefs, "browser")
    pin_app_to_dock(prefs, "fuzzer")
    pins = pin_app_to_dock(prefs, "settings:safety")
    left, right = split_toolbar_pins(pins)
    assert left == ["browser"]
    assert right == ["fuzzer", "settings:safety"]

    moved = move_dock_pin(prefs, "settings:safety", -1)
    _, right_after = split_toolbar_pins(moved)
    assert right_after == ["settings:safety", "fuzzer"]
    assert "settings:safety" not in unpin_app_from_dock(prefs, "settings:safety")


def test_dynamic_workspaces_state_machine_invariants() -> None:
    mgr = GemWorkspaceManager()
    assert len(mgr.workspaces) == 2
    assert mgr.active_index == 0
    assert mgr.workspaces[0].page == "canvas"
    assert not mgr.workspaces[0].is_empty
    assert mgr.workspaces[1].is_empty

    ws2 = mgr.open_on_new_workspace("sunburst", "sunburst")
    assert mgr.active_index == 1
    assert ws2.page == "sunburst"
    assert len(mgr.workspaces) == 3
    assert mgr.workspaces[2].is_empty
    assert "sunburst" in mgr.open_app_ids()

    ws1 = mgr.step_workspace(-1)
    assert mgr.active_index == 0
    assert ws1.page == "canvas"

    mgr.close_workspace(1)
    assert len(mgr.workspaces) == 2
    assert mgr.workspaces[1].is_empty


def test_search_filter_across_dedicated_apps_and_settings() -> None:
    mat = filter_app_catalog("matrix")
    assert mat and mat[0].id == "discordance"
    ptq = filter_app_catalog("ptq")
    assert ptq and ptq[0].id == "ptq_audit"
    bar = filter_app_catalog("canvas")
    assert bar and bar[0].id == "settings:dock"
    assert filter_app_catalog("nonexistent_xyz_999") == []
    assert filter_app_catalog("graph")[0].id == "graphs"
    assert filter_app_catalog("wordchart")[0].id == "wordchart"
    assert filter_app_catalog("deck")[0].id == "decks"
    assert filter_app_catalog("systat")[0].id == "systat"
    assert filter_app_catalog("vault")[0].id == "idea_vault"
    assert filter_app_catalog("capture")[0].id == "capture"
    assert filter_app_catalog("help")[0].id == "help"
    assert len(filter_app_catalog("", page=0)) == 15
    assert len(filter_app_catalog("", page=1)) == 16
    assert len(filter_app_catalog("", page=2)) >= 12


def test_cairo_vector_icons_render_crisply_1x_and_2x(tmp_path: Path) -> None:
    import cairo

    assert len(GEM_ICON_PACKS) == 5
    assert len(GEM_CANVAS_BACKDROPS) == 3
    for pack in GEM_ICON_PACKS:
        assert "\u2014" not in pack.description
        assert "\u2014" not in pack.label
        for spec in GEM_APP_CATALOG:
            for scale in (1, 2):
                surf = render_app_icon_surface(spec.id, spec.accent, size=34, scale=scale, pack_id=pack.id)
                assert surf.get_width() == 34 * scale
                assert surf.get_height() == 34 * scale
                assert any(b != 0 for b in bytes(surf.get_data())), f"Blank icon for {pack.id}/{spec.id}"

    # Verify custom local PNG image binding & graceful fallback when missing
    custom_png = tmp_path / "custom_icon.png"
    src = cairo.ImageSurface(cairo.FORMAT_ARGB32, 64, 64)
    scr = cairo.Context(src)
    scr.set_source_rgb(0.92, 0.28, 0.60)
    scr.paint()
    src.write_to_png(str(custom_png))

    s_custom = render_app_icon_surface(
        "optics",
        "blue",
        size=44,
        scale=2,
        pack_id="presentation_plate",
        app_looks={"optics": f"file:{custom_png}"},
    )
    assert s_custom.get_width() == 88
    assert any(b != 0 for b in bytes(s_custom.get_data()))

    s_missing = render_app_icon_surface(
        "optics",
        "blue",
        size=44,
        scale=1,
        pack_id="presentation_plate",
        app_looks={"optics": f"file:{tmp_path / 'missing.png'}"},
    )
    assert any(b != 0 for b in bytes(s_missing.get_data()))

    # Verify all 3 Canvas Backdrops render cleanly without error
    for bd in GEM_CANVAS_BACKDROPS:
        assert "\u2014" not in bd.description
        bs = cairo.ImageSurface(cairo.FORMAT_ARGB32, 320, 200)
        bcr = cairo.Context(bs)
        draw_canvas_backdrop(bcr, 320.0, 200.0, bd.id)
        if bd.id != "clean":
            assert any(b != 0 for b in bytes(bs.get_data()))

    for active in (False, True):
        s_logo = render_show_apps_logo_surface(size=34, scale=2, active=active)
        assert s_logo.get_width() == 68
        assert any(b != 0 for b in bytes(s_logo.get_data()))


def test_app_look_preferences_and_per_app_overrides() -> None:
    prefs: dict = {}
    cfg = normalize_shell_prefs(prefs)
    assert cfg["shell_icon_pack"] == DEFAULT_ICON_PACK
    assert cfg["shell_canvas_backdrop"] == DEFAULT_CANVAS_BACKDROP
    assert cfg["shell_app_looks"] == {}

    assert set_icon_pack(prefs, "presentation_plate") == "presentation_plate"
    assert set_icon_pack(prefs, "nonexistent_pack") == DEFAULT_ICON_PACK
    set_icon_pack(prefs, "presentation_blueprint")

    set_app_look_override(prefs, "models", "presentation_plate")
    set_app_look_override(prefs, "optics", "file:/tmp/sample.png")
    assert resolve_app_look("models", global_pack="presentation_blueprint", app_looks=prefs["shell_app_looks"]) == (
        "presentation_plate",
        None,
    )
    assert resolve_app_look("optics", global_pack="presentation_blueprint", app_looks=prefs["shell_app_looks"]) == (
        "presentation_blueprint",
        "/tmp/sample.png",
    )
    assert resolve_app_look("live", global_pack="presentation_blueprint", app_looks=prefs["shell_app_looks"]) == (
        "presentation_blueprint",
        None,
    )

    assert set_canvas_backdrop(prefs, "grid_87") == "grid_87"
    assert set_canvas_backdrop(prefs, "bad_bd") == DEFAULT_CANVAS_BACKDROP
    assert clear_app_look_overrides(prefs) == {}

    gp = set_preferred_graph(prefs, "scatter")
    assert gp["graph_type"] == "scatter"
    gp2 = update_graph_prefs(prefs, palette_mode="litho_87", enhanced_3d=True)
    assert gp2["palette_mode"] == "litho_87"
    assert gp2["enhanced_3d"] is True
    assert normalize_shell_prefs(prefs)["shell_graph_prefs"]["graph_type"] == "scatter"


@pytest.mark.skipif(not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")), reason="no display server")
def test_gtk_blank_canvas_desktop_add_to_canvas_pin_to_bar_and_dedicated_full_panel_apps(tmp_path: Path) -> None:
    import gi

    gi.require_version("Gtk", "3.0")
    from gi.repository import Gtk

    if not Gtk.init_check()[0]:
        pytest.skip("GTK could not initialize")

    os.environ["CAUSTIC_DISABLE_AGY_TAP"] = "1"
    cfg_dir = tmp_path / "caustic_cfg"
    cfg_dir.mkdir()
    old_cfg = os.environ.get("CAUSTIC_CONFIG_DIR")
    os.environ["CAUSTIC_CONFIG_DIR"] = str(cfg_dir)

    from caustic.events import CausticSession
    from caustic.gtk_app import CausticWindow, pump

    sess = CausticSession(session_dir=tmp_path / "sessions" / "shell-test")
    win = CausticWindow(sess, embed_terminal=False)
    try:
        win.show_all()
        pump(until=lambda: win.bp_panel.get_allocated_width() > 20, timeout=2.0)

        # 1. Default launch: pure [ ||| ] Top Bar + BLANK right-pane Canvas desktop (chrome hidden)
        assert [w for w in win.header.get_children() if w is not win.header_center_box] == []
        assert win.gem_blue_revealer.get_reveal_child() is False
        assert win.gem_pink_revealer.get_reveal_child() is False
        assert win.bp_stack.get_visible_child_name() == "canvas"
        assert win.gem_canvas_view._stack.get_visible_child_name() == "empty"
        assert not win.bp_page_bar.get_visible()
        assert not win.bp_status_bar.get_visible()

        # 1b. Enterprise Spatial Home + Floating Dock + 3-Zone Overview + AI Scene Graph
        assert set(win.gem_canvas_view._dock_widgets.keys()) >= {"live", "browser", "terminal", "action:gemz_os", "zoe", "lume", "settings", "all_apps"}
        assert set(win.gem_canvas_view._home_quick_widgets.keys()) == {"live", "dashboard", "optics", "browser", "terminal", "models", "evals", "intercept", "fuzzer"}
        sg = win.export_spatial_scene_graph()
        assert sg["spatial_audit"]["all_invariants_passed"] is True
        assert sg["spatial_audit"]["gestalt"]["gamma_gestalt"] > 1.618
        assert len(sg["zones"]) == 3
        win.toggle_show_apps(True)
        assert win.is_show_apps_open() is True
        assert len(win.show_apps_overlay._tile_widgets) == 18
        win.toggle_show_apps(False)

        # 2. Add apps to Canvas desktop -> icons appear on Canvas and persist in preferences.json
        assert win.toggle_canvas_shell_app("live", persist=True) is True
        assert win.toggle_canvas_shell_app("sunburst", persist=True) is True
        assert win.toggle_canvas_shell_app("intercept", persist=True) is True
        assert win.gem_canvas_view._stack.get_visible_child_name() == "icons"
        assert set(win.gem_canvas_view._tile_widgets.keys()) == {"live", "sunburst", "intercept"}
        saved = json.loads((cfg_dir / "preferences.json").read_text(encoding="utf-8"))
        assert saved["shell_canvas_icons"] == ["live", "sunburst", "intercept"]

        # 3. Clicking a Canvas icon opens that app 100% full-panel (dedicated page, zero cramming)
        win.gem_canvas_view._tile_widgets["sunburst"].clicked()
        assert win.bp_stack.get_visible_child_name() == "sunburst"
        assert win.bp_page_bar.get_visible() is True
        assert win.bp_page_title_lbl.get_text() == "Sunburst"
        assert win.bp_status_bar.get_visible() is True

        # 4. Every decoupled telemetry app owns its own dedicated full-panel page
        for aid, expected_page in (
            ("live", "live"),
            ("dashboard", "dashboard"),
            ("graphs", "graphs"),
            ("wordchart", "wordchart"),
            ("decks", "decks"),
            ("optics", "optics"),
            ("automaton", "automaton"),
            ("sunburst", "sunburst"),
            ("discordance", "discordance"),
            ("evaluate", "evaluate"),
            ("intercept", "intercept"),
            ("evals", "research"),
            ("models", "rack"),
            ("repeater", "repeater"),
            ("fuzzer", "fuzzer"),
            ("settings:safety", "settings"),
        ):
            win.activate_shell_app(aid)
            assert win.bp_stack.get_visible_child_name() == expected_page

        # Verify Browser launches the native Browser window directly (no intermediate Brave Pilot page)
        assert not hasattr(win, "bp_browser_drawer")
        assert "browser" not in win.bp_tabs.buttons
        win.bp_tabs.set_active("canvas")
        browser_calls: list[dict] = []
        orig_open_browser = win.open_browser_window
        try:
            win.open_browser_window = lambda *a, **kw: browser_calls.append({"args": a, "kwargs": kw}) or "browser-win"
            win.activate_shell_app("browser")
            assert win.bp_stack.get_visible_child_name() == "canvas"
            assert len(browser_calls) == 1
            assert browser_calls[0]["kwargs"].get("isolated_process") is True
            assert win._on_hdr_browser_clicked() == "browser-win"
            assert len(browser_calls) == 2
            assert browser_calls[1]["kwargs"].get("isolated_process") is True
        finally:
            win.open_browser_window = orig_open_browser

        # Verify Intercept drawer is decoupled from Live
        live_children = set(win._page_bp_live.get_children())
        assert win.bp_intercept_drawer["widget"] not in live_children

        # 5. Clicking `<- Canvas` returns cleanly to the Canvas desktop
        win.bp_back_live_btn.clicked()
        assert win.bp_stack.get_visible_child_name() == "canvas"
        assert not win.bp_page_bar.get_visible()

        # 6. Switch Global App Look, Per-App Look Override, & Canvas Backdrop live -> persists in preferences.json
        assert win.set_icon_pack("presentation_plate", persist=True) == "presentation_plate"
        assert win.set_app_look("models", "presentation_blueprint", persist=True) == {"models": "presentation_blueprint"}
        assert win.set_canvas_backdrop("grid_87", persist=True) == "grid_87"
        win.open_app_look_settings()
        assert win.bp_stack.get_visible_child_name() == "settings"
        assert win.gem_settings_view.stack.get_visible_child_name() == "look"
        saved_look = json.loads((cfg_dir / "preferences.json").read_text(encoding="utf-8"))
        assert saved_look["shell_icon_pack"] == "presentation_plate"
        assert saved_look["shell_app_looks"] == {"models": "presentation_blueprint"}
        assert saved_look["shell_canvas_backdrop"] == "grid_87"
        assert win.reset_app_looks(persist=True) == {}

        # 7. Pin to Bar + Clear Canvas / Clear Pins cleanly restore pure defaults
        assert win.toggle_pin_shell_app("live", persist=True) is True
        assert [b.get_label() for b in win.gem_blue_wing.get_children()] == ["Live"]

        # 8. Single-label, zero-tooltip icon discipline: zero icon "abouts" (no subtitles, no hover tooltips)
        def _collect_labels(widget) -> list[str]:
            out: list[str] = []
            if isinstance(widget, Gtk.Label):
                out.append(widget.get_text())
            if hasattr(widget, "get_children"):
                for ch in widget.get_children():
                    out.extend(_collect_labels(ch))
            elif hasattr(widget, "get_child") and widget.get_child() is not None:
                out.extend(_collect_labels(widget.get_child()))
            return out

        for aid in ("settings:layout", "ptq_audit", "browser", "settings:dock", "settings", "graphs"):
            if aid not in win.gem_canvas_view._tile_widgets:
                win.toggle_canvas_shell_app(aid, persist=False)
        win.gem_canvas_view.refresh()
        assert len(win.gem_canvas_view._tile_widgets) >= 7
        for aid, tile in win.gem_canvas_view._tile_widgets.items():
            spec = GEM_APP_BY_ID[aid]
            labels = _collect_labels(tile)
            assert labels == [spec.label], f"Canvas icon {aid} should render 1 label, got {labels}"
            assert not (tile.get_tooltip_text() or ""), f"Canvas icon {aid} should have zero hover tooltip"

        win.toggle_show_apps(True)
        assert win.is_show_apps_open() is True
        assert len(win.show_apps_overlay._tile_widgets) >= 10
        for aid, tile in win.show_apps_overlay._tile_widgets.items():
            spec = GEM_APP_BY_ID[aid]
            labels = _collect_labels(tile)
            assert labels == [spec.label], f"Show Apps tile {aid} should render 1 label, got {labels}"
            assert not (tile.get_tooltip_text() or ""), f"Show Apps tile {aid} should have zero hover tooltip"
        win.toggle_show_apps(False)

        win.reset_dock_pins(persist=True)
        win.clear_canvas_icons(persist=True)
        assert win.gem_blue_revealer.get_reveal_child() is False
        assert win.gem_canvas_view._stack.get_visible_child_name() == "empty"
        assert len(win.gem_canvas_view._home_quick_widgets) >= 6
        for aid, row_btn in win.gem_canvas_view._home_quick_widgets.items():
            spec = GEM_APP_BY_ID[aid]
            labels = _collect_labels(row_btn)
            assert labels == [spec.label], f"Spatial Home row {aid} should render 1 label, got {labels}"
            assert not (row_btn.get_tooltip_text() or ""), f"Spatial Home row {aid} should have zero hover tooltip"
        for did, dock_btn in win.gem_canvas_view._dock_widgets.items():
            assert not (dock_btn.get_tooltip_text() or ""), f"Quick Dock icon {did} should have zero hover tooltip"
    finally:
        win.destroy()
        pump(until=lambda: False, timeout=0.05)
        if old_cfg is None:
            os.environ.pop("CAUSTIC_CONFIG_DIR", None)
        else:
            os.environ["CAUSTIC_CONFIG_DIR"] = old_cfg


def test_editable_canvas_move_apps_custom_cards_freeform_and_backdrops(tmp_path: Path) -> None:
    import cairo

    from caustic.events import CausticSession
    from caustic.gem_icon_packs import ALL_CANVAS_PATTERN_IDS, draw_canvas_backdrop
    from caustic.gem_os_shell import (
        add_zone_card,
        move_zone_app,
        remove_zone_app,
        remove_zone_card,
        reorder_canvas_icon,
        reorder_quick_dock_app,
        reorder_zone_card,
        reset_canvas_layout,
        set_app_custom_label,
        set_canvas_style,
        set_canvas_tile_position,
        toggle_quick_dock_app,
        update_zone_card,
    )
    from caustic.gtk_app import CausticWindow, pump

    # 1. Pure-Python layout & drag-and-drop mutators
    prefs: dict = {}
    lay = move_zone_app(prefs, "live", "secure", target_index=0, source_zone_id="inspect")
    zones_by_id = {z["id"]: z for z in lay["zones"]}
    assert "live" not in zones_by_id["inspect"]["app_ids"]
    assert zones_by_id["secure"]["app_ids"][0] == "live"

    lay = add_zone_card(prefs, title="Audio & VDI", accent="emerald", app_ids=("comms", "vdi"))
    custom_id = lay["zones"][-1]["id"]
    assert lay["zones"][-1]["title"] == "Audio & VDI"
    assert lay["zones"][-1]["accent"] == "emerald"

    lay = update_zone_card(prefs, custom_id, title="Creative Bench", accent="cyan")
    assert lay["zones"][-1]["title"] == "Creative Bench"
    assert lay["zones"][-1]["accent"] == "cyan"

    lay = reorder_zone_card(prefs, custom_id, target_index=0)
    assert lay["zones"][0]["id"] == custom_id

    lay = remove_zone_app(prefs, custom_id, "comms")
    assert lay["zones"][0]["app_ids"] == ["vdi"]

    lay = reorder_quick_dock_app(prefs, "settings", target_index=0)
    assert lay["quick_dock_ids"][0] == "settings"
    lay = toggle_quick_dock_app(prefs, "graphs")
    assert "graphs" in lay["quick_dock_ids"]

    add_app_to_canvas(prefs, "live")
    add_app_to_canvas(prefs, "models")
    add_app_to_canvas(prefs, "vdi")
    assert reorder_canvas_icon(prefs, "vdi", target_index=0) == ["vdi", "live", "models"]

    lay = set_canvas_tile_position(prefs, "vdi", 145, 97, snap=24)
    assert lay["tile_positions"]["vdi"] == [144, 96]

    lay = set_app_custom_label(prefs, "live", "Trace Lab")
    assert lay["app_labels"]["live"] == "Trace Lab"

    lay = set_canvas_style(prefs, mode="freeform", bg_color="#0D1321", pattern="dots", icon_size=44, show_quick_dock=False)
    assert lay["mode"] == "freeform"
    assert lay["bg_color"] == "#0D1321"
    assert lay["pattern"] == "dots"
    assert lay["icon_size"] == 44
    assert lay["show_quick_dock"] is False

    # 2. All 6 architectural patterns + custom color + wallpaper image render cleanly via PyCairo
    wp_path = tmp_path / "wallpaper.png"
    wp_surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, 64, 64)
    wp_cr = cairo.Context(wp_surf)
    wp_cr.set_source_rgb(0.2, 0.4, 0.8)
    wp_cr.paint()
    wp_surf.write_to_png(str(wp_path))

    for pat_id in ALL_CANVAS_PATTERN_IDS:
        bs = cairo.ImageSurface(cairo.FORMAT_ARGB32, 320, 200)
        draw_canvas_backdrop(
            cairo.Context(bs), 320.0, 200.0, "clean",
            bg_color="#0D1321", bg_image=str(wp_path), bg_dim=0.4, pattern=pat_id,
        )
        assert any(b != 0 for b in bytes(bs.get_data()))

    lay = remove_zone_card(prefs, custom_id)
    assert all(z["id"] != custom_id for z in lay["zones"])
    lay = reset_canvas_layout(prefs)
    assert lay["mode"] == "folders" and lay["bg_color"] == "" and lay["app_labels"] == {}

    # 3. Live GTK3 CausticWindow edit mode, drag payload dispatch, freeform mode, & preferences.json persistence
    cfg_dir = tmp_path / "cfg_edit"
    cfg_dir.mkdir()
    old_cfg = os.environ.get("CAUSTIC_CONFIG_DIR")
    os.environ["CAUSTIC_CONFIG_DIR"] = str(cfg_dir)
    sess = CausticSession(session_dir=tmp_path / "sess_edit")
    win = CausticWindow(sess, embed_terminal=False)
    try:
        win.show_all()
        pump(until=lambda: win.bp_panel.get_allocated_width() > 20, timeout=2.0)

        cv = win.gem_canvas_view
        assert cv.is_edit_mode() is False
        assert cv._edit_bar_wrap.get_visible() is False

        assert cv.set_edit_mode(True) is True
        assert cv._edit_bar_wrap.get_visible() is True

        # Simulated drag-and-drop: move 'live' from inspect -> secure and reorder dock
        cv._on_zone_drop("secure", 0, "zone:inspect:live")
        cv._on_dock_drop_at(0, "dock:settings")
        cv._mutate_layout(lambda p: update_zone_card(p, "inspect", title="Observe", accent="cyan"))
        cv._mutate_layout(lambda p: set_app_custom_label(p, "live", "Traces"))
        cv._mutate_layout(lambda p: set_canvas_style(p, bg_color="#0D1321", pattern="dots"))

        saved = json.loads((cfg_dir / "preferences.json").read_text(encoding="utf-8"))
        slay = saved["shell_canvas_layout"]
        assert slay["zones"][0]["title"] == "Observe"
        assert slay["zones"][0]["accent"] == "cyan"
        assert slay["quick_dock_ids"][0] == "settings"
        assert slay["app_labels"]["live"] == "Traces"
        assert slay["bg_color"] == "#0D1321" and slay["pattern"] == "dots"

        # Switch to Freeform XY & Blank modes cleanly
        cv._switch_canvas_mode("freeform")
        assert cv._stack.get_visible_child_name() == "freeform"
        assert len(cv._freeform_widgets) >= 6
        cv._switch_canvas_mode("blank")
        assert cv._stack.get_visible_child_name() == "blank"
        assert cv.set_edit_mode(False) is False
        assert cv._edit_bar_wrap.get_visible() is False
    finally:
        win.destroy()
        pump(until=lambda: False, timeout=0.05)
        if old_cfg is None:
            os.environ.pop("CAUSTIC_CONFIG_DIR", None)
        else:
            os.environ["CAUSTIC_CONFIG_DIR"] = old_cfg


def test_terminal_app_launches_shell_and_renders_icons(tmp_path: Path) -> None:
    """Dedicated native Terminal app opens with a live VTE shell tab and renders crisp icons across packs."""
    from caustic.events import CausticSession
    from caustic.gem_icon_packs import GEM_ICON_PACKS, render_packed_app_icon
    from caustic.gtk_app import CausticWindow, pump

    for pack in GEM_ICON_PACKS:
        for sc in (1, 2):
            surf = render_packed_app_icon("terminal", "blue", size=56, scale=sc, pack_id=pack.id)
            assert surf.get_width() == 56 * sc
            assert surf.get_height() == 56 * sc

    cfg_dir = tmp_path / "cfg_term_app"
    cfg_dir.mkdir()
    old_cfg = os.environ.get("CAUSTIC_CONFIG_DIR")
    os.environ["CAUSTIC_CONFIG_DIR"] = str(cfg_dir)
    sess = CausticSession(session_dir=tmp_path / "sess_term_app")
    win = CausticWindow(sess, embed_terminal=False)
    try:
        win.show_all()
        pump(until=lambda: win.bp_panel.get_allocated_width() > 20, timeout=2.0)

        assert "terminal" in win.gem_canvas_view._home_quick_widgets
        win.activate_shell_app("terminal")
        pump(until=lambda: win.bp_stack.get_visible_child_name() == "terminal", timeout=2.0)

        assert win.bp_stack.get_visible_child_name() == "terminal"
        assert win.bp_page_title_lbl.get_text() == "Terminal"
        pane = win.gem_terminal_app_view
        assert len(pane.tabs) >= 1
        assert pane.active_tab is not None

        # Verify Zoe (Creative Intelligence), Lume, and GEM Rome OS apps + custom bundled icons
        from caustic.gem_icon_packs import BUILTIN_APP_ICON_FILES
        for special_id in ("zoe", "lume", "action:gemz_os"):
            assert BUILTIN_APP_ICON_FILES[special_id].is_file()
            surf = render_packed_app_icon(special_id, "pink", size=56, scale=2)
            assert surf.get_width() == 112 and surf.get_height() == 112

        win.activate_shell_app("zoe")
        pump(until=lambda: win.bp_stack.get_visible_child_name() == "zoe", timeout=2.0)
        assert win.bp_stack.get_visible_child_name() == "zoe"
        assert "Zoe" in win.bp_page_title_lbl.get_text()
        assert "Creative Intelligence" in win.bp_page_title_lbl.get_text()

        win.activate_shell_app("lume")
        pump(until=lambda: win.bp_stack.get_visible_child_name() == "lume", timeout=2.0)
        assert win.bp_stack.get_visible_child_name() == "lume"
        assert win.bp_page_title_lbl.get_text() == "Lume"

        # Verify all 154 GPL Digital Research / FreeGEM / OpenGEM / Atari & Nuclide icons + DR Suite
        from caustic.dr_suite import list_bundled_source_files
        from caustic.gem_icon_packs import DR_ICON_CATALOG, DR_ICON_GROUP_BY_SLUG
        assert len(DR_ICON_CATALOG) == 154
        assert len(list_bundled_source_files()) >= 50
        for slug, _lbl, ipath in DR_ICON_CATALOG:
            assert ipath.is_file(), f"missing DR icon {slug}"
            assert slug in DR_ICON_GROUP_BY_SLUG
            assert not slug.startswith(("gem11_", "viewmax_")), f"non-GPL icon leaked: {slug}"
            ds = render_packed_app_icon("artline", "blue", size=48, scale=2, app_looks={"artline": f"dr:{slug}"})
            assert ds.get_width() == 96 and ds.get_height() == 96

        win.activate_shell_app("dr_suite")
        pump(until=lambda: win.bp_stack.get_visible_child_name() == "dr_suite", timeout=2.0)
        assert win.bp_stack.get_visible_child_name() == "dr_suite"
        assert win.bp_page_title_lbl.get_text() == "DR Suite"
        assert len(win.gem_dr_suite_view._formulas) > 0

        win.activate_shell_app("artline")
        pump(until=lambda: win.bp_stack.get_visible_child_name() == "artline", timeout=2.0)
        assert win.bp_stack.get_visible_child_name() == "artline"
    finally:
        win.destroy()
        pump(until=lambda: False, timeout=0.05)
        if old_cfg is None:
            os.environ.pop("CAUSTIC_CONFIG_DIR", None)
        else:
            os.environ["CAUSTIC_CONFIG_DIR"] = old_cfg


def test_mobile_style_canvas_app_folders_grouping_and_overlay(tmp_path: Path) -> None:
    """Smartphone-style App Folders on Canvas: drag-onto-app grouping, mini previews, extract, ungroup, & inline rename."""
    from caustic.events import CausticSession
    from caustic.gem_os_shell import (
        SHELL_CSS,
        add_app_to_folder,
        add_standalone_home_app,
        create_home_folder,
        extract_app_from_folder,
        group_canvas_apps,
        normalize_canvas_layout,
        render_app_folder_surface,
        reorder_home_item,
        set_canvas_style,
        ungroup_folder,
    )
    from caustic.gtk_app import CausticWindow, pump

    # 0. Hygiene guardrails: zero background-color & zero U+2014 em dashes in shell CSS
    assert "background-color" not in SHELL_CSS.lower()
    assert "\u2014" not in SHELL_CSS

    # 1. Legacy saved preferences ("mode": "cards" without home_items) upgrade seamlessly to "folders"
    legacy = normalize_canvas_layout({
        "mode": "cards",
        "zones": [
            {"id": "inspect", "title": "Inspect", "accent": "blue", "app_ids": ["live", "dashboard", "optics"]},
            {"id": "custom_lab", "title": "Lab", "accent": "pink", "app_ids": ["fuzzer", "evals"]},
        ],
    })
    assert legacy["mode"] == "folders"
    assert [it["id"] for it in legacy["home_items"]] == ["inspect", "custom_lab"]
    assert legacy["home_items"][1]["app_ids"] == ["fuzzer", "evals"]

    # Explicit classic List Cards choice is still respected
    prefs: dict = {}
    lay = set_canvas_style(prefs, mode="cards")
    assert lay["mode"] == "cards" and lay["cards_explicit"] is True
    lay = set_canvas_style(prefs, mode="folders")
    assert lay["mode"] == "folders"

    # 2. Pure-Python phone-style grouping, extraction, reordering, and ungrouping
    lay = extract_app_from_folder(prefs, "inspect", "live")
    assert any(it["kind"] == "app" and it["app_id"] == "live" for it in lay["home_items"])
    insp = next(it for it in lay["home_items"] if it["kind"] == "folder" and it["id"] == "inspect")
    assert "live" not in insp["app_ids"]

    lay = add_standalone_home_app(prefs, "graphs")
    lay, new_fid = group_canvas_apps(prefs, "graphs", "live")
    assert new_fid
    grouped = next(it for it in lay["home_items"] if it["kind"] == "folder" and it["id"] == new_fid)
    assert grouped["app_ids"] == ["live", "graphs"]
    assert not any(it["kind"] == "app" and it["app_id"] in ("live", "graphs") for it in lay["home_items"])

    # Drop a third app into the new folder, then ungroup -> restores all as standalone tiles!
    lay = add_app_to_folder(prefs, "models", new_fid, source_folder_id="operate", auto_dissolve_source=True)
    grouped = next(it for it in lay["home_items"] if it["kind"] == "folder" and it["id"] == new_fid)
    assert "models" in grouped["app_ids"]

    lay = ungroup_folder(prefs, new_fid)
    assert not any(it["kind"] == "folder" and it["id"] == new_fid for it in lay["home_items"])
    standalone_ids = [it["app_id"] for it in lay["home_items"] if it["kind"] == "app"]
    assert {"live", "graphs", "models"} <= set(standalone_ids)

    lay, solo_fid = create_home_folder(prefs, title="Solo", accent="amber", app_ids=("zoe",))
    lay = extract_app_from_folder(prefs, solo_fid, "zoe")
    assert not any(it["kind"] == "folder" and it["id"] == solo_fid for it in lay["home_items"])
    assert any(it["kind"] == "app" and it["app_id"] == "zoe" for it in lay["home_items"])

    lay = reorder_home_item(prefs, "app", "zoe", target_index=0)
    assert lay["home_items"][0] == {"kind": "app", "app_id": "zoe"}

    # 3. Pure-Cairo HiDPI folder squircle thumbnails render crisply for 0, 3, 6, and 11 apps
    sample_sets = (
        (),
        ("live", "dashboard", "optics"),
        ("live", "dashboard", "optics", "browser", "terminal", "models"),
        ("live", "dashboard", "optics", "browser", "terminal", "models", "evals", "intercept", "fuzzer", "zoe", "lume"),
    )
    for app_set in sample_sets:
        for sc in (1, 2):
            surf = render_app_folder_surface(app_set, "blue", size=88, scale=sc)
            assert surf.get_width() == 88 * sc
            assert surf.get_height() == 88 * sc
            assert any(b != 0 for b in bytes(surf.get_data()))

    # 4. Live GTK3 CausticWindow: folder overlay, inline rename, drag-out scrim extract, drag-onto-app group
    cfg_dir = tmp_path / "cfg_folders"
    cfg_dir.mkdir()
    old_cfg = os.environ.get("CAUSTIC_CONFIG_DIR")
    os.environ["CAUSTIC_CONFIG_DIR"] = str(cfg_dir)
    sess = CausticSession(session_dir=tmp_path / "sess_folders")
    win = CausticWindow(sess, embed_terminal=False)
    try:
        win.show_all()
        pump(until=lambda: win.bp_panel.get_allocated_width() > 20, timeout=2.0)

        cv = win.gem_canvas_view
        assert cv._layout()["mode"] == "folders"
        assert set(cv._folder_widgets.keys()) == {"inspect", "operate", "secure"}
        assert cv.is_folder_open() is False

        # Click a folder tile -> opens frosted expanded folder overlay
        cv._folder_widgets["inspect"].clicked()
        assert cv.is_folder_open() is True
        assert cv._open_folder_id == "inspect"
        assert cv._open_folder_title_entry is not None
        assert cv._open_folder_title_entry.get_text() == "Inspect"

        # Inline rename inside open folder persists cleanly
        cv._open_folder_title_entry.set_text("Observe")
        cv._open_folder_title_entry.emit("activate")
        assert any(z["id"] == "inspect" and z["title"] == "Observe" for z in cv._layout()["zones"])

        # Drag 'live' out of open folder onto dimmed scrim -> extracts onto Canvas & closes folder
        cv._on_folder_scrim_drop("folder_app:inspect:live")
        assert cv.is_folder_open() is False
        assert any(it["kind"] == "app" and it["app_id"] == "live" for it in cv._layout()["home_items"])

        # Drag 'browser' from 'operate' onto standalone 'live' -> creates a brand-new folder & opens it!
        live_idx = next(
            i for i, it in enumerate(cv._layout()["home_items"]) if it["kind"] == "app" and it["app_id"] == "live"
        )
        cv._on_home_item_drop(live_idx, "app", "live", "group", "folder_app:operate:browser")
        assert cv.is_folder_open() is True
        created_id = cv._open_folder_id
        assert created_id is not None and created_id not in ("inspect", "operate", "secure")
        new_folder = next(it for it in cv._layout()["home_items"] if it["kind"] == "folder" and it["id"] == created_id)
        assert new_folder["app_ids"] == ["live", "browser"]

        # Drop 'fuzzer' onto the center of the new folder tile -> inserts right in
        cv.close_folder()
        assert cv.is_folder_open() is False
        nf_idx = next(
            i for i, it in enumerate(cv._layout()["home_items"]) if it["kind"] == "folder" and it["id"] == created_id
        )
        cv._on_home_item_drop(nf_idx, "folder", created_id, "into", "folder_app:secure:fuzzer")
        new_folder = next(it for it in cv._layout()["home_items"] if it["kind"] == "folder" and it["id"] == created_id)
        assert new_folder["app_ids"] == ["live", "browser", "fuzzer"]

        # Clicking an app inside an open folder closes the folder and launches the app
        cv.open_folder(created_id)
        assert cv.is_folder_open() is True
        cv._home_quick_widgets["live"].clicked()
        pump(until=lambda: win.bp_stack.get_visible_child_name() == "live", timeout=2.0)
        assert cv.is_folder_open() is False
        assert win.bp_stack.get_visible_child_name() == "live"

        # Verify persisted preferences.json round-trips cleanly
        saved = json.loads((cfg_dir / "preferences.json").read_text(encoding="utf-8"))
        assert saved["shell_canvas_layout"]["mode"] == "folders"
        assert any(
            it.get("kind") == "folder" and it.get("id") == created_id and it.get("app_ids") == ["live", "browser", "fuzzer"]
            for it in saved["shell_canvas_layout"]["home_items"]
        )
    finally:
        win.destroy()
        pump(until=lambda: False, timeout=0.05)
        if old_cfg is None:
            os.environ.pop("CAUSTIC_CONFIG_DIR", None)
        else:
            os.environ["CAUSTIC_CONFIG_DIR"] = old_cfg
