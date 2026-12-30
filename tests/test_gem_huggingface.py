"""End-to-end & security verification tests for GEM Native Hugging Face Studio & Profile Linking."""
from __future__ import annotations

import json
import os
from pathlib import Path
import stat
import subprocess
import sys

import pytest

from caustic.gem_app_store_view import FEATURED_APP_IDS, classify_store_category
from caustic.gem_huggingface_app import (
    HUGGINGFACE_APP_CSS,
    HfTokenVault,
    build_hf_profile_url,
    get_hf_link_status,
    link_profile_by_handle,
    link_profile_from_local_cli,
    link_profile_with_token,
    normalize_hf_handle,
    parse_hf_repo_items,
    parse_whoami_payload,
    redact_hf_token,
    resolve_active_hf_token,
    scan_local_hf_cache,
    unlink_profile_huggingface,
    validate_hf_token_format,
)
from caustic.gem_icon_packs import GEM_ICON_PACKS, render_packed_app_icon
from caustic.gem_os_shell import GEM_APP_BY_ID, filter_app_catalog
from caustic.gem_panel_pt import PANEL_PT_BY_ID, normalize_panel_id
from caustic.gem_profiles_app import PROFILES_CSS, GemProfileManager
from caustic.spatial_layout import (
    AI_AND_WEB_APP_IDS,
    ALL_GEM_PAGE_IDS,
    app_role_cue,
    evaluate_spatial_layout,
)


def _mock_whoami_ok(token: str) -> dict[str, object]:
    return {
        "ok": True,
        "username": "Frontal-Lobe",
        "fullname": "Nuclide Research Lab",
        "orgs": ["Nuclide-Research"],
        "token_role": "write",
        "profile_url": "https://huggingface.co/Frontal-Lobe",
        "error": "",
    }


def _mock_whoami_member(token: str) -> dict[str, object]:
    return {
        "ok": True,
        "username": "alex-ml",
        "fullname": "Alex ML",
        "orgs": ["Open-Eval-Org"],
        "token_role": "read",
        "profile_url": "https://huggingface.co/alex-ml",
        "error": "",
    }


def test_huggingface_css_hygiene_and_zero_em_dashes() -> None:
    assert "background-color" not in HUGGINGFACE_APP_CSS.lower()
    assert "\u2014" not in HUGGINGFACE_APP_CSS
    assert "\u2014" not in PROFILES_CSS
    src_dir = Path(__file__).resolve().parent.parent / "src" / "caustic"
    for fname in ("gem_huggingface_app.py", "gem_profiles_app.py", "gem_os_settings_panels.py"):
        assert "\u2014" not in (src_dir / fname).read_text(encoding="utf-8"), f"Em dash found in {fname}"


def test_handle_normalization_token_validation_and_redaction() -> None:
    assert normalize_hf_handle("Frontal-Lobe") == "Frontal-Lobe"
    assert normalize_hf_handle("@Frontal-Lobe") == "Frontal-Lobe"
    assert normalize_hf_handle("https://huggingface.co/Frontal-Lobe") == "Frontal-Lobe"
    assert normalize_hf_handle("https://huggingface.co/Frontal-Lobe/bicameral-os-qwen25-05b-lora") == "Frontal-Lobe"
    assert build_hf_profile_url("Frontal-Lobe") == "https://huggingface.co/Frontal-Lobe"

    # Reject non-HF domains, reserved routes, empty, and traversal attempts
    for bad in ("", "models", "settings", "https://evil.example.com/Frontal-Lobe", "../etc/passwd", "bad user"):
        assert normalize_hf_handle(bad) == "", f"Should reject handle: {bad!r}"

    assert validate_hf_token_format("hf_AbCdEfGhIjKlMnOpQrStUvWxYz1234")[0] is True
    assert validate_hf_token_format("")[0] is False
    assert validate_hf_token_format("short")[0] is False
    assert validate_hf_token_format("hf_has space inside")[0] is False
    assert validate_hf_token_format("hf_" + "x" * 600)[0] is False

    masked = redact_hf_token("hf_SuperSecretTokenValue9876")
    assert masked == "hf_...9876"
    assert "SuperSecret" not in masked


