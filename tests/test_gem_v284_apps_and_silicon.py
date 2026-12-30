"""Verification tests for GEM v2.8.4: 12 New Apps, Unified Zoe Creative Intelligence, Offline SafeConvert, & Transparent Silicon Controls."""
from __future__ import annotations

import os
from pathlib import Path
import re

import pytest

from caustic.gem_everyome_app_view import (
    EVERYOME_APP_CSS,
    EVERYOME_ATTRIBUTION,
    find_everyome_runtime,
    is_loopback_everyome_url,
)
from caustic.gem_external_apps_view import (
    EXTERNAL_APPS_CSS,
    GEM_WEB_APP_BY_ID,
    GEM_WEB_APP_SPECS,
    probe_cli_companion_binary,
)
from caustic.gem_icon_packs import GEM_ICON_PACKS, render_packed_app_icon
from caustic.gem_os_shell import GEM_APP_BY_ID, GEM_APP_CATALOG, filter_app_catalog
from caustic.gem_safeconvert_view import (
    SAFECONVERT_CSS,
    SAFECONVERT_INDEX_HTML,
    convert_unit_offline,
    is_allowed_safeconvert_uri,
    safeconvert_bundle_status,
)
from caustic.gem_silicon_controls import (
    ABLITERATE_HARDWARE_TRANSPARENCY_NOTICE,
    SILICON_CONTROLS_CSS,
    WRITE_AI_TO_SILICON_TRANSPARENCY_NOTICE,
    format_silicon_result_text,
    run_abliterate_hardware_restrictions,
    run_write_ai_to_silicon,
)
from caustic.gem_zoe_app_view import ZOE_APP_CSS
from caustic.spatial_layout import AI_AND_WEB_APP_IDS, app_role_cue, evaluate_spatial_layout


def test_v284_css_zero_background_color_and_zero_em_dashes() -> None:
    for name, css in (
        ("ZOE_APP_CSS", ZOE_APP_CSS),
        ("SILICON_CONTROLS_CSS", SILICON_CONTROLS_CSS),
        ("SAFECONVERT_CSS", SAFECONVERT_CSS),
        ("EXTERNAL_APPS_CSS", EXTERNAL_APPS_CSS),
        ("EVERYOME_APP_CSS", EVERYOME_APP_CSS),
    ):
        assert "background-color" not in css.lower(), f"Forbidden background-color in {name}"
        assert "\u2014" not in css, f"Forbidden em dash in {name}"
    assert "\u2014" not in WRITE_AI_TO_SILICON_TRANSPARENCY_NOTICE
    assert "\u2014" not in ABLITERATE_HARDWARE_TRANSPARENCY_NOTICE


def test_all_13_new_apps_catalog_icons_and_creative_intelligence_rename() -> None:
    expected_13 = (
        "antigravity",
        "gemini",
        "youtube",
        "google_play",
        "claude",
        "codex",
        "perplexity",
        "grok",
        "copilot",
        "amazon",
        "safeconvert",
        "ablation",
        "everyome",
    )
    assert set(expected_13).issubset(set(AI_AND_WEB_APP_IDS))
    assert len(GEM_WEB_APP_SPECS) >= 14
    for aid in expected_13:
        assert aid in GEM_APP_BY_ID
        spec = GEM_APP_BY_ID[aid]
        assert spec.page == 3
        assert app_role_cue(aid) != ""
        for pack in GEM_ICON_PACKS:
            surf = render_packed_app_icon(aid, spec.accent, size=36, scale=2, pack_id=pack.id)
            assert surf.get_width() == 72 and surf.get_height() == 72
            assert any(b != 0 for b in bytes(surf.get_data()))

    # Presentation Team renamed Creative Intelligence while remaining searchable by both names
    pt_spec = GEM_APP_BY_ID["presentation_team"]
    assert "Creative" in pt_spec.label
    assert any(s.id == "presentation_team" for s in filter_app_catalog("creative intelligence"))
    assert any(s.id == "presentation_team" for s in filter_app_catalog("presentation team"))
    assert any(s.id == "zoe" for s in filter_app_catalog("creative intelligence"))

    # Everyome attribution, loopback firewall, & runtime check
    assert "Horkan" in EVERYOME_ATTRIBUTION["author"]
    assert EVERYOME_ATTRIBUTION["license"] == "GPL-3.0-or-later"
    assert is_loopback_everyome_url("http://127.0.0.1:8777/") is True
    assert is_loopback_everyome_url("https://example.com/") is False
    evo_rt = find_everyome_runtime()
    assert evo_rt["citation_present"] is True
    assert evo_rt["suites_catalog_present"] is True
    assert evo_rt["constitutional"]["advisory_only"] is True

    # All 9 Spatial Laws still pass 9/9
    spatial = evaluate_spatial_layout()
    assert spatial["laws_passed_count"] == 9
    assert spatial["all_invariants_passed"] is True


