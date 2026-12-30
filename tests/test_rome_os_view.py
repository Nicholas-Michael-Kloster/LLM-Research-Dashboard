"""Tests for Native Embedded GEM / Rome OS Compartment & AI Affordance IPC."""
from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from caustic.gem_rome_os_view import (
    ROME_EXTENDED_APPS,
    ROME_OS_CONTRACT,
    ROME_OS_CSS,
    build_rome_app_js,
    build_rome_app_url,
    build_rome_workspace_js,
    build_rome_workspace_url,
    is_loopback_rome_url,
    normalize_rome_workspace,
)


def test_rome_css_preserves_theme_neutral_contract_and_zero_em_dashes() -> None:
    assert "background-color" not in ROME_OS_CSS.lower()
    assert "\u2014" not in ROME_OS_CSS
    for forbidden in ("#1e1e1e", "#252525", "#050508", "#2d7a78", "#be185d", "#323232"):
        assert forbidden not in ROME_OS_CSS.lower()


def test_rome_loopback_firewall_and_workspace_urls_and_js() -> None:
    assert is_loopback_rome_url("http://127.0.0.1:8774/?embed=1") is True
    assert is_loopback_rome_url("http://localhost:8780/?embed=1") is True
    assert is_loopback_rome_url("http://[::1]:8770/") is True
    assert is_loopback_rome_url("https://example.com/") is False
    assert is_loopback_rome_url("file:///etc/passwd") is False
    assert is_loopback_rome_url("javascript:alert(1)") is False
    assert is_loopback_rome_url("") is False

    assert normalize_rome_workspace("4-os") == "gemz"
    assert normalize_rome_workspace("baobab") == "sunburst"
    assert normalize_rome_workspace("pixel") == "pixel7"
    assert normalize_rome_workspace("sisters") == "zoeverse"
    assert normalize_rome_workspace("unknown_ws") == "desktop"

    sb_url = build_rome_workspace_url("sunburst", session_id="s-42", base_url="http://127.0.0.1:8774")
    assert sb_url == "http://127.0.0.1:8774/?embed=1&theme=obsidian&app=sunburst&session=s-42"

    # Non-loopback override safely falls back to 127.0.0.1:8774
    safe_url = build_rome_workspace_url("gemz", base_url="https://evil.example")
    assert safe_url.startswith("http://127.0.0.1:8774/")

    js_sb = build_rome_workspace_js("sunburst", session_id='abc";alert(1)//')
    assert "openSunburstApp(" in js_sb
    # JSON-encoded string prevents JS breakout
    assert json.dumps('abc";alert(1)//') in js_sb
    assert "openGemzControl(true)" in build_rome_workspace_js("gemz")
    assert "openFrontierApp(true)" in build_rome_workspace_js("frontier")
    assert "win-pixel7" in build_rome_workspace_js("pixel7")

    # Extended Rome OS v2 deep links (U:\UNIFIED_OS & K:\CERN_PT2)
    assert {"cern", "pt2", "unified", "symbiote", "silicon", "vault"}.issubset(ROME_EXTENDED_APPS)
    assert build_rome_app_url("unified") == "http://127.0.0.1:8774/?embed=1&theme=obsidian&app=unified"
    assert build_rome_app_url("cern", theme="bone") == "http://127.0.0.1:8774/?embed=1&theme=bone&app=cern"
    assert "openUnifiedDesk('silicon', true)" in build_rome_app_js("silicon")
    assert "openUnifiedDesk('symbiote', true)" in build_rome_app_js("symbiote")
    assert "openUnifiedDesk('vault', true)" in build_rome_app_js("vault")
    assert "openCernDesk('pt2', true)" in build_rome_app_js("pt2")


