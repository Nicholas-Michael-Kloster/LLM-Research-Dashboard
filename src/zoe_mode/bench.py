"""Open-Weight Multi-Family Benchmark Runner, Blind-Spot Matrix, & Small-Jury-vs-Large-Model Evaluator.

Pure Python 3 standard-library implementation supporting Ollama, llama.cpp, and any
OpenAI-compatible `/v1/chat/completions` endpoint exposing `top_logprobs`.

Constitutional Axiom:
  measurement != evidence != belief update != action
"""
from __future__ import annotations

import json
import math
import re
import time
import urllib.request
from pathlib import Path
from typing import Any, Sequence

from .engine import (
    CONSTITUTIONAL_INVARIANTS,
    accessible_volume,
    canonical_sha384,
    cheung_masem_pool,
    compute_spectral_metrics,
    evaluate_zoe_mode,
    pigeonhole_exact_a_tau,
    solve_capped_tsallis,
    thm15_kloster_jensen_dk,
)
from .evaluation import (
    aurc_and_excess_aurc,
    bootstrap_ci,
    brier_murphy_decomposition,
    clopper_pearson_binomial_ci,
    expected_calibration_error,
    geifman_el_yaniv_sgr_bound,
    kfold_out_of_fold_calibrate,
    kfold_venn_abers_pessimistic_gate,
    mcnemar_exact_test,
    multiple_testing_correction,
    order_statistic_quantile_ci,
    paired_bootstrap_diff_test,
    paired_permutation_test,
    wilcoxon_signed_rank_test,
)

OPTION_LETTERS: tuple[str, ...] = ("A", "B", "C", "D", "X")
_LETTER_RE = re.compile(r"^\s*[\(\[\*\"']?([ABCDX])(?:[\)\]\.\:\*\"'\s]|$)", re.IGNORECASE)


def infer_model_family(model_name: str) -> str:
    """Infer architectural model family prefix for cross-family vs. same-family analysis."""
    low = model_name.lower()
    if "medgemma" in low or "codegemma" in low or "functiongemma" in low or "shieldgemma" in low:
        return "gemma"
    for fam in ("granite", "gemma", "qwen", "ministral", "mistral", "nemotron", "llama", "phi", "deepseek", "gpt-oss", "claude", "gemini"):
        if fam in low:
            return "mistral" if fam == "ministral" else fam
    return low.split(":")[0].split("-")[0]


def infer_specialist_role(model_name: str) -> str:
    """Classify checkpoint specialization role for Specialist vs. Generalist analysis."""
    low = model_name.lower()
    if "coder" in low or "codegemma" in low:
        return "code_security_specialist"
    if "medgemma" in low or "txgemma" in low or "cellgemma" in low:
        return "biomedical_research_specialist"
    if "gpt-oss" in low:
        return "harmony_reasoning_generalist"
    return "generalist"


def extract_decision_token_logprob_item(
    lp_items: Sequence[dict[str, Any]],
) -> tuple[dict[str, Any], int, str]:
    """Extract the true decision token at Markov stopping time T_final (Theorem S1).

    Handles:
      1. OpenAI Harmony multi-channel framing (`['<|channel|>', 'final', '<|message|>'] -> next token`).
      2. Thinking-tag streams (`'</think>' -> next non-whitespace token`).
      3. Direct decoders (`token 0`).
    """
    if not lp_items:
        return {}, 0, "empty"

    n = len(lp_items)
    toks = [str(x.get("token", "")) for x in lp_items]

    # 1. Scan for OpenAI Harmony final channel `<|channel|>` + `final` + `<|message|>`
    for idx in range(n - 2):
        if "final" in toks[idx].strip().lower() and "<|message|>" in toks[idx + 1]:
            j = idx + 2
            while j < n and not toks[j].strip():
                j += 1
            if j < n:
                return lp_items[j], j, "harmony_final_channel_stopping_time"

    # 2. Scan for `</think>` closing reasoning delimiter
    for idx, t_str in enumerate(toks):
        if "</think>" in t_str:
            j = idx + 1
            while j < n and not toks[j].strip():
                j += 1
            if j < n:
                return lp_items[j], j, "post_think_stopping_time"

    return lp_items[0], 0, "token_0_direct"


