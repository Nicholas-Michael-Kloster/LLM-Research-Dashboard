"""Deterministic unit tests for GEM's Halbwachs Mid-Thought Preemption Engine (`cot_preempt`)."""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from caustic.cli import main as cli_main
from caustic.cot_preempt import (
    PreemptConfig,
    PreemptionKernel,
    compute_cross_family_vpin,
    compute_optics,
    demo_cot_preempt,
    forced_exit_probe_ollama,
    jensen_shannon_divergence,
    parse_forced_answer,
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


if __name__ == "__main__":
    unittest.main()
