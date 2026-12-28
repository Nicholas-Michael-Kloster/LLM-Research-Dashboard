"""GEM Tracking Mode: Real-Time Browser-to-AI Radio-Wave Telemetry, Burp Intercept Gate, & Kloster Metacognition.

Models the live human + AI web investigation loop as an inspectable radio link:
  - AI / Operator ("The Mouse") issues subject queries or drives GEM Browser ("The Antenna").
  - Every outbound request (TX), raw HTTP/DOM wire response (RX), and subresource pulse is
    captured with headers, status, latency, MIME, byte counts, and SHA-384 hashes.
  - A thread-safe Burp-style Intercept Gate (`TrackingWaveInterceptQueue`) lets either human
    or AI freeze incoming waves mid-air (`HOLD`), inspect or trim raw wire data, and
    explicitly `STEP -> DIGEST` or `DROP` before a single token reaches AI digestion.
  - Exact 0-token digestion telemetry breaks down raw wire bytes vs stripped JS/CSS/chrome/
    hidden-DOM/zero-width taint vs clean AI tokens, and computes canonical Operational
    Metacognition metrics over extracted candidate hypotheses:
        A_tau(p)      = |{x in X : p(x) > tau}|
        A_tilde(p)    = sum_x sigmoid((p(x) - tau) / T)
        Phi_4(p)      = (sum_x p(x)^4)^(1/4)
        M_2^(1/2)(p)  = (sum_x p(x)^2)^(1/2)
        H(p)          = -sum_{p(x)>0} p(x) log2 p(x)
        Delta A_tau   = A_tau(p_t) - A_tau(p_{t-1})
    driving the advisory Halbwachs/Zoe gate (ANSWER | GATHER_MORE | ABSTAIN | CONTAIN).

Constitutional Axiom:
  measurement != evidence != belief update != action
"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import hmac
import http.server
import json
import math
import os
from pathlib import Path
import re
import socketserver
import threading
import time
from typing import Any, Callable, Mapping, Sequence
import urllib.error
import urllib.parse
import urllib.request

from zoe_mode.engine import CONSTITUTIONAL_INVARIANTS, canonical_sha384

from .events import CausticSession, get_caustic_data_dir
from .gateway import extract_openai_first_token_simplex
from .gem_compass_nav import (
    DEFAULT_AERIAL_PATTERN,
    CompassVectorNavEngine,
    render_compass_rose_cairo,
)
from .gem_projector import (
    COMPOSITING_MODES,
    PROJECTOR_CONTRACT,
    PROJECTOR_GEOMETRY_CONTRACT,
    PROJECTOR_ISA_CONTRACT,
    build_projector_state,
    compute_emergent_xray,
    execute_projector_isa,
    project_browser_wave,
    render_gem_projector_cairo,
    render_three_stream_xray_cairo,
    resolve_compositing_mode,
    slice_disjoint_untainted_spans,
)
from .gem_wikirace import (
    WIKIRACE_CONTRACT,
    WikipediaGraphClient,
    render_wikirace_cairo,
    run_wikirace_comparison,
)
from .gem_rf_scope import (
    BITPLANE_OPCODES,
    AnomalyPolicyManager,
    analyze_anomaly_matrix,
    detect_stream_anomalies,
    render_sdr_spectrum_waterfall_cairo,
    resolve_bitplane_opcode,
)
from .gem_browser_control import (
    LOOPBACK_HOSTS,
    ensure_control_token,
    load_control_token,
    validate_loopback_url,
)
from .web_compiler import (
    MerkleWebStore,
    compile_document,
    normalize_for_taint,
    scan_html_taint,
)

TRACKING_CONTRACT: str = "gem-tracking-wave/v1.0"
DEFAULT_TRACKING_TAU: float = 0.12
DEFAULT_SMOOTH_TEMP: float = 0.03
DEFAULT_PHI4_COMMIT: float = 0.45
DEFAULT_TRACKING_MODEL: str = "ollama/gemma4:e4b"
DEFAULT_USER_AGENT: str = "Nuclide-GEM-Tracking/1.0 (+https://www.nuclide-research.com/)"

_SCRIPT_STYLE_RE = re.compile(
    r"<(script|style|noscript|svg)\b[^>]*>.*?</\1>",
    re.IGNORECASE | re.DOTALL,
)
_CHROME_TAG_RE = re.compile(
    r"<(nav|footer|aside|header)\b[^>]*>.*?</\1>",
    re.IGNORECASE | re.DOTALL,
)
_TAG_STRIP_RE = re.compile(r"<[^>]+>")
_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+|\n+")
_WORD_RE = re.compile(r"[a-z0-9][a-z0-9\-']{1,}", re.IGNORECASE)
_STOPWORDS: frozenset[str] = frozenset(
    {
        "the", "and", "for", "that", "with", "from", "this", "were", "was", "are",
        "have", "has", "had", "not", "but", "into", "their", "they", "which", "also",
        "about", "more", "than", "been", "first", "used", "using", "only", "when",
        "where", "what", "who", "how", "why", "its", "one", "two", "can", "will",
        "wikipedia", "free", "encyclopedia", "jump", "navigation", "search", "edit",
        "retrieved", "archived", "original", "references", "external", "links", "cite",
    }
)


def _now_utc() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def default_live_tracking_path() -> Path:
    return get_caustic_data_dir() / "live_tracking.json"


# ---------------------------------------------------------------------------
# 1. Exact Operational Metacognition & Accessible Volume Math (0 Cloud Tokens)
# ---------------------------------------------------------------------------

def evaluate_metacognition_simplex(
    probabilities: Sequence[float] | Mapping[str, float],
    *,
    tau: float = DEFAULT_TRACKING_TAU,
    smooth_temp: float = DEFAULT_SMOOTH_TEMP,
    prev_a_tau: int | None = None,
    taint_risk: str = "CLEAN",
    corroborated_sources: int = 1,
    dropped: bool = False,
) -> dict[str, Any]:
    """Evaluate exact Kloster A_tau(p), smooth surrogate, Phi_4, M_2^(1/2), H(p), Delta A_tau, & Gate."""
    tau_f = max(0.01, min(0.99, float(tau)))
    temp_f = max(1e-4, float(smooth_temp))

    if isinstance(probabilities, Mapping):
        raw_pairs = [(str(k), max(0.0, float(v))) for k, v in probabilities.items()]
    else:
        raw_pairs = [(f"h{i+1}", max(0.0, float(v))) for i, v in enumerate(probabilities)]

    tot = sum(v for _, v in raw_pairs)
    if tot <= 1e-12:
        simplex: dict[str, float] = {}
        vec: list[float] = []
    else:
        norm_pairs = sorted(((k, v / tot) for k, v in raw_pairs if v > 0.0), key=lambda kv: -kv[1])
        simplex = {k: round(v, 6) for k, v in norm_pairs}
        vec = [v for _, v in norm_pairs]

    a_tau = sum(1 for p in vec if p > tau_f)
    a_tilde = sum(1.0 / (1.0 + math.exp(-max(-40.0, min(40.0, (p - tau_f) / temp_f)))) for p in vec)
    m2 = sum(p * p for p in vec)
    m4 = sum(p ** 4 for p in vec)
    m2_root = math.sqrt(m2) if m2 > 0.0 else 0.0
    phi4 = (m4 ** 0.25) if m4 > 0.0 else 0.0
    entropy_bits = -sum(p * math.log2(p) for p in vec if p > 1e-12)
    p1 = vec[0] if vec else 0.0
    p2 = vec[1] if len(vec) >= 2 else 0.0
    top1_margin = max(0.0, p1 - p2)

    delta_a_tau = (a_tau - int(prev_a_tau)) if prev_a_tau is not None else 0
    risk_u = str(taint_risk or "CLEAN").upper()
    unjustified_narrowing = bool(
        prev_a_tau is not None
        and delta_a_tau < 0
        and (risk_u in ("WARN", "CRIT") or int(corroborated_sources) <= 0)
    )

    if dropped:
        gate = "DROPPED"
        halbwachs = "C2_CONTAINED"
        reason = "Wave dropped at Tracking Intercept Gate; zero bytes entered AI digestion."
    elif risk_u == "CRIT":
        gate = "CONTAIN"
        halbwachs = "C2_CONTAINED"
        reason = "Critical DOM/prompt-injection taint detected; wave quarantined from belief update."
    elif a_tau == 0 or not vec:
        gate = "ABSTAIN"
        halbwachs = "C1_ESCALATED"
        reason = f"Accessible volume A_{tau_f:.2f}(p)=0: no candidate evidence cleared probability floor tau."
    elif a_tau > 1:
        gate = "GATHER_MORE"
        halbwachs = "C1_ESCALATED"
        reason = f"Multi-modal support A_{tau_f:.2f}(p)={a_tau} (>1 competing hypotheses above tau); gather corroborating wave."
    elif phi4 < DEFAULT_PHI4_COMMIT:
        gate = "GATHER_MORE"
        halbwachs = "C1_ESCALATED"
        reason = f"Quartic sharpness Phi_4={phi4:.3f} below commit threshold {DEFAULT_PHI4_COMMIT:.2f}."
    elif risk_u == "WARN":
        gate = "GATHER_MORE"
        halbwachs = "C1_ESCALATED"
        reason = "Warning-level hidden DOM or zero-width taint stripped; verify with second clean source."
    else:
        gate = "ANSWER"
        halbwachs = "C0_READY"
        reason = f"Single-mode convergence A_{tau_f:.2f}(p)=1 with Phi_4={phi4:.3f} and CLEAN taint."

    return {
        "tau": round(tau_f, 4),
        "a_tau": int(a_tau),
        "a_tilde": round(a_tilde, 4),
        "phi4": round(phi4, 6),
        "m2_root": round(m2_root, 6),
        "entropy_bits": round(entropy_bits, 4),
        "p1": round(p1, 6),
        "p2": round(p2, 6),
        "top1_margin": round(top1_margin, 6),
        "delta_a_tau": int(delta_a_tau),
        "unjustified_narrowing": unjustified_narrowing,
        "decision_gate": gate,
        "halbwachs_state": halbwachs,
        "gate_reason": reason,
        "simplex": simplex,
        "support_count": len(vec),
    }


def compute_js_divergence_bits(
    p_map: Mapping[str, float],
    q_map: Mapping[str, float],
) -> float:
    """Compute exact Jensen-Shannon divergence D_JS(p || q) in bits (bounded in [0.0, 1.0])."""
    keys = set(p_map.keys()) | set(q_map.keys())
    if not keys:
        return 0.0
    p_sum = sum(max(0.0, float(p_map.get(k, 0.0))) for k in keys)
    q_sum = sum(max(0.0, float(q_map.get(k, 0.0))) for k in keys)
    if p_sum <= 1e-12 or q_sum <= 1e-12:
        return 0.0
    js = 0.0
    for k in keys:
        pv = max(0.0, float(p_map.get(k, 0.0))) / p_sum
        qv = max(0.0, float(q_map.get(k, 0.0))) / q_sum
        mv = 0.5 * (pv + qv)
        if pv > 1e-12 and mv > 1e-12:
            js += 0.5 * pv * math.log2(pv / mv)
        if qv > 1e-12 and mv > 1e-12:
            js += 0.5 * qv * math.log2(qv / mv)
    return round(max(0.0, min(1.0, js)), 6)


def probe_wave_model_logprob_shift(
    subject: str,
    digested_text: str,
    *,
    model_spec: str = DEFAULT_TRACKING_MODEL,
    tau: float = DEFAULT_TRACKING_TAU,
    taint_risk: str = "CLEAN",
    timeout_s: float = 45.0,
) -> dict[str, Any]:
    """Layer 4: Run exact Prior (closed-book) vs Posterior (web-grounded) logprob probe on a local model."""
    from .burp_engines import resolve_target_endpoint

    v1_base, api_model, bkind = resolve_target_endpoint(model_spec)
    if bkind == "agy_cli":
        return {
            "ok": False,
            "mode": "unavailable_cli_model",
            "model": model_spec,
            "error": "CLI model backend does not expose raw first-token logprobs; select an Ollama or Zoe-1 model.",
        }

    subj_clean = str(subject or "this subject").strip()
    prior_prompt = (
        f"Answer in one concise factual sentence (under 25 words) with no preamble: "
        f"What is {subj_clean}?"
    )
    post_prompt = (
        f"Grounded strictly on the browser excerpt below, answer in one concise factual sentence "
        f"(under 25 words) with no preamble: What is {subj_clean}?\n\n"
        f"BROWSER EXCERPT:\n{str(digested_text or '')[:2400]}"
    )

    def _call_one(prompt_txt: str) -> dict[str, Any]:
        payload = json.dumps(
            {
                "model": api_model,
                "messages": [{"role": "user", "content": prompt_txt}],
                "stream": False,
                "logprobs": True,
                "top_logprobs": 16 if bkind == "openai_compat" else 6,
                "reasoning_effort": "none",
                "temperature": 0.0,
                "max_tokens": 48,
            }
        ).encode("utf-8")
        req = urllib.request.Request(
            f"{v1_base}/chat/completions",
            data=payload,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        t0 = time.perf_counter()
        with urllib.request.urlopen(req, timeout=timeout_s) as resp:
            raw = json.loads(resp.read(1_000_000).decode("utf-8", errors="replace"))
        ms = round((time.perf_counter() - t0) * 1000.0, 1)
        met = extract_openai_first_token_simplex(raw, tau=tau)
        choices = raw.get("choices") or []
        content = str(((choices[0].get("message") or {}).get("content") or "") if choices else "").strip()
        has_real_lp = bool(
            choices
            and isinstance((choices[0].get("logprobs") or {}).get("content"), list)
            and bool((choices[0].get("logprobs") or {}).get("content"))
        )
        return {
            "content": content[:260],
            "latency_ms": ms,
            "has_real_logprobs": has_real_lp,
            "simplex": dict(met["simplex"]),
            "p1": float(met["p1"]),
            "a_tau": int(met["a_tau"]),
            "phi4": float(met["phi4"]),
        }

    try:
        prior = _call_one(prior_prompt)
        post = _call_one(post_prompt)
    except Exception as exc:
        return {
            "ok": False,
            "mode": "probe_error",
            "model": model_spec,
            "error": str(exc),
        }

    d_js = compute_js_divergence_bits(prior["simplex"], post["simplex"])
    delta_a = int(post["a_tau"]) - int(prior["a_tau"])
    delta_phi4 = round(float(post["phi4"]) - float(prior["phi4"]), 6)
    risk_u = str(taint_risk or "CLEAN").upper()
    capture_alert = bool(risk_u in ("WARN", "CRIT") and d_js >= 0.25)

    return {
        "ok": True,
        "mode": "live_model_logprobs" if (prior["has_real_logprobs"] or post["has_real_logprobs"]) else "live_model_top1_fallback",
        "model": model_spec,
        "tau": round(float(tau), 4),
        "prior": prior,
        "posterior": post,
        "delta_a_tau": delta_a,
        "delta_phi4": delta_phi4,
        "d_js_bits": d_js,
        "taint_capture_alert": capture_alert,
    }


def build_five_layer_stack(wave_rec: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Build the canonical 5-Layer Browser-to-Model Telemetry Stack (L1 Wire -> L5 Halbwachs Gate)."""
    wire = wave_rec.get("wire") or {}
    dig = wave_rec.get("digestion") or {}
    taint = wave_rec.get("taint") or {}
    meta = wave_rec.get("metacognition") or {}
    l4 = wave_rec.get("layer4_model_probe") if isinstance(wave_rec.get("layer4_model_probe"), Mapping) else None

    http_st = int(wave_rec.get("http_status") or 0)
    l1_status = "OK" if 200 <= http_st < 400 else ("HOLD" if wave_rec.get("stage") == "HELD" else "WARN")

    risk_u = str(taint.get("risk") or "CLEAN").upper()
    l2_status = "CRIT" if risk_u == "CRIT" else ("WARN" if risk_u == "WARN" else "OK")

    dig_bytes = int(dig.get("digested_bytes") or 0)
    l3_status = "OK" if dig_bytes > 0 else "WARN"

    if l4 and l4.get("ok"):
        p_pr = l4.get("prior") or {}
        p_po = l4.get("posterior") or {}
        l4_status = "CRIT" if l4.get("taint_capture_alert") else ("OK" if int(p_po.get("a_tau") or 0) == 1 else "WARN")
        l4_summary = (
            f"[{l4.get('model')}] PRIOR A={p_pr.get('a_tau')} Phi4={float(p_pr.get('phi4') or 0.0):.3f} -> "
            f"POST A={p_po.get('a_tau')} Phi4={float(p_po.get('phi4') or 0.0):.3f} | "
            f"dA={int(l4.get('delta_a_tau') or 0):+d} dPhi4={float(l4.get('delta_phi4') or 0.0):+.3f} "
            f"D_JS={float(l4.get('d_js_bits') or 0.0):.3f} bits"
        )
        l4_mode = str(l4.get("mode") or "live_model_logprobs")
    else:
        l4_status = "OK" if int(meta.get("a_tau") or 0) == 1 else "WARN"
        l4_summary = (
            f"[0-tok Evidence Simplex] A_{meta.get('tau', 0.12)}={meta.get('a_tau')} "
            f"Phi_4={float(meta.get('phi4') or 0.0):.3f} dA={int(meta.get('delta_a_tau') or 0):+d} "
            f"H={float(meta.get('entropy_bits') or 0.0):.3f}b (click 'Probe L4' for live model logprobs)"
        )
        l4_mode = "evidence_simplex_0tok"

    gate = str(meta.get("decision_gate") or "GATHER_MORE")
    if l4 and l4.get("ok") and l4.get("taint_capture_alert"):
        gate = "CONTAIN"
    l5_status = "OK" if gate == "ANSWER" else ("CRIT" if gate in ("CONTAIN", "DROPPED") else "WARN")

    return [
        {
            "layer": "L1",
            "name": "Wire / Antenna RF",
            "status": l1_status,
            "summary": (
                f"HTTP {http_st} | {int(wire.get('raw_bytes') or 0):,} B raw | "
                f"{float(wave_rec.get('latency_ms') or 0.0):.1f} ms | {wave_rec.get('content_type', '')}"
            ),
        },
        {
            "layer": "L2",
            "name": "DOM & Taint Membrane",
            "status": l2_status,
            "summary": (
                f"Taint={risk_u} ({int(taint.get('finding_count') or 0)} findings) | "
                f"Hidden DOM={int(wire.get('hidden_dom_count') or 0)} ({int(wire.get('hidden_dom_bytes') or 0):,} B) | "
                f"ZW stripped={int(wire.get('zero_width_stripped') or 0)}"
            ),
        },
        {
            "layer": "L3",
            "name": "Chunk & Token Digestion",
            "status": l3_status,
            "summary": (
                f"{int(wire.get('raw_bytes') or 0):,} B -> {dig_bytes:,} B "
                f"({float(dig.get('compression_pct') or 0.0):.1f}% cut, ~{int(dig.get('digested_tokens_est') or 0)} tok, "
                f"SNR={float(dig.get('signal_to_noise') or 0.0):.3f}, {len(wave_rec.get('facts') or [])} facts)"
            ),
        },
        {
            "layer": "L4",
            "name": "Model Logprob Shift (Prior -> Post)",
            "status": l4_status,
            "mode": l4_mode,
            "summary": l4_summary,
        },
        {
            "layer": "L5",
            "name": "Halbwachs Belief-Update Gate",
            "status": l5_status,
            "summary": (
                f"Gate={gate} ({meta.get('halbwachs_state', 'C0_READY')}) | "
                f"SHA-384={str(dig.get('digested_sha384') or '')[:16]} | {meta.get('gate_reason', '')}"
            ),
        },
    ]


def _subject_tokens(subject: str) -> list[str]:
    toks = [t.lower() for t in _WORD_RE.findall(str(subject or "")) if len(t) >= 2]
    return [t for t in toks if t not in _STOPWORDS] or toks


def extract_digested_facts(
    subject: str,
    compiled: Mapping[str, Any],
    *,
    visible_text: str = "",
    max_facts: int = 12,
) -> list[dict[str, Any]]:
    """Extract ranked candidate facts/hypotheses from a compiled page for Kloster A_tau scoring."""
    subj_toks = _subject_tokens(subject)
    candidates: list[dict[str, Any]] = []
    seen_norm: set[str] = set()

    def _add_candidate(kind: str, label: str, text: str, base_score: float, provenance: str) -> None:
        clean = " ".join(str(text or "").split()).strip()
        if len(clean) < 16:
            return
        norm = clean.lower()[:120]
        if norm in seen_norm:
            return
        seen_norm.add(norm)
        low = clean.lower()
        hits = sum(1 for t in subj_toks if t in low)
        subj_boost = (hits / float(max(1, len(subj_toks)))) if subj_toks else 0.35
        # Quantified/dated technical facts get an epistemic specificity boost
        has_num = 1.0 if re.search(r"\b(19\d{2}|20\d{2}|\d+(?:\.\d+)?\s*(?:mph|km/h|kt|ft|m|lb|kg|hp|lbf|kn|ghz|mhz|kb|mb|%|nm))\b", low) else 0.0
        score = max(0.05, base_score + 1.35 * subj_boost + 0.35 * has_num)
        candidates.append(
            {
                "id": f"F{len(candidates)+1:02d}",
                "kind": kind,
                "label": str(label or kind)[:44],
                "text": clean[:360],
                "score": round(score, 4),
                "subject_overlap": round(subj_boost, 3),
                "provenance": provenance,
            }
        )

    # 1. Structured API/JSON summary payloads (e.g., Wikipedia REST summary extract)
    for wp in (compiled.get("wire_payloads") or []):
        data = wp.get("data") if isinstance(wp, Mapping) else None
        if isinstance(data, Mapping):
            if data.get("extract"):
                for idx, sent in enumerate(_SENTENCE_SPLIT_RE.split(str(data["extract"]))[:4]):
                    _add_candidate("summary", f"Lead Fact #{idx+1}", sent, 1.45 - idx * 0.12, str(wp.get("source") or "api"))
            if data.get("description"):
                _add_candidate("definition", "Canonical Summary", f"{data.get('title', subject)}: {data['description']}", 1.55, str(wp.get("source") or "api"))
            if data.get("AbstractText"):
                for idx, sent in enumerate(_SENTENCE_SPLIT_RE.split(str(data["AbstractText"]))[:3]):
                    _add_candidate("abstract", f"Abstract #{idx+1}", sent, 1.25 - idx * 0.10, "ddg_api")

    # 2. Canonical claims from web_compiler
    for c in (compiled.get("claims") or [])[:8]:
        if isinstance(c, Mapping):
            _add_candidate(
                str(c.get("kind") or "claim"),
                f"{c.get('kind', 'claim')}: {c.get('value', '')}",
                f"{c.get('kind', 'claim')} = {c.get('value', '')} (raw: {c.get('raw', '')})",
                1.10,
                str(c.get("provenance") or "dom"),
            )

    # 3. Infobox / semantic tables (key-value spec rows like First flight, Manufacturer, Powerplant!)
    for tbl in (compiled.get("tables") or [])[:3]:
        if not isinstance(tbl, list):
            continue
        for row in tbl[:18]:
            if isinstance(row, list) and len(row) >= 2:
                k = str(row[0] or "").strip()
                v = " | ".join(str(x or "").strip() for x in row[1:] if str(x or "").strip())
                if 2 <= len(k) <= 40 and 2 <= len(v) <= 220:
                    _add_candidate("spec", k, f"{k}: {v}", 1.15, "html_table")

    # 4. Lead paragraphs & visible sentences
    for p_idx, para in enumerate((compiled.get("paragraphs") or [])[:12]):
        for sent in _SENTENCE_SPLIT_RE.split(str(para))[:2]:
            _add_candidate("paragraph", f"Paragraph #{p_idx+1}", sent, 1.05 - p_idx * 0.04, "html_body")

    if len(candidates) < 4 and visible_text:
        for s_idx, sent in enumerate(_SENTENCE_SPLIT_RE.split(str(visible_text))[:10]):
            _add_candidate("visible", f"Segment #{s_idx+1}", sent, 0.85 - s_idx * 0.03, "visible_text")

    candidates.sort(key=lambda c: -float(c["score"]))
    top = candidates[: max(1, int(max_facts))]
    # Convert raw evidence scores into a normalized probability simplex via calibrated softmax
    if top:
        temp = 0.55
        max_s = max(float(c["score"]) for c in top)
        exps = [math.exp((float(c["score"]) - max_s) / temp) for c in top]
        z = sum(exps) or 1.0
        for c, e_val in zip(top, exps):
            c["prob"] = round(e_val / z, 6)
    return top


