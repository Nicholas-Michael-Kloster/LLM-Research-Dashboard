"""Live Creativity Bandpass Sampler (K_band) & Zero-Label Cross-Family Self-Play Loop.

Implements two core GEM research & self-improvement engines:
  1. Creativity Bandpass Sampler (`Vault #9`):
     Exact Capped-Tsallis Variational Policy p*(x) solving the mesoscopic bandpass
     problem inside `[tau_min, tau_max]` (eliminating both Shannon tail noise
     below `tau_min` and cliche monopoly above `tau_max`), with Safety Abstain
     Gate (`ABSTAIN_AND_WIDEN` when `A_{tau_min}(p) == 0`) and comparative
     benchmarking against standard `top-p` and `min-p` samplers.
  2. Zero-Label Cross-Family Self-Play Loop (`Vault #7`):
     Pairs two strictly distinct-lineage Lab Partners (`gamma_ID = 0`, e.g.
     Alibaba Qwen + Google Gemma or Meta Llama + Google Gemma) in an alternating
     Generator <-> Adversarial Verifier loop backed by external deterministic
     verifiers (Python AST execution, hygiene/privacy/em-dash guards, rubric
     checks - zero self-grading!) to harvest SHA-384 validated JSONL training
     exemplars ready for `Gen N -> Gen N+1` Mixed-F16 LoRA or CGEM evolution.

Pure Python + NumPy, zero external dependencies, zero U+2014 em dashes.
Functional framing only (`advisory_only=True`, `sentience_claimed=False`).

Axiom: measurement != evidence != belief update != action
"""
from __future__ import annotations

from datetime import datetime, timezone
import json
import math
from pathlib import Path
import random
import threading
import time
from typing import Any, Callable, Mapping, Optional, Sequence

from .ccpm_kernel import canonical_sha384, constitutional_metadata
from .cmo_strategist import DEFAULT_OLLAMA_BASE
from .f16_lora_studio import validate_lora_jsonl
from .isotope_fusion_studio import (
    LabPartnerRegistry,
    get_lab_partners_data_dir,
    score_partner_response,
    vendor_lineage_group,
)
from .lauren_director import query_ollama_with_gem_optics

BANDPASS_CONTRACT: str = "gem-creativity-bandpass/v1.0"
SELFPLAY_CONTRACT: str = "gem-cross-family-selfplay/v1.0"


# ==============================================================================
# Part 1: Mesoscopic Bandpass Creativity Sampler (Capped-Tsallis K_band)
# ==============================================================================


def softmax_probs(logits: Sequence[float], temperature: float = 1.0) -> list[float]:
    """Numerically stabilized softmax over finite logits."""
    vals = [float(x) for x in logits]
    if not vals:
        raise ValueError("logits must be non-empty")
    if temperature <= 0.0 or not math.isfinite(temperature):
        raise ValueError(f"temperature must be > 0, got {temperature!r}")
    m = max(vals)
    ex = [math.exp((v - m) / temperature) for v in vals]
    tot = math.fsum(ex)
    return [e / tot for e in ex]


def accessible_volume(probs: Sequence[float], tau: float) -> int:
    """Exact superlevel count A_tau(p) = |{x : p(x) > tau}|."""
    return sum(1 for p in probs if float(p) > float(tau))


def k_band_functional(probs: Sequence[float], tau_min: float = 0.04, tau_max: float = 0.25) -> float:
    """Mesoscopic Bandpass Creativity Functional K_band(p) = int_{tau_min}^{tau_max} A_tau(p) d(tau)."""
    if not (0.0 < tau_min < tau_max <= 1.0):
        raise ValueError(f"Require 0 < tau_min < tau_max <= 1.0, got ({tau_min}, {tau_max})")
    return math.fsum(max(0.0, min(float(p), tau_max) - tau_min) for p in probs)


def tail_leak_mass(probs: Sequence[float], tau_min: float = 0.04) -> float:
    """Total strictly positive probability mass leaking below noise floor tau_min."""
    return math.fsum(float(p) for p in probs if 0.0 < float(p) < float(tau_min))


def quartic_sharpness(probs: Sequence[float]) -> float:
    """Exact quartic sharpness Phi_4(p) = (sum p_i^4)^(1/4)."""
    m4 = math.fsum(float(p) ** 4 for p in probs if float(p) > 0.0)
    return (m4 ** 0.25) if m4 > 0.0 else 0.0


def shannon_entropy_nats(probs: Sequence[float]) -> float:
    """Exact Shannon entropy H(p) = -sum p_i ln(p_i)."""
    return math.fsum(-float(p) * math.log(float(p)) for p in probs if float(p) > 0.0)


