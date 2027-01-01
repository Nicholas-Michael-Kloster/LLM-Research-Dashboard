"""Loopback Agent-Handoff Control Server, Client, and Managed Chromium CDP for GEM Browser.

Provides 100% agent controllability over GEM's built-in WebKit2GTK browser and an
optional Burp-style Managed Chromium (loopback CDP :9222) while preserving strict
human-in-the-loop safety invariants:

  - Loopback-only binding (`127.0.0.1` / `localhost` / `::1`).
  - Per-install 256-bit bearer token stored at `~/.config/gem-browser/control.token`
    (`0600`), strictly outside `$GEM_SESSION` and all git repositories.
  - Kloster `A_tau(p)` (`tau = 0.08`) target disambiguation for ambiguous text matches.
  - Hard Anti-CAPTCHA / anti-bot / password / OTP abstention (`ABSTAIN_HUMAN_REQUIRED`);
    never bypasses login, 2FA, or human-verification gates.
  - Instant human takeover (`Agent: ON` <-> `Agent: PAUSED`) returning HTTP `423` on
    mutating agent actions whenever paused.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import http.server
import json
import math
import mimetypes
import os
import re
import secrets
import shutil
import socketserver
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Callable, Mapping

from .gem_mouton_pilot_kernel import MoutonBrowserPilotController

LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})
KLOSTER_TAU = 0.08
CONTRACT_VERSION = "gem-browser-control/v1"
MAX_UPLOAD_FILE_BYTES: int = 24 * 1024 * 1024  # 24 MiB single-call upload cap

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

MUTATING_ACTIONS = frozenset(
    {
        "navigate",
        "open_tab",
        "new_tab",
        "activate_tab",
        "close_tab",
        "back",
        "forward",
        "reload",
        "click",
        "type",
        "upload_file",
        "open_protected_media",
        "scroll",
        "press_key",
        "eval_js",
        "gateway_wire",
        "macro_replay",
    }
)

_CAPTCHA_SIGNALS: tuple[str, ...] = (
    "challenges.cloudflare.com",
    "cf-turnstile",
    "verify you are human",
    "checking if the site connection is secure",
    "g-recaptcha",
    "recaptcha/api",
    "h-captcha",
    "hcaptcha.com",
    "altcha",
    "arkoselabs",
    "funcaptcha",
    "are you a robot",
    "i'm not a robot",
    "complete the captcha",
    "human verification",
)

_OTP_TOKENS: tuple[str, ...] = (
    "one-time-code",
    "verification code",
    "security code",
    "authenticator",
    "two-factor",
    "2fa",
    "mfa",
    "totp",
    "otp",
    "passcode",
)

_EVAL_BLOCKLIST_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("document.cookie", re.compile(r"\bdocument\s*\.\s*cookie\b", re.IGNORECASE)),
    ("localStorage", re.compile(r"\blocalStorage\b")),
    ("sessionStorage", re.compile(r"\bsessionStorage\b")),
    ("indexedDB", re.compile(r"\bindexedDB\b")),
    ("navigator.credentials", re.compile(r"\bnavigator\s*\.\s*credentials\b")),
    ("password_input_value", re.compile(r"type\s*=\s*['\"]?password['\"]?.*\.value", re.IGNORECASE | re.DOTALL)),
)


def default_control_token_path() -> Path:
    return Path.home() / ".config" / "gem-browser" / "control.token"


def default_live_browser_path() -> Path:
    return Path.home() / ".local" / "share" / "caustic" / "live_browser.json"


def default_live_chromium_path() -> Path:
    return Path.home() / ".local" / "share" / "caustic" / "live_chromium_cdp.json"


def default_webkit_profile_dir() -> Path:
    return Path.home() / ".local" / "share" / "caustic" / "gem-browser-profile"


def default_chromium_profile_dir() -> Path:
    return Path.home() / ".local" / "share" / "caustic" / "gem-chromium-profile"


def ensure_control_token(token_path: Path | None = None) -> str:
    """Return existing 256-bit loopback control token or create one with 0600 permissions."""
    env_tok = (os.environ.get("GEM_BROWSER_CONTROL_TOKEN") or "").strip()
    if len(env_tok) >= 16:
        return env_tok
    path = token_path or default_control_token_path()
    try:
        if path.is_file():
            tok = path.read_text(encoding="utf-8").strip()
            if len(tok) >= 16:
                try:
                    os.chmod(path, 0o600)
                except OSError:
                    pass
                return tok
    except OSError:
        pass
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        os.chmod(path.parent, 0o700)
    except OSError:
        pass
    tok = secrets.token_urlsafe(32)
    tmp = path.with_suffix(".tmp")
    fd = os.open(str(tmp), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        os.write(fd, (tok + "\n").encode("utf-8"))
    finally:
        os.close(fd)
    os.replace(tmp, path)
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass
    return tok


def load_control_token(token_path: Path | None = None) -> str | None:
    env_tok = (os.environ.get("GEM_BROWSER_CONTROL_TOKEN") or "").strip()
    if len(env_tok) >= 16:
        return env_tok
    path = token_path or default_control_token_path()
    try:
        if path.is_file():
            tok = path.read_text(encoding="utf-8").strip()
            if len(tok) >= 16:
                return tok
    except OSError:
        return None
    return None


def validate_loopback_url(base_url: str) -> str:
    cleaned = (base_url or "").strip().rstrip("/")
    parsed = urllib.parse.urlparse(cleaned)
    if parsed.scheme not in ("http", "https"):
        raise ValueError(f"Unsupported control scheme: {parsed.scheme!r}")
    host = (parsed.hostname or "").lower()
    if host not in LOOPBACK_HOSTS:
        raise ValueError(f"GEM browser control is strictly loopback-only; refused host {host!r}")
    return cleaned


def _pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def check_eval_js_policy(script: str) -> dict[str, Any]:
    """Screen eval_js snippets so agents cannot extract cookies or stored credentials."""
    raw = str(script or "")
    if not raw.strip():
        return {"allowed": False, "verdict": "INVALID_SCRIPT", "reason": "Empty JavaScript expression."}
    if len(raw) > 8000:
        return {"allowed": False, "verdict": "SCRIPT_TOO_LARGE", "reason": "Script exceeds 8000-char limit."}
    for label, pat in _EVAL_BLOCKLIST_PATTERNS:
        if pat.search(raw):
            return {
                "allowed": False,
                "verdict": "BLOCKED_CREDENTIAL_POLICY",
                "reason": f"Blocked access to sensitive credential surface ({label}).",
            }
    return {"allowed": True, "verdict": "OK", "reason": ""}


def _is_sensitive_auth_element(el: Mapping[str, Any] | None) -> tuple[bool, str]:
    if not isinstance(el, Mapping):
        return False, ""
    el_type = str(el.get("type") or "").strip().lower()
    if el_type == "password":
        return True, "Target input is a password field; human entry required."
    ac = str(el.get("autocomplete") or "").strip().lower()
    if "one-time-code" in ac or "current-password" in ac or "new-password" in ac:
        return True, f"Target input has sensitive autocomplete={ac!r}; human entry required."
    blob = " ".join(
        str(el.get(k) or "")
        for k in ("name", "id", "placeholder", "aria_label", "text", "label")
    ).lower()
    if "password" in blob and str(el.get("tag") or "").lower() in ("input", "textarea"):
        return True, "Target input appears to request a password; human entry required."
    for tok in _OTP_TOKENS:
        if tok in blob and str(el.get("tag") or "").lower() in ("input", "textarea"):
            return True, f"Target input requests an OTP/2FA code ({tok}); human entry required."
    return False, ""


def screen_dom_safety(
    snapshot_doc: Mapping[str, Any] | None,
    *,
    action: str = "click",
    target_element: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Detect CAPTCHA, anti-bot gates, and password/OTP inputs before mutating actuation."""
    doc = snapshot_doc if isinstance(snapshot_doc, Mapping) else {}
    safety = doc.get("safety") if isinstance(doc.get("safety"), Mapping) else {}
    signals: list[str] = [str(s) for s in (safety.get("captcha_signals") or []) if s]

    haystack = " ".join(
        [
            str(doc.get("url") or ""),
            str(doc.get("title") or ""),
            str(doc.get("visible_text") or "")[:4000],
        ]
    ).lower()
    for pat in _CAPTCHA_SIGNALS:
        if pat in haystack and pat not in signals:
            signals.append(pat)

    has_captcha = bool(safety.get("has_captcha")) or bool(signals)
    if has_captcha and action in ("click", "type", "press_key", "upload_file"):
        return {
            "blocked": True,
            "verdict": "ABSTAIN_HUMAN_REQUIRED",
            "reason": (
                "CAPTCHA or human-verification gate detected on page "
                f"({', '.join(signals[:4]) or 'challenge'}). Human completion required."
            ),
            "signals": signals[:8],
        }

    if action in ("type", "press_key", "click") and target_element is not None:
        is_auth, auth_reason = _is_sensitive_auth_element(target_element)
        if is_auth and (action in ("type", "press_key") or str(target_element.get("type") or "").lower() == "password"):
            return {
                "blocked": True,
                "verdict": "ABSTAIN_HUMAN_REQUIRED",
                "reason": auth_reason,
                "signals": ["auth_field"],
            }

    return {
        "blocked": False,
        "verdict": "OK",
        "reason": "",
        "signals": signals[:8],
    }


def _kloster_metrics(probs: list[float], tau: float = KLOSTER_TAU) -> tuple[int, float]:
    if not probs:
        return 0, 0.0
    a_tau = sum(1 for p in probs if p > tau)
    phi_4 = (sum(p ** 4 for p in probs)) ** 0.25
    return int(a_tau), round(float(phi_4), 6)


