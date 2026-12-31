"""End-to-end tests for GEM v2.9.0 Full Operating System Suite."""
from __future__ import annotations

import os
from pathlib import Path
import zipfile

import pytest

from caustic.gem_app_store_view import (
    APP_STORE_CSS,
    CORE_PROTECTED_APP_IDS,
    STOREFRONT_BRIDGES,
    load_offloaded_apps,
    save_offloaded_apps,
)
from caustic.gem_clock_calendar_app import (
    CLOCK_CALENDAR_CSS,
    format_duration_hms,
    load_alarms,
    load_calendar_events,
)
from caustic.gem_excel_app import (
    EXCEL_APP_CSS,
    evaluate_formula,
    parse_cell_coord,
    read_xlsx_rows,
)
from caustic.gem_files_app import FILES_APP_CSS, format_file_size
from caustic.gem_icon_packs import (
    BUILT_IN_WALLPAPERS,
    draw_canvas_backdrop,
    resolve_wallpaper_path,
)
from caustic.gem_os_apps_suite import (
    OS_APPS_CSS,
    OS_DESKTOP_APP_BY_ID,
    OS_DESKTOP_APPS,
    launch_host_os_app,
    probe_os_app_availability,
)
from caustic.gem_os_settings_panels import OS_SETTINGS_CSS, probe_system_hardware_summary
from caustic.gem_os_shell import GEM_APP_BY_ID
from caustic.gem_profiles_app import PROFILES_CSS, GemProfileManager, hash_password, verify_password


def test_zero_background_color_and_zero_em_dashes_across_v290_modules() -> None:
    for css in (FILES_APP_CSS, CLOCK_CALENDAR_CSS, EXCEL_APP_CSS, OS_APPS_CSS, OS_SETTINGS_CSS, APP_STORE_CSS, PROFILES_CSS):
        assert "background-color" not in css.lower()
        assert "\u2014" not in css

    src_dir = Path(__file__).resolve().parent.parent / "src" / "caustic"
    for fname in (
        "gem_files_app.py",
        "gem_clock_calendar_app.py",
        "gem_excel_app.py",
        "gem_os_apps_suite.py",
        "gem_os_settings_panels.py",
        "gem_app_store_view.py",
        "gem_profiles_app.py",
    ):
        txt = (src_dir / fname).read_text(encoding="utf-8")
        assert "\u2014" not in txt, f"U+2014 em dash found in {fname}"


def test_curated_wallpapers_gallery_exists_and_renders() -> None:
    import cairo
    from caustic.gem_icon_packs import DEFAULT_CANVAS_WALLPAPER
    from caustic.gem_os_shell import default_canvas_layout, normalize_canvas_layout

    assert len(BUILT_IN_WALLPAPERS) == 12
    assert BUILT_IN_WALLPAPERS[0].id == "11_american_flag"
    assert DEFAULT_CANVAS_WALLPAPER == "builtin:00_optical_corridor"
    assert default_canvas_layout()["bg_image"] == DEFAULT_CANVAS_WALLPAPER
    assert normalize_canvas_layout(None)["bg_image"] == DEFAULT_CANVAS_WALLPAPER
    assert normalize_canvas_layout({"bg_image": ""})["bg_image"] == ""

    for wp in BUILT_IN_WALLPAPERS:
        assert wp.path.is_file(), f"Missing wallpaper {wp.path}"
        assert wp.path.stat().st_size > 15_000
        resolved = resolve_wallpaper_path(f"builtin:{wp.id}")
        assert resolved == str(wp.path)
    assert resolve_wallpaper_path("builtin:00_optical_corridor").endswith("00_optical_corridor.jpg")
    assert resolve_wallpaper_path("builtin:11_american_flag").endswith("11_american_flag.jpg")

    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, 320, 180)
    cr = cairo.Context(surf)
    draw_canvas_backdrop(cr, 320.0, 180.0, "clean", bg_image=DEFAULT_CANVAS_WALLPAPER, bg_dim=0.15)
    assert any(b != 0 for b in bytes(surf.get_data()))


