"""Human-first browser UX helpers for GEM Browser (labels, history, prefs, zoom, downloads, pulse queue).

All storage is strictly local and non-secret (zero cookies, zero passwords, zero cloud telemetry).
"""
from __future__ import annotations

import json
import os
import queue
import re
import threading
import time
import urllib.parse
from pathlib import Path
from typing import Any, Callable, Mapping

SEARCH_ENGINES: dict[str, dict[str, str]] = {
    "duckduckgo": {
        "id": "duckduckgo",
        "label": "DuckDuckGo",
        "template": "https://duckduckgo.com/?q={query}",
    },
    "google": {
        "id": "google",
        "label": "Google",
        "template": "https://www.google.com/search?q={query}",
    },
    "wikipedia": {
        "id": "wikipedia",
        "label": "Wikipedia",
        "template": "https://en.wikipedia.org/w/index.php?search={query}",
    },
}

ZOOM_LEVELS: tuple[float, ...] = (
    0.50,
    0.67,
    0.75,
    0.80,
    0.90,
    1.00,
    1.10,
    1.25,
    1.50,
    1.75,
    2.00,
    2.50,
    3.00,
)

_KNOWN_DOMAIN_LABELS: tuple[tuple[str, str], ...] = (
    ("mail.google.com", "Gmail"),
    ("drive.google.com", "Google Drive"),
    ("docs.google.com", "Google Docs"),
    ("sites.google.com", "Google Sites"),
    ("myaccount.google.com", "Google Account"),
    ("gemini.google.com", "Gemini"),
    ("calendar.google.com", "Calendar"),
    ("learning.oreilly.com", "O'Reilly"),
    ("oreilly.com", "O'Reilly"),
    ("claude.ai", "Claude"),
    ("youtube.com", "YouTube"),
    ("shodan.io", "Shodan"),
    ("webex.com", "Webex"),
    ("medium.com", "Medium"),
    ("nuclide-research.com", "Nuclide"),
    ("huggingface.co", "Hugging Face"),
    ("github.com", "GitHub"),
    ("arxiv.org", "arXiv"),
    ("duckduckgo.com", "DuckDuckGo"),
    ("wikipedia.org", "Wikipedia"),
    ("ollama.com", "Ollama"),
    ("dash.cloudflare.com", "Cloudflare"),
    ("x.com", "X"),
)

_URL_LIKE_RE = re.compile(r"^(?:https?://|[a-z0-9.-]+\.[a-z]{2,}/)", re.IGNORECASE)
_SAFE_FILENAME_RE = re.compile(r"[^\w.\- ()]+")


def build_search_url(query: str, search_engine: str = "duckduckgo") -> str:
    """Build a search URL for the selected search engine."""
    key = (search_engine or "duckduckgo").strip().lower()
    spec = SEARCH_ENGINES.get(key) or SEARCH_ENGINES["duckduckgo"]
    return spec["template"].format(query=urllib.parse.quote_plus(query.strip()))


def format_bookmark_label(name: str, url: str, *, max_len: int = 20) -> str:
    """Format a compact, human-readable bookmark pill label (never raw https:// URL clutter)."""
    raw_name = (name or "").strip()
    raw_url = (url or "").strip()
    parsed = urllib.parse.urlparse(raw_url) if raw_url else None
    host = ((parsed.hostname if parsed else "") or "").lower().removeprefix("www.")

    def _from_host() -> str:
        if not host:
            return "Bookmark"
        for suffix, pretty in _KNOWN_DOMAIN_LABELS:
            if host == suffix or host.endswith("." + suffix):
                return pretty
        parts = [p for p in host.split(".") if p]
        if len(parts) >= 2 and not all(p.isdigit() for p in parts):
            base = parts[-2]
            if base in ("co", "com", "org", "edu", "gov", "eu", "net") and len(parts) >= 3:
                base = parts[-3]
            return base.capitalize() if len(base) > 2 else host
        return host

    # If the saved name is missing or is itself a raw URL/path dump, use a crisp site title.
    stripped_url = raw_url.rstrip("/").lower()
    if (
        not raw_name
        or raw_name.rstrip("/").lower() == stripped_url
        or _URL_LIKE_RE.match(raw_name)
    ):
        label = _from_host()
    else:
        # Clean Google Search dork prefixes and noisy site suffixes cleanly.
        label = raw_name
        for tail in (" - Google Search", " - Google Docs", " - Wikipedia"):
            if label.endswith(tail) and len(label) > len(tail) + 3:
                label = label[: -len(tail)].strip()
        if label.lower().startswith("intitle:"):
            label = label[8:].replace('"', "").strip() or _from_host()
        if label.lower().startswith("index of "):
            tail_path = label[9:].strip()
            if tail_path in ("/", ""):
                label = f"{_from_host()} Index"
            else:
                seg = [s for s in tail_path.strip("/").split("/") if s]
                label = f"Index: {seg[-1]}" if seg else label

    cap = max(8, int(max_len))
    if len(label) > cap:
        return label[: cap - 1].rstrip() + "..."
    return label