def resolve_element_target(
    elements: list[dict[str, Any]],
    *,
    ref: str | None = None,
    selector: str | None = None,
    text: str | None = None,
    tau: float = KLOSTER_TAU,
) -> dict[str, Any]:
    """Resolve an interactive element target using Kloster A_tau(p) disambiguation."""
    clean_ref = str(ref or "").strip().upper()
    if clean_ref:
        for el in elements:
            if str(el.get("ref") or "").upper() == clean_ref:
                return {
                    "verdict": "COMMIT",
                    "element": el,
                    "ref": el.get("ref"),
                    "selector": el.get("selector") or f'[data-gem-ref="{el.get("ref")}"]',
                    "a_tau": 1,
                    "phi_4": 1.0,
                    "candidates": [el],
                }
        return {
            "verdict": "NOT_FOUND",
            "element": None,
            "ref": clean_ref,
            "a_tau": 0,
            "phi_4": 0.0,
            "error": f"Element ref {clean_ref!r} not found in current page snapshot.",
            "candidates": [],
        }

    clean_sel = str(selector or "").strip()
    if clean_sel:
        matched = [el for el in elements if str(el.get("selector") or "").strip() == clean_sel]
        return {
            "verdict": "COMMIT",
            "element": matched[0] if matched else None,
            "ref": matched[0].get("ref") if matched else None,
            "selector": clean_sel,
            "a_tau": 1,
            "phi_4": 1.0,
            "candidates": matched[:4],
        }

    query = str(text or "").strip().lower()
    if not query:
        return {
            "verdict": "NOT_FOUND",
            "element": None,
            "a_tau": 0,
            "phi_4": 0.0,
            "error": "Provide at least one of --ref, --selector, or --text.",
            "candidates": [],
        }

    q_tokens = [tok for tok in re.split(r"[^a-z0-9]+", query) if tok]
    scored: list[tuple[float, str, dict[str, Any]]] = []
    for el in elements:
        # Semantic accessibility priority tiering (Kelhini Ch. 2/15): ARIA contracts rank strictly ahead of raw text
        semantic_fields = [
            ("aria_exact", 1.04, str(el.get("aria_label") or "").strip().lower()),
            ("placeholder_exact", 1.02, str(el.get("placeholder") or "").strip().lower()),
            ("text_exact", 1.00, str(el.get("text") or "").strip().lower()),
            ("title_exact", 0.98, str(el.get("title") or "").strip().lower()),
        ]
        best = 0.0
        best_tier = "token_overlap"
        for tier_name, exact_w, field in semantic_fields:
            if not field:
                continue
            if field == query:
                if exact_w > best:
                    best = exact_w
                    best_tier = tier_name
            elif field.startswith(query):
                cand_s = 0.86 if tier_name.startswith("aria") else 0.84
                if cand_s > best:
                    best = cand_s
                    best_tier = f"{tier_name.split('_')[0]}_prefix"
            elif query in field:
                cand_s = 0.72 if tier_name.startswith("aria") else 0.70
                if cand_s > best:
                    best = cand_s
                    best_tier = f"{tier_name.split('_')[0]}_substring"
            elif q_tokens:
                hits = sum(1 for tok in q_tokens if tok in field)
                if hits > 0:
                    cand_s = 0.55 * (hits / len(q_tokens))
                    if cand_s > best:
                        best = cand_s
                        best_tier = "token_overlap"
        if best > 0.0:
            scored.append((best, best_tier, el))

    if not scored:
        return {
            "verdict": "NOT_FOUND",
            "element": None,
            "a_tau": 0,
            "phi_4": 0.0,
            "locator_tier": "none",
            "top1_margin": 0.0,
            "error": f"No visible interactive element matched text {text!r}.",
            "candidates": [],
        }

    scored.sort(key=lambda item: item[0], reverse=True)
    top_scored = scored[:8]
    temp = 0.18
    max_s = top_scored[0][0]
    exps = [math.exp((s - max_s) / temp) for s, _, _ in top_scored]
    z = sum(exps) or 1.0
    probs = [e / z for e in exps]
    a_tau, phi_4 = _kloster_metrics(probs, tau=tau)

    candidates: list[dict[str, Any]] = []
    for (score, tier_n, el), prob in zip(top_scored[:6], probs[:6]):
        candidates.append(
            {
                "ref": el.get("ref"),
                "tag": el.get("tag"),
                "role": el.get("role"),
                "text": str(el.get("text") or "")[:80],
                "aria_label": str(el.get("aria_label") or "")[:80],
                "locator_tier": tier_n,
                "score": round(score, 4),
                "prob": round(prob, 4),
            }
        )

    top1_prob = probs[0]
    top2_prob = probs[1] if len(probs) > 1 else 0.0
    top1_margin = round(top1_prob - top2_prob, 6)
    winner_tier = top_scored[0][1]
    if a_tau <= 1 or top1_margin >= 0.35:
        winner = top_scored[0][2]
        return {
            "verdict": "COMMIT",
            "element": winner,
            "ref": winner.get("ref"),
            "selector": winner.get("selector") or f'[data-gem-ref="{winner.get("ref")}"]',
            "a_tau": a_tau,
            "phi_4": phi_4,
            "top1_margin": top1_margin,
            "locator_tier": winner_tier,
            "candidates": candidates,
        }

    return {
        "verdict": "ABSTAIN_AMBIGUOUS",
        "element": None,
        "a_tau": a_tau,
        "phi_4": phi_4,
        "top1_margin": top1_margin,
        "locator_tier": winner_tier,
        "error": (
            f"Ambiguous text match for {text!r} (A_tau={a_tau}, Phi_4={phi_4:.3f}). "
            "Re-issue with an exact --ref from candidates."
        ),
        "candidates": candidates,
    }


_JS_AGENT_SNAPSHOT = r"""
(function() {
  var title = document.title || '';
  var url = window.location.href || '';
  var sel = (window.getSelection && window.getSelection().toString()) || '';
  var visible = (document.body && document.body.innerText) ? document.body.innerText.slice(0, 16000) : '';
  var hiddenParts = [];
  var captchaSignals = [];
  var hasPasswordField = false;
  var hasOtpField = false;

  try {
    var iframes = document.querySelectorAll('iframe');
    for (var fi = 0; fi < iframes.length; fi++) {
      var src = (iframes[fi].getAttribute('src') || '').toLowerCase();
      var ititle = (iframes[fi].getAttribute('title') || '').toLowerCase();
      if (src.indexOf('recaptcha') !== -1 || src.indexOf('hcaptcha') !== -1 ||
          src.indexOf('challenges.cloudflare.com') !== -1 || src.indexOf('turnstile') !== -1 ||
          ititle.indexOf('captcha') !== -1 || ititle.indexOf('verify') !== -1) {
        captchaSignals.push('iframe:' + (src || ititle).slice(0, 64));
      }
    }
    if (document.querySelector('.g-recaptcha, .h-captcha, .cf-turnstile, [data-sitekey], altcha-widget')) {
      captchaSignals.push('captcha_widget');
    }
  } catch (e) {}

  try {
    var nodes = document.querySelectorAll('*');
    for (var i = 0; i < Math.min(nodes.length, 2500); i++) {
      var el = nodes[i];
      var cs = window.getComputedStyle(el);
      var isHidden = (
        cs.display === 'none' ||
        cs.visibility === 'hidden' ||
        parseFloat(cs.opacity || '1') < 0.05 ||
        parseFloat(cs.fontSize || '12') < 1.5 ||
        el.getAttribute('aria-hidden') === 'true'
      );
      if (isHidden) {
        var txt = (el.textContent || '').trim();
        if (txt.length >= 12 && txt.length <= 2000) {
          hiddenParts.push(txt);
        }
      }
    }
  } catch (e) {}

  var elements = [];
  try {
    var q = 'a[href], button, input, textarea, select, [role="button"], [role="link"], [role="tab"], [contenteditable="true"]';
    var rawEls = document.querySelectorAll(q);
    var refIdx = 0;
    for (var j = 0; j < rawEls.length && elements.length < 120; j++) {
      var node = rawEls[j];
      var st = window.getComputedStyle(node);
      if (st.display === 'none' || st.visibility === 'hidden' || parseFloat(st.opacity || '1') < 0.05) {
        continue;
      }
      var rect = node.getBoundingClientRect();
      if (rect.width < 2 || rect.height < 2) {
        continue;
      }
      refIdx += 1;
      var ref = 'R' + refIdx;
      try { node.setAttribute('data-gem-ref', ref); } catch (e) {}
      var tag = (node.tagName || '').toLowerCase();
      var itype = (node.getAttribute('type') || '').toLowerCase();
      var ac = (node.getAttribute('autocomplete') || '').toLowerCase();
      var aria = (node.getAttribute('aria-label') || '').trim();
      var ph = (node.getAttribute('placeholder') || '').trim();
      var nameAttr = (node.getAttribute('name') || '').trim();
      var idAttr = (node.getAttribute('id') || '').trim();
      var txtVal = (node.innerText || node.textContent || node.value || '').replace(/\s+/g, ' ').trim();
      if (itype === 'password') {
        hasPasswordField = true;
        txtVal = '';
      }
      if (ac.indexOf('one-time-code') !== -1 || /otp|totp|2fa|mfa|verification code|security code/i.test(aria + ' ' + ph + ' ' + nameAttr)) {
        hasOtpField = true;
      }
      elements.push({
        ref: ref,
        tag: tag,
        type: itype,
        role: (node.getAttribute('role') || '').toLowerCase(),
        text: txtVal.slice(0, 120),
        aria_label: aria.slice(0, 120),
        placeholder: ph.slice(0, 120),
        name: nameAttr.slice(0, 80),
        id: idAttr.slice(0, 80),
        autocomplete: ac.slice(0, 60),
        href: (node.getAttribute('href') || '').slice(0, 240),
        disabled: Boolean(node.disabled || node.getAttribute('aria-disabled') === 'true'),
        selector: '[data-gem-ref="' + ref + '"]',
        bbox: {
          x: Math.round(rect.left),
          y: Math.round(rect.top),
          w: Math.round(rect.width),
          h: Math.round(rect.height)
        }
      });
    }
  } catch (e) {}

  return JSON.stringify({
    title: title,
    url: url,
    selection: sel.slice(0, 4000),
    visible_text: visible,
    hidden_text: hiddenParts.join('\n').slice(0, 8000),
    scroll_y: Math.round(window.scrollY || 0),
    scroll_height: Math.round((document.documentElement && document.documentElement.scrollHeight) || 0),
    viewport_w: Math.round(window.innerWidth || 0),
    viewport_h: Math.round(window.innerHeight || 0),
    elements: elements,
    safety: {
      has_captcha: captchaSignals.length > 0,
      captcha_signals: captchaSignals.slice(0, 8),
      has_password_field: hasPasswordField,
      has_otp_field: hasOtpField
    }
  });
})();
"""