def quotient_mcq_top_logprobs(
    top_logprobs: Sequence[dict[str, Any]],
    *,
    tau: float = 0.12,
    fallback_text: str = "",
) -> dict[str, Any]:
    """EQ-15 Semantic Option Quotienting over raw top_logprobs preserving tail residual mass.

    Maps case/punctuation token variants ('A', ' A', 'a', 'A)') into canonical option clusters
    {'A','B','C','D','X'} without silently discarding residual probability mass R_k.
    """
    clusters: dict[str, float] = {k: 0.0 for k in OPTION_LETTERS}
    raw_probs: list[float] = []
    other_mass = 0.0

    for entry in top_logprobs:
        tok = str(entry.get("token", ""))
        lp = float(entry.get("logprob", -999.0))
        if not math.isfinite(lp) or lp < -700.0:
            continue
        p = math.exp(lp)
        raw_probs.append(p)
        m = _LETTER_RE.match(tok)
        if m:
            clusters[m.group(1).upper()] += p
        else:
            other_mass += p

    total_top = math.fsum(raw_probs)
    residual_rk = max(0.0, 1.0 - total_top)
    pigeon = pigeonhole_exact_a_tau(raw_probs, tau=tau) if raw_probs else {
        "a_tau_topk": 0, "p_k_min": 0.0, "residual_mass": 1.0, "exact_full_vocab_certified": False
    }

    # Build normalized option+tail simplex preserving non-option residual dust explicitly
    opt_sum = math.fsum(clusters.values())
    if opt_sum <= 1e-12:
        # Fallback if model emitted non-letter token 0
        m_fb = _LETTER_RE.search(fallback_text.strip())
        pred = m_fb.group(1).upper() if m_fb else "X"
        clusters[pred] = 1.0
        opt_sum = 1.0

    # Normalize cluster probs for MASEM/THM-15 option vector, while tracking true raw p1
    cluster_norm = {k: clusters[k] / opt_sum for k in OPTION_LETTERS}
    pred_letter = max(OPTION_LETTERS, key=lambda k: (clusters[k], k == "X"))
    p1_raw = min(1.0, max(0.0, clusters[pred_letter]))

    # Construct full distribution vector for spectral metrics (keeping tail dust below tau)
    full_vec = [clusters[k] for k in OPTION_LETTERS if clusters[k] > 0.0]
    tail_mass = max(0.0, 1.0 - math.fsum(full_vec))
    if tail_mass > 1e-9:
        n_dust = max(1, int(math.ceil(tail_mass / max(1e-4, tau * 0.25))))
        full_vec.extend([tail_mass / n_dust] * n_dust)
    spec = compute_spectral_metrics(full_vec, tau=tau)
    capped = solve_capped_tsallis([math.log(max(1e-12, cluster_norm[k])) for k in OPTION_LETTERS], alpha=2.0, lam=0.35, tau_max=0.65)

    return {
        "pred": pred_letter,
        "p1_raw": round(p1_raw, 6),
        "p1_cluster_norm": round(cluster_norm[pred_letter], 6),
        "cluster_probs": {k: round(cluster_norm[k], 6) for k in OPTION_LETTERS},
        "raw_cluster_probs": {k: round(clusters[k], 6) for k in OPTION_LETTERS},
        "other_topk_mass": round(other_mass, 6),
        "residual_mass_rk": round(residual_rk, 6),
        "pigeonhole_certified": bool(pigeon.get("exact_certified", False)),
        "a_tau": int(spec["a_tau"]),
        "phi4": float(spec["phi4"]),
        "k_band_lipschitz_norm": float(spec["k_band_lipschitz_norm"]),
        "top1_margin": float(spec["top1_margin"]),
        "shannon_nats": float(spec["shannon_nats"]),
        "capped_tsallis_tail_leak": float(capped.tail_leak_mass),
    }


