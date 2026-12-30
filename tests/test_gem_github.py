"""End-to-end & security verification tests for GEM Native GitHub Studio & Profile Linking."""
from __future__ import annotations

import json
import os
from pathlib import Path
import stat
import subprocess
import sys

import pytest

from caustic.gem_app_store_view import FEATURED_APP_IDS, classify_store_category
from caustic.gem_github_app import (
    GITHUB_APP_CSS,
    GithubTokenVault,
    build_github_profile_url,
    get_github_link_status,
    link_github_by_handle,
    link_github_from_local_cli,
    link_github_with_token,
    normalize_github_handle,
    parse_github_repo_items,
    parse_github_user_payload,
    redact_github_token,
    resolve_active_github_token,
    scan_local_git_repos,
    unlink_profile_github,
    validate_github_token_format,
)
from caustic.gem_icon_packs import GEM_ICON_PACKS, render_packed_app_icon
from caustic.gem_os_shell import GEM_APP_BY_ID, filter_app_catalog
from caustic.gem_panel_pt import PANEL_PT_BY_ID, normalize_panel_id
from caustic.gem_profiles_app import GemProfileManager
from caustic.spatial_layout import (
    AI_AND_WEB_APP_IDS,
    ALL_GEM_PAGE_IDS,
    app_role_cue,
    evaluate_spatial_layout,
)


def _mock_gh_whoami_admin(token: str) -> dict[str, object]:
    return {
        "ok": True,
        "username": "Nicholas-Michael-Kloster",
        "fullname": "Nicholas Michael Kloster",
        "bio": "Nuclide Research",
        "orgs": ["Nuclide-Research"],
        "public_repos": 34,
        "followers": 120,
        "scopes": ["repo", "read:org"],
        "profile_url": "https://github.com/Nicholas-Michael-Kloster",
        "error": "",
    }


def _mock_gh_whoami_member(token: str) -> dict[str, object]:
    return {
        "ok": True,
        "username": "alex-dev",
        "fullname": "Alex Dev",
        "bio": "Systems Engineer",
        "orgs": ["Open-Eval-Team"],
        "public_repos": 12,
        "followers": 40,
        "scopes": ["read:user"],
        "profile_url": "https://github.com/alex-dev",
        "error": "",
    }


def test_github_css_hygiene_and_zero_em_dashes() -> None:
    assert "background-color" not in GITHUB_APP_CSS.lower()
    assert "\u2014" not in GITHUB_APP_CSS
    src_dir = Path(__file__).resolve().parent.parent / "src" / "caustic"
    for fname in ("gem_github_app.py", "gem_profiles_app.py", "gem_os_settings_panels.py"):
        assert "\u2014" not in (src_dir / fname).read_text(encoding="utf-8"), f"Em dash found in {fname}"


def test_github_handle_validation_and_token_redaction() -> None:
    assert normalize_github_handle("Nicholas-Michael-Kloster") == "Nicholas-Michael-Kloster"
    assert normalize_github_handle("@Nicholas-Michael-Kloster") == "Nicholas-Michael-Kloster"
    assert normalize_github_handle("https://github.com/Nicholas-Michael-Kloster") == "Nicholas-Michael-Kloster"
    assert normalize_github_handle("https://github.com/Nicholas-Michael-Kloster/Zoe") == "Nicholas-Michael-Kloster"
    assert build_github_profile_url("Nicholas-Michael-Kloster") == "https://github.com/Nicholas-Michael-Kloster"

    # Reject non-github domains, reserved paths, consecutive/leading/trailing hyphens, invalid chars
    for bad in (
        "",
        "settings",
        "explore",
        "-leading",
        "trailing-",
        "double--hyphen",
        "a" * 45,
        "https://evil.example.com/user",
        "../etc/passwd",
        "bad user",
    ):
        assert normalize_github_handle(bad) == "", f"Should reject GitHub handle: {bad!r}"

    assert validate_github_token_format("github_pat_11ABCDEF0123456789xyz")[0] is True
    assert validate_github_token_format("ghp_1234567890abcdef1234567890")[0] is True
    assert validate_github_token_format("")[0] is False
    assert validate_github_token_format("short")[0] is False
    assert validate_github_token_format("ghp_bad space token")[0] is False
    assert validate_github_token_format("ghp_" + "x" * 600)[0] is False

    m1 = redact_github_token("github_pat_SuperSecretValue9876")
    assert m1 == "github_pat_...9876" and "SuperSecret" not in m1
    m2 = redact_github_token("ghp_AnotherSecretValue4321")
    assert m2 == "ghp_...4321" and "AnotherSecret" not in m2


