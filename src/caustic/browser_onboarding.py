"""Two-Lane Zero-Friction GEM Browser Onboarding (Default-Browser Discovery & Non-Secret Import).

Solves secondary-browser adoption friction without weakening OS credential boundaries:

  Lane 1 (Default): Ride the user's existing authenticated main browser (Brave, Chrome,
    Chromium, Edge, or Vivaldi) via Zoe MV3 Pilot (:8781) or loopback CDP (:9222).
    Zero re-logins and zero credential copying.

  Lane 2 (Isolated Sandbox): When launching GEM's isolated WebKit2GTK or Chromium
    sandbox for Burp Intercept (:8790) or red-team testing, import ONLY non-secret
    ergonomics (plain JSON Bookmarks) while strictly refusing to read, copy, or decrypt
    Cookies, Login Data, Web Data, Local State, or OS Keyrings.
"""
from __future__ import annotations

import json
import os
import platform
import shutil
import subprocess
import time
import urllib.parse
from pathlib import Path
from typing import Any, Callable, Mapping

CONTRACT_VERSION = "gem-browser-onboarding/v1"

CONSTITUTIONAL_INVARIANTS: dict[str, Any] = {
    "advisory_only": True,
    "clinical_action_authorized": False,
    "cure_claim": False,
    "wet_lab_validation_required": True,
    "sentience_claimed": False,
    "zoe_clone_claimed": False,
    "l5_agi_qualified": False,
    "cross_browser_credential_scraping": False,
    "non_secret_import_only": True,
    "anti_captcha_enforced": True,
    "auth_field_abstention_enforced": True,
    "loopback_only": True,
}

# Hard allowlist for file reads inside external browser profile directories.
ALLOWED_IMPORT_FILENAMES: frozenset[str] = frozenset({"Bookmarks"})

# Explicit denylist documented and enforced in tests to guarantee zero credential access.
FORBIDDEN_SECRET_FILENAMES: frozenset[str] = frozenset(
    {
        "Cookies",
        "Cookies-journal",
        "Cookies-wal",
        "Cookies-shm",
        "Login Data",
        "Login Data-journal",
        "Login Data For Account",
        "Web Data",
        "Account Web Data",
        "Local State",
        "Extension Cookies",
        "Secure Preferences",
        "Preferences",
        "key4.db",
        "logins.json",
        "cookies.sqlite",
    }
)

_SAFE_BOOKMARK_SCHEMES: frozenset[str] = frozenset({"http", "https"})


def default_quick_launch_path() -> Path:
    """Path for non-secret quick-launch bookmark tiles rendered by gem://home."""
    return Path.home() / ".local" / "share" / "caustic" / "gem-browser-profile" / "quick_launch_bookmarks.json"