def test_per_profile_linking_vault_0600_rbac_and_lock_enforcement(tmp_path: Path) -> None:
    prof_store = tmp_path / "team_profiles.json"
    tok_store = tmp_path / "hf_tokens.json"
    cli_tok = tmp_path / "hf_cli_token"

    mgr = GemProfileManager(store_path=prof_store)
    assert mgr.create_profile("Alex Member", role="member", password="pw-alex")[0] is True

    # 1. Link Admin via access token + optional CLI sync
    secret_admin = "hf_AdminSecretTokenValue1111"
    res = link_profile_with_token(
        mgr,
        secret_admin,
        sync_cli_cache=True,
        whoami_fn=_mock_whoami_ok,
        token_store_path=tok_store,
        cli_token_path=cli_tok,
    )
    assert res["ok"] is True
    assert res["hf_profile"]["username"] == "Frontal-Lobe"
    assert res["hf_profile"]["orgs"] == ["Nuclide-Research"]
    assert res["hf_profile"]["verified"] is True
    assert secret_admin not in json.dumps(res)

    # Raw token MUST NOT exist in team_profiles.json, and MUST live in 0600 vault & CLI file
    assert secret_admin not in prof_store.read_text(encoding="utf-8")
    assert stat.S_IMODE(tok_store.stat().st_mode) == 0o600
    assert stat.S_IMODE(cli_tok.stat().st_mode) == 0o600
    assert cli_tok.read_text(encoding="utf-8").strip() == secret_admin

    tok_resolved, src = resolve_active_hf_token(
        manager=mgr,
        token_store_path=tok_store,
        cli_token_path=cli_tok,
        allow_global_fallback=False,
    )
    assert tok_resolved == secret_admin and src == "profile_vault"

    # 2. Switch to Member profile -> completely isolated (does NOT inherit Admin's vault token)
    assert mgr.switch_profile("alex_member", "pw-alex")[0] is True
    tok_mem, _ = resolve_active_hf_token(
        manager=mgr,
        token_store_path=tok_store,
        cli_token_path=cli_tok,
        allow_global_fallback=False,
    )
    assert tok_mem == ""

    # Member cannot unlink or overwrite Admin's HF link
    assert unlink_profile_huggingface(mgr, profile_id="admin", token_store_path=tok_store)["ok"] is False
    assert link_profile_with_token(mgr, "hf_RogueToken123456789", profile_id="admin", whoami_fn=_mock_whoami_member, token_store_path=tok_store)["ok"] is False

    # Member links own public handle (zero token required)
    pub_res = link_profile_by_handle(mgr, "https://huggingface.co/alex-ml")
    assert pub_res["ok"] is True
    assert pub_res["hf_profile"]["username"] == "alex-ml"
    assert pub_res["hf_profile"]["verified"] is False
    assert pub_res["hf_profile"]["auth_source"] == "public_handle"

    # Member imports local CLI token cleanly
    member_cli = tmp_path / "member_cli_token"
    member_secret = "hf_MemberCliSecretToken2222"
    member_cli.write_text(member_secret, encoding="utf-8")
    imp_res = link_profile_from_local_cli(
        mgr,
        whoami_fn=_mock_whoami_member,
        token_store_path=tok_store,
        cli_token_path=member_cli,
    )
    assert imp_res["ok"] is True
    assert imp_res["hf_profile"]["username"] == "alex-ml"
    assert imp_res["hf_profile"]["verified"] is True
    assert HfTokenVault(store_path=tok_store).get_token("alex_member") == member_secret

    # 3. Locked workspace denies all link/unlink mutations
    mgr.lock_workspace()
    assert link_profile_by_handle(mgr, "other-user")["ok"] is False
    assert unlink_profile_huggingface(mgr, token_store_path=tok_store)["ok"] is False

    # Unlock Member and unlink cleanly -> removes metadata + vault token
    assert mgr.switch_profile("alex_member", "pw-alex")[0] is True
    un_res = unlink_profile_huggingface(mgr, token_store_path=tok_store)
    assert un_res["ok"] is True
    assert un_res["token_removed"] is True
    assert HfTokenVault(store_path=tok_store).has_token("alex_member") is False
    assert get_hf_link_status(manager=mgr, token_store_path=tok_store, cli_token_path=tmp_path / "missing")["linked"] is False

    # Admin's linked profile & token remain untouched
    assert mgr.switch_profile("admin")[0] is True
    admin_st = get_hf_link_status(manager=mgr, token_store_path=tok_store, cli_token_path=cli_tok)
    assert admin_st["linked"] is True
    assert admin_st["hf_profile"]["username"] == "Frontal-Lobe"
    assert admin_st["has_vault_token"] is True
    assert secret_admin not in json.dumps(admin_st)