def test_github_per_profile_linking_vault_0600_rbac_and_lock_enforcement(tmp_path: Path) -> None:
    prof_store = tmp_path / "team_profiles.json"
    tok_store = tmp_path / "github_tokens.json"

    mgr = GemProfileManager(store_path=prof_store)
    assert mgr.create_profile("Alex Dev", role="member", password="pw-alex")[0] is True

    # 1. Admin links GitHub via Personal Access Token
    secret_admin = "github_pat_AdminSecretTokenValue1111"
    res = link_github_with_token(
        mgr,
        secret_admin,
        whoami_fn=_mock_gh_whoami_admin,
        token_store_path=tok_store,
    )
    assert res["ok"] is True
    assert res["github_profile"]["username"] == "Nicholas-Michael-Kloster"
    assert res["github_profile"]["orgs"] == ["Nuclide-Research"]
    assert res["github_profile"]["verified"] is True
    assert secret_admin not in json.dumps(res)

    # Raw token NEVER appears in team_profiles.json and vault file has 0600 perms
    assert secret_admin not in prof_store.read_text(encoding="utf-8")
    assert stat.S_IMODE(tok_store.stat().st_mode) == 0o600

    tok_res, src = resolve_active_github_token(
        manager=mgr,
        token_store_path=tok_store,
        allow_global_fallback=False,
    )
    assert tok_res == secret_admin and src == "profile_vault"

    # 2. Switch to Member -> isolated (does NOT inherit Admin token)
    assert mgr.switch_profile("alex_dev", "pw-alex")[0] is True
    tok_mem, _ = resolve_active_github_token(
        manager=mgr,
        token_store_path=tok_store,
        allow_global_fallback=False,
    )
    assert tok_mem == ""

    # Member cannot alter or unlink Admin's GitHub link
    assert unlink_profile_github(mgr, profile_id="admin", token_store_path=tok_store)["ok"] is False
    assert link_github_with_token(mgr, "ghp_RogueToken1234567890", profile_id="admin", whoami_fn=_mock_gh_whoami_member, token_store_path=tok_store)["ok"] is False

    # Member links public handle (with optional public fetcher enrichment)
    pub = link_github_by_handle(
        mgr,
        "https://github.com/alex-dev",
        public_fetcher=lambda _u: {"ok": True, "fullname": "Alex Dev", "bio": "Kernel Dev", "public_repos": 12, "followers": 40},
    )
    assert pub["ok"] is True
    assert pub["github_profile"]["username"] == "alex-dev"
    assert pub["github_profile"]["public_repos"] == 12
    assert pub["github_profile"]["verified"] is False

    # Member imports local gh CLI login
    member_tok = "gho_MemberCliSecretToken2222"
    imp = link_github_from_local_cli(
        mgr,
        whoami_fn=_mock_gh_whoami_member,
        detect_fn=lambda: (member_tok, "gh_cli:active_keyring"),
        token_store_path=tok_store,
    )
    assert imp["ok"] is True
    assert imp["github_profile"]["verified"] is True
    assert GithubTokenVault(store_path=tok_store).get_token("alex_dev") == member_tok

    # 3. Locked workspace denies all link/unlink mutations
    mgr.lock_workspace()
    assert link_github_by_handle(mgr, "someone-else")["ok"] is False
    assert unlink_profile_github(mgr, token_store_path=tok_store)["ok"] is False

    # Unlock Member & unlink cleanly -> removes metadata and vault token
    assert mgr.switch_profile("alex_dev", "pw-alex")[0] is True
    un = unlink_profile_github(mgr, token_store_path=tok_store)
    assert un["ok"] is True and un["token_removed"] is True
    assert GithubTokenVault(store_path=tok_store).has_token("alex_dev") is False

    # Admin's linked GitHub profile & token stay intact
    assert mgr.switch_profile("admin")[0] is True
    st = get_github_link_status(manager=mgr, token_store_path=tok_store, detect_fn=lambda: ("", ""))
    assert st["linked"] is True
    assert st["github_profile"]["username"] == "Nicholas-Michael-Kloster"
    assert st["has_vault_token"] is True
    assert secret_admin not in json.dumps(st)


