"""Portable Zoe Operational Metacognition Research Partner & 9-Sister Council bridge.

Gives both local users (with Zoe's general-purpose white-box LLM on :8088) and any outside
researcher (using whichever Ollama, custom OpenAI-compatible, or cloud model they loaded)
the exact Zoe + 9 Sisters + SHA-384 grounded research workflow used in Operational Metacognition
Research.

Scope boundary:
  - Integrates ONLY Zoe's general-purpose white-box LLM (:8088, configurable via ZOE_LLM_URL)
    plus portable fallback to the user's loaded models.
  - Excludes neuroscience/clinical services cleanly.
"""
from __future__ import annotations

import json
import os
import re
import time
import urllib.request
from typing import Any, Mapping

from zoe_mode.engine import CONSTITUTIONAL_INVARIANTS, canonical_sha384

from .events import CausticSession
from .research_analytics import audit_session_or_bundle, compute_session_stats

DEFAULT_ZOE_LLM_URL = "http://127.0.0.1:8088"

# Canonical 9-Sister Honeycomb grid (pure stdlib, 0 cloud tokens, portable to any machine)
NINE_SISTERS: tuple[dict[str, Any], ...] = (
    {"id": "zoe", "name": "Zoe", "coord": (0, 0), "role": "Central Coordinator & Constitutional Lead", "keywords": ("coordinate", "plan", "research", "metacognition", "zoe", "steer", "summary", "synthesis")},
    {"id": "gemma", "name": "Gemma", "coord": (0, -1), "role": "Layouts, Setup UI & Structured JSON", "keywords": ("ui", "gui", "gtk", "layout", "dialog", "setup", "table", "json", "export", "csv", "chart", "svg")},
    {"id": "tosi", "name": "Tosi", "coord": (1, -1), "role": "Linux Systems, Daemons & Runtime Gates", "keywords": ("linux", "terminal", "vte", "systemd", "process", "daemon", "stress", "latency", "memory", "ram", "sqlite", "wal")},
    {"id": "mono", "name": "Mono", "coord": (2, -1), "role": "Formal Verifier, SHA-384 & Safety Firewall", "keywords": ("verify", "audit", "sha384", "proof", "security", "secret", "redact", "taint", "firewall", "proxy", "prereg", "chain", "test")},
    {"id": "tetra", "name": "Tetra", "coord": (1, 0), "role": "Geometry, Spatial Lattices & Graphs", "keywords": ("graph", "tree", "dominator", "cut", "flow", "lattice", "automaton", "halbwachs", "canvas", "optics")},
    {"id": "eliza", "name": "Eliza", "coord": (0, 1), "role": "Offline Safe-Mode & Zero-Cloud Fallback", "keywords": ("offline", "fallback", "demo", "replay", "local", "zero-key", "crash", "recovery", "backup")},
    {"id": "sage", "name": "Sage", "coord": (-1, 1), "role": "Exact Symbolic Math, A_tau(p) & Statistics", "keywords": ("math", "mcnemar", "bootstrap", "holm", "ols", "regression", "ewma", "entropy", "tau", "sweep", "phi4", "brier", "calibration", "benchmark", "compare", "stats")},
    {"id": "flora", "name": "Flora", "coord": (-2, 1), "role": "Domain Claims & Preclinical Sequence Bench", "keywords": ("claim", "entity", "stereo", "citation", "literature", "bio", "paper")},
    {"id": "lumen", "name": "Lumen", "coord": (-1, 0), "role": "Spectral Signals, Logprobs & Live Streams", "keywords": ("stream", "token", "logprob", "pink", "signal", "probe", "model", "scout", "wakeup", "f9")},
)

ZOE_RESEARCH_SYSTEM_PROMPT = (
    "You are Zoe, an Operational Metacognition research assistant inside GEM (LLM Research Dashboard). "
    "Enforce the axiom: measurement != evidence != belief update != action. "
    "RULES:\n"
    "1. Cite ONLY numbers, event seqs, models, and SHA-384 audit results present in the Grounded Session Context JSON below.\n"
    "2. Never invent metrics, p-values, accuracy numbers, or citations. If a figure is absent, say 'not measured in this session'.\n"
    "3. Keep responses concise, structured, and technical (no hype, no em dashes, no clinical claims).\n"
    "4. Respect advisory_only=True and report any failed chain/parity/preregistration check explicitly."
)


def get_zoe_llm_url(override: str | None = None) -> str:
    url = (override or os.environ.get("ZOE_LLM_URL") or DEFAULT_ZOE_LLM_URL).strip().rstrip("/")
    if not url.startswith("http"):
        url = f"http://{url}"
    return url


