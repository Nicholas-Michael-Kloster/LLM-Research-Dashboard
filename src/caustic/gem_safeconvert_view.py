"""Strictly Offline Native SafeConvert Compartment for GEM.

Embeds SafeConvert's two-layer architecture strictly from bundled local files
(`src/caustic/safeconvert_web/index.html`) with ZERO network requests:
  - Layer 1 (Cover Screen): Everyday Unit Converter (Length, Weight, Temperature, Volume).
  - Layer 2 (Discreet Safety Companion): Activated by typing any 3-digit 9/1
    variant (`911`, `991`, `919`, `199`, `119`, `191`, `999`, `111`) into the
    unit converter field.
  - Instant Return to Cover: Press `ESC` or click `Cover (ESC)` to immediately
    invoke `window.exitHelp()` and return to the neutral Unit Converter.
  - Network Isolation: WebKit2GTK loads strictly `file://` URIs inside
    `safeconvert_web/` and blocks every remote HTTP/HTTPS navigation or
    subresource fetch.
  - Pure-GTK3 Offline Fallback: Renders a real offline Unit Converter directly
    in GTK3 when running headless or without WebKit2GTK.

Honest Safety Boundary:
  SafeConvert is a local offline information, calming, and documentation tool.
  It is not medical advice, legal counsel, or emergency dispatch.

Constitutional Axiom:
  measurement != evidence != belief update != action
"""
from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Callable
from urllib.parse import urlparse

from .ccpm_kernel import constitutional_metadata

SAFECONVERT_CONTRACT: str = "gem-safeconvert-offline/v1.0"
SAFECONVERT_WEB_DIR: Path = Path(__file__).resolve().parent / "safeconvert_web"
SAFECONVERT_INDEX_HTML: Path = SAFECONVERT_WEB_DIR / "index.html"

SAFECONVERT_CSS: str = """
.gem-sc-toolbar {
    padding: 4px 8px;
    border-bottom: 1px solid alpha(@theme_fg_color, 0.10);
}
.gem-sc-pill {
    border-radius: 6px;
    padding: 3px 9px;
    border: 1px solid alpha(@theme_fg_color, 0.14);
    background: alpha(@theme_fg_color, 0.04);
    background-image: none;
    box-shadow: none;
    font-size: 12px;
}
.gem-sc-pill:hover {
    background: alpha(@theme_fg_color, 0.12);
}
.gem-sc-card {
    border-radius: 10px;
    padding: 18px 22px;
    border: 1px solid alpha(@theme_fg_color, 0.14);
    background: alpha(@theme_fg_color, 0.03);
}
"""


def safeconvert_bundle_status() -> dict[str, Any]:
    """Return offline bundle presence and strict zero-network metadata."""
    idx = SAFECONVERT_INDEX_HTML
    return {
        "contract": SAFECONVERT_CONTRACT,
        "bundle_dir": str(SAFECONVERT_WEB_DIR),
        "index_exists": idx.is_file(),
        "index_bytes": int(idx.stat().st_size) if idx.is_file() else 0,
        "offline_only": True,
        "network_loads_blocked": True,
        "constitutional": constitutional_metadata(),
    }


def is_allowed_safeconvert_uri(uri: str) -> bool:
    """Allow ONLY bundled local file:// URIs inside `safeconvert_web/` (zero network)."""
    raw = str(uri or "").strip()
    if not raw or raw == "about:blank":
        return True
    try:
        parsed = urlparse(raw)
    except ValueError:
        return False
    if parsed.scheme.lower() != "file":
        return False
    try:
        target = Path(parsed.path).resolve()
        root = SAFECONVERT_WEB_DIR.resolve()
        return target == root or root in target.parents
    except Exception:
        return False


