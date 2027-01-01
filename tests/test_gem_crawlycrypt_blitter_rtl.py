"""
Pytest verification suite for Track 2 Atari ST BLiTTER SystemVerilog RTL.

Executes:
  - Verilator (--lint-only -Wall and -DFORMAL) + Icarus (-g2012 -Wall) lint
  - Icarus Verilog (-g2012 + vvp) hardware testbench
  - Verilator C++ lockstep simulation vs native/c99/dri_atari_blitter.c (5,600+ vectors)
  - Z3 BitVec unbounded formal proofs (6 theorems, all UNSAT = proved)
  - Zero U+2014 em-dash and constitutional invariant hygiene audit
"""

from __future__ import annotations

import json
import pathlib
import shutil
import subprocess
import sys

import pytest

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
RTL_DIR = REPO_ROOT / "native" / "rtl_atari_blitter"

OWNED_FILES = [
    RTL_DIR / "rtl" / "atari_blitter_pkg.sv",
    RTL_DIR / "rtl" / "atari_blitter_core.sv",
    RTL_DIR / "tb" / "tb_atari_blitter_lockstep.cpp",
    RTL_DIR / "tb" / "tb_atari_blitter_icarus.sv",
    RTL_DIR / "prove_atari_blitter_z3.py",
    RTL_DIR / "Makefile",
    pathlib.Path(__file__).resolve(),
]


def _run_make(target: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["make", "-C", str(RTL_DIR), f"PYTHON_Z3={sys.executable}", target],
        capture_output=True,
        text=True,
        timeout=180,
        check=False,
    )


def test_blitter_rtl_files_exist_and_zero_em_dash() -> None:
    """All Track 2 RTL files exist and contain zero U+2014 em dashes."""
    for path in OWNED_FILES:
        assert path.is_file(), f"Missing Track 2 artifact: {path}"
        content = path.read_text(encoding="utf-8")
        assert "\u2014" not in content, f"U+2014 em dash found in {path}"


def test_blitter_rtl_lint_zero_warnings() -> None:
    """Verilator (-Wall + FORMAL) and Icarus (-g2012 -Wall) lint with 0 warnings."""
    if not shutil.which("verilator") or not shutil.which("iverilog"):
        pytest.skip("verilator or iverilog not installed")

    proc = _run_make("lint")
    combined = proc.stdout + proc.stderr
    assert proc.returncode == 0, f"lint failed:\n{combined}"
    assert "LINT_PASS" in proc.stdout
    assert "warning:" not in combined.lower()
    assert "sorry:" not in combined.lower()


def test_blitter_rtl_sim_icarus() -> None:
    """Icarus Verilog testbench passes all 7 hardware suites + CSR 0x3E == 0x0009."""
    if not shutil.which("iverilog") or not shutil.which("vvp"):
        pytest.skip("iverilog or vvp not installed")

    proc = _run_make("sim-icarus")
    combined = proc.stdout + proc.stderr
    assert proc.returncode == 0, f"sim-icarus failed:\n{combined}"
    assert "ICARUS_ATARI_BLITTER_ALL_PASS" in proc.stdout
    assert "csr=0x0009" in proc.stdout
    assert "warning:" not in combined.lower()
    assert "sorry:" not in combined.lower()


def test_blitter_rtl_sim_verilator_lockstep() -> None:
    """Verilator C++ lockstep vs C99 golden passes 5,600+ blits with 0 mismatches."""
    if not shutil.which("verilator"):
        pytest.skip("verilator not installed")

    proc = _run_make("sim-verilator")
    combined = proc.stdout + proc.stderr
    assert proc.returncode == 0, f"sim-verilator failed:\n{combined}"
    assert "VERILATOR_LOCKSTEP_PASS:" in proc.stdout
    assert "mismatches=0" in proc.stdout

    # Verify >= 5000 vectors executed
    marker = [line for line in proc.stdout.splitlines() if "VERILATOR_LOCKSTEP_PASS:" in line][-1]
    tokens = dict(tok.split("=", 1) for tok in marker.split()[1:] if "=" in tok)
    assert int(tokens["vectors"]) >= 5000
    assert int(tokens["dst_rmw_reads"]) > 0
    assert int(tokens["bus_yields"]) > 0


def test_blitter_rtl_prove_z3() -> None:
    """All 6 unbounded Z3 BitVec theorems prove UNSAT with constitutional invariants."""
    pytest.importorskip("z3")

    proc = _run_make("prove-z3")
    combined = proc.stdout + proc.stderr
    assert proc.returncode == 0, f"prove-z3 failed:\n{combined}"
    assert "Z3_ATARI_BLITTER_ALL_6_THEOREMS_PROVED_UNSAT" in proc.stdout

    # Parse JSON report block from stdout
    json_start = proc.stdout.index("{")
    json_end = proc.stdout.rindex("}") + 1
    report = json.loads(proc.stdout[json_start:json_end])
    assert report["theorems_proved"] == 6
    assert report["all_unsat_proved"] is True
    inv = report["constitutional_invariants"]
    assert inv["advisory_only"] is True
    assert inv["clinical_action_authorized"] is False
    assert inv["cure_claim"] is False
    assert inv["wet_lab_validation_required"] is True
    assert inv["sentience_claimed"] is False
    assert inv["zoe_clone_claimed"] is False
    assert inv["l5_agi_qualified"] is False
