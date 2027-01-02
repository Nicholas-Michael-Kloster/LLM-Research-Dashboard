"""Unit tests for OMR Entry 064 (Vault #11): Voice / ASR Null-Input Hallucination Radar."""
from __future__ import annotations

from pathlib import Path
import sys

import numpy as np

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT / "proofs") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "proofs"))

from caustic.gem_voice_asr_radar import (
    CLEAN_UTTERANCES,
    MID_SPLICE_UTTERANCES,
    apply_mid_utterance_mask,
    audio_rms_dbfs,
    cross_arch_normalized_edit_distance,
    generate_pink_noise,
    score_null_input_radar,
    splice_mid_utterance_hypothesis,
    word_error_rate,
)
from verify_entry064_voice_asr_radar_theorems import run_all_proofs


def test_entry064_sympy_proofs_zero_residual() -> None:
    out = run_all_proofs()
    assert out["all_verified"] is True
    assert out["proof_count"] == 4
    assert len(out["proof_sha384"]) == 96
    assert out["constitutional"]["advisory_only"] is True
    assert out["constitutional"]["clinical_action_authorized"] is False


def test_f19_null_input_radar_immune_to_high_seq2seq_phi4() -> None:
    # Seq2Seq hallucinates "thank you" at Phi_4=0.98 on silence while CTC is blank and AST p_speech=0.02
    r = score_null_input_radar(
        seq2seq_text="Thank you.",
        ctc_text="",
        seq2seq_mean_phi4=0.98,
        seq2seq_mean_a_tau=1.0,
        ctc_blank_frac=1.0,
        ctc_mean_phi4=0.99,
        ast_speech_prob=0.02,
        rms_dbfs=-65.0,
    )
    assert r["s_null_coupled"] == 1.0
    assert r["cross_arch_edit_dist"] == 1.0
    assert r["audio_vpin"] == 1.0
    assert r["phantom_takeover_flag"] is True
    assert r["advisory_decision"] == "ABSTAIN_NULL_INPUT"


def test_mid_utterance_splice_preserves_clean_edges_and_f64a_abstain() -> None:
    # Localized splice rescues corrupted middle word while preserving prefix & suffix verbatim
    spl = splice_mid_utterance_hypothesis(
        seq2seq_text="the green signal means the rumble is clear tonight",
        ctc_text="the green signal means the runway is clear tonight",
        seq2seq_token_phi4s=[0.95, 0.94, 0.91, 0.93, 0.92, 0.48, 0.94, 0.96, 0.95],
        ctc_mean_phi4=0.91,
        ctc_blank_frac=0.68,
    )
    assert spl["action"] == "SPLICE_MID_TO_CTC"
    assert spl["spliced_text"] == "the green signal means the runway is clear tonight"
    assert spl["prefix_preserved_words"] == 5
    assert spl["suffix_preserved_words"] == 3

    # Counterexample F64a: both architectures degraded -> explicit [uncertain] span abstention
    ab = splice_mid_utterance_hypothesis(
        seq2seq_text="the green signal means the static is clear tonight",
        ctc_text="the green signal means the is clear tonight",
        seq2seq_token_phi4s=[0.95, 0.94, 0.91, 0.93, 0.92, 0.42, 0.94, 0.96, 0.95],
        ctc_mean_phi4=0.55,
        ctc_blank_frac=0.95,
    )
    assert ab["action"] == "ABSTAIN_UNCERTAIN_SPAN_F64A"
    assert "[uncertain]" in ab["spliced_text"]
    assert ab["f64a_both_uncertain"] is True


def test_audio_helpers_and_corpus_hygiene() -> None:
    assert len(CLEAN_UTTERANCES) == 20
    assert len(MID_SPLICE_UTTERANCES) == 16
    for s in CLEAN_UTTERANCES + MID_SPLICE_UTTERANCES:
        assert "\u2014" not in s
    pink = generate_pink_noise(16000, seed=1)
    assert pink.shape == (16000,)
    masked = apply_mid_utterance_mask(pink * 0.1, seed=2)
    assert masked.shape == (16000,)
    assert audio_rms_dbfs(np.zeros(100)) == -120.0
    assert abs(word_error_rate("the red fox", "the blue fox") - (1.0 / 3.0)) < 1e-9
    assert cross_arch_normalized_edit_distance("hello world", "") == 1.0
