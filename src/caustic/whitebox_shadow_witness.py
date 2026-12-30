"""Truthful Multi-Tier Epistemic Telemetry, Local White-Box Shadow Witness & Black-Box Tomography.

Enforces strict Entry 015 / P15.2 honesty boundaries across three cleanly separated tiers:
  - Tier 1 (Passive Cloud Operational Telemetry): Hosted Antigravity models
    (`agy/gemini-4-neon-*`, `agy/gemini-4-carbon-*`) ALWAYS remain `gamma_id_weights = 0`,
    `logprobs_available = False`, `hidden_cot_text_exposed = False`. Only non-text scalar
    operational signals (token counts, non-prose thinking length estimates, cache hit %,
    effective output tok/s, rolling tool-action entropy) are extracted.
  - Tier 2 (Local White-Box Shadow Witness, loopback-only):
      * PyTorch :8080 (`Qwen/Qwen2.5-0.5B-Instruct` via `zoe_local_llm_server.py`):
        TRUE `peer_gamma_id_weights = 1` with real `output_hidden_states`, real unembedding
        head weights (`lm_head.weight[top_ids]`), `/v1/next_token_dist`, and 7-Equation
        Operational Metacognition + 2D Bipartite Unified NMK tomography.
      * Ollama :11434 (`gemma4:e4b`, `claire:q8`, etc.): `peer_logprobs_available = True`,
        `peer_gamma_id_weights = 0` (GGUF logit/logprob access without internal hidden-state tensors).
      * Privacy default `"action_only"`: sends ONLY structural operational metadata (never raw
        user prompts or private `thinking` prose).
      * When the executing model itself IS `:8080` PyTorch (`probe_local_pytorch_whitebox`),
        its own top-level `gamma_id_weights` is truthfully `1`.
  - Tier 3 (Black-Box Behavioral Tomography, `gamma_id_weights = 0`):
      * Monte Carlo self-consistency resampling (`compute_blackbox_empirical_tomography`):
        empirical simplex `p_hat(x) = c(x) / N` with Wilson 95% confidence intervals,
        exact `A_tau(p_hat)`, `Phi_4(p_hat)`, and `H(p_hat)`.
      * Brier-audited verbalized calibration (`record_verbalized_calibration`):
        explicitly tagged `distribution_source = "verbalized_blackbox"` and never conflated
        with softmax logits.

Constitutional Axiom: measurement != evidence != belief update != action
"""
from __future__ import annotations

from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import re
from typing import Any, Mapping, Sequence
from urllib.parse import urlparse
import urllib.error
import urllib.request

WITNESS_CONTRACT: str = "gem-whitebox-shadow-witness/v1.0"
TOMOGRAPHY_CONTRACT: str = "gem-blackbox-tomography/v1.0"
LIVE_WEIGHTS_CONTRACT: str = "gem-live-weights-oscilloscope/v1.0"
SESSION_SPINE_CONTRACT: str = "gem-full-session-telemetry-spine/v1.0"
DEFAULT_PYTORCH_URL: str = "http://127.0.0.1:8080"
DEFAULT_OLLAMA_URL: str = "http://127.0.0.1:11434"
DEFAULT_OLLAMA_MODEL: str = "gemma4:e4b"

_CTX_PCT_RE = re.compile(r"Context at\s+([0-9]+(?:\.[0-9]+)?)%\s*\(([0-9,]+)\s*/\s*([0-9,]+)\s*tokens")
_EXCLUDED_CONV_IDS: frozenset[str] = frozenset({"db7253a0-be67-4b37-9657-d0490f0a4425"})

CONSTITUTIONAL_INVARIANTS: dict[str, Any] = {
    "advisory_only": True,
    "clinical_action_authorized": False,
    "cure_claim": False,
    "wet_lab_validation_required": True,
    "sentience_claimed": False,
    "zoe_clone_claimed": False,
    "l5_agi_qualified": False,
}

_GATHER_TOOLS: frozenset[str] = frozenset({
    "read_file", "grep_search", "find_by_name", "list_dir", "search_web",
    "read_resource", "list_resources", "view_file", "read_url_content",
})
_ACTUATE_TOOLS: frozenset[str] = frozenset({
    "edit_file", "write_file", "run_command", "replace_file_content",
    "multi_replace_file_content", "write_to_file", "run_workflow",
})


def _canonical_sha384(payload: Mapping[str, Any]) -> str:
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("utf-8")
    return hashlib.sha384(raw).hexdigest()


def _assert_loopback_url(url: str) -> str:
    parsed = urlparse(str(url or "").strip())
    host = (parsed.hostname or "").lower()
    if parsed.scheme not in ("http", "https") or host not in ("127.0.0.1", "localhost", "::1"):
        raise ValueError(f"Shadow witness strictly enforces loopback endpoints only; got {url!r}")
    return str(url).rstrip("/")


