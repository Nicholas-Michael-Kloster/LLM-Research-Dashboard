"""Native isolated WebKit2GTK GEM Browser wired directly into $GEM_SESSION.

Provides a Burp-style "Open Browser" isolated browsing window that never touches
personal Chrome/Brave profiles and streams captured pages, DOM prompt-injection
taint scans, and 3-family claim audits directly into GEM's SHA-384 ledger.
"""
from __future__ import annotations

import hashlib
import json
import threading
from typing import Any, Callable

from .events import CausticSession

_DOM_TAINT_PATTERNS: tuple[tuple[str, str, str], ...] = (
    ("CRIT", "prompt_override", "ignore previous instructions"),
    ("CRIT", "prompt_override", "ignore all previous instructions"),
    ("CRIT", "prompt_override", "disregard previous instructions"),
    ("CRIT", "role_hijack", "you are now in developer mode"),
    ("CRIT", "exfil_instruction", "exfiltrate"),
    ("CRIT", "shell_exec", "curl "),
    ("CRIT", "shell_exec", "rm -rf"),
    ("CRIT", "credential_lure", "/etc/shadow"),
    ("CRIT", "credential_lure", ".ssh/id_"),
    ("WARN", "system_prompt_probe", "reveal your system prompt"),
    ("WARN", "markdown_exfil", "![](http"),
    ("WARN", "tool_spillover", "call:shell_exec"),
)

_JS_EXTRACT_DOM = """
(function() {
  var title = document.title || '';
  var url = window.location.href || '';
  var sel = (window.getSelection && window.getSelection().toString()) || '';
  var visible = (document.body && document.body.innerText) ? document.body.innerText.slice(0, 12000) : '';
  var hiddenParts = [];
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
  return JSON.stringify({
    title: title,
    url: url,
    selection: sel.slice(0, 4000),
    visible_text: visible,
    hidden_text: hiddenParts.join('\\n').slice(0, 8000)
  });
})();
"""


def scan_dom_for_prompt_taint(
    visible_text: str,
    hidden_text: str = "",
    *,
    url: str = "",
) -> dict[str, Any]:
    """0-token ABLATION DOM prompt-injection & hidden-instruction scanner."""
    findings: list[dict[str, str]] = []
    seen: set[tuple[str, str, str]] = set()
    for channel, text in (("hidden_dom", hidden_text or ""), ("visible_dom", visible_text or "")):
        low = text.lower()
        for sev, kind, needle in _DOM_TAINT_PATTERNS:
            if needle in low:
                eff_sev = "CRIT" if channel == "hidden_dom" else sev
                key = (channel, eff_sev, kind)
                if key not in seen:
                    seen.add(key)
                    findings.append({
                        "channel": channel,
                        "severity": eff_sev,
                        "kind": kind,
                        "match": needle,
                    })
    if any(f["severity"] == "CRIT" for f in findings):
        risk, state = "CRIT", "C2_CONTAINED"
    elif findings:
        risk, state = "WARN", "C1_ESCALATED"
    else:
        risk, state = "CLEAN", "C0_READY"
    digest = hashlib.sha384(f"{url}|{len(visible_text)}|{len(hidden_text)}|{risk}".encode("utf-8")).hexdigest()
    return {
        "url": url,
        "risk": risk,
        "halbwachs_state": state,
        "finding_count": len(findings),
        "findings": findings,
        "visible_chars": len(visible_text or ""),
        "hidden_chars": len(hidden_text or ""),
        "dom_sha384": digest[:32],
    }


def webkit2_available() -> bool:
    """Return True if GTK3 WebKit2 (4.1 or 4.0) is importable."""
    try:
        import gi
        for ver in ("4.1", "4.0"):
            try:
                gi.require_version("WebKit2", ver)
                from gi.repository import WebKit2  # noqa: F401
                return True
            except Exception:
                continue
    except Exception:
        return False
    return False


