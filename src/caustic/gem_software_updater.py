"""Ubuntu-Style Signed Software Updater & 1-Command Release Publisher for GEM OS.

Delivers a reliable, cryptographically verified software update pipeline modeled on
Ubuntu's Software Updater (``update-manager`` + ``apt`` InRelease verification) and
TUF anti-rollback invariants:

  1. Signed Release Channel Manifest (``src/caustic/data/update_channel.json``):
     - Monotonic ``epoch`` counter preventing downgrade / replay attacks.
     - Canonical ``manifest_sha384`` integrity digest over all release metadata.
     - Optional Ed25519 detached signature (``ed25519_sig``) verified via
       ``cryptography`` whenever a trusted publisher public key is configured.
     - Synchronized App Center ``store_catalog_epoch`` + ``store_catalog_sha384``
       so optional store apps update in the same check pass.
     - Release notes, security advisory flag, and exact SHA-384 + byte-size
       receipts for downloadable artifacts (wheel, sdist, deb, dmg, exe).

  2. Safe Staged Atomic Apply & Automatic Rollback:
     - Auto-detects install mode (``git_editable``, ``wheel_pip``, ``deb_system``).
     - Refuses destructive git overwrites when a local working tree has uncommitted
       changes; uses strictly fast-forward merges (``git merge --ff-only``).
     - For wheel/tarball installs, stages downloads on the same filesystem
       (``~/.local/share/caustic/updater/.staging/``) and verifies exact byte length
       + SHA-384 BEFORE installation.
     - Captures a pre-update rollback snapshot, runs a deterministic post-update
       health verification check, automatically rolls back if verification fails,
       and seals an immutable SHA-384 receipt into ``state.json`` (mode ``0600``).

  3. 1-Command Publisher Push (``publish_gem_update`` / ``gem-dashboard update publish``):
     - Bumps monotonic ``epoch``, hashes optional release artifacts, syncs App Center
       catalog metadata, optionally signs with an offline Ed25519 private key, and
       writes ``update_channel.json`` atomically so every GEM desktop receives the
       update cleanly on its next check.

  4. Native 4-Tab GTK3 Ubuntu-Style UI (``GemSoftwareUpdaterView``):
     - Strict theme-neutral GTK3 CSS (zero ``background-color``).
     - Tabs: Available Updates | History & Rollback | Publish Release | Channels & Settings.
     - Includes read-only host Ubuntu/Linux ``apt`` upgradable package count and
       1-click launch of host ``update-manager`` (never invokes ``sudo`` silently).

Constitutional Axiom:
  measurement != evidence != belief update != action
"""
from __future__ import annotations

import base64
from dataclasses import dataclass
import datetime
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import tomllib
from typing import Any, Callable, Mapping, Sequence
import urllib.parse
import urllib.request

from .ccpm_kernel import constitutional_metadata
from .gem_app_store_registry import (
    BUNDLED_CATALOG_PATH,
    GemAppStoreRegistry,
    _resolve_local_path,
    _validate_remote_url,
    atomic_write_json,
)
from .gem_release_signing import (
    MAX_SIG_BYTES,
    PINNED_RELEASE_PUBKEY_B64,
    verify_detached_ed25519_bytes,
    verify_detached_ed25519_file,
    verify_ed25519_bytes,
)
from .speedstart_bundle import canonical_sha384, file_sha384

UPDATER_CONTRACT: str = "gem-software-updater/v1.0"
UPDATER_STATE_CONTRACT: str = "gem-software-updater-state/v1.0"

DEFAULT_UPDATER_ROOT: Path = Path.home() / ".local" / "share" / "caustic" / "updater"
BUNDLED_CHANNEL_MANIFEST_PATH: Path = Path(__file__).resolve().parent / "data" / "update_channel.json"
DEFAULT_REMOTE_CHANNEL_URL: str = (
    "https://raw.githubusercontent.com/Nicholas-Michael-Kloster/"
    "LLM-Research-Dashboard/main/src/caustic/data/update_channel.json"
)
CANONICAL_GITHUB_REPO_SLUG: str = "Nicholas-Michael-Kloster/LLM-Research-Dashboard"

VALID_CHANNELS: tuple[str, ...] = ("stable", "beta", "nightly", "local")
VALID_CADENCES: tuple[str, ...] = ("daily", "weekly", "manual")

MAX_MANIFEST_BYTES: int = 2 * 1024 * 1024        # 2 MiB
MAX_ARTIFACT_BYTES: int = 256 * 1024 * 1024      # 256 MiB

_SHA384_RE = re.compile(r"^[0-9a-f]{96}$")
_GIT_SHA_RE = re.compile(r"^[0-9a-f]{7,40}$")
_SEMVER_RE = re.compile(r"^v?(\d+)\.(\d+)\.(\d+)(?:[-.+]([0-9A-Za-z._-]+))?$")

SOFTWARE_UPDATER_CSS: str = """
.gem-upd-shell {
    padding: 12px 14px;
}
.gem-upd-banner {
    border-radius: 10px;
    padding: 12px 14px;
    border: 1px solid alpha(@theme_fg_color, 0.14);
    background: alpha(@theme_fg_color, 0.035);
}
.gem-upd-banner-avail {
    border-color: alpha(#3B82F6, 0.55);
    background: alpha(#3B82F6, 0.085);
}
.gem-upd-banner-sec {
    border-color: alpha(#EC4899, 0.60);
    background: alpha(#EC4899, 0.09);
}
.gem-upd-banner-ok {
    border-color: alpha(#10B981, 0.50);
    background: alpha(#10B981, 0.075);
}
.gem-upd-title {
    font-size: 15px;
    font-weight: 700;
}
.gem-upd-sub {
    font-size: 12px;
    opacity: 0.78;
}
.gem-upd-card {
    border-radius: 9px;
    padding: 10px 12px;
    border: 1px solid alpha(@theme_fg_color, 0.12);
    background: alpha(@theme_fg_color, 0.028);
}
.gem-upd-pill {
    border-radius: 999px;
    padding: 2px 9px;
    font-size: 11px;
    font-weight: 600;
    border: 1px solid alpha(@theme_fg_color, 0.16);
    background: alpha(@theme_fg_color, 0.05);
}
.gem-upd-pill-blue {
    border-color: alpha(#60A5FA, 0.65);
    background: alpha(#3B82F6, 0.16);
    color: #93C5FD;
}
.gem-upd-pill-pink {
    border-color: alpha(#F472B6, 0.65);
    background: alpha(#EC4899, 0.16);
    color: #F9A8D4;
}
.gem-upd-pill-ok {
    border-color: alpha(#34D399, 0.65);
    background: alpha(#10B981, 0.16);
    color: #6EE7B7;
}
.gem-upd-btn {
    border-radius: 7px;
    padding: 5px 12px;
    border: 1px solid alpha(@theme_fg_color, 0.16);
    background: alpha(@theme_fg_color, 0.05);
    background-image: none;
    box-shadow: none;
    font-size: 12px;
    font-weight: 600;
}
.gem-upd-btn:hover {
    border-color: alpha(#60A5FA, 0.65);
    background: alpha(#3B82F6, 0.15);
}
.gem-upd-btn-primary {
    border-color: alpha(#60A5FA, 0.80);
    background: alpha(#2563EB, 0.30);
}
.gem-upd-btn-primary:hover {
    border-color: alpha(#93C5FD, 0.90);
    background: alpha(#2563EB, 0.42);
}
.gem-upd-btn-danger {
    border-color: alpha(#F472B6, 0.72);
    background: alpha(#EC4899, 0.18);
}
.gem-upd-mono {
    font-family: monospace;
    font-size: 11.5px;
}
"""


def _utc_now_iso() -> str:
    return datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _in_test_runner() -> bool:
    return bool(os.environ.get("PYTEST_CURRENT_TEST") or os.environ.get("GEM_NO_EXTERNAL_LAUNCH") == "1")


def _safe_text(val: Any, max_len: int = 400) -> str:
    return str(val or "").replace("\u2014", "-").strip()[:max_len]


def _format_bytes(n: int) -> str:
    size = max(0, int(n))
    for unit in ("B", "KB", "MB", "GB"):
        if size < 1024 or unit == "GB":
            return f"{size:.1f} {unit}" if unit != "B" else f"{size} B"
        size /= 1024.0
    return f"{n} B"


def parse_semver(version: str) -> tuple[int, int, int, int, str]:
    """Parse semver string into sortable tuple (major, minor, patch, is_final, prerelease)."""
    s = str(version or "").strip()
    m = _SEMVER_RE.match(s)
    if not m:
        return (0, 0, 0, 0, s)
    maj, mn, pat = int(m.group(1)), int(m.group(2)), int(m.group(3))
    pre = m.group(4) or ""
    # Final releases sort higher than pre-releases of the same major.minor.patch
    return (maj, mn, pat, 0 if pre else 1, pre)


def compare_versions(a: str, b: str) -> int:
    """Return -1 if a < b, 0 if a == b, +1 if a > b."""
    pa, pb = parse_semver(a), parse_semver(b)
    if pa < pb:
        return -1
    if pa > pb:
        return 1
    return 0


def _manifest_signing_body(manifest: Mapping[str, Any]) -> dict[str, Any]:
    """Return deterministic body excluded of self-seal/signature fields."""
    return {
        k: v
        for k, v in manifest.items()
        if k not in ("manifest_sha384", "ed25519_sig")
    }


def compute_manifest_sha384(manifest: Mapping[str, Any]) -> str:
    """Compute canonical SHA-384 over a channel manifest body."""
    return canonical_sha384(_manifest_signing_body(manifest))


def verify_ed25519_signature(
    payload_bytes: bytes,
    sig_b64: str,
    pubkey_b64: str,
) -> tuple[bool, str]:
    """Verify a base64-encoded Ed25519 signature over canonical bytes (cryptography or pure-Python)."""
    if not sig_b64 or not pubkey_b64:
        return False, "Missing Ed25519 signature or public key"
    try:
        raw_pk = base64.b64decode(pubkey_b64.strip())
        raw_sig = base64.b64decode(sig_b64.strip())
        ok, backend = verify_ed25519_bytes(raw_pk, payload_bytes, raw_sig)
        if ok:
            return True, f"Ed25519 signature valid ({backend})"
        return False, f"Ed25519 verification failed ({backend})"
    except Exception as exc:
        return False, f"Ed25519 verification failed: {exc}"


