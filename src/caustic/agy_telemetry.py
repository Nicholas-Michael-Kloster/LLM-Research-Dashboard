"""Hosted `agy.real` reasoning telemetry & Cross-Boundary local white-box peer bridge for GEM.

Operationalizes Operational Metacognition Research Entry 015 Theorems P15.2 and P15.3:
  - P15.2 (Cross-Boundary Thinking-Budget Bound): Closed hosted models invoked via
    `~/.local/bin/agy.real --output-format stream-json` expose `0` per-token
    logprobs and `0` raw hidden chain-of-thought text (`gamma_id_weights = 0`), while
    returning exact `usage.thinking_tokens`, `output_tokens`, `duration_seconds`, and
    native `--effort` tiers (`low | medium | high | xhigh`).
  - P15.3 (Hybrid Local-Cloud Reference Peer): Pairing `agy.real` turns or multi-model x
    multi-level sweeps with a strictly-loopback local white-box peer (`ollama/gemma4:e4b`,
    `logprobs=True, top_logprobs=10`) on the exact same `item_id` lets GEM's Live table,
    Compare, Discordance, Baobab Sunburst, and Right-Click Explain Anything inspect
    hosted thinking-budget scaling beside white-box `A_tau(p)` and `Phi_4(p)`.

Carbon & Neon First: defaults strictly to Gemini 4 Carbon (`gemini-4-carbon-medium`)
and supports multi-family sweeps across Carbon, Neon, and Claude 5.5 without falling
back to Hydrogen unless explicitly requested.

Constitutional Axiom: measurement != evidence != belief update != action
"""
from __future__ import annotations

from datetime import datetime, timezone
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import time
from typing import Any, Callable, Mapping, Sequence

from zoe_mode.engine import CONSTITUTIONAL_INVARIANTS, canonical_sha384

from .events import CausticSession
from .garak_eval import DEFAULT_TAU, probe_response_simplex_ollama
from .small_models import DEFAULT_OLLAMA_BASE

AGY_TELEMETRY_CONTRACT: str = "gem-agy-telemetry/v1"
DEFAULT_AGY_FAMILY: str = "carbon"
DEFAULT_AGY_MODEL: str = "gemini-4-carbon-medium"
DEFAULT_AGY_EFFORT: str = "medium"
DEFAULT_EFFORT_LADDER: tuple[str, ...] = ("low", "medium", "high")
DEFAULT_TIMEOUT_S: int = 120
DEFAULT_HIGH_EFFORT_TIMEOUT_S: int = 180

VALID_EFFORTS: tuple[str, ...] = ("none", "low", "medium", "high", "xhigh", "max")

AGY_FAMILY_MODELS: dict[str, dict[str, str]] = {
    "carbon": {
        "low": "gemini-4-carbon-low",
        "medium": "gemini-4-carbon-medium",
        "high": "gemini-4-carbon-high",
    },
    "neon": {
        "low": "gemini-4-neon-low",
        "medium": "gemini-4-neon-medium",
        "high": "gemini-4-neon-high",
        "xhigh": "gemini-4-neon-xhigh",
    },
    "claude-sonnet": {
        "low": "claude-sonnet-5-5-low",
        "medium": "claude-sonnet-5-5-medium",
        "high": "claude-sonnet-5-5-high",
    },
    "claude-opus": {
        "low": "claude-opus-5-5-low",
        "medium": "claude-opus-5-5-medium",
        "high": "claude-opus-5-5-high",
    },
    "helium": {
        "low": "gemini-helium-low",
        "medium": "gemini-helium-medium",
        "high": "gemini-helium-high",
        "xhigh": "gemini-helium-xhigh",
    },
    "hydrogen": {
        "low": "gemini-4-hydrogen-low",
        "medium": "gemini-4-hydrogen-medium",
        "high": "gemini-4-hydrogen-high",
        "xhigh": "gemini-4-hydrogen-xhigh",
    },
}

VISIBLE_REASONING_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "reasoning_steps": {
            "type": "array",
            "items": {"type": "string"},
            "description": "Concise ordered steps leading to the conclusion.",
        },
        "final_answer": {
            "type": "string",
            "description": "Direct final answer string.",
        },
        "epistemic_uncertainty": {
            "type": "string",
            "description": "Brief note on remaining uncertainty or scope limits.",
        },
    },
    "required": ["reasoning_steps", "final_answer"],
    "additionalProperties": False,
}

_FENCE_RE = re.compile(r"^\s*```(?:json)?\s*(.*?)\s*```\s*$", re.DOTALL | re.IGNORECASE)


