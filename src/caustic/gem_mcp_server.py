"""Native Pure-Python JSON-RPC 2.0 Stdio MCP Server for GEM (`gem-dashboard mcp`).

Exposes GEM's verified distributional geometry, static supply-chain vetting,
Stage 0 zero-download HTTP-Range GGUF probing, Counterexample F14 Mixed-F16 LoRA
proofs, storage pool health, Lab Partners cross-family bench (gamma_ID = 0), and
shared session trace ledger directly to Antigravity, Claude Code, Codex, or any
Model Context Protocol (MCP) client over stdio with zero third-party SDK dependencies.

Transport supports both newline-delimited JSON-RPC 2.0 (standard MCP stdio) and
`Content-Length: N` header-framed JSON-RPC 2.0 automatically.

Strictly advisory non-clinical computational research tooling (`advisory_only=True`,
`clinical_action_authorized=False`, `sentience_claimed=False`).
Axiom: measurement != evidence != belief update != action
"""
from __future__ import annotations

from datetime import datetime, timezone
import io
import json
import math
import os
from pathlib import Path
import re
import sys
from typing import Any, BinaryIO, Callable, Dict, List, Mapping, Optional, Sequence

from .ccpm_kernel import canonical_sha384, constitutional_metadata
from .f16_lora_studio import (
    audit_f14_adapter_retention,
    inspect_lora_environment,
    run_synthetic_f14_proof,
    validate_lora_jsonl,
)
from .isotope_fusion_studio import (
    LabPartnerRegistry,
    ask_lab_partners_bench,
    compare_gguf_header_specs,
    inspect_fusion_environment,
    inspect_gguf_header_summary,
    probe_remote_gguf_header,
)

GEM_MCP_CONTRACT: str = "gem-mcp-stdio-server/v1.0"
GEM_MCP_SERVER_NAME: str = "gem-mcp"
SUPPORTED_PROTOCOL_VERSIONS: tuple[str, ...] = ("2025-03-26", "2024-11-05")

_SECRET_REDACT_RE = re.compile(
    r"(?:hf_[A-Za-z0-9]{16,}|sk-[A-Za-z0-9]{20,}|ghp_[A-Za-z0-9]{20,}|"
    r"AIza[0-9A-Za-z_\-]{25,}|-----BEGIN\s+[A-Z ]*PRIVATE KEY-----[\s\S]*?-----END\s+[A-Z ]*PRIVATE KEY-----)",
    re.M,
)


def _redact_secrets(value: Any) -> Any:
    """Recursively redact accidental API tokens or private keys before returning over MCP."""
    if isinstance(value, str):
        return _SECRET_REDACT_RE.sub("[REDACTED]", value)
    if isinstance(value, list):
        return [_redact_secrets(v) for v in value]
    if isinstance(value, dict):
        return {str(k): _redact_secrets(v) for k, v in value.items()}
    return value


