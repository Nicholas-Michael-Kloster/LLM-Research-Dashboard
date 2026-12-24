"""Multi-tier stress testing harness for GEM (LLM Research Dashboard).

Validates hard row-scaling limits, multi-process concurrency, crash recovery,
bounded GTK3 memory/frame latency, and online OLS / backpressure math.
"""
from __future__ import annotations

import multiprocessing
import os
import random
import resource
import shutil
import tempfile
import time
from pathlib import Path
from typing import Any

from zoe_mode.engine import CONSTITUTIONAL_INVARIANTS, canonical_sha384

from .events import CausticSession
from .telemetry_stats import (
    EwmaControlChart,
    FlowBackpressureController,
    OnlineLinearRegression,
    export_session_analytics_csv,
)


def _rss_mb() -> float:
    # Linux ru_maxrss is in kilobytes
    return round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024.0, 2)


def _percentile(values: list[float], p: float) -> float:
    if not values:
        return 0.0
    sv = sorted(values)
    idx = min(len(sv) - 1, max(0, int(round((p / 100.0) * (len(sv) - 1)))))
    return round(sv[idx], 3)


def _synthetic_event(i: int, worker_id: int = 0) -> dict[str, Any]:
    mod = i % 20
    if mod == 0:
        return {
            "phase": "PROMPT_DISPATCHED",
            "target": "ollama/ministral-3:8b",
            "mode": "mcq",
            "scouts": ["ollama/gemma4:e2b", "ollama/qwen3.5:4b"],
            "worker": worker_id,
        }
    if mod == 10:
        return {
            "phase": "SCOUT_DISTRIBUTION",
            "spec": "ollama/gemma4:e2b",
            "simplex": {"A": 0.62, "B": 0.28, "C": 0.07, "D": 0.03},
            "a_tau": 2,
            "parsed_choice": "A",
        }
    if mod == 14:
        return {
            "phase": "ROUTER_DECISION",
            "trade_action": "NO_TRADE" if (i // 20) % 2 == 0 else "STEER",
            "vpin_toxicity_score": round(0.15 + 0.01 * ((i // 20) % 25), 3),
            "a_tau": 1 + ((i // 20) % 3),
            "phi4": round(0.60 + 0.01 * ((i // 20) % 20), 3),
            "slate_distribution": {"A": 0.72, "B": 0.18, "C": 0.10},
        }
    if mod == 17:
        return {
            "phase": "HALBWACHS_STEP",
            "input_symbol": "settled",
            "output": "NO_TRADE",
            "quotient_state": "C0_READY",
            "observers_passed": 4,
            "observers_total": 4,
        }
    if mod == 19:
        return {
            "phase": "TURN_SEALED",
            "receipt_sha384": f"{i:096x}",
            "worker": worker_id,
        }
    return {
        "phase": "SCOUT_TOKEN",
        "spec": f"ollama/scout-{worker_id}",
        "delta": f"tok_{i % 97}",
        "top_logprobs": [{"t": "A", "p": 0.65}, {"t": "B", "p": 0.25}, {"t": "C", "p": 0.10}],
    }


def _writer_worker(session_dir_str: str, worker_id: int, count: int, batch_size: int) -> None:
    sess = CausticSession(session_dir=Path(session_dir_str))
    try:
        written = 0
        while written < count:
            n = min(batch_size, count - written)
            batch = [_synthetic_event(written + j, worker_id=worker_id) for j in range(n)]
            sess.append_many(batch)
            written += n
    finally:
        sess.close()


def run_ledger_stress(*, rows: int = 50000, writers: int = 4, batch_size: int = 500) -> dict[str, Any]:
    """Tier 1: Multi-process concurrent ledger + SQLite WAL throughput and O(1) lookup stress."""
    rows = max(100, int(rows))
    writers = max(1, int(writers))
    tmp = Path(tempfile.mkdtemp(prefix="gem_stress_ledger_"))
    sdir = tmp / "session"
    try:
        # Pre-initialize session files before spawning concurrent writers
        init_sess = CausticSession(session_dir=sdir)
        init_sess.close()

        per_w = [rows // writers + (1 if i < (rows % writers) else 0) for i in range(writers)]
        t0 = time.perf_counter()
        if writers == 1:
            _writer_worker(str(sdir), 0, per_w[0], batch_size)
        else:
            ctx = multiprocessing.get_context("fork")
            procs = [
                ctx.Process(target=_writer_worker, args=(str(sdir), wid, cnt, batch_size))
                for wid, cnt in enumerate(per_w)
            ]
            for p in procs:
                p.start()
            for p in procs:
                p.join(timeout=180)
                if p.exitcode != 0:
                    raise RuntimeError(f"writer process exited with {p.exitcode}")
        write_s = time.perf_counter() - t0

        sess = CausticSession(session_dir=sdir)
        try:
            t_ver = time.perf_counter()
            chain_ok, chain_n = sess.verify_chain_incremental()
            ver_ms = round((time.perf_counter() - t_ver) * 1000.0, 2)

            db_count = sess.store.count_events()
            db_ok = sess.store.integrity_check()

            # Benchmark 200 random O(1) SQLite lookups
            rng = random.Random(20261224)
            sample_seqs = [rng.randint(1, max(1, chain_n)) for _ in range(min(200, chain_n))]
            latencies_ms: list[float] = []
            hits = 0
            for sq in sample_seqs:
                ts0 = time.perf_counter()
                ev = sess.get_event(sq)
                latencies_ms.append((time.perf_counter() - ts0) * 1000.0)
                if ev is not None and int(ev.get("seq", 0)) == sq:
                    hits += 1

            bak = sess.checkpoint_backup(max_backups=3)
            csv_res = export_session_analytics_csv(sess.events_path, tmp / "stress.csv")
            disk_mb = round(
                (sess.events_path.stat().st_size + sess.db_path.stat().st_size) / (1024 * 1024), 2
            )
        finally:
            sess.close()

        passed = (
            chain_ok
            and chain_n == rows
            and db_count == rows
            and db_ok
            and sess.store_sync_errors == 0
            and hits == len(sample_seqs)
            and bool(bak.get("ok"))
            and csv_res["rows"] == rows
            and _percentile(latencies_ms, 95) < 5.0
        )
        return {
            "passed": passed,
            "rows": rows,
            "writers": writers,
            "write_seconds": round(write_s, 3),
            "events_per_sec": round(rows / max(1e-6, write_s), 1),
            "chain_ok": chain_ok,
            "chain_count": chain_n,
            "sqlite_count": db_count,
            "sqlite_integrity_ok": db_ok,
            "store_sync_errors": sess.store_sync_errors,
            "lookup_p50_ms": _percentile(latencies_ms, 50),
            "lookup_p95_ms": _percentile(latencies_ms, 95),
            "lookup_max_ms": _percentile(latencies_ms, 100),
            "verify_ms": ver_ms,
            "backup_ok": bool(bak.get("ok")),
            "csv_rows": csv_res["rows"],
            "disk_mb": disk_mb,
            "rss_mb": _rss_mb(),
        }
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def run_crash_recovery_fuzz() -> dict[str, Any]:
    """Tier 2: Simulate an abrupt mid-write crash (truncated JSON tail) and verify clean auto-recovery."""
    tmp = Path(tempfile.mkdtemp(prefix="gem_stress_crash_"))
    sdir = tmp / "crash_sess"
    try:
        sess = CausticSession(session_dir=sdir)
        sess.append_many([_synthetic_event(i) for i in range(500)])
        bak1 = sess.checkpoint_backup(max_backups=3)
        sess.close()

        # Corrupt tail as if SIGKILL hit mid-JSON-write
        with (sdir / "events.jsonl").open("ab") as fh:
            fh.write(b'{"seq": 501, "phase": "SCOUT_TOKEN", "delta": "TRUNCATED_CRASH_LINE')

        reopened = CausticSession(session_dir=sdir)
        try:
            rec = reopened.recovery_info
            chain_ok, n = reopened.verify_chain()
            last_ev = reopened.get_event(500)
            db_ok = reopened.store.integrity_check()
            # Append new event after recovery to prove chain continues cleanly
            nxt = reopened.append({"phase": "RECOVERY_OK", "message": "post-crash write"})
            chain_ok2, n2 = reopened.verify_chain()
        finally:
            reopened.close()

        bak_exists = bool(rec.get("backup_path")) and Path(str(rec["backup_path"])).is_file()
        passed = (
            bool(rec.get("recovered"))
            and rec.get("dropped_lines") == 1
            and bak_exists
            and chain_ok and n == 500
            and last_ev is not None and last_ev.get("seq") == 500
            and db_ok
            and chain_ok2 and n2 == 501
            and nxt["seq"] == 501
            and bool(bak1.get("ok"))
        )
        return {
            "passed": passed,
            "recovered": bool(rec.get("recovered")),
            "dropped_lines": int(rec.get("dropped_lines", 0)),
            "backup_preserved": bak_exists,
            "post_recovery_chain_ok": chain_ok2,
            "post_recovery_events": n2,
            "sqlite_integrity_ok": db_ok,
        }
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def run_ols_and_backpressure_verification() -> dict[str, Any]:
    """Tier 4: Verify exact OLS regression residuals (< 1e-9), EWMA limits, and backpressure transitions."""
    reg_exact = OnlineLinearRegression(window=None)
    reg_win = OnlineLinearRegression(window=32)
    for x in range(1, 201):
        y = 2.5 * x + 10.0
        reg_exact.update(float(x), y)
        reg_win.update(float(x), y)
    fe = reg_exact.fit()
    fw = reg_win.fit()
    slope_err = abs(fe["slope"] - 2.5)
    intercept_err = abs(fe["intercept"] - 10.0)
    r2_err = abs(fe["r_squared"] - 1.0)
    win_err = abs(fw["slope"] - 2.5)
    forecast_err = abs(reg_exact.forecast(10.0) - (2.5 * 210.0 + 10.0))

    chart = EwmaControlChart(alpha=0.25, sigma_mult=3.0)
    for _ in range(25):
        chart.update(10.0)
    spike = chart.update(80.0)

    bp = FlowBackpressureController()
    m0 = bp.observe_tick(events_in_tick=10, frame_ms=4.0, queue_depth=10)["mode"]
    m1 = bp.observe_tick(events_in_tick=35, frame_ms=22.0, queue_depth=800)["mode"]
    m2 = bp.observe_tick(events_in_tick=200, frame_ms=45.0, queue_depth=4000)["mode"]
    # Drain back to calm
    for _ in range(15):
        m3 = bp.observe_tick(events_in_tick=5, frame_ms=3.0, queue_depth=0)["mode"]

    passed = (
        slope_err < 1e-9
        and intercept_err < 1e-9
        and r2_err < 1e-9
        and win_err < 1e-9
        and forecast_err < 1e-9
        and bool(spike["out_of_control"])
        and m0 == "normal"
        and m1 in ("coalesced", "shield")
        and m2 == "shield"
        and m3 == "normal"
    )
    return {
        "passed": passed,
        "ols_slope_err": slope_err,
        "ols_intercept_err": intercept_err,
        "ols_r2_err": r2_err,
        "ols_forecast_err": forecast_err,
        "ewma_spike_detected": bool(spike["out_of_control"]),
        "backpressure_transitions": [m0, m1, m2, m3],
    }


def run_gui_burst_stress(*, burst_rows: int = 20000) -> dict[str, Any]:
    """Tier 3: Pump `burst_rows` into a live isolated GTK3 CausticWindow and measure frame latency + bounds."""
    if not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
        return {"passed": True, "skipped": True, "reason": "no display server"}
    import gi

    gi.require_version("Gtk", "3.0")
    from gi.repository import Gtk

    if not Gtk.init_check()[0]:
        return {"passed": True, "skipped": True, "reason": "GTK init_check failed"}

    from .gtk_app import MAX_BLUE_ROWS, MAX_PINK_ROWS, CausticWindow

    tmp = Path(tempfile.mkdtemp(prefix="gem_stress_gui_"))
    old_cfg = os.environ.get("CAUSTIC_CONFIG_DIR")
    os.environ["CAUSTIC_CONFIG_DIR"] = str(tmp / "cfg")
    win = None
    try:
        rss_before = _rss_mb()
        sess = CausticSession(session_dir=tmp / "gui_burst")
        win = CausticWindow(sess, demo_delay_s=0.0, cwd=str(tmp))
        win.show_all()
        # Flush initial window map, VTE spawn, and theme layout before timing the event burst.
        t_warm = time.perf_counter()
        while time.perf_counter() - t_warm < 0.15:
            while Gtk.events_pending():
                Gtk.main_iteration_do(False)
            time.sleep(0.005)

        t_write0 = time.perf_counter()
        batch_sz = 1000
        for start in range(0, burst_rows, batch_sz):
            n = min(batch_sz, burst_rows - start)
            sess.append_many([_synthetic_event(start + j) for j in range(n)])
        write_ms = round((time.perf_counter() - t_write0) * 1000.0, 2)

        tick_times_ms: list[float] = []
        t_drain0 = time.perf_counter()
        max_ticks = 2000
        ticks = 0
        while ticks < max_ticks:
            ts0 = time.perf_counter()
            win._poll_events()
            while Gtk.events_pending():
                Gtk.main_iteration_do(False)
            tick_times_ms.append((time.perf_counter() - ts0) * 1000.0)
            ticks += 1
            if win._total_events_seen >= burst_rows and not win._pending_events:
                break
        drain_s = round(time.perf_counter() - t_drain0, 3)

        pink_rows = len(win.pink_store)
        blue_rows = len(win.blue_store)
        db_total = sess.store.count_events()
        t_lk0 = time.perf_counter()
        ev_first = sess.get_event(1)
        ev_last = sess.get_event(burst_rows)
        lookup_ms = round((time.perf_counter() - t_lk0) * 1000.0, 3)
        rss_after = _rss_mb()
        rss_delta = round(max(0.0, rss_after - rss_before), 2)

        # Verify bounded DOM + 100% SQLite persistence + lazy lookup + smooth p95 & max tick
        p95_ms = _percentile(tick_times_ms, 95)
        max_ms = _percentile(tick_times_ms, 100)
        passed = (
            win._total_events_seen == burst_rows
            and db_total == burst_rows
            and sess.store_sync_errors == 0
            and pink_rows <= MAX_PINK_ROWS
            and blue_rows <= MAX_BLUE_ROWS
            and ev_first is not None and ev_last is not None
            and p95_ms < 50.0
            and max_ms < 120.0
        )
        return {
            "passed": passed,
            "skipped": False,
            "burst_rows": burst_rows,
            "write_ms": write_ms,
            "drain_seconds": drain_s,
            "ticks": ticks,
            "tick_p50_ms": _percentile(tick_times_ms, 50),
            "tick_p95_ms": p95_ms,
            "tick_max_ms": max_ms,
            "store_sync_errors": sess.store_sync_errors,
            "pink_dom_rows": pink_rows,
            "pink_dom_cap": MAX_PINK_ROWS,
            "blue_dom_rows": blue_rows,
            "blue_dom_cap": MAX_BLUE_ROWS,
            "sqlite_saved_rows": db_total,
            "lazy_lookup_pair_ms": lookup_ms,
            "rss_delta_mb": rss_delta,
            "final_flow_mode": win.flow_ctrl.mode,
        }
    finally:
        if win is not None:
            win.destroy()
        if old_cfg is None:
            os.environ.pop("CAUSTIC_CONFIG_DIR", None)
        else:
            os.environ["CAUSTIC_CONFIG_DIR"] = old_cfg
        shutil.rmtree(tmp, ignore_errors=True)


def run_full_stress_suite(
    *,
    rows: int = 50000,
    writers: int = 4,
    crash_fuzz: bool = True,
    gui_burst: int = 20000,
    session: CausticSession | None = None,
) -> dict[str, Any]:
    """Run all requested stress tiers and seal a SHA-384 stress receipt."""
    report: dict[str, Any] = {
        "tier1_ledger_sqlite": run_ledger_stress(rows=rows, writers=writers),
        "tier2_crash_recovery": run_crash_recovery_fuzz() if crash_fuzz else {"passed": True, "skipped": True},
        "tier3_gui_burst": run_gui_burst_stress(burst_rows=gui_burst) if gui_burst > 0 else {"passed": True, "skipped": True},
        "tier4_ols_backpressure": run_ols_and_backpressure_verification(),
        "constitutional": CONSTITUTIONAL_INVARIANTS,
    }
    report["all_passed"] = all(
        bool(report[k].get("passed"))
        for k in ("tier1_ledger_sqlite", "tier2_crash_recovery", "tier3_gui_burst", "tier4_ols_backpressure")
    )
    report["receipt_sha384"] = canonical_sha384(report)
    if session is not None:
        session.append({
            "phase": "STRESS_SUMMARY",
            "rows": rows,
            "writers": writers,
            "gui_burst": gui_burst,
            "all_passed": report["all_passed"],
            "events_per_sec": report["tier1_ledger_sqlite"]["events_per_sec"],
            "lookup_p95_ms": report["tier1_ledger_sqlite"]["lookup_p95_ms"],
            "gui_p95_ms": report["tier3_gui_burst"].get("tick_p95_ms"),
            "receipt_sha384": report["receipt_sha384"],
        })
    return report
