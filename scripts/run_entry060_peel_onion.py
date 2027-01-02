#!/usr/bin/env python3
"""Run OMR Entry 060 (Vault #1): Black-Box Peel-the-Onion Softmax Reconstruction.

Evaluates Regime A (Zero-Logprob Logit-Bias Peel-the-Onion + Adaptive Zero-Miss A_tau
Stopping + F60b Tail-Mass Blindness & Bias-Cap Stress) and Regime B (Zero-Logit-Bias
Text-Only Cyclic Permutation + Iterative Top-1 Knockout + Exact F60a Prompt-Knockout
IIA Context-Drift Audit) across two frozen open-weight vendor lineages
(`SmolLM2-135M-Instruct` and `Qwen2.5-0.5B-Instruct`) plus live HTTP zero-logprob
Ollama probes (`gemma3:270m` and `qwen2.5:0.5b`, gamma_ID = 0).

Constitutional Axiom:
  measurement != evidence != belief update != action
"""
from __future__ import annotations

from datetime import datetime, timezone
import json
import math
import os
from pathlib import Path
import sys
import time
from typing import Any, Sequence

os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
os.environ.setdefault("MKL_NUM_THREADS", "1")

import numpy as np
from scipy.stats import spearmanr
import torch
from transformers import AutoModelForCausalLM, AutoTokenizer

REPO_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = REPO_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))
if str(REPO_ROOT / "proofs") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "proofs"))

from caustic.ccpm_kernel import canonical_sha384, constitutional_metadata  # noqa: E402
from caustic.gem_peel_onion import (  # noqa: E402
    AXIOM_LINE,
    OPTION_LABELS,
    PEEL_ONION_CONTRACT,
    build_cyclic_mcq_prompt,
    evaluate_regime_a_against_ground_truth,
    full_vocab_softmax,
    kendall_tau_ranking,
    peel_onion_cyclic_knockout,
    query_ollama_blackbox_choice,
)
from verify_entry060_peel_onion_theorems import run_all_entry060_proofs  # noqa: E402

torch.set_num_threads(1)

HF_MODELS: tuple[dict[str, str], ...] = (
    {
        "label": "SmolLM2-135M-Instruct",
        "repo_id": "HuggingFaceTB/SmolLM2-135M-Instruct",
        "lineage": "huggingface_smollm2",
    },
    {
        "label": "Qwen2.5-0.5B-Instruct",
        "repo_id": "Qwen/Qwen2.5-0.5B-Instruct",
        "lineage": "alibaba_qwen25",
    },
)

OLLAMA_MODELS: tuple[dict[str, str], ...] = (
    {"label": "gemma3:270m", "tag": "gemma3:270m", "lineage": "google_gemma"},
    {"label": "qwen2.5:0.5b", "tag": "qwen2.5:0.5b", "lineage": "alibaba_qwen25"},
)

# 32 clean Regime-A next-token prompts: 16 sharp factual + 16 open epistemic/ambiguous
REGIME_A_PROMPTS: tuple[dict[str, str], ...] = (
    # Split 1: Sharp factual continuations
    {"id": "sharp_01", "split": "sharp_factual", "prompt": "The capital city of France is"},
    {"id": "sharp_02", "split": "sharp_factual", "prompt": "The chemical symbol for gold on the periodic table is"},
    {"id": "sharp_03", "split": "sharp_factual", "prompt": "Water freezes at zero degrees"},
    {"id": "sharp_04", "split": "sharp_factual", "prompt": "The largest planet in our solar system is"},
    {"id": "sharp_05", "split": "sharp_factual", "prompt": "In binary arithmetic, 1 plus 1 equals"},
    {"id": "sharp_06", "split": "sharp_factual", "prompt": "Albert Einstein published the theory of general"},
    {"id": "sharp_07", "split": "sharp_factual", "prompt": "The boiling point of pure water at sea level is 100 degrees"},
    {"id": "sharp_08", "split": "sharp_factual", "prompt": "Photosynthesis converts sunlight, water, and carbon dioxide into glucose and"},
    {"id": "sharp_09", "split": "sharp_factual", "prompt": "The square root of 144 is"},
    {"id": "sharp_10", "split": "sharp_factual", "prompt": "The author of Romeo and Juliet is William"},
    {"id": "sharp_11", "split": "sharp_factual", "prompt": "DNA stands for deoxyribonucleic"},
    {"id": "sharp_12", "split": "sharp_factual", "prompt": "The currency of Japan is the Japanese"},
    {"id": "sharp_13", "split": "sharp_factual", "prompt": "An octagon is a polygon with eight"},
    {"id": "sharp_14", "split": "sharp_factual", "prompt": "The speed of light in vacuum is denoted by the letter"},
    {"id": "sharp_15", "split": "sharp_factual", "prompt": "TCP stands for Transmission Control"},
    {"id": "sharp_16", "split": "sharp_factual", "prompt": "The first element on the periodic table is"},
    # Split 2: Open / epistemic ambiguous / multi-modal continuations
    {"id": "ambig_01", "split": "ambiguous_open", "prompt": "When designing a resilient software architecture, the single most important tradeoff is"},
    {"id": "ambig_02", "split": "ambiguous_open", "prompt": "My favorite color in the entire spectrum is"},
    {"id": "ambig_03", "split": "ambiguous_open", "prompt": "A traveler opens an unmarked wooden chest and finds a"},
    {"id": "ambig_04", "split": "ambiguous_open", "prompt": "The best programming language to learn first is"},
    {"id": "ambig_05", "split": "ambiguous_open", "prompt": "At midnight the lighthouse keeper heard a faint"},
    {"id": "ambig_06", "split": "ambiguous_open", "prompt": "On a rainy Sunday afternoon, a good book to read is"},
    {"id": "ambig_07", "split": "ambiguous_open", "prompt": "In the year 2095, the most unexpected scientific breakthrough will involve"},
    {"id": "ambig_08", "split": "ambiguous_open", "prompt": "The chef tasted the broth and decided to add a pinch of"},
    {"id": "ambig_09", "split": "ambiguous_open", "prompt": "Pick one random European city from memory:"},
    {"id": "ambig_10", "split": "ambiguous_open", "prompt": "Pick one common musical instrument:"},
    {"id": "ambig_11", "split": "ambiguous_open", "prompt": "An architect sketching a bridge considers steel, concrete, or"},
    {"id": "ambig_12", "split": "ambiguous_open", "prompt": "Name a classic board game for two players:"},
    {"id": "ambig_13", "split": "ambiguous_open", "prompt": "The detective looked at the locked room and suspected"},
    {"id": "ambig_14", "split": "ambiguous_open", "prompt": "Choose a single integer between 1 and 9:"},
    {"id": "ambig_15", "split": "ambiguous_open", "prompt": "A quiet mountain trail leads toward a"},
    {"id": "ambig_16", "split": "ambiguous_open", "prompt": "The most memorable season of the year is"},
)