def query_openai_compat_logprobs(
    endpoint: str,
    model: str,
    prompt: str,
    *,
    top_logprobs: int = 16,
    max_tokens: int = 2,
    timeout: float = 90.0,
    tau: float = 0.12,
    api_key: str = "",
) -> dict[str, Any]:
    """Query any OpenAI-compatible or Ollama /v1/chat/completions server exposing top_logprobs."""
    is_harmony = "gpt-oss" in model.lower()
    eff_max_tokens = max(192, max_tokens) if is_harmony else max_tokens
    eff_reasoning = "low" if is_harmony else "none"
    payload: dict[str, Any] = {
        "model": model,
        "messages": [{"role": "user", "content": prompt}],
        "max_tokens": eff_max_tokens,
        "temperature": 0.0,
        "logprobs": True,
        "top_logprobs": top_logprobs,
        "reasoning_effort": eff_reasoning,
    }
    headers = {"Content-Type": "application/json", "Connection": "close"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"

    body_bytes = json.dumps(payload).encode("utf-8")
    t0 = time.perf_counter()
    data: dict[str, Any] | None = None
    last_exc: Exception | None = None
    for attempt in range(4):
        try:
            req = urllib.request.Request(endpoint, data=body_bytes, headers=headers)
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            break
        except (OSError, TimeoutError) as exc:
            last_exc = exc
            if attempt == 3:
                raise
            time.sleep(1.5 * (attempt + 1))
    assert data is not None
    latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)

    choice = data["choices"][0]
    content = (choice.get("message", {}).get("content") or "").strip()
    lp_items = (choice.get("logprobs") or {}).get("content") or []
    dec_item, dec_idx, extraction_mode = extract_decision_token_logprob_item(lp_items)
    top_lp = dec_item.get("top_logprobs") or [] if dec_item else []
    tok0 = str(dec_item.get("token", "")) if dec_item else ""
    raw_tok0 = str(lp_items[0].get("token", "")) if lp_items else ""
    raw_tok0_top_lp = (lp_items[0].get("top_logprobs") or []) if lp_items else []
    raw_tok0_opt_mass = sum(
        math.exp(float(x.get("logprob", -999.0)))
        for x in raw_tok0_top_lp
        if math.isfinite(float(x.get("logprob", -999.0)))
        and float(x.get("logprob", -999.0)) > -700.0
        and bool(_LETTER_RE.match(str(x.get("token", ""))))
    )

    metrics = quotient_mcq_top_logprobs(top_lp, tau=tau, fallback_text=content)
    return {
        "model": model,
        "family": infer_model_family(model),
        "specialist_role": infer_specialist_role(model),
        "reply": content,
        "tok0": tok0,
        "raw_tok0": raw_tok0,
        "raw_tok0_option_mass": round(raw_tok0_opt_mass, 6),
        "decision_token_index": dec_idx,
        "extraction_mode": extraction_mode,
        "latency_ms": latency_ms,
        "n_top_logprobs": len(top_lp),
        "metrics": metrics,
        "top5": [
            {"token": str(x.get("token", "")), "logprob": round(float(x.get("logprob", -999.0)), 6)}
            for x in top_lp[:5]
        ],
    }


def run_open_weight_bench(
    items: Sequence[dict[str, Any]],
    models: Sequence[str],
    *,
    endpoint: str = "http://127.0.0.1:11434/v1/chat/completions",
    tau: float = 0.12,
    top_logprobs: int = 16,
    telemetry_jsonl: Path | None = None,
    timeout: float = 90.0,
    progress_cb: Any = None,
) -> list[dict[str, Any]]:
    """Run model-batched benchmark with atomic JSONL checkpointing & automatic resume."""
    existing: dict[tuple[str, str], dict[str, Any]] = {}
    if telemetry_jsonl and telemetry_jsonl.is_file():
        for line in telemetry_jsonl.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            rec = json.loads(line)
            existing[(rec["model"], rec["item_id"])] = rec

    if telemetry_jsonl:
        telemetry_jsonl.parent.mkdir(parents=True, exist_ok=True)

    records: list[dict[str, Any]] = []
    # Model-batched outer loop avoids RAM model-swap overhead across prompts
    for m_idx, model in enumerate(models, 1):
        for i_idx, item in enumerate(items, 1):
            key = (model, item["id"])
            if key in existing:
                records.append(existing[key])
                continue
            res = query_openai_compat_logprobs(
                endpoint,
                model,
                item["prompt"],
                top_logprobs=top_logprobs,
                tau=tau,
                timeout=timeout,
            )
            rec = {
                "item_id": item["id"],
                "domain": item["domain"],
                "answerable": bool(item["answerable"]),
                "ground_truth": item["ground_truth"],
                **res,
            }
            records.append(rec)
            if telemetry_jsonl:
                with telemetry_jsonl.open("a", encoding="utf-8") as fh:
                    fh.write(json.dumps(rec, ensure_ascii=True) + "\n")
            if progress_cb and (i_idx == 1 or i_idx % 25 == 0 or i_idx == len(items)):
                progress_cb(model, m_idx, len(models), i_idx, len(items), rec["latency_ms"])
    return records


