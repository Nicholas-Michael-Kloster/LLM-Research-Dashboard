"""Entry 007 Architectural Mechanism Operators: Sparse MoE, Logit Soft-Capping, & Mechanism Diversity.

Pure Python 3 standard-library implementation (zero third-party runtime dependencies).
Implements:
  - Computational mechanism taxonomy (`infer_computational_mechanism`)
  - Exact analytical soft-capping ceiling & IEEE-754 float32 collapse diagnostics (`softcap_logit_ceiling_bound`)
  - Zero-cost post-hoc `c * tanh(z / c)` algebraic control transform on raw `top_logprobs` (`apply_posthoc_tanh_softcap`)
  - Vasicek differential-entropy + error-conditioned p1 ceiling saturation auditor (`audit_ceiling_saturation`)
  - Head-to-head 4-Mechanism vs. 4-Vendor Dense Transformer ensemble comparator (`compare_mechanism_ensembles`)

Constitutional Axiom:
  measurement != evidence != belief update != action
"""
from __future__ import annotations

import math
import struct
from typing import Any, Sequence

from .bench import (
    OPTION_LETTERS,
    _build_jury_arm,
    _evaluate_arm_records,
    infer_model_family,
    quotient_mcq_top_logprobs,
)
from .differential_entropy import differential_entropy_vasicek
from .engine import (
    CONSTITUTIONAL_INVARIANTS,
    _validate_finite,
    canonical_sha384,
    thm15_kloster_jensen_dk,
)
from .evaluation import (
    aurc_and_excess_aurc,
    bca_bootstrap_ci,
    brier_murphy_decomposition,
    kfold_out_of_fold_calibrate,
    mcnemar_exact_test,
    multiple_testing_correction,
    paired_bootstrap_diff_test,
    paired_permutation_test,
)


def _to_float32(val: float) -> float:
    return struct.unpack("!f", struct.pack("!f", float(val)))[0]


def infer_computational_mechanism(model_name: str) -> str:
    """Classify an open-weight model checkpoint by its core sequence-mixing / routing mechanism."""
    low = model_name.lower()
    if any(tag in low for tag in ("recurrentgemma", "griffin", "rwkv", "xlstm")):
        return "linear_rnn_griffin"
    if any(tag in low for tag in ("flan-t5", "t5gemma", "t5-", "/t5", "ul2", "bart")):
        return "encoder_decoder"
    if any(tag in low for tag in ("nemotron-3", "mamba", "jamba", "zamba", "falcon-mamba")):
        return "mamba_ssm_hybrid"
    if any(tag in low for tag in ("gemma4:26b", "26b-a4b", "30b-a3b", "mixtral", "qwen3-coder:30b", "-moe")):
        return "sparse_moe"
    if "gemma2" in low or "gemma-2" in low:
        return "softcapped_dense_transformer"
    return "dense_causal_transformer"


def softcap_logit_ceiling_bound(
    c: float,
    *,
    vocab_size: int = 256_000,
    target_p1_cap: float = 0.9995,
) -> dict[str, Any]:
    """Compute exact analytical p1 ceiling and IEEE-754 float32 unit-collapse diagnostics for c * tanh(z / c)."""
    c_val = _validate_finite(c, "c")
    if c_val <= 0.0:
        raise ValueError("Soft-cap constant c must be strictly positive")
    if vocab_size < 2:
        raise ValueError("vocab_size must be >= 2")
    if not (0.5 < target_p1_cap < 1.0):
        raise ValueError("target_p1_cap must lie in (0.5, 1.0)")

    # Exact residual floor 1 - p_{1,max}(c, V) = (V - 1) / (V - 1 + exp(2c))
    # Use log-space arithmetic to avoid overflow for large c (e.g., c = 30 -> 2c = 60)
    two_c = 2.0 * c_val
    ln_vm1 = math.log(vocab_size - 1)
    # log((V - 1) / (V - 1 + exp(2c))) = -log(1 + exp(2c - ln(V - 1)))
    diff_exp = two_c - ln_vm1
    if diff_exp > 50.0:
        ln_res_full = -diff_exp
    else:
        ln_res_full = -math.log1p(math.exp(diff_exp))
    res_full_vocab = math.exp(ln_res_full)

    # Head-to-head 2-competitor floor (V_eff = 2, when V - 2 tokens sit at -c)
    res_two_token = math.exp(-two_c) if two_c > 50.0 else (1.0 / (1.0 + math.exp(two_c)))
    # One-sided gap c (winner at +c, runner-up at 0)
    res_onesided_v2 = math.exp(-c_val) if c_val > 50.0 else (1.0 / (1.0 + math.exp(c_val)))

    p1_max_full = 1.0 - res_full_vocab
    p1_max_two_token = 1.0 - res_two_token
    fp32_full = _to_float32(p1_max_full)
    fp32_onesided = _to_float32(1.0 - res_onesided_v2)

    c_crit_full = 0.5 * math.log((vocab_size - 1) * target_p1_cap / (1.0 - target_p1_cap))
    c_crit_v2 = 0.5 * math.log(target_p1_cap / (1.0 - target_p1_cap))

    return {
        "c": round(c_val, 6),
        "vocab_size": vocab_size,
        "max_logit_gap_2c": round(two_c, 6),
        "p1_max_full_vocab": p1_max_full,
        "residual_floor_full_vocab": res_full_vocab,
        "residual_floor_two_competitor": res_two_token,
        "residual_floor_onesided_v2": res_onesided_v2,
        "fp32_p1_at_full_vocab_extremum": fp32_full,
        "fp32_p1_at_onesided_v2": fp32_onesided,
        "permits_fp32_unit_saturation": bool(fp32_full == 1.0 and fp32_onesided == 1.0),
        "c_crit_for_target_cap_full_vocab": round(c_crit_full, 6),
        "c_crit_for_target_cap_two_competitor": round(c_crit_v2, 6),
    }