def compute_distribution_metrics(
    probs: Sequence[float],
    *,
    tau: float = 0.12,
    tail_mass: float = 0.0,
) -> dict[str, Any]:
    """Compute exact Accessible Volume A_tau(p), quartic sharpness Phi_4(p), and Shannon H(p)."""
    t = max(1e-6, min(0.999999, float(tau)))
    clean = [max(0.0, float(p)) for p in probs if isinstance(p, (int, float)) and math.isfinite(float(p)) and float(p) > 0.0]
    total = sum(clean) + max(0.0, float(tail_mass))
    if total <= 0.0:
        return {
            "tau": t,
            "a_tau": 0,
            "phi4": 0.0,
            "h_nats": 0.0,
            "top1_prob": 0.0,
            "top1_margin": 0.0,
            "support_size": 0,
            "tail_mass": max(0.0, float(tail_mass)),
            "decision_gate": "ABSTAIN",
        }
    norm = [p / total for p in clean]
    norm.sort(reverse=True)
    a_tau = sum(1 for p in norm if p > t)
    m4 = sum(p ** 4 for p in norm)
    phi4 = m4 ** 0.25 if m4 > 0.0 else 0.0
    h_nats = -sum(p * math.log(p) for p in norm if p > 0.0)
    tm_norm = max(0.0, float(tail_mass)) / total
    if tm_norm > 0.0:
        h_nats -= tm_norm * math.log(tm_norm)
    top1 = norm[0] if norm else 0.0
    top2 = norm[1] if len(norm) > 1 else 0.0
    margin = max(0.0, top1 - top2)
    if a_tau == 0:
        gate = "ABSTAIN"
    elif a_tau == 1 and phi4 >= 0.50:
        gate = "ANSWER"
    else:
        gate = "GATHER_MORE"
    return {
        "tau": t,
        "a_tau": int(a_tau),
        "phi4": round(phi4, 6),
        "h_nats": round(h_nats, 6),
        "top1_prob": round(top1, 6),
        "top1_margin": round(margin, 6),
        "support_size": len(norm),
        "tail_mass": round(tm_norm, 6),
        "decision_gate": gate,
    }


def classify_behavioral_regime(tool_names: Sequence[str], *, tau: float = 0.12) -> dict[str, Any]:
    """Compute rolling tool-action entropy, A_tau(p_tool), and behavioral regime (0 weights)."""
    clean = [str(t).strip() for t in tool_names if str(t).strip()]
    if not clean:
        return {
            "behavioral_regime": "SYNTHESIZE",
            "tool_a_tau": 0,
            "tool_action_entropy_nats": 0.0,
            "tool_window_count": 0,
            "gather_ratio": 0.0,
            "actuate_ratio": 0.0,
        }
    counts = Counter(clean)
    total = float(len(clean))
    probs = [c / total for c in counts.values()]
    dm = compute_distribution_metrics(probs, tau=tau)
    gather = sum(1 for t in clean if t in _GATHER_TOOLS)
    actuate = sum(1 for t in clean if t in _ACTUATE_TOOLS)
    if gather > actuate and gather >= max(1, int(0.5 * len(clean))):
        regime = "GATHER_MORE"
    elif actuate > gather and actuate >= max(1, int(0.4 * len(clean))):
        regime = "ACTUATE"
    else:
        regime = "MIXED_EXECUTION"
    return {
        "behavioral_regime": regime,
        "tool_a_tau": dm["a_tau"],
        "tool_action_entropy_nats": dm["h_nats"],
        "tool_window_count": len(clean),
        "gather_ratio": round(gather / total, 4),
        "actuate_ratio": round(actuate / total, 4),
    }


def build_action_only_witness_prompt(event: Mapping[str, Any]) -> str:
    """Build a strictly prose-free structural operational summary for Tier 2 shadow probing.

    Guarantees ZERO user prompt text and ZERO hidden chain-of-thought prose ever leave
    the transcript boundary.
    """
    model = str(event.get("agy_model") or event.get("model") or "unknown")
    effort = str(event.get("effort") or "default")
    in_tok = int(event.get("input_tokens") or 0)
    cache_tok = int(event.get("cache_read_tokens") or 0)
    out_tok = int(event.get("output_tokens") or 0)
    denom = in_tok + cache_tok
    hit_pct = (100.0 * cache_tok / denom) if denom > 0 else 0.0
    lat_ms = float(event.get("latency_ms") or 0.0)
    tools = [str(t)[:32] for t in (event.get("tool_names") or []) if str(t).strip()][:6]
    tools_str = ",".join(tools) if tools else "none"
    regime = str(event.get("behavioral_regime") or classify_behavioral_regime(tools)["behavioral_regime"])
    return (
        "Operational agent step telemetry (no private text): "
        f"model={model}, effort={effort}, in_tokens={in_tok}, cache_hit_pct={hit_pct:.1f}, "
        f"out_tokens={out_tok}, latency_s={lat_ms / 1000.0:.1f}, tools=[{tools_str}], "
        f"regime={regime}. "
        "Predict single-word next operational regime (GATHER, ACTUATE, VERIFY, or SYNTHESIZE):"
    )


def _http_post_json(url: str, payload: Mapping[str, Any], *, timeout_s: float = 2.5) -> dict[str, Any]:
    body = json.dumps(payload, ensure_ascii=True).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=body,
        headers={"Content-Type": "application/json", "Accept": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=float(timeout_s)) as resp:
        return json.loads(resp.read().decode("utf-8", errors="replace"))