def detect_agy_real_binary(override: str | Path | None = None) -> str | None:
    """Locate the direct `agy.real` binary, bypassing `~/bin/agy` wrapper overrides."""
    if override:
        p = Path(str(override)).expanduser()
        return str(p) if p.is_file() and os.access(p, os.X_OK) else None
    env_bin = os.environ.get("GEM_AGY_REAL_BIN", "").strip()
    candidates: list[Path] = []
    if env_bin:
        candidates.append(Path(env_bin).expanduser())
    candidates.append(Path.home() / ".local" / "bin" / "agy.real")
    for c in candidates:
        if c.is_file() and os.access(c, os.X_OK):
            return str(c)
    found = shutil.which("agy.real")
    return found if found else None


def infer_agy_family(model_spec: str) -> str:
    """Map an `agy.real` model ID or family alias to its canonical family key."""
    raw = str(model_spec or "").strip().lower()
    if raw.startswith("agy/"):
        raw = raw.split("/", 1)[1]
    if raw in AGY_FAMILY_MODELS:
        return raw
    if "carbon" in raw:
        return "carbon"
    if "neon" in raw:
        return "neon"
    if "sonnet" in raw:
        return "claude-sonnet"
    if "opus" in raw:
        return "claude-opus"
    if "helium" in raw:
        return "helium"
    if "hydrogen" in raw or "flash" in raw:
        return "hydrogen"
    return raw or DEFAULT_AGY_FAMILY


def resolve_agy_model_and_effort(
    model_or_family: str | None = None,
    effort: str | None = None,
) -> tuple[str, str, str]:
    """Resolve `(model_id, effort, family)` so model slug and `--effort` stay aligned."""
    raw = str(model_or_family or DEFAULT_AGY_MODEL).strip()
    if raw.lower().startswith("agy/"):
        raw = raw.split("/", 1)[1]
    fam = infer_agy_family(raw)

    eff = str(effort or "").strip().lower()
    if not eff:
        for cand in ("xhigh", "high", "medium", "low", "none", "max"):
            if raw.lower().endswith(f"-{cand}"):
                eff = cand
                break
        if not eff:
            eff = DEFAULT_AGY_EFFORT
    if eff not in VALID_EFFORTS:
        raise ValueError(f"Unsupported agy.real effort level {effort!r}; expected one of {VALID_EFFORTS}")

    fam_map = AGY_FAMILY_MODELS.get(fam)
    if fam_map:
        if eff in fam_map:
            return fam_map[eff], eff, fam
        # Map xhigh/max cleanly to highest supported tier for families without xhigh
        if eff in ("xhigh", "max") and "high" in fam_map:
            return fam_map["high"], eff, fam
        if eff == "none" and "low" in fam_map:
            return fam_map["low"], eff, fam
        return fam_map.get("medium") or next(iter(fam_map.values())), eff, fam

    return (raw or DEFAULT_AGY_MODEL), eff, fam


def build_agy_subprocess_env(base_env: Mapping[str, str] | None = None) -> dict[str, str]:
    """Return child env with local wrapper `AGY_MODEL` scrubbed so hosted routing stays clean."""
    env = dict(os.environ if base_env is None else base_env)
    env.pop("AGY_MODEL", None)
    return env


def recommended_timeout_for_effort(
    effort: str | None,
    *,
    default_timeout_s: int = DEFAULT_TIMEOUT_S,
    high_effort_timeout_s: int = DEFAULT_HIGH_EFFORT_TIMEOUT_S,
) -> int:
    """Return bounded timeout: `180s` for `high`/`xhigh`/`max` to prevent premature clipping."""
    eff = str(effort or "").strip().lower()
    if eff in ("high", "xhigh", "max"):
        return max(5, int(high_effort_timeout_s))
    return max(5, int(default_timeout_s))


def first_diff_usage(
    current_usage: Mapping[str, Any],
    previous_usage: Mapping[str, Any] | None = None,
) -> dict[str, int]:
    """Compute exact non-negative per-turn token deltas from cumulative `--resume` usage (F36b guard)."""
    keys = (
        "input_tokens",
        "output_tokens",
        "thinking_tokens",
        "cache_read_tokens",
        "total_tokens",
    )
    prev = previous_usage or {}
    out: dict[str, int] = {}
    for k in keys:
        cur_v = int(current_usage.get(k) or 0)
        prev_v = int(prev.get(k) or 0) if prev else 0
        out[k] = max(0, cur_v - prev_v)
    return out


def compute_effort_elasticity_log_ratio(
    low_tokens: int,
    high_tokens: int,
    *,
    eps: float = 1.0,
) -> float:
    """Smoothed log-effort elasticity `log((T_high + eps) / (T_low + eps))` (Theorem 62)."""
    e = max(1e-9, float(eps))
    return round(math.log((max(0, int(high_tokens)) + e) / (max(0, int(low_tokens)) + e)), 4)