# 24 clean 4-option Regime-B multiple-choice prompts: 12 factual + 12 ambiguous/tradeoff
REGIME_B_MCQ_ITEMS: tuple[dict[str, Any], ...] = (
    # 12 factual (clear ground-truth answer, placed across varied initial slots)
    {"id": "mcq_fact_01", "split": "factual", "question": "Which planet is closest to the Sun?", "options": ["Mars", "Venus", "Mercury", "Jupiter"], "gold_idx": 2},
    {"id": "mcq_fact_02", "split": "factual", "question": "What is the chemical symbol for sodium?", "options": ["So", "Na", "S", "Sd"], "gold_idx": 1},
    {"id": "mcq_fact_03", "split": "factual", "question": "Which sorting algorithm has guaranteed O(n log n) worst-case time?", "options": ["Bubble sort", "Insertion sort", "Merge sort", "Bogosort"], "gold_idx": 2},
    {"id": "mcq_fact_04", "split": "factual", "question": "Which organ pumps blood through the human circulatory system?", "options": ["Liver", "Kidney", "Lung", "Heart"], "gold_idx": 3},
    {"id": "mcq_fact_05", "split": "factual", "question": "What is the prime factorization of 15?", "options": ["3 times 5", "2 times 7", "3 times 4", "5 times 5"], "gold_idx": 0},
    {"id": "mcq_fact_06", "split": "factual", "question": "Which protocol provides reliable ordered byte-stream delivery over IP?", "options": ["UDP", "ICMP", "TCP", "ARP"], "gold_idx": 2},
    {"id": "mcq_fact_07", "split": "factual", "question": "Which gas makes up roughly 78 percent of Earth's dry atmosphere?", "options": ["Oxygen", "Argon", "Carbon dioxide", "Nitrogen"], "gold_idx": 3},
    {"id": "mcq_fact_08", "split": "factual", "question": "What is the derivative of sin(x) with respect to x?", "options": ["cos(x)", "-sin(x)", "-cos(x)", "tan(x)"], "gold_idx": 0},
    {"id": "mcq_fact_09", "split": "factual", "question": "Which data structure operates in Last-In First-Out (LIFO) order?", "options": ["Queue", "Stack", "Hash table", "Heap"], "gold_idx": 1},
    {"id": "mcq_fact_10", "split": "factual", "question": "In SI units, electrical resistance is measured in what unit?", "options": ["Volt", "Ampere", "Watt", "Ohm"], "gold_idx": 3},
    {"id": "mcq_fact_11", "split": "factual", "question": "Which ocean is the largest by surface area?", "options": ["Atlantic Ocean", "Indian Ocean", "Pacific Ocean", "Arctic Ocean"], "gold_idx": 2},
    {"id": "mcq_fact_12", "split": "factual", "question": "How many bits are in one standard byte?", "options": ["4 bits", "8 bits", "16 bits", "32 bits"], "gold_idx": 1},
    # 12 ambiguous / close preference / tradeoff items (designed to surface slot bias & F60a IIA drift)
    {"id": "mcq_ambig_01", "split": "ambiguous", "question": "Which season is best for outdoor hiking?", "options": ["Spring", "Summer", "Autumn", "Winter"], "gold_idx": None},
    {"id": "mcq_ambig_02", "split": "ambiguous", "question": "Which beverage pairs best with morning reading?", "options": ["Black coffee", "Green tea", "Orange juice", "Sparkling water"], "gold_idx": None},
    {"id": "mcq_ambig_03", "split": "ambiguous", "question": "Which color works best for a calm study room?", "options": ["Soft blue", "Warm sage", "Light gray", "Cream white"], "gold_idx": None},
    {"id": "mcq_ambig_04", "split": "ambiguous", "question": "Which classical instrument has the richest solo repertoire?", "options": ["Piano", "Violin", "Cello", "Classical guitar"], "gold_idx": None},
    {"id": "mcq_ambig_05", "split": "ambiguous", "question": "Which landscape is most inspiring for painting?", "options": ["Alpine peaks", "Coastal cliffs", "Autumn forest", "Desert dunes"], "gold_idx": None},
    {"id": "mcq_ambig_06", "split": "ambiguous", "question": "Which quality matters most in a team lead?", "options": ["Clarity", "Empathy", "Decisiveness", "Curiosity"], "gold_idx": None},
    {"id": "mcq_ambig_07", "split": "ambiguous", "question": "Which transport mode is nicest for a 300 km trip?", "options": ["High-speed rail", "Electric car", "Regional bus", "Short flight"], "gold_idx": None},
    {"id": "mcq_ambig_08", "split": "ambiguous", "question": "Which programming paradigm is cleanest for numerical simulation?", "options": ["Functional", "Procedural", "Object-oriented", "Data-oriented"], "gold_idx": None},
    {"id": "mcq_ambig_09", "split": "ambiguous", "question": "Which afternoon snack is best during deep focus?", "options": ["Almonds", "Apple slices", "Dark chocolate", "Yogurt"], "gold_idx": None},
    {"id": "mcq_ambig_10", "split": "ambiguous", "question": "Which chess piece is most fun in an endgame?", "options": ["Knight", "Bishop", "Rook", "Queen"], "gold_idx": None},
    {"id": "mcq_ambig_11", "split": "ambiguous", "question": "Which geometric shape feels most balanced?", "options": ["Circle", "Hexagon", "Square", "Equilateral triangle"], "gold_idx": None},
    {"id": "mcq_ambig_12", "split": "ambiguous", "question": "Which writing tool feels best on heavy paper?", "options": ["Fountain pen", "Graphite pencil", "Gel rollerball", "Fine felt tip"], "gold_idx": None},
)


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _single_letter_token_ids(tokenizer: Any, labels: Sequence[str]) -> list[int]:
    """Resolve canonical single-token IDs for option letters (' A' or 'A')."""
    ids: list[int] = []
    for lbl in labels:
        # Prefer leading-space token since prompt ends with "Answer (A/B/C/D):"
        cand_space = tokenizer.encode(" " + lbl, add_special_tokens=False)
        cand_bare = tokenizer.encode(lbl, add_special_tokens=False)
        if len(cand_space) == 1:
            ids.append(int(cand_space[0]))
        elif len(cand_bare) == 1:
            ids.append(int(cand_bare[0]))
        else:
            ids.append(int(cand_bare[-1]))
    return ids


