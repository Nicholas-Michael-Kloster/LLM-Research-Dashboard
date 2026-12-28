"""Immutable Generation-Pinned Live Auto-Sync & Training-Data Isolation Guard for GEM.

Keeps the live GEM runtime, AI Scene Graph, and future model training generations
automatically synchronized with every code update while enforcing a hard
IBM AS/400 TIMI-inspired immutability wall around all active and sealed training
data:

  1. Live Code Path: `/home/cowboy/bin/gem-dashboard` imports directly from
     `src/caustic/`, so every code commit updates GEM without wheel rebuilds.
  2. Immutable Contract Pointer: `emit_live_sync_snapshot()` writes a
     content-addressed `gem_contract_<sha12>.json` snapshot and atomically
     advances `~/.local/share/caustic/live_sync/LATEST.json` + hash-chained
     `sync_ledger.jsonl` (0 cloud tokens, < 50 ms).
  3. Training-Data Isolation Wall: `is_training_path_protected()` and
     `assert_safe_sync_target()` hard-block any sync write into model weight
     directories, Isotope Fusion ledgers, tournament JSONs, `SHA384SUMS*`,
     session `events.jsonl`, or mounted primary-source archives.
  4. In-Flight Training Freeze: `detect_active_training_jobs()` scans `/proc`
     (pure stdlib) for active `build_*_brain.py` / `llama-quantize` / training
     jobs. When any job is running, `training_freeze_active=True` defers model
     retraining cleanly to generation `v{N+1}` so in-flight `v{N}` stays bit-exact.

Axiom: measurement != evidence != belief update != action
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
from typing import Any, Mapping

from .ccpm_kernel import canonical_sha384, constitutional_metadata
from .spatial_layout import (
    ENTERPRISE_DOCK_APP_IDS,
    ROME_OS_WORKSPACES,
    SPATIAL_CONTRACT,
    SPATIAL_ZONES,
)

GEM_SYNC_GUARD_CONTRACT: str = "gem-immutable-live-sync-guard/v1.0"

DEFAULT_LIVE_SYNC_DIR: Path = Path.home() / ".local" / "share" / "caustic" / "live_sync"
DEFAULT_REPO_ROOT: Path = Path(__file__).resolve().parents[2]

# Hard read-only training / archive roots that auto-sync may NEVER mutate
PROTECTED_TRAINING_ROOTS: tuple[Path, ...] = (
    Path.home() / ".local" / "share" / "gem-bicameral-os" / "models",
    Path.home() / ".local" / "share" / "caustic" / "models",
    Path("/media/cowboy/research/GEM"),
    Path("/media/cowboy/research/CERN"),
    Path("/media/cowboy/research/IBM-RE"),
)

_PROTECTED_FILENAME_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r".*_evolution_ledger\.jsonl$", re.I),
    re.compile(r".*_tournament_v\d+\.json$", re.I),
    re.compile(r".*_build_report\.json$", re.I),
    re.compile(r".*_merge_receipt_v\d+\.json$", re.I),
    re.compile(r"^SHA(?:256|384)SUMS.*$", re.I),
    re.compile(r".*\.gguf$", re.I),
    re.compile(r"^events\.jsonl$", re.I),
)

_TRAINING_CMD_MARKERS: tuple[tuple[str, str], ...] = (
    ("build_gem_engineer_brain.py", "gem-engineer-isotope-fusion"),
    ("build_claire_brain.py", "claire-isotope-fusion"),
    ("build_lauren_brain.py", "lauren-isotope-fusion"),
    ("build_oakes", "oakes-isotope-fusion"),
    ("build_harriet", "harriet-isotope-fusion"),
    ("build_millet", "millet-isotope-fusion"),
    ("lauren_brain_merger.py", "isotope-fusion-merger"),
    ("llama-quantize", "gguf-quantize"),
    ("ollama create", "ollama-model-register"),
)

_HOOK_MARKER_BEGIN = "# >>> GEM-LIVE-SYNC-GUARD (immutable training-safe) >>>"
_HOOK_MARKER_END = "# <<< GEM-LIVE-SYNC-GUARD <<<"


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _atomic_write_json(path: Path, payload: Mapping[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = json.dumps(dict(payload), indent=2, sort_keys=True) + "\n"
    fd, tmp_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(raw)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp_name, path)
    except Exception:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


def is_training_path_protected(
    target: Path | str,
    *,
    protected_roots: tuple[Path, ...] = PROTECTED_TRAINING_ROOTS,
) -> dict[str, Any]:
    """Check whether a filesystem path lies inside an immutable training/archive boundary."""
    p = Path(target).expanduser()
    try:
        resolved = p.resolve(strict=False)
    except OSError:
        resolved = p

    for root in protected_roots:
        try:
            r_root = root.expanduser().resolve(strict=False)
        except OSError:
            r_root = root
        try:
            resolved.relative_to(r_root)
            return {
                "protected": True,
                "reason": f"inside_protected_root:{r_root}",
                "resolved_path": str(resolved),
            }
        except ValueError:
            continue

    name = resolved.name
    for pat in _PROTECTED_FILENAME_PATTERNS:
        if pat.match(name):
            return {
                "protected": True,
                "reason": f"protected_artifact_pattern:{pat.pattern}",
                "resolved_path": str(resolved),
            }

    return {
        "protected": False,
        "reason": "writable_sync_zone",
        "resolved_path": str(resolved),
    }


def assert_safe_sync_target(
    target: Path | str,
    *,
    protected_roots: tuple[Path, ...] = PROTECTED_TRAINING_ROOTS,
) -> Path:
    """Fail closed with PermissionError if a sync write targets any protected training data."""
    chk = is_training_path_protected(target, protected_roots=protected_roots)
    if chk["protected"]:
        raise PermissionError(
            f"Training-data isolation firewall blocked sync write to {chk['resolved_path']} ({chk['reason']})"
        )
    return Path(chk["resolved_path"])


def detect_active_training_jobs(*, proc_root: Path = Path("/proc")) -> list[dict[str, Any]]:
    """Pure-stdlib scan of `/proc` for active local training / Isotope Fusion jobs."""
    jobs: list[dict[str, Any]] = []
    if not proc_root.is_dir():
        return jobs
    my_pid = os.getpid()
    try:
        entries = list(proc_root.iterdir())
    except OSError:
        return jobs

    for ent in entries:
        if not ent.name.isdigit():
            continue
        pid = int(ent.name)
        if pid == my_pid:
            continue
        try:
            raw = (ent / "cmdline").read_bytes()
        except OSError:
            continue
        if not raw:
            continue
        cmdline = " ".join(part.decode("utf-8", errors="replace") for part in raw.split(b"\x00") if part)
        low = cmdline.lower()
        for marker, kind in _TRAINING_CMD_MARKERS:
            if marker in low:
                jobs.append({
                    "pid": pid,
                    "kind": kind,
                    "marker": marker,
                    "cmdline": cmdline[:220],
                })
                break
    jobs.sort(key=lambda item: int(item["pid"]))
    return jobs


def read_git_head_info(repo_root: Path | None = None) -> dict[str, Any]:
    """Read current repo HEAD SHA and branch cleanly with zero repo mutation."""
    root = Path(repo_root) if repo_root is not None else DEFAULT_REPO_ROOT
    info: dict[str, Any] = {
        "repo_root": str(root),
        "git_available": False,
        "branch": "unknown",
        "head_sha": "",
        "head_short": "unknown",
    }
    if not (root / ".git").exists():
        return info
    try:
        sha = subprocess.check_output(
            ["git", "-C", str(root), "rev-parse", "HEAD"],
            text=True,
            stderr=subprocess.DEVNULL,
            timeout=3,
        ).strip()
        br = subprocess.check_output(
            ["git", "-C", str(root), "rev-parse", "--abbrev-ref", "HEAD"],
            text=True,
            stderr=subprocess.DEVNULL,
            timeout=3,
        ).strip()
        info["git_available"] = True
        info["head_sha"] = sha
        info["head_short"] = sha[:7] if sha else "unknown"
        info["branch"] = br or "HEAD"
    except Exception:
        pass
    return info


def compute_gem_live_contract(
    *,
    repo_root: Path | None = None,
    extra_contracts: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Compute a deterministic, SHA-384-sealed architectural digest of live GEM code."""
    git_info = read_git_head_info(repo_root)
    payload: dict[str, Any] = {
        "sync_guard_contract": GEM_SYNC_GUARD_CONTRACT,
        "git_head_sha": git_info["head_sha"],
        "git_head_short": git_info["head_short"],
        "git_branch": git_info["branch"],
        "spatial_contract": SPATIAL_CONTRACT,
        "dock_app_ids": list(ENTERPRISE_DOCK_APP_IDS),
        "spatial_zone_ids": [z.id for z in SPATIAL_ZONES],
        "rome_workspace_ids": [w.id for w in ROME_OS_WORKSPACES],
        "extra_contracts": dict(extra_contracts or {}),
        "training_data_mutated": False,
        "constitutional": constitutional_metadata(),
    }
    payload["contract_sha384"] = canonical_sha384(payload)
    return payload


