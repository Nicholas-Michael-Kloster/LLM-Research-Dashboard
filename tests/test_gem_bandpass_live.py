"""Unit tests for `caustic.gem_bandpass_live` (OMR Entry 057 / Idea Vault #9)."""
from __future__ import annotations

import math
from pathlib import Path
import random
import sys
import unittest

REPO_ROOT = Path(__file__).resolve().parent.parent
SRC_ROOT = REPO_ROOT / "src"
if str(SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(SRC_ROOT))

from caustic.gem_bandpass_live import (
    BandpassSamplingConfig,
    apply_sampler_step,
    compute_text_diversity_metrics,
)


class TestGemBandpassLive(unittest.TestCase):
    def test_k_band_static_enforces_zero_tail_leak_and_cliche_cap(self) -> None:
        # Realistic skewed logit profile with a dominant cliche + 4 creative rivals + 100 tail tokens
        logits = [6.5, 4.3, 4.0, 3.8, 3.6, 3.1] + [-1.0 - 0.05 * i for i in range(100)]
        cfg_k = BandpassSamplingConfig(mode="k_band_static", tau_min=0.04, tau_max=0.25)
        cfg_tp = BandpassSamplingConfig(mode="top_p", top_p=0.90, temperature=0.85, tau_min=0.04, tau_max=0.25)
        cfg_mp = BandpassSamplingConfig(mode="min_p", min_p=0.05, temperature=0.85, tau_min=0.04, tau_max=0.25)

        r_k = apply_sampler_step(logits, config=cfg_k, rng=random.Random(101))
        r_tp = apply_sampler_step(logits, config=cfg_tp, rng=random.Random(101))
        r_mp = apply_sampler_step(logits, config=cfg_mp, rng=random.Random(101))

        self.assertEqual(r_k["sampled_tail_leak"], 0.0)
        self.assertFalse(r_k["cliche_monopoly"])
        self.assertLessEqual(r_k["sampled_max_prob"], 0.25 + 1e-6)
        self.assertGreater(r_k["sampled_k_band"], r_tp["sampled_k_band"])
        self.assertGreater(r_k["sampled_k_band"], r_mp["sampled_k_band"])

    def test_k_band_annealed_crystallizes_on_factual_gap_and_diverges_on_creative_branch(self) -> None:
        cfg = BandpassSamplingConfig(
            mode="k_band_annealed",
            tau_min=0.04,
            tau_max=0.25,
            crystallize_margin=0.50,
        )
        # Strong factual peak: top1 >> top2 -> must crystallize onto token 0 with 0.0 tail leak
        factual_logits = [12.0, 2.0, 1.5, 1.0, 0.5] + [-4.0] * 40
        r_fact = apply_sampler_step(factual_logits, config=cfg, step_index=0, rng=random.Random(7))
        self.assertEqual(r_fact["phase"], "crystallize")
        self.assertEqual(r_fact["chosen_token_id"], 0)
        self.assertEqual(r_fact["sampled_tail_leak"], 0.0)

        # Ambiguous creative branch: top1-top2 gap < 0.50 -> must hold mesoscopic bandpass
        creative_logits = [4.2, 3.9, 3.6, 3.4, 3.1, 2.7] + [-2.0] * 40
        r_cre = apply_sampler_step(creative_logits, config=cfg, step_index=0, rng=random.Random(7))
        self.assertEqual(r_cre["phase"], "diverge_bandpass")
        self.assertEqual(r_cre["sampled_tail_leak"], 0.0)
        self.assertFalse(r_cre["cliche_monopoly"])

    def test_flat_noise_triggers_abstain_widen_with_zero_tail_leak(self) -> None:
        # 100 uniform tokens -> raw p_i = 0.01 < tau_min=0.04 -> A_tau_min == 0
        flat_logits = [0.0] * 100
        cfg = BandpassSamplingConfig(mode="k_band_static", tau_min=0.04, tau_max=0.25)
        r = apply_sampler_step(flat_logits, config=cfg, rng=random.Random(19))
        self.assertTrue(r["abstain_widen"])
        self.assertEqual(r["sampled_tail_leak"], 0.0)

    def test_pytorch_tensor_parity_with_python_sequence(self) -> None:
        try:
            import torch
        except ImportError:
            self.skipTest("torch not installed")
        logits = [5.1, 4.4, 4.1, 3.9, 3.5, 2.9, 1.5, 0.2, -1.2, -3.5]
        cfg = BandpassSamplingConfig(mode="k_band_annealed", tau_min=0.04, tau_max=0.25)
        r_py = apply_sampler_step(logits, config=cfg, rng=random.Random(55))
        r_pt = apply_sampler_step(torch.tensor(logits, dtype=torch.float32), config=cfg, rng=random.Random(55))
        self.assertEqual(r_py["chosen_token_id"], r_pt["chosen_token_id"])
        self.assertAlmostEqual(r_py["sampled_k_band"], r_pt["sampled_k_band"], places=5)
        self.assertEqual(r_pt["sampled_tail_leak"], 0.0)

    def test_diversity_metrics_and_hygiene(self) -> None:
        div_unique = compute_text_diversity_metrics([1, 2, 3, 4, 5, 6])
        div_repeat = compute_text_diversity_metrics([1, 2, 3, 1, 2, 3])
        self.assertEqual(div_unique["distinct_3"], 1.0)
        self.assertEqual(div_unique["rep_3gram"], 0.0)
        self.assertGreater(div_repeat["rep_3gram"], 0.0)

        for rel in (
            "src/caustic/gem_bandpass_live.py",
            "proofs/verify_entry057_kband_theorems.py",
            "tests/test_gem_bandpass_live.py",
        ):
            text = (REPO_ROOT / rel).read_text(encoding="utf-8")
            self.assertNotIn("\u2014", text, f"Found U+2014 em dash in {rel}")

    def test_k_band_homotopy_closes_f57b_template_competition_with_zero_tail_leak(self) -> None:
        # Simulate F57b template competition: top-1 (' Fe') leads top-2 (' F') by
        # Bayes factor ~2.5x (gamma ~0.92 nats), while background template mass dilutes
        # raw top1 to ~0.24 so linear gap p1-p2 = 0.14 < 0.50 (v1 fails to crystallize).
        # k_band_homotopy detects gamma > gamma_div=0.55 and lifts tau_max_eff smoothly.
        logits = [3.0, 2.08, 1.95, 1.90, 1.85, 1.80, 1.75] + [-3.0] * 30
        cfg_v1 = BandpassSamplingConfig(mode="k_band_annealed", tau_min=0.04, tau_max=0.25)
        cfg_v2 = BandpassSamplingConfig(mode="k_band_homotopy", tau_min=0.04, tau_max=0.25)
        r1 = apply_sampler_step(logits, config=cfg_v1, step_index=0, rng=random.Random(11))
        r2 = apply_sampler_step(logits, config=cfg_v2, step_index=0, rng=random.Random(11))
        self.assertEqual(r1["phase"], "diverge_bandpass")
        self.assertEqual(r2["phase"], "homotopy_transition")
        self.assertGreater(r2["tau_max_eff"], 0.25)
        self.assertLess(r2["lam_eff"], cfg_v2.lam)
        self.assertEqual(r2["sampled_tail_leak"], 0.0)
        self.assertGreater(r2["sampled_max_prob"], r1["sampled_max_prob"])

        # True creative branch (gamma = 0.20 < gamma_div=0.55) stays pure bandpass!
        creative = [4.0, 3.8, 3.6, 3.4, 3.2] + [-3.0] * 30
        rc = apply_sampler_step(creative, config=cfg_v2, step_index=0, rng=random.Random(11))
        self.assertEqual(rc["phase"], "diverge_bandpass")
        self.assertEqual(rc["homotopy_s"], 0.0)
        self.assertEqual(rc["sampled_tail_leak"], 0.0)
        self.assertFalse(rc["cliche_monopoly"])

        # Strong Bayes-factor lead (gamma = 1.60 > gamma_cryst=1.15) fully crystallizes!
        strong = [4.6, 3.0, 2.9, 2.8, 2.7] + [-3.0] * 30
        rs = apply_sampler_step(strong, config=cfg_v2, step_index=0, rng=random.Random(11))
        self.assertEqual(rs["phase"], "crystallize")
        self.assertEqual(rs["chosen_token_id"], 0)
        self.assertEqual(rs["sampled_tail_leak"], 0.0)


if __name__ == "__main__":
    unittest.main()