def evaluate_distribution_optics(
    probs: Sequence[float],
    *,
    tau: float = 0.12,
    m4_commit: float = 0.65,
    from_logprobs: bool = False,
) -> dict[str, Any]:
    """Evaluate exact Kloster Accessible Volume A_tau(p), Quartic Sharpness Phi_4(p), and H(p).

    Uses strict superlevel inequality `p(x) > tau` and exact quartic root `M_4^(1/4)`.
    Returns strictly advisory decision gate (`ANSWER`, `GATHER_MORE`, `ABSTAIN`).
    """
    raw = [float(x) for x in probs]
    if not raw:
        raise ValueError("probs must contain at least one numeric value")
    if from_logprobs:
        m = max(raw)
        exps = [math.exp(x - m) for x in raw]
        s = sum(exps)
        ps = [v / s for v in exps]
    else:
        if any(x < 0.0 or not math.isfinite(x) for x in raw):
            raise ValueError("probabilities must be finite and non-negative")
        s = sum(raw)
        if s <= 0.0:
            raise ValueError("probabilities must sum to a positive value")
        ps = [x / s for x in raw]

    t = float(tau)
    a_tau = sum(1 for p in ps if p > t)
    phi_4 = float(sum(p ** 4 for p in ps) ** 0.25)
    entropy_nats = float(-sum(p * math.log(p) for p in ps if p > 0.0))
    ps_sorted = sorted(ps, reverse=True)
    top1 = ps_sorted[0]
    top2 = ps_sorted[1] if len(ps_sorted) >= 2 else 0.0
    margin = float(top1 - top2)

    if a_tau == 0:
        gate = "ABSTAIN"
        regime = "Below Support Floor (A_tau = 0)"
    elif a_tau >= 2:
        gate = "GATHER_MORE"
        regime = "Multi-Modal Support (A_tau >= 2)"
    elif phi_4 >= float(m4_commit):
        gate = "ANSWER"
        regime = "Single-Mode High Sharpness"
    else:
        gate = "GATHER_MORE"
        regime = "Diffuse Single-Mode (Phi_4 < commit threshold)"

    out: dict[str, Any] = {
        "contract": GEM_MCP_CONTRACT,
        "tau": t,
        "n_outcomes": len(ps),
        "a_tau": int(a_tau),
        "phi_4": round(phi_4, 6),
        "entropy_nats": round(entropy_nats, 6),
        "top1_prob": round(top1, 6),
        "top1_margin": round(margin, 6),
        "regime": regime,
        "decision_gate": gate,
        "constitutional": constitutional_metadata(),
    }
    out["receipt_sha384"] = canonical_sha384(out)
    return out


# ------------------------------------------------------------------------------
# Tool Registry (11 Native GEM MCP Tools)
# ------------------------------------------------------------------------------


def _tool_gem_doctor(_args: Mapping[str, Any]) -> dict[str, Any]:
    import platform
    from . import CAUSTIC_VERSION
    from .blackbox_steerer import BlackBoxSteerer
    from .events import get_models_dir
    from .optimizer import (
        check_credentials_safety,
        detect_gui_backends,
        get_available_ram_gb,
        get_disk_free_gb,
        recommend_starter_kit,
    )
    from .providers import auto_detect_environment, detect_zoe_llm

    env = auto_detect_environment()
    steerer = BlackBoxSteerer()
    gui = detect_gui_backends()
    ram_gb = get_available_ram_gb()
    disk_gb = get_disk_free_gb()
    creds = check_credentials_safety()
    rec_kit = recommend_starter_kit(ram_gb, disk_gb)
    zoe_st = detect_zoe_llm()
    fuse_env = inspect_fusion_environment()
    lora_env = inspect_lora_environment()
    q_info = fuse_env.get("llama_quantize") or {}
    rec_pool = fuse_env.get("recommended_pool")
    return {
        "caustic_version": CAUSTIC_VERSION,
        "os": platform.system(),
        "arch": platform.machine(),
        "python_version": platform.python_version(),
        "gui_backend": gui["gui_backend"],
        "gui_ready": gui["gui_ready"],
        "gtk3": gui["gtk3"],
        "qt6": gui["qt6"],
        "ollama_online": env["ollama_online"],
        "ollama_models": len(env["ollama_models"]),
        "zoe_llm_online": bool(zoe_st.get("online")),
        "ram_available_gb": ram_gb,
        "disk_free_gb": disk_gb,
        "disk_low_warning": bool(disk_gb < 5.0),
        "lab_partners_weights_dir": fuse_env["weights_root"],
        "lab_partners_free_gb": fuse_env["active_free_gb"],
        "recommended_storage_pool": rec_pool["path"] if rec_pool else "",
        "llama_quantize_ready": bool(q_info.get("found")),
        "llama_quantize_source": str(q_info.get("source") or "missing"),
        "lora_patch_ready": lora_env["patch_mode_ready"],
        "lora_train_ready": lora_env["train_mode_ready"],
        "recommended_kit": rec_kit["kit_id"],
        "creds_file_perms_ok": creds["ok"],
        "models_dir": str(get_models_dir()),
        "halbwachs_all_safe": steerer.safety_proof["all_safe"],
        "constitutional": constitutional_metadata(),
    }