def emit_live_sync_snapshot(
    *,
    sync_dir: Path | None = None,
    repo_root: Path | None = None,
    extra_contracts: Mapping[str, Any] | None = None,
    protected_roots: tuple[Path, ...] = PROTECTED_TRAINING_ROOTS,
    proc_root: Path = Path("/proc"),
) -> dict[str, Any]:
    """Emit an immutable content-addressed GEM live-sync snapshot without touching training data."""
    target_dir = assert_safe_sync_target(
        sync_dir if sync_dir is not None else DEFAULT_LIVE_SYNC_DIR,
        protected_roots=protected_roots,
    )
    target_dir.mkdir(parents=True, exist_ok=True)

    contract = compute_gem_live_contract(repo_root=repo_root, extra_contracts=extra_contracts)
    digest = str(contract["contract_sha384"])
    short_id = digest[:12]
    snap_path = assert_safe_sync_target(
        target_dir / f"gem_contract_{short_id}.json",
        protected_roots=protected_roots,
    )
    latest_path = assert_safe_sync_target(target_dir / "LATEST.json", protected_roots=protected_roots)
    ledger_path = assert_safe_sync_target(target_dir / "sync_ledger.jsonl", protected_roots=protected_roots)

    active_jobs = detect_active_training_jobs(proc_root=proc_root)
    training_freeze = len(active_jobs) > 0

    # Content-addressed immutability: create snapshot file once and never overwrite it
    snapshot_created = False
    if not snap_path.exists():
        snap_doc = {
            **contract,
            "immutable": True,
            "captured_utc": _utc_now_iso(),
        }
        _atomic_write_json(snap_path, snap_doc)
        snapshot_created = True

    latest_doc: dict[str, Any] = {
        "sync_guard_contract": GEM_SYNC_GUARD_CONTRACT,
        "updated_utc": _utc_now_iso(),
        "git_head_sha": contract["git_head_sha"],
        "git_head_short": contract["git_head_short"],
        "git_branch": contract["git_branch"],
        "contract_sha384": digest,
        "snapshot_file": str(snap_path),
        "snapshot_created": snapshot_created,
        "training_freeze_active": training_freeze,
        "active_training_jobs": active_jobs,
        "next_generation_ready": not training_freeze,
        "training_data_untouched": True,
        "protected_roots_count": len(protected_roots),
        "constitutional": constitutional_metadata(),
    }
    _atomic_write_json(latest_path, latest_doc)

    # Append to SHA-384 hash-chained sync ledger only when contract digest advances
    prev_sha = "0" * 96
    last_contract_sha = ""
    if ledger_path.is_file():
        try:
            lines = [ln for ln in ledger_path.read_text(encoding="utf-8").splitlines() if ln.strip()]
            if lines:
                last_rec = json.loads(lines[-1])
                prev_sha = str(last_rec.get("entry_sha384") or prev_sha)
                last_contract_sha = str(last_rec.get("contract_sha384") or "")
        except (OSError, json.JSONDecodeError):
            pass

    ledger_appended = False
    if last_contract_sha != digest:
        rec: dict[str, Any] = {
            "ts_utc": latest_doc["updated_utc"],
            "git_head_short": contract["git_head_short"],
            "contract_sha384": digest,
            "snapshot_file": snap_path.name,
            "training_freeze_active": training_freeze,
            "active_training_job_count": len(active_jobs),
            "prev_sha384": prev_sha,
        }
        rec["entry_sha384"] = canonical_sha384(rec)
        with ledger_path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(rec, sort_keys=True) + "\n")
            fh.flush()
            os.fsync(fh.fileno())
        ledger_appended = True

    return {
        "ok": True,
        **latest_doc,
        "latest_file": str(latest_path),
        "ledger_file": str(ledger_path),
        "ledger_appended": ledger_appended,
    }


