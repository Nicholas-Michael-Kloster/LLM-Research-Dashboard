"""Unit tests for `caustic.gem_protein_seismograph` (OMR Entry 058 / Idea Vault #16)."""
from __future__ import annotations

import math
from pathlib import Path
import sys
import unittest

REPO_ROOT = Path(__file__).resolve().parent.parent
SRC_ROOT = REPO_ROOT / "src"
if str(SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(SRC_ROOT))

from caustic.gem_protein_seismograph import (
    AA20,
    compute_flanking_seismograph_shift,
    infer_wildtype_from_dms_rows,
    jensen_shannon_divergence_nats,
    normalize_aa20_probs,
    parse_single_mutant,
    score_mutation_from_two_vendors,
    site_simplex_geometry,
)


class TestGemProteinSeismograph(unittest.TestCase):
    def test_conserved_vs_uniform_simplex_geometry(self) -> None:
        u20 = [1.0 / 20.0] * 20
        gu = site_simplex_geometry(u20, tau=0.05)
        self.assertEqual(gu["a_tau"], 0)  # 0.05 is not strictly > 0.05
        self.assertAlmostEqual(gu["phi4"], 20.0 ** (-0.75), places=5)

        conserved = normalize_aa20_probs([8.0] + [0.0] * 19)
        gc = site_simplex_geometry(conserved, tau=0.05)
        self.assertEqual(gc["a_tau"], 1)
        self.assertGreater(gc["phi4"], 0.95)
        self.assertEqual(gc["top1_aa"], "A")

    def test_d_js_bounds_and_symmetry(self) -> None:
        p = normalize_aa20_probs([4.0, 2.0] + [0.0] * 18)
        q = normalize_aa20_probs([0.0, 4.0, 2.0] + [0.0] * 17)
        self.assertAlmostEqual(jensen_shannon_divergence_nats(p, p), 0.0, places=9)
        d_pq = jensen_shannon_divergence_nats(p, q)
        d_qp = jensen_shannon_divergence_nats(q, p)
        self.assertAlmostEqual(d_pq, d_qp, places=9)
        self.assertGreater(d_pq, 0.0)
        self.assertLessEqual(d_pq, math.log(2.0) + 1e-9)

    def test_counterexample_f58a_and_two_vendor_scoring(self) -> None:
        # Conserved WT='K' (idx 8), conservative 'R' (idx 14), radical 'P' (idx 12)
        logits1 = [0.0] * 20
        logits1[8] = 6.0   # K
        logits1[14] = 4.0  # R (conservative)
        logits1[12] = -2.0 # P (radical)
        p1 = normalize_aa20_probs(logits1)
        p2 = normalize_aa20_probs([x * 0.9 for x in logits1])

        s_cons = score_mutation_from_two_vendors(p1, p2, wt_aa="K", mut_aa="R")
        s_rad = score_mutation_from_two_vendors(p1, p2, wt_aa="K", mut_aa="P")
        # Theorem P58.3 (F58a): site-only A_tau & Phi_4 are identical for both mutations at site i
        self.assertEqual(s_cons["mean_a_tau"], s_rad["mean_a_tau"])
        self.assertEqual(s_cons["mean_phi4"], s_rad["mean_phi4"])
        # Residue-specific LLR & Phi_4-weighted consensus strictly separate conservative > radical
        self.assertGreater(s_cons["llr_phi4_weighted"], s_rad["llr_phi4_weighted"])
        self.assertTrue(s_cons["constitutional"]["advisory_only"])
        self.assertFalse(s_cons["constitutional"]["clinical_action_authorized"])
        self.assertTrue(s_cons["constitutional"]["wet_lab_validation_required"])

    def test_flanking_seismograph_and_wt_inference_and_hygiene(self) -> None:
        rows = [{"mutant": "M1A", "mutated_sequence": "AQIFVK"}]
        wt, off = infer_wildtype_from_dms_rows(rows)
        self.assertEqual(wt, "MQIFVK")
        self.assertEqual(off, 0)
        self.assertEqual(parse_single_mutant("K6R"), ("K", 5, "R"))
        self.assertIsNone(parse_single_mutant("K6R:L8V"))

        pw = normalize_aa20_probs([5.0] + [0.0] * 19)
        pm_near = normalize_aa20_probs([4.8, 0.2] + [0.0] * 18)
        pm_far = normalize_aa20_probs([0.0, 5.0] + [0.0] * 18)
        sh_near = compute_flanking_seismograph_shift([pw, pw], [pm_near, pm_near])
        sh_far = compute_flanking_seismograph_shift([pw, pw], [pm_far, pm_far])
        self.assertGreater(sh_far["mean_flank_d_js"], sh_near["mean_flank_d_js"])

        for rel in (
            "src/caustic/gem_protein_seismograph.py",
            "proofs/verify_entry058_protein_seismograph_theorems.py",
            "tests/test_gem_protein_seismograph.py",
        ):
            txt = (REPO_ROOT / rel).read_text(encoding="utf-8")
            self.assertNotIn("\u2014", txt, f"Found U+2014 em dash in {rel}")


if __name__ == "__main__":
    unittest.main()
