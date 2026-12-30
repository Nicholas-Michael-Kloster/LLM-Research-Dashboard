"""Comprehensive verification suite for:
  1. Native GEM App Center 3-State Lifecycle (Available / Installed / Offloaded),
     SHA-384 .gemss.zip atomic staging, code-vs-data separation on offload,
     re-download/restore with zero data loss, and pull-only Publisher workflow
     (never filling up users' Canvas, Quick Dock, or Show Apps).
  2. Canvas / Quick Dock / Top Bar / Show Apps hiding of offloaded apps.
  3. Top Bar Clock Pill hidden-by-default (NOT removed) preference + live OS
     time/timezone sync (`sync_process_timezone`, `get_live_local_datetime`,
     `format_topbar_clock`, 12h/24h/auto, `SystemClockJumpWatcher`).
"""
from __future__ import annotations

from datetime import datetime, timezone
import json
import os
from pathlib import Path
import time

import pytest

from caustic.cli import main as cli_main
from caustic.gem_app_store_registry import (
    BUNDLED_CATALOG_PATH,
    CORE_PROTECTED_APP_IDS,
    GemAppStoreRegistry,
    StoreAppEntry,
    atomic_write_json,
    seal_catalog_document,
    verify_catalog_document,
)
from caustic.gem_clock_calendar_app import (
    format_topbar_clock,
    get_live_local_datetime,
    normalize_clock_format,
    sync_process_timezone,
)
from caustic.gem_os_shell import DEFAULT_CANVAS_ICONS, normalize_shell_prefs


def _drain_gtk(rounds: int = 8) -> None:
    import gi

    gi.require_version("Gtk", "3.0")
    from gi.repository import Gtk

    for _ in range(rounds):
        while Gtk.events_pending():
            Gtk.main_iteration_do(False)


def test_bundled_store_catalog_is_sha384_sealed_and_never_pushes_to_canvas() -> None:
    assert BUNDLED_CATALOG_PATH.is_file()
    raw = json.loads(BUNDLED_CATALOG_PATH.read_text(encoding="utf-8"))
    ver = verify_catalog_document(raw)
    assert ver["ok"] is True, ver
    assert ver["epoch"] >= 1
    assert len(ver["entries"]) >= 6
    for entry in ver["entries"]:
        assert entry.default_on_canvas is False
        assert entry.app_id not in CORE_PROTECTED_APP_IDS

    # Tampering must fail closed
    tampered = dict(raw)
    tampered["epoch"] = 999
    bad = verify_catalog_document(tampered)
    assert bad["ok"] is False
    assert any("SHA-384" in e for e in bad["errors"])

    # Rollback protection must reject older epoch
    rb = verify_catalog_document(raw, min_epoch=ver["epoch"] + 1)
    assert rb["ok"] is False
    assert any("Rollback" in e for e in rb["errors"])


def test_publish_install_offload_reinstall_preserves_user_data_and_blocks_tamper(tmp_path: Path) -> None:
    store_root = tmp_path / "store"
    reg = GemAppStoreRegistry(store_root=store_root)

    # Create a real SpeedStart app source folder
    app_src = tmp_path / "sample_app_src"
    app_src.mkdir()
    (app_src / "main.py").write_text("print('hello from gem store')\n", encoding="utf-8")
    (app_src / "README.txt").write_text("Sample optional app\n", encoding="utf-8")

    # 1. Publish into Store Catalog -> starts strictly as Available, default_on_canvas=False
    pub = reg.publish_app(
        app_id="signal_scope",
        title="Signal Scope",
        category="Science & Bio",
        description="Optional DSP scope app distributed via SHA-384 .gemss.zip.",
        version="1.2.0",
        accent="blue",
        source_dir=app_src,
    )
    assert pub["ok"] is True, pub
    assert pub["state"] == "available"
    assert pub["default_on_canvas"] is False
    assert Path(pub["bundle_path"]).is_file()
    assert len(pub["bundle_sha384"]) == 96
    assert reg.app_state("signal_scope") == "available"

    # 2. Install from Store -> verifies SHA-384, unpacks into packages/<id>/<ver>, creates separate data/config dirs
    inst = reg.install_store_app("signal_scope")
    assert inst["ok"] is True, inst
    assert inst["state"] == "installed"
    assert inst["added_to_canvas"] is False
    pkg_dir = Path(inst["package_dir"])
    data_dir = Path(inst["data_dir"])
    cfg_dir = Path(inst["config_dir"])
    assert (pkg_dir / "main.py").is_file()
    assert data_dir.is_dir()
    assert cfg_dir.is_dir()

    # Write persistent user data & config
    user_note = data_dir / "workspace_notes.txt"
    user_cfg = cfg_dir / "prefs.json"
    user_note.write_text("precious research notes", encoding="utf-8")
    user_cfg.write_text('{"zoom": 1.5}\n', encoding="utf-8")

    # 3. Offload -> removes immutable code payload, reclaims bytes, keeps user data/config intact!
    off = reg.offload_app("signal_scope")
    assert off["ok"] is True, off
    assert off["state"] == "offloaded"
    assert off["reclaimed_bytes"] > 0
    assert off["user_data_preserved"] is True
    assert not (store_root / "packages" / "signal_scope").exists()
    assert user_note.read_text(encoding="utf-8") == "precious research notes"
    assert user_cfg.read_text(encoding="utf-8") == '{"zoom": 1.5}\n'
    assert "signal_scope" in reg.get_offloaded_ids()

    # 4. Tamper with the bundle -> Reinstall MUST refuse before extraction!
    bundle_file = Path(pub["bundle_path"])
    orig_bytes = bundle_file.read_bytes()
    bundle_file.write_bytes(orig_bytes[:-4] + b"XXXX")
    bad_restore = reg.restore_app("signal_scope")
    assert bad_restore["ok"] is False
    assert "SHA-384" in str(bad_restore.get("error", ""))
    assert not (store_root / "packages" / "signal_scope").exists()

    # 5. Restore intact bundle -> Reinstall succeeds with user data 100% preserved!
    bundle_file.write_bytes(orig_bytes)
    restored = reg.restore_app("signal_scope")
    assert restored["ok"] is True, restored
    assert restored["state"] == "installed"
    assert (Path(restored["package_dir"]) / "main.py").is_file()
    assert user_note.read_text(encoding="utf-8") == "precious research notes"
    assert user_cfg.read_text(encoding="utf-8") == '{"zoom": 1.5}\n'
    assert "signal_scope" not in reg.get_offloaded_ids()

    # 6. Explicit progressive-disclosure purge removes saved user data
    purged = reg.purge_app_data("signal_scope")
    assert purged["ok"] is True and purged["purged"] is True
    assert not user_note.exists()


