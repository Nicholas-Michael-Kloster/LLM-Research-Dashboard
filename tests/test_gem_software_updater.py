"""Comprehensive tests for GEM Ubuntu-style Signed Software Updater & Release Publisher."""
from __future__ import annotations

import base64
import json
import os
from pathlib import Path
import stat
import subprocess

import pytest

from caustic.gem_app_store_registry import CORE_PROTECTED_APP_IDS
from caustic.gem_icon_packs import GEM_ICON_PACKS, render_packed_app_icon
from caustic.gem_os_shell import GEM_APP_BY_ID
from caustic.gem_software_updater import (
    BUNDLED_CHANNEL_MANIFEST_PATH,
    SOFTWARE_UPDATER_CSS,
    UPDATER_CONTRACT,
    GemSoftwareUpdater,
    compare_versions,
    publish_gem_update,
    validate_channel_manifest,
)


def _git(repo: Path, *args: str) -> str:
    cp = subprocess.run(
        ["git", "-C", str(repo), *args],
        capture_output=True,
        text=True,
        check=True,
    )
    return cp.stdout.strip()


def _make_mini_git_repo_pair(tmp_path: Path) -> tuple[Path, Path, str, str]:
    """Create a real bare origin + local clone with v1.0.0 and upstream v1.1.0 commits."""
    origin = tmp_path / "origin.git"
    origin.mkdir()
    _git(origin, "init", "--bare")

    seed = tmp_path / "seed"
    seed.mkdir()
    _git(seed, "init", "-b", "main")
    _git(seed, "config", "user.email", "test@nuclide-research.local")
    _git(seed, "config", "user.name", "Test")
    (seed / "src" / "caustic").mkdir(parents=True)
    (seed / "src" / "caustic" / "__init__.py").write_text('__version__ = "1.0.0"\n', encoding="utf-8")
    (seed / "pyproject.toml").write_text('[project]\nname = "llm-research-dashboard"\nversion = "1.0.0"\n', encoding="utf-8")
    _git(seed, "add", ".")
    _git(seed, "commit", "-m", "v1.0.0")
    sha1 = _git(seed, "rev-parse", "HEAD")
    _git(seed, "remote", "add", "origin", str(origin))
    _git(seed, "push", "-u", "origin", "main")

    local = tmp_path / "local_clone"
    subprocess.run(["git", "clone", str(origin), str(local)], capture_output=True, text=True, check=True)
    _git(local, "config", "user.email", "test@nuclide-research.local")
    _git(local, "config", "user.name", "Test")

    # Push v1.1.0 to origin from seed
    (seed / "src" / "caustic" / "__init__.py").write_text('__version__ = "1.1.0"\n', encoding="utf-8")
    (seed / "pyproject.toml").write_text('[project]\nname = "llm-research-dashboard"\nversion = "1.1.0"\n', encoding="utf-8")
    _git(seed, "add", ".")
    _git(seed, "commit", "-m", "v1.1.0")
    sha2 = _git(seed, "rev-parse", "HEAD")
    _git(seed, "push", "origin", "main")

    return local, origin, sha1, sha2


def test_bundled_manifest_css_hygiene_and_semver_order() -> None:
    assert "background-color" not in SOFTWARE_UPDATER_CSS.lower()
    assert "\u2014" not in SOFTWARE_UPDATER_CSS
    assert "software_updater" in GEM_APP_BY_ID
    assert "software_updater" in CORE_PROTECTED_APP_IDS
    assert compare_versions("2.9.2", "2.9.3") == -1
    assert compare_versions("2.9.3-beta.1", "2.9.3") == -1
    assert compare_versions("2.10.0", "2.9.9") == 1
    assert compare_versions("2.9.2", "2.9.2") == 0

    assert BUNDLED_CHANNEL_MANIFEST_PATH.is_file()
    raw = json.loads(BUNDLED_CHANNEL_MANIFEST_PATH.read_text(encoding="utf-8"))
    ok, errs, summary = validate_channel_manifest(raw)
    assert ok, errs
    assert summary["epoch"] >= 1
    assert raw["constitutional"]["advisory_only"] is True
    assert raw["constitutional"]["clinical_action_authorized"] is False

    # All 5 GEM icon packs render software_updater crisply at 1x and 2x
    spec = GEM_APP_BY_ID["software_updater"]
    for pack in GEM_ICON_PACKS:
        for sc in (1, 2):
            surf = render_packed_app_icon("software_updater", spec.accent, size=40, scale=sc, pack_id=pack.id)
            assert surf.get_width() == 40 * sc and surf.get_height() == 40 * sc
            assert any(b != 0 for b in bytes(surf.get_data()))