def probe_pytorch_8080_shadow_witness(
    event: Mapping[str, Any],
    *,
    base_url: str = DEFAULT_PYTORCH_URL,
    tau: float = 0.12,
    top_k: int = 12,
    include_full_nmk: bool = False,
    privacy_mode: str = "action_only",
    sanitized_prompt: str | None = None,
    timeout_s: float = 2.5,
) -> dict[str, Any]:
    """Run Tier 2A local white-box PyTorch :8080 shadow witness (`peer_gamma_id_weights = 1`).

    Hosted cloud `gamma_id_weights` stays strictly `0`. The local `:8080` PyTorch server
    exposes real open-weights next-token probabilities, layer hidden states
    (`output_hidden_states=True`), and unembedding weights (`lm_head.weight[top_ids]`).
    """
    clean_base = _assert_loopback_url(base_url)
    pmode = "sanitized_prompt" if (privacy_mode == "sanitized_prompt" and sanitized_prompt) else "action_only"
    prompt_text = str(sanitized_prompt).strip()[:600] if pmode == "sanitized_prompt" else build_action_only_witness_prompt(event)
    messages = [{"role": "user", "content": prompt_text}]

    dist_resp = _http_post_json(
        f"{clean_base}/v1/next_token_dist",
        {"messages": messages, "top_k": max(2, min(32, int(top_k)))},
        timeout_s=timeout_s,
    )
    tokens = list(dist_resp.get("tokens") or [])
    probs = [float(p) for p in (dist_resp.get("probs") or [])]
    tail_mass = float(dist_resp.get("tail_mass") or 0.0)
    witness_model = str(dist_resp.get("model") or "local_pytorch_8080")
    metrics = compute_distribution_metrics(probs, tau=tau, tail_mass=tail_mass)

    simplex: dict[str, float] = {}
    for tok, prob in list(zip(tokens, probs))[:8]:
        key = str(tok).replace("\n", "\\n")[:24]
        simplex[key] = round(float(prob), 6)

    nmk_summary: dict[str, Any] = {}
    layer_states_captured = False
    head_weights_captured = False
    if include_full_nmk:
        try:
            chat_resp = _http_post_json(
                f"{clean_base}/v1/chat/completions",
                {
                    "messages": messages,
                    "max_tokens": 12,
                    "temperature": 0.0,
                    "metacognition": True,
                    "tau": float(tau),
                    "logprobs": True,
                    "top_logprobs": min(16, max(4, int(top_k))),
                },
                timeout_s=max(timeout_s, 6.0),
            )
            mc = chat_resp.get("metacognition") or chat_resp.get("tomography") or {}
            if isinstance(mc, Mapping) and mc:
                layer_states_captured = True
                head_weights_captured = True
                nmk_summary = {
                    "has_layer_states": True,
                    "has_head_weights": True,
                    "keys": sorted(str(k) for k in mc.keys())[:16],
                    "rival_conflict": bool(mc.get("rival_conflict") or mc.get("silent_conflict") or False),
                }
        except Exception as exc:
            nmk_summary = {"nmk_error": str(exc)[:120]}

    receipt: dict[str, Any] = {
        "contract": WITNESS_CONTRACT,
        "ts": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "hosted_model": str(event.get("model") or event.get("agy_model") or "agy/unknown"),
        "hosted_item_id": str(event.get("item_id") or ""),
        "hosted_gamma_id_weights": 0,
        "hosted_logprobs_available": False,
        "peer_gamma_id_weights": 1,
        "peer_logprobs_available": True,
        "peer_layer_states_available": True,
        "peer_head_weights_available": True,
        "peer_nmk_captured_this_call": bool(layer_states_captured and head_weights_captured),
        "witness_source": "local_pytorch_8080",
        "witness_endpoint": clean_base,
        "witness_model": witness_model,
        "privacy_mode": pmode,
        "raw_cot_exposed": False,
        "peer_tau": metrics["tau"],
        "peer_a_tau": metrics["a_tau"],
        "peer_phi4": metrics["phi4"],
        "peer_h_nats": metrics["h_nats"],
        "peer_top1_prob": metrics["top1_prob"],
        "peer_top1_margin": metrics["top1_margin"],
        "peer_tail_mass": metrics["tail_mass"],
        "peer_decision_gate": metrics["decision_gate"],
        "peer_top_token": str(tokens[0]).replace("\n", "\\n")[:24] if tokens else "",
        "peer_simplex": simplex,
        "nmk_summary": nmk_summary,
        "constitutional_invariants": dict(CONSTITUTIONAL_INVARIANTS),
    }
    receipt["receipt_sha384"] = _canonical_sha384(receipt)
    return receipt


