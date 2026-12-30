#!/usr/bin/env python3
"""Sync and verify version-controlled Rome OS (`zoe_gem_desktop.py` + `gem-rome-os`) inside LLM-Research-Dashboard."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import shutil

HERE = Path(__file__).resolve().parent
LIVE_DESKTOP = Path.home() / "zoe_gem_desktop.py"
LIVE_LAUNCHER = Path.home() / "bin" / "gem-rome-os"
TRACKED_DESKTOP = HERE / "zoe_gem_desktop.py"
TRACKED_LAUNCHER = HERE / "gem-rome-os"


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Snapshot or verify Rome OS scripts in git.")
    ap.add_argument("--pull-from-home", action="store_true", help="Copy ~/zoe_gem_desktop.py and ~/bin/gem-rome-os into git tracking")
    ap.add_argument("--check", action="store_true", help="Verify tracked copies match live copies")
    args = ap.parse_args(argv)

    if args.pull_from_home:
        shutil.copy2(LIVE_DESKTOP, TRACKED_DESKTOP)
        shutil.copy2(LIVE_LAUNCHER, TRACKED_LAUNCHER)

    res = {
        "tracked_desktop_exists": TRACKED_DESKTOP.is_file(),
        "tracked_launcher_exists": TRACKED_LAUNCHER.is_file(),
        "tracked_desktop_sha256": _sha256(TRACKED_DESKTOP) if TRACKED_DESKTOP.is_file() else "",
        "tracked_launcher_sha256": _sha256(TRACKED_LAUNCHER) if TRACKED_LAUNCHER.is_file() else "",
    }
    if LIVE_DESKTOP.is_file() and TRACKED_DESKTOP.is_file():
        res["desktop_in_sync"] = _sha256(LIVE_DESKTOP) == res["tracked_desktop_sha256"]
    if LIVE_LAUNCHER.is_file() and TRACKED_LAUNCHER.is_file():
        res["launcher_in_sync"] = _sha256(LIVE_LAUNCHER) == res["tracked_launcher_sha256"]
    print(json.dumps(res, indent=2))
    if args.check and not (res.get("desktop_in_sync", True) and res.get("launcher_in_sync", True)):
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