def test_team_profiles_scrypt_passwords_and_admin_rbac(tmp_path: Path) -> None:
    salt, digest = hash_password("TeamSecret#2026")
    assert verify_password("TeamSecret#2026", salt, digest) is True
    assert verify_password("wrong", salt, digest) is False

    store = tmp_path / "team_profiles.json"
    mgr = GemProfileManager(store_path=store)
    assert mgr.is_active_admin() is True
    assert mgr.admin_count() == 1

    # Admin creates password-protected Member profile and sets own password
    ok, _ = mgr.create_profile("Alex Researcher", role="member", password="alex-pw")
    assert ok is True
    ok, _ = mgr.set_password("admin", "admin-pw")
    assert ok is True
    assert "admin-pw" not in store.read_text(encoding="utf-8")
    assert "alex-pw" not in store.read_text(encoding="utf-8")

    # Wrong password rejected; right password unlocks Member profile
    ok, _ = mgr.switch_profile("alex_researcher", "bad-pw")
    assert ok is False
    ok, _ = mgr.switch_profile("alex_researcher", "alex-pw")
    assert ok is True
    assert mgr.is_active_admin() is False

    # Non-admin Member cannot create or delete profiles or change roles
    ok, _ = mgr.create_profile("Unauthorized", role="admin")
    assert ok is False
    ok, _ = mgr.delete_profile("admin")
    assert ok is False

    # Lock workspace and unlock back into Admin with password
    mgr.lock_workspace()
    assert mgr.locked is True
    ok, _ = mgr.switch_profile("admin", "admin-pw")
    assert ok is True and mgr.locked is False and mgr.is_active_admin() is True

    # Cannot demote last remaining admin
    ok, _ = mgr.set_role("admin", "member")
    assert ok is False
    # Can promote Alex and then delete Alex cleanly
    ok, _ = mgr.set_role("alex_researcher", "admin")
    assert ok is True and mgr.admin_count() == 2
    ok, _ = mgr.delete_profile("alex_researcher")
    assert ok is True and mgr.admin_count() == 1


def test_excel_formula_engine_and_xlsx_reader(tmp_path: Path) -> None:
    assert parse_cell_coord("A1") == (0, 0)
    assert parse_cell_coord("C4") == (3, 2)

    grid = [
        ["Item", "Val", "Scaled"],
        ["A", "10", "=B2*2"],
        ["B", "20", "=B3+5"],
        ["C", "30", "=SUM(B2:B4)"],
        ["Stats", "=AVG(B2:B4)", "=MAX(B2:B4)-MIN(B2:B4)"],
    ]
    assert evaluate_formula("=B2*2", grid) == "20"
    assert evaluate_formula("=B3+5", grid) == "25"
    assert evaluate_formula("=SUM(B2:B4)", grid) == "60"
    assert evaluate_formula("=AVG(B2:B4)", grid) == "20"
    assert evaluate_formula("=MAX(B2:B4)-MIN(B2:B4)", grid) == "20"
    assert evaluate_formula("=COUNT(B2:B4)", grid) == "3"

    # Build minimal valid .xlsx zip and verify pure-stdlib reader
    xlsx_path = tmp_path / "mini.xlsx"
    shared_xml = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        "<si><t>Metric</t></si><si><t>Score</t></si>"
        "</sst>"
    )
    sheet_xml = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        "<sheetData>"
        '<row r="1"><c r="A1" t="s"><v>0</v></c><c r="B1" t="s"><v>1</v></c></row>'
        '<row r="2"><c r="A2" t="inlineStr"><is><t>A_tau</t></is></c><c r="B2"><v>1.0</v></c></row>'
        "</sheetData></worksheet>"
    )
    with zipfile.ZipFile(xlsx_path, "w") as zf:
        zf.writestr("xl/sharedStrings.xml", shared_xml)
        zf.writestr("xl/worksheets/sheet1.xml", sheet_xml)

    rows = read_xlsx_rows(xlsx_path)
    assert rows == [["Metric", "Score"], ["A_tau", "1.0"]]


