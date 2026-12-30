"""Automated tests for Deep CERN Bucket-2 Forensics (11-signal VHDL triage, 5 new iverilog proofs, remaining captures & CAD)."""
from __future__ import annotations

from pathlib import Path

from caustic.gem_cern_12track import resolve_cern_boutique_root
from caustic.gem_cern_deep_bucket2 import (
    CERN_BUCKET2_CONTRACT,
    audit_remaining_captures_and_mechanical,
    run_cern_bucket2_suite,
    run_vhdl_11signal_triage_and_5new_proofs,
)
from caustic.gem_cern_hci_engine import CONSTITUTIONAL_INVARIANTS


def test_five_new_cern_vhdl_bugs_live_iverilog_and_11signal_triage(tmp_path: Path) -> None:
    res = run_vhdl_11signal_triage_and_5new_proofs(tmp_path / "b2_rtl")
    assert res["ok"] is True
    assert res["total_triaged"] == 11
    assert res["true_bugs_count"] == 6
    assert res["false_positives_count"] == 5
    assert res["new_iverilog_proven"] == 5
    assert res["cumulative_iverilog_proven"] == 13
    assert all(p["proven_live"] is True for p in res["proofs"])
    assert res["constitutional"] == CONSTITUTIONAL_INVARIANTS


def test_remaining_cern_captures_and_mechanical_when_mounted(tmp_path: Path) -> None:
    root = resolve_cern_boutique_root()
    if root is None:
        return
    rem = audit_remaining_captures_and_mechanical(root, tau=0.12)
    assert rem["ok"] is True
    assert rem["ila_ods"]["data_rows"] >= 130
    assert rem["root_termhist"]["total_lines"] >= 700000
    assert rem["stavelet_pptx"]["slides"] == 8
    assert rem["hardware_and_mechanical"]["total_files"] >= 700
    assert rem["exact_sorted_knot_max_abs_err"] < 1e-14

    full = run_cern_bucket2_suite(tmp_path / "b2_full", boutique_root=root, tau=0.12)
    assert full["ok"] is True
    assert Path(full["pt2_deck"]["preview_png"]).is_file()
    assert len(full["receipt_sha384"]) == 96


def test_bucket2_hygiene() -> None:
    src = Path(__file__).resolve().parents[1] / "src" / "caustic" / "gem_cern_deep_bucket2.py"
    txt = src.read_text(encoding="utf-8")
    assert "\u2014" not in txt
    assert "/home/cowboy" not in txt
    assert CERN_BUCKET2_CONTRACT in txt
