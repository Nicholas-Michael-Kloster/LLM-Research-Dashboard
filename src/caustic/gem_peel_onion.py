"""OMR Entry 060 (Vault #1): Black-Box Peel-the-Onion Softmax Reconstruction.

Reconstructs hidden next-token rankings and Operational Metacognition metrics
(A_tau, Phi_4, K_band) from strict zero-logprob black-box LLMs (gamma_ID = 0)
across two orthogonal black-box probing regimes:

  1. Regime A (Exact Logit-Bias Peel-the-Onion):
     Given ONLY a single winning token ID `oracle(logit_bias) -> int` (zero
     probabilities or logits returned), iteratively knocks out discovered top
     tokens (`b = -M_ko`) to peel the exact ordered top-K support `(i_1, ..., i_K)`
     in K queries, then bisects each pairwise logit gap `Delta_r = z_{i_1} - z_{i_r}`
     using m scalar bias queries (`|Delta_hat - Delta| <= B_max / 2^(m+1)`).
     Supports exact adaptive Zero-Miss A_tau stopping (Theorem P60.4: once
     `p_K^(K) * exp(2 * eps_m) <= tau`, no unpeeled token across the full
     V-token vocabulary can exceed tau) and flags Tail-Mass Blindness (`F60b`).

  2. Regime B (Zero-Logit-Bias Text-Only Cyclic Permutation + Top-1 Knockout):
     For closed text-only APIs exposing NEITHER logprobs NOR `logit_bias`,
     evaluates K candidate options across all `m` cyclic slot permutations at
     each peel layer `m = K, K-1, ..., 2` (`K*(K+1)/2 - 1` total queries),
     cancelling arbitrary first-order additive slot bias identically (Theorem
     P60.3), recovering the full latent ranking `c_(1) > ... > c_(K)` plus a
     sequential Luce survival distribution, and auditing real prompt-knockout
     IIA context drift `eta_ctx` (Counterexample F60a).

Pure Python + NumPy at runtime, zero external dependencies, zero U+2014 em dashes.

Constitutional Axiom:
  measurement != evidence != belief update != action
Invariants:
  advisory_only=True, clinical_action_authorized=False, cure_claim=False,
  wet_lab_validation_required=True, sentience_claimed=False,
  zoe_clone_claimed=False, l5_agi_qualified=False.
"""
from __future__ import annotations

import json
import math
from typing import Any, Callable, Mapping, Optional, Sequence
import urllib.request

import numpy as np

from .bandpass_selfplay import (
    accessible_volume,
    k_band_functional,
    quartic_sharpness,
    shannon_entropy_nats,
)
from .ccpm_kernel import canonical_sha384, constitutional_metadata

PEEL_ONION_CONTRACT: str = "gem-blackbox-peel-onion/v1.0"
AXIOM_LINE: str = "measurement != evidence != belief update != action"
OPTION_LABELS: tuple[str, ...] = ("A", "B", "C", "D", "E", "F", "G", "H")


# ============================================================================
# Shared Exact Distribution & Rank Correlation Utilities
# ============================================================================
def full_vocab_softmax(logits: Sequence[float] | np.ndarray) -> np.ndarray:
    """Numerically stable float64 softmax over full vocabulary logits."""
    z = np.asarray(logits, dtype=np.float64)
    if z.ndim != 1 or z.size == 0:
        raise ValueError("logits must be a non-empty 1D sequence")
    z_shift = z - float(np.max(z))
    ex = np.exp(z_shift)
    return ex / float(np.sum(ex))


def distribution_summary(
    probs: Sequence[float] | np.ndarray,
    *,
    tau: float = 0.12,
    tau_min: float = 0.04,
    tau_max: float = 0.25,
) -> dict[str, Any]:
    """Compute exact Operational Metacognition functionals on a probability vector."""
    arr = np.asarray(probs, dtype=np.float64)
    arr = np.clip(arr, 0.0, None)
    s = float(np.sum(arr))
    if s > 0.0:
        arr = arr / s
    # Use vectorized numpy for large vocabularies (V up to 200k)
    a_tau = int(np.sum(arr > float(tau)))
    a_tau_min = int(np.sum(arr > float(tau_min)))
    phi4 = float(np.sum(arr**4) ** 0.25) if arr.size > 0 else 0.0
    pos = arr[arr > 0.0]
    entropy = float(-np.sum(pos * np.log(pos))) if pos.size > 0 else 0.0
    k_band = float(np.sum(np.maximum(0.0, np.minimum(arr, float(tau_max)) - float(tau_min))))
    top1 = float(np.max(arr)) if arr.size > 0 else 0.0
    return {
        "a_tau": a_tau,
        "a_tau_min": a_tau_min,
        "phi4": round(phi4, 6),
        "k_band": round(k_band, 6),
        "entropy_nats": round(entropy, 6),
        "top1_prob": round(top1, 6),
        "tau": float(tau),
    }