def _tool_gem_optics_eval(args: Mapping[str, Any]) -> dict[str, Any]:
    probs = args.get("probs")
    if not isinstance(probs, list) or not probs:
        raise ValueError("`probs` must be a non-empty list of numbers")
    return evaluate_distribution_optics(
        probs,
        tau=float(args.get("tau", 0.12)),
        m4_commit=float(args.get("m4_commit", 0.65)),
        from_logprobs=bool(args.get("from_logprobs", False)),
    )


def _tool_gem_vet_model(args: Mapping[str, Any]) -> dict[str, Any]:
    from .supply_chain_vet import scan_gguf_supply_chain, vet_open_weight_model

    path_str = str(args.get("path") or "").strip()
    if not path_str:
        raise ValueError("`path` (local GGUF file or model directory) is required")
    p = Path(path_str).expanduser()
    if not p.exists():
        raise FileNotFoundError(f"Model artifact not found: {p}")
    if p.is_file() and p.suffix.lower() == ".gguf":
        res = scan_gguf_supply_chain(p)
        res["constitutional"] = constitutional_metadata()
        return res
    rep = vet_open_weight_model(
        candidate_model="",
        model_path=p,
        skip_live=True,
        hash_weights=bool(args.get("hash_weights", False)),
    )
    return rep


def _tool_gem_fuse_env(args: Mapping[str, Any]) -> dict[str, Any]:
    wroot = str(args.get("weights_root") or "").strip() or None
    qbin = str(args.get("llama_quantize_bin") or "").strip() or None
    return inspect_fusion_environment(weights_root=wroot, llama_quantize_bin=qbin)


def _tool_gem_fuse_probe(args: Mapping[str, Any]) -> dict[str, Any]:
    repo_or_url = str(args.get("repo_or_url") or "").strip()
    if not repo_or_url:
        raise ValueError("`repo_or_url` (HF repo id or direct GGUF URL) is required")
    filename = str(args.get("filename") or "").strip() or None
    anchor_path = str(args.get("anchor_gguf") or "").strip() or None
    spec = probe_remote_gguf_header(repo_or_url, filename)
    # Trim full per-tensor map unless requested so MCP responses stay concise
    compact_spec = {k: v for k, v in spec.items() if k != "tensors"}
    out: dict[str, Any] = {
        "probe": compact_spec,
        "constitutional": constitutional_metadata(),
    }
    if anchor_path and spec.get("ok"):
        anch = inspect_gguf_header_summary(anchor_path)
        out["compatibility"] = compare_gguf_header_specs(anch, spec)
    return out


def _tool_gem_f14_proof(args: Mapping[str, Any]) -> dict[str, Any]:
    base_gguf = str(args.get("base_gguf") or "").strip()
    npz_path = str(args.get("npz_path") or "").strip()
    if base_gguf and npz_path:
        return audit_f14_adapter_retention(
            base_gguf,
            npz_path,
            alpha=float(args.get("alpha", 16.0)),
            rank=int(args["rank"]) if args.get("rank") is not None else None,
        )
    return run_synthetic_f14_proof(
        dw_rms_target=float(args.get("dw_rms_target", 4e-4)),
        seed=int(args.get("seed", 42)),
    )


def _tool_gem_lora_validate(args: Mapping[str, Any]) -> dict[str, Any]:
    path_str = str(args.get("path") or "").strip()
    if not path_str:
        raise ValueError("`path` to a .jsonl dataset file is required")
    res = validate_lora_jsonl(path_str)
    out = {k: v for k, v in res.items() if k != "pairs"}
    out["constitutional"] = constitutional_metadata()
    return out