def format_domain_subtitle(url: str) -> str:
    """Return a clean, compact domain string for start-page cards and tooltips."""
    if not url:
        return ""
    try:
        parsed = urllib.parse.urlparse(url)
        host = (parsed.hostname or "").removeprefix("www.")
        if parsed.port:
            return f"{host}:{parsed.port}"
        return host or url
    except Exception:
        return url


def step_zoom_level(current: float, direction: int) -> float:
    """Step WebKit zoom level up (+1), down (-1), or reset (0) along standard browser stops."""
    if direction == 0:
        return 1.0
    cur = float(current or 1.0)
    if direction > 0:
        for z in ZOOM_LEVELS:
            if z > cur + 0.01:
                return z
        return ZOOM_LEVELS[-1]
    for z in reversed(ZOOM_LEVELS):
        if z < cur - 0.01:
            return z
    return ZOOM_LEVELS[0]


def safe_download_destination(
    suggested_name: str,
    url: str = "",
    *,
    downloads_dir: Path | None = None,
) -> Path:
    """Pick a safe, collision-free file path inside ~/Downloads (never traverses out of dir)."""
    root = Path(downloads_dir) if downloads_dir is not None else (Path.home() / "Downloads")
    root.mkdir(parents=True, exist_ok=True)
    raw = (suggested_name or "").strip()
    if not raw and url:
        parsed = urllib.parse.urlparse(url)
        raw = Path(urllib.parse.unquote(parsed.path or "")).name
    # Strip any directory traversal components
    base = Path(raw).name if raw else "download"
    base = _SAFE_FILENAME_RE.sub("_", base).strip(" .")
    if not base or base in (".", ".."):
        base = "download"

    cand = root / base
    if not cand.exists():
        return cand
    stem = cand.stem or "download"
    suffix = cand.suffix
    for idx in range(1, 1000):
        alt = root / f"{stem} ({idx}){suffix}"
        if not alt.exists():
            return alt
    return root / f"{stem}-{int(time.time())}{suffix}"