def test_manifest_tamper_anti_rollback_ssrf_and_ed25519_verification(tmp_path: Path) -> None:
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    priv = Ed25519PrivateKey.generate()
    pub_raw = priv.public_key().public_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PublicFormat.Raw,
    )
    pub_b64 = base64.b64encode(pub_raw).decode("ascii")
    priv_pem = priv.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    ).decode("utf-8")
    key_file = tmp_path / "publisher_ed25519.pem"
    key_file.write_text(priv_pem, encoding="utf-8")

    # Also test signed artifact hashing
    fake_whl = tmp_path / "llm_research_dashboard-2.9.3-py3-none-any.whl"
    fake_whl.write_bytes(b"PK\x03\x04dummy-wheel-bytes-verified")
    manifest_out = tmp_path / "update_channel.json"

    pub_res = publish_gem_update(
        version="2.9.3",
        channel="stable",
        release_notes=["Add Ubuntu-style Software Updater", "Verify Ed25519 signatures"],
        security_advisory=True,
        artifacts={"wheel": fake_whl},
        sign_key_path=key_file,
        manifest_out=manifest_out,
    )
    assert pub_res["ok"] is True
    assert pub_res["signed"] is True
    assert pub_res["epoch"] == 1

    manifest = json.loads(manifest_out.read_text(encoding="utf-8"))
    ok, errs, summary = validate_channel_manifest(
        manifest,
        trusted_pubkey_b64=pub_b64,
        require_signature=True,
    )
    assert ok, errs
    assert summary["ed25519_verified"] is True

    # Tampering version must break both SHA-384 and Ed25519
    tampered = dict(manifest)
    tampered["version"] = "9.9.9"
    ok_t, errs_t, _ = validate_channel_manifest(tampered, trusted_pubkey_b64=pub_b64, require_signature=True)
    assert ok_t is False
    assert any("SHA-384" in e for e in errs_t)

    # Anti-rollback: min_epoch=2 must reject epoch=1
    ok_rb, errs_rb, _ = validate_channel_manifest(manifest, min_epoch=2)
    assert ok_rb is False
    assert any("Anti-rollback" in e for e in errs_rb)

    # SSRF / plain HTTP remote artifact URL must be rejected
    bad_url = dict(manifest)
    bad_url["artifacts"] = {"wheel": {"url": "http://169.254.169.254/latest/meta-data", "sha384": "0" * 96, "size_bytes": 10}}
    ok_u, errs_u, _ = validate_channel_manifest(bad_url)
    assert ok_u is False
    assert any("URL blocked" in e for e in errs_u)


def test_real_git_fast_forward_apply_auto_rollback_dirty_guard_and_manual_rollback(tmp_path: Path) -> None:
    local, _origin, sha1, sha2 = _make_mini_git_repo_pair(tmp_path)
    upd_root = tmp_path / "updater_state"
    manifest_path = tmp_path / "channel.json"

    # Publish a manifest pointing to v1.1.0 / sha2
    pub = publish_gem_update(
        version="1.1.0",
        channel="stable",
        release_notes=["Upgrade to 1.1.0 cleanly"],
        repo_root=local,
        manifest_out=manifest_path,
    )
    m = json.loads(manifest_path.read_text(encoding="utf-8"))
    m["git_sha"] = sha2
    from caustic.gem_software_updater import compute_manifest_sha384
    m["manifest_sha384"] = compute_manifest_sha384(m)
    manifest_path.write_text(json.dumps(m, indent=2), encoding="utf-8")

    upd = GemSoftwareUpdater(updater_root=upd_root, repo_root=local, bundled_manifest_path=manifest_path)
    chk = upd.check_for_updates(manifest_source=manifest_path)
    assert chk["ok"] is True
    assert chk["update_available"] is True
    assert chk["installed"]["version"] == "1.0.0"

    # 1. Dirty-tree protection refuses overwriting uncommitted edits
    dirty_f = local / "uncommitted.txt"
    dirty_f.write_text("keep me safe", encoding="utf-8")
    res_dirty = upd.apply_update(manifest_source=manifest_path, post_check_fn=lambda: (True, "ok"))
    assert res_dirty["ok"] is False
    assert "uncommitted" in res_dirty["error"]
    dirty_f.unlink()

    # 2. Failed post-update health check triggers automatic transactional rollback to sha1!
    res_fail = upd.apply_update(manifest_source=manifest_path, post_check_fn=lambda: (False, "simulated broken import"))
    assert res_fail["ok"] is False
    assert res_fail["rolled_back"] is True
    assert _git(local, "rev-parse", "HEAD") == sha1

    # 3. Clean apply advances to sha2 (v1.1.0) and writes 0600 state.json with SHA-384 receipt
    res_ok = upd.apply_update(manifest_source=manifest_path, post_check_fn=lambda: (True, "health check ok"))
    assert res_ok["ok"] is True
    assert res_ok["applied"] is True
    assert _git(local, "rev-parse", "HEAD") == sha2
    st_mode = stat.S_IMODE(upd.state_path.stat().st_mode)
    assert st_mode == 0o600
    assert len(res_ok["receipt"]["receipt_sha384"]) == 96

    # 4. Manual 1-click rollback restores sha1 (v1.0.0) cleanly
    rb = upd.rollback_last_update()
    assert rb["ok"] is True
    assert rb["restored_git_sha"] == sha1
    assert _git(local, "rev-parse", "HEAD") == sha1


