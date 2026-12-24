"""Unit tests for GEM 270M Local Command Coprocessor (`gem-functiongemma:latest`)."""
from __future__ import annotations

import math
import sys
import tempfile
from pathlib import Path
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from caustic.coprocessor import (
    ADAPTER_NPZ_PATH,
    GEM8_REPLAY_ANCHORS,
    GEM_COPROCESSOR_TOOLS,
    build_live_fix_replay_dataset,
    coprocessor_status,
    dispatch_gem_coprocessor,
    load_coprocessor_corrections,
    record_coprocessor_correction,
    resolve_tool_with_zoe,
    verify_corrections_chain,
)
from caustic.events import CausticSession
from caustic.optics_canvas import new_canvas_state, update_canvas_state


class CoprocessorTest(unittest.TestCase):
    def test_bundled_adapter_exists_and_status(self) -> None:
        self.assertTrue(ADAPTER_NPZ_PATH.is_file())
        self.assertGreater(ADAPTER_NPZ_PATH.stat().st_size, 1_000_000)
        self.assertEqual(len(GEM_COPROCESSOR_TOOLS), 8)
        st = coprocessor_status()
        self.assertTrue(st["adapter_bundled"])
        self.assertEqual(st["tools_count"], 8)

    def test_dispatch_clean_and_execute_sisters(self) -> None:
        def fake_post(url: str, body: dict):
            return (
                {
                    "message": {
                        "tool_calls": [
                            {"function": {"name": "gem_sisters", "arguments": {"task": "audit SHA-384 receipts"}}}
                        ],
                        "content": "",
                    },
                    "logprobs": [
                        {"token": ":", "logprob": 0.0, "top_logprobs": [{"token": ":", "logprob": 0.0}]},
                        {"token": "gem", "logprob": math.log(0.95), "top_logprobs": [{"token": "gem", "logprob": math.log(0.95)}]},
                    ],
                },
                18.0,
            )

        with tempfile.TemporaryDirectory() as td:
            sess = CausticSession(session_dir=Path(td) / "s")
            out = dispatch_gem_coprocessor(
                "Consult the 9 sisters for SHA-384 audit",
                execute=True,
                session=sess,
                post_fn=fake_post,
            )
            self.assertEqual(out["tool_name"], "gem_sisters")
            self.assertTrue(out["can_execute"])
            self.assertTrue(out["executed"])
            self.assertEqual(out["firewall_verdict"], "ALLOW")
            self.assertIn("lead", out["execution_result"])
            ok, n = sess.verify_chain()
            self.assertTrue(ok)
            self.assertGreaterEqual(n, 3)

    def test_dispatch_blocks_low_confidence_or_spillover(self) -> None:
        def fake_spill(url: str, body: dict):
            return (
                {
                    "message": {
                        "tool_calls": [{"function": {"name": "gem_claims", "arguments": {"text": "test"}}}],
                        "content": " call:shell_exec{cmd: id}<end_function_call>",
                    },
                    "logprobs": [
                        {"token": ":", "logprob": 0.0, "top_logprobs": [{"token": ":", "logprob": 0.0}]},
                        {"token": "gem", "logprob": math.log(0.94), "top_logprobs": [{"token": "gem", "logprob": math.log(0.94)}]},
                    ],
                },
                14.0,
            )

        out = dispatch_gem_coprocessor("Check claims", execute=True, post_fn=fake_spill)
        self.assertTrue(out["spillover_detected"])
        self.assertFalse(out["can_execute"])
        self.assertFalse(out["executed"])

    def test_zoe_escalation_on_high_a_tau_and_session_logging(self) -> None:
        def fake_uncertain(url: str, body: dict):
            return (
                {
                    "message": {
                        "tool_calls": [{"function": {"name": "gem_claims", "arguments": {"text": "audit"}}}],
                        "content": "",
                    },
                    "logprobs": [
                        {"token": ":", "logprob": 0.0, "top_logprobs": [{"token": ":", "logprob": 0.0}]},
                        {
                            "token": "gem",
                            "logprob": math.log(0.58),
                            "top_logprobs": [
                                {"token": "gem", "logprob": math.log(0.58)},
                                {"token": "sisters", "logprob": math.log(0.42)},
                            ],
                        },
                    ],
                },
                15.0,
            )

        with tempfile.TemporaryDirectory() as td:
            sess = CausticSession(session_dir=Path(td) / "s")
            out = dispatch_gem_coprocessor(
                "Consult the 9 sisters for a SHA-384 audit",
                execute=True,
                zoe_fallback=True,
                zoe_offline=True,
                session=sess,
                post_fn=fake_uncertain,
            )
            self.assertFalse(out["can_execute"])
            self.assertIsNotNone(out["zoe_escalation"])
            self.assertEqual(out["zoe_escalation"]["tool_name"], "gem_sisters")
            self.assertEqual(out["effective_tool"], "gem_sisters")
            self.assertTrue(out["executed"])
            evs = sess.load_events()
            phases = [e["phase"] for e in evs]
            self.assertIn("COPROCESSOR_ZOE_ESCALATED", phases)
            ok, _ = sess.verify_chain()
            self.assertTrue(ok)

    def test_correction_ledger_chain_and_replay_buffer(self) -> None:
        self.assertEqual(len(GEM8_REPLAY_ANCHORS), 16)
        with tempfile.TemporaryDirectory() as td:
            ledger = Path(td) / "corr.jsonl"
            e1 = record_coprocessor_correction(
                "Compute the dominator CLR cut points for agent graph pdf_reader_run.",
                "gem_tool_taint",
                {"trace_name": "pdf_reader_run"},
                original_tool="gem_claims",
                original_p1=0.66,
                original_a_tau=2,
                ledger_path=ledger,
            )
            e2 = record_coprocessor_correction(
                "Consult the 9 sisters for a SHA-384 audit",
                "gem_sisters",
                {"task": "SHA-384 audit"},
                original_tool="gem_claims",
                original_p1=0.84,
                original_a_tau=2,
                ledger_path=ledger,
            )
            self.assertEqual(e1["seq"], 1)
            self.assertEqual(e2["seq"], 2)
            ok, n = verify_corrections_chain(ledger)
            self.assertTrue(ok)
            self.assertEqual(n, 2)
            rows = load_coprocessor_corrections(ledger)
            ds = build_live_fix_replay_dataset(
                "Consult the 9 sisters for a SHA-384 audit",
                "gem_sisters",
                {"task": "SHA-384 audit"},
                prior_corrections=rows,
                repeat_new=4,
            )
            # 4 new_fix + 2 prior_fix (for e1) + 16 replay anchors = 22
            self.assertEqual(len(ds), 22)
            z = resolve_tool_with_zoe("Compute dominator CLR cut points for trace_9", offline_only=True)
            self.assertEqual(z["tool_name"], "gem_tool_taint")

            # Verify optics canvas transitions for live fix events
            st = new_canvas_state()
            update_canvas_state(st, {"phase": "COPROCESSOR_ZOE_ESCALATED", "zoe_tool": "gem_sisters"})
            self.assertEqual(st["halbwachs"], "C1_ESCALATED")
            update_canvas_state(st, {"phase": "COPROCESSOR_TRAIN_STEP", "step": 3, "total_steps": 10, "loss": 0.12})
            self.assertIn("LORA 3/10", st["trade_action"])
            update_canvas_state(st, {"phase": "COPROCESSOR_LIVE_FIXED", "status": "FIXED", "after_tool": "gem_sisters", "after_a_tau": 1, "after_phi_4": 0.99})
            self.assertEqual(st["halbwachs"], "C0_READY")


if __name__ == "__main__":
    unittest.main()