def build_js_click(*, ref: str | None = None, selector: str | None = None) -> str:
    sel = f'[data-gem-ref="{ref}"]' if ref else str(selector or "")
    sel_json = json.dumps(sel)
    return f"""
(function() {{
  var el = document.querySelector({sel_json});
  if (!el) return JSON.stringify({{ok: false, error: 'Element not found for selector'}});
  var itype = (el.getAttribute('type') || '').toLowerCase();
  if (itype === 'password') {{
    return JSON.stringify({{ok: false, blocked: true, verdict: 'ABSTAIN_HUMAN_REQUIRED', reason: 'Refused clicking password input; human entry required.'}});
  }}
  try {{ el.scrollIntoView({{block: 'center', inline: 'center'}}); }} catch (e) {{}}
  try {{ el.focus(); }} catch (e) {{}}
  try {{
    var rect = el.getBoundingClientRect();
    var cx = rect.left + rect.width / 2;
    var cy = rect.top + rect.height / 2;
    var opts = {{bubbles: true, cancelable: true, view: window, clientX: cx, clientY: cy}};
    el.dispatchEvent(new MouseEvent('mousedown', opts));
    el.dispatchEvent(new MouseEvent('mouseup', opts));
    el.click();
  }} catch (e) {{
    el.click();
  }}
  return JSON.stringify({{
    ok: true,
    clicked: true,
    tag: (el.tagName || '').toLowerCase(),
    text: (el.innerText || el.textContent || '').replace(/\\s+/g, ' ').trim().slice(0, 120),
    href: (el.getAttribute('href') || '').slice(0, 240)
  }});
}})();
"""


def build_js_type(
    text: str,
    *,
    ref: str | None = None,
    selector: str | None = None,
    clear: bool = True,
    submit: bool = False,
) -> str:
    sel = f'[data-gem-ref="{ref}"]' if ref else str(selector or "")
    sel_json = json.dumps(sel)
    text_json = json.dumps(str(text))
    clear_js = "true" if clear else "false"
    submit_js = "true" if submit else "false"
    return f"""
(function() {{
  var el = {sel_json} ? document.querySelector({sel_json}) : document.activeElement;
  if (!el) return JSON.stringify({{ok: false, error: 'Input element not found'}});
  var itype = (el.getAttribute('type') || '').toLowerCase();
  var ac = (el.getAttribute('autocomplete') || '').toLowerCase();
  var meta = ((el.getAttribute('aria-label') || '') + ' ' + (el.getAttribute('placeholder') || '') + ' ' + (el.getAttribute('name') || '')).toLowerCase();
  if (itype === 'password' || ac.indexOf('one-time-code') !== -1 || /password|otp|totp|2fa|mfa|verification code|security code/.test(meta)) {{
    return JSON.stringify({{ok: false, blocked: true, verdict: 'ABSTAIN_HUMAN_REQUIRED', reason: 'Refused typing into password or OTP/2FA field; human entry required.'}});
  }}
  try {{ el.scrollIntoView({{block: 'center'}}); }} catch (e) {{}}
  try {{ el.focus(); }} catch (e) {{}}
  var val = {text_json};
  var isXterm = !!(el.classList && el.classList.contains('xterm-helper-textarea')) || !!(el.closest && el.closest('.xterm'));
  if (isXterm) {{
    var pasted = false;
    try {{
      var dt = new DataTransfer();
      dt.setData('text/plain', val);
      var pe = new ClipboardEvent('paste', {{bubbles: true, cancelable: true, clipboardData: dt}});
      pasted = el.dispatchEvent(pe) || true;
    }} catch (e) {{}}
    if (!pasted) {{
      try {{
        el.dispatchEvent(new InputEvent('input', {{bubbles: true, cancelable: true, data: val, inputType: 'insertFromPaste'}}));
      }} catch (e2) {{}}
    }}
    if ({submit_js}) {{
      ['keydown', 'keypress', 'keyup'].forEach(function(evType) {{
        el.dispatchEvent(new KeyboardEvent(evType, {{key: 'Enter', code: 'Enter', keyCode: 13, charCode: 13, which: 13, bubbles: true, cancelable: true}}));
      }});
    }}
    return JSON.stringify({{
      ok: true,
      typed_chars: val.length,
      tag: (el.tagName || '').toLowerCase(),
      xterm_pty: true,
      submitted: {submit_js}
    }});
  }}
  var editable = el.isContentEditable ? el : (el.querySelector ? el.querySelector('[contenteditable="true"]') : null);
  if (editable && editable.isContentEditable) {{
    try {{ editable.click(); }} catch (e) {{}}
    try {{ editable.focus(); }} catch (e) {{}}
    var ceLines = val.split('\\n');
    var insertedViaExec = false;
    try {{
      var sel = window.getSelection();
      var rng = document.createRange();
      rng.selectNodeContents(editable);
      if ({clear_js}) {{
        sel.removeAllRanges();
        sel.addRange(rng);
        document.execCommand('delete', false);
      }} else {{
        rng.collapse(false);
        sel.removeAllRanges();
        sel.addRange(rng);
      }}
      var okExec = true;
      for (var li = 0; li < ceLines.length; li++) {{
        if (ceLines[li].length > 0) {{
          okExec = document.execCommand('insertText', false, ceLines[li]) && okExec;
        }}
        if (li < ceLines.length - 1) {{
          document.execCommand('insertLineBreak', false);
        }}
      }}
      insertedViaExec = Boolean(okExec) && ((editable.innerText || editable.textContent || '').trim().length > 0 || val.length === 0);
    }} catch (e) {{
      insertedViaExec = false;
    }}
    if (!insertedViaExec) {{
      editable.textContent = {clear_js} ? val : ((editable.textContent || '') + val);
      try {{
        editable.dispatchEvent(new InputEvent('input', {{bubbles: true, data: val, inputType: 'insertText'}}));
      }} catch (e2) {{
        editable.dispatchEvent(new Event('input', {{bubbles: true}}));
      }}
    }}
    el = editable;
  }} else {{
    var nextVal = {clear_js} ? val : ((el.value || '') + val);
    var proto = el.tagName === 'TEXTAREA' ? window.HTMLTextAreaElement.prototype : window.HTMLInputElement.prototype;
    var desc = proto && Object.getOwnPropertyDescriptor(proto, 'value');
    if (desc && desc.set) {{
      desc.set.call(el, nextVal);
    }} else {{
      el.value = nextVal;
    }}
    el.dispatchEvent(new Event('input', {{bubbles: true}}));
    el.dispatchEvent(new Event('change', {{bubbles: true}}));
  }}
  if ({submit_js}) {{
    el.dispatchEvent(new KeyboardEvent('keydown', {{key: 'Enter', code: 'Enter', keyCode: 13, bubbles: true}}));
    el.dispatchEvent(new KeyboardEvent('keyup', {{key: 'Enter', code: 'Enter', keyCode: 13, bubbles: true}}));
    if (el.form && typeof el.form.requestSubmit === 'function') {{
      try {{ el.form.requestSubmit(); }} catch (e) {{}}
    }} else if (el.form && typeof el.form.submit === 'function') {{
      try {{ el.form.submit(); }} catch (e) {{}}
    }}
  }}
  return JSON.stringify({{
    ok: true,
    typed_chars: val.length,
    tag: (el.tagName || '').toLowerCase(),
    submitted: {submit_js}
  }});
}})();
"""


def build_js_actionability_probe(*, ref: str | None = None, selector: str | None = None) -> str:
    """Build deterministic 4-point closed-loop actionability probe (visible, stable, enabled, receivable)."""
    sel_expr = (
        f'document.querySelector(\'[data-gem-ref="{str(ref).strip()}"]\')'
        if ref
        else f"document.querySelector({json.dumps(str(selector or '').strip())})"
    )
    return f"""
(function() {{
  var el = null;
  try {{ el = {sel_expr}; }} catch (e) {{ return JSON.stringify({{ok: false, error: 'Invalid locator'}}); }}
  if (!el) return JSON.stringify({{ok: false, found: false, actionable: false, reason: 'not_found'}});
  var cs = window.getComputedStyle(el);
  var r1 = el.getBoundingClientRect();
  var visible = cs.display !== 'none' && cs.visibility !== 'hidden' && parseFloat(cs.opacity || '1') >= 0.05 && r1.width >= 2 && r1.height >= 2;
  var enabled = !el.disabled && el.getAttribute('aria-disabled') !== 'true' && cs.pointerEvents !== 'none';
  var cx = r1.left + r1.width * 0.5;
  var cy = r1.top + r1.height * 0.5;
  var inViewport = cx >= 0 && cy >= 0 && cx <= window.innerWidth && cy <= window.innerHeight;
  var topHit = inViewport ? document.elementFromPoint(cx, cy) : null;
  var receivable = !inViewport ? false : (topHit === el || (topHit && (el.contains(topHit) || topHit.contains(el))));
  var r2 = el.getBoundingClientRect();
  var stable = Math.abs(r2.left - r1.left) < 0.5 && Math.abs(r2.top - r1.top) < 0.5 && Math.abs(r2.width - r1.width) < 0.5;
  var actionable = Boolean(visible && stable && enabled && receivable);
  return JSON.stringify({{
    ok: true,
    found: true,
    visible: visible,
    stable: stable,
    enabled: enabled,
    receivable: receivable,
    actionable: actionable,
    rect: {{x: Math.round(r1.left), y: Math.round(r1.top), w: Math.round(r1.width), h: Math.round(r1.height)}},
    url: window.location.href || '',
    title: document.title || ''
  }});
}})();
"""


def build_js_query_selector(selector: str, *, require_visible: bool = False) -> str:
    """Build read-only DOM probe checking any CSS selector's existence and visibility."""
    sel_json = json.dumps(str(selector or "").strip())
    req_vis = "true" if require_visible else "false"
    return f"""
(function() {{
  var sel = {sel_json};
  if (!sel) return JSON.stringify({{ok: false, error: 'Empty CSS selector'}});
  var nodes = [];
  try {{ nodes = Array.prototype.slice.call(document.querySelectorAll(sel)); }}
  catch (e) {{ return JSON.stringify({{ok: false, error: 'Invalid CSS selector: ' + String(e)}}); }}
  var picked = null;
  var visCount = 0;
  for (var i = 0; i < nodes.length; i++) {{
    var n = nodes[i];
    var cs = window.getComputedStyle(n);
    var r = n.getBoundingClientRect();
    var isVis = cs.display !== 'none' && cs.visibility !== 'hidden' && parseFloat(cs.opacity || '1') >= 0.05 && r.width > 0 && r.height > 0;
    if (isVis) {{
      visCount += 1;
      if (!picked) picked = n;
    }} else if (!picked && !{req_vis}) {{
      picked = n;
    }}
  }}
  var found = {req_vis} ? (visCount > 0) : (nodes.length > 0);
  var tag = picked ? (picked.tagName || '').toLowerCase() : '';
  var txt = picked ? ((picked.innerText || picked.textContent || picked.value || '').replace(/\\s+/g, ' ').trim().slice(0, 200)) : '';
  var disabled = picked ? Boolean(picked.disabled || picked.getAttribute('aria-disabled') === 'true') : false;
  return JSON.stringify({{
    ok: true,
    selector: sel,
    found: found,
    visible: visCount > 0,
    count: nodes.length,
    visible_count: visCount,
    tag: tag,
    text: txt,
    disabled: disabled,
    url: window.location.href || '',
    title: document.title || ''
  }});
}})();
"""