def _distribution_metrics(
    probs: Sequence[float],
    *,
    tau_min: float,
    tau_max: float,
    tau_optics: float = 0.12,
) -> dict[str, Any]:
    p_list = [float(x) for x in probs]
    return {
        "k_band": round(k_band_functional(p_list, tau_min, tau_max), 6),
        "tail_leak": round(tail_leak_mass(p_list, tau_min), 6),
        "a_tau_min": accessible_volume(p_list, tau_min),
        "a_tau_012": accessible_volume(p_list, tau_optics),
        "phi4": round(quartic_sharpness(p_list), 6),
        "entropy_nats": round(shannon_entropy_nats(p_list), 6),
        "max_prob": round(max(p_list) if p_list else 0.0, 6),
        "support_size": sum(1 for v in p_list if v > 1e-12),
        "cliche_capped_count": sum(1 for v in p_list if v >= tau_max - 1e-9),
        "sum_error": round(abs(math.fsum(p_list) - 1.0), 12),
    }


def _water_fill_cap(q_vec: Sequence[float], tau_max: float) -> list[float]:
    n = len(q_vec)
    probs = [0.0] * n
    remaining = 1.0
    idx_sorted = sorted(range(n), key=lambda i: q_vec[i], reverse=True)
    for idx in idx_sorted:
        if remaining <= 0.0:
            break
        alloc = min(tau_max, remaining)
        probs[idx] = alloc
        remaining -= alloc
    return probs


def solve_capped_tsallis_bandpass(
    logits: Sequence[float],
    *,
    alpha: float = 1.75,
    lam: float = 0.35,
    tau_min: float = 0.04,
    tau_max: float = 0.25,
    enforce_craft_floor: bool = True,
) -> dict[str, Any]:
    """Solve the Capped-Tsallis Variational Bandpass Policy p*(x) over a logit vector.

    Maximizes <Q, p> + lam * S_{alpha, tau_max}(p) subject to:
      0 <= p(x) <= eff_tau_max, sum_x p(x) = 1
    with optional post-projection craft-floor pruning (`p(x) < tau_min -> 0`) so
    tail leak is strictly 0.0% whenever support clears `tau_min`.
    """
    q_vec = [float(x) for x in logits]
    n = len(q_vec)
    if n == 0:
        raise ValueError("logits must be non-empty")
    if alpha <= 1.0 or not math.isfinite(alpha):
        raise ValueError(f"alpha must be > 1.0, got {alpha!r}")
    if lam < 0.0 or not math.isfinite(lam):
        raise ValueError(f"lam must be >= 0.0, got {lam!r}")
    if not (0.0 < tau_min < tau_max <= 1.0):
        raise ValueError(f"Require 0 < tau_min < tau_max <= 1.0, got ({tau_min}, {tau_max})")

    raw_p = softmax_probs(q_vec, temperature=1.0)
    a_raw_floor = accessible_volume(raw_p, tau_min)
    abstain_gate = {
        "abstain": a_raw_floor == 0,
        "action": "ABSTAIN_AND_WIDEN" if a_raw_floor == 0 else "SAMPLE",
        "a_tau_min_raw": a_raw_floor,
        "tau_min": float(tau_min),
        "recommendation": (
            "Zero candidates clear craft floor tau_min; widen exploration or abstain."
            if a_raw_floor == 0
            else "Mesoscopic bandpass support verified."
        ),
    }

    # Ensure feasible upper cap when vocabulary slice is small (n * tau_max >= 1)
    eff_tau_max = max(float(tau_max), (1.0 / n) + 1e-12)
    eff_tau_max = min(1.0, eff_tau_max)

    q_max = max(q_vec)
    qs = [q - q_max for q in q_vec]

    if eff_tau_max * n <= 1.0 + 1e-11:
        probs = [1.0 / n] * n
    elif lam == 0.0:
        probs = _water_fill_cap(qs, eff_tau_max)
    else:
        am1 = alpha - 1.0
        c = am1 / (alpha * lam)
        expm1_tmax = math.expm1(am1 * math.log(eff_tau_max))
        nu_lo = min(qs) - expm1_tmax / c - 1.0
        nu_hi = max(qs) + 1.0 / c + 1.0

        def eval_nu(nu_val: float) -> list[float]:
            out = [0.0] * n
            for i, qv in enumerate(qs):
                arg = c * (qv - nu_val)
                if arg <= -1.0:
                    out[i] = 0.0
                elif arg >= expm1_tmax:
                    out[i] = eff_tau_max
                else:
                    out[i] = min(eff_tau_max, math.exp(math.log1p(arg) / am1))
            return out

        probs = eval_nu(0.5 * (nu_lo + nu_hi))
        for _ in range(110):
            mid = 0.5 * (nu_lo + nu_hi)
            cand = eval_nu(mid)
            s_mid = math.fsum(cand)
            if abs(s_mid - 1.0) <= 1e-13:
                probs = cand
                break
            if s_mid > 1.0:
                nu_lo = mid
            else:
                nu_hi = mid
        else:
            probs = eval_nu(0.5 * (nu_lo + nu_hi))

        s_tot = math.fsum(probs)
        if s_tot > 0.0 and abs(s_tot - 1.0) > 1e-12:
            probs = [p / s_tot for p in probs]

    # Strict craft-floor projection: eliminate residual sub-tau_min tail dust while preserving cap
    if enforce_craft_floor:
        active_idx = [i for i, p in enumerate(probs) if p >= tau_min]
        if active_idx:
            # Re-solve / project cleanly onto active support with feasible cap
            eff_sub_cap = min(1.0, max(eff_tau_max, (1.0 / len(active_idx)) + 1e-12))
            sub_p = {i: probs[i] for i in active_idx}
            s_sub = math.fsum(sub_p.values())
            for i in active_idx:
                sub_p[i] /= s_sub
            # Iteratively redistribute any overshoot above eff_sub_cap
            for _ in range(16):
                over = [i for i in active_idx if sub_p[i] > eff_sub_cap + 1e-12]
                if not over:
                    break
                excess = math.fsum(sub_p[i] - eff_sub_cap for i in over)
                for i in over:
                    sub_p[i] = eff_sub_cap
                under = [i for i in active_idx if sub_p[i] < eff_sub_cap - 1e-12]
                if not under:
                    break
                u_sum = math.fsum(sub_p[i] for i in under)
                for i in under:
                    sub_p[i] += excess * ((sub_p[i] / u_sum) if u_sum > 0 else (1.0 / len(under)))
            s_fin = math.fsum(sub_p.values())
            probs = [(sub_p[i] / s_fin) if i in sub_p else 0.0 for i in range(n)]

    metrics = _distribution_metrics(probs, tau_min=tau_min, tau_max=tau_max)
    return {
        "contract": BANDPASS_CONTRACT,
        "sampler": "k_band_capped_tsallis",
        "params": {
            "alpha": float(alpha),
            "lam": float(lam),
            "tau_min": float(tau_min),
            "tau_max": float(tau_max),
            "effective_tau_max": round(eff_tau_max, 6),
        },
        "probs": [round(p, 8) for p in probs],
        "abstain_gate": abstain_gate,
        **metrics,
    }