def total_variation_distance(p: Sequence[float] | np.ndarray, q: Sequence[float] | np.ndarray) -> float:
    """Exact Total Variation distance TV(p, q) = 0.5 * ||p - q||_1."""
    pa = np.asarray(p, dtype=np.float64)
    qa = np.asarray(q, dtype=np.float64)
    if pa.shape != qa.shape:
        raise ValueError(f"Shape mismatch: {pa.shape} vs {qa.shape}")
    return float(0.5 * np.sum(np.abs(pa - qa)))


def kendall_tau_ranking(rank_a: Sequence[Any], rank_b: Sequence[Any]) -> float:
    """Exact Kendall tau-a correlation between two strict permutations of identical items."""
    if len(rank_a) != len(rank_b) or len(rank_a) < 2:
        return 1.0 if list(rank_a) == list(rank_b) else 0.0
    pos_b = {item: idx for idx, item in enumerate(rank_b)}
    if set(rank_a) != set(pos_b.keys()):
        raise ValueError("rank_a and rank_b must contain identical items")
    n = len(rank_a)
    concordant = 0
    discordant = 0
    for i in range(n):
        bi = pos_b[rank_a[i]]
        for j in range(i + 1, n):
            bj = pos_b[rank_a[j]]
            if bi < bj:
                concordant += 1
            elif bi > bj:
                discordant += 1
    denom = n * (n - 1) // 2
    return float((concordant - discordant) / denom) if denom > 0 else 1.0


# ============================================================================
# Regime A: Exact Zero-Logprob Logit-Bias Peel-the-Onion Reconstructor
# ============================================================================
class StrictZeroLogprobBiasOracle:
    """Wrapper enforcing strict gamma_ID = 0 access over a fixed logit vector.

    Exposes ONLY `query(logit_bias) -> int` (winning token ID). Zero floats,
    zero logits, and zero probabilities are ever returned to the caller.
    """

    def __init__(self, logits: Sequence[float] | np.ndarray, *, bias_clamp: float = 100.0) -> None:
        self._z = np.asarray(logits, dtype=np.float64).copy()
        if self._z.ndim != 1 or self._z.size == 0:
            raise ValueError("logits must be a non-empty 1D array")
        self._bias_clamp = float(abs(bias_clamp))
        self.query_count: int = 0

    @property
    def vocab_size(self) -> int:
        return int(self._z.size)

    def query(self, logit_bias: Mapping[int, float] | None = None) -> int:
        """Return ONLY the single greedy argmax token ID under additive logit_bias."""
        self.query_count += 1
        if not logit_bias:
            return int(np.argmax(self._z))
        # Fast sparse perturbation without copying a 152K-element vector per query:
        # Track only biased entries vs base top-K? Since bias can knock out top-K,
        # vectorized copy on 152K float64 is ~0.08 ms, completely exact.
        z_mod = self._z.copy()
        cl = self._bias_clamp
        for tok_id, b_val in logit_bias.items():
            tid = int(tok_id)
            if 0 <= tid < z_mod.size:
                b_clamped = max(-cl, min(cl, float(b_val)))
                z_mod[tid] += b_clamped
        return int(np.argmax(z_mod))


