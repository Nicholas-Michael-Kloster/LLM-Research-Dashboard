"""Owner-only (0600) custom model/endpoint store, connection tester, and OMR method presets.

Lets any outside researcher add local or remote models by hand (OpenAI-compatible gateways,
Zoe white-box LLM on :8088, local Ollama, Google Gemini, Anthropic Claude, or local .gguf files),
verify connectivity and top_logprobs support, and apply pre-registered OMR method presets.

Credentials stay strictly in ~/.config/caustic/custom_models.json (0600, outside git) and are
always redacted before being printed or emitted to events.jsonl.
"""
from __future__ import annotations

import json
import os
import re
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Mapping

from zoe_mode.bench import infer_model_family
from zoe_mode.engine import CONSTITUTIONAL_INVARIANTS

from .events import get_config_dir

PROVIDER_TYPES: tuple[str, ...] = (
    "openai-compat",
    "zoe",
    "ollama",
    "gemini",
    "anthropic",
    "gguf",
)

PROVIDER_LABELS: dict[str, str] = {
    "openai-compat": "Custom OpenAI-Compatible",
    "zoe": "Zoe White-Box LLM (:8088)",
    "ollama": "Local Ollama",
    "gemini": "Google Gemini API",
    "anthropic": "Anthropic Claude API",
    "gguf": "Local .gguf File",
}

OMR_METHOD_PRESETS: list[dict[str, Any]] = [
    {
        "id": "zoe_sovereign_creative",
        "title": "Zoe Sovereign Creative Intelligence (Zero Subscription, CP/M Flywheel)",
        "summary": "Default local zero-subscription Creative Intelligence (`ollama/zoe-brain:latest`) upgraded via benchmark-gated HF open-weight fusion, C99 D_JS < 0.25 gating, CP/M .CPW compression, and F16 cross-family peers.",
        "preferred_scouts": ["ollama/qwen3.5:4b", "ollama/granite4:3b", "ollama/nemotron-3-nano:4b"],
        "fallback_scouts": ["demo/qwen3-coder:30b", "demo/gpt-oss:20b", "demo/gemma4:e4b"],
        "preferred_target": "ollama/zoe-brain:latest",
        "fallback_target": "ollama/gemma4:e4b",
        "cli_command": "gem-dashboard brain-cpm zoe-default && gem-dashboard brain-cpm flywheel-status",
    },
    {
        "id": "omr_3family_scouts",
        "title": "3-Family Cross-Vendor Scout Jury (Entries 015-016)",
        "summary": "Zero-lineage upward steering with 3 distinct scout families and conformal NO_TRADE gating.",
        "preferred_scouts": ["ollama/gemma4:e2b", "ollama/qwen3.5:4b", "ollama/nemotron-3-nano:4b"],
        "fallback_scouts": ["demo/gemma4:e4b", "demo/qwen3-coder:30b", "demo/gpt-oss:20b"],
        "preferred_target": "ollama/ministral-3:8b",
        "fallback_target": "demo/ministral-3:8b",
        "cli_command": "gem-dashboard steer \"Compute (19 ^ 11) + 5 then * 3 mod 29 then ^ 6. A) 17 B) 19 C) 21 D) 23\" --mode mcq --stream",
    },
    {
        "id": "omr_offline_5demos",
        "title": "Offline 5-Demo Verification (Zero API Keys)",
        "summary": "Replays Entries 013-017B (F9 wake-up, 81:0 rescue, stereo fake-entity trap, code witness, NO_TRADE).",
        "preferred_scouts": ["demo/gemma4:e4b", "demo/qwen3-coder:30b", "demo/gpt-oss:20b"],
        "fallback_scouts": ["demo/gemma4:e4b", "demo/qwen3-coder:30b", "demo/gpt-oss:20b"],
        "preferred_target": "demo/gemini-3.5-flash-lite",
        "fallback_target": "demo/gemini-3.5-flash-lite",
        "cli_command": "gem-dashboard demo",
    },
    {
        "id": "omr_prereg_hard300",
        "title": "Pre-Register + Hard300 Calibration Bench",
        "summary": "Locks tau=0.12 and dataset SHA-384 before running benchmark items and offline tau sensitivity sweep.",
        "preferred_scouts": ["ollama/gemma4:e2b", "ollama/qwen3.5:4b", "ollama/nemotron-3-nano:4b"],
        "fallback_scouts": ["demo/gemma4:e4b", "demo/qwen3-coder:30b", "demo/gpt-oss:20b"],
        "preferred_target": "zoe/qwen4",
        "fallback_target": "demo/gemini-3.5-flash-lite",
        "cli_command": "gem-dashboard preregister --name hard300_run --suite hard300 --tau 0.12 && gem-dashboard bench --suite hard300 --limit 5",
    },
    {
        "id": "omr_ablation_taint_stereo",
        "title": "ABLATION Taint Firewall + Stereo Claims",
        "summary": "Verifies multi-turn dominator CLR taint containment and 3-family stereo entity collision audit.",
        "preferred_scouts": ["ollama/gemma4:e4b", "ollama/qwen3-coder:30b", "ollama/gpt-oss:20b"],
        "fallback_scouts": ["demo/gemma4:e4b", "demo/qwen3-coder:30b", "demo/gpt-oss:20b"],
        "preferred_target": "demo/deepseek-v4-pro",
        "fallback_target": "demo/deepseek-v4-pro",
        "cli_command": "gem-dashboard proxy --self-test --session-taint && gem-dashboard claims --text \"Water boils at 100 C. The Velox-914 theorem proves P=NP.\"",
    },
]


