"""Unit and live GTK3/WebKit2GTK tests for Human-First GEM Browser UX."""
from __future__ import annotations

import http.server
import os
import socketserver
import tempfile
import threading
import time
import unittest
from pathlib import Path

from caustic.browser_ux import (
    BrowserPrefs,
    HistoryStore,
    TrackingPulseDispatcher,
    build_search_url,
    format_bookmark_label,
    format_domain_subtitle,
    safe_download_destination,
    step_zoom_level,
)
from caustic.events import CausticSession
from caustic.gem_browser import (
    GEM_HOME_URI,
    build_gem_home_html,
    normalize_browser_input,
    open_gem_browser,
    webkit2_available,
)


class TestBrowserHumanUxHelpers(unittest.TestCase):
    def test_bookmark_label_prettifier_removes_raw_url_clutter(self) -> None:
        self.assertEqual(format_bookmark_label("https://claude.ai/new", "https://claude.ai/new"), "Claude")
        self.assertEqual(format_bookmark_label("https://www.youtube.com/", "https://www.youtube.com/"), "YouTube")
        self.assertEqual(
            format_bookmark_label("https://learning.oreilly.com/home/", "https://learning.oreilly.com/home/"),
            "O'Reilly",
        )
        self.assertEqual(
            format_bookmark_label("https://mail.google.com/mail/u/1/#inbox", "https://mail.google.com/mail/u/1/#inbox"),
            "Gmail",
        )
        self.assertEqual(
            format_bookmark_label("https://drive.google.com/drive/quota", "https://drive.google.com/drive/quota"),
            "Google Drive",
        )
        self.assertEqual(
            format_bookmark_label("Google Account", "https://myaccount.google.com/"),
            "Google Account",
        )
        self.assertEqual(
            format_bookmark_label("Index of /pub/Software/Cisco/ASA", "http://ftpmirror.uk/pub/Software/Cisco/ASA/"),
            "Index: ASA",
        )
        long_lbl = format_bookmark_label(
            "Extremely Long Bookmark Title That Would Blow Out A Toolbar Width",
            "https://example.org/long",
            max_len=20,
        )
        self.assertLessEqual(len(long_lbl), 22)
        self.assertTrue(long_lbl.endswith("..."))
        self.assertEqual(format_domain_subtitle("https://www.nuclide-research.com/research"), "nuclide-research.com")

    def test_search_engine_and_zoom_stepping(self) -> None:
        self.assertEqual(build_search_url("kloster math", "duckduckgo"), "https://duckduckgo.com/?q=kloster+math")
        self.assertEqual(build_search_url("kloster math", "google"), "https://www.google.com/search?q=kloster+math")
        self.assertEqual(
            normalize_browser_input("quantum optics", search_engine="google"),
            "https://www.google.com/search?q=quantum+optics",
        )
        self.assertAlmostEqual(step_zoom_level(1.0, +1), 1.10)
        self.assertAlmostEqual(step_zoom_level(1.0, -1), 0.90)
        self.assertAlmostEqual(step_zoom_level(1.75, 0), 1.00)

    def test_safe_download_destination_prevents_traversal_and_clobber(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            p1 = safe_download_destination("../../etc/passwd", downloads_dir=d)
            self.assertEqual(p1.parent, d)
            self.assertEqual(p1.name, "passwd")
            p1.write_text("first", encoding="utf-8")
            p2 = safe_download_destination("passwd", downloads_dir=d)
            self.assertEqual(p2.name, "passwd (1)")

    def test_prefs_and_history_store_non_secret_persistence(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            prefs = BrowserPrefs(root / "prefs.json", persistent=True)
            self.assertTrue(prefs.show_bookmarks_bar)
            self.assertEqual(prefs.search_engine, "duckduckgo")
            prefs.search_engine = "google"
            prefs.show_bookmarks_bar = False

            prefs2 = BrowserPrefs(root / "prefs.json", persistent=True)
            self.assertEqual(prefs2.search_engine, "google")
            self.assertFalse(prefs2.show_bookmarks_bar)

            hist = HistoryStore(root / "history.json", persistent=True)
            hist.record("https://alice:secret@example.org/docs", "Docs Page")
            hist.record("https://www.nuclide-research.com/", "Nuclide Research")
            rows = hist.list_recent()
            self.assertEqual(len(rows), 2)
            self.assertEqual(rows[0]["url"], "https://www.nuclide-research.com/")
            self.assertNotIn("secret", rows[1]["url"])
            self.assertEqual(len(hist.list_recent(query="nuclide")), 1)
            hist.clear()
            self.assertEqual(hist.list_recent(), [])

    def test_tracking_pulse_dispatcher_spawns_zero_threads_when_offline(self) -> None:
        calls = {"discover": 0, "post": 0}

        def _disc() -> None:
            calls["discover"] += 1
            return None

        def _post(*_a: object, **_kw: object) -> None:
            calls["post"] += 1

        disp = TrackingPulseDispatcher(discover_fn=_disc, post_fn=_post, ttl_s=10.0)
        try:
            for i in range(100):
                self.assertFalse(disp.enqueue("/subresource", {"i": i}))
            # TTL cache ensures discover was called ONCE, zero worker thread spawned, zero posts
            self.assertEqual(calls["discover"], 1)
            self.assertIsNone(disp._worker)
            self.assertEqual(calls["post"], 0)
        finally:
            disp.stop()

    def test_home_html_renders_pretty_bookmarks_and_recent_history(self) -> None:
        ql = {
            "source_name": "Brave",
            "items": [
                {"name": "https://claude.ai/new", "url": "https://claude.ai/new"},
                {"name": "https://learning.oreilly.com/home/", "url": "https://learning.oreilly.com/home/"},
            ],
        }
        hist = [{"url": "https://en.wikipedia.org/wiki/United_Kingdom", "title": "United Kingdom - Wikipedia"}]
        doc = build_gem_home_html("s1", [], quick_launch_bookmarks=ql, recent_history=hist, search_engine="google")
        self.assertIn(">Claude<", doc)
        self.assertIn(">O&#x27;Reilly<", doc)
        self.assertIn("Recently Visited", doc)
        self.assertIn("Search with Google", doc)
        self.assertNotIn("style=", doc)
        self.assertNotIn("\u2014", doc)


@unittest.skipUnless(
    webkit2_available() and (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")),
    "Requires live display + WebKit2GTK",
)
class TestBrowserHumanUxLiveGtk(unittest.TestCase):
    def test_bounded_window_width_top_tabs_find_zoom_and_reopen_tab(self) -> None:
        import gi

        gi.require_version("Gtk", "3.0")
        from gi.repository import Gtk

        html_body = (
            "<!doctype html><html><head><title>Human UX Fixture</title></head><body>"
            "<h1>Nuclide Browser Fixture</h1>"
            "<p>Findable needle alpha and second needle beta.</p>"
            "<a href='/download'>Download File</a>"
            "</body></html>"
        ).encode("utf-8")

        class _Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, *args: object) -> None:
                return

            def do_GET(self) -> None:  # noqa: N802
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(html_body)))
                self.end_headers()
                self.wfile.write(html_body)

        srv = socketserver.TCPServer(("127.0.0.1", 0), _Handler)
        port = srv.server_address[1]
        threading.Thread(target=srv.serve_forever, daemon=True).start()

        def _pump(sec: float = 0.25) -> None:
            end = time.time() + sec
            while time.time() < end:
                while Gtk.events_pending():
                    Gtk.main_iteration_do(False)
                time.sleep(0.015)

        try:
            with tempfile.TemporaryDirectory() as td:
                root = Path(td)
                # Seed 30 long-named bookmarks to stress-test minimum window width!
                bm_path = root / "quick_launch_bookmarks.json"
                import json

                bm_items = [
                    {
                        "name": f"https://very-long-subdomain-{i}.example.org/path/to/bookmark/{i}",
                        "url": f"https://very-long-subdomain-{i}.example.org/path/to/bookmark/{i}",
                        "source": "Brave",
                    }
                    for i in range(30)
                ]
                bm_path.write_text(
                    json.dumps({"source_name": "Brave", "items": bm_items}),
                    encoding="utf-8",
                )
                session = CausticSession(root / "session")
                url = f"http://127.0.0.1:{port}/"
                win = open_gem_browser(
                    session,
                    initial_url=url,
                    persistent_profile=False,
                    enable_control_server=False,
                    bookmarks_path=bm_path,
                )
                try:
                    _pump(0.8)
                    # Open 10 extra tabs AND enable Developer Bar to prove window NEVER blows out width!
                    for i in range(10):
                        win.open_tab(f"{url}?t={i}")
                    win.dev_bar_toggle.set_active(True)
                    _pump(0.3)

                    min_w, _nat_w = win.get_preferred_width()
                    self.assertLessEqual(min_w, 650, f"Browser minimum width {min_w}px is too wide for laptop screens!")

                    # Top tab strip sits above nav bar, notebook's duplicate bottom tabs hidden
                    self.assertFalse(win.notebook.get_show_tabs())
                    self.assertTrue(win.tab_strip.get_visible())
                    self.assertEqual(len(win.nav_bar.get_children()), 8)

                    # Clean standard WebKit UA (no custom GEMBrowser suffix that breaks Google/Webex)
                    ua = win.webview.get_settings().get_user_agent() or ""
                    self.assertNotIn("GEMBrowser/", ua)

                    # Zoom in -> zoom_pill appears; reset -> hides
                    win.set_active_zoom(+1)
                    _pump(0.08)
                    self.assertAlmostEqual(win.webview.get_zoom_level(), 1.10, places=2)
                    self.assertTrue(win.zoom_pill.get_visible())
                    win.set_active_zoom(0)
                    _pump(0.08)
                    self.assertAlmostEqual(win.webview.get_zoom_level(), 1.00, places=2)
                    self.assertFalse(win.zoom_pill.get_visible())

                    # Find-in-page bar opens & closes cleanly
                    win.open_find_bar()
                    self.assertTrue(win.find_bar.get_visible())
                    win.find_entry.set_text("needle")
                    _pump(0.15)
                    win.close_find_bar()
                    self.assertFalse(win.find_bar.get_visible())

                    # Trigger Ctrl+W close via keyboard event and Ctrl+Shift+T reopen
                    import gi as _gi
                    from gi.repository import Gdk

                    n_before = win.notebook.get_n_pages()
                    reopen_url = f"{url}?reopen=1"
                    win.open_tab(reopen_url)
                    _pump(0.2)
                    self.assertEqual(win.notebook.get_n_pages(), n_before + 1)

                    ev_w = Gdk.Event.new(Gdk.EventType.KEY_PRESS)
                    ev_w.state = Gdk.ModifierType.CONTROL_MASK
                    ev_w.keyval = Gdk.KEY_w
                    win.emit("key-press-event", ev_w)
                    _pump(0.15)
                    self.assertEqual(win.notebook.get_n_pages(), n_before)

                    ev_reopen = Gdk.Event.new(Gdk.EventType.KEY_PRESS)
                    ev_reopen.state = Gdk.ModifierType.CONTROL_MASK | Gdk.ModifierType.SHIFT_MASK
                    ev_reopen.keyval = Gdk.KEY_T
                    win.emit("key-press-event", ev_reopen)
                    _pump(0.2)
                    self.assertEqual(win.notebook.get_n_pages(), n_before + 1)
                    self.assertIn("reopen=1", win.url_entry.get_text())

                    # Ctrl+Tab cycles to next tab cleanly
                    ev_tab = Gdk.Event.new(Gdk.EventType.KEY_PRESS)
                    ev_tab.state = Gdk.ModifierType.CONTROL_MASK
                    ev_tab.keyval = Gdk.KEY_Tab
                    before_page = win.notebook.get_current_page()
                    win.emit("key-press-event", ev_tab)
                    _pump(0.08)
                    self.assertEqual(win.notebook.get_current_page(), (before_page + 1) % win.notebook.get_n_pages())
                finally:
                    win.destroy()
                    _pump(0.15)
                    session.close()
        finally:
            srv.shutdown()
            srv.server_close()


if __name__ == "__main__":
    unittest.main()