def snapshot_for_next_generation(
    *,
    model_name: str,
    generation: int,
    out_dir: Path,
    sync_dir: Path | None = None,
    repo_root: Path | None = None,
    protected_roots: tuple[Path, ...] = PROTECTED_TRAINING_ROOTS,
) -> dict[str, Any]:
    """Pin the latest GEM live contract into a NEW generation folder without rewriting past runs."""
    clean_model = re.sub(r"[^a-zA-Z0-9_.-]+", "_", str(model_name or "gem-model").strip()) or "gem-model"
    gen_n = max(1, int(generation))
    dest_dir = assert_safe_sync_target(out_dir, protected_roots=protected_roots)
    dest_dir.mkdir(parents=True, exist_ok=True)

    pin_path = dest_dir / f"{clean_model}_gen_v{gen_n}_gem_contract.json"
    if pin_path.exists():
        return {
            "ok": False,
            "error": f"Generation v{gen_n} contract already sealed at {pin_path}; create generation v{gen_n + 1} instead.",
            "pin_path": str(pin_path),
            "immutable_preserved": True,
        }

    live = emit_live_sync_snapshot(sync_dir=sync_dir, repo_root=repo_root, protected_roots=protected_roots)
    pinned: dict[str, Any] = {
        "model_name": clean_model,
        "generation": gen_n,
        "pinned_utc": _utc_now_iso(),
        "immutable": True,
        "git_head_sha": live["git_head_sha"],
        "git_head_short": live["git_head_short"],
        "contract_sha384": live["contract_sha384"],
        "source_snapshot_file": live["snapshot_file"],
        "training_data_untouched": True,
        "constitutional": constitutional_metadata(),
    }
    pinned["pin_sha384"] = canonical_sha384(pinned)
    _atomic_write_json(pin_path, pinned)
    return {
        "ok": True,
        "pin_path": str(pin_path),
        "pinned": pinned,
    }


