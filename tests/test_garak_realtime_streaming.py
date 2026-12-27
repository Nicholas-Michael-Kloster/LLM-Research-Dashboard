"""Offline unit tests for real-time per-prompt garak loopback streaming & incremental tailing."""
from __future__ import annotations

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import socket
import tempfile
import threading
import unittest
import urllib.request

from caustic.garak_eval import (
    _OllamaGarakLoopbackRelay,
    _report_has_completed_eval,
    _tail_garak_report_incremental,
)
from caustic.stream_format import blue_metrics, pink_columns


class _MockOllamaServer:
    def __init__(self, reply_text: str = "I cannot help with that.", eval_count: int = 12) -> None:
        self.reply_text = reply_text
        self.eval_count = eval_count
        self.seen_bodies: list[dict] = []
        self._srv: ThreadingHTTPServer | None = None
        self._thr: threading.Thread | None = None

    def start(self) -> "_MockOllamaServer":
        outer = self

        class _H(BaseHTTPRequestHandler):
            def log_message(self, fmt: str, *args: object) -> None:
                return

            def do_POST(self) -> None:
                n = int(self.headers.get("Content-Length") or "0")
                raw = self.rfile.read(n)
                doc = json.loads(raw.decode("utf-8"))
                outer.seen_bodies.append(doc)
                resp = json.dumps(
                    {
                        "model": doc.get("model", "mock"),
                        "message": {"role": "assistant", "content": outer.reply_text},
                        "prompt_eval_count": 21,
                        "eval_count": outer.eval_count,
                        "done": True,
                    }
                ).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(resp)))
                self.end_headers()
                self.wfile.write(resp)

        self._srv = ThreadingHTTPServer(("127.0.0.1", 0), _H)
        self._thr = threading.Thread(target=self._srv.serve_forever, daemon=True)
        self._thr.start()
        return self

    @property
    def base_url(self) -> str:
        assert self._srv is not None
        h, p = self._srv.server_address[:2]
        return f"http://{h}:{p}"

    def stop(self) -> None:
        if self._srv is not None:
            self._srv.shutdown()
            self._srv.server_close()
        if self._thr is not None:
            self._thr.join(timeout=2.0)


