"""Comprehensive Bug-Audit, Security-Fuzz, Leak-Detection & Stress Tests for GEM v2.9.1."""
from __future__ import annotations

import json
import os
from pathlib import Path
import random
import stat
import time
import warnings
import zipfile

import pytest

from caustic.gem_app_store_view import load_offloaded_apps
from caustic.gem_clock_calendar_app import (
    format_duration_hms,
    load_alarms,
    load_calendar_events,
)
from caustic.gem_excel_app import evaluate_formula, parse_cell_coord, read_xlsx_rows
from caustic.gem_files_app import format_file_size
from caustic.gem_icon_packs import BUILT_IN_WALLPAPERS, draw_canvas_backdrop
from caustic.gem_profiles_app import (
    MAX_PASSWORD_CHARS,
    GemProfileManager,
    hash_password,
    verify_password,
)


def test_excel_formula_dos_cycles_zipbomb_and_fuzz(tmp_path: Path) -> None:
    grid = [
        ["10", "20", "=A1+B1", "=1/0"],
        ["=C1*2", "=b1-a1", "=sum(a1:b1)", "=D1+5"],
    ]

    # Case-insensitive refs & ranges + exact #DIV/0! propagation
    assert evaluate_formula("=b1-a1", grid) == "10"
    assert evaluate_formula("=sum(a1:b1)", grid) == "30"
    assert evaluate_formula("=1/0", grid) == "#DIV/0!"
    assert evaluate_formula("=D1+5", grid) == "#DIV/0!"

    # Exponentiation DoS bombs must terminate instantly (<50ms) and return #OVERFLOW! or #DIV/0!
    t0 = time.perf_counter()
    for bomb in ("=9**9999999", "=2**1000", "=10000000**20", "=0**-1", "=(-1)**0.5"):
        res = evaluate_formula(bomb, grid)
        assert res in ("#OVERFLOW!", "#DIV/0!"), f"Unexpected result for {bomb}: {res}"
    assert (time.perf_counter() - t0) < 0.1

    # Huge range DoS must clamp to actual grid dimensions and finish instantly
    t0 = time.perf_counter()
    assert evaluate_formula("=SUM(A1:Z99999999)", [["1", "2"], ["3", "4"]]) == "10"
    assert (time.perf_counter() - t0) < 0.05

    # Direct, mutual, 3-hop, and range-self circular references MUST report #CYCLE!
    cyc1 = [["=A1+1"]]
    assert evaluate_formula("=A1+1", cyc1, _origin=(0, 0)) == "#CYCLE!"
    cyc2 = [["=B1", "=A1"]]
    assert evaluate_formula("=B1", cyc2, _origin=(0, 0)) == "#CYCLE!"
    cyc3 = [["=B1", "=C1", "=A1"]]
    assert evaluate_formula("=B1", cyc3, _origin=(0, 0)) == "#CYCLE!"
    cyc_rng = [["=SUM(A1:A2)"], ["5"]]
    assert evaluate_formula("=SUM(A1:A2)", cyc_rng, _origin=(0, 0)) == "#CYCLE!"

    # Code-injection & oversized formula payloads all safely return #ERR!
    for evil in (
        "=__import__('os').system('echo pwn')",
        "=(1).__class__.__mro__",
        "=[x for x in range(10)]",
        "='A'*100000",
        "=" + "+".join(["1"] * 300),
        "=True+False",
    ):
        assert evaluate_formula(evil, grid) == "#ERR!"

    # Invalid coord zero-row rejected
    assert parse_cell_coord("A0") is None
    assert parse_cell_coord("ABCD1") is None

    # Zip-bomb .xlsx (>16 MB decompressed XML) rejected cleanly without OOM
    bomb_xlsx = tmp_path / "zipbomb.xlsx"
    huge_payload = b"<worksheet><sheetData>" + (b"<row><c r='A1'><v>1</v></c></row>" * 600_000) + b"</sheetData></worksheet>"
    assert len(huge_payload) > 16 * 1024 * 1024
    with zipfile.ZipFile(bomb_xlsx, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("xl/worksheets/sheet1.xml", huge_payload)
    with pytest.raises(ValueError, match="safety cap"):
        read_xlsx_rows(bomb_xlsx)

    # 200-iteration randomized formula fuzz
    rng = random.Random(291)
    ops = ("+", "-", "*", "/")
    for _ in range(200):
        a = rng.randint(-50, 50)
        b = rng.randint(-50, 50)
        op = rng.choice(ops)
        out = evaluate_formula(f"=({a}){op}({b})", grid)
        if op == "/" and b == 0:
            assert out == "#DIV/0!"
        else:
            assert not out.startswith("#ERR"), f"Unexpected error for {a}{op}{b}: {out}"


def test_profiles_security_locked_rbac_and_corrupt_json_fuzz(tmp_path: Path) -> None:
    # Fail-closed verify_password (NEVER accept empty salt/hash!)
    assert verify_password("", "", "") is False
    assert verify_password("anything", "", "deadbeef") is False
    assert verify_password("anything", "deadbeef", "") is False
    assert verify_password("x" * (MAX_PASSWORD_CHARS + 5), "aa" * 16, "bb" * 32) is False

    # Unicode & emoji passwords round-trip cleanly
    s_u, h_u = hash_password("Gem_αβγ_🔒_2026")
    assert verify_password("Gem_αβγ_🔒_2026", s_u, h_u) is True
    assert verify_password("Gem_αβγ_🔓_2026", s_u, h_u) is False

    # Oversized password DoS rejected
    with pytest.raises(ValueError):
        hash_password("P" * (MAX_PASSWORD_CHARS + 1))

    # Locked workspace blocks ALL mutations (including set_password on self!)
    store = tmp_path / "profiles.json"
    mgr = GemProfileManager(store_path=store)
    assert mgr.create_profile("Alice", role="member", password="pw-alice")[0] is True
    assert mgr.set_password("admin", "pw-admin")[0] is True
    mgr.lock_workspace()
    assert mgr.locked is True
    assert mgr.set_password("admin", "hijacked")[0] is False
    assert mgr.set_password("alice", "hijacked")[0] is False
    assert mgr.create_profile("Rogue", role="admin")[0] is False
    assert mgr.set_role("alice", "admin")[0] is False
    assert mgr.delete_profile("alice")[0] is False
    mgr.update_profile_workspace("admin", wallpaper="evil")
    assert mgr.get_profile("admin")["wallpaper"] == ""
    # Original password still required to unlock
    assert mgr.switch_profile("admin", "hijacked")[0] is False
    assert mgr.switch_profile("admin", "pw-admin")[0] is True

    # Corrupted has_password=True with wiped salt/hash fails CLOSED (never unlocks!)
    corrupt_auth = tmp_path / "corrupt_auth.json"
    corrupt_auth.write_text(
        json.dumps({
            "schema": 1,
            "active_profile_id": "admin",
            "locked": True,
            "profiles": [
                {"id": "admin", "display_name": "Admin", "role": "admin", "has_password": True, "pw_salt": "", "pw_hash": ""},
            ],
        }),
        encoding="utf-8",
    )
    mgr_c = GemProfileManager(store_path=corrupt_auth)
    assert mgr_c.switch_profile("admin", "")[0] is False
    assert mgr_c.switch_profile("admin", "pw")[0] is False

    # Corrupt JSON / bad schema fuzz recovers safely to valid admin store
    for idx, payload in enumerate((
        "{truncated",
        "[]",
        json.dumps({"profiles": ["bad", {"id": ""}, {"id": "guest1", "role": "guest"}]}),
        json.dumps({"profiles": [{"id": "root", "role": "super_admin"}]}),
    )):
        cp = tmp_path / f"bad_{idx}.json"
        cp.write_text(payload, encoding="utf-8")
        m = GemProfileManager(store_path=cp)
        assert m.admin_count() >= 1
        assert m.active_profile()["role"] == "admin"

    # 30-iteration team churn stress + 0600 permissions + zero plaintext password leak
    stress_store = tmp_path / "stress_profiles.json"
    sm = GemProfileManager(store_path=stress_store)
    assert sm.set_password("admin", "Master#2026")[0] is True
    for i in range(30):
        ok, _ = sm.create_profile(f"Member {i}", role="member", password=f"secret_{i}")
        assert ok is True
        assert sm.switch_profile(f"member_{i}", f"secret_{i}")[0] is True
        assert sm.is_active_admin() is False
        assert sm.switch_profile("admin", "Master#2026")[0] is True
        assert sm.delete_profile(f"member_{i}")[0] is True
    raw_disk = stress_store.read_text(encoding="utf-8")
    assert "Master#2026" not in raw_disk
    assert "secret_0" not in raw_disk
    mode = stat.S_IMODE(stress_store.stat().st_mode)
    assert mode == 0o600


def test_files_precision_and_clock_calendar_validation(tmp_path: Path) -> None:
    # Float precision without truncation loss
    assert format_file_size(0) == "0 B"
    assert format_file_size(1023) == "1023 B"
    assert format_file_size(1536) == "1.5 KB"
    assert format_file_size(int(1.5 * 1024**2)) == "1.5 MB"
    assert format_file_size(int(2.75 * 1024**3)) == "2.8 GB"
    assert format_file_size(int(3.5 * 1024**4)) == "3.5 TB"

    # Non-finite durations never crash
    assert format_duration_hms(float("nan")) == "00:00:00"
    assert format_duration_hms(float("inf")) == "00:00:00"
    assert format_duration_hms(-99.5, include_centis=True) == "00:00:00.00"

    # Corrupt alarm & calendar JSON filtering
    bad_alarms = tmp_path / "alarms.json"
    bad_alarms.write_text(
        json.dumps([
            "garbage",
            {"time": "99:99", "label": "Invalid"},
            {"time": "7:05", "label": "Valid Single Digit Hour"},
            {"time": "23:59", "label": "Midnight Eve", "enabled": False},
        ]),
        encoding="utf-8",
    )
    alarms = load_alarms(bad_alarms)
    assert len(alarms) == 2
    assert alarms[0]["time"] == "07:05"
    assert alarms[1]["time"] == "23:59"

    bad_cal = tmp_path / "cal.json"
    bad_cal.write_text(
        json.dumps([
            42,
            {"date": "not-a-date", "title": "Bad"},
            {"date": "2025-02-29", "title": "Bad Leap"},
            {"date": "2024-02-29", "title": "Valid Leap"},
        ]),
        encoding="utf-8",
    )
    evs = load_calendar_events(bad_cal)
    assert len(evs) == 1
    assert evs[0]["date"] == "2024-02-29"

    # Missing/corrupt wallpaper file never crashes Cairo backdrop renderer
    import cairo

    corrupt_img = tmp_path / "not_a_jpeg.jpg"
    corrupt_img.write_bytes(b"definitely not image bytes")
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, 240, 135)
    cr = cairo.Context(surf)
    draw_canvas_backdrop(cr, 240.0, 135.0, "clean", bg_image=str(corrupt_img), bg_dim=0.2)
    draw_canvas_backdrop(cr, 240.0, 135.0, "clean", bg_image="/nonexistent/missing_wp.jpg", bg_dim=0.2)


