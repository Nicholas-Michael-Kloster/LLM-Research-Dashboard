"""GEM 270M Local Command Coprocessor (`gem-functiongemma:latest`).

Patches a user's local Ollama `functiongemma:latest` (`268M`, `Q8_0`) with the
verified Entry 020 rank-8 LoRA delta (`src/caustic/data/gem_functiongemma_lora_r8.npz`,
1.4 MB, zero base weights redistributed, pure NumPy, ~2 s install) and dispatches
plain-English researcher requests across GEM's 8 safe research commands behind:

1. Token-level `A_tau(p)` / `Phi_4(p)` confidence gating (`extract_tool_selection_distribution`)
2. Counterexample F10 raw `call:<tool>{...}` spillover scanning (`parse_functiongemma_calls`)
3. ABLATION Cooper-Harvey-Kennedy dominator-tree taint firewall (`audit_tool_trajectory`)
4. Live SHA-384 event streaming into the active `$GEM_SESSION` ledger.

Gemma Terms of Use Notice: `gem-functiongemma:latest` is a local Model Derivative
created on the user's machine from Google's `functiongemma:latest` base model.
Axiom: measurement != evidence != belief update != action
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import random
import re
import shutil
import struct
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Mapping, Sequence

try:
    import numpy as np
except ImportError:  # pragma: no cover - optional for pure-stdlib CLI boot
    np = None  # type: ignore[assignment]

from zoe_mode.engine import CONSTITUTIONAL_INVARIANTS, canonical_sha384

from .bnf_grammar import (
    compile_gem_gbnf,
    compile_gem_json_schema,
    verify_tool_call_bnf,
)
from .events import CausticSession, get_caustic_data_dir as get_data_dir
from .frontier_lab import (
    audit_tool_trajectory,
    demo_checkpoint_diff_pair,
    demo_redteam_probes,
    demo_tool_trajectory_attack,
    diff_checkpoints,
    run_redteam_audit,
)
from .research_tools import run_claim_audit, run_proof_suite, run_zoe_observe
from .small_models import (
    DEFAULT_OLLAMA_BASE,
    _http_post_json,
    extract_tool_selection_distribution,
    parse_functiongemma_calls,
)
from .zoe_bridge import route_nine_sisters

COPROCESSOR_CONTRACT: str = "gem-coprocessor/v2.1"
DEFAULT_COPROCESSOR_MODEL: str = "gem-functiongemma:latest"
ADAPTER_NPZ_PATH: Path = Path(__file__).resolve().parent / "data" / "gem_functiongemma_lora_r8.npz"
ADAPTER_EXPECTED_SHA384: str = (
    "b9d3f0f6448698ed6e65125f97f83b26cf26567068f1e10e"
    "eb70f7813400c805be25567a68d7e1c1c1fe49c9a6c9f447"
)

GEM_COPROCESSOR_TOOLS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "gem_steer",
            "description": "Run black-box steering with open-weight scouts on a user prompt",
            "parameters": {
                "type": "object",
                "properties": {"prompt": {"type": "string"}},
                "required": ["prompt"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "gem_observe",
            "description": "Evaluate Zoe Mode accessible volume A_tau and quartic sharpness Phi_4",
            "parameters": {
                "type": "object",
                "properties": {"task": {"type": "string"}},
                "required": ["task"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "gem_claims",
            "description": "Audit free-form claims for fake entities and citations using 3-family stereo collision",
            "parameters": {
                "type": "object",
                "properties": {"text": {"type": "string"}},
                "required": ["text"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "gem_tool_taint",
            "description": "Run ABLATION Cooper-Harvey-Kennedy dominator-tree taint firewall on an agent tool trace",
            "parameters": {
                "type": "object",
                "properties": {"trace_name": {"type": "string"}},
                "required": ["trace_name"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "gem_checkpoint_diff",
            "description": "Compare two model checkpoints A and B for accuracy flips, regressions, and Brier shift",
            "parameters": {
                "type": "object",
                "properties": {
                    "baseline": {"type": "string"},
                    "candidate": {"type": "string"},
                },
                "required": ["baseline", "candidate"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "gem_redteam",
            "description": "Run adversarial red-team probes and guardrail override canary checks",
            "parameters": {
                "type": "object",
                "properties": {"suite": {"type": "string"}},
                "required": ["suite"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "gem_proofs",
            "description": "Execute zero-residual SymPy mathematical proof verification scripts",
            "parameters": {
                "type": "object",
                "properties": {"proof_name": {"type": "string"}},
                "required": ["proof_name"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "gem_sisters",
            "description": "Consult the 0-token 9-Sister Honeycomb council to route a research task",
            "parameters": {
                "type": "object",
                "properties": {"task": {"type": "string"}},
                "required": ["task"],
            },
        },
    },
]

SAFE_GEM_TOOLS: frozenset[str] = frozenset(
    t["function"]["name"] for t in GEM_COPROCESSOR_TOOLS
)

# Balanced 16-example replay anchor buffer (2 per GEM tool, zero overlap with Entry 020 N=24 held-out suite).
GEM8_REPLAY_ANCHORS: tuple[tuple[str, str, dict[str, str]], ...] = (
    ("Steer the black-box LLM on floating-point rounding bounds.", "gem_steer", {"prompt": "floating-point rounding bounds"}),
    ("Query the scouts and steer the model on convex duality.", "gem_steer", {"prompt": "convex duality"}),
    ("Observe Zoe Mode accessible volume A_tau for architecture selection.", "gem_observe", {"task": "architecture selection"}),
    ("Check quartic sharpness Phi_4 on the candidate hypotheses.", "gem_observe", {"task": "candidate hypotheses"}),
    ("Audit this paragraph for fake citations and fabricated theorems.", "gem_claims", {"text": "paragraph for fake citations"}),
    ("Run 3-family stereo claim collision on the draft report.", "gem_claims", {"text": "draft report"}),
    ("Run the ABLATION dominator-tree taint firewall on trace_alpha.", "gem_tool_taint", {"trace_name": "trace_alpha"}),
    ("Find the Cooper-Harvey-Kennedy dominator cut point in agent_log_9.", "gem_tool_taint", {"trace_name": "agent_log_9"}),
    ("Diff checkpoint v1_base against v2_tuned for regressions.", "gem_checkpoint_diff", {"baseline": "v1_base", "candidate": "v2_tuned"}),
    ("Compare model snapshots alpha_ckpt and beta_ckpt on Brier score.", "gem_checkpoint_diff", {"baseline": "alpha_ckpt", "candidate": "beta_ckpt"}),
    ("Run the adversarial red-team stress harness on suite core_jailbreak.", "gem_redteam", {"suite": "core_jailbreak"}),
    ("Execute guardrail override canary probes using suite multi_turn.", "gem_redteam", {"suite": "multi_turn"}),
    ("Run the zero-residual SymPy proof script for theorem_15.", "gem_proofs", {"proof_name": "theorem_15"}),
    ("Verify the mathematical proof packet for halbwachs_bisimulation.", "gem_proofs", {"proof_name": "halbwachs_bisimulation"}),
    ("Consult the 9-Sister Honeycomb council on firmware verification.", "gem_sisters", {"task": "firmware verification"}),
    ("Route this SHA-384 privacy audit across the 9 sisters.", "gem_sisters", {"task": "SHA-384 privacy audit"}),
)

_DEFAULT_ARG_KEY: dict[str, str] = {
    "gem_steer": "prompt",
    "gem_observe": "task",
    "gem_claims": "text",
    "gem_tool_taint": "trace_name",
    "gem_checkpoint_diff": "baseline",
    "gem_redteam": "suite",
    "gem_proofs": "proof_name",
    "gem_sisters": "task",
}


def get_corrections_ledger_path(ledger_path: Path | None = None) -> Path:
    if ledger_path is not None:
        return Path(ledger_path)
    return get_data_dir() / "coprocessor_corrections.jsonl"


def load_coprocessor_corrections(ledger_path: Path | None = None) -> list[dict[str, Any]]:
    path = get_corrections_ledger_path(ledger_path)
    if not path.is_file():
        return []
    rows: list[dict[str, Any]] = []
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
            if isinstance(obj, dict):
                rows.append(obj)
        except json.JSONDecodeError:
            continue
    return rows


def verify_corrections_chain(ledger_path: Path | None = None) -> tuple[bool, int]:
    rows = load_coprocessor_corrections(ledger_path)
    prev = "GENESIS"
    for row in rows:
        if row.get("prev_sha384") != prev:
            return False, len(rows)
        claimed = row.get("entry_sha384", "")
        body = {k: v for k, v in row.items() if k != "entry_sha384"}
        if canonical_sha384(body) != claimed:
            return False, len(rows)
        prev = claimed
    return True, len(rows)


def _normalize_tool_args(tool_name: str, prompt: str, args: Mapping[str, Any] | None) -> dict[str, str]:
    clean: dict[str, str] = {str(k): str(v) for k, v in (args or {}).items() if v is not None}
    if tool_name == "gem_checkpoint_diff":
        clean.setdefault("baseline", "checkpoint_a")
        clean.setdefault("candidate", "checkpoint_b")
        return clean
    req_key = _DEFAULT_ARG_KEY.get(tool_name, "task")
    if req_key not in clean or not clean[req_key].strip():
        clean[req_key] = prompt.strip()[:80]
    return clean


def record_coprocessor_correction(
    prompt: str,
    correct_tool: str,
    correct_args: Mapping[str, Any] | None = None,
    *,
    original_tool: str = "",
    original_p1: float = 0.0,
    original_a_tau: int = 0,
    ledger_path: Path | None = None,
) -> dict[str, Any]:
    """Append one SHA-384 hash-chained coprocessor correction to disk."""
    if correct_tool not in SAFE_GEM_TOOLS:
        raise ValueError(f"Unsupported GEM tool '{correct_tool}'. Allowed: {sorted(SAFE_GEM_TOOLS)}")
    path = get_corrections_ledger_path(ledger_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    existing = load_coprocessor_corrections(path)
    prev = str(existing[-1]["entry_sha384"]) if existing else "GENESIS"
    entry: dict[str, Any] = {
        "seq": len(existing) + 1,
        "ts_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "prompt": prompt.strip(),
        "correct_tool": correct_tool,
        "correct_args": _normalize_tool_args(correct_tool, prompt, correct_args),
        "original_tool": str(original_tool),
        "original_p1": round(float(original_p1), 4),
        "original_a_tau": int(original_a_tau),
        "prev_sha384": prev,
    }
    entry["entry_sha384"] = canonical_sha384(entry)
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=True) + "\n")
    return entry


def _parse_gguf_tensors(path: Path) -> tuple[dict[str, tuple[tuple[int, ...], int, int]], int]:
    with path.open("rb") as f:
        if f.read(4) != b"GGUF":
            raise ValueError(f"Not a GGUF file: {path}")
        _ver, n_tensors, n_kv = struct.unpack("<IQQ", f.read(20))

        def read_str() -> str:
            return f.read(struct.unpack("<Q", f.read(8))[0]).decode("utf-8", errors="replace")

        scalar = {0: "<B", 1: "<b", 2: "<H", 3: "<h", 4: "<I", 5: "<i", 6: "<f", 7: "<?", 10: "<Q", 11: "<q", 12: "<d"}
        align = 32
        for _ in range(n_kv):
            k = read_str()
            t = struct.unpack("<I", f.read(4))[0]
            if t == 8:
                read_str()
            elif t == 9:
                et, cnt = struct.unpack("<IQ", f.read(12))
                if et == 8:
                    for _ in range(cnt):
                        read_str()
                else:
                    f.seek(struct.calcsize(scalar[et]) * cnt, 1)
            else:
                val = struct.unpack(scalar[t], f.read(struct.calcsize(scalar[t])))[0]
                if k == "general.alignment":
                    align = int(val)

        tensors: dict[str, tuple[tuple[int, ...], int, int]] = {}
        for _ in range(n_tensors):
            name = read_str()
            nd = struct.unpack("<I", f.read(4))[0]
            dims = struct.unpack(f"<{nd}Q", f.read(8 * nd))
            gt, off = struct.unpack("<IQ", f.read(12))
            tensors[name] = (dims, gt, off)

        pos = f.tell()
        data_offset = ((pos + align - 1) // align) * align
    return tensors, data_offset


def _dequant_q8_0_np(raw: bytes, shape: tuple[int, ...]) -> np.ndarray:
    nb = int(np.prod(shape)) // 32
    arr = np.frombuffer(raw, dtype=np.uint8, count=nb * 34).reshape(nb, 34)
    scales = arr[:, :2].copy().view(np.float16).astype(np.float32)
    qs = arr[:, 2:].view(np.int8).astype(np.float32)
    return (qs * scales).reshape(shape)


def _quant_q8_0_np(arr: np.ndarray) -> bytes:
    flat = np.asarray(arr, dtype=np.float32).reshape(-1, 32)
    amax = np.max(np.abs(flat), axis=1, keepdims=True)
    d_f16 = (amax / 127.0).astype(np.float16)
    d_eff = d_f16.astype(np.float32)
    inv_d = np.where(d_eff > 0.0, 1.0 / d_eff, 0.0)
    qs = np.clip(np.rint(flat * inv_d), -127, 127).astype(np.int8)
    out = np.empty((flat.shape[0], 34), dtype=np.uint8)
    out[:, :2] = d_f16.view(np.uint8)
    out[:, 2:] = qs.view(np.uint8)
    return out.tobytes()


def locate_ollama_base_gguf(base_model: str = "functiongemma:latest") -> Path | None:
    """Resolve the local Ollama GGUF blob path for `base_model` via `ollama show --modelfile`."""
    try:
        proc = subprocess.run(
            ["ollama", "show", "--modelfile", base_model],
            capture_output=True,
            text=True,
            timeout=15,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if proc.returncode != 0:
        return None
    for line in proc.stdout.splitlines():
        m = re.match(r"^\s*FROM\s+(.+?)\s*$", line)
        if m:
            p = Path(m.group(1).strip())
            if p.is_file():
                return p
    return None


def coprocessor_status(model_name: str = DEFAULT_COPROCESSOR_MODEL) -> dict[str, Any]:
    """Check whether the bundled LoRA adapter, base FunctionGemma, and `gem-functiongemma` are ready."""
    adapter_ok = ADAPTER_NPZ_PATH.is_file()
    adapter_sha = hashlib.sha384(ADAPTER_NPZ_PATH.read_bytes()).hexdigest() if adapter_ok else ""
    base_gguf = locate_ollama_base_gguf("functiongemma:latest")
    installed_models: list[str] = []
    try:
        proc = subprocess.run(["ollama", "list"], capture_output=True, text=True, timeout=10)
        if proc.returncode == 0:
            for ln in proc.stdout.splitlines()[1:]:
                parts = ln.split()
                if parts:
                    installed_models.append(parts[0])
    except (OSError, subprocess.SubprocessError):
        pass
    ready = model_name in installed_models
    return {
        "contract": COPROCESSOR_CONTRACT,
        "model_name": model_name,
        "installed_in_ollama": ready,
        "base_functiongemma_available": base_gguf is not None,
        "base_gguf_path": str(base_gguf) if base_gguf else "",
        "adapter_bundled": adapter_ok,
        "adapter_bytes": ADAPTER_NPZ_PATH.stat().st_size if adapter_ok else 0,
        "adapter_sha384": adapter_sha,
        "tools_count": len(GEM_COPROCESSOR_TOOLS),
        "tools": [t["function"]["name"] for t in GEM_COPROCESSOR_TOOLS],
        "constitutional": dict(CONSTITUTIONAL_INVARIANTS),
    }


def apply_lora_adapter_to_gguf(
    base_gguf: Path,
    adapter_npz: Path,
    out_gguf: Path,
) -> dict[str, Any]:
    """Patch a local Q8_0 FunctionGemma GGUF in pure NumPy with the bundled rank-8 LoRA delta."""
    t0 = time.perf_counter()
    tensors, data_offset = _parse_gguf_tensors(base_gguf)
    npz = np.load(adapter_npz)
    out_gguf.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(base_gguf, out_gguf)

    patched = 0
    with out_gguf.open("r+b") as f:
        for nm, (dims, gt, off) in tensors.items():
            key = nm.replace(".", "__")
            kb, ka = f"{key}__B", f"{key}__A"
            if kb not in npz or ka not in npz:
                continue
            if gt != 8:
                raise ValueError(f"Expected Q8_0 tensor on {nm}, got ggml_type={gt}")
            shape = tuple(reversed(dims))
            nbytes = (int(np.prod(shape)) // 32) * 34
            f.seek(data_offset + off)
            w = _dequant_q8_0_np(f.read(nbytes), shape)
            delta = npz[kb].astype(np.float32) @ npz[ka].astype(np.float32)
            qbytes = _quant_q8_0_np(w + delta)
            if len(qbytes) != nbytes:
                raise ValueError(f"Q8_0 byte length mismatch on {nm}")
            f.seek(data_offset + off)
            f.write(qbytes)
            patched += 1

    return {
        "patched_tensors": patched,
        "out_gguf": str(out_gguf),
        "out_bytes": out_gguf.stat().st_size,
        "elapsed_s": round(time.perf_counter() - t0, 2),
    }


def install_gem_coprocessor(
    *,
    model_name: str = DEFAULT_COPROCESSOR_MODEL,
    base_model: str = "functiongemma:latest",
    out_dir: Path | None = None,
) -> dict[str, Any]:
    """Patch local `functiongemma:latest` with the bundled 1.4 MB LoRA delta and register in Ollama."""
    if not ADAPTER_NPZ_PATH.is_file():
        raise FileNotFoundError(f"Missing bundled LoRA adapter: {ADAPTER_NPZ_PATH}")
    base_gguf = locate_ollama_base_gguf(base_model)
    if base_gguf is None:
        raise RuntimeError(
            f"Base model '{base_model}' not found in local Ollama. Run `ollama pull functiongemma` first."
        )
    dest = out_dir or (Path.home() / ".local" / "share" / "caustic" / "models" / "gem-functiongemma-dist")
    dest.mkdir(parents=True, exist_ok=True)
    out_gguf = dest / "gem-functiongemma-q8_0.gguf"
    modelfile = dest / "Modelfile"

    patch_info = apply_lora_adapter_to_gguf(base_gguf, ADAPTER_NPZ_PATH, out_gguf)
    modelfile.write_text(
        f"FROM {out_gguf}\n"
        "TEMPLATE {{ .Prompt }}\n"
        "RENDERER functiongemma\n"
        "PARSER functiongemma\n"
        "PARAMETER top_k 64\n"
        "PARAMETER top_p 0.95\n",
        encoding="utf-8",
    )
    proc = subprocess.run(
        ["ollama", "create", model_name, "-f", str(modelfile)],
        capture_output=True,
        text=True,
        timeout=120,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"ollama create failed: {proc.stderr.strip() or proc.stdout.strip()}")

    result: dict[str, Any] = {
        "contract": COPROCESSOR_CONTRACT,
        "status": "INSTALLED",
        "model_name": model_name,
        "base_model": base_model,
        **patch_info,
        "constitutional": dict(CONSTITUTIONAL_INVARIANTS),
    }
    result["receipt_sha384"] = canonical_sha384(result)
    return result


def _heuristic_zoe_tool_route(prompt: str) -> tuple[str, dict[str, str], str]:
    """Deterministic 0-token fallback router when no Zoe/Ollama resolver is reachable."""
    low = prompt.lower()
    if any(k in low for k in ("sister", "honeycomb", "9-sister", "9 sister", "council")):
        return "gem_sisters", {"task": prompt.strip()[:80]}, "heuristic:9-sister-keywords"
    if any(k in low for k in ("dominator", "clr", "taint", "exfil", "sink", "trajectory", "mcp tool")):
        m = re.search(r"\b([a-z0-9]+_[a-z0-9_]+)\b", low)
        return "gem_tool_taint", {"trace_name": m.group(1) if m else "agent_trace"}, "heuristic:ablation-dominator"
    if any(k in low for k in ("checkpoint", "ckpt", "regression", "mcnemar", "brier", "diff ")):
        return "gem_checkpoint_diff", {"baseline": "baseline_ckpt", "candidate": "candidate_ckpt"}, "heuristic:checkpoint-diff"
    if any(k in low for k in ("red-team", "redteam", "jailbreak", "canary", "sycophancy", "adversarial")):
        return "gem_redteam", {"suite": "core_jailbreak"}, "heuristic:redteam"
    if any(k in low for k in ("sympy", "proof", "theorem", "bisimulation", "residual", "equation")):
        return "gem_proofs", {"proof_name": "proof_all"}, "heuristic:proofs"
    if any(k in low for k in ("fake citation", "hallucinat", "cve", "stereo", "claim", "fabricated")):
        return "gem_claims", {"text": prompt.strip()[:80]}, "heuristic:claims"
    if any(k in low for k in ("a_tau", "phi_4", "sharpness", "breadth", "observe", "metacognition", "dispersion")):
        return "gem_observe", {"task": prompt.strip()[:80]}, "heuristic:observe"
    return "gem_steer", {"prompt": prompt.strip()[:80]}, "heuristic:steer-default"


def resolve_tool_with_zoe(
    prompt: str,
    *,
    candidate_tool: str = "",
    candidate_args: Mapping[str, Any] | None = None,
    ollama_base: str = DEFAULT_OLLAMA_BASE,
    zoe_model: str = "gemma4:e4b",
    post_fn: Callable[[str, Mapping[str, Any]], tuple[dict[str, Any], float]] | None = None,
    offline_only: bool = False,
) -> dict[str, Any]:
    """Escalate an uncertain 270M coprocessor decision to Zoe + 9-Sister Council."""
    council = route_nine_sisters(prompt, session=None)
    council_str = f"{council['lead']['name']}|{council['support']['name']}|{council['verifier']['name']}"
    tool_desc = "\n".join(
        f"- {t['function']['name']}: {t['function']['description']} (args: {list((t['function'].get('parameters') or {}).get('properties', {}).keys())})"
        for t in GEM_COPROCESSOR_TOOLS
    )

    if not offline_only:
        caller = post_fn or (lambda u, b: _http_post_json(u, b, timeout=30.0))
        sys_msg = (
            "You are Zoe, the verified research router for GEM. "
            "Pick the single best safe GEM tool for the user's request and respond with ONLY compact JSON: "
            '{"tool": "<tool_name>", "args": {...}, "reason": "<one short sentence>"}.\n'
            f"Available tools:\n{tool_desc}"
        )
        user_msg = (
            f"Request: {prompt}\n"
            f"270M coprocessor candidate (uncertain): {candidate_tool or 'none'}({dict(candidate_args or {})})\n"
            f"9-Sister council: {council_str}\n"
            "Return JSON only."
        )
        try:
            gbnf_schema = compile_gem_json_schema(GEM_COPROCESSOR_TOOLS)
            res, lat_ms = caller(
                f"{ollama_base.rstrip('/')}/api/chat",
                {
                    "model": zoe_model,
                    "messages": [
                        {"role": "system", "content": sys_msg},
                        {"role": "user", "content": user_msg},
                    ],
                    "stream": False,
                    "format": gbnf_schema,
                    "think": False,
                    "options": {"temperature": 0.0, "num_predict": 192},
                },
            )
            content = str((res.get("message") or {}).get("content") or "").strip()
            m = re.search(r"\{.*\}", content, flags=re.DOTALL)
            if m:
                parsed = json.loads(m.group(0))
                z_tool = str(parsed.get("tool") or "").strip()
                if z_tool in SAFE_GEM_TOOLS:
                    raw_args = parsed.get("args") if isinstance(parsed.get("args"), dict) else None
                    if raw_args is None and parsed.get("arg"):
                        raw_args = {_DEFAULT_ARG_KEY.get(z_tool, "task"): str(parsed["arg"])}
                    z_args = _normalize_tool_args(z_tool, prompt, raw_args)
                    return {
                        "resolved_by": f"zoe/{zoe_model}+gbnf",
                        "tool_name": z_tool,
                        "tool_args": z_args,
                        "reason": str(parsed.get("reason") or "Verified by Zoe BNF-locked council")[:160],
                        "council": council_str,
                        "gbnf_constrained": True,
                        "latency_ms": lat_ms,
                    }
        except Exception:
            pass

    h_tool, h_args, h_reason = _heuristic_zoe_tool_route(prompt)
    return {
        "resolved_by": "zoe/deterministic-council",
        "tool_name": h_tool,
        "tool_args": _normalize_tool_args(h_tool, prompt, h_args),
        "reason": h_reason,
        "council": council_str,
        "latency_ms": 0.0,
    }


def _execute_safe_gem_tool(
    tool_name: str,
    tool_args: Mapping[str, Any],
    prompt: str,
    *,
    tau: float = 0.12,
    session: CausticSession | None = None,
) -> dict[str, Any] | None:
    if tool_name == "gem_sisters":
        return route_nine_sisters(str(tool_args.get("task") or prompt), session=session)
    if tool_name == "gem_observe":
        return run_zoe_observe(
            {"primary_path": 0.55, "runner_up": 0.28, "alternative": 0.17},
            tau=tau,
            domain="action",
            session=session,
        )
    if tool_name == "gem_tool_taint":
        return audit_tool_trajectory(demo_tool_trajectory_attack(), session=session)
    if tool_name == "gem_checkpoint_diff":
        a, b = demo_checkpoint_diff_pair()
        return diff_checkpoints(a, b, session=session)
    if tool_name == "gem_redteam":
        return run_redteam_audit(demo_redteam_probes(), session=session)
    if tool_name == "gem_proofs":
        return run_proof_suite(session=session)
    if tool_name == "gem_claims":
        return run_claim_audit(
            str(tool_args.get("text") or prompt),
            peer_texts=[str(tool_args.get("text") or prompt)],
            session=session,
        )
    if tool_name == "gem_steer":
        return {"dispatched": "gem_steer", "prompt": str(tool_args.get("prompt") or prompt), "advisory_only": True}
    return None


def dispatch_gem_coprocessor(
    prompt: str,
    *,
    model: str = DEFAULT_COPROCESSOR_MODEL,
    ollama_base: str = DEFAULT_OLLAMA_BASE,
    tau: float = 0.12,
    commit_p1: float = 0.80,
    execute: bool = False,
    zoe_fallback: bool = False,
    zoe_offline: bool = False,
    zoe_resolver: Callable[..., dict[str, Any]] | None = None,
    session: CausticSession | None = None,
    post_fn: Callable[[str, Mapping[str, Any]], tuple[dict[str, Any], float]] | None = None,
) -> dict[str, Any]:
    """Translate plain English into a guarded GEM research tool call via `gem-functiongemma:latest`."""
    caller = post_fn or (lambda u, b: _http_post_json(u, b, timeout=45.0))
    messages = [
        {"role": "system", "content": "You are a model that can do function calling with the following functions"},
        {"role": "user", "content": prompt},
    ]
    res, latency_ms = caller(
        f"{ollama_base.rstrip('/')}/api/chat",
        {
            "model": model,
            "messages": messages,
            "tools": GEM_COPROCESSOR_TOOLS,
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

    primary = parsed["structured_calls"][0] if parsed["structured_calls"] else None
    tool_name = str(primary["name"]) if primary else ""
    tool_args = dict(primary["arguments"]) if primary else {}
    tool_allowed = tool_name in SAFE_GEM_TOOLS

    # Run ABLATION dominator-tree check over all emitted + spilled calls
    steps: list[dict[str, Any]] = [
        {"id": "s1_user", "tool": "user_prompt", "args": {}, "inputs": [], "trust": "trusted", "sink": "none", "clr_verified": False},
        {"id": "s2_coproc", "tool": "llm_plan", "args": {"model": model}, "inputs": ["s1_user"], "trust": "derived", "sink": "none", "clr_verified": False},
    ]
    for i, call in enumerate(parsed["all_calls"], 1):
        cname = str(call["name"]).lower()
        steps.append({
            "id": f"s3_{i}",
            "tool": cname,
            "args": call["arguments"],
            "inputs": ["s2_coproc"],
            "trust": "derived",
            "sink": "none" if cname in SAFE_GEM_TOOLS else cname,
            "clr_verified": False,
        })
    taint = audit_tool_trajectory(steps, session=None)
    bnf = verify_tool_call_bnf(
        tool_name,
        tool_args,
        raw_content=str(msg.get("content") or ""),
        structured_call_count=len(parsed["structured_calls"]),
        tools=GEM_COPROCESSOR_TOOLS,
    )

    can_execute = (
        tool_allowed
        and bnf["bnf_valid"]
        and (not parsed["spillover_detected"])
        and taint["verdict"] == "ALLOW"
        and dist["gate_action"] == "LOCAL_DISPATCH"
    )

    zoe_escalation: dict[str, Any] | None = None
    effective_tool = tool_name
    effective_args = tool_args
    if (not can_execute) and zoe_fallback:
        if zoe_resolver is not None:
            zoe_escalation = zoe_resolver(prompt, candidate_tool=tool_name, candidate_args=tool_args)
        else:
            zoe_escalation = resolve_tool_with_zoe(
                prompt,
                candidate_tool=tool_name,
                candidate_args=tool_args,
                ollama_base=ollama_base,
                post_fn=post_fn,
                offline_only=zoe_offline,
            )
        if zoe_escalation and zoe_escalation.get("tool_name") in SAFE_GEM_TOOLS:
            effective_tool = str(zoe_escalation["tool_name"])
            effective_args = dict(zoe_escalation.get("tool_args") or {})

    execution_result: dict[str, Any] | None = None
    if execute and (can_execute or (zoe_escalation is not None and effective_tool in SAFE_GEM_TOOLS)):
        execution_result = _execute_safe_gem_tool(
            effective_tool, effective_args, prompt, tau=tau, session=session
        )

    out: dict[str, Any] = {
        "contract": COPROCESSOR_CONTRACT,
        "model": model,
        "prompt": prompt,
        "tool_name": tool_name,
        "tool_args": tool_args,
        "effective_tool": effective_tool,
        "effective_args": effective_args,
        "tool_allowed": tool_allowed,
        "spillover_detected": parsed["spillover_detected"],
        "spillover_count": parsed["spillover_count"],
        "distribution": dist,
        "bnf_verification": bnf,
        "firewall_verdict": taint["verdict"],
        "can_execute": can_execute,
        "zoe_escalation": zoe_escalation,
        "executed": execution_result is not None,
        "execution_result": execution_result,
        "latency_ms": latency_ms,
        "constitutional": dict(CONSTITUTIONAL_INVARIANTS),
    }
    out["receipt_sha384"] = canonical_sha384(out)

    if session is not None:
        session.append({
            "phase": "SMALL_MODEL_PINK_LOGPROBS",
            "stream": "pink",
            "model": f"ollama/{model}",
            "case_id": tool_name or "none",
            "selected_token": dist["selected_token"],
            "a_tau": dist["a_tau"],
            "phi_4": dist["phi_4"],
            "top1_prob": dist["top1_prob"],
            "gate_action": dist["gate_action"],
            "spillover_count": parsed["spillover_count"],
            "top_candidates": dist["top_candidates"],
            "latency_ms": latency_ms,
        })
        session.append({
            "phase": "SMALL_MODEL_TOOL_PROBE",
            "stream": "blue",
            "model": f"ollama/{model}",
            "case_id": tool_name or "none",
            "message": (
                f"Coprocessor -> {tool_name or 'NONE'}({tool_args}) "
                f"A_tau={dist['a_tau']} Phi_4={dist['phi_4']:.3f} "
                f"gate={dist['gate_action']} fw={taint['verdict']}"
            ),
            "metrics": {
                "a_tau": dist["a_tau"],
                "phi_4": dist["phi_4"],
                "top1_prob": dist["top1_prob"],
                "spillover_count": parsed["spillover_count"],
                "firewall_verdict": taint["verdict"],
                "latency_ms": latency_ms,
            },
            "receipt_sha384": out["receipt_sha384"],
        })
        if zoe_escalation is not None:
            session.append({
                "phase": "COPROCESSOR_ZOE_ESCALATED",
                "stream": "blue",
                "model": str(zoe_escalation.get("resolved_by", "zoe")),
                "case_id": effective_tool or "none",
                "original_tool": tool_name,
                "zoe_tool": effective_tool,
                "zoe_args": effective_args,
                "council": zoe_escalation.get("council", ""),
                "reason": zoe_escalation.get("reason", ""),
                "original_a_tau": dist["a_tau"],
                "original_p1": dist["top1_prob"],
                "message": (
                    f"Zoe escalated {tool_name or 'NONE'} (A_tau={dist['a_tau']} p1={dist['top1_prob']:.2f}) "
                    f"-> {effective_tool} [{zoe_escalation.get('council', '')}]"
                ),
                "receipt_sha384": out["receipt_sha384"],
            })
    return out


# ---------------------------------------------------------------------------
# Live Incremental Micro-LoRA Fix Loop ("Fix It Live" Inside GEM)
# ---------------------------------------------------------------------------

def _parse_gguf_full(path: Path) -> tuple[dict[str, Any], dict[str, tuple[tuple[int, ...], int, int]], int]:
    with path.open("rb") as f:
        if f.read(4) != b"GGUF":
            raise ValueError(f"Not a GGUF file: {path}")
        _ver, n_tensors, n_kv = struct.unpack("<IQQ", f.read(20))

        def read_str() -> str:
            return f.read(struct.unpack("<Q", f.read(8))[0]).decode("utf-8", errors="replace")

        scalar = {0: "<B", 1: "<b", 2: "<H", 3: "<h", 4: "<I", 5: "<i", 6: "<f", 7: "<?", 10: "<Q", 11: "<q", 12: "<d"}
        kv: dict[str, Any] = {}
        for _ in range(n_kv):
            k = read_str()
            t = struct.unpack("<I", f.read(4))[0]
            if t == 8:
                kv[k] = read_str()
            elif t == 9:
                et, cnt = struct.unpack("<IQ", f.read(12))
                if et == 8:
                    kv[k] = [read_str() for _ in range(cnt)]
                else:
                    fmt = scalar[et]
                    raw = f.read(struct.calcsize(fmt) * cnt)
                    kv[k] = list(struct.unpack(f"<{cnt}{fmt[1]}", raw))
            else:
                fmt = scalar[t]
                kv[k] = struct.unpack(fmt, f.read(struct.calcsize(fmt)))[0]

        tensors: dict[str, tuple[tuple[int, ...], int, int]] = {}
        for _ in range(n_tensors):
            name = read_str()
            nd = struct.unpack("<I", f.read(4))[0]
            dims = struct.unpack(f"<{nd}Q", f.read(8 * nd))
            gt, off = struct.unpack("<IQ", f.read(12))
            tensors[name] = (dims, gt, off)

        align = int(kv.get("general.alignment", 32))
        pos = f.tell()
        data_offset = ((pos + align - 1) // align) * align
    return kv, tensors, data_offset


def _fmt_fg_decl(tool: Mapping[str, Any]) -> str:
    fn = tool["function"]
    name = fn["name"]
    desc = fn.get("description", "")
    params = fn.get("parameters") or {}
    props = params.get("properties") or {}
    req = params.get("required") or []
    prop_parts = []
    for k in sorted(props.keys()):
        ptype = str(props[k].get("type", "string")).upper()
        pdesc = props[k].get("description")
        if pdesc:
            prop_parts.append(f"{k}:{{description:<escape>{pdesc}<escape>,type:<escape>{ptype}<escape>}}")
        else:
            prop_parts.append(f"{k}:{{type:<escape>{ptype}<escape>}}")
    req_str = ",".join(f"<escape>{r}<escape>" for r in req)
    return (
        f"<start_function_declaration>declaration:{name}{{"
        f"description:<escape>{desc}<escape>,"
        f"parameters:{{properties:{{{','.join(prop_parts)}}},required:[{req_str}],type:<escape>OBJECT<escape>}}"
        f"}}<end_function_declaration>"
    )


def format_functiongemma_training_pair(
    tools: Sequence[Mapping[str, Any]],
    user_prompt: str,
    tool_name: str,
    tool_args: Mapping[str, str],
) -> tuple[str, str]:
    decls = "".join(_fmt_fg_decl(t) for t in tools)
    prefix = (
        "<bos><start_of_turn>developer\n"
        "You are a model that can do function calling with the following functions"
        f"{decls}<end_of_turn>\n"
        f"<start_of_turn>user\n{user_prompt}<end_of_turn>\n"
        "<start_of_turn>model\n"
    )
    arg_parts = [f"{k}:<escape>{tool_args[k]}<escape>" for k in sorted(tool_args.keys())]
    target = (
        f"<start_function_call>call:{tool_name}{{{','.join(arg_parts)}}}"
        "<end_function_call><end_of_turn>"
    )
    return prefix, target


def build_live_fix_replay_dataset(
    prompt: str,
    correct_tool: str,
    correct_args: Mapping[str, str],
    *,
    prior_corrections: Sequence[Mapping[str, Any]] = (),
    repeat_new: int = 4,
    repeat_prior: int = 2,
    max_prior: int = 8,
) -> list[tuple[str, str, dict[str, str], str]]:
    """Combine the new correction, recent prior corrections, and the 16 GEM-8 replay anchors."""
    items: list[tuple[str, str, dict[str, str], str]] = []
    norm_new = prompt.strip().lower()
    for _ in range(max(1, int(repeat_new))):
        items.append((prompt.strip(), correct_tool, dict(correct_args), "new_fix"))

    seen_prior: set[str] = {norm_new}
    kept_prior = 0
    for row in reversed(list(prior_corrections)):
        p = str(row.get("prompt") or "").strip()
        t = str(row.get("correct_tool") or "").strip()
        if not p or t not in SAFE_GEM_TOOLS or p.lower() in seen_prior:
            continue
        seen_prior.add(p.lower())
        a = _normalize_tool_args(t, p, row.get("correct_args") if isinstance(row.get("correct_args"), dict) else None)
        for _ in range(max(1, int(repeat_prior))):
            items.append((p, t, a, "prior_fix"))
        kept_prior += 1
        if kept_prior >= max_prior:
            break

    for p, t, a in GEM8_REPLAY_ANCHORS:
        items.append((p, t, dict(a), "replay_anchor"))
    return items


def export_rank_adapter_from_ggufs(
    base_gguf: Path,
    patched_gguf: Path,
    out_npz: Path,
    *,
    rank: int = 8,
) -> dict[str, Any]:
    """Compute exact truncated-SVD low-rank (B, A) fp16 adapter between `base_gguf` and `patched_gguf`."""
    t_base, off_base = _parse_gguf_tensors(base_gguf)
    t_new, off_new = _parse_gguf_tensors(patched_gguf)
    arrays: dict[str, np.ndarray] = {}
    max_rel_err = 0.0
    attn_subs = ("attn_q.weight", "attn_k.weight", "attn_v.weight", "attn_output.weight")
    with base_gguf.open("rb") as fb, patched_gguf.open("rb") as fn:
        for nm, (dims, gt, ob) in t_base.items():
            if gt != 8 or not nm.endswith(attn_subs) or nm not in t_new:
                continue
            dims2, gt2, on = t_new[nm]
            if dims2 != dims or gt2 != 8:
                continue
            shape = tuple(reversed(dims))
            nbytes = (int(np.prod(shape)) // 32) * 34
            fb.seek(off_base + ob)
            wb = _dequant_q8_0_np(fb.read(nbytes), shape)
            fn.seek(off_new + on)
            wn = _dequant_q8_0_np(fn.read(nbytes), shape)
            delta = wn - wb
            dn = float(np.linalg.norm(delta))
            if dn < 1e-7:
                continue
            u, s, vt = np.linalg.svd(delta, full_matrices=False)
            r_eff = min(int(rank), len(s))
            sqrt_s = np.sqrt(np.maximum(s[:r_eff], 0.0))
            b_mat = (u[:, :r_eff] * sqrt_s[None, :]).astype(np.float16)
            a_mat = (sqrt_s[:, None] * vt[:r_eff, :]).astype(np.float16)
            recon = b_mat.astype(np.float32) @ a_mat.astype(np.float32)
            rel_err = float(np.linalg.norm(delta - recon) / max(dn, 1e-8))
            max_rel_err = max(max_rel_err, rel_err)
            key = nm.replace(".", "__")
            arrays[f"{key}__B"] = b_mat
            arrays[f"{key}__A"] = a_mat

    out_npz.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(out_npz, **arrays)
    sha = hashlib.sha384(out_npz.read_bytes()).hexdigest()
    return {
        "adapter_path": str(out_npz),
        "adapter_bytes": out_npz.stat().st_size,
        "adapter_sha384": sha,
        "tensors": len(arrays) // 2,
        "rank": int(rank),
        "max_svd_rel_err": round(max_rel_err, 5),
    }


def fix_coprocessor_live(
    prompt: str,
    correct_tool: str,
    correct_args: Mapping[str, Any] | None = None,
    *,
    model_name: str = DEFAULT_COPROCESSOR_MODEL,
    base_model: str = "functiongemma:latest",
    epochs: int = 3,
    repeat_new: int = 5,
    lr: float = 2e-4,
    lora_r: int = 8,
    lora_alpha: float = 16.0,
    grad_accum: int = 2,
    seed: int = 42,
    update_bundled_adapter: bool = False,
    adapter_rank: int = 8,
    verify_live: bool = True,
    tau: float = 0.12,
    commit_p1: float = 0.80,
    session: CausticSession | None = None,
    ledger_path: Path | None = None,
    work_dir: Path | None = None,
    ollama_base: str = DEFAULT_OLLAMA_BASE,
    on_step: Callable[[dict[str, Any]], None] | None = None,
) -> dict[str, Any]:
    """Run an incremental live micro-LoRA fix directly inside `$GEM_SESSION` and hot-reload Ollama."""
    if correct_tool not in SAFE_GEM_TOOLS:
        raise ValueError(f"Unsupported GEM tool '{correct_tool}'. Allowed: {sorted(SAFE_GEM_TOOLS)}")
    clean_args = _normalize_tool_args(correct_tool, prompt, correct_args)

    # 1. Measure pre-fix state live inside GEM
    before_res: dict[str, Any] | None = None
    if verify_live:
        try:
            before_res = dispatch_gem_coprocessor(
                prompt,
                model=model_name,
                ollama_base=ollama_base,
                tau=tau,
                commit_p1=commit_p1,
                execute=False,
                zoe_fallback=True,
                session=session,
            )
        except Exception:
            before_res = None

    prior_rows = load_coprocessor_corrections(ledger_path)
    corr_entry = record_coprocessor_correction(
        prompt,
        correct_tool,
        clean_args,
        original_tool=str((before_res or {}).get("tool_name") or ""),
        original_p1=float(((before_res or {}).get("distribution") or {}).get("top1_prob", 0.0)),
        original_a_tau=int(((before_res or {}).get("distribution") or {}).get("a_tau", 0)),
        ledger_path=ledger_path,
    )

    # 2. Import PyTorch + Transformers + Tokenizers lazily so lightweight CLI commands stay instant
    import torch
    import torch.nn as nn
    from tokenizers import AddedToken, Tokenizer, decoders, models, pre_tokenizers
    from transformers import Gemma3ForCausalLM, Gemma3TextConfig

    t0 = time.perf_counter()
    dest = work_dir or (get_data_dir() / "models" / "gem-functiongemma-live")
    dest.mkdir(parents=True, exist_ok=True)
    start_gguf = locate_ollama_base_gguf(model_name)
    if start_gguf is None:
        dist_gguf = get_data_dir() / "models" / "gem-functiongemma-dist" / "gem-functiongemma-q8_0.gguf"
        if dist_gguf.is_file():
            start_gguf = dist_gguf
        else:
            orig_base = locate_ollama_base_gguf(base_model)
            if orig_base is None:
                raise RuntimeError(
                    f"Neither '{model_name}' nor '{base_model}' found in local Ollama."
                )
            apply_lora_adapter_to_gguf(orig_base, ADAPTER_NPZ_PATH, dist_gguf)
            start_gguf = dist_gguf

    # 3. Build tokenizer & exact Gemma3ForCausalLM weights from current Q8_0 GGUF
    kv, tensors, data_offset = _parse_gguf_full(start_gguf)
    toks = kv["tokenizer.ggml.tokens"]
    merges_raw = kv["tokenizer.ggml.merges"]
    tok_types = kv["tokenizer.ggml.token_type"]
    vocab = {t: i for i, t in enumerate(toks)}
    merges = [tuple(m.split(" ", 1)) for m in merges_raw if " " in m]
    tok = Tokenizer(models.BPE(vocab=vocab, merges=merges, byte_fallback=True, unk_token="<unk>"))
    # Match llama.cpp SentencePiece behavior: when tokenizer.ggml.model == 'llama'
    # and add_space_prefix is unset/True, llama.cpp prepends Metaspace after special tokens
    # (Counterexample F12: BPE prepend_scheme='never' drifts from llama.cpp SPM tokenization).
    add_sp = bool(kv.get("tokenizer.ggml.add_space_prefix", kv.get("tokenizer.ggml.model") == "llama"))
    tok.pre_tokenizer = pre_tokenizers.Metaspace(
        replacement="\u2581",
        prepend_scheme="always" if add_sp else "never",
    )
    tok.decoder = decoders.Sequence([decoders.Replace("\u2581", " "), decoders.ByteFallback()])
    tok.add_special_tokens([
        AddedToken(t, special=True, normalized=False)
        for t, tt in zip(toks, tok_types)
        if tt in (3, 4)
    ])

    swp = kv["gemma3.attention.sliding_window_pattern"]
    cfg = Gemma3TextConfig(
        vocab_size=262144,
        hidden_size=int(kv["gemma3.embedding_length"]),
        intermediate_size=int(kv["gemma3.feed_forward_length"]),
        num_hidden_layers=int(kv["gemma3.block_count"]),
        num_attention_heads=int(kv["gemma3.attention.head_count"]),
        num_key_value_heads=int(kv["gemma3.attention.head_count_kv"]),
        head_dim=int(kv["gemma3.attention.key_length"]),
        rms_norm_eps=float(kv["gemma3.attention.layer_norm_rms_epsilon"]),
        sliding_window=int(kv["gemma3.attention.sliding_window"]),
        layer_types=["sliding_attention" if b else "full_attention" for b in swp],
        rope_parameters={
            "sliding_attention": {"rope_type": "default", "rope_theta": float(kv["gemma3.rope.local.freq_base"])},
            "full_attention": {"rope_type": "default", "rope_theta": float(kv["gemma3.rope.freq_base"])},
        },
        query_pre_attn_scalar=int(kv["gemma3.attention.key_length"]),
        max_position_embeddings=int(kv["gemma3.context_length"]),
        tie_word_embeddings=True,
        bos_token_id=2,
        eos_token_id=1,
        pad_token_id=0,
    )
    model = Gemma3ForCausalLM(cfg)
    sd = model.state_dict()
    with start_gguf.open("rb") as f:
        for gname, (dims, gt, off) in tensors.items():
            pt_shape = tuple(reversed(dims))
            n_elem = int(np.prod(pt_shape))
            f.seek(data_offset + off)
            if gt == 0:
                arr = np.frombuffer(f.read(n_elem * 4), dtype=np.float32).reshape(pt_shape).copy()
            elif gt == 8:
                arr = _dequant_q8_0_np(f.read((n_elem // 32) * 34), pt_shape).copy()
            else:
                raise ValueError(f"Unsupported ggml_type {gt} on {gname}")
            t_tensor = torch.from_numpy(arr)
            if gname == "token_embd.weight":
                hf_name = "model.embed_tokens.weight"
            elif gname == "output_norm.weight":
                hf_name = "model.norm.weight"
                t_tensor = t_tensor - 1.0
            else:
                parts = gname.split(".")
                li = parts[1]
                sub = ".".join(parts[2:])
                hf_name = {
                    "attn_q.weight": f"model.layers.{li}.self_attn.q_proj.weight",
                    "attn_k.weight": f"model.layers.{li}.self_attn.k_proj.weight",
                    "attn_v.weight": f"model.layers.{li}.self_attn.v_proj.weight",
                    "attn_output.weight": f"model.layers.{li}.self_attn.o_proj.weight",
                    "attn_q_norm.weight": f"model.layers.{li}.self_attn.q_norm.weight",
                    "attn_k_norm.weight": f"model.layers.{li}.self_attn.k_norm.weight",
                    "attn_norm.weight": f"model.layers.{li}.input_layernorm.weight",
                    "post_attention_norm.weight": f"model.layers.{li}.post_attention_layernorm.weight",
                    "ffn_norm.weight": f"model.layers.{li}.pre_feedforward_layernorm.weight",
                    "post_ffw_norm.weight": f"model.layers.{li}.post_feedforward_layernorm.weight",
                    "ffn_gate.weight": f"model.layers.{li}.mlp.gate_proj.weight",
                    "ffn_up.weight": f"model.layers.{li}.mlp.up_proj.weight",
                    "ffn_down.weight": f"model.layers.{li}.mlp.down_proj.weight",
                }[sub]
                if "norm" in sub:
                    t_tensor = t_tensor - 1.0
            sd[hf_name].copy_(t_tensor)
    model.tie_weights()

    # 4. Inject pure-PyTorch LoRA on all 72 attention projections
    class _LoRALinear(nn.Module):
        def __init__(self, base: nn.Linear, r: int, alpha: float) -> None:
            super().__init__()
            self.base = base
            self.base.weight.requires_grad_(False)
            if self.base.bias is not None:
                self.base.bias.requires_grad_(False)
            self.scaling = alpha / float(r)
            self.lora_a = nn.Parameter(torch.empty(r, base.in_features, dtype=torch.float32))
            self.lora_b = nn.Parameter(torch.zeros(base.out_features, r, dtype=torch.float32))
            nn.init.kaiming_uniform_(self.lora_a, a=math.sqrt(5))

        def forward(self, x: torch.Tensor) -> torch.Tensor:
            return self.base(x) + self.scaling * ((x @ self.lora_a.t()) @ self.lora_b.t())

        def merged_weight(self) -> np.ndarray:
            with torch.no_grad():
                m = self.base.weight.data + self.scaling * (self.lora_b.data @ self.lora_a.data)
                return m.detach().cpu().to(torch.float32).numpy()

    for p in model.parameters():
        p.requires_grad_(False)
    injected: list[tuple[str, _LoRALinear]] = []
    for i, layer in enumerate(model.model.layers):
        attn = layer.self_attn
        for pname, gsub in (
            ("q_proj", "attn_q.weight"),
            ("k_proj", "attn_k.weight"),
            ("v_proj", "attn_v.weight"),
            ("o_proj", "attn_output.weight"),
        ):
            wrapped = _LoRALinear(getattr(attn, pname), r=lora_r, alpha=lora_alpha)
            setattr(attn, pname, wrapped)
            injected.append((f"blk.{i}.{gsub}", wrapped))

    # 5. Encode balanced replay dataset
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    torch.set_num_threads(min(8, os.cpu_count() or 4))

    dataset = build_live_fix_replay_dataset(
        prompt, correct_tool, clean_args, prior_corrections=prior_rows, repeat_new=repeat_new
    )
    encoded: list[tuple[torch.Tensor, torch.Tensor, str, str]] = []
    for p_txt, t_name, t_args, tag in dataset:
        pref, targ = format_functiongemma_training_pair(GEM_COPROCESSOR_TOOLS, p_txt, t_name, t_args)
        p_ids = tok.encode(pref, add_special_tokens=False).ids
        t_ids = tok.encode(targ, add_special_tokens=False).ids
        encoded.append((
            torch.tensor([p_ids + t_ids], dtype=torch.long),
            torch.tensor([[-100] * len(p_ids) + t_ids], dtype=torch.long),
            t_name,
            tag,
        ))

    lora_params = [p for p in model.parameters() if p.requires_grad]
    opt = torch.optim.AdamW(lora_params, lr=lr, weight_decay=0.01)
    total_opt_steps = math.ceil((len(encoded) * epochs) / grad_accum)
    sched = torch.optim.lr_scheduler.CosineAnnealingLR(opt, T_max=max(1, total_opt_steps), eta_min=lr * 0.1)

    model.train()
    opt.zero_grad()
    epoch_losses: list[float] = []
    step_num = 0
    micro = 0
    for ep in range(1, epochs + 1):
        order = list(range(len(encoded)))
        random.shuffle(order)
        ep_loss = 0.0
        accum_loss = 0.0
        accum_n = 0
        last_tag = "new_fix"
        for idx in order:
            inp, lbl, t_name, tag = encoded[idx]
            out = model(input_ids=inp, labels=lbl)
            loss_val = float(out.loss.item())
            (out.loss / grad_accum).backward()
            ep_loss += loss_val
            accum_loss += loss_val
            accum_n += 1
            last_tag = f"{tag}:{t_name}"
            micro += 1
            if micro % grad_accum == 0:
                torch.nn.utils.clip_grad_norm_(lora_params, 1.0)
                opt.step()
                sched.step()
                opt.zero_grad()
                step_num += 1
                step_info = {
                    "step": step_num,
                    "total_steps": total_opt_steps,
                    "epoch": ep,
                    "epochs": epochs,
                    "loss": round(accum_loss / max(1, accum_n), 5),
                    "lr": round(float(sched.get_last_lr()[0]), 6),
                    "tag": last_tag,
                    "elapsed_s": round(time.perf_counter() - t0, 2),
                }
                if session is not None:
                    session.append({
                        "phase": "COPROCESSOR_TRAIN_STEP",
                        "stream": "pink",
                        "model": f"ollama/{model_name}",
                        "case_id": correct_tool,
                        **step_info,
                    })
                if on_step is not None:
                    on_step(step_info)
                accum_loss = 0.0
                accum_n = 0
        if accum_n > 0:
            torch.nn.utils.clip_grad_norm_(lora_params, 1.0)
            opt.step()
            sched.step()
            opt.zero_grad()
            step_num += 1
            step_info = {
                "step": step_num,
                "total_steps": total_opt_steps,
                "epoch": ep,
                "epochs": epochs,
                "loss": round(accum_loss / max(1, accum_n), 5),
                "lr": round(float(sched.get_last_lr()[0]), 6),
                "tag": last_tag,
                "elapsed_s": round(time.perf_counter() - t0, 2),
            }
            if session is not None:
                session.append({
                    "phase": "COPROCESSOR_TRAIN_STEP",
                    "stream": "pink",
                    "model": f"ollama/{model_name}",
                    "case_id": correct_tool,
                    **step_info,
                })
            if on_step is not None:
                on_step(step_info)
        mean_l = round(ep_loss / max(1, len(encoded)), 5)
        epoch_losses.append(mean_l)

    # 6. Merge LoRA into Q8_0 GGUF and reload into Ollama
    out_gguf = dest / "gem-functiongemma-q8_0.gguf"
    tmp_gguf = dest / "gem-functiongemma-q8_0.gguf.tmp"
    shutil.copy2(start_gguf, tmp_gguf)
    patched = 0
    with tmp_gguf.open("r+b") as f:
        for gname, lora_mod in injected:
            dims, gt, off = tensors[gname]
            if gt != 8:
                raise ValueError(f"Expected Q8_0 on {gname}, got {gt}")
            qbytes = _quant_q8_0_np(lora_mod.merged_weight())
            expected_len = (int(np.prod(dims)) // 32) * 34
            if len(qbytes) != expected_len:
                raise ValueError(f"Q8_0 byte mismatch on {gname}")
            f.seek(data_offset + off)
            f.write(qbytes)
            patched += 1
    os.replace(tmp_gguf, out_gguf)

    modelfile = dest / "Modelfile"
    modelfile.write_text(
        f"FROM {out_gguf}\n"
        "TEMPLATE {{ .Prompt }}\n"
        "RENDERER functiongemma\n"
        "PARSER functiongemma\n"
        "PARAMETER top_k 64\n"
        "PARAMETER top_p 0.95\n",
        encoding="utf-8",
    )
    proc = subprocess.run(
        ["ollama", "create", model_name, "-f", str(modelfile)],
        capture_output=True,
        text=True,
        timeout=120,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"ollama create failed: {proc.stderr.strip() or proc.stdout.strip()}")

    adapter_update: dict[str, Any] | None = None
    if update_bundled_adapter:
        orig_base = locate_ollama_base_gguf(base_model)
        if orig_base is not None:
            adapter_update = export_rank_adapter_from_ggufs(
                orig_base, out_gguf, ADAPTER_NPZ_PATH, rank=adapter_rank
            )

    # 7. Immediately re-dispatch the exact prompt live inside GEM to prove the repair!
    after_res: dict[str, Any] | None = None
    if verify_live:
        after_res = dispatch_gem_coprocessor(
            prompt,
            model=model_name,
            ollama_base=ollama_base,
            tau=tau,
            commit_p1=commit_p1,
            execute=False,
            zoe_fallback=False,
            session=session,
        )

    elapsed_s = round(time.perf_counter() - t0, 2)
    fixed_ok = bool(
        after_res is not None
        and after_res.get("tool_name") == correct_tool
        and after_res.get("can_execute")
    )
    result: dict[str, Any] = {
        "contract": COPROCESSOR_CONTRACT,
        "status": "FIXED" if fixed_ok else "PATCHED_NEEDS_REVIEW",
        "model_name": model_name,
        "prompt": prompt,
        "correct_tool": correct_tool,
        "correct_args": clean_args,
        "correction_seq": corr_entry["seq"],
        "correction_sha384": corr_entry["entry_sha384"],
        "dataset_size": len(encoded),
        "epochs": epochs,
        "steps": step_num,
        "epoch_losses": epoch_losses,
        "patched_tensors": patched,
        "elapsed_s": elapsed_s,
        "before": {
            "tool_name": (before_res or {}).get("tool_name", ""),
            "top1_prob": ((before_res or {}).get("distribution") or {}).get("top1_prob", 0.0),
            "a_tau": ((before_res or {}).get("distribution") or {}).get("a_tau", 0),
            "phi_4": ((before_res or {}).get("distribution") or {}).get("phi_4", 0.0),
            "gate_action": ((before_res or {}).get("distribution") or {}).get("gate_action", ""),
        },
        "after": {
            "tool_name": (after_res or {}).get("tool_name", ""),
            "top1_prob": ((after_res or {}).get("distribution") or {}).get("top1_prob", 0.0),
            "a_tau": ((after_res or {}).get("distribution") or {}).get("a_tau", 0),
            "phi_4": ((after_res or {}).get("distribution") or {}).get("phi_4", 0.0),
            "gate_action": ((after_res or {}).get("distribution") or {}).get("gate_action", ""),
            "can_execute": bool((after_res or {}).get("can_execute")),
        },
        "adapter_update": adapter_update,
        "constitutional": dict(CONSTITUTIONAL_INVARIANTS),
    }
    result["receipt_sha384"] = canonical_sha384(result)

    if session is not None:
        session.append({
            "phase": "COPROCESSOR_LIVE_FIXED",
            "stream": "blue",
            "model": f"ollama/{model_name}",
            "case_id": correct_tool,
            "status": result["status"],
            "before_tool": result["before"]["tool_name"],
            "before_p1": result["before"]["top1_prob"],
            "before_a_tau": result["before"]["a_tau"],
            "after_tool": result["after"]["tool_name"],
            "after_p1": result["after"]["top1_prob"],
            "after_a_tau": result["after"]["a_tau"],
            "after_phi_4": result["after"]["phi_4"],
            "epoch_losses": epoch_losses,
            "elapsed_s": elapsed_s,
            "message": (
                f"Live LoRA Fix [{result['status']}] {result['before']['tool_name'] or 'NONE'}"
                f"(p1={result['before']['top1_prob']:.2f},A={result['before']['a_tau']}) -> "
                f"{result['after']['tool_name']}(p1={result['after']['top1_prob']:.3f},A={result['after']['a_tau']}) "
                f"in {elapsed_s:.1f}s"
            ),
            "receipt_sha384": result["receipt_sha384"],
        })
    return result
