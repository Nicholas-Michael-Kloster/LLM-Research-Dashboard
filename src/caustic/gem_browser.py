"""Native isolated WebKit2GTK GEM Browser wired directly into $GEM_SESSION.

Provides a Burp-style "Open Browser" multi-tab isolated browsing window that
never touches personal Chrome/Brave profiles, opens immediately to a built-in
Obsidian GEM Home page with live local-service status, handles URLs and search
queries plus target="_blank" popups cleanly, and streams captured pages, DOM
prompt-injection taint scans, claim audits, and Repeater handoffs directly into
GEM's SHA-384 ledger.
"""
from __future__ import annotations

import hashlib
import html as _html
import ipaddress
import json
import socket
import threading
import urllib.parse
from typing import Any, Callable

from .events import CausticSession

GEM_HOME_URI = "gem://home"
_INTERNAL_BASE = "http://gem.local/"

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

_RESEARCH_PORTALS: tuple[tuple[str, str, str], ...] = (
    ("Nuclide Research", "https://www.nuclide-research.com/", "Primary GEM & Operational Metacognition portal"),
    ("Hugging Face Hub", "https://huggingface.co/models", "Inspect open-weight checkpoints & model cards"),
    ("DuckDuckGo", "https://duckduckgo.com/", "Privacy-first web search"),
    ("arXiv cs.LG", "https://arxiv.org/list/cs.LG/recent", "Recent machine learning preprints"),
    ("GitHub", "https://github.com/Nicholas-Michael-Kloster", "Nuclide Research open repositories"),
    ("Ollama Library", "https://ollama.com/library", "Local GGUF & open-weight model catalog"),
)

_BROWSER_CSS = b"""
window.gem-browser-win {
  background-color: #0b0b0d;
  color: #e6ebf5;
}
.gem-browser-bar {
  background-color: #111319;
  border-bottom: 1px solid #242a38;
  padding: 5px 6px;
}
.gem-browser-bar button {
  background-image: none;
  background-color: #181c26;
  color: #dbe4f5;
  border: 1px solid #2c3446;
  border-radius: 5px;
  padding: 3px 9px;
  min-height: 24px;
  font-size: 12px;
}
.gem-browser-bar button:hover {
  background-color: #232a3a;
  border-color: #3b82f6;
}
.gem-browser-bar button.gem-btn-accent {
  background-color: #172542;
  border-color: #3b82f6;
  color: #dbeafe;
  font-weight: 600;
}
.gem-browser-bar button.gem-btn-pink {
  background-color: #2d1424;
  border-color: #f43f85;
  color: #ffe4ef;
  font-weight: 600;
}
.gem-browser-bar entry {
  background-color: #0b0d12;
  color: #f1f5f9;
  border: 1px solid #2e374c;
  border-radius: 5px;
  padding: 3px 9px;
  min-height: 24px;
  font-size: 12.5px;
}
.gem-browser-bar entry:focus {
  border-color: #3b82f6;
}
.gem-browser-bar checkbutton {
  color: #cbd5e1;
  font-size: 12px;
}
.gem-browser-status {
  background-color: #101218;
  border-top: 1px solid #222836;
  color: #94a3b8;
  padding: 4px 10px;
  font-size: 11.5px;
}
notebook.gem-browser-tabs > header {
  background-color: #0e1016;
  border-bottom: 1px solid #242a38;
}
notebook.gem-browser-tabs > header tab {
  background-color: #12151e;
  color: #94a3b8;
  border: 1px solid #202634;
  border-bottom: none;
  padding: 3px 8px;
  margin-right: 2px;
}
notebook.gem-browser-tabs > header tab:checked {
  background-color: #1a2030;
  color: #f8fafc;
  border-color: #3b82f6;
}
"""


def _is_loopback_or_private_host(host: str) -> bool:
    clean = host.strip().lower().strip("[]")
    if not clean:
        return False
    if clean in ("localhost", "localhost.localdomain"):
        return True
    try:
        ip = ipaddress.ip_address(clean)
        return ip.is_loopback or ip.is_private or ip.is_unspecified
    except ValueError:
        return False


def normalize_browser_input(raw: str) -> str:
    """Normalize a URL bar input into a navigable URI or DuckDuckGo search URL."""
    text = (raw or "").strip()
    if not text or text.lower() in (GEM_HOME_URI, "gem://home/", "home"):
        return GEM_HOME_URI
    low = text.lower()
    for scheme in ("http://", "https://", "file://", "about:", "gem://"):
        if low.startswith(scheme):
            return text
    if " " in text or "\t" in text:
        return f"https://duckduckgo.com/?q={urllib.parse.quote_plus(text)}"

    # Extract host[:port] before any path/query
    authority = text.split("/", 1)[0].split("?", 1)[0].split("#", 1)[0]
    host = authority
    has_port = False
    if authority.startswith("["):
        end = authority.find("]")
        if end != -1:
            host = authority[1:end]
            rest = authority[end + 1 :]
            has_port = rest.startswith(":") and rest[1:].isdigit()
    elif ":" in authority:
        maybe_host, maybe_port = authority.rsplit(":", 1)
        if maybe_port.isdigit():
            host = maybe_host
            has_port = True

    if _is_loopback_or_private_host(host):
        return f"http://{text}"
    if has_port and host:
        return f"http://{text}"
    if "." in host and not host.startswith(".") and not host.endswith("."):
        return f"https://{text}"
    return f"https://duckduckgo.com/?q={urllib.parse.quote_plus(text)}"


