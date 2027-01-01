"""Unit, cryptographic cross-repo, and live GTK3/WebKit2GTK tests for Track T5 (5-Layer Encrypted GEM Browser)."""
from __future__ import annotations

import http.server
import io
import json
import os
import socket
import socketserver
import stat
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from caustic.browser_privacy import (
    CIPHER_NAME,
    CONSTITUTIONAL_INVARIANTS,
    DEFAULT_ITERATIONS,
    DEFAULT_TOR_PROXY_URI,
    JS_STRIP_HYPERLINK_PING,
    KDF_NAME,
    PRIVACY_AUDIT_CONTRACT,
    SEAL_CONTRACT,
    BrowserPrivacyPolicy,
    BrowserVaultInputError,
    BrowserVaultPolicyError,
    BrowserVaultSymlinkError,
    PrivacyTier,
    apply_policy_to_web_context,
    apply_policy_to_website_data_manager,
    apply_policy_to_webview_settings,
    build_gem_privacy_html,
    build_https_upgrade_failed_html,
    build_killswitch_blocked_html,
    build_zero_js_reader_html,
    check_https_upgrade,
    check_proxy_killswitch,
    evaluate_privacy_posture,
    is_loopback_or_internal_url,
    normalize_privacy_tier,
    resolve_vault_passphrase_from_env,
    run_zero_js_local_ai_reader,
    seal_browser_artifact,
    seal_bytes_v1,
    seal_profile_artifacts,
    unseal_browser_artifact,
    unseal_bytes_v1,
    unseal_profile_artifacts,
    validate_proxy_uri,
    verify_browser_seal,
)
from caustic.browser_ux import BrowserPrefs, HistoryStore
from caustic.cli import build_parser, cmd_browser
from caustic.events import CausticSession
from caustic.gem_browser import GEM_PRIVACY_URI, open_gem_browser, webkit2_available
from caustic.web_compiler import fetch_url_headless
from caustic.web_workspaces import HoneycombPetalManager


def _pick_closed_loopback_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


