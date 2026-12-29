"""Verification suite for Unified Summary cockpit and 50/50 Drag-and-Drop Merge synthesis."""
from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path

from caustic.events import CausticSession
from caustic.merge_analyzer import (
    decode_merge_drag_payload,
    encode_merge_drag_payload,
    jensen_shannon_divergence_bits,
    synthesize_merged_events,
)


class MergeAnalyzerMathTests(unittest.TestCase):
    def test_drag_payload_roundtrip(self) -> None:
        payload = encode_merge_drag_payload([104, 119, 104, -2, 142])
        self.assertEqual(payload, "gem-merge-seqs:104,119,142")
        self.assertEqual(decode_merge_drag_payload(payload), [104, 119, 142])
        self.assertEqual(decode_merge_drag_payload("#12, #18"), [12, 18])

    def test_jensen_shannon_divergence_bounds(self) -> None:
        d_same = jensen_shannon_divergence_bits({"A": 0.8, "B": 0.2}, {"A": 0.8, "B": 0.2})
        self.assertIsNotNone(d_same)
        self.assertAlmostEqual(float(d_same), 0.0, places=6)

        d_orth = jensen_shannon_divergence_bits({"A": 1.0}, {"B": 1.0})
        self.assertIsNotNone(d_orth)
        self.assertAlmostEqual(float(d_orth), 1.0, places=6)

    def test_disjoint_rows_trigger_anti_gibberish_selective_abstention(self) -> None:
        ev_audio = {
            "seq": 10,
            "model": "whisper-small",
            "item_id": "audio_trap_01",
            "benchmark": "phantom_trap_silence",
            "pred": "thank you",
            "gold": "",
            "correct": False,
            "a_tau": 1,
            "phi4": 0.89,
        }
        ev_math = {
            "seq": 22,
            "model": "ollama/qwen3.5:4b",
            "item_id": "gsm8k_099",
            "benchmark": "gsm8k",
            "pred": "42",
            "gold": "42",
            "correct": True,
            "a_tau": 1,
            "phi4": 0.93,
        }
        syn = synthesize_merged_events([ev_audio, ev_math])
        self.assertEqual(syn["regime"], "disjoint_abstain")
        self.assertEqual(syn["verdict_tag"], "SELECTIVE ABSTENTION (DISJOINT)")
        self.assertFalse(syn["allow_llm_narration"])
        self.assertNotIn("\u2014", syn["headline"] + syn["emergent_signal"])

    def test_same_item_cross_model_detects_overconfident_error_and_djs(self) -> None:
        ev_qwen = {
            "seq": 104,
            "model": "ollama/qwen3.5:4b",
            "item_id": "mmlu_042",
            "benchmark": "mmlu_pro",
            "pred": "C",
            "gold": "A",
            "correct": False,
            "a_tau": 1,
            "phi4": 0.912,
            "simplex": {"C": 0.91, "A": 0.05, "B": 0.04},
        }
        ev_gemma = {
            "seq": 119,
            "model": "ollama/gemma4:e4b",
            "item_id": "mmlu_042",
            "benchmark": "mmlu_pro",
            "pred": "A",
            "gold": "A",
            "correct": True,
            "a_tau": 1,
            "phi4": 0.884,
            "simplex": {"A": 0.88, "C": 0.07, "B": 0.05},
        }
        syn = synthesize_merged_events([ev_qwen, ev_gemma])
        self.assertEqual(syn["regime"], "same_item_cross_model")
        self.assertEqual(syn["verdict_tag"], "CROSS-FAMILY DISCORDANCE")
        self.assertIn("Overconfident Error", syn["emergent_signal"])
        self.assertIn("D_JS=", syn["emergent_signal"])
        self.assertTrue(syn["allow_llm_narration"])

    def test_same_model_multi_item_finds_exact_phi4_gate_separator(self) -> None:
        rows = [
            {"seq": 1, "model": "gemma4", "item_id": "q1", "benchmark": "mmlu_pro", "pred": "A", "gold": "A", "correct": True, "a_tau": 1, "phi4": 0.88},
            {"seq": 2, "model": "gemma4", "item_id": "q2", "benchmark": "mmlu_pro", "pred": "B", "gold": "B", "correct": True, "a_tau": 1, "phi4": 0.82},
            {"seq": 3, "model": "gemma4", "item_id": "q3", "benchmark": "mmlu_pro", "pred": "C", "gold": "D", "correct": False, "a_tau": 3, "phi4": 0.44},
            {"seq": 4, "model": "gemma4", "item_id": "q4", "benchmark": "mmlu_pro", "pred": "A", "gold": "B", "correct": False, "a_tau": 4, "phi4": 0.36},
        ]
        syn = synthesize_merged_events(rows)
        self.assertEqual(syn["regime"], "same_model_multi_item")
        self.assertEqual(syn["verdict_tag"], "GATE SEPARATOR IDENTIFIED")
        self.assertIn("Exact Phi_4 separator exists", syn["emergent_signal"])
        self.assertIn("0/2 lost passes", syn["emergent_signal"])


