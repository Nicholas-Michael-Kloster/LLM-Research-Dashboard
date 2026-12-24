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
import re
import shutil
import struct
import subprocess
import time
from pathlib import Path
from typing import Any, Callable, Mapping, Sequence

import numpy as np

from zoe_mode.engine import CONSTITUTIONAL_INVARIANTS, canonical_sha384

from .events import CausticSession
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
    "1980239bce2d129f215187a7026d881690754d9a3994d059"
    "31a3a6a12cc2d7f63bc069cf17eb808c324a6f4c7036f5a7"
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


def dispatch_gem_coprocessor(
    prompt: str,
    *,
    model: str = DEFAULT_COPROCESSOR_MODEL,
    ollama_base: str = DEFAULT_OLLAMA_BASE,
    tau: float = 0.12,
    commit_p1: float = 0.80,
    execute: bool = False,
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

    can_execute = (
        tool_allowed
        and (not parsed["spillover_detected"])
        and taint["verdict"] == "ALLOW"
        and dist["gate_action"] == "LOCAL_DISPATCH"
    )

    execution_result: dict[str, Any] | None = None
    if execute and can_execute:
        if tool_name == "gem_sisters":
            execution_result = route_nine_sisters(str(tool_args.get("task") or prompt), session=session)
        elif tool_name == "gem_observe":
            execution_result = run_zoe_observe(
                {"primary_path": 0.55, "runner_up": 0.28, "alternative": 0.17},
                tau=tau,
                domain="action",
                session=session,
            )
        elif tool_name == "gem_tool_taint":
            execution_result = audit_tool_trajectory(demo_tool_trajectory_attack(), session=session)
        elif tool_name == "gem_checkpoint_diff":
            a, b = demo_checkpoint_diff_pair()
            execution_result = diff_checkpoints(a, b, session=session)
        elif tool_name == "gem_redteam":
            execution_result = run_redteam_audit(demo_redteam_probes(), session=session)
        elif tool_name == "gem_proofs":
            execution_result = run_proof_suite(session=session)
        elif tool_name == "gem_claims":
            execution_result = run_claim_audit(
                str(tool_args.get("text") or prompt),
                peer_texts=[str(tool_args.get("text") or prompt)],
                session=session,
            )
        elif tool_name == "gem_steer":
            execution_result = {"dispatched": "gem_steer", "prompt": str(tool_args.get("prompt") or prompt), "advisory_only": True}

    out: dict[str, Any] = {
        "contract": COPROCESSOR_CONTRACT,
        "model": model,
        "prompt": prompt,
        "tool_name": tool_name,
        "tool_args": tool_args,
        "tool_allowed": tool_allowed,
        "spillover_detected": parsed["spillover_detected"],
        "spillover_count": parsed["spillover_count"],
        "distribution": dist,
        "firewall_verdict": taint["verdict"],
        "can_execute": can_execute,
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
    return out