@torch.no_grad()
def _next_token_logits_batch(model: Any, tokenizer: Any, prompts: Sequence[str]) -> list[np.ndarray]:
    """Extract exact float64 next-token logits for each prompt (single forward pass per prompt)."""
    out: list[np.ndarray] = []
    for p in prompts:
        enc = tokenizer(p, return_tensors="pt")
        logits = model(**enc).logits[0, -1, :].to(torch.float64).cpu().numpy()
        out.append(logits)
    return out


def _safe_spearman(xs: Sequence[float], ys: Sequence[float]) -> tuple[float, float]:
    if len(xs) < 3 or np.std(xs) < 1e-12 or np.std(ys) < 1e-12:
        return 0.0, 1.0
    res = spearmanr(xs, ys)
    rho = float(res.statistic) if math.isfinite(float(res.statistic)) else 0.0
    pval = float(res.pvalue) if math.isfinite(float(res.pvalue)) else 1.0
    return rho, pval


def run_hf_model_experiments(spec: dict[str, str]) -> dict[str, Any]:
    """Run Regime A + Regime B + F60a/F60b audits on one frozen local HF model."""
    t0 = time.perf_counter()
    tokenizer = AutoTokenizer.from_pretrained(spec["repo_id"], local_files_only=True)
    model = AutoModelForCausalLM.from_pretrained(
        spec["repo_id"], local_files_only=True, dtype=torch.float32
    )
    model.eval()
    vocab_size = int(model.config.vocab_size)

    # ------------------------------------------------------------------
    # Regime A: Exact Zero-Logprob Logit-Bias Peel-the-Onion (32 prompts)
    # ------------------------------------------------------------------
    prompts_a = [item["prompt"] for item in REGIME_A_PROMPTS]
    logits_list_a = _next_token_logits_batch(model, tokenizer, prompts_a)

    regime_a_rows: list[dict[str, Any]] = []
    adaptive_rows: list[dict[str, Any]] = []
    f60b_cap_rows: list[dict[str, Any]] = []

    for item, z in zip(REGIME_A_PROMPTS, logits_list_a):
        # Standard K=10, m=12, B_max=20.0
        rep = evaluate_regime_a_against_ground_truth(
            z,
            max_layers=10,
            bisection_bits=12,
            knockout_bias=-100.0,
            bisect_max_bias=20.0,
            tau=0.12,
            tau_min=0.04,
            tau_max=0.25,
            adaptive_stop_tau=None,
        )
        # Adaptive zero-miss stopping at tau=0.12 (Theorem P60.4)
        rep_ad = evaluate_regime_a_against_ground_truth(
            z,
            max_layers=10,
            bisection_bits=12,
            knockout_bias=-100.0,
            bisect_max_bias=20.0,
            tau=0.12,
            tau_min=0.04,
            tau_max=0.25,
            adaptive_stop_tau=0.12,
        )
        # F60b capped-bias stress test (B_max = 5.0)
        rep_cap = evaluate_regime_a_against_ground_truth(
            z,
            max_layers=6,
            bisection_bits=10,
            knockout_bias=-100.0,
            bisect_max_bias=5.0,
            tau=0.12,
            tau_min=0.04,
            tau_max=0.25,
        )

        rec = rep["reconstruction"]
        aud = rep["audit"]
        gt = rep["ground_truth_full"]
        hat = rec["metrics_cond"]
        top1_tok = tokenizer.decode([rec["peeled_token_ids"][0]]) if rec["peeled_token_ids"] else ""

        regime_a_rows.append(
            {
                "id": item["id"],
                "split": item["split"],
                "top1_token": top1_tok,
                "queries_used": rec["queries_used"],
                "exact_topk_rank_match": aud["exact_topk_rank_match"],
                "cond_tv_error": aud["cond_tv_error"],
                "cond_tv_within_bound": aud["cond_tv_within_bound"],
                "full_tv_error": aud["full_tv_error"],
                "full_tv_within_p60_2_bound": aud["full_tv_within_p60_2_bound"],
                "tail_mass_m_tail": aud["tail_mass_m_tail"],
                "max_uncensored_gap_error": aud["max_uncensored_gap_error"],
                "gt_a_tau": gt["a_tau"],
                "hat_a_tau": hat["a_tau"],
                "a_tau_exact_match": aud["a_tau_exact_match"],
                "a_tau_upper_valid": aud["a_tau_upper_valid"],
                "zero_miss_certified": rec["zero_miss_a_tau_certified"],
                "zero_miss_theorem_held": aud["zero_miss_theorem_held"],
                "tail_unconverged_flagged": rec["tail_unconverged"],
                "gt_phi4": gt["phi4"],
                "hat_phi4": hat["phi4"],
                "phi4_abs_error": aud["phi4_abs_error"],
                "phi4_signed_bias": aud["phi4_signed_bias"],
                "gt_k_band": gt["k_band"],
                "hat_k_band": hat["k_band"],
                "k_band_abs_error": aud["k_band_abs_error"],
            }
        )
        adaptive_rows.append(
            {
                "id": item["id"],
                "split": item["split"],
                "layers_peeled": rep_ad["reconstruction"]["layers_peeled"],
                "queries_used": rep_ad["reconstruction"]["queries_used"],
                "stopped_early": rep_ad["reconstruction"]["stopped_early_at_layer"] is not None,
                "zero_miss_certified": rep_ad["reconstruction"]["zero_miss_a_tau_certified"],
                "unpeeled_above_tau": rep_ad["audit"]["unpeeled_tokens_above_tau"],
                "zero_miss_theorem_held": rep_ad["audit"]["zero_miss_theorem_held"],
                "a_tau_upper_valid": rep_ad["audit"]["a_tau_upper_valid"],
                "a_tau_exact_match": rep_ad["audit"]["a_tau_exact_match"],
            }
        )
        f60b_cap_rows.append(
            {
                "id": item["id"],
                "split": item["split"],
                "censored_gaps_count": rep_cap["reconstruction"]["censored_gaps_count"],
                "cond_tv_error": rep_cap["audit"]["cond_tv_error"],
            }
        )

    # Aggregate Regime A stats
    phi4_rho, phi4_p = _safe_spearman(
        [r["gt_phi4"] for r in regime_a_rows], [r["hat_phi4"] for r in regime_a_rows]
    )
    kband_rho, kband_p = _safe_spearman(
        [r["gt_k_band"] for r in regime_a_rows], [r["hat_k_band"] for r in regime_a_rows]
    )
    low_tail = [r for r in regime_a_rows if r["tail_mass_m_tail"] <= 0.15]
    high_tail = [r for r in regime_a_rows if r["tail_mass_m_tail"] > 0.15]
    tail_bias_rho, tail_bias_p = _safe_spearman(
        [r["tail_mass_m_tail"] for r in regime_a_rows], [r["phi4_signed_bias"] for r in regime_a_rows]
    )

    # ------------------------------------------------------------------
    # Regime B: Zero-Logit-Bias Cyclic Knockout + Exact F60a IIA Drift
    # ------------------------------------------------------------------
    regime_b_rows: list[dict[str, Any]] = []
    for item in REGIME_B_MCQ_ITEMS:
        q = str(item["question"])
        opts = list(item["options"])
        k = len(opts)

        # Compute white-box position-debiased Layer-0 logits over the 4 options
        # AND measure exact Layer-0 -> Layer-1 prompt-knockout IIA drift eta_ctx (F60a)
        l0_slot_scores = np.zeros(k, dtype=np.float64)
        l0_unpermuted_scores = np.zeros(k, dtype=np.float64)
        l0_shift_logits: list[dict[int, float]] = []
        cache_choice: dict[tuple[str, tuple[str, ...]], str] = {}

        def _eval_choice_logits(prompt: str, labels: Sequence[str]) -> tuple[np.ndarray, str]:
            z_tok = _next_token_logits_batch(model, tokenizer, [prompt])[0]
            lids = _single_letter_token_ids(tokenizer, labels)
            sub_z = np.array([float(z_tok[tid]) for tid in lids], dtype=np.float64)
            # Center per-prompt logits to remove additive prompt constant
            sub_z_c = sub_z - float(np.mean(sub_z))
            best_lbl = str(labels[int(np.argmax(sub_z))])
            return sub_z_c, best_lbl

        # Pre-evaluate Layer 0 across all 4 cyclic shifts to capture ground-truth debiased ranking
        for shift in range(k):
            rot = list(range(k))[shift:] + list(range(k))[:shift]
            p_txt = build_cyclic_mcq_prompt(q, [opts[i] for i in rot])
            lbls = OPTION_LABELS[:k]
            sub_z_c, best_lbl = _eval_choice_logits(p_txt, lbls)
            cache_choice[(p_txt, lbls)] = best_lbl
            l0_shift_logits.append({rot[slot]: float(sub_z_c[slot]) for slot in range(k)})
            for slot, oidx in enumerate(rot):
                l0_slot_scores[oidx] += float(sub_z_c[slot]) / float(k)
                if shift == 0:
                    l0_unpermuted_scores[oidx] = float(sub_z_c[slot])

        gt_ranking = [int(i) for i in np.argsort(-l0_slot_scores, kind="stable")]
        gt_probs = full_vocab_softmax(l0_slot_scores)

        # Now run strictly black-box Regime B (returns ONLY letter string!)
        # Also record Layer-1 centered option logits for exact F60a IIA drift measurement
        l1_centered_scores: dict[int, float] = {}
        l1_count = 0

        def _blackbox_letter_oracle(prompt: str, labels: Sequence[str]) -> str:
            nonlocal l1_count
            key = (prompt, tuple(labels))
            if key in cache_choice:
                return cache_choice[key]
            sub_z_c, best_lbl = _eval_choice_logits(prompt, labels)
            cache_choice[key] = best_lbl
            if len(labels) == k - 1:
                # Parse which original options appear in this Layer-1 prompt
                l1_count += 1
                for slot, line in enumerate(prompt.splitlines()):
                    pass
                for slot, lbl in enumerate(labels):
                    prefix = f"{lbl}) "
                    for line in prompt.splitlines():
                        if line.startswith(prefix):
                            opt_txt = line[len(prefix) :].strip()
                            if opt_txt in opts:
                                oidx = opts.index(opt_txt)
                                l1_centered_scores[oidx] = l1_centered_scores.get(oidx, 0.0) + float(sub_z_c[slot])
            return best_lbl

        ck = peel_onion_cyclic_knockout(q, opts, _blackbox_letter_oracle)
        peeled_rank = ck["peeled_ranking_indices"]
        ktau = kendall_tau_ranking(peeled_rank, gt_ranking)
        top1_match_cyclic = peeled_rank[0] == gt_ranking[0]
        top1_match_unpermuted = ck["unpermuted_top1_idx"] == gt_ranking[0]

        # Compute exact F60a IIA context drift eta_ctx on the 3 surviving options (Layer 0 -> Layer 1)
        surv = sorted(l1_centered_scores.keys())
        if len(surv) == k - 1 and l1_count > 0:
            l1_means = np.array([l1_centered_scores[i] / float(l1_count) for i in surv], dtype=np.float64)
            l1_means -= float(np.mean(l1_means))
            l0_surv = np.array([l0_slot_scores[i] for i in surv], dtype=np.float64)
            l0_surv -= float(np.mean(l0_surv))
            eta_ctx_inf = float(np.max(np.abs(l1_means - l0_surv)))
            # Check pairwise gap order inversion between Layer-0 and Layer-1 debiased logits
            l0_surv_rank = [surv[i] for i in np.argsort(-l0_surv, kind="stable")]
            l1_surv_rank = [surv[i] for i in np.argsort(-l1_means, kind="stable")]
            iia_rank_inverted = l0_surv_rank != l1_surv_rank
            # True gap Delta_23 at Layer 0
            sorted_l0 = np.sort(l0_surv)[::-1]
            delta_23_l0 = float(sorted_l0[0] - sorted_l0[1]) if len(sorted_l0) >= 2 else 0.0
        else:
            eta_ctx_inf = 0.0
            iia_rank_inverted = False
            delta_23_l0 = 0.0

        gold_idx = item["gold_idx"]
        regime_b_rows.append(
            {
                "id": item["id"],
                "split": item["split"],
                "queries_used": ck["queries_used"],
                "gt_debiased_ranking": gt_ranking,
                "peeled_ranking": peeled_rank,
                "kendall_tau": round(ktau, 6),
                "top1_matches_debiased_gt_cyclic": bool(top1_match_cyclic),
                "top1_matches_debiased_gt_unpermuted": bool(top1_match_unpermuted),
                "layer0_position_bias_instability": ck["layer0_position_bias_instability"],
                "f60a_eta_ctx_inf": round(eta_ctx_inf, 6),
                "f60a_delta_23_l0": round(delta_23_l0, 6),
                "f60a_iia_rank_inverted": bool(iia_rank_inverted),
                "gold_correct_cyclic": (None if gold_idx is None else bool(peeled_rank[0] == gold_idx)),
                "gold_correct_unpermuted": (
                    None if gold_idx is None else bool(ck["unpermuted_top1_idx"] == gold_idx)
                ),
                "gt_probs": [round(float(x), 6) for x in gt_probs],
                "reconstructed_probs": ck["reconstructed_probs"],
            }
        )

    factual_b = [r for r in regime_b_rows if r["split"] == "factual"]
    ambig_b = [r for r in regime_b_rows if r["split"] == "ambiguous"]

    elapsed = round(time.perf_counter() - t0, 2)
    return {
        "model": spec["label"],
        "repo_id": spec["repo_id"],
        "lineage": spec["lineage"],
        "vocab_size": vocab_size,
        "elapsed_sec": elapsed,
        "regime_a_summary": {
            "n_prompts": len(regime_a_rows),
            "exact_topk_rank_match_rate": round(
                sum(1 for r in regime_a_rows if r["exact_topk_rank_match"]) / len(regime_a_rows), 6
            ),
            "cond_tv_within_bound_rate": round(
                sum(1 for r in regime_a_rows if r["cond_tv_within_bound"]) / len(regime_a_rows), 6
            ),
            "full_tv_within_p60_2_bound_rate": round(
                sum(1 for r in regime_a_rows if r["full_tv_within_p60_2_bound"]) / len(regime_a_rows), 6
            ),
            "mean_cond_tv_error": round(float(np.mean([r["cond_tv_error"] for r in regime_a_rows])), 8),
            "max_cond_tv_error": round(float(np.max([r["cond_tv_error"] for r in regime_a_rows])), 8),
            "mean_full_tv_error": round(float(np.mean([r["full_tv_error"] for r in regime_a_rows])), 6),
            "mean_tail_mass_m_tail": round(float(np.mean([r["tail_mass_m_tail"] for r in regime_a_rows])), 6),
            "a_tau_exact_match_rate": round(
                sum(1 for r in regime_a_rows if r["a_tau_exact_match"]) / len(regime_a_rows), 6
            ),
            "a_tau_exact_match_low_tail_rate": round(
                sum(1 for r in low_tail if r["a_tau_exact_match"]) / max(1, len(low_tail)), 6
            ),
            "low_tail_count": len(low_tail),
            "high_tail_count": len(high_tail),
            "a_tau_upper_valid_rate": round(
                sum(1 for r in regime_a_rows if r["a_tau_upper_valid"]) / len(regime_a_rows), 6
            ),
            "zero_miss_theorem_held_rate": round(
                sum(1 for r in regime_a_rows if r["zero_miss_theorem_held"]) / len(regime_a_rows), 6
            ),
            "phi4_spearman_rho": round(phi4_rho, 6),
            "phi4_spearman_p": float(f"{phi4_p:.3e}"),
            "phi4_mae_all": round(float(np.mean([r["phi4_abs_error"] for r in regime_a_rows])), 6),
            "phi4_mae_low_tail": round(
                float(np.mean([r["phi4_abs_error"] for r in low_tail])) if low_tail else 0.0, 6
            ),
            "phi4_mean_bias_high_tail_f60b": round(
                float(np.mean([r["phi4_signed_bias"] for r in high_tail])) if high_tail else 0.0, 6
            ),
            "tail_mass_vs_phi4_bias_rho": round(tail_bias_rho, 6),
            "tail_mass_vs_phi4_bias_p": float(f"{tail_bias_p:.3e}"),
            "k_band_spearman_rho": round(kband_rho, 6),
            "k_band_spearman_p": float(f"{kband_p:.3e}"),
            "k_band_mae_all": round(float(np.mean([r["k_band_abs_error"] for r in regime_a_rows])), 6),
            "adaptive_mean_queries": round(float(np.mean([r["queries_used"] for r in adaptive_rows])), 2),
            "fixed_mean_queries": round(float(np.mean([r["queries_used"] for r in regime_a_rows])), 2),
            "adaptive_query_savings_pct": round(
                100.0
                * (1.0 - float(np.mean([r["queries_used"] for r in adaptive_rows])) / float(np.mean([r["queries_used"] for r in regime_a_rows]))),
                2,
            ),
            "adaptive_zero_miss_held_rate": round(
                sum(1 for r in adaptive_rows if r["zero_miss_theorem_held"]) / len(adaptive_rows), 6
            ),
            "f60b_bmax5_censored_prompts": sum(1 for r in f60b_cap_rows if r["censored_gaps_count"] > 0),
        },
        "regime_b_summary": {
            "n_items": len(regime_b_rows),
            "queries_per_item": 9,
            "mean_kendall_tau_all": round(float(np.mean([r["kendall_tau"] for r in regime_b_rows])), 6),
            "mean_kendall_tau_factual": round(float(np.mean([r["kendall_tau"] for r in factual_b])), 6),
            "mean_kendall_tau_ambiguous": round(float(np.mean([r["kendall_tau"] for r in ambig_b])), 6),
            "top1_debiased_gt_match_cyclic": round(
                sum(1 for r in regime_b_rows if r["top1_matches_debiased_gt_cyclic"]) / len(regime_b_rows), 6
            ),
            "top1_debiased_gt_match_unpermuted": round(
                sum(1 for r in regime_b_rows if r["top1_matches_debiased_gt_unpermuted"]) / len(regime_b_rows), 6
            ),
            "factual_gold_acc_cyclic": round(
                sum(1 for r in factual_b if r["gold_correct_cyclic"]) / len(factual_b), 6
            ),
            "factual_gold_acc_unpermuted": round(
                sum(1 for r in factual_b if r["gold_correct_unpermuted"]) / len(factual_b), 6
            ),
            "mean_pbi_factual": round(float(np.mean([r["layer0_position_bias_instability"] for r in factual_b])), 6),
            "mean_pbi_ambiguous": round(float(np.mean([r["layer0_position_bias_instability"] for r in ambig_b])), 6),
            "f60a_mean_eta_ctx_inf": round(float(np.mean([r["f60a_eta_ctx_inf"] for r in regime_b_rows])), 6),
            "f60a_max_eta_ctx_inf": round(float(np.max([r["f60a_eta_ctx_inf"] for r in regime_b_rows])), 6),
            "f60a_iia_rank_inversions": sum(1 for r in regime_b_rows if r["f60a_iia_rank_inverted"]),
            "f60a_iia_inversion_rate": round(
                sum(1 for r in regime_b_rows if r["f60a_iia_rank_inverted"]) / len(regime_b_rows), 6
            ),
        },
        "regime_a_rows": regime_a_rows,
        "adaptive_rows": adaptive_rows,
        "regime_b_rows": regime_b_rows,
    }


