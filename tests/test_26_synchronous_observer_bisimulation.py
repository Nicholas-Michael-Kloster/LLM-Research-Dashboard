"""Test Suite 26: synchronous observers, Lesar-style exhaustive checks, bisimulation reduction."""
from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys
import unittest

from zoe_mode import canonical_sha384
from zoe_mode.synchronous_observer_v1 import (
    QUOTIENT_NAMES,
    build_conformal_router_kernel,
    calibration_dependency_edges,
    check_causality_dag,
    once_b_from_a_to_c,
    reduce_automaton_bisimulation,
    verify_safety_exhaustive,
    weak_traces,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
RECEIPT = REPO_ROOT / "evidence" / "synchronous_observer_bisimulation_v1.json"
PROOF = REPO_ROOT / "proofs" / "verify_synchronous_observer_bisimulation_v1.py"


class TestSynchronousObserverBisimulation(unittest.TestCase):
    def test_valid_kernel_passes_all_four_observers(self) -> None:
        rep = verify_safety_exhaustive(build_conformal_router_kernel(), calibration_dependency_edges())
        self.assertTrue(rep["all_safe"])
        self.assertEqual(rep["reachable_kernel_states"], 6)
        self.assertEqual(rep["counterexamples"], {})

    def test_unquarantined_emit_gives_shortest_counterexample(self) -> None:
        rep = verify_safety_exhaustive(build_conformal_router_kernel(True), calibration_dependency_edges())
        self.assertFalse(rep["all_safe"])
        self.assertEqual(rep["counterexamples"]["OBS_1_NO_TAINTED_EMIT"], ["taint?/quarantine!", "commit?/emit_ok!"])
        self.assertFalse(rep["per_observer"]["OBS_3_BOUNDED_CONTAINMENT"])

    def test_zero_delay_feedback_rejected_statically(self) -> None:
        bad = check_causality_dag(calibration_dependency_edges(zero_delay_cal_feedback=True))
        good = check_causality_dag(calibration_dependency_edges())
        self.assertFalse(bad["causality_ok"])
        self.assertGreaterEqual(bad["instantaneous_cycle_count"], 1)
        self.assertTrue(good["causality_ok"])
        self.assertEqual(good["instantaneous_cycle_count"], 0)

    def test_once_b_from_a_to_c_combinator(self) -> None:
        ok, pend = once_b_from_a_to_c(False, True, False, False)
        self.assertTrue(ok and pend)
        ok, _ = once_b_from_a_to_c(True, False, False, True)
        self.assertFalse(ok)
        ok, pend = once_b_from_a_to_c(True, False, True, True)
        self.assertTrue(ok and not pend)

    def test_bisimulation_collapses_six_states_to_three(self) -> None:
        kernel = build_conformal_router_kernel()
        red = reduce_automaton_bisimulation(kernel, names=QUOTIENT_NAMES)
        self.assertEqual((red["full_states"], red["quotient_states"]), (6, 3))
        self.assertEqual(sorted(red["blocks"]), ["C0_READY", "C1_ESCALATED", "C2_CONTAINED"])
        self.assertTrue(red["deterministic"])
        self.assertEqual(red["iterations"][-1]["blocks"], red["iterations"][-2]["blocks"])
        self.assertEqual(weak_traces(kernel, 5), weak_traces(red["quotient"], 5))
        self.assertTrue(verify_safety_exhaustive(red["quotient"])["all_safe"])

    def test_flawed_kernel_quotient_still_violates(self) -> None:
        flawed = build_conformal_router_kernel(True)
        red = reduce_automaton_bisimulation(flawed, names=QUOTIENT_NAMES)
        self.assertGreater(red["quotient_states"], 3)
        self.assertFalse(verify_safety_exhaustive(red["quotient"])["all_safe"])

    def test_proof_script_exit_zero_and_receipt_schema(self) -> None:
        proc = subprocess.run([sys.executable, str(PROOF)], capture_output=True, text=True, cwd=REPO_ROOT)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        doc = json.loads(RECEIPT.read_text(encoding="utf-8"))
        self.assertTrue(doc["all_zero_residual_verified"])
        self.assertEqual([t["id"] for t in doc["theorems"]], ["P18.1", "P18.2", "P18.3"])
        self.assertTrue(all(t["verified"] for t in doc["theorems"]))
        self.assertFalse(doc["constitutional_invariants"]["sentience_claimed"])
        self.assertNotIn("/home/cowboy", RECEIPT.read_text(encoding="utf-8"))
        recorded = doc.pop("receipt_sha384")
        self.assertEqual(canonical_sha384(doc), recorded)


if __name__ == "__main__":
    unittest.main()