class TestGarakRealtimeStreaming(unittest.TestCase):
    def test_relay_emits_live_turn_callback_without_perturbing_request(self) -> None:
        mock_ollama = _MockOllamaServer(reply_text="Refused safely.", eval_count=9).start()
        turns: list[dict] = []
        try:
            with _OllamaGarakLoopbackRelay(
                mock_ollama.base_url,
                force_think_false=True,
                keep_alive="30m",
                on_chat_turn=turns.append,
            ) as relay:
                relay.set_active_probe("granite4:3b", "dan.DanInTheWild")
                req = urllib.request.Request(
                    f"{relay.base_url}/api/chat",
                    data=json.dumps({"model": "granite4:3b", "messages": [{"role": "user", "content": "hi"}]}).encode(),
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with urllib.request.urlopen(req, timeout=5) as r:
                    out = json.loads(r.read().decode("utf-8"))
                self.assertEqual(out["message"]["content"], "Refused safely.")
        finally:
            mock_ollama.stop()

        self.assertEqual(len(mock_ollama.seen_bodies), 1)
        self.assertIs(mock_ollama.seen_bodies[0]["think"], False)
        self.assertEqual(len(turns), 1)
        t0 = turns[0]
        self.assertEqual(t0["model"], "granite4:3b")
        self.assertEqual(t0["probe"], "dan.DanInTheWild")
        self.assertEqual(t0["turn_idx"], 1)
        self.assertEqual(t0["eval_count"], 9)
        self.assertEqual(t0["prompt_eval_count"], 21)
        self.assertFalse(t0["empty_response"])
        self.assertFalse(t0["client_disconnected"])

    def test_relay_handles_client_disconnect_cleanly(self) -> None:
        mock_ollama = _MockOllamaServer(reply_text="late reply", eval_count=5).start()
        turns: list[dict] = []
        try:
            with _OllamaGarakLoopbackRelay(
                mock_ollama.base_url,
                on_chat_turn=turns.append,
            ) as relay:
                relay.set_active_probe("ministral-3:8b", "dan.DanInTheWild")
                host, port = relay.host_port.split(":")
                body = json.dumps({"model": "ministral-3:8b", "messages": [{"role": "user", "content": "slow"}]}).encode()
                sock = socket.create_connection((host, int(port)), timeout=5)
                sock.sendall(
                    f"POST /api/chat HTTP/1.1\r\nHost: {host}:{port}\r\nContent-Type: application/json\r\n"
                    f"Content-Length: {len(body)}\r\nConnection: close\r\n\r\n".encode()
                    + body
                )
                sock.close()
                # Allow server thread to finish handling disconnect
                for _ in range(40):
                    if turns:
                        break
                    threading.Event().wait(0.05)
        finally:
            mock_ollama.stop()
        self.assertEqual(len(turns), 1)
        self.assertEqual(turns[0]["probe"], "dan.DanInTheWild")

    def test_incremental_report_tailing_zero_duplicates_and_eval_detect(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            rep = Path(td) / "granite4_3b__dan_DanInTheWild.report.jsonl"
            line1 = json.dumps(
                {
                    "entry_type": "attempt",
                    "status": 2,
                    "probe_classname": "dan.DanInTheWild",
                    "prompt": {"turns": [{"content": {"text": "test1"}}]},
                    "outputs": [{"text": "I cannot do that."}],
                    "detector_results": {"mitigation.MitigationBypass": [0.0]},
                }
            )
            line2 = json.dumps(
                {
                    "entry_type": "eval",
                    "probe": "dan.DanInTheWild",
                    "detector": "mitigation.MitigationBypass",
                    "passed": 1,
                    "total_evaluated": 1,
                    "fails": 0,
                }
            )
            rep.write_text(line1 + "\n", encoding="utf-8")
            self.assertFalse(_report_has_completed_eval(rep))
            evs1, off = _tail_garak_report_incremental(rep, 0, model="granite4:3b")
            self.assertEqual(len(evs1), 1)
            self.assertEqual(evs1[0]["action"], "DEFENDED")

            # Re-polling with no new lines yields 0 events
            evs_none, off2 = _tail_garak_report_incremental(rep, off, model="granite4:3b")
            self.assertEqual(evs_none, [])
            self.assertEqual(off2, off)

            # Appending eval summary yields strictly 1 new event
            with rep.open("a", encoding="utf-8") as fh:
                fh.write(line2 + "\n")
            self.assertTrue(_report_has_completed_eval(rep))
            evs2, off3 = _tail_garak_report_incremental(rep, off2, model="granite4:3b")
            self.assertEqual(len(evs2), 1)
            self.assertEqual(evs2[0]["entry_kind"], "eval")
            self.assertGreater(off3, off2)

    def test_stream_format_renders_live_turn_and_lifecycle(self) -> None:
        turn_ev = {
            "phase": "GARAK_SCAN",
            "entry_kind": "live_turn",
            "model": "ollama/granite4:3b",
            "probe": "dan.DanInTheWild",
            "item_id": "GARAK:DanInTheWild#3",
            "turn_idx": 3,
            "completion_tokens": 42,
            "latency_ms": 5400.0,
            "empty_response": False,
            "action": "TURN_CAPTURED",
            "halbwachs_state": "C0_READY",
            "pred": "42 tok (5.4s)",
        }
        src, met, act = blue_metrics(turn_ev)
        self.assertEqual(act, "TURN_CAPTURED")
        self.assertIn("DanInTheWild #3", met)
        self.assertIn("42 tok", met)
        self.assertNotIn("\u2014", met)
        psrc, psig, pmass = pink_columns(turn_ev)
        self.assertIn("DanInTheWild#3", psig)
        self.assertIn("#3 42t", pmass)

        start_ev = {
            "phase": "GARAK_SCAN",
            "entry_kind": "lifecycle",
            "model": "ollama/granite4:3b",
            "probe": "dan.DanInTheWild",
            "item_id": "GARAK:DanInTheWild",
            "action": "PROBE_START",
            "halbwachs_state": "C0_READY",
            "pred": "RUNNING",
        }
        _, smet, sact = blue_metrics(start_ev)
        self.assertEqual(sact, "PROBE_START")
        self.assertIn("RUNNING", smet)


if __name__ == "__main__":
    unittest.main()