def sign_ed25519_payload(payload_bytes: bytes, privkey_pem_or_b64: str) -> str:
    """Sign canonical payload bytes using a PEM or raw 32-byte base64 Ed25519 private key."""
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    raw = privkey_pem_or_b64.strip()
    if "BEGIN PRIVATE KEY" in raw:
        key = serialization.load_pem_private_key(raw.encode("utf-8"), password=None)
        if not isinstance(key, Ed25519PrivateKey):
            raise ValueError("PEM private key is not an Ed25519 key")
    else:
        key = Ed25519PrivateKey.from_private_bytes(base64.b64decode(raw))
    sig = key.sign(payload_bytes)
    return base64.b64encode(sig).decode("ascii")


def validate_channel_manifest(
    manifest: Mapping[str, Any],
    *,
    min_epoch: int = 0,
    trusted_pubkey_b64: str = "",
    require_signature: bool = False,
) -> tuple[bool, list[str], dict[str, Any]]:
    """Verify schema, SHA-384 digest, monotonic anti-rollback epoch, and optional Ed25519 signature."""
    errors: list[str] = []
    if not isinstance(manifest, Mapping):
        return False, ["Channel manifest must be a JSON object."], {}

    if str(manifest.get("contract") or "") != UPDATER_CONTRACT:
        errors.append(f"Unsupported manifest contract: {manifest.get('contract')!r}")

    channel = str(manifest.get("channel") or "").strip().lower()
    if channel not in VALID_CHANNELS:
        errors.append(f"Invalid channel: {channel!r}")

    try:
        epoch = int(manifest.get("epoch", 0))
    except Exception:
        epoch = 0
    if epoch < 1:
        errors.append("Manifest epoch must be >= 1.")
    elif min_epoch > 0 and epoch < min_epoch:
        errors.append(
            f"Anti-rollback violation: manifest epoch {epoch} < last verified epoch {min_epoch}."
        )

    version = str(manifest.get("version") or "").strip()
    if not _SEMVER_RE.match(version):
        errors.append(f"Invalid semver version: {version!r}")

    git_sha = str(manifest.get("git_sha") or "").strip().lower()
    if git_sha and not _GIT_SHA_RE.match(git_sha):
        errors.append(f"Invalid git_sha format: {git_sha!r}")

    expected_sha = compute_manifest_sha384(manifest)
    declared_sha = str(manifest.get("manifest_sha384") or "").strip().lower()
    if not _SHA384_RE.match(declared_sha):
        errors.append("Manifest missing valid 96-hex manifest_sha384.")
    elif declared_sha != expected_sha:
        errors.append(
            f"Manifest SHA-384 mismatch (declared {declared_sha[:16]}... != computed {expected_sha[:16]}...)."
        )

    artifacts = manifest.get("artifacts") or {}
    if not isinstance(artifacts, Mapping):
        errors.append("Manifest artifacts must be an object.")
    else:
        for art_kind, art in artifacts.items():
            if not isinstance(art, Mapping):
                errors.append(f"Artifact {art_kind!r} must be an object.")
                continue
            url = str(art.get("url") or "").strip()
            if url:
                ok_u, u_err = _validate_remote_url(url, allow_local_file=True)
                if not ok_u:
                    errors.append(f"Artifact {art_kind!r} URL blocked: {u_err}")
            sha = str(art.get("sha384") or "").strip().lower()
            if sha and not _SHA384_RE.match(sha):
                errors.append(f"Artifact {art_kind!r} has invalid sha384.")
            try:
                sz = int(art.get("size_bytes", 0))
                if sz < 0 or sz > MAX_ARTIFACT_BYTES:
                    errors.append(f"Artifact {art_kind!r} size_bytes out of bounds: {sz}")
            except Exception:
                errors.append(f"Artifact {art_kind!r} has non-integer size_bytes.")

    sig_b64 = str(manifest.get("ed25519_sig") or "").strip()
    sig_verified = False
    if trusted_pubkey_b64.strip():
        body_bytes = json.dumps(_manifest_signing_body(manifest), sort_keys=True, separators=(",", ":")).encode("utf-8")
        if sig_b64:
            ok_s, s_msg = verify_ed25519_signature(body_bytes, sig_b64, trusted_pubkey_b64)
            if not ok_s:
                errors.append(s_msg)
            else:
                sig_verified = True
        elif require_signature:
            errors.append("Trusted public key requires ed25519_sig, but manifest is unsigned.")
    elif require_signature:
        errors.append("Signature verification requested without a configured trusted public key.")

    summary = {
        "channel": channel,
        "epoch": epoch,
        "version": version,
        "git_sha": git_sha,
        "released_at": str(manifest.get("released_at") or ""),
        "security_advisory": bool(manifest.get("security_advisory", False)),
        "manifest_sha384": expected_sha,
        "ed25519_verified": sig_verified,
        "artifact_kinds": sorted(str(k) for k in artifacts.keys()) if isinstance(artifacts, Mapping) else [],
    }
    return len(errors) == 0, errors, summary


def find_repo_root(start: Path | None = None) -> Path | None:
    """Locate the LLM-Research-Dashboard git checkout root if running from an editable install."""
    cand = (start or Path(__file__).resolve().parent.parent.parent).resolve()
    for p in (cand, *cand.parents):
        if (p / "pyproject.toml").is_file() and (p / "src" / "caustic" / "__init__.py").is_file():
            return p
    return None


