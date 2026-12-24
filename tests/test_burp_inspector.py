"""Unit and GTK3 integration tests for the Burp Suite-inspired GEM dense-data layout."""
from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path

from caustic.stream_format import extract_inspector_sections, extract_simplex_bars


def _gtk_ready() -> bool:
    try:
        import gi
        gi.require_version("Gtk", "3.0")
        from gi.repository import Gtk
        ok, _ = Gtk.init_check([])
        return bool(ok)
    except Exception:
        return False


class TestBurpInspectorFormatters(unittest.TestCase):
    def test_extract_simplex_bars_sorted_and_tagged(self) -> None:
        ev = {
            "tau": 0.12,
            "pred": "I",
            "gold": "D",
            "simplex": {"A": 0.01, "B": 0.22, "D": 0.15, "I": 0.62},
        }
        bars = extract_simplex_bars(ev)
        self.assertEqual([b["option"] for b in bars], ["I", "B", "D", "A"])
        self.assertTrue(bars[0]["above_tau"])
        self.assertEqual(bars[0]["tags"], ["PRED"])
        self.assertEqual(bars[2]["tags"], ["GOLD"])
        self.assertFalse(bars[3]["above_tau"])

    def test_extract_inspector_sections_pink_and_blue(self) -> None:
        ev_pink = {
            "seq": 1089,
            "ts": "2026-12-24T20:26:14Z",
            "stream": "pink",
            "phase": "MICRO_LADDER_PINK",
            "model": "ministral8b_M1_base:ministral-3:8b",
            "item_id": "MPRO-014",
            "benchmark": "mmlu_pro",
            "pred": "I",
            "gold": "D",
            "correct": False,
            "a_tau": 3,
            "phi_4": 0.589,
            "p1": 0.586,
            "latency_ms": 16680.7,
            "event_sha384": "abc123",
            "prev_sha384": "000111",
        }
        autopsy = {
            "found": True,
            "pattern": "FLIPPED_RESCUE_OR_REGRESSION",
            "n_arms": 3,
            "ok_count": 1,
            "miss_count": 2,
            "abstain_count": 0,
            "dissent_ratio": 0.33,
            "unique_preds": ["D", "I"],
            "notes": ["Pattern=FLIPPED_RESCUE_OR_REGRESSION", "Sharpness spread: 0.45 -> 0.72"],
        }
        secs_p = extract_inspector_sections(ev_pink, side="pink", autopsy_info=autopsy)
        titles_p = [s["title"] for s in secs_p]
        self.assertEqual(titles_p[0], "Decision & Outcome")
        self.assertTrue(secs_p[0]["expanded"])
        self.assertIn("Flip Autopsy (3 arms)", titles_p)
        self.assertIn("Cryptographic Receipt", titles_p)
        # Ensure zero U+2014 em dashes
        for s in secs_p:
            self.assertNotIn("\u2014", s["title"])
            for k, v in s["rows"]:
                self.assertNotIn("\u2014", k)
                self.assertNotIn("\u2014", v)

        ev_blue = {
            "seq": 1090,
            "ts": "2026-12-24T20:26:15Z",
            "stream": "blue",
            "phase": "ENTROPY_PROBE",
            "model": "ministral-3:8b",
            "item_id": "MPRO-014",
            "h_nats": 0.693,
            "semantic_entropy_bits": 1.0,
            "sc_disagreement": 0.5,
            "seismo_fracture": 0.61,
            "n_samples": 4,
        }
        secs_b = extract_inspector_sections(ev_blue, side="blue")
        titles_b = [s["title"] for s in secs_b]
        self.assertEqual(titles_b[:2], ["Request & Outcome", "Classical Baselines"])


