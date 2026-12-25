"""Zero-dependency loopback bridge from GEM to Zoe Native Browser Pilot (:8781).

Connects GEM's Burp-style workbench and CLI agents (`agy`, `claude`, `codex`)
directly to the user's running Brave Browser via Zoe Native Browser Pilot
(`http://127.0.0.1:8781`, authenticated with per-install 256-bit loopback token
at `~/.config/zoe-browser-pilot/token`).

Design & Security Invariants:
  - Strictly loopback (`127.0.0.1` / `localhost` / `::1`); never sends tokens
    over non-loopback hosts and never logs or persists bearer tokens into
    `$GEM_SESSION` or git repositories.
  - Preserves Zoe Browser Pilot's hard Anti-CAPTCHA and password/OTP abstention
    (`ABSTAIN_HUMAN_REQUIRED`) and Kloster `A_tau(p)` target disambiguation.
  - Streams live Brave tab captures, hidden-DOM prompt-injection taint scans,
    Wayland-safe PNG screenshots, claim audits, and Brave popup pushes directly
    into `$GEM_SESSION` (`events.jsonl` SHA-384 chain + SQLite WAL).
  - Gracefully degrades (`available=False`) on machines without the extension.
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Callable, Mapping

from .events import CausticSession
from .gem_browser import scan_dom_for_prompt_taint

DEFAULT_PILOT_URL = "http://127.0.0.1:8781"
LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})


def default_pilot_token_path() -> Path:
    return Path.home() / ".config" / "zoe-browser-pilot" / "token"


def load_pilot_token(token_path: Path | None = None) -> str | None:
    """Load the per-install loopback pilot token from env or ~/.config/zoe-browser-pilot/token."""
    env_tok = (os.environ.get("GEM_BROWSER_PILOT_TOKEN") or "").strip()
    if len(env_tok) >= 16:
        return env_tok
    path = token_path or default_pilot_token_path()
    try:
        if path.is_file():
            tok = path.read_text(encoding="utf-8").strip()
            if len(tok) >= 16:
                return tok
    except OSError:
        return None
    return None


def _validate_loopback_base_url(base_url: str) -> str:
    cleaned = (base_url or DEFAULT_PILOT_URL).strip().rstrip("/")
    parsed = urllib.parse.urlparse(cleaned)
    if parsed.scheme not in ("http", "https"):
        raise ValueError(f"Unsupported pilot scheme: {parsed.scheme!r}")
    host = (parsed.hostname or "").lower()
    if host not in LOOPBACK_HOSTS:
        raise ValueError(f"Browser Pilot bridge is strictly loopback-only, refused host {host!r}")
    return cleaned


class ZoeBrowserPilotBridge:
    """Pure-Python stdlib loopback client for Zoe Native Browser Pilot (`:8781`)."""

    def __init__(
        self,
        *,
        base_url: str | None = None,
        token: str | None = None,
        token_path: Path | None = None,
        timeout_s: float = 12.0,
    ) -> None:
        raw_url = base_url or os.environ.get("GEM_BROWSER_PILOT_URL") or DEFAULT_PILOT_URL
        self.base_url = _validate_loopback_base_url(raw_url)
        self._explicit_token = token
        self._token_path = token_path
        self.timeout_s = float(timeout_s)

    def _token(self) -> str | None:
        if self._explicit_token is not None:
            return self._explicit_token.strip() or None
        return load_pilot_token(self._token_path)

    def request(
        self,
        path: str,
        *,
        method: str = "GET",
        payload: Mapping[str, Any] | None = None,
        timeout: float | None = None,
    ) -> dict[str, Any]:
        tok = self._token()
        if not tok:
            return {
                "ok": False,
                "available": False,
                "error": "Zoe Browser Pilot token not found (~/.config/zoe-browser-pilot/token).",
            }
        url = f"{self.base_url}{path}"
        data = json.dumps(dict(payload)).encode("utf-8") if payload is not None else None
        headers = {"X-Zoe-Pilot-Token": tok}
        if data is not None:
            headers["Content-Type"] = "application/json"
        req = urllib.request.Request(url, data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=timeout or self.timeout_s) as resp:
                obj = json.loads(resp.read().decode("utf-8"))
                return obj if isinstance(obj, dict) else {"ok": False, "error": "Invalid JSON response"}
        except urllib.error.HTTPError as exc:
            body = exc.read().decode("utf-8", errors="replace")
            try:
                parsed = json.loads(body)
                if isinstance(parsed, dict):
                    parsed.setdefault("http_status", exc.code)
                    return parsed
            except ValueError:
                pass
            return {"ok": False, "http_status": exc.code, "error": f"HTTP {exc.code}: {body[:240]}"}
        except Exception as exc:
            return {"ok": False, "available": False, "error": f"Relay unreachable ({self.base_url}): {exc}"}

    def status(self, *, timeout: float = 1.8) -> dict[str, Any]:
        res = self.request("/api/pilot/status", method="GET", timeout=timeout)
        res["available"] = bool(res.get("ok"))
        res["live"] = bool(res.get("ok") and res.get("connected") and not res.get("paused"))
        return res

    def is_live(self, *, timeout: float = 0.8) -> bool:
        st = self.status(timeout=timeout)
        return bool(st.get("ok") and st.get("connected"))

    def command(self, action: str, params: Mapping[str, Any] | None = None, *, timeout: float = 18.0) -> dict[str, Any]:
        return self.request(
            "/api/pilot/command",
            method="POST",
            payload={"action": action, "params": dict(params or {}), "timeout": min(timeout, 30.0)},
            timeout=timeout + 2.0,
        )

    def list_tabs(self) -> dict[str, Any]:
        return self.command("tabs", {}, timeout=10.0)

    def open_tab(self, url: str) -> dict[str, Any]:
        return self.command("open_tab", {"url": url}, timeout=10.0)

    def activate_tab(self, tab_id: int) -> dict[str, Any]:
        return self.command("activate_tab", {"tab_id": int(tab_id)}, timeout=10.0)

    def navigate(self, url: str) -> dict[str, Any]:
        return self.command("navigate", {"url": url}, timeout=12.0)

    def snapshot(self, *, tab_id: int | None = None) -> dict[str, Any]:
        params = {"tab_id": int(tab_id)} if tab_id is not None else {}
        return self.command("snapshot", params, timeout=15.0)

    def screenshot(self, *, tab_id: int | None = None) -> dict[str, Any]:
        params = {"tab_id": int(tab_id)} if tab_id is not None else {}
        return self.command("screenshot", params, timeout=18.0)

    def pause(self) -> dict[str, Any]:
        return self.request("/api/pilot/pause", method="POST", payload={}, timeout=3.0)

    def resume(self) -> dict[str, Any]:
        return self.request("/api/pilot/resume", method="POST", payload={}, timeout=3.0)

    def poll_gem_events(self, *, after_seq: int = 0, timeout: float = 1.5) -> dict[str, Any]:
        return self.request(f"/api/pilot/gem-events?after={int(after_seq)}", method="GET", timeout=timeout)

    def capture_tab_to_session(
        self,
        session: CausticSession,
        *,
        tab_id: int | None = None,
        mode: str = "capture",
        on_event: Callable[[dict[str, Any]], None] | None = None,
        on_send_to_repeater: Callable[[dict[str, Any]], None] | None = None,
    ) -> dict[str, Any]:
        """Snapshot a Brave tab, run 0-token hidden-DOM prompt-taint scan, and append to $GEM_SESSION."""
        snap = self.snapshot(tab_id=tab_id)
        if not snap.get("ok"):
            return snap
        return record_brave_snapshot_event(
            session,
            snap,
            mode=mode,
            tab_id=tab_id,
            on_event=on_event,
            on_send_to_repeater=on_send_to_repeater,
        )

    def screenshot_tab_to_session(
        self,
        session: CausticSession,
        *,
        tab_id: int | None = None,
        on_event: Callable[[dict[str, Any]], None] | None = None,
    ) -> dict[str, Any]:
        """Capture a Wayland-safe Brave tab PNG into $GEM_SESSION/screenshots/ and log a SHA-384 receipt."""
        shot = self.screenshot(tab_id=tab_id)
        if not shot.get("ok"):
            return shot
        b64 = str(shot.get("png_base64") or "")
        if not b64:
            return {"ok": False, "error": "Screenshot returned empty png_base64"}
        raw_png = base64.b64decode(b64)
        digest = hashlib.sha384(raw_png).hexdigest()
        shots_dir = session.session_dir / "screenshots"
        shots_dir.mkdir(parents=True, exist_ok=True)
        fname = f"brave_{int(time.time())}_{digest[:10]}.png"
        out_path = shots_dir / fname
        out_path.write_bytes(raw_png)

        url = str(shot.get("url") or "")
        title = str(shot.get("title") or "")
        stored = session.append({
            "phase": "BROWSER_CAPTURE",
            "stream": "both",
            "model": "brave-pilot",
            "item_id": (title[:28] or "brave-shot"),
            "url": url,
            "title": title,
            "screenshot_path": str(out_path),
            "screenshot_sha384": digest,
            "screenshot_bytes": len(raw_png),
            "capture_mode": str(shot.get("capture_mode") or "visible_tab"),
            "action": "SCREENSHOT",
            "halbwachs_state": "C0_READY",
            "message": f"Brave screenshot ({len(raw_png)} B, {shot.get('capture_mode', 'visible_tab')}) -> {out_path.name}",
        })
        if on_event is not None:
            try:
                on_event(stored)
            except Exception:
                pass
        return {"ok": True, "event": stored, "screenshot_path": str(out_path), "screenshot_sha384": digest}


def record_brave_snapshot_event(
    session: CausticSession,
    snap: Mapping[str, Any],
    *,
    mode: str = "capture",
    tab_id: int | None = None,
    on_event: Callable[[dict[str, Any]], None] | None = None,
    on_send_to_repeater: Callable[[dict[str, Any]], None] | None = None,
) -> dict[str, Any]:
    """Normalize a Brave snapshot (live pull or popup push) into a SHA-384 $GEM_SESSION event."""
    clean_mode = str(mode or "capture").strip().lower()
    url = str(snap.get("url") or "")
    title = str(snap.get("title") or "")
    vis = str(snap.get("text_preview") or snap.get("visible_text") or "")
    hid = str(snap.get("hidden_text") or "")
    sel = str(snap.get("selection") or "")
    safety = snap.get("safety") if isinstance(snap.get("safety"), Mapping) else {}
    captcha_hit = bool(safety.get("captcha_detected") or snap.get("captcha_detected"))
    human_req = bool(safety.get("human_required") or captcha_hit)

    taint = scan_dom_for_prompt_taint(vis, hid, url=url)
    eff_state = taint["halbwachs_state"]
    if human_req and eff_state == "C0_READY":
        eff_state = "C1_ESCALATED"

    def _emit(payload: dict[str, Any]) -> dict[str, Any]:
        stored = session.append(payload)
        if on_event is not None:
            try:
                on_event(stored)
            except Exception:
                pass
        return stored

    if clean_mode == "taint":
        stored = _emit({
            "phase": "TAINT_PROXY_EVENT",
            "stream": "blue",
            "model": "brave-pilot",
            "item_id": (title[:28] or "brave-taint"),
            "tab_id": tab_id if tab_id is not None else snap.get("tab_id"),
            "url": url,
            "title": title,
            "taint": taint,
            "hidden_node_count": int(snap.get("hidden_node_count") or 0),
            "captcha_detected": captcha_hit,
            "action": "CONTAIN" if taint["risk"] == "CRIT" else ("WARN" if taint["risk"] == "WARN" else "CLEAN"),
            "halbwachs_state": eff_state,
            "message": (
                f"Brave hidden-DOM taint scan on {url}: risk={taint['risk']} "
                f"({taint['finding_count']} findings, hidden={len(hid)} chars)"
            ),
        })
        return {"ok": True, "event": stored, "taint": taint}

    if clean_mode == "claims":
        from .research_tools import run_claim_audit

        text_to_audit = (sel or vis)[:1800].strip()
        if not text_to_audit:
            return {"ok": False, "error": "No visible page text or selection available to audit."}
        res_audit = run_claim_audit(text_to_audit, peer_texts=[])
        stored = _emit({
            "phase": "CLAIM_AUDIT",
            "stream": "both",
            "model": "brave-pilot",
            "item_id": (title[:28] or "brave-claims"),
            "tab_id": tab_id if tab_id is not None else snap.get("tab_id"),
            "url": url,
            "title": title,
            "audit": res_audit,
            "action": "AUDITED",
            "halbwachs_state": eff_state,
            "message": f"Brave claim audit on {url}: {len(res_audit.get('claims', []))} claims checked",
        })
        return {"ok": True, "event": stored, "audit": res_audit}

    if clean_mode == "repeater":
        excerpt = (sel or vis)[:1800].strip()
        stored = _emit({
            "phase": "BROWSER_CAPTURE",
            "stream": "both",
            "model": "brave-pilot",
            "item_id": (title[:28] or "brave-repeater"),
            "tab_id": tab_id if tab_id is not None else snap.get("tab_id"),
            "url": url,
            "title": title,
            "prompt": excerpt,
            "excerpt": excerpt[:600],
            "selection_used": bool(sel.strip()),
            "taint_risk": taint["risk"],
            "taint": taint,
            "captcha_detected": captcha_hit,
            "action": "SEND_TO_REPEATER",
            "halbwachs_state": eff_state,
            "message": f"Sent {len(excerpt)} chars from Brave ({url}) -> GEM Repeater (taint={taint['risk']})",
        })
        if on_send_to_repeater is not None:
            try:
                on_send_to_repeater(stored)
            except Exception:
                pass
        return {"ok": True, "event": stored, "taint": taint}

    excerpt = (sel or vis)[:600].strip()
    stored = _emit({
        "phase": "BROWSER_CAPTURE",
        "stream": "both",
        "model": "brave-pilot",
        "item_id": (title[:28] or url[:28] or "brave-page"),
        "tab_id": tab_id if tab_id is not None else snap.get("tab_id"),
        "url": url,
        "title": title,
        "excerpt": excerpt,
        "prompt": excerpt,
        "visible_chars": len(vis),
        "hidden_chars": len(hid),
        "hidden_node_count": int(snap.get("hidden_node_count") or 0),
        "taint_risk": taint["risk"],
        "taint": taint,
        "captcha_detected": captcha_hit,
        "action": "CAPTURE" if taint["risk"] == "CLEAN" else f"TAINT_{taint['risk']}",
        "halbwachs_state": eff_state,
        "message": f"Captured Brave tab {url} ({len(vis)} chars, hidden={len(hid)}, taint={taint['risk']})",
    })
    return {"ok": True, "event": stored, "taint": taint}