def _guess_upload_mime(path: Path, explicit_mime: str | None = None) -> str:
    if explicit_mime and "/" in str(explicit_mime):
        return str(explicit_mime).strip()
    ext_map = {
        ".png": "image/png",
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".webp": "image/webp",
        ".gif": "image/gif",
        ".svg": "image/svg+xml",
        ".mp4": "video/mp4",
        ".webm": "video/webm",
        ".pdf": "application/pdf",
        ".txt": "text/plain",
        ".md": "text/markdown",
        ".json": "application/json",
        ".csv": "text/csv",
    }
    ext = path.suffix.lower()
    if ext in ext_map:
        return ext_map[ext]
    guessed, _ = mimetypes.guess_type(path.name)
    return guessed or "application/octet-stream"


def build_js_upload_file(
    file_path: str | Path,
    *,
    ref: str | None = None,
    selector: str | None = None,
    mime_type: str | None = None,
) -> tuple[str, dict[str, Any]]:
    """Read a local file (<= 24 MiB) and generate single-call DataTransfer upload JS."""
    p = Path(file_path).expanduser().resolve()
    if not p.is_file():
        raise FileNotFoundError(f"Upload file not found: {p}")
    raw = p.read_bytes()
    size_bytes = len(raw)
    if size_bytes <= 0:
        raise ValueError(f"Upload file is empty: {p}")
    if size_bytes > MAX_UPLOAD_FILE_BYTES:
        raise ValueError(f"Upload file exceeds {MAX_UPLOAD_FILE_BYTES // (1024 * 1024)} MiB cap ({size_bytes} bytes)")
    digest = hashlib.sha384(raw).hexdigest()
    mime = _guess_upload_mime(p, explicit_mime=mime_type)
    b64 = base64.b64encode(raw).decode("ascii")
    sel = f'[data-gem-ref="{ref}"]' if ref else str(selector or 'input[type="file"]').strip()
    meta = {
        "filename": p.name,
        "path": str(p),
        "mime_type": mime,
        "size_bytes": size_bytes,
        "sha384": digest,
        "selector": sel,
    }
    js = f"""
(function() {{
  var sel = {json.dumps(sel)};
  var target = null;
  try {{ target = document.querySelector(sel); }} catch (e) {{
    return JSON.stringify({{ok: false, error: 'Invalid file input selector: ' + String(e)}});
  }}
  if (target && (target.tagName || '').toLowerCase() !== 'input') {{
    var nested = target.querySelector('input[type="file"]');
    if (!nested) {{
      var scope = target;
      while (scope && !scope.querySelector('input[type="file"]')) scope = scope.parentElement;
      if (scope) {{
        var scopedAll = scope.querySelectorAll('input[type="file"]');
        nested = scopedAll.length ? scopedAll[scopedAll.length - 1] : null;
      }}
    }}
    target = nested || target;
  }}
  if (!target || (target.tagName || '').toLowerCase() !== 'input' || (target.getAttribute('type') || '').toLowerCase() !== 'file') {{
    var fallbackAll = document.querySelectorAll('input[type="file"]');
    if (!sel || sel === 'input[type="file"]') {{
      target = fallbackAll.length ? fallbackAll[fallbackAll.length - 1] : null;
    }}
  }}
  if (!target || (target.tagName || '').toLowerCase() !== 'input') {{
    return JSON.stringify({{ok: false, error: 'Target input[type=file] not found for selector: ' + sel}});
  }}
  var bstr = atob({json.dumps(b64)});
  var arr = new Uint8Array(bstr.length);
  for (var i = 0; i < bstr.length; i++) arr[i] = bstr.charCodeAt(i);
  var f = new File([arr], {json.dumps(p.name)}, {{type: {json.dumps(mime)}}});
  var dt = new DataTransfer();
  dt.items.add(f);
  target.files = dt.files;
  target.dispatchEvent(new Event('input', {{bubbles: true}}));
  target.dispatchEvent(new Event('change', {{bubbles: true}}));
  return JSON.stringify({{
    ok: true,
    uploaded: true,
    filename: f.name,
    size_bytes: f.size,
    mime_type: f.type,
    files_count: target.files ? target.files.length : 0
  }});
}})();
"""
    return js, meta


def build_js_scroll(*, dx: int = 0, dy: int = 600, to_top: bool = False, to_bottom: bool = False) -> str:
    if to_top:
        return "(function(){ window.scrollTo(0, 0); return JSON.stringify({ok: true, scroll_y: Math.round(window.scrollY || 0)}); })();"
    if to_bottom:
        return "(function(){ window.scrollTo(0, document.documentElement.scrollHeight || 999999); return JSON.stringify({ok: true, scroll_y: Math.round(window.scrollY || 0)}); })();"
    return (
        f"(function(){{ window.scrollBy({int(dx)}, {int(dy)}); "
        "return JSON.stringify({ok: true, scroll_y: Math.round(window.scrollY || 0)}); })();"
    )


def build_js_press_key(key: str) -> str:
    key_json = json.dumps(str(key or "Enter"))
    return f"""
(function() {{
  var el = document.activeElement || document.body;
  var itype = (el && el.getAttribute && (el.getAttribute('type') || '').toLowerCase()) || '';
  if (itype === 'password') {{
    return JSON.stringify({{ok: false, blocked: true, verdict: 'ABSTAIN_HUMAN_REQUIRED', reason: 'Refused key dispatch into password field.'}});
  }}
  var k = {key_json};
  var evInit = {{key: k, code: k, bubbles: true, cancelable: true}};
  el.dispatchEvent(new KeyboardEvent('keydown', evInit));
  el.dispatchEvent(new KeyboardEvent('keypress', evInit));
  el.dispatchEvent(new KeyboardEvent('keyup', evInit));
  return JSON.stringify({{ok: true, key: k, target: (el.tagName || 'body').toLowerCase()}});
}})();
"""