def test_os_apps_catalog_and_helpers() -> None:
    assert len(OS_DESKTOP_APPS) == 46
    for req in (
        "files", "clock", "calendar", "excel", "libreoffice", "libreoffice_writer",
        "libreoffice_calc", "doc_viewer", "doc_scanner", "shotwell", "vlc", "camera",
        "characters", "fonts", "language_support", "brave", "tor_browser", "transmission",
        "mullvad_vpn", "cisco_vpn", "forticlient_vpn", "cisco_packet_tracer", "cisco_webex",
        "cisco_cml", "netsec_lab",
        "shodan", "security_center", "vim", "htop", "black_box", "idle",
        "winetricks", "resources", "sysprof", "scrcpy", "gscriptor", "dosbox_x", "xdot",
        "software_center", "software_updater", "startup_disk", "firmware_drivers", "logs",
    ):
        assert req in OS_DESKTOP_APP_BY_ID
        info = probe_os_app_availability(OS_DESKTOP_APP_BY_ID[req])
        assert info["id"] == req

    # External host launches stay safely guarded under pytest
    res = launch_host_os_app("vlc")
    assert res["ok"] is True
    assert res["status"] == "test_guarded"

    assert format_duration_hms(3661.5, include_centis=True) == "01:01:01.50"
    assert format_file_size(2048) == "2.0 KB"
    hw = probe_system_hardware_summary()
    assert hw["hostname"]
    assert hw["kernel"]


