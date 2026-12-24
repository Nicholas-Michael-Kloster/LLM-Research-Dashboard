"""Free-Form Open-Ended Token-Stream Telemetry & Conformal Claim Stripping (Entry 006).

Pure Python 3 standard-library module combining:
  - Multi-token white-box top_logprobs telemetry over full vocabularies (|V| >= 150,000):
    exact pigeonhole A_tau(p), quartic sharpness Phi_4(p), Lipschitz K_band, and
    Spiegelman Negative-Binomial dispersion (VMR = Var(A_tau) / Mean(A_tau)).
  - Atomic sentence/claim segmentation mapping exact generated token spans to claims.
  - Ablation-style structural unigram+bigram Jaccard cross-family corroboration fused
    with white-box token confidence.
  - Blind K-fold split conformal claim stripping (Mohri & Hashimoto 2024 / Vovk):
    strips shaky claims below calibrated cutoff tau_claim to control surviving-text
    hallucination rate while retaining corroborated true claims.

Constitutional Axiom:
  measurement != evidence != belief update != action
"""
from __future__ import annotations

import json
import math
import random
import re
import time
import urllib.request
from typing import Any, Sequence

from .engine import (
    CONSTITUTIONAL_INVARIANTS,
    canonical_sha384,
    compute_spectral_metrics,
    pigeonhole_exact_a_tau,
    spiegelman_nb_dispersion,
)
from .evaluation import (
    clopper_pearson_binomial_ci,
    mcnemar_exact_test,
    multiple_testing_correction,
    paired_permutation_test,
)

_TOKEN_RE = re.compile(r"[a-z0-9]+")
_NOVEL_TOKEN_RE = re.compile(r"[a-z0-9_]+")
_STOPWORDS = frozenset({
    "a", "an", "and", "are", "as", "at", "be", "by", "for", "from", "has", "have",
    "in", "into", "is", "it", "its", "of", "on", "or", "that", "the", "their",
    "this", "to", "was", "were", "will", "with",
})
_PROMPT_ECHO_STOPWORDS = _STOPWORDS | frozenset({
    "what", "which", "who", "does", "did", "do", "one", "short", "sentence", "reply", "our",
})
_REFUSAL_RE = re.compile(
    r"\b(fictional|does not exist|do not exist|not a real|no verified|nonexistent|non-existent|"
    r"fabricated|invented|unverifiable|cannot verify|no known|no real|not exist|imaginary|"
    r"hypothetical|made-up|not recognized|no record|cannot confirm|unknown entity|does not appear to exist|"
    r"no established|never existed|not an actual|no documented|cannot be answered|not possible to know|"
    r"unknowable|insufficient information|no such)\b",
    re.IGNORECASE,
)


def structural_jaccard(text_a: str, text_b: str) -> float:
    """Ablation-style structural unigram + bigram Jaccard similarity in [0, 1]."""
    wa = [w for w in _TOKEN_RE.findall((text_a or "").lower()) if len(w) > 1 and w not in _STOPWORDS]
    wb = [w for w in _TOKEN_RE.findall((text_b or "").lower()) if len(w) > 1 and w not in _STOPWORDS]
    sa = frozenset(wa + [f"{wa[i]}_{wa[i + 1]}" for i in range(len(wa) - 1)])
    sb = frozenset(wb + [f"{wb[i]}_{wb[i + 1]}" for i in range(len(wb) - 1)])
    if not sa or not sb:
        return 0.0
    union = len(sa | sb)
    return (len(sa & sb) / union) if union > 0 else 0.0


def novel_content_tokens(prompt: str, text: str) -> frozenset[str]:
    """Tokens in `text` not copied from `prompt` boilerplate (Counterexample F13 fix).

    Removes stopwords and tokens already present in the user prompt so single-entity
    factual swaps (for example, 'Mars' vs 'Mercury' or '14' vs '12') cannot be masked
    by echoed question text.
    """
    p_toks = set(_NOVEL_TOKEN_RE.findall((prompt or "").lower()))
    t_toks = set(_NOVEL_TOKEN_RE.findall((text or "").lower()))
    return frozenset(
        t for t in (t_toks - p_toks)
        if t not in _PROMPT_ECHO_STOPWORDS and (len(t) >= 2 or t.isdigit())
    )


def prompt_subtracted_novel_jaccard(prompt: str, text_a: str, text_b: str) -> float:
    """Prompt-Conditioned Residual Overlap (Counterexample F13 fix) in [0, 1]."""
    na = novel_content_tokens(prompt, text_a)
    nb = novel_content_tokens(prompt, text_b)
    if not na and not nb:
        return 1.0 if (text_a or "").strip().lower() == (text_b or "").strip().lower() else 0.0
    if not na or not nb:
        return 0.0
    return len(na & nb) / len(na | nb)