def build_agy_command(
    agy_bin: str,
    *,
    prompt: str,
    model: str = DEFAULT_AGY_MODEL,
    effort: str = DEFAULT_AGY_EFFORT,
    visible_reasoning: bool = True,
    timeout_s: int | None = None,
    system_prompt: str = "",
    json_schema: Mapping[str, Any] | None = None,
) -> list[str]:
    """Assemble a bounded, non-interactive `agy.real --output-format stream-json` CLI command."""
    resolved_model, resolved_effort, _fam = resolve_agy_model_and_effort(model, effort)
    eff_timeout = (
        recommended_timeout_for_effort(resolved_effort)
        if timeout_s is None
        else max(5, int(timeout_s))
    )
    full_prompt = str(prompt or "").strip()
    if system_prompt and str(system_prompt).strip():
        full_prompt = f"System instruction:\n{str(system_prompt).strip()}\n\nUser prompt:\n{full_prompt}"

    cmd = [
        str(agy_bin),
        "--print",
        full_prompt,
        "--model",
        resolved_model,
        "--effort",
        resolved_effort,
        "--output-format",
        "stream-json",
        "--disable-slash-commands",
        "--print-timeout",
        f"{eff_timeout}s",
    ]
    if visible_reasoning:
        schema_obj = dict(json_schema) if json_schema is not None else VISIBLE_REASONING_SCHEMA
        cmd.extend(["--json-schema", json.dumps(schema_obj, separators=(",", ":"))])
    return cmd


def parse_agy_stream_line(raw_line: str) -> dict[str, Any] | None:
    """Parse a single NDJSON line emitted by `agy.real --output-format stream-json`."""
    s = str(raw_line or "").strip()
    if not s or not s.startswith("{"):
        return None
    try:
        doc = json.loads(s)
    except Exception:
        return None
    if not isinstance(doc, dict):
        return None
    etype = str(doc.get("event") or "").strip().lower()
    if not etype:
        return None
    return doc


def _parse_visible_reasoning(response_text: str) -> dict[str, Any]:
    """Extract structured `reasoning_steps` and `final_answer` from `--json-schema` output."""
    txt = str(response_text or "").strip()
    if not txt:
        return {"structured": False, "reasoning_steps": [], "final_answer": "", "epistemic_uncertainty": ""}
    m = _FENCE_RE.match(txt)
    candidate = m.group(1).strip() if m else txt
    try:
        parsed = json.loads(candidate)
    except Exception:
        first_line = txt.splitlines()[0].strip() if txt.splitlines() else txt
        return {
            "structured": False,
            "reasoning_steps": [],
            "final_answer": first_line[:160],
            "epistemic_uncertainty": "",
        }
    if not isinstance(parsed, dict):
        return {
            "structured": False,
            "reasoning_steps": [],
            "final_answer": str(parsed)[:160],
            "epistemic_uncertainty": "",
        }
    steps_raw = parsed.get("reasoning_steps") or []
    steps = [str(x).strip() for x in steps_raw if str(x).strip()] if isinstance(steps_raw, list) else []
    ans = str(parsed.get("final_answer") or "").strip()
    unc = str(parsed.get("epistemic_uncertainty") or "").strip()
    return {
        "structured": bool(steps or ans),
        "reasoning_steps": steps,
        "final_answer": ans,
        "epistemic_uncertainty": unc,
    }


