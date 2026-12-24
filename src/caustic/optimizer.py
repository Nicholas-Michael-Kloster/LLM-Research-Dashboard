"""Deterministic system optimization, cross-platform preflight, and safety verification for GEM.

Runs concrete, reversible, zero-cloud checks and optimizations:
  1. SQLite WAL tuning (`PRAGMA optimize`, `wal_checkpoint(TRUNCATE)`, `quick_check`, rotating backup)
     and SHA-384 event-ledger verification.
  2. Credential safety check (`0600` owner-only permissions on POSIX, stored outside git trees).
  3. Python bytecode pre-compilation (`compileall`) for faster cold startup of `caustic` and `zoe_mode`.
  4. Hardware-matched starter kit and RAM/disk fit check (`kit_instant_offline`, `kit_compact_laptop`, `kit_full_omr`).
  5. Bounded multi-writer throughput, crash-recovery fuzz, and OLS backpressure verification.
"""
from __future__ import annotations

import compileall
import os
import platform
import shutil
import stat
import sys
from pathlib import Path
from typing import Any

from zoe_mode.engine import CONSTITUTIONAL_INVARIANTS, canonical_sha384
from zoe_mode.providers import auto_detect_environment

from .events import CausticSession
from .models_hub import get_available_ram_gb, get_models_dir, ram_fit_status
from .setup_store import get_custom_models_path
from .starter_kits import evaluate_starter_kits
from .stress import (
    run_crash_recovery_fuzz,
    run_ledger_stress,
    run_ols_and_backpressure_verification,
)


def detect_gui_backends() -> dict[str, Any]:
    """Detect available native desktop GUI backends across Linux (GTK3) and Windows/macOS (Qt6)."""
    gtk_ok = False
    try:
        import gi

        gi.require_version("Gtk", "3.0")
        from gi.repository import Gtk  # noqa: F401

        gtk_ok = True
    except Exception:
        gtk_ok = False

    qt_binding = ""
    for mod in ("PySide6", "PyQt6"):
        try:
            __import__(f"{mod}.QtWidgets")
            qt_binding = mod
            break
        except Exception:
            continue
    qt_ok = bool(qt_binding)

    if sys.platform.startswith("linux"):
        active = "gtk3" if gtk_ok else ("qt6" if qt_ok else "none")
    else:
        active = "qt6" if qt_ok else ("gtk3" if gtk_ok else "none")

    return {
        "gtk3": gtk_ok,
        "qt6": qt_ok,
        "qt_binding": qt_binding or None,
        "gui_backend": active,
        "gui_ready": bool(gtk_ok or qt_ok),
    }


def get_disk_free_gb(path: Path | None = None) -> float:
    """Return free disk space in GB for the target directory (or GEM models dir)."""
    target = path or get_models_dir()
    try:
        target.mkdir(parents=True, exist_ok=True)
        usage = shutil.disk_usage(target)
        return round(usage.free / (1024 ** 3), 2)
    except Exception:
        return 0.0


def check_credentials_safety() -> dict[str, Any]:
    """Verify local custom_models.json stays owner-only (0600 on POSIX) and outside git trees."""
    cfg_path = get_custom_models_path()
    exists = cfg_path.is_file()
    mode_octal = None
    perms_ok = True
    if exists and os.name != "nt":
        try:
            mode = stat.S_IMODE(cfg_path.stat().st_mode)
            mode_octal = oct(mode)
            perms_ok = (mode & 0o077) == 0
        except OSError:
            perms_ok = False

    inside_git = False
    try:
        resolved = cfg_path.resolve()
        home_dir = Path.home().resolve()
        gem_root = Path(__file__).resolve().parents[2]
        if resolved.is_relative_to(gem_root):
            inside_git = True
        else:
            for parent in resolved.parents:
                if parent == home_dir:
                    continue
                git_marker = parent / ".git"
                if (git_marker / "HEAD").is_file() or git_marker.is_file():
                    inside_git = True
                    break
    except Exception:
        inside_git = False

    return {
        "path": str(cfg_path),
        "exists": exists,
        "mode": mode_octal or ("windows_acl" if os.name == "nt" else "not_created_yet"),
        "perms_ok": perms_ok,
        "outside_git": not inside_git,
        "ok": bool(perms_ok and not inside_git),
    }