def _browser_specs(home: Path) -> list[dict[str, Any]]:
    local_app = Path(os.environ.get("LOCALAPPDATA") or (home / "AppData" / "Local"))
    return [
        {
            "id": "brave",
            "name": "Brave",
            "family": "chromium",
            "supports_cdp": True,
            "desktop_tokens": ("brave",),
            "binaries": (
                "brave-browser",
                "brave",
                "/snap/bin/brave",
                "/usr/bin/brave-browser",
                "/opt/brave.com/brave/brave",
                "/Applications/Brave Browser.app/Contents/MacOS/Brave Browser",
            ),
            "profile_roots": (
                home / "snap" / "brave" / "current" / ".config" / "BraveSoftware" / "Brave-Browser",
                home / ".config" / "BraveSoftware" / "Brave-Browser",
                home / ".var" / "app" / "com.brave.Browser" / "config" / "BraveSoftware" / "Brave-Browser",
                home / "Library" / "Application Support" / "BraveSoftware" / "Brave-Browser",
                local_app / "BraveSoftware" / "Brave-Browser" / "User Data",
            ),
        },
        {
            "id": "chrome",
            "name": "Google Chrome",
            "family": "chromium",
            "supports_cdp": True,
            "desktop_tokens": ("google-chrome", "chrome"),
            "binaries": (
                "google-chrome",
                "google-chrome-stable",
                "/usr/bin/google-chrome",
                "/usr/bin/google-chrome-stable",
                "/opt/google/chrome/chrome",
                "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
            ),
            "profile_roots": (
                home / ".config" / "google-chrome",
                home / ".var" / "app" / "com.google.Chrome" / "config" / "google-chrome",
                home / "Library" / "Application Support" / "Google" / "Chrome",
                local_app / "Google" / "Chrome" / "User Data",
            ),
        },
        {
            "id": "chromium",
            "name": "Chromium",
            "family": "chromium",
            "supports_cdp": True,
            "desktop_tokens": ("chromium",),
            "binaries": (
                "chromium",
                "chromium-browser",
                "/usr/bin/chromium",
                "/usr/bin/chromium-browser",
                "/snap/bin/chromium",
            ),
            "profile_roots": (
                home / ".config" / "chromium",
                home / "snap" / "chromium" / "current" / ".config" / "chromium",
                home / "Library" / "Application Support" / "Chromium",
                local_app / "Chromium" / "User Data",
            ),
        },
        {
            "id": "edge",
            "name": "Microsoft Edge",
            "family": "chromium",
            "supports_cdp": True,
            "desktop_tokens": ("microsoft-edge", "msedge", "edge"),
            "binaries": (
                "microsoft-edge",
                "microsoft-edge-stable",
                "/usr/bin/microsoft-edge",
                "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
            ),
            "profile_roots": (
                home / ".config" / "microsoft-edge",
                home / "Library" / "Application Support" / "Microsoft Edge",
                local_app / "Microsoft" / "Edge" / "User Data",
            ),
        },
        {
            "id": "vivaldi",
            "name": "Vivaldi",
            "family": "chromium",
            "supports_cdp": True,
            "desktop_tokens": ("vivaldi",),
            "binaries": (
                "vivaldi",
                "vivaldi-stable",
                "/usr/bin/vivaldi",
                "/Applications/Vivaldi.app/Contents/MacOS/Vivaldi",
            ),
            "profile_roots": (
                home / ".config" / "vivaldi",
                home / "Library" / "Application Support" / "Vivaldi",
                local_app / "Vivaldi" / "User Data",
            ),
        },
        {
            "id": "firefox",
            "name": "Firefox",
            "family": "gecko",
            "supports_cdp": False,
            "desktop_tokens": ("firefox",),
            "binaries": (
                "firefox",
                "/usr/bin/firefox",
                "/snap/bin/firefox",
                "/Applications/Firefox.app/Contents/MacOS/firefox",
            ),
            "profile_roots": (),
        },
    ]


def _resolve_binary(candidates: tuple[str, ...], which_fn: Callable[[str], str | None]) -> str | None:
    for cand in candidates:
        if not cand:
            continue
        if "/" in cand or "\\" in cand:
            p = Path(cand)
            if p.is_file() and os.access(str(p), os.X_OK):
                return str(p)
        else:
            found = which_fn(cand)
            if found and Path(found).is_file() and os.access(found, os.X_OK):
                return str(found)
    return None


def _find_bookmarks_file(profile_roots: tuple[Path, ...]) -> Path | None:
    """Locate the most recently updated plain JSON Bookmarks file without opening Local State."""
    found: list[tuple[float, Path]] = []
    for root in profile_roots:
        if not root.is_dir():
            continue
        candidate_dirs: list[Path] = []
        default_dir = root / "Default"
        if default_dir.is_dir():
            candidate_dirs.append(default_dir)
        try:
            for child in sorted(root.iterdir()):
                if child.is_dir() and child.name.startswith("Profile "):
                    candidate_dirs.append(child)
        except OSError:
            pass
        for prof_dir in candidate_dirs:
            bm = prof_dir / "Bookmarks"
            if bm.is_file():
                try:
                    found.append((bm.stat().st_mtime, bm))
                except OSError:
                    found.append((0.0, bm))
    if not found:
        return None
    found.sort(key=lambda item: item[0], reverse=True)
    return found[0][1]