def _tool_gem_partners_list(args: Mapping[str, Any]) -> dict[str, Any]:
    reg_path = str(args.get("registry_path") or "").strip() or None
    reg = LabPartnerRegistry(reg_path)
    partners = reg.list_partners()
    div = reg.compute_bench_diversity()
    return {
        "count": len(partners),
        "diversity": div,
        "partners": [
            {
                "partner_id": p.get("partner_id"),
                "name": p.get("name"),
                "role_label": p.get("role_label"),
                "vendor_family": p.get("vendor_family"),
                "architecture": p.get("architecture"),
                "ollama_tag": p.get("ollama_tag"),
                "promoted_to_latest": bool(p.get("promoted_to_latest")),
                "vision_attached": bool(p.get("vision_attached")),
                "heldout_mean_score": p.get("heldout_mean_score"),
            }
            for p in partners
        ],
        "constitutional": constitutional_metadata(),
    }


def _tool_gem_partners_pair(args: Mapping[str, Any]) -> dict[str, Any]:
    reg_path = str(args.get("registry_path") or "").strip() or None
    preferred = str(args.get("preferred_target_id") or "").strip() or None
    reg = LabPartnerRegistry(reg_path)
    res = reg.suggest_cross_family_pair(preferred_target_id=preferred)
    res["constitutional"] = constitutional_metadata()
    return res


def _tool_gem_partners_ask(args: Mapping[str, Any]) -> dict[str, Any]:
    partner_ids = args.get("partner_ids")
    prompt = str(args.get("prompt") or "").strip()
    if not isinstance(partner_ids, list) or not partner_ids:
        raise ValueError("`partner_ids` must be a non-empty list of 1-4 partner IDs")
    if not prompt:
        raise ValueError("`prompt` is required")
    reg_path = str(args.get("registry_path") or "").strip() or None
    reg = LabPartnerRegistry(reg_path)
    return ask_lab_partners_bench(
        [str(x) for x in partner_ids[:4]],
        prompt,
        registry=reg,
        tau=float(args.get("tau", 0.12)),
    )


def _tool_gem_trace_query(args: Mapping[str, Any]) -> dict[str, Any]:
    from .events import resolve_active_session

    sess_arg = str(args.get("session") or "").strip() or None
    limit = max(1, min(100, int(args.get("limit", 15))))
    kind_filter = str(args.get("kind") or "").strip().lower()
    session = resolve_active_session(sess_arg)
    state = session.read_state()
    events_raw = session.read_events()
    if kind_filter:
        events_raw = [ev for ev in events_raw if str(ev.get("kind") or "").lower() == kind_filter]
    tail = events_raw[-limit:]
    return {
        "session_dir": str(state.get("session_dir") or session.session_dir),
        "total_events": int(state.get("event_count") or len(events_raw)),
        "target_spec": state.get("target_spec"),
        "scouts": list(state.get("scouts") or []),
        "selected_seq": state.get("selected_seq"),
        "returned_events": len(tail),
        "events": tail,
        "constitutional": constitutional_metadata(),
    }


