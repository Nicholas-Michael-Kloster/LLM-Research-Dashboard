"""Tests for CERN Pillar 8 (stlog880 + redacted root_termhist) & Pillar 9 (19-subsystem fleet)."""
from __future__ import annotations

import json
from pathlib import Path
import unittest

from caustic.cern_multidetector_metacog import (
    DEFAULT_CERN_ANALYSIS_DIR,
    DEFAULT_CERN_DATA_DIR,
    assert_zero_leaks,
    canonical_sha384,
    evaluate_multidetector_bundle,
    evaluate_pillar_8_daq_logs,
    evaluate_pillar_9_multidetector,
)


class TestCernMultidetectorMetacog(unittest.TestCase):
    def test_offline_fallback_and_receipt_determinism(self) -> None:
        missing = Path("/nonexistent_cern_offline_path_xyz")
        b1 = evaluate_multidetector_bundle(missing, missing)
        b2 = evaluate_multidetector_bundle(missing, missing)
        self.assertEqual(b1["receipt_sha384"], b2["receipt_sha384"])
        saved = b1.pop("receipt_sha384")
        self.assertEqual(saved, canonical_sha384(b1))
        assert_zero_leaks(b1)

        p8 = b1["pillar_8_daq_logs"]
        self.assertEqual(p8["source_mode"], "offline_verified_snapshot")
        self.assertEqual(p8["combined_summary_rows"], 1439)
        self.assertEqual(p8["combined_nonzero_counter_rows"], 0)
        self.assertTrue(p8["zero_telemetry_illusion_detected"])
        self.assertEqual(p8["health_gate"]["decision"], "ABSTAIN")
        self.assertEqual(p8["theorem_84b_kl_bits"], 0.0)

        p9 = b1["pillar_9_multidetector"]
        self.assertEqual(p9["subsystems_count"], 19)
        self.assertGreater(p9["theorem_15_fleet_d_19"], 0.05)
        self.assertLess(p9["theorem_15_fleet_d_19"], 2.0 / 3.0)
        by_name = {s["subsystem"]: s for s in p9["subsystems"]}
        self.assertEqual(by_name["Endeavour"]["raw_counts"]["fault_or_unverified"], 6)
        self.assertEqual(by_name["WDB-Waveforms"]["raw_counts"]["fault_or_unverified"], 360)
        self.assertEqual(by_name["WDB-Waveforms"]["metrics"]["decision"], "ABSTAIN")
        self.assertEqual(by_name["TIM-FPGA"]["metrics"]["decision"], "COMMIT")

        inv = b1["constitutional"]
        self.assertTrue(inv["advisory_only"])
        self.assertFalse(inv["clinical_action_authorized"])
        self.assertFalse(inv["cure_claim"])
        self.assertTrue(inv["wet_lab_validation_required"])
        self.assertFalse(inv["sentience_claimed"])
        self.assertFalse(inv["zoe_clone_claimed"])
        self.assertFalse(inv["l5_agi_qualified"])

    def test_live_readonly_cern_boutique_parity_if_mounted(self) -> None:
        if not (DEFAULT_CERN_DATA_DIR / "stlog880.txt").is_file():
            self.skipTest("External read-only CERN Boutique mount unavailable")
        if not (DEFAULT_CERN_ANALYSIS_DIR / "alice-control" / "findings.json").is_file():
            self.skipTest("External read-only CERN 07-analysis mount unavailable")

        live = evaluate_multidetector_bundle(DEFAULT_CERN_DATA_DIR, DEFAULT_CERN_ANALYSIS_DIR)
        offline = evaluate_multidetector_bundle(Path("/nonexistent_a"), Path("/nonexistent_b"))

        p8_live = live["pillar_8_daq_logs"]
        p8_off = offline["pillar_8_daq_logs"]
        self.assertEqual(p8_live["source_mode"], "live_readonly_cern_boutique")
        self.assertEqual(p8_live["stlog880"], p8_off["stlog880"])
        self.assertEqual(p8_live["root_termhist"], p8_off["root_termhist"])
        self.assertEqual(p8_live["combined_summary_rows"], 1439)
        self.assertEqual(p8_live["combined_nonzero_counter_rows"], 0)
        self.assertEqual(p8_live["root_termhist"]["total_lines"], 776012)
        self.assertEqual(p8_live["root_termhist"]["pii_lines_redacted_never_emitted"], 29)

        p9_live = live["pillar_9_multidetector"]
        p9_off = offline["pillar_9_multidetector"]
        self.assertEqual(p9_live["source_mode"], "live_readonly_cern_boutique")
        self.assertEqual(p9_live["theorem_15_fleet_d_19"], p9_off["theorem_15_fleet_d_19"])
        self.assertEqual(p9_live["subsystems_count"], 19)

        raw = json.dumps(live, ensure_ascii=False)
        self.assertNotIn("/home/", raw)
        self.assertNotIn("/media/", raw)
        self.assertNotIn("\u2014", raw)


if __name__ == "__main__":
    unittest.main()