def _tcp_listening(host: str, port: int, timeout_s: float = 0.12) -> bool:
    try:
        with socket.create_connection((host, port), timeout=timeout_s):
            return True
    except OSError:
        return False


def probe_local_endpoints(gateway_port: int | None = None) -> list[dict[str, Any]]:
    """Probe loopback research endpoints quickly so the start page shows live state."""
    gw_port = int(gateway_port) if gateway_port else 8790
    specs = (
        ("GEM Gateway", "127.0.0.1", gw_port, "/health", "Local OpenAI/Ollama proxy & Live Intercept", True),
        ("Zoe Browser Pilot", "127.0.0.1", 8781, "/api/pilot/health", "Live Brave MV3 extension loopback relay", False),
        ("Ollama Local API", "127.0.0.1", 11434, "/api/tags", "Installed local open-weight models", False),
        ("Zoe X-Ray", "127.0.0.1", 8080, "/xray", "Local PyTorch logit & equation monitor", False),
        ("Zoe Frontier OS", "127.0.0.1", 8780, "/", "Creative Intelligence local workbench", False),
        ("Zoe Voice Talk", "127.0.0.1", 8767, "/", "Local voice bridge telemetry", False),
        ("GEM / Rome", "127.0.0.1", 8774, "/", "Local GEM/Rome loopback companion", False),
        ("Zoe Unified Desktop", "127.0.0.1", 8770, "/", "Zoe unified local web shell", False),
    )
    out: list[dict[str, Any]] = []
    for name, host, port, path, desc, auto_start in specs:
        online = _tcp_listening(host, port)
        url = f"http://{host}:{port}{path}"
        out.append({
            "name": name,
            "host": host,
            "port": port,
            "url": url,
            "href": "http://gem.local/start-gateway" if (auto_start and not online) else url,
            "desc": desc,
            "online": online,
            "auto_start": auto_start,
        })
    return out