def test_whoami_repos_parsers_and_local_cache_scan(tmp_path: Path) -> None:
    who = parse_whoami_payload({
        "name": "Frontal-Lobe",
        "fullname": "Nicholas Michael Kloster",
        "orgs": [{"name": "Nuclide-Research"}],
        "auth": {"type": "access_token", "accessToken": {"role": "write", "displayName": "gem-workstation"}},
    })
    assert who["ok"] is True
    assert who["username"] == "Frontal-Lobe"
    assert who["orgs"] == ["Nuclide-Research"]
    assert who["token_role"] == "write"

    rows = parse_hf_repo_items(
        [
            {
                "id": "Frontal-Lobe/bicameral-os-qwen25-05b-lora",
                "downloads": 1420,
                "likes": 19,
                "private": False,
                "gated": False,
                "tags": ["gguf", "license:apache-2.0"],
                "pipeline_tag": "text-generation",
                "lastModified": "2026-12-28T10:00:00Z",
            }
        ],
        kind="models",
        avail_ram_gb=32.0,
    )
    assert len(rows) == 1
    assert rows[0]["gguf"] is True
    assert rows[0]["license"] == "apache-2.0"
    assert rows[0]["url"] == "https://huggingface.co/Frontal-Lobe/bicameral-os-qwen25-05b-lora"

    # Local cache scanner
    mdir = tmp_path / "models" / "Frontal-Lobe__demo"
    mdir.mkdir(parents=True)
    (mdir / "demo-q4.gguf").write_bytes(b"GGUF" + b"\x00" * 1024)
    (mdir / "manifest.json").write_text(json.dumps({"repo": "Frontal-Lobe/demo", "sha256": "a" * 64}), encoding="utf-8")
    hdir = tmp_path / "hub"
    (hdir / "models--Qwen--Qwen3-4B").mkdir(parents=True)
    inv = scan_local_hf_cache(models_dir=tmp_path / "models", hf_cache_dir=hdir)
    assert inv["gem_models_count"] == 1
    assert inv["hub_repos_count"] == 1
    assert inv["hub_repos"][0]["repo"] == "Qwen/Qwen3-4B"


def test_huggingface_catalog_icons_spatial_pt_and_cli(tmp_path: Path) -> None:
    assert "huggingface" in GEM_APP_BY_ID
    spec = GEM_APP_BY_ID["huggingface"]
    assert spec.page == 3
    assert "huggingface" in AI_AND_WEB_APP_IDS
    assert "huggingface" in ALL_GEM_PAGE_IDS
    assert "huggingface" in FEATURED_APP_IDS
    assert classify_store_category("huggingface") == "AI & Web"
    assert app_role_cue("huggingface") == "Hub & Profile"
    assert any(s.id == "huggingface" for s in filter_app_catalog("hugging face"))
    assert "huggingface" in PANEL_PT_BY_ID
    assert normalize_panel_id("huggingface") == "huggingface"

    # All icon packs render non-empty surfaces
    for pack in GEM_ICON_PACKS:
        surf = render_packed_app_icon("huggingface", spec.accent, size=36, scale=2, pack_id=pack.id)
        assert surf.get_width() == 72 and surf.get_height() == 72
        assert any(b != 0 for b in bytes(surf.get_data()))

    # All 9 Spatial Laws pass
    spatial = evaluate_spatial_layout()
    assert spatial["laws_passed_count"] == 9
    assert spatial["all_invariants_passed"] is True

    # CLI end-to-end: link handle -> status -> unlink (isolated tmp stores)
    pstore = tmp_path / "cli_profiles.json"
    tstore = tmp_path / "cli_tokens.json"
    env = dict(os.environ)
    env["PYTHONPATH"] = str(Path(__file__).resolve().parent.parent / "src")
    for argv, expect_linked in (
        (["link", "--handle", "Frontal-Lobe", "--profiles-store", str(pstore), "--token-store", str(tstore), "--json"], True),
        (["status", "--profiles-store", str(pstore), "--token-store", str(tstore), "--json"], True),
        (["unlink", "--profiles-store", str(pstore), "--token-store", str(tstore), "--json"], False),
    ):
        proc = subprocess.run(
            [sys.executable, "-m", "caustic.cli", "hf", *argv],
            capture_output=True,
            text=True,
            env=env,
            check=False,
        )
        assert proc.returncode == 0, proc.stderr
        data = json.loads(proc.stdout)
        assert data["ok"] is True
        if argv[0] == "status":
            assert data["linked"] is expect_linked
            assert data["hf_profile"]["username"] == "Frontal-Lobe"