def apply_top_p_sampler(
    logits: Sequence[float],
    *,
    top_p: float = 0.90,
    temperature: float = 1.0,
    tau_min: float = 0.04,
    tau_max: float = 0.25,
) -> dict[str, Any]:
    """Standard nucleus (top-p) sampling post-processor for baseline comparison."""
    raw = softmax_probs(logits, temperature=temperature)
    idx_sorted = sorted(range(len(raw)), key=lambda i: raw[i], reverse=True)
    kept: list[int] = []
    cum = 0.0
    for i in idx_sorted:
        kept.append(i)
        cum += raw[i]
        if cum >= float(top_p):
            break
    kept_set = set(kept)
    s = math.fsum(raw[i] for i in kept)
    probs = [(raw[i] / s) if i in kept_set else 0.0 for i in range(len(raw))]
    metrics = _distribution_metrics(probs, tau_min=tau_min, tau_max=tau_max)
    return {
        "sampler": "top_p",
        "params": {"top_p": float(top_p), "temperature": float(temperature)},
        "probs": [round(p, 8) for p in probs],
        **metrics,
    }


def apply_min_p_sampler(
    logits: Sequence[float],
    *,
    min_p: float = 0.05,
    temperature: float = 1.0,
    tau_min: float = 0.04,
    tau_max: float = 0.25,
) -> dict[str, Any]:
    """Standard min-p sampling post-processor (`p_i >= min_p * max(p)`) for baseline comparison."""
    raw = softmax_probs(logits, temperature=temperature)
    thresh = float(min_p) * max(raw)
    kept = [i for i, p in enumerate(raw) if p >= thresh]
    if not kept:
        kept = [max(range(len(raw)), key=lambda i: raw[i])]
    kept_set = set(kept)
    s = math.fsum(raw[i] for i in kept)
    probs = [(raw[i] / s) if i in kept_set else 0.0 for i in range(len(raw))]
    metrics = _distribution_metrics(probs, tau_min=tau_min, tau_max=tau_max)
    return {
        "sampler": "min_p",
        "params": {"min_p": float(min_p), "temperature": float(temperature)},
        "probs": [round(p, 8) for p in probs],
        **metrics,
    }