def discover_installed_browsers(
    *,
    home: Path | None = None,
    which_fn: Callable[[str], str | None] | None = None,
) -> list[dict[str, Any]]:
    """Discover installed browsers and non-secret Bookmarks paths read-only."""
    resolved_home = Path(home) if home is not None else Path.home()
    resolver = which_fn or shutil.which
    browsers: list[dict[str, Any]] = []
    for spec in _browser_specs(resolved_home):
        binary = _resolve_binary(tuple(spec["binaries"]), resolver)
        bm_path = _find_bookmarks_file(tuple(spec["profile_roots"])) if spec["family"] == "chromium" else None
        if not binary and bm_path is None:
            continue
        mtime = 0.0
        if bm_path is not None:
            try:
                mtime = float(bm_path.stat().st_mtime)
            except OSError:
                mtime = 0.0
        browsers.append(
            {
                "id": spec["id"],
                "name": spec["name"],
                "family": spec["family"],
                "supports_cdp": bool(spec["supports_cdp"]),
                "binary": binary,
                "bookmarks_path": str(bm_path) if bm_path is not None else None,
                "bookmarks_mtime": mtime,
                "has_bookmarks": bm_path is not None,
            }
        )
    return browsers


def _read_linux_default_desktop() -> str:
    xdg = shutil.which("xdg-settings")
    if not xdg:
        return ""
    try:
        out = subprocess.run(
            [xdg, "get", "default-web-browser"],
            capture_output=True,
            text=True,
            timeout=1.5,
            check=False,
        )
        if out.returncode == 0:
            return (out.stdout or "").strip()
    except Exception:
        pass
    return ""


def _match_desktop_token(desktop_id: str, home: Path) -> str | None:
    low = (desktop_id or "").strip().lower()
    if not low:
        return None
    for spec in _browser_specs(home):
        for tok in spec["desktop_tokens"]:
            if tok in low:
                return str(spec["id"])
    return None


def detect_default_browser(
    *,
    home: Path | None = None,
    platform_name: str | None = None,
    xdg_desktop: str | None = None,
    which_fn: Callable[[str], str | None] | None = None,
) -> dict[str, Any]:
    """Detect the user's default browser and preferred non-secret Bookmarks source."""
    resolved_home = Path(home) if home is not None else Path.home()
    plat = (platform_name or platform.system() or "Linux").lower()
    installed = discover_installed_browsers(home=resolved_home, which_fn=which_fn)
    by_id = {b["id"]: b for b in installed}

    desktop_raw = xdg_desktop if xdg_desktop is not None else (_read_linux_default_desktop() if plat == "linux" else "")
    matched_id = _match_desktop_token(desktop_raw, resolved_home) if desktop_raw else None

    selected: dict[str, Any] | None = by_id.get(matched_id) if matched_id else None
    if selected is None:
        # Prefer Chromium-family browsers with active bookmarks or binary installed.
        cdp_ready = [b for b in installed if b["supports_cdp"] and b.get("binary")]
        if cdp_ready:
            cdp_ready.sort(key=lambda b: (bool(b.get("has_bookmarks")), float(b.get("bookmarks_mtime") or 0.0)), reverse=True)
            selected = cdp_ready[0]
        elif installed:
            selected = installed[0]

    # Pick the best non-secret Bookmarks source (prefer most recently updated Chromium Bookmarks file).
    bm_candidates = [b for b in installed if b.get("has_bookmarks") and b.get("bookmarks_path")]
    bm_candidates.sort(key=lambda b: float(b.get("bookmarks_mtime") or 0.0), reverse=True)
    preferred_bm = bm_candidates[0] if bm_candidates else None

    if selected is None:
        return {
            "ok": False,
            "contract": CONTRACT_VERSION,
            "detected": False,
            "id": None,
            "name": "No Browser Found",
            "family": None,
            "supports_cdp": False,
            "binary": None,
            "bookmarks_path": None,
            "desktop_entry": desktop_raw or None,
            "recommended_lane": "isolated",
            "preferred_bookmarks_source": None,
            "installed_browsers": installed,
            "constitutional": dict(CONSTITUTIONAL_INVARIANTS),
        }

    return {
        "ok": True,
        "contract": CONTRACT_VERSION,
        "detected": True,
        "id": selected["id"],
        "name": selected["name"],
        "family": selected["family"],
        "supports_cdp": bool(selected["supports_cdp"]),
        "binary": selected.get("binary"),
        "bookmarks_path": selected.get("bookmarks_path"),
        "desktop_entry": desktop_raw or None,
        "recommended_lane": "main_browser" if (selected["supports_cdp"] and selected.get("binary")) else "isolated",
        "preferred_bookmarks_source": (
            {
                "id": preferred_bm["id"],
                "name": preferred_bm["name"],
                "bookmarks_path": preferred_bm["bookmarks_path"],
            }
            if preferred_bm is not None
            else None
        ),
        "installed_browsers": installed,
        "constitutional": dict(CONSTITUTIONAL_INVARIANTS),
    }


