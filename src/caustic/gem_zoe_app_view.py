"""Native Embedded Zoe (Creative Intelligence) App Compartment for GEM.

Embeds the Unified Zoe Program (`http://127.0.0.1:8770`) natively inside GEM's
Spatial Shell (`bp_stack` page `"zoe"`) with:
  - Lazy O(0)-boot WebKit2GTK mounting (zero WebViews created at GEM startup)
  - Strict loopback-only firewall (127.0.0.1 / localhost / [::1])
  - Loopback microphone & camera permission handling for Talk / Video Call
  - 1-click Pop Out launching the standalone `/home/cowboy/bin/zoe-app` window
  - Clean pure-GTK3 status fallback when `:8770` or WebKit2GTK is unavailable

Constitutional Axiom:
  measurement != evidence != belief update != action
"""
from __future__ import annotations

import os
from pathlib import Path
import shutil
import subprocess
import threading
from typing import Any, Callable
from urllib.parse import urlparse
import urllib.request

from .ccpm_kernel import constitutional_metadata

ZOE_APP_CONTRACT: str = "gem-zoe-app-compartment/v1.0"
DEFAULT_ZOE_BASE_URL: str = "http://127.0.0.1:8770"
LOOPBACK_HOSTS: frozenset[str] = frozenset({"127.0.0.1", "localhost", "::1", "[::1]"})

ZOE_WORKSPACES: tuple[tuple[str, str], ...] = (
    ("talk", "Talk"),
    ("sisters", "9 Sisters"),
    ("voice", "Voice Studio"),
    ("brain", "3D Brain"),
    ("labs", "Creative Labs"),
)

ZOE_APP_CSS: str = """
.gem-zoe-toolbar {
    padding: 4px 8px;
    border-bottom: 1px solid alpha(@theme_fg_color, 0.10);
}
.gem-zoe-pill {
    border-radius: 6px;
    padding: 3px 9px;
    border: 1px solid alpha(@theme_fg_color, 0.12);
    background: alpha(@theme_fg_color, 0.04);
    background-image: none;
    box-shadow: none;
    font-size: 12px;
}
.gem-zoe-pill:hover {
    border-color: alpha(#ec4899, 0.55);
    background: alpha(#ec4899, 0.12);
}
.gem-zoe-card {
    border-radius: 10px;
    padding: 18px 22px;
    border: 1px solid alpha(@theme_fg_color, 0.12);
    background: alpha(@theme_fg_color, 0.03);
}
"""


def is_loopback_zoe_url(url: str) -> bool:
    try:
        parsed = urlparse(str(url or "").strip())
        return parsed.scheme.lower() in ("http", "https") and (parsed.hostname or "").lower() in LOOPBACK_HOSTS
    except ValueError:
        return False


def find_zoe_launcher() -> Path | None:
    cand = Path.home() / "bin" / "zoe-app"
    if cand.is_file() and os.access(cand, os.X_OK):
        return cand
    found = shutil.which("zoe-app")
    return Path(found) if found else None