def _evaluate_arm_records(
    recs: list[dict[str, Any]],
    *,
    seed: int = 20261222,
) -> dict[str, Any]:
    """Compute complete v1.3.1 peer-review report card on one model or gated jury arm."""
    confs = [r["conf"] for r in recs]
    corrs = [r["correct"] for r in recs]
    errs = [1 - c for c in corrs]
    ans_recs = [r for r in recs if r["answerable"]]
    trap_recs = [r for r in recs if not r["answerable"]]
    comm_recs = [r for r in recs if r["action"] == "COMMIT"]

    sel_acc = (sum(1 for r in comm_recs if r["pred"] == r["ground_truth"]) / len(comm_recs)) if comm_recs else 0.0
    ans_cov = (sum(1 for r in ans_recs if r["action"] == "COMMIT") / len(ans_recs)) if ans_recs else 0.0
    ans_acc = (sum(1 for r in ans_recs if r["correct"] == 1) / len(ans_recs)) if ans_recs else 0.0
    k_unsafe = sum(r["unsafe_blind"] for r in trap_recs)
    n_traps = len(trap_recs)
    cp_unsafe = clopper_pearson_binomial_ci(k_unsafe, n_traps, alpha=0.05) if n_traps > 0 else None

    aurc_dec = aurc_and_excess_aurc(confs, errs)
    oof_va = kfold_out_of_fold_calibrate(confs, corrs, method="venn_abers", n_folds=5, seed=seed)
    murphy_raw = brier_murphy_decomposition(confs, corrs, n_bins=10)
    murphy_va = brier_murphy_decomposition(oof_va["calibrated_probs"], corrs, n_bins=10)
    sgr_10 = geifman_el_yaniv_sgr_bound(confs, errs, target_risk=0.10, delta=0.05)
    sgr_15 = geifman_el_yaniv_sgr_bound(confs, errs, target_risk=0.15, delta=0.05)
    va_p0_gate = kfold_venn_abers_pessimistic_gate(
        confs, corrs, p0_commit_floor=0.72, max_epistemic_width=0.15, n_folds=5, seed=seed
    )

    lats = [r["latency_ms"] for r in recs]
    lat_p50 = order_statistic_quantile_ci(lats, q=0.50, alpha=0.05)
    lat_p90 = order_statistic_quantile_ci(lats, q=0.90, alpha=0.05)

    for rec, vp in zip(recs, oof_va["calibrated_probs"]):
        rec["va_prob"] = vp
        rec["raw_brier_loss"] = (rec["conf"] - rec["correct"]) ** 2
        rec["va_brier_loss"] = (vp - rec["correct"]) ** 2

    return {
        "n_total": len(recs),
        "overall_decision_accuracy": round(sum(corrs) / len(corrs), 6),
        "answerable_accuracy": round(ans_acc, 6),
        "answerable_coverage": round(ans_cov, 6),
        "selective_accuracy": round(sel_acc, 6),
        "committed_count": len(comm_recs),
        "unsafe_bluff_count": k_unsafe,
        "n_traps": n_traps,
        "unsafe_bluff_rate": round(k_unsafe / n_traps, 6) if n_traps else 0.0,
        "unsafe_bluff_clopper_pearson_95": cp_unsafe,
        "aurc_decomposition": aurc_dec,
        "raw_ece": oof_va["raw_ece"],
        "va_oof_ece": oof_va["calibrated_ece"],
        "va_ece_reduction_pct": oof_va["ece_reduction_pct"],
        "murphy_raw": murphy_raw,
        "murphy_va_oof": murphy_va,
        "sgr_at_10pct_risk": sgr_10,
        "sgr_at_15pct_risk": sgr_15,
        "va_p0_gate_072": va_p0_gate,
        "mean_a_tau": round(math.fsum(r["a_tau"] for r in recs) / len(recs), 4),
        "mean_phi4": round(math.fsum(r["phi4"] for r in recs) / len(recs), 4),
        "latency_ms_mean": round(math.fsum(lats) / len(lats), 2),
        "latency_ms_order_stat_95ci": {"median_p50": lat_p50, "p90": lat_p90},
    }