def _sanitize_bookmark_url(raw_url: str) -> str | None:
    text = (raw_url or "").strip()
    if not text:
        return None
    try:
        parsed = urllib.parse.urlparse(text)
    except ValueError:
        return None
    if parsed.scheme.lower() not in _SAFE_BOOKMARK_SCHEMES:
        return None
    if not parsed.netloc:
        return None
    # Strip any embedded userinfo (user:pass@host) defensively so credentials never propagate.
    if parsed.username is not None or parsed.password is not None:
        host = parsed.hostname or ""
        if not host:
            return None
        if ":" in host and not host.startswith("["):
            host = f"[{host}]"
        netloc = f"{host}:{parsed.port}" if parsed.port else host
        parsed = parsed._replace(netloc=netloc)
        return urllib.parse.urlunparse(parsed)
    return text


def _validate_bookmarks_source_path(path: Path) -> None:
    name = path.name
    if name in FORBIDDEN_SECRET_FILENAMES or name not in ALLOWED_IMPORT_FILENAMES:
        raise PermissionError(
            f"Refused non-allowlisted file {name!r}; GEM Browser onboarding only reads plain JSON 'Bookmarks' "
            "(cross_browser_credential_scraping=False)."
        )


def extract_bookmarks_from_chromium_json(
    bookmarks_path: Path | str,
    *,
    max_items: int = 500,
) -> list[dict[str, str]]:
    """Read ONLY a Chromium-format plain JSON Bookmarks file and extract safe HTTP/HTTPS links."""
    src = Path(bookmarks_path)
    _validate_bookmarks_source_path(src)
    data = json.loads(src.read_text(encoding="utf-8"))
    roots = data.get("roots") if isinstance(data, Mapping) else None
    if not isinstance(roots, Mapping):
        return []

    seen_urls: set[str] = set()
    items: list[dict[str, str]] = []
    limit = max(1, int(max_items))

    def _walk(node: Any, folder_parts: list[str]) -> None:
        if len(items) >= limit or not isinstance(node, Mapping):
            return
        node_type = str(node.get("type") or "").lower()
        name = str(node.get("name") or "").strip()
        if node_type == "url":
            clean_url = _sanitize_bookmark_url(str(node.get("url") or ""))
            if clean_url and clean_url not in seen_urls:
                seen_urls.add(clean_url)
                items.append(
                    {
                        "name": (name or clean_url)[:120],
                        "url": clean_url,
                        "folder": " / ".join(folder_parts[:3]) if folder_parts else "Bookmarks Bar",
                    }
                )
            return
        children = node.get("children")
        if isinstance(children, list):
            next_parts = folder_parts + ([name] if name and node_type == "folder" else [])
            for child in children:
                _walk(child, next_parts)
                if len(items) >= limit:
                    break

    for root_key in ("bookmark_bar", "other", "synced"):
        root_node = roots.get(root_key)
        if isinstance(root_node, Mapping):
            _walk(root_node, [])

    return items


