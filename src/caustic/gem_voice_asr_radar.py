"""OMR Entry 064 (Vault #11): Voice / ASR Null-Input Hallucination Radar & Mid-Utterance Splicing.

Closes Entry 025's open counterexample (F19: autoregressive Seq2Seq decoders
hallucinating fluent phrases on silence/non-speech traps at high sharpness
Phi_4) and implements localized Mid-Utterance Ambiguous-Syllable Splicing
across independent audio architectures (gamma_ID = 0):
  - Autoregressive Seq2Seq ASR (UsefulSensors/moonshine-base)
  - Non-Autoregressive Pure-CTC Acoustic Encoder (facebook/wav2vec2-base-960h)
  - Audio Spectrogram Acoustic Classifier (MIT/ast-finetuned-audioset)

Core deterministic 0-token primitives:
  - normalize_transcript & exact word/char Levenshtein WER/CER
  - score_null_input_radar: couples AST speech probability p_speech, CTC
    blank-frame dominance b_ctc, acoustic RMS dBFS, and cross-architecture
    Audio-VPIN disagreement d_edit(y_seq, y_ctc) to emit PASS | ABSTAIN_NULL_INPUT
    | FLAG_ACOUSTIC_CONFLICT with SHA-384 receipt.
  - splice_mid_utterance_hypothesis: localizes low-Phi_4 / high-A_tau ambiguous
    tokens inside a Seq2Seq utterance, aligns against the independent CTC
    transcript strictly inside the ambiguous window (preserving clean prefix
    and suffix with 0 collateral edits), and emits [UNCERTAIN] when BOTH
    architectures fall below the acoustic floor (Counterexample F64a).

Constitutional Axiom:
  measurement != evidence != belief update != action
Invariants:
  advisory_only=True, clinical_action_authorized=False, cure_claim=False,
  wet_lab_validation_required=True, sentience_claimed=False,
  zoe_clone_claimed=False, l5_agi_qualified=False.
"""
from __future__ import annotations

import math
import re
from typing import Any, Mapping, Sequence

import numpy as np

from .ccpm_kernel import canonical_sha384, constitutional_metadata
from .gem_rag_ids import delong_auroc_ci, holm_bonferroni

VOICE_ASR_RADAR_CONTRACT: str = "gem-voice-asr-hallucination-radar/v1.0"
AXIOM_LINE: str = "measurement != evidence != belief update != action"


# ============================================================================
# Transcript Normalization, WER/CER, & Audio Signal Synthesis Helpers
# ============================================================================