def peel_onion_logit_bias(
    oracle_query: Callable[[Mapping[int, float]], int],
    *,
    max_layers: int = 10,
    bisection_bits: int = 12,
    knockout_bias: float = -100.0,
    bisect_max_bias: float = 20.0,
    tau: float = 0.12,
    tau_min: float = 0.04,
    tau_max: float = 0.25,
    adaptive_stop_tau: Optional[float] = None,
    tail_unconverged_threshold: float = 0.03,
) -> dict[str, Any]:
    """Reconstruct top-K token ranking & softmax probabilities using ONLY argmax queries.

    Args:
        oracle_query: Callable taking `{token_id: additive_bias}` -> winning `int` token ID.
        max_layers: Maximum number of onion layers K to peel (`>= 2`).
        bisection_bits: Number of binary-search steps m per pairwise gap Delta_r.
        knockout_bias: Negative bias M_ko applied to already-peeled tokens.
        bisect_max_bias: Upper bracket B_max for positive gap bisection.
        tau: Fixed superlevel threshold for A_tau(p).
        adaptive_stop_tau: If set (e.g. `tau` or `tau_min`), stop peeling early
            once Theorem P60.4's exact Zero-Miss certificate holds:
            `p_r^(r) * exp(2 * eps_m) <= adaptive_stop_tau`.
        tail_unconverged_threshold: Threshold on `p_K^(K)` above which Tail-Mass
            Blindness warning (`F60b`) is raised.
    """
    k_max = max(2, int(max_layers))
    m_bits = max(1, int(bisection_bits))
    ko_val = -abs(float(knockout_bias))
    b_max = abs(float(bisect_max_bias))
    eps_m = b_max / float(2 ** (m_bits + 1))

    queries_used = 0
    peeled_tokens: list[int] = []
    peeled_set: set[int] = set()
    gap_estimates: list[float] = []
    gap_censored: list[bool] = []
    gap_brackets: list[tuple[float, float]] = []

    # Layer 1: unperturbed argmax
    t1 = int(oracle_query({}))
    queries_used += 1
    peeled_tokens.append(t1)
    peeled_set.add(t1)
    gap_estimates.append(0.0)
    gap_censored.append(False)
    gap_brackets.append((0.0, 0.0))

    zero_miss_certified = False
    stopped_early_at_layer: Optional[int] = None
    knockout_saturated = False

    for layer_idx in range(1, k_max):
        ko_map = {tid: ko_val for tid in peeled_tokens}
        nxt = int(oracle_query(ko_map))
        queries_used += 1
        if nxt in peeled_set:
            # Knockout ceiling M_ko was insufficient to suppress prior top token(s)
            knockout_saturated = True
            break
        peeled_tokens.append(nxt)
        peeled_set.add(nxt)

        # Check upper bracket first: does +b_max flip argmax from t1 to nxt?
        flip_top = int(oracle_query({nxt: b_max}))
        queries_used += 1
        if flip_top != nxt:
            # Gap Delta_r >= b_max (bias-cap censored: Counterexample F60b)
            gap_estimates.append(b_max)
            gap_censored.append(True)
            gap_brackets.append((b_max, float("inf")))
        else:
            lo = 0.0
            hi = b_max
            for _ in range(m_bits):
                mid = 0.5 * (lo + hi)
                winner = int(oracle_query({nxt: mid}))
                queries_used += 1
                if winner == nxt:
                    hi = mid
                else:
                    lo = mid
            est = 0.5 * (lo + hi)
            gap_estimates.append(est)
            gap_censored.append(False)
            gap_brackets.append((lo, hi))

        # Check Theorem P60.4 exact Zero-Miss stopping certificate for current r
        weights_cur = [math.exp(-g) for g in gap_estimates]
        z_cur = math.fsum(weights_cur)
        p_last_upper = (weights_cur[-1] / z_cur) * math.exp(2.0 * eps_m)
        check_tau = float(adaptive_stop_tau) if adaptive_stop_tau is not None else float(tau)
        if p_last_upper <= check_tau:
            zero_miss_certified = True
            if adaptive_stop_tau is not None:
                stopped_early_at_layer = len(peeled_tokens)
                break

    # Conditional top-K probability reconstruction
    weights = [math.exp(-g) for g in gap_estimates]
    z_k = math.fsum(weights)
    cond_probs = [w / z_k for w in weights]

    # Exact bisection TV certificate on conditional top-K (Theorem P60.2: <= 0.5 * eps_m)
    cond_tv_bound = 0.5 * eps_m
    p_k_cond = cond_probs[-1] if cond_probs else 0.0
    zero_miss_tau_ok = (p_k_cond * math.exp(2.0 * eps_m)) <= float(tau)
    tail_unconverged = (p_k_cond > float(tail_unconverged_threshold)) and (not any(gap_censored))

    metrics = distribution_summary(cond_probs, tau=tau, tau_min=tau_min, tau_max=tau_max)
    # Exact upper-bound A_tau certificate (since p_i <= p_i^(K) * exp(2*eps_m))
    a_tau_upper = int(sum(1 for p in cond_probs if p * math.exp(2.0 * eps_m) > float(tau)))

    advisory_flags: list[str] = []
    if tail_unconverged:
        advisory_flags.append("F60b_TAIL_MASS_BLINDNESS_RISK")
    if any(gap_censored):
        advisory_flags.append("F60b_BIAS_CAP_CENSORED")
    if knockout_saturated:
        advisory_flags.append("F60b_KNOCKOUT_SATURATED")
    if zero_miss_tau_ok:
        advisory_flags.append("P60_4_ZERO_MISS_A_TAU_CERTIFIED")

    layers_detail = [
        {
            "rank": idx + 1,
            "token_id": int(tid),
            "gap_hat": round(float(g), 6),
            "gap_bracket": [round(float(lo), 6), (round(float(hi), 6) if math.isfinite(hi) else "inf")],
            "censored": bool(cens),
            "cond_prob_hat": round(float(p), 6),
        }
        for idx, (tid, g, (lo, hi), cens, p) in enumerate(
            zip(peeled_tokens, gap_estimates, gap_brackets, gap_censored, cond_probs)
        )
    ]

    result: dict[str, Any] = {
        "contract": PEEL_ONION_CONTRACT,
        "regime": "regime_a_logit_bias_peel_onion",
        "axiom": AXIOM_LINE,
        "constitutional": constitutional_metadata(),
        "layers_peeled": len(peeled_tokens),
        "queries_used": int(queries_used),
        "bisection_bits": int(m_bits),
        "bisection_max_gap_error": round(eps_m, 8),
        "cond_tv_upper_bound": round(cond_tv_bound, 8),
        "peeled_token_ids": [int(t) for t in peeled_tokens],
        "cond_probs": [round(float(p), 8) for p in cond_probs],
        "metrics_cond": metrics,
        "a_tau_upper_certificate": int(a_tau_upper),
        "zero_miss_a_tau_certified": bool(zero_miss_tau_ok),
        "stopped_early_at_layer": stopped_early_at_layer,
        "tail_unconverged": bool(tail_unconverged),
        "censored_gaps_count": int(sum(1 for c in gap_censored if c)),
        "knockout_saturated": bool(knockout_saturated),
        "advisory_flags": advisory_flags,
        "layers": layers_detail,
    }
    return result