def detect_zoe_llm(url: str | None = None, *, timeout: float = 1.2) -> dict[str, Any]:
    """Probe Zoe's general-purpose white-box LLM (:8088 OpenAI-compatible server)."""
    base = get_zoe_llm_url(url)
    t0 = time.perf_counter()
    try:
        req = urllib.request.Request(f"{base}/v1/models", headers={"Accept": "application/json"})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            doc = json.loads(resp.read().decode("utf-8", errors="replace"))
        dt_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        models: list[str] = []
        if isinstance(doc, dict):
            for it in (doc.get("data") or []):
                if isinstance(it, dict) and it.get("id"):
                    models.append(str(it["id"]))
            if not models:
                for it in (doc.get("models") or []):
                    if isinstance(it, dict) and (it.get("name") or it.get("model")):
                        models.append(str(it.get("name") or it.get("model")))
        model_id = models[0] if models else "Qwen/Qwen4-35B-A3B"
        return {
            "online": True,
            "url": base,
            "model_id": model_id,
            "spec": "zoe/qwen4",
            "models": models,
            "latency_ms": dt_ms,
            "top_logprobs_supported": True,
            "portable_mode": False,
        }
    except Exception as exc:
        return {
            "online": False,
            "url": base,
            "model_id": None,
            "spec": "zoe/qwen4",
            "models": [],
            "latency_ms": round((time.perf_counter() - t0) * 1000.0, 2),
            "top_logprobs_supported": False,
            "portable_mode": True,
            "reason": str(exc)[:160],
        }


def route_nine_sisters(task: str, *, session: CausticSession | None = None) -> dict[str, Any]:
    """Deterministic 0-token 9-Sister Honeycomb council routing (Lead, Support, Verifier)."""
    low = (task or "").lower()
    tokens = set(re.findall(r"[a-z0-9_-]+", low))
    scored: list[tuple[int, int, dict[str, Any]]] = []
    for idx, s in enumerate(NINE_SISTERS):
        hits = sum(1 for kw in s["keywords"] if kw in tokens or kw in low)
        scored.append((hits, -idx, s))
    scored.sort(reverse=True)

    # Lead defaults to Zoe if nothing matched specifically, else highest non-Mono or matched chair
    if scored[0][0] == 0:
        lead = NINE_SISTERS[0]   # Zoe
        support = NINE_SISTERS[6]  # Sage
        verifier = NINE_SISTERS[3]  # Mono
    else:
        lead = scored[0][2]
        support = next((s for _h, _i, s in scored[1:] if s["id"] != lead["id"]), NINE_SISTERS[6])
        verifier = NINE_SISTERS[3] if lead["id"] != "mono" else NINE_SISTERS[0]
        if support["id"] == verifier["id"]:
            support = next((s for _h, _i, s in scored if s["id"] not in (lead["id"], verifier["id"])), NINE_SISTERS[0])

    result: dict[str, Any] = {
        "task": task,
        "lead": {"id": lead["id"], "name": lead["name"], "coord": list(lead["coord"]), "role": lead["role"]},
        "support": {"id": support["id"], "name": support["name"], "coord": list(support["coord"]), "role": support["role"]},
        "verifier": {"id": verifier["id"], "name": verifier["name"], "coord": list(verifier["coord"]), "role": verifier["role"]},
        "cloud_tokens_used": 0,
        "constitutional": CONSTITUTIONAL_INVARIANTS,
    }
    result["receipt_sha384"] = canonical_sha384(result)
    if session is not None:
        session.append({
            "phase": "SISTER_COUNCIL",
            "task": task[:240],
            "lead": lead["id"],
            "support": support["id"],
            "verifier": verifier["id"],
            "receipt_sha384": result["receipt_sha384"],
        })
    return result