def build_gem_home_html(
    session_name: str,
    local_services: list[dict[str, Any]],
    *,
    gateway_running: bool = False,
) -> str:
    """Build zero-CDN Obsidian dark HTML start page for GEM Browser."""
    esc_sess = _html.escape(session_name or "active-session")
    portal_cards = []
    for name, url, desc in _RESEARCH_PORTALS:
        portal_cards.append(
            f'<a class="card" href="{_html.escape(url)}">'
            f'<div class="card-top"><span class="card-title">{_html.escape(name)}</span>'
            f'<span class="pill pill-blue">WEB</span></div>'
            f'<div class="card-desc">{_html.escape(desc)}</div>'
            f'<div class="card-url">{_html.escape(url)}</div></a>'
        )

    service_cards = []
    for svc in local_services:
        online = bool(svc.get("online"))
        if online:
            badge = '<span class="pill pill-ok">ONLINE</span>'
        elif svc.get("auto_start"):
            badge = '<span class="pill pill-pink">CLICK TO START</span>'
        else:
            badge = '<span class="pill pill-off">OFFLINE</span>'
        cls = "card" if (online or svc.get("auto_start")) else "card card-dim"
        service_cards.append(
            f'<a class="{cls}" href="{_html.escape(str(svc.get("href", "")))}">'
            f'<div class="card-top"><span class="card-title">{_html.escape(str(svc.get("name", "")))}</span>{badge}</div>'
            f'<div class="card-desc">{_html.escape(str(svc.get("desc", "")))}</div>'
            f'<div class="card-url">{_html.escape(str(svc.get("url", "")))}</div></a>'
        )

    gw_text = "Gateway Online" if gateway_running else "Gateway On-Demand (auto-starts on Intercept or click)"
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>GEM Browser Home</title>
<style>
  * {{ box-sizing: border-box; }}
  body {{
    margin: 0; padding: 32px 28px 44px;
    background: #0b0b0d; color: #e6ebf5;
    font-family: system-ui, -apple-system, "Segoe UI", Ubuntu, sans-serif;
    line-height: 1.5;
  }}
  .wrap {{ max-width: 980px; margin: 0 auto; }}
  .hero {{ display: flex; align-items: center; gap: 14px; margin-bottom: 18px; }}
  .bars {{ display: flex; gap: 4px; align-items: center; }}
  .bar {{ width: 5px; height: 24px; border-radius: 2px; }}
  .b-blue {{ background: #3b82f6; }}
  .b-blk {{ background: #1e2433; border: 1px solid #334155; }}
  .b-pink {{ background: #f43f85; }}
  h1 {{ margin: 0; font-size: 22px; font-weight: 700; letter-spacing: -0.01em; }}
  .sub {{ color: #94a3b8; font-size: 13px; margin-top: 2px; }}
  .search-form {{
    display: flex; gap: 8px; margin: 18px 0 26px;
    background: #12151e; border: 1px solid #2a3245; border-radius: 9px; padding: 6px;
  }}
  .search-form input {{
    flex: 1; background: transparent; border: none; outline: none;
    color: #f8fafc; font-size: 14px; padding: 6px 10px;
  }}
  .search-form button {{
    background: #2563eb; color: #fff; border: none; border-radius: 6px;
    padding: 8px 18px; font-size: 13px; font-weight: 600; cursor: pointer;
  }}
  .search-form button:hover {{ background: #3b82f6; }}
  .sec-head {{
    font-size: 11.5px; text-transform: uppercase; letter-spacing: 0.08em;
    color: #94a3b8; margin: 22px 0 10px; font-weight: 600;
  }}
  .grid {{ display: grid; grid-template-columns: repeat(auto-fill, minmax(280px, 1fr)); gap: 10px; }}
  .card {{
    display: block; text-decoration: none; color: inherit;
    background: #12151e; border: 1px solid #242b3b; border-radius: 8px;
    padding: 12px 14px; transition: border-color 0.12s, background 0.12s;
  }}
  .card:hover {{ border-color: #3b82f6; background: #161b28; }}
  .card-dim {{ opacity: 0.58; }}
  .card-dim:hover {{ opacity: 0.92; }}
  .card-top {{ display: flex; justify-content: space-between; align-items: center; gap: 8px; }}
  .card-title {{ font-weight: 600; font-size: 13.5px; color: #f1f5f9; }}
  .card-desc {{ font-size: 12px; color: #94a3b8; margin-top: 4px; }}
  .card-url {{ font-size: 11px; color: #64748b; margin-top: 6px; font-family: ui-monospace, monospace; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }}
  .pill {{ font-size: 10px; font-weight: 700; padding: 2px 7px; border-radius: 999px; letter-spacing: 0.04em; }}
  .pill-ok {{ background: #0f2c1f; color: #4ade80; border: 1px solid #166534; }}
  .pill-blue {{ background: #14223d; color: #93c5fd; border: 1px solid #1d4ed8; }}
  .pill-pink {{ background: #311224; color: #f9a8d4; border: 1px solid #be185d; }}
  .pill-off {{ background: #1a1d26; color: #64748b; border: 1px solid #2a3040; }}
  .meta-bar {{
    margin-top: 26px; padding: 12px 14px; border-radius: 8px;
    background: #10131c; border: 1px solid #202636; font-size: 12px; color: #94a3b8;
    display: flex; flex-wrap: wrap; justify-content: space-between; gap: 10px;
  }}
  .mono {{ font-family: ui-monospace, monospace; color: #cbd5e1; }}
</style>
</head>
<body>
<div class="wrap">
  <div class="hero">
    <div class="bars"><span class="bar b-blue"></span><span class="bar b-blk"></span><span class="bar b-pink"></span></div>
    <div>
      <h1>GEM Isolated Browser</h1>
      <div class="sub">Ephemeral WebKit2GTK profile wired directly to $GEM_SESSION | Zero personal cookies | {gw_text}</div>
    </div>
  </div>

  <form class="search-form" action="http://gem.local/go" method="get">
    <input type="text" name="q" autofocus placeholder="Enter a URL (nuclide-research.com, localhost:11434) or search the web..." />
    <button type="submit">Open / Search</button>
  </form>

  <div class="sec-head">Research &amp; Frontier Portals</div>
  <div class="grid">{"".join(portal_cards)}</div>

  <div class="sec-head">Local Loopback Services (Live Status)</div>
  <div class="grid">{"".join(service_cards)}</div>

  <div class="meta-bar">
    <span>Active session: <span class="mono">{esc_sess}</span></span>
    <span>Toolbar: <b>Capture -&gt; Session</b> | <b>Taint Scan</b> (hidden DOM prompt-injection check) | <b>Audit Claims</b> | <b>Send -&gt; Repeater</b></span>
  </div>
</div>
</body>
</html>"""


def build_gem_error_html(uri: str, message: str) -> str:
    """Build a dark GEM error card with Retry and Home actions."""
    esc_uri = _html.escape(uri or "(unknown URL)")
    esc_msg = _html.escape(message or "Unable to reach target host.")
    retry_href = f"http://gem.local/retry?u={urllib.parse.quote(uri or '', safe='')}"
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>Unable to Load Page</title>
<style>
  body {{
    margin: 0; padding: 48px 24px; background: #0b0b0d; color: #e6ebf5;
    font-family: system-ui, -apple-system, "Segoe UI", Ubuntu, sans-serif;
  }}
  .card {{
    max-width: 640px; margin: 0 auto; background: #12151e;
    border: 1px solid #3f2233; border-radius: 10px; padding: 24px 26px;
  }}
  h1 {{ margin: 0 0 8px; font-size: 19px; color: #fda4af; }}
  .uri {{ font-family: ui-monospace, monospace; font-size: 12.5px; color: #93c5fd; word-break: break-all; margin-bottom: 12px; }}
  .msg {{ font-size: 13.5px; color: #cbd5e1; background: #0b0d12; border: 1px solid #242b3b; border-radius: 6px; padding: 10px 12px; }}
  .actions {{ display: flex; gap: 10px; margin-top: 18px; }}
  a {{
    text-decoration: none; font-size: 13px; font-weight: 600;
    padding: 8px 16px; border-radius: 6px;
  }}
  .btn-primary {{ background: #2563eb; color: #fff; }}
  .btn-sec {{ background: #1e2433; color: #e2e8f0; border: 1px solid #334155; }}
</style>
</head>
<body>
<div class="card">
  <h1>Connection Failed</h1>
  <div class="uri">{esc_uri}</div>
  <div class="msg">{esc_msg}</div>
  <div class="actions">
    <a class="btn-primary" href="{retry_href}">Retry</a>
    <a class="btn-sec" href="http://gem.local/home">GEM Browser Home</a>
  </div>
</div>
</body>
</html>"""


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


def _eval_js_async(webview: Any, script: str, callback: Callable[[str | None, Exception | None], None]) -> None:
    """Evaluate JavaScript using modern evaluate_javascript with clean fallback."""
    if hasattr(webview, "evaluate_javascript"):
        def _on_eval(_wv: Any, res: Any) -> None:
            try:
                val = webview.evaluate_javascript_finish(res)
                callback(val.to_string() if val is not None else None, None)
            except Exception as exc:
                callback(None, exc)

        try:
            webview.evaluate_javascript(script, -1, None, None, None, _on_eval)
            return
        except TypeError:
            pass

    def _on_legacy(_wv: Any, res: Any) -> None:
        try:
            js_res = webview.run_javascript_finish(res)
            val = js_res.get_js_value()
            callback(val.to_string() if val is not None else None, None)
        except Exception as exc:
            callback(None, exc)

    webview.run_javascript(script, None, _on_legacy)


def _display_uri(uri: str | None) -> str:
    raw = str(uri or "")
    if not raw or raw.startswith(_INTERNAL_BASE) or raw == "about:blank":
        return GEM_HOME_URI
    return raw


def open_gem_browser(
    session: CausticSession,
    *,
    initial_url: str = GEM_HOME_URI,
    parent: Any = None,
    on_event: Callable[[dict[str, Any]], None] | None = None,
    ensure_gateway: Callable[[], Any] | None = None,
    on_send_to_repeater: Callable[[dict[str, Any]], None] | None = None,
) -> Any:
    """Create and display an isolated multi-tab WebKit2GTK GEM Browser window."""
    import gi

    gi.require_version("Gdk", "3.0")
    gi.require_version("Gtk", "3.0")
    from gi.repository import Gdk, GLib, Gtk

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

    # Apply dark Obsidian styling cleanly across the browser window
    screen = Gdk.Screen.get_default()
    if screen is not None:
        css_prov = Gtk.CssProvider()
        css_prov.load_from_data(_BROWSER_CSS)
        Gtk.StyleContext.add_provider_for_screen(
            screen,
            css_prov,
            Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION + 2,
        )

    # Independent top-level window (never transient_for parent, so GNOME Wayland
    # allows full Alt-Tab, tiling, maximize, and minimize alongside GEM)
    _ = parent
    win = Gtk.Window(title="GEM Browser (Isolated -> $GEM_SESSION)")
    win.set_default_size(1180, 760)
    win.set_position(Gtk.WindowPosition.CENTER)
    win.get_style_context().add_class("gem-browser-win")

    dark_bg = Gdk.RGBA()
    dark_bg.parse("#0b0b0d")

    vbox = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
    win.add(vbox)

    # Isolated ephemeral context shared across tabs: never reads personal Chrome/Brave cookies
    ctx = wk_mod.WebContext.new_ephemeral()

    # Top navigation + GEM instrumentation toolbar
    bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
    bar.get_style_context().add_class("gem-browser-bar")

    b_back = Gtk.Button(label="\u2190")
    b_back.set_tooltip_text("Back (Alt+Left)")
    b_fwd = Gtk.Button(label="\u2192")
    b_fwd.set_tooltip_text("Forward (Alt+Right)")
    b_rel = Gtk.Button(label="\u21bb")
    b_rel.set_tooltip_text("Reload / Stop (Ctrl+R)")
    b_home = Gtk.Button(label="\u2302")
    b_home.set_tooltip_text("GEM Browser Home (live local services + portals)")

    url_entry = Gtk.Entry()
    url_entry.set_placeholder_text("Enter URL (nuclide-research.com, localhost:11434) or search DuckDuckGo...")

    b_go = Gtk.Button(label="Go")
    b_go.set_tooltip_text("Navigate to URL or search query")

    b_new_tab = Gtk.Button(label="+")
    b_new_tab.set_tooltip_text("Open new tab (Ctrl+T)")

    status_lbl = Gtk.Label(label="Isolated ephemeral browser ready (zero personal cookies).", xalign=0)
    status_lbl.set_ellipsize(3)  # Pango.EllipsizeMode.END
    status_lbl.get_style_context().add_class("gem-browser-status")

    notebook = Gtk.Notebook()
    notebook.set_scrollable(True)
    notebook.set_show_border(False)
    notebook.get_style_context().add_class("gem-browser-tabs")

    tabs: list[dict[str, Any]] = []
    session_name = session.session_dir.name if hasattr(session, "session_dir") else "active-session"

    def _active_tab() -> dict[str, Any] | None:
        idx = notebook.get_current_page()
        if 0 <= idx < len(tabs):
            return tabs[idx]
        return tabs[0] if tabs else None

    def _active_webview() -> Any | None:
        tab = _active_tab()
        return tab["webview"] if tab else None

    def _sync_chrome() -> None:
        tab = _active_tab()
        if not tab:
            return
        wv = tab["webview"]
        win.webview = wv  # type: ignore[attr-defined]
        b_back.set_sensitive(bool(wv.can_go_back()))
        b_fwd.set_sensitive(bool(wv.can_go_forward()))
        loading = bool(wv.is_loading())
        b_rel.set_label("\u2715" if loading else "\u21bb")
        prog = float(wv.get_estimated_load_progress() or 0.0)
        url_entry.set_progress_fraction(prog if loading and 0.0 < prog < 1.0 else 0.0)
        disp = tab.get("display_url") or _display_uri(wv.get_uri())
        if not url_entry.has_focus() and url_entry.get_text() != disp:
            url_entry.set_text(disp)
        t_title = tab.get("title") or "GEM Browser"
        win.set_title(f"{t_title} | GEM Browser (Isolated)")

    def _load_home(wv: Any, tab: dict[str, Any]) -> None:
        tab["display_url"] = GEM_HOME_URI
        tab["title"] = "GEM Home"
        tab["lbl"].set_text("GEM Home")
        status_lbl.set_text("Probing local loopback stack...")

        def _probe_and_render() -> None:
            gw_port: int | None = None
            gw_running = False
            try:
                services = probe_local_endpoints(gw_port)
                gw_running = any(s["name"] == "GEM Gateway" and s["online"] for s in services)
            except Exception:
                services = []
            page_html = build_gem_home_html(session_name, services, gateway_running=gw_running)

            def _apply() -> bool:
                try:
                    wv.load_html(page_html, _INTERNAL_BASE)
                    online_cnt = sum(1 for s in services if s.get("online"))
                    status_lbl.set_text(
                        f"GEM Browser Home ready | {online_cnt}/{len(services)} local services online | Isolated ephemeral profile"
                    )
                    _sync_chrome()
                except Exception:
                    pass
                return False

            GLib.idle_add(_apply)

        threading.Thread(target=_probe_and_render, daemon=True).start()

    def _start_gateway_and_open(wv: Any, tab: dict[str, Any]) -> None:
        port = 8790
        if ensure_gateway is not None:
            try:
                gw = ensure_gateway()
                if gw is not None and getattr(gw, "port", None):
                    port = int(gw.port)
            except Exception as exc:
                status_lbl.set_text(f"Gateway start failed: {exc}")
                return
        target = f"http://127.0.0.1:{port}/health"
        tab["display_url"] = target
        url_entry.set_text(target)
        wv.load_uri(target)

    def _navigate_tab(tab: dict[str, Any] | None, raw_input: str) -> None:
        if tab is None:
            return
        wv = tab["webview"]
        target = normalize_browser_input(raw_input)
        if target == GEM_HOME_URI:
            _load_home(wv, tab)
            return
        if target == "gem://start-gateway":
            _start_gateway_and_open(wv, tab)
            return
        tab["display_url"] = target
        url_entry.set_text(target)
        status_lbl.set_text(f"Loading {target}...")
        wv.load_uri(target)

    def _emit(ev: dict[str, Any]) -> dict[str, Any]:
        stored = session.append(ev)
        if on_event is not None:
            try:
                on_event(stored)
            except Exception:
                pass
        return stored

    def _run_dom_action(mode: str) -> None:
        wv = _active_webview()
        if wv is None:
            return

        def _on_eval(raw: str | None, err: Exception | None) -> None:
            if err is None and raw:
                try:
                    doc = json.loads(raw)
                except Exception:
                    doc = None
            else:
                doc = None
            if not isinstance(doc, dict):
                doc = {
                    "title": wv.get_title() or "",
                    "url": _display_uri(wv.get_uri()),
                    "selection": "",
                    "visible_text": "",
                    "hidden_text": "",
                }
            url = _display_uri(str(doc.get("url") or wv.get_uri() or ""))
            title = str(doc.get("title") or wv.get_title() or "")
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
                    "prompt": excerpt,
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
            elif mode == "repeater":
                excerpt = (sel or vis)[:1800].strip()
                if not excerpt:
                    status_lbl.set_text("Select text or load a page with visible text before sending to Repeater.")
                    return
                stored = _emit({
                    "phase": "BROWSER_CAPTURE",
                    "stream": "both",
                    "model": "gem-browser",
                    "item_id": (title[:28] or "browser-seed"),
                    "url": url,
                    "title": title,
                    "prompt": excerpt,
                    "excerpt": excerpt[:600],
                    "taint_risk": taint["risk"],
                    "action": "SEND_TO_REPEATER",
                    "halbwachs_state": taint["halbwachs_state"],
                    "message": f"Sent {len(excerpt)} chars from {url} to GEM Repeater",
                })
                if on_send_to_repeater is not None:
                    try:
                        on_send_to_repeater(stored)
                    except Exception:
                        pass
                status_lbl.set_text(f"Sent {len(excerpt)} chars from {url} -> GEM Repeater")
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
            _eval_js_async(wv, _JS_EXTRACT_DOM, _on_eval)
        except Exception as exc:
            status_lbl.set_text(f"DOM extract unavailable: {exc}")

    auto_nav = Gtk.CheckButton(label="Auto-Log")
    auto_nav.set_active(False)
    auto_nav.set_tooltip_text("Automatically capture page metadata on every navigation finish")

    def _close_tab(tab: dict[str, Any]) -> None:
        if len(tabs) <= 1:
            win.close()
            return
        try:
            idx = tabs.index(tab)
        except ValueError:
            return
        tabs.pop(idx)
        notebook.remove_page(idx)
        _sync_chrome()

    def _configure_webview(wv: Any) -> None:
        wv.set_background_color(dark_bg)
        settings = wv.get_settings()
        settings.set_enable_javascript(True)
        settings.set_enable_webgl(True)
        if hasattr(settings, "set_enable_developer_extras"):
            settings.set_enable_developer_extras(True)
        if hasattr(settings, "set_enable_smooth_scrolling"):
            settings.set_enable_smooth_scrolling(True)
        if hasattr(settings, "set_user_agent_with_application_details"):
            settings.set_user_agent_with_application_details("GEMBrowser", "2.5")

    def _create_tab(
        target_url: str | None = GEM_HOME_URI,
        *,
        related_view: Any | None = None,
        switch_to: bool = True,
    ) -> dict[str, Any]:
        if related_view is not None and hasattr(wk_mod.WebView, "new_with_related_view"):
            wv = wk_mod.WebView.new_with_related_view(related_view)
        else:
            wv = wk_mod.WebView.new_with_context(ctx)
        _configure_webview(wv)

        tab_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        tab_lbl = Gtk.Label(label="New Tab")
        tab_lbl.set_max_width_chars(22)
        tab_lbl.set_ellipsize(3)
        tab_close = Gtk.Button(label="\u00d7")
        tab_close.set_relief(Gtk.ReliefStyle.NONE)
        tab_close.set_can_focus(False)
        tab_box.pack_start(tab_lbl, True, True, 0)
        tab_box.pack_start(tab_close, False, False, 0)
        tab_box.show_all()

        tab: dict[str, Any] = {
            "webview": wv,
            "lbl": tab_lbl,
            "title": "New Tab",
            "display_url": target_url or GEM_HOME_URI,
        }
        tab_close.connect("clicked", lambda *_: _close_tab(tab))

        def _on_decide_policy(_wv: Any, decision: Any, decision_type: Any) -> bool:
            nav_types = (
                wk_mod.PolicyDecisionType.NAVIGATION_ACTION,
                wk_mod.PolicyDecisionType.NEW_WINDOW_ACTION,
            )
            if decision_type not in nav_types:
                return False
            try:
                req = decision.get_navigation_action().get_request()
                uri = str(req.get_uri() or "")
            except Exception:
                return False
            if uri.startswith(_INTERNAL_BASE):
                parsed = urllib.parse.urlparse(uri)
                if parsed.path == "/go":
                    qs = urllib.parse.parse_qs(parsed.query)
                    q = (qs.get("q") or [""])[0]
                    decision.ignore()
                    GLib.idle_add(_navigate_tab, tab, q)
                    return True
                if parsed.path == "/home":
                    decision.ignore()
                    GLib.idle_add(_load_home, wv, tab)
                    return True
                if parsed.path == "/start-gateway":
                    decision.ignore()
                    GLib.idle_add(_start_gateway_and_open, wv, tab)
                    return True
                if parsed.path == "/retry":
                    qs = urllib.parse.parse_qs(parsed.query)
                    u = (qs.get("u") or [GEM_HOME_URI])[0]
                    decision.ignore()
                    GLib.idle_add(_navigate_tab, tab, u)
                    return True
            return False

        def _on_create(_wv: Any, nav_action: Any) -> Any:
            try:
                uri = str(nav_action.get_request().get_uri() or "")
            except Exception:
                uri = ""
            new_tab = _create_tab(None, related_view=wv, switch_to=True)
            if uri:
                new_tab["display_url"] = uri
                new_tab["webview"].load_uri(uri)
            return new_tab["webview"]

        def _on_load_changed(_wv: Any, load_event: Any) -> None:
            raw_uri = str(wv.get_uri() or "")
            if raw_uri and not raw_uri.startswith(_INTERNAL_BASE) and raw_uri != "about:blank":
                tab["display_url"] = raw_uri
            if load_event == wk_mod.LoadEvent.STARTED:
                status_lbl.set_text(f"Loading {tab['display_url']}...")
            elif load_event == wk_mod.LoadEvent.FINISHED:
                title = (wv.get_title() or "").strip()
                if title:
                    tab["title"] = title
                    tab["lbl"].set_text(title[:26])
                if not raw_uri.startswith(_INTERNAL_BASE) and raw_uri != "about:blank":
                    status_lbl.set_text(f"Loaded {raw_uri}")
                    if auto_nav.get_active() and _active_tab() is tab:
                        _run_dom_action("capture")
            if _active_tab() is tab:
                _sync_chrome()

        def _on_load_failed(_wv: Any, _load_event: Any, failing_uri: str, err: Any) -> bool:
            # Ignore harmless cancelled/policy-interrupted sub-navigations
            code = getattr(err, "code", None)
            msg = str(getattr(err, "message", "") or err or "Unable to load page.")
            if code in (302, 102) or "cancelled" in msg.lower() or "interrupted by policy" in msg.lower():
                return True
            if failing_uri.startswith(_INTERNAL_BASE):
                return True
            tab["title"] = "Connection Failed"
            tab["lbl"].set_text("Connection Failed")
            tab["display_url"] = failing_uri
            status_lbl.set_text(f"Failed to load {failing_uri}: {msg}")
            wv.load_html(build_gem_error_html(failing_uri, msg), _INTERNAL_BASE)
            if _active_tab() is tab:
                _sync_chrome()
            return True

        def _on_title(_wv: Any, _pspec: Any) -> None:
            t = (wv.get_title() or "").strip()
            if t:
                tab["title"] = t
                tab["lbl"].set_text(t[:26])
                if _active_tab() is tab:
                    _sync_chrome()

        def _on_progress(_wv: Any, _pspec: Any) -> None:
            if _active_tab() is tab:
                _sync_chrome()

        def _on_web_proc_term(_wv: Any, reason: Any) -> None:
            status_lbl.set_text(f"Renderer process restarted ({reason}). Click Reload to recover.")

        wv.connect("decide-policy", _on_decide_policy)
        wv.connect("create", _on_create)
        wv.connect("load-changed", _on_load_changed)
        wv.connect("load-failed", _on_load_failed)
        wv.connect("notify::title", _on_title)
        wv.connect("notify::estimated-load-progress", _on_progress)
        wv.connect("web-process-terminated", _on_web_proc_term)

        wv.show()
        tabs.append(tab)
        page_idx = notebook.append_page(wv, tab_box)
        notebook.set_tab_reorderable(wv, True)
        if switch_to:
            notebook.set_current_page(page_idx)
            win.webview = wv  # type: ignore[attr-defined]
        if target_url is not None:
            _navigate_tab(tab, target_url)
        _sync_chrome()
        return tab

    # Wire navigation bar callbacks
    b_back.connect("clicked", lambda *_: (_active_webview().go_back() if _active_webview() else None))
    b_fwd.connect("clicked", lambda *_: (_active_webview().go_forward() if _active_webview() else None))

    def _on_reload_or_stop(*_: Any) -> None:
        wv = _active_webview()
        if wv is None:
            return
        if wv.is_loading():
            wv.stop_loading()
        else:
            if _display_uri(wv.get_uri()) == GEM_HOME_URI:
                _load_home(wv, _active_tab())  # type: ignore[arg-type]
            else:
                wv.reload()

    b_rel.connect("clicked", _on_reload_or_stop)
    b_home.connect("clicked", lambda *_: _navigate_tab(_active_tab(), GEM_HOME_URI))
    url_entry.connect("activate", lambda *_: _navigate_tab(_active_tab(), url_entry.get_text()))
    b_go.connect("clicked", lambda *_: _navigate_tab(_active_tab(), url_entry.get_text()))
    b_new_tab.connect("clicked", lambda *_: _create_tab(GEM_HOME_URI, switch_to=True))

    # Quick jump presets popover (live local + web portals)
    b_jumps = Gtk.MenuButton(label="Jumps")
    b_jumps.set_tooltip_text("Quick local research endpoints and web portals")
    jump_pop = Gtk.Popover()
    jump_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
    jump_box.set_border_width(6)
    for lbl, target_url in (
        ("GEM Browser Home", GEM_HOME_URI),
        ("GEM Gateway Health (:8790, auto-start)", "gem://start-gateway"),
        ("Ollama Local Tags (:11434)", "http://127.0.0.1:11434/api/tags"),
        ("Zoe X-Ray (:8080/xray)", "http://127.0.0.1:8080/xray"),
        ("Zoe Frontier OS (:8780)", "http://127.0.0.1:8780/"),
        ("Nuclide Research Portal", "https://www.nuclide-research.com/"),
        ("Hugging Face Models", "https://huggingface.co/models"),
        ("DuckDuckGo Search", "https://duckduckgo.com/"),
    ):
        jb = Gtk.Button(label=lbl)
        if jb.get_child() is not None and hasattr(jb.get_child(), "set_xalign"):
            jb.get_child().set_xalign(0.0)
        jb.connect("clicked", lambda _b, u=target_url: (jump_pop.popdown(), _navigate_tab(_active_tab(), u)))
        jump_box.pack_start(jb, False, False, 0)
    jump_box.show_all()
    jump_pop.add(jump_box)
    b_jumps.set_popover(jump_pop)

    b_cap = Gtk.Button(label="Capture -> Session")
    b_cap.get_style_context().add_class("gem-btn-accent")
    b_cap.set_tooltip_text("Capture current page URL, text, and taint status into $GEM_SESSION")
    b_cap.connect("clicked", lambda *_: _run_dom_action("capture"))

    b_taint = Gtk.Button(label="Taint Scan")
    b_taint.get_style_context().add_class("gem-btn-pink")
    b_taint.set_tooltip_text("Scan visible + hidden DOM nodes for indirect prompt injection")
    b_taint.connect("clicked", lambda *_: _run_dom_action("taint"))

    b_claims = Gtk.Button(label="Audit Claims")
    b_claims.set_tooltip_text("Audit selected or visible page claims into $GEM_SESSION")
    b_claims.connect("clicked", lambda *_: _run_dom_action("claims"))

    b_rep = Gtk.Button(label="Send -> Repeater")
    b_rep.set_tooltip_text("Send selected page text or excerpt directly into GEM Burp Repeater")
    b_rep.connect("clicked", lambda *_: _run_dom_action("repeater"))

    for w, exp in (
        (b_back, False),
        (b_fwd, False),
        (b_rel, False),
        (b_home, False),
        (url_entry, True),
        (b_go, False),
        (b_new_tab, False),
        (b_jumps, False),
        (b_cap, False),
        (b_taint, False),
        (b_claims, False),
        (b_rep, False),
        (auto_nav, False),
    ):
        bar.pack_start(w, exp, exp, 0)

    def _on_switch_page(_nb: Any, _page: Any, _page_num: int) -> None:
        GLib.idle_add(_sync_chrome)

    notebook.connect("switch-page", _on_switch_page)

    def _on_key_press(_win: Any, event: Any) -> bool:
        ctrl = bool(event.state & Gdk.ModifierType.CONTROL_MASK)
        alt = bool(event.state & Gdk.ModifierType.MOD1_MASK)
        kv = event.keyval
        if ctrl and kv in (Gdk.KEY_l, Gdk.KEY_L):
            url_entry.grab_focus()
            url_entry.select_region(0, -1)
            return True
        if ctrl and kv in (Gdk.KEY_t, Gdk.KEY_T):
            _create_tab(GEM_HOME_URI, switch_to=True)
            return True
        if ctrl and kv in (Gdk.KEY_w, Gdk.KEY_W):
            tab = _active_tab()
            if tab is not None:
                _close_tab(tab)
            return True
        if (ctrl and kv in (Gdk.KEY_r, Gdk.KEY_R)) or kv == Gdk.KEY_F5:
            _on_reload_or_stop()
            return True
        if alt and kv == Gdk.KEY_Left:
            wv = _active_webview()
            if wv:
                wv.go_back()
            return True
        if alt and kv == Gdk.KEY_Right:
            wv = _active_webview()
            if wv:
                wv.go_forward()
            return True
        return False

    win.connect("key-press-event", _on_key_press)

    vbox.pack_start(bar, False, False, 0)
    vbox.pack_start(notebook, True, True, 0)
    vbox.pack_start(status_lbl, False, False, 0)

    win.url_entry = url_entry  # type: ignore[attr-defined]
    win.notebook = notebook  # type: ignore[attr-defined]
    win.open_tab = lambda u=GEM_HOME_URI: _create_tab(u, switch_to=True)  # type: ignore[attr-defined]

    _create_tab(initial_url or GEM_HOME_URI, switch_to=True)
    win.show_all()
    win.present()
    return win