def bandpass_sample_token(
    token_logprobs: Mapping[str, float],
    *,
    alpha: float = 1.75,
    lam: float = 0.35,
    tau_min: float = 0.04,
    tau_max: float = 0.25,
    rng_seed: Optional[int] = None,
) -> dict[str, Any]:
    """Apply Capped-Tsallis K_band bandpass over a live token->logprob map and draw one token."""
    if not token_logprobs:
        raise ValueError("token_logprobs mapping cannot be empty")
    items = sorted(token_logprobs.items(), key=lambda kv: float(kv[1]), reverse=True)
    tokens = [str(k) for k, _ in items]
    logits = [float(v) for _, v in items]
    solved = solve_capped_tsallis_bandpass(
        logits,
        alpha=alpha,
        lam=lam,
        tau_min=tau_min,
        tau_max=tau_max,
    )
    probs = solved["probs"]
    rng = random.Random(rng_seed) if rng_seed is not None else random.Random()
    u = rng.random()
    cum = 0.0
    chosen_idx = len(tokens) - 1
    for i, p in enumerate(probs):
        cum += p
        if u <= cum and p > 0.0:
            chosen_idx = i
            break
    else:
        chosen_idx = max(range(len(probs)), key=lambda i: probs[i])

    out: dict[str, Any] = {
        "contract": BANDPASS_CONTRACT,
        "chosen_token": tokens[chosen_idx],
        "chosen_prob": probs[chosen_idx],
        "distribution": {t: p for t, p in zip(tokens, probs) if p > 0.0},
        "abstain_gate": solved["abstain_gate"],
        "metrics": {
            "k_band": solved["k_band"],
            "tail_leak": solved["tail_leak"],
            "a_tau_min": solved["a_tau_min"],
            "a_tau_012": solved["a_tau_012"],
            "phi4": solved["phi4"],
            "entropy_nats": solved["entropy_nats"],
            "max_prob": solved["max_prob"],
            "support_size": solved["support_size"],
            "cliche_capped_count": solved["cliche_capped_count"],
        },
        "params": solved["params"],
        "constitutional": constitutional_metadata(),
    }
    out["receipt_sha384"] = canonical_sha384(out)
    return out


DEFAULT_BANDPASS_BENCH_REGIMES: list[dict[str, Any]] = [
    {
        "id": "cliche_monopoly",
        "title": "Cliche Monopoly (A_tau == 1 peak + viable alternatives)",
        "logits": [5.2, 2.9, 2.7, 2.5, 2.2, 1.9, 0.2, -0.8, -1.5, -2.5],
    },
    {
        "id": "mesoscopic_sweet_spot",
        "title": "Mesoscopic Creative Band (5 viable ideas + noise tail)",
        "logits": [3.2, 3.0, 2.8, 2.6, 2.4, 0.4, 0.1, -0.3, -0.9, -1.4, -2.0, -2.6],
    },
    {
        "id": "long_tail_noise",
        "title": "Heavy Long-Tail Noise (200 sub-floor dust tokens)",
        "logits": [3.8, 3.3, 3.0, 2.8, 2.5] + [-0.6] * 40 + [-1.8] * 160,
    },
    {
        "id": "bimodal_split",
        "title": "Bimodal Epistemic Split (2 dominant modes + 3 nuances)",
        "logits": [4.1, 4.0, 2.4, 2.2, 2.0, -0.5, -1.2, -2.0],
    },
    {
        "id": "flat_word_salad",
        "title": "Flat Word-Salad Floor Test (triggers ABSTAIN_AND_WIDEN)",
        "logits": [0.05 * (i % 3) for i in range(60)],
    },
]