class _ThreadingLoopbackServer(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True
    allow_reuse_address = True


class GemBrowserControlServer:
    """Strictly loopback, token-authenticated HTTP+JSON control bridge for GEM Browser."""

    def __init__(
        self,
        dispatch: Callable[[str, dict[str, Any]], dict[str, Any]],
        *,
        session_dir: Path | None = None,
        engine: str = "webkit2gtk",
        handoff_enabled: bool = True,
        port: int = 0,
        token_path: Path | None = None,
        live_descriptor_path: Path | None = None,
        on_handoff_change: Callable[[bool], None] | None = None,
        on_human_required: Callable[[str], None] | None = None,
    ) -> None:
        self._dispatch = dispatch
        self.session_dir = Path(session_dir) if session_dir else None
        self.engine = str(engine)
        self._handoff_enabled = bool(handoff_enabled)
        self._handoff_lock = threading.Lock()
        self._requested_port = int(port)
        self._token_path = token_path or default_control_token_path()
        self._live_path = live_descriptor_path or default_live_browser_path()
        self._on_handoff_change = on_handoff_change
        self._on_human_required = on_human_required
        self._token = ensure_control_token(self._token_path)
        self._httpd: _ThreadingLoopbackServer | None = None
        self._thread: threading.Thread | None = None
        self.port: int = 0
        self.started_at: float = 0.0

    @property
    def base_url(self) -> str:
        return f"http://127.0.0.1:{self.port}" if self.port else ""

    @property
    def handoff_enabled(self) -> bool:
        with self._handoff_lock:
            return self._handoff_enabled

    def set_handoff_enabled(self, enabled: bool) -> bool:
        with self._handoff_lock:
            self._handoff_enabled = bool(enabled)
            cur = self._handoff_enabled
        self._write_descriptors()
        if self._on_handoff_change is not None:
            try:
                self._on_handoff_change(cur)
            except Exception:
                pass
        return cur

    def descriptor(self) -> dict[str, Any]:
        return {
            "contract": CONTRACT_VERSION,
            "engine": self.engine,
            "url": self.base_url,
            "port": self.port,
            "pid": os.getpid(),
            "session_id": self.session_dir.name if self.session_dir else "",
            "handoff_enabled": self.handoff_enabled,
            "started_at": self.started_at,
        }

    def _write_descriptors(self) -> None:
        if not self.port:
            return
        desc = self.descriptor()
        payload = json.dumps(desc, indent=2, sort_keys=True) + "\n"
        targets = [self._live_path]
        if self.session_dir is not None and self.session_dir.is_dir():
            targets.append(self.session_dir / "browser_control.json")
        for target in targets:
            try:
                target.parent.mkdir(parents=True, exist_ok=True)
                tmp = target.with_suffix(".tmp")
                tmp.write_text(payload, encoding="utf-8")
                os.replace(tmp, target)
            except OSError:
                pass

    def _remove_descriptors(self) -> None:
        for target in [self._live_path]:
            try:
                if target.is_file():
                    data = json.loads(target.read_text(encoding="utf-8"))
                    if int(data.get("port") or 0) == self.port and int(data.get("pid") or 0) == os.getpid():
                        target.unlink(missing_ok=True)
            except Exception:
                pass

    def start(self) -> str:
        if self._httpd is not None:
            return self.base_url
        outer = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, fmt: str, *args: Any) -> None:
                return

            def _send_json(self, code: int, obj: Mapping[str, Any]) -> None:
                body = json.dumps(dict(obj), ensure_ascii=True, default=str).encode("utf-8")
                self.send_response(code)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(body)

            def _authorize(self) -> bool:
                host_hdr = (self.headers.get("Host") or "").split(":")[0].strip().lower()
                if host_hdr and host_hdr not in LOOPBACK_HOSTS:
                    self._send_json(403, {"ok": False, "error": f"Non-loopback Host refused: {host_hdr}"})
                    return False
                given = (self.headers.get("X-GEM-Browser-Token") or "").strip()
                if not given or not hmac.compare_digest(given, outer._token):
                    self._send_json(401, {"ok": False, "error": "Unauthorized: invalid X-GEM-Browser-Token"})
                    return False
                return True

            def _read_json_body(self) -> dict[str, Any]:
                length = int(self.headers.get("Content-Length") or "0")
                if length <= 0:
                    return {}
                if length > 4_000_000:
                    raise ValueError("Payload exceeds 4 MB limit")
                raw = self.rfile.read(length).decode("utf-8", errors="replace")
                data = json.loads(raw) if raw.strip() else {}
                return data if isinstance(data, dict) else {}

            def do_GET(self) -> None:  # noqa: N802
                if not self._authorize():
                    return
                parsed = urllib.parse.urlparse(self.path)
                if parsed.path == "/api/browser/status":
                    live = {}
                    try:
                        live = outer._dispatch("status", {})
                    except Exception as exc:
                        live = {"error": str(exc)}
                    out = {
                        "ok": True,
                        "available": True,
                        "live": outer.handoff_enabled,
                        "connected": True,
                        "paused": not outer.handoff_enabled,
                        "handoff_enabled": outer.handoff_enabled,
                        "contract": CONTRACT_VERSION,
                        "engine": outer.engine,
                        "port": outer.port,
                        "pid": os.getpid(),
                        "session_id": outer.session_dir.name if outer.session_dir else "",
                        "constitutional": CONSTITUTIONAL_INVARIANTS,
                    }
                    if isinstance(live, Mapping):
                        for k, v in live.items():
                            if k not in ("constitutional", "contract"):
                                out[k] = v
                    self._send_json(200, out)
                    return
                self._send_json(404, {"ok": False, "error": f"Unknown GET path: {parsed.path}"})

            def do_POST(self) -> None:  # noqa: N802
                if not self._authorize():
                    return
                parsed = urllib.parse.urlparse(self.path)
                if parsed.path == "/api/browser/pause":
                    outer.set_handoff_enabled(False)
                    self._send_json(200, {"ok": True, "paused": True, "handoff_enabled": False})
                    return
                if parsed.path == "/api/browser/resume":
                    outer.set_handoff_enabled(True)
                    self._send_json(200, {"ok": True, "paused": False, "handoff_enabled": True})
                    return
                if parsed.path == "/api/browser/action":
                    try:
                        body = self._read_json_body()
                    except Exception as exc:
                        self._send_json(400, {"ok": False, "error": f"Invalid JSON body: {exc}"})
                        return
                    action = str(body.get("action") or "").strip().lower()
                    params = body.get("params") if isinstance(body.get("params"), dict) else {}
                    if not action:
                        self._send_json(400, {"ok": False, "error": "Missing action field"})
                        return
                    if action in MUTATING_ACTIONS and not outer.handoff_enabled:
                        self._send_json(
                            423,
                            {
                                "ok": False,
                                "verdict": "PAUSED_BY_HUMAN",
                                "paused": True,
                                "error": (
                                    f"Agent Handoff is PAUSED by human in GEM Browser toolbar; "
                                    f"refused action {action!r}."
                                ),
                            },
                        )
                        return
                    if action == "eval_js":
                        policy = check_eval_js_policy(str(params.get("script") or ""))
                        if not policy["allowed"]:
                            self._send_json(
                                403,
                                {
                                    "ok": False,
                                    "verdict": policy["verdict"],
                                    "error": policy["reason"],
                                },
                            )
                            return
                    try:
                        res = outer._dispatch(action, params)
                    except Exception as exc:
                        self._send_json(500, {"ok": False, "error": f"Dispatch error ({action}): {exc}"})
                        return
                    if isinstance(res, Mapping) and res.get("verdict") == "ABSTAIN_HUMAN_REQUIRED":
                        reason = str(res.get("reason") or res.get("error") or "Human verification required.")
                        if outer._on_human_required is not None:
                            try:
                                outer._on_human_required(reason)
                            except Exception:
                                pass
                    self._send_json(200, res if isinstance(res, Mapping) else {"ok": True, "result": res})
                    return
                self._send_json(404, {"ok": False, "error": f"Unknown POST path: {parsed.path}"})

        self._httpd = _ThreadingLoopbackServer(("127.0.0.1", self._requested_port), Handler)
        self.port = int(self._httpd.server_address[1])
        self.started_at = time.time()
        self._thread = threading.Thread(target=self._httpd.serve_forever, daemon=True, name="gem-browser-ctl")
        self._thread.start()
        self._write_descriptors()
        return self.base_url

    def stop(self) -> None:
        self._remove_descriptors()
        httpd = self._httpd
        self._httpd = None
        if httpd is not None:
            try:
                httpd.shutdown()
            except Exception:
                pass
            try:
                httpd.server_close()
            except Exception:
                pass