def parse_agy_stream_lines(lines: Sequence[str], *, visible_reasoning: bool = True) -> dict[str, Any]:
    """Aggregate all NDJSON lines from one `agy.real` turn into normalized telemetry."""
    conversation_id = ""
    status = "UNKNOWN"
    response_text = ""
    duration_seconds = 0.0
    num_turns = 0
    step_count = 0
    text_deltas: list[str] = []
    usage: dict[str, int] = {
        "input_tokens": 0,
        "output_tokens": 0,
        "thinking_tokens": 0,
        "cache_read_tokens": 0,
        "total_tokens": 0,
    }

    for raw in lines:
        ev = parse_agy_stream_line(raw)
        if ev is None:
            continue
        etype = str(ev.get("event") or "").lower()
        if etype == "init":
            conversation_id = str(ev.get("conversation_id") or conversation_id)
        elif etype == "step_update":
            su = ev.get("step_update")
            if isinstance(su, Mapping):
                step_count += 1
                conversation_id = str(su.get("conversation_id") or conversation_id)
                td = su.get("text_delta")
                if isinstance(td, str) and td:
                    text_deltas.append(td)
                dur = su.get("duration_seconds")
                if isinstance(dur, (int, float)) and dur > 0:
                    duration_seconds = max(duration_seconds, float(dur))
                u = su.get("usage")
                if isinstance(u, Mapping):
                    for k in usage:
                        val = u.get(k)
                        if isinstance(val, (int, float)):
                            usage[k] = max(usage[k], int(val))
        elif etype == "result":
            res = ev.get("result")
            if isinstance(res, Mapping):
                conversation_id = str(res.get("conversation_id") or conversation_id)
                status = str(res.get("status") or "SUCCESS").upper()
                if isinstance(res.get("response"), str):
                    response_text = str(res.get("response") or "")
                dur = res.get("duration_seconds")
                if isinstance(dur, (int, float)) and dur > 0:
                    duration_seconds = float(dur)
                nt = res.get("num_turns")
                if isinstance(nt, (int, float)):
                    num_turns = int(nt)
                u = res.get("usage")
                if isinstance(u, Mapping):
                    for k in usage:
                        val = u.get(k)
                        if isinstance(val, (int, float)):
                            usage[k] = int(val)

    if not response_text and text_deltas:
        response_text = "".join(text_deltas)

    think_tok = int(usage["thinking_tokens"])
    out_tok = int(usage["output_tokens"])
    thinking_ratio = round(think_tok / max(1, out_tok), 4) if (think_tok or out_tok) else 0.0
    tok_per_s = round(out_tok / duration_seconds, 2) if duration_seconds > 1e-6 else 0.0

    vr = _parse_visible_reasoning(response_text) if visible_reasoning else {
        "structured": False,
        "reasoning_steps": [],
        "final_answer": (response_text.strip().splitlines()[0][:160] if response_text.strip() else ""),
        "epistemic_uncertainty": "",
    }
    pred = vr["final_answer"] or (response_text.strip().splitlines()[0][:160] if response_text.strip() else "<empty>")

    return {
        "conversation_id": conversation_id,
        "status": status,
        "response": response_text.strip(),
        "pred": pred,
        "structured_reasoning": bool(vr["structured"]),
        "reasoning_steps": list(vr["reasoning_steps"]),
        "epistemic_uncertainty": str(vr["epistemic_uncertainty"]),
        "duration_seconds": round(duration_seconds, 4),
        "num_turns": num_turns,
        "step_count": step_count,
        "usage": usage,
        "thinking_tokens": think_tok,
        "output_tokens": out_tok,
        "input_tokens": int(usage["input_tokens"]),
        "cache_read_tokens": int(usage["cache_read_tokens"]),
        "total_tokens": int(usage["total_tokens"]),
        "thinking_ratio": thinking_ratio,
        "tokens_per_second": tok_per_s,
    }


def _normalize_answer_key(ans: str) -> str:
    txt = re.sub(r"[^a-z0-9]+", " ", str(ans or "").strip().lower()).strip()
    return txt[:80]


def _default_subprocess_runner(
    cmd: Sequence[str],
    *,
    env: Mapping[str, str],
    timeout_s: float,
) -> tuple[int, list[str], str]:
    proc = subprocess.run(
        list(cmd),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        env=dict(env),
        timeout=float(timeout_s),
        check=False,
    )
    lines = (proc.stdout or "").splitlines()
    return int(proc.returncode), lines, (proc.stderr or "")[-400:]