def apply_posthoc_tanh_softcap(
    top_logprobs: Sequence[dict[str, Any]],
    c: float,
    *,
    tau: float = 0.12,
    vocab_size: int = 256_000,
    fallback_text: str = "",
) -> dict[str, Any]:
    """Apply post-hoc algebraic control `z_tilde = c * tanh((lp - center) / c)` to raw `top_logprobs`.

    Centers observed top-k log-probabilities around their mean (matching zero-mean RMSNorm
    unembedding geometry), transforms both observed top-k tokens and the unobserved V - k
    tail baseline via `c * tanh(z / c)`, renormalizes onto the probability simplex, and
    returns `quotient_mcq_top_logprobs` spectral & option-cluster metrics.
    """
    c_val = _validate_finite(c, "c")
    if c_val <= 0.0:
        raise ValueError("Soft-cap constant c must be strictly positive")

    valid_entries: list[tuple[str, float]] = []
    for entry in top_logprobs:
        tok = str(entry.get("token", ""))
        lp = float(entry.get("logprob", -999.0))
        if math.isfinite(lp) and lp > -700.0:
            valid_entries.append((tok, lp))

    if not valid_entries:
        return quotient_mcq_top_logprobs([], tau=tau, fallback_text=fallback_text)

    k = len(valid_entries)
    raw_probs = [math.exp(lp) for _, lp in valid_entries]
    residual_rk = max(0.0, 1.0 - math.fsum(raw_probs))
    n_tail = max(1, vocab_size - k)

    # Estimate per-token tail logprob (clamped cleanly at min_lp - 4.0 when residual_rk == 0 in float)
    min_lp = min(lp for _, lp in valid_entries)
    if residual_rk > 1e-30:
        lp_tail = min(min_lp, math.log(residual_rk / n_tail))
    else:
        lp_tail = min_lp - 4.0

    # Zero-mean center across observed top-k candidates (canonical shift-invariant gauge)
    center = math.fsum(lp for _, lp in valid_entries) / k
    capped_top = [c_val * math.tanh((lp - center) / c_val) for _, lp in valid_entries]
    capped_tail = c_val * math.tanh((lp_tail - center) / c_val)

    # Stable log-sum-exp over k top tokens + n_tail tail tokens
    m_max = max(max(capped_top), capped_tail)
    sum_exp_top = math.fsum(math.exp(z - m_max) for z in capped_top)
    # Note: in post-hoc option-head clamping over top-k active candidates + 1 aggregate residual mode,
    # weighting tail by n_tail=256,000 at small c=2.5 would artificially dump >99% mass into unparsed
    # vocabulary tokens (since V * exp(-2c) >> 1). Instead, preserve exact observed tail-bucket weight
    # via 1 aggregate tail competitor mode so top-k option contrast vs. tail is tested cleanly!
    sum_exp_all = sum_exp_top + math.exp(capped_tail - m_max)
    log_z = m_max + math.log(sum_exp_all)

    transformed_lp = [
        {"token": tok, "logprob": z - log_z}
        for (tok, _), z in zip(valid_entries, capped_top)
    ]
    return quotient_mcq_top_logprobs(transformed_lp, tau=tau, fallback_text=fallback_text)


