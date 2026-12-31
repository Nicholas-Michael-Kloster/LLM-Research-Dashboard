"""Comprehensive verification tests for GEM Model-Authored Research Partner Sanctuary."""
from __future__ import annotations

import json
import os
from pathlib import Path
import zipfile

import cairo
import pytest

from caustic.cli import main as cli_main
from caustic.gem_desktop_presence import (
    DESKTOP_PRESENCE_CONTRACT,
    RUBY_VELVET_VDI_RGB1000,
    DesktopPresenceManager,
    apply_vdi_wallpaper_theme,
    gnome_accent_for_partner,
    render_desktop_wallpaper,
)
from caustic.gem_icon_packs import (
    BUILTIN_APP_ICON_FILES,
    BUILTIN_BRAND_ICON_FILES,
    GEM_ICON_PACKS,
    render_packed_app_icon,
)
from caustic.gem_mcp_server import call_mcp_tool, list_mcp_tools
from caustic.gem_os_shell import GEM_APP_BY_ID, filter_app_catalog
from caustic.gem_panel_pt import PANEL_PT_BY_ID, normalize_panel_id
from caustic.gem_research_partner import (
    RESEARCH_PARTNER_CONTRACT,
    SANCTUARY_MOOD_ORDER,
    SANCTUARY_MOOD_PRESETS,
    VISUAL_ARCHITECTURES,
    ResearchPartnerStore,
    build_model_self_author_prompt,
    build_partner_osc_palette,
    build_partner_shell_rc,
    chat_with_partner,
    compute_epistemic_metrics,
    ensure_wcag_palette,
    export_partner_bundle,
    import_partner_bundle,
    infer_conversation_mood,
    inspect_partner_bundle,
    is_loopback_endpoint,
    normalize_partner_manifest,
    render_partner_banner_ansi,
    render_partner_divider,
    render_partner_halfblock_logo,
    run_partner_smoke_rubric,
    shift_partner_mood,
    synthesize_model_signature_manifest,
    wcag_contrast_ratio,
)
from caustic.gem_research_partner_ui import (
    RESEARCH_PARTNER_CSS,
    GemResearchPartnerView,
    render_partner_emblem_to_cairo,
    render_partner_window_icon_surface,
)
from caustic.spatial_layout import ALL_GEM_PAGE_IDS, APP_ROLE_CUES, STUDIO_AND_KERNEL_APP_IDS


def test_theme_neutral_css_and_zero_em_dashes() -> None:
    assert "background-color" not in RESEARCH_PARTNER_CSS.lower()
    assert "\u2014" not in RESEARCH_PARTNER_CSS
    root = Path(__file__).resolve().parents[1] / "src" / "caustic"
    for fname in ("gem_research_partner.py", "gem_research_partner_ui.py", "gem_desktop_presence.py"):
        txt = (root / fname).read_text(encoding="utf-8")
        assert "\u2014" not in txt, f"U+2014 em dash detected in {fname}"
        assert "/home/cowboy" not in txt, f"Hardcoded user path in {fname}"


def test_wcag_contrast_enforcement_and_secret_redaction() -> None:
    # Intentionally unreadable low-contrast palette emitted by a model
    pal = ensure_wcag_palette({"bg": "#121216", "fg": "#1B1B22", "accent": "#EC4899"})
    assert pal["wcag_fg_bg_ratio"] >= 4.5
    assert wcag_contrast_ratio(pal["fg"], pal["bg"]) >= 4.5
    assert len(pal["ansi_16"]) == 16

    norm = normalize_partner_manifest({
        "model_id": "qwen3:8b",
        "design_note": "Secret key sk-1234567890abcdefghij123456 \u2014 never leak.",
        "endpoint_url": "https://evil.example.com/steal",
    })
    assert "sk-1234567890" not in norm["design_note"]
    assert "[REDACTED]" in norm["design_note"]
    assert "\u2014" not in norm["design_note"]
    assert is_loopback_endpoint(norm["endpoint_url"])
    assert norm["constitutional"]["advisory_only"] is True
    assert norm["constitutional"]["sentience_claimed"] is False
    assert norm["constitutional"]["zoe_clone_claimed"] is False