def probe_ollama_11434_logprob_peer(
    event: Mapping[str, Any],
    *,
    model: str = DEFAULT_OLLAMA_MODEL,
    base_url: str = DEFAULT_OLLAMA_URL,
    tau: float = 0.12,
    top_k: int = 12,
    privacy_mode: str = "action_only",
    sanitized_prompt: str | None = None,
    timeout_s: float = 12.0,
) -> dict[str, Any]:
    """Run Tier 2B local Ollama logprob peer (`peer_logprobs_available=True`, `peer_gamma_id_weights=0`).

    Ollama GGUF endpoints expose next-token logprobs without internal hidden-state tensors,
    so `peer_gamma_id_weights` is truthfully stamped `0` while `peer_logprobs_available` is `True`.
    """
    clean_base = _assert_loopback_url(base_url)
    pmode = "sanitized_prompt" if (privacy_mode == "sanitized_prompt" and sanitized_prompt) else "action_only"
    prompt_text = str(sanitized_prompt).strip()[:600] if pmode == "sanitized_prompt" else build_action_only_witness_prompt(event)

    resp = _http_post_json(
        f"{clean_base}/api/chat",
        {
            "model": str(model),
            "messages": [{"role": "user", "content": prompt_text}],
            "stream": False,
            "think": False,
            "logprobs": True,
            "top_logprobs": max(2, min(20, int(top_k))),
            "options": {"num_predict": 4, "temperature": 0.0},
        },
        timeout_s=timeout_s,
    )
    lp_list = resp.get("logprobs") or []
    simplex: dict[str, float] = {}
    probs: list[float] = []
    tokens: list[str] = []
    if isinstance(lp_list, list) and lp_list:
        first = lp_list[0]
        tops = first.get("top_logprobs") if isinstance(first, Mapping) else []
        if isinstance(tops, list):
            for entry in tops:
                if not isinstance(entry, Mapping):
                    continue
                tok = str(entry.get("token") or "").replace("\n", "\\n")[:24]
                lp = float(entry.get("logprob", -20.0))
                pr = math.exp(max(-40.0, min(0.0, lp)))
                tokens.append(tok)
                probs.append(pr)
                if len(simplex) < 8:
                    simplex[tok] = round(pr, 6)
    tail_mass = max(0.0, 1.0 - sum(probs)) if probs else 0.0
    metrics = compute_distribution_metrics(probs, tau=tau, tail_mass=tail_mass)

    receipt: dict[str, Any] = {
        "contract": WITNESS_CONTRACT,
        "ts": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "hosted_model": str(event.get("model") or event.get("agy_model") or "agy/unknown"),
        "hosted_item_id": str(event.get("item_id") or ""),
        "hosted_gamma_id_weights": 0,
        "hosted_logprobs_available": False,
        "peer_gamma_id_weights": 0,
        "peer_logprobs_available": bool(probs),
        "peer_layer_states_available": False,
        "peer_head_weights_available": False,
        "witness_source": "local_ollama_11434",
        "witness_endpoint": clean_base,
        "witness_model": f"ollama/{model}",
        "privacy_mode": pmode,
        "raw_cot_exposed": False,
        "peer_tau": metrics["tau"],
        "peer_a_tau": metrics["a_tau"],
        "peer_phi4": metrics["phi4"],
        "peer_h_nats": metrics["h_nats"],
        "peer_top1_prob": metrics["top1_prob"],
        "peer_top1_margin": metrics["top1_margin"],
        "peer_tail_mass": metrics["tail_mass"],
        "peer_decision_gate": metrics["decision_gate"],
        "peer_top_token": tokens[0] if tokens else "",
        "peer_simplex": simplex,
        "constitutional_invariants": dict(CONSTITUTIONAL_INVARIANTS),
    }
    receipt["receipt_sha384"] = _canonical_sha384(receipt)
    return receipt


def probe_local_pytorch_whitebox(
    prompt: str,
    *,
    base_url: str = DEFAULT_PYTORCH_URL,
    tau: float = 0.12,
    top_k: int = 12,
    timeout_s: float = 2.5,
) -> dict[str, Any]:
    """Direct local PyTorch :8080 probe where the executing model itself has `gamma_id_weights = 1`."""
    clean_base = _assert_loopback_url(base_url)
    dist_resp = _http_post_json(
        f"{clean_base}/v1/next_token_dist",
        {"messages": [{"role": "user", "content": str(prompt)[:1000]}], "top_k": max(2, min(32, int(top_k)))},
        timeout_s=timeout_s,
    )
    tokens = list(dist_resp.get("tokens") or [])
    probs = [float(p) for p in (dist_resp.get("probs") or [])]
    tail_mass = float(dist_resp.get("tail_mass") or 0.0)
    metrics = compute_distribution_metrics(probs, tau=tau, tail_mass=tail_mass)
    simplex = {str(t).replace("\n", "\\n")[:24]: round(float(p), 6) for t, p in list(zip(tokens, probs))[:8]}
    ev: dict[str, Any] = {
        "contract": WITNESS_CONTRACT,
        "phase": "LOCAL_WHITEBOX_PROBE",
        "epistemic_tier": "local_whitebox_pytorch",
        "model": f"pytorch/{dist_resp.get('model') or 'local_8080'}",
        "gamma_id_weights": 1,
        "logprobs_available": True,
        "layer_states_available": True,
        "head_weights_available": True,
        "hidden_cot_text_exposed": False,
        "tau": metrics["tau"],
        "a_tau": metrics["a_tau"],
        "phi4": metrics["phi4"],
        "h_nats": metrics["h_nats"],
        "top1_prob": metrics["top1_prob"],
        "top1_margin": metrics["top1_margin"],
        "tail_mass": metrics["tail_mass"],
        "action": metrics["decision_gate"],
        "pred": str(tokens[0]).replace("\n", "\\n")[:24] if tokens else "-",
        "simplex": simplex,
        "constitutional_invariants": dict(CONSTITUTIONAL_INVARIANTS),
    }
    ev["receipt_sha384"] = _canonical_sha384(ev)
    return ev