@unittest.skipUnless(_gtk_ready(), "GTK3 display not available")
class TestBurpGtkWindow(unittest.TestCase):
    def test_burp_layout_tabs_filters_flips_and_untouched_header(self) -> None:
        from caustic.events import CausticSession
        from caustic.gtk_app import CausticWindow

        tmp = Path(tempfile.mkdtemp(prefix="gem_burp_"))
        old_cfg = os.environ.get("CAUSTIC_CONFIG_DIR")
        os.environ["CAUSTIC_CONFIG_DIR"] = str(tmp / "cfg")
        win = CausticWindow(CausticSession(session_dir=tmp / "s"), demo_delay_s=0.0, cwd=str(tmp))
        try:
            win.show_all()
            # HeaderBar must remain 100% untouched (centered logo shuffle button only)
            self.assertEqual([w for w in win.header.get_children() if w is not win.logo_shuffle_btn], [])
            self.assertIs(win.header.get_custom_title(), win.logo_shuffle_btn)

            # Blue has History | Charts | Summary; Pink has Live | Flips | Model Rack | Research Lab | Gateway
            self.assertEqual(list(win.blue_tabs.buttons.keys()), ["history", "charts", "summary"])
            self.assertEqual(list(win.pink_tabs.buttons.keys()), ["stream", "flips", "rack", "research", "gateway"])

            # Filter banners default to collapsed (1 crisp line) and expand cleanly
            self.assertFalse(win.blue_filter_bar.revealer.get_reveal_child())
            self.assertFalse(win.pink_filter_bar.revealer.get_reveal_child())
            win.pink_filter_bar.set_expanded(True)
            self.assertTrue(win.pink_filter_bar.revealer.get_reveal_child())

            # Ingest a flipped item across two arms and verify Flips tab + Comparer Diff + Inspector
            win.session.append({
                "phase": "ZOE_OBSERVE",
                "stream": "blue",
                "domain": "base",
                "model": "m1",
                "item_id": "Q-001",
                "pred": "B",
                "gold": "A",
                "correct": False,
                "a_tau": 3,
                "phi4": 0.45,
                "action": "GATHER_MORE",
                "simplex": {"B": 0.50, "A": 0.35, "C": 0.15},
            })
            win.session.append({
                "phase": "MICRO_LADDER_PINK",
                "stream": "pink",
                "model": "base:m1",
                "item_id": "Q-001",
                "pred": "B",
                "gold": "A",
                "correct": False,
                "a_tau": 3,
                "phi_4": 0.45,
                "simplex": {"B": 0.50, "A": 0.35, "C": 0.15},
            })
            win.session.append({
                "phase": "ZOE_OBSERVE",
                "stream": "blue",
                "domain": "steer",
                "model": "m1",
                "item_id": "Q-001",
                "pred": "A",
                "gold": "A",
                "correct": True,
                "a_tau": 1,
                "phi4": 0.88,
                "action": "COMMIT",
                "simplex": {"A": 0.88, "B": 0.08, "C": 0.04},
            })
            win.session.append({
                "phase": "MICRO_LADDER_PINK",
                "stream": "pink",
                "model": "steer:m1",
                "item_id": "Q-001",
                "pred": "A",
                "gold": "A",
                "correct": True,
                "a_tau": 1,
                "phi_4": 0.88,
                "simplex": {"A": 0.88, "B": 0.08, "C": 0.04},
            })
            win._poll_events()
            win._refresh_flips_tab(force=True)

            self.assertEqual(len(win.flips_store), 1)
            self.assertEqual(win.flips_store[0][0], "Q-001")
            self.assertEqual(len(win.blue_summary.arm_store), 2)

            # Selecting row populates Comparer Diff with 2 arms
            win.select_seq(2)
            win._populate_inspectors_for_seq(2, side="pink")
            self.assertEqual(len(win.pink_comparer.store), 2)

            # Outcome filter "Miss Only" filters Pink cleanly
            win.pink_outcome.set_active(1)  # Miss Only
            win._refilter_pink_now()
            self.assertEqual(len(win.pink_filter), 1)
            win.pink_outcome.set_active(0)  # All Outcomes
            win._refilter_pink_now()

            # Clickable 3-state sorting (Asc -> Desc -> Live Order) & drag-reorderable headers
            for tv in (win.blue_tree, win.pink_tree, win.flips_tree, win.pink_comparer.tree, win.blue_summary.arm_tree):
                cols = tv.get_columns()
                self.assertTrue(all(c.get_clickable() for c in cols))
                self.assertTrue(all(c.get_reorderable() for c in cols))

            # Sort Pink by Distribution / Mass (col 3): Asc -> MISS before OK; Desc -> OK before MISS; 3rd click -> reset
            mass_col = win.pink_tree.get_column(3)
            mass_col.clicked()
            m_asc = win.pink_tree.get_model()
            self.assertTrue(mass_col.get_sort_indicator())
            self.assertIn("MISS", m_asc[0][3])
            self.assertIn("OK", m_asc[1][3])

            mass_col.clicked()
            m_desc = win.pink_tree.get_model()
            self.assertIn("OK", m_desc[0][3])
            self.assertIn("MISS", m_desc[1][3])

            mass_col.clicked()
            self.assertFalse(mass_col.get_sort_indicator())
            self.assertIs(win.pink_tree.get_model(), win.pink_store)

            # Sort Blue by Status (col 4): Asc -> COMMIT before GATHER_MORE; 3rd click -> chronological
            status_col = win.blue_tree.get_column(4)
            status_col.clicked()
            self.assertEqual(win.blue_tree.get_model()[0][4], "COMMIT")
            status_col.clicked()
            self.assertEqual(win.blue_tree.get_model()[0][4], "GATHER_MORE")
            status_col.clicked()
            self.assertIs(win.blue_tree.get_model(), win.blue_store)

            # Numeric sort on Blue Summary Scoreboard (Phi4 col 5)
            phi_col = win.blue_summary.arm_tree.get_column(5)
            phi_col.clicked()
            self.assertEqual(win.blue_summary.arm_tree.get_model()[0][5], "0.450")
            phi_col.clicked()
            self.assertEqual(win.blue_summary.arm_tree.get_model()[0][5], "0.880")
            phi_col.clicked()
            self.assertFalse(phi_col.get_sort_indicator())
        finally:
            win.destroy()
            if old_cfg is None:
                os.environ.pop("CAUSTIC_CONFIG_DIR", None)
            else:
                os.environ["CAUSTIC_CONFIG_DIR"] = old_cfg


if __name__ == "__main__":
    unittest.main()