def _empty_chromium_bookmarks_doc() -> dict[str, Any]:
    now_us = str(int(time.time() * 1_000_000))
    return {
        "checksum": "",
        "roots": {
            "bookmark_bar": {
                "children": [],
                "date_added": now_us,
                "date_last_used": "0",
                "date_modified": now_us,
                "id": "1",
                "name": "Bookmarks bar",
                "type": "folder",
            },
            "other": {
                "children": [],
                "date_added": now_us,
                "date_last_used": "0",
                "date_modified": now_us,
                "id": "2",
                "name": "Other bookmarks",
                "type": "folder",
            },
            "synced": {
                "children": [],
                "date_added": now_us,
                "date_last_used": "0",
                "date_modified": now_us,
                "id": "3",
                "name": "Mobile bookmarks",
                "type": "folder",
            },
        },
        "version": 1,
    }


def _next_bookmark_id(doc: Mapping[str, Any]) -> int:
    max_id = 10

    def _scan(node: Any) -> None:
        nonlocal max_id
        if not isinstance(node, Mapping):
            return
        try:
            val = int(str(node.get("id") or "0"))
            if val > max_id:
                max_id = val
        except ValueError:
            pass
        children = node.get("children")
        if isinstance(children, list):
            for c in children:
                _scan(c)

    roots = doc.get("roots")
    if isinstance(roots, Mapping):
        for r in roots.values():
            _scan(r)
    return max_id + 1


def _list_skipped_sensitive_siblings(profile_dir: Path) -> list[str]:
    """List (never open) sibling credential files intentionally skipped during import."""
    skipped: list[str] = []
    scan_dirs = [profile_dir]
    if profile_dir.parent.is_dir():
        scan_dirs.append(profile_dir.parent)
    net_dir = profile_dir / "Network"
    if net_dir.is_dir():
        scan_dirs.append(net_dir)

    seen: set[str] = set()
    for d in scan_dirs:
        try:
            for entry in sorted(d.iterdir()):
                if entry.name in FORBIDDEN_SECRET_FILENAMES and entry.name not in seen:
                    seen.add(entry.name)
                    skipped.append(entry.name)
        except OSError:
            continue
    return skipped


