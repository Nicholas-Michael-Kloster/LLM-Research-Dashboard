"""Tests for CERN Wave 2-5 Corpus Fleet, Trenz Truncated-Tail Envelope, & Endeavour Timing."""
from __future__ import annotations

import json
from pathlib import Path
import unittest

from caustic.cern_wave_corpus_metacog import (
    DEFAULT_CERN_ANALYSIS_DIR,
    assert_zero_leaks,
    canonical_sha384,
    evaluate_cern_wave_corpus_and_timing,
)


class TestCernWaveCorpusMetacog(unittest.TestCase):
    def test_offline_determinism_and_theorems_89_to_91(self) -> None:
        missing = Path("/nonexistent_cern_wave_path_xyz")
        r1 = evaluate_cern_wave_corpus_and_timing(missing)
        r2 = evaluate_cern_wave_corpus_and_timing(missing)
        self.assertEqual(r1["receipt_sha384"], r2["receipt_sha384"])
        saved = r1.pop("receipt_sha384")
        self.assertEqual(saved, canonical_sha384(r1))
        assert_zero_leaks(r1)

        # Theorem 89 Trenz truncated envelope
        env = r1["trenz_truncated_stream"]["envelope_all_recovered"]
        self.assertAlmostEqual(env["alpha_observed"], 3753 / 5852, places=5)
        self.assertGreaterEqual(env["a_tau_max"] - env["a_tau_min"], 2)
        self.assertGreater(env["phi4_width"], 0.25)
        self.assertFalse(env["commit_certifiable"])
        self.assertEqual(env["gate"], "TRUNCATED_DEFER")

        # Theorem 90 Endeavour exact elementary-symmetric separability
        end = r1["endeavour_timing_tomography"]
        self.assertEqual(end["total_rtl_timing_cases"], 1134)
        self.assertEqual(end["max_separability_abs_error"], 0.0)
        self.assertEqual(end["reentrant_a_tau_sequence"], [1, 2, 2, 2, 1])

        # Theorem 91 XSA monoculture & Law of Total Brier Variance
        xsa = r1["wave_fleets"]["xsa_8"]
        self.assertAlmostEqual(xsa["monoculture_sharpness_gap"], 1.0 - 8 ** (-0.75), places=6)
        decomp = r1["wave_fleets"]["law_of_total_brier_variance"]
        self.assertLessEqual(decomp["decomposition_residual"], 1e-12)

        # WDB F46c morphology vs provenance
        wdb = r1["wdb_morphology_vs_provenance"]
        self.assertEqual(wdb["physical_morphology_metrics"]["a_tau"], 4)
        self.assertGreater(wdb["phi4_provenance_gap"], 0.50)

    def test_live_readonly_parity_if_mounted(self) -> None:
        if not (DEFAULT_CERN_ANALYSIS_DIR / "endeavour/correlated-findings.json").is_file():
            self.skipTest("External read-only CERN Boutique mount unavailable")

        live = evaluate_cern_wave_corpus_and_timing(DEFAULT_CERN_ANALYSIS_DIR)
        off = evaluate_cern_wave_corpus_and_timing(Path("/nonexistent_xyz"))
        self.assertEqual(live["source_mode"], "live_readonly_cern_boutique")
        self.assertEqual(live["trenz_truncated_stream"], off["trenz_truncated_stream"])
        self.assertEqual(live["endeavour_timing_tomography"], off["endeavour_timing_tomography"])
        self.assertEqual(live["manifest_9965"], off["manifest_9965"])
        self.assertEqual(live["wave_fleets"], off["wave_fleets"])
        self.assertEqual(live["wdb_morphology_vs_provenance"], off["wdb_morphology_vs_provenance"])
        raw = json.dumps(live, ensure_ascii=False)
        self.assertNotIn("/home/", raw)
        self.assertNotIn("/media/", raw)
        self.assertNotIn("\u2014", raw)


if __name__ == "__main__":
    unittest.main()