def _atomic_write_json(path: Path, payload: Mapping[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(dict(payload), indent=2, ensure_ascii=True) + "\n", encoding="utf-8")
    os.replace(tmp, path)


class BrowserPrefs:
    """Lightweight non-secret UI and privacy preferences persisted per isolated browser profile."""

    def __init__(self, path: Path | None = None, *, persistent: bool = True) -> None:
        self.path = path
        self.persistent = bool(persistent and path is not None)
        self.data: dict[str, Any] = {
            "show_bookmarks_bar": True,
            "search_engine": "duckduckgo",
            "privacy_tier": "hardened",
            "proxy_uri": "",
            "https_only": True,
            "disable_webrtc": True,
        }
        if self.persistent and self.path is not None and self.path.is_file():
            try:
                loaded = json.loads(self.path.read_text(encoding="utf-8"))
                if isinstance(loaded, dict):
                    if isinstance(loaded.get("show_bookmarks_bar"), bool):
                        self.data["show_bookmarks_bar"] = loaded["show_bookmarks_bar"]
                    eng = str(loaded.get("search_engine") or "").strip().lower()
                    if eng in SEARCH_ENGINES:
                        self.data["search_engine"] = eng
                    raw_tier = str(loaded.get("privacy_tier") or "").strip().lower()
                    if raw_tier:
                        try:
                            from .browser_privacy import normalize_privacy_tier

                            self.data["privacy_tier"] = normalize_privacy_tier(raw_tier).value
                        except Exception:
                            pass
                    raw_proxy = str(loaded.get("proxy_uri") or "").strip()
                    if raw_proxy:
                        try:
                            from .browser_privacy import validate_proxy_uri

                            clean_p, _, _ = validate_proxy_uri(raw_proxy)
                            self.data["proxy_uri"] = clean_p or ""
                        except Exception:
                            pass
                    if isinstance(loaded.get("https_only"), bool):
                        self.data["https_only"] = loaded["https_only"]
                    if isinstance(loaded.get("disable_webrtc"), bool):
                        self.data["disable_webrtc"] = loaded["disable_webrtc"]
            except Exception:
                pass

    @property
    def show_bookmarks_bar(self) -> bool:
        return bool(self.data.get("show_bookmarks_bar", True))

    @show_bookmarks_bar.setter
    def show_bookmarks_bar(self, val: bool) -> None:
        self.data["show_bookmarks_bar"] = bool(val)
        self.save()

    @property
    def search_engine(self) -> str:
        eng = str(self.data.get("search_engine") or "duckduckgo").lower()
        return eng if eng in SEARCH_ENGINES else "duckduckgo"

    @search_engine.setter
    def search_engine(self, val: str) -> None:
        eng = (val or "duckduckgo").strip().lower()
        if eng in SEARCH_ENGINES:
            self.data["search_engine"] = eng
            self.save()

    @property
    def privacy_tier(self) -> str:
        return str(self.data.get("privacy_tier") or "hardened")

    @privacy_tier.setter
    def privacy_tier(self, val: str) -> None:
        from .browser_privacy import normalize_privacy_tier

        self.data["privacy_tier"] = normalize_privacy_tier(val).value
        self.save()

    @property
    def proxy_uri(self) -> str:
        return str(self.data.get("proxy_uri") or "")

    @proxy_uri.setter
    def proxy_uri(self, val: str | None) -> None:
        from .browser_privacy import validate_proxy_uri

        clean_p, _, _ = validate_proxy_uri(val)
        self.data["proxy_uri"] = clean_p or ""
        self.save()

    @property
    def https_only(self) -> bool:
        return bool(self.data.get("https_only", True))

    @https_only.setter
    def https_only(self, val: bool) -> None:
        self.data["https_only"] = bool(val)
        self.save()

    @property
    def disable_webrtc(self) -> bool:
        return bool(self.data.get("disable_webrtc", True))

    @disable_webrtc.setter
    def disable_webrtc(self, val: bool) -> None:
        self.data["disable_webrtc"] = bool(val)
        self.save()

    def save(self) -> None:
        if self.persistent and self.path is not None:
            try:
                _atomic_write_json(self.path, self.data)
            except Exception:
                pass


class HistoryStore:
    """Bounded local non-secret browsing history store with optional .nuclide.seal v1 at-rest encryption."""

    def __init__(
        self,
        path: Path | None = None,
        *,
        persistent: bool = True,
        max_items: int = 400,
        vault_passphrase_provider: Callable[[], str | None] | None = None,
        seal_at_rest: bool = False,
    ) -> None:
        self.path = path
        self.persistent = bool(persistent and path is not None)
        self.max_items = max(20, int(max_items))
        self.vault_passphrase_provider = vault_passphrase_provider
        self.seal_at_rest = bool(seal_at_rest)
        self._items: list[dict[str, Any]] = []
        self._lock = threading.Lock()
        if self.persistent and self.path is not None:
            self._load_initial()

    @property
    def sealed_path(self) -> Path | None:
        if self.path is None:
            return None
        return Path(f"{self.path}.nuclide.seal")

    def _get_passphrase(self) -> str | None:
        if self.vault_passphrase_provider is None:
            return None
        try:
            pw = self.vault_passphrase_provider()
            return str(pw) if pw else None
        except Exception:
            return None

    def _ingest_raw_dict(self, raw: Any) -> None:
        if isinstance(raw, dict) and isinstance(raw.get("items"), list):
            for it in raw["items"][: self.max_items]:
                if isinstance(it, dict) and str(it.get("url") or "").startswith(("http://", "https://")):
                    self._items.append({
                        "url": str(it["url"])[:500],
                        "title": str(it.get("title") or it["url"])[:140],
                        "visited_at": float(it.get("visited_at") or 0.0),
                        "visits": int(it.get("visits") or 1),
                    })

    def _load_initial(self) -> None:
        if self.path is None:
            return
        sp = self.sealed_path
        pw = self._get_passphrase()
        if sp is not None and sp.is_file() and pw:
            try:
                from .browser_privacy import unseal_browser_artifact

                raw_bytes, _hdr = unseal_browser_artifact(sp, pw)
                self._ingest_raw_dict(json.loads(raw_bytes.decode("utf-8")))
                return
            except Exception:
                pass
        if self.path.is_file():
            try:
                self._ingest_raw_dict(json.loads(self.path.read_text(encoding="utf-8")))
            except Exception:
                pass

    def _persist_snapshot(self, snapshot: list[dict[str, Any]]) -> None:
        if not self.persistent or self.path is None:
            return
        pw = self._get_passphrase() if self.seal_at_rest else None
        if self.seal_at_rest and pw and self.sealed_path is not None:
            try:
                from .browser_privacy import seal_browser_artifact

                raw_bytes = (
                    json.dumps({"items": snapshot}, indent=2, ensure_ascii=True) + "\n"
                ).encode("utf-8")
                seal_browser_artifact(
                    raw_bytes,
                    self.sealed_path,
                    pw,
                    receipt_path=Path(f"{self.sealed_path}.receipt.json"),
                    filename=self.path.name,
                    mime="application/json",
                )
                if self.path.is_file() and not self.path.is_symlink():
                    try:
                        self.path.unlink()
                    except OSError:
                        pass
                return
            except Exception:
                pass
        try:
            _atomic_write_json(self.path, {"items": snapshot})
        except Exception:
            pass

    def lock_to_vault(self, passphrase: str, *, remove_plaintext: bool = True) -> dict[str, Any]:
        """Seal current history snapshot into history.json.nuclide.seal (0600) and unlink plaintext."""
        if self.path is None or self.sealed_path is None:
            return {"ok": False, "error": "HistoryStore has no disk path (ephemeral mode)."}
        from .browser_privacy import seal_browser_artifact

        with self._lock:
            snapshot = list(self._items)
        raw_bytes = (json.dumps({"items": snapshot}, indent=2, ensure_ascii=True) + "\n").encode("utf-8")
        res = seal_browser_artifact(
            raw_bytes,
            self.sealed_path,
            passphrase,
            receipt_path=Path(f"{self.sealed_path}.receipt.json"),
            filename=self.path.name,
            mime="application/json",
        )
        self.seal_at_rest = True
        self.vault_passphrase_provider = lambda p=passphrase: p
        if remove_plaintext and self.path.is_file() and not self.path.is_symlink():
            try:
                self.path.unlink()
                res["removed_plaintext"] = True
            except OSError:
                res["removed_plaintext"] = False
        return res

    def unlock_from_vault(self, passphrase: str) -> dict[str, Any]:
        """Decrypt history.json.nuclide.seal into RAM and bind passphrase for subsequent saves."""
        if self.sealed_path is None or not self.sealed_path.is_file():
            return {"ok": False, "error": "No .nuclide.seal history envelope found."}
        from .browser_privacy import unseal_browser_artifact

        raw_bytes, header = unseal_browser_artifact(self.sealed_path, passphrase)
        loaded = json.loads(raw_bytes.decode("utf-8"))
        with self._lock:
            self._items.clear()
            self._ingest_raw_dict(loaded)
            count = len(self._items)
        self.seal_at_rest = True
        self.vault_passphrase_provider = lambda p=passphrase: p
        return {"ok": True, "item_count": count, "header": header}

    def record(self, url: str, title: str = "") -> None:
        clean_url = (url or "").strip()
        if not clean_url.startswith(("http://", "https://")):
            return
        # Strip any embedded userinfo defensively.
        try:
            parsed = urllib.parse.urlparse(clean_url)
            if parsed.username is not None or parsed.password is not None:
                host = parsed.hostname or ""
                if not host:
                    return
                netloc = f"{host}:{parsed.port}" if parsed.port else host
                clean_url = urllib.parse.urlunparse(parsed._replace(netloc=netloc))
        except Exception:
            return
        clean_title = (title or "").strip()[:140] or format_bookmark_label("", clean_url, max_len=60)
        now = time.time()
        with self._lock:
            existing_visits = 0
            self._items = [
                it for it in self._items
                if not (it.get("url") == clean_url and ((existing_visits := int(it.get("visits") or 1)) or True))
            ]
            self._items.insert(0, {
                "url": clean_url[:500],
                "title": clean_title,
                "visited_at": now,
                "visits": existing_visits + 1,
            })
            self._items = self._items[: self.max_items]
            snapshot = list(self._items)
        self._persist_snapshot(snapshot)

    def list_recent(self, *, query: str = "", limit: int = 50) -> list[dict[str, Any]]:
        q = (query or "").strip().lower()
        with self._lock:
            rows = list(self._items)
        if q:
            rows = [
                it for it in rows
                if q in str(it.get("url") or "").lower() or q in str(it.get("title") or "").lower()
            ]
        return rows[: max(1, int(limit))]

    def clear(self) -> None:
        with self._lock:
            self._items.clear()
        self._persist_snapshot([])


class TrackingPulseDispatcher:
    """Single bounded daemon worker for optional GEM Tracking RF pulses (zero thread storms)."""

    def __init__(
        self,
        *,
        discover_fn: Callable[[], Any] | None = None,
        post_fn: Callable[..., Any] | None = None,
        ttl_s: float = 3.0,
        maxsize: int = 128,
    ) -> None:
        self._discover_fn = discover_fn
        self._post_fn = post_fn
        self._ttl_s = max(0.2, float(ttl_s))
        self._q: queue.Queue[tuple[str, dict[str, Any], float] | None] = queue.Queue(maxsize=max(8, int(maxsize)))
        self._stop = threading.Event()
        self._lock = threading.Lock()
        self._last_check = 0.0
        self._live_cached = False
        self._worker: threading.Thread | None = None

    def _is_tracking_live(self) -> bool:
        now = time.monotonic()
        with self._lock:
            if (now - self._last_check) < self._ttl_s:
                return self._live_cached
        live = False
        try:
            if self._discover_fn is not None:
                live = self._discover_fn() is not None
            else:
                from .gem_tracking import discover_live_tracking_server
                live = discover_live_tracking_server() is not None
        except Exception:
            live = False
        with self._lock:
            self._last_check = now
            self._live_cached = live
        return live

    def _ensure_worker(self) -> None:
        if self._worker is not None and self._worker.is_alive():
            return
        with self._lock:
            if self._worker is not None and self._worker.is_alive():
                return
            self._worker = threading.Thread(
                target=self._loop,
                name="gem-browser-tracking-worker",
                daemon=True,
            )
            self._worker.start()

    def _loop(self) -> None:
        while not self._stop.is_set():
            try:
                item = self._q.get(timeout=0.5)
            except queue.Empty:
                continue
            if item is None:
                return
            endpoint, payload, timeout_s = item
            try:
                if self._post_fn is not None:
                    self._post_fn(endpoint, payload, timeout_s=timeout_s)
                else:
                    from .gem_tracking import post_to_live_tracking
                    post_to_live_tracking(endpoint, payload, timeout_s=timeout_s)
            except Exception:
                with self._lock:
                    self._live_cached = False
                    self._last_check = time.monotonic()

    def enqueue(self, endpoint: str, payload: dict[str, Any], *, timeout_s: float = 1.0) -> bool:
        if self._stop.is_set() or not self._is_tracking_live():
            return False
        self._ensure_worker()
        try:
            self._q.put_nowait((endpoint, payload, float(timeout_s)))
            return True
        except queue.Full:
            return False

    def stop(self) -> None:
        self._stop.set()
        try:
            self._q.put_nowait(None)
        except queue.Full:
            pass