def test_full_os_gtk_apps_topbar_clock_and_22_settings_panels(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    if not os.environ.get("DISPLAY") and not os.environ.get("WAYLAND_DISPLAY"):
        pytest.skip("No GUI display available")

    monkeypatch.setenv("GEM_NO_EXTERNAL_LAUNCH", "1")
    from caustic.events import CausticSession
    from caustic.gtk_app import CausticWindow, pump

    sess = CausticSession(session_dir=tmp_path / "sess_v290")
    win = CausticWindow(sess)
    try:
        win.show_all()
        pump(timeout=0.15)

        # 1. HeaderBar invariants + Live Top Bar Clock
        assert [w for w in win.header.get_children() if w is not win.header_center_box] == []
        assert win.hdr_clock_btn.get_label().strip() != ""

        # 2. Native Files App
        win.activate_shell_app("files")
        pump(timeout=0.10)
        assert win.bp_stack.get_visible_child_name() == "files"
        (tmp_path / "demo.csv").write_text("Name,Val\nAlpha,42\n", encoding="utf-8")
        fv = win.gem_files_view
        fv._starred_store = tmp_path / "starred.json"
        fv.navigate_to(tmp_path)
        assert fv.toggle_view_mode() == "list"
        assert fv.toggle_view_mode() == "grid"
        fv._select_item(tmp_path / "demo.csv")
        fv._toggle_star_selected()

        # 3. Native Clock & Calendar
        win.activate_shell_app("clock")
        pump(timeout=0.10)
        assert win.bp_stack.get_visible_child_name() == "clock"
        cv = win.gem_clock_view
        cv._alarms_store = tmp_path / "alarms.json"
        assert cv.add_alarm("08:15", "Lab Standup") is True
        assert len(load_alarms(tmp_path / "alarms.json")) == 1
        cv.toggle_stopwatch()
        assert cv.record_lap()
        cv.reset_stopwatch()
        cv.set_timer_seconds(120)

        win.activate_shell_app("calendar")
        pump(timeout=0.10)
        assert win.bp_stack.get_visible_child_name() == "calendar"
        calv = win.gem_calendar_view
        calv._events_store = tmp_path / "cal.json"
        assert calv.add_event(calv.selected_iso_date(), "GEM v2.9.0 Release", "14:00") is True
        assert len(load_calendar_events(tmp_path / "cal.json")) == 1

        # 4. Native Microsoft Excel
        win.activate_shell_app("excel")
        pump(timeout=0.10)
        assert win.bp_stack.get_visible_child_name() == "excel"
        ev = win.gem_excel_view
        assert ev.set_cell(0, 0, "12") == "12"
        assert ev.set_cell(0, 1, "=A1*3") == "36"
        assert ev.open_excel_web() == "test_guarded"
        assert ev.launch_libreoffice_calc() == "test_guarded"
        out_csv = tmp_path / "export.csv"
        assert ev.save_csv(out_csv) is True
        assert out_csv.is_file()

        # 5. Native OS Apps Hub, Logs, Characters, Fonts
        for aid in ("os_apps", "logs", "characters", "fonts"):
            win.activate_shell_app(aid)
            pump(timeout=0.08)
            assert win.bp_stack.get_visible_child_name() == aid

        # 6. Host OS app launch from Show Apps stays safely test-guarded
        for host_aid in ("libreoffice", "vlc", "brave", "vim", "htop", "security_center"):
            assert host_aid in GEM_APP_BY_ID
            win.activate_shell_app(host_aid)

        # 7. Full 22-Category OS Settings + Curated Wallpaper Gallery
        win.activate_shell_app("settings")
        pump(timeout=0.10)
        sv = win.gem_settings_view
        required_cats = (
            "wifi", "network", "bluetooth", "displays", "sound", "power",
            "multitasking", "appearance", "dock", "look", "apps", "notifications",
            "search", "online_accounts", "sharing", "wellbeing", "mouse_touchpad",
            "keyboard", "color", "printers", "accessibility", "privacy_security",
            "system", "layout", "sessions", "models", "safety", "terminal", "about",
        )
        for cat in required_cats:
            sv.select_category(cat)
            assert sv.stack.get_visible_child_name() == cat

        assert win.set_canvas_wallpaper("builtin:02_optical_prism", persist=False) == "builtin:02_optical_prism"
        assert win.set_canvas_wallpaper("", persist=False) == ""

        # 8. Native Ubuntu-style App Center, Storefronts, Offload & Restore, White House & Team Profiles
        from caustic.gem_external_apps_view import GEM_WEB_APP_BY_ID
        for new_web in ("apple_app_store", "graphene_app_store", "tiktok", "x_com", "instagram", "doordash", "ebay", "white_house", "oreilly_learn"):
            assert new_web in GEM_WEB_APP_BY_ID
            assert new_web in GEM_APP_BY_ID
            win.activate_shell_app(new_web)

        win.activate_shell_app("profiles")
        pump(timeout=0.08)
        assert win.bp_stack.get_visible_child_name() == "profiles"
        pv = win.gem_profiles_view
        pv.manager = GemProfileManager(store_path=tmp_path / "ui_profiles.json")
        pv.refresh()
        assert pv.manager.create_profile("Team Member", role="member", password="pw1")[0] is True
        pv.lock_now()
        assert pv.manager.locked is True
        pv._attempt_switch("team_member", "pw1")
        assert pv.manager.locked is False

        win.activate_shell_app("app_store")
        pump(timeout=0.10)
        assert win.bp_stack.get_visible_child_name() == "app_store"
        store_file = tmp_path / "offloaded.json"
        store_v = win.gem_app_store_view
        store_v._store_path = store_file
        store_v._get_offloaded_apps = lambda: load_offloaded_apps(store_file)
        store_v._on_offload_app = lambda aid: win.offload_shell_app(aid, store_path=store_file)
        store_v._on_restore_app = lambda aid: win.restore_shell_app(aid, store_path=store_file)

        # Offload an instantiated panel ("excel") -> releases lazy panel memory + marks offloaded
        assert win._is_panel_loaded("excel") is True
        assert win.offload_shell_app("excel", store_path=store_file) is True
        assert win._is_panel_loaded("excel") is False
        assert "excel" in load_offloaded_apps(store_file)
        # Protected core apps cannot be offloaded
        assert win.offload_shell_app("app_store", store_path=store_file) is False
        assert win.offload_shell_app("software_updater", store_path=store_file) is False
        assert win.offload_shell_app("profiles", store_path=store_file) is False
        # Browse Ubuntu-style App Center sections cleanly
        for sec in ("explore", "Productivity", "Social & Shop", "manage", "offloaded", "updates"):
            store_v.select_section(sec)
        # Restore excel -> ready to re-materialize on demand
        assert win.restore_shell_app("excel", store_path=store_file) is True
        assert "excel" not in load_offloaded_apps(store_file)

        # 9. Show Apps Page 4 (index 3: OS, Office & Software Updater) shows >= 23 apps cleanly
        win.toggle_show_apps(True)
        win.show_apps_overlay.set_page(3)
        pump(timeout=0.08)
        assert len(win.show_apps_overlay._current_items) >= 23
        assert any(s.id == "software_updater" for s in win.show_apps_overlay._current_items)
        win.toggle_show_apps(False)
    finally:
        win.destroy()
        pump(timeout=0.05)