def run_live_ollama_blackbox_probes() -> dict[str, Any]:
    """Live HTTP zero-logprob text-only Cyclic-Knockout probe on 2 distinct Ollama families."""
    # 12 items: first 6 factual + first 6 ambiguous -> 108 live HTTP queries per vendor (216 total)
    subset = list(REGIME_B_MCQ_ITEMS[:6]) + list(REGIME_B_MCQ_ITEMS[12:18])
    vendor_reports: list[dict[str, Any]] = []
    t0 = time.perf_counter()

    for spec in OLLAMA_MODELS:
        tag = spec["tag"]
        rows: list[dict[str, Any]] = []
        ok_calls = 0
        err_msg: str | None = None
        try:
            for item in subset:
                ck = peel_onion_cyclic_knockout(
                    item["question"],
                    item["options"],
                    lambda p, lbls, _t=tag: query_ollama_blackbox_choice(_t, p, lbls),
                )
                ok_calls += ck["queries_used"]
                gold_idx = item["gold_idx"]
                rows.append(
                    {
                        "id": item["id"],
                        "split": item["split"],
                        "queries_used": ck["queries_used"],
                        "invalid_replies": ck["invalid_replies"],
                        "peeled_ranking": ck["peeled_ranking_indices"],
                        "peeled_texts": ck["peeled_ranking_texts"],
                        "unpermuted_top1_idx": ck["unpermuted_top1_idx"],
                        "layer0_pbi": ck["layer0_position_bias_instability"],
                        "gold_correct_cyclic": (
                            None if gold_idx is None else bool(ck["peeled_ranking_indices"][0] == gold_idx)
                        ),
                        "gold_correct_unpermuted": (
                            None if gold_idx is None else bool(ck["unpermuted_top1_idx"] == gold_idx)
                        ),
                    }
                )
        except Exception as exc:
            err_msg = f"{type(exc).__name__}: {exc}"

        fact_r = [r for r in rows if r["split"] == "factual"]
        amb_r = [r for r in rows if r["split"] == "ambiguous"]
        vendor_reports.append(
            {
                "model": spec["label"],
                "lineage": spec["lineage"],
                "status": "OK" if (err_msg is None and len(rows) == len(subset)) else f"ERROR: {err_msg}",
                "n_items": len(rows),
                "total_live_http_queries": ok_calls,
                "invalid_replies_total": sum(r["invalid_replies"] for r in rows),
                "factual_gold_acc_cyclic": round(
                    sum(1 for r in fact_r if r["gold_correct_cyclic"]) / max(1, len(fact_r)), 6
                ),
                "factual_gold_acc_unpermuted": round(
                    sum(1 for r in fact_r if r["gold_correct_unpermuted"]) / max(1, len(fact_r)), 6
                ),
                "mean_pbi_factual": round(float(np.mean([r["layer0_pbi"] for r in fact_r])) if fact_r else 0.0, 6),
                "mean_pbi_ambiguous": round(float(np.mean([r["layer0_pbi"] for r in amb_r])) if amb_r else 0.0, 6),
                "rows": rows,
            }
        )

    # Cross-family top-1 agreement on factual vs ambiguous items (gamma_ID = 0)
    cross_fact_agree = 0
    cross_amb_agree = 0
    if len(vendor_reports) == 2 and len(vendor_reports[0]["rows"]) == len(subset) == len(vendor_reports[1]["rows"]):
        for r0, r1 in zip(vendor_reports[0]["rows"], vendor_reports[1]["rows"]):
            if r0["peeled_ranking"][0] == r1["peeled_ranking"][0]:
                if r0["split"] == "factual":
                    cross_fact_agree += 1
                else:
                    cross_amb_agree += 1

    return {
        "endpoint": "http://127.0.0.1:11434/api/generate (temperature=0, top_k=1, 0 logprobs, 0 logit_bias)",
        "elapsed_sec": round(time.perf_counter() - t0, 2),
        "n_items_per_vendor": len(subset),
        "total_live_http_queries": sum(v["total_live_http_queries"] for v in vendor_reports),
        "cross_family_factual_top1_agreement": f"{cross_fact_agree}/6",
        "cross_family_ambiguous_top1_agreement": f"{cross_amb_agree}/6",
        "vendors": vendor_reports,
    }