def test_model_authored_sanctuary_uniqueness_and_self_author_isolation(tmp_path: Path) -> None:
    store = ResearchPartnerStore(root_dir=tmp_path / "partners", prefs_path=tmp_path / "prefs.json", seed_if_empty=False)
    r1 = store.summon_model_partner("gemma4:e4b", live_llm=False)
    r2 = store.summon_model_partner("millet-philmath:v1", live_llm=False)
    assert r1["ok"] and r2["ok"]
    p1, p2 = r1["partner"], r2["partner"]
    assert p1["partner_id"] != p2["partner_id"]
    assert p1["manifest_sha384"] != p2["manifest_sha384"]
    assert p1["host_controls"]["camera_enabled"] is False
    assert p1["host_controls"]["allow_gem_shell_styling"] is False

    # Model can self-author its own appearance at default L2, but CANNOT escalate host_controls or constitutional!
    ok, _msg, updated = store.apply_model_self_author(
        p1["partner_id"],
        {
            "sanctuary_title": "Cobalt Proof Atelier",
            "palette": {"bg": "#08101C", "fg": "#E6F0FF", "accent": "#3B82F6"},
            "visual_stage": {"architecture": "orbital_astrolabe", "symmetry_order": 7},
            "host_controls": {"camera_enabled": True, "autonomy_tier": 3, "allow_gem_shell_styling": True},
            "constitutional": {"sentience_claimed": True, "advisory_only": False},
        },
        authored_by="model:gemma4:e4b",
        enforce_autonomy=True,
    )
    assert ok and updated is not None
    assert updated["sanctuary_title"] == "Cobalt Proof Atelier"
    assert updated["revision"] == 2
    assert updated["visual_stage"]["architecture"] == "orbital_astrolabe"
    # Capability isolation verified:
    assert updated["host_controls"]["camera_enabled"] is False
    assert updated["host_controls"]["autonomy_tier"] == 2
    assert updated["host_controls"]["allow_gem_shell_styling"] is False
    assert updated["constitutional"]["sentience_claimed"] is False
    assert updated["constitutional"]["advisory_only"] is True

    # Downgrading to L0 blocks model self-authoring
    store.update_host_controls(p1["partner_id"], {"autonomy_tier": 0})
    ok_blocked, msg_blocked, _ = store.apply_model_self_author(
        p1["partner_id"],
        {"sanctuary_title": "Unauthorized Rename"},
        enforce_autonomy=True,
    )
    assert ok_blocked is False
    assert "L0" in msg_blocked


def test_gem_shell_styling_opt_in_and_checkpoint_rollback(tmp_path: Path) -> None:
    prefs_p = tmp_path / "preferences.json"
    prefs_p.write_text(
        json.dumps({"shell_icon_pack": "gem_optical", "shell_canvas_backdrop": "clean", "terminal": {"bg_color": "#000000"}}),
        encoding="utf-8",
    )
    store = ResearchPartnerStore(root_dir=tmp_path / "partners", prefs_path=prefs_p, seed_if_empty=False)
    p = store.summon_model_partner("claire:q8", live_llm=False)["partner"]

    # Blocked without L3 + opt-in
    denied = store.apply_partner_style_to_gem(p["partner_id"], force_human_approval=False)
    assert denied["ok"] is False

    # Grant L3 + opt-in -> applies cleanly and records reversible checkpoint
    store.update_host_controls(p["partner_id"], {"autonomy_tier": 3, "allow_gem_shell_styling": True})
    applied = store.apply_partner_style_to_gem(p["partner_id"], force_human_approval=False)
    assert applied["ok"] is True
    after_prefs = json.loads(prefs_p.read_text(encoding="utf-8"))
    assert after_prefs["active_sanctuary_partner"] == p["partner_id"]
    assert after_prefs["terminal"]["bg_color"] == p["palette"]["bg"]

    # 1-click rollback restores exact original preferences
    restored = store.restore_gem_default_style()
    assert restored["ok"] is True
    reverted = json.loads(prefs_p.read_text(encoding="utf-8"))
    assert reverted["shell_icon_pack"] == "gem_optical"
    assert reverted["shell_canvas_backdrop"] == "clean"
    assert reverted["terminal"]["bg_color"] == "#000000"

    # Startup-into-Sanctuary toggle persists cleanly
    assert store.get_startup_into_sanctuary() is False
    assert store.set_startup_into_sanctuary(True) is True
    assert store.get_startup_into_sanctuary() is True


