"""Unit and live WebKit2GTK E2E tests for GEM Browser 8-pillar 100% benchmarks and privacy shields."""
from __future__ import annotations

import os
from pathlib import Path
import time

import pytest

from caustic.browser_benchmarks import (
    BENCHMARK_CONTRACT,
    GEM_BENCHMARKS_URI,
    build_gem_benchmarks_html,
    run_browser_benchmark_suite,
)
from caustic.browser_privacy import (
    BrowserPrivacyPolicy,
    PrivacyTier,
    TRACKER_BLOCK_DOMAINS,
    build_privacy_shield_user_script,
    build_webkit_content_blocker_rules,
    strip_tracking_query_params,
)


def _has_gui_display() -> bool:
    return bool(os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"))


def test_strip_tracking_query_params_hardened_and_standard() -> None:
    hardened = BrowserPrivacyPolicy.for_tier(PrivacyTier.HARDENED)
    standard = BrowserPrivacyPolicy.for_tier(PrivacyTier.STANDARD)

    raw = "https://www.youtube.com/watch?v=dGnqHj6w5Z4&t=6158s&utm_source=x&utm_medium=social&fbclid=abc123&gclid=xyz789&si=track"
    res = strip_tracking_query_params(raw, hardened)
    assert res["changed"] is True
    assert "v=dGnqHj6w5Z4" in res["url"]
    assert "t=6158s" in res["url"]
    for bad in ("utm_source", "utm_medium", "fbclid", "gclid", "si="):
        assert bad not in res["url"]
    assert set(res["stripped"]) == {"utm_source", "utm_medium", "fbclid", "gclid", "si"}

    # STANDARD tier leaves URLs untouched
    res_std = strip_tracking_query_params(raw, standard)
    assert res_std["changed"] is False
    assert res_std["url"] == raw

    # Loopback URLs are always preserved untouched
    local_u = "http://127.0.0.1:8770/xray?utm_source=localtest&q=1"
    res_local = strip_tracking_query_params(local_u, hardened)
    assert res_local["changed"] is False
    assert res_local["url"] == local_u


def test_webkit_content_blocker_rules_dfa_compatible() -> None:
    rules = build_webkit_content_blocker_rules()
    assert len(rules) == len(TRACKER_BLOCK_DOMAINS)
    assert len(rules) >= 30
    for rule in rules:
        trig = rule["trigger"]
        act = rule["action"]
        assert act == {"type": "block"}
        assert trig["load-type"] == ["third-party"]
        # WebKit Content Blocker DFA does not support regex disjunctions ('|')
        assert "|" not in trig["url-filter"]
        assert trig["url-filter"].startswith("^https?://")


def test_privacy_shield_user_script_contract_and_hygiene() -> None:
    std = BrowserPrivacyPolicy.for_tier(PrivacyTier.STANDARD)
    assert build_privacy_shield_user_script(std) == ""

    hardened = BrowserPrivacyPolicy.for_tier(PrivacyTier.HARDENED)
    js = build_privacy_shield_user_script(hardened, session_seed=0x1234567)
    assert "\u2014" not in js
    for expected in (
        "globalPrivacyControl",
        "doNotTrack",
        "hardwareConcurrency",
        "deviceMemory",
        "toDataURL",
        "toBlob",
        "getImageData",
        "GEM WebGL Engine",
        "AudioBuffer",
        "sendBeacon",
        "noopener noreferrer",
        "strict-origin-when-cross-origin",
    ):
        assert expected in js


@pytest.mark.skipif(not _has_gui_display(), reason="Requires active X11/Wayland display for live WebKit2GTK")
def test_live_webkit_8_pillar_benchmarks_hit_100_percent() -> None:
    rep = run_browser_benchmark_suite(live_webkit=True)
    assert rep["contract"] == BENCHMARK_CONTRACT
    assert rep["live_webkit_executed"] is True
    assert rep["ok"] is True
    assert rep["passed"] == rep["total"]
    assert rep["total"] == 54
    assert rep["score_pct"] == 100.0
    assert len(rep["pillars"]) == 8
    for pil in rep["pillars"]:
        assert pil["passed"] == pil["total"], f"Pillar failed: {pil['title']} -> {pil['checks']}"
        assert pil["score_pct"] == 100.0
    assert len(rep["report_sha384"]) == 96
    c = rep["constitutional"]
    assert c["advisory_only"] is True
    assert c["clinical_action_authorized"] is False
    assert c["cure_claim"] is False
    assert c["wet_lab_validation_required"] is True
    assert c["sentience_claimed"] is False
    assert c["zoe_clone_claimed"] is False
    assert c["l5_agi_qualified"] is False

    html_doc = build_gem_benchmarks_html(rep)
    assert "\u2014" not in html_doc
    assert "Nuclide Research |||" in html_doc
    assert "100.0%" in html_doc
    assert rep["report_sha384"] in html_doc
    for forbidden_cdn in ("https://cdn.", "unpkg.com", "jsdelivr.net", "fonts.googleapis.com"):
        assert forbidden_cdn not in html_doc


@pytest.mark.skipif(not _has_gui_display(), reason="Requires active X11/Wayland display for live GEM Browser E2E")
def test_gem_browser_live_privacy_shields_and_benchmarks_route(tmp_path: Path) -> None:
    import gi

    gi.require_version("Gtk", "3.0")
    from gi.repository import Gtk

    from caustic.events import CausticSession
    from caustic.gem_browser import open_gem_browser
    from caustic.gem_browser_control import GemBrowserControlClient

    sess = CausticSession(tmp_path / "bench-e2e")
    tok_p = tmp_path / "control.token"
    live_p = tmp_path / "live_browser.json"
    prof_p = tmp_path / "profile"

    win = open_gem_browser(
        sess,
        initial_url=GEM_BENCHMARKS_URI,
        persistent_profile=True,
        profile_dir=prof_p,
        agent_handoff=True,
        enable_control_server=True,
        control_port=0,
        control_token_path=tok_p,
        control_live_path=live_p,
        privacy_tier="hardened",
    )
    try:
        # Pump GTK until both the native C++ tracker filter compiles and gem://benchmarks completes
        deadline = time.monotonic() + 20.0
        while time.monotonic() < deadline:
            while Gtk.events_pending():
                Gtk.main_iteration_do(False)
            sh = win.get_privacy_shield_state()
            rep = win.get_last_benchmark_report()
            if sh.get("filter_compiled") and isinstance(rep, dict) and rep.get("ok"):
                break
            time.sleep(0.02)

        shield_state = win.get_privacy_shield_state()
        assert shield_state["filter_compiled"] is True
        assert shield_state["tier"] == "hardened"

        last_rep = win.get_last_benchmark_report()
        assert isinstance(last_rep, dict)
        assert last_rep["ok"] is True
        assert last_rep["score_pct"] == 100.0
        assert last_rep["passed"] == last_rep["total"]

        # Verify read-only benchmark RPC works via control server even when paused
        cli = GemBrowserControlClient(token_path=tok_p, live_descriptor_path=live_p)
        cli.pause()
        rpc_rep = cli.action("benchmark", {"live_webkit": False})
        assert rpc_rep["contract"] == BENCHMARK_CONTRACT
        assert rpc_rep["live_webkit_executed"] is False
    finally:
        try:
            win.destroy()
        except Exception:
            pass
        while Gtk.events_pending():
            Gtk.main_iteration_do(False)