def run_agy_turn(
    prompt: str,
    *,
    model: str = DEFAULT_AGY_MODEL,
    effort: str | None = None,
    visible_reasoning: bool = True,
    system_prompt: str = "",
    item_id: str | None = None,
    gold: str | None = None,
    session: CausticSession | None = None,
    agy_bin: str | Path | None = None,
    timeout_s: int | None = None,
    runner_fn: Callable[..., tuple[int, list[str], str]] | None = None,
) -> dict[str, Any]:
    """Execute one hosted `agy.real` turn and stream an `AGY_THINKING_TURN` SHA-384 event."""
    resolved_model, resolved_effort, family = resolve_agy_model_and_effort(model, effort)
    eff_timeout = (
        recommended_timeout_for_effort(resolved_effort)
        if timeout_s is None
        else max(5, int(timeout_s))
    )
    exe = str(agy_bin) if (runner_fn is not None and agy_bin) else detect_agy_real_binary(agy_bin)
    if not exe:
        if runner_fn is not None:
            exe = str(Path.home() / ".local" / "bin" / "agy.real")
        else:
            raise FileNotFoundError("agy.real binary not found (expected ~/.local/bin/agy.real)")

    cmd = build_agy_command(
        exe,
        prompt=prompt,
        model=resolved_model,
        effort=resolved_effort,
        visible_reasoning=visible_reasoning,
        timeout_s=eff_timeout,
        system_prompt=system_prompt,
    )
    env = build_agy_subprocess_env()
    runner = runner_fn or _default_subprocess_runner

    t0 = time.perf_counter()
    err_tail = ""
    try:
        rc, out_lines, err_tail = runner(cmd, env=env, timeout_s=float(eff_timeout) + 15.0)
    except subprocess.TimeoutExpired:
        rc = -1
        out_lines = []
        err_tail = f"agy.real exceeded {eff_timeout}s timeout"
    wall_s = round(time.perf_counter() - t0, 4)

    parsed = parse_agy_stream_lines(out_lines, visible_reasoning=visible_reasoning)
    if parsed["duration_seconds"] <= 0.0:
        parsed["duration_seconds"] = wall_s

    ok = rc == 0 and parsed["status"] in ("SUCCESS", "UNKNOWN") and bool(parsed["response"])
    action = "THINK_CAPTURED" if ok else ("TIMEOUT" if rc == -1 else "CLI_ERROR")
    h_state = "C0_READY" if ok else "C1_ESCALATED"
    iid = str(item_id or f"AGY-{datetime.now(timezone.utc).strftime('%H%M%S')}")

    correct: bool | None = None
    if gold is not None and str(gold).strip():
        g_norm = _normalize_answer_key(gold)
        p_norm = _normalize_answer_key(parsed["pred"])
        correct = bool(g_norm and (p_norm == g_norm or g_norm in p_norm.split()))

    record: dict[str, Any] = {
        "contract": AGY_TELEMETRY_CONTRACT,
        "phase": "AGY_THINKING_TURN",
        "stream": "both",
        "model": f"agy/{resolved_model}",
        "agy_model": resolved_model,
        "family": family,
        "effort": resolved_effort,
        "item_id": iid,
        "prompt": str(prompt),
        "pred": parsed["pred"],
        "response": parsed["response"],
        "reasoning_steps": parsed["reasoning_steps"],
        "reasoning_step_count": len(parsed["reasoning_steps"]),
        "structured_reasoning": parsed["structured_reasoning"],
        "epistemic_uncertainty": parsed["epistemic_uncertainty"],
        "thinking_tokens": parsed["thinking_tokens"],
        "output_tokens": parsed["output_tokens"],
        "input_tokens": parsed["input_tokens"],
        "cache_read_tokens": parsed["cache_read_tokens"],
        "total_tokens": parsed["total_tokens"],
        "thinking_ratio": parsed["thinking_ratio"],
        "duration_s": parsed["duration_seconds"],
        "wall_s": wall_s,
        "latency_ms": round(wall_s * 1000.0, 1),
        "tokens_per_second": parsed["tokens_per_second"],
        "agy_conversation_id": parsed["conversation_id"],
        "returncode": rc,
        "status": parsed["status"],
        "error": err_tail if not ok else "",
        "logprobs_available": False,
        "hidden_cot_text_exposed": False,
        "gamma_id_weights": 0,
        "action": action,
        "halbwachs_state": h_state,
        "constitutional_invariants": dict(CONSTITUTIONAL_INVARIANTS),
        "message": (
            f"agy.real {resolved_model} [effort={resolved_effort}]: "
            f"thinking={parsed['thinking_tokens']} tok, out={parsed['output_tokens']} tok, "
            f"steps={len(parsed['reasoning_steps'])}, pred={parsed['pred'][:48]} ({wall_s:.2f}s)"
        ),
    }
    if gold is not None:
        record["gold"] = str(gold)
    if correct is not None:
        record["correct"] = correct
    record["receipt_sha384"] = canonical_sha384(record)

    if session is not None:
        stored = session.append(record)
        record["seq"] = stored.get("seq")
        record["event_sha384"] = stored.get("event_sha384")
    return record


def _check_monotonic_nondecreasing(vals: Sequence[int]) -> bool:
    if len(vals) <= 1:
        return True
    return all(vals[i] <= vals[i + 1] for i in range(len(vals) - 1))


