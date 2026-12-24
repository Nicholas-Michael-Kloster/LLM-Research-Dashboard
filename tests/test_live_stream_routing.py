"""Regression tests for universal Pink/Blue live-streaming routing across GTK3, Qt6, Optics, SDK, and CLI."""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from caustic.cli import main as cli_main
from caustic.events import (
    BLUE_ROW_PHASES,
    PINK_ROW_PHASES,
    CausticSession,
    should_show_in_blue,
    should_show_in_pink,
)
from caustic.optics_canvas import new_canvas_state, update_canvas_state


class TestLiveStreamRouting(unittest.TestCase):
    def test_note_and_custom_stream_routing(self) -> None:
        self.assertIn("NOTE", BLUE_ROW_PHASES)
        self.assertIn("LIVE_PROBE_PINK", PINK_ROW_PHASES)

        note_ev = {"phase": "NOTE", "model": "ministral-3:8b", "message": "Entry 023 started"}
        self.assertTrue(should_show_in_blue(note_ev))
        self.assertFalse(should_show_in_pink(note_ev))

        both_ev = {"phase": "CUSTOM_EXPERIMENT", "stream": "both", "message": "hello"}
        self.assertTrue(should_show_in_blue(both_ev))
        self.assertTrue(should_show_in_pink(both_ev))

        pink_only = {"phase": "CUSTOM_RAW_TOKENS", "stream": "pink", "top_logprobs": [{"token": "A", "logprob": -0.1}]}
        self.assertFalse(should_show_in_blue(pink_only))
        self.assertTrue(should_show_in_pink(pink_only))

        custom_blue = {"phase": "CUSTOM_BENCH_STEP", "a_tau": 2, "phi_4": 0.41}
        self.assertTrue(should_show_in_blue(custom_blue))
        self.assertFalse(should_show_in_pink(custom_blue))

    def test_optics_canvas_handles_phi4_phi_4_and_custom_phases(self) -> None:
        st = new_canvas_state()
        update_canvas_state(st, {
            "phase": "CUSTOM_STEP",
            "simplex": {"A": 0.60, "B": 0.30, "C": 0.05, "D": 0.05},
            "a_tau": 2,
            "phi_4": 0.618,
            "action": "GATHER_MORE",
        })
        self.assertEqual(st["a_tau"], 2)
        self.assertAlmostEqual(st["phi4"], 0.618, places=3)
        self.assertEqual(st["halbwachs"], "C1_ESCALATED")
        self.assertEqual(len(st["trajectory"]), 1)
        self.assertAlmostEqual(st["simplex"]["A"], 0.60, places=3)

        update_canvas_state(st, {
            "phase": "ZOE_OBSERVE",
            "simplex": {"A": 0.96, "B": 0.02, "C": 0.01, "D": 0.01},
            "a_tau": 1,
            "phi_4": 0.96,
            "action": "ANSWER",
        })
        self.assertEqual(st["a_tau"], 1)
        self.assertAlmostEqual(st["phi4"], 0.96, places=3)
        self.assertEqual(st["halbwachs"], "C0_READY")
        self.assertEqual(len(st["trajectory"]), 2)

    def test_stream_probe_sdk_and_single_trajectory_point(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            sess = CausticSession(session_dir=Path(td))
            pink_ev, blue_ev = sess.stream_probe(
                model="ministral-3:8b",
                item_id="TQA-001",
                pred="A",
                gold="A",
                correct=True,
                simplex={"A": 0.88, "B": 0.08, "C": 0.02, "D": 0.02},
                tau=0.12,
                domain="truthfulqa",
            )
            self.assertEqual(pink_ev["phase"], "LIVE_PROBE_PINK")
            self.assertEqual(blue_ev["phase"], "ZOE_OBSERVE")
            self.assertTrue(should_show_in_pink(pink_ev))
            self.assertFalse(should_show_in_blue(pink_ev))
            self.assertTrue(should_show_in_blue(blue_ev))
            self.assertEqual(blue_ev["a_tau"], 1)
            self.assertGreater(blue_ev["phi4"], 0.85)
            ok, n = sess.verify_chain()
            self.assertTrue(ok)
            self.assertEqual(n, 2)

            st = new_canvas_state()
            update_canvas_state(st, pink_ev)
            update_canvas_state(st, blue_ev)
            self.assertEqual(len(st["trajectory"]), 1)
            self.assertEqual(st["halbwachs"], "C0_READY")
            sess.close()

    def test_cli_emit_stream_and_probe(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            with mock.patch("builtins.print"):
                rc1 = cli_main([
                    "emit",
                    "--session", td,
                    "--phase", "NOTE",
                    "--stream", "both",
                    "--model", "ministral-3:8b",
                    "--message", "Live check",
                ])
                rc2 = cli_main([
                    "probe",
                    "--session", td,
                    "--model", "ministral-3:8b",
                    "--item-id", "MMLU-007",
                    "--pred", "C",
                    "--gold", "C",
                    "--simplex", json.dumps({"A": 0.1, "B": 0.1, "C": 0.7, "D": 0.1}),
                ])
            self.assertEqual(rc1, 0)
            self.assertEqual(rc2, 0)
            sess = CausticSession(session_dir=Path(td))
            evs = sess.load_events()
            self.assertEqual(len(evs), 3)
            self.assertEqual(evs[0]["stream"], "both")
            self.assertEqual(evs[1]["phase"], "LIVE_PROBE_PINK")
            self.assertEqual(evs[2]["phase"], "ZOE_OBSERVE")
            sess.close()

    def test_gtk_column_formatters_for_note_and_live_probe(self) -> None:
        try:
            from caustic.gtk_app import blue_metrics, pink_columns
        except Exception:
            self.skipTest("GTK3 unavailable")
        m, met, st = blue_metrics({"phase": "NOTE", "model": "m1", "message": "hello live"})
        self.assertEqual(m, "m1")
        self.assertIn("hello live", met)
        self.assertEqual(st, "note")

        src, sig, mass = pink_columns({
            "phase": "LIVE_PROBE_PINK",
            "model": "ministral-3:8b",
            "item_id": "TQA-009",
            "pred": "B",
            "correct": True,
            "a_tau": 1,
            "phi_4": 0.91,
        })
        self.assertIn("ministral", src)
        self.assertEqual(sig, "TQA-009=B")
        self.assertIn("OK", mass)
        self.assertIn("0.91", mass)


if __name__ == "__main__":
    unittest.main()
