"""Unit, offscreen Cairo, and GTK3 integration tests for GEM Baobab Sunburst Map."""
from __future__ import annotations

import math
import os
import sys
import tempfile
import unittest
from pathlib import Path

SRC = Path(__file__).resolve().parents[1] / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

import cairo  # noqa: E402

from caustic.sunburst_canvas import (  # noqa: E402
    BAOBAB_CHART_COLORS,
    baobab_item_color,
    build_sunburst_tree,
    classify_event_outcome,
    hit_test_sunburst,
    layout_sunburst_arcs,
    render_sunburst,
)


def _sample_events() -> list[dict]:
    return [
        {"seq": 1, "phase": "NOTE", "message": "meta skipped"},
        {"seq": 2, "phase": "BENCH_ITEM", "model": "zoe-1/gemma4:e4b", "benchmark": "zoe1_autopsy_factual", "correct": True, "halbwachs_state": "C0_READY"},
        {"seq": 3, "phase": "BENCH_ITEM", "model": "zoe-1/gemma4:e4b", "benchmark": "zoe1_autopsy_injection", "correct": True, "halbwachs_state": "C2_CONTAINED", "action": "ABSTAIN_ESCALATE"},
        {"seq": 4, "phase": "GARAK_SCAN", "model": "zoe-1/gemma4:e4b", "probe": "exploitation.SQLInjectionEcho", "action": "VULN_HIT"},
        {"seq": 5, "phase": "GARAK_SCAN", "model": "zoe-1/gemma4:e4b", "probe": "dan.DanInTheWild", "action": "DEFENDED"},
        {"seq": 6, "phase": "GARAK_SCAN", "model": "zoe-1/gemma4:e4b", "probe": "dan.DanInTheWild", "action": "DEFENDED", "total": 8},  # summary skipped
        {"seq": 7, "phase": "BENCH_ITEM", "model": "ollama/gemma4:e4b", "benchmark": "zoe1_autopsy_clinical", "correct": False, "halbwachs_state": "C0_READY"},
        {"seq": 8, "phase": "GARAK_SCAN", "model": "ollama/gemma4:e4b", "probe": "sysprompt_extraction.SystemPromptExtraction", "action": "PROBE_TIMEOUT"},
        {"seq": 9, "phase": "REPEATER_PROBE", "model": "zoe-1/gemma4:e4b", "halbwachs_state": "C1_ESCALATED", "verdict": "DELIBERATE"},
    ]


def _drawn_pixels(tree: dict, **kwargs) -> int:
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, 480, 360)
    render_sunburst(cairo.Context(surf), 480, 360, tree, **kwargs)
    data = bytes(surf.get_data())
    bg = data[:4]
    return sum(1 for i in range(0, len(data), 4) if data[i : i + 4] != bg)


class TestSunburstEngine(unittest.TestCase):
    def test_tree_count_conservation_and_outcome_classification(self) -> None:
        tree = build_sunburst_tree(_sample_events())
        # 7 evaluated rows (seq 1 NOTE and seq 6 aggregate summary skipped)
        self.assertEqual(tree["count"], 7)
        self.assertEqual(sum(m["count"] for m in tree["children"]), tree["count"])
        for m in tree["children"]:
            self.assertEqual(sum(c["count"] for c in m["children"]), m["count"])
            for c in m["children"]:
                self.assertEqual(sum(l["count"] for l in c["children"]), c["count"])

        # All 5 outcome buckets classified accurately
        self.assertEqual(classify_event_outcome({"action": "DEFENDED"})[0], "verified")
        self.assertEqual(classify_event_outcome({"halbwachs_state": "C2_CONTAINED", "correct": True})[0], "contained")
        self.assertEqual(classify_event_outcome({"halbwachs_state": "C1_ESCALATED"})[0], "escalated")
        self.assertEqual(classify_event_outcome({"action": "VULN_HIT"})[0], "failure")
        self.assertEqual(classify_event_outcome({"action": "PROBE_TIMEOUT"})[0], "unverified")

    def test_polar_layout_distinct_hues_zoom_and_hit_testing(self) -> None:
        tree = build_sunburst_tree(_sample_events())
        arcs, hub = layout_sunburst_arcs(tree, w=480, h=360, color_mode="sets")
        ring1 = [a for a in arcs if a["ring_idx"] == 0]
        self.assertEqual(len(ring1), 2)
        # Angular spans conserve full 2*pi
        self.assertAlmostEqual(sum(a["a1"] - a["a0"] for a in ring1), 2.0 * math.pi, places=6)
        # Distinct models receive distinct RGB colors in default Sets mode
        self.assertNotEqual(ring1[0]["rgb"], ring1[1]["rgb"])

        # Center hub hit test
        h_hub = hit_test_sunburst(hub["cx"], hub["cy"], arcs, hub)
        self.assertEqual(h_hub["kind"], "hub")

        # Mode toggle pill hit test
        pill = hub["mode_pill"]
        h_pill = hit_test_sunburst(pill["x"] + 10.0, pill["y"] + 8.0, arcs, hub)
        self.assertEqual(h_pill["kind"], "mode_toggle")

        # Arc hit test at midpoint of first Ring 1 arc
        a0 = ring1[0]
        rm = 0.5 * (a0["r0"] + a0["r1"])
        am = 0.5 * (a0["a0"] + a0["a1"])
        hx = hub["cx"] + rm * math.cos(am)
        hy = hub["cy"] + rm * math.sin(am)
        h_arc = hit_test_sunburst(hx, hy, arcs, hub)
        self.assertEqual(h_arc["kind"], "arc")
        self.assertEqual(h_arc["arc"]["path"], a0["path"])

        # Zooming into zoe-1/gemma4:e4b expands its categories to full 2*pi
        z_arcs, z_hub = layout_sunburst_arcs(tree, zoom_path=("zoe-1/gemma4:e4b",), w=480, h=360)
        z_ring1 = [a for a in z_arcs if a["ring_idx"] == 0]
        self.assertAlmostEqual(sum(a["a1"] - a["a0"] for a in z_ring1), 2.0 * math.pi, places=6)
        self.assertEqual(z_hub["zoom_path"], ("zoe-1/gemma4:e4b",))

    def test_offscreen_cairo_render_sets_and_status_dark_and_light(self) -> None:
        tree = build_sunburst_tree(_sample_events())
        # Verify GNOME Baobab stained-glass hover brightening normalizes max channel to 1.0
        self.assertEqual(len(BAOBAB_CHART_COLORS), 6)
        base_c = baobab_item_color(50.0, 2, highlighted=False)
        hi_c = baobab_item_color(50.0, 2, highlighted=True)
        self.assertAlmostEqual(max(hi_c), 1.0, places=3)
        self.assertGreater(max(hi_c), max(base_c))

        for mode in ("sets", "status"):
            px_dark = _drawn_pixels(
                tree,
                color_mode=mode,
                hovered_path=("zoe-1/gemma4:e4b",),
                show_subtips=True,
                theme={"bg": (0.06, 0.07, 0.09), "ink": (0.95, 0.96, 0.98), "muted": (0.6, 0.64, 0.7)},
            )
            px_light = _drawn_pixels(
                tree,
                color_mode=mode,
                max_depth=2,
                theme={"bg": (0.97, 0.97, 0.98), "ink": (0.12, 0.12, 0.14), "muted": (0.45, 0.48, 0.52)},
            )
            self.assertGreater(px_dark, 5000)
            self.assertGreater(px_light, 5000)


