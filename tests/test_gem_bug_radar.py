#!/usr/bin/env python3
"""Unit tests for GEM Zero-Execution Bug Radar (Entry 049 production engine)."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

from caustic.gem_bug_radar import (
    BUG_RADAR_CONTRACT,
    analyze_static_ast,
    build_ast_claim_graph,
    compute_cross_family_ast_collision,
    compute_theorem15_dk,
    extract_critical_ast_spans,
    extract_spec_contract_omission,
    generate_one_op_mutants,
    scan_python_file,
    scan_python_source,
)


def test_clean_function_fast_pass_zero_execution():
    code = '''def sum_product(numbers):
    total = 0
    prod = 1
    for n in numbers:
        total += n
        prod *= n
    return total, prod
'''
    rep = scan_python_source(code, spec="Return (sum, product); empty list -> (0, 1).", entry_point="sum_product")
    assert rep["contract"] == BUG_RADAR_CONTRACT
    assert rep["zero_execution_enforced"] is True
    assert rep["decision"] == "FAST_PASS"
    assert rep["static_hygiene"]["static_defect_score"] == 0.0
    assert rep["spec_contract"]["contract_omission_rate"] == 0.0
    assert rep["critical_ast_span_count"] >= 3
    assert len(rep["backward_slice_lines"]) >= 5
    assert rep["constitutional"]["advisory_only"] is True
    assert rep["constitutional"]["clinical_action_authorized"] is False
    assert len(rep["receipt_sha384"]) == 96


def test_syntax_and_undef_and_mutable_default_flagged():
    bad_syntax = "def broken(x):\n    return x +\n"
    r1 = scan_python_source(bad_syntax, entry_point="broken")
    assert r1["decision"] == "FLAG_BUG"
    assert r1["static_hygiene"]["ast_parse_fail"] == 1

    undef_and_mut = "def f(x, acc=[]):\n    return x + ghost_var\n"
    r2 = scan_python_source(undef_and_mut, entry_point="f")
    assert r2["static_hygiene"]["mutable_default_flag"] == 1
    assert r2["static_hygiene"]["undefined_name_count"] == 1
    assert "ghost_var" in r2["static_hygiene"]["undefined_names"]
    assert r2["decision"] in ("FLAG_BUG", "ABSTAIN_TO_EXECUTION")


def test_bpe_and_rename_invariance_vs_mutant_collision():
    orig = '''def count_pos(nums):
    c = 0
    for x in nums:
        if x > 0:
            c += 1
    return c
'''
    renamed = '''def count_pos(arr):
    ans = 0
    for val in arr:
        if val > 0:
            ans += 1
    return ans
'''
    g1 = build_ast_claim_graph(orig, "count_pos")
    g2 = build_ast_claim_graph(renamed, "count_pos")
    col_same = compute_cross_family_ast_collision(g1, [g2])
    assert col_same["ast_jaccard_dist"] == 0.0
    assert col_same["vpin_xfam_ast"] == 0.0

    muts = generate_one_op_mutants(orig, "count_pos", max_mutants=4)
    assert len(muts) >= 2
    g_mut = build_ast_claim_graph(muts[0]["mutated_code"], "count_pos")
    col_mut = compute_cross_family_ast_collision(g1, [g_mut])
    assert col_mut["ast_boundary_div"] > 0.0


def test_theorem15_dk_and_docstring_omission():
    dk_same = compute_theorem15_dk([[0.9, 0.1], [0.9, 0.1]])
    assert dk_same["d_k"] == 0.0
    dk_diff = compute_theorem15_dk([[0.9, 0.1], [0.1, 0.9]])
    assert abs(dk_diff["d_k"] - 0.32) < 1e-6
    assert dk_diff["identity_err"] < 1e-12

    om = extract_spec_contract_omission(
        "Return unique sorted lowercase tokens; handle negative numbers.",
        "def clean(xs):\n    return xs\n",
        "clean",
    )
    assert om["contract_omission_rate"] == 1.0
    assert "uniqueness" in om["contracts_missing"]


def test_scan_python_file_and_mutants(tmp_path: Path):
    p = tmp_path / "sample.py"
    p.write_text("def clamp_pos(x):\n    if x < 0:\n        return 0\n    return x\n", encoding="utf-8")
    rep = scan_python_file(p, entry_point="clamp_pos", include_mutants=True)
    assert rep["file_path"] == str(p)
    assert rep["decision"] == "FAST_PASS"
    assert len(rep["one_op_mutant_loci"]) >= 1


def test_cli_bug_radar_json(tmp_path: Path):
    p = tmp_path / "ok.py"
    p.write_text("def inc(x):\n    return x + 1\n", encoding="utf-8")
    proc = subprocess.run(
        [sys.executable, "-m", "caustic.cli", "bug-radar", str(p), "--entry-point", "inc", "--mutants", "--json"],
        capture_output=True,
        text=True,
        check=True,
    )
    data = json.loads(proc.stdout)
    assert data["contract"] == BUG_RADAR_CONTRACT
    assert data["decision"] == "FAST_PASS"
    assert data["zero_execution_enforced"] is True
    assert len(data["one_op_mutant_loci"]) >= 1