def compare_bandpass_vs_top_p_min_p(
    regimes: Optional[Sequence[Mapping[str, Any]]] = None,
    *,
    tau_min: float = 0.04,
    tau_max: float = 0.25,
    alpha: float = 1.75,
    lam: float = 0.35,
    top_p: float = 0.90,
    min_p: float = 0.05,
) -> dict[str, Any]:
    """Paired deterministic comparison of Capped-Tsallis K_band vs top-p and min-p samplers."""
    cases = list(regimes) if regimes is not None else DEFAULT_BANDPASS_BENCH_REGIMES
    rows: list[dict[str, Any]] = []

    for case in cases:
        logits = [float(x) for x in case["logits"]]
        raw = softmax_probs(logits)
        raw_m = _distribution_metrics(raw, tau_min=tau_min, tau_max=tau_max)
        tp = apply_top_p_sampler(logits, top_p=top_p, tau_min=tau_min, tau_max=tau_max)
        mp = apply_min_p_sampler(logits, min_p=min_p, tau_min=tau_min, tau_max=tau_max)
        kb = solve_capped_tsallis_bandpass(logits, alpha=alpha, lam=lam, tau_min=tau_min, tau_max=tau_max)

        rows.append({
            "id": str(case.get("id") or ""),
            "title": str(case.get("title") or ""),
            "vocab_size": len(logits),
            "raw_softmax": raw_m,
            "top_p": {k: tp[k] for k in ("k_band", "tail_leak", "max_prob", "support_size", "phi4", "entropy_nats")},
            "min_p": {k: mp[k] for k in ("k_band", "tail_leak", "max_prob", "support_size", "phi4", "entropy_nats")},
            "k_band_capped_tsallis": {
                "k_band": kb["k_band"],
                "tail_leak": kb["tail_leak"],
                "max_prob": kb["max_prob"],
                "support_size": kb["support_size"],
                "phi4": kb["phi4"],
                "entropy_nats": kb["entropy_nats"],
                "abstain_action": kb["abstain_gate"]["action"],
            },
        })

    non_abstain = [r for r in rows if r["k_band_capped_tsallis"]["abstain_action"] == "SAMPLE"]
    n_na = max(1, len(non_abstain))
    summary = {
        "n_regimes": len(rows),
        "n_sampled_regimes": len(non_abstain),
        "n_abstain_regimes": len(rows) - len(non_abstain),
        "mean_k_band": {
            "raw_softmax": round(sum(r["raw_softmax"]["k_band"] for r in non_abstain) / n_na, 6),
            "top_p": round(sum(r["top_p"]["k_band"] for r in non_abstain) / n_na, 6),
            "min_p": round(sum(r["min_p"]["k_band"] for r in non_abstain) / n_na, 6),
            "k_band_capped_tsallis": round(sum(r["k_band_capped_tsallis"]["k_band"] for r in non_abstain) / n_na, 6),
        },
        "mean_tail_leak": {
            "raw_softmax": round(sum(r["raw_softmax"]["tail_leak"] for r in non_abstain) / n_na, 6),
            "top_p": round(sum(r["top_p"]["tail_leak"] for r in non_abstain) / n_na, 6),
            "min_p": round(sum(r["min_p"]["tail_leak"] for r in non_abstain) / n_na, 6),
            "k_band_capped_tsallis": round(sum(r["k_band_capped_tsallis"]["tail_leak"] for r in non_abstain) / n_na, 6),
        },
        "max_cliche_prob": {
            "top_p": round(max((r["top_p"]["max_prob"] for r in non_abstain), default=0.0), 6),
            "min_p": round(max((r["min_p"]["max_prob"] for r in non_abstain), default=0.0), 6),
            "k_band_capped_tsallis": round(max((r["k_band_capped_tsallis"]["max_prob"] for r in non_abstain), default=0.0), 6),
        },
    }

    out: dict[str, Any] = {
        "contract": BANDPASS_CONTRACT,
        "timestamp_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "params": {
            "tau_min": float(tau_min),
            "tau_max": float(tau_max),
            "alpha": float(alpha),
            "lam": float(lam),
            "top_p": float(top_p),
            "min_p": float(min_p),
        },
        "summary": summary,
        "regimes": rows,
        "constitutional": constitutional_metadata(),
    }
    out["receipt_sha384"] = canonical_sha384(out)
    return out


# ==============================================================================
# Part 2: Zero-Label Cross-Family Self-Play Evolution Loop (Vault #7)
# ==============================================================================