GEM_MCP_TOOLS: list[dict[str, Any]] = [
    {
        "name": "gem_doctor",
        "description": "Inspect GEM host readiness: RAM, disk free GB + low-disk warning, Lab Partners weights pool, portable llama-quantize discovery, LoRA status, Ollama/Zoe availability, and Halbwachs safety proof.",
        "inputSchema": {
            "type": "object",
            "properties": {},
            "additionalProperties": False,
        },
        "handler": _tool_gem_doctor,
    },
    {
        "name": "gem_optics_eval",
        "description": "Evaluate exact Kloster Accessible Volume A_tau(p) (strict p > tau), Quartic Sharpness Phi_4(p) = M_4^(1/4), Shannon entropy H(p), top-1 margin, and advisory decision gate (ANSWER / GATHER_MORE / ABSTAIN) with SHA-384 receipt.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "probs": {
                    "type": "array",
                    "items": {"type": "number"},
                    "description": "Outcome probabilities (or raw logprobs when from_logprobs=true).",
                },
                "tau": {"type": "number", "default": 0.12, "description": "Frozen superlevel support floor tau."},
                "m4_commit": {"type": "number", "default": 0.65, "description": "Minimum Phi_4 sharpness for single-mode ANSWER gate."},
                "from_logprobs": {"type": "boolean", "default": False, "description": "Set true if probs are natural log-probabilities."},
            },
            "required": ["probs"],
            "additionalProperties": False,
        },
        "handler": _tool_gem_optics_eval,
    },
    {
        "name": "gem_vet_model",
        "description": "Run Layer-1 static supply-chain security vetting on a local GGUF file or open-weight model directory (detects chat-template injection, unsafe pickles, critical anomalies).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "Absolute path to local .gguf file or model directory."},
                "hash_weights": {"type": "boolean", "default": False, "description": "Compute full SHA-384 weight hashes when vetting a directory."},
            },
            "required": ["path"],
            "additionalProperties": False,
        },
        "handler": _tool_gem_vet_model,
    },
    {
        "name": "gem_fuse_env",
        "description": "Inspect Isotope Fusion storage pools (free disk GB, low-disk warnings, recommended external drives) and portable llama-quantize binary discovery.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "weights_root": {"type": "string", "description": "Optional weights root path to inspect."},
                "llama_quantize_bin": {"type": "string", "description": "Optional explicit llama-quantize binary path."},
            },
            "additionalProperties": False,
        },
        "handler": _tool_gem_fuse_env,
    },
    {
        "name": "gem_fuse_probe",
        "description": "Stage 0 Zero-Download HTTP-Range GGUF Header Probe: inspect architecture, tensor count, and optional shape parity against a local anchor GGUF before downloading gigabytes.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "repo_or_url": {"type": "string", "description": "Hugging Face repo ID (e.g. 'org/model-GGUF') or direct HTTPS GGUF URL."},
                "filename": {"type": "string", "description": "GGUF filename inside the HF repo (required when passing repo ID)."},
                "anchor_gguf": {"type": "string", "description": "Optional local anchor .gguf path for exact tensor-shape parity comparison."},
            },
            "required": ["repo_or_url"],
            "additionalProperties": False,
        },
        "handler": _tool_gem_fuse_probe,
    },
    {
        "name": "gem_f14_proof",
        "description": "Run deterministic Counterexample F14 Q4_0 vs. Mixed-Precision F16 LoRA cosine retention proof (synthetic benchmark or real base_gguf + .lora.npz).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "base_gguf": {"type": "string", "description": "Optional local base Q4_0/Q8_0 GGUF path."},
                "npz_path": {"type": "string", "description": "Optional LoRA .npz adapter path (<tensor>__A / __B)."},
                "alpha": {"type": "number", "default": 16.0},
                "rank": {"type": "integer"},
                "dw_rms_target": {"type": "number", "default": 0.0004, "description": "Delta RMS scale for synthetic Counterexample F14 proof."},
                "seed": {"type": "integer", "default": 42},
            },
            "additionalProperties": False,
        },
        "handler": _tool_gem_f14_proof,
    },
    {
        "name": "gem_lora_validate",
        "description": "Validate a JSONL LoRA fine-tuning dataset for format, U+2014 em dashes, secret/PII leakage, duplicate prompts, and SHA-384 fingerprint.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "Path to .jsonl dataset file."},
            },
            "required": ["path"],
            "additionalProperties": False,
        },
        "handler": _tool_gem_lora_validate,
    },
    {
        "name": "gem_partners_list",
        "description": "List registered fused Lab Partners and compute cross-family bench diversity (gamma_ID = 0 independent vendor lineage readiness).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "registry_path": {"type": "string", "description": "Optional custom Lab Partners registry.json path."},
            },
            "additionalProperties": False,
        },
        "handler": _tool_gem_partners_list,
    },
    {
        "name": "gem_partners_pair",
        "description": "Select a cross-family Target + Reference Peer Lab Partner duo from two distinct vendor lineages (gamma_ID = 0 epistemic independence).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "preferred_target_id": {"type": "string", "description": "Optional preferred Target partner_id."},
                "registry_path": {"type": "string", "description": "Optional custom Lab Partners registry.json path."},
            },
            "additionalProperties": False,
        },
        "handler": _tool_gem_partners_pair,
    },
    {
        "name": "gem_partners_ask",
        "description": "Sequentially query 1-4 registered Lab Partners on a prompt (zero swap) and return responses with live GEM token optics (A_tau, Phi_4, H) and cross-family independence flag.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "partner_ids": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "1 to 4 Lab Partner IDs to query sequentially.",
                },
                "prompt": {"type": "string", "description": "Question or review prompt for the selected Lab Partners."},
                "tau": {"type": "number", "default": 0.12},
                "registry_path": {"type": "string", "description": "Optional custom Lab Partners registry.json path."},
            },
            "required": ["partner_ids", "prompt"],
            "additionalProperties": False,
        },
        "handler": _tool_gem_partners_ask,
    },
    {
        "name": "gem_trace_query",
        "description": "Read the active GEM session state and recent hash-chained inference trace events (filterable by event kind and limit).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "session": {"type": "string", "description": "Optional session directory or name."},
                "kind": {"type": "string", "description": "Optional event kind filter (e.g. 'probe', 'eval', 'steer')."},
                "limit": {"type": "integer", "default": 15, "description": "Max recent events to return (1..100)."},
            },
            "additionalProperties": False,
        },
        "handler": _tool_gem_trace_query,
    },
]