class GemBrowserControlClient:
    """Pure-Python stdlib client for driving GEM's live built-in WebKit2GTK browser."""

    def __init__(
        self,
        *,
        base_url: str | None = None,
        token: str | None = None,
        token_path: Path | None = None,
        live_descriptor_path: Path | None = None,
        timeout_s: float = 15.0,
    ) -> None:
        self._explicit_url = validate_loopback_url(base_url) if base_url else None
        self._explicit_token = token
        self._token_path = token_path or default_control_token_path()
        self._live_path = live_descriptor_path or default_live_browser_path()
        self.timeout_s = float(timeout_s)
        self.mouton = MoutonBrowserPilotController(tau=KLOSTER_TAU, max_retries=2)

    def discover_descriptor(self) -> dict[str, Any] | None:
        if self._explicit_url:
            return {"url": self._explicit_url, "engine": "webkit2gtk"}
        try:
            if not self._live_path.is_file():
                return None
            data = json.loads(self._live_path.read_text(encoding="utf-8"))
            if not isinstance(data, dict) or not data.get("url"):
                return None
            pid = int(data.get("pid") or 0)
            if pid and not _pid_alive(pid):
                return None
            validate_loopback_url(str(data["url"]))
            return data
        except Exception:
            return None

    @property
    def base_url(self) -> str:
        desc = self.discover_descriptor()
        return str(desc.get("url") or "") if desc else ""

    def _token(self) -> str | None:
        if self._explicit_token is not None:
            return self._explicit_token.strip() or None
        return load_control_token(self._token_path)

    def request(
        self,
        path: str,
        *,
        method: str = "GET",
        payload: Mapping[str, Any] | None = None,
        timeout: float | None = None,
    ) -> dict[str, Any]:
        url_base = self.base_url
        if not url_base:
            return {
                "ok": False,
                "available": False,
                "error": "No live Browser window found (click Browser in GEM).",
            }
        tok = self._token()
        if not tok:
            return {
                "ok": False,
                "available": False,
                "error": f"GEM Browser control token missing ({self._token_path}).",
            }
        url = f"{url_base}{path}"
        data = json.dumps(dict(payload)).encode("utf-8") if payload is not None else None
        headers = {"X-GEM-Browser-Token": tok}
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
                exc.close()
            except Exception:
                pass
            try:
                parsed = json.loads(body)
                if isinstance(parsed, dict):
                    parsed.setdefault("http_status", exc.code)
                    return parsed
            except ValueError:
                pass
            return {"ok": False, "http_status": exc.code, "error": f"HTTP {exc.code}: {body[:240]}"}
        except Exception as exc:
            return {"ok": False, "available": False, "error": f"GEM Browser control unreachable ({url_base}): {exc}"}

    def status(self, *, timeout: float = 2.0) -> dict[str, Any]:
        return self.request("/api/browser/status", method="GET", timeout=timeout)

    def is_live(self, *, timeout: float = 1.0) -> bool:
        st = self.status(timeout=timeout)
        return bool(st.get("ok") and st.get("connected"))

    def ensure_running(
        self,
        *,
        initial_url: str = "gem://home",
        timeout_s: float = 18.0,
        spawn_if_needed: bool = True,
    ) -> dict[str, Any]:
        """Connect to the live GEM Browser or auto-launch it cleanly if not running."""
        st = self.status(timeout=2.0)
        if st.get("ok") and st.get("connected"):
            return {"ok": True, "already_running": True, "spawned": False, "status": st}
        if not spawn_if_needed:
            return {"ok": False, "already_running": False, "spawned": False, "error": st.get("error") or "GEM Browser not running."}
        if os.environ.get("PYTEST_CURRENT_TEST") or os.environ.get("GEM_NO_EXTERNAL_LAUNCH") == "1":
            return {"ok": False, "already_running": False, "spawned": False, "error": "Test guard: skipped auto-launching GEM Browser."}
        env = dict(os.environ)
        env.setdefault("DISPLAY", ":0")
        env.setdefault("WAYLAND_DISPLAY", "wayland-0")
        env.setdefault("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}")
        gem_bin = shutil.which("gem-dashboard") or "/home/cowboy/bin/gem-dashboard"
        cmd = (
            [gem_bin, "browser-window", "--url", str(initial_url or "gem://home")]
            if Path(gem_bin).is_file() and os.access(gem_bin, os.X_OK)
            else [sys.executable, "-m", "caustic.cli", "browser-window", "--url", str(initial_url or "gem://home")]
        )
        proc = subprocess.Popen(
            cmd,
            env=env,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
        deadline = time.monotonic() + max(2.0, float(timeout_s))
        while time.monotonic() < deadline:
            st = self.status(timeout=1.5)
            if st.get("ok") and st.get("connected"):
                return {"ok": True, "already_running": False, "spawned": True, "pid": proc.pid, "status": st}
            time.sleep(0.4)
        return {
            "ok": False,
            "already_running": False,
            "spawned": True,
            "pid": proc.pid,
            "error": f"GEM Browser did not become ready within {timeout_s:.0f}s.",
        }

    def pause(self) -> dict[str, Any]:
        return self.request("/api/browser/pause", method="POST", payload={}, timeout=4.0)

    def resume(self) -> dict[str, Any]:
        return self.request("/api/browser/resume", method="POST", payload={}, timeout=4.0)

    def present(self) -> dict[str, Any]:
        return self.action("present", {}, timeout=4.0)

    def action(self, name: str, params: Mapping[str, Any] | None = None, *, timeout: float | None = None) -> dict[str, Any]:
        return self.request(
            "/api/browser/action",
            method="POST",
            payload={"action": name, "params": dict(params or {})},
            timeout=timeout or self.timeout_s,
        )

    def tabs(self) -> dict[str, Any]:
        return self.action("tabs")

    def open_tab(self, url: str) -> dict[str, Any]:
        return self.action("new_tab", {"url": url})

    def activate_tab(self, tab_id: int) -> dict[str, Any]:
        return self.action("activate_tab", {"tab_id": int(tab_id)})

    def close_tab(self, tab_id: int) -> dict[str, Any]:
        return self.action("close_tab", {"tab_id": int(tab_id)})

    def navigate(self, url: str, *, tab_id: int | None = None) -> dict[str, Any]:
        p: dict[str, Any] = {"url": url}
        if tab_id is not None:
            p["tab_id"] = int(tab_id)
        return self.action("navigate", p)

    def back(self, *, tab_id: int | None = None) -> dict[str, Any]:
        return self.action("back", {"tab_id": tab_id} if tab_id is not None else {})

    def forward(self, *, tab_id: int | None = None) -> dict[str, Any]:
        return self.action("forward", {"tab_id": tab_id} if tab_id is not None else {})

    def reload(self, *, tab_id: int | None = None) -> dict[str, Any]:
        return self.action("reload", {"tab_id": tab_id} if tab_id is not None else {})

    def snapshot(self, *, tab_id: int | None = None) -> dict[str, Any]:
        res = self.action("snapshot", {"tab_id": tab_id} if tab_id is not None else {})
        if isinstance(res, dict):
            res.setdefault(
                "provenance",
                {
                    "taint_class": "DRI_TAINT_WEB_UNTRUSTED",
                    "taint_bits": 2,
                    "can_drive_privileged_exec": False,
                },
            )
        return res

    def click(
        self,
        *,
        ref: str | None = None,
        selector: str | None = None,
        text: str | None = None,
        tab_id: int | None = None,
    ) -> dict[str, Any]:
        p: dict[str, Any] = {}
        if ref:
            p["ref"] = ref
        if selector:
            p["selector"] = selector
        if text:
            p["text"] = text
        if tab_id is not None:
            p["tab_id"] = int(tab_id)
        return self.action("click", p)

    def type_text(
        self,
        text: str,
        *,
        ref: str | None = None,
        selector: str | None = None,
        clear: bool = True,
        submit: bool = False,
        tab_id: int | None = None,
    ) -> dict[str, Any]:
        p: dict[str, Any] = {"text": text, "clear": bool(clear), "submit": bool(submit)}
        if ref:
            p["ref"] = ref
        if selector:
            p["selector"] = selector
        if tab_id is not None:
            p["tab_id"] = int(tab_id)
        return self.action("type", p)

    def scroll(
        self,
        *,
        dx: int = 0,
        dy: int = 600,
        to_top: bool = False,
        to_bottom: bool = False,
        tab_id: int | None = None,
    ) -> dict[str, Any]:
        p: dict[str, Any] = {"dx": int(dx), "dy": int(dy), "to_top": bool(to_top), "to_bottom": bool(to_bottom)}
        if tab_id is not None:
            p["tab_id"] = int(tab_id)
        return self.action("scroll", p)

    def press_key(self, key: str, *, tab_id: int | None = None) -> dict[str, Any]:
        p: dict[str, Any] = {"key": key}
        if tab_id is not None:
            p["tab_id"] = int(tab_id)
        return self.action("press_key", p)

    def query_selector(
        self,
        selector: str,
        *,
        require_visible: bool = False,
        tab_id: int | None = None,
    ) -> dict[str, Any]:
        """Probe any CSS selector in the live DOM (returns found, visible, count, tag, text, disabled)."""
        p: dict[str, Any] = {"selector": str(selector or "").strip(), "require_visible": bool(require_visible)}
        if tab_id is not None:
            p["tab_id"] = int(tab_id)
        res = self.action("query_selector", p, timeout=10.0)
        # Graceful fallback when talking to a pre-upgrade GEM Browser process
        if not res.get("ok") and "unsupported" in str(res.get("error") or "").lower():
            ev = self.eval_js(build_js_query_selector(str(selector or ""), require_visible=require_visible), tab_id=tab_id)
            val = ev.get("value")
            if isinstance(val, str):
                try:
                    return json.loads(val)
                except Exception:
                    pass
            return ev
        return res

    def upload_file(
        self,
        file_path: str | Path,
        *,
        ref: str | None = None,
        selector: str | None = None,
        mime_type: str | None = None,
        tab_id: int | None = None,
        timeout: float = 30.0,
    ) -> dict[str, Any]:
        """Attach a local file (<= 24 MiB) to a page <input type='file'> in one atomic RPC call."""
        p: dict[str, Any] = {"path": str(Path(file_path).expanduser().resolve())}
        if ref:
            p["ref"] = ref
        if selector:
            p["selector"] = selector
        if mime_type:
            p["mime_type"] = mime_type
        if tab_id is not None:
            p["tab_id"] = int(tab_id)
        return self.action("upload_file", p, timeout=timeout)

    def detect_drm(self, *, tab_id: int | None = None) -> dict[str, Any]:
        """Probe active tab for Widevine/EME DRM requirements and host CDM availability."""
        return self.action("detect_drm", {"tab_id": int(tab_id)} if tab_id is not None else {}, timeout=10.0)

    def open_protected_media(self, url: str | None = None, *, tab_id: int | None = None) -> dict[str, Any]:
        """Open active tab (or explicit URL) in GEM's isolated Widevine Protected Media player."""
        p: dict[str, Any] = {}
        if url:
            p["url"] = str(url)
        if tab_id is not None:
            p["tab_id"] = int(tab_id)
        return self.action("open_protected_media", p, timeout=12.0)

    def wait_for(
        self,
        *,
        selector: str | None = None,
        text: str | None = None,
        url_contains: str | None = None,
        load_idle: bool = False,
        require_visible: bool = False,
        timeout_s: float = 10.0,
        poll_interval_s: float = 0.35,
        tab_id: int | None = None,
    ) -> dict[str, Any]:
        """Wait for a real CSS selector, visible text, URL substring, and/or load idle (fail-fast on CAPTCHA/pause)."""
        deadline = time.monotonic() + max(0.3, float(timeout_s))
        poll = max(0.05, float(poll_interval_s))
        last_url = ""
        last_title = ""
        while time.monotonic() <= deadline:
            if load_idle:
                t_res = self.tabs()
                if t_res.get("ok"):
                    t_list = t_res.get("tabs") or []
                    cur_t = None
                    if tab_id is not None:
                        cur_t = next((t for t in t_list if int(t.get("id", -1)) == int(tab_id)), None)
                    else:
                        cur_t = next((t for t in t_list if t.get("active")), t_list[0] if t_list else None)
                    if cur_t and cur_t.get("loading"):
                        last_url = str(cur_t.get("url") or last_url)
                        time.sleep(poll)
                        continue
                    if cur_t and not selector and not text and not url_contains:
                        return {"ok": True, "matched": "load_idle", "url": cur_t.get("url"), "title": cur_t.get("title")}

            if selector and not text:
                q_res = self.query_selector(selector, require_visible=require_visible, tab_id=tab_id)
                if q_res.get("http_status") == 423 or q_res.get("verdict") in ("PAUSED_BY_HUMAN", "ABSTAIN_HUMAN_REQUIRED"):
                    return q_res
                last_url = str(q_res.get("url") or last_url)
                last_title = str(q_res.get("title") or last_title)
                if q_res.get("ok") and q_res.get("found"):
                    if not url_contains or url_contains.lower() in last_url.lower():
                        return {
                            "ok": True,
                            "matched": "selector",
                            "selector": selector,
                            "visible": bool(q_res.get("visible")),
                            "count": int(q_res.get("count") or 1),
                            "url": last_url,
                            "title": last_title,
                        }
                time.sleep(poll)
                continue

            snap = self.snapshot(tab_id=tab_id)
            if snap.get("http_status") == 423 or snap.get("verdict") in ("PAUSED_BY_HUMAN", "ABSTAIN_HUMAN_REQUIRED"):
                return snap
            if snap.get("ok"):
                last_url = str(snap.get("url") or "")
                last_title = str(snap.get("title") or "")
                safety = snap.get("safety") if isinstance(snap.get("safety"), Mapping) else {}
                if safety.get("has_captcha"):
                    return {
                        "ok": False,
                        "verdict": "ABSTAIN_HUMAN_REQUIRED",
                        "reason": "CAPTCHA / human verification gate detected while waiting.",
                        "signals": safety.get("captcha_signals") or [],
                        "url": last_url,
                    }
                url_ok = (not url_contains) or (url_contains.lower() in last_url.lower())
                text_ok = (not text) or (text.lower() in str(snap.get("visible_text") or "").lower())
                sel_ok = True
                if selector:
                    q_res = self.query_selector(selector, require_visible=require_visible, tab_id=tab_id)
                    sel_ok = bool(q_res.get("ok") and q_res.get("found"))
                if url_ok and text_ok and sel_ok:
                    matched_kind = "selector" if selector else ("text" if text else "url_contains")
                    return {"ok": True, "matched": matched_kind, "url": last_url, "title": last_title}
            time.sleep(poll)
        return {
            "ok": False,
            "error": f"Timed out after {timeout_s:.1f}s waiting for target.",
            "last_url": last_url,
            "last_title": last_title,
        }

    def screenshot(self, *, tab_id: int | None = None) -> dict[str, Any]:
        return self.action("screenshot", {"tab_id": tab_id} if tab_id is not None else {}, timeout=20.0)

    def mouton_status(self) -> dict[str, Any]:
        """Return live Michele Mouton confidence/martingale/SLO status for this browser client."""
        return self.mouton.snapshot()

    def pace_note_preflight(
        self,
        action: str,
        *,
        snapshot: Mapping[str, Any] | None = None,
        resolved_target: Mapping[str, Any] | None = None,
        actionability_ok: bool = True,
    ) -> dict[str, Any]:
        """Evaluate pre-flight Michele Mouton pace-note gate before DOM actuation."""
        snap = dict(snapshot or {})
        safety = snap.get("safety") if isinstance(snap.get("safety"), Mapping) else {}
        taint = snap.get("taint") if isinstance(snap.get("taint"), Mapping) else {}
        url = str(snap.get("url") or "")
        vis = str(snap.get("visible_text") or "")
        dom_hash = hashlib.sha384(f"{url}|{snap.get('title', '')}|{len(vis)}".encode("utf-8")).hexdigest()[:16] if snap else ""
        res_t = dict(resolved_target or {})
        cands = res_t.get("candidates") or []
        probs = [float(c.get("prob", 0.0)) for c in cands if isinstance(c, Mapping) and c.get("prob") is not None]
        if not probs:
            probs = [1.0] if res_t.get("verdict") == "COMMIT" else ([0.5, 0.5] if res_t.get("verdict") == "ABSTAIN_AMBIGUOUS" else [])
        tier = str(res_t.get("locator_tier") or ("ref" if res_t.get("ref") else "selector"))
        return self.mouton.evaluate_pace_note(
            action=action,
            probs=probs,
            locator_tier=tier,
            captcha_detected=bool(safety.get("has_captcha") or snap.get("captcha_detected")),
            auth_field_detected=bool(safety.get("has_password") or safety.get("has_otp")),
            taint_risk=str(taint.get("risk") or "CLEAN"),
            dom_hash=dom_hash,
            actionability_ok=bool(actionability_ok),
        )

    def mouton_click(
        self,
        *,
        ref: str | None = None,
        selector: str | None = None,
        text: str | None = None,
        tab_id: int | None = None,
    ) -> dict[str, Any]:
        """Closed-loop Mouton click: snapshot -> semantic Kloster lock -> pace-note -> bounded retry (<=2)."""
        snap = self.snapshot(tab_id=tab_id)
        if not snap.get("ok"):
            self.mouton.slo_guard.record(ok=False, action="click", latency_ms=0.0, locator_tier="none")
            return snap
        resolved = resolve_element_target(
            list(snap.get("elements") or []),
            ref=ref,
            selector=selector,
            text=text,
        )
        note = self.pace_note_preflight("click", snapshot=snap, resolved_target=resolved, actionability_ok=True)
        if not note["allowed"]:
            self.mouton.slo_guard.record(ok=False, action="click", latency_ms=0.0, locator_tier=str(resolved.get("locator_tier") or "none"))
            return {
                "ok": False,
                "verdict": note["verdict"],
                "pace_callout": note["pace_callout"],
                "resolved": resolved,
                "mouton_gate": note["gate"],
                "slo": note["slo"],
                "error": f"Mouton click gate abstained ({note['verdict']}): {note['pace_callout']}",
            }
        schedule = note["retry_schedule_s"]
        last_res: dict[str, Any] = {"ok": False, "error": "No click attempted"}
        for idx in range(1 + len(schedule)):
            t0 = time.monotonic()
            res = self.click(ref=resolved.get("ref"), selector=resolved.get("selector"), tab_id=tab_id)
            lat_ms = (time.monotonic() - t0) * 1000.0
            ok = bool(res.get("ok"))
            self.mouton.slo_guard.record(ok=ok, action="click", latency_ms=lat_ms, locator_tier=str(resolved.get("locator_tier") or "ref"))
            last_res = dict(res)
            last_res["attempts"] = idx + 1
            last_res["pace_callout"] = note["pace_callout"]
            last_res["locator_tier"] = resolved.get("locator_tier")
            last_res["mouton_slo"] = self.mouton.slo_guard.status()
            if ok or res.get("http_status") == 423 or str(res.get("verdict") or "").startswith(("ABSTAIN_", "PAUSED_")):
                return last_res
            if idx < len(schedule):
                time.sleep(min(1.0, float(schedule[idx])))
        return last_res

    def eval_js(self, script: str, *, tab_id: int | None = None) -> dict[str, Any]:
        p: dict[str, Any] = {"script": script}
        if tab_id is not None:
            p["tab_id"] = int(tab_id)
        res = self.action("eval_js", p)
        if isinstance(res, dict):
            res.setdefault(
                "provenance",
                {
                    "taint_class": "DRI_TAINT_WEB_UNTRUSTED",
                    "taint_bits": 2,
                    "can_drive_privileged_exec": False,
                },
            )
        return res

    def taint_scan(self, *, tab_id: int | None = None) -> dict[str, Any]:
        return self.action("taint", {"tab_id": tab_id} if tab_id is not None else {})

    def send_to_repeater(self, *, tab_id: int | None = None) -> dict[str, Any]:
        return self.action("repeater", {"tab_id": tab_id} if tab_id is not None else {})

    def audit_claims(self, *, tab_id: int | None = None) -> dict[str, Any]:
        return self.action("claims", {"tab_id": tab_id} if tab_id is not None else {}, timeout=25.0)

    def compile_page(self, *, url: str | None = None, tab_id: int | None = None) -> dict[str, Any]:
        p: dict[str, Any] = {}
        if url:
            p["url"] = url
        if tab_id is not None:
            p["tab_id"] = int(tab_id)
        return self.action("compile_page", p, timeout=25.0)

    def run_wavefront(
        self,
        *,
        seeds: list[str] | None = None,
        expand_linked: bool = True,
        max_nodes: int = 6,
        tab_id: int | None = None,
    ) -> dict[str, Any]:
        p: dict[str, Any] = {"expand_linked": bool(expand_linked), "max_nodes": int(max_nodes)}
        if seeds:
            p["seeds"] = list(seeds)
        if tab_id is not None:
            p["tab_id"] = int(tab_id)
        return self.action("run_wavefront", p, timeout=35.0)

    def merkle_diff(self, *, url: str | None = None, limit: int = 10, tab_id: int | None = None) -> dict[str, Any]:
        p: dict[str, Any] = {"limit": int(limit)}
        if url:
            p["url"] = url
        if tab_id is not None:
            p["tab_id"] = int(tab_id)
        return self.action("merkle_diff", p, timeout=10.0)

    def proof_bundle(self, *, tab_id: int | None = None) -> dict[str, Any]:
        return self.action("proof_bundle", {"tab_id": tab_id} if tab_id is not None else {}, timeout=25.0)

    def toggle_xray(self, *, enabled: bool | None = None, tab_id: int | None = None) -> dict[str, Any]:
        p: dict[str, Any] = {}
        if enabled is not None:
            p["enabled"] = bool(enabled)
        if tab_id is not None:
            p["tab_id"] = int(tab_id)
        return self.action("toggle_xray", p, timeout=12.0)

    def list_petals(self) -> dict[str, Any]:
        return self.action("list_petals", {}, timeout=6.0)

    def switch_petal(self, petal: str, *, open_tab: bool = False, url: str | None = None) -> dict[str, Any]:
        p: dict[str, Any] = {"petal": petal, "open_tab": bool(open_tab)}
        if url:
            p["url"] = url
        return self.action("switch_petal", p, timeout=10.0)

    def roundtable_diff(
        self,
        *,
        url: str | None = None,
        petals: list[str] | None = None,
        tab_id: int | None = None,
    ) -> dict[str, Any]:
        p: dict[str, Any] = {}
        if url:
            p["url"] = url
        if petals:
            p["petals"] = list(petals)
        if tab_id is not None:
            p["tab_id"] = int(tab_id)
        return self.action("roundtable_diff", p, timeout=30.0)

    def gateway_wire(
        self,
        *,
        enabled: bool | None = None,
        port: int | None = None,
        tab_id: int | None = None,
    ) -> dict[str, Any]:
        p: dict[str, Any] = {}
        if enabled is not None:
            p["enabled"] = bool(enabled)
        if port is not None:
            p["port"] = int(port)
        if tab_id is not None:
            p["tab_id"] = int(tab_id)
        return self.action("gateway_wire", p, timeout=12.0)

    def gateway_pipe(
        self,
        prompt: str,
        *,
        port: int | None = None,
        tab_id: int | None = None,
    ) -> dict[str, Any]:
        p: dict[str, Any] = {"prompt": prompt}
        if port is not None:
            p["port"] = int(port)
        if tab_id is not None:
            p["tab_id"] = int(tab_id)
        return self.action("gateway_pipe", p, timeout=45.0)

    def copilot_glass(
        self,
        *,
        mode: str = "probe",
        ref: str | None = None,
        selector: str | None = None,
        text: str | None = None,
        persistent: bool = False,
        tab_id: int | None = None,
    ) -> dict[str, Any]:
        p: dict[str, Any] = {"mode": mode, "persistent": bool(persistent)}
        if ref:
            p["ref"] = ref
        if selector:
            p["selector"] = selector
        if text:
            p["text"] = text
        if tab_id is not None:
            p["tab_id"] = int(tab_id)
        return self.action("copilot_glass", p, timeout=12.0)

    def macro_record(
        self,
        mode: str = "start",
        *,
        name: str | None = None,
        description: str = "",
    ) -> dict[str, Any]:
        p: dict[str, Any] = {"mode": mode, "description": description}
        if name:
            p["name"] = name
        return self.action("macro_record", p, timeout=10.0)

    def macro_list(self) -> dict[str, Any]:
        return self.action("macro_list", {}, timeout=8.0)

    def macro_replay(self, name: str | None = None, *, stop_on_error: bool = True) -> dict[str, Any]:
        p: dict[str, Any] = {"stop_on_error": bool(stop_on_error)}
        if name:
            p["name"] = name
        return self.action("macro_replay", p, timeout=60.0)


def discover_chromium_binary(*, prefer_browser: str | None = None) -> str | None:
    """Locate an installed Chromium-family binary (Brave, Chrome, Chromium, Edge, Vivaldi)."""
    brave_cands = (
        "/snap/bin/brave",
        shutil.which("brave-browser"),
        shutil.which("brave"),
        "/usr/bin/brave-browser",
        "/opt/brave.com/brave/brave",
    )
    chrome_cands = (
        "/usr/bin/google-chrome",
        "/usr/bin/google-chrome-stable",
        "/opt/google/chrome/chrome",
        shutil.which("google-chrome"),
        shutil.which("google-chrome-stable"),
        shutil.which("chromium"),
        shutil.which("chromium-browser"),
        "/snap/bin/chromium",
        shutil.which("microsoft-edge"),
        shutil.which("vivaldi"),
    )
    pref = (prefer_browser or "").strip().lower()
    if pref == "brave":
        candidates = brave_cands + chrome_cands
    else:
        candidates = chrome_cands + brave_cands
    for cand in candidates:
        if cand and Path(cand).is_file() and os.access(cand, os.X_OK):
            return str(cand)
    return None


class CdpBrowserClient:
    """Zero-dependency loopback HTTP client for GEM Managed Chromium CDP (:9222)."""

    def __init__(self, *, cdp_url: str = "http://127.0.0.1:9222", timeout_s: float = 5.0) -> None:
        self.cdp_url = validate_loopback_url(cdp_url)
        self.timeout_s = float(timeout_s)

    def _get_json(self, path: str, *, method: str = "GET") -> Any:
        req = urllib.request.Request(f"{self.cdp_url}{path}", method=method)
        with urllib.request.urlopen(req, timeout=self.timeout_s) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            return json.loads(raw) if raw.strip() else {}

    def status(self) -> dict[str, Any]:
        try:
            ver = self._get_json("/json/version")
            if isinstance(ver, dict) and ver.get("Browser"):
                return {
                    "ok": True,
                    "available": True,
                    "connected": True,
                    "live": True,
                    "engine": "cdp",
                    "cdp_url": self.cdp_url,
                    "browser": ver.get("Browser"),
                    "websocket_url": ver.get("webSocketDebuggerUrl"),
                    "constitutional": CONSTITUTIONAL_INVARIANTS,
                }
        except Exception as exc:
            return {"ok": False, "available": False, "connected": False, "engine": "cdp", "error": str(exc)}
        return {"ok": False, "available": False, "connected": False, "engine": "cdp", "error": "Invalid CDP response"}

    def is_live(self) -> bool:
        return bool(self.status().get("ok"))

    def tabs(self) -> dict[str, Any]:
        try:
            items = self._get_json("/json/list")
            pages = [
                {
                    "id": i,
                    "cdp_id": t.get("id"),
                    "title": t.get("title") or "",
                    "url": t.get("url") or "",
                    "active": i == 0,
                }
                for i, t in enumerate(items if isinstance(items, list) else [])
                if t.get("type") == "page"
            ]
            return {"ok": True, "engine": "cdp", "tabs": pages}
        except Exception as exc:
            return {"ok": False, "engine": "cdp", "error": str(exc)}

    def open_tab(self, url: str) -> dict[str, Any]:
        # Chromium's /json/new?<url> splits query strings on raw '&'; prefer Playwright CDP when '&' is present.
        if "&" in url:
            try:
                from playwright.sync_api import sync_playwright

                with sync_playwright() as p:
                    browser = p.chromium.connect_over_cdp(self.cdp_url, timeout=8000)
                    ctx = browser.contexts[0] if browser.contexts else browser.new_context()
                    page = ctx.new_page()
                    page.bring_to_front()
                    page.goto(url, wait_until="domcontentloaded", timeout=15000)
                    res = {"url": page.url, "title": page.title()}
                    browser.close()
                    return {"ok": True, "engine": "cdp", "tab": res}
            except Exception:
                pass
        q = urllib.parse.quote(url, safe=":/?=#%+-_.")
        for method in ("PUT", "GET"):
            try:
                res = self._get_json(f"/json/new?{q}", method=method)
                return {"ok": True, "engine": "cdp", "tab": res}
            except urllib.error.HTTPError as exc:
                if exc.code == 405 and method == "PUT":
                    continue
                return {"ok": False, "engine": "cdp", "error": f"HTTP {exc.code}: {exc}"}
            except Exception as exc:
                return {"ok": False, "engine": "cdp", "error": str(exc)}
        return {"ok": False, "engine": "cdp", "error": "Unable to open CDP tab"}


class ManagedChromiumLauncher:
    """Two-lane loopback CDP (:9222) launcher: Main Browser ride-along or Isolated Sandbox."""

    def __init__(
        self,
        *,
        port: int = 9222,
        profile_dir: Path | None = None,
        ephemeral: bool = False,
        descriptor_path: Path | None = None,
        mode: str = "main_browser",
        browser_binary: str | None = None,
        auto_import_bookmarks: bool = True,
    ) -> None:
        self.port = int(port)
        self.ephemeral = bool(ephemeral)
        norm_mode = "isolated" if self.ephemeral else str(mode or "main_browser").strip().lower()
        if norm_mode not in ("main_browser", "isolated"):
            raise ValueError(f"Unsupported launcher mode {mode!r}; expected 'main_browser' or 'isolated'.")
        self.mode = norm_mode
        self.browser_binary = str(browser_binary).strip() if browser_binary else None
        self.auto_import_bookmarks = bool(auto_import_bookmarks)
        self.profile_dir = (
            Path(tempfile.mkdtemp(prefix="gem-chromium-ephemeral-"))
            if self.ephemeral
            else (profile_dir or default_chromium_profile_dir())
        )
        self.descriptor_path = descriptor_path or default_live_chromium_path()

    @property
    def cdp_url(self) -> str:
        return f"http://127.0.0.1:{self.port}"

    def build_launch_command(
        self,
        initial_url: str = "https://www.nuclide-research.com/",
        *,
        detected: Mapping[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Assemble the exact loopback-only browser command without spawning a process."""
        from .browser_onboarding import detect_default_browser

        info = dict(detected) if detected is not None else detect_default_browser()
        binary = self.browser_binary
        browser_name = str(info.get("name") or "Chromium")

        if not binary:
            if self.mode == "main_browser":
                if info.get("supports_cdp") and info.get("binary"):
                    binary = str(info["binary"])
                else:
                    installed = info.get("installed_browsers") or []
                    for item in installed:
                        if isinstance(item, Mapping) and item.get("supports_cdp") and item.get("binary"):
                            binary = str(item["binary"])
                            browser_name = str(item.get("name") or browser_name)
                            break
            if not binary:
                binary = discover_chromium_binary(prefer_browser=str(info.get("id") or ""))

        if not binary:
            return {
                "ok": False,
                "mode": self.mode,
                "error": "No Chromium-family browser (Brave, Chrome, Chromium, Edge, Vivaldi) found on this host.",
                "constitutional": dict(CONSTITUTIONAL_INVARIANTS),
            }

        target_url = initial_url or "about:blank"
        if self.mode == "main_browser":
            cmd = [
                binary,
                "--remote-debugging-address=127.0.0.1",
                f"--remote-debugging-port={self.port}",
                target_url,
            ]
            return {
                "ok": True,
                "mode": self.mode,
                "binary": binary,
                "browser_name": browser_name,
                "cdp_url": self.cdp_url,
                "profile_dir": None,
                "cmd": cmd,
                "constitutional": dict(CONSTITUTIONAL_INVARIANTS),
            }

        cmd = [
            binary,
            "--remote-debugging-address=127.0.0.1",
            f"--remote-debugging-port={self.port}",
            f"--user-data-dir={self.profile_dir}",
            "--no-first-run",
            "--no-default-browser-check",
            "--disable-background-networking",
            target_url,
        ]
        return {
            "ok": True,
            "mode": self.mode,
            "binary": binary,
            "browser_name": browser_name,
            "cdp_url": self.cdp_url,
            "profile_dir": str(self.profile_dir),
            "cmd": cmd,
            "constitutional": dict(CONSTITUTIONAL_INVARIANTS),
        }

    def launch(self, initial_url: str = "https://www.nuclide-research.com/", *, wait_s: float = 8.0) -> dict[str, Any]:
        client = CdpBrowserClient(cdp_url=self.cdp_url, timeout_s=1.5)
        existing = client.status()
        if existing.get("ok"):
            if initial_url:
                client.open_tab(initial_url)
            existing["reused"] = True
            existing["mode"] = self.mode
            return existing

        plan = self.build_launch_command(initial_url=initial_url)
        if not plan.get("ok"):
            return plan

        bookmark_import: dict[str, Any] | None = None
        if self.mode == "isolated":
            self.profile_dir.mkdir(parents=True, exist_ok=True)
            if self.auto_import_bookmarks and not (self.profile_dir / "Default" / "Bookmarks").is_file():
                try:
                    from .browser_onboarding import import_non_secret_bookmarks

                    bookmark_import = import_non_secret_bookmarks(None, self.profile_dir)
                except Exception as exc:
                    bookmark_import = {"ok": False, "error": str(exc)}

        binary = str(plan["binary"])
        cmd = list(plan["cmd"])
        proc = subprocess.Popen(
            cmd,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
        deadline = time.time() + max(1.0, float(wait_s))
        while time.time() < deadline:
            st = client.status()
            if st.get("ok"):
                desc = {
                    "contract": CONTRACT_VERSION,
                    "engine": "cdp",
                    "mode": self.mode,
                    "cdp_url": self.cdp_url,
                    "port": self.port,
                    "pid": proc.pid,
                    "binary": binary,
                    "browser_name": plan.get("browser_name"),
                    "profile_dir": str(self.profile_dir) if self.mode == "isolated" else None,
                    "ephemeral": self.ephemeral,
                    "started_at": time.time(),
                }
                try:
                    self.descriptor_path.parent.mkdir(parents=True, exist_ok=True)
                    self.descriptor_path.write_text(json.dumps(desc, indent=2) + "\n", encoding="utf-8")
                except OSError:
                    pass
                st["pid"] = proc.pid
                st["mode"] = self.mode
                st["browser_name"] = plan.get("browser_name")
                st["profile_dir"] = str(self.profile_dir) if self.mode == "isolated" else None
                st["reused"] = False
                if bookmark_import is not None:
                    st["bookmark_import"] = bookmark_import
                return st
            if proc.poll() is not None:
                if self.mode == "main_browser" and proc.returncode == 0:
                    return {
                        "ok": False,
                        "mode": self.mode,
                        "browser_name": plan.get("browser_name"),
                        "already_running_without_cdp": True,
                        "suggest_pilot": True,
                        "error": (
                            f"{plan.get('browser_name')} is already open without loopback CDP :{self.port}. "
                            "Use Zoe Browser Pilot (:8781) with zero restart, or switch to Isolated CDP."
                        ),
                        "constitutional": dict(CONSTITUTIONAL_INVARIANTS),
                    }
                return {"ok": False, "mode": self.mode, "error": f"Browser exited early with code {proc.returncode}."}
            time.sleep(0.25)

        return {
            "ok": False,
            "mode": self.mode,
            "pid": proc.pid,
            "error": f"Launched {binary} (pid={proc.pid}), but CDP {self.cdp_url} did not respond within {wait_s:.1f}s.",
            "constitutional": dict(CONSTITUTIONAL_INVARIANTS),
        }