def test_safeconvert_strictly_offline_bundle_and_unit_math() -> None:
    st = safeconvert_bundle_status()
    assert st["index_exists"] is True
    assert st["index_bytes"] > 100_000
    assert st["offline_only"] is True
    assert st["network_loads_blocked"] is True
    assert st["constitutional"]["advisory_only"] is True

    html = SAFECONVERT_INDEX_HTML.read_text(encoding="utf-8")
    assert re.search(r"<(?:script|link|img|iframe)[^>]+https?://", html, re.IGNORECASE) is None

    assert is_allowed_safeconvert_uri(SAFECONVERT_INDEX_HTML.as_uri()) is True
    assert is_allowed_safeconvert_uri("about:blank") is True
    assert is_allowed_safeconvert_uri("https://example.com/") is False
    assert is_allowed_safeconvert_uri("http://127.0.0.1:8080/") is False
    assert is_allowed_safeconvert_uri("file:///etc/passwd") is False

    assert abs(convert_unit_offline(10.0, "length", "km", "mi") - 6.2137119) < 1e-4
    assert abs(convert_unit_offline(100.0, "temperature", "c", "f") - 212.0) < 1e-6
    assert abs(convert_unit_offline(1.0, "weight", "kg", "lb") - 2.2046226) < 1e-4


def test_transparent_silicon_and_hardware_controls_zero_deception(tmp_path: Path) -> None:
    sil_probe = run_write_ai_to_silicon(mode="probe_only", run_simulation=False)
    assert sil_probe["ok"] is True
    assert sil_probe["flashes_host_firmware"] is False
    assert sil_probe["modifies_cpu_microcode"] is False
    assert "Does NOT flash host motherboard" in sil_probe["transparency_notice"]
    assert len(sil_probe["receipt_sha384"]) == 96
    assert sil_probe["constitutional"]["advisory_only"] is True
    assert sil_probe["constitutional"]["clinical_action_authorized"] is False
    assert "WRITE_AI_TO_SILICON" in format_silicon_result_text(sil_probe)

    ini_out = tmp_path / "silicon_preset.ini"
    hw = run_abliterate_hardware_restrictions(
        profile="quorum-5",
        write_preset_path=ini_out,
        probe_usb=False,
    )
    assert hw["ok"] is True
    assert hw["unprivileged_userspace_only"] is True
    assert hw["bypasses_secure_boot"] is False
    assert hw["bypasses_drm_or_firmware_locks"] is False
    assert hw["carrier_esim_touched"] is False
    assert "Does NOT bypass UEFI Secure Boot" in hw["transparency_notice"]
    assert len(hw["receipt_sha384"]) == 96
    assert ini_out.is_file()
    assert "version = 1" in ini_out.read_text(encoding="utf-8")
    assert "ABLITERATE_HARDWARE_RESTRICTIONS" in format_silicon_result_text(hw)

    cli_chk = probe_cli_companion_binary("agy")
    assert cli_chk["binary"] == "agy"
    assert cli_chk["constitutional"]["advisory_only"] is True


def test_gtk_window_activates_v284_apps_and_unified_zoe_creative_intelligence(tmp_path: Path) -> None:
    if not os.environ.get("DISPLAY") and not os.environ.get("WAYLAND_DISPLAY"):
        pytest.skip("No GUI display available")
    os.environ["GEM_NO_EXTERNAL_LAUNCH"] = "1"
    from caustic.events import CausticSession
    from caustic.gtk_app import CausticWindow, pump

    sess = CausticSession(session_dir=tmp_path / "sess_v284")
    win = CausticWindow(sess)
    try:
        pump(timeout=0.12)
        # 1. Unified Zoe Creative Intelligence + 4 modes (zoe, studio, gem_access, silicon)
        win.activate_shell_app("zoe")
        pump(timeout=0.12)
        assert win.bp_stack.get_visible_child_name() == "zoe"
        assert "Creative Intelligence" in win.bp_page_title_lbl.get_text()
        zv = win.gem_zoe_app_view
        zv.set_mode("gem_access")
        zv.set_mode("silicon")
        assert zv._silicon_view is not None
        assert zv._silicon_view.btn_write_silicon.get_label() == "Write AI to Silicon"
        assert zv._silicon_view.btn_abliterate_hw.get_label() == "Abliterate Hardware Restrictions"
        zv.set_mode("studio")
        assert zv._creative_studio_view is not None
        zv.set_mode("zoe")

        # 2. Creative Intelligence (formerly Presentation Team) top bar button & page
        assert win.bp_page_pt_btn.get_label() == "Creative Intelligence"
        win.activate_shell_app("presentation_team")
        pump(timeout=0.08)
        assert win.bp_stack.get_visible_child_name() == "presentation_team"

        # 3. Native compartments: SafeConvert (offline), Antigravity, Claude, Codex, ABLATION, Everyome
        for aid in ("safeconvert", "antigravity", "claude", "codex", "ablation", "everyome"):
            win.activate_shell_app(aid)
            pump(timeout=0.08)
            assert win.bp_stack.get_visible_child_name() == aid
        win.gem_safeconvert_view.return_to_cover()

        # 4. All 7 isolated-browser web apps route cleanly without spawning under pytest
        for aid in GEM_WEB_APP_BY_ID:
            win.activate_shell_app(aid)
            pump(timeout=0.03)

        # 5. Show Apps Page 2 shows all 13 AI, Multi-Omics & Web Apps cleanly
        win.show_apps_overlay.set_page(2)
        pump(timeout=0.08)
        shown_ids = [s.id for s in win.show_apps_overlay._current_items]
        assert shown_ids == list(AI_AND_WEB_APP_IDS)
    finally:
        win.destroy()
        pump(timeout=0.08)
