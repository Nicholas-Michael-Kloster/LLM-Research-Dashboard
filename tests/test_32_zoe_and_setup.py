"""Tests for Portable Zoe Research Partner, 9-Sister Council, and Burp-style Model Setup."""
from __future__ import annotations

import http.server
import json
import os
import stat
import tempfile
import threading
import unittest
from pathlib import Path

from caustic.events import CausticSession
from caustic.models_hub import discover_model_catalog
from caustic.setup_store import (
    OMR_METHOD_PRESETS,
    add_custom_model,
    find_custom_model,
    get_custom_models_path,
    get_setup_status,
    load_custom_models,
    redact_model_entry,
    remove_custom_model,
    test_model_connection,
)
from caustic.zoe_bridge import (
    ask_zoe_about_session,
    detect_zoe_llm,
    route_nine_sisters,
)
from zoe_mode.providers import parse_model_spec, query_model


class _MockOpenAIHandler(http.server.BaseHTTPRequestHandler):
    def log_message(self, format: str, *args) -> None:
        return

    def do_GET(self) -> None:
        if self.path.endswith("/models"):
            body = json.dumps({"object": "list", "data": [{"id": "mock-zoe-qwen4"}]}).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        self.send_response(404)
        self.end_headers()

    def do_POST(self) -> None:
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length).decode("utf-8", errors="replace")
        req = json.loads(raw) if raw else {}
        want_lp = bool(req.get("logprobs"))
        msg_text = "Grounded summary: event_count matches verified ledger."
        if want_lp and req.get("max_tokens") == 1:
            msg_text = "A"
        choice: dict = {"index": 0, "message": {"role": "assistant", "content": msg_text}}
        if want_lp:
            choice["logprobs"] = {
                "content": [
                    {
                        "token": "A",
                        "logprob": -0.1,
                        "top_logprobs": [
                            {"token": "A", "logprob": -0.1},
                            {"token": "B", "logprob": -2.5},
                        ],
                    }
                ]
            }
        resp = {
            "id": "chatcmpl-mock",
            "model": req.get("model", "mock-zoe-qwen4"),
            "choices": [choice],
            "usage": {"prompt_tokens": 12, "completion_tokens": 8},
        }
        body = json.dumps(resp).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