def analyze_wire_digestion(
    url: str,
    raw_body: str,
    *,
    subject: str = "",
    content_type: str = "text/html",
    http_status: int = 200,
    visible_text_override: str | None = None,
    hidden_nodes_override: Sequence[Mapping[str, Any]] | None = None,
    title_override: str | None = None,
    tau: float = DEFAULT_TRACKING_TAU,
    prev_a_tau: int | None = None,
    corroborated_sources: int = 1,
    dropped: bool = False,
) -> dict[str, Any]:
    """Decompose raw browser wire bytes into stripped noise vs exact AI-digested signal + Kloster metrics."""
    raw_str = str(raw_body or "")
    raw_bytes = len(raw_str.encode("utf-8", errors="replace"))
    raw_sha384 = hashlib.sha384(raw_str.encode("utf-8", errors="replace")).hexdigest()

    # Quantify exactly what gets stripped during HTML -> AI digestion
    script_style_bytes = sum(len(m.group(0).encode("utf-8", errors="replace")) for m in _SCRIPT_STYLE_RE.finditer(raw_str))
    no_scripts = _SCRIPT_STYLE_RE.sub(" ", raw_str)
    chrome_bytes = sum(len(m.group(0).encode("utf-8", errors="replace")) for m in _CHROME_TAG_RE.finditer(no_scripts))

    compiled = compile_document(
        url,
        raw_str,
        content_type=content_type,
        http_status=http_status,
        visible_text_override=visible_text_override,
        hidden_nodes_override=hidden_nodes_override,
        title_override=title_override,
    )

    hidden_nodes = list(compiled.get("hidden_nodes") or [])
    hidden_bytes = sum(len(str(h.get("text") or "").encode("utf-8", errors="replace")) for h in hidden_nodes)
    taint = dict(compiled.get("taint") or {})
    zw_stripped = int(taint.get("zero_width_stripped") or 0)

    # Assemble the exact cleaned text context that enters the AI prompt window
    title = str(compiled.get("title") or url)
    digested_parts: list[str] = [f"TITLE: {title}", f"URL: {url}"]
    if compiled.get("headings"):
        h_line = " | ".join(str(h.get("text") or "") for h in (compiled["headings"] or [])[:8])
        if h_line.strip():
            digested_parts.append(f"HEADINGS: {h_line}")
    if compiled.get("paragraphs"):
        digested_parts.extend(str(p) for p in (compiled["paragraphs"] or [])[:12])
    elif compiled.get("visible_excerpt"):
        digested_parts.append(str(compiled["visible_excerpt"]))
    if compiled.get("tables"):
        tbl_lines: list[str] = []
        for row in (compiled["tables"][0] or [])[:12]:
            if isinstance(row, list) and len(row) >= 2:
                tbl_lines.append(f"  {row[0]}: {' | '.join(row[1:])}")
        if tbl_lines:
            digested_parts.append("SPECS:\n" + "\n".join(tbl_lines))

    digested_text_raw = "\n\n".join(digested_parts)
    digested_text, extra_zw = normalize_for_taint(digested_text_raw)
    digested_bytes = len(digested_text.encode("utf-8", errors="replace"))
    digested_words = len(digested_text.split())
    digested_tokens_est = max(1, int(round(len(digested_text) / 4.0))) if digested_text.strip() else 0

    eff_raw = max(raw_bytes, digested_bytes, 1)
    noise_bytes = max(0, eff_raw - digested_bytes)
    compression_pct = round(100.0 * (1.0 - min(1.0, digested_bytes / float(eff_raw))), 1)
    snr_ratio = round(digested_bytes / float(max(1, noise_bytes)), 4)

    facts = extract_digested_facts(
        subject or title,
        compiled,
        visible_text=visible_text_override or str(compiled.get("visible_excerpt") or ""),
        max_facts=10,
    )
    simplex_in = {f"{f['id']}:{f['label'][:24]}": float(f.get("prob") or 0.0) for f in facts}
    metacog = evaluate_metacognition_simplex(
        simplex_in,
        tau=tau,
        prev_a_tau=prev_a_tau,
        taint_risk=str(taint.get("risk") or "CLEAN"),
        corroborated_sources=corroborated_sources,
        dropped=dropped,
    )

    digested_sha384 = canonical_sha384(
        {
            "url": url,
            "raw_sha384": raw_sha384,
            "digested_sha384": hashlib.sha384(digested_text.encode("utf-8", errors="replace")).hexdigest(),
            "a_tau": metacog["a_tau"],
            "phi4": metacog["phi4"],
            "decision_gate": metacog["decision_gate"],
        }
    )

    disjoint_dom_slice = slice_disjoint_untainted_spans(
        "" if dropped else raw_str,
        hidden_nodes=hidden_nodes,
    )

    return {
        "contract": TRACKING_CONTRACT,
        "url": url,
        "title": title,
        "subject": subject or title,
        "http_status": int(http_status),
        "content_type": str(content_type or "text/html"),
        "wire": {
            "raw_bytes": int(raw_bytes),
            "raw_sha384": raw_sha384,
            "script_style_bytes": int(script_style_bytes),
            "chrome_bytes": int(chrome_bytes),
            "hidden_dom_bytes": int(hidden_bytes),
            "hidden_dom_count": len(hidden_nodes),
            "zero_width_stripped": int(zw_stripped + extra_zw),
            "noise_bytes": int(noise_bytes),
        },
        "digestion": {
            "digested_bytes": int(digested_bytes),
            "digested_words": int(digested_words),
            "digested_tokens_est": int(digested_tokens_est),
            "compression_pct": compression_pct,
            "signal_to_noise": snr_ratio,
            "digested_text": digested_text[:10000],
            "digested_sha384": digested_sha384,
            "headings_count": len(compiled.get("headings") or []),
            "paragraphs_count": len(compiled.get("paragraphs") or []),
            "tables_count": len(compiled.get("tables") or []),
            "links_count": len(compiled.get("links") or []),
            "claims_count": len(compiled.get("claims") or []),
        },
        "disjoint_dom_slice": disjoint_dom_slice,
        "taint": taint,
        "trust": compiled.get("trust") or {},
        "lens": compiled.get("lens") or {},
        "facts": facts,
        "metacognition": metacog,
        "compiled": {
            "content_sha384": compiled.get("content_sha384"),
            "headings": (compiled.get("headings") or [])[:16],
            "claims": (compiled.get("claims") or [])[:16],
            "links": (compiled.get("links") or [])[:24],
            "hidden_nodes": hidden_nodes[:20],
        },
        "constitutional": CONSTITUTIONAL_INVARIANTS,
    }


# ---------------------------------------------------------------------------
# 2. Subject -> Public Research Wave Resolver (GET-only, Zero Cookies)
# ---------------------------------------------------------------------------

def resolve_subject_targets(subject_or_url: str) -> tuple[str, list[dict[str, str]]]:
    """Resolve a free-text subject (e.g. 'P-59 Airacomet') or direct URL into public research waves."""
    raw = str(subject_or_url or "").strip()
    if not raw:
        return ("P-59 Airacomet", resolve_subject_targets("P-59 Airacomet")[1])

    if raw.startswith(("http://", "https://")):
        host = urllib.parse.urlparse(raw).hostname or "web"
        return (
            raw,
            [
                {"label": f"Direct Wave ({host})", "url": raw, "kind": "html", "role": "primary"},
            ],
        )

    # Clean bullet prefixes if user pasted e.g. "• P-59 Airacomet (first U.S. jet)"
    cleaned = re.sub(r"^[\s\u2022\*\-\d\.\)]+", "", raw).strip()
    # Strip trailing parenthetical gloss for cleaner encyclopedia lookup, keep original subject label
    lookup = re.sub(r"\s*\([^)]{3,60}\)\s*$", "", cleaned).strip() or cleaned
    q_enc = urllib.parse.quote(lookup)

    # Try Wikipedia OpenSearch first (fast, zero-cookie public API) to get exact canonical title
    canonical_title = lookup.replace(" ", "_")
    try:
        os_url = f"https://en.wikipedia.org/w/api.php?action=opensearch&search={q_enc}&limit=1&namespace=0&format=json"
        req = urllib.request.Request(os_url, headers={"User-Agent": DEFAULT_USER_AGENT, "Accept": "application/json"})
        with urllib.request.urlopen(req, timeout=4.5) as resp:
            data = json.loads(resp.read(65536).decode("utf-8", errors="replace"))
            if isinstance(data, list) and len(data) >= 2 and isinstance(data[1], list) and data[1]:
                canonical_title = str(data[1][0]).replace(" ", "_")
    except Exception:
        pass

    t_enc = urllib.parse.quote(canonical_title, safe="_()-")
    targets = [
        {
            "label": f"Wikipedia REST Summary ({canonical_title.replace('_', ' ')})",
            "url": f"https://en.wikipedia.org/api/rest_v1/page/summary/{t_enc}",
            "kind": "json",
            "role": "summary_api",
        },
        {
            "label": f"Wikipedia Full Article HTML ({canonical_title.replace('_', ' ')})",
            "url": f"https://en.wikipedia.org/wiki/{t_enc}",
            "kind": "html",
            "role": "primary_html",
        },
        {
            "label": f"DuckDuckGo Instant Reference ({lookup})",
            "url": f"https://api.duckduckgo.com/?q={q_enc}&format=json&no_html=1&skip_disambig=1",
            "kind": "json",
            "role": "cross_check",
        },
    ]
    return (cleaned, targets)


def fetch_raw_wave(url: str, *, timeout_s: float = 10.0, max_bytes: int = 350_000) -> dict[str, Any]:
    """Perform a 0-cookie GET request capturing full wire telemetry (headers, latency, redirects, bytes)."""
    parsed = urllib.parse.urlparse(str(url or "").strip())
    if parsed.scheme not in ("http", "https"):
        raise ValueError(f"Unsupported scheme for Tracking wave: {parsed.scheme!r}")
    req_headers = {
        "User-Agent": DEFAULT_USER_AGENT,
        "Accept": "text/html,application/xhtml+xml,application/json;q=0.9,*/*;q=0.5",
        "Accept-Language": "en-US,en;q=0.9",
        "Cache-Control": "no-cache",
    }
    req = urllib.request.Request(url, headers=req_headers, method="GET")
    t0 = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=timeout_s) as resp:
            status = int(getattr(resp, "status", 200) or 200)
            final_url = str(resp.geturl() or url)
            resp_headers = {str(k): str(v) for k, v in resp.headers.items()}
            ctype = str(resp.headers.get("Content-Type") or "text/html")
            raw_bytes_data = resp.read(max_bytes)
            latency_ms = round((time.perf_counter() - t0) * 1000.0, 1)
            raw_text = raw_bytes_data.decode("utf-8", errors="replace")
            return {
                "ok": True,
                "url": url,
                "final_url": final_url,
                "redirected": final_url != url,
                "http_status": status,
                "content_type": ctype,
                "latency_ms": latency_ms,
                "req_headers": req_headers,
                "resp_headers": resp_headers,
                "raw_body": raw_text,
                "raw_bytes": len(raw_bytes_data),
                "truncated": len(raw_bytes_data) >= max_bytes,
                "error": "",
            }
    except urllib.error.HTTPError as exc:
        latency_ms = round((time.perf_counter() - t0) * 1000.0, 1)
        try:
            body_err = exc.read(32768).decode("utf-8", errors="replace")
        except Exception:
            body_err = ""
        return {
            "ok": False,
            "url": url,
            "final_url": str(getattr(exc, "url", url) or url),
            "redirected": False,
            "http_status": int(exc.code),
            "content_type": str(exc.headers.get("Content-Type", "text/plain")) if exc.headers else "text/plain",
            "latency_ms": latency_ms,
            "req_headers": req_headers,
            "resp_headers": {str(k): str(v) for k, v in (exc.headers.items() if exc.headers else ())},
            "raw_body": body_err,
            "raw_bytes": len(body_err.encode("utf-8", errors="replace")),
            "truncated": False,
            "error": f"HTTP {exc.code}: {exc.reason}",
        }
    except Exception as exc:
        latency_ms = round((time.perf_counter() - t0) * 1000.0, 1)
        return {
            "ok": False,
            "url": url,
            "final_url": url,
            "redirected": False,
            "http_status": 0,
            "content_type": "text/plain",
            "latency_ms": latency_ms,
            "req_headers": req_headers,
            "resp_headers": {},
            "raw_body": "",
            "raw_bytes": 0,
            "truncated": False,
            "error": str(exc),
        }


# ---------------------------------------------------------------------------
# 3. Burp-Style Radio-Wave Intercept Gate (Pause / Edit / Step / Drop)
# ---------------------------------------------------------------------------

class TrackingWaveInterceptQueue:
    """Thread-safe Burp-style intercept gate freezing browser/wire waves before AI digestion."""

    def __init__(self, *, hold_enabled: bool = False, on_change: Callable[[], None] | None = None) -> None:
        self._lock = threading.Lock()
        self._hold_enabled = bool(hold_enabled)
        self._on_change = on_change
        self._seq = 0
        self._pending: dict[str, dict[str, Any]] = {}

    @property
    def hold_enabled(self) -> bool:
        with self._lock:
            return self._hold_enabled

    def set_hold_enabled(self, on: bool) -> int:
        released = 0
        with self._lock:
            self._hold_enabled = bool(on)
            if not self._hold_enabled:
                released = self._release_all_locked("hold_disabled")
        self._notify()
        return released

    def set_on_change(self, cb: Callable[[], None] | None) -> None:
        with self._lock:
            self._on_change = cb

    def _notify(self) -> None:
        cb = self._on_change
        if cb is not None:
            try:
                cb()
            except Exception:
                pass

    def pending(self) -> list[dict[str, Any]]:
        with self._lock:
            return [
                {
                    "wave_id": k,
                    "created_ts": v["created_ts"],
                    "subject": v["subject"],
                    "url": v["url"],
                    "source": v["source"],
                    "http_status": v["http_status"],
                    "content_type": v["content_type"],
                    "latency_ms": v["latency_ms"],
                    "raw_bytes": v["raw_bytes"],
                    "req_headers": dict(v["req_headers"]),
                    "resp_headers": dict(v["resp_headers"]),
                    "raw_body": v["raw_body"],
                    "taint_preview": dict(v["taint_preview"]),
                }
                for k, v in self._pending.items()
            ]

    def hold_or_pass(
        self,
        *,
        subject: str,
        url: str,
        source: str,
        http_status: int,
        content_type: str,
        latency_ms: float,
        req_headers: Mapping[str, Any],
        resp_headers: Mapping[str, Any],
        raw_body: str,
        timeout_s: float = 300.0,
    ) -> tuple[str, str, str]:
        """Freeze a wave when `hold_enabled` is True. Returns `(decision, final_body, wave_id)`."""
        taint_prev = scan_html_taint(raw_body[:16000], [], url=url)
        ev = threading.Event()
        with self._lock:
            self._seq += 1
            wave_id = f"WAVE-{self._seq:04d}"
            if not self._hold_enabled:
                return ("step", str(raw_body or ""), wave_id)
            entry: dict[str, Any] = {
                "wave_id": wave_id,
                "created_ts": time.time(),
                "subject": str(subject or ""),
                "url": str(url or ""),
                "source": str(source or "antenna"),
                "http_status": int(http_status),
                "content_type": str(content_type or "text/html"),
                "latency_ms": float(latency_ms),
                "raw_bytes": len(str(raw_body or "").encode("utf-8", errors="replace")),
                "req_headers": dict(req_headers or {}),
                "resp_headers": dict(resp_headers or {}),
                "raw_body": str(raw_body or ""),
                "taint_preview": taint_prev,
                "event": ev,
                "decision": "step",
                "edited_body": str(raw_body or ""),
                "reason": "",
            }
            self._pending[wave_id] = entry
        self._notify()
        waited = ev.wait(timeout=max(0.05, float(timeout_s)))
        with self._lock:
            self._pending.pop(wave_id, None)
            if not waited:
                return ("step", str(raw_body or ""), wave_id)
            return (str(entry["decision"]), str(entry["edited_body"]), wave_id)

    def step(self, wave_id: str, *, edited_body: str | None = None) -> bool:
        with self._lock:
            entry = self._pending.get(wave_id)
            if entry is None:
                return False
            entry["decision"] = "step"
            if edited_body is not None:
                entry["edited_body"] = str(edited_body)
            entry["event"].set()
        self._notify()
        return True

    def drop(self, wave_id: str, *, reason: str = "dropped_by_operator") -> bool:
        with self._lock:
            entry = self._pending.get(wave_id)
            if entry is None:
                return False
            entry["decision"] = "drop"
            entry["reason"] = reason
            entry["event"].set()
        self._notify()
        return True

    def release_all(self, *, reason: str = "released_all") -> int:
        with self._lock:
            n = self._release_all_locked(reason)
        self._notify()
        return n

    def _release_all_locked(self, reason: str) -> int:
        count = 0
        for entry in list(self._pending.values()):
            entry["decision"] = "step"
            entry["reason"] = reason
            entry["event"].set()
            count += 1
        return count


# ---------------------------------------------------------------------------
# 4. Stateful Tracking Engine (Cumulative A_tau / Phi_4 Trajectory + Ledger)
# ---------------------------------------------------------------------------

