"""Test Suite 30: SQLite WAL storage, crash recovery, CherryTree tree/icons, online OLS, backpressure & stress."""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path

SRC = Path(__file__).resolve().parents[1] / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from caustic.events import CausticSession  # noqa: E402
from caustic.optics_canvas import derive_canvas_state, new_canvas_state, update_canvas_state  # noqa: E402
from caustic.stress import (  # noqa: E402
    run_crash_recovery_fuzz,
    run_gui_burst_stress,
    run_ledger_stress,
    run_ols_and_backpressure_verification,
)
from caustic.telemetry_stats import (  # noqa: E402
    EwmaControlChart,
    FlowBackpressureController,
    OnlineLinearRegression,
    export_session_analytics_csv,
)


class TestStorageAndRecovery(unittest.TestCase):
    def test_sqlite_wal_lazy_lookup_bookmarks_and_rotating_backups(self) -> None:
        tmp = Path(tempfile.mkdtemp(prefix="gem_t30_store_"))
        sess = CausticSession(session_dir=tmp / "s1")
        try:
            stored = sess.append_many([
                {"phase": "PROMPT_DISPATCHED", "target": "demo/gemma4:26b", "mode": "mcq", "scouts": ["a", "b"]},
                {"phase": "ROUTER_DECISION", "trade_action": "STEER", "a_tau": 2, "phi4": 0.61, "vpin_toxicity_score": 0.35},
                {"phase": "TURN_SEALED", "receipt_sha384": "a" * 96},
            ])
            self.assertEqual(len(stored), 3)
            ev2 = sess.get_event(2)
            self.assertIsNotNone(ev2)
            self.assertEqual(ev2["trade_action"], "STEER")

            self.assertTrue(sess.toggle_bookmark(2, note="key steering turn"))
            self.assertTrue(sess.is_bookmarked(2))
            self.assertEqual([b["seq"] for b in sess.list_bookmarks()], [2])

            ok1, n1 = sess.verify_chain_incremental()
            self.assertTrue(ok1)
            self.assertEqual(n1, 3)

            # Rotate 3 backups
            for _ in range(3):
                b = sess.checkpoint_backup(max_backups=3)
                self.assertTrue(b["ok"])
            self.assertTrue((sess.session_dir / "session.sqlite3.bak1").is_file())
            self.assertTrue((sess.session_dir / "session.sqlite3.bak2").is_file())
            self.assertTrue((sess.session_dir / "session.sqlite3.bak3").is_file())

            csv_res = export_session_analytics_csv(sess.events_path, tmp / "out.csv")
            self.assertEqual(csv_res["rows"], 3)
            self.assertTrue((tmp / "out.csv").is_file())
        finally:
            sess.close()

    def test_crash_recovery_fuzz_heals_truncated_tail(self) -> None:
        res = run_crash_recovery_fuzz()
        self.assertTrue(res["passed"], res)
        self.assertTrue(res["recovered"])
        self.assertEqual(res["dropped_lines"], 1)
        self.assertTrue(res["post_recovery_chain_ok"])

    def test_concurrent_ledger_stress_5000_rows(self) -> None:
        res = run_ledger_stress(rows=5000, writers=2, batch_size=250)
        self.assertTrue(res["passed"], res)
        self.assertEqual(res["chain_count"], 5000)
        self.assertEqual(res["sqlite_count"], 5000)
        self.assertLess(res["lookup_p95_ms"], 5.0)


class TestOnlineRegressionAndCanvas(unittest.TestCase):
    def test_ols_and_backpressure_exact(self) -> None:
        res = run_ols_and_backpressure_verification()
        self.assertTrue(res["passed"], res)
        self.assertLess(res["ols_slope_err"], 1e-9)
        self.assertLess(res["ols_r2_err"], 1e-9)

    def test_incremental_canvas_matches_full_replay(self) -> None:
        evs = [
            {"phase": "SCOUT_DISTRIBUTION", "simplex": {"A": 0.6, "B": 0.4}, "a_tau": 2},
            {"phase": "ROUTER_DECISION", "slate_distribution": {"A": 0.7, "B": 0.3}, "a_tau": 2, "phi4": 0.71, "vpin_toxicity_score": 0.3, "trade_action": "STEER"},
            {"phase": "HALBWACHS_STEP", "input_symbol": "cont", "output": "ESC", "quotient_state": "C1_ESCALATED", "observers_passed": 4, "observers_total": 4},
            {"phase": "ZOE_OBSERVE", "simplex": {"A": 0.85, "B": 0.15}, "a_tau": 1, "phi4": 0.85, "tau": 0.12, "action": "ANSWER"},
        ]
        st_inc = new_canvas_state()
        for e in evs:
            update_canvas_state(st_inc, e)
        self.assertEqual(st_inc, derive_canvas_state(evs))