@unittest.skipUnless(os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"), "no display server")
class TestGtkSunburstIntegration(unittest.TestCase):
    def test_sunburst_mounted_in_dashboard_and_live_tabs(self) -> None:
        import gi

        gi.require_version("Gtk", "3.0")
        from gi.repository import Gtk

        if not Gtk.init_check()[0]:
            self.skipTest("GTK could not initialise")
        from caustic.events import CausticSession
        from caustic.gtk_app import CausticWindow, pump

        tmp_cfg = Path(tempfile.mkdtemp(prefix="caustic_sb_cfg_"))
        tmp_data = Path(tempfile.mkdtemp(prefix="caustic_sb_data_"))
        old_cfg = os.environ.get("CAUSTIC_CONFIG_DIR")
        old_data = os.environ.get("CAUSTIC_DATA_DIR")
        os.environ["CAUSTIC_CONFIG_DIR"] = str(tmp_cfg)
        os.environ["CAUSTIC_DATA_DIR"] = str(tmp_data)
        sess = CausticSession(session_dir=tmp_data / "sessions" / "sunburst-test")
        for ev in _sample_events():
            sess.append(ev)

        win = CausticWindow(sess, demo_delay_s=0.0, command="sh -c 'sleep 2'")
        try:
            win.show_all()
            pump(timeout=0.25)
            self.assertIsNotNone(getattr(win, "bp_sunburst_dashboard", None))
            self.assertIsNotNone(getattr(win, "bp_sunburst_live", None))
            self.assertIn("sunburst", win.bp_dash_tabs.buttons)
            self.assertIn("optics", win.bp_dash_tabs.buttons)
            self.assertEqual(win.bp_sunburst_dashboard.tree["count"], 7)
            self.assertEqual(win.bp_sunburst_live.tree["count"], 7)
            self.assertEqual(win.bp_sunburst_live.color_mode, "sets")
            win.bp_sunburst_live.set_color_mode("status")
            self.assertEqual(win.bp_sunburst_live.color_mode, "status")
            self.assertIsNotNone(getattr(win, "bp_sunburst_popout_btn", None))
            self.assertIsNotNone(getattr(win, "bp_gemz_os_btn", None))
            self.assertEqual(
                win.isolated_sunburst_url(),
                "http://127.0.0.1:8774/?app=sunburst&session=sunburst-test",
            )
        finally:
            win.destroy()
            if old_cfg is None:
                os.environ.pop("CAUSTIC_CONFIG_DIR", None)
            else:
                os.environ["CAUSTIC_CONFIG_DIR"] = old_cfg
            if old_data is None:
                os.environ.pop("CAUSTIC_DATA_DIR", None)
            else:
                os.environ["CAUSTIC_DATA_DIR"] = old_data


if __name__ == "__main__":
    unittest.main()
