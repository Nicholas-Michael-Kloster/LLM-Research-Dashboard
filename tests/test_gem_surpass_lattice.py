"""Unit tests for the Adapt-Advance-Surpass B_2 Boolean Join-Semilattice."""
from __future__ import annotations

from pathlib import Path
import sys
import unittest

REPO_ROOT = Path(__file__).resolve().parent.parent
SRC_ROOT = REPO_ROOT / "src"
if str(SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(SRC_ROOT))

from caustic.gem_surpass_lattice import (
    SurpassLatticeLatch,
    SurpassState,
    evaluate_release_wave,
    lattice_join,
    lattice_leq,
    verify_motto_identities,
)


class TestSurpassLattice(unittest.TestCase):
    def test_all_motto_identities_and_axioms(self) -> None:
        rep = verify_motto_identities()
        self.assertTrue(rep["all_ok"])
        a = SurpassState.ADAPT
        v = SurpassState.ADVANCE
        s = SurpassState.SURPASS
        self.assertEqual(lattice_join(a, v, s), s)
        self.assertEqual(lattice_join(a, s), s)
        self.assertEqual(lattice_join(v, s), s)
        self.assertEqual(lattice_join(v, a), s)
        self.assertNotEqual(a, s)
        self.assertNotEqual(v, s)
        self.assertTrue(lattice_leq(a, s))
        self.assertTrue(lattice_leq(v, s))
        self.assertFalse(lattice_leq(a, v))
        self.assertFalse(lattice_leq(v, a))

    def test_latch_requires_both_adapt_and_advance_and_fails_closed_on_fault(self) -> None:
        latch = SurpassLatticeLatch()
        # Advance alone (e.g., static bandpass without factual adaptation) stays ADVANCE != SURPASS
        e1 = latch.step(adapt_ok=False, advance_ok=True, note="k_band_static")
        self.assertEqual(e1.next_state, SurpassState.ADVANCE)
        # Adding epistemic adaptation joins ADVANCE | ADAPT = SURPASS
        e2 = latch.step(adapt_ok=True, advance_ok=False, note="diverge_crystallize_annealing")
        self.assertEqual(e2.next_state, SurpassState.SURPASS)
        # Further fault-free steps remain monotonically at SURPASS
        e3 = latch.step(adapt_ok=False, advance_ok=False, note="steady_state")
        self.assertEqual(e3.next_state, SurpassState.SURPASS)
        # Fail-closed integrity fault resets latch to IDLE
        e4 = latch.step(adapt_ok=True, advance_ok=True, integrity_fault=True, note="tamper_detected")
        self.assertEqual(e4.next_state, SurpassState.IDLE)

    def test_evaluate_release_wave_emits_sha384_receipt_and_zero_em_dashes(self) -> None:
        summary = evaluate_release_wave([
            {"adapt_ok": True, "advance_ok": False, "note": "Ed25519 fail-closed signing"},
            {"adapt_ok": False, "advance_ok": True, "note": "Hermetic AppImage/ELF/deb"},
            {"adapt_ok": True, "advance_ok": True, "note": "Entry 057 Diverge->Crystallize"},
        ])
        self.assertTrue(summary["surpass_achieved"])
        self.assertEqual(summary["final_state"], "surpass")
        self.assertEqual(len(summary["receipt_sha384"]), 96)

        for rel in (
            "src/caustic/gem_surpass_lattice.py",
            "proofs/verify_surpass_lattice_theorems.py",
            "tests/test_gem_surpass_lattice.py",
        ):
            txt = (REPO_ROOT / rel).read_text(encoding="utf-8")
            self.assertNotIn("\u2014", txt, f"Found U+2014 em dash in {rel}")


if __name__ == "__main__":
    unittest.main()
