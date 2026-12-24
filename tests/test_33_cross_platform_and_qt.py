"""Cross-platform compatibility (Linux/Windows/macOS) and Qt6 workbench tests."""
from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path

from caustic.events import CausticSession
from caustic.platform_compat import (
    default_shell_argv,
    exclusive_file_lock,
    get_available_ram_gb,
    get_mp_context,
    get_os_config_dir,
    get_os_data_dir,
    get_process_rss_mb,
)


class TestPlatformCompatAndIcons(unittest.TestCase):
    def test_cross_platform_helpers_and_locks(self) -> None:
        self.assertGreater(get_available_ram_gb(), 0.0)
        self.assertGreaterEqual(get_process_rss_mb(), 0.0)
        self.assertTrue(get_os_data_dir().name)
        self.assertTrue(get_os_config_dir().name)
        self.assertIsNotNone(get_mp_context())
        self.assertTrue(len(default_shell_argv()) >= 1)
        with tempfile.TemporaryDirectory(prefix="gem_lock_") as tmp:
            lp = Path(tmp) / "test.lock"
            with exclusive_file_lock(lp):
                self.assertTrue(lp.exists())

    def test_windows_and_apple_icons_present(self) -> None:
        icons_dir = Path(__file__).resolve().parent.parent / "src" / "caustic" / "icons"
        for name in ("gem-icon.svg", "gem-icon.png", "gem-icon.ico", "gem-icon.icns"):
            p = icons_dir / name
            self.assertTrue(p.is_file(), f"Missing platform icon: {name}")
            self.assertGreater(p.stat().st_size, 200)
        # Verify Apple ICNS magic header
        self.assertEqual((icons_dir / "gem-icon.icns").read_bytes()[:4], b"icns")

    def test_qt6_workbench_offscreen(self) -> None:
        try:
            from PySide6 import QtWidgets
        except ImportError:
            try:
                from PyQt6 import QtWidgets  # type: ignore[no-redef]
            except ImportError:
                self.skipTest("Neither PySide6 nor PyQt6 installed")
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from caustic.qt_app import PANEL_ORDERS, GemQtWindow, QtModelSetupDialog

        app = QtWidgets.QApplication.instance() or QtWidgets.QApplication(["gem-test"])
        with tempfile.TemporaryDirectory(prefix="gem_qt_") as tmp:
            sess = CausticSession(session_dir=Path(tmp) / "qt_sess")
            win = GemQtWindow(sess, cwd=tmp)
            try:
                orders = [win.shuffle_panel_order() for _ in range(6)]
                self.assertEqual(set(orders), set(PANEL_ORDERS))
                self.assertEqual(win.panel_order, PANEL_ORDERS[0])
                self.assertFalse(win.blue_drawer.body.isVisible())
                self.assertFalse(win.pink_drawer.body.isVisible())
                dlg = QtModelSetupDialog(win)
                self.assertEqual(dlg.tabs.count(), 5)
                self.assertEqual(dlg.kit_table.rowCount(), 3)
                self.assertEqual(dlg.faq_table.rowCount(), 10)
                dlg.close()
                app.processEvents()
            finally:
                win.close()


if __name__ == "__main__":
    unittest.main()