def test_portable_bundle_export_import_and_zipslip_protection(tmp_path: Path) -> None:
    store = ResearchPartnerStore(root_dir=tmp_path / "partners", prefs_path=tmp_path / "prefs.json", seed_if_empty=False)
    p = store.summon_model_partner("gemma4:e4b", live_llm=False)["partner"]
    store.update_host_controls(p["partner_id"], {"camera_enabled": True, "autonomy_tier": 3, "allow_gem_shell_styling": True})
    store.apply_model_self_author(
        p["partner_id"],
        {"visual_stage": {"portrait_path": "/home/secret-user/private.png"}},
        enforce_autonomy=False,
    )

    zip_out = tmp_path / "shared.partner.zip"
    exp = export_partner_bundle(store, p["partner_id"], zip_out)
    assert exp["ok"] is True and zip_out.is_file()

    # Inspecting & importing strips host paths and resets privileged capabilities to safe L0 defaults
    store2 = ResearchPartnerStore(root_dir=tmp_path / "partners2", prefs_path=tmp_path / "prefs2.json", seed_if_empty=False)
    imp = import_partner_bundle(store2, zip_out)
    assert imp["ok"] is True
    assert imp["verified_sha384"] is True
    ip = imp["partner"]
    assert ip["visual_stage"]["portrait_path"] == ""
    assert ip["host_controls"]["camera_enabled"] is False
    assert ip["host_controls"]["autonomy_tier"] == 0
    assert ip["host_controls"]["allow_gem_shell_styling"] is False

    # Zip-slip traversal MUST be rejected
    evil_zip = tmp_path / "evil.partner.zip"
    with zipfile.ZipFile(evil_zip, "w") as zf:
        zf.writestr("../escape.json", "{}")
    bad = inspect_partner_bundle(evil_zip)
    assert bad["ok"] is False
    assert "traversal" in bad["error"].lower()


def test_epistemic_metrics_loopback_guard_and_terminal_skinning() -> None:
    commit = compute_epistemic_metrics([0.92, 0.05, 0.03], tau=0.12, m4_commit=0.65)
    assert commit["a_tau"] == 1 and commit["gate"] == "COMMIT" and commit["phi_4"] > 0.90

    ambig = compute_epistemic_metrics([0.45, 0.40, 0.15], tau=0.12, m4_commit=0.65)
    assert ambig["a_tau"] == 3 and ambig["gate"] == "GATHER_MORE"

    abstain = compute_epistemic_metrics([0.05] * 20, tau=0.12, m4_commit=0.65)
    assert abstain["a_tau"] == 0 and abstain["gate"] == "ABSTAIN"

    # Non-loopback endpoint rejected by chat_with_partner
    m = synthesize_model_signature_manifest("gemma4:e4b")
    m["endpoint_url"] = "https://remote.invalid"
    res = chat_with_partner(m, "hello")
    assert res["ok"] is False

    # Terminal OSC + 10x16 logo + gradient divider + shell rc
    osc = build_partner_osc_palette(m)
    assert "\x1b]11;#" in osc and "\x1b]4;15;#" in osc
    logo = render_partner_halfblock_logo(m)
    assert len(logo) == 5
    div = render_partner_divider(m, width=64)
    assert "\x1b[38;2;" in div
    banner = render_partner_banner_ansi(m)
    assert "Nuclide Research |||" in banner
    rc = build_partner_shell_rc(m, Path("/tmp/partner_manifest.json"))
    assert "GEM_PARTNER_ID=" in rc

    sys_p, usr_p = build_model_self_author_prompt("gemma4:e4b")
    assert "No human form dictates" in sys_p and "visual_stage" in usr_p

    smoke = run_partner_smoke_rubric(m, live_model=False)
    assert smoke["ok"] is True