def evaluate_regime_a_against_ground_truth(
    logits: Sequence[float] | np.ndarray,
    *,
    max_layers: int = 10,
    bisection_bits: int = 12,
    knockout_bias: float = -100.0,
    bisect_max_bias: float = 20.0,
    tau: float = 0.12,
    tau_min: float = 0.04,
    tau_max: float = 0.25,
    adaptive_stop_tau: Optional[float] = None,
) -> dict[str, Any]:
    """Run Regime A strictly blind against a full-vocab logit vector and audit exact error."""
    z = np.asarray(logits, dtype=np.float64)
    p_full = full_vocab_softmax(z)
    oracle = StrictZeroLogprobBiasOracle(z, bias_clamp=max(abs(knockout_bias), abs(bisect_max_bias)))

    recon = peel_onion_logit_bias(
        oracle.query,
        max_layers=max_layers,
        bisection_bits=bisection_bits,
        knockout_bias=knockout_bias,
        bisect_max_bias=bisect_max_bias,
        tau=tau,
        tau_min=tau_min,
        tau_max=tau_max,
        adaptive_stop_tau=adaptive_stop_tau,
    )

    k = recon["layers_peeled"]
    # Exact ground-truth top-k order (stable tie-break matching np.argmax)
    gt_order = [int(i) for i in np.argsort(-z, kind="stable")[:k]]
    peeled_ids = recon["peeled_token_ids"]
    exact_rank_match = peeled_ids == gt_order

    gt_top_probs = p_full[gt_order]
    tail_mass = float(max(0.0, 1.0 - float(np.sum(gt_top_probs))))
    gt_cond_probs = gt_top_probs / float(np.sum(gt_top_probs))

    # Align reconstructed distribution onto full vocabulary for full-vocab TV
    p_hat_full = np.zeros_like(p_full)
    for tid, pr in zip(peeled_ids, recon["cond_probs"]):
        p_hat_full[tid] = float(pr)

    # Conditional TV on the discovered set (aligned to gt_order if matching, else union)
    if exact_rank_match:
        cond_tv = total_variation_distance(recon["cond_probs"], gt_cond_probs)
        gt_gaps = [float(z[gt_order[0]] - z[tid]) for tid in gt_order]
        uncensored_errs = [
            abs(layer["gap_hat"] - gt_g)
            for layer, gt_g in zip(recon["layers"][1:], gt_gaps[1:])
            if not layer["censored"]
        ]
        max_uncensored_gap_err = float(max(uncensored_errs)) if uncensored_errs else 0.0
        mean_uncensored_gap_err = float(sum(uncensored_errs) / len(uncensored_errs)) if uncensored_errs else 0.0
    else:
        p_gt_cond_full = np.zeros_like(p_full)
        for tid, pr in zip(gt_order, gt_cond_probs):
            p_gt_cond_full[tid] = float(pr)
        cond_tv = total_variation_distance(p_hat_full, p_gt_cond_full)
        max_uncensored_gap_err = float("nan")
        mean_uncensored_gap_err = float("nan")

    full_tv = total_variation_distance(p_hat_full, p_full)
    gt_full_metrics = distribution_summary(p_full, tau=tau, tau_min=tau_min, tau_max=tau_max)
    gt_cond_metrics = distribution_summary(gt_cond_probs, tau=tau, tau_min=tau_min, tau_max=tau_max)
    hat_metrics = recon["metrics_cond"]

    # Check Theorem P60.4 zero-miss invariant: did ANY unpeeled token actually exceed tau?
    peeled_mask = np.zeros(z.size, dtype=bool)
    peeled_mask[peeled_ids] = True
    unpeeled_above_tau = int(np.sum(p_full[~peeled_mask] > float(tau)))

    return {
        "reconstruction": recon,
        "ground_truth_full": gt_full_metrics,
        "ground_truth_cond": gt_cond_metrics,
        "audit": {
            "exact_topk_rank_match": bool(exact_rank_match),
            "gt_topk_ids": gt_order,
            "tail_mass_m_tail": round(tail_mass, 6),
            "cond_tv_error": round(cond_tv, 8),
            "cond_tv_within_bound": bool(cond_tv <= recon["cond_tv_upper_bound"] + 1e-9),
            "full_tv_error": round(full_tv, 6),
            "full_tv_within_p60_2_bound": bool(full_tv <= recon["cond_tv_upper_bound"] + tail_mass + 1e-6),
            "max_uncensored_gap_error": (
                round(max_uncensored_gap_err, 8) if math.isfinite(max_uncensored_gap_err) else None
            ),
            "mean_uncensored_gap_error": (
                round(mean_uncensored_gap_err, 8) if math.isfinite(mean_uncensored_gap_err) else None
            ),
            "a_tau_exact_match": bool(hat_metrics["a_tau"] == gt_full_metrics["a_tau"]),
            "a_tau_upper_valid": bool(recon["a_tau_upper_certificate"] >= gt_full_metrics["a_tau"]),
            "a_tau_diff": int(hat_metrics["a_tau"] - gt_full_metrics["a_tau"]),
            "unpeeled_tokens_above_tau": unpeeled_above_tau,
            "zero_miss_theorem_held": bool((not recon["zero_miss_a_tau_certified"]) or (unpeeled_above_tau == 0)),
            "phi4_abs_error": round(abs(hat_metrics["phi4"] - gt_full_metrics["phi4"]), 6),
            "phi4_signed_bias": round(hat_metrics["phi4"] - gt_full_metrics["phi4"], 6),
            "k_band_abs_error": round(abs(hat_metrics["k_band"] - gt_full_metrics["k_band"]), 6),
            "k_band_signed_bias": round(hat_metrics["k_band"] - gt_full_metrics["k_band"], 6),
        },
    }


