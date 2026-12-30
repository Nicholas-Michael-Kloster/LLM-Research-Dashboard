"""Clean-room Digital Research GEM Suite bundled inside GEM.

Contains pure-Python & web clean-room source code:
  - workbench/        : 17 GEM .RSC, MZ/APP, overlay, Fontware, trap & C-lifter tools
  - gemseal/          : ChaCha20-Poly1305 streaming AEAD file sealer & tripwire
  - artline_formulas/ : SymPy-verified Digital Research Artline 2.0 formula catalog
  - flexos/           : Pure-Python Dave Dunfield .IMD -> .IMG converter & QEMU helper
  - cern_console/     : HELIOS + Atelier + VDI web/Python console source
"""
from __future__ import annotations

from pathlib import Path

DR_SUITE_ROOT = Path(__file__).resolve().parent
WORKBENCH_DIR = DR_SUITE_ROOT / "workbench"
GEMSEAL_DIR = DR_SUITE_ROOT / "gemseal"
ARTLINE_FORMULAS_DIR = DR_SUITE_ROOT / "artline_formulas"
FLEXOS_DIR = DR_SUITE_ROOT / "flexos"
CERN_CONSOLE_DIR = DR_SUITE_ROOT / "cern_console"


def list_bundled_source_files() -> list[Path]:
    """Return sorted relative-safe Paths of all bundled clean-room source files."""
    exts = {".py", ".js", ".html", ".css", ".json", ".md", ".sh"}
    out: list[Path] = []
    for p in sorted(DR_SUITE_ROOT.rglob("*")):
        if p.is_file() and "__pycache__" not in p.parts and p.suffix.lower() in exts:
            out.append(p)
    return out