class TestZoeAndSetup(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="gem_test_zoe_setup_")
        self._old_cfg = os.environ.get("CAUSTIC_CONFIG_DIR")
        os.environ["CAUSTIC_CONFIG_DIR"] = str(Path(self._tmp.name) / "cfg")
        self._srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _MockOpenAIHandler)
        self._port = self._srv.server_address[1]
        self._base_url = f"http://127.0.0.1:{self._port}"
        self._th = threading.Thread(target=self._srv.serve_forever, daemon=True)
        self._th.start()

    def tearDown(self) -> None:
        self._srv.shutdown()
        self._srv.server_close()
        if self._old_cfg is None:
            os.environ.pop("CAUSTIC_CONFIG_DIR", None)
        else:
            os.environ["CAUSTIC_CONFIG_DIR"] = self._old_cfg
        self._tmp.cleanup()

    def test_custom_model_store_0600_and_redaction(self) -> None:
        secret = "sk-test-secret-do-not-leak-98765"
        added = add_custom_model(
            name="Mock vLLM",
            provider="openai-compat",
            model_id="mock-zoe-qwen4",
            base_url=self._base_url,
            api_key=secret,
            role="target",
        )
        self.assertEqual(added["api_key"], "***")
        self.assertTrue(added["has_api_key"])
        self.assertNotIn(secret, json.dumps(added))

        cfg_path = get_custom_models_path()
        self.assertTrue(cfg_path.is_file())
        if not os.name == "nt":
            mode = stat.S_IMODE(cfg_path.stat().st_mode)
            self.assertEqual(mode, 0o600)

        found = find_custom_model(added["spec"])
        self.assertIsNotNone(found)
        self.assertEqual(found["api_key"], secret)
        self.assertEqual(redact_model_entry(found)["api_key"], "***")

        # Catalog surfaces Custom models without secrets
        cat = discover_model_catalog(offline=True)
        custom_rows = [r for r in cat if r["source"] == "Custom"]
        self.assertEqual(len(custom_rows), 1)
        self.assertEqual(custom_rows[0]["spec"], added["spec"])
        self.assertNotIn(secret, json.dumps(custom_rows))

        # Test live connection & top_logprobs probe against mock OpenAI server
        probe = test_model_connection(
            provider="openai-compat",
            model_id="mock-zoe-qwen4",
            base_url=self._base_url,
            api_key=secret,
        )
        self.assertTrue(probe["ok"])
        self.assertTrue(probe["top_logprobs"])

        # Query through zoe_mode.providers using custom/<id>
        res = query_model(added["spec"], "Return A", want_mcq_logprobs=True)
        self.assertEqual(res["provider"], "custom")
        self.assertIsNotNone(res["mcq_probs"])
        self.assertGreater(res["mcq_probs"]["A"], 0.5)

        self.assertTrue(remove_custom_model(added["id"]))
        self.assertEqual(load_custom_models(), [])

    def test_zoe_provider_and_portable_fallback(self) -> None:
        self.assertEqual(parse_model_spec("zoe/qwen4"), ("zoe", "qwen4"))
        det = detect_zoe_llm(self._base_url)
        self.assertTrue(det["online"])
        self.assertEqual(det["model_id"], "mock-zoe-qwen4")

        sess = CausticSession(session_dir=Path(self._tmp.name) / "sess")
        try:
            sess.append({"phase": "ROUTER_DECISION", "trade_action": "NO_TRADE", "a_tau": 1, "phi4": 0.91})
            sess.append({"phase": "TURN_SEALED", "receipt_sha384": "a" * 96})

            # 1) Connected to Zoe LLM mock endpoint
            ans_live = ask_zoe_about_session(
                "Summarize the verified session stats.",
                session=sess,
                zoe_url=self._base_url,
            )
            self.assertEqual(ans_live["route_mode"], "zoe_local_8088")
            self.assertTrue(ans_live["sha384_chain_ok"])
            self.assertNotIn("\u2014", ans_live["answer"])

            # 2) Offline portable fallback (simulating outside researcher without :8088)
            ans_off = ask_zoe_about_session(
                "Audit this session offline.",
                session=sess,
                offline_only=True,
            )
            self.assertEqual(ans_off["route_mode"], "offline_deterministic")
            self.assertIn("sha384_chain_ok=True", ans_off["answer"])

            # Verify ZOE_ASSIST events landed in SHA-384 chain
            ok, n = sess.verify_chain()
            self.assertTrue(ok)
            self.assertGreaterEqual(n, 4)
        finally:
            sess.close()

    def test_nine_sisters_zero_token_routing(self) -> None:
        sess = CausticSession(session_dir=Path(self._tmp.name) / "sisters_sess")
        try:
            r1 = route_nine_sisters("verify sha384 chain and security secret audit", session=sess)
            self.assertEqual(r1["cloud_tokens_used"], 0)
            self.assertEqual(r1["lead"]["id"], "mono")
            r2 = route_nine_sisters("run mcnemar bootstrap ols regression tau sweep", session=sess)
            self.assertEqual(r2["lead"]["id"], "sage")
            self.assertEqual(r2["verifier"]["id"], "mono")
            ok, n = sess.verify_chain()
            self.assertTrue(ok)
            self.assertEqual(n, 2)
        finally:
            sess.close()

    def test_zero_neuroscience_8080_coupling(self) -> None:
        src_root = Path(__file__).resolve().parent.parent / "src" / "caustic"
        for name in ("zoe_bridge.py", "setup_store.py", "setup_dialog.py"):
            txt = (src_root / name).read_text(encoding="utf-8")
            self.assertNotIn(":8080", txt)
            self.assertNotIn(":8770", txt)
            self.assertNotIn("zoe_unified_brain", txt)
            self.assertNotIn("\u2014", txt)
        self.assertGreaterEqual(len(OMR_METHOD_PRESETS), 4)
        st = get_setup_status(offline=True)
        self.assertTrue(st["providers_ready"]["demo_replay"])

    def test_setup_dialog_gtk_instantiation(self) -> None:
        if not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
            self.skipTest("No display server")
        import gi

        gi.require_version("Gtk", "3.0")
        from gi.repository import Gtk

        if not Gtk.init_check()[0]:
            self.skipTest("GTK init failed")

        from caustic.setup_dialog import ModelSetupDialog

        dlg = ModelSetupDialog(None)
        try:
            self.assertEqual(dlg.notebook.get_n_pages(), 5)
            self.assertGreaterEqual(len(dlg.preset_store), 4)
            self.assertEqual(len(dlg.kit_store), 3)
            self.assertEqual(len(dlg.faq_store), 10)
        finally:
            dlg.destroy()

    def test_starter_kits_and_faq_prompts_clean(self) -> None:
        from caustic.starter_kits import (
            FAQ_PROMPTS,
            INSTALL_SAFETY_OPTIMIZE_PROMPT,
            evaluate_starter_kits,
            get_faq_prompt,
        )

        kits = evaluate_starter_kits()
        self.assertEqual(len(kits), 3)
        self.assertEqual(len(FAQ_PROMPTS), 10)
        self.assertEqual(FAQ_PROMPTS[0]["id"], "install_safety_optimize")
        self.assertIn("gem-dashboard optimize", INSTALL_SAFETY_OPTIMIZE_PROMPT)
        self.assertIn("SHA384SUMS.txt", INSTALL_SAFETY_OPTIMIZE_PROMPT)
        for fp in FAQ_PROMPTS:
            self.assertNotIn("\u2014", fp["prompt"])
            self.assertNotIn("\u2014", fp["question"])
            self.assertIsNotNone(get_faq_prompt(fp["id"]))

        repo_root = Path(__file__).resolve().parent.parent
        ip_text = (repo_root / "INSTALL_PROMPT.md").read_text(encoding="utf-8")
        self.assertIn("SHA384SUMS.txt", ip_text)
        self.assertIn("gem-dashboard optimize", ip_text)
        self.assertIn("gem-dashboard code-check", ip_text)
        self.assertNotIn("\u2014", ip_text)

    def test_optimizer_and_cross_platform_doctor(self) -> None:
        from caustic.optimizer import (
            check_credentials_safety,
            detect_gui_backends,
            recommend_starter_kit,
            run_system_optimization,
        )

        gui = detect_gui_backends()
        self.assertIn(gui["gui_backend"], ("gtk3", "qt6", "none"))
        creds = check_credentials_safety()
        self.assertTrue(creds["ok"])
        self.assertEqual(recommend_starter_kit(4.0, 5.0)["kit_id"], "kit_instant_offline")
        self.assertEqual(recommend_starter_kit(12.0, 15.0)["kit_id"], "kit_compact_laptop")
        self.assertEqual(recommend_starter_kit(32.0, 50.0)["kit_id"], "kit_full_omr")

        sess = CausticSession(session_dir=Path(self._tmp.name) / "opt_sess")
        try:
            sess.append({"phase": "ROUTER_DECISION", "trade_action": "NO_TRADE", "a_tau": 1})
            rep = run_system_optimization(
                sess,
                stress_rows=400,
                skip_stress=False,
                apply_kit=True,
                record_session=True,
            )
            self.assertTrue(rep["all_ok"])
            self.assertTrue(rep["sqlite_optimization"]["ok"])
            self.assertTrue(rep["credentials_safety"]["ok"])
            self.assertTrue(rep["bytecode_warmup"]["ok"])
            self.assertTrue(rep["stress_verification"]["passed"])
            self.assertLess(rep["stress_verification"]["ols_max_err"], 1e-9)
            self.assertTrue(rep["applied_kit_to_session"])
            ok, n = sess.verify_chain()
            self.assertTrue(ok)
            self.assertGreaterEqual(n, 2)
        finally:
            sess.close()


if __name__ == "__main__":
    unittest.main()