def run_agy_effort_sweep(
    prompt: str,
    *,
    family_or_model: str = DEFAULT_AGY_FAMILY,
    efforts: Sequence[str] = DEFAULT_EFFORT_LADDER,
    visible_reasoning: bool = True,
    system_prompt: str = "",
    item_id: str | None = None,
    gold: str | None = None,
    session: CausticSession | None = None,
    agy_bin: str | Path | None = None,
    timeout_s: int | None = None,
    runner_fn: Callable[..., tuple[int, list[str], str]] | None = None,
) -> dict[str, Any]:
    """Sweep one `agy.real` model family across reasoning effort tiers on the same prompt."""
    fam = infer_agy_family(family_or_model)
    iid = str(item_id or f"AGY-SWEEP-{datetime.now(timezone.utc).strftime('%H%M%S')}")
    turns: list[dict[str, Any]] = []
    for eff in efforts:
        resolved_model, resolved_eff, _f = resolve_agy_model_and_effort(fam, eff)
        turn = run_agy_turn(
            prompt,
            model=resolved_model,
            effort=resolved_eff,
            visible_reasoning=visible_reasoning,
            system_prompt=system_prompt,
            item_id=iid,
            gold=gold,
            session=session,
            agy_bin=agy_bin,
            timeout_s=timeout_s,
            runner_fn=runner_fn,
        )
        turns.append(turn)

    valid_turns = [t for t in turns if t.get("action") == "THINK_CAPTURED" and str(t.get("pred") or "") not in ("", "<empty>")]
    errored_efforts = [t["effort"] for t in turns if t not in valid_turns]
    think_seq = [int(t["thinking_tokens"]) for t in valid_turns]
    ans_keys = [_normalize_answer_key(t["pred"]) for t in valid_turns]
    unique_ans = sorted({k for k in ans_keys if k})
    flipped = len(unique_ans) > 1
    monotonic = _check_monotonic_nondecreasing(think_seq)
    delta_tok = (think_seq[-1] - think_seq[0]) if len(think_seq) >= 2 else 0
    elasticity = (
        compute_effort_elasticity_log_ratio(think_seq[0], think_seq[-1])
        if len(think_seq) >= 2
        else 0.0
    )
    best_pred = valid_turns[-1]["pred"] if valid_turns else "<empty>"

    summary: dict[str, Any] = {
        "contract": AGY_TELEMETRY_CONTRACT,
        "phase": "AGY_EFFORT_SWEEP",
        "stream": "both",
        "model": f"agy/{fam}",
        "family": fam,
        "item_id": iid,
        "prompt": str(prompt),
        "efforts": list(efforts),
        "models_tested": [t["agy_model"] for t in turns],
        "valid_turn_count": len(valid_turns),
        "errored_efforts": errored_efforts,
        "thinking_tokens_by_effort": {t["effort"]: int(t["thinking_tokens"]) for t in turns},
        "thinking_tokens_delta": delta_tok,
        "effort_elasticity_log_ratio": elasticity,
        "thinking_tokens_monotonic": monotonic,
        "preds_by_effort": {t["effort"]: t["pred"] for t in turns},
        "pred": best_pred,
        "answer_flipped": flipped,
        "stable_across_effort": not flipped and bool(unique_ans),
        "logprobs_available": False,
        "hidden_cot_text_exposed": False,
        "gamma_id_weights": 0,
        "action": (
            "EFFORT_FLIP"
            if flipped
            else ("EFFORT_ERROR" if not valid_turns else "EFFORT_STABLE")
        ),
        "halbwachs_state": "C1_ESCALATED" if (flipped or errored_efforts) else "C0_READY",
        "turns": turns,
        "constitutional_invariants": dict(CONSTITUTIONAL_INVARIANTS),
        "message": (
            f"agy.real effort sweep ({fam}: {'->'.join(efforts)}): "
            f"thinking={think_seq}, delta={delta_tok:+d} tok, "
            f"monotonic={monotonic}, {'FLIP' if flipped else ('ERROR' if not valid_turns else 'STABLE')}"
            + (f" (errored={errored_efforts})" if errored_efforts else "")
        ),
    }
    if gold is not None:
        summary["gold"] = str(gold)
    summary["receipt_sha384"] = canonical_sha384(summary)
    if session is not None:
        ev_body = {k: v for k, v in summary.items() if k != "turns"}
        ev_body["turn_count"] = len(turns)
        stored = session.append(ev_body)
        summary["seq"] = stored.get("seq")
        summary["event_sha384"] = stored.get("event_sha384")
    return summary


