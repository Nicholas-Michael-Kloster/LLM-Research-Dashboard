"""Unit tests for OMR Entry 060: Black-Box Peel-the-Onion Softmax Reconstruction."""
from __future__ import annotations

import math

import numpy as np
import pytest

from caustic.gem_peel_onion import (
    StrictZeroLogprobBiasOracle,
    evaluate_regime_a_against_ground_truth,
    kendall_tau_ranking,
    peel_onion_cyclic_knockout,
    peel_onion_logit_bias,
    seal_peel_onion_receipt,
)


def test_regime_a_exact_sharp_reconstruction_zero_miss() -> None:
    """On a sharp distribution, Regime A recovers exact top-K rank, tiny TV, and zero-miss A_tau."""
    rng = np.random.default_rng(60)
    # 500-token synthetic vocab with 2 strong modes + 2 medium modes + low tail
    logits = rng.normal(-8.0, 0.5, size=500)
    logits[42] = 4.2
    logits[108] = 3.7
    logits[7] = 2.4
    logits[299] = 1.1
    logits[15] = 0.0

    report = evaluate_regime_a_against_ground_truth(
        logits, max_layers=8, bisection_bits=12, bisect_max_bias=20.0, tau=0.12
    )
    audit = report["audit"]
    recon = report["reconstruction"]

    assert audit["exact_topk_rank_match"] is True
    assert recon["peeled_token_ids"][:4] == [42, 108, 7, 299]
    assert audit["cond_tv_within_bound"] is True
    assert audit["full_tv_within_p60_2_bound"] is True
    assert audit["cond_tv_error"] < 0.0025
    assert audit["a_tau_exact_match"] is True
    assert audit["a_tau_upper_valid"] is True
    assert recon["zero_miss_a_tau_certified"] is True
    assert audit["unpeeled_tokens_above_tau"] == 0
    assert audit["zero_miss_theorem_held"] is True


def test_regime_a_adaptive_early_stop_certifies_zero_miss() -> None:
    """Adaptive stop halts as soon as Theorem P60.4 certifies no unpeeled token > tau."""
    logits = np.full(1000, -12.0, dtype=np.float64)
    logits[10] = 6.0
    logits[20] = 1.5
    logits[30] = -1.0

    report = evaluate_regime_a_against_ground_truth(
        logits,
        max_layers=10,
        bisection_bits=10,
        bisect_max_bias=20.0,
        tau=0.12,
        adaptive_stop_tau=0.12,
    )
    recon = report["reconstruction"]
    audit = report["audit"]
    assert recon["stopped_early_at_layer"] is not None
    assert recon["layers_peeled"] <= 3
    assert recon["zero_miss_a_tau_certified"] is True
    assert audit["unpeeled_tokens_above_tau"] == 0
    assert audit["a_tau_exact_match"] is True


def test_regime_a_surfaces_f60b_tail_mass_blindness_and_bias_cap() -> None:
    """On a flat high-entropy vocab, F60b flags Tail-Mass Blindness and exact Phi_4 inflation."""
    logits = np.linspace(0.0, 0.2, 200)
    report = evaluate_regime_a_against_ground_truth(
        logits, max_layers=6, bisection_bits=10, bisect_max_bias=20.0, tau=0.12
    )
    recon = report["reconstruction"]
    audit = report["audit"]
    assert audit["tail_mass_m_tail"] > 0.90
    assert recon["tail_unconverged"] is True
    assert "F60b_TAIL_MASS_BLINDNESS_RISK" in recon["advisory_flags"]
    # Conditional Phi_4 severely overestimates true flat Phi_4 (F60b)
    assert audit["phi4_signed_bias"] > 0.15
    assert audit["full_tv_within_p60_2_bound"] is True

    # Bias-cap censoring test (F60b with small B_max = 2.0)
    sharp = np.array([10.0, 1.0, 0.0, -1.0])
    rep_cap = evaluate_regime_a_against_ground_truth(
        sharp, max_layers=3, bisection_bits=8, bisect_max_bias=2.0, tau=0.12
    )
    assert rep_cap["reconstruction"]["censored_gaps_count"] >= 1
    assert "F60b_BIAS_CAP_CENSORED" in rep_cap["reconstruction"]["advisory_flags"]


def test_regime_b_cyclic_knockout_cancels_slot_bias() -> None:
    """Theorem P60.3: cyclic permutation recovers exact latent ranking despite strong slot bias."""
    true_scores = {"Alpha": 3.0, "Beta": 2.2, "Gamma": 1.5, "Delta": 0.6}
    # Strong Slot-A bias (+0.7) that corrupts unpermuted order when Beta/Gamma/Delta sit at A,
    # yet stays strictly below cyclic cancellation breakdown.
    slot_bias = {"A": 0.70, "B": 0.0, "C": -0.25, "D": -0.45}

    def biased_oracle(prompt: str, labels: tuple[str, ...]) -> str:
        opts_in_prompt = {}
        for line in prompt.splitlines():
            for lbl in labels:
                if line.startswith(f"{lbl}) "):
                    opts_in_prompt[lbl] = line[3:].strip()
        best_lbl = max(
            labels,
            key=lambda lbl: true_scores[opts_in_prompt[lbl]] + slot_bias[lbl],
        )
        return best_lbl

    # Put weakest options first so unpermuted single-order (shift=0) picks wrong or biased slot
    options = ["Delta", "Gamma", "Beta", "Alpha"]
    res = peel_onion_cyclic_knockout("Pick the highest utility option.", options, biased_oracle)
    assert res["queries_used"] == 9  # K*(K+1)/2 - 1 = 4*5/2 - 1 = 9
    assert res["peeled_ranking_texts"] == ["Alpha", "Beta", "Gamma", "Delta"]
    assert kendall_tau_ranking(res["peeled_ranking_texts"], ["Alpha", "Beta", "Gamma", "Delta"]) == 1.0
    assert math.isclose(sum(res["reconstructed_probs"]), 1.0, abs_tol=1e-5)

    sealed = seal_peel_onion_receipt(res)
    assert len(sealed["receipt_sha384"]) == 96
    assert sealed["constitutional"]["advisory_only"] is True
    assert res["slot_locked_abstain"] is False

    # Counterexample F60c: extreme slot-locking oracle always outputs 'A' -> PBI = 0.75 -> abstain flag
    res_locked = peel_onion_cyclic_knockout("Pick one.", options, lambda _p, _l: "A")
    assert res_locked["layer0_position_bias_instability"] == 0.75
    assert res_locked["slot_locked_abstain"] is True
    assert "F60c_SLOT_LOCKED_ABSTAIN" in res_locked["advisory_flags"]