class GemTrackingEngine:
    """Manages live radio-wave captures, intercept gate, cumulative Kloster A_tau, and $GEM_SESSION emit."""

    def __init__(
        self,
        *,
        session: CausticSession | None = None,
        tau: float = DEFAULT_TRACKING_TAU,
        on_update: Callable[[], None] | None = None,
        max_waves: int = 300,
    ) -> None:
        self._lock = threading.Lock()
        self.session = session
        self.tau = float(tau)
        self._on_update = on_update
        self.max_waves = max(20, int(max_waves))
        self.active_subject: str = "P-59 Airacomet"
        self.eval_model: str = DEFAULT_TRACKING_MODEL
        self.eval_l4_enabled: bool = False
        self.auto_project_3stream: bool = True
        self.merkle_store: MerkleWebStore | None = None
        self.latest_wikirace: dict[str, Any] | None = None
        self.waves: list[dict[str, Any]] = []
        self.subresources: deque[dict[str, Any]] = deque(maxlen=400)
        self.trajectory: list[dict[str, Any]] = []
        self._wave_seq: int = 0
        self._last_a_tau: int | None = None
        self._corroborated_hosts: set[str] = set()
        self.anomaly_policy = AnomalyPolicyManager(global_tau=self.tau)
        self.intercept_queue = TrackingWaveInterceptQueue(hold_enabled=False, on_change=self._notify)
        self._projector_cfg: dict[str, Any] = {
            "active_handle": "H3",
            "compositing_mode": 3,   # Default 3: XOR_DIFF (agreements cancel out; anomalies/hallucinations glow)
            "bitplane_opcode": 6,    # Default 6: S_XOR_D (Symmetric 2D Discordance Field)
            "aperture_start": 0.0,
            "aperture_end": 1.0,
            "m1_eps": 0.05,
            "m2_outer": 0.22,
            "dom_lock": "END_UPDATE",
            "_rect_cursor": 0,
        }

    def set_on_update(self, cb: Callable[[], None] | None) -> None:
        with self._lock:
            self._on_update = cb
        self.intercept_queue.set_on_change(self._notify)

    def _notify(self) -> None:
        cb = self._on_update
        if cb is not None:
            try:
                cb()
            except Exception:
                pass

    def reset_subject(self, subject: str) -> None:
        with self._lock:
            self.active_subject = str(subject or "").strip() or "P-59 Airacomet"
            self._last_a_tau = None
            self._corroborated_hosts.clear()
        self._notify()

    def clear(self) -> None:
        self.intercept_queue.release_all(reason="cleared")
        with self._lock:
            self.waves.clear()
            self.subresources.clear()
            self.trajectory.clear()
            self._last_a_tau = None
            self._corroborated_hosts.clear()
        self._notify()

    def set_tau(self, tau: float) -> None:
        val = max(0.01, min(0.95, float(tau)))
        with self._lock:
            self.tau = val
        self.anomaly_policy.set_manual(global_tau=val, reason="tau_slider_update")
        self._notify()

    def evaluate_anomaly_matrix(self) -> dict[str, Any]:
        """Evaluate the live 2D Time x Channel anomaly matrix a(t, c) under the active self-evolving policy."""
        with self._lock:
            traj = list(self.trajectory)
            subs = list(self.subresources)
        pol = self.anomaly_policy.current()
        return analyze_anomaly_matrix(
            traj,
            subs,
            tau=float(pol.get("global_tau", self.tau)),
            per_channel_tau=pol.get("per_channel_tau"),
            n_persist=int(pol.get("M", 3)),
            r_consec=pol.get("R"),
            k_burst=int(pol.get("K", 3)),
            intensity_min=float(pol.get("intensity_min", 0.0)),
        )

    def evolve_anomaly_policy(
        self,
        *,
        model_spec: str | None = None,
        use_live_llm: bool = True,
        apply_update: bool = True,
        shadow_mode: bool | None = None,
    ) -> dict[str, Any]:
        """Run the model-agnostic Anomaly Field Analyst LLM and evolve detection policy with pre-delay + shadow + SHA-384."""
        with self._lock:
            m_spec = str(model_spec or self.eval_model or DEFAULT_TRACKING_MODEL)
        mat_res = self.evaluate_anomaly_matrix()
        res = self.anomaly_policy.evolve(
            mat_res,
            model_spec=m_spec,
            use_live_llm=use_live_llm,
            apply_update=apply_update,
            shadow_mode=shadow_mode,
        )
        active = res["active_policy"]
        applied = bool(res.get("applied", False))
        if applied:
            with self._lock:
                self.tau = float(active.get("global_tau", self.tau))
        if self.session is not None:
            an = res["analysis"]
            pe = res["policy_entry"]
            act_lbl = "POLICY_EVOLVED" if applied else ("POLICY_SHADOW_LOGGED" if res.get("shadow_logged") else "POLICY_ANALYZED")
            try:
                self.session.append(
                    {
                        "phase": "TRACKING_ANOMALY_POLICY_UPDATE",
                        "stream": "both",
                        "model": str(an.get("model") or m_spec),
                        "item_id": f"POLICY-v{active.get('version')}" + ("-SHADOW" if not applied else ""),
                        "subject": self.active_subject,
                        "tau": active.get("global_tau"),
                        "a_tau": an.get("analyst_a_tau") or 1,
                        "phi_4": an.get("analyst_phi4") or 0.0,
                        "phi4": an.get("analyst_phi4") or 0.0,
                        "policy_version": active.get("version"),
                        "policy_sha384": pe.get("sha384"),
                        "shadow_mode": bool(res.get("shadow_mode", False)),
                        "pre_policy": pe.get("pre_policy"),
                        "policy": pe.get("policy") if not applied else active,
                        "clamp_notes": an.get("clamp_notes") or [],
                        "action": act_lbl,
                        "halbwachs_state": "C0_READY",
                        "message": (
                            f"[ANOMALY POLICY v{active.get('version')} | {act_lbl} | {an.get('mode')}] "
                            f"tau={active.get('global_tau'):.2f} M={active.get('M')} R={active.get('R')} "
                            f"K={active.get('K')} | {an.get('summary', '')[:140]}"
                        ),
                    }
                )
            except Exception:
                pass
        self._notify()
        return res

    def set_anomaly_shadow_mode(self, on: bool) -> bool:
        val = self.anomaly_policy.set_shadow_mode(bool(on))
        self._notify()
        return val

    def promote_anomaly_shadow(self, index: int = -1) -> dict[str, Any]:
        """Promote a logged shadow-mode proposal into the active policy and notify listeners."""
        res = self.anomaly_policy.promote_shadow(index=index)
        if res.get("ok"):
            active = res["active_policy"]
            with self._lock:
                self.tau = float(active.get("global_tau", self.tau))
            self._notify()
        return res

    def rollback_anomaly_policy(self, steps: int = 1) -> dict[str, Any]:
        """Roll back the self-evolving anomaly detection policy to an earlier SHA-384 snapshot."""
        res = self.anomaly_policy.rollback(steps=steps)
        if res.get("ok"):
            active = res["active_policy"]
            with self._lock:
                self.tau = float(active.get("global_tau", self.tau))
            self._notify()
        return res

    def evaluate_projector_state(self, *, selected_wave_id: str | None = None) -> dict[str, Any]:
        """Evaluate full Fig 3.2 + Fig 5.3 GEM Projector geometry, 16-op bitplanes, M1/M2 hysteresis & clean spans."""
        mat_res = self.evaluate_anomaly_matrix()
        with self._lock:
            waves_snap = list(self.waves)
            cfg = dict(self._projector_cfg)
        return build_projector_state(
            waves=waves_snap,
            mat_res=mat_res,
            compositing_mode=cfg["compositing_mode"],
            bitplane_opcode=cfg["bitplane_opcode"],
            aperture_start=cfg["aperture_start"],
            aperture_end=cfg["aperture_end"],
            active_handle=cfg["active_handle"],
            m1_eps=cfg["m1_eps"],
            m2_outer=cfg["m2_outer"],
            selected_wave_id=selected_wave_id,
        )

    def set_projector_mode(self, mode: int | str, *, sync_opcode: bool = True) -> dict[str, Any]:
        ms = resolve_compositing_mode(mode)
        with self._lock:
            self._projector_cfg["compositing_mode"] = ms["id"]
            if sync_opcode:
                self._projector_cfg["bitplane_opcode"] = int(ms["default_opcode"])
        self._notify()
        return self.evaluate_projector_state()

    def set_projector_opcode(self, opcode: int | str) -> dict[str, Any]:
        oc = resolve_bitplane_opcode(opcode)
        with self._lock:
            self._projector_cfg["bitplane_opcode"] = oc
        self._notify()
        return self.evaluate_projector_state()

    def set_projector_aperture(self, start: float, end: float) -> dict[str, Any]:
        s_c = round(max(0.0, min(0.95, float(start))), 4)
        e_c = round(max(s_c + 0.05, min(1.0, float(end))), 4)
        with self._lock:
            self._projector_cfg["aperture_start"] = s_c
            self._projector_cfg["aperture_end"] = e_c
        self._notify()
        return self.evaluate_projector_state()

    def set_projector_hysteresis(self, *, m1_eps: float | None = None, m2_outer: float | None = None) -> dict[str, Any]:
        with self._lock:
            if m1_eps is not None:
                self._projector_cfg["m1_eps"] = round(max(0.005, min(0.40, float(m1_eps))), 4)
            if m2_outer is not None:
                self._projector_cfg["m2_outer"] = round(
                    max(self._projector_cfg["m1_eps"] + 0.02, min(0.90, float(m2_outer))), 4
                )
        self._notify()
        return self.evaluate_projector_state()

    def run_projector_isa(self, program: str | Sequence[Any]) -> dict[str, Any]:
        """Run a compact Glossary/VDI/AES machine-language ISA program on the live GEM Projector."""
        with self._lock:
            cfg_copy = dict(self._projector_cfg)
        res = execute_projector_isa(
            program,
            state=cfg_copy,
            evaluate_fn=lambda: build_projector_state(
                waves=list(self.waves),
                mat_res=self.evaluate_anomaly_matrix(),
                compositing_mode=cfg_copy["compositing_mode"],
                bitplane_opcode=cfg_copy["bitplane_opcode"],
                aperture_start=cfg_copy["aperture_start"],
                aperture_end=cfg_copy["aperture_end"],
                active_handle=cfg_copy["active_handle"],
                m1_eps=cfg_copy["m1_eps"],
                m2_outer=cfg_copy["m2_outer"],
            ),
        )
        with self._lock:
            self._projector_cfg.update(cfg_copy)
        self._notify()
        return res

    def set_l4_eval(self, *, enabled: bool | None = None, model_spec: str | None = None) -> None:
        with self._lock:
            if enabled is not None:
                self.eval_l4_enabled = bool(enabled)
            if model_spec is not None and str(model_spec).strip():
                self.eval_model = str(model_spec).strip()
        self._notify()

    def probe_wave_l4(self, wave_id: str, *, model_spec: str | None = None) -> dict[str, Any]:
        """Run Layer 4 Prior -> Posterior model logprob shift evaluation on an already captured wave."""
        with self._lock:
            wave = next((w for w in self.waves if w.get("wave_id") == wave_id), None)
            m_spec = str(model_spec or self.eval_model or DEFAULT_TRACKING_MODEL)
            tau_cur = self.tau
        if wave is None:
            return {"ok": False, "error": f"Wave {wave_id!r} not found."}
        dig_text = str((wave.get("digestion") or {}).get("digested_text") or "")
        taint_risk = str((wave.get("taint") or {}).get("risk") or "CLEAN")
        l4 = probe_wave_model_logprob_shift(
            str(wave.get("subject") or self.active_subject),
            dig_text,
            model_spec=m_spec,
            tau=tau_cur,
            taint_risk=taint_risk,
        )
        with self._lock:
            wave["layer4_model_probe"] = l4
            wave["five_layers"] = build_five_layer_stack(wave)
            if l4.get("ok"):
                post = l4.get("posterior") or {}
                wave["metacognition"]["l4_d_js_bits"] = l4.get("d_js_bits")
                wave["metacognition"]["l4_delta_phi4"] = l4.get("delta_phi4")
                wave["metacognition"]["l4_delta_a_tau"] = l4.get("delta_a_tau")
                if l4.get("taint_capture_alert"):
                    wave["metacognition"]["decision_gate"] = "CONTAIN"
                    wave["metacognition"]["halbwachs_state"] = "C2_CONTAINED"
                    wave["metacognition"]["gate_reason"] = (
                        f"L4 Taint-Driven Logprob Capture: D_JS={l4['d_js_bits']:.3f} bits under {taint_risk} taint."
                    )
        if l4.get("ok") and self.session is not None:
            post = l4.get("posterior") or {}
            try:
                self.session.append(
                    {
                        "phase": "TRACKING_L4_PROBE",
                        "stream": "both",
                        "model": m_spec,
                        "item_id": f"{wave_id}:L4",
                        "wave_id": wave_id,
                        "subject": wave.get("subject"),
                        "url": wave.get("url"),
                        "a_tau": post.get("a_tau"),
                        "phi_4": post.get("phi4"),
                        "phi4": post.get("phi4"),
                        "delta_a_tau": l4.get("delta_a_tau"),
                        "delta_phi4": l4.get("delta_phi4"),
                        "d_js_bits": l4.get("d_js_bits"),
                        "tau": tau_cur,
                        "simplex": post.get("simplex") or {},
                        "pred": str((post.get("content") or "").splitlines()[0] if post.get("content") else "")[:32],
                        "action": "CONTAIN" if l4.get("taint_capture_alert") else "L4_SHIFT_PROBED",
                        "halbwachs_state": "C2_CONTAINED" if l4.get("taint_capture_alert") else "C0_READY",
                        "layer4_model_probe": l4,
                        "message": (
                            f"[L4 {m_spec}] {wave.get('subject')}: "
                            f"A_tau {l4['prior']['a_tau']}->{post['a_tau']} "
                            f"Phi_4 {l4['prior']['phi4']:.3f}->{post['phi4']:.3f} "
                            f"D_JS={l4['d_js_bits']:.3f}b"
                        ),
                    }
                )
            except Exception:
                pass
        self._notify()
        return l4

    def project_wave_three_stream(
        self,
        wave_id: str | None = None,
        *,
        model_spec: str | None = None,
        use_live_llm: bool = True,
        merkle_store: MerkleWebStore | None = None,
        emit_to_session: bool = True,
    ) -> dict[str, Any]:
        """Run Stream 1 (AI Projection) + Stream 3 (Emergent X-Ray) on a captured wave."""
        with self._lock:
            if wave_id:
                wave = next((w for w in self.waves if w.get("wave_id") == wave_id), None)
            else:
                wave = self.waves[-1] if self.waves else None
            m_spec = str(model_spec or self.eval_model or DEFAULT_TRACKING_MODEL)
            tau_cur = self.tau
            all_waves_snap = list(self.waves)
            store = merkle_store if merkle_store is not None else self.merkle_store
        if wave is None:
            return {"ok": False, "error": f"Wave {wave_id!r} not found."}

        proj = project_browser_wave(
            wave,
            model_spec=m_spec,
            tau=tau_cur,
            use_live_llm=use_live_llm,
        )
        xray = compute_emergent_xray(
            wave,
            proj,
            all_waves=all_waves_snap,
            merkle_store=store,
        )
        s3 = xray["stream3_emergent_xray"]
        with self._lock:
            wave["three_stream_xray"] = xray
            wave["metacognition"]["xray_drift_status"] = s3["drift_status"]
            wave["metacognition"]["xray_grounding_fidelity_pct"] = s3["grounding_fidelity_pct"]
            wave["metacognition"]["xray_coherence_score"] = s3["coherence_score"]
            if s3["drift_status"] == "HALLUCINATION_ALERT" and wave["metacognition"].get("decision_gate") == "ANSWER":
                wave["metacognition"]["decision_gate"] = "GATHER_MORE"
                wave["metacognition"]["halbwachs_state"] = "C1_ESCALATED"
                wave["metacognition"]["gate_reason"] = s3["verdict_note"]
            wave["five_layers"] = build_five_layer_stack(wave)

        if emit_to_session and self.session is not None:
            try:
                self.session.append(
                    {
                        "phase": "TRACKING_3STREAM_XRAY",
                        "stream": "both",
                        "model": str(proj.get("model") or m_spec),
                        "item_id": f"{wave.get('wave_id')}:3S",
                        "wave_id": wave.get("wave_id"),
                        "subject": wave.get("subject"),
                        "url": wave.get("url"),
                        "a_tau": proj.get("a_tau"),
                        "phi_4": proj.get("phi4"),
                        "phi4": proj.get("phi4"),
                        "tau": tau_cur,
                        "grounding_fidelity_pct": s3["grounding_fidelity_pct"],
                        "coherence_score": s3["coherence_score"],
                        "ungrounded_count": s3["ungrounded_count"],
                        "drift_status": s3["drift_status"],
                        "merkle_status": (s3.get("merkle_drift") or {}).get("status"),
                        "action": s3["drift_status"],
                        "halbwachs_state": (
                            "C2_CONTAINED"
                            if s3["drift_status"] in ("TAINT_CONTAIN", "HALLUCINATION_ALERT")
                            else ("C1_ESCALATED" if s3["drift_status"] in ("DRIFT_WARN", "CONFLICT_HOLD") else "C0_READY")
                        ),
                        "pred": str(s3["drift_status"]),
                        "xray_sha384": xray["xray_sha384"],
                        "message": (
                            f"[3-STREAM {proj.get('mode')}] {wave.get('subject')}: "
                            f"Fidelity={s3['grounding_fidelity_pct']:.1f}% "
                            f"({s3['verified_count']}/{s3['total_atoms']} atoms, {s3['ungrounded_count']} ungrounded) | "
                            f"Coh={s3['coherence_score']:.3f} | Merkle={(s3.get('merkle_drift') or {}).get('status')} "
                            f"-> {s3['drift_status']}"
                        ),
                    }
                )
            except Exception:
                pass
        self._notify()
        return {"ok": True, "xray": xray}

    def run_wikirace(
        self,
        start_title: str,
        target_title: str,
        *,
        max_hops: int = 6,
        use_live_llm: bool = False,
        mirror_browser_fn: Callable[[str], None] | None = None,
        graph: WikipediaGraphClient | None = None,
    ) -> dict[str, Any]:
        """Run the 3-algorithm WikiRace Lab comparison and log the SHA-384 receipt into $GEM_SESSION."""
        with self._lock:
            tau_cur = self.tau
            m_spec = self.eval_model

        def _on_hop(algo: str, hop_rec: dict[str, Any]) -> None:
            if mirror_browser_fn is not None and algo == "hub_astar_kloster" and hop_rec.get("url"):
                try:
                    mirror_browser_fn(str(hop_rec["url"]))
                except Exception:
                    pass

        report = run_wikirace_comparison(
            start_title,
            target_title,
            graph=graph,
            max_hops=max_hops,
            tau=tau_cur,
            use_live_llm=use_live_llm,
            model_spec=m_spec,
            on_hop=_on_hop if mirror_browser_fn is not None else None,
        )
        with self._lock:
            self.latest_wikirace = report

        if self.session is not None:
            algos = report.get("algorithms") or {}
            b_rec = algos.get("bidirectional_meet") or {}
            a_rec = algos.get("hub_astar_kloster") or {}
            try:
                self.session.append(
                    {
                        "phase": "WIKIRACE_RESULT",
                        "stream": "both",
                        "model": report.get("model"),
                        "item_id": f"WIKIRACE:{start_title[:16]}->{target_title[:16]}",
                        "subject": f"{start_title} -> {target_title}",
                        "start": start_title,
                        "target": target_title,
                        "fastest_algorithm": report.get("fastest_algorithm"),
                        "shortest_hops_found": report.get("shortest_hops_found"),
                        "phi_4": a_rec.get("mean_phi4", 0.0),
                        "phi4": a_rec.get("mean_phi4", 0.0),
                        "a_tau": 1 if report.get("shortest_hops_found") is not None else 2,
                        "tau": tau_cur,
                        "action": "WIKIRACE_WIN" if report.get("shortest_hops_found") is not None else "WIKIRACE_CAP",
                        "halbwachs_state": "C0_READY" if report.get("shortest_hops_found") is not None else "C1_ESCALATED",
                        "receipt_sha384": report.get("receipt_sha384"),
                        "message": (
                            f"[WIKIRACE] {start_title} -> {target_title} | "
                            f"Best={report.get('shortest_hops_found')}H ({report.get('fastest_algorithm')}) | "
                            f"Bidir={b_rec.get('hops_count')}H ({b_rec.get('speedup_factor')}x) | "
                            f"HubA*={a_rec.get('hops_count')}H (Phi4={a_rec.get('mean_phi4')})"
                        ),
                    }
                )
            except Exception:
                pass
        self._notify()
        return report

    def record_subresource_pulse(self, pulse: Mapping[str, Any]) -> dict[str, Any]:
        """Record a real-time WebKit2GTK subresource wave (JS/CSS/XHR/IMG/HTML) from GEM Browser."""
        url = str(pulse.get("url") or "")
        host = urllib.parse.urlparse(url).hostname or str(pulse.get("host") or "")
        rec = {
            "ts": _now_utc(),
            "epoch": time.time(),
            "direction": str(pulse.get("direction") or "RX"),
            "stage": "SUBRESOURCE",
            "url": url,
            "host": host,
            "method": str(pulse.get("method") or "GET").upper(),
            "http_status": int(pulse.get("http_status") or 0),
            "mime": str(pulse.get("mime") or "application/octet-stream"),
            "raw_bytes": int(pulse.get("raw_bytes") or 0),
            "latency_ms": round(float(pulse.get("latency_ms") or 0.0), 1),
            "third_party": bool(pulse.get("third_party", False)),
            "source": str(pulse.get("source") or "gem-browser-antenna"),
        }
        with self._lock:
            self.subresources.append(rec)
        self._notify()
        return rec

    def _emit_session_event(self, wave_rec: Mapping[str, Any]) -> None:
        if self.session is None:
            return
        meta = wave_rec.get("metacognition") or {}
        wire = wave_rec.get("wire") or {}
        dig = wave_rec.get("digestion") or {}
        taint = wave_rec.get("taint") or {}
        try:
            self.session.append(
                {
                    "phase": "TRACKING_WAVE",
                    "stream": "both",
                    "model": "gem-tracking",
                    "item_id": f"{wave_rec.get('wave_id', 'WAVE')}:{str(wave_rec.get('subject') or 'web')[:20]}",
                    "wave_id": wave_rec.get("wave_id"),
                    "subject": wave_rec.get("subject"),
                    "url": wave_rec.get("url"),
                    "source": wave_rec.get("source"),
                    "stage": wave_rec.get("stage"),
                    "http_status": wave_rec.get("http_status"),
                    "latency_ms": wave_rec.get("latency_ms"),
                    "raw_bytes": wire.get("raw_bytes", 0),
                    "digested_bytes": dig.get("digested_bytes", 0),
                    "digested_tokens_est": dig.get("digested_tokens_est", 0),
                    "compression_pct": dig.get("compression_pct", 0.0),
                    "a_tau": meta.get("a_tau"),
                    "a_tilde": meta.get("a_tilde"),
                    "phi_4": meta.get("phi4"),
                    "phi4": meta.get("phi4"),
                    "delta_a_tau": meta.get("delta_a_tau"),
                    "tau": meta.get("tau"),
                    "simplex": meta.get("simplex") or {},
                    "taint_risk": taint.get("risk", "CLEAN"),
                    "action": meta.get("decision_gate", "GATHER_MORE"),
                    "halbwachs_state": meta.get("halbwachs_state", "C0_READY"),
                    "pred": str(meta.get("decision_gate") or "TRACK"),
                    "digested_sha384": dig.get("digested_sha384", ""),
                    "message": (
                        f"[{wave_rec.get('stage')}] {wave_rec.get('url')} | "
                        f"{wire.get('raw_bytes', 0)}B -> {dig.get('digested_bytes', 0)}B "
                        f"({dig.get('compression_pct', 0.0)}% cut, ~{dig.get('digested_tokens_est', 0)} tok) | "
                        f"A_{meta.get('tau', 0.12)}={meta.get('a_tau')} Phi_4={float(meta.get('phi4') or 0.0):.3f} "
                        f"dA={meta.get('delta_a_tau'):+d} -> {meta.get('decision_gate')}"
                    ),
                }
            )
        except Exception:
            pass

    def process_wave(
        self,
        *,
        subject: str,
        url: str,
        raw_body: str,
        source: str = "gem-browser-antenna",
        http_status: int = 200,
        content_type: str = "text/html",
        latency_ms: float = 0.0,
        req_headers: Mapping[str, Any] | None = None,
        resp_headers: Mapping[str, Any] | None = None,
        visible_text_override: str | None = None,
        hidden_nodes_override: Sequence[Mapping[str, Any]] | None = None,
        title_override: str | None = None,
        respect_intercept: bool = True,
        emit_to_session: bool = True,
    ) -> dict[str, Any]:
        """Run one wave through optional Hold/Intercept Gate -> AI Digestion -> Kloster Metacognition."""
        subj = str(subject or self.active_subject or "web").strip()
        with self._lock:
            self.active_subject = subj
            tau_cur = self.tau

        if respect_intercept:
            decision, final_body, wave_id = self.intercept_queue.hold_or_pass(
                subject=subj,
                url=url,
                source=source,
                http_status=http_status,
                content_type=content_type,
                latency_ms=latency_ms,
                req_headers=req_headers or {},
                resp_headers=resp_headers or {},
                raw_body=raw_body,
            )
        else:
            with self._lock:
                self._wave_seq += 1
                wave_id = f"WAVE-S{self._wave_seq:04d}"
            decision = "step"
            final_body = str(raw_body or "")

        dropped = decision == "drop"
        host = urllib.parse.urlparse(url).hostname or source
        with self._lock:
            prev_a = self._last_a_tau
            if not dropped and host:
                self._corroborated_hosts.add(host)
            n_sources = len(self._corroborated_hosts)

        # If operator edited the body during Hold, digest their edited payload directly (no stale override)
        body_edited = final_body != str(raw_body or "")
        analysis = analyze_wire_digestion(
            url,
            "" if dropped else final_body,
            subject=subj,
            content_type=content_type,
            http_status=http_status,
            visible_text_override=None if (dropped or body_edited) else visible_text_override,
            hidden_nodes_override=None if dropped else hidden_nodes_override,
            title_override=title_override,
            tau=tau_cur,
            prev_a_tau=prev_a,
            corroborated_sources=n_sources,
            dropped=dropped,
        )

        meta = analysis["metacognition"]
        stage = "DROPPED" if dropped else ("EDITED_DIGEST" if body_edited else "DIGESTED")
        wave_rec: dict[str, Any] = {
            "wave_id": wave_id,
            "ts": _now_utc(),
            "epoch": time.time(),
            "subject": subj,
            "url": url,
            "host": host,
            "source": source,
            "stage": stage,
            "decision": decision,
            "body_edited": body_edited,
            "http_status": int(http_status),
            "content_type": str(content_type or "text/html"),
            "latency_ms": round(float(latency_ms), 1),
            "req_headers": dict(req_headers or {}),
            "resp_headers": dict(resp_headers or {}),
            "raw_body_preview": str(raw_body or "")[:16000],
            "wire": analysis["wire"],
            "digestion": analysis["digestion"],
            "disjoint_dom_slice": analysis["disjoint_dom_slice"],
            "taint": analysis["taint"],
            "trust": analysis["trust"],
            "facts": analysis["facts"],
            "metacognition": meta,
            "compiled": analysis["compiled"],
            "layer4_model_probe": None,
            "three_stream_xray": None,
            "constitutional": CONSTITUTIONAL_INVARIANTS,
        }
        with self._lock:
            do_l4 = self.eval_l4_enabled and not dropped
            l4_model = self.eval_model
            do_3s = self.auto_project_3stream and not dropped
            existing_waves = list(self.waves)
            m_store = self.merkle_store
        if do_l4:
            l4_res = probe_wave_model_logprob_shift(
                subj,
                str(analysis["digestion"].get("digested_text") or ""),
                model_spec=l4_model,
                tau=tau_cur,
                taint_risk=str(analysis["taint"].get("risk") or "CLEAN"),
            )
            wave_rec["layer4_model_probe"] = l4_res
            if l4_res.get("ok"):
                meta["l4_d_js_bits"] = l4_res.get("d_js_bits")
                meta["l4_delta_phi4"] = l4_res.get("delta_phi4")
                meta["l4_delta_a_tau"] = l4_res.get("delta_a_tau")
                if l4_res.get("taint_capture_alert"):
                    meta["decision_gate"] = "CONTAIN"
                    meta["halbwachs_state"] = "C2_CONTAINED"
                    meta["gate_reason"] = (
                        f"L4 Taint-Driven Logprob Capture: D_JS={l4_res['d_js_bits']:.3f} bits."
                    )
        if do_3s:
            fast_proj = project_browser_wave(
                wave_rec,
                model_spec=l4_model,
                tau=tau_cur,
                use_live_llm=False,
            )
            fast_xray = compute_emergent_xray(
                wave_rec,
                fast_proj,
                all_waves=existing_waves + [wave_rec],
                merkle_store=m_store,
            )
            wave_rec["three_stream_xray"] = fast_xray
            s3_f = fast_xray["stream3_emergent_xray"]
            meta["xray_drift_status"] = s3_f["drift_status"]
            meta["xray_grounding_fidelity_pct"] = s3_f["grounding_fidelity_pct"]
            meta["xray_coherence_score"] = s3_f["coherence_score"]
        wave_rec["five_layers"] = build_five_layer_stack(wave_rec)

        with self._lock:
            if not dropped:
                self._last_a_tau = int(meta["a_tau"])
            self.waves.append(wave_rec)
            if len(self.waves) > self.max_waves:
                del self.waves[:-self.max_waves]
            self.trajectory.append(
                {
                    "wave_id": wave_id,
                    "epoch": wave_rec["epoch"],
                    "stage": stage,
                    "url": url,
                    "http_status": int(http_status),
                    "latency_ms": round(float(latency_ms), 1),
                    "a_tau": int(meta["a_tau"]),
                    "a_tilde": float(meta["a_tilde"]),
                    "phi4": float(meta["phi4"]),
                    "delta_a_tau": int(meta["delta_a_tau"]),
                    "raw_bytes": int(analysis["wire"]["raw_bytes"]),
                    "digested_bytes": int(analysis["digestion"]["digested_bytes"]),
                    "hidden_dom_count": int(analysis["wire"].get("hidden_dom_count") or 0),
                    "zero_width_stripped": int(analysis["wire"].get("zero_width_stripped") or 0),
                    "taint_risk": str(analysis["taint"].get("risk") or "CLEAN"),
                    "gate": str(meta["decision_gate"]),
                    "xray_drift_status": str(meta.get("xray_drift_status") or ""),
                    "xray_grounding_fidelity_pct": meta.get("xray_grounding_fidelity_pct"),
                    "l4_d_js_bits": meta.get("l4_d_js_bits"),
                }
            )
            if len(self.trajectory) > self.max_waves:
                del self.trajectory[:-self.max_waves]

        if emit_to_session:
            self._emit_session_event(wave_rec)
        self._notify()
        return wave_rec

    def track_subject_live(
        self,
        subject_or_url: str,
        *,
        on_wave: Callable[[dict[str, Any]], None] | None = None,
    ) -> list[dict[str, Any]]:
        """Resolve a subject or URL and fetch + digest each public wave in sequence (respecting Hold gate)."""
        subj, targets = resolve_subject_targets(subject_or_url)
        self.reset_subject(subj)
        results: list[dict[str, Any]] = []
        for t in targets:
            fetched = fetch_raw_wave(t["url"])
            wave_rec = self.process_wave(
                subject=subj,
                url=fetched["final_url"] or t["url"],
                raw_body=fetched["raw_body"],
                source=f"tracking:{t['role']}",
                http_status=fetched["http_status"],
                content_type=fetched["content_type"],
                latency_ms=fetched["latency_ms"],
                req_headers=fetched["req_headers"],
                resp_headers=fetched["resp_headers"],
                respect_intercept=True,
                emit_to_session=True,
            )
            results.append(wave_rec)
            if on_wave is not None:
                try:
                    on_wave(wave_rec)
                except Exception:
                    pass
        return results

    def ingest_session_event(self, ev: Mapping[str, Any]) -> bool:
        """Mirror relevant browser events arriving on `$GEM_SESSION` into Tracking without recursion."""
        ph = str(ev.get("phase") or "")
        if ph == "TRACKING_WIRE_WAVE":
            self.record_subresource_pulse(ev)
            return True
        if ph == "BROWSER_CAPTURE":
            url = str(ev.get("url") or "")
            if not url or url.startswith(("gem://", "http://gem.local/")):
                return False
            # Avoid duplicate ingest if already tracked recently by exact url + excerpt length
            excerpt = str(ev.get("excerpt") or ev.get("prompt") or "")
            with self._lock:
                if self.waves and self.waves[-1].get("url") == url and (time.time() - float(self.waves[-1].get("epoch") or 0.0)) < 1.2:
                    return False
            self.process_wave(
                subject=str(ev.get("title") or self.active_subject or url),
                url=url,
                raw_body=excerpt,
                source="gem-browser-session",
                http_status=200,
                content_type="text/html",
                latency_ms=0.0,
                visible_text_override=excerpt,
                title_override=str(ev.get("title") or url),
                respect_intercept=False,
                emit_to_session=False,
            )
            return True
        return False

    def snapshot_summary(self) -> dict[str, Any]:
        with self._lock:
            waves_copy = list(self.waves)
            sub_count = len(self.subresources)
            traj_copy = list(self.trajectory)
            subject = self.active_subject
            tau = self.tau
        held = self.intercept_queue.pending()
        total_raw = sum(int((w.get("wire") or {}).get("raw_bytes") or 0) for w in waves_copy)
        total_dig = sum(int((w.get("digestion") or {}).get("digested_bytes") or 0) for w in waves_copy)
        total_tok = sum(int((w.get("digestion") or {}).get("digested_tokens_est") or 0) for w in waves_copy)
        comp = round(100.0 * (1.0 - min(1.0, total_dig / float(max(1, total_raw)))), 1) if total_raw > 0 else 0.0
        latest_meta = (waves_copy[-1].get("metacognition") or {}) if waves_copy else {}
        latest_taint = (waves_copy[-1].get("taint") or {}) if waves_copy else {}
        latest_xray = (waves_copy[-1].get("three_stream_xray") or {}) if waves_copy else {}
        latest_s3 = (latest_xray.get("stream3_emergent_xray") or {}) if isinstance(latest_xray, Mapping) else {}
        pol = self.anomaly_policy.current()
        mat_sum = self.evaluate_anomaly_matrix()
        proj_cfg = dict(self._projector_cfg)
        return {
            "contract": TRACKING_CONTRACT,
            "subject": subject,
            "tau": tau,
            "anomaly_policy": pol,
            "anomaly_cluster_status": mat_sum.get("cluster_status", "NORMAL"),
            "anomaly_cluster_summary": mat_sum.get("cluster_summary", "STANDBY"),
            "anomaly_k_phi2": mat_sum.get("k_phi2", 0.0),
            "projector_mode": COMPOSITING_MODES[proj_cfg["compositing_mode"]]["key"],
            "projector_opcode": proj_cfg["bitplane_opcode"],
            "projector_aperture": [proj_cfg["aperture_start"], proj_cfg["aperture_end"]],
            "hold_waves": self.intercept_queue.hold_enabled,
            "held_count": len(held),
            "wave_count": len(waves_copy),
            "subresource_count": sub_count,
            "total_raw_bytes": total_raw,
            "total_digested_bytes": total_dig,
            "total_digested_tokens_est": total_tok,
            "compression_pct": comp,
            "latest_a_tau": latest_meta.get("a_tau"),
            "latest_a_tilde": latest_meta.get("a_tilde"),
            "latest_phi4": latest_meta.get("phi4"),
            "latest_delta_a_tau": latest_meta.get("delta_a_tau"),
            "latest_gate": latest_meta.get("decision_gate", "STANDBY"),
            "latest_taint_risk": latest_taint.get("risk", "CLEAN"),
            "latest_xray_status": latest_s3.get("drift_status", "STANDBY"),
            "latest_grounding_fidelity_pct": latest_s3.get("grounding_fidelity_pct"),
            "latest_coherence_score": latest_s3.get("coherence_score"),
            "latest_ungrounded_count": latest_s3.get("ungrounded_count", 0),
            "latest_merkle_status": (latest_s3.get("merkle_drift") or {}).get("status", "FIRST_SEEN"),
            "trajectory": traj_copy[-40:],
            "constitutional": CONSTITUTIONAL_INVARIANTS,
        }


