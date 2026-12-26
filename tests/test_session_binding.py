"""Regression tests for GEM live session binding, SQLite string turn_id safety, and GTK live switching."""
from __future__ import annotations

import os
from pathlib import Path
import sys
import tempfile
import time
import unittest

SRC = Path(__file__).resolve().parents[1] / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from caustic.events import CausticSession, list_sessions, resolve_active_session  # noqa: E402
from caustic.session_absorb import read_live_window, register_live_window, send_ipc_command  # noqa: E402
from caustic.storage import _coerce_turn_id  # noqa: E402


class TestStorageStringTurnId(unittest.TestCase):
    def test_coerce_turn_id_handles_labels_and_edge_cases(self) -> None:
        self.assertEqual(_coerce_turn_id(7), 7)
        self.assertEqual(_coerce_turn_id("42"), 42)
        self.assertEqual(_coerce_turn_id("T1"), 1)
        self.assertEqual(_coerce_turn_id("T12_SEED"), 12)
        self.assertEqual(_coerce_turn_id("turn-9"), -9)
        self.assertEqual(_coerce_turn_id("intro", default=5), 5)
        self.assertEqual(_coerce_turn_id(None, default=3), 3)
        self.assertEqual(_coerce_turn_id("", default=4), 4)
        self.assertEqual(_coerce_turn_id(True, default=0), 0)

    def test_session_append_and_get_event_with_string_turn_id(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            sdir = Path(td) / "sessions" / "helium-test"
            sess = CausticSession(session_dir=sdir)
            try:
                ev1 = sess.append({
                    "phase": "LIVE_PROBE_PINK",
                    "stream": "pink",
                    "model": "ollama/gemma4:e4b",
                    "turn_id": "T1",
                    "a_tau": 1,
                    "phi4": 0.861,
                    "message": "string turn_id test",
                })
                ev2 = sess.append({
                    "phase": "ZOE_OBSERVE",
                    "stream": "blue",
                    "model": "agy/gemini-helium-low",
                    "turn_id": "T12_SEED",
                    "message": "seed turn_id test",
                })
                self.assertEqual(sess.store_sync_errors, 0)
                fetched1 = sess.get_event(int(ev1["seq"]))
                fetched2 = sess.get_event(int(ev2["seq"]))
                self.assertIsNotNone(fetched1)
                self.assertIsNotNone(fetched2)
                self.assertEqual(fetched1["turn_id"], "T1")
                self.assertEqual(fetched2["turn_id"], "T12_SEED")
            finally:
                sess.close()

            # Cold re-open must sync from JSONL cleanly without raising ValueError
            reopened = CausticSession(session_dir=sdir)
            try:
                self.assertEqual(reopened.store.count_events(), 2)
                self.assertEqual(reopened.get_event(1)["turn_id"], "T1")
            finally:
                reopened.close()


class TestLiveSessionBindingAndSorting(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.data_dir = Path(self._tmp.name)
        self._saved_env = {
            k: os.environ.get(k)
            for k in ("CAUSTIC_DATA_DIR", "GEM_SESSION", "CAUSTIC_SESSION")
        }
        os.environ["CAUSTIC_DATA_DIR"] = str(self.data_dir)
        os.environ.pop("GEM_SESSION", None)
        os.environ.pop("CAUSTIC_SESSION", None)

    def tearDown(self) -> None:
        for k, v in self._saved_env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        self._tmp.cleanup()

    def test_resolve_active_session_binds_to_live_gui_window(self) -> None:
        gui_dir = self.data_dir / "sessions" / "helium-observer-effect"
        gui_sess = CausticSession(session_dir=gui_dir)
        gui_sess.close()
        register_live_window(gui_dir, pid=os.getpid(), data_dir=self.data_dir)

        resolved = resolve_active_session()
        try:
            self.assertEqual(resolved.session_dir.resolve(), gui_dir.resolve())
        finally:
            resolved.close()

        # Explicit prefer_live_gui=False spawns a brand-new session
        fresh = resolve_active_session(prefer_live_gui=False)
        try:
            self.assertNotEqual(fresh.session_dir.resolve(), gui_dir.resolve())
        finally:
            fresh.close()

        # Explicit session_arg beats live GUI pointer
        explicit_dir = self.data_dir / "sessions" / "explicit-target"
        explicit = resolve_active_session(str(explicit_dir))
        try:
            self.assertEqual(explicit.session_dir.resolve(), explicit_dir.resolve())
        finally:
            explicit.close()

        # GEM_SESSION env beats live GUI pointer
        env_dir = self.data_dir / "sessions" / "env-target"
        os.environ["GEM_SESSION"] = str(env_dir)
        by_env = resolve_active_session()
        try:
            self.assertEqual(by_env.session_dir.resolve(), env_dir.resolve())
        finally:
            by_env.close()

    def test_stale_live_window_pid_pruned_cleanly(self) -> None:
        gui_dir = self.data_dir / "sessions" / "stale-gui"
        register_live_window(gui_dir, pid=99999999, data_dir=self.data_dir)
        resolved = resolve_active_session()
        try:
            self.assertNotEqual(resolved.session_dir.resolve(), gui_dir.resolve())
            self.assertIsNone(read_live_window(data_dir=self.data_dir, prune_stale=False))
        finally:
            resolved.close()

    def test_list_sessions_sorted_by_most_recent_activity(self) -> None:
        base = self.data_dir / "sessions"
        older = CausticSession(session_dir=base / "20261226T202430Z-old")
        older.append({"phase": "NOTE", "message": "older"})
        older.close()

        newer = CausticSession(session_dir=base / "aaa-active-stream")
        newer.append({"phase": "NOTE", "message": "newer"})
        newer.close()

        # Set deterministic mtimes (older < newer) despite reverse alphabetical names
        t_now = time.time()
        os.utime(older.events_path, (t_now - 60.0, t_now - 60.0))
        os.utime(newer.events_path, (t_now, t_now))

        rows = list_sessions(base_dir=base)
        self.assertEqual([r["session_id"] for r in rows], ["aaa-active-stream", "20261226T202430Z-old"])
        self.assertGreater(rows[0]["mtime_ns"], rows[1]["mtime_ns"])


class TestGtkSwitchSessionLive(unittest.TestCase):
    def test_gtk_switch_session_live_tail_and_string_turn_click(self) -> None:
        if not os.environ.get("DISPLAY"):
            self.skipTest("No DISPLAY available for GTK3 live session test")
        import gi

        gi.require_version("Gtk", "3.0")
        from gi.repository import Gtk  # noqa: E402
        from caustic.gtk_app import CausticWindow  # noqa: E402

        with tempfile.TemporaryDirectory() as td:
            data_dir = Path(td)
            saved_env = {
                k: os.environ.get(k)
                for k in ("CAUSTIC_DATA_DIR", "GEM_SESSION", "CAUSTIC_SESSION")
            }
            os.environ["CAUSTIC_DATA_DIR"] = str(data_dir)
            os.environ.pop("GEM_SESSION", None)
            os.environ.pop("CAUSTIC_SESSION", None)
            win = None
            try:
                s1_dir = data_dir / "sessions" / "initial-session"
                s2_dir = data_dir / "sessions" / "helium-observer-effect"
                s2 = CausticSession(session_dir=s2_dir)
                s2.append({
                    "phase": "LIVE_PROBE_PINK",
                    "stream": "pink",
                    "model": "ollama/gemma4:e4b",
                    "turn_id": "T1",
                    "a_tau": 1,
                    "phi4": 0.861,
                    "message": "pre-existing pink turn",
                })
                s2.close()

                win = CausticWindow(CausticSession(session_dir=s1_dir), demo_delay_s=0.0, cwd=str(data_dir))
                while Gtk.events_pending():
                    Gtk.main_iteration()

                # Header invariant must stay clean
                self.assertEqual([w for w in win.header.get_children() if w is not win.logo_shuffle_btn], [])

                # Switch via IPC command to s2_dir and verify live window pointer updates
                send_ipc_command("SWITCH_SESSION", {"session_dir": str(s2_dir)}, data_dir=data_dir)
                win._poll_events()
                while Gtk.events_pending():
                    Gtk.main_iteration()

                self.assertEqual(win.session.session_dir.resolve(), s2_dir.resolve())
                self.assertEqual(len(win.events), 1)
                lw = read_live_window(data_dir=data_dir, prune_stale=False)
                self.assertIsNotNone(lw)
                self.assertEqual(Path(lw["session_dir"]).resolve(), s2_dir.resolve())

                # Clicking/formatting the string turn_id='T1' event must not crash
                formatted = win._format_lazy_event(1)
                self.assertIn("T1", formatted)

                # External append after switch must stream live via _poll_events()
                ext = resolve_active_session()
                try:
                    self.assertEqual(ext.session_dir.resolve(), s2_dir.resolve())
                    ext.append({
                        "phase": "ZOE_OBSERVE",
                        "stream": "blue",
                        "model": "agy/gemini-helium-low",
                        "turn_id": "T2",
                        "message": "streamed after switch",
                    })
                finally:
                    ext.close()

                win._poll_events()
                while Gtk.events_pending():
                    Gtk.main_iteration()
                self.assertEqual(len(win.events), 2)
                self.assertEqual(win.events[-1]["turn_id"], "T2")
            finally:
                if win is not None:
                    try:
                        win.destroy()
                        while Gtk.events_pending():
                            Gtk.main_iteration()
                    except Exception:
                        pass
                for k, v in saved_env.items():
                    if v is None:
                        os.environ.pop(k, None)
                    else:
                        os.environ[k] = v


if __name__ == "__main__":
    unittest.main()
