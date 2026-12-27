"""Sanctioned 10-stop guided interactive tour runner for GEM Workbench (`UI_TOUR` IPC).

Drives either an already-running GEM window (via primary `ipc.jsonl`) or an
isolated dashboard-only companion window (`--no-terminal --tour-ipc <path>`)
without synthetic OS mouse clicks or any disturbance to active terminal tabs.

Constitutional Axiom: measurement != evidence != belief update != action
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys
import time
from typing import Any

from .session_absorb import (
    get_data_dir,
    request_clear_spotlight,
    request_focus_view,
    request_read_ui_state,
    request_select_event,
    request_spotlight_widget,
)


def build_default_tour_stops() -> list[dict[str, Any]]:
    """Return the canonical 10-stop guided walkthrough across GEM Workbench."""
    return [
        {
            "step": "Stop 1 / 10",
            "title": "Live -> By Model (Grouped Model Folders)",
            "body": "Groups every inference trace by model folder so you can scan per-model health and calibration at a glance.",
            "focus": {"top_tab": "live", "chip": "by_model"},
            "target": "bp_table_stack",
        },
        {
            "step": "Stop 2 / 10",
            "title": "Live -> All Ledger (Multi-Modal Support Row)",
            "body": "Chronological SHA-384 master trace stream selecting a high-ambiguity Multi-Modal Support row (A_tau >= 2).",
            "focus": {"top_tab": "live", "chip": "all"},
            "select": {"phase": "LIVE_PROBE_PINK", "min_a_tau": 2},
            "target": "bp_table_stack",
        },
        {
            "step": "Stop 3 / 10",
            "title": "Bottom-Left -> Summary (Diagnostic Summary)",
            "body": "Translates the selected trace row into plain English: Observation, Distributional Metrics (A_tau, Phi_4, H), and Cross-Family Consensus.",
            "focus": {"top_tab": "live", "left_tab": "summary"},
            "target": "bp_left_stack",
        },
        {
            "step": "Stop 4 / 10",
            "title": "Bottom-Left -> Record (Immutable Record Inspector, SHA-384)",
            "body": "Shows the exact fields hashed into the tamper-evident prev_sha384 -> event_sha384 ledger chain, including Phase, model, simplex, and digest.",
            "focus": {"top_tab": "live", "left_tab": "record"},
            "target": "bp_record_inspector",
        },
        {
            "step": "Stop 5 / 10",
            "title": "Bottom-Left -> JSON (Raw Immutable Payload)",
            "body": "Inspects the raw JSON stored in SQLite WAL and events.jsonl, including P15.2 honesty flags (gamma_id_weights) and all 7 constitutional invariants.",
            "focus": {"top_tab": "live", "left_tab": "raw"},
            "target": "bp_left_stack",
        },
        {
            "step": "Stop 6 / 10",
            "title": "Bottom-Right -> Compare (Cross-Model Side-by-Side)",
            "body": "Lines up every local white-box peer and hosted model that answered the same item_id to expose cross-family discordance.",
            "focus": {"top_tab": "live", "left_tab": "summary", "right_tab": "compare"},
            "target": "bp_right_stack",
        },
        {
            "step": "Stop 7 / 10",
            "title": "Bottom-Right -> Optics (Output Distribution Simplex)",
            "body": "Plots next-token probabilities against the tau = 0.12 plausibility floor so competing candidates (A_tau >= 2) are immediately visible.",
            "focus": {"top_tab": "live", "right_tab": "optics"},
            "target": "bp_right_stack",
        },
        {
            "step": "Stop 8 / 10",
            "title": "Hosted Reasoning Row + Halbwachs Automaton",
            "body": "Inspects a hosted reasoning turn (gamma_ID = 0, exact thinking_tokens) alongside the 6->3 synchronous Halbwachs safety controller.",
            "focus": {"top_tab": "live", "left_tab": "summary", "right_tab": "automaton"},
            "select": {"phase": "AGY_THINKING_TURN"},
            "target": "bp_right_stack",
        },
        {
            "step": "Stop 9 / 10",
            "title": "Baobab Sunburst & Dashboard Overview",
            "body": "Color-coded radial map (Model -> Phase -> Outcome) paired on Dashboard with the Model Scoreboard and Cross-Family Discordance Matrix.",
            "focus": {"top_tab": "dashboard"},
            "target": "bp_sunburst_dashboard",
        },
        {
            "step": "Stop 10 / 10",
            "title": "Repeater, Fuzzer, Evals & Models",
            "body": "Active single-prompt replay (Repeater), NVIDIA garak and 4-layer Vet scanning (Fuzzer), calibration suites (Evals), and model inventory (Models).",
            "focus": {"top_tab": "fuzzer"},
            "target": "bp_fuzzer",
        },
    ]


def _read_state_snapshot(ipc_path: Path | None, state_tmp: Path, label: str, wait_s: float = 1.5) -> dict[str, Any]:
    if state_tmp.exists():
        try:
            state_tmp.unlink()
        except OSError:
            pass
    request_read_ui_state(state_tmp, ipc_path=ipc_path)
    t0 = time.time()
    while time.time() - t0 < wait_s:
        if state_tmp.is_file():
            try:
                data = json.loads(state_tmp.read_text(encoding="utf-8"))
                data["stop_label"] = label
                return data
            except Exception:
                pass
        time.sleep(0.08)
    return {"stop_label": label, "error": "timeout"}


def run_guided_tour(
    *,
    session_dir: Path | str | None = None,
    companion: bool = True,
    dwell_s: float = 4.5,
    ipc_path: Path | str | None = None,
) -> dict[str, Any]:
    """Run the 10-stop guided interactive GEM tour via sanctioned UI_TOUR IPC."""
    tour_ipc: Path | None = None
    proc_pid: int | None = None
    state_tmp = Path("/tmp") / f"gem_tour_state_{os.getpid()}.json"

    if companion:
        tour_ipc = Path(ipc_path).expanduser() if ipc_path else (Path("/tmp") / f"gem_tour_ipc_{os.getpid()}.jsonl")
        if tour_ipc.exists():
            tour_ipc.unlink()
        tour_ipc.touch()
        cmd = [
            sys.executable,
            "-m",
            "caustic.cli",
            "gui",
            "--new-window",
            "--no-terminal",
            "--tour-ipc",
            str(tour_ipc),
        ]
        if session_dir:
            cmd.extend(["--session", str(session_dir)])
        env = dict(os.environ)
        env["CAUSTIC_DISABLE_AGY_TAP"] = "1"
        proc = subprocess.Popen(
            cmd,
            env=env,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
        proc_pid = int(proc.pid)
        for _ in range(40):
            st = _read_state_snapshot(tour_ipc, state_tmp, "init", wait_s=0.35)
            if not st.get("error"):
                break
            time.sleep(0.2)
    elif ipc_path is not None:
        tour_ipc = Path(ipc_path).expanduser()
    else:
        tour_ipc = get_data_dir() / "ipc.jsonl"

    stops = build_default_tour_stops()
    snapshots: list[dict[str, Any]] = []
    for s in stops:
        request_focus_view(**s["focus"], ipc_path=tour_ipc)
        if "select" in s:
            time.sleep(0.2)
            request_select_event(**s["select"], ipc_path=tour_ipc)
        time.sleep(0.3)
        request_spotlight_widget(
            s["target"],
            title=s["title"],
            body=s["body"],
            step_label=s["step"],
            ipc_path=tour_ipc,
        )
        time.sleep(0.25)
        snapshots.append(_read_state_snapshot(tour_ipc, state_tmp, s["step"]))
        if dwell_s > 0:
            time.sleep(float(dwell_s))

    request_clear_spotlight(ipc_path=tour_ipc)
    request_focus_view(top_tab="live", chip="by_model", left_tab="summary", right_tab="sunburst", ipc_path=tour_ipc)
    try:
        state_tmp.unlink(missing_ok=True)
    except OSError:
        pass
    return {
        "ok": True,
        "companion_pid": proc_pid,
        "ipc_path": str(tour_ipc) if tour_ipc else "",
        "stops_completed": len(stops),
        "snapshots": snapshots,
    }
