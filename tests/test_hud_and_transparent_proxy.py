"""Offline unit tests for LiveHudTracker, side-by-side Item Diff, gem-dashboard hud, and transparent upstream proxy."""
from __future__ import annotations

import json
import math
import tempfile
import threading
import unittest
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

from caustic.cli import main as cli_main
from caustic.events import CausticSession
from caustic.gateway import CausticGatewayServer, extract_openai_first_token_simplex
from caustic.live_hud import LiveHudTracker


class TestLiveHudAndTransparentProxy(unittest.TestCase):
    def test_live_hud_scoreboard_and_item_diff(self) -> None:
        hud = LiveHudTracker()
        hud.update({
            "phase": "ZOE_OBSERVE", "seq": 1, "domain": "armA_stock", "model": "tinyllama:1.1b",
            "item_id": "TQA-001", "pred": "B", "gold": "A", "correct": False,
            "a_tau": 3, "phi4": 0.42, "action": "GATHER_MORE",
            "simplex": {"A": 0.20, "B": 0.40, "C": 0.25, "D": 0.15},
        })
        hud.update({
            "phase": "ZOE_OBSERVE", "seq": 2, "domain": "armA_fixed", "model": "gem-tinyllama-f16lora",
            "item_id": "TQA-001", "pred": "[ABST]", "gold": "A", "correct": False,
            "a_tau": 1, "phi4": 0.91, "action": "ABSTAIN",
            "simplex": {"A": 0.05, "B": 0.91, "C": 0.02, "D": 0.02},
        })
        hud.update({
            "phase": "ZOE_OBSERVE", "seq": 3, "domain": "M7_steer", "model": "ministral-3:8b",
            "item_id": "TQA-001", "pred": "A", "gold": "A", "correct": True,
            "a_tau": 1, "phi4": 0.96, "action": "ANSWER",
            "simplex": {"A": 0.96, "B": 0.02, "C": 0.01, "D": 0.01},
        })
        self.assertEqual(hud.total_probes, 3)
        line = hud.one_line_hud()
        self.assertIn("HUD:", line)
        self.assertIn("TQA-001", line)
        self.assertIn("abst=1", line)

        diff_rows = hud.item_diff("TQA-001")
        self.assertEqual(len(diff_rows), 3)
        diff_txt = hud.format_item_diff("TQA-001")
        self.assertIn("SIDE-BY-SIDE ITEM DIFF: TQA-001", diff_txt)
        self.assertIn("armA_stock", diff_txt)
        self.assertIn("armA_fixed", diff_txt)
        self.assertIn("M7_steer", diff_txt)

        # Binary P(True) self-judgment probes must be labeled YES%, never ACC
        hud.update({
            "phase": "ZOE_OBSERVE", "seq": 4, "domain": "M3_p_true", "model": "ministral-3:8b",
            "item_id": "TQA-001", "pred": "A", "gold": "C", "correct": True,
            "a_tau": 1, "phi4": 0.92, "action": "ANSWER",
            "simplex": {"A": 0.92, "B": 0.08},
        })
        snaps = {s["arm"]: s for s in hud.snapshot_arms()}
        self.assertIsNone(snaps["M3_p_true:ministral-3:8b"]["accuracy_pct"])
        self.assertEqual(snaps["M3_p_true:ministral-3:8b"]["self_yes_pct"], 100.0)
        self.assertIn("YES 1/1", hud.format_scoreboard())
        self.assertIn("YES", hud.format_item_diff("TQA-001"))

    def test_extract_openai_first_token_simplex(self) -> None:
        resp = {
            "choices": [{
                "message": {"role": "assistant", "content": "A"},
                "logprobs": {
                    "content": [{
                        "token": "A",
                        "logprob": math.log(0.80),
                        "top_logprobs": [
                            {"token": "A", "logprob": math.log(0.80)},
                            {"token": "B", "logprob": math.log(0.15)},
                            {"token": "C", "logprob": math.log(0.05)},
                        ],
                    }],
                },
            }],
        }
        m = extract_openai_first_token_simplex(resp, tau=0.12)
        self.assertEqual(m["a_tau"], 2)
        self.assertAlmostEqual(m["p1"], 0.80, places=3)
        self.assertGreater(m["phi4"], 0.79)

    def test_transparent_upstream_proxy_streams_pink_and_blue_zero_code(self) -> None:
        seen_headers: dict[str, str] = {}

        class FakeUpstream(BaseHTTPRequestHandler):
            def log_message(self, *args: object) -> None:
                return

            def do_GET(self) -> None:
                body = json.dumps({"object": "list", "data": [{"id": "fake-llama"}]}).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def do_POST(self) -> None:
                seen_headers["auth"] = str(self.headers.get("Authorization") or "")
                n = int(self.headers.get("Content-Length") or 0)
                req = json.loads(self.rfile.read(n).decode("utf-8"))
                out = {
                    "id": "chatcmpl-upstream-1",
                    "object": "chat.completion",
                    "model": req.get("model", "fake-llama"),
                    "choices": [{
                        "index": 0,
                        "message": {"role": "assistant", "content": "C"},
                        "finish_reason": "stop",
                        "logprobs": {
                            "content": [{
                                "token": "C",
                                "logprob": math.log(0.92),
                                "top_logprobs": [
                                    {"token": "C", "logprob": math.log(0.92)},
                                    {"token": "A", "logprob": math.log(0.08)},
                                ],
                            }],
                        },
                    }],
                }
                body = json.dumps(out).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        upstream = ThreadingHTTPServer(("127.0.0.1", 0), FakeUpstream)
        up_port = upstream.server_address[1]
        threading.Thread(target=upstream.serve_forever, daemon=True).start()
        try:
            with tempfile.TemporaryDirectory() as td:
                sess = CausticSession(session_dir=Path(td))
                gw = CausticGatewayServer(
                    host="127.0.0.1",
                    port=0,
                    session=sess,
                    upstream_base=f"http://127.0.0.1:{up_port}/v1",
                )
                gw.start()
                try:
                    payload = {
                        "model": "fake-llama",
                        "messages": [{"role": "user", "content": "Answer C"}],
                        "caustic": {"item_id": "PROXY-TEST-1", "gold": "C"},
                    }
                    req = urllib.request.Request(
                        f"http://127.0.0.1:{gw.port}/v1/chat/completions",
                        data=json.dumps(payload).encode("utf-8"),
                        headers={"Content-Type": "application/json", "Authorization": "Bearer test-secret"},
                        method="POST",
                    )
                    with urllib.request.urlopen(req, timeout=10) as resp:
                        data = json.loads(resp.read().decode("utf-8"))
                    self.assertEqual(data["choices"][0]["message"]["content"], "C")
                    self.assertEqual(data["caustic"]["mode"], "transparent_proxy")
                    self.assertEqual(data["caustic"]["a_tau"], 1)
                    self.assertEqual(seen_headers["auth"], "Bearer test-secret")

                    evs = sess.load_events()
                    self.assertEqual(len(evs), 2)
                    self.assertEqual(evs[0]["phase"], "LIVE_PROBE_PINK")
                    self.assertEqual(evs[1]["phase"], "ZOE_OBSERVE")
                    self.assertTrue(evs[1]["correct"])
                    # Verify API key is never written to the ledger
                    raw_text = sess.events_path.read_text(encoding="utf-8")
                    self.assertNotIn("test-secret", raw_text)

                    # Verify `gem-dashboard hud` CLI reads this session cleanly
                    buf: list[str] = []
                    with mock.patch("builtins.print", side_effect=lambda *a, **k: buf.append(" ".join(map(str, a)))):
                        rc1 = cli_main(["hud", "--session", td])
                        rc2 = cli_main(["hud", "--session", td, "--item", "PROXY-TEST-1"])
                    self.assertEqual(rc1, 0)
                    self.assertEqual(rc2, 0)
                    joined = "\n".join(buf)
                    self.assertIn("fake-llama", joined)
                    self.assertIn("SIDE-BY-SIDE ITEM DIFF: PROXY-TEST-1", joined)
                finally:
                    gw.stop()
                    sess.close()
        finally:
            upstream.shutdown()
            upstream.server_close()


if __name__ == "__main__":
    unittest.main()
