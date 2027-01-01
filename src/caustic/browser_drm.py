"""GEM Browser Protected Media (Widevine DRM) Detection & Isolated Player Bridge.

Ubuntu's `libwebkit2gtk-4.1` (WebKitGTK) is compiled without Widevine CDM / EME
(`navigator.requestMediaKeySystemAccess` unavailable), which prevents studio
DRM-protected streams (YouTube Movies & TV, Netflix, Prime Video, Max, Disney+,
Hulu, Spotify, Apple TV+) from playing inside WebKit2GTK even when all open
GStreamer codecs (H.264, VP9, AV1, AAC, Opus) are installed.

This module provides a clean, compliant, zero-DRM-bypass solution inside GEM:
  1. `detect_widevine_runtime()` locates an installed official Widevine-capable
     Chromium binary and its matching signed `libwidevinecdm.so` on the host.
  2. `build_drm_probe_js()` performs a strictly read-only DOM check on any
     WebKit2GTK tab (zero credential access) to identify Widevine/PlayReady/
     FairPlay EME playback requirements (e.g. YouTube Movies & TV `licenseInfos`
     or `.ytp-error` when `hasEME === false`).
  3. `launch_gem_protected_media()` opens the URL in a clean frameless GEM
     Protected Media window (`--app=<url>`) backed by the host's official signed
     Widevine CDM inside GEM's own isolated profile directory
     (`~/.local/share/caustic/gem-widevine-profile`, mode 0700), never touching
     personal Chrome/Brave profiles and never bypassing DRM, logins, or paywalls.

Constitutional Axiom:
  measurement != evidence != belief update != action
"""
from __future__ import annotations

import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import urllib.parse
from typing import Any, Mapping

from .ccpm_kernel import constitutional_metadata

DRM_CONTRACT_VERSION: str = "gem-protected-media-widevine/v1.0"

# Known Widevine/EME streaming hosts where WebKit2GTK on Linux lacks CDM support.
KNOWN_DRM_STREAMING_HOSTS: frozenset[str] = frozenset(
    {
        "netflix.com",
        "primevideo.com",
        "max.com",
        "hbomax.com",
        "disneyplus.com",
        "hulu.com",
        "peacocktv.com",
        "paramountplus.com",
        "tv.apple.com",
        "open.spotify.com",
        "play.spotify.com",
        "tubitv.com",
        "pluto.tv",
    }
)

_WIDEVINE_CANDIDATES: tuple[tuple[str, tuple[str, ...], tuple[str, ...]], ...] = (
    (
        "Google Chrome (Official Widevine CDM)",
        (
            "/usr/bin/google-chrome",
            "/usr/bin/google-chrome-stable",
            "/opt/google/chrome/chrome",
            "/opt/google/chrome/google-chrome",
        ),
        (
            "/opt/google/chrome/WidevineCdm/_platform_specific/linux_x64/libwidevinecdm.so",
            "/opt/google/chrome/WidevineCdm/_platform_specific/linux_arm64/libwidevinecdm.so",
        ),
    ),
    (
        "Microsoft Edge (Official Widevine CDM)",
        (
            "/usr/bin/microsoft-edge",
            "/usr/bin/microsoft-edge-stable",
            "/opt/microsoft/msedge/msedge",
        ),
        (
            "/opt/microsoft/msedge/WidevineCdm/_platform_specific/linux_x64/libwidevinecdm.so",
        ),
    ),
    (
        "Vivaldi (Widevine CDM)",
        (
            "/usr/bin/vivaldi",
            "/usr/bin/vivaldi-stable",
        ),
        (
            "/opt/vivaldi/WidevineCdm/_platform_specific/linux_x64/libwidevinecdm.so",
        ),
    ),
    (
        "Chromium (Widevine CDM)",
        (
            "/usr/bin/chromium",
            "/usr/bin/chromium-browser",
            "/snap/bin/chromium",
        ),
        (
            "/usr/lib/chromium/WidevineCdm/_platform_specific/linux_x64/libwidevinecdm.so",
            "/usr/lib/chromium-browser/WidevineCdm/_platform_specific/linux_x64/libwidevinecdm.so",
        ),
    ),
)


def default_widevine_profile_dir() -> Path:
    return Path.home() / ".local" / "share" / "caustic" / "gem-widevine-profile"