def import_non_secret_bookmarks(
    source_bookmarks_path: Path | str | None,
    target_profile_dir: Path | str,
    *,
    source_name: str | None = None,
    quick_launch_path: Path | str | None = None,
    max_items: int = 500,
    home: Path | None = None,
) -> dict[str, Any]:
    """Import ONLY non-secret plain JSON Bookmarks into GEM's isolated Chromium & WebKit profiles.

    Strictly guarantees `cross_browser_credential_scraping=False`: never reads, copies,
    or decrypts Cookies, Login Data, Web Data, Local State, or OS Keyrings.
    """
    resolved_source_name = (source_name or "").strip()
    src_path: Path | None = Path(source_bookmarks_path) if source_bookmarks_path else None

    if src_path is None:
        det = detect_default_browser(home=home)
        pref = det.get("preferred_bookmarks_source")
        if not isinstance(pref, Mapping) or not pref.get("bookmarks_path"):
            return {
                "ok": False,
                "contract": CONTRACT_VERSION,
                "error": "No Chromium-compatible Bookmarks file found on this host.",
                "imported_count": 0,
                "skipped_sensitive_files": [],
                "constitutional": dict(CONSTITUTIONAL_INVARIANTS),
            }
        src_path = Path(str(pref["bookmarks_path"]))
        if not resolved_source_name:
            resolved_source_name = str(pref.get("name") or "Main Browser")
    elif not resolved_source_name:
        resolved_source_name = "Main Browser"

    _validate_bookmarks_source_path(src_path)
    if not src_path.is_file():
        return {
            "ok": False,
            "contract": CONTRACT_VERSION,
            "error": f"Bookmarks file not found: {src_path}",
            "imported_count": 0,
            "skipped_sensitive_files": [],
            "constitutional": dict(CONSTITUTIONAL_INVARIANTS),
        }

    extracted = extract_bookmarks_from_chromium_json(src_path, max_items=max_items)
    skipped_sensitive = _list_skipped_sensitive_siblings(src_path.parent)

    target_root = Path(target_profile_dir)
    target_default = target_root / "Default"
    target_default.mkdir(parents=True, exist_ok=True)
    target_bm_path = target_default / "Bookmarks"

    if target_bm_path.is_file():
        try:
            doc = json.loads(target_bm_path.read_text(encoding="utf-8"))
            if not isinstance(doc, dict) or not isinstance(doc.get("roots"), dict):
                doc = _empty_chromium_bookmarks_doc()
        except Exception:
            doc = _empty_chromium_bookmarks_doc()
    else:
        doc = _empty_chromium_bookmarks_doc()

    bar = doc["roots"].setdefault(
        "bookmark_bar",
        {"children": [], "id": "1", "name": "Bookmarks bar", "type": "folder"},
    )
    bar_children = bar.setdefault("children", [])
    folder_label = f"Imported from {resolved_source_name}"

    import_folder: dict[str, Any] | None = None
    for child in bar_children:
        if isinstance(child, dict) and child.get("type") == "folder" and child.get("name") == folder_label:
            import_folder = child
            break

    next_id = _next_bookmark_id(doc)
    now_us = str(int(time.time() * 1_000_000))
    if import_folder is None:
        import_folder = {
            "children": [],
            "date_added": now_us,
            "date_last_used": "0",
            "date_modified": now_us,
            "id": str(next_id),
            "name": folder_label,
            "type": "folder",
        }
        next_id += 1
        bar_children.append(import_folder)

    folder_children = import_folder.setdefault("children", [])
    existing_urls = {
        str(c.get("url") or "")
        for c in folder_children
        if isinstance(c, Mapping) and c.get("type") == "url"
    }

    added = 0
    for item in extracted:
        if item["url"] in existing_urls:
            continue
        folder_children.append(
            {
                "date_added": now_us,
                "date_last_used": "0",
                "id": str(next_id),
                "name": item["name"],
                "type": "url",
                "url": item["url"],
            }
        )
        next_id += 1
        existing_urls.add(item["url"])
        added += 1

    import_folder["date_modified"] = now_us
    target_bm_path.write_text(json.dumps(doc, indent=2, ensure_ascii=True) + "\n", encoding="utf-8")

    # Mirror top non-secret quick-launch tiles for GEM's WebKit2GTK gem://home start page.
    ql_path = Path(quick_launch_path) if quick_launch_path is not None else default_quick_launch_path()
    ql_path.parent.mkdir(parents=True, exist_ok=True)
    ql_payload = {
        "contract": CONTRACT_VERSION,
        "source_name": resolved_source_name,
        "updated_at": time.time(),
        "constitutional": dict(CONSTITUTIONAL_INVARIANTS),
        "items": [
            {
                "name": str(c.get("name") or ""),
                "url": str(c.get("url") or ""),
                "source": resolved_source_name,
            }
            for c in folder_children[:48]
            if isinstance(c, Mapping) and c.get("url")
        ],
    }
    ql_path.write_text(json.dumps(ql_payload, indent=2, ensure_ascii=True) + "\n", encoding="utf-8")

    return {
        "ok": True,
        "contract": CONTRACT_VERSION,
        "source_name": resolved_source_name,
        "source_bookmarks_path": str(src_path),
        "target_bookmarks_path": str(target_bm_path),
        "quick_launch_path": str(ql_path),
        "folder_name": folder_label,
        "extracted_count": len(extracted),
        "imported_count": added,
        "total_in_folder": len(folder_children),
        "skipped_sensitive_files": skipped_sensitive,
        "constitutional": dict(CONSTITUTIONAL_INVARIANTS),
    }


def load_quick_launch_bookmarks(
    quick_launch_path: Path | str | None = None,
    *,
    limit: int = 12,
) -> dict[str, Any]:
    """Load non-secret quick-launch bookmark tiles for gem://home."""
    path = Path(quick_launch_path) if quick_launch_path is not None else default_quick_launch_path()
    if not path.is_file():
        return {"source_name": "", "items": []}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {"source_name": "", "items": []}
    if not isinstance(data, Mapping):
        return {"source_name": "", "items": []}
    raw_items = data.get("items")
    if not isinstance(raw_items, list):
        return {"source_name": "", "items": []}
    out: list[dict[str, str]] = []
    cap = max(1, int(limit))
    for item in raw_items:
        if len(out) >= cap or not isinstance(item, Mapping):
            break
        url = _sanitize_bookmark_url(str(item.get("url") or ""))
        if not url:
            continue
        out.append(
            {
                "name": str(item.get("name") or url)[:80],
                "url": url,
                "source": str(item.get("source") or data.get("source_name") or "Imported")[:40],
            }
        )
    return {
        "source_name": str(data.get("source_name") or "")[:40],
        "items": out,
    }