def run_agy_matrix_sweep(
    prompt: str,
    *,
    families: Sequence[str] = ("carbon", "neon", "claude-sonnet"),
    efforts: Sequence[str] = DEFAULT_EFFORT_LADDER,
    family_efforts: Mapping[str, Sequence[str]] | None = None,
    visible_reasoning: bool = True,
    system_prompt: str = "",
    item_id: str | None = None,
    gold: str | None = None,
    session: CausticSession | None = None,
    agy_bin: str | Path | None = None,
    timeout_s: int | None = None,
    runner_fn: Callable[..., tuple[int, list[str], str]] | None = None,
) -> dict[str, Any]:
    """Sweep a 2D `models x levels` matrix across hosted families on the exact same prompt."""
    iid = str(item_id or f"AGY-MATRIX-{datetime.now(timezone.utc).strftime('%H%M%S')}")
    per_family: dict[str, dict[str, Any]] = {}
    all_turns: list[dict[str, Any]] = []

    for fam in families:
        f_effs = list(family_efforts.get(fam, efforts)) if family_efforts else list(efforts)
        sweep = run_agy_effort_sweep(
            prompt,
            family_or_model=fam,
            efforts=f_effs,
            visible_reasoning=visible_reasoning,
            system_prompt=system_prompt,
            item_id=iid,
            gold=gold,
            session=session,
            agy_bin=agy_bin,
            timeout_s=timeout_s,
            runner_fn=runner_fn,
        )
        per_family[fam] = {
            "efforts": f_effs,
            "models_tested": sweep["models_tested"],
            "valid_turn_count": sweep["valid_turn_count"],
            "errored_efforts": sweep["errored_efforts"],
            "thinking_tokens_by_effort": sweep["thinking_tokens_by_effort"],
            "thinking_tokens_delta": sweep["thinking_tokens_delta"],
            "effort_elasticity_log_ratio": sweep["effort_elasticity_log_ratio"],
            "thinking_tokens_monotonic": sweep["thinking_tokens_monotonic"],
            "preds_by_effort": sweep["preds_by_effort"],
            "final_pred": sweep["pred"],
            "answer_flipped": sweep["answer_flipped"],
        }
        all_turns.extend(sweep["turns"])

    # Cross-family answer discordance computed strictly across valid non-empty families
    fam_names = list(per_family.keys())
    valid_families = [f for f in fam_names if per_family[f]["valid_turn_count"] > 0]
    errored_families = [f for f in fam_names if f not in valid_families]
    pair_disagreements = 0
    pair_total = 0
    for i, fa in enumerate(valid_families):
        ka = _normalize_answer_key(per_family[fa]["final_pred"])
        for fb in valid_families[i + 1 :]:
            kb = _normalize_answer_key(per_family[fb]["final_pred"])
            pair_total += 1
            if ka != kb:
                pair_disagreements += 1
    discordance_rate = round(pair_disagreements / pair_total, 4) if pair_total else 0.0
    any_flip = any(v["answer_flipped"] for v in per_family.values())
    discordant = discordance_rate > 0.0

    matrix: dict[str, Any] = {
        "contract": AGY_TELEMETRY_CONTRACT,
        "phase": "AGY_EFFORT_SWEEP",
        "stream": "both",
        "model": ",".join(f"agy/{f}" for f in fam_names),
        "matrix_mode": True,
        "families": fam_names,
        "valid_families": valid_families,
        "errored_families": errored_families,
        "item_id": iid,
        "prompt": str(prompt),
        "turn_count": len(all_turns),
        "per_family": per_family,
        "cross_family_pairs": pair_total,
        "cross_family_disagreements": pair_disagreements,
        "cross_family_discordance_rate": discordance_rate,
        "any_within_family_flip": any_flip,
        "logprobs_available": False,
        "hidden_cot_text_exposed": False,
        "gamma_id_weights": 0,
        "action": "MATRIX_DISCORDANT" if discordant else ("EFFORT_FLIP" if any_flip else "MATRIX_CONSENSUS"),
        "halbwachs_state": "C1_ESCALATED" if (discordant or any_flip or errored_families) else "C0_READY",
        "pred": per_family[valid_families[0]]["final_pred"] if valid_families else "",
        "constitutional_invariants": dict(CONSTITUTIONAL_INVARIANTS),
        "message": (
            f"agy.real 2D matrix ({', '.join(valid_families)} valid"
            + (f"; {', '.join(errored_families)} errored" if errored_families else "")
            + f", {len(all_turns)} turns): cross-family discordance={pair_disagreements}/{pair_total} "
            f"({discordance_rate:.0%}), within-family flips={'YES' if any_flip else 'NO'}"
        ),
    }
    if gold is not None:
        matrix["gold"] = str(gold)
    matrix["receipt_sha384"] = canonical_sha384(matrix)
    if session is not None:
        stored = session.append(matrix)
        matrix["seq"] = stored.get("seq")
        matrix["event_sha384"] = stored.get("event_sha384")
    return matrix