def check_gui_code_drift(
    boot_git_head: str,
    *,
    repo_root: Path | None = None,
    sync_dir: Path | None = None,
    proc_root: Path = Path("/proc"),
) -> dict[str, Any]:
    """Compare GUI boot git SHA against current disk HEAD and report training-freeze status."""
    disk = read_git_head_info(repo_root)
    jobs = detect_active_training_jobs(proc_root=proc_root)
    boot_clean = str(boot_git_head or "").strip()
    disk_sha = str(disk.get("head_sha") or "").strip()
    code_updated_on_disk = bool(boot_clean and disk_sha and boot_clean != disk_sha)

    sdir = Path(sync_dir) if sync_dir is not None else DEFAULT_LIVE_SYNC_DIR
    latest_p = sdir / "LATEST.json"
    latest_sha = ""
    if latest_p.is_file():
        try:
            latest_sha = str(json.loads(latest_p.read_text(encoding="utf-8")).get("contract_sha384") or "")
        except (OSError, json.JSONDecodeError):
            pass

    return {
        "sync_guard_contract": GEM_SYNC_GUARD_CONTRACT,
        "boot_git_short": boot_clean[:7] if boot_clean else "unknown",
        "disk_git_short": str(disk.get("head_short") or "unknown"),
        "branch": str(disk.get("branch") or "unknown"),
        "code_updated_on_disk": code_updated_on_disk,
        "restart_recommended": code_updated_on_disk,
        "latest_contract_sha384": latest_sha,
        "training_freeze_active": len(jobs) > 0,
        "active_training_jobs": jobs,
        "training_data_sealed": True,
        "editable_live_import": True,
    }