def build_grounded_session_context(session: CausticSession, *, max_recent: int = 12) -> dict[str, Any]:
    """Assemble a compact, SHA-384 verified context packet from SQLite + ledger for Zoe."""
    stats = compute_session_stats(session)
    audit = audit_session_or_bundle(session.session_dir)
    recent_raw, _total = session.store.query_window(limit=max_recent, newest_first=True)
    recent_raw.reverse()
    recent: list[dict[str, Any]] = []
    for ev in recent_raw:
        item = {
            "seq": ev.get("seq"),
            "phase": ev.get("phase"),
        }
        for k in ("target", "model", "spec", "trade_action", "a_tau", "phi4", "vpin_toxicity_score", "action", "ok", "all_ok", "all_passed", "suite", "n_items", "kept_count", "stripped_count"):
            if k in ev and ev[k] is not None:
                item[k] = ev[k]
        recent.append(item)
    pc = stats.get("phase_counts") or {}
    out: dict[str, Any] = {
        "session_id": session.session_id,
        "event_count": audit.get("event_count", 0),
        "sha384_chain_ok": audit.get("sha384_chain_ok"),
        "sqlite_parity_ok": audit.get("sqlite_parity_ok"),
        "preregistration_compliant": audit.get("preregistration_compliant"),
        "turns": int(pc.get("TURN_SEALED", 0)),
        "router_decisions": int(stats.get("router_decisions", 0)),
        "no_trade_rate": stats.get("no_trade_silent_rate", 0.0),
        "f9_wakeups": int(pc.get("F9_WAKEUP_TRIGGERED", 0)),
        "bookmarks_count": int(stats.get("bookmarks_count", 0)),
        "models": stats.get("per_model") or {},
        "recent_events": recent,
        "constitutional": CONSTITUTIONAL_INVARIANTS,
    }
    am_store = getattr(session, "am_store", None)
    if am_store is not None and hasattr(am_store, "telemetry"):
        try:
            out["access_manager"] = am_store.telemetry()
        except Exception:
            pass
    return out