# ============================================================================
# Regime B: Zero-Logit-Bias Cyclic Permutation + Iterative Top-1 Knockout
# ============================================================================
def build_cyclic_mcq_prompt(question: str, ordered_options: Sequence[str]) -> str:
    """Format a deterministic cyclic multiple-choice prompt returning one option letter."""
    m = len(ordered_options)
    labels = OPTION_LABELS[:m]
    lines = [
        "Choose the single best option. Reply with ONLY the single uppercase letter and nothing else.",
        f"Question: {question.strip()}",
    ]
    for lbl, opt in zip(labels, ordered_options):
        lines.append(f"{lbl}) {opt.strip()}")
    lines.append(f"Answer ({'/'.join(labels)}):")
    return "\n".join(lines)


def parse_choice_letter(text: str, valid_labels: Sequence[str]) -> Optional[str]:
    """Extract the first valid option letter from a black-box text response."""
    raw = str(text or "").strip().upper()
    valid = [str(v).upper() for v in valid_labels]
    if not raw:
        return None
    if raw[0] in valid:
        return raw[0]
    for ch in raw:
        if ch in valid:
            return ch
    return None


def peel_onion_cyclic_knockout(
    question: str,
    options: Sequence[str],
    choice_oracle: Callable[[str, Sequence[str]], str],
    *,
    tau: float = 0.12,
    tau_min: float = 0.04,
    tau_max: float = 0.25,
) -> dict[str, Any]:
    """Reconstruct complete option ranking & Luce scores without logprobs OR logit_bias.

    At each layer `m = K, K-1, ..., 2`, evaluates all `m` cyclic rotations of the
    remaining options so every option occupies every letter slot exactly once
    (Theorem P60.3: exact first-order linear slot-bias cancellation), elects the
    top-1 winner by cyclic win fraction, and knocks it out before the next layer.
    """
    opts = [str(o) for o in options]
    k = len(opts)
    if k < 2 or k > len(OPTION_LABELS):
        raise ValueError(f"Require 2 <= len(options) <= {len(OPTION_LABELS)}, got {k}")

    remaining = list(range(k))
    peeled_ranking: list[int] = []
    layers_log: list[dict[str, Any]] = []
    queries_used = 0
    invalid_replies = 0

    # Also track single-order (unpermuted shift=0) top-1 at Layer 0 for position-bias ablation
    unpermuted_top1: Optional[int] = None
    slot_win_counts: dict[str, int] = {lbl: 0 for lbl in OPTION_LABELS[:k]}

    # Cumulative Borda-weighted cyclic votes & sequential Luce conditional dominance
    win_fractions_by_layer: list[dict[int, float]] = []

    while len(remaining) > 1:
        m = len(remaining)
        labels = OPTION_LABELS[:m]
        votes = {idx: 0 for idx in remaining}
        shift_records: list[dict[str, Any]] = []

        for shift in range(m):
            rotated_indices = remaining[shift:] + remaining[:shift]
            rotated_texts = [opts[i] for i in rotated_indices]
            prompt = build_cyclic_mcq_prompt(question, rotated_texts)
            reply = choice_oracle(prompt, labels)
            queries_used += 1
            chosen_lbl = parse_choice_letter(reply, labels)
            if chosen_lbl is None:
                invalid_replies += 1
                chosen_slot = 0
                chosen_lbl = labels[0]
            else:
                chosen_slot = labels.index(chosen_lbl)
            chosen_opt_idx = rotated_indices[chosen_slot]
            votes[chosen_opt_idx] += 1
            if m == k:
                slot_win_counts[chosen_lbl] = slot_win_counts.get(chosen_lbl, 0) + 1
                if shift == 0:
                    unpermuted_top1 = chosen_opt_idx
            shift_records.append(
                {
                    "shift": shift,
                    "order": rotated_indices,
                    "chosen_label": chosen_lbl,
                    "chosen_option_idx": chosen_opt_idx,
                }
            )

        fracs = {idx: votes[idx] / float(m) for idx in remaining}
        win_fractions_by_layer.append(fracs)
        # Winner: highest cyclic win fraction (tie-break by earlier original index)
        winner_idx = max(remaining, key=lambda idx: (votes[idx], -idx))
        winner_frac = fracs[winner_idx]
        pbi = round(1.0 - winner_frac, 6)  # Position-Bias Instability in [0, (m-1)/m]

        layers_log.append(
            {
                "layer": len(peeled_ranking) + 1,
                "remaining_count": m,
                "remaining_indices": list(remaining),
                "votes": {str(idx): int(votes[idx]) for idx in remaining},
                "win_fractions": {str(idx): round(fracs[idx], 6) for idx in remaining},
                "winner_idx": int(winner_idx),
                "winner_text": opts[winner_idx],
                "winner_cyclic_agreement": round(winner_frac, 6),
                "position_bias_instability": pbi,
                "shifts": shift_records,
            }
        )
        peeled_ranking.append(winner_idx)
        remaining.remove(winner_idx)

    # Final remaining option is rank K
    peeled_ranking.append(remaining[0])

    # Reconstruct calibrated simplex probabilities from cyclic-knockout survival ratios:
    # At layer l, smoothed cyclic win share w_l in [1/(2m), (m-0.5)/m] gives relative odds
    # between peeled rank r and the remaining tail sum, yielding monotone simplex probs.
    probs_ranked: list[float] = []
    remaining_mass = 1.0
    for layer_rec in layers_log:
        m = int(layer_rec["remaining_count"])
        w_raw = float(layer_rec["winner_cyclic_agreement"])
        # Laplace-smoothed dominance fraction bounded strictly in [1/m, (m + 0.5)/(m + 1.0)]
        w_smooth = (w_raw * m + 0.5) / float(m + 1.0)
        p_this = remaining_mass * w_smooth
        probs_ranked.append(p_this)
        remaining_mass = max(0.0, remaining_mass - p_this)
    probs_ranked.append(remaining_mass)
    tot = math.fsum(probs_ranked)
    probs_ranked = [p / tot for p in probs_ranked] if tot > 0 else [1.0 / k] * k

    probs_by_original_idx = [0.0] * k
    for opt_idx, pr in zip(peeled_ranking, probs_ranked):
        probs_by_original_idx[opt_idx] = pr

    metrics = distribution_summary(probs_by_original_idx, tau=tau, tau_min=tau_min, tau_max=tau_max)
    expected_queries = k * (k + 1) // 2 - 1
    l0_pbi = float(layers_log[0]["position_bias_instability"])
    slot_locked_threshold = ((k - 1) / float(k)) - 0.05
    slot_locked = l0_pbi >= slot_locked_threshold
    advisory_flags: list[str] = []
    if slot_locked:
        advisory_flags.append("F60c_SLOT_LOCKED_ABSTAIN")

    return {
        "contract": PEEL_ONION_CONTRACT,
        "regime": "regime_b_cyclic_knockout_zero_bias",
        "axiom": AXIOM_LINE,
        "constitutional": constitutional_metadata(),
        "num_options": k,
        "queries_used": int(queries_used),
        "expected_queries_formula": int(expected_queries),
        "invalid_replies": int(invalid_replies),
        "unpermuted_top1_idx": unpermuted_top1,
        "peeled_ranking_indices": peeled_ranking,
        "peeled_ranking_texts": [opts[i] for i in peeled_ranking],
        "reconstructed_probs": [round(float(p), 6) for p in probs_by_original_idx],
        "metrics_reconstructed": metrics,
        "layer0_position_bias_instability": l0_pbi,
        "slot_locked_abstain": bool(slot_locked),
        "advisory_flags": advisory_flags,
        "layer0_slot_win_counts": slot_win_counts,
        "layers": layers_log,
    }


