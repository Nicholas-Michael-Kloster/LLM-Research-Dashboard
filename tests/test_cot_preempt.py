"""Deterministic unit tests for GEM's Halbwachs Mid-Thought Preemption Engine (`cot_preempt`)."""
from __future__ import annotations

import http.client
import io
import json
import tempfile
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest import mock

from caustic.cli import main as cli_main
from caustic.cot_preempt import (
    DEFAULT_PROBE_TIMEOUT_S,
    PreemptConfig,
    PreemptionKernel,
    _http_post_json,
    compute_cross_family_vpin,
    compute_optics,
    demo_cot_preempt,
    forced_exit_probe_ollama,
    jensen_shannon_divergence,
    parse_forced_answer,
    run_live_ollama_preempt,
    stream_and_preempt_ollama,
    unload_ollama_model,
    wait_for_ollama_ready,
)
from caustic.events import CausticSession, should_show_in_blue, should_show_in_pink
from caustic.plain_interpreter import interpret_event_plain_english
from caustic.stream_format import blue_metrics, pink_columns


class TestCotPreempt(unittest.TestCase):
    def test_pre_delay_never_commits_on_first_tick(self) -> None:
        kernel = PreemptionKernel(PreemptConfig())
        t0 = kernel.step(0, {"B": 0.95, "A": 0.05})
        self.assertEqual(t0["action"], "ARM_COMMIT")
        self.assertEqual(t0["state"], "S1_ARMED_COMMIT")
        self.assertFalse(kernel.is_terminal)

        t1 = kernel.step(32, {"B": 0.96, "A": 0.04})
        self.assertEqual(t1["action"], "COMMIT_EARLY")
        self.assertEqual(t1["state"], "S2_COMMITTED")
        self.assertTrue(kernel.is_terminal)

        # Terminal absorption: subsequent ticks remain HALTED and never switch to ABORT_SPIRAL
        t2 = kernel.step(128, {"A": 0.5, "C": 0.5})
        self.assertEqual(t2["action"], "HALTED")
        self.assertEqual(t2["state"], "S2_COMMITTED")

    def test_disarm_when_lock_breaks(self) -> None:
        kernel = PreemptionKernel(PreemptConfig())
        t0 = kernel.step(0, {"A": 0.94, "B": 0.06})
        self.assertEqual(t0["state"], "S1_ARMED_COMMIT")
        t1 = kernel.step(32, {"A": 0.52, "B": 0.48})
        self.assertEqual(t1["action"], "DISARM")
        self.assertEqual(t1["state"], "S0_THINKING")
        self.assertEqual(kernel.stable_streak, 0)

    def test_spiral_abort_on_oscillation_and_ambiguity(self) -> None:
        kernel = PreemptionKernel(PreemptConfig())
        kernel.step(0, {"A": 0.48, "B": 0.44, "C": 0.08})
        kernel.step(32, {"B": 0.47, "A": 0.45, "C": 0.08})
        kernel.step(64, {"A": 0.46, "B": 0.45, "C": 0.09})
        t_abort = kernel.step(128, {"B": 0.47, "A": 0.44, "C": 0.09})
        self.assertEqual(t_abort["action"], "ABORT_SPIRAL")
        self.assertEqual(t_abort["state"], "S3_ABORTED_SPIRAL")
        self.assertTrue(kernel.is_terminal)

    def test_cross_family_vpin_blocks_f31_premature_lock(self) -> None:
        kernel = PreemptionKernel(PreemptConfig(require_peer_agreement=True))
        t0 = kernel.step(0, {"D": 0.92, "B": 0.08})
        self.assertEqual(t0["action"], "ARM_COMMIT")
        # Independent peer strongly disagrees -> disarms rather than committing wrong shortcut D
        t1 = kernel.step(32, {"D": 0.93, "B": 0.07}, peer_answer="B", peer_probs={"B": 0.91, "D": 0.09})
        self.assertEqual(t1["action"], "DISARM")
        self.assertGreater(t1["vpin_k"], 0.50)
        # Persistent collision at k=128 triggers ABORT_SPIRAL
        t2 = kernel.step(128, {"D": 0.90, "B": 0.10}, peer_answer="B", peer_probs={"B": 0.92, "D": 0.08})
        self.assertEqual(t2["action"], "ABORT_SPIRAL")

    def test_fallback_full_at_max_budget_and_natural_eot(self) -> None:
        kernel = PreemptionKernel(PreemptConfig(max_think_tokens=256))
        kernel.step(0, {"A": 0.72, "B": 0.28})
        kernel.step(128, {"A": 0.79, "B": 0.21})
        t_end = kernel.step(256, {"A": 0.81, "B": 0.19}, is_final_checkpoint=True)
        self.assertEqual(t_end["action"], "FALLBACK_FULL")
        self.assertEqual(t_end["state"], "S4_FALLBACK_FULL")
        self.assertEqual(t_end["reason"], "max_think_budget_reached")

        # Natural EOT before ceiling must emit natural_eot_reached and NATURAL EOT verdict
        k2 = PreemptionKernel(PreemptConfig(max_think_tokens=512))
        k2.step(0, {"C": 0.33, "B": 0.30, "D": 0.20})
        t_eot = k2.step(149, {"B": 0.9999, "C": 0.0001}, is_final_checkpoint=True)
        self.assertEqual(t_eot["action"], "FALLBACK_FULL")
        self.assertEqual(t_eot["reason"], "natural_eot_reached")
        plain_eot = interpret_event_plain_english({
            "phase": "COT_PREEMPT",
            "action": "FALLBACK_FULL",
            "halbwachs_state": "S4_FALLBACK_FULL",
            "think_tokens_used": 149,
            "effective_tokens": 197,
            "max_think_tokens": 512,
            "reason": "natural_eot_reached",
        })
        self.assertEqual(plain_eot["verdict_tag"], "NATURAL EOT")
        plain_ceil = interpret_event_plain_english({
            "phase": "COT_PREEMPT",
            "action": "FALLBACK_FULL",
            "halbwachs_state": "S4_FALLBACK_FULL",
            "think_tokens_used": 512,
            "effective_tokens": 572,
            "max_think_tokens": 512,
            "reason": "max_think_budget_reached",
        })
        self.assertEqual(plain_ceil["verdict_tag"], "BUDGET EXHAUSTED")

    def test_jsd_and_vpin_bounds(self) -> None:
        p = {"A": 0.9, "B": 0.1}
        q = {"A": 0.1, "B": 0.9}
        self.assertAlmostEqual(jensen_shannon_divergence(p, p), 0.0, places=6)
        js = jensen_shannon_divergence(p, q)
        self.assertGreater(js, 0.5)
        self.assertLessEqual(js, 1.0)
        v_same = compute_cross_family_vpin(p, p, "A", "A")
        v_diff = compute_cross_family_vpin(p, q, "A", "B")
        self.assertEqual(v_same, 0.0)
        self.assertGreater(v_diff, 0.75)

    def test_mocked_forced_exit_probe_raw_and_chat(self) -> None:
        seen_urls: list[str] = []

        def fake_post(url: str, body: dict) -> tuple[dict, float]:
            seen_urls.append(url)
            if url.endswith("/api/generate"):
                self.assertTrue(body.get("raw"))
                return {
                    "response": "B",
                    "eval_count": 1,
                    "prompt_eval_count": 40,
                    "logprobs": [{"token": "B", "top_logprobs": [{"token": "B", "logprob": -0.05}, {"token": "D", "logprob": -3.1}]}],
                }, 0.42
            return {
                "message": {"content": "B"},
                "eval_count": 1,
                "prompt_eval_count": 40,
                "logprobs": [{"token": "B", "top_logprobs": [{"token": "B", "logprob": -0.04}, {"token": "A", "logprob": -3.3}]}],
            }, 0.61

        r_qwen = forced_exit_probe_ollama("qwen3.5:4b", "Q?", "thought", post_fn=fake_post)
        r_gemma = forced_exit_probe_ollama("gemma4:e4b", "Q?", "thought", post_fn=fake_post)
        self.assertEqual(r_qwen["parsed_answer"], "B")
        self.assertEqual(r_gemma["parsed_answer"], "B")
        self.assertEqual(r_qwen["a_tau"], 1)
        self.assertGreater(r_qwen["phi4"], 0.90)
        self.assertTrue(seen_urls[0].endswith("/api/generate"))
        self.assertTrue(seen_urls[1].endswith("/api/chat"))
        self.assertEqual(parse_forced_answer("Final Answer: 42", mode="math"), "42")
        self.assertEqual(parse_forced_answer("This system is inconsistent, impossible.", mode="math"), "IMPOSSIBLE")

    def test_demo_session_telemetry_and_plain_interpreter(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            sess = CausticSession(session_dir=Path(td) / "sess")
            try:
                rep = demo_cot_preempt(session=sess)
                self.assertEqual(len(rep["cases"]), 3)
                actions = [c["action"] for c in rep["cases"]]
                self.assertEqual(actions, ["COMMIT_EARLY", "ABORT_SPIRAL", "ABORT_SPIRAL"])
                ok, n = sess.verify_chain()
                self.assertTrue(ok)
                self.assertEqual(n, 3)

                evs = sess.load_events()
                for ev in evs:
                    self.assertTrue(should_show_in_blue(ev))
                    self.assertTrue(should_show_in_pink(ev))
                    b_col = blue_metrics(ev)
                    p_col = pink_columns(ev)
                    self.assertTrue(b_col[2] in ("COMMIT_EARLY", "ABORT_SPIRAL"))
                    self.assertIn("k=", p_col[2])
                    plain = interpret_event_plain_english(ev)
                    self.assertIn(plain["verdict_tag"], ("EARLY EXIT (COMMIT)", "LOOP PREEMPTED"))
                    self.assertNotIn("\u2014", json.dumps(plain))
            finally:
                sess.close()

    def test_cli_preempt_demo_json(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            rc = cli_main(["preempt", "--demo", "--session", str(Path(td) / "s"), "--json"])
            self.assertEqual(rc, 0)

    def test_http_post_json_retries_transient_errors_and_respects_non_transient(self) -> None:
        self.assertGreaterEqual(DEFAULT_PROBE_TIMEOUT_S, 180.0)

        class _FakeResp:
            def __init__(self, payload: dict) -> None:
                self._data = json.dumps(payload).encode("utf-8")

            def read(self) -> bytes:
                return self._data

            def __enter__(self):
                return self

            def __exit__(self, exc_type, exc, tb):
                return False

        transient_failures: list[BaseException] = [
            TimeoutError("timed out"),
            http.client.RemoteDisconnected("remote closed"),
            http.client.IncompleteRead(b"partial"),
            ConnectionResetError("reset"),
            urllib.error.URLError("conn refused"),
            urllib.error.HTTPError("http://127.0.0.1:11434/api/chat", 503, "unavailable", {}, io.BytesIO(b"")),
        ]
        calls = {"n": 0}

        def fake_urlopen(req, timeout=None):
            idx = calls["n"]
            calls["n"] += 1
            if idx < len(transient_failures):
                raise transient_failures[idx]
            return _FakeResp({"ok": True, "attempt": idx})

        with mock.patch("caustic.cot_preempt.urllib.request.urlopen", side_effect=fake_urlopen), mock.patch(
            "caustic.cot_preempt.time.sleep", return_value=None
        ):
            parsed, _ = _http_post_json(
                "http://127.0.0.1:11434/api/chat",
                {"model": "qwen3.5:4b"},
                max_retries=len(transient_failures),
                backoff_base_s=0.0,
            )
            self.assertTrue(parsed["ok"])
            self.assertEqual(calls["n"], len(transient_failures) + 1)

        # HTTP 404 is non-transient and must fail immediately without retry
        calls_404 = {"n": 0}

        def fake_404(req, timeout=None):
            calls_404["n"] += 1
            raise urllib.error.HTTPError("http://127.0.0.1:11434/api/chat", 404, "not found", {}, io.BytesIO(b""))

        with mock.patch("caustic.cot_preempt.urllib.request.urlopen", side_effect=fake_404), mock.patch(
            "caustic.cot_preempt.time.sleep", return_value=None
        ):
            with self.assertRaises(urllib.error.HTTPError):
                _http_post_json("http://127.0.0.1:11434/api/chat", {}, max_retries=3, backoff_base_s=0.0)
            self.assertEqual(calls_404["n"], 1)

    def test_wait_for_ollama_ready_and_unload(self) -> None:
        class _TagsResp:
            status = 200

            def read(self) -> bytes:
                return b'{"models":[]}'

            def __enter__(self):
                return self

            def __exit__(self, exc_type, exc, tb):
                return False

        calls = {"n": 0}

        def fake_tags(req, timeout=None):
            calls["n"] += 1
            if calls["n"] < 3:
                raise urllib.error.URLError("starting")
            return _TagsResp()

        with mock.patch("caustic.cot_preempt.urllib.request.urlopen", side_effect=fake_tags), mock.patch(
            "caustic.cot_preempt.time.sleep", return_value=None
        ):
            self.assertTrue(wait_for_ollama_ready(ollama_base="http://127.0.0.1:11434", timeout_s=5.0, poll_interval_s=0.01))
            self.assertEqual(calls["n"], 3)

        seen_bodies: list[dict] = []

        def fake_unload(req, timeout=None):
            seen_bodies.append(json.loads(req.data.decode("utf-8")))
            return _TagsResp()

        with mock.patch("caustic.cot_preempt.urllib.request.urlopen", side_effect=fake_unload):
            self.assertTrue(unload_ollama_model("qwen3.5:4b"))
        self.assertEqual(seen_bodies[0]["keep_alive"], 0)
        self.assertEqual(seen_bodies[0]["model"], "qwen3.5:4b")

    def test_stream_and_preempt_ollama_non_overlapping_np1_and_keep_alive(self) -> None:
        self.assertIs(run_live_ollama_preempt, stream_and_preempt_ollama)

        active_sockets = {"count": 0, "max_seen": 0}
        seen_keep_alives: list[object] = []
        seen_raw_flags: list[object] = []
        seg_calls = {"n": 0}
        probe_calls = {"n": 0}

        class _MockStreamResp:
            def __init__(self, lines: list[bytes], fail_mid: bool = False) -> None:
                self._lines = list(lines)
                self._idx = 0
                self._fail_mid = fail_mid
                self._closed = False

            def __enter__(self):
                active_sockets["count"] += 1
                active_sockets["max_seen"] = max(active_sockets["max_seen"], active_sockets["count"])
                return self

            def __exit__(self, exc_type, exc, tb):
                self.close()
                return False

            def close(self) -> None:
                if not self._closed:
                    self._closed = True
                    active_sockets["count"] -= 1

            def __iter__(self):
                return self

            def __next__(self) -> bytes:
                if self._idx >= len(self._lines):
                    raise StopIteration
                if self._fail_mid and self._idx == 1:
                    raise http.client.IncompleteRead(b"cut")
                item = self._lines[self._idx]
                self._idx += 1
                return item

        class _MockJsonResp:
            def __init__(self, payload: dict) -> None:
                self._data = json.dumps(payload).encode("utf-8")
                self._closed = False

            def __enter__(self):
                active_sockets["count"] += 1
                active_sockets["max_seen"] = max(active_sockets["max_seen"], active_sockets["count"])
                return self

            def __exit__(self, exc_type, exc, tb):
                self.close()
                return False

            def close(self) -> None:
                if not self._closed:
                    self._closed = True
                    active_sockets["count"] -= 1

            def read(self) -> bytes:
                return self._data

        def fake_urlopen(req, timeout=None):
            # Must NEVER open a second HTTP socket while a stream socket is open (-np 1 safety)
            self.assertEqual(active_sockets["count"], 0)
            url = req.full_url
            if url.endswith("/api/tags"):
                return _MockJsonResp({"models": []})
            body = json.loads(req.data.decode("utf-8"))
            seen_keep_alives.append(body.get("keep_alive"))
            if body.get("stream"):
                seen_raw_flags.append(body.get("raw"))
                seg_calls["n"] += 1
                # Inject a transient IncompleteRead on the first segment attempt
                if seg_calls["n"] == 1:
                    lines = [
                        (json.dumps({"response": "step1 ", "done": False}) + "\n").encode("utf-8"),
                        (json.dumps({"response": "step2 ", "done": True, "eval_count": 32}) + "\n").encode("utf-8"),
                    ]
                    return _MockStreamResp(lines, fail_mid=True)
                lines = [
                    (json.dumps({"response": f"tok{i} ", "done": False}) + "\n").encode("utf-8")
                    for i in range(31)
                ] + [
                    (json.dumps({"response": "tok31 ", "done": True, "eval_count": 32, "done_reason": "length"}) + "\n").encode("utf-8")
                ]
                return _MockStreamResp(lines)

            probe_calls["n"] += 1
            if probe_calls["n"] == 1:
                # k=0 uncertain
                lps = [{"token": "A", "top_logprobs": [{"token": "A", "logprob": -0.6}, {"token": "B", "logprob": -0.8}]}]
                ans = "A"
            elif probe_calls["n"] == 2:
                # k=32 armed lock on B
                lps = [{"token": "B", "top_logprobs": [{"token": "B", "logprob": -0.04}, {"token": "A", "logprob": -3.2}]}]
                ans = "B"
            else:
                # k=64 committed lock on B
                lps = [{"token": "B", "top_logprobs": [{"token": "B", "logprob": -0.03}, {"token": "A", "logprob": -3.5}]}]
                ans = "B"
            return _MockJsonResp({"response": ans, "eval_count": 1, "prompt_eval_count": 32, "logprobs": lps})

        with tempfile.TemporaryDirectory() as td:
            sess = CausticSession(session_dir=Path(td) / "s")
            try:
                with mock.patch("caustic.cot_preempt.urllib.request.urlopen", side_effect=fake_urlopen), mock.patch(
                    "caustic.cot_preempt.time.sleep", return_value=None
                ):
                    cfg = PreemptConfig(checkpoints=(0, 32, 64, 128), max_think_tokens=128)
                    rep = stream_and_preempt_ollama(
                        "qwen3.5:4b",
                        "What is 2+2?",
                        config=cfg,
                        item_id="TEST-NP1",
                        session=sess,
                    )
                self.assertEqual(active_sockets["max_seen"], 1)
                self.assertTrue(all(ka == "30m" for ka in seen_keep_alives))
                self.assertTrue(all(rf is True for rf in seen_raw_flags))
                self.assertEqual(rep["action"], "COMMIT_EARLY")
                self.assertTrue(rep["preempted"])
                self.assertEqual(rep["final_answer"], "B")
                self.assertEqual(rep["think_tokens_used"], 64)
                ok, n = sess.verify_chain()
                self.assertTrue(ok)
                self.assertEqual(n, 1)
            finally:
                sess.close()

    def test_stream_and_preempt_ollama_natural_eot_gemma4(self) -> None:
        class _MockResp:
            def __init__(self, payload_lines: list[bytes] | None = None, json_obj: dict | None = None) -> None:
                self._lines = payload_lines
                self._idx = 0
                self._json = json_obj

            def __enter__(self):
                return self

            def __exit__(self, exc_type, exc, tb):
                return False

            def close(self) -> None:
                return None

            def read(self) -> bytes:
                return json.dumps(self._json).encode("utf-8")

            def __iter__(self):
                return self

            def __next__(self) -> bytes:
                assert self._lines is not None
                if self._idx >= len(self._lines):
                    raise StopIteration
                val = self._lines[self._idx]
                self._idx += 1
                return val

        def fake_urlopen(req, timeout=None):
            if req.full_url.endswith("/api/tags"):
                return _MockResp(json_obj={"models": []})
            body = json.loads(req.data.decode("utf-8"))
            if body.get("stream"):
                self.assertIn("<|turn>model\n<|thought>", body["prompt"])
                lines = [
                    (json.dumps({"response": "Short thought", "done": False}) + "\n").encode("utf-8"),
                    (json.dumps({"response": ".<channel|>B", "done": True, "eval_count": 5}) + "\n").encode("utf-8"),
                ]
                return _MockResp(payload_lines=lines)
            return _MockResp(
                json_obj={
                    "message": {"content": "B"},
                    "eval_count": 1,
                    "logprobs": [{"token": "B", "top_logprobs": [{"token": "B", "logprob": -0.02}]}],
                }
            )

        with mock.patch("caustic.cot_preempt.urllib.request.urlopen", side_effect=fake_urlopen):
            cfg = PreemptConfig(checkpoints=(0, 32, 64), max_think_tokens=64)
            rep = stream_and_preempt_ollama("gemma4:e4b", "2+2?", config=cfg)
        self.assertEqual(rep["action"], "FALLBACK_FULL")
        self.assertEqual(rep["reason"], "natural_eot_reached")
        self.assertEqual(rep["final_answer"], "B")
        self.assertLess(rep["think_tokens_used"], 32)


if __name__ == "__main__":
    unittest.main()