def convert_unit_offline(value: float, category: str, from_unit: str, to_unit: str) -> float:
    """Pure offline unit conversion for the GTK3 cover fallback."""
    cat = str(category or "Length").strip().lower()
    f = str(from_unit or "").strip().lower()
    t = str(to_unit or "").strip().lower()
    v = float(value)
    if f == t:
        return v
    if cat == "temperature":
        c = v if f == "c" else ((v - 32.0) * 5.0 / 9.0 if f == "f" else v - 273.15)
        if t == "c":
            return c
        if t == "f":
            return c * 9.0 / 5.0 + 32.0
        return c + 273.15
    factors: dict[str, dict[str, float]] = {
        "length": {"m": 1.0, "km": 1000.0, "cm": 0.01, "mi": 1609.344, "ft": 0.3048, "in": 0.0254},
        "weight": {"kg": 1.0, "g": 0.001, "lb": 0.45359237, "oz": 0.028349523125},
        "volume": {"l": 1.0, "ml": 0.001, "gal": 3.785411784, "cup": 0.2365882365},
    }
    tbl = factors.get(cat) or factors["length"]
    base = v * tbl.get(f, 1.0)
    return base / tbl.get(t, 1.0)


class GemSafeConvertView:
    """Strictly offline GTK3 + zero-network WebKit2GTK compartment for SafeConvert."""

    def __init__(
        self,
        *,
        on_status: Callable[[str], None] | None = None,
    ) -> None:
        import gi

        gi.require_version("Gtk", "3.0")
        from gi.repository import Gdk, Gtk

        self._Gtk = Gtk
        self._Gdk = Gdk
        self._on_status = on_status
        self._webview: Any = None
        self._loaded: bool = False

        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        root.set_hexpand(True)
        root.set_vexpand(True)
        root.connect("key-press-event", self._on_key_press)
        self.widget = root

        # Neutral everyday toolbar (Cover Screen hygiene)
        tbar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        tbar.get_style_context().add_class("gem-sc-toolbar")
        lbl = Gtk.Label(xalign=0.0)
        lbl.set_markup("<b>SafeConvert</b>  <span alpha='65%'>Offline Unit Converter</span>")
        tbar.pack_start(lbl, False, False, 4)

        self._status_lbl = Gtk.Label(label="100% Offline (Zero Network)", xalign=1.0)
        self._status_lbl.set_opacity(0.72)
        tbar.pack_end(self._status_lbl, False, False, 6)

        cover_btn = Gtk.Button(label="Cover (ESC)")
        cover_btn.set_relief(Gtk.ReliefStyle.NONE)
        cover_btn.get_style_context().add_class("gem-sc-pill")
        cover_btn.connect("clicked", lambda *_: self.return_to_cover())
        tbar.pack_end(cover_btn, False, False, 0)

        reload_btn = Gtk.Button(label="Reset")
        reload_btn.set_relief(Gtk.ReliefStyle.NONE)
        reload_btn.get_style_context().add_class("gem-sc-pill")
        reload_btn.connect("clicked", lambda *_: self.refresh(force_reload=True))
        tbar.pack_end(reload_btn, False, False, 0)

        root.pack_start(tbar, False, False, 0)

        self._stack = Gtk.Stack()
        self._stack.set_transition_type(Gtk.StackTransitionType.NONE)
        self._stack.set_hexpand(True)
        self._stack.set_vexpand(True)

        self._stack.add_named(self._build_gtk_fallback(), "fallback")

        self._web_host = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self._web_host.set_hexpand(True)
        self._web_host.set_vexpand(True)
        self._stack.add_named(self._web_host, "live")

        root.pack_start(self._stack, True, True, 0)
        self._stack.set_visible_child_name("fallback")

    def _build_gtk_fallback(self) -> Any:
        Gtk = self._Gtk
        wrap = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        wrap.set_valign(Gtk.Align.CENTER)
        wrap.set_halign(Gtk.Align.CENTER)

        card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        card.get_style_context().add_class("gem-sc-card")
        card.set_size_request(440, -1)

        title = Gtk.Label(xalign=0.0)
        title.set_markup("<big><b>SafeConvert</b></big>  <span alpha='65%'>Offline Unit Converter</span>")
        card.pack_start(title, False, False, 0)

        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self._fb_entry = Gtk.Entry()
        self._fb_entry.set_text("10")
        self._fb_from = Gtk.ComboBoxText()
        self._fb_to = Gtk.ComboBoxText()
        for u in ("km", "mi", "m", "ft"):
            self._fb_from.append(u, u)
            self._fb_to.append(u, u)
        self._fb_from.set_active_id("km")
        self._fb_to.set_active_id("mi")
        row.pack_start(self._fb_entry, True, True, 0)
        row.pack_start(self._fb_from, False, False, 0)
        row.pack_start(Gtk.Label(label="->"), False, False, 0)
        row.pack_start(self._fb_to, False, False, 0)
        card.pack_start(row, False, False, 0)

        self._fb_result = Gtk.Label(label="6.2137 mi", xalign=0.0)
        self._fb_result.set_markup("<b>6.2137 mi</b>")
        card.pack_start(self._fb_result, False, False, 0)

        def _recalc(*_args: Any) -> None:
            try:
                val = float(self._fb_entry.get_text().strip() or "0")
                fu = str(self._fb_from.get_active_id() or "km")
                tu = str(self._fb_to.get_active_id() or "mi")
                out = convert_unit_offline(val, "length", fu, tu)
                self._fb_result.set_markup(f"<b>{out:.4f} {tu}</b>")
            except ValueError:
                self._fb_result.set_text("Enter a numeric value.")

        self._fb_entry.connect("changed", _recalc)
        self._fb_from.connect("changed", _recalc)
        self._fb_to.connect("changed", _recalc)

        note = Gtk.Label(
            label="Offline local bundle active. Zero network requests, zero telemetry, instant ESC cover return.",
            xalign=0.0,
        )
        note.set_line_wrap(True)
        note.set_max_width_chars(52)
        note.set_opacity(0.75)
        card.pack_start(note, False, False, 4)

        wrap.pack_start(card, False, False, 0)
        return wrap

    def _emit_status(self, msg: str) -> None:
        self._status_lbl.set_text(msg)
        if self._on_status is not None:
            try:
                self._on_status(msg)
            except Exception:
                pass

    def _on_key_press(self, _widget: Any, event: Any) -> bool:
        if getattr(event, "keyval", 0) == self._Gdk.KEY_Escape:
            self.return_to_cover()
            return True
        return False

    def return_to_cover(self) -> None:
        """Immediately return to Layer 1 Unit Converter cover screen."""
        if self._webview is not None:
            try:
                self._webview.run_javascript(
                    "if (typeof window.exitHelp === 'function') { window.exitHelp(); }",
                    None,
                    None,
                    None,
                )
            except Exception:
                try:
                    self._webview.load_uri(SAFECONVERT_INDEX_HTML.as_uri())
                except Exception:
                    pass
        self._emit_status("Cover screen active (100% offline)")

    def _ensure_webview(self) -> Any:
        if self._webview is not None:
            return self._webview
        if os.environ.get("PYTEST_CURRENT_TEST"):
            return None
        if not SAFECONVERT_INDEX_HTML.is_file():
            return None
        try:
            import gi

            gi.require_version("WebKit2", "4.1")
            from gi.repository import WebKit2

            ctx = WebKit2.WebContext.new_ephemeral()
            wv = WebKit2.WebView.new_with_context(ctx)
            settings = wv.get_settings()
            for prop, val in (
                ("enable-javascript", True),
                ("enable-offline-web-application-cache", False),
                ("enable-html5-local-storage", True),
                ("allow-file-access-from-file-urls", True),
                ("allow-universal-access-from-file-urls", False),
                ("enable-dns-prefetching", False),
                ("enable-hyperlink-auditing", False),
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
                    if not is_allowed_safeconvert_uri(uri):
                        decision.ignore()
                        self._emit_status(f"Offline firewall kept link local: {uri[:64]}")
                        return True
                return False

            def _on_resource_started(_view: Any, _res: Any, req: Any) -> None:
                try:
                    uri = str(req.get_uri() or "")
                    if uri and not uri.startswith(("file://", "data:", "blob:", "about:")):
                        req.set_uri("about:blank")
                except Exception:
                    pass

            wv.connect("decide-policy", _on_decide_policy)
            wv.connect("resource-load-started", _on_resource_started)
            self._web_host.pack_start(wv, True, True, 0)
            wv.show()
            self._webview = wv
            return wv
        except Exception:
            return None

    def refresh(self, *, force_reload: bool = False) -> None:
        wv = self._ensure_webview()
        if wv is not None and SAFECONVERT_INDEX_HTML.is_file():
            if force_reload or not self._loaded:
                wv.load_uri(SAFECONVERT_INDEX_HTML.as_uri())
                self._loaded = True
            self._stack.set_visible_child_name("live")
            self._emit_status("100% Offline (Zero Network)")
        else:
            self._stack.set_visible_child_name("fallback")
            self._emit_status("Offline GTK3 Converter Active")