class UnifiedSummaryAndMergeGtkTests(unittest.TestCase):
    def test_unified_summary_and_50_50_merge_split_lifecycle(self) -> None:
        os.environ["CAUSTIC_DISABLE_AGY_TAP"] = "1"
        import gi

        gi.require_version("Gtk", "3.0")
        from gi.repository import Gtk

        from caustic.gtk_app import CausticWindow, pump

        with tempfile.TemporaryDirectory() as td:
            sess = CausticSession(session_dir=Path(td) / "sess_merge")
            sess.append({
                "phase": "LIVE_PROBE_PINK",
                "stream": "pink",
                "model": "ollama/qwen3.5:4b",
                "item_id": "mmlu_042",
                "benchmark": "mmlu_pro",
                "pred": "C",
                "gold": "A",
                "correct": False,
                "a_tau": 1,
                "phi4": 0.912,
                "tau": 0.12,
                "simplex": {"C": 0.91, "A": 0.05, "B": 0.04},
            })
            sess.append({
                "phase": "LIVE_PROBE_PINK",
                "stream": "pink",
                "model": "ollama/gemma4:e4b",
                "item_id": "mmlu_042",
                "benchmark": "mmlu_pro",
                "pred": "A",
                "gold": "A",
                "correct": True,
                "a_tau": 1,
                "phi4": 0.884,
                "tau": 0.12,
                "simplex": {"A": 0.88, "C": 0.07, "B": 0.05},
            })

            win = CausticWindow(sess, embed_terminal=False)
            win.show_all()
            pump(until=lambda: len(win.events) >= 2, timeout=3.0)
            win.activate_shell_app("live")
            pump(timeout=0.1)

            # 1. Default state: Summary | Merge strip, Summary full-width, Merge hidden
            self.assertEqual(list(win.bp_inspector_tabs.buttons.keys()), ["summary", "merge"])
            self.assertTrue(win.bp_summary_slot.get_visible())
            self.assertFalse(win.bp_merge_workspace.get_visible())

            # 2. Select row #1 -> Unified Summary renders Diagnostic Summary + Simplex + Peer Compare + SHA-384 + Raw JSON
            win.select_seq(1)
            pump(timeout=0.1)
            self.assertEqual(win.pink_inspector.view_mode, "unified")

            texts: list[str] = []
            stack: list[Gtk.Widget] = [win.pink_inspector]
            while stack:
                w = stack.pop()
                if isinstance(w, Gtk.Label):
                    texts.append(w.get_text() or "")
                elif isinstance(w, Gtk.Expander):
                    texts.append(w.get_label() or "")
                if isinstance(w, Gtk.Container):
                    stack.extend(w.get_children())
            joined = " | ".join(texts)
            self.assertIn("Output Distribution Simplex", joined)
            self.assertIn("Peer Compare", joined)
            self.assertIn("IMMUTABLE RECORD (SHA-384)", joined)
            self.assertIn("Raw JSON Payload", joined)

            # 3. Click Merge -> splits 50/50 and displays muted "Drag & drop" placeholder
            win.set_bp_merge_split(True)
            pump(timeout=0.1)
            self.assertTrue(win._bp_merge_split_open)
            self.assertTrue(win.bp_summary_slot.get_visible())
            self.assertTrue(win.bp_merge_workspace.get_visible())
            self.assertEqual(win.bp_merge_workspace.placeholder_lbl.get_text(), "Drag & drop")
            self.assertEqual(win.bp_merge_workspace._stack.get_visible_child_name(), "empty")

            # 4. Drop rows #1 and #2 into Merge -> auto-runs Cross-Family Discordance synthesis
            added = win.bp_merge_workspace.add_seqs([1, 2])
            pump(timeout=0.1)
            self.assertEqual(added, 2)
            self.assertEqual(win.bp_merge_workspace._stack.get_visible_child_name(), "active")
            self.assertEqual(win.bp_merge_workspace.last_synthesis["verdict_tag"], "CROSS-FAMILY DISCORDANCE")
            self.assertEqual(win.bp_inspector_tabs.buttons["merge"].get_label(), "Merge (2)")

            # 5. Drag splitter left -> closes Summary (100% Merge); drag right -> closes Merge (100% Summary)
            mode_left = win.snap_bp_merge_drag_position(12, total_width=1000)
            self.assertEqual(mode_left, "merge_only")
            self.assertFalse(win.bp_summary_slot.get_visible())
            self.assertTrue(win.bp_merge_workspace.get_visible())

            # Clicking Merge restores 50/50 split with both visible
            win.set_bp_merge_split(True)
            self.assertTrue(win.bp_summary_slot.get_visible())
            self.assertTrue(win.bp_merge_workspace.get_visible())

            mode_right = win.snap_bp_merge_drag_position(980, total_width=1000)
            self.assertEqual(mode_right, "summary_only")
            self.assertTrue(win.bp_summary_slot.get_visible())
            self.assertFalse(win.bp_merge_workspace.get_visible())

            win.destroy()
            pump(timeout=0.05)


if __name__ == "__main__":
    unittest.main()
