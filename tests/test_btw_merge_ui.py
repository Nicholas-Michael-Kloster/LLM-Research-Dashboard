"""Unit and GTK integration tests for GEM Workbench Merge /btw button and You Are Here markers."""
from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

SRC = Path(__file__).resolve().parents[1] / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from caustic.session_absorb import (  # noqa: E402
    annotate_resumable_sessions,
    detect_tab_session_markers,
)
from caustic.terminal_pane import (  # noqa: E402
    TerminalPane,
    _sanitize_btw_prompt,
    fetch_btw_merge_payload,
    scan_pending_btw_inbox,
)

AGY_BTW_BIN = Path("/home/cowboy/bin/agy-btw-merge")


class _RecordingVte:
    """Minimal VTE stand-in capturing exact feed_child byte chunks."""

    def __init__(self) -> None:
        self.chunks: list[bytes] = []
        self.focused = False

    def grab_focus(self) -> None:
        self.focused = True

    def feed_child(self, data: bytes) -> None:
        self.chunks.append(bytes(data))


class TestBtwMergeBridge(unittest.TestCase):
    def test_sanitize_btw_prompt_removes_em_dash_and_newlines(self) -> None:
        raw = "Merge \u2014 this\ninto\r\nmain   thread"
        out = _sanitize_btw_prompt(raw)
        self.assertNotIn("\u2014", out)
        self.assertNotIn("\n", out)
        self.assertNotIn("\r", out)
        self.assertEqual(out, "Merge -- this into main thread")

    def test_fetch_btw_merge_payload_auto_stage_and_reuse(self) -> None:
        if not AGY_BTW_BIN.is_file():
            self.skipTest("/home/cowboy/bin/agy-btw-merge not installed")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            inbox = root / "inbox"
            app_data = root / "app_data"
            parent_id = "0cc8118c-a55b-4c6b-829e-aa693c52b7ab"
            btw_id = "857d1d52-9104-44f1-a79d-8bb8e4420b4e"
            logs = app_data / "brain" / btw_id / ".system_generated" / "logs"
            logs.mkdir(parents=True)
            (logs / "transcript.jsonl").write_text(
                "\n".join([
                    json.dumps({
                        "step_index": 1,
                        "type": "USER_INPUT",
                        "content": (
                            f"parent conversation's artifact directory (/tmp/brain/{parent_id}) "
                            "<USER_REQUEST>Wire Merge /btw button in GEM</USER_REQUEST>"
                        ),
                    }),
                    json.dumps({
                        "step_index": 2,
                        "type": "PLANNER_RESPONSE",
                        "response": "Ready for main thread GUI wiring.",
                    }),
                ]) + "\n",
                encoding="utf-8",
            )
            env = {
                "PATH": os.environ.get("PATH", ""),
                "AGY_BTW_MERGE_DIR": str(inbox),
                "ANTIGRAVITY_APP_DATA_DIR": str(app_data),
            }
            p1 = fetch_btw_merge_payload(bin_path=AGY_BTW_BIN, env=env)
            self.assertTrue(p1["ok"], p1)
            self.assertFalse(p1["already_staged"])
            self.assertEqual(p1["parent_conversation_id"], parent_id)
            self.assertEqual(p1["escape_sequence"], "\x1b")
            self.assertIn(f"consume --parent {parent_id}", p1["prompt_text"])

            p2 = fetch_btw_merge_payload(bin_path=AGY_BTW_BIN, env=env)
            self.assertTrue(p2["ok"], p2)
            self.assertTrue(p2["already_staged"])
            self.assertEqual(p2["merge_ids"], p1["merge_ids"])

    def test_fetch_btw_merge_payload_fail_open_missing_binary(self) -> None:
        res = fetch_btw_merge_payload(bin_path="/nonexistent/agy-btw-merge-missing")
        self.assertFalse(res["ok"])
        self.assertIn("not found", res["error"])

    def test_send_escape_then_prompt_exact_sequence(self) -> None:
        rec = _RecordingVte()
        ok = TerminalPane.send_escape_then_prompt(
            None,  # type: ignore[arg-type]
            "Merge \u2014 staged\npacket",
            escape_sequence="\x1b",
            delay_ms=0,
            terminal=rec,
        )
        self.assertTrue(ok)
        self.assertTrue(rec.focused)
        self.assertEqual(rec.chunks, [b"\x1b", b"Merge -- staged packet", b"\r"])

    def test_you_are_here_proc_markers_and_priority_sort(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            proc = Path(tmp) / "proc"
            cur_id = "0cc8118c-a55b-4c6b-829e-aa693c52b7ab"
            tab2_id = "22222222-3333-4444-5555-666666666666"
            ext_id = "99999999-aaaa-bbbb-cccc-dddddddddddd"
            old_id = "11111111-1111-1111-1111-111111111111"

            def _mk_proc(pid: int, ppid: int, comm: str, cmdline: str, fd_target: str | None = None) -> None:
                d = proc / str(pid)
                (d / "fd").mkdir(parents=True)
                (d / "stat").write_text(f"{pid} ({comm}) S {ppid} 1 1 0 0 0\n", encoding="utf-8")
                (d / "cmdline").write_bytes(cmdline.replace(" ", "\x00").encode("utf-8"))
                if fd_target:
                    os.symlink(fd_target, d / "fd" / "71")

            _mk_proc(100, 1, "python3", "python3 -m caustic.cli gui")
            _mk_proc(101, 100, "bash", "/bin/bash")
            _mk_proc(102, 101, "agy.real", "agy.real", f"/home/u/.gemini/antigravity-cli/conversations/{cur_id}.db")
            _mk_proc(201, 100, "bash", "/bin/bash")
            _mk_proc(202, 201, "agy.real", f"agy --resume {tab2_id}")
            _mk_proc(500, 1, "agy.real", "agy.real", f"/home/u/.gemini/antigravity-cli/conversations/{ext_id}.db")

            tabs = [
                {"tab_index": 1, "is_active": True, "pid": 101, "command": "", "title": "Tab 1"},
                {"tab_index": 2, "is_active": False, "pid": 201, "command": "", "title": "Tab 2"},
            ]
            markers = detect_tab_session_markers(tabs, proc_root=proc, gem_pid=100)
            self.assertEqual(markers[cur_id]["location"], "current_tab")
            self.assertEqual(markers[cur_id]["status_badge"], "YOU ARE HERE")
            self.assertEqual(markers[tab2_id]["location"], "open_tab")
            self.assertEqual(markers[tab2_id]["status_badge"], "OPEN IN TAB 2")
            self.assertEqual(markers[ext_id]["location"], "live_external")
            self.assertEqual(markers[ext_id]["status_badge"], "LIVE EXTERNAL")

            raw_rows = [
                {"source": "agy", "id": old_id, "title": "Old", "mtime": 9999.0, "zero_restart": False},
                {"source": "agy", "id": ext_id, "title": "External", "mtime": 100.0, "zero_restart": False},
                {"source": "agy", "id": tab2_id, "title": "Other Tab", "mtime": 50.0, "zero_restart": False},
                {"source": "agy", "id": cur_id, "title": "Active", "mtime": 10.0, "zero_restart": False},
            ]
            annotated = annotate_resumable_sessions(raw_rows, markers)
            self.assertEqual([r["id"] for r in annotated], [cur_id, tab2_id, ext_id, old_id])
            self.assertTrue(annotated[0]["is_current"])
            self.assertTrue(annotated[1]["is_in_gem"])
            self.assertFalse(annotated[2]["is_in_gem"])


@unittest.skipUnless(os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"), "no display server")
class TestGtkMergeBtwAndSessionMarkers(unittest.TestCase):
    def test_merge_btw_button_menu_shortcut_and_you_are_here_session(self) -> None:
        import gi

        gi.require_version("Gtk", "3.0")
        gi.require_version("Gdk", "3.0")
        from gi.repository import Gdk, Gtk

        if not Gtk.init_check()[0]:
            self.skipTest("GTK could not initialise")
        from caustic.events import CausticSession
        from caustic.gtk_app import CausticWindow, pump

        tmp_cfg = Path(tempfile.mkdtemp(prefix="caustic_btw_cfg_"))
        tmp_data = Path(tempfile.mkdtemp(prefix="caustic_btw_data_"))
        old_cfg = os.environ.get("CAUSTIC_CONFIG_DIR")
        old_data = os.environ.get("CAUSTIC_DATA_DIR")
        os.environ["CAUSTIC_CONFIG_DIR"] = str(tmp_cfg)
        os.environ["CAUSTIC_DATA_DIR"] = str(tmp_data)
        sess = CausticSession(session_dir=tmp_data / "sessions" / "btw-test-session")
        # Create a sibling past session so refresh_sessions has multiple rows
        other = CausticSession(session_dir=tmp_data / "sessions" / "older-session")
        other.append({"phase": "NOTE", "stream": "blue", "message": "older"})
        other.close()

        win = CausticWindow(sess, demo_delay_s=0.0, command="sh -c 'sleep 2'")
        try:
            win.show_all()
            pump(timeout=0.25)
            tp = win.terminal_pane
            self.assertIsNotNone(tp)
            assert tp is not None
            self.assertEqual(tp.merge_btw_btn.get_label(), "Merge /btw")
            self.assertFalse(tp.merge_btw_btn.get_visible())
            self.assertIn("Ctrl+Shift+M", tp.merge_btw_btn.get_tooltip_text() or "")
            self.assertIsNotNone(tp._merge_btw_menu_item)

            # Verify refresh_sessions pins and marks the active session as YOU ARE HERE
            win.refresh_sessions()
            self.assertGreaterEqual(len(win.sess_store), 2)
            self.assertIn("YOU ARE HERE", str(win.sess_store[0][0]))
            self.assertIn("btw-test-session", str(win.sess_store[0][0]))
            self.assertEqual(str(win.sess_store[0][5]), "Current")

            # Verify _apply_btw_merge_payload logs SHA-384 BTW_MERGE_TRIGGERED event and updates footer
            ok = win._apply_btw_merge_payload(
                {
                    "ok": True,
                    "already_staged": True,
                    "parent_conversation_id": "0cc8118c-a55b-4c6b-829e-aa693c52b7ab",
                    "merge_ids": ["btw-test-001"],
                    "titles": ["Test Merge"],
                    "escape_sequence": "\x1b",
                    "prompt_text": "Merge test payload",
                },
                delay_ms=0,
            )
            self.assertTrue(ok)
            self.assertIn("btw-test-001", win.bp_footer.get_text())
            evs = win.session.load_events()
            self.assertTrue(any(e.get("phase") == "BTW_MERGE_TRIGGERED" for e in evs))
            chain_ok, _cnt = win.session.verify_chain()
            self.assertTrue(chain_ok)

            # Verify live Merge /btw (N) pending badge lighting up & clearing cleanly
            fake_inbox = tmp_data / "btw_inbox"
            fake_inbox.mkdir()
            old_btw_dir = os.environ.get("AGY_BTW_MERGE_DIR")
            os.environ["AGY_BTW_MERGE_DIR"] = str(fake_inbox)
            try:
                (fake_inbox / "parent1.json").write_text(
                    json.dumps({
                        "schema": "agy-btw-merge/v1",
                        "packets": [{"merge_id": "btw-badge-1", "status": "pending", "title": "Live Badge Test"}],
                    }),
                    encoding="utf-8",
                )
                snap = scan_pending_btw_inbox(fake_inbox)
                self.assertEqual(snap["pending_count"], 1)
                win._poll_btw_badge()
                self.assertEqual(tp.merge_btw_btn.get_label(), "Merge /btw (1)")
                self.assertIn("Live Badge Test", tp.merge_btw_btn.get_tooltip_text() or "")
                (fake_inbox / "parent1.json").write_text(
                    json.dumps({
                        "schema": "agy-btw-merge/v1",
                        "packets": [{"merge_id": "btw-badge-1", "status": "merged", "title": "Live Badge Test"}],
                    }),
                    encoding="utf-8",
                )
                win._poll_btw_badge()
                self.assertEqual(tp.merge_btw_btn.get_label(), "Merge /btw")
            finally:
                if old_btw_dir is None:
                    os.environ.pop("AGY_BTW_MERGE_DIR", None)
                else:
                    os.environ["AGY_BTW_MERGE_DIR"] = old_btw_dir

            # Verify Ctrl+Shift+M key dispatch invokes trigger_merge_btw
            called: list[bool] = []
            win.trigger_merge_btw = lambda **_kw: called.append(True)  # type: ignore[method-assign]
            fake_ev = type("Ev", (), {
                "state": Gdk.ModifierType.CONTROL_MASK | Gdk.ModifierType.SHIFT_MASK,
                "keyval": Gdk.KEY_M,
            })()
            self.assertTrue(win._on_key(win, fake_ev))
            self.assertEqual(called, [True])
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
