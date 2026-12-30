"""Parity, integrity, and zero-leak tests for Entry 050 CERN FPGA & FELIX Regmap module."""
from __future__ import annotations

from pathlib import Path

from caustic.cern_fpga_regmap_metacog import (
    DEFAULT_CERN_ROOT,
    assert_zero_leaks,
    canonical_sha384,
    evaluate_cern_fpga_regmap_metacognition,
)


def test_offline_snapshot_entry050_metrics_and_receipt() -> None:
    rep = evaluate_cern_fpga_regmap_metacognition(cern_root=Path("/nonexistent"))
    assert rep["source_mode"] == "offline_verified_snapshot"
    assert canonical_sha384({k: v for k, v in rep.items() if k != "receipt_sha384"}) == rep["receipt_sha384"]
    assert_zero_leaks(rep)
    assert rep["xilinx_bitstream_fleet"]["total_bitstreams"] == 1387
    assert rep["xilinx_bitstream_fleet"]["truncated_count"] == 2
    assert rep["xilinx_bitstream_fleet"]["userid_default_0xffffffff_count"] == 1329
    assert rep["felix_regmap_evolution"]["exact_single_step_transition"] is True
    assert rep["felix_regmap_evolution"]["pre_v4_a3_count"] == 12
    assert rep["felix_regmap_evolution"]["v4_plus_a2_count"] == 22
    assert rep["vivado_ltx_aperture"]["ltx_files_count"] == 37
    assert rep["vivado_ltx_aperture"]["total_probes"] == 1561
    assert rep["vivado_ltx_aperture"]["all_below_100ppm"] is True
    assert rep["caen_ihex_integrity"]["total_ihex_records"] == 55835
    assert rep["caen_ihex_integrity"]["total_bad_checksums"] == 0
    assert rep["caen_ihex_integrity"]["alias_groups_count"] == 3
    assert rep["bcc_vhdl_lineage"]["releases_count"] == 8
    assert rep["bcc_vhdl_lineage"]["theorem_15_structural_d_8"] == 0.002385


def test_live_vs_offline_bit_for_bit_parity_when_cern_mounted() -> None:
    if not DEFAULT_CERN_ROOT.is_dir():
        return
    live = evaluate_cern_fpga_regmap_metacognition(cern_root=DEFAULT_CERN_ROOT)
    off = evaluate_cern_fpga_regmap_metacognition(cern_root=Path("/nonexistent"))
    assert live["source_mode"] == "live_readonly_cern_boutique"
    for key in (
        "xilinx_bitstream_fleet",
        "felix_regmap_evolution",
        "vivado_ltx_aperture",
        "caen_ihex_integrity",
        "bcc_vhdl_lineage",
    ):
        assert live[key] == off[key], f"Live vs offline mismatch in {key}"