def recommend_starter_kit(ram_gb: float, disk_free_gb: float) -> dict[str, Any]:
    """Pick the highest-capability starter kit that safely fits live host RAM and free disk."""
    kits = evaluate_starter_kits()
    by_id = {k["id"]: k for k in kits}
    if ram_gb >= 16.0 and disk_free_gb >= 20.0 and "kit_full_omr" in by_id:
        chosen = by_id["kit_full_omr"]
    elif ram_gb >= 8.0 and disk_free_gb >= 10.0 and "kit_compact_laptop" in by_id:
        chosen = by_id["kit_compact_laptop"]
    else:
        chosen = by_id.get("kit_instant_offline", kits[0])
    return {
        "kit_id": chosen["id"],
        "title": chosen["title"],
        "approx_gb": chosen["approx_gb"],
        "provider": chosen["provider"],
        "target": chosen["target"],
        "scouts": list(chosen["scouts"]),
        "ollama_tags": list(chosen["ollama_tags"]),
        "ram_available_gb": ram_gb,
        "disk_free_gb": disk_free_gb,
        "ram_fit": chosen["ram_fit"],
    }


def _optimize_session_sqlite(session: CausticSession) -> dict[str, Any]:
    """Run PRAGMA optimize, WAL truncate checkpoint, quick_check, backup rotation, and SHA-384 verify."""
    store = session.store
    with store._lock:
        store._conn.execute("PRAGMA temp_store=MEMORY;")
        store._conn.execute("PRAGMA optimize;")
        store._conn.execute("PRAGMA wal_checkpoint(TRUNCATE);")
        qc_row = store._conn.execute("PRAGMA quick_check;").fetchone()
        quick_ok = bool(qc_row and str(qc_row[0]).lower() == "ok")
    bak = session.checkpoint_backup(max_backups=3)
    chain_ok, chain_n = session.verify_chain()
    db_count = store.count_events()
    parity_ok = chain_n == db_count
    return {
        "ok": bool(quick_ok and bak.get("ok") and chain_ok and parity_ok),
        "quick_check_ok": quick_ok,
        "backup_ok": bool(bak.get("ok")),
        "backup_path": bak.get("backup_path"),
        "sha384_chain_ok": chain_ok,
        "ledger_events": chain_n,
        "sqlite_events": db_count,
        "parity_ok": parity_ok,
    }


def _warmup_bytecode() -> dict[str, Any]:
    """Pre-compile caustic and zoe_mode Python bytecode for fast cold startup."""
    import caustic
    import zoe_mode

    dirs = [Path(caustic.__file__).resolve().parent, Path(zoe_mode.__file__).resolve().parent]
    compiled: list[str] = []
    ok = True
    for d in dirs:
        try:
            res = compileall.compile_dir(str(d), quiet=2, force=False)
            compiled.append(str(d))
            ok = ok and bool(res)
        except Exception:
            ok = False
    return {"ok": ok, "directories": compiled}