def _wilson_ci_95(k: int, n: int) -> tuple[float, float]:
    if n <= 0:
        return (0.0, 1.0)
    z = 1.959963984540054
    p = float(k) / float(n)
    denom = 1.0 + (z * z) / float(n)
    center = (p + (z * z) / (2.0 * float(n))) / denom
    half = (z * math.sqrt((p * (1.0 - p) + (z * z) / (4.0 * float(n))) / float(n))) / denom
    return (round(max(0.0, center - half), 6), round(min(1.0, center + half), 6))


def compute_blackbox_empirical_tomography(
    samples: Sequence[str],
    *,
    model: str = "agy/gemini-4-neon-xhigh",
    item_id: str = "",
    tau: float = 0.12,
) -> dict[str, Any]:
    """Tier 3A: Empirical Monte Carlo self-consistency simplex from N black-box outputs.

    Strictly preserves `gamma_id_weights = 0` and `logprobs_available = False` while
    recovering valid empirical `A_tau(p_hat)`, `Phi_4(p_hat)`, `H(p_hat)`, and Wilson 95% CIs.
    """
    clean = [str(s).strip() for s in samples if str(s).strip()]
    n = len(clean)
    counts = Counter(clean)
    ordered = counts.most_common()
    probs = [c / float(n) for _, c in ordered] if n > 0 else []
    metrics = compute_distribution_metrics(probs, tau=tau)

    empirical_simplex: list[dict[str, Any]] = []
    for label, cnt in ordered[:10]:
        lo, hi = _wilson_ci_95(cnt, n)
        empirical_simplex.append({
            "option": label[:64],
            "count": int(cnt),
            "prob": round(cnt / float(n), 6),
            "wilson_ci95": [lo, hi],
        })

    receipt: dict[str, Any] = {
        "contract": TOMOGRAPHY_CONTRACT,
        "distribution_source": "monte_carlo_blackbox",
        "epistemic_tier": "blackbox_empirical_tomography",
        "model": str(model),
        "item_id": str(item_id),
        "gamma_id_weights": 0,
        "logprobs_available": False,
        "n_samples": n,
        "tau": metrics["tau"],
        "a_tau": metrics["a_tau"],
        "phi4": metrics["phi4"],
        "h_nats": metrics["h_nats"],
        "top1_prob": metrics["top1_prob"],
        "top1_margin": metrics["top1_margin"],
        "decision_gate": metrics["decision_gate"],
        "top_option": ordered[0][0][:64] if ordered else "",
        "empirical_simplex": empirical_simplex,
        "constitutional_invariants": dict(CONSTITUTIONAL_INVARIANTS),
    }
    receipt["receipt_sha384"] = _canonical_sha384(receipt)
    return receipt


def record_verbalized_calibration(
    top_k_probs: Mapping[str, float],
    *,
    observed_outcome: str | None = None,
    model: str = "agy/gemini-4-neon-xhigh",
    item_id: str = "",
    tau: float = 0.12,
) -> dict[str, Any]:
    """Tier 3B: Brier-audited self-reported probability simplex (`gamma_id_weights = 0`).

    Explicitly tagged `distribution_source = "verbalized_blackbox"` and never equated
    with softmax logits.
    """
    cleaned: dict[str, float] = {}
    for k, v in top_k_probs.items():
        fv = float(v)
        if math.isfinite(fv) and fv > 0.0:
            cleaned[str(k).strip()[:64]] = fv
    total = sum(cleaned.values())
    norm_map = {k: v / total for k, v in cleaned.items()} if total > 0.0 else {}
    ordered = sorted(norm_map.items(), key=lambda kv: kv[1], reverse=True)
    metrics = compute_distribution_metrics([p for _, p in ordered], tau=tau)

    brier: float | None = None
    top_hit: bool | None = None
    if observed_outcome is not None and norm_map:
        obs = str(observed_outcome).strip()[:64]
        all_keys = set(norm_map.keys()) | {obs}
        brier = round(
            sum(((norm_map.get(k, 0.0) - (1.0 if k == obs else 0.0)) ** 2) for k in all_keys) / float(len(all_keys)),
            6,
        )
        top_hit = bool(ordered and ordered[0][0] == obs)

    receipt: dict[str, Any] = {
        "contract": TOMOGRAPHY_CONTRACT,
        "distribution_source": "verbalized_blackbox",
        "epistemic_tier": "blackbox_verbalized_calibration",
        "model": str(model),
        "item_id": str(item_id),
        "gamma_id_weights": 0,
        "logprobs_available": False,
        "tau": metrics["tau"],
        "a_tau": metrics["a_tau"],
        "phi4": metrics["phi4"],
        "h_nats": metrics["h_nats"],
        "top1_prob": metrics["top1_prob"],
        "top1_margin": metrics["top1_margin"],
        "decision_gate": metrics["decision_gate"],
        "verbalized_simplex": {k: round(v, 6) for k, v in ordered[:8]},
        "observed_outcome": observed_outcome,
        "brier_score": brier,
        "top1_hit": top_hit,
        "constitutional_invariants": dict(CONSTITUTIONAL_INVARIANTS),
    }
    receipt["receipt_sha384"] = _canonical_sha384(receipt)
    return receipt


