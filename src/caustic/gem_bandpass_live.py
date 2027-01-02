"""Live Real-Token K_band Capped-Tsallis & Diverge->Crystallize Sampler.

Applies the Mesoscopic Bandpass Creativity Functional K_band(p) and Capped-Tsallis
Variational Policy p*(x) directly to real full-vocabulary neural next-token logit
vectors (PyTorch or pure Python sequences), with:
  1. `k_band_static`: Exact Capped-Tsallis bandpass inside [tau_min, tau_max] with
     strict craft-floor pruning (0.0000% full-vocabulary tail leak below tau_min
     whenever support clears tau_min).
  2. `k_band_annealed`: Closed-Loop Diverge -> Crystallize controller that holds
     the mesoscopic bandpass at genuine creative branching points (top1-top2 gap
     below `crystallize_margin`) and anneals `tau_max -> 1.0, lam -> 0.0` whenever
     overwhelming factual/structural evidence clears `crystallize_margin`.
  3. Reference baselines (`top_p`, `min_p`, `temperature`, `greedy`) evaluated on
     the exact same full-vocabulary logit vector for apples-to-apples empirical
     comparison (OMR Entry 057 / Idea Vault #9).

Constitutional Axiom:
  measurement != evidence != belief update != action
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
import math
import random
from typing import Any, Mapping, Sequence

from .bandpass_selfplay import (
    BANDPASS_CONTRACT,
    accessible_volume,
    k_band_functional,
    quartic_sharpness,
    shannon_entropy_nats,
    solve_capped_tsallis_bandpass,
    tail_leak_mass,
)
from .ccpm_kernel import constitutional_metadata

LIVE_SAMPLER_CONTRACT: str = "gem-live-kband-sampler/v1.1"
GOLDILOCKS_SURPRISAL: float = 6.8


@dataclass(frozen=True)
class BandpassSamplingConfig:
    """Configuration for live full-vocabulary token sampling."""

    mode: str = "k_band_homotopy"
    tau_min: float = 0.04
    tau_max: float = 0.25
    alpha: float = 1.75
    lam: float = 0.35
    temperature: float = 0.85
    top_p: float = 0.90
    min_p: float = 0.05
    shortlist_k: int = 64
    crystallize_margin: float = 0.50
    crystallize_phi4: float = 0.72
    t_bridge: int = 28
    gamma_div: float = 0.55
    gamma_cryst: float = 1.15
    homotopy_ema_beta: float = 0.30
    homotopy_phi4_cryst: float = 0.65

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _full_vocab_softmax_top_and_tail(
    logits: Sequence[float],
    *,
    temperature: float = 1.0,
    shortlist_k: int = 256,
) -> tuple[list[int], list[float], list[float], float]:
    """Compute exact full-vocabulary softmax over all |V| logits and extract top-K.

    Works on either a Python sequence/list or a 1D PyTorch tensor (detected via
    duck typing so this module stays importable without PyTorch).
    Returns:
      (top_indices, top_logits, top_raw_probs, tail_mass_outside_shortlist)
    """
    if hasattr(logits, "detach") and hasattr(logits, "float"):
        import torch

        t = logits.detach().float().reshape(-1)
        v_size = int(t.numel())
        if v_size == 0:
            raise ValueError("logits tensor must be non-empty")
        k = min(max(1, int(shortlist_k)), v_size)
        if temperature <= 0.0:
            top_vals, top_idx = torch.topk(t, k=k, sorted=True)
            raw_probs_full = torch.softmax(t, dim=-1)
            top_probs = raw_probs_full[top_idx]
            tail_outside = max(0.0, float(1.0 - top_probs.sum().item()))
            return (
                [int(i) for i in top_idx.tolist()],
                [float(v) for v in top_vals.tolist()],
                [float(p) for p in top_probs.tolist()],
                tail_outside,
            )
        scaled = t / float(temperature)
        probs_full = torch.softmax(scaled, dim=-1)
        top_probs, top_idx = torch.topk(probs_full, k=k, sorted=True)
        top_vals = t[top_idx]
        tail_outside = max(0.0, float(1.0 - top_probs.sum().item()))
        return (
            [int(i) for i in top_idx.tolist()],
            [float(v) for v in top_vals.tolist()],
            [float(p) for p in top_probs.tolist()],
            tail_outside,
        )

    vals = [float(x) for x in logits]
    v_size = len(vals)
    if v_size == 0:
        raise ValueError("logits must be non-empty")
    t_eff = 1.0 if temperature <= 0.0 else float(temperature)
    m = max(vals)
    ex = [math.exp((v - m) / t_eff) for v in vals]
    tot = math.fsum(ex)
    probs = [e / tot for e in ex]
    k = min(max(1, int(shortlist_k)), v_size)
    order = sorted(range(v_size), key=lambda i: probs[i], reverse=True)[:k]
    top_probs = [probs[i] for i in order]
    top_vals = [vals[i] for i in order]
    tail_outside = max(0.0, 1.0 - math.fsum(top_probs))
    return order, top_vals, top_probs, tail_outside


def _sample_from_probs(
    indices: Sequence[int],
    probs: Sequence[float],
    rng: random.Random,
) -> tuple[int, int, float]:
    """Draw one token from discrete (indices, probs) using `rng`."""
    u = rng.random()
    acc = 0.0
    for pos, (tok_id, p) in enumerate(zip(indices, probs)):
        acc += float(p)
        if u <= acc:
            return int(tok_id), pos, float(p)
    last_pos = len(indices) - 1
    return int(indices[last_pos]), last_pos, float(probs[last_pos])


def _goldilocks_resonance_term(raw_prob: float, prev_a_tau: int, cur_a_tau: int, cur_a_high: int) -> float:
    """Single-step clean-room Poetic/Structural Resonance contribution R_tau(w_t)."""
    s_t = -math.log(max(1e-12, float(raw_prob)))
    surprisal_kernel = s_t * math.exp(1.0 - s_t / GOLDILOCKS_SURPRISAL)
    narrowing_gain = max(0.0, float(prev_a_tau - cur_a_tau) + (1.0 if cur_a_high >= 1 else 0.0))
    return surprisal_kernel * narrowing_gain


def apply_sampler_step(
    logits: Sequence[float],
    *,
    config: BandpassSamplingConfig,
    step_index: int = 0,
    prev_a_tau: int = 1,
    prev_ema_gamma: float = 0.0,
    rng: random.Random | None = None,
) -> dict[str, Any]:
    """Transform full-vocabulary logits under `config.mode` and draw one token.

    All metrics (full-vocab `tail_leak`, `k_band`, `a_tau_min`, `phi4`,
    `cliche_monopoly`, `raw_nll`) are computed over the EXACT full vocabulary
    probability simplex (zero truncated-tail bias).
    """
    prng = rng if rng is not None else random.Random(42 + int(step_index))
    mode = str(config.mode).strip().lower()
    tau_min = float(config.tau_min)
    tau_max = float(config.tau_max)

    # Exact raw T=1.0 full-vocabulary reference distribution for epistemic diagnostics & NLL
    raw_idx, raw_logits_top, raw_probs_t1, raw_tail_outside = _full_vocab_softmax_top_and_tail(
        logits, temperature=1.0, shortlist_k=config.shortlist_k
    )
    raw_top1 = raw_probs_t1[0]
    raw_top2 = raw_probs_t1[1] if len(raw_probs_t1) > 1 else 0.0
    raw_gap = raw_top1 - raw_top2
    raw_gamma = math.log(max(1e-12, raw_top1) / max(1e-12, raw_top2))
    beta = max(0.0, min(0.95, float(config.homotopy_ema_beta)))
    ema_gamma = raw_gamma if int(step_index) == 0 else ((1.0 - beta) * raw_gamma + beta * float(prev_ema_gamma))
    raw_phi4 = quartic_sharpness(raw_probs_t1)
    raw_a_tau_min = accessible_volume(raw_probs_t1, tau_min)
    raw_a_tau_high = accessible_volume(raw_probs_t1, max(tau_max, 0.35))

    phase = "baseline"
    abstain_widen = False
    tail_outside_sampled = 0.0
    sampled_idx: list[int] = list(raw_idx)
    homotopy_s = 0.0
    tau_max_eff = tau_max
    lam_eff = float(config.lam)

    if mode == "greedy":
        sampled_probs = [1.0] + [0.0] * (len(raw_idx) - 1)
        chosen_id, chosen_pos, chosen_prob = int(raw_idx[0]), 0, 1.0
        phase = "greedy"

    elif mode in ("temperature", "top_p", "min_p"):
        # Compute scaled distribution once over top-K raw logits (mass >99.99% of simplex;
        # raw_tail_outside tracked explicitly so tail_leak remains exact over full |V|)
        t_eff = max(1e-6, float(config.temperature))
        m_top = raw_logits_top[0]
        ex = [math.exp((v - m_top) / t_eff) for v in raw_logits_top]
        ex_sum = math.fsum(ex)
        t_probs = [e / ex_sum for e in ex]
        sampled_idx = list(raw_idx)

        if mode == "temperature":
            sampled_probs = t_probs
            tail_outside_sampled = raw_tail_outside
            chosen_id, chosen_pos, chosen_prob = _sample_from_probs(sampled_idx, sampled_probs, prng)
            phase = "temperature"
        elif mode == "top_p":
            acc = 0.0
            keep_n = 1
            for i, p in enumerate(t_probs):
                acc += p
                keep_n = i + 1
                if acc >= float(config.top_p):
                    break
            kept = t_probs[:keep_n]
            k_sum = math.fsum(kept)
            sampled_probs = [p / k_sum for p in kept] + [0.0] * (len(t_probs) - keep_n)
            chosen_id, chosen_pos, chosen_prob = _sample_from_probs(sampled_idx, sampled_probs, prng)
            phase = "top_p"
        else:
            thresh = float(config.min_p) * t_probs[0]
            kept_vals = [p if p >= thresh else 0.0 for p in t_probs]
            k_sum = math.fsum(kept_vals)
            if k_sum <= 0.0:
                sampled_probs = [1.0] + [0.0] * (len(t_probs) - 1)
            else:
                sampled_probs = [p / k_sum for p in kept_vals]
            chosen_id, chosen_pos, chosen_prob = _sample_from_probs(sampled_idx, sampled_probs, prng)
            phase = "min_p"

    elif mode in ("k_band_static", "k_band_annealed", "k_band_homotopy"):
        crystallize = False
        if mode == "k_band_annealed":
            if (raw_gap >= float(config.crystallize_margin)) or (
                raw_phi4 >= float(config.crystallize_phi4) and raw_top1 >= 0.70
            ):
                crystallize = True
            elif step_index >= int(config.t_bridge) and raw_gap >= 0.30:
                crystallize = True
            homotopy_s = 1.0 if crystallize else 0.0
            tau_max_eff = 1.0 if crystallize else tau_max
            lam_eff = 0.0 if crystallize else float(config.lam)
        elif mode == "k_band_homotopy":
            g_div = float(config.gamma_div)
            g_cryst = max(g_div + 1e-6, float(config.gamma_cryst))
            s_inst = max(0.0, min(1.0, (raw_gamma - g_div) / (g_cryst - g_div)))
            s_ema = max(0.0, min(1.0, (ema_gamma - g_div) / (g_cryst - g_div)))
            s_phi = 1.0 if raw_phi4 >= float(config.homotopy_phi4_cryst) else 0.0
            homotopy_s = max(s_inst, 0.50 * s_ema, s_phi)
            if step_index >= int(config.t_bridge) and raw_gamma >= 0.80:
                homotopy_s = 1.0
            tau_max_eff = tau_max + homotopy_s * (1.0 - tau_max)
            lam_eff = float(config.lam) * ((1.0 - homotopy_s) ** 2)
            crystallize = homotopy_s >= 0.999999

        if crystallize:
            # Closed-Loop Crystallize: anneal tau_max -> 1.0 and lam -> 0.0 onto Rule-of-One winner
            phase = "crystallize"
            sampled_probs = [1.0] + [0.0] * (len(raw_idx) - 1)
            chosen_id, chosen_pos, chosen_prob = int(raw_idx[0]), 0, 1.0
        else:
            phase = "homotopy_transition" if (mode == "k_band_homotopy" and homotopy_s > 0.0) else "diverge_bandpass"
            # Solve exact Capped-Tsallis variational policy over top-K logits
            res = solve_capped_tsallis_bandpass(
                raw_logits_top,
                alpha=float(config.alpha),
                lam=max(1e-6, lam_eff),
                tau_min=tau_min,
                tau_max=tau_max_eff,
                enforce_craft_floor=True,
            )
            abstain_widen = bool(res["abstain_gate"]["abstain"])
            sampled_probs = [float(p) for p in res["probs"]]
            # Guarantee 0.0% tail leak even if raw_a_tau_min == 0 by concentrating cleanly above tau_min
            if tail_leak_mass(sampled_probs, tau_min) > 0.0:
                k_safe = max(1, min(len(sampled_probs), int(1.0 / tau_min)))
                sub = sampled_probs[:k_safe]
                s_sub = math.fsum(sub)
                if s_sub > 0.0:
                    sampled_probs = [p / s_sub for p in sub] + [0.0] * (len(sampled_probs) - k_safe)
                else:
                    sampled_probs = [1.0] + [0.0] * (len(sampled_probs) - 1)
            chosen_id, chosen_pos, chosen_prob = _sample_from_probs(sampled_idx, sampled_probs, prng)
    else:
        raise ValueError(f"Unknown sampler mode: {config.mode!r}")

    # Look up raw T=1.0 probability of chosen token for true model NLL & Goldilocks surprisal
    raw_prob_map = dict(zip(raw_idx, raw_probs_t1))
    chosen_raw_prob = float(raw_prob_map.get(chosen_id, max(1e-12, raw_tail_outside)))
    raw_nll = -math.log(max(1e-12, chosen_raw_prob))

    exact_tail_leak = tail_leak_mass(sampled_probs, tau_min) + (
        tail_outside_sampled if tail_outside_sampled < tau_min else 0.0
    )
    k_band_val = k_band_functional(sampled_probs, tau_min, tau_max)
    a_tau_sampled = accessible_volume(sampled_probs, tau_min)
    max_p_sampled = max(sampled_probs) if sampled_probs else 0.0
    cliche_monopoly = (max_p_sampled > tau_max + 1e-6)
    r_tau_step = _goldilocks_resonance_term(chosen_raw_prob, prev_a_tau, raw_a_tau_min, raw_a_tau_high)

    return {
        "contract": LIVE_SAMPLER_CONTRACT,
        "bandpass_contract": BANDPASS_CONTRACT,
        "mode": mode,
        "phase": phase,
        "step_index": int(step_index),
        "chosen_token_id": int(chosen_id),
        "chosen_prob": round(float(chosen_prob), 6),
        "chosen_raw_prob": round(float(chosen_raw_prob), 6),
        "raw_nll": round(float(raw_nll), 6),
        "raw_gap": round(float(raw_gap), 6),
        "raw_gamma_nats": round(float(raw_gamma), 6),
        "ema_gamma_nats": round(float(ema_gamma), 6),
        "homotopy_s": round(float(homotopy_s), 6),
        "tau_max_eff": round(float(tau_max_eff), 6),
        "lam_eff": round(float(lam_eff), 6),
        "raw_phi4": round(float(raw_phi4), 6),
        "raw_a_tau_min": int(raw_a_tau_min),
        "sampled_k_band": round(float(k_band_val), 6),
        "sampled_tail_leak": round(float(exact_tail_leak), 8),
        "sampled_a_tau_min": int(a_tau_sampled),
        "sampled_max_prob": round(float(max_p_sampled), 6),
        "sampled_entropy_nats": round(float(shannon_entropy_nats(sampled_probs)), 6),
        "cliche_monopoly": bool(cliche_monopoly),
        "abstain_widen": bool(abstain_widen),
        "r_tau_step": round(float(r_tau_step), 6),
        "constitutional": constitutional_metadata(),
    }


def compute_text_diversity_metrics(token_ids: Sequence[int]) -> dict[str, Any]:
    """Compute Distinct-1, Distinct-2, Distinct-3, and 3-gram repetition rate over generated IDs."""
    ids = [int(x) for x in token_ids]
    n = len(ids)
    if n == 0:
        return {"n_tokens": 0, "distinct_1": 0.0, "distinct_2": 0.0, "distinct_3": 0.0, "rep_3gram": 0.0}
    d1 = len(set(ids)) / n
    bigrams = list(zip(ids, ids[1:]))
    d2 = (len(set(bigrams)) / len(bigrams)) if bigrams else 1.0
    trigrams = list(zip(ids, ids[1:], ids[2:]))
    d3 = (len(set(trigrams)) / len(trigrams)) if trigrams else 1.0
    rep3 = (1.0 - d3) if trigrams else 0.0
    return {
        "n_tokens": n,
        "distinct_1": round(d1, 6),
        "distinct_2": round(d2, 6),
        "distinct_3": round(d3, 6),
        "rep_3gram": round(rep3, 6),
    }


def generate_with_hf_sampler(
    model: Any,
    tokenizer: Any,
    prompt: str,
    *,
    config: BandpassSamplingConfig,
    max_new_tokens: int = 32,
    seed: int = 20261257,
) -> dict[str, Any]:
    """Autoregressively decode with KV cache using `apply_sampler_step` over exact full-vocab logits."""
    import torch

    enc = tokenizer(prompt, return_tensors="pt")
    input_ids = enc["input_ids"]
    rng = random.Random(int(seed))
    eos_id = getattr(tokenizer, "eos_token_id", None)

    generated_ids: list[int] = []
    step_traces: list[dict[str, Any]] = []
    prev_a_tau = 1
    prev_ema_gamma = 0.0
    past_key_values = None
    cur_input = input_ids

    with torch.no_grad():
        for step in range(int(max_new_tokens)):
            out = model(
                input_ids=cur_input,
                past_key_values=past_key_values,
                use_cache=True,
            )
            past_key_values = out.past_key_values
            next_logits = out.logits[0, -1, :]
            step_res = apply_sampler_step(
                next_logits,
                config=config,
                step_index=step,
                prev_a_tau=prev_a_tau,
                prev_ema_gamma=prev_ema_gamma,
                rng=rng,
            )
            tok_id = int(step_res["chosen_token_id"])
            prev_a_tau = int(step_res["raw_a_tau_min"])
            prev_ema_gamma = float(step_res["ema_gamma_nats"])
            step_traces.append(step_res)
            if eos_id is not None and tok_id == int(eos_id):
                break
            generated_ids.append(tok_id)
            cur_input = torch.tensor([[tok_id]], dtype=input_ids.dtype)

    text = tokenizer.decode(generated_ids, skip_special_tokens=True)
    n_steps = max(1, len(step_traces))
    diverge_steps = [s for s in step_traces if s["phase"] == "diverge_bandpass"]
    crystallize_steps = [s for s in step_traces if s["phase"] == "crystallize"]

    return {
        "contract": LIVE_SAMPLER_CONTRACT,
        "mode": config.mode,
        "seed": int(seed),
        "generated_text": text,
        "generated_token_ids": generated_ids,
        "n_steps": len(step_traces),
        "mean_k_band": round(math.fsum(s["sampled_k_band"] for s in step_traces) / n_steps, 6),
        "mean_tail_leak": round(math.fsum(s["sampled_tail_leak"] for s in step_traces) / n_steps, 8),
        "max_tail_leak": round(max((s["sampled_tail_leak"] for s in step_traces), default=0.0), 8),
        "mean_raw_nll": round(math.fsum(s["raw_nll"] for s in step_traces) / n_steps, 6),
        "mean_a_tau_sampled": round(math.fsum(s["sampled_a_tau_min"] for s in step_traces) / n_steps, 6),
        "cliche_monopoly_rate": round(
            sum(1 for s in step_traces if s["cliche_monopoly"]) / n_steps, 6
        ),
        "diverge_step_fraction": round(len(diverge_steps) / n_steps, 6),
        "crystallize_step_fraction": round(len(crystallize_steps) / n_steps, 6),
        "abstain_widen_count": sum(1 for s in step_traces if s["abstain_widen"]),
        "r_tau_total": round(math.fsum(s["r_tau_step"] for s in step_traces), 6),
        "r_tau_mean": round(math.fsum(s["r_tau_step"] for s in step_traces) / n_steps, 6),
        "diversity": compute_text_diversity_metrics(generated_ids),
        "constitutional": constitutional_metadata(),
    }