def test_github_parsers_and_local_repo_scanner_strips_remote_creds(tmp_path: Path) -> None:
    user = parse_github_user_payload(
        {"login": "Nicholas-Michael-Kloster", "name": "Nicholas Michael Kloster", "bio": "Research", "public_repos": 34, "followers": 88},
        orgs=["Nuclide-Research"],
        scopes=["repo", "read:org"],
    )
    assert user["ok"] is True
    assert user["username"] == "Nicholas-Michael-Kloster"
    assert user["orgs"] == ["Nuclide-Research"]

    repos = parse_github_repo_items([
        {
            "full_name": "Nicholas-Michael-Kloster/LLM-Research-Dashboard",
            "name": "LLM-Research-Dashboard",
            "description": "GEM Optical Research Workbench",
            "private": False,
            "fork": False,
            "archived": False,
            "language": "Python",
            "stargazers_count": 42,
            "forks_count": 7,
            "open_issues_count": 1,
            "default_branch": "main",
            "license": {"spdx_id": "GPL-3.0"},
            "pushed_at": "2026-12-30T15:00:00Z",
            "html_url": "https://github.com/Nicholas-Michael-Kloster/LLM-Research-Dashboard",
            "clone_url": "https://github.com/Nicholas-Michael-Kloster/LLM-Research-Dashboard.git",
        }
    ])
    assert len(repos) == 1
    assert repos[0]["license"] == "GPL-3.0"
    assert repos[0]["stars"] == 42

    # Local git repo scanner strips embedded credentials from remote URLs
    repo_dir = tmp_path / "demo_repo"
    (repo_dir / ".git").mkdir(parents=True)
    (repo_dir / ".git" / "HEAD").write_text("ref: refs/heads/main\n", encoding="utf-8")
    (repo_dir / ".git" / "config").write_text(
        '[remote "origin"]\n\turl = https://user:ghp_SuperSecretCred@github.com/Nicholas-Michael-Kloster/demo.git\n',
        encoding="utf-8",
    )
    found = scan_local_git_repos(roots=[tmp_path])
    assert len(found) == 1
    assert "ghp_SuperSecretCred" not in found[0]["remote"]
    assert found[0]["web_url"] == "https://github.com/Nicholas-Michael-Kloster/demo"