def _parse_iso_ts_opt(raw: Any) -> float | None:
    s = str(raw or "").strip()
    if not s:
        return None
    try:
        iso = s[:-1] + "+00:00" if s.endswith("Z") else s
        dt = datetime.fromisoformat(iso)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.timestamp()
    except ValueError:
        return None


def parse_full_session_telemetry_spine(
    *,
    conv_id: str | None = None,
    brain_root: Path | None = None,
    max_events: int = 1200,
) -> dict[str, Any]:
    """Read-only, zero-prose ingest of ALL 5 Antigravity transcript event types.

    Parses PLANNER_RESPONSE, GENERIC (tool results: exit_code/error/status/runtime),
    SYSTEM_MESSAGE (subagent wakeups, task completions, context-window % hooks),
    CHECKPOINT (/compact token cliffs), and USER_INPUT (cadence/media), plus untruncated
    scalar `thinking` char lengths & `response_id` from `transcript_full.jsonl`.

    Strictly preserves `gamma_id_weights = 0` and `hidden_cot_text_exposed = False`.
    """
    from .agy_transcript_tap import default_brain_root, find_most_recent_transcript

    root = Path(brain_root) if brain_root is not None else default_brain_root()
    chosen_cid = str(conv_id or "").strip()
    tp: Path | None = None
    if chosen_cid:
        if chosen_cid in _EXCLUDED_CONV_IDS:
            raise ValueError("Conversation ID is isolated and excluded from read-only telemetry spine")
        cand = root / chosen_cid / ".system_generated" / "logs" / "transcript.jsonl"
        if cand.is_file():
            tp = cand
    if tp is None:
        # Prefer the newest recent (< 24h) conversation with substantial history (>= 4 KiB),
        # so tiny 2-step background/subagent stubs never shadow the active main session.
        cand_best: tuple[int, int, str, Path] | None = None
        if root.is_dir():
            now_s = datetime.now(timezone.utc).timestamp()
            for child in root.iterdir():
                cid = child.name
                if cid in _EXCLUDED_CONV_IDS or len(cid) != 36 or "-" not in cid:
                    continue
                tpath = child / ".system_generated" / "logs" / "transcript.jsonl"
                try:
                    st = tpath.stat()
                except OSError:
                    continue
                if st.st_size <= 0:
                    continue
                recent_rich = 1 if ((now_s - st.st_mtime) < 86400.0 and st.st_size >= 4096) else 0
                rank = (recent_rich, st.st_mtime_ns, cid, tpath)
                if cand_best is None or (rank[0], rank[1]) > (cand_best[0], cand_best[1]):
                    cand_best = rank
        if cand_best is not None:
            chosen_cid, tp = cand_best[2], cand_best[3]
        else:
            found = find_most_recent_transcript(root, max_age_s=0.0)
            if found is None:
                return {
                    "ok": False,
                    "contract": SESSION_SPINE_CONTRACT,
                    "error": "No readable transcript.jsonl found",
                    "gamma_id_weights": 0,
                    "hidden_cot_text_exposed": False,
                    "constitutional_invariants": dict(CONSTITUTIONAL_INVARIANTS),
                }
            chosen_cid, tp = found

    full_tp = tp.parent / "transcript_full.jsonl"
    full_think_lens: dict[int, tuple[int, str]] = {}
    if full_tp.is_file():
        try:
            with full_tp.open("r", encoding="utf-8", errors="replace") as fhf:
                for line in fhf:
                    s = line.strip()
                    if not s:
                        continue
                    try:
                        fo = json.loads(s)
                    except json.JSONDecodeError:
                        continue
                    if str(fo.get("type") or "") == "PLANNER_RESPONSE":
                        si = int(fo.get("step_index") or 0)
                        th = fo.get("thinking")
                        rid = str(fo.get("response_id") or "")[:32]
                        full_think_lens[si] = (len(th) if isinstance(th, str) else 0, rid)
        except OSError:
            pass

    counts: Counter[str] = Counter()
    timeline: list[dict[str, Any]] = []
    compactions: list[dict[str, Any]] = []
    ctx_series: list[dict[str, Any]] = []
    error_steps: list[dict[str, Any]] = []
    tool_counter: Counter[str] = Counter()

    total_think_ms = 0.0
    total_tool_ms = 0.0
    total_in = 0
    total_cache = 0
    total_out = 0
    total_think_chars = 0
    last_ts: float | None = None
    last_type: str = ""
    last_planner_tokens = 0
    active_model = ""
    latest_action_ev: dict[str, Any] = {}

    with tp.open("r", encoding="utf-8", errors="replace") as fh:
        for line in fh:
            s = line.strip()
            if not s:
                continue
            try:
                obj = json.loads(s)
            except json.JSONDecodeError:
                continue
            if not isinstance(obj, dict):
                continue
            etype = str(obj.get("type") or "UNKNOWN")
            counts[etype] += 1
            step_idx = int(obj.get("step_index") or 0)
            ts_s = _parse_iso_ts_opt(obj.get("created_at"))
            delta_ms = 0.0
            if ts_s is not None and last_ts is not None and ts_s >= last_ts:
                raw_d = (ts_s - last_ts) * 1000.0
                delta_ms = min(raw_d, 600_000.0)
            row: dict[str, Any] = {
                "step": step_idx,
                "type": etype,
                "delta_ms": round(delta_ms, 1),
                "status": str(obj.get("status") or "")[:24],
            }

            if etype == "PLANNER_RESPONSE":
                if delta_ms < 600_000.0:
                    total_think_ms += delta_ms
                in_t = int(obj.get("input_tokens") or 0)
                ca_t = int(obj.get("cache_read_tokens") or 0)
                out_t = int(obj.get("output_tokens") or 0)
                total_in += in_t
                total_cache += ca_t
                total_out += out_t
                last_planner_tokens = in_t + ca_t
                mdl = str(obj.get("model") or "")
                if mdl:
                    active_model = mdl
                t_chars, resp_id = full_think_lens.get(
                    step_idx,
                    (len(obj.get("thinking") or "") if isinstance(obj.get("thinking"), str) else 0, ""),
                )
                total_think_chars += t_chars
                tcalls = obj.get("tool_calls") if isinstance(obj.get("tool_calls"), list) else []
                tnames = []
                for tc in tcalls:
                    nm = str(tc.get("name") or tc.get("tool") or "") if isinstance(tc, Mapping) else str(tc)
                    if nm:
                        tnames.append(nm[:32])
                        tool_counter[nm[:32]] += 1
                row.update({
                    "model": mdl,
                    "in_tok": in_t,
                    "cache_tok": ca_t,
                    "out_tok": out_t,
                    "think_chars": t_chars,
                    "think_est": (t_chars + 3) // 4,
                    "tools": tnames[:4],
                    "response_id": resp_id,
                })
                latest_action_ev = {
                    "item_id": f"AGY-{chosen_cid[:8]}-STEP-{step_idx}",
                    "agy_model": mdl or active_model or "gemini-4-neon-xhigh",
                    "model": f"agy/{mdl or active_model or 'gemini-4-neon-xhigh'}",
                    "input_tokens": in_t,
                    "cache_read_tokens": ca_t,
                    "output_tokens": out_t,
                    "latency_ms": delta_ms,
                    "tool_names": tnames[:6],
                    "behavioral_regime": classify_behavioral_regime(tnames)["behavioral_regime"],
                }
            elif etype == "GENERIC":
                if delta_ms < 600_000.0 and last_type in ("PLANNER_RESPONSE", "GENERIC"):
                    total_tool_ms += delta_ms
                ec = obj.get("exit_code")
                has_err = bool(obj.get("error")) or (isinstance(ec, int) and ec != 0)
                has_media = bool(obj.get("media"))
                row.update({
                    "exit_code": int(ec) if isinstance(ec, int) else None,
                    "has_error": has_err,
                    "has_media": has_media,
                })
                if has_err:
                    error_steps.append({
                        "step": step_idx,
                        "exit_code": row["exit_code"],
                        "delta_ms": row["delta_ms"],
                        "status": row["status"],
                    })
            elif etype == "SYSTEM_MESSAGE":
                content_s = str(obj.get("content") or "")
                m_ctx = _CTX_PCT_RE.search(content_s)
                if m_ctx:
                    pct = float(m_ctx.group(1))
                    tok_used = int(m_ctx.group(2).replace(",", ""))
                    tok_ceil = int(m_ctx.group(3).replace(",", ""))
                    ctx_pt = {"step": step_idx, "ctx_pct": pct, "tokens": tok_used, "ceiling": tok_ceil}
                    ctx_series.append(ctx_pt)
                    row["ctx_pct"] = pct
                row["kind"] = (
                    "subagent_msg" if "sender=" in content_s else
                    ("context_hook" if m_ctx else
                    ("btw_merge" if "BTW-MERGE" in content_s else "system_notice"))
                )
            elif etype == "CHECKPOINT":
                in_c = int(obj.get("input_tokens") or 0)
                ca_c = int(obj.get("cache_read_tokens") or 0)
                cliff = {
                    "step": step_idx,
                    "pre_tokens": last_planner_tokens,
                    "checkpoint_tokens": in_c + ca_c,
                    "delta_ms": row["delta_ms"],
                }
                compactions.append(cliff)
                row.update(cliff)
            elif etype == "USER_INPUT":
                row["has_media"] = bool(obj.get("media"))

            timeline.append(row)
            if ts_s is not None:
                last_ts = ts_s
            last_type = etype

    tail_timeline = timeline[-max(32, min(int(max_events), 400)) :]
    total_steps = sum(counts.values())
    denom = total_in + total_cache
    cache_hit_pct = round(100.0 * total_cache / max(1, denom), 2) if denom > 0 else 0.0
    total_active_ms = total_think_ms + total_tool_ms
    think_share_pct = round(100.0 * total_think_ms / max(1.0, total_active_ms), 1)
    tool_share_pct = round(100.0 * total_tool_ms / max(1.0, total_active_ms), 1)
    tool_behav = classify_behavioral_regime([t for t, c in tool_counter.items() for _ in range(min(c, 50))])

    host_silicon: dict[str, Any] = {}
    try:
        load1, load5, load15 = (float(x) for x in Path("/proc/loadavg").read_text().split()[:3])
        mem_kv = {}
        for ml in Path("/proc/meminfo").read_text().splitlines()[:8]:
            k, v = ml.split(":", 1)
            mem_kv[k.strip()] = int(v.strip().split()[0])
        mem_total_mb = round(mem_kv.get("MemTotal", 0) / 1024.0, 1)
        mem_avail_mb = round(mem_kv.get("MemAvailable", 0) / 1024.0, 1)
        host_silicon = {
            "load_1m": load1,
            "load_5m": load5,
            "mem_total_mb": mem_total_mb,
            "mem_avail_mb": mem_avail_mb,
            "mem_used_pct": round(100.0 * (1.0 - mem_avail_mb / max(1.0, mem_total_mb)), 1),
        }
    except Exception:
        host_silicon = {}

    receipt: dict[str, Any] = {
        "ok": True,
        "contract": SESSION_SPINE_CONTRACT,
        "conv_id": chosen_cid,
        "conv_short": chosen_cid[:8],
        "active_model": active_model or "gemini-4-neon-xhigh",
        "gamma_id_weights": 0,
        "logprobs_available": False,
        "hidden_cot_text_exposed": False,
        "total_steps": total_steps,
        "event_counts": dict(counts),
        "totals": {
            "input_tokens": total_in,
            "cache_read_tokens": total_cache,
            "cache_hit_pct": cache_hit_pct,
            "output_tokens": total_out,
            "untruncated_thinking_chars": total_think_chars,
            "thinking_tokens_est": (total_think_chars + 3) // 4,
            "model_think_ms": round(total_think_ms, 1),
            "tool_runtime_ms": round(total_tool_ms, 1),
            "think_share_pct": think_share_pct,
            "tool_share_pct": tool_share_pct,
            "error_count": len(error_steps),
            "compaction_count": len(compactions),
        },
        "behavioral_profile": tool_behav,
        "top_tools": [{"tool": t, "count": int(c)} for t, c in tool_counter.most_common(10)],
        "compactions": compactions,
        "context_curve": ctx_series[-24:],
        "recent_errors": error_steps[-16:],
        "latest_action_event": latest_action_ev,
        "host_silicon": host_silicon,
        "timeline": tail_timeline,
        "constitutional_invariants": dict(CONSTITUTIONAL_INVARIANTS),
    }
    receipt["receipt_sha384"] = _canonical_sha384(receipt)
    return receipt


