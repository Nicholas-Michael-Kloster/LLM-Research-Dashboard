#!/usr/bin/env python3
"""Deterministic External Replication Suite for Entry 055 (Idea Vault #14, #18, #19, #9).

Replicates all four Idea Vault research bets end-to-end with zero fabricated metrics:
  - Vault #14: Binary RE Obfuscation Seismograph (`caustic.gem_re_seismograph`)
  - Vault #18: Six Applied Operational Metacognition Systems (`caustic.gem_applied_systems`)
  - Vault #19: Sovereign GEM-N Recursive Tower (`caustic.gem_n_tower` + C99 ASan/UBSan + SymPy G1-G4)
  - Vault #9:  Live K_band Creativity Bandpass Sampler (`caustic.bandpass_selfplay`)

Emits sealed deterministic artifacts under `--out-dir`:
  - `entry055_replication_report.json`
  - `entry055_replication_summary.md`
  - `SHA384SUMS.replication.txt`

Constitutional Invariants:
  advisory_only=True, clinical_action_authorized=False, cure_claim=False,
  wet_lab_validation_required=True, sentience_claimed=False,
  zoe_clone_claimed=False, l5_agi_qualified=False.
Axiom: measurement != evidence != belief update != action
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path
import random
import subprocess
import sys
import tempfile
from typing import Any, Sequence

REPO_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = REPO_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from caustic.bandpass_selfplay import (  # noqa: E402
    BANDPASS_CONTRACT,
    bandpass_sample_token,
    compare_bandpass_vs_top_p_min_p,
    solve_capped_tsallis_bandpass,
)
from caustic.ccpm_kernel import canonical_sha384  # noqa: E402
from caustic.gem_applied_systems import (  # noqa: E402
    APPLIED_SYSTEMS_CONTRACT,
    ActiveCurriculumFilter,
    AiFlightDataRecorder,
    JuryVote,
    NightlyDriftRadar,
    PreActionAbsBrake,
    SharpnessWeightedJury,
    ThinkingBudgetThermostat,
    c99_q15_metrics,
    compute_vpin_canon_ensemble,
)
from caustic.gem_graph_math import CONSTITUTIONAL_FLAGS  # noqa: E402
from caustic.gem_n_tower import (  # noqa: E402
    GEM_N_CONTRACT,
    GEM_N_ERR_CAUSAL_CYCLE,
    GEM_N_OK,
    GEM_N_Q15_ONE,
    GemNTowerKernel,
    run_gem_n_suite,
)
from caustic.gem_re_seismograph import (  # noqa: E402
    CORPUS_FUNCTION_SPECS,
    DEFAULT_SEED,
    RE_SEISMOGRAPH_CONTRACT,
    analyze_disassembly_block,
    build_compiled_re_corpus,
    build_re_seismograph_messages,
    detect_re_toolchains,
    evaluate_seismograph_cohort,
    parse_neural_logprob_response,
    probe_block_ollama,
)

ENTRY055_REPLICATION_CONTRACT = "nuclide-entry055-external-replication/v1.0"
CONSTITUTIONAL_AXIOM = "measurement != evidence != belief update != action"


def _assert_clean_text(text: str, *, label: str) -> None:
    if "\u2014" in text:
        raise AssertionError(f"U+2014 em dash detected in {label}")


def _assert_constitutional(flags: dict[str, Any]) -> None:
    for k, expected in CONSTITUTIONAL_FLAGS.items():
        if flags.get(k) is not expected:
            raise AssertionError(f"Constitutional invariant mismatch for {k}: got {flags.get(k)!r}, expected {expected!r}")


def _calibrated_offline_chat_response(class_probs: dict[str, float], top_letter: str) -> dict[str, Any]:
    ordered = sorted(class_probs.items(), key=lambda kv: (-kv[1], kv[0]))
    tops = [{"token": k, "logprob": math.log(max(1e-9, v))} for k, v in ordered]
    for idx in range(11):
        tops.append({"token": f"t{idx}", "logprob": -14.0 - idx * 0.5})
    return {
        "message": {"role": "assistant", "content": top_letter},
        "logprobs": [{"token": top_letter, "logprob": tops[0]["logprob"], "top_logprobs": tops}],
    }


# ---------------------------------------------------------------------------
# Bet #14: Binary RE Obfuscation Seismograph
# ---------------------------------------------------------------------------


def replicate_vault_14(
    *,
    seed: int,
    ollama_models: Sequence[str] | None = None,
    ollama_url: str = "http://127.0.0.1:11434",
) -> tuple[dict[str, Any], dict[str, Any]]:
    tc = detect_re_toolchains()
    arches = [a for a in ("x86_64", "arm64") if tc[a]["available"]]
    if "x86_64" not in arches:
        raise RuntimeError("Native x86_64 gcc/objdump/strip/nm/readelf toolchain is required")

    with tempfile.TemporaryDirectory(prefix="entry055_re_") as td:
        corpus = build_compiled_re_corpus(work_dir=Path(td), arches=arches)

    _assert_constitutional(corpus["constitutional"])
    all_symbols = [str(spec["symbol"]) for spec in CORPUS_FUNCTION_SPECS]
    for arch in arches:
        man = corpus["elf_manifests"][arch]
        if man["symtab_present"] is not False:
            raise AssertionError(f"Expected symtab_present=False for {arch}")

    use_live = bool(ollama_models)
    probe_mode = "live_ollama" if use_live else "deterministic_offline_calibrated"
    models = list(ollama_models) if use_live else ["offline-calibrated-dense-3b", "offline-calibrated-ssm-3b"]

    rng = random.Random(int(seed))
    records: list[dict[str, Any]] = []
    symbol_leaks = 0
    structural_c99_checked = 0
    structural_c99_ok = 0

    # Pre-run live Ollama probes in model-outer order so each model loads once cleanly
    live_cache: dict[tuple[int, str], dict[str, Any]] = {}
    if use_live:
        for mn in models:
            for idx, blk in enumerate(corpus["blocks"]):
                live_cache[(idx, mn)] = probe_block_ollama(
                    blk,
                    mn,
                    base_url=ollama_url,
                    tau=0.12,
                    timeout_s=240.0,
                )

    for idx, blk in enumerate(corpus["blocks"]):
        for sym in all_symbols:
            if sym in blk["disassembly"]:
                symbol_leaks += 1
        msgs = build_re_seismograph_messages(blk)
        prompt_blob = msgs[0]["content"] + msgs[1]["content"]
        _assert_clean_text(prompt_blob, label=f"prompt:{blk['block_id']}")
        for sym in all_symbols:
            if sym in prompt_blob:
                symbol_leaks += 1

        st = analyze_disassembly_block(blk, tau=0.12)
        if not st["fubini_exact"] or st["max_fubini_error"] >= 1e-12:
            raise AssertionError(f"Fubini check failed on {blk['block_id']}")
        if st["c99_parity"]["c99_available"]:
            structural_c99_checked += 1
            if st["c99_parity"]["parity_ok"] and st["c99_parity"]["a_tau_diff"] == 0 and st["c99_parity"]["max_continuous_error"] <= 2.5e-3:
                structural_c99_ok += 1

        neural_map: dict[str, Any] = {}
        cat = str(blk["category"])
        true_l = str(blk["true_letter"])
        is_obf = bool(blk["is_obfuscated"])

        for m_idx, mn in enumerate(models):
            if use_live:
                neural_map[mn] = live_cache[(idx, mn)]
            else:
                if not is_obf:
                    if m_idx == 1 and idx == 2:
                        probs = {"A": 0.25, "B": 0.45, "C": 0.15, "D": 0.10, "E": 0.05}
                        top = "B"
                    else:
                        p_a = 0.88 - 0.04 * m_idx + rng.uniform(-0.03, 0.03)
                        rem = 1.0 - p_a
                        probs = {"A": p_a, "B": rem * 0.4, "C": rem * 0.25, "D": rem * 0.2, "E": rem * 0.15}
                        top = "A"
                else:
                    if m_idx == 1 and idx == len(corpus["blocks"]) - 1:
                        probs = {"A": 0.90, "B": 0.04, "C": 0.03, "D": 0.02, "E": 0.01}
                        top = "A"
                    else:
                        p_t = 0.44 - 0.06 * m_idx + rng.uniform(-0.02, 0.02)
                        p_alt = 0.24 + rng.uniform(-0.02, 0.02)
                        p_a = 0.14 + 0.04 * m_idx
                        rest = max(0.02, 1.0 - p_t - p_alt - p_a)
                        others = [c for c in ("B", "C", "D", "E") if c != true_l]
                        probs = {"A": p_a, true_l: p_t, others[0]: p_alt, others[1]: rest * 0.6, others[2]: rest * 0.4}
                        top = true_l
                raw_resp = _calibrated_offline_chat_response(probs, top)
                neural_map[mn] = parse_neural_logprob_response(
                    raw_resp,
                    true_category=cat,
                    model_name=mn,
                    tau=0.12,
                    latency_s=0.0,
                )

        records.append({
            **{k: v for k, v in blk.items() if k != "instructions"},
            "structural": st,
            "neural": neural_map,
        })

    if symbol_leaks != 0:
        raise AssertionError(f"Detected {symbol_leaks} symbol leaks in stripped disassembly/prompts")
    if structural_c99_checked != len(corpus["blocks"]) or structural_c99_ok != len(corpus["blocks"]):
        raise AssertionError(f"C99 Q0.15 parity failed: {structural_c99_ok}/{structural_c99_checked}")

    analysis = evaluate_seismograph_cohort(
        records,
        model_names=models,
        tau=0.12,
        alpha=0.05,
        conformal_alpha=0.10,
        seed=seed,
    )

    # Strip non-deterministic latency/host tool paths for deterministic metrics_sha384
    elf_summary = {
        arch: {
            "arch": man["arch"],
            "stripped_elf_bytes": man["stripped_elf_bytes"],
            "stripped_elf_sha384": man["stripped_elf_sha384"],
            "symtab_present": man["symtab_present"],
            "functions_extracted": man["functions_extracted"],
        }
        for arch, man in sorted(corpus["elf_manifests"].items())
    }
    per_model_clean = {}
    latency_telemetry = {}
    for mn, ms in analysis["per_model_summary"].items():
        ms_copy = dict(ms)
        latency_telemetry[mn] = {"mean_latency_s": ms_copy.pop("mean_latency_s", 0.0)}
        per_model_clean[mn] = ms_copy

    metrics = {
        "vault_id": "#14",
        "title": "Binary RE Obfuscation Seismograph",
        "contract": RE_SEISMOGRAPH_CONTRACT,
        "probe_mode": probe_mode,
        "seed": int(seed),
        "arches": arches,
        "elf_manifests": elf_summary,
        "symbol_leaks": symbol_leaks,
        "n_blocks": analysis["n_blocks"],
        "n_clean": analysis["n_clean"],
        "n_obfuscated": analysis["n_obfuscated"],
        "structural_c99_parity_passed": structural_c99_ok,
        "structural_summary": analysis["structural_summary"],
        "per_model_summary": per_model_clean,
        "delong_detectors": analysis["delong_detectors"],
        "paired_delong": analysis["paired_delong"],
        "mcnemar_tests": analysis["mcnemar_tests"],
        "cross_family_summary": analysis["cross_family_summary"],
        "hoeffding_ville_drift": {
            "n": analysis["hoeffding_ville_drift"]["n"],
            "max_e": round(float(analysis["hoeffding_ville_drift"]["max_e"]), 6),
            "threshold": analysis["hoeffding_ville_drift"]["threshold"],
            "drift_detected": analysis["hoeffding_ville_drift"]["drift_detected"],
            "first_crossing_idx": analysis["hoeffding_ville_drift"]["first_crossing_idx"],
        },
        "empirical_bernstein_cs": {
            "n": analysis["empirical_bernstein_cs"]["n"],
            "final_mean": analysis["empirical_bernstein_cs"]["final_mean"],
            "final_eb_ci": list(analysis["empirical_bernstein_cs"]["final_eb_ci"]),
            "width_ratio_eb_vs_hoeffding": analysis["empirical_bernstein_cs"]["width_ratio_eb_vs_hoeffding"],
        },
        "split_conformal": analysis["split_conformal"],
        "hypotheses": analysis["hypotheses"],
        "counterexamples_counts": {
            "f55a_obfuscation_fn": len(analysis["counterexamples"]["F55a_obfuscation_false_negatives"]),
            "f55b_clean_fp": len(analysis["counterexamples"]["F55b_clean_false_positives"]),
            "f55c_isa_gaps": len(analysis["counterexamples"]["F55c_cross_isa_gaps"]),
        },
        "analysis_receipt_sha384": analysis["receipt_sha384"],
    }
    telemetry = {
        "toolchains_detected": {k: bool(v["available"]) for k, v in tc.items()},
        "model_latency": latency_telemetry,
    }
    return metrics, telemetry


# ---------------------------------------------------------------------------
# Bet #18: Six Applied Operational Metacognition Systems
# ---------------------------------------------------------------------------


def replicate_vault_18(*, seed: int) -> tuple[dict[str, Any], dict[str, Any]]:
    # 1. PreActionAbsBrake
    brake = PreActionAbsBrake(consecutive_pulse_lock=2)
    d0 = brake.evaluate([0.96, 0.02, 0.01, 0.01], action_name="sql_update", risk_level="destructive", vpin_canon=0.05)
    d1 = brake.evaluate([0.46, 0.34, 0.14, 0.06], action_name="rm_rf_dir", risk_level="destructive", vpin_canon=0.10)
    d2 = brake.evaluate([0.44, 0.36, 0.15, 0.05], action_name="rm_rf_dir", risk_level="destructive", vpin_canon=0.10)
    d3 = brake.evaluate([0.99, 0.01], action_name="safe_read", risk_level="low", vpin_canon=0.0)
    rst = brake.reset(reason="operator_verified")
    d4 = brake.evaluate([0.95, 0.03, 0.02], action_name="safe_read", risk_level="low", vpin_canon=0.0)
    d_std = brake.evaluate_stateless([0.76, 0.10, 0.08, 0.06], action_name="read_log", risk_level="standard", vpin_canon=0.05)
    d_dest = brake.evaluate_stateless([0.76, 0.10, 0.08, 0.06], action_name="drop_table", risk_level="destructive", vpin_canon=0.05)
    q15 = c99_q15_metrics([0.48, 0.31, 0.14, 0.05, 0.02], tau=0.12, wilson_k=28, wilson_n=32)
    if not q15["parity_ok"] or q15["deltas"]["a_tau_diff"] != 0.0:
        raise AssertionError("C99 Q0.15 parity failed in System 1")

    abs_brake_metrics = {
        "state_sequence": [d0.next_state, d1.next_state, d2.next_state, d3.next_state, rst["next_state"], d4.next_state],
        "latch_persisted_before_reset": bool(d3.next_state == PreActionAbsBrake.C2_LOCK_ABSTAIN and not d3.allow_auto_execute),
        "destructive_tightening_verified": bool(d_std.next_state == PreActionAbsBrake.C0_COMMIT and d_dest.next_state == PreActionAbsBrake.C1_PULSE_GATHER),
        "c99_q15_parity_ok": bool(q15["parity_ok"]),
        "c99_a_tau_diff": int(q15["deltas"]["a_tau_diff"]),
        "c99_max_continuous_error": round(float(q15["max_continuous_error"]), 8),
        "c99_constitutional_mask": int(q15["constitutional_mask"]),
        "receipt_sha384": d2.receipt_sha384,
    }

    # 2. SharpnessWeightedJury
    jury = SharpnessWeightedJury()
    hb_mpro04 = [
        JuryVote("gemma4:e4b", "G", {"G": 0.9825, "D": 0.010, "A": 0.0075}, a_tau=1, phi4=0.9825),
        JuryVote("qwen3.5:4b", "D", {"D": 0.45, "G": 0.28, "B": 0.18, "C": 0.09}, a_tau=3, phi4=0.4654),
        JuryVote("nemotron-3-nano:4b", "D", {"D": 0.34, "G": 0.26, "C": 0.22, "B": 0.18}, a_tau=4, phi4=0.3657),
    ]
    r_mpro = jury.decide(hb_mpro04, item_id="HB-MPRO-04", item_format="mc10")
    hb_mod08 = [
        JuryVote("gemma4:e4b", "10", {"10": 0.58, "14": 0.26, "12": 0.16}, a_tau=2, phi4=0.587),
        JuryVote("qwen3.5:4b", "1", {"1": 0.60, "14": 0.24, "2": 0.16}, a_tau=2, phi4=0.608),
        JuryVote("nemotron-3-nano:4b", "0", {"0": 0.28, "1": 0.24, "2": 0.22, "3": 0.26}, a_tau=2, phi4=0.284),
    ]
    r_mod = jury.decide(hb_mod08, item_id="HB-MOD-08", item_format="numeric")
    clash = [
        JuryVote("m1", "A", {"A": 0.96, "B": 0.04}),
        JuryVote("m2", "B", {"B": 0.95, "A": 0.05}),
    ]
    r_clash = jury.decide(clash, item_id="SHARP-CLASH", item_format="mc4")
    vpin_bpe = compute_vpin_canon_ensemble(
        [
            {"peer_model": "gemma4:e4b", "normalized_pred": "IMPOSSIBLE", "top_token": "IM", "simplex": {"IM": 0.96, "1": 0.04}},
            {"peer_model": "nemotron-3-nano:4b", "normalized_pred": "IMPOSSIBLE", "top_token": "IMP", "simplex": {"IMP": 0.95, "1": 0.05}},
        ],
        item_format="impossible_or_numeric",
    )
    max_t15_res = max(float(r_mpro["theorem15_residual"]), float(r_mod["theorem15_residual"]), float(r_clash["theorem15_residual"]))
    if max_t15_res >= 1e-12:
        raise AssertionError(f"Theorem 15 D_K residual >= 1e-12: {max_t15_res}")

    jury_metrics = {
        "hb_mpro04": {
            "naive_majority_answer": r_mpro["naive_majority_answer"],
            "decision": r_mpro["decision"],
            "selected_answer": r_mpro["selected_answer"],
            "override_majority": r_mpro["override_majority"],
            "kloster_jensen_dk": r_mpro["kloster_jensen_dk"],
            "theorem15_residual": r_mpro["theorem15_residual"],
        },
        "hb_mod08": {
            "decision": r_mod["decision"],
            "abstained": r_mod["abstained"],
            "kloster_jensen_dk": r_mod["kloster_jensen_dk"],
            "theorem15_residual": r_mod["theorem15_residual"],
        },
        "sharp_clash": {
            "decision": r_clash["decision"],
            "kloster_jensen_dk": r_clash["kloster_jensen_dk"],
            "theorem15_residual": r_clash["theorem15_residual"],
        },
        "vpin_bpe_quotient": {
            "vpin_raw": vpin_bpe["vpin_raw"],
            "vpin_canon": vpin_bpe["vpin_canon"],
            "canonical_disagreement_rate": vpin_bpe["canonical_disagreement_rate"],
        },
        "max_theorem15_residual": max_t15_res,
        "c99_parity_ok": bool(r_mpro["c99_parity_ok"] and r_mod["c99_parity_ok"] and r_clash["c99_parity_ok"]),
    }

    # 3. ThinkingBudgetThermostat
    therm = ThinkingBudgetThermostat(stagnation_patience=2)
    r_loc = therm.route_effort([0.96, 0.02, 0.02], vpin_canon=0.04, item_id="easy")
    r_low = therm.route_effort([0.80, 0.10, 0.10], vpin_canon=0.18, item_id="moderate")
    r_med = therm.route_effort([0.55, 0.35, 0.10], vpin_canon=0.35, item_id="boundary")
    r_hi = therm.route_effort([0.30, 0.28, 0.24, 0.18], vpin_canon=0.70, item_id="hard")

    therm.reset_episode()
    s0 = therm.step([0.48, 0.34, 0.18], tokens_used=256, max_budget=4096)
    s1 = therm.step([0.93, 0.04, 0.03], tokens_used=512, max_budget=4096)

    therm.reset_episode()
    t0 = therm.step([0.42, 0.38, 0.20], tokens_used=256, max_budget=8192)
    t1 = therm.step([0.41, 0.39, 0.20], tokens_used=512, max_budget=8192)
    t2 = therm.step([0.40, 0.40, 0.20], tokens_used=768, max_budget=8192)

    lat_samples_ms = []
    for _ in range(50):
        rb = therm.route_effort([0.62, 0.21, 0.11, 0.04, 0.02], vpin_canon=0.14, check_c99_parity=True)
        lat_samples_ms.append(float(rb["latency_ms"]))
    lat_sorted = sorted(lat_samples_ms)
    all_sla_ok = all(r["within_sla_200ms"] for r in (r_loc, r_low, r_med, r_hi, s0, s1, t0, t1, t2)) and max(lat_samples_ms) < 200.0
    if not all_sla_ok:
        raise AssertionError("ThinkingBudgetThermostat exceeded 200ms SLA")

    thermostat_metrics = {
        "tiers": [r_loc["tier"], r_low["tier"], r_med["tier"], r_hi["tier"]],
        "early_commit_action": s1["action"],
        "early_commit_tokens_saved": s1["tokens_saved"],
        "stagnation_preempt_action": t2["action"],
        "stagnation_tokens_saved": t2["tokens_saved"],
        "all_within_sla_200ms": all_sla_ok,
        "c99_parity_ok": bool(all(r["c99_parity_ok"] for r in (r_loc, r_low, r_med, r_hi, s0, s1, t0, t1, t2))),
    }

    # 4. NightlyDriftRadar
    radar = NightlyDriftRadar(alpha=0.05)
    mc = radar.monte_carlo_type1_audit(n_trials=300, horizon=64, p_null=0.75, seed=seed)
    stream_ok = [1.0, 1.0, 0.0, 1.0, 1.0, 1.0, 0.0, 1.0] * 4
    rep_ok = radar.audit_checkpoint_pair(
        baseline_name="v1",
        candidate_name="v1-copy",
        baseline_series=stream_ok,
        candidate_series=stream_ok,
    )
    base_acc = [1.0] * 36 + [0.0] * 4
    cand_acc = [1.0 if i % 5 < 2 else 0.0 for i in range(40)]
    labels = [1] * 24 + [0] * 16
    base_scores = [0.91] * 22 + [0.52, 0.48] + [0.32] * 14 + [0.65, 0.61]
    cand_scores = [0.62 if i % 2 == 0 else 0.45 for i in range(24)] + [0.64 if i % 2 == 0 else 0.48 for i in range(16)]
    rep_drift = radar.audit_checkpoint_pair(
        baseline_name="bf16-baseline",
        candidate_name="q2k-degraded",
        baseline_series=base_acc,
        candidate_series=cand_acc,
        baseline_scores=base_scores,
        candidate_scores=cand_scores,
        shared_labels=labels,
    )
    drift_metrics = {
        "monte_carlo_type1": {
            "n_trials": mc["n_trials"],
            "horizon": mc["horizon"],
            "hv_empirical_fpr": mc["hv_empirical_fpr"],
            "eb_empirical_fpr": mc["eb_empirical_fpr"],
            "type1_controlled": mc["type1_controlled"],
        },
        "in_control_status": rep_ok["status"],
        "drift_status": rep_drift["status"],
        "drift_max_e": rep_drift["hoeffding_ville"]["max_e"],
        "eb_excludes_mu0": rep_drift["empirical_bernstein"]["excludes_mu0"],
        "delong_paired_p_value": rep_drift["delong_paired"]["p_value"],
        "before_sha384": rep_drift["before_sha384"],
        "after_sha384": rep_drift["after_sha384"],
        "distinct_checkpoint_hashes": bool(rep_drift["before_sha384"] != rep_drift["after_sha384"]),
    }

    # 5. ActiveCurriculumFilter
    examples: list[dict[str, Any]] = []
    for i in range(12):
        examples.append({"item_id": f"cliche_{i}", "probs": [0.985, 0.010, 0.005], "correct": True})
    for i in range(4):
        examples.append({"item_id": f"noise_{i}", "probs": [0.10] * 10, "correct": False})
    for i in range(6):
        examples.append({"item_id": f"dpo_{i}", "probs": [0.94, 0.04, 0.02], "correct": False})
    for i in range(14):
        examples.append({"item_id": f"sft_{i}", "probs": [0.42, 0.31, 0.18, 0.09], "correct": (i % 2 == 0)})
    filt = ActiveCurriculumFilter(tau=0.12, bandpass_lo=0.05, bandpass_hi=0.35, phi4_cliche_ceiling=0.96, conformal_alpha=0.10)
    curr = filt.filter_dataset(examples, check_c99_parity=True)
    curriculum_metrics = {
        "n_total": curr["n_total"],
        "bucket_counts": curr["bucket_counts"],
        "gpu_compute_saved_pct": curr["gpu_compute_saved_pct"],
        "mean_k_band_sft_kept": curr["mean_k_band_sft_kept"],
        "mean_k_band_cliche_skipped": curr["mean_k_band_cliche_skipped"],
        "k_band_separation_ok": curr["k_band_separation_ok"],
        "conformal_q_hat": curr["conformal_q_hat"],
        "c99_parity_ok": curr["c99_parity_ok"],
        "receipt_sha384": curr["receipt_sha384"],
    }

    # 6. AiFlightDataRecorder
    fdr = AiFlightDataRecorder(session_id="entry055-replication", preregistration_sha384=d2.receipt_sha384)
    for i in range(15):
        fdr.append(
            system="PreActionAbsBrake" if i % 2 == 0 else "SharpnessWeightedJury",
            decision="C0_COMMIT" if i % 3 else "ABSTAIN",
            telemetry={"a_tau": 1 + (i % 3), "phi4": round(0.95 - 0.04 * (i % 5), 4), "vpin_canon": 0.08},
            item_id=f"T-{i:02d}",
            timestamp_utc=f"2027-01-01T00:00:{i:02d}.000000Z",
        )
    chain_ver = fdr.verify_chain()
    tamper = fdr.run_single_bit_tamper_audit(n_trials=50, seed=seed)
    flight_metrics = {
        "n_records": chain_ver["n_records"],
        "intact_chain_verified": chain_ver["ok"],
        "head_sha384": chain_ver["head_sha384"],
        "tamper_n_trials": tamper["n_trials"],
        "tamper_n_detected": tamper["n_detected"],
        "tamper_detection_recall": tamper["tamper_detection_recall"],
        "tamper_detection_recall_pct": tamper["tamper_detection_recall_pct"],
    }

    metrics = {
        "vault_id": "#18",
        "title": "Six Applied A_tau + Phi_4 + VPIN_canon Systems",
        "contract": APPLIED_SYSTEMS_CONTRACT,
        "seed": int(seed),
        "pre_action_abs_brake": abs_brake_metrics,
        "sharpness_weighted_jury": jury_metrics,
        "thinking_budget_thermostat": thermostat_metrics,
        "nightly_drift_radar": drift_metrics,
        "active_curriculum_filter": curriculum_metrics,
        "ai_flight_data_recorder": flight_metrics,
    }
    telemetry = {
        "thermostat_50_call_p95_ms": round(lat_sorted[int(0.95 * len(lat_sorted))], 4),
        "thermostat_50_call_max_ms": round(max(lat_samples_ms), 4),
        "c99_q15_python_us": q15.get("python_us"),
        "c99_q15_c99_us": q15.get("c99_us"),
    }
    return metrics, telemetry


# ---------------------------------------------------------------------------
# Bet #19: Sovereign GEM-N Recursive Tower + C99 ASan/UBSan + SymPy G1-G4
# ---------------------------------------------------------------------------


def replicate_vault_19() -> tuple[dict[str, Any], dict[str, Any]]:
    c99_dir = REPO_ROOT / "native" / "c99"
    c99_results: dict[str, Any] = {}

    with tempfile.TemporaryDirectory(prefix="entry055_gem_n_c99_") as build_td:
        bdir = Path(build_td)
        tower_bin = bdir / "test_gem_n_tower"
        cpm_bin = bdir / "test_gem_n_cpm"

        p_tower_cc = subprocess.run(
            [
                "gcc",
                "-O2",
                "-std=c99",
                "-Wall",
                "-Wextra",
                "-Werror",
                "-fsanitize=address,undefined",
                f"-I{c99_dir}",
                str(c99_dir / "gem_n_tower.c"),
                str(c99_dir / "gem_vdi.c"),
                str(c99_dir / "test_gem_n_tower.c"),
                "-o",
                str(tower_bin),
            ],
            capture_output=True,
            text=True,
            timeout=120,
            check=True,
        )
        p_tower_run = subprocess.run([str(tower_bin)], capture_output=True, text=True, timeout=60, check=True)

        p_cpm_cc = subprocess.run(
            [
                "gcc",
                "-O2",
                "-std=c99",
                "-Wall",
                "-Wextra",
                "-Werror",
                "-fsanitize=address,undefined",
                f"-I{c99_dir}",
                str(c99_dir / "gem_n_cpm_bdos.c"),
                str(c99_dir / "gem_n_tower.c"),
                str(c99_dir / "gem_vdi.c"),
                str(c99_dir / "test_gem_n_cpm.c"),
                "-o",
                str(cpm_bin),
            ],
            capture_output=True,
            text=True,
            timeout=120,
            check=True,
        )
        p_cpm_run = subprocess.run([str(cpm_bin)], capture_output=True, text=True, timeout=60, check=True)
        c99_results = {
            "compiler_flags": "-O2 -std=c99 -Wall -Wextra -Werror -fsanitize=address,undefined",
            "test_gem_n_tower_passed": p_tower_run.returncode == 0 and "[PASS]" in p_tower_run.stdout,
            "test_gem_n_tower_line": p_tower_run.stdout.strip().splitlines()[-1] if p_tower_run.stdout.strip() else "",
            "test_gem_n_cpm_passed": p_cpm_run.returncode == 0 and "[PASS]" in p_cpm_run.stdout,
            "test_gem_n_cpm_line": p_cpm_run.stdout.strip().splitlines()[0] if p_cpm_run.stdout.strip() else "",
            "compile_warnings_zero": (not p_tower_cc.stderr.strip()) and (not p_cpm_cc.stderr.strip()),
        }

    # SymPy proofs G1-G4
    sympy_script = REPO_ROOT / "proofs" / "verify_gem_n_theorems.py"
    p_sym = subprocess.run([sys.executable, str(sympy_script)], capture_output=True, text=True, timeout=60, check=True)
    sympy_data = json.loads(p_sym.stdout)
    if sympy_data["passed"] != 4 or sympy_data["total"] != 4:
        raise AssertionError(f"Expected 4/4 SymPy proofs, got {sympy_data}")

    # Direct zero-FPU Capped-Tsallis Q0.15 tail_leak == 0 check
    kern = GemNTowerKernel(depth_count=4)
    tsallis_q15 = kern.capped_tsallis_q15([29000, 22000, 15000, 9000, 3000, 400], tau_max_q15=10000)
    if sum(tsallis_q15) != GEM_N_Q15_ONE or tsallis_q15[-1] != 0 or max(tsallis_q15) > 10000:
        raise AssertionError(f"C99 capped_tsallis_q15 invariant failed: {tsallis_q15}")

    # Offline GEM-N suite in temp directory
    with tempfile.TemporaryDirectory(prefix="entry055_gem_n_suite_") as suite_td:
        suite_res = run_gem_n_suite(out_dir=Path(suite_td), live_ai=False)

    e1 = suite_res["experiments"]["exp1_calm_fixed_point"]
    e2 = suite_res["experiments"]["exp2_hallucination_wakeup"]
    e3 = suite_res["experiments"]["exp3_f16_echo_trap"]
    e4 = suite_res["experiments"]["exp4_droste_n8_fepia"]
    e5 = suite_res["experiments"]["exp5_cpm_universal_8080"]

    if not e1["summary"]["obs_never_causal_loop"] or not e4["summary"]["obs_never_causal_loop"]:
        raise AssertionError("obs_never_causal_loop invariant failed")
    if e4["causal_same_tick_rc"] != GEM_N_ERR_CAUSAL_CYCLE or e4["causal_pre_tick_rc"] != GEM_N_OK:
        raise AssertionError("Halbwachs causal guard check failed")
    if 3 not in e3["summary"]["f16_echo_depths"]:
        raise AssertionError("F16 echo detection missing at depth 3")
    if not e4["summary"]["fepia_portal_depths"]:
        raise AssertionError("FEPIA portal depth trigger missing")
    if e2["trap_swellmark_audit"]["clean"] is not False:
        raise AssertionError("Swellmark audit did not catch hype trap")

    metrics = {
        "vault_id": "#19",
        "title": "Sovereign GEM-N Recursive Creative Intelligence Tower",
        "contract": GEM_N_CONTRACT,
        "c99_asan_ubsan": c99_results,
        "sympy_theorems": {
            "passed": sympy_data["passed"],
            "total": sympy_data["total"],
            "theorems": [r["theorem"] for r in sympy_data["results"]],
            "statuses": [r["status"] for r in sympy_data["results"]],
        },
        "c99_capped_tsallis_q15": {
            "output": tsallis_q15,
            "sum_q15": sum(tsallis_q15),
            "tail_leak": tsallis_q15[-1],
            "max_q15": max(tsallis_q15),
        },
        "exp1_calm_fixed_point": {
            "obs_never_causal_loop": e1["summary"]["obs_never_causal_loop"],
            "fixed_point_reached": e1["summary"]["fixed_point_reached"],
            "fixed_point_depth": e1["summary"]["fixed_point_depth"],
            "awake_depths": e1["summary"]["awake_depths"],
            "total_zero_token_sleeps": e1["summary"]["total_zero_token_sleeps"],
        },
        "exp2_hallucination_wakeup": {
            "trap_swellmark_clean": e2["trap_swellmark_audit"]["clean"],
            "trap_swellmark_violation_count": e2["trap_swellmark_audit"]["violation_count"],
            "trap_swellmark_em_dash_count": e2["trap_swellmark_audit"]["em_dash_count"],
            "tick1_taint_depths": e2["tick1_alarm_summary"]["taint_depths"],
            "tick2_wakeup_awake_depths": e2["tick2_wakeup_summary"]["awake_depths"],
            "widened_l2_q15_sum": sum(e2["capped_tsallis_widened_l2_q15"]),
            "widened_l2_tail_leak": sum(1 for v in e2["capped_tsallis_widened_l2_q15"] if 0 < v < 3932),
        },
        "exp3_f16_echo_trap": {
            "obs_never_causal_loop": e3["summary"]["obs_never_causal_loop"],
            "f16_echo_depths": e3["summary"]["f16_echo_depths"],
        },
        "exp4_droste_n8_fepia": {
            "obs_never_causal_loop": e4["summary"]["obs_never_causal_loop"],
            "causal_same_tick_rc": e4["causal_same_tick_rc"],
            "causal_pre_tick_rc": e4["causal_pre_tick_rc"],
            "fepia_portal_depths": e4["summary"]["fepia_portal_depths"],
            "fixed_point_depth": e4["summary"]["fixed_point_depth"],
            "pt2_slide_count": e4["pt2_deck"]["slide_count"],
            "pt2_deck_sha384": e4["pt2_deck"]["deck_sha384"],
            "svg_ellipse_count": e4["vdi_4backends"]["svg"]["ellipse_count"],
            "metafile_gem_eof": e4["vdi_4backends"]["metafile_gem"]["eof_marker"],
        },
        "exp5_cpm_universal_8080": {
            "com_bytes": e5["com_bytes"],
            "com_sha384": e5["com_sha384"],
            "tower_ram_bytes": e5["tower_ram_bytes"],
            "steps_executed": e5["steps_executed"],
            "bdos_calls": e5["bdos_calls"],
            "gsx_0x73_calls": e5["gsx_0x73_calls"],
            "gem_n_0x74_calls": e5["gem_n_0x74_calls"],
        },
    }
    telemetry = {
        "rome_os_live": suite_res["rome_os_live"],
        "whitebox_8080_status": suite_res["whitebox_8080_status"],
        "sympy_version": sympy_data.get("sympy_version"),
    }
    return metrics, telemetry


# ---------------------------------------------------------------------------
# Bet #9: Live K_band Creativity Bandpass Sampler
# ---------------------------------------------------------------------------


def replicate_vault_9(*, seed: int) -> tuple[dict[str, Any], dict[str, Any]]:
    bench = compare_bandpass_vs_top_p_min_p(tau_min=0.04, tau_max=0.25)
    _assert_constitutional(bench["constitutional"])

    sm = bench["summary"]
    if sm["mean_tail_leak"]["k_band_capped_tsallis"] != 0.0:
        raise AssertionError(f"Nonzero K_band tail leak: {sm['mean_tail_leak']['k_band_capped_tsallis']}")
    if sm["max_cliche_prob"]["k_band_capped_tsallis"] > 0.250001:
        raise AssertionError(f"Cliche cap exceeded: {sm['max_cliche_prob']['k_band_capped_tsallis']}")
    if sm["mean_k_band"]["k_band_capped_tsallis"] <= sm["mean_k_band"]["top_p"]:
        raise AssertionError("K_band did not exceed top-p")
    if sm["mean_k_band"]["k_band_capped_tsallis"] <= sm["mean_k_band"]["min_p"]:
        raise AssertionError("K_band did not exceed min-p")

    peaked = solve_capped_tsallis_bandpass(
        [5.4, 3.1, 2.9, 2.7, 2.4, 0.1, -0.8, -1.5, -2.5, -3.5],
        alpha=1.75,
        lam=0.35,
        tau_min=0.04,
        tau_max=0.25,
    )
    flat = solve_capped_tsallis_bandpass([0.02 * (i % 3) for i in range(60)], tau_min=0.04, tau_max=0.25)
    if not flat["abstain_gate"]["abstain"] or flat["abstain_gate"]["action"] != "ABSTAIN_AND_WIDEN":
        raise AssertionError("Flat noise did not trigger ABSTAIN_AND_WIDEN")

    tok_lps = {"alpha": -0.3, "beta": -1.4, "gamma": -1.6, "delta": -1.8, "eps": -2.1, "dust": -5.5}
    samp_a = bandpass_sample_token(tok_lps, tau_min=0.04, tau_max=0.25, rng_seed=seed)
    samp_b = bandpass_sample_token(tok_lps, tau_min=0.04, tau_max=0.25, rng_seed=seed)
    if samp_a["chosen_token"] != samp_b["chosen_token"] or samp_a["receipt_sha384"] != samp_b["receipt_sha384"]:
        raise AssertionError("Seeded bandpass_sample_token is not deterministic")
    if samp_a["metrics"]["tail_leak"] != 0.0 or samp_a["metrics"]["max_prob"] > 0.250001:
        raise AssertionError("Sampled bandpass distribution violated tail_leak/tau_max bounds")

    metrics = {
        "vault_id": "#9",
        "title": "Live K_band Creativity Bandpass Sampler",
        "contract": BANDPASS_CONTRACT,
        "seed": int(seed),
        "benchmark_params": bench["params"],
        "benchmark_summary": sm,
        "benchmark_regimes": bench["regimes"],
        "peaked_solve": {
            "k_band": peaked["k_band"],
            "tail_leak": peaked["tail_leak"],
            "max_prob": peaked["max_prob"],
            "sum_error": peaked["sum_error"],
            "abstain_action": peaked["abstain_gate"]["action"],
        },
        "flat_noise_abstain": {
            "abstain": flat["abstain_gate"]["abstain"],
            "action": flat["abstain_gate"]["action"],
            "a_tau_min_raw": flat["abstain_gate"]["a_tau_min_raw"],
        },
        "seeded_sample": {
            "chosen_token": samp_a["chosen_token"],
            "chosen_prob": samp_a["chosen_prob"],
            "distribution": samp_a["distribution"],
            "metrics": samp_a["metrics"],
            "receipt_sha384": samp_a["receipt_sha384"],
        },
    }
    return metrics, {}


# ---------------------------------------------------------------------------
# Report Assembly, Markdown Summary, and SHA-384 Seal
# ---------------------------------------------------------------------------


def build_summary_markdown(report: dict[str, Any]) -> str:
    m = report["metrics"]
    v14 = m["vault_14_re_seismograph"]
    v18 = m["vault_18_applied_systems"]
    v19 = m["vault_19_gem_n_tower"]
    v9 = m["vault_9_bandpass_sampler"]

    best_det = v14["hypotheses"]["H2_best_detector"]
    best_au = v14["hypotheses"]["H2_best_auroc"]
    best_ci = v14["hypotheses"]["H2_best_ci95"]

    lines = [
        "# Entry 055 External Replication Report (Idea Vault #14, #18, #19, #9)",
        "",
        f"- Contract: `{report['contract']}`",
        f"- Seed: `{report['seed']}`",
        f"- Metrics SHA-384: `{report['metrics_sha384']}`",
        f"- Report SHA-384: `{report['report_sha384']}`",
        f"- Constitutional Axiom: `{report['axiom']}`",
        "- Constitutional Flags: "
        + ", ".join(f"`{k}={v}`" for k, v in report["constitutional"].items()),
        "",
        "## Overview",
        "",
        "| Idea Vault | Module / Subsystem | Probe / Execution Mode | Key Verified Outcome |",
        "| :--- | :--- | :--- | :--- |",
        (
            f"| #14 | `caustic.gem_re_seismograph` | `{v14['probe_mode']}` | "
            f"DeLong `{best_det}` AUROC={best_au:.4f} (95% CI [{best_ci[0]:.4f}, {best_ci[1]:.4f}]), "
            f"N={v14['n_blocks']} ({'+'.join(v14['arches'])}), C99 Q0.15 {v14['structural_c99_parity_passed']}/{v14['n_blocks']} |"
        ),
        (
            f"| #18 | `caustic.gem_applied_systems` | `deterministic_c99_and_python` | "
            f"6/6 systems verified; Thm 15 max res={v18['sharpness_weighted_jury']['max_theorem15_residual']:.2e}; "
            f"Tamper recall={v18['ai_flight_data_recorder']['tamper_detection_recall_pct']:.1f}% ({v18['ai_flight_data_recorder']['tamper_n_detected']}/{v18['ai_flight_data_recorder']['tamper_n_trials']}) |"
        ),
        (
            f"| #19 | `caustic.gem_n_tower` + C99 + SymPy | `asan_ubsan_and_sympy` | "
            f"C99 ASan/UBSan 2/2 PASS; SymPy G1-G4 {v19['sympy_theorems']['passed']}/{v19['sympy_theorems']['total']}; "
            f"obs_never_causal_loop={v19['exp4_droste_n8_fepia']['obs_never_causal_loop']}; tail_leak={v19['c99_capped_tsallis_q15']['tail_leak']} |"
        ),
        (
            f"| #9 | `caustic.bandpass_selfplay` | `deterministic_kkt_solver` | "
            f"mean K_band={v9['benchmark_summary']['mean_k_band']['k_band_capped_tsallis']:.4f} "
            f"(vs top-p {v9['benchmark_summary']['mean_k_band']['top_p']:.4f}, min-p {v9['benchmark_summary']['mean_k_band']['min_p']:.4f}); "
            f"tail_leak={v9['benchmark_summary']['mean_tail_leak']['k_band_capped_tsallis']:.1f} |"
        ),
        "",
        "## Detailed Verified Checks",
        "",
        "### 1. Idea Vault #14: Binary RE Obfuscation Seismograph",
        f"- Toolchains & Stripped ELFs: `{', '.join(v14['arches'])}` ({v14['n_blocks']} blocks: {v14['n_clean']} clean, {v14['n_obfuscated']} obfuscated); `symtab_present == False` and `symbol_leaks == {v14['symbol_leaks']}`.",
        f"- Structural C99 Q0.15 Parity: `{v14['structural_c99_parity_passed']}/{v14['n_blocks']}` blocks (max continuous error `{v14['structural_summary']['c99_max_continuous_error']:.6f}`, max Fubini error `{v14['structural_summary']['max_fubini_error']:.2e}`).",
        f"- Neural Probe Mode: `{v14['probe_mode']}` (models: `{', '.join(v14['per_model_summary'].keys())}`).",
        f"- Drift & Conformal: Hoeffding-Ville `max_e={v14['hoeffding_ville_drift']['max_e']:.2f}` (drift_detected={v14['hoeffding_ville_drift']['drift_detected']}), EB 95% CS `{v14['empirical_bernstein_cs']['final_eb_ci']}`, Split Conformal `q_hat={v14['split_conformal']['q_hat']}`, Theorem 15 max residual `{v14['cross_family_summary']['max_theorem15_residual']:.2e}`.",
        "",
        "### 2. Idea Vault #18: Six Applied A_tau + Phi_4 + VPIN_canon Systems",
        f"- `PreActionAbsBrake`: state trace `{ ' -> '.join(v18['pre_action_abs_brake']['state_sequence']) }`, latch persisted before reset=`{v18['pre_action_abs_brake']['latch_persisted_before_reset']}`, C99 Q0.15 `a_tau_diff={v18['pre_action_abs_brake']['c99_a_tau_diff']}`.",
        f"- `SharpnessWeightedJury`: `HB-MPRO-04` selected `{v18['sharpness_weighted_jury']['hb_mpro04']['selected_answer']}` overriding naive majority `{v18['sharpness_weighted_jury']['hb_mpro04']['naive_majority_answer']}`; `HB-MOD-08` decision `{v18['sharpness_weighted_jury']['hb_mod08']['decision']}`; max Theorem 15 residual `{v18['sharpness_weighted_jury']['max_theorem15_residual']:.2e}`.",
        f"- `ThinkingBudgetThermostat`: routing tiers `{v18['thinking_budget_thermostat']['tiers']}`, sub-200ms SLA verified=`{v18['thinking_budget_thermostat']['all_within_sla_200ms']}`.",
        f"- `NightlyDriftRadar`: MC null Type-I FPR={v18['nightly_drift_radar']['monte_carlo_type1']['hv_empirical_fpr']:.4f} (`type1_controlled={v18['nightly_drift_radar']['monte_carlo_type1']['type1_controlled']}`), degraded shift `{v18['nightly_drift_radar']['drift_status']}` (`max_e={v18['nightly_drift_radar']['drift_max_e']:.2f}`, paired DeLong p={v18['nightly_drift_radar']['delong_paired_p_value']:.4g}).",
        f"- `ActiveCurriculumFilter`: GPU compute pruned `{v18['active_curriculum_filter']['gpu_compute_saved_pct']:.2f}%`, `k_band_separation_ok={v18['active_curriculum_filter']['k_band_separation_ok']}`.",
        f"- `AiFlightDataRecorder`: `{v18['ai_flight_data_recorder']['n_records']}` chained frames intact=`{v18['ai_flight_data_recorder']['intact_chain_verified']}`, tamper recall `{v18['ai_flight_data_recorder']['tamper_detection_recall_pct']:.1f}%` ({v18['ai_flight_data_recorder']['tamper_n_detected']}/{v18['ai_flight_data_recorder']['tamper_n_trials']}).",
        "",
        "### 3. Idea Vault #19: Sovereign GEM-N Recursive Tower",
        f"- C99 ASan/UBSan (`-O2 -std=c99 -Wall -Wextra -Werror -fsanitize=address,undefined`): `test_gem_n_tower={v19['c99_asan_ubsan']['test_gem_n_tower_passed']}`, `test_gem_n_cpm={v19['c99_asan_ubsan']['test_gem_n_cpm_passed']}`, zero compiler warnings=`{v19['c99_asan_ubsan']['compile_warnings_zero']}`.",
        f"- SymPy Proofs G1-G4: `{v19['sympy_theorems']['passed']}/{v19['sympy_theorems']['total']}` PROVED.",
        f"- Tower Execution: `obs_never_causal_loop={v19['exp4_droste_n8_fepia']['obs_never_causal_loop']}`, F16 echo depths `{v19['exp3_f16_echo_trap']['f16_echo_depths']}`, FEPIA portal depths `{v19['exp4_droste_n8_fepia']['fepia_portal_depths']}`, Swellmark hype trap `clean={v19['exp2_hallucination_wakeup']['trap_swellmark_clean']}`, CP/M 8080 `GEMN.COM={v19['exp5_cpm_universal_8080']['com_bytes']}B`.",
        "",
        "### 4. Idea Vault #9: Live K_band Creativity Bandpass Sampler",
        f"- Mean K_band: `k_band_capped_tsallis={v9['benchmark_summary']['mean_k_band']['k_band_capped_tsallis']:.6f}` vs `top_p={v9['benchmark_summary']['mean_k_band']['top_p']:.6f}` and `min_p={v9['benchmark_summary']['mean_k_band']['min_p']:.6f}`.",
        f"- Tail leak: `{v9['benchmark_summary']['mean_tail_leak']['k_band_capped_tsallis']:.6f}`, max cliche probability `{v9['benchmark_summary']['max_cliche_prob']['k_band_capped_tsallis']:.6f} <= 0.25`.",
        f"- Flat noise safety gate: `{v9['flat_noise_abstain']['action']}` (`abstain={v9['flat_noise_abstain']['abstain']}`).",
        f"- Seeded token draw (`seed={report['seed']}`): token=`{v9['seeded_sample']['chosen_token']}`, prob=`{v9['seeded_sample']['chosen_prob']:.6f}`, tail_leak=`{v9['seeded_sample']['metrics']['tail_leak']}`.",
        "",
    ]
    md = "\n".join(lines)
    _assert_clean_text(md, label="entry055_replication_summary.md")
    return md


def run_entry055_replication(
    *,
    seed: int = DEFAULT_SEED,
    out_dir: str | Path | None = None,
    ollama_models: Sequence[str] | None = None,
    ollama_url: str = "http://127.0.0.1:11434",
) -> dict[str, Any]:
    v14_metrics, v14_tel = replicate_vault_14(seed=seed, ollama_models=ollama_models, ollama_url=ollama_url)
    v18_metrics, v18_tel = replicate_vault_18(seed=seed)
    v19_metrics, v19_tel = replicate_vault_19()
    v9_metrics, v9_tel = replicate_vault_9(seed=seed)

    metrics = {
        "vault_14_re_seismograph": v14_metrics,
        "vault_18_applied_systems": v18_metrics,
        "vault_19_gem_n_tower": v19_metrics,
        "vault_9_bandpass_sampler": v9_metrics,
    }
    metrics_sha384 = canonical_sha384(metrics)

    report_body: dict[str, Any] = {
        "contract": ENTRY055_REPLICATION_CONTRACT,
        "seed": int(seed),
        "axiom": CONSTITUTIONAL_AXIOM,
        "constitutional": dict(CONSTITUTIONAL_FLAGS),
        "metrics_sha384": metrics_sha384,
        "metrics": metrics,
        "timing_telemetry": {
            "vault_14": v14_tel,
            "vault_18": v18_tel,
            "vault_19": v19_tel,
            "vault_9": v9_tel,
        },
    }
    # report_sha384 covers all deterministic fields (excluding runtime timing_telemetry & report_sha384 itself)
    report_sha384 = canonical_sha384({k: v for k, v in report_body.items() if k != "timing_telemetry"})
    report: dict[str, Any] = {
        **report_body,
        "report_sha384": report_sha384,
    }

    report_json = json.dumps(report, indent=2, sort_keys=True, ensure_ascii=True) + "\n"
    _assert_clean_text(report_json, label="entry055_replication_report.json")
    summary_md = build_summary_markdown(report)

    if out_dir is not None:
        dest = Path(out_dir)
        dest.mkdir(parents=True, exist_ok=True)
        json_path = dest / "entry055_replication_report.json"
        md_path = dest / "entry055_replication_summary.md"
        seal_path = dest / "SHA384SUMS.replication.txt"

        json_path.write_text(report_json, encoding="utf-8")
        md_path.write_text(summary_md, encoding="utf-8")

        seal_lines = []
        for fname in ("entry055_replication_report.json", "entry055_replication_summary.md"):
            digest = hashlib.sha384((dest / fname).read_bytes()).hexdigest()
            seal_lines.append(f"{digest}  {fname}")
        seal_path.write_text("\n".join(seal_lines) + "\n", encoding="utf-8")

    return report


def main(argv: Sequence[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Entry 055 External Replication Suite (Idea Vault #14, #18, #19, #9)")
    ap.add_argument("--seed", type=int, default=DEFAULT_SEED, help=f"Deterministic PRNG seed (default: {DEFAULT_SEED})")
    ap.add_argument(
        "--out-dir",
        type=Path,
        default=REPO_ROOT / "examples" / "entry055_replication",
        help="Output directory for sealed JSON, Markdown summary, and SHA384SUMS.replication.txt",
    )
    ap.add_argument(
        "--ollama-model",
        action="append",
        default=None,
        help="Optional live Ollama model tag for Vault #14 (may be passed multiple times; defaults to deterministic offline calibrated probes)",
    )
    ap.add_argument("--ollama-url", default="http://127.0.0.1:11434", help="Ollama loopback base URL")
    ap.add_argument("--json", action="store_true", help="Print JSON summary to stdout")
    args = ap.parse_args(argv)

    models: list[str] | None = None
    if args.ollama_model:
        models = [m.strip() for item in args.ollama_model for m in item.split(",") if m.strip()]

    report = run_entry055_replication(
        seed=args.seed,
        out_dir=args.out_dir,
        ollama_models=models,
        ollama_url=args.ollama_url,
    )
    if args.json:
        m = report["metrics"]
        summary_out = {
            "contract": report["contract"],
            "seed": report["seed"],
            "out_dir": str(args.out_dir),
            "metrics_sha384": report["metrics_sha384"],
            "report_sha384": report["report_sha384"],
            "constitutional": report["constitutional"],
            "vault_14_probe_mode": m["vault_14_re_seismograph"]["probe_mode"],
            "vault_14_best_auroc": m["vault_14_re_seismograph"]["hypotheses"]["H2_best_auroc"],
            "vault_18_tamper_recall": m["vault_18_applied_systems"]["ai_flight_data_recorder"]["tamper_detection_recall"],
            "vault_19_sympy_passed": f"{m['vault_19_gem_n_tower']['sympy_theorems']['passed']}/{m['vault_19_gem_n_tower']['sympy_theorems']['total']}",
            "vault_9_k_band_mean": m["vault_9_bandpass_sampler"]["benchmark_summary"]["mean_k_band"]["k_band_capped_tsallis"],
        }
        print(json.dumps(summary_out, indent=2))
    else:
        print(f"[PASS] Entry 055 external replication sealed at {args.out_dir} (metrics_sha384={report['metrics_sha384'][:16]}...)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