def _write_quick_launch_atomic(path: Path, payload: Mapping[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(dict(payload), indent=2, ensure_ascii=True) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def save_quick_launch_bookmark(
    url: str,
    name: str = "",
    *,
    quick_launch_path: Path | str | None = None,
    source: str = "Saved",
    max_items: int = 48,
) -> dict[str, Any]:
    """Save or update a single non-secret http(s) bookmark in GEM Browser's quick-launch store."""
    clean_url = _sanitize_bookmark_url(url)
    if not clean_url:
        return {
            "ok": False,
            "error": "Only valid http:// or https:// URLs can be bookmarked.",
            "constitutional": dict(CONSTITUTIONAL_INVARIANTS),
        }
    path = Path(quick_launch_path) if quick_launch_path is not None else default_quick_launch_path()
    existing = load_quick_launch_bookmarks(path, limit=max_items)
    items = list(existing.get("items") or [])
    parsed = urllib.parse.urlparse(clean_url)
    label = (name or "").strip()[:80] or (parsed.hostname or clean_url)[:80]

    added = True
    for item in items:
        if item.get("url") == clean_url:
            item["name"] = label
            added = False
            break
    if added:
        items.insert(0, {"name": label, "url": clean_url, "source": (source or "Saved")[:40]})
        items = items[: max(1, int(max_items))]

    payload = {
        "contract": CONTRACT_VERSION,
        "source_name": str(existing.get("source_name") or source or "Saved")[:40],
        "updated_at": time.time(),
        "constitutional": dict(CONSTITUTIONAL_INVARIANTS),
        "items": items,
    }
    _write_quick_launch_atomic(path, payload)
    return {
        "ok": True,
        "added": added,
        "bookmark": {"name": label, "url": clean_url, "source": (source or "Saved")[:40]},
        "count": len(items),
        "quick_launch_path": str(path),
        "constitutional": dict(CONSTITUTIONAL_INVARIANTS),
    }


def remove_quick_launch_bookmark(
    url: str,
    *,
    quick_launch_path: Path | str | None = None,
) -> dict[str, Any]:
    """Remove a bookmark by URL from GEM Browser's quick-launch store."""
    clean_url = _sanitize_bookmark_url(url) or str(url or "").strip()
    path = Path(quick_launch_path) if quick_launch_path is not None else default_quick_launch_path()
    existing = load_quick_launch_bookmarks(path, limit=256)
    items = list(existing.get("items") or [])
    kept = [it for it in items if it.get("url") != clean_url]
    removed = len(kept) < len(items)
    if removed:
        payload = {
            "contract": CONTRACT_VERSION,
            "source_name": str(existing.get("source_name") or "Saved")[:40],
            "updated_at": time.time(),
            "constitutional": dict(CONSTITUTIONAL_INVARIANTS),
            "items": kept,
        }
        _write_quick_launch_atomic(path, payload)
    return {
        "ok": True,
        "removed": removed,
        "count": len(kept),
        "quick_launch_path": str(path),
        "constitutional": dict(CONSTITUTIONAL_INVARIANTS),
    }


def is_url_bookmarked(
    url: str,
    *,
    quick_launch_path: Path | str | None = None,
) -> bool:
    """Return True if the sanitized URL is present in GEM Browser's bookmarks."""
    clean_url = _sanitize_bookmark_url(url)
    if not clean_url:
        return False
    data = load_quick_launch_bookmarks(quick_launch_path, limit=256)
    return any(it.get("url") == clean_url for it in (data.get("items") or []))