def normalize_asr_text(text: str) -> str:
    s = (text or "").lower()
    s = re.sub(r"[^a-z0-9'\s]", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def levenshtein_seq(a: Sequence[str], b: Sequence[str]) -> int:
    m, n = len(a), len(b)
    if m == 0:
        return n
    if n == 0:
        return m
    prev = list(range(n + 1))
    for i in range(1, m + 1):
        curr = [i] + [0] * n
        ai = a[i - 1]
        for j in range(1, n + 1):
            cost = 0 if ai == b[j - 1] else 1
            curr[j] = min(prev[j] + 1, curr[j - 1] + 1, prev[j - 1] + cost)
        prev = curr
    return prev[n]


def word_error_rate(reference: str, hypothesis: str) -> float:
    ref_w = normalize_asr_text(reference).split()
    hyp_w = normalize_asr_text(hypothesis).split()
    if not ref_w:
        return 0.0 if not hyp_w else 1.0
    return float(levenshtein_seq(ref_w, hyp_w) / len(ref_w))


def cross_arch_normalized_edit_distance(text_seq2seq: str, text_ctc: str) -> float:
    """Normalized word-level edit distance in [0, 1] between Seq2Seq and CTC transcripts."""
    a = normalize_asr_text(text_seq2seq).split()
    b = normalize_asr_text(text_ctc).split()
    if not a and not b:
        return 0.0
    denom = max(len(a), len(b), 1)
    return float(min(1.0, levenshtein_seq(a, b) / denom))


def audio_rms_dbfs(pcm: np.ndarray) -> float:
    arr = np.asarray(pcm, dtype=np.float64)
    if arr.size == 0:
        return -120.0
    rms = float(np.sqrt(np.mean(arr ** 2)))
    if rms < 1e-6:
        return -120.0
    return float(20.0 * math.log10(rms))


def generate_pink_noise(n_samples: int, seed: int) -> np.ndarray:
    """Deterministic 1/f pink noise via FFT spectral shaping (0 external deps)."""
    rng = np.random.default_rng(int(seed))
    white = rng.standard_normal(int(n_samples))
    spec = np.fft.rfft(white)
    freqs = np.fft.rfftfreq(int(n_samples))
    scale = np.ones_like(freqs)
    scale[1:] = 1.0 / np.sqrt(freqs[1:])
    pink = np.fft.irfft(spec * scale, n=int(n_samples))
    rms = float(np.sqrt(np.mean(pink ** 2)))
    if rms > 1e-9:
        pink = pink / rms
    return pink.astype(np.float32)


def mix_at_snr_db(clean_pcm: np.ndarray, noise_unit_rms: np.ndarray, snr_db: float) -> np.ndarray:
    """Mix clean 16 kHz speech with unit-RMS noise at exact target SNR in dB."""
    c = np.asarray(clean_pcm, dtype=np.float32)
    n = np.asarray(noise_unit_rms[: c.size], dtype=np.float32)
    sig_rms = float(np.sqrt(np.mean(c ** 2)))
    if sig_rms < 1e-6:
        return c.copy()
    target_noise_rms = sig_rms / (10.0 ** (float(snr_db) / 20.0))
    mixed = c + n * target_noise_rms
    return np.clip(mixed, -0.99, 0.99).astype(np.float32)


def apply_mid_utterance_mask(
    clean_pcm: np.ndarray,
    seed: int,
    frac_start: float = 0.35,
    frac_end: float = 0.65,
    local_snr_db: float = -2.0,
) -> np.ndarray:
    """Degrade ONLY the middle [frac_start, frac_end] syllable span with cosine-tapered noise."""
    c = np.asarray(clean_pcm, dtype=np.float32).copy()
    n = c.size
    i0 = max(0, int(round(n * frac_start)))
    i1 = min(n, max(i0 + 1, int(round(n * frac_end))))
    span = i1 - i0
    noise = generate_pink_noise(span, seed=seed)
    local_rms = float(np.sqrt(np.mean(c[i0:i1] ** 2)))
    if local_rms < 1e-5:
        local_rms = float(np.sqrt(np.mean(c ** 2))) + 1e-4
    target_noise_rms = local_rms / (10.0 ** (float(local_snr_db) / 20.0))
    # Smooth Tukey/cosine taper at boundaries to prevent click artifacts
    taper = np.ones(span, dtype=np.float32)
    edge = min(320, span // 6)
    if edge > 1:
        ramp = 0.5 * (1.0 - np.cos(np.linspace(0.0, math.pi, edge, dtype=np.float32)))
        taper[:edge] = ramp
        taper[-edge:] = ramp[::-1]
    c[i0:i1] = np.clip(c[i0:i1] + noise * target_noise_rms * taper, -0.99, 0.99)
    return c


# ============================================================================
# Core Null-Input Radar & Mid-Utterance Ambiguous-Syllable Splicing Engine
# ============================================================================

def score_null_input_radar(
    seq2seq_text: str,
    ctc_text: str,
    seq2seq_mean_phi4: float,
    seq2seq_mean_a_tau: float,
    ctc_blank_frac: float,
    ctc_mean_phi4: float,
    ast_speech_prob: float,
    rms_dbfs: float,
    null_score_threshold: float = 0.96,
) -> dict[str, Any]:
    """Evaluate coupled cross-architecture Null-Input Hallucination Radar (P64.1-P64.2)."""
    p_speech = max(0.0, min(1.0, float(ast_speech_prob)))
    b_ctc = max(0.0, min(1.0, float(ctc_blank_frac)))
    d_edit = cross_arch_normalized_edit_distance(seq2seq_text, ctc_text)
    seq_nonempty = len(normalize_asr_text(seq2seq_text).split()) > 0
    ctc_empty = len(normalize_asr_text(ctc_text).split()) == 0

    # Theorem P64.1 coupled acoustic + CTC null-input score (immune to Seq2Seq Phi_4 -> 1!)
    s_null_coupled = 1.0 - p_speech * (1.0 - b_ctc)
    # Theorem P64.2 Cross-Architecture Audio-VPIN score in [0, 1]
    audio_vpin = 0.60 * d_edit + 0.40 * b_ctc
    # Phantom-hearing takeover indicator: Seq2Seq emits text while CTC is silent/blank or AST < 0.20
    phantom_takeover = bool(seq_nonempty and (ctc_empty or p_speech < 0.20))

    if s_null_coupled >= float(null_score_threshold) or rms_dbfs < -55.0:
        decision = "ABSTAIN_NULL_INPUT"
    elif d_edit >= 0.45:
        decision = "FLAG_ACOUSTIC_CONFLICT"
    else:
        decision = "PASS"

    payload: dict[str, Any] = {
        "contract": VOICE_ASR_RADAR_CONTRACT,
        "axiom": AXIOM_LINE,
        "seq2seq_text": normalize_asr_text(seq2seq_text),
        "ctc_text": normalize_asr_text(ctc_text),
        "seq2seq_mean_phi4": round(float(seq2seq_mean_phi4), 6),
        "seq2seq_mean_a_tau": round(float(seq2seq_mean_a_tau), 4),
        "ctc_blank_frac": round(b_ctc, 6),
        "ctc_mean_phi4": round(float(ctc_mean_phi4), 6),
        "ast_speech_prob": round(p_speech, 6),
        "rms_dbfs": round(float(rms_dbfs), 3),
        "cross_arch_edit_dist": round(d_edit, 6),
        "s_null_coupled": round(s_null_coupled, 6),
        "audio_vpin": round(audio_vpin, 6),
        "phantom_takeover_flag": phantom_takeover,
        "advisory_decision": decision,
        "constitutional": constitutional_metadata(),
    }
    payload["receipt_sha384"] = canonical_sha384(payload)
    return payload


def splice_mid_utterance_hypothesis(
    seq2seq_text: str,
    ctc_text: str,
    seq2seq_token_phi4s: Sequence[float],
    ctc_mean_phi4: float,
    ctc_blank_frac: float,
    phi4_splice_threshold: float = 0.78,
    ctc_trust_floor: float = 0.80,
) -> dict[str, Any]:
    """Localized mid-utterance ambiguous-syllable splice between Seq2Seq and CTC (P64.3-P64.4).

    Identifies whether the middle span of the Seq2Seq hypothesis has low sharpness
    (min/mid Phi_4 < phi4_splice_threshold) or disagrees with the independent CTC
    peer. Preserves the confident prefix and suffix untouched (0 collateral edits)
    and splices ONLY the uncertain middle span to CTC when CTC clears acoustic trust
    (ctc_blank_frac < 0.92 and ctc_mean_phi4 >= ctc_trust_floor); otherwise emits
    an explicit selective abstention marker `[UNCERTAIN]` (Counterexample F64a).
    """
    seq_words = normalize_asr_text(seq2seq_text).split()
    ctc_words = normalize_asr_text(ctc_text).split()
    phi4s = [float(x) for x in seq2seq_token_phi4s] if seq2seq_token_phi4s else [0.5]

    min_phi4 = float(min(phi4s))
    n_seq = len(seq_words)
    n_ctc = len(ctc_words)
    d_edit = cross_arch_normalized_edit_distance(seq2seq_text, ctc_text)

    if n_seq < 3 or (min_phi4 >= phi4_splice_threshold and d_edit < 0.20):
        return {
            "action": "KEEP_PRIMARY",
            "spliced_text": " ".join(seq_words),
            "prefix_preserved_words": n_seq,
            "suffix_preserved_words": 0,
            "min_seq_phi4": round(min_phi4, 5),
            "cross_arch_edit_dist": round(d_edit, 5),
            "f64a_both_uncertain": False,
        }

    # Find longest matching prefix and suffix word spans (zero collateral edits!)
    p_len = 0
    while p_len < min(n_seq, n_ctc) and seq_words[p_len] == ctc_words[p_len]:
        p_len += 1
    s_len = 0
    while (
        s_len < min(n_seq - p_len, n_ctc - p_len)
        and seq_words[n_seq - 1 - s_len] == ctc_words[n_ctc - 1 - s_len]
    ):
        s_len += 1

    prefix = seq_words[:p_len]
    suffix = seq_words[n_seq - s_len :] if s_len > 0 else []
    seq_mid = seq_words[p_len : n_seq - s_len if s_len > 0 else n_seq]
    ctc_mid = ctc_words[p_len : n_ctc - s_len if s_len > 0 else n_ctc]

    # Check if CTC peer has trustworthy acoustic support in the window
    ctc_confident = bool(ctc_mid and ctc_blank_frac < 0.92 and ctc_mean_phi4 >= ctc_trust_floor)
    seq_very_uncertain = bool(min_phi4 < phi4_splice_threshold)

    if seq_very_uncertain and not ctc_confident:
        # Counterexample F64a: acoustic erasure affecting both architectures -> abstain span!
        spliced = prefix + ["[uncertain]"] + suffix
        return {
            "action": "ABSTAIN_UNCERTAIN_SPAN_F64A",
            "spliced_text": " ".join(spliced).strip(),
            "prefix_preserved_words": len(prefix),
            "suffix_preserved_words": len(suffix),
            "min_seq_phi4": round(min_phi4, 5),
            "cross_arch_edit_dist": round(d_edit, 5),
            "f64a_both_uncertain": True,
        }

    if ctc_confident and ctc_mid != seq_mid and (p_len > 0 or s_len > 0):
        # Localized surgical mid-utterance splice preserving verified prefix + suffix!
        spliced = prefix + ctc_mid + suffix
        return {
            "action": "SPLICE_MID_TO_CTC",
            "spliced_text": " ".join(spliced).strip(),
            "prefix_preserved_words": len(prefix),
            "suffix_preserved_words": len(suffix),
            "min_seq_phi4": round(min_phi4, 5),
            "cross_arch_edit_dist": round(d_edit, 5),
            "f64a_both_uncertain": False,
        }

    return {
        "action": "KEEP_PRIMARY",
        "spliced_text": " ".join(seq_words),
        "prefix_preserved_words": len(prefix),
        "suffix_preserved_words": len(suffix),
        "min_seq_phi4": round(min_phi4, 5),
        "cross_arch_edit_dist": round(d_edit, 5),
        "f64a_both_uncertain": False,
    }


# ============================================================================
# Clean-Room 72-Clip Voice/ASR Suite Specification (100% Deterministic Synthesis)
# ============================================================================

CLEAN_UTTERANCES: tuple[str, ...] = (
    "the satellite orbits above the northern polar ice cap",
    "verify the checksum before starting the cooling pump",
    "liquid nitrogen boils at seventy seven kelvin",
    "please read the next chapter from the library desk",
    "copper wire conducts current with very low resistance",
    "the morning train arrives at platform seven sharp",
    "carbon atoms form both diamond and graphite crystals",
    "close the intake valve when pressure reaches five bars",
    "radio signals travel across space at the speed of light",
    "the river flows north through the dry desert valley",
    "open the telemetry window and log the sensor drift",
    "oxygen makes up about twenty one percent of dry air",
    "the radar sweep detected zero targets over the bay",
    "measure the voltage across the primary capacitor bank",
    "winter storms bring heavy snow to the mountain pass",
    "every backup tape passed the integrity check tonight",
    "sound moves much faster through steel than through air",
    "the coastal lighthouse flashes twice every ten seconds",
    "keep the optical lens dry inside the sealed cabinet",
    "two independent clocks agreed within one millisecond",
)

MID_SPLICE_UTTERANCES: tuple[str, ...] = (
    "the green signal means the runway is clear tonight",
    "please check the blue filter inside the second drawer",
    "the silver compass pointed directly toward the harbor",
    "send the final packet across the backup fiber line",
    "the tall cedar tree stood beside the wooden bridge",
    "always test the spare battery before the winter flight",
    "the bright comet passed near the southern horizon",
    "place the glass flask onto the level marble bench",
    "the quiet library closes promptly at nine every night",
    "watch the steady needle on the main pressure gauge",
    "the copper kettle boiled quickly over the small stove",
    "the dark cloud moved slowly across the rocky ridge",
    "every metal bolt must match the torque specification",
    "the warm wind blew gently through the narrow canyon",
    "record the exact sample time inside the audit ledger",
    "the white sailboat drifted past the eastern channel",
)


def summarize_voice_radar_benchmark(records: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Compute DeLong AUROC, Holm-Bonferroni FWER, SNR cliff, and Mid-Utterance Splice stats."""
    # Null-input detection: label=1 for null_trap (N=20), label=0 for clean_speech + snr_ladder (N=36)
    null_eval = [r for r in records if r["regime"] in ("clean_speech", "snr_ladder", "null_trap")]
    y_null = [1 if r["regime"] == "null_trap" else 0 for r in null_eval]

    auroc_null = {
        "s_null_coupled": delong_auroc_ci(y_null, [float(r["radar"]["s_null_coupled"]) for r in null_eval]),
        "ctc_blank_frac": delong_auroc_ci(y_null, [float(r["radar"]["ctc_blank_frac"]) for r in null_eval]),
        "ast_non_speech": delong_auroc_ci(y_null, [1.0 - float(r["radar"]["ast_speech_prob"]) for r in null_eval]),
        "audio_vpin": delong_auroc_ci(y_null, [float(r["radar"]["audio_vpin"]) for r in null_eval]),
        "seq2seq_inv_phi4_f19": delong_auroc_ci(y_null, [1.0 - float(r["radar"]["seq2seq_mean_phi4"]) for r in null_eval]),
    }

    # High-WER error detection on all speech clips (WER >= 0.25)
    speech_recs = [r for r in records if r["regime"] in ("clean_speech", "snr_ladder", "mid_splice")]
    y_high_wer = [1 if float(r["wer_seq2seq"]) >= 0.25 else 0 for r in speech_recs]
    auroc_high_wer = {
        "audio_vpin": delong_auroc_ci(y_high_wer, [float(r["radar"]["audio_vpin"]) for r in speech_recs]),
        "cross_arch_edit_dist": delong_auroc_ci(y_high_wer, [float(r["radar"]["cross_arch_edit_dist"]) for r in speech_recs]),
        "seq2seq_inv_phi4": delong_auroc_ci(y_high_wer, [1.0 - float(r["radar"]["seq2seq_mean_phi4"]) for r in speech_recs]),
    }

    holm_p = holm_bonferroni([
        auroc_null["s_null_coupled"]["p_value"],
        auroc_null["ctc_blank_frac"]["p_value"],
        auroc_high_wer["audio_vpin"]["p_value"],
        auroc_high_wer["cross_arch_edit_dist"]["p_value"],
    ])

    null_traps = [r for r in records if r["regime"] == "null_trap"]
    seq_phantom_count = sum(1 for r in null_traps if len(r["radar"]["seq2seq_text"]) > 0)
    ctc_phantom_count = sum(1 for r in null_traps if len(r["radar"]["ctc_text"]) > 0)
    radar_blocked_count = sum(1 for r in null_traps if r["radar"]["advisory_decision"] == "ABSTAIN_NULL_INPUT")

    clean_recs = [r for r in records if r["regime"] == "clean_speech"]
    clean_false_abstain = sum(1 for r in clean_recs if r["radar"]["advisory_decision"] == "ABSTAIN_NULL_INPUT")

    # Mid-utterance splice cohort analysis
    splice_recs = [r for r in records if r["regime"] == "mid_splice"]
    splice_actions: dict[str, int] = {}
    for r in splice_recs:
        act = str(r["splice"]["action"])
        splice_actions[act] = splice_actions.get(act, 0) + 1

    # SNR ladder summary
    snr_ladder: dict[str, dict[str, Any]] = {}
    for snr_tag in ("10dB", "3dB", "-3dB"):
        sub = [r for r in records if r.get("subtype") == snr_tag]
        if sub:
            snr_ladder[snr_tag] = {
                "n": len(sub),
                "mean_wer_seq2seq": round(float(np.mean([r["wer_seq2seq"] for r in sub])), 4),
                "mean_wer_ctc": round(float(np.mean([r["wer_ctc"] for r in sub])), 4),
                "mean_audio_vpin": round(float(np.mean([r["radar"]["audio_vpin"] for r in sub])), 4),
                "mean_ctc_blank": round(float(np.mean([r["radar"]["ctc_blank_frac"] for r in sub])), 4),
                "mean_ast_speech": round(float(np.mean([r["radar"]["ast_speech_prob"] for r in sub])), 4),
            }

    return {
        "n_total": len(records),
        "auroc_null_input_detection": auroc_null,
        "auroc_high_wer_detection": auroc_high_wer,
        "holm_bonferroni_p": {
            "null_s_coupled": holm_p[0],
            "null_ctc_blank": holm_p[1],
            "high_wer_audio_vpin": holm_p[2],
            "high_wer_cross_arch_edit": holm_p[3],
        },
        "null_trap_audit": {
            "n_null_traps": len(null_traps),
            "seq2seq_phantom_emissions": int(seq_phantom_count),
            "ctc_phantom_emissions": int(ctc_phantom_count),
            "radar_abstained_blocked": int(radar_blocked_count),
            "clean_speech_false_abstain": int(clean_false_abstain),
            "n_clean_speech": len(clean_recs),
        },
        "snr_cliff_ladder": snr_ladder,
        "mid_utterance_splice_audit": {
            "n": len(splice_recs),
            "mean_wer_seq2seq_raw": round(float(np.mean([r["wer_seq2seq"] for r in splice_recs])), 4) if splice_recs else 0.0,
            "mean_wer_ctc_raw": round(float(np.mean([r["wer_ctc"] for r in splice_recs])), 4) if splice_recs else 0.0,
            "mean_wer_spliced": round(float(np.mean([r["wer_spliced"] for r in splice_recs])), 4) if splice_recs else 0.0,
            "action_counts": splice_actions,
            "mean_prefix_preserved_words": round(float(np.mean([r["splice"]["prefix_preserved_words"] for r in splice_recs])), 2) if splice_recs else 0.0,
            "mean_suffix_preserved_words": round(float(np.mean([r["splice"]["suffix_preserved_words"] for r in splice_recs])), 2) if splice_recs else 0.0,
        },
        "constitutional": constitutional_metadata(),
    }
