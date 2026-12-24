"""Unit tests for GEM Magical Session Merger (`session_absorb.py`) and single-instance IPC."""
from __future__ import annotations

import json
import os
import sqlite3
import tempfile
import unittest
from pathlib import Path

from caustic.session_absorb import (
    absorb_session,
    discover_agy_sessions,
    discover_claude_sessions,
    discover_resumable_sessions,
    get_ipc_eof_offset,
    parse_tmux_panes_output,
    poll_ipc_commands,
    read_live_window,
    register_live_window,
    send_ipc_command,
    unregister_live_window,
)


class SessionAbsorbTests(unittest.TestCase):
    def test_live_window_register_poll_and_stale_cleanup(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            data_dir = Path(tmp)
            sess_dir = data_dir / "sessions" / "s1"
            sess_dir.mkdir(parents=True)

            rec = register_live_window(sess_dir, pid=os.getpid(), data_dir=data_dir)
            self.assertEqual(rec["pid"], os.getpid())
            loaded = read_live_window(data_dir=data_dir)
            self.assertIsNotNone(loaded)
            assert loaded is not None
            self.assertEqual(loaded["session_dir"], str(sess_dir.resolve()))

            off = get_ipc_eof_offset(data_dir)
            cmd = send_ipc_command("OPEN_TAB", {"command": "agy --resume abc", "title": "abc"}, data_dir=data_dir)
            cmds, off2 = poll_ipc_commands(off, data_dir=data_dir)
            self.assertEqual(len(cmds), 1)
            self.assertEqual(cmds[0]["id"], cmd["id"])
            self.assertEqual(cmds[0]["action"], "OPEN_TAB")
            self.assertEqual(cmds[0]["payload"]["command"], "agy --resume abc")
            self.assertGreater(off2, off)
            cmds_again, off3 = poll_ipc_commands(off2, data_dir=data_dir)
            self.assertEqual(cmds_again, [])
            self.assertEqual(off3, off2)

            # Unregistering with a non-matching PID must not clobber active window
            self.assertFalse(unregister_live_window(pid=99999999, data_dir=data_dir))
            self.assertIsNotNone(read_live_window(data_dir=data_dir))
            self.assertTrue(unregister_live_window(pid=os.getpid(), data_dir=data_dir))
            self.assertIsNone(read_live_window(data_dir=data_dir))

            # Stale dead PID is auto-pruned
            register_live_window(sess_dir, pid=99999999, data_dir=data_dir)
            self.assertIsNone(read_live_window(data_dir=data_dir, prune_stale=True))
            self.assertFalse((data_dir / "live_window.json").exists())

    def test_discover_agy_claude_and_tmux(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            # Fake agy home with SQLite conversation_summaries.db
            agy_home = root / "agy"
            agy_home.mkdir()
            db = agy_home / "conversation_summaries.db"
            conn = sqlite3.connect(db)
            conn.execute(
                """
                CREATE TABLE conversation_summaries (
                    conversation_id TEXT PRIMARY KEY,
                    title TEXT,
                    preview TEXT,
                    last_modified_time TEXT,
                    workspace_uris TEXT,
                    parent_conversation_id TEXT,
                    non_top_level INTEGER,
                    killed INTEGER
                )
                """
            )
            conn.execute(
                "INSERT INTO conversation_summaries VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    "0cc8118c-a55b-4c6b-829e-aa693c52b7ab",
                    "GEM Coprocessor Live Training",
                    "continue with plan",
                    "2026-12-24T13:10:00Z",
                    f'["file://{root}"]',
                    "",
                    0,
                    0,
                ),
            )
            # Subagent row should be excluded
            conn.execute(
                "INSERT INTO conversation_summaries VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    "11111111-1111-1111-1111-111111111111",
                    "Child Subagent",
                    "subagent",
                    "2026-12-24T13:15:00Z",
                    f'["file://{root}"]',
                    "0cc8118c-a55b-4c6b-829e-aa693c52b7ab",
                    1,
                    0,
                ),
            )
            conn.commit()
            conn.close()

            agy_rows = discover_agy_sessions(agy_home=agy_home, limit=5)
            self.assertEqual(len(agy_rows), 1)
            self.assertEqual(agy_rows[0]["id"], "0cc8118c-a55b-4c6b-829e-aa693c52b7ab")
            self.assertIn("agy --resume 0cc8118c-a55b-4c6b-829e-aa693c52b7ab", agy_rows[0]["resume_command"])
            self.assertEqual(agy_rows[0]["cwd"], str(root))

            # Fake claude home
            claude_home = root / "claude"
            proj = claude_home / "projects" / "-tmp"
            proj.mkdir(parents=True)
            jfile = proj / "6cf2d5ed-b147-4707-ada7-912967439224.jsonl"
            jfile.write_text(
                json.dumps({"sessionId": "6cf2d5ed-b147-4707-ada7-912967439224", "content": "Audit GEM telemetry"}) + "\n",
                encoding="utf-8",
            )
            claude_rows = discover_claude_sessions(claude_home=claude_home, limit=5)
            self.assertEqual(len(claude_rows), 1)
            self.assertEqual(claude_rows[0]["title"], "Audit GEM telemetry")
            self.assertIn("claude --resume 6cf2d5ed", claude_rows[0]["resume_command"])

            # tmux TSV parser
            tmux_rows = parse_tmux_panes_output(f"research:0.0\tagy\t{root}\t12345\t1798118000\n")
            self.assertEqual(len(tmux_rows), 1)
            self.assertTrue(tmux_rows[0]["zero_restart"])
            self.assertEqual(tmux_rows[0]["resume_command"], "tmux attach-session -t research")

            # Unified discovery + absorb_session single-instance IPC handoff
            data_dir = root / "caustic_data"
            sess_dir = data_dir / "sessions" / "live1"
            sess_dir.mkdir(parents=True)
            all_rows = discover_resumable_sessions(
                agy_home=agy_home, claude_home=claude_home, include_tmux=False
            )
            self.assertEqual(len(all_rows), 2)

            # Without live window -> launch_gui
            res_launch = absorb_session(
                agent="agy",
                data_dir=data_dir,
                agy_home=agy_home,
                claude_home=claude_home,
                include_tmux=False,
            )
            self.assertEqual(res_launch["mode"], "launch_gui")
            self.assertIn("agy --resume 0cc8118c", res_launch["command"])

            # With live window -> ipc_injected (never duplicate window)
            register_live_window(sess_dir, pid=os.getpid(), data_dir=data_dir)
            off = get_ipc_eof_offset(data_dir)
            res_ipc = absorb_session(
                agent="agy",
                data_dir=data_dir,
                agy_home=agy_home,
                claude_home=claude_home,
                include_tmux=False,
            )
            self.assertEqual(res_ipc["mode"], "ipc_injected")
            self.assertEqual(res_ipc["target_pid"], os.getpid())
            cmds, _ = poll_ipc_commands(off, data_dir=data_dir)
            self.assertEqual(len(cmds), 1)
            self.assertEqual(cmds[0]["action"], "OPEN_TAB")
            self.assertIn("agy --resume 0cc8118c", cmds[0]["payload"]["command"])

    def test_gtk_window_single_instance_ipc_opens_tab(self) -> None:
        if not os.environ.get("DISPLAY"):
            self.skipTest("No DISPLAY available for GTK3 IPC tab test")
        from caustic.events import CausticSession
        from caustic.gtk_app import CausticWindow, pump

        with tempfile.TemporaryDirectory() as tmp:
            data_dir = Path(tmp)
            sess = CausticSession(session_dir=data_dir / "sessions" / "ipc-live")
            win = CausticWindow(session=sess, demo_delay_s=0.0, command="sh -c 'sleep 1'")
            try:
                pump(timeout=0.15)
                self.assertIsNotNone(read_live_window(data_dir=data_dir))
                before_tabs = win.terminal_pane.tab_count()
                res = absorb_session(
                    command="sh -c 'echo absorbed_tab'",
                    title="absorbed-cli",
                    data_dir=data_dir,
                )
                self.assertEqual(res["mode"], "ipc_injected")
                win._poll_events()
                pump(timeout=0.15)
                self.assertEqual(win.terminal_pane.tab_count(), before_tabs + 1)
                phases = [ev["phase"] for ev in sess.load_events()]
                self.assertIn("SESSION_ABSORBED", phases)
                ok, _ = sess.verify_chain()
                self.assertTrue(ok)
            finally:
                win.destroy()
                pump(timeout=0.1)
            self.assertIsNone(read_live_window(data_dir=data_dir))

    def test_shared_research_finding_pin_and_bookmark(self) -> None:
        from caustic.events import CausticSession

        with tempfile.TemporaryDirectory() as tmp:
            sess = CausticSession(session_dir=Path(tmp) / "s")
            base = sess.append({"phase": "NOTE", "message": "raw logprob anomaly"})
            pinned = sess.pin_finding(
                "Counterexample F12: llama.cpp SPM vs BPE prepend_scheme",
                "Switching prepend_scheme=always restored 100% PyTorch/Ollama parity.",
                author="agent",
                severity="counterexample",
                linked_seq=base["seq"],
                tags=["f12", "tokenizer"],
            )
            self.assertEqual(pinned["phase"], "RESEARCH_FINDING")
            self.assertTrue(sess.is_bookmarked(pinned["seq"]))
            self.assertTrue(sess.is_bookmarked(base["seq"]))
            findings = sess.list_findings()
            self.assertEqual(len(findings), 1)
            self.assertEqual(findings[0]["author"], "agent")
            ok, n = sess.verify_chain()
            self.assertTrue(ok)
            self.assertEqual(n, 2)


if __name__ == "__main__":
    unittest.main()