def launch_standalone_zoe(workspace: str = "") -> tuple[bool, str]:
    """Launch the standalone Unified Zoe Desktop (`/home/cowboy/bin/zoe-app`) if installed."""
    if os.environ.get("PYTEST_CURRENT_TEST") or os.environ.get("GEM_NO_EXTERNAL_LAUNCH") == "1":
        return False, "Skipped external Zoe launch under test runner."
    launcher = find_zoe_launcher()
    if launcher is None:
        return False, "Standalone zoe-app launcher not found on this host."
    cmd = [str(launcher)]
    if workspace:
        cmd.append(str(workspace))
    try:
        subprocess.Popen(
            cmd,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
        return True, f"Launched standalone Zoe ({launcher.name})."
    except Exception as exc:
        return False, f"Failed to launch Zoe: {exc}"


def probe_zoe_health(base_url: str = DEFAULT_ZOE_BASE_URL, timeout: float = 0.6) -> dict[str, Any]:
    clean = str(base_url or DEFAULT_ZOE_BASE_URL).rstrip("/")
    if not is_loopback_zoe_url(clean):
        return {"ok": False, "url": clean, "error": "non-loopback URL blocked", "constitutional": constitutional_metadata()}
    try:
        req = urllib.request.Request(f"{clean}/", method="HEAD")
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            ok = 200 <= int(getattr(resp, "status", 200)) < 400
            return {"ok": ok, "status": int(getattr(resp, "status", 200)), "url": clean, "constitutional": constitutional_metadata()}
    except Exception as exc:
        return {"ok": False, "url": clean, "error": str(exc), "constitutional": constitutional_metadata()}


class GemZoeAppView:
    """Native GTK3 + lazy WebKit2GTK compartment for Zoe (Creative Intelligence)."""

    def __init__(
        self,
        *,
        base_url: str | None = None,
        on_status: Callable[[str], None] | None = None,
        on_open_external_url: Callable[[str], None] | None = None,
    ) -> None:
        import gi

        gi.require_version("Gtk", "3.0")
        from gi.repository import GLib, Gtk

        self._Gtk = Gtk
        self._GLib = GLib
        env_url = os.environ.get("ZOE_APP_URL", DEFAULT_ZOE_BASE_URL).strip()
        cand = str(base_url or env_url or DEFAULT_ZOE_BASE_URL).rstrip("/")
        self.base_url = cand if is_loopback_zoe_url(cand) else DEFAULT_ZOE_BASE_URL
        self._on_status = on_status
        self._on_open_external_url = on_open_external_url
        self._webview: Any = None
        self._webkit_loaded: bool = False
        self._active_workspace: str = "talk"

        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        root.set_hexpand(True)
        root.set_vexpand(True)
        self.widget = root

        # Compact toolbar
        tbar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        tbar.get_style_context().add_class("gem-zoe-toolbar")
        lbl = Gtk.Label(label="Zoe  \u00b7  Creative Intelligence", xalign=0.0)
        lbl.set_markup("<b>Zoe</b>  <span alpha='65%'>Creative Intelligence</span>")
        tbar.pack_start(lbl, False, False, 4)

        for ws_id, ws_label in ZOE_WORKSPACES:
            b = Gtk.Button(label=ws_label)
            b.set_relief(Gtk.ReliefStyle.NONE)
            b.get_style_context().add_class("gem-zoe-pill")
            b.connect("clicked", lambda _b, wid=ws_id: self.open_workspace(wid))
            tbar.pack_start(b, False, False, 0)

        self._status_lbl = Gtk.Label(label="Loopback :8770", xalign=1.0)
        self._status_lbl.set_opacity(0.72)
        tbar.pack_end(self._status_lbl, False, False, 6)

        pop_btn = Gtk.Button(label="Pop Out")
        pop_btn.set_relief(Gtk.ReliefStyle.NONE)
        pop_btn.get_style_context().add_class("gem-zoe-pill")
        pop_btn.connect("clicked", lambda *_: self._on_popout_clicked())
        tbar.pack_end(pop_btn, False, False, 0)

        reload_btn = Gtk.Button(label="Reload")
        reload_btn.set_relief(Gtk.ReliefStyle.NONE)
        reload_btn.get_style_context().add_class("gem-zoe-pill")
        reload_btn.connect("clicked", lambda *_: self.refresh(force_reload=True))
        tbar.pack_end(reload_btn, False, False, 0)

        root.pack_start(tbar, False, False, 0)

        self._stack = Gtk.Stack()
        self._stack.set_transition_type(Gtk.StackTransitionType.CROSSFADE)
        self._stack.set_transition_duration(120)
        self._stack.set_hexpand(True)
        self._stack.set_vexpand(True)

        # Fallback / Offline card
        fb_wrap = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        fb_wrap.set_valign(Gtk.Align.CENTER)
        fb_wrap.set_halign(Gtk.Align.CENTER)
        card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        card.get_style_context().add_class("gem-zoe-card")
        card.set_size_request(460, -1)
        self._fb_title = Gtk.Label(label="Zoe (Creative Intelligence)", xalign=0.0)
        self._fb_title.set_markup("<big><b>Zoe (Creative Intelligence)</b></big>")
        self._fb_desc = Gtk.Label(
            label=f"Connects over loopback ({self.base_url}) to the Unified Zoe Program: Talk, 9 Sisters, Voice Studio, Dorothy 3D Brain, ELIZA, and Creative Labs.",
            xalign=0.0,
        )
        self._fb_desc.set_line_wrap(True)
        self._fb_desc.set_max_width_chars(56)
        self._fb_desc.set_opacity(0.82)
        card.pack_start(self._fb_title, False, False, 0)
        card.pack_start(self._fb_desc, False, False, 0)

        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        b_connect = Gtk.Button(label="Connect to Zoe (:8770)")
        b_connect.get_style_context().add_class("gem-zoe-pill")
        b_connect.connect("clicked", lambda *_: self.refresh(force_reload=True))
        b_launch = Gtk.Button(label="Open Standalone Zoe")
        b_launch.get_style_context().add_class("gem-zoe-pill")
        b_launch.connect("clicked", lambda *_: self._on_popout_clicked())
        row.pack_start(b_connect, False, False, 0)
        row.pack_start(b_launch, False, False, 0)
        card.pack_start(row, False, False, 4)

        fb_wrap.pack_start(card, False, False, 0)
        self._stack.add_named(fb_wrap, "fallback")

        self._web_host = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self._web_host.set_hexpand(True)
        self._web_host.set_vexpand(True)
        self._stack.add_named(self._web_host, "live")

        root.pack_start(self._stack, True, True, 0)
        self._stack.set_visible_child_name("fallback")

    def _emit_status(self, msg: str) -> None:
        self._status_lbl.set_text(msg)
        if self._on_status is not None:
            try:
                self._on_status(msg)
            except Exception:
                pass

    def _on_popout_clicked(self) -> None:
        ok, msg = launch_standalone_zoe(self._active_workspace)
        self._emit_status(msg)
        if not ok and self._on_open_external_url is not None:
            self._on_open_external_url(self.base_url)

    def _ensure_webview(self) -> Any:
        if self._webview is not None:
            return self._webview
        if os.environ.get("PYTEST_CURRENT_TEST"):
            return None
        try:
            import gi

            gi.require_version("WebKit2", "4.1")
            from gi.repository import WebKit2

            wv = WebKit2.WebView()
            settings = wv.get_settings()
            for prop, val in (
                ("enable-javascript", True),
                ("enable-webgl", True),
                ("enable-media-stream", True),
                ("enable-webaudio", True),
                ("javascript-can-access-clipboard", True),
            ):
                try:
                    settings.set_property(prop, val)
                except Exception:
                    pass

            def _on_decide_policy(_view: Any, decision: Any, decision_type: Any) -> bool:
                if decision_type in (
                    WebKit2.PolicyDecisionType.NAVIGATION_ACTION,
                    WebKit2.PolicyDecisionType.NEW_WINDOW_ACTION,
                ):
                    try:
                        uri = str(decision.get_navigation_action().get_request().get_uri() or "")
                    except Exception:
                        uri = ""
                    if uri and uri.startswith(("http://", "https://")) and not is_loopback_zoe_url(uri):
                        decision.ignore()
                        if self._on_open_external_url is not None:
                            self._on_open_external_url(uri)
                        return True
                return False

            def _on_perm(_view: Any, req: Any) -> bool:
                uri = str(_view.get_uri() or "")
                if is_loopback_zoe_url(uri):
                    try:
                        req.allow()
                        return True
                    except Exception:
                        pass
                return False

            wv.connect("decide-policy", _on_decide_policy)
            wv.connect("permission-request", _on_perm)
            self._web_host.pack_start(wv, True, True, 0)
            wv.show()
            self._webview = wv
            return wv
        except Exception:
            return None

    def open_workspace(self, workspace: str = "talk") -> None:
        self._active_workspace = str(workspace or "talk").strip().lower()
        target = f"{self.base_url}/?workspace={self._active_workspace}" if self._active_workspace != "talk" else f"{self.base_url}/"
        wv = self._ensure_webview()
        if wv is not None:
            wv.load_uri(target)
            self._webkit_loaded = True
            self._stack.set_visible_child_name("live")
            self._emit_status(f"Zoe :8770 ({self._active_workspace})")
        else:
            self._emit_status(f"Zoe ready ({self._active_workspace})")

    def refresh(self, *, force_reload: bool = False) -> None:
        def _worker() -> None:
            st = probe_zoe_health(self.base_url)

            def _apply() -> bool:
                if st.get("ok"):
                    wv = self._ensure_webview()
                    if wv is not None:
                        if force_reload or not self._webkit_loaded:
                            wv.load_uri(f"{self.base_url}/")
                            self._webkit_loaded = True
                        self._stack.set_visible_child_name("live")
                        self._emit_status("Zoe Online (:8770)")
                    else:
                        self._stack.set_visible_child_name("fallback")
                        self._emit_status("Zoe Online (:8770) - Open Standalone")
                else:
                    self._stack.set_visible_child_name("fallback")
                    self._emit_status("Zoe Offline (:8770) - Click Open Standalone")
                return False

            self._GLib.idle_add(_apply)

        threading.Thread(target=_worker, name="gem-zoe-probe", daemon=True).start()