def test_remote_catalog_sync_and_cli_store_commands(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    store_root = tmp_path / "cli_store"
    feed_file = tmp_path / "remote_feed.json"
    doc = seal_catalog_document(
        [
            StoreAppEntry(
                app_id="kinetics_lab",
                title="Kinetics Lab",
                version="2.0.0",
                category="Science & Bio",
                description="Optional kinetics tool published to external feed.",
                launch_url="https://example.org/kinetics",
            )
        ],
        epoch=3,
    )
    atomic_write_json(feed_file, doc)

    # Sync from local file:// feed via CLI
    rc = cli_main(["store", "sync", "--url", feed_file.as_uri(), "--store-root", str(store_root), "--json"])
    assert rc == 0
    sync_out = json.loads(capsys.readouterr().out)
    assert sync_out["ok"] is True
    assert sync_out["epoch"] == 3
    assert sync_out["app_count"] == 1

    # List available -> includes kinetics_lab
    rc = cli_main(["store", "list", "--state", "available", "--store-root", str(store_root), "--json"])
    assert rc == 0
    avail_rows = json.loads(capsys.readouterr().out)
    assert any(r["app_id"] == "kinetics_lab" and r["state"] == "available" for r in avail_rows)

    # Install -> offload -> restore -> verify
    for argv in (
        ["store", "install", "kinetics_lab", "--store-root", str(store_root), "--json"],
        ["store", "offload", "kinetics_lab", "--store-root", str(store_root), "--json"],
        ["store", "restore", "kinetics_lab", "--store-root", str(store_root), "--json"],
        ["store", "verify", "--store-root", str(store_root), "--json"],
    ):
        assert cli_main(argv) == 0
        payload = json.loads(capsys.readouterr().out)
        assert payload["ok"] is True


def test_shell_prefs_topbar_clock_hidden_by_default_and_clock_sync_helpers() -> None:
    cfg = normalize_shell_prefs({})
    assert cfg["shell_show_topbar_clock"] is False
    assert cfg["shell_clock_format"] == "auto"
    assert cfg["shell_canvas_icons"] == list(DEFAULT_CANVAS_ICONS)

    cfg_on = normalize_shell_prefs({"shell_show_topbar_clock": True, "shell_clock_format": "12h"})
    assert cfg_on["shell_show_topbar_clock"] is True
    assert cfg_on["shell_clock_format"] == "12h"
    assert normalize_clock_format("invalid") == "auto"

    tz_name = sync_process_timezone(force=True)
    assert isinstance(tz_name, str) and len(tz_name) >= 1

    live_dt = get_live_local_datetime(force_tz_sync=True)
    # Must match wall-clock REALTIME within 2 seconds
    assert abs(live_dt.timestamp() - time.time()) < 2.0
    assert live_dt.tzinfo is not None

    sample = datetime(2026, 12, 30, 16, 47, 5, tzinfo=timezone.utc)
    assert format_topbar_clock(sample, clock_format="24h") == "Wed Dec 30 \u00b7 16:47"
    assert format_topbar_clock(sample, clock_format="12h") == "Wed Dec 30 \u00b7 4:47 PM"
    assert format_topbar_clock(sample, clock_format="24h", show_seconds=True) == "Wed Dec 30 \u00b7 16:47:05"


def test_gtk_topbar_clock_hidden_not_removed_and_offload_hides_from_canvas_dock_show_apps(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    if not os.environ.get("DISPLAY") and not os.environ.get("WAYLAND_DISPLAY"):
        pytest.skip("No GUI display available for GTK integration test.")

    from caustic import gem_app_store_view as store_mod
    from caustic.events import CausticSession
    from caustic.gtk_app import CausticWindow

    off_file = tmp_path / "offloaded_apps.json"
    monkeypatch.setattr(store_mod, "OFFLOADED_STORE_PATH", off_file)
    monkeypatch.setattr("caustic.gtk_app.load_prefs", lambda: {})
    monkeypatch.setattr("caustic.gtk_app.save_prefs", lambda _p: None)
    monkeypatch.setenv("GEM_NO_EXTERNAL_LAUNCH", "1")

    sess = CausticSession(session_dir=tmp_path / "sess_store_clock")
    win = CausticWindow(sess)
    try:
        win.show_all()
        _drain_gtk(10)

        # 1. Top Bar clock pill is HIDDEN by default, NOT removed, and synced to live system time!
        assert hasattr(win, "hdr_clock_btn")
        assert win.get_topbar_clock_visible() is False
        assert win.hdr_clock_btn.get_visible() is False
        assert win._hdr_clock_spacer.get_visible() is False
        lbl_hidden = win.hdr_clock_btn.get_label().strip()
        assert lbl_hidden != "" and "\u00b7" in lbl_hidden

        # Toggle ON -> visible immediately with live computer time (24h & 12h formats)
        assert win.set_topbar_clock_visible(True, persist=False) is True
        _drain_gtk(5)
        assert win.hdr_clock_btn.get_visible() is True
        assert win._hdr_clock_spacer.get_visible() is True
        win.set_topbar_clock_format("12h", persist=False)
        assert ("AM" in win.hdr_clock_btn.get_label()) or ("PM" in win.hdr_clock_btn.get_label())
        win.set_topbar_clock_format("24h", persist=False)
        now_local = get_live_local_datetime(force_tz_sync=True)
        assert f"{now_local.hour:02d}:{now_local.minute:02d}" in win.hdr_clock_btn.get_label()

        # Toggle OFF -> hidden cleanly again, widget still present
        assert win.set_topbar_clock_visible(False, persist=False) is False
        assert win.hdr_clock_btn.get_visible() is False
        assert win.hdr_clock_btn.get_label().strip() != ""

        # 2. Offloading an app ("live") HIDES it from Canvas Zone Cards, Quick Dock, and Show Apps!
        assert "live" in win.gem_canvas_view._home_quick_widgets
        assert "live" in win.gem_canvas_view._dock_widgets
        assert win.offload_shell_app("live") is True
        _drain_gtk(6)
        assert "live" not in win.gem_canvas_view._home_quick_widgets
        assert "live" not in win.gem_canvas_view._dock_widgets
        win.show_apps_overlay.refresh_grid()
        assert all(sp.id != "live" for sp in win.show_apps_overlay._current_items)

        # Restoring brings it right back onto Canvas & Dock with zero layout loss!
        assert win.restore_shell_app("live") is True
        _drain_gtk(6)
        assert "live" in win.gem_canvas_view._home_quick_widgets
        assert "live" in win.gem_canvas_view._dock_widgets

        # 3. Installing an optional Store Catalog app NEVER clutters the user's Canvas!
        before_canvas = list(win._get_shell_prefs()["shell_canvas_icons"])
        before_home_keys = set(win.gem_canvas_view._home_quick_widgets.keys())
        win.activate_shell_app("app_store")
        _drain_gtk(6)
        store_v = win.gem_app_store_view
        for sec in ("explore", "catalog", "Science & Bio", "manage", "offloaded", "updates"):
            store_v.select_section(sec)
            _drain_gtk(2)

        res = win.install_store_app("arxiv_reader")
        assert res["ok"] is True, res
        _drain_gtk(6)
        assert list(win._get_shell_prefs()["shell_canvas_icons"]) == before_canvas
        assert set(win.gem_canvas_view._home_quick_widgets.keys()) == before_home_keys

        # Offload & re-install optional store app cleanly
        assert win.offload_shell_app("arxiv_reader") is True
        assert "arxiv_reader" in win.get_offloaded_apps()
        assert win.restore_shell_app("arxiv_reader") is True
        assert "arxiv_reader" not in win.get_offloaded_apps()
    finally:
        win.destroy()
        _drain_gtk(5)