def run_system_optimization(
    session: CausticSession,
    *,
    stress_rows: int = 5000,
    skip_stress: bool = False,
    apply_kit: bool = False,
    record_session: bool = False,
) -> dict[str, Any]:
    """Execute deterministic SQLite, bytecode, hardware-fit, credential, and stress optimizations."""
    ram_gb = get_available_ram_gb()
    disk_gb = get_disk_free_gb()
    cpu_count = max(1, os.cpu_count() or 2)
    gui = detect_gui_backends()
    creds = check_credentials_safety()
    rec_kit = recommend_starter_kit(ram_gb, disk_gb)
    sqlite_res = _optimize_session_sqlite(session)
    bytecode_res = _warmup_bytecode()

    env = auto_detect_environment()
    ollama_models = list(env.get("ollama_models") or [])
    oversized_models: list[str] = []
    for m in ollama_models:
        if isinstance(m, dict):
            size_b = float(m.get("size", 0) or 0)
            size_gb = size_b / (1024 ** 3) if size_b > 0 else 0.0
            if size_gb > 0 and ram_fit_status(size_gb, ram_gb) == "TOO_LARGE":
                oversized_models.append(f"{m.get('name', '?')} ({size_gb:.1f} GB)")

    applied_state = False
    if apply_kit:
        installed_names = {
            (m.get("name") if isinstance(m, dict) else str(m)) for m in ollama_models
        }
        tags_needed = rec_kit["ollama_tags"]
        all_tags_present = bool(tags_needed) and all(
            (t in installed_names or f"{t}:latest" in installed_names) for t in tags_needed
        )
        if all_tags_present:
            target_spec = rec_kit["target"]
            scouts_spec = rec_kit["scouts"]
        else:
            target_spec = "demo/gemini-3.5-flash-lite"
            scouts_spec = ["demo/gemma4:e4b", "demo/qwen3-coder:30b", "demo/gpt-oss:20b"]
        session.write_state({"target_spec": target_spec, "scouts": scouts_spec})
        applied_state = True

    if skip_stress:
        stress_res: dict[str, Any] = {"passed": True, "skipped": True}
    else:
        writers = min(4, max(1, cpu_count))
        t1 = run_ledger_stress(rows=max(200, int(stress_rows)), writers=writers)
        t2 = run_crash_recovery_fuzz()
        t4 = run_ols_and_backpressure_verification()
        stress_res = {
            "passed": bool(t1["passed"] and t2["passed"] and t4["passed"]),
            "skipped": False,
            "rows": t1["rows"],
            "writers": writers,
            "events_per_sec": t1["events_per_sec"],
            "lookup_p95_ms": t1["lookup_p95_ms"],
            "crash_recovery_ok": bool(t2["passed"]),
            "ols_max_err": max(
                t4["ols_slope_err"], t4["ols_intercept_err"], t4["ols_r2_err"], t4["ols_forecast_err"]
            ),
            "backpressure_transitions": t4["backpressure_transitions"],
        }

    all_ok = bool(
        sqlite_res["ok"]
        and creds["ok"]
        and bytecode_res["ok"]
        and stress_res["passed"]
    )
    report: dict[str, Any] = {
        "all_ok": all_ok,
        "host": {
            "os": platform.system(),
            "arch": platform.machine(),
            "python": platform.python_version(),
            "cpu_count": cpu_count,
            "ram_available_gb": ram_gb,
            "disk_free_gb": disk_gb,
            "gui_backend": gui["gui_backend"],
            "gui_ready": gui["gui_ready"],
        },
        "credentials_safety": creds,
        "sqlite_optimization": sqlite_res,
        "bytecode_warmup": bytecode_res,
        "recommended_kit": rec_kit,
        "ollama_online": bool(env.get("ollama_online")),
        "ollama_model_count": len(ollama_models),
        "oversized_models": oversized_models,
        "applied_kit_to_session": applied_state,
        "stress_verification": stress_res,
        "session_dir": str(session.session_dir),
        "constitutional": CONSTITUTIONAL_INVARIANTS,
    }
    report["receipt_sha384"] = canonical_sha384(report)
    if record_session:
        session.append({
            "phase": "OPTIMIZATION_REPORT",
            "all_ok": all_ok,
            "gui_backend": gui["gui_backend"],
            "recommended_kit": rec_kit["kit_id"],
            "events_per_sec": stress_res.get("events_per_sec"),
            "lookup_p95_ms": stress_res.get("lookup_p95_ms"),
            "creds_ok": creds["ok"],
            "sqlite_ok": sqlite_res["ok"],
            "receipt_sha384": report["receipt_sha384"],
        })
    return report