class TestBrowserPrivacyPolicyMatrix(unittest.TestCase):
    def test_four_tier_policy_matrix_and_normalization(self) -> None:
        self.assertEqual(normalize_privacy_tier(None), PrivacyTier.HARDENED)
        self.assertEqual(normalize_privacy_tier("encrypted-tor"), PrivacyTier.ENCRYPTED_TOR)
        self.assertEqual(normalize_privacy_tier("zero-trace"), PrivacyTier.ZERO_TRACE_RAM)

        with self.assertRaises(ValueError):
            normalize_privacy_tier("covert-mimicry")

        std = BrowserPrivacyPolicy.for_tier(PrivacyTier.STANDARD)
        self.assertFalse(std.https_only)
        self.assertTrue(std.tls_errors_fail)
        self.assertTrue(std.enable_webrtc)
        self.assertFalse(std.itp_enabled)
        self.assertEqual(std.badge_label, "STANDARD")

        hard = BrowserPrivacyPolicy.for_tier(PrivacyTier.HARDENED)
        self.assertTrue(hard.https_only)
        self.assertTrue(hard.tls_errors_fail)
        self.assertTrue(hard.itp_enabled)
        self.assertFalse(hard.enable_webrtc)
        self.assertFalse(hard.enable_dns_prefetching)
        self.assertFalse(hard.enable_hyperlink_auditing)
        self.assertEqual(hard.cookie_policy, "no_third_party")
        self.assertIsNone(hard.proxy_uri)
        self.assertEqual(hard.badge_label, "HARDENED")

        tor = BrowserPrivacyPolicy.for_tier(PrivacyTier.ENCRYPTED_TOR)
        self.assertTrue(tor.https_only)
        self.assertTrue(tor.fail_closed)
        self.assertFalse(tor.enable_webrtc)
        self.assertFalse(tor.enable_webgl)
        self.assertEqual(tor.proxy_uri, DEFAULT_TOR_PROXY_URI)
        # GLib GSocks5Proxy resolves hostnames remotely via socks5://
        self.assertEqual(tor.webkit_proxy_uri, "socks5://127.0.0.1:9050")
        self.assertTrue(tor.remote_dns_enabled)
        self.assertEqual(tor.badge_label, "TOR-LOCKED")

        ram = BrowserPrivacyPolicy.for_tier(PrivacyTier.ZERO_TRACE_RAM)
        self.assertTrue(ram.ephemeral_ram_only)
        self.assertTrue(ram.redact_session_urls)
        self.assertEqual(ram.cookie_policy, "never")
        self.assertFalse(ram.enable_webrtc)
        self.assertFalse(ram.enable_webgl)
        self.assertEqual(ram.badge_label, "RAM-0TRACE")

    def test_proxy_uri_validation(self) -> None:
        uri, host, port = validate_proxy_uri("socks5h://127.0.0.1:9050")
        self.assertEqual((uri, host, port), ("socks5h://127.0.0.1:9050", "127.0.0.1", 9050))
        with self.assertRaises(ValueError):
            validate_proxy_uri("ftp://127.0.0.1:21")
        with self.assertRaises(ValueError):
            validate_proxy_uri("socks5h://127.0.0.1")
        with self.assertRaises(ValueError):
            validate_proxy_uri("socks5h://127.0.0.1:9050 bad")

    def test_https_only_upgrade_and_loopback_exemption(self) -> None:
        hard = BrowserPrivacyPolicy.for_tier(PrivacyTier.HARDENED)
        up = check_https_upgrade("http://example.com/research?q=1", hard)
        self.assertTrue(up["upgrade"])
        self.assertEqual(up["upgraded_url"], "https://example.com/research?q=1")

        # Loopback and internal URLs are untouched
        for local_u in (
            "http://127.0.0.1:8790/health",
            "http://localhost:11434/api/tags",
            "http://[::1]:8080/xray",
            "http://gem.local/privacy",
            "gem://privacy",
        ):
            self.assertTrue(is_loopback_or_internal_url(local_u))
            self.assertFalse(check_https_upgrade(local_u, hard)["upgrade"])

        # Explicit session exception allows plaintext HTTP for that host only
        exc_pol = hard.with_https_exception("example.com")
        self.assertFalse(check_https_upgrade("http://example.com/test", exc_pol)["upgrade"])
        self.assertTrue(check_https_upgrade("http://other.org/test", exc_pol)["upgrade"])

    def test_fail_closed_killswitch_blocks_external_but_allows_loopback(self) -> None:
        closed_port = _pick_closed_loopback_port()
        tor = BrowserPrivacyPolicy.for_tier(
            PrivacyTier.ENCRYPTED_TOR,
            proxy_uri=f"socks5h://127.0.0.1:{closed_port}",
        )
        ks_ext = check_proxy_killswitch(tor, target_url="https://example.com/")
        self.assertFalse(ks_ext["allowed"])
        self.assertTrue(ks_ext["killswitch_tripped"])
        self.assertIn("Fail-closed kill-switch active", ks_ext["reason"])

        ks_local = check_proxy_killswitch(tor, target_url="http://127.0.0.1:11434/api/tags")
        self.assertTrue(ks_local["allowed"])
        self.assertFalse(ks_local["killswitch_tripped"])
        self.assertEqual(ks_local["route"], "loopback_bypass")

        # When proxy port is reachable, kill-switch permits traffic
        ks_ok = check_proxy_killswitch(
            tor,
            target_url="https://example.com/",
            probe_fn=lambda _h, _p, _t: True,
        )
        self.assertTrue(ks_ok["allowed"])
        self.assertFalse(ks_ok["killswitch_tripped"])
        self.assertTrue(ks_ok["proxy_reachable"])