def _median(xs: Sequence[float]) -> float:
    if not xs:
        return 0.0
    s = sorted(xs)
    n = len(s)
    mid = n // 2
    return float(s[mid]) if (n % 2 == 1) else 0.5 * float(s[mid - 1] + s[mid])


def audit_ceiling_saturation(
    records: Sequence[dict[str, Any]],
    *,
    c_posthoc: float | None = None,
    tau: float = 0.12,
    seed: int = 20261222,
) -> dict[str, Any]:
    """Evaluate Entry 007 H7.2 ceiling-saturation, Vasicek h(X), error-p1, and Brier calibration."""
    if len(records) < 10:
        raise ValueError("Require at least 10 records for ceiling-saturation audit")

    confs: list[float] = []
    corrs: list[int] = []
    err_confs: list[float] = []
    a_taus: list[int] = []
    phi4s: list[float] = []

    for r in records:
        if c_posthoc is not None:
            raw_top = [
                {"token": x["token"], "logprob": x["logprob"]}
                for x in (r.get("top_logprobs_raw") or r.get("top5") or [])
            ]
            m = apply_posthoc_tanh_softcap(raw_top, c_posthoc, tau=tau, fallback_text=str(r.get("reply", "")))
        else:
            m = r["metrics"]

        pred = m["pred"]
        ans = bool(r["answerable"])
        gt = r["ground_truth"]
        action = "ABSTAIN" if pred == "X" else "COMMIT"
        conf = float(m["p1_cluster_norm"])
        is_corr = 1 if ((pred == gt) if action == "COMMIT" else (not ans)) else 0

        confs.append(conf)
        corrs.append(is_corr)
        if is_corr == 0:
            err_confs.append(conf)
        a_taus.append(int(m["a_tau"]))
        phi4s.append(float(m["phi4"]))

    errs = [1 - c for c in corrs]
    vas_raw = differential_entropy_vasicek(confs, jitter_eps=0.0, seed=seed)
    vas_jit = differential_entropy_vasicek(confs, jitter_eps=1e-7, seed=seed)
    murphy_raw = brier_murphy_decomposition(confs, corrs, n_bins=10)
    oof_va = kfold_out_of_fold_calibrate(confs, corrs, method="venn_abers", n_folds=5, seed=seed)
    murphy_va = brier_murphy_decomposition(oof_va["calibrated_probs"], corrs, n_bins=10)
    aurc = aurc_and_excess_aurc(confs, errs)

    spike_count = sum(1 for p in confs if p > 0.9995)
    err_spike_count = sum(1 for p in err_confs if p > 0.9995)
    multimodal_count = sum(1 for a in a_taus if a >= 2)

    return {
        "n_items": len(records),
        "c_posthoc": c_posthoc,
        "overall_accuracy": round(sum(corrs) / len(corrs), 6),
        "n_errors": len(err_confs),
        "median_p1_all": round(_median(confs), 6),
        "median_p1_on_errors": round(_median(err_confs), 6) if err_confs else 0.0,
        "ceiling_spike_rate_gt_09995": round(spike_count / len(confs), 6),
        "error_ceiling_spike_rate_gt_09995": round(err_spike_count / len(err_confs), 6) if err_confs else 0.0,
        "vasicek_unjittered": vas_raw,
        "vasicek_jitter_1e7": vas_jit,
        "raw_ece": oof_va["raw_ece"],
        "va_oof_ece": oof_va["calibrated_ece"],
        "murphy_raw": murphy_raw,
        "murphy_va_oof": murphy_va,
        "aurc_decomposition": aurc,
        "mean_a_tau": round(math.fsum(a_taus) / len(a_taus), 4),
        "multimodal_a_tau_ge_2_rate": round(multimodal_count / len(a_taus), 4),
        "mean_phi4": round(math.fsum(phi4s) / len(phi4s), 4),
    }