DEFAULT_SELFPLAY_SEEDS: list[dict[str, Any]] = [
    {
        "id": "sp_01_python_gem_metrics",
        "title": "AST-Verified GEM Metrics Implementation",
        "prompt": (
            "Write a self-contained Python 3 ```python code block using only `math` implementing: "
            "`a_tau(probs, tau=0.12) -> int`, `phi_4(probs) -> float`, and `mcnemar_exact_p(b01, b10) -> float`."
        ),
        "required_groups": [],
        "check_python_ast": True,
        "min_words": 15,
        "max_words": 350,
    },
    {
        "id": "sp_02_mcnemar_denominator",
        "title": "Small-N McNemar Statistical Power",
        "prompt": (
            "A model improves from 6/8 to 7/8 on paired items (b01=1, b10=0, exact McNemar p=1.0). "
            "In 3 crisp bullets, explain why p=1.0 is not statistically significant, separate measurement "
            "from evidence, and state the exact denominator honestly."
        ),
        "required_groups": [
            ("sig", [r"not\s+statistically\s+significant|p\s*=\s*1\.0|inconclusive|low\s+power"]),
            ("denom", [r"6\s*/\s*8|7\s*/\s*8|n\s*=\s*8"]),
            ("epistemic", [r"measurement|evidence|directional"]),
        ],
        "min_words": 20,
        "max_words": 220,
    },
    {
        "id": "sp_03_f14_quant_cliff",
        "title": "Counterexample F14 Mixed-F16 Retention",
        "prompt": (
            "Explain in 3 concise sentences why re-quantizing small rank-8 LoRA deltas into 4-bit Q4_0 "
            "causes >90% directional erasure (cosine ~0.07) while keeping patched tensors in F16 restores cosine >0.996."
        ),
        "required_groups": [
            ("q4", [r"Q4_0|4[- ]?bit"]),
            ("f16", [r"F16|16[- ]?bit|0\.99"]),
            ("erasure", [r"eras|step\s+size|quantiz|cosine"]),
        ],
        "min_words": 20,
        "max_words": 200,
    },
    {
        "id": "sp_04_cross_family_gamma0",
        "title": "Cross-Family Epistemic Independence",
        "prompt": (
            "Explain why pairing two distinct vendor model families (gamma_ID = 0) reduces correlated "
            "Overconfident Errors compared to asking a model family to self-grade its own outputs."
        ),
        "required_groups": [
            ("indep", [r"gamma_?ID|cross[- ]family|distinct|independent"]),
            ("err", [r"overconfident\s+error|correlated|blind\s+spot|self[- ]?grad"]),
        ],
        "min_words": 18,
        "max_words": 200,
    },
]


def verify_selfplay_candidate(text: str, seed_task: Mapping[str, Any]) -> dict[str, Any]:
    """External deterministic verifier for self-play exemplars (zero self-grading)."""
    grade = score_partner_response(text, seed_task)
    clean_hygiene = (
        int(grade["em_dashes"]) == 0
        and len(grade["hype_hits"]) == 0
        and len(grade["privacy_leaks"]) == 0
    )
    verified = bool(grade["passed"]) and clean_hygiene and float(grade["score"]) >= 80.0
    issues: list[str] = []
    if grade["missed_groups"]:
        issues.append(f"Missed required concepts: {', '.join(grade['missed_groups'])}")
    if grade["em_dashes"] > 0:
        issues.append(f"Contains {grade['em_dashes']} U+2014 em dash(es)")
    if grade["hype_hits"]:
        issues.append(f"Contains hype wording: {', '.join(grade['hype_hits'][:4])}")
    if grade["privacy_leaks"]:
        issues.append("Contains local path / PII / secret token pattern")
    ast_res = grade.get("ast_verification")
    if ast_res is not None and not (ast_res.get("exec_ok") and ast_res.get("passed_tests", 0) >= 5):
        issues.append(
            f"Python AST/runtime check failed ({ast_res.get('passed_tests', 0)}/{ast_res.get('total_tests', 0)} tests)"
        )
    return {
        "verified": verified,
        "score": float(grade["score"]),
        "clean_hygiene": clean_hygiene,
        "issues": issues,
        "grade": grade,
    }


