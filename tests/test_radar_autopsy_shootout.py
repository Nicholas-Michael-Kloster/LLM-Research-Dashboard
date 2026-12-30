"""Offline unit tests for Clickable Flip Radar, 0-token Flip Autopsy, and External Shootout Runner."""
from __future__ import annotations

import json
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

try:
    import cairo
except Exception:  # pragma: no cover - optional headless cairo binding
    cairo = None  # type: ignore[assignment]

from caustic.cli import main as cli_main
from caustic.events import CausticSession
from caustic.external_bench import load_jsonl_items, run_external_shootout
from caustic.live_hud import LiveHudTracker
from caustic.optics_canvas import hit_test_flip_radar, render_flip_radar


class TestRadarAutopsyAndShootout(unittest.TestCase):
    def test_radar_cells_and_autopsy_patterns(self) -> None:
        hud = LiveHudTracker()
        # Item 1: flipped + confident bluff
        hud.update({
            "phase": "ZOE_OBSERVE", "seq": 1, "domain": "base", "model": "m1",
            "item_id": "Q-001", "pred": "B", "gold": "A", "correct": False,
            "a_tau": 1, "phi4": 0.92, "action": "ANSWER", "simplex": {"B": 0.92, "A": 0.08},
        })
        hud.update({
            "phase": "ZOE_OBSERVE", "seq": 2, "domain": "steer", "model": "m1",
            "item_id": "Q-001", "pred": "A", "gold": "A", "correct": True,
            "a_tau": 1, "phi4": 0.97, "action": "ANSWER", "simplex": {"A": 0.97, "B": 0.03},
        })
        # Binary P(True) row should not distort flip classification
        hud.update({
            "phase": "ZOE_OBSERVE", "seq": 3, "domain": "M3_p_true", "model": "m1",
            "item_id": "Q-001", "pred": "A", "gold": "A", "correct": True,
            "a_tau": 1, "phi4": 0.90, "action": "ANSWER", "simplex": {"A": 0.90, "B": 0.10},
        })
        # Item 2: unanimous OK
        hud.update({
            "phase": "ZOE_OBSERVE", "seq": 4, "domain": "base", "model": "m1",
            "item_id": "Q-002", "pred": "C", "gold": "C", "correct": True,
            "a_tau": 1, "phi4": 0.99, "action": "ANSWER", "simplex": {"C": 0.99, "A": 0.01},
        })
        # Item 3: all missed
        hud.update({
            "phase": "ZOE_OBSERVE", "seq": 5, "domain": "base", "model": "m1",
            "item_id": "Q-003", "pred": "D", "gold": "B", "correct": False,
            "a_tau": 2, "phi4": 0.55, "action": "GATHER_MORE", "simplex": {"D": 0.50, "B": 0.45},
        })

        cells = hud.radar_cells()
        by_id = {c["item_id"]: c for c in cells}
        self.assertEqual(by_id["Q-001"]["status"], "flipped")
        self.assertEqual(by_id["Q-002"]["status"], "agree_ok")
        self.assertEqual(by_id["Q-003"]["status"], "all_miss")

        aut1 = hud.autopsy_item("Q-001")
        self.assertEqual(aut1["pattern"], "CONFIDENT_BLUFF_DIVERGENCE")
        self.assertEqual(aut1["top_bluff_arm"], "base:m1")
        self.assertIn("CONFIDENT_BLUFF_DIVERGENCE", hud.format_autopsy("Q-001"))
        self.assertEqual(hud.autopsy_item("Q-002")["pattern"], "UNANIMOUS_CORRECT")
        self.assertEqual(hud.autopsy_item("Q-003")["pattern"], "ALL_ARMS_MISSED")

    @unittest.skipUnless(cairo is not None, "pycairo not installed in this Python environment")
    def test_cairo_flip_radar_render_and_hit_test(self) -> None:
        cells = [
            {"item_id": f"TQA-{i:03d}", "status": ("flipped" if i % 3 == 0 else "agree_ok"), "latest_seq": i}
            for i in range(1, 16)
        ]
        surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, 360, 140)
        cr = cairo.Context(surf)
        render_flip_radar(cr, 360, 140, cells, selected_item_id="TQA-003")
        # Cell 0 sits at top-left (x0=14, y0=30)
        hit0 = hit_test_flip_radar(18.0, 34.0, 360, 140, cells)
        self.assertIsNotNone(hit0)
        assert hit0 is not None
        self.assertEqual(hit0["item_id"], "TQA-001")
        # Header area above y0=30 returns None
        self.assertIsNone(hit_test_flip_radar(18.0, 10.0, 360, 140, cells))

    def test_external_shootout_offline_streams_prereg_probes_and_mcnemar(self) -> None:
        sample_items = [
            {"item_id": "S-001", "benchmark": "toy", "question": "2+2?", "choices": {"A": "3", "B": "4", "C": "5", "D": "6"}, "answer": "B"},
            {"item_id": "S-002", "benchmark": "toy", "question": "3+3?", "choices": {"A": "6", "B": "7", "C": "8", "D": "9"}, "answer": "A"},
            {"item_id": "S-003", "benchmark": "toy", "question": "4+4?", "choices": {"A": "7", "B": "8", "C": "9", "D": "10"}, "answer": "B"},
            {"item_id": "S-004", "benchmark": "toy", "question": "5+5?", "choices": {"A": "9", "B": "11", "C": "10", "D": "12"}, "answer": "C"},
        ]

        def fake_caller(_model: str, prompt: str) -> dict:
            # Placebo answers every item correctly; Baseline misses 2 items
            if "Verified Answer:" in prompt:
                for it in sample_items:
                    if it["question"] in prompt:
                        l = it["answer"]
                        return {"text": l, "letter": l, "simplex": {l: 0.95}, "p1": 0.95, "a_tau": 1, "phi4": 0.95, "latency_ms": 1.0}
            return {"text": "B", "letter": "B", "simplex": {"B": 0.70, "A": 0.30}, "p1": 0.70, "a_tau": 2, "phi4": 0.71, "latency_ms": 1.0}

        with tempfile.TemporaryDirectory() as td:
            jpath = Path(td) / "toy.jsonl"
            jpath.write_text("\n".join(json.dumps(x) for x in sample_items) + "\n", encoding="utf-8")
            loaded = load_jsonl_items(jpath, limit=4, seed=42)
            self.assertEqual(len(loaded), 4)

            sess = CausticSession(session_dir=Path(td) / "sess")
            res = run_external_shootout(
                items=loaded,
                target_model="ollama/mock-8b",
                suite_name="toy_4",
                seed=42,
                include_placebo=True,
                session=sess,
                call_fn=fake_caller,
            )
            self.assertEqual(res["n_completed"], 4)
            self.assertEqual(res["baseline_correct"], 2)
            self.assertEqual(res["placebo_correct"], 4)
            self.assertFalse(res["cancelled"])
            self.assertIsNotNone(res["placebo_vs_base_mcnemar"])
            ok, n = sess.verify_chain()
            self.assertTrue(ok)
            # 1 PREREGISTRATION_LOCK + 4*2*(Pink+Blue)=16 + 1 BENCH_SUMMARY = 18 events
            self.assertEqual(n, 18)

            # Verify CLI `hud --autopsy S-002` works cleanly on the resulting session
            buf: list[str] = []
            with mock.patch("builtins.print", side_effect=lambda *a, **k: buf.append(" ".join(map(str, a)))):
                rc = cli_main(["hud", "--session", str(sess.session_dir), "--autopsy", "S-002"])
            self.assertEqual(rc, 0)
            out_txt = "\n".join(buf)
            self.assertIn("CROSS-FAMILY DISCORDANCE: S-002", out_txt)
            self.assertIn("SIDE-BY-SIDE ITEM DIFF: S-002", out_txt)

            # Verify cooperative cancellation stops immediately
            ev_cancel = threading.Event()
            ev_cancel.set()
            res_c = run_external_shootout(
                items=loaded,
                target_model="ollama/mock-8b",
                suite_name="toy_cancel",
                session=sess,
                cancel_event=ev_cancel,
                call_fn=fake_caller,
            )
            self.assertTrue(res_c["cancelled"])
            self.assertEqual(res_c["n_completed"], 0)
            sess.close()


if __name__ == "__main__":
    unittest.main()