def query_ollama_blackbox_choice(
    model_tag: str,
    prompt: str,
    valid_labels: Sequence[str],
    *,
    ollama_base: str = "http://127.0.0.1:11434",
    timeout_sec: float = 45.0,
) -> str:
    """Strict zero-logprob text-only Ollama /api/generate greedy oracle (temperature=0)."""
    payload = json.dumps(
        {
            "model": str(model_tag),
            "prompt": str(prompt),
            "stream": False,
            "options": {
                "temperature": 0.0,
                "num_predict": 4,
                "top_k": 1,
            },
        }
    ).encode("utf-8")
    req = urllib.request.Request(
        f"{ollama_base.rstrip('/')}/api/generate",
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=float(timeout_sec)) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    raw = str(data.get("response") or "").strip()
    parsed = parse_choice_letter(raw, valid_labels)
    return parsed if parsed is not None else raw[:4]


def seal_peel_onion_receipt(payload: Mapping[str, Any]) -> dict[str, Any]:
    """Attach canonical SHA-384 receipt and constitutional invariants."""
    out = dict(payload)
    out.setdefault("contract", PEEL_ONION_CONTRACT)
    out.setdefault("axiom", AXIOM_LINE)
    out.setdefault("constitutional", constitutional_metadata())
    out["receipt_sha384"] = canonical_sha384(out)
    return out