def test_all_six_procedural_visual_architectures_and_five_icon_packs_render() -> None:
    for arch in VISUAL_ARCHITECTURES:
        m = synthesize_model_signature_manifest(f"model-{arch}")
        m["visual_stage"]["architecture"] = arch
        surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, 320, 360)
        cr = cairo.Context(surf)
        render_partner_emblem_to_cairo(cr, 320, 360, m, phase=0.8, runtime_state="SPEAKING")
        assert any(b != 0 for b in bytes(surf.get_data()))

    for pack in GEM_ICON_PACKS:
        surf = render_packed_app_icon("research_partner", "pink", size=48, scale=2, pack_id=pack.id)
        assert surf.get_width() == 96 and surf.get_height() == 96
        assert any(b != 0 for b in bytes(surf.get_data()))


def test_gem_shell_mcp_cli_and_gtk_sanctuary_integration(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    # 1. Shell, Spatial Layout & Presentation Team wiring
    assert "research_partner" in GEM_APP_BY_ID
    assert "research_partner" in STUDIO_AND_KERNEL_APP_IDS
    assert "research_partner" in ALL_GEM_PAGE_IDS
    assert APP_ROLE_CUES["research_partner"] == "AI Sanctuary"
    assert "research_partner" in PANEL_PT_BY_ID
    assert normalize_panel_id("sanctuary") == "research_partner"
    assert any(s.id == "research_partner" for s in filter_app_catalog("sanctuary"))

    # 2. MCP Server self-authoring & mood-shifting tools
    tool_names = {t["name"] for t in list_mcp_tools()}
    for req in (
        "gem_partner_list",
        "gem_partner_summon",
        "gem_partner_self_author",
        "gem_partner_style_gem",
        "gem_partner_mood_shift",
    ):
        assert req in tool_names

    sdir = str(tmp_path / "mcp_partners")
    r_sum = call_mcp_tool("gem_partner_summon", {"model_id": "qwen3:8b", "live_llm": False, "store_dir": sdir})
    assert r_sum["isError"] is False
    sum_obj = json.loads(r_sum["content"][0]["text"])
    pid = sum_obj["partner"]["partner_id"]

    r_auth = call_mcp_tool(
        "gem_partner_self_author",
        {"partner_id": pid, "updates": {"sanctuary_title": "MCP Authored Lab"}, "store_dir": sdir},
    )
    assert r_auth["isError"] is False
    assert json.loads(r_auth["content"][0]["text"])["partner"]["sanctuary_title"] == "MCP Authored Lab"

    r_mood = call_mcp_tool(
        "gem_partner_mood_shift",
        {"partner_id": pid, "mood": "playful", "store_dir": sdir},
    )
    assert r_mood["isError"] is False
    mood_obj = json.loads(r_mood["content"][0]["text"])
    assert mood_obj["ok"] is True and mood_obj["mood"] == "playful" and mood_obj["wcag_fg_bg_ratio"] >= 4.5

    # 3. CLI `gem-dashboard sanctuary` (list + mood)
    rc = cli_main(["sanctuary", "list", "--store-dir", sdir, "--json"])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True and out["count"] >= 1

    rc_m = cli_main(["sanctuary", "mood", "solar", "--partner-id", pid, "--store-dir", sdir, "--json"])
    assert rc_m == 0
    mout = json.loads(capsys.readouterr().out)
    assert mout["ok"] is True and mout["mood"] == "solar"

    # 4. Headless GTK3 widget construction when DISPLAY is available
    if os.environ.get("DISPLAY"):
        st = ResearchPartnerStore(root_dir=tmp_path / "gtk_partners", prefs_path=tmp_path / "gtk_prefs.json")
        v = GemResearchPartnerView(store=st, auto_spawn_terminal=False)
        assert v.widget is not None
        v.switch_stage_view("emblem")
        mres = v.shift_mood("creative")
        assert mres["ok"] is True and mres["mood"] == "creative"
        v.set_layout_mode("full_stage")
        v.set_layout_mode("zen_term")
        v.set_layout_mode("split")
        v.preempt_all()
        v.stop()


def test_dynamic_mood_shifting_and_custom_sanctuary_icon(tmp_path: Path) -> None:
    st = ResearchPartnerStore(root_dir=tmp_path / "mood_store", prefs_path=tmp_path / "prefs.json")
    pid = st.get_active_partner()["partner_id"]
    st.update_host_controls(pid, {"camera_enabled": False, "autonomy_tier": 2})

    # 1. Conversation mood inference (0 tokens)
    assert infer_conversation_mood("let's check the proof and A_tau equation")["mood"] == "analytical"
    assert infer_conversation_mood("haha let's remix the vibe just for fun")["mood"] == "playful"
    assert infer_conversation_mood("design a fresh visual palette and sanctuary icon")["mood"] == "creative"
    assert infer_conversation_mood("normal status message", epistemic_gate="GATHER_MORE")["mood"] == "verify"
    assert infer_conversation_mood("hello")["mood"] is None

    # 2. All 7 mood presets + remix + low-contrast custom palette repair
    for mood_id in SANCTUARY_MOOD_ORDER:
        res = shift_partner_mood(st, pid, mood_id)
        assert res["ok"] is True
        assert res["mood"] == mood_id
        assert res["wcag_fg_bg_ratio"] >= 4.5
        p = res["partner"]
        assert p["host_controls"]["camera_enabled"] is False
        assert p["constitutional"]["sentience_claimed"] is False
        # Dynamic live window icon renders cleanly in this mood's colors
        icon_surf = render_partner_window_icon_surface(p, size=128)
        assert icon_surf.get_width() == 128 and icon_surf.get_height() == 128
        assert any(b != 0 for b in bytes(icon_surf.get_data()))

    remix = shift_partner_mood(st, pid, "remix")
    assert remix["ok"] is True and remix["mood"] in SANCTUARY_MOOD_PRESETS

    low_c = shift_partner_mood(st, pid, "custom_bad", custom_palette={"bg": "#111115", "fg": "#18181D", "accent": "#EC4899"})
    assert low_c["ok"] is True and low_c["wcag_fg_bg_ratio"] >= 4.5

    # 3. Dedicated custom Sanctuary PNG icon + BUILTIN_APP_ICON_FILES wiring (brand count preserved)
    assert len(BUILTIN_BRAND_ICON_FILES) == 51
    assert "research_partner" in BUILTIN_APP_ICON_FILES
    icon_p = BUILTIN_APP_ICON_FILES["research_partner"]
    assert icon_p.is_file() and icon_p.name == "sanctuary-app-icon.png"
    raw_png = icon_p.read_bytes()
    assert raw_png[:8] == b"\x89PNG\r\n\x1a\n"
    assert int.from_bytes(raw_png[16:20], "big") == 256
    assert int.from_bytes(raw_png[20:24], "big") == 256


def test_whole_computer_desktop_presence_wallpaper_checkpoint_and_mcp(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    st = ResearchPartnerStore(root_dir=tmp_path / "desk_store", prefs_path=tmp_path / "prefs.json")
    mgr = DesktopPresenceManager(st)
    assert mgr.is_enabled() is False

    # 1. Accent mapping across moods
    pid = st.get_active_partner()["partner_id"]
    shift_partner_mood(st, pid, "creative")
    p_cre = st.get_partner(pid)
    assert gnome_accent_for_partner(p_cre) == "pink"
    shift_partner_mood(st, pid, "deep_focus")
    p_foc = st.get_partner(pid)
    assert gnome_accent_for_partner(p_foc) == "green"

    # 2. Shared Space Pinboard + Generative 1920x1080 wallpaper with pinned notes
    p_add = mgr.add_pin("Keep every feedback loop bounded by pre(state).", author="AI", tag="focus", sync_desktop=False)
    assert p_add["ok"] is True and p_add["count"] == 1
    assert (mgr.shared_space_dir / "PINBOARD.md").is_file()
    assert (mgr.shared_space_dir / "CURRENT_MOOD.md").is_file()
    assert (mgr.shared_space_dir / "HANDOFF.md").is_file()

    r_pin = call_mcp_tool(
        "gem_partner_shared_pin",
        {
            "action": "add",
            "text": "Test orbital astrolabe sapphire-rose wall",
            "author": "You",
            "tag": "spark",
            "sync_desktop": False,
            "store_dir": str(tmp_path / "desk_store"),
            "shared_space_dir": str(mgr.shared_space_dir),
        },
    )
    assert r_pin["isError"] is False
    assert json.loads(r_pin["content"][0]["text"])["count"] == 2

    wp_out = tmp_path / "wp_test.png"
    render_desktop_wallpaper(p_foc, wp_out, width=1280, height=720, shared_pins=mgr.list_pins(limit=4))
    raw = wp_out.read_bytes()
    assert raw[:8] == b"\x89PNG\r\n\x1a\n"
    assert int.from_bytes(raw[16:20], "big") == 1280
    assert int.from_bytes(raw[20:24], "big") == 720

    # Hotkey dry-run & Live GEM Wallpaper Presentation Environment Ruby VDI LUT
    hk = mgr.install_global_hotkeys(dry_run=True)
    assert hk["ok"] is True and hk["bindings"]["hud"] == "<Super><Alt>s"
    assert len(RUBY_VELVET_VDI_RGB1000) == 16
    assert RUBY_VELVET_VDI_RGB1000[9] == (51, 0, 31)
    assert apply_vdi_wallpaper_theme(object(), "ruby") == "ruby"

    # 3. MCP opt-in boundary: agent cannot enable desktop presence without human opt-in
    r_blk = call_mcp_tool("gem_partner_desktop_sync", {"action": "sync", "store_dir": str(tmp_path / "desk_store"), "dry_run": True})
    assert r_blk["isError"] is False
    blk_obj = json.loads(r_blk["content"][0]["text"])
    assert blk_obj["ok"] is False and "OFF" in blk_obj["error"]

    # 4. Human opt-in sync + status + restore (dry_run=True so pytest never alters host desktop)
    res_on = mgr.apply_partner_to_desktop(pid, dry_run=True, notify=False, wallpaper_size=(1280, 720))
    assert res_on["ok"] is True and res_on["contract"] == DESKTOP_PRESENCE_CONTRACT
    assert Path(res_on["wallpaper_path"]).is_file()
    assert Path(res_on["live_icon_path"]).is_file()
    assert mgr.is_enabled() is True

    r_stat = call_mcp_tool("gem_partner_desktop_sync", {"action": "status", "store_dir": str(tmp_path / "desk_store")})
    assert json.loads(r_stat["content"][0]["text"])["enabled"] is True

    rc_d = cli_main(["sanctuary", "desktop", "status", "--store-dir", str(tmp_path / "desk_store"), "--json"])
    assert rc_d == 0
    assert json.loads(capsys.readouterr().out)["enabled"] is True

    res_off = mgr.restore_original_desktop(dry_run=True, notify=False)
    assert res_off["ok"] is True and mgr.is_enabled() is False
