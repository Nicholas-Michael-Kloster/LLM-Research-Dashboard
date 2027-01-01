"""Tests for GEM Browser Protected Media (Widevine DRM) detection and isolated player bridge."""
from __future__ import annotations

import os
from pathlib import Path

from caustic.browser_drm import (
    DRM_CONTRACT_VERSION,
    build_drm_probe_js,
    build_protected_media_command,
    detect_widevine_runtime,
    is_known_drm_host,
    launch_gem_protected_media,
    validate_media_url,
)
from caustic.gem_browser_control import MUTATING_ACTIONS


def test_drm_host_classification_and_url_validation() -> None:
    assert is_known_drm_host("https://www.netflix.com/watch/12345") is True
    assert is_known_drm_host("https://open.spotify.com/track/abc") is True
    assert is_known_drm_host("https://www.primevideo.com/detail/xyz") is True
    assert is_known_drm_host("https://www.nuclide-research.com/") is False

    ok1, _ = validate_media_url("https://www.youtube.com/watch?v=dGnqHj6w5Z4&t=6158s")
    assert ok1 is True
    ok2, err2 = validate_media_url("file:///etc/passwd")
    assert ok2 is False and "Unsupported scheme" in err2
    ok3, _ = validate_media_url("javascript:alert(1)")
    assert ok3 is False

    probe_js = build_drm_probe_js()
    assert "requestMediaKeySystemAccess" in probe_js
    assert "licenseInfos" in probe_js
    assert "needs_widevine" in probe_js
    assert "open_protected_media" in MUTATING_ACTIONS


def test_protected_media_command_builder_and_isolated_profile(tmp_path: Path) -> None:
    fake_bin = tmp_path / "chrome"
    fake_bin.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
    fake_bin.chmod(0o755)
    fake_cdm = tmp_path / "libwidevinecdm.so"
    fake_cdm.write_bytes(b"\x7fELFfake-cdm")

    rt = {
        "ok": True,
        "available": True,
        "runtime_label": "Test Widevine Runtime",
        "binary": str(fake_bin),
        "cdm_path": str(fake_cdm),
    }
    prof = tmp_path / "gem-widevine-profile"
    plan = build_protected_media_command(
        "https://www.youtube.com/watch?v=dGnqHj6w5Z4&t=6158s",
        runtime=rt,
        profile_dir=prof,
        window_size=(1280, 760),
    )
    assert plan["ok"] is True
    assert plan["contract"] == DRM_CONTRACT_VERSION
    assert plan["isolated_profile"] is True
    assert plan["widevine_drm_compliant"] is True
    assert plan["drm_bypass_used"] is False
    assert f"--user-data-dir={prof}" in plan["cmd"]
    assert "--app=https://www.youtube.com/watch?v=dGnqHj6w5Z4&t=6158s" in plan["cmd"]
    assert "--class=com.nuclide.gem.media" in plan["cmd"]
    assert plan["constitutional"]["advisory_only"] is True
    assert plan["constitutional"]["clinical_action_authorized"] is False


def test_host_widevine_detection_and_dry_run_launch(tmp_path: Path) -> None:
    rt = detect_widevine_runtime()
    assert rt["widevine_drm_compliant"] is True
    assert rt["drm_bypass_used"] is False
    if rt["ok"]:
        assert Path(rt["binary"]).is_file()
        assert Path(rt["cdm_path"]).is_file()
        prof = tmp_path / "widevine_prof"
        res = launch_gem_protected_media(
            "https://www.youtube.com/watch?v=dGnqHj6w5Z4&t=6158s",
            profile_dir=prof,
            dry_run=True,
        )
        assert res["ok"] is True
        assert res["dry_run"] is True
        assert res["launched"] is False
        assert prof.is_dir()
        assert (os.stat(prof).st_mode & 0o777) == 0o700