def test_staged_wheel_sha384_verification_and_tamper_rejection(tmp_path: Path) -> None:
    whl = tmp_path / "llm_research_dashboard-3.0.0-py3-none-any.whl"
    whl.write_bytes(b"PK\x03\x04valid-gem-wheel-payload-for-staging")
    manifest_path = tmp_path / "wheel_channel.json"

    publish_gem_update(
        version="3.0.0",
        channel="stable",
        release_notes=["Wheel update"],
        artifacts={"wheel": whl},
        manifest_out=manifest_path,
    )

    # Simulate wheel_pip mode by passing a non-git dir as repo_root
    non_git = tmp_path / "no_git_here"
    non_git.mkdir()
    upd = GemSoftwareUpdater(updater_root=tmp_path / "upd_wheel", repo_root=non_git, bundled_manifest_path=manifest_path)
    upd.repo_root = None
    # Force wheel_pip path via monkeypatch of detect_gem_install_info
    import caustic.gem_software_updater as mod
    orig_detect = mod.detect_gem_install_info
    mod.detect_gem_install_info = lambda _r=None: {
        "version": "2.9.2",
        "install_mode": "wheel_pip",
        "repo_root": "",
        "git_sha": "",
        "git_branch": "",
        "git_remote": "",
        "git_dirty": False,
        "git_dirty_count": 0,
        "python_executable": "python3",
        "python_version": "3.14",
        "platform": "linux",
    }
    try:
        ok_res = upd.apply_update(manifest_source=manifest_path)
        assert ok_res["ok"] is True
        assert ok_res["applied"] is True
        assert ok_res["install_mode"] == "wheel_pip"

        # Tamper wheel bytes on disk -> SHA-384 / byte-length mismatch MUST reject before install
        whl.write_bytes(b"PK\x03\x04CORRUPTED-TAMPERED-WHEEL-BYTES!!")
        with pytest.raises(ValueError, match="mismatch|verification failed"):
            upd.apply_update(manifest_source=manifest_path, force=True)
    finally:
        mod.detect_gem_install_info = orig_detect


def test_cli_update_subcommands_json_roundtrip(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    from caustic import CAUSTIC_VERSION
    from caustic.cli import main as cli_main

    parts = [int(p) for p in CAUSTIC_VERSION.split(".")[:3]]
    next_ver = f"{parts[0]}.{parts[1] + 1}.0"

    u_root = tmp_path / "cli_upd"
    m_out = tmp_path / "cli_channel.json"
    rc = cli_main([
        "update", "publish",
        "--version", next_ver,
        "--channel", "beta",
        "--note", "CLI published release",
        "--manifest-out", str(m_out),
        "--updater-root", str(u_root),
        "--json",
    ])
    assert rc == 0
    pub_data = json.loads(capsys.readouterr().out)
    assert pub_data["ok"] is True
    assert pub_data["version"] == next_ver

    rc2 = cli_main(["update", "check", "--manifest", str(m_out), "--updater-root", str(u_root), "--json"])
    assert rc2 == 0
    chk_data = json.loads(capsys.readouterr().out)
    assert chk_data["ok"] is True
    assert chk_data["update_available"] is True

    rc3 = cli_main(["update", "status", "--updater-root", str(u_root), "--json"])
    assert rc3 == 0
    st_data = json.loads(capsys.readouterr().out)
    assert st_data["contract"] == UPDATER_CONTRACT


def test_live_gtk3_software_updater_app_and_settings_integration(tmp_path: Path) -> None:
    from caustic.events import CausticSession
    from caustic.gtk_app import CausticWindow, pump

    cfg_dir = tmp_path / "cfg_upd_gtk"
    cfg_dir.mkdir()
    old_cfg = os.environ.get("CAUSTIC_CONFIG_DIR")
    os.environ["CAUSTIC_CONFIG_DIR"] = str(cfg_dir)
    sess = CausticSession(session_dir=tmp_path / "sess_upd_gtk")
    win = CausticWindow(sess, embed_terminal=False)
    try:
        win.show_all()
        pump(until=lambda: win.bp_panel.get_allocated_width() > 20, timeout=2.0)

        win.activate_shell_app("software_updater")
        pump(until=lambda: win.bp_stack.get_visible_child_name() == "software_updater", timeout=2.0)
        assert win.bp_stack.get_visible_child_name() == "software_updater"
        assert win.bp_page_title_lbl.get_text() == "Software Updater"
        suv = win.gem_software_updater_view
        assert suv.notebook.get_n_pages() == 4
        assert "GEM" in suv.headline_lbl.get_text()
    finally:
        win.destroy()
        pump(until=lambda: False, timeout=0.05)
        if old_cfg is None:
            os.environ.pop("CAUSTIC_CONFIG_DIR", None)
        else:
            os.environ["CAUSTIC_CONFIG_DIR"] = old_cfg