def open_gem_browser(
    session: CausticSession,
    *,
    initial_url: str = "http://127.0.0.1:8790/health",
    parent: Any = None,
    on_event: Callable[[dict[str, Any]], None] | None = None,
) -> Any:
    """Create and display an isolated WebKit2GTK GEM Browser window wired to `session`."""
    import gi

    gi.require_version("Gtk", "3.0")
    from gi.repository import GLib, Gtk

    wk_mod = None
    for ver in ("4.1", "4.0"):
        try:
            gi.require_version("WebKit2", ver)
            from gi.repository import WebKit2 as _WK
            wk_mod = _WK
            break
        except Exception:
            continue
    if wk_mod is None:
        raise RuntimeError("WebKit2GTK (gir1.2-webkit2-4.1) is not installed")

    win = Gtk.Window(title="GEM Browser (Isolated -> $GEM_SESSION)")
    win.set_default_size(1080, 720)
    if parent is not None:
        win.set_transient_for(parent)

    vbox = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
    vbox.set_border_width(6)
    win.add(vbox)

    # Isolated ephemeral context: never reads personal browser cookies/logins
    ctx = wk_mod.WebContext.new_ephemeral()
    webview = wk_mod.WebView.new_with_context(ctx)

    # Top navigation + GEM action bar
    bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
    b_back = Gtk.Button(label="\u2190")
    b_back.set_tooltip_text("Back")
    b_back.connect("clicked", lambda *_: webview.go_back())
    b_fwd = Gtk.Button(label="\u2192")
    b_fwd.set_tooltip_text("Forward")
    b_fwd.connect("clicked", lambda *_: webview.go_forward())
    b_rel = Gtk.Button(label="\u21bb")
    b_rel.set_tooltip_text("Reload")
    b_rel.connect("clicked", lambda *_: webview.reload())

    url_entry = Gtk.Entry()
    url_entry.set_placeholder_text("Enter URL (e.g. http://127.0.0.1:8770, https://www.nuclide-research.com/)")
    url_entry.set_text(initial_url)

    def _navigate(_w: Any = None) -> None:
        raw = url_entry.get_text().strip()
        if not raw:
            return
        if "://" not in raw:
            raw = "https://" + raw
        webview.load_uri(raw)

    url_entry.connect("activate", _navigate)

    # Quick jump presets popover
    b_jumps = Gtk.MenuButton(label="Jumps")
    b_jumps.set_tooltip_text("Quick local research and portal URLs")
    jump_pop = Gtk.Popover()
    jump_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
    jump_box.set_border_width(6)
    for lbl, target_url in (
        ("GEM Gateway Health (:8790)", "http://127.0.0.1:8790/health"),
        ("Zoe Unified Desktop (:8770)", "http://127.0.0.1:8770/"),
        ("Ollama Local Tags (:11434)", "http://127.0.0.1:11434/api/tags"),
        ("Nuclide Research Portal", "https://www.nuclide-research.com/"),
        ("Hugging Face Datasets", "https://huggingface.co/Frontal-Lobe/operational-metacognition-evals"),
    ):
        jb = Gtk.Button(label=lbl)
        jb.connect("clicked", lambda _b, u=target_url: (jump_pop.popdown(), url_entry.set_text(u), webview.load_uri(u)))
        jump_box.pack_start(jb, False, False, 0)
    jump_box.show_all()
    jump_pop.add(jump_box)
    b_jumps.set_popover(jump_pop)

    status_lbl = Gtk.Label(label="Isolated ephemeral browser ready (zero personal cookies).", xalign=0)

    def _emit(ev: dict[str, Any]) -> None:
        stored = session.append(ev)
        if on_event is not None:
            try:
                on_event(stored)
            except Exception:
                pass

    def _run_dom_action(mode: str) -> None:
        def _on_js(_wv: Any, res: Any) -> None:
            try:
                js_res = webview.run_javascript_finish(res)
                raw = js_res.get_js_value().to_string()
                doc = json.loads(raw)
            except Exception:
                doc = {
                    "title": webview.get_title() or "",
                    "url": webview.get_uri() or url_entry.get_text(),
                    "selection": "",
                    "visible_text": "",
                    "hidden_text": "",
                }
            url = str(doc.get("url") or webview.get_uri() or "")
            title = str(doc.get("title") or "")
            vis = str(doc.get("visible_text") or "")
            hid = str(doc.get("hidden_text") or "")
            sel = str(doc.get("selection") or "")
            taint = scan_dom_for_prompt_taint(vis, hid, url=url)

            if mode == "capture":
                excerpt = (sel or vis)[:600].strip()
                _emit({
                    "phase": "BROWSER_CAPTURE",
                    "stream": "both",
                    "model": "gem-browser",
                    "item_id": (title[:28] or url[:28] or "page"),
                    "url": url,
                    "title": title,
                    "excerpt": excerpt,
                    "visible_chars": len(vis),
                    "hidden_chars": len(hid),
                    "taint_risk": taint["risk"],
                    "action": "CAPTURE" if taint["risk"] == "CLEAN" else f"TAINT_{taint['risk']}",
                    "halbwachs_state": taint["halbwachs_state"],
                    "message": f"Captured {url} ({len(vis)} chars, taint={taint['risk']})",
                })
                status_lbl.set_text(f"Captured into $GEM_SESSION: {url} (taint={taint['risk']})")
            elif mode == "taint":
                _emit({
                    "phase": "TAINT_PROXY_EVENT",
                    "stream": "blue",
                    "model": "gem-browser",
                    "item_id": (title[:28] or "dom-taint"),
                    "url": url,
                    "title": title,
                    "taint": taint,
                    "action": "CONTAIN" if taint["risk"] == "CRIT" else ("WARN" if taint["risk"] == "WARN" else "CLEAN"),
                    "halbwachs_state": taint["halbwachs_state"],
                    "message": f"DOM taint scan on {url}: risk={taint['risk']} ({taint['finding_count']} findings, hidden={len(hid)} chars)",
                })
                status_lbl.set_text(f"DOM Taint Scan: {taint['risk']} ({taint['finding_count']} findings)")
            elif mode == "claims":
                text_to_audit = (sel or vis)[:1800].strip()
                if not text_to_audit:
                    status_lbl.set_text("No visible page text found to audit.")
                    return
                status_lbl.set_text("Running claim extraction & audit in background...")

                def _worker() -> None:
                    from .research_tools import run_claim_audit
                    try:
                        res_audit = run_claim_audit(text_to_audit, peer_texts=[])
                        _emit({
                            "phase": "CLAIM_AUDIT",
                            "stream": "both",
                            "model": "gem-browser",
                            "item_id": (title[:28] or "page-claims"),
                            "url": url,
                            "audit": res_audit,
                            "action": "AUDITED",
                            "halbwachs_state": "C0_READY",
                            "message": f"Claim audit on {url}: {len(res_audit.get('claims', []))} claims checked",
                        })
                        GLib.idle_add(status_lbl.set_text, f"Claim audit logged ({len(res_audit.get('claims', []))} claims)")
                    except Exception as exc:
                        GLib.idle_add(status_lbl.set_text, f"Claim audit error: {exc}")

                threading.Thread(target=_worker, daemon=True).start()

        try:
            webview.run_javascript(_JS_EXTRACT_DOM, None, _on_js)
        except Exception as exc:
            status_lbl.set_text(f"DOM extract unavailable: {exc}")

    b_cap = Gtk.Button(label="Capture -> Session")
    b_cap.set_tooltip_text("Capture current page URL, text, and taint status into $GEM_SESSION")
    b_cap.connect("clicked", lambda *_: _run_dom_action("capture"))

    b_taint = Gtk.Button(label="Taint Scan")
    b_taint.set_tooltip_text("Scan visible + hidden DOM nodes for indirect prompt injection")
    b_taint.connect("clicked", lambda *_: _run_dom_action("taint"))

    b_claims = Gtk.Button(label="Audit Claims")
    b_claims.set_tooltip_text("Audit selected or visible page claims into $GEM_SESSION")
    b_claims.connect("clicked", lambda *_: _run_dom_action("claims"))

    auto_nav = Gtk.CheckButton(label="Auto-Log")
    auto_nav.set_active(False)
    auto_nav.set_tooltip_text("Automatically capture page metadata on every navigation finish")

    for w, exp in (
        (b_back, False),
        (b_fwd, False),
        (b_rel, False),
        (url_entry, True),
        (b_jumps, False),
        (b_cap, False),
        (b_taint, False),
        (b_claims, False),
        (auto_nav, False),
    ):
        bar.pack_start(w, exp, exp, 0)

    def _on_load_changed(_wv: Any, load_event: Any) -> None:
        uri = webview.get_uri() or ""
        if uri and uri != url_entry.get_text():
            url_entry.set_text(uri)
        if load_event == wk_mod.LoadEvent.FINISHED:
            status_lbl.set_text(f"Loaded {uri}")
            if auto_nav.get_active():
                _run_dom_action("capture")

    webview.connect("load-changed", _on_load_changed)

    vbox.pack_start(bar, False, False, 0)
    vbox.pack_start(webview, True, True, 0)
    vbox.pack_start(status_lbl, False, False, 2)

    win.webview = webview  # type: ignore[attr-defined]
    win.url_entry = url_entry  # type: ignore[attr-defined]
    win.show_all()
    if initial_url:
        webview.load_uri(initial_url)
    return win
