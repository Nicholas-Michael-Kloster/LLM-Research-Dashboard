"""Native GitHub Studio & Per-Profile GitHub Account Linking for GEM OS.

Provides:
  1. Per-GEM-profile GitHub account linking with strict secret separation:
       - Non-secret profile metadata (username, fullname, profile_url, bio,
         orgs, public_repos, followers, auth_source, scopes, verified,
         linked_at) is persisted on the active GEM Team Profile inside
         ``~/.local/share/caustic/team_profiles.json`` (0600).
       - Raw GitHub access tokens (``ghp_...``, ``github_pat_...``, ``gho_...``)
         are NEVER stored in ``team_profiles.json``, session WAL logs, or CLI
         JSON output; they live strictly in an owner-only (0600) vault at
         ``~/.local/share/caustic/github_tokens.json``.
  2. Three clean ways to link a GEM Team Profile to GitHub:
       - One-click read-only import from existing local GitHub CLI login
         (``$GH_TOKEN``, ``$GITHUB_TOKEN``, or ``gh auth token``) verified live
         against ``https://api.github.com/user`` without ever mutating host
         ``gh`` CLI account state.
       - Direct GitHub Personal Access Token verification and linking.
       - Public GitHub username or profile URL linking (zero token required)
         for read-only browsing of public repositories and profiles.
  3. Native GTK3 GitHub Studio (``GemGitHubAppView``) with 4 tabs:
       - Profile & Link
       - My Repos (owned and organization repositories with 1-click clone)
       - Explore GitHub (live repository search with star/language filters)
       - Local Git Repos (read-only scanner of ~/research git checkouts)

Theme-neutral GTK3 CSS (zero ``background-color``, zero U+2014 em dashes).
Constitutional Axiom:
  measurement != evidence != belief update != action
"""
from __future__ import annotations

from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import threading
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Callable, Mapping

from .ccpm_kernel import constitutional_metadata
from .gem_profiles_app import GemProfileManager

GITHUB_CONTRACT: str = "gem-github/v1.0"
GITHUB_WEB_BASE: str = "https://github.com"
GITHUB_API_BASE: str = "https://api.github.com"
GITHUB_TOKENS_STORE_PATH: Path = Path.home() / ".local" / "share" / "caustic" / "github_tokens.json"

MAX_GITHUB_TOKEN_CHARS: int = 512
_GH_HANDLE_RE = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9-]{0,37}[A-Za-z0-9])?$")
_GH_RESERVED_SEGMENTS = frozenset({
    "settings",
    "login",
    "logout",
    "signup",
    "join",
    "explore",
    "marketplace",
    "organizations",
    "orgs",
    "users",
    "topics",
    "trending",
    "notifications",
    "pulls",
    "issues",
    "new",
    "search",
    "sponsors",
    "features",
    "enterprise",
    "pricing",
    "about",
    "security",
    "codespaces",
    "copilot",
    "gist",
})

GITHUB_APP_CSS: str = """
.gem-gh-banner {
    padding: 14px 16px;
    border-radius: 12px;
    border: 1px solid alpha(#60A5FA, 0.36);
    background: linear-gradient(135deg, alpha(#3B82F6, 0.13), alpha(#EC4899, 0.08));
}
.gem-gh-card {
    padding: 12px 14px;
    border-radius: 11px;
    border: 1px solid alpha(@theme_fg_color, 0.13);
    background: alpha(@theme_fg_color, 0.032);
}
.gem-gh-card:hover {
    border-color: alpha(#60A5FA, 0.45);
    background: alpha(@theme_fg_color, 0.055);
}
.gem-gh-card-linked {
    border-color: alpha(#60A5FA, 0.58);
    border-left: 3px solid #60A5FA;
    background: alpha(#3B82F6, 0.09);
}
.gem-gh-badge {
    font-size: 10px;
    font-weight: 700;
    padding: 2px 8px;
    border-radius: 999px;
    border: 1px solid alpha(@theme_fg_color, 0.22);
}
.gem-gh-badge-ok {
    border-color: alpha(#60A5FA, 0.60);
    color: #60A5FA;
}
.gem-gh-badge-pink {
    border-color: alpha(#EC4899, 0.60);
    color: #F472B6;
}
.gem-gh-tab-btn {
    padding: 6px 12px;
    border-radius: 8px;
    border: 1px solid alpha(@theme_fg_color, 0.14);
    background: alpha(@theme_fg_color, 0.035);
    background-image: none;
    box-shadow: none;
    font-size: 12px;
    font-weight: 600;
}
.gem-gh-tab-btn:hover {
    border-color: alpha(#60A5FA, 0.55);
    background: alpha(#3B82F6, 0.12);
}
.gem-gh-tab-active {
    border-color: alpha(#60A5FA, 0.65);
    background: alpha(#3B82F6, 0.16);
}
"""


def _in_test_runner() -> bool:
    return bool(os.environ.get("PYTEST_CURRENT_TEST") or os.environ.get("GEM_NO_EXTERNAL_LAUNCH") == "1")


def _now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _ensure_0600(path: Path) -> None:
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass


def redact_github_token(token: str) -> str:
    """Return a non-reversible masked fingerprint of a GitHub access token."""
    raw = str(token or "").strip()
    if not raw:
        return ""
    if len(raw) <= 10:
        return "***"
    for pfx in ("github_pat_", "ghp_", "gho_", "ghu_", "ghs_"):
        if raw.startswith(pfx):
            return f"{pfx}...{raw[-4:]}"
    return f"{raw[:3]}...{raw[-4:]}"


def validate_github_token_format(token: str) -> tuple[bool, str]:
    """Validate structural hygiene of a GitHub access token before API calls."""
    raw = str(token or "").strip()
    if not raw:
        return False, "GitHub token cannot be empty."
    if len(raw) > MAX_GITHUB_TOKEN_CHARS:
        return False, f"Token exceeds {MAX_GITHUB_TOKEN_CHARS} character limit."
    if any(ord(ch) < 33 or ord(ch) > 126 for ch in raw):
        return False, "Token contains whitespace or non-ASCII control characters."
    if len(raw) < 12:
        return False, "Token appears too short to be a valid GitHub access token."
    return True, ""


def normalize_github_handle(raw_value: str) -> str:
    """Normalize a GitHub username, @handle, or profile URL into a clean username.

    Enforces GitHub username syntax (1-39 chars, alphanumeric/hyphen, no leading/trailing
    or consecutive hyphens) and rejects non-github.com hosts and reserved paths.
    """
    val = str(raw_value or "").strip()
    if not val:
        return ""
    if val.startswith(("http://", "https://")):
        parsed = urllib.parse.urlparse(val)
        host = (parsed.hostname or "").lower()
        if host not in ("github.com", "www.github.com"):
            return ""
        parts = [p for p in parsed.path.split("/") if p]
        if not parts:
            return ""
        val = parts[0]
    val = val.lstrip("@").strip()
    if not val or "--" in val or val.lower() in _GH_RESERVED_SEGMENTS:
        return ""
    if not _GH_HANDLE_RE.match(val):
        return ""
    return val


def build_github_profile_url(username: str) -> str:
    clean = normalize_github_handle(username)
    return f"{GITHUB_WEB_BASE}/{clean}" if clean else GITHUB_WEB_BASE


def detect_local_gh_cli_token(*, allow_subprocess: bool = True) -> tuple[str, str]:
    """Read-only detection of local GitHub token from env or active `gh auth token`.

    Never mutates host `gh` CLI account settings or switches active accounts.
    """
    for env_name in ("GH_TOKEN", "GITHUB_TOKEN"):
        val = str(os.environ.get(env_name) or "").strip()
        if val:
            return val, f"env:{env_name}"
    if not allow_subprocess or _in_test_runner():
        return "", ""
    gh_bin = shutil.which("gh")
    if not gh_bin:
        return "", ""
    try:
        proc = subprocess.run(
            [gh_bin, "auth", "token"],
            capture_output=True,
            text=True,
            timeout=3.0,
            check=False,
        )
        tok = (proc.stdout or "").strip()
        if proc.returncode == 0 and tok:
            return tok, "gh_cli:active_keyring"
    except Exception:
        pass
    return "", ""