def probe_pytorch_8080_live_weights(
    prompt: str = "2+2=",
    *,
    mode: str = "direct",
    layer_idx: int = -1,
    tensor_name: str = "q_proj",
    tau: float = 0.12,
    top_k: int = 8,
    grid_size: int = 24,
    step_next_token: bool = False,
    prefix_token_ids: Sequence[int] = (),
    include_attention: bool = True,
    include_causal_grad: bool = False,
    base_url: str = DEFAULT_PYTORCH_URL,
    timeout_s: float = 6.0,
) -> dict[str, Any]:
    """Query loopback PyTorch :8080 /v1/weights/live and return a SHA-384 sealed live weight frame."""
    clean_base = _assert_loopback_url(base_url)
    clean_mode = str(mode or "direct").strip().lower()
    hosted_event: dict[str, Any] | None = None
    if clean_mode == "agy_shadow":
        spine = parse_full_session_telemetry_spine(max_events=120)
        hosted_event = spine.get("latest_action_event") or {"agy_model": "gemini-4-neon-xhigh", "tool_names": ["read_file"]}
        effective_prompt = build_action_only_witness_prompt(hosted_event)
    else:
        effective_prompt = str(prompt or "2+2=").strip()[:800]

    raw = _http_post_json(
        f"{clean_base}/v1/weights/live",
        {
            "messages": [{"role": "user", "content": effective_prompt}],
            "layer_idx": int(layer_idx),
            "tensor_name": str(tensor_name or "q_proj"),
            "tau": float(tau),
            "top_k": int(top_k),
            "grid_size": int(grid_size),
            "step_next_token": bool(step_next_token),
            "prefix_token_ids": [int(x) for x in prefix_token_ids],
            "include_attention": bool(include_attention),
            "include_causal_grad": bool(include_causal_grad),
        },
        timeout_s=timeout_s,
    )
    if clean_mode == "agy_shadow":
        raw["mode"] = "agy_shadow"
        raw["hosted_gamma_id_weights"] = 0
        raw["peer_gamma_id_weights"] = 1
        raw["privacy_mode"] = "action_only"
        raw["hosted_context"] = hosted_event
    else:
        raw["mode"] = clean_mode
        raw["hosted_gamma_id_weights"] = None
        raw["peer_gamma_id_weights"] = 1
        raw["privacy_mode"] = "local_direct"
    raw["bridge_contract"] = LIVE_WEIGHTS_CONTRACT
    raw["constitutional_invariants"] = dict(CONSTITUTIONAL_INVARIANTS)
    raw["receipt_sha384"] = _canonical_sha384(raw)
    return raw


def select_pytorch_8080_model(model_id: str, *, base_url: str = DEFAULT_PYTORCH_URL, timeout_s: float = 35.0) -> dict[str, Any]:
    """Hot-swap the local open-weights PyTorch model loaded on 127.0.0.1:8080."""
    clean_base = _assert_loopback_url(base_url)
    return _http_post_json(f"{clean_base}/v1/models/select", {"model": str(model_id).strip()}, timeout_s=timeout_s)