class TestNuclideSealVaultInteroperability(unittest.TestCase):
    def test_seal_unseal_tamper_rejection_and_symlink_safety(self) -> None:
        pw = "nuclide-browser-vault-test-passphrase!"
        payload = json.dumps({"items": [{"url": "https://www.nuclide-research.com/", "title": "Nuclide"}]}).encode(
            "utf-8"
        )
        env, rec = seal_bytes_v1(payload, pw, filename="history.json", mime="application/json")
        self.assertEqual(env["header"]["contract"], SEAL_CONTRACT)
        self.assertEqual(env["header"]["kdf"], KDF_NAME)
        self.assertEqual(env["header"]["iterations"], DEFAULT_ITERATIONS)
        self.assertEqual(env["header"]["cipher"], CIPHER_NAME)
        self.assertTrue(rec["aad_bound"])

        pt, hdr = unseal_bytes_v1(env, pw)
        self.assertEqual(pt, payload)
        self.assertEqual(hdr["filename"], "history.json")

        # Short passphrase refused
        with self.assertRaises(BrowserVaultInputError):
            seal_bytes_v1(payload, "short", filename="history.json")

        # Wrong passphrase rejected
        with self.assertRaises(BrowserVaultPolicyError):
            unseal_bytes_v1(env, "wrong-passphrase-123456")

        # Header AAD tamper rejected (changing filename breaks AES-256-GCM AAD tag)
        tampered_hdr = json.loads(json.dumps(env))
        tampered_hdr["header"]["filename"] = "evil.json"
        with self.assertRaises(BrowserVaultPolicyError):
            unseal_bytes_v1(tampered_hdr, pw)

        # Ciphertext bit flip rejected
        tampered_ct = json.loads(json.dumps(env))
        raw_ct = bytearray(__import__("base64").b64decode(tampered_ct["ciphertext_b64"]))
        raw_ct[0] ^= 0x01
        tampered_ct["ciphertext_b64"] = __import__("base64").b64encode(bytes(raw_ct)).decode("ascii")
        with self.assertRaises(BrowserVaultPolicyError):
            unseal_bytes_v1(tampered_ct, pw)

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            src = root / "history.json"
            src.write_bytes(payload)
            out_env = root / "history.json.nuclide.seal"
            out_rec = root / "history.json.nuclide.seal.receipt.json"
            res = seal_browser_artifact(
                src,
                out_env,
                pw,
                receipt_path=out_rec,
                remove_plaintext_source=True,
            )
            self.assertTrue(res["ok"])
            self.assertFalse(src.exists())
            self.assertEqual(stat.S_IMODE(out_env.stat().st_mode), 0o600)
            self.assertEqual(stat.S_IMODE(out_rec.stat().st_mode), 0o600)

            ver = verify_browser_seal(out_env, out_rec)
            self.assertTrue(ver["ok"])
            self.assertEqual(ver["status"], "VERIFIED_INTACT")

            # Symlink rejected
            sym = root / "sym.seal"
            sym.symlink_to(out_env)
            with self.assertRaises(BrowserVaultSymlinkError):
                unseal_browser_artifact(sym, pw)

    def test_cross_repo_nuclide_cryptogate_verify_and_unseal(self) -> None:
        cryptogate_src = Path("/home/cowboy/research/nuclide-cryptogate/src")
        if not (cryptogate_src / "nuclide_cryptogate" / "cli.py").is_file():
            self.skipTest("nuclide-cryptogate repo not present")

        pw = "cross-repo-nuclide-seal-interop-2026!"
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            src = root / "history.json"
            expected = b'{"items":[{"url":"https://www.nuclide-research.com/","title":"Nuclide"}]}\n'
            src.write_bytes(expected)
            env_path = root / "history.json.nuclide.seal"
            rec_path = root / "history.json.nuclide.seal.receipt.json"
            unsealed_path = root / "history.unsealed.json"

            seal_browser_artifact(src, env_path, pw, receipt_path=rec_path)

            run_env = dict(os.environ)
            run_env["PYTHONPATH"] = str(cryptogate_src)
            run_env["NUCLIDE_TEST_PW"] = pw

            proc_ver = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "nuclide_cryptogate.cli",
                    "verify-seal",
                    str(env_path),
                    "--receipt",
                    str(rec_path),
                    "--json",
                ],
                env=run_env,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc_ver.returncode, 0, proc_ver.stderr + proc_ver.stdout)
            ver_doc = json.loads(proc_ver.stdout)
            self.assertEqual(ver_doc["status"], "VERIFIED_INTACT")
            self.assertTrue(ver_doc["ok"])
            self.assertTrue(ver_doc["receipt_checked"])

            proc_unseal = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "nuclide_cryptogate.cli",
                    "unseal",
                    str(env_path),
                    "--out",
                    str(unsealed_path),
                    "--passphrase-env",
                    "NUCLIDE_TEST_PW",
                    "--json",
                ],
                env=run_env,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc_unseal.returncode, 0, proc_unseal.stderr + proc_unseal.stdout)
            self.assertEqual(unsealed_path.read_bytes(), expected)

    def test_history_store_and_profile_vault_lock_unlock(self) -> None:
        pw = "history-store-vault-passphrase-2026"
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            prefs = BrowserPrefs(root / "browser_prefs.json", persistent=True)
            prefs.privacy_tier = "encrypted-tor"
            prefs.proxy_uri = "socks5h://127.0.0.1:9050"
            prefs.https_only = True
            prefs.disable_webrtc = True

            prefs2 = BrowserPrefs(root / "browser_prefs.json", persistent=True)
            self.assertEqual(prefs2.privacy_tier, "encrypted_tor")
            self.assertEqual(prefs2.proxy_uri, "socks5h://127.0.0.1:9050")
            self.assertTrue(prefs2.https_only)
            self.assertTrue(prefs2.disable_webrtc)

            hist = HistoryStore(root / "history.json", persistent=True)
            hist.record("https://www.nuclide-research.com/", "Nuclide")
            lock_res = hist.lock_to_vault(pw, remove_plaintext=True)
            self.assertTrue(lock_res["ok"])
            self.assertFalse((root / "history.json").exists())
            self.assertTrue((root / "history.json.nuclide.seal").is_file())

            # Reloading into a fresh HistoryStore via vault_passphrase_provider decrypts cleanly
            hist2 = HistoryStore(
                root / "history.json",
                persistent=True,
                vault_passphrase_provider=lambda: pw,
                seal_at_rest=True,
            )
            rows = hist2.list_recent()
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["url"], "https://www.nuclide-research.com/")

            # Recording a new URL re-seals and never leaves plaintext history.json
            hist2.record("https://arxiv.org/", "arXiv")
            self.assertFalse((root / "history.json").exists())
            self.assertTrue((root / "history.json.nuclide.seal").is_file())

            # Seal and unseal remaining profile artifacts
            s_prof = seal_profile_artifacts(root, pw, remove_plaintext=True)
            self.assertTrue(s_prof["ok"])
            self.assertGreaterEqual(s_prof["sealed_count"], 1)
            self.assertFalse((root / "browser_prefs.json").exists())

            u_prof = unseal_profile_artifacts(root, pw)
            self.assertTrue(u_prof["ok"])
            self.assertTrue((root / "browser_prefs.json").is_file())

    def test_passphrase_env_resolution(self) -> None:
        os.environ["GEM_TEST_VAULT_PW"] = "env-secret-passphrase-123"
        try:
            self.assertEqual(resolve_vault_passphrase_from_env("GEM_TEST_VAULT_PW"), "env-secret-passphrase-123")
            self.assertIsNone(resolve_vault_passphrase_from_env("GEM_TEST_VAULT_MISSING_XYZ"))
            self.assertIsNone(resolve_vault_passphrase_from_env(None))
        finally:
            os.environ.pop("GEM_TEST_VAULT_PW", None)