class GithubTokenVault:
    """Owner-only (0600) per-GEM-profile GitHub access token store."""

    def __init__(self, store_path: Path | None = None) -> None:
        self.store_path: Path = store_path or GITHUB_TOKENS_STORE_PATH

    def _read_map(self) -> dict[str, dict[str, str]]:
        try:
            if self.store_path.is_file():
                raw = json.loads(self.store_path.read_text(encoding="utf-8"))
                if isinstance(raw, dict) and isinstance(raw.get("tokens"), dict):
                    out: dict[str, dict[str, str]] = {}
                    for pid, rec in raw["tokens"].items():
                        if not isinstance(pid, str) or not pid.strip() or not isinstance(rec, dict):
                            continue
                        tok = str(rec.get("token") or "").strip()
                        if tok:
                            out[pid.strip()] = {
                                "token": tok,
                                "updated_at": str(rec.get("updated_at") or ""),
                            }
                    return out
        except Exception:
            pass
        return {}

    def _write_map(self, mapping: dict[str, dict[str, str]]) -> None:
        self.store_path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.store_path.with_suffix(".json.tmp")
        payload = {"schema": 1, "tokens": mapping}
        fd = os.open(str(tmp), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                json.dump(payload, fh, indent=2, ensure_ascii=True)
                fh.write("\n")
        finally:
            _ensure_0600(tmp)
        os.replace(tmp, self.store_path)
        _ensure_0600(self.store_path)

    def get_token(self, profile_id: str) -> str:
        pid = str(profile_id or "").strip()
        if not pid:
            return ""
        rec = self._read_map().get(pid)
        return str(rec.get("token") or "").strip() if isinstance(rec, dict) else ""

    def set_token(self, profile_id: str, token: str) -> None:
        pid = str(profile_id or "").strip()
        tok = str(token or "").strip()
        if not pid:
            raise ValueError("Profile ID cannot be empty.")
        ok, err = validate_github_token_format(tok)
        if not ok:
            raise ValueError(err)
        mapping = self._read_map()
        mapping[pid] = {"token": tok, "updated_at": _now_iso()}
        self._write_map(mapping)

    def delete_token(self, profile_id: str) -> bool:
        pid = str(profile_id or "").strip()
        if not pid:
            return False
        mapping = self._read_map()
        if pid not in mapping:
            return False
        mapping.pop(pid, None)
        self._write_map(mapping)
        return True

    def has_token(self, profile_id: str) -> bool:
        return bool(self.get_token(profile_id))


def resolve_active_github_token(
    *,
    manager: GemProfileManager | None = None,
    profile_id: str | None = None,
    token_store_path: Path | None = None,
    allow_global_fallback: bool = True,
) -> tuple[str, str]:
    """Resolve the active GitHub token for a GEM Team Profile."""
    mgr = manager or GemProfileManager()
    prof = mgr.get_profile(profile_id) if profile_id else mgr.active_profile()
    pid = str((prof or {}).get("id") or "")
    gh_meta = (prof or {}).get("github_profile") if isinstance(prof, dict) else None
    auth_source = str((gh_meta or {}).get("auth_source") or "") if isinstance(gh_meta, dict) else ""

    if pid:
        vault = GithubTokenVault(store_path=token_store_path)
        vault_tok = vault.get_token(pid)
        if vault_tok:
            return vault_tok, "profile_vault"

    if auth_source == "gh_cli" or allow_global_fallback:
        cli_tok, _src = detect_local_gh_cli_token()
        if cli_tok:
            return cli_tok, "gh_cli"

    return "", ""


def _github_api_get_json(
    path_and_query: str,
    *,
    token: str = "",
    timeout: float = 8.0,
) -> tuple[Any, dict[str, str]]:
    """Perform a strictly HTTPS GitHub REST API v3 GET request."""
    clean_path = "/" + str(path_and_query or "").lstrip("/")
    url = f"{GITHUB_API_BASE}{clean_path}"
    from .gem_defense_security import assert_url_allowed_under_airgap

    assert_url_allowed_under_airgap(url)
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme != "https" or parsed.hostname != "api.github.com":
        raise ValueError("Refused non-GitHub API URL.")
    headers = {
        "User-Agent": "GEM-Research-Workbench/2.9",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    if token:
        headers["Authorization"] = f"Bearer {token.strip()}"
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        hdrs = {k.lower(): v for k, v in resp.headers.items()}
        return json.loads(resp.read().decode("utf-8")), hdrs


def parse_github_user_payload(
    payload: Mapping[str, Any],
    *,
    orgs: list[str] | None = None,
    scopes: list[str] | None = None,
) -> dict[str, Any]:
    """Normalize a GitHub ``/user`` or ``/users/<login>`` JSON payload."""
    username = normalize_github_handle(str(payload.get("login") or ""))
    fullname = str(payload.get("name") or username).strip()[:80]
    bio = str(payload.get("bio") or "").strip()[:180]
    clean_orgs: list[str] = []
    for o in (orgs or []):
        co = normalize_github_handle(o)
        if co and co not in clean_orgs:
            clean_orgs.append(co)
    clean_scopes = [str(s).strip()[:32] for s in (scopes or []) if str(s).strip()][:16]
    return {
        "ok": bool(username),
        "username": username,
        "fullname": fullname,
        "bio": bio,
        "avatar_url": str(payload.get("avatar_url") or "").strip(),
        "orgs": clean_orgs,
        "public_repos": int(payload.get("public_repos") or 0),
        "followers": int(payload.get("followers") or 0),
        "scopes": clean_scopes,
        "profile_url": build_github_profile_url(username),
        "error": "" if username else "GitHub user payload missing login.",
    }


def verify_github_token_whoami(token: str, *, timeout: float = 8.0) -> dict[str, Any]:
    """Verify a GitHub access token via ``https://api.github.com/user``."""
    ok, err = validate_github_token_format(token)
    if not ok:
        return {"ok": False, "error": err, "username": "", "fullname": "", "orgs": [], "profile_url": ""}
    try:
        raw, hdrs = _github_api_get_json("/user", token=token, timeout=timeout)
        if not isinstance(raw, Mapping):
            return {"ok": False, "error": "Unexpected response from GitHub API.", "username": "", "fullname": "", "orgs": [], "profile_url": ""}
        scopes = [s.strip() for s in str(hdrs.get("x-oauth-scopes") or "").split(",") if s.strip()]
        orgs: list[str] = []
        try:
            raw_orgs, _ = _github_api_get_json("/user/orgs?per_page=30", token=token, timeout=timeout)
            if isinstance(raw_orgs, list):
                for item in raw_orgs:
                    if isinstance(item, Mapping):
                        ol = normalize_github_handle(str(item.get("login") or ""))
                        if ol and ol not in orgs:
                            orgs.append(ol)
        except Exception:
            pass
        return parse_github_user_payload(raw, orgs=orgs, scopes=scopes)
    except urllib.error.HTTPError as exc:
        if exc.code in (401, 403):
            return {"ok": False, "error": "GitHub rejected this token (HTTP 401/403). Check token validity and scopes.", "username": "", "fullname": "", "orgs": [], "profile_url": ""}
        return {"ok": False, "error": f"GitHub API error (HTTP {exc.code}).", "username": "", "fullname": "", "orgs": [], "profile_url": ""}
    except Exception as exc:
        return {"ok": False, "error": f"Could not reach GitHub API: {exc}", "username": "", "fullname": "", "orgs": [], "profile_url": ""}


def fetch_github_public_profile(username: str, *, timeout: float = 6.0) -> dict[str, Any]:
    """Fetch public GitHub profile summary without requiring a token."""
    clean = normalize_github_handle(username)
    if not clean:
        return {"ok": False, "error": "Invalid GitHub username."}
    try:
        raw, _ = _github_api_get_json(f"/users/{clean}", timeout=timeout)
        if not isinstance(raw, Mapping):
            return {"ok": False, "error": "Unexpected GitHub user payload."}
        return parse_github_user_payload(raw)
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def link_github_with_token(
    manager: GemProfileManager,
    token: str,
    *,
    profile_id: str | None = None,
    whoami_fn: Callable[[str], Mapping[str, Any]] | None = None,
    token_store_path: Path | None = None,
) -> dict[str, Any]:
    """Verify a GitHub access token and link the verified profile to a GEM Team Profile."""
    if manager.locked:
        return {"ok": False, "error": "Unlock the workspace before linking a GitHub profile."}
    target = manager.get_profile(profile_id) if profile_id else manager.active_profile()
    if target is None:
        return {"ok": False, "error": "Target GEM profile not found."}
    pid = str(target.get("id") or "")
    if pid != manager.active_profile().get("id") and not manager.is_active_admin():
        return {"ok": False, "error": "Only an Admin can link GitHub on another team member's profile."}

    valid, verr = validate_github_token_format(token)
    if not valid:
        return {"ok": False, "error": verr}

    checker = whoami_fn or verify_github_token_whoami
    who = dict(checker(token.strip()))
    if not who.get("ok") or not who.get("username"):
        return {"ok": False, "error": str(who.get("error") or "Failed to verify GitHub token.")}

    vault = GithubTokenVault(store_path=token_store_path)
    vault.set_token(pid, token.strip())

    gh_meta = {
        "username": str(who["username"]),
        "fullname": str(who.get("fullname") or who["username"]),
        "profile_url": build_github_profile_url(str(who["username"])),
        "bio": str(who.get("bio") or ""),
        "orgs": list(who.get("orgs") or []),
        "public_repos": int(who.get("public_repos") or 0),
        "followers": int(who.get("followers") or 0),
        "auth_source": "token",
        "scopes": list(who.get("scopes") or []),
        "verified": True,
        "linked_at": _now_iso(),
    }
    ok_save, msg = manager.set_github_profile(pid, gh_meta)
    if not ok_save:
        vault.delete_token(pid)
        return {"ok": False, "error": msg}

    return {
        "ok": True,
        "message": f"Linked GitHub @{gh_meta['username']} to {target.get('display_name', pid)}.",
        "profile_id": pid,
        "github_profile": gh_meta,
        "token_masked": redact_github_token(token),
        "constitutional": constitutional_metadata(),
    }


def link_github_from_local_cli(
    manager: GemProfileManager,
    *,
    profile_id: str | None = None,
    whoami_fn: Callable[[str], Mapping[str, Any]] | None = None,
    detect_fn: Callable[[], tuple[str, str]] | None = None,
    token_store_path: Path | None = None,
) -> dict[str, Any]:
    """Import and verify the existing local GitHub CLI or env token (never mutates gh config)."""
    if manager.locked:
        return {"ok": False, "error": "Unlock the workspace before linking a GitHub profile."}
    detector = detect_fn or detect_local_gh_cli_token
    tok, src = detector()
    if not tok:
        return {
            "ok": False,
            "error": "No local GitHub CLI login found ($GH_TOKEN, $GITHUB_TOKEN, or `gh auth token`). Paste a token or link a public handle instead.",
        }
    target = manager.get_profile(profile_id) if profile_id else manager.active_profile()
    if target is None:
        return {"ok": False, "error": "Target GEM profile not found."}
    pid = str(target.get("id") or "")
    if pid != manager.active_profile().get("id") and not manager.is_active_admin():
        return {"ok": False, "error": "Only an Admin can link GitHub on another team member's profile."}

    checker = whoami_fn or verify_github_token_whoami
    who = dict(checker(tok))
    if not who.get("ok") or not who.get("username"):
        return {"ok": False, "error": str(who.get("error") or "Local GitHub CLI token failed verification.")}

    vault = GithubTokenVault(store_path=token_store_path)
    vault.set_token(pid, tok)

    gh_meta = {
        "username": str(who["username"]),
        "fullname": str(who.get("fullname") or who["username"]),
        "profile_url": build_github_profile_url(str(who["username"])),
        "bio": str(who.get("bio") or ""),
        "orgs": list(who.get("orgs") or []),
        "public_repos": int(who.get("public_repos") or 0),
        "followers": int(who.get("followers") or 0),
        "auth_source": "gh_cli",
        "scopes": list(who.get("scopes") or []),
        "verified": True,
        "linked_at": _now_iso(),
    }
    ok_save, msg = manager.set_github_profile(pid, gh_meta)
    if not ok_save:
        vault.delete_token(pid)
        return {"ok": False, "error": msg}

    return {
        "ok": True,
        "message": f"Imported local GitHub CLI login (@{gh_meta['username']}) into {target.get('display_name', pid)}.",
        "profile_id": pid,
        "source": src,
        "github_profile": gh_meta,
        "token_masked": redact_github_token(tok),
        "constitutional": constitutional_metadata(),
    }


def link_github_by_handle(
    manager: GemProfileManager,
    handle_or_url: str,
    *,
    profile_id: str | None = None,
    fetch_public: bool = False,
    public_fetcher: Callable[[str], Mapping[str, Any]] | None = None,
) -> dict[str, Any]:
    """Link a public GitHub username or profile URL (read-only, zero token required)."""
    if manager.locked:
        return {"ok": False, "error": "Unlock the workspace before linking a GitHub profile."}
    username = normalize_github_handle(handle_or_url)
    if not username:
        return {
            "ok": False,
            "error": "Enter a valid GitHub username (e.g. Nicholas-Michael-Kloster) or https://github.com/<username> URL.",
        }
    target = manager.get_profile(profile_id) if profile_id else manager.active_profile()
    if target is None:
        return {"ok": False, "error": "Target GEM profile not found."}
    pid = str(target.get("id") or "")

    fullname = username
    bio = ""
    public_repos = 0
    followers = 0
    if fetch_public and not _in_test_runner():
        info = dict((public_fetcher or fetch_github_public_profile)(username))
        if info.get("ok"):
            fullname = str(info.get("fullname") or username)
            bio = str(info.get("bio") or "")
            public_repos = int(info.get("public_repos") or 0)
            followers = int(info.get("followers") or 0)
    elif public_fetcher is not None:
        info = dict(public_fetcher(username))
        if info.get("ok"):
            fullname = str(info.get("fullname") or username)
            bio = str(info.get("bio") or "")
            public_repos = int(info.get("public_repos") or 0)
            followers = int(info.get("followers") or 0)

    gh_meta = {
        "username": username,
        "fullname": fullname,
        "profile_url": build_github_profile_url(username),
        "bio": bio,
        "orgs": [],
        "public_repos": public_repos,
        "followers": followers,
        "auth_source": "public_handle",
        "scopes": ["public_read"],
        "verified": False,
        "linked_at": _now_iso(),
    }
    ok_save, msg = manager.set_github_profile(pid, gh_meta)
    if not ok_save:
        return {"ok": False, "error": msg}

    return {
        "ok": True,
        "message": f"Linked public GitHub profile @{username} to {target.get('display_name', pid)}.",
        "profile_id": pid,
        "github_profile": gh_meta,
        "constitutional": constitutional_metadata(),
    }


def unlink_profile_github(
    manager: GemProfileManager,
    *,
    profile_id: str | None = None,
    token_store_path: Path | None = None,
) -> dict[str, Any]:
    """Unlink GitHub metadata and remove any stored vault token for the GEM profile."""
    if manager.locked:
        return {"ok": False, "error": "Unlock the workspace before unlinking a GitHub profile."}
    target = manager.get_profile(profile_id) if profile_id else manager.active_profile()
    if target is None:
        return {"ok": False, "error": "Target GEM profile not found."}
    pid = str(target.get("id") or "")
    ok_clr, msg = manager.clear_github_profile(pid)
    if not ok_clr:
        return {"ok": False, "error": msg}
    vault = GithubTokenVault(store_path=token_store_path)
    removed_tok = vault.delete_token(pid)
    return {
        "ok": True,
        "message": f"Unlinked GitHub from {target.get('display_name', pid)}.",
        "profile_id": pid,
        "token_removed": removed_tok,
        "constitutional": constitutional_metadata(),
    }


def get_github_link_status(
    *,
    manager: GemProfileManager | None = None,
    profile_id: str | None = None,
    token_store_path: Path | None = None,
    detect_fn: Callable[[], tuple[str, str]] | None = None,
) -> dict[str, Any]:
    """Return redacted GitHub linking status for the active (or specified) GEM profile."""
    mgr = manager or GemProfileManager()
    prof = mgr.get_profile(profile_id) if profile_id else mgr.active_profile()
    pid = str((prof or {}).get("id") or "")
    dname = str((prof or {}).get("display_name") or pid)
    gh_meta = dict((prof or {}).get("github_profile") or {})
    username = str(gh_meta.get("username") or "")
    vault = GithubTokenVault(store_path=token_store_path)
    vault_tok = vault.get_token(pid) if pid else ""
    cli_tok, cli_src = (detect_fn or detect_local_gh_cli_token)()
    return {
        "contract": GITHUB_CONTRACT,
        "profile_id": pid,
        "profile_display_name": dname,
        "workspace_locked": mgr.locked,
        "linked": bool(username),
        "github_profile": {
            "username": username,
            "fullname": str(gh_meta.get("fullname") or ""),
            "profile_url": str(gh_meta.get("profile_url") or (build_github_profile_url(username) if username else "")),
            "bio": str(gh_meta.get("bio") or ""),
            "orgs": list(gh_meta.get("orgs") or []),
            "public_repos": int(gh_meta.get("public_repos") or 0),
            "followers": int(gh_meta.get("followers") or 0),
            "auth_source": str(gh_meta.get("auth_source") or ""),
            "scopes": list(gh_meta.get("scopes") or []),
            "verified": bool(gh_meta.get("verified", False)),
            "linked_at": str(gh_meta.get("linked_at") or ""),
        },
        "has_vault_token": bool(vault_tok),
        "token_masked": redact_github_token(vault_tok),
        "local_cli_detected": bool(cli_tok),
        "local_cli_source": cli_src if cli_tok else "",
        "constitutional": constitutional_metadata(),
    }


def parse_github_repo_items(raw_items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Normalize GitHub REST API repository objects."""
    out: list[dict[str, Any]] = []
    for it in raw_items:
        if not isinstance(it, Mapping):
            continue
        full_name = str(it.get("full_name") or "").strip()
        if not full_name:
            continue
        lic_obj = it.get("license")
        lic_name = ""
        if isinstance(lic_obj, Mapping):
            lic_name = str(lic_obj.get("spdx_id") or lic_obj.get("name") or "").strip()
            if lic_name == "NOASSERTION":
                lic_name = "Custom"
        out.append({
            "full_name": full_name,
            "name": str(it.get("name") or full_name.split("/")[-1]),
            "description": str(it.get("description") or "").strip()[:220],
            "private": bool(it.get("private", False)),
            "fork": bool(it.get("fork", False)),
            "archived": bool(it.get("archived", False)),
            "language": str(it.get("language") or "").strip(),
            "stars": int(it.get("stargazers_count") or 0),
            "forks": int(it.get("forks_count") or 0),
            "open_issues": int(it.get("open_issues_count") or 0),
            "default_branch": str(it.get("default_branch") or "main"),
            "license": lic_name or "none",
            "updated_at": str(it.get("pushed_at") or it.get("updated_at") or "")[:10],
            "html_url": str(it.get("html_url") or f"{GITHUB_WEB_BASE}/{full_name}"),
            "clone_url": str(it.get("clone_url") or f"{GITHUB_WEB_BASE}/{full_name}.git"),
        })
    return out


def fetch_github_repos(
    owner: str = "",
    *,
    token: str = "",
    authenticated_user: str = "",
    sort: str = "updated",
    limit: int = 30,
    timeout: float = 8.0,
) -> list[dict[str, Any]]:
    """Fetch GitHub repositories for a linked user or organization."""
    sort_key = sort if sort in ("updated", "pushed", "full_name", "created") else "updated"
    per_page = max(1, min(int(limit), 100))
    clean_owner = normalize_github_handle(owner)
    if token and (not clean_owner or clean_owner.lower() == str(authenticated_user or "").lower()):
        qs = urllib.parse.urlencode({"sort": sort_key, "direction": "desc", "per_page": per_page, "affiliation": "owner,collaborator,organization_member"})
        raw, _ = _github_api_get_json(f"/user/repos?{qs}", token=token, timeout=timeout)
    elif clean_owner:
        qs = urllib.parse.urlencode({"sort": sort_key, "direction": "desc", "per_page": per_page})
        raw, _ = _github_api_get_json(f"/users/{clean_owner}/repos?{qs}", token=token, timeout=timeout)
    else:
        return []
    return parse_github_repo_items(raw if isinstance(raw, list) else [])


def search_github_repos(
    query: str,
    *,
    token: str = "",
    sort: str = "stars",
    language: str = "",
    limit: int = 25,
    timeout: float = 8.0,
) -> list[dict[str, Any]]:
    """Search public GitHub repositories via REST API v3."""
    q = str(query or "").strip()
    if not q:
        return []
    lang = re.sub(r"[^A-Za-z0-9+#._-]", "", str(language or "").strip())
    if lang:
        q = f"{q} language:{lang}"
    sort_key = sort if sort in ("stars", "updated", "forks") else "stars"
    qs = urllib.parse.urlencode({"q": q, "sort": sort_key, "order": "desc", "per_page": max(1, min(int(limit), 50))})
    raw, _ = _github_api_get_json(f"/search/repositories?{qs}", token=token, timeout=timeout)
    items = raw.get("items") if isinstance(raw, Mapping) else []
    return parse_github_repo_items(items if isinstance(items, list) else [])


def scan_local_git_repos(*, roots: list[Path] | None = None, limit: int = 60) -> list[dict[str, Any]]:
    """Read-only scan of local git repositories with GitHub remotes."""
    scan_roots = list(roots) if roots is not None else [Path.home() / "research"]
    found: list[dict[str, Any]] = []
    seen: set[str] = set()
    for root in scan_roots:
        if not root.is_dir():
            continue
        candidates = [root] if (root / ".git").exists() else sorted(root.iterdir())
        for cand in candidates:
            if len(found) >= limit:
                break
            if not cand.is_dir() or not (cand / ".git").exists():
                continue
            rpath = str(cand.resolve())
            if rpath in seen:
                continue
            seen.add(rpath)
            remote_url = ""
            branch = ""
            cfg = cand / ".git" / "config"
            if cfg.is_file():
                try:
                    txt = cfg.read_text(encoding="utf-8", errors="ignore")
                    m = re.search(r"url\s*=\s*(.+)", txt)
                    if m:
                        remote_url = m.group(1).strip()
                except OSError:
                    pass
            head = cand / ".git" / "HEAD"
            if head.is_file():
                try:
                    htxt = head.read_text(encoding="utf-8", errors="ignore").strip()
                    branch = htxt.split("/")[-1] if htxt.startswith("ref:") else htxt[:10]
                except OSError:
                    pass
            # Strip embedded credentials from remote URL if any exist
            safe_remote = re.sub(r"https?://[^/@\s]+@", "https://", remote_url)
            web_url = ""
            m_gh = re.search(r"github\.com[:/]([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+?)(?:\.git)?$", safe_remote)
            if m_gh:
                web_url = f"{GITHUB_WEB_BASE}/{m_gh.group(1)}"
            found.append({
                "name": cand.name,
                "path": rpath,
                "branch": branch or "main",
                "remote": safe_remote,
                "web_url": web_url,
            })
    return found


def _format_count(val: int) -> str:
    n = int(val or 0)
    if n >= 1_000_000:
        return f"{n / 1_000_000:.1f}M"
    if n >= 1_000:
        return f"{n / 1_000:.1f}k"
    return str(n)


class GemGitHubAppView:
    """Native GTK3 GitHub Studio & GEM Team Profile Account Linking Console."""

    def __init__(
        self,
        *,
        profile_manager: GemProfileManager | None = None,
        token_store_path: Path | None = None,
        on_open_url: Callable[[str], None] | None = None,
        on_open_app: Callable[[str], None] | None = None,
        on_run_in_terminal: Callable[[str], None] | None = None,
        on_profile_link_changed: Callable[[dict[str, Any]], None] | None = None,
        on_status: Callable[[str], None] | None = None,
        whoami_fn: Callable[[str], Mapping[str, Any]] | None = None,
        detect_cli_fn: Callable[[], tuple[str, str]] | None = None,
    ) -> None:
        import gi

        gi.require_version("Gtk", "3.0")
        from gi.repository import Gdk, GLib, Gtk

        self._Gtk = Gtk
        self._Gdk = Gdk
        self._GLib = GLib
        self.profile_manager = profile_manager or GemProfileManager()
        self.token_store_path = token_store_path or GITHUB_TOKENS_STORE_PATH
        self._on_open_url = on_open_url
        self._on_open_app = on_open_app
        self._on_run_in_terminal = on_run_in_terminal
        self._on_profile_link_changed = on_profile_link_changed
        self._on_status = on_status
        self._whoami_fn = whoami_fn
        self._detect_cli_fn = detect_cli_fn
        self._destroyed = False
        self._active_tab = "profile"
        self._tab_btns: dict[str, Any] = {}
        self._my_repos_rows: list[dict[str, Any]] = []
        self._explore_rows: list[dict[str, Any]] = []

        self.widget = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        self.widget.set_border_width(14)
        self.widget.connect("destroy", lambda *_: self.stop())

        # ---- Top Profile Banner ----
        banner = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        banner.get_style_context().add_class("gem-gh-banner")
        tcol = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
        title_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        tl = Gtk.Label(label="GitHub", xalign=0)
        tl.get_style_context().add_class("gem-os-settings-title")
        self.link_badge = Gtk.Label(label="NOT LINKED")
        self.link_badge.get_style_context().add_class("gem-gh-badge")
        title_row.pack_start(tl, False, False, 0)
        title_row.pack_start(self.link_badge, False, False, 0)
        self.banner_sub_lbl = Gtk.Label(label="", xalign=0)
        self.banner_sub_lbl.set_line_wrap(True)
        self.banner_sub_lbl.get_style_context().add_class("gem-os-settings-sub")
        tcol.pack_start(title_row, False, False, 0)
        tcol.pack_start(self.banner_sub_lbl, False, False, 0)
        banner.pack_start(tcol, True, True, 0)

        btn_col = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        btn_col.set_valign(Gtk.Align.CENTER)
        self.btn_open_profile = Gtk.Button(label="Open My Profile")
        self.btn_open_profile.set_can_focus(False)
        self.btn_open_profile.get_style_context().add_class("gem-os-seg-btn")
        self.btn_open_profile.connect("clicked", lambda *_: self.open_linked_profile_web())

        btn_web = Gtk.Button(label="GitHub Web")
        btn_web.set_can_focus(False)
        btn_web.get_style_context().add_class("gem-os-seg-btn")
        btn_web.connect("clicked", lambda *_: self._open_url_safe(GITHUB_WEB_BASE))

        btn_prof = Gtk.Button(label="Team Profiles")
        btn_prof.set_can_focus(False)
        btn_prof.get_style_context().add_class("gem-os-seg-btn")
        btn_prof.connect("clicked", lambda *_: self._on_open_app and self._on_open_app("profiles"))

        btn_term = Gtk.Button(label="Terminal")
        btn_term.set_can_focus(False)
        btn_term.get_style_context().add_class("gem-os-seg-btn")
        btn_term.connect("clicked", lambda *_: self._on_open_app and self._on_open_app("terminal"))

        for b in (self.btn_open_profile, btn_web, btn_prof, btn_term):
            btn_col.pack_start(b, False, False, 0)
        banner.pack_end(btn_col, False, False, 0)
        self.widget.pack_start(banner, False, False, 0)

        # ---- Mode Tabs ----
        tab_bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        for key, label in (
            ("profile", "Profile & Link"),
            ("my_repos", "My Repos"),
            ("explore", "Explore GitHub"),
            ("local_repos", "Local Git Repos"),
        ):
            tb = Gtk.Button(label=label)
            tb.set_can_focus(False)
            tb.get_style_context().add_class("gem-gh-tab-btn")
            tb.connect("clicked", lambda _w, k=key: self.set_tab(k))
            tab_bar.pack_start(tb, False, False, 0)
            self._tab_btns[key] = tb

        self.status_lbl = Gtk.Label(label="Link your GEM profile to GitHub to browse repos and clone into Terminal.", xalign=1.0)
        self.status_lbl.set_ellipsize(3)
        self.status_lbl.get_style_context().add_class("gem-os-settings-sub")
        tab_bar.pack_end(self.status_lbl, True, True, 4)
        self.widget.pack_start(tab_bar, False, False, 0)

        # ---- Stack Pages ----
        self.stack = Gtk.Stack()
        self.stack.set_transition_type(Gtk.StackTransitionType.NONE)
        self.stack.add_named(self._build_profile_tab(), "profile")
        self.stack.add_named(self._build_my_repos_tab(), "my_repos")
        self.stack.add_named(self._build_explore_tab(), "explore")
        self.stack.add_named(self._build_local_repos_tab(), "local_repos")
        self.widget.pack_start(self.stack, True, True, 0)

        self.set_tab("profile")
        self.refresh()

    def stop(self) -> None:
        self._destroyed = True

    def _emit_status(self, msg: str) -> None:
        if self._destroyed:
            return
        self.status_lbl.set_text(str(msg))
        if self._on_status is not None:
            try:
                self._on_status(str(msg))
            except Exception:
                pass

    def _open_url_safe(self, url: str) -> None:
        if _in_test_runner():
            self._emit_status(f"Browser target ready: {url}")
            return
        if self._on_open_url is not None:
            self._on_open_url(url)
            self._emit_status(f"Opened {url} in GEM Browser.")

    def _copy_text(self, text: str, label: str = "Copied") -> None:
        try:
            cb = self._Gtk.Clipboard.get(self._Gdk.SELECTION_CLIPBOARD)
            cb.set_text(str(text), -1)
            self._emit_status(f"{label}: {text}")
        except Exception:
            self._emit_status(f"{label}: {text}")

    def _clone_in_terminal(self, clone_url: str) -> None:
        if _in_test_runner():
            self._emit_status(f"Test guard: clone ready for {clone_url}")
            return
        if self._on_run_in_terminal is not None:
            self._on_run_in_terminal(f"git clone {clone_url}")
            self._emit_status(f"Sent `git clone {clone_url}` to GEM Terminal.")
        else:
            self._copy_text(f"git clone {clone_url}", "Copied clone command")

    def set_tab(self, tab_id: str) -> None:
        if tab_id not in self._tab_btns:
            return
        self._active_tab = tab_id
        self.stack.set_visible_child_name(tab_id)
        for k, btn in self._tab_btns.items():
            sc = btn.get_style_context()
            sc.add_class("gem-gh-tab-active") if k == tab_id else sc.remove_class("gem-gh-tab-active")
        if tab_id == "local_repos":
            self.refresh_local_repos()

    # ------------------------------------------------------------ Tab 1: Profile & Link
    def _build_profile_tab(self) -> Any:
        Gtk = self._Gtk
        sw = Gtk.ScrolledWindow()
        sw.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        sw.add(box)

        self.profile_summary_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.profile_summary_card.get_style_context().add_class("gem-gh-card")
        sh = Gtk.Label(label="Active GEM Profile <-> GitHub Link", xalign=0)
        sh.get_style_context().add_class("gem-os-app-label")
        self.profile_detail_lbl = Gtk.Label(label="", xalign=0)
        self.profile_detail_lbl.set_line_wrap(True)
        self.profile_detail_lbl.set_selectable(True)
        self.profile_detail_lbl.get_style_context().add_class("gem-os-settings-sub")
        act_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.btn_goto_repos = Gtk.Button(label="Browse My Repos")
        self.btn_goto_repos.set_can_focus(False)
        self.btn_goto_repos.get_style_context().add_class("gem-os-seg-btn")
        self.btn_goto_repos.connect("clicked", lambda *_: (self.set_tab("my_repos"), self.refresh_my_repos()))
        self.btn_unlink = Gtk.Button(label="Unlink Profile")
        self.btn_unlink.set_can_focus(False)
        self.btn_unlink.get_style_context().add_class("gem-os-seg-btn")
        self.btn_unlink.connect("clicked", lambda *_: self.unlink_current_profile())
        act_row.pack_start(self.btn_goto_repos, False, False, 0)
        act_row.pack_start(self.btn_unlink, False, False, 0)
        self.profile_summary_card.pack_start(sh, False, False, 0)
        self.profile_summary_card.pack_start(self.profile_detail_lbl, False, False, 0)
        self.profile_summary_card.pack_start(act_row, False, False, 0)
        box.pack_start(self.profile_summary_card, False, False, 0)

        # Card B: Local gh CLI Import
        cli_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        cli_card.get_style_context().add_class("gem-gh-card")
        ch = Gtk.Label(label="1. Import Existing Local GitHub CLI Login (Read-Only Detection)", xalign=0)
        ch.get_style_context().add_class("gem-os-app-label")
        self.cli_detect_lbl = Gtk.Label(label="", xalign=0)
        self.cli_detect_lbl.set_line_wrap(True)
        self.cli_detect_lbl.get_style_context().add_class("gem-os-settings-sub")
        cli_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.btn_import_cli = Gtk.Button(label="Import & Verify Local gh Login")
        self.btn_import_cli.set_can_focus(False)
        self.btn_import_cli.get_style_context().add_class("gem-os-seg-btn")
        self.btn_import_cli.connect("clicked", lambda *_: self.import_local_cli_login())
        cli_row.pack_start(self.btn_import_cli, False, False, 0)
        cli_card.pack_start(ch, False, False, 0)
        cli_card.pack_start(self.cli_detect_lbl, False, False, 0)
        cli_card.pack_start(cli_row, False, False, 0)
        box.pack_start(cli_card, False, False, 0)

        # Card C: Link via Personal Access Token
        tok_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        tok_card.get_style_context().add_class("gem-gh-card")
        th = Gtk.Label(label="2. Link with GitHub Personal Access Token (Private & Org Repos)", xalign=0)
        th.get_style_context().add_class("gem-os-app-label")
        td = Gtk.Label(
            label="Paste a Fine-Grained or Classic GitHub token (github_pat_... / ghp_...). Verified via api.github.com/user and stored strictly in 0600 ~/.local/share/caustic/github_tokens.json.",
            xalign=0,
        )
        td.set_line_wrap(True)
        td.get_style_context().add_class("gem-os-settings-sub")
        trow = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.token_entry = Gtk.Entry()
        self.token_entry.set_visibility(False)
        self.token_entry.set_placeholder_text("github_pat_... or ghp_...")
        self.token_entry.set_hexpand(True)
        self.token_entry.connect("activate", lambda *_: self.link_with_entered_token())
        btn_link_tok = Gtk.Button(label="Verify & Link Token")
        btn_link_tok.set_can_focus(False)
        btn_link_tok.get_style_context().add_class("gem-os-seg-btn")
        btn_link_tok.connect("clicked", lambda *_: self.link_with_entered_token())
        btn_mint = Gtk.Button(label="Create Token on GitHub...")
        btn_mint.set_can_focus(False)
        btn_mint.get_style_context().add_class("gem-os-seg-btn")
        btn_mint.connect("clicked", lambda *_: self._open_url_safe(f"{GITHUB_WEB_BASE}/settings/personal-access-tokens/new"))
        trow.pack_start(self.token_entry, True, True, 0)
        trow.pack_start(btn_link_tok, False, False, 0)
        trow.pack_start(btn_mint, False, False, 0)
        tok_card.pack_start(th, False, False, 0)
        tok_card.pack_start(td, False, False, 0)
        tok_card.pack_start(trow, False, False, 0)
        box.pack_start(tok_card, False, False, 0)

        # Card D: Link Public Username Only (Zero Token)
        pub_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        pub_card.get_style_context().add_class("gem-gh-card")
        ph = Gtk.Label(label="3. Link Public GitHub Username (Read-Only, No Token Required)", xalign=0)
        ph.get_style_context().add_class("gem-os-app-label")
        pd = Gtk.Label(
            label="Enter your GitHub username or profile URL to link your public repositories and profile cleanly with zero token stored.",
            xalign=0,
        )
        pd.set_line_wrap(True)
        pd.get_style_context().add_class("gem-os-settings-sub")
        prow = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.handle_entry = Gtk.Entry()
        self.handle_entry.set_placeholder_text("Username or URL (e.g. Nicholas-Michael-Kloster or https://github.com/...)")
        self.handle_entry.set_hexpand(True)
        self.handle_entry.connect("activate", lambda *_: self.link_with_entered_handle())
        btn_link_handle = Gtk.Button(label="Link Public Handle")
        btn_link_handle.set_can_focus(False)
        btn_link_handle.get_style_context().add_class("gem-os-seg-btn")
        btn_link_handle.connect("clicked", lambda *_: self.link_with_entered_handle())
        prow.pack_start(self.handle_entry, True, True, 0)
        prow.pack_start(btn_link_handle, False, False, 0)
        pub_card.pack_start(ph, False, False, 0)
        pub_card.pack_start(pd, False, False, 0)
        pub_card.pack_start(prow, False, False, 0)
        box.pack_start(pub_card, False, False, 0)

        return sw

    # ------------------------------------------------------------ Tab 2: My Repos
    def _build_my_repos_tab(self) -> Any:
        Gtk = self._Gtk
        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)

        ctrl = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        ctrl.pack_start(Gtk.Label(label="Owner:"), False, False, 0)
        self.owner_combo = Gtk.ComboBoxText()
        ctrl.pack_start(self.owner_combo, False, False, 0)

        self.my_sort_combo = Gtk.ComboBoxText()
        for k, lbl in (("updated", "Recently Updated"), ("pushed", "Recently Pushed"), ("full_name", "Name")):
            self.my_sort_combo.append(k, lbl)
        self.my_sort_combo.set_active_id("updated")
        ctrl.pack_start(self.my_sort_combo, False, False, 0)

        btn_ref = Gtk.Button(label="Refresh Repos")
        btn_ref.set_can_focus(False)
        btn_ref.get_style_context().add_class("gem-os-seg-btn")
        btn_ref.connect("clicked", lambda *_: self.refresh_my_repos())
        ctrl.pack_start(btn_ref, False, False, 0)
        outer.pack_start(ctrl, False, False, 0)

        sw = Gtk.ScrolledWindow()
        sw.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.my_repos_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        sw.add(self.my_repos_box)
        outer.pack_start(sw, True, True, 0)
        return outer

    # ------------------------------------------------------------ Tab 3: Explore GitHub
    def _build_explore_tab(self) -> Any:
        Gtk = self._Gtk
        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)

        bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.search_entry = Gtk.SearchEntry()
        self.search_entry.set_placeholder_text("Search GitHub repositories (e.g. llama.cpp, operational metacognition)...")
        self.search_entry.set_hexpand(True)
        self.search_entry.connect("activate", lambda *_: self.run_repo_search())

        self.lang_entry = Gtk.Entry()
        self.lang_entry.set_placeholder_text("Language (opt)")
        self.lang_entry.set_width_chars(12)

        self.search_sort_combo = Gtk.ComboBoxText()
        for k, lbl in (("stars", "Stars"), ("updated", "Updated"), ("forks", "Forks")):
            self.search_sort_combo.append(k, lbl)
        self.search_sort_combo.set_active_id("stars")

        btn_go = Gtk.Button(label="Search GitHub")
        btn_go.set_can_focus(False)
        btn_go.get_style_context().add_class("gem-os-seg-btn")
        btn_go.connect("clicked", lambda *_: self.run_repo_search())

        bar.pack_start(self.search_entry, True, True, 0)
        bar.pack_start(self.lang_entry, False, False, 0)
        bar.pack_start(self.search_sort_combo, False, False, 0)
        bar.pack_start(btn_go, False, False, 0)
        outer.pack_start(bar, False, False, 0)

        sw = Gtk.ScrolledWindow()
        sw.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.explore_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        sw.add(self.explore_box)
        outer.pack_start(sw, True, True, 0)
        return outer

    # ------------------------------------------------------------ Tab 4: Local Git Repos
    def _build_local_repos_tab(self) -> Any:
        Gtk = self._Gtk
        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)

        bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.local_summary_lbl = Gtk.Label(label="Local Git repositories under ~/research", xalign=0)
        self.local_summary_lbl.get_style_context().add_class("gem-os-settings-sub")
        btn_scan = Gtk.Button(label="Rescan Local Repos")
        btn_scan.set_can_focus(False)
        btn_scan.get_style_context().add_class("gem-os-seg-btn")
        btn_scan.connect("clicked", lambda *_: self.refresh_local_repos())
        bar.pack_start(self.local_summary_lbl, True, True, 0)
        bar.pack_end(btn_scan, False, False, 0)
        outer.pack_start(bar, False, False, 0)

        sw = Gtk.ScrolledWindow()
        sw.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.local_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        sw.add(self.local_box)
        outer.pack_start(sw, True, True, 0)
        return outer

    # ------------------------------------------------------------ Actions & Sync
    def _notify_link_changed(self) -> None:
        if self._on_profile_link_changed is not None:
            try:
                self._on_profile_link_changed(self.get_status())
            except Exception:
                pass

    def get_status(self) -> dict[str, Any]:
        return get_github_link_status(
            manager=self.profile_manager,
            token_store_path=self.token_store_path,
            detect_fn=self._detect_cli_fn,
        )

    def open_linked_profile_web(self) -> None:
        st = self.get_status()
        url = str((st.get("github_profile") or {}).get("profile_url") or "") or GITHUB_WEB_BASE
        self._open_url_safe(url)

    def refresh(self) -> None:
        if self._destroyed:
            return
        st = self.get_status()
        gh = st["github_profile"]
        linked = bool(st["linked"])
        username = str(gh.get("username") or "")
        orgs = list(gh.get("orgs") or [])

        sc = self.link_badge.get_style_context()
        for cls in ("gem-gh-badge-ok", "gem-gh-badge-pink"):
            sc.remove_class(cls)
        if linked:
            if gh.get("verified"):
                self.link_badge.set_text(f"LINKED · @{username}")
                sc.add_class("gem-gh-badge-ok")
            else:
                self.link_badge.set_text(f"PUBLIC · @{username}")
                sc.add_class("gem-gh-badge-pink")
            org_tail = f" · Orgs: {', '.join(orgs)}" if orgs else ""
            self.banner_sub_lbl.set_text(
                f"GEM Profile: {st['profile_display_name']} -> {gh['profile_url']}{org_tail}"
            )
        else:
            self.link_badge.set_text("NOT LINKED")
            self.banner_sub_lbl.set_text(
                f"GEM Profile: {st['profile_display_name']} · Link your GitHub profile below for repos, orgs, and 1-click terminal cloning."
            )

        self.btn_open_profile.set_label(f"Open @{username}" if linked else "Open GitHub")
        self.btn_unlink.set_sensitive(linked and not st["workspace_locked"])
        self.btn_goto_repos.set_sensitive(linked)

        psc = self.profile_summary_card.get_style_context()
        psc.add_class("gem-gh-card-linked") if linked else psc.remove_class("gem-gh-card-linked")

        if linked:
            tok_txt = (
                f"Vault token: {st['token_masked']}" + (f" ({', '.join(gh.get('scopes') or [])})" if gh.get("scopes") else "")
                if st["has_vault_token"]
                else "Public handle only (no access token stored)"
            )
            org_txt = ", ".join(orgs) if orgs else "None reported"
            stats_line = (
                f"Public Repos: {gh.get('public_repos', 0)} · Followers: {gh.get('followers', 0)}\n"
                if (gh.get("public_repos") or gh.get("followers"))
                else ""
            )
            self.profile_detail_lbl.set_text(
                f"GEM Team Profile: {st['profile_display_name']} ({st['profile_id']})\n"
                f"GitHub User: @{username} ({gh.get('fullname') or username})\n"
                f"Profile URL: {gh['profile_url']}\n"
                f"{stats_line}"
                f"Organizations: {org_txt}\n"
                f"Auth Mode: {gh.get('auth_source') or 'linked'} · {tok_txt}\n"
                f"Linked At: {gh.get('linked_at') or 'now'}"
            )
        else:
            self.profile_detail_lbl.set_text(
                f"GEM Team Profile: {st['profile_display_name']} ({st['profile_id']})\n"
                "Status: Not yet linked to a GitHub account."
            )

        if st["local_cli_detected"]:
            self.cli_detect_lbl.set_text(
                f"Detected local GitHub credentials ({st['local_cli_source']}). Click below to verify via api.github.com/user and link to {st['profile_display_name']} (never alters gh CLI active account)."
            )
            self.btn_import_cli.set_sensitive(not st["workspace_locked"])
        else:
            self.cli_detect_lbl.set_text(
                "No local $GH_TOKEN, $GITHUB_TOKEN, or active `gh` CLI login detected."
            )
            self.btn_import_cli.set_sensitive(False)

        prev_owner = self.owner_combo.get_active_id() or ""
        self.owner_combo.remove_all()
        owners: list[str] = []
        if username:
            owners.append(username)
        for o in orgs:
            if o not in owners:
                owners.append(o)
        for o in owners:
            self.owner_combo.append(o, f"@{o}")
        if prev_owner and prev_owner in owners:
            self.owner_combo.set_active_id(prev_owner)
        elif owners:
            self.owner_combo.set_active_id(owners[0])

        if not self._my_repos_rows:
            self._render_repo_list(
                self.my_repos_box,
                [],
                empty_text=(
                    f"Click 'Refresh Repos' to load repositories for @{username}."
                    if linked
                    else "Link a GitHub profile in 'Profile & Link' to view your repositories."
                ),
            )
        if not self._explore_rows:
            self._render_repo_list(
                self.explore_box,
                [],
                empty_text="Enter a search query above and click Search GitHub.",
            )

    def import_local_cli_login(self, *, synchronous: bool = False) -> dict[str, Any] | None:
        if synchronous or _in_test_runner():
            res = link_github_from_local_cli(
                self.profile_manager,
                whoami_fn=self._whoami_fn,
                detect_fn=self._detect_cli_fn,
                token_store_path=self.token_store_path,
            )
            self._apply_link_result(res)
            return res

        self._emit_status("Verifying local GitHub CLI token...")

        def work() -> None:
            res = link_github_from_local_cli(
                self.profile_manager,
                whoami_fn=self._whoami_fn,
                detect_fn=self._detect_cli_fn,
                token_store_path=self.token_store_path,
            )
            if not self._destroyed:
                self._GLib.idle_add(self._apply_link_result, res)

        threading.Thread(target=work, daemon=True).start()
        return None

    def link_with_entered_token(self, *, synchronous: bool = False) -> dict[str, Any] | None:
        tok = self.token_entry.get_text().strip()
        if not tok:
            self._emit_status("Enter a GitHub access token (github_pat_... or ghp_...) first.")
            return {"ok": False, "error": "Token is empty."}
        if synchronous or _in_test_runner():
            res = link_github_with_token(
                self.profile_manager,
                tok,
                whoami_fn=self._whoami_fn,
                token_store_path=self.token_store_path,
            )
            if res.get("ok"):
                self.token_entry.set_text("")
            self._apply_link_result(res)
            return res

        self._emit_status("Verifying GitHub access token...")

        def work() -> None:
            res = link_github_with_token(
                self.profile_manager,
                tok,
                whoami_fn=self._whoami_fn,
                token_store_path=self.token_store_path,
            )
            if not self._destroyed:
                self._GLib.idle_add(self._finish_token_link, res)

        threading.Thread(target=work, daemon=True).start()
        return None

    def _finish_token_link(self, res: dict[str, Any]) -> bool:
        if self._destroyed:
            return False
        if res.get("ok"):
            self.token_entry.set_text("")
        self._apply_link_result(res)
        return False

    def link_with_entered_handle(self) -> dict[str, Any]:
        handle = self.handle_entry.get_text().strip()
        res = link_github_by_handle(self.profile_manager, handle, fetch_public=not _in_test_runner())
        if res.get("ok"):
            self.handle_entry.set_text("")
        self._apply_link_result(res)
        return res

    def unlink_current_profile(self) -> dict[str, Any]:
        res = unlink_profile_github(self.profile_manager, token_store_path=self.token_store_path)
        self._my_repos_rows = []
        self._apply_link_result(res)
        return res

    def _apply_link_result(self, res: dict[str, Any]) -> bool:
        if self._destroyed:
            return False
        msg = str(res.get("message") or res.get("error") or "")
        if msg:
            self._emit_status(msg)
        self.refresh()
        self._notify_link_changed()
        return False

    def refresh_my_repos(self) -> None:
        st = self.get_status()
        gh = st["github_profile"]
        owner = self.owner_combo.get_active_id() or str(gh.get("username") or "")
        sort = self.my_sort_combo.get_active_id() or "updated"
        if not owner:
            self._emit_status("Link a GitHub profile first to browse your repos.")
            return
        if _in_test_runner():
            self._emit_status(f"Test guard: ready to fetch GitHub repos for @{owner}.")
            return
        tok, _ = resolve_active_github_token(
            manager=self.profile_manager,
            token_store_path=self.token_store_path,
            allow_global_fallback=False,
        )
        auth_user = str(gh.get("username") or "") if gh.get("verified") else ""
        self._emit_status(f"Loading GitHub repositories for @{owner}...")

        def work() -> None:
            try:
                rows = fetch_github_repos(owner, token=tok, authenticated_user=auth_user, sort=sort, limit=40)
                err = ""
            except Exception as exc:
                rows = []
                err = f"Failed to fetch GitHub repos for @{owner}: {exc}"
            if not self._destroyed:
                self._GLib.idle_add(self._apply_my_repos, owner, rows, err)

        threading.Thread(target=work, daemon=True).start()

    def _apply_my_repos(self, owner: str, rows: list[dict[str, Any]], err: str) -> bool:
        if self._destroyed:
            return False
        self._my_repos_rows = list(rows)
        if err:
            self._emit_status(err)
            self._render_repo_list(self.my_repos_box, [], empty_text=err)
        else:
            self._emit_status(f"Loaded {len(rows)} repositories for @{owner}.")
            self._render_repo_list(self.my_repos_box, rows, empty_text=f"No repositories found under @{owner}.")
        return False

    def run_repo_search(self) -> None:
        q = self.search_entry.get_text().strip()
        lang = self.lang_entry.get_text().strip()
        sort = self.search_sort_combo.get_active_id() or "stars"
        if not q:
            self._emit_status("Enter a search query for GitHub.")
            return
        if _in_test_runner():
            self._emit_status(f"Test guard: GitHub search ready for '{q}'.")
            return
        tok, _ = resolve_active_github_token(
            manager=self.profile_manager,
            token_store_path=self.token_store_path,
            allow_global_fallback=True,
        )
        self._emit_status(f"Searching GitHub repositories for '{q}'...")

        def work() -> None:
            try:
                rows = search_github_repos(q, token=tok, sort=sort, language=lang, limit=25)
                err = ""
            except Exception as exc:
                rows = []
                err = f"GitHub search failed: {exc}"
            if not self._destroyed:
                self._GLib.idle_add(self._apply_explore_results, q, rows, err)

        threading.Thread(target=work, daemon=True).start()

    def _apply_explore_results(self, query: str, rows: list[dict[str, Any]], err: str) -> bool:
        if self._destroyed:
            return False
        self._explore_rows = list(rows)
        if err:
            self._emit_status(err)
            self._render_repo_list(self.explore_box, [], empty_text=err)
        else:
            self._emit_status(f"Found {len(rows)} repositories matching '{query}'.")
            self._render_repo_list(self.explore_box, rows, empty_text=f"No repositories matched '{query}'.")
        return False

    def _render_repo_list(self, container: Any, rows: list[dict[str, Any]], *, empty_text: str) -> None:
        Gtk = self._Gtk
        for ch in list(container.get_children()):
            container.remove(ch)
        if not rows:
            lbl = Gtk.Label(label=empty_text, xalign=0)
            lbl.set_line_wrap(True)
            lbl.get_style_context().add_class("gem-os-settings-sub")
            container.pack_start(lbl, False, False, 4)
            container.show_all()
            return

        for r in rows:
            card = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
            card.get_style_context().add_class("gem-gh-card")

            col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
            top = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
            nl = Gtk.Label(label=str(r["full_name"]), xalign=0)
            nl.get_style_context().add_class("gem-os-app-label")
            top.pack_start(nl, False, False, 0)

            for badge_txt, cls in (
                ("PRIVATE" if r.get("private") else "", "gem-gh-badge-pink"),
                ("ARCHIVED" if r.get("archived") else "", "gem-gh-badge-pink"),
                ("FORK" if r.get("fork") else "", "gem-gh-badge-ok"),
                (str(r.get("language") or ""), "gem-gh-badge-ok"),
            ):
                if badge_txt:
                    bl = Gtk.Label(label=badge_txt)
                    bl.get_style_context().add_class("gem-gh-badge")
                    bl.get_style_context().add_class(cls)
                    top.pack_start(bl, False, False, 0)

            col.pack_start(top, False, False, 0)
            if r.get("description"):
                dl = Gtk.Label(label=str(r["description"]), xalign=0)
                dl.set_line_wrap(True)
                dl.get_style_context().add_class("gem-os-settings-sub")
                col.pack_start(dl, False, False, 0)

            meta_parts = [
                f"Stars: {_format_count(int(r.get('stars') or 0))}",
                f"Forks: {_format_count(int(r.get('forks') or 0))}",
                f"License: {r.get('license') or 'none'}",
                f"Branch: {r.get('default_branch') or 'main'}",
            ]
            if r.get("updated_at"):
                meta_parts.append(f"Updated {r['updated_at']}")
            ml = Gtk.Label(label=" · ".join(meta_parts), xalign=0)
            ml.get_style_context().add_class("gem-os-settings-sub")
            col.pack_start(ml, False, False, 0)
            card.pack_start(col, True, True, 0)

            act = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
            act.set_valign(Gtk.Align.CENTER)
            b_cl = Gtk.Button(label="Clone")
            b_cl.set_can_focus(False)
            b_cl.get_style_context().add_class("gem-os-seg-btn")
            b_cl.connect("clicked", lambda _w, u=str(r["clone_url"]): self._clone_in_terminal(u))
            b_cp = Gtk.Button(label="Copy URL")
            b_cp.set_can_focus(False)
            b_cp.get_style_context().add_class("gem-os-seg-btn")
            b_cp.connect("clicked", lambda _w, u=str(r["html_url"]): self._copy_text(u, "Copied GitHub URL"))
            b_web = Gtk.Button(label="Open")
            b_web.set_can_focus(False)
            b_web.get_style_context().add_class("gem-os-seg-btn")
            b_web.connect("clicked", lambda _w, u=str(r["html_url"]): self._open_url_safe(u))
            act.pack_start(b_cl, False, False, 0)
            act.pack_start(b_cp, False, False, 0)
            act.pack_start(b_web, False, False, 0)
            card.pack_end(act, False, False, 0)
            container.pack_start(card, False, False, 0)

        container.show_all()

    def refresh_local_repos(self) -> list[dict[str, Any]]:
        Gtk = self._Gtk
        repos = scan_local_git_repos()
        if self._destroyed:
            return repos
        self.local_summary_lbl.set_text(f"Found {len(repos)} local Git repositories under ~/research")
        for ch in list(self.local_box.get_children()):
            self.local_box.remove(ch)

        if not repos:
            lbl = Gtk.Label(label="No local git repositories detected under ~/research.", xalign=0)
            lbl.get_style_context().add_class("gem-os-settings-sub")
            self.local_box.pack_start(lbl, False, False, 4)
        else:
            for item in repos:
                card = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
                card.get_style_context().add_class("gem-gh-card")
                col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
                tl = Gtk.Label(label=f"{item['name']}  ({item['branch']})", xalign=0)
                tl.get_style_context().add_class("gem-os-app-label")
                sl = Gtk.Label(label=item["remote"] or item["path"], xalign=0)
                sl.set_ellipsize(3)
                sl.get_style_context().add_class("gem-os-settings-sub")
                col.pack_start(tl, False, False, 0)
                col.pack_start(sl, False, False, 0)
                card.pack_start(col, True, True, 0)

                act = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
                act.set_valign(Gtk.Align.CENTER)
                b_cd = Gtk.Button(label="Terminal")
                b_cd.set_can_focus(False)
                b_cd.get_style_context().add_class("gem-os-seg-btn")
                b_cd.connect("clicked", lambda _w, p=item["path"]: self._on_run_in_terminal and self._on_run_in_terminal(f"cd '{p}' && git status -sb"))
                act.pack_start(b_cd, False, False, 0)
                if item["web_url"]:
                    b_open = Gtk.Button(label="Open Remote")
                    b_open.set_can_focus(False)
                    b_open.get_style_context().add_class("gem-os-seg-btn")
                    b_open.connect("clicked", lambda _w, u=item["web_url"]: self._open_url_safe(u))
                    act.pack_start(b_open, False, False, 0)
                card.pack_end(act, False, False, 0)
                self.local_box.pack_start(card, False, False, 0)

        self.local_box.show_all()
        return repos


__all__ = [
    "GITHUB_API_BASE",
    "GITHUB_APP_CSS",
    "GITHUB_CONTRACT",
    "GITHUB_TOKENS_STORE_PATH",
    "GITHUB_WEB_BASE",
    "GemGitHubAppView",
    "GithubTokenVault",
    "build_github_profile_url",
    "detect_local_gh_cli_token",
    "fetch_github_public_profile",
    "fetch_github_repos",
    "get_github_link_status",
    "link_github_by_handle",
    "link_github_from_local_cli",
    "link_github_with_token",
    "normalize_github_handle",
    "parse_github_repo_items",
    "parse_github_user_payload",
    "redact_github_token",
    "resolve_active_github_token",
    "scan_local_git_repos",
    "search_github_repos",
    "unlink_profile_github",
    "validate_github_token_format",
    "verify_github_token_whoami",
]