def _file_sha384(path: Path) -> str:
    h = hashlib.sha384()
    with path.open("rb") as fh:
        while True:
            chunk = fh.read(65536)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def detect_widevine_runtime(*, compute_cdm_sha384: bool = False) -> dict[str, Any]:
    """Locate an installed Widevine-capable Chromium binary + matching signed Widevine CDM."""
    for label, bin_cands, cdm_cands in _WIDEVINE_CANDIDATES:
        found_bin: str | None = None
        for b in bin_cands:
            p = Path(b)
            if p.is_file() and os.access(p, os.X_OK):
                found_bin = str(p)
                break
        if not found_bin:
            # Also try PATH lookup for binary basename
            for b in bin_cands:
                w = shutil.which(Path(b).name)
                if w and Path(w).is_file() and os.access(w, os.X_OK):
                    found_bin = str(w)
                    break
        if not found_bin:
            continue

        found_cdm: Path | None = None
        for c in cdm_cands:
            cp = Path(c)
            if cp.is_file():
                found_cdm = cp
                break
        if found_cdm is None:
            continue

        out: dict[str, Any] = {
            "ok": True,
            "available": True,
            "contract": DRM_CONTRACT_VERSION,
            "runtime_label": label,
            "binary": found_bin,
            "cdm_path": str(found_cdm),
            "cdm_bytes": int(found_cdm.stat().st_size),
            "widevine_drm_compliant": True,
            "drm_bypass_used": False,
            "constitutional": constitutional_metadata(),
        }
        if compute_cdm_sha384:
            out["cdm_sha384"] = _file_sha384(found_cdm)
        return out

    return {
        "ok": False,
        "available": False,
        "contract": DRM_CONTRACT_VERSION,
        "runtime_label": "",
        "binary": "",
        "cdm_path": "",
        "widevine_drm_compliant": True,
        "drm_bypass_used": False,
        "error": (
            "No Widevine CDM runtime (libwidevinecdm.so) found on host. "
            "Install Google Chrome or Microsoft Edge to enable GEM Protected Media playback."
        ),
        "constitutional": constitutional_metadata(),
    }


def is_known_drm_host(url: str) -> bool:
    """Return True if URL belongs to a known Widevine/EME streaming service."""
    try:
        host = (urllib.parse.urlparse(str(url or "")).hostname or "").strip().lower()
    except Exception:
        return False
    if not host:
        return False
    return any(host == dom or host.endswith("." + dom) for dom in KNOWN_DRM_STREAMING_HOSTS)


def build_drm_probe_js() -> str:
    """Build strictly read-only JS probe detecting Widevine/EME DRM needs on the active page."""
    return r"""
(function() {
  var url = window.location.href || '';
  var host = (window.location.hostname || '').toLowerCase();
  var hasEME = typeof navigator.requestMediaKeySystemAccess === 'function';
  var hasMSE = typeof window.MediaSource !== 'undefined';
  var drmFamilies = [];
  var playerError = '';
  var isYoutubeMovie = false;
  var videoErrorCode = null;

  try {
    var mp = document.getElementById('movie_player');
    if (mp && typeof mp.getPlayerResponse === 'function') {
      var pr = mp.getPlayerResponse() || {};
      var sd = pr.streamingData || {};
      if (Array.isArray(sd.licenseInfos)) {
        for (var i = 0; i < sd.licenseInfos.length; i++) {
          var fam = sd.licenseInfos[i] && sd.licenseInfos[i].drmFamily;
          if (fam && drmFamilies.indexOf(fam) === -1) drmFamilies.push(String(fam));
        }
      }
      if (Array.isArray(sd.adaptiveFormats)) {
        for (var j = 0; j < Math.min(sd.adaptiveFormats.length, 8); j++) {
          var fams = sd.adaptiveFormats[j] && sd.adaptiveFormats[j].drmFamilies;
          if (Array.isArray(fams)) {
            for (var k = 0; k < fams.length; k++) {
              if (drmFamilies.indexOf(fams[k]) === -1) drmFamilies.push(String(fams[k]));
            }
          }
        }
      }
      if (drmFamilies.length > 0) isYoutubeMovie = true;
    }
  } catch (e) {}

  try {
    var errEl = document.querySelector('.ytp-error-content-wrap-reason, .ytp-error');
    if (errEl) playerError = (errEl.innerText || '').replace(/\s+/g, ' ').trim().slice(0, 220);
  } catch (e) {}

  try {
    var v = document.querySelector('video');
    if (v && v.error) videoErrorCode = v.error.code;
  } catch (e) {}

  var needsWidevine = (
    (!hasEME && drmFamilies.length > 0) ||
    (!hasEME && /can'?t play this video|browser does not support|widevine|encrypted media|protected content|drm/i.test(playerError))
  );
  var reason = '';
  if (drmFamilies.length > 0 && !hasEME) {
    reason = 'Stream requires ' + drmFamilies.join('/') + ' DRM, which Linux WebKit2GTK does not expose (hasEME=false).';
  } else if (needsWidevine) {
    reason = 'Player reported unsupported protected video playback (WebKit2GTK lacks Widevine EME).';
  }

  return JSON.stringify({
    ok: true,
    url: url,
    host: host,
    title: document.title || '',
    has_eme: hasEME,
    has_mse: hasMSE,
    drm_families: drmFamilies,
    is_youtube_drm: isYoutubeMovie,
    player_error: playerError,
    video_error_code: videoErrorCode,
    needs_widevine: needsWidevine,
    reason: reason
  });
})();
"""