_TOOL_BY_NAME: dict[str, dict[str, Any]] = {t["name"]: t for t in GEM_MCP_TOOLS}


def list_mcp_tools() -> list[dict[str, Any]]:
    """Return MCP `tools/list` schema descriptors."""
    return [
        {
            "name": t["name"],
            "description": t["description"],
            "inputSchema": t["inputSchema"],
        }
        for t in GEM_MCP_TOOLS
    ]


def call_mcp_tool(name: str, arguments: Optional[Mapping[str, Any]] = None) -> dict[str, Any]:
    """Execute one GEM MCP tool safely with secret redaction and structured error capture."""
    spec = _TOOL_BY_NAME.get(str(name or "").strip())
    if spec is None:
        return {
            "isError": True,
            "content": [{"type": "text", "text": json.dumps({"ok": False, "error": f"Unknown tool: {name}"})}],
        }
    try:
        raw_res = spec["handler"](dict(arguments or {}))
        clean = _redact_secrets(raw_res)
        return {
            "isError": False,
            "content": [{"type": "text", "text": json.dumps(clean, indent=2, ensure_ascii=True, default=str)}],
        }
    except Exception as exc:
        err_payload = _redact_secrets({"ok": False, "tool": name, "error": f"{type(exc).__name__}: {exc}"})
        return {
            "isError": True,
            "content": [{"type": "text", "text": json.dumps(err_payload, indent=2, ensure_ascii=True)}],
        }


def build_mcp_client_config(*, python_bin: Optional[str] = None) -> dict[str, Any]:
    """Generate a drop-in `mcpServers` JSON snippet for Antigravity, Claude Code, or Codex."""
    py = str(python_bin or sys.executable or "python3")
    return {
        "mcpServers": {
            "gem-mcp": {
                "command": py,
                "args": ["-m", "caustic.cli", "mcp", "serve"],
                "env": {},
            }
        }
    }


