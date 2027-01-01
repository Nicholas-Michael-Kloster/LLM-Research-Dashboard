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
        self.assertEqual(titles_p[0], "Inference & Gate Decision")
        self.assertTrue(secs_p[0]["expanded"])
        self.assertIn("Cross-Family Discordance (3 models)", titles_p)
        self.assertIn("SHA-384 Provenance Receipt", titles_p)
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
        self.assertEqual(titles_b[:2], ["Request & Gate Outcome", "Uncertainty Baselines"])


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
            # HeaderBar starts completely pure: ONLY the centered GEM logo box (0 pins revealed by default)
            self.assertEqual([w for w in win.header.get_children() if w is not win.header_center_box], [])
            self.assertIs(win.header.get_custom_title(), win.header_center_box)
            self.assertFalse(win.is_logo_drawer_open())
            self.assertFalse(win.gem_blue_revealer.get_reveal_child())
            self.assertFalse(win.gem_pink_revealer.get_reveal_child())
            self.assertFalse(win._bp_tabs_scroll.get_visible())
            self.assertFalse(win.bp_page_bar.get_visible())

            # Excessive buttons NEVER clutter the Live chip bar; pinning adds them cleanly onto Blue (left) / Pink (right) wings
            chip_children = set(win._bp_chip_bar.get_children())
            for moved in (win.bp_browser_btn, win.bp_intercept_toggle, win.bp_evaluate_btn):
                self.assertNotIn(moved, chip_children)
            for aid in ("browser", "intercept", "evaluate", "dashboard", "evals", "models", "repeater", "fuzzer"):
                win.toggle_pin_shell_app(aid, persist=False)
            for moved in (win.bp_browser_btn, win.bp_intercept_toggle, win.bp_evaluate_btn):
                self.assertIs(moved.get_parent(), win.gem_blue_wing)
            self.assertEqual(
                [b.get_label() for b in win.gem_blue_wing.get_children()],
                ["Browser", "Intercept", "Evaluate", "Dashboard"],
            )
            self.assertEqual(
                [b.get_label() for b in win.gem_pink_wing.get_children()],
                ["Evals", "Models", "Repeater", "Fuzzer"],
            )

            # Clicking the centered GEM logo opens Show Apps Overview; dedicated apps toggle cleanly and return to Canvas
            win.logo_shuffle_btn.clicked()
            self.assertTrue(win.is_logo_drawer_open())
            self.assertEqual(win.layout_mode, "bp_right")
            win.hdr_evals_btn.clicked()
            self.assertEqual(win.bp_stack.get_visible_child_name(), "research")
            self.assertTrue(win.bp_page_bar.get_visible())
            self.assertEqual(win.bp_page_title_lbl.get_text(), "Evals")
            win.hdr_evals_btn.clicked()
            self.assertEqual(win.bp_stack.get_visible_child_name(), "canvas")
            self.assertFalse(win.bp_page_bar.get_visible())
            win.hdr_dashboard_btn.clicked()
            self.assertEqual(win.bp_stack.get_visible_child_name(), "dashboard")
            self.assertTrue(win.bp_page_bar.get_visible())
            win.bp_back_live_btn.clicked()
            self.assertEqual(win.bp_stack.get_visible_child_name(), "canvas")
            self.assertFalse(win.bp_page_bar.get_visible())
            win.logo_shuffle_btn.clicked()
            self.assertFalse(win.is_logo_drawer_open())
            self.assertEqual(win.layout_mode, "bp_right")

            # Default layout is CLI Left | Dedicated Full-Panel App Canvas Right (15 dedicated pages)
            self.assertEqual(win.layout_mode, "bp_right")
            self.assertIs(win.pane_a.get_child1(), win.center_console)
            self.assertIs(win.pane_a.get_child2(), win.bp_panel)
            expected_tabs = [
                "canvas", "live", "dashboard", "graphs", "wordchart", "decks", "systat",
                "publisher", "artline", "draw", "scan", "first_word", "sid_debug", "app_library", "idea_vault", "capture", "help",
                "live_monitor", "presentation_team", "vdi",
                "optics", "automaton", "sunburst", "discordance", "evaluate",
                "intercept", "repeater", "fuzzer", "research", "rack", "rome_os", "cern_hci", "storage", "terminal", "zoe", "research_partner", "lume", "dr_suite", "antigravity", "claude", "codex", "safeconvert", "ablation", "everyome", "oreilly_learn", "gutenberg_library", "ibm", "cisco", "fortinet", "darpa_internet", "huggingface", "github", "model_safety", "app_store", "software_updater", "profiles", "cac_verifier", "netsec_lab", "files", "clock", "calendar", "excel", "os_apps", "logs", "characters", "fonts", "comms", "tracking", "settings",
            ]
            actual_tabs = list(win.bp_tabs.buttons.keys())
            for req_tab in expected_tabs:
                self.assertIn(req_tab, actual_tabs)
            win.activate_shell_app("live")
            self.assertTrue(win.bp_auto_toggle.get_active())
            self.assertEqual(
                list(win.bp_inspector_tabs.buttons.keys()),
                ["summary", "merge"],
            )
            self.assertEqual(
                list(win.bp_dash_tabs.buttons.keys()),
                ["overview", "optics", "sunburst"],
            )
            self.assertIs(win.bp_left_tabs, win.bp_inspector_tabs)
            self.assertIs(win.bp_right_tabs, win.bp_inspector_tabs)
            # Bottom inspector collapses cleanly to maximize table height and expands back on toggle or tab click
            self.assertFalse(win._bp_inspector_collapsed)
            self.assertTrue(win.toggle_bp_inspector(True))
            self.assertFalse(win.bp_inspector_stack.get_visible())
            self.assertFalse(win.toggle_bp_inspector(False))
            self.assertTrue(win.bp_inspector_stack.get_visible())
            self.assertEqual(list(win.blue_tabs.buttons.keys()), ["history", "charts", "summary"])
            self.assertEqual(list(win.pink_tabs.buttons.keys()), ["stream", "research", "rack"])

            # Wide 10px mouse splitters + zero hardcoded surface colors
            from caustic.gtk_app import CSS
            self.assertIn("min-width: 10px;", CSS)
            self.assertIn("min-height: 10px;", CSS)
            self.assertNotIn("background-color", CSS)

            # Ubuntu Desktop Guide Lab drill-down starts on Home (3 clean cards) and slides cleanly
            self.assertEqual(win.lab_nav_stack.get_visible_child_name(), "home")
            win.lab_nav_stack.set_visible_child_name("verify")
            self.assertEqual(win.lab_nav_stack.get_visible_child_name(), "verify")
            win.lab_nav_stack.set_visible_child_name("home")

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

            # Both Blue and Pink open in Ubuntu Baobab Grouped tree mode by default
            self.assertIs(win.blue_tree.get_model(), win.blue_tree_store)
            self.assertIs(win.pink_tree.get_model(), win.pink_tree_store)
            self.assertGreaterEqual(len(win.pink_tree_store), 2)

            # By Model uses 3 clean columns (no scrambled Time column) and plain "correct"/"failed" labels
            self.assertEqual(
                [c.get_title() for c in win.pink_tree.get_columns()],
                ["Model / Case", "Score / Outcome", "Failed / Case"],
            )
            folder_names = [win.pink_tree_store[i][1] for i in range(len(win.pink_tree_store))]
            self.assertEqual(folder_names[0], "steer:m1")
            self.assertEqual(folder_names[1], "base:m1")
            self.assertEqual(win.pink_tree_store[0][3], "1/1 correct")
            self.assertEqual(win.pink_tree_store[0][2], "0 failed")
            self.assertEqual(win.pink_tree_store[1][3], "0/1 correct")
            self.assertEqual(win.pink_tree_store[1][2], "1 failed")

            # Switch both to Flat Stream mode to verify 3-state column sorting
            win.tree_mode_btn.set_active(False)
            win.pink_mode_stream.set_active(True)
            self.assertIs(win.blue_tree.get_model(), win.blue_store)
            self.assertIs(win.pink_tree.get_model(), win.pink_store)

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

            # Sort Pink by Outcome / Mass (col 1): Asc -> MISS before OK; Desc -> OK before MISS; 3rd click -> reset
            mass_col = win.pink_tree.get_column(1)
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

            # Sort Blue by Status (col 3): Asc -> COMMIT before GATHER_MORE; 3rd click -> chronological
            status_col = win.blue_tree.get_column(3)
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

            # System lifecycle records stay in All (blue) and do NOT pollute By Model;
            # live ungraded agent rows group cleanly below evaluated models in By Model
            win.session.append({"phase": "SESSION_INIT", "stream": "both", "message": "init"})
            win.session.append({"phase": "PREREGISTRATION_LOCK", "stream": "both", "message": "locked"})
            win.session.append({
                "phase": "AGY_LIVE_STEP",
                "stream": "both",
                "model": "agy/gemini-4-neon",
                "message": "live step",
            })
            win._poll_events()
            ranked_names = [win.pink_tree_store[i][1] for i in range(len(win.pink_tree_store))]
            self.assertNotIn("session_init", ranked_names)
            self.assertNotIn("preregistration_lock", ranked_names)
            self.assertEqual(ranked_names[-1], "agy/gemini-4-neon")
            self.assertEqual(win.pink_tree_store[len(win.pink_tree_store) - 1][3], "Live agent (1 step)")
            self.assertEqual(win.pink_tree_store[len(win.pink_tree_store) - 1][2], "Active")

            # Full non-blocking Ubuntu-style Terminal Settings window + profiles + custom colors + spacing
            from caustic.terminal_pane import TERMINAL_SCHEMES, parse_custom_env_text
            self.assertIn("Ubuntu (Aubergine)", TERMINAL_SCHEMES)
            self.assertIn("Catppuccin Mocha", TERMINAL_SCHEMES)
            self.assertEqual(parse_custom_env_text("FOO=bar\n# comment\nBAZ=1=2"), {"FOO": "bar", "BAZ": "1=2"})
            win.terminal_pane.apply_prefs({
                "scheme": "Ubuntu (Aubergine)",
                "cell_width_scale": 1.05,
                "cell_height_scale": 1.15,
                "padding_px": 10,
                "show_scrollbar": False,
                "tab_position": "bottom",
            })
            self.assertTrue(win.terminal_pane.save_profile("Aubergine Wide"))
            self.assertIn("Aubergine Wide", win.terminal_pane.term_prefs["profiles"])
            win.terminal_pane.reset_prefs_to_defaults(keep_profiles=True)
            self.assertEqual(win.terminal_pane.term_prefs["scheme"], "System")
            self.assertTrue(win.terminal_pane.load_profile("Aubergine Wide"))
            self.assertEqual(win.terminal_pane.term_prefs["scheme"], "Ubuntu (Aubergine)")
            self.assertTrue(win.terminal_pane.delete_profile("Aubergine Wide"))
            pref_win = win.terminal_pane.open_preferences_dialog()
            self.assertFalse(pref_win.get_modal())
            pref_win.destroy()
        finally:
            win.destroy()
            if old_cfg is None:
                os.environ.pop("CAUSTIC_CONFIG_DIR", None)
            else:
                os.environ["CAUSTIC_CONFIG_DIR"] = old_cfg


if __name__ == "__main__":
    unittest.main()
