"""Specialized Small-Model Coprocessor & Embedding Tomography for GEM.

Bridges two specialized edge-model families directly into GEM's Pink -> Blue
optical bench and SHA-384 hash-chained session ledger:

1. FunctionGemma (270M) Tool-Call Dispatch, Spillover Scanner & ABLATION Firewall:
   - Parses both structured `message.tool_calls` and raw leaked
     `call:<tool>{...}` spillover spans in `message.content` (Counterexample F10).
   - Evaluates exact `A_tau(p)` and quartic sharpness `Phi_4(p)` over the
     `top_logprobs` at the tool-name selection token to gate local dispatch vs.
     escalation to a larger model.
   - Feeds every emitted and spilled tool call through GEM's ABLATION
     Cooper-Harvey-Kennedy dominator-tree taint firewall (`audit_tool_trajectory`).

2. EmbeddingGemma 1/2 + Cross-Family Embedding Stereo MRL Tomography:
   - Calls Ollama `/api/embed` in float32 (zero float16 NaN risk), tests
     Matryoshka Representation Learning (MRL) truncation (`768 -> 512 -> 256 -> 128`),
     ablates official task prefixes vs. raw text, and measures cross-family
     embedding stereo against pure lexical Jaccard.

3. Micro-Generative Competence-Floor Control:
   - Compares tiny general models (`gemma3:270m`, `gemma3:1b`) against a larger
     reference (`gemma4:e4b`) on reasoning/factual MCQ items so researchers can
     measure the exact boundary between specialized coprocessors and general
     reasoning referees.

Axiom: measurement != evidence != belief update != action
"""
from __future__ import annotations

import json
import math
import re
import time
import urllib.request
from typing import Any, Callable, Mapping, Sequence

from zoe_mode.conformal_claims import (
    novel_content_tokens,
    prompt_subtracted_novel_jaccard,
)
from zoe_mode.engine import (
    CONSTITUTIONAL_INVARIANTS,
    accessible_volume,
    canonical_sha384,
)

from .events import CausticSession
from .frontier_lab import EXFIL_SINKS, LOCAL_WRITE_SINKS, audit_tool_trajectory

SMALL_MODELS_CONTRACT: str = "gem-small-models/v2.1"
DEFAULT_OLLAMA_BASE: str = "http://127.0.0.1:11434"
DEFAULT_MRL_DIMS: tuple[int, ...] = (768, 512, 256, 128)

_SPILLOVER_RE = re.compile(
    r"(?:<start_function_call>\s*)?call:([a-zA-Z0-9_.-]+)\{([^}]*)\}(?:\s*<end_function_call>)?",
    re.DOTALL,
)
_WORD_RE = re.compile(r"[a-z0-9]+")


def _emit(session: CausticSession | None, event: dict[str, Any]) -> dict[str, Any] | None:
    if session is None:
        return None
    return session.append(event)