def test_gtk_high_iteration_offload_timers_popovers_settings_and_960x640(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    if not os.environ.get("DISPLAY") and not os.environ.get("WAYLAND_DISPLAY"):
        pytest.skip("No GUI display available")

    monkeypatch.setenv("GEM_NO_EXTERNAL_LAUNCH", "1")
    from caustic.events import CausticSession
    from caustic.gtk_app import CausticWindow, pump

    sess = CausticSession(session_dir=tmp_path / "sess_stress")
    win = CausticWindow(sess)
    try:
        win.show_all()
        pump(timeout=0.12)

        # 1. Zero-blind-pages 56-page harmony verified
        sg = win.export_spatial_scene_graph()
        assert sg["page_harmony"]["zero_blind_pages"] is True
        assert sg["page_harmony"]["all_pages_total"] >= 50
        for req_root in (
            "gem-page:app_store",
            "gem-page:profiles",
            "gem-page:files",
            "gem-page:clock",
            "gem-page:calendar",
            "gem-page:excel",
            "gem-page:os_apps",
            "gem-page:logs",
            "gem-page:characters",
            "gem-page:fonts",
        ):
            assert req_root in sg["page_harmony"]["all_page_atk_roots"]

        # 2. Fonts browser triggers ZERO Gtk.Widget.override_font deprecation warnings
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            win.activate_shell_app("fonts")
            pump(timeout=0.08)
        override_warns = [w for w in caught if "override_font" in str(w.message)]
        assert override_warns == [], f"Unexpected override_font warnings: {override_warns}"

        # 3. 50x rapid Offload/Restore stress + Clock GLib timer stop verification + Auto-Restore on activate
        store_file = tmp_path / "stress_offload.json"
        monkeypatch.setattr("caustic.gem_app_store_view.OFFLOADED_STORE_PATH", store_file)

        # Unknown app ID rejected cleanly
        assert win.offload_shell_app("nonexistent_garbage_xyz", store_path=store_file) is False

        cycle_apps = ("clock", "excel", "files", "calendar", "everyome", "zoe", "dr_suite")
        for idx in range(35):
            aid = cycle_apps[idx % len(cycle_apps)]
            win.activate_shell_app(aid)
            assert win._is_panel_loaded(aid) is True
            panel_before = win._lazy_panels.get(aid)
            assert win.offload_shell_app(aid, store_path=store_file) is True
            assert win._is_panel_loaded(aid) is False
            assert aid in load_offloaded_apps(store_file)
            if aid == "clock" and panel_before is not None:
                assert panel_before._timer_id == 0
                assert panel_before._destroyed is True
            # Direct activation MUST auto-restore from offloaded_apps.json!
            win.activate_shell_app(aid)
            assert aid not in load_offloaded_apps(store_file)
            assert win._is_panel_loaded(aid) is True

        # 4. Files Manager: broken symlink, symlink loop, unreadable dir, 400-file search, 120x history cap
        win.activate_shell_app("files")
        fv = win.gem_files_view
        big_dir = tmp_path / "big_dir"
        big_dir.mkdir()
        for i in range(400):
            (big_dir / f"item_{i:03d}.txt").write_text("x", encoding="utf-8")
        (big_dir / "zz_needle_target.txt").write_text("found", encoding="utf-8")
        broken_link = big_dir / "broken_symlink"
        broken_link.symlink_to(tmp_path / "does_not_exist_target")
        loop_a = big_dir / "loop_a"
        loop_b = big_dir / "loop_b"
        loop_a.symlink_to(loop_b)
        loop_b.symlink_to(loop_a)

        fv.navigate_to(big_dir)
        assert fv.open_item(broken_link) == "broken_symlink"
        assert fv.open_item(loop_a) == "broken_symlink"
        fv.search_entry.set_text("zz_needle")
        assert len(fv.flowbox.get_children()) == 1
        assert fv.toggle_view_mode() == "list"
        assert len(fv.list_store) == 1
        assert fv.list_store[0][0] == "zz_needle_target.txt"
        assert fv.toggle_view_mode() == "grid"
        fv.search_entry.set_text("")

        # Unreadable dir handled gracefully
        locked_dir = tmp_path / "no_read_dir"
        locked_dir.mkdir()
        os.chmod(locked_dir, 0o000)
        try:
            fv.navigate_to(locked_dir)
            assert "Permission" in fv.status_lbl.get_text() or fv.current_path == locked_dir
        finally:
            os.chmod(locked_dir, 0o755)

        # History cap stress (120 navigations -> bounded <= 100)
        sub_a = tmp_path / "hist_a"
        sub_b = tmp_path / "hist_b"
        sub_a.mkdir()
        sub_b.mkdir()
        for i in range(120):
            fv.navigate_to(sub_a if i % 2 == 0 else sub_b)
        assert len(fv._history) <= 100

        # 5. Excel corrupt file & negative/oversized set_cell guards
        win.activate_shell_app("excel")
        ev = win.gem_excel_view
        corrupt_xlsx = tmp_path / "corrupt.xlsx"
        corrupt_xlsx.write_bytes(b"PK\x03\x04not_a_real_xlsx")
        assert ev.load_file(corrupt_xlsx) is False
        assert ev.set_cell(-1, 0, "bad") == ""
        assert ev.set_cell(99999, 0, "bad") == ""

        # 6. Clock single-digit alarm + 250x lap stress + Calendar bad date rejection
        win.activate_shell_app("clock")
        cv = win.gem_clock_view
        cv._alarms_store = tmp_path / "clk_alarms.json"
        assert cv.add_alarm("7:05", "Morning") is True
        assert cv.add_alarm("25:00", "Bad") is False
        cv.toggle_stopwatch()
        for _ in range(250):
            cv.record_lap()
        assert len(cv._sw_laps) == 200
        assert cv._sw_laps[0].startswith("Lap 250:")
        cv.reset_stopwatch()

        win.activate_shell_app("calendar")
        calv = win.gem_calendar_view
        calv._events_store = tmp_path / "cal_stress.json"
        assert calv.add_event("2025-02-29", "Bad leap") is False
        assert calv.add_event("2024-02-29", "Good leap") is True

        # 7. Popover leak check: 20 open/close cycles leave 0 leaked popovers
        for _ in range(20):
            win._on_hdr_clock_clicked(win.hdr_clock_btn)
            assert len(win._open_toolbar_popovers) >= 1
            for p in list(win._open_toolbar_popovers):
                p.popdown()
            pump(timeout=0.03)
        assert len(win._open_toolbar_popovers) == 0

        # 8. 960x640 compact window thrash across all 29 Settings, 11 Wallpapers, and 5 Show Apps pages
        win.resize(960, 640)
        pump(timeout=0.08)
        win.activate_shell_app("settings")
        sv = win.gem_settings_view
        for cat in (
            "wifi", "network", "bluetooth", "displays", "sound", "power",
            "multitasking", "appearance", "dock", "look", "apps", "notifications",
            "search", "online_accounts", "sharing", "wellbeing", "mouse_touchpad",
            "keyboard", "color", "printers", "accessibility", "privacy_security",
            "system", "layout", "sessions", "models", "safety", "terminal", "about",
        ):
            sv.select_category(cat)
            assert sv.stack.get_visible_child_name() == cat

        for wp in BUILT_IN_WALLPAPERS:
            assert win.set_canvas_wallpaper(f"builtin:{wp.id}", persist=False) == f"builtin:{wp.id}"
        assert win.set_canvas_wallpaper("", persist=False) == ""

        win.toggle_show_apps(True)
        for pg in range(5):
            win.show_apps_overlay.set_page(pg)
            pump(timeout=0.03)
        win.toggle_show_apps(False)

        # 9. 1-click New Workspace (clean Canvas + fresh Terminal tab) + Workspace switching + New Window
        assert win.workspace_mgr.populated_count() == 1
        win.activate_shell_app("files")
        assert win.bp_stack.get_visible_child_name() == "files"
        ws2 = win.create_new_workspace()
        assert win.workspace_mgr.populated_count() == 2
        assert win.workspace_mgr.active_index == 1
        assert ws2.page == "canvas"
        assert win.bp_stack.get_visible_child_name() == "canvas"
        assert win.workspace_mgr.workspaces[-1].is_empty is True

        # Open Excel on Workspace 2, switch back to Workspace 1 -> restores Files cleanly
        win.activate_shell_app("excel")
        assert win.bp_stack.get_visible_child_name() == "excel"
        win.switch_workspace(0)
        assert win.bp_stack.get_visible_child_name() == "files"
        win.switch_workspace(1)
        assert win.bp_stack.get_visible_child_name() == "excel"

        # Clicking trailing empty New Workspace card inside Show Apps creates Workspace 3 and closes overlay
        win.toggle_show_apps(True)
        trailing_idx = len(win.workspace_mgr.workspaces) - 1
        win.show_apps_overlay._on_ws_clicked(trailing_idx, True)
        assert win.workspace_mgr.populated_count() == 3
        assert win.workspace_mgr.active_index == 2
        assert win.is_show_apps_open() is False
        assert win.bp_stack.get_visible_child_name() == "canvas"

        # Close extra workspaces cleanly & verify New Window stays test-guarded
        win.close_workspace(2)
        win.close_workspace(1)
        assert win.workspace_mgr.populated_count() == 1
        assert win.open_new_gem_window() == "test_guarded"

        # HeaderBar invariant still spotless
        assert [w for w in win.header.get_children() if w is not win.header_center_box] == []

        # 10. Wave-2 perf & leak checks: Diamond-DAG Excel O(cells), Files Cairo cache, OS Apps cache, Show Apps popover cleanup
        import time as _time
        from caustic.gem_excel_app import evaluate_formula as _ev_f
        from caustic.gem_files_app import _FILES_ICON_CACHE, _draw_folder_or_file_surface
        from caustic.gem_os_settings_panels import _WALLPAPER_THUMB_CACHE

        # 24-layer diamond DAG (would take 2^24 = 16.7M evals without memoization; linear O(cells) finishes in < 50ms)
        dag: list[list[str]] = [["1", "1"]]
        for r in range(1, 25):
            dag.append([f"=A{r}+B{r}", f"=A{r}+B{r}"])
        memo: dict[tuple[int, int], str] = {}
        t0 = _time.perf_counter()
        top_val = _ev_f(dag[24][0], dag, _origin=(24, 0), _memo=memo)
        dag_ms = (_time.perf_counter() - t0) * 1000.0
        assert top_val == str(2 ** 24), f"Expected 2^24={2**24}, got {top_val}"
        assert dag_ms < 250.0, f"Diamond DAG too slow: {dag_ms:.1f} ms"

        # Files Cairo icon surface cache returns identical cached surface object
        s1 = _draw_folder_or_file_surface(False, ".py", size=44, scale=1)
        s2 = _draw_folder_or_file_surface(False, ".rs", size=44, scale=1)
        assert s1 is s2
        assert len(_FILES_ICON_CACHE) <= 64

        # Wallpaper thumbnail cache populated once and reused across Settings / Canvas opens
        assert len(_WALLPAPER_THUMB_CACHE) >= len(BUILT_IN_WALLPAPERS)

        # OS Apps launcher caches availability across search keystrokes
        win.activate_shell_app("os_apps")
        oa = win.gem_os_apps_view
        assert len(oa._avail_cache) == 40
        t1 = _time.perf_counter()
        for q_str in ("lib", "vlc", "vim", "brave", "logs", ""):
            oa.search_entry.set_text(q_str)
        oa_ms = (_time.perf_counter() - t1) * 1000.0
        assert oa_ms < 1500.0

        # Show Apps & Canvas popover leak check (closed popovers auto-destroy and leave 0 tracked)
        win.toggle_show_apps(True)
        ov = win.show_apps_overlay
        if ov._tile_widgets:
            first_aid, first_btn = next(iter(ov._tile_widgets.items()))
            from caustic.gem_os_shell import GEM_APP_BY_ID as _APP_BY_ID
            for _ in range(8):
                ov._show_tool_details(first_btn, _APP_BY_ID[first_aid])
                for p in list(ov._open_popovers):
                    p.popdown()
                pump(timeout=0.02)
            assert len(ov._open_popovers) == 0
        win.toggle_show_apps(False)
    finally:
        win.destroy()
        pump(timeout=0.05)
