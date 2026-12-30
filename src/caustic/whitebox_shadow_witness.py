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
from typing import Any, Mapping, Sequence
from urllib.parse import urlparse
import urllib.error
import urllib.request

WITNESS_CONTRACT: str = "gem-whitebox-shadow-witness/v1.0"
TOMOGRAPHY_CONTRACT: str = "gem-blackbox-tomography/v1.0"
DEFAULT_PYTORCH_URL: str = "http://127.0.0.1:8080"
DEFAULT_OLLAMA_URL: str = "http://127.0.0.1:11434"
DEFAULT_OLLAMA_MODEL: str = "gemma4:e4b"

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