def validate_media_url(url: str) -> tuple[bool, str]:
    """Allow only clean http(s) URLs for GEM Protected Media launch."""
    u = str(url or "").strip()
    if not u:
        return False, "Empty media URL."
    parsed = urllib.parse.urlparse(u)
    if parsed.scheme.lower() not in ("https", "http"):
        return False, f"Unsupported scheme for Protected Media: {parsed.scheme!r} (only https/http allowed)."
    if not parsed.hostname:
        return False, "Media URL missing hostname."
    return True, ""


def build_protected_media_command(
    url: str,
    *,
    runtime: Mapping[str, Any] | None = None,
    profile_dir: Path | None = None,
    window_size: tuple[int, int] = (1280, 760),
) -> dict[str, Any]:
    """Construct the exact isolated GEM Protected Media (Widevine) launch command without spawning."""
    ok_u, err_u = validate_media_url(url)
    if not ok_u:
        return {"ok": False, "error": err_u, "constitutional": constitutional_metadata()}
    rt = dict(runtime) if runtime is not None else detect_widevine_runtime()
    if not rt.get("ok") or not rt.get("binary"):
        return {
            "ok": False,
            "error": str(rt.get("error") or "No Widevine runtime available."),
            "constitutional": constitutional_metadata(),
        }
    pdir = Path(profile_dir or default_widevine_profile_dir())
    w = max(640, int(window_size[0]))
    h = max(420, int(window_size[1]))
    cmd = [
        str(rt["binary"]),
        f"--user-data-dir={pdir}",
        f"--app={url}",
        f"--window-size={w},{h}",
        "--class=com.nuclide.gem.media",
        "--no-first-run",
        "--no-default-browser-check",
        "--disable-sync",
        "--disable-background-networking",
        "--enable-features=VaapiVideoDecoder,VaapiIgnoreDriverChecks",
    ]
    return {
        "ok": True,
        "contract": DRM_CONTRACT_VERSION,
        "url": url,
        "runtime_label": rt.get("runtime_label", ""),
        "binary": rt["binary"],
        "cdm_path": rt.get("cdm_path", ""),
        "profile_dir": str(pdir),
        "isolated_profile": True,
        "widevine_drm_compliant": True,
        "drm_bypass_used": False,
        "cmd": cmd,
        "constitutional": constitutional_metadata(),
    }


def launch_gem_protected_media(
    url: str,
    *,
    profile_dir: Path | None = None,
    window_size: tuple[int, int] = (1280, 760),
    dry_run: bool = False,
) -> dict[str, Any]:
    """Open a DRM-protected video URL in GEM's isolated Widevine Protected Media window."""
    plan = build_protected_media_command(url, profile_dir=profile_dir, window_size=window_size)
    if not plan.get("ok"):
        return plan

    pdir = Path(plan["profile_dir"])
    pdir.mkdir(parents=True, exist_ok=True)
    try:
        os.chmod(str(pdir), 0o700)
    except OSError:
        pass

    if dry_run or os.environ.get("PYTEST_CURRENT_TEST") or os.environ.get("GEM_NO_EXTERNAL_LAUNCH") == "1":
        return {
            **plan,
            "launched": False,
            "dry_run": True,
            "message": f"GEM Protected Media (Widevine) ready for {url}",
        }

    env = dict(os.environ)
    env.setdefault("DISPLAY", ":0")
    env.setdefault("WAYLAND_DISPLAY", "wayland-0")
    env.setdefault("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}")
    proc = subprocess.Popen(
        list(plan["cmd"]),
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )
    return {
        **plan,
        "launched": True,
        "dry_run": False,
        "pid": int(proc.pid),
        "message": f"Launched GEM Protected Media (Widevine) for {url} (PID {proc.pid}).",
    }


__all__ = (
    "DRM_CONTRACT_VERSION",
    "KNOWN_DRM_STREAMING_HOSTS",
    "build_drm_probe_js",
    "build_protected_media_command",
    "default_widevine_profile_dir",
    "detect_widevine_runtime",
    "is_known_drm_host",
    "launch_gem_protected_media",
    "validate_media_url",
)