def install_git_sync_hooks(
    repo_root: Path | None = None,
    *,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Install non-destructive post-commit and post-merge hooks that emit immutable sync pointers."""
    root = Path(repo_root) if repo_root is not None else DEFAULT_REPO_ROOT
    hooks_dir = root / ".git" / "hooks"
    if not hooks_dir.is_dir():
        return {"ok": False, "error": f"Git hooks directory not found at {hooks_dir}", "installed": []}

    snippet = (
        f"\n{_HOOK_MARKER_BEGIN}\n"
        f'PYTHONPATH="{root / "src"}${{PYTHONPATH:+:$PYTHONPATH}}" '
        f"python3 -m caustic.gem_sync_guard sync >/dev/null 2>&1 || true\n"
        f"{_HOOK_MARKER_END}\n"
    )
    installed: list[str] = []
    for hook_name in ("post-commit", "post-merge"):
        hp = hooks_dir / hook_name
        existing = hp.read_text(encoding="utf-8") if hp.is_file() else "#!/usr/bin/env bash\n"
        if _HOOK_MARKER_BEGIN in existing:
            installed.append(f"{hook_name}:already_present")
            continue
        if not dry_run:
            hp.write_text(existing.rstrip() + "\n" + snippet, encoding="utf-8")
            hp.chmod(0o755)
        installed.append(f"{hook_name}:{'would_install' if dry_run else 'installed'}")

    return {"ok": True, "repo_root": str(root), "dry_run": bool(dry_run), "hooks": installed}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description="GEM Immutable Live Auto-Sync & Training-Data Isolation Guard."
    )
    sub = ap.add_subparsers(dest="cmd")
    sub.add_parser("status", help="Inspect git HEAD, active training jobs, and live sync pointer")
    sub.add_parser("sync", help="Emit immutable content-addressed live sync snapshot (0 training writes)")
    p_chk = sub.add_parser("check-path", help="Check whether a path is protected by the training isolation firewall")
    p_chk.add_argument("path")
    p_hook = sub.add_parser("install-hooks", help="Install post-commit/post-merge immutable live-sync hooks")
    p_hook.add_argument("--dry-run", action="store_true")

    args = ap.parse_args(argv)
    cmd = args.cmd or "status"
    if cmd == "sync":
        out = emit_live_sync_snapshot()
    elif cmd == "check-path":
        out = is_training_path_protected(args.path)
    elif cmd == "install-hooks":
        out = install_git_sync_hooks(dry_run=bool(args.dry_run))
    else:
        git_info = read_git_head_info()
        out = check_gui_code_drift(git_info.get("head_sha") or "")
    print(json.dumps(out, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())


__all__ = [
    "DEFAULT_LIVE_SYNC_DIR",
    "GEM_SYNC_GUARD_CONTRACT",
    "PROTECTED_TRAINING_ROOTS",
    "assert_safe_sync_target",
    "check_gui_code_drift",
    "compute_gem_live_contract",
    "detect_active_training_jobs",
    "emit_live_sync_snapshot",
    "install_git_sync_hooks",
    "is_training_path_protected",
    "read_git_head_info",
    "snapshot_for_next_generation",
]
