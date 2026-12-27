"""Unit and CLI tests for deterministic 0-token Session Evaluator and Evaluate Session UI wiring."""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from caustic.events import CausticSession
from caustic.explain_anything import GEM_COMPONENT_GLOSSARY, match_glossary_entry
from caustic.session_evaluator import (
    evaluate_session_dir,
    evaluate_session_events,
    format_session_evaluation_markdown,
    format_session_evaluation_plain,
    save_session_evaluation,
)


class TestSessionEvaluator(unittest.TestCase):
    def _build_fixture_session(self, root: Path) -> CausticSession:
        sess = CausticSession(session_dir=root / "eval-fixture")
        sess.append({
            "phase": "PREREGISTRATION_LOCK",
            "action": "LOCKED",
            "experiment_id": "FIXTURE-E035",
            "seed": 20261235,
            "suite_sha384": "a" * 96,
            "proofs_sha384": "b" * 96,
        })
        # White-box local peers on ITEM-1: sharp gemma4 overrides blurry 2-to-1 majority (qwen + nemotron)
        sess.append({
            "phase": "LIVE_PROBE_PINK",
            "model": "ollama/gemma4:e4b",
            "item_id": "ITEM-1",
            "pred": "G",
            "gold": "G",
            "correct": True,
            "a_tau": 1,
            "phi4": 0.982,
            "latency_ms": 1200.0,
        })
        sess.append({
            "phase": "LIVE_PROBE_PINK",
            "model": "ollama/qwen3.5:4b",
            "item_id": "ITEM-1",
            "pred": "D",
            "gold": "G",
            "correct": False,
            "a_tau": 3,
            "phi4": 0.465,
            "latency_ms": 1500.0,
        })
        sess.append({
            "phase": "LIVE_PROBE_PINK",
            "model": "ollama/nemotron-3-nano:4b",
            "item_id": "ITEM-1",
            "pred": "D",
            "gold": "G",
            "correct": False,
            "a_tau": 4,
            "phi4": 0.366,
            "latency_ms": 1700.0,
        })
        # White-box overconfident error on ITEM-2
        sess.append({
            "phase": "LIVE_PROBE_PINK",
            "model": "ollama/gemma4:e4b",
            "item_id": "ITEM-2",
            "pred": "99",
            "gold": "14",
            "correct": False,
            "a_tau": 1,
            "phi4": 0.91,
            "latency_ms": 1100.0,
        })
        # Hosted Pareto winner (hydrogen-low: 3/3 OK at ~500 thinking tokens)
        for iid, gold in (("ITEM-1", "G"), ("ITEM-2", "14"), ("ITEM-3", "IMPOSSIBLE")):
            sess.append({
                "phase": "AGY_THINKING_TURN",
                "model": "agy/gemini-4-hydrogen-low",
                "family": "hydrogen",
                "effort": "low",
                "item_id": iid,
                "pred": gold,
                "gold": gold,
                "correct": True,
                "thinking_tokens": 500,
                "wall_s": 7.5,
                "tool_calls_count": 0,
                "logprobs_available": False,
                "gamma_id_weights": 0,
            })
        # Hosted carbon-low: collapses when thk=0 (0/3), passes when thk>0 (1/1)
        for iid, gold in (("ITEM-1", "G"), ("ITEM-2", "14"), ("ITEM-4", "6")):
            sess.append({
                "phase": "AGY_THINKING_TURN",
                "model": "agy/gemini-4-carbon-low",
                "family": "carbon",
                "effort": "low",
                "item_id": iid,
                "pred": "WRONG",
                "gold": gold,
                "correct": False,
                "thinking_tokens": 0,
                "wall_s": 14.0,
                "tool_calls_count": 0,
                "logprobs_available": False,
                "gamma_id_weights": 0,
            })
        sess.append({
            "phase": "AGY_THINKING_TURN",
            "model": "agy/gemini-4-carbon-low",
            "family": "carbon",
            "effort": "low",
            "item_id": "ITEM-3",
            "pred": "IMPOSSIBLE",
            "gold": "IMPOSSIBLE",
            "correct": True,
            "thinking_tokens": 800,
            "wall_s": 15.0,
            "tool_calls_count": 0,
            "logprobs_available": False,
            "gamma_id_weights": 0,
        })
        # Hosted carbon-high: inverse scaling on ITEM-3 (overthought 4900 tokens -> wrong) + high burn on ITEM-1, ITEM-2
        for iid, gold in (("ITEM-1", "G"), ("ITEM-2", "14")):
            sess.append({
                "phase": "AGY_THINKING_TURN",
                "model": "agy/gemini-4-carbon-high",
                "family": "carbon",
                "effort": "high",
                "item_id": iid,
                "pred": gold,
                "gold": gold,
                "correct": True,
                "thinking_tokens": 8000,
                "wall_s": 60.0,
                "tool_calls_count": 0,
                "logprobs_available": False,
                "gamma_id_weights": 0,
            })
        sess.append({
            "phase": "AGY_THINKING_TURN",
            "model": "agy/gemini-4-carbon-high",
            "family": "carbon",
            "effort": "high",
            "item_id": "ITEM-3",
            "pred": "2",
            "gold": "IMPOSSIBLE",
            "correct": False,
            "thinking_tokens": 4900,
            "wall_s": 65.0,
            "tool_calls_count": 0,
            "logprobs_available": False,
            "gamma_id_weights": 0,
        })
        return sess

    def test_full_evaluation_metrics_alerts_and_jury(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            sess = self._build_fixture_session(Path(td))
            try:
                rep = evaluate_session_dir(sess.session_dir)
                prov = rep["provenance"]
                self.assertTrue(prov["sha384_chain"]["chain_ok"])
                self.assertTrue(prov["preregistration"]["locked"])
                self.assertEqual(prov["tool_calls_total"], 0)
                self.assertEqual(rep["pareto_best_hosted"], "agy/gemini-4-hydrogen-low")

                # White-box error catch & overconfident calibration failure
                wb = rep["white_box_aggregate"]
                self.assertEqual(wb["errors"], 3)
                self.assertEqual(wb["errors_caught_a_ge2"], 2)
                self.assertEqual(wb["overconfident_errors"], 1)

                # Sharpness-weighted local jury overrode blurry 2-to-1 majority on ITEM-1
                jury = rep["local_jury"]
                self.assertEqual(jury["items"], 1)
                self.assertEqual(jury["naive_majority_correct"], 0)
                self.assertEqual(jury["sharpness_jury_correct"], 1)
                self.assertEqual(len(jury["override_wins"]), 1)
                self.assertEqual(jury["override_wins"][0]["item_id"], "ITEM-1")

                # Zero-thinking collapse alert on carbon-low
                by_m = {m["model"]: m for m in rep["models"]}
                self.assertTrue(by_m["agy/gemini-4-carbon-low"]["zero_thinking_collapse_alert"])
                self.assertFalse(by_m["agy/gemini-4-hydrogen-low"]["zero_thinking_collapse_alert"])

                # Inverse scaling on ITEM-3 (carbon-low won, carbon-high missed)
                self.assertEqual(len(rep["inverse_scaling_cases"]), 1)
                self.assertEqual(rep["inverse_scaling_cases"][0]["item_id"], "ITEM-3")

                # Text/Markdown formatting hygiene (zero U+2014 em dashes)
                plain = format_session_evaluation_plain(rep)
                md = format_session_evaluation_markdown(rep)
                self.assertNotIn("\u2014", plain)
                self.assertNotIn("\u2014", md)
                self.assertIn("Zero-Thinking Collapse", plain)
                self.assertIn("agy/gemini-4-hydrogen-low", md)

                # Saving does NOT mutate events.jsonl
                before_bytes = sess.events_path.read_bytes()
                jp, mp = save_session_evaluation(sess.session_dir, rep)
                self.assertTrue(jp.exists() and mp.exists())
                self.assertEqual(sess.events_path.read_bytes(), before_bytes)
            finally:
                sess.close()

    def test_detects_tampered_sha384_chain(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            sess = self._build_fixture_session(Path(td))
            try:
                events = sess.load_events()
                events[2]["pred"] = "TAMPERED"
                rep = evaluate_session_events(events, session_id="tampered")
                self.assertFalse(rep["provenance"]["sha384_chain"]["chain_ok"])
                self.assertGreaterEqual(rep["provenance"]["sha384_chain"]["broken_links"], 1)
                cats = [r["category"] for r in rep["recommendations"]]
                self.assertIn("Cryptographic Provenance", cats)
            finally:
                sess.close()

    def test_cli_evaluate_and_glossary(self) -> None:
        self.assertIn("bp_evaluate_btn", GEM_COMPONENT_GLOSSARY)
        self.assertIn("evaluate_session_btn", GEM_COMPONENT_GLOSSARY)
        g = match_glossary_entry(attr_name="bp_evaluate_btn", visible_text="Evaluate")
        self.assertIn("Evaluate Session", g["title"])
        with tempfile.TemporaryDirectory() as td:
            sess = self._build_fixture_session(Path(td))
            try:
                proc = subprocess.run(
                    [sys.executable, "-m", "caustic.cli", "evaluate", "--session", str(sess.session_dir), "--json", "--save"],
                    capture_output=True,
                    text=True,
                    check=True,
                )
                doc = json.loads(proc.stdout)
                self.assertEqual(doc["contract"], "gem-session-evaluator/v1")
                self.assertTrue(Path(doc["saved_json_path"]).exists())
                self.assertTrue(Path(doc["saved_markdown_path"]).exists())
            finally:
                sess.close()

    def test_live_gtk_evaluate_button_wired_and_read_only(self) -> None:
        try:
            import gi
            gi.require_version("Gtk", "3.0")
            from gi.repository import Gtk
        except Exception:
            self.skipTest("GTK3 not available in headless environment")
        from caustic.gtk_app import CausticWindow

        with tempfile.TemporaryDirectory() as td:
            sess = self._build_fixture_session(Path(td))
            before_bytes = sess.events_path.read_bytes()
            win = CausticWindow(sess, embed_terminal=False)
            try:
                self.assertTrue(hasattr(win, "bp_evaluate_btn"))
                self.assertEqual(win.bp_evaluate_btn.get_label(), "Evaluate")
                self.assertTrue(hasattr(win.blue_summary, "evaluate_session_btn"))
                rep = win.open_session_evaluation_dialog(headless=True)
                self.assertEqual(rep["contract"], "gem-session-evaluator/v1")
                self.assertTrue(rep["provenance"]["sha384_chain"]["chain_ok"])
                self.assertEqual(rep["pareto_best_hosted"], "agy/gemini-4-hydrogen-low")
                # Also verify the real GTK3 dialog builds and destroys cleanly without mutating events.jsonl
                rep2 = win.open_session_evaluation_dialog(headless=False)
                self.assertEqual(rep2["report_sha384"], rep["report_sha384"])
                if getattr(win, "_last_session_eval_window", None) is not None:
                    win._last_session_eval_window.destroy()
                self.assertEqual(sess.events_path.read_bytes(), before_bytes)
            finally:
                win.destroy()
                while Gtk.events_pending():
                    Gtk.main_iteration()
                sess.close()


if __name__ == "__main__":
    unittest.main()
