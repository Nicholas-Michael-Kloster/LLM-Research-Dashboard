"""Verification tests for GEM Foundry (Silicon-Down Distillation Studio & C99 Gate)."""
from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys

from caustic.gem_foundry import (
    audit_core_fleet,
    audit_single_core,
    discover_c99_cores,
    render_foundry_previews,
    scaffold_freestanding_core,
)


def test_makefile_c99_silicon_gate_passes() -> None:
    repo = Path(__file__).resolve().parents[1]
    proc = subprocess.run(
        ["make", "-C", str(repo / "native" / "c99"), "verify"],
        capture_output=True,
        text=True,
        check=True,
    )
    assert "[PASS] All Silicon-Down Distillation C99 gates succeeded." in proc.stdout


def test_foundry_fleet_audit_and_gem_reactor_5_stages() -> None:
    cores = discover_c99_cores()
    assert "gem_reactor" in cores
    assert len(cores) >= 4

    rep = audit_single_core("gem_reactor", run_asan=True)
    assert rep["overall"] == "PASS"
    assert rep["undef_count"] == 0
    assert 0 < rep["text_bytes"] <= rep["ceiling_bytes"]
    assert len(rep["stages"]) == 5
    assert all(st["pass"] for st in rep["stages"][:4])

    fleet = audit_core_fleet(run_asan=False)
    assert fleet["ok"] is True
    assert fleet["zero_libc_count"] >= 4
    assert len(fleet["receipt_sha384"]) == 96
    assert fleet["constitutional"]["advisory_only"] is True


def test_foundry_scaffolder_generates_passing_freestanding_core(tmp_path: Path) -> None:
    res = scaffold_freestanding_core(
        "demo_kv_ring",
        preset="kv_table",
        ceiling_bytes=4096,
        domain="Test Zero-Heap KV Ring",
        out_dir=tmp_path,
        run_gate=True,
    )
    assert res["ok"] is True
    assert res["core"] == "gem_demo_kv_ring"
    assert Path(res["header_path"]).is_file()
    assert Path(res["source_path"]).is_file()
    assert Path(res["test_path"]).is_file()
    gate = res["gate"]
    assert gate["compiled_freestanding"] is True
    assert gate["undef_symbols"] == 0
    assert gate["asan_pass"] is True
    assert gate["all_pass"] is True


def test_foundry_preview_renders_and_cli_verify_all(tmp_path: Path) -> None:
    fleet = audit_core_fleet(run_asan=False)
    paths = render_foundry_previews(tmp_path / "previews", fleet=fleet)
    assert set(paths.keys()) == {"fleet", "pipeline", "compositor"}
    for p in paths.values():
        pp = Path(p)
        assert pp.is_file() and pp.stat().st_size > 20_000

    proc = subprocess.run(
        [sys.executable, "-m", "caustic.cli", "foundry", "--verify-all", "--json"],
        capture_output=True,
        text=True,
        check=True,
    )
    doc = json.loads(proc.stdout)
    assert doc["ok"] is True
    assert doc["core_count"] >= 4
