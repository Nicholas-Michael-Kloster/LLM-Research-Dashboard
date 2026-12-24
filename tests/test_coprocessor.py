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
    GEM_COPROCESSOR_TOOLS,
    coprocessor_status,
    dispatch_gem_coprocessor,
)
from caustic.events import CausticSession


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


if __name__ == "__main__":
    unittest.main()
