"""Offline unit + GTK3 headless tests for sanctioned GEM UI_TOUR IPC control."""
from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from caustic.events import CausticSession
from caustic.session_absorb import (
    get_ipc_eof_offset,
    poll_ipc_commands,
    read_live_window,
    register_live_window,
    request_clear_spotlight,
    request_focus_view,
    request_read_ui_state,
    request_select_event,
    request_spotlight_widget,
)


def test_tour_ipc_channel_isolated_from_primary_ipc(tmp_path: Path) -> None:
    primary_data = tmp_path / "data"
    tour_ipc = tmp_path / "ipc_tour.jsonl"
    register_live_window(tmp_path / "sess_main", data_dir=primary_data)
    off = get_ipc_eof_offset(primary_data, ipc_path=tour_ipc)
    assert off == 0

    r1 = request_focus_view(top_tab="live", chip="all", left_tab="record", right_tab="optics", ipc_path=tour_ipc)
    r2 = request_select_event(item_id="GSM8K-005", min_a_tau=2, ipc_path=tour_ipc)
    r3 = request_spotlight_widget("bp_record_inspector", title="Record", body="SHA-384", step_label="Stop 4/10", ipc_path=tour_ipc)
    r4 = request_clear_spotlight(ipc_path=tour_ipc)
    r5 = request_read_ui_state(tmp_path / "ui_state.json", ipc_path=tour_ipc)
    assert all(r["ok"] for r in (r1, r2, r3, r4, r5))

    # Primary ipc.jsonl remains completely untouched (0 bytes written)
    assert (primary_data / "ipc.jsonl").stat().st_size == 0
    cmds, new_off = poll_ipc_commands(off, data_dir=primary_data, ipc_path=tour_ipc)
    assert new_off > 0
    assert [c["action"] for c in cmds] == [
        "FOCUS_VIEW",
        "SELECT_EVENT",
        "SPOTLIGHT_WIDGET",
        "CLEAR_SPOTLIGHT",
        "READ_UI_STATE",
    ]
    assert read_live_window(data_dir=primary_data) is not None


def test_gtk_window_executes_tour_ipc_and_preserves_primary_live_window(tmp_path: Path) -> None:
    os.environ["CAUSTIC_DISABLE_AGY_TAP"] = "1"
    from caustic.gtk_app import CausticWindow, pump

    # Pre-register a simulated primary live window under the session's parent data dir
    data_dir = tmp_path / "caustic_data"
    sdir = data_dir / "sessions" / "tour-test-sess"
    sess = CausticSession(session_dir=sdir)
    sess.append({
        "phase": "LIVE_PROBE_PINK",
        "stream": "pink",
        "model": "ollama/gemma4:e4b",
        "item_id": "GSM8K-005",
        "pred": "135",
        "gold": "91",
        "correct": False,
        "a_tau": 4,
        "phi4": 0.302,
        "h_nats": 1.62,
        "tau": 0.12,
        "simplex": {"135": 0.25, "120": 0.21, "91": 0.18, "110": 0.15},
    })
    sess.append({
        "phase": "AGY_THINKING_TURN",
        "stream": "both",
        "model": "agy/gemini-4-carbon-high",
        "item_id": "GSM8K-005",
        "pred": "91",
        "gold": "91",
        "correct": True,
        "thinking_tokens": 412,
        "output_tokens": 64,
        "action": "THINK_CAPTURED",
        "logprobs_available": False,
        "hidden_cot_text_exposed": False,
        "gamma_id_weights": 0,
    })

    register_live_window(tmp_path / "other_primary", data_dir=data_dir)
    tour_ipc = tmp_path / "ipc_tour.jsonl"
    state_out = tmp_path / "ui_state.json"

    win = CausticWindow(sess, embed_terminal=False, tour_ipc=tour_ipc)
    win.show_all()
    pump(until=lambda: len(win.events) >= 2, timeout=3.0)
    assert win.terminal_pane is None or win._terminal_detached is True

    # Focus Live -> All -> Record -> Optics, select high-ambiguity row, spotlight, and snapshot state
    request_focus_view(top_tab="live", chip="all", left_tab="record", right_tab="optics", ipc_path=tour_ipc)
    request_select_event(item_id="GSM8K-005", phase="LIVE_PROBE_PINK", ipc_path=tour_ipc)
    request_spotlight_widget(
        "bp_record_inspector",
        title="Immutable Record Inspector",
        body="Tamper-evident SHA-384 chain",
        step_label="Stop 4/10",
        ipc_path=tour_ipc,
    )
    request_read_ui_state(state_out, ipc_path=tour_ipc)
    assert pump(until=lambda: state_out.is_file(), timeout=3.0)

    assert state_out.is_file()
    snap = json.loads(state_out.read_text(encoding="utf-8"))
    assert snap["session_id"] == "tour-test-sess"
    assert snap["active_top_tab"] == "live"
    assert snap["active_chip"] == "all"
    assert snap["active_left_tab"] == "record"
    assert snap["active_right_tab"] == "optics"
    assert snap["selected_event"]["item_id"] == "GSM8K-005"
    assert snap["selected_event"]["a_tau"] == 4
    assert win._tour_spotlight_widget is win.bp_record_inspector

    # Cycle across Dashboard, Repeater, Fuzzer, Evals, Models and clear spotlight
    for tab_key, target_w in (
        ("dashboard", "bp_sunburst_dashboard"),
        ("repeater", "bp_repeater"),
        ("fuzzer", "bp_fuzzer"),
        ("research", "page_research"),
        ("rack", "page_rack"),
    ):
        request_focus_view(top_tab=tab_key, ipc_path=tour_ipc)
        request_spotlight_widget(target_w, title=tab_key, body="Tour test", ipc_path=tour_ipc)
    request_clear_spotlight(ipc_path=tour_ipc)
    assert pump(until=lambda: win._tour_spotlight_widget is None and win.bp_stack.get_visible_child_name() == "rack", timeout=3.0)
    assert win._tour_spotlight_widget is None
    assert win._tour_popover is None

    win.destroy()
    pump(until=lambda: False, timeout=0.05)
    # Companion tour window closing must NEVER remove primary live_window.json!
    live_after = read_live_window(data_dir=data_dir)
    assert live_after is not None
    assert str(live_after["session_dir"]).endswith("other_primary")


def test_default_tour_stops_and_cli_tour_parser() -> None:
    from caustic.cli import build_parser
    from caustic.tour_runner import build_default_tour_stops

    stops = build_default_tour_stops()
    assert len(stops) == 10
    assert stops[0]["step"] == "Stop 1 / 10"
    assert stops[-1]["step"] == "Stop 10 / 10"
    assert all("focus" in s and "target" in s and "title" in s for s in stops)

    args = build_parser().parse_args(["tour", "--session", "demo-sess", "--dwell", "2.5", "--json"])
    assert args.cmd == "tour"
    assert args.session == "demo-sess"
    assert args.dwell == 2.5
    assert args.in_place is False
    assert args.json is True