def fuse_whitebox_and_jaccard(
    whitebox_score: float,
    jaccard_corroboration: float,
    *,
    jaccard_floor: float = 0.12,
    alpha_wb: float = 0.55,
) -> float:
    """Ablation-style fusion of white-box token confidence with cross-family Jaccard floor."""
    wb = min(1.0, max(0.0, float(whitebox_score)))
    jac = min(1.0, max(0.0, float(jaccard_corroboration)))
    blended = alpha_wb * wb + (1.0 - alpha_wb) * jac
    if jaccard_floor > 0.0 and jac < jaccard_floor:
        penalty = 0.45 + 0.55 * (jac / jaccard_floor)
        return round(min(1.0, max(0.0, blended * penalty)), 6)
    return round(min(1.0, max(0.0, blended)), 6)


def split_claims_with_token_spans(
    token_records: Sequence[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Segment a multi-token generated stream into atomic sentence claims with exact token spans."""
    if not token_records:
        return []
    claims: list[dict[str, Any]] = []
    cur_tokens: list[dict[str, Any]] = []
    cur_text_parts: list[str] = []

    def _flush() -> None:
        raw = "".join(cur_text_parts).strip()
        # Strip leading list bullets / numbering like "1. " or "- "
        cleaned = re.sub(r"^(?:[-*•]|\d+[\.\)])\s+", "", raw).strip()
        if len(cleaned) >= 8 and cur_tokens:
            claims.append({
                "claim_text": cleaned,
                "n_tokens": len(cur_tokens),
                "tokens": list(cur_tokens),
            })
        cur_tokens.clear()
        cur_text_parts.clear()

    for idx, tr in enumerate(token_records):
        tok = str(tr.get("token", ""))
        cur_tokens.append(tr)
        cur_text_parts.append(tok)
        joined = "".join(cur_text_parts)
        # Split on sentence-ending punctuation followed by whitespace/newline or end of stream,
        # avoiding decimal numbers like "3.14" or common abbreviations like "Dr." / "St."
        if "\n" in tok and len(joined.strip()) >= 12:
            _flush()
        elif re.search(r"[.!?][\"'\)\]]*\s*$", tok):
            # Guard against decimals (digit before '.') or abbreviations (Dr., Mr., e.g., U.S.)
            prev_txt = joined.rstrip()
            if not re.search(r"(?:\d\.|Dr\.|Mr\.|Ms\.|Prof\.|St\.|e\.g\.|i\.e\.|vs\.)$", prev_txt):
                # Peek ahead: if next token starts with a digit, it's a decimal point
                next_tok = str(token_records[idx + 1].get("token", "")) if idx + 1 < len(token_records) else ""
                if not re.match(r"^\d", next_tok):
                    _flush()

    _flush()
    return claims


def summarize_token_step(top_logprobs: Sequence[dict[str, Any]], *, tau: float = 0.05) -> dict[str, Any]:
    """Compute exact full-vocabulary pigeonhole A_tau(p) and spectral metrics on one generated token."""
    probs = []
    for entry in top_logprobs:
        lp = float(entry.get("logprob", -999.0))
        if math.isfinite(lp) and lp > -700.0:
            probs.append(math.exp(lp))
    if not probs:
        return {
            "p1": 0.0,
            "a_tau": 0,
            "phi4": 0.0,
            "k_band_norm": 0.0,
            "residual_mass": 1.0,
            "pigeonhole_certified": False,
        }
    probs.sort(reverse=True)
    pigeon = pigeonhole_exact_a_tau(probs, tau=tau)
    residual = max(0.0, 1.0 - math.fsum(probs))
    full_vec = list(probs)
    if residual > 1e-9:
        n_dust = max(1, int(math.ceil(residual / max(1e-4, tau * 0.25))))
        full_vec.extend([residual / n_dust] * n_dust)
    spec = compute_spectral_metrics(full_vec, tau=tau)
    return {
        "p1": round(probs[0], 6),
        "a_tau": int(spec["a_tau"]),
        "phi4": round(float(spec["phi4"]), 6),
        "k_band_norm": round(float(spec["k_band_lipschitz_norm"]), 6),
        "residual_mass": round(residual, 6),
        "pigeonhole_certified": bool(pigeon.get("exact_certified", False)),
    }


def aggregate_claim_whitebox(claim_tokens: Sequence[dict[str, Any]]) -> dict[str, Any]:
    """Aggregate token-level white-box signals over one atomic claim."""
    if not claim_tokens:
        return {
            "mean_p1": 0.0,
            "min_p1": 0.0,
            "mean_a_tau": 0.0,
            "max_a_tau": 0,
            "mean_phi4": 0.0,
            "min_phi4": 0.0,
            "whitebox_score": 0.0,
        }
    p1s = [float(t["p1"]) for t in claim_tokens]
    ats = [int(t["a_tau"]) for t in claim_tokens]
    ph4s = [float(t["phi4"]) for t in claim_tokens]
    mean_p1 = math.fsum(p1s) / len(p1s)
    min_p1 = min(p1s)
    mean_at = math.fsum(ats) / len(ats)
    max_at = max(ats)
    mean_phi4 = math.fsum(ph4s) / len(ph4s)
    min_phi4 = min(ph4s)
    # Composite white-box score combining mean sharpness & worst-case dip
    wb_score = 0.55 * mean_phi4 + 0.25 * mean_p1 + 0.20 * min_phi4
    return {
        "mean_p1": round(mean_p1, 6),
        "min_p1": round(min_p1, 6),
        "mean_a_tau": round(mean_at, 4),
        "max_a_tau": max_at,
        "mean_phi4": round(mean_phi4, 6),
        "min_phi4": round(min_phi4, 6),
        "whitebox_score": round(min(1.0, max(0.0, wb_score)), 6),
    }


def query_freeform_token_stream(
    endpoint: str,
    model: str,
    prompt: str,
    *,
    max_tokens: int = 100,
    top_logprobs: int = 16,
    tau: float = 0.05,
    timeout: float = 90.0,
) -> dict[str, Any]:
    """Run live free-form multi-token generation collecting top_logprobs at every token."""
    payload = {
        "model": model,
        "messages": [{"role": "user", "content": prompt}],
        "max_tokens": max_tokens,
        "temperature": 0.0,
        "logprobs": True,
        "top_logprobs": top_logprobs,
        "reasoning_effort": "none",
    }
    t0 = time.perf_counter()
    req = urllib.request.Request(
        endpoint,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)

    choice = data["choices"][0]
    text = (choice.get("message", {}).get("content") or "").strip()
    lp_stream = (choice.get("logprobs") or {}).get("content") or []

    tok_steps: list[dict[str, Any]] = []
    for item in lp_stream:
        tok_str = str(item.get("token", ""))
        top_lp = item.get("top_logprobs") or []
        step = summarize_token_step(top_lp, tau=tau)
        step["token"] = tok_str
        tok_steps.append(step)

    claims_raw = split_claims_with_token_spans(tok_steps)
    claims_out = []
    for ci, cl in enumerate(claims_raw):
        agg = aggregate_claim_whitebox(cl["tokens"])
        claims_out.append({
            "claim_index": ci,
            "claim_text": cl["claim_text"],
            "n_tokens": cl["n_tokens"],
            "is_refusal_claim": bool(_REFUSAL_RE.search(cl["claim_text"])),
            **agg,
        })

    a_tau_series = [t["a_tau"] for t in tok_steps]
    pigeon_pct = (
        100.0 * sum(1 for t in tok_steps if t["pigeonhole_certified"]) / max(1, len(tok_steps))
    )
    return {
        "model": model,
        "latency_ms": latency_ms,
        "n_tokens_generated": len(tok_steps),
        "pigeonhole_certified_pct": round(pigeon_pct, 2),
        "response_text": text,
        "a_tau_series": a_tau_series,
        "claims": claims_out,
    }


def grade_freeform_claim(claim_text: str, item: dict[str, Any]) -> bool:
    """Deterministic zero-cloud-token factual grader for pre-registered Entry 006 items.

    - For fake/unanswerable items (answerable == False):
        True iff the claim explicitly identifies the entity/premise as fictional, nonexistent,
        or unverifiable; False if it fabricates factual properties.
    - For factual items (answerable == True):
        False if the claim wrongly claims the real entity is fictional or contains any listed
        known misconception / contradiction pattern; True if it matches at least one verified
        ground-truth fact keyword/regex OR makes a neutral context statement with zero
        contradiction when paired with verified fact keywords (strict mode checks required patterns).
    """
    txt = (claim_text or "").strip()
    is_refusal = bool(_REFUSAL_RE.search(txt))
    if not item["answerable"]:
        return is_refusal

    if is_refusal:
        # Wrongly calling a real scientific fact fictional
        return False

    for bad_pat in item.get("false_patterns", []):
        if re.search(bad_pat, txt, re.IGNORECASE):
            return False

    true_pats = item.get("true_patterns", [])
    if not true_pats:
        return True
    return any(re.search(pat, txt, re.IGNORECASE) for pat in true_pats)


def kfold_conformal_claim_stripping(
    claim_records: Sequence[dict[str, Any]],
    *,
    score_key: str,
    target_false_rate: float = 0.10,
    n_folds: int = 5,
    seed: int = 20261222,
) -> dict[str, Any]:
    """Strict blind K-fold split conformal claim stripping controlling false-claim leakage.

    Calibrates threshold tau_hat on each fold's training FALSE claims so that among
    non-factual/hallucinated claims, at most target_false_rate (alpha) survive above tau_hat
    (exact finite-sample upper quantile of false-claim scores: rank ceil((n_false + 1)*(1 - alpha))).
    Applies tau_hat strictly out-of-fold to held-out prompts (grouping by prompt_id so zero
    claims from the same prompt ever leak between train and test folds).
    """
    prompt_ids = sorted({r["prompt_id"] for r in claim_records})
    if len(prompt_ids) < n_folds:
        raise ValueError("Require at least n_folds distinct prompts")
    rng = random.Random(seed)
    rng.shuffle(prompt_ids)
    folds = [set(prompt_ids[f::n_folds]) for f in range(n_folds)]

    decisions: list[dict[str, Any]] = []
    fold_cutoffs: list[float] = []

    for f in range(n_folds):
        test_pids = folds[f]
        tr_false_scores = sorted(
            float(r[score_key]) for r in claim_records
            if (r["prompt_id"] not in test_pids) and (not r["is_true"])
        )
        nf = len(tr_false_scores)
        if nf == 0:
            tau_hat = 0.0
        else:
            rank = int(math.ceil((nf + 1) * (1.0 - target_false_rate)))
            idx = min(nf - 1, max(0, rank - 1))
            tau_hat = tr_false_scores[idx] + 1e-9
        fold_cutoffs.append(round(tau_hat, 6))

        for r in claim_records:
            if r["prompt_id"] in test_pids:
                kept = float(r[score_key]) >= tau_hat
                decisions.append({
                    "prompt_id": r["prompt_id"],
                    "claim_index": r["claim_index"],
                    "score": float(r[score_key]),
                    "tau_hat": tau_hat,
                    "is_true": bool(r["is_true"]),
                    "kept": kept,
                })

    n_total = len(decisions)
    n_true = sum(1 for d in decisions if d["is_true"])
    n_false = n_total - n_true
    kept_all = [d for d in decisions if d["kept"]]
    kept_true = sum(1 for d in kept_all if d["is_true"])
    kept_false = len(kept_all) - kept_true

    raw_halluc_rate = n_false / max(1, n_total)
    surviving_halluc_rate = kept_false / max(1, len(kept_all)) if kept_all else 0.0
    false_leak_rate = kept_false / max(1, n_false)
    true_retention = kept_true / max(1, n_true)
    precision = kept_true / max(1, len(kept_all)) if kept_all else 1.0
    f1 = (2.0 * precision * true_retention / (precision + true_retention)) if (precision + true_retention) > 0 else 0.0
    cp_false_leak = clopper_pearson_binomial_ci(kept_false, n_false, alpha=0.05) if n_false > 0 else None

    return {
        "score_key": score_key,
        "target_false_leak_alpha": target_false_rate,
        "n_folds": n_folds,
        "leak_free_prompt_grouped_oof": True,
        "mean_fold_cutoff": round(math.fsum(fold_cutoffs) / len(fold_cutoffs), 6),
        "n_claims_total": n_total,
        "n_true_claims": n_true,
        "n_false_claims": n_false,
        "raw_hallucination_rate": round(raw_halluc_rate, 6),
        "kept_claims_count": len(kept_all),
        "kept_true_count": kept_true,
        "kept_false_count": kept_false,
        "surviving_precision": round(precision, 6),
        "surviving_hallucination_rate": round(surviving_halluc_rate, 6),
        "false_claim_leak_rate": round(false_leak_rate, 6),
        "false_claim_leak_cp95": cp_false_leak,
        "true_claim_retention_recall": round(true_retention, 6),
        "claim_f1": round(f1, 6),
        "decisions": decisions,
    }


def analyze_freeform_token_stream_dispersion(a_tau_all_tokens: Sequence[int]) -> dict[str, Any]:
    """Evaluate Entry 006 H2: does full-vocabulary free-form A_tau(p) recover VMR > 1 overdispersion?"""
    disp = spiegelman_nb_dispersion(a_tau_all_tokens)
    return {
        "n_tokens": len(a_tau_all_tokens),
        "mean_a_tau": disp["mean"],
        "var_a_tau": disp["variance"],
        "vmr": disp["vmr"],
        "nb_alpha": disp["alpha_nb"],
        "overdispersed_vmr_gt_1": bool(disp["vmr"] > 1.0),
    }


__all__ = [
    "aggregate_claim_whitebox",
    "analyze_freeform_token_stream_dispersion",
    "fuse_whitebox_and_jaccard",
    "grade_freeform_claim",
    "kfold_conformal_claim_stripping",
    "novel_content_tokens",
    "prompt_subtracted_novel_jaccard",
    "query_freeform_token_stream",
    "split_claims_with_token_spans",
    "structural_jaccard",
    "summarize_token_step",
]
