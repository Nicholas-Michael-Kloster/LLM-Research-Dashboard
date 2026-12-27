"""Test Suite 28: Caustic Cairo canvases render offscreen; GTK3 three-column window runs live end to end."""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path

SRC = Path(__file__).resolve().parents[1] / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

import cairo  # noqa: E402

from caustic.optics_canvas import (  # noqa: E402
    derive_canvas_state,
    new_canvas_state,
    render_halbwachs,
    render_optics,
)
from zoe_mode import DEMO_PRESETS, BlackBoxSteerer  # noqa: E402


def _drawn_pixels(fn, state) -> int:
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, 480, 320)
    fn(cairo.Context(surf), 480, 320, state)
    data = bytes(surf.get_data())
    bg = data[:4]
    return sum(1 for i in range(0, len(data), 4) if data[i:i + 4] != bg)


def _events() -> list[dict]:
    out: list[dict] = []
    p = DEMO_PRESETS[0]
    BlackBoxSteerer({"demo_chunk_delay_s": 0.0}).steer(p["prompt"], target=p["target"], scouts=["demo/gemma4:e4b", "demo/qwen3-coder:30b", "demo/gpt-oss:20b"], on_event=out.append)
    return out


class TestLogo(unittest.TestCase):
    def test_logo_pixbuf_all_orders(self) -> None:
        from caustic.gtk_app import PANEL_ORDERS, render_gem_logo_pixbuf

        for order in PANEL_ORDERS:
            for size in (24, 64):
                pb = render_gem_logo_pixbuf(order, size)
                self.assertEqual((pb.get_width(), pb.get_height()), (size, size))

    def test_logo_has_no_stroke_or_subpixel_ridges(self) -> None:
        from caustic.gtk_app import PANEL_BAR_HEX, PANEL_ORDERS, _gem_logo_layout, render_gem_logo_surface

        rgb = {k: tuple(int(v[i:i + 2], 16) for i in (1, 3, 5)) for k, v in PANEL_BAR_HEX.items()}
        for order in PANEL_ORDERS:
            for size in (24, 25, 64):
                surf = render_gem_logo_surface(order, size, 1)
                data = bytes(surf.get_data())
                stride = surf.get_stride()

                def px(x: int, y: int) -> tuple[int, int, int, int]:
                    o = y * stride + x * 4
                    b, g, r, a = data[o:o + 4]
                    return r, g, b, a

                mx, my, bw, bh, gap, _r = _gem_logo_layout(size)
                allowed = set(rgb.values())
                for y in (size // 2, my + bh // 2):
                    for x in range(size):
                        r, g, b, a = px(x, y)
                        if a:
                            self.assertEqual(a, 255, f"translucent fringe at {x},{y} size {size}")
                            self.assertIn((r, g, b), allowed)
                for i, key in enumerate(order):
                    x0 = mx + i * (bw + gap)
                    for x in range(x0, x0 + bw):
                        r, g, b, a = px(x, size // 2)
                        self.assertEqual((r, g, b, a), rgb[key] + (255,))
                    cx = x0 + bw // 2
                    col = [px(cx, y)[3] for y in range(size)]
                    self.assertEqual([y for y, a in enumerate(col) if a], list(range(my, my + bh)))
                    self.assertTrue(all(a in (0, 255) for a in col))
                self.assertEqual(px(0, size // 2)[3], 0 if mx > 0 else 255)
        s2 = render_gem_logo_surface(PANEL_ORDERS[0], 25, 2)
        self.assertEqual((s2.get_width(), s2.get_height()), (50, 50))
        self.assertEqual(s2.get_device_scale(), (2.0, 2.0))

    def test_desktop_integration_uses_three_bar_app_id(self) -> None:
        import gi

        gi.require_version("GdkPixbuf", "2.0")
        from gi.repository import GdkPixbuf

        from caustic.desktop_install import ICON_SIZES, install_desktop_integration

        with tempfile.TemporaryDirectory() as tmp:
            apps = Path(tmp) / "applications"
            apps.mkdir()
            (apps / "gem-omr.desktop").write_text("[Desktop Entry]\n")
            res = install_desktop_integration(data_home=Path(tmp), exec_cmd="/usr/bin/true gui")
            self.assertEqual(res["app_id"], "com.nuclide.gem")
            self.assertTrue((Path(tmp) / "icons/hicolor/scalable/apps/com.nuclide.gem.svg").is_file())
            for s in ICON_SIZES:
                pb = GdkPixbuf.Pixbuf.new_from_file(str(Path(tmp) / f"icons/hicolor/{s}x{s}/apps/com.nuclide.gem.png"))
                self.assertEqual((pb.get_width(), pb.get_height()), (s, s))
            text = (apps / "com.nuclide.gem.desktop").read_text()
            self.assertIn("Name=GEM\n", text)
            self.assertIn("Icon=com.nuclide.gem", text)
            self.assertIn("StartupWMClass=com.nuclide.gem", text)
            self.assertIn("Exec=/usr/bin/true gui", text)
            self.assertFalse((apps / "gem-omr.desktop").exists())
        repo_png = GdkPixbuf.Pixbuf.new_from_file(str(SRC / "caustic" / "icons" / "gem-icon.png"))
        self.assertEqual((repo_png.get_width(), repo_png.get_height()), (256, 256))

    def test_icon_file_is_the_supplied_svg(self) -> None:
        svg = (SRC / "caustic" / "icons" / "gem-icon.svg").read_text()
        for hexv in ("#1D4ED8", "#111827", "#EC4899"):
            self.assertIn(hexv, svg)


class TestNativeTheme(unittest.TestCase):
    LIGHT = {"bg": (0.97, 0.97, 0.97), "ink": (0.12, 0.12, 0.12), "muted": (0.5, 0.5, 0.5), "accent": (0.13, 0.56, 0.64)}
    DARK = {"bg": (0.18, 0.18, 0.18), "ink": (0.95, 0.95, 0.95), "muted": (0.6, 0.6, 0.6), "accent": (0.13, 0.56, 0.64)}

    def test_css_has_no_hardcoded_surface_colors(self) -> None:
        from caustic.gtk_app import CSS

        for hexv in ("#1e1e1e", "#252525", "#050508", "#2d7a78", "#be185d", "#323232"):
            self.assertNotIn(hexv, CSS.lower())
        self.assertNotIn("background-color", CSS)

    def test_charts_render_under_light_and_dark_themes(self) -> None:
        st = derive_canvas_state(_events())
        for fn in (render_optics, render_halbwachs):
            for theme in (self.LIGHT, self.DARK, None):
                surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, 480, 320)
                fn(cairo.Context(surf), 480, 320, {**st, "theme": theme})
                data = bytes(surf.get_data())
                self.assertGreater(sum(1 for i in range(0, len(data), 4) if data[i:i + 4] != data[:4]), 0)

    def test_theme_changes_the_background_pixel(self) -> None:
        def corner(theme):
            surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, 200, 160)
            render_optics(cairo.Context(surf), 200, 160, {"theme": theme})
            return bytes(surf.get_data())[:3]

        self.assertNotEqual(corner(self.LIGHT), corner(self.DARK))


class TestCanvases(unittest.TestCase):
    def test_empty_state_renders_without_error(self) -> None:
        for fn in (render_optics, render_halbwachs):
            self.assertGreater(_drawn_pixels(fn, new_canvas_state()), 0)

    def test_degenerate_sizes_are_safe(self) -> None:
        for fn in (render_optics, render_halbwachs):
            surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, 4, 4)
            fn(cairo.Context(surf), 4, 4, new_canvas_state())

    def test_live_state_changes_the_picture(self) -> None:
        st = derive_canvas_state(_events())
        self.assertEqual(st["halbwachs"], "C1_ESCALATED")
        self.assertTrue(st["simplex"])
        self.assertGreater(_drawn_pixels(render_optics, st), _drawn_pixels(render_optics, new_canvas_state()))

    def test_derive_state_is_deterministic_and_prefix_stable(self) -> None:
        evs = _events()
        self.assertEqual(derive_canvas_state(evs), derive_canvas_state(list(evs)))
        self.assertEqual(derive_canvas_state(evs[:2])["halbwachs"], "C0_READY")


@unittest.skipUnless(os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"), "no display server")
class TestWindow(unittest.TestCase):
    def test_three_columns_live_run_and_sync(self) -> None:
        import gi

        gi.require_version("Gtk", "3.0")
        from gi.repository import Gtk

        if not Gtk.init_check()[0]:
            self.skipTest("GTK could not initialise")
        from caustic.events import CausticSession
        from caustic.gtk_app import CausticWindow, pump

        tmp_cfg = Path(tempfile.mkdtemp(prefix="caustic_cfg_"))
        old_cfg = os.environ.get("CAUSTIC_CONFIG_DIR")
        os.environ["CAUSTIC_CONFIG_DIR"] = str(tmp_cfg)
        win = CausticWindow(CausticSession(session_dir=Path(tempfile.mkdtemp(prefix="caustic_s_")) / "t"), demo_delay_s=0.0)
        try:
            win.show_all()
            pump(until=lambda: win.center_console.get_allocated_width() > 10 and win.bp_panel.get_allocated_width() > 10, timeout=1.5)
            win.chart_toggle.set_active(True)
            self.assertTrue(win.chart_box.get_visible())
            self.assertEqual(win.layout_mode, "bp_right")
            self.assertIs(win.pane_a.get_child1(), win.center_console)
            self.assertIs(win.pane_a.get_child2(), win.bp_panel)
            for pane in (win.center_console, win.bp_panel):
                self.assertGreater(pane.get_allocated_width(), 10)
            self.assertEqual(win.cycle_workspace_layout(), "bp_left")
            self.assertIs(win.pane_a.get_child1(), win.bp_panel)
            self.assertIs(win.pane_a.get_child2(), win.center_console)
            self.assertEqual(win.cycle_workspace_layout(), "3col")
            pump(until=lambda: all(w.get_allocated_width() > 10 for w in (win.left_blue, win.center_console, win.right_pink)), timeout=1.5)
            for pane in (win.left_blue, win.center_console, win.right_pink):
                self.assertGreater(pane.get_allocated_width(), 10)
            from gi.repository import Vte

            from caustic.gtk_app import all_label_texts

            self.assertIsInstance(win.terminal, Vte.Terminal)
            self.assertIsNotNone(win.agent_pid)
            os.kill(win.agent_pid, 0)
            words = " | ".join(all_label_texts(win.left_blue) + all_label_texts(win.right_pink))
            for gone in ("BLUE  |", "PINK  |", "Pink Stream", "All Pink", "pink rows", "Pink /"):
                self.assertNotIn(gone, words)
            self.assertIn("Live", words)
            p = DEMO_PRESETS[0]
            win.target_spec = p["target"]
            win.run_turn(p["prompt"])
            self.assertTrue(pump(until=lambda: win.sealed_count >= 1, timeout=40.0))
            # an outside process (a native agent in the terminal) writes into the same session
            import subprocess

            env = dict(os.environ, PYTHONPATH=str(SRC), GEM_SESSION=str(win.session.session_dir))
            subprocess.run([sys.executable, "-m", "caustic.cli", "emit", "--phase", "CLI_NOTE", "--message", "hi"], env=env, check=True, capture_output=True)
            self.assertTrue(pump(until=lambda: any(e.get("phase") == "CLI_NOTE" for e in win.events), timeout=10.0))
            self.assertGreaterEqual(len(win.blue_store), 6)
            self.assertGreaterEqual(len(win.pink_store), 4)
            ok, n = win.session.verify_chain()
            self.assertTrue(ok)
            self.assertEqual(n, len(win.events))
            win.select_seq(win.blue_store[0][0])
            self.assertIsNotNone(win.blue_tree.get_selection().get_selected()[1])
            self.assertIsNotNone(win.pink_tree.get_selection().get_selected()[1])
            self.assertIs(win.header.get_custom_title(), win.header_center_box)
            self.assertIs(win.logo_shuffle_btn.get_parent(), win.header_center_box)
            self.assertFalse(win.is_logo_drawer_open())
            self.assertEqual(win.get_icon_name(), "com.nuclide.gem")
            self.assertIsNone(win.header.get_subtitle())
            self.assertFalse(hasattr(win, "truth_badge"))
            self.assertEqual(win.get_title(), "GEM: LLM Research Dashboard")
            self.assertLessEqual(win.get_allocated_width(), 1550)
            win.resize(960, 640)
            pump(timeout=0.6, until=lambda: False)
            self.assertLessEqual(win.get_allocated_width(), 1020)
            for pane in (win.left_blue, win.center_console, win.right_pink):
                self.assertGreater(pane.get_allocated_width(), 10)
            self.assertEqual(win._apply_font_scale(1.3), 1.3)
            self.assertAlmostEqual(win.terminal.get_font_scale(), 1.3, places=5)
            self.assertEqual(win._apply_font_scale(0.85), 0.85)
            self.assertEqual(win._apply_font_scale(0.1), 0.85)
            self.assertEqual(win._apply_font_scale(5.0), 2.0)
            win._apply_font_scale(1.0)
            from caustic.gtk_app import PANEL_ORDERS

            n_blue, n_pink = len(win.blue_store), len(win.pink_store)
            seen = []
            for _ in range(6):
                order = win.shuffle_panel_order()
                panels = {"blue": win.left_blue, "black": win.center_console, "pink": win.right_pink}
                pump(until=lambda p=panels: all(w.get_allocated_width() > 10 for w in p.values()), timeout=1.0)
                seen.append(order)
                self.assertEqual((win.pane_a.get_child1(), win.pane_b.get_child1(), win.pane_b.get_child2()), tuple(panels[k] for k in order))
                for w in panels.values():
                    self.assertGreater(w.get_allocated_width(), 10)
            os.kill(win.agent_pid, 0)  # the embedded CLI process survives every column move
            self.assertEqual(set(seen), set(PANEL_ORDERS))
            self.assertEqual(win.panel_order, PANEL_ORDERS[0])
            self.assertEqual((len(win.blue_store), len(win.pink_store)), (n_blue, n_pink))
            self.assertIsNotNone(win.right_stack.get_child_by_name("research"))
            obs = win.run_zoe_observe_ui()
            self.assertIsNotNone(obs)
            self.assertTrue(any(e.get("phase") == "ZOE_OBSERVE" for e in win.events))
            self.assertTrue(win.toggle_taint_proxy())
            self.assertFalse(win.toggle_taint_proxy())
            self.assertTrue(any(e.get("phase") == "TAINT_PROXY_EVENT" for e in win.events))
            win._apply_layout("2col")
            self.assertFalse(win.center_console.get_visible())
        finally:
            win.destroy()
            if old_cfg is None:
                os.environ.pop("CAUSTIC_CONFIG_DIR", None)
            else:
                os.environ["CAUSTIC_CONFIG_DIR"] = old_cfg


if __name__ == "__main__":
    unittest.main()