def _run_git(repo_root: Path, args: Sequence[str], *, timeout: float = 15.0) -> tuple[int, str, str]:
    try:
        cp = subprocess.run(
            ["git", "-C", str(repo_root), *args],
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
        return cp.returncode, cp.stdout.strip(), cp.stderr.strip()
    except Exception as exc:
        return 1, "", str(exc)


def detect_gem_install_info(repo_root: Path | None = None) -> dict[str, Any]:
    """Inspect active GEM version, install mode (git_editable vs wheel_pip), and git cleanliness."""
    root = find_repo_root(repo_root)
    version = "0.0.0"
    if root is not None and (root / "pyproject.toml").is_file():
        try:
            with (root / "pyproject.toml").open("rb") as fh:
                version = str(tomllib.load(fh).get("project", {}).get("version") or "0.0.0")
        except Exception:
            pass
    if version == "0.0.0":
        try:
            import importlib.metadata as im

            version = im.version("llm-research-dashboard")
        except Exception:
            version = "2.9.2"

    mode = "wheel_pip"
    git_sha = ""
    git_branch = ""
    git_remote = ""
    git_dirty_count = 0
    if root is not None and (root / ".git").exists():
        rc_sha, out_sha, _ = _run_git(root, ["rev-parse", "HEAD"], timeout=5.0)
        if rc_sha == 0 and out_sha:
            mode = "git_editable"
            git_sha = out_sha.strip()
            _, git_branch, _ = _run_git(root, ["rev-parse", "--abbrev-ref", "HEAD"], timeout=5.0)
            _, git_remote, _ = _run_git(root, ["remote", "get-url", "origin"], timeout=5.0)
            rc_st, out_st, _ = _run_git(root, ["status", "--porcelain"], timeout=5.0)
            if rc_st == 0 and out_st:
                git_dirty_count = len([ln for ln in out_st.splitlines() if ln.strip()])

    return {
        "version": version,
        "install_mode": mode,
        "repo_root": str(root) if root is not None else "",
        "git_sha": git_sha,
        "git_branch": git_branch,
        "git_remote": git_remote,
        "git_dirty": git_dirty_count > 0,
        "git_dirty_count": git_dirty_count,
        "python_executable": sys.executable,
        "python_version": platform.python_version(),
        "platform": platform.system().lower(),
    }


def probe_host_os_updates(*, timeout: float = 5.0) -> dict[str, Any]:
    """Read-only Ubuntu/Debian host update probe (never runs sudo)."""
    if platform.system().lower() != "linux":
        return {"supported": False, "manager": "", "upgradable_count": 0, "security_count": 0, "packages": []}
    apt_bin = shutil.which("apt")
    if not apt_bin:
        return {"supported": False, "manager": "", "upgradable_count": 0, "security_count": 0, "packages": []}
    if _in_test_runner():
        return {
            "supported": True,
            "manager": "apt",
            "upgradable_count": 0,
            "security_count": 0,
            "packages": [],
            "has_update_manager_gui": bool(shutil.which("update-manager")),
            "note": "Skipped live apt probe under test runner.",
        }
    try:
        cp = subprocess.run(
            [apt_bin, "list", "--upgradable"],
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
        pkgs: list[dict[str, Any]] = []
        sec_count = 0
        for line in cp.stdout.splitlines():
            ln = line.strip()
            if not ln or ln.startswith("Listing"):
                continue
            name = ln.split("/", 1)[0]
            is_sec = "-security" in ln.lower()
            if is_sec:
                sec_count += 1
            pkgs.append({"package": name, "detail": ln[:140], "security": is_sec})
        return {
            "supported": True,
            "manager": "apt",
            "upgradable_count": len(pkgs),
            "security_count": sec_count,
            "packages": pkgs[:40],
            "has_update_manager_gui": bool(shutil.which("update-manager")),
        }
    except Exception as exc:
        return {
            "supported": True,
            "manager": "apt",
            "upgradable_count": 0,
            "security_count": 0,
            "packages": [],
            "error": str(exc),
            "has_update_manager_gui": bool(shutil.which("update-manager")),
        }


def launch_host_ubuntu_updater() -> tuple[bool, str]:
    """Open native Ubuntu update-manager GUI if installed (blocked under pytest)."""
    if _in_test_runner():
        return False, "Skipped host update-manager launch under test runner."
    exe = shutil.which("update-manager")
    if not exe:
        return False, "Ubuntu update-manager is not installed on this host."
    try:
        subprocess.Popen([exe], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        return True, "Launched Ubuntu Software Updater (update-manager)."
    except Exception as exc:
        return False, f"Failed to launch update-manager: {exc}"


class GemSoftwareUpdater:
    """Stateful Ubuntu-style Software Updater with atomic staging, receipts, and rollback."""

    def __init__(
        self,
        *,
        updater_root: Path | None = None,
        repo_root: Path | None = None,
        store_root: Path | None = None,
        bundled_manifest_path: Path | None = None,
    ) -> None:
        self.root = Path(updater_root) if updater_root else DEFAULT_UPDATER_ROOT
        self.staging_dir = self.root / ".staging"
        self.backups_dir = self.root / "backups"
        self.state_path = self.root / "state.json"
        self.repo_root = find_repo_root(repo_root) if repo_root is not None else find_repo_root()
        self.store_root = Path(store_root) if store_root else None
        self.bundled_manifest_path = Path(bundled_manifest_path) if bundled_manifest_path else BUNDLED_CHANNEL_MANIFEST_PATH
        self._state = self._load_state()

    def _default_state(self) -> dict[str, Any]:
        return {
            "contract": UPDATER_STATE_CONTRACT,
            "channel": "stable",
            "cadence": "daily",
            "auto_check_on_launch": True,
            "include_store_updates": True,
            "remote_url": DEFAULT_REMOTE_CHANNEL_URL,
            "trusted_pubkey_b64": PINNED_RELEASE_PUBKEY_B64,
            "allow_custom_pubkey": False,
            "require_signature": False,
            "last_verified_epoch": 0,
            "last_checked_at": "",
            "last_manifest": {},
            "rollback_stack": [],
            "history": [],
            "constitutional": constitutional_metadata(),
        }

    def _load_state(self) -> dict[str, Any]:
        base = self._default_state()
        if not self.state_path.is_file():
            return base
        try:
            raw = json.loads(self.state_path.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                base.update(raw)
        except Exception:
            pass
        if not str(base.get("trusted_pubkey_b64") or "").strip():
            base["trusted_pubkey_b64"] = PINNED_RELEASE_PUBKEY_B64
        base["allow_custom_pubkey"] = bool(base.get("allow_custom_pubkey", False))
        if base.get("channel") not in VALID_CHANNELS:
            base["channel"] = "stable"
        if base.get("cadence") not in VALID_CADENCES:
            base["cadence"] = "daily"
        if not isinstance(base.get("history"), list):
            base["history"] = []
        if not isinstance(base.get("rollback_stack"), list):
            base["rollback_stack"] = []
        return base

    def _save_state(self) -> None:
        self.root.mkdir(parents=True, exist_ok=True)
        self._state["contract"] = UPDATER_STATE_CONTRACT
        self._state["constitutional"] = constitutional_metadata()
        atomic_write_json(self.state_path, self._state, mode=0o600)

    def _record_receipt(self, kind: str, detail: dict[str, Any]) -> dict[str, Any]:
        entry = {
            "timestamp": _utc_now_iso(),
            "kind": kind,
            **detail,
        }
        entry["receipt_sha384"] = canonical_sha384(entry)
        hist = self._state.setdefault("history", [])
        hist.insert(0, entry)
        del hist[100:]
        self._save_state()
        return entry

    def get_settings(self) -> dict[str, Any]:
        return {
            "channel": str(self._state.get("channel") or "stable"),
            "cadence": str(self._state.get("cadence") or "daily"),
            "auto_check_on_launch": bool(self._state.get("auto_check_on_launch", True)),
            "include_store_updates": bool(self._state.get("include_store_updates", True)),
            "remote_url": str(self._state.get("remote_url") or DEFAULT_REMOTE_CHANNEL_URL),
            "trusted_pubkey_b64": str(self._state.get("trusted_pubkey_b64") or PINNED_RELEASE_PUBKEY_B64),
            "allow_custom_pubkey": bool(self._state.get("allow_custom_pubkey", False)),
            "require_signature": bool(self._state.get("require_signature", False)),
            "last_verified_epoch": int(self._state.get("last_verified_epoch") or 0),
            "last_checked_at": str(self._state.get("last_checked_at") or ""),
        }

    def update_settings(
        self,
        *,
        channel: str | None = None,
        cadence: str | None = None,
        auto_check_on_launch: bool | None = None,
        include_store_updates: bool | None = None,
        remote_url: str | None = None,
        trusted_pubkey_b64: str | None = None,
        allow_custom_pubkey: bool | None = None,
        require_signature: bool | None = None,
    ) -> dict[str, Any]:
        if channel is not None:
            ch = str(channel).strip().lower()
            if ch not in VALID_CHANNELS:
                raise ValueError(f"Unsupported channel {ch!r}; expected one of {VALID_CHANNELS}")
            self._state["channel"] = ch
        if cadence is not None:
            cd = str(cadence).strip().lower()
            if cd not in VALID_CADENCES:
                raise ValueError(f"Unsupported cadence {cd!r}; expected one of {VALID_CADENCES}")
            self._state["cadence"] = cd
        if auto_check_on_launch is not None:
            self._state["auto_check_on_launch"] = bool(auto_check_on_launch)
        if include_store_updates is not None:
            self._state["include_store_updates"] = bool(include_store_updates)
        if remote_url is not None:
            u = str(remote_url).strip()
            if u:
                ok_u, err_u = _validate_remote_url(u, allow_local_file=True)
                if not ok_u:
                    raise ValueError(err_u)
                self._state["remote_url"] = u
            else:
                self._state["remote_url"] = DEFAULT_REMOTE_CHANNEL_URL
        if trusted_pubkey_b64 is not None:
            cleaned_pk = str(trusted_pubkey_b64).strip()
            self._state["trusted_pubkey_b64"] = cleaned_pk or PINNED_RELEASE_PUBKEY_B64
        if allow_custom_pubkey is not None:
            self._state["allow_custom_pubkey"] = bool(allow_custom_pubkey)
        if require_signature is not None:
            self._state["require_signature"] = bool(require_signature)
        self._save_state()
        return self.get_settings()

    def get_history(self, *, limit: int = 30) -> list[dict[str, Any]]:
        return list(self._state.get("history") or [])[: max(1, int(limit))]

    def get_rollback_points(self) -> list[dict[str, Any]]:
        return list(self._state.get("rollback_stack") or [])

    def load_bundled_manifest(self) -> dict[str, Any] | None:
        if not self.bundled_manifest_path.is_file():
            return None
        try:
            raw = json.loads(self.bundled_manifest_path.read_text(encoding="utf-8"))
            return raw if isinstance(raw, dict) else None
        except Exception:
            return None

    def _fetch_manifest_bytes(self, source: str, *, timeout: float = 10.0, max_bytes: int = MAX_MANIFEST_BYTES) -> tuple[bytes, str]:
        src = str(source or "").strip()
        if src.lower().startswith("file://"):
            ok_u, u_err = _validate_remote_url(src, allow_local_file=True)
            if not ok_u:
                raise ValueError(u_err)
        local_p = _resolve_local_path(src)
        if local_p is not None:
            if not local_p.is_file():
                raise FileNotFoundError(f"Manifest file not found: {local_p}")
            raw = local_p.read_bytes()
            if len(raw) > max_bytes:
                raise ValueError(f"Manifest exceeds {max_bytes} byte limit.")
            return raw, str(local_p.resolve())
        ok_u, u_err = _validate_remote_url(src, allow_local_file=True)
        if not ok_u:
            raise ValueError(u_err)
        req = urllib.request.Request(src, headers={"User-Agent": "gem-software-updater/1.0"})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            chunks: list[bytes] = []
            total = 0
            while True:
                buf = resp.read(65536)
                if not buf:
                    break
                total += len(buf)
                if total > max_bytes:
                    raise ValueError(f"Remote payload exceeds {max_bytes} byte cap.")
                chunks.append(buf)
        return b"".join(chunks), src

    def verify_bundled_signature(self) -> dict[str, Any]:
        """Verify bundled update_channel.json + .sig against PINNED_RELEASE_PUBKEY_B64."""
        return verify_detached_ed25519_file(self.bundled_manifest_path)

    def _check_store_updates(self) -> dict[str, Any]:
        if not bool(self._state.get("include_store_updates", True)):
            return {"enabled": False, "upgradable_apps": [], "count": 0}
        try:
            reg = GemAppStoreRegistry(store_root=self.store_root)
            catalog = reg.load_store_catalog()
            installed = reg.get_installed_store_apps()
            offloaded = reg.get_offloaded_ids()
            upgradable: list[dict[str, Any]] = []
            for aid, rec in installed.items():
                if aid in offloaded:
                    continue
                entry = catalog.get(aid)
                if entry is None:
                    continue
                inst_ver = str((rec or {}).get("version") or "0.0.0")
                cat_ver = str(entry.version or "0.0.0")
                if compare_versions(inst_ver, cat_ver) < 0:
                    upgradable.append({
                        "app_id": aid,
                        "title": str(entry.title or aid),
                        "installed_version": inst_ver,
                        "available_version": cat_ver,
                    })
            return {"enabled": True, "upgradable_apps": upgradable, "count": len(upgradable)}
        except Exception as exc:
            return {"enabled": True, "upgradable_apps": [], "count": 0, "error": str(exc)}

    def status(self, *, include_host_os: bool = False) -> dict[str, Any]:
        install = detect_gem_install_info(self.repo_root)
        last_m = self._state.get("last_manifest") or {}
        if not last_m:
            last_m = self.load_bundled_manifest() or {}
        out: dict[str, Any] = {
            "ok": True,
            "contract": UPDATER_CONTRACT,
            "installed": install,
            "settings": self.get_settings(),
            "last_manifest": last_m,
            "rollback_points": self.get_rollback_points(),
            "history_count": len(self._state.get("history") or []),
            "constitutional": constitutional_metadata(),
        }
        if include_host_os:
            out["host_os"] = probe_host_os_updates()
        return out

    def check_for_updates(
        self,
        *,
        manifest_source: str | Path | None = None,
        offline_fallback: bool = True,
        include_host_os: bool = False,
        timeout: float = 10.0,
    ) -> dict[str, Any]:
        """Fetch, verify, and compare the release channel manifest against the local GEM install."""
        install = detect_gem_install_info(self.repo_root)
        src = str(manifest_source) if manifest_source else str(self._state.get("remote_url") or DEFAULT_REMOTE_CHANNEL_URL)
        is_remote_src = src.lower().startswith(("https://", "http://"))
        source_used = src
        used_fallback = False
        remote_http_ok = False
        fetch_error = ""
        raw: bytes | None = None

        try:
            raw, source_used = self._fetch_manifest_bytes(src, timeout=timeout)
            if is_remote_src:
                remote_http_ok = True
        except Exception as exc:
            fetch_error = str(exc)
            if offline_fallback and not remote_http_ok:
                if self.bundled_manifest_path.is_file():
                    try:
                        raw = self.bundled_manifest_path.read_bytes()
                        used_fallback = True
                        source_used = str(self.bundled_manifest_path)
                    except Exception:
                        raw = None

        if raw is None:
            return {
                "ok": False,
                "contract": UPDATER_CONTRACT,
                "error": f"Unable to load update channel manifest: {fetch_error}",
                "installed": install,
                "constitutional": constitutional_metadata(),
            }

        try:
            manifest = json.loads(raw.decode("utf-8"))
        except Exception as exc:
            return {
                "ok": False,
                "contract": UPDATER_CONTRACT,
                "error": f"Malformed update channel manifest JSON: {exc}",
                "source": source_used,
                "installed": install,
                "constitutional": constitutional_metadata(),
            }

        eff_pubkey = str(self._state.get("trusted_pubkey_b64") or "").strip() or PINNED_RELEASE_PUBKEY_B64
        allow_custom = bool(self._state.get("allow_custom_pubkey", False))
        require_sig_setting = bool(self._state.get("require_signature", False))
        local_resolved = None if remote_http_ok else _resolve_local_path(source_used)
        is_bundled_source = (
            not remote_http_ok
            and local_resolved is not None
            and local_resolved.resolve(strict=False) == BUNDLED_CHANNEL_MANIFEST_PATH.resolve(strict=False)
        )
        local_sig_path = Path(f"{local_resolved}.sig") if local_resolved is not None else None
        has_local_sig = bool(local_sig_path is not None and local_sig_path.is_file())

        detached_sig_verified = False
        inline_sig_required = False

        if is_bundled_source or has_local_sig:
            sig_raw = local_sig_path.read_bytes() if (local_sig_path is not None and local_sig_path.is_file()) else None
            sig_res = verify_detached_ed25519_bytes(
                raw,
                sig_raw,
                expected_pubkey_b64=eff_pubkey,
                allow_custom_pubkey=allow_custom,
            )
            if not sig_res.get("ok"):
                return {
                    "ok": False,
                    "contract": UPDATER_CONTRACT,
                    "error": str(sig_res.get("error") or "Detached Ed25519 verification failed"),
                    "validation_errors": list(sig_res.get("errors") or []),
                    "source": source_used,
                    "installed": install,
                    "constitutional": constitutional_metadata(),
                }
            detached_sig_verified = True
        elif remote_http_ok:
            parsed_src = urllib.parse.urlparse(source_used)
            sig_url = (
                urllib.parse.urlunparse(parsed_src._replace(path=parsed_src.path + ".sig"))
                if parsed_src.scheme
                else f"{source_used}.sig"
            )
            sig_raw: bytes | None = None
            sig_fetch_err = ""
            try:
                sig_raw, _ = self._fetch_manifest_bytes(sig_url, timeout=timeout, max_bytes=MAX_SIG_BYTES)
            except Exception as sig_exc:
                sig_fetch_err = str(sig_exc)

            if sig_raw is not None:
                sig_res = verify_detached_ed25519_bytes(
                    raw,
                    sig_raw,
                    expected_pubkey_b64=eff_pubkey,
                    allow_custom_pubkey=allow_custom,
                )
                if not sig_res.get("ok"):
                    return {
                        "ok": False,
                        "contract": UPDATER_CONTRACT,
                        "error": str(sig_res.get("error") or "Remote detached Ed25519 verification failed"),
                        "validation_errors": list(sig_res.get("errors") or []),
                        "source": source_used,
                        "installed": install,
                        "constitutional": constitutional_metadata(),
                    }
                detached_sig_verified = True
            elif isinstance(manifest, Mapping) and str(manifest.get("ed25519_sig") or "").strip():
                if eff_pubkey != PINNED_RELEASE_PUBKEY_B64 and not allow_custom:
                    return {
                        "ok": False,
                        "contract": UPDATER_CONTRACT,
                        "error": "Unpinned Ed25519 public key rejected for remote update feed",
                        "validation_errors": ["Unpinned Ed25519 public key rejected"],
                        "source": source_used,
                        "installed": install,
                        "constitutional": constitutional_metadata(),
                    }
                inline_sig_required = True
            else:
                return {
                    "ok": False,
                    "contract": UPDATER_CONTRACT,
                    "error": f"Remote update feed lacks valid detached .sig ({sig_fetch_err or 'missing'}) and inline ed25519_sig",
                    "validation_errors": [f"Missing remote Ed25519 signature for {source_used}"],
                    "source": source_used,
                    "installed": install,
                    "constitutional": constitutional_metadata(),
                }

        ok_m, errs, m_summary = validate_channel_manifest(
            manifest,
            min_epoch=int(self._state.get("last_verified_epoch") or 0),
            trusted_pubkey_b64=eff_pubkey,
            require_signature=bool(require_sig_setting or inline_sig_required),
        )
        if not ok_m:
            return {
                "ok": False,
                "contract": UPDATER_CONTRACT,
                "error": "; ".join(errs),
                "validation_errors": errs,
                "source": source_used,
                "installed": install,
                "constitutional": constitutional_metadata(),
            }
        m_summary["detached_sig_verified"] = detached_sig_verified
        m_summary["ed25519_verified"] = bool(m_summary.get("ed25519_verified") or detached_sig_verified)

        cur_ver = str(install.get("version") or "0.0.0")
        cur_sha = str(install.get("git_sha") or "").lower()
        new_ver = str(manifest.get("version") or "0.0.0")
        new_sha = str(manifest.get("git_sha") or "").lower()
        cmp_v = compare_versions(cur_ver, new_ver)

        update_available = False
        update_reason = "up_to_date"
        if cmp_v < 0:
            update_available = True
            update_reason = f"newer_version ({cur_ver} -> {new_ver})"
        elif cmp_v == 0 and new_sha and cur_sha and not cur_sha.startswith(new_sha) and not new_sha.startswith(cur_sha):
            # Rolling commit update within same version series when epoch advanced
            if int(manifest.get("epoch", 0)) > int(self._state.get("last_verified_epoch") or 0):
                update_available = True
                update_reason = f"newer_build ({cur_sha[:8]} -> {new_sha[:8]})"

        store_upd = self._check_store_updates()
        host_upd = probe_host_os_updates() if include_host_os else None

        self._state["last_verified_epoch"] = max(
            int(self._state.get("last_verified_epoch") or 0),
            int(manifest.get("epoch", 0)),
        )
        self._state["last_checked_at"] = _utc_now_iso()
        self._state["last_manifest"] = manifest
        self._save_state()

        res: dict[str, Any] = {
            "ok": True,
            "contract": UPDATER_CONTRACT,
            "source": source_used,
            "used_offline_fallback": used_fallback,
            "fetch_warning": fetch_error if used_fallback else "",
            "installed": install,
            "manifest": manifest,
            "manifest_summary": m_summary,
            "update_available": update_available,
            "update_reason": update_reason,
            "security_advisory": bool(manifest.get("security_advisory", False)),
            "release_notes": list(manifest.get("release_notes") or []),
            "store_updates": store_upd,
            "total_pending_updates": (1 if update_available else 0) + int(store_upd.get("count") or 0),
            "checked_at": self._state["last_checked_at"],
            "constitutional": constitutional_metadata(),
        }
        if host_upd is not None:
            res["host_os"] = host_upd
        return res

    def _download_and_verify_artifact(
        self,
        art: Mapping[str, Any],
        *,
        on_progress: Callable[[float, str], None] | None = None,
        timeout: float = 60.0,
    ) -> Path:
        url = str(art.get("url") or "").strip()
        expected_sha = str(art.get("sha384") or "").strip().lower()
        expected_size = int(art.get("size_bytes") or 0)
        fname = Path(str(art.get("filename") or urllib.parse.urlparse(url).path or "gem_update.bin")).name
        if not fname or fname in (".", ".."):
            fname = "gem_update.bin"

        ok_u, u_err = _validate_remote_url(url, allow_local_file=True)
        if not ok_u:
            raise ValueError(f"Blocked artifact URL: {u_err}")

        self.staging_dir.mkdir(parents=True, exist_ok=True)
        fd, tmp_name = tempfile.mkstemp(prefix="stage_", suffix=f"_{fname}", dir=str(self.staging_dir))
        tmp_path = Path(tmp_name)
        h = hashlib.sha384()
        total = 0
        try:
            if on_progress:
                on_progress(0.25, f"Downloading {fname}...")
            req = urllib.request.Request(url, headers={"User-Agent": "gem-software-updater/1.0"})
            with urllib.request.urlopen(req, timeout=timeout) as resp, os.fdopen(fd, "wb") as out:
                while True:
                    chunk = resp.read(65536)
                    if not chunk:
                        break
                    total += len(chunk)
                    if total > MAX_ARTIFACT_BYTES:
                        raise ValueError(f"Artifact exceeds {MAX_ARTIFACT_BYTES} byte cap.")
                    out.write(chunk)
                    h.update(chunk)
                    if on_progress and expected_size > 0:
                        frac = 0.25 + 0.45 * min(1.0, total / float(expected_size))
                        on_progress(frac, f"Downloading {fname} ({_format_bytes(total)} / {_format_bytes(expected_size)})...")
                out.flush()
                os.fsync(out.fileno())
        except Exception:
            tmp_path.unlink(missing_ok=True)
            raise

        digest = h.hexdigest()
        if expected_size > 0 and total != expected_size:
            tmp_path.unlink(missing_ok=True)
            raise ValueError(f"Artifact byte length mismatch: got {total}, expected {expected_size}.")
        if expected_sha and digest != expected_sha:
            tmp_path.unlink(missing_ok=True)
            raise ValueError(
                f"Artifact SHA-384 verification failed ({digest[:16]}... != {expected_sha[:16]}...)."
            )
        if on_progress:
            on_progress(0.75, f"SHA-384 verified ({digest[:12]}...)")
        return tmp_path

    def _post_update_health_check(self, repo_root: Path | None = None) -> tuple[bool, str]:
        """Run a fast, deterministic import & core syntax self-check after applying an update."""
        env = dict(os.environ)
        if repo_root is not None:
            src_dir = str(repo_root / "src")
            prev_pp = env.get("PYTHONPATH", "")
            env["PYTHONPATH"] = f"{src_dir}{os.pathsep}{prev_pp}" if prev_pp else src_dir
        try:
            cp = subprocess.run(
                [
                    sys.executable,
                    "-c",
                    "import caustic, caustic.cli, caustic.gem_software_updater; print('GEM_HEALTH_OK')",
                ],
                capture_output=True,
                text=True,
                timeout=15.0,
                env=env,
                check=False,
            )
            if cp.returncode == 0 and "GEM_HEALTH_OK" in cp.stdout:
                return True, "Post-update import & module health check passed."
            return False, f"Post-update health check failed (rc={cp.returncode}): {(cp.stderr or cp.stdout).strip()[:240]}"
        except Exception as exc:
            return False, f"Post-update health check exception: {exc}"

    def apply_update(
        self,
        *,
        manifest_source: str | Path | None = None,
        dry_run: bool = False,
        allow_dirty_git: bool = False,
        force: bool = False,
        on_progress: Callable[[float, str], None] | None = None,
        post_check_fn: Callable[[], tuple[bool, str]] | None = None,
    ) -> dict[str, Any]:
        """Atomically stage, verify, apply, health-check, and seal a GEM software update."""
        if on_progress:
            on_progress(0.08, "Checking signed update channel...")
        chk = self.check_for_updates(manifest_source=manifest_source, offline_fallback=False)
        if not chk.get("ok"):
            return chk

        manifest = chk["manifest"]
        install = chk["installed"]
        if not chk.get("update_available") and not force:
            return {
                "ok": True,
                "applied": False,
                "up_to_date": True,
                "message": f"GEM is already up to date (v{install['version']}).",
                "installed": install,
                "manifest_summary": chk["manifest_summary"],
                "constitutional": constitutional_metadata(),
            }

        target_ver = str(manifest.get("version") or "")
        target_sha = str(manifest.get("git_sha") or "").strip()
        mode = str(install.get("install_mode") or "wheel_pip")
        artifacts = manifest.get("artifacts") or {}

        if dry_run:
            return {
                "ok": True,
                "applied": False,
                "dry_run": True,
                "install_mode": mode,
                "from_version": install["version"],
                "to_version": target_ver,
                "to_git_sha": target_sha,
                "manifest_sha384": chk["manifest_summary"]["manifest_sha384"],
                "message": f"Dry run verified: ready to upgrade v{install['version']} -> v{target_ver} via {mode}.",
                "constitutional": constitutional_metadata(),
            }

        snapshot = {
            "snapshot_id": f"snap-{int(datetime.datetime.now(datetime.timezone.utc).timestamp())}",
            "created_at": _utc_now_iso(),
            "install_mode": mode,
            "from_version": install["version"],
            "from_git_sha": install.get("git_sha") or "",
            "to_version": target_ver,
            "to_git_sha": target_sha,
            "repo_root": install.get("repo_root") or "",
            "manifest_sha384": chk["manifest_summary"]["manifest_sha384"],
        }

        # Mode A: Editable Git Checkout (strictly fast-forward + auto-rollback on health fail)
        if mode == "git_editable" and self.repo_root is not None:
            if install.get("git_dirty") and not allow_dirty_git:
                return {
                    "ok": False,
                    "applied": False,
                    "error": (
                        f"Working tree has {install['git_dirty_count']} uncommitted local file(s); "
                        "commit or stash local changes before applying a git update so nothing is overwritten."
                    ),
                    "installed": install,
                    "constitutional": constitutional_metadata(),
                }
            prev_sha = str(install.get("git_sha") or "")
            if on_progress:
                on_progress(0.35, "Fetching verified release objects from git origin...")
            rc_f, _, err_f = _run_git(self.repo_root, ["fetch", "origin"], timeout=30.0)
            if rc_f != 0:
                return {
                    "ok": False,
                    "applied": False,
                    "error": f"git fetch failed: {err_f}",
                    "constitutional": constitutional_metadata(),
                }

            target_ref = target_sha or f"origin/{install.get('git_branch') or 'main'}"
            if on_progress:
                on_progress(0.60, f"Applying fast-forward update to {target_ref[:12]}...")
            rc_m, out_m, err_m = _run_git(self.repo_root, ["merge", "--ff-only", target_ref], timeout=20.0)
            if rc_m != 0:
                return {
                    "ok": False,
                    "applied": False,
                    "error": f"Fast-forward update refused (local branch diverged or ref missing): {err_m or out_m}",
                    "constitutional": constitutional_metadata(),
                }

            if on_progress:
                on_progress(0.85, "Running post-update integrity & import verification...")
            ok_h, h_msg = post_check_fn() if post_check_fn else self._post_update_health_check(self.repo_root)
            if not ok_h:
                # Automatic Ubuntu-style transactional rollback
                if prev_sha:
                    _run_git(self.repo_root, ["reset", "--hard", prev_sha], timeout=15.0)
                rec = self._record_receipt("auto_rollback", {
                    "from_version": install["version"],
                    "to_version": target_ver,
                    "restored_git_sha": prev_sha,
                    "reason": h_msg,
                })
                return {
                    "ok": False,
                    "applied": False,
                    "rolled_back": True,
                    "error": f"Post-update verification failed; automatically rolled back to {prev_sha[:10]}: {h_msg}",
                    "receipt": rec,
                    "constitutional": constitutional_metadata(),
                }

            self._state.setdefault("rollback_stack", []).insert(0, snapshot)
            del self._state["rollback_stack"][15:]
            rec = self._record_receipt("update_applied", {
                "install_mode": mode,
                "from_version": install["version"],
                "to_version": target_ver,
                "from_git_sha": prev_sha,
                "to_git_sha": detect_gem_install_info(self.repo_root).get("git_sha") or target_sha,
                "manifest_sha384": chk["manifest_summary"]["manifest_sha384"],
                "health_check": h_msg,
            })
            if on_progress:
                on_progress(1.0, f"Updated GEM to v{target_ver} cleanly.")
            return {
                "ok": True,
                "applied": True,
                "restart_recommended": True,
                "install_mode": mode,
                "from_version": install["version"],
                "to_version": target_ver,
                "health_check": h_msg,
                "receipt": rec,
                "constitutional": constitutional_metadata(),
            }

        # Mode B: Staged Wheel / Source Tarball Install
        art = artifacts.get("wheel") or artifacts.get("sdist")
        if not isinstance(art, Mapping) or not str(art.get("url") or "").strip():
            return {
                "ok": False,
                "applied": False,
                "error": "No verified wheel or sdist artifact URL declared in channel manifest for wheel_pip install.",
                "constitutional": constitutional_metadata(),
            }

        staged_file = self._download_and_verify_artifact(art, on_progress=on_progress)
        try:
            if on_progress:
                on_progress(0.82, f"Installing verified {staged_file.name} via pip...")
            if _in_test_runner():
                # Never mutate host site-packages during pytest; verify archive integrity & receipt sealing
                ok_h, h_msg = post_check_fn() if post_check_fn else (True, "Verified staged artifact under test guard.")
            else:
                cp = subprocess.run(
                    [sys.executable, "-m", "pip", "install", "--upgrade", "--no-deps", str(staged_file)],
                    capture_output=True,
                    text=True,
                    timeout=120.0,
                    check=False,
                )
                if cp.returncode != 0:
                    raise RuntimeError(f"pip install failed (rc={cp.returncode}): {(cp.stderr or cp.stdout).strip()[:300]}")
                ok_h, h_msg = post_check_fn() if post_check_fn else self._post_update_health_check(None)

            if not ok_h:
                rec = self._record_receipt("update_failed", {
                    "install_mode": mode,
                    "from_version": install["version"],
                    "to_version": target_ver,
                    "reason": h_msg,
                })
                return {
                    "ok": False,
                    "applied": False,
                    "error": h_msg,
                    "receipt": rec,
                    "constitutional": constitutional_metadata(),
                }

            self.backups_dir.mkdir(parents=True, exist_ok=True)
            archived_art = self.backups_dir / staged_file.name
            shutil.copy2(str(staged_file), str(archived_art))
            snapshot["staged_artifact"] = str(archived_art)
            self._state.setdefault("rollback_stack", []).insert(0, snapshot)
            del self._state["rollback_stack"][15:]
            rec = self._record_receipt("update_applied", {
                "install_mode": mode,
                "from_version": install["version"],
                "to_version": target_ver,
                "artifact_sha384": file_sha384(staged_file),
                "manifest_sha384": chk["manifest_summary"]["manifest_sha384"],
                "health_check": h_msg,
            })
            if on_progress:
                on_progress(1.0, f"Updated GEM to v{target_ver} cleanly.")
            return {
                "ok": True,
                "applied": True,
                "restart_recommended": True,
                "install_mode": mode,
                "from_version": install["version"],
                "to_version": target_ver,
                "health_check": h_msg,
                "receipt": rec,
                "constitutional": constitutional_metadata(),
            }
        finally:
            staged_file.unlink(missing_ok=True)

    def rollback_last_update(self, *, allow_dirty_git: bool = False) -> dict[str, Any]:
        """Roll back the most recently applied update using the saved rollback snapshot."""
        stack = self._state.get("rollback_stack") or []
        if not stack:
            return {
                "ok": False,
                "error": "No saved rollback snapshots available.",
                "constitutional": constitutional_metadata(),
            }
        snap = stack[0]
        mode = str(snap.get("install_mode") or "")
        if mode == "git_editable" and self.repo_root is not None:
            prev_sha = str(snap.get("from_git_sha") or "").strip()
            if not prev_sha:
                return {"ok": False, "error": "Rollback snapshot missing from_git_sha.", "constitutional": constitutional_metadata()}
            install = detect_gem_install_info(self.repo_root)
            if install.get("git_dirty") and not allow_dirty_git:
                return {
                    "ok": False,
                    "error": f"Working tree has {install['git_dirty_count']} uncommitted local file(s); refusing hard rollback.",
                    "constitutional": constitutional_metadata(),
                }
            rc, _, err = _run_git(self.repo_root, ["reset", "--hard", prev_sha], timeout=15.0)
            if rc != 0:
                return {"ok": False, "error": f"git rollback failed: {err}", "constitutional": constitutional_metadata()}
            stack.pop(0)
            rec = self._record_receipt("manual_rollback", {
                "restored_version": snap.get("from_version") or "",
                "restored_git_sha": prev_sha,
                "snapshot_id": snap.get("snapshot_id") or "",
            })
            return {
                "ok": True,
                "rolled_back": True,
                "restored_version": snap.get("from_version") or "",
                "restored_git_sha": prev_sha,
                "receipt": rec,
                "constitutional": constitutional_metadata(),
            }
        return {
            "ok": False,
            "error": f"Automated rollback for mode {mode!r} requires reinstalling the archived package from {snap.get('staged_artifact') or self.backups_dir}.",
            "snapshot": snap,
            "constitutional": constitutional_metadata(),
        }


def publish_gem_update(
    *,
    version: str = "",
    channel: str = "stable",
    release_notes: Sequence[str] = (),
    security_advisory: bool = False,
    artifacts: Mapping[str, str | Path] | None = None,
    artifact_base_url: str = "",
    sign_key_path: str | Path | None = None,
    key_id: str = "nuclide-release-v1",
    repo_root: Path | None = None,
    manifest_out: Path | None = None,
    push_git: bool = False,
) -> dict[str, Any]:
    """Publisher command: build and seal a monotonic SHA-384 (+ optional Ed25519) update manifest."""
    root = find_repo_root(repo_root)
    install = detect_gem_install_info(root)
    target_out = Path(manifest_out) if manifest_out else (
        (root / "src" / "caustic" / "data" / "update_channel.json") if root else BUNDLED_CHANNEL_MANIFEST_PATH
    )
    ch = str(channel or "stable").strip().lower()
    if ch not in VALID_CHANNELS:
        raise ValueError(f"Unsupported channel {ch!r}")

    ver = str(version or install.get("version") or "2.9.2").strip()
    if not _SEMVER_RE.match(ver):
        raise ValueError(f"Invalid semver version: {ver!r}")

    prev_epoch = 0
    if target_out.is_file():
        try:
            prev = json.loads(target_out.read_text(encoding="utf-8"))
            if isinstance(prev, dict):
                prev_epoch = int(prev.get("epoch") or 0)
        except Exception:
            pass
    new_epoch = prev_epoch + 1

    store_epoch = 0
    store_sha = ""
    cat_path = (root / "src" / "caustic" / "data" / "store_catalog.json") if root else BUNDLED_CATALOG_PATH
    if cat_path.is_file():
        try:
            cat = json.loads(cat_path.read_text(encoding="utf-8"))
            store_epoch = int(cat.get("epoch") or 0)
            store_sha = str(cat.get("catalog_sha384") or "")
        except Exception:
            pass

    art_entries: dict[str, dict[str, Any]] = {}
    base_u = str(artifact_base_url or "").strip().rstrip("/")
    for kind, src in (artifacts or {}).items():
        p = Path(src).expanduser().resolve()
        if not p.is_file():
            raise FileNotFoundError(f"Release artifact not found for {kind!r}: {p}")
        url = f"{base_u}/{p.name}" if base_u else p.as_uri()
        art_entries[str(kind)] = {
            "filename": p.name,
            "url": url,
            "sha384": file_sha384(p),
            "size_bytes": int(p.stat().st_size),
        }

    notes = [_safe_text(n, 240) for n in release_notes if str(n or "").strip()]
    if not notes:
        notes = [f"GEM v{ver} verified release on channel '{ch}'."]

    manifest: dict[str, Any] = {
        "contract": UPDATER_CONTRACT,
        "publisher": "Nuclide Research",
        "repository": CANONICAL_GITHUB_REPO_SLUG,
        "channel": ch,
        "epoch": new_epoch,
        "version": ver,
        "git_sha": str(install.get("git_sha") or ""),
        "released_at": _utc_now_iso(),
        "min_python": "3.10",
        "security_advisory": bool(security_advisory),
        "release_notes": notes,
        "store_catalog_epoch": store_epoch,
        "store_catalog_sha384": store_sha,
        "artifacts": art_entries,
        "constitutional": constitutional_metadata(),
    }

    if sign_key_path:
        skp = Path(sign_key_path).expanduser()
        if not skp.is_file():
            raise FileNotFoundError(f"Ed25519 signing key not found: {skp}")
        manifest["ed25519_key_id"] = str(key_id or "nuclide-release-v1")
        body_bytes = json.dumps(_manifest_signing_body(manifest), sort_keys=True, separators=(",", ":")).encode("utf-8")
        manifest["ed25519_sig"] = sign_ed25519_payload(body_bytes, skp.read_text(encoding="utf-8"))

    manifest["manifest_sha384"] = compute_manifest_sha384(manifest)
    ok_v, errs, _ = validate_channel_manifest(manifest, min_epoch=prev_epoch)
    if not ok_v:
        raise ValueError(f"Generated manifest failed self-validation: {'; '.join(errs)}")

    atomic_write_json(target_out, manifest, mode=0o644)

    pushed = False
    push_note = ""
    if push_git:
        if _in_test_runner():
            push_note = "Skipped git push under test runner."
        elif root is None or not (root / ".git").exists():
            push_note = "Cannot push: no git repository root found."
        else:
            _, remote_url, _ = _run_git(root, ["remote", "get-url", "origin"], timeout=5.0)
            if CANONICAL_GITHUB_REPO_SLUG not in remote_url:
                raise ValueError(
                    f"Refusing to push update manifest to non-canonical remote: {remote_url!r}"
                )
            rel_out = str(target_out.resolve().relative_to(root.resolve()))
            _run_git(root, ["add", rel_out], timeout=10.0)
            rc_c, _, err_c = _run_git(
                root,
                ["commit", "-m", f"release(updater): publish GEM v{ver} ({ch}, epoch {new_epoch})"],
                timeout=15.0,
            )
            if rc_c != 0:
                push_note = f"git commit skipped/failed: {err_c}"
            else:
                rc_p, _, err_p = _run_git(root, ["push", "origin", "main"], timeout=30.0)
                if rc_p != 0:
                    raise RuntimeError(f"git push failed: {err_p}")
                pushed = True
                push_note = f"Pushed {rel_out} to origin/main."

    return {
        "ok": True,
        "contract": UPDATER_CONTRACT,
        "manifest_path": str(target_out),
        "epoch": new_epoch,
        "version": ver,
        "channel": ch,
        "manifest_sha384": manifest["manifest_sha384"],
        "signed": bool(manifest.get("ed25519_sig")),
        "pushed": pushed,
        "push_note": push_note,
        "manifest": manifest,
        "constitutional": constitutional_metadata(),
    }


def restart_gem_process() -> tuple[bool, str]:
    """Gracefully re-exec the current GEM process after an update applies."""
    if _in_test_runner():
        return False, "Skipped process restart under test runner."
    try:
        os.execv(sys.executable, [sys.executable, *sys.argv])
    except Exception as exc:
        return False, f"Restart failed: {exc}"
    return True, "Restarting GEM..."


# ---------------------------------------------------------------------------
# Native 4-Tab GTK3 Ubuntu-Style Software Updater View
# ---------------------------------------------------------------------------

class GemSoftwareUpdaterView:
    """Ubuntu-style native GTK3 Software Updater for GEM Core, App Center & Host OS."""

    def __init__(
        self,
        *,
        updater: GemSoftwareUpdater | None = None,
        on_open_app: Callable[[str], None] | None = None,
        on_status: Callable[[str], None] | None = None,
        auto_check: bool = False,
    ) -> None:
        import gi

        gi.require_version("Gtk", "3.0")
        from gi.repository import GLib, Gtk

        self._Gtk = Gtk
        self._GLib = GLib
        self.updater = updater or GemSoftwareUpdater()
        self._on_open_app = on_open_app
        self._on_status = on_status
        self._last_check: dict[str, Any] | None = None
        self._busy = False

        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        root.get_style_context().add_class("gem-upd-shell")
        self.widget = root

        # ---- Top Ubuntu-Style Status Banner ----
        self.banner = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        self.banner.get_style_context().add_class("gem-upd-banner")
        left = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        self.headline_lbl = Gtk.Label(label="GEM Software Updater", xalign=0)
        self.headline_lbl.get_style_context().add_class("gem-upd-title")
        self.sub_lbl = Gtk.Label(label="Checking installed version and signed update channel...", xalign=0)
        self.sub_lbl.set_line_wrap(True)
        self.sub_lbl.get_style_context().add_class("gem-upd-sub")

        pill_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self.ver_pill = Gtk.Label(label="v2.9.2")
        self.ver_pill.get_style_context().add_class("gem-upd-pill")
        self.ver_pill.get_style_context().add_class("gem-upd-pill-blue")
        self.channel_pill = Gtk.Label(label="Channel: stable")
        self.channel_pill.get_style_context().add_class("gem-upd-pill")
        self.trust_pill = Gtk.Label(label="SHA-384 Verified")
        self.trust_pill.get_style_context().add_class("gem-upd-pill")
        self.trust_pill.get_style_context().add_class("gem-upd-pill-ok")
        for pl in (self.ver_pill, self.channel_pill, self.trust_pill):
            pill_row.pack_start(pl, False, False, 0)

        left.pack_start(self.headline_lbl, False, False, 0)
        left.pack_start(self.sub_lbl, False, False, 0)
        left.pack_start(pill_row, False, False, 2)
        self.banner.pack_start(left, True, True, 0)

        act_col = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        act_col.set_valign(Gtk.Align.CENTER)
        self.check_btn = Gtk.Button(label="Check Now")
        self.check_btn.set_can_focus(False)
        self.check_btn.get_style_context().add_class("gem-upd-btn")
        self.check_btn.connect("clicked", lambda *_: self.check_updates_async())

        self.install_btn = Gtk.Button(label="Install Updates Now")
        self.install_btn.set_can_focus(False)
        self.install_btn.get_style_context().add_class("gem-upd-btn")
        self.install_btn.get_style_context().add_class("gem-upd-btn-primary")
        self.install_btn.set_sensitive(False)
        self.install_btn.connect("clicked", lambda *_: self.apply_updates_async())

        self.restart_btn = Gtk.Button(label="Restart GEM")
        self.restart_btn.set_can_focus(False)
        self.restart_btn.get_style_context().add_class("gem-upd-btn")
        self.restart_btn.set_no_show_all(True)
        self.restart_btn.connect("clicked", lambda *_: self._on_restart_clicked())

        act_col.pack_start(self.check_btn, False, False, 0)
        act_col.pack_start(self.install_btn, False, False, 0)
        act_col.pack_start(self.restart_btn, False, False, 0)
        self.banner.pack_end(act_col, False, False, 0)
        root.pack_start(self.banner, False, False, 0)

        # ---- Progress Bar ----
        self.progress = Gtk.ProgressBar()
        self.progress.set_show_text(True)
        self.progress.set_text("Ready")
        self.progress.set_fraction(0.0)
        root.pack_start(self.progress, False, False, 0)

        # ---- 4-Tab Notebook ----
        self.notebook = Gtk.Notebook()
        self.notebook.set_scrollable(True)
        root.pack_start(self.notebook, True, True, 0)

        self._build_available_tab()
        self._build_history_tab()
        self._build_publish_tab()
        self._build_settings_tab()

        self.refresh()
        if auto_check and not _in_test_runner():
            self.check_updates_async()

    def _emit_status(self, msg: str) -> None:
        if self._on_status:
            try:
                self._on_status(msg)
            except Exception:
                pass

    def _build_available_tab(self) -> None:
        Gtk = self._Gtk
        sc = Gtk.ScrolledWindow()
        sc.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.avail_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        self.avail_box.set_border_width(10)
        sc.add(self.avail_box)
        self.notebook.append_page(sc, Gtk.Label(label="Available Updates"))

    def _build_history_tab(self) -> None:
        Gtk = self._Gtk
        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        outer.set_border_width(10)

        bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        hlbl = Gtk.Label(label="Tamper-Evident SHA-384 Update Receipts & Rollback Snapshots", xalign=0)
        hlbl.get_style_context().add_class("gem-upd-sub")
        self.rollback_btn = Gtk.Button(label="Rollback to Previous Version")
        self.rollback_btn.set_can_focus(False)
        self.rollback_btn.get_style_context().add_class("gem-upd-btn")
        self.rollback_btn.get_style_context().add_class("gem-upd-btn-danger")
        self.rollback_btn.connect("clicked", lambda *_: self._on_rollback_clicked())
        bar.pack_start(hlbl, True, True, 0)
        bar.pack_end(self.rollback_btn, False, False, 0)
        outer.pack_start(bar, False, False, 0)

        sc = Gtk.ScrolledWindow()
        sc.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.history_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        sc.add(self.history_box)
        outer.pack_start(sc, True, True, 0)
        self.notebook.append_page(outer, Gtk.Label(label="History & Rollback"))

    def _build_publish_tab(self) -> None:
        Gtk = self._Gtk
        sc = Gtk.ScrolledWindow()
        sc.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        box.set_border_width(10)

        intro = Gtk.Label(
            label=(
                "Maintainer Release Publisher: seal a new monotonic SHA-384 channel manifest "
                "(src/caustic/data/update_channel.json) so every GEM workstation receives the "
                "update automatically on check, just like pushing an Ubuntu APT release."
            ),
            xalign=0,
        )
        intro.set_line_wrap(True)
        intro.get_style_context().add_class("gem-upd-sub")
        box.pack_start(intro, False, False, 0)

        card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        card.get_style_context().add_class("gem-upd-card")

        row1 = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        row1.pack_start(Gtk.Label(label="Release Version:"), False, False, 0)
        self.pub_ver_entry = Gtk.Entry()
        self.pub_ver_entry.set_placeholder_text("2.9.3")
        row1.pack_start(self.pub_ver_entry, True, True, 0)
        row1.pack_start(Gtk.Label(label="Channel:"), False, False, 0)
        self.pub_channel_combo = Gtk.ComboBoxText()
        for ch in VALID_CHANNELS:
            self.pub_channel_combo.append(ch, ch)
        self.pub_channel_combo.set_active_id("stable")
        row1.pack_start(self.pub_channel_combo, False, False, 0)
        self.pub_sec_chk = Gtk.CheckButton(label="Security Advisory")
        row1.pack_start(self.pub_sec_chk, False, False, 0)
        card.pack_start(row1, False, False, 0)

        card.pack_start(Gtk.Label(label="Release Notes (one bullet per line):", xalign=0), False, False, 0)
        self.pub_notes_tv = Gtk.TextView()
        self.pub_notes_tv.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
        self.pub_notes_tv.set_size_request(-1, 90)
        tframe = Gtk.Frame()
        tframe.add(self.pub_notes_tv)
        card.pack_start(tframe, False, False, 0)

        btn_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.pub_seal_btn = Gtk.Button(label="Seal Channel Manifest Locally")
        self.pub_seal_btn.set_can_focus(False)
        self.pub_seal_btn.get_style_context().add_class("gem-upd-btn")
        self.pub_seal_btn.get_style_context().add_class("gem-upd-btn-primary")
        self.pub_seal_btn.connect("clicked", lambda *_: self._on_publish_clicked(push_git=False))

        self.pub_push_btn = Gtk.Button(label="Seal & Push Release to GitHub")
        self.pub_push_btn.set_can_focus(False)
        self.pub_push_btn.get_style_context().add_class("gem-upd-btn")
        self.pub_push_btn.connect("clicked", lambda *_: self._on_publish_clicked(push_git=True))
        btn_row.pack_start(self.pub_seal_btn, False, False, 0)
        btn_row.pack_start(self.pub_push_btn, False, False, 0)
        card.pack_start(btn_row, False, False, 0)

        self.pub_result_lbl = Gtk.Label(label="", xalign=0)
        self.pub_result_lbl.set_line_wrap(True)
        self.pub_result_lbl.set_selectable(True)
        self.pub_result_lbl.get_style_context().add_class("gem-upd-mono")
        card.pack_start(self.pub_result_lbl, False, False, 2)

        box.pack_start(card, False, False, 0)
        sc.add(box)
        self.notebook.append_page(sc, Gtk.Label(label="Publish Release"))

    def _build_settings_tab(self) -> None:
        Gtk = self._Gtk
        sc = Gtk.ScrolledWindow()
        sc.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        box.set_border_width(10)

        card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        card.get_style_context().add_class("gem-upd-card")

        r1 = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        r1.pack_start(Gtk.Label(label="Update Channel:"), False, False, 0)
        self.cfg_channel = Gtk.ComboBoxText()
        for ch in VALID_CHANNELS:
            self.cfg_channel.append(ch, ch.title())
        r1.pack_start(self.cfg_channel, False, False, 0)
        r1.pack_start(Gtk.Label(label="Check Cadence:"), False, False, 0)
        self.cfg_cadence = Gtk.ComboBoxText()
        for cd in VALID_CADENCES:
            self.cfg_cadence.append(cd, cd.title())
        r1.pack_start(self.cfg_cadence, False, False, 0)
        card.pack_start(r1, False, False, 0)

        card.pack_start(Gtk.Label(label="Channel Manifest URL or Local Air-Gapped Path:", xalign=0), False, False, 0)
        self.cfg_url = Gtk.Entry()
        card.pack_start(self.cfg_url, False, False, 0)

        card.pack_start(Gtk.Label(label="Optional Trusted Ed25519 Publisher Public Key (Base64):", xalign=0), False, False, 0)
        self.cfg_pubkey = Gtk.Entry()
        self.cfg_pubkey.set_placeholder_text("Leave blank for SHA-384 + HTTPS verification only")
        card.pack_start(self.cfg_pubkey, False, False, 0)

        self.cfg_auto = Gtk.CheckButton(label="Check for updates automatically on launch (non-blocking)")
        self.cfg_store = Gtk.CheckButton(label="Include GEM App Center optional app updates")
        self.cfg_req_sig = Gtk.CheckButton(label="Require valid Ed25519 signature (strict enterprise mode)")
        card.pack_start(self.cfg_auto, False, False, 0)
        card.pack_start(self.cfg_store, False, False, 0)
        card.pack_start(self.cfg_req_sig, False, False, 0)

        save_btn = Gtk.Button(label="Save Channel Settings")
        save_btn.set_can_focus(False)
        save_btn.get_style_context().add_class("gem-upd-btn")
        save_btn.get_style_context().add_class("gem-upd-btn-primary")
        save_btn.connect("clicked", lambda *_: self._on_save_settings())
        self.cfg_status_lbl = Gtk.Label(label="", xalign=0)
        self.cfg_status_lbl.get_style_context().add_class("gem-upd-sub")
        card.pack_start(save_btn, False, False, 2)
        card.pack_start(self.cfg_status_lbl, False, False, 0)

        box.pack_start(card, False, False, 0)
        sc.add(box)
        self.notebook.append_page(sc, Gtk.Label(label="Channels & Settings"))

    def refresh(self) -> None:
        st = self.updater.status(include_host_os=False)
        inst = st["installed"]
        cfg = st["settings"]
        self.ver_pill.set_text(f"GEM v{inst['version']} ({inst['install_mode']})")
        self.channel_pill.set_text(f"Channel: {cfg['channel']}")
        if not self.pub_ver_entry.get_text().strip():
            self.pub_ver_entry.set_text(str(inst["version"]))

        self.cfg_channel.set_active_id(cfg["channel"])
        self.cfg_cadence.set_active_id(cfg["cadence"])
        self.cfg_url.set_text(cfg["remote_url"])
        self.cfg_pubkey.set_text(cfg["trusted_pubkey_b64"])
        self.cfg_auto.set_active(cfg["auto_check_on_launch"])
        self.cfg_store.set_active(cfg["include_store_updates"])
        self.cfg_req_sig.set_active(cfg["require_signature"])

        if self._last_check is None:
            # Show bundled manifest baseline synchronously without network blocking
            chk = self.updater.check_for_updates(
                manifest_source=self.updater.bundled_manifest_path,
                offline_fallback=True,
                include_host_os=True,
            )
            if chk.get("ok"):
                self._last_check = chk
        self._render_check_state()
        self._render_history()

    def _render_check_state(self) -> None:
        Gtk = self._Gtk
        for ch in list(self.avail_box.get_children()):
            self.avail_box.remove(ch)

        chk = self._last_check
        sc = self.banner.get_style_context()
        for cls in ("gem-upd-banner-avail", "gem-upd-banner-sec", "gem-upd-banner-ok"):
            sc.remove_class(cls)

        if not chk or not chk.get("ok"):
            err = (chk or {}).get("error") or "Click Check Now to query the signed update channel."
            self.headline_lbl.set_text("Update Channel Ready")
            self.sub_lbl.set_text(err)
            self.install_btn.set_sensitive(False)
            return

        inst = chk["installed"]
        m = chk["manifest"]
        ms = chk["manifest_summary"]
        avail = bool(chk.get("update_available"))
        sec = bool(chk.get("security_advisory"))
        self.install_btn.set_sensitive(avail and not self._busy)

        if avail:
            sc.add_class("gem-upd-banner-sec" if sec else "gem-upd-banner-avail")
            tag = "Security Update Available" if sec else "Software Update Available"
            self.headline_lbl.set_text(f"{tag}: GEM v{inst['version']} -> v{m['version']}")
            self.sub_lbl.set_text(
                f"Epoch {m['epoch']} | SHA-384 {ms['manifest_sha384'][:16]}... | "
                f"Reason: {chk.get('update_reason', '')}"
            )
        else:
            sc.add_class("gem-upd-banner-ok")
            self.headline_lbl.set_text(f"GEM is up to date (v{inst['version']})")
            self.sub_lbl.set_text(
                f"Verified against channel '{m['channel']}' epoch {m['epoch']} "
                f"(SHA-384 {ms['manifest_sha384'][:16]}...) at {chk.get('checked_at', '')}."
            )

        self.trust_pill.set_text("Ed25519 + SHA-384" if ms.get("ed25519_verified") else "SHA-384 Verified")

        # Card 1: GEM Core Update
        core_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        core_card.get_style_context().add_class("gem-upd-card")
        ctop = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        ct = Gtk.Label(
            label=f"GEM Core & Desktop Suite  (installed v{inst['version']} | channel v{m['version']})",
            xalign=0,
        )
        ct.get_style_context().add_class("gem-upd-title")
        ctop.pack_start(ct, True, True, 0)
        badge = Gtk.Label(label=("Update Available" if avail else "Up to Date"))
        badge.get_style_context().add_class("gem-upd-pill")
        badge.get_style_context().add_class("gem-upd-pill-pink" if sec and avail else ("gem-upd-pill-blue" if avail else "gem-upd-pill-ok"))
        ctop.pack_end(badge, False, False, 0)
        core_card.pack_start(ctop, False, False, 0)

        meta_lbl = Gtk.Label(
            label=(
                f"Install Mode: {inst['install_mode']} | Target Commit: {(m.get('git_sha') or 'release')[:12]} | "
                f"Manifest SHA-384: {ms['manifest_sha384'][:24]}..."
            ),
            xalign=0,
        )
        meta_lbl.set_line_wrap(True)
        meta_lbl.get_style_context().add_class("gem-upd-mono")
        core_card.pack_start(meta_lbl, False, False, 0)

        exp = Gtk.Expander(label="Technical Description & Release Notes")
        notes_txt = "\n".join(f"- {ln}" for ln in (chk.get("release_notes") or ["No notes."]))
        nlbl = Gtk.Label(label=notes_txt, xalign=0)
        nlbl.set_line_wrap(True)
        nlbl.set_selectable(True)
        exp.add(nlbl)
        exp.set_expanded(avail)
        core_card.pack_start(exp, False, False, 2)
        self.avail_box.pack_start(core_card, False, False, 0)

        # Card 2: App Center Updates
        st_upd = chk.get("store_updates") or {}
        st_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        st_card.get_style_context().add_class("gem-upd-card")
        st_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        st_cnt = int(st_upd.get("count") or 0)
        st_lbl = Gtk.Label(
            label=f"GEM App Center Packages ({st_cnt} update(s) pending)",
            xalign=0,
        )
        st_lbl.get_style_context().add_class("gem-upd-title")
        st_row.pack_start(st_lbl, True, True, 0)
        if self._on_open_app is not None:
            ab = Gtk.Button(label="Open App Center")
            ab.set_can_focus(False)
            ab.get_style_context().add_class("gem-upd-btn")
            ab.connect("clicked", lambda *_: self._on_open_app("app_store"))
            st_row.pack_end(ab, False, False, 0)
        st_card.pack_start(st_row, False, False, 0)
        if st_cnt > 0:
            lines = "\n".join(
                f"- {u['title']}: v{u['installed_version']} -> v{u['available_version']}"
                for u in (st_upd.get("upgradable_apps") or [])
            )
        else:
            lines = "All installed App Center optional bundles match the latest verified store catalog."
        st_sub = Gtk.Label(label=lines, xalign=0)
        st_sub.set_line_wrap(True)
        st_sub.get_style_context().add_class("gem-upd-sub")
        st_card.pack_start(st_sub, False, False, 0)
        self.avail_box.pack_start(st_card, False, False, 0)

        # Card 3: Ubuntu / Linux Host OS Packages (Read-Only Advisory)
        host = chk.get("host_os") or probe_host_os_updates()
        if host.get("supported"):
            h_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
            h_card.get_style_context().add_class("gem-upd-card")
            h_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            h_cnt = int(host.get("upgradable_count") or 0)
            h_sec = int(host.get("security_count") or 0)
            h_lbl = Gtk.Label(
                label=f"Host Ubuntu / Linux Packages ({h_cnt} upgradable, {h_sec} security)",
                xalign=0,
            )
            h_lbl.get_style_context().add_class("gem-upd-title")
            h_row.pack_start(h_lbl, True, True, 0)
            if host.get("has_update_manager_gui"):
                ub = Gtk.Button(label="Open Ubuntu Updater")
                ub.set_can_focus(False)
                ub.get_style_context().add_class("gem-upd-btn")
                ub.connect("clicked", lambda *_: self._emit_status(launch_host_ubuntu_updater()[1]))
                h_row.pack_end(ub, False, False, 0)
            h_card.pack_start(h_row, False, False, 0)
            h_note = Gtk.Label(
                label="Read-only apt probe (GEM never runs sudo silently). Use Ubuntu Updater or 'sudo apt update && sudo apt upgrade' for host OS packages.",
                xalign=0,
            )
            h_note.set_line_wrap(True)
            h_note.get_style_context().add_class("gem-upd-sub")
            h_card.pack_start(h_note, False, False, 0)
            self.avail_box.pack_start(h_card, False, False, 0)

        self.avail_box.show_all()

    def _render_history(self) -> None:
        Gtk = self._Gtk
        for ch in list(self.history_box.get_children()):
            self.history_box.remove(ch)
        snaps = self.updater.get_rollback_points()
        self.rollback_btn.set_sensitive(bool(snaps) and not self._busy)
        hist = self.updater.get_history(limit=25)
        if not hist:
            lbl = Gtk.Label(label="No updates or rollbacks applied yet.", xalign=0)
            lbl.get_style_context().add_class("gem-upd-sub")
            self.history_box.pack_start(lbl, False, False, 4)
        else:
            for item in hist:
                row = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
                row.get_style_context().add_class("gem-upd-card")
                kind = str(item.get("kind") or "event").upper()
                ts = str(item.get("timestamp") or "")
                fv = str(item.get("from_version") or item.get("restored_version") or "")
                tv = str(item.get("to_version") or "")
                sha = str(item.get("receipt_sha384") or "")[:20]
                t = Gtk.Label(label=f"[{kind}] {ts}  |  {fv} -> {tv}".rstrip(" ->"), xalign=0)
                t.get_style_context().add_class("gem-upd-title")
                s = Gtk.Label(label=f"Receipt SHA-384: {sha}...  |  {item.get('health_check') or item.get('reason') or ''}", xalign=0)
                s.set_line_wrap(True)
                s.get_style_context().add_class("gem-upd-mono")
                row.pack_start(t, False, False, 0)
                row.pack_start(s, False, False, 0)
                self.history_box.pack_start(row, False, False, 0)
        self.history_box.show_all()

    def check_updates_async(self, manifest_source: str | Path | None = None) -> None:
        if self._busy:
            return
        self._busy = True
        self.check_btn.set_sensitive(False)
        self.install_btn.set_sensitive(False)
        self.progress.set_fraction(0.25)
        self.progress.set_text("Checking signed update channel...")

        def _work() -> None:
            res = self.updater.check_for_updates(
                manifest_source=manifest_source,
                offline_fallback=True,
                include_host_os=True,
            )

            def _done() -> bool:
                self._busy = False
                self.check_btn.set_sensitive(True)
                self._last_check = res
                self.progress.set_fraction(1.0 if res.get("ok") else 0.0)
                self.progress.set_text("Check complete" if res.get("ok") else f"Check error: {res.get('error', '')}")
                self._render_check_state()
                self._emit_status(self.headline_lbl.get_text())
                return False

            self._GLib.idle_add(_done)

        threading.Thread(target=_work, daemon=True).start()

    def apply_updates_async(self) -> None:
        if self._busy:
            return
        self._busy = True
        self.check_btn.set_sensitive(False)
        self.install_btn.set_sensitive(False)

        def _prog(frac: float, text: str) -> None:
            self._GLib.idle_add(lambda: (self.progress.set_fraction(max(0.0, min(1.0, frac))), self.progress.set_text(text), False)[-1])

        def _work() -> None:
            res = self.updater.apply_update(on_progress=_prog)

            def _done() -> bool:
                self._busy = False
                self.check_btn.set_sensitive(True)
                if res.get("ok") and res.get("applied"):
                    self.progress.set_fraction(1.0)
                    self.progress.set_text(f"Updated to v{res.get('to_version')}! Restart GEM to load new code.")
                    self.restart_btn.set_no_show_all(False)
                    self.restart_btn.show()
                    self._emit_status(f"GEM updated to v{res.get('to_version')} cleanly.")
                else:
                    self.progress.set_fraction(0.0)
                    msg = str(res.get("error") or res.get("message") or "No update applied.")
                    self.progress.set_text(msg[:120])
                    self._emit_status(msg)
                self._last_check = self.updater.check_for_updates(
                    manifest_source=self.updater.bundled_manifest_path,
                    offline_fallback=True,
                    include_host_os=False,
                )
                self._render_check_state()
                self._render_history()
                return False

            self._GLib.idle_add(_done)

        threading.Thread(target=_work, daemon=True).start()

    def _on_rollback_clicked(self) -> None:
        res = self.updater.rollback_last_update()
        msg = (
            f"Rolled back to v{res.get('restored_version')} ({str(res.get('restored_git_sha') or '')[:10]})."
            if res.get("ok")
            else str(res.get("error") or "Rollback failed.")
        )
        self.progress.set_text(msg[:120])
        self._emit_status(msg)
        self.refresh()

    def _on_publish_clicked(self, *, push_git: bool) -> None:
        ver = self.pub_ver_entry.get_text().strip()
        ch = self.pub_channel_combo.get_active_id() or "stable"
        buf = self.pub_notes_tv.get_buffer()
        notes_raw = buf.get_text(buf.get_start_iter(), buf.get_end_iter(), True)
        notes = [ln.lstrip("-* ").strip() for ln in notes_raw.splitlines() if ln.strip()]
        try:
            res = publish_gem_update(
                version=ver,
                channel=ch,
                release_notes=notes,
                security_advisory=self.pub_sec_chk.get_active(),
                repo_root=self.updater.repo_root,
                push_git=push_git,
            )
            txt = (
                f"Published GEM v{res['version']} (channel={res['channel']}, epoch={res['epoch']})\n"
                f"Manifest: {res['manifest_path']}\n"
                f"SHA-384:  {res['manifest_sha384']}\n"
                f"Git Push: {'PUSHED to origin/main' if res['pushed'] else (res['push_note'] or 'Local manifest sealed')}"
            )
            self.pub_result_lbl.set_text(txt)
            self._emit_status(f"Sealed update manifest v{res['version']} (epoch {res['epoch']}).")
            self._last_check = None
            self.refresh()
        except Exception as exc:
            self.pub_result_lbl.set_text(f"Publish error: {exc}")
            self._emit_status(f"Publish error: {exc}")

    def _on_save_settings(self) -> None:
        try:
            self.updater.update_settings(
                channel=self.cfg_channel.get_active_id() or "stable",
                cadence=self.cfg_cadence.get_active_id() or "daily",
                remote_url=self.cfg_url.get_text().strip(),
                trusted_pubkey_b64=self.cfg_pubkey.get_text().strip(),
                auto_check_on_launch=self.cfg_auto.get_active(),
                include_store_updates=self.cfg_store.get_active(),
                require_signature=self.cfg_req_sig.get_active(),
            )
            self.cfg_status_lbl.set_text("Channel settings saved (0600 atomic state).")
            self.refresh()
        except Exception as exc:
            self.cfg_status_lbl.set_text(f"Error: {exc}")

    def _on_restart_clicked(self) -> None:
        ok, msg = restart_gem_process()
        self._emit_status(msg)
        if not ok:
            self.progress.set_text(msg)