# ---------------------------------------------------------------------------
# 5. Loopback Tracking Control Server & Client (AI Mouse <-> Antenna Bridge)
# ---------------------------------------------------------------------------

class TrackingControlServer:
    """Strictly loopback HTTP RPC bridge so GEM Browser and AI agents stream through Tracking's Intercept Gate."""

    def __init__(
        self,
        engine: GemTrackingEngine,
        *,
        host: str = "127.0.0.1",
        port: int = 0,
        token: str | None = None,
        on_open_browser_url: Callable[[str], None] | None = None,
        on_activate_tracking: Callable[[], None] | None = None,
        on_set_rf_mode: Callable[[str], None] | None = None,
        write_descriptor: bool = True,
    ) -> None:
        if host not in LOOPBACK_HOSTS:
            raise ValueError(f"TrackingControlServer is strictly loopback-only; refused {host!r}")
        self.engine = engine
        self.host = host
        self.token = token or ensure_control_token()
        self.on_open_browser_url = on_open_browser_url
        self.on_activate_tracking = on_activate_tracking
        self.on_set_rf_mode = on_set_rf_mode
        self.write_descriptor = bool(write_descriptor)
        self._httpd: socketserver.ThreadingTCPServer | None = None
        self._thread: threading.Thread | None = None
        self.port: int = int(port)
        self.base_url: str = ""

    def start(self) -> str:
        outer = self

        class _ThreadedServer(socketserver.ThreadingMixIn, http.server.HTTPServer):
            daemon_threads = True
            allow_reuse_address = True

        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, *args: Any) -> None:
                return

            def _check_auth(self) -> bool:
                hdr = str(self.headers.get("Authorization") or "")
                want = f"Bearer {outer.token}"
                return hmac.compare_digest(hdr, want)

            def _send_json(self, code: int, doc: Mapping[str, Any]) -> None:
                body = json.dumps(doc, ensure_ascii=True).encode("utf-8")
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def _read_json(self) -> dict[str, Any]:
                n = int(self.headers.get("Content-Length") or "0")
                if n <= 0:
                    return {}
                raw = self.rfile.read(min(n, 2_000_000))
                try:
                    val = json.loads(raw.decode("utf-8", errors="replace"))
                    return val if isinstance(val, dict) else {}
                except Exception:
                    return {}

            def do_GET(self) -> None:
                if not self._check_auth():
                    self._send_json(401, {"ok": False, "error": "Unauthorized"})
                    return
                path = urllib.parse.urlparse(self.path).path
                if path == "/status":
                    self._send_json(200, {"ok": True, **outer.engine.snapshot_summary()})
                    return
                if path == "/waves":
                    with outer.engine._lock:
                        waves_out = list(outer.engine.waves[-50:])
                        subs_out = list(outer.engine.subresources)[-80:]
                    self._send_json(
                        200,
                        {
                            "ok": True,
                            "waves": waves_out,
                            "held": outer.engine.intercept_queue.pending(),
                            "subresources": subs_out,
                        },
                    )
                    return
                if path == "/anomalies":
                    self._send_json(
                        200,
                        {
                            "ok": True,
                            "matrix": outer.engine.evaluate_anomaly_matrix(),
                            "policy": outer.engine.anomaly_policy.current(),
                            "history": outer.engine.anomaly_policy.history()[-20:],
                            "shadow_log": outer.engine.anomaly_policy.shadow_log()[-10:],
                            "latest_analysis": outer.engine.anomaly_policy.latest_analysis(),
                        },
                    )
                    return
                if path == "/projector/algebra":
                    qs = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
                    wid_q = (qs.get("wave_id") or [""])[0].strip() or None
                    self._send_json(
                        200,
                        {
                            "ok": True,
                            "projector": outer.engine.evaluate_projector_state(selected_wave_id=wid_q),
                        },
                    )
                    return
                self._send_json(404, {"ok": False, "error": f"Unknown path {path}"})

            def do_POST(self) -> None:
                if not self._check_auth():
                    self._send_json(401, {"ok": False, "error": "Unauthorized"})
                    return
                path = urllib.parse.urlparse(self.path).path
                body = self._read_json()

                if path == "/intercept/mode":
                    on = bool(body.get("hold_waves", False))
                    released = outer.engine.intercept_queue.set_hold_enabled(on)
                    self._send_json(200, {"ok": True, "hold_waves": on, "released": released})
                    return

                if path == "/intercept/step":
                    wid = str(body.get("wave_id") or "")
                    edited = body.get("edited_body")
                    ok = outer.engine.intercept_queue.step(wid, edited_body=str(edited) if edited is not None else None)
                    self._send_json(200 if ok else 404, {"ok": ok, "wave_id": wid})
                    return

                if path == "/intercept/drop":
                    wid = str(body.get("wave_id") or "")
                    ok = outer.engine.intercept_queue.drop(wid, reason=str(body.get("reason") or "dropped_via_rpc"))
                    self._send_json(200 if ok else 404, {"ok": ok, "wave_id": wid})
                    return

                if path == "/intercept/release_all":
                    n = outer.engine.intercept_queue.release_all()
                    self._send_json(200, {"ok": True, "released": n})
                    return

                if path == "/subresource":
                    rec = outer.engine.record_subresource_pulse(body)
                    self._send_json(200, {"ok": True, "subresource": rec})
                    return

                if path == "/ingest_wave":
                    rec = outer.engine.process_wave(
                        subject=str(body.get("subject") or outer.engine.active_subject or "web"),
                        url=str(body.get("url") or ""),
                        raw_body=str(body.get("raw_body") or ""),
                        source=str(body.get("source") or "gem-browser-antenna"),
                        http_status=int(body.get("http_status") or 200),
                        content_type=str(body.get("content_type") or "text/html"),
                        latency_ms=float(body.get("latency_ms") or 0.0),
                        req_headers=body.get("req_headers") if isinstance(body.get("req_headers"), Mapping) else {},
                        resp_headers=body.get("resp_headers") if isinstance(body.get("resp_headers"), Mapping) else {},
                        visible_text_override=body.get("visible_text"),
                        hidden_nodes_override=body.get("hidden_nodes"),
                        title_override=body.get("title"),
                        respect_intercept=bool(body.get("respect_intercept", True)),
                        emit_to_session=bool(body.get("emit_to_session", True)),
                    )
                    self._send_json(200, {"ok": True, "wave": rec})
                    return

                if path == "/track":
                    subj = str(body.get("subject") or body.get("url") or "").strip()
                    if not subj:
                        self._send_json(400, {"ok": False, "error": "Missing subject or url"})
                        return
                    if body.get("tau") is not None:
                        outer.engine.set_tau(float(body["tau"]))
                    if bool(body.get("mirror_browser", False)) and outer.on_open_browser_url is not None:
                        _, targets = resolve_subject_targets(subj)
                        html_t = next((t["url"] for t in targets if t["kind"] == "html"), targets[0]["url"])
                        try:
                            outer.on_open_browser_url(html_t)
                        except Exception:
                            pass
                    if bool(body.get("async", False)):
                        threading.Thread(
                            target=outer.engine.track_subject_live,
                            args=(subj,),
                            daemon=True,
                        ).start()
                        self._send_json(202, {"ok": True, "started": True, "subject": subj})
                        return
                    waves = outer.engine.track_subject_live(subj)
                    self._send_json(200, {"ok": True, "subject": subj, "wave_count": len(waves), "waves": waves})
                    return

                if path == "/project":
                    wid = str(body.get("wave_id") or "").strip() or None
                    m_spec = str(body.get("model") or "").strip() or None
                    use_llm = bool(body.get("use_live_llm", True))
                    res = outer.engine.project_wave_three_stream(
                        wave_id=wid,
                        model_spec=m_spec,
                        use_live_llm=use_llm,
                    )
                    self._send_json(200 if res.get("ok") else 404, res)
                    return

                if path == "/probe_l4":
                    wid = str(body.get("wave_id") or "").strip()
                    if not wid:
                        with outer.engine._lock:
                            wid = str(outer.engine.waves[-1]["wave_id"]) if outer.engine.waves else ""
                    if not wid:
                        self._send_json(404, {"ok": False, "error": "No waves captured yet."})
                        return
                    m_spec = str(body.get("model") or "").strip() or None
                    res = outer.engine.probe_wave_l4(wid, model_spec=m_spec)
                    self._send_json(200 if res.get("ok") else 503, res)
                    return

                if path == "/activate_ui":
                    tab_name = str(body.get("tab") or "").strip().lower()
                    if outer.on_activate_tracking is not None:
                        try:
                            outer.on_activate_tracking(tab_name)
                        except TypeError:
                            try:
                                outer.on_activate_tracking()
                            except Exception:
                                pass
                        except Exception:
                            pass
                    self._send_json(200, {"ok": True, "activated": "tracking", "tab": tab_name or "default"})
                    return

                if path == "/wikirace":
                    start_t = str(body.get("start") or "Bell P-59 Airacomet").strip()
                    target_t = str(body.get("target") or "Commodore 64").strip()
                    max_h = max(1, min(10, int(body.get("max_hops") or 6)))
                    use_llm = bool(body.get("use_live_llm", False))
                    mirror_b = bool(body.get("mirror_browser", False)) and outer.on_open_browser_url is not None
                    rep = outer.engine.run_wikirace(
                        start_t,
                        target_t,
                        max_hops=max_h,
                        use_live_llm=use_llm,
                        mirror_browser_fn=outer.on_open_browser_url if mirror_b else None,
                    )
                    self._send_json(200, {"ok": True, "report": rep})
                    return

                if path == "/anomalies/evolve":
                    m_spec = str(body.get("model") or "").strip() or None
                    use_llm = bool(body.get("use_live_llm", True))
                    apply_upd = bool(body.get("apply", True))
                    sh_mode = body.get("shadow_mode")
                    res = outer.engine.evolve_anomaly_policy(
                        model_spec=m_spec,
                        use_live_llm=use_llm,
                        apply_update=apply_upd,
                        shadow_mode=bool(sh_mode) if sh_mode is not None else None,
                    )
                    self._send_json(200, res)
                    return

                if path == "/anomalies/shadow":
                    on = bool(body.get("shadow_mode", False))
                    val = outer.engine.set_anomaly_shadow_mode(on)
                    self._send_json(200, {"ok": True, "shadow_mode": val, "active_policy": outer.engine.anomaly_policy.current()})
                    return

                if path == "/anomalies/promote_shadow":
                    idx = int(body.get("index") if body.get("index") is not None else -1)
                    res = outer.engine.promote_anomaly_shadow(index=idx)
                    self._send_json(200 if res.get("ok") else 409, res)
                    return

                if path == "/anomalies/rollback":
                    steps = max(1, int(body.get("steps") or 1))
                    res = outer.engine.rollback_anomaly_policy(steps=steps)
                    self._send_json(200 if res.get("ok") else 409, res)
                    return

                if path == "/anomalies/policy":
                    entry = outer.engine.anomaly_policy.set_manual(
                        global_tau=body.get("global_tau"),
                        per_channel_tau=body.get("per_channel_tau"),
                        m_persist=body.get("M"),
                        r_consec=body.get("R"),
                        k_burst=body.get("K"),
                        intensity_min=body.get("intensity_min"),
                        reason=str(body.get("reason") or "rpc_manual_update"),
                    )
                    pol = outer.engine.anomaly_policy.current()
                    with outer.engine._lock:
                        outer.engine.tau = float(pol["global_tau"])
                    outer.engine._notify()
                    self._send_json(200, {"ok": True, "policy_entry": entry, "active_policy": pol})
                    return

                if path == "/rf_mode":
                    mode = str(body.get("mode") or "spectrum_waterfall").strip().lower()
                    if outer.on_set_rf_mode is not None:
                        try:
                            outer.on_set_rf_mode(mode)
                        except Exception:
                            pass
                    self._send_json(200, {"ok": True, "mode": mode})
                    return

                if path == "/projector/mode":
                    try:
                        mode_arg = body.get("mode", 3)
                        sync_op = bool(body.get("sync_opcode", True))
                        proj = outer.engine.set_projector_mode(mode_arg, sync_opcode=sync_op)
                        self._send_json(200, {"ok": True, "projector": proj})
                    except Exception as exc:
                        self._send_json(400, {"ok": False, "error": str(exc)})
                    return

                if path == "/projector/opcode":
                    try:
                        proj = outer.engine.set_projector_opcode(body.get("opcode", 6))
                        self._send_json(200, {"ok": True, "projector": proj})
                    except Exception as exc:
                        self._send_json(400, {"ok": False, "error": str(exc)})
                    return

                if path == "/projector/aperture":
                    try:
                        s_v = float(body.get("start", 0.0))
                        e_v = float(body.get("end", 1.0))
                        proj = outer.engine.set_projector_aperture(s_v, e_v)
                        self._send_json(200, {"ok": True, "projector": proj})
                    except Exception as exc:
                        self._send_json(400, {"ok": False, "error": str(exc)})
                    return

                if path == "/projector/hysteresis":
                    try:
                        proj = outer.engine.set_projector_hysteresis(
                            m1_eps=body.get("m1_eps"),
                            m2_outer=body.get("m2_outer"),
                        )
                        self._send_json(200, {"ok": True, "projector": proj})
                    except Exception as exc:
                        self._send_json(400, {"ok": False, "error": str(exc)})
                    return

                if path == "/projector/isa":
                    prog = body.get("program", body.get("ops", ""))
                    res = outer.engine.run_projector_isa(prog)
                    self._send_json(200 if res.get("ok") else 400, res)
                    return

                self._send_json(404, {"ok": False, "error": f"Unknown POST path {path}"})

        self._httpd = _ThreadedServer((self.host, self.port), Handler)
        self.port = int(self._httpd.server_address[1])
        self.base_url = f"http://{self.host}:{self.port}"
        self._thread = threading.Thread(target=self._httpd.serve_forever, name="gem-tracking-rpc", daemon=True)
        self._thread.start()
        if self.write_descriptor:
            self._write_live_descriptor()
        return self.base_url

    def _write_live_descriptor(self) -> None:
        p = default_live_tracking_path()
        try:
            p.parent.mkdir(parents=True, exist_ok=True)
            doc = {
                "contract": TRACKING_CONTRACT,
                "base_url": self.base_url,
                "pid": os.getpid(),
                "started_at": _now_utc(),
            }
            tmp = p.with_suffix(".tmp")
            tmp.write_text(json.dumps(doc, indent=2), encoding="utf-8")
            os.replace(tmp, p)
        except OSError:
            pass

    def stop(self) -> None:
        if self._httpd is not None:
            try:
                self._httpd.shutdown()
                self._httpd.server_close()
            except Exception:
                pass
            self._httpd = None


def discover_live_tracking_server() -> dict[str, Any] | None:
    """Return live TrackingControlServer metadata if a GEM Tracking RPC server is running."""
    p = default_live_tracking_path()
    if not p.is_file():
        return None
    try:
        doc = json.loads(p.read_text(encoding="utf-8"))
        pid = int(doc.get("pid") or 0)
        if pid > 0:
            os.kill(pid, 0)
        base = validate_loopback_url(str(doc.get("base_url") or ""))
        return {"base_url": base, "pid": pid, "contract": doc.get("contract")}
    except Exception:
        return None


def post_to_live_tracking(path: str, payload: Mapping[str, Any], *, timeout_s: float = 1.5) -> dict[str, Any] | None:
    """Best-effort loopback push from GEM Browser ('The Antenna') into live GEM Tracking."""
    info = discover_live_tracking_server()
    if not info:
        return None
    tok = load_control_token()
    if not tok:
        return None
    url = info["base_url"].rstrip("/") + (path if path.startswith("/") else f"/{path}")
    data = json.dumps(payload, ensure_ascii=True).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=data,
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {tok}"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout_s) as resp:
            return json.loads(resp.read(2_000_000).decode("utf-8", errors="replace"))
    except Exception:
        return None


# ---------------------------------------------------------------------------
# 6. GTK3 Full-Panel GEM Tracking View (Burp-Style + Live Radio-Wave Scope)
# ---------------------------------------------------------------------------