def test_gtk_window_huggingface_app_and_profile_linking_sync(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    if not os.environ.get("DISPLAY") and not os.environ.get("WAYLAND_DISPLAY"):
        pytest.skip("No GUI display available")

    monkeypatch.setenv("GEM_NO_EXTERNAL_LAUNCH", "1")
    from caustic.events import CausticSession
    from caustic.gtk_app import CausticWindow, pump

    sess = CausticSession(session_dir=tmp_path / "sess_hf")
    win = CausticWindow(sess)
    try:
        # Isolate profile & token stores inside tmp_path so user's real stores stay untouched
        mgr = GemProfileManager(store_path=tmp_path / "team_profiles.json")
        win._shared_profile_manager = mgr

        win.activate_shell_app("huggingface")
        pump(timeout=0.10)
        assert win.bp_stack.get_visible_child_name() == "huggingface"
        assert win.bp_page_title_lbl.get_text() == "Hugging Face"

        hfv = win.gem_huggingface_view
        hfv.token_store_path = tmp_path / "hf_tokens.json"
        hfv.cli_token_path = tmp_path / "missing_cli_token"
        hfv._whoami_fn = _mock_whoami_ok
        hfv.refresh()

        # 1. Link public handle via UI
        hfv.handle_entry.set_text("https://huggingface.co/Frontal-Lobe")
        res_h = hfv.link_with_entered_handle()
        assert res_h["ok"] is True
        assert "PUBLIC" in hfv.link_badge.get_text()
        assert "Frontal-Lobe" in hfv.link_badge.get_text()

        # 2. Upgrade to verified token link via UI
        hfv.token_entry.set_text("hf_TestVerifiedToken99998888")
        res_t = hfv.link_with_entered_token(synchronous=True)
        assert res_t is not None and res_t["ok"] is True
        assert hfv.token_entry.get_text() == ""  # Cleared immediately after link
        assert "LINKED" in hfv.link_badge.get_text()

        # 3. Switch across all 4 tabs cleanly
        for tab in ("my_repos", "explore", "cache", "profile"):
            hfv.set_tab(tab)
            assert hfv.stack.get_visible_child_name() == tab

        # 4. Team Profiles app displays synced linked Hugging Face account
        win.activate_shell_app("profiles")
        pump(timeout=0.08)
        assert win.bp_stack.get_visible_child_name() == "profiles"
        pv = win.gem_profiles_view
        assert pv.manager is mgr
        assert pv.hf_handle_entry.get_text() == "Frontal-Lobe"

        # 5. Settings -> Online Accounts syncs live linked Hugging Face state
        win.activate_shell_app("settings")
        pump(timeout=0.08)
        win.gem_settings_view.select_category("online_accounts")
        assert win.gem_settings_view.stack.get_visible_child_name() == "online_accounts"

        # 6. Unlink via Hugging Face UI -> clears metadata and vault
        win.activate_shell_app("huggingface")
        pump(timeout=0.06)
        un = hfv.unlink_current_profile()
        assert un["ok"] is True
        assert hfv.link_badge.get_text() == "NOT LINKED"

        # 7. Offloading huggingface releases live panel memory cleanly
        off_store = tmp_path / "offloaded.json"
        assert win.offload_shell_app("huggingface", store_path=off_store) is True
        assert win._is_panel_loaded("huggingface") is False
        assert win.restore_shell_app("huggingface", store_path=off_store) is True
    finally:
        win.destroy()
        pump(timeout=0.05)