def query_zoe_llm(
    prompt_text: str,
    *,
    system_prompt: str = "",
    model_name: str | None = None,
    url: str | None = None,
    temperature: float = 0.0,
    max_tokens: int = 512,
    want_logprobs: bool = False,
    timeout_sec: float = 60.0,
) -> dict[str, Any]:
    """Query Zoe's local white-box LLM (:8088 OpenAI-compatible server)."""
    base = get_zoe_llm_url(url)
    det = detect_zoe_llm(base, timeout=min(2.0, timeout_sec))
    if not det["online"]:
        raise RuntimeError(f"Zoe LLM offline at {base}: {det.get('reason', 'unreachable')}")
    resolved_model = (
        det["model_id"]
        if (not model_name or model_name in ("qwen4", "default", "zoe"))
        else model_name
    )
    msgs: list[dict[str, str]] = []
    if system_prompt:
        msgs.append({"role": "system", "content": system_prompt})
    msgs.append({"role": "user", "content": prompt_text})
    body: dict[str, Any] = {
        "model": resolved_model,
        "messages": msgs,
        "temperature": float(temperature),
        "max_tokens": int(max_tokens),
        "chat_template_kwargs": {"enable_thinking": False},
    }
    if want_logprobs:
        body["logprobs"] = True
        body["top_logprobs"] = 16
    req = urllib.request.Request(
        f"{base}/v1/chat/completions",
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    t0 = time.perf_counter()
    with urllib.request.urlopen(req, timeout=timeout_sec) as resp:
        raw = json.loads(resp.read().decode("utf-8"))
    dt_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    ch0 = (raw.get("choices") or [{}])[0]
    msg = ch0.get("message") or {}
    text = str(msg.get("content") or msg.get("reasoning_content") or "").strip()
    lps = ch0.get("logprobs")
    usage = raw.get("usage") or {}
    return {
        "provider": "zoe",
        "model": resolved_model,
        "family": "qwen",
        "text": text,
        "logprobs": lps,
        "usage": usage,
        "latency_ms": dt_ms,
    }


def _select_portable_backend(
    *,
    session: CausticSession,
    model_spec: str | None = None,
    zoe_url: str | None = None,
    offline_only: bool = False,
) -> tuple[str, str]:
    """Choose Zoe :8088 if online, else the user's requested/active/installed model, else offline."""
    if model_spec:
        return (model_spec, "explicit")
    if offline_only:
        return ("offline/grounded", "offline_deterministic")
    zoe = detect_zoe_llm(zoe_url, timeout=1.0)
    if zoe["online"]:
        return ("zoe/qwen4", "zoe_local_8088")
    st = session.read_state()
    active_target = str(st.get("target_spec") or "").strip()
    if active_target and not active_target.startswith("demo/"):
        return (active_target, "session_target_fallback")
    from .setup_store import load_custom_models

    for cm in load_custom_models():
        if cm.get("provider") != "gguf" and cm.get("spec"):
            return (str(cm["spec"]), "custom_model_fallback")
    from zoe_mode.providers import list_ollama_models

    ollama = list_ollama_models(timeout=0.8)
    if ollama:
        for item in ollama:
            sp = str(item.get("spec") or "")
            if sp == "ollama/zoe-brain:latest" or sp.startswith("ollama/zoe-brain:"):
                return (sp, "zoe_sovereign_brain_default")
        return (str(ollama[0]["spec"]), "ollama_portable_fallback")
    return ("offline/grounded", "offline_deterministic")


def _deterministic_grounded_answer(question: str, ctx: Mapping[str, Any], council: Mapping[str, Any]) -> str:
    """Zero-cloud grounded fallback when no local/remote LLM server is running."""
    lines = [
        f"Zoe Grounded Summary (offline deterministic mode; council Lead={council['lead']['name']}, Support={council['support']['name']}, Verifier={council['verifier']['name']}):",
        f"- Session: {ctx.get('session_id')} | Events: {ctx.get('event_count')} | Turns: {ctx.get('turns')}",
        f"- Integrity: sha384_chain_ok={ctx.get('sha384_chain_ok')}, sqlite_parity_ok={ctx.get('sqlite_parity_ok')}, preregistration_compliant={ctx.get('preregistration_compliant')}",
        f"- Steering: router_decisions={ctx.get('router_decisions')}, no_trade_rate={ctx.get('no_trade_rate')}, f9_wakeups={ctx.get('f9_wakeups')}, bookmarks={ctx.get('bookmarks_count')}",
    ]
    models = ctx.get("models") or {}
    if models:
        m_str = ", ".join(f"{k} (bench_n={v.get('n_items', 0)}, p50={v.get('latency_p50_ms')}ms)" for k, v in list(models.items())[:6])
        lines.append(f"- Models measured: {m_str}")
    else:
        lines.append("- Models measured: none recorded yet in this session.")
    lines.append(f"- Question noted: {question[:160]} (connect Zoe :8088, Ollama, or a custom model in Setup for interactive synthesis).")
    return "\n".join(lines)


def ask_zoe_about_session(
    question: str,
    *,
    session: CausticSession,
    model_spec: str | None = None,
    zoe_url: str | None = None,
    offline_only: bool = False,
    max_tokens: int = 384,
    timeout_sec: float = 120.0,
) -> dict[str, Any]:
    """Ask Zoe a research question grounded strictly in the session's SHA-384 verified facts."""
    from zoe_mode.providers import query_model

    council = route_nine_sisters(question, session=None)
    ctx = build_grounded_session_context(session)
    chosen_spec, route_mode = _select_portable_backend(
        session=session, model_spec=model_spec, zoe_url=zoe_url, offline_only=offline_only
    )
    user_prompt = (
        f"9-Sister Council: Lead={council['lead']['name']} {council['lead']['coord']}, "
        f"Support={council['support']['name']} {council['support']['coord']}, "
        f"Verifier={council['verifier']['name']} {council['verifier']['coord']}.\n\n"
        f"Grounded Session Context JSON:\n{json.dumps(ctx, indent=2, ensure_ascii=True)}\n\n"
        f"Researcher Question:\n{question}"
    )

    latency_ms = 0.0
    answer = ""
    fallback_error: str | None = None
    if chosen_spec == "offline/grounded":
        answer = _deterministic_grounded_answer(question, ctx, council)
    else:
        try:
            cfg = {"zoe_llm_url": get_zoe_llm_url(zoe_url), "ollama_think": False}
            res = query_model(
                chosen_spec,
                user_prompt,
                system_prompt=ZOE_RESEARCH_SYSTEM_PROMPT,
                temperature=0.0,
                max_tokens=max_tokens,
                config=cfg,
                timeout_sec=timeout_sec,
            )
            answer = str(res.get("text") or "").strip()
            latency_ms = float(res.get("latency_ms") or 0.0)
            if not answer:
                raise RuntimeError("Empty response from model")
        except Exception as exc:
            fallback_error = str(exc)[:180]
            route_mode = "offline_deterministic_fallback"
            chosen_spec = "offline/grounded"
            answer = _deterministic_grounded_answer(question, ctx, council)

    answer = answer.replace("\u2014", " - ")
    result: dict[str, Any] = {
        "question": question,
        "backend_spec": chosen_spec,
        "route_mode": route_mode,
        "fallback_error": fallback_error,
        "latency_ms": round(latency_ms, 2),
        "council": {
            "lead": council["lead"]["id"],
            "support": council["support"]["id"],
            "verifier": council["verifier"]["id"],
        },
        "grounded_event_count": ctx["event_count"],
        "sha384_chain_ok": ctx["sha384_chain_ok"],
        "answer": answer,
        "constitutional": CONSTITUTIONAL_INVARIANTS,
    }
    result["receipt_sha384"] = canonical_sha384(result)
    session.append({
        "phase": "ZOE_ASSIST",
        "backend_spec": chosen_spec,
        "route_mode": route_mode,
        "lead_sister": council["lead"]["id"],
        "grounded_event_count": ctx["event_count"],
        "latency_ms": result["latency_ms"],
        "question": question[:240],
        "answer_preview": answer[:360],
        "receipt_sha384": result["receipt_sha384"],
    })
    return result
