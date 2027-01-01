"""Unit and live GTK3/WebKit2GTK tests for GEM Browser 100% Agent-Handoff Control."""
from __future__ import annotations

import hashlib
import json
import os
import stat
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path

from caustic.cli import build_parser
from caustic.events import CausticSession
from caustic.gem_browser import open_gem_browser, webkit2_available
from caustic.gem_browser_control import (
    GemBrowserControlClient,
    GemBrowserControlServer,
    build_js_query_selector,
    build_js_type,
    build_js_upload_file,
    check_eval_js_policy,
    ensure_control_token,
    resolve_element_target,
    screen_dom_safety,
    validate_loopback_url,
)


class TestGemBrowserControlCore(unittest.TestCase):
    def test_token_isolated_0600_and_never_in_descriptors(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            tok_path = root / "cfg" / "control.token"
            live_path = root / "state" / "live_browser.json"
            sess_dir = root / "session"
            sess_dir.mkdir(parents=True, exist_ok=True)

            tok = ensure_control_token(tok_path)
            self.assertGreaterEqual(len(tok), 32)
            mode = stat.S_IMODE(tok_path.stat().st_mode)
            self.assertEqual(mode, 0o600)

            srv = GemBrowserControlServer(
                lambda action, params: {"ok": True, "action": action, "params": params},
                session_dir=sess_dir,
                handoff_enabled=True,
                token_path=tok_path,
                live_descriptor_path=live_path,
            )
            url = srv.start()
            try:
                self.assertTrue(url.startswith("http://127.0.0.1:"))
                live_txt = live_path.read_text(encoding="utf-8")
                sess_txt = (sess_dir / "browser_control.json").read_text(encoding="utf-8")
                self.assertNotIn(tok, live_txt)
                self.assertNotIn(tok, sess_txt)
                self.assertIn(url, live_txt)
            finally:
                srv.stop()
            self.assertFalse(live_path.exists())

    def test_loopback_validation_and_token_auth_and_pause_423(self) -> None:
        with self.assertRaises(ValueError):
            validate_loopback_url("http://example.com:8781")

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            tok_path = root / "control.token"
            live_path = root / "live_browser.json"
            seen: list[tuple[str, dict]] = []

            def _dispatch(action: str, params: dict) -> dict:
                seen.append((action, dict(params)))
                return {"ok": True, "action": action}

            srv = GemBrowserControlServer(
                _dispatch,
                handoff_enabled=True,
                token_path=tok_path,
                live_descriptor_path=live_path,
            )
            url = srv.start()
            try:
                # Unauthenticated rejected with 401
                with self.assertRaises(urllib.error.HTTPError) as ctx_err:
                    urllib.request.urlopen(f"{url}/api/browser/status", timeout=2.0)
                self.assertEqual(ctx_err.exception.code, 401)
                ctx_err.exception.close()

                client = GemBrowserControlClient(token_path=tok_path, live_descriptor_path=live_path)
                st = client.status()
                self.assertTrue(st["ok"])
                self.assertTrue(st["handoff_enabled"])
                self.assertTrue(st["constitutional"]["anti_captcha_enforced"])
                self.assertFalse(st["constitutional"]["clinical_action_authorized"])
                self.assertTrue(st["constitutional"]["advisory_only"])

                # eval_js credential extraction blocked with 403
                bad_js = client.eval_js("document.cookie")
                self.assertFalse(bad_js["ok"])
                self.assertEqual(bad_js["verdict"], "BLOCKED_CREDENTIAL_POLICY")
                self.assertEqual(bad_js["http_status"], 403)

                # Pause -> mutating action returns 423 PAUSED_BY_HUMAN, but present() stays allowed
                p_res = client.pause()
                self.assertTrue(p_res["ok"])
                self.assertTrue(p_res["paused"])
                blocked = client.navigate("https://www.nuclide-research.com/")
                self.assertFalse(blocked["ok"])
                self.assertEqual(blocked["http_status"], 423)
                self.assertEqual(blocked["verdict"], "PAUSED_BY_HUMAN")
                pres_ok = client.present()
                self.assertTrue(pres_ok["ok"])
                self.assertEqual(pres_ok["action"], "present")

                # Resume -> mutating action succeeds
                r_res = client.resume()
                self.assertTrue(r_res["ok"])
                self.assertTrue(r_res["handoff_enabled"])
                nav_ok = client.navigate("https://www.nuclide-research.com/")
                self.assertTrue(nav_ok["ok"])
            finally:
                srv.stop()

    def test_kloster_disambiguation_and_safety_gates(self) -> None:
        elements = [
            {"ref": "R1", "tag": "button", "role": "button", "text": "Submit", "selector": '[data-gem-ref="R1"]'},
            {"ref": "R2", "tag": "button", "role": "button", "text": "Submit Form", "selector": '[data-gem-ref="R2"]'},
            {"ref": "R3", "tag": "a", "role": "link", "text": "Nuclide Research", "selector": '[data-gem-ref="R3"]'},
            {
                "ref": "R4",
                "tag": "input",
                "type": "password",
                "name": "passwd",
                "autocomplete": "current-password",
                "selector": '[data-gem-ref="R4"]',
            },
            {
                "ref": "R5",
                "tag": "input",
                "type": "text",
                "name": "code",
                "autocomplete": "one-time-code",
                "aria_label": "6-digit verification code",
                "selector": '[data-gem-ref="R5"]',
            },
        ]

        # Exact ref -> COMMIT
        r_ref = resolve_element_target(elements, ref="R3")
        self.assertEqual(r_ref["verdict"], "COMMIT")
        self.assertEqual(r_ref["a_tau"], 1)

        # Unique text -> COMMIT
        r_uniq = resolve_element_target(elements, text="Nuclide Research")
        self.assertEqual(r_uniq["verdict"], "COMMIT")
        self.assertEqual(r_uniq["ref"], "R3")

        # Ambiguous text -> ABSTAIN_AMBIGUOUS with A_tau >= 2
        r_amb = resolve_element_target(elements, text="sub")
        self.assertEqual(r_amb["verdict"], "ABSTAIN_AMBIGUOUS")
        self.assertGreaterEqual(r_amb["a_tau"], 2)
        self.assertGreaterEqual(len(r_amb["candidates"]), 2)

        # CAPTCHA gate -> ABSTAIN_HUMAN_REQUIRED
        cap_gate = screen_dom_safety(
            {
                "url": "https://dash.cloudflare.com/",
                "title": "Verify you are human",
                "visible_text": "Checking if the site connection is secure",
                "safety": {"has_captcha": True, "captcha_signals": ["cf-turnstile"]},
            },
            action="click",
        )
        self.assertTrue(cap_gate["blocked"])
        self.assertEqual(cap_gate["verdict"], "ABSTAIN_HUMAN_REQUIRED")

        # Password & OTP fields -> ABSTAIN_HUMAN_REQUIRED
        pw_gate = screen_dom_safety({"url": "https://example.com/login"}, action="type", target_element=elements[3])
        self.assertTrue(pw_gate["blocked"])
        self.assertEqual(pw_gate["verdict"], "ABSTAIN_HUMAN_REQUIRED")

        otp_gate = screen_dom_safety({"url": "https://example.com/2fa"}, action="type", target_element=elements[4])
        self.assertTrue(otp_gate["blocked"])
        self.assertEqual(otp_gate["verdict"], "ABSTAIN_HUMAN_REQUIRED")

        # eval_js policy checks
        self.assertFalse(check_eval_js_policy("localStorage.getItem('secret')")["allowed"])
        self.assertTrue(check_eval_js_policy("document.title")["allowed"])

        # upload_file builder + query_selector builder + contenteditable type builder
        with tempfile.TemporaryDirectory() as td:
            img = Path(td) / "sample.png"
            img.write_bytes(b"\x89PNG\r\n\x1a\nfake-png-bytes-verified")
            js_up, meta = build_js_upload_file(img, selector='input[data-testid="fileInput"]')
            self.assertEqual(meta["filename"], "sample.png")
            self.assertEqual(meta["mime_type"], "image/png")
            self.assertEqual(len(meta["sha384"]), 96)
            self.assertIn("DataTransfer", js_up)
            with self.assertRaises(FileNotFoundError):
                build_js_upload_file(Path(td) / "missing.png")
        js_q = build_js_query_selector("#compose_box", require_visible=True)
        self.assertIn("#compose_box", js_q)
        js_ce = build_js_type("Line 1\nLine 2", selector='[data-testid="tweetTextarea_0"]')
        self.assertIn("insertText", js_ce)
        self.assertIn("insertLineBreak", js_ce)

    def test_cli_parser_handoff_subcommands(self) -> None:
        ap = build_parser()
        ns_click = ap.parse_args(["browser", "click", "--ref", "R4", "--engine", "webkit", "--json"])
        self.assertEqual(ns_click.browser_action, "click")
        self.assertEqual(ns_click.ref, "R4")
        self.assertEqual(ns_click.engine, "webkit")

        ns_type = ap.parse_args(["browser", "type", "--ref", "R2", "--text", "hello", "--submit"])
        self.assertEqual(ns_type.browser_action, "type")
        self.assertTrue(ns_type.submit)

        ns_chr = ap.parse_args(["browser", "launch-chromium", "--cdp-port", "9222", "--ephemeral", "--json"])
        self.assertEqual(ns_chr.browser_action, "launch-chromium")
        self.assertTrue(ns_chr.ephemeral)


class TestGemBrowserLiveGtkHandoff(unittest.TestCase):
    @unittest.skipUnless(
        webkit2_available() and (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")),
        "Requires live display + WebKit2GTK",
    )
    def test_live_webkit_agent_handoff_end_to_end(self) -> None:
        import gi

        gi.require_version("Gtk", "3.0")
        from gi.repository import Gtk

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            tok_path = root / "control.token"
            live_path = root / "live_browser.json"
            session = CausticSession(root / "session")
            win = open_gem_browser(
                session,
                initial_url="gem://home",
                persistent_profile=False,
                agent_handoff=True,
                control_token_path=tok_path,
                control_live_path=live_path,
            )
            results: dict[str, dict] = {}
            worker_done = threading.Event()

            def _pump_for(seconds: float) -> None:
                deadline = time.time() + seconds
                while time.time() < deadline:
                    while Gtk.events_pending():
                        Gtk.main_iteration_do(False)
                    time.sleep(0.015)

            # Let gem://home finish loading before driving actions
            _pump_for(1.2)

            def _drive() -> None:
                try:
                    client = GemBrowserControlClient(token_path=tok_path, live_descriptor_path=live_path)
                    results["status"] = client.status()
                    results["tabs_1"] = client.tabs()
                    results["snapshot"] = client.snapshot()
                    results["open_tab"] = client.open_tab("gem://home")
                    time.sleep(0.6)
                    results["tabs_2"] = client.tabs()
                    results["eval"] = client.eval_js("document.title")
                    results["screenshot"] = client.screenshot()
                    results["pause"] = client.pause()
                    results["blocked_nav"] = client.navigate("gem://home")
                    results["resume"] = client.resume()
                    results["nav_ok"] = client.navigate("gem://home")
                finally:
                    worker_done.set()

            t = threading.Thread(target=_drive, daemon=True)
            t.start()
            t0 = time.time()
            while not worker_done.is_set() and (time.time() - t0) < 20.0:
                while Gtk.events_pending():
                    Gtk.main_iteration_do(False)
                time.sleep(0.015)
            t.join(timeout=2.0)

            win.destroy()
            _pump_for(0.25)
            session.close()

            self.assertTrue(worker_done.is_set(), "Worker timed out driving live WebKit2GTK browser")
            self.assertTrue(results["status"]["ok"], results["status"])
            self.assertTrue(results["status"]["handoff_enabled"])
            self.assertEqual(len(results["tabs_1"]["tabs"]), 1)
            self.assertTrue(results["snapshot"]["ok"], results["snapshot"])
            self.assertTrue(results["open_tab"]["ok"], results["open_tab"])
            self.assertEqual(len(results["tabs_2"]["tabs"]), 2)
            self.assertTrue(results["eval"]["ok"], results["eval"])
            self.assertTrue(results["screenshot"]["ok"], results["screenshot"])
            shot_path = Path(results["screenshot"]["path"])
            self.assertTrue(shot_path.is_file())
            self.assertGreater(shot_path.stat().st_size, 500)
            self.assertEqual(
                hashlib.sha384(shot_path.read_bytes()).hexdigest(),
                results["screenshot"]["sha384"],
            )
            self.assertEqual(results["blocked_nav"]["http_status"], 423)
            self.assertEqual(results["blocked_nav"]["verdict"], "PAUSED_BY_HUMAN")
            self.assertTrue(results["nav_ok"]["ok"], results["nav_ok"])
            self.assertFalse(live_path.exists(), "live_browser.json should be cleaned up on window destroy")

            # Verify SHA-384 receipts were logged into $GEM_SESSION/events.jsonl
            events = [json.loads(line) for line in (root / "session" / "events.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
            phases = {ev.get("phase") for ev in events}
            self.assertIn("BROWSER_AGENT_ACTION", phases)
            self.assertIn("BROWSER_SCREENSHOT", phases)

    @unittest.skipUnless(
        webkit2_available() and (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")),
        "Requires live display + WebKit2GTK",
    )
    def test_live_webkit_click_type_and_human_abstention(self) -> None:
        import http.server
        import socketserver
        import gi

        gi.require_version("Gtk", "3.0")
        from gi.repository import Gtk

        form_html = (
            "<!doctype html><html><head><title>Handoff Test Page</title></head><body>"
            "<input id='q' type='text' placeholder='Search query' />"
            "<input id='pw' type='password' placeholder='Password' />"
            "<div id='ce_wrap' data-testid='ce_wrap'><div id='ce' contenteditable='true' style='min-height:24px'>old</div></div>"
            "<input id='fup' type='file' onchange=\"document.getElementById('fout').textContent='UPLOADED:' + (this.files[0] ? this.files[0].name + ':' + this.files[0].size : 'NONE')\" />"
            "<button id='go' onclick=\"document.getElementById('out').textContent='CLICKED:' + document.getElementById('q').value\">Run Probe</button>"
            "<div id='out'>IDLE</div>"
            "<div id='fout'>NO_FILE</div>"
            "</body></html>"
        ).encode("utf-8")
        captcha_html = (
            "<!doctype html><html><head><title>Verify you are human</title></head><body>"
            "<div class='cf-turnstile' data-sitekey='test'>Checking if the site connection is secure</div>"
            "<button id='cont'>Continue</button>"
            "</body></html>"
        ).encode("utf-8")

        class _FixtureHandler(http.server.BaseHTTPRequestHandler):
            def log_message(self, fmt: str, *args: object) -> None:
                return

            def do_GET(self) -> None:  # noqa: N802
                body = captcha_html if self.path.startswith("/captcha") else form_html
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        httpd = socketserver.TCPServer(("127.0.0.1", 0), _FixtureHandler)
        fixture_port = httpd.server_address[1]
        srv_t = threading.Thread(target=httpd.serve_forever, daemon=True)
        srv_t.start()

        try:
            with tempfile.TemporaryDirectory() as td:
                root = Path(td)
                tok_path = root / "control.token"
                live_path = root / "live_browser.json"
                session = CausticSession(root / "session")
                win = open_gem_browser(
                    session,
                    initial_url=f"http://127.0.0.1:{fixture_port}/form",
                    persistent_profile=False,
                    agent_handoff=True,
                    control_token_path=tok_path,
                    control_live_path=live_path,
                )
                results: dict[str, dict] = {}
                worker_done = threading.Event()

                def _pump_for(seconds: float) -> None:
                    deadline = time.time() + seconds
                    while time.time() < deadline:
                        while Gtk.events_pending():
                            Gtk.main_iteration_do(False)
                        time.sleep(0.015)

                _pump_for(1.0)

                sample_upload = root / "attach_me.png"
                sample_upload.write_bytes(b"\x89PNG\r\n\x1a\n" + b"GEM-UPLOAD-PAYLOAD" * 8)

                def _drive() -> None:
                    try:
                        client = GemBrowserControlClient(token_path=tok_path, live_descriptor_path=live_path)
                        results["ensure_live"] = client.ensure_running(spawn_if_needed=False)
                        results["wait_css"] = client.wait_for(selector="#go", url_contains="/form", require_visible=True, timeout_s=5.0)
                        results["query_ok"] = client.query_selector('[data-testid="ce_wrap"]', require_visible=True)
                        snap = client.snapshot()
                        results["snap"] = snap
                        els = snap.get("elements") or []
                        text_ref = next((e["ref"] for e in els if e.get("id") == "q"), None)
                        pw_ref = next((e["ref"] for e in els if e.get("id") == "pw"), None)
                        btn_ref = next((e["ref"] for e in els if e.get("id") == "go"), None)
                        results["type_ok"] = client.type_text("kloster", ref=text_ref)
                        results["type_ce_ok"] = client.type_text("Hello GEM\nLine 2", selector='[data-testid="ce_wrap"]', clear=True)
                        results["ce_eval"] = client.eval_js("document.getElementById('ce').innerText")
                        results["upload_ok"] = client.upload_file(sample_upload, selector="#fup")
                        results["fout_eval"] = client.eval_js("document.getElementById('fout').textContent")
                        results["type_pw_blocked"] = client.type_text("secret123", ref=pw_ref)
                        results["click_ok"] = client.click(ref=btn_ref)
                        time.sleep(0.2)
                        results["after_eval"] = client.eval_js("document.getElementById('out').textContent")
                        # Navigate to CAPTCHA fixture and verify click + upload abstain cleanly
                        client.navigate(f"http://127.0.0.1:{fixture_port}/captcha")
                        time.sleep(0.8)
                        results["captcha_blocked"] = client.click(text="Continue")
                        results["captcha_upload_blocked"] = client.upload_file(sample_upload, selector="#fup")
                    finally:
                        worker_done.set()

                t = threading.Thread(target=_drive, daemon=True)
                t.start()
                t0 = time.time()
                while not worker_done.is_set() and (time.time() - t0) < 18.0:
                    while Gtk.events_pending():
                        Gtk.main_iteration_do(False)
                    time.sleep(0.015)
                t.join(timeout=2.0)

                win.destroy()
                _pump_for(0.2)
                session.close()

                self.assertTrue(worker_done.is_set(), "Live click/type worker timed out")
                self.assertTrue(results["ensure_live"]["ok"] and results["ensure_live"]["already_running"])
                self.assertTrue(results["wait_css"]["ok"] and results["wait_css"]["matched"] == "selector", results["wait_css"])
                self.assertTrue(results["query_ok"]["ok"] and results["query_ok"]["found"], results["query_ok"])
                self.assertTrue(results["type_ok"]["ok"], results["type_ok"])
                self.assertTrue(results["type_ce_ok"]["ok"], results["type_ce_ok"])
                self.assertIn("Hello GEM", str(results["ce_eval"].get("value") or ""))
                self.assertIn("Line 2", str(results["ce_eval"].get("value") or ""))
                self.assertTrue(results["upload_ok"]["ok"], results["upload_ok"])
                self.assertEqual(results["fout_eval"].get("value"), f"UPLOADED:attach_me.png:{sample_upload.stat().st_size}")
                self.assertFalse(results["type_pw_blocked"]["ok"], results["type_pw_blocked"])
                self.assertEqual(results["type_pw_blocked"]["verdict"], "ABSTAIN_HUMAN_REQUIRED")
                self.assertTrue(results["click_ok"]["ok"], results["click_ok"])
                self.assertEqual(results["after_eval"].get("value"), "CLICKED:kloster")
                self.assertFalse(results["captcha_blocked"]["ok"], results["captcha_blocked"])
                self.assertEqual(results["captcha_blocked"]["verdict"], "ABSTAIN_HUMAN_REQUIRED")
                self.assertFalse(results["captcha_upload_blocked"]["ok"], results["captcha_upload_blocked"])
                self.assertEqual(results["captcha_upload_blocked"]["verdict"], "ABSTAIN_HUMAN_REQUIRED")
        finally:
            httpd.shutdown()
            httpd.server_close()


if __name__ == "__main__":
    unittest.main()