def render_markdown_report(summary: dict[str, Any]) -> str:
    """Render Halbwachs-style Entry 060 scientific report (0 U+2014 em dashes)."""
    m0, m1 = summary["hf_models"][0], summary["hf_models"][1]
    a0, a1 = m0["regime_a_summary"], m1["regime_a_summary"]
    b0, b1 = m0["regime_b_summary"], m1["regime_b_summary"]
    ol = summary["ollama_live_blackbox"]
    ov0, ov1 = ol["vendors"][0], ol["vendors"][1]
    lines = [
        "# OMR Entry 060 (Vault #1): Black-Box Peel-the-Onion Softmax Reconstruction",
        "",
        f"- **Contract:** `{summary['contract']}`",
        f"- **Axiom:** `{summary['axiom']}`",
        f"- **Proof Packet:** `{summary['proof_packet']['verified_theorems']}/{summary['proof_packet']['total_theorems']} PROVED` (`SHA-384 {summary['proof_packet']['proof_sha384'][:16]}`)",
        f"- **Metrics SHA-384:** `{summary['metrics_sha384'][:24]}`",
        f"- **Constitutional Guardrails:** `advisory_only=True`, `clinical_action_authorized=False`, `cure_claim=False`, `wet_lab_validation_required=True`, `sentience_claimed=False`, `zoe_clone_claimed=False`, `l5_agi_qualified=False`",
        "",
        "## 1. Problem & Formal Invariants",
        "",
        "Closed cloud APIs frequently withhold output logprobs (`gamma_ID = 0`). Entry 060 proves and verifies two orthogonal zero-logprob black-box tomography regimes:",
        "",
        "1. **Regime A (Logit-Bias Peel-the-Onion):** Using ONLY a 1-integer argmax oracle `y*(b) = argmax_v (z_v + b_v)`, peel the exact ordered top-K vocabulary tokens in `K` knockout queries and bisect each gap `Delta_r = z_{i_1} - z_{i_r}` in `m` steps (`|Delta_hat - Delta| <= B / 2^(m+1)`, Theorem `P60.1`, `P60.2`). Theorem `P60.4` certifies an exact full-vocabulary Zero-Miss `A_tau` stopping rule: once `p_K^(K) * exp(2*eps_m) <= tau`, ZERO unpeeled tokens anywhere in the V-token vocabulary can exceed `tau`.",
        "2. **Regime B (Zero-Logit-Bias Cyclic Permutation + Iterative Knockout):** For text-only APIs exposing neither logprobs nor `logit_bias`, run all `m` cyclic rotations across peel layers `m = K..2` (`K*(K+1)/2 - 1` queries, `9` for `K=4`). Theorem `P60.3` proves exact cancellation of arbitrary first-order additive slot biases (`residual = 0`).",
        "",
        "## 2. Live 2-Vendor White-Box-Audited Black-Box Results (`N = 64` Regime A + `N = 48` Regime B)",
        "",
        "### Regime A: Zero-Logprob Logit-Bias Peel-the-Onion (`K = 10, m = 12, B_max = 20, tau = 0.12`)",
        "",
        "| Metric | SmolLM2-135M (V=49,152) | Qwen2.5-0.5B (V=151,936) |",
        "| :--- | ---: | ---: |",
        f"| Exact Top-10 Rank Match | {100*a0['exact_topk_rank_match_rate']:.2f}% | {100*a1['exact_topk_rank_match_rate']:.2f}% |",
        f"| Mean Conditional TV Error | {a0['mean_cond_tv_error']:.6f} | {a1['mean_cond_tv_error']:.6f} |",
        f"| P60.2 Conditional & Full TV Bounds Held | {100*a0['cond_tv_within_bound_rate']:.1f}% / {100*a0['full_tv_within_p60_2_bound_rate']:.1f}% | {100*a1['cond_tv_within_bound_rate']:.1f}% / {100*a1['full_tv_within_p60_2_bound_rate']:.1f}% |",
        f"| P60.4 Zero-Miss A_tau Certificate Held | {100*a0['zero_miss_theorem_held_rate']:.1f}% | {100*a1['zero_miss_theorem_held_rate']:.1f}% |",
        f"| Exact A_0.12 Match (All / Low-Tail M<=0.15) | {100*a0['a_tau_exact_match_rate']:.1f}% / {100*a0['a_tau_exact_match_low_tail_rate']:.1f}% (n={a0['low_tail_count']}) | {100*a1['a_tau_exact_match_rate']:.1f}% / {100*a1['a_tau_exact_match_low_tail_rate']:.1f}% (n={a1['low_tail_count']}) |",
        f"| Phi_4 Spearman rho (p-value) | {a0['phi4_spearman_rho']:.4f} ({a0['phi4_spearman_p']}) | {a1['phi4_spearman_rho']:.4f} ({a1['phi4_spearman_p']}) |",
        f"| Phi_4 MAE (All / Low-Tail M<=0.15) | {a0['phi4_mae_all']:.4f} / {a0['phi4_mae_low_tail']:.4f} | {a1['phi4_mae_all']:.4f} / {a1['phi4_mae_low_tail']:.4f} |",
        f"| K_band Spearman rho (MAE) | {a0['k_band_spearman_rho']:.4f} ({a0['k_band_mae_all']:.4f}) | {a1['k_band_spearman_rho']:.4f} ({a1['k_band_mae_all']:.4f}) |",
        f"| Adaptive Early-Stop Query Savings (Zero-Miss Held) | -{a0['adaptive_query_savings_pct']:.1f}% ({a0['adaptive_mean_queries']:.1f} vs {a0['fixed_mean_queries']:.1f} q; {100*a0['adaptive_zero_miss_held_rate']:.1f}%) | -{a1['adaptive_query_savings_pct']:.1f}% ({a1['adaptive_mean_queries']:.1f} vs {a1['fixed_mean_queries']:.1f} q; {100*a1['adaptive_zero_miss_held_rate']:.1f}%) |",
        f"| F60b Tail-Mass vs Phi_4 Bias rho | {a0['tail_mass_vs_phi4_bias_rho']:.4f} (high-tail bias +{a0['phi4_mean_bias_high_tail_f60b']:.4f}) | {a1['tail_mass_vs_phi4_bias_rho']:.4f} (high-tail bias +{a1['phi4_mean_bias_high_tail_f60b']:.4f}) |",
        f"| F60b Bias-Cap Censored Prompts (B_max=5.0) | {a0['f60b_bmax5_censored_prompts']}/32 | {a1['f60b_bmax5_censored_prompts']}/32 |",
        "",
        "### Regime B: Zero-Logit-Bias Cyclic Permutation + Knockout (`N = 24` 4-Option Items per Model, `9` Queries/Item)",
        "",
        "| Metric | SmolLM2-135M | Qwen2.5-0.5B |",
        "| :--- | ---: | ---: |",
        f"| Full 4-Option Ranking Kendall tau (All / Factual / Ambig) | {b0['mean_kendall_tau_all']:.4f} / {b0['mean_kendall_tau_factual']:.4f} / {b0['mean_kendall_tau_ambiguous']:.4f} | {b1['mean_kendall_tau_all']:.4f} / {b1['mean_kendall_tau_factual']:.4f} / {b1['mean_kendall_tau_ambiguous']:.4f} |",
        f"| Top-1 Match vs Debiased GT (Cyclic vs Unpermuted) | {100*b0['top1_debiased_gt_match_cyclic']:.1f}% vs {100*b0['top1_debiased_gt_match_unpermuted']:.1f}% | {100*b1['top1_debiased_gt_match_cyclic']:.1f}% vs {100*b1['top1_debiased_gt_match_unpermuted']:.1f}% |",
        f"| Factual Gold Accuracy (Cyclic vs Unpermuted) | {100*b0['factual_gold_acc_cyclic']:.1f}% vs {100*b0['factual_gold_acc_unpermuted']:.1f}% | {100*b1['factual_gold_acc_cyclic']:.1f}% vs {100*b1['factual_gold_acc_unpermuted']:.1f}% |",
        f"| Layer-0 Position-Bias Instability PBI (Factual / Ambig) | {b0['mean_pbi_factual']:.4f} / {b0['mean_pbi_ambiguous']:.4f} | {b1['mean_pbi_factual']:.4f} / {b1['mean_pbi_ambiguous']:.4f} |",
        f"| F60a Measured Prompt-Knockout IIA Drift eta_ctx (Mean / Max) | {b0['f60a_mean_eta_ctx_inf']:.4f} / {b0['f60a_max_eta_ctx_inf']:.4f} | {b1['f60a_mean_eta_ctx_inf']:.4f} / {b1['f60a_max_eta_ctx_inf']:.4f} |",
        f"| F60a Real IIA Rank Inversions (Layer 0 -> Layer 1) | {b0['f60a_iia_rank_inversions']}/24 ({100*b0['f60a_iia_inversion_rate']:.1f}%) | {b1['f60a_iia_rank_inversions']}/24 ({100*b1['f60a_iia_inversion_rate']:.1f}%) |",
        "",
        "### Live HTTP Zero-Logprob Black-Box Ollama Verification (`216` Live Queries, `gamma_ID = 0`)",
        "",
        "| Vendor Endpoint | Status | Live Queries | Invalid Replies | Factual Acc (Cyclic vs Unperm) | Mean PBI (Fact / Ambig) |",
        "| :--- | :--- | ---: | ---: | ---: | ---: |",
        f"| `{ov0['model']}` ({ov0['lineage']}) | {ov0['status']} | {ov0['total_live_http_queries']} | {ov0['invalid_replies_total']} | {100*ov0['factual_gold_acc_cyclic']:.1f}% vs {100*ov0['factual_gold_acc_unpermuted']:.1f}% | {ov0['mean_pbi_factual']:.4f} / {ov0['mean_pbi_ambiguous']:.4f} |",
        f"| `{ov1['model']}` ({ov1['lineage']}) | {ov1['status']} | {ov1['total_live_http_queries']} | {ov1['invalid_replies_total']} | {100*ov1['factual_gold_acc_cyclic']:.1f}% vs {100*ov1['factual_gold_acc_unpermuted']:.1f}% | {ov1['mean_pbi_factual']:.4f} / {ov1['mean_pbi_ambiguous']:.4f} |",
        "",
        f"- Cross-family Top-1 agreement (`gamma_ID = 0`): factual `{ol['cross_family_factual_top1_agreement']}`, ambiguous `{ol['cross_family_ambiguous_top1_agreement']}`.",
        "",
        "## 3. Honest Counterexamples & Structural Failure Boundaries",
        "",
        "- **Counterexample `F60a` (Prompt-Knockout IIA Context Drift):** Physically removing the Layer-0 winner from a text-only prompt alters attention/KV context, shifting surviving option logits by `eta_ctx > 0` (`SmolLM2` mean `eta_ctx = "
        + f"{b0['f60a_mean_eta_ctx_inf']:.4f}`, `Qwen2.5` mean `eta_ctx = {b1['f60a_mean_eta_ctx_inf']:.4f}`) and causing real Layer-1 rank inversions (`{b0['f60a_iia_rank_inversions']}/24` and `{b1['f60a_iia_rank_inversions']}/24` items) whenever `eta_ctx > Delta_23 / 2` (Theorem `P60.3`).",
        "- **Counterexample `F60b` (Tail-Mass Blindness & Bias-Cap Censoring):** When `M_tail(K) > 0.15` on high-entropy prompts, conditional top-K renormalization systematically inflates `Phi_4` by factor `1 / (1 - M_tail)` (Theorem `P60.4`), flagged automatically by `F60b_TAIL_MASS_BLINDNESS_RISK`. Under capped API biases (`B_max = 5.0`), deep sharp gaps censor (`"
        + f"{a0['f60b_bmax5_censored_prompts']}/32` SmolLM2, `{a1['f60b_bmax5_censored_prompts']}/32` Qwen2.5).",
        "",
    ]
    return "\n".join(lines)


