"""Native Hugging Face Hub Studio & Per-Profile Account Linking for GEM OS.

Provides:
  1. Per-GEM-profile Hugging Face account linking with strict secret separation:
       - Non-secret profile metadata (username, fullname, orgs, profile_url,
         auth_source, verified, linked_at) is persisted on the active GEM Team
         Profile inside ``~/.local/share/caustic/team_profiles.json`` (0600).
       - Raw Hugging Face access tokens (``hf_...``) are NEVER stored in
         ``team_profiles.json``, session WAL logs, or CLI JSON output; they
         live strictly in an owner-only (0600) token vault at
         ``~/.local/share/caustic/hf_tokens.json``.
  2. Three clean ways to link a GEM Team Profile to Hugging Face:
       - One-click import from an existing local Hugging Face CLI login
         (``HF_TOKEN`` or ``~/.cache/huggingface/token``) with live ``whoami-v2``
         verification.
       - Direct Hugging Face Access Token verification and linking (with optional
         explicit sync to ``~/.cache/huggingface/token`` for local CLI tools).
       - Public profile handle linking (``@username`` or profile URL, zero token
         required) for read-only browsing of public models, datasets, and spaces.
  3. Native GTK3 Hugging Face Hub Studio (``GemHuggingFaceAppView``) with 4 tabs:
       - Profile & Link
       - My Repos (Models, Datasets, Spaces across linked user and organizations)
       - Explore Hub (live search with GGUF filter, RAM fit badges, and 1-click
         download into GEM's Model Rack using the linked profile's token)
       - Local Cache (GEM downloaded GGUFs + ~/.cache/huggingface/hub overview)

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
import threading
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Callable, Mapping

from .ccpm_kernel import constitutional_metadata
from .gem_profiles_app import GemProfileManager
from .models_hub import (
    download_huggingface_model,
    get_available_ram_gb,
    get_models_dir,
    ram_fit_status,
)

HUGGINGFACE_CONTRACT: str = "gem-huggingface/v1.0"
HF_WEB_BASE: str = "https://huggingface.co"
HF_API_BASE: str = "https://huggingface.co/api"
HF_TOKENS_STORE_PATH: Path = Path.home() / ".local" / "share" / "caustic" / "hf_tokens.json"

MAX_HF_TOKEN_CHARS: int = 512
_HF_HANDLE_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
_HF_RESERVED_SEGMENTS = frozenset({
    "models",
    "datasets",
    "spaces",
    "docs",
    "settings",
    "organizations",
    "login",
    "join",
    "api",
    "blog",
    "papers",
    "collections",
    "pricing",
    "enterprise",
})

HUGGINGFACE_APP_CSS: str = """
.gem-hf-banner {
    padding: 14px 16px;
    border-radius: 12px;
    border: 1px solid alpha(#60A5FA, 0.36);
    background: linear-gradient(135deg, alpha(#3B82F6, 0.12), alpha(#EC4899, 0.10));
}
.gem-hf-card {
    padding: 12px 14px;
    border-radius: 11px;
    border: 1px solid alpha(@theme_fg_color, 0.13);
    background: alpha(@theme_fg_color, 0.032);
}
.gem-hf-card:hover {
    border-color: alpha(#60A5FA, 0.45);
    background: alpha(@theme_fg_color, 0.055);
}
.gem-hf-card-linked {
    border-color: alpha(#60A5FA, 0.58);
    border-left: 3px solid #60A5FA;
    background: alpha(#3B82F6, 0.09);
}
.gem-hf-badge {
    font-size: 10px;
    font-weight: 700;
    padding: 2px 8px;
    border-radius: 999px;
    border: 1px solid alpha(@theme_fg_color, 0.22);
}
.gem-hf-badge-ok {
    border-color: alpha(#60A5FA, 0.60);
    color: #60A5FA;
}
.gem-hf-badge-pink {
    border-color: alpha(#EC4899, 0.60);
    color: #F472B6;
}
.gem-hf-tab-btn {
    padding: 6px 12px;
    border-radius: 8px;
    border: 1px solid alpha(@theme_fg_color, 0.14);
    background: alpha(@theme_fg_color, 0.035);
    background-image: none;
    box-shadow: none;
    font-size: 12px;
    font-weight: 600;
}
.gem-hf-tab-btn:hover {
    border-color: alpha(#60A5FA, 0.55);
    background: alpha(#3B82F6, 0.12);
}
.gem-hf-tab-active {
    border-color: alpha(#EC4899, 0.65);
    background: alpha(#EC4899, 0.16);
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


def redact_hf_token(token: str) -> str:
    """Return a non-reversible masked fingerprint of a Hugging Face token."""
    raw = str(token or "").strip()
    if not raw:
        return ""
    if len(raw) <= 8:
        return "***"
    prefix = raw[:3] if raw.startswith("hf_") else raw[:2]
    return f"{prefix}...{raw[-4:]}"


def validate_hf_token_format(token: str) -> tuple[bool, str]:
    """Validate basic structural hygiene for an access token before network use."""
    raw = str(token or "").strip()
    if not raw:
        return False, "Hugging Face token cannot be empty."
    if len(raw) > MAX_HF_TOKEN_CHARS:
        return False, f"Token exceeds {MAX_HF_TOKEN_CHARS} character limit."
    if any(ord(ch) < 33 or ord(ch) > 126 for ch in raw):
        return False, "Token contains whitespace or non-ASCII control characters."
    if len(raw) < 10:
        return False, "Token appears too short to be a valid Hugging Face access token."
    return True, ""


def normalize_hf_handle(raw_value: str) -> str:
    """Normalize a Hugging Face username, @handle, or profile URL into a clean handle.

    Returns an empty string when the input is invalid or points to a reserved path.
    """
    val = str(raw_value or "").strip()
    if not val:
        return ""
    if val.startswith(("http://", "https://")):
        parsed = urllib.parse.urlparse(val)
        host = (parsed.hostname or "").lower()
        if host not in ("huggingface.co", "www.huggingface.co"):
            return ""
        parts = [p for p in parsed.path.split("/") if p]
        if not parts:
            return ""
        val = parts[0]
    val = val.lstrip("@").strip()
    if not val or val.lower() in _HF_RESERVED_SEGMENTS:
        return ""
    if not _HF_HANDLE_RE.match(val):
        return ""
    return val


def build_hf_profile_url(username: str) -> str:
    clean = normalize_hf_handle(username)
    return f"{HF_WEB_BASE}/{clean}" if clean else HF_WEB_BASE


def get_local_cli_hf_token_path() -> Path:
    """Return the standard huggingface_hub local CLI token path."""
    hf_home = os.environ.get("HF_HOME", "").strip()
    if hf_home:
        return Path(hf_home).expanduser() / "token"
    xdg_cache = os.environ.get("XDG_CACHE_HOME", "").strip()
    if xdg_cache:
        return Path(xdg_cache).expanduser() / "huggingface" / "token"
    return Path.home() / ".cache" / "huggingface" / "token"


def detect_local_cli_hf_token(*, cli_token_path: Path | None = None) -> tuple[str, str]:
    """Detect an existing local Hugging Face CLI token from env or ~/.cache/huggingface/token.

    Returns ``(token, source_label)`` where ``source_label`` is ``env:HF_TOKEN``,
    ``file:<path>``, or ``""``.
    """
    for env_name in ("HF_TOKEN", "HUGGING_FACE_HUB_TOKEN"):
        val = str(os.environ.get(env_name) or "").strip()
        if val:
            return val, f"env:{env_name}"
    tok_path = cli_token_path or get_local_cli_hf_token_path()
    try:
        if tok_path.is_file():
            val = tok_path.read_text(encoding="utf-8", errors="ignore").strip()
            if val:
                return val, f"file:{tok_path}"
    except OSError:
        pass
    return "", ""


def write_local_cli_hf_token(token: str, *, cli_token_path: Path | None = None) -> Path:
    """Explicitly sync a verified token to standard ~/.cache/huggingface/token (0600)."""
    tok_path = cli_token_path or get_local_cli_hf_token_path()
    tok_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = tok_path.with_suffix(".tmp")
    fd = os.open(str(tmp), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(token.strip())
    finally:
        _ensure_0600(tmp)
    os.replace(tmp, tok_path)
    _ensure_0600(tok_path)
    return tok_path


class HfTokenVault:
    """Owner-only (0600) per-GEM-profile Hugging Face token store.

    Keeps access tokens strictly separate from team_profiles.json so workspace
    profile metadata can be inspected or synced without exposing raw secrets.
    """

    def __init__(self, store_path: Path | None = None) -> None:
        self.store_path: Path = store_path or HF_TOKENS_STORE_PATH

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
        ok, err = validate_hf_token_format(tok)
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


def resolve_active_hf_token(
    *,
    manager: GemProfileManager | None = None,
    profile_id: str | None = None,
    token_store_path: Path | None = None,
    cli_token_path: Path | None = None,
    allow_global_fallback: bool = True,
) -> tuple[str, str]:
    """Resolve the active Hugging Face access token for a GEM profile.

    Returns ``(token, source)`` where ``source`` is ``"profile_vault"``,
    ``"local_cli"``, or ``""``. Never leaks tokens into exceptions.
    """
    mgr = manager or GemProfileManager()
    prof = mgr.get_profile(profile_id) if profile_id else mgr.active_profile()
    pid = str((prof or {}).get("id") or "")
    hf_meta = (prof or {}).get("hf_profile") if isinstance(prof, dict) else None
    auth_source = str((hf_meta or {}).get("auth_source") or "") if isinstance(hf_meta, dict) else ""

    if pid:
        vault = HfTokenVault(store_path=token_store_path)
        vault_tok = vault.get_token(pid)
        if vault_tok:
            return vault_tok, "profile_vault"

    if auth_source == "local_cli" or allow_global_fallback:
        cli_tok, _src = detect_local_cli_hf_token(cli_token_path=cli_token_path)
        if cli_tok:
            return cli_tok, "local_cli"

    return "", ""


def _hf_api_get_json(path_and_query: str, *, token: str = "", timeout: float = 8.0) -> Any:
    """Perform a strictly HTTPS Hugging Face API GET request."""
    clean_path = "/" + str(path_and_query or "").lstrip("/")
    url = f"{HF_API_BASE}{clean_path}"
    from .gem_defense_security import assert_url_allowed_under_airgap

    assert_url_allowed_under_airgap(url)
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme != "https" or parsed.hostname != "huggingface.co":
        raise ValueError("Refused non-Hugging-Face API URL.")
    headers = {
        "User-Agent": "GEM-Research-Workbench/2.9",
        "Accept": "application/json",
    }
    if token:
        headers["Authorization"] = f"Bearer {token.strip()}"
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def parse_whoami_payload(payload: Mapping[str, Any]) -> dict[str, Any]:
    """Normalize a Hugging Face ``/api/whoami-v2`` JSON response cleanly."""
    username = normalize_hf_handle(str(payload.get("name") or ""))
    fullname = str(payload.get("fullname") or username).strip()[:80]
    orgs_raw = payload.get("orgs") if isinstance(payload.get("orgs"), list) else []
    orgs: list[str] = []
    for item in orgs_raw:
        if isinstance(item, Mapping):
            oname = normalize_hf_handle(str(item.get("name") or ""))
            if oname and oname not in orgs:
                orgs.append(oname)
    auth = payload.get("auth") if isinstance(payload.get("auth"), Mapping) else {}
    access_tok = auth.get("accessToken") if isinstance(auth.get("accessToken"), Mapping) else {}
    token_role = str(access_tok.get("role") or auth.get("type") or "access_token").strip()[:32]
    token_name = str(access_tok.get("displayName") or "").strip()[:64]
    return {
        "ok": bool(username),
        "username": username,
        "fullname": fullname,
        "avatar_url": str(payload.get("avatarUrl") or "").strip(),
        "orgs": orgs,
        "token_role": token_role,
        "token_name": token_name,
        "profile_url": build_hf_profile_url(username),
        "error": "" if username else "Hugging Face whoami response missing username.",
    }


def verify_hf_token_whoami(token: str, *, timeout: float = 8.0) -> dict[str, Any]:
    """Verify a Hugging Face token via ``https://huggingface.co/api/whoami-v2``."""
    ok, err = validate_hf_token_format(token)
    if not ok:
        return {"ok": False, "error": err, "username": "", "fullname": "", "orgs": [], "profile_url": ""}
    try:
        raw = _hf_api_get_json("/whoami-v2", token=token, timeout=timeout)
        if not isinstance(raw, Mapping):
            return {"ok": False, "error": "Unexpected response from Hugging Face whoami.", "username": "", "fullname": "", "orgs": [], "profile_url": ""}
        return parse_whoami_payload(raw)
    except urllib.error.HTTPError as exc:
        if exc.code in (401, 403):
            return {"ok": False, "error": "Hugging Face rejected this token (HTTP 401/403). Check token validity and scopes.", "username": "", "fullname": "", "orgs": [], "profile_url": ""}
        return {"ok": False, "error": f"Hugging Face API error (HTTP {exc.code}).", "username": "", "fullname": "", "orgs": [], "profile_url": ""}
    except Exception as exc:
        return {"ok": False, "error": f"Could not reach Hugging Face: {exc}", "username": "", "fullname": "", "orgs": [], "profile_url": ""}


def link_profile_with_token(
    manager: GemProfileManager,
    token: str,
    *,
    profile_id: str | None = None,
    sync_cli_cache: bool = False,
    whoami_fn: Callable[[str], Mapping[str, Any]] | None = None,
    token_store_path: Path | None = None,
    cli_token_path: Path | None = None,
) -> dict[str, Any]:
    """Verify a Hugging Face access token and link the verified profile to a GEM Team Profile."""
    if manager.locked:
        return {"ok": False, "error": "Unlock the workspace before linking a Hugging Face profile."}
    target = manager.get_profile(profile_id) if profile_id else manager.active_profile()
    if target is None:
        return {"ok": False, "error": "Target GEM profile not found."}
    pid = str(target.get("id") or "")
    if pid != manager.active_profile().get("id") and not manager.is_active_admin():
        return {"ok": False, "error": "Only an Admin can link Hugging Face on another team member's profile."}

    valid, verr = validate_hf_token_format(token)
    if not valid:
        return {"ok": False, "error": verr}

    checker = whoami_fn or verify_hf_token_whoami
    who = dict(checker(token.strip()))
    if not who.get("ok") or not who.get("username"):
        return {"ok": False, "error": str(who.get("error") or "Failed to verify Hugging Face token.")}

    vault = HfTokenVault(store_path=token_store_path)
    vault.set_token(pid, token.strip())
    synced_cli_path = ""
    if sync_cli_cache:
        synced_cli_path = str(write_local_cli_hf_token(token.strip(), cli_token_path=cli_token_path))

    hf_meta = {
        "username": str(who["username"]),
        "fullname": str(who.get("fullname") or who["username"]),
        "profile_url": build_hf_profile_url(str(who["username"])),
        "orgs": list(who.get("orgs") or []),
        "auth_source": "token",
        "token_role": str(who.get("token_role") or "access_token"),
        "verified": True,
        "linked_at": _now_iso(),
    }
    ok_save, msg = manager.set_huggingface_profile(pid, hf_meta)
    if not ok_save:
        vault.delete_token(pid)
        return {"ok": False, "error": msg}

    return {
        "ok": True,
        "message": f"Linked Hugging Face @{hf_meta['username']} to {target.get('display_name', pid)}.",
        "profile_id": pid,
        "hf_profile": hf_meta,
        "token_masked": redact_hf_token(token),
        "synced_cli_path": synced_cli_path,
        "constitutional": constitutional_metadata(),
    }


def link_profile_from_local_cli(
    manager: GemProfileManager,
    *,
    profile_id: str | None = None,
    whoami_fn: Callable[[str], Mapping[str, Any]] | None = None,
    token_store_path: Path | None = None,
    cli_token_path: Path | None = None,
) -> dict[str, Any]:
    """Import and verify the existing local HF CLI token (~/.cache/huggingface/token or $HF_TOKEN)."""
    if manager.locked:
        return {"ok": False, "error": "Unlock the workspace before linking a Hugging Face profile."}
    tok, src = detect_local_cli_hf_token(cli_token_path=cli_token_path)
    if not tok:
        return {
            "ok": False,
            "error": "No local Hugging Face CLI login found ($HF_TOKEN or ~/.cache/huggingface/token). Paste a token or link a public handle instead.",
        }
    target = manager.get_profile(profile_id) if profile_id else manager.active_profile()
    if target is None:
        return {"ok": False, "error": "Target GEM profile not found."}
    pid = str(target.get("id") or "")
    if pid != manager.active_profile().get("id") and not manager.is_active_admin():
        return {"ok": False, "error": "Only an Admin can link Hugging Face on another team member's profile."}

    checker = whoami_fn or verify_hf_token_whoami
    who = dict(checker(tok))
    if not who.get("ok") or not who.get("username"):
        return {"ok": False, "error": str(who.get("error") or "Local HF CLI token failed verification.")}

    vault = HfTokenVault(store_path=token_store_path)
    vault.set_token(pid, tok)

    hf_meta = {
        "username": str(who["username"]),
        "fullname": str(who.get("fullname") or who["username"]),
        "profile_url": build_hf_profile_url(str(who["username"])),
        "orgs": list(who.get("orgs") or []),
        "auth_source": "local_cli",
        "token_role": str(who.get("token_role") or "access_token"),
        "verified": True,
        "linked_at": _now_iso(),
    }
    ok_save, msg = manager.set_huggingface_profile(pid, hf_meta)
    if not ok_save:
        vault.delete_token(pid)
        return {"ok": False, "error": msg}

    return {
        "ok": True,
        "message": f"Imported local HF CLI login (@{hf_meta['username']}) into {target.get('display_name', pid)}.",
        "profile_id": pid,
        "source": src,
        "hf_profile": hf_meta,
        "token_masked": redact_hf_token(tok),
        "constitutional": constitutional_metadata(),
    }


def link_profile_by_handle(
    manager: GemProfileManager,
    handle_or_url: str,
    *,
    profile_id: str | None = None,
    fullname: str = "",
    orgs: list[str] | None = None,
) -> dict[str, Any]:
    """Link a public Hugging Face handle or profile URL (read-only, zero token required)."""
    if manager.locked:
        return {"ok": False, "error": "Unlock the workspace before linking a Hugging Face profile."}
    username = normalize_hf_handle(handle_or_url)
    if not username:
        return {
            "ok": False,
            "error": "Enter a valid Hugging Face username (e.g. Frontal-Lobe) or https://huggingface.co/<username> URL.",
        }
    target = manager.get_profile(profile_id) if profile_id else manager.active_profile()
    if target is None:
        return {"ok": False, "error": "Target GEM profile not found."}
    pid = str(target.get("id") or "")
    clean_orgs = [o for o in (normalize_hf_handle(x) for x in (orgs or [])) if o]
    hf_meta = {
        "username": username,
        "fullname": str(fullname or username).strip()[:80],
        "profile_url": build_hf_profile_url(username),
        "orgs": clean_orgs,
        "auth_source": "public_handle",
        "token_role": "read_public",
        "verified": False,
        "linked_at": _now_iso(),
    }
    ok_save, msg = manager.set_huggingface_profile(pid, hf_meta)
    if not ok_save:
        return {"ok": False, "error": msg}
    return {
        "ok": True,
        "message": f"Linked public Hugging Face profile @{username} to {target.get('display_name', pid)}.",
        "profile_id": pid,
        "hf_profile": hf_meta,
        "constitutional": constitutional_metadata(),
    }


def unlink_profile_huggingface(
    manager: GemProfileManager,
    *,
    profile_id: str | None = None,
    token_store_path: Path | None = None,
) -> dict[str, Any]:
    """Unlink Hugging Face metadata and remove any stored vault token for the GEM profile."""
    if manager.locked:
        return {"ok": False, "error": "Unlock the workspace before unlinking a Hugging Face profile."}
    target = manager.get_profile(profile_id) if profile_id else manager.active_profile()
    if target is None:
        return {"ok": False, "error": "Target GEM profile not found."}
    pid = str(target.get("id") or "")
    ok_clr, msg = manager.clear_huggingface_profile(pid)
    if not ok_clr:
        return {"ok": False, "error": msg}
    vault = HfTokenVault(store_path=token_store_path)
    removed_tok = vault.delete_token(pid)
    return {
        "ok": True,
        "message": f"Unlinked Hugging Face from {target.get('display_name', pid)}.",
        "profile_id": pid,
        "token_removed": removed_tok,
        "constitutional": constitutional_metadata(),
    }


def get_hf_link_status(
    *,
    manager: GemProfileManager | None = None,
    profile_id: str | None = None,
    token_store_path: Path | None = None,
    cli_token_path: Path | None = None,
) -> dict[str, Any]:
    """Return redacted Hugging Face linking status for the active (or specified) GEM profile."""
    mgr = manager or GemProfileManager()
    prof = mgr.get_profile(profile_id) if profile_id else mgr.active_profile()
    pid = str((prof or {}).get("id") or "")
    dname = str((prof or {}).get("display_name") or pid)
    hf_meta = dict((prof or {}).get("hf_profile") or {})
    username = str(hf_meta.get("username") or "")
    vault = HfTokenVault(store_path=token_store_path)
    vault_tok = vault.get_token(pid) if pid else ""
    cli_tok, cli_src = detect_local_cli_hf_token(cli_token_path=cli_token_path)
    return {
        "contract": HUGGINGFACE_CONTRACT,
        "profile_id": pid,
        "profile_display_name": dname,
        "workspace_locked": mgr.locked,
        "linked": bool(username),
        "hf_profile": {
            "username": username,
            "fullname": str(hf_meta.get("fullname") or ""),
            "profile_url": str(hf_meta.get("profile_url") or (build_hf_profile_url(username) if username else "")),
            "orgs": list(hf_meta.get("orgs") or []),
            "auth_source": str(hf_meta.get("auth_source") or ""),
            "token_role": str(hf_meta.get("token_role") or ""),
            "verified": bool(hf_meta.get("verified", False)),
            "linked_at": str(hf_meta.get("linked_at") or ""),
        },
        "has_vault_token": bool(vault_tok),
        "token_masked": redact_hf_token(vault_tok),
        "local_cli_detected": bool(cli_tok),
        "local_cli_source": cli_src if cli_tok else "",
        "constitutional": constitutional_metadata(),
    }


def parse_hf_repo_items(
    raw_items: list[dict[str, Any]],
    *,
    kind: str = "models",
    avail_ram_gb: float | None = None,
) -> list[dict[str, Any]]:
    """Normalize Hugging Face API repo rows across models, datasets, and spaces."""
    avail = avail_ram_gb if avail_ram_gb is not None else get_available_ram_gb()
    norm_kind = kind if kind in ("models", "datasets", "spaces") else "models"
    prefix = "" if norm_kind == "models" else f"{norm_kind}/"
    from zoe_mode.providers import estimate_model_scale_b, infer_model_family

    out: list[dict[str, Any]] = []
    for it in raw_items:
        if not isinstance(it, Mapping):
            continue
        rid = str(it.get("id") or it.get("modelId") or "").strip()
        if not rid:
            continue
        tags = [str(t) for t in (it.get("tags") or [])]
        lic = next((t.split(":", 1)[1] for t in tags if t.startswith("license:")), "unknown")
        is_gguf = (norm_kind == "models") and (("gguf" in tags) or ("gguf" in rid.lower()))
        scale_b = estimate_model_scale_b(rid) if norm_kind == "models" else 0.0
        approx_gb = round(scale_b * 0.62, 1) if scale_b else 0.0
        ram_fit = ram_fit_status(approx_gb, avail) if approx_gb else ("FITS" if norm_kind != "models" else "UNKNOWN")
        out.append({
            "id": rid,
            "spec": f"hf/{rid}" if norm_kind == "models" else f"hf-{norm_kind[:-1]}/{rid}",
            "kind": norm_kind,
            "family": infer_model_family(rid) if norm_kind == "models" else norm_kind[:-1],
            "private": bool(it.get("private", False)),
            "gated": bool(it.get("gated", False)),
            "downloads": int(it.get("downloads") or 0),
            "likes": int(it.get("likes") or 0),
            "license": lic,
            "pipeline_tag": str(it.get("pipeline_tag") or it.get("sdk") or "").strip(),
            "last_modified": str(it.get("lastModified") or it.get("last_modified") or "")[:10],
            "gguf": is_gguf,
            "approx_gb": approx_gb,
            "ram_fit": ram_fit,
            "url": f"{HF_WEB_BASE}/{prefix}{rid}",
        })
    return out


def fetch_hf_profile_repos(
    owner: str,
    *,
    kind: str = "models",
    token: str = "",
    limit: int = 30,
    timeout: float = 8.0,
) -> list[dict[str, Any]]:
    """Fetch public (and private, when authenticated) repos owned by a HF user or org."""
    clean_owner = normalize_hf_handle(owner)
    if not clean_owner:
        return []
    norm_kind = kind if kind in ("models", "datasets", "spaces") else "models"
    qs = urllib.parse.urlencode({
        "author": clean_owner,
        "limit": max(1, min(int(limit), 100)),
        "sort": "lastModified",
        "direction": -1,
    })
    raw = _hf_api_get_json(f"/{norm_kind}?{qs}", token=token, timeout=timeout)
    return parse_hf_repo_items(raw if isinstance(raw, list) else [], kind=norm_kind)


def search_hf_hub(
    query: str,
    *,
    kind: str = "models",
    token: str = "",
    gguf_only: bool = False,
    sort: str = "downloads",
    limit: int = 25,
    timeout: float = 8.0,
) -> list[dict[str, Any]]:
    """Search Hugging Face Hub Models, Datasets, or Spaces."""
    norm_kind = kind if kind in ("models", "datasets", "spaces") else "models"
    sort_key = sort if sort in ("downloads", "likes", "lastModified") else "downloads"
    params: dict[str, Any] = {
        "search": str(query or "").strip(),
        "limit": max(1, min(int(limit), 50)),
        "sort": sort_key,
        "direction": -1,
    }
    if norm_kind == "models" and gguf_only:
        params["filter"] = "gguf"
    qs = urllib.parse.urlencode(params)
    raw = _hf_api_get_json(f"/{norm_kind}?{qs}", token=token, timeout=timeout)
    return parse_hf_repo_items(raw if isinstance(raw, list) else [], kind=norm_kind)


def scan_local_hf_cache(
    *,
    models_dir: Path | None = None,
    hf_cache_dir: Path | None = None,
) -> dict[str, Any]:
    """Read-only inventory of local GEM GGUF pulls and ~/.cache/huggingface/hub repos."""
    mdir = Path(models_dir) if models_dir else get_models_dir()
    gem_models: list[dict[str, Any]] = []
    gem_bytes = 0
    if mdir.is_dir():
        for gguf in sorted(mdir.rglob("*.gguf")):
            try:
                sz = gguf.stat().st_size
            except OSError:
                continue
            gem_bytes += sz
            man_path = gguf.parent / "manifest.json"
            repo = ""
            sha = ""
            if man_path.is_file():
                try:
                    man = json.loads(man_path.read_text(encoding="utf-8"))
                    repo = str(man.get("repo") or "")
                    sha = str(man.get("sha256") or "")[:16]
                except Exception:
                    pass
            gem_models.append({
                "name": gguf.name,
                "repo": repo or gguf.parent.name.replace("__", "/"),
                "path": str(gguf),
                "size_mb": round(sz / (1024.0 * 1024.0), 1),
                "sha256_prefix": sha,
            })

    hub_dir = Path(hf_cache_dir) if hf_cache_dir else (Path.home() / ".cache" / "huggingface" / "hub")
    hub_repos: list[dict[str, Any]] = []
    if hub_dir.is_dir():
        for entry in sorted(hub_dir.iterdir()):
            if not entry.is_dir() or "--" not in entry.name:
                continue
            parts = entry.name.split("--", 1)
            kind_prefix = parts[0]
            if kind_prefix not in ("models", "datasets", "spaces"):
                continue
            repo_id = parts[1].replace("--", "/")
            hub_repos.append({
                "kind": kind_prefix,
                "repo": repo_id,
                "path": str(entry),
            })

    return {
        "models_dir": str(mdir),
        "gem_models": gem_models,
        "gem_models_count": len(gem_models),
        "gem_models_gb": round(gem_bytes / 1e9, 3),
        "hub_cache_dir": str(hub_dir),
        "hub_repos": hub_repos[:100],
        "hub_repos_count": len(hub_repos),
    }


def _format_count(val: int) -> str:
    n = int(val or 0)
    if n >= 1_000_000:
        return f"{n / 1_000_000:.1f}M"
    if n >= 1_000:
        return f"{n / 1_000:.1f}k"
    return str(n)


class GemHuggingFaceAppView:
    """Native GTK3 Hugging Face Hub Studio & GEM Profile Account Linking Console."""

    def __init__(
        self,
        *,
        profile_manager: GemProfileManager | None = None,
        token_store_path: Path | None = None,
        cli_token_path: Path | None = None,
        on_open_url: Callable[[str], None] | None = None,
        on_open_app: Callable[[str], None] | None = None,
        on_scan_model_safety: Callable[..., None] | None = None,
        on_models_changed: Callable[[], None] | None = None,
        on_profile_link_changed: Callable[[dict[str, Any]], None] | None = None,
        on_status: Callable[[str], None] | None = None,
        whoami_fn: Callable[[str], Mapping[str, Any]] | None = None,
    ) -> None:
        import gi

        gi.require_version("Gtk", "3.0")
        from gi.repository import Gdk, GLib, Gtk

        self._Gtk = Gtk
        self._Gdk = Gdk
        self._GLib = GLib
        self.profile_manager = profile_manager or GemProfileManager()
        self.token_store_path = token_store_path or HF_TOKENS_STORE_PATH
        self.cli_token_path = cli_token_path
        self._on_open_url = on_open_url
        self._on_open_app = on_open_app
        self._on_scan_model_safety = on_scan_model_safety
        self._on_models_changed = on_models_changed
        self._on_profile_link_changed = on_profile_link_changed
        self._on_status = on_status
        self._whoami_fn = whoami_fn
        self._destroyed = False
        self._dl_cancel: threading.Event | None = None
        self._active_tab = "profile"
        self._tab_btns: dict[str, Any] = {}
        self._my_repos_rows: list[dict[str, Any]] = []
        self._explore_rows: list[dict[str, Any]] = []
        self._my_repos_kind = "models"
        self._my_repos_owner = ""

        self.widget = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        self.widget.set_border_width(14)
        self.widget.connect("destroy", lambda *_: self.stop())

        # ---- Top Profile Banner ----
        banner = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        banner.get_style_context().add_class("gem-hf-banner")
        tcol = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
        title_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        tl = Gtk.Label(label="Hugging Face", xalign=0)
        tl.get_style_context().add_class("gem-os-settings-title")
        self.link_badge = Gtk.Label(label="NOT LINKED")
        self.link_badge.get_style_context().add_class("gem-hf-badge")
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

        btn_hub = Gtk.Button(label="Hub Web")
        btn_hub.set_can_focus(False)
        btn_hub.get_style_context().add_class("gem-os-seg-btn")
        btn_hub.connect("clicked", lambda *_: self._open_url_safe(f"{HF_WEB_BASE}/models"))

        btn_prof_app = Gtk.Button(label="Team Profiles")
        btn_prof_app.set_can_focus(False)
        btn_prof_app.get_style_context().add_class("gem-os-seg-btn")
        btn_prof_app.connect("clicked", lambda *_: self._on_open_app and self._on_open_app("profiles"))

        btn_rack = Gtk.Button(label="Model Rack")
        btn_rack.set_can_focus(False)
        btn_rack.get_style_context().add_class("gem-os-seg-btn")
        btn_rack.connect("clicked", lambda *_: self._on_open_app and self._on_open_app("models"))

        btn_safety = Gtk.Button(label="Model Safety")
        btn_safety.set_can_focus(False)
        btn_safety.get_style_context().add_class("gem-os-seg-btn")
        btn_safety.connect("clicked", lambda *_: self._on_open_app and self._on_open_app("model_safety"))

        for b in (self.btn_open_profile, btn_hub, btn_prof_app, btn_rack, btn_safety):
            btn_col.pack_start(b, False, False, 0)
        banner.pack_end(btn_col, False, False, 0)
        self.widget.pack_start(banner, False, False, 0)

        # ---- Mode Tabs ----
        tab_bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        for key, label in (
            ("profile", "Profile & Link"),
            ("my_repos", "My Repos"),
            ("explore", "Explore Hub"),
            ("cache", "Local Cache"),
        ):
            tb = Gtk.Button(label=label)
            tb.set_can_focus(False)
            tb.get_style_context().add_class("gem-hf-tab-btn")
            tb.connect("clicked", lambda _w, k=key: self.set_tab(k))
            tab_bar.pack_start(tb, False, False, 0)
            self._tab_btns[key] = tb

        self.status_lbl = Gtk.Label(label="Link your GEM profile to Hugging Face to browse repos and pull models.", xalign=1.0)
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
        self.stack.add_named(self._build_cache_tab(), "cache")
        self.widget.pack_start(self.stack, True, True, 0)

        # ---- Shared Download Progress Strip ----
        dl_bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.dl_progress = Gtk.ProgressBar()
        self.dl_progress.set_show_text(True)
        self.dl_progress.set_text("Idle")
        self.dl_progress.set_hexpand(True)
        self.dl_cancel_btn = Gtk.Button(label="Cancel Download")
        self.dl_cancel_btn.set_can_focus(False)
        self.dl_cancel_btn.set_sensitive(False)
        self.dl_cancel_btn.get_style_context().add_class("gem-os-seg-btn")
        self.dl_cancel_btn.connect("clicked", lambda *_: self.cancel_download())
        dl_bar.pack_start(self.dl_progress, True, True, 0)
        dl_bar.pack_end(self.dl_cancel_btn, False, False, 0)
        self.widget.pack_end(dl_bar, False, False, 0)

        self.set_tab("profile")
        self.refresh()

    def stop(self) -> None:
        self._destroyed = True
        if self._dl_cancel is not None:
            self._dl_cancel.set()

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

    def set_tab(self, tab_id: str) -> None:
        if tab_id not in self._tab_btns:
            return
        self._active_tab = tab_id
        self.stack.set_visible_child_name(tab_id)
        for k, btn in self._tab_btns.items():
            sc = btn.get_style_context()
            sc.add_class("gem-hf-tab-active") if k == tab_id else sc.remove_class("gem-hf-tab-active")
        if tab_id == "cache":
            self.refresh_local_cache()

    # ------------------------------------------------------------ Tab 1: Profile & Link
    def _build_profile_tab(self) -> Any:
        Gtk = self._Gtk
        sw = Gtk.ScrolledWindow()
        sw.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        sw.add(box)

        # Card A: Current Linked Profile Summary
        self.profile_summary_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.profile_summary_card.get_style_context().add_class("gem-hf-card")
        sh = Gtk.Label(label="Active GEM Profile <-> Hugging Face Link", xalign=0)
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

        # Card B: 1-Click Local HF CLI Import
        cli_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        cli_card.get_style_context().add_class("gem-hf-card")
        ch = Gtk.Label(label="1. Import Existing Local Hugging Face Login (Recommended)", xalign=0)
        ch.get_style_context().add_class("gem-os-app-label")
        self.cli_detect_lbl = Gtk.Label(label="", xalign=0)
        self.cli_detect_lbl.set_line_wrap(True)
        self.cli_detect_lbl.get_style_context().add_class("gem-os-settings-sub")
        cli_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.btn_import_cli = Gtk.Button(label="Import & Verify Local HF Login")
        self.btn_import_cli.set_can_focus(False)
        self.btn_import_cli.get_style_context().add_class("gem-os-seg-btn")
        self.btn_import_cli.connect("clicked", lambda *_: self.import_local_cli_login())
        cli_row.pack_start(self.btn_import_cli, False, False, 0)
        cli_card.pack_start(ch, False, False, 0)
        cli_card.pack_start(self.cli_detect_lbl, False, False, 0)
        cli_card.pack_start(cli_row, False, False, 0)
        box.pack_start(cli_card, False, False, 0)

        # Card C: Link via Access Token
        tok_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        tok_card.get_style_context().add_class("gem-hf-card")
        th = Gtk.Label(label="2. Link with Hugging Face Access Token (Private & Gated Repos)", xalign=0)
        th.get_style_context().add_class("gem-os-app-label")
        td = Gtk.Label(
            label="Paste a Read or Fine-Grained Hugging Face token (hf_...). Verified via whoami-v2 and stored strictly in 0600 ~/.local/share/caustic/hf_tokens.json.",
            xalign=0,
        )
        td.set_line_wrap(True)
        td.get_style_context().add_class("gem-os-settings-sub")
        trow = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.token_entry = Gtk.Entry()
        self.token_entry.set_visibility(False)
        self.token_entry.set_placeholder_text("hf_xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx")
        self.token_entry.set_hexpand(True)
        self.token_entry.connect("activate", lambda *_: self.link_with_entered_token())
        btn_link_tok = Gtk.Button(label="Verify & Link Token")
        btn_link_tok.set_can_focus(False)
        btn_link_tok.get_style_context().add_class("gem-os-seg-btn")
        btn_link_tok.connect("clicked", lambda *_: self.link_with_entered_token())
        btn_mint = Gtk.Button(label="Create Token on HF...")
        btn_mint.set_can_focus(False)
        btn_mint.get_style_context().add_class("gem-os-seg-btn")
        btn_mint.connect("clicked", lambda *_: self._open_url_safe(f"{HF_WEB_BASE}/settings/tokens"))
        trow.pack_start(self.token_entry, True, True, 0)
        trow.pack_start(btn_link_tok, False, False, 0)
        trow.pack_start(btn_mint, False, False, 0)
        self.sync_cli_check = Gtk.CheckButton(label="Also sync verified token to ~/.cache/huggingface/token for local CLI tools")
        self.sync_cli_check.set_active(False)
        tok_card.pack_start(th, False, False, 0)
        tok_card.pack_start(td, False, False, 0)
        tok_card.pack_start(trow, False, False, 0)
        tok_card.pack_start(self.sync_cli_check, False, False, 0)
        box.pack_start(tok_card, False, False, 0)

        # Card D: Link Public Profile Handle Only (Zero Token)
        pub_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        pub_card.get_style_context().add_class("gem-hf-card")
        ph = Gtk.Label(label="3. Link Public Profile Handle (Read-Only, No Token Required)", xalign=0)
        ph.get_style_context().add_class("gem-os-app-label")
        pd = Gtk.Label(
            label="Enter your Hugging Face username or profile URL to link your public models, datasets, and spaces without storing a token.",
            xalign=0,
        )
        pd.set_line_wrap(True)
        pd.get_style_context().add_class("gem-os-settings-sub")
        prow = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.handle_entry = Gtk.Entry()
        self.handle_entry.set_placeholder_text("Username or URL (e.g. Frontal-Lobe or https://huggingface.co/Frontal-Lobe)")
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
        self.owner_combo.connect("changed", lambda *_: self._on_owner_changed())
        ctrl.pack_start(self.owner_combo, False, False, 0)

        self.my_kind_combo = Gtk.ComboBoxText()
        for k, lbl in (("models", "Models"), ("datasets", "Datasets"), ("spaces", "Spaces")):
            self.my_kind_combo.append(k, lbl)
        self.my_kind_combo.set_active_id("models")
        self.my_kind_combo.connect("changed", lambda *_: self.refresh_my_repos())
        ctrl.pack_start(self.my_kind_combo, False, False, 0)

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

    # ------------------------------------------------------------ Tab 3: Explore Hub
    def _build_explore_tab(self) -> Any:
        Gtk = self._Gtk
        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)

        bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.search_entry = Gtk.SearchEntry()
        self.search_entry.set_placeholder_text("Search Hugging Face models, datasets, or spaces (e.g. qwen gguf)...")
        self.search_entry.set_hexpand(True)
        self.search_entry.connect("activate", lambda *_: self.run_hub_search())

        self.search_kind_combo = Gtk.ComboBoxText()
        for k, lbl in (("models", "Models"), ("datasets", "Datasets"), ("spaces", "Spaces")):
            self.search_kind_combo.append(k, lbl)
        self.search_kind_combo.set_active_id("models")

        self.search_sort_combo = Gtk.ComboBoxText()
        for k, lbl in (("downloads", "Downloads"), ("likes", "Likes"), ("lastModified", "Recent")):
            self.search_sort_combo.append(k, lbl)
        self.search_sort_combo.set_active_id("downloads")

        self.gguf_only_check = Gtk.CheckButton(label="GGUF Only")
        self.gguf_only_check.set_active(False)

        btn_go = Gtk.Button(label="Search Hub")
        btn_go.set_can_focus(False)
        btn_go.get_style_context().add_class("gem-os-seg-btn")
        btn_go.connect("clicked", lambda *_: self.run_hub_search())

        bar.pack_start(self.search_entry, True, True, 0)
        bar.pack_start(self.search_kind_combo, False, False, 0)
        bar.pack_start(self.search_sort_combo, False, False, 0)
        bar.pack_start(self.gguf_only_check, False, False, 0)
        bar.pack_start(btn_go, False, False, 0)
        outer.pack_start(bar, False, False, 0)

        sw = Gtk.ScrolledWindow()
        sw.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.explore_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        sw.add(self.explore_box)
        outer.pack_start(sw, True, True, 0)
        return outer

    # ------------------------------------------------------------ Tab 4: Local Cache
    def _build_cache_tab(self) -> Any:
        Gtk = self._Gtk
        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)

        bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.cache_summary_lbl = Gtk.Label(label="Local Hugging Face cache summary", xalign=0)
        self.cache_summary_lbl.get_style_context().add_class("gem-os-settings-sub")
        btn_scan = Gtk.Button(label="Rescan Local Cache")
        btn_scan.set_can_focus(False)
        btn_scan.get_style_context().add_class("gem-os-seg-btn")
        btn_scan.connect("clicked", lambda *_: self.refresh_local_cache())
        bar.pack_start(self.cache_summary_lbl, True, True, 0)
        bar.pack_end(btn_scan, False, False, 0)
        outer.pack_start(bar, False, False, 0)

        sw = Gtk.ScrolledWindow()
        sw.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.cache_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        sw.add(self.cache_box)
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
        return get_hf_link_status(
            manager=self.profile_manager,
            token_store_path=self.token_store_path,
            cli_token_path=self.cli_token_path,
        )

    def open_linked_profile_web(self) -> None:
        st = self.get_status()
        url = str((st.get("hf_profile") or {}).get("profile_url") or "") or HF_WEB_BASE
        self._open_url_safe(url)

    def refresh(self) -> None:
        if self._destroyed:
            return
        st = self.get_status()
        hf = st["hf_profile"]
        linked = bool(st["linked"])
        username = str(hf.get("username") or "")
        orgs = list(hf.get("orgs") or [])

        # Update top banner
        sc = self.link_badge.get_style_context()
        for cls in ("gem-hf-badge-ok", "gem-hf-badge-pink"):
            sc.remove_class(cls)
        if linked:
            if hf.get("verified"):
                self.link_badge.set_text(f"LINKED · @{username}")
                sc.add_class("gem-hf-badge-ok")
            else:
                self.link_badge.set_text(f"PUBLIC · @{username}")
                sc.add_class("gem-hf-badge-pink")
            org_tail = f" · Orgs: {', '.join(orgs)}" if orgs else ""
            self.banner_sub_lbl.set_text(
                f"GEM Profile: {st['profile_display_name']} -> {hf['profile_url']}{org_tail}"
            )
        else:
            self.link_badge.set_text("NOT LINKED")
            self.banner_sub_lbl.set_text(
                f"GEM Profile: {st['profile_display_name']} · Link your Hugging Face account below for repos & gated pulls."
            )

        self.btn_open_profile.set_label(f"Open @{username}" if linked else "Open Hugging Face")
        self.btn_unlink.set_sensitive(linked and not st["workspace_locked"])
        self.btn_goto_repos.set_sensitive(linked)

        psc = self.profile_summary_card.get_style_context()
        psc.add_class("gem-hf-card-linked") if linked else psc.remove_class("gem-hf-card-linked")

        if linked:
            tok_txt = f"Vault token: {st['token_masked']} ({hf.get('token_role') or 'access_token'})" if st["has_vault_token"] else "Public handle only (no access token stored)"
            org_txt = ", ".join(orgs) if orgs else "None reported"
            self.profile_detail_lbl.set_text(
                f"GEM Team Profile: {st['profile_display_name']} ({st['profile_id']})\n"
                f"Hugging Face User: @{username} ({hf.get('fullname') or username})\n"
                f"Profile URL: {hf['profile_url']}\n"
                f"Organizations: {org_txt}\n"
                f"Auth Mode: {hf.get('auth_source') or 'linked'} · {tok_txt}\n"
                f"Linked At: {hf.get('linked_at') or 'now'}"
            )
        else:
            self.profile_detail_lbl.set_text(
                f"GEM Team Profile: {st['profile_display_name']} ({st['profile_id']})\n"
                "Status: Not yet linked to a Hugging Face account."
            )

        if st["local_cli_detected"]:
            self.cli_detect_lbl.set_text(
                f"Detected local Hugging Face credentials ({st['local_cli_source']}). Click below to verify via whoami-v2 and link to {st['profile_display_name']}."
            )
            self.btn_import_cli.set_sensitive(not st["workspace_locked"])
        else:
            self.cli_detect_lbl.set_text(
                "No local $HF_TOKEN or ~/.cache/huggingface/token detected on this workstation."
            )
            self.btn_import_cli.set_sensitive(False)

        # Populate Owner combo for My Repos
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
                    f"Click 'Refresh Repos' to load models, datasets, or spaces for @{username}."
                    if linked
                    else "Link a Hugging Face profile in 'Profile & Link' to view your repositories."
                ),
            )
        if not self._explore_rows:
            self._render_repo_list(
                self.explore_box,
                [],
                empty_text="Enter a query above (for example 'qwen gguf' or 'gemma') and click Search Hub.",
            )

    def import_local_cli_login(self, *, synchronous: bool = False) -> dict[str, Any] | None:
        if synchronous or _in_test_runner():
            res = link_profile_from_local_cli(
                self.profile_manager,
                whoami_fn=self._whoami_fn,
                token_store_path=self.token_store_path,
                cli_token_path=self.cli_token_path,
            )
            self._apply_link_result(res)
            return res

        self._emit_status("Verifying local Hugging Face CLI token...")

        def work() -> None:
            res = link_profile_from_local_cli(
                self.profile_manager,
                whoami_fn=self._whoami_fn,
                token_store_path=self.token_store_path,
                cli_token_path=self.cli_token_path,
            )
            if not self._destroyed:
                self._GLib.idle_add(self._apply_link_result, res)

        threading.Thread(target=work, daemon=True).start()
        return None

    def link_with_entered_token(self, *, synchronous: bool = False) -> dict[str, Any] | None:
        tok = self.token_entry.get_text().strip()
        sync_cli = bool(self.sync_cli_check.get_active())
        if not tok:
            self._emit_status("Enter a Hugging Face access token (hf_...) first.")
            return {"ok": False, "error": "Token is empty."}
        if synchronous or _in_test_runner():
            res = link_profile_with_token(
                self.profile_manager,
                tok,
                sync_cli_cache=sync_cli,
                whoami_fn=self._whoami_fn,
                token_store_path=self.token_store_path,
                cli_token_path=self.cli_token_path,
            )
            if res.get("ok"):
                self.token_entry.set_text("")
            self._apply_link_result(res)
            return res

        self._emit_status("Verifying Hugging Face access token...")

        def work() -> None:
            res = link_profile_with_token(
                self.profile_manager,
                tok,
                sync_cli_cache=sync_cli,
                whoami_fn=self._whoami_fn,
                token_store_path=self.token_store_path,
                cli_token_path=self.cli_token_path,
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
        res = link_profile_by_handle(self.profile_manager, handle)
        if res.get("ok"):
            self.handle_entry.set_text("")
        self._apply_link_result(res)
        return res

    def unlink_current_profile(self) -> dict[str, Any]:
        res = unlink_profile_huggingface(self.profile_manager, token_store_path=self.token_store_path)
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

    def _on_owner_changed(self) -> None:
        owner = self.owner_combo.get_active_id() or ""
        if owner and owner != self._my_repos_owner:
            self._my_repos_owner = owner

    def refresh_my_repos(self) -> None:
        owner = self.owner_combo.get_active_id() or str((self.get_status().get("hf_profile") or {}).get("username") or "")
        kind = self.my_kind_combo.get_active_id() or "models"
        if not owner:
            self._emit_status("Link a Hugging Face profile first to browse your repos.")
            return
        if _in_test_runner():
            self._emit_status(f"Test guard: ready to fetch {kind} for @{owner}.")
            return
        tok, _ = resolve_active_hf_token(
            manager=self.profile_manager,
            token_store_path=self.token_store_path,
            cli_token_path=self.cli_token_path,
            allow_global_fallback=False,
        )
        self._emit_status(f"Loading {kind} for @{owner}...")

        def work() -> None:
            try:
                rows = fetch_hf_profile_repos(owner, kind=kind, token=tok, limit=40)
                err = ""
            except Exception as exc:
                rows = []
                err = f"Failed to fetch repos for @{owner}: {exc}"
            if not self._destroyed:
                self._GLib.idle_add(self._apply_my_repos, owner, kind, rows, err)

        threading.Thread(target=work, daemon=True).start()

    def _apply_my_repos(self, owner: str, kind: str, rows: list[dict[str, Any]], err: str) -> bool:
        if self._destroyed:
            return False
        self._my_repos_rows = list(rows)
        if err:
            self._emit_status(err)
            self._render_repo_list(self.my_repos_box, [], empty_text=err)
        else:
            self._emit_status(f"Loaded {len(rows)} {kind} for @{owner}.")
            self._render_repo_list(self.my_repos_box, rows, empty_text=f"No {kind} found under @{owner}.")
        return False

    def run_hub_search(self) -> None:
        q = self.search_entry.get_text().strip()
        kind = self.search_kind_combo.get_active_id() or "models"
        sort = self.search_sort_combo.get_active_id() or "downloads"
        gguf_only = bool(self.gguf_only_check.get_active())
        if not q:
            self._emit_status("Enter a search term for Hugging Face Hub.")
            return
        if _in_test_runner():
            self._emit_status(f"Test guard: Hub search ready for '{q}' ({kind}).")
            return
        tok, _ = resolve_active_hf_token(
            manager=self.profile_manager,
            token_store_path=self.token_store_path,
            cli_token_path=self.cli_token_path,
            allow_global_fallback=True,
        )
        self._emit_status(f"Searching Hugging Face {kind} for '{q}'...")

        def work() -> None:
            try:
                rows = search_hf_hub(q, kind=kind, token=tok, gguf_only=gguf_only, sort=sort, limit=25)
                err = ""
            except Exception as exc:
                rows = []
                err = f"Hugging Face search failed: {exc}"
            if not self._destroyed:
                self._GLib.idle_add(self._apply_explore_results, q, kind, rows, err)

        threading.Thread(target=work, daemon=True).start()

    def _apply_explore_results(self, query: str, kind: str, rows: list[dict[str, Any]], err: str) -> bool:
        if self._destroyed:
            return False
        self._explore_rows = list(rows)
        if err:
            self._emit_status(err)
            self._render_repo_list(self.explore_box, [], empty_text=err)
        else:
            self._emit_status(f"Found {len(rows)} {kind} matching '{query}'.")
            self._render_repo_list(self.explore_box, rows, empty_text=f"No {kind} matched '{query}'.")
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
            card.get_style_context().add_class("gem-hf-card")

            col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
            top = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
            nl = Gtk.Label(label=str(r["id"]), xalign=0)
            nl.get_style_context().add_class("gem-os-app-label")
            top.pack_start(nl, False, False, 0)

            for badge_txt, cls in (
                ("PRIVATE" if r.get("private") else "", "gem-hf-badge-pink"),
                ("GATED" if r.get("gated") else "", "gem-hf-badge-pink"),
                ("GGUF" if r.get("gguf") else "", "gem-hf-badge-ok"),
                (str(r.get("ram_fit") or "") if r.get("kind") == "models" and r.get("ram_fit") != "UNKNOWN" else "", "gem-hf-badge-ok"),
            ):
                if badge_txt:
                    bl = Gtk.Label(label=badge_txt)
                    bl.get_style_context().add_class("gem-hf-badge")
                    bl.get_style_context().add_class(cls)
                    top.pack_start(bl, False, False, 0)

            meta_parts = [
                f"Downloads: {_format_count(int(r.get('downloads') or 0))}",
                f"Likes: {_format_count(int(r.get('likes') or 0))}",
                f"License: {r.get('license') or 'unknown'}",
            ]
            if r.get("pipeline_tag"):
                meta_parts.append(str(r["pipeline_tag"]))
            if r.get("approx_gb"):
                meta_parts.append(f"~{r['approx_gb']} GB")
            if r.get("last_modified"):
                meta_parts.append(f"Updated {r['last_modified']}")
            ml = Gtk.Label(label=" · ".join(meta_parts), xalign=0)
            ml.set_line_wrap(True)
            ml.get_style_context().add_class("gem-os-settings-sub")
            col.pack_start(top, False, False, 0)
            col.pack_start(ml, False, False, 0)
            card.pack_start(col, True, True, 0)

            act = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
            act.set_valign(Gtk.Align.CENTER)
            if r.get("kind") == "models":
                b_dl = Gtk.Button(label="Pull GGUF")
                b_dl.set_can_focus(False)
                b_dl.get_style_context().add_class("gem-os-seg-btn")
                b_dl.connect("clicked", lambda _w, rid=str(r["id"]): self.start_model_download(rid))
                act.pack_start(b_dl, False, False, 0)
            b_cp = Gtk.Button(label="Copy ID")
            b_cp.set_can_focus(False)
            b_cp.get_style_context().add_class("gem-os-seg-btn")
            b_cp.connect("clicked", lambda _w, rid=str(r["id"]): self._copy_text(rid, "Copied Repo ID"))
            b_web = Gtk.Button(label="Open")
            b_web.set_can_focus(False)
            b_web.get_style_context().add_class("gem-os-seg-btn")
            b_web.connect("clicked", lambda _w, u=str(r["url"]): self._open_url_safe(u))
            act.pack_start(b_cp, False, False, 0)
            act.pack_start(b_web, False, False, 0)
            card.pack_end(act, False, False, 0)
            container.pack_start(card, False, False, 0)

        container.show_all()

    def start_model_download(self, repo_id: str) -> None:
        if _in_test_runner():
            self._emit_status(f"Test guard: download ready for {repo_id}")
            return
        tok, _ = resolve_active_hf_token(
            manager=self.profile_manager,
            token_store_path=self.token_store_path,
            cli_token_path=self.cli_token_path,
            allow_global_fallback=True,
        )
        self._dl_cancel = threading.Event()
        self.dl_cancel_btn.set_sensitive(True)
        self._set_dl_progress(0.05, f"Preparing download for {repo_id}...")

        def prog(d: dict[str, Any]) -> None:
            if not self._destroyed:
                self._GLib.idle_add(self._set_dl_progress, float(d.get("fraction", 0.0)), str(d.get("status", "")))

        def work() -> None:
            try:
                res = download_huggingface_model(
                    repo_id,
                    token=tok or None,
                    on_progress=prog,
                    cancel_event=self._dl_cancel,
                )
                ok = bool(res.get("ok"))
                if ok:
                    sc_info = res.get("safety_scan") if isinstance(res.get("safety_scan"), dict) else None
                    s_badge = str(sc_info.get("badge") or "") if sc_info else ""
                    s_tail = f" · Safety: {s_badge}" if s_badge else ""
                    msg = f"Downloaded {repo_id} -> Model Rack (SHA-256 verified{s_tail})"
                else:
                    msg = str(res.get("error") or "Download cancelled or failed.")
            except Exception as exc:
                ok = False
                msg = f"Download failed for {repo_id}: {exc}"
            if not self._destroyed:
                self._GLib.idle_add(self._finish_download, ok, msg)

        threading.Thread(target=work, daemon=True).start()

    def cancel_download(self) -> None:
        if self._dl_cancel is not None:
            self._dl_cancel.set()
            self._emit_status("Cancelling Hugging Face download...")

    def _set_dl_progress(self, frac: float, text: str) -> bool:
        if self._destroyed:
            return False
        self.dl_progress.set_fraction(max(0.0, min(1.0, float(frac))))
        self.dl_progress.set_text(str(text))
        return False

    def _finish_download(self, ok: bool, msg: str) -> bool:
        if self._destroyed:
            return False
        self.dl_cancel_btn.set_sensitive(False)
        self.dl_progress.set_fraction(1.0 if ok else 0.0)
        self.dl_progress.set_text(msg)
        self._emit_status(msg)
        if ok:
            self.refresh_local_cache()
            if self._on_models_changed is not None:
                try:
                    self._on_models_changed()
                except Exception:
                    pass
        return False

    def refresh_local_cache(self) -> dict[str, Any]:
        Gtk = self._Gtk
        inv = scan_local_hf_cache()
        if self._destroyed:
            return inv
        self.cache_summary_lbl.set_text(
            f"GEM Models: {inv['gem_models_count']} GGUF ({inv['gem_models_gb']} GB) · HF Hub Cache: {inv['hub_repos_count']} repo(s)"
        )
        for ch in list(self.cache_box.get_children()):
            self.cache_box.remove(ch)

        if not inv["gem_models"] and not inv["hub_repos"]:
            lbl = Gtk.Label(label="No local Hugging Face weights cached yet. Pull a GGUF from Explore Hub or My Repos.", xalign=0)
            lbl.get_style_context().add_class("gem-os-settings-sub")
            self.cache_box.pack_start(lbl, False, False, 4)
        else:
            from .gem_model_safety_app import ModelSafetyStore
            s_store = ModelSafetyStore()
            for item in inv["gem_models"]:
                card = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
                card.get_style_context().add_class("gem-hf-card")
                col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
                trow = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
                tl = Gtk.Label(label=f"{item['repo']} · {item['name']}", xalign=0)
                tl.get_style_context().add_class("gem-os-app-label")
                trow.pack_start(tl, False, False, 0)
                rec = s_store.lookup(f"gguf/{item['name']}", item["path"], f"hf/{item['repo']}", item["repo"])
                s_badge = str((rec or {}).get("badge") or "UNSCANNED")
                s_lbl = Gtk.Label(label=s_badge)
                s_lbl.get_style_context().add_class("gem-hf-badge")
                s_lbl.get_style_context().add_class("gem-hf-badge-ok" if s_badge == "SAFE" else "gem-hf-badge-pink")
                trow.pack_start(s_lbl, False, False, 0)
                sl = Gtk.Label(
                    label=f"GEM Model Rack · {item['size_mb']} MB" + (f" · SHA-256: {item['sha256_prefix']}..." if item["sha256_prefix"] else ""),
                    xalign=0,
                )
                sl.get_style_context().add_class("gem-os-settings-sub")
                col.pack_start(trow, False, False, 0)
                col.pack_start(sl, False, False, 0)
                card.pack_start(col, True, True, 0)
                if self._on_scan_model_safety is not None:
                    b_sc = Gtk.Button(label="Scan Safety")
                    b_sc.set_can_focus(False)
                    b_sc.set_valign(Gtk.Align.CENTER)
                    b_sc.get_style_context().add_class("gem-os-seg-btn")
                    b_sc.connect(
                        "clicked",
                        lambda _w, p=item["path"], sp=f"gguf/{item['name']}", rp=item["repo"]: self._on_scan_model_safety(model_path=p, spec=sp, repo_id=rp),
                    )
                    card.pack_end(b_sc, False, False, 0)
                self.cache_box.pack_start(card, False, False, 0)
            for hr in inv["hub_repos"][:40]:
                card = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
                card.get_style_context().add_class("gem-hf-card")
                tl = Gtk.Label(label=f"[{hr['kind']}] {hr['repo']}", xalign=0)
                tl.get_style_context().add_class("gem-os-settings-sub")
                card.pack_start(tl, True, True, 0)
                if hr["kind"] == "models" and self._on_scan_model_safety is not None:
                    b_sc2 = Gtk.Button(label="Scan Safety")
                    b_sc2.set_can_focus(False)
                    b_sc2.get_style_context().add_class("gem-os-seg-btn")
                    b_sc2.connect(
                        "clicked",
                        lambda _w, p=hr["path"], sp=f"hf-cache/{hr['repo']}", rp=hr["repo"]: self._on_scan_model_safety(model_path=p, spec=sp, repo_id=rp),
                    )
                    card.pack_end(b_sc2, False, False, 0)
                b_open = Gtk.Button(label="Open on HF")
                b_open.set_can_focus(False)
                b_open.get_style_context().add_class("gem-os-seg-btn")
                prefix = "" if hr["kind"] == "models" else f"{hr['kind']}/"
                b_open.connect("clicked", lambda _w, u=f"{HF_WEB_BASE}/{prefix}{hr['repo']}": self._open_url_safe(u))
                card.pack_end(b_open, False, False, 0)
                self.cache_box.pack_start(card, False, False, 0)

        self.cache_box.show_all()
        return inv


__all__ = [
    "HUGGINGFACE_APP_CSS",
    "HUGGINGFACE_CONTRACT",
    "HF_API_BASE",
    "HF_TOKENS_STORE_PATH",
    "HF_WEB_BASE",
    "GemHuggingFaceAppView",
    "HfTokenVault",
    "build_hf_profile_url",
    "detect_local_cli_hf_token",
    "fetch_hf_profile_repos",
    "get_hf_link_status",
    "get_local_cli_hf_token_path",
    "link_profile_by_handle",
    "link_profile_from_local_cli",
    "link_profile_with_token",
    "normalize_hf_handle",
    "parse_hf_repo_items",
    "parse_whoami_payload",
    "redact_hf_token",
    "resolve_active_hf_token",
    "scan_local_hf_cache",
    "search_hf_hub",
    "unlink_profile_huggingface",
    "validate_hf_token_format",
    "verify_hf_token_whoami",
    "write_local_cli_hf_token",
]