class TestHeadlessProxyAndZeroJsReader(unittest.TestCase):
    def test_fetch_url_headless_fail_closed_zero_clearnet_fallback(self) -> None:
        closed_port = _pick_closed_loopback_port()
        res = fetch_url_headless(
            "https://example.com/",
            proxy_uri=f"socks5h://127.0.0.1:{closed_port}",
            https_only=True,
            fail_closed=True,
            strip_user_agent=True,
        )
        self.assertFalse(res["ok"])
        self.assertTrue(res["killswitch_tripped"])
        self.assertIn("Fail-closed kill-switch active", res["error"])

    def test_zero_js_local_ai_reader_end_to_end_and_non_loopback_refusal(self) -> None:
        page_html = (
            "<!doctype html><html><head><title>Quantum Safety Paper</title></head><body>"
            "<h1>Operational Metacognition</h1>"
            "<p>This 7B model is released under Apache-2.0 with safetensors weights.</p>"
            "<script>window.SHOULD_NEVER_RUN = true;</script>"
            "</body></html>"
        ).encode("utf-8")

        class _Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, *args: object) -> None:
                return

            def do_GET(self) -> None:  # noqa: N802
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(page_html)))
                self.end_headers()
                self.wfile.write(page_html)

        srv = socketserver.TCPServer(("127.0.0.1", 0), _Handler)
        port = srv.server_address[1]
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            hard = BrowserPrivacyPolicy.for_tier(PrivacyTier.HARDENED)
            # Non-loopback AI host must be refused strictly
            refused = run_zero_js_local_ai_reader(
                f"http://127.0.0.1:{port}/",
                hard,
                ollama_base_url="https://cloud-llm.example.com",
            )
            self.assertFalse(refused["ok"])
            self.assertIn("Refused non-loopback AI endpoint", refused["error"])

            # Local loopback AI reader succeeds with 0 JS / 0 cookies / 0 WebRTC
            res = run_zero_js_local_ai_reader(
                f"http://127.0.0.1:{port}/",
                hard,
                local_llm_fn=lambda node: {
                    "ok": True,
                    "model": "gemma4:e4b-local",
                    "summary": f"Local summary of {node.get('title')}: Apache-2.0 7B model.",
                },
            )
            self.assertTrue(res["ok"], res)
            self.assertFalse(res["js_executed"])
            self.assertFalse(res["cookies_sent"])
            self.assertFalse(res["webrtc_enabled"])
            self.assertTrue(res["ai_loopback_verified"])
            self.assertEqual(res["ai_model"], "gemma4:e4b-local")
            self.assertEqual(len(res["receipt_sha384"]), 96)

            reader_html = build_zero_js_reader_html(res)
            self.assertIn("0 JS EXECUTED", reader_html)
            self.assertIn("gemma4:e4b-local", reader_html)
            self.assertNotIn("\u2014", reader_html)
        finally:
            srv.shutdown()
            srv.server_close()