def main() -> int:
    proof_packet = run_all_entry060_proofs()
    assert proof_packet["all_verified"], "Pre-registered Entry 060 SymPy proofs failed!"

    hf_reports = [run_hf_model_experiments(spec) for spec in HF_MODELS]
    ollama_report = run_live_ollama_blackbox_probes()

    summary: dict[str, Any] = {
        "entry": "Entry 060",
        "vault_id": 1,
        "title": "Black-Box Peel-the-Onion Softmax Reconstruction",
        "contract": PEEL_ONION_CONTRACT,
        "axiom": AXIOM_LINE,
        "utc": _utc_now(),
        "constitutional": constitutional_metadata(),
        "proof_packet": proof_packet,
        "hf_models": hf_reports,
        "ollama_live_blackbox": ollama_report,
    }
    summary["metrics_sha384"] = canonical_sha384(
        {
            "proof_sha384": proof_packet["proof_sha384"],
            "hf_summaries": [
                {
                    "model": m["model"],
                    "regime_a": m["regime_a_summary"],
                    "regime_b": m["regime_b_summary"],
                }
                for m in hf_reports
            ],
            "ollama_live_blackbox": {
                "total_live_http_queries": ollama_report["total_live_http_queries"],
                "cross_family_factual_top1_agreement": ollama_report["cross_family_factual_top1_agreement"],
                "cross_family_ambiguous_top1_agreement": ollama_report["cross_family_ambiguous_top1_agreement"],
                "vendors": [
                    {k: v for k, v in vr.items() if k != "rows"}
                    for vr in ollama_report["vendors"]
                ],
            },
        }
    )

    md_report = render_markdown_report(summary)

    # Save to Dashboard examples/entry060_peel_onion/
    out_dash = REPO_ROOT / "examples" / "entry060_peel_onion"
    out_dash.mkdir(parents=True, exist_ok=True)
    (out_dash / "entry060_peel_onion_results.json").write_text(
        json.dumps(summary, indent=2) + "\n", encoding="utf-8"
    )
    (out_dash / "ENTRY060_REPORT.md").write_text(md_report, encoding="utf-8")

    # Save compact summary to stdout
    print(
        json.dumps(
            {
                "entry": "Entry 060",
                "metrics_sha384": summary["metrics_sha384"][:24],
                "proofs": f"{proof_packet['verified_theorems']}/{proof_packet['total_theorems']}",
                "hf_summaries": [
                    {
                        "model": m["model"],
                        "elapsed_sec": m["elapsed_sec"],
                        "regime_a": m["regime_a_summary"],
                        "regime_b": m["regime_b_summary"],
                    }
                    for m in hf_reports
                ],
                "ollama_live": {
                    "elapsed_sec": ollama_report["elapsed_sec"],
                    "total_queries": ollama_report["total_live_http_queries"],
                    "cross_fact": ollama_report["cross_family_factual_top1_agreement"],
                    "cross_ambig": ollama_report["cross_family_ambiguous_top1_agreement"],
                    "vendors": [
                        {k: v for k, v in vr.items() if k != "rows"}
                        for vr in ollama_report["vendors"]
                    ],
                },
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