def run_agy_with_local_peer(
    prompt: str,
    *,
    agy_result: Mapping[str, Any] | None = None,
    model: str = DEFAULT_AGY_MODEL,
    effort: str = DEFAULT_AGY_EFFORT,
    visible_reasoning: bool = True,
    peer_model: str = "ollama/gemma4:e4b",
    tau: float = DEFAULT_TAU,
    ollama_base: str = DEFAULT_OLLAMA_BASE,
    item_id: str | None = None,
    gold: str | None = None,
    session: CausticSession | None = None,
    agy_bin: str | Path | None = None,
    timeout_s: int | None = None,
    runner_fn: Callable[..., tuple[int, list[str], str]] | None = None,
    peer_probe_fn: Callable[..., dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Pair a hosted `agy.real` result with a local white-box Ollama reference peer (Entry 015 P15.3)."""
    iid = str(
        item_id
        or (agy_result.get("item_id") if isinstance(agy_result, Mapping) else None)
        or f"AGY-PEER-{datetime.now(timezone.utc).strftime('%H%M%S')}"
    )
    hosted = (
        dict(agy_result)
        if agy_result is not None
        else run_agy_turn(
            prompt,
            model=model,
            effort=effort,
            visible_reasoning=visible_reasoning,
            item_id=iid,
            gold=gold,
            session=session,
            agy_bin=agy_bin,
            timeout_s=timeout_s,
            runner_fn=runner_fn,
        )
    )

    raw_peer = peer_model.split("/", 1)[1] if str(peer_model).startswith("ollama/") else str(peer_model)
    probe_fn = peer_probe_fn or probe_response_simplex_ollama
    peer_sp = probe_fn(raw_peer, str(prompt), tau=float(tau), ollama_base=ollama_base)

    peer_top = str(peer_sp.get("top_token") or "")
    peer_a_tau = int(peer_sp.get("a_tau") or 0)
    peer_phi4 = float(peer_sp.get("phi4") or 0.0)
    peer_h = float(peer_sp.get("h_nats") or 0.0)
    peer_simplex = dict(peer_sp.get("simplex") or {})

    hosted_key = _normalize_answer_key(str(hosted.get("pred") or ""))
    peer_key = _normalize_answer_key(peer_top)
    peer_agrees = bool(
        hosted_key and peer_key and (
            hosted_key == peer_key
            or hosted_key.startswith(peer_key)
            or peer_key.startswith(hosted_key)
        )
    )

    if session is not None:
        session.append({
            "phase": "LIVE_PROBE_PINK",
            "stream": "pink",
            "model": f"ollama/{raw_peer}",
            "item_id": iid,
            "prompt": str(prompt),
            "pred": peer_top,
            "a_tau": peer_a_tau,
            "phi4": peer_phi4,
            "phi_4": peer_phi4,
            "h_nats": peer_h,
            "tau": float(tau),
            "simplex": peer_simplex,
            "paired_hosted_model": hosted.get("model"),
            "paired_blue": True,
            "message": f"Local white-box peer ollama/{raw_peer} on {iid}: top={peer_top}, A_tau={peer_a_tau}, Phi_4={peer_phi4:.3f}",
        })
        session.append({
            "phase": "ZOE_OBSERVE",
            "stream": "blue",
            "model": f"ollama/{raw_peer}",
            "item_id": iid,
            "prompt": str(prompt),
            "pred": peer_top,
            "a_tau": peer_a_tau,
            "phi4": peer_phi4,
            "phi_4": peer_phi4,
            "h_nats": peer_h,
            "tau": float(tau),
            "simplex": peer_simplex,
            "paired_hosted_model": hosted.get("model"),
            "paired_hosted_pred": hosted.get("pred"),
            "peer_agrees": peer_agrees,
            "action": "CROSS_BOUNDARY_AGREE" if peer_agrees else "CROSS_BOUNDARY_DISCORDANT",
            "halbwachs_state": "C0_READY" if (peer_agrees and peer_a_tau == 1) else "C1_ESCALATED",
            "message": (
                f"Cross-boundary peer ollama/{raw_peer} vs {hosted.get('model')} on {iid}: "
                f"peer={peer_top} (A_tau={peer_a_tau}, Phi_4={peer_phi4:.3f}) vs hosted={str(hosted.get('pred',''))[:32]} "
                f"[{'AGREE' if peer_agrees else 'DISCORDANT'}]"
            ),
        })

    paired: dict[str, Any] = {
        "contract": AGY_TELEMETRY_CONTRACT,
        "item_id": iid,
        "hosted": hosted,
        "local_peer": {
            "model": f"ollama/{raw_peer}",
            "top_token": peer_top,
            "a_tau": peer_a_tau,
            "phi4": peer_phi4,
            "h_nats": peer_h,
            "simplex": peer_simplex,
            "logprobs_available": True,
        },
        "peer_agrees": peer_agrees,
        "cross_boundary_discordant": not peer_agrees,
        "constitutional_invariants": dict(CONSTITUTIONAL_INVARIANTS),
    }
    paired["receipt_sha384"] = canonical_sha384(paired)
    return paired