class TestCherryTreeIconsAndGUIBurst(unittest.TestCase):
    def test_twelve_cherrytree_svgs_bundled_and_notice_present(self) -> None:
        icons_dir = SRC / "caustic" / "icons" / "nodes"
        svgs = sorted(icons_dir.glob("*.svg"))
        self.assertEqual(len(svgs), 12)
        notice = (SRC.parent / "NOTICE").read_text(encoding="utf-8")
        self.assertIn("CherryTree", notice)
        self.assertIn("GPL-3.0-or-later", notice)

    @unittest.skipUnless(os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"), "no display server")
    def test_gui_burst_6000_rows_bounded_pink_and_tree_bookmarks(self) -> None:
        res = run_gui_burst_stress(burst_rows=6000)
        self.assertTrue(res["passed"], res)
        self.assertFalse(res.get("skipped"))
        self.assertLessEqual(res["pink_dom_rows"], res["pink_dom_cap"])
        self.assertEqual(res["sqlite_saved_rows"], 6000)
        self.assertEqual(res["store_sync_errors"], 0)
        self.assertLess(res["tick_max_ms"], 120.0)

    @unittest.skipUnless(os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"), "no display server")
    def test_zero_noop_clean_header_and_multitab_terminal(self) -> None:
        src_txt = (SRC / "caustic" / "gtk_app.py").read_text(encoding="utf-8")
        self.assertNotIn("def _noop", src_txt)
        self.assertNotIn("self._noop", src_txt)
        import gi

        gi.require_version("Gtk", "3.0")
        from gi.repository import Gtk

        if not Gtk.init_check()[0]:
            self.skipTest("GTK could not initialise")
        from caustic.gtk_app import CausticWindow, all_label_texts

        tmp = Path(tempfile.mkdtemp(prefix="gem_t30_term_"))
        old_cfg = os.environ.get("CAUSTIC_CONFIG_DIR")
        os.environ["CAUSTIC_CONFIG_DIR"] = str(tmp / "cfg")
        win = CausticWindow(CausticSession(session_dir=tmp / "s"), demo_delay_s=0.0, cwd=str(tmp))
        try:
            win.show_all()
            # HeaderBar has zero weird top-left buttons (only centered GEM logo drawer box, wings collapsed by default)
            self.assertEqual([w for w in win.header.get_children() if w is not win.header_center_box], [])
            self.assertIs(win.header.get_custom_title(), win.header_center_box)
            self.assertFalse(win.is_logo_drawer_open())
            # Dead Flag / Mark Verified buttons are completely gone; Pin & Copy JSON exist
            blue_labels = set(all_label_texts(win.left_blue))
            self.assertNotIn("Flag", blue_labels)
            self.assertNotIn("Mark Verified", blue_labels)
            self.assertIn("Pin", blue_labels)
            self.assertIn("Copy JSON", blue_labels)
            # Native multi-tab terminal supports new tabs, search, preferences, and close
            self.assertEqual(win.terminal_pane.tab_count(), 1)
            win.terminal_pane.new_tab("shell")
            self.assertEqual(win.terminal_pane.tab_count(), 2)
            win.terminal_pane.apply_prefs({"scheme": "Tango Dark", "cursor_shape": "I-Beam", "scrollback": 50000})
            self.assertEqual(win.terminal_pane.term_prefs["scheme"], "Tango Dark")
            self.assertEqual(win.terminal_pane.term_prefs["cursor_shape"], "I-Beam")
            win.terminal_pane.set_search_visible(True)
            self.assertTrue(win.terminal_pane.search_revealer.get_reveal_child())
            win.terminal_pane.set_search_visible(False)
            win.terminal_pane.close_active_tab()
            self.assertEqual(win.terminal_pane.tab_count(), 1)
            # Copy JSON returns real lazy payload from SQLite
            win.session.append({"phase": "ZOE_OBSERVE", "a_tau": 1, "phi4": 0.9, "action": "ANSWER", "simplex": {"A": 0.9, "B": 0.1}})
            win._poll_events()
            win.select_seq(1)
            copied = win._copy_selected_json()
            self.assertIn("ZOE_OBSERVE", copied)
        finally:
            win.destroy()
            if old_cfg is None:
                os.environ.pop("CAUSTIC_CONFIG_DIR", None)
            else:
                os.environ["CAUSTIC_CONFIG_DIR"] = old_cfg


if __name__ == "__main__":
    unittest.main()