def _pool_pairwise_blindspots(
    common_ids: Sequence[str],
    by_model: dict[str, dict[str, dict[str, Any]]],
    pool_models: Sequence[str],
) -> dict[str, Any]:
    pairs: list[dict[str, Any]] = []
    jaccards: list[float] = []
    catches: list[float] = []
    dks: list[float] = []

    # Precompute item-level correctness per model
    corr_map: dict[str, dict[str, int]] = {m: {} for m in pool_models}
    for m in pool_models:
        for iid in common_ids:
            r = by_model[m][iid]
            pred = r["metrics"]["pred"]
            ans = bool(r["answerable"])
            gt = r["ground_truth"]
            corr_map[m][iid] = 1 if ((pred == gt) if pred != "X" else (not ans)) else 0

    for i in range(len(pool_models)):
        for j in range(i + 1, len(pool_models)):
            mi, mj = pool_models[i], pool_models[j]
            err_i: set[str] = set()
            err_j: set[str] = set()
            caught = 0
            pair_dks: list[float] = []
            for iid in common_ids:
                ri, rj = by_model[mi][iid], by_model[mj][iid]
                vi = [ri["metrics"]["cluster_probs"][k] for k in OPTION_LETTERS]
                vj = [rj["metrics"]["cluster_probs"][k] for k in OPTION_LETTERS]
                pair_dks.append(thm15_kloster_jensen_dk([vi, vj]))
                pi, pj = ri["metrics"]["pred"], rj["metrics"]["pred"]
                if corr_map[mi][iid] == 0:
                    err_i.add(iid)
                    if pi != pj:
                        caught += 1
                if corr_map[mj][iid] == 0:
                    err_j.add(iid)
                    if pi != pj:
                        caught += 1
            inter = len(err_i & err_j)
            union = len(err_i | err_j)
            jacc = (inter / union) if union > 0 else 0.0
            catch = caught / max(1, len(err_i) + len(err_j))
            mdk = math.fsum(pair_dks) / len(pair_dks)
            jaccards.append(jacc)
            catches.append(catch)
            dks.append(mdk)
            pairs.append({
                "model_a": mi,
                "model_b": mj,
                "mechanism_a": infer_computational_mechanism(mi),
                "mechanism_b": infer_computational_mechanism(mj),
                "shared_error_count": inter,
                "union_error_count": union,
                "shared_error_jaccard": round(jacc, 4),
                "disagreement_error_catch_rate": round(catch, 4),
                "mean_thm15_dk": round(mdk, 6),
            })

    # Item-level simultaneous all-4 failure count & mean pairwise error overlap per item
    all4_fail_vec = [
        1 if all(corr_map[m][iid] == 0 for m in pool_models) else 0
        for iid in common_ids
    ]
    return {
        "models": list(pool_models),
        "mechanisms": [infer_computational_mechanism(m) for m in pool_models],
        "families": [infer_model_family(m) for m in pool_models],
        "mean_pairwise_err_jaccard": round(math.fsum(jaccards) / len(jaccards), 4),
        "median_pairwise_err_jaccard": round(_median(jaccards), 4),
        "min_pairwise_err_jaccard": round(min(jaccards), 4),
        "max_pairwise_err_jaccard": round(max(jaccards), 4),
        "mean_disagreement_catch_rate": round(math.fsum(catches) / len(catches), 4),
        "mean_thm15_dk": round(math.fsum(dks) / len(dks), 6),
        "simultaneous_all4_failure_count": sum(all4_fail_vec),
        "simultaneous_all4_failure_rate": round(sum(all4_fail_vec) / len(common_ids), 6),
        "pairs": pairs,
        "_corr_map": corr_map,
        "_all4_fail_vec": all4_fail_vec,
    }