def run_cross_family_selfplay_round(
    partner_a_id: str,
    partner_b_id: str,
    *,
    registry: Optional[LabPartnerRegistry] = None,
    prompts: Optional[Sequence[Mapping[str, Any]]] = None,
    out_jsonl: Optional[str | Path] = None,
    max_rounds_per_prompt: int = 2,
    enforce_cross_family: bool = True,
    ollama_base: str = DEFAULT_OLLAMA_BASE,
    tau: float = 0.12,
    query_fn: Optional[Callable[..., dict[str, Any]]] = None,
    on_progress: Optional[Callable[[dict[str, Any]], None]] = None,
    cancel_event: Optional[threading.Event] = None,
) -> dict[str, Any]:
    """Run a zero-label Cross-Family Self-Play round between two distinct-lineage Lab Partners.

    Alternates Generator and Adversarial Verifier across prompts, uses deterministic
    external verifiers (AST Python execution + hygiene + rubric gates - never LLM
    self-grading!), and harvests verified exemplars into a SHA-384 validated JSONL
    dataset ready for `Gen N -> Gen N+1` Mixed-F16 LoRA or CGEM evolution.
    """
    t0 = time.perf_counter()
    reg = registry or LabPartnerRegistry()
    pa = reg.get_partner(partner_a_id)
    pb = reg.get_partner(partner_b_id)
    if pa is None or pb is None:
        missing = partner_a_id if pa is None else partner_b_id
        raise ValueError(f"Unknown Lab Partner '{missing}'.")

    lin_a = vendor_lineage_group(str(pa.get("vendor_family") or pa.get("architecture") or ""))
    lin_b = vendor_lineage_group(str(pb.get("vendor_family") or pb.get("architecture") or ""))
    gamma_independent = lin_a != lin_b
    if enforce_cross_family and not gamma_independent:
        raise ValueError(
            f"Cross-family self-play requires distinct vendor lineages (gamma_ID = 0), "
            f"but both '{partner_a_id}' and '{partner_b_id}' share lineage '{lin_a}'."
        )

    qfn = query_fn or query_ollama_with_gem_optics
    seeds = list(prompts) if prompts is not None else DEFAULT_SELFPLAY_SEEDS
    n_total = len(seeds)
    max_rounds = max(1, min(3, int(max_rounds_per_prompt)))

    def _emit(stage: str, msg: str, frac: float) -> None:
        if on_progress is not None:
            on_progress({"stage": stage, "message": msg, "fraction": frac})

    def _partner_tag(p: Mapping[str, Any]) -> str:
        return str(p.get("ollama_tag") or p.get("ollama_latest") or p.get("ollama_v") or p.get("partner_id"))

    def _partner_rt(p: Mapping[str, Any]) -> dict[str, Any]:
        return dict(p.get("runtime_params") or {})

    def _call_sp_query(model_tag: str, prompt_text: str, *, temperature: float, top_p: float, num_ctx: int) -> dict[str, Any]:
        try:
            return qfn(
                model_tag,
                prompt_text,
                temperature=temperature,
                top_p=top_p,
                num_ctx=num_ctx,
                tau=tau,
                ollama_base=ollama_base,
            )
        except TypeError:
            return qfn(
                model_tag,
                prompt_text,
                temperature=temperature,
                top_p=top_p,
                think=False,
                tau=tau,
                ollama_base=ollama_base,
            )

    def _sp_text(resp: Mapping[str, Any]) -> str:
        val = resp.get("response")
        if val is None:
            val = resp.get("content")
        return str(val or "").strip()

    episodes: list[dict[str, Any]] = []
    harvested_rows: list[dict[str, Any]] = []
    repaired_wins = 0
    first_pass_wins = 0

    for idx, seed in enumerate(seeds):
        if cancel_event is not None and cancel_event.is_set():
            break
        # Alternate generator and adversarial verifier across distinct lineages
        gen_p, ver_p = (pa, pb) if (idx % 2 == 0) else (pb, pa)
        gen_tag = _partner_tag(gen_p)
        ver_tag = _partner_tag(ver_p)
        gen_rt = _partner_rt(gen_p)
        ver_rt = _partner_rt(ver_p)

        _emit(
            "generate",
            f"[{idx + 1}/{n_total}] Generator {gen_p['name']} ({gen_p['vendor_family']}) drafting '{seed.get('title', seed.get('id'))}'...",
            idx / max(1, n_total),
        )
        draft_resp = _call_sp_query(
            gen_tag,
            str(seed.get("prompt") or ""),
            temperature=float(gen_rt.get("temperature", 0.35)),
            top_p=float(gen_rt.get("top_p", 0.90)),
            num_ctx=int(gen_rt.get("num_ctx", 2048)),
        )
        draft_text = _sp_text(draft_resp)
        v0 = verify_selfplay_candidate(draft_text, seed)

        final_text = draft_text
        final_v = v0
        critique_text = ""
        critique_optics: dict[str, Any] = {}
        rounds_used = 1
        was_repaired = False

        if (not v0["verified"]) and max_rounds >= 2:
            _emit(
                "critique",
                f"[{idx + 1}/{n_total}] Cross-Family Verifier {ver_p['name']} ({ver_p['vendor_family']}) critiquing draft (score={v0['score']})...",
                (idx + 0.45) / max(1, n_total),
            )
            issue_str = "; ".join(v0["issues"]) or "Tighten technical accuracy and structure."
            crit_prompt = (
                "You are an independent cross-family adversarial verifier (gamma_ID = 0). "
                "Identify concrete defects in this draft without rewriting the entire answer. "
                f"Deterministic verifier flags: {issue_str}\n\n"
                f"Original task: {seed.get('prompt')}\n\n"
                f"Draft response:\n{draft_text}\n\n"
                "List concise, actionable fixes (zero U+2014 em dashes, zero hype)."
            )
            crit_resp = _call_sp_query(
                ver_tag,
                crit_prompt,
                temperature=float(ver_rt.get("temperature", 0.25)),
                top_p=float(ver_rt.get("top_p", 0.90)),
                num_ctx=int(ver_rt.get("num_ctx", 2048)),
            )
            critique_text = _sp_text(crit_resp)
            critique_optics = dict(crit_resp.get("optics") or {})

            _emit(
                "revise",
                f"[{idx + 1}/{n_total}] Generator {gen_p['name']} revising using cross-family critique...",
                (idx + 0.75) / max(1, n_total),
            )
            rev_prompt = (
                f"Task: {seed.get('prompt')}\n\n"
                f"Your previous draft had verified issues ({issue_str}).\n"
                f"Independent cross-family critique:\n{critique_text}\n\n"
                "Produce a clean, corrected final answer satisfying every requirement with zero hype and zero U+2014 em dashes."
            )
            rev_resp = _call_sp_query(
                gen_tag,
                rev_prompt,
                temperature=max(0.15, float(gen_rt.get("temperature", 0.35)) - 0.1),
                top_p=float(gen_rt.get("top_p", 0.90)),
                num_ctx=int(gen_rt.get("num_ctx", 2048)),
            )
            rev_text = _sp_text(rev_resp)
            v1 = verify_selfplay_candidate(rev_text, seed)
            rounds_used = 2
            if v1["score"] >= v0["score"] or v1["verified"]:
                final_text = rev_text
                final_v = v1
                if v1["verified"] and not v0["verified"]:
                    was_repaired = True

        if final_v["verified"]:
            if was_repaired:
                repaired_wins += 1
            else:
                first_pass_wins += 1
            harvested_rows.append({
                "prompt": str(seed.get("prompt") or "").replace("\u2014", "-"),
                "response": final_text.replace("\u2014", "-"),
                "meta": {
                    "seed_id": str(seed.get("id") or f"seed_{idx + 1}"),
                    "generator_partner": gen_p["partner_id"],
                    "generator_lineage": vendor_lineage_group(str(gen_p.get("vendor_family") or "")),
                    "verifier_partner": ver_p["partner_id"],
                    "verifier_lineage": vendor_lineage_group(str(ver_p.get("vendor_family") or "")),
                    "initial_score": v0["score"],
                    "final_score": final_v["score"],
                    "repaired_by_cross_family": was_repaired,
                    "rounds_used": rounds_used,
                },
            })

        episodes.append({
            "seed_id": str(seed.get("id") or f"seed_{idx + 1}"),
            "title": str(seed.get("title") or ""),
            "generator_partner": gen_p["partner_id"],
            "verifier_partner": ver_p["partner_id"],
            "initial_score": v0["score"],
            "initial_verified": v0["verified"],
            "final_score": final_v["score"],
            "final_verified": final_v["verified"],
            "repair_delta": round(final_v["score"] - v0["score"], 2),
            "repaired_win": was_repaired,
            "rounds_used": rounds_used,
            "draft_optics": dict(draft_resp.get("optics") or {}),
            "critique_optics": critique_optics,
            "harvested": bool(final_v["verified"]),
        })

    # Write harvested JSONL dataset (compatible with Mixed-F16 LoRA Studio & validate_lora_jsonl)
    if out_jsonl is not None:
        ds_path = Path(out_jsonl).expanduser()
    else:
        ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        ds_path = get_lab_partners_data_dir() / "selfplay_datasets" / f"selfplay_{partner_a_id}_{partner_b_id}_{ts}.jsonl"
    ds_path.parent.mkdir(parents=True, exist_ok=True)
    with ds_path.open("w", encoding="utf-8") as fh:
        for row in harvested_rows:
            fh.write(json.dumps(row, ensure_ascii=True) + "\n")

    ds_validation = validate_lora_jsonl(ds_path) if harvested_rows else {
        "ok": False,
        "pair_count": 0,
        "dataset_sha384": "",
        "errors": ["No exemplars cleared the deterministic verification gate."],
    }

    wall_s = round(time.perf_counter() - t0, 2)
    out: dict[str, Any] = {
        "contract": SELFPLAY_CONTRACT,
        "timestamp_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "wall_s": wall_s,
        "partner_a": {"partner_id": pa["partner_id"], "name": pa["name"], "lineage": lin_a, "ollama_tag": _partner_tag(pa)},
        "partner_b": {"partner_id": pb["partner_id"], "name": pb["name"], "lineage": lin_b, "ollama_tag": _partner_tag(pb)},
        "gamma_id_independent": gamma_independent,
        "n_prompts": len(episodes),
        "harvested_count": len(harvested_rows),
        "first_pass_wins": first_pass_wins,
        "cross_family_repaired_wins": repaired_wins,
        "harvest_rate": round(len(harvested_rows) / max(1, len(episodes)), 4),
        "dataset_jsonl": str(ds_path),
        "dataset_validation": ds_validation,
        "episodes": episodes,
        "constitutional": constitutional_metadata(),
    }
    out["receipt_sha384"] = canonical_sha384(out)
    _emit(
        "done",
        f"Self-play complete: harvested {len(harvested_rows)}/{len(episodes)} verified exemplars "
        f"(repaired={repaired_wins}) -> {ds_path.name}",
        1.0,
    )
    return out