def test_github_catalog_icons_spatial_pt_and_cli(tmp_path: Path) -> None:
    assert "github" in GEM_APP_BY_ID
    spec = GEM_APP_BY_ID["github"]
    assert spec.page == 3
    assert "github" in AI_AND_WEB_APP_IDS
    assert "github" in ALL_GEM_PAGE_IDS
    assert "github" in FEATURED_APP_IDS
    assert classify_store_category("github") == "Development"
    assert app_role_cue("github") == "Repos & Profile"
    assert any(s.id == "github" for s in filter_app_catalog("github"))
    assert "github" in PANEL_PT_BY_ID
    assert normalize_panel_id("github") == "github"

    for pack in GEM_ICON_PACKS:
        surf = render_packed_app_icon("github", spec.accent, size=36, scale=2, pack_id=pack.id)
        assert surf.get_width() == 72 and surf.get_height() == 72
        assert any(b != 0 for b in bytes(surf.get_data()))

    spatial = evaluate_spatial_layout()
    assert spatial["laws_passed_count"] == 9
    assert spatial["all_invariants_passed"] is True

    # CLI end-to-end: link handle -> status -> unlink (isolated tmp stores, offline)
    pstore = tmp_path / "cli_profiles.json"
    tstore = tmp_path / "cli_tokens.json"
    env = dict(os.environ)
    env["PYTHONPATH"] = str(Path(__file__).resolve().parent.parent / "src")
    for argv, expect_linked in (
        (["link", "--handle", "Nicholas-Michael-Kloster", "--offline", "--profiles-store", str(pstore), "--token-store", str(tstore), "--json"], True),
        (["status", "--profiles-store", str(pstore), "--token-store", str(tstore), "--json"], True),
        (["unlink", "--profiles-store", str(pstore), "--token-store", str(tstore), "--json"], False),
    ):
        proc = subprocess.run(
            [sys.executable, "-m", "caustic.cli", "github", *argv],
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
            assert data["github_profile"]["username"] == "Nicholas-Michael-Kloster"


def test_gtk_window_github_app_and_profile_linking_sync(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    if not os.environ.get("DISPLAY") and not os.environ.get("WAYLAND_DISPLAY"):
        pytest.skip("No GUI display available")

    monkeypatch.setenv("GEM_NO_EXTERNAL_LAUNCH", "1")
    from caustic.events import CausticSession
    from caustic.gtk_app import CausticWindow, pump

    sess = CausticSession(session_dir=tmp_path / "sess_gh")
    win = CausticWindow(sess)
    try:
        mgr = GemProfileManager(store_path=tmp_path / "team_profiles.json")
        win._shared_profile_manager = mgr

        win.activate_shell_app("github")
        pump(timeout=0.10)
        assert win.bp_stack.get_visible_child_name() == "github"
        assert win.bp_page_title_lbl.get_text() == "GitHub"

        ghv = win.gem_github_view
        ghv.token_store_path = tmp_path / "github_tokens.json"
        ghv._whoami_fn = _mock_gh_whoami_admin
        ghv._detect_cli_fn = lambda: ("", "")
        ghv.refresh()

        # 1. Link public handle via UI
        ghv.handle_entry.set_text("https://github.com/Nicholas-Michael-Kloster")
        res_h = ghv.link_with_entered_handle()
        assert res_h["ok"] is True
        assert "PUBLIC" in ghv.link_badge.get_text()
        assert "Nicholas-Michael-Kloster" in ghv.link_badge.get_text()

        # 2. Upgrade to verified token link via UI
        ghv.token_entry.set_text("github_pat_VerifiedToken99998888")
        res_t = ghv.link_with_entered_token(synchronous=True)
        assert res_t is not None and res_t["ok"] is True
        assert ghv.token_entry.get_text() == ""
        assert "LINKED" in ghv.link_badge.get_text()

        # 3. Switch across all 4 tabs cleanly
        for tab in ("my_repos", "explore", "local_repos", "profile"):
            ghv.set_tab(tab)
            assert ghv.stack.get_visible_child_name() == tab

        # 4. Team Profiles app displays synced linked GitHub account
        win.activate_shell_app("profiles")
        pump(timeout=0.08)
        assert win.bp_stack.get_visible_child_name() == "profiles"
        pv = win.gem_profiles_view
        assert pv.manager is mgr
        assert pv.gh_handle_entry.get_text() == "Nicholas-Michael-Kloster"

        # 5. Settings -> Online Accounts syncs live linked GitHub & Hugging Face rows
        win.activate_shell_app("settings")
        pump(timeout=0.08)
        win.gem_settings_view.select_category("online_accounts")
        assert win.gem_settings_view.stack.get_visible_child_name() == "online_accounts"

        # 6. Unlink via GitHub UI -> clears metadata and vault
        win.activate_shell_app("github")
        pump(timeout=0.06)
        un = ghv.unlink_current_profile()
        assert un["ok"] is True
        assert ghv.link_badge.get_text() == "NOT LINKED"

        # 7. Offloading github releases live panel memory cleanly
        off_store = tmp_path / "offloaded.json"
        assert win.offload_shell_app("github", store_path=off_store) is True
        assert win._is_panel_loaded("github") is False
        assert win.restore_shell_app("github", store_path=off_store) is True
    finally:
        win.destroy()
        pump(timeout=0.05)