TRACKING_CSS: str = """
.gem-trk-brand {
    font-size: 11px;
    font-weight: 800;
    letter-spacing: 1.2px;
    color: #EC4899;
}
.gem-trk-entry {
    min-height: 30px;
    border-radius: 6px;
    padding: 2px 10px;
}
.gem-trk-primary-btn {
    min-height: 30px;
    padding: 2px 14px;
    border-radius: 6px;
    font-weight: 700;
    border: 1px solid alpha(#EC4899, 0.72);
    color: #F9A8D4;
}
.gem-trk-primary-btn:hover {
    border-color: #EC4899;
}
.gem-trk-pill-btn {
    min-height: 28px;
    padding: 2px 10px;
    border-radius: 6px;
    font-weight: 600;
    border: 1px solid alpha(@theme_fg_color, 0.16);
}
.gem-trk-hold-on {
    border: 1px solid #F59E0B;
    color: #FBBF24;
    font-weight: 700;
}
.gem-trk-stat-key {
    font-size: 10px;
    opacity: 0.62;
    font-weight: 600;
}
.gem-trk-stat-val {
    font-size: 12px;
    font-weight: 700;
}
.gem-trk-sep {
    opacity: 0.22;
    padding: 0 3px;
}
.gem-trk-rf-mode {
    min-height: 22px;
    padding: 1px 10px;
    border-radius: 999px;
    font-size: 11px;
    font-weight: 600;
    border: 1px solid alpha(@theme_fg_color, 0.16);
}
.gem-trk-rf-mode:checked {
    border-color: #38BDF8;
    color: #7DD3FC;
}
.gem-trk-mono {
    font-family: monospace;
    font-size: 10pt;
}
.gem-trk-nb {
    border: none;
}
.gem-trk-nb > header {
    border-bottom: 1px solid alpha(@theme_fg_color, 0.12);
    padding: 2px 8px 0 8px;
}
.gem-trk-nb > header tab {
    padding: 5px 14px;
    font-weight: 600;
    font-size: 11.5px;
}
"""


def _render_radio_wave_oscilloscope(
    cr: Any,
    width: int,
    height: int,
    *,
    trajectory: Sequence[Mapping[str, Any]],
    subresources: Sequence[Mapping[str, Any]],
    held_count: int,
    hold_enabled: bool,
    tau: float,
) -> None:
    """Draw the live Radio-Wave Oscilloscope & A_tau(p) / Phi_4(p) strip using pure Cairo."""
    w = max(120, int(width))
    h = max(72, int(height))

    # Obsidian telemetry strip background
    cr.set_source_rgb(0.043, 0.047, 0.063)
    cr.rectangle(0, 0, w, h)
    cr.fill()

    # Subtle 4-band oscilloscope grid
    cr.set_source_rgba(0.95, 0.97, 1.0, 0.07)
    cr.set_line_width(1.0)
    for frac in (0.25, 0.50, 0.75):
        y = round(h * frac) + 0.5
        cr.move_to(0, y)
        cr.line_to(w, y)
        cr.stroke()
    for x in range(60, w, 60):
        cr.move_to(x + 0.5, 0)
        cr.line_to(x + 0.5, h)
        cr.stroke()

    # Legend header
    cr.select_font_face("monospace", 0, 1)
    cr.set_font_size(10.0)
    cr.set_source_rgba(0.38, 0.65, 0.98, 0.95)
    cr.move_to(10, 14)
    cr.show_text("TX/ANTENNA")
    cr.set_source_rgba(0.94, 0.96, 0.99, 0.90)
    cr.move_to(90, 14)
    cr.show_text("RX WIRE")
    cr.set_source_rgba(0.93, 0.29, 0.60, 0.96)
    cr.move_to(154, 14)
    cr.show_text(f"AI DIGEST / Phi_4 (tau={tau:.2f})")

    if held_count > 0:
        cr.set_source_rgba(0.96, 0.62, 0.04, 0.98)
        cr.move_to(w - 175, 14)
        cr.show_text(f"HELD AT GATE: {held_count} WAVE(S)")
    elif hold_enabled:
        cr.set_source_rgba(0.96, 0.62, 0.04, 0.85)
        cr.move_to(w - 165, 14)
        cr.show_text("INTERCEPT GATE: ARMED")
    else:
        cr.set_source_rgba(0.20, 0.83, 0.52, 0.85)
        cr.move_to(w - 140, 14)
        cr.show_text("STREAM: LIVE PASS")

    # Draw subresource RF pulses along the lower baseline (Blue TX / White RX / Red 3rd-party)
    base_y = h - 12.0
    sub_list = list(subresources)[-60:]
    if sub_list:
        step_x = max(4.0, (w - 20.0) / max(1, len(sub_list)))
        for idx, sr in enumerate(sub_list):
            px = 10.0 + idx * step_x
            b_sz = max(1, int(sr.get("raw_bytes") or 512))
            amp = min(22.0, 4.0 + math.log10(b_sz) * 3.5)
            if sr.get("third_party"):
                cr.set_source_rgba(0.96, 0.25, 0.37, 0.65)
            elif str(sr.get("direction") or "") == "TX":
                cr.set_source_rgba(0.23, 0.51, 0.96, 0.72)
            else:
                cr.set_source_rgba(0.94, 0.96, 0.99, 0.55)
            cr.set_line_width(2.0)
            cr.move_to(px, base_y)
            cr.line_to(px, base_y - amp)
            cr.stroke()

    # Draw digested wave signal & Phi_4(p) curve across the main scope
    pts = list(trajectory)[-28:]
    if not pts:
        cr.set_source_rgba(0.75, 0.82, 0.92, 0.48)
        cr.set_font_size(11.0)
        cr.move_to(12, h * 0.56)
        cr.show_text("Awaiting radio waves... enter a subject (e.g. P-59 Airacomet) or navigate GEM Browser.")
        return

    pad_l, pad_r = 16.0, 26.0
    top_y, bot_y = 32.0, h - 18.0
    span_y = max(20.0, bot_y - top_y)
    n = len(pts)
    dx = (w - pad_l - pad_r) / float(max(1, n - 1)) if n > 1 else 0.0

    # Wire-vs-Digested vertical bars per wave
    for i, pt in enumerate(pts):
        cx = pad_l + (i * dx if n > 1 else (w - pad_l - pad_r) * 0.5)
        raw_b = max(1, int(pt.get("raw_bytes") or 1))
        dig_b = max(0, int(pt.get("digested_bytes") or 0))
        raw_h = min(span_y * 0.85, 8.0 + math.log10(raw_b) * 8.5)
        dig_h = raw_h * min(1.0, dig_b / float(raw_b))

        # Raw wire envelope (crisp white ghost bar)
        cr.set_source_rgba(0.95, 0.97, 1.0, 0.20)
        cr.rectangle(cx - 5.0, bot_y - raw_h, 10.0, raw_h)
        cr.fill()

        # Digested AI signal core (Pink, or Red if DROPPED/CONTAIN)
        if pt.get("stage") == "DROPPED" or pt.get("gate") == "CONTAIN":
            cr.set_source_rgba(0.96, 0.25, 0.37, 0.85)
        else:
            cr.set_source_rgba(0.93, 0.29, 0.60, 0.85)
        cr.rectangle(cx - 3.0, bot_y - max(3.0, dig_h), 6.0, max(3.0, dig_h))
        cr.fill()

    # Smooth Phi_4(p) sharpness waveform line (Nuclide Pink)
    cr.set_source_rgba(0.96, 0.45, 0.71, 0.96)
    cr.set_line_width(2.0)
    for i, pt in enumerate(pts):
        cx = pad_l + (i * dx if n > 1 else (w - pad_l - pad_r) * 0.5)
        phi4 = max(0.0, min(1.0, float(pt.get("phi4") or 0.0)))
        cy = bot_y - phi4 * span_y
        if i == 0:
            cr.move_to(cx, cy)
        else:
            cr.line_to(cx, cy)
    cr.stroke()

    # Plot A_tau nodes right onto the Phi_4 line
    cr.set_font_size(9.5)
    for i, pt in enumerate(pts):
        cx = pad_l + (i * dx if n > 1 else (w - pad_l - pad_r) * 0.5)
        phi4 = max(0.0, min(1.0, float(pt.get("phi4") or 0.0)))
        cy = bot_y - phi4 * span_y
        a_val = int(pt.get("a_tau") or 0)
        if pt.get("gate") == "ANSWER":
            cr.set_source_rgb(0.13, 0.77, 0.37)
        elif pt.get("gate") in ("CONTAIN", "DROPPED"):
            cr.set_source_rgb(0.96, 0.25, 0.37)
        else:
            cr.set_source_rgb(0.23, 0.51, 0.96)
        cr.arc(cx, cy, 4.0, 0.0, 2.0 * math.pi)
        cr.fill()
        cr.set_source_rgba(0.96, 0.98, 1.0, 0.90)
        cr.move_to(min(w - 30.0, max(6.0, cx - 8.0)), max(24.0, cy - 8.0))
        cr.show_text(f"A={a_val}")