@pytest.mark.skipif(not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")), reason="no display server")
def test_gtk_native_rome_os_compartment_and_ai_ipc_integration(tmp_path: Path) -> None:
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

    sess = CausticSession(session_dir=tmp_path / "sessions" / "rome-int-test")
    win = CausticWindow(sess, embed_terminal=False)
    try:
        # Disable real WebKit2 process spawn in headless test so we test lazy-boot & deck cleanly
        win.gem_rome_os_view._enable_webkit = False
        win.gem_rome_os_view._probe_fn = lambda **_kw: {
            "ok": True,
            "contract": ROME_OS_CONTRACT,
            "rome_online": True,
            "summary": {"os_builds_ready": 4, "os_builds_total": 4, "live_daemons_online": 4, "live_daemons_total": 4},
            "os_builds": [
                {"id": "gem_rome_os", "name": "GEM / Rome OS", "online": True, "port": 8774, "role": "Rome Desktop"},
                {"id": "zoe_frontier_os", "name": "Zoe Frontier OS", "online": True, "port": 8780, "role": "Studio"},
                {"id": "zoe_bare_metal_os", "name": "Zoe Bare-Metal OS", "online": True, "mode": "offline_image_ready"},
                {"id": "gem_os_view", "name": "Zoe Unified Desktop", "online": True, "port": 8770, "role": "Control"},
            ],
            "gem_sessions": [{"session_id": sess.session_id, "events_count": 3}],
        }
        win.show_all()
        pump(until=lambda: win.bp_panel.get_allocated_width() > 20, timeout=2.0)

        # 1. Lazy O(0) boot: zero WebKit WebViews constructed at startup
        assert win.gem_rome_os_view._webview is None
        assert "action:gemz_os" in win.gem_canvas_view._dock_widgets

        # 2. Clicking Rome OS (`action:gemz_os`) opens native bp_stack page "rome_os" (zero external popup)
        win.activate_shell_app("action:gemz_os")
        assert win.bp_stack.get_visible_child_name() == "rome_os"
        assert win.bp_page_title_lbl.get_text() == "Rome OS"
        assert win.bp_page_zone_lbl.get_text() == "Rome OS"

        # 3. Switching Rome OS workspaces via AI-native IPC updates state & scene graph
        win._handle_ipc_command({"action": "OPEN_ROME_WORKSPACE", "payload": {"workspace": "sunburst"}})
        assert win.gem_rome_os_view.snapshot().active_workspace == "sunburst"
        assert win.gem_rome_os_view.snapshot().synced_session_id == sess.session_id

        # 4. Kloster A_tau=1 RESOLVE_INTENT IPC commits cleanly to Rome OS Pixel 7
        intent_out = tmp_path / "intent.json"
        win._handle_ipc_command({
            "action": "RESOLVE_INTENT",
            "payload": {"goal": "open pixel7 in rome os", "auto_commit": True, "out_path": str(intent_out)},
        })
        res = json.loads(intent_out.read_text(encoding="utf-8"))
        assert res["decision_gate"] == "COMMIT"
        assert res["executed"] is True
        assert win.gem_rome_os_view.snapshot().active_workspace == "pixel7"

        # 5. Live atomic spatial_scene_graph.json is published with 9/9 laws + kernel_state + rome_os
        sg_out = tmp_path / "sg.json"
        win._handle_ipc_command({"action": "READ_SCENE_GRAPH", "payload": {"out_path": str(sg_out)}})
        sg = json.loads(sg_out.read_text(encoding="utf-8"))
        assert sg["active_page"] == "rome_os"
        assert sg["rome_os"]["active_workspace"] == "pixel7"
        assert sg["spatial_audit"]["laws_passed_count"] == 9
        assert sg["spatial_audit"]["all_invariants_passed"] is True
        assert sg["kernel_state"]["contract"] == "cpm-mpm-flexos-rtm/v1"

        # 6. OPEN_APP IPC jumps back cleanly to Canvas
        win._handle_ipc_command({"action": "OPEN_APP", "payload": {"app_id": "canvas"}})
        assert win.bp_stack.get_visible_child_name() == "canvas"
    finally:
        win.destroy()
        pump(until=lambda: False, timeout=0.05)
        if old_cfg is None:
            os.environ.pop("CAUSTIC_CONFIG_DIR", None)
        else:
            os.environ["CAUSTIC_CONFIG_DIR"] = old_cfg
