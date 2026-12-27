"""Offline unit tests for GEM v2.6.3 zero-corruption single-session UI & AgyTranscriptTap reset."""
from __future__ import annotations

import json
from pathlib import Path
import tempfile
import unittest

from caustic import CAUSTIC_VERSION
from caustic.agy_transcript_tap import AgyTranscriptTap
from caustic.events import CausticSession


class TestZeroCorruptionSessionUI(unittest.TestCase):
    def test_version_2_6_3_and_absorb_menu_removed_from_terminal_pane(self) -> None:
        ver_tuple = tuple(int(p) for p in CAUSTIC_VERSION.split(".")[:3])
        self.assertGreaterEqual(ver_tuple, (2, 6, 3))
        src_root = Path(__file__).resolve().parents[1] / "src" / "caustic"
        tp_src = (src_root / "terminal_pane.py").read_text(encoding="utf-8")
        gtk_src = (src_root / "gtk_app.py").read_text(encoding="utf-8")
        self.assertNotIn("Absorb Running CLI...", tp_src)
        self.assertNotIn("on_absorb_cli=self.open_absorb_cli_dialog", gtk_src)

    def test_agy_tap_reset_for_session_reattaches_without_duplicates_and_prefers_active_tab(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            brain = Path(td) / "brain"
            cid_bg = "11111111-1111-1111-1111-111111111111"
            cid_act = "22222222-2222-2222-2222-222222222222"
            for cid, step in ((cid_bg, 10), (cid_act, 20)):
                tp = brain / cid / ".system_generated" / "logs" / "transcript.jsonl"
                tp.parent.mkdir(parents=True, exist_ok=True)
                line = json.dumps(
                    {
                        "type": "PLANNER_RESPONSE",
                        "status": "DONE",
                        "step_index": step,
                        "model": "gemini-4-neon-xhigh",
                        "input_tokens": 1200,
                        "output_tokens": 250,
                        "cache_read_tokens": 4000,
                        "created_at": "2026-12-27T01:00:00Z",
                    }
                )
                tp.write_text(line + "\n", encoding="utf-8")

            tap = AgyTranscriptTap(brain_root=brain, initial_tail_steps=3)
            tabs = [
                {"tab_index": 1, "is_active": False, "command": f"agy --resume {cid_bg}", "agent_key": "agy"},
                {"tab_index": 2, "is_active": True, "command": f"agy --resume {cid_act}", "agent_key": "agy"},
            ]
            # Active tab must take precedence over background tab
            evs_a = tap.poll(tabs)
            self.assertEqual(len(evs_a), 1)
            self.assertEqual(evs_a[0]["tap_key"], f"{cid_act}:20")

            # Switching to a fresh Dashboard session resets offset/conv_id and backfills cleanly
            tap.reset_for_session([])
            self.assertIsNone(tap.active_conv_id)
            evs_b = tap.poll(tabs)
            self.assertEqual(len(evs_b), 1)
            self.assertEqual(evs_b[0]["tap_key"], f"{cid_act}:20")

            # Switching back to a session that already contains the turn emits 0 duplicates
            tap.reset_for_session(evs_a)
            evs_dup = tap.poll(tabs)
            self.assertEqual(evs_dup, [])

    def test_distinct_concrete_sessions_remain_isolated_and_sha384_valid(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            sa = CausticSession(session_dir=Path(td) / "sess_a")
            sb = CausticSession(session_dir=Path(td) / "sess_b")
            try:
                sa.append({"phase": "NOTE", "stream": "blue", "message": "alpha"})
                sb.append({"phase": "NOTE", "stream": "blue", "message": "beta"})
                sa.append({"phase": "NOTE", "stream": "blue", "message": "alpha-2"})
                ok_a, n_a = sa.verify_chain()
                ok_b, n_b = sb.verify_chain()
                self.assertTrue(ok_a and n_a == 2)
                self.assertTrue(ok_b and n_b == 1)
                self.assertEqual([e["message"] for e in sa.load_events()], ["alpha", "alpha-2"])
                self.assertEqual([e["message"] for e in sb.load_events()], ["beta"])
            finally:
                sa.close()
                sb.close()


if __name__ == "__main__":
    unittest.main()