class GemMcpServer:
    """Pure-Python JSON-RPC 2.0 MCP server supporting newline and Content-Length stdio framing."""

    def __init__(self, *, server_version: str = "") -> None:
        if not server_version:
            from . import CAUSTIC_VERSION

            server_version = CAUSTIC_VERSION
        self.server_version = server_version
        self.initialized = False

    def handle_message(self, msg: Mapping[str, Any]) -> Optional[dict[str, Any]]:
        """Process one decoded JSON-RPC 2.0 object; return response dict or None for notifications."""
        method = str(msg.get("method") or "")
        req_id = msg.get("id", None)
        is_notification = "id" not in msg
        params = msg.get("params") if isinstance(msg.get("params"), Mapping) else {}

        if not method:
            if is_notification:
                return None
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "error": {"code": -32600, "message": "Invalid Request: missing method"},
            }

        if method == "initialize":
            req_ver = str(params.get("protocolVersion") or SUPPORTED_PROTOCOL_VERSIONS[0])
            chosen_ver = req_ver if req_ver in SUPPORTED_PROTOCOL_VERSIONS else SUPPORTED_PROTOCOL_VERSIONS[0]
            self.initialized = True
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "protocolVersion": chosen_ver,
                    "capabilities": {"tools": {"listChanged": False}},
                    "serverInfo": {
                        "name": GEM_MCP_SERVER_NAME,
                        "version": self.server_version,
                    },
                    "instructions": (
                        "GEM local MCP server: distributional geometry (A_tau, Phi_4), "
                        "Layer-1 model supply-chain vetting, Stage 0 HTTP-Range GGUF header probes, "
                        "Counterexample F14 Mixed-F16 LoRA proofs, and cross-family Lab Partners (gamma_ID=0). "
                        "Strictly advisory computational research tooling."
                    ),
                },
            }

        if method in ("notifications/initialized", "notifications/cancelled", "initialized"):
            return None

        if method == "ping":
            return None if is_notification else {"jsonrpc": "2.0", "id": req_id, "result": {}}

        if method == "tools/list":
            if is_notification:
                return None
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {"tools": list_mcp_tools()},
            }

        if method == "tools/call":
            if is_notification:
                return None
            tname = str(params.get("name") or "")
            targs = params.get("arguments") if isinstance(params.get("arguments"), Mapping) else {}
            if not tname:
                return {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "error": {"code": -32602, "message": "Invalid params: missing tool name"},
                }
            res = call_mcp_tool(tname, targs)
            return {"jsonrpc": "2.0", "id": req_id, "result": res}

        if is_notification:
            return None
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "error": {"code": -32601, "message": f"Method not found: {method}"},
        }

    def serve_streams(self, stdin: BinaryIO, stdout: BinaryIO) -> int:
        """Serve MCP JSON-RPC frames from `stdin` to `stdout` until EOF."""
        while True:
            line = stdin.readline()
            if not line:
                return 0
            stripped = line.strip()
            if not stripped:
                continue

            use_content_length = False
            payload_bytes: bytes

            if stripped.lower().startswith(b"content-length:"):
                use_content_length = True
                try:
                    content_len = int(stripped.split(b":", 1)[1].strip())
                except ValueError:
                    continue
                # Consume remaining headers until blank line
                while True:
                    hline = stdin.readline()
                    if not hline or hline in (b"\r\n", b"\n"):
                        break
                payload_bytes = stdin.read(content_len)
                if not payload_bytes:
                    return 0
            else:
                payload_bytes = stripped

            try:
                msg = json.loads(payload_bytes.decode("utf-8"))
            except Exception as exc:
                err = {
                    "jsonrpc": "2.0",
                    "id": None,
                    "error": {"code": -32700, "message": f"Parse error: {exc}"},
                }
                self._write_frame(stdout, err, use_content_length=use_content_length)
                continue

            if not isinstance(msg, dict):
                continue
            resp = self.handle_message(msg)
            if resp is not None:
                self._write_frame(stdout, resp, use_content_length=use_content_length)

    @staticmethod
    def _write_frame(stdout: BinaryIO, obj: Mapping[str, Any], *, use_content_length: bool) -> None:
        raw = json.dumps(obj, ensure_ascii=True, separators=(",", ":")).encode("utf-8")
        if use_content_length:
            header = f"Content-Length: {len(raw)}\r\n\r\n".encode("ascii")
            stdout.write(header + raw)
        else:
            stdout.write(raw + b"\n")
        stdout.flush()


def run_stdio_mcp_server() -> int:
    """Entrypoint for `gem-dashboard mcp serve` over process stdio."""
    srv = GemMcpServer()
    return srv.serve_streams(sys.stdin.buffer, sys.stdout.buffer)