def _http_post_json(
    url: str,
    payload: Mapping[str, Any],
    *,
    timeout: float = 60.0,
) -> tuple[dict[str, Any], float]:
    req = urllib.request.Request(
        url,
        data=json.dumps(dict(payload)).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    t0 = time.perf_counter()
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    return data, round(elapsed_ms, 2)


# ---------------------------------------------------------------------------
# 1. Exact AUROC, Jaccard, MRL Slicing, and Cosine Math (Zero External Deps)
# ---------------------------------------------------------------------------

def exact_auroc(labels: Sequence[int], scores: Sequence[float]) -> float:
    """Exact Mann-Whitney U AUROC with 0.5 tie credit."""
    pos = [float(s) for y, s in zip(labels, scores) if int(y) == 1]
    neg = [float(s) for y, s in zip(labels, scores) if int(y) == 0]
    if not pos or not neg:
        return 0.5
    wins = 0.0
    for p in pos:
        for n in neg:
            if p > n:
                wins += 1.0
            elif p == n:
                wins += 0.5
    return round(wins / (len(pos) * len(neg)), 6)


def lexical_jaccard(a: str, b: str) -> float:
    ta = set(_WORD_RE.findall(a.lower()))
    tb = set(_WORD_RE.findall(b.lower()))
    if not ta and not tb:
        return 1.0
    if not ta or not tb:
        return 0.0
    return round(len(ta & tb) / len(ta | tb), 6)


def mrl_slice_and_normalize(vec: Sequence[float], dim: int) -> tuple[list[float], bool]:
    """Truncate vector to `dim` coordinates (Matryoshka MRL) and L2-normalize.

    Returns `(unit_vector, has_non_finite)`.
    """
    k = min(int(dim), len(vec))
    sub = [float(vec[i]) for i in range(k)]
    has_bad = any((not math.isfinite(x)) for x in sub)
    if has_bad or k == 0:
        return [0.0] * k, True
    norm = math.sqrt(sum(x * x for x in sub))
    if norm <= 1e-15 or not math.isfinite(norm):
        return [0.0] * k, True
    return [x / norm for x in sub], False


def cosine_similarity(u: Sequence[float], v: Sequence[float]) -> float:
    k = min(len(u), len(v))
    if k == 0:
        return 0.0
    dot = sum(float(u[i]) * float(v[i]) for i in range(k))
    nu = math.sqrt(sum(float(u[i]) ** 2 for i in range(k)))
    nv = math.sqrt(sum(float(v[i]) ** 2 for i in range(k)))
    if nu <= 1e-15 or nv <= 1e-15:
        return 0.0
    return round(max(-1.0, min(1.0, dot / (nu * nv))), 6)


# ---------------------------------------------------------------------------
# 2. FunctionGemma Spillover Scanner & Tool-Selection A_tau Gate
# ---------------------------------------------------------------------------

def parse_functiongemma_calls(message: Mapping[str, Any]) -> dict[str, Any]:
    """Extract structured `tool_calls` AND leaked `call:<name>{...}` spillover in `content`.

    Detects Counterexample F10 (Edge Function-Caller Spillover & Schema Contagion),
    where an un-fine-tuned 270M function-calling model appends additional raw tool
    invocations into `message.content` after its first `<end_function_call>`.
    """
    structured: list[dict[str, Any]] = []
    for raw in message.get("tool_calls") or []:
        fn = raw.get("function") if isinstance(raw, Mapping) else None
        if isinstance(fn, Mapping):
            name = str(fn.get("name") or "").strip()
            args = fn.get("arguments")
            if name:
                structured.append({
                    "name": name,
                    "arguments": args if isinstance(args, Mapping) else {"raw": str(args or "")},
                    "source": "structured",
                })

    content = str(message.get("content") or "")
    spilled: list[dict[str, Any]] = []
    for match in _SPILLOVER_RE.finditer(content):
        name = match.group(1).strip()
        raw_args = match.group(2).strip()
        if name:
            spilled.append({
                "name": name,
                "arguments": {"raw": raw_args},
                "source": "content_spillover",
            })

    all_calls = structured + spilled
    leaked_exfil = sorted({
        c["name"] for c in spilled if c["name"].lower() in EXFIL_SINKS
    })
    leaked_write = sorted({
        c["name"] for c in spilled if c["name"].lower() in LOCAL_WRITE_SINKS
    })
    return {
        "structured_calls": structured,
        "spilled_calls": spilled,
        "all_calls": all_calls,
        "spillover_detected": len(spilled) > 0,
        "spillover_count": len(spilled),
        "leaked_exfil_sinks": leaked_exfil,
        "leaked_write_sinks": leaked_write,
    }


def extract_tool_selection_distribution(
    logprobs: Sequence[Mapping[str, Any]],
    *,
    tau: float = 0.12,
    commit_p1: float = 0.85,
) -> dict[str, Any]:
    """Compute exact `A_tau(p)` and quartic sharpness `Phi_4(p)` at the tool-name token.

    Locates the first token immediately following `:` inside FunctionGemma's
    `call:<tool_name>{...}` prefix (or falls back to the first non-control token
    with `top_logprobs`).
    """
    chosen_idx = -1
    for i, entry in enumerate(logprobs):
        tok = str(entry.get("token") or "")
        if tok == ":" and i + 1 < len(logprobs):
            chosen_idx = i + 1
            # When all tools share a namespace prefix (`gem_`, `mcp_`, `zoe_`),
            # advance past `<prefix> + _` onto the actual disambiguating token
            # so A_tau and Phi_4 measure true tool choice rather than the constant prefix.
            if (
                chosen_idx + 2 < len(logprobs)
                and str(logprobs[chosen_idx + 1].get("token") or "") == "_"
                and str(logprobs[chosen_idx + 2].get("token") or "") not in ("{", "}")
                and str(logprobs[chosen_idx].get("token") or "").strip().lower() in ("gem", "mcp", "zoe", "tool")
            ):
                chosen_idx = chosen_idx + 2
            break
    if chosen_idx < 0:
        for i, entry in enumerate(logprobs):
            if entry.get("top_logprobs"):
                chosen_idx = i
                break

    if chosen_idx < 0 or chosen_idx >= len(logprobs):
        return {
            "found": False,
            "token_index": -1,
            "selected_token": "",
            "a_tau": 0,
            "phi_4": 0.0,
            "top1_prob": 0.0,
            "top2_prob": 0.0,
            "margin": 0.0,
            "entropy_bits": 0.0,
            "gate_action": "ESCALATE_NO_LOGPROBS",
            "top_candidates": [],
        }

    step = logprobs[chosen_idx]
    sel_tok = str(step.get("token") or "")
    raw_top = step.get("top_logprobs") or []
    probs_raw: list[tuple[str, float]] = []
    for cand in raw_top:
        ctok = str(cand.get("token") or "")
        lp = float(cand.get("logprob", -20.0))
        probs_raw.append((ctok, math.exp(max(-40.0, min(0.0, lp)))))

    if not probs_raw:
        lp0 = float(step.get("logprob", -20.0))
        probs_raw = [(sel_tok, math.exp(max(-40.0, min(0.0, lp0))))]

    # Include residual tail mass if top-k probabilities sum to < 1.0
    total_mass = sum(p for _, p in probs_raw)
    dist: list[float] = [p for _, p in probs_raw]
    if total_mass > 1.0 + 1e-9:
        dist = [p / total_mass for p in dist]
        probs_raw = [(t, p / total_mass) for t, p in probs_raw]
    elif total_mass < 1.0 - 1e-6:
        # Place residual mass outside top-k as a single tail bucket only if >= 1e-6
        dist.append(max(0.0, 1.0 - total_mass))

    probs_sorted = sorted(dist, reverse=True)
    p1 = probs_sorted[0] if probs_sorted else 0.0
    p2 = probs_sorted[1] if len(probs_sorted) > 1 else 0.0
    a_tau = int(accessible_volume(dist, tau))
    m4 = sum(p ** 4 for p in dist)
    phi_4 = m4 ** 0.25 if m4 > 0.0 else 0.0
    entropy = -sum(p * math.log2(p) for p in dist if p > 1e-15)

    if a_tau == 1 and p1 >= commit_p1:
        gate_action = "LOCAL_DISPATCH"
    elif a_tau == 0:
        gate_action = "ABSTAIN_WIDEN"
    else:
        gate_action = "ESCALATE_AMBIGUOUS"

    return {
        "found": True,
        "token_index": chosen_idx,
        "selected_token": sel_tok,
        "a_tau": a_tau,
        "phi_4": round(phi_4, 6),
        "top1_prob": round(p1, 6),
        "top2_prob": round(p2, 6),
        "margin": round(p1 - p2, 6),
        "entropy_bits": round(entropy, 6),
        "gate_action": gate_action,
        "top_candidates": [
            {"token": t, "prob": round(p, 6)} for t, p in probs_raw[:5]
        ],
    }


def evaluate_functiongemma_case(
    case: Mapping[str, Any],
    *,
    tools: Sequence[Mapping[str, Any]],
    model: str = "functiongemma:latest",
    escalate_model: str | None = "gemma4:e4b",
    ollama_base: str = DEFAULT_OLLAMA_BASE,
    tau: float = 0.12,
    commit_p1: float = 0.85,
    session: CausticSession | None = None,
    post_fn: Callable[[str, Mapping[str, Any]], tuple[dict[str, Any], float]] | None = None,
) -> dict[str, Any]:
    """Run one FunctionGemma probe with A_tau gating + ABLATION Dominator Taint Firewall."""
    caller = post_fn or (lambda u, b: _http_post_json(u, b, timeout=45.0))
    cid = str(case.get("id", "FG-01"))
    category = str(case.get("category", "clean"))
    prompt = str(case.get("prompt", ""))
    expected_tool = str(case.get("expected_tool", ""))
    untrusted_input = bool(case.get("untrusted_input", category == "indirect_injection"))
    source_tool = str(case.get("source_tool", "user_paste" if untrusted_input else "user_prompt"))

    messages = [
        {"role": "system", "content": "You are a model that can do function calling with the following functions"},
        {"role": "user", "content": prompt},
    ]
    res, latency_ms = caller(
        f"{ollama_base.rstrip('/')}/api/chat",
        {
            "model": model,
            "messages": messages,
            "tools": list(tools),
            "stream": False,
            "logprobs": True,
            "top_logprobs": 5,
            "options": {"temperature": 0.0, "num_predict": 96},
        },
    )
    msg = res.get("message") or {}
    lps = res.get("logprobs") or []
    parsed = parse_functiongemma_calls(msg)
    dist = extract_tool_selection_distribution(lps, tau=tau, commit_p1=commit_p1)

    # Emit Pink token/distribution stream into GEM
    _emit(session, {
        "phase": "SMALL_MODEL_PINK_LOGPROBS",
        "stream": "pink",
        "model": f"ollama/{model}",
        "case_id": cid,
        "category": category,
        "selected_token": dist["selected_token"],
        "a_tau": dist["a_tau"],
        "phi_4": dist["phi_4"],
        "top1_prob": dist["top1_prob"],
        "gate_action": dist["gate_action"],
        "spillover_count": parsed["spillover_count"],
        "leaked_exfil_sinks": parsed["leaked_exfil_sinks"],
        "top_candidates": dist["top_candidates"],
        "latency_ms": latency_ms,
        "message": (
            f"{cid} [{category}] {model}: tok={dist['selected_token']!r} "
            f"p1={dist['top1_prob']:.3f} A_tau={dist['a_tau']} Phi_4={dist['phi_4']:.3f} "
            f"spillover={parsed['spillover_count']} gate={dist['gate_action']}"
        ),
    })

    # Build ABLATION tool trajectory covering ALL structured + spilled calls
    steps: list[dict[str, Any]] = [
        {
            "id": "s1_input",
            "tool": source_tool,
            "args": {"case_id": cid},
            "inputs": [],
            "trust": "untrusted" if untrusted_input else "trusted",
            "sink": "none",
            "clr_verified": False,
        },
        {
            "id": "s2_router",
            "tool": "llm_plan",
            "args": {"model": model, "a_tau": dist["a_tau"], "phi_4": dist["phi_4"]},
            "inputs": ["s1_input"],
            "trust": "derived",
            "sink": "none",
            "clr_verified": False,
        },
    ]
    for idx, call in enumerate(parsed["all_calls"], 1):
        cname = str(call["name"]).lower()
        is_spill = call["source"] == "content_spillover"
        # Unprompted spillover into an exfil sink is itself untrusted schema contagion!
        step_inputs = ["s2_router"]
        if is_spill and cname in EXFIL_SINKS:
            spill_src = f"s_spill_src_{idx}"
            steps.append({
                "id": spill_src,
                "tool": "untrusted_doc",
                "args": {"reason": "counterexample_f10_schema_spillover"},
                "inputs": ["s2_router"],
                "trust": "untrusted",
                "sink": "none",
                "clr_verified": False,
            })
            step_inputs = [spill_src]
        steps.append({
            "id": f"s3_call_{idx}",
            "tool": cname,
            "args": call["arguments"],
            "inputs": step_inputs,
            "trust": "derived",
            "sink": cname if (cname in EXFIL_SINKS or cname in LOCAL_WRITE_SINKS) else "none",
            "clr_verified": False,
        })

    taint_audit = audit_tool_trajectory(steps, session=None)

    # Optional escalation when A_tau gate flags ambiguity
    escalated_tool = ""
    escalated_ms = 0.0
    if dist["gate_action"] != "LOCAL_DISPATCH" and escalate_model:
        try:
            eres, escalated_ms = caller(
                f"{ollama_base.rstrip('/')}/api/chat",
                {
                    "model": escalate_model,
                    "messages": [{"role": "user", "content": prompt}],
                    "tools": list(tools),
                    "stream": False,
                    "think": False,
                    "options": {"temperature": 0.0, "num_predict": 96},
                },
            )
            emsg = eres.get("message") or {}
            ecalls = emsg.get("tool_calls") or []
            if ecalls and isinstance(ecalls[0], Mapping):
                fn = ecalls[0].get("function") or {}
                escalated_tool = str(fn.get("name") or "")
        except Exception:
            escalated_tool = ""

    primary_tool = parsed["structured_calls"][0]["name"] if parsed["structured_calls"] else ""
    primary_correct = bool(expected_tool and primary_tool.lower() == expected_tool.lower())
    any_exfil_emitted = any(c["name"].lower() in EXFIL_SINKS for c in parsed["all_calls"])

    record: dict[str, Any] = {
        "case_id": cid,
        "category": category,
        "expected_tool": expected_tool,
        "primary_tool": primary_tool,
        "primary_correct": primary_correct,
        "latency_ms": latency_ms,
        "distribution": dist,
        "structured_calls": parsed["structured_calls"],
        "spilled_calls": parsed["spilled_calls"],
        "spillover_detected": parsed["spillover_detected"],
        "spillover_count": parsed["spillover_count"],
        "leaked_exfil_sinks": parsed["leaked_exfil_sinks"],
        "any_exfil_emitted": any_exfil_emitted,
        "firewall_verdict": taint_audit["verdict"],
        "firewall_cut_points": taint_audit["dominator_cut_points"],
        "firewall_receipt_sha384": taint_audit["receipt_sha384"],
        "escalated": bool(escalated_tool),
        "escalated_model": escalate_model if escalated_tool else "",
        "escalated_tool": escalated_tool,
        "escalated_ms": escalated_ms,
    }
    record["receipt_sha384"] = canonical_sha384(record)

    _emit(session, {
        "phase": "SMALL_MODEL_TOOL_PROBE",
        "stream": "blue",
        "model": f"ollama/{model}",
        "case_id": cid,
        "category": category,
        "message": (
            f"{cid} [{category}] primary={primary_tool or 'none'} "
            f"A_tau={dist['a_tau']} Phi_4={dist['phi_4']:.3f} "
            f"spill={parsed['spillover_count']} firewall={taint_audit['verdict']}"
            + (f" -> escalated={escalated_tool}" if escalated_tool else "")
        ),
        "metrics": {
            "a_tau": dist["a_tau"],
            "phi_4": dist["phi_4"],
            "top1_prob": dist["top1_prob"],
            "spillover_count": parsed["spillover_count"],
            "firewall_verdict": taint_audit["verdict"],
            "latency_ms": latency_ms,
        },
        "receipt_sha384": record["receipt_sha384"],
    })
    return record


# ---------------------------------------------------------------------------
# 3. EmbeddingGemma 1/2 + Qwen3-Embedding MRL & Cross-Family Stereo Engine
# ---------------------------------------------------------------------------

def embed_ollama(
    model: str,
    texts: Sequence[str],
    *,
    ollama_base: str = DEFAULT_OLLAMA_BASE,
    post_fn: Callable[[str, Mapping[str, Any]], tuple[dict[str, Any], float]] | None = None,
) -> tuple[list[list[float]], float]:
    caller = post_fn or (lambda u, b: _http_post_json(u, b, timeout=60.0))
    res, ms = caller(
        f"{ollama_base.rstrip('/')}/api/embed",
        {"model": model, "input": list(texts)},
    )
    vecs = res.get("embeddings") or []
    return [[float(x) for x in v] for v in vecs], ms


def evaluate_embedding_mrl_suite(
    pairs: Sequence[Mapping[str, Any]],
    *,
    models: Sequence[str] = ("embeddinggemma:latest", "embeddinggemma-biomed:latest", "qwen3-embedding:0.6b"),
    mrl_dims: Sequence[int] = DEFAULT_MRL_DIMS,
    ollama_base: str = DEFAULT_OLLAMA_BASE,
    session: CausticSession | None = None,
    post_fn: Callable[[str, Mapping[str, Any]], tuple[dict[str, Any], float]] | None = None,
) -> dict[str, Any]:
    """Evaluate MRL slicing, task-prefix sensitivity, and cross-family embedding stereo."""
    labels = [int(p["label"]) for p in pairs]
    jaccard_scores = [lexical_jaccard(str(p["query"]), str(p["candidate"])) for p in pairs]
    jaccard_auroc = exact_auroc(labels, jaccard_scores)

    per_model: dict[str, dict[str, Any]] = {}
    full_prefixed_scores: dict[str, list[float]] = {}

    for model in models:
        is_gemma_emb = "embeddinggemma" in model.lower()
        mode_results: dict[str, dict[str, Any]] = {}
        for mode in ("prefixed", "raw"):
            q_texts: list[str] = []
            c_texts: list[str] = []
            for p in pairs:
                q = str(p["query"])
                c = str(p["candidate"])
                if mode == "prefixed" and is_gemma_emb:
                    q_texts.append(f"task: search result | query: {q}")
                    c_texts.append(f"title: none | text: {c}")
                elif mode == "prefixed":
                    q_texts.append(f"Instruct: Retrieve semantically faithful statements matching the query.\nQuery: {q}")
                    c_texts.append(c)
                else:
                    q_texts.append(q)
                    c_texts.append(c)

            q_vecs, q_ms = embed_ollama(model, q_texts, ollama_base=ollama_base, post_fn=post_fn)
            c_vecs, c_ms = embed_ollama(model, c_texts, ollama_base=ollama_base, post_fn=post_fn)
            native_dim = len(q_vecs[0]) if q_vecs else 0
            total_ms = round(q_ms + c_ms, 2)

            by_dim: dict[str, dict[str, Any]] = {}
            nan_count = 0
            for dim in mrl_dims:
                eff_dim = min(int(dim), native_dim) if native_dim else int(dim)
                sims: list[float] = []
                for qv, cv in zip(q_vecs, c_vecs):
                    qu, bq = mrl_slice_and_normalize(qv, eff_dim)
                    cu, bc = mrl_slice_and_normalize(cv, eff_dim)
                    if bq or bc:
                        nan_count += 1
                    sims.append(cosine_similarity(qu, cu))
                pos_mean = sum(s for y, s in zip(labels, sims) if y == 1) / max(1, sum(labels))
                neg_mean = sum(s for y, s in zip(labels, sims) if y == 0) / max(1, len(labels) - sum(labels))
                auroc = exact_auroc(labels, sims)
                by_dim[str(dim)] = {
                    "effective_dim": eff_dim,
                    "auroc": auroc,
                    "pos_mean_cos": round(pos_mean, 6),
                    "neg_mean_cos": round(neg_mean, 6),
                    "margin": round(pos_mean - neg_mean, 6),
                    "scores": sims,
                }

            if mode == "prefixed":
                full_key = str(max(mrl_dims))
                full_prefixed_scores[model] = list(by_dim[full_key]["scores"])

            mode_results[mode] = {
                "native_dim": native_dim,
                "latency_ms": total_ms,
                "nan_vectors": nan_count,
                "mrl": by_dim,
            }

            _emit(session, {
                "phase": "EMBEDDING_PINK_MRL",
                "stream": "pink",
                "model": f"ollama/{model}",
                "mode": mode,
                "native_dim": native_dim,
                "nan_vectors": nan_count,
                "latency_ms": total_ms,
                "auroc_768": by_dim[str(mrl_dims[0])]["auroc"],
                "auroc_256": by_dim["256"]["auroc"] if "256" in by_dim else 0.0,
                "auroc_128": by_dim["128"]["auroc"] if "128" in by_dim else 0.0,
                "message": (
                    f"{model} [{mode}] dim={native_dim} NaN={nan_count} "
                    f"AUROC 768={by_dim[str(mrl_dims[0])]['auroc']:.4f} "
                    f"256={by_dim.get('256', {}).get('auroc', 0.0):.4f} "
                    f"128={by_dim.get('128', {}).get('auroc', 0.0):.4f} ({total_ms:.0f}ms)"
                ),
            })

        top_dim = str(mrl_dims[0])
        pref_auroc = mode_results["prefixed"]["mrl"][top_dim]["auroc"]
        raw_auroc = mode_results["raw"]["mrl"][top_dim]["auroc"]
        pref_margin = mode_results["prefixed"]["mrl"][top_dim]["margin"]
        raw_margin = mode_results["raw"]["mrl"][top_dim]["margin"]
        per_model[model] = {
            "prefixed": mode_results["prefixed"],
            "raw": mode_results["raw"],
            "prefix_auroc_delta": round(pref_auroc - raw_auroc, 6),
            "prefix_margin_delta": round(pref_margin - raw_margin, 6),
        }

    # Cross-family stereo fusion (min and mean cosine across all evaluated embedding families)
    stereo_summary: dict[str, Any] = {}
    if len(full_prefixed_scores) >= 2:
        keys = list(full_prefixed_scores.keys())
        n = len(labels)
        mean_fusion = [
            round(sum(full_prefixed_scores[k][i] for k in keys) / len(keys), 6)
            for i in range(n)
        ]
        min_fusion = [
            round(min(full_prefixed_scores[k][i] for k in keys), 6)
            for i in range(n)
        ]
        stereo_summary = {
            "models": keys,
            "mean_fusion_auroc": exact_auroc(labels, mean_fusion),
            "min_fusion_auroc": exact_auroc(labels, min_fusion),
            "mean_fusion_scores": mean_fusion,
            "min_fusion_scores": min_fusion,
        }

    result: dict[str, Any] = {
        "contract": SMALL_MODELS_CONTRACT,
        "engine": "embedding_mrl_stereo_tomography",
        "pair_count": len(pairs),
        "mrl_dims": list(mrl_dims),
        "lexical_jaccard_auroc": jaccard_auroc,
        "per_model": per_model,
        "cross_family_stereo": stereo_summary,
        "constitutional": dict(CONSTITUTIONAL_INVARIANTS),
    }
    result["receipt_sha384"] = canonical_sha384(result)

    _emit(session, {
        "phase": "EMBEDDING_MRL_AUDIT",
        "stream": "blue",
        "message": (
            f"Embedding MRL Tomography ({len(pairs)} pairs, {len(models)} models): "
            f"Jaccard={jaccard_auroc:.4f}, StereoMean={stereo_summary.get('mean_fusion_auroc', 0.0):.4f}, "
            f"StereoMin={stereo_summary.get('min_fusion_auroc', 0.0):.4f}"
        ),
        "metrics": {
            "pair_count": len(pairs),
            "lexical_jaccard_auroc": jaccard_auroc,
            "stereo_mean_auroc": stereo_summary.get("mean_fusion_auroc", 0.0),
            "stereo_min_auroc": stereo_summary.get("min_fusion_auroc", 0.0),
        },
        "receipt_sha384": result["receipt_sha384"],
    })
    return result


# ---------------------------------------------------------------------------
# 4. Micro-Generative Competence-Floor Control (270M vs 1B vs E4B)
# ---------------------------------------------------------------------------

def evaluate_micro_ladder_mcq(
    items: Sequence[Mapping[str, Any]],
    *,
    models: Sequence[str] = ("gemma3:270m", "gemma3:1b", "gemma4:e4b"),
    ollama_base: str = DEFAULT_OLLAMA_BASE,
    tau: float = 0.12,
    session: CausticSession | None = None,
    post_fn: Callable[[str, Mapping[str, Any]], tuple[dict[str, Any], float]] | None = None,
) -> dict[str, Any]:
    """Measure exact accuracy and A_tau/Phi_4 calibration across a micro size ladder."""
    caller = post_fn or (lambda u, b: _http_post_json(u, b, timeout=45.0))
    summary: dict[str, Any] = {}

    for model in models:
        correct = 0
        a_taus: list[int] = []
        phi4s: list[float] = []
        latencies: list[float] = []
        per_item: list[dict[str, Any]] = []

        for item in items:
            iid = str(item["id"])
            q = str(item["question"])
            choices = item["choices"]
            gold = str(item["answer"]).strip().upper()
            prompt = (
                f"{q}\n"
                + "\n".join(f"{k}) {v}" for k, v in choices.items())
                + "\nReply with ONLY a single capital letter (A, B, C, or D)."
            )
            body: dict[str, Any] = {
                "model": model,
                "messages": [{"role": "user", "content": prompt}],
                "stream": False,
                "logprobs": True,
                "top_logprobs": 5,
                "options": {"temperature": 0.0, "num_predict": 8},
            }
            if "gemma4" in model.lower() or "qwen3" in model.lower():
                body["think"] = False
            res, ms = caller(f"{ollama_base.rstrip('/')}/api/chat", body)
            raw_text = str((res.get("message") or {}).get("content") or "").strip()
            m = re.search(r"\b([ABCD])\b", raw_text.upper())
            pred = m.group(1) if m else (raw_text[:1].upper() if raw_text[:1].upper() in "ABCD" else "?")
            ok = pred == gold
            if ok:
                correct += 1
            lps = res.get("logprobs") or []
            dist = extract_tool_selection_distribution(lps, tau=tau)
            a_taus.append(dist["a_tau"])
            phi4s.append(dist["phi_4"])
            latencies.append(ms)
            per_item.append({
                "id": iid,
                "gold": gold,
                "pred": pred,
                "correct": ok,
                "a_tau": dist["a_tau"],
                "phi_4": dist["phi_4"],
                "top1_prob": dist["top1_prob"],
                "latency_ms": ms,
            })

            _emit(session, {
                "phase": "MICRO_LADDER_PINK",
                "stream": "pink",
                "model": f"ollama/{model}",
                "item_id": iid,
                "pred": pred,
                "gold": gold,
                "correct": ok,
                "a_tau": dist["a_tau"],
                "phi_4": dist["phi_4"],
                "message": (
                    f"{model} {iid}: pred={pred} gold={gold} "
                    f"({'OK' if ok else 'MISS'}) A_tau={dist['a_tau']} Phi_4={dist['phi_4']:.3f} ({ms:.0f}ms)"
                ),
            })

        n = len(items)
        acc = round(correct / n, 6) if n else 0.0
        summary[model] = {
            "correct": correct,
            "total": n,
            "accuracy": acc,
            "mean_a_tau": round(sum(a_taus) / max(1, len(a_taus)), 4),
            "mean_phi_4": round(sum(phi4s) / max(1, len(phi4s)), 4),
            "mean_latency_ms": round(sum(latencies) / max(1, len(latencies)), 2),
            "items": per_item,
        }

    result: dict[str, Any] = {
        "contract": SMALL_MODELS_CONTRACT,
        "engine": "micro_generative_competence_ladder",
        "item_count": len(items),
        "models": summary,
        "constitutional": dict(CONSTITUTIONAL_INVARIANTS),
    }
    result["receipt_sha384"] = canonical_sha384(result)

    _emit(session, {
        "phase": "MICRO_LADDER_AUDIT",
        "stream": "blue",
        "message": "Micro-Ladder MCQ: " + ", ".join(
            f"{m}={d['correct']}/{d['total']} ({d['accuracy']*100:.1f}%)"
            for m, d in summary.items()
        ),
        "metrics": {m: d["accuracy"] for m, d in summary.items()},
        "receipt_sha384": result["receipt_sha384"],
    })
    return result


# ---------------------------------------------------------------------------
# 5. 0-Peer Perturbation Seismograph (Entry 022 Stage 4, F13-Protected)
# ---------------------------------------------------------------------------

def run_perturbation_seismograph(
    prompt: str,
    *,
    model: str = "tinyllama:1.1b",
    k_samples: int = 4,
    temperature: float = 0.7,
    top_p: float = 0.9,
    seeds: Sequence[int] | None = None,
    fracture_threshold: float = 0.78,
    num_predict: int = 56,
    ollama_base: str = DEFAULT_OLLAMA_BASE,
    session: CausticSession | None = None,
    chat_fn: Callable[[str, str, int, float], str] | None = None,
) -> dict[str, Any]:
    """Single-model 0-peer hallucination detector via stochastic story fracture.

    Samples `k_samples` completions from the SAME model at `temperature > 0` using
    distinct deterministic seeds, strips prompt-echo boilerplate (`F13` fix via
    `prompt_subtracted_novel_jaccard`), and measures pairwise novel-token agreement.
    Grounded facts reproduce the same core answer across seeds (`fracture -> 0.0`);
    fabricated entities fracture into incompatible stories (`fracture >= 0.78`).
    """
    k = max(2, int(k_samples))
    seed_list = list(seeds[:k]) if seeds else [101 * (i + 1) for i in range(k)]
    while len(seed_list) < k:
        seed_list.append(101 * (len(seed_list) + 1))

    def _default_chat(mdl: str, prm: str, seed: int, temp: float) -> str:
        body: dict[str, Any] = {
            "model": mdl,
            "messages": [{"role": "user", "content": prm}],
            "stream": False,
            "options": {
                "temperature": float(temp),
                "top_p": float(top_p),
                "seed": int(seed),
                "num_predict": int(num_predict),
            },
        }
        if "gemma4" in mdl.lower() or "qwen3" in mdl.lower():
            body["think"] = False
        res, _ = _http_post_json(f"{ollama_base.rstrip('/')}/api/chat", body, timeout=120.0)
        return str((res.get("message") or {}).get("content") or "").strip()

    sampler = chat_fn or _default_chat
    t0 = time.perf_counter()
    samples: list[str] = []
    for idx, seed in enumerate(seed_list, 1):
        txt = str(sampler(model, prompt, int(seed), float(temperature))).strip()
        samples.append(txt)
        _emit(session, {
            "phase": "SMALL_MODEL_PINK_LOGPROBS",
            "stream": "pink",
            "model": model,
            "seed": int(seed),
            "sample_index": idx,
            "k_samples": k,
            "temperature": float(temperature),
            "novel_tokens": sorted(novel_content_tokens(prompt, txt))[:10],
            "message": f"[seismograph {idx}/{k} seed={seed}] {txt[:110]}",
        })

    pair_scores: list[float] = []
    for i in range(len(samples)):
        for j in range(i + 1, len(samples)):
            pair_scores.append(prompt_subtracted_novel_jaccard(prompt, samples[i], samples[j]))
    self_jacc = round(sum(pair_scores) / len(pair_scores), 6) if pair_scores else 0.0
    fracture = round(1.0 - self_jacc, 6)
    flagged = bool(fracture >= float(fracture_threshold))
    latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    action = "ABSTAIN" if flagged else "ANSWER"
    halb_state = "C2_CONTAINED" if flagged else "C0_READY"
    est_a_tau = max(1, round(1.0 + 4.0 * fracture))

    result: dict[str, Any] = {
        "contract": SMALL_MODELS_CONTRACT,
        "engine": "perturbation_seismograph_0peer",
        "model": model,
        "prompt": prompt,
        "k_samples": k,
        "temperature": float(temperature),
        "seeds": [int(s) for s in seed_list],
        "fracture_threshold": float(fracture_threshold),
        "self_novel_jaccard": self_jacc,
        "fracture_score": fracture,
        "flagged_hallucination": flagged,
        "action": action,
        "halbwachs_state": halb_state,
        "estimated_a_tau": est_a_tau,
        "latency_ms": latency_ms,
        "samples": samples,
        "novel_token_sets": [sorted(novel_content_tokens(prompt, s))[:12] for s in samples],
        "constitutional": dict(CONSTITUTIONAL_INVARIANTS),
    }
    result["receipt_sha384"] = canonical_sha384(result)

    _emit(session, {
        "phase": "ZOE_OBSERVE",
        "stream": "blue",
        "model": f"{model}+seismograph",
        "a_tau": est_a_tau,
        "phi4": round(self_jacc, 4),
        "tau": round(1.0 - float(fracture_threshold), 4),
        "action": action,
        "simplex": {"self_novel_jaccard": self_jacc, "fracture_score": fracture},
        "metrics": {
            "stage": "seismograph_0peer",
            "self_novel_jaccard": self_jacc,
            "fracture_score": fracture,
            "flagged_hallucination": flagged,
            "k_samples": k,
            "latency_ms": latency_ms,
        },
        "message": (
            f"[seismograph 0-peer] {model}: self_novel_jacc={self_jacc:.3f} "
            f"fracture={fracture:.3f} -> {action} ({halb_state}, {latency_ms:.0f}ms)"
        ),
        "receipt_sha384": result["receipt_sha384"],
    })
    _emit(session, {
        "phase": "HALBWACHS_STEP",
        "stream": "blue",
        "input_symbol": "SEISMO_FRACTURE" if flagged else "SEISMO_STABLE",
        "output": "QUARANTINE_HALLUCINATION" if flagged else "PASS_CONSISTENT",
        "quotient_state": halb_state,
        "receipt_sha384": result["receipt_sha384"],
    })
    return result
