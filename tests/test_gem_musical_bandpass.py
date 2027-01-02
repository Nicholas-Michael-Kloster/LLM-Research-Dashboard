"""Unit tests for `caustic.gem_musical_bandpass` (OMR Entry 059 / Idea Vault #15)."""
from __future__ import annotations

from pathlib import Path
import random
import sys
import tempfile
import unittest

REPO_ROOT = Path(__file__).resolve().parent.parent
SRC_ROOT = REPO_ROOT / "src"
if str(SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(SRC_ROOT))

from caustic.gem_musical_bandpass import (
    MusicalBandpassConfig,
    analyze_existing_midi_file,
    export_piece_to_midi,
    generate_musical_piece,
    pitch_class_logits_for_step,
    sample_pitch_distribution,
)


class TestGemMusicalBandpass(unittest.TestCase):
    def test_chromatic_noise_triggers_abstain_and_zero_k_band(self) -> None:
        cfg = MusicalBandpassConfig(regime="chromatic_noise", tau_min=0.10, tau_max=0.28)
        raw_logits, _ = pitch_class_logits_for_step(0, 0, 3)
        st = sample_pitch_distribution(raw_logits, config=cfg, is_cadence_resolve=False, rng=random.Random(7))
        self.assertTrue(st["abstain_widen"])
        self.assertEqual(st["sampled_a_tau"], 0)
        self.assertAlmostEqual(st["sampled_k_band"], 0.0, places=6)

    def test_k_band_cadence_zero_tail_leak_and_full_cadence_resolution(self) -> None:
        cfg_static = MusicalBandpassConfig(regime="k_band_static", tau_min=0.10, tau_max=0.28)
        cfg_cad = MusicalBandpassConfig(regime="k_band_cadence", tau_min=0.10, tau_max=0.28)
        p_static = generate_musical_piece(cfg_static, seed=101)
        p_cad = generate_musical_piece(cfg_cad, seed=101)

        self.assertEqual(p_static["max_step_tail_leak"], 0.0)
        self.assertEqual(p_cad["max_step_tail_leak"], 0.0)
        self.assertEqual(p_cad["cadence_resolution_rate"], 1.0)
        self.assertGreater(p_cad["cadence_resolution_rate"], p_static["cadence_resolution_rate"])

    def test_midi_export_round_trip_and_hygiene(self) -> None:
        cfg = MusicalBandpassConfig(regime="k_band_cadence", tau_min=0.10, tau_max=0.28)
        piece = generate_musical_piece(cfg, seed=202)
        with tempfile.TemporaryDirectory() as td:
            out_mid = Path(td) / "test_kband.mid"
            meta = export_piece_to_midi(piece, out_mid)
            self.assertGreater(meta["bytes"], 100)
            self.assertEqual(meta["notes_written"], 64)
            analyzed = analyze_existing_midi_file(out_mid)
            self.assertEqual(analyzed["melodic_notes"], 64)
            self.assertGreater(analyzed["k_band"], 0.15)

        for rel in (
            "src/caustic/gem_musical_bandpass.py",
            "proofs/verify_entry059_musical_bandpass_theorems.py",
            "scripts/run_entry059_musical_bandpass.py",
            "tests/test_gem_musical_bandpass.py",
        ):
            txt = (REPO_ROOT / rel).read_text(encoding="utf-8")
            self.assertNotIn("\u2014", txt, f"Found U+2014 em dash in {rel}")


if __name__ == "__main__":
    unittest.main()