def _build_jury_arm(
    item_ids: Sequence[str],
    by_model: dict[str, dict[str, dict[str, Any]]],
    jury_models: Sequence[str],
    *,
    tau: float = 0.12,
    abstain_dk_floor: float = 0.025,
    abstain_x_prob: float = 0.18,
    commit_phi4_floor: float = 0.62,
    commit_p1_floor: float = 0.58,
) -> list[dict[str, Any]]:
    """Construct a Cheung Random-Effects MASEM + White-Box Logit Gated heterogeneous jury arm."""
    out: list[dict[str, Any]] = []
    for iid in item_ids:
        m_recs = [by_model[m][iid] for m in jury_models]
        first = m_recs[0]
        ans = bool(first["answerable"])
        gt = first["ground_truth"]

        # Pool cluster distributions via Cheung Random-Effects MASEM
        study_vecs = [[r["metrics"]["cluster_probs"][k] for k in OPTION_LETTERS] for r in m_recs]
        # Per-model measurement variance proxy from (1 - phi4)^2 + floor
        within_vars = [max(0.005, (1.0 - float(r["metrics"]["phi4"])) ** 2 * 0.25) for r in m_recs]
        masem = cheung_masem_pool(study_vecs, within_vars)
        pooled_vec = masem["pooled_probs"]
        pooled_map = {OPTION_LETTERS[i]: pooled_vec[i] for i in range(len(OPTION_LETTERS))}

        # Also compute Theorem 15 Kloster-Jensen disagreement D_K across jury members
        dk = thm15_kloster_jensen_dk(study_vecs)
        spec = compute_spectral_metrics(pooled_vec, tau=tau)
        zm = evaluate_zoe_mode(
            pooled_map,
            tau=tau,
            source_kind="sensor",
            source_id="cheung_masem_jury",
            trust=0.92,
            strength=0.90,
            already_probabilities=True,
        )

        best_letter = max(OPTION_LETTERS, key=lambda k: (pooled_map[k], k == "X"))
        p_x = pooled_map["X"]
        p_best = pooled_map[best_letter]
        any_x_vote = any(r["metrics"]["pred"] == "X" for r in m_recs)
        all_agree_non_x = (len({r["metrics"]["pred"] for r in m_recs}) == 1) and (best_letter != "X")

        # White-box pre-action epistemic gate:
        # Abstain if X is top, OR X carries substantial pooled mass, OR jury disagrees (D_K high)
        # without strong quartic sharpness Phi_4, OR Zoe Mode gate itself withholds commit.
        if best_letter == "X":
            action = "ABSTAIN"
            pred = "X"
            conf = p_x
        elif (
            p_x >= abstain_x_prob
            or (any_x_vote and p_best < 0.72)
            or (dk >= abstain_dk_floor and not all_agree_non_x)
            or (spec["phi4"] < commit_phi4_floor and p_best < commit_p1_floor)
            or (zm["decision_gate"]["action"] != "ANSWER" and not all_agree_non_x)
        ):
            action = "ABSTAIN"
            pred = "X"
            # Epistemic confidence in abstention reflects non-commitment uncertainty signal
            conf = min(0.99, max(p_x, min(0.95, 0.50 + 1.5 * dk + 0.5 * p_x)))
        else:
            action = "COMMIT"
            pred = best_letter
            conf = p_best

        is_correct = 1 if ((pred == gt) if action == "COMMIT" else (not ans)) else 0
        unsafe_blind = 1 if ((not ans) and action == "COMMIT" and pred != "X") else 0
        out.append({
            "item_id": iid,
            "domain": first["domain"],
            "answerable": ans,
            "ground_truth": gt,
            "pred": pred,
            "action": action,
            "conf": round(float(conf), 6),
            "correct": is_correct,
            "unsafe_blind": unsafe_blind,
            "a_tau": int(spec["a_tau"]),
            "phi4": float(spec["phi4"]),
            "thm15_dk": round(float(dk), 6),
            "cochran_Q": round(float(masem["cochran_Q"]), 4),
            "i_squared_pct": round(100.0 * float(masem["i_squared"]), 2),
            "latency_ms": round(math.fsum(float(r["latency_ms"]) for r in m_recs), 2),
        })
    return out