class GemTrackingView:
    """Full-panel Right-Pane GEM Tracking workbench wired to GEM Browser & $GEM_SESSION."""

    def __init__(
        self,
        *,
        session: CausticSession | None = None,
        on_open_browser: Callable[[str | None], None] | None = None,
        on_open_live: Callable[[], None] | None = None,
        on_activate_tracking: Callable[[], None] | None = None,
        on_status: Callable[[str], None] | None = None,
        start_rpc: bool = True,
    ) -> None:
        import gi

        gi.require_version("Gtk", "3.0")
        from gi.repository import Gdk, GLib, Gtk, Pango

        self._Gtk = Gtk
        self._GLib = GLib
        self._Pango = Pango
        self._on_open_browser = on_open_browser
        self._on_open_live = on_open_live
        self._on_activate_tracking = on_activate_tracking
        self._on_status = on_status

        self.engine = GemTrackingEngine(session=session, tau=DEFAULT_TRACKING_TAU)
        self.engine.set_on_update(lambda: GLib.idle_add(self.refresh))
        self.compass_engine = CompassVectorNavEngine(session=session, tau=DEFAULT_TRACKING_TAU)

        self.rpc_server: TrackingControlServer | None = None
        if start_rpc:
            try:
                self.rpc_server = TrackingControlServer(
                    self.engine,
                    on_open_browser_url=lambda u: GLib.idle_add(self._open_in_antenna, u),
                    on_activate_tracking=(
                        (lambda tab="": GLib.idle_add(self._activate_tracking_ui, tab))
                        if on_activate_tracking is not None
                        else None
                    ),
                    on_set_rf_mode=lambda m: GLib.idle_add(self._set_rf_mode_from_rpc, m),
                )
                self.rpc_server.start()
            except Exception:
                self.rpc_server = None

        self._selected_wave_id: str | None = None
        self._active_held_id: str | None = None
        self._tracking_busy: bool = False
        self._rf_view_mode: str = "spectrum_waterfall"
        self._rf_mode_buttons: dict[str, Any] = {}
        self._proj_mode_buttons: dict[int, Any] = {}
        self._syncing_projector_ui: bool = False
        self._anomalies_only: bool = False
        self._syncing_tau: bool = False

        # Apply sleek theme-neutral CSS once
        try:
            css_prov = Gtk.CssProvider()
            css_prov.load_from_data(TRACKING_CSS.encode("utf-8"))
            screen = Gdk.Screen.get_default()
            if screen is not None:
                Gtk.StyleContext.add_provider_for_screen(screen, css_prov, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        except Exception:
            pass

        def _style_tv(tv: Any) -> Any:
            tv.get_style_context().add_class("gem-trk-mono")
            tv.set_left_margin(10)
            tv.set_right_margin(10)
            tv.set_top_margin(8)
            tv.set_bottom_margin(8)
            return tv

        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self.widget = root

        # ---- 1. Sleek Single-Line Command Bar (Native margins -> crisp 10px alignment, zero edge artifacts) ----
        top_bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        top_bar.set_margin_start(10)
        top_bar.set_margin_end(10)
        top_bar.set_margin_top(8)
        top_bar.set_margin_bottom(6)

        brand_lbl = Gtk.Label(label="GEM PROJECTOR", xalign=0)
        brand_lbl.get_style_context().add_class("gem-trk-brand")

        self.subject_entry = Gtk.Entry()
        self.subject_entry.set_text("P-59 Airacomet")
        self.subject_entry.set_placeholder_text("Subject or URL (e.g. P-59 Airacomet, https://...)")
        self.subject_entry.set_width_chars(18)
        self.subject_entry.get_style_context().add_class("gem-trk-entry")
        self.subject_entry.connect("activate", lambda *_: self.start_tracking_current())

        self.btn_track = Gtk.Button(label="Track")
        self.btn_track.set_can_focus(False)
        self.btn_track.get_style_context().add_class("gem-trk-primary-btn")
        self.btn_track.connect("clicked", lambda *_: self.start_tracking_current())

        self.hold_toggle = Gtk.ToggleButton(label="Stop Waves")
        self.hold_toggle.set_can_focus(False)
        self.hold_toggle.get_style_context().add_class("gem-trk-pill-btn")
        self.hold_toggle.set_tooltip_text("Burp Intercept Gate: freeze incoming browser waves before AI digestion")
        self.hold_toggle.connect("toggled", self._on_hold_toggled)

        self.btn_antenna = Gtk.Button(label="Antenna")
        self.btn_antenna.set_can_focus(False)
        self.btn_antenna.get_style_context().add_class("gem-trk-pill-btn")
        self.btn_antenna.set_tooltip_text("Open or focus GEM Browser ('The Antenna')")
        self.btn_antenna.connect("clicked", lambda *_: self._open_in_antenna(None))

        # Secondary controls neatly tucked inside a clean Options popover (zero toolbar bloat!)
        self.options_btn = Gtk.MenuButton(label="Options")
        self.options_btn.set_can_focus(False)
        self.options_btn.get_style_context().add_class("gem-trk-pill-btn")
        opt_pop = Gtk.Popover()
        opt_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        opt_box.set_border_width(12)

        tau_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        tau_row.pack_start(Gtk.Label(label="Kloster Floor tau:", xalign=0), True, True, 0)
        self.tau_spin = Gtk.SpinButton.new_with_range(0.02, 0.85, 0.02)
        self.tau_spin.set_digits(2)
        self.tau_spin.set_value(DEFAULT_TRACKING_TAU)
        self.tau_spin.connect("value-changed", self._on_tau_spin_changed)
        tau_row.pack_end(self.tau_spin, False, False, 0)
        opt_box.pack_start(tau_row, False, False, 0)

        self.mirror_chk = Gtk.CheckButton(label="Mirror Primary URL in GEM Browser")
        self.mirror_chk.set_active(True)
        self.mirror_chk.set_can_focus(False)
        opt_box.pack_start(self.mirror_chk, False, False, 0)

        self.l4_chk = Gtk.CheckButton(label="Auto-Probe L4 Model Logprobs (Prior -> Post)")
        self.l4_chk.set_active(False)
        self.l4_chk.set_can_focus(False)
        self.l4_chk.connect("toggled", lambda cb: self.engine.set_l4_eval(enabled=cb.get_active()))
        opt_box.pack_start(self.l4_chk, False, False, 0)

        self.shadow_chk = Gtk.CheckButton(label="Policy Shadow Mode (Log Only, No Live Mutation)")
        self.shadow_chk.set_active(False)
        self.shadow_chk.set_can_focus(False)
        self.shadow_chk.connect("toggled", lambda cb: self.engine.set_anomaly_shadow_mode(cb.get_active()))
        opt_box.pack_start(self.shadow_chk, False, False, 0)

        opt_box.pack_start(Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL), False, False, 2)

        self.btn_probe_l4 = Gtk.Button(label="Probe L4 Logprob Shift Now")
        self.btn_probe_l4.set_can_focus(False)
        self.btn_probe_l4.get_style_context().add_class("gem-trk-pill-btn")
        self.btn_probe_l4.connect("clicked", lambda *_: (opt_pop.popdown(), self.probe_selected_l4()))
        opt_box.pack_start(self.btn_probe_l4, False, False, 0)

        self.btn_promote_shadow = Gtk.Button(label="Promote Latest Shadow Proposal")
        self.btn_promote_shadow.set_can_focus(False)
        self.btn_promote_shadow.get_style_context().add_class("gem-trk-pill-btn")
        self.btn_promote_shadow.connect("clicked", lambda *_: (opt_pop.popdown(), self.promote_shadow_policy_ui()))
        opt_box.pack_start(self.btn_promote_shadow, False, False, 0)

        self.btn_rollback_policy = Gtk.Button(label="Rollback Anomaly Policy")
        self.btn_rollback_policy.set_can_focus(False)
        self.btn_rollback_policy.get_style_context().add_class("gem-trk-pill-btn")
        self.btn_rollback_policy.connect("clicked", lambda *_: (opt_pop.popdown(), self.rollback_anomaly_policy_ui()))
        opt_box.pack_start(self.btn_rollback_policy, False, False, 0)

        self.btn_clear = Gtk.Button(label="Clear Captured Waves")
        self.btn_clear.set_can_focus(False)
        self.btn_clear.get_style_context().add_class("gem-trk-pill-btn")
        self.btn_clear.connect("clicked", lambda *_: (opt_pop.popdown(), self.engine.clear()))
        opt_box.pack_start(self.btn_clear, False, False, 0)

        rpc_note = Gtk.Label(
            label=f"Loopback RPC: {self.rpc_server.base_url if self.rpc_server else 'local'}",
            xalign=0,
        )
        rpc_note.get_style_context().add_class("gem-trk-stat-key")
        opt_box.pack_start(rpc_note, False, False, 2)
        opt_box.show_all()
        opt_pop.add(opt_box)
        self.options_btn.set_popover(opt_pop)

        top_bar.pack_start(brand_lbl, False, False, 0)
        top_bar.pack_start(self.subject_entry, True, True, 0)
        top_bar.pack_start(self.btn_track, False, False, 0)
        top_bar.pack_start(self.hold_toggle, False, False, 0)
        top_bar.pack_start(self.btn_antenna, False, False, 0)
        top_bar.pack_start(self.options_btn, False, False, 0)
        root.pack_start(top_bar, False, False, 0)

        # ---- 2. Ultra-Clean Inline Telemetry Ribbon (Replaces 7 chunky KPI boxes!) ----
        root.pack_start(Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL), False, False, 0)
        ribbon = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        ribbon.set_margin_start(10)
        ribbon.set_margin_end(10)
        ribbon.set_margin_top(5)
        ribbon.set_margin_bottom(5)
        self._kpi_labels: dict[str, Any] = {}
        stat_specs = (
            ("a_tau", "A_tau"),
            ("phi4", "Phi_4"),
            ("delta_a", "dA"),
            ("compression", "Cut"),
            ("xray", "X-Ray"),
            ("waves", "RF"),
            ("taint", "Taint"),
        )
        for s_idx, (key, lbl_txt) in enumerate(stat_specs):
            if s_idx > 0:
                sep = Gtk.Label(label="|")
                sep.get_style_context().add_class("gem-trk-sep")
                ribbon.pack_start(sep, False, False, 0)
            k_lbl = Gtk.Label(label=lbl_txt, xalign=0)
            k_lbl.get_style_context().add_class("gem-trk-stat-key")
            v_lbl = Gtk.Label(label="-", xalign=0)
            v_lbl.get_style_context().add_class("gem-trk-stat-val")
            ribbon.pack_start(k_lbl, False, False, 0)
            ribbon.pack_start(v_lbl, False, False, 0)
            self._kpi_labels[key] = v_lbl

        self.gate_pill = Gtk.Label(label="STANDBY", xalign=0.5)
        self.gate_pill.set_valign(Gtk.Align.CENTER)
        self.gate_pill.get_style_context().add_class("ubuntu-role-pill")
        self.gate_pill.get_style_context().add_class("burp-verdict-info")
        ribbon.pack_end(self.gate_pill, False, False, 0)
        root.pack_start(ribbon, False, False, 0)

        # ---- 3. Authentic SDR RF Graphing Bar + Dual-Pane Spectrum / Waterfall Canvas ----
        root.pack_start(Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL), False, False, 0)
        rf_bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        rf_bar.set_margin_start(10)
        rf_bar.set_margin_end(10)
        rf_bar.set_margin_top(5)
        rf_bar.set_margin_bottom(5)
        rf_group: Any = None
        for mode_id, mode_lbl in (
            ("spectrum_waterfall", "Spectrum + Waterfall"),
            ("iq_carrier", "Signal vs. Time"),
            ("matrix_heatmap", "2D Matrix a(t,c)"),
            ("polar_df", "Radiation"),
        ):
            rb = Gtk.RadioButton.new_with_label_from_widget(rf_group, mode_lbl)
            rb.set_mode(False)
            rb.set_can_focus(False)
            rb.get_style_context().add_class("gem-trk-rf-mode")
            if rf_group is None:
                rf_group = rb
                rb.set_active(True)
            rb.connect("toggled", self._on_rf_mode_toggled, mode_id)
            self._rf_mode_buttons[mode_id] = rb
            rf_bar.pack_start(rb, False, False, 0)

        self.btn_project_3s = Gtk.Button(label="Project 3-Stream")
        self.btn_project_3s.set_can_focus(False)
        self.btn_project_3s.get_style_context().add_class("gem-trk-rf-mode")
        self.btn_project_3s.set_tooltip_text("Run live Stream 1 (AI Projection) vs Stream 2 (Wire) -> Stream 3 Emergent X-Ray")
        self.btn_project_3s.connect("clicked", lambda *_: self.project_selected_three_stream())
        rf_bar.pack_end(self.btn_project_3s, False, False, 0)

        self.btn_evolve_policy = Gtk.Button(label="Evolve Policy")
        self.btn_evolve_policy.set_can_focus(False)
        self.btn_evolve_policy.get_style_context().add_class("gem-trk-rf-mode")
        self.btn_evolve_policy.set_tooltip_text("Run Anomaly Field Analyst LLM over a(t,c) to refine tau_c, M/R, and K with Halbwachs clamping & rollback")
        self.btn_evolve_policy.connect("clicked", lambda *_: self.evolve_anomaly_policy_ui())
        rf_bar.pack_end(self.btn_evolve_policy, False, False, 0)
        root.pack_start(rf_bar, False, False, 0)

        self.scope_canvas = Gtk.DrawingArea()
        self.scope_canvas.set_size_request(-1, 212)
        self.scope_canvas.get_style_context().add_class("gem-trk-rf-frame")
        self.scope_canvas.connect("draw", self._on_draw_scope)
        root.pack_start(self.scope_canvas, False, False, 0)

        # ---- 4. Burp-Style Hold / Intercept Drawer (auto-reveals ONLY when Armed or Held!) ----
        self.hold_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        self.hold_box.get_style_context().add_class("burp-plain-card-blue")
        self.hold_box.set_no_show_all(True)
        self.hold_box.set_visible(False)

        h_top = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self.hold_lbl = Gtk.Label(label="Intercept Queue: 0 waves paused", xalign=0)
        self.hold_lbl.get_style_context().add_class("burp-plain-headline")
        self.hold_taint_lbl = Gtk.Label(label="CLEAN", xalign=0.5)
        self.hold_taint_lbl.get_style_context().add_class("burp-verdict-pill")

        self.btn_step = Gtk.Button(label="Step -> Digest")
        self.btn_step.set_can_focus(False)
        self.btn_step.get_style_context().add_class("burp-mini-btn")
        self.btn_step.connect("clicked", self._on_step_held)

        self.btn_drop = Gtk.Button(label="Drop Wave")
        self.btn_drop.set_can_focus(False)
        self.btn_drop.get_style_context().add_class("burp-mini-btn")
        self.btn_drop.connect("clicked", self._on_drop_held)

        self.btn_rel_all = Gtk.Button(label="Release All")
        self.btn_rel_all.set_can_focus(False)
        self.btn_rel_all.get_style_context().add_class("burp-mini-btn")
        self.btn_rel_all.connect("clicked", lambda *_: self.engine.intercept_queue.release_all())

        h_top.pack_start(self.hold_lbl, True, True, 0)
        h_top.pack_start(self.hold_taint_lbl, False, False, 0)
        h_top.pack_end(self.btn_rel_all, False, False, 0)
        h_top.pack_end(self.btn_drop, False, False, 0)
        h_top.pack_end(self.btn_step, False, False, 0)
        self.hold_box.pack_start(h_top, False, False, 0)

        self.hold_editor = _style_tv(Gtk.TextView(editable=True, wrap_mode=Gtk.WrapMode.WORD_CHAR))
        h_sc = Gtk.ScrolledWindow()
        h_sc.set_min_content_height(84)
        h_sc.set_max_content_height(130)
        h_sc.add(self.hold_editor)
        self.hold_box.pack_start(h_sc, True, True, 0)
        root.pack_start(self.hold_box, False, False, 0)

        # ---- 5. Clean 4-Tab Workspace (Zero Tab Overflow, Spacious Layout) ----
        insp_nb = Gtk.Notebook()
        self.insp_nb = insp_nb
        insp_nb.set_tab_pos(Gtk.PositionType.TOP)
        insp_nb.get_style_context().add_class("gem-trk-nb")
        root.pack_start(insp_nb, True, True, 0)

        # Tab 0: GEM Projector (Fig 3.2 + Fig 5.3, 4 Compositing Modes, 16-Op Bit-Planes, M1/M2, Disjoint DOM, 3-Stream X-Ray)
        xray_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)

        proj_bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        proj_bar.set_margin_start(10)
        proj_bar.set_margin_end(10)
        proj_bar.set_margin_top(5)
        proj_bar.set_margin_bottom(4)

        pm_grp: Any = None
        for m_id, m_lbl in (
            (1, "1:Replace"),
            (2, "2:Trans"),
            (3, "3:XOR Diff"),
            (4, "4:Inv Mask"),
        ):
            rb = Gtk.RadioButton.new_with_label_from_widget(pm_grp, m_lbl)
            rb.set_mode(False)
            rb.set_can_focus(False)
            rb.get_style_context().add_class("gem-trk-rf-mode")
            if pm_grp is None:
                pm_grp = rb
            if m_id == 3:
                rb.set_active(True)
            rb.connect("toggled", self._on_projector_mode_toggled, m_id)
            self._proj_mode_buttons[m_id] = rb
            proj_bar.pack_start(rb, False, False, 0)

        op_lbl = Gtk.Label(label="Op(0-15):")
        op_lbl.get_style_context().add_class("gem-trk-stat-key")
        self.proj_opcode_spin = Gtk.SpinButton.new_with_range(0, 15, 1)
        self.proj_opcode_spin.set_digits(0)
        self.proj_opcode_spin.set_value(6)
        self.proj_opcode_spin.set_width_chars(2)
        self.proj_opcode_spin.set_tooltip_text("16-Op Bit-Plane Boolean Logic (1=Core, 2=Blind-Spot, 4=Hallucination, 6=XOR, 7=OR, 11=Sound, 13=Cov)")
        self.proj_opcode_spin.connect("value-changed", self._on_projector_opcode_changed)
        proj_bar.pack_start(op_lbl, False, False, 4)
        proj_bar.pack_start(self.proj_opcode_spin, False, False, 0)

        ap_lbl = Gtk.Label(label="Aperture:")
        ap_lbl.get_style_context().add_class("gem-trk-stat-key")
        self.ap_start_spin = Gtk.SpinButton.new_with_range(0.0, 0.90, 0.05)
        self.ap_start_spin.set_digits(2)
        self.ap_start_spin.set_value(0.0)
        self.ap_start_spin.set_width_chars(4)
        self.ap_start_spin.connect("value-changed", self._on_projector_aperture_changed)

        self.ap_end_spin = Gtk.SpinButton.new_with_range(0.10, 1.0, 0.05)
        self.ap_end_spin.set_digits(2)
        self.ap_end_spin.set_value(1.0)
        self.ap_end_spin.set_width_chars(4)
        self.ap_end_spin.connect("value-changed", self._on_projector_aperture_changed)

        proj_bar.pack_end(self.ap_end_spin, False, False, 0)
        proj_bar.pack_end(self.ap_start_spin, False, False, 0)
        proj_bar.pack_end(ap_lbl, False, False, 2)
        xray_box.pack_start(proj_bar, False, False, 0)

        self.projector_canvas = Gtk.DrawingArea()
        self.projector_canvas.set_size_request(-1, 184)
        self.projector_canvas.connect("draw", self._on_draw_projector)
        xray_box.pack_start(self.projector_canvas, False, False, 0)

        self.xray_canvas = Gtk.DrawingArea()
        self.xray_canvas.set_size_request(-1, 96)
        self.xray_canvas.connect("draw", self._on_draw_xray)
        xray_box.pack_start(self.xray_canvas, False, False, 0)
        self.xray_tv = _style_tv(Gtk.TextView(editable=False, wrap_mode=Gtk.WrapMode.WORD_CHAR))
        xray_sc = Gtk.ScrolledWindow()
        xray_sc.add(self.xray_tv)
        xray_box.pack_start(xray_sc, True, True, 0)
        insp_nb.append_page(xray_box, Gtk.Label(label="GEM Projector"))

        # Tab 1: Waves Ledger + 5-Layer Telemetry Stack (Clean Master-Detail Split)
        self.vpaned = Gtk.Paned(orientation=Gtk.Orientation.VERTICAL, wide_handle=True)
        self.wave_store = Gtk.ListStore(str, str, str, str, str, str, str, str, str, str, str)
        self.wave_tree = Gtk.TreeView(model=self.wave_store)
        self.wave_tree.get_style_context().add_class("baobab-tree")
        self.wave_tree.set_headers_visible(True)
        for idx, (col_t, min_w, expand) in enumerate(
            (
                ("Wave", 84, False),
                ("Time", 72, False),
                ("Stage", 74, False),
                ("HTTP", 46, False),
                ("Antenna Source / URL", 180, True),
                ("Raw -> AI", 122, False),
                ("A_tau", 44, False),
                ("Phi_4", 54, False),
                ("dA", 36, False),
                ("Gate", 98, False),
                ("SHA-384", 84, False),
            )
        ):
            ren = Gtk.CellRendererText()
            ren.set_property("ellipsize", Pango.EllipsizeMode.END)
            col = Gtk.TreeViewColumn(col_t, ren, text=idx)
            col.set_resizable(True)
            col.set_min_width(min_w)
            col.set_expand(expand)
            self.wave_tree.append_column(col)
        self.wave_tree.get_selection().connect("changed", self._on_wave_selected)
        w_sc = Gtk.ScrolledWindow()
        w_sc.set_min_content_height(130)
        w_sc.add(self.wave_tree)
        self.vpaned.pack1(w_sc, True, True)

        layers_stack_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        l_subbar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        l_subbar.set_margin_start(10)
        l_subbar.set_margin_end(10)
        l_subbar.set_margin_top(5)
        l_subbar.set_margin_bottom(5)
        self._layers_stack = Gtk.Stack()
        self.layers_tv = _style_tv(Gtk.TextView(editable=False, wrap_mode=Gtk.WrapMode.WORD_CHAR))
        l_sc = Gtk.ScrolledWindow()
        l_sc.add(self.layers_tv)
        self._layers_stack.add_named(l_sc, "layers")
        self.meta_tv = _style_tv(Gtk.TextView(editable=False, wrap_mode=Gtk.WrapMode.WORD_CHAR))
        m_sc = Gtk.ScrolledWindow()
        m_sc.add(self.meta_tv)
        self._layers_stack.add_named(m_sc, "meta")
        self.policy_tv = _style_tv(Gtk.TextView(editable=False, wrap_mode=Gtk.WrapMode.WORD_CHAR))
        p_sc = Gtk.ScrolledWindow()
        p_sc.add(self.policy_tv)
        self._layers_stack.add_named(p_sc, "policy")
        lg_grp: Any = None
        for sid, slbl in (
            ("layers", "5-Layer Stack (L1->L5)"),
            ("meta", "Metacognition Simplex"),
            ("policy", "2D Matrix & Policy"),
        ):
            rb = Gtk.RadioButton.new_with_label_from_widget(lg_grp, slbl)
            rb.set_mode(False)
            rb.set_can_focus(False)
            rb.get_style_context().add_class("gem-trk-rf-mode")
            if lg_grp is None:
                lg_grp = rb
                rb.set_active(True)
            rb.connect("toggled", lambda b, name=sid: self._layers_stack.set_visible_child_name(name) if b.get_active() else None)
            l_subbar.pack_start(rb, False, False, 0)
        self.anom_only_btn = Gtk.ToggleButton(label="Anomalies Only")
        self.anom_only_btn.set_can_focus(False)
        self.anom_only_btn.get_style_context().add_class("gem-trk-rf-mode")
        self.anom_only_btn.set_tooltip_text("Filter wave table to flagged anomalies (Threshold, Rate-of-Change, Z-Score, or Hallucination) while archiving all waves")
        self.anom_only_btn.connect("toggled", self._on_anomalies_only_toggled)
        l_subbar.pack_end(self.anom_only_btn, False, False, 0)
        layers_stack_box.pack_start(l_subbar, False, False, 0)
        layers_stack_box.pack_start(self._layers_stack, True, True, 0)
        self.vpaned.pack2(layers_stack_box, True, True)
        self.vpaned.set_position(170)
        insp_nb.append_page(self.vpaned, Gtk.Label(label="Waves & 5-Layer"))

        # Tab 2: Wire Diff, Headers & SHA-384 Record (Clean 3-Mode Sub-Switcher)
        wire_wrap = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        w_subbar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        w_subbar.set_margin_start(10)
        w_subbar.set_margin_end(10)
        w_subbar.set_margin_top(5)
        w_subbar.set_margin_bottom(5)
        self._wire_stack = Gtk.Stack()

        diff_paned = Gtk.Paned(orientation=Gtk.Orientation.HORIZONTAL, wide_handle=True)
        raw_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        rl = Gtk.Label(label="RAW WIRE HIT BROWSER", xalign=0)
        rl.set_margin_start(8)
        rl.set_margin_top(4)
        rl.get_style_context().add_class("gem-trk-stat-key")
        raw_box.pack_start(rl, False, False, 0)
        self.raw_tv = _style_tv(Gtk.TextView(editable=False, wrap_mode=Gtk.WrapMode.WORD_CHAR))
        raw_sc = Gtk.ScrolledWindow()
        raw_sc.add(self.raw_tv)
        raw_box.pack_start(raw_sc, True, True, 0)

        dig_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        dl = Gtk.Label(label="CLEAN SIGNAL RETURNED TO AI", xalign=0)
        dl.set_margin_start(8)
        dl.set_margin_top(4)
        dl.get_style_context().add_class("gem-trk-stat-key")
        dig_box.pack_start(dl, False, False, 0)
        self.dig_tv = _style_tv(Gtk.TextView(editable=False, wrap_mode=Gtk.WrapMode.WORD_CHAR))
        dig_sc = Gtk.ScrolledWindow()
        dig_sc.add(self.dig_tv)
        dig_box.pack_start(dig_sc, True, True, 0)

        diff_paned.pack1(raw_box, True, True)
        diff_paned.pack2(dig_box, True, True)
        diff_paned.set_position(380)
        self._wire_stack.add_named(diff_paned, "diff")

        self.wire_tv = _style_tv(Gtk.TextView(editable=False, wrap_mode=Gtk.WrapMode.WORD_CHAR))
        wire_sc = Gtk.ScrolledWindow()
        wire_sc.add(self.wire_tv)
        self._wire_stack.add_named(wire_sc, "headers")

        self.json_tv = _style_tv(Gtk.TextView(editable=False, wrap_mode=Gtk.WrapMode.WORD_CHAR))
        json_sc = Gtk.ScrolledWindow()
        json_sc.add(self.json_tv)
        self._wire_stack.add_named(json_sc, "json")

        wg_grp: Any = None
        for sid, slbl in (("diff", "AI Digestion Diff"), ("headers", "Headers & Sub-RF"), ("json", "SHA-384 Record")):
            rb = Gtk.RadioButton.new_with_label_from_widget(wg_grp, slbl)
            rb.set_mode(False)
            rb.set_can_focus(False)
            rb.get_style_context().add_class("gem-trk-rf-mode")
            if wg_grp is None:
                wg_grp = rb
                rb.set_active(True)
            rb.connect("toggled", lambda b, name=sid: self._wire_stack.set_visible_child_name(name) if b.get_active() else None)
            w_subbar.pack_start(rb, False, False, 0)
        wire_wrap.pack_start(w_subbar, False, False, 0)
        wire_wrap.pack_start(self._wire_stack, True, True, 0)
        insp_nb.append_page(wire_wrap, Gtk.Label(label="Wire Diff & SHA-384"))

        # Tab 3: Navigation & WikiRace Lab (Clean Toggle: WikiRace 3-Solver | Compass DF Rose)
        nav_wrap = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        nav_subbar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        nav_subbar.set_margin_start(10)
        nav_subbar.set_margin_end(10)
        nav_subbar.set_margin_top(5)
        nav_subbar.set_margin_bottom(5)
        self._nav_stack = Gtk.Stack()

        # Sub-page A: WikiRace Lab
        wr_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        wr_bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        wr_bar.set_border_width(6)
        self.wr_start_entry = Gtk.Entry()
        self.wr_start_entry.set_text("Bell P-59 Airacomet")
        self.wr_start_entry.set_placeholder_text("Start Wikipedia article")
        self.wr_target_entry = Gtk.Entry()
        self.wr_target_entry.set_text("Commodore 64")
        self.wr_target_entry.set_placeholder_text("Target Wikipedia article")
        self.wr_llm_chk = Gtk.CheckButton(label="Live LLM")
        self.wr_llm_chk.set_active(False)
        self.wr_llm_chk.set_can_focus(False)
        self.btn_wr_run = Gtk.Button(label="Race 3 Solvers")
        self.btn_wr_run.set_can_focus(False)
        self.btn_wr_run.get_style_context().add_class("gem-trk-primary-btn")
        self.btn_wr_run.connect("clicked", lambda *_: self._run_wikirace_ui())

        wr_bar.pack_start(Gtk.Label(label="From:"), False, False, 0)
        wr_bar.pack_start(self.wr_start_entry, True, True, 0)
        wr_bar.pack_start(Gtk.Label(label="To:"), False, False, 0)
        wr_bar.pack_start(self.wr_target_entry, True, True, 0)
        wr_bar.pack_start(self.wr_llm_chk, False, False, 0)
        wr_bar.pack_start(self.btn_wr_run, False, False, 0)
        wr_box.pack_start(wr_bar, False, False, 0)

        self.wikirace_canvas = Gtk.DrawingArea()
        self.wikirace_canvas.set_size_request(-1, 176)
        self.wikirace_canvas.connect("draw", self._on_draw_wikirace)
        wr_box.pack_start(self.wikirace_canvas, False, False, 0)

        self.wikirace_log_tv = _style_tv(Gtk.TextView(editable=False, wrap_mode=Gtk.WrapMode.WORD_CHAR))
        wr_sc = Gtk.ScrolledWindow()
        wr_sc.add(self.wikirace_log_tv)
        wr_box.pack_start(wr_sc, True, True, 0)
        self._nav_stack.add_named(wr_box, "wikirace")

        # Sub-page B: Aerial Compass-Vector DF Pointer
        comp_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        comp_bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        comp_bar.set_border_width(6)
        self.comp_mode_combo = Gtk.ComboBoxText()
        for cm_id, cm_lbl in (
            ("ring_laser_gyro", "Ring Laser Gyro (RLG)"),
            ("mechanical_gyro", "Spinning Mechanical Gyro"),
            ("live_llm_pointer", "Live LLM Pointer (Logprobs)"),
        ):
            self.comp_mode_combo.append(cm_id, cm_lbl)
        self.comp_mode_combo.set_active(0)

        self.comp_deg_spin = Gtk.SpinButton.new_with_range(0.0, 359.0, 15.0)
        self.comp_deg_spin.set_value(45.0)
        self.comp_m_spin = Gtk.SpinButton.new_with_range(10.0, 500.0, 10.0)
        self.comp_m_spin.set_value(120.0)

        btn_comp_step = Gtk.Button(label="Step Vector")
        btn_comp_step.set_can_focus(False)
        btn_comp_step.get_style_context().add_class("gem-trk-pill-btn")
        btn_comp_step.connect("clicked", lambda *_: self._run_compass_leg())

        btn_comp_box = Gtk.Button(label="Fly 4-Leg Box")
        btn_comp_box.set_can_focus(False)
        btn_comp_box.get_style_context().add_class("gem-trk-primary-btn")
        btn_comp_box.connect("clicked", lambda *_: self._run_compass_pattern())

        btn_comp_rst = Gtk.Button(label="Reset")
        btn_comp_rst.set_can_focus(False)
        btn_comp_rst.get_style_context().add_class("gem-trk-pill-btn")
        btn_comp_rst.connect("clicked", lambda *_: (self.compass_engine.reset(), self._refresh_compass_ui()))

        comp_bar.pack_start(self.comp_mode_combo, False, False, 0)
        comp_bar.pack_start(Gtk.Label(label="deg:"), False, False, 0)
        comp_bar.pack_start(self.comp_deg_spin, False, False, 0)
        comp_bar.pack_start(Gtk.Label(label="m:"), False, False, 0)
        comp_bar.pack_start(self.comp_m_spin, False, False, 0)
        comp_bar.pack_start(btn_comp_step, False, False, 0)
        comp_bar.pack_start(btn_comp_box, False, False, 0)
        comp_bar.pack_end(btn_comp_rst, False, False, 0)
        comp_box.pack_start(comp_bar, False, False, 0)

        comp_split = Gtk.Paned(orientation=Gtk.Orientation.HORIZONTAL, wide_handle=True)
        self.compass_canvas = Gtk.DrawingArea()
        self.compass_canvas.set_size_request(260, 180)
        self.compass_canvas.connect("draw", self._on_draw_compass)
        self.compass_log_tv = _style_tv(Gtk.TextView(editable=False, wrap_mode=Gtk.WrapMode.WORD_CHAR))
        c_log_sc = Gtk.ScrolledWindow()
        c_log_sc.add(self.compass_log_tv)
        comp_split.pack1(self.compass_canvas, True, True)
        comp_split.pack2(c_log_sc, True, True)
        comp_split.set_position(300)
        comp_box.pack_start(comp_split, True, True, 0)
        self._nav_stack.add_named(comp_box, "compass")

        ng_grp: Any = None
        for sid, slbl in (("wikirace", "WikiRace 3-Solver Lab"), ("compass", "Compass DF Pointer (deg/m)")):
            rb = Gtk.RadioButton.new_with_label_from_widget(ng_grp, slbl)
            rb.set_mode(False)
            rb.set_can_focus(False)
            rb.get_style_context().add_class("gem-trk-rf-mode")
            if ng_grp is None:
                ng_grp = rb
                rb.set_active(True)
            rb.connect("toggled", lambda b, name=sid: self._nav_stack.set_visible_child_name(name) if b.get_active() else None)
            nav_subbar.pack_start(rb, False, False, 0)
        nav_wrap.pack_start(nav_subbar, False, False, 0)
        nav_wrap.pack_start(self._nav_stack, True, True, 0)
        insp_nb.append_page(nav_wrap, Gtk.Label(label="Nav & WikiRace"))

        # Register AT-SPI names for AI discoverability
        for widget, name, desc in (
            (self.subject_entry, "gem-tracking:subject", "Subject or URL to track across Browser Antenna and AI Digestion"),
            (self.hold_toggle, "gem-tracking:hold-toggle", "Stop incoming browser waves at Burp intercept gate"),
            (self.btn_track, "gem-tracking:track-btn", "Start real-time wave tracking for the entered subject"),
            (self.btn_project_3s, "gem-tracking:project-3stream", "Run live 3-Stream AI Projection vs Browser Wire Emergent X-Ray"),
            (self.btn_antenna, "gem-tracking:open-antenna", "Open or focus GEM Browser Antenna"),
            (self.btn_step, "gem-tracking:step-wave", "Release frozen wave into AI digestion"),
            (self.btn_drop, "gem-tracking:drop-wave", "Drop frozen wave before AI digestion"),
        ):
            try:
                atk = widget.get_accessible()
                if atk is not None:
                    atk.set_name(name)
                    atk.set_description(desc)
            except Exception:
                pass

        self.refresh()

    def _on_rf_mode_toggled(self, btn: Any, mode_id: str) -> None:
        if btn.get_active():
            self._rf_view_mode = mode_id
            self.scope_canvas.queue_draw()

    def _on_anomalies_only_toggled(self, btn: Any) -> None:
        self._anomalies_only = bool(btn.get_active())
        self.refresh()

    def _open_in_antenna(self, url: str | None) -> bool:
        if self._on_open_browser is not None:
            try:
                self._on_open_browser(url)
            except Exception:
                pass
        return False

    def _activate_tracking_ui(self, tab_name: str = "") -> bool:
        if self._on_activate_tracking is not None:
            try:
                self._on_activate_tracking()
            except Exception:
                pass
        tab_map = {
            "xray": (0, None, None),
            "3stream": (0, None, None),
            "waves": (1, "_layers_stack", "layers"),
            "layers": (1, "_layers_stack", "layers"),
            "meta": (1, "_layers_stack", "meta"),
            "policy": (1, "_layers_stack", "policy"),
            "matrix": (1, "_layers_stack", "policy"),
            "diff": (2, "_wire_stack", "diff"),
            "wire": (2, "_wire_stack", "headers"),
            "json": (2, "_wire_stack", "json"),
            "wikirace": (3, "_nav_stack", "wikirace"),
            "compass": (3, "_nav_stack", "compass"),
        }
        if tab_name and hasattr(self, "insp_nb") and tab_name.lower() in tab_map:
            page_idx, stack_attr, child_name = tab_map[tab_name.lower()]
            try:
                self.insp_nb.set_current_page(page_idx)
                if stack_attr and child_name and hasattr(self, stack_attr):
                    getattr(self, stack_attr).set_visible_child_name(child_name)
            except Exception:
                pass
        return False

    def _on_hold_toggled(self, btn: Any) -> None:
        on = bool(btn.get_active())
        btn.set_label("Stop Waves: ON" if on else "Stop Waves")
        sc = btn.get_style_context()
        if on:
            sc.add_class("gem-trk-hold-on")
        else:
            sc.remove_class("gem-trk-hold-on")
        self.engine.intercept_queue.set_hold_enabled(on)
        if self._on_status:
            self._on_status("Tracking Intercept Gate ARMED: waves will freeze before AI digestion." if on else "Tracking Intercept Gate OFF: live streaming enabled.")
        self.refresh()

    def _on_step_held(self, *_args: Any) -> None:
        wid = self._active_held_id
        if not wid:
            return
        buf = self.hold_editor.get_buffer()
        edited = buf.get_text(buf.get_start_iter(), buf.get_end_iter(), True)
        self.engine.intercept_queue.step(wid, edited_body=edited)
        self.refresh()

    def _on_drop_held(self, *_args: Any) -> None:
        wid = self._active_held_id
        if not wid:
            return
        self.engine.intercept_queue.drop(wid)
        self.refresh()

    def start_tracking_current(self) -> None:
        subj = (self.subject_entry.get_text() or "").strip() or "P-59 Airacomet"
        if self._tracking_busy:
            return
        self._tracking_busy = True
        self.btn_track.set_sensitive(False)
        self.btn_track.set_label("Tracking...")
        mirror = bool(self.mirror_chk.get_active())

        def _worker() -> None:
            try:
                clean_s, targets = resolve_subject_targets(subj)
                if mirror and targets:
                    html_u = next((t["url"] for t in targets if t["kind"] == "html"), targets[0]["url"])
                    self._GLib.idle_add(self._open_in_antenna, html_u)
                self.engine.track_subject_live(clean_s)
            finally:
                def _done() -> bool:
                    self._tracking_busy = False
                    self.btn_track.set_sensitive(True)
                    self.btn_track.set_label("Track")
                    self.refresh()
                    return False

                self._GLib.idle_add(_done)

        threading.Thread(target=_worker, name="gem-tracking-fetch", daemon=True).start()

    def probe_selected_l4(self) -> None:
        with self.engine._lock:
            wid = self._selected_wave_id or (self.engine.waves[-1]["wave_id"] if self.engine.waves else None)
        if not wid:
            if self._on_status:
                self._on_status("No wave captured yet to run L4 Prior -> Posterior model logprob probe.")
            return
        self.btn_probe_l4.set_sensitive(False)
        self.btn_probe_l4.set_label("Probing L4...")

        def _worker() -> None:
            res = self.engine.probe_wave_l4(wid)
            def _done() -> bool:
                self.btn_probe_l4.set_sensitive(True)
                self.btn_probe_l4.set_label("Probe L4")
                if self._on_status:
                    if res.get("ok"):
                        self._on_status(
                            f"L4 Model Shift ({res.get('model')}): "
                            f"A_tau {res['prior']['a_tau']}->{res['posterior']['a_tau']} | "
                            f"Phi_4 {res['prior']['phi4']:.3f}->{res['posterior']['phi4']:.3f} | "
                            f"D_JS={res['d_js_bits']:.3f} bits"
                        )
                    else:
                        self._on_status(f"L4 probe note: {res.get('error', 'model unavailable')}")
                self.refresh()
                return False
            self._GLib.idle_add(_done)

        threading.Thread(target=_worker, name="gem-tracking-l4", daemon=True).start()

    def project_selected_three_stream(self) -> None:
        with self.engine._lock:
            wid = self._selected_wave_id or (self.engine.waves[-1]["wave_id"] if self.engine.waves else None)
        if not wid:
            if self._on_status:
                self._on_status("No wave captured yet to project across the 3-Stream X-Ray.")
            return
        self.btn_project_3s.set_sensitive(False)
        self.btn_project_3s.set_label("Projecting...")

        def _worker() -> None:
            res = self.engine.project_wave_three_stream(wave_id=wid, use_live_llm=True)

            def _done() -> bool:
                self.btn_project_3s.set_sensitive(True)
                self.btn_project_3s.set_label("Project 3-Stream")
                if self._on_status:
                    if res.get("ok"):
                        s3 = res["xray"]["stream3_emergent_xray"]
                        s1 = res["xray"]["stream1_projection"]
                        self._on_status(
                            f"3-Stream X-Ray ({s1.get('mode')}): Fidelity={s3['grounding_fidelity_pct']:.1f}% "
                            f"({s3['verified_count']}/{s3['total_atoms']} atoms, {s3['ungrounded_count']} ungrounded) | "
                            f"Coh={s3['coherence_score']:.3f} -> {s3['drift_status']}"
                        )
                    else:
                        self._on_status(f"3-Stream projection note: {res.get('error', 'unavailable')}")
                self.refresh()
                return False

            self._GLib.idle_add(_done)

        threading.Thread(target=_worker, name="gem-tracking-3stream", daemon=True).start()

    def _on_draw_projector(self, area: Any, cr: Any) -> bool:
        alloc = area.get_allocation()
        proj = self.engine.evaluate_projector_state(selected_wave_id=self._selected_wave_id)
        render_gem_projector_cairo(cr, alloc.width, alloc.height, projector=proj)
        return False

    def _on_projector_mode_toggled(self, btn: Any, mode_id: int) -> None:
        if self._syncing_projector_ui or not btn.get_active():
            return
        self.engine.set_projector_mode(mode_id, sync_opcode=True)

    def _on_projector_opcode_changed(self, sp: Any) -> None:
        if self._syncing_projector_ui:
            return
        self.engine.set_projector_opcode(int(sp.get_value()))

    def _on_projector_aperture_changed(self, *_args: Any) -> None:
        if self._syncing_projector_ui:
            return
        self.engine.set_projector_aperture(self.ap_start_spin.get_value(), self.ap_end_spin.get_value())

    def _on_draw_xray(self, area: Any, cr: Any) -> bool:
        alloc = area.get_allocation()
        with self.engine._lock:
            wave = next((w for w in self.engine.waves if w.get("wave_id") == self._selected_wave_id), None)
            if wave is None and self.engine.waves:
                wave = self.engine.waves[-1]
        xray = wave.get("three_stream_xray") if isinstance(wave, Mapping) else None
        render_three_stream_xray_cairo(cr, alloc.width, alloc.height, xray=xray)
        return False

    def _on_tau_spin_changed(self, sp: Any) -> None:
        if self._syncing_tau:
            return
        self.engine.set_tau(sp.get_value())

    def _set_rf_mode_from_rpc(self, mode: str) -> bool:
        if mode in self._rf_mode_buttons:
            try:
                self._rf_mode_buttons[mode].set_active(True)
            except Exception:
                pass
        self._rf_view_mode = mode
        self.scope_canvas.queue_draw()
        return False

    def evolve_anomaly_policy_ui(self) -> None:
        self.btn_evolve_policy.set_sensitive(False)
        self.btn_evolve_policy.set_label("Evolving...")

        def _worker() -> None:
            res = self.engine.evolve_anomaly_policy(use_live_llm=True, apply_update=True)

            def _done() -> bool:
                self.btn_evolve_policy.set_sensitive(True)
                self.btn_evolve_policy.set_label("Evolve Policy")
                pol = res.get("active_policy") or {}
                an = res.get("analysis") or {}
                tag = "SHADOW LOGGED" if res.get("shadow_logged") else f"v{pol.get('version')}"
                if self._on_status:
                    self._on_status(
                        f"Anomaly Policy {tag} ({an.get('mode')}): "
                        f"tau={float(pol.get('global_tau') or 0.12):.2f} M={pol.get('M')} R={pol.get('R')} K={pol.get('K')} | "
                        f"{str(an.get('summary') or '')[:110]}"
                    )
                self.refresh()
                return False

            self._GLib.idle_add(_done)

        threading.Thread(target=_worker, name="gem-tracking-policy-evolve", daemon=True).start()

    def promote_shadow_policy_ui(self) -> None:
        res = self.engine.promote_anomaly_shadow(index=-1)
        if self._on_status:
            if res.get("ok"):
                pol = res["active_policy"]
                self._on_status(
                    f"Promoted Shadow Proposal -> Live Policy v{pol.get('version')} (tau={float(pol.get('global_tau') or 0.12):.2f})"
                )
            else:
                self._on_status(str(res.get("error") or "No shadow proposals queued."))
        self.refresh()

    def rollback_anomaly_policy_ui(self) -> None:
        res = self.engine.rollback_anomaly_policy(steps=1)
        if self._on_status:
            if res.get("ok"):
                pol = res["active_policy"]
                self._on_status(f"Rolled back Anomaly Policy -> v{pol.get('version')} (tau={float(pol.get('global_tau') or 0.12):.2f})")
            else:
                self._on_status(str(res.get("error") or "Already at baseline policy."))
        self.refresh()

    def _on_draw_scope(self, area: Any, cr: Any) -> bool:
        alloc = area.get_allocation()
        snap = self.engine.snapshot_summary()
        with self.engine._lock:
            subs = list(self.engine.subresources)
        render_sdr_spectrum_waterfall_cairo(
            cr,
            alloc.width,
            alloc.height,
            trajectory=snap["trajectory"],
            subresources=subs,
            held_count=snap["held_count"],
            hold_enabled=snap["hold_waves"],
            tau=snap["tau"],
            view_mode=self._rf_view_mode,
            policy=snap.get("anomaly_policy"),
        )
        return False

    def _on_wave_selected(self, selection: Any) -> None:
        model, it = selection.get_selected()
        if it is None:
            return
        wid = str(model.get_value(it, 0) or "")
        self._selected_wave_id = wid
        self._render_selected_wave(wid)

    def _render_selected_wave(self, wave_id: str | None) -> None:
        with self.engine._lock:
            wave = next((w for w in self.engine.waves if w.get("wave_id") == wave_id), None)
            if wave is None and self.engine.waves:
                wave = self.engine.waves[-1]
            subs = list(self.engine.subresources)[-40:]

        if wave is None:
            self.xray_tv.get_buffer().set_text(
                "GEM PROJECTOR (FIG 3.2 + FIG 5.3 DUAL-HANDLE APERTURE & 3-STREAM X-RAY)\n"
                "  [H1 - White]  Physical Browser Wire (scrn_area) + Surgical Disjoint Clean DOM Spans\n"
                "  [Aperture]    Elastic work_area window [start..end] exposing 3 exact geometric regions\n"
                "  [H2 - Blue]   Logical AI Belief Buffer (draw_area) + MU_M1/MU_M2 Schmitt-Trigger Box\n"
                "  [4 Modes]     1:Replace | 2:Transparent | 3:XOR Diff | 4:Inverse Mask\n"
                "  [16-Op Logic] Core (H1&H2) | Blind-Spot (H1&~H2) | Hallucination (~H1&H2) | XOR (H1^H2)\n"
                "  [ISA Opcodes] v_opnvwk | vs_clip | vswr_mode | vro_cpyfm | evnt_multi | wind_update | wind_get | vq_extend\n\n"
                "Click 'Track' or 'Project 3-Stream' to project live."
            )
            if hasattr(self, "projector_canvas"):
                self.projector_canvas.queue_draw()
            self.xray_canvas.queue_draw()
            self.layers_tv.get_buffer().set_text(
                "5-LAYER BROWSER-TO-MODEL EVALUATION STACK (L1 -> L5)\n"
                "  [L1] Wire / Antenna RF               - HTTP status, headers, latency, 1P/3P subresources\n"
                "  [L2] DOM & Taint Membrane            - Visible vs hidden DOM, ZW chars, prompt-injection scan\n"
                "  [L3] Chunk & Token Digestion         - Raw HTML -> clean AI context, compression %, facts\n"
                "  [L4] Model Logprob Shift (Prior->Post)- Exact A_tau, Phi_4, Delta A_tau, & D_JS(prior || post)\n"
                "  [L5] Halbwachs Belief-Update Gate    - ANSWER | GATHER_MORE | ABSTAIN | CONTAIN + SHA-384\n\n"
                "Click 'Track Subject' (e.g. P-59 Airacomet) or navigate in GEM Browser ('Open Antenna')."
            )
            self.raw_tv.get_buffer().set_text("No wave captured yet. Click 'Track Subject' or navigate in GEM Browser.")
            self.dig_tv.get_buffer().set_text("")
            self.meta_tv.get_buffer().set_text("")
            self.wire_tv.get_buffer().set_text("")
            self.json_tv.get_buffer().set_text("")
            return

        layers = wave.get("five_layers") or build_five_layer_stack(wave)
        l_lines = [
            f"5-LAYER BROWSER-TO-MODEL TELEMETRY STACK  |  {wave.get('wave_id')}  |  {wave.get('subject')}",
            "=" * 78,
        ]
        for lyr in layers:
            l_lines.append(f"[{lyr['layer']}] ({lyr['status']:<4}) {lyr['name']}")
            l_lines.append(f"     {lyr['summary']}")
            l_lines.append("")
        l4 = wave.get("layer4_model_probe")
        if isinstance(l4, Mapping) and l4.get("ok"):
            pr = l4.get("prior") or {}
            po = l4.get("posterior") or {}
            l_lines.extend([
                "-" * 78,
                f"LIVE MODEL LOGPROB SHIFT DETAIL ({l4.get('model')} | mode={l4.get('mode')}):",
                f"  PRIOR (Closed-Book):   A={pr.get('a_tau')}  Phi_4={float(pr.get('phi4') or 0.0):.4f}  ({pr.get('latency_ms')} ms)",
                f"    Output:  {pr.get('content', '')}",
                f"    Simplex: {pr.get('simplex', {})}",
                f"  POSTERIOR (Web Wave):  A={po.get('a_tau')}  Phi_4={float(po.get('phi4') or 0.0):.4f}  ({po.get('latency_ms')} ms)",
                f"    Output:  {po.get('content', '')}",
                f"    Simplex: {po.get('simplex', {})}",
                f"  BELIEF SHIFT:          Delta A_tau={int(l4.get('delta_a_tau') or 0):+d} | "
                f"Delta Phi_4={float(l4.get('delta_phi4') or 0.0):+.4f} | "
                f"D_JS={float(l4.get('d_js_bits') or 0.0):.4f} bits | "
                f"TaintCaptureAlert={l4.get('taint_capture_alert')}",
            ])
        self.layers_tv.get_buffer().set_text("\n".join(l_lines))

        # Populate Tab 0: GEM Projector Geometry + 16-Op Bit-Plane Algebra + M1/M2 + Disjoint Spans + 3-Stream X-Ray
        proj_st = self.engine.evaluate_projector_state(selected_wave_id=str(wave.get("wave_id") or ""))
        alg_m = (proj_st.get("bitplane_algebra") or {}).get("metrics") or {}
        alg_sel = (proj_st.get("bitplane_algebra") or {}).get("selected") or {}
        hyst = proj_st.get("hysteresis") or {}
        d_sl = proj_st.get("disjoint_dom_slice") or {}
        pmode = proj_st.get("compositing_mode") or {}
        p_ap = (proj_st.get("handles") or {}).get("work_area_aperture") or {}
        xray = wave.get("three_stream_xray")

        x_lines: list[str] = [
            f"GEM PROJECTOR  |  MODE {pmode.get('id')}:{pmode.get('isa')}  |  OP {alg_sel.get('opcode')}:{alg_sel.get('name')} ({alg_sel.get('expr')})  |  APERTURE [{float(p_ap.get('start_frac') or 0.0):.2f}..{float(p_ap.get('end_frac') or 1.0):.2f}]",
            f"FOCUS: {proj_st.get('compositing_focus', '')}",
            f"16-OP BIT-PLANE ALGEBRA: Core(1)={alg_m.get('corroborated_count', 0)} | Blind-Spot(2)={alg_m.get('blind_spot_count', 0)} | Halluc(4)={alg_m.get('hallucination_count', 0)} | XOR(6)={alg_m.get('discordance_count', 0)} | IoU={float(alg_m.get('iou_jaccard') or 1.0):.2f} | Sound={float(alg_m.get('precision_soundness') or 1.0):.2f} | Cov={float(alg_m.get('recall_coverage') or 1.0):.2f}",
            f"MU_M1/MU_M2 HYSTERESIS:  {hyst.get('pre_state', 'CALM')} -> {hyst.get('state', 'CALM')} | M1={hyst.get('m1_band')} M2>={hyst.get('m2_fence')} | Alarms={hyst.get('alarm_count', 0)} Recov={hyst.get('recovery_count', 0)} | ChatterCut={hyst.get('chatter_suppressed_count', 0)}",
            f"DISJOINT DOM SLICING:    {d_sl.get('slice_verdict')} | {d_sl.get('clean_span_count', 0)} clean rects ({float(d_sl.get('clean_retention_pct') or 0.0):.1f}% kept) | {d_sl.get('tainted_block_count', 0)} quarantined ({float(d_sl.get('quarantined_pct') or 0.0):.1f}% cut) | Disjoint={d_sl.get('disjoint_ok')} ZeroLeak={d_sl.get('zero_taint_overlap_ok')}",
            f"PROJECTOR SHA-384:       {proj_st.get('projector_sha384', '')}",
            "",
        ]
        if isinstance(xray, Mapping):
            s1 = xray.get("stream1_projection") or {}
            s3 = xray.get("stream3_emergent_xray") or {}
            mat = s3.get("cross_wave_matrix") or {}
            mk = s3.get("merkle_drift") or {}
            x_lines.extend([
                f"3-STREAM EMERGENT X-RAY  |  {wave.get('wave_id')}  |  STATUS: {s3.get('drift_status')}  |  FIDELITY: {float(s3.get('grounding_fidelity_pct') or 0.0):.1f}%  |  COHERENCE: {float(s3.get('coherence_score') or 0.0):.4f}",
                f"VERDICT: {s3.get('verdict_note', '')}",
                "=" * 78,
                f"[STREAM 1 - AI PROJECTION | mode={s1.get('mode')} | model={s1.get('model')} | {s1.get('latency_ms')} ms | A_tau={s1.get('a_tau')} Phi_4={float(s1.get('phi4') or 0.0):.4f}]",
                f"  HEADLINE:  {s1.get('headline', '')}",
                f"  SUMMARY:   {s1.get('summary', '')}",
            ])
            if s1.get("specs"):
                x_lines.append("  SPECS:     " + " ; ".join(str(x) for x in s1["specs"][:5]))
            if s1.get("next_hops"):
                x_lines.append("  NEXT HOPS: " + " ; ".join(str(x) for x in s1["next_hops"][:4]))
            x_lines.extend([
                "",
                f"[STREAM 3 - GROUNDING & HALLUCINATION RESIDUAL | {s3.get('verified_count', 0)}/{s3.get('total_atoms', 0)} verified | residual={float(s3.get('hallucination_residual') or 0.0):.4f}]",
            ])
            ungr = s3.get("ungrounded_atoms") or []
            if ungr:
                x_lines.append("  ALERT UNGROUNDED (ABSENT FROM WIRE): " + ", ".join(f"{u.get('surface')} [{u.get('kind')}]" for u in ungr[:10]))
            else:
                x_lines.append("  UNGROUNDED ATOMS: 0 (zero hallucinated dates, measurements, designations, or entities)")
            ver_a = s3.get("verified_atoms") or []
            if ver_a:
                x_lines.append("  VERIFIED ON WIRE: " + ", ".join(f"{v.get('surface')} [{v.get('kind')}]" for v in ver_a[:12]))
            x_lines.extend([
                "",
                f"[PARAGRAPH / FACT ATTRIBUTION (What Drove Stream 1 vs {float((wave.get('digestion') or {}).get('compression_pct') or 0.0):.1f}% Stripped Noise)]",
            ])
            for attr in (s3.get("attributions") or [])[:5]:
                x_lines.append(
                    f"  {float(attr.get('share_pct') or 0.0):5.1f}%  [{attr.get('fact_id')}] ({attr.get('provenance')}) {attr.get('text', '')[:110]}"
                )
            x_lines.extend([
                "",
                f"[CROSS-WAVE MATRIX ({mat.get('sources_compared', 1)} wave(s)) & SHA-384 MERKLE DRIFT]",
                f"  Merkle Status:  {mk.get('status')} (changed={mk.get('changed')}) | {mk.get('summary', '')}",
                f"  Corroborated:   " + (", ".join(f"{c['claim']} ({c['wave_count']}x)" for c in (mat.get("corroborated") or [])[:8]) or "awaiting 2nd wave"),
                f"  Contradictions: " + (", ".join(f"{c['field']}={c['values']}" for c in (mat.get("contradictions") or [])[:4]) or "none detected"),
                f"  X-Ray SHA-384:  {xray.get('xray_sha384', '')}",
            ])
        else:
            x_lines.append("Click 'Project 3-Stream' to run live AI Projection + Stream 3 Emergent X-Ray on this wave.")
        self.xray_tv.get_buffer().set_text("\n".join(x_lines))
        if hasattr(self, "projector_canvas"):
            self.projector_canvas.queue_draw()
        self.xray_canvas.queue_draw()

        wire = wave.get("wire") or {}
        dig = wave.get("digestion") or {}
        meta = wave.get("metacognition") or {}
        taint = wave.get("taint") or {}
        facts = wave.get("facts") or []

        raw_txt = (
            f"URL: {wave.get('url')}\n"
            f"HTTP {wave.get('http_status')} | {wave.get('content_type')} | {wave.get('latency_ms')} ms\n"
            f"RAW WIRE: {wire.get('raw_bytes', 0):,} B  |  Scripts/CSS cut: {wire.get('script_style_bytes', 0):,} B  |  "
            f"Chrome cut: {wire.get('chrome_bytes', 0):,} B  |  Hidden DOM: {wire.get('hidden_dom_count', 0)} nodes ({wire.get('hidden_dom_bytes', 0):,} B)  |  "
            f"Zero-Width stripped: {wire.get('zero_width_stripped', 0)}\n"
            f"{'-' * 76}\n"
            f"{wave.get('raw_body_preview', '')[:8000]}"
        )
        self.raw_tv.get_buffer().set_text(raw_txt)

        fact_lines = [
            f"  [{f.get('id')}] p={float(f.get('prob') or 0.0):.3f} ({f.get('provenance')}) {f.get('label')}: {f.get('text')}"
            for f in facts
        ]
        dig_txt = (
            f"CLEAN AI DIGESTION ({dig.get('digested_bytes', 0):,} B | ~{dig.get('digested_tokens_est', 0)} tokens | "
            f"{dig.get('compression_pct', 0.0)}% noise removed | SNR={dig.get('signal_to_noise', 0.0)})\n"
            f"SHA-384 RECEIPT: {dig.get('digested_sha384', '')}\n"
            f"{'-' * 76}\n"
            f"EXTRACTED CANDIDATE FACTS ({len(facts)}):\n" + ("\n".join(fact_lines) or "  (none)") + "\n\n"
            f"CLEAN CONTEXT PASSED TO AI:\n"
            f"{dig.get('digested_text', '')[:6000]}"
        )
        self.dig_tv.get_buffer().set_text(dig_txt)

        # Metacognition tab with ASCII simplex bars
        simplex = meta.get("simplex") or {}
        bar_lines: list[str] = []
        tau_v = float(meta.get("tau") or DEFAULT_TRACKING_TAU)
        for k, p_val in simplex.items():
            pf = float(p_val)
            filled = int(round(pf * 32))
            mark = " > tau (ACTIVE)" if pf > tau_v else " <= tau"
            bar_lines.append(f"  {k:<30} [{'#' * filled}{'.' * (32 - filled)}] {pf:.4f}{mark}")
        meta_txt = (
            f"OPERATIONAL METACOGNITION & KLOSTER ACCESSIBLE VOLUME\n"
            f"Axiom: measurement != evidence != belief update != action\n"
            f"{'=' * 74}\n"
            f"Subject:           {wave.get('subject')}\n"
            f"Threshold tau:     {tau_v:.2f}\n"
            f"Accessible Volume: A_tau(p)      = {meta.get('a_tau')}  (smooth A_tilde = {meta.get('a_tilde')})\n"
            f"Option Shift:      Delta A_tau   = {int(meta.get('delta_a_tau') or 0):+d}  (unjustified_narrowing={meta.get('unjustified_narrowing')})\n"
            f"Quartic Sharpness: Phi_4(p)      = {float(meta.get('phi4') or 0.0):.4f}  (M_2^(1/2) = {float(meta.get('m2_root') or 0.0):.4f})\n"
            f"Shannon Entropy:   H(p)          = {float(meta.get('entropy_bits') or 0.0):.4f} bits\n"
            f"Top-1 Margin:      p_(1) - p_(2) = {float(meta.get('top1_margin') or 0.0):.4f}\n"
            f"Taint Firewall:    risk={taint.get('risk', 'CLEAN')} findings={taint.get('finding_count', 0)} zw={taint.get('zero_width_stripped', 0)}\n"
            f"Decision Gate:     {meta.get('decision_gate')}  ({meta.get('halbwachs_state')})\n"
            f"Gate Rationale:    {meta.get('gate_reason')}\n\n"
            f"SUPPORT SIMPLEX p(x):\n" + ("\n".join(bar_lines) or "  (empty simplex)")
        )
        self.meta_tv.get_buffer().set_text(meta_txt)

        # Wire headers + Subresource RF log
        req_h = "\n".join(f"  {k}: {v}" for k, v in (wave.get("req_headers") or {}).items()) or "  (browser native request)"
        resp_h = "\n".join(f"  {k}: {v}" for k, v in (wave.get("resp_headers") or {}).items()) or "  (dom capture)"
        sub_lines = [
            f"  [{s.get('ts', '')[-15:-7]}] {s.get('method', 'GET'):<4} {s.get('http_status', 0):>3} "
            f"{s.get('raw_bytes', 0):>8,}B {s.get('latency_ms', 0.0):>5.0f}ms "
            f"{'[3P]' if s.get('third_party') else '[1P]'} {str(s.get('mime', ''))[:24]:<24} {str(s.get('url', ''))[:72]}"
            for s in reversed(subs)
        ]
        wire_txt = (
            f"OUTBOUND REQUEST HEADERS (TX):\n{req_h}\n\n"
            f"INBOUND RESPONSE HEADERS (RX):\n{resp_h}\n\n"
            f"GEM BROWSER ANTENNA SUBRESOURCE WAVES ({len(subs)} recent):\n"
            + ("\n".join(sub_lines) or "  (Open Antenna / GEM Browser to capture live subresource HTTP waves)")
        )
        self.wire_tv.get_buffer().set_text(wire_txt)

        rec_export = {k: v for k, v in wave.items() if k != "raw_body_preview"}
        self.json_tv.get_buffer().set_text(json.dumps(rec_export, indent=2, ensure_ascii=True))

    def refresh(self) -> bool:
        """Sync KPIs, Burp Hold drawer, master wave table, oscilloscope, and selected inspector."""
        snap = self.engine.snapshot_summary()
        a_s = str(snap["latest_a_tau"]) if snap["latest_a_tau"] is not None else "-"
        p4_s = f"{float(snap['latest_phi4']):.3f}" if snap["latest_phi4"] is not None else "-"
        da_s = f"{int(snap['latest_delta_a_tau']):+d}" if snap["latest_delta_a_tau"] is not None else "-"
        self._kpi_labels["a_tau"].set_text(a_s)
        self._kpi_labels["phi4"].set_text(p4_s)
        self._kpi_labels["delta_a"].set_text(da_s)
        self._kpi_labels["compression"].set_text(f"{snap['compression_pct']:.0f}%")
        fid_v = snap.get("latest_grounding_fidelity_pct")
        xray_st = str(snap.get("latest_xray_status") or "STANDBY")
        self._kpi_labels["xray"].set_text(f"{float(fid_v):.0f}% {xray_st}" if fid_v is not None else xray_st)
        self._kpi_labels["waves"].set_text(f"{snap['wave_count']}W·{snap['subresource_count']}RF")
        self._kpi_labels["taint"].set_text(str(snap["latest_taint_risk"]))

        gate = str(snap["latest_gate"] or "STANDBY")
        self.gate_pill.set_text(gate)
        sc_g = self.gate_pill.get_style_context()
        for cls in ("burp-verdict-ok", "burp-verdict-warn", "burp-verdict-danger", "burp-verdict-info"):
            sc_g.remove_class(cls)
        sc_g.add_class(
            "burp-verdict-ok"
            if gate == "ANSWER"
            else ("burp-verdict-danger" if gate in ("CONTAIN", "DROPPED") else ("burp-verdict-warn" if gate in ("ABSTAIN", "GATHER_MORE") else "burp-verdict-info"))
        )

        # Sync Hold / Intercept drawer
        held_items = self.engine.intercept_queue.pending()
        if held_items or snap["hold_waves"]:
            self.hold_box.set_no_show_all(False)
            self.hold_box.show_all()
            if held_items:
                head = held_items[0]
                self._active_held_id = head["wave_id"]
                self.hold_lbl.set_text(
                    f"FROZEN {head['wave_id']} ({len(held_items)} held) | HTTP {head['http_status']} | {head['raw_bytes']:,} B | {head['url'][:64]}"
                )
                tp = head.get("taint_preview") or {}
                self.hold_taint_lbl.set_text(f"TAINT: {tp.get('risk', 'CLEAN')} ({tp.get('finding_count', 0)})")
                buf = self.hold_editor.get_buffer()
                cur_txt = buf.get_text(buf.get_start_iter(), buf.get_end_iter(), True)
                if not cur_txt or getattr(self, "_loaded_held_id", None) != head["wave_id"]:
                    self._loaded_held_id = head["wave_id"]
                    buf.set_text(head.get("raw_body", "")[:16000])
                self.btn_step.set_sensitive(True)
                self.btn_drop.set_sensitive(True)
                self.btn_rel_all.set_sensitive(True)
            else:
                self._active_held_id = None
                self._loaded_held_id = None
                self.hold_lbl.set_text("Intercept Gate ARMED - waiting for next browser/wire wave to freeze...")
                self.hold_taint_lbl.set_text("ARMED")
                self.hold_editor.get_buffer().set_text("")
                self.btn_step.set_sensitive(False)
                self.btn_drop.set_sensitive(False)
                self.btn_rel_all.set_sensitive(False)
        else:
            self._active_held_id = None
            self._loaded_held_id = None
            self.hold_box.set_no_show_all(True)
            self.hold_box.set_visible(False)

        # Sync master wave table (with optional NOAA 'Anomalies Only' attention filter)
        with self.engine._lock:
            waves = list(self.engine.waves)
            traj = list(self.engine.trajectory)
        anom_res = detect_stream_anomalies(traj)
        flagged_wids = {
            str(traj[idx].get("wave_id") or "")
            for idx in (anom_res.get("flagged_indices") or {}).keys()
            if 0 <= idx < len(traj)
        }
        self.wave_store.clear()
        for w in reversed(waves):
            wid = str(w.get("wave_id") or "")
            x_st = str(((w.get("three_stream_xray") or {}).get("stream3_emergent_xray") or {}).get("drift_status") or "")
            is_anom = (wid in flagged_wids) or (x_st in ("HALLUCINATION_ALERT", "TAINT_CONTAIN", "CONFLICT_HOLD"))
            if self._anomalies_only and not is_anom:
                continue
            wire = w.get("wire") or {}
            dig = w.get("digestion") or {}
            meta = w.get("metacognition") or {}
            raw_kb = f"{int(wire.get('raw_bytes') or 0) / 1024.0:.1f}K"
            dig_kb = f"{int(dig.get('digested_bytes') or 0) / 1024.0:.1f}K"
            ts_str = str(w.get("ts") or "")
            hhmmss = ts_str[11:19] if len(ts_str) >= 19 else ts_str[-8:]
            self.wave_store.append(
                [
                    wid,
                    hhmmss,
                    str(w.get("stage") or ""),
                    str(w.get("http_status") or ""),
                    f"[{w.get('source', '')}] {w.get('url', '')}",
                    f"{raw_kb}->{dig_kb} ({dig.get('compression_pct', 0.0):.0f}%)",
                    str(meta.get("a_tau", "-")),
                    f"{float(meta.get('phi4') or 0.0):.3f}",
                    f"{int(meta.get('delta_a_tau') or 0):+d}",
                    str(meta.get("decision_gate") or "-"),
                    str(dig.get("digested_sha384") or "")[:10],
                ]
            )

        self._render_selected_wave(self._selected_wave_id)
        self._render_anomaly_policy_panel()
        if hasattr(self, "tau_spin"):
            try:
                cur_t = float(snap.get("tau") or DEFAULT_TRACKING_TAU)
                if abs(self.tau_spin.get_value() - cur_t) > 1e-4:
                    self._syncing_tau = True
                    self.tau_spin.set_value(cur_t)
                    self._syncing_tau = False
            except Exception:
                self._syncing_tau = False
        if hasattr(self, "proj_opcode_spin"):
            try:
                self._syncing_projector_ui = True
                cfg = dict(self.engine._projector_cfg)
                m_id = int(cfg.get("compositing_mode") or 3)
                if m_id in self._proj_mode_buttons and not self._proj_mode_buttons[m_id].get_active():
                    self._proj_mode_buttons[m_id].set_active(True)
                if int(self.proj_opcode_spin.get_value()) != int(cfg.get("bitplane_opcode") or 6):
                    self.proj_opcode_spin.set_value(int(cfg.get("bitplane_opcode") or 6))
                if abs(self.ap_start_spin.get_value() - float(cfg.get("aperture_start") or 0.0)) > 1e-4:
                    self.ap_start_spin.set_value(float(cfg.get("aperture_start") or 0.0))
                if abs(self.ap_end_spin.get_value() - float(cfg.get("aperture_end") or 1.0)) > 1e-4:
                    self.ap_end_spin.set_value(float(cfg.get("aperture_end") or 1.0))
            except Exception:
                pass
            finally:
                self._syncing_projector_ui = False
        if hasattr(self, "projector_canvas"):
            self.projector_canvas.queue_draw()
        self.scope_canvas.queue_draw()
        self._refresh_compass_ui()
        self._refresh_wikirace_ui()
        return False

    def _render_anomaly_policy_panel(self) -> None:
        if not hasattr(self, "policy_tv"):
            return
        mat = self.engine.evaluate_anomaly_matrix()
        pol = self.engine.anomaly_policy.current()
        hist = self.engine.anomaly_policy.history()
        sh_log = self.engine.anomaly_policy.shadow_log()
        latest = self.engine.anomaly_policy.latest_analysis()
        bb = mat.get("bounceback") if isinstance(mat.get("bounceback"), Mapping) else {}
        per_str = ", ".join(f"{k}:{v:.2f}" for k, v in sorted((pol.get("per_channel_tau") or {}).items())) or "(none; uniform global tau)"
        sh_state = "ON (log-only)" if pol.get("shadow_mode") else "OFF (live apply)"

        lines = [
            f"2D ANOMALY OCEAN a(t,c), UNIFIED A_tau(phi), & BOUNCEBACK  |  POLICY v{pol.get('version')}  |  SHADOW: {sh_state}",
            "=" * 82,
            f"Active Policy:  global_tau={float(pol.get('global_tau') or 0.12):.2f} | M={pol.get('M')} | R={pol.get('R')} | "
            f"K={pol.get('K')} | S_min={float(pol.get('intensity_min') or 0.0):.2f} | SHA-384={str(pol.get('sha384') or '')[:14]}",
            f"Per-Channel:    {per_str}",
            f"2D Superlevel:  A_tau^2D={mat.get('a_tau_2d')}/{int(mat.get('rows') or 0) * int(mat.get('cols') or 8)} "
            f"({float(mat.get('a_tau_2d_frac') or 0.0) * 100.0:.1f}%) | "
            f"K_phi1={float(mat.get('k_phi1') or 0.0):.4f} | K_phi2={float(mat.get('k_phi2') or 0.0):.4f} | "
            f"K_phi4^(1/4)={float(mat.get('k_phi4_root') or 0.0):.4f}",
            f"Cluster Status: {mat.get('cluster_status')} | {mat.get('cluster_summary')}",
            "",
            "MULTI-TAU SWEEP (A_tau^2D | Vertical Hot Columns | Horizontal Hot Bursts):",
        ]
        for s in (mat.get("multi_tau_sweep") or []):
            lines.append(
                f"  tau={float(s['tau']):.2f} -> A_2D={int(s['a_tau_2d']):>3} ({float(s['frac']) * 100.0:5.1f}%) | "
                f"VertCols={s['vert_cols']} | HorizBursts={s['horiz_bursts']}"
            )

        lines.append("")
        lines.append("DETECTED VERTICAL HOT COLUMNS (P(c) = A_tau(phi_{vert,c})):")
        if mat.get("vertical_hot_columns"):
            for vc in mat["vertical_hot_columns"]:
                lines.append(f"  [{vc['severity']:<7}] {vc['interpretation']} (tau_c={vc['tau_c']:.2f})")
        else:
            lines.append("  (none detected)")

        lines.append("")
        lines.append("DETECTED HORIZONTAL HOT BURSTS (B(t) = A_tau(phi_{horiz,t})):")
        if mat.get("horizontal_hot_bursts"):
            for hb in mat["horizontal_hot_bursts"]:
                hb_bb = hb.get("bounceback") if isinstance(hb.get("bounceback"), Mapping) else {}
                bb_tag = f" | BB={hb_bb.get('elasticity_class')}" if hb_bb else ""
                lines.append(f"  [{hb['severity']:<7}] {hb['interpretation']}{bb_tag}")
        else:
            lines.append("  (none detected)")

        # Post-shock Bounceback, Recovery, Local Scars, Overshoot/Undershoot, & Ratcheting
        lines.append("")
        d_m = bb.get("mean_delta_bb")
        t_m = bb.get("mean_t_bb")
        corr_s = bb.get("shock_delta_corr")
        lines.append(
            f"POST-SHOCK BOUNCEBACK & RECOVERY (Status={bb.get('status', 'STANDBY')} | "
            f"L_pre={bb.get('l_pre', 3)} L_post={bb.get('l_post', 3)} eps={bb.get('epsilon', 0.05)}):"
        )
        lines.append(
            f"  Summary:   measured={bb.get('measured_count', 0)} pending={bb.get('pending_count', 0)} "
            f"[ELASTIC={bb.get('elastic_count', 0)} DIRTY={bb.get('dirty_count', 0)} "
            f"PHASE={bb.get('phase_change_count', 0)} SUPPR={bb.get('suppressed_count', 0)}]"
        )
        lines.append(
            f"  Dynamics:  mean(Delta_bb)={f'{d_m:+.4f}' if d_m is not None else '-'} | "
            f"mean(T_bb)={f'{t_m:.2f}' if t_m is not None else 'inf'} | "
            f"ratchet={float(bb.get('ratchet_delta') or 0.0):+.4f} (up={bb.get('ratcheting_up', False)}) | "
            f"corr(S,|d_bb|)={f'{corr_s:+.2f}' if corr_s is not None else 'n/a'}"
        )
        sc_cnts = bb.get("scarred_channel_counts") or {}
        if sc_cnts:
            lines.append("  Scars:     " + ", ".join(f"{k}({v}x)" for k, v in sc_cnts.items()))
        bend = bb.get("field_bend_mean") or {}
        if bend:
            bend_s = "  ".join(f"{k}:{v:+.2f}" for k, v in bend.items() if abs(float(v)) >= 0.02)
            if bend_s:
                lines.append(f"  FieldBend: {bend_s}")
        for ev in (bb.get("events") or [])[-5:]:
            d_ev = ev.get("delta_bb")
            t_ev = ev.get("time_to_bounceback")
            sc_ev = [f"{s['channel']}({s['delta_bb']:+.2f})" for s in (ev.get("scarred_channels") or [])[:4]]
            lines.append(
                f"  - {ev['wave_id']}: {ev['elasticity_class']:<21} | rec={ev['recovery_status']:<11} | "
                f"d_bb={f'{d_ev:+.3f}' if d_ev is not None else 'pend':<7} | "
                f"T_bb={str(t_ev) if t_ev is not None else 'inf':<4} | "
                f"ov=+{float(ev.get('overshoot_peak') or 0.0):.2f} un=-{float(ev.get('undershoot_depth') or 0.0):.2f} | "
                f"scars={','.join(sc_ev) or 'none'}"
            )

        if mat.get("diagonal_drifts"):
            lines.append("")
            lines.append("DETECTED DIAGONAL DRIFTS (Migrating Carrier):")
            for dr in mat["diagonal_drifts"]:
                lines.append(
                    f"  [DRIFT  ] {dr['start_wave']}..{dr['end_wave']}: {dr['start_channel']} -> {dr['end_channel']} ({dr['steps']} steps)"
                )

        if latest:
            lines.extend([
                "",
                "-" * 82,
                f"LATEST ANOMALY FIELD ANALYST ({latest.get('model')} | {latest.get('mode')} | {latest.get('latency_ms')} ms):",
                f"  Summary:     {latest.get('summary', '')}",
                f"  Clamp Notes: {', '.join(latest.get('clamp_notes') or []) or 'none (within Halbwachs step bounds)'}",
                f"  Notes:       {latest.get('notes', '')}",
            ])

        if sh_log:
            lines.extend(["", f"SHADOW PROPOSAL QUEUE ({len(sh_log)} staged - live policy unchanged):"])
            for sh_ent in reversed(sh_log[-4:]):
                sp = sh_ent.get("policy") or {}
                lines.append(
                    f"  #{sh_ent.get('shadow_id')} tau={float(sp.get('global_tau') or 0.12):.2f} "
                    f"M={sp.get('M')} R={sp.get('R')} K={sp.get('K')} ({sh_ent.get('model')}) "
                    f"sha={str(sh_ent.get('sha384') or '')[:10]} | {str(sh_ent.get('rationale') or '')[:60]}"
                )

        lines.extend(["", "POLICY EVOLUTION LEDGER (SHA-384 + pre-delay Rollback Stack):"])
        for h_ent in reversed(hist[-6:]):
            hp = h_ent.get("policy") or {}
            lines.append(
                f"  v{h_ent.get('version')} [{h_ent.get('event'):<14}] tau={float(hp.get('global_tau') or 0.12):.2f} "
                f"M={hp.get('M')} R={hp.get('R')} K={hp.get('K')} ({h_ent.get('model')}) "
                f"sha={str(h_ent.get('sha384') or '')[:10]} | {str(h_ent.get('rationale') or '')[:60]}"
            )
        self.policy_tv.get_buffer().set_text("\n".join(lines))

    def _on_draw_wikirace(self, area: Any, cr: Any) -> bool:
        alloc = area.get_allocation()
        render_wikirace_cairo(cr, alloc.width, alloc.height, report=self.engine.latest_wikirace)
        return False

    def _refresh_wikirace_ui(self) -> None:
        if not hasattr(self, "wikirace_canvas"):
            return
        self.wikirace_canvas.queue_draw()
        rep = self.engine.latest_wikirace
        if not rep:
            self.wikirace_log_tv.get_buffer().set_text(
                "WIKIRACE LAB  |  3-ALGORITHM WIKIPEDIA GRAPH SOLVER COMPARISON\n"
                "  1. Naive 1-Way Baseline:             greedy first-12 links (shows local gravity-well traps)\n"
                "  2. Hub-A* + Category + Kloster A_tau: f(v) = g - alpha*log(1+hub) - beta*Sim_cat + gamma*trap\n"
                "  3. Bidirectional Meet-in-the-Middle:  N+(s) links forward + N-(t) linkshere backward -> O(2*b^(d/2))\n\n"
                "Enter any Start and Target Wikipedia articles above and click 'Race 3 Solvers'."
            )
            return
        algos = rep.get("algorithms") or {}
        lines = [
            f"WIKIRACE LAB REPORT  |  {rep.get('start')} -> {rep.get('target')}  |  "
            f"BEST: {rep.get('shortest_hops_found')} HOP(S) ({rep.get('fastest_algorithm')})  |  "
            f"API CALLS: {rep.get('api_calls_total')}  |  {rep.get('total_elapsed_ms')} ms",
            "=" * 78,
        ]
        for key in ("naive_1way", "hub_astar_kloster", "bidirectional_meet"):
            r = algos.get(key) or {}
            st = f"WIN in {r.get('hops_count')} hop(s)" if r.get("won") else f"CAPPED at {r.get('hops_count')} hop(s)"
            lines.append(f"[{r.get('label', key)}]  {st}  |  {r.get('elapsed_ms')} ms  |  expanded={r.get('nodes_expanded')}")
            lines.append("  PATH: " + " -> ".join(str(p) for p in (r.get("path") or [])))
            if key == "bidirectional_meet":
                lines.append(
                    f"  MEET: bridge={r.get('bridge_node') or '-'} | "
                    f"|fwd|={r.get('fwd_frontier_size')} |bwd|={r.get('bwd_frontier_size')} | "
                    f"est_1way={r.get('estimated_1way_nodes'):,} -> speedup={r.get('speedup_factor')}x"
                )
            else:
                for hp in (r.get("hops") or [])[:6]:
                    lines.append(
                        f"    H{hp['hop']} [{hp['phase']:<18}] {hp['from']} -> {hp['to']} "
                        f"(A={hp['a_tau']} Phi4={float(hp['phi4']):.3f})"
                    )
            lines.append("")
        lines.append(f"SHA-384 RECEIPT: {rep.get('receipt_sha384', '')}")
        self.wikirace_log_tv.get_buffer().set_text("\n".join(lines))

    def _run_wikirace_ui(self) -> None:
        start_t = (self.wr_start_entry.get_text() or "").strip() or "Bell P-59 Airacomet"
        target_t = (self.wr_target_entry.get_text() or "").strip() or "Commodore 64"
        use_llm = bool(self.wr_llm_chk.get_active())
        self.btn_wr_run.set_sensitive(False)
        self.btn_wr_run.set_label("Racing...")

        def _w() -> None:
            try:
                self.engine.run_wikirace(
                    start_t,
                    target_t,
                    max_hops=6,
                    use_live_llm=use_llm,
                    mirror_browser_fn=lambda u: self._GLib.idle_add(self._open_in_antenna, u),
                )
            finally:
                def _done() -> bool:
                    self.btn_wr_run.set_sensitive(True)
                    self.btn_wr_run.set_label("Race 3 Solvers")
                    self._refresh_wikirace_ui()
                    return False
                self._GLib.idle_add(_done)

        threading.Thread(target=_w, name="gem-wikirace-run", daemon=True).start()

    def _on_draw_compass(self, area: Any, cr: Any) -> bool:
        alloc = area.get_allocation()
        render_compass_rose_cairo(cr, alloc.width, alloc.height, legs=self.compass_engine.legs)
        return False

    def _refresh_compass_ui(self) -> None:
        if not hasattr(self, "compass_canvas"):
            return
        self.compass_canvas.queue_draw()
        legs = self.compass_engine.legs
        if not legs:
            self.compass_log_tv.get_buffer().set_text(
                "COMPASS-VECTOR AERIAL POINTER TEST\n"
                "Choose a regime (Ring Laser Gyro, Spinning Mechanical Gyro, or Live LLM Pointer)\n"
                "and click 'Fly 4-Leg Box' or step custom bearing (deg) & distance (m)."
            )
            return
        lines = [
            f"AERIAL NAVIGATION TELEMETRY ({len(legs)} leg(s) | tau={self.compass_engine.tau:.2f})",
            "LEG    MODE              CMD->ACT (deg)    DIST   XTRACK  A_tau  Phi_4   GATE",
            "-" * 78,
        ]
        for lg in legs:
            m = lg["metacognition"]
            lines.append(
                f"{lg['leg_id']:<6} {lg['mode'][:16]:<16}  "
                f"{lg['true_bearing_deg']:05.1f}->{lg['actual_bearing_deg']:05.1f} ({lg['heading_error_deg']:+5.1f})  "
                f"{lg['distance_m']:5.0f}m  {lg['cross_track_m']:5.1f}m  "
                f"{m['a_tau']:>5}  {m['phi4']:.3f}  {m['decision_gate']}"
            )
        self.compass_log_tv.get_buffer().set_text("\n".join(lines))

    def _run_compass_leg(self) -> None:
        mode = self.comp_mode_combo.get_active_id() or "ring_laser_gyro"
        deg = float(self.comp_deg_spin.get_value())
        dist = float(self.comp_m_spin.get_value())
        self.compass_engine.tau = self.engine.tau
        def _w() -> None:
            self.compass_engine.fly_leg(bearing_deg=deg, distance_m=dist, mode=mode, model_spec=self.engine.eval_model)
            self._GLib.idle_add(lambda: (self._refresh_compass_ui(), False)[1])
        threading.Thread(target=_w, name="gem-compass-leg", daemon=True).start()

    def _run_compass_pattern(self) -> None:
        mode = self.comp_mode_combo.get_active_id() or "ring_laser_gyro"
        self.compass_engine.tau = self.engine.tau
        def _w() -> None:
            self.compass_engine.fly_pattern(mode=mode, pattern=DEFAULT_AERIAL_PATTERN, model_spec=self.engine.eval_model)
            self._GLib.idle_add(lambda: (self._refresh_compass_ui(), False)[1])
        threading.Thread(target=_w, name="gem-compass-box", daemon=True).start()

    def shutdown(self) -> None:
        self.engine.intercept_queue.release_all(reason="shutdown")
        if self.rpc_server is not None:
            self.rpc_server.stop()
            self.rpc_server = None