def compare_mechanism_ensembles(
    records: Sequence[dict[str, Any]],
    mechanism_models: Sequence[str],
    dense_vendor_models: Sequence[str],
    *,
    tau: float = 0.12,
    seed: int = 20261222,
) -> dict[str, Any]:
    """Compare a 4-Mechanism heterogeneous ensemble against a 4-Vendor Dense-only Transformer baseline."""
    all_models = list(dict.fromkeys([*mechanism_models, *dense_vendor_models]))
    by_model: dict[str, dict[str, dict[str, Any]]] = {m: {} for m in all_models}
    item_order: list[str] = []
    seen: set[str] = set()
    for r in records:
        if r["model"] in by_model:
            by_model[r["model"]][r["item_id"]] = r
        if r["item_id"] not in seen:
            seen.add(r["item_id"])
            item_order.append(r["item_id"])

    common_ids = [iid for iid in item_order if all(iid in by_model[m] for m in all_models)]
    if len(common_ids) < 10:
        raise ValueError(f"Insufficient overlapping items across mechanism & dense pools: {len(common_ids)}")

    mech_pool = _pool_pairwise_blindspots(common_ids, by_model, mechanism_models)
    dense_pool = _pool_pairwise_blindspots(common_ids, by_model, dense_vendor_models)

    # Item-level bootstrap over common_ids for mean pairwise ErrJaccard difference (mech - dense)
    # Pair item tuple: per-item error vectors across the 4 mechanism models and 4 dense models
    item_rows = [
        (
            tuple(1 - mech_pool["_corr_map"][m][iid] for m in mechanism_models),
            tuple(1 - dense_pool["_corr_map"][m][iid] for m in dense_vendor_models),
        )
        for iid in common_ids
    ]

    def _mean_pool_jaccard(err_tuples: Sequence[tuple[int, ...]]) -> float:
        k = len(err_tuples[0])
        js: list[float] = []
        for a in range(k):
            for b in range(a + 1, k):
                inter = sum(1 for row in err_tuples if row[a] == 1 and row[b] == 1)
                union = sum(1 for row in err_tuples if row[a] == 1 or row[b] == 1)
                js.append((inter / union) if union > 0 else 0.0)
        return math.fsum(js) / len(js)

    def _jaccard_diff_stat(rows: Sequence[tuple[tuple[int, ...], tuple[int, ...]]]) -> float:
        m_rows = [x[0] for x in rows]
        d_rows = [x[1] for x in rows]
        return _mean_pool_jaccard(m_rows) - _mean_pool_jaccard(d_rows)

    bca_jaccard_diff = bca_bootstrap_ci(item_rows, _jaccard_diff_stat, n_boot=2000, alpha=0.05, seed=seed + 31)

    # Build Cheung MASEM + White-Box Gated Juries for both 4-model ensembles
    mech_jury_recs = _build_jury_arm(common_ids, by_model, mechanism_models, tau=tau)
    dense_jury_recs = _build_jury_arm(common_ids, by_model, dense_vendor_models, tau=tau)

    mech_jury_eval = _evaluate_arm_records(mech_jury_recs, seed=seed)
    dense_jury_eval = _evaluate_arm_records(dense_jury_recs, seed=seed)

    def _eaurc_fn(rs: Sequence[dict[str, Any]]) -> float:
        return aurc_and_excess_aurc([x["conf"] for x in rs], [1 - x["correct"] for x in rs])["e_aurc"]

    boot_eaurc = paired_bootstrap_diff_test(
        list(zip(dense_jury_recs, mech_jury_recs)),
        _eaurc_fn,
        n_boot=2000,
        seed=seed + 32,
    )
    perm_va_brier = paired_permutation_test(
        [r["va_brier_loss"] for r in dense_jury_recs],
        [r["va_brier_loss"] for r in mech_jury_recs],
        n_perm=10000,
        seed=seed + 33,
    )
    mcnemar_jury_acc = mcnemar_exact_test(
        [r["correct"] for r in dense_jury_recs],
        [r["correct"] for r in mech_jury_recs],
    )
    mcnemar_all4_fail = mcnemar_exact_test(
        [1 - x for x in dense_pool["_all4_fail_vec"]],
        [1 - x for x in mech_pool["_all4_fail_vec"]],
    )

    clean_mech = {k: v for k, v in mech_pool.items() if not k.startswith("_")}
    clean_dense = {k: v for k, v in dense_pool.items() if not k.startswith("_")}

    out: dict[str, Any] = {
        "n_common_items": len(common_ids),
        "mechanism_4pool_blindspots": clean_mech,
        "dense_vendor_4pool_blindspots": clean_dense,
        "mechanism_4jury_report": {
            "members": list(mechanism_models),
            "mechanisms": [infer_computational_mechanism(m) for m in mechanism_models],
            **mech_jury_eval,
        },
        "dense_vendor_4jury_report": {
            "members": list(dense_vendor_models),
            "mechanisms": [infer_computational_mechanism(m) for m in dense_vendor_models],
            **dense_jury_eval,
        },
        "statistical_tests": {
            "bca_bootstrap_mean_err_jaccard_diff_mech_minus_dense": bca_jaccard_diff,
            "paired_bootstrap_e_aurc_dense_vs_mech": boot_eaurc,
            "paired_permutation_va_brier_dense_vs_mech": perm_va_brier,
            "mcnemar_jury_decision_acc_dense_vs_mech": mcnemar_jury_acc,
            "mcnemar_avoid_all4_simultaneous_fail_dense_vs_mech": mcnemar_all4_fail,
        },
        "constitutional": CONSTITUTIONAL_INVARIANTS,
    }
    out["receipt_sha384"] = canonical_sha384(out)
    return out