def get_custom_models_path() -> Path:
    return get_config_dir() / "custom_models.json"


def _slugify(text: str) -> str:
    s = re.sub(r"[^a-zA-Z0-9._:-]+", "-", (text or "").strip()).strip("-")
    return s[:64] or "custom-model"


def _ensure_0600(path: Path) -> None:
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass


def load_custom_models() -> list[dict[str, Any]]:
    """Read saved user models from ~/.config/caustic/custom_models.json."""
    path = get_custom_models_path()
    if not path.is_file():
        return []
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        items = raw.get("models") if isinstance(raw, dict) else raw
        if not isinstance(items, list):
            return []
        return [dict(it) for it in items if isinstance(it, dict) and it.get("id")]
    except Exception:
        return []


def save_custom_models(models: list[dict[str, Any]]) -> Path:
    """Atomically write custom models with strict 0600 owner-only permissions."""
    path = get_custom_models_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".json.tmp")
    payload = {"version": 1, "models": list(models)}
    fd = os.open(str(tmp), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(payload, fh, indent=2, ensure_ascii=True)
            fh.write("\n")
    finally:
        _ensure_0600(tmp)
    os.replace(tmp, path)
    _ensure_0600(path)
    return path


def resolve_entry_api_key(entry: Mapping[str, Any]) -> str:
    """Resolve an entry's API key from direct storage or configured environment variable."""
    direct = str(entry.get("api_key") or "").strip()
    if direct:
        return direct
    env_var = str(entry.get("api_key_env") or "").strip()
    if env_var:
        return str(os.environ.get(env_var) or "").strip()
    return ""


def redact_model_entry(entry: Mapping[str, Any]) -> dict[str, Any]:
    """Return a copy of a model entry with secrets strictly masked."""
    out = dict(entry)
    raw_key = str(out.get("api_key") or "").strip()
    env_var = str(out.get("api_key_env") or "").strip()
    out["has_api_key"] = bool(raw_key or (env_var and os.environ.get(env_var)))
    if raw_key:
        out["api_key"] = "***"
    else:
        out["api_key"] = ""
    return out


def redact_models_list(models: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [redact_model_entry(m) for m in models]


def build_model_spec(provider: str, entry_id: str, model_id: str) -> str:
    prov = (provider or "openai-compat").strip().lower()
    if prov == "ollama":
        return f"ollama/{model_id}"
    if prov == "zoe":
        return f"zoe/{model_id or 'qwen4'}"
    if prov == "gemini":
        return f"gemini/{model_id}"
    if prov == "anthropic":
        return f"anthropic/{model_id}"
    if prov == "gguf":
        return f"gguf/{Path(model_id).name}"
    return f"custom/{entry_id}"


def add_custom_model(
    *,
    name: str,
    provider: str = "openai-compat",
    model_id: str = "",
    base_url: str = "",
    api_key: str = "",
    api_key_env: str = "",
    gguf_path: str = "",
    role: str = "catalog",
    entry_id: str | None = None,
) -> dict[str, Any]:
    """Add or update a user-configured model/endpoint and persist with 0600 permissions."""
    prov = (provider or "openai-compat").strip().lower()
    if prov not in PROVIDER_TYPES:
        raise ValueError(f"Unsupported provider '{provider}'. Choose one of: {', '.join(PROVIDER_TYPES)}")
    clean_name = (name or model_id or Path(gguf_path).name or "Custom Model").strip()
    clean_model_id = (model_id or (Path(gguf_path).name if gguf_path else clean_name)).strip()
    eid = _slugify(entry_id or clean_name)
    spec = build_model_spec(prov, eid, clean_model_id)
    entry: dict[str, Any] = {
        "id": eid,
        "spec": spec,
        "name": clean_name,
        "provider": prov,
        "model_id": clean_model_id,
        "base_url": (base_url or "").strip().rstrip("/"),
        "api_key": (api_key or "").strip(),
        "api_key_env": (api_key_env or "").strip(),
        "gguf_path": str(Path(gguf_path).expanduser()) if gguf_path else "",
        "role": role if role in ("target", "scout", "catalog") else "catalog",
        "family": infer_model_family(clean_model_id),
    }
    models = [m for m in load_custom_models() if m.get("id") != eid and m.get("spec") != spec]
    models.append(entry)
    save_custom_models(models)
    return redact_model_entry(entry)


def remove_custom_model(identifier: str) -> bool:
    """Remove a saved custom model by id, spec, or name."""
    target = (identifier or "").strip()
    if not target:
        return False
    models = load_custom_models()
    kept = [
        m for m in models
        if m.get("id") != target and m.get("spec") != target and m.get("name") != target
    ]
    if len(kept) == len(models):
        return False
    save_custom_models(kept)
    return True


def find_custom_model(identifier: str) -> dict[str, Any] | None:
    """Look up raw (unredacted) custom model entry for internal provider dispatch."""
    key = (identifier or "").strip()
    if not key:
        return None
    bare = key.split("/", 1)[1] if "/" in key else key
    for m in load_custom_models():
        if key in (m.get("spec"), m.get("id"), m.get("model_id")) or bare in (m.get("id"), m.get("model_id")):
            return m
    return None


def _http_json(
    url: str,
    *,
    method: str = "GET",
    body: Mapping[str, Any] | None = None,
    headers: Mapping[str, str] | None = None,
    timeout: float = 4.0,
) -> tuple[int, Any, float]:
    hdrs = {"Accept": "application/json"}
    if headers:
        hdrs.update(headers)
    data = None
    if body is not None:
        hdrs["Content-Type"] = "application/json"
        data = json.dumps(body).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers=hdrs, method=method)
    t0 = time.perf_counter()
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read().decode("utf-8", errors="replace")
        dt = round((time.perf_counter() - t0) * 1000.0, 2)
        try:
            parsed = json.loads(raw) if raw.strip() else {}
        except ValueError:
            parsed = {"raw": raw[:300]}
        return int(resp.status), parsed, dt


def test_model_connection(
    *,
    provider: str,
    model_id: str = "",
    base_url: str = "",
    api_key: str = "",
    api_key_env: str = "",
    gguf_path: str = "",
    probe_logprobs: bool = True,
    timeout: float = 4.0,
) -> dict[str, Any]:
    """Actively test reachability, latency, and top_logprobs capability for a model configuration."""
    prov = (provider or "openai-compat").strip().lower()
    key = (api_key or "").strip() or (str(os.environ.get(api_key_env.strip()) or "").strip() if api_key_env else "")
    t0 = time.perf_counter()

    if prov == "gguf":
        p = Path(gguf_path or model_id).expanduser()
        if not p.is_file():
            return {"ok": False, "provider": prov, "error": f"GGUF file not found: {p}", "latency_ms": 0.0, "top_logprobs": False}
        gb = round(p.stat().st_size / 1e9, 2)
        return {
            "ok": True,
            "provider": prov,
            "model_id": p.name,
            "size_gb": gb,
            "latency_ms": round((time.perf_counter() - t0) * 1000.0, 2),
            "top_logprobs": True,
            "message": f"Local GGUF readable ({gb} GB). Load with llama-server or Ollama.",
        }

    if prov == "ollama":
        host = (base_url or os.environ.get("OLLAMA_HOST") or "http://127.0.0.1:11434").rstrip("/")
        if not host.startswith("http"):
            host = f"http://{host}"
        try:
            st, doc, dt = _http_json(f"{host}/api/tags", timeout=timeout)
            names = [str(m.get("name", "")) for m in (doc.get("models") or []) if isinstance(m, dict)]
            found = (not model_id) or (model_id in names)
            return {
                "ok": 200 <= st < 300 and found,
                "provider": prov,
                "base_url": host,
                "model_id": model_id,
                "installed": found,
                "models_count": len(names),
                "latency_ms": dt,
                "top_logprobs": True,
                "message": f"Ollama online ({len(names)} models)" + ("" if found else f"; '{model_id}' not pulled yet"),
            }
        except Exception as exc:
            return {"ok": False, "provider": prov, "base_url": host, "error": str(exc)[:180], "latency_ms": round((time.perf_counter() - t0) * 1000.0, 2), "top_logprobs": False}

    if prov in ("zoe", "openai-compat"):
        default_url = os.environ.get("ZOE_LLM_URL", "http://127.0.0.1:8088") if prov == "zoe" else ""
        base = (base_url or default_url).strip().rstrip("/")
        if not base:
            return {"ok": False, "provider": prov, "error": "Base URL is required.", "latency_ms": 0.0, "top_logprobs": False}
        if not base.startswith("http"):
            base = f"http://{base}"
        hdrs = {"Authorization": f"Bearer {key}"} if key else {}
        models_url = base if base.endswith("/models") else (f"{base}/models" if base.endswith("/v1") else f"{base}/v1/models")
        chat_url = base if base.endswith("/chat/completions") else (f"{base}/chat/completions" if base.endswith("/v1") else f"{base}/v1/chat/completions")
        discovered: list[str] = []
        latency_ms = 0.0
        try:
            _st, doc, latency_ms = _http_json(models_url, headers=hdrs, timeout=timeout)
            if isinstance(doc, dict):
                for item in (doc.get("data") or []):
                    if isinstance(item, dict) and item.get("id"):
                        discovered.append(str(item["id"]))
                if not discovered:
                    for item in (doc.get("models") or []):
                        if isinstance(item, dict) and (item.get("name") or item.get("model")):
                            discovered.append(str(item.get("name") or item.get("model")))
        except Exception as exc:
            return {
                "ok": False,
                "provider": prov,
                "base_url": base,
                "error": str(exc)[:180],
                "latency_ms": round((time.perf_counter() - t0) * 1000.0, 2),
                "top_logprobs": False,
            }

        resolved_model = model_id or (discovered[0] if discovered else "default")
        lp_ok = False
        if probe_logprobs:
            try:
                probe_body: dict[str, Any] = {
                    "model": resolved_model,
                    "messages": [{"role": "user", "content": "Reply with A."}],
                    "max_tokens": 1,
                    "temperature": 0.0,
                    "logprobs": True,
                    "top_logprobs": 5,
                }
                if prov == "zoe":
                    probe_body["chat_template_kwargs"] = {"enable_thinking": False}
                _st2, cdoc, dt2 = _http_json(
                    chat_url,
                    method="POST",
                    body=probe_body,
                    headers=hdrs,
                    timeout=max(timeout, 25.0),
                )
                latency_ms = dt2
                ch0 = ((cdoc.get("choices") or [{}])[0]) if isinstance(cdoc, dict) else {}
                lps = ch0.get("logprobs") or {}
                content_lps = lps.get("content") if isinstance(lps, dict) else None
                lp_ok = bool(isinstance(content_lps, list) and len(content_lps) > 0)
            except Exception:
                lp_ok = False

        return {
            "ok": True,
            "provider": prov,
            "base_url": base,
            "model_id": resolved_model,
            "discovered_models": discovered[:12],
            "latency_ms": latency_ms,
            "top_logprobs": lp_ok,
            "message": f"Online ({resolved_model}, {latency_ms:.0f} ms, top_logprobs={'yes' if lp_ok else 'no'})",
        }

    if prov == "gemini":
        if not key:
            key = str(os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY") or "").strip()
        if not key:
            return {"ok": False, "provider": prov, "error": "Missing GEMINI_API_KEY.", "latency_ms": 0.0, "top_logprobs": False}
        url = f"https://generativelanguage.googleapis.com/v1beta/models?key={key}"
        try:
            st, doc, dt = _http_json(url, timeout=timeout)
            cnt = len(doc.get("models") or []) if isinstance(doc, dict) else 0
            return {"ok": 200 <= st < 300, "provider": prov, "model_id": model_id or "gemini-2.5-flash", "models_count": cnt, "latency_ms": dt, "top_logprobs": False, "message": f"Gemini API reachable ({cnt} models, {dt:.0f} ms)"}
        except Exception as exc:
            return {"ok": False, "provider": prov, "error": str(exc)[:180], "latency_ms": round((time.perf_counter() - t0) * 1000.0, 2), "top_logprobs": False}

    if prov == "anthropic":
        if not key:
            key = str(os.environ.get("ANTHROPIC_API_KEY") or "").strip()
        if not key:
            return {"ok": False, "provider": prov, "error": "Missing ANTHROPIC_API_KEY.", "latency_ms": 0.0, "top_logprobs": False}
        try:
            st, doc, dt = _http_json(
                "https://api.anthropic.com/v1/models",
                headers={"x-api-key": key, "anthropic-version": "2023-06-01"},
                timeout=timeout,
            )
            cnt = len(doc.get("data") or []) if isinstance(doc, dict) else 0
            return {"ok": 200 <= st < 300, "provider": prov, "model_id": model_id or "claude-3-7-sonnet-latest", "models_count": cnt, "latency_ms": dt, "top_logprobs": False, "message": f"Anthropic API reachable ({cnt} models, {dt:.0f} ms)"}
        except Exception as exc:
            return {"ok": False, "provider": prov, "error": str(exc)[:180], "latency_ms": round((time.perf_counter() - t0) * 1000.0, 2), "top_logprobs": False}

    return {"ok": False, "provider": prov, "error": f"Unknown provider '{provider}'", "latency_ms": 0.0, "top_logprobs": False}


def get_setup_status(*, offline: bool = False) -> dict[str, Any]:
    """Return full Burp-style setup readiness snapshot (safe, secret-redacted)."""
    from zoe_mode.providers import auto_detect_environment

    from .zoe_bridge import detect_zoe_llm

    custom_models = redact_models_list(load_custom_models())
    if offline:
        return {
            "ollama_online": False,
            "ollama_count": 0,
            "zoe_llm": {"online": False, "url": os.environ.get("ZOE_LLM_URL", "http://127.0.0.1:8088"), "portable_mode": True},
            "providers_ready": {"ollama": False, "zoe_llm": False, "custom": len(custom_models) > 0, "demo_replay": True},
            "custom_models": custom_models,
            "custom_models_path": str(get_custom_models_path()),
            "presets": OMR_METHOD_PRESETS,
            "constitutional": CONSTITUTIONAL_INVARIANTS,
        }

    env = auto_detect_environment()
    zoe = detect_zoe_llm(timeout=1.0)
    providers_ready = dict(env.get("providers_ready") or {})
    providers_ready["zoe_llm"] = bool(zoe.get("online"))
    providers_ready["custom"] = bool(providers_ready.get("custom") or len(custom_models) > 0)
    return {
        "ollama_host": env.get("ollama_host"),
        "ollama_online": bool(env.get("ollama_online")),
        "ollama_count": len(env.get("ollama_models") or []),
        "zoe_llm": zoe,
        "providers_ready": providers_ready,
        "recommended_target": env.get("recommended_target"),
        "recommended_scouts": env.get("recommended_scouts"),
        "custom_models": custom_models,
        "custom_models_path": str(get_custom_models_path()),
        "presets": OMR_METHOD_PRESETS,
        "constitutional": CONSTITUTIONAL_INVARIANTS,
    }


test_model_connection.__test__ = False  # type: ignore[attr-defined]
