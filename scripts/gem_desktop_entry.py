#!/usr/bin/env python3
"""PyInstaller GUI entrypoint for standalone Windows (.exe) and Apple macOS (.app) builds."""
from __future__ import annotations

import multiprocessing
import sys


def main() -> int:
    multiprocessing.freeze_support()
    from caustic.cli import main as cli_main

    if len(sys.argv) <= 1:
        return cli_main(["gui", "--backend", "qt"])
    return cli_main(sys.argv[1:])


if __name__ == "__main__":
    raise SystemExit(main())