class TestPrivacyAuditAndCli(unittest.TestCase):
    def test_five_layer_posture_constitutional_invariants_and_html_hygiene(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            prof = Path(td)
            (prof / "history.json").write_text('{"items":[]}\n', encoding="utf-8")
            hard = BrowserPrivacyPolicy.for_tier(PrivacyTier.HARDENED)
            posture = evaluate_privacy_posture(hard, profile_dir=prof, probe_network=False)
            self.assertTrue(posture["ok"])
            self.assertEqual(posture["contract"], PRIVACY_AUDIT_CONTRACT)
            self.assertEqual(set(posture["layers"].keys()), {
                "transport",
                "network_route",
                "leak_surface",
                "at_rest_storage",
                "ai_telemetry_locality",
            })
            self.assertEqual(posture["layers"]["network_route"]["status"], "EXPOSED_DIRECT_ISP")
            self.assertEqual(len(posture["receipt_sha384"]), 96)
            self.assertGreaterEqual(len(posture["honest_limitations"]), 3)

            # Verify all 7 constitutional invariants
            c = posture["constitutional"]
            self.assertIs(c["advisory_only"], True)
            self.assertIs(c["clinical_action_authorized"], False)
            self.assertIs(c["cure_claim"], False)
            self.assertIs(c["wet_lab_validation_required"], True)
            self.assertIs(c["sentience_claimed"], False)
            self.assertIs(c["zoe_clone_claimed"], False)
            self.assertIs(c["l5_agi_qualified"], False)

            for html_doc in (
                build_gem_privacy_html(posture),
                build_killswitch_blocked_html("https://example.com/", "Proxy unreachable", "socks5h://127.0.0.1:9050"),
                build_https_upgrade_failed_html("http://example.com/", "https://example.com/", "TLS error"),
            ):
                self.assertNotIn("\u2014", html_doc)
                self.assertNotIn("https://cdn.", html_doc)

    def test_cli_flags_and_browser_privacy_audit_json(self) -> None:
        ap = build_parser()
        ns_bw = ap.parse_args([
            "browser-window",
            "--privacy-tier",
            "encrypted-tor",
            "--proxy",
            "socks5h://127.0.0.1:9050",
            "--https-only",
            "--vault-passphrase-env",
            "GEM_VAULT_PW",
        ])
        self.assertEqual(ns_bw.privacy_tier, "encrypted-tor")
        self.assertEqual(ns_bw.proxy, "socks5h://127.0.0.1:9050")
        self.assertIs(ns_bw.https_only, True)
        self.assertEqual(ns_bw.vault_passphrase_env, "GEM_VAULT_PW")

        ns_no_https = ap.parse_args(["browser-window", "--no-https-only"])
        self.assertIs(ns_no_https.https_only, False)

        with tempfile.TemporaryDirectory() as td:
            ns_aud = ap.parse_args([
                "browser",
                "privacy-audit",
                "--privacy-tier",
                "zero-trace",
                "--profile-dir",
                td,
                "--no-probe",
                "--json",
            ])
            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = cmd_browser(ns_aud)
            self.assertEqual(rc, 0)
            raw_out = buf.getvalue()
            self.assertNotIn("\u2014", raw_out)
            doc = json.loads(raw_out)
            self.assertEqual(doc["contract"], PRIVACY_AUDIT_CONTRACT)
            self.assertEqual(doc["tier"], "zero_trace_ram")
            self.assertEqual(doc["layers"]["at_rest_storage"]["status"], "PROTECTED_RAM_ONLY")
            self.assertEqual(len(doc["receipt_sha384"]), 96)


@unittest.skipUnless(webkit2_available(), "Requires WebKit2GTK 4.1")
class TestWebKit2HardeningAndLiveBrowser(unittest.TestCase):
    def test_webkit2_wdm_context_settings_and_petals_hardening(self) -> None:
        import gi

        gi.require_version("WebKit2", "4.1")
        from gi.repository import WebKit2

        tor_pol = BrowserPrivacyPolicy.for_tier(PrivacyTier.ENCRYPTED_TOR)
        ctx = WebKit2.WebContext.new_ephemeral()
        applied_ctx = apply_policy_to_web_context(ctx, WebKit2, tor_pol)
        self.assertTrue(applied_ctx["tls_errors_fail"])
        self.assertTrue(applied_ctx["itp_enabled"])
        self.assertEqual(applied_ctx["proxy_mode"], "CUSTOM")
        self.assertEqual(applied_ctx["webkit_proxy_uri"], "socks5://127.0.0.1:9050")

        wdm = ctx.get_website_data_manager()
        self.assertTrue(wdm.get_itp_enabled())
        self.assertEqual(wdm.get_tls_errors_policy(), WebKit2.TLSErrorsPolicy.FAIL)

        settings = WebKit2.Settings()
        applied_s = apply_policy_to_webview_settings(settings, tor_pol)
        self.assertFalse(applied_s["enable_webrtc"])
        self.assertFalse(applied_s["enable_dns_prefetching"])
        self.assertFalse(applied_s["enable_hyperlink_auditing"])
        self.assertFalse(applied_s["enable_webgl"])
        self.assertFalse(settings.get_enable_webrtc())
        self.assertFalse(settings.get_enable_webgl())
        self.assertIn("removeAttribute('ping')", JS_STRIP_HYPERLINK_PING)

        # HoneycombPetalManager propagates policy onto every Sister Petal context
        with tempfile.TemporaryDirectory() as td:
            mgr = HoneycombPetalManager(root=Path(td) / "petals", persistent=True, privacy_policy=tor_pol)
            p_ctx, p_mode = mgr.get_webkit_context(WebKit2, "mono")
            self.assertIn("encrypted_tor", p_mode)
            p_wdm = p_ctx.get_website_data_manager()
            self.assertTrue(p_wdm.get_itp_enabled())
            self.assertEqual(p_wdm.get_tls_errors_policy(), WebKit2.TLSErrorsPolicy.FAIL)

            # Switching to ZERO_TRACE_RAM forces fresh ephemeral context
            ram_pol = BrowserPrivacyPolicy.for_tier(PrivacyTier.ZERO_TRACE_RAM)
            mgr.set_privacy_policy(ram_pol, WebKit2)
            p_ctx2, p_mode2 = mgr.get_webkit_context(WebKit2, "sage")
            self.assertIn("ephemeral", p_mode2)
            self.assertTrue(p_ctx2.is_ephemeral())

    @unittest.skipUnless(
        os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"),
        "Requires live display for GTK3 browser launch tests",
    )
    def test_live_gtk_hardened_default_killswitch_and_zero_trace_disk_proof(self) -> None:
        import gi

        gi.require_version("Gtk", "3.0")
        from gi.repository import Gtk

        def _pump(sec: float = 0.25) -> None:
            end = time.time() + sec
            while time.time() < end:
                while Gtk.events_pending():
                    Gtk.main_iteration_do(False)
                time.sleep(0.015)

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            # 1. Default HARDENED launch
            sess1 = CausticSession(root / "sess1")
            prof1 = root / "prof1"
            win1 = open_gem_browser(
                sess1,
                initial_url=GEM_PRIVACY_URI,
                persistent_profile=True,
                enable_control_server=False,
                profile_dir=prof1,
            )
            try:
                _pump(0.4)
                self.assertEqual(win1.get_privacy_policy().tier, PrivacyTier.HARDENED)
                self.assertEqual(win1.privacy_shield_button.get_label(), "HARDENED")
                self.assertFalse(win1.webview.get_settings().get_enable_webrtc())
                self.assertFalse(win1.get_privacy_policy().enable_dns_prefetching)
                self.assertFalse(win1.get_privacy_policy().enable_hyperlink_auditing)
                self.assertEqual(len(win1.nav_bar.get_children()), 8)
                min_w, _ = win1.get_preferred_width()
                self.assertLessEqual(min_w, 650)
            finally:
                win1.destroy()
                _pump(0.15)
                sess1.close()

            # 2. ZERO_TRACE_RAM disk proof: 0 files created inside temp profile_dir!
            sess2 = CausticSession(root / "sess2")
            prof_ram = root / "prof_ram_must_stay_empty"
            win2 = open_gem_browser(
                sess2,
                initial_url="gem://home",
                persistent_profile=True,
                enable_control_server=False,
                privacy_tier="zero-trace",
                profile_dir=prof_ram,
            )
            try:
                _pump(0.35)
                self.assertEqual(win2.get_privacy_policy().tier, PrivacyTier.ZERO_TRACE_RAM)
                self.assertEqual(win2.privacy_shield_button.get_label(), "RAM-0TRACE")
                self.assertTrue(win2.webkit_context.is_ephemeral())
                self.assertFalse(prof_ram.exists(), f"ZERO_TRACE_RAM wrote disk files under {prof_ram}!")
            finally:
                win2.destroy()
                _pump(0.15)
                sess2.close()

            # 3. Fail-Closed Kill-Switch proof: closed proxy port blocks external URL with zero clearnet fallback!
            closed_port = _pick_closed_loopback_port()
            sess3 = CausticSession(root / "sess3")
            win3 = open_gem_browser(
                sess3,
                initial_url="https://example.com/",
                persistent_profile=False,
                enable_control_server=False,
                privacy_tier="encrypted-tor",
                proxy_uri=f"socks5h://127.0.0.1:{closed_port}",
            )
            try:
                _pump(0.4)
                self.assertEqual(win3.get_privacy_policy().tier, PrivacyTier.ENCRYPTED_TOR)
                self.assertEqual(win3.get_privacy_policy().badge_label, "PROXY-LOCKED")
                self.assertIn("Kill-Switch", win3.get_title() or "")
            finally:
                win3.destroy()
                _pump(0.15)
                sess3.close()


if __name__ == "__main__":
    unittest.main()