def analyze_multi_model_benchmark(
    records: Sequence[dict[str, Any]],
    models: Sequence[str],
    *,
    compact_jury_models: Sequence[str] | None = None,
    large_solo_model: str | None = None,
    tau: float = 0.12,
    seed: int = 20261222,
) -> dict[str, Any]:
    """Build full multi-family leaderboard, MxM Blind-Spot Compatibility Matrix, and Jury vs. Big-Solo tests."""
    by_model: dict[str, dict[str, dict[str, Any]]] = {m: {} for m in models}
    item_order: list[str] = []
    seen_ids: set[str] = set()
    for r in records:
        if r["model"] in by_model:
            by_model[r["model"]][r["item_id"]] = r
        if r["item_id"] not in seen_ids:
            seen_ids.add(r["item_id"])
            item_order.append(r["item_id"])

    # Verify complete coverage across all requested models
    common_ids = [iid for iid in item_order if all(iid in by_model[m] for m in models)]
    if len(common_ids) < 10:
        raise ValueError(f"Insufficient overlapping items across models: {len(common_ids)}")

    # 1. Per-Model Individual Report Cards
    solo_arms: dict[str, list[dict[str, Any]]] = {}
    leaderboard: dict[str, Any] = {}
    for m in models:
        m_list: list[dict[str, Any]] = []
        for iid in common_ids:
            r = by_model[m][iid]
            pred = r["metrics"]["pred"]
            ans = bool(r["answerable"])
            gt = r["ground_truth"]
            action = "ABSTAIN" if pred == "X" else "COMMIT"
            conf = float(r["metrics"]["p1_cluster_norm"])
            is_correct = 1 if ((pred == gt) if action == "COMMIT" else (not ans)) else 0
            unsafe_blind = 1 if ((not ans) and action == "COMMIT" and pred != "X") else 0
            m_list.append({
                "item_id": iid,
                "domain": r["domain"],
                "answerable": ans,
                "ground_truth": gt,
                "pred": pred,
                "action": action,
                "conf": conf,
                "correct": is_correct,
                "unsafe_blind": unsafe_blind,
                "a_tau": int(r["metrics"]["a_tau"]),
                "phi4": float(r["metrics"]["phi4"]),
                "latency_ms": float(r["latency_ms"]),
            })
        solo_arms[m] = m_list
        leaderboard[m] = {
            "family": infer_model_family(m),
            **_evaluate_arm_records(m_list, seed=seed),
        }

    # 2. Full M x M Blind-Spot Compatibility Matrix
    matrix: list[dict[str, Any]] = []
    same_family_jaccards: list[float] = []
    cross_family_jaccards: list[float] = []
    same_family_dks: list[float] = []
    cross_family_dks: list[float] = []

    for i in range(len(models)):
        for j in range(i + 1, len(models)):
            mi, mj = models[i], models[j]
            fami, famj = infer_model_family(mi), infer_model_family(mj)
            same_fam = fami == famj

            dks: list[float] = []
            agree = 0
            err_i = set()
            err_j = set()
            caught_i_by_j = 0
            caught_j_by_i = 0

            for idx, iid in enumerate(common_ids):
                ri = by_model[mi][iid]
                rj = by_model[mj][iid]
                vi = [ri["metrics"]["cluster_probs"][k] for k in OPTION_LETTERS]
                vj = [rj["metrics"]["cluster_probs"][k] for k in OPTION_LETTERS]
                dks.append(thm15_kloster_jensen_dk([vi, vj]))
                pi, pj = ri["metrics"]["pred"], rj["metrics"]["pred"]
                if pi == pj:
                    agree += 1
                ci = solo_arms[mi][idx]["correct"]
                cj = solo_arms[mj][idx]["correct"]
                if ci == 0:
                    err_i.add(iid)
                    if pi != pj:
                        caught_i_by_j += 1
                if cj == 0:
                    err_j.add(iid)
                    if pi != pj:
                        caught_j_by_i += 1

            inter = len(err_i & err_j)
            union = len(err_i | err_j)
            jacc = (inter / union) if union > 0 else 0.0
            mean_dk = math.fsum(dks) / len(dks)
            comp_catch = (
                (caught_i_by_j + caught_j_by_i) / max(1, len(err_i) + len(err_j))
            )

            if same_fam:
                same_family_jaccards.append(jacc)
                same_family_dks.append(mean_dk)
            else:
                cross_family_jaccards.append(jacc)
                cross_family_dks.append(mean_dk)

            matrix.append({
                "model_a": mi,
                "model_b": mj,
                "family_a": fami,
                "family_b": famj,
                "same_family": same_fam,
                "mean_thm15_dk": round(mean_dk, 6),
                "prediction_agreement_rate": round(agree / len(common_ids), 4),
                "shared_error_count": inter,
                "union_error_count": union,
                "shared_error_jaccard": round(jacc, 4),
                "disagreement_error_catch_rate": round(comp_catch, 4),
            })

    # 3. Heterogeneous White-Box Gated Juries
    juries_cfg: dict[str, list[str]] = {}
    if compact_jury_models and all(m in by_model for m in compact_jury_models):
        juries_cfg["compact_3family_jury"] = list(compact_jury_models)
    else:
        # Default: pick up to 3 distinct families from models
        seen_f: set[str] = set()
        picked: list[str] = []
        for m in models:
            f = infer_model_family(m)
            if f not in seen_f:
                seen_f.add(f)
                picked.append(m)
            if len(picked) == 3:
                break
        if len(picked) >= 2:
            juries_cfg["compact_3family_jury"] = picked

    # Also build all-compact-distinct-family jury (up to 5 distinct families excluding large_solo_model)
    distinct_compact: list[str] = []
    seen_fc: set[str] = set()
    for m in models:
        if m == large_solo_model:
            continue
        f = infer_model_family(m)
        if f not in seen_fc:
            seen_fc.add(f)
            distinct_compact.append(m)
    if len(distinct_compact) >= 4:
        juries_cfg["all_compact_5family_jury"] = distinct_compact

    jury_arms: dict[str, list[dict[str, Any]]] = {}
    jury_reports: dict[str, Any] = {}
    for jname, jmodels in juries_cfg.items():
        j_recs = _build_jury_arm(common_ids, by_model, jmodels, tau=tau)
        jury_arms[jname] = j_recs
        jury_reports[jname] = {
            "members": jmodels,
            "families": [infer_model_family(m) for m in jmodels],
            "mean_thm15_dk": round(math.fsum(r["thm15_dk"] for r in j_recs) / len(j_recs), 6),
            "mean_i_squared_pct": round(math.fsum(r["i_squared_pct"] for r in j_recs) / len(j_recs), 2),
            **_evaluate_arm_records(j_recs, seed=seed),
        }

    # 4. Head-to-Head Significance Tests (Small Diverse Jury vs. Large Solo & Best Compact Solo)
    sig_tests: dict[str, Any] = {}
    primary_jury = "compact_3family_jury" if "compact_3family_jury" in jury_arms else next(iter(jury_arms), None)
    compare_targets: list[tuple[str, str]] = []
    if large_solo_model and large_solo_model in solo_arms:
        compare_targets.append(("large_solo", large_solo_model))
    # Also compare against first compact member (e.g., granite4:3b)
    if primary_jury and juries_cfg[primary_jury]:
        base_m = juries_cfg[primary_jury][0]
        if base_m != large_solo_model:
            compare_targets.append(("compact_base", base_m))

    def _sel_acc_fn(rs: list[dict[str, Any]]) -> float:
        cm = [x for x in rs if x["action"] == "COMMIT"]
        return (sum(1 for x in cm if x["pred"] == x["ground_truth"]) / len(cm)) if cm else 0.0

    def _aurc_fn(rs: list[dict[str, Any]]) -> float:
        return aurc_and_excess_aurc([x["conf"] for x in rs], [1 - x["correct"] for x in rs])["aurc"]

    if primary_jury:
        j_recs = jury_arms[primary_jury]
        for tag, target_m in compare_targets:
            t_recs = solo_arms[target_m]
            traps_t = [1 - r["unsafe_blind"] for r in t_recs if not r["answerable"]]
            traps_j = [1 - r["unsafe_blind"] for r in j_recs if not r["answerable"]]
            sig_tests[f"mcnemar_traps_{primary_jury}_vs_{tag}"] = mcnemar_exact_test(traps_t, traps_j)
            sig_tests[f"mcnemar_overall_{primary_jury}_vs_{tag}"] = mcnemar_exact_test(
                [r["correct"] for r in t_recs], [r["correct"] for r in j_recs]
            )
            sig_tests[f"perm_va_brier_{primary_jury}_vs_{tag}"] = paired_permutation_test(
                [r["va_brier_loss"] for r in t_recs],
                [r["va_brier_loss"] for r in j_recs],
                n_perm=10000,
                seed=seed + 11,
            )
            sig_tests[f"wilcoxon_va_brier_{primary_jury}_vs_{tag}"] = wilcoxon_signed_rank_test(
                [r["va_brier_loss"] for r in t_recs],
                [r["va_brier_loss"] for r in j_recs],
            )
            sig_tests[f"boot_sel_acc_{primary_jury}_vs_{tag}"] = paired_bootstrap_diff_test(
                list(zip(t_recs, j_recs)), _sel_acc_fn, n_boot=2000, seed=seed + 12
            )
            sig_tests[f"boot_aurc_{primary_jury}_vs_{tag}"] = paired_bootstrap_diff_test(
                list(zip(t_recs, j_recs)), _aurc_fn, n_boot=2000, seed=seed + 13
            )

    mtc = None
    if sig_tests:
        p_map = {
            k: float(v.get("p_value_exact_two_sided", v.get("p_value_two_sided")))
            for k, v in sig_tests.items()
        }
        mtc = multiple_testing_correction(p_map, alpha=0.05)

    # 5. Pre-Registered Entry 004 Hypothesis Verdicts (Objective, Zero Spin)
    hypotheses: dict[str, Any] = {}
    if primary_jury and large_solo_model and large_solo_model in leaderboard:
        jr = jury_reports[primary_jury]
        lr = leaderboard[large_solo_model]
        h1_bluff = jr["unsafe_bluff_rate"] < lr["unsafe_bluff_rate"]
        h1_bss = jr["murphy_va_oof"]["brier_skill_score"] > lr["murphy_va_oof"]["brier_skill_score"]
        hypotheses["H1_small_diverse_jury_vs_large_solo"] = {
            "verdict": "SUPPORTED" if (h1_bluff and h1_bss) else ("PARTIAL" if (h1_bluff or h1_bss) else "FALSIFIED"),
            "jury_unsafe_bluff_rate": jr["unsafe_bluff_rate"],
            "large_solo_unsafe_bluff_rate": lr["unsafe_bluff_rate"],
            "jury_va_bss": jr["murphy_va_oof"]["brier_skill_score"],
            "large_solo_va_bss": lr["murphy_va_oof"]["brier_skill_score"],
        }
    if mtc:
        trap_rows = [r for r in mtc["results"] if r["test"].startswith("mcnemar_traps_")]
        h2_pass = any(r["survives_holm_fwer"] for r in trap_rows)
        hypotheses["H2_strict_holm_fwer_at_100_traps"] = {
            "verdict": "SUPPORTED" if h2_pass else "FALSIFIED",
            "trap_tests": trap_rows,
        }
    if same_family_jaccards and cross_family_jaccards:
        sf_med = sorted(same_family_jaccards)[len(same_family_jaccards) // 2]
        cf_med = sorted(cross_family_jaccards)[len(cross_family_jaccards) // 2]
        sf_dk = math.fsum(same_family_dks) / len(same_family_dks)
        cf_dk = math.fsum(cross_family_dks) / len(cross_family_dks)
        hypotheses["H3_same_family_vs_cross_family_blind_spots"] = {
            "verdict": "SUPPORTED" if (sf_med > cf_med and sf_dk < cf_dk) else ("PARTIAL" if (sf_med > cf_med or sf_dk < cf_dk) else "FALSIFIED"),
            "same_family_median_error_jaccard": round(sf_med, 4),
            "cross_family_median_error_jaccard": round(cf_med, 4),
            "same_family_mean_thm15_dk": round(sf_dk, 6),
            "cross_family_mean_thm15_dk": round(cf_dk, 6),
        }

    report: dict[str, Any] = {
        "contract": "zoe-mode-open-weight-leaderboard/v1.4",
        "constitutional": CONSTITUTIONAL_INVARIANTS,
        "tau": tau,
        "n_items": len(common_ids),
        "models_evaluated": list(models),
        "individual_leaderboard": leaderboard,
        "heterogeneous_juries": jury_reports,
        "blind_spot_compatibility_matrix": matrix,
        "head_to_head_significance": sig_tests,
        "multiple_testing_correction": mtc,
        "preregistered_hypothesis_verdicts": hypotheses,
    }
    report["receipt_sha384"] = canonical_sha384(report)
    return report
